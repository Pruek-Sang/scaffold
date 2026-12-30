"""The drafted conduit goes under beams and beside pipes, and the frozen record replays the same way."""
from __future__ import annotations

import uuid
from collections.abc import Iterable
from copy import deepcopy
from itertools import pairwise
from typing import Any

import pytest
from shapely.geometry import Polygon

from app.services.calculators.branch_route import _boards, ceiling_run_levels, measure_branch, verify_branch_routes
from app.services.calculators.clearance_geometry import BEAM_LINING_GAP_MM, beam_drop_rows
from app.services.calculators.conduit_detour import (
    ENVELOPE_MM,
    FIRST_SCHEMA,
    GAP_MM,
    KEEP_OFF,
    RADIUS,
    SECOND_SCHEMA,
    THIRD_SCHEMA,
    ceiling_rows,
    clear_path,
    freeze_obstacles,
    open_air_rows,
    read_obstacles,
    read_open_air,
    read_rooms,
    shown,
)
from app.services.calculators.roof_beam_boxes import roof_beam_bodies
from app.services.electrical_clearance_review import (
    conduit_meets,
    conduits_below_ceiling,
    conduits_in_open_air,
    meet_counts,
    meet_summary,
    open_air_note,
)
from app.services.electrical_route_review import route_holds, route_legs

SPEC = "10000000-0000-0000-0000-000000000099"
RUN = 27000
WIDTH = 80000  # The mirrored house of these tests is 8 m wide.
START, END = (10000, 10000, 15000), (70000, 10000, 3000)
AREA = (0, 0, WIDTH, 60000)
BEAM = (39000, 0, 26500, 41000, 60000, 32000)  # Crosses the whole house at the run level.


def _mirror(box: tuple[int, ...]) -> tuple[int, ...]:
    return WIDTH - box[3], box[1], box[2], WIDTH - box[0], box[4], box[5]


def _flip(path: Any) -> list[tuple[int, ...]]:
    return [(WIDTH - x, y, z) for x, y, z in path]


def _gap(path: Iterable[tuple[int, ...]], box: tuple[int, ...]) -> int:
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


# Two beams side by side. The second is 100 mm deeper, so its ceiling strip is 100 mm lower than the first.
SHALLOW = (39000, 0, 26500, 41000, 60000, 32000)
DEEP = (41480, 0, 25500, 43480, 60000, 32000)
BOARD = 90
STEP = [(0, 38510, 26600), (38510, 40990, 26010), (40990, 43970, 25010), (43970, WIDTH, 26600)]


def _open_rooms(mirrored: bool = False) -> tuple[tuple[int, ...], ...]:
    rows = [{"id": str(i), "board_mm": BOARD / 10, "box": [
        WIDTH - x1 if mirrored else x0, 0, 0, WIDTH - x0 if mirrored else x1, 60000, z + BOARD]}
        for i, (x0, x1, z) in enumerate(STEP)]
    return read_rooms({"ceilings": rows})


def _seen(path: Any, rooms: Any) -> list[Any]:
    return [(p, q) for p, q in pairwise(path) if any(shown(p, q, room) for room in rooms)]


def test_a_conduit_follows_each_step_of_the_ceiling_in_both_hands() -> None:
    rooms, beams = _open_rooms(), (SHALLOW, DEEP)
    straight = clear_path(START, END, RUN, beams, AREA)
    # Without the ceilings one low piece serves both beams and hangs under the strip of the shallow one.
    assert _seen(straight, rooms) and {p[2] for p in straight} == {START[2], RUN, DEEP[2] - KEEP_OFF, END[2]}
    path = clear_path(START, END, RUN, beams, AREA, rooms)
    assert _seen(path, rooms) == [] and (path[0], path[-1]) == (START, END)
    assert all(_gap(path, beam) >= KEEP_OFF for beam in beams)
    assert {p[2] for p in path} == {START[2], RUN, SHALLOW[2] - KEEP_OFF, DEEP[2] - KEEP_OFF, END[2]}
    # The outside of the envelope lies on the board, never in it.
    for p, q in pairwise(path):
        for x0, x1, ceiling in STEP:
            if p[2] == q[2] and min(p[0], q[0]) < x1 and max(p[0], q[0]) > x0:
                assert p[2] - RADIUS >= ceiling + BOARD
    other = clear_path(*_flip((START, END)), RUN, tuple(map(_mirror, beams)), AREA, _open_rooms(True))
    assert list(other) == _flip(path)


def test_a_covered_path_is_not_changed_by_the_ceilings() -> None:
    assert clear_path(START, END, RUN, (), AREA, _open_rooms()) == clear_path(START, END, RUN, (), AREA)


def test_a_pipe_over_the_device_leaves_a_short_piece_in_the_room() -> None:
    pipe = (60000, 9800, 20000, 75000, 10200, 20400)
    rooms = _open_rooms()
    path = clear_path(START, END, RUN, (pipe,), AREA, rooms)
    assert _gap(path, pipe) >= KEEP_OFF and path[-1] == END
    piece, = _seen(path, rooms)
    assert abs(piece[0][1] - piece[1][1]) == 200 + KEEP_OFF and piece[0][2] < pipe[2]


def _room_with_strips(mirrored: bool) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    def x(value: float) -> float:
        return 8.0 - value if mirrored else value

    spec, floor, room, finish = (str(uuid.UUID(int=n)) for n in (1, 2, 3, 4))
    beams = [{"id": str(uuid.UUID(int=10 + n)), "beam_code": f"B2-{n:02d}", "width_m": 0.2, "depth_m": depth, "top_z_m": 3.7,
              "start_x_m": x(a[0]), "start_y_m": a[1], "end_x_m": x(b[0]), "end_y_m": b[1]}
             for n, (a, b, depth) in enumerate((((0, 3), (8, 3), 0.55), ((0, 0), (0, 6), 0.65)), start=1)]
    corners = [(x(a), b) for a, b in ((0.0, 0.0), (8.0, 0.0), (8.0, 6.0), (0.0, 6.0))]
    geometry = {"spec_id": spec, "design_run_id": str(uuid.UUID(int=5)),
                "floors": [{"id": floor, "floor_number": 1, "level_z_m": 0.5}],
                "rooms": [{"id": room, "floor_id": floor, "name": "Living Room"}],
                "boundaries": [{"room_id": room, "floor_id": floor, "vertex_order": i, "x_m": a, "y_m": b}
                               for i, (a, b) in enumerate(corners)]}
    drops = beam_drop_rows(Polygon([(a * 1000, b * 1000) for a, b in corners]), beams, spec_id=spec, room_id=room,
                           floor_z_mm=500.0, ceiling_mm=2700.0, board_mm=9.0)
    finishes = [{"schema": "scaffold.ceiling_finish/1", "pattern": {"kind": "plain"}, "room_id": room, "floor_id": floor,
                 "finish_id": finish, "material_ref": "ARCH-CEIL-GYP9", "source_status": "derived_preliminary",
                 "source_ref": {"source_id": spec, "source_path": "architecture.ceiling_finishes[0]"},
                 "height_above_floor_mm": 2700.0, "beam_drops": drops}]
    return geometry, finishes, [{"finish_id": finish, "catalog_source": {"board_thickness_mm": 9}}]


@pytest.mark.parametrize("mirrored", [False, True], ids=["left", "right"])
def test_the_frozen_ceilings_cover_the_room_once_at_the_final_levels(mirrored: bool) -> None:
    geometry, finishes, parameters = _room_with_strips(mirrored)
    rows = ceiling_rows(geometry, finishes, parameters)
    boxes = [row["box"] for row in rows]
    assert sum((b[3] - b[0]) * (b[4] - b[1]) for b in boxes) == 80000 * 60000
    assert not any(all(a[i] < b[i + 3] and b[i] < a[i + 3] for i in (0, 1)) for a, b in pairwise(sorted(boxes)))
    top = {row["beam_id"]: row["box"][5] for row in rows}
    lining = round(BEAM_LINING_GAP_MM * 10)
    assert top == {None: 32090, str(uuid.UUID(int=11)): 31500 - lining, str(uuid.UUID(int=12)): 30500 - lining}
    assert {b[2] for b in boxes} == {5000}
    assert BEAM_LINING_GAP_MM == ENVELOPE_MM + GAP_MM  # One conduit fits between a beam and its board.
    frozen = freeze_obstacles(geometry, [], finishes, parameters)
    assert frozen["ceilings"] == rows and frozen["rooms_without_ceiling_rows"] == []
    # The two parts of one cut ceiling can change numbers between library versions. A moved board is another ceiling.
    parts = [row["id"] for row in rows if row["beam_id"] is None]
    assert len(set(parts)) == 2
    renamed = dict(zip(parts, reversed(parts), strict=True))
    assert _boards([{**row, "id": renamed.get(row["id"], row["id"])} for row in reversed(rows)]) == _boards(rows)
    for change in ({"id": "other"}, {"box": [*boxes[0][:5], boxes[0][5] - 1]}, {"room_id": "other"}):
        assert _boards([{**rows[0], **change}, *rows[1:]]) != _boards(rows)
    # A board of unknown thickness is named and never guessed.
    unknown = freeze_obstacles(geometry, [], finishes, [])
    assert unknown["ceilings"] == [] and unknown["rooms_without_ceiling_rows"] == [finishes[0]["room_id"]]


FLOORS: list[dict[str, Any]] = [{"id": "a", "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.15},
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


def _terrace(mirrored: bool) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """The upper light stands behind a terrace that the drafted line crosses."""
    electrical, geometry, pipes = _house(mirrored)
    switch, = [d for d in electrical["coordination_devices"] if d["id"] == "SW-3"]
    switch["y_m"] = 4.0
    corners = {"room-a": ("a", "living", (0, 0, 8, 6)), "terrace": ("b", "terrace", (3, 0, 8, 2.5)),
               "hall": ("b", "hallway", (0, 0, 3, 2.5)), "bed": ("b", "bedroom", (0, 2.5, 8, 6))}
    rooms, boundaries = [], []
    for key, (floor, kind, (x0, y0, x1, y1)) in corners.items():
        rooms.append({"id": key, "name": key, "floor_id": floor, "room_type": kind})
        for order, (x, y) in enumerate(((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
            boundaries.append({"room_id": key, "vertex_order": order, "x_m": 8.0 - x if mirrored else float(x), "y_m": float(y)})
    return electrical, {**geometry, "rooms": rooms, "boundaries": boundaries}, pipes


@pytest.mark.parametrize("mirrored", [False, True], ids=["left", "right"])
def test_a_conduit_goes_around_a_terrace_without_a_roof(mirrored: bool) -> None:
    electrical, geometry, pipes = _terrace(mirrored)
    frozen = freeze_obstacles(geometry, pipes)
    second = {**{k: v for k, v in frozen.items() if k != "open_air"}, "schema": SECOND_SCHEMA}
    before, after = _route(electrical, second), _route(electrical, frozen)
    crossed, = conduits_in_open_air(before, geometry)
    assert (crossed["circuit_id"], crossed["room_id"], crossed["length_mm"]) == ("C-03", "terrace", 4500.0)
    assert "C-03" in open_air_note(before, geometry)[0]
    assert conduits_in_open_air(after, geometry) == [] and open_air_note(after, geometry) == []
    # The way through the house is as long as the drafted one, and other circuits keep theirs.
    assert before["circuits"][2]["branch_route"]["path_lengths_m"] == after["circuits"][2]["branch_route"]["path_lengths_m"]
    assert [c["branch_route"] for c in before["circuits"][:2]] == [c["branch_route"] for c in after["circuits"][:2]]
    for run in (before, after):
        verify_branch_routes(run, geometry)
    # A roof over the terrace covers the conduits, so nothing has to move.
    face = [[-500, -500, 6500], [8500, -500, 6500], [8500, 6500, 6500], [-500, 6500, 6500]]
    roofed = deepcopy(geometry)
    roofed["ancillary_geometry"]["roof_planes"] = [{"properties": {"solved_geometry": {"faces": [{"vertices_mm": face}]}}}]
    assert open_air_rows(roofed) == [] and conduits_in_open_air(before, roofed) == []
    # Such a roof also brings its own beams, so the frozen run levels are the first record that no longer fits.
    roofed["spec_id"] = SPEC
    with pytest.raises(ValueError, match="Stale conduit run levels"):
        verify_branch_routes(after, roofed)


def test_a_light_on_the_terrace_still_gets_its_conduit() -> None:
    electrical, geometry, pipes = _terrace(False)
    lamp, = [d for d in electrical["coordination_devices"] if d["id"] == "L-3"]
    lamp["y_m"] = 2.0
    row, = conduits_in_open_air(_route(electrical, freeze_obstacles(geometry, pipes)), geometry)
    assert row["length_mm"] == 500.0  # Straight in from the wall beside the lamp.


@pytest.mark.parametrize("mirrored", [False, True], ids=["left", "right"])
def test_the_last_storey_runs_over_the_beams_under_the_roof(mirrored: bool) -> None:
    electrical, geometry, pipes = _house(mirrored)
    water = {"pipes": pipes, "unchecked": [], "available": True}
    # The ring beam over B2-01 stands at 6.0 m, where the run over the lamps would cross it.
    face = [[-500, -500, 6000], [8500, -500, 6000], [8500, 6500, 6000], [-500, 6500, 6000]]
    geometry["spec_id"] = SPEC
    geometry["ancillary_geometry"]["roof_planes"] = [{"properties": {"solved_geometry": {"faces": [{"vertices_mm": face}]}}}]
    beam, = roof_beam_bodies(geometry)
    frozen = freeze_obstacles(geometry, pipes)
    assert [r["id"] for r in frozen["rows"] if r["kind"] == "roof_beam"] == [beam["id"]]

    # A Run frozen before this rule keeps its level and its route, and the review names the beam.
    earlier = {**frozen, "schema": THIRD_SCHEMA, "rows": [r for r in frozen["rows"] if r["kind"] != "roof_beam"]}
    before = _route(electrical, earlier)
    verify_branch_routes(before, geometry)
    meets = conduit_meets(before, geometry, water)
    assert {(row["other_id"], row["roof"]) for row in meets if row["kind"] == "beam"} == {(beam["id"], True)}
    assert meet_counts(meets) == {
        "conduit_floor_beam_meets": 0, "conduit_roof_beam_meets": 1, "conduit_pipe_meets": 0}

    levels = ceiling_run_levels(electrical["coordination_devices"], electrical["service_panel_placement"], FLOORS, [beam])
    assert levels["a"] == electrical["branch_run_levels"]["a"]
    # The communication conduits lie 50 mm lower and still clear the beam.
    assert 3.2 + levels["b"] - 0.05 - KEEP_OFF / 10000 >= beam["top_z_m"] - 1e-9
    after = _route({**electrical, "branch_run_levels": levels}, frozen)
    verify_branch_routes(after, geometry)
    assert conduit_meets(after, geometry, water) == []

    # X2 must inspect the same per-circuit paths as E4, including older runs with a real collision.
    from types import SimpleNamespace

    from app.services.calculators.engineering_adjudication_register import _check_ref17_33

    def report(elec, model=geometry):
        return _check_ref17_33(SimpleNamespace(
            calc_results={"electrical": elec}, spec_json={"architecture_geometry": model}))

    collision = report(before)
    assert collision["outcome"] == "FAIL" and "RB 1" in collision["val_a"]
    clear = report(after)
    assert clear["outcome"] == "PASS" and "RB 0" in clear["val_a"]
    assert report({"branch_routes": True})["outcome"] == "NOT_CHECKED"
    assert report(after, {})["outcome"] == "NOT_CHECKED"


def test_a_damaged_record_is_refused() -> None:
    _, geometry, pipes = _house(False)
    frozen = freeze_obstacles(geometry, pipes)
    assert read_obstacles(None) == ((), None) and len(read_obstacles(frozen)[0]) == 2
    with pytest.raises(ValueError, match="Unknown conduit obstacle record"):
        read_obstacles({**frozen, "schema": "scaffold.branch_obstacles/0"})
    with pytest.raises(ValueError, match="Invalid conduit obstacle"):
        read_obstacles({**frozen, "rows": [{**frozen["rows"][0], "box": [0, 0, 0, 0, 1, 1]}]})


def test_ceilings_belong_to_the_run_and_earlier_records_keep_their_routes() -> None:
    electrical, geometry, pipes = _house(False)
    frozen = freeze_obstacles(geometry, pipes)
    earlier = {k: v for k, v in frozen.items() if k not in ("ceilings", "open_air", "rooms_without_ceiling_rows")}
    earlier["schema"] = FIRST_SCHEMA
    old, new = _route(electrical, earlier), _route(electrical, frozen)
    assert [c["branch_route"] for c in old["circuits"]] == [c["branch_route"] for c in new["circuits"]]
    for run in (old, new):
        verify_branch_routes(run, geometry, {})
    assert conduits_below_ceiling(old, geometry) is None and conduits_below_ceiling(new, geometry) == []
    row = {"id": "x", "room_id": "r", "beam_id": None, "board_mm": 9, "box": [0, 0, 0, 80000, 60000, 26590]}
    with pytest.raises(ValueError, match="Stale ceilings"):
        verify_branch_routes(_route(electrical, {**frozen, "ceilings": [row]}), geometry, {})
    with pytest.raises(ValueError, match="Invalid ceiling"):
        read_rooms({"ceilings": [{**row, "box": [0, 0, 0, 0, 1, 1]}]})
    with pytest.raises(ValueError, match="Invalid open room"):
        read_open_air({"open_air": [{"id": "x", "room_id": "r", "box": [0, 0, 0, 0, 1, 1]}]})
    # Either schema with the wrong content is refused.
    for damaged in ({**frozen, "schema": FIRST_SCHEMA}, {**frozen, "schema": SECOND_SCHEMA},
                    {**earlier, "schema": frozen["schema"]}):
        with pytest.raises(ValueError, match="Unknown conduit obstacle record"):
            read_obstacles(damaged)
