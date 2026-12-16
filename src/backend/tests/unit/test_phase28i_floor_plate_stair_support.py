"""Physical slab support is not whole-shaft/building-envelope containment."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import uuid

import pytest
from shapely import normalize
from shapely.geometry import Polygon

from app.services.calculators.floor_plate_source import read_floor_plate_region_mm
from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_set_model import DrawingSetModelError, build_drawing_set_model, _validate_stair_shafts


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
SHA = "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"


def actual_input():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == SHA
    return GeneratorInput.from_dict(json.loads(raw))


def rehash(profile):
    profile["profile_sha256"] = sha256(json.dumps({k:v for k,v in profile.items() if k!="profile_sha256"},
        sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def replace_region(profile, geometry):
    geometry = normalize(geometry)
    parts = [geometry] if isinstance(geometry, Polygon) else list(geometry.geoms)
    profile["regions"] = [{"exterior_m": [[x/1000, y/1000] for x,y in part.exterior.coords[:-1]],
        "holes_m": [[[x/1000, y/1000] for x,y in ring.coords[:-1]] for ring in part.interiors]} for part in parts]
    profile["net_area_m2"] = geometry.area/1e6
    rehash(profile)


def test_actual_new_run_slab_profiles_support_stairs_without_covering_the_upper_void():
    source = actual_input()
    before = deepcopy(source)
    model = build_drawing_set_model(source)
    assert model.validation.errors == ()
    assert len(model.composition["floors"]) == 2
    assert all(floor["floor_plate_source"]["review_status"] == "needs_engineer_review" for floor in model.composition["floors"])
    assert source == before
    assert sha256(FIXTURE.read_bytes()).hexdigest() == SHA


def test_model_rejects_a_rehashed_floor_provenance_lie_against_the_frozen_snapshot():
    source = actual_input()
    profile = source.dxf_composition.floors[0].floor_plate_source
    profile["source_geometry_sha256"] = "0"*64
    rehash(profile)
    with pytest.raises(DrawingSetModelError, match="electrical_snapshot_provenance: frozen floor proof binding mismatch"):
        build_drawing_set_model(source)


def test_model_requires_the_frozen_snapshot_for_a_claimed_floor_profile():
    source = actual_input()
    del source.spec_json["architecture_geometry"]
    with pytest.raises(DrawingSetModelError, match="floor_plate_snapshot_missing"):
        build_drawing_set_model(source)


@pytest.mark.parametrize("mutation,code", [
    ("landing", "floor_plate_stair_landing_unsupported"),
    ("upper_void", "floor_plate_stair_void_filled"),
    ("geometry_ref", "floor_plate_stair_reference_mismatch"),
    ("landing_ref", "floor_plate_stair_reference_mismatch"),
    ("lineage", "floor_plate_stair_lineage_mismatch"),
    ("surface_missing", "floor_plate_stair_surface_missing"),
])
def test_invalid_slab_support_never_becomes_an_envelope_containment_waiver(mutation, code):
    source = actual_input()
    composition = source.dxf_composition
    shaft, = composition.stair_shafts
    floors = {floor.floor_number:floor for floor in composition.floors}
    number = shaft["top_floor_number"] if mutation == "upper_void" else shaft["bottom_floor_number"]
    floor = floors[number]
    profile = floor.floor_plate_source
    geometry = shaft["properties"]["stair_geometry"]
    if mutation == "landing":
        landing, = [row for row in geometry["landings"] if row["level_mm"] == floor.level_z_mm]
        region = read_floor_plate_region_mm(profile, floor_id=str(floor.floor_id), floor_number=number)
        replace_region(profile, region.difference(Polygon([point[:2] for point in landing["vertices_mm"]])))
    elif mutation == "upper_void":
        region = read_floor_plate_region_mm(profile, floor_id=str(floor.floor_id), floor_number=number)
        replace_region(profile, region.union(Polygon([point[:2] for point in geometry["upper_void_vertices_mm"]])))
    elif mutation == "geometry_ref":
        profile["source_stair_refs"][0]["geometry_sha256"] = "0"*64
        rehash(profile)
    elif mutation == "landing_ref":
        profile["source_stair_refs"][0]["landing_ids"] = []
        rehash(profile)
    elif mutation == "lineage":
        profile["design_run_id"] = str(uuid.uuid4())
        rehash(profile)
    else:
        del shaft["properties"]["stair_geometry"]
        composition.stair_shaft = deepcopy(shaft)
    before = deepcopy(source)
    issues = []
    _validate_stair_shafts(source, composition, issues)
    actual_errors = {issue.code for issue in issues if issue.severity == "error"}
    assert code in actual_errors, actual_errors
    assert source == before


@pytest.mark.asyncio
async def test_actual_captured_new_floor_input_generates_complete_current_package(tmp_path):
    import io
    from zipfile import ZipFile

    import ezdxf
    from pypdf import PdfReader

    from app.services.document_quality_contracts import contract_payload_for_document
    from app.services.house_source_ledger import bind_export_to_house_manifest
    from app.services.generators.dxf_generator import DXFGenerator
    from app.services.generators.cad_truth_gate import verify_cad_package_truth

    # Same real export-context binding as the service,not a persisted/API claim.
    source = actual_input()
    original = deepcopy(source)
    export_id = uuid.uuid4()
    prepared = replace(source, export_id=export_id,
        document_contract=contract_payload_for_document("FLR-PLAN-DXF"),
        house_manifest=bind_export_to_house_manifest(source.house_manifest, doc_code="FLR-PLAN-DXF", export_id=export_id))
    result = await DXFGenerator().generate(prepared)
    (tmp_path / "actual-new-floor-frozen-replay.zip").write_bytes(result.content)
    truth = verify_cad_package_truth(result.content)
    (tmp_path / "actual-new-floor-frozen-replay-truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    assert truth["verdict"] == "PASS", truth["errors"]
    required = {"SANITARY_FIXTURE_HOST_SOURCE_GAP", "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
                "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP"}
    with ZipFile(io.BytesIO(result.content)) as archive:
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        sanitary, = [file for file in contract["files"] if file["discipline"] == "sanitary"]
        assert sanitary["final_status"] == "NEEDS_ENGINEER_INPUT"
        ledger = json.loads(archive.read("proofs/engineering_gaps.json"))["gaps"]
        for code in required:
            gap, = [row for row in ledger if row["file_name"] == "P-SANITARY.dxf" and row["code"] == code]
            assert gap["blocks_final"] is True and gap["severity"] == "blocking"
        pages = PdfReader(io.BytesIO(archive.read("assumptions-and-gaps.pdf"))).pages
        disclosure = "\n".join(page.extract_text() for page in pages)
        assert all(code in disclosure for code in required)
        drawing = ezdxf.read(io.StringIO(archive.read("P-SANITARY.dxf").decode("utf-8-sig")))
        schedule_ids = {sheet["sheet_id"] for sheet in sanitary["sheets"]
                        if sheet["model_kind"] in {"fixture_schedule", "pipe_route_schedule"}}
        assert len(schedule_ids) >= 2
        for sheet in sanitary["sheets"]:
            assert required <= set(sheet["gap_codes"]), sheet["sheet_id"]
            text = "\n".join(entity.dxf.text for entity in drawing.layouts.get(sheet["sheet_id"])
                             if entity.dxftype() == "TEXT")
            assert f"GAPS: {len(sheet['gap_codes'])} - SEE ASSUMPTIONS PDF" in text
            assert "GAPS: NONE DECLARED" not in text
        manifest = json.loads(archive.read("manifest.json"))
        generated = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        expected = json.loads(json.dumps(build_drawing_set_model(prepared).to_payload()))
        assert generated == expected
    assert source == original
    assert sha256(FIXTURE.read_bytes()).hexdigest() == SHA


@pytest.mark.parametrize("change", ["digest", "riser", "axis_binding"])
def test_issued_riser_replay_rejects_mixed_or_changed_sources(change):
    from app.services.generators.sanitary_route_model import (
        SanitaryRouteModelError, build_sanitary_route_model,
    )

    source = actual_input()
    if change == "digest":
        for item in [*source.dxf_composition.routes, *source.dxf_composition.fixtures]:
            item.source_ref["source_model_hash"] = "a" * 64
    elif change == "riser":
        route, = [r for r in source.house_ledger["sanitary"]["pipe_routes"]
                  if r["route_id"] == "SOIL-RISER-F01-F02"]
        route["points"][0]["y_m"] += .25
    else:
        source.calc_results["sanitary"]["route_measurements"] = {"axis_binding": "sha256/1"}
    with pytest.raises(SanitaryRouteModelError, match="model hash|disconnected|non-orthogonal"):
        build_sanitary_route_model(source)
