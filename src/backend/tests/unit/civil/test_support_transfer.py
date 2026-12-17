"""RF05.01 — independent checks of projected strip attribution and evidence."""
from __future__ import annotations

from typing import Any

import pytest

from app.services.calculators.civil_v2.support_transfer import (
    edge_shares,
    projected_spans,
    shared_wall_review,
    transfer_wall_strips,
)


def span(name: str, x1: float, x2: float, y: float = 0.0) -> dict[str, Any]:
    return {
        "id": name, "axis": "X", "start_x_m": x1, "end_x_m": x2,
        "start_y_m": y, "end_y_m": y, "wall_dead_kn": 0.0, "wall_ids": [],
    }


@pytest.mark.parametrize("mirror", [False, True])
def test_partial_face_opening_union_and_head_band(mirror):
    def x(a):
        return 6 - a if mirror else a

    walls = [
        dict(span("u", x(0), x(4)), room_id="a", floor_id="f", is_structural=False,
             thickness_m=.15, height_m=2.8),
        dict(span("v", x(5), x(1)), room_id="b", floor_id="f", is_structural=False,
             thickness_m=.15, height_m=2.85),
    ]
    review = transfer_wall_strips(walls, [], 20, panel_ids={"a", "b"})
    source = {
        "walls": walls, "floors": [{"floor_number": 1, "id": "f"}],
        "openings": [
            dict(id="d1", wall_segment_id="u", position_along_wall_m=.5, width_m=1.5,
                 sill_height_m=0, height_m=2),
            dict(id="d2", wall_segment_id="v", position_along_wall_m=3, width_m=1,
                 sill_height_m=0, height_m=2),
        ],
    }
    row, = shared_wall_review(source, {"1": review})
    assert row["reason"] == "missing_upper_plate" and row["status"] == "NEEDS_EVIDENCE"
    assert row["opening_ids"] == ["d1", "d2"]
    assert row["opening_union_m2"] == 2 and row["common_net_face_m2"] == pytest.approx(3 * 2.8 - 2)
    assert row["disputed_weight_kn"] == pytest.approx(3 * .15 * .05 * 20)
    assert row["gravity_adjustment_kn"] == 0
    source["openings"][0]["height_m"] = 3
    with pytest.raises(ValueError, match="Invalid opening"):
        shared_wall_review(source, {"1": review})
    source["walls"][0]["floor_id"] = "other"
    with pytest.raises(ValueError, match="different floor"):
        shared_wall_review(source, {"1": review})


@pytest.mark.parametrize("mirror", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_span_shares_are_invariant_to_hand_direction_and_order(mirror: bool, reverse: bool) -> None:
    def x(v: float) -> float:
        return 8 - v if mirror else v

    beams = [span("a", x(0), x(3)), span("b", x(8), x(3)), span("remote", x(8), x(0), 3)]
    if reverse:
        beams.reverse()
    lo, hi = sorted([x(2), x(6)])
    parts, gap = edge_shares(beams, "X", lo, hi, 0.1, 0.4)
    assert gap == 0
    assert {b["id"]: w for b, w in parts} == pytest.approx({"a": 0.1, "b": 0.3})
    assert sum(w for _, w in parts) == pytest.approx(0.4)


def test_gap_and_tie_do_not_create_fictitious_members() -> None:
    beams = [span("a", 0, 2, -1), span("b", 0, 2, 1), span("c", 3, 5)]
    parts, gap = projected_spans(beams, "X", 0, 4, 0)
    assert gap == 1
    assert {b["id"]: w for b, w in parts} == pytest.approx({"a": 1, "b": 1, "c": 1})
    assert edge_shares(beams, "Y", 1, 4, 0, 0) == ([], 0)
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
        edge_shares(beams, "X", 5, 6, 0, 0.5)


def test_shared_wall_over_two_spans_is_counted_once() -> None:
    beams = [span("a", 0, 2), span("b", 6, 2)]
    walls = [span("whole", 0, 6), span("partial", 5, 1)]
    for w in walls:
        w.update(height_m=2.5, thickness_m=0.1)
    audit = transfer_wall_strips(walls, beams, 20, panel_ids=set())
    assert audit["gross_face_kn"] == pytest.approx(50)
    assert audit["coincident_removed_kn"] == pytest.approx(20)
    assert audit["applied_kn"] == pytest.approx(30)
    assert [b["wall_dead_kn"] for b in beams] == pytest.approx([10, 20])
    assert all(b["wall_ids"] == ["partial", "whole"] for b in beams)
    assert audit["unassigned_kn"] == 0 and audit["status"] == "PRELIMINARY"


def test_pending_strips_never_hide_missing_support_or_use_crossing_beam() -> None:
    beams = [span("near", 0, 2), dict(span("crossing", 2, 2), axis="Y", end_y_m=5)]
    faces = [dict(span("one", 0, 4), room_id="r1"), dict(span("two", 4, 0), room_id="r2")]
    for w in faces:
        w.update(height_m=2.5, thickness_m=0.1)
    faces[1]["height_m"] = 3
    audit = transfer_wall_strips(faces, beams, 20, panel_ids={"r1", "r2"})
    assert audit["status"] == "NEEDS_EVIDENCE"
    assert audit["unconfirmed_wall_ids"] == audit["section_conflict_ids"] == ["one", "two"]
    assert audit["review_wall_ids"] == ["one", "two"]
    direct, gap = audit["strips"]
    assert (direct["start_m"], direct["end_m"], direct["beam_ids"]) == (0, 2, ["near"])
    assert direct["per_beam_kn"] == pytest.approx(12)
    assert (gap["start_m"], gap["end_m"], gap["room_ids"]) == (2, 4, ["r1", "r2"])
    assert gap["per_room_kn"] == pytest.approx(6)
    assert beams[1]["wall_dead_kn"] == 0
    assert audit["pending_support_by_room_kn"] == pytest.approx({"r1": 6, "r2": 6})
    assert audit["unassigned_kn"] == 0
    assert audit["applied_kn"] == pytest.approx(12)
    assert audit["gross_face_kn"] - audit["coincident_removed_kn"] == pytest.approx(24)
    unsupported = transfer_wall_strips(faces, [], 20, panel_ids=set())
    assert unsupported["unassigned_kn"] == pytest.approx(24)
    assert unsupported["applied_kn"] == unsupported["preliminary_panel_allowance_kn"] == 0


@pytest.mark.parametrize("mirror", [False, True])
def test_wall_trace_retains_partial_height_conflict_and_shares_ties_once(mirror: bool) -> None:
    def x(station: float) -> float:
        return 6 - station if mirror else station

    walls = [
        dict(span("preserved", x(0), x(6)), thickness_m=0.15, height_m=2.80),
        dict(span("under_slab", x(4), x(2)), thickness_m=0.15, height_m=2.85),
    ]
    beams = [span("b", x(0), x(6), -0.2), span("a", x(6), x(0), 0.2)]
    result = transfer_wall_strips(walls, beams, 18, panel_ids=set())
    assert result["status"] == "NEEDS_EVIDENCE"
    assert result["unconfirmed_wall_ids"] == []
    assert result["review_wall_ids"] == ["preserved", "under_slab"]
    assert result["sections_by_wall_id"]["preserved"]["height_m"] == 2.8
    conflict, = [row for row in result["strips"] if row["section_conflict"]]
    assert (conflict["start_m"], conflict["end_m"]) == (2, 4)
    assert conflict["beam_ids"] == ["a", "b"]
    assert conflict["per_beam_kn"] == pytest.approx(0.15 * 2.85 * 18)
    expected = 0.15 * (4 * 2.80 + 2 * 2.85) * 18
    assert sum(row["load_kn"] for row in result["strips"]) == pytest.approx(expected)
    assert [b["wall_dead_kn"] for b in beams] == pytest.approx([expected / 2] * 2)


def test_equal_weight_does_not_prove_matching_dimensions_or_verified_input() -> None:
    faces = [
        dict(span("a", 0, 2), height_m=3, thickness_m=0.10),
        dict(span("b", 0, 2), height_m=2, thickness_m=0.15),
    ]
    result = transfer_wall_strips(faces, [span("near", 0, 2)], 20, panel_ids=set())
    assert result["section_conflict_ids"] == ["a", "b"]
    assert result["applied_kn"] == pytest.approx(12)
    assumed = transfer_wall_strips([span("c", 0, 1)], [span("s", 0, 2)], 20, panel_ids=set())
    assert assumed["sections_by_wall_id"]["c"]["assumed_fields"] == ["thickness_m", "height_m"]
    assert assumed["status"] == "NEEDS_EVIDENCE"
    with pytest.raises(ValueError, match="distinct source IDs"):
        transfer_wall_strips([faces[0], faces[0]], [], 20, panel_ids=set())
    with pytest.raises(ValueError, match="Non-finite"):
        transfer_wall_strips([dict(faces[0], height_m=float("nan"))], [], 20, panel_ids=set())
