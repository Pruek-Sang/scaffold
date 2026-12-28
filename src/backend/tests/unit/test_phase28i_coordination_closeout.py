"""Regression tests for Phase 28I source transport and quantity boundaries."""
from __future__ import annotations

from copy import deepcopy

import openpyxl
import pytest

from app.services import electrical_placement_model as devices
from app.services.calculators.civil_v2.combined_footing import design_combined_footing_aci318
from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
from app.services.generators.boq_generator import _route_sheet
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModelError,
    _normalise_route_segments,
    _validate_route_connectivity,
)
from app.services.mep_materializer import _sanitary_segment_geometry
from app.services.pilot_stack_review import common_wc_axis, soil_riser_review


def _soil_screen_inputs(mirror=False):
    def x(value):
        return 14.5 - value if mirror else value

    floors, fixtures, beams, columns = [], [], [], []
    for n, right in [(1, 4), (2, 5.25)]:
        polygon = [[x(a), b] for a, b in [
            (2.15, 11.8), (right, 11.8), (right, 13.85), (2.15, 13.85),
        ]]
        floors.append({"floor_number": n, "rooms": [{"room_id": str(n), "clear_polygon_m": polygon}]})
        fixtures.append({"floor_number": n, "room_id": str(n), "fixture_type": "water_closet"})
        beams.append(dict(id=f"b{n}", floor_number=n, width_m=.2,
                          start_x_m=x(2), start_y_m=12, end_x_m=x(6), end_y_m=12))
        columns.append(dict(id=f"c{n}", floor_number=n, section_width_m=.1,
                            section_depth_m=.1, x_m=x(3), y_m=12))
    snapshot = {
        "architecture_geometry": {
            "spec_id": "s", "pilot_layout": {"archetype_id": "SC-2F-HIP"},
            "ancillary_geometry": {"beams_v2": beams, "columns_v2": columns},
        },
        "brief_configuration": {"pilot_area_ledger": {
            "archetype_id": "SC-2F-HIP", "source_spec_id": "s", "floors": floors,
        }},
    }
    return dict(snapshot=snapshot, fixtures=fixtures, zones=[], from_floor=1, to_floor=2,
                endpoints=((x(2.235), 12.825), (x(2.275), 12.825)), nominal_mm=100)


@pytest.mark.parametrize("mirror", [True, False])
def test_common_axis_preserves_provided_data_and_rejects_obstacles(mirror):
    args = _soil_screen_inputs(mirror)
    snapshot = args["snapshot"]
    source = snapshot["architecture_geometry"]
    brief = snapshot["brief_configuration"]
    sanitary = {"fixtures": args["fixtures"]}
    assert common_wc_axis(snapshot, sanitary) is None
    source["pilot_layout"].update(mirror_x=mirror, frame_study="fixed-frame-1217-v1")
    brief["pilot_layout"] = deepcopy(source["pilot_layout"])
    floors = brief["pilot_area_ledger"]["floors"]
    floors[0]["rooms"][0]["axis_polygon_m"] = [
        [14.5 - x if mirror else x, y] for x, y in
        [(2.075, 11.725), (4.075, 11.725), (4.075, 13.925), (2.075, 13.925)]
    ]
    saved = deepcopy(snapshot)
    point = common_wc_axis(snapshot, sanitary)
    assert point["x_m"] == (12.265 if mirror else 2.235) and point["y_m"] == 12.825
    assert snapshot == saved and "z_m" not in point
    assert "vent" not in point
    rules = {"soil_diameter_mm": 100, "vent_diameter_mm": 50}
    screened = dict(sanitary, route_constraints=rules)
    # A nominal envelope tangent to the rear net edge must move inward.
    axis = common_wc_axis(snapshot, screened, screen_vent=True)
    assert axis["vent"]["y_m"] == pytest.approx(13.325)
    assert axis["vent"]["installation_status"] == "NEEDS_EVIDENCE"
    assert saved == snapshot
    blocked = deepcopy(snapshot)
    beam = blocked["architecture_geometry"]["ancillary_geometry"]["beams_v2"][1]
    beam.update(start_y_m=13.4, end_y_m=13.4)
    axis = common_wc_axis(blocked, screened, screen_vent=True)
    assert axis["vent"]["y_m"] == pytest.approx(13.0625)
    # The corner footing beside the wet wall vetoes the preferred point once its edge reaches the pipe.
    pad = {"footing_code": "F9", "center_x_m": 14.5 - 2.075 if mirror else 2.075, "center_y_m": 13.925,
           "width_m": 2.0, "length_m": 2.0}
    footed = deepcopy(snapshot)
    footed["architecture_geometry"]["ancillary_geometry"]["foundations_v2"] = [pad]
    kept = common_wc_axis(footed, screened, screen_vent=True, clear_footings=True)
    assert kept == common_wc_axis(snapshot, screened, screen_vent=True)
    pad.update(width_m=2.1, length_m=2.1)
    moved = common_wc_axis(footed, screened, screen_vent=True, clear_footings=True)
    assert moved["schema"] == "scaffold.pilot_wc_axis/3"
    assert moved["x_m"] == point["x_m"] and moved["y_m"] == pytest.approx(12.775)
    assert moved["moved_for_footings"]["footing_codes"] == ["F9"]
    assert moved["moved_for_footings"]["preferred_y_m"] == 12.825
    assert common_wc_axis(footed, screened, screen_vent=True) == kept
    # In the pilot the longitudinal beam is exactly DN100/2 + 10 mm from the axis.
    for level in (1, 2):
        footed["architecture_geometry"]["ancillary_geometry"]["beams_v2"].append(dict(
            id=f"edge-{level}", floor_number=level, width_m=.2, start_y_m=11.7, end_y_m=13.925,
            start_x_m=pad["center_x_m"], end_x_m=pad["center_x_m"],
        ))
    along = common_wc_axis(footed, screened, screen_vent=True, clear_footings=True)
    assert along["distance_to_structure_xy_m"] == pytest.approx(.06)
    assert along["y_m"] == moved["y_m"] and along["schema"] == moved["schema"]
    assert along["vent"]["status"] == "derived_preliminary"
    footed["pipe_dimension_profile"] = "scaffold.pipe_dimensions_th/1"
    specified = {**screened, "route_constraints": {**rules, "drain_material": "PVC", "vent_material": "PVC"}}
    actual = common_wc_axis(footed, specified, screen_vent=True, clear_footings=True)
    assert actual["distance_to_structure_xy_m"] >= 114 / 2000 + .01
    assert actual["outside_diameter_mm"] == 114 and actual["vent"]["outside_diameter_mm"] == 60
    assert actual["x_m"] == pytest.approx(point["x_m"] + (-.01 if mirror else .01))
    assert actual["moved_for_footings"]["footing_codes"] == ["F9"]
    rules["soil_diameter_mm"] = 400
    axis = common_wc_axis(snapshot, screened, screen_vent=True)
    assert axis["vent"]["reason"] == "nominal_soil_envelope_obstructed"
    assert axis["vent"].get("y_m") is None
    for key in ("riser_zones", "pipe_routes", "route_measurements"):
        assert common_wc_axis(snapshot, {**sanitary, key: [{"id": "explicit"}]}) is None
    assert common_wc_axis(snapshot, dict(sanitary, route_constraints={"wastewater_terminal": {"x_m": 1}})) is None
    assert common_wc_axis(snapshot, {"fixtures": args["fixtures"][:1]}) is None
    source["ancillary_geometry"]["columns_v2"][1].update(x_m=point["x_m"], y_m=point["y_m"])
    assert common_wc_axis(snapshot, sanitary) is None
    source["ancillary_geometry"]["columns_v2"][1].update(x_m=5, y_m=5)
    floors[1]["rooms"][0]["clear_polygon_m"] = [[5, 5], [6, 5], [6, 6], [5, 6]]
    assert common_wc_axis(snapshot, sanitary) is None


@pytest.mark.parametrize("mirror", [True, False])
def test_soil_screen_uses_clear_polygons_and_counts_overlapping_masks_once(mirror):
    inputs = _soil_screen_inputs(mirror)
    frozen = deepcopy(inputs)
    review = soil_riser_review(**inputs)
    assert inputs == frozen
    assert review["offset_xy_m"] == 0.04
    assert review["net_overlap_m2"] == 3.7925
    assert review["after_structural_projection_m2"] == pytest.approx(1.85 * (2.05 - .2))
    assert review["projected_member_ids"] == ["b1", "b2", "c1", "c2"]
    assert review["status"] == "NEEDS_EVIDENCE"
    assert "outside_diameter" in review["pending"]
    assert "length_m" not in review and "z_m" not in review


def test_soil_screen_respects_zones_and_rejects_missing_or_impossible_hosts():
    args = _soil_screen_inputs()
    area = args["snapshot"]["brief_configuration"]["pilot_area_ledger"]
    area["source_spec_id"] = "different"
    assert soil_riser_review(**args)["reason"] == "missing_or_stale_pilot_ledger"
    args["zones"] = [{"id": "project", "discipline": "sanitary"}]
    assert soil_riser_review(**args)["zone_ids"] == ["project"]
    args["zones"] = []
    area["source_spec_id"] = "s"
    args["fixtures"][1]["room_id"] = "unknown"
    assert soil_riser_review(**args)["reason"] == "missing_or_invalid_room_hosts"
    args["fixtures"][1]["room_id"] = "2"
    geom = args["snapshot"]["architecture_geometry"]["ancillary_geometry"]
    geom["beams_v2"][0]["width_m"] = 5
    assert soil_riser_review(**args)["reason"] == "projected_area_fully_obstructed"
    area["floors"][1]["rooms"][0]["clear_polygon_m"] = [[4, 12], [5, 12], [5, 13], [4, 13]]
    assert soil_riser_review(**args)["reason"] == "no_common_net_room_area"


@pytest.mark.parametrize("flag", [False, "false", "true", 1, "0", {"value": False}, None, True])
def test_soil_verification_only_accepts_explicit_boolean(flag):
    source = {"civil": {"soil_bearing_kpa": 125, "soil_report_verified": flag}}
    frozen = deepcopy(source)
    soil = resolve_civil_v2_profile(source)["soil"]
    assert soil["soil_test_required"] is (flag is not True)
    assert soil["source_status"] == ("site_verified" if flag is True else "user_specified")
    assert source == frozen


@pytest.mark.parametrize("spec,status,required", [
    ({}, "profile_assumed", True),
    ({"soil_bearing_kpa": 90, "soil_report_verified": "false"}, "user_specified", True),
    ({"soil_bearing_kpa": 90, "soil_report_verified": True}, "site_verified", False),
])
def test_combined_footing_keeps_bearing_provenance(spec, status, required):
    profile = resolve_civil_v2_profile({"civil": spec})
    result = design_combined_footing_aci318(
        footing_code="CF1", col1_label="C-A1", col2_label="C-B1", col_spacing_m=3.2,
        col1_service_p_kn=160.0, col2_service_p_kn=240.0,
        col1_factored_pu_kn=235.0, col2_factored_pu_kn=355.0, profile=profile,
    )
    assert result["bearing"]["basis"] == profile["soil"]["basis"]
    assert result["bearing"]["allowable_kpa"] == profile["soil"]["allowable_bearing_kpa"]
    assert result["bearing"]["source_status"] == status
    assert result["bearing"]["soil_test_required"] is required


def test_panel_respects_structural_columns_in_the_frozen_floor_only():
    room = dict(id="r", name="Hall", type="hallway", floor_number=1, floor_id="L1")
    snapshot = {
        "design_run_id": "run",
        "walls": [dict(id="w", room_id="r", floor_id="L1", start_x_m=0, start_y_m=0, end_x_m=4, end_y_m=0)],
        "boundaries": [dict(room_id="r", vertex_order=i, x_m=x, y_m=y)
                       for i, (x, y) in enumerate([(0, 0), (4, 0), (4, 3), (0, 3)])],
        "ancillary_geometry": {"columns_v2": []},
    }
    def locate():
        return devices.locate_main_panel(rooms=[room], architecture=snapshot, panel_id="LP-1")
    initial = locate()
    assert initial is not None
    columns = snapshot["ancillary_geometry"]["columns_v2"]
    column = dict(floor_id="L2", floor_number=2, x_m=initial["position_along_wall_m"], y_m=0, design_run_id="run")
    columns.append(column)
    assert locate() == initial
    columns.append(dict(column, floor_id="L1", floor_number=1))
    before = deepcopy(snapshot)
    changed = locate()
    assert changed is not None and changed["mounting_height_status"] == "needs_data"
    assert abs(changed["position_along_wall_m"] - column["x_m"]) >= .23
    assert snapshot == before
    columns[-1]["design_run_id"] = "unrelated"
    with pytest.raises(ValueError, match="column"):
        locate()


def _pipe(**extra):
    route = dict(segment_id="A1", system_class="soil", material="PVC", diameter_mm=100,
                 points=[[0, 0], [1, 0]], slope_label="1:100")
    return _normalise_route_segments([{**route, **extra}], [], {})[0]


def test_parallel_elevations_are_not_lost_in_the_route_payload():
    route = _pipe(points=[[0, 0], [0, 0]], elevations_m=[0, -3])
    assert route.elevations_m == [0, -3]
    assert _sanitary_segment_geometry(route)[1:] == (3, "source_xyz_centerline")
    mixed = _pipe(points=[{"x_mm": 0, "y_mm": 0, "z_mm": 250}, [1, 0]], elevations_m=[.25, None])
    assert mixed.elevations_m == [.25, None]
    assert _sanitary_segment_geometry(mixed)[1:] == (1, "plan_projection_only")


@pytest.mark.parametrize("levels", [[0], [0, 0, 0], [True, 1], [float("nan"), 1], "12", [1, 0]])
def test_reject_inconsistent_or_malformed_z_vector(levels):
    with pytest.raises(SanitaryRouteModelError, match="A1.*coordinate"):
        _pipe(points=[[0, 0, 0], [1, 0]], elevations_m=levels)


def test_same_floor_label_alone_cannot_waive_missing_drainage_slope():
    pipe = _pipe(direction_label="vertical riser", slope_label=None, start_floor_number=1, end_floor_number=1)
    assert _validate_route_connectivity([], [pipe], [])["missing_slope_segment_ids"] == ["A1"]


def test_interfloor_symbol_is_not_a_takeoff_or_plan_length():
    pipe = _pipe(direction_label="vertical riser", slope_label=None, start_floor_number=1, end_floor_number=2,
                 points=[(0, 0), (.25, 0), (0, 0)])
    assert _validate_route_connectivity([], [pipe], [])["missing_slope_segment_ids"] == []
    assert _sanitary_segment_geometry(pipe)[2] == "schematic_riser"
    wb = openpyxl.Workbook()
    wb.active.title = "metadata"
    row = dict(segment_id="SOIL-RISER-F01-F02", system="soil", material="PVC", diameter_mm=100,
               from_floor=1, to_floor=2, length_m=.5, slope=None, length_basis="plan_projection_only")
    rows = [row, dict(row, segment_id="B", length_m=None, length_basis="schematic_riser"),
            dict(row, segment_id="C", length_m=3, length_basis="source_xyz_centerline"),
            dict(row, segment_id="D", to_floor=1, length_m=1.25, slope="1:100")]
    frozen = deepcopy(rows)
    _route_sheet(wb, {"model_hash": "m", "rows": rows})
    sheet = wb["แนวท่อรอตรวจ"]
    for idx in (5, 6):
        assert sheet[f"F{idx}"].value is None and sheet[f"G{idx}"].value is None
        assert "รอ" in sheet[f"I{idx}"].value
    assert sheet["G7"].value == 3 and sheet["F8"].value == 1.25
    assert rows == frozen
    assert sheet.auto_filter.ref == "A4:I8"


def _wall_panel():
    host = dict(id="W", room_id="R", floor_id="F", start_x_m=0, start_y_m=0,
                end_x_m=4, end_y_m=0, thickness_m=.1, height_m=3)
    panel = dict(panel_id="LP-1", host_wall_segment_id="W", room_id="R", floor_id="F",
                 wall_inward_normal_xy=[0, 1], position_along_wall_m=2, mounting_height_status="needs_data")
    column = dict(floor_id="F", x_m=3, y_m=.4, section_width_m=.2, section_depth_m=.2, id="C", design_run_id="A")
    arch = dict(design_run_id="A", floors=[dict(id="F", level_z_m=0)], walls=[host], openings=[],
                ancillary_geometry={"columns_v2": [column]},
                boundaries=[dict(room_id="R", vertex_order=i, x_m=x, y_m=y) for i, (x, y) in
                            enumerate([(0, 0), (4, 0), (4, 3), (0, 3)])])
    from app.services.calculators.estimate_reference import preliminary_basis

    return panel, arch, preliminary_basis("central_bkk", "full_rcbo_din_rail")


def test_work_area_is_a_draft_and_keeps_the_host_floor():
    panel, arch, choice = _wall_panel()
    original = deepcopy((panel, arch, choice))
    result = devices.review_panel_space(panel, arch, choice)
    assert (panel, arch, choice) == original
    assert result["status"] == "plan_screened" and result["installation_verified"] is False
    assert result["bottom_z_m"] == pytest.approx(1.34)
    assert result["top_z_m"] == pytest.approx(1.66)
    assert panel["mounting_height_status"] == "needs_data"
    col = arch["ancillary_geometry"]["columns_v2"][0]
    col.update(x_m=2, floor_id="elsewhere")
    assert devices.review_panel_space(panel, arch, choice)["status"] == "needs_data"
    col.update(floor_id="F")
    assert devices.review_panel_space(panel, arch, choice)["obstacles"] == ["column:C"]
    col.update(design_run_id="foreign")
    with pytest.raises(ValueError, match="another run"):
        devices.review_panel_space(panel, arch, choice)
    arch["floors"][0]["level_z_m"] = None
    assert "top_z_m" not in devices.review_panel_space(panel, arch, choice)


@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize("gap_m, slides", [(.055, True), (.12, False), (-.1, False)])
def test_panel_space_holds_for_every_hinge_position_in_the_wall(side, gap_m, slides):
    """The leaf opens beside the panel. Half the 150 mm wall and 20 mm of finish can bring it 95 mm closer."""
    _, arch, choice = _wall_panel()
    arch["ancillary_geometry"]["columns_v2"][0]["y_m"] = 2.8  # Away from the panel wall, so only the leaf decides.
    room = dict(id="R", name="Hall", type="hallway", floor_number=1, floor_id="F")

    def locate():
        return devices.locate_main_panel(rooms=[room], architecture=arch, panel_id="LP-1", panel_choice=choice)

    first = locate()
    half = choice["panel"]["working_clearance_mm"]["width"] / 2000
    face = first["position_along_wall_m"] + side * (half + gap_m + .9)
    low, high = (3, 0) if side < 0 else (0, 3)
    arch["walls"].append(dict(id="D", room_id="X", floor_id="F", start_x_m=face, start_y_m=low,
                              end_x_m=face, end_y_m=high, thickness_m=.15, height_m=3))
    arch["openings"].append(dict(id="door", opening_type="door", floor_id="F", room_id="X", wall_segment_id="D",
                                 position_along_wall_m=1.6 if side < 0 else .5, width_m=.9,
                                 swing_side="right" if side < 0 else "left", swing_direction="inward"))
    drawn = devices.review_panel_space(first, arch, choice, any_hinge=False)
    worst = devices.review_panel_space(first, arch, choice, detail_sweeps=True)
    assert drawn["obstacles"] == ([] if gap_m > 0 else ["door_swing"])
    assert worst["obstacles"] == ([] if gap_m > .095 else ["door_swing"])
    assert worst["door_hinge_basis"] == "any_position_in_wall"
    if worst["obstacles"]:
        assert "working_space" in worst["door_swing_zones"]

    chosen = locate()
    review = devices.review_panel_space(chosen, arch, choice)
    assert review["status"] == "plan_screened" and review["obstacles"] == []
    moved = chosen["position_along_wall_m"] - first["position_along_wall_m"]
    if slides:
        assert .04 <= -side * moved <= .30
    elif gap_m > 0:
        assert chosen == first
    else:
        assert abs(moved) > .30


@pytest.mark.parametrize("points, verdict", [
    ([[0, .1], [4, .1]], "needs_z_over_panel"),
    ([[0, .1, 1.5], [4, .1, 1.5]], "axis_intersects"),
    ([[0, .1, 0], [4, .1, 3]], "axis_intersects"),
    ([[2, .1, 0], [2, .1, 3]], "axis_intersects"),
    ([[0, .1, 2], [4, .1, 2]], "axis_above"),
    ([[0, .1, 0], [4, .1, 0]], "axis_below"),
    ([[0, .6], [4, .6]], "work_area_projection"),
    ([[0, 2], [4, 2]], "outside_projection"),
])
def test_panel_projection_does_not_invent_invert_or_clearance(points, verdict):
    from app.services.mep_materializer import _panel_route_review

    panel, arch, choice = _wall_panel()
    panel["placement_review"] = devices.review_panel_space(panel, arch, choice)
    path, _, basis = _sanitary_segment_geometry(_pipe(points=points))
    assert _panel_route_review(path, basis, panel) == verdict
    assert _panel_route_review(path, "schematic_riser", panel) == "schematic"
    assert _panel_route_review(path, basis, None) == "needs_panel"


@pytest.mark.parametrize("levels, verdict", [
    ([0, -.01, -.02], "consistent"), ([0, -.03, -.02], "reverse"),
    ([0, -.005, -.02], "below_slope"), ([0, None, -.02], "needs_elevations"),
    ([0, 0, 0], "below_slope"),
])
def test_gravity_checks_each_leg_in_declared_direction(levels, verdict):
    from app.services.mep_materializer import _grade_review

    pipe = _pipe(elevations_m=levels, points=[[0, 0], [1, 0], [1, 1]], direction_label="toward main stack")
    points, _, basis = _sanitary_segment_geometry(pipe)
    assert _grade_review(pipe, points, basis) == verdict
    assert _grade_review(pipe, points, "schematic_riser") == "schematic"


def test_bad_grade_and_unknown_direction_are_not_success():
    from app.services.mep_materializer import _grade_review, _slope_percent

    assert _slope_percent("nan%") is None and _slope_percent("1:inf") is None
    pipe = _pipe(elevations_m=[0, -.01], direction_label="unknown")
    points, _, basis = _sanitary_segment_geometry(pipe)
    assert _grade_review(pipe, points, basis) == "needs_direction"


def test_route_review_is_visible_but_does_not_price_a_pipe():
    book = openpyxl.Workbook()
    book.active.title = "metadata"
    row = dict(segment_id="A1", floor=1, slope="1:100", system="soil", material="PVC",
               diameter_mm=100, length_basis="source_xyz_centerline", length_m=2.1,
               grade_review="reverse", panel_review="axis_above")
    _route_sheet(book, {"model_hash": "r1", "rows": [row]})
    sheet = book["แนวท่อรอตรวจ"]
    assert "ย้อน" in sheet["I5"].value and "เหนือตู้" in sheet["I5"].value
    assert sheet["I5"].alignment.wrap_text and sheet["F5"].value is None and sheet["G5"].value == 2.1


def test_grade_preserves_known_faults_when_another_leg_has_no_elevations():
    from app.services.mep_materializer import _grade_review

    for levels, verdict in (([None, 0, 0.1], "reverse"), ([0, -0.001, None], "below_slope"),
                            ([0, -0.01, None], "needs_elevations"), ([0, 0, 0.01], "reverse")):
        pipe = _pipe(points=[[0, 0], [1, 0], [1, 1]], elevations_m=levels, direction_label="toward stack")
        points, _, basis = _sanitary_segment_geometry(pipe)
        assert _grade_review(pipe, points, basis) == verdict


def test_malformed_slope_is_never_a_positive_grade():
    from app.services.mep_materializer import _slope_percent

    assert _slope_percent("1:100") == _slope_percent("1%") == 1
    for value in (True, 1, [], {}, "1:0", "1:2:3"):
        assert _slope_percent(value) is None


def test_pipe_quantities_use_one_floor_per_axis_and_skip_legacy_projections():
    from app.services.generators.pipe_quantities import route_quantities

    riser = dict(segment_id="s1", system="supply", floor=None, from_floor=2, to_floor=1,
                 length_basis="source_xyz_centerline", diameter_mm=32, length_m=3.012, missing_z=0, slope=None)
    branch = dict(riser, segment_id="s2", floor=1, from_floor=None, to_floor=None, length_m=2.3)
    register = {"designed_terminal": {"revision": 1}, "rows": [riser, branch]}
    assert route_quantities(register) == {(1, "supply", 32, "—"): (2, 5.312)}
    assert route_quantities({"rows": [dict(branch, length_basis="plan_projection_only")]}) == {}
    for change in ({"segment_id": "s1"}, {"missing_z": 1}, {"length_basis": "schematic_riser"},
                   {"length_m": None}, {"length_m": float("nan")}, {"length_m": -1}, {"floor": None}, {"floor": True},
                   {"floor": 1.5}, {"from_floor": "1"}):
        with pytest.raises(ValueError):
            route_quantities(dict(register, rows=[riser, dict(branch, **change)]))


def test_a2_white_cover_requires_an_opaque_fill_and_a_later_foreground_outline():
    import pymupdf
    from app.services.generators.elevation_pdf_contour_proof import is_elevation_cover

    with pymupdf.open() as pdf:
        page = pdf.new_page()
        area = pymupdf.Rect(10, 30, 120, 90)
        page.draw_rect(area, color=None, fill=(1, 1, 1))
        # MUJI side view has two adjacent walls over one cover. A single
        # coincident fill and stroke may be coalesced into one PDF path.
        page.draw_rect(pymupdf.Rect(10, 30, 70, 90), color=(0, 0, 0))
        page.draw_rect(pymupdf.Rect(70, 30, 120, 90), color=(0, 0, 0))
        page.draw_rect(area, color=None, fill=(1, 1, 1))
        first, left, right, late = page.get_drawings()
    outlines = [left, right]
    assert is_elevation_cover(first, outlines, .03)
    assert not is_elevation_cover(late, outlines, .03)
    assert not is_elevation_cover(dict(first, fill_opacity=.5), outlines, .03)
    assert not is_elevation_cover(dict(first, type="fs"), outlines, .03)
    assert not is_elevation_cover(dict(first, fill=(.75, .75, .75)), outlines, .03)
    assert not is_elevation_cover(first, [right], .03)
    assert not is_elevation_cover(first, [left], .03)


def test_pipe_wall_schedule_distinguishes_openings_contacts_and_duplicate_wall_faces():
    from app.services.generators.pipe_quantities import wall_crossings

    wall = dict(id="a", floor_id="f", start_x_m=2., start_y_m=0., end_x_m=2., end_y_m=5., height_m=3.)
    reverse = dict(wall, id="b", start_y_m=5., end_y_m=0.)
    opening = dict(wall_segment_id="b", position_along_wall_m=3., width_m=1., sill_height_m=.8, height_m=1.)
    geometry = {"floors": [dict(id="f", floor_number=1, level_z_m=.5)],
                "walls": [wall, reverse], "openings": [opening]}
    routes = {"supply": [(0., 1.5, 1.), (4., 1.5, 2.)],
              "drain": [(0., 1.5, .9), (4., 1.5, .7)],
              "below": [(0., 1.5, .3), (4., 1.5, .1)],
              "end": [(0., 3., 1.), (2., 3., 1.)],
              "along": [(2., 1., 2.), (2., 3., 2.)]}
    hits = wall_crossings(geometry, routes)
    assert len(hits) == 4
    found = {r["pipe"]: r for r in hits}
    assert found["supply"]["kind"] == "opening" and found["supply"]["z"] == 1.5
    assert found["drain"]["kind"] == "wall" and found["drain"]["z"] == .8
    assert found["end"]["kind"] == "contact" and found["along"]["kind"] == "along"
    assert all(r["walls"] == ["a", "b"] for r in hits)
    with pytest.raises(ValueError):
        wall_crossings(geometry, {"missing": [(0., 3., None), (4., 3., 1.)]})


def test_printed_pipe_floors_match_reloaded_routes_without_losing_riser_direction():
    from app.services.generators.pipe_quantities import floor_span

    assert floor_span(2, None, None) == floor_span(2, 2, 2) == (2, 2)
    assert floor_span(None, 1, 2) == floor_span(1, 1, 2) == (1, 2)
    assert floor_span(None, 2, 1) == (2, 1)
    with pytest.raises(ValueError):
        floor_span(1, 2, 2)
    with pytest.raises(ValueError):
        floor_span(None, None, 2)


def test_vehicle_clearance_uses_full_width_ramp_and_unrounded_pipe_invert():
    from app.services.calculators.clearance_geometry import ClearanceSourceError, check_vehicle_route

    def patch(kind, y1, y2, start=0):
        return {"id": kind, "kind": kind, "polygon_mm": [[0, y1], [4000, y1], [4000, y2], [0, y2]],
                "surface_mm": [[0, y1, start], [4000, y1, start], [0, y2, 0], [4000, y2, 0]]}

    path = {"run_id": "R", "segments": [patch("approach", -1200, -200, 100), patch("portal", -200, 0),
                                       patch("bay", 0, 6000)]}
    head = {"id": "door", "run_id": "R", "kind": "opening_head",
            "polygon_mm": path["segments"][1]["polygon_mm"], "bottom_z_mm": 2600}
    pipe = {"id": "P-1", "run_id": "R", "kind": "pipe", "outer_diameter_mm": 100,
            "axis_mm": [[3950, 2500, 2650], [3950, 4500, 2650]]}
    assert check_vehicle_route(path, [head, pipe])["status"] == "PASS"
    for bottom in (2599, 2599.999):
        lowered = {**pipe, "axis_mm": [[x, y, bottom + 50] for x, y, _ in pipe["axis_mm"]]}
        result = check_vehicle_route(path, [head, lowered])
        fault, = result["failures"]
        assert result["status"] == "FAIL" and fault["obstacle_id"] == "P-1"
        assert fault["segment_id"] == "bay" and fault["xyz_mm"][2] == bottom
        assert fault["missing_mm"] == pytest.approx(2600 - bottom)
        outside = {**lowered, "axis_mm": [[4100, y, z] for _, y, z in lowered["axis_mm"]]}
        assert check_vehicle_route(path, [head, outside])["status"] == "PASS"
    # A DN100 riser whose centre is 56 mm outside has 1 mm of its physical body inside.
    from app.services.calculators.clearance_geometry import rain_vehicle_obstacles
    from app.services.calculators.pipe_dimensions import PROFILE, PVC

    riser = dict(id="RW:1", kind="rain_pipe", direction=[0, 0, -1], length_m=3,
                 dn_mm=100, outer_diameter_mm=114, radius_m=.057, price_code="SAN-PVC-4", dimension_source=PVC)
    scene = {"rain_pipe_dimension_profile": PROFILE, "roof_details": [riser]}
    assert rain_vehicle_obstacles({}, "R") == []
    for x, status in [(4.058, "PASS"), (4.056, "FAIL"), (4.058, "PASS")]:
        riser["origin_m"] = [x, 2, 3.1]
        bodies = rain_vehicle_obstacles(scene, "R")
        outcome = check_vehicle_route(path, [head, *bodies])
        assert outcome["status"] == status
        if status == "FAIL":
            assert outcome["lowest"]["obstacle_id"] == "RW:1"
    riser["radius_m"] = .05
    with pytest.raises(ClearanceSourceError, match="RW:1"):
        rain_vehicle_obstacles(scene, "R")
    with pytest.raises(ClearanceSourceError, match="Missing rain"):
        rain_vehicle_obstacles({**scene, "roof_details": []}, "R")
    # Wall-mounted plates can encroach even with a clear centre point.
    from app.services.calculators.clearance_geometry import plate_footprint_mm, wall_plate_reservation

    reservation = wall_plate_reservation(dict(path, floor_id="F", room_id="bay"))
    for normal, sign, edge in (((1, 0), -1, 0), ((-1, 0), 1, 4000)):
        for distance in (15, 9, 15):
            x = (edge + sign * distance) / 1000
            face = plate_footprint_mm(reservation, (x, 2), normal)
            wall = dict(id="S1", kind="wall_plate", run_id="R", bottom_z_mm=1140,
                        polygon_mm=list(face.exterior.coords)[:-1])
            result = check_vehicle_route(path, [head, wall])
            if distance == 9:
                assert result["status"] == "FAIL" and result["lowest"]["obstacle_id"] == "S1"
                assert result["lowest"]["clear_mm"] == 1140
            else:
                assert result["status"] == "PASS"
    with pytest.raises(ClearanceSourceError, match="normal"):
        plate_footprint_mm(reservation, (0, 0), (0, 0))
    # Centre outside the route, edge extending 35 mm over the bay.
    from app.services.bim_lapin.pipe_axis_review import _structural_prisms
    from app.services.calculators.clearance_geometry import _surface_light_obstacle

    envelope = {"schema": "scaffold.surface_light_envelope/1", "room_id": "park", "floor_id": "F1",
                "diameter_mm": 170, "depth_mm": 76}
    slab = {"id": "S", "exterior_m": [[0, 0], [5, 0], [5, 6], [0, 6]], "thickness_m": .15}
    for z in (2676, 2675, 2676):
        ref = {"element_id": "S", "floor_id": "F1", "category": "slabs", "target_source": "exposed_slab",
               "underside_z_m": z / 1000, "clearance_body": envelope}
        device = {"id": "L-1", "x_m": 4.05, "y_m": 3, "room_id": "park", "floor_id": "F1",
                  "mounting_height_m": z / 1000, "mounting_height_source": ref}
        host = {**slab, "z_top_m": z / 1000 + .15}
        solids = _structural_prisms({"slabs": [host]})
        body = _surface_light_obstacle(device, envelope, solids, 0, "R")
        result = check_vehicle_route(path, [head, body])
        assert result["status"] == ("FAIL" if z == 2675 else "PASS")
        if z == 2675:
            assert result["lowest"]["obstacle_id"] == "L-1" and result["minimum_mm"] == 2599
        for damage in ({"room_id": "other"}, {"floor_id": "other"}, {"mounting_height_m": 2.6},
                       {"mounting_height_source": {**ref, "element_id": "foreign"}}):
            with pytest.raises(ClearanceSourceError, match="L-1"):
                _surface_light_obstacle({**device, **damage}, envelope, solids, 0, "R")
        hole = [[4.1, 3], [4.12, 3], [4.12, 3.02], [4.1, 3.02]]
        with pytest.raises(ClearanceSourceError, match="L-1"):
            _surface_light_obstacle(device, envelope, _structural_prisms({
                "slabs": [{**host, "holes_m": [hole]}]}), 0, "R")

    bridge = {**head, "id": "bridge", "polygon_mm": path["segments"][0]["polygon_mm"], "bottom_z_mm": 2699}
    assert check_vehicle_route(path, [head, bridge])["minimum_mm"] == pytest.approx(2599)
    for index in range(3):
        cut = deepcopy(path)
        del cut["segments"][index]
        assert check_vehicle_route(cut, [head])["status"] == "NEEDS_DATA"
    assert check_vehicle_route(None, [head])["status"] == "NEEDS_DATA"
    with pytest.raises(ClearanceSourceError, match="P-1"):
        check_vehicle_route(path, [head, {**pipe, "run_id": "other"}])


def _check_landing_wall():
    from uuid import uuid4

    from shapely.geometry import box

    wall = dict(id="w", floor_id="lower", start_x_m=0., end_x_m=1.2,
                start_y_m=0., end_y_m=0., thickness_m=.15)
    other = dict(wall, id="other", floor_id="upper")
    location = dict(floor_id="lower", landing_id="landing", landing_vertices_m=[
        (0, 0), (1.2, 0), (1.2, 1), (0, 1)],
        light_anchor_m=dict(x_m=.6, y_m=.5), switch_anchor_m=dict(x_m=.2, y_m=.5))
    opening = dict(floor_id="lower", wall_segment_id="w", opening_type="opening",
                   position_along_wall_m=.1, width_m=1.)

    def place(walls, openings=(), lane=None):
        control = devices.ElectricalPlacementDraft(
            id=uuid4(), circuit_key="stairs", room_id=None, floor_id="lower", device_type="switch",
            mounting="wall", x_m=.2, y_m=.5, label="S", source_status="derived_preliminary",
            properties={"mounting_height_m": 1.2},
        )
        group = {0: [control]}
        devices._host_landing_controls(
            group, [{"stair_lighting_group": {"floor_locations": [location]}}],
            walls, openings, {}, lane, "lower", None,
        )
        return group[0][0]

    selected = place([other, wall])
    assert selected.properties["host_wall_segment_id"] == "w"
    assert selected.y_m == pytest.approx(.085)
    assert selected.properties["wall_inward_normal_xy"] == [0, 1]
    assert selected.properties["planning_anchor_m"] == location["switch_anchor_m"]
    assert selected.x_m == place([wall, other]).x_m
    for pending in (place([other]), place([wall, other], [opening]),
                    place([wall], lane=box(0, 94, 1200, 100))):
        assert pending.properties["landing_wall_review"] == "NEEDS_DATA"
        assert "host_wall_segment_id" not in pending.properties


def test_stair_headroom_measures_tread_edges_landings_and_roof_coverage_before_rounding():
    from app.services.calculators.clearance_geometry import stair_headroom
    from app.services.calculators.stair_geometry import solve_u_stair

    _check_landing_wall()
    stair = solve_u_stair(bottom_level_mm=0, top_level_mm=3200)
    roof = {"id": "roof", "kind": "roof", "run_id": "r",
            "polygon_mm": [[-500, -500], [3000, -500], [3000, 5000], [-500, 5000]], "bottom_z_mm": 6200}
    # A corner of the turn landing, well away from the centreline.
    beam = {"id": "B", "kind": "beam", "run_id": "r",
            "polygon_mm": [[0, 3900], [20, 3900], [20, 4000], [0, 4000]], "bottom_z_mm": 3500}
    def measure(*rows):
        return stair_headroom(stair, rows, run_id="r", shaft_id="s")

    at_limit = measure(roof, beam)
    assert at_limit["status"] == "PASS" and at_limit["measured_mm"] == 1900
    assert len(at_limit["surfaces"]) == 19 and at_limit["lowest"]["surface_id"] == "LANDING-TURN"
    low = measure(roof, {**beam, "bottom_z_mm": 3499.999})
    assert low["status"] == "FAIL" and low["lowest"]["obstacle_id"] == "B"
    assert low["measured_mm"] == pytest.approx(1899.999)
    assert measure(roof)["measured_mm"] == 3000
    assert measure(beam)["status"] == "NEEDS_DATA"
    assert measure({**roof, "polygon_mm": [[0, 0], [2199, 0], [2199, 5000], [0, 5000]]})["status"] == "NEEDS_DATA"
    with pytest.raises(ValueError, match="B"):
        measure(roof, {**beam, "run_id": "other"})


def test_beam_drop_keeps_one_net_board_and_counts_only_exposed_returns():
    from shapely.geometry import Polygon, box

    from app.services.calculators.clearance_geometry import beam_drop_rows, split_ceiling

    surface = box(0, 0, 4000, 3000).difference(box(500, 500, 1000, 1500))
    for x, sides in [(0, 1), (2000, 2), (4000, 1)]:
        beam = {"id": "B", "start_x_m": x / 1000, "end_x_m": x / 1000, "start_y_m": 0, "end_y_m": 3,
                "width_m": .2, "depth_m": .6, "top_z_m": 3.2}
        drops = beam_drop_rows(surface, [beam], spec_id="00000000-0000-0000-0000-000000000001",
                               room_id="room", floor_z_mm=0, ceiling_mm=2700, board_mm=9)
        drop, = drops
        assert drop["beam_id"] == "B" and drop["height_above_floor_mm"] == 2551
        low = Polygon(drop["polygon_mm"])
        main, returns = split_ceiling(surface, drops, 2700)
        assert low.intersection(main).area == 0
        assert (main.area + low.area) / 1e6 == 11.5
        assert low.area == 149 * sides * 3000
        assert returns == pytest.approx(sides * 3000 * 149, abs=.001)


def test_guard_profile_reaches_scene_ifc_and_closed_preview_solids():
    from app.services.bim_lapin.preview_renderer import _build_scene_mesh
    from app.services.bim_lapin.scene_compiler import _build_stairs_and_voids
    from app.services.calculators.stair_geometry import StairDesignProfile, solve_u_stair

    storeys = [{"id": "F1", "floor_number": 1, "elevation_m": .3},
               {"id": "F2", "floor_number": 2, "elevation_m": 3.5}]
    for mirror in (True, False):
        profile = StairDesignProfile(rail_centreline_height_mm=975, guard_intrusion_allowance_mm=50,
                                     guard_post_setback_mm=25)
        source = solve_u_stair(bottom_level_mm=300, top_level_mm=3500, rotation_deg=90,
                               mirror_x=mirror, profile=profile)
        shaft = {"id": "s", "floor_id": "F1", "properties": {"stair_geometry": source}}
        stairs, voids = _build_stairs_and_voids([shaft], storeys, {s["id"]: s for s in storeys})
        stair, = stairs
        assert len(voids) == 1 and len(stair["railings"]) == 4
        assert all(rail["height_m"] == .975 for rail in stair["railings"])
        from app.services.bim_lapin.stair_guard import guard_members

        rail = stair["railings"][0]
        posts, bars = guard_members(rail)
        assert len(posts) == 9 and len(bars) == 16
        assert posts[0]["origin_m"][2] == pytest.approx(stair["flights"][0]["steps"][0]["z_top_m"])
        assert posts[-1]["origin_m"][2] == pytest.approx(stair["landings"][0]["z_top_m"])
        assert {bar["width_m"] for bar in bars} == {.045, .024}
        isolated = {"stairs": [{"id": "s", "railings": [rail]}]}
        tris, points = _build_scene_mesh(isolated, mode="clay_solid", only_stairs=True)
        assert len(tris) == 12 * (len(posts) + len(bars))
        assert points[:, 2].min() == pytest.approx(posts[0]["origin_m"][2])
        assert points[:, 2].max() == pytest.approx(rail["points_m"][-1][2] + .025)
        _, cut = _build_scene_mesh(isolated, mode="clay_solid", only_stairs=True,
                                   cut_z_m=1.8, stair_min_z_m=1.0)
        assert cut[:, 2].min() >= 1.0 - 1e-8 and cut[:, 2].max() <= 1.8 + 1e-8
        with pytest.raises(ValueError, match="rail"):
            guard_members({**rail, "height_m": float("nan")})


def test_hip_storey_and_wall_lift_are_minimal_replayable_and_preserve_user_heights():
    from app.services.hip_preliminary import apply_storey_height, raised_wall_height_mm
    from app.services.brief_materialization import _preliminary_wall_height_m, _preliminary_vehicle_opening_height_m

    pilot = {"archetype_id": "SC-2F-HIP", "frame_study": "fixed-frame-1217-v1"}
    old = {"value": 3., "source": "system_default"}
    spec = {"engineering": {"floor_to_floor_m": old}, "program": {"floor_count": {"value": 2}},
            "architecture": {"ceiling_targets_m": {"bedroom": 2.70, "parking": 3.}}}
    apply_storey_height(spec, pilot)
    saved = deepcopy(spec)
    apply_storey_height(spec, pilot)
    assert saved == spec
    storey = spec["engineering"]["floor_to_floor_m"]["value"] * 1000
    assert storey - 600 >= 2600 > storey - 1 - 600
    wall = _preliminary_wall_height_m(spec)
    assert min(_preliminary_vehicle_opening_height_m(spec, wall) * 1000, storey - 600) == 2600
    apply_storey_height(spec, None)
    assert spec["engineering"]["floor_to_floor_m"] == old
    for explicit in (3.4, {"value": 3.1, "source": "user"}, {"value": 3.3, "source": "engineer"}):
        spec["engineering"]["floor_to_floor_m"] = explicit
        apply_storey_height(spec, pilot)
        assert spec["engineering"]["floor_to_floor_m"] == explicit
    for current in (3000, 3130):
        height, basis = raised_wall_height_mm(floor_z_mm=3200, ceiling_mm=2700, wall_top_mm=3200 + current,
                                              roof_underside_mm=3200 + current, wall_height_mm=3000)
        assert height == 3130 and basis["lift_mm"] == 130
        assert height > basis["required_above_floor_mm"] >= height - 1
    # A 3 mm deficit relative to the wall leaves a 3132 mm requirement.
    # A 3133 mm opening would reload against a 3130 mm host.
    for current in (3000, 3140):
        height, basis = raised_wall_height_mm(floor_z_mm=3200, ceiling_mm=2700, wall_top_mm=3200 + current,
                                              roof_underside_mm=3200 + current - 3, wall_height_mm=3000)
        assert height == 3140 and basis["step_mm"] == 10
        assert height - 3 > basis["required_above_floor_mm"] >= height - 3 - basis["step_mm"]
    assert raised_wall_height_mm(floor_z_mm=3200, ceiling_mm=2700, wall_top_mm=6500,
                                 roof_underside_mm=6500, wall_height_mm=3300)[0] == 3300


def test_shared_din_rows_respect_main_phase_and_capacity():
    from app.services.calculators.din_panel import rail_layout

    schedule = {"X": ["a", "b", "c", "d"], "Y": ["e"]}
    plan = rail_layout(schedule, ("X", "X", "Y"), modules=8, main_modules=3)
    assert plan["circuit_slots"] == {"a": [1], "b": [2], "c": [3], "d": [4], "e": [7]}
    assert plan["ways"][0]["start_module"] == 4 and plan["ways"][2]["start_module"] == 1
    assert plan["ways"][6]["phase"] == "Y" and plan["ways"][6]["row"] == 3
    assert [w["slot"] for w in plan["ways"] if w["reserved"]] == [5, 6, 8, 9, 10]
    for broken in ({"X": ["a"] * 2}, {"Y": ["a"], "X": ["a"]}, {"X": list("abcdefg")}, {"Z": ["a"]}):
        with pytest.raises(ValueError):
            rail_layout(broken, ("X", "X", "Y"), modules=8, main_modules=3)


def test_head_verification_uses_shared_legs_once_per_supply_path():
    from types import SimpleNamespace

    from app.services.calculators.pump_duty import supply_head_check
    from app.services.calculators.sanitary import hazen_williamns_head_loss

    def pipe(key, start, end, dn, target=None):
        return SimpleNamespace(system_class="supply", material="PPR", segment_id=key, fixture_id=target,
                               points=[start[:2], end[:2]], elevations_m=[start[2], end[2]], diameter_mm=dn)

    trunk = pipe("S1", (0, 0, 0), (0, 0, 3), 32)
    short = pipe("S2", (0, 0, 3), (1, 0, 3), 20, "sink")
    long = pipe("S3", (0, 0, 3), (0, 4, 3), 20, "shower")
    duty = dict(calculation_peak_flow_lpm=30, head_m=20)
    evidence = supply_head_check([trunk, short, long], 0, duty)
    hf = hazen_williamns_head_loss(30, 26.2, 3) + hazen_williamns_head_loss(15, 16.2, 4)
    assert evidence["fixture_id"] == "shower" and evidence["legs"] == [["S1", 0], ["S3", 0]]
    assert evidence["friction_m"] == pytest.approx(hf)
    assert evidence["required_m"] == pytest.approx(3 + 3 + hf * 1.3)
    assert evidence["meets_design_head"]
    duty["head_m"] = evidence["required_m"] - .00001
    assert not supply_head_check([trunk, short, long], 0, duty)["meets_design_head"]
    cycle = pipe("S4", (0, 4, 3), (0, 0, 0), 32)
    with pytest.raises(ValueError, match="Cycle"):
        supply_head_check([trunk, short, long, cycle], 0, duty)


def test_light_distribution_and_emitter_height_change_direct_lux_without_changing_watts():
    import math

    from app.services.calculators.boq_budget import _lighting_links
    from app.services.calculators.equipment_selection import cooling_screen, room_conditions, split_reference
    from app.services.calculators.lighting_review import DRY, SEALED, direct_lux, direct_lux_xy

    lamp = dict(id="L", type="light", floor_id="F9", room_id="east", circuit_id="C")
    zone = dict(device_ids=["L"], floor_id="F9", zone_id="east", circuit_ids=["C"], reference_code=DRY["code"])
    report = dict(run_id="R", profiles=[DRY, SEALED], zones=[zone])
    electrical = dict(coordination_devices=[lamp], lighting_review=report)
    assert _lighting_links("R", electrical) == {"L": DRY["code"]}
    zone["reference_code"] = SEALED["code"]
    assert _lighting_links("R", electrical) == {"L": SEALED["code"]}
    with pytest.raises(ValueError, match="different run"):
        _lighting_links("other", electrical)
    for bad in (dict(floor_id="F8"), dict(zone_id="west"), dict(device_ids=[]), dict(device_ids=["L", "L"])):
        with pytest.raises(ValueError, match="R"):
            _lighting_links("R", dict(electrical, lighting_review=dict(report, zones=[dict(zone, **bad)])))

    room = {"id": "synthetic", "floor_id": "F"}
    finish = {"room_id": "synthetic", "floor_id": "F", "finish_id": "C", "height_above_floor_mm": 2700}
    opening = {"room_id": "synthetic", "id": "W", "wall_segment_id": "E", "opening_type": "window",
               "width_m": 1.2, "height_m": 1.0}
    wall = {"id": "E", "start_x_m": 4, "end_x_m": 4, "start_y_m": 0, "end_y_m": 3}
    geometry = {"rooms": [room], "walls": [wall], "openings": [opening],
                "boundaries": [dict(x_m=x, y_m=y, room_id="synthetic") for x, y in [(0, 0), (4, 0), (4, 3), (0, 3)]]}

    def demand():
        envelope = room_conditions(geometry, [finish], "synthetic")
        return cooling_screen({"btu_required": 8000, "occupant_load_btu": 800, "base_btu_m2": 600},
                              envelope, 12)["btu_required"]

    assert demand() == 8000
    wall.update(start_x_m=0, end_x_m=0)
    west = demand()
    opening["width_m"] = 2
    bigger = demand()
    finish["height_above_floor_mm"] = 3000
    assert demand() > bigger > west > 8000
    with pytest.raises(ValueError, match="synthetic"):
        room_conditions(geometry, [{**finish, "floor_id": "other"}], "synthetic")
    assert split_reference(9000)["input_w"] == 860 and split_reference(12000)["outdoor_kg"] == 24
    assert split_reference(18000)["input_w"] == 1740 and split_reference(18000)["outdoor_kg"] == 32
    with pytest.raises(ValueError, match="24000"):
        split_reference(24000)

    # Absolute candela must not be scaled by the 1200 lm a second time.
    assert direct_lux(DRY, 2, 0) == pytest.approx(416.547 / 4)
    assert direct_lux(DRY, 2, 2) == pytest.approx(276.177 * math.cos(math.pi / 4) / 8)
    theta = math.radians(42.5)
    assert direct_lux(DRY, 2, 2 * math.tan(theta)) == pytest.approx(
        (303.084 + 276.177) / 2 * math.cos(theta)**3 / 4)
    for bad in (dict(ies=None), dict(ies={**DRY["ies"], "step_deg": 10}),
                dict(ies={**DRY["ies"], "candela": [0] * 19}), dict(flux_lm=960), dict(code=SEALED["code"])):
        with pytest.raises(ValueError, match="IES"):
            direct_lux({**DRY, **bad}, 2, 0)

    # Half-power directions refer to intensity, before cosine incidence and inverse-square falloff.
    axial = direct_lux_xy(SEALED, 2, 0, 0)
    for i, angle in enumerate((50, 60)):
        offset = [0., 0.]
        offset[i] = 2 * math.tan(math.radians(angle))
        assert direct_lux_xy(SEALED, 2, *offset) == pytest.approx(axial * .5 * math.cos(math.radians(angle))**3)
    assert direct_lux_xy(SEALED, 2, 2, 0) < direct_lux_xy(SEALED, 2, 0, 2)
    assert direct_lux_xy(DRY, 2, 3, 4) == direct_lux(DRY, 2, 5)
    with pytest.raises(ValueError, match="two-axis"):
        direct_lux_xy(dict(SEALED, spread_deg=[120, 120]), 2, 1, 0)
    narrow = {**SEALED, "beam_deg": 60}
    assert direct_lux(SEALED, 2, 0) == pytest.approx(960 / (4 * math.pi))
    assert direct_lux(SEALED, 4, 0) == pytest.approx(direct_lux(SEALED, 2, 0) / 4)
    assert direct_lux(narrow, 2, 0) > direct_lux(SEALED, 2, 0)
    assert direct_lux(narrow, 2, 3) < direct_lux(SEALED, 2, 3)
    for angle in (0, 180, float("nan")):
        with pytest.raises(ValueError):
            direct_lux({**SEALED, "beam_deg": angle}, 2, 0)


def test_pump_curve_requires_the_simultaneous_unrounded_duty_and_frozen_source():
    from app.services.calculators.pump_duty import match_duty, validate_duty

    mini = match_duty(62.459294, 20)
    assert mini["code"] == "DAB-ESYBOX-MINI3" and mini["input_w"] == 850 and mini["current_a"] == 4.8
    assert mini["available_head_m"] == pytest.approx(23 - .9 * 2.459294)
    full = match_duty(71.165742, 20)
    assert full["code"] == "DAB-ESYBOX" and full["input_w"] == 1400 and full["current_a"] == 10
    assert full["available_head_m"] == pytest.approx(41.5 - .65 * 1.165742)
    assert match_duty(70, 14)["code"] == mini["code"]
    assert match_duty(70, 14.00001)["code"] != mini["code"]
    for flow, head in ((70, 42), (130, 1), (0, 10), (float("nan"), 10)):
        with pytest.raises(ValueError):
            match_duty(flow, head)
    for key, bad in (("input_w", 500), ("flow_lpm", 62.), ("code", mini["code"]), ("material_thb", 1)):
        with pytest.raises(ValueError, match="duty"):
            validate_duty({**full, key: bad}, 71.165742, 20)
    assert validate_duty(full, 71.165742, 20) == full


def test_pipe_parts_follow_branch_vertices_without_percentage_or_duplicate_tees():
    from app.services.calculators.pipe_accessories import takeoff

    main = dict(id="header", material="PPR", dn_mm=32,
                points=[[0, 0, 2], [1, 0, 2], [2, 0, 2], [2, 1, 2]])
    branch = dict(id="sink", material="PPR", dn_mm=20, points=[[1, 0, 2], [1, 1, 2]])
    buried = dict(id="buried", material="PVC", dn_mm=100, points=[[0, 1, -1], [3, 1, -1]])
    from app.services.calculators.pipe_accessories import check_supports

    rows = takeoff([main, branch, buried], 0)
    check = check_supports([main, branch, buried], rows, 0)
    assert check["support_count"] == 8
    moved_support = {**rows[0], "xyz_m": [0.25, 0.001, 2]}
    with pytest.raises(ValueError, match="off axis"):
        check_supports([main, branch, buried], [moved_support, *rows[1:]], 0)
    with pytest.raises(ValueError, match="spacing"):
        check_supports([main, branch, buried], rows[1:], 0)
    assert rows == takeoff([buried, branch, main], 0)
    assert len({r["id"] for r in rows}) == len(rows)
    tee, = [r for r in rows if r["kind"] == "tee"]
    assert tee["xyz_m"] == [1, 0, 2] and tee["pipe_ids"] == ["header", "sink"]
    assert tee["material_thb"] == 50.29
    bend, = [r for r in rows if r["kind"] == "elbow"]
    assert bend["xyz_m"] == [2, 0, 2] and bend["material_thb"] == 35.31
    assert all("buried" not in r["pipe_ids"] for r in rows)
    moved = {**branch, "points": [[1, 0, 2], [1, 2, 2]]}
    after = takeoff([main, moved, buried], 0)
    assert [r for r in after if r["pipe_ids"] != ["sink"]] == [r for r in rows if r["pipe_ids"] != ["sink"]]
    assert len(after) > len(rows)
    assert takeoff([main, branch, buried], 0) == rows
    with pytest.raises(ValueError):
        takeoff([main, {**main, "id": "copy"}], 0)
