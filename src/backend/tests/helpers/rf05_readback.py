"""Independent readback of the synthetic RF05 projects. Contains no user inputs."""
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path

import pytest

from tests.integration.test_phase28h_design_run_roundtrip import _assert_boq_truth


def _hash(data):
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _check_structure(ancillary, cv):
    framing = cv["framing"]
    assert framing["equilibrium"]["balanced"]
    assert not cv["load_path_scope"]["beam_self_weight"]["unverified_span_estimate_ids"]
    gamma = cv["profile"]["materials"]["concrete_unit_weight_kn_m3"]
    designs = {row["beam_id"]: row for row in cv["beam_designs"]}
    assert len(designs) == len(cv["beam_designs"]) == len(ancillary["beams_v2"]) > 0
    columns = {c["id"]: c for c in ancillary["columns_v2"]}
    weights = {}
    reactions = defaultdict(float)
    for beam in ancillary["beams_v2"]:
        bid = beam["id"]
        design = designs[bid]
        assert design["passed"] and beam["self_weight_basis"] == "selected_section"
        assert design["depth_m"] == beam["depth_m"]
        assert design["width_m"] == beam["width_m"]
        weight = design["width_m"] * design["depth_m"] * beam["clear_length_m"] * gamma
        assert beam["self_weight_kn"] == pytest.approx(weight, abs=1e-7)
        assert bid not in weights
        weights[bid] = weight
        rows = design["bottom_bar_layers"]
        count = sum(layer["count"] for layer in rows)
        assert count == design["bottom_bar_count"]
        depth = sum(layer["count"] * layer["depth_from_top_mm"] for layer in rows) / count
        assert design["effective_depth_mm"] == round(depth, 1)
        service = weight + beam["wall_dead_kn"] + beam["tributary_slab_dead_kn"]
        assert beam["total_service_dead_kn"] == pytest.approx(service)
        assert len(set(beam["support_stack_ids"])) == 2
        for stack, base, storey in zip(
            beam["support_stack_ids"], beam["support_column_ids"], beam["storey_column_ids"], strict=True
        ):
            assert columns[base]["stack_id"] == columns[storey]["stack_id"] == stack
            assert columns[base]["floor_number"] == 1
            assert columns[storey]["floor_number"] == beam["floor_number"]
            reactions[stack] += service / 2
    for row in framing["column_reactions"]:
        assert row["components"]["dead_slab_beam_wall_kn"] == pytest.approx(reactions.pop(row["stack_id"], 0))
    assert not reactions
    supports = framing["support_transfer"]
    walls = supports["walls_by_floor"]
    assert walls
    for wall in walls.values():
        assert set(wall["section_conflict_ids"]) <= set(wall["review_wall_ids"])
        assert set(wall["unconfirmed_wall_ids"]) <= set(wall["review_wall_ids"])
        assert set(wall["review_wall_ids"]) <= wall["sections_by_wall_id"].keys()
        assert sum(r["load_kn"] for r in wall["strips"] if r["path"] == "beam_projection") == pytest.approx(
            wall["applied_kn"], abs=1e-6
        )
    return {
        "beam_weights_kn": weights, "self_weight_kn": round(sum(weights.values()), 6),
        "support_status": supports["status"], "equilibrium": framing["equilibrium"],
        "review_wall_ids": {n: v["review_wall_ids"] for n, v in walls.items()},
        "section_conflicts": {n: v["section_conflict_ids"] for n, v in walls.items()},
        "footings": [{k: f.get(k) for k in ("footing_code", "grid_ref", "passed", "service_p_kn")}
                     for f in cv["foundations"]],
        "load_path_scope": cv["load_path_scope"], "soil": cv["profile"]["soil"],
        "quantities": cv["rebar_takeoff"]["summary"],
    }


def _prices(run, calculations, boq):
    _assert_boq_truth(boq)
    summary = run["result_summary"]
    lines = calculations["boq"]["items"]
    measured = {r["quantity_evidence_id"]: r for r in lines}
    priced = {r["price_snapshot"]["quantity_evidence_id"]: r for r in boq["items"]}
    assert len(measured) == len(lines) == summary["boq_item_count"]
    assert len(priced) == len(boq["items"]) == summary["boq_priced_row_count"]
    assert priced.keys() <= measured.keys()
    assert len(measured.keys() - priced.keys()) == summary["boq_pending_rate_count"]
    register = []
    for key, row in measured.items():
        item = {k: row.get(k) for k in ("catalog_code", "quantity_evidence_id", "discipline", "quantity", "unit")}
        item["status"] = "UNPRICED"
        if key in priced:
            bound = priced[key]
            assert row["unit"] == bound["unit"] and row["quantity"] == pytest.approx(bound["quantity"])
            snap = bound["price_snapshot"]
            assert Decimal(str(snap["unit_price"])) == Decimal(str(bound["unit_price_thb"]))
            item.update(status=snap["source_meta"]["status"], price_book_item_id=snap["price_book_item_id"],
                        unit_thb=bound["unit_price_thb"], total_thb=bound["total_price_thb"],
                        vat_basis=snap["source_meta"].get("vat_basis"))
        register.append(item)
    ref = run["input_snapshot"]["estimate_reference_book"]
    return {"price_book_id": run["price_book_id"], "estimate_edition": ref["edition"],
            "estimate_sha256": ref["sha256"], "priced_subtotal_thb": boq["grand_total_thb"],
            "discipline_totals": boq["discipline_totals"], "pending_rates": len(measured) - len(priced),
            "rows": register}


def pilot_evidence(config, run, calculations, boq, mirror, *, study=False):
    """Report synthetic runs alongside their existing JUnit shard, never as acceptance."""
    snapshot = run["input_snapshot"]
    geometry = snapshot["architecture_geometry"]
    brief = snapshot["brief_configuration"]
    ledger, pilot = brief["pilot_area_ledger"], brief["pilot_layout"]
    assert pilot["mirror_x"] is mirror
    assert bool(pilot.get("frame_study")) == study
    assert geometry["pilot_layout"] == pilot
    assert geometry["spec_id"] == ledger["source_spec_id"]
    floors = ledger["floors"]
    assert len(floors) == (2 if pilot["archetype_id"] == "SC-2F-HIP" else 1)
    assert sum(f["areas_m2"]["interior"] for f in floors) == pytest.approx(ledger["net_interior_m2"])
    hosts = {room["room_id"]: f["floor_number"] for f in floors for room in f["rooms"]}
    sanitary = calculations["sanitary"]
    for fixture in sanitary["fixtures"]:
        assert hosts[fixture["room_id"]] == fixture["floor_number"]
    electrical = calculations["electrical"]
    pump, = (c for c in electrical["circuits"] if c["load_type"] == "pump")
    assert pump["power_w"] == sanitary["pump_power_w"]
    routes = sanitary["route_measurements"]
    risers = routes.get("soil_riser_review", {})
    if len(floors) == 2:
        soil, = risers.values()
        assert soil["status"] == "NEEDS_EVIDENCE"
        assert soil["net_overlap_m2"] == pytest.approx(3.7925)
        assert 0 <= soil["after_structural_projection_m2"] <= soil["net_overlap_m2"]
    else:
        assert not risers
    report = {
        "scope": "PRELIMINARY_FRAME_COMPARISON_ONLY", "run": run["id"], "spec": geometry["spec_id"],
        "version": snapshot["version"], "pilot": pilot, "layout_sha256": _hash(ledger),
        "reference_sha256": brief["reference"]["image_sha256"], "source": os.getenv("CIRCLE_SHA1"),
        "workflow": os.getenv("CIRCLE_WORKFLOW_ID"), "net_interior_m2": ledger["net_interior_m2"],
        "floors": [{key: f[key] for key in ("floor_number", "ffl_m", "areas_m2", "gross_m2", "rooms", "cuts")}
                   for f in floors],
        "civil": _check_structure(geometry["ancillary_geometry"], calculations["civil"]["civil_v2"]),
        "boq": _prices(run, calculations, boq), "pump_w": pump["power_w"],
        "panel_xy_m": {k: (electrical.get("service_panel_placement") or {}).get(k) for k in ("x_m", "y_m")},
        "circuit_routes": [
            {k: c.get(k) for k in ("circuit_id", "room_ids", "route_length_m", "route_source_status",
                                   "wire_mm2", "conductor_count", "conduit_size_mm", "voltage_drop_pct")}
            for c in electrical["circuits"]
        ],
        "main_a": electrical["main_breaker_a"], "main_current_a": electrical["main_current_a"],
        "solar_intent": calculations["solar"]["intent"], "riser": risers,
        "missing_z": sum(row["missing_z"] for row in routes["rows"] if row["length_basis"] != "schematic_riser"),
        "schematic_missing_z": sum(row["missing_z"] for row in routes["rows"]
                                   if row["length_basis"] == "schematic_riser"),
    }
    if os.environ.get("CIRCLECI") == "true":
        directory = Path(config.getoption("xmlpath")).resolve().parent
        side = "right" if mirror else "left"
        kind = "option" if study else "catalog"
        if pilot.get("frame_study") == "fixed-frame-1217-v1":
            kind = "fixed"
        target = directory / f"rf05-{pilot['archetype_id']}-{side}-{kind}.json"
        with target.open("x", encoding="utf8") as stream:
            json.dump(report, stream, ensure_ascii=False, sort_keys=True, allow_nan=False)
