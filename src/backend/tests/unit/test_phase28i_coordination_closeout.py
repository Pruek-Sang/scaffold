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
