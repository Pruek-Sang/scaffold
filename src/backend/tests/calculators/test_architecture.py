"""
Unit tests for architecture.py — space planning and quantity takeoff.
"""

from __future__ import annotations

import pytest
import math
import json

from app.services.calculators.architecture import (
    circulation_area,
    floor_finish_quantity,
    gross_floor_area,
    net_usable_area,
    perimeter,
    room_area,
    wall_area,
)
from app.services.calculators.roof_geometry import solve_rectangular_roof
from app.services.calculators.stair_geometry import StairDesignProfile, solve_u_stair


class TestStairSourceGeometry:
    @pytest.mark.parametrize("height", [2800, 3000, 3150, 3200, 3500])
    @pytest.mark.parametrize("rotation", [0, 90, 180, 270])
    def test_actual_rises_treads_landings_and_reservation(self, height, rotation):
        source = solve_u_stair(bottom_level_mm=3000, top_level_mm=3000 + height,
                              origin_x_mm=700, origin_y_mm=900, rotation_deg=rotation)
        assert source == solve_u_stair(bottom_level_mm=3000, top_level_mm=3000 + height,
                                      origin_x_mm=700, origin_y_mm=900, rotation_deg=rotation)
        flights = source["flights"]
        risers = [r for flight in flights for r in flight["risers"]]
        assert [r["index"] for r in risers] == list(range(1, source["riser_count"] + 1))
        measured_rises = [max(p[2] for p in r["vertices_mm"]) - min(p[2] for p in r["vertices_mm"])
                          for r in risers]
        assert sum(measured_rises) == pytest.approx(height)
        assert max(measured_rises) - min(measured_rises) < 1e-8
        assert max(measured_rises) <= 200
        assert flights[0]["end_level_mm"] == flights[1]["start_level_mm"]
        assert source["landings"][1]["level_mm"] == flights[0]["end_level_mm"]
        assert flights[-1]["end_level_mm"] == 3000 + height
        for flight in flights:
            first = flight["risers"][0]["vertices_mm"]
            last = flight["risers"][-1]["vertices_mm"]
            travel = [sum(p[i] for p in last) - sum(p[i] for p in first) for i in (0, 1)]
            a, b, c = first[:3]
            ab, ac = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
            normal = [ab[1]*ac[2]-ab[2]*ac[1], ab[2]*ac[0]-ab[0]*ac[2]]
            assert sum(n*t for n, t in zip(normal, travel)) < 0, "Riser face must face descending travel"
        rect = source["reservation_mm"]
        for flight in flights:
            assert len(flight["treads"]) == flight["riser_count"] - 1
            for tread in flight["treads"]:
                a, b, c, d = tread["vertices_mm"]
                assert math.dist(a, b) == pytest.approx(1000)
                assert math.dist(b, c) == pytest.approx(260)
                assert a[2] == b[2] == c[2] == d[2]
        all_parts = [r["vertices_mm"] for r in risers]
        all_parts += [t["vertices_mm"] for f in flights for t in f["treads"]]
        all_parts += [landing["vertices_mm"] for landing in source["landings"]]
        for part in all_parts:
            for x, y, _ in part:
                assert rect["x"] <= x <= rect["x"] + rect["width"]
                assert rect["y"] <= y <= rect["y"] + rect["length"]
        assert source["headroom"]["measured_mm"] is None
        assert source["headroom"]["status"] == "needs_data"
        assert "STAIR_ACCESS_COORDINATION_GAP" in source["engineering_gaps"]
        assert "quantities" not in source

    @pytest.mark.parametrize("changes", [
        {"top_level_mm": 0}, {"top_level_mm": float("nan")},
        {"top_level_mm": True}, {"top_level_mm": 6001},
        {"origin_x_mm": float("inf")}, {"origin_x_mm": 10**400},
        {"rotation_deg": 45}, {"rotation_deg": True},
        {"available_width_mm": 2199}, {"available_length_mm": 4079},
        {"profile": {}},
    ])
    def test_invalid_or_nonfitting_stair_is_not_squeezed(self, changes):
        inputs = {"bottom_level_mm": 0, "top_level_mm": 3000, **changes}
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: stair"):
            solve_u_stair(**inputs)

    @pytest.mark.parametrize("changes", [
        {"clear_width_mm": 799}, {"target_rise_mm": 201},
        {"net_going_mm": 219}, {"landing_depth_mm": 999},
        {"forecourt_depth_mm": 999}, {"flight_gap_mm": -1},
        {"net_going_mm": True}, {"rail_centreline_height_mm": 0},
    ])
    def test_invalid_profile_is_not_a_rendering_default(self, changes):
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: stair"):
            StairDesignProfile(**changes)

    def test_explicit_dimensions_change_source_and_rotated_fit_checks(self):
        profile = StairDesignProfile(clear_width_mm=1100, landing_depth_mm=1100,
                                     forecourt_depth_mm=1100, net_going_mm=280)
        source = solve_u_stair(bottom_level_mm=0, top_level_mm=3000,
                              profile=profile, rotation_deg=90,
                              available_width_mm=4440, available_length_mm=2400)
        assert source["reservation_mm"] == {"x": 0, "y": 0, "width": 4440, "length": 2400}
        baseline = solve_u_stair(bottom_level_mm=0, top_level_mm=3000)
        assert source["geometry_sha256"] != baseline["geometry_sha256"]

    def test_numeric_rotation_is_canonical_json_not_a_transport_dependent_hash(self):
        from decimal import Decimal
        source = solve_u_stair(bottom_level_mm=0, top_level_mm=3000, rotation_deg=90)
        assert solve_u_stair(bottom_level_mm=0, top_level_mm=3000,
                             rotation_deg=Decimal("90")) == source


class TestSolvedRoofGeometry:
    """Check physical faces independently of renderer labels/declared totals."""

    @staticmethod
    def solve(family: str, **changes: object) -> dict:
        inputs = {
            "footprint_mm": [(0.0, 0.0), (10000.0, 0.0), (10000.0, 6000.0), (0.0, 6000.0)],
            "roof_type": family,
            "slope_deg": 30.0,
            "eave_elevation_mm": 6000.0,
            "overhang_mm": 500.0,
            "slope_direction_deg": 90.0,
        }
        inputs.update(changes)
        return solve_rectangular_roof(**inputs)

    @pytest.mark.parametrize("family,count", [("gable_roof", 6), ("hip_roof", 4), ("mono_pitch", 4)])
    def test_source_fascia_faces_have_real_drop_and_independent_takeoff(self, family, count):
        from copy import deepcopy
        from app.services.calculators.roof_geometry import build_roof_edge_trim, validate_roof_edge_trim
        roof = self.solve(family)
        before = deepcopy(roof)
        trim = build_roof_edge_trim(roof, fascia_drop_mm=220, source_status="explicit_design_input")
        assert len(trim["faces"]) == count
        assert validate_roof_edge_trim(trim, roof) == trim
        length, area = 0., 0.
        for face, edge in zip(trim["faces"], [*roof["eaves"], *roof["verges"]]):
            a, b, c, d = face["vertices_mm"]
            assert a == edge[0] and b == edge[1]
            assert c[:2] == b[:2] and d[:2] == a[:2]
            assert a[2]-d[2] == pytest.approx(220)
            assert b[2]-c[2] == pytest.approx(220)
            length += math.dist(a, b)/1000
            area += math.dist(a[:2], b[:2])*220/1e6
        assert trim["quantities"]["fascia_length_m"] == pytest.approx(length)
        assert trim["quantities"]["fascia_face_area_m2"] == pytest.approx(area)
        changed = build_roof_edge_trim(roof, fascia_drop_mm=300, source_status="explicit_design_input")
        assert changed["quantities"]["fascia_length_m"] == pytest.approx(length)
        assert changed["quantities"]["fascia_face_area_m2"] == pytest.approx(area*300/220)
        assert changed["checksum"] != trim["checksum"]
        assert roof == before
        corrupt = deepcopy(trim)
        corrupt["faces"][0]["vertices_mm"][2][2] -= 50
        with pytest.raises(ValueError, match="(?i)edge trim"):
            validate_roof_edge_trim(corrupt, roof)

    @pytest.mark.parametrize("drop", [0, -1, True, float("nan"), None])
    def test_invalid_fascia_dimension_fails_before_geometry(self, drop):
        from app.services.calculators.roof_geometry import build_roof_edge_trim
        with pytest.raises(ValueError):
            build_roof_edge_trim(self.solve("hip_roof"), fascia_drop_mm=drop,
                                 source_status="explicit_design_input")

    @pytest.mark.parametrize("roof_type,count", [("gable_roof", 2), ("hip_roof", 4), ("mono_pitch", 1)])
    def test_actual_faces_have_correct_pitch_and_area(self, roof_type: str, count: int) -> None:
        roof = self.solve(roof_type)
        assert len(roof["faces"]) == count
        measured_surface = 0.0
        measured_plan = 0.0
        for face in roof["faces"]:
            points = face["vertices_mm"]
            for index in range(1, len(points) - 1):
                a = [points[index][j] - points[0][j] for j in range(3)]
                b = [points[index + 1][j] - points[0][j] for j in range(3)]
                cross = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
                area = math.sqrt(sum(value**2 for value in cross)) / 2e6
                measured_surface += area
                measured_plan += abs(cross[2]) / 2e6
                assert cross[2] > 0
                assert math.degrees(math.acos(cross[2] / (area * 2e6))) == pytest.approx(30.0)
            normal = face["normal"]
            fall = face["fall_direction_xy"]
            assert sum(normal[j] * fall[j] for j in range(2)) > 0
            assert math.hypot(*fall) == pytest.approx(1.0)
        assert measured_plan == pytest.approx(77.0)
        assert measured_surface == pytest.approx(77.0 / math.cos(math.radians(30.0)))
        assert roof["plan_area_m2"] == pytest.approx(measured_plan)
        assert roof["surface_area_m2"] == pytest.approx(measured_surface)

    def test_gable_ridge_runs_to_both_verges_not_quarter_bounds(self) -> None:
        ridge = self.solve("gable_roof")["ridges"][0]
        assert [point[:2] for point in ridge] == [[-500.0, 3000.0], [10500.0, 3000.0]]
        assert ridge[0][2] == pytest.approx(6000.0 + 3500.0 * math.tan(math.radians(30.0)))

    def test_hip_ridge_inset_is_half_short_span_not_a_quarter_of_long_span(self) -> None:
        roof = self.solve("hip_roof")
        assert [point[:2] for point in roof["ridges"][0]] == [[3000.0, 3000.0], [7000.0, 3000.0]]
        assert len(roof["hips"]) == 4

    def test_square_hip_has_four_triangles_no_zero_length_ridge(self) -> None:
        roof = self.solve("hip_roof", footprint_mm=[(0, 0), (6000, 0), (6000, 6000), (0, 6000)])
        assert roof["ridges"] == []
        assert all(len(face["vertices_mm"]) == 3 for face in roof["faces"])

    @pytest.mark.parametrize("direction", [0.0, 90.0, 180.0, 270.0])
    def test_mono_pitch_high_edge_and_fall_direction(self, direction: float) -> None:
        roof = self.solve("mono_pitch", slope_direction_deg=direction, overhang_mm=0.0)
        assert roof["ridges"] == []
        assert roof["hips"] == []
        assert len(roof["eaves"]) == 1
        assert roof["faces"][0]["fall_direction_xy"] == pytest.approx([math.cos(math.radians(direction)), math.sin(math.radians(direction))])
        run = 10000.0 if direction in (0.0, 180.0) else 6000.0
        assert roof["ridge_elevation_mm"] == pytest.approx(6000.0 + run * math.tan(math.radians(30.0)))
        assert all(point[2] == pytest.approx(6000.0) for point in roof["eaves"][0])

    def test_zero_overhang_is_not_replaced_and_inputs_change_geometry_hash(self) -> None:
        zero = self.solve("hip_roof", overhang_mm=0.0)
        assert zero["plan_area_m2"] == pytest.approx(60.0)
        assert zero["geometry_sha256"] != self.solve("hip_roof")["geometry_sha256"]
        assert json.loads(json.dumps(zero)) == zero
        assert self.solve("hip_roof", overhang_mm=0.0) == zero

    @pytest.mark.parametrize("changes", [
        {"roof_type": "complex_hip"}, {"slope_deg": 0}, {"slope_deg": 90},
        {"slope_deg": float("nan")}, {"overhang_mm": -1},
        {"eave_elevation_mm": float("inf")}, {"slope_direction_deg": 45},
        {"overhang_mm": False}, {"footprint_mm": None},
        {"footprint_mm": ["00", "10", "11", "01"]},
        {"footprint_mm": [(0, 0), (1e200, 0), (1e200, 1e200), (0, 1e200)]},
        {"footprint_mm": [(0, 0), (10000, 0), (10000, 6000), (5000, 6000), (5000, 3000), (0, 3000)]},
        {"footprint_mm": [(0, 0), (10000, 6000), (10000, 0), (0, 6000)]},
    ])
    def test_unsupported_inputs_fail_closed(self, changes: dict) -> None:
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
            self.solve("hip_roof", **changes)

    @pytest.mark.parametrize("family", ["gable_roof", "hip_roof", "mono_pitch"])
    def test_long_axis_swap_translation_and_pitch_mutation_are_not_hardcoded(self, family: str) -> None:
        roof = self.solve(family, footprint_mm=[(2000, 1000), (6000, 1000), (6000, 19000), (2000, 19000)], slope_deg=15.0)
        assert roof["plan_area_m2"] == pytest.approx(95.0)
        assert roof["surface_area_m2"] == pytest.approx(95.0 / math.cos(math.radians(15.0)))
        if family != "mono_pitch":
            assert all(point[0] == pytest.approx(4000.0) for point in roof["ridges"][0])
            assert roof["ridge_elevation_mm"] == pytest.approx(6000.0 + 2500.0 * math.tan(math.radians(15.0)))


class TestRoomArea:
    """Tests for room_area function."""

    def test_standard_room(self) -> None:
        """4.0 × 4.0 m → 16.0 m²."""
        assert room_area(4.0, 4.0) == 16.0

    def test_rectangular(self) -> None:
        """3.0 × 5.0 m → 15.0 m²."""
        assert room_area(3.0, 5.0) == 15.0

    def test_zero_dimensions(self) -> None:
        """Zero width or length → 0.0 m²."""
        assert room_area(0.0, 5.0) == 0.0
        assert room_area(5.0, 0.0) == 0.0

    def test_negative_width_raises(self) -> None:
        """Negative width raises ValueError."""
        with pytest.raises(ValueError, match="Width must be non-negative"):
            room_area(-1.0, 4.0)

    def test_negative_length_raises(self) -> None:
        """Negative length raises ValueError."""
        with pytest.raises(ValueError, match="Length must be non-negative"):
            room_area(4.0, -1.0)


class TestGrossFloorArea:
    """Tests for gross_floor_area function."""

    def test_single_floor(self) -> None:
        """Single floor → same area."""
        assert gross_floor_area([100.0]) == 100.0

    def test_multi_floor(self) -> None:
        """Two floors: 100 + 80 = 180 m²."""
        assert gross_floor_area([100.0, 80.0]) == 180.0

    def test_empty_list_raises(self) -> None:
        """Empty list raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            gross_floor_area([])

    def test_negative_raises(self) -> None:
        """Negative area raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            gross_floor_area([100.0, -50.0])

    def test_floating_point(self) -> None:
        """Float values sum correctly."""
        assert gross_floor_area([45.5, 32.25]) == pytest.approx(77.75)


class TestNetUsableArea:
    """Tests for net_usable_area function."""

    def test_multiple_rooms(self) -> None:
        """Three rooms: 16 + 12 + 8 = 36 m²."""
        assert net_usable_area([16.0, 12.0, 8.0]) == 36.0

    def test_single_room(self) -> None:
        """Single room."""
        assert net_usable_area([25.0]) == 25.0

    def test_empty_list_raises(self) -> None:
        """Empty list raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            net_usable_area([])

    def test_negative_raises(self) -> None:
        """Negative area raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            net_usable_area([16.0, -5.0])


class TestCirculationArea:
    """Tests for circulation_area function."""

    def test_default_factor(self) -> None:
        """100 m² × 15% = 15 m²."""
        assert circulation_area(100.0) == pytest.approx(15.0)

    def test_custom_factor(self) -> None:
        """100 m² × 20% = 20 m²."""
        assert circulation_area(100.0, factor=0.20) == 20.0

    def test_zero_nua(self) -> None:
        """Zero NUA → zero circulation."""
        assert circulation_area(0.0) == 0.0

    def test_negative_nua_raises(self) -> None:
        """Negative NUA raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            circulation_area(-10.0)

    def test_invalid_factor_zero_raises(self) -> None:
        """Factor = 0 raises ValueError."""
        with pytest.raises(ValueError, match="must be in"):
            circulation_area(100.0, factor=0.0)

    def test_invalid_factor_one_raises(self) -> None:
        """Factor = 1 raises ValueError."""
        with pytest.raises(ValueError, match="must be in"):
            circulation_area(100.0, factor=1.0)


class TestWallArea:
    """Tests for wall_area function."""

    def test_solid_wall(self) -> None:
        """4.0 × 3.0 m, no openings = 12.0 m²."""
        assert wall_area(4.0, 3.0) == 12.0

    def test_wall_with_openings(self) -> None:
        """4.0 × 3.0 - 2.0 = 10.0 m²."""
        assert wall_area(4.0, 3.0, opening_area=2.0) == 10.0

    def test_full_opening(self) -> None:
        """Opening = gross area → 0.0 m²."""
        assert wall_area(4.0, 3.0, opening_area=12.0) == 0.0

    def test_negative_length_raises(self) -> None:
        """Negative wall length raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            wall_area(-1.0, 3.0)

    def test_opening_exceeds_gross_raises(self) -> None:
        """Opening > gross wall area raises ValueError."""
        with pytest.raises(ValueError, match="exceeds gross"):
            wall_area(4.0, 3.0, opening_area=15.0)

    def test_negative_opening_raises(self) -> None:
        """Negative opening raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            wall_area(4.0, 3.0, opening_area=-1.0)


class TestFloorFinishQuantity:
    """Tests for floor_finish_quantity function."""

    def test_default_waste(self) -> None:
        """16 m² × 1.05 = 16.8 m²."""
        assert floor_finish_quantity(16.0) == 16.8

    def test_custom_waste(self) -> None:
        """16 m² × 1.10 = 17.6 m²."""
        assert floor_finish_quantity(16.0, waste_factor=1.10) == 17.6

    def test_no_waste(self) -> None:
        """Waste factor = 1.0."""
        assert floor_finish_quantity(16.0, waste_factor=1.0) == 16.0

    def test_negative_area_raises(self) -> None:
        """Negative area raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            floor_finish_quantity(-5.0)

    def test_waste_below_one_raises(self) -> None:
        """Waste factor < 1.0 raises ValueError."""
        with pytest.raises(ValueError, match="must be >= 1.0"):
            floor_finish_quantity(16.0, waste_factor=0.95)


class TestPerimeter:
    """Tests for perimeter function."""

    def test_square(self) -> None:
        """4.0 × 4.0 m → 16.0 m."""
        assert perimeter(4.0, 4.0) == 16.0

    def test_rectangle(self) -> None:
        """3.0 × 5.0 m → 16.0 m."""
        assert perimeter(3.0, 5.0) == 16.0

    def test_zero_returns_zero(self) -> None:
        """0 × 0 → 0.0 m."""
        assert perimeter(0.0, 0.0) == 0.0

    def test_negative_width_raises(self) -> None:
        """Negative width raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            perimeter(-1.0, 5.0)
