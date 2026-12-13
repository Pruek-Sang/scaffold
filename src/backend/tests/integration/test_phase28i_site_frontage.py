"""Actual Brief/revision/run/export/download for single-frontage source truth."""
from __future__ import annotations

import hashlib
from dataclasses import asdict
from io import BytesIO, StringIO
import json
from pathlib import Path
import uuid
from zipfile import ZipFile

import ezdxf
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
        assert record["road_paths"] == 1 and record["paper_lengths_mm"] == pytest.approx([10000 / 100], abs=.001), record
        assert record["scale"] == "1:100"
        assert artifact["metadata"]["sheet_size"] == "A3" and artifact["metadata"]["drawing_scale"] == 100
        if audit == "pdf_dimensions":
            boundary = boundary_page_readback(artifact["content"])
            (tmp_path / "page-fit-readback.json").write_text(json.dumps(boundary, indent=2), encoding="utf-8")
            assert boundary["page_mm"] == pytest.approx([297., 420.], abs=.001)
            with pymupdf.open(stream=artifact["content"], filetype="pdf") as document:
                text = document[0].get_text()
            assert "Lot Width: 10.0m" in text and "Lot Depth: 20.0m" in text, ("FRONTAGE_SITE_DIMENSION_VALUE", text)
            assert "ROAD FRONTAGE / WIDTH รอข้อมูลความกว้างถนน" in text
            assert "WIDTH NEEDS DATA" not in text


async def test_declared_road_width_survives_brief_run_and_both_downloads(request, tmp_path):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I declared road width")
    brief = await _create_brief_spec(client, headers, project["id"], content="road width 12.50 m. " + VALID_BRIEF)
    run, _, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
        geometry = await load_geometry_from_db(project["id"], run["id"], session)
    site = source.dxf_composition.site_boundary
    assert site.vertices == [(0., 0.), (10000., 0.), (10000., 20000.), (0., 20000.)]
    assert len(site.road_frontages) == 1
    assert site.road_frontages[0]["road_width_m"] == 12.5
    assert site.road_frontages[0]["source_ref"]["input_path"] == "spec_json.site.road_width_m"
    assert [road.road_width_m for road in geometry.road_frontages] == [12.5]

    pdf = await _generate_export(client, headers, run["id"], "X3")
    (tmp_path / "X3.pdf").write_bytes(pdf["content"])
    with pymupdf.open(stream=pdf["content"], filetype="pdf") as document:
        assert "ROAD FRONTAGE / WIDTH 12.50m" in document[0].get_text()

    dxf = await _generate_export(client, headers, run["id"], "FLR-PLAN-DXF")
    (tmp_path / "FLR-PLAN-DXF.zip").write_bytes(dxf["content"])
    with ZipFile(BytesIO(dxf["content"])) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        cards = json.loads(bundle.read(manifest["sheet_scorecards"]["proof"]))["scorecards"]
        site_card = next(card for card in cards if card["layout_name"] == "SITE-PLAN")
        drawing = ezdxf.read(StringIO(bundle.read(site_card["dxf_file"]).decode("utf-8")))
    assert site_card["local_verdict"] == "PASS", site_card
    assert any(entity.dxf.text == "ROAD FRONTAGE / WIDTH 12.50m" for entity in drawing.modelspace().query("TEXT"))
