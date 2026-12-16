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


@pytest.mark.parametrize("archetype", ["SC-1F-MUJI", "SC-2F-HIP"])
def test_fixture_hand_uses_real_door_and_never_reverses_explicit_placements(archetype):
    from app.services.calculators.sanitary_placement import PLACEMENT_POLICY, place_sanitary_fixtures

    # 2.43 m does not divide evenly into the 50 mm placement grid.
    # An inward door changes the closest usable anchor from the preferred one.
    fixture = {"fixture_id": "wc", "room_id": "r", "fixture_type": "water_closet"}
    hands = []
    for mirror in (False, True):
        room = {"floor_id": "f", "id": "r"}
        points = [(0., 0.), (2.43, 0.), (2.43, 2.), (0., 2.)]
        wall = {"floor_id": "f", "room_id": "r", "id": "w", "thickness_m": .1,
                "start_x_m": 2.43, "end_x_m": 0., "start_y_m": 2., "end_y_m": 2.}
        opening = {
            "opening_type": "door", "wall_segment_id": "w", "room_id": "r", "floor_id": "f",
            "swing_side": "right" if mirror else "left", "swing_direction": "inward",
            "width_m": .9, "position_along_wall_m": 1.43 if mirror else .1,
        }
        src = {
            "schema": "scaffold.sanitary_spatial_source/1", "coordinate_units": "m",
            "rooms": [room], "walls": [wall], "openings": [opening],
            "boundaries": [{"room_id": "r", "x_m": x, "y_m": y, "vertex_order": i}
                           for i, (x, y) in enumerate(points)],
            "pilot_layout": {"archetype_id": archetype, "mirror_x": mirror},
        }
        actual, = place_sanitary_fixtures([fixture], src, PLACEMENT_POLICY)
        assert actual["source_ref"]["placement_basis"] == ("mirror_x" if mirror else "original")
        assert actual["y_m"] != pytest.approx(1.48) or actual["x_m"] != pytest.approx(
            2.43 * (.24 if mirror else .76)
        )
        anchor = dict(fixture, x_m=1.1, y_m=.55)
        fixed, = place_sanitary_fixtures([anchor], src, PLACEMENT_POLICY)
        assert (fixed["x_m"], fixed["y_m"]) == (1.1, .55)
        assert fixed["source_ref"]["placement_basis"] == "explicit_world"
        hands.append(actual)
    assert hands[0]["x_m"] + hands[1]["x_m"] == pytest.approx(2.43)
    assert hands[0]["y_m"] == hands[1]["y_m"]
    with pytest.raises(ValueError, match="orientation"):
        place_sanitary_fixtures([fixture], dict(src, pilot_layout={"mirror_x": "yes"}), PLACEMENT_POLICY)
