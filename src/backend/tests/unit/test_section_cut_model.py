"""Closed gables, roof slope and landing levels in the measured cut, and its paired 3D cut."""
from __future__ import annotations

import copy
import json
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import ezdxf
import numpy as np
import pymupdf
import pytest

from app.services.bim_lapin.preview_renderer import _box_triangles, _ground_beams, _structure_mesh
from app.services.bim_lapin.section_cut_mesh import SectionCut, cut_faces, fill_cut, section_cuts
from app.services.calculators.roof_geometry import solve_rectangular_roof
from app.services.calculators.stair_geometry import solve_u_stair
from app.services.generators.arch_3d_section_sheet import cut_specifications, pipe_crossings
from app.services.generators.arch_3d_sheets_generator import Arch3DSheetsGenerator
from app.services.generators.base import DXFFloorInput, DXFRoofInput, DXFSectionLineInput, GeneratorInput
from app.services.generators.cad_truth_gate import _verify_section_closure_marks
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_section_elevation_views import draw_section_views
from app.services.generators.section_pdf_projection import _label
from app.services.generators.section_roof_closure import gable_closure_cuts, roof_slope_marks
from tests.unit.test_phase3_4_bim_and_sheets import _sample_snapshot
from tests.unit.test_section_dimensions import house, marked, tags


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks need no database."""


def roof(name: str) -> dict[str, Any]:
    """The MUJI gable beside its parking roof, or the HIP upper roof, at their reviewed sizes."""
    if name == "MUJI":
        x0, y0, x1, y1 = 5375.0, 3075.0, 12425.0, 13425.0
        solved = solve_rectangular_roof(
            footprint_mm=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)], roof_type="gable", slope_deg=26.0,
            eave_elevation_mm=3443.94, overhang_mm=600.0, gable_ridge_axis="X", attached_verge_x_mm=5300.0)
        provenance: dict[str, Any] = {"eave_elevation_mm": {"wall_top_mm": 3700.0}}
    else:
        x0, y0, x1, y1 = 2075.0, 8075.0, 12425.0, 13925.0
        solved = solve_rectangular_roof(
            footprint_mm=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)], roof_type="hip", slope_deg=25.0,
            eave_elevation_mm=5868.67, overhang_mm=600.0)
        provenance = {}
    return {"id": f"R1-{name}", "label": "R1", "vertices": [point[:2] for point in solved["boundary_mm"]],
            "properties": {"solved_geometry": solved, "input_provenance": provenance}}


def stair() -> dict[str, Any]:
    source = solve_u_stair(bottom_level_mm=0, top_level_mm=3200, origin_x_mm=8500.0, origin_y_mm=8900.0)
    bounds = source["reservation_mm"]
    return {"id": "ST-1", "bottom_floor_number": 1, "top_floor_number": 2, "x_mm": bounds["x"], "y_mm": bounds["y"],
            "width_mm": bounds["width"], "length_mm": bounds["length"], "properties": {"stair_geometry": source}}


def drawing(floors: list[DXFFloorInput], grids: list[dict[str, Any]] | None, lines: list[DXFSectionLineInput],
            planes: list[dict[str, Any]], shafts: list[dict[str, Any]] | None = None) -> Any:
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    for layer in ("A-ELEV", "A-ANNO", "A-WALL", "A-WIND", "A-CEIL", "A-GRID", "A-ROOF", "A-STAIR", "C-FOOT"):
        document.layers.new(layer)
    draw_section_views(document.modelspace(), floors, DXFRoofInput(planes=planes) if planes else None, None, lines,
                       offset_x=2000, offset_y=1000, audit_tag="unit-closure", stair_shafts=shafts,
                       grid_sources=grids, dimension_grids=grids)
    return document


def verify(document: Any, grids: list[dict[str, Any]] | None, lines: list[DXFSectionLineInput],
           planes: list[dict[str, Any]], shafts: list[dict[str, Any]] | None = None) -> tuple[list[Any], list[str]]:
    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    composition = {"section_lines": [asdict(line) for line in lines], "roof": {"planes": planes},
                   "stair_shafts": shafts or [], "structural_v2": {"grids": grids or []}}
    _verify_section_closure_marks(document=document, file_name="A-ARCH.dxf", composition=composition,
                                  tolerance_mm=.5, checks=checks, errors=errors)
    return checks, errors


def stations(document: Any, entity: Any, section: str) -> list[tuple[float, float]]:
    (ground,) = marked(document, "SECTION_GROUND", f"sheet_layout=SECTION-{section}")
    return [(x - ground.dxf.start.x, y - ground.dxf.start.y) for x, y in entity.get_points("xy")]


def test_muji_section_closes_both_gables_up_to_the_ridge() -> None:
    floors, grids, lines = house("MUJI")
    planes = [roof("MUJI")]
    document = drawing(floors, grids, lines, planes)
    checks, errors = verify(document, grids, lines, planes)
    assert errors == [] and len(checks) == 2
    walls = sorted(stations(document, entity, "A-A") for entity in marked(document, "SECTION_GABLE_WALL"))
    # The cut starts at X 1975. The gable walls stand on the axes at X 5375 and X 12425.
    for wall, axis in zip(walls, (5375.0, 12425.0), strict=True):
        xs, ys = [point[0] for point in wall], [point[1] for point in wall]
        assert (min(xs), max(xs)) == pytest.approx((axis - 1975 - 75, axis - 1975 + 75), abs=.5)
        assert (min(ys), max(ys)) == pytest.approx((3700.0, planes[0]["properties"]["solved_geometry"]["ridge_elevation_mm"]),
                                                   abs=.5)
    assert len(marked(document, "SECTION_GABLE_WALL_POCHE")) == 2
    # The cut along the ridge is level. The cut across it runs down both faces.
    assert marked(document, "SECTION_ROOF_SLOPE", "section_id=A-A") == []
    assert [row.dxf.text for row in marked(document, "SECTION_ROOF_SLOPE", "section_id=B-B")] == ["SLOPE 26\N{DEGREE SIGN}"] * 2


def test_hip_section_has_a_slope_and_no_gable() -> None:
    floors, grids, lines = house("HIP")
    planes = [roof("HIP")]
    document = drawing(floors, grids, lines, planes)
    assert verify(document, grids, lines, planes)[1] == []
    assert marked(document, "SECTION_GABLE_WALL") == []
    assert [row.dxf.text for row in marked(document, "SECTION_ROOF_SLOPE", "section_id=B-B")] == ["SLOPE 25\N{DEGREE SIGN}"] * 2


@pytest.mark.parametrize("change", [{"open_sided_canopy": True}, {"parapet": True}, {"roof_style": "modern_parapet"}])
def test_open_canopy_and_parapet_roofs_stay_without_a_gable_wall(change: dict[str, Any]) -> None:
    floors, grids, lines = house("MUJI")
    plane = roof("MUJI")
    plane["properties"].update(change)
    start, end = (1975.0, 8250.0), (13025.0, 8250.0)
    assert gable_closure_cuts(plane, plane["properties"]["solved_geometry"], start, end) == []
    document = drawing(floors, grids, lines, [plane])
    assert verify(document, grids, lines, [plane])[1] == []


def test_slope_is_only_printed_where_the_cut_follows_the_fall() -> None:
    rise = float(np.tan(np.radians(25)))
    assert roof_slope_marks([((0.0, 100.0), (3000.0, 100.0 + 3000 * rise))], 25.0) == [
        (1500.0, pytest.approx(100 + 1500 * rise), "SLOPE 25\N{DEGREE SIGN}")]
    # A level cut, a skew cut and a short face have no value to print.
    for span in (((0.0, 0.0), (3000.0, 0.0)), ((0.0, 0.0), (3000.0, 900.0)), ((0.0, 0.0), (2000.0, 2000 * rise))):
        assert roof_slope_marks([span], 25.0) == []


def test_section_gives_the_level_of_the_stair_landing() -> None:
    floors, grids, _ = house("HIP")
    shaft = stair()
    (landing,) = [row for row in shaft["properties"]["stair_geometry"]["landings"] if row["role"] == "intermediate"]
    x = min(point[0] for point in landing["vertices_mm"]) + 300.0
    lines = [DXFSectionLineInput("B-B", x, 2075.0, x, 14925.0, "looking_west", "calculated")]
    document = drawing(floors, grids, lines, [], [shaft])
    assert verify(document, grids, lines, [], [shaft])[1] == []
    (level,) = marked(document, "SECTION_STAIR_LEVEL")
    assert level.dxf.text == f"{landing['level_mm'] / 1000:+.2f}" == "+1.60"
    level.dxf.text = "+1.70"
    assert any("+1.60" in error for error in verify(document, grids, lines, [], [shaft])[1])


def test_closure_check_rejects_missing_moved_short_and_wrong_marks() -> None:
    floors, grids, lines = house("MUJI")
    planes = [roof("MUJI")]

    def first(document: Any, marker: str) -> Any:
        return marked(document, marker)[0]

    def shorten(document: Any) -> None:
        wall = first(document, "SECTION_GABLE_WALL")
        points = list(wall.get_points("xy"))
        low = min(y for _, y in points)
        wall.set_points([(x, min(y, low + 1000)) for x, y in points], format="xy")

    changes: dict[str, Callable[[Any], Any]] = {
        "missing wall": lambda document: document.modelspace().delete_entity(first(document, "SECTION_GABLE_WALL")),
        "missing fill": lambda document: document.modelspace().delete_entity(first(document, "SECTION_GABLE_WALL_POCHE")),
        "moved wall": lambda document: first(document, "SECTION_GABLE_WALL").translate(100, 0, 0),
        "short wall": shorten,
        "hidden wall": lambda document: first(document, "SECTION_GABLE_WALL").dxf.set("invisible", 1),
        "wrong slope": lambda document: first(document, "SECTION_ROOF_SLOPE").dxf.set("text", "SLOPE 30\N{DEGREE SIGN}"),
        "missing slope": lambda document: document.modelspace().delete_entity(first(document, "SECTION_ROOF_SLOPE")),
        "extra slope": lambda document: document.modelspace().add_entity(first(document, "SECTION_ROOF_SLOPE").copy()),
    }
    for name, change in changes.items():
        document = drawing(floors, grids, lines, planes)
        assert verify(document, grids, lines, planes)[1] == [], name
        change(document)
        assert verify(document, grids, lines, planes)[1], name


def test_run_without_the_civil_v2_grid_keeps_its_open_gable() -> None:
    floors, _, lines = house("MUJI")
    planes = [roof("MUJI")]
    document = drawing(floors, None, lines, planes)
    for marker in ("SECTION_GABLE_WALL", "SECTION_GABLE_WALL_POCHE", "SECTION_ROOF_SLOPE", "SECTION_STAIR_LEVEL"):
        assert marked(document, marker) == []
    assert verify(document, None, lines, planes) == ([], [])


@pytest.mark.parametrize("scale", [75, 100])
@pytest.mark.parametrize("name", ["HIP", "MUJI"])
def test_new_marks_do_not_cover_other_texts_at_the_printed_size(name: str, scale: int) -> None:
    floors, grids, lines = house(name)
    document = drawing(floors, grids, lines, [roof(name)])
    for line in lines:
        rows = [(_label(entity, scale), tags(entity)) for entity in document.modelspace()
                if entity.dxftype() == "TEXT" and f"sheet_layout=SECTION-{line.section_id}" in tags(entity)
                and not any("_GAP" in tag for tag in tags(entity))]
        for first, own in rows:
            if "SECTION_ROOF_SLOPE" not in own:
                continue
            for second, _ in rows:
                a, b = first.bounds, second.bounds
                assert second is first or a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (
                    first.text, second.text)


def solid(identity: int, style: str, x: float, y: float, z: float, w: float, d: float, h: float) -> list[Any]:
    return [(a, b, c, style, 1.0, identity) for a, b, c in _box_triangles(x, y, z, w, d, h)]


def test_cut_keeps_the_far_side_and_closes_each_solid() -> None:
    cut = SectionCut("A-A", (0.0, 1.0), (10.0, 1.0))
    assert cut.direction == "looking_north" and cut.place == "Y 1.000 m"
    far, near = solid(2, "wall", 5, 4, 0, 1, 1, 1), solid(3, "wall", 5, -2, 0, 1, 1, 1)
    # Solid 4 is a pipe-like shell: an outer box and an inner box with one identity.
    shell = solid(4, "slab_interior", 8, 1, 0, 4, 1, 4) + solid(4, "slab_interior", 8, 1, 1, 2, 1, 2)
    kept, faces = cut_faces([*solid(1, "wall", 3, 1, 0, 2, 1, 3), *far, *near, *shell], cut)
    assert faces.keys() == {1, 4}
    assert faces[1][0] == "wall" and faces[1][1].area == pytest.approx(6.0)
    assert faces[1][1].bounds == pytest.approx((2.0, 0.0, 4.0, 3.0))
    assert faces[4][1].area == pytest.approx(16.0 - 4.0)
    assert {row[5] for row in kept} == {1, 2, 4}
    assert min(float(point[1]) for row in kept for point in row[:3]) >= 1.0 - 1e-9
    assert len([row for row in kept if row[5] == 2]) == len(far)


def test_cut_fill_shows_concrete_where_a_wall_runs_through_a_beam() -> None:
    cut = SectionCut("B-B", (2.0, 0.0), (2.0, 10.0))
    _, faces = cut_faces([*solid(1, "wall", 2, 5, 0, 1, 2, 3), *solid(2, "beam", 2, 5, 2, 1, 2, 1)], cut)
    triangles, shown = fill_cut(faces.values(), cut, 10)
    assert shown == ["cut_concrete", "cut_masonry"]
    area: dict[str, float] = defaultdict(float)
    for a, b, c, style, _, identity in triangles:
        assert identity >= 10 and all(point[0] == pytest.approx(2.0) for point in (a, b, c))
        area[style] += float(np.linalg.norm(np.cross(b - a, c - a))) / 2
    assert area == pytest.approx({"cut_concrete": 2.0, "cut_masonry": 4.0})


def test_section_cuts_follow_the_line_and_carry_grids_and_levels() -> None:
    rows = [
        # An earlier run stored the wrong title for this direction.
        {"section_id": "B-B", "start_x_m": 8.535, "start_y_m": 2.075, "end_x_m": 8.535, "end_y_m": 14.925,
         "view_direction": "looking_east"},
        {"section_id": "A-A", "start_x_m": 1.075, "start_y_m": 9.15, "end_x_m": 13.425, "end_y_m": 9.15},
    ]
    grids = [{"axis_direction": "Y", "axis_label": "1", "position_m": 3.075},
             {"axis_direction": "X", "axis_label": "A", "position_m": 2.075},
             {"axis_direction": "X", "axis_label": "Z", "position_m": 99.0}]
    first, second = section_cuts(rows, grids, [0.0, 3.2])
    assert (first.section_id, first.direction, first.place, first.grids) == ("A-A", "looking_north", "Y 9.150 m", ((1.0, "A"),))
    assert (second.section_id, second.direction, second.place, second.grids) == ("B-B", "looking_west", "X 8.535 m", ((1.0, "1"),))
    assert first.levels == (0.0, 3.2)
    # A pipe is named where it passes through the cut, at its centre level there.
    pipes = [{"id": name, "dn_mm": 100, "basis": basis, "points": points} for name, basis, points in (
        ("SOIL-01", "source_xyz_centerline", [[5.0, 8.15, -.2], [5.0, 10.15, -.24]]),
        ("SOIL-02", "source_xyz_centerline", [[3.0, 8.0, 0.0], [3.0, 9.15, 0.5], [3.0, 11.0, 1.0]]),
        ("ALONG-01", "source_xyz_centerline", [[2.0, 9.15, 0.0], [6.0, 9.15, 0.0]]),
        ("OUTSIDE-01", "source_xyz_centerline", [[20.0, 8.0, 0.0], [20.0, 10.0, 0.0]]),
        ("NO-LEVEL-01", "plan_projection_only", [[5.0, 8.15], [5.0, 10.15]]))]
    scene = {"sanitary": {"pipes": pipes}}
    assert pipe_crossings(scene, first) == ["SOIL-02 DN100 +0.500", "SOIL-01 DN100 -0.220"]
    assert pipe_crossings(scene, second) == [] == pipe_crossings({}, second)
    with pytest.raises(ValueError, match="no usable cut line"):
        section_cuts([{**rows[0], "end_y_m": 2.075}])


def test_structure_mesh_names_each_member_and_ground_view_uses_only_low_beams() -> None:
    beam = {"code": "GB-01", "start_m": [0.0, 0.0], "end_m": [0.0, 8.0], "length_m": 8.0, "width_m": .2, "depth_m": .4,
            "top_z_m": -.15}
    scene = {
        "storeys": [{"elevation_m": 0.0}, {"elevation_m": 3.2}], "beams": [beam, {**beam, "code": "B2-01", "top_z_m": 3.2}],
        "foundations": [{"code": "F1", "center_m": [0.0, 2.0], "width_m": 1.2, "length_m": 1.2, "depth_m": .35, "top_z_m": -1.0}],
        "piles": [{"id": "pile-F1-1", "x_m": 0.0, "y_m": 2.0, "top_z_m": -1.25, "length_m": 6.0, "diameter_m": .22,
                   "length_requires_geotechnical_input": True}],
    }
    assert [row["code"] for row in _ground_beams(scene)] == ["GB-01"]
    triangles, owners = _structure_mesh(scene, 7)
    assert owners == {7: ("beam", "GB-01"), 8: ("beam", "B2-01"), 9: ("footing", "F1"), 10: ("pile", "pile-F1-1")}
    lowest = {identity: min(float(point[2]) for row in triangles if row[5] == identity for point in row[:3]) for identity in owners}
    # A pile without a surveyed length is a short stub, not an assumed 6 m pile.
    assert lowest == pytest.approx({7: -.55, 8: 2.8, 9: -1.35, 10: -1.95})


def test_cut_legend_names_known_types_and_admits_missing_ones() -> None:
    scene = {"slabs": [{"id": "S1", "thickness_m": .15}],
             "walls": [{"id": "W1", "wall_type_code": "BRK-150", "thickness_m": .15},
                       {"id": "W2", "wall_type_code": "wall_unspecified", "thickness_m": .15}]}
    planes = [{"id": "P1", "plane_label": "R1", "material": "metal_sheet", "slope_deg": 26.0}, {"id": "P2", "slope_deg": 2.0}]
    elements = {"slab": ["S1"], "wall": ["W1"], "roof": ["P1:F1"]}
    report = {"elements": elements, "codes": {"ceiling": ["ARCH-CEIL-GYP9"]}}
    assert cut_specifications(scene, planes, [report]) == {
        "cut_concrete": "พื้นหนา 150 มม.", "cut_masonry": "BRK-150 หนา 150 มม.",
        "cut_roof": "R1 เมทัลชีท 26\N{DEGREE SIGN}", "cut_board": "ARCH-CEIL-GYP9"}
    report = {"elements": {**elements, "wall": ["W2"]}, "codes": {}}
    assert cut_specifications(scene, planes, [report])["cut_masonry"] == "ยังไม่ระบุชนิดผนัง"
    scene["walls"][1]["wall_type_code"] = "wall_brick_150_nonbearing"
    assert cut_specifications(scene, planes, [report])["cut_masonry"] == "ผนังก่ออิฐไม่รับน้ำหนัก หนา 150 มม."


async def a12(snapshot: dict[str, Any]) -> Any:
    return await Arch3DSheetsGenerator().generate(GeneratorInput(
        project_id=uuid.uuid5(uuid.NAMESPACE_DNS, "cut-project"), project_name="Section cut house", project_code="P-CUT01",
        design_run_id=uuid.uuid5(uuid.NAMESPACE_DNS, "cut-run"), spec_version=1, spec_json=snapshot, calc_results={},
        boq_items=[], export_id=uuid.uuid5(uuid.NAMESPACE_DNS, "cut-export")))


@pytest.mark.asyncio
async def test_a12_adds_one_sheet_with_both_cuts_and_their_members() -> None:
    snapshot = _sample_snapshot()
    geometry = snapshot["architecture_geometry"]
    # The sample has only one upper-storey wall, so its wall bounding box
    # has zero depth. Use the existing upper room boundary as the slab source.
    upper = next(floor for floor in geometry["floors"] if floor["floor_number"] == 2)
    boundary = sorted(
        (point for point in geometry["boundaries"] if point["floor_id"] == upper["id"]),
        key=lambda point: point["vertex_order"],
    )
    upper["floor_plate_source"] = {"regions": [{
        "exterior_m": [[point["x_m"], point["y_m"]] for point in boundary],
        "holes_m": [],
    }]}
    # Supply the same room-owned finishes to both runs, before adding the section lines.
    snapshot.setdefault("architecture", {})["ceiling_finishes"] = [
        {
            "schema": "scaffold.ceiling_finish/1",
            "finish_id": str(uuid.uuid5(uuid.UUID(room["id"]), "ceiling")),
            "room_id": room["id"], "floor_id": room["floor_id"],
            "height_above_floor_mm": 2700.0, "material_ref": "UNIT-GYPSUM-PAINTED",
            "pattern": {"kind": "plain"}, "source_status": "explicit_design_input",
            "source_ref": {"source_id": snapshot["spec_id"], "source_path": f"architecture.ceiling_finishes[{i}]"},
        }
        for i, room in enumerate(geometry["rooms"])
    ]
    earlier = await a12(copy.deepcopy(snapshot))
    assert earlier.metadata["section_views"] == [] and "A-12/6" not in earlier.metadata["sheet_ids"]
    ancillary = snapshot["architecture_geometry"]["ancillary_geometry"]
    ancillary["structural_grids_v2"] = [
        {"id": f"G-{label}", "axis_direction": axis, "axis_label": label, "position_m": position}
        for axis, label, position in (("X", "A", 0.0), ("X", "B", 6.0), ("Y", "1", 0.0), ("Y", "2", 8.0))]
    ancillary["section_lines"] = [
        {"section_id": "A-A", "start_x_m": -1.0, "start_y_m": 2.0, "end_x_m": 7.0, "end_y_m": 2.0, "view_direction": "looking_north"},
        {"section_id": "B-B", "start_x_m": 3.0, "start_y_m": -1.0, "end_x_m": 3.0, "end_y_m": 9.0, "view_direction": "looking_west"}]
    ancillary["beams_v2"] = [
        {"id": code, "beam_code": code, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": x, "end_y_m": y,
         "width_m": .2, "depth_m": .4, "top_z_m": -.15} for code, x, y in (("GB-01", 0.0, 8.0), ("GB-02", 6.0, 0.0))]
    ancillary["foundations_v2"] = [
        {"id": "F1", "footing_code": "F1", "center_x_m": 0.0, "center_y_m": 2.0, "width_m": 1.2, "length_m": 1.2,
         "depth_m": .35, "top_z_m": -1.0}]
    result = await a12(snapshot)
    views = result.metadata["section_views"]
    assert json.loads(json.dumps(views)) == views
    assert [(row["section_id"], row["sheet"], row["place"], row["view_direction"]) for row in views] == [
        ("A-A", "A-12/6", "Y 2.000 m", "looking_north"), ("B-B", "A-12/6", "X 3.000 m", "looking_west")]
    # A-A crosses GB-01 and the footing. B-B only crosses GB-02.
    assert (views[0]["codes"]["beam"], views[0]["codes"]["footing"]) == (["GB-01"], ["F1"])
    assert views[1]["codes"]["beam"] == ["GB-02"] and "footing" not in views[1]["codes"]
    assert all({"cut_concrete", "cut_roof"} <= set(row["materials"]) for row in views)
    assert result.metadata["sheet_ids"] == [*earlier.metadata["sheet_ids"], "A-12/6"]
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        assert len(pdf) == result.metadata["sheet_count"] == earlier.metadata["sheet_count"] + 1
        text = pdf[-1].get_text()
        assert len(pdf[-1].get_images()) >= 2
    for value in ("A-12/6", "A-A", "B-B", "GB-01", "GB-02", "F1", "2.000", "3.000"):
        assert value in text
