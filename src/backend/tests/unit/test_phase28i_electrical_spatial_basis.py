"""Real snapshot mutation controls for missing electrical spatial dependencies."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.services.mep_design_basis import build_mep_design_basis, hash_mep_design_basis


_RECORD = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"


def _snapshot() -> dict:
    raw = _RECORD.read_bytes()
    assert sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return json.loads(raw)["runtime_snapshot"]


@pytest.mark.parametrize("dependency", ["stair", "site"])
def test_actual_spatial_source_changes_electrical_basis_hash(dependency: str) -> None:
    original = _snapshot()
    before = deepcopy(original)
    changed = deepcopy(original)
    ancillary = changed["architecture_geometry"]["ancillary_geometry"]
    if dependency == "stair":
        source = ancillary["stair_shafts"][0]["properties"]["stair_geometry"]
        assert source["schema"] == "scaffold.stair_surface_source/1"
        assert source["units"] == "mm"
        source["reservation_mm"]["x"] += 125.0
    else:
        assert len(ancillary["site_boundary_vertices"]) == 4
        for vertex in ancillary["site_boundary_vertices"]:
            vertex["x_m"] += 0.125
    changed_before = deepcopy(changed)
    baseline = build_mep_design_basis(original)
    modified = build_mep_design_basis(changed)
    assert original == before and changed == changed_before
    assert baseline["design_basis_hash"] == hash_mep_design_basis(baseline)
    assert modified["design_basis_hash"] == hash_mep_design_basis(modified)
    assert modified["design_basis_hash"] != baseline["design_basis_hash"], (
        f"ES1: actual {dependency} source changed but electrical design basis did not"
    )


def test_the_stair_design_result_does_not_change_the_frozen_electrical_basis() -> None:
    snapshot = _snapshot()
    before = build_mep_design_basis(snapshot)
    shaft = snapshot["architecture_geometry"]["ancillary_geometry"]["stair_shafts"][0]
    shaft["properties"]["stair_structure"] = {"waist_mm": 140, "passed": True}
    after = build_mep_design_basis(snapshot)
    assert after == before and after["design_basis_hash"] == before["design_basis_hash"]
    assert shaft["properties"]["stair_structure"]["waist_mm"] == 140


def test_actual_spatial_basis_json_roundtrip_is_deterministic_and_nonmutating() -> None:
    snapshot = _snapshot()
    before = deepcopy(snapshot)
    first = build_mep_design_basis(snapshot)
    transported = build_mep_design_basis(json.loads(json.dumps(snapshot)))
    assert first == transported
    assert first["design_basis_hash"] == hash_mep_design_basis(first)
    assert snapshot == before


def test_frozen_basis_contains_exact_applicable_spatial_sources_without_run_identity() -> None:
    snapshot = _snapshot()
    architecture = snapshot["architecture_geometry"]
    basis = build_mep_design_basis(snapshot)
    spatial = basis.get("electrical_spatial_source")
    assert isinstance(spatial, dict), "ES1: MEP basis omits electrical spatial source"
    assert spatial["schema"] == "scaffold.electrical_spatial_source/1"
    assert spatial["source_schema"] == architecture["schema"]
    for key in ("floors", "rooms", "boundaries", "walls", "openings"):
        expected = [{k: deepcopy(v) for k, v in row.items() if k != "design_run_id"}
                    for row in architecture[key]]
        assert spatial[key] == expected, f"ES1: {key} did not retain exact source rows"
    for key in ("stair_shafts", "site_boundary_vertices"):
        expected = [{k: deepcopy(v) for k, v in row.items() if k != "design_run_id"}
                    for row in architecture["ancillary_geometry"][key]]
        assert spatial[key] == expected, f"ES1: {key} did not retain exact source rows"
    changed_run = deepcopy(snapshot)
    changed_run["architecture_geometry"]["design_run_id"] = "e0c6051f-d8db-43bb-9042-839f64895bb3"
    for key in ("boundaries", "walls", "openings"):
        for row in changed_run["architecture_geometry"][key]:
            row["design_run_id"] = changed_run["architecture_geometry"]["design_run_id"]
    assert build_mep_design_basis(changed_run)["design_basis_hash"] == basis["design_basis_hash"], (
        "Run identity alone must not change the same immutable engineering basis"
    )
