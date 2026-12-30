"""Real hosted wet-room source must fit without cropping its measured truth."""
from __future__ import annotations

from dataclasses import asdict
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import zipfile

import ezdxf
import math
import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import (
    build_cad_package_contract,
    cad_paper_size_mm,
    usable_cad_viewport_size_mm,
)
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.discipline_dxf_package import _discard_unseen_grid_gap_segments, _gap_power_grid_at_paper_tags
from app.services.generators.cad_rendered_drafting_gate import (
    _active_viewport, _bounds_overlap, _entity_bounds, _paper_callout_text_collisions,
    _model_metrics, _paper_north_annotation_collisions,
)
from app.services.generators.cad_truth_gate import (
    _verify_sheet_contracts, expected_sheet_paper_contract, verify_cad_package_truth,
)
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_wet_room_export import verify_downloaded_wet_room_dimensions
from tests.helpers.cad_symbols import symbol_parts


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_hosted_wet_frame_20261027.zip"
ACTUAL_A2_PACKAGE = FIXTURE.with_name("phase28i_wet_a2_truth_red_20261027.zip")


def test_native_media_reader_accepts_actual_package_and_rejects_invalid_contracts():
    root = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(root / "scratch/test_phase28i_native_wet_media.ps1"),
         "-PackageZip", str(ACTUAL_A2_PACKAGE)],
        cwd=root, capture_output=True, text=True, check=True,
    )
    assert "actual wet A2, small A3, power A2 and 7 mutations PASS; NOT AutoCAD plot proof" in result.stdout


def test_rendered_gate_reports_actual_frozen_north_marker_collision():
    with zipfile.ZipFile(ACTUAL_A2_PACKAGE) as archive:
        document = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8")))
    count, examples = _paper_north_annotation_collisions(document.layout("E-201-Z02"))
    assert count == 1, examples
    assert any("Air-conditioning unit" in example and "north" in example.lower() for example in examples)


@pytest.mark.parametrize("twist", [0, 90])
def test_zone_grid_cleanup_preserves_visible_and_unmodified_grid(twist: int):
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    viewport = document.layouts.new("GRID-TEST").add_viewport(
        center=(100, 100), size=(100, 100), view_center_point=(100, 100), view_height=100,
    )
    viewport.dxf.view_twist_angle = twist
    inverse = viewport.get_transformation_matrix()
    inverse.inverse()
    model = document.modelspace()

    def line(start: tuple[float, float], end: tuple[float, float], split: bool):
        entity = model.add_line(inverse.transform((*start, 0)), inverse.transform((*end, 0)))
        entity.set_xdata("SCAFFOLD", [(1000, "GRID"), *([(1000, "GRID_GAP_SEGMENT")] if split else [])])
        return entity

    visible = line((80, 80), (120, 80), True)
    offscreen_split = line((10, 10), (20, 10), True)
    offscreen_source = line((10, 20), (20, 20), False)
    entities = [visible, offscreen_split, offscreen_source]
    _discard_unseen_grid_gap_segments(entities, viewport)
    assert entities == [visible, offscreen_source]
    assert visible.is_alive and offscreen_source.is_alive and not offscreen_split.is_alive
    # The paper tag crosses the model grid even when the viewport is rotated.
    tag = document.layout("GRID-TEST").add_text("R-C-06-1", dxfattribs={"insert": (90, 79), "height": 2.5})
    tag.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, "device_tag=R-C-06-1")])
    _gap_power_grid_at_paper_tags(entities, document.layout("GRID-TEST"), viewport)
    assert len(entities) == 3 and offscreen_source in entities
    projected = viewport.get_transformation_matrix()
    left = projected.transform(visible.dxf.end)
    right = projected.transform(entities[-1].dxf.start)
    assert left.x < 90 and right.x > 100 and math.isclose(left.y, 80) and math.isclose(right.y, 80)
    assert tag.dxf.text == "R-C-06-1" and tag.dxf.insert.x == 90
    assert projected.transform(visible.dxf.start).x == pytest.approx(80)
    assert projected.transform(entities[-1].dxf.end).x == pytest.approx(120)



def _actual_source():
    archive_bytes = FIXTURE.read_bytes()
    assert sha256(archive_bytes).hexdigest() == "1c8dd858810c3c14ed236b22dc6fa4803ee68e580b7bda4c0da70f62a8e3e7fa"
    with zipfile.ZipFile(FIXTURE) as archive:
        record = json.loads(archive.read("provenance.json"))
        source_bytes = archive.read("source-input.json")
        drawing = archive.read("actual-failed-frame.dxf")
    assert record["scope"] == "ACTUAL_EXISTING_REGRESSION_FAILURE_NOT_API_NATIVE_OR_DEPLOYED_CLOUD"
    assert sha256(source_bytes).hexdigest() == record["source_sha256"] == "bdb7153a74c8b965dbfe9c95269ee574b8a61838c243086e73e5d1c649d59231"
    assert sha256(drawing).hexdigest() == record["dxf_sha256"] == "a19bcc8f9a6c75e1b8b63bc4f5c3091fde0802ad692bfea0e70c726a4e024de3"
    return GeneratorInput.from_dict(json.loads(source_bytes))


def test_actual_failed_wet_room_uses_true_scale_on_larger_paper_when_needed():
    source = _actual_source()
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    drawing_set = build_drawing_set_model(source)
    payload = drawing_set.to_payload()
    contract = build_cad_package_contract(drawing_set, orientation="north")
    sanitary = next(file for file in contract.files if file.discipline == "sanitary")
    details = [sheet for sheet in sanitary.sheets if sheet.model_kind == "wet_room_detail"]
    assert [sheet.sheet_id for sheet in details] == ["P-701", "P-702", "P-703"]
    first = details[0]
    assert first.viewport_policy is not None
    assert first.viewport_policy.paper_format == "A2", "Real owned dimensions overflow A3 at 1:25"
    assert cad_paper_size_mm(first.viewport_policy) == (594., 420.)
    assert first.scale == "1:25" and first.viewport_policy.allowed_scales == (25,)
    assert first.viewport_crop_mode == "source_wet_room" and first.viewport_crop_bounds_mm is None
    paper = usable_cad_viewport_size_mm(first.viewport_policy)
    assert paper[0] > 308 and paper[1] > 170
    assert [sheet.viewport_policy.paper_format for sheet in details[1:]] == ["A3", "A3"]
    assert len(payload["composition"]["fixtures"]) == 9
    assert all(sheet.viewport_crop_source_id for sheet in details)
    assert before == json.dumps(asdict(source), sort_keys=True, default=str)


@pytest.mark.asyncio
async def test_actual_full_dxf_delivers_a2_wet_detail_with_owned_dimensions_and_north(tmp_path: Path):
    source = _actual_source()
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    result = await DXFGenerator().generate(source)
    (tmp_path / "package.zip").write_bytes(result.content)
    truth = verify_cad_package_truth(result.content)
    assert truth["verdict"] == "PASS", truth["errors"]
    wet_records = verify_downloaded_wet_room_dimensions(result.content)
    assert [row["sheet_id"] for row in wet_records] == ["P-701", "P-702", "P-703"]
    assert all(row["actual_scale"] == 25 and not row["critical_failures"] for row in wet_records)
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        with zipfile.ZipFile(ACTUAL_A2_PACKAGE) as historical:
            old_manifest = json.loads(historical.read("manifest.json"))
            for key in ("project_id", "spec_id", "design_run_id", "export_id"):
                assert manifest[key] == old_manifest[key] == str(getattr(source, key)), key
            for member in ("proofs/drawing_set_model.json", "proofs/drawing_set_source_map.json",
                           "proofs/standards_report.json", "proofs/calculation_truth_audit.json"):
                assert archive.read(member) == historical.read(member), member
        elevation_dimensions = [row for row in truth["checks"] if ":elevation_dimensions:" in row["check"]]
        assert {row["check"] for row in elevation_dimensions} == {
            f"A-ARCH.dxf:elevation_dimensions:{direction}" for direction in ("SOUTH", "NORTH", "WEST", "EAST")
        }
        assert all(row["pass"] and row["evidence"]["expected"] == row["evidence"]["actual"] == 2
                   and row["evidence"]["issues"] == [] for row in elevation_dimensions), elevation_dimensions
        sanitary = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                        if row["discipline"] == "sanitary")
        sheets = {row["sheet_id"]: row for row in sanitary["sheets"]}
        assert sheets["P-701"]["viewport_policy"]["paper_format"] == "A2"
        document = ezdxf.read(io.StringIO(archive.read(sanitary["file_name"]).decode("utf-8")))
        electrical = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                          if row["discipline"] == "electrical")
        electrical_document = ezdxf.read(io.StringIO(archive.read(electrical["file_name"]).decode("utf-8")))
    arrow_conflicts = []
    for electrical_layout in electrical_document.layouts:
        if electrical_layout.name == "Model":
            continue
        north_count, north_examples = _paper_north_annotation_collisions(electrical_layout)
        assert north_count == 0, (electrical_layout.name, north_examples)
        arrow = [entity for entity in symbol_parts(electrical_layout) if "WCS_NORTH" in markers(entity)]
        labels = [entity for entity in electrical_layout if entity.dxftype() in {"TEXT", "MTEXT"}
                  and data(entity).get("device_label_field")]
        for label in labels:
            for component in arrow:
                label_box, component_box = _entity_bounds(label), _entity_bounds(component)
                assert label_box is not None and component_box is not None
                if _bounds_overlap(label_box, component_box):
                    arrow_conflicts.append((electrical_layout.name, data(label).get("circuit_id"),
                                            data(component).get("north_component")))
    assert not arrow_conflicts, f"Electrical label obscures north marker: {arrow_conflicts}"
    for electrical_sheet in electrical["sheets"]:
        if electrical_sheet.get("viewport_crop_mode") == "source_plan_zone":
            metrics = _model_metrics(electrical_document, electrical_sheet)
            assert metrics["viewport_clipped_entity_count"] == 0, (
                electrical_sheet["sheet_id"], metrics["viewport_clipped_entity_examples"]
            )
    layout = document.layout("P-701")
    collisions, examples = _paper_callout_text_collisions(document.layout("P-201"))
    assert collisions == 0, f"P-201 paper callout clearance: {examples}"
    assert layout.dxf.paper_size == "ISO_full_bleed_A2_(594.00_x_420.00_MM)"
    viewport = _active_viewport(layout)
    assert viewport is not None and viewport.dxf.view_height / viewport.dxf.height == 25.
    north = [entity for entity in symbol_parts(layout)
             if "WCS_NORTH" in markers(entity) and data(entity).get("cad_sheet_id") == "P-701"]
    assert Counter(data(entity).get("north_component") for entity in north) == {
        "stem": 1, "head": 2, "label": 1,
    }, "Owned paper-space north arrow must contain its stem, both heads and label"
    assert all(data(entity).get("coordinate_frame") == "PAPER_SPACE" and
               data(entity).get("north_vector") == "0,1" for entity in north)
    stem, = [entity for entity in north if data(entity).get("north_component") == "stem"]
    assert stem.dxf.end.x == stem.dxf.start.x and stem.dxf.end.y > stem.dxf.start.y
    label, = [entity for entity in north if data(entity).get("north_component") == "label"]
    assert label.dxf.text == "N"
    assert before == json.dumps(asdict(source), sort_keys=True, default=str)


def test_historical_a2_wet_package_reports_exact_missing_elevation_dimensions():
    content = ACTUAL_A2_PACKAGE.read_bytes()
    assert sha256(content).hexdigest() == "901383e5ef4bf4be0a8a0e374535e89fea35413ea75da4c02df64a834b348143"
    truth = verify_cad_package_truth(content)
    assert truth["verdict"] == "FAIL"
    directions = ("SOUTH", "NORTH", "WEST", "EAST")
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        sanitary, = [row for row in contract["files"] if row["discipline"] == "sanitary"]
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
    fixture_rows = model["composition"]["fixtures"]
    assert fixture_rows and all(row["presentation"]["host_status"] == "needs_engineer_input"
                                for row in fixture_rows)
    disclosure_failures = {f"P-SANITARY.dxf:{sheet['sheet_id']}:fixture_installation_disclosure"
                           for sheet in sanitary["sheets"]}
    rows = [row for row in truth["checks"] if not row["pass"]]
    frontage = "A-ARCH.dxf:site_frontage_compass"
    frontage_check, = [row for row in rows if row["check"] == frontage]
    frontage_issue = "road 0-1: frontage/FRONT differ 180.000000 deg"
    assert frontage_check["evidence"]["issues"] == [frontage_issue]
    assert {row["check"] for row in rows} == {
        f"A-ARCH.dxf:elevation_dimensions:{direction}" for direction in directions
    } | disclosure_failures | {frontage}, truth["errors"]
    expected_errors = [f"A-ARCH.dxf site frontage compass: {frontage_issue}"]
    for direction in directions:
        issue = (f"dimension inventory missing=['elevation-{direction}-wall-height', "
                 f"'elevation-{direction}-wall-span'], unexpected=[], duplicate=0")
        row, = [row for row in rows if row["check"].endswith(":"+direction)]
        assert row["evidence"] == {
            "policy": "scaffold.elevation_dimension_truth/1", "expected": 2, "actual": 0, "issues": [issue],
        }, row
        expected_errors.append(f"A-ARCH.dxf {direction} dimensions: {issue}")
    for sheet in sanitary["sheets"]:
        selected = [row for row in fixture_rows if sheet["floor_number"] is None
                    or row["floor_number"] == sheet["floor_number"]]
        if sheet["model_kind"] == "wet_room_detail":
            selected = [row for row in selected if row["room_id"] == sheet["viewport_crop_source_id"]]
        check, = [row for row in rows if row["check"] ==
                  f"P-SANITARY.dxf:{sheet['sheet_id']}:fixture_installation_disclosure"]
        assert check["evidence"]["fixture_ids"] == sorted(row["fixture_id"] for row in selected)
        assert set(check["evidence"]["missing_gap_codes"]) == {
            "SANITARY_FIXTURE_HOST_SOURCE_GAP", "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
            "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP"}
        expected_errors.append(f"P-SANITARY.dxf {sheet['sheet_id']} omits unresolved physical fixture installation source obligations")
    assert truth["errors"] == expected_errors
    assert ACTUAL_A2_PACKAGE.read_bytes() == content


def test_actual_a2_wet_manifest_summary_uses_the_same_strict_paper_contract():
    with zipfile.ZipFile(ACTUAL_A2_PACKAGE) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    sanitary = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                    if row["discipline"] == "sanitary")
    sheet = next(row for row in sanitary["sheets"] if row["sheet_id"] == "P-701")
    assert expected_sheet_paper_contract(sheet) == ((594., 420.), "ISO_full_bleed_A2_(594.00_x_420.00_MM)")
    changed = deepcopy(sheet)
    changed["viewport_scale"] = "1:50"
    assert expected_sheet_paper_contract(changed) is None


@pytest.mark.parametrize("mutation", (
    None, "wrong_media", "wrong_dimensions", "undeclared", "wrong_scope", "wrong_scale_policy",
    "wrong_scale_label", "missing_source", "wrong_crop", "wrong_device",
    "missing_crop_field", "wrong_fallback", "conflicting_scale_fields",
))
def test_actual_a2_wet_plot_contract_rejects_wrong_scope_or_physical_media(mutation):
    with zipfile.ZipFile(ACTUAL_A2_PACKAGE) as archive:
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        sanitary = deepcopy(next(row for row in contract["files"] if row["discipline"] == "sanitary"))
        document = ezdxf.read(io.StringIO(archive.read(sanitary["file_name"]).decode("utf-8")))
        manifest = json.loads(archive.read("manifest.json"))
        composition = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))["composition"]
    sheet = next(row for row in sanitary["sheets"] if row["sheet_id"] == "P-701")
    layout = document.layout("P-701")
    if mutation == "wrong_media":
        layout.dxf.paper_size = "ISO_full_bleed_A3_(420.00_x_297.00_MM)"
    elif mutation == "wrong_dimensions":
        layout.dxf.paper_width = 420.
    elif mutation == "undeclared":
        sheet["viewport_policy"].pop("paper_format")
    elif mutation == "wrong_scope":
        sheet["model_kind"] = "panel_load_schedule"
    elif mutation == "wrong_scale_policy":
        sheet["viewport_policy"]["allowed_scales"] = [25, 50]
    elif mutation == "wrong_scale_label":
        sheet["scale"] = "1:50"
    elif mutation == "missing_source":
        sheet["viewport_crop_source_id"] = None
    elif mutation == "wrong_crop":
        sheet["viewport_crop_bounds_mm"] = [0., 0., 1000., 1000.]
    elif mutation == "wrong_device":
        layout.dxf.plot_configuration_file = "DWG To PDF.pc3"
    elif mutation == "missing_crop_field":
        sheet.pop("viewport_crop_bounds_mm")
    elif mutation == "wrong_fallback":
        sheet["viewport_policy"]["oversize_fallback"] = "fixture_coordination_zones"
    elif mutation == "conflicting_scale_fields":
        sheet["viewport_scale"] = "1:50"
    checks, errors = [], []
    _verify_sheet_contracts(document=document, file_name=sanitary["file_name"], discipline="sanitary",
                            contract=sanitary, sheet_summaries=[], lineage={}, drawing_model_hash="",
                            composition=composition, checks=checks, errors=errors)
    result = next(row for row in checks if row["check"].endswith("P-701:plot_style_contract"))
    assert result["pass"] is (mutation is None), result
