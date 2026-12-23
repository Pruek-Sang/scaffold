"""Adversarial receipts for the independent column and BBS readback."""
import uuid

import pytest

from tests.helpers.column_readback import _check_member, _lineage, _stock


def _bars():
    stock = [
        dict(no=index, element=f"{label} Column Main (DB12)", size_mm=12, grade="SD40", length_m=3.8,
             qty=4, weight_kg=13.51, member_id=label, category="column")
        for index, label in enumerate(("C-A1", "C-A1-F2"), 1)
    ]
    # Same price code as the two column marks but not part of either member.
    stock.append(dict(no=3, element="F1 Footing Bottom X (DB12)", size_mm=12, grade="SD40", length_m=1.5,
                      qty=11, weight_kg=14.67, member_id="F1", category="footing"))
    schedule = [tuple(r[k] for k in ("no", "element", "size_mm", "length_m", "qty", "weight_kg", "grade"))
                for r in stock]
    boq = [(7, "DB12", "civil", "rebar_deformed", 41.69, "kg", None, "รอราคา", "UNPRICED", "", "boq.civil_v2.rebar.SD40.12")]
    return schedule, boq, {"rebar_rows": stock, "summary": {"total_rebar_kg": 41.69}}


def test_members_share_one_boq_line_but_keep_their_own_marks():
    schedule, boq, takeoff = _bars()
    marks, totals = _stock(reversed(schedule), boq, takeoff)
    assert list(marks) == ["C-A1", "C-A1-F2"]
    assert marks["C-A1-F2"][0]["mark"] == 2
    assert totals[marks["C-A1"][0]["boq_ref"]] == {"item": 7, "net_kg": 41.69, "price_status": "UNPRICED"}


@pytest.mark.parametrize("fault", ["swap", "duplicate_boq", "missing_mark", "changed_size", "wrong_mass"])
def test_duplicate_prices_and_equal_total_substitutions_are_rejected(fault):
    schedule, boq, takeoff = _bars()
    if fault == "swap":
        schedule[0], schedule[1] = (1, *schedule[1][1:]), (2, *schedule[0][1:])
    if fault == "duplicate_boq":
        boq.extend(boq[:1])
    if fault == "missing_mark":
        schedule.pop()
    if fault == "changed_size":
        schedule[0] = (*schedule[0][:2], 16, *schedule[0][3:])
    if fault == "wrong_mass":
        for i, weight in enumerate((13.50, 13.52)):
            schedule[i] = (*schedule[i][:5], weight, schedule[i][6])
            takeoff["rebar_rows"][i]["weight_kg"] = weight
    with pytest.raises(AssertionError):
        _stock(schedule, boq, takeoff)


@pytest.mark.parametrize("target", ["run", "spec", "guid", "cad_floor", "ifc_xyz", "grid"])
def test_column_id_cannot_cross_a_run_floor_or_position(target):
    lineage = {"design_run_id": str(uuid.uuid4()), "spec_id": str(uuid.uuid4())}
    if target in {"run", "spec"}:
        key = "design_run_id" if target == "run" else "spec_id"
        with pytest.raises(AssertionError):
            _lineage({**lineage, key: str(uuid.uuid4())}, lineage)
        return
    column = dict(id="member", column_label="C-A1", properties={"grid_ref": "A-1"}, floor_number=1,
                  x_m=2., y_m=3., z_bottom_m=.5, section_width_m=.2, section_depth_m=.2, height_m=3.2)
    cad = dict(column_id="member", label="C-A1", floor_number=1, grid_ref="A-1",
               x_mm=2000, y_mm=3000, section_width_mm=200, section_depth_mm=200)
    run = lineage["design_run_id"]
    product = dict(identity=uuid.uuid5(uuid.UUID(run), "col:member").int, grid="A-1",
                   xyz=[2., 3., .5], dimensions=(.2, .2, 3.2))
    _check_member(column, cad, product, run)
    if target == "guid":
        product["identity"] = uuid.uuid5(uuid.uuid4(), "col:member").int
    if target == "cad_floor":
        cad["floor_number"] = 2
    if target == "ifc_xyz":
        product["xyz"][0] += .1
    if target == "grid":
        cad["grid_ref"] = "A-2"
    with pytest.raises(AssertionError):
        _check_member(column, cad, product, run)
