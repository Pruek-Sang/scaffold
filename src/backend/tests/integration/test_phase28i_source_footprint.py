"""Actual Brief/run/source/X3 download and direct DB footprint contracts."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker
from shapely.geometry import Polygon
from shapely.ops import unary_union

from app.services.exports import ExportService, _build_generator_input
from app.services.generators.geometry_loader import load_geometry_from_db
from tests.helpers.report_site_footprint import expected_ground, verify_pdf_coverage
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design, _generate_export,
    canonical_standard_profile as canonical_standard_profile,
)
from tests.integration.test_phase28i_site_validation import VALID_BRIEF


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("auto_apply_migrations", "canonical_standard_profile",
    "async_client", "auth_headers_fixture", "project_factory")]


@pytest.mark.parametrize("audit", ["snapshot", "direct_db", "download"])
async def test_actual_source_ground_coverage_and_pdf(request, tmp_path: Path, audit):
    client, headers = request.getfixturevalue("async_client"), request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I FOOTPRINT {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"],
        "scope": "LOCAL_REAL_API_SOURCE_FOOTPRINT"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=VALID_BRIEF)
    run, calculations, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
        direct = await load_geometry_from_db(project["id"], run["id"], session) if audit == "direct_db" else None
    (tmp_path / "source-input.json").write_text(json.dumps(asdict(source), indent=2, default=str), encoding="utf-8")
    (tmp_path / "run-readback.json").write_text(json.dumps({"run": run, "calculations": calculations}, indent=2), encoding="utf-8")
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], brief["spec_id"], run["id"])
    architecture = run["input_snapshot"]["architecture_geometry"]
    floor, owners, expected = expected_ground(architecture)
    if audit == "download":
        artifact = await _generate_export(client, headers, run["id"], "X3")
        (tmp_path / "actual-X3.pdf").write_bytes(artifact["content"])
        (tmp_path / "export-readback.json").write_text(json.dumps({k: v for k, v in artifact.items() if k != "content"}, indent=2), encoding="utf-8")
        result = verify_pdf_coverage(artifact["content"], architecture)
        (tmp_path / "coverage-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        assert artifact["sha256"] == hashlib.sha256(artifact["content"]).hexdigest()
        assert artifact["metadata"]["site_footprint_source"]["floor_id"] == floor["id"]
    else:
        geo = direct if direct is not None else source.geometry_data
        (tmp_path / "actual-geometry.json").write_text(json.dumps(asdict(geo), indent=2, default=str), encoding="utf-8")
        assert Polygon(geo.building_footprint_vertices).is_valid, "FP_REAL_API_BOW_TIE"
        model = getattr(geo, "site_footprint", None)
        assert model is not None and model.floor_id == floor["id"], "FP_REAL_API_FLOOR_OWNERSHIP"
        observed = unary_union([Polygon(r.exterior_m, r.holes_m) for r in model.regions])
        assert observed.symmetric_difference(expected).area < 1e-10
        assert list(model.source_room_ids) == owners
        assert "FP_WALL_ENCLOSURE_SOURCE_GAP" in model.gaps and "FP_NON_ROOM_FLOOR_SURFACE_GAP" in model.gaps
