"""The register of checks a layout draft must pass before it becomes the active design.

Every checkpoint adds its own checker with ``register_gate``. A gate that has no checker yet
always holds the draft. The deployed system promotes a complete register. A preliminary pilot
house may also promote when no check failed and the draft only lacks source data that its source
run lacked too. Those gaps stay named on the promoted revision.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.run_results import BOQItem, CalcResult, DesignRun

# Every gate the plan requires for a finished house, in review order.
REQUIRED_GATES = (
    "CALCULATION", "DOCUMENTS", "SWITCH_DOOR", "PLAN", "ELECTRICAL", "STRUCTURE", "PIPES", "PRICE",
    "DRAWINGS", "VIEWER",
)
REQUIRED_DISCIPLINES = frozenset({"architecture", "civil", "electrical", "sanitary", "boq"})
# Owner policy: CAD export stays callable and is recorded, but it does not decide acceptance.
RECORD_ONLY_DOCUMENTS = frozenset({"FLR-PLAN-DXF"})


@dataclass
class _GateReads:
    """Read-only inputs shared by checks within one promotion attempt."""

    source: DesignRun | None = None
    draft_scene: dict[str, Any] | None = None


@dataclass(frozen=True)
class GateContext:
    project_id: uuid.UUID
    spec_id: uuid.UUID
    source_spec_id: uuid.UUID
    source_run_id: uuid.UUID
    run: DesignRun | None
    _reads: _GateReads = field(default_factory=_GateReads, init=False, compare=False, repr=False)

    async def source(self, db: AsyncSession) -> DesignRun | None:
        # SQLAlchemy only keeps weak references to clean rows. Keep this row alive
        # until all checks against the same frozen revision have finished.
        if self._reads.source is None:
            self._reads.source = await db.get(DesignRun, self.source_run_id)
        return self._reads.source

    async def draft_scene(self, db: AsyncSession) -> dict[str, Any]:
        from app.api.bim_lapin import _build_scene_for_run

        if self.run is None:
            raise LookupError("No design run exists for this draft")
        if self._reads.draft_scene is None:
            self._reads.draft_scene, _ = await _build_scene_for_run(db, self.run)
        return self._reads.draft_scene


class OpenGap(Exception):
    """The swap broke nothing, but these gaps of the source design are still open.

    ``inherited`` is proof, not a label. Set it only after reading that the source run lacks the
    same source data. A failed check, an undecided contact or a missing file is never inherited.
    """

    def __init__(self, gaps: list[str], *, inherited: bool = False) -> None:
        super().__init__("; ".join(gaps))
        self.gaps = gaps
        self.inherited = inherited


# A checker returns its problems. An empty list is a pass.
GateChecker = Callable[[AsyncSession, GateContext], Awaitable[list[str]]]
_CHECKERS: dict[str, GateChecker] = {}


def register_gate(code: str) -> Callable[[GateChecker], GateChecker]:
    if code not in REQUIRED_GATES:
        raise ValueError(f"Unknown gate {code}")

    def add(checker: GateChecker) -> GateChecker:
        if code in _CHECKERS:
            raise ValueError(f"Gate {code} already has a checker")
        _CHECKERS[code] = checker
        return checker

    return add


def gate(code: str, problems: list[str]) -> dict[str, Any]:
    return {"code": code, "status": "FAIL" if problems else "PASS", "problems": problems}


def failed(gates: list[dict[str, Any]]) -> bool:
    return any(row.get("status") == "FAIL" for row in gates)


def gate_status(gates: list[dict[str, Any]]) -> str:
    if failed(gates) or any(
        not isinstance(row.get("code"), str) or row.get("status") not in ("PASS", "OPEN", "NOT_REGISTERED")
        or not isinstance(row.get("problems"), list)
        or any(not isinstance(p, str) or not p.strip() for p in row["problems"]) for row in gates
    ):
        return "GATE_FAILED"
    if len(gates) != len(REQUIRED_GATES) or {row.get("code") for row in gates} != set(REQUIRED_GATES):
        return "GATE_INCOMPLETE"
    if any(row["status"] == "PASS" and row.get("problems") != [] for row in gates):
        return "GATE_FAILED"
    return "GATE_COMPLETE" if all(row["status"] == "PASS" for row in gates) else "GATE_INCOMPLETE"


def can_promote(gates: list[dict[str, Any]], *, preliminary: bool = False) -> bool:
    """Owner rule of 25 Dec 2026: a pilot swap may carry on only the gaps its source run already had.

    Development and tests also accept a named gap without that proof.
    """
    from app.core.config import settings

    status = gate_status(gates)
    if status == "GATE_COMPLETE":
        return True
    if not preliminary or status != "GATE_INCOMPLETE":
        return False
    proof = settings.ENVIRONMENT not in {"development", "test"}
    allowed = {"DRAWINGS", "ELECTRICAL"} if proof else {"DRAWINGS", "PIPES", "ELECTRICAL", "STRUCTURE"}
    return (len(gates) == len(REQUIRED_GATES) and {r["code"] for r in gates} == set(REQUIRED_GATES)
            and all(r["status"] == "PASS" or (
                r["code"] in allowed and r["status"] == "OPEN" and bool(r["problems"])
                and (not proof or r.get("inherited") is True)) for r in gates))


async def evaluate_gates(db: AsyncSession, context: GateContext) -> list[dict[str, Any]]:
    # Re-evaluating the same context must read afresh, including after a failed lease.
    context = replace(context)
    rows: list[dict[str, Any]] = []
    for code in REQUIRED_GATES:
        checker = _CHECKERS.get(code)
        if checker is None:
            rows.append({"code": code, "status": "NOT_REGISTERED", "problems": []})
            continue
        try:
            rows.append(gate(code, await checker(db, context)))
        except OpenGap as gap:
            rows.append({"code": code, "status": "OPEN", "problems": gap.gaps, "inherited": gap.inherited})
        except Exception as exc:
            # A checker that cannot finish has not proved anything.
            rows.append(gate(code, [f"{type(exc).__name__}: {exc}"]))
    return rows


@register_gate("CALCULATION")
async def _calculation(db: AsyncSession, context: GateContext) -> list[str]:
    run = context.run
    if run is None:
        return ["No design run exists for this draft"]
    if run.spec_id != context.spec_id or run.project_id != context.project_id:
        return ["The design run belongs to another revision"]
    if run.status != "completed":
        return [f"The design run is {run.status}"]
    problems = []
    summary = run.result_summary or {}
    results = summary.get("discipline_results") or {}
    problems += [f"{name} did not finish: {state}" for name, state in sorted(results.items()) if state != "ok"]
    stored = {
        row.discipline: row.output_data
        for row in (await db.execute(select(CalcResult.discipline, CalcResult.output_data).where(
            CalcResult.design_run_id == run.id))).all()
    }
    problems += [f"{name} has no result" for name in sorted(REQUIRED_DISCIPLINES) if not stored.get(name)]
    if (await db.scalar(select(BOQItem.id).where(BOQItem.design_run_id == run.id).limit(1))) is None:
        problems.append("The run has no BOQ rows")
    geometry = (run.input_snapshot or {}).get("architecture_geometry")
    if not isinstance(geometry, dict) or not geometry.get("rooms"):
        problems.append("The run has no frozen room geometry")
    return problems


@register_gate("DOCUMENTS")
async def _documents(db: AsyncSession, context: GateContext) -> list[str]:
    from app.models.drawing_export import ExportBatch
    from app.services.exports import DOCUMENT_GENERATORS
    from app.services.package_bundles import _load_export_index

    if context.run is None:
        return ["No design run exists for this draft"]
    batch = await db.get(ExportBatch, context.run.id, populate_existing=True)
    if batch is None:
        return ["No document batch exists for this draft"]
    if batch.status in {"cancelled", "expired"}:
        return [f"The document batch is {batch.status}"]
    # A reader may ask for one document again, which starts a batch of its own. Every file of
    # this run comes from the same frozen design, so files of its earlier batches count too.
    issued = await _load_export_index(db, context.run.id)
    return [f"{code} was not issued" for code in DOCUMENT_GENERATORS
            if code not in issued and code not in RECORD_ONLY_DOCUMENTS]


@register_gate("SWITCH_DOOR")
async def _switch_door(db: AsyncSession, context: GateContext) -> list[str]:
    from app.models.geometry_runtime import ElectricalDevicePlacement
    from app.services.electrical_placement_model import switch_door_problems

    if context.run is None:
        return ["No design run exists for this draft"]
    geometry = (context.run.input_snapshot or {}).get("architecture_geometry") or {}
    table = ElectricalDevicePlacement
    # Stair switches belong to a landing, not to a room. The electrical gate reviews them.
    switches = (await db.execute(select(
        table.label, table.room_id, table.x_m, table.y_m, table.host_wall_segment_id, table.mounting_height_m,
        table.properties,
    ).where(table.design_run_id == context.run.id, table.device_type == "switch", table.room_id.is_not(None)))
    ).mappings().all()
    if not switches:
        return ["The run has no room switch"]
    lights = (await db.execute(select(table.id, table.room_id, table.x_m, table.y_m).where(
        table.design_run_id == context.run.id, table.device_type == "light"))).mappings().all()
    return switch_door_problems(
        [dict(row) for row in switches], geometry.get("walls") or [], geometry.get("openings") or [],
        {str(row["id"]): dict(row) for row in lights})


@register_gate("PLAN")
async def _plan(db: AsyncSession, context: GateContext) -> list[str]:
    from app.services.plan_review import plan_problems

    source = await context.source(db)
    if context.run is None or source is None:
        return ["The draft or its source run is missing"]
    scene = await context.draft_scene(db)
    return plan_problems(
        (context.run.input_snapshot or {})["architecture_geometry"], scene,
        (source.input_snapshot or {})["architecture_geometry"],
    )


@register_gate("PIPES")
async def _pipes(db: AsyncSession, context: GateContext) -> list[str]:
    from app.api.bim_lapin import _build_scene_for_run
    from app.services.pipe_review import pipe_problems

    source = await context.source(db)
    if context.run is None or source is None:
        return ["The draft or its source run is missing"]
    draft_scene = await context.draft_scene(db)
    source_scene, _ = await _build_scene_for_run(db, source)
    problems, gaps = pipe_problems(draft_scene, source_scene)
    if gaps and not problems:
        raise OpenGap(gaps)
    return problems


def _name_unproved_sheets(gaps: list[str], sheets: dict[str, list[str]], files: list[bytes]) -> list[str]:
    """Say after each sheet why the source run does not account for its missing data.

    ``gaps`` holds one line per open sheet in name order, and keeps that length. ``files`` holds the
    draft's package, then the source run's package when a usable one was found.
    """
    from app.services.drawing_review import missing_source_data

    marker = "no_unresolved_source_markers"
    unproved = {name for name, criteria in sheets.items() if marker in criteria}
    if not unproved:
        return gaps
    if len(files) < 2:
        # The export map also skips a damaged row, so this does not say that none was ever issued.
        reason = "no usable FLR-PLAN-DXF export was found for the source run"
    else:
        now, before = (missing_source_data(package) for package in files)
        if now is None or before is None:
            owner = "draft" if now is None else "source run"
            reason = f"the open sheets of the {owner} do not all wait for named source data alone, so none was matched"
        else:
            unproved = {name for name in unproved if now.get(name, set()) - before.get(name, set())}
            reason = "the source run does not print all of this missing data on the same sheet"
    return [f"{gap} ({marker}: {reason})" if name in unproved else gap
            for name, gap in zip(sorted(sheets), gaps, strict=True)]


@register_gate("DRAWINGS")
async def _drawings(db: AsyncSession, context: GateContext) -> list[str]:
    from app.services.cross_artifact_trace import build_document_parity
    from app.services.drawing_review import MUJI_SHEETS, drawing_problems, inherited_gaps, open_sheets
    from app.services.package_bundles import _load_export_map

    if context.run is None:
        return ["No design run exists for this draft"]
    issued = await _load_export_map(
        db, context.run.id, codes={"SLD", "LOAD-SCHEDULE", "PIPE-LAYOUT", "FLR-PLAN-DXF"},
    )
    parity = build_document_parity(issued)
    previous = await _load_export_map(db, context.source_run_id, codes={"FLR-PLAN-DXF"})
    packages = [issued.get("FLR-PLAN-DXF"), previous.get("FLR-PLAN-DXF")]
    pilot = ((context.run.input_snapshot or {}).get("brief_configuration") or {}).get("pilot_layout") or {}
    expected = MUJI_SHEETS if pilot.get("archetype_id") == "SC-1F-MUJI" else None
    sheets, source = (None if row is None else open_sheets(bytes(row.content or b""), expected=expected)
                      for row in packages)
    problems, gaps = drawing_problems(sheets, source, parity)
    if gaps and not problems:
        files = [bytes(row.content or b"") for row in packages if row is not None]
        known = inherited_gaps(*files) if len(files) == 2 else []
        if sheets and not known:
            gaps = _name_unproved_sheets(gaps, sheets, files)
        raise OpenGap(known or gaps, inherited=bool(known))
    return problems


async def _price_rows(db: AsyncSession, run_id: uuid.UUID) -> list[dict[str, Any]]:
    table = BOQItem
    return [dict(row) for row in (await db.execute(select(
        table.description, table.quantity, table.unit_price_thb, table.total_price_thb, table.price_snapshot,
    ).where(table.design_run_id == run_id))).mappings()]


@register_gate("PRICE")
async def _price(db: AsyncSession, context: GateContext) -> list[str]:
    from app.services.exports import ExportService, _build_generator_input
    from app.services.generators.estimate_review import estimate_review
    from app.services.generators.estimate_scope import owner_pending_finishes, pending_items
    from app.services.price_review import compare_prices, pending_review_problems, price_problems

    source = await context.source(db)
    if context.run is None or source is None:
        return ["The draft or its source run is missing"]
    boq, _ = await _outputs(db, context, "boq")
    rows = await _price_rows(db, context.run.id)
    problems, gaps = price_problems(
        boq.get("items") or [], rows, (context.run.input_snapshot or {}).get("preliminary_boq_parameter_register") or [])
    data = _build_generator_input(*await ExportService()._load_generation_data(
        db, context.run.id, authorized_run=context.run))
    report = estimate_review(data)
    finishes = owner_pending_finishes(data, pending_items(data.spec_json, "architecture", boq.get("items") or []))
    problems += pending_review_problems(data.spec_json.get("preliminary_boq_parameter_register") or [], finishes, report)
    if report["conflicts"] or report["unmatched_ids"] or report["run"] != str(context.run.id):
        problems.append("Price review is incomplete or belongs to another run")
    if context.run.price_book_id != source.price_book_id:
        problems.append("The draft uses another price book")
    elif moved := compare_prices(await _price_rows(db, source.id), rows)["price_thb"]:
        problems.append(f"Rates changed by {moved} THB although the price book is the same")
    # This gate checks correct disclosure. Coverage remains explicit on the estimate.
    if not rows and not problems:
        raise OpenGap(gaps or ["No priced measurements"])
    return problems


async def _outputs(db: AsyncSession, context: GateContext, discipline: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the discipline result of the draft run and of its source run."""
    if context.run is None:
        raise LookupError("No design run exists for this draft")
    found = {
        row.design_run_id: row.output_data for row in (await db.execute(select(
            CalcResult.design_run_id, CalcResult.output_data,
        ).where(CalcResult.design_run_id.in_([context.run.id, context.source_run_id]),
                CalcResult.discipline == discipline))).all()
    }
    return found[context.run.id], found[context.source_run_id]


@register_gate("ELECTRICAL")
async def _electrical(db: AsyncSession, context: GateContext) -> list[str]:
    from app.services.electrical_review import electrical_problems

    problems, gaps = electrical_problems(*await _outputs(db, context, "electrical"))
    if gaps and not problems:
        # A height that the source run did not lack is already a problem above.
        raise OpenGap(gaps, inherited=True)
    return problems


@register_gate("STRUCTURE")
async def _structure(db: AsyncSession, context: GateContext) -> list[str]:
    from app.services.structure_review import failed_members, frame_changes, load_problems

    civil, source_civil = await _outputs(db, context, "civil")
    source = await context.source(db)
    if context.run is None or source is None:
        return ["The draft or its source run is missing"]
    before, after = ((run.input_snapshot or {})["architecture_geometry"] for run in (source, context.run))
    failed_now, failed_before = failed_members(civil), failed_members(source_civil)
    problems = [f"{name} moved" for name in frame_changes(before, after)] + load_problems(civil, after)
    problems += [f"{name} no longer passes its check" for name in sorted(failed_now - failed_before)]
    if failed_now and not problems:
        raise OpenGap([f"{name} did not pass its check" for name in sorted(failed_now)])
    return problems


def viewer_problems(context: GateContext, scene: dict[str, Any], viewer: dict[str, Any]) -> list[str]:
    """Inspect the serialized geometry the browser consumes, scoped to this exact draft."""
    from collections import Counter
    import math

    if context.run is None:
        return ["No draft run for the viewer"]
    lineage = viewer.get("lineage") or {}
    if (viewer.get("project_id") != str(context.project_id) or context.run.project_id != context.project_id
            or context.run.spec_id != context.spec_id or lineage.get("spec_id") != str(context.spec_id)
            or lineage.get("design_run_id") != str(context.run.id) or lineage != scene["lineage"]):
        return ["Viewer belongs to a different project, spec or run"]
    geometry = (context.run.input_snapshot or {})["architecture_geometry"]
    rooms = {str(row["id"]) for row in geometry["rooms"]}
    if not rooms or Counter(s["room_id"] for s in scene["spaces"]) != Counter(rooms):
        return ["Viewer room inventory differs from the draft"]
    surfaces = viewer.get("surfaces") or {}
    if (not surfaces or not any(name.startswith("roof/") for name in surfaces)
            or any(not coords or len(coords) % 9 or not all(
                type(v) in (int, float) and math.isfinite(v) for v in coords
            ) for coords in surfaces.values())):
        return ["Missing or incomplete viewer surfaces"]
    if not viewer.get("storeys") or {s["id"] for s in viewer["storeys"]} != {str(f["id"]) for f in geometry["floors"]}:
        return ["Viewer storeys differ from the draft"]
    visible = set()
    for name, ranges in viewer["element_ranges"].items():
        end = 0
        for row in ranges:
            start, count = row["start"], row["count"]
            if (type(start) is not int or type(count) is not int or start < end or count <= 0
                    or (start + count) * 9 > len(surfaces.get(name, []))):
                return ["Viewer element range is outside the rendered triangles"]
            end = start + count
            if name.startswith("roof/"):
                visible.add(row["id"])
    if any(p["id"] not in visible for p in scene.get("roof_details") or []):
        return ["A drafted roof component is missing from the viewer"]
    axes = viewer["layers"]["xyz"] + viewer["layers"]["xy"]
    pipes = {p["id"]: p for p in scene["sanitary"]["pipes"]}
    if (not axes or len(pipes) != len(scene["sanitary"]["pipes"])
            or Counter(p["id"] for p in axes) != Counter(pipes.keys())
            or any(p["points"] != [list(pt) for pt in pipes[p["id"]]["points"]]
                   or p["basis"] != pipes[p["id"]]["basis"] for p in axes)
            or any((p["basis"] == "source_xyz_centerline") != (layer == "xyz")
                   for layer in ("xyz", "xy") for p in viewer["layers"][layer])):
        return ["Viewer pipes differ from the draft"]
    return []


def preview_problems(context: GateContext, viewer: dict[str, Any], content: bytes, metadata: dict[str, Any]) -> list[str]:
    """Verify actual images on the draft's issued A-12 pages before the active spec changes."""
    from hashlib import sha256

    import pymupdf

    if context.run is None:
        return ["No draft for the preview"]
    floors = sorted(viewer["storeys"], key=lambda row: int(row["floor_number"]))
    if metadata.get("preview_binding") != {
        "project": str(context.project_id), "spec": str(context.spec_id),
        "run": str(context.run.id), "sha256": sha256(content).hexdigest(),
        "cut_storeys": [str(s["id"]) for s in floors],
    }:
        return ["The rendered A-12 preview is missing or belongs to another revision"]
    layers, counts = viewer["layers"], metadata.get("coordination_counts") or {}
    for key, layer in (("pipes_xyz", "xyz"), ("pipes_xy", "xy"), ("power", "power"), ("lighting", "lighting")):
        if counts.get(key) != len(layers[layer]):
            return [f"The A-12 preview differs from the viewer for {layer}"]
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        if pdf.page_count != metadata.get("sheet_count") or pdf.page_count < 4:
            return ["Incomplete A-12 preview"]
        for index, page in enumerate(pdf):
            images = [image for image in page.get_image_info() if min(image["width"], image["height"]) >= 200]
            if len(images) < (len(floors) if index == 0 else 1):
                return [f"Missing rendered view on A-12 page {index + 1}"]
    return []


@register_gate("VIEWER")
async def _viewer(db: AsyncSession, context: GateContext) -> list[str]:
    import json

    from starlette.concurrency import run_in_threadpool

    from app.api.bim_lapin import _viewer_response
    from app.services.package_bundles import _load_export_map

    if context.run is None:
        return ["No draft run for the viewer"]
    scene = await context.draft_scene(db)
    response = await run_in_threadpool(_viewer_response, scene, context.run.project_id)
    viewer = json.loads(bytes(response.body))
    if problems := viewer_problems(context, scene, viewer):
        return problems
    preview = (await _load_export_map(db, context.run.id, codes={"A-12"})).get("A-12")
    if preview is None or preview.project_id != context.project_id or preview.design_run_id != context.run.id:
        return ["Missing A-12 preview for this draft"]
    return await run_in_threadpool(preview_problems, context, viewer, bytes(preview.content or b""),
                                   preview.export_metadata or {})
