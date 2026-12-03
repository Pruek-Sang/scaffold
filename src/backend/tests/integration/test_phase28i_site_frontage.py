"""Actual Brief/revision/run/export/download for single-frontage source truth."""
from __future__ import annotations

import hashlib
from dataclasses import asdict
import json
from pathlib import Path
import uuid

import pytest
import pymupdf
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.exports import ExportService, _build_generator_input
from app.services.generators.geometry_loader import load_geometry_from_db
from tests.helpers.report_site_frontage import pdf_road_readback, boundary_page_readback
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design, _generate_export,
    canonical_standard_profile as canonical_standard_profile,
)
from tests.integration.test_phase28i_site_validation import VALID_BRIEF


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("auto_apply_migrations", "canonical_standard_profile",
    "async_client", "auth_headers_fixture", "project_factory")]


@pytest.mark.parametrize("revision", [False, True], ids=["create", "revision"])
@pytest.mark.parametrize("audit", ["source", "db_source", "pdf_download", "pdf_dimensions"])
async def test_actual_single_frontage_source_and_pdf(request, tmp_path: Path, revision, audit):
    client, headers = request.getfixturevalue("async_client"), request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I FRONTAGE {revision} {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"],
        "scope": "LOCAL_REAL_API_FRONTAGE"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=VALID_BRIEF)
    spec_id = brief["spec_id"]
    if revision:
        response = await client.post(f"/api/v1/projects/{project['id']}/specs/{spec_id}/revise",
            headers=headers, json={"edits": {"site.front_setback_m": 4.}})
        assert response.status_code == 200, response.text
        spec_id = response.json()["id"]
    run, calculations, _ = await _run_design(client, headers, project["id"], spec_id)
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
        if audit == "db_source":
            direct_geo = await load_geometry_from_db(project["id"], run["id"], session)
            (tmp_path / "direct-db-geometry.json").write_text(json.dumps(asdict(direct_geo), indent=2, default=str), encoding="utf-8")
    (tmp_path / "source-input.json").write_text(json.dumps(asdict(source), indent=2, default=str), encoding="utf-8")
    (tmp_path / "run-readback.json").write_text(json.dumps({"project_id": project["id"], "spec_id": spec_id,
        "run": run, "calculations": calculations}, indent=2, default=str), encoding="utf-8")
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], spec_id, run["id"])
    site = source.dxf_composition.site_boundary
    assert site.vertices == [(0., 0.), (10000., 0.), (10000., 20000.), (0., 20000.)]
    if audit == "db_source":
        assert [(r.start_vertex_index, r.end_vertex_index) for r in direct_geo.road_frontages] == [(0, 1)], "FRONTAGE_DB_EDGE_COUNT"
        assert direct_geo.road_frontages[0].road_width_m is None
    elif audit == "source":
        assert site.road_frontage_edges == [(0, 1)], ("FRONTAGE_SOURCE_EDGE_COUNT", site.road_frontage_edges)
        assert len(site.road_frontages) == 1 and site.road_frontages[0]["road_width_m"] is None
        assert [(r.start_vertex_index, r.end_vertex_index) for r in source.geometry_data.road_frontages] == [(0, 1)]
        assert source.geometry_data.road_frontages[0].road_width_m is None
    else:
        artifact = await _generate_export(client, headers, run["id"], "X3")
        (tmp_path / "downloaded-X3.pdf").write_bytes(artifact["content"])
        record = pdf_road_readback(artifact["content"], source.geometry_data)
        (tmp_path / "pdf-readback.json").write_text(json.dumps({"export_id": artifact["export_id"], "export_metadata": artifact["metadata"],
            "sha256": artifact["sha256"], "source_sha256": hashlib.sha256((tmp_path / "source-input.json").read_bytes()).hexdigest(),
            **record}, indent=2), encoding="utf-8")
        assert record["road_paths"] == 1 and record["paper_lengths_mm"] == pytest.approx([100.], abs=.001), record
        assert artifact["metadata"]["sheet_size"] == "A3" and artifact["metadata"]["drawing_scale"] == 100
        if audit == "pdf_dimensions":
            (tmp_path / "page-fit-readback.json").write_text(json.dumps(boundary_page_readback(artifact["content"]), indent=2), encoding="utf-8")
            with pymupdf.open(stream=artifact["content"], filetype="pdf") as document:
                text = document[0].get_text()
            assert "Lot Width: 10.0m" in text and "Lot Depth: 20.0m" in text, ("FRONTAGE_SITE_DIMENSION_VALUE", text)
