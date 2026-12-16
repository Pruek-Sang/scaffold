"""Actual frozen architecture must reach calculator-owned fixture coordinates."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import pytest
from shapely.geometry import Point, box

from app.services.calculators.orchestrator import _calc_sanitary
from app.services.mep_design_basis import build_mep_design_basis
from app.schemas.runtime_house_spec import RuntimeHouseSpec


def test_actual_snapshot_calculator_emits_source_owned_fixture_positions():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(body).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    snapshot = json.loads(body)["runtime_snapshot"]
    basis = build_mep_design_basis(snapshot)
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["sanitary_spatial_source"] = basis["sanitary_spatial_source"]
    before = deepcopy(spec)
    result = _calc_sanitary(spec)
    fixtures = result["fixtures"]
    assert len(fixtures) == 9
    assert all("x_m" in row and "y_m" in row for row in fixtures), "S2_CALCULATOR_FIXTURE_POSITIONS_MISSING"
    source_rooms = {row["id"] for row in basis["sanitary_spatial_source"]["rooms"]}
    for row in fixtures:
        assert row["room_id"] in source_rooms
        assert row["source_ref"]["placement_policy_id"] == "residential-sanitary-footprint-placement/1"
        assert row["source_ref"]["placement_status"] == "derived_preliminary_not_installation_approval"
        assert row["presentation"]["width_mm"] > 0 and row["presentation"]["depth_mm"] > 0
    assert spec == before
    assert _calc_sanitary(deepcopy(spec))["fixtures"] == fixtures


def test_actual_expanded_api_source_gets_calculator_owned_positions():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_expanded_sanitary_source_20261025.json").read_bytes()
    assert sha256(body).hexdigest() == "308fd51a230aee7424b347b6261fbf67abefa5de513f1127fa3a4fd59a64bd7b"
    source = json.loads(body)
    basis = build_mep_design_basis(source["spec_json"])
    spec = RuntimeHouseSpec.model_validate(source["spec_json"]).to_calculator_payload()
    spec["sanitary_spatial_source"] = basis["sanitary_spatial_source"]
    before = deepcopy(spec)
    actual = _calc_sanitary(spec)["fixtures"]
    assert len(actual) == 13
    assert all("x_m" in row and "y_m" in row for row in actual)
    assert all(row["source_ref"]["placement_policy_id"] == "residential-sanitary-footprint-placement/1"
               for row in actual)
    assert spec == before
    assert _calc_sanitary(deepcopy(spec))["fixtures"] == actual
    room_id = "88094382-06a9-40ce-8531-ef64137f6ee6"
    wc, = [row for row in actual if row["room_id"] == room_id and row["fixture_type"] == "water_closet"]
    footprint = box(wc["x_m"]-.25, wc["y_m"]-.35, wc["x_m"]+.25, wc["y_m"]+.35)
    # Independently measured actual source ARC: R900,centre3875/8485mm,90..180deg.
    sector = Point(3.875, 8.485).buffer(.9, quad_segs=256).intersection(box(2.975, 8.485, 3.875, 9.385))
    assert sector.intersection(footprint).area == pytest.approx(0., rel=0., abs=1e-12)
    original = box(3.443-.25, 9.463-.35, 3.443+.25, 9.463+.35)
    assert sector.intersection(original).area > .07
    assert wc["presentation"]["width_mm"] == 500 and wc["presentation"]["depth_mm"] == 700
