"""
Integration tests for orchestrator.py — parallel multi-discipline house calculation.

Tests:
  - Parallel execution with realistic house spec (2 floors, 5 rooms, solar, EV)
  - All 6 disciplines produce results
  - Errors in one discipline do not crash others
  - Warnings are collected from all disciplines
  - Timing should be < 100ms (all in-process)
"""

from __future__ import annotations

import asyncio
import time

import pytest

from app.services.calculators.orchestrator import calculate_house


def _make_house_spec(
    has_solar: bool = True,
    has_ev: bool = True,
    has_water_tank: bool = True,
) -> dict:
    """Create a realistic 2-floor Thai house spec for testing."""
    return {
        "floors": 2,
        "rooms": [
            {"name": "living_room", "width": 6.0, "length": 5.0, "type": "living_room"},
            {"name": "bedroom_1", "width": 4.0, "length": 4.0, "type": "bedroom"},
            {"name": "bedroom_2", "width": 4.0, "length": 3.5, "type": "bedroom"},
            {"name": "bathroom_1", "width": 2.5, "length": 2.0, "type": "bathroom"},
            {"name": "bathroom_2", "width": 2.5, "length": 2.0, "type": "bathroom"},
            {"name": "kitchen", "width": 3.0, "length": 3.0, "type": "kitchen"},
        ],
        "occupants": 4,
        "orientation": "south",
        "has_solar": has_solar,
        "has_ev": has_ev,
        "has_pool": False,
        "has_water_tank": has_water_tank,
        "land_area_sqw": 80.0,
        "electrical": {
            "voltage": 220.0,
            "phases": 1,
            "pf": 0.85,
            "loads": [
                {"name": "AC living", "power_w": 1800.0, "type": "air_conditioner", "quantity": 1},
                {"name": "AC bedroom 1", "power_w": 1200.0, "type": "air_conditioner", "quantity": 1},
                {"name": "AC bedroom 2", "power_w": 1200.0, "type": "air_conditioner", "quantity": 1},
                {"name": "Lighting", "power_w": 600.0, "type": "lighting", "quantity": 1},
                {"name": "Kitchen outlets", "power_w": 2000.0, "type": "power_outlets", "quantity": 1},
                {"name": "Water heater", "power_w": 3500.0, "type": "water_heater", "quantity": 1},
                {"name": "Pump", "power_w": 750.0, "type": "pump", "quantity": 1},
            ],
        },
        "solar": {
            "target_kwh_month": 1000,
            "panel_watt": 400,
            "roof_area_m2": 40.0,
        },
        "ev": {
            "charger_power_kw": 7.0,
        },
        "civil": {
            "soil_bearing_kpa": 80,
            "slab_thickness_m": 0.15,
        },
    }


class TestOrchestrator:
    """Integration tests for the parallel house calculator."""

    @pytest.mark.asyncio
    async def test_all_disciplines_produce_results(self) -> None:
        """All 6 disciplines should produce results."""
        spec = _make_house_spec()
        result = await calculate_house(spec)
        d = result.to_dict()

        assert d["discipline_count"] == 6
        assert d["discipline_results"]["architecture"] == "ok"
        assert d["discipline_results"]["electrical"] == "ok"
        assert d["discipline_results"]["civil"] == "ok"
        assert d["discipline_results"]["sanitary"] == "ok"
        assert d["discipline_results"]["solar"] == "ok"
        assert d["discipline_results"]["boq"] == "ok"

    @pytest.mark.asyncio
    async def test_architecture_results(self) -> None:
        """Architecture discipline computes areas correctly."""
        result = await calculate_house(_make_house_spec())
        arch = result.architecture

        # living: 6×5=30, bed1:4×4=16, bed2:4×3.5=14, bath1:2.5×2=5, bath2:2.5×2=5, kitchen:3×3=9
        # total: 30+16+14+5+5+9 = 79 m²
        assert arch["total_nua_m2"] == pytest.approx(79.0, rel=1e-2)
        assert arch["floor_count"] == 2
        assert arch["gfa_m2"] == pytest.approx(158.0, rel=1e-2)  # NUA × 2
        assert len(arch["rooms"]) == 6
        assert arch["circulation_m2"] > 0

    @pytest.mark.asyncio
    async def test_electrical_results(self) -> None:
        """Electrical discipline computes loads and breaker correctly."""
        result = await calculate_house(_make_house_spec())
        elec = result.electrical

        assert elec["total_connected_w"] > 0
        assert elec["total_demand_w"] > 0
        assert len(elec["circuits"]) >= 7  # 7 loads + EV charger
        assert elec["main_breaker_a"] > 0
        assert "warnings" in elec

        # Check a specific circuit
        ac_circuits = [c for c in elec["circuits"] if "AC" in c["name"]]
        assert len(ac_circuits) >= 1

    @pytest.mark.asyncio
    async def test_civil_results(self) -> None:
        """Civil discipline computes structural loads."""
        result = await calculate_house(_make_house_spec())
        civ = result.civil

        assert civ["slab_dead_load_kn_m2"] > 0
        assert civ["total_live_load_kn"] > 0
        assert len(civ["room_live_loads"]) == 6
        assert civ["floor_load_combination_kn"] > 0
        assert "footing" in civ
        assert civ["footing"]["area_m2"] > 0

    @pytest.mark.asyncio
    async def test_sanitary_results(self) -> None:
        """Sanitary discipline computes water demand and sizing."""
        result = await calculate_house(_make_house_spec())
        san = result.sanitary

        assert san["daily_demand_l"] > 0
        assert "tank" in san
        assert san["tank"]["recommended_tank_l"] > 0
        assert "wsfu" in san
        assert san["wsfu"]["total_wsfu"] > 0
        assert "septic" in san

    @pytest.mark.asyncio
    async def test_solar_results(self) -> None:
        """Solar discipline computes PV sizing when enabled."""
        result = await calculate_house(_make_house_spec(has_solar=True))
        sol = result.solar

        assert sol["pv_kw"] > 0
        assert sol["panel_count"] > 0
        assert "roof_area" in sol
        assert "inverter" in sol
        assert "string_voc" in sol
        assert "mppt" in sol
        assert sol.get("skipped") is not True

    @pytest.mark.asyncio
    async def test_solar_skipped_when_not_enabled(self) -> None:
        """Solar discipline returns skipped when has_solar=False."""
        result = await calculate_house(_make_house_spec(has_solar=False))
        assert result.solar.get("skipped") is True

    @pytest.mark.asyncio
    async def test_boq_results(self) -> None:
        """BOQ discipline computes quantities."""
        result = await calculate_house(_make_house_spec())
        boq = result.boq

        assert boq["item_count"] > 0
        assert len(boq["items"]) > 0
        for item in boq["items"]:
            assert "item" in item
            assert "quantity" in item
            assert item["quantity"] > 0

    @pytest.mark.asyncio
    async def test_warnings_collected(self) -> None:
        """Warnings are collected from all disciplines."""
        result = await calculate_house(_make_house_spec())
        d = result.to_dict()

        # Warnings might exist (e.g., spare capacity < 20%)
        assert "warnings" in d
        assert isinstance(d["warnings"], list)

    @pytest.mark.asyncio
    async def test_duration_under_100ms(self) -> None:
        """Calculation should complete in < 100ms (in-process)."""
        result = await calculate_house(_make_house_spec())
        assert result.duration_ms < 100, (
            f"Orchestrator took {result.duration_ms}ms, expected < 100ms"
        )

    @pytest.mark.asyncio
    async def test_errors_in_one_discipline_dont_crash_others(self) -> None:
        """A bad value in one discipline shouldn't crash others."""
        spec = _make_house_spec()
        # Add a bad electrical load with negative power — only electrical should fail
        spec["electrical"]["loads"].append(
            {"name": "broken_load", "power_w": -100.0, "type": "general", "quantity": 1}
        )

        result = await calculate_house(spec)
        d = result.to_dict()

        # Electrical should report error
        assert d["discipline_results"]["electrical"] == "error"
        assert len(d["errors"]) >= 1

        # All other disciplines should still be OK
        assert d["discipline_results"]["architecture"] == "ok"
        assert d["discipline_results"]["civil"] == "ok"
        assert d["discipline_results"]["sanitary"] == "ok"
        assert d["discipline_results"]["solar"] == "ok"
        assert d["discipline_results"]["boq"] == "ok"

        # Should still have architecture results
        assert d["architecture"]["total_nua_m2"] > 0

    @pytest.mark.asyncio
    async def test_no_solar_no_ev(self) -> None:
        """House without solar and EV should still work."""
        spec = _make_house_spec(has_solar=False, has_ev=False)
        result = await calculate_house(spec)
        d = result.to_dict()

        assert d["discipline_count"] == 6
        assert d["solar"].get("skipped") is True
        # No EV charger circuit
        ev_circuits = [c for c in d["electrical"]["circuits"] if "EV" in c["name"]]
        assert len(ev_circuits) == 0

    @pytest.mark.asyncio
    async def test_minimal_house(self) -> None:
        """Minimal house spec with 1 room should work."""
        spec = {
            "floors": 1,
            "rooms": [
                {"name": "studio", "width": 4.0, "length": 5.0, "type": "living_room"},
            ],
            "occupants": 1,
            "orientation": "south",
            "has_solar": False,
            "has_ev": False,
            "has_pool": False,
            "has_water_tank": True,
            "land_area_sqw": 40.0,
            "electrical": {
                "voltage": 220.0,
                "phases": 1,
                "pf": 0.85,
                "loads": [
                    {"name": "Lighting", "power_w": 200.0, "type": "lighting", "quantity": 1},
                ],
            },
            "solar": {
                "target_kwh_month": 0,
                "panel_watt": 400,
                "roof_area_m2": 20.0,
            },
            "ev": {
                "charger_power_kw": 0,
            },
            "civil": {
                "soil_bearing_kpa": 80,
                "slab_thickness_m": 0.15,
            },
        }

        result = await calculate_house(spec)
        assert result.discipline_count >= 4  # no solar, no EV but still 6 disciplines
        assert result.architecture["total_nua_m2"] == pytest.approx(20.0)
