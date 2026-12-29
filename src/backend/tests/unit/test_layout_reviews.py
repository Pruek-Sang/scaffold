"""The reviews behind the layout gates must catch one broken plan, circuit or load at a time."""

import io
import json
from copy import deepcopy
from zipfile import ZipFile

import pytest
from shapely.geometry import box

from app.services.drawing_review import drawing_problems, open_sheets
from app.services.electrical_review import electrical_problems, provision
from app.services.pipe_review import pipe_problems, pipe_report
from app.services.plan_review import corridor_problems, plan_problems
from app.services.price_review import compare_prices, price_problems
from app.services.structure_review import frame_changes, load_problems, member_changes


def _electrical():
    device = {"circuit_id": "C-01", "mounting_height_m": 1.2, "controlled_device_ids": []}
    return {
        "panel_id": "LP-1", "main_breaker_a": 80, "main_current_a": 64.6,
        "service_panel_placement": {"panel_id": "LP-1", "x_m": 5.54, "y_m": 4.19, "mounting_height_m": 1.5},
        "circuits": [{"circuit_id": "C-01", "breaker_a": 6}, {"circuit_id": "C-02", "breaker_a": 16}],
        "coordination_devices": [
            {**device, "id": "panel", "type": "distribution_panel", "label": "LP-1", "circuit_id": None},
            {**device, "id": "light", "type": "light", "label": "L-1", "mounting_height_m": 2.8},
            {**device, "id": "switch", "type": "switch", "label": "SW-1", "controlled_device_ids": ["light"]},
            {**device, "id": "ac", "type": "air_conditioner", "label": "AC-1", "circuit_id": "C-02",
             "mounting_height_m": None, **provision("air_conditioner")},
            {**device, "id": "outlet", "type": "receptacle", "label": "R-1", "mounting_height_m": 0.3},
        ],
    }


def test_complete_circuit_chain_passes():
    data = _electrical()
    assert electrical_problems(data, data) == ([], [])
    # Both circuits and all device IDs still exist after each mutation.
    for damage, message in (
        (lambda d: d["circuits"].append(dict(d["circuits"][0])), "Duplicate circuit ID"),
        (lambda d: d["coordination_devices"][4].update(id="light"), "Duplicate device ID"),
        (lambda d: d["coordination_devices"][2].update(circuit_id="C-02"), "outside its lighting circuit"),
        (lambda d: d["coordination_devices"][2].update(controlled_device_ids=["outlet"]), "outside its lighting circuit"),
        (lambda d: d["circuits"][1].update(quantity=2), "expected 2"),
    ):
        changed = deepcopy(data)
        damage(changed)
        problems, _ = electrical_problems(changed, data)
        assert any(message in problem for problem in problems), problems


@pytest.mark.parametrize("case, message", [
    ("no-height", "SW-1 has no mounting height"),
    ("no-reason", "AC-1 has no mounting height"),
    ("no-circuit", "L-1 has no circuit"),
    ("no-switch", "L-1 has no switch"),
    ("no-device", "Circuit C-02 has no device"),
    ("no-panel", "Panel LP-1 is not placed"),
    ("no-breaker", "Circuit C-02 has no breaker"),
    ("small-main", "main breaker"),
    ("panel-moved", "The panel moved"),
])
def test_one_broken_link_is_named(case, message):
    source = _electrical()
    data = deepcopy(source)
    panel, light, switch, ac, _ = data["coordination_devices"]
    if case == "no-height":
        switch["mounting_height_m"] = None
    elif case == "no-reason":
        ac["provision_reason"] = ""
    elif case == "no-circuit":
        light["circuit_id"] = None
    elif case == "no-switch":
        switch["controlled_device_ids"] = []
    elif case == "no-device":
        ac["circuit_id"] = "C-01"
    elif case == "no-panel":
        data["coordination_devices"].remove(panel)
    elif case == "no-breaker":
        data["circuits"][1]["breaker_a"] = 0
    elif case == "small-main":
        data["main_breaker_a"] = 63
    else:
        data["service_panel_placement"]["x_m"] = 8.96
    problems, gaps = electrical_problems(data, source)
    assert len(problems) == 1 and message in problems[0], problems
    assert gaps == []


def test_a_gap_of_the_source_stays_open_and_a_new_gap_fails():
    source = _electrical()
    source["coordination_devices"][1]["mounting_height_m"] = None
    data = deepcopy(source)
    assert electrical_problems(data, source) == ([], ["L-1 has no mounting height and no reason"])
    data["coordination_devices"].append(
        {**data["coordination_devices"][1], "id": "second", "label": "L-2"})
    data["coordination_devices"][2]["controlled_device_ids"] = ["light", "second"]
    problems, gaps = electrical_problems(data, source)
    assert problems == ["L-2 has no mounting height and no reason"] and len(gaps) == 1


def _plan():
    walls = [
        {"id": "host", "start_x_m": 0, "start_y_m": 0, "end_x_m": 4, "end_y_m": 0},
        {"id": "twin", "start_x_m": 4, "start_y_m": 0, "end_x_m": 0, "end_y_m": 0},
        {"id": "side", "start_x_m": 4, "start_y_m": 0, "end_x_m": 4, "end_y_m": 4},
    ]
    door = {
        "id": "door", "wall_segment_id": "host", "room_id": "room", "connects_to_room_id": None,
        "opening_type": "door", "opening_subtype": "single_swing", "swing_direction": "inward",
        "swing_side": "left", "position_along_wall_m": 1.0, "width_m": 0.9, "height_m": 2.1, "sill_height_m": 0,
    }
    return {
        "floors": [{"id": "floor", "floor_number": 1}], "openings": [door],
        "walls": [{**wall, "floor_id": "floor", "room_id": "room", "thickness_m": 0.15} for wall in walls],
    }


def _scene(width=1.15):
    return {"furniture": [], "spaces": [
        {"code": "HALL-01", "room_type": "hallway", "polygon_m": list(box(0, 0, 5, width).exterior.coords)[:-1]}]}


def test_clear_plan_passes():
    assert plan_problems(_plan(), _scene(), _plan()) == []


def test_door_into_furniture_or_wall_is_named():
    scene = _scene()
    for sign in (1, -1):
        scene["furniture"].append({
            "name": "Sofa", "floor_id": "floor", "x_m": 1.2, "y_m": 0.3 if sign > 0 else -0.7,
            "width_m": 0.4, "depth_m": 0.4})
    assert plan_problems(_plan(), scene) == ["Door door opens into Sofa"]
    plan = _plan()
    plan["walls"][2].update(start_x_m=1.5, end_x_m=1.5, start_y_m=-2, end_y_m=2)
    assert plan_problems(plan, _scene()) == ["Door door opens into wall side"]


@pytest.mark.parametrize("width, usable", [(1.15, True), (1.14, False), (1.05, False)])
def test_corridor_needs_one_metre_clear(width, usable):
    assert (corridor_problems(_scene(width)["spaces"]) == []) is usable


@pytest.mark.parametrize("field, value", [
    ("sill_height_m", 0.3), ("swing_side", "right"), ("swing_direction", "outward"), ("position_along_wall_m", 1.1)])
def test_opening_changed_without_a_request_is_named(field, value):
    plan = _plan()
    plan["openings"][0][field] = value
    assert any("openings" in text or "opening positions" in text for text in plan_problems(plan, _scene(), _plan()))


def _structure():
    geometry = {
        "rooms": [{"id": "a", "room_code": "LIV-01", "room_type": "living_room", "area_sqm": 12.0}],
        "ancillary_geometry": {
            "columns_v2": [{"column_label": "C-A1", "floor_number": 1, "x_m": 0.0, "y_m": 0.0, "z_bottom_m": 0.0,
                            "height_m": 3.0, "section_width_m": 0.2, "section_depth_m": 0.2}],
            "beams_v2": [{"beam_code": "GB-01", "floor_number": 1, "start_x_m": 0.0, "start_y_m": 0.0,
                          "end_x_m": 4.0, "end_y_m": 0.0, "top_z_m": 0.0, "width_m": 0.2, "depth_m": 0.4,
                          "service_dead_kn_m": 9.0, "service_live_kn_m": 3.0}],
            "foundations_v2": [{"footing_code": "F1", "x_m": 0.0, "y_m": 0.0, "width_m": 1.0, "length_m": 1.0,
                                "depth_m": 0.3}],
        },
    }
    civil = {"civil_v2": {"framing": {"room_loads": [{
        "room_id": "a", "room_code": "LIV-01", "room_type": "living_room", "area_m2": 12.0,
        "live_load_kn_m2": 1.5, "live_load_exact_kn": 18.0}]}}}
    return geometry, civil


def test_structure_review_separates_frame_from_loads():
    source, civil = _structure()
    assert load_problems(civil, source) == []
    heavier = deepcopy(source)
    heavier["ancillary_geometry"]["beams_v2"][0]["service_live_kn_m"] = 4.0
    assert frame_changes(source, heavier) == []
    assert member_changes(source, heavier) == ["beams_v2 size GB-01"]
    moved = deepcopy(source)
    moved["ancillary_geometry"]["columns_v2"][0]["x_m"] = 0.1
    assert frame_changes(source, moved) == ["columns C-A1"]
    # A beam may grow wider for the rooms below it. Its line and level stay.
    wider = deepcopy(source)
    wider["ancillary_geometry"]["beams_v2"][0]["width_m"] = 0.25
    assert frame_changes(source, wider) == []
    assert member_changes(source, wider) == ["beams_v2 size GB-01"]


@pytest.mark.parametrize("field, value", [
    ("room_id", "old"), ("room_type", "dining_room"), ("area_m2", 11.0), ("live_load_exact_kn", 20.0)])
def test_loads_of_another_plan_are_rejected(field, value):
    geometry, civil = _structure()
    civil["civil_v2"]["framing"]["room_loads"][0][field] = value
    assert load_problems(civil, geometry)


def _prices():
    measured = [{"quantity_evidence_id": key, "description": key, "quantity": 2} for key in ("wall", "steel")]
    priced = [{"quantity_evidence_id": "wall", "description": "wall", "quantity": 2, "unit_price_thb": 10.0,
               "total_price_thb": 20.0}]
    register = [{"quantity_evidence_id": "steel", "price_status": "UNPRICED", "finding": "No rate"}]
    return measured, priced, register


def test_price_review_keeps_open_lines_apart_from_broken_ones():
    measured, priced, register = _prices()
    assert price_problems(measured, priced, register) == ([], ["steel waits for a price"])


@pytest.mark.parametrize("case, message", [
    ("lost-row", "steel has 0 price decisions"),
    ("counted-twice", "wall has 2 price decisions"),
    ("zero-rate", "wall has no rate"),
    ("wrong-amount", "wall amount does not equal"),
    ("no-reason", "steel waits for a price without a reason"),
    ("unknown-row", "roof has no measured quantity"),
])
def test_one_broken_price_is_named(case, message):
    measured, priced, register = _prices()
    if case == "lost-row":
        register.clear()
    elif case == "counted-twice":
        register.append({"quantity_evidence_id": "wall", "price_status": "UNPRICED", "finding": "No rate"})
    elif case == "zero-rate":
        priced[0].update(unit_price_thb=0.0, total_price_thb=0.0)
    elif case == "wrong-amount":
        priced[0]["total_price_thb"] = 19.0
    elif case == "no-reason":
        register[0]["finding"] = ""
    else:
        priced.append({**priced[0], "quantity_evidence_id": "roof"})
    problems, _ = price_problems(measured, priced, register)
    assert any(message in text for text in problems), problems


def test_price_change_is_split_from_quantity_change():
    _, before, _ = _prices()
    more = [{**before[0], "quantity": 3, "total_price_thb": 30.0}]
    dearer = [{**before[0], "unit_price_thb": 11.0, "total_price_thb": 22.0}]
    assert compare_prices(before, more) == {"quantity_thb": 10, "price_thb": 0, "total_thb": 10}
    assert compare_prices(before, dearer) == {"quantity_thb": 0, "price_thb": 2, "total_thb": 2}
    assert compare_prices(before, []) == {"quantity_thb": -20, "price_thb": 0, "total_thb": -20}


def _crossing(first, second, legs, place, joined=False):
    return {"pipe_ids": [first, second], "legs": legs, "witnesses_m": [place, place], "axis_gap_m": 0.0,
            "shared_endpoint": joined}


def _touch(element, place, leg=0, category="beams", alert=True):
    return {"pipe_id": "DRAIN-01", "category": category, "element_id": element, "leg": leg, "axis_xyz_m": place,
            "body_xyz_m": place, "solid_z_range_m": [0.0, 1.0], "axis_gap_m": 0.0 if alert else 0.2,
            "nominal_alert": alert}


def _pipes():
    lines = [[(0.0, y, 1.0), (1.0, y, 1.0)] for y in (0.0, 1.0)]
    return {
        "sanitary": {"missing_z": 4},
        "pipe_axis_study": {
            "axes": [{"id": f"VENT-0{i}", "points": points} for i, points in enumerate(lines, 1)],
            "unresolved_risers": [],
            "pipe_pairs": {"tested_leg_pairs": 1, "missing_leg_pairs": 0, "nominal_candidates": [
                _crossing("VENT-02", "VENT-01", [0, 0], [0.5, 0.0, 1.0]),
                _crossing("VENT-03", "VENT-01", [0, 0], [0.0, 0.0, 1.0], joined=True)]},
            "review": {"solid_counts": {"beams": 1, "slabs": 1}, "xyz_leg_solid_tests": 4, "distances": [
                _touch("B1", [0.1, 0.0, 1.0]), _touch("S1", [0.2, 0.0, 1.0], category="slabs", alert=False)]},
        },
    }


@pytest.mark.parametrize("rows", [
    # The same leg touches two beams at equal gaps.
    [_touch("B1", [0.1, 0.0, 1.0]), _touch("B2", [0.9, 0.0, 1.0])],
    # Two bodies at one place, which a rounded place alone would merge.
    [_touch("B1", [0.1, 0.0, 1.0]), _touch("B2", [0.1, 0.0, 1.0])],
    # The same beam on two legs.
    [_touch("B1", [0.1, 0.0, 1.0]), _touch("B1", [0.1, 0.0, 1.0], leg=1)],
])
def test_pipe_review_never_merges_two_contacts(rows):
    source = _pipes()
    source["pipe_axis_study"]["review"]["distances"] = rows[:1]
    scene = _pipes()
    scene["pipe_axis_study"]["review"]["distances"] = rows
    assert len(pipe_report(scene)["structure_contacts"]) == 2
    problems, _ = pipe_problems(scene, source)
    assert len([text for text in problems if "New contact" in text]) == 1, problems


def test_pipe_review_never_merges_two_crossings():
    source, scene = _pipes(), _pipes()
    pairs = scene["pipe_axis_study"]["pipe_pairs"]["nominal_candidates"]
    pairs.append(_crossing("VENT-01", "VENT-02", [1, 0], [0.9, 0.0, 1.0]))
    assert len(pipe_report(scene)["pipe_crossings"]) == 2
    problems, _ = pipe_problems(scene, source)
    assert len([text for text in problems if "New contact" in text]) == 1, problems


@pytest.mark.parametrize("lost", ["pairs", "solids", "distances", "axis"])
def test_deleted_pipe_evidence_is_a_failure(lost):
    source, scene = _pipes(), _pipes()
    study = scene["pipe_axis_study"]
    if lost == "pairs":
        study["pipe_pairs"]["tested_leg_pairs"] = 0
    elif lost == "solids":
        study["review"]["xyz_leg_solid_tests"] = 2
    elif lost == "distances":
        del study["review"]["distances"]
    else:
        study["axes"].pop()
    problems, _ = pipe_problems(scene, source)
    assert problems


def test_pipe_review_keeps_trial_contacts_apart_from_measured_routes():
    source = _pipes()
    report = pipe_report(source)
    assert report["route_points_without_height"] == 4 and report["trial_points_without_height"] == 0
    # A shared joint is a fitting, not a crossing.
    assert [row["pipe_ids"] for row in report["pipe_crossings"]] == [["VENT-01", "VENT-02"]]
    assert [(row["pipe_id"], row["element_id"]) for row in report["structure_contacts"]] == [("DRAIN-01", "B1")]
    problems, gaps = pipe_problems(deepcopy(source), source)
    assert problems == [] and len(gaps) == 3


@pytest.mark.parametrize("case, message", [
    ("new-contact", "New contact of DRAIN-02 with columns"),
    ("lost-height", "More measured route points"),
    ("untested", "trial pipe pairs were not tested"),
    ("no-height", "trial route points have no height"),
    ("no-study", "no pipe study"),
])
def test_one_broken_pipe_check_is_named(case, message):
    source = _pipes()
    scene = deepcopy(source)
    study = scene["pipe_axis_study"]
    if case == "new-contact":
        study["review"]["distances"].append(
            {**_touch("C1", [0.5, 0.0, 1.0], category="columns"), "pipe_id": "DRAIN-02"})
    elif case == "lost-height":
        scene["sanitary"]["missing_z"] = 5
    elif case == "untested":
        study["pipe_pairs"]["missing_leg_pairs"] = 1
    elif case == "no-height":
        study["axes"][0]["points"][0] = (0.0, 0.0, None)
    else:
        scene["pipe_axis_study"] = None
    problems, _ = pipe_problems(scene, source)
    assert any(message in text for text in problems), problems


def test_drawing_review_names_new_failures_apart_from_source_gaps():
    card = {"layout_name": "ROOF-PLAN", "semantic_presence_verdict": "FAIL",
            "criteria": [{"name": "no_unresolved_source_markers", "pass": False}, {"name": "title", "pass": True}]}
    passed = {**card, "layout_name": "SITE", "semantic_presence_verdict": "PASS",
              "criteria": [{"name": "no_unresolved_source_markers", "pass": True}, {"name": "title", "pass": True}]}
    content = io.BytesIO()
    with ZipFile(content, "w") as archive:
        archive.writestr("proofs/drawing_sheet_scorecards.json", json.dumps({"scorecards": [card, passed]}))
    sheets = open_sheets(content.getvalue())
    assert sheets == {"ROOF-PLAN": ["no_unresolved_source_markers"]}
    parity = {"errors": [], "checks": [{}]}
    problems, gaps = drawing_problems(sheets, sheets, parity)
    assert problems == [] and len(gaps) == 1
    broken, _ = drawing_problems({**sheets, "SITE": ["title"]}, sheets, parity)
    assert broken == ["Sheet SITE newly fails title"]
    assert drawing_problems(sheets, sheets, {"errors": ["missing export SLD"], "checks": []})[0] == ["missing export SLD"]
    assert drawing_problems(None, None, {"errors": [], "checks": []})[0]


def test_a_trial_cannot_stand_in_for_missing_designed_axes():
    scene = {**_pipes(), "sanitary_route_design_version": "required"}
    assert pipe_problems(scene, deepcopy(scene))[0]


@pytest.mark.parametrize("damage", ["deleted", "duplicate", "replaced", "contradiction"])
def test_review_inventory_cannot_shrink_or_relabel_a_failed_sheet(damage):
    cards = [{"layout_name": key, "semantic_presence_verdict": "PASS",
              "criteria": [{"name": "no_unresolved_source_markers", "pass": True}]} for key in ("PLAN", "ROOF")]
    if damage == "deleted":
        cards.pop()
    elif damage == "duplicate":
        cards.append(cards[0])
    elif damage == "replaced":
        cards[1]["layout_name"] = "OTHER"
    else:
        cards[1]["criteria"][0]["pass"] = False
    content = io.BytesIO()
    with ZipFile(content, "w") as z:
        z.writestr("proofs/drawing_sheet_scorecards.json", json.dumps({"scorecards": cards}))
    with pytest.raises(ValueError):
        open_sheets(content.getvalue(), expected={"PLAN", "ROOF"})


@pytest.mark.parametrize("damage", ["missing", "empty", "lost-light", "orphan", "no-target"])
def test_switch_requires_exactly_one_path_per_light(damage):
    from app.services.electrical_placement_model import switch_door_problems

    path = [[1000, 1500, 0], [2000, 2000, 0]]
    props = {"controlled_device_ids": ["L1", "L2"], "door_clear_control_paths": {"L1": path, "L2": path}}
    switch = {"properties": props, "label": "S", "room_id": "R", "host_wall_segment_id": "W",
              "x_m": 1, "y_m": 1.5, "mounting_height_m": 1.2}
    assert not switch_door_problems([switch], [], [])
    if damage == "missing":
        del props["door_clear_control_paths"]
    elif damage == "empty":
        props["door_clear_control_paths"].clear()
    elif damage == "lost-light":
        del props["door_clear_control_paths"]["L1"]
    elif damage == "orphan":
        props["door_clear_control_paths"]["L3"] = path
    else:
        del props["controlled_device_ids"]
    assert switch_door_problems([switch], [], [])


def test_narrow_hall_cannot_round_up_to_one_metre():
    assert corridor_problems(_scene(1.1499)["spaces"])


@pytest.mark.parametrize("damage", ["duplicate", "zero-pending", "quantity"])
def test_price_decisions_reject_ambiguous_quantities_or_zero_pending(damage):
    measured, priced, waiting = _prices()
    if damage == "duplicate":
        measured.append(measured[-1].copy())
    elif damage == "zero-pending":
        waiting[0]["total_price_thb"] = 0
    else:
        priced[0].update(quantity=1, total_price_thb=10.0)
    assert price_problems(measured, priced, waiting)[0]


@pytest.mark.parametrize("amount", [0, 1, 2])
def test_finish_rows_are_individually_traceable(amount):
    from app.services.generators.estimate_scope import pending_finishes

    rows = [{"kind": "Roof covering", "source_id": str(i), "area_m2": 12, "label": "roof"}
            for i in range(amount)]
    pending = pending_finishes(None, {"rows": rows}, set())
    assert len({item["quantity_evidence_id"] for item in pending}) == amount


@pytest.mark.parametrize("damage", ["duplicate", "unknown", "problems"])
def test_gate_registry_must_be_exact_for_completion(damage):
    from app.services.layout_gates import REQUIRED_GATES, gate, gate_status

    gates = [gate(code, []) for code in REQUIRED_GATES]
    if damage == "problems":
        gates[0]["problems"].append("missing")
    else:
        gates.append(gate(REQUIRED_GATES[0] if damage == "duplicate" else "UNKNOWN", []))
    assert gate_status(gates) != "GATE_COMPLETE"


def test_no_unregistered_or_unexplained_gate_can_promote():
    from app.services.layout_gates import REQUIRED_GATES, can_promote, gate

    gates = [gate(code, []) for code in REQUIRED_GATES]
    assert can_promote(gates)
    assert not can_promote(gates[:-1], preliminary=True)
    for state in ("OPEN", "NOT_REGISTERED", "FAIL"):
        gates[-1]["status"] = state
        assert not can_promote(gates, preliminary=True)
    gates[-1] = {"code": "VIEWER", "status": "OPEN", "problems": ["unbound"]}
    assert not can_promote(gates, preliminary=True)
    assert not can_promote([{**g, "status": "OPEN"} for g in gates])


@pytest.mark.parametrize("damage", ["omit", "duplicate", "swap", "amount", "quantity", "reason", "breakdown"])
def test_finish_decisions_reconcile_to_the_original_scope(damage):
    from app.services.price_review import pending_review_problems

    measured = [{"quantity_evidence_id": "steel", "price_status": "UNPRICED", "quantity": 5, "unit": "kg"}]
    finishes = [{"quantity_evidence_id": "finish.roof.1", "quantity": 20, "unit": "m2"}]
    rows = [{"ref": p["quantity_evidence_id"], "quantity": p["quantity"], "unit": p["unit"],
             "reason": "no rate", "status": "UNPRICED", "amount": None, "price_class": "SOURCE_PENDING"}
            for p in measured + finishes]
    report = {"pending_count": 2, "pending_breakdown": {"measured": 1, "finishes": 1}, "pending": rows}
    assert not pending_review_problems(measured, finishes, report)
    if damage == "omit":
        rows.pop()
        report["pending_count"] = 1
    elif damage == "duplicate":
        rows.append(rows[-1])
    elif damage == "swap":
        rows[1]["ref"] = "finish.roof.2"
    elif damage == "breakdown":
        report["pending_breakdown"] = {"measured": 2, "finishes": 0}
    else:
        rows[1][damage] = "" if damage == "reason" else 0
    assert pending_review_problems(measured, finishes, report)


@pytest.mark.parametrize("damage", [
    "project_id", "design_run_id", "spec_id", "spaces", "storeys", "surfaces", "range", "coordinate", "pipes",
])
def test_viewer_must_show_the_draft_before_promotion(damage):
    from types import SimpleNamespace
    from uuid import uuid4

    from app.services.layout_gates import GateContext, viewer_problems

    project, spec, run = uuid4(), uuid4(), uuid4()
    geometry = {"rooms": [{"id": "room"}], "floors": [{"id": "floor"}]}
    record = SimpleNamespace(id=run, project_id=project, spec_id=spec, input_snapshot={"architecture_geometry": geometry})
    context = GateContext(project, spec, uuid4(), uuid4(), record)
    lineage = {"design_run_id": str(run), "spec_id": str(spec)}
    pipe = {"id": "drain", "points": [[0, 0, 0], [0, 1, 0]], "basis": "source_xyz_centerline"}
    scene = {"spaces": [{"room_id": "room"}], "lineage": lineage, "roof_details": [{"id": "beam"}],
             "sanitary": {"pipes": [pipe]}}
    viewer = {"project_id": str(project), "lineage": dict(lineage), "storeys": [{"id": "floor"}],
              "surfaces": {"roof/steel": [0, 0, 1, 0, 1, 1, 1, 0, 1]},
              "element_ranges": {"roof/steel": [{"id": "beam", "start": 0, "count": 1}]},
              "layers": {"xyz": [dict(pipe)], "xy": []}}
    assert not viewer_problems(context, scene, viewer)
    if damage in {"spec_id", "design_run_id"}:
        viewer["lineage"][damage] = str(uuid4())
    elif damage == "project_id":
        viewer["project_id"] = str(uuid4())
    elif damage == "spaces":
        scene["spaces"] = []
    elif damage == "pipes":
        viewer["layers"]["xyz"][0]["points"] = [[0, 0, 1], [0, 1, 1]]
    elif damage == "range":
        viewer["element_ranges"]["roof/steel"][0]["start"] = 1
    elif damage == "coordinate":
        viewer["surfaces"]["roof/steel"][0] = float("nan")
    else:
        viewer[damage].clear()
    assert viewer_problems(context, scene, viewer)


@pytest.mark.parametrize("damage", ["wrong-start", "wrong-end", "another-room", "nonfinite", "missing-light"])
def test_switch_link_has_to_reach_its_own_saved_light(damage):
    from app.services.electrical_placement_model import switch_door_problems

    path = [[1000, 1500, 0.25], [2000, 2000, 0]]
    props = {"controlled_device_ids": ["L1"], "door_clear_control_paths": {"L1": path}}
    switch = {"properties": props, "label": "S", "room_id": "R", "host_wall_segment_id": "W",
              "x_m": 1, "y_m": 1.5, "mounting_height_m": 1.2}
    lights = {"L1": {"room_id": "R", "x_m": 2, "y_m": 2}}
    assert not switch_door_problems([switch], [], [], lights)
    if damage == "another-room":
        lights["L1"]["room_id"] = "R2"
    elif damage == "missing-light":
        lights.clear()
    elif damage == "nonfinite":
        path[0][2] = float("nan")
    else:
        path[int(damage == "wrong-end")][0] += 50
    assert switch_door_problems([switch], [], [], lights)


@pytest.mark.parametrize("damage", [{"status": None}, {"problems": None}, {"status": "OPEN", "problems": [" "]}])
def test_partial_gate_receipt_is_not_a_preliminary_exception(damage):
    from app.services.layout_gates import REQUIRED_GATES, can_promote, gate

    gates = [gate(code, []) for code in REQUIRED_GATES]
    next(row for row in gates if row["code"] == "DRAWINGS").update(damage)
    assert not can_promote(gates, preliminary=True)


@pytest.mark.parametrize("environment", ["production", "staging", "unknown", "development", "test"])
def test_open_discipline_gaps_do_not_replace_the_active_production_design(monkeypatch, environment):
    from app.core.config import settings
    from app.services.layout_gates import REQUIRED_GATES, can_promote, gate

    monkeypatch.setattr(settings, "ENVIRONMENT", environment)
    gates = [gate(code, []) for code in REQUIRED_GATES]
    assert can_promote(gates, preliminary=True)
    drawings = next(row for row in gates if row["code"] == "DRAWINGS")
    drawings.update(status="OPEN", problems=["Roof connection under review"])
    assert not can_promote(gates)
    assert can_promote(gates, preliminary=True) is (environment in {"development", "test"})
    drawings.update(status="NOT_REGISTERED", problems=[])
    assert not can_promote(gates, preliminary=True)


@pytest.mark.parametrize("damage", ["member-index", "swapped", "swapped-cuts", "missing-number"])
def test_sections_and_elevations_keep_their_source_view_and_own_number(damage):
    from app.services.drawing_review import MUJI_SHEETS

    def review(numbers):
        cards = [{"layout_name": layout, "sheet_number": number, "semantic_presence_verdict": "PASS",
                  "criteria": [{"name": "no_unresolved_source_markers", "pass": True}]}
                 for layout, number in numbers.items()]
        data = io.BytesIO()
        with ZipFile(data, "w") as z:
            z.writestr("proofs/drawing_sheet_scorecards.json", json.dumps({"scorecards": cards}))
        return open_sheets(data.getvalue(), expected=MUJI_SHEETS)

    sheets = {"E-SLD": "E1-01", "SITE-PLAN": "A2-01", "RCP-F1": "A2-04", "ROOF-PLAN": "A2-06",
              "SECTION-A-A": "A3-01", "SECTION-B-B": "A3-02", "ELEV-SOUTH": "A4-01", "ELEV-NORTH": "A4-02",
              "ELEV-WEST": "A4-03", "ELEV-EAST": "A4-04"}
    assert review(sheets) == {}
    if damage == "member-index":
        sheets.update({key: "A4-34" for key in sheets if key.startswith("ELEV-")})
    elif damage == "swapped":
        sheets["ELEV-WEST"], sheets["ELEV-EAST"] = sheets["ELEV-EAST"], sheets["ELEV-WEST"]
    elif damage == "swapped-cuts":
        sheets["SECTION-A-A"], sheets["SECTION-B-B"] = sheets["SECTION-B-B"], sheets["SECTION-A-A"]
    else:
        sheets["ELEV-EAST"] = ""
    with pytest.raises(ValueError):
        review(sheets)


@pytest.mark.asyncio
async def test_layout_gate_reads_are_scoped_to_one_evaluation(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.api import bim_lapin
    from app.services import layout_gates as gates

    source, draft = SimpleNamespace(id=uuid4()), SimpleNamespace(id=uuid4())
    context = gates.GateContext(uuid4(), uuid4(), uuid4(), source.id, draft)
    db = SimpleNamespace(get=AsyncMock(return_value=source))
    compile_scene = AsyncMock(side_effect=[({"version": 1}, "ok"), ({"version": 2}, "ok")])
    monkeypatch.setattr(bim_lapin, "_build_scene_for_run", compile_scene)
    seen = []

    async def check(session, current):
        assert await current.source(session) is source
        seen.append((await current.draft_scene(session))["version"])
        return []

    monkeypatch.setattr(gates, "_CHECKERS", {key: check for key in gates.REQUIRED_GATES})
    for attempt in (1, 2):
        rows = await gates.evaluate_gates(db, context)
        assert [row["code"] for row in rows] == list(gates.REQUIRED_GATES)
        assert gates.gate_status(rows) == "GATE_COMPLETE"
        assert db.get.await_count == compile_scene.await_count == attempt
    assert seen == [1] * len(gates.REQUIRED_GATES) + [2] * len(gates.REQUIRED_GATES)


@pytest.mark.asyncio
async def test_failed_scene_read_does_not_hide_a_failed_gate(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.api import bim_lapin
    from app.services import layout_gates as gates

    ctx = gates.GateContext(uuid4(), uuid4(), uuid4(), uuid4(), SimpleNamespace(id=uuid4()))
    compile_scene = AsyncMock(side_effect=[ValueError("invalid scene"), ({"id": "draft"}, "ok")])
    monkeypatch.setattr(bim_lapin, "_build_scene_for_run", compile_scene)

    async def check(db, current):
        assert (await current.draft_scene(db))["id"] == "draft"
        return []

    monkeypatch.setattr(gates, "_CHECKERS", {key: check for key in gates.REQUIRED_GATES})
    rows = await gates.evaluate_gates(object(), ctx)
    assert compile_scene.await_count == 2
    assert rows[0]["status"] == "FAIL"
    assert all(row["status"] == "PASS" for row in rows[1:])
    assert not gates.can_promote(rows, preliminary=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("latest, problems", [
    ("complete", []), ("failed-again", ["A3 was not issued"]), ("one-document", None),
], ids=["complete", "failed-again", "one-document"])
async def test_document_gate_reads_only_the_newest_batch(monkeypatch, latest, problems):
    """A file of an earlier batch never stands in for one that the newest batch did not issue."""
    from types import SimpleNamespace
    from uuid import uuid4

    from app.services import layout_gates, package_bundles
    from app.services.exports import DOCUMENT_GENERATORS

    codes = set(DOCUMENT_GENERATORS)
    newest = {"complete": codes, "failed-again": codes - {"A3"}, "one-document": {"C3"}}[latest]
    batch = SimpleNamespace(batch_id=uuid4(), status="failed" if latest == "failed-again" else "completed")

    async def index(_db, _run, *, batch_id=None):
        # Without a batch the reader would also see every earlier file.
        return dict.fromkeys(newest if batch_id == batch.batch_id else codes)

    async def get(*_args, **_kwargs):
        return batch

    monkeypatch.setattr(package_bundles, "_load_export_index", index)
    found = await layout_gates._CHECKERS["DOCUMENTS"](
        SimpleNamespace(get=get), SimpleNamespace(run=SimpleNamespace(id=uuid4())))
    if problems is None:
        problems = [f"{code} was not issued" for code in DOCUMENT_GENERATORS
                    if code not in newest | layout_gates.RECORD_ONLY_DOCUMENTS]
        assert problems
    assert found == problems
