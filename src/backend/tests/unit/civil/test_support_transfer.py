"""RF05.01 — independent checks of projected strip attribution and evidence."""
from __future__ import annotations

from typing import Any

import pytest

from app.services.calculators.civil_v2.support_transfer import (
    edge_shares,
    projected_spans,
    transfer_wall_strips,
)


def span(name: str, x1: float, x2: float, y: float = 0.0) -> dict[str, Any]:
    return {
        "id": name, "axis": "X", "start_x_m": x1, "end_x_m": x2,
        "start_y_m": y, "end_y_m": y, "wall_dead_kn": 0.0, "wall_ids": [],
    }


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
    assert beams[1]["wall_dead_kn"] == 0
    assert audit["pending_support_by_room_kn"] == pytest.approx({"r1": 6, "r2": 6})
    assert audit["unassigned_kn"] == 0
    assert audit["applied_kn"] == pytest.approx(12)
    assert audit["gross_face_kn"] - audit["coincident_removed_kn"] == pytest.approx(24)
    unsupported = transfer_wall_strips(faces, [], 20, panel_ids=set())
    assert unsupported["unassigned_kn"] == pytest.approx(24)
    assert unsupported["applied_kn"] == unsupported["preliminary_panel_allowance_kn"] == 0
