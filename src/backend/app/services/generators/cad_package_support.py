"""Source-linked support files for an engineer-takeover CAD package.

The helpers in this module only serialize an existing CAD package contract.
They do not read the Brief, query the database, or derive engineering values.
"""

from __future__ import annotations

from app.services.generators.pdf_archival import finalize_archival_pdf

import hashlib
import io
import json
import textwrap
from pathlib import Path
from typing import Any, Mapping, Sequence

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.cad_package_contract import CadPackageContract
from app.services.generators.pdf_fonts import get_pdf_font_name


CAD_CROSS_ARTIFACT_TRACE_SCHEMA = "scaffold.cad_cross_artifact_trace/1"
CAD_SUPPORT_ASSET_SCHEMA = "scaffold.cad_support_assets/1"
_ASSET_DIR = Path(__file__).resolve().parents[2] / "assets" / "cad"
_SUPPORT_ASSETS = {
    "SCAFFOLD.dws": "SCAFFOLD.dws",
    "plot-styles/SCAFFOLD-MONO.ctb": "SCAFFOLD-MONO.ctb",
}


def load_cad_support_assets() -> tuple[dict[str, bytes], dict[str, Any]]:
    """Load versioned native CAD assets and return byte-level provenance."""

    content: dict[str, bytes] = {}
    rows: list[dict[str, Any]] = []
    for package_path, asset_name in _SUPPORT_ASSETS.items():
        asset_path = _ASSET_DIR / asset_name
        try:
            data = asset_path.read_bytes()
        except OSError as exc:
            raise ValueError(f"Required CAD support asset is unavailable: {asset_path}") from exc
        if package_path.endswith(".dws") and not data.startswith(b"AC10"):
            raise ValueError(f"CAD standards asset is not a native DWS/DWG file: {asset_path}")
        if package_path.endswith(".ctb") and not data.startswith(
            b"PIAFILEVERSION_2.0,CTBVER1"
        ):
            raise ValueError(f"CAD plot-style asset is not a native CTB file: {asset_path}")
        content[package_path] = data
        rows.append(
            {
                "package_path": package_path,
                "asset_name": asset_name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "native_format": "DWS" if package_path.endswith(".dws") else "CTB",
                "provenance": (
                    "AutoCAD 2026 SAVEAS Standards from the canonical SCAFFOLD "
                    "layer/text/dimension-style registry."
                    if package_path.endswith(".dws")
                    else "AutoCAD 2026 monochrome CTB with charcoal ink #1E242C; "
                    "the 255 ACI entries preserve entity lineweights."
                ),
            }
        )
    return content, {"schema": CAD_SUPPORT_ASSET_SCHEMA, "files": rows}


def _sheet_ids(
    contract: CadPackageContract,
    *,
    discipline: str,
    model_kinds: Sequence[str],
    floor_number: int | None = None,
) -> list[str]:
    discipline_file = next(
        (item for item in contract.files if item.discipline == discipline),
        None,
    )
    if discipline_file is None:
        return []
    return [
        sheet.sheet_id
        for sheet in discipline_file.sheets
        if sheet.model_kind in model_kinds
        and (floor_number is None or sheet.floor_number == floor_number)
    ]


def _cad_targets(
    contract: CadPackageContract,
    *,
    discipline: str,
    model_kinds: Sequence[str],
    floor_number: int | None = None,
) -> list[dict[str, str]]:
    discipline_file = next(
        (item for item in contract.files if item.discipline == discipline),
        None,
    )
    if discipline_file is None:
        return []
    return [
        {"file_name": discipline_file.file_name, "sheet_id": sheet_id}
        for sheet_id in _sheet_ids(
            contract,
            discipline=discipline,
            model_kinds=model_kinds,
            floor_number=floor_number,
        )
    ]


def build_cad_cross_artifact_trace(
    contract: CadPackageContract,
    drawing_set_payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Map source IDs to CAD files/sheets without claiming missing export parity."""

    composition = drawing_set_payload.get("composition")
    if not isinstance(composition, Mapping):
        raise ValueError("DrawingSet composition is required for CAD cross-artifact trace")
    entries: list[dict[str, Any]] = []
    floors = composition.get("floors")
    for floor in floors if isinstance(floors, list) else []:
        if not isinstance(floor, Mapping):
            continue
        floor_number = int(floor.get("floor_number") or 0)
        architecture_targets = _cad_targets(
            contract,
            discipline="architecture",
            model_kinds=("floor_plan",),
            floor_number=floor_number,
        )
        for collection_name, id_key, semantic_type in (
            ("rooms", "id", "room"),
            ("openings", "id", "opening"),
        ):
            rows = floor.get(collection_name)
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, Mapping) or not row.get(id_key):
                    continue
                entries.append(
                    {
                        "semantic_type": semantic_type,
                        "semantic_id": str(row[id_key]),
                        "floor_number": floor_number,
                        "source_ref": row.get("source_ref") or {},
                        "cad_targets": architecture_targets,
                        "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
                    }
                )

    for row in composition.get("devices", []):
        if not isinstance(row, Mapping) or not row.get("circuit_id"):
            continue
        floor_number = int(row.get("floor_number") or 0)
        entries.append(
            {
                "semantic_type": "circuit",
                "semantic_id": str(row["circuit_id"]),
                "floor_number": floor_number,
                "source_ref": row.get("source_ref") or {},
                "cad_targets": _cad_targets(
                    contract,
                    discipline="electrical",
                    model_kinds=("lighting_rcp", "power_plan", "sld", "panel_schedule"),
                    floor_number=None,
                ),
                "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
            }
        )

    for row in composition.get("fixtures", []):
        if not isinstance(row, Mapping):
            continue
        fixture_id = row.get("fixture_id") or row.get("plumbing_fixture_id") or row.get("id")
        if not fixture_id:
            continue
        floor_number = int(row.get("floor_number") or 0)
        entries.append(
            {
                "semantic_type": "fixture",
                "semantic_id": str(fixture_id),
                "floor_number": floor_number,
                "source_ref": row.get("source_ref") or {},
                "cad_targets": _cad_targets(
                    contract,
                    discipline="sanitary",
                    model_kinds=(
                        "sanitary_plan",
                        "sanitary_plan_zone",
                        "sanitary_riser",
                        "fixture_pipe_schedule",
                    ),
                    floor_number=None,
                ),
                "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
            }
        )

    for row in composition.get("routes", []):
        if not isinstance(row, Mapping):
            continue
        route_id = row.get("source_route_id") or row.get("route_id")
        if not route_id:
            continue
        floor_number = int(row.get("floor_number") or 0)
        entries.append(
            {
                "semantic_type": "route",
                "semantic_id": str(route_id),
                "floor_number": floor_number,
                "source_ref": row.get("source_ref") or {},
                "cad_targets": _cad_targets(
                    contract,
                    discipline="sanitary",
                    model_kinds=(
                        "sanitary_plan",
                        "sanitary_plan_zone",
                        "sanitary_riser",
                    ),
                    floor_number=None,
                ),
                "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
            }
        )

    payload: dict[str, Any] = {
        "schema": CAD_CROSS_ARTIFACT_TRACE_SCHEMA,
        "lineage": dict(contract.lineage),
        "drawing_model_hash": contract.drawing_model_hash,
        "status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
        "entries": sorted(
            entries,
            key=lambda item: (item["semantic_type"], item["semantic_id"]),
        ),
        "unproven_domains": [
            "Canvas/PDF/XLSX bytes from the same export registry",
            "BOQ row parity",
            "dimension-label parity against paired floor-plan PDF",
        ],
    }
    semantic_payload = dict(payload)
    payload["trace_hash"] = hashlib.sha256(
        json.dumps(
            semantic_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()
    return payload


def build_assumptions_and_gaps_pdf(
    contract: CadPackageContract,
    engineering_gaps: Mapping[str, Any],
) -> bytes:
    """Render a human-readable, non-construction gap register from the contract."""

    buffer = io.BytesIO()
    page_width, page_height = A4
    canvas = pdf_canvas.Canvas(buffer, pagesize=A4, pageCompression=1)
    canvas.setTitle("SCAFFOLD CAD Assumptions and Engineering Gaps")
    left = 42.0
    top = page_height - 42.0
    y = top

    def draw_line(value: str, *, bold: bool = False, size: float = 9.0) -> None:
        nonlocal y
        wrapped = textwrap.wrap(value, width=102) or [""]
        for line in wrapped:
            if y < 48.0:
                canvas.showPage()
                y = top
            canvas.setFont(get_pdf_font_name(bold=bold), size)
            canvas.drawString(left, y, line)
            y -= size + 3.0

    draw_line("SCAFFOLD CAD ASSUMPTIONS AND ENGINEERING GAPS", bold=True, size=14.0)
    draw_line("NOT FOR CONSTRUCTION - ENGINEER REVIEW REQUIRED", bold=True, size=11.0)
    y -= 5.0
    for key in ("project_id", "spec_id", "design_run_id", "export_id"):
        draw_line(f"{key.upper()}: {contract.lineage[key]}")
    draw_line(f"DRAWING MODEL HASH: {contract.drawing_model_hash}")
    draw_line(f"SOURCE STATUS: {contract.source_status}")
    coordinate = contract.coordinate_system
    draw_line(
        "WCS: X={x}, Y={y_axis}, units={units}, orientation={orientation}, "
        "rotation={rotation:g} deg, source={source}".format(
            x=coordinate.x_axis,
            y_axis=coordinate.y_axis,
            units=coordinate.units,
            orientation=coordinate.orientation,
            rotation=coordinate.building_rotation_deg,
            source=coordinate.source_status,
        )
    )
    y -= 8.0
    draw_line("DISCIPLINE STATUS", bold=True, size=11.0)
    for discipline in contract.files:
        draw_line(
            f"{discipline.file_name}: {discipline.final_status}; "
            f"sheets={len(discipline.sheets)}; gaps={len(discipline.gaps)}"
        )
    for omission in contract.not_generated:
        draw_line(f"{omission.discipline}: {omission.status}; {omission.reason}")
    y -= 8.0
    draw_line("ENGINEERING GAPS", bold=True, size=11.0)
    gap_rows = engineering_gaps.get("gaps")
    if isinstance(gap_rows, list) and gap_rows:
        for gap in gap_rows:
            if isinstance(gap, Mapping):
                draw_line(
                    "{file} / {code} / {severity}: {message}".format(
                        file=gap.get("file_name") or "PACKAGE",
                        code=gap.get("code") or "UNSPECIFIED",
                        severity=gap.get("severity") or "needs_review",
                        message=gap.get("message") or "No detail provided.",
                    )
                )
    else:
        draw_line("No declared engineering gaps. This does not replace engineer review.")
    y -= 8.0
    draw_line("UNSUPPORTED CAPABILITIES", bold=True, size=11.0)
    for capability in contract.unsupported_capabilities:
        draw_line(f"{capability}: NOT GENERATED")
    canvas.save()
    return finalize_archival_pdf(buffer.getvalue())
