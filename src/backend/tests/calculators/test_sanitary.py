"""
Unit tests for sanitary.py — water supply and drainage calculations.
"""

from __future__ import annotations

import math

import pytest

from app.services.calculators.sanitary import (
    WSFU_TABLE,
    daily_water_demand,
    dfu_total,
    drainage_slope,
    grease_trap_size,
    hazen_williamns_head_loss,
    manning_flow,
    pipe_velocity,
    pump_power,
    pump_total_head,
    rainwater_flow,
    septic_tank_size,
    resolve_sanitary_profiles,
    water_tank_size,
    wsfu_total,
)


class TestDailyWaterDemand:
    """Tests for daily_water_demand function."""

    def test_family_of_four(self) -> None:
        """4 persons × 200 L = 800 L/day."""
        assert daily_water_demand(4) == 800.0

    def test_with_special_demand(self) -> None:
        """4 persons × 200 + 100 special = 900 L/day."""
        assert daily_water_demand(4, special_demand_l=100.0) == 900.0

    def test_custom_demand_rate(self) -> None:
        """4 persons × 150 L = 600 L/day."""
        assert daily_water_demand(4, demand_l_per_person_day=150.0) == 600.0

    def test_zero_occupants_raises(self) -> None:
        """Zero occupants raises."""
        with pytest.raises(ValueError, match="must be positive"):
            daily_water_demand(0)


class TestWaterTankSize:
    """Tests for water_tank_size function."""

    def test_standard_family(self) -> None:
        """800 L/day × 1 day × 1.2 = 960 L → recommended 1000 L."""
        result = water_tank_size(800.0)
        assert result["volume_l"] == pytest.approx(960.0, rel=1e-2)
        assert result["recommended_tank_l"] == 1000

    def test_large_demand_rounds_up(self) -> None:
        """Demand above one catalog tank uses a sufficient tank bank."""
        result = water_tank_size(5000.0)
        assert result["volume_l"] == 6000
        assert result["recommended_tank_l"] >= result["volume_l"]
        assert result["recommended_tank_l"] == sum(result["tank_unit_sizes_l"])
        assert result["tank_unit_sizes_l"] == [5000, 1000]
        assert result["tank_count"] == 2
        assert result["selection_status"] == "standard_tank_bank"

    def test_invalid_demand_raises(self) -> None:
        """Zero demand raises."""
        with pytest.raises(ValueError, match="must be positive"):
            water_tank_size(0.0)


class TestWSFUTotal:
    """Tests for wsfu_total function."""

    def test_one_water_closet(self) -> None:
        """1 WC × 4.0 = 4.0 WSFU."""
        result = wsfu_total([{"fixture": "water_closet", "quantity": 1}])
        assert result["total_wsfu"] == 2.5
        assert result["peak_flow_gpm"] == 6.5

    def test_full_bathroom(self) -> None:
        """WC + lav + shower = 4 + 1 + 2 = 7 WSFU."""
        result = wsfu_total([
            {"fixture": "water_closet", "quantity": 1},
            {"fixture": "lavatory", "quantity": 1},
            {"fixture": "shower", "quantity": 1},
        ])
        assert result["total_wsfu"] == 5.5
        assert result["peak_flow_gpm"] == 10.7
        assert result["calculation_peak_flow_lpm"] == pytest.approx(
            10.7 * 3.785411784
        )
        assert result["peak_flow_lpm"] == round(
            result["calculation_peak_flow_lpm"], 1
        )

    def test_peak_flow_small(self) -> None:
        """WSFU <= 10 → peak = WSFU × 3."""
        result = wsfu_total([{"fixture": "lavatory", "quantity": 3}])
        assert result["total_wsfu"] == 3.0
        assert result["peak_flow_gpm"] == 6.5
        assert result["peak_flow_lpm"] == pytest.approx(24.6, abs=0.1)
        assert result["demand_lookup_method"] == "ceiling_table"

    def test_demand_table_ceiling_is_conservative(self) -> None:
        result = wsfu_total([{"fixture": "water_closet", "quantity": 1}])
        assert result["total_wsfu"] == 2.5
        assert result["peak_flow_gpm"] == 6.5

    def test_demand_above_profile_range_fails_closed(self) -> None:
        with pytest.raises(ValueError, match="exceeds demand profile"):
            wsfu_total([{"fixture": "washing_machine", "quantity": 13}])

    def test_empty_list_raises(self) -> None:
        """Empty list raises."""
        with pytest.raises(ValueError, match="must not be empty"):
            wsfu_total([])

    def test_unknown_fixture_raises(self) -> None:
        """Unknown fixture raises."""
        with pytest.raises(ValueError, match="Unknown fixture"):
            wsfu_total([{"fixture": "nonexistent", "quantity": 1}])

    @pytest.mark.parametrize("quantity", [1.5, math.nan, math.inf])
    def test_quantity_must_be_a_finite_whole_number(self, quantity: float) -> None:
        with pytest.raises(ValueError, match="whole number"):
            wsfu_total([{"fixture": "lavatory", "quantity": quantity}])

    def test_explicit_empty_fixture_table_fails_closed(self) -> None:
        with pytest.raises(ValueError, match="must not be empty"):
            wsfu_total(
                [{"fixture": "lavatory", "quantity": 1}],
                fixture_unit_table={},
            )

    def test_non_monotonic_demand_curve_fails_closed(self) -> None:
        with pytest.raises(ValueError, match="non-decreasing"):
            wsfu_total(
                [{"fixture": "lavatory", "quantity": 1}],
                demand_curve_gpm={1.0: 5.0, 2.0: 4.0},
            )

    def test_non_finite_fixture_unit_fails_closed(self) -> None:
        custom = dict(WSFU_TABLE)
        custom["lavatory"] = math.nan
        with pytest.raises(ValueError, match="finite"):
            wsfu_total(
                [{"fixture": "lavatory", "quantity": 1}],
                fixture_unit_table=custom,
            )

    def test_custom_profiles_require_complete_fixture_tables(self) -> None:
        with pytest.raises(ValueError, match="missing required fixtures"):
            resolve_sanitary_profiles(
                {
                    "wsfu_fixture_profile_id": "custom-wsfu/1",
                    "wsfu_fixture_units": {"lavatory": 1.0},
                }
            )

    def test_custom_profile_fingerprint_changes_with_values(self) -> None:
        first_table = dict(WSFU_TABLE)
        second_table = dict(WSFU_TABLE)
        second_table["lavatory"] = 1.25

        first = resolve_sanitary_profiles(
            {
                "wsfu_fixture_profile_id": "custom-wsfu/1",
                "wsfu_fixture_units": first_table,
            }
        )
        second = resolve_sanitary_profiles(
            {
                "wsfu_fixture_profile_id": "custom-wsfu/1",
                "wsfu_fixture_units": second_table,
            }
        )

        assert first["wsfu_fixture_checksum"] != second["wsfu_fixture_checksum"]
        assert first["wsfu_fixture_resolved_id"] != second["wsfu_fixture_resolved_id"]


class TestPipeVelocity:
    """Tests for pipe_velocity function."""

    def test_20_lpm_20mm(self) -> None:
        """20 L/min in 20 mm pipe."""
        v = pipe_velocity(20.0, 20.0)
        # Q = 20 / 60000 = 0.000333 m³/s
        # A = π × (0.01)² = 0.000314 m²
        # v = 0.000333 / 0.000314 = 1.06 m/s
        assert v == pytest.approx(1.06, rel=1e-2)

    def test_zero_flow(self) -> None:
        """Zero flow → zero velocity."""
        assert pipe_velocity(0.0, 20.0) == 0.0

    def test_negative_flow_raises(self) -> None:
        """Negative flow raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            pipe_velocity(-10.0, 20.0)


class TestHazenWilliams:
    """Tests for hazen_williamns_head_loss function."""

    def test_small_loss(self) -> None:
        """Short PVC pipe → minimal loss."""
        hf = hazen_williamns_head_loss(20.0, 20.0, 10.0)
        assert hf >= 0
        assert hf < 1.0  # should be small for short pipe

    def test_zero_flow(self) -> None:
        """Zero flow → zero head loss."""
        assert hazen_williamns_head_loss(0.0, 20.0, 10.0) == 0.0

    def test_zero_length(self) -> None:
        """Zero length → zero head loss."""
        assert hazen_williamns_head_loss(20.0, 20.0, 0.0) == 0.0


class TestPumpTotalHead:
    """Tests for pump_total_head function."""

    def test_typical(self) -> None:
        """10 m static + 5 m friction + 3 m residual = 18 m."""
        assert pump_total_head(10.0, 5.0) == 18.0

    def test_custom_residual(self) -> None:
        """10 m static + 5 m friction + 2 m residual = 17 m."""
        assert pump_total_head(10.0, 5.0, h_residual_m=2.0) == 17.0

    def test_negative_head_raises(self) -> None:
        """Negative static head raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            pump_total_head(-1.0, 5.0)


class TestPumpPower:
    """Tests for pump_power function."""

    def test_small_pump(self) -> None:
        """0.001 m³/s at 15 m, 65% eff."""
        p = pump_power(0.001, 15.0)
        # P = 1000 × 9.81 × 0.001 × 15 / 0.65 = 226.4 W
        assert p == pytest.approx(226.38, rel=1e-2)

    def test_better_efficiency(self) -> None:
        """Higher efficiency → less power."""
        p_default = pump_power(0.001, 15.0)
        p_good = pump_power(0.001, 15.0, efficiency=0.80)
        assert p_good < p_default

    def test_invalid_efficiency_raises(self) -> None:
        """Efficiency = 0 raises."""
        with pytest.raises(ValueError, match="must be in"):
            pump_power(0.001, 15.0, efficiency=0.0)


class TestDFUTotal:
    """Tests for dfu_total function."""

    def test_one_wc(self) -> None:
        """1 WC = 6 DFU."""
        assert dfu_total([{"fixture": "water_closet", "quantity": 1}]) == 3.0

    def test_full_bathroom(self) -> None:
        """WC + lav + shower = 6 + 1 + 2 = 9 DFU."""
        assert dfu_total([
            {"fixture": "water_closet", "quantity": 1},
            {"fixture": "lavatory", "quantity": 1},
            {"fixture": "shower", "quantity": 1},
        ]) == 6.0

    def test_empty_list_raises(self) -> None:
        """Empty list raises."""
        with pytest.raises(ValueError, match="must not be empty"):
            dfu_total([])


class TestDrainageSlope:
    """Tests for drainage_slope function."""

    def test_adequate_slope(self) -> None:
        """0.5 m drop over 10 m = 5% >= 2% → within_limit."""
        result = drainage_slope(0.5, 10.0)
        assert result["within_limit"] is True
        assert result["actual_pct"] == 5.0

    def test_insufficient_slope(self) -> None:
        """0.1 m drop over 10 m = 1% < 2% → not within_limit."""
        result = drainage_slope(0.1, 10.0)
        assert result["within_limit"] is False

    def test_custom_min_slope(self) -> None:
        """0.3 m over 10 m = 3% >= 3% → within_limit."""
        result = drainage_slope(0.3, 10.0, min_slope=0.03)
        assert result["within_limit"] is True


class TestSepticTankSize:
    """Tests for septic_tank_size function."""

    def test_family_of_four(self) -> None:
        """800 L/day × 1.5 + 200 = 1400 L → 1500 L tank."""
        result = septic_tank_size(800.0)
        assert result["volume_l"] == pytest.approx(1400.0, rel=1e-2)
        # 1400 → next standard up = 1500
        assert result["recommended_size_l"] >= 1400

    def test_large_volume_uses_sufficient_standard_tank_bank(self) -> None:
        result = septic_tank_size(4000.0)

        assert result["volume_l"] == 6200
        assert result["recommended_size_l"] >= result["volume_l"]
        assert result["recommended_size_l"] == sum(result["tank_unit_sizes_l"])
        assert result["tank_unit_sizes_l"] == [5000, 1500]
        assert result["tank_count"] == 2
        assert result["selection_status"] == "standard_tank_bank"

    def test_zero_demand_raises(self) -> None:
        """Zero demand raises."""
        with pytest.raises(ValueError, match="must be positive"):
            septic_tank_size(0.0)


class TestGreaseTrapSize:
    """Tests for grease_trap_size function."""

    def test_standard(self) -> None:
        """20 L/min × 2 min × 1.5 = 60 L."""
        assert grease_trap_size(20.0) == pytest.approx(60.0)

    def test_custom_retention(self) -> None:
        """20 L/min × 3 min × 1.5 = 90 L."""
        assert grease_trap_size(20.0, retention_min=3.0) == 90.0

    def test_negative_flow_raises(self) -> None:
        """Negative flow raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            grease_trap_size(-5.0)


class TestRainwaterFlow:
    """Tests for rainwater_flow function."""

    def test_typical(self) -> None:
        """100 mm/h × 50 m² × 0.8 / 60 = 66.67 L/min."""
        q = rainwater_flow(100.0, 50.0)
        expected = (100.0 * 50.0 * 0.8) / 60.0
        assert q == pytest.approx(expected, rel=1e-2)

    def test_zero_rainfall(self) -> None:
        """Zero rainfall → zero flow."""
        assert rainwater_flow(0.0, 50.0) == 0.0

    def test_zero_area(self) -> None:
        """Zero catchment area → zero flow."""
        assert rainwater_flow(100.0, 0.0) == 0.0

    def test_invalid_coeff_raises(self) -> None:
        """Coeff = 0 raises."""
        with pytest.raises(ValueError, match="must be in"):
            rainwater_flow(100.0, 50.0, runoff_coeff=0.0)


class TestManningFlow:
    """Tests for manning_flow function."""

    def test_concrete_channel(self) -> None:
        """Concrete channel, 2% slope, R=0.05m, 0.3m×0.15m."""
        result = manning_flow(
            channel_slope=0.02,
            hydraulic_radius_m=0.05,
            roughness_n=0.013,
            channel_width_m=0.3,
            channel_depth_m=0.15,
        )
        # V = (1/0.013) × 0.05^(2/3) × 0.02^0.5
        # V ≈ 76.92 × 0.136 × 0.141 = 1.476 m/s
        # A = 0.3 × 0.15 = 0.045 m²
        # Q = 1.476 × 0.045 = 0.0664 m³/s = 3985 L/min
        assert result["velocity_m_s"] > 0
        assert result["flow_m3_s"] > 0
        assert result["flow_lpm"] > 0
        assert "froude_number" in result
        assert "flow_regime" in result

    def test_zero_slope(self) -> None:
        """Zero slope → zero velocity and flow."""
        result = manning_flow(
            channel_slope=0.0,
            hydraulic_radius_m=0.05,
            channel_width_m=0.3,
            channel_depth_m=0.15,
        )
        assert result["velocity_m_s"] == 0.0
        assert result["flow_m3_s"] == 0.0
        assert result["flow_lpm"] == 0.0

    def test_froude_subcritical(self) -> None:
        """Shallow slow flow → subcritical (Fr < 1)."""
        result = manning_flow(
            channel_slope=0.001,
            hydraulic_radius_m=0.02,
            roughness_n=0.013,
            channel_width_m=0.5,
            channel_depth_m=0.05,
        )
        assert result["froude_number"] < 1.0
        assert result["flow_regime"] == "subcritical"

    def test_froude_supercritical(self) -> None:
        """Steep slope → supercritical (Fr > 1)."""
        result = manning_flow(
            channel_slope=0.1,
            hydraulic_radius_m=0.05,
            roughness_n=0.009,  # PVC, smooth
            channel_width_m=0.2,
            channel_depth_m=0.05,
        )
        assert result["froude_number"] > 1.0
        assert result["flow_regime"] == "supercritical"

    def test_negative_slope_raises(self) -> None:
        """Negative slope raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            manning_flow(-0.01, 0.05)

    def test_zero_roughness_raises(self) -> None:
        """Zero roughness raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            manning_flow(0.02, 0.05, roughness_n=0.0)


def test_wastewater_terminal_can_be_located_on_each_site_side():
    from app.services.calculators.sanitary import select_wastewater_terminal

    outline = [(0, 0), (15, 0), (15, 22), (0, 22)]
    architecture = {
        "ancillary_geometry": {"site_boundary_vertices": [
            {"id": str(i), "vertex_order": i, "x_m": x, "y_m": y,
             "properties": {"dimension_status": "user_provided"}}
            for i, (x, y) in enumerate(outline)
        ]},
        "floors": [{"id": "ground", "floor_number": 1, "floor_plate_source": {
            "regions": [{"exterior_m": [(3, 4), (11, 4), (11, 16), (3, 16)]}],
        }}],
    }
    accepted = {"left": (1.5, 10), "right": (13, 10), "front": (7, 2), "rear": (7, 19)}
    for side, (x, y) in accepted.items():
        terminal = select_wastewater_terminal(side, architecture)
        assert (terminal["x_m"], terminal["y_m"]) == (x, y)
        assert terminal["source_status"] == "derived_preliminary"
        assert terminal["review_status"] == "NEEDS_INVERT_CLEARANCE_AND_GROUND_LEVEL_EVIDENCE"
    architecture["ancillary_geometry"]["site_boundary_vertices"][0]["properties"]["dimension_status"] = "assumed_from_area"
    with pytest.raises(ValueError, match="requires sourced site"):
        select_wastewater_terminal("left", architecture)
