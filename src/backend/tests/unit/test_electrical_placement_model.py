from __future__ import annotations

import uuid
import math

import pytest

from app.services.electrical_placement_model import build_electrical_placement_model


@pytest.mark.parametrize("kind", ("air_conditioner", "water_heater", "pump", "motor", "ev_charger"))
def test_dedicated_inventory_is_source_placed_without_existing_anchor_collision(kind: str) -> None:
    from copy import deepcopy

    circuits = [{"circuit_id": "C-01", "type": "receptacle", "quantity": 3, "room_ids": ["room-a"]},
                {"circuit_id": "C-02", "type": kind, "quantity": 1, "room_ids": ["room-a"],
                 "source_ref": {"quantity": 1, "source_table": "bim.calc_results"}}]
    rooms = [_room("room-a", x_m=0, width_m=3)]
    before = deepcopy((circuits, rooms))
    kwargs = {"design_run_id": uuid.UUID("10000000-0000-0000-0000-000000000021"),
              "rooms": rooms, "source_model_hash": "real-calculated-count"}
    original = build_electrical_placement_model(**kwargs, circuits=circuits[:1])
    model = build_electrical_placement_model(**kwargs, circuits=circuits)
    dedicated = [row for row in model.placements if row.circuit_key == "C-02"]
    assert len(dedicated) == 1, "Served circuit must have a real source placement, not export-only fallback"
    assert [row for row in model.placements if row.circuit_key == "C-01"] == list(original.placements)
    item = dedicated[0]
    assert item.device_type == kind and item.source_status == "derived_preliminary"
    assert 0 < item.x_m < 3 and 0 < item.y_m < 4
    assert all(math.dist((item.x_m, item.y_m), (other.x_m, other.y_m)) >= .4 for other in original.placements)
    assert item.properties["host_wall_status"] == item.properties["mounting_height_status"] == "needs_data"
    assert item.properties["requires_engineer_signoff"] is True
    assert model == build_electrical_placement_model(**kwargs, circuits=list(reversed(circuits)))
    assert (circuits, rooms) == before


@pytest.mark.parametrize("counts", [None, {}])
def test_one_pump_serving_multiple_rooms_is_not_cloned_by_source_placement(counts) -> None:
    model = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000022"),
        circuits=[{"circuit_id": "C-P", "type": "pump", "quantity": 1,
                   "room_ids": ["room-a", "room-b"], "source_ref": {"quantity": 1},
                   "device_counts_by_room": counts}],
        rooms=[_room("room-a", x_m=0, width_m=3), _room("room-b", x_m=4, width_m=3)],
        source_model_hash="one-physical-pump",
    )
    assert len(model.placements) == 1 and model.placements[0].device_type == "pump"


@pytest.mark.parametrize("quantity", [None, True, 0, -1, 1.5, "invalid", float("inf"), float("nan")])
def test_dedicated_source_rejects_invalid_calculated_quantity(quantity) -> None:
    with pytest.raises(ValueError, match="ELECTRICAL_PLACEMENT_QUANTITY_INVALID.*C-P"):
        build_electrical_placement_model(
            design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000022"),
            circuits=[{"circuit_id": "C-P", "type": "pump", "quantity": quantity,
                       "room_ids": ["room-a"]}],
            rooms=[_room("room-a", x_m=0, width_m=3)], source_model_hash="source",
        )


@pytest.mark.parametrize("override,error", [
    ({"source_ref": {"quantity": 6}}, "QUANTITY_MISMATCH"),
    ({"device_counts_by_room": {"room-a": 2}}, "QUANTITY_MISMATCH"),
    ({"device_counts_by_room": {"room-a": 1.9}}, "QUANTITY_INVALID"),
    ({"device_counts_by_room": {"room-a": -1}}, "QUANTITY_INVALID"),
    ({"device_counts_by_room": {"room-a": True}}, "QUANTITY_INVALID"),
    ({"device_counts_by_room": {"": 1}}, "ROOM_ID_INVALID"),
])
def test_dedicated_source_rejects_conflicting_or_truncated_inventory(override, error) -> None:
    circuit = {"circuit_id": "C-P", "type": "pump", "quantity": 1,
               "room_ids": ["room-a"], **override}
    with pytest.raises(ValueError, match=f"ELECTRICAL_PLACEMENT_{error}.*C-P"):
        build_electrical_placement_model(
            design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000022"),
            circuits=[circuit], rooms=[_room("room-a", x_m=0, width_m=3)],
            source_model_hash="source",
        )


def test_dedicated_source_reports_unplaceable_inventory_without_fake_coordinates() -> None:
    common = {"design_run_id": uuid.UUID("10000000-0000-0000-0000-000000000022"),
              "source_model_hash": "source"}
    missing = build_electrical_placement_model(
        **common, circuits=[{"circuit_id": "C-P", "type": "pump", "quantity": 1,
                             "room_ids": ["missing"]}], rooms=[],
    )
    assert missing.placements == ()
    assert missing.issues == ("C-P:missing:ROOM_BOUNDARY_NEEDS_DATA",)
    cramped = {"id": "tiny", "boundary_points": [
        {"x_m": 0, "y_m": 0}, {"x_m": .1, "y_m": 0},
        {"x_m": .1, "y_m": .1}, {"x_m": 0, "y_m": .1}]}
    model = build_electrical_placement_model(
        **common, circuits=[{"circuit_id": "C-P", "type": "pump", "quantity": 2,
                             "room_ids": ["tiny"]}], rooms=[cramped],
    )
    assert len(model.placements) == 1
    assert model.issues == ("C-P:tiny:PLACEMENT_CAPACITY_NEEDS_REVIEW",)
    assert model.placements[0].properties["physical_clearance_status"] == "needs_data"


def _room(room_id: str, *, x_m: float, width_m: float) -> dict[str, object]:
    return {
        "id": room_id,
        "boundary_points": [
            {"x_m": x_m, "y_m": 0.0},
            {"x_m": x_m + width_m, "y_m": 0.0},
            {"x_m": x_m + width_m, "y_m": 4.0},
            {"x_m": x_m, "y_m": 4.0},
        ],
    }


def test_placement_model_preserves_calculated_room_inventory_and_controls() -> None:
    run_id = uuid.UUID("10000000-0000-0000-0000-000000000001")
    model = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[
            {
                "circuit_id": "C-L1",
                "type": "lighting",
                "quantity": 5,
                "room_ids": ["room-a", "room-b"],
                "device_counts_by_room": {"room-a": 2, "room-b": 3},
                "source_ref": {"source_table": "bim.project_specs"},
            }
        ],
        rooms=[
            _room("room-a", x_m=0.0, width_m=4.0),
            _room("room-b", x_m=5.0, width_m=5.0),
        ],
        source_model_hash="electrical-model-v1",
    )

    lights = [item for item in model.placements if item.device_type == "light"]
    switches = [item for item in model.placements if item.device_type == "switch"]
    assert len(lights) == 5
    assert len(switches) == 2
    assert {item.room_id for item in lights} == {"room-a", "room-b"}
    assert sum(item.room_id == "room-a" for item in lights) == 2
    assert sum(item.room_id == "room-b" for item in lights) == 3
    assert all(0.0 < item.x_m < 4.0 for item in lights if item.room_id == "room-a")
    assert all(5.0 < item.x_m < 10.0 for item in lights if item.room_id == "room-b")
    for switch in switches:
        controlled = set(switch.properties["controlled_device_ids"])
        expected = {str(item.id) for item in lights if item.room_id == switch.room_id}
        assert controlled == expected
        assert switch.properties["controlled_device_keys"] == [
            ":".join(
                (
                    item.circuit_key,
                    item.room_id,
                    item.device_type,
                    str(item.properties["device_index"]),
                )
            )
            for item in lights
            if item.room_id == switch.room_id
        ]
    assert model.issues == ()
    assert len(model.model_hash) == 64


def test_placement_model_is_deterministic_but_moves_with_room_geometry() -> None:
    run_id = uuid.UUID("10000000-0000-0000-0000-000000000002")
    circuit = {
        "circuit_id": "C-L1",
        "type": "lighting",
        "quantity": 2,
        "room_ids": ["room-a"],
        "device_counts_by_room": {"room-a": 2},
    }
    first = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )
    repeated = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )
    moved = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[circuit],
        rooms=[_room("room-a", x_m=8.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )

    assert first == repeated
    assert [item.id for item in first.placements] == [
        item.id for item in moved.placements
    ]
    assert [item.x_m for item in first.placements] != [
        item.x_m for item in moved.placements
    ]
    assert first.model_hash != moved.model_hash


def test_row_order_and_room_ids_do_not_renumber_devices() -> None:
    def devices(names: dict[str, str], reverse: bool) -> set[tuple[object, ...]]:
        rooms = [_room(names["a"], x_m=0.0, width_m=4.0), _room(names["b"], x_m=4.0, width_m=5.0)]
        circuits = [
            {"circuit_id": f"C-L{n}", "type": "lighting", "quantity": 2, "room_ids": [names[key]],
             "device_counts_by_room": {names[key]: 2}}
            for n, key in ((1, "a"), (2, "b"))
        ]
        if reverse:
            rooms.reverse()
            circuits.reverse()
        model = build_electrical_placement_model(
            design_run_id=uuid.UUID(int=3), circuits=circuits, rooms=rooms, source_model_hash="m")
        assert model.placements
        return {(p.label, p.device_type, round(p.x_m, 6), round(p.y_m, 6)) for p in model.placements}

    first = devices({"a": str(uuid.UUID(int=1)), "b": str(uuid.UUID(int=2))}, False)
    assert devices({"a": str(uuid.UUID(int=9)), "b": str(uuid.UUID(int=8))}, True) == first


def test_branch_takeoff_tracks_shared_legs_and_actual_floor_levels() -> None:
    from app.services.mep_geometry_enrichment import enrich_mep_calculations_with_geometry

    panel = {"schema": "scaffold.service_panel_placement/1", "x_m": 0, "y_m": 0,
             "floor_id": "entry", "mounting_height_m": 1.5, "panel_id": "DB-A"}
    socket = {"circuit_id": "R-7", "floor_id": "entry", "type": "receptacle", "mounting_height_m": .3}
    far = dict(socket, id="a", x_m=8, y_m=0)
    near = dict(socket, id="b", x_m=3, y_m=1)
    source = {"electrical": {"service_panel_placement": panel, "circuits": [{
        "circuit_id": "R-7", "type": "receptacle", "quantity": 2, "wire_mm2": 2.5,
        "wire_source_status": "user_provided", "current_a": 5, "route_length_m": 99,
        "route_source_status": "derived_preliminary", "conductor_count": 3,
    }]}}

    def route(data, other):
        return enrich_mep_calculations_with_geometry(data, rooms=[], geom_data={
            "branch_devices": [other, far], "floors": [
                {"id": "entry", "level_z_m": .25}, {"id": "loft", "level_z_m": 3.85}],
        })

    base = route(source, near)
    changed = route(base, dict(near, y_m=2))
    raised = route(changed, dict(near, floor_id="loft", y_m=2))
    assert route(raised, near) == base
    assert source["electrical"]["circuits"][0]["route_length_m"] == 99
    for result, metres in ((base, 10.2), (changed, 11.2), (raised, 16.6)):
        circuit, = result["electrical"]["circuits"]
        assert circuit["route_length_m"] == pytest.approx(9.2)
        assert circuit["branch_route"]["conduit_m"] == pytest.approx(metres)
        assert circuit["branch_route"]["wire_m"] == pytest.approx(3 * metres)
    with pytest.raises(ValueError, match="R-7"):
        route(base, dict(near, id="a"))
    with pytest.raises(ValueError, match="R-7"):
        route(base, dict(near, floor_id="absent"))

    from app.services.calculators.branch_route import segment_totals, unresolved_terminals, verify_branch_routes

    geometry = {"design_run_id": "demo", "floors": [{"id": "entry", "level_z_m": .25}]}
    saved = {**base["electrical"], "coordination_devices": [far, near]}
    verify_branch_routes(saved, geometry)
    with pytest.raises(ValueError, match="R-7"):
        verify_branch_routes({**saved, "coordination_devices": [far, dict(near, y_m=1.001)]}, geometry)
    with pytest.raises(ValueError, match="R-7"):
        verify_branch_routes({**saved, "coordination_devices": [far, dict(near, circuit_id="R-8")]}, geometry)
    segments = saved["circuits"][0]["branch_route"]["segments"]
    with pytest.raises(ValueError, match="Overlapping"):
        segment_totals([*segments, segments[0]])

    # A different programme with one electric vehicle point and two ordinary sockets.
    car = dict(near, id="ev", circuit_id="EV-P", type="ev_charger", mounting_height_m=None)
    pending = dict(saved, branch_route_version=2, coordination_devices=[far, near, car],
                   circuits=[*saved["circuits"], {"circuit_id": "EV-P", "type": "ev_charger", "quantity": 1}])
    with pytest.raises(ValueError, match="reservations"):
        verify_branch_routes(pending, geometry)
    pending["unresolved_terminals"] = unresolved_terminals(pending["coordination_devices"])
    assert pending["unresolved_terminals"] == {"EV-P": ["ev"]}
    verify_branch_routes(pending, geometry)
    pending["circuits"][-1]["branch_route"] = saved["circuits"][0]["branch_route"]
    with pytest.raises(ValueError, match="EV-P"):
        verify_branch_routes(pending, geometry)


def test_panel_keeps_its_wall_when_the_rooms_around_it_swap() -> None:
    from app.services.electrical_placement_model import locate_main_panel
    from app.services.pilot_layout import rooms_by_slot

    spans = {"LIV-01": (0.0, 4.0), "DIN-01": (4.0, 7.0)}
    types = {"LIV-01": "living_room", "DIN-01": "dining_room"}

    def locate(slots: dict[str, str], base: int) -> dict[str, object]:
        ids = {code: str(uuid.UUID(int=base + i)) for i, code in enumerate(sorted(slots))}
        walls, boundaries = [], []
        for code, slot in slots.items():
            x0, x1 = spans[slot]
            corners = [(x0, 0.0), (x1, 0.0), (x1, 3.0), (x0, 3.0)]
            for i, (x, y) in enumerate(corners):
                end_x, end_y = corners[(i + 1) % 4]
                boundaries.append({"room_id": ids[code], "vertex_order": i, "x_m": x, "y_m": y})
                walls.append({"id": f"{ids[code]}-{i}", "room_id": ids[code], "floor_id": "F",
                              "start_x_m": x, "start_y_m": y, "end_x_m": end_x, "end_y_m": end_y})
        rooms = [{"id": ids[c], "room_code": c, "name": types[c], "type": types[c], "floor_number": 1,
                  "floor_id": "F"} for c in slots]
        spec = {"brief_configuration": {"approved_layout": {"floors": [
            {"rooms": [{"room_code": c, "slot_code": s} for c, s in slots.items()]}]}}}
        panel = locate_main_panel(
            rooms=rooms_by_slot(rooms, spec), panel_id="LP-1",
            architecture={"design_run_id": "R", "walls": walls, "boundaries": boundaries,
                          "ancillary_geometry": {"columns_v2": []}})
        assert panel is not None
        return panel

    source = locate({"LIV-01": "LIV-01", "DIN-01": "DIN-01"}, 1)
    swapped = locate({"LIV-01": "DIN-01", "DIN-01": "LIV-01"}, 50)
    assert (swapped["x_m"], swapped["y_m"]) == (source["x_m"], source["y_m"])
    assert swapped["wall_inward_normal_xy"] == source["wall_inward_normal_xy"]
    assert swapped["room_id"] != source["room_id"]


def test_panel_leaves_a_door_swing_when_another_wall_is_free() -> None:
    from app.services.calculators.estimate_reference import preliminary_basis
    from app.services.electrical_placement_model import locate_main_panel, review_panel_space

    choice = preliminary_basis("central_bkk", "thai_standard_plugon")

    def house(depth: float, columns: list[dict[str, object]]) -> tuple[dict[str, object], dict[str, object]]:
        corners = [(0.0, 0.0), (2.0, 0.0), (2.0, depth), (0.0, depth)]
        architecture: dict[str, object] = {
            "design_run_id": "R", "floors": [{"id": "F", "level_z_m": 0.0}],
            "walls": [{"id": f"w{i}", "room_id": "hall", "floor_id": "F", "start_x_m": x, "start_y_m": y,
                       "end_x_m": corners[(i + 1) % 4][0], "end_y_m": corners[(i + 1) % 4][1],
                       "thickness_m": 0.1, "height_m": 2.8} for i, (x, y) in enumerate(corners)],
            "boundaries": [{"room_id": "hall", "vertex_order": i, "x_m": x, "y_m": y}
                           for i, (x, y) in enumerate(corners)],
            "openings": [{"id": "D1", "room_id": "hall", "wall_segment_id": "w0", "floor_id": "F", "opening_type": "door",
                          "opening_subtype": "single_swing", "swing_direction": "inward", "swing_side": "left",
                          "position_along_wall_m": 0.5, "width_m": 0.9, "height_m": 2.1, "sill_height_m": 0.0}],
            "ancillary_geometry": {"columns_v2": columns},
        }
        rooms = [{"id": "hall", "room_code": "ENTRY-01", "name": "Hall", "type": "foyer", "floor_number": 1,
                  "floor_id": "F"}]
        plain = locate_main_panel(rooms=rooms, architecture=architecture, panel_id="LP-1")
        chosen = locate_main_panel(rooms=rooms, architecture=architecture, panel_id="LP-1", panel_choice=choice)
        assert plain is not None and chosen is not None
        return review_panel_space(plain, architecture, choice), review_panel_space(chosen, architecture, choice)

    far = [{"id": "C1", "floor_id": "F", "design_run_id": "R", "x_m": 9.0, "y_m": 9.0,
            "section_width_m": 0.2, "section_depth_m": 0.2}]
    before, after = house(5.0, far)
    assert "door_swing" in before["obstacles"]
    assert after["status"] == "plan_screened" and not after["obstacles"]
    # Without columns the place cannot be confirmed, yet it still stays clear of the door.
    _, open_question = house(5.0, [])
    assert open_question["status"] == "needs_data" and not open_question["obstacles"]
    # A hall with no free wall keeps a position and says what is in the way.
    _, blocked = house(1.5, far)
    assert blocked["status"] == "review_obstruction" and blocked["obstacles"]


def test_placement_model_hash_is_stable_across_design_run_ids() -> None:
    circuit = {
        "circuit_id": "C-L1",
        "type": "lighting",
        "quantity": 2,
        "room_ids": ["room-a"],
        "device_counts_by_room": {"room-a": 2},
    }
    first = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000010"),
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )
    rerun = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000099"),
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )

    assert [item.id for item in first.placements] != [
        item.id for item in rerun.placements
    ]
    assert first.model_hash == rerun.model_hash


def _lamps(room: dict[str, object], count: int) -> list[tuple[float, float]]:
    model = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000008"), rooms=[room], source_model_hash="source",
        circuits=[{"circuit_id": "C-01", "type": "lighting", "device_counts_by_room": {str(room["id"]): count}}])
    return [(item.x_m, item.y_m) for item in model.placements if item.device_type == "light"]


def test_lamps_stand_in_equal_bays_along_the_room() -> None:
    room = _room("room-a", x_m=0, width_m=3)
    assert [p for lamp in _lamps(room, 3) for p in lamp] == pytest.approx([1.5, 4 / 6, 1.5, 2, 1.5, 20 / 6], abs=.001)
    assert [p for lamp in _lamps(room, 4) for p in lamp] == pytest.approx([.75, 1, 2.25, 1, .75, 3, 2.25, 3], abs=.001)
    # Open areas follow the slab beams or the eaves, so the plain layout stays out of them.
    assert _lamps({**room, "type": "parking"}, 3) != _lamps(room, 3)
    corners = [(0, 0), (3, 0), (3, 2), (1.5, 2), (1.5, 4), (0, 4)]
    bent = {"id": "room-a", "boundary_points": [{"x_m": x, "y_m": y} for x, y in corners]}
    assert all(x < 1.5 or y < 2 for x, y in _lamps(bent, 3))


def test_lamp_bays_give_way_to_an_open_door_leaf() -> None:
    from shapely.geometry import box

    from app.services.electrical_placement_model import _even_lamp_points

    hall = [(0., 0.), (6., 0.), (6., 1.5), (0., 1.5)]
    assert _even_lamp_points(hall, 2, []) == [(1.5, .75), (4.5, .75)]
    assert _even_lamp_points(hall, 2, [box(1000, 0, 1900, 900)]) == []
    assert _even_lamp_points(hall, 1, []) == [] and _even_lamp_points(hall, 7, []) == [
        pytest.approx((6 * (i + .5) / 7, .75)) for i in range(7)]


def test_split_room_circuits_share_one_placement_inventory_without_overlap() -> None:
    circuits = [
        {"circuit_id": "C-01", "type": "lighting", "device_counts_by_room": {"room-a": 2}},
        {"circuit_id": "C-02", "type": "lighting", "device_counts_by_room": {"room-a": 1}},
    ]
    common = {"design_run_id": uuid.UUID("10000000-0000-0000-0000-000000000006"),
              "rooms": [_room("room-a", x_m=0, width_m=3)], "source_model_hash": "source"}
    model = build_electrical_placement_model(**common, circuits=circuits)
    repeated = build_electrical_placement_model(**common, circuits=list(reversed(circuits)))
    assert model.issues == ()
    lights = [item for item in model.placements if item.device_type == "light"]
    switches = [item for item in model.placements if item.device_type == "switch"]
    assert len(lights) == 3 and len(switches) == 2
    for index, item in enumerate(model.placements):
        assert 0 < item.x_m < 3 and 0 < item.y_m < 4
        for other in model.placements[index + 1:]:
            assert math.dist((item.x_m, item.y_m), (other.x_m, other.y_m)) >= 0.4, (
                item.label, other.label, "Preliminary source symbols must have distinct clear anchors",
            )
    assert model == repeated, "Circuit row order must not change source placement"
    for switch in switches:
        assert set(switch.properties["controlled_device_ids"]) == {
            str(item.id) for item in lights if item.circuit_key == switch.circuit_key
        }
    assert {item.circuit_key: sum(light.circuit_key == item.circuit_key for light in lights)
            for item in switches} == {"C-01": 2, "C-02": 1}
    missing_key = build_electrical_placement_model(
        **common, circuits=[{"type": "lighting", "device_counts_by_room": {"room-a": 20}}, *circuits],
    )
    assert missing_key.placements == model.placements
    assert missing_key.model_hash == model.model_hash
    assert missing_key.issues == ("PLACEABLE_CIRCUIT_MISSING_ID",)


def test_placement_model_reports_missing_geometry_without_inventing_coordinates() -> (
    None
):
    model = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000003"),
        circuits=[
            {
                "circuit_id": "C-L1",
                "type": "lighting",
                "quantity": 1,
                "room_ids": ["room-a"],
            }
        ],
        rooms=[{"id": "room-a"}],
        source_model_hash="electrical-model-v1",
    )

    assert model.placements == ()
    assert model.issues == ("C-L1:room-a:ROOM_BOUNDARY_NEEDS_DATA",)


@pytest.mark.parametrize("circuit_type,prefix", [("lighting", "L"), ("receptacle", "R")])
def test_human_device_codes_are_unique_and_preserve_source_identity(circuit_type, prefix) -> None:
    run_id = uuid.UUID("10000000-0000-0000-0000-000000000004")
    circuit = {"circuit_id": "C-01", "type": circuit_type,
               "device_counts_by_room": {"room-b": 3, "room-a": 2}}
    rooms = [_room("room-b", x_m=5, width_m=5), _room("room-a", x_m=0, width_m=4)]
    first = build_electrical_placement_model(design_run_id=run_id, circuits=[circuit],
                                            rooms=rooms, source_model_hash="source")
    repeated = build_electrical_placement_model(
        design_run_id=run_id, circuits=[{**circuit, "device_counts_by_room": {"room-a": 2, "room-b": 3}}],
        rooms=list(reversed(rooms)), source_model_hash="source")
    assert first == repeated, "Input row order must not change human codes or placement output"
    assert len({item.label for item in first.placements}) == len(first.placements)
    devices = [item for item in first.placements if item.device_type != "switch"]
    assert [item.label for item in devices] == [f"{prefix}-C-01-{index}" for index in range(1, 6)]
    assert [item.properties["device_index"] for item in devices] == [1, 2, 1, 2, 3]
    for item in first.placements:
        expected_id = uuid.uuid5(uuid.NAMESPACE_URL,
            f"scaffold:{run_id}:C-01:{item.room_id}:{item.device_type}:{item.properties['device_index']}")
        assert item.id == expected_id, "A presentation code change must not replace a source device"
    if circuit_type == "lighting":
        switches = [item for item in first.placements if item.device_type == "switch"]
        assert [item.label for item in switches] == ["SW-C-01-1", "SW-C-01-2"]
        for switch in switches:
            assert set(switch.properties["controlled_device_ids"]) == {
                str(item.id) for item in devices if item.room_id == switch.room_id}


def test_human_codes_reserve_missing_room_inventory_and_keep_long_suffixes() -> None:
    key = "C-LIGHTING-" + "LONG-SOURCE-" * 6
    rooms = [_room("room-a", x_m=0, width_m=4), _room("room-b", x_m=5, width_m=5)]
    circuit = {"circuit_id": key, "type": "lighting",
               "device_counts_by_room": {"room-a": 2, "room-b": 2}}
    common = {"design_run_id": uuid.UUID("10000000-0000-0000-0000-000000000005"),
              "circuits": [circuit], "source_model_hash": "source"}
    full = build_electrical_placement_model(**common, rooms=rooms)
    missing = build_electrical_placement_model(**common, rooms=[{"id": "room-a"}, rooms[1]])
    assert {item.id: item.label for item in missing.placements} == {
        item.id: item.label for item in full.placements if item.room_id == "room-b"}
    assert len({item.label for item in full.placements}) == len(full.placements)
    assert all(len(item.label) <= 50 for item in full.placements)
    assert all(item.circuit_key == key for item in full.placements)
    assert [item.label.rsplit("-", 1)[-1] for item in full.placements
            if item.device_type == "light"] == ["1", "2", "3", "4"]


def _front_room(hand: str) -> dict[str, object]:
    """The MUJI front room. Its front wall leaves one 230 mm pier between the entry door and the window."""
    corners = [(5.375, 3.675), (9.125, 3.675), (9.125, 6.875), (5.375, 6.875)]
    names = ("front", "right", "back", "left")
    if hand == "left":
        # The same plan seen in a mirror keeps the wall direction and turns every swing.
        corners = [(14.5 - x, y) for x, y in (corners[1], corners[0], corners[3], corners[2])]
        names = ("front", "left", "back", "right")
    walls = {
        name: {"id": name, "room_id": "front-room", "floor_id": "floor-1", "thickness_m": .15,
               "start_x_m": start[0], "start_y_m": start[1], "end_x_m": end[0], "end_y_m": end[1]}
        for name, start, end in zip(names, corners, [*corners[1:], corners[0]], strict=True)
    }

    def opening(name, wall, kind, offset, width, subtype, **values):
        length = math.dist((walls[wall]["start_x_m"], walls[wall]["start_y_m"]),
                           (walls[wall]["end_x_m"], walls[wall]["end_y_m"]))
        return {"id": name, "floor_id": "floor-1", "room_id": "front-room", "wall_segment_id": wall,
                "opening_type": kind, "opening_subtype": subtype, "width_m": width, "sill_height_m": .05,
                "position_along_wall_m": offset if hand == "right" else length - offset - width, **values}

    side = "left" if hand == "right" else "right"
    swing = {"swing_direction": "inward", "swing_side": side}
    return {
        "rooms": [{"id": "front-room", "floor_id": "floor-1", "floor_number": 1, "room_code": "LIV-01",
                   "name": "Living Room", "boundary_points": corners}],
        "walls": list(walls.values()),
        "openings": [
            opening("entry", "front", "door", .41, .9, "entry_single_swing", **swing),
            opening("front-window", "front", "window", 1.54, 1.8, "sliding"),
            opening("hall", "back", "door", 1.425, .9, "single_swing", **swing),
            opening("bedroom", "left", "door", 1.6, .9, "single_swing", **swing),
            opening("carport", "right", "door", 1.15, .9, "single_swing", **swing),
        ],
    }


@pytest.mark.parametrize("shower_x", [0.0, 1.9])
@pytest.mark.parametrize("count", [1, 2])
def test_wet_room_outlets_take_the_walls_away_from_the_shower(shower_x: float, count: int) -> None:
    from shapely.geometry import Point, box

    corners = [(0., 0.), (2.8, 0.), (2.8, 1.8), (0., 1.8)]
    walls = [{"id": name, "room_id": "bath", "floor_id": "floor-1", "thickness_m": .15,
              "start_x_m": a[0], "start_y_m": a[1], "end_x_m": b[0], "end_y_m": b[1]}
             for name, a, b in zip(("front", "right", "back", "left"), corners, [*corners[1:], corners[0]], strict=True)]
    shower = box(shower_x, 0, shower_x + .9, .9)
    kwargs = {
        "design_run_id": uuid.UUID("10000000-0000-0000-0000-000000000033"), "walls": walls,
        "rooms": [{"id": "bath", "floor_id": "floor-1", "floor_number": 1, "room_code": "BATH-01", "name": "Bathroom",
                   "boundary_points": corners}],
        "source_model_hash": "bath", "outlet_mounting_height_m": .3, "switch_mounting_height_m": 1.2,
        "circuits": [{"circuit_id": "C-01", "type": "lighting", "quantity": 1, "room_ids": ["bath"]},
                     {"circuit_id": "C-03", "type": "receptacle", "quantity": count, "room_ids": ["bath"]}],
    }
    model = build_electrical_placement_model(**kwargs, showers_by_room={"bath": [shower]})
    outlets = [row for row in model.placements if row.device_type == "receptacle"]
    assert len(outlets) == count
    assert all(row.properties["host_wall_segment_id"] for row in outlets)
    # More than a metre stays clear in this room, whichever corner holds the shower.
    assert min(shower.distance(Point(row.x_m, row.y_m)) for row in outlets) > 1.0
    assert model == build_electrical_placement_model(**kwargs, showers_by_room={"bath": [shower]})


@pytest.mark.parametrize("hand", ["left", "right"])
def test_a_pier_too_narrow_for_a_switch_plate_is_never_used(hand: str) -> None:
    source = _front_room(hand)
    window, = [row for row in source["openings"] if row["id"] == "front-window"]
    # 160 mm of wall is left, so the plate would sit on a frame.
    window["position_along_wall_m"] += -.07 if hand == "right" else .07
    model = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000032"), **source,
        source_model_hash="front-room", outlet_mounting_height_m=.3, switch_mounting_height_m=1.2,
        circuits=[{"circuit_id": "C-01", "type": "lighting", "quantity": 2, "room_ids": ["front-room"]},
                  {"circuit_id": "C-03", "type": "receptacle", "quantity": 6, "room_ids": ["front-room"]}],
    )
    switch, = [row for row in model.placements if row.device_type == "switch"]
    assert switch.properties["host_wall_segment_id"] in {"left", "right", "back"}
    assert "entry_latch_pier_mm" not in switch.properties


@pytest.mark.parametrize("hand", ["left", "right"])
def test_front_room_switch_gets_a_wall_before_the_outlets_take_it(hand: str) -> None:
    from shapely.geometry import Point

    from app.services.electrical_placement_model import _room_door_sweeps

    source = _front_room(hand)
    panel = {"host_wall_segment_id": "right", "position_along_wall_m": .515 if hand == "right" else 2.685}
    kwargs = {
        "design_run_id": uuid.UUID("10000000-0000-0000-0000-000000000031"), **source,
        "source_model_hash": "front-room", "outlet_mounting_height_m": .3, "switch_mounting_height_m": 1.2,
        "service_panel_placement": panel,
        "circuits": [
            {"circuit_id": "C-01", "type": "lighting", "quantity": 2, "room_ids": ["front-room"]},
            {"circuit_id": "C-03", "type": "receptacle", "quantity": 6, "room_ids": ["front-room"]},
        ],
    }
    model = build_electrical_placement_model(**kwargs)
    switch, = [row for row in model.placements if row.device_type == "switch"]
    outlets = [row for row in model.placements if row.device_type == "receptacle"]
    # The hand finds the switch on the pier beside the latch, clear of both frames.
    assert switch.properties.get("host_wall_segment_id") == "front"
    assert switch.properties["entry_latch_pier_mm"] == pytest.approx(230)
    assert switch.properties["entry_latch_distance_mm"] <= 1500
    assert switch.properties["mounting_height_m"] == 1.2
    anchor = Point(switch.x_m * 1000, switch.y_m * 1000)
    sweeps = _room_door_sweeps(source["walls"], source["openings"])["front-room"]
    assert len(sweeps) == 4 and min(sweep.distance(anchor) for sweep in sweeps) >= 125
    paths = switch.properties["door_clear_control_paths"]
    assert len(paths) == 2 and all(paths.values())
    # The calculated outlets all stay, each on a wall and away from the switch.
    assert len(outlets) == 6 and all(row.properties.get("host_wall_segment_id") for row in outlets)
    assert all(math.dist((row.x_m, row.y_m), (switch.x_m, switch.y_m)) >= .4 for row in outlets)
    assert not model.issues
    assert model == build_electrical_placement_model(**kwargs)


def test_hip_light_height_uses_its_own_floor_and_never_bridges_an_uncovered_void():
    from dataclasses import replace
    from uuid import uuid4

    from app.services.electrical_placement_model import (
        ElectricalPlacementDraft, ElectricalPlacementModel, with_light_levels,
    )

    light = ElectricalPlacementDraft(uuid4(), "C-13", None, "light", "ceiling", 1., 2., "L1",
                                     "derived_preliminary", {}, floor_id="upper")
    supplied = replace(light, id=uuid4(), label="L2", properties={"mounting_height_m": 2.1})
    void = replace(light, id=uuid4(), label="L3", x_m=2.)
    model = ElectricalPlacementModel((light, supplied, void), (), "prior")
    scene = {"storeys": [{"id": "upper", "elevation_m": 3.}],
             "slabs": [{"id": "slab", "exterior_m": [[0., 0.], [4., 0.], [4., 4.], [0., 4.]],
                        "holes_m": [[[1.9, 1.9], [2.1, 1.9], [2.1, 2.1], [1.9, 2.1]]],
                        "thickness_m": .15, "z_top_m": 5.55}]}
    computed = with_light_levels(model, scene, {})
    first, second, third = computed.placements
    assert first.properties["mounting_height_m"] == 2.4 and computed.model_hash != model.model_hash
    assert first.properties["mounting_height_source"]["element_id"] == "slab"
    assert second is supplied and third is void and not light.properties

    board = {**scene["slabs"][0], "id": "finish", "room_id": "study", "floor_id": "upper",
             "thickness_m": .009, "z_top_m": 5.309}
    declared = replace(light, room_id="study", properties={
        "mounting_height_m": 2.3, "mounting_height_source": {"finish_id": "finish"},
    })
    target = replace(model, placements=(declared,))

    def resolve(panel):
        return with_light_levels(target, {**scene, "ceilings": [panel]}, {"study": "upper"}, require_finish=True)

    assert resolve(board).placements[0].properties["mounting_height_source"]["element_id"] == "finish"
    beam = {"id": "beam", "start_m": [1., 0.], "end_m": [1., 4.], "width_m": .2,
            "top_z_m": 5.5, "depth_m": .4}
    moved, = with_light_levels(target, {**scene, "ceilings": [board], "roof_tie_beams": [beam]},
                               {"study": "upper"}, require_finish=True).placements
    assert abs(moved.x_m - light.x_m) == pytest.approx(.201)
    assert moved.properties["mounting_height_source"]["clearance_members"] == ["beam"]
    assert moved.properties["mounting_height_m"] == 2.3 and moved.id == light.id
    switch = replace(declared, id=uuid4(), device_type="switch", mounting="wall", x_m=.2, y_m=.4,
                     properties={"controlled_device_ids": [str(declared.id)],
                                 "door_clear_control_paths": {str(declared.id): [(200, 400, .1), (1000, 2000, 0)]}})
    controls = replace(target, placements=(declared, switch))
    linked = with_light_levels(controls, {**scene, "ceilings": [board], "roof_tie_beams": [beam]},
                               {"study": "upper"}, require_finish=True,
                               rooms=[{"id": "study", "x_m": 0, "y_m": 0, "width": 4, "length": 4}])
    new_light, new_switch = linked.placements
    path = new_switch.properties["door_clear_control_paths"][str(declared.id)]
    assert path[-1][:2] == pytest.approx((new_light.x_m * 1000, new_light.y_m * 1000))
    assert switch.properties["door_clear_control_paths"][str(declared.id)][-1][:2] == (1000, 2000)
    for damage in ({"room_id": "foreign"}, {"floor_id": "lower"}, {"z_top_m": 5.308}, {"id": "other"}):
        with pytest.raises(ValueError, match="Unbound ceiling light"):
            resolve({**board, **damage})


def test_hip_terrace_intersects_real_eaves_before_assigning_control_paths():
    from app.services.electrical_placement_model import _terrace_eave_points

    room = [(0, 0), (6, 0), (6, 6), (0, 6)]
    eaves = [[(5, -1), (8, -1), (8, 5), (5, 5)], [(-1, 5), (8, 5), (8, 8), (-1, 8)]]
    left = _terrace_eave_points(room, eaves, 6)
    right = _terrace_eave_points(room, [[(6-x, y) for x, y in face] for face in eaves], 6)
    assert len(set(left)) == len(set(right)) == 6
    assert all(0 < x < 6 and 0 < y < 6 and (x == 5.5 or y == 5.5) for x, y in left)
    assert [(round(6-x, 4), y) for x, y in left] == right
    assert not _terrace_eave_points(room, [], 6)
    assert not _terrace_eave_points(room, [room], 6)
    assert not _terrace_eave_points(room, [eaves[0]], 6)
    assert not _terrace_eave_points(room, [eaves[0], [(0, 5.99), (6, 5.99), (6, 6), (0, 6)]], 6)


@pytest.mark.parametrize("mirrored", [False, True], ids=["left", "right"])
@pytest.mark.parametrize("door", [False, True], ids=["free-wall", "door-beside"])
def test_shower_heater_hangs_on_the_wall_of_the_tap(mirrored: bool, door: bool) -> None:
    from shapely.geometry import box

    def x(value: float) -> float:
        return 2.0 - value if mirrored else value

    room = _room("bath", x_m=0., width_m=2.0)
    corners = [(0., 0.), (2., 0.), (2., 4.), (0., 4.)]
    walls = [{"id": f"w{i}", "room_id": "bath", "floor_id": "f", "start_x_m": a[0], "start_y_m": a[1],
              "end_x_m": b[0], "end_y_m": b[1], "thickness_m": 0.15}
             for i, (a, b) in enumerate(zip(corners, [*corners[1:], corners[0]], strict=True))]
    tap_wall = "w1" if mirrored else "w3"
    # A door takes the wall from the end of the shower on.
    openings = [{"id": "d", "wall_segment_id": tap_wall, "floor_id": "f", "opening_type": "door", "width_m": 2.6,
                 "position_along_wall_m": 1.1 if mirrored else 0.3, "sill_height_m": 0., "height_m": 2.}] if door else []
    spray = box(min(x(.1), x(1.)), .1, max(x(.1), x(1.)), 1.)
    tap = (x(.1), .55)
    model = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000035"), rooms=[room], source_model_hash="bath",
        circuits=[{"circuit_id": "C-14", "type": "water_heater", "quantity": 1, "room_ids": ["bath"]}],
        walls=walls, openings=openings, showers_by_room={"bath": [spray]}, shower_taps_by_room={"bath": [tap]})
    heater, = (d for d in model.placements if d.device_type == "water_heater")
    review = heater.properties["shower_wall_review"]
    assert heater.properties["host_wall_segment_id"] == tap_wall
    assert heater.properties["wall_inward_normal_xy"] == [-1.0 if mirrored else 1.0, 0.0]
    assert heater.x_m == pytest.approx(x(.165)) and review["tap_distance_m"] <= 1.0
    # Beside the spray when the wall is free. Inside the shower and marked when the door takes the wall.
    assert review["in_spray_zone"] is door
    assert (heater.y_m > 1.1) is not door
    assert not [issue for issue in model.issues if "HEATER" in issue]

    # The fan leaves that wall to the heater and the shower pipes. It stays there only when no other wall is outside.
    def fan(outside: set[str]):
        both = build_electrical_placement_model(
            design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000035"), rooms=[room], source_model_hash="bath",
            circuits=[{"circuit_id": "C-14", "type": "water_heater", "quantity": 1, "room_ids": ["bath"]},
                      {"circuit_id": "C-22", "type": "ventilation_fan", "quantity": 1, "room_ids": ["bath"]}],
            walls=[{**w, "is_exterior": w["id"] in outside} for w in walls], openings=openings,
            showers_by_room={"bath": [spray]}, shower_taps_by_room={"bath": [tap]})
        first, second = (next(d for d in both.placements if d.device_type == kind) for kind in ("water_heater", "ventilation_fan"))
        return first, second

    beside, unit = fan({tap_wall, "w2"})
    assert (beside.x_m, beside.y_m) == (heater.x_m, heater.y_m)
    assert unit.properties["host_wall_segment_id"] == "w2"
    if not door:
        beside, unit = fan({tap_wall})
        assert unit.properties["host_wall_segment_id"] == tap_wall
        assert abs(unit.y_m - beside.y_m) >= 0.4


def test_equipment_moves_off_a_water_pipe_and_stays_put_without_one() -> None:
    from types import SimpleNamespace

    from app.services.mep_materializer import equipment_beside_pipes, equipment_on_pipes, equipment_pipe_zones

    room = _room("bath", x_m=0., width_m=2.8)
    kwargs = {
        "design_run_id": uuid.UUID("10000000-0000-0000-0000-000000000034"), "rooms": [room], "source_model_hash": "bath",
        "circuits": [{"circuit_id": "C-14", "type": "water_heater", "quantity": 1, "room_ids": ["bath"]}],
    }
    heater, = build_electrical_placement_model(**kwargs).placements
    rooms = [SimpleNamespace(id="bath", floor_id="floor-1")]
    floors = [{"id": "floor-1", "level_z_m": 0.}]
    x, y = heater.x_m, heater.y_m

    def zones(*points: tuple[float, float, float]) -> dict[str, list]:
        return equipment_pipe_zones([{"id": "VENT", "outside_mm": 60., "points": points}], rooms, floors, {"floor-1": 2.6})

    riser = zones((x + .03, y, -.2), (x + .03, y, 2.7))
    assert equipment_on_pipes(build_electrical_placement_model(**kwargs), riser) == [heater.label]
    moved = build_electrical_placement_model(**kwargs, pipe_zones_by_room=riser)
    assert equipment_on_pipes(moved, riser) == []
    assert (moved.placements[0].x_m, moved.placements[0].y_m) != (x, y) and moved.placements[0].id == heater.id
    # A heater also keeps the space in front of it, where a pipe misses its conduit. Without a pipe nothing is named.
    front = {"id": str(heater.id), "label": heater.label, "z_bottom_m": 1.4, "z_top_m": 2.2,
             "polygon_m": [[x - .3, y - .3], [x + .3, y - .3], [x + .3, y + .3], [x - .3, y + .3]]}
    prepared = build_electrical_placement_model(**kwargs), {"device_fronts": [front]}

    def beside(*points: tuple[float, float, float]) -> list[str]:
        axes = [{"id": "CW", "outside_mm": 20., "points": points}] if points else []
        return equipment_beside_pipes(prepared, SimpleNamespace(axes=axes), {})

    assert beside((x + .25, y, 0.), (x + .25, y, 2.4)) == [heater.label]
    assert beside((x + .35, y, 0.), (x + .35, y, 2.4)) == beside((x + .25, y, 0.), (x + .25, y, 1.3)) == beside() == []
    assert equipment_beside_pipes((prepared[0], {}), SimpleNamespace(axes=[]), riser) == [heater.label]
    # A pipe under the floor or over the conduit run leaves the equipment where it was.
    for level in (-.2, 2.9):
        clear = zones((x, y - 1, level), (x, y + 1, level))
        assert build_electrical_placement_model(**kwargs, pipe_zones_by_room=clear).placements == (heater,)
