"""Actual API/PG frozen-source preparation, NOT generated stair inventory proof."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import uuid

import pytest
from shapely.geometry import Point, Polygon
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.run_results import DesignRun
from app.services.calculators.stair_lighting import stair_lighting_groups
from app.services.mep_design_basis import hash_mep_design_basis
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory",
)]


async def test_actual_api_stair_anchor_component_uses_the_persisted_frozen_basis(request, tmp_path: Path):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I ST4 source component NOT inventory closure")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_STAIR_COMPONENT_NOT_GENERATED_INVENTORY",
    }), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        stored = (await session.execute(select(DesignRun).where(
            DesignRun.id == uuid.UUID(run["id"]), DesignRun.project_id == uuid.UUID(project["id"]),
        ))).scalar_one()
        assert stored.input_snapshot == run["input_snapshot"]
        snapshot = deepcopy(stored.input_snapshot)
    architecture = snapshot["architecture_geometry"]
    assert (architecture["project_id"], architecture["spec_id"], architecture["design_run_id"]) == (
        project["id"], brief["spec_id"], run["id"])
    basis = snapshot["mep_design_basis"]
    assert hash_mep_design_basis(basis) == basis["design_basis_hash"]
    policy = basis["effective_rules"]["electrical"]["stair_lighting_policy"]
    assert policy == {"profile_id": "residential-stair-lighting/1", "lights_per_served_floor": 1,
                      "switch_topology": "two_location", "preliminary_switch_separation_m": .4}
    source = basis["electrical_spatial_source"]
    before = deepcopy((source, policy))
    groups = stair_lighting_groups(source, policy)
    assert (source, policy) == before
    assert len(groups) == len(architecture["ancillary_geometry"]["stair_shafts"]) == 1
    floors = {row["id"]: row for row in architecture["floors"]}
    for group in groups:
        shaft = next(row for row in architecture["ancillary_geometry"]["stair_shafts"] if row["id"] == group["stair_shaft_id"])
        assert group["owner_floor_id"] == shaft["floor_id"]
        assert group["stair_geometry_sha256"] == shaft["properties"]["stair_geometry"]["geometry_sha256"]
        assert group["light_quantity"] == len(group["served_floor_ids"]) == len(group["floor_locations"]) == 2
        for location in group["floor_locations"]:
            landing = next(row for row in shaft["properties"]["stair_geometry"]["landings"]
                           if row["id"] == location["landing_id"])
            assert landing["role"] == "floor_access"
            assert landing["level_mm"] == floors[location["floor_id"]]["level_z_m"] * 1000
            polygon = Polygon([(point[0]/1000, point[1]/1000) for point in landing["vertices_mm"]])
            light, switch = (Point(location[key]["x_m"], location[key]["y_m"])
                             for key in ("light_anchor_m", "switch_anchor_m"))
            assert polygon.contains(light) and polygon.contains(switch)
            assert light.distance(switch) == pytest.approx(.4, abs=1e-12)
    minimum_input = {key: source[key] for key in ("schema", "source_schema", "floors", "stair_shafts")}
    assert stair_lighting_groups(minimum_input, policy) == groups
    (tmp_path / "source-component-proof.json").write_text(json.dumps({
        "scope": "ACTUAL_API_PG_STAIR_SOURCE_COMPONENT_NOT_GENERATED_INVENTORY_OR_CLOUD",
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "design_basis_hash": basis["design_basis_hash"], "policy": policy,
        "minimum_source_input": minimum_input, "groups": groups,
        "full_snapshot_sha256": sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest(),
    }, indent=2), encoding="utf-8")
