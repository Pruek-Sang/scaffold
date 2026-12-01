"""RED-first controls for Step 1: calculation-owned preliminary wind load basis.

Verifies DPT 1311-50 cl 2.2-2.6 + EN 1991-1-4 cl 7.2.1(3)/7.2.5 duopitch and
overhang wind compilation, exact geometry recomputation, Rating Engine
calculation-owned load-basis qualification, and STR-CALC parameter disclosure.
"""
from __future__ import annotations

import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

V6_WIND_GEOMETRY = Path(__file__).resolve().parents[1] / "fixtures" / "phase28i_batch_b_wind_geometry.json"


def _batch_b_geometry() -> dict:
    geometry = json.loads(V6_WIND_GEOMETRY.read_bytes())
    canonical = json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode()
    assert sha256(canonical).hexdigest() == "215db2bdf3130e8eb323b91334002dc7eb52114b1c56766de084bc397c856f20"
    return geometry


def test_preliminary_wind_compiler_builds_complete_16_zone_directional_envelope():
    from app.services.calculators.roof_preliminary_wind_basis import (
        COEFFICIENT_DOMAIN_REF,
        build_preliminary_gable_wind_declaration,
    )
    from app.services.calculators.roof_wind_geometry_domain import upper_roof_pressure_regions

    geometry = _batch_b_geometry()
    regions = upper_roof_pressure_regions(geometry)["regions"]
    assert len(regions) == 16

    declaration, service_combos = build_preliminary_gable_wind_declaration(geometry)
    assert declaration["coefficient_domain_ref"] == COEFFICIENT_DOMAIN_REF
    assert declaration["ground_elevation_mm"] == 0.0
    assert declaration["site"]["v50_m_s"] == pytest.approx(25.0)
    assert declaration["site"]["building_height_m"] == pytest.approx(7.775352077758099, abs=1e-6)

    cases = declaration["cases"]
    uls_cases = {k for k, v in cases.items() if v["limit_state"] == "ULS"}
    sls_cases = {k for k, v in cases.items() if v["limit_state"] == "SLS"}
    assert len(uls_cases) == 6
    assert len(sls_cases) == 6
    assert set(service_combos) == {f"C_{name}" for name in sls_cases}

    # Every case must cover all 16 actual regions with finite coefficients.
    expected_zone_ids = {r["zone_id"] for r in regions}
    overhang_ids = {r["zone_id"] for r in regions if r["underside_region"] == "outside_upper_wall"}
    interior_ids = {r["zone_id"] for r in regions if r["underside_region"] == "inside_upper_wall"}
    wall_band_ids = {r["zone_id"] for r in regions if r["underside_region"] == "above_wall_band"}
    assert overhang_ids and interior_ids and wall_band_ids

    for name, case in cases.items():
        zones = case["pressure_zones"]
        assert set(zones) == expected_zone_ids
        # Wall band is shielded on underside.
        for zid in wall_band_ids:
            assert zones[zid]["c_opposite"] == 0.0
        # Overhang underside under +X wind (blowing straight onto the +X overhang) must be positive (+1.6).
        if "X_POS" in name:
            for zid in overhang_ids:
                assert zones[zid]["c_opposite"] == pytest.approx(1.6)
                assert zones[zid]["c_external"] < 0.0
        # Interior uplift cases use DPT Case 2 positive internal pressure (+0.30 * 2.0 = +0.60).
        if "UPLIFT" in name:
            for zid in interior_ids:
                assert zones[zid]["c_opposite"] == pytest.approx(0.60)
        # Interior downward-pressure cases use DPT Case 2 negative internal pressure (-0.45 * 2.0 = -0.90).
        if "PRESS" in name:
            for zid in interior_ids:
                assert zones[zid]["c_opposite"] == pytest.approx(-0.90)


def test_preliminary_wind_never_downgrades_open_coastal_or_user_override():
    from app.services.calculators.roof_preliminary_wind_basis import (
        resolve_preliminary_wind_site,
    )

    geometry = _batch_b_geometry()
    urban = resolve_preliminary_wind_site(geometry, exposure="urban_suburban")
    assert urban["reference_pressure_kn_m2"] == pytest.approx(0.60)
    assert urban["q_peak_uls_kn_m2"] >= 0.60

    coastal = resolve_preliminary_wind_site(geometry, exposure="open_coastal")
    assert coastal["reference_pressure_kn_m2"] == pytest.approx(1.00)
    assert coastal["q_peak_uls_kn_m2"] >= 1.00 - 1e-9
    assert coastal["site"]["v50_m_s"] > 25.0

    override = resolve_preliminary_wind_site(geometry, exposure="urban_suburban", wind_reference_kn_m2=1.25)
    assert override["q_peak_uls_kn_m2"] >= 1.25 - 1e-9

    with pytest.raises(ValueError, match="below"):
        resolve_preliminary_wind_site(geometry, exposure="open_coastal", wind_reference_kn_m2=0.60)


def test_calculation_owned_load_basis_unlocks_rating_engine_and_rejects_tampering():
    from app.services.calculators.roof_calculated_local_resistance import KEY
    from app.services.calculators.roof_multiport_qualification import (
        PRELIMINARY_LOAD_BASIS_SCHEMA,
        attach_calculated_design,
        current_design_qualification,
        frame_basis,
    )
    from app.services.calculators.roof_multiport_reanalysis import digest
    from tests.unit.test_phase28i_integrated_design_qualification import fixture

    raw, report, phys = fixture()
    raw["roof_normal_pressure_transfer"]["wind_design_basis"]["basis_kind"] = "declared_project"
    q = report["multiport_qualification"]
    q["frame_basis_sha256"] = frame_basis(raw)
    report["source_sha256"] = digest(raw)
    from app.services.calculators.roof_multiport_reanalysis import physical_source_digest

    local = report[KEY]
    local["source_sha256"] = physical_source_digest(raw)
    local["link_component_ratings"]["source_sha256"] = physical_source_digest(raw)
    # Remove unresolved gap on bearing_link:B so it tests PASS via calculated load basis!
    q["items"]["bearing_link:B"]["required_gap_evidence"] = [
        "independent_end_flexibility_and_motion_verification"
    ]
    calc_load = {
        "schema": PRELIMINARY_LOAD_BASIS_SCHEMA,
        "status": "PASS",
        "load_basis_source": "calculated_preliminary_design",
        "frame_basis_sha256": q["frame_basis_sha256"],
        "pressure_source_sha256": digest(raw["roof_normal_pressure_transfer"]),
        "combinations_sha256": digest(raw["load_combinations"]),
        "capacity_approval": False,
        "review_status": "PENDING",
    }
    q["calculated_load_basis"] = calc_load
    q["calculated_load_basis_sha256"] = digest(calc_load)

    attach_calculated_design(raw, report, phys)
    design = current_design_qualification(q)
    assert design["load_basis_status"] == "PASS"
    assert design["load_basis_source"] == "calculated_preliminary_design"
    assert design["load_basis_unverified"] == []
    assert design["items"]["bearing_link:B"]["status"] == "PASS"
    assert design["items"]["bearing_link:B"]["rating_source"] == "calculated_design"
    assert design["counts"]["bearing_link"]["pass"] == 1
    assert design["partial_rating_schedule"]["load_basis_sha256"] == digest(calc_load)
    assert q["load_basis"] is None  # Curated archive stays strictly separate!
    assert design["capacity_approval"] is False

    # Tampering with calculated_load_basis must fail closed!
    bad_q = deepcopy(q)
    bad_q["calculated_load_basis"]["status"] = "INCOMPLETE"
    with pytest.raises(ValueError, match="calculated load basis"):
        current_design_qualification(bad_q)

    # Synthetic QA wind must ALWAYS be rejected even if a calculated_load_basis is injected!
    bad_raw = deepcopy(raw)
    bad_raw["roof_normal_pressure_transfer"]["wind_design_basis"]["basis_kind"] = "synthetic_qa"
    bad_report = deepcopy(report)
    bad_report["source_sha256"] = digest(bad_raw)
    bad_report["multiport_qualification"]["frame_basis_sha256"] = frame_basis(bad_raw)
    bad_report["multiport_qualification"]["calculated_load_basis"]["frame_basis_sha256"] = frame_basis(bad_raw)
    bad_report["multiport_qualification"]["calculated_load_basis"]["pressure_source_sha256"] = digest(
        bad_raw["roof_normal_pressure_transfer"]
    )
    bad_report["multiport_qualification"]["calculated_load_basis_sha256"] = digest(
        bad_report["multiport_qualification"]["calculated_load_basis"]
    )
    bad_report[KEY]["source_sha256"] = physical_source_digest(bad_raw)
    bad_report[KEY]["link_component_ratings"]["source_sha256"] = physical_source_digest(bad_raw)
    with pytest.raises(ValueError, match="synthetic wind"):
        attach_calculated_design(bad_raw, bad_report, phys)
