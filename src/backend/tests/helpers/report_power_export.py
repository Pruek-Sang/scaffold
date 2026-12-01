"""Read real downloaded power sheets; never substitute a partial DXF for a ZIP."""
from __future__ import annotations

from collections import Counter
import io
import json
import math
from typing import Any
import zipfile

import ezdxf
from ezdxf import bbox
from ezdxf.math import Matrix44

from app.services.generators.cad_rendered_drafting_gate import _model_metrics, _power_device_annotation_errors
from app.services.generators.cad_font_profile import FONT_FAMILY
from app.services.generators.cad_font_readback import cad_font_profile_required, verify_cad_font_package
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_rcp_export import verify_rcp_sheet_controls


def verify_downloaded_rcp_sheets(content: bytes, source: Any) -> list[dict[str, Any]]:
    font = verify_cad_font_package(content)
    return _verify_rcp_content(content, source, (FONT_FAMILY, False, False), font,
                               "CANONICAL_BYTE_STYLE_BOUND")


def verify_legacy_rcp_reference(content: bytes, source: Any) -> list[dict[str, Any]]:
    """Historical evidence only; never an admission path for current API output."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    contract = json.loads(bundle["proofs/cad_package_contract.json"])
    assert contract.get("schema") == "scaffold.cad_package_contract/1" and not cad_font_profile_required(
        contract, bundle), "LEGACY_RCP_REFERENCE_HAS_CANONICAL_FONT_CLAIM"
    return _verify_rcp_content(content, source, ("Arial", False, False), {},
                               "LEGACY_REFERENCE_ONLY_NOT_CURRENT")


def _verify_rcp_content(content: bytes, source: Any, face: tuple[str, bool, bool],
                        font: dict[str, object], scope: str) -> list[dict[str, Any]]:
    composition = source.dxf_composition
    assert composition is not None
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        electrical = next(row for row in contract["files"] if row["discipline"] == "electrical")
        document = ezdxf.read(io.StringIO(archive.read(electrical["file_name"]).decode("utf-8-sig")))
    sheets = [row for row in electrical["sheets"] if row["model_kind"] == "lighting_rcp"]
    assert {row["floor_number"] for row in sheets if not row.get("viewport_crop_mode")} == {
        floor.floor_number for floor in composition.floors}, "RCP_EXPORT_OVERVIEW_FLOORS"
    floors = {floor.floor_number: floor for floor in composition.floors}
    summaries = {sheet["sheet_id"]: sheet for file in manifest["cad_package_contract"]["discipline_files"]
                 if file["file_name"] == electrical["file_name"] for sheet in file["sheets"]}
    labels = {str(device.id): str(device.label or "") for device in composition.devices}
    records = []
    for sheet in sheets:
        record = verify_rcp_sheet_controls(document, sheet, floors[sheet["floor_number"]], composition.devices,
            float(contract["coordinate_system"]["building_rotation_deg"]), composition.stair_sources)
        identity = sheet["sheet_id"]
        text = [entity for entity in document.modelspace() if data(entity).get("cad_sheet_id") == identity
                and entity.dxftype() in {"TEXT", "MTEXT"} and "WCS_NORTH" not in markers(entity)]
        text.extend(entity for entity in document.layout(identity).query("TEXT MTEXT")
                    if {"RCP_DEVICE_CALLOUT", "RCP_ROOM_CALLOUT"}.intersection(markers(entity)))
        assert text and all(document.styles.get(entity.dxf.style).get_extended_font_data() == face
                            for entity in text), ("RCP_EXPORT_FONT_FACE_UNSPECIFIED", identity)
        metrics = _model_metrics(document, summaries[identity], labels)
        critical = ("collision_pair_count", "dimension_geometry_collision_count", "dimension_graphics_error_count", "rcp_device_boundary_overlap_count",
                    "rcp_device_annotation_error_count", "small_text_count", "leader_overlap_count",
                    "leader_self_intersection_count", "parallel_leader_ink_violation_count",
                    "leader_text_clearance_violation_count", "text_zone_overflow_count", "paper_clipped_entity_count")
        failures = {key: metrics[key] for key in critical if metrics[key] != 0}
        assert failures == {}, ("RCP_EXPORT_ACTUAL_INK", identity, failures)
        record.update(font_face=list(face), font_profile_id=font.get("profile_id"),
            font_sha256=font.get("font_sha256"), font_evidence_scope=scope,
            font_annotation_count=len(text), metrics=metrics, critical_failures=failures)
        records.append(record)
    return records


def verify_downloaded_power_sheets(content: bytes, source: Any, export_id: str) -> list[dict[str, Any]]:
    """Exact source inventory/scale plus retained detailed annotation reader.

    The production drafting reader supplements, not replaces, independent
    source/serialized-inventory checks. Native/physical wiring remain separate.
    """
    verify_cad_font_package(content)
    composition = source.dxf_composition
    assert composition is not None
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert archive.testzip() is None, "R16-POWER_ZIP_CRC"
        assert len(archive.namelist()) == len(set(archive.namelist())), "R16-POWER_ZIP_DUPLICATE"
        manifest = json.loads(archive.read("manifest.json"))
        for key in ("project_id", "spec_id", "design_run_id"):
            assert manifest[key] == str(getattr(source, key)), ("R16-POWER_LINEAGE", key)
        assert manifest["export_id"] == export_id, "R16-POWER_EXPORT_ID"
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        electrical = next(row for row in contract["files"] if row["discipline"] == "electrical")
        emitted = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                       if row["file_name"] == electrical["file_name"])
        emitted_sheets = {row["sheet_id"]: row for row in emitted["sheets"]}
        assert len(emitted_sheets) == len(emitted["sheets"]), "R16-POWER_DUPLICATE_SHEET_SUMMARY"
        document = ezdxf.read(io.StringIO(archive.read(electrical["file_name"]).decode("utf-8-sig")))
    assert document.header["$INSUNITS"] == 4, "R16-POWER_MODEL_UNITS"
    sheets = [row for row in electrical["sheets"] if row["model_kind"] == "power_plan"]
    overview_ids = {f"E-2{floor.floor_number:02d}" for floor in composition.floors}
    assert {row["sheet_id"] for row in sheets if not row.get("viewport_crop_mode")} == overview_ids
    devices = {str(row.id): row for row in composition.devices if row.device_type not in {
        "light", "light_fixture", "lighting_fixture"} and row.properties.get("render_scope") != "electrical_sld"}
    assert devices, "R16-POWER_SOURCE_EMPTY"
    labels = {key: str(row.label or "") for key, row in devices.items()}
    types = {key: row.device_type for key, row in devices.items()}
    details = {row["sheet_id"]: row for row in sheets if row.get("viewport_crop_mode")}
    # Zone ownership requires the whole symbol, not only its insertion point.
    # Recover actual overview contours in source coordinates before inspecting
    # zones, so a missing zone symbol cannot also remove its expected bounds.
    symbol_bounds = {}
    rotation = math.radians(float(contract["coordinate_system"]["building_rotation_deg"]))
    cos_angle, sin_angle = math.cos(rotation), math.sin(rotation)
    for floor in composition.floors:
        overview = f"E-2{floor.floor_number:02d}"
        rows = [row for row in document.modelspace().query("INSERT")
                if data(row).get("cad_sheet_id") == overview and "DEVICE" in markers(row)]
        wanted = {key for key, row in devices.items() if row.floor_number == floor.floor_number}
        assert Counter(data(row).get("device_id") for row in rows) == Counter({key: 1 for key in wanted}), (
            "R16-POWER_OVERVIEW_SOURCE_INVENTORY", overview)
        offsets = []
        for row in rows:
            source_device = devices[data(row)["device_id"]]
            x, y = source_device.x_mm, source_device.y_mm
            offsets.append((row.dxf.insert.x-(cos_angle*x+sin_angle*y),
                            row.dxf.insert.y-(-sin_angle*x+cos_angle*y)))
        assert offsets and all(math.dist(offset, offsets[0]) < 1e-6 for offset in offsets), (
            "R16-POWER_SOURCE_COORDINATES", overview, offsets)
        for row in rows:
            unprojected = row.copy()
            unprojected.translate(-offsets[0][0], -offsets[0][1], 0)
            unprojected.transform(Matrix44.z_rotate(rotation))
            extent = bbox.extents([unprojected], fast=False)
            assert extent.has_data, ("R16-POWER_SOURCE_SYMBOL_BOUNDS", overview, row.dxf.handle)
            symbol_bounds[data(row)["device_id"]] = (extent.extmin.x, extent.extmin.y,
                                                     extent.extmax.x, extent.extmax.y)
    records = []
    detail_coverage: dict[int, set[str]] = {}
    for sheet in sheets:
        identity = sheet["sheet_id"]
        assert identity in document.layout_names(), ("R16-POWER_MISSING_LAYOUT", identity)
        layout = document.layout(identity)
        views = [row for row in layout.query("VIEWPORT") if row.dxf.id > 1 and row.dxf.status > 0]
        assert len(views) == 1, ("R16-POWER_VIEWPORT_COUNT", identity)
        viewport = views[0]
        scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
        assert math.isfinite(scale) and scale > 0
        summary = emitted_sheets[identity]
        assert summary["viewport_scale"] == f"1:{scale:g}", ("R16-POWER_MEASURED_SCALE", identity, scale)
        assert summary["requested_scale"] == sheet["scale"]
        assert summary["model_kind"] == sheet["model_kind"] and summary["floor_number"] == sheet["floor_number"]
        if sheet.get("viewport_crop_mode"):
            assert abs(scale-50.) < 1e-8, ("R16-POWER_DETAIL_SCALE", identity, scale)
            assert sheet["power_annotation_mode"] == "full_detail"
        elif sheet["viewport_policy"]["paper_format"] == "A2":
            assert abs(scale-100.) < 1e-8, ("R16-POWER_A2_SCALE", identity, scale)
            assert (layout.dxf.paper_width, layout.dxf.paper_height) == (594., 420.)
        title = [row for row in layout.query("INSERT") if row.dxf.name == "SCAFFOLD-TITLEBLOCK"]
        assert len(title) == 1 and title[0].get_attrib_text("SCALE") == f"1:{scale:g}", (
            "R16-POWER_PRINTED_SCALE", identity, scale)
        bars = list(layout.query('LWPOLYLINE[layer=="X-SCBAR"]'))
        extent = bbox.extents(bars, fast=False)
        assert len(bars) == 5 and abs(extent.size.x-5000./scale) < 1e-6, (
            "R16-POWER_SCALE_BAR", identity)
        actual = [row for row in document.modelspace().query("INSERT")
                  if data(row).get("cad_sheet_id") == identity and "DEVICE" in markers(row)]
        counts = Counter(data(row).get("device_id") for row in actual)
        assert all(count == 1 for count in counts.values()), ("R16-POWER_DUPLICATE_DEVICE", identity, counts)
        wanted = {key for key, row in devices.items() if row.floor_number == sheet["floor_number"]}
        if sheet.get("viewport_crop_mode"):
            x0, y0, x1, y1 = sheet["viewport_crop_bounds_mm"]
            wanted = {key for key in wanted if x0 <= symbol_bounds[key][0] and y0 <= symbol_bounds[key][1]
                      and symbol_bounds[key][2] <= x1 and symbol_bounds[key][3] <= y1}
            detail_coverage.setdefault(sheet["floor_number"], set()).update(counts)
        assert set(counts) == wanted, ("R16-POWER_DEVICE_INVENTORY", identity,
            {"missing": sorted(wanted-set(counts)), "extra": sorted(set(counts)-wanted)})
        errors = _power_device_annotation_errors(document, sheet, labels, types)
        assert errors == (), ("R16-E201202-3/R16-E202Z01-1", identity, errors)
        paper_text = [row.dxf.text for row in layout.query("TEXT")]
        for target in sheet.get("power_detail_sheet_ids", []):
            assert target in details and details[target]["floor_number"] == sheet["floor_number"], (
                "R16-POWER_DETAIL_LINK_TARGET", identity, target)
            assert any(target in text for text in paper_text), ("R16-POWER_VISIBLE_DETAIL_LINK", identity, target)
        metrics = _model_metrics(document, summary, labels, types)
        critical_fields = ("collision_pair_count", "dimension_geometry_collision_count", "dimension_graphics_error_count",
            "power_device_boundary_overlap_count", "power_device_annotation_error_count",
            "small_text_count", "unreadable_text_rotation_count", "leader_self_intersection_count",
            "leader_overlap_count", "parallel_leader_ink_violation_count",
            "leader_text_clearance_violation_count", "text_zone_overflow_count",
            "paper_clipped_entity_count", "viewport_outside_printable_area_count",
            "viewport_clipped_entity_count")
        records.append({"sheet_id": identity, "actual_scale": scale, "device_ids": sorted(counts),
            "power_annotation_mode": sheet["power_annotation_mode"], "metrics": metrics,
            "critical_failures": {key: metrics[key] for key in critical_fields if metrics[key] != 0}})
    for overview in (row for row in sheets if row.get("power_detail_sheet_ids")):
        wanted = {key for key, row in devices.items() if row.floor_number == overview["floor_number"]}
        assert detail_coverage.get(overview["floor_number"]) == wanted, (
            "R16-POWER_ENLARGED_COVERAGE", overview["sheet_id"], sorted(wanted))
    return records
