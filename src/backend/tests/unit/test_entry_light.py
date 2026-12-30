"""The front door that no room covers gets one wall light, its own switch and an eave board."""
from __future__ import annotations

import asyncio
import copy
import io
import math
import uuid
from dataclasses import replace
from typing import Any

import pytest

from app.services.calculators.disciplines.electrical_loads import _add_entry_light
from app.services.calculators.entry_porch import entry_light, recess_area_m2
from app.services.electrical_placement_model import build_electrical_placement_model, switch_door_problems

ROOMS = {"living": (3.0, 0.6, 7.0, 4.0), "bed": (0.0, 0.0, 3.0, 4.0), "store": (7.0, 0.0, 9.0, 4.0)}


def _house(side: str = "left", at: float = 0.8) -> dict[str, Any]:
    """A living room set back 0.6 m between two rooms, with the front door in the recess."""
    source: dict[str, Any] = {"floors": [{"id": "f1", "floor_number": 1}], "rooms": [], "boundaries": [], "walls": []}
    for key, (x0, y0, x1, y1) in ROOMS.items():
        ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        source["rooms"].append({"id": key, "floor_id": "f1", "name": key, "floor_number": 1})
        source["boundaries"] += [{"room_id": key, "vertex_order": i, "x_m": x, "y_m": y} for i, (x, y) in enumerate(ring)]
        for i, (a, b) in enumerate(zip(ring, ring[1:] + ring[:1], strict=True)):
            source["walls"].append({"id": f"{key}-{i}", "room_id": key, "floor_id": "f1", "thickness_m": 0.15,
                                    "start_x_m": a[0], "start_y_m": a[1], "end_x_m": b[0], "end_y_m": b[1]})
    source["openings"] = [{
        "id": "door", "floor_id": "f1", "room_id": "living", "wall_segment_id": "living-0", "opening_type": "door",
        "opening_subtype": "entry_single_swing", "position_along_wall_m": at, "width_m": 0.9, "height_m": 2.1,
        "sill_height_m": 0.0, "swing_direction": "inward", "swing_side": side, "connects_to_room_id": None}]
    return source


def test_light_stands_beside_the_latch_on_the_outer_face() -> None:
    light = entry_light(_house())
    assert light is not None
    assert (light["x_m"], light["y_m"]) == pytest.approx((3.0 + 0.8 + 0.9 + 0.25, 0.6 - 0.075 - 0.09))
    assert light["outward_normal_xy"] == [0.0, -1.0] and light["beside_door"]
    other = entry_light(_house("right"))
    assert other is not None and other["x_m"] == pytest.approx(3.0 + 0.8 - 0.25)


def test_a_door_filling_its_wall_gets_the_light_above_it() -> None:
    source = _house(at=0.1)
    source["openings"].append({**source["openings"][0], "id": "w", "opening_type": "window", "opening_subtype": "sliding",
                               "position_along_wall_m": 1.2, "width_m": 2.6})
    light = entry_light(source)
    assert light is not None and not light["beside_door"] and light["mounting_height_m"] == pytest.approx(2.3)


def test_a_covered_or_inner_door_needs_no_extra_light() -> None:
    terrace = _house()
    terrace["rooms"].append({"id": "terrace", "floor_id": "f1"})
    terrace["boundaries"] += [{"room_id": "terrace", "vertex_order": i, "x_m": x, "y_m": y}
                              for i, (x, y) in enumerate([(3, -2), (7, -2), (7, 0.6), (3, 0.6)])]
    assert entry_light(terrace) is None
    inner = _house()
    inner["openings"][0]["connects_to_room_id"] = "bed"
    assert entry_light(inner) is None
    assert entry_light({**_house(), "openings": []}) is None


def test_recess_board_counts_only_for_a_run_with_the_light() -> None:
    footprint = [[0, 0], [9000, 0], [9000, 4000], [0, 4000]]
    source = _house()
    assert recess_area_m2({"architecture_geometry": source}, footprint) == 0
    area = recess_area_m2({"architecture_geometry": source, "entry_light": {"room_id": "living"}}, footprint)
    # Between the side wall faces, from the roof outline to the face of the front wall.
    assert area == pytest.approx((4.0 - 0.15) * (0.6 - 0.075))


def _loads(first: int, second: int) -> list[dict[str, Any]]:
    return [{"name": f"Lighting Floor 1-{i}", "type": "lighting", "quantity": n, "floor_number": 1, "room_ids": [room],
             "device_counts_by_room": {room: n}, "source_ref": {"count_basis_by_room": {}}}
            for i, (room, n) in enumerate((("living", first), ("bed", second)), start=1)]


@pytest.mark.parametrize(("first", "second", "total", "chosen"), [(4, 5, 2, 0), (10, 5, 2, 1), (10, 10, 3, 2)])
def test_light_joins_a_circuit_with_room(first: int, second: int, total: int, chosen: int) -> None:
    loads = _loads(first, second)
    _add_entry_light(loads, {"room_id": "living"}, [{"id": "living", "floor_number": 1}], 10)
    assert len(loads) == total and [bool(load.get("entry_light")) for load in loads].index(True) == chosen
    assert sum(load["quantity"] for load in loads) == first + second + 1
    assert all(load["quantity"] == sum(load["device_counts_by_room"].values()) <= 10 for load in loads)
    assert len({load["name"] for load in loads}) == total


@pytest.mark.parametrize("own_circuit", [True, False])
def test_one_light_and_one_switch_of_its_own(own_circuit: bool) -> None:
    source = _house()
    rooms = [{**room, "boundary_points": [v for v in source["boundaries"] if v["room_id"] == room["id"]]}
             for room in source["rooms"]]
    circuits: list[dict[str, Any]] = [
        {"circuit_id": "C-01", "type": "lighting", "device_counts_by_room": {"living": 2}, "quantity": 2},
        {"circuit_id": "C-02", "type": "lighting", "device_counts_by_room": {"bed": 1, "store": 1}, "quantity": 2}]

    def build(rows: list[dict[str, Any]], entrance: dict[str, Any] | None) -> Any:
        return build_electrical_placement_model(
            design_run_id=uuid.UUID(int=7), circuits=rows, rooms=rooms, source_model_hash="", walls=source["walls"],
            openings=source["openings"], switch_mounting_height_m=1.2, entrance=entrance)

    before = build(circuits, None)
    changed = copy.deepcopy(circuits)
    row = changed[0 if own_circuit else 1]
    row["device_counts_by_room"]["living"] = row["device_counts_by_room"].get("living", 0) + 1
    row.update(quantity=row["quantity"] + 1, entry_light={"room_id": "living"})
    after = build(changed, entry_light(source))
    old = {d.id: (d.x_m, d.y_m, d.label) for d in before.placements}
    new = {d.id: (d.x_m, d.y_m, d.label) for d in after.placements}
    assert old.items() <= new.items() and len(new) == len(old) + 2
    light, = [d for d in after.placements if d.device_type == "light" and d.mounting == "wall"]
    switch, = [d for d in after.placements if str(light.id) in d.properties.get("controlled_device_ids", [])]
    assert switch.properties["controlled_device_ids"] == [str(light.id)] and switch.id not in old
    assert light.circuit_key == switch.circuit_key == row["circuit_id"]
    assert len({d.label for d in after.placements}) == len(after.placements)
    # Two switch symbols closer than this leave no way out for their tags on E3.
    assert all(math.dist((switch.x_m, switch.y_m), (d.x_m, d.y_m)) >= 0.4 - 1e-9
               for d in after.placements if d.room_id == "living" and d.id not in (switch.id, light.id))
    switches = [{"label": d.label, "x_m": d.x_m, "y_m": d.y_m, "room_id": d.room_id, "properties": d.properties,
                 "host_wall_segment_id": d.properties.get("host_wall_segment_id"),
                 "mounting_height_m": d.properties.get("mounting_height_m")}
                for d in after.placements if d.device_type == "switch"]
    lights = {str(d.id): {"room_id": d.room_id, "x_m": d.x_m, "y_m": d.y_m}
              for d in after.placements if d.device_type == "light"}
    assert not switch_door_problems(switches, source["walls"], source["openings"], lights)
    with pytest.raises(ValueError, match="ELECTRICAL_ENTRY_LIGHT_SOURCE_CONFLICT"):
        build(changed, None)


def test_the_lighting_plan_tags_the_light_outside_without_searching_the_room(monkeypatch: pytest.MonkeyPatch) -> None:
    from pypdf import PdfReader

    from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
    from tests.unit.test_lighting_rcp_source_parity import _two_floor_input

    source = _two_floor_input()
    assert source.dxf_composition is not None
    lamp, switch = source.dxf_composition.devices[:2]
    outside = replace(lamp, id=uuid.UUID(int=91), x_mm=2_000.0, y_mm=-165.0, mounting="wall", label="L-ENTRY")
    own = replace(switch, id=uuid.UUID(int=92), x_mm=1_600.0, y_mm=100.0, label="SW-ENTRY",
                  properties={"controlled_device_ids": [str(outside.id)], "door_clear_control_paths": {
                      str(outside.id): [[1_600.0, 100.0, 0.25], [2_000.0, -165.0, 0.0]]}})
    source.dxf_composition.devices += [outside, own]
    asked: list[str] = []
    plan = LightingRCPGenerator._plan_room_caption

    def recorded(self: Any, *args: Any, **kwargs: Any) -> Any:
        asked.extend(text for text, point, _ in kwargs["tags"])
        return plan(self, *args, **kwargs)

    monkeypatch.setattr(LightingRCPGenerator, "_plan_room_caption", recorded)
    result = asyncio.run(LightingRCPGenerator().generate(source))
    page = PdfReader(io.BytesIO(result.content)).pages[0].extract_text()
    assert str(outside.id) in result.metadata["pages"][0]["device_ids"]
    # Two lights and two switches stand on the first floor. Only the light outside is left out of the room.
    assert len(asked) == 3 + 2 and "Entrance wall" in page and "L-ENTRY" in page


def test_two_switches_without_a_way_out_do_not_multiply_the_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """The symbols are 3.9 mm apart, as on the first HIP sheet with this light."""
    from reportlab.lib.units import mm

    from app.services.generators.lighting_rcp_generator import LightingRCPGenerator, _room_captions

    calls = 0
    find = LightingRCPGenerator._find_plan_label

    def counted(self: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        return find(self, **kwargs)

    monkeypatch.setattr(LightingRCPGenerator, "_find_plan_label", counted)
    outline = [(0.0, 0.0), (28 * mm, 0.0), (28 * mm, 56 * mm), (0.0, 56 * mm)]
    places = {"S1": (26 * mm, 4 * mm), "S2": (26 * mm, 7.9 * mm), "L1": (14 * mm, 20 * mm), "L2": (14 * mm, 45 * mm)}
    occupied = [(x - 3.2 * mm, y - 3.2 * mm, x + 3.2 * mm, y + 3.2 * mm) for x, y in places.values()]
    planned = LightingRCPGenerator()._plan_room_caption(
        _room_captions("Entry Hall", "CLG 2.70m", "R1", 3.55, 2.65), anchor=(14 * mm, 28 * mm),
        allowed=(0.0, 0.0, 28 * mm, 56 * mm), occupied=occupied, segments=[], door_lines=[],
        wall_lines=list(zip(outline, outline[1:] + outline[:1], strict=True)),
        tags=[(text, point, text[0] == "S") for text, point in places.items()], tag_height_mm=2.65, room=outline)
    assert planned is not None and {"L1", "L2"} <= planned[2].keys()
    assert not {"S1", "S2"} & planned[2].keys()
    # One caption, three searches for each switch among the others and three alone, one for each lamp and one spare round.
    assert calls <= 24
