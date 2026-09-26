"""Final Phase 28I acceptance aggregator.

Semantic markers remain useful anti-omission evidence, but they can never stand
in for truth, drafting, native AutoCAD, or human editability evidence.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import zipfile
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence, cast

import ezdxf
from ezdxf import bbox
from pypdf import PdfReader

from app.services.generators.drawing_conventions import APPID_SCAFFOLD, WET_ROOM_CONTEXT_MARGIN_MM
from app.services.generators.drawing_set_model import drawing_set_semantic_hash


SCHEMA = "scaffold.cad_acceptance_verdict/1"
MINIMUM_DRAFTING_SCORE = 80.0
REQUIRED_TRUTH_SCORE = 100.0
DISCIPLINE_TRUTH_SCHEMA = "scaffold.cad_discipline_truth/1"
_FORBIDDEN_PROXY_ENTITY_TYPES = {
    "DWFUNDERLAY",
    "IMAGE",
    "OLEFRAME",
    "PDFUNDERLAY",
    "UNDERLAY",
}
_VISIBLE_UUID_PATTERN = re.compile(
    r"(?<![0-9A-F])(?:[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12})(?![0-9A-F])",
    re.IGNORECASE,
)
_VISIBLE_DIGEST_PATTERN = re.compile(r"(?<![0-9A-F])[0-9A-F]{16,}(?![0-9A-F])", re.IGNORECASE)
_EXPECTED_ID_KEYS = {
    "architecture": {"rooms": "room_id", "openings": "opening_id"},
    "electrical": {"circuits": "circuit_id"},
    "sanitary": {"fixtures": "fixture_id", "routes": "route_id"},
}
_ALLOWED_SOURCE_LAYER_PREFIXES = {
    # The architectural package carries the site/civil context sheet.  C-*
    # source layers are therefore allowed only when their projected entities
    # are still tagged with the architecture discipline and source sheet.
    "architecture": ("A-", "C-", "X-"),
    "electrical": ("A-", "E-", "X-"),
    # The v2 discipline package renders plumbing on P-* and structural on S-*.
    # ``source_layer`` preserves legacy floor-DXF provenance (S-* plumbing and
    # C-* structural) during the one-release transition, so both source and
    # target prefixes are legitimate lineage values here.
    "sanitary": ("A-", "P-", "S-", "X-"),
    "structural": ("A-", "S-", "C-", "X-"),
}
_REQUIRED_TITLEBLOCK_ATTRIBUTES = {
    "PROJECT_CODE",
    "PROJECT_NAME",
    "SHEET_NUMBER",
    "DRAWING_TITLE",
    "SCALE",
    "AUDIT_TAG",
    "DESIGN_RUN_ID",
    "EXPORT_ID",
    "SOURCE_STATUS",
    "LOD_STATUS",
}
_REQUIRED_CONTRACT_XDATA = {
    "cad_sheet_id",
    "discipline",
    "drawing_model_hash",
    "project_id",
    "spec_id",
    "design_run_id",
    "export_id",
    "spec_version",
    "formula_manifest",
    "standards_versions",
}
_ELECTRICAL_EXACT_FIELDS: dict[str, str] = {
    "circuit_id": "text",
    "circuit_no": "int",
    "description": "text",
    "load_type": "text",
    "phase": "text",
    "poles": "int",
    "load_va": "float",
    "demand_load_va": "float",
    "current_a": "float",
    "breaker_type": "text",
    "breaker_a": "float",
    "ic_ka": "float",
    "wire_size_mm2": "float",
    "conductor_count": "int",
    "ground_wire_mm2": "float",
    "wire_label": "text",
    "conduit_label": "text",
    "conduit_size_mm": "float",
    "route_length_m": "optional_float",
    "voltage_drop_pct": "optional_float",
    "demand_factor": "float",
    "rcd_type": "text",
    "requires_rcd": "bool",
    "source_status": "text",
}
_SANITARY_FIXTURE_EXACT_FIELDS: dict[str, str] = {
    "fixture_id": "text",
    "fixture_type": "text",
    "room_id": "text",
    "drain_size_mm": "float",
    "supply_size_mm": "float",
    "vent_size_mm": "float",
    "dfu": "float",
    "wsfu": "float",
    "slope_label": "text",
    "source_status": "text",
}
_SANITARY_ROUTE_EXACT_FIELDS: dict[str, str] = {
    "route_id": "text",
    "route_type": "text",
    "diameter_mm": "float",
    "slope_percent": "optional_float",
    "fixture_id": "optional_text",
    "material": "text",
    "direction_label": "text",
    "floor_number": "optional_int",
    "start_floor_number": "optional_int",
    "end_floor_number": "optional_int",
    "source_status": "text",
}


@dataclass(frozen=True)
class CadGateResult:
    gate: str
    verdict: str
    score: float | None = None
    reasons: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()

    @classmethod
    def pass_(
        cls,
        gate: str,
        *,
        score: float | None = None,
        evidence_refs: Sequence[str] = (),
    ) -> CadGateResult:
        return cls(
            gate=gate,
            verdict="PASS",
            score=score,
            evidence_refs=tuple(evidence_refs),
        )

    @classmethod
    def fail(
        cls,
        gate: str,
        *reasons: str,
        score: float | None = None,
        evidence_refs: Sequence[str] = (),
    ) -> CadGateResult:
        return cls(
            gate=gate,
            verdict="FAIL",
            score=score,
            reasons=tuple(reason for reason in reasons if reason),
            evidence_refs=tuple(evidence_refs),
        )

    @classmethod
    def needs_evidence(
        cls,
        gate: str,
        *reasons: str,
        score: float | None = None,
    ) -> CadGateResult:
        return cls(
            gate=gate,
            verdict="NEEDS_EVIDENCE",
            score=score,
            reasons=tuple(reason for reason in reasons if reason),
        )


@dataclass(frozen=True)
class CadDraftingSheetResult:
    sheet_id: str
    score: float
    category_scores: Mapping[str, float]
    evidence_refs: tuple[str, ...] = ()


@dataclass(frozen=True)
class CadAcceptanceVerdict:
    schema: str
    verdict: str
    semantic_presence_score: float | None
    gate_results: tuple[CadGateResult, ...]
    drafting_sheets: tuple[CadDraftingSheetResult, ...]
    blocking_gates: tuple[str, ...]
    failure_reasons: tuple[str, ...]
    unverified_items: tuple[str, ...]

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "verdict": self.verdict,
            "semantic_presence_score": self.semantic_presence_score,
            "gate_results": [asdict(result) for result in self.gate_results],
            "drafting_sheets": [
                {
                    "sheet_id": sheet.sheet_id,
                    "score": sheet.score,
                    "category_scores": dict(sheet.category_scores),
                    "evidence_refs": list(sheet.evidence_refs),
                }
                for sheet in self.drafting_sheets
            ],
            "blocking_gates": list(self.blocking_gates),
            "failure_reasons": list(self.failure_reasons),
            "unverified_items": list(self.unverified_items),
        }


def _drafting_gate(
    sheets: tuple[CadDraftingSheetResult, ...],
) -> CadGateResult:
    if not sheets:
        return CadGateResult.needs_evidence(
            "drafting",
            "No rendered-sheet drafting evidence was supplied.",
        )
    failures: list[str] = []
    for sheet in sheets:
        if sheet.score < MINIMUM_DRAFTING_SCORE:
            failures.append(
                f"{sheet.sheet_id}: sheet score {sheet.score:g} is below 80"
            )
        if not sheet.category_scores:
            failures.append(f"{sheet.sheet_id}: category scores are missing")
            continue
        for category, score in sorted(sheet.category_scores.items()):
            if score < MINIMUM_DRAFTING_SCORE:
                failures.append(
                    f"{sheet.sheet_id}: {category} score {score:g} is below 80"
                )
    if failures:
        return CadGateResult.fail(
            "drafting",
            *failures,
            score=min(sheet.score for sheet in sheets),
        )
    return CadGateResult.pass_(
        "drafting",
        score=min(sheet.score for sheet in sheets),
        evidence_refs=tuple(
            reference
            for sheet in sheets
            for reference in sheet.evidence_refs
        ),
    )


def aggregate_cad_acceptance(
    *,
    semantic_presence: CadGateResult | None,
    truth: CadGateResult | None,
    drafting_sheets: Sequence[CadDraftingSheetResult],
    native: CadGateResult | None,
    human: CadGateResult | None,
    hard_failures: Sequence[str] = (),
) -> CadAcceptanceVerdict:
    """Aggregate independent gates without averaging away a hard failure."""

    sheets = tuple(drafting_sheets)
    drafting = _drafting_gate(sheets)
    required: tuple[tuple[str, CadGateResult | None], ...] = (
        ("truth", truth),
        ("drafting", drafting),
        ("native", native),
        ("human", human),
    )
    results: list[CadGateResult] = []
    blocking: list[str] = []
    failures = [reason for reason in hard_failures if reason]
    unverified: list[str] = []

    if semantic_presence is not None:
        results.append(semantic_presence)

    for gate_name, result in required:
        if result is None:
            result = CadGateResult.needs_evidence(
                gate_name,
                f"{gate_name} evidence is missing",
            )
        if gate_name == "truth" and result.verdict == "PASS":
            if result.score is None or result.score < REQUIRED_TRUTH_SCORE:
                result = CadGateResult.fail(
                    "truth",
                    "Truth gate must prove 100% exact parity.",
                    score=result.score,
                    evidence_refs=result.evidence_refs,
                )
        results.append(result)
        if result.verdict != "PASS":
            blocking.append(gate_name)
            if result.verdict == "FAIL":
                failures.extend(result.reasons or (f"{gate_name} gate failed",))
            else:
                unverified.extend(
                    result.reasons or (f"{gate_name} evidence is missing",)
                )

    if hard_failures:
        blocking.append("hard_failures")

    verdict = "FAIL" if failures else "NEEDS_EVIDENCE" if blocking else "PASS"
    semantic_score = semantic_presence.score if semantic_presence is not None else None
    return CadAcceptanceVerdict(
        schema=SCHEMA,
        verdict=verdict,
        semantic_presence_score=semantic_score,
        gate_results=tuple(results),
        drafting_sheets=sheets,
        blocking_gates=tuple(dict.fromkeys(blocking)),
        failure_reasons=tuple(failures),
        unverified_items=tuple(unverified),
    )


def _json_mapping(bundle: Mapping[str, bytes], path: str) -> Mapping[str, Any]:
    content = bundle.get(path)
    if content is None:
        raise ValueError(f"Required CAD proof is missing: {path}")
    try:
        payload = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"CAD proof is not valid JSON: {path}") from exc
    if not isinstance(payload, Mapping):
        raise ValueError(f"CAD proof must be an object: {path}")
    return payload


def _proof_bytes(
    archive: zipfile.ZipFile,
    *,
    path: str,
    expected_sha256: str,
) -> bytes:
    if not path or path not in archive.namelist():
        raise ValueError(f"Required CAD proof is missing: {path or '<empty path>'}")
    content = archive.read(path)
    actual_sha256 = hashlib.sha256(content).hexdigest()
    if not expected_sha256 or actual_sha256 != expected_sha256:
        raise ValueError(
            f"CAD proof hash mismatch for {path}: "
            f"expected {expected_sha256 or '<missing>'}, got {actual_sha256}"
        )
    return content


def _proof_json(content: bytes, *, path: str) -> Mapping[str, Any]:
    try:
        payload = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"CAD proof is not valid JSON: {path}") from exc
    if not isinstance(payload, Mapping):
        raise ValueError(f"CAD proof must be an object: {path}")
    return payload


def _semantic_ids(
    rows: Sequence[object],
    *keys: str,
) -> list[str]:
    values: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        value = next((row.get(key) for key in keys if row.get(key)), None)
        if value is not None:
            values.add(str(value))
    return sorted(values)


def _point_rows(value: object) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return points
    for point in value:
        if (
            isinstance(point, Sequence)
            and not isinstance(point, (str, bytes))
            and len(point) >= 2
        ):
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
    return points


def _bounds(points: Sequence[tuple[float, float]]) -> dict[str, float] | None:
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    min_x = min(xs)
    min_y = min(ys)
    max_x = max(xs)
    max_y = max(ys)
    return {
        "min_x": min_x,
        "min_y": min_y,
        "max_x": max_x,
        "max_y": max_y,
        "width": max_x - min_x,
        "depth": max_y - min_y,
    }


def _wet_core_side(floor: Mapping[str, Any]) -> str:
    rooms = floor.get("rooms")
    room_rows = rooms if isinstance(rooms, list) else []
    reference_bounds = _bounds(_point_rows(floor.get("footprint")))
    if reference_bounds is None:
        # Some valid DrawingSets do not claim a first-class footprint. Room
        # polygons are still source-bound geometry and provide an honest frame
        # for checking whether the requested wet-core variant was materialized.
        reference_bounds = _bounds(
            [
                point
                for room in room_rows
                if isinstance(room, Mapping)
                for point in _point_rows(room.get("boundary_vertices"))
            ]
        )
    if reference_bounds is None:
        return "unknown"
    center_x = (reference_bounds["min_x"] + reference_bounds["max_x"]) / 2.0
    room_sides: set[str] = set()
    for room in room_rows:
        if not isinstance(room, Mapping):
            continue
        room_type = str(room.get("room_type") or room.get("type") or "").lower()
        if room_type not in {"bathroom", "toilet", "wc", "restroom"}:
            continue
        room_bounds = _bounds(_point_rows(room.get("boundary_vertices")))
        if room_bounds is None:
            room_sides.add("unknown")
            continue
        room_center_x = (room_bounds["min_x"] + room_bounds["max_x"]) / 2.0
        if room_center_x < center_x - 1.0:
            room_sides.add("left")
        elif room_center_x > center_x + 1.0:
            room_sides.add("right")
        else:
            room_sides.add("center")
    if not room_sides:
        return "none"
    if len(room_sides) == 1:
        return next(iter(room_sides))
    return "mixed"


def extract_cad_package_truth_facts(package_bytes: bytes) -> dict[str, Any]:
    """Recompute spatial/count facts from the exact CAD ZIP proof bytes.

    This is an acceptance oracle, not a renderer. It rejects proof hash,
    lineage, model-hash, ID-set, and count drift before returning facts used by
    live variation tests.
    """

    try:
        archive = zipfile.ZipFile(io.BytesIO(package_bytes))
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError("CAD package is not a readable ZIP archive") from exc
    with archive:
        if "manifest.json" not in archive.namelist():
            raise ValueError("CAD package is missing manifest.json")
        manifest = _proof_json(archive.read("manifest.json"), path="manifest.json")
        drawing_manifest = manifest.get("drawing_set")
        package_manifest = manifest.get("cad_package_contract")
        if not isinstance(drawing_manifest, Mapping) or not isinstance(
            package_manifest, Mapping
        ):
            raise ValueError("CAD manifest is missing drawing/package proof bindings")

        drawing_paths = drawing_manifest.get("proofs")
        drawing_hashes = drawing_manifest.get("proof_hashes")
        package_paths = package_manifest.get("proofs")
        package_hashes = package_manifest.get("proof_hashes")
        if not all(
            isinstance(value, Mapping)
            for value in (drawing_paths, drawing_hashes, package_paths, package_hashes)
        ):
            raise ValueError("CAD manifest proof paths/hashes are incomplete")
        drawing_paths = cast(Mapping[str, Any], drawing_paths)
        drawing_hashes = cast(Mapping[str, Any], drawing_hashes)
        package_paths = cast(Mapping[str, Any], package_paths)
        package_hashes = cast(Mapping[str, Any], package_hashes)

        proof_specs = {
            "drawing_model": (
                str(drawing_paths.get("model") or ""),
                str(drawing_hashes.get("model") or ""),
            ),
            "package_contract": (
                str(package_paths.get("package_contract") or ""),
                str(package_hashes.get("package_contract") or ""),
            ),
            "truth_manifest": (
                str(package_paths.get("truth_manifest") or ""),
                str(package_hashes.get("truth_manifest") or ""),
            ),
        }
        proof_payloads: dict[str, Mapping[str, Any]] = {}
        proof_sha256: dict[str, str] = {}
        for name, (path, expected_sha256) in proof_specs.items():
            content = _proof_bytes(
                archive,
                path=path,
                expected_sha256=expected_sha256,
            )
            proof_payloads[name] = _proof_json(content, path=path)
            proof_sha256[name] = hashlib.sha256(content).hexdigest()

    drawing_model = proof_payloads["drawing_model"]
    package_contract = proof_payloads["package_contract"]
    truth_manifest = proof_payloads["truth_manifest"]
    model_hashes = {
        str(drawing_manifest.get("model_hash") or ""),
        str(drawing_model.get("model_hash") or ""),
        str(package_contract.get("drawing_model_hash") or ""),
        str(truth_manifest.get("drawing_model_hash") or ""),
    }
    if len(model_hashes) != 1 or "" in model_hashes:
        raise ValueError(f"CAD drawing model hash drift: {sorted(model_hashes)}")
    drawing_model_hash = next(iter(model_hashes))

    expected_lineage = {
        key: str(manifest.get(key) or "")
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    }
    for proof_name, payload in proof_payloads.items():
        lineage = payload.get("lineage")
        if not isinstance(lineage, Mapping):
            raise ValueError(f"{proof_name} is missing lineage")
        actual_lineage = {key: str(lineage.get(key) or "") for key in expected_lineage}
        if actual_lineage != expected_lineage:
            raise ValueError(
                f"CAD lineage drift in {proof_name}: "
                f"expected {expected_lineage}, got {actual_lineage}"
            )

    composition = drawing_model.get("composition")
    if not isinstance(composition, Mapping):
        raise ValueError("DrawingSet proof is missing composition")
    floors_value = composition.get("floors")
    floors = [row for row in floors_value if isinstance(row, Mapping)] if isinstance(floors_value, list) else []
    floor_numbers = sorted({int(row.get("floor_number") or 0) for row in floors})
    declared_floor_counts = {
        int(manifest.get("floor_count") or 0),
        int(composition.get("floor_count") or 0),
        len(floor_numbers),
    }
    if len(declared_floor_counts) != 1 or 0 in declared_floor_counts:
        raise ValueError(
            f"CAD floor-count drift: {sorted(declared_floor_counts)}"
        )

    floor_rooms: list[Mapping[str, Any]] = [
        room
        for floor in floors
        for room in _rows(floor.get("rooms"))
    ]
    floor_openings: list[Mapping[str, Any]] = [
        opening
        for floor in floors
        for opening in _rows(floor.get("openings"))
    ]
    collections = {
        "rooms": _semantic_ids(floor_rooms, "id"),
        "openings": _semantic_ids(floor_openings, "id"),
        "circuits": _semantic_ids(
            _rows(composition.get("devices")),
            "circuit_id",
        ),
        "fixtures": _semantic_ids(
            _rows(composition.get("fixtures")),
            "fixture_id",
            "plumbing_fixture_id",
            "id",
        ),
        "routes": _semantic_ids(
            _rows(composition.get("routes")),
            "source_route_id",
            "route_id",
        ),
    }
    truth_id_sets = truth_manifest.get("exact_id_sets")
    truth_counts = truth_manifest.get("exact_counts")
    if not isinstance(truth_id_sets, Mapping) or not isinstance(
        truth_counts, Mapping
    ):
        raise ValueError("CAD truth manifest is missing exact IDs/counts")
    for collection_name, ids in collections.items():
        expected_ids = sorted(str(value) for value in truth_id_sets.get(collection_name, []))
        if ids != expected_ids:
            raise ValueError(
                f"CAD {collection_name} ID drift: expected {expected_ids}, got {ids}"
            )
        if int(truth_counts.get(collection_name, -1)) != len(ids):
            raise ValueError(
                f"CAD {collection_name} count drift: "
                f"expected {truth_counts.get(collection_name)}, got {len(ids)}"
            )

    coordinate = package_contract.get("coordinate_system")
    if not isinstance(coordinate, Mapping):
        raise ValueError("CAD package contract is missing coordinate_system")
    file_rows = package_contract.get("files")
    target_files = sorted(
        str(row.get("file_name"))
        for row in file_rows if isinstance(row, Mapping) and row.get("file_name")
    ) if isinstance(file_rows, list) else []
    manifest_targets = sorted(
        str(value) for value in package_manifest.get("target_files", [])
    )
    if target_files != manifest_targets:
        raise ValueError(
            f"CAD discipline target drift: expected {manifest_targets}, got {target_files}"
        )

    floor_geometry = [
        {
            "floor_number": int(floor.get("floor_number") or 0),
            "footprint": floor.get("footprint") or [],
            "rooms": [
                {
                    "id": str(room.get("id") or ""),
                    "room_type": str(room.get("room_type") or room.get("type") or ""),
                    "boundary_vertices": room.get("boundary_vertices") or [],
                }
                for room in _rows(floor.get("rooms"))
            ],
        }
        for floor in sorted(floors, key=lambda row: int(row.get("floor_number") or 0))
    ]
    floor_geometry_hash = hashlib.sha256(
        json.dumps(
            floor_geometry,
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    site_boundary = composition.get("site_boundary")
    site_vertices = (
        _point_rows(site_boundary.get("vertices"))
        if isinstance(site_boundary, Mapping)
        else []
    )
    site_bounds = _bounds(site_vertices)
    spatial_contract_hash = hashlib.sha256(
        json.dumps(
            {
                "coordinate_system": dict(coordinate),
                "floor_geometry": floor_geometry,
                "site_boundary": site_vertices,
            },
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    bathroom_count = sum(
        str(room.get("room_type") or room.get("type") or "").lower()
        in {"bathroom", "toilet", "wc", "restroom"}
        for room in floor_rooms
    )
    return {
        "schema": "scaffold.cad_package_truth_facts/1",
        "package_sha256": hashlib.sha256(package_bytes).hexdigest(),
        "proof_sha256": proof_sha256,
        "drawing_model_hash": drawing_model_hash,
        "floor_geometry_hash": floor_geometry_hash,
        "spatial_contract_hash": spatial_contract_hash,
        "coordinate_contract": dict(coordinate),
        "floor_count": len(floor_numbers),
        "floor_numbers": floor_numbers,
        "room_count": len(collections["rooms"]),
        "bathroom_count": bathroom_count,
        "wet_core_side_by_floor": {
            str(int(floor.get("floor_number") or 0)): _wet_core_side(floor)
            for floor in floors
        },
        "site_boundary_bbox_mm": site_bounds,
        "target_files": target_files,
        "exact_counts": {key: len(value) for key, value in collections.items()},
        "source_status": str(drawing_model.get("source_status") or ""),
    }


def _xdata_mapping(entity: Any) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        tags = entity.get_xdata(APPID_SCAFFOLD)
    except (AttributeError, ezdxf.DXFValueError):
        return values
    for tag in tags:
        if int(getattr(tag, "code", 0)) != 1000:
            continue
        value = str(getattr(tag, "value", ""))
        delimiter = "=" if "=" in value else ":" if ":" in value else None
        if delimiter is None:
            continue
        key, raw = value.split(delimiter, 1)
        if key and raw:
            values[key] = raw
    return values


def _xdata_markers(entity: Any) -> set[str]:
    try:
        tags = entity.get_xdata(APPID_SCAFFOLD)
    except (AttributeError, ezdxf.DXFValueError):
        return set()
    return {
        str(tag.value)
        for tag in tags
        if int(getattr(tag, "code", 0)) == 1000
        and "=" not in str(tag.value)
        and ":" not in str(tag.value)
    }


def _layout_text(layout: Any) -> tuple[str, ...]:
    values: list[str] = []
    for entity in layout:
        if entity.dxftype() == "TEXT":
            values.append(str(entity.dxf.get("text", "")))
        elif entity.dxftype() == "MTEXT":
            values.append(str(entity.text))
    return tuple(values)


def _visible_layout_identity_values(layout: Any) -> tuple[str, ...]:
    """Return human-visible paper-space strings, excluding hidden attributes.

    Full lineage remains required in title-block attributes and XDATA, but it
    must not leak into the plotted sheet where a reviewer needs readable
    drafting identifiers rather than database keys.
    """

    values: list[str] = []
    for entity in layout:
        if int(entity.dxf.get("invisible", 0)):
            continue
        if entity.dxftype() == "TEXT":
            values.append(str(entity.dxf.get("text", "")))
        elif entity.dxftype() == "MTEXT":
            values.append(str(entity.text))
        elif entity.dxftype() == "INSERT":
            for attribute in entity.attribs:
                if int(attribute.dxf.get("invisible", 0)):
                    continue
                values.append(str(attribute.dxf.get("text", "")))
    return tuple(values)


def _expected_file_contracts(
    package_contract: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    contracts: dict[str, Mapping[str, Any]] = {}
    for row in package_contract.get("files", []):
        if not isinstance(row, Mapping):
            continue
        file_name = str(row.get("file_name") or "")
        if file_name:
            contracts[file_name] = row
    return contracts


def _manifest_file_rows(manifest: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    package = manifest.get("cad_package_contract")
    if not isinstance(package, Mapping):
        return {}
    rows: dict[str, Mapping[str, Any]] = {}
    for row in package.get("discipline_files", []):
        if not isinstance(row, Mapping):
            continue
        file_name = str(row.get("file_name") or "")
        if file_name:
            rows[file_name] = row
    return rows


def _record_check(
    checks: list[dict[str, Any]],
    errors: list[str],
    *,
    name: str,
    passed: bool,
    error: str,
    evidence: Mapping[str, Any] | None = None,
) -> None:
    checks.append(
        {
            "check": name,
            "pass": passed,
            "evidence": dict(evidence or {}),
        }
    )
    if not passed:
        errors.append(error)


def _verify_package_support_files(
    *,
    package_contract: Mapping[str, Any],
    package_meta: Mapping[str, Any],
    proof_paths: Mapping[str, Any],
    lineage: Mapping[str, str],
    drawing_model_hash: str,
    bundle: Mapping[str, bytes],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    required = {
        str(value)
        for value in package_contract.get("required_package_files", [])
        if str(value)
    }
    missing = sorted(required - set(bundle))
    _record_check(
        checks,
        errors,
        name="required_package_file_set",
        passed=bool(required) and not missing,
        error=f"CAD package is missing required support files: {missing}",
        evidence={"required": sorted(required), "missing": missing},
    )

    standards_root = bundle.get("standards-report.json")
    standards_proof = bundle.get(str(proof_paths.get("standards_report") or ""))
    _record_check(
        checks,
        errors,
        name="standards_report_root_proof_identity",
        passed=standards_root is not None and standards_root == standards_proof,
        error="Root standards-report.json differs from the hashed standards proof",
    )

    trace_content = bundle.get("cross-artifact-trace.json")
    trace_ok = False
    trace_evidence: dict[str, Any] = {}
    if trace_content is not None:
        try:
            trace = json.loads(trace_content)
            declared_hash = str(trace.pop("trace_hash", ""))
            recomputed_hash = hashlib.sha256(
                json.dumps(
                    trace,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=True,
                ).encode("utf-8")
            ).hexdigest()
            entries = trace.get("entries")
            trace_lineage = trace.get("lineage")
            trace_ok = (
                trace.get("schema") == "scaffold.cad_cross_artifact_trace/1"
                and isinstance(trace_lineage, Mapping)
                and all(str(trace_lineage.get(key) or "") == value for key, value in lineage.items())
                and trace.get("drawing_model_hash") == drawing_model_hash
                and isinstance(entries, list)
                and bool(entries)
                and all(
                    isinstance(entry, Mapping)
                    and entry.get("semantic_id")
                    and entry.get("cad_targets")
                    for entry in entries
                )
                and declared_hash == recomputed_hash
            )
            trace_evidence = {
                "entry_count": len(entries) if isinstance(entries, list) else 0,
                "declared_hash": declared_hash,
                "recomputed_hash": recomputed_hash,
                "status": trace.get("status"),
            }
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            trace_evidence = {"parse_error": str(exc)}
    _record_check(
        checks,
        errors,
        name="cad_cross_artifact_trace_integrity",
        passed=trace_ok,
        error="CAD cross-artifact trace is missing, unlinked, empty, or hash-invalid",
        evidence=trace_evidence,
    )

    gap_pdf = bundle.get("assumptions-and-gaps.pdf")
    gap_pdf_ok = False
    gap_pdf_evidence: dict[str, Any] = {}
    if gap_pdf is not None:
        try:
            reader = PdfReader(io.BytesIO(gap_pdf))
            extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
            gap_pdf_ok = (
                bool(reader.pages)
                and "NOT FOR CONSTRUCTION" in extracted
                and lineage["design_run_id"] in extracted
                and drawing_model_hash in extracted
            )
            gap_pdf_evidence = {
                "page_count": len(reader.pages),
                "text_chars": len(extracted),
            }
        except Exception as exc:  # pypdf exposes multiple parser exception types.
            gap_pdf_evidence = {"parse_error": str(exc)}
    _record_check(
        checks,
        errors,
        name="assumptions_and_gaps_pdf_integrity",
        passed=gap_pdf_ok,
        error="Assumptions/gaps PDF is missing, unreadable, or lacks package lineage/watermark",
        evidence=gap_pdf_evidence,
    )

    support_manifest = package_meta.get("support_files")
    support_rows = (
        support_manifest.get("files")
        if isinstance(support_manifest, Mapping)
        else None
    )
    support_ok = isinstance(support_rows, list) and bool(support_rows)
    support_evidence: list[dict[str, Any]] = []
    if isinstance(support_rows, list):
        for row in support_rows:
            if not isinstance(row, Mapping):
                support_ok = False
                continue
            path = str(row.get("package_path") or "")
            content = bundle.get(path)
            actual_sha = hashlib.sha256(content).hexdigest() if content is not None else ""
            signature_ok = bool(
                content
                and (
                    (path.endswith(".dws") and content.startswith(b"AC10"))
                    or (
                        path.endswith(".ctb")
                        and content.startswith(b"PIAFILEVERSION_2.0,CTBVER1")
                    )
                )
            )
            row_ok = (
                content is not None
                and actual_sha == str(row.get("sha256") or "")
                and len(content) == int(row.get("bytes") or 0)
                and signature_ok
            )
            support_ok = support_ok and row_ok
            support_evidence.append(
                {
                    "path": path,
                    "sha256": actual_sha,
                    "bytes": len(content) if content is not None else 0,
                    "pass": row_ok,
                }
            )
    _record_check(
        checks,
        errors,
        name="native_cad_support_assets",
        passed=support_ok,
        error="DWS/CTB support assets are missing, hash-invalid, or not native formats",
        evidence={"files": support_evidence},
    )


def _exact_semantic_ids(document: Any, key: str) -> set[str]:
    return {
        value
        for entity in document.modelspace()
        if (value := _xdata_mapping(entity).get(key))
    }


def _rows(value: Any) -> list[Mapping[str, Any]]:
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, Mapping)]


def _expected_by_semantic_id(
    rows: Sequence[Mapping[str, Any]],
    id_key: str,
    field_names: Sequence[str],
) -> tuple[dict[str, Mapping[str, Any]], list[str]]:
    expected: dict[str, Mapping[str, Any]] = {}
    conflicts: list[str] = []
    for row in rows:
        semantic_id = str(row.get(id_key) or "")
        if not semantic_id:
            continue
        previous = expected.get(semantic_id)
        if previous is not None and any(
            previous.get(field_name) != row.get(field_name)
            for field_name in field_names
        ):
            conflicts.append(semantic_id)
            continue
        expected[semantic_id] = row
    return expected, sorted(set(conflicts))


def _typed_equal(expected: Any, actual: str | None, kind: str) -> bool:
    optional = kind.startswith("optional_")
    base_kind = kind.removeprefix("optional_")
    if expected is None or (optional and expected == ""):
        return actual in (None, "")
    if actual is None:
        return False
    try:
        if base_kind == "float":
            return abs(float(expected) - float(actual)) <= 1e-6
        if base_kind == "int":
            return int(expected) == int(actual)
        if base_kind == "bool":
            normalized = str(actual).strip().lower()
            if normalized not in {"true", "false"}:
                return False
            return bool(expected) is (normalized == "true")
    except (TypeError, ValueError):
        return False
    return str(expected) == actual


def _actual_field_name(expected_field: str) -> str:
    return {
        "route_type": "type",
    }.get(expected_field, expected_field)


def _verify_exact_entity_fields(
    *,
    document: Any,
    file_name: str,
    composition_rows: Sequence[Mapping[str, Any]],
    marker: str | Sequence[str],
    id_key: str,
    field_types: Mapping[str, str],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    markers = {marker} if isinstance(marker, str) else set(marker)
    marker_label = "/".join(sorted(markers))
    expected, conflicts = _expected_by_semantic_id(
        composition_rows,
        id_key,
        tuple(field_types),
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:{id_key}:source_model_consistency",
        passed=not conflicts,
        error=f"{file_name} source model has conflicting rows for {id_key}: {conflicts}",
        evidence={"conflicting_ids": conflicts},
    )
    actual: dict[str, list[dict[str, str]]] = {}
    for entity in document.modelspace():
        if not (_xdata_markers(entity) & markers):
            continue
        data = _xdata_mapping(entity)
        semantic_id = data.get(id_key)
        if semantic_id:
            actual.setdefault(semantic_id, []).append(data)

    _record_check(
        checks,
        errors,
        name=f"{file_name}:{id_key}:exact_field_entity_set",
        passed=set(actual) == set(expected),
        error=(
            f"{file_name} {marker_label} entity set differs: "
            f"missing={sorted(set(expected) - set(actual))}, "
            f"unexpected={sorted(set(actual) - set(expected))}"
        ),
        evidence={
            "expected_ids": sorted(expected),
            "actual_ids": sorted(actual),
        },
    )
    mismatches: list[dict[str, Any]] = []
    for semantic_id in sorted(set(expected) & set(actual)):
        expected_row = expected[semantic_id]
        for entity_index, data in enumerate(actual[semantic_id]):
            for field_name, kind in field_types.items():
                expected_value = expected_row.get(field_name)
                actual_value = data.get(_actual_field_name(field_name))
                if not _typed_equal(expected_value, actual_value, kind):
                    mismatches.append(
                        {
                            "id": semantic_id,
                            "entity_index": entity_index,
                            "field": field_name,
                            "expected": expected_value,
                            "actual": actual_value,
                        }
                    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:{id_key}:exact_fields",
        passed=not mismatches,
        error=f"{file_name} exact {marker_label} fields differ: {mismatches[:8]}",
        evidence={
            "semantic_id_count": len(expected),
            "entity_copy_count": sum(map(len, actual.values())),
            "mismatches": mismatches[:20],
        },
    )


def _rotate_to_wcs(
    x: float,
    y: float,
    building_rotation_deg: float,
) -> tuple[float, float]:
    """Apply a clockwise north-bearing to source-local plan coordinates."""

    angle = math.radians(-building_rotation_deg)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        x * cosine - y * sine,
        x * sine + y * cosine,
    )


def _verify_device_coordinates(
    *,
    document: Any,
    file_name: str,
    devices: Sequence[Mapping[str, Any]],
    tolerance_mm: float,
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    expected: dict[str, set[tuple[float, float]]] = {}
    for row in devices:
        circuit_id = str(row.get("circuit_id") or "")
        if not circuit_id:
            continue
        expected.setdefault(circuit_id, set()).add(
            _rotate_to_wcs(
                float(row.get("x_mm") or 0.0),
                float(row.get("y_mm") or 0.0),
                building_rotation_deg,
            )
        )
    actual: dict[str, set[tuple[float, float]]] = {}
    for entity in document.modelspace():
        markers = _xdata_markers(entity)
        if entity.dxftype() == "INSERT" and "DEVICE" in markers:
            point = entity.dxf.insert
        elif entity.dxftype() == "CIRCLE" and "RCP_LIGHT" in markers:
            point = entity.dxf.center
        else:
            continue
        circuit_id = str(_xdata_mapping(entity).get("circuit_id") or "")
        if not circuit_id:
            continue
        actual.setdefault(circuit_id, set()).add((float(point.x), float(point.y)))
    passed = set(actual) == set(expected) and all(
        len(expected[circuit_id]) == len(actual[circuit_id])
        and all(
            any(
                abs(source[0] - target[0]) <= tolerance_mm
                and abs(source[1] - target[1]) <= tolerance_mm
                for target in actual[circuit_id]
            )
            for source in expected[circuit_id]
        )
        for circuit_id in expected
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:electrical_device_coordinate_parity",
        passed=passed,
        error=f"{file_name} electrical device positions differ from DrawingSet by more than {tolerance_mm:g} mm",
        evidence={
            "expected_circuits": len(expected),
            "actual_circuits": len(actual),
            "tolerance_mm": tolerance_mm,
        },
    )


def _verify_fixture_coordinates(
    *,
    document: Any,
    file_name: str,
    fixtures: Sequence[Mapping[str, Any]],
    contract: Mapping[str, Any],
    tolerance_mm: float,
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    plan_sheets = [
        row
        for row in _rows(contract.get("sheets"))
        if row.get("model_kind")
        in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}
    ]
    sheet_ids = {str(sheet["sheet_id"]) for sheet in plan_sheets}
    expected: dict[tuple[str, str], tuple[float, float]] = {}
    for sheet in plan_sheets:
        for row in fixtures:
            if (
                not row.get("fixture_id")
                or row.get("floor_number") != sheet.get("floor_number")
            ):
                continue
            model_kind = str(sheet.get("model_kind") or "")
            if model_kind == "wet_room_detail" and (
                row.get("room_id") != sheet.get("viewport_crop_source_id")
            ):
                continue
            if model_kind in {"sanitary_plan_zone", "wet_room_detail"}:
                crop = sheet.get("viewport_crop_bounds_mm")
                if model_kind == "wet_room_detail" and crop is None:
                    crop = None
                elif not isinstance(crop, list) or len(crop) != 4:
                    continue
                if crop is not None:
                    x = float(row.get("x_mm") or 0.0)
                    y = float(row.get("y_mm") or 0.0)
                    if not (
                        float(crop[0]) <= x <= float(crop[2])
                        and float(crop[1]) <= y <= float(crop[3])
                    ):
                        continue
            expected[(str(sheet["sheet_id"]), str(row["fixture_id"]))] = (
                _rotate_to_wcs(
                    float(row.get("x_mm") or 0.0),
                    float(row.get("y_mm") or 0.0),
                    building_rotation_deg,
                )
            )
    actual: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for entity in document.modelspace().query("CIRCLE"):
        if "SANITARY_FIXTURE" not in _xdata_markers(entity):
            continue
        data = _xdata_mapping(entity)
        fixture_id = data.get("fixture_id")
        sheet_id = data.get("cad_sheet_id", "")
        if not fixture_id or sheet_id not in sheet_ids:
            continue
        center = entity.dxf.center
        actual.setdefault((sheet_id, fixture_id), []).append((float(center.x), float(center.y)))
    passed = set(actual) == set(expected) and all(
        all(
            abs(point[0] - expected[fixture_id][0]) <= tolerance_mm
            and abs(point[1] - expected[fixture_id][1]) <= tolerance_mm
            for point in points
        )
        for fixture_id, points in actual.items()
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sanitary_fixture_coordinate_parity",
        passed=passed,
        error=f"{file_name} sanitary fixture positions differ from DrawingSet by more than {tolerance_mm:g} mm",
        evidence={
            "expected_fixtures": len(expected),
            "actual_fixtures": len(actual),
            "tolerance_mm": tolerance_mm,
        },
    )

    wet_room_sheets = [
        sheet for sheet in plan_sheets if sheet.get("model_kind") == "wet_room_detail"
    ]
    source_fixture_ids = {
        str(row["fixture_id"])
        for row in fixtures
        if row.get("fixture_id")
        and any(
            row.get("floor_number") == sheet.get("floor_number")
            and row.get("room_id") == sheet.get("viewport_crop_source_id")
            for sheet in wet_room_sheets
        )
    }
    covered_fixture_ids = {
        fixture_id
        for (sheet_id, fixture_id) in expected
        if any(
            str(sheet.get("sheet_id")) == sheet_id
            for sheet in wet_room_sheets
        )
    }
    _record_check(
        checks,
        errors,
        name=f"{file_name}:wet_room_detail_fixture_coverage",
        passed=covered_fixture_ids == source_fixture_ids,
        error=f"{file_name} wet-room detail crops do not cover every source fixture",
        evidence={
            "source_fixture_count": len(source_fixture_ids),
            "covered_fixture_count": len(covered_fixture_ids),
        },
    )


def _verify_route_coordinates(
    *,
    document: Any,
    file_name: str,
    routes: Sequence[Mapping[str, Any]],
    contract: Mapping[str, Any],
    tolerance_mm: float,
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    expected: dict[str, list[tuple[float, float]]] = {}
    expected_risers: dict[str, Mapping[str, Any]] = {}

    def is_vertical_riser(row: Mapping[str, Any]) -> bool:
        if str(row.get("direction_label") or "").strip().casefold() != "vertical riser":
            return False
        start_floor = row.get("start_floor_number")
        end_floor = row.get("end_floor_number")
        if start_floor is None or end_floor is None:
            return False
        try:
            return int(start_floor) != int(end_floor)
        except (TypeError, ValueError):
            return False

    for row in routes:
        route_id = str(row.get("source_route_id") or row.get("route_id") or "")
        if not route_id:
            continue
        if is_vertical_riser(row):
            expected_risers[route_id] = row
            continue
        if row.get("floor_number") is None:
            continue
        vertices = _rows(row.get("vertices"))
        points = [
            _rotate_to_wcs(
                float(vertex.get("x_mm") or 0.0),
                float(vertex.get("y_mm") or 0.0),
                building_rotation_deg,
            )
            for vertex in vertices
        ]
        if len(points) >= 2:
            expected[route_id] = points

    plan_sheet_ids = {
        str(row["sheet_id"])
        for row in _rows(contract.get("sheets"))
        if row.get("model_kind")
        in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}
    }
    actual: dict[str, list[list[tuple[float, float]]]] = {}
    for entity in document.modelspace().query("LWPOLYLINE"):
        if "ROUTE" not in _xdata_markers(entity):
            continue
        entity_data = _xdata_mapping(entity)
        # Plan and detail copies share WCS; diagrammatic risers do not.
        # Select by the external sheet contract, not an entity's own claim.
        if entity_data.get("cad_sheet_id") not in plan_sheet_ids:
            continue
        route_id = str(entity_data.get("route_id") or "")
        if not route_id:
            continue
        actual.setdefault(route_id, []).append(
            [(float(point[0]), float(point[1])) for point in entity.get_points("xy")]
        )

    def points_equal(
        source: Sequence[tuple[float, float]],
        target: Sequence[tuple[float, float]],
    ) -> bool:
        return len(source) == len(target) and all(
            abs(a[0] - b[0]) <= tolerance_mm
            and abs(a[1] - b[1]) <= tolerance_mm
            for a, b in zip(source, target, strict=True)
        )

    passed = set(actual) == set(expected) and all(
        all(points_equal(expected[route_id], candidate) for candidate in candidates)
        for route_id, candidates in actual.items()
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sanitary_route_coordinate_parity",
        passed=passed,
        error=f"{file_name} sanitary plan route vertices differ from DrawingSet by more than {tolerance_mm:g} mm",
        evidence={
            "expected_plan_routes": len(expected),
            "actual_plan_routes": len(actual),
            "tolerance_mm": tolerance_mm,
        },
    )

    # A vertical riser has no two-dimensional plan path. It is intentionally
    # excluded from plan-coordinate parity and must instead appear exactly once
    # as a source-linked line on the dedicated P-401 schematic.
    riser_sheet_ids = {
        str(row["sheet_id"])
        for row in _rows(contract.get("sheets"))
        if row.get("model_kind") == "sanitary_riser_diagram"
    }
    actual_risers: dict[str, list[Mapping[str, str]]] = {}
    for entity in document.modelspace().query("LINE"):
        if "SANITARY_RISER" not in _xdata_markers(entity):
            continue
        entity_data = _xdata_mapping(entity)
        if entity_data.get("cad_sheet_id") not in riser_sheet_ids:
            continue
        route_id = str(entity_data.get("route_id") or "")
        if route_id:
            actual_risers.setdefault(route_id, []).append(entity_data)

    def riser_matches_source(
        source: Mapping[str, Any],
        rendered: Mapping[str, str],
    ) -> bool:
        return (
            rendered.get("direction") == "vertical riser"
            and rendered.get("direction_label", "").strip().casefold()
            == "vertical riser"
            and _typed_equal(source.get("route_type"), rendered.get("type"), "text")
            and _typed_equal(source.get("diameter_mm"), rendered.get("diameter_mm"), "float")
            and _typed_equal(
                source.get("start_floor_number"),
                rendered.get("start_floor_number"),
                "int",
            )
            and _typed_equal(
                source.get("end_floor_number"),
                rendered.get("end_floor_number"),
                "int",
            )
            and _typed_equal(source.get("source_status"), rendered.get("source_status"), "text")
        )

    riser_coverage_ok = (
        set(actual_risers) == set(expected_risers)
        and all(
            len(actual_risers[route_id]) == 1
            and riser_matches_source(expected_risers[route_id], actual_risers[route_id][0])
            for route_id in expected_risers
        )
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sanitary_riser_route_coverage",
        passed=riser_coverage_ok,
        error=(
            f"{file_name} sanitary riser route coverage differs from DrawingSet "
            "or is missing its source-linked schematic line"
        ),
        evidence={
            "expected_riser_routes": len(expected_risers),
            "actual_riser_routes": len(actual_risers),
            "riser_sheet_ids": sorted(riser_sheet_ids),
        },
    )


def _parse_document(content: bytes, file_name: str) -> Any:
    try:
        return ezdxf.read(io.StringIO(content.decode("utf-8", errors="strict")))
    except (UnicodeDecodeError, ezdxf.DXFError) as exc:
        raise ValueError(f"DXF parse failed for {file_name}: {exc}") from exc


def _plan_sheet_by_floor(
    contract: Mapping[str, Any],
    model_kind: str,
) -> dict[int, str]:
    return {
        int(row["floor_number"]): str(row["sheet_id"])
        for row in contract.get("sheets", [])
        if isinstance(row, Mapping)
        and row.get("model_kind") == model_kind
        and isinstance(row.get("floor_number"), int)
        and not isinstance(row.get("floor_number"), bool)
    }


def _plan_source_geometry(
    document: Any,
    sheet_id: str,
    *,
    exclude_decorative_fixture_types: frozenset[tuple[str, str]] = frozenset(),
) -> dict[tuple[str, str, str, str], list[tuple[float, float, float, float]]]:
    signatures: dict[
        tuple[str, str, str, str],
        list[tuple[float, float, float, float]],
    ] = {}
    geometry_types = {
        "ARC",
        "CIRCLE",
        "ELLIPSE",
        "INSERT",
        "LINE",
        "LWPOLYLINE",
        "POLYLINE",
        "SPLINE",
    }
    for entity in document.modelspace():
        data = _xdata_mapping(entity)
        if data.get("cad_sheet_id") != sheet_id:
            continue
        identity = next(
            (
                (key, data[key])
                for key in ("room_id", "wall_id", "opening_id")
                if data.get(key)
            ),
            None,
        )
        source_layer = data.get("source_layer", "")
        if (
            source_layer == "A-FIXT"
            and data.get("quantity_source") == "false"
            and (data.get("room_id", ""), data.get("presentation_fixture_type", ""))
            in exclude_decorative_fixture_types
        ):
            continue
        if (
            identity is None
            or not source_layer.startswith("A-")
            or entity.dxftype() not in geometry_types
        ):
            continue
        extents = bbox.extents([entity], fast=True)
        if not extents.has_data:
            continue
        key = (entity.dxftype(), source_layer, identity[0], identity[1])
        signatures.setdefault(key, []).append(
            (
                float(extents.extmin.x),
                float(extents.extmin.y),
                float(extents.extmax.x),
                float(extents.extmax.y),
            )
        )
    for values in signatures.values():
        values.sort()
    return signatures


def _geometry_maps_equal(
    source: Mapping[tuple[str, str, str, str], Sequence[tuple[float, float, float, float]]],
    target: Mapping[tuple[str, str, str, str], Sequence[tuple[float, float, float, float]]],
    tolerance_mm: float,
) -> bool:
    if set(source) != set(target):
        return False
    return all(
        len(source[key]) == len(target[key])
        and all(
            all(abs(left - right) <= tolerance_mm for left, right in zip(a, b, strict=True))
            for a, b in zip(source[key], target[key], strict=True)
        )
        for key in source
    )


def _verify_plan_coordinate_parity(
    *,
    documents: Mapping[str, Any],
    contracts: Mapping[str, Mapping[str, Any]],
    sanitary_fixture_types: frozenset[tuple[str, str]],
    tolerance_mm: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    architecture = documents.get("A-ARCH.dxf")
    architecture_contract = contracts.get("A-ARCH.dxf")
    if architecture is None or architecture_contract is None:
        return
    source_sheets = _plan_sheet_by_floor(architecture_contract, "floor_plan")
    targets = (
        ("E-ELECTRICAL.dxf", "power_plan"),
        ("P-SANITARY.dxf", "sanitary_plan"),
    )
    for file_name, model_kind in targets:
        target_document = documents.get(file_name)
        target_contract = contracts.get(file_name)
        if target_document is None or target_contract is None:
            continue
        target_sheets = _plan_sheet_by_floor(target_contract, model_kind)
        for floor_number in sorted(set(source_sheets) & set(target_sheets)):
            source_geometry = _plan_source_geometry(
                architecture,
                source_sheets[floor_number],
                exclude_decorative_fixture_types=(
                    sanitary_fixture_types if model_kind == "sanitary_plan" else frozenset()
                ),
            )
            target_geometry = _plan_source_geometry(
                target_document,
                target_sheets[floor_number],
            )
            passed = bool(source_geometry) and _geometry_maps_equal(
                source_geometry,
                target_geometry,
                tolerance_mm,
            )
            _record_check(
                checks,
                errors,
                name=f"{file_name}:floor_{floor_number}:wcs_coordinate_parity",
                passed=passed,
                error=(
                    f"{file_name} floor {floor_number} architectural context differs "
                    f"from A-ARCH by more than {tolerance_mm:g} mm"
                ),
                evidence={
                    "source_signature_count": sum(map(len, source_geometry.values())),
                    "target_signature_count": sum(map(len, target_geometry.values())),
                    "tolerance_mm": tolerance_mm,
                },
            )

    sanitary = documents.get("P-SANITARY.dxf")
    sanitary_contract = contracts.get("P-SANITARY.dxf")
    if sanitary is None or sanitary_contract is None:
        return
    plan_sheets = _plan_sheet_by_floor(sanitary_contract, "sanitary_plan")
    for sheet in _rows(sanitary_contract.get("sheets")):
        if sheet.get("model_kind") != "wet_room_detail":
            continue
        sheet_id = str(sheet["sheet_id"])
        room_id = str(sheet.get("viewport_crop_source_id") or "")
        detail_floor = sheet.get("floor_number")
        parent_sheet = plan_sheets.get(detail_floor, "") if isinstance(detail_floor, int) else ""
        source = _plan_source_geometry(sanitary, parent_sheet)
        target = _plan_source_geometry(sanitary, sheet_id)
        source_room = {key: values for key, values in source.items() if key[2:] == ("room_id", room_id)}
        target_room = {key: values for key, values in target.items() if key[2:] == ("room_id", room_id)}
        room_bounds = [bounds for key, values in source_room.items() if key[1] == "A-ROOM" for bounds in values]
        if room_bounds:
            # Derive crop relevance from the verified parent boundary, not from
            # metadata on the detail being audited. Facade ownership can extend
            # beyond this room; only intersecting wall segments belong here.
            crop = (
                min(b[0] for b in room_bounds) - WET_ROOM_CONTEXT_MARGIN_MM,
                min(b[1] for b in room_bounds) - WET_ROOM_CONTEXT_MARGIN_MM,
                max(b[2] for b in room_bounds) + WET_ROOM_CONTEXT_MARGIN_MM,
                max(b[3] for b in room_bounds) + WET_ROOM_CONTEXT_MARGIN_MM,
            )
            source_room = {
                key: relevant
                for key, values in source_room.items()
                if (relevant := [
                    bounds for bounds in values
                    if key[1] not in {"A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND"} or not (
                        bounds[2] < crop[0] or bounds[0] > crop[2]
                        or bounds[3] < crop[1] or bounds[1] > crop[3]
                    )
                ])
            }
        # A detail is a subset of the verified plan, not a separately authored
        # room. Its full focus-room geometry and every retained context entity
        # must remain registered to the plan, including openings and furniture.
        context_matches = True
        for key, values in target.items():
            remaining = list(source.get(key, ()))
            for bounds in values:
                match = next((index for index, candidate in enumerate(remaining)
                              if all(abs(a - b) <= tolerance_mm
                                     for a, b in zip(bounds, candidate, strict=True))), None)
                if match is None:
                    context_matches = False
                    break
                remaining.pop(match)
        is_subdivided_detail = isinstance(
            sheet.get("viewport_crop_bounds_mm"), (list, tuple)
        )
        _record_check(
            checks, errors,
            name=f"P-SANITARY.dxf:{sheet_id}:detail_wcs_coordinate_parity",
            passed=bool(source_room) and bool(target_room) and context_matches
            and (
                is_subdivided_detail
                or _geometry_maps_equal(source_room, target_room, tolerance_mm)
            ),
            error=f"P-SANITARY.dxf {sheet_id} detail architectural context differs from its source plan",
            evidence={"source_room": room_id, "target_signatures": len(target), "tolerance_mm": tolerance_mm},
        )


def _verify_sanitary_references(
    *,
    document: Any,
    file_name: str,
    fixtures: Sequence[Mapping[str, Any]],
    routes: Sequence[Mapping[str, Any]],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    """Compare printed references against the source model, not their own tags."""
    from app.services.generators.sanitary_annotation_layout import (
        fixture_display_name,
    )

    entities = [entity for layout in document.layouts for entity in layout]
    for rows, id_key, field, marker in (
        (fixtures, "fixture_id", "FIXTURE ID", "SANITARY_FIXTURE_CALLOUT"),
        (routes, "route_id", "PIPE ID", "SANITARY_ROUTE_CALLOUT"),
    ):
        expected = {
            str(row.get(id_key) or ""): (
                str(source.get("display_id") or "")
                if isinstance(source := row.get("source_ref"), Mapping) else ""
            )
            for row in rows
        }
        seen_schedule: set[str] = set()
        mismatches: list[str] = []
        for entity in entities:
            if entity.dxftype() not in {"TEXT", "MTEXT"}:
                continue
            data = _xdata_mapping(entity)
            is_schedule = data.get("schedule_field") == field
            if is_schedule and data.get("header") == "true" and not data.get(id_key):
                continue
            is_callout = marker in _xdata_markers(entity)
            if not is_schedule and not is_callout:
                continue
            # A fixture callout has a readable name and a secondary schedule
            # reference. Only the latter belongs in exact ID parity; names are
            # independently compared with the source fixture type below.
            if is_callout and data.get("callout_label_role") != "reference":
                continue
            source_id = data.get(id_key, "")
            if is_schedule:
                seen_schedule.add(source_id)
            text = entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
            if not expected.get(source_id) or (
                text != expected[source_id] or data.get("display_id") != expected[source_id]
            ):
                mismatches.append(str(entity.dxf.handle))
        _record_check(
            checks, errors,
            name=f"{file_name}:{id_key}:human_reference_parity",
            passed=(
                bool(expected) and all(expected.values())
                and len(set(expected.values())) == len(expected)
                and seen_schedule == set(expected) and not mismatches
            ),
            error=f"{file_name} {id_key} printed reference differs from its source model or schedule: {mismatches[:8]}",
            evidence={"expected_count": len(expected), "schedule_count": len(seen_schedule), "bad_handles": mismatches[:8]},
        )
    expected_fixture_names = {
        str(row.get("fixture_id") or ""): fixture_display_name(
            str(row.get("fixture_type") or "")
        )
        for row in fixtures
        if row.get("fixture_id") and row.get("fixture_type")
    }
    seen_fixture_names: set[str] = set()
    name_mismatches: list[str] = []
    for entity in entities:
        if entity.dxftype() not in {"TEXT", "MTEXT"}:
            continue
        if "SANITARY_FIXTURE_CALLOUT" not in _xdata_markers(entity):
            continue
        data = _xdata_mapping(entity)
        if data.get("callout_label_role") != "name":
            continue
        fixture_id = data.get("fixture_id", "")
        text = entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
        expected_name = expected_fixture_names.get(fixture_id)
        if (
            not expected_name
            or text != expected_name
            or data.get("visible_name") != expected_name
        ):
            name_mismatches.append(str(entity.dxf.handle))
            continue
        seen_fixture_names.add(fixture_id)
    _record_check(
        checks,
        errors,
        name=f"{file_name}:fixture_id:human_name_parity",
        passed=(
            bool(expected_fixture_names)
            and seen_fixture_names == set(expected_fixture_names)
            and not name_mismatches
        ),
        error=(
            f"{file_name} fixture name differs from its source fixture type or "
            f"is missing: {name_mismatches[:8]}"
        ),
        evidence={
            "expected_count": len(expected_fixture_names),
            "name_count": len(seen_fixture_names),
            "bad_handles": name_mismatches[:8],
        },
    )
    fixture_types = {
        (str(row["room_id"]), str(row["fixture_type"]))
        for row in fixtures if row.get("room_id") and row.get("fixture_type")
    }
    decorative = [
        str(entity.dxf.handle) for entity in entities
        if (data := _xdata_mapping(entity)).get("source_layer") == "A-FIXT"
        and data.get("quantity_source") == "false"
        and (data.get("room_id", ""), data.get("presentation_fixture_type", "")) in fixture_types
    ]
    _record_check(
        checks, errors,
        name=f"{file_name}:no_duplicate_decorative_fixtures",
        passed=not decorative,
        error=f"{file_name} decorative fixture geometry duplicates source-backed sanitary types: {decorative[:8]}",
        evidence={"bad_handles": decorative[:8]},
    )


def _verify_wcs_projection_contract(
    *,
    document: Any,
    file_name: str,
    contract: Mapping[str, Any],
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    plan_kinds = {
        "floor_plan",
        "lighting_rcp",
        "power_plan",
        "sanitary_plan",
        "sanitary_plan_zone",
        "wet_room_detail",
        "site_plan",
        "roof_plan",
    }
    plan_sheet_ids = {
        str(row.get("sheet_id") or "")
        for row in contract.get("sheets", [])
        if isinstance(row, Mapping) and row.get("model_kind") in plan_kinds
    }
    if not plan_sheet_ids:
        return

    plan_entities = [
        entity
        for entity in document.modelspace()
        if _xdata_mapping(entity).get("cad_sheet_id") in plan_sheet_ids
    ]
    bad_handles: list[str] = []
    for entity in plan_entities:
        data = _xdata_mapping(entity)
        try:
            rotation_matches = abs(
                float(data.get("wcs_rotation_deg", "nan"))
                - building_rotation_deg
            ) <= 1e-9
        except ValueError:
            rotation_matches = False
        if not (
            data.get("coordinate_frame") == "WCS"
            and data.get("wcs_rotation_applied") == "true"
            and rotation_matches
        ):
            bad_handles.append(str(entity.dxf.handle))
    _record_check(
        checks,
        errors,
        name=f"{file_name}:plan_entities_registered_in_wcs",
        passed=bool(plan_entities) and not bad_handles,
        error=(
            f"{file_name} has plan entities without the declared WCS rotation: "
            f"{bad_handles[:8]}"
        ),
        evidence={
            "plan_sheet_ids": sorted(plan_sheet_ids),
            "entity_count": len(plan_entities),
            "building_rotation_deg": building_rotation_deg,
            "bad_handles": bad_handles[:8],
        },
    )

    bad_north: list[str] = []
    covered_sheets: set[str] = set()
    available_layouts = {
        layout.name for layout in document.layouts if layout.name != "Model"
    }
    for sheet_id in plan_sheet_ids:
        if sheet_id not in available_layouts:
            bad_north.append(f"{sheet_id}:missing_layout")
            continue
        layout = document.layout(sheet_id)
        viewports = [vp for vp in layout.query("VIEWPORT") if int(vp.dxf.id) > 1]
        stems = [entity for entity in layout.query("LINE")
                 if "WCS_NORTH" in _xdata_markers(entity)
                 and _xdata_mapping(entity).get("north_component") == "stem"]
        if len(stems) != 1 or len(viewports) != 1:
            bad_north.append(sheet_id)
            continue
        stem = stems[0]
        dx = float(stem.dxf.end.x - stem.dxf.start.x)
        dy = float(stem.dxf.end.y - stem.dxf.start.y)
        length = math.hypot(dx, dy)
        twist = float(viewports[0].dxf.get("view_twist_angle", 0.0))
        data = _xdata_mapping(stem)
        if (length > 0 and data.get("cad_sheet_id") == sheet_id
                and data.get("coordinate_frame") == "PAPER_SPACE"
                and abs(dx / length - math.sin(twist)) < 1e-6
                and abs(dy / length - math.cos(twist)) < 1e-6):
            covered_sheets.add(sheet_id)
        else:
            bad_north.append(str(stem.dxf.handle))
    bad_north.extend(str(entity.dxf.handle) for entity in plan_entities
                     if "WCS_NORTH" in _xdata_markers(entity))
    _record_check(
        checks,
        errors,
        name=f"{file_name}:true_north_is_positive_wcs_y",
        passed=covered_sheets == plan_sheet_ids and not bad_north,
        error=(
            f"{file_name} true-north markers do not cover every plan sheet or "
            f"do not point along +Y: missing={sorted(plan_sheet_ids - covered_sheets)}, "
            f"bad={bad_north[:8]}"
        ),
        evidence={
            "expected_sheets": sorted(plan_sheet_ids),
            "covered_sheets": sorted(covered_sheets),
            "bad_handles": bad_north[:8],
        },
    )


def _verify_sheet_contracts(
    *,
    document: Any,
    file_name: str,
    discipline: str,
    contract: Mapping[str, Any],
    lineage: Mapping[str, str],
    drawing_model_hash: str,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    sheet_rows = [row for row in contract.get("sheets", []) if isinstance(row, Mapping)]
    expected_layouts = {str(row.get("sheet_id") or "") for row in sheet_rows}
    paper_layouts = [layout for layout in document.layouts if layout.name != "Model"]
    actual_layouts = {layout.name for layout in paper_layouts}
    _record_check(
        checks,
        errors,
        name=f"{file_name}:exact_layout_set",
        passed=actual_layouts == expected_layouts,
        error=(
            f"{file_name} layout mismatch: expected {sorted(expected_layouts)}, "
            f"got {sorted(actual_layouts)}"
        ),
        evidence={
            "expected": sorted(expected_layouts),
            "actual": sorted(actual_layouts),
        },
    )
    expected_block_records = [
        "*Paper_Space",
        *[
            f"*Paper_Space{index}"
            for index in range(len(paper_layouts) - 1)
        ],
    ]
    actual_block_records = [layout.block_record_name for layout in paper_layouts]
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sequential_paper_space_block_records",
        passed=actual_block_records == expected_block_records,
        error=(
            f"{file_name} paper-space block records are not sequential in tab order: "
            f"expected {expected_block_records}, got {actual_block_records}"
        ),
        evidence={
            "expected": expected_block_records,
            "actual": actual_block_records,
        },
    )

    all_sheet_layers = {
        str(entity.dxf.get("layer", ""))
        for entity in document.modelspace()
        if _xdata_mapping(entity).get("cad_sheet_id")
    }

    def coordination_context_layers(sheet: Mapping[str, Any]) -> set[str]:
        """Return the source-backed architectural context visible to E plans.

        Lighting and power layouts share the same level's architectural
        coordination context. An AutoCAD AUDIT can correctly remove a
        duplicate DIMENSION imported by the second electrical view, while the
        valid F<n> dimension remains in the first view. That must not make the
        second viewport freeze its own level's architecture context or turn a
        valid edited DWG into a false truth failure.
        """

        if discipline != "electrical":
            return set()
        floor_number = sheet.get("floor_number")
        if not isinstance(floor_number, int) or isinstance(floor_number, bool):
            return set()
        suffix = f"-F{floor_number}"
        return {
            layer
            for layer in all_sheet_layers
            if layer.startswith("A-") and layer.endswith(suffix)
        }

    for sheet in sheet_rows:
        sheet_id = str(sheet.get("sheet_id") or "")
        if sheet_id not in actual_layouts:
            continue
        layout = document.layout(sheet_id)
        plot_style = str(layout.dxf.get("current_style_sheet", ""))
        plot_device = str(layout.dxf.get("plot_configuration_file", ""))
        plot_flags = int(layout.dxf.get("plot_layout_flags", 0))
        plot_contract_ok = (
            plot_style.casefold() == "scaffold-mono.ctb"
            and plot_device.casefold() == "dwg to pdf.pc3"
            and bool(plot_flags & layout.PLOT_PLOTSTYLES)
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:plot_style_contract",
            passed=plot_contract_ok,
            error=(
                f"{file_name} {sheet_id} is not bound to the packaged "
                "SCAFFOLD-MONO.ctb and DWG To PDF.pc3 plot contract"
            ),
            evidence={
                "plot_style": plot_style,
                "plot_device": plot_device,
                "plot_layout_flags": plot_flags,
            },
        )
        viewports = list(layout.query("VIEWPORT"))
        main_viewports = [
            viewport
            for viewport in viewports
            if int(viewport.dxf.get("id", 0)) == 1
            and int(viewport.dxf.get("status", 0)) == 1
            and str(viewport.dxf.get("layer", "")) == "0"
        ]
        custom_viewports = [
            viewport
            for viewport in viewports
            if int(viewport.dxf.get("id", 0)) > 1
            and int(viewport.dxf.get("status", 0)) > 0
        ]
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:main_paper_space_viewport",
            passed=len(main_viewports) == 1,
            error=(
                f"{file_name} {sheet_id} must have exactly one main paper-space "
                "viewport with ID 1, status 1, and layer 0"
            ),
            evidence={"main_viewports": len(main_viewports)},
        )
        custom_viewport_ok = (
            len(custom_viewports) == 1
            and str(custom_viewports[0].dxf.get("layer", "")) == "X-VPORT"
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:single_active_custom_viewport",
            passed=custom_viewport_ok,
            error=(
                f"{file_name} {sheet_id} must have exactly one active custom "
                "viewport on X-VPORT"
            ),
            evidence={"custom_viewports": len(custom_viewports)},
        )
        sheet_layers = {
            str(entity.dxf.get("layer", ""))
            for entity in document.modelspace()
            if _xdata_mapping(entity).get("cad_sheet_id") == sheet_id
        }
        visible_context_layers = coordination_context_layers(sheet)
        if len(custom_viewports) == 1:
            frozen = {str(value) for value in custom_viewports[0].frozen_layers}
            expected_frozen = all_sheet_layers - (
                sheet_layers | visible_context_layers
            )
            frozen_ok = expected_frozen <= frozen
        else:
            frozen = set()
            expected_frozen = all_sheet_layers - (
                sheet_layers | visible_context_layers
            )
            frozen_ok = False
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:viewport_layer_isolation",
            passed=frozen_ok,
            error=f"{file_name} {sheet_id} viewport does not freeze unrelated sheet layers",
            evidence={
                "required_frozen_count": len(expected_frozen),
                "actual_frozen_count": len(frozen),
                "visible_coordination_context_layers": sorted(
                    visible_context_layers
                ),
            },
        )

        sheet_entities = [
            entity
            for entity in document.modelspace()
            if bool(getattr(entity, "is_alive", True))
            and _xdata_mapping(entity).get("cad_sheet_id") == sheet_id
        ]
        extents = bbox.extents(sheet_entities, fast=True)
        crop_mode = str(sheet.get("viewport_crop_mode") or "")
        crop_evidence: dict[str, Any] = {"contract_mode": crop_mode or None}
        crop_contract_ok = crop_mode in {
            "",
            "source_wet_room",
            "source_plan_zone",
        }
        if len(custom_viewports) == 1 and extents.has_data:
            viewport = custom_viewports[0]
            center = viewport.dxf.view_center_point
            view_height = float(viewport.dxf.view_height)
            paper_height = max(float(viewport.dxf.height), 1.0)
            view_width = view_height * float(viewport.dxf.width) / paper_height
            entity_bounds = (
                float(extents.extmin.x),
                float(extents.extmin.y),
                float(extents.extmax.x),
                float(extents.extmax.y),
            )
            twist_radians = float(viewport.dxf.get("view_twist_angle", 0.0))
            cosine = math.cos(twist_radians)
            sine = math.sin(twist_radians)

            def project_bounds(
                bounds: tuple[float, float, float, float],
            ) -> tuple[float, float, float, float]:
                projected = tuple(
                    (
                        (x - float(center.x)) * cosine
                        + (y - float(center.y)) * sine,
                        -(x - float(center.x)) * sine
                        + (y - float(center.y)) * cosine,
                    )
                    for x, y in (
                        (bounds[0], bounds[1]),
                        (bounds[0], bounds[3]),
                        (bounds[2], bounds[1]),
                        (bounds[2], bounds[3]),
                    )
                )
                return (
                    min(point[0] for point in projected),
                    min(point[1] for point in projected),
                    max(point[0] for point in projected),
                    max(point[1] for point in projected),
                )

            def bounds_covered(
                projected_bounds: tuple[float, float, float, float],
            ) -> bool:
                if viewport_bounds is None:
                    raise ValueError("Viewport bounds must be resolved before coverage testing")
                return (
                    viewport_bounds[0] <= projected_bounds[0] + coverage_tolerance_mm
                    and viewport_bounds[1] <= projected_bounds[1] + coverage_tolerance_mm
                    and viewport_bounds[2] >= projected_bounds[2] - coverage_tolerance_mm
                    and viewport_bounds[3] >= projected_bounds[3] - coverage_tolerance_mm
                )

            viewport_bounds = (
                -view_width / 2.0,
                -view_height / 2.0,
                view_width / 2.0,
                view_height / 2.0,
            )
            coverage_tolerance_mm = 1.0
            projected_entity_bounds = project_bounds(entity_bounds)
            full_viewport_coverage = bounds_covered(projected_entity_bounds)
            if crop_mode in {"source_wet_room", "source_plan_zone"}:
                viewport_data = _xdata_mapping(viewport)
                raw_crop_bounds = str(viewport_data.get("viewport_crop_bounds_mm") or "")
                try:
                    crop_bounds_values = tuple(
                        float(value) for value in raw_crop_bounds.split(",")
                    )
                except ValueError:
                    crop_bounds_values = ()
                crop_source_id = str(
                    viewport_data.get("viewport_crop_source_id") or ""
                )
                expected_source_kind = (
                    "room_boundary"
                    if crop_mode == "source_wet_room"
                    else "plan_zone"
                )
                crop_metadata_ok = (
                    crop_contract_ok
                    and viewport_data.get("viewport_crop_mode") == crop_mode
                    and viewport_data.get("viewport_crop_source_kind")
                    == expected_source_kind
                    and bool(crop_source_id)
                    and crop_source_id == sheet.get("viewport_crop_source_id")
                    and len(crop_bounds_values) == 4
                    and crop_bounds_values[0] < crop_bounds_values[2]
                    and crop_bounds_values[1] < crop_bounds_values[3]
                )
                crop_bounds = (
                    crop_bounds_values[0],
                    crop_bounds_values[1],
                    crop_bounds_values[2],
                    crop_bounds_values[3],
                ) if crop_metadata_ok else None
                projected_crop_bounds = (
                    project_bounds(crop_bounds) if crop_bounds is not None else None
                )
                crop_is_visible = (
                    bounds_covered(projected_crop_bounds)
                    if projected_crop_bounds is not None
                    else False
                )
                source_room_boundaries = [
                    entity
                    for entity in sheet_entities
                    if entity.dxftype() == "LWPOLYLINE"
                    and _xdata_mapping(entity).get("source_layer") == "A-ROOM"
                    and (
                        crop_mode == "source_plan_zone"
                        or _xdata_mapping(entity).get("room_id") == crop_source_id
                    )
                ]
                source_fixtures = [
                    entity
                    for entity in sheet_entities
                    if _xdata_mapping(entity).get("fixture_id")
                    and (
                        crop_mode == "source_plan_zone"
                        or _xdata_mapping(entity).get("room_id") == crop_source_id
                    )
                    and str(entity.dxf.get("layer", "")).startswith("P-FIXT")
                ]
                contained_entities = [
                    entity
                    for entity in sheet_entities
                    if crop_bounds is not None
                    and (candidate_extents := bbox.extents((entity,), fast=True)).has_data
                    and float(candidate_extents.extmin.x)
                    >= crop_bounds[0] - coverage_tolerance_mm
                    and float(candidate_extents.extmin.y)
                    >= crop_bounds[1] - coverage_tolerance_mm
                    and float(candidate_extents.extmax.x)
                    <= crop_bounds[2] + coverage_tolerance_mm
                    and float(candidate_extents.extmax.y)
                    <= crop_bounds[3] + coverage_tolerance_mm
                ]
                contract_source_bounds = sheet.get("viewport_crop_bounds_mm")
                raw_source_bounds = str(
                    viewport_data.get("viewport_crop_source_bounds_mm") or ""
                )
                try:
                    source_bounds_values = tuple(
                        float(value) for value in raw_source_bounds.split(",")
                    )
                except ValueError:
                    source_bounds_values = ()
                source_bounds_ok = crop_mode == "source_wet_room" or (
                    isinstance(contract_source_bounds, (list, tuple))
                    and len(contract_source_bounds) == 4
                    and len(source_bounds_values) == 4
                    and all(
                        abs(float(expected) - actual) <= coverage_tolerance_mm
                        for expected, actual in zip(
                            contract_source_bounds,
                            source_bounds_values,
                            strict=True,
                        )
                    )
                )
                crop_evidence.update(
                    {
                        "viewport_mode": viewport_data.get("viewport_crop_mode"),
                        "source_kind": viewport_data.get("viewport_crop_source_kind"),
                        "source_id": crop_source_id,
                        "bounds_mm": crop_bounds,
                        "projected_bounds": projected_crop_bounds,
                        "crop_is_visible": crop_is_visible,
                        "source_room_boundary_count": len(source_room_boundaries),
                        "source_fixture_count": len(source_fixtures),
                        "fully_contained_entity_count": len(contained_entities),
                        "contract_source_bounds_mm": contract_source_bounds,
                        "xdata_source_bounds_mm": source_bounds_values,
                        "source_bounds_match": source_bounds_ok,
                        "full_viewport_coverage": full_viewport_coverage,
                    }
                )
                viewport_covers_entities = (
                    crop_metadata_ok
                    and crop_is_visible
                    and bool(source_room_boundaries)
                    and bool(contained_entities)
                    and source_bounds_ok
                    and (
                        crop_mode == "source_plan_zone"
                        or bool(source_fixtures)
                    )
                )
            else:
                viewport_covers_entities = full_viewport_coverage and crop_contract_ok
        else:
            viewport_bounds = None
            entity_bounds = None
            projected_entity_bounds = None
            twist_radians = 0.0
            coverage_tolerance_mm = 1.0
            viewport_covers_entities = False
            crop_evidence["reason"] = "missing_custom_viewport_or_sheet_geometry"
        if crop_mode:
            _record_check(
                checks,
                errors,
                name=f"{file_name}:{sheet_id}:source_proven_detail_crop",
                passed=viewport_covers_entities,
                error=(
                    f"{file_name} {sheet_id} crop is not visible or does not "
                    "match its source-backed room/plan-zone contract"
                ),
                evidence=crop_evidence,
            )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:viewport_covers_sheet_geometry",
            passed=viewport_covers_entities,
            error=(
                f"{file_name} {sheet_id} custom viewport does not cover all "
                "source-linked sheet geometry"
            ),
            evidence={
                "viewport_bounds": viewport_bounds,
                "entity_bounds": entity_bounds,
                "projected_entity_bounds": projected_entity_bounds,
                "view_twist_deg": round(math.degrees(twist_radians), 6),
                "tolerance_mm": 1.0,
                "crop": crop_evidence,
            },
        )

        title_blocks = list(layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]'))
        title_attributes = (
            {str(attribute.dxf.tag): str(attribute.dxf.text) for attribute in title_blocks[0].attribs}
            if len(title_blocks) == 1
            else {}
        )
        title_xdata = _xdata_mapping(title_blocks[0]) if len(title_blocks) == 1 else {}
        title_ok = (
            len(title_blocks) == 1
            and _REQUIRED_TITLEBLOCK_ATTRIBUTES <= set(title_attributes)
            and title_attributes.get("SHEET_NUMBER") == str(sheet.get("sheet_number") or "")
            and title_attributes.get("DRAWING_TITLE") == str(sheet.get("drawing_title") or "")
            and title_attributes.get("DESIGN_RUN_ID") == "TRACE: SEE MANIFEST"
            and title_attributes.get("EXPORT_ID") == "TRACE: SEE MANIFEST"
            and title_xdata.get("design_run_id") == lineage.get("design_run_id")
            and title_xdata.get("export_id") == lineage.get("export_id")
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:titleblock_exact_fields",
            passed=title_ok,
            error=f"{file_name} {sheet_id} title block is missing or has incorrect human/machine identity fields",
            evidence={
                "attribute_tags": sorted(title_attributes),
                "title_xdata_keys": sorted(title_xdata),
            },
        )

        visible_identity_values = _visible_layout_identity_values(layout)
        visible_machine_identifiers = sorted(
            {
                match.group(0)
                for value in visible_identity_values
                for pattern in (_VISIBLE_UUID_PATTERN, _VISIBLE_DIGEST_PATTERN)
                for match in pattern.finditer(value)
            }
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:no_visible_machine_lineage",
            passed=not visible_machine_identifiers,
            error=(
                f"{file_name} {sheet_id} exposes raw UUID/hash lineage in "
                "paper space; use the manifest/XDATA and human drafting IDs instead"
            ),
            evidence={"visible_machine_identifiers": visible_machine_identifiers},
        )

        contract_annotations = [
            entity
            for entity in layout
            if "CAD_SHEET_CONTRACT" in _xdata_markers(entity)
            and _xdata_mapping(entity).get("cad_sheet_id") == sheet_id
        ]
        contract_xdata = (
            _xdata_mapping(contract_annotations[0]) if contract_annotations else {}
        )
        contract_ok = (
            bool(contract_annotations)
            and _REQUIRED_CONTRACT_XDATA <= set(contract_xdata)
            and contract_xdata.get("discipline") == discipline
            and contract_xdata.get("drawing_model_hash") == drawing_model_hash
            and all(contract_xdata.get(key) == value for key, value in lineage.items())
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:sheet_contract_lineage",
            passed=contract_ok,
            error=f"{file_name} {sheet_id} sheet contract lineage is incomplete or incorrect",
            evidence={"xdata_keys": sorted(contract_xdata)},
        )
        visible_text = "\n".join(_layout_text(layout)).upper()
        gaps = sheet.get("gap_codes") or []
        expected_gap_note = (
            f"GAPS: {len(gaps)} - SEE ASSUMPTIONS PDF" if len(gaps) > 1
            else "GAPS: " + (str(gaps[0]) if gaps else "NONE DECLARED")
        )
        _record_check(
            checks, errors,
            name=f"{file_name}:{sheet_id}:visible_source_gaps",
            passed=(
                expected_gap_note in visible_text
                and (not gaps or "GAPS: NONE DECLARED" not in visible_text)
            ),
            error=f"{file_name} {sheet_id} visible gap note contradicts its source contract",
            evidence={"expected_gap_note": expected_gap_note},
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:not_for_construction",
            passed="NOT FOR CONSTRUCTION" in visible_text,
            error=f"{file_name} {sheet_id} does not visibly state NOT FOR CONSTRUCTION",
        )


def build_discipline_cad_truth_report(
    manifest: Mapping[str, Any],
    bundle: Mapping[str, bytes],
) -> dict[str, Any]:
    """Verify discipline DXF truth from delivered bytes, not generator claims."""

    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        package_meta = manifest.get("cad_package_contract")
        if not isinstance(package_meta, Mapping):
            raise ValueError("manifest cad_package_contract is missing")
        proof_paths = package_meta.get("proofs")
        if not isinstance(proof_paths, Mapping):
            raise ValueError("manifest CAD proof paths are missing")
        package_contract = _json_mapping(
            bundle,
            str(proof_paths.get("package_contract") or ""),
        )
        truth_manifest = _json_mapping(
            bundle,
            str(proof_paths.get("truth_manifest") or ""),
        )
        drawing_meta = manifest.get("drawing_set")
        if not isinstance(drawing_meta, Mapping):
            raise ValueError("manifest drawing_set is missing")
        drawing_proofs = drawing_meta.get("proofs")
        if not isinstance(drawing_proofs, Mapping):
            raise ValueError("manifest drawing_set proof paths are missing")
        drawing_set = _json_mapping(bundle, str(drawing_proofs.get("model") or ""))
    except ValueError as exc:
        return {
            "schema": DISCIPLINE_TRUTH_SCHEMA,
            "verdict": "FAIL",
            "truth_score": 0.0,
            "checks": checks,
            "files": [],
            "errors": [str(exc)],
        }

    drawing_hash = drawing_set_semantic_hash(
        schema=drawing_set.get("schema"),
        source_status=drawing_set.get("source_status"),
        composition=drawing_set.get("composition"),
    )
    expected_hashes = {
        str(drawing_set.get("model_hash") or ""),
        str(drawing_meta.get("model_hash") or ""),
        str(package_contract.get("drawing_model_hash") or ""),
        str(truth_manifest.get("drawing_model_hash") or ""),
    }
    _record_check(
        checks,
        errors,
        name="drawing_set_semantic_hash",
        passed=expected_hashes == {drawing_hash},
        error="DrawingSet semantic hash differs across source model, contract, truth manifest, or package manifest",
        evidence={"recomputed": drawing_hash, "declared": sorted(expected_hashes)},
    )

    lineage = {
        key: str(manifest.get(key) or "")
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    }
    drawing_lineage = drawing_set.get("lineage")
    package_lineage = package_contract.get("lineage")
    truth_lineage = truth_manifest.get("lineage")
    lineage_ok = (
        isinstance(drawing_lineage, Mapping)
        and all(
            str(drawing_lineage.get(key) or "") == lineage[key]
            for key in ("project_id", "spec_id", "design_run_id")
        )
        and all(
            isinstance(source, Mapping)
            and all(
                str(source.get(key) or "") == value
                for key, value in lineage.items()
            )
            for source in (package_lineage, truth_lineage)
        )
    )
    _record_check(
        checks,
        errors,
        name="cross_proof_lineage",
        passed=lineage_ok and all(lineage.values()),
        error="Project/spec/design-run/export lineage differs across CAD proofs",
        evidence=lineage,
    )

    _verify_package_support_files(
        package_contract=package_contract,
        package_meta=package_meta,
        proof_paths=proof_paths,
        lineage=lineage,
        drawing_model_hash=drawing_hash,
        bundle=bundle,
        checks=checks,
        errors=errors,
    )

    file_contracts = _expected_file_contracts(package_contract)
    manifest_rows = _manifest_file_rows(manifest)
    file_set_ok = set(file_contracts) == set(manifest_rows)
    _record_check(
        checks,
        errors,
        name="exact_discipline_file_set",
        passed=file_set_ok,
        error=(
            f"Discipline file set mismatch: expected {sorted(file_contracts)}, "
            f"got {sorted(manifest_rows)}"
        ),
        evidence={
            "expected": sorted(file_contracts),
            "manifest": sorted(manifest_rows),
        },
    )

    exact_id_sets = truth_manifest.get("exact_id_sets")
    if not isinstance(exact_id_sets, Mapping):
        exact_id_sets = {}
    composition = drawing_set.get("composition")
    if not isinstance(composition, Mapping):
        composition = {}
    tolerance_mm = float(truth_manifest.get("coordinate_tolerance_mm") or 1.0)
    coordinate_contract = package_contract.get("coordinate_system")
    if not isinstance(coordinate_contract, Mapping):
        coordinate_contract = {}
    building_rotation_deg = float(
        coordinate_contract.get("building_rotation_deg") or 0.0
    )
    file_reports: list[dict[str, Any]] = []
    documents: dict[str, Any] = {}
    for file_name, contract in sorted(file_contracts.items()):
        file_checks_start = len(checks)
        file_errors_start = len(errors)
        discipline = str(contract.get("discipline") or "")
        content = bundle.get(file_name)
        manifest_row = manifest_rows.get(file_name, {})
        if content is None:
            errors.append(f"Required discipline DXF is missing: {file_name}")
            file_reports.append(
                {"file_name": file_name, "discipline": discipline, "verdict": "FAIL"}
            )
            continue

        actual_sha = hashlib.sha256(content).hexdigest()
        declared_sha = str(manifest_row.get("sha256") or "")
        _record_check(
            checks,
            errors,
            name=f"{file_name}:sha256",
            passed=actual_sha == declared_sha,
            error=f"{file_name} SHA256 mismatch: manifest={declared_sha}, actual={actual_sha}",
            evidence={"declared": declared_sha, "actual": actual_sha},
        )
        try:
            document = _parse_document(content, file_name)
        except ValueError as exc:
            errors.append(str(exc))
            file_reports.append(
                {"file_name": file_name, "discipline": discipline, "verdict": "FAIL"}
            )
            continue
        documents[file_name] = document

        audit_errors = [str(error) for error in document.audit().errors]
        _record_check(
            checks,
            errors,
            name=f"{file_name}:dxf_header_and_audit",
            passed=(
                document.dxfversion >= "AC1024"
                and int(document.header.get("$INSUNITS", 0)) == 4
                and not audit_errors
            ),
            error=f"{file_name} must be AC1024+, millimetres, and audit-clean: {audit_errors}",
            evidence={
                "dxfversion": document.dxfversion,
                "insunits": document.header.get("$INSUNITS"),
                "audit_errors": audit_errors,
            },
        )
        model_entities = list(document.modelspace())
        missing_xdata = [
            entity.dxf.handle
            for entity in model_entities
            if not {
                "cad_sheet_id",
                "discipline",
                "source_layer",
                "sheet_source_status",
            }
            <= set(_xdata_mapping(entity))
        ]
        _record_check(
            checks,
            errors,
            name=f"{file_name}:model_entity_lineage",
            passed=bool(model_entities) and not missing_xdata,
            error=f"{file_name} has model entities without sheet/source lineage: {missing_xdata[:8]}",
            evidence={
                "entity_count": len(model_entities),
                "missing_handles": missing_xdata[:8],
            },
        )
        bad_disciplines = sorted(
            {
                _xdata_mapping(entity).get("discipline", "")
                for entity in model_entities
                if _xdata_mapping(entity).get("discipline") != discipline
            }
        )
        bad_source_layers = sorted(
            {
                source_layer
                for entity in model_entities
                if (source_layer := _xdata_mapping(entity).get("source_layer", ""))
                and not source_layer.startswith(
                    _ALLOWED_SOURCE_LAYER_PREFIXES.get(discipline, ())
                )
            }
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:discipline_isolation",
            passed=not bad_disciplines and not bad_source_layers,
            error=(
                f"{file_name} discipline leakage: values={bad_disciplines}, "
                f"source_layers={bad_source_layers}"
            ),
            evidence={
                "bad_disciplines": bad_disciplines,
                "bad_source_layers": bad_source_layers,
            },
        )
        forbidden_entities = sorted(
            {
                entity.dxftype()
                for entity in model_entities
                if entity.dxftype() in _FORBIDDEN_PROXY_ENTITY_TYPES
            }
        )
        xrefs = sorted(
            block.name
            for block in document.blocks
            if int(block.block.dxf.get("flags", 0)) & 4
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:editable_no_external_reference",
            passed=not forbidden_entities and not xrefs,
            error=f"{file_name} contains proxy/underlay entities or XREFs: {forbidden_entities + xrefs}",
            evidence={"forbidden_entities": forbidden_entities, "xrefs": xrefs},
        )

        for truth_name, xdata_key in _EXPECTED_ID_KEYS.get(discipline, {}).items():
            expected = {
                str(value)
                for value in exact_id_sets.get(truth_name, [])
                if str(value)
            }
            actual = _exact_semantic_ids(document, xdata_key)
            _record_check(
                checks,
                errors,
                name=f"{file_name}:exact_{truth_name}",
                passed=actual == expected,
                error=(
                    f"{file_name} exact {truth_name} mismatch: "
                    f"missing={sorted(expected - actual)}, unexpected={sorted(actual - expected)}"
                ),
                evidence={"expected": sorted(expected), "actual": sorted(actual)},
            )

        if discipline == "electrical":
            devices = _rows(composition.get("devices"))
            _verify_exact_entity_fields(
                document=document,
                file_name=file_name,
                composition_rows=[row for row in devices if row.get("circuit_id")],
                marker=("DEVICE", "RCP_LIGHT"),
                id_key="circuit_id",
                field_types=_ELECTRICAL_EXACT_FIELDS,
                checks=checks,
                errors=errors,
            )
            _verify_device_coordinates(
                document=document,
                file_name=file_name,
                devices=devices,
                tolerance_mm=tolerance_mm,
                building_rotation_deg=building_rotation_deg,
                checks=checks,
                errors=errors,
            )
        elif discipline == "sanitary":
            fixtures = _rows(composition.get("fixtures"))
            routes = [
                {
                    **row,
                    "route_id": row.get("source_route_id") or row.get("route_id"),
                }
                for row in _rows(composition.get("routes"))
            ]
            _verify_exact_entity_fields(
                document=document,
                file_name=file_name,
                composition_rows=fixtures,
                marker="SANITARY_FIXTURE",
                id_key="fixture_id",
                field_types=_SANITARY_FIXTURE_EXACT_FIELDS,
                checks=checks,
                errors=errors,
            )
            _verify_exact_entity_fields(
                document=document,
                file_name=file_name,
                composition_rows=routes,
                marker=("ROUTE", "SANITARY_RISER"),
                id_key="route_id",
                field_types=_SANITARY_ROUTE_EXACT_FIELDS,
                checks=checks,
                errors=errors,
            )
            _verify_fixture_coordinates(
                document=document,
                file_name=file_name,
                fixtures=fixtures,
                contract=contract,
                tolerance_mm=tolerance_mm,
                building_rotation_deg=building_rotation_deg,
                checks=checks,
                errors=errors,
            )
            _verify_route_coordinates(
                document=document,
                file_name=file_name,
                routes=routes,
                contract=contract,
                tolerance_mm=tolerance_mm,
                building_rotation_deg=building_rotation_deg,
                checks=checks,
                errors=errors,
            )
            _verify_sanitary_references(
                document=document, file_name=file_name,
                fixtures=fixtures, routes=routes, checks=checks, errors=errors,
            )

        _verify_wcs_projection_contract(
            document=document,
            file_name=file_name,
            contract=contract,
            building_rotation_deg=building_rotation_deg,
            checks=checks,
            errors=errors,
        )

        _verify_sheet_contracts(
            document=document,
            file_name=file_name,
            discipline=discipline,
            contract=contract,
            lineage=lineage,
            drawing_model_hash=drawing_hash,
            checks=checks,
            errors=errors,
        )
        file_reports.append(
            {
                "file_name": file_name,
                "discipline": discipline,
                "verdict": "PASS" if len(errors) == file_errors_start else "FAIL",
                "check_count": len(checks) - file_checks_start,
                "error_count": len(errors) - file_errors_start,
                "sha256": actual_sha,
            }
        )

    _verify_plan_coordinate_parity(
        documents=documents,
        contracts=file_contracts,
        sanitary_fixture_types=frozenset(
            (str(row["room_id"]), str(row["fixture_type"]))
            for row in _rows(composition.get("fixtures"))
            if row.get("room_id") and row.get("fixture_type")
        ),
        tolerance_mm=tolerance_mm,
        checks=checks,
        errors=errors,
    )
    for row in file_reports:
        file_name = str(row["file_name"])
        file_checks = [
            check
            for check in checks
            if str(check["check"]).startswith(f"{file_name}:")
        ]
        row["check_count"] = len(file_checks)
        row["error_count"] = sum(not bool(check["pass"]) for check in file_checks)
        row["verdict"] = "PASS" if row["error_count"] == 0 else "FAIL"

    truth_score = round(
        (sum(bool(check["pass"]) for check in checks) / len(checks)) * 100.0,
        2,
    ) if checks else 0.0
    return {
        "schema": DISCIPLINE_TRUTH_SCHEMA,
        "verdict": "FAIL" if errors else "PASS",
        "truth_score": truth_score,
        "checks": checks,
        "files": file_reports,
        "errors": errors,
    }
