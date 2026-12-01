"""Actual exposed recessed facade cannot disappear from renderer and reader together."""
from copy import deepcopy
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import uuid
from zipfile import ZipFile

import ezdxf
from ezdxf import bbox
import pytest
from shapely.geometry import LineString

from app.services.generators.architectural_plan_geometry import elevation_facades
from app.services.generators.base import DXFFloorInput, DXFRoofInput, GeneratorInput
from app.services.generators.cad_truth_gate import _verify_elevation_opening_projection
from app.services.generators.dxf_section_elevation_views import draw_elevation_views
from app.services.generators.elevation_generator import ElevationGenerator


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_actual_source_replay_20261105.zip"
WALL = "07007164-3370-4680-afaa-ace28506885b"
OPENING = "78afdc82-8eb4-431c-abb8-f0fa4370c6d6"


@pytest.fixture(scope="module")
def actual():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "a073948d54147bca351994786ff71a3d756701d257e9ec5da0dbbbe39010090b"
    with ZipFile(io.BytesIO(raw)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    model_bytes = bundle[manifest["drawing_set"]["proofs"]["model"]]
    assert sha256(model_bytes).hexdigest() == manifest["drawing_set"]["proof_hashes"]["model"]
    composition = json.loads(model_bytes)["composition"]
    # Independent physical sight ray at z=1000, below the selected window sill.
    hits = []
    for floor in composition["floors"]:
        for wall in floor["wall_segments"]:
            if not floor["level_z_mm"] < 1000 < floor["level_z_mm"]+wall["height_mm"]:
                continue
            strip = LineString([(wall["start_x_mm"], wall["start_y_mm"]),
                                (wall["end_x_mm"], wall["end_y_mm"])])
            solid = strip.buffer(wall["thickness_mm"]/2, cap_style=2)
            hit = solid.intersection(LineString([(20000, 14500), (-20000, 14500)]))
            if not hit.is_empty:
                hits.append((hit.bounds[2], str(wall["id"])))
    assert max(hits)[1] == WALL, hits
    opening, = [o for f in composition["floors"] for o in f["openings"] if str(o["id"]) == OPENING]
    assert opening["host_wall_segment_id"] == WALL
    assert (opening["width_mm"], opening["height_mm"], opening["sill_height_mm"]) == (600, 600, 1500)
    return manifest, bundle, composition


def tags(entity):
    return {str(t.value).split("=", 1)[0]: str(t.value).split("=", 1)[1]
            for t in entity.get_xdata("SCAFFOLD") if t.code == 1000 and "=" in str(t.value)} if entity.has_xdata("SCAFFOLD") else {}


def translated_architecture(composition, delta):
    """Rigidly move the complete frozen floor/stair context,not walls alone."""
    result = deepcopy(composition)
    dx, dy = delta

    def points(values):
        return [[p[0]+dx, p[1]+dy, *p[2:]] for p in values]

    def surfaces(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"vertices_mm", "nosing_mm", "outer_rail_centreline_mm", "travel_path_mm", "upper_void_vertices_mm"}:
                    value[key] = points(child)
                else:
                    surfaces(child)
        elif isinstance(value, list):
            for child in value:
                surfaces(child)

    for floor in result["floors"]:
        floor["footprint"] = points(floor["footprint"])
        for room in floor["rooms"]:
            room["boundary_vertices"] = points(room["boundary_vertices"])
            room["x"] += dx/1000
            room["y"] += dy/1000
        for wall in floor["wall_segments"]:
            for key in ("start_x_mm", "end_x_mm"):
                wall[key] += dx
            for key in ("start_y_mm", "end_y_mm"):
                wall[key] += dy
    hashes = {}
    for shaft in result["stair_shafts"]:
        shaft["x_mm"] += dx
        shaft["y_mm"] += dy
        geometry = shaft["properties"]["stair_geometry"]
        old_hash = geometry["geometry_sha256"]
        surfaces(geometry)
        geometry["reservation_mm"]["x"] += dx
        geometry["reservation_mm"]["y"] += dy
        geometry["geometry_sha256"] = sha256(json.dumps({k: v for k, v in geometry.items() if k != "geometry_sha256"},
            sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        if dx == dy == 0:
            assert geometry["geometry_sha256"] == old_hash
        hashes[shaft["id"]] = geometry["geometry_sha256"]
    for floor in result["floors"]:
        for opening in floor["openings"]:
            metadata = opening.get("properties", {}).get("stair_access")
            if metadata:
                metadata["stair_geometry_sha256"] = hashes[metadata["stair_shaft_id"]]
    return result


def test_actual_exposed_recessed_source_is_in_east_selection(actual):
    floors = [DXFFloorInput.from_dict(f) for f in actual[2]["floors"]]
    east, = [face for face in elevation_facades(floors) if face.direction == "EAST"]
    assert WALL in {str(w["id"]) for _, w in east.walls}


@pytest.mark.parametrize("delta", [(0., 0.), (100000., -50000.)])
def test_actual_cad_retains_exposed_wall_and_its_true_window(actual, delta):
    composition = translated_architecture(actual[2], delta)
    floors = [DXFFloorInput.from_dict(f) for f in composition["floors"]]
    before = deepcopy(floors)
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    draw_elevation_views(document.modelspace(), floors, None, offset_x=0, offset_y=0,
        audit_tag="ACTUAL_SOURCE_VISIBILITY_REPLAY", stair_shafts=composition["stair_shafts"])
    assert floors == before
    rows = [e for e in document.modelspace() if tags(e).get("direction") == "EAST"]
    wall, = [e for e in rows if tags(e).get("wall_id") == WALL and
             any(t.value == "ELEVATION_WALL" for t in e.get_xdata("SCAFFOLD"))]
    opening, = [e for e in rows if tags(e).get("opening_id") == OPENING and
                any(t.value == "ELEVATION_OPENING" for t in e.get_xdata("SCAFFOLD"))]
    wp, op = list(wall.get_points("xy")), list(opening.get_points("xy"))
    assert max(p[0] for p in wp)-min(p[0] for p in wp) == pytest.approx(2200)
    assert max(p[1] for p in wp)-min(p[1] for p in wp) == pytest.approx(2800)
    assert max(p[0] for p in op)-min(p[0] for p in op) == pytest.approx(600)
    assert max(p[1] for p in op)-min(p[1] for p in op) == pytest.approx(600)
    assert min(p[1] for p in op)-min(p[1] for p in wp) == pytest.approx(1500)


def test_actual_saved_omitted_facade_fails_independent_truth_readback(actual):
    manifest, bundle, composition = actual
    name = "A-ARCH.dxf"
    file_row, = [f for f in manifest["cad_package_contract"]["discipline_files"] if f["file_name"] == name]
    assert sha256(bundle[name]).hexdigest() == file_row["sha256"]
    document = ezdxf.read(io.StringIO(bundle[name].decode()))
    checks, errors = [], []
    _verify_elevation_opening_projection(document=document, file_name=name,
        composition=composition, tolerance_mm=.01, checks=checks, errors=errors)
    assert any("EAST" in error and WALL in error for error in errors), errors


@pytest.mark.asyncio
async def test_actual_pdf_retains_same_exposed_window_source(actual):
    raw = FIXTURE.with_name("phase28i_actual_complete_power_source_20261029.json").read_bytes()
    assert sha256(raw).hexdigest() == "cc5026434bdf196713df1465374cbf3d735aa74de151d3fffa4dd0bc21ab2a2d"
    source = GeneratorInput.from_dict(json.loads(raw))
    before = deepcopy(source.dxf_composition)
    result = await ElevationGenerator().generate(source)
    assert source.dxf_composition == before
    east, = [p for p in result.metadata["pages"] if p["direction"] == "EAST"]
    row, = [r for r in east["opening_inventory"] if r["opening_id"] == OPENING]
    assert row["host_wall_id"] == WALL


@pytest.mark.parametrize("mutation", [None, "missing_wall", "missing_window", "shift_wall", "duplicate_wall",
                                      "hidden_wall", "white_wall", "nonplot_wall", "transparent_wall", "viewport_freeze"])
def test_actual_regenerated_visible_contours_have_independent_reader_proof(actual, mutation):
    composition = deepcopy(actual[2])
    floors = [DXFFloorInput.from_dict(f) for f in composition["floors"]]
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    draw_elevation_views(document.modelspace(), floors, DXFRoofInput.from_dict(composition["roof"]), offset_x=0, offset_y=0,
                         audit_tag="ACTUAL_SOURCE_REGENERATED_NOT_API", stair_shafts=composition["stair_shafts"])
    extent = bbox.extents(document.modelspace().query("LWPOLYLINE"), fast=False)
    layout = document.layouts.new("A-401")
    viewport = layout.add_viewport(center=(200, 150), size=(360, 200),
        view_center_point=((extent.extmin.x+extent.extmax.x)/2, (extent.extmin.y+extent.extmax.y)/2),
        view_height=max(extent.size.y, extent.size.x*200/360)+2000,
        dxfattribs={"status": 2})
    viewport.dxf.id = 2
    for name in {str(e.dxf.layer) for e in document.modelspace()}:
        if name not in document.layers:
            document.layers.new(name)
    for entity in document.modelspace():
        if entity.has_xdata("SCAFFOLD"):
            entity.set_xdata("SCAFFOLD", [*entity.get_xdata("SCAFFOLD"), (1000, "cad_sheet_id=A-401")])
    target, = [e for e in document.modelspace() if tags(e).get("direction") == "EAST"
               and tags(e).get("wall_id") == WALL
               and any(t.value == ("ELEVATION_OPENING" if mutation == "missing_window" else "ELEVATION_WALL")
                       for t in e.get_xdata("SCAFFOLD"))]
    if mutation in {"missing_wall", "missing_window"}:
        document.modelspace().delete_entity(target)
    elif mutation == "shift_wall":
        target.translate(50, 0, 0)
    elif mutation == "duplicate_wall":
        document.modelspace().add_entity(target.copy())
    elif mutation == "hidden_wall":
        target.dxf.invisible = 1
    elif mutation == "white_wall":
        target.dxf.true_color = 0xFFFFFF
    elif mutation == "nonplot_wall":
        document.layers.get(target.dxf.layer).dxf.plot = 0
    elif mutation == "transparent_wall":
        target.transparency = 1.
    elif mutation == "viewport_freeze":
        viewport.frozen_layers = [target.dxf.layer]
    checks, errors = [], []
    _verify_elevation_opening_projection(document=document, file_name="ACTUAL-SOURCE.dxf",
        composition=composition, tolerance_mm=.01, checks=checks, errors=errors)
    projection = [c for c in checks if ":elevation_opening_projection:" in c["check"]]
    assert len(projection) == 4
    if mutation is None:
        assert all(c["pass"] for c in projection), errors
        assert all(c["pass"] for c in checks if ":elevation_joinery:" in c["check"]), errors
    else:
        assert any(not c["pass"] for c in projection), (mutation, errors)
        assert any(WALL in error or OPENING in error for error in errors), errors


@pytest.mark.parametrize("rotation,direction", [(0, "SOUTH"), (90, "EAST"), (180, "NORTH"), (270, "WEST")])
@pytest.mark.parametrize("fully_hidden", [False, True])
def test_partial_depth_occlusion_preserves_only_the_actual_visible_wall(rotation, direction, fully_hidden):
    """Constructed UNIT geometry control, not an actual house/native acceptance."""
    angle = math.radians(rotation)
    def point(x, y):
        return (round(x*math.cos(angle)-y*math.sin(angle), 8),
                round(x*math.sin(angle)+y*math.cos(angle), 8))
    walls = []
    for identity, length, depth in (("near", 4000 if fully_hidden else 2000, 0), ("far", 4000, 1000)):
        a, b = point(0, depth), point(length, depth)
        walls.append({"id": identity, "start_x_mm": a[0], "start_y_mm": a[1],
                      "end_x_mm": b[0], "end_y_mm": b[1], "thickness_mm": 150,
                      "height_mm": 3000, "is_exterior": True, "status": "preliminary"})
    floor = DXFFloorInput(floor_id=uuid.UUID(int=1), floor_number=1, level_z_mm=0,
        footprint=[point(0, 0), point(4000, 0), point(4000, 1000), point(0, 1000)],
        rooms=[], wall_segments=walls, openings=[], slab_thickness_mm=150)
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    draw_elevation_views(document.modelspace(), [floor], None, offset_x=0, offset_y=0,
                         audit_tag="UNIT_SOURCE_DEPTH_CONTROL")
    rows = [e for e in document.modelspace() if tags(e).get("direction") == direction and
            tags(e).get("wall_id") == "far"]
    if fully_hidden:
        assert rows == []
    else:
        row, = rows
        points = list(row.get_points("xy"))
        assert max(x for x, _ in points)-min(x for x, _ in points) == pytest.approx(2000)
        assert max(z for _, z in points)-min(z for _, z in points) == pytest.approx(3000)
