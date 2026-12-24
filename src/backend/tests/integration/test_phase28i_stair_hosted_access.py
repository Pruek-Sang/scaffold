"""Actual API/DB source and reopened CAD must contain a real stair passage."""
from dataclasses import asdict
import json
from pathlib import Path
import uuid

import ezdxf
import pytest
from shapely.geometry import LineString, Polygon
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.exports import ExportService, _build_generator_input
from app.services.generators.architectural_plan_geometry import opening_endpoints
from tests.helpers.report_architectural_cad import render_architectural_probe
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]


@pytest.mark.parametrize("floor_number", [1, 2])
async def test_actual_api_stair_passage_has_real_host_and_clear_saved_ink(request, tmp_path: Path, floor_number):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I actual hosted stair passage floor {floor_number}")
    (tmp_path/"owned-project.json").write_text(json.dumps({"project_id": project["id"],
        "scope": "LOCAL_REAL_API_SOURCE_HOSTED_STAIR_ACCESS_NOT_CLOUD"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    composition = source.dxf_composition
    assert composition is not None
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    (tmp_path/"source-input.json").write_text(original, encoding="utf-8")
    floor = next(row for row in composition.floors if row.floor_number == floor_number)
    shafts = [row for row in composition.stair_sources if floor_number in (
        row["bottom_floor_number"], row["top_floor_number"])]
    assert len(shafts) == 1
    shaft = shafts[0]
    geometry = shaft["properties"]["stair_geometry"]
    landing, = [row for row in geometry["landings"] if row["role"] == "floor_access"
        and row["level_mm"] == floor.level_z_mm]
    passages = [row for row in floor.openings if (row.get("properties") or {}).get("stair_access")]
    assert len(passages) == 1, f"R16-STAIR_HOSTED_ACCESS_MISSING floor={floor_number}: {passages}"
    passage = passages[0]
    assert passage["opening_type"] == "opening" and not passage.get("connects_to_room_id")
    assert not passage.get("swing_direction") and not passage.get("swing_side")
    record = passage["properties"]["stair_access"]
    assert record["schema"] == "scaffold.stair_access_opening/1"
    assert (record["stair_shaft_id"], record["landing_id"], record["served_floor_id"], record["stair_geometry_sha256"]) == (
        str(shaft["id"]), landing["id"], str(floor.floor_id), geometry["geometry_sha256"])
    host = next(wall for wall in floor.wall_segments if str(wall["id"]) == str(passage["host_wall_segment_id"]))
    room = next(room for room in floor.rooms if str(room["id"]) == str(passage["room_id"]))
    assert room["room_type"] not in {"bedroom", "bathroom", "master_bedroom", "toilet", "wc", "restroom"}
    assert passage["height_mm"] == host["height_mm"] and passage["sill_height_mm"] == 0
    assert passage["width_mm"] >= geometry["profile"]["clear_width_mm"]
    first, second = opening_endpoints(host, passage)
    aperture = LineString([first, second])
    boundary = Polygon([point[:2] for point in landing["vertices_mm"]]).boundary
    assert aperture.intersection(boundary).length == pytest.approx(passage["width_mm"], abs=.01)
    assert aperture.intersection(Polygon(room["boundary_vertices"]).boundary).length == pytest.approx(passage["width_mm"], abs=.01)
    _document, _dimensions = render_architectural_probe(floor, tmp_path)
    document = ezdxf.readfile(tmp_path/f"partial-architecture-floor-{floor_number}.dxf")
    center = aperture.interpolate(.5, normalized=True)
    dx, dy = second[0]-first[0], second[1]-first[1]
    length = aperture.length
    half = float(host["thickness_mm"])/2+10
    crossing = LineString([(center.x-dy/length*half, center.y+dx/length*half),
        (center.x+dy/length*half, center.y-dx/length*half)])
    blocked = []
    for entity in document.modelspace():
        if str(entity.dxf.layer) not in {"A-WALL", "A-DOOR", "A-WIND"}:
            continue
        primitives = entity.virtual_entities() if entity.dxftype() == "INSERT" else [entity]
        for part in primitives:
            if part.dxftype() != "LINE":
                continue
            line = LineString([(part.dxf.start.x, part.dxf.start.y), (part.dxf.end.x, part.dxf.end.y)])
            if not line.intersection(crossing).is_empty:
                blocked.append((entity.dxf.handle, str(entity.dxf.layer)))
    assert blocked == [], f"R16-STAIR_PASSAGE_INK_BLOCKS_CLEAR_APERTURE: {blocked}"
    assert json.dumps(asdict(source), sort_keys=True, default=str) == original
