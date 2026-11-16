"""Real owned DB design input -> immutable run -> PDF/CAD download parity."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
import uuid
from zipfile import ZipFile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.geometry_runtime import RoofPlane
from app.services.exports import ExportService, _build_generator_input
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.geometry_loader import load_geometry_from_db
from tests.helpers.report_roof_drainage import explicit_plan_layout, verify_pdf_drainage
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)

pytestmark = [pytest.mark.asyncio,pytest.mark.usefixtures("auto_apply_migrations",
    "canonical_standard_profile","async_client","auth_headers_fixture","project_factory")]


async def test_real_explicit_roof_input_survives_pdf_and_cad_downloads(request,tmp_path):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I explicit roof plan parity")
    (tmp_path/"owned-project.json").write_text(json.dumps({"project_id":project["id"]}),encoding="utf-8")
    brief = await _create_brief_spec(client,headers,project["id"],content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"))
    factory = async_sessionmaker(request.getfixturevalue("test_engine"),expire_on_commit=False)
    async with factory() as session:
        roof = (await session.execute(select(RoofPlane).where(RoofPlane.project_id==uuid.UUID(project["id"]),
            RoofPlane.source_spec_id==uuid.UUID(brief["spec_id"]),RoofPlane.design_run_id.is_(None)))).scalar_one()
        plane = {"id":str(roof.id),"properties":deepcopy(roof.properties)}
        layout = explicit_plan_layout(plane)
        roof.properties = {**deepcopy(roof.properties),"drainage_layout":deepcopy(layout)}
        await session.commit()
    run,calculations,_boq = await _run_design(client,headers,project["id"],brief["spec_id"])
    frozen, = run["input_snapshot"]["architecture_geometry"]["ancillary_geometry"]["roof_planes"]
    assert frozen["id"] == plane["id"] and frozen["properties"]["drainage_layout"] == layout
    assert frozen["properties"]["solved_geometry"] == plane["properties"]["solved_geometry"]
    async with factory() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session,uuid.UUID(run["id"])))
        db_geometry = await load_geometry_from_db(project_id=project["id"],design_run_id=run["id"],db_session=session)
        db_roof, = db_geometry.roof_planes
        assert db_roof.roof_plane_id==plane["id"] and db_roof.drainage_layout==layout
        db_roof.drainage_layout["outlets"][0]["diameter_mm"]+=1
    (tmp_path/"snapshot.json").write_text(json.dumps(run["input_snapshot"],indent=2),encoding="utf-8")
    (tmp_path/"source-input.json").write_text(json.dumps(asdict(source),default=str,indent=2),encoding="utf-8")
    assert len(source.geometry_data.roof_planes)==1
    pdf_roof, = source.geometry_data.roof_planes
    assert getattr(pdf_roof,"drainage_layout",None)==layout,"REAL_API_ROOF_PDF_ADAPTER_DROPS_LAYOUT"
    assert pdf_roof.roof_plane_id==plane["id"]
    source_plane, = source.dxf_composition.roof.planes
    assert source_plane["properties"]["drainage_layout"]==layout
    assert calculations["architecture"]["wall_datum_basis"]==run["input_snapshot"]["derived_wall_datum"]
    files = {}
    responses = {}
    for code,name in (("A7","roof.pdf"),("FLR-PLAN-DXF","cad.zip")):
        generated = await client.post(f"/api/v1/design-runs/{run['id']}/exports/{code}",headers=headers)
        assert generated.status_code==200,generated.text
        export = generated.json()
        meta=export["metadata"]
        assert all(str(meta["house_manifest"][key])==str(value) for key,value in (
            ("project_id",project["id"]),("spec_id",brief["spec_id"]),("design_run_id",run["id"])))
        assert run["id"] in meta["audit_tag"] and export["id"] in meta["audit_tag"]
        if code=="A7":
            trace,=meta["source_data_contract"]["drainage_layouts"]
            assert trace["roof_plane_id"]==plane["id"]
            assert trace["roof_geometry_sha256"]==layout["roof_geometry_sha256"]
            assert trace["outlets"]==len(layout["outlets"])
            assert trace["scope"]=="plan_geometry_not_hydraulic_approval"
        responses[code]={"id":export["id"],"audit_tag":meta["audit_tag"],
                         "source_data_contract":meta.get("source_data_contract")}
        downloaded = await client.get(f"/api/v1/exports/{export['id']}/download",headers=headers)
        assert downloaded.status_code==200,downloaded.text
        files[name] = downloaded.content
        (tmp_path/name).write_bytes(downloaded.content)
    (tmp_path/"exports.json").write_text(json.dumps(responses,indent=2),encoding="utf-8")
    readback = verify_pdf_drainage(files["roof.pdf"],source_plane)
    truth = verify_cad_package_truth(files["cad.zip"])
    assert truth["verdict"]=="PASS",truth["errors"]
    with ZipFile(BytesIO(files["cad.zip"])) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert (manifest["project_id"],manifest["spec_id"],manifest["design_run_id"]) == (
            project["id"],brief["spec_id"],run["id"])
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered, = model["composition"]["roof"]["planes"]
        assert delivered["properties"]==source_plane["properties"]
        assert delivered["id"]==plane["id"]
    (tmp_path/"readback.json").write_text(json.dumps({"scope":"REAL_API_OWNED_INPUT_NOT_PURE_UI_OR_HYDRAULIC_APPROVAL",
        "project_id":project["id"],"run_id":run["id"],"pdf":readback,"cad_truth":truth["verdict"],
        "sha256":{key:sha256(value).hexdigest() for key,value in files.items()}},indent=2),encoding="utf-8")
