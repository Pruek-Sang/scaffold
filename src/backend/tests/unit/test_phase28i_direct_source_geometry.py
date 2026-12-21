"""Direct actual-source geometry and physical print-unit checks."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path

import openpyxl
import pytest
from shapely import union_all
from shapely.affinity import rotate
from shapely.geometry import Polygon, box

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import _calc_sanitary
from app.services.calculators.sanitary_placement import PLACEMENT_POLICY, place_sanitary_fixtures
from app.services.generators.electrical_panel_workbook import _set_physical_columns
from app.services.generators.site_footprint import build_site_footprint
from app.services.mep_design_basis import build_mep_design_basis


FIXTURES = Path(__file__).parents[1] / "fixtures"


def test_direct_actual_ground_coverage_keeps_every_source_ring_and_identity():
    body = (FIXTURES / "phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(body).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    architecture = json.loads(body)["runtime_snapshot"]["architecture_geometry"]
    source = {"floors": architecture["floors"], "rooms": architecture["rooms"],
              "room_boundary_vertices": architecture["boundaries"], "wall_segments": architecture["walls"]}
    before = deepcopy(source)
    model = build_site_footprint(source)
    ground = min(architecture["floors"], key=lambda row: row["floor_number"])
    rooms = {row["id"] for row in architecture["rooms"] if row["floor_id"] == ground["id"]}
    vertices = [row for row in architecture["boundaries"] if row["room_id"] in rooms]
    expected = union_all([Polygon([(row["x_m"], row["y_m"]) for row in
                                   sorted(vertices, key=lambda row: row["vertex_order"]) if row["room_id"] == identity])
                          for identity in sorted(rooms)])
    actual = union_all([Polygon(region.exterior_m, region.holes_m) for region in model.regions])
    assert model.floor_id == ground["id"] and model.floor_number == ground["floor_number"]
    assert set(model.source_room_ids) == rooms
    assert set(model.source_boundary_ids) == {row["id"] for row in vertices}
    assert actual.symmetric_difference(expected).area < 1e-10
    assert "FP_NON_ROOM_FLOOR_SURFACE_GAP" in model.gaps
    assert source == before


def test_direct_current_api_sanitary_packing_preserves_inventory_and_actual_footprints():
    body = (FIXTURES / "phase28i_report_current_api_3p_input_20261029.json").read_bytes()
    assert sha256(body).hexdigest() == "0e64f437b22c8e83231d7f8e8a78ae5bbab90ea545f95ba3500ba67ad04386ba"
    snapshot = json.loads(body)["runtime_snapshot"]
    basis = build_mep_design_basis(snapshot)
    source = basis["sanitary_spatial_source"]
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    fixtures = _calc_sanitary(spec)["fixtures"]
    before = deepcopy((source, fixtures, PLACEMENT_POLICY))
    placed = place_sanitary_fixtures(fixtures, source, PLACEMENT_POLICY)
    assert len(placed) == len(fixtures) == 9
    assert [row["fixture_id"] for row in placed] == [row["fixture_id"] for row in fixtures]
    replay = place_sanitary_fixtures(list(reversed(fixtures)), source, PLACEMENT_POLICY)
    assert {row["fixture_id"]: row for row in placed} == {row["fixture_id"]: row for row in replay}
    shapes = {}
    for fixture in placed:
        identity, room_id = fixture["fixture_id"], fixture["room_id"]
        profile = fixture["presentation"]
        x, y = fixture["x_m"], fixture["y_m"]
        width, depth = profile["width_mm"]/1000., profile["depth_mm"]/1000.
        footprint = rotate(box(x-width/2, y-depth/2, x+width/2, y+depth/2), profile["rotation_deg"], origin=(x, y))
        vertices = sorted((row for row in source["boundaries"] if row["room_id"] == room_id),
                          key=lambda row: row["vertex_order"])
        room = Polygon([(row["x_m"], row["y_m"]) for row in vertices])
        thickness = max(row["thickness_m"] for row in source["walls"] if row["room_id"] == room_id)
        assert room.buffer(-thickness/2).buffer(1e-9).covers(footprint), identity
        if fixture["fixture_type"] != "floor_drain":
            assert all(footprint.intersection(other).area <= 1e-10 for other in shapes.get(room_id, [])), identity
            shapes.setdefault(room_id, []).append(footprint)
        assert fixture["source_ref"]["placement_policy_id"] == PLACEMENT_POLICY["profile_id"]
    assert (source, fixtures, PLACEMENT_POLICY) == before


@pytest.mark.parametrize("archetype", ["SC-1F-MUJI", "SC-2F-HIP"])
def test_fixture_hand_uses_real_door_and_never_reverses_explicit_placements(archetype):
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
        from app.services.sanitary_fixture_profile import fixture_reservation

        source = {"catalog_presentation": {"code": "SAN-FIXTURE-WATER_CLOSET"},
                  "source_meta": {"source_url": "https://www.homepro.co.th/p/1098571?lang=th"}}
        reserved = fixture_reservation("water_closet", source)
        assert reserved["depth_mm"] == 760 and reserved["product"]["model"] == "2531SC-WT-0"
        assert fixture_reservation("water_closet", dict(source, source_meta={"source_url": "other"})) is None
        custom = dict(src, pilot_layout={"archetype_id": "offset-test", "mirror_x": mirror},
                      fixture_reservations={"water_closet": reserved})
        larger, = place_sanitary_fixtures([fixture], custom, PLACEMENT_POLICY)
        assert larger["presentation"]["depth_mm"] == 760
        from app.services.sanitary_fixture_profile import resolve_fixture_presentation

        connector = larger["presentation"]["connection_reference"]
        assert (connector["supply_above_floor_mm"], connector["supply_lateral_mm"],
                connector["soil_from_finished_wall_mm"]) == (180, 180, 305)
        old = dict(reserved, profile_id="SCAFFOLD-SAN-RESERVATION/2/2531SC-WT-0")
        old.pop("connection_reference")
        assert "connection_reference" not in resolve_fixture_presentation("water_closet", old)
        for invalid in (None, dict(connector, supply_above_floor_mm=200), dict(connector, model="other")):
            with pytest.raises(ValueError, match="connection reference"):
                resolve_fixture_presentation("water_closet", dict(reserved, connection_reference=invalid))
        assert larger["source_ref"]["placement_basis"] == actual["source_ref"]["placement_basis"]
        with pytest.raises(ValueError, match="wc/2531SC-WT-0"):
            place_sanitary_fixtures([dict(fixture, presentation=dict(width_mm=500, depth_mm=700))],
                                    custom, PLACEMENT_POLICY)
    assert hands[0]["x_m"] + hands[1]["x_m"] == pytest.approx(2.43)
    assert hands[0]["y_m"] == hands[1]["y_m"]
    with pytest.raises(ValueError, match="orientation"):
        place_sanitary_fixtures([fixture], dict(src, pilot_layout={"mirror_x": "yes"}), PLACEMENT_POLICY)


@pytest.mark.parametrize("widths", ([254, 127], (254., 127.)))
def test_readonly_physical_column_tracks_keep_exact_inch_to_point_calibration(widths):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    before = tuple(widths)
    _set_physical_columns(sheet, widths)
    assert sheet.column_dimensions["A"].width == 120.
    assert sheet.column_dimensions["B"].width == 60.
    stream = io.BytesIO()
    workbook.save(stream)
    reopened = openpyxl.load_workbook(io.BytesIO(stream.getvalue())).active
    assert reopened.column_dimensions["A"].width == 120.
    assert reopened.column_dimensions["B"].width == 60.
    assert tuple(widths) == before
