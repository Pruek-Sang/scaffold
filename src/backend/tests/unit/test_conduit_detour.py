"""The drafted conduit goes under beams and beside pipes, and the frozen record replays the same way."""
from __future__ import annotations

from copy import deepcopy
from itertools import pairwise
from typing import Any

import pytest

from app.services.calculators.branch_route import ceiling_run_levels, measure_branch, verify_branch_routes
from app.services.calculators.conduit_detour import (
    ENVELOPE_MM,
    GAP_MM,
    KEEP_OFF,
    clear_path,
    freeze_obstacles,
    read_obstacles,
)
from app.services.electrical_clearance_review import conduit_meets, meet_summary
from app.services.electrical_route_review import route_holds, route_legs

RUN = 27000
WIDTH = 80000  # The mirrored house of these tests is 8 m wide.
START, END = (10000, 10000, 15000), (70000, 10000, 3000)
AREA = (0, 0, WIDTH, 60000)
BEAM = (39000, 0, 26500, 41000, 60000, 32000)  # Crosses the whole house at the run level.


def _mirror(box: tuple[int, ...]) -> tuple[int, ...]:
    return WIDTH - box[3], box[1], box[2], WIDTH - box[0], box[4], box[5]


def _flip(path: Any) -> list[tuple[int, ...]]:
    return [(WIDTH - x, y, z) for x, y, z in path]


def _gap(path: Any, box: tuple[int, ...]) -> int:
    """The largest axis distance between each leg and the box, at its smallest leg."""
    return min(max(max(box[i] - max(p[i], q[i]), min(p[i], q[i]) - box[i + 3]) for i in range(3))
               for p, q in pairwise(path))


def _length(path: Any) -> int:
    return sum(abs(p[i] - q[i]) for p, q in pairwise(path) for i in range(3))


def test_a_free_path_stays_as_drafted() -> None:
    drafted = clear_path(START, END, RUN, (), AREA)
    assert drafted == ((10000, 10000, 15000), (10000, 10000, 27000), (70000, 10000, 27000), (70000, 10000, 3000))
    above = (39000, 0, RUN + KEEP_OFF, 41000, 60000, 32000)
    assert clear_path(START, END, RUN, (above,), AREA) == drafted
    # One tick lower and the envelope with its gap no longer fits, although the axis itself is clear.
    touched = clear_path(START, END, RUN, ((*above[:2], above[2] - 1, *above[3:]),), AREA)
    assert touched != drafted and _gap(touched, (*above[:2], above[2] - 1, *above[3:])) >= KEEP_OFF


def test_a_beam_is_passed_below_in_both_hands() -> None:
    path = clear_path(START, END, RUN, (BEAM,), AREA)
    assert (path[0], path[-1]) == (START, END) and _gap(path, BEAM) == KEEP_OFF == round((ENVELOPE_MM / 2 + GAP_MM) * 10)
    assert {p[1] for p in path} == {10000} and BEAM[2] - KEEP_OFF in {p[2] for p in path}
    assert _length(path) - _length(clear_path(START, END, RUN, (), AREA)) == 2 * (RUN - BEAM[2] + KEEP_OFF)
    assert all(sum(p[i] != q[i] for i in range(3)) == 1 for p, q in pairwise(path))
    other = clear_path(*_flip((START, END)), RUN, (_mirror(BEAM),), AREA)
    assert list(other) == _flip(path)


def test_a_pipe_is_passed_beside_and_one_that_crosses_higher_is_left() -> None:
    upright = (39800, 9800, 0, 40200, 10200, 32000)
    path = clear_path(START, END, RUN, (upright,), AREA)
    assert _gap(path, upright) >= KEEP_OFF and {p[2] for p in path} == {START[2], RUN, END[2]}
    assert _length(path) == _length(clear_path(START, END, RUN, (), AREA)) + 2 * (200 + KEEP_OFF)
    crossing = (39800, 0, 29000, 40200, 60000, 29400)
    assert clear_path(START, END, RUN, (crossing,), AREA) == clear_path(START, END, RUN, (), AREA)


def test_a_vertical_leg_moves_off_a_beam_over_the_device() -> None:
    over = (68000, 0, 20000, 72000, 60000, 26000)
    path = clear_path(START, END, RUN, (over,), AREA)
    assert _gap(path, over) >= KEEP_OFF and path[-1] == END and path[-2][:2] == END[:2]


def test_an_end_beside_a_pipe_keeps_what_distance_it_has() -> None:
    joined = (69800, 9800, 0, 70200, 10200, 3000)  # The pump connection rises to the terminal itself.
    assert clear_path(START, END, RUN, (joined,), AREA)[-1] == END


def test_no_way_keeps_the_drafted_path_and_never_leaves_the_house() -> None:
    wall = (39000, 0, 0, 41000, 60000, 32000)
    assert clear_path(START, END, RUN, (wall,), AREA) == clear_path(START, END, RUN, (), AREA)
    around = clear_path(START, END, RUN, (wall,), None)
    assert _gap(around, wall) >= KEEP_OFF and any(not 0 <= p[1] <= 60000 for p in around)


FLOORS = [{"id": "a", "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.15},
          {"id": "b", "floor_number": 2, "level_z_m": 3.2, "slab_thickness_m": 0.15}]


def _house(mirrored: bool) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    def x(value: float) -> float:
        return 8.0 - value if mirrored else value

    def device(uid: str, kind: str, circuit: str, floor: str, at: tuple[float, float, float], **extra: Any) -> dict[str, Any]:
        return {"id": uid, "label": uid, "type": kind, "circuit_id": circuit, "floor_id": floor,
                "x_m": x(at[0]), "y_m": at[1], "mounting_height_m": at[2], **extra}

    panel = {"panel_id": "LP-1", "floor_id": "a", "x_m": x(1.0), "y_m": 1.0, "mounting_height_m": 1.5}
    devices = [
        device("SW-1", "switch", "C-01", "a", (6, 1, 1.2), controlled_device_ids=["L-1", "L-2"]),
        device("L-1", "light", "C-01", "a", (6, 3, 2.6)), device("L-2", "light", "C-01", "a", (2, 3, 2.6)),
        device("S-1", "receptacle", "C-02", "a", (7, 1, 0.3)), device("S-2", "receptacle", "C-02", "a", (7, 4, 0.3)),
        device("SW-3", "switch", "C-03", "b", (6, 1, 1.2), controlled_device_ids=["L-3"]),
        device("L-3", "light", "C-03", "b", (6, 3, 2.6)),
    ]
    beam = {"id": "beam-1", "beam_code": "B2-01", "floor_number": 2, "start_x_m": x(4.0), "start_y_m": 0.0,
            "end_x_m": x(4.0), "end_y_m": 6.0, "width_m": 0.2, "depth_m": 0.55, "top_z_m": 3.2}
    geometry = {"design_run_id": "run-1", "floors": FLOORS, "ancillary_geometry": {"beams_v2": [beam]}, "boundaries": [
        {"x_m": a, "y_m": b} for a, b in ((0.0, 0.0), (8.0, 0.0), (8.0, 6.0), (0.0, 6.0))]}
    pipes = [{"id": "CW-1", "system": "supply", "outside_mm": 34.0, "outside_known": True, "site": False,
              "points": [(x(6.5), 1.0, 0.1), (x(6.5), 1.0, 3.1)]}]
    electrical = {"service_panel_placement": panel, "coordination_devices": devices, "branch_route_version": 2,
                  "branch_run_levels": ceiling_run_levels(devices, panel, FLOORS),
                  "circuits": [{"circuit_id": key, "type": kind, "quantity": count, "conductor_count": 3,
                                "conduit_size_mm": 20}
                               for key, kind, count in (("C-01", "lighting", 2), ("C-02", "receptacle", 2),
                                                        ("C-03", "lighting", 1))]}
    return electrical, geometry, pipes


def _route(electrical: dict[str, Any], obstacles: dict[str, Any] | None) -> dict[str, Any]:
    result = deepcopy(electrical)
    levels = {f["id"]: f["level_z_m"] for f in FLOORS}
    if obstacles is not None:
        result["branch_obstacles"] = obstacles
    for circuit in result["circuits"]:
        group = [d for d in result["coordination_devices"] if d["circuit_id"] == circuit["circuit_id"]]
        circuit["branch_route"] = measure_branch(
            circuit, result["service_panel_placement"], group, levels, result["branch_run_levels"], obstacles)
        circuit["route_length_m"] = round(circuit["branch_route"]["longest_m"], 2)
    return result


@pytest.mark.parametrize("mirrored", [False, True], ids=["left", "right"])
def test_the_house_has_no_meeting_after_the_detour(mirrored: bool) -> None:
    electrical, geometry, pipes = _house(mirrored)
    water = {"pipes": pipes, "unchecked": [], "available": True}
    before = _route(electrical, None)
    assert {row["name"] for row in meet_summary(conduit_meets(before, geometry, water))} == {"B2-01", "CW-1"}
    after = _route(electrical, freeze_obstacles(geometry, pipes))
    assert conduit_meets(after, geometry, water) == []
    for old, new in zip(before["circuits"], after["circuits"], strict=True):
        assert old["branch_route"]["terminals"] == new["branch_route"]["terminals"]
        assert all(length >= old["branch_route"]["path_lengths_m"][uid] - 1e-9
                   for uid, length in new["branch_route"]["path_lengths_m"].items())
        # Every table reads the detour: the legs add up to the conduit that is priced.
        assert sum(leg["length_m"] for leg in route_legs(new, after)) == pytest.approx(new["branch_route"]["conduit_m"])
    # The upper storey is reached through the riser at the panel and meets nothing.
    assert before["circuits"][2]["branch_route"]["segments"] == after["circuits"][2]["branch_route"]["segments"]
    assert after["circuits"][1]["branch_route"]["longest_m"] > before["circuits"][1]["branch_route"]["longest_m"]
    assert any("แนวลอดใต้คาน" in text for text in route_holds(after["circuits"], after))
    assert any("จุดที่แนวพบคาน" in text for text in route_holds(before["circuits"], before))


def test_both_hands_measure_the_same_conduit() -> None:
    totals = []
    for mirrored in (False, True):
        electrical, geometry, pipes = _house(mirrored)
        after = _route(electrical, freeze_obstacles(geometry, pipes))
        totals.append([(c["branch_route"]["conduit_m"], c["branch_route"]["wire_m"]) for c in after["circuits"]])
    assert totals[0] == pytest.approx(totals[1])


def test_replay_needs_the_same_structure_and_keeps_earlier_runs() -> None:
    electrical, geometry, pipes = _house(False)
    verify_branch_routes(_route(electrical, None), geometry)
    frozen = freeze_obstacles(geometry, pipes)
    after = _route(electrical, frozen)
    verify_branch_routes(after, geometry)
    moved = deepcopy(geometry)
    moved["ancillary_geometry"]["beams_v2"][0]["depth_m"] = 0.6
    wider = {**geometry, "boundaries": [*geometry["boundaries"], {"x_m": 9.0, "y_m": 0.0}]}
    for stale in (moved, wider):
        with pytest.raises(ValueError, match="Stale structure"):
            verify_branch_routes(after, stale)
    # Without the record, or without a pipe that was stepped around, the drawn route is not reproduced.
    for record in (None, {**frozen, "rows": [row for row in frozen["rows"] if row["kind"] != "pipe"]}):
        with pytest.raises(ValueError, match="stale branch route"):
            verify_branch_routes({**after, "branch_obstacles": record}, geometry)


def test_a_damaged_record_is_refused() -> None:
    _, geometry, pipes = _house(False)
    frozen = freeze_obstacles(geometry, pipes)
    assert read_obstacles(None) == ((), None) and len(read_obstacles(frozen)[0]) == 2
    with pytest.raises(ValueError, match="Unknown conduit obstacle record"):
        read_obstacles({**frozen, "schema": "scaffold.branch_obstacles/0"})
    with pytest.raises(ValueError, match="Invalid conduit obstacle"):
        read_obstacles({**frozen, "rows": [{**frozen["rows"][0], "box": [0, 0, 0, 0, 1, 1]}]})
