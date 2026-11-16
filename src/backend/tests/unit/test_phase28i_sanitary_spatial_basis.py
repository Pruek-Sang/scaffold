"""Frozen real-source controls for sanitary placement dependencies."""
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.services.mep_design_basis import build_mep_design_basis, hash_mep_design_basis
from app.services.generators.base import GeneratorInput
from app.services.generators.sanitary_route_model import build_sanitary_route_model
from app.services.cross_artifact_trace import build_sanitary_artifact_trace


def snapshot():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(body).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return json.loads(body)["runtime_snapshot"]


def test_sanitary_basis_owns_exact_nonaliased_snapshot_geometry():
    original = snapshot()
    before = deepcopy(original)
    basis = build_mep_design_basis(original)
    spatial = basis.get("sanitary_spatial_source")
    assert isinstance(spatial, dict), "S1_SANITARY_SPATIAL_SOURCE_MISSING"
    assert spatial["schema"] == "scaffold.sanitary_spatial_source/1"
    assert spatial["coordinate_units"] == "m"
    assert spatial["source_schema"] == original["architecture_geometry"]["schema"]
    assert spatial["spec_id"] == original["architecture_geometry"]["spec_id"]
    assert spatial["project_id"] == original["architecture_geometry"]["project_id"]
    for key in ("floors", "rooms", "boundaries", "walls", "openings"):
        expected = [{k: deepcopy(v) for k, v in row.items() if k != "design_run_id"}
                    for row in original["architecture_geometry"][key]]
        assert spatial[key] == expected
    assert original == before
    spatial["walls"][0]["start_x_m"] += 0.25
    assert original == before
    assert basis["electrical_spatial_source"]["walls"] != spatial["walls"]
    assert hash_mep_design_basis(basis) != basis["design_basis_hash"]


@pytest.mark.parametrize("field,replacement", [
    ("position_along_wall_m", 0.123), ("width_m", 0.777),
    ("swing_direction", "outward"), ("swing_side", "right"),
])
def test_actual_sanitary_door_dependency_is_preserved_and_hashed(field, replacement):
    original = snapshot()
    door = next(row for row in original["architecture_geometry"]["openings"] if row["opening_type"] == "door")
    changed = deepcopy(original)
    target = next(row for row in changed["architecture_geometry"]["openings"] if row["id"] == door["id"])
    assert target[field] != replacement
    target[field] = replacement
    baseline, modified = build_mep_design_basis(original), build_mep_design_basis(changed)
    assert "sanitary_spatial_source" in modified, "S1_SANITARY_DOOR_NOT_FROZEN"
    frozen = next(row for row in modified["sanitary_spatial_source"]["openings"] if row["id"] == door["id"])
    assert frozen[field] == replacement
    assert baseline["design_basis_hash"] != modified["design_basis_hash"]
    assert modified["design_basis_hash"] == hash_mep_design_basis(modified)
    assert modified == build_mep_design_basis(json.loads(json.dumps(changed)))


@pytest.mark.parametrize("missing", ["project_id", "spec_id"])
def test_sanitary_spatial_source_rejects_missing_frozen_owner(missing):
    original = snapshot()
    del original["architecture_geometry"][missing]
    with pytest.raises(ValueError, match="SANITARY_SPATIAL_SOURCE_INVALID: frozen project/spec identity missing"):
        build_mep_design_basis(original)


def test_sanitary_geometry_is_stable_across_transport_and_run_association():
    original = snapshot()
    baseline = build_mep_design_basis(original)
    changed = deepcopy(original)
    changed["architecture_geometry"]["design_run_id"] = "afdd6e2d-e80f-45f8-aa65-74410de73f87"
    for name in ("floors", "rooms", "boundaries", "walls", "openings"):
        for row in changed["architecture_geometry"][name]:
            row["design_run_id"] = changed["architecture_geometry"]["design_run_id"]
    replay = build_mep_design_basis(changed)
    assert replay["sanitary_spatial_source"] == baseline["sanitary_spatial_source"]
    assert replay["design_basis_hash"] == baseline["design_basis_hash"]
    transported = json.loads(json.dumps(replay))
    assert hash_mep_design_basis(transported) == replay["design_basis_hash"]


@pytest.mark.parametrize("row_status,ref_status,remove_ref,expected,complete", [
    ("derived_preliminary", None, False, "derived_preliminary", True),
    ("user_provided", None, False, "user_provided", True),
    ("engineer_verified", "needs_data", False, "needs_data", False),
    (None, None, False, "needs_data", False),
    ("needs_data", "user_provided", False, "user_provided", True),
    ("derived_preliminary", None, True, "derived_preliminary", False),
])
def test_actual_placed_fixture_retains_declared_source_status(
    row_status, ref_status, remove_ref, expected, complete,
):
    body = (Path(__file__).parents[1] / "fixtures/phase28i_wet_final_crop_actual_input_20261115.json").read_bytes()
    assert sha256(body).hexdigest() == "90aeea6728ea95e2afad7b44d15c2fb8a60d57484d223181ec3b673136d0bad7"
    source = GeneratorInput.from_dict(json.loads(body))
    original = asdict(source)
    calculated = deepcopy(source.calc_results["sanitary"])
    assert len(calculated["fixtures"]) > 1
    for fixture in calculated["fixtures"]:
        assert fixture["source_status"] == "derived_preliminary"
        assert fixture["source_ref"]["source_table"] == "bim.rooms"
        assert "source_status" not in fixture["source_ref"]
        assert isinstance(fixture["x_m"], (int, float))
        assert isinstance(fixture["y_m"], (int, float))
        if row_status is None:
            del fixture["source_status"]
        else:
            fixture["source_status"] = row_status
        if remove_ref:
            fixture["source_ref"] = {}
        elif ref_status is not None:
            fixture["source_ref"]["source_status"] = ref_status
    before = deepcopy(calculated)
    # The materializer consumes calculator rows before persisted placement rows exist.
    runtime = replace(source, house_ledger={**source.house_ledger, "sanitary": calculated})
    model = build_sanitary_route_model(runtime)
    by_id = {row["fixture_id"]: row for row in calculated["fixtures"]}
    assert set(by_id) == {fixture.fixture_id for fixture in model.fixtures}
    for fixture in model.fixtures:
        row = by_id[fixture.fixture_id]
        assert fixture.source_status == expected
        assert fixture.source_ref == row["source_ref"]
        for key in ("x_m", "y_m", "room_id", "floor_number", "dfu", "wsfu",
                    "drain_diameter_mm", "supply_diameter_mm", "vent_diameter_mm"):
            assert getattr(fixture, key) == row[key]
    trace = build_sanitary_artifact_trace(model)
    assert (trace["actual_source_completeness_pct"] == 100.0) is complete
    assert calculated == before
    assert asdict(source) == original
