"""
Integration tests for orchestrator.py — parallel multi-discipline house calculation.

Tests:
  - Parallel execution with realistic house spec (2 floors, 5 rooms, solar, EV)
  - All 9 disciplines produce results (6 original + 3 new: hvac, earthing, rcd_compliance)
  - Errors in one discipline do not crash others
  - Warnings are collected from all disciplines
  - Cross-discipline data flow (solar → civil, hvac → electrical)
  - Timing should be < 100ms (all in-process)
"""

from __future__ import annotations

import pytest
from copy import deepcopy

from app.services.calculators.orchestrator import calculate_house


@pytest.mark.parametrize("locked_area", [16, 64])
def test_residential_lighting_counts_lock_bedrooms_and_bathrooms_not_living(locked_area):
    from app.services.calculators.orchestrator import _derived_residential_loads

    spec = {"rooms": [
        {"id": "bed-1", "type": "bedroom", "floor_number": 2, "area_m2": locked_area},
        {"id": "bath-1", "type": "bathroom", "floor_number": 1, "area_m2": locked_area},
        {"id": "living", "type": "living", "floor_number": 1, "area_m2": 20},
    ]}
    before = deepcopy(spec)
    loads = [item for item in _derived_residential_loads(spec, {}) if item["type"] == "lighting"]
    counts = {}
    for load in loads:
        for room_id, count in load["device_counts_by_room"].items():
            counts[room_id] = counts.get(room_id, 0) + count
    assert counts == {"bed-1": 1, "bath-1": 1, "living": 3}
    for load in loads:
        assert load["source_ref"]["count_policy_id"] == "residential-lighting-inventory/1"
        assert load["lighting_assessment_status"] == "NEEDS_ENGINEER_INPUT"
    assert spec == before


def test_lighting_inventory_keeps_explicit_load_and_does_not_claim_lumen_adequacy():
    from app.services.calculators.orchestrator import _calc_electrical, HouseCalculationResult

    spec = {"rooms": [{"id": "bed", "type": "bedroom", "area_m2": 50}],
            "electrical": {"loads": [{"name": "Confirmed bedroom lighting", "type": "lighting",
                "power_w": 24, "quantity": 2, "room_ids": ["bed"],
                "device_counts_by_room": {"bed": 2}, "source_status": "engineer_verified",
                "lighting_assessment_status": "PASS"}]}}
    before = deepcopy(spec)
    result = _calc_electrical(spec, HouseCalculationResult())
    lights = [row for row in result["circuits"] if row["type"] == "lighting"]
    assert len(lights) == 1
    assert lights[0]["quantity"] == 2
    assert lights[0]["power_w"] == 48
    assert lights[0]["device_counts_by_room"] == {"bed": 2}
    assert lights[0]["source_status"] == "engineer_verified"
    assert lights[0]["lighting_assessment_status"] == "NEEDS_ENGINEER_INPUT"
    assert spec == before


def test_derived_one_light_counts_reach_circuit_power_and_actual_placement_inventory():
    import uuid
    from app.services.calculators.orchestrator import _calc_electrical, HouseCalculationResult
    from app.services.electrical_placement_model import build_electrical_placement_model

    rooms = [{"id": "bed", "type": "bedroom", "floor_number": 1, "area_m2": 25,
              "boundary_points": [(0, 0), (5, 0), (5, 5), (0, 5)]},
             {"id": "bath", "type": "bathroom", "floor_number": 1, "area_m2": 9,
              "boundary_points": [(5, 0), (8, 0), (8, 3), (5, 3)]}]
    spec = {"rooms": rooms, "electrical": {"lighting": {"watt_per_point": 18}}}
    result = _calc_electrical(spec, HouseCalculationResult())
    lights = [row for row in result["circuits"] if row["type"] == "lighting"]
    assert len(lights) == 1
    assert lights[0]["quantity"] == 2
    assert lights[0]["power_w"] == 36
    assert lights[0]["connected_load_va"] == pytest.approx(36 / .85, abs=.01)
    assert lights[0]["device_counts_by_room"] == {"bed": 1, "bath": 1}
    assert lights[0]["requires_rcd"] is True
    assert lights[0]["rcd_type"] == "RCBO 30mA"
    assert lights[0]["lighting_assessment_status"] == "NEEDS_ENGINEER_INPUT"
    assert any("LUMINAIRE_PHOTOMETRY_NEEDS_ENGINEER_INPUT" in warning for warning in result["warnings"])
    placements = build_electrical_placement_model(design_run_id=uuid.uuid4(), circuits=result["circuits"],
                                                 rooms=rooms, source_model_hash="local-mechanics")
    light_devices = [item for item in placements.placements if item.device_type == "light"]
    assert sorted(item.room_id for item in light_devices) == ["bath", "bed"]


@pytest.mark.parametrize("policy", [None, {}, {"profile_id": "", "room_counts": {}},
    {"profile_id": "local/1", "room_counts": {"bedroom": True}},
    {"profile_id": "local/1", "room_counts": {"bedroom": 0}},
    {"profile_id": "local/1", "room_counts": {"bedroom": 1.5}}])
def test_lighting_count_policy_rejects_invalid_frozen_inputs(policy):
    from app.services.calculators.orchestrator import _derived_residential_loads

    spec = {"rooms": [{"id": "bed", "type": "bedroom", "area_m2": 20}],
            "standard_profile": {"rules": {"electrical": {"lighting_inventory_policy": policy}}}}
    with pytest.raises(ValueError, match="Lighting"):
        _derived_residential_loads(spec, {})


def test_lighting_count_policy_is_frozen_in_basis_and_split_lineage_is_not_duplicated():
    from app.services.calculators.orchestrator import _derived_residential_loads
    from app.services.mep_design_basis import build_mep_design_basis

    spec = {"rooms": [{"id": "bed", "type": "bedroom", "area_m2": 50},
                      {"id": "living", "type": "living", "area_m2": 40}],
            "electrical": {"circuit": {"max_lights_per_circuit": 2}}}
    basis = build_mep_design_basis(spec)
    assert basis["effective_rules"]["electrical"]["lighting_inventory_policy"]["room_counts"] == {"bedroom": 1, "bathroom": 1}
    loads = [load for load in _derived_residential_loads(spec, spec["electrical"]) if load["type"] == "lighting"]
    assert sum(load["quantity"] for load in loads) == 7
    assert all(load["quantity"] <= 2 for load in loads)
    for load in loads:
        for room_id, count in load["device_counts_by_room"].items():
            lineage = load["source_ref"]["count_basis_by_room"][room_id]
            assert lineage["allocated_count"] == count
            assert lineage["total_room_count"] == (1 if room_id == "bed" else 6)
    override = deepcopy(spec)
    override["standard_profile"] = {"rules": {"electrical": {"lighting_inventory_policy": {
        "profile_id": "engineer-residential-lighting/2", "room_counts": {"bedroom": 2, "bathroom": 1}}}}}
    assert build_mep_design_basis(override)["design_basis_hash"] != basis["design_basis_hash"]
    assert basis["effective_rules"]["electrical"]["lighting_inventory_policy"]["room_counts"]["bedroom"] == 1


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
        """All 9 disciplines should produce results (6 original + 3 new)."""
        spec = _make_house_spec()
        result = await calculate_house(spec)
        d = result.to_dict()

        # 6 original + 3 new = 9
        expected_disciplines = {
            "architecture", "electrical", "civil", "sanitary",
            "solar", "boq", "hvac", "earthing", "rcd_compliance",
        }
        actual_disciplines = set(d["discipline_results"].keys())
        assert expected_disciplines.issubset(actual_disciplines)

        for name in expected_disciplines:
            assert d["discipline_results"].get(name) == "ok", f"{name} failed"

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
        assert len(elec["circuits"]) >= 7  # 7 loads + EV charger + AC circuits + pump
        assert elec["main_breaker_a"] > 0
        assert (
            elec["main_breaker_profile_id"]
            == "elec_panel_main_breaker@SCAFFOLD_CALCULATION_ENGINE_SPEC-3.4"
        )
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
        assert "pump_power_w" in san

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
        assert d["discipline_results"]["hvac"] == "ok"
        assert d["discipline_results"]["earthing"] == "ok"

        # Should still have architecture results
        assert d["architecture"]["total_nua_m2"] > 0

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("power_factor", 0),
            ("power_factor", 1.1),
            ("connected_load_va", -1),
            ("connected_load_va", 0),
            ("demand_factor", -0.1),
            ("demand_factor", 1.1),
            ("route_length_m", -1),
            ("poles", 0),
        ],
    )
    async def test_invalid_electrical_source_values_fail_closed(
        self,
        field: str,
        value: float,
    ) -> None:
        spec = _make_house_spec()
        spec["electrical"]["loads"] = [
            {
                "name": "invalid-source-load",
                "power_w": 1000,
                "connected_load_va": 1100,
                "demand_factor": 0.8,
                "power_factor": 0.9,
                "route_length_m": 10,
                "poles": 1,
                field: value,
            }
        ]

        result = await calculate_house(spec)

        assert result.discipline_results["electrical"] == "error"
        electrical_error = next(
            error for error in result.errors
            if error["discipline"] == "electrical"
        )
        assert "Electrical load" in electrical_error["error"]

    @pytest.mark.asyncio
    async def test_invalid_design_basis_power_factor_fails_closed(self) -> None:
        spec = _make_house_spec()
        spec["electrical"]["pf"] = 0

        result = await calculate_house(spec)
        electrical_error = next(
            error for error in result.errors
            if error["discipline"] == "electrical"
        )

        assert result.discipline_results["electrical"] == "error"
        assert "design basis" in electrical_error["error"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("section", "field", "value"),
        [
            ("supply", "voltage", 0),
            ("supply", "voltage", -230),
            ("supply", "phases", 0),
            ("supply", "phases", 2),
            ("supply", "line_voltage", 0),
        ],
    )
    async def test_invalid_electrical_design_basis_values_fail_closed(
        self,
        section: str,
        field: str,
        value: float,
    ) -> None:
        spec = _make_house_spec()
        spec["electrical"][section] = {
            "voltage": 230,
            "phases": 1,
            "line_voltage": 400,
            field: value,
        }

        result = await calculate_house(spec)
        electrical_error = next(
            error for error in result.errors
            if error["discipline"] == "electrical"
        )

        assert result.discipline_results["electrical"] == "error"
        assert "design basis" in electrical_error["error"]

    @pytest.mark.asyncio
    async def test_zero_demand_factor_is_preserved(self) -> None:
        spec = _make_house_spec()
        spec["electrical"]["loads"] = [
            {
                "name": "controlled-zero-demand",
                "power_w": 1000,
                "connected_load_va": 1100,
                "power_factor": 0.9,
                "demand_factor": 0,
            }
        ]

        result = await calculate_house(spec)
        circuit = next(
            row for row in result.electrical["circuits"]
            if row["name"] == "controlled-zero-demand"
        )

        assert circuit["demand_factor"] == 0
        assert circuit["demand_load_va"] == 0

    @pytest.mark.asyncio
    async def test_no_solar_no_ev(self) -> None:
        """House without solar and EV should still work."""
        spec = _make_house_spec(has_solar=False, has_ev=False)
        result = await calculate_house(spec)
        d = result.to_dict()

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
        assert result.discipline_count >= 4  # no solar, no EV but still 9 disciplines
        assert result.architecture["total_nua_m2"] == pytest.approx(20.0)

    # ── New tests for Wave 2 disciplines ────────────────────────────────

    @pytest.mark.asyncio
    async def test_hvac_results(self) -> None:
        """Declared loads must bind to real source rooms before sizing."""
        spec = _make_house_spec()
        for index, room in enumerate(spec["rooms"], start=1):
            room["id"] = f"room-{index}"
            room["floor_number"] = 2 if room["type"] == "bedroom" else 1
        result = await calculate_house(spec)
        hvac = result.hvac

        assert "ac_rooms" in hvac
        # AC conditioning contract excludes kitchens unless explicitly selected.
        assert {row["room_name"] for row in hvac["ac_rooms"]} == {
            "living_room", "bedroom_1", "bedroom_2",
        }
        assert len(hvac["ac_rooms"]) == 3
        assert {row["room_id"] for row in hvac["ac_rooms"]} == {"room-1", "room-2", "room-3"}
        assert all(row["conditioning_basis"] == "explicit_load_room" for row in hvac["ac_rooms"])
        assert hvac["total_btu"] > 0
        for ac in hvac["ac_rooms"]:
            assert "btu" in ac
            assert "ac_size" in ac
            assert "circuit_load" in ac
            assert "circuit_load" in ac
            assert ac["circuit_load"]["current_a"] > 0

    @pytest.mark.asyncio
    async def test_unnamed_room_ids_do_not_prove_air_conditioner_ownership(self) -> None:
        result = await calculate_house(_make_house_spec())
        rooms = result.hvac["ac_rooms"]
        assert {row["room_name"] for row in rooms} == {"bedroom_1", "bedroom_2"}
        assert len(rooms) == 2
        assert all(row["conditioning_basis"] == "preliminary_room_policy" for row in rooms)

    @pytest.mark.parametrize("requested", [[], ["living_room"]])
    @pytest.mark.asyncio
    async def test_ac_selection_matches_calculated_circuits(self, requested) -> None:
        spec = _make_house_spec()
        spec["electrical"]["loads"] = [
            row for row in spec["electrical"]["loads"] if row["type"] != "air_conditioner"
        ]
        spec["hvac"] = {"ac_target_rooms": requested}
        result = await calculate_house(spec)
        assert [row["room_name"] for row in result.hvac["ac_rooms"]] == requested
        ac = [row for row in result.electrical["circuits"] if row["type"] == "air_conditioner"]
        assert len(ac) == len(requested)

    @pytest.mark.asyncio
    async def test_earthing_results(self) -> None:
        """Earthing discipline computes earth system design."""
        result = await calculate_house(_make_house_spec())
        earthing = result.earthing

        assert "single_rod_resistance" in earthing
        assert "rod_count" in earthing
        assert "conductor" in earthing
        assert "system_check" in earthing
        assert earthing["single_rod_resistance"]["resistance_ohm"] > 0
        assert earthing["single_rod_resistance"]["rod_length_m"] == 2.4
        assert earthing["single_rod_resistance"]["rod_diameter_m"] == 0.016

    @pytest.mark.asyncio
    async def test_rcd_compliance_results(self) -> None:
        """RCD compliance follows the frozen circuit inventory and planned labels."""
        result = await calculate_house(_make_house_spec())
        rcd = result.rcd_compliance

        assert "compliance" in rcd
        assert "circuits_checked" in rcd
        circuits = result.electrical["circuits"]
        assert circuits and rcd["circuits_checked"] == len(circuits)
        assert [c["circuit_id"] for c in rcd["circuit_checks"]] == [c["circuit_id"] for c in circuits]
        assert [c["rcd_type"] for c in rcd["circuit_checks"]] == [c["rcd_type"] for c in circuits]
        assert rcd["compliance"]["compliant"] is not None

    @pytest.mark.asyncio
    async def test_cross_discipline_solar_to_civil(self) -> None:
        """Solar panel count flows into civil structural load."""
        spec = _make_house_spec(has_solar=True)
        result = await calculate_house(spec)
        civ = result.civil

        # Civil should have solar_roof_load when solar is enabled
        assert "solar_roof_load" in civ
        assert civ["solar_roof_load"] != {}

    @pytest.mark.asyncio
    async def test_cross_discipline_hvac_to_electrical(self) -> None:
        """HVAC AC circuits flow into electrical."""
        spec = _make_house_spec()
        spec["electrical"]["loads"] = [
            row
            for row in spec["electrical"]["loads"]
            if row["type"] != "air_conditioner"
        ]
        result = await calculate_house(spec)
        elec = result.electrical
        hvac = result.hvac

        # Electrical should have AC circuits derived from HVAC results
        ac_circuits = [
            c for c in elec["circuits"] if c["type"] == "air_conditioner"
        ]
        assert len(ac_circuits) == len(hvac["ac_rooms"])
        assert all(c["source_status"] == "calculated" for c in ac_circuits)

    @pytest.mark.asyncio
    async def test_cross_discipline_sanitary_to_electrical(self) -> None:
        """Sanitary pump power flows into electrical circuits."""
        spec = _make_house_spec()
        spec["electrical"]["loads"] = [
            row for row in spec["electrical"]["loads"] if row["type"] != "pump"
        ]
        result = await calculate_house(spec)
        elec = result.electrical

        # Should have water pump circuit
        pump_circuits = [c for c in elec["circuits"] if c["type"] == "pump"]
        assert len(pump_circuits) == 1
        assert pump_circuits[0]["source_status"] == "calculated"
        assert pump_circuits[0]["power_w"] > 0

    @pytest.mark.asyncio
    async def test_hvac_outdoor_unit_weight_in_civil(self) -> None:
        """HVAC outdoor unit weight appears in civil results."""
        result = await calculate_house(_make_house_spec())
        civ = result.civil

        assert "hvac_roof_load_kn" in civ
        assert civ["hvac_roof_load_kn"] > 0
