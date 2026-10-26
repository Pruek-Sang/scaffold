"""Exact retained CAD input and independent paper-ink/pipe-source checks."""
from __future__ import annotations

from dataclasses import asdict, fields, replace
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Any
import zipfile
import uuid

import ezdxf
from ezdxf import bbox
from ezdxf.addons.drawing.properties import RenderContext

from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.discipline_dxf_package import _PaperSanitaryCallout, _draw_sanitary_paper_callouts
from app.services.generators.drawing_conventions import APPID_SCAFFOLD


INPUT = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_native_sanitary_input.zip"
INPUT_SHA256 = "4afbfed9214cbea7a1ffa346164adf6c22619e0add2d0069440ecf0fd589b38a"


def retained_sanitary_input() -> dict[str, Any]:
    raw = INPUT.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == INPUT_SHA256
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        provenance = json.loads(archive.read("INPUT_PROVENANCE.json"))
        members = {name: archive.read(name) for name in provenance["members"]}
    for name, body in members.items():
        assert len(body) == provenance["members"][name]["bytes"]
        assert hashlib.sha256(body).hexdigest() == provenance["members"][name]["sha256"]
    manifest = json.loads(members["manifest.json"])
    assert all(manifest[key] == value for key, value in provenance["lineage"].items())
    return {"dxf_bytes": members["P-SANITARY.dxf"], "manifest": manifest,
            "contract": json.loads(members["proofs/cad_package_contract.json"]),
            "model": json.loads(members["proofs/drawing_set_model.json"]), "provenance": provenance}


def read_sanitary_document(record: dict[str, Any]) -> Any:
    return ezdxf.read(io.StringIO(record["dxf_bytes"].decode("utf-8-sig")))


def render_actual_sanitary_plan_component(source: Any, directory: Path) -> tuple[Any, dict[str, Any]]:
    """Actual production P overview/zone stages on fresh API/DB export input.

    This intentionally scopes four P plan sheets, not the complete exporter.
    Its local component stamp is NOT a persisted export ID or downloaded CAD.
    """
    from app.services.generators.base import required_generator_lineage
    from app.services.generators.cad_package_contract import build_cad_package_contract, orientation_source_status_from_spec
    from app.services.generators.discipline_dxf_package import _render_discipline
    from app.services.generators.drawing_set_model import build_drawing_set_model
    from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator, SanitaryContributor
    from app.services.generators.drawing_conventions import extract_orientation
    from app.services.generators.sanitary_schedule_presentation import build_sanitary_schedule_presentation
    from tests.helpers.report_architectural_cad import render_architectural_probe

    before = json.dumps(asdict(source), sort_keys=True, default=str)
    assert source.export_id is None and source.dxf_composition is not None
    local_stamp = uuid.uuid5(source.design_run_id, "local-sanitary-plan-component-baseline")
    component = replace(source, export_id=local_stamp)
    model = build_drawing_set_model(component, floors_override=component.dxf_composition.floors)
    payload = model.to_payload()
    presentation = build_sanitary_schedule_presentation(payload)
    contract = build_cad_package_contract(
        model, orientation=extract_orientation(component.spec_json),
        orientation_source_status=orientation_source_status_from_spec(component.spec_json),
        lineage_override={**required_generator_lineage(component), "export_id": str(local_stamp),
                          "spec_version": str(component.spec_version)}, sanitary_presentation=presentation,
    )
    original = next(row for row in contract.files if row.discipline == "sanitary")
    selected = tuple(sheet for sheet in original.sheets if sheet.model_kind in {"sanitary_plan", "sanitary_plan_zone"})
    assert {row.sheet_id for row in selected} == {"P-201", "P-202", "P-211", "P-212"}
    source_documents = {}
    for floor in component.dxf_composition.floors:
        document, _proof = render_architectural_probe(floor, directory / f"base-floor-{floor.floor_number}")
        SanitaryContributor().contribute(
            document.modelspace(), component.dxf_composition.routes, 0, 0,
            "LOCAL_P_PLAN_SOURCE_COMPONENT", floor.floor_number, fixtures=component.dxf_composition.fixtures,
        )
        source_documents[floor.floor_number] = document
    artifact = _render_discipline(
        discipline_contract=replace(original, sheets=selected), package_contract=contract,
        drawing_set_payload=payload, electrical_topology=None, source_documents=source_documents,
        input_data=component, audit_tag="LOCAL_P_PLAN_COMPONENT_NOT_FULL_EXPORT", assembler_factory=CompositeAssembler,
        draw_paper_space=DXFGenerator()._draw_paper_space, sanitary_presentation=presentation,
    )
    assert json.dumps(asdict(source), sort_keys=True, default=str) == before
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "SANITARY-PLAN-COMPONENT.dxf"
    path.write_bytes(artifact.content)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == artifact.sha256
    record = {"scope": "FRESH_REAL_API_DB_P_PLAN_COMPONENT_NOT_FULL_EXPORT_NATIVE_OR_CLOUD",
              "project_id": str(source.project_id), "spec_id": str(source.spec_id),
              "design_run_id": str(source.design_run_id), "persisted_export_id": None,
              "local_component_stamp": str(local_stamp), "dxf_sha256": artifact.sha256,
              "sheets": artifact.manifest_payload()["sheets"],
              "omitted_sheet_ids": [row.sheet_id for row in original.sheets if row not in selected]}
    (directory / "component-source-readback.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return ezdxf.readfile(path), record


def tags(entity: Any) -> dict[str, str]:
    if not entity.has_xdata(APPID_SCAFFOLD):
        return {}
    return {key: value for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000
            and "=" in str(tag.value) for key, value in [str(tag.value).split("=", 1)]}


def own_label_pairs(layout: Any) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for entity in layout:
        data = tags(entity)
        role = data.get("callout_label_role")
        if entity.dxftype() not in {"TEXT", "MTEXT"} or role not in {"name", "reference"}:
            continue
        kind = "room" if data.get("room_label") == "true" else "fixture"
        owner = data.get("room_id") if kind == "room" else data.get("fixture_id")
        assert owner and data.get("cad_sheet_id") == layout.name
        roles = groups.setdefault((kind, owner), {})
        assert role not in roles, (layout.name, owner, role)
        roles[role] = entity
    assert len(groups) > 0
    result = []
    for (kind, owner), roles in groups.items():
        assert set(roles) == {"name", "reference"}, (layout.name, owner, list(roles))
        boxes = {}
        for role, entity in roles.items():
            box = bbox.extents([entity], fast=False)
            assert box.has_data
            boxes[role] = (box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)
        a, b = boxes["name"], boxes["reference"]
        width = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
        height = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
        result.append({"sheet_id": layout.name, "owner_kind": kind, "owner_id": owner,
                       "name": roles["name"].dxf.text, "reference": roles["reference"].dxf.text,
                       "name_handle": roles["name"].dxf.handle, "reference_handle": roles["reference"].dxf.handle,
                       "bounds_paper_mm": boxes, "overlap_area_mm2": width * height,
                       "vertical_overlap_mm": height})
    return result


def replay_actual_sanitary_callout_writer(record: dict[str, Any], sheet_id: str, path: Path) -> Any:
    document = read_sanitary_document(record)
    layout = document.layout(sheet_id)
    rows = next(row for row in record["contract"]["files"] if row["discipline"] == "sanitary")["sheets"]
    payload = dict(next(row for row in rows if row["sheet_id"] == sheet_id))
    assert set(payload) <= {field.name for field in fields(CadSheetContract)}
    policy = payload["viewport_policy"]
    assert set(policy) <= {field.name for field in fields(CadViewportPolicy)}
    payload["viewport_policy"] = CadViewportPolicy(**policy)
    payload["required_features"] = tuple(payload["required_features"])
    sheet = CadSheetContract(**payload)
    callouts = []
    for entity in layout:
        data = tags(entity)
        if data.get("callout_label_role") != "name":
            continue
        kind = "room" if data.get("room_label") == "true" else "fixture"
        owner = data["source_id"] if kind == "room" else data["fixture_id"]
        callouts.append(_PaperSanitaryCallout(
            kind=kind, source_id=owner, display_id=data["display_id"],
            anchor=(float(data["source_anchor_x_mm"]), float(data["source_anchor_y_mm"])),
            fixture_type="room" if kind == "room" else data["fixture_type"], route_type="",
            room_id=data["room_id"], source_status=data["source_status"], display_name=data["visible_name"],
        ))
    expected = {(row.kind, row.source_id, row.display_name, row.display_id) for row in callouts}
    assert len(expected) == len(callouts) > 0
    # Re-run this actual writer stage over its real recorded viewport/context.
    # Old output is removed only in the isolated replay copy, not the retained input.
    for entity in list(layout):
        if tags(entity).get("callout_placement") == "paper_space_rail":
            layout.delete_entity(entity)
    viewport = next(entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1 and entity.dxf.status > 0)
    _draw_sanitary_paper_callouts(layout, sheet=sheet, callouts=callouts, viewport=viewport,
                                audit_tag="LOCAL_ACTUAL_WRITER_REPLAY_NOT_FULL_EXPORT")
    actual = {(row["owner_kind"], row["owner_id"], row["name"], row["reference"]) for row in own_label_pairs(layout)}
    assert actual == expected, "Sanitary writer dropped/duplicated/changed a source label"
    document.saveas(path)
    return ezdxf.readfile(path)


def actual_pipe_entities(document: Any, sheet_id: str) -> list[Any]:
    entities = [entity for entity in document.modelspace().query("LWPOLYLINE")
                if tags(entity).get("cad_sheet_id") == sheet_id and tags(entity).get("route_id")
                and str(entity.dxf.layer).startswith("P-PIPE-")]
    assert len(entities) > 0, f"No actual pipe geometry on {sheet_id}"
    return entities


def replay_current_pipe_style_producer(record: dict[str, Any], sheet_id: str) -> Any:
    from app.services.generators.discipline_dxf_package import _ensure_project_layer
    from app.services.generators.dxf_generator import CompositeAssembler

    original = read_sanitary_document(record)
    assembler = CompositeAssembler()
    for entity in actual_pipe_entities(original, sheet_id):
        data = tags(entity)
        base = data["target_base_layer"]
        target_layer = f"{base}-{sheet_id}-CURRENT-PROFILE"
        _ensure_project_layer(assembler.doc, base, target_layer)
        copy = entity.copy()
        copy.dxf.layer = target_layer
        assembler.msp.add_entity(copy)
    assert len(actual_pipe_entities(assembler.doc, sheet_id)) == len(actual_pipe_entities(original, sheet_id))
    return assembler.doc


def monochrome_pipe_signatures(document: Any, sheet_id: str) -> dict[str, tuple[tuple[float, ...], float]]:
    context = RenderContext(document)
    signatures: dict[str, set[tuple[tuple[float, ...], float]]] = {}
    for entity in actual_pipe_entities(document, sheet_id):
        properties = context.resolve_all(entity)
        signature = (tuple(properties.linetype_pattern), float(properties.lineweight))
        assert signature[1] > 0 and all(math.isfinite(value) for value in signature[0])
        signatures.setdefault(tags(entity)["pipe_type"], set()).add(signature)
    assert all(len(rows) == 1 for rows in signatures.values())
    return {key: next(iter(rows)) for key, rows in signatures.items()}


def verify_overview_pipe_source(record: dict[str, Any], document: Any, sheet_id: str, floor_number: int) -> dict[str, Any]:
    all_source = [row for row in record["model"]["composition"]["routes"] if row["floor_number"] == floor_number]
    risers = [row for row in all_source if row["start_floor_number"] != row["end_floor_number"]]
    assert all(row["direction_label"] == "vertical riser" for row in risers)
    source = [row for row in all_source if row not in risers]
    assert len(source) > 0
    source_by_id = {row["source_route_id"]: row for row in source}
    assert len(source_by_id) == len(source)
    entities = actual_pipe_entities(document, sheet_id)
    ids = [tags(entity)["route_id"] for entity in entities]
    assert len(set(ids)) == len(ids) and set(ids) == set(source_by_id), (
        "R16-PIPE_INVENTORY", sheet_id, sorted(source_by_id), ids)
    file_row = next(row for row in record["manifest"]["cad_package_contract"]["discipline_files"] if row["discipline"] == "sanitary")
    summary = next(row for row in file_row["sheets"] if row["sheet_id"] == sheet_id)
    tx, ty = summary["presentation_bay_translation_mm"]
    for entity in entities:
        data = tags(entity)
        assert float(data["wcs_rotation_deg"]) == 0, "This retained-input control is north/WCS-only"
        row = source_by_id[data["route_id"]]
        expected = [(point["x_mm"] + tx, point["y_mm"] + ty) for point in row["vertices"]]
        points = list(entity.get_points("xy"))
        assert len(points) == len(expected)
        assert all(math.dist(a, b) < 1e-6 for a, b in zip(points, expected, strict=True)), (
            "R16-PIPE_VERTEX", sheet_id, data["route_id"], points, expected)
        assert float(data["diameter_mm"]) == row["diameter_mm"]
        assert data["type"] == row["route_type"] and data["fixture_id"] == (row["fixture_id"] or "")
        assert data["source_model_hash"] == row["source_ref"]["source_model_hash"]
        assert data["slope_percent"] == (str(row["slope_percent"]) if row["slope_percent"] is not None else "")
        assert entity.dxf.invisible == 0
    riser_ids = []
    if risers:
        levels = {row["floor_number"]: row["level_z_mm"] for row in record["model"]["composition"]["floors"]}
        for row in risers:
            route_id = row["source_route_id"]
            lines = [entity for entity in document.modelspace().query("LINE")
                     if tags(entity).get("cad_sheet_id") == "P-401" and tags(entity).get("route_id") == route_id]
            assert len(lines) == 1, ("R16-RISER_INVENTORY", route_id, len(lines))
            line = lines[0]
            data = tags(line)
            assert float(data["diameter_mm"]) == row["diameter_mm"]
            assert int(data["start_floor_number"]) == row["start_floor_number"]
            assert int(data["end_floor_number"]) == row["end_floor_number"]
            assert data["source_model_hash"] == row["source_ref"]["source_model_hash"]
            start, end = line.dxf.start, line.dxf.end
            expected_span = abs(levels[row["end_floor_number"]] - levels[row["start_floor_number"]])
            assert abs(end.x - start.x) < 1e-6 and abs(abs(end.y - start.y) - expected_span) < 1e-6
            riser_ids.append(route_id)
    return {"sheet_id": sheet_id, "floor_number": floor_number, "route_ids": sorted(ids),
            "riser_ids_verified_in_P401": sorted(riser_ids),
            "count": len(ids), "source_scope": "RETAINED_OVERVIEW_2D_PARITY_NOT_HYDRAULIC_OR_XYZ_SAFETY"}
