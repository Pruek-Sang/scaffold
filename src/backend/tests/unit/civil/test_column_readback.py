"""Adversarial receipts for the independent column and BBS readback."""
import uuid

import pytest

from tests.helpers.column_readback import _check_member, _cuts, _lineage, _stack_receipts, _stock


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


@pytest.mark.parametrize("target", ["run", "spec", "guid", "viewer_floor", "ifc_xyz", "grid"])
def test_column_id_cannot_cross_a_run_floor_or_position(target):
    lineage = {"design_run_id": str(uuid.uuid4()), "spec_id": str(uuid.uuid4())}
    if target in {"run", "spec"}:
        key = "design_run_id" if target == "run" else "spec_id"
        with pytest.raises(AssertionError):
            _lineage({**lineage, key: str(uuid.uuid4())}, lineage)
        return
    column = dict(id="member", column_label="C-A1", properties={"grid_ref": "A-1"}, floor_number=1, floor_id="f1",
                  x_m=2., y_m=3., z_bottom_m=.5, section_width_m=.2, section_depth_m=.2, height_m=3.2)
    axes = {"X": {"A": 2.}, "Y": {"1": 3.}}
    storey = dict(id="f1", floor_number=1, elevation_m=.5)
    run = lineage["design_run_id"]
    product = dict(identity=uuid.uuid5(uuid.UUID(run), "col:member").int, grid="A-1",
                   xyz=[2., 3., .5], dimensions=(.2, .2, 3.2))
    _check_member(column, axes, storey, product, run)
    if target == "guid":
        product["identity"] = uuid.uuid5(uuid.uuid4(), "col:member").int
    if target == "viewer_floor":
        storey["floor_number"] = 2
    if target == "ifc_xyz":
        product["xyz"][0] += .1
    if target == "grid":
        axes["Y"]["1"] += 1
    with pytest.raises(AssertionError):
        _check_member(column, axes, storey, product, run)


@pytest.mark.parametrize("fault", ["same_role", "swap_cuts", "tie_count", "tie_grade", "main_diameter", "stub", "failed", "size",
                                   "tie_spacing"])
def test_column_takeoff_roles_are_not_interchangeable(fault):
    main = dict(role="Main", mark=3, qty=4, diameter_mm=12, grade="SD40", length_m=.8)
    tie = dict(role="Tie", mark=4, qty=6, diameter_mm=9, grade="SR24", length_m=.63)
    materials = dict(main_rebar_grade="SD40", tie_rebar_grade="SR24", fc_mpa=23.5, fy_main_mpa=390)
    design = dict(bar_count=4, bar_diameter_mm=12, width_mm=200, depth_mm=200, passed=True, tie_spacing_mm=150)
    main["length_m"] = .76
    cuts = _cuts([tie, main], (.2, .2, .2), materials, design, "stub")
    assert cuts["status"] == "PRELIMINARY" and cuts["embedment_m"] is None
    assert (cuts["lap_m"], cuts["tie_allowance_m"]) == (.6, .15)
    if fault == "failed":
        design["passed"] = False
    if fault == "size":
        design["width_mm"] = 250
    if fault == "tie_spacing":
        design["tie_spacing_mm"] = 95
    if fault == "same_role":
        tie["role"] = "Main"
    if fault == "swap_cuts":
        main["length_m"], tie["length_m"] = tie["length_m"], main["length_m"]
    if fault == "tie_count":
        tie["qty"] += 1
    if fault == "tie_grade":
        tie["grade"] = "SD40"
    if fault == "main_diameter":
        main["diameter_mm"] = 16
    if fault == "stub":
        main["length_m"] = 3.7
    with pytest.raises(AssertionError):
        _cuts([main, tie], (.2, .2, .2), materials, design, "stub")


def test_a_hook_brings_the_ties_closer_than_eight_bar_diameters():
    from tests.helpers.column_readback import hooked_bars_mm

    column = dict(id="c1", floor_number=1, x_m=0., y_m=0.)
    beams = [dict(id="g1", floor_number=1, axis="X", start_x_m=0., start_y_m=0., end_x_m=4., end_y_m=0.),
             dict(id="g2", floor_number=1, axis="Y", start_x_m=0., start_y_m=0., end_x_m=0., end_y_m=3.),
             dict(id="g3", floor_number=1, axis="Y", start_x_m=0., start_y_m=-3., end_x_m=0., end_y_m=0.)]
    sizes = [dict(beam_id="g1", main_bar_diameter_mm=16), dict(beam_id="g2", main_bar_diameter_mm=12),
             dict(beam_id="g3", main_bar_diameter_mm=12)]
    model = {"columns_v2": [column], "beams_v2": beams}
    # The Y beams run through the joint as a splice. Only the X beam ends there, with 16 mm bars.
    assert hooked_bars_mm(model, sizes) == {"c1": 16}
    assert hooked_bars_mm({**model, "beams_v2": beams[:2]}, sizes) == {"c1": 12}
    assert hooked_bars_mm({**model, "beams_v2": beams[1:]}, sizes) == {}
    materials = dict(main_rebar_grade="SD40", tie_rebar_grade="SR24", fc_mpa=23.5, fy_main_mpa=390)
    design = dict(bar_count=4, bar_diameter_mm=12, width_mm=200, depth_mm=200, passed=True, tie_spacing_mm=125)
    bars = [dict(role="Main", mark=1, qty=4, diameter_mm=12, grade="SD40", length_m=2.96),
            dict(role="Tie", mark=2, qty=25, diameter_mm=9, grade="SR24", length_m=.63)]
    assert _cuts(bars, (.2, .2, 3.), materials, design, "top", 16)["tie_mark"] == 2
    for hooked in (None, 12):
        with pytest.raises(AssertionError):
            _cuts(bars, (.2, .2, 3.), materials, design, "top", hooked)


@pytest.mark.parametrize("fault", ["gap", "overlap", "repeat", "upper_id", "reaction", "wrong_pad",
                                   "ifc_z", "pad_owner", "post_top", "post_tag"])
def test_two_storeys_keep_one_continuous_stack_and_one_support(fault):
    run = uuid.uuid4()
    stack = str(uuid.uuid5(run, "v2-stack:C-A1"))
    ground = dict(elevation_m=.5, slab_thickness_m=.1)
    lower, upper = [
        dict(member_id=name, floor=floor, xyz_m=[2., 3., z], dimensions_m=[.2, .2, height],
             column_id=str(uuid.uuid5(run, f"v2-col:C-A1:F{floor}")), grid="A-1", footing="F1", stack_id=stack)
        for name, floor, z, height in [("C-A1", 1, .5, 3.2), ("C-A1-F2", 2, 3.7, .2)]
    ]
    load = dict(stack_id=stack, column_label="C-A1", grid_ref="A-1", floor1_column_id=lower["column_id"],
                x_m=2., y_m=3.)
    pad = dict(center_x_m=2., center_y_m=3., column_label="C-A1", top_z_m=-.25,
               depth_m=.3, width_m=1., length_m=1.)
    model = dict(guid="F", identity=uuid.uuid5(run, "fnd:F1").int, xyz=[2., 3., -.55], dimensions=[1., 1., .3])

    post = dict(guid="P", grid="F1", identity=uuid.uuid5(run, "ped:ped-" + lower["column_id"]).int,
                xyz=[2., 3., -.25], dimensions=[.25, .25, .75])

    def read():
        return _stack_receipts([upper, lower], [load], {"F1": pad}, {"F1": model}, {"PED-A-1": post},
                               ground, str(run))

    receipt, = read()
    assert receipt["members"] == ["C-A1", "C-A1-F2"] and receipt["top_m"] == 3.9
    assert not receipt["footing_top_assumed"] and receipt["gap_below_slab_m"] == .65
    assert receipt["pedestal_ifc_height_m"] == .75
    if fault == "post_top":
        post["dimensions"][2] = .65
    if fault == "post_tag":
        post["grid"] = "F2"
    if fault == "gap":
        upper["xyz_m"][2] += .1
    if fault == "overlap":
        lower["dimensions_m"][2] += .1
    if fault == "repeat":
        upper["floor"] = 1
    if fault == "upper_id":
        upper["column_id"] = lower["column_id"]
    if fault == "reaction":
        load["floor1_column_id"] = upper["column_id"]
    if fault == "wrong_pad":
        model["identity"] = uuid.uuid5(run, "fnd:F2").int
    if fault == "ifc_z":
        model["xyz"][2] += .1
    if fault == "pad_owner":
        pad.update(member_column_labels=["C-A1", "C-B1"], column_coords_m=[[4., 3.], [2., 3.]])
    with pytest.raises(AssertionError):
        read()
