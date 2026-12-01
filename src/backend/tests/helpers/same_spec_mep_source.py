"""Separate validated per-run evidence identity from unchanged physical MEP input."""
from copy import deepcopy

from app.services.calculators.floor_plate_source import validate_floor_plate_sources
from app.services.calculators.electrical_document import verify_electrical_evidence_manifest
from app.services.mep_design_basis import hash_mep_design_basis


def assert_same_physical_mep_basis(first, second, first_calculations, second_calculations):
    assert first["id"] != second["id"] and first["project_id"] == second["project_id"], "SAME_SPEC_RUN_IDENTITY"
    canonical = []
    bindings = []
    for run in (first, second):
        architecture = run["input_snapshot"]["architecture_geometry"]
        assert architecture["design_run_id"] == run["id"] and architecture["project_id"] == run["project_id"], (
            "SAME_SPEC_ARCHITECTURE_LINEAGE")
        profiles = validate_floor_plate_sources(architecture)
        assert profiles, "SAME_SPEC_EXPECTED_REAL_FLOOR_PROFILES"
        profile_by_floor = {row["floor_id"]: row for row in profiles}
        basis = deepcopy(run["input_snapshot"]["mep_design_basis"])
        assert basis["design_basis_hash"] == hash_mep_design_basis(basis), "SAME_SPEC_OWN_BASIS_HASH"
        bindings.append(basis.pop("design_basis_hash"))
        for section in ("electrical_spatial_source", "sanitary_spatial_source"):
            floors = basis[section]["floors"]
            assert {row["id"] for row in floors} == set(profile_by_floor), "SAME_SPEC_FLOOR_INVENTORY"
            for floor in floors:
                profile = floor["floor_plate_source"]
                assert profile == profile_by_floor[floor["id"]], "SAME_SPEC_FROZEN_PROFILE_BINDING"
                assert profile["design_run_id"] == run["id"], "SAME_SPEC_FLOOR_RUN_LINEAGE"
                for key in ("design_run_id", "profile_sha256", "source_geometry_sha256"):
                    profile.pop(key)
        canonical.append(basis)
    assert canonical[0] == canonical[1], "SAME_SPEC_PHYSICAL_MEP_SOURCE_CHANGED"
    for basis_hash, calculations in zip(bindings, (first_calculations, second_calculations), strict=True):
        manifest = calculations["electrical"]["calculation_evidence_manifest"]
        assert manifest["design_basis_hash"] == basis_hash, "SAME_SPEC_MANIFEST_BASIS_BINDING"
        assert verify_electrical_evidence_manifest(manifest) == [], "SAME_SPEC_EVIDENCE_INVALID"
    return canonical[0]
