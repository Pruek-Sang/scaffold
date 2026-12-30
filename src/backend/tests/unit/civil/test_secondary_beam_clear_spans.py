"""REF09. C4 measures the bearing faces without revising frozen bars or design lengths."""
from __future__ import annotations

from copy import deepcopy

import pytest

from app.services.generators.structural_steel_sheets import _between_beam_faces, beam_lines


def _frame(left=0.25, right=0.20):
    a = dict(id="a", beam_code="B2-07", axis="Y", floor_number=2, start_x_m=2.075, end_x_m=2.075,
             start_y_m=3.075, end_y_m=8.875, width_m=left, clear_length_m=5.575)
    b = dict(a, id="b", beam_code="B2-09", start_x_m=6.625, end_x_m=6.625, width_m=right, clear_length_m=5.425)
    part = dict(id="c", beam_code="B2-S1", axis="X", floor_number=2, start_x_m=2.075, end_x_m=6.625,
                start_y_m=7.315, end_y_m=7.315, width_m=0.25, clear_length_m=4.350,
                supports=[{"kind": "beam", "beam_id": i} for i in ("a", "b")])
    return {x["id"]: dict(x, depth_m=0.5, top_z_m=3.0, support_stack_ids=[]) for x in (a, b, part)}


@pytest.mark.parametrize(("left", "right", "expected"), [
    (0.25, 0.20, 4.325), (0.20, 0.20, 4.350), (0.30, 0.40, 4.200), (0.15, 0.15, 4.400),
])
def test_secondary_spans_use_final_support_widths_without_revising_bbs(left, right, expected):
    members = _frame(left, right)
    geometry = {"ancillary_geometry": {"beams_v2": list(members.values()), "columns_v2": []}}
    rows = [{"member_id": b["beam_code"], "element": kind, "length_m": 5.184}
            for b in members.values() for kind in ("Beam Main", "Beam Stirrup")]
    bundle = {"beam_designs": [], "rebar_takeoff": {"rebar_rows": rows}}
    original = deepcopy((geometry, bundle))
    spans = {s["code"]: s for line in beam_lines(geometry, bundle) for s in line["spans"]}
    part = spans["B2-S1"]
    assert part["clear_m"] == expected
    assert part.get("recorded_clear_m") == (4.350 if expected != 4.350 else None)
    assert part["main"]["length_m"] == 5.184
    assert (geometry, bundle) == original


def test_vertical_reversed_and_incomplete_supports():
    members = _frame()
    for row in members.values():
        row["axis"] = "X" if row["axis"] == "Y" else "Y"
        for end in ("start", "end"):
            x, y = end + "_x_m", end + "_y_m"
            row[x], row[y] = row[y], row[x]
    part = members["c"]
    part["start_y_m"], part["end_y_m"] = part["end_y_m"], part["start_y_m"]
    part["supports"].reverse()
    assert _between_beam_faces(part, members) == 4.325
    for patch in ({"floor_number": 1}, {"axis": "Y"}, {"width_m": None}, {"width_m": -1},
                  {"end_x_m": 6}, {"start_y_m": 2.2}):
        assert _between_beam_faces(part, {**members, "a": {**members["a"], **patch}}) is None
    assert _between_beam_faces(part, {}) is None
    assert _between_beam_faces(dict(part, supports=[{"kind": "post"}] * 2), members) is None
