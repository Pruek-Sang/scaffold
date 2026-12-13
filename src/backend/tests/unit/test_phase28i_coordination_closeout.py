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
