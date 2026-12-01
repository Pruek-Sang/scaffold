"""Mixed-section preliminary design on original Batch B geometry; no ratings."""
import math
from copy import deepcopy

import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from tests.generators.test_batch_b_source_dims import (
    _auxiliary_failure_summary,
    _generate_zip,
    _make_supported_batch_b_input,
    declared_placement_hash,
    verify_dxf_zip_quality,
)
from tests.unit.test_phase28i_roof_role_sections import mixed_profile


def test_actual_batch_b_role_resize_preserves_geometry_and_recomputes_cad(monkeypatch):
    captured = []
    original = draft.propose_roof_framing

    def record(source, profile):
        if not captured:
            captured.append((deepcopy(source), deepcopy(profile)))
        return original(source, profile)

    # Capture the original actual fixture declaration while executing the
    # same real producer. No solver, rating or CAD verdict is mocked.
    with monkeypatch.context() as m:
        m.setattr(draft, "propose_roof_framing", record)
        data = _make_supported_batch_b_input()
    snapshot, profile = captured[0]
    old = deepcopy(data.dxf_composition.roof.planes[0])
    ctx = frame_context(data.dxf_composition)
    baseline = validate_roof_frame_analysis(old, ctx)
    profile["member_sections_by_role"] = mixed_profile()["member_sections_by_role"]
    result = draft.propose_roof_framing(snapshot, profile)
    basis = draft.read_roof_framing_basis(result)
    plane, = result["ancillary_geometry"]["roof_planes"]
    props = plane["properties"]
    rows = props["structure_layout"]["members"]
    original_rows = old["properties"]["structure_layout"]["members"]
    assert len(rows) == 77
    assert len({tuple(point) for row in rows for point in row["axis_mm"]}) == 42
    assert [(row["id"], row["axis_mm"]) for row in rows] == [
        (row["id"], row["axis_mm"]) for row in original_rows]
    seats = props["structure_bearings"]["bearings"]
    assert len(seats) == 4
    assert all(row["seat_footprint"]["gross_overlap_mm2"] == pytest.approx(20000.) for row in seats)
    # Same original support and roof coordinates, loads and case factors.
    assert props["solved_geometry"] == old["properties"]["solved_geometry"]
    assert props["frame_analysis"]["load_combinations"] == old["properties"]["frame_analysis"]["load_combinations"]
    report = draft.calculate_draft_gravity_reactions(result, basis)[plane["id"]]
    area = props["structure_layout"]["catalog_sections_by_member"]
    density = profile["gravity_analysis"]["unit_weight_kn_m3"]
    weight = math.fsum(math.dist(*row["axis_mm"])/1000*area[row["id"]]["area_m2"]*density for row in rows)
    original_weight = math.fsum(math.dist(*row["axis_mm"])/1000*profile["seed_section"]["area_m2"]*density
                                for row in original_rows)
    assert report["equilibrium"]["G"]["applied_force_kn"][2] - baseline["equilibrium"]["G"]["applied_force_kn"][2] == pytest.approx(original_weight-weight)
    assert report["source_sha256"] != baseline["source_sha256"]
    assert not report["capacity_approval"]
    actual, = data.dxf_composition.roof.planes
    # Keep all original drainage and nonstructural source declarations.
    for key in ("structure_layout", "structure_bearings", "frame_analysis"):
        actual["properties"][key] = deepcopy(props[key])
    actual["properties"].pop("frame_analysis_report", None)
    model_hash = declared_placement_hash(data.dxf_composition)
    for device in data.dxf_composition.devices:
        device.source_ref["source_model_hash"] = model_hash
    reread = verify_dxf_zip_quality(_generate_zip(data))
    assert reread["local_verdict"] == "FAIL"
    assert "ROOF_STRUCTURE_NEEDS_DATA" in _auxiliary_failure_summary(reread)["ROOF-PLAN"]["missing_sources"]
    print("MIXED_BATCH_B", {"members": len(rows), "nodes": 42, "seats": len(seats),
                             "original_weight_kn": original_weight, "candidate_weight_kn": weight})
