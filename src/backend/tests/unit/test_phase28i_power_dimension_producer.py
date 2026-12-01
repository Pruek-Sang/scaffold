"""Real full generator replay must deliver complete numeric glyphs at exact scale."""
from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

import ezdxf
import pytest
from shapely.geometry import Polygon, box

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.cad_truth_gate import verify_cad_package_truth, verify_elevation_pdf_against_cad
from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.elevation_generator import ElevationGenerator
from app.services.generators.drawing_sheet_scorecard import build_auxiliary_sheet_scorecards
from tests.helpers.report_power_export import verify_downloaded_power_sheets


FIXTURES = Path(__file__).parents[1] / "fixtures"


def tags(entity):
    return {str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000} if entity.has_xdata("SCAFFOLD") else set()


def dimension_values(entities):
    values = {}
    for entity in entities:
        if entity.dxftype() != "DIMENSION":
            continue
        identity, = [v.split("=", 1)[1] for v in tags(entity) if v.startswith("dim_id=")]
        assert identity not in values, f"Duplicate numerical dimension: {identity}"
        values[identity] = entity.get_measurement()
    return values


async def test_actual_full_generator_replay_has_no_cropped_power_numbers(tmp_path):
    record = json.loads((FIXTURES / "phase28i_actual_complete_power_source_20261029.provenance.json").read_text())
    raw = (FIXTURES / record["source_file"]).read_bytes()
    baseline = (FIXTURES / record["lineage_package_fixture"]).read_bytes()
    assert sha256(raw).hexdigest() == record["source_sha256"]
    assert sha256(baseline).hexdigest() == record["lineage_package_sha256"]
    with ZipFile(io.BytesIO(baseline)) as original:
        old_manifest = json.loads(original.read("manifest.json"))
        source_dimensions, source_owners = {}, {}
        for floor in old_manifest["floors"]:
            source_doc = ezdxf.read(io.StringIO(original.read(floor["dxf_file"]).decode()))
            source_dimensions[floor["floor_number"]] = dimension_values(source_doc.modelspace().query('DIMENSION[layer=="A-DIMS"]'))
            source_owners[floor["floor_number"]] = {
                marker: Polygon(room.get_points("xy"))
                for room in source_doc.modelspace().query('LWPOLYLINE[layer=="A-ROOM"]')
                for marker in tags(room) if re.fullmatch(r"object-\d+", marker)}
        source = json.loads(raw)
        for field in ("project_id", "spec_id", "design_run_id"):
            assert str(source[field]) == old_manifest[field]
        assert record["original_export_id"] == old_manifest["export_id"]
        source["export_id"] = old_manifest["export_id"]
        input_data = GeneratorInput.from_dict(source)
        before = json.dumps(asdict(input_data), sort_keys=True, default=str)
        result = await DXFGenerator().generate(input_data)
        assert json.dumps(asdict(input_data), sort_keys=True, default=str) == before
        saved = tmp_path / "actual-frozen-source-replay.zip"
        saved.write_bytes(result.content)
        content = saved.read_bytes()
        assert verify_cad_font_package(content)["profile_id"] == "sarabun-regular-1.000"
        quality = verify_dxf_zip_quality(content)
        (source_gap,) = quality["errors"]
        assert source_gap.startswith("Auxiliary sheets below local Phase 28 contract: "), quality["errors"]
        assert set(source_gap.split(": ", 1)[1].split(", ")) == {
            "E-SLD", "RCP-F1", "RCP-F2", "SITE-PLAN", "SECTION-A-A", "SECTION-B-B",
            "ELEV-SOUTH", "ELEV-NORTH", "ELEV-WEST", "ELEV-EAST", "ROOF-PLAN"}
        assert quality["verdict"] == "FAIL"  # Real unresolved source gaps are not renderer acceptance.
        assert all(row["pass"] for row in quality["checks"] if row["check"] == "dimension_cached_numerical_ink")
        with ZipFile(io.BytesIO(content)) as delivered:
            for name in ("proofs/calculation_truth_audit.json", "proofs/standards_report.json",
                         "proofs/drawing_set_model.json", "proofs/drawing_set_source_map.json"):
                assert delivered.read(name) == original.read(name), f"Renderer changed frozen calculation/model/source truth: {name}"
            manifest = json.loads(delivered.read("manifest.json"))
            elevation_proofs = []
            for floor_manifest in manifest["floors"]:
                source_name = floor_manifest["proofs"]["dim_source_map"]
                label_name = floor_manifest["proofs"]["dim_label_map"]
                source_bytes, label_bytes = delivered.read(source_name), delivered.read(label_name)
                assert sha256(source_bytes).hexdigest() == floor_manifest["proof_hashes"]["dim_source_map"]
                assert sha256(label_bytes).hexdigest() == floor_manifest["proof_hashes"]["dim_label_map"]
                source_map, label_map = json.loads(source_bytes), json.loads(label_bytes)
                assert source_map["dim_count"] == len(source_map["entries"])
                labels = {row["dim_id"]: row for row in label_map["entries"]}
                for row in source_map["entries"]:
                    if row["entity_type"] != "elevation":
                        continue
                    assert row["source_ids"] and row["source_path"] and row["source_status"] == "preliminary"
                    assert labels[row["dim_id"]] == {"dim_id": row["dim_id"],
                        "label_text": f"{row['expected_mm']:.0f}", "unit": "mm"}
                    elevation_proofs.append(row)
            assert len(elevation_proofs) == len({row["dim_id"] for row in elevation_proofs}) == 12
            for direction, width in (("SOUTH", 8500), ("NORTH", 8500), ("WEST", 12660), ("EAST", 12660)):
                assert {row["axis"]: row["expected_mm"] for row in elevation_proofs
                        if row["entity_name"] == direction} == {
                    "wall_span": width, "wall_height": 5800, "ffl_interval": 3000}
            stored_scorecards = json.loads(delivered.read("proofs/drawing_sheet_scorecards.json"))
            recomputed_scorecards = build_auxiliary_sheet_scorecards(manifest,
                {name: delivered.read(name) for name in delivered.namelist()})
            assert stored_scorecards == recomputed_scorecards
            roof_score, = [row for row in stored_scorecards["scorecards"] if row["layout_name"] == "ROOF-PLAN"]
            edge_criterion, = [row for row in roof_score["criteria"] if row["name"] == "ridge_and_hip_geometry"]
            assert edge_criterion["pass"] is True, edge_criterion
            assert not any("CAD_ROOF_SOURCE" in e for e in stored_scorecards["errors"])
            assert roof_score["local_verdict"] == "FAIL" and "unresolved_source_markers" in roof_score["hard_failures"]
            electrical, = [f for f in manifest["cad_package_contract"]["discipline_files"] if f["discipline"] == "electrical"]
            body = delivered.read(electrical["file_name"])
            assert sha256(body).hexdigest() == electrical["sha256"]
            document = ezdxf.read(io.StringIO(body.decode()))
    truth = verify_cad_package_truth(content)
    assert truth["verdict"] == "PASS" and truth["errors"] == [], truth["errors"]
    elevation = await ElevationGenerator().generate(input_data)
    (tmp_path / "actual-source-elevations.pdf").write_bytes(elevation.content)
    paired = verify_elevation_pdf_against_cad(elevation.content, content)
    dimension_ink = [row for row in paired["checks"] if row["check"].endswith(":dimension_ink")]
    assert {row["check"] for row in dimension_ink} == {f"A2:{d}:dimension_ink" for d in ("SOUTH", "NORTH", "WEST", "EAST")}
    assert all(row["pass"] and row["detail"]["expected"] == 3 and len(row["detail"]["dimensions"]) == 3
               and not row["detail"]["issues"] for row in dimension_ink), dimension_ink
    (tmp_path / "actual-elevation-pdf-parity.json").write_text(json.dumps(paired, indent=2), encoding="utf-8")
    geometry = [r for r in paired["checks"] if r["check"].endswith(":geometry")]
    assert len(geometry) == 4 and all(r["pass"] for r in geometry), paired["errors"]
    # This immutable source still lacks complete floor plates; never certify readiness.
    assert paired["verdict"] == "FAIL"
    assert set(paired["errors"]) == {"storey_source_readiness",
        *(f"A2:{direction}:storey_geometry" for direction in ("SOUTH", "NORTH", "WEST", "EAST"))}
    assert json.dumps(asdict(input_data), sort_keys=True, default=str) == before
    download = verify_downloaded_power_sheets(content, input_data, manifest["export_id"])
    assert {row["sheet_id"]: row["critical_failures"] for row in download if row["critical_failures"]} == {}
    for sheet in (s for s in electrical["sheets"] if s["model_kind"] == "power_plan"):
        expected = source_dimensions[sheet["floor_number"]]
        if sheet.get("viewport_crop_mode"):
            crop = box(*sheet["viewport_crop_bounds_mm"])
            owned = {marker: crop.covers(polygon) for marker, polygon in source_owners[sheet["floor_number"]].items()}
            eligible = {}
            for identity, value in expected.items():
                room = re.fullmatch(r"room-(\d+)-(?:width|length)", identity)
                if room:
                    if owned[f"object-{room.group(1)}"]:
                        eligible[identity] = value
                else:
                    assert re.fullmatch(r"floor-\d+-overall-(?:width|length)", identity)
                    if all(owned.values()):
                        eligible[identity] = value
            expected = eligible
        observed = dimension_values(e for e in document.modelspace() if f"cad_sheet_id={sheet['sheet_id']}" in tags(e))
        assert observed.keys() == expected.keys(), ("DIMENSION_DELIVERY_INVENTORY", sheet["sheet_id"], observed, expected)
        assert observed == pytest.approx(expected, rel=0, abs=1e-7), ("DIMENSION_DELIVERY_VALUE", sheet["sheet_id"])
    details = [s for s in electrical["sheets"] if s["model_kind"] == "power_plan" and s.get("viewport_crop_mode")]
    assert {s["floor_number"] for s in details} == {f.floor_number for f in input_data.dxf_composition.floors}
    failures = {}
    for sheet in details:
        assert sheet["viewport_scale"] == sheet["display_scale"] == "1:50"
        metrics = gate._model_metrics(document, sheet, {})
        if metrics["viewport_clipped_entity_count"]:
            failures[sheet["sheet_id"]] = metrics["viewport_clipped_entity_examples"]
    assert not failures, f"CAD_NUMERIC_INK_CLIPPED_IN_REAL_GENERATOR_OUTPUT: {failures}"
