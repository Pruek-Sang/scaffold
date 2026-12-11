"""Real owned DB design input -> immutable run -> PDF/CAD download parity."""
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from itertools import combinations
import json
import math
import uuid
from zipfile import ZipFile

import ezdxf
from ezdxf import bbox
import fitz
from io import StringIO
import pytest
from shapely import get_coordinates, union_all
from shapely.geometry import LineString, Polygon, box
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.bim_core import Floor, Project, ProjectSpec
from app.models.geometry_runtime import RoofPlane, WallSegment
from app.services.brief_materialization import _ensure_roof_plane
from app.services.calculators.roof_coverage_source import validate_roof_storey_coverage
from app.services.exports import ExportService, _build_generator_input
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.geometry_loader import load_geometry_from_db
from tests.helpers.report_roof_drainage import (
    declare_notched_split_drainage, explicit_plan_layout, verify_pdf_drainage,
)
from tests.helpers.report_roof_views import verify_section_pdf_cut_ink
from tests.helpers.report_rcp_cad import data, markers
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)

pytestmark = [pytest.mark.asyncio,pytest.mark.usefixtures("auto_apply_migrations",
    "canonical_standard_profile","async_client","auth_headers_fixture","project_factory")]


@pytest.mark.parametrize(("family","split"),[
    ("gable_roof",False),("mono_pitch",False),("gable_roof",True),
],ids=["gable_roof","mono_pitch","gable_split_catchments"])
async def test_declared_irregular_roof_outline_is_persisted_without_bbox(request,tmp_path,family,split):
    from app.models.geometry_runtime import RoofPlaneBoundaryVertex

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I declared irregular {family}")
    (tmp_path/"owned-project.json").write_text(json.dumps({"project_id":project["id"]}),encoding="utf-8")
    brief = await _create_brief_spec(client,headers,project["id"],content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"))
    project_id,spec_id = uuid.UUID(project["id"]),uuid.UUID(brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"),expire_on_commit=False)
    outline = [(2500.,3500.),(8000.,3500.),(8000.,12000.),(6500.,12000.),
               (6500.,6500.),(4000.,6500.),(4000.,12000.),(2500.,12000.)]
    gabled = family == "gable_roof"
    expected_faces = 2 if gabled else 1
    expected_corners = 10 if gabled else 8
    async with factory() as session:
        owner,spec = await session.get(Project,project_id),await session.get(ProjectSpec,spec_id)
        assert owner is not None and spec is not None
        upper = (await session.scalars(select(Floor).where(Floor.project_id==project_id,Floor.floor_number==2))).one()
        roof = (await session.scalars(select(RoofPlane).where(RoofPlane.project_id==project_id))).one()
        spec.spec_json = {**spec.spec_json,"roof":{
            "type":{"value":family,"source":"user"},
            "footprint_mm":{"value":[list(point) for point in outline],"source":"user"},
            "slope":{"value":10.,"source":"user"},
            "overhang_m":{"value":0.,"source":"user"},
        }}
        await _ensure_roof_plane(session,owner,spec,2,None,top_floor=upper)
        await session.commit()
        await session.refresh(roof)
        saved = (await session.scalars(select(RoofPlaneBoundaryVertex).where(
            RoofPlaneBoundaryVertex.roof_plane_id==roof.id).order_by(RoofPlaneBoundaryVertex.vertex_order))).all()
        assert len(saved) == expected_corners
        solved = deepcopy(roof.properties["solved_geometry"])
        points = [(float(row.x_m)*1000,float(row.y_m)*1000) for row in saved]
        assert Polygon(points).equals(Polygon(outline))
        assert solved["plan_area_m2"] == pytest.approx(33.)
        assert solved["surface_area_m2"] == pytest.approx(33./math.cos(math.radians(10.)))
        assert len(solved["faces"]) == expected_faces
        if gabled:
            ridge, = solved["ridges"]
            high = float(roof.eave_elevation_m)*1000+2750.*math.tan(math.radians(10.))
            assert sorted(ridge) == [[5250.,3500.,high],[5250.,6500.,high]]
            assert len({tuple(face["fall_direction_xy"]) for face in solved["faces"]}) == 2
        assert roof.floor_id == upper.id
        assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in roof.properties["gaps"]
        assert "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" in roof.properties["gaps"]
        await _ensure_roof_plane(session,owner,spec,2,None,top_floor=upper)
        assert roof.properties["solved_geometry"] == solved
        if split:
            payload = {"id": str(roof.id), "properties": deepcopy(roof.properties)}
            layout, hydraulic = declare_notched_split_drainage(payload)
            roof.properties = payload["properties"]
            await session.commit()
    run,_calculations,_boq = await _run_design(client,headers,project["id"],brief["spec_id"])
    stored, = run["input_snapshot"]["architecture_geometry"]["ancillary_geometry"]["roof_planes"]
    assert stored["properties"]["solved_geometry"] == solved
    if split:
        assert stored["properties"]["drainage_layout"] == layout
        assert stored["properties"]["drainage_hydraulics"] == hydraulic
    async with factory() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session,uuid.UUID(run["id"])))
    assert source.dxf_composition.roof.planes[0]["properties"]["solved_geometry"] == solved
    assert source.geometry_data.roof_planes[0].solved_geometry == solved
    files = {}
    for code,name in (("A6","sections.pdf"),("A7","roof.pdf"),("FLR-PLAN-DXF","cad.zip")):
        generated = await client.post(f"/api/v1/design-runs/{run['id']}/exports/{code}",headers=headers)
        assert generated.status_code == 200,generated.text
        export = generated.json()
        assert run["id"] in export["metadata"]["audit_tag"]
        response = await client.get(f"/api/v1/exports/{export['id']}/download",headers=headers)
        assert response.status_code == 200,response.text
        (tmp_path/name).write_bytes(response.content)
        files[name] = response.content
    truth = verify_cad_package_truth(files["cad.zip"])
    assert truth["verdict"] == "PASS",truth["errors"]
    with ZipFile(BytesIO(files["cad.zip"])) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered, = model["composition"]["roof"]["planes"]
        assert delivered["properties"]["solved_geometry"] == solved
        arch = ezdxf.read(StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
        rings = [row for row in arch.modelspace()
                 if {"ROOF_PLANE","cad_sheet_id=A-301"} <= markers(row)]
        (ring,) = rings
        assert ring.closed and len(ring) == expected_corners
        plotted_cover = Polygon(list(ring.get_points("xy")))
        assert plotted_cover.area == pytest.approx(33e6)
        slope = [row for row in arch.modelspace() if "cad_sheet_id=A-301" in markers(row)
                 and markers(row) & {"ROOF_SLOPE","ROOF_SLOPE_HEAD"}]
        assert len(slope) == 3*expected_faces and all(plotted_cover.covers(LineString(
            [row.dxf.start.xy,row.dxf.end.xy])) for row in slope)
        if gabled:
            ridge_line, = [row for row in arch.modelspace()
                           if {"cad_sheet_id=A-301","ROOF_RIDGE"} <= markers(row)]
            assert ridge_line.dxf.start.distance(ridge_line.dxf.end) == pytest.approx(3000.,abs=1e-6)
        if split:
            assert delivered["properties"]["drainage_layout"] == layout
            assert delivered["properties"]["drainage_hydraulics"] == hydraulic
            flows = [row for row in arch.modelspace()
                     if {"cad_sheet_id=A-301","ROOF_DRAIN_FLOW"} <= markers(row)]
            assert {data(row)["drainage_item_id"] for row in flows} == {row["id"] for row in layout["flow_paths"]}
            note, = [row for row in arch.modelspace()
                     if {"cad_sheet_id=A-301","ROOF_OUTLET_CAPACITY"} <= markers(row)]
            expected_lines = [
                f"DP-{side}-{group} | AREA {area:g} m2 | DESIGN {flow:g} L/min | RATED 20 L/min | SUFFICIENT"
                for side in ("W","E") for group,area,flow in (("LOW",4.125,3.3),("UP",12.375,9.9))
            ]
            assert all(note.plain_text(split=True).count(line) == 1 for line in expected_lines)
    sections = verify_section_pdf_cut_ink(files["sections.pdf"],arch,source.dxf_composition.section_lines)
    assert len(sections) == 2 and any(row["roof_paths"] > 0 for row in sections)
    with fitz.open(stream=files["roof.pdf"],filetype="pdf") as pdf:
        page = pdf[0]
        import re
        scales = set(re.findall(r"SCALE 1:(\d+)",page.get_text()))
        (scale,) = [int(value) for value in scales]
        paper_factor = 72/25.4/scale
        paths = page.get_drawings()
        (boundary,) = [path for path in paths if len(path["items"]) == expected_corners
                       and abs((path["width"] or 0.)-.35*72/25.4) < .002]
        edges = [(item[1],item[2]) for item in boundary["items"] if item[0] == "l"]
        assert all(abs(b-c) < .005 for (_,b),(c,_) in zip(edges,edges[1:]+edges[:1],strict=True))
        ring = [(p.x,p.y) for p,_ in edges]
        assert len(ring) == expected_corners
        plotted_cover = Polygon(ring)
        assert plotted_cover.area/(paper_factor**2) == pytest.approx(33e6,rel=1e-5)
        strokes = [(item[1],item[2]) for path in paths for item in path["items"] if item[0] == "l"]
        heads = [LineString([(a.x,a.y),(b.x,b.y)]) for a,b in strokes
                 if abs(a.x-b.x) > .05 and abs(a.y-b.y) > .05]
        assert len(heads) == 2*expected_faces and all(plotted_cover.buffer(.01).covers(line) for line in heads)
        depth_bounds, = page.search_for("8.50 m")
        shafts = [LineString([(a.x,a.y),(b.x,b.y)]) for a,b in strokes if abs(a.x-b.x) < .01
                  and abs(abs(a.y-b.y)-8500*paper_factor) < .05 and abs(a.x-depth_bounds.x1) < 5.]
        (shaft,) = shafts
        assert shaft.distance(box(*depth_bounds)) > .05 and not shaft.intersects(plotted_cover)
        if split:
            ink = " ".join(" ".join(p.get_text().split()) for p in pdf)
            assert all(ink.count(line) == 1 for line in expected_lines)
            assert "ROOF DRAINAGE NEEDS ENGINEER INPUT" in ink
            for sheet in pdf:
                spans = [span for block in sheet.get_text("dict")["blocks"] for line in block.get("lines", [])
                         for span in line["spans"]]
                for span in spans:
                    if span["text"] not in expected_lines:
                        continue
                    bounds = fitz.Rect(span["bbox"])
                    assert span["size"] >= 2.499*72/25.4 and sheet.rect.contains(bounds)
                    collisions = [other["text"] for other in spans if other is not span
                                  and (bounds & fitz.Rect(other["bbox"])).get_area() > .1]
                    assert not collisions,(span["text"],collisions)
    drain_receipt = None
    if split:
        drain_receipt = verify_pdf_drainage(files["roof.pdf"],delivered)
        assert drain_receipt["gutters"] == drain_receipt["flow_paths"] == drain_receipt["outlets"] == 4
    (tmp_path/"irregular-roof-readback.json").write_text(json.dumps({
        "plan_area_m2":solved["plan_area_m2"],"boundary_vertices":expected_corners,"a7_scale":scale,
        "cad_truth":truth["verdict"],"a6_sections":sections,"drainage_readback":drain_receipt,
        "sha256":{name:sha256(value).hexdigest() for name,value in files.items()},
    },indent=2),encoding="utf-8")


async def test_declared_storey_roofs_replace_envelope_in_new_run(request, tmp_path):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I declared two-level roof")
    (tmp_path/"owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"))
    project_id, spec_id = uuid.UUID(project["id"]), uuid.UUID(brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    declaration = {"schema": "scaffold.roof_storey_surfaces_input/1", "levels": [
        {"floor_number": 1, "type": "mono_pitch", "slope_deg": 10., "slope_direction_deg": 90., "overhang_mm": 0.,
         "eave_elevation_mm": 3000.},
        {"floor_number": 2, "type": "gable_roof", "slope_deg": 25., "slope_direction_deg": 90., "overhang_mm": 500.,
         "eave_elevation_mm": 5800.},
    ]}
    async with factory() as session:
        spec = await session.get(ProjectSpec, spec_id)
        parent = (await session.scalars(select(RoofPlane).where(RoofPlane.project_id == project_id))).one()
        assert spec is not None
        parent_id, parent_properties = parent.id, deepcopy(parent.properties)
        spec.spec_json = {**spec.spec_json, "roof": {**(spec.spec_json.get("roof") or {}),
                                                    "storey_surfaces": declaration}}
        await session.commit()
    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    geometry = run["input_snapshot"]["architecture_geometry"]
    assert "roof_storey_surface_basis" in geometry, "RUN_KEPT_SINGLE_ENVELOPE_INSTEAD_OF_DECLARED_SURFACES"
    frozen = geometry["ancillary_geometry"]
    planes = frozen["roof_planes"]
    assert len(planes) >= 1
    upper, *lower = planes
    assert upper["floor_id"] == geometry["floors"][1]["id"]
    if lower:
        assert {plane["floor_id"] for plane in lower} == {geometry["floors"][0]["id"]}
        assert {plane["eave_elevation_m"] for plane in lower} == {3.}
        assert max(plane["ridge_elevation_m"] for plane in lower) < upper["eave_elevation_m"]
    assert all(plane["id"] != str(parent_id) for plane in planes)
    assert upper["eave_elevation_m"] == pytest.approx(5.8)
    assert all("ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in plane["properties"]["gaps"] for plane in planes)
    assert all("ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" in plane["properties"]["gaps"] for plane in planes)
    shapes = {plane["id"]: Polygon([p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]])
              for plane in planes}
    assert shapes[upper["id"]].area/1e6 > 40.0
    if lower:
        assert sum(shapes[plane["id"]].area for plane in lower)/1e6 > 0.0
        assert max(shapes[upper["id"]].intersection(shapes[plane["id"]]).area for plane in lower) > 0
    assert all(box(0,0,10000.,20000.).covers(shape) for shape in shapes.values())
    assert calculations["architecture"]["roof_storey_surface_basis"] == geometry["roof_storey_surface_basis"]
    from app.services.calculators.roof_storey_surface_source import read_storey_roof_surface_basis

    assert read_storey_roof_surface_basis(geometry) == geometry["roof_storey_surface_basis"]
    (tmp_path/"snapshot.json").write_text(json.dumps(run["input_snapshot"], indent=2), encoding="utf-8")
    async with factory() as session:
        parent = await session.get(RoofPlane, parent_id)
        assert parent is not None and parent.properties == parent_properties
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    files = {}
    for code, name in (("A6","sections.pdf"), ("A7","roof.pdf"), ("FLR-PLAN-DXF","cad.zip")):
        created = await client.post(f"/api/v1/design-runs/{run['id']}/exports/{code}", headers=headers)
        assert created.status_code == 200, (code, created.text)
        downloaded = await client.get(f"/api/v1/exports/{created.json()['id']}/download", headers=headers)
        assert downloaded.status_code == 200, downloaded.text
        (tmp_path/name).write_bytes(downloaded.content)
        files[name] = downloaded.content
    verdict = verify_cad_package_truth(files["cad.zip"])
    assert verdict["verdict"] == "PASS", verdict["errors"]
    with ZipFile(BytesIO(files["cad.zip"])) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        assert {p["id"]: p["properties"]["solved_geometry"] for p in model["composition"]["roof"]["planes"]} == {
            p["id"]: p["properties"]["solved_geometry"] for p in planes}
        arch = ezdxf.read(StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
    rings = {data(row)["roof_plane_id"]: row for row in arch.modelspace()
             if {"cad_sheet_id=A-301","ROOF_PLANE"} <= markers(row)}
    assert rings.keys() == shapes.keys()
    from ezdxf.render.hatching import hatch_entity

    upper_cover = Polygon(list(rings[upper["id"]].get_points("xy")))
    lower_ids = {plane["id"] for plane in lower}
    lower_hatches = [row for row in arch.modelspace() if row.dxftype() == "HATCH"
                     and {"cad_sheet_id=A-301","ROOF_MATERIAL"} <= markers(row)
                     and data(row).get("roof_plane_id") in lower_ids]
    if lower:
        assert lower_hatches
    for hatch in lower_hatches:
        for first,last in hatch_entity(hatch,jiggle_origin=False):
            overlap = LineString([first.xy,last.xy]).intersection(upper_cover)
            assert overlap.length < .001, ("LOWER_ROOF_MATERIAL_VISIBLE_THROUGH_UPPER",data(hatch),overlap.length)
    sections = verify_section_pdf_cut_ink(files["sections.pdf"], arch, source.dxf_composition.section_lines)
    assert len(sections) == 2 and any(row["roof_paths"] > 1 for row in sections)
    with fitz.open(stream=files["roof.pdf"], filetype="pdf") as pdf:
        import re
        (scale_text,) = set(re.findall(r"SCALE 1:(\d+)", pdf[0].get_text()))
        scale_factor = 72/25.4/int(scale_text)
        boundaries = []
        for path in pdf[0].get_drawings():
            # The fitted portrait and landscape viewports have different ink
            # extents, so identify the full closed outline by its stroke.
            if abs((path.get("width") or 0)-.35*72/25.4) >= .002:
                continue
            items = path["items"]
            if len(items) == 1 and items[0][0] == "re":
                rectangle = items[0][1]
                points = [rectangle.tl,rectangle.tr,rectangle.br,rectangle.bl]
            elif (len(items) >= 3 and all(item[0] == "l" for item in items)
                  and all(abs(a[2]-b[1]) < .01 for a,b in zip(items,items[1:]+items[:1],strict=True))):
                points = [item[1] for item in items]
            else:
                continue
            boundaries.append((len(points),Polygon(points).area/scale_factor**2))
        assert len(boundaries) == len(planes)
        for plane in planes:
            expected_ring = plane["properties"]["solved_geometry"]["boundary_mm"]
            expected = Polygon([p[:2] for p in expected_ring])
            matches = [path for path in boundaries if path[0] == len(expected_ring)
                       and path[1] == pytest.approx(expected.area,rel=1e-5,abs=1.)]
            assert len(matches) == 1, (plane["plane_label"],len(matches))
            boundaries.remove(matches[0])
        assert not boundaries
        for page in pdf:
            spans = [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", []) for s in line["spans"]]
            assert all(page.rect.contains(fitz.Rect(s["bbox"])) for s in spans)
            collisions = [(s["text"], t["text"]) for s,t in combinations(spans,2)
                          if (fitz.Rect(s["bbox"]) & fitz.Rect(t["bbox"])).get_area() > .5]
            assert not collisions, collisions
    (tmp_path/"storey-roof-readback.json").write_text(json.dumps({
        "surfaces": geometry["roof_storey_surface_basis"]["surfaces"],
        "cad_truth": verdict["verdict"], "a6_sections": sections,
        "sha256": {name: sha256(content).hexdigest() for name, content in files.items()},
    }, indent=2), encoding="utf-8")


@pytest.mark.parametrize("member_checks",[False,True,"frame"],ids=["legacy","member_checks","frame"])
async def test_real_explicit_roof_input_survives_pdf_and_cad_downloads(request,tmp_path,member_checks):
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
        project_id, spec_id = uuid.UUID(project["id"]), uuid.UUID(brief["spec_id"])
        roof = (await session.execute(select(RoofPlane).where(RoofPlane.project_id==project_id,
            RoofPlane.source_spec_id==spec_id,RoofPlane.design_run_id.is_(None)))).scalar_one()
        floors = (await session.scalars(select(Floor).where(
            Floor.project_id==project_id, Floor.source_spec_id==spec_id
        ).order_by(Floor.floor_number))).all()
        assert len(floors) == 2
        upper = floors[-1]
        walls = (await session.scalars(select(WallSegment).where(
            WallSegment.project_id==project_id, WallSegment.floor_id==upper.id,
            WallSegment.source_spec_id==spec_id, WallSegment.is_exterior.is_(True)
        ))).all()
        assert upper.level_z_m is not None and len(walls) >= 4
        expected, = {upper.level_z_m+wall.height_m for wall in walls}
        assert roof.floor_id == upper.id
        basis = roof.properties["input_provenance"]["eave_elevation_mm"]
        assert basis["floor_id"] == str(upper.id)
        assert sorted(basis["wall_ids"]) == sorted(str(wall.id) for wall in walls)
        wall_top_mm = float(expected) * 1000
        solved = roof.properties["solved_geometry"]
        eave_mm = solved["eave_elevation_mm"]
        assert basis["wall_top_mm"] == pytest.approx(wall_top_mm, abs=.001)
        assert float(roof.eave_elevation_m) * 1000 == pytest.approx(eave_mm, abs=.501)
        assert eave_mm < wall_top_mm
        assert eave_mm + basis["roof_rise_from_eave_to_wall_mm"] == pytest.approx(wall_top_mm, abs=.001)
        wall_prisms = union_all([
            LineString([(float(wall.start_x_m) * 1000, float(wall.start_y_m) * 1000),
                        (float(wall.end_x_m) * 1000, float(wall.end_y_m) * 1000)])
            .buffer(float(wall.thickness_m) * 500, cap_style="flat")
            for wall in walls
        ])
        contact = []
        for face in solved["faces"]:
            ring = face["vertices_mm"]
            overlap = Polygon([point[:2] for point in ring]).intersection(wall_prisms)
            nx, ny, nz = face["normal"]
            ox, oy, oz = ring[0]
            contact.extend(oz - (nx * (x - ox) + ny * (y - oy)) / nz
                           for x, y in get_coordinates(overlap))
        assert contact and min(contact) == pytest.approx(wall_top_mm, abs=.001)
        assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in roof.properties["gaps"]
        assert "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT" in roof.properties["gaps"]
        project_row, spec_row = await session.get(Project, project_id), await session.get(ProjectSpec, spec_id)
        assert project_row is not None and spec_row is not None
        original_solved = deepcopy(roof.properties["solved_geometry"])
        wall = walls[0]
        original_height = wall.height_m
        wall.height_m += Decimal("0.01")
        await session.flush()
        await _ensure_roof_plane(session, project_row, spec_row, 2, None, top_floor=upper)
        assert roof.floor_id is None
        assert "ROOF_EAVE_HOST_DATUM_NEEDS_ENGINEER_INPUT" in roof.properties["gaps"]
        wall.height_m = original_height
        await session.flush()
        await _ensure_roof_plane(session, project_row, spec_row, 2, None, top_floor=upper)
        assert roof.floor_id == upper.id and roof.properties["solved_geometry"] == original_solved
        assert "ROOF_EAVE_HOST_DATUM_NEEDS_ENGINEER_INPUT" not in roof.properties["gaps"]
        plane = {"id":str(roof.id),"properties":deepcopy(roof.properties)}
        layout = explicit_plan_layout(plane)
        roof.properties = {**deepcopy(roof.properties),"drainage_layout":deepcopy(layout)}
        await _ensure_roof_plane(session, project_row, spec_row, 2, None, top_floor=upper)
        assert roof.properties == {**plane["properties"], "drainage_layout":layout}
        if member_checks:
            from app.models.geometry_runtime import StructuralColumn
            from app.services.generators.roof_structure_model import (
                validate_roof_structure_layout,
            )

            from tests.unit.test_phase28i_roof_member_calculations import (
                declared_source,
            )

            columns = list((await session.scalars(select(StructuralColumn).where(
                StructuralColumn.project_id==project_id,StructuralColumn.floor_id==floors[0].id
            ).order_by(StructuralColumn.id))).all())
            pairs = [(a,b) for a,b in combinations(columns,2) if a.height_m == b.height_m]
            first,last = min(pairs,key=lambda pair: math.dist(
                (float(pair[0].x_m),float(pair[0].y_m)),(float(pair[1].x_m),float(pair[1].y_m))))
            column_source = [first,last]
            raw,_ = declared_source()
            props = deepcopy(roof.properties)
            for key in ("structure_layout","structure_bearings","member_calculations"):
                props[key] = deepcopy(raw["properties"][key])
                props[key]["roof_plane_id"] = str(roof.id)
            members = props["structure_layout"]
            members["roof_geometry_sha256"] = props["solved_geometry"]["geometry_sha256"]
            members["source_ref"]["source_id"] = str(roof.id)
            member, = members["members"]
            member["axis_mm"] = [[float(column.x_m)*1000,float(column.y_m)*1000,
                float(floors[0].level_z_m+column.height_m)*1000+100.] for column in column_source]
            declared_plane = {"id":str(roof.id),"vertices":[p[:2] for p in props["solved_geometry"]["boundary_mm"]],
                              "properties":props}
            member_layout = validate_roof_structure_layout(declared_plane)
            props["structure_bearings"]["structure_layout_sha256"] = member_layout.layout_sha256
            for seat,column in zip(props["structure_bearings"]["bearings"],column_source,strict=True):
                seat["column_id"] = str(column.id)
            calculation_source = props["member_calculations"]
            calculation_source["structure_layout_sha256"] = member_layout.layout_sha256
            calculation_source["bearing_source_sha256"] = sha256(json.dumps(
                props["structure_bearings"],sort_keys=True,separators=(",",":")).encode()).hexdigest()
            if member_checks == "frame":
                from tests.unit.test_phase28i_roof_frame_analysis import source as frame_source

                frame_plane, _ = frame_source()
                frame = deepcopy(frame_plane["properties"]["frame_analysis"])
                frame.update(roof_plane_id=str(roof.id),
                    structure_layout_sha256=member_layout.layout_sha256,
                    bearing_source_sha256=calculation_source["bearing_source_sha256"])
                frame["load_combinations"]["strength"] = {"D": 2.}
                delta_x = member["axis_mm"][1][0]-member["axis_mm"][0][0]
                delta_y = member["axis_mm"][1][1]-member["axis_mm"][0][1]
                assert delta_x == 0. or delta_y == 0., "ANALYTIC_API_SUPPORT_REQUIRES_CARDINAL_ACTUAL_PAIR"
                restraints = frame["supports"][0]["restraints"]
                restraints["RX"], restraints["RY"] = delta_y == 0., delta_x == 0.
                frame["members"][0]["material"] = member["material"]
                props["frame_analysis"] = frame
            roof.properties = props
            expected_member_span = math.dist(*member["axis_mm"])/1000
        await session.commit()
    run,calculations,_boq = await _run_design(client,headers,project["id"],brief["spec_id"])
    geometry = run["input_snapshot"]["architecture_geometry"]
    frozen, = geometry["ancillary_geometry"]["roof_planes"]
    assert frozen["id"] == plane["id"] and frozen["properties"]["drainage_layout"] == layout
    assert frozen["floor_id"] == str(upper.id)
    assert frozen["properties"]["input_provenance"]["eave_elevation_mm"] == basis
    assert frozen["properties"]["solved_geometry"] == plane["properties"]["solved_geometry"]
    coverage = frozen["properties"].get("coverage_basis")
    assert coverage is not None, "FROZEN_ROOF_MISSING_STOREY_COVERAGE"
    assert coverage["scope"] == "architectural_coverage_not_roof_surface_or_bearing"
    assert coverage["roof_plane_id"] == plane["id"]
    roof_zones = coverage["zones"]
    assert [row["floor_number"] for row in roof_zones] == [2, 1]
    gross_regions = {}
    for floor in geometry["floors"]:
        identity = floor["id"]
        rings = [
            [(r["x_m"]*1000, r["y_m"]*1000) for r in sorted(
                (r for r in geometry["boundaries"] if r["room_id"] == room["id"]),
                key=lambda r: r["vertex_order"])]
            for room in geometry["rooms"] if room["floor_id"] == identity
        ]
        strips = [LineString([(w[k+"_x_m"]*1000, w[k+"_y_m"]*1000) for k in ("start", "end")])
                  .buffer(w["thickness_m"]*500, cap_style=2)
                  for w in geometry["walls"] if w["floor_id"] == identity]
        landings = [Polygon(landing["vertices_mm"])
                    for shaft in geometry["ancillary_geometry"]["stair_shafts"]
                    for landing in shaft["properties"]["stair_geometry"]["landings"]
                    if landing["level_mm"] == pytest.approx(floor["level_z_m"]*1000)]
        shaft_boxes = [box(shaft["x_m"]*1000, shaft["y_m"]*1000,
                           (shaft["x_m"]+shaft["width_m"])*1000, (shaft["y_m"]+shaft["length_m"])*1000)
                       for shaft in geometry["ancillary_geometry"]["stair_shafts"]
                       if shaft["bottom_floor_number"] <= floor["floor_number"] <= shaft["top_floor_number"]]
        gross_regions[identity] = union_all([*(Polygon(r) for r in rings), *strips, *landings, *shaft_boxes], grid_size=.001)
    higher = Polygon()
    for zone in roof_zones:
        ring_shapes = [Polygon(row["exterior_mm"], row["holes_mm"]) for row in zone["regions"]]
        actual_zone = union_all(ring_shapes)
        gross = gross_regions[zone["floor_id"]]
        expected_zone = gross.difference(higher, grid_size=.001)
        assert (zone["floor_number"] != 2 or actual_zone.area > 0) and actual_zone.symmetric_difference(expected_zone).area <= 1e-4
        assert zone["area_m2"] == pytest.approx(actual_zone.area/1e6, abs=1e-9)
        assert actual_zone.intersection(higher).area <= 1e-4
        higher = union_all([higher, gross], grid_size=.001)
    corrupt = deepcopy(geometry)
    broken = corrupt["ancillary_geometry"]["roof_planes"][0]["properties"]["coverage_basis"]
    broken["zones"][0]["regions"][0]["exterior_mm"][0][0] += 1.
    body = {key:value for key,value in broken.items() if key != "coverage_sha256"}
    broken["coverage_sha256"] = sha256(json.dumps(body,sort_keys=True,separators=(",", ":")).encode()).hexdigest()
    with pytest.raises(ValueError, match="frozen coverage differs from storey geometry"):
        validate_roof_storey_coverage(corrupt)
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
    for code,name in (("A7","roof.pdf"),("A6","sections.pdf"),("FLR-PLAN-DXF","cad.zip")):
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
            plotted, = meta["source_data_contract"].get("storey_coverage", [])
            assert plotted["coverage_sha256"] == coverage["coverage_sha256"]
            assert plotted["scope"] == coverage["scope"]
            assert plotted["floor_ids"] == [zone["floor_id"] for zone in roof_zones]
        if code=="A6":
            assert meta["source_status"]=="needs_engineer_input"
            assert [row["layout_name"] for row in meta["canonical_sections"]]==[
                f"SECTION-{section.section_id}" for section in source.dxf_composition.section_lines]
        responses[code]={"id":export["id"],"audit_tag":meta["audit_tag"],
                         "source_data_contract":meta.get("source_data_contract")}
        downloaded = await client.get(f"/api/v1/exports/{export['id']}/download",headers=headers)
        assert downloaded.status_code==200,downloaded.text
        files[name] = downloaded.content
        (tmp_path/name).write_bytes(downloaded.content)
    (tmp_path/"exports.json").write_text(json.dumps(responses,indent=2),encoding="utf-8")
    readback = verify_pdf_drainage(files["roof.pdf"],source_plane)
    with fitz.open(stream=files["roof.pdf"],filetype="pdf") as document:
        plotted = responses["A7"]["source_data_contract"]["storey_coverage"][0]
        page = document[plotted["page"]-1]
        assert "ROOF COVERAGE BY STOREY" in page.get_text()
        assert f"SCALE 1:{plotted['scale']}" in page.get_text()
        assert "NOT SOLVED ROOF SURFACES" in page.get_text()
        stroke = .25*72/25.4
        rings = [ring for zone in roof_zones for region in zone["regions"]
                 for ring in [region["exterior_mm"], *region["holes_mm"]]]
        segments = []
        for shape in page.get_drawings():
            if shape["type"] != "fs" or abs(shape["width"]-stroke) > 1e-3:
                continue
            segments.extend((entry[1],entry[2]) for entry in shape["items"] if entry[0] == "l")
        expected_segments = [(a,b) for ring in rings for a,b in zip(ring, ring[1:]+ring[:1], strict=True)]
        assert len(segments) == len(expected_segments)
        factor = 72/25.4/plotted["scale"]
        (first, _), (a, _) = segments[0], expected_segments[0]
        origin_x, origin_y = first.x-a[0]*factor, first.y+a[1]*factor
        for (u,v), (a,b) in zip(segments,expected_segments,strict=True):
            for point,(x,y) in ((u,a),(v,b)):
                assert (point.x,point.y) == pytest.approx((origin_x+x*factor,origin_y-y*factor),abs=.005)
        bar_y_mm = 69.0 if page.rect.height > page.rect.width else 25.0
        bar_y = page.rect.height - bar_y_mm * 72 / 25.4
        bars = [(a,b) for path in page.get_drawings() if path["type"] == "s"
                for kind,a,b,*_ in path["items"] if kind == "l"
                and abs(a.y-bar_y) < .05 and abs(b.y-bar_y) < .05
                and abs(b.x-a.x) > 5.0]
        (left,right), = bars
        assert right.x-left.x == pytest.approx(5000*factor, abs=.005)
        spans = [fitz.Rect(span["bbox"]) for block in page.get_text("dict")["blocks"]
                 for line in block.get("lines",[]) for span in line["spans"] if span["text"].strip()]
        assert all(page.rect.contains(span) for span in spans)
        assert all((a&b).get_area() <= .5 for a,b in combinations(spans,2))
        readback["storey_coverage_scale"] = plotted["scale"]
        readback["storey_coverage_rings"] = len(rings)
    truth = verify_cad_package_truth(files["cad.zip"])
    assert truth["verdict"]=="PASS",truth["errors"]
    with ZipFile(BytesIO(files["cad.zip"])) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert (manifest["project_id"],manifest["spec_id"],manifest["design_run_id"]) == (
            project["id"],brief["spec_id"],run["id"])
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered, = model["composition"]["roof"]["planes"]
        assert delivered["floor_id"] == str(upper.id)
        expected_properties = deepcopy(source_plane["properties"])
        if member_checks:
            report = delivered["properties"]["member_calculation_report"]
            entry, = report["members"]
            assert report["whole_roof_approval"] is False
            assert entry["span_m"] == pytest.approx(expected_member_span)
            assert entry["design_moment_knm"] == pytest.approx(4*expected_member_span**2/8)
            assert entry["design_shear_kn"] == pytest.approx(4*expected_member_span/2)
            assert entry["service_deflection_m"] == pytest.approx(
                5*2*expected_member_span**4/(384*10000*1000*(.1*.2**3/12)))
            assert entry["checks"]["bending"] == ("PASS" if 4*expected_member_span**2/8 <= 16/3 else "FAIL")
            assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in delivered["properties"]["gaps"]
            expected_properties["member_calculation_report"] = report
        if member_checks == "frame":
            frame_report = delivered["properties"]["frame_analysis_report"]
            entry, = frame_report["members"]
            assert entry["span_m"] == pytest.approx(expected_member_span)
            demand = entry["combinations"]["strength"]
            assert max(map(abs,demand["moment_z_knm"])) == pytest.approx(4*expected_member_span**2/8)
            assert max(map(abs,demand["shear_y_kn"])) == pytest.approx(4*expected_member_span/2)
            assert entry["combinations"]["D"]["midspan_local_displacement_m"][1] == pytest.approx(
                -5*2*expected_member_span**4/(384*10000*1000*(.1*.2**3/12)))
            assert entry["section_depth_global"] == pytest.approx([0.,0.,1.], abs=1e-12)
            assert frame_report["capacity_approval"] is False and frame_report["whole_roof_approval"] is False
            for node in frame_report["nodes"]:
                assert node["reactions"]["strength"][2] == pytest.approx(4*expected_member_span/2)
                assert node["reactions"]["uplift"][2] == pytest.approx(-3*expected_member_span/2)
            expected_properties["frame_analysis_report"] = frame_report
        assert delivered["properties"]==expected_properties
        assert delivered["properties"]["coverage_basis"] == coverage
        assert delivered["id"]==plane["id"]
        architecture = ezdxf.read(StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
        contract = json.loads(archive.read(manifest["cad_package_contract"]["proofs"]["package_contract"]))
        bearing = contract["coordinate_system"]["building_rotation_deg"]
        angle = math.radians(-bearing)
        outlines = {}
        for entity in architecture.modelspace().query("LWPOLYLINE"):
            if not entity.has_xdata("SCAFFOLD"):
                continue
            tags = [str(tag.value) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000]
            if "ROOF_COVERAGE_OUTLINE" not in tags:
                continue
            values = dict(tag.split("=", 1) for tag in tags if "=" in tag)
            assert values["cad_sheet_id"] == "A-301" and entity.closed
            assert values["coordinate_frame"] == "WCS" and float(values["wcs_rotation_deg"]) == bearing
            assert values["coverage_sha256"] == coverage["coverage_sha256"]
            key = (values["floor_id"], int(values["part_index"]), int(values["ring_index"]))
            assert key not in outlines and not entity.has_arc
            outlines[key] = list(entity.get_points("xy"))
        expected_rings = {(zone["floor_id"], i, j): ring
            for zone in roof_zones for i, part in enumerate(zone["regions"])
            for j, ring in enumerate([part["exterior_mm"], *part["holes_mm"]])}
        assert outlines.keys() == expected_rings.keys()
        for key, expected_ring in expected_rings.items():
            assert len(outlines[key]) == len(expected_ring)
            for (x,y), (ex,ey) in zip(outlines[key], expected_ring, strict=True):
                assert (x,y) == pytest.approx((
                    ex*math.cos(angle)-ey*math.sin(angle), ex*math.sin(angle)+ey*math.cos(angle),
                ), abs=1e-6)
        viewport, = [row for row in architecture.layout("A-301").query("VIEWPORT") if int(row.dxf.id) > 1]
        plan_scale = viewport.dxf.view_height / viewport.dxf.height
        assert plan_scale == pytest.approx(150., abs=1e-9)
        roof_rows = [row for row in architecture.modelspace()
                     if data(row).get("cad_sheet_id") == "A-301" and data(row).get("roof_plane_id") == plane["id"]]
        roof_ring, = [row for row in roof_rows if row.dxftype() == "LWPOLYLINE" and "ROOF_PLANE" in markers(row)]
        roof_polygon = Polygon(list(roof_ring.get_points("xy")))
        dims = [row for row in roof_rows if "ROOF_DIMENSION" in markers(row)]
        labels = [row for row in dims if row.dxftype() == "TEXT"]
        strokes = [LineString([row.dxf.start.xy,row.dxf.end.xy]) for row in dims if row.dxftype() == "LINE"]
        width,depth = source_plane["properties"]["solved_geometry"]["plan_dimensions_mm"]
        assert sorted(row.dxf.text for row in labels) == sorted((f"{width/1000:.2f} m",f"{depth/1000:.2f} m"))
        assert len(strokes) == 6 and all(any(stroke.length == pytest.approx(value, abs=1e-6)
                                            for stroke in strokes) for value in (width,depth))
        numeric_clearance = {}
        for row in labels:
            bounds = bbox.extents([row],fast=False)
            ink = box(bounds.extmin.x,bounds.extmin.y,bounds.extmax.x,bounds.extmax.y)
            clearance = min(ink.distance(stroke) for stroke in strokes)/plan_scale
            assert clearance >= .95 and not ink.intersects(roof_polygon), (
                "A301_FINAL_DIMENSION_INK_COLLISION", row.dxf.text, clearance)
            numeric_clearance[row.dxf.text] = clearance
    sections = verify_section_pdf_cut_ink(files["sections.pdf"], architecture, source.dxf_composition.section_lines)
    assert all(row["levels"] == 2 and row["roof_paths"] > 0 and row["structural_outlines"] > 0
               for row in sections), sections
    (tmp_path/"readback.json").write_text(json.dumps({"scope":"REAL_API_OWNED_INPUT_NOT_PURE_UI_OR_HYDRAULIC_APPROVAL",
        "project_id":project["id"],"run_id":run["id"],"pdf":readback,"cad_truth":truth["verdict"],
        "sections":sections,
        "a301_dimension_clearance_paper_mm":numeric_clearance,
        "sha256":{key:sha256(value).hexdigest() for key,value in files.items()}},indent=2),encoding="utf-8")
