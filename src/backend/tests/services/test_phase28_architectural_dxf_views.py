"""Phase 28 source-driven section and elevation DXF acceptance tests."""

from __future__ import annotations

import hashlib
import io
import json
import math
import runpy
import uuid
import zipfile
from copy import deepcopy
from pathlib import Path

import ezdxf
import fitz
import pytest
from reportlab.lib.units import mm

from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFloorInput,
    DXFFootingInput,
    DXFRoofInput,
    DXFSectionLineInput,
    DXFSiteBoundaryInput,
    GeneratorInput,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    build_drawing_set_model,
)
from app.services.generators.dxf_generator import DXFGenerator, OpeningContributor
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.calculators.roof_geometry import solve_rectangular_roof
from app.services.generators.dxf_architectural_views import draw_reflected_ceiling_view, draw_roof_plan_view
from app.services.generators.geometry_loader import GeometryData, RoofPlane
from app.services.generators.roof_plan_generator import RoofPlanGenerator


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure generator tests independent from database role seeding."""


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("reverse", [False, True])
def test_stair_section_draws_actual_surface_cuts_and_proposed_slab_void(rotation, reverse):
    from dataclasses import asdict
    from app.services.calculators.stair_geometry import solve_u_stair
    from app.services.generators.dxf_section_elevation_views import draw_section_views
    from app.services.generators.cad_truth_gate import _verify_section_slab_projection
    from app.services.generators.cad_truth_gate import _section_entity_is_plotted
    from app.services.generators.stair_section_proof import check_stair_section_ink

    source = solve_u_stair(bottom_level_mm=0, top_level_mm=3000, rotation_deg=rotation)
    bounds = source["reservation_mm"]
    shaft = {"id": "ST-SECTION", "bottom_floor_number": 1, "top_floor_number": 2,
             "x_mm": 0, "y_mm": 0, "width_mm": bounds["width"], "length_mm": bounds["length"],
             "properties": {"stair_geometry": source}}
    a = source["travel_path_mm"][0][:2]
    b = source["travel_path_mm"][1][:2]
    direction = [(b[i]-a[i]) / math.dist(a, b) for i in range(2)]
    start = tuple(a[i]-2000*direction[i] for i in range(2))
    end = tuple(b[i]+2000*direction[i] for i in range(2))
    if reverse:
        start, end = end, start
    cut = DXFSectionLineInput(section_id="STAIR-CUT", start_x_mm=start[0], start_y_mm=start[1],
                             end_x_mm=end[0], end_y_mm=end[1], view_direction="NORTH")
    floors = [DXFFloorInput(floor_id=uuid.uuid4(), floor_number=i+1, level_z_mm=i*3000,
              footprint=[(-1000, -1000), (6000, -1000), (6000, 6000), (-1000, 6000)],
              rooms=[], wall_segments=[], openings=[], slab_thickness_mm=150) for i in range(2)]
    before = deepcopy((floors, shaft))
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    for layer in ("A-WALL", "A-STAIR", "A-ANNO", "A-ELEV"):
        doc.layers.new(layer)
    draw_section_views(doc.modelspace(), floors, None, None, [cut], stair_shafts=[shaft],
                       offset_x=1000, offset_y=2000, audit_tag="local-stair-section")
    ink = _entities_with_xdata(doc, "SECTION_STAIR_SURFACE")
    assert ink, "Actual riser/tread/landing intersections must be delivered, not a shaft box"
    for row in source["flights"][0]["risers"]:
        assert any((1000, f"surface_id={row['id']}") in entity.get_xdata(APPID_SCAFFOLD) for entity in ink)
    assert all(entity.dxftype() == "LINE" for entity in ink)
    assert _entities_with_xdata(doc, "SECTION_STAIR_COORDINATION_GAP")
    ground = _entities_with_xdata(doc, "SECTION_GROUND")[0]
    upper_slabs = [e for e in _entities_with_xdata(doc, "SECTION_SLAB")
                   if (1000, f"floor_id={floors[1].floor_id}") in e.get_xdata(APPID_SCAFFOLD)]
    assert len(upper_slabs) == 2
    void_length = source["reservation_mm"]["length" if rotation in (0, 180) else "width"]
    spans = sorted((min(p[0] for p in slab.get_points("xy"))-ground.dxf.start.x,
                    max(p[0] for p in slab.get_points("xy"))-ground.dxf.start.x) for slab in upper_slabs)
    assert spans[1][0]-spans[0][1] == pytest.approx(void_length)
    assert (floors, shaft) == before, "Renderers must not rewrite floor quantities or frozen geometry"
    checks, errors = [], []
    _verify_section_slab_projection(document=doc, file_name="A-ARCH.dxf",
        composition={"floors": [asdict(f) for f in floors], "section_lines": [asdict(cut)], "stair_shafts": [shaft]},
        tolerance_mm=.01, checks=checks, errors=errors)
    assert not errors, errors
    composition = {"floors": [asdict(f) for f in floors], "section_lines": [asdict(cut)], "stair_shafts": [shaft]}
    def review(document):
        return check_stair_section_ink(document, composition, tolerance_mm=.01, plotted=_section_entity_is_plotted)
    assert not review(doc)
    stream = io.StringIO()
    doc.write(stream)
    for mutation in ("missing_riser", "wrong_elevation", "wrong_owner", "hidden", "white", "transparent", "duplicate"):
        bad = ezdxf.read(io.StringIO(stream.getvalue()))
        row = next(e for e in _entities_with_xdata(bad, "SECTION_STAIR_SURFACE")
                   if (1000, "surface_id=R-001") in e.get_xdata(APPID_SCAFFOLD))
        if mutation == "missing_riser":
            bad.modelspace().delete_entity(row)
        elif mutation == "wrong_elevation":
            row.dxf.start = (row.dxf.start.x, row.dxf.start.y+100, 0)
        elif mutation == "wrong_owner":
            row.set_xdata(APPID_SCAFFOLD, [(t.code, str(t.value).replace("surface_id=R-001", "surface_id=R-002"))
                                         for t in row.get_xdata(APPID_SCAFFOLD)])
        elif mutation == "hidden":
            row.dxf.invisible = 1
        elif mutation == "white":
            row.dxf.true_color = 0xFFFFFF
        elif mutation == "transparent":
            row.dxf.transparency = 0x020000FF
        else:
            bad.modelspace().add_entity(row.copy())
        assert review(bad), f"Independent section reader accepted {mutation}"


@pytest.mark.parametrize("legacy", [False, True])
def test_stair_section_never_treats_legacy_reservation_as_declared_slab_void(legacy):
    from app.services.calculators.stair_geometry import solve_u_stair
    from app.services.generators.stair_presentation import validate_stair_surfaces, StairSurfaceError

    geometry = solve_u_stair(bottom_level_mm=0, top_level_mm=3000)
    assert geometry["upper_slab_opening"]["coordination_status"] == "needs_engineer_review"
    if legacy:
        del geometry["upper_slab_opening"]
    else:
        geometry["upper_slab_opening"]["source_status"] = "approved"
    geometry["geometry_sha256"] = hashlib.sha256(json.dumps(
        {k: v for k, v in geometry.items() if k != "geometry_sha256"},
        sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    bounds = geometry["reservation_mm"]
    shaft = {"id": "ST", "x_mm": 0, "y_mm": 0, "width_mm": bounds["width"], "length_mm": bounds["length"],
             "properties": {"stair_geometry": geometry}}
    if legacy:
        assert validate_stair_surfaces(shaft, bottom_level_mm=0, top_level_mm=3000) is geometry
    else:
        with pytest.raises(StairSurfaceError, match="upper_slab_opening"):
            validate_stair_surfaces(shaft, bottom_level_mm=0, top_level_mm=3000)


@pytest.mark.parametrize("start,end,hit", [
    ((-500, 2000), (3000, 2000), True),  # transverse treads at different levels
    ((-500, 1000), (3000, 1000), True),  # coplanar with the first riser
    ((500, -500), (1800, 5000), True),  # oblique finite cut
    ((500, 1800), (500, 2000), True),  # endpoints clip a tread
    ((-500, -500), (-500, 5000), False),
])
def test_stair_section_finite_oblique_coplanar_and_off_cut_ink(start, end, hit):
    from app.services.calculators.stair_geometry import solve_u_stair
    from app.services.generators.dxf_section_elevation_views import draw_section_views
    from app.services.generators.stair_section_proof import check_stair_section_ink
    from app.services.generators.cad_truth_gate import _section_entity_is_plotted
    from dataclasses import asdict

    source = solve_u_stair(bottom_level_mm=0, top_level_mm=3000)
    # A legacy source with a reservation alone must not silently acquire a cut slab.
    del source["upper_slab_opening"]
    source["geometry_sha256"] = hashlib.sha256(json.dumps(
        {k: v for k, v in source.items() if k != "geometry_sha256"},
        sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    envelope = source["reservation_mm"]
    shaft = {"id": "ST-01", "x_mm": 0, "y_mm": 0, "width_mm": envelope["width"],
             "length_mm": envelope["length"], "bottom_floor_number": 1, "top_floor_number": 2,
             "properties": {"stair_geometry": source}}
    floors = [DXFFloorInput(floor_id=uuid.uuid4(), floor_number=i+1, level_z_mm=i*3000,
              footprint=[(-1000, -1000), (6000, -1000), (6000, 6000), (-1000, 6000)],
              rooms=[], wall_segments=[], openings=[], slab_thickness_mm=150) for i in range(2)]
    cut = DXFSectionLineInput(section_id="FINITE", start_x_mm=start[0], start_y_mm=start[1],
                             end_x_mm=end[0], end_y_mm=end[1], view_direction="NORTH")
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    for name in ("A-ELEV", "A-STAIR", "A-ANNO", "A-WALL"):
        doc.layers.new(name)
    draw_section_views(doc.modelspace(), floors, None, None, [cut], stair_shafts=[shaft],
                       offset_x=1000, offset_y=1000, audit_tag="local-finite-cut")
    ink = _entities_with_xdata(doc, "SECTION_STAIR_SURFACE")
    assert bool(ink) is hit
    if start == (-500, 2000):
        assert len(ink) == 2 and all(e.dxf.start.y == e.dxf.end.y for e in ink)
    if start == (-500, 1000):
        first = [e for e in ink if (1000, "surface_id=R-001") in e.get_xdata(APPID_SCAFFOLD)]
        assert len(first) == 4, "Coplanar riser must be its perimeter, not an invented diagonal"
    if hit:
        notes = _entities_with_xdata(doc, "SECTION_STAIR_COORDINATION_GAP")
        assert "slab opening not supplied" in notes[0].dxf.text
    upper_slabs = [e for e in _entities_with_xdata(doc, "SECTION_SLAB")
                   if (1000, f"floor_id={floors[1].floor_id}") in e.get_xdata(APPID_SCAFFOLD)]
    assert len(upper_slabs) == 1, "Reservation is not authority to subtract a slab"
    errors = check_stair_section_ink(doc,
        {"section_lines": [asdict(cut)], "stair_shafts": [shaft]},
        tolerance_mm=.01, plotted=_section_entity_is_plotted)
    assert not errors, errors


@pytest.mark.parametrize("family", ["gable_roof", "hip_roof", "mono_pitch"])
def test_roof_renderer_uses_frozen_faces_edges_and_area_not_bbox_recipe(family, monkeypatch):
    from app.services.generators import dxf_architectural_views as views
    solved = solve_rectangular_roof(footprint_mm=[(0, 0), (10000, 0), (10000, 6000), (0, 6000)],
        roof_type=family, slope_deg=30, eave_elevation_mm=6000, overhang_mm=0, slope_direction_deg=0)
    source = deepcopy(solved)
    plane = {"id": "R1", "roof_type_code": family, "slope_deg": 30, "material": "metal_sheet",
             "vertices": [point[:2] for point in solved["boundary_mm"]],
             "properties": {"solved_geometry": solved}}
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    def forbidden_calculation(*args, **kwargs):
        raise AssertionError("renderer recomputed business roof area")
    monkeypatch.setattr(views, "_polygon_area", forbidden_calculation)
    draw_roof_plan_view(doc.modelspace(), DXFRoofInput(planes=[plane]), offset_x=1000, offset_y=2000, audit_tag="local-unit")
    for marker, key in (("ROOF_RIDGE", "ridges"), ("ROOF_HIP", "hips")):
        entities = [entity for entity in _entities_with_xdata(doc, marker) if entity.dxftype() == "LINE"]
        actual = [(tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2]) for entity in entities]
        expected = [((edge[0][0]+1000, edge[0][1]+2000), (edge[1][0]+1000, edge[1][1]+2000)) for edge in solved[key]]
        assert actual == expected
    faces = [entity for entity in _entities_with_xdata(doc, "ROOF_FACE") if entity.dxftype() == "LWPOLYLINE"]
    assert len(faces) == len(solved["faces"])
    for entity, face in zip(faces, solved["faces"]):
        assert list(entity.get_points("xy")) == [(point[0]+1000, point[1]+2000) for point in face["vertices_mm"]]
        assert entity.closed
    area = [entity.dxf.text for entity in _entities_with_xdata(doc, "ROOF_AREA") if entity.dxftype() == "TEXT"]
    assert area == [f"PLAN AREA {solved['plan_area_m2']:.2f}m2 / ROOF AREA {solved['surface_area_m2']:.2f}m2"]
    assert solved == source


def test_roof_renderer_does_not_fall_back_when_frozen_geometry_is_corrupt():
    solved = solve_rectangular_roof(footprint_mm=[(0, 0), (10000, 0), (10000, 6000), (0, 6000)],
        roof_type="hip_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=0)
    solved["faces"][0]["vertices_mm"][0][0] += 1000
    plane = {"id": "R1", "vertices": [point[:2] for point in solved["boundary_mm"]], "properties": {"solved_geometry": solved}}
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="roof.*(hash|checksum)"):
        draw_roof_plan_view(doc.modelspace(), DXFRoofInput(planes=[plane]), offset_x=0, offset_y=0, audit_tag="local-unit")


@pytest.mark.parametrize("material,scale", [("metal_sheet", 50), ("concrete_tile", 100), ("metal_sheet_solar_ready", 50)])
def test_roof_covering_has_editable_clipped_material_pattern_at_actual_paper_scale(material, scale):
    import math
    from app.services.generators.discipline_dxf_package import _normalize_text_for_scale

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="hip_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=600,
    )
    source = deepcopy(solved)
    plane = {"id": "R1", "material": material,
             "vertices": [point[:2] for point in solved["boundary_mm"]],
             "properties": {"solved_geometry": solved}}
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_roof_plan_view(doc.modelspace(), DXFRoofInput(planes=[plane]),
                        offset_x=12345, offset_y=23456, audit_tag="local-unit")
    hatches = _entities_with_xdata(doc, "ROOF_MATERIAL")
    assert len(hatches) == len(solved["faces"])
    assert all(entity.dxftype() == "HATCH" for entity in hatches)
    _, solution = _normalize_text_for_scale(list(doc.modelspace()), f"1:{scale}")
    assert solution.scale == scale
    for hatch, face in zip(hatches, solved["faces"]):
        assert len(hatch.paths) == 1 and hatch.paths[0].is_closed
        assert [(p[0], p[1]) for p in hatch.paths[0].vertices] == [
            (p[0]+12345, p[1]+23456) for p in face["vertices_mm"]]
        assert hatch.dxf.lineweight == -1  # BYLAYER, thin notation separate from roof outline.
        assert hatch.dxf.color == 256
        assert hatch.dxf.layer == "A-ROOF-HATCH"
        assert hatch.dxf.solid_fill == 0
        lines = hatch.pattern.lines
        is_metal = material in {"metal_sheet", "metal_sheet_solar_ready"}
        assert len(lines) == (1 if is_metal else 3)
        fall = face["fall_direction_xy"]
        baseline = lines[0]
        angle = math.radians(baseline.angle)
        unit = (math.cos(angle), math.sin(angle))
        if is_metal:
            assert abs(unit[0]*fall[1]-unit[1]*fall[0]) < 1e-8
            assert baseline.offset.magnitude / scale == pytest.approx(3)
            assert not baseline.dash_length_items
        else:
            assert abs(unit[0]*fall[0]+unit[1]*fall[1]) < 1e-8
            assert baseline.offset.magnitude / scale == pytest.approx(2)
            for joint in lines[1:]:
                assert list(joint.dash_length_items) == [2*scale, -2*scale]
                assert joint.offset.magnitude / scale == pytest.approx(4)
        # Resizing typography must not change physical face or pattern origin.
        assert tuple(baseline.base_point) == pytest.approx((face["vertices_mm"][0][0]+12345,
                                                           face["vertices_mm"][0][1]+23456))
    assert solved == source


def test_unknown_roof_material_does_not_borrow_a_plausible_tile_or_metal_pattern():
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="gable_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    plane = {"id": "R1", "material": "unspecified_covering",
             "vertices": [point[:2] for point in solved["boundary_mm"]],
             "properties": {"solved_geometry": solved}}
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_roof_plan_view(doc.modelspace(), DXFRoofInput(planes=[plane]),
                        offset_x=0, offset_y=0, audit_tag="local-unit")
    assert not doc.modelspace().query("HATCH")
    notes = _entities_with_xdata(doc, "ROOF_MATERIAL_NOTE")
    assert len(notes) == 1
    assert "NOTATION UNAVAILABLE" in notes[0].plain_text()
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views
    source = _architectural_input()
    draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, DXFRoofInput(planes=[plane]),
                         offset_x=20000, offset_y=0, audit_tag="local-unit")
    assert not _entities_with_xdata(doc, "ELEVATION_ROOF_COVERING")
    assert len(_entities_with_xdata(doc, "ELEVATION_ROOF_MATERIAL_GAP")) == 4
    legacy = ezdxf.new()
    legacy.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(legacy.modelspace(), source.dxf_composition.floors, source.dxf_composition.roof,
                         offset_x=0, offset_y=0, audit_tag="local-legacy")
    assert not _entities_with_xdata(legacy, "ELEVATION_ROOF_PROFILE")
    assert len(_entities_with_xdata(legacy, "ELEVATION_ROOF_GAP")) == 4


@pytest.mark.parametrize(
    ("width_mm", "depth_mm", "overhang_mm", "scale"),
    [(6000, 4000, 400, 50), (8000, 6000, 600, 75)],
    ids=["compact-roof-fits", "larger-roof-needs-room-for-ink"],
)
@pytest.mark.asyncio
async def test_frozen_roof_package_fits_physical_plan_and_notes(
    width_mm, depth_mm, overhang_mm, scale,
):
    source = _architectural_input()
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (width_mm, 0), (width_mm, depth_mm), (0, depth_mm)],
        roof_type="gable_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=overhang_mm,
    )
    source.dxf_composition.roof = DXFRoofInput(planes=[{
        "id": "R1", "material": "metal_sheet",
        "slope_deg": 30, "eave_elevation_mm": 6000,
        "ridge_elevation_mm": solved["ridge_elevation_mm"],
        "vertices": [point[:2] for point in solved["boundary_mm"]],
        "properties": {"solved_geometry": solved, "gaps": solved["gaps"]},
    }])
    result = await DXFGenerator().generate(source)
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        doc = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8")))
    viewport = next(entity for entity in doc.layouts.get("A-301").query("VIEWPORT")
                    if entity.dxf.id > 1 and entity.dxf.status > 0)
    assert viewport.dxf.height / viewport.dxf.view_height == pytest.approx(1 / scale)
    # Inspect the packaged HATCH, not only the pre-import contributor: pattern
    # and boundary must travel together when the discipline projector recentres it.
    hatches = _entities_with_xdata(doc, "ROOF_MATERIAL")
    plan_hatches = [hatch for hatch in hatches if "cad_sheet_id=A-301" in _xdata(hatch)]
    assert len(plan_hatches) == 2
    assert {tag for hatch in plan_hatches for tag in _xdata(hatch)
            if tag.startswith("roof_face_id=")} == {"roof_face_id=F1", "roof_face_id=F2"}
    for hatch in hatches:
        assert tuple(hatch.pattern.lines[0].base_point) == pytest.approx(
            hatch.paths[0].vertices[0][:2], abs=1e-6,
        )


@pytest.mark.parametrize("material", ["metal_sheet", "concrete_tile"])
@pytest.mark.parametrize("rotation", [0, 37])
def test_roof_pattern_transforms_with_boundary_without_changing_paper_recipe(material, rotation):
    import math
    from ezdxf.math import Matrix44
    from app.services.generators.roof_material_presentation import (
        make_roof_covering_hatch, transform_roof_covering_hatch,
    )

    hatch = make_roof_covering_hatch(
        [(12345, 23456), (20345, 23456), (20345, 29456), (12345, 29456)],
        material, (0, -1), model_per_paper_mm=50,
    )
    before = [(line.angle, tuple(line.base_point), tuple(line.offset),
               list(line.dash_length_items)) for line in hatch.pattern.lines]
    transform_roof_covering_hatch(hatch, Matrix44.translate(-12345, -23456, 0))
    transform_roof_covering_hatch(hatch, Matrix44.z_rotate(math.radians(rotation)))
    assert tuple(hatch.pattern.lines[0].base_point) == pytest.approx((0, 0), abs=1e-6)
    assert hatch.paths[0].vertices[0][:2] == pytest.approx((0, 0), abs=1e-6)
    for line, (angle, origin, offset, dashes) in zip(hatch.pattern.lines, before):
        radians = math.radians(rotation)
        def rotated(point):
            return (point[0]*math.cos(radians)-point[1]*math.sin(radians),
                    point[0]*math.sin(radians)+point[1]*math.cos(radians))
        assert tuple(line.base_point) == pytest.approx(rotated((origin[0]-12345, origin[1]-23456)))
        assert tuple(line.offset) == pytest.approx(rotated(offset))
        assert math.sin(math.radians(line.angle-angle-rotation)) == pytest.approx(0, abs=1e-9)
        assert line.dash_length_items == dashes


@pytest.mark.parametrize("material", ["metal_sheet", "concrete_tile", "metal_sheet_solar_ready"])
@pytest.mark.asyncio
async def test_roof_pdf_covering_is_actual_clipped_vector_geometry_not_a_material_tag(material):
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="mono_pitch", slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    source = deepcopy(solved)
    roof = RoofPlane(plane_label="R1", material=material, roof_type_code="mono_pitch",
                     boundary_vertices=[tuple(value/1000 for value in point) for point in solved["boundary_mm"]],
                     solved_geometry=solved, gaps=tuple(solved["gaps"]))
    result = await RoofPlanGenerator().generate(GeneratorInput(
        project_id=uuid.uuid4(), design_run_id=uuid.uuid4(), spec_version=1,
        project_code="ROOF-SOURCE-UNIT", project_name="Roof material unit", geometry_data=GeometryData(roof_planes=[roof]),
    ))
    with fitz.open(stream=result.content, filetype="pdf") as pdf:
        page = pdf[0]
        text = page.get_text()
        assert "GRAPHIC ONLY; NOT MODULE DIMENSIONS" in text
        assert "SCALE 1:50" in text
        drawings = page.get_drawings()
        strokes = [path for path in drawings
                   if path["color"] and all(abs(channel-0.45) < 0.001 for channel in path["color"])]
        assert len(strokes) > 20
        # Measure the actual outer roof stroke against the 8 × 6 m source
        # at 1:50. The topology notes can shift the drawing within its band.
        outline, = [path["rect"] for path in drawings
                    if path["width"] == pytest.approx(0.35 * mm, abs=0.001)
                    and path["rect"].width == pytest.approx(160 * mm, abs=0.01)
                    and path["rect"].height == pytest.approx(120 * mm, abs=0.01)]
        schedule, = page.search_for("ROOF SCHEDULE & NOTES")
        separator, = [item[1].x for path in drawings for item in path["items"]
                      if item[0] == "l" and abs(item[1].x - item[2].x) < 0.01
                      and abs(item[1].y - item[2].y) > 160 * mm
                      and 0 < schedule.x0 - item[1].x < 6 * mm]
        plot_left, plot_right = 26 * mm, separator - 10 * mm
        assert (outline.x0 + outline.x1) / 2 == pytest.approx((plot_left + plot_right) / 2, abs=0.01)
        assert outline.y0 >= 23 * mm - 0.01
        note, = page.search_for("GRAPHIC ONLY; NOT MODULE DIMENSIONS")
        assert outline.y1 < note.y0
        roof_box = outline + (-0.01, -0.01, 0.01, 0.01)
        for path in strokes:
            assert roof_box.contains(path["rect"])
            assert path["width"] == pytest.approx(0.13*mm, abs=0.001)
        items = [item for path in strokes for item in path["items"] if item[0] == "l"]
        vertical = [item for item in items if abs(item[1].x-item[2].x) < 0.01]
        horizontal = [item for item in items if abs(item[1].y-item[2].y) < 0.01]
        if material in {"metal_sheet", "metal_sheet_solar_ready"}:
            assert vertical and not horizontal
            rows = sorted(set(round(item[1].x, 4) for item in vertical))
            assert all(b-a == pytest.approx(3*mm, abs=0.002) for a, b in zip(rows, rows[1:]))
        else:
            assert horizontal and vertical
            rows = sorted(set(round(item[1].y, 4) for item in horizontal))
            assert all(b-a == pytest.approx(2*mm, abs=0.002) for a, b in zip(rows, rows[1:]))
            assert any(abs(item[1]-item[2]) == pytest.approx(2*mm, abs=0.002) for item in vertical)
    assert solved == source


@pytest.mark.asyncio
@pytest.mark.parametrize("family", ["gable_roof", "hip_roof", "mono_pitch"])
async def test_roof_pdf_projects_same_frozen_edges_at_declared_physical_scale(family, monkeypatch):
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (10000, 0), (10000, 6000), (0, 6000)],
        roof_type=family, slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    source = deepcopy(solved)
    roof = RoofPlane(
        plane_label="R1", roof_type_code=family,
        boundary_vertices=[tuple(value / 1000 for value in point) for point in solved["boundary_mm"]],
        solved_geometry=solved, gaps=tuple(solved["gaps"]),
    )
    def forbidden_inference(*args, **kwargs):
        raise AssertionError("PDF inferred edges from legacy elevation extrema")
    monkeypatch.setattr(RoofPlanGenerator, "_draw_ridge_line", forbidden_inference)
    monkeypatch.setattr(RoofPlanGenerator, "_draw_eave_line", forbidden_inference)
    result = await RoofPlanGenerator().generate(GeneratorInput(
        project_id=uuid.uuid4(), design_run_id=uuid.uuid4(), spec_version=1,
        project_code="ROOF-SOURCE-UNIT", project_name="Roof source unit",
        geometry_data=GeometryData(roof_planes=[roof]),
    ))
    with fitz.open(stream=result.content, filetype="pdf") as pdf:
        page = pdf[0]
        text = page.get_text()
        assert f"PLAN AREA {solved['plan_area_m2']:.2f}m2 / ROOF AREA {solved['surface_area_m2']:.2f}m2" in text
        assert "SCALE 1:50" in text
        assert "ROOF DRAINAGE" in text and "NEEDS ENGINEER INPUT" in text
        drawings = page.get_drawings()
        dark_panels = [path["rect"] for path in drawings
                       if path["fill"] and max(path["fill"]) <= 0.25
                       and any(item[0] == "re" for item in path["items"])]
        text_lines = [line for block in page.get_text("dict")["blocks"] if "lines" in block for line in block["lines"]]
        for line in text_lines:
            assert min(span["size"] for span in line["spans"]) >= 2.5*mm - 0.01
            assert page.rect.contains(fitz.Rect(line["bbox"]))
            for span in line["spans"]:
                if span["color"] == 0xFFFFFF:
                    assert any(panel.contains(fitz.Rect(span["bbox"])) for panel in dark_panels), span["text"]
        for index, line in enumerate(text_lines):
            for other in text_lines[index+1:]:
                assert (fitz.Rect(line["bbox"]) & fitz.Rect(other["bbox"])).get_area() < 0.01
        lines = []
        for path in drawings:
            for item in path["items"]:
                if item[0] == "l":
                    lines.append((item[1], item[2]))
                elif item[0] == "re":
                    # MuPDF folds an actual rectangular path into one rectangle primitive.
                    corners = [item[1].tl, item[1].tr, item[1].br, item[1].bl]
                    lines.extend((corners[i], corners[(i+1) % 4]) for i in range(4))
        # Locate real outline spans by length, then compare source edges using translation only.
        horizontal = [(a, b) for a, b in lines if abs(a.y-b.y) < 0.01 and abs(abs(a.x-b.x)-200*mm) < 0.03]
        vertical = [(a, b) for a, b in lines if abs(a.x-b.x) < 0.01 and abs(abs(a.y-b.y)-120*mm) < 0.03]
        assert horizontal and vertical
        origin_x = min(min(a.x, b.x) for a, b in horizontal)
        origin_y = max(max(a.y, b.y) for a, b in vertical)
        def printed(point):
            return fitz.Point(origin_x + point[0]/50*mm, origin_y - point[1]/50*mm)
        for edge in solved["ridges"] + solved["hips"] + solved["eaves"] + solved["verges"]:
            start, end = printed(edge[0]), printed(edge[1])
            assert any((abs(a-start) < 0.04 and abs(b-end) < 0.04) or (abs(b-start) < 0.04 and abs(a-end) < 0.04) for a, b in lines)
    assert solved == source


def test_frozen_roof_note_rails_survive_discipline_package_reflow():
    from app.services.generators.discipline_dxf_package import _reflow_roof_annotations

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (10000, 0), (10000, 6000), (0, 6000)],
        roof_type="gable_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    plane = {"id": "R1", "vertices": [point[:2] for point in solved["boundary_mm"]],
             "properties": {"solved_geometry": solved}}
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_roof_plan_view(doc.modelspace(), DXFRoofInput(planes=[plane]), offset_x=0, offset_y=0, audit_tag="local-unit")
    notes = [entity for entity in doc.modelspace() if entity.dxftype() == "TEXT" and entity.has_xdata(APPID_SCAFFOLD)]
    before = {entity.dxf.handle: tuple(entity.dxf.insert) for entity in notes}
    _reflow_roof_annotations(list(doc.modelspace()))
    assert {entity.dxf.handle: tuple(entity.dxf.insert) for entity in notes} == before
    assert all(entity.dxf.insert.y < 0 for entity in _entities_with_xdata(doc, "ROOF_AREA"))


@pytest.mark.parametrize("scale", [50, 100])
def test_frozen_roof_notes_wrap_without_shrinking_or_losing_source(scale):
    from ezdxf import bbox
    from app.services.generators.discipline_dxf_package import _normalize_text_for_scale

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="mono_pitch", slope_deg=30, eave_elevation_mm=6000, overhang_mm=600,
    )
    plane = {"id": "R1", "material": "standing_seam_metal_sheet",
             "vertices": [point[:2] for point in solved["boundary_mm"]],
             "properties": {"solved_geometry": solved}}
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_roof_plan_view(doc.modelspace(), DXFRoofInput(planes=[plane]),
                        offset_x=0, offset_y=0, audit_tag="local-unit")
    entities = list(doc.modelspace())
    _, solution = _normalize_text_for_scale(entities, f"1:{scale}")
    notes = [entity for marker in ("ROOF_NOTE", "ROOF_AREA", "ROOF_DRAINAGE_NEEDS_DATA", "ROOF_STRUCTURE_NEEDS_DATA")
             for entity in _entities_with_xdata(doc, marker)]
    assert len(notes) == 4
    assert notes[0].dxftype() == "MTEXT"
    assert "STANDING SEAM METAL SHEET" in notes[0].plain_text()
    assert "MONO PITCH" in notes[0].plain_text()
    boxes = [bbox.extents((entity,), fast=False) for entity in notes]
    for entity, box in zip(notes, boxes):
        height = entity.dxf.char_height if entity.dxftype() == "MTEXT" else entity.dxf.height
        assert height / solution.scale == pytest.approx(3)
        assert box.size.x / solution.scale <= 280.01
        assert box.extmax.y < min(point[1] for point in solved["boundary_mm"])
    for first, second in zip(boxes, boxes[1:]):
        gap = first.extmin.y - second.extmax.y
        assert gap >= solution.scale or math.isclose(gap, solution.scale, rel_tol=0, abs_tol=1e-9)


@pytest.mark.parametrize("family", ["gable_roof", "hip_roof", "mono_pitch"])
@pytest.mark.parametrize("material", ["concrete_tile", "metal_sheet", "metal_sheet_solar_ready"])
def test_elevation_covering_uses_only_visible_source_faces_and_clipped_editable_pattern(family, material):
    from app.services.calculators.roof_geometry import build_roof_edge_trim
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views
    from app.services.generators.roof_material_presentation import roof_covering_segments

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type=family, slope_deg=30, eave_elevation_mm=6000, overhang_mm=600)
    before = deepcopy(solved)
    trim = build_roof_edge_trim(solved, fascia_drop_mm=220, source_status="explicit_design_input")
    roof = DXFRoofInput(planes=[{"id": "R1", "material": material,
        "vertices": [point[:2] for point in solved["boundary_mm"]],
        "properties": {"solved_geometry": solved, "edge_trim": trim}}])
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), _architectural_input().dxf_composition.floors,
                         roof, offset_x=0, offset_y=0, audit_tag="local-visible-roof")
    covers = _entities_with_xdata(doc, "ELEVATION_ROOF_COVERING")
    assert covers, "Elevation must contain real roof courses, not only its outline"
    for direction, eye in (("SOUTH", (0, -1)), ("NORTH", (0, 1)),
                           ("WEST", (-1, 0)), ("EAST", (1, 0))):
        expected_faces = {face["id"] for face in solved["faces"]
                          if sum(face["normal"][i]*eye[i] for i in range(2)) > 1e-9}
        rows = [entity for entity in covers if f"direction={direction}" in _xdata(entity)]
        ids = {next(value.split("=", 1)[1] for value in _xdata(entity) if value.startswith("face_id="))
               for entity in rows}
        assert ids == expected_faces
        fascia = [entity for entity in _entities_with_xdata(doc, "ELEVATION_FASCIA")
                  if f"direction={direction}" in _xdata(entity)]
        expected_trim = [face for face in trim["faces"]
                         if sum(face["outward_normal_xy"][i]*eye[i] for i in range(2)) > 1e-9]
        assert len(fascia) == len(expected_trim), "Fascia must be real editable source contours"
        for entity in fascia:
            assert entity.dxftype() == "LWPOLYLINE" and entity.closed
            points = list(entity.get_points("xy"))
            assert len(points) == 4
            assert points[0][1] - points[3][1] == pytest.approx(220)
            assert points[1][1] - points[2][1] == pytest.approx(220)
        for hatch in rows:
            assert hatch.dxftype() == "HATCH" and not hatch.dxf.solid_fill
            assert hatch.dxf.pattern_name == ("SCAFFOLD_TILE_COURSES" if material == "concrete_tile" else "SCAFFOLD_METAL_SEAMS")
            points = [point[:2] for point in hatch.paths[0].vertices]
            segments = list(roof_covering_segments(hatch))
            assert segments
            for a, b in segments:
                for point in (a, b):
                    # Convex projected face: every endpoint must remain inside.
                    crosses = [(q[0]-p[0])*(point.y-p[1])-(q[1]-p[1])*(point.x-p[0])
                               for p, q in zip(points, points[1:]+points[:1])]
                    assert all(value >= -1e-5 for value in crosses) or all(value <= 1e-5 for value in crosses)
    assert solved == before, "Presentation cannot alter solved roof/area evidence"


@pytest.mark.parametrize("family", ["gable_roof", "hip_roof", "mono_pitch"])
def test_elevation_roofs_project_frozen_3d_edges_not_four_identical_triangles(family):
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type=family, slope_deg=30, eave_elevation_mm=6000, overhang_mm=600,
    )
    roof = DXFRoofInput(planes=[{"id": "R1", "vertices": [point[:2] for point in solved["boundary_mm"]],
                               "properties": {"solved_geometry": solved}}])
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), _architectural_input().dxf_composition.floors,
                         roof, offset_x=0, offset_y=0, audit_tag="local-unit")
    for direction, coordinate, reverse, width in (("SOUTH", 0, False, 8000), ("NORTH", 0, True, 8000),
                                                  ("WEST", 1, True, 6000), ("EAST", 1, False, 6000)):
        ground = next(entity for entity in _entities_with_xdata(doc, "ELEVATION_GROUND")
                      if (1000, f"direction={direction}") in entity.get_xdata(APPID_SCAFFOLD))
        roofs = [entity for entity in _entities_with_xdata(doc, "ELEVATION_ROOF_PROFILE")
                 if (1000, f"direction={direction}") in entity.get_xdata(APPID_SCAFFOLD)]
        assert roofs
        actual = []
        for entity in roofs:
            assert (1000, f"geometry_sha256={solved['geometry_sha256']}") in entity.get_xdata(APPID_SCAFFOLD)
            points = list(entity.get_points("xy"))
            actual.extend(tuple(sorted(((a[0]-ground.dxf.start.x, a[1]),
                                        (b[0]-ground.dxf.start.x, b[1])))) for a, b in zip(points, points[1:]))
        expected = set()
        all_points = sorted({(width-p[coordinate] if reverse else p[coordinate], p[2])
                             for face in solved["faces"] for p in face["vertices_mm"]})
        # Silhouette is the actual convex basic roof projection, not every
        # hidden face's internal edges. Includes the gable's eave-level closure.
        from ezdxf.math import convex_hull_2d
        hull = [tuple(p) for p in convex_hull_2d(all_points)] if len(all_points) >= 3 else all_points
        expected.update(tuple(sorted((a, b))) for a, b in zip(hull, hull[1:]+hull[:1]) if a != b)
        eye = {"SOUTH": (0, -1), "NORTH": (0, 1), "WEST": (-1, 0), "EAST": (1, 0)}[direction]
        for face in solved["faces"]:
            if sum(face["normal"][i]*eye[i] for i in range(2)) <= 1e-9:
                continue
            points = face["vertices_mm"]
            for a, b in zip(points, points[1:]+points[:1]):
                first = (width-a[coordinate] if reverse else a[coordinate], a[2])
                second = (width-b[coordinate] if reverse else b[coordinate], b[2])
                if first != second:
                    expected.add(tuple(sorted((first, second))))
        assert sorted(actual) == sorted(expected)


@pytest.mark.parametrize("family", ["gable_roof", "hip_roof", "mono_pitch"])
def test_section_roof_cut_passes_through_frozen_faces_at_actual_cut_location(family):
    from dataclasses import asdict
    from app.services.generators.cad_truth_gate import _verify_section_roof_projection
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type=family, slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    roof = DXFRoofInput(planes=[{"id": "R1", "vertices": [point[:2] for point in solved["boundary_mm"]],
                               "properties": {"solved_geometry": solved}}])
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    sections = []
    doc.layers.new("A-ROOF")
    for index, y in enumerate((1000, 3000)):
        cut = DXFSectionLineInput(section_id=f"CUT{index}", start_x_mm=-1000, start_y_mm=y,
                                  end_x_mm=9000, end_y_mm=y, view_direction="NORTH")
        draw_section_views(doc.modelspace(), _architectural_input().dxf_composition.floors,
                           roof, None, [cut], offset_x=0, offset_y=0, audit_tag="local-unit")
        sections.append(asdict(cut))
        ground = [entity for entity in _entities_with_xdata(doc, "SECTION_GROUND")
                  if (1000, f"section_id=CUT{index}") in entity.get_xdata(APPID_SCAFFOLD)][0]
        edges = [entity for entity in _entities_with_xdata(doc, "SECTION_ROOF_PROFILE")
                 if (1000, f"sheet_layout=SECTION-CUT{index}") in entity.get_xdata(APPID_SCAFFOLD)]
        assert edges
        actual = []
        for edge in edges:
            assert (1000, f"geometry_sha256={solved['geometry_sha256']}") in edge.get_xdata(APPID_SCAFFOLD)
            points = [(point[0]-ground.dxf.start.x, point[1]-ground.dxf.start.y)
                      for point in edge.get_points("xy")]
            actual.extend(tuple(sorted((a, b))) for a, b in zip(points, points[1:]))
        expected = set()
        for face in solved["faces"]:
            hits = []
            vertices = face["vertices_mm"]
            for a, b in zip(vertices, vertices[1:]+vertices[:1]):
                if a[1] == b[1]:
                    if a[1] == y:
                        hits.extend(((a[0]+1000, a[2]), (b[0]+1000, b[2])))
                elif min(a[1], b[1]) <= y <= max(a[1], b[1]):
                    ratio = (y-a[1])/(b[1]-a[1])
                    hits.append((a[0]+ratio*(b[0]-a[0])+1000, a[2]+ratio*(b[2]-a[2])))
            hits = sorted(set(hits))
            if len(hits) >= 2 and hits[0] != hits[-1]:
                expected.add((hits[0], hits[-1]))
        assert len(actual) == len(expected)
        for pair in expected:
            assert any(all(abs(a-b) <= 1 for first, second in zip(pair, candidate)
                           for a, b in zip(first, second)) for candidate in actual)
    composition = {"roof": asdict(roof), "section_lines": sections}
    checks, errors = [], []
    _verify_section_roof_projection(document=doc, file_name="A-ARCH.dxf", composition=composition,
        tolerance_mm=1, checks=checks, errors=errors)
    assert not errors, errors
    for action in ("missing", "wrong_level", "wrong_roof", "duplicate", "hidden", "curved",
                   "white", "wrong_plane"):
        stream = io.StringIO()
        doc.write(stream)
        changed = ezdxf.read(io.StringIO(stream.getvalue()))
        edge = _entities_with_xdata(changed, "SECTION_ROOF_PROFILE")[0]
        if action == "missing":
            changed.modelspace().delete_entity(edge)
        elif action == "wrong_level":
            edge.translate(0, 25, 0)
        elif action == "duplicate":
            changed.modelspace().add_entity(edge.copy())
        elif action == "hidden":
            edge.dxf.invisible = 1
        elif action == "curved":
            points = list(edge.get_points("xyb"))
            edge.set_points([(points[0][0], points[0][1], 0.5), points[1]], format="xyb")
        elif action == "white":
            edge.dxf.true_color = 0xFFFFFF
        elif action == "wrong_plane":
            edge.dxf.elevation = 1000
        else:
            edge.set_xdata(APPID_SCAFFOLD, [(tag.code,
                "roof_plane_id=forged-roof" if str(tag.value).startswith("roof_plane_id=") else tag.value)
                for tag in edge.get_xdata(APPID_SCAFFOLD)])
        checks, errors = [], []
        _verify_section_roof_projection(document=changed, file_name="A-ARCH.dxf", composition=composition,
            tolerance_mm=1, checks=checks, errors=errors)
        assert errors, action


def _declared_notched_roof():
    from app.services.calculators.roof_geometry import solve_declared_mono_roof

    xy = [(0.,0.), (8000.,0.), (8000.,6000.), (6000.,6000.),
          (6000.,2000.), (2000.,2000.), (2000.,6000.), (0.,6000.)]
    return solve_declared_mono_roof(
        footprint_mm=xy,
        roof_type="mono_pitch", slope_deg=math.degrees(math.atan(.1)), eave_elevation_mm=5800, overhang_mm=0,
        slope_direction_deg=270,
    )


@pytest.mark.parametrize("start_x,end_x,expected", [
    (-1000, 9000, [((1000.,6100.),(3000.,6100.)), ((7000.,6100.),(9000.,6100.))]),
    (7000, 1000, [((0.,6100.),(1000.,6100.)), ((5000.,6100.),(6000.,6100.))]),
])
def test_notched_roof_finite_section_does_not_bridge_gaps(start_x,end_x,expected):
    from dataclasses import asdict
    from app.services.generators.cad_truth_gate import _verify_section_roof_projection
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    solved = _declared_notched_roof()
    roof = DXFRoofInput(planes=[{"id":"NOTCHED", "vertices":solved["boundary_mm"],
                               "properties":{"solved_geometry":solved,"gaps":solved["gaps"]}}])
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    doc.layers.new("A-ROOF")
    cut = DXFSectionLineInput(section_id="VOID",start_x_mm=start_x,start_y_mm=3000,
                             end_x_mm=end_x,end_y_mm=3000,view_direction="NORTH")
    draw_section_views(doc.modelspace(), _architectural_input().dxf_composition.floors,
                       roof,None,[cut],offset_x=0,offset_y=0,audit_tag="notched-input")
    ground, = _entities_with_xdata(doc,"SECTION_GROUND")
    origin = ground.dxf.start
    edges = _entities_with_xdata(doc,"SECTION_ROOF_PROFILE")
    pairs = sorted(tuple((round(p[0]-origin.x,6),round(p[1]-origin.y,6))
                         for p in row.get_points("xy")) for row in edges)
    assert pairs == expected, ("ROOF_FACE_GAP_BRIDGED", pairs, expected)
    composition = {"roof":asdict(roof),"section_lines":[asdict(cut)]}
    checks,errors = [],[]
    _verify_section_roof_projection(document=doc,file_name="A-ARCH.dxf",composition=composition,
                                    tolerance_mm=.01,checks=checks,errors=errors)
    assert errors == []
    edges[0].set_points([(origin.x+x,origin.y+z) for x,z in (expected[0][0],expected[-1][-1])],format="xy")
    doc.modelspace().delete_entity(edges[1])
    checks,errors = [],[]
    _verify_section_roof_projection(document=doc,file_name="A-ARCH.dxf",composition=composition,
                                    tolerance_mm=.01,checks=checks,errors=errors)
    assert len(errors) == 1 and "wrong-source roof cut" in errors[0]


@pytest.mark.parametrize("direction",["SOUTH","NORTH"])
def test_notched_roof_elevation_does_not_close_the_recess(direction):
    from app.services.generators.roof_material_presentation import roof_elevation_projection

    solved = _declared_notched_roof()
    edges, surfaces = roof_elevation_projection(solved,direction,lambda p: p[0])
    vertices = [(x,z) for x,_,z in solved["faces"][0]["vertices_mm"]]
    expected = {tuple(sorted((a,b))) for a,b in zip(vertices,vertices[1:]+vertices[:1],strict=True)}
    assert set(edges) == expected, ("ROOF_ELEVATION_RECESS_FILLED", set(edges)-expected)
    if direction == "SOUTH":
        assert len(surfaces) == 1 and surfaces[0]["polygon"] == vertices
    else:
        assert surfaces == []


def test_declared_irregular_mono_roof_rejects_self_crossing_or_rehashed_wrong_face():
    from app.services.calculators.roof_geometry import solve_declared_mono_roof
    from app.services.generators.geometry_loader import validate_frozen_roof_geometry

    solved = _declared_notched_roof()
    with pytest.raises(ValueError,match="simple ring"):
        solve_declared_mono_roof(roof_type="mono_pitch", **{
            **solved["inputs"], "footprint_mm":[(0,0),(8000,6000),(8000,0),(0,6000)]})
    bad = deepcopy(solved)
    bad["faces"][0]["vertices_mm"][3][2] += 50.
    bad["geometry_sha256"] = hashlib.sha256(json.dumps(
        {key:value for key,value in bad.items() if key != "geometry_sha256"},
        sort_keys=True,separators=(",", ":"),allow_nan=False).encode("ascii")).hexdigest()
    with pytest.raises(ValueError,match="differs from its planar source"):
        validate_frozen_roof_geometry(bad, solved["boundary_mm"])


def test_declared_gable_does_not_mark_one_sided_high_edge_as_shared_ridge():
    from shapely import union_all
    from shapely.geometry import Polygon
    from app.services.calculators.roof_geometry import solve_declared_gable_roof

    outline = [(0.,0.),(6000.,0.),(6000.,3000.),(3000.,3000.),
               (3000.,7000.),(6000.,7000.),(6000.,10000.),(0.,10000.)]
    source = Polygon(outline)
    solved = solve_declared_gable_roof(
        footprint_mm=outline,roof_type="gable",slope_deg=20.,eave_elevation_mm=5800.,overhang_mm=0.)
    high = 5800.+3000.*math.tan(math.radians(20.))
    expected_ridges = [[[3000.,0.,high],[3000.,3000.,high]],[[3000.,7000.,high],[3000.,10000.,high]]]
    assert solved["ridges"] == expected_ridges and len(solved["faces"]) == 3
    assert [[3000.,3000.,high],[3000.,7000.,high]] in solved["verges"]
    faces = [Polygon([p[:2] for p in face["vertices_mm"]]) for face in solved["faces"]]
    assert union_all(faces).equals(source) and math.fsum(p.area for p in faces) == source.area
    assert solved["plan_area_m2"] == pytest.approx(48.)
    assert solved["surface_area_m2"] == pytest.approx(48./math.cos(math.radians(20.)))


@pytest.mark.parametrize("shape,start_x,end_x,y,spans", [
    ("rectangle", -1000, 9000, 3000, [(1000, 9000)]),
    ("rectangle", 3000, 6000, 3000, [(0, 3000)]),
    ("rectangle", -1000, 9000, 7000, []),
    ("courtyard", -1000, 9000, 3000, [(1000, 3000), (7000, 9000)]),
    ("recess", -1000, 9000, 3000, [(3000, 7000)]),
    ("recess", 9000, -1000, 3000, [(3000, 7000)]),
])
def test_section_slabs_are_clipped_to_source_footprint_not_cut_length(shape, start_x, end_x, y, spans):
    from dataclasses import asdict
    from app.services.generators.cad_truth_gate import _verify_section_slab_projection
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    source = _architectural_input().dxf_composition
    floor = source.floors[0]
    floor.openings = []
    if shape == "courtyard":
        floor.footprint = [(0, 0), (8000, 0), (8000, 6000), (6000, 6000),
                           (6000, 2000), (2000, 2000), (2000, 6000), (0, 6000)]
    elif shape == "recess":
        floor.footprint = [(2000, 0), (6000, 0), (6000, 6000), (2000, 6000)]
    original = deepcopy(floor)
    cut = DXFSectionLineInput(section_id="SOURCE-CUT", start_x_mm=start_x, start_y_mm=y,
                              end_x_mm=end_x, end_y_mm=y, view_direction="NORTH")
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    for name in ("A-ELEV", "A-ANNO", "A-WALL"):
        doc.layers.new(name)
    draw_section_views(doc.modelspace(), [floor], None, None, [cut],
                       offset_x=2000, offset_y=1000, audit_tag="local-section")
    ground = _entities_with_xdata(doc, "SECTION_GROUND")[0]
    actual = _entities_with_xdata(doc, "SECTION_SLAB")
    assert len(actual) == len(spans)
    for slab, (left, right) in zip(actual, spans):
        assert slab.closed
        points = [(p[0]-ground.dxf.start.x, p[1]-ground.dxf.start.y)
                  for p in slab.get_points("xy")]
        assert points == [(left, -150), (right, -150), (right, 0), (left, 0)]
        assert (1000, f"floor_id={floor.floor_id}") in slab.get_xdata(APPID_SCAFFOLD)
        assert (1000, "section_id=SOURCE-CUT") in slab.get_xdata(APPID_SCAFFOLD)
    assert floor == original
    checks, errors = [], []
    _verify_section_slab_projection(document=doc, file_name="A-ARCH.dxf",
        composition={"floors": [asdict(floor)], "section_lines": [asdict(cut)]},
        tolerance_mm=1, checks=checks, errors=errors)
    assert not errors, errors
    assert all(check["pass"] for check in checks)
    if actual:
        actual[0].dxf.invisible = 1
        checks, errors = [], []
        _verify_section_slab_projection(document=doc, file_name="A-ARCH.dxf",
            composition={"floors": [asdict(floor)], "section_lines": [asdict(cut)]},
            tolerance_mm=1, checks=checks, errors=errors)
        assert any(":section_slab_projection:" in row["check"] and not row["pass"] for row in checks)


@pytest.mark.parametrize("height", [None, 0, -1, True, float("nan"), float("inf")])
def test_section_never_supplies_a_missing_wall_height(height):
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    source = _architectural_input().dxf_composition
    source.floors[0].wall_segments[0]["height_mm"] = height
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="height/level"):
        draw_section_views(doc.modelspace(), source.floors, None, None, source.section_lines,
                           offset_x=0, offset_y=0, audit_tag="local-section")
    assert len(doc.modelspace()) == 0


@pytest.mark.parametrize("direction", ["normal", "reverse", "oblique", "parallel"])
def test_section_wall_cut_respects_source_thickness_start_offset_and_void(direction):
    from dataclasses import asdict
    from app.services.generators.cad_truth_gate import (
        _verify_section_cut_poche,
        _verify_section_host_projection,
    )
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    floor = deepcopy(_architectural_input().dxf_composition.floors[0])
    wall = floor.wall_segments[0]
    wall.update(start_x_mm=0, start_y_mm=0, end_x_mm=8000, end_y_mm=0,
                thickness_mm=80, height_mm=2800)
    opening = floor.openings[0]
    opening.update(host_wall_segment_id=wall["id"], position_along_wall_mm=2400,
                   width_mm=1200, sill_height_mm=900, height_mm=1200)
    floor.wall_segments, floor.openings = [wall], [opening]
    if direction == "normal":
        start, end, span, aperture_span = (3500, -1000), (3500, 1000), (960, 1040), (960, 1040)
    elif direction == "reverse":
        start, end, span, aperture_span = (3500, 1000), (3500, -1000), (960, 1040), (960, 1040)
    elif direction == "oblique":
        from math import sqrt
        start, end = (2500, -1000), (4500, 1000)
        span = aperture_span = (960*sqrt(2), 1040*sqrt(2))
    else:
        start, end, span, aperture_span = (-1000, 0), (9000, 0), (1000, 9000), (3400, 4600)
    cut = DXFSectionLineInput(section_id="HOST-CUT", start_x_mm=start[0], start_y_mm=start[1],
        end_x_mm=end[0], end_y_mm=end[1], view_direction="NORTH", source_status="calculated")
    source = deepcopy(floor)
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    for name in ("A-ELEV", "A-ANNO", "A-WALL", "A-WIND"):
        doc.layers.new(name)
    draw_section_views(doc.modelspace(), [floor], None, None, [cut],
                       offset_x=2000, offset_y=1000, audit_tag="local-host-cut")
    ground = _entities_with_xdata(doc, "SECTION_GROUND")[0]
    contours = _entities_with_xdata(doc, "SECTION_WALL")
    apertures = _entities_with_xdata(doc, "SECTION_OPENING")
    assert len(apertures) == 1
    assert "projection_status=cut" in _xdata(apertures[0])
    def local(entity):
        return [(x-ground.dxf.start.x, y-ground.dxf.start.y) for x, y in entity.get_points("xy")]
    points = local(apertures[0])
    assert min(p[0] for p in points) == pytest.approx(aperture_span[0])
    assert max(p[0] for p in points) == pytest.approx(aperture_span[1])
    assert min(p[1] for p in points) == pytest.approx(900)
    assert max(p[1] for p in points) == pytest.approx(2100)
    # Measure area and aperture intersections independently of the projection helper.
    total_area = 0
    for contour in contours:
        points = local(contour)
        left, right = min(p[0] for p in points), max(p[0] for p in points)
        bottom, top = min(p[1] for p in points), max(p[1] for p in points)
        assert contour.closed and len(points) == 4
        assert left >= span[0] - 1e-6 and right <= span[1] + 1e-6
        overlap = max(0, min(right, aperture_span[1])-max(left, aperture_span[0]))
        overlap *= max(0, min(top, 2100)-max(bottom, 900))
        assert overlap <= 1e-6, "wall material fills the source aperture"
        total_area += (right-left)*(top-bottom)
    assert total_area == pytest.approx((span[1]-span[0])*2800-(aperture_span[1]-aperture_span[0])*1200)
    assert floor == source
    from ezdxf import bbox
    ffl = next(row for row in _entities_with_xdata(doc, "SECTION_LEVEL") if row.dxftype() == "TEXT")
    assert bbox.extents([ffl]).extmax.x < ground.dxf.start.x - 250
    composition = {"floors": [asdict(floor)], "section_lines": [asdict(cut)]}
    checks, errors = [], []
    _verify_section_host_projection(document=doc, file_name="A-ARCH.dxf", composition=composition,
        tolerance_mm=1, checks=checks, errors=errors)
    assert not errors, errors
    _verify_section_cut_poche(document=doc, file_name="A-ARCH.dxf", checks=checks, errors=errors)
    assert not errors, errors
    assert len(_entities_with_xdata(doc, "SECTION_WALL_POCHE")) == len(contours)
    # Actual fill paths must also preserve the independently measured opening void.
    for fill in _entities_with_xdata(doc, "SECTION_WALL_POCHE"):
        points = [(x-ground.dxf.start.x, y-ground.dxf.start.y)
                  for x, y, *_ in fill.paths[0].vertices]
        overlap = max(0, min(max(p[0] for p in points), aperture_span[1])
                      - max(min(p[0] for p in points), aperture_span[0]))
        overlap *= max(0, min(max(p[1] for p in points), 2100)
                       - max(min(p[1] for p in points), 900))
        assert overlap <= 1e-6, "cut poche fills the source aperture"
    for action in ("missing", "fill_void", "hidden", "frozen", "duplicate", "wrong_source",
                   "white", "transparent", "curved_boundary"):
        stream = io.StringIO()
        doc.write(stream)
        changed = ezdxf.read(io.StringIO(stream.getvalue()))
        fill = _entities_with_xdata(changed, "SECTION_WALL_POCHE")[0]
        if action == "missing":
            changed.modelspace().delete_entity(fill)
        elif action == "fill_void":
            fill.paths[0].vertices = [(x, y, 0) for x, y in apertures[0].get_points("xy")]
        elif action == "hidden":
            fill.dxf.invisible = 1
        elif action == "frozen":
            changed.layers.get(fill.dxf.layer).freeze()
        elif action == "duplicate":
            changed.modelspace().add_entity(fill.copy())
        elif action == "white":
            fill.dxf.true_color = 0xFFFFFF
        elif action == "transparent":
            fill.transparency = 1.0
        elif action == "curved_boundary":
            x, y, _ = fill.paths[0].vertices[0]
            fill.paths[0].vertices[0] = (x, y, 0.5)
        else:
            fill.set_xdata(APPID_SCAFFOLD, [(tag.code,
                "wall_id=forged-host" if str(tag.value).startswith("wall_id=") else tag.value)
                for tag in fill.get_xdata(APPID_SCAFFOLD)])
        checks, errors = [], []
        _verify_section_cut_poche(document=changed, file_name="A-ARCH.dxf", checks=checks, errors=errors)
        assert errors and any(not row["pass"] for row in checks), action
    for action in ("fill_void", "thickness", "shift_opening", "hidden", "wrong_host", "duplicate"):
        copy = io.StringIO()
        doc.write(copy)
        corrupt = ezdxf.read(io.StringIO(copy.getvalue()))
        wall_entity = _entities_with_xdata(corrupt, "SECTION_WALL")[0]
        aperture = _entities_with_xdata(corrupt, "SECTION_OPENING")[0]
        if action == "fill_void":
            material = corrupt.modelspace().add_lwpolyline(list(aperture.get_points("xy")), close=True,
                dxfattribs={"layer": "A-WALL"})
            material.set_xdata(APPID_SCAFFOLD, wall_entity.get_xdata(APPID_SCAFFOLD))
        elif action == "thickness":
            wall_entity.translate(25, 0, 0)
        elif action == "shift_opening":
            aperture.translate(25, 0, 0)
        elif action == "hidden":
            aperture.dxf.invisible = 1
        elif action == "wrong_host":
            tags = [(tag.code, "wall_id=forged-host" if str(tag.value).startswith("wall_id=") else tag.value)
                    for tag in aperture.get_xdata(APPID_SCAFFOLD)]
            aperture.set_xdata(APPID_SCAFFOLD, tags)
        else:
            corrupt.modelspace().add_entity(aperture.copy())
        checks, errors = [], []
        _verify_section_host_projection(document=corrupt, file_name="A-ARCH.dxf", composition=composition,
            tolerance_mm=1, checks=checks, errors=errors)
        assert any(":section_host_projection:" in row["check"] and not row["pass"] for row in checks), action


@pytest.mark.parametrize("field,value", [("thickness_mm", None), ("thickness_mm", 0),
    ("thickness_mm", -1), ("thickness_mm", True), ("thickness_mm", float("nan")),
    ("position_along_wall_mm", -1), ("position_along_wall_mm", 7900),
    ("sill_height_mm", -1), ("height_mm", 9000)])
def test_section_invalid_host_geometry_fails_before_emitting_entities(field, value):
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    source = deepcopy(_architectural_input().dxf_composition)
    row = source.floors[0].wall_segments[0] if field == "thickness_mm" else source.floors[0].openings[0]
    row[field] = value
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="[Ss]ection|[Oo]pening"):
        draw_section_views(doc.modelspace(), source.floors, None, None, source.section_lines,
                           offset_x=0, offset_y=0, audit_tag="local-invalid-host")
    assert not list(doc.modelspace())


@pytest.mark.parametrize("depth_present", [False, True])
@pytest.mark.parametrize("orientation", ["normal", "reverse", "oblique", "collinear"])
def test_section_joinery_requires_owned_depth_and_draws_actual_component_cuts(depth_present, orientation):
    from dataclasses import asdict
    from app.services.calculators.opening_layout import OpeningAssemblyProfile
    from app.services.generators.cad_truth_gate import _verify_section_joinery
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    floor = deepcopy(_architectural_input().dxf_composition.floors[0])
    wall = floor.wall_segments[0]
    opening = floor.openings[0]
    wall.update(thickness_mm=150)
    opening.update(position_along_wall_mm=2400, width_mm=1200, height_mm=1200, sill_height_mm=900)
    opening["properties"] = {"assembly_profile": OpeningAssemblyProfile(
        "owned-window-face", "window", 40, 25, 50, 2, True).as_dict()}
    if depth_present:
        profile = {"schema": "scaffold.opening_section_assembly/1", "profile_id": "owned-window-section",
            "opening_type": "window", "frame_depth_mm": 100.0, "sash_depth_mm": 60.0,
            "infill_depth_mm": 4.0, "center_offset_mm": 10.0, "source_status": "explicit_design_input",
            "source_rule": "local-owned-input", "units": "mm"}
        profile["checksum"] = hashlib.sha256(json.dumps(profile, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        opening["properties"]["section_assembly_profile"] = profile
    floor.wall_segments, floor.openings = [wall], [opening]
    start, end = {"normal": ((2700, -1000), (2700, 1000)),
        "reverse": ((2700, 1000), (2700, -1000)), "oblique": ((1700, -1000), (3700, 1000)),
        "collinear": ((2000, 10), (4000, 10))}[orientation]
    cut = DXFSectionLineInput(section_id="OWNED-SECTION", start_x_mm=start[0], start_y_mm=start[1],
        end_x_mm=end[0], end_y_mm=end[1], view_direction="NORTH", source_status="calculated")
    original = deepcopy(floor)
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    for name in ("A-ELEV", "A-ANNO", "A-WALL", "A-WIND"):
        doc.layers.new(name)
    views = draw_section_views(doc.modelspace(), [floor], None, None, [cut],
                              offset_x=2000, offset_y=1000, audit_tag="local-owned-section")
    components = _entities_with_xdata(doc, "SECTION_JOINERY_COMPONENT")
    gaps = _entities_with_xdata(doc, "SECTION_OPENING_ASSEMBLY_GAP")
    if not depth_present:
        assert not components and len(gaps) == 1
        assert "section assembly missing" in gaps[0].dxf.text
        assert views[0].source_status == "needs_data"
    else:
        assert not gaps and components
        ground = _entities_with_xdata(doc, "SECTION_GROUND")[0]
        measured = []
        for entity in components:
            tags = dict(text.split("=", 1) for text in _xdata(entity) if "=" in text)
            points = [(x-ground.dxf.start.x, y-ground.dxf.start.y) for x, y in entity.get_points("xy")]
            measured.append((tags["component"], min(p[0] for p in points), min(p[1] for p in points),
                max(p[0] for p in points), max(p[1] for p in points)))
        if orientation == "normal":
            assert sorted(measured) == sorted([("frame", 960, 900, 1060, 940),
                ("frame", 960, 2060, 1060, 2100), ("sash", 980, 940, 1040, 965),
                ("sash", 980, 2035, 1040, 2060), ("infill", 1008, 965, 1012, 2035)])
        assert all(entity.closed for entity in components)
    assert floor == original
    composition = {"floors": [asdict(floor)], "section_lines": [asdict(cut)]}
    checks, errors = [], []
    _verify_section_joinery(document=doc, file_name="A-ARCH.dxf", composition=composition,
        tolerance_mm=.01, checks=checks, errors=errors)
    assert not errors, errors
    stream = io.StringIO()
    doc.write(stream)
    actions = ("delete", "move", "thickness", "wrong_component", "false_profile", "hidden", "duplicate", "curved") if depth_present else (
        "delete", "hidden", "wrong_source", "false_gap_text")
    for action in actions:
        corrupt = ezdxf.read(io.StringIO(stream.getvalue()))
        entity = _entities_with_xdata(corrupt, "SECTION_JOINERY_COMPONENT" if depth_present else "SECTION_OPENING_ASSEMBLY_GAP")[0]
        if action == "delete":
            corrupt.modelspace().delete_entity(entity)
        elif action == "hidden":
            entity.dxf.invisible = 1
        elif action == "move":
            entity.translate(100, 0, 0)
        elif action == "duplicate":
            corrupt.modelspace().add_entity(entity.copy())
        elif action in {"thickness", "curved"}:
            entity.set_points([(x+40 if action == "thickness" and i in (1, 2) else x, y,
                .2 if action == "curved" and i == 0 else bulge)
                for i, (x, y, bulge) in enumerate(entity.get_points("xyb"))], format="xyb")
        elif action == "false_gap_text":
            entity.dxf.text = "All assemblies verified"
        else:
            key = {"wrong_component": "component", "false_profile": "depth_profile_checksum", "wrong_source": "opening_id"}[action]
            entity.set_xdata(APPID_SCAFFOLD, [(tag.code, f"{key}=false-input" if str(tag.value).startswith(key+"=") else tag.value)
                                             for tag in entity.get_xdata(APPID_SCAFFOLD)])
        checks, errors = [], []
        _verify_section_joinery(document=corrupt, file_name="A-ARCH.dxf", composition=composition,
            tolerance_mm=.01, checks=checks, errors=errors)
        assert any(":section_joinery:" in row["check"] and not row["pass"] for row in checks), action


@pytest.mark.parametrize("field,value", [("frame_depth_mm", 200), ("sash_depth_mm", 120),
    ("infill_depth_mm", 80), ("center_offset_mm", 40), ("center_offset_mm", True),
    ("frame_depth_mm", float("nan")), ("checksum", "0"*64)])
def test_section_joinery_rejects_invalid_owned_depth_before_partial_entities(field, value):
    from app.services.calculators.opening_layout import OpeningAssemblyProfile, OpeningSectionAssemblyProfile
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    source = _architectural_input().dxf_composition
    opening = source.floors[0].openings[0]
    profile = OpeningSectionAssemblyProfile("owned-depth", "window", 100, 60, 4, 10,
        "explicit_design_input", "local-owned-input").as_dict()
    profile[field] = value
    if field != "checksum":
        profile["checksum"] = hashlib.sha256(json.dumps({key: val for key, val in profile.items() if key != "checksum"},
            sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    opening["properties"] = {"assembly_profile": OpeningAssemblyProfile(
        "owned-face", "window", 40, 25, 50, 2, True).as_dict(), "section_assembly_profile": profile}
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="(?i)section assembly"):
        draw_section_views(doc.modelspace(), source.floors, None, None, source.section_lines,
                           offset_x=0, offset_y=0, audit_tag="local-invalid-depth")
    assert not list(doc.modelspace())


@pytest.mark.parametrize("thickness", [None, 0, -1, True, float("nan"), float("inf")])
def test_section_missing_or_invalid_slab_source_is_not_fabricated(thickness):
    from dataclasses import asdict
    from app.services.generators.cad_truth_gate import _verify_section_slab_projection
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    source = _architectural_input().dxf_composition
    source.floors[0].slab_thickness_mm = thickness
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    for name in ("A-ELEV", "A-ANNO", "A-WALL"):
        doc.layers.new(name)
    if thickness is None or thickness == 0:
        draw_section_views(doc.modelspace(), [source.floors[0]], None, None, source.section_lines,
                           offset_x=0, offset_y=0, audit_tag="local-section")
        assert not _entities_with_xdata(doc, "SECTION_SLAB")
        assert len(_entities_with_xdata(doc, "SECTION_SLAB_GAP")) == len(source.section_lines)
        assert all("source incomplete" in note.dxf.text for note in _entities_with_xdata(doc, "SECTION_SLAB_GAP"))
        composition = {"floors": [asdict(source.floors[0])],
                       "section_lines": [asdict(cut) for cut in source.section_lines]}
        checks, errors = [], []
        _verify_section_slab_projection(document=doc, file_name="A-ARCH.dxf", composition=composition,
            tolerance_mm=1, checks=checks, errors=errors)
        assert not errors, errors
        doc.modelspace().delete_entity(_entities_with_xdata(doc, "SECTION_SLAB_GAP")[0])
        checks, errors = [], []
        _verify_section_slab_projection(document=doc, file_name="A-ARCH.dxf", composition=composition,
            tolerance_mm=1, checks=checks, errors=errors)
        assert any(":section_slab_projection:" in row["check"] and not row["pass"] for row in checks)
    else:
        with pytest.raises(ValueError, match="thickness"):
            draw_section_views(doc.modelspace(), source.floors, None, None, source.section_lines,
                               offset_x=0, offset_y=0, audit_tag="local-section")
        assert len(doc.modelspace()) == 0


def test_section_outside_frozen_roof_does_not_invent_a_profile():
    from app.services.generators.dxf_section_elevation_views import draw_section_views
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="hip_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    roof = DXFRoofInput(planes=[{"id": "R1", "vertices": [point[:2] for point in solved["boundary_mm"]],
                               "properties": {"solved_geometry": solved}}])
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    cut = DXFSectionLineInput(section_id="OUT", start_x_mm=-1000, start_y_mm=7000,
                              end_x_mm=9000, end_y_mm=7000, view_direction="NORTH")
    draw_section_views(doc.modelspace(), _architectural_input().dxf_composition.floors,
                       roof, None, [cut], offset_x=0, offset_y=0, audit_tag="local-unit")
    assert not _entities_with_xdata(doc, "SECTION_ROOF_PROFILE")


@pytest.mark.parametrize("view", ["elevation", "section"])
def test_frozen_roof_projection_rejects_corruption_even_if_legacy_levels_exist(view):
    from app.services.generators.dxf_section_elevation_views import draw_section_views, draw_elevation_views
    source = _architectural_input().dxf_composition
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="hip_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    plane = {"id": "R1", "vertices": [point[:2] for point in solved["boundary_mm"]],
             "eave_elevation_mm": 6000, "ridge_elevation_mm": 8000,
             "properties": {"solved_geometry": solved}}
    solved["faces"][0]["vertices_mm"][0][2] += 500
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="checksum"):
        if view == "elevation":
            draw_elevation_views(doc.modelspace(), source.floors, DXFRoofInput(planes=[plane]),
                                 offset_x=0, offset_y=0, audit_tag="local-unit")
        else:
            draw_section_views(doc.modelspace(), source.floors, DXFRoofInput(planes=[plane]),
                               source.footings, source.section_lines, offset_x=0, offset_y=0, audit_tag="local-unit")


@pytest.mark.parametrize("mutation", ["checksum", "units", "boundary"])
@pytest.mark.asyncio
async def test_roof_pdf_rejects_broken_binding_instead_of_old_renderer(mutation):
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (10000, 0), (10000, 6000), (0, 6000)],
        roof_type="hip_roof", slope_deg=30, eave_elevation_mm=6000, overhang_mm=0,
    )
    boundary = [tuple(value/1000 for value in point) for point in solved["boundary_mm"]]
    if mutation == "checksum":
        solved["faces"][0]["vertices_mm"][0][0] += 1000
    elif mutation == "units":
        solved["units"]["coordinates"] = "m"
        payload = {key: value for key, value in solved.items() if key != "geometry_sha256"}
        solved["geometry_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
    else:
        boundary[0] = (float("nan"), 0, 6)
    roof = RoofPlane(plane_label="R1", boundary_vertices=boundary, solved_geometry=solved)
    with pytest.raises(ValueError, match="(checksum|units|boundary)"):
        await RoofPlanGenerator().generate(GeneratorInput(
            project_id=uuid.uuid4(), design_run_id=uuid.uuid4(), spec_version=1,
            project_code="ROOF-TAMPER-UNIT", project_name="Roof tamper unit",
            geometry_data=GeometryData(roof_planes=[roof]),
        ))


def _stable_uuid(label: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"scaffold-phase28:{label}")


@pytest.mark.parametrize(
    "swing_fields",
    ({}, {"swing_side": "left", "swing_direction": "sliding"}),
)
def test_door_without_source_proven_swing_does_not_draw_invented_leaf_or_arc(
    swing_fields: dict[str, str],
) -> None:
    document = ezdxf.new("R2010")
    document.appids.add(APPID_SCAFFOLD)
    wall = {
        "id": "W-01",
        "start_x_mm": 0.0,
        "start_y_mm": 0.0,
        "end_x_mm": 4000.0,
        "end_y_mm": 0.0,
        "thickness_mm": 150.0,
    }
    opening = {
        "id": "D-01",
        "opening_type": "door",
        "host_wall_segment_id": "W-01",
        "position_along_wall_mm": 1000.0,
        "width_mm": 900.0,
        **swing_fields,
    }
    OpeningContributor().contribute(
        document.modelspace(), [opening], [wall], 0.0, 0.0, "audit=test",
    )

    door_entities = [
        entity for entity in document.modelspace() if entity.dxf.layer == "A-DOOR"
    ]
    assert [entity.dxftype() for entity in door_entities] == ["LINE"]
    assert (door_entities[0].dxf.start.x, door_entities[0].dxf.end.x) == (
        1000.0,
        1900.0,
    )
    assert (1000, "swing_status=needs_engineer_input") in door_entities[0].get_xdata(
        APPID_SCAFFOLD
    )


def _source_ref(table: str, source_id: object) -> dict[str, str]:
    return {
        "source_table": table,
        "source_id": str(source_id),
        "source_model_hash": "phase28-source-model-v1",
    }


def _architectural_input(
    *,
    second_floor_level_mm: float = 3_200.0,
    opening_width_mm: float = 1_200.0,
    ridge_elevation_mm: float = 8_400.0,
    include_section: bool = True,
) -> GeneratorInput:
    project_id = _stable_uuid("project")
    floors: list[DXFFloorInput] = []
    devices: list[DXFDeviceInput] = []
    ground_south_wall_id = _stable_uuid("floor-1-wall-south")

    for floor_number, level_z_mm in (
        (1, 0.0),
        (2, second_floor_level_mm),
    ):
        room_id = _stable_uuid(f"floor-{floor_number}-room")
        wall_rows: list[dict[str, object]] = []
        wall_specs = (
            ("south", 0.0, 0.0, 8_000.0, 0.0),
            ("east", 8_000.0, 0.0, 8_000.0, 6_000.0),
            ("north", 8_000.0, 6_000.0, 0.0, 6_000.0),
            ("west", 0.0, 6_000.0, 0.0, 0.0),
        )
        for name, start_x, start_y, end_x, end_y in wall_specs:
            wall_id = _stable_uuid(f"floor-{floor_number}-wall-{name}")
            wall_rows.append(
                {
                    "id": wall_id,
                    "room_id": room_id,
                    "start_x_mm": start_x,
                    "start_y_mm": start_y,
                    "end_x_mm": end_x,
                    "end_y_mm": end_y,
                    "thickness_mm": 150.0,
                    "height_mm": 2_800.0,
                    "is_exterior": True,
                    "source_status": "calculated",
                    "source_ref": _source_ref("bim.wall_segments", wall_id),
                }
            )

        south_wall_id = _stable_uuid(f"floor-{floor_number}-wall-south")
        opening_id = _stable_uuid(f"floor-{floor_number}-opening-south")
        door_id = _stable_uuid(f"floor-{floor_number}-door-east")
        east_wall_id = _stable_uuid(f"floor-{floor_number}-wall-east")
        circuit_id = _stable_uuid(f"floor-{floor_number}-lighting-circuit")
        light_id = _stable_uuid(f"floor-{floor_number}-ceiling-light")
        switch_id = _stable_uuid(f"floor-{floor_number}-light-switch")
        devices.extend(
            [
                DXFDeviceInput(
                    id=light_id,
                    device_type="ceiling_light",
                    mounting="ceiling",
                    x_mm=4_000.0,
                    y_mm=3_000.0,
                    z_mm=level_z_mm + 2_700.0,
                    label=f"L{floor_number}-01",
                    floor_number=floor_number,
                    source_status="calculated",
                    circuit_id=str(circuit_id),
                    phase="A",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=18.0,
                    room_id=str(room_id),
                    catalog_ref="LUM-LED-18W",
                    source_ref=_source_ref(
                        "bim.electrical_device_placements", light_id
                    ),
                ),
                DXFDeviceInput(
                    id=switch_id,
                    device_type="light_switch",
                    mounting="wall",
                    x_mm=300.0,
                    y_mm=300.0,
                    z_mm=level_z_mm + 1_200.0,
                    label=f"SW{floor_number}-01",
                    floor_number=floor_number,
                    source_status="calculated",
                    circuit_id=str(circuit_id),
                    phase="A",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=18.0,
                    room_id=str(room_id),
                    host_wall_segment_id=str(south_wall_id),
                    mounting_height_mm=1_200.0,
                    catalog_ref="SW-1G-1W",
                    properties={"controlled_device_ids": [str(light_id)]},
                    source_ref=_source_ref(
                        "bim.electrical_device_placements", switch_id
                    ),
                ),
            ]
        )
        floors.append(
            DXFFloorInput(
                floor_id=_stable_uuid(f"floor-{floor_number}"),
                floor_number=floor_number,
                level_z_mm=level_z_mm,
                footprint=[
                    (0.0, 0.0),
                    (8_000.0, 0.0),
                    (8_000.0, 6_000.0),
                    (0.0, 6_000.0),
                ],
                rooms=[
                    {
                        "id": room_id,
                        "name": f"Open Plan F{floor_number}",
                        "room_type": "living_room",
                        "boundary_vertices": [
                            (0.0, 0.0),
                            (8_000.0, 0.0),
                            (8_000.0, 6_000.0),
                            (0.0, 6_000.0),
                        ],
                        "area_m2": 48.0,
                        "source_status": "calculated",
                        "source_ref": _source_ref("bim.rooms", room_id),
                    }
                ],
                wall_segments=wall_rows,
                openings=[
                    {
                        "id": opening_id,
                        "room_id": room_id,
                        "host_wall_segment_id": south_wall_id,
                        "opening_type": "window",
                        "width_mm": opening_width_mm,
                        "height_mm": 1_200.0,
                        "sill_height_mm": 900.0,
                        "position_along_wall_mm": 2_400.0,
                        "source_status": "calculated",
                        "source_ref": _source_ref("bim.openings", opening_id),
                    },
                    {
                        "id": door_id,
                        "room_id": room_id,
                        "host_wall_segment_id": east_wall_id,
                        "opening_type": "door",
                        "width_mm": 900.0,
                        "height_mm": 2_100.0,
                        "sill_height_mm": 0.0,
                        "position_along_wall_mm": 2_400.0,
                        "swing_direction": "inward",
                        "swing_side": "left",
                        "source_status": "calculated",
                        "source_ref": _source_ref("bim.openings", door_id),
                    },
                ],
                slab_thickness_mm=150.0,
            )
        )

    section_lines = []
    if include_section:
        section_lines.extend(
            (
                DXFSectionLineInput(
                    section_id="A-A",
                    start_x_mm=3_000.0,
                    start_y_mm=-500.0,
                    end_x_mm=3_000.0,
                    end_y_mm=6_500.0,
                    view_direction="NORTH",
                    source_status="calculated",
                    source_ref=_source_ref("bim.section_lines", "A-A"),
                ),
                DXFSectionLineInput(
                    section_id="B-B",
                    start_x_mm=-500.0,
                    start_y_mm=3_000.0,
                    end_x_mm=8_500.0,
                    end_y_mm=3_000.0,
                    view_direction="EAST",
                    source_status="calculated",
                    source_ref=_source_ref("bim.section_lines", "B-B"),
                ),
            )
        )

    composition = DXFCompositionInput(
        building_id=project_id,
        profile="phase28-architectural-source-test",
        floor_count=2,
        stair_shaft=None,
        riser_zones=[],
        source_status="calculated",
        floors=floors,
        devices=devices,
        site_boundary=DXFSiteBoundaryInput(
            vertices=[
                (-2_000.0, -3_000.0),
                (12_000.0, -3_000.0),
                (12_000.0, 10_000.0),
                (-2_000.0, 10_000.0),
            ],
            road_frontage_edges=[(0, 1)],
            road_frontages=[
                {
                    "road_id": "road-south",
                    "start_vertex_index": 0,
                    "end_vertex_index": 1,
                    "road_name": "PUBLIC ROAD",
                    "road_width_m": 6.0,
                    "source_status": "user_provided",
                    "source_ref": {
                        "source_path": "spec_json.site.road_frontage",
                        "source_id": "road-south",
                    },
                }
            ],
            utility_connections=[
                {
                    "feature_id": "water-meter-1",
                    "feature_type": "water_meter",
                    "label": "WATER METER",
                    "x_mm": -1_500.0,
                    "y_mm": -2_500.0,
                    "source_status": "user_provided",
                }
            ],
            access_points=[
                {
                    "feature_id": "vehicle-gate-1",
                    "feature_type": "vehicle_gate",
                    "label": "VEHICLE ACCESS",
                    "x_mm": 7_000.0,
                    "y_mm": -3_000.0,
                    "source_status": "user_provided",
                }
            ],
            drainage_routes=[
                {
                    "feature_id": "site-drain-1",
                    "feature_type": "storm_drain",
                    "label": "SITE DRAIN TO PUBLIC DRAIN",
                    "points": [
                        (10_500.0, 8_000.0),
                        (10_500.0, -2_000.0),
                        (11_500.0, -3_000.0),
                    ],
                    "source_status": "user_provided",
                }
            ],
            setback_rules={
                "front_m": 3.0,
                "rear_m": 2.0,
                "left_m": 1.5,
                "right_m": 1.5,
            },
            source_status="user_provided",
            source_ref=_source_ref("bim.site_boundary_vertices", "site-1"),
        ),
        roof=DXFRoofInput(
            planes=[
                {
                    "id": _stable_uuid("roof-1"),
                    "label": "R1",
                    "roof_type_code": "hip_roof",
                    "slope_deg": 30.0,
                    "slope_direction_deg": 90.0,
                    "overhang_mm": 600.0,
                    "material": "concrete_tile",
                    "eave_elevation_mm": 6_200.0,
                    "ridge_elevation_mm": ridge_elevation_mm,
                    "vertices": [
                        (-600.0, -600.0),
                        (8_600.0, -600.0),
                        (8_600.0, 6_600.0),
                        (-600.0, 6_600.0),
                    ],
                    "properties": {"drainage_type": "gutter_downspout"},
                    "downspout_positions": [
                        (-450.0, -450.0),
                        (8_450.0, -450.0),
                        (8_450.0, 6_450.0),
                        (-450.0, 6_450.0),
                    ],
                    "source_status": "calculated",
                    "source_ref": _source_ref("bim.roof_planes", "roof-1"),
                }
            ]
        ),
        footings=DXFFootingInput(
            footings=[
                {
                    "id": _stable_uuid("footing-1"),
                    "wall_segment_id": ground_south_wall_id,
                    "width_mm": 800.0,
                    "length_mm": 800.0,
                    "depth_mm": 700.0,
                    "source_status": "calculated",
                    "source_ref": _source_ref("bim.footings", "footing-1"),
                }
            ]
        ),
        section_lines=section_lines,
    )
    return GeneratorInput(
        project_id=project_id,
        project_name="Phase 28 Source House",
        project_code="P28-ARCH-DXF",
        spec_id=_stable_uuid("spec"),
        design_run_id=_stable_uuid("design-run"),
        export_id=_stable_uuid(
            f"export-{second_floor_level_mm}-{opening_width_mm}-{ridge_elevation_mm}-{include_section}"
        ),
        spec_version=1,
        spec_json={"architecture": {"ceiling_height_m": 2.7}},
        dxf_composition=composition,
    )


def _recessed_architectural_input() -> GeneratorInput:
    source = _architectural_input()
    upper = source.dxf_composition.floors[1]
    upper.footprint = [(1000, 1000), (7000, 1000), (7000, 4500), (1000, 4500)]
    for wall, start, end in zip(upper.wall_segments, upper.footprint,
                              upper.footprint[1:]+upper.footprint[:1]):
        wall.update(start_x_mm=start[0], start_y_mm=start[1], end_x_mm=end[0], end_y_mm=end[1])
    upper.rooms[0].update(boundary_vertices=upper.footprint, area_m2=21)
    for device in source.dxf_composition.devices:
        if device.floor_number == 2 and device.device_type == "light_switch":
            device.x_mm = device.y_mm = 1300
    return source


@pytest.mark.asyncio
@pytest.mark.parametrize("orientation", ["north", "east"])
async def test_elevation_pdf_projects_actual_host_spans_on_four_faces_and_two_levels(tmp_path, orientation):
    import copy
    import fitz
    from app.services.generators.elevation_generator import ElevationGenerator

    source = _architectural_input(second_floor_level_mm=3450)
    source.spec_json["front_orientation"] = orientation
    source.dxf_composition.roof = None
    for floor in source.dxf_composition.floors:
        floor.openings = [dict(floor.openings[0], id=f"{wall['id']}-window",
                               host_wall_segment_id=wall["id"], width_mm=1300,
                               position_along_wall_mm=1700)
                          for wall in floor.wall_segments]
    before = copy.deepcopy(source.dxf_composition)
    generated = await ElevationGenerator().generate(source)
    pdf = fitz.open(stream=generated.content, filetype="pdf")
    assert len(pdf) == 4, "PDF ignored frozen facade source"
    points_per_mm = 72 / 25.4
    # This fixture declares access on its local south edge. The front follows
    # the Brief bearing after rotation, while the four local faces keep their order.
    bearings = ("NORTH", "SOUTH", "EAST", "WEST") if orientation == "north" else ("EAST", "WEST", "SOUTH", "NORTH")
    for page, face, role, width in zip(pdf, bearings, ("FRONT", "REAR", "LEFT", "RIGHT"), (8000, 8000, 6000, 6000)):
        text = page.get_text()
        assert f"{role} ELEVATION - {face}" in text and "SCALE 1:50" in text
        rects = [item[1] for path in page.get_drawings() for item in path["items"] if item[0] == "re"]
        walls = [rect for rect in rects if abs(rect.width / points_per_mm - width / 50) < .01
                 and abs(rect.height / points_per_mm - 2800 / 50) < .01]
        apertures = [rect for rect in rects if abs(rect.width / points_per_mm - 1300 / 50) < .01
                     and abs(rect.height / points_per_mm - 1200 / 50) < .01]
        assert len(walls) == len(apertures) == 2
        for wall, aperture in zip(sorted(walls, key=lambda r: -r.y1), sorted(apertures, key=lambda r: -r.y1)):
            assert (aperture.x0 - wall.x0) / points_per_mm == pytest.approx(1700 / 50, abs=.01)
            assert (wall.y1 - aperture.y1) / points_per_mm == pytest.approx(900 / 50, abs=.01)
        levels = sorted(walls, key=lambda r: r.y1)
        assert (levels[1].y1 - levels[0].y1) / points_per_mm == pytest.approx(3450 / 50, abs=.01)
        spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
                 for line in block["lines"] for span in line["spans"]]
        for span in spans:
            assert span["size"] / points_per_mm >= 2.5 - .01
            assert not any(fitz.Rect(span["bbox"]).intersects(rect) for rect in walls), span["text"]
    assert source.dxf_composition == before
    assert generated.metadata["source_status"] != "verified"
    (tmp_path / "elevation-source.pdf").write_bytes(generated.content)


@pytest.mark.asyncio
async def test_elevation_pdf_never_repeats_openings_on_unrelated_faces_or_invents_legacy_hosts():
    import fitz
    from app.services.generators.elevation_generator import ElevationGenerator

    source = _architectural_input()
    source.dxf_composition.roof = None
    generated = await ElevationGenerator().generate(source)
    pdf = fitz.open(stream=generated.content, filetype="pdf")
    assert len(pdf) == 4
    points_per_mm = 72 / 25.4
    inventories = []
    for page in pdf:
        rects = [item[1] for path in page.get_drawings() for item in path["items"] if item[0] == "re"]
        inventories.append(sum(abs(rect.width / points_per_mm - 1200 / 50) < .01
                               and abs(rect.height / points_per_mm - 1200 / 50) < .01 for rect in rects))
    assert inventories == [2, 0, 0, 0]
    source.dxf_composition = None
    source.spec_json = {"openings": [{"opening_type": "window", "width_m": 1.2,
                                       "height_m": 1.2, "position_along_wall_m": 2.4}]}
    legacy = await ElevationGenerator().generate(source)
    assert legacy.metadata["source_status"] == "needs_engineer_input"
    assert "FROZEN_FACADE_SOURCE_MISSING" in legacy.metadata["gaps"]
    assert "FROZEN_FACADE_SOURCE_MISSING" in fitz.open(stream=legacy.content, filetype="pdf")[0].get_text()


@pytest.mark.parametrize("offset_mm,width_mm", [(1250.0, 900.0), (2000.0, 1600.0)])
def test_elevation_openings_use_host_start_end_not_center(offset_mm, width_mm):
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _architectural_input(second_floor_level_mm=3450)
    for floor in source.dxf_composition.floors:
        floor.openings = [
            {"id": _stable_uuid(f"offset-floor-{floor.floor_number}-{name}"),
             "host_wall_segment_id": _stable_uuid(f"floor-{floor.floor_number}-wall-{name}"),
             "opening_type": "window", "position_along_wall_mm": offset_mm,
             "width_mm": width_mm, "height_mm": 1200, "sill_height_mm": 900,
             "source_status": "calculated"}
            for name in ("south", "north", "west", "east")
        ]
    before = deepcopy(source.dxf_composition)
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                         offset_x=12345, offset_y=6789, audit_tag="local-span-truth")
    actual = _entities_with_xdata(doc, "ELEVATION_OPENING")
    assert len(actual) == 8
    for direction in ("SOUTH", "NORTH", "WEST", "EAST"):
        ground = next(entity for entity in _entities_with_xdata(doc, "ELEVATION_GROUND")
                      if f"direction={direction}" in _xdata(entity))
        for floor in source.dxf_composition.floors:
            opening_id = _stable_uuid(f"offset-floor-{floor.floor_number}-{direction.lower()}")
            rectangle = next(entity for entity in actual if f"opening_id={opening_id}" in _xdata(entity))
            coordinates = [(x-ground.dxf.start.x, y-ground.dxf.start.y)
                           for x, y in rectangle.get_points("xy")]
            # Directed source walls and viewing reversal cancel on this fixture;
            # the independently specified aperture is [offset, offset + width].
            assert sorted(set(x for x, _y in coordinates)) == pytest.approx(
                [offset_mm, offset_mm + width_mm], abs=1e-6,
            )
            assert sorted(set(y for _x, y in coordinates)) == pytest.approx(
                [floor.level_z_mm + 900, floor.level_z_mm + 2100], abs=1e-6,
            )
    assert source.dxf_composition == before


@pytest.mark.parametrize("field,value", [
    ("position_along_wall_mm", -100), ("position_along_wall_mm", 7500),
    ("position_along_wall_mm", float("nan")), ("width_mm", float("inf")),
    ("width_mm", 0), ("height_mm", 0), ("sill_height_mm", -100),
    ("height_mm", 2500),
])
def test_elevation_rejects_invalid_opening_before_emitting_partial_facades(field, value):
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _architectural_input()
    source.dxf_composition.floors[1].openings[0][field] = value
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="(?i)opening"):
        draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                             offset_x=0, offset_y=0, audit_tag="local-invalid-span")
    assert len(doc.modelspace()) == 0


def test_elevation_rejects_opening_assigned_to_a_host_on_another_floor():
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _architectural_input()
    source.dxf_composition.floors[1].openings[0]["host_wall_segment_id"] = (
        source.dxf_composition.floors[0].wall_segments[0]["id"]
    )
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="(?i)opening.*floor"):
        draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                             offset_x=0, offset_y=0, audit_tag="local-wrong-host-floor")
    assert len(doc.modelspace()) == 0


@pytest.mark.asyncio
async def test_source_joinery_reaches_real_cad_pdf_and_rejects_erased_details(tmp_path):
    import re
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ContentStream, FloatObject
    from app.services.calculators.opening_layout import OpeningAssemblyProfile, OpeningSectionAssemblyProfile
    from app.services.calculators.roof_geometry import build_roof_edge_trim
    from app.services.generators.cad_truth_gate import (
        build_discipline_cad_truth_report, verify_elevation_pdf_against_cad,
    )
    from app.services.generators.elevation_generator import ElevationGenerator

    source = _architectural_input()
    lower, upper = source.dxf_composition.floors
    for wall in lower.wall_segments:
        wall["height_mm"] = upper.level_z_mm - upper.slab_thickness_mm
    solved = solve_rectangular_roof(footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="hip_roof", slope_deg=20, eave_elevation_mm=6000, overhang_mm=600)
    source.dxf_composition.roof = DXFRoofInput(planes=[{"id": "ROOF-DETAIL", "material": "concrete_tile", "slope_deg": 20,
        "eave_elevation_mm": 6000, "ridge_elevation_mm": solved["ridge_elevation_mm"],
        "source_status": "derived_preliminary", "source_ref": _source_ref("bim.roof_planes", "ROOF-DETAIL"),
        "vertices": [point[:2] for point in solved["boundary_mm"]], "properties": {"solved_geometry": solved,
        "edge_trim": build_roof_edge_trim(solved, fascia_drop_mm=220, source_status="explicit_design_input")}}])
    for floor in source.dxf_composition.floors:
        for opening in floor.openings:
            kind = opening["opening_type"]
            opening["properties"] = {"assembly_profile": OpeningAssemblyProfile(
                f"review-{kind}-v1", kind, 40.0, 25.0, 50.0,
                2 if kind == "window" else 1, kind == "window").as_dict(),
                "section_assembly_profile": OpeningSectionAssemblyProfile(
                    f"review-{kind}-depth-v1", kind, 100.0, 60.0, 4.0 if kind == "window" else 35.0,
                    10.0, "explicit_design_input", "local-owned-review-input").as_dict()}
    result = await DXFGenerator().generate(source)
    pdf = await ElevationGenerator().generate(source)
    (tmp_path / "joinery-package.zip").write_bytes(result.content)
    (tmp_path / "joinery-elevations.pdf").write_bytes(pdf.content)
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    document = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
    frames = _entities_with_xdata(document, "ELEVATION_FRAME_INNER")
    architecture = next(row for row in manifest["cad_package_contract"]["discipline_files"] if row["file_name"] == "A-ARCH.dxf")
    elevation = next(row for row in architecture["sheets"] if row["sheet_id"] == "A-401")
    assert "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT" in elevation["gap_codes"]
    assert "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW" in elevation["gap_codes"]
    assert len(frames) == 4, "Actual contours must contain one source frame per visible opening"
    assert len(_entities_with_xdata(document, "ELEVATION_PANE")) == 4
    assert len(_entities_with_xdata(document, "ELEVATION_RECESS_TONE")) == 8
    assert len(_entities_with_xdata(document, "ELEVATION_ROOF_COVERING")) == 4
    assert len(_entities_with_xdata(document, "ELEVATION_FASCIA")) == 4
    assert len(_entities_with_xdata(document, "ELEVATION_SLAB")) == 8
    good = build_discipline_cad_truth_report(manifest, bundle)
    assert good["verdict"] == "PASS", good["errors"]
    paired = verify_elevation_pdf_against_cad(pdf.content, result.content)
    assert paired["verdict"] == "PASS", [check for check in paired["checks"] if not check["pass"]]
    (tmp_path / "joinery-elevation-truth.json").write_text(json.dumps(paired), encoding="utf-8")
    native_input = tmp_path / "input"
    native_input.mkdir()
    (native_input / "joined-storey-package.zip").write_bytes(result.content)
    (native_input / "package-index.json").write_text(json.dumps({"packages": [{
        "package": "joined-storey-package.zip", "sha256": hashlib.sha256(result.content).hexdigest(),
        "project_id": str(source.project_id), "spec_id": str(source.spec_id),
        "design_run_id": str(source.design_run_id), "export_id": str(source.export_id),
    }]}), encoding="utf-8")
    assert next(row for row in paired["checks"] if row["check"] == "storey_source_readiness")["pass"]
    section_checks = [row for row in good["checks"] if ":section_slab_projection:" in row["check"]]
    assert len(section_checks) == 2 and all(row["pass"] for row in section_checks)
    host_checks = [row for row in good["checks"] if ":section_host_projection:" in row["check"]]
    assert len(host_checks) == 2 and all(row["pass"] for row in host_checks)
    joinery_checks = [row for row in good["checks"] if ":section_joinery:" in row["check"]]
    assert {row["check"].rsplit(":", 1)[-1]: row["evidence"]["expected_components"]
            for row in joinery_checks if row["pass"]} == {"A-A": 6, "B-B": 10}
    assert not _entities_with_xdata(document, "SECTION_OPENING_ASSEMBLY_GAP")
    for action in ("delete", "move", "depth", "wrong_component", "false_profile", "hidden", "viewport_frozen"):
        changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        entity = _entities_with_xdata(changed, "SECTION_JOINERY_COMPONENT")[0]
        if action == "delete":
            changed.modelspace().delete_entity(entity)
        elif action == "move":
            entity.translate(100, 0, 0)
        elif action == "depth":
            entity.set_points([(x+40 if i in (1, 2) else x, y)
                               for i, (x, y) in enumerate(entity.get_points("xy"))], format="xy")
        elif action == "hidden":
            entity.dxf.invisible = 1
        elif action == "viewport_frozen":
            tags = dict(text.split("=", 1) for text in _xdata(entity) if "=" in text)
            viewport = next(row for row in changed.layouts.get(tags["cad_sheet_id"]).query("VIEWPORT") if row.dxf.id > 1)
            viewport.freeze(entity.dxf.layer)
        else:
            key = "component" if action == "wrong_component" else "depth_profile_checksum"
            entity.set_xdata(APPID_SCAFFOLD, [(tag.code, f"{key}=false-source" if str(tag.value).startswith(key+"=") else tag.value)
                                            for tag in entity.get_xdata(APPID_SCAFFOLD)])
        stream = io.StringIO()
        changed.write(stream)
        bad = build_discipline_cad_truth_report(manifest, {**bundle, "A-ARCH.dxf": stream.getvalue().encode()})
        assert any(":section_joinery:" in row["check"] and not row["pass"] for row in bad["checks"]), action
    for action in ("fill_void", "thickness", "move_opening", "wrong_floor", "delete_wall", "hidden", "viewport_frozen"):
        changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        aperture = _entities_with_xdata(changed, "SECTION_OPENING")[0]
        opening_tags = _xdata(aperture)
        wall_entity = next(row for row in _entities_with_xdata(changed, "SECTION_WALL")
            if any(tag.startswith("wall_id=") and tag in _xdata(row) for tag in opening_tags)
            and any(tag.startswith("section_id=") and tag in _xdata(row) for tag in opening_tags))
        if action == "fill_void":
            entity = changed.modelspace().add_lwpolyline(list(aperture.get_points("xy")), close=True,
                dxfattribs={"layer": wall_entity.dxf.layer})
            entity.set_xdata(APPID_SCAFFOLD, wall_entity.get_xdata(APPID_SCAFFOLD))
        elif action == "thickness":
            wall_entity.translate(100, 0, 0)
        elif action == "move_opening":
            aperture.translate(100, 0, 0)
        elif action == "wrong_floor":
            aperture.set_xdata(APPID_SCAFFOLD, [(tag.code, "floor_id=wrong-floor" if str(tag.value).startswith("floor_id=") else tag.value)
                                               for tag in aperture.get_xdata(APPID_SCAFFOLD)])
        elif action == "delete_wall":
            changed.modelspace().delete_entity(wall_entity)
        elif action == "hidden":
            aperture.dxf.invisible = 1
        else:
            sheet_id = next(tag.split("=", 1)[1] for tag in opening_tags if tag.startswith("cad_sheet_id="))
            viewport = next(row for row in changed.layouts.get(sheet_id).query("VIEWPORT") if row.dxf.id > 1)
            viewport.freeze(aperture.dxf.layer)
        stream = io.StringIO()
        changed.write(stream)
        bad = build_discipline_cad_truth_report(manifest, {**bundle, "A-ARCH.dxf": stream.getvalue().encode()})
        assert any(":section_host_projection:" in row["check"] and not row["pass"] for row in bad["checks"]), action
    for action in ("delete", "extent", "thickness", "duplicate", "wrong_section", "wrong_floor", "curved", "hidden", "viewport_frozen"):
        changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        entity = _entities_with_xdata(changed, "SECTION_SLAB")[0]
        if action == "delete":
            changed.modelspace().delete_entity(entity)
        elif action == "duplicate":
            changed.modelspace().add_entity(entity.copy())
        elif action in {"wrong_section", "wrong_floor"}:
            key = "section_id" if action == "wrong_section" else "floor_id"
            entity.set_xdata(APPID_SCAFFOLD, [(tag.code, f"{key}=wrong-source"
                if str(tag.value).startswith(f"{key}=") else tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)])
        elif action == "hidden":
            entity.dxf.invisible = 1
        elif action == "viewport_frozen":
            values = dict(str(tag.value).split("=", 1) for tag in entity.get_xdata(APPID_SCAFFOLD)
                          if tag.code == 1000 and "=" in str(tag.value))
            viewport = next(row for row in changed.layouts.get(values["cad_sheet_id"]).query("VIEWPORT") if row.dxf.id > 1)
            viewport.frozen_layers = [*viewport.frozen_layers, entity.dxf.layer]
        else:
            vertices = list(entity.get_points("xyb"))
            entity.set_points([(x+100 if action == "extent" and i in (1, 2) else x,
                                y+40 if action == "thickness" and i < 2 else y,
                                .2 if action == "curved" and i == 0 else b)
                               for i, (x, y, b) in enumerate(vertices)], format="xyb")
        stream = io.StringIO()
        changed.write(stream)
        bad = build_discipline_cad_truth_report(manifest, {**bundle, "A-ARCH.dxf": stream.getvalue().encode()})
        assert any(":section_slab_projection:" in row["check"] and not row["pass"] for row in bad["checks"]), action
    for action in ("delete", "thickness", "displace", "wrong_floor", "duplicate", "curved"):
        changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        entity = _entities_with_xdata(changed, "ELEVATION_SLAB")[0]
        if action == "delete":
            changed.modelspace().delete_entity(entity)
        elif action == "duplicate":
            changed.modelspace().add_entity(entity.copy())
        elif action == "wrong_floor":
            tags = [(tag.code, tag.value if not str(tag.value).startswith("floor_id=") else "floor_id=wrong-floor")
                    for tag in entity.get_xdata(APPID_SCAFFOLD)]
            entity.set_xdata(APPID_SCAFFOLD, tags)
        elif action == "displace":
            entity.translate(100, 0, 0)
        else:
            points = list(entity.get_points("xyb"))
            entity.set_points([(x, y+40 if action == "thickness" and i < 2 else y,
                                .2 if action == "curved" and i == 0 else b)
                               for i, (x, y, b) in enumerate(points)], format="xyb")
        stream = io.StringIO()
        changed.write(stream)
        corrupt_bundle = {**bundle, "A-ARCH.dxf": stream.getvalue().encode()}
        bad = build_discipline_cad_truth_report(manifest, corrupt_bundle)
        assert any(":elevation_storey_projection:" in row["check"] and not row["pass"]
                   for row in bad["checks"]), action
    south_slabs = [entity for entity in _entities_with_xdata(document, "ELEVATION_SLAB")
                   if "direction=SOUTH" in _xdata(entity)]
    assert len(south_slabs) == len(source.dxf_composition.floors) == 2
    slab_sizes = []
    for entity in south_slabs:
        points = list(entity.get_points("xy"))
        width = max(p[0] for p in points)-min(p[0] for p in points)
        height = max(p[1] for p in points)-min(p[1] for p in points)
        floor_id = next(tag.split("=", 1)[1] for tag in _xdata(entity) if tag.startswith("floor_id="))
        floor = next(f for f in source.dxf_composition.floors if str(f.floor_id) == floor_id)
        assert height == pytest.approx(floor.slab_thickness_mm, abs=1e-6, rel=0)
        slab_sizes.append((width, height))
    with fitz.open(stream=pdf.content, filetype="pdf") as original:
        scales = {int(value) for value in re.findall(r"SCALE 1:(\d+)", original[0].get_text())}
        assert len(scales) == 1
        factor = 72/25.4/scales.pop()
        original_text = [page.get_text() for page in original]
        untouched_drawings = [page.get_drawings() for page in list(original)[1:]]
    # Select actual source-checked contours at the delivered scale, not a fixed 1:50.
    def mutate_source_rectangle(sizes, action):
        writer = PdfWriter()
        writer.clone_document_from_reader(PdfReader(io.BytesIO(pdf.content)))
        page = writer.pages[0]
        contents = ContentStream(page.get_contents(), writer)
        operations = list(contents.operations)
        candidates = [i for i, (values, operator) in enumerate(operations) if operator == b"re"
                      and i+1 < len(operations) and operations[i+1][1] == b"S"
                      and any(abs(float(values[2])-width*factor) < .01
                              and abs(float(values[3])-height*factor) < .01 for width, height in sizes)]
        assert len(candidates) == len(sizes) == 2, "Mutation must select the two actual source contours"
        index = candidates[0]
        values = list(operations[index][0])
        if action == "delete":
            operations[index] = ([], b"n")
        else:
            coordinate, delta_mm = (0, 100) if action == "displace" else (3, 40)
            values[coordinate] = FloatObject(float(values[coordinate])+delta_mm*factor)
            operations[index] = (values, b"re")
        contents.operations = operations
        page.replace_contents(contents)
        output = io.BytesIO()
        writer.write(output)
        mutated_pdf = output.getvalue()
        with fitz.open(stream=mutated_pdf, filetype="pdf") as reopened:
            assert len(reopened) == 4 and not reopened.is_repaired, action
            assert [p.get_text() for p in reopened] == original_text, action
            assert [p.get_drawings() for p in list(reopened)[1:]] == untouched_drawings, action
        return mutated_pdf

    for action in ("delete", "displace", "thickness"):
        mutated_pdf = mutate_source_rectangle(slab_sizes, action)
        bad = verify_elevation_pdf_against_cad(mutated_pdf, result.content)
        expected_errors = ["A2:SOUTH:geometry", "A2:SOUTH:storey_geometry"]
        if action == "delete":
            expected_errors.append("A2:SOUTH:contour_inventory")
        expected_errors.append("A2:SOUTH:dimension_ink")
        assert bad["errors"] == expected_errors, (action, bad["errors"])
        dimension, = [row for row in bad["checks"] if row["check"] == "A2:SOUTH:dimension_ink"]
        assert dimension["detail"] == {"issues": ["Wall registration unproven"]}, action
    for action in ("delete", "wrong_drop", "displace", "wrong_plane"):
        changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        entity = _entities_with_xdata(changed, "ELEVATION_FASCIA")[0]
        if action == "delete":
            changed.modelspace().delete_entity(entity)
        elif action == "wrong_drop":
            points = list(entity.get_points("xy"))
            entity.set_points([(x, y-75 if i >= 2 else y) for i, (x, y) in enumerate(points)], format="xy")
        elif action == "displace":
            entity.translate(400, 0, 0)
        else:
            entity.dxf.extrusion = (0, 0, -1)
        stream = io.StringIO()
        changed.write(stream)
        mutated = dict(bundle, **{"A-ARCH.dxf": stream.getvalue().encode()})
        updated_manifest = deepcopy(manifest)
        for row in updated_manifest["cad_package_contract"]["discipline_files"]:
            if row["file_name"] == "A-ARCH.dxf":
                row["sha256"] = hashlib.sha256(mutated["A-ARCH.dxf"]).hexdigest()
        verdict = build_discipline_cad_truth_report(updated_manifest, mutated)
        assert any(":elevation_roof:" in check["check"] and not check["pass"]
                   for check in verdict["checks"]), f"Fascia {action} must fail despite intact metadata"
    doc = fitz.open(stream=pdf.content, filetype="pdf")
    xref = doc[0].get_contents()[0]
    stream = doc.xref_stream(xref)
    start = stream.index(b".14902 G")
    first = stream.index(b"n ", start)
    last = stream.index(b"S\n", first)+2
    doc.update_stream(xref, stream[:first]+stream[last:])
    corrupt = verify_elevation_pdf_against_cad(doc.tobytes(), result.content)
    assert "A2:SOUTH:fascia_geometry" in corrupt["errors"], "Erased actual PDF fascia must fail"
    doc.close()
    changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
    changed.modelspace().delete_entity(_entities_with_xdata(changed, "ELEVATION_ROOF_COVERING")[0])
    stream = io.StringIO()
    changed.write(stream)
    erased = dict(bundle, **{"A-ARCH.dxf": stream.getvalue().encode()})
    updated_manifest = deepcopy(manifest)
    for row in updated_manifest["cad_package_contract"]["discipline_files"]:
        if row["file_name"] == "A-ARCH.dxf":
            row["sha256"] = hashlib.sha256(erased["A-ARCH.dxf"]).hexdigest()
    roof_verdict = build_discipline_cad_truth_report(updated_manifest, erased)
    assert any(":elevation_roof:" in check["check"] and not check["pass"]
               for check in roof_verdict["checks"]), "Erasing actual roof pattern must fail independently"
    for mutation in ("overflow", "wrong_pattern", "wrong_axis", "wrong_density", "wrong_plane", "black_fill", "shift_outline"):
        changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        marker = "ELEVATION_ROOF_PROFILE" if mutation == "shift_outline" else "ELEVATION_ROOF_COVERING"
        entity = _entities_with_xdata(changed, marker)[0]
        tags = list(entity.get_xdata(APPID_SCAFFOLD))
        if mutation in {"overflow", "shift_outline"}:
            entity.translate(500, 0, 0)
        elif mutation == "wrong_pattern":
            entity.dxf.pattern_name = "ANSI31"
        elif mutation == "wrong_axis":
            entity.pattern.lines[0].angle += 15
        elif mutation == "wrong_density":
            entity.pattern.lines[0].offset *= 2
        elif mutation == "wrong_plane":
            entity.dxf.extrusion = (0, 0, -1)
        else:
            entity.dxf.true_color = 0
        assert list(entity.get_xdata(APPID_SCAFFOLD)) == tags
        stream = io.StringIO()
        changed.write(stream)
        mutated = dict(bundle, **{"A-ARCH.dxf": stream.getvalue().encode()})
        updated_manifest = deepcopy(manifest)
        for row in updated_manifest["cad_package_contract"]["discipline_files"]:
            if row["file_name"] == "A-ARCH.dxf":
                row["sha256"] = hashlib.sha256(mutated["A-ARCH.dxf"]).hexdigest()
        verdict = build_discipline_cad_truth_report(updated_manifest, mutated)
        assert any(":elevation_roof:" in check["check"] and not check["pass"]
                   for check in verdict["checks"]), mutation

    mutations = [(marker, "delete") for marker in (
        "ELEVATION_FRAME_INNER", "ELEVATION_PANE", "ELEVATION_GLAZING", "ELEVATION_RECESS_TONE")]
    mutations.extend([(marker, action) for marker, action in (
        ("ELEVATION_FRAME_INNER", "displace"), ("ELEVATION_PANE", "cross_edges"),
        ("ELEVATION_RECESS_TONE", "overflow"), ("ELEVATION_RECESS_TONE", "black_fill"),
        ("ELEVATION_GLAZING", "displace"), ("ELEVATION_FRAME_INNER", "wrong_plane"))])
    for marker, action in mutations:
        changed = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        entity = _entities_with_xdata(changed, marker)[0]
        original_tags = list(entity.get_xdata(APPID_SCAFFOLD))
        if action == "delete":
            changed.modelspace().delete_entity(entity)
        elif action == "black_fill":
            entity.dxf.true_color = 0
        elif action == "wrong_plane":
            entity.dxf.extrusion = (0, 0, -1)
        elif action == "cross_edges":
            points = list(entity.get_points("xy"))
            entity.set_points([points[i] for i in (0, 2, 1, 3)], format="xy")
        else:
            entity.translate(500 if action == "displace" else 1200, 0, 0)
        if action != "delete":
            assert list(entity.get_xdata(APPID_SCAFFOLD)) == original_tags
        stream = io.StringIO()
        changed.write(stream)
        mutated = dict(bundle, **{"A-ARCH.dxf": stream.getvalue().encode()})
        updated_manifest = deepcopy(manifest)
        for row in updated_manifest["cad_package_contract"]["discipline_files"]:
            if row["file_name"] == "A-ARCH.dxf":
                row["sha256"] = hashlib.sha256(mutated["A-ARCH.dxf"]).hexdigest()
        verdict = build_discipline_cad_truth_report(updated_manifest, mutated)
        assert any(":elevation_joinery:" in check["check"] and not check["pass"]
                   for check in verdict["checks"]), (marker, action)

    # Mutate an actual PDF inner-frame vector, not the generator metadata.
    frame_sizes = []
    for entity in frames:
        if "direction=SOUTH" in _xdata(entity):
            points = list(entity.get_points("xy"))
            frame_sizes.append((max(p[0] for p in points)-min(p[0] for p in points),
                                max(p[1] for p in points)-min(p[1] for p in points)))
    bad_pdf = verify_elevation_pdf_against_cad(mutate_source_rectangle(frame_sizes, "delete"), result.content)
    assert bad_pdf["verdict"] == "FAIL"
    assert bad_pdf["errors"] == ["A2:SOUTH:geometry", "A2:SOUTH:storey_geometry",
                                 "A2:SOUTH:contour_inventory", "A2:SOUTH:dimension_ink"]
    number = rb"[-+]?\d*\.?\d+"
    pattern = rb"n (" + number + rb") (" + number + rb") (" + number + rb") (" + number + rb") re S"
    for mutation in ("erase_tone", "black_tone", "erase_glazing"):
        doc = fitz.open(stream=pdf.content, filetype="pdf")
        xref = doc[0].get_contents()[0]
        stream = doc.xref_stream(xref)
        if mutation == "erase_tone":
            fill_pattern = pattern.replace(b"re S", b"re f\\*")
            hit = re.compile(fill_pattern).search(stream, stream.index(b".75 g"))
            assert hit is not None
            stream = stream[:hit.start()] + stream[hit.end():]
        elif mutation == "black_tone":
            assert b".75 g" in stream
            stream = stream.replace(b".75 g", b"0 g", 1)
        else:
            line_pattern = rb"n " + number + rb" " + number + rb" m " + number + rb" " + number + rb" l S"
            start = stream.index(b".85 G")
            hit = next(re.finditer(line_pattern, stream[start:]))
            stream = stream[:start + hit.start()] + stream[start + hit.end():]
        doc.update_stream(xref, stream)
        corrupt = verify_elevation_pdf_against_cad(doc.tobytes(), result.content)
        assert "A2:SOUTH:joinery_notation" in corrupt["errors"], mutation
        doc.close()
    doc = fitz.open(stream=pdf.content, filetype="pdf")
    xref = doc[0].get_contents()[0]
    stream = doc.xref_stream(xref)
    start = stream.index(b".54902 G")
    line_pattern = number + rb" " + number + rb" m " + number + rb" " + number + rb" l"
    hit = next(re.finditer(line_pattern, stream[start:]))
    doc.update_stream(xref, stream[:start + hit.start()] + stream[start + hit.end():])
    corrupt = verify_elevation_pdf_against_cad(doc.tobytes(), result.content)
    assert "A2:SOUTH:roof_covering" in corrupt["errors"]
    doc.close()


def test_elevation_visibility_coalesces_numerically_identical_grid_cuts() -> None:
    from shapely.geometry import box
    from app.services.generators.cad_truth_gate import _reader_elevation_regions

    walls = [
        {"id": identity, "is_exterior": True, "height_mm": 2800.0,
         "start_x_mm": depth, "end_x_mm": depth, "start_y_mm": start, "end_y_mm": end}
        for identity, depth, start, end in (
            ("front", 0.0, 0.0, 1000.0),
            ("back-left", 100.0, 0.0, 500.0),
            ("back-right", 100.0, 500.000000000001, 1000.0),
        )
    ]
    regions = _reader_elevation_regions(
        [{"level_z_mm": 0.0, "wall_segments": walls}], axis=1, reverse=True,
        view_min=0.0, view_max=1000.0, nearest_max=False,
    )
    assert set(regions) == {"front"}
    assert regions["front"].equals(box(0.0, 0.0, 1000.0, 2800.0))


@pytest.mark.asyncio
async def test_delivered_elevation_truth_rejects_geometric_tampering_without_new_exports(tmp_path, monkeypatch):
    import pymupdf
    import re
    import runpy
    from pathlib import Path
    from dataclasses import replace
    from app.services.generators.cad_truth_gate import (
        build_discipline_cad_truth_report, verify_cad_package_truth, verify_elevation_pdf_against_cad,
    )
    from app.services.generators.elevation_generator import ElevationGenerator

    source = _architectural_input()
    lower, upper = source.dxf_composition.floors
    for wall in lower.wall_segments:
        wall["height_mm"] = upper.level_z_mm - upper.slab_thickness_mm
    result = await DXFGenerator().generate(source)
    pdf_source = replace(source, export_id=_stable_uuid("elevation-sibling-export"))
    sibling = await ElevationGenerator().generate(pdf_source)
    paired = verify_elevation_pdf_against_cad(sibling.content, result.content)
    assert paired["verdict"] == "PASS", paired["errors"]
    # Exercise the live consumer locally on the same real generator bytes.
    # This is integration proof of its parser/report wiring, not a live API run.
    root = Path(__file__).resolve().parents[4]
    live = runpy.run_path(str(root / "scratch/test_live_file_open_artifacts.py"))
    consumer = live["TestPDFExport"]()._validate_pdf_export
    monkeypatch.setitem(consumer.__func__.__globals__, "EVIDENCE_DIR", str(tmp_path / "consumer-evidence"))
    monkeypatch.setitem(consumer.__func__.__globals__, "ARTIFACT_DIR", str(tmp_path / "consumer-artifacts"))
    registry = {"A2": {"export_id": str(pdf_source.export_id), "body": sibling.content,
                       "metadata": sibling.metadata,
                       "sha256": hashlib.sha256(sibling.content).hexdigest()},
                "FLR-PLAN-DXF": {"export_id": str(source.export_id), "body": result.content,
                                 "metadata": result.metadata,
                                 "sha256": hashlib.sha256(result.content).hexdigest()}}
    pipeline = {"headers": {}, "dr_id": str(source.design_run_id),
                "project_id": str(source.project_id), "spec_id": str(source.spec_id)}
    consumer(pipeline, "A2", "A3", shared_artifact_registry={"artifacts": registry})
    gate = runpy.run_path(str(root / "scratch/governance/assert_live_acceptance_evidence.py"))
    evidence = json.loads((tmp_path / "consumer-evidence/elevation-pdf-cad-truth-oracle.json").read_bytes())
    index = {"artifacts": [{"doc_code": code, "sha256": value["sha256"], "byte_size": len(value["body"]),
                            "lineage": {"project_id": pipeline["project_id"], "design_run_id": pipeline["dr_id"],
                                        "export_id": value["export_id"]}} for code, value in registry.items()]}
    gate["validate_elevation_pair_evidence"](evidence, {
        "project_id": pipeline["project_id"], "spec_id": pipeline["spec_id"],
        "design_run_id": pipeline["dr_id"], "export_id": registry["FLR-PLAN-DXF"]["export_id"],
        "source_zip_sha256": registry["FLR-PLAN-DXF"]["sha256"],
    }, index)
    for mutant in ("scale", "half_width_shift", "wrong_floor", "deleted", "duplicate", "wrong_face"):
        pdf = pymupdf.open(stream=sibling.content, filetype="pdf")
        if mutant == "wrong_face":
            pdf.select([1, 0, 2, 3])
        else:
            page = pdf[0]
            xref = page.get_contents()[0]
            stream = pdf.xref_stream(xref)
            if mutant == "scale":
                stream = b"q .8 0 0 .8 0 0 cm\n" + stream + b"\nQ"
            else:
                number = rb"[-+]?\d*\.?\d+"
                pattern = rb"n (" + number + rb") (" + number + rb") (" + number + rb") (" + number + rb") re S"
                hits = [hit for hit in re.finditer(pattern, stream)
                        if abs(float(hit[3]) - 1200 / 50 * 72 / 25.4) < .01
                        and abs(float(hit[4]) - 1200 / 50 * 72 / 25.4) < .01]
                assert hits, "Mutation must change a real aperture vector"
                hit = hits[0]
                dx = float(hit[3]) / 2 if mutant == "half_width_shift" else 0
                dy = 3200 / 50 * 72 / 25.4 if mutant == "wrong_floor" else 0
                replacement = (f"n {float(hit[1]) + dx} "
                               f"{float(hit[2]) + dy} {float(hit[3])} {float(hit[4])} re S").encode()
                if mutant == "duplicate":
                    replacement += b"\n" + hit[0]
                stream = stream[:hit.start()] + (b"" if mutant == "deleted" else replacement) + stream[hit.end():]
            pdf.update_stream(xref, stream)
        corrupt = verify_elevation_pdf_against_cad(pdf.tobytes(), result.content)
        assert corrupt["verdict"] == "FAIL", mutant
        assert any(name.endswith(":geometry") for name in corrupt["errors"]), corrupt["errors"]
        pdf.close()
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        baseline_bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(baseline_bundle["manifest.json"])
    baseline = build_discipline_cad_truth_report(manifest, baseline_bundle)
    projection_checks = [check for check in baseline["checks"]
                         if ":elevation_opening_projection:" in check["check"]]
    assert len(projection_checks) == 4, "Delivered-byte truth must inspect every facade"
    assert all(check["pass"] for check in projection_checks), baseline["errors"]
    assert baseline["verdict"] == "PASS", baseline["errors"]
    live_baseline = verify_cad_package_truth(result.content)
    assert live_baseline["verdict"] == "PASS", live_baseline["errors"]
    assert live_baseline["package_sha256"] == hashlib.sha256(result.content).hexdigest()

    for mutation in ("half_width_shift", "wrong_floor", "duplicate", "deleted", "wrong_facade", "wall_height",
                     "not_a_rectangle", "crossed_edges", "arc_edge", "off_projection_plane"):
        document = ezdxf.read(io.StringIO(baseline_bundle["A-ARCH.dxf"].decode("utf-8")))
        opening = _entities_with_xdata(document, "ELEVATION_WALL" if mutation == "wall_height" else "ELEVATION_OPENING")[0]
        original_tags = list(opening.get_xdata(APPID_SCAFFOLD))
        if mutation == "wall_height":
            corners = list(opening.get_points("xy"))
            top = max(y for _, y in corners)
            opening.set_points([(x, y - 250 if y == top else y) for x, y in corners], format="xy")
        elif mutation == "half_width_shift":
            opening.translate(600, 0, 0)
        elif mutation == "wrong_floor":
            opening.translate(0, 3200, 0)
        elif mutation == "duplicate":
            document.modelspace().add_entity(opening.copy())
        elif mutation == "deleted":
            document.modelspace().delete_entity(opening)
        elif mutation == "wrong_facade":
            opening.set_xdata(APPID_SCAFFOLD, [
                (tag.code, "direction=NORTH" if tag.value == "direction=SOUTH" else tag.value)
                for tag in original_tags
            ])
        elif mutation == "crossed_edges":
            corners = list(opening.get_points("xy"))
            opening.set_points([corners[index] for index in (0, 2, 1, 3)], format="xy")
        elif mutation == "arc_edge":
            opening.set_points([(x, y, 1 if index == 0 else 0)
                                for index, (x, y) in enumerate(opening.get_points("xy"))], format="xyb")
        elif mutation == "off_projection_plane":
            opening.dxf.elevation = 50
        else:
            opening.set_points(list(opening.get_points("xy"))[:3], format="xy")
        if mutation not in {"deleted", "wrong_facade"}:
            assert list(opening.get_xdata(APPID_SCAFFOLD)) == original_tags
        stream = io.StringIO()
        document.write(stream)
        bundle = dict(baseline_bundle)
        bundle["A-ARCH.dxf"] = stream.getvalue().encode("utf-8")
        changed_manifest = deepcopy(manifest)
        for row in changed_manifest["cad_package_contract"]["discipline_files"]:
            if row["file_name"] == "A-ARCH.dxf":
                row["sha256"] = hashlib.sha256(bundle["A-ARCH.dxf"]).hexdigest()
        report = build_discipline_cad_truth_report(changed_manifest, bundle)
        failed = [check for check in report["checks"]
                  if ":elevation_opening_projection:" in check["check"] and not check["pass"]]
        assert failed, mutation
        assert report["verdict"] == "FAIL", mutation
        mutated_zip = io.BytesIO()
        bundle["manifest.json"] = json.dumps(changed_manifest).encode("utf-8")
        with zipfile.ZipFile(mutated_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in bundle.items():
                archive.writestr(name, data)
        assert verify_cad_package_truth(mutated_zip.getvalue())["verdict"] == "FAIL", mutation

    for invalid_tolerance in (0, -1, 100, True, "unbounded", None):
        relaxed_bundle = dict(baseline_bundle)
        path = manifest["cad_package_contract"]["proofs"]["truth_manifest"]
        payload = json.loads(relaxed_bundle[path])
        payload["coordinate_tolerance_mm"] = invalid_tolerance
        relaxed_bundle[path] = json.dumps(payload).encode("utf-8")
        report = build_discipline_cad_truth_report(manifest, relaxed_bundle)
        policy = next(check for check in report["checks"] if check["check"] == "coordinate_tolerance_policy")
        assert not policy["pass"], invalid_tolerance
        assert report["verdict"] == "FAIL"

    # Native diagnostics reuse this one product export, never a hand-edited DXF.
    native_input = tmp_path / "input"
    native_input.mkdir()
    (native_input / "architectural-opening-package.zip").write_bytes(result.content)
    (native_input / "package-index.json").write_text(json.dumps({"packages": [{
        "package": "architectural-opening-package.zip",
        "sha256": hashlib.sha256(result.content).hexdigest(),
        "design_run_id": str(source.design_run_id), "export_id": str(source.export_id),
    }]}), encoding="utf-8")


@pytest.mark.parametrize("junction_gap_mm", [0, 250])
@pytest.mark.parametrize("recessed", [False, True])
def test_elevation_slabs_use_source_footprints_and_do_not_hide_storey_gaps(junction_gap_mm, recessed):
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _recessed_architectural_input() if recessed else _architectural_input()
    lower, upper = source.dxf_composition.floors
    for wall in lower.wall_segments:
        wall["height_mm"] = upper.level_z_mm - upper.slab_thickness_mm - junction_gap_mm
    before = deepcopy(source.dxf_composition)
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                         offset_x=1500, offset_y=2300, audit_tag="source-storey-red")
    slabs = _entities_with_xdata(doc, "ELEVATION_SLAB")
    assert len(slabs) == 8, "Every facade needs the two real source slab edge profiles"
    for direction, axis, reverse in (("SOUTH", 0, False), ("NORTH", 0, True),
                                      ("WEST", 1, True), ("EAST", 1, False)):
        ground = next(entity for entity in _entities_with_xdata(doc, "ELEVATION_GROUND")
                      if f"direction={direction}" in _xdata(entity))
        slab = next(entity for entity in slabs if f"direction={direction}" in _xdata(entity)
                    and f"floor_id={upper.floor_id}" in _xdata(entity))
        maximum = 8000 if axis == 0 else 6000
        limits = ((1000, 7000) if axis == 0 else (1000, 4500)) if recessed else (0, maximum)
        expected_x = sorted(maximum-x if reverse else x for x in limits)
        points = [(x-ground.dxf.start.x, y-ground.dxf.start.y) for x, y in slab.get_points("xy")]
        assert slab.closed and len(points) == 4
        assert sorted(set(x for x, _ in points)) == pytest.approx(expected_x)
        assert sorted(set(y for _, y in points)) == pytest.approx([3050, 3200])
    gaps = _entities_with_xdata(doc, "ELEVATION_STOREY_GAP")
    assert len(gaps) == (4 if junction_gap_mm and not recessed else 0)
    assert source.dxf_composition == before, "Presentation must not stretch walls or slabs"


@pytest.mark.parametrize("plate_edge_mm,expected_gap", [(300., False), (25., True), (0., True)])
def test_storey_junction_requires_physical_slab_contact(plate_edge_mm, expected_gap):
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _architectural_input()
    lower, upper = source.dxf_composition.floors
    upper.footprint = [(0., plate_edge_mm), (8000., plate_edge_mm), (8000., 6000.), (0., 6000.)]
    for wall in lower.wall_segments:
        wall["height_mm"] = upper.level_z_mm-upper.slab_thickness_mm-250
    before = deepcopy(source.dxf_composition)
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                         offset_x=0., offset_y=0., audit_tag="physical-junction")
    south = [row for row in _entities_with_xdata(doc, "ELEVATION_STOREY_GAP")
             if "direction=SOUTH" in _xdata(row)]
    assert bool(south) is expected_gap, "PROJECTED_SLAB_IS_NOT_A_PHYSICAL_JUNCTION"
    assert any("direction=NORTH" in _xdata(row) for row in _entities_with_xdata(doc, "ELEVATION_STOREY_GAP"))
    assert source.dxf_composition == before


@pytest.mark.parametrize("height", [None, 0, -1, True, float("nan"), float("inf")])
def test_elevation_missing_wall_height_never_becomes_a_renderer_default(height):
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _architectural_input()
    for floor in source.dxf_composition.floors:
        floor.openings = []
    source.dxf_composition.floors[0].wall_segments[0]["height_mm"] = height
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match="wall.*height|wall.*dimensions"):
        draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                             offset_x=0, offset_y=0, audit_tag="missing-wall-height-red")
    assert len(doc.modelspace()) == 0, "Preflight must reject bad heights before partial output"


@pytest.mark.parametrize("thickness", [None, 0])
@pytest.mark.asyncio
async def test_elevation_missing_slab_is_an_explicit_cad_and_pdf_gap(thickness):
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views
    from app.services.generators.elevation_generator import ElevationGenerator

    source = _architectural_input()
    upper = source.dxf_composition.floors[1]
    upper.slab_thickness_mm = thickness
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                         offset_x=0, offset_y=0, audit_tag="missing-slab-red")
    assert len(_entities_with_xdata(doc, "ELEVATION_SLAB")) == 4
    assert len(_entities_with_xdata(doc, "ELEVATION_STOREY_GAP")) == 4
    pdf = await ElevationGenerator().generate(source)
    assert "FLOOR_SLAB_SOURCE_MISSING:L2" in pdf.metadata["gaps"]
    assert pdf.metadata["source_status"] == "needs_engineer_input"
    with fitz.open(stream=pdf.content, filetype="pdf") as document:
        assert all("Slab source missing" in page.get_text() for page in document)


def test_elevations_retain_recessed_storey_on_each_source_facade():
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _recessed_architectural_input()
    before = deepcopy(source.dxf_composition)
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                         offset_x=0, offset_y=0, audit_tag="local-recess-mechanics")
    for direction, name, axis, reverse in (("SOUTH", "south", 0, False),
                                          ("NORTH", "north", 0, True),
                                          ("WEST", "west", 1, True),
                                          ("EAST", "east", 1, False)):
        ground = next(entity for entity in _entities_with_xdata(doc, "ELEVATION_GROUND")
                      if f"direction={direction}" in _xdata(entity))
        walls = [entity for entity in _entities_with_xdata(doc, "ELEVATION_WALL")
                 if f"direction={direction}" in _xdata(entity)]
        assert len(walls) == 2, "The recessed upper facade must not disappear"
        wall = next(entity for entity in walls if f"wall_id={_stable_uuid('floor-2-wall-'+name)}" in _xdata(entity))
        coordinates = [(x-ground.dxf.start.x, y-ground.dxf.start.y)
                       for x, y in wall.get_points("xy")]
        source_limits = (1000, 7000) if axis == 0 else (1000, 4500)
        maximum = 8000 if axis == 0 else 6000
        expected_x = sorted(maximum-value if reverse else value for value in source_limits)
        assert sorted(set(point[0] for point in coordinates)) == pytest.approx(expected_x)
        assert sorted(set(point[1] for point in coordinates)) == pytest.approx([3200, 6000])
    assert source.dxf_composition == before


@pytest.mark.parametrize("orientation,front,rear,left,right", [
    ("north", "NORTH", "SOUTH", "EAST", "WEST"),
    ("northeast", "NORTHEAST", "SOUTHWEST", "SOUTHEAST", "NORTHWEST"),
    ("east", "EAST", "WEST", "SOUTH", "NORTH"),
    ("southeast", "SOUTHEAST", "NORTHWEST", "SOUTHWEST", "NORTHEAST"),
    ("south", "SOUTH", "NORTH", "WEST", "EAST"),
    ("southwest", "SOUTHWEST", "NORTHEAST", "NORTHWEST", "SOUTHEAST"),
    ("west", "WEST", "EAST", "NORTH", "SOUTH"),
    ("northwest", "NORTHWEST", "SOUTHEAST", "NORTHEAST", "SOUTHWEST"),
])
@pytest.mark.asyncio
async def test_packaged_elevation_headings_follow_frontage_not_fixed_south(orientation, front, rear, left, right):
    source = _architectural_input()
    source.spec_json["front_orientation"] = orientation
    generated = await DXFGenerator().generate(source)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as archive:
        doc = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8")))
    titles = {next(value.split("=", 1)[1] for value in _xdata(entity)
                   if value.startswith("direction=")): entity.dxf.text
              for entity in _entities_with_xdata(doc, "ELEVATION_TITLE")}
    # The fixture's access edge is y=0. XDATA carries the local face name.
    assert titles["SOUTH"] == f"FRONT ELEVATION - {front}"
    assert titles["NORTH"] == f"REAR ELEVATION - {rear}"
    assert titles["WEST"] == f"LEFT ELEVATION - {left}"
    assert titles["EAST"] == f"RIGHT ELEVATION - {right}"


def test_elevation_floor_levels_have_readable_source_values_not_unlabelled_lines():
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _architectural_input(second_floor_level_mm=3450)
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                         offset_x=0, offset_y=0, audit_tag="local-level-mechanics")
    labels = _entities_with_xdata(doc, "ELEVATION_LEVEL_LABEL")
    assert len(labels) == 8
    for direction in ("SOUTH", "NORTH", "WEST", "EAST"):
        actual = [entity.dxf.text for entity in labels if f"direction={direction}" in _xdata(entity)]
        assert sorted(actual) == ["FFL L1 +0.000 m", "FFL L2 +3.450 m"]
        walls = [entity for entity in _entities_with_xdata(doc, "ELEVATION_WALL")
                 if f"direction={direction}" in _xdata(entity)]
        for label in labels:
            if f"direction={direction}" in _xdata(label):
                assert label.dxf.insert.x > max(point[0] for wall in walls for point in wall.get_points("xy"))
                floor = next(floor for floor in source.dxf_composition.floors
                             if f"floor_id={floor.floor_id}" in _xdata(label))
                assert f"level_z_mm={floor.level_z_mm:g}" in _xdata(label)


def test_elevation_frontage_rejects_unknown_bearing_without_fabricating_north():
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source = _architectural_input()
    doc = ezdxf.new()
    with pytest.raises(ValueError, match="normalized compass bearing"):
        draw_elevation_views(doc.modelspace(), source.dxf_composition.floors, None,
                             offset_x=0, offset_y=0, audit_tag="local-mechanics",
                             front_orientation="unresolved")
    assert len(doc.modelspace()) == 0


@pytest.mark.parametrize("missing_font", [False, True])
def test_section_compound_source_notes_keep_separate_measured_rows(monkeypatch, missing_font):
    from ezdxf import bbox
    from ezdxf.fonts import fonts
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    if missing_font:
        monkeypatch.setattr(fonts, "font_manager", fonts.FontManager())
        monkeypatch.setattr(fonts.TrueTypeFont, "_glyph_caches", {})
        monkeypatch.setattr(fonts.ShapeFileFont, "_glyph_caches", {})
    source = _architectural_input().dxf_composition
    for floor in source.floors:
        floor.slab_thickness_mm = None
    footing = source.footings.footings[0]
    footing.update(wall_segment_id="not-on-cut", x_mm=1000, y_mm=1000)
    before = deepcopy(source)
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    views = draw_section_views(document.modelspace(), source.floors, source.roof,
        source.footings, source.section_lines, offset_x=0, offset_y=0, audit_tag="section-notes")
    markers = {"SECTION_SLAB_GAP", "SECTION_OPENING_ASSEMBLY_GAP", "SECTION_NOTE"}
    for view in views:
        entities = [entity for entity in document.modelspace()
                    if f"sheet_layout={view.layout_name}" in _xdata(entity)]
        notes = [entity for entity in entities if markers.intersection(_xdata(entity))]
        assert sum("SECTION_SLAB_GAP" in _xdata(note) for note in notes) == 2
        assert any(note.dxf.text == "FOUNDATION IN PROJECTION" for note in notes)
        boxes = [bbox.extents([note], fast=False) for note in notes]
        geometry = bbox.extents([entity for entity in entities
                                if entity.dxftype() not in {"TEXT", "MTEXT"}], fast=False)
        assert all(box.extmax.y <= geometry.extmin.y - 200 + 1e-8 for box in boxes)
        ordered = sorted(boxes, key=lambda box: box.extmin.y)
        assert all(second.extmin.y - first.extmax.y >= 74.9
                   for first, second in zip(ordered, ordered[1:]))
        assert all(view.bounds[0] <= box.extmin.x and view.bounds[1] <= box.extmin.y
                   and view.bounds[2] >= box.extmax.x and view.bounds[3] >= box.extmax.y
                   for box in boxes)
    assert source == before, "Note placement must not invent slab or move source geometry"


@pytest.mark.parametrize("missing_font", [False, True])
@pytest.mark.asyncio
async def test_elevation_compound_source_warnings_keep_separate_measured_rows(tmp_path, monkeypatch, missing_font):
    from ezdxf import bbox
    from ezdxf.fonts import fonts
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views
    from app.services.generators.cad_rendered_drafting_gate import _model_metrics

    if missing_font:
        monkeypatch.setattr(fonts, "font_manager", fonts.FontManager())
        monkeypatch.setattr(fonts.TrueTypeFont, "_glyph_caches", {})
        monkeypatch.setattr(fonts.ShapeFileFont, "_glyph_caches", {})

    source = _architectural_input()
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="hip_roof", slope_deg=20, eave_elevation_mm=6000, overhang_mm=600,
    )
    plane = source.dxf_composition.roof.planes[0]
    plane["source_ref"] = _source_ref("bim.roof_planes", str(plane["id"]))
    plane["properties"] = {"solved_geometry": solved}
    plane["vertices"] = [point[:2] for point in solved["boundary_mm"]]
    plane["eave_elevation_mm"] = solved["eave_elevation_mm"]
    plane["ridge_elevation_mm"] = solved["ridge_elevation_mm"]
    source.dxf_composition.floors[1].slab_thickness_mm = None
    before = deepcopy(source.dxf_composition)
    raw = ezdxf.new()
    raw.appids.new(APPID_SCAFFOLD)
    views = draw_elevation_views(raw.modelspace(), source.dxf_composition.floors,
        source.dxf_composition.roof, offset_x=0, offset_y=0, audit_tag="compound-source-gaps")
    generated = await DXFGenerator().generate(source)
    (tmp_path / "compound-warning-package.zip").write_bytes(generated.content)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as archive:
        packaged = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode()))
        manifest = json.loads(archive.read("manifest.json"))
    markers = {"ELEVATION_DETAIL_GAP", "ELEVATION_FASCIA_GAP", "ELEVATION_STOREY_GAP"}
    for document in (raw, packaged):
        notes = [entity for entity in document.modelspace() if markers.intersection(_xdata(entity))]
        assert len(notes) == 10, "Keep all four fascia/slab warnings and two source opening warnings"
        for direction in ("SOUTH", "NORTH", "WEST", "EAST"):
            rows = [note for note in notes if f"direction={direction}" in _xdata(note)]
            boxes = [bbox.extents([note], fast=False) for note in rows]
            for i, box in enumerate(boxes):
                for other in boxes[i+1:]:
                    assert box.extmax.y <= other.extmin.y or other.extmax.y <= box.extmin.y, (
                        direction, rows[i].dxf.text, "source warnings overlap")
            if document is raw:
                limits = next(view.bounds for view in views if view.layout_name == f"ELEV-{direction}")
                assert all(limits[0] <= box.extmin.x and limits[1] <= box.extmin.y
                    and limits[2] >= box.extmax.x and limits[3] >= box.extmax.y for box in boxes)
            else:
                viewport = next(row for row in packaged.layouts.get("A-401").query("VIEWPORT") if row.dxf.id > 1)
                scale = viewport.dxf.view_height / viewport.dxf.height
                assert all(note.dxf.height / scale >= 2.5 for note in rows)
                sorted_boxes = sorted(boxes, key=lambda box: box.extmin.y)
                assert all((b.extmin.y-a.extmax.y)/scale >= .99 for a, b in zip(sorted_boxes, sorted_boxes[1:]))
    assert source.dxf_composition == before, "Warning layout must not repair or promote missing source"
    sheet = next(sheet for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf" for sheet in row["sheets"] if sheet["sheet_id"] == "A-401")
    good = _model_metrics(packaged, sheet)
    assert good["collision_pair_count"] == 0 and good["small_text_count"] == 0
    assert good["viewport_clipped_entity_count"] == 0
    # Reintroduce the real defect without changing any tags/source declarations.
    rows = [entity for entity in packaged.modelspace() if markers.intersection(_xdata(entity))
        and "direction=SOUTH" in _xdata(entity)]
    rows[1].dxf.insert = rows[0].dxf.insert
    rows[1].dxf.align_point = rows[0].dxf.align_point
    bad = _model_metrics(packaged, sheet)
    assert bad["collision_pair_count"] > 0 and bad["colliding_text_count"] > 0


@pytest.mark.asyncio
async def test_packaged_elevation_level_text_never_overlaps_another_facade():
    from ezdxf import bbox

    source = _recessed_architectural_input()
    generated = await DXFGenerator().generate(source)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as archive:
        doc = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8")))
    layout = doc.layouts.get("A-401")
    viewport = next(item for item in layout.query("VIEWPORT") if item.dxf.id > 1)
    scale = viewport.dxf.view_height / viewport.dxf.height
    labels = _entities_with_xdata(doc, "ELEVATION_LEVEL_LABEL")
    walls = _entities_with_xdata(doc, "ELEVATION_WALL")
    assert len(labels) == 8
    for label in labels:
        assert label.dxf.height / scale >= 2.5
        label_box = bbox.extents([label])
        for wall in walls:
            wall_box = bbox.extents([wall])
            assert not (label_box.extmin.x < wall_box.extmax.x
                        and label_box.extmax.x > wall_box.extmin.x
                        and label_box.extmin.y < wall_box.extmax.y
                        and label_box.extmax.y > wall_box.extmin.y), label.dxf.text


def _read_floor_one(
    content: bytes,
) -> tuple[dict[str, object], ezdxf.document.Drawing]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        document = ezdxf.read(
            io.StringIO(archive.read("dxf/floor-1.dxf").decode("utf-8"))
        )
    return manifest, document


def _read_floor_documents(
    content: bytes,
) -> tuple[dict[str, object], list[ezdxf.document.Drawing]]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        documents = [
            ezdxf.read(io.StringIO(archive.read(name).decode("utf-8")))
            for name in sorted(archive.namelist())
            if name.startswith("dxf/floor-") and name.endswith(".dxf")
        ]
    return manifest, documents


def _read_sheet_scorecards(content: bytes) -> dict[str, object]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return json.loads(archive.read("proofs/drawing_sheet_scorecards.json"))


def _xdata(entity: object) -> list[str]:
    try:
        return [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)]
    except ezdxf.DXFValueError:
        return []


def _entities_with_xdata(
    document: ezdxf.document.Drawing,
    value: str,
) -> list[object]:
    return [entity for entity in document.modelspace() if value in _xdata(entity)]


def _polyline_width(entity: object) -> float:
    points = list(entity.get_points("xy"))
    return max(point[0] for point in points) - min(point[0] for point in points)


@pytest.mark.asyncio
async def test_persisted_floor_pdf_plots_source_wall_gap_instead_of_room_rectangle() -> None:
    input_data = _architectural_input()
    result = await FloorPlanPDFGenerator().generate(input_data)
    assert result.metadata["drawing_scales"] == [50, 50]

    document = fitz.open(stream=result.content, filetype="pdf")
    drawings = document[0].get_drawings()
    wall_lines = [
        item[1:]
        for drawing in drawings
        if drawing["type"] == "s" and drawing["width"] == pytest.approx(0.9)
        for item in drawing["items"]
        if item[0] == "l"
    ]
    horizontal = [
        (min(start.x, end.x), max(start.x, end.x), start.y)
        for start, end in wall_lines
        if abs(start.y - end.y) < 0.1
    ]
    expected_gap_pt = 1200.0 / 50.0 * mm
    assert any(
        abs(right_start - left_end - expected_gap_pt) < 0.1
        for left_start, left_end, left_y in horizontal
        for right_start, right_end, right_y in horizontal
        if left_end < right_start and abs(left_y - right_y) < 0.1
    )
    assert not any(
        drawing["type"] == "fs" and drawing["width"] == pytest.approx(0.75)
        for drawing in drawings
    )
    page_text = document[0].get_text()
    assert page_text.count("8000 mm") == 1
    assert page_text.count("6000 mm") == 1


@pytest.mark.asyncio
async def test_floor_pdf_door_arc_requires_persisted_swing() -> None:
    input_data = _architectural_input()
    generator = FloorPlanPDFGenerator()
    with_swing = await generator.generate(input_data)
    door = next(
        opening
        for opening in input_data.dxf_composition.floors[0].openings
        if opening["opening_type"] == "door"
    )
    door.pop("swing_direction")
    without_swing = await generator.generate(input_data)

    def door_arcs(content: bytes) -> int:
        document = fitz.open(stream=content, filetype="pdf")
        return sum(
            any(item[0] == "c" for item in drawing["items"])
            for drawing in document[0].get_drawings()
            if drawing["type"] == "s" and drawing["width"] == pytest.approx(0.6)
        )

    assert door_arcs(with_swing.content) == 1
    assert door_arcs(without_swing.content) == 0


@pytest.mark.asyncio
async def test_floor_pdf_room_caption_clears_swing_and_wall_faces() -> None:
    from shapely.geometry import LineString, box

    input_data = _architectural_input()
    floor = input_data.dxf_composition.floors[1]
    room = floor.rooms[0]
    room.update(
        name="Hallway Floor 2",
        room_type="hallway",
        boundary_vertices=[(7000., 0.), (8000., 0.), (8000., 2666.667), (7000., 2666.667)],
        area_m2=2.667,
    )
    floor.wall_segments.append({
        "id": _stable_uuid("hallway-west-wall"),
        "room_id": room["id"],
        "start_x_mm": 7000., "start_y_mm": 2666.667,
        "end_x_mm": 7000., "end_y_mm": 0.,
        "thickness_mm": 100.,
    })
    door = next(opening for opening in floor.openings if opening["opening_type"] == "door")
    door.update(position_along_wall_mm=1033.333, width_mm=600.)
    generator = FloorPlanPDFGenerator()
    result = await generator.generate(input_data)

    def caption_bounds(page: fitz.Page, room_bounds: fitz.Rect) -> list[tuple[float, float, float, float]]:
        expected_text = {"Hallway", "Floor 2", "2.7 m²"}
        spans = [
            span for block in page.get_text("dict")["blocks"]
            for line in block.get("lines", []) for span in line["spans"]
            if span["text"] in expected_text and room_bounds.contains(fitz.Point(span["origin"]))
        ]
        assert {span["text"] for span in spans} == expected_text
        assert len(spans) == 3
        return [span["bbox"] for span in spans]

    with fitz.open(stream=result.content, filetype="pdf") as pdf:
        page = pdf[1]
        draws = page.get_drawings()
        assert "SCALE 1:50" in page.get_text()
        # Several room types share this fill; identify this hallway by its source dimensions.
        room_bounds, = [
            drawing["rect"] for drawing in draws
            if drawing.get("fill") == pytest.approx((0.9, 0.9, 0.93))
            and drawing["rect"].width == pytest.approx(1000 / 50 * mm, abs=0.01)
            and drawing["rect"].height == pytest.approx(2666.667 / 50 * mm, abs=0.01)
        ]
        caption = caption_bounds(page, room_bounds)
        assert all(room_bounds.contains(fitz.Rect(bounds)) for bounds in caption)
        wall_lines = [
            LineString([tuple(item[1]), tuple(item[2])])
            for drawing in draws if drawing.get("width") == pytest.approx(0.9)
            for item in drawing["items"] if item[0] == "l"
        ]
        curves = [
            item[1:] for drawing in draws if drawing.get("width") == pytest.approx(0.6)
            and drawing["rect"].intersects(room_bounds)
            for item in drawing["items"] if item[0] == "c"
        ]
        assert len(curves) == 1
        curve = curves[0]
        samples = []
        for sample in range(101):
            t = sample / 100
            weights = ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3)
            point = sum((control * weight for control, weight in zip(curve, weights, strict=True)), fitz.Point())
            samples.append(tuple(point))
        swing = LineString(samples)
        overlaps = [
            (bounds, geometry.bounds, geometry is swing)
            for bounds in caption for geometry in [swing, *wall_lines] if geometry.intersects(box(*bounds))
        ]
        assert not overlaps

    door.pop("swing_direction")
    centered = await generator.generate(input_data)
    with fitz.open(stream=centered.content, filetype="pdf") as pdf:
        assert any(swing.intersects(box(*bounds)) for bounds in caption_bounds(pdf[1], room_bounds))


@pytest.mark.asyncio
async def test_floor_pdf_marks_source_room_partition_without_crossing_exterior_opening() -> None:
    input_data = _architectural_input()
    floor = input_data.dxf_composition.floors[0]
    first_room = floor.rooms[0]
    first_room["boundary_vertices"] = [
        (0.0, 0.0), (4_000.0, 0.0), (4_000.0, 6_000.0), (0.0, 6_000.0),
    ]
    first_room["area_m2"] = 24.0
    floor.rooms.append(
        {
            **first_room,
            "id": _stable_uuid("floor-1-east-room"),
            "name": "East Room",
            "boundary_vertices": [
                (4_000.0, 0.0), (8_000.0, 0.0),
                (8_000.0, 6_000.0), (4_000.0, 6_000.0),
            ],
        }
    )

    result = await FloorPlanPDFGenerator().generate(input_data)
    document = fitz.open(stream=result.content, filetype="pdf")
    room_boundary_lines = [
        item[1:]
        for drawing in document[0].get_drawings()
        if drawing["type"] == "s" and drawing["width"] == pytest.approx(0.35)
        and drawing["color"] == pytest.approx((0.48, 0.48, 0.48))
        for item in drawing["items"]
        if item[0] == "l"
    ]
    assert "เส้นประเทา: ขอบเขตพื้นที่เปิดโล่งไม่มีผนังกั้น" in document[0].get_text()
    assert len(room_boundary_lines) == 2
    assert all(abs(start.x - end.x) < 0.1 for start, end in room_boundary_lines)
    assert all(
        abs(abs(start.y - end.y) - 6_000.0 / 50.0 * mm) < 0.1
        for start, end in room_boundary_lines
    )


def test_section_line_is_canonical_source_and_changes_model_hash() -> None:
    baseline = build_drawing_set_model(_architectural_input())
    changed = build_drawing_set_model(
        _architectural_input(second_floor_level_mm=3_500.0)
    )

    section_entries = [
        entry
        for entry in baseline.source_map["entries"]
        if entry["entity_type"] == "section_line"
    ]
    assert section_entries == [
        {
            "entity_type": "section_line",
            "entity_id": "A-A",
            "source_path": "dxf_composition.section_lines[0]",
            "source_status": "preliminary",
            "source_ref": {
                "source_table": "bim.section_lines",
                "source_id": "A-A",
                "source_model_hash": "phase28-source-model-v1",
            },
        },
        {
            "entity_type": "section_line",
            "entity_id": "B-B",
            "source_path": "dxf_composition.section_lines[1]",
            "source_status": "preliminary",
            "source_ref": {
                "source_table": "bim.section_lines",
                "source_id": "B-B",
                "source_model_hash": "phase28-source-model-v1",
            },
        },
    ]
    assert baseline.model_hash != changed.model_hash


def test_zero_length_section_fails_before_dxf_render() -> None:
    input_data = _architectural_input()
    assert input_data.dxf_composition is not None
    input_data.dxf_composition.section_lines[0].end_x_mm = 3_000.0
    input_data.dxf_composition.section_lines[0].end_y_mm = -500.0

    with pytest.raises(DrawingSetModelError, match="zero_length_section"):
        build_drawing_set_model(input_data)


@pytest.mark.asyncio
async def test_section_and_elevation_sheets_are_editable_and_source_linked() -> None:
    from app.services.generators.cad_truth_gate import verify_elevation_pdf_against_cad
    from app.services.generators.elevation_generator import ElevationGenerator

    source = _architectural_input()
    generated = await DXFGenerator().generate(source)
    manifest, document = _read_floor_one(generated.content)
    layouts = set(document.layout_names_in_taborder())

    expected_layouts = {
        "SECTION-A-A",
        "SECTION-B-B",
        "ELEV-SOUTH",
        "ELEV-NORTH",
        "ELEV-WEST",
        "ELEV-EAST",
    }
    assert expected_layouts <= layouts
    first_floor_sheets = {
        sheet["layout_name"]: sheet
        for sheet in manifest["floors"][0]["auxiliary_sheets"]
    }
    assert expected_layouts <= set(first_floor_sheets)
    assert first_floor_sheets["SECTION-A-A"]["model_kind"] == "building_section"
    assert all(
        len(document.layout(layout_name).query('VIEWPORT[layer=="X-VPORT"]')) == 1
        for layout_name in expected_layouts
    )

    assert _entities_with_xdata(document, "section_id=A-A")
    assert _entities_with_xdata(document, "section_id=B-B")
    assert _entities_with_xdata(document, "level_z_mm=3200")
    assert _entities_with_xdata(document, "ridge_elevation_mm=8400")
    assert _entities_with_xdata(
        document, "opening_id=" + str(_stable_uuid("floor-1-opening-south"))
    )
    floor_one_door_entities = _entities_with_xdata(
        document,
        "opening_id=" + str(_stable_uuid("floor-1-door-east")),
    )
    assert {entity.dxftype() for entity in floor_one_door_entities} >= {"ARC", "LINE"}
    assert {
        str(entity.dxf.layer)
        for entity in floor_one_door_entities
        if entity.dxftype() in {"ARC", "LINE"}
    } == {"A-DOOR"}
    assert all(
        "source_status=calculated" in _xdata(entity)
        for entity in floor_one_door_entities
        if entity.dxftype() in {"ARC", "LINE"}
    )
    assert _entities_with_xdata(
        document, "footing_id=" + str(_stable_uuid("footing-1"))
    )

    verdict = verify_dxf_zip_quality(generated.content)
    assert verdict["errors"] == [
        "CAD_ROOF_SOURCE: 'solved_geometry'",
        "Auxiliary sheets below local Phase 28 contract: RCP-F1, SECTION-A-A, SECTION-B-B, "
        "ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST, RCP-F2, ROOF-PLAN"]
    assert not _entities_with_xdata(document, "ELEVATION_ROOF_PROFILE")
    assert len(_entities_with_xdata(document, "ELEVATION_ROOF_GAP")) == 4

    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        architecture_bytes = package.read("A-ARCH.dxf")
        architecture = ezdxf.read(
            io.StringIO(architecture_bytes.decode("utf-8"))
        )
        package_contract = json.loads(
            package.read("proofs/cad_package_contract.json")
        )

    expected_architecture_layouts = {
        "A-000",
        "A-101",
        "A-201",
        "A-202",
        "A-301",
        "A-401",
        "A-501",
        "A-502",
        "A-601",
    }
    assert set(architecture.layout_names_in_taborder()) == {
        "Model",
        *expected_architecture_layouts,
    }
    architecture_contract = next(
        row
        for row in package_contract["files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    assert architecture_contract["final_status"] == "NEEDS_ENGINEER_INPUT"
    assert {gap["code"] for gap in architecture_contract["gaps"]} == {
        "STOREY_JUNCTION_UNRESOLVED:L1-L2", "ARCH_SECTION_OPENING_ASSEMBLY_SOURCE_GAP"}
    assert all("ARCH_SECTION_OPENING_ASSEMBLY_SOURCE_GAP" in sheet["gap_codes"]
               for sheet in architecture_contract["sheets"] if sheet["model_kind"] == "building_section")
    assert all(gap["blocks_final"] for gap in architecture_contract["gaps"])
    assert {
        sheet["sheet_id"] for sheet in architecture_contract["sheets"]
    } == expected_architecture_layouts
    assert not list(architecture.audit().errors)
    pdf = await ElevationGenerator().generate(source)
    paired = verify_elevation_pdf_against_cad(pdf.content, generated.content)
    readiness = next(row for row in paired["checks"] if row["check"] == "storey_source_readiness")
    assert not readiness["pass"] and paired["verdict"] == "FAIL"
    assert readiness["detail"]["unresolved_source_gaps"] == ["STOREY_JUNCTION_UNRESOLVED:L1-L2"]


@pytest.mark.asyncio
async def test_source_proven_footing_emits_truthful_structural_preliminary_file() -> (
    None
):
    generated = await DXFGenerator().generate(_architectural_input())
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        manifest = json.loads(package.read("manifest.json"))
        structural_bytes = package.read("S-STRUCTURAL-PRELIM.dxf")
        structural = ezdxf.read(io.StringIO(structural_bytes.decode("utf-8")))

    package_manifest = manifest["cad_package_contract"]
    structural_entry = next(
        row
        for row in package_manifest["discipline_files"]
        if row["file_name"] == "S-STRUCTURAL-PRELIM.dxf"
    )
    assert structural_entry["final_status"] == "NEEDS_ENGINEER_INPUT"
    assert structural_entry["sha256"] == hashlib.sha256(structural_bytes).hexdigest()
    assert {"S-000", "S-101"} <= set(
        structural.layout_names_in_taborder()
    )
    assert any(
        "STRUCTURAL_PRELIMINARY_ONLY" in _xdata(entity)
        for entity in structural.modelspace()
    )
    assert all(
        "cad_sheet_id=" in "\n".join(_xdata(entity))
        and "source_layer=" in "\n".join(_xdata(entity))
        for entity in structural.modelspace()
    )
    structural_plan_entities = [
        entity
        for entity in structural.modelspace()
        if "cad_sheet_id=S-101" in _xdata(entity)
    ]
    assert structural_plan_entities
    assert all(
        str(entity.dxf.layer).startswith("S-")
        for entity in structural_plan_entities
    )
    assert not any(
        str(entity.dxf.layer).startswith("C-")
        for entity in structural.modelspace()
    )
    assert not list(structural.audit().errors)


@pytest.mark.asyncio
async def test_section_projects_nearest_source_opening_and_footing_when_cut_misses() -> (
    None
):
    input_data = _architectural_input()
    assert input_data.dxf_composition is not None
    section = input_data.dxf_composition.section_lines[0]
    section.start_x_mm = 4_500.0
    section.end_x_mm = 4_500.0
    footing = input_data.dxf_composition.footings.footings[0]
    footing["wall_segment_id"] = None
    footing["column_id"] = _stable_uuid("column-1")
    footing["x_mm"] = 0.0
    footing["y_mm"] = 0.0

    generated = await DXFGenerator().generate(input_data)
    _manifest, document = _read_floor_one(generated.content)

    assert _entities_with_xdata(document, "projection_status=projected")
    assert _entities_with_xdata(
        document, "opening_id=" + str(_stable_uuid("floor-1-opening-south"))
    )
    assert _entities_with_xdata(
        document, "footing_id=" + str(_stable_uuid("footing-1"))
    )
    assert verify_dxf_zip_quality(generated.content)["errors"] == [
        "CAD_ROOF_SOURCE: 'solved_geometry'",
        "Auxiliary sheets below local Phase 28 contract: RCP-F1, SECTION-B-B, "
        "ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST, RCP-F2, ROOF-PLAN"]
    assert not _entities_with_xdata(document, "ELEVATION_ROOF_PROFILE")
    assert len(_entities_with_xdata(document, "ELEVATION_ROOF_GAP")) == 4


@pytest.mark.asyncio
async def test_section_and_elevation_geometry_changes_with_source_values() -> None:
    first = await DXFGenerator().generate(
        _architectural_input(
            second_floor_level_mm=3_200.0,
            opening_width_mm=1_200.0,
            ridge_elevation_mm=8_400.0,
        )
    )
    second = await DXFGenerator().generate(
        _architectural_input(
            second_floor_level_mm=3_500.0,
            opening_width_mm=1_800.0,
            ridge_elevation_mm=9_000.0,
        )
    )
    first_manifest, first_document = _read_floor_one(first.content)
    second_manifest, second_document = _read_floor_one(second.content)

    assert (
        first_manifest["drawing_set"]["model_hash"]
        != second_manifest["drawing_set"]["model_hash"]
    )
    assert _entities_with_xdata(first_document, "level_z_mm=3200")
    assert _entities_with_xdata(second_document, "level_z_mm=3500")
    assert _entities_with_xdata(first_document, "ridge_elevation_mm=8400")
    assert _entities_with_xdata(second_document, "ridge_elevation_mm=9000")

    first_openings = _entities_with_xdata(first_document, "sheet_layout=ELEV-SOUTH")
    second_openings = _entities_with_xdata(second_document, "sheet_layout=ELEV-SOUTH")
    first_widths = sorted(
        _polyline_width(entity)
        for entity in first_openings
        if "ELEVATION_OPENING" in _xdata(entity)
    )
    second_widths = sorted(
        _polyline_width(entity)
        for entity in second_openings
        if "ELEVATION_OPENING" in _xdata(entity)
    )
    # The changed source opening is on the south facade.  The source-proven
    # east-wall door is exercised by the floor-plan symbol test above, not
    # fabricated into this elevation.
    assert first_widths == [1_200.0, 1_200.0]
    assert second_widths == [1_800.0, 1_800.0]


@pytest.mark.asyncio
async def test_generator_does_not_invent_section_without_section_source() -> None:
    generated = await DXFGenerator().generate(
        _architectural_input(include_section=False)
    )
    manifest, document = _read_floor_one(generated.content)

    assert not any(
        name.startswith("SECTION-") for name in document.layout_names_in_taborder()
    )
    assert not any(
        sheet["layout_name"].startswith("SECTION-")
        for sheet in manifest["floors"][0]["auxiliary_sheets"]
    )
    assert not _entities_with_xdata(document, "SECTION_TITLE")


def test_rcp_unassigned_floor_uses_room_lineage_not_same_coordinates_on_every_floor() -> None:
    source = _architectural_input().dxf_composition
    assert source is not None
    for device in source.devices:
        device.floor_number = None
    frozen = deepcopy(source)
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    for floor in source.floors:
        result = draw_reflected_ceiling_view(document.modelspace(), floor, source.devices,
            offset_x=floor.floor_number * 30000, offset_y=0, audit_tag="local-unit", ceiling_height_m=None)
        assert result is not None
        actual = [entity for entity in _entities_with_xdata(document, "RCP_LIGHT")
                  if entity.dxftype() == "CIRCLE"
                  and f"sheet_layout=RCP-F{floor.floor_number}" in _xdata(entity)]
        assert len(actual) == 1, "One source light must not be drawn on both overlapping floors"
        assert f"device_id={_stable_uuid(f'floor-{floor.floor_number}-ceiling-light')}" in _xdata(actual[0])
        assert tuple(actual[0].dxf.center)[:2] == pytest.approx((4000 + floor.floor_number * 30000, 3000))
    assert source == frozen


@pytest.mark.parametrize("mutation,error", [
    ("wrong_floor", "RCP_DEVICE_FLOOR"),
    ("unknown_room", "RCP_DEVICE_ROOM"),
    ("wrong_anchor", "RCP_DEVICE_ANCHOR"),
    ("duplicate_id", "RCP_DEVICE_ID"),
    ("missing_control", "RCP_CONTROL_DEVICE"),
    ("cross_floor_control", "RCP_CONTROL_FLOOR"),
    ("invalid_controls", "RCP_CONTROL_SOURCE"),
])
def test_rcp_cad_rejects_contradictory_device_source_before_drawing(mutation, error) -> None:
    source = _architectural_input().dxf_composition
    assert source is not None
    light, switch = source.devices[:2]
    if mutation == "wrong_floor":
        light.floor_number = 2
    elif mutation == "unknown_room":
        light.room_id = "unresolved-room"
    elif mutation == "wrong_anchor":
        light.x_mm = 50000
    elif mutation == "duplicate_id":
        switch.id = light.id
    elif mutation == "missing_control":
        switch.properties["controlled_device_ids"] = ["missing-source-light"]
    elif mutation == "cross_floor_control":
        switch.properties["controlled_device_ids"] = [str(source.devices[2].id)]
    else:
        switch.properties["controlled_device_ids"] = None
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    with pytest.raises(ValueError, match=error):
        draw_reflected_ceiling_view(document.modelspace(), source.floors[0], source.devices,
            offset_x=0, offset_y=0, audit_tag="local-unit", ceiling_height_m=None)
    assert len(document.modelspace()) == 0, "Do not leave a plausible but invalid partial drawing"


@pytest.mark.asyncio
async def test_rcp_roof_and_site_features_are_source_linked() -> None:
    generated = await DXFGenerator().generate(_architectural_input())
    manifest, documents = _read_floor_documents(generated.content)

    required_markers = {
        "RCP_LIGHT",
        "RCP_SWITCH",
        "RCP_CONTROL",
        "RCP_LEGEND",
        "RCP_MATERIAL_SCHEDULE",
        "RCP_DIMENSION",
        "ROOF_AREA",
        "ROOF_DIMENSION",
        "ROOF_GUTTER",
        "ROOF_DOWNSPOUT",
        "ROOF_DRAIN_FLOW",
        "ROAD_FRONTAGE",
        "SITE_UTILITY",
        "SITE_ACCESS",
        "SITE_DRAINAGE",
        "SITE_DIMENSION",
    }
    for marker in required_markers:
        assert any(_entities_with_xdata(document, marker) for document in documents), (
            marker
        )

    assert any(
        _entities_with_xdata(
            document,
            "controlled_device_id=" + str(_stable_uuid("floor-1-ceiling-light")),
        )
        for document in documents
    )
    assert any(
        _entities_with_xdata(document, "road_width_m=6.0") for document in documents
    )
    assert any(
        _entities_with_xdata(document, "plan_area_m2=66.240") for document in documents
    )
    assert not any(
        _entities_with_xdata(document, "SITE_FEATURES_NEEDS_DATA")
        for document in documents
    )

    auxiliary = {
        sheet["layout_name"]: sheet
        for floor in manifest["floors"]
        for sheet in floor["auxiliary_sheets"]
    }
    assert {"RCP-F1", "ROOF-PLAN", "SITE-PLAN"} <= set(auxiliary)
    assert auxiliary["RCP-F1"]["entity_count"] >= 20
    assert auxiliary["ROOF-PLAN"]["entity_count"] >= 20
    assert auxiliary["SITE-PLAN"]["entity_count"] >= 20

    scorecards = _read_sheet_scorecards(generated.content)
    assert scorecards["schema"] == "scaffold.drawing_sheet_scorecards/2"
    # This legacy input has no frozen roof; a fabricated triangle formerly
    # supplied enough markers to turn this semantic-only test green.
    assert scorecards["semantic_presence_verdict"] == "FAIL"
    assert scorecards["local_verdict"] == "FAIL"
    elevations = [row for row in scorecards["scorecards"] if row["model_kind"] == "building_elevation"]
    assert len(elevations) == 4
    assert all(not next(c for c in row["criteria"] if c["name"] == "roof_profile")["pass"]
               for row in elevations)
    assert all(row["local_verdict"] == "FAIL"
               and "missing_required_geometry:roof_profile" in row["hard_failures"]
               for row in elevations)
    assert scorecards["final_verdict"] == "FAIL"
    assert scorecards["unverified_final_gates"] == [], "Local failure precedes pending human acceptance"
    assert (
        "drafting_semantic_presence"
        in scorecards["contract"]["semantic_categories"]
    )
    assert "drafting_visual_quality" not in scorecards["contract"][
        "semantic_categories"
    ]
    assert scorecards["sheet_count"] == manifest["auxiliary_sheet_count"]
    roof, = [row for row in scorecards["scorecards"] if row["model_kind"] == "roof_plan"]
    assert roof["local_verdict"] == roof["semantic_presence_verdict"] == "FAIL"
    assert "roof_geometry_source_unavailable" in roof["hard_failures"]
    edges, = [c for c in roof["criteria"] if c["name"] == "ridge_and_hip_geometry"]
    assert edges["pass"] is False and edges["evidence"] == {"source_bound": False}
    assert scorecards["errors"][0] == "CAD_ROOF_SOURCE: 'solved_geometry'"
    assert all(
        scorecard["semantic_presence_score"] >= 80.0
        and scorecard["semantic_presence_verdict"] == (
            "FAIL" if scorecard["source_status"] == "needs_data" else "PASS")
        and scorecard["score"] == scorecard["semantic_presence_score"]
        and scorecard["local_verdict"] == (
            "FAIL" if scorecard["source_status"] == "needs_data" else "PASS")
        and all(
            category["percent"] >= 80.0
            for category in scorecard["category_scores"].values()
        )
        for scorecard in scorecards["scorecards"]
        if scorecard["model_kind"] not in {"building_elevation", "roof_plan"}
    )

    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        names = set(package.namelist())
        assert {
            "proofs/cad_package_contract.json",
            "proofs/cad_truth_manifest.json",
            "proofs/standards_report.json",
            "proofs/engineering_gaps.json",
            "proofs/calculation_truth_audit.json",
            "proofs/cad_discipline_truth.json",
            "proofs/cad_acceptance_verdict.json",
        } <= names
        manifest = json.loads(package.read("manifest.json"))
        cad_contract = json.loads(package.read("proofs/cad_package_contract.json"))
        calculation_truth = json.loads(
            package.read("proofs/calculation_truth_audit.json")
        )
        cad_truth = json.loads(package.read("proofs/cad_discipline_truth.json"))
        assert manifest["cad_package_contract"]["delivery_status"] == (
            "DISCIPLINE_PACKAGE_TRUTH_VERIFIED_NEEDS_DRAFTING_NATIVE_HUMAN_LIVE"
        ), cad_truth["errors"]
        assert manifest["cad_truth_gate"]["verdict"] == "PASS"
        assert manifest["cad_acceptance"]["verdict"] == "NEEDS_EVIDENCE"
        assert {
            "A-ARCH.dxf",
            "E-ELECTRICAL.dxf",
            "S-STRUCTURAL-PRELIM.dxf",
        } <= names
        assert cad_contract["drawing_model_hash"] == manifest["drawing_set"][
            "model_hash"
        ]
        assert manifest["calculation_truth"]["truth_status"] == (
            calculation_truth["truth_status"]
        )
        assert calculation_truth["truth_status"] == "FAIL"
        assert any("manifest is missing" in error for error in calculation_truth["errors"])
        for key, proof_path in manifest["cad_package_contract"]["proofs"].items():
            assert hashlib.sha256(package.read(proof_path)).hexdigest() == (
                manifest["cad_package_contract"]["proof_hashes"][key]
            )


@pytest.mark.asyncio
async def test_missing_site_services_are_reported_not_invented() -> None:
    input_data = _architectural_input()
    assert input_data.dxf_composition is not None
    assert input_data.dxf_composition.site_boundary is not None
    input_data.dxf_composition.site_boundary.utility_connections = []
    input_data.dxf_composition.site_boundary.access_points = []
    input_data.dxf_composition.site_boundary.drainage_routes = []

    generated = await DXFGenerator().generate(input_data)
    _manifest, document = _read_floor_one(generated.content)

    assert _entities_with_xdata(document, "SITE_FEATURES_NEEDS_DATA")
    assert not _entities_with_xdata(document, "SITE_UTILITY")
    assert not _entities_with_xdata(document, "SITE_ACCESS")
    assert not _entities_with_xdata(document, "SITE_DRAINAGE")

    scorecards = _read_sheet_scorecards(generated.content)
    site_scorecard = next(
        scorecard
        for scorecard in scorecards["scorecards"]
        if scorecard["layout_name"] == "SITE-PLAN"
    )
    assert site_scorecard["local_verdict"] == "FAIL"
    assert "unresolved_source_markers" in site_scorecard["hard_failures"]
    assert scorecards["local_verdict"] == "FAIL"


@pytest.mark.asyncio
async def test_auxiliary_source_gaps_cannot_be_averaged_or_declared_away() -> None:
    from app.services.generators.drawing_sheet_scorecard import _score_sheet

    generated = await DXFGenerator().generate(_architectural_input())
    manifest, document = _read_floor_one(generated.content)
    summaries = {row["layout_name"]: row for row in manifest["floors"][0]["auxiliary_sheets"]}
    elevation = summaries["ELEV-SOUTH"]
    actual = _score_sheet(document, elevation)
    assert actual["local_verdict"] == "FAIL", actual
    assert "unresolved_source_status:needs_data" in actual["hard_failures"]
    assert "missing_required_geometry:roof_profile" in actual["hard_failures"]

    site = summaries["SITE-PLAN"]
    baseline = _score_sheet(document, site)
    assert baseline["local_verdict"] == "PASS", baseline
    for status in (None, "", "unknown", "needs_data", "needs_engineer_input", "invented_verified"):
        changed = {**site, "source_status": status}
        report = _score_sheet(document, changed)
        assert report["score"] >= 80, "Controls must expose a high-score false PASS"
        assert report["local_verdict"] == "FAIL", (status, report)
        assert any(row.startswith("unresolved_source_status:") for row in report["hard_failures"])

    stream = io.StringIO()
    document.write(stream)
    for marker, criterion in (("SITE_BUILDING_ROOM", "building_footprint"),
                              ("SITE_ACCESS", "utility_and_access")):
        changed = ezdxf.read(io.StringIO(stream.getvalue()))
        for entity in list(changed.modelspace()):
            if "sheet_layout=SITE-PLAN" in _xdata(entity) and marker in _xdata(entity):
                changed.modelspace().delete_entity(entity)
        summary = {**site, "source_status": "verified", "entity_count": sum(
            "sheet_layout=SITE-PLAN" in _xdata(row) for row in changed.modelspace())}
        report = _score_sheet(changed, summary)
        assert report["score"] >= 80
        assert report["local_verdict"] == "FAIL", (marker, report)
        assert f"missing_required_geometry:{criterion}" in report["hard_failures"]

    for marker in ("ELEVATION_ROOF_GAP", "SECTION_OPENING_ASSEMBLY_GAP", "SITE_FEATURES_NEEDS_DATA"):
        changed = ezdxf.read(io.StringIO(stream.getvalue()))
        entity = next(row for row in changed.modelspace() if "sheet_layout=SITE-PLAN" in _xdata(row))
        entity.set_xdata(APPID_SCAFFOLD, [(1000, APPID_SCAFFOLD), (1000, marker),
                                         (1000, "sheet_layout=SITE-PLAN"), (1000, "source_status=verified")])
        report = _score_sheet(changed, site)
        assert report["local_verdict"] == "FAIL", (marker, report)
        assert "unresolved_source_markers" in report["hard_failures"]

    for status in ("", "unknown", "needs_data", "needs_engineer_input", "invented_verified"):
        changed = ezdxf.read(io.StringIO(stream.getvalue()))
        entity = next(row for row in changed.modelspace() if "SITE_BUILDING_ROOM" in _xdata(row)
                      and "sheet_layout=SITE-PLAN" in _xdata(row))
        tags = [tag for tag in entity.get_xdata(APPID_SCAFFOLD)
                if not str(tag.value).startswith("source_status=")]
        entity.set_xdata(APPID_SCAFFOLD, [*tags, (1000, f"source_status={status}")])
        report = _score_sheet(changed, {**site, "source_status": "verified"})
        assert report["local_verdict"] == "FAIL", (status, report)
        assert "unresolved_entity_source_status" in report["hard_failures"]
        criterion = next(row for row in report["criteria"] if row["name"] == "no_unresolved_source_markers")
        assert criterion["evidence"]["unresolved_entities"][0]["handle"] == entity.dxf.handle

    changed = ezdxf.read(io.StringIO(stream.getvalue()))
    for entity in list(changed.modelspace()):
        if "sheet_layout=ELEV-SOUTH" in _xdata(entity) and any(tag.endswith("_GAP") for tag in _xdata(entity)):
            changed.modelspace().delete_entity(entity)
    forged = {**elevation, "source_status": "verified", "entity_count": sum(
        "sheet_layout=ELEV-SOUTH" in _xdata(row) for row in changed.modelspace())}
    report = _score_sheet(changed, forged)
    assert report["score"] >= 80
    assert report["local_verdict"] == "FAIL", report
    assert "missing_required_geometry:roof_profile" in report["hard_failures"]


@pytest.mark.asyncio
async def test_scorecard_proof_is_recomputed_instead_of_trusted() -> None:
    generated = await DXFGenerator().generate(_architectural_input())
    with zipfile.ZipFile(io.BytesIO(generated.content)) as source:
        bundle = {name: source.read(name) for name in source.namelist()}

    proof_path = "proofs/drawing_sheet_scorecards.json"
    proof = json.loads(bundle[proof_path])
    proof["scorecards"][0]["score"] = 12.0
    proof["local_verdict"] = "PASS"
    proof["errors"] = []
    for row in proof["scorecards"]:
        row["local_verdict"] = "PASS"
    tampered_proof = json.dumps(proof, indent=2, sort_keys=True).encode("utf-8")
    manifest = json.loads(bundle["manifest.json"])
    manifest["sheet_scorecards"]["sha256"] = hashlib.sha256(tampered_proof).hexdigest()
    bundle[proof_path] = tampered_proof
    bundle["manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")

    tampered_buffer = io.BytesIO()
    with zipfile.ZipFile(
        tampered_buffer,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as target:
        for name, payload in bundle.items():
            target.writestr(name, payload)

    verdict = verify_dxf_zip_quality(tampered_buffer.getvalue())
    anti_forgery = next(
        check
        for check in verdict["checks"]
        if check["check"] == "drawing_sheet_scorecard_anti_forgery"
    )
    assert anti_forgery["pass"] is False
    assert (
        "Drawing sheet scorecard does not match recomputed DXF semantics"
        in verdict["errors"]
    )
    local_contract = next(row for row in verdict["checks"]
                          if row["check"] == "drawing_sheet_scorecard_local_contract")
    assert local_contract["pass"] is False, "Report actual recomputed defects, not forged PASS"
    assert {"ELEV-SOUTH", "ELEV-NORTH", "ELEV-WEST", "ELEV-EAST"} <= set(local_contract["failed_sheets"])
    south = next(row for row in local_contract["failed_sheet_details"] if row["layout_name"] == "ELEV-SOUTH")
    assert "missing_required_geometry:roof_profile" in south["hard_failures"]
    assert any(row["name"] == "roof_profile" for row in south["failed_criteria"])
    live = runpy.run_path(str(Path(__file__).resolve().parents[4] / "scratch/test_live_file_open_artifacts.py"))
    live_report = live["_load_cad_quality_oracle"]()(tampered_buffer.getvalue())
    assert live_report["verdict"] == "FAIL"
    assert next(row for row in live_report["checks"]
                if row["check"] == "drawing_sheet_scorecard_local_contract") == local_contract


@pytest.mark.asyncio
@pytest.mark.parametrize("extra_gap_count", [0, 75])
async def test_basis_notes_export_without_fonts(
    monkeypatch: pytest.MonkeyPatch, extra_gap_count: int,
) -> None:
    """A source warning must not amplify annotation scale until export fails."""
    from ezdxf.fonts import fonts

    monkeypatch.setattr(fonts, "font_manager", fonts.FontManager())
    monkeypatch.setattr(fonts.TrueTypeFont, "_glyph_caches", {})
    monkeypatch.setattr(fonts.ShapeFileFont, "_glyph_caches", {})
    from dataclasses import replace

    from app.services.generators import cad_package_contract as contracts
    from app.services.generators.discipline_dxf_package import _entity_bounds

    original_structural = contracts._structural_contract

    def structural_with_notes(composition, validation):
        contract = original_structural(composition, validation)
        assert contract is not None
        return replace(contract, gaps=(*contract.gaps, *(
            contracts.EngineeringGap(
                code=f"TEST_SOURCE_NOTE_{index}", discipline="structural",
                severity="warning", message=(
                    f"Source warning {index}: preserve every word and terminal value "
                    + "LONG_UNBROKEN_SOURCE_TOKEN_" * 9 + f" END-{index}"
                ),
            ) for index in range(extra_gap_count)
        )))

    monkeypatch.setattr(contracts, "_structural_contract", structural_with_notes)
    data = _architectural_input()
    for footing in data.dxf_composition.footings.footings:
        footing["column_id"] = str(_stable_uuid("column-without-geometry"))
    generated = await DXFGenerator().generate(data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        contract = json.loads(package.read("proofs/cad_package_contract.json"))
        manifest = json.loads(package.read("manifest.json"))
        structural = next(file for file in contract["files"] if file["discipline"] == "structural")
        document = ezdxf.read(io.StringIO(package.read(structural["file_name"]).decode("utf-8")))
    assert any(gap["code"] == "column_intersection_needs_source_geometry" for gap in structural["gaps"])
    sheets = [sheet for sheet in structural["sheets"] if sheet["model_kind"] == "structural_basis"]
    assert len(sheets) > 1 if extra_gap_count else len(sheets) == 1
    assert [sheet["sheet_id"] for sheet in sheets] == [
        "S-000" if index == 1 else f"S-000-{index:02d}"
        for index in range(1, len(sheets) + 1)
    ]
    delivered = next(file for file in manifest["cad_package_contract"]["discipline_files"]
                     if file["discipline"] == "structural")
    assert {sheet["sheet_id"] for sheet in delivered["sheets"]} == {
        sheet["sheet_id"] for sheet in structural["sheets"]
    }
    reconstructed = {}
    note_entities = []
    for sheet in sheets:
        assert sheet["basis_page_count"] == len(sheets)
        assert len(sheet["basis_note_rows"]) <= 34
        assert {gap["code"] for gap in structural["gaps"]} <= set(sheet["gap_codes"])
        for discipline in contract["files"]:
            for index_sheet in discipline["sheets"]:
                if index_sheet["model_kind"] == "architecture_index":
                    assert {gap["code"] for gap in discipline["gaps"]} <= set(index_sheet["gap_codes"])
        assert document.layout(sheet["sheet_id"]) is not None
        entities = _entities_with_xdata(document, "cad_sheet_id=" + sheet["sheet_id"])
        rows = [entity for entity in entities if any(
            value.startswith("basis_source_note_index=") for value in _xdata(entity)
        )]
        assert [entity.dxf.text for entity in rows] == [row["text"] for row in sheet["basis_note_rows"]]
        bounds = _entity_bounds(rows)
        assert bounds[2] - bounds[0] <= 25_000.0
        assert bounds[3] - bounds[1] <= 18_000.0
        summary = next(item for item in delivered["sheets"] if item["sheet_id"] == sheet["sheet_id"])
        assert summary["viewport_scale"] == "1:100"
        assert all(entity.dxf.height / 100 >= 2.5 for entity in rows)
        note_entities.extend(rows)
    for entity in note_entities:
        index = next(value.split("=", 1)[1] for value in _xdata(entity)
                     if value.startswith("basis_source_note_index="))
        reconstructed[index] = reconstructed.get(index, "") + entity.dxf.text
    for gap in structural["gaps"]:
        expected = f"GAP: {gap['code'].replace('_', ' ')} / {gap['message']}"
        assert any("gap_code=" + gap["code"] in _xdata(entity) for entity in note_entities)
        assert expected in reconstructed.values(), "Full source warning must survive page boundaries"
    for standard in structural["standards"]:
        assert (f"STANDARD: {standard['authority_id']} / {standard['version']} / "
                f"{standard['activation_status'].replace('_', ' ')}") in reconstructed.values()
    assert "NOT FOR CONSTRUCTION - ENGINEER REVIEW REQUIRED" in reconstructed.values()
    # Negative control: dropping a visible continuation fragment loses source truth.
    assert len(note_entities) > 1
    removed = note_entities.pop(-2)
    removed_index = next(value.split("=", 1)[1] for value in _xdata(removed)
                         if value.startswith("basis_source_note_index="))
    tampered = "".join(entity.dxf.text for entity in note_entities
                       if "basis_source_note_index=" + removed_index in _xdata(entity))
    assert tampered != reconstructed[removed_index]
