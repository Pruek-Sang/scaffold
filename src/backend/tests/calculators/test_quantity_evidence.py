"""Phase 28 quantity authority and anti-tamper regression tests."""

from __future__ import annotations

import json
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.quantity_evidence import (
    resolve_quantity_evidence,
    verify_quantity_evidence_manifest,
)
from app.services.runtime_spec import compile_runtime_house_spec
from app.models.run_results import BOQItem


def _calc_results(*, route_length_m: float | None = 12.0) -> dict:
    circuit = {
        "circuit_id": "C-01",
        "name": "Living lighting",
        "wire_mm2": 1.5,
        "conductor_count": 3,
        "conduit_size_mm": 20.0,
        "room_ids": ["room-f1"],
        "route_source_status": "derived_preliminary",
    }
    if route_length_m is not None:
        circuit["route_length_m"] = route_length_m
    return {
        "architecture": {
            "rooms": [
                {
                    "room_id": "room-f1",
                    "name": "Living Room",
                    "area_m2": 20.0,
                    "floor_number": 1,
                    "source_status": "persisted_geometry",
                },
                {
                    "room_id": "room-f2",
                    "name": "Bedroom",
                    "area_m2": 15.0,
                    "floor_number": 2,
                    "source_status": "persisted_geometry",
                },
            ],
            "floor_count": 2,
            "room_inventory_scope": "all_floors",
        },
        "electrical": {"circuits": [circuit]},
    }


def _runtime_snapshot() -> dict:
    return {
        "mep_design_basis": {"design_basis_hash": "basis-001"},
        "architecture_geometry": {
            "floors": [
                {"floor_number": 1, "slab_thickness_m": 0.125},
                {"floor_number": 2, "slab_thickness_m": 0.15},
            ]
        },
        "civil": {"slab_thickness_m": 0.2},
    }


def _rehash(manifest: dict) -> None:
    payload = deepcopy(manifest)
    payload.pop("manifest_hash", None)
    manifest["manifest_hash"] = sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    ).hexdigest()


def test_quantities_come_from_room_area_slab_and_route_sources() -> None:
    result = resolve_quantity_evidence(_calc_results(), _runtime_snapshot())
    by_id = {row["item_id"]: row for row in result["items"]}

    assert by_id["BOQ-ARCH-FLOOR-room-f1"]["quantity"] == 21.0
    assert by_id["BOQ-ARCH-FLOOR-room-f2"]["quantity"] == 15.75
    assert by_id["BOQ-CONC-FLOOR-SLAB"]["quantity"] == pytest.approx(4.75)
    assert by_id["BOQ-ELEC-CABLE-C-01"]["quantity"] == 39.6
    assert by_id["BOQ-ELEC-CONDUIT-C-01"]["quantity"] == 13.2
    assert verify_quantity_evidence_manifest(
        result["quantity_evidence_manifest"]
    ) == []


@pytest.mark.parametrize("phases, amps", [(1, 80), (3, 40), (1, 40), (3, 80)])
def test_panel_price_is_specific_to_both_final_ratings(phases: int, amps: int) -> None:
    from app.services.calculators.disciplines.boq import _calc_boq
    from app.services.calculators.house_result import HouseCalculationResult
    from app.services.design_runs import _rating_mismatch

    house = HouseCalculationResult()
    house.electrical = {
        "phase_count": phases, "main_breaker_a": float(amps),
        "circuits": [{"circuit_id": "C-01", "poles": 1, "breaker_a": 10, "rcd_type": "MCB"}],
    }
    spec = {"rooms": [{"id": "a", "area_m2": 10, "type": "bedroom"}]}
    rows = _calc_boq(spec, house)["items"]
    panel, = [row for row in rows if row["kind"] == "distribution_panel"]
    assert panel["catalog_code"] == f"ELEC-MDB-{phases}PH-{amps}A"
    assert panel["quantity"] == 1 and panel["unit"] == "set"
    assert panel["required_rating"] == {"phase_count": phases, "main_breaker_a": amps}
    assert not _rating_mismatch(panel, {"catalog_presentation": {"data": panel["required_rating"]}})
    for wrong in ({}, {"phase_count": 4 - phases, "main_breaker_a": amps},
                  {"phase_count": phases, "main_breaker_a": amps + 1}):
        assert _rating_mismatch(panel, {"catalog_presentation": {"data": wrong}})


@pytest.mark.parametrize("phases, amps", [(None, 40), (True, 40), (2, 40), (3, None), (1, 0),
                                         (3, True), (1, float("nan")), (1, 40.5), (3, "40"), (1, float("inf"))])
def test_incomplete_panel_cannot_pick_a_generic_price(phases, amps) -> None:
    from app.services.calculators.boq_selection import panel_selection

    panel = panel_selection({"phase_count": phases, "main_breaker_a": amps})
    assert panel["pricing_hold"] and "required_rating" not in panel
    assert panel["catalog_code"].startswith("REQUIREMENT-")


def test_budget_preserves_unpriced_measurement_until_a_real_rate_is_present() -> None:
    from app.services.calculators.boq_budget import resolve_scope

    key = "boq.floor_finish.a"
    hold = dict(ref=key, name="FL1", quantity=10.5, unit="m2", amount=None, status="UNPRICED", reason="SKU pending")
    review = dict(pending=[hold], scope=[], prices=[])
    budget = dict(run="r", items=[], covered=[], unmatched=[key])
    decision, = resolve_scope(review, budget)
    assert decision == dict(ref=key, name="FL1", quantity=10.5, unit="m2", project_state="UNPRICED",
                            budget_state="UNPRICED", basis="SKU pending")
    quote = dict(ref=key, group="measured", status="PROVISIONAL", code="test", quantity=10.5, unit="m2",
                 total_price_thb=105, source="test", version="1", vat_basis="VAT_EXCLUDED")
    for invalid in (dict(unmatched=[]), dict(unmatched=[key, key]), dict(unmatched=["other"]), dict(items=[quote])):
        with pytest.raises(ValueError):
            resolve_scope(review, {**budget, **invalid})
    for invalid in (dict(amount=0), dict(reason=""), dict(quantity=0)):
        with pytest.raises(ValueError, match="invalid unpriced measurement"):
            resolve_scope({**review, "pending": [{**hold, **invalid}]}, budget)
    priced, = resolve_scope(review, {**budget, "items": [quote], "unmatched": []})
    assert priced["budget_state"] == "PROVISIONAL" and priced["basis"] == "test"


def test_floor_selections_survive_quantity_rebuild_and_pending_export() -> None:
    from app.services.calculators.disciplines.architecture import _calc_architecture
    from app.services.calculators.disciplines.boq import _calc_boq
    from app.services.calculators.house_result import HouseCalculationResult
    from app.services.design_runs import _pending_quantity
    from app.services.generators.estimate_scope import pending_items
    from app.services.generators.floor_finish_codes import floor_code_rows

    rooms = [{"id": key, "room_type": use, "area_m2": area, "floor_number": 1}
             for key, use, area in (("a", "bedroom", 20), ("b", "bathroom", 4),
                                    ("c", "parking", 10), ("d", "terrace", 6))]
    spec = {"rooms": rooms, "architecture": {"floor_material_by_use": {
        "FL1": "TEST-DRY", "FL2": "TEST-WET", "FL3": "ARCH-FLOOR-FINISH-GENERIC",
    }}}
    original = deepcopy(spec)
    house = HouseCalculationResult()
    house.architecture = _calc_architecture(spec)
    house.boq = _calc_boq(spec, house)
    rebuilt = resolve_quantity_evidence(house.to_dict(), spec)
    assert spec == original
    assert verify_quantity_evidence_manifest(rebuilt["quantity_evidence_manifest"]) == []
    for source in (house.boq, rebuilt):
        finishes = [row for row in source["items"] if row["kind"] == "floor_finish"]
        assert [row["catalog_code"] for row in finishes] == [
            "TEST-DRY", "TEST-WET", "REQUIREMENT-FLOOR-FL3", "REQUIREMENT-FLOOR-FL4",
        ]
        assert [bool(row.get("pricing_hold")) for row in finishes] == [False, False, True, True]

    floors = [row for row in rebuilt["items"] if row["kind"] == "floor_finish"]
    held = [_pending_quantity(row, row.get("pricing_hold", "NO_PRICE_SOURCE: TEST-WET")) for row in floors[1:]]
    pending = pending_items({"preliminary_boq_parameter_register": held}, "architecture", floors)
    assert len(pending) == 3 and all(row["total_price_thb"] is None for row in pending)
    assert [row["catalog_code"] for row in pending] == [row["catalog_code"] for row in floors[1:]]
    sheet = floor_code_rows(rooms, [floors[0], *pending])
    assert {row["room_id"]: row["boq_m2"] for row in sheet} == {"a": 21, "b": 4.2, "c": 10.5, "d": 6.3}
    with pytest.raises(ValueError, match="Missing measured quantity"):
        _pending_quantity({**floors[1], "section": "wall"}, "missing")
    with pytest.raises(ValueError, match="Missing measured quantity"):
        _pending_quantity({**floors[1], "quantity_trace": {"a": 4.2}}, "missing")

    evidence = deepcopy(rebuilt["quantity_evidence_manifest"])
    wet = next(row for row in evidence["items"] if row["quantity_evidence_id"] == "boq.floor_finish.b")
    wet["catalog_code"] = "TEST-DRY"
    _rehash(evidence)
    assert any("floor catalog code differs" in error for error in verify_quantity_evidence_manifest(evidence))


def test_cable_quantity_changes_with_geometry_route_length() -> None:
    short = resolve_quantity_evidence(
        _calc_results(route_length_m=8.0),
        _runtime_snapshot(),
    )
    long = resolve_quantity_evidence(
        _calc_results(route_length_m=18.0),
        _runtime_snapshot(),
    )

    short_cable = next(
        row for row in short["items"] if row["kind"] == "cable"
    )
    long_cable = next(row for row in long["items"] if row["kind"] == "cable")
    short_conduit = next(
        row for row in short["items"] if row["kind"] == "conduit"
    )
    long_conduit = next(
        row for row in long["items"] if row["kind"] == "conduit"
    )
    assert short_cable["quantity"] == 26.4
    assert long_cable["quantity"] == 59.4
    assert short_conduit["quantity"] == 8.8
    assert long_conduit["quantity"] == 19.8
    assert short["quantity_evidence_manifest"]["manifest_hash"] != (
        long["quantity_evidence_manifest"]["manifest_hash"]
    )


def test_missing_route_is_explicit_and_never_becomes_fixed_length_cable() -> None:
    result = resolve_quantity_evidence(
        _calc_results(route_length_m=None),
        _runtime_snapshot(),
    )

    assert not any(row["kind"] == "cable" for row in result["items"])
    assert result["source_status"] == "needs_data"
    assert result["warnings"] == [
        "NEEDS_DATA: electrical.circuits[C-01].route_length_m"
    ]


def test_per_floor_template_trace_aggregates_repeated_floor_quantity() -> None:
    calc_results = _calc_results(route_length_m=None)
    calc_results["architecture"] = {
        "rooms": [
            {
                "room_id": "room-template",
                "name": "Typical bedroom",
                "area_m2": 15.0,
                "floor_number": 1,
                "source_status": "derived_preliminary",
            }
        ],
        "floor_count": 2,
        "room_inventory_scope": "per_floor_template",
    }
    runtime = _runtime_snapshot()
    runtime["architecture_geometry"] = {"floors": []}

    result = resolve_quantity_evidence(calc_results, runtime)
    slab = next(row for row in result["items"] if row["kind"] == "concrete")

    assert slab["quantity"] == 6.0
    assert slab["quantity_trace"] == {"room-template": 6.0}


def test_boq_catalog_selection_is_nullable_until_product_is_selected() -> None:
    assert BOQItem.__table__.c.catalog_entry_id.nullable is True


def test_independent_oracle_rejects_rehashed_quantity_tampering() -> None:
    result = resolve_quantity_evidence(_calc_results(), _runtime_snapshot())
    manifest = deepcopy(result["quantity_evidence_manifest"])
    cable_entry = next(
        row for row in manifest["entries"] if ".cable." in row["evidence_id"]
    )
    cable_item = next(
        row for row in manifest["items"] if ".cable." in row["quantity_evidence_id"]
    )
    cable_entry["outputs"]["quantity"] = 15.0
    cable_item["quantity"] = 15.0
    _rehash(manifest)

    errors = verify_quantity_evidence_manifest(manifest)

    assert any("quantity does not reconcile" in error for error in errors)


@pytest.mark.parametrize("case", [
    "centimetre", "item_only", "waste", "unit", "circuit", "missing_pair", "duplicate_item",
    "source_ref", "catalog", "declared_unit", "boolean",
])
def test_rf05_quantity_rejects_rehashed_source_and_projection_drift(case: str) -> None:
    calc = _calc_results()
    calc["boq"] = {"items": [{
        "item_id": "LP-1", "discipline": "electrical", "section": "distribution",
        "catalog_code": "ELEC-MDB-RESIDENTIAL", "kind": "distribution_panel",
        "quantity": 1, "unit": "set", "quantity_source_refs": [{"source_field": "electrical.panel_id"}],
    }]}
    manifest = resolve_quantity_evidence(calc, _runtime_snapshot())["quantity_evidence_manifest"]
    assert not verify_quantity_evidence_manifest(manifest)
    entries = {entry["evidence_id"]: entry for entry in manifest["entries"]}
    items = {row["quantity_evidence_id"]: row for row in manifest["items"]}
    key = "boq.electrical.cable.C-01"
    wire = entries[key]
    panel = next(row for row in items.values() if row["item_id"] == "LP-1")
    if case == "centimetre":
        items[key]["quantity"] = wire["outputs"]["quantity"] = 39.61
    elif case == "item_only":
        items[key]["quantity"] = 39.59
    elif case == "waste":
        wire["inputs"]["waste_factor"] = 1.5
        items[key]["quantity"] = wire["outputs"]["quantity"] = 54.0
    elif case == "unit":
        items[key]["unit"] = wire["outputs"]["unit"] = "mm"
    elif case == "circuit":
        wire["inputs"]["circuit_id"] = "C-99"
    elif case == "missing_pair":
        manifest["entries"].remove(wire)
        manifest["items"].remove(items[key])
    elif case == "duplicate_item":
        panel["item_id"] = items[key]["item_id"]
    elif case == "source_ref":
        wire["source_refs"][0]["source_field"] = "electrical.circuits[C-99].route_length_m"
    elif case == "catalog":
        panel["catalog_code"] = "DIFFERENT-SKU"
    elif case == "declared_unit":
        panel["unit"] = entries[panel["quantity_evidence_id"]]["outputs"]["unit"] = "m2"
    else:
        panel["quantity"] = True
    _rehash(manifest)
    errors = verify_quantity_evidence_manifest(manifest)
    assert errors and not any("manifest_hash" in error for error in errors)


@pytest.mark.asyncio
async def test_persisted_all_floor_rooms_are_not_multiplied_again() -> None:
    spec = {
        "floors": 2,
        "rooms": [
            {
                "id": "room-f1",
                "name": "Living Room",
                "type": "living_room",
                "width": 4.0,
                "length": 5.0,
                "area_m2": 20.0,
                "floor_number": 1,
            },
            {
                "id": "room-f2",
                "name": "Bedroom",
                "type": "bedroom",
                "width": 3.0,
                "length": 5.0,
                "area_m2": 15.0,
                "floor_number": 2,
            },
        ],
        "occupants": 2,
        "has_solar": False,
        "has_ev": False,
        "has_water_tank": True,
        "land_area_sqw": 50.0,
        "electrical": {
            "phases": 1,
            "loads": [{"name": "Lighting", "power_w": 300.0}],
        },
        "civil": {"slab_thickness_m": 0.125},
    }

    result = await calculate_house(spec)

    assert result.architecture["room_inventory_scope"] == "all_floors"
    assert result.architecture["gfa_m2"] == 35.0
    slab = next(
        row for row in result.boq["items"] if row["kind"] == "concrete"
    )
    assert slab["quantity"] == pytest.approx(4.38, abs=0.01)


def test_runtime_spec_preserves_civil_calculation_inputs() -> None:
    project_spec = SimpleNamespace(
        spec_json={"civil": {"slab_thickness_m": {"value": 0.18}}}
    )

    runtime = compile_runtime_house_spec(project_spec, [])

    assert runtime.civil == {"slab_thickness_m": 0.18}
    assert runtime.to_calculator_payload()["civil"]["slab_thickness_m"] == 0.18


@pytest.mark.asyncio
async def test_conductor_inventory_follows_one_and_three_phase_circuits() -> None:
    common = {
        "floors": 1,
        "rooms": [
            {
                "id": "room-1",
                "name": "Utility",
                "type": "utility_room",
                "width": 3.0,
                "length": 3.0,
                "floor_number": 1,
            }
        ],
        "occupants": 2,
        "has_solar": False,
        "has_ev": False,
        "has_water_tank": False,
        "land_area_sqw": 50.0,
        "civil": {"slab_thickness_m": 0.15},
    }
    one_phase = deepcopy(common)
    one_phase["electrical"] = {
        "phases": 1,
        "loads": [
            {
                "name": "Lighting",
                "power_w": 1000.0,
                "poles": 1,
            }
        ],
    }
    three_phase = deepcopy(common)
    three_phase["electrical"] = {
        "phases": 3,
        "loads": [
            {
                "name": "Three phase pump",
                "power_w": 9000.0,
                "phase": "3PH",
                "poles": 3,
            }
        ],
    }

    one_result = await calculate_house(one_phase)
    three_result = await calculate_house(three_phase)
    one_circuit = next(
        row for row in one_result.electrical["circuits"] if row["name"] == "Lighting"
    )
    three_circuit = next(
        row
        for row in three_result.electrical["circuits"]
        if row["name"] == "Three phase pump"
    )

    assert one_circuit["conductor_count"] == 3
    assert three_circuit["conductor_count"] == 5
    assert one_circuit["poles"] == 1
    assert three_circuit["poles"] == 3
    assert one_circuit["conduit_fill_pct"] > 0
    assert three_circuit["conduit_fill_pct"] > 0
