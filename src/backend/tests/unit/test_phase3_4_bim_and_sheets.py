"""Unit tests for Phase 3 (3D LOD 250, Multi-Roof Parapet, Dual-Mode Renderer, BriefMode) & Phase 4 (A-00, A-11, A-12, A-24)."""

from __future__ import annotations

import io
import uuid
from typing import Any

import pymupdf
import pytest
from PIL import Image

from app.services.bim_lapin.ifc4_writer import render_ifc4_step
from app.services.bim_lapin.preview_renderer import _build_scene_mesh, render_scene_preview_png
from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
from app.services.generators.arch_3d_sheets_generator import Arch3DSheetsGenerator
from app.services.generators.base import GeneratorInput
from app.services.generators.cover_index_generator import CoverIndexGenerator
from app.services.generators.opening_detail_sheet_generator import OpeningDetailSheetGenerator
from app.services.generators.standard_lintel_detail_generator import StandardLintelDetailGenerator
from src.ai.rag.brief_contract import _parse_roof, _follow_up_choices, ROOF_TYPE_QUESTION


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    return None


def _sample_snapshot(*, modern_parapet: bool = False) -> dict[str, Any]:
    f1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-f1"))
    f2_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-f2"))
    r1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-r1"))
    r2_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-r2"))
    w1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-w1"))
    w2_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-w2"))
    w3_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-w3"))
    w4_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-w4"))
    w5_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-w5"))
    spec_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-spec"))

    fp_mm = [[0.0, 0.0], [6000.0, 0.0], [6000.0, 8000.0], [0.0, 8000.0]]
    roof_face_mm = [
        [0.0, 0.0, 6200.0],
        [6000.0, 0.0, 6200.0],
        [6000.0, 8000.0, 6900.0],
        [0.0, 8000.0, 6900.0],
    ]
    return {
        "spec_id": spec_id,
        "program": {"floor_count": {"value": 2}, "bedroom_count": {"value": 3}, "bathroom_count": {"value": 2}},
        "site": {"land_area_sqw": {"value": 60}},
        "roof": (
            {"type": "mono_pitch", "slope": 5.0, "parapet": True, "roof_style": "modern_parapet"}
            if modern_parapet
            else {"type": "hip_roof", "slope": 25.0}
        ),
        "architecture_geometry": {
            "floors": [
                {"id": f1_id, "floor_number": 1, "name": "Floor 1", "level_z_m": 0.0, "slab_thickness_m": 0.15, "storey_height_m": 3.0},
                {"id": f2_id, "floor_number": 2, "name": "Floor 2", "level_z_m": 3.0, "slab_thickness_m": 0.15, "storey_height_m": 3.0},
            ],
            "rooms": [
                {"id": r1_id, "floor_id": f1_id, "room_code": "LIV-01", "name": "Living Room", "room_type": "living_room", "area_sqm": 24.0},
                {"id": r2_id, "floor_id": f2_id, "room_code": "BED-01", "name": "Bedroom 1", "room_type": "bedroom", "area_sqm": 18.0},
            ],
            "boundaries": [
                {"room_id": r1_id, "floor_id": f1_id, "vertex_order": 0, "x_m": 0.0, "y_m": 0.0},
                {"room_id": r1_id, "floor_id": f1_id, "vertex_order": 1, "x_m": 6.0, "y_m": 0.0},
                {"room_id": r1_id, "floor_id": f1_id, "vertex_order": 2, "x_m": 6.0, "y_m": 4.0},
                {"room_id": r1_id, "floor_id": f1_id, "vertex_order": 3, "x_m": 0.0, "y_m": 4.0},
                {"room_id": r2_id, "floor_id": f2_id, "vertex_order": 0, "x_m": 0.0, "y_m": 0.0},
                {"room_id": r2_id, "floor_id": f2_id, "vertex_order": 1, "x_m": 6.0, "y_m": 0.0},
                {"room_id": r2_id, "floor_id": f2_id, "vertex_order": 2, "x_m": 6.0, "y_m": 3.0},
                {"room_id": r2_id, "floor_id": f2_id, "vertex_order": 3, "x_m": 0.0, "y_m": 3.0},
            ],
            "walls": [
                {"id": w1_id, "floor_id": f1_id, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 6.0, "end_y_m": 0.0, "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True},
                {"id": w2_id, "floor_id": f1_id, "start_x_m": 6.0, "start_y_m": 0.0, "end_x_m": 6.0, "end_y_m": 8.0, "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True},
                {"id": w3_id, "floor_id": f1_id, "start_x_m": 6.0, "start_y_m": 8.0, "end_x_m": 0.0, "end_y_m": 8.0, "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True},
                {"id": w4_id, "floor_id": f1_id, "start_x_m": 0.0, "start_y_m": 8.0, "end_x_m": 0.0, "end_y_m": 0.0, "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True},
                # Both storeys need a closed perimeter. One wall makes a zero-area upper slab.
                *[
                    {"id": w5_id if i == 0 else str(uuid.uuid5(uuid.NAMESPACE_DNS, f"p34-w{5 + i}")),
                     "floor_id": f2_id, "start_x_m": a[0] / 1000, "start_y_m": a[1] / 1000,
                     "end_x_m": b[0] / 1000, "end_y_m": b[1] / 1000,
                     "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True}
                    for i, (a, b) in enumerate(zip(fp_mm, fp_mm[1:] + fp_mm[:1], strict=True))
                ],
            ],
            "openings": [
                {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-d1")), "floor_id": f1_id, "host_wall_segment_id": w1_id, "opening_type": "door", "opening_subtype": "entry_single_swing", "opening_code": "D01", "position_along_wall_m": 1.0, "width_m": 1.0, "height_m": 2.1, "sill_height_m": 0.0},
                {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-w1")), "floor_id": f1_id, "host_wall_segment_id": w1_id, "opening_type": "window", "opening_subtype": "sliding_window", "opening_code": "W01", "position_along_wall_m": 3.2, "width_m": 1.6, "height_m": 1.2, "sill_height_m": 0.9},
            ],
            "ancillary_geometry": {
                "columns": [
                    {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-c1")), "floor_id": f1_id, "floor_number": 1, "column_label": "C1", "x_m": 0.0, "y_m": 0.0, "section_width_m": 0.2, "section_depth_m": 0.2, "height_m": 3.0},
                ],
                "stair_shafts": [
                    {
                        "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-st1")),
                        "floor_id": f1_id,
                        "x_m": 0.2,
                        "y_m": 4.2,
                        "width_m": 2.2,
                        "length_m": 3.6,
                        "properties": {
                            "stair_geometry": {
                                "rise_mm": 187.5,
                                "flights": [
                                    {
                                        "id": "FLIGHT-1",
                                        "start_level_mm": 0.0,
                                        "treads": [
                                            {
                                                "id": f"T{i+1}",
                                                "vertices_mm": [
                                                    [300.0, 4200.0 + i * 260.0, (i + 1) * 187.5],
                                                    [1300.0, 4200.0 + i * 260.0, (i + 1) * 187.5],
                                                    [1300.0, 4200.0 + (i + 1) * 260.0, (i + 1) * 187.5],
                                                    [300.0, 4200.0 + (i + 1) * 260.0, (i + 1) * 187.5],
                                                ],
                                            }
                                            for i in range(6)
                                        ],
                                        "outer_rail_centreline_mm": [
                                            [1300.0, 4200.0, 1087.5],
                                            [1300.0, 5760.0, 2025.0],
                                        ],
                                    }
                                ],
                                "landings": [
                                    {
                                        "id": "LND-MID",
                                        "role": "intermediate",
                                        "level_mm": 1500.0,
                                        "vertices_mm": [[300.0, 5760.0, 1500.0], [2300.0, 5760.0, 1500.0], [2300.0, 6860.0, 1500.0], [300.0, 6860.0, 1500.0]],
                                    }
                                ],
                            }
                        },
                    }
                ],
                "roof_planes": [
                    {
                        "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-rf1")),
                        "slope_deg": 5.0 if modern_parapet else 25.0,
                        "properties": {
                            "solved_geometry": {
                                "roof_family": "mono_pitch" if modern_parapet else "hip",
                                "units": {"coordinates": "mm"},
                                "eave_elevation_mm": 6200.0,
                                "boundary_mm": fp_mm,
                                "inputs": {"footprint_mm": fp_mm, "overhang_mm": 0.0 if modern_parapet else 800.0, "slope_deg": 5.0 if modern_parapet else 25.0},
                                "faces": [{"id": "F1", "vertices_mm": roof_face_mm, "normal": [0.0, -0.087, 0.996]}],
                                "ridges": [],
                                "hips": [],
                            }
                        },
                    }
                ],
            },
        },
    }


def test_p3_stair_waist_palette_parapet_and_dual_renderer() -> None:
    run_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "p34-run-1"))
    snap_parapet = _sample_snapshot(modern_parapet=True)
    scene = compile_bim_3d_scene(
        design_run_id=run_id,
        project_name="Modern Parapet Test House",
        project_code="P-MOD01",
        spec_id=snap_parapet["spec_id"],
        input_snapshot=snap_parapet,
    )
    # P3-01: Sawtooth RC waist + oak tread caps
    from shapely.geometry import Polygon

    footprints = [Polygon(s["exterior_m"], s["holes_m"]) for s in scene["slabs"]]
    assert {s["floor_number"] for s in scene["slabs"]} == {1, 2}
    assert all(p.is_valid and p.area > 0 for p in footprints)
    flt = scene["stairs"][0]["flights"][0]
    assert "waist" in flt and len(flt["waist"]["profile_sz_m"]) >= 8
    assert all(pt[1] >= 0.0 for pt in flt["waist"]["profile_sz_m"])
    assert len(flt["tread_caps"]) == 6
    # P3-02: Modern Parapet + Inter-Storey Trim Bands
    assert len(scene["parapet_walls"]) == 4
    assert len(scene["roof_fascia"]) == 0
    assert len(scene["storey_trim_bands"]) >= 2

    # IFC4 contains new styles, PARAPET walls, stair_wood, balusters
    ifc_txt = render_ifc4_step(scene)
    assert ".PARAPET." in ifc_txt
    assert "Stair Tread Warm Oak" in ifc_txt
    assert "Plastered Column Ivory" in ifc_txt
    assert "Parapet Metal Coping" in ifc_txt

    # P3-03: Dual-Mode Local Renderer (cover_shaded + technical_hidden_line + cutaway + stair)
    png_cover = render_scene_preview_png(scene, mode="cover_shaded", width=480, height=320, supersample=1)
    png_tech = render_scene_preview_png(scene, mode="technical_hidden_line", width=480, height=320, cut_z_m=1.45, supersample=1)
    png_stair = render_scene_preview_png(scene, mode="technical_hidden_line", width=480, height=320, only_stairs=True, supersample=1)
    for raw in (png_cover, png_tech, png_stair):
        img = Image.open(io.BytesIO(raw))
        assert img.size == (480, 320)
        assert img.mode == "RGB"
        extrema = img.getextrema()
        assert any(hi > lo for lo, hi in extrema)


def test_cutaway_clips_stair_waist_and_sloping_rail_at_the_same_plane() -> None:
    from shapely import Polygon, box, union_all

    # A cutaway cannot cover a stair with a face across the floor opening.
    slab = {"exterior_m": [[0, 0], [0, 4], [4, 4], [4, 0]],
            "holes_m": [[[1, 1], [2, 1], [2, 3], [1, 3]]], "z_top_m": 3., "thickness_m": .15}
    for cap in (3., 2.95):
        mesh, _ = _build_scene_mesh({"slabs": [slab]}, mode="cover_shaded", cut_z_m=cap)
        for z in (cap, 2.85):
            faces = [Polygon([v[:2] for v in tri[:3]]) for tri in mesh
                     if tri[3] == "slab_interior" and all(abs(v[2] - z) < 1e-8 for v in tri[:3])]
            assert sum(t.area for t in faces) == pytest.approx(14.)
            assert union_all(faces).equals(box(0, 0, 4, 4).difference(box(1, 1, 2, 3)))
        assert len([t for t in mesh if all(1 <= v[0] <= 2 and 1 <= v[1] <= 3 for v in t[:3])]) == 8
    assert slab["z_top_m"] == 3.
    lower_waist = {
        "origin_m": [0.0, 0.0, 0.0],
        "run_dir_xy": [1.0, 0.0],
        "width_m": 1.0,
        "profile_sz_m": [[0.0, 0.0], [2.0, 1.4], [2.0, 1.6], [0.0, 0.2]],
    }
    upper_waist = {**lower_waist, "origin_m": [0.0, 2.0, 1.5]}
    scene = {
        "stairs": [
            {
                "flights": [{"waist": lower_waist}, {"waist": upper_waist}],
                "railings": [{"points_m": [[0.0, 0.0, 1.0], [2.0, 0.0, 2.6]]}],
            }
        ]
    }
    clipped, _ = _build_scene_mesh(
        scene, mode="technical_hidden_line", cut_z_m=1.45, only_stairs=True,
    )
    full, _ = _build_scene_mesh(scene, mode="technical_hidden_line", only_stairs=True)

    for style in ("stair", "frame"):
        clipped_vertices = [v for tri in clipped if tri[3] == style for v in tri[:3]]
        full_vertices = [v for tri in full if tri[3] == style for v in tri[:3]]
        assert max(v[2] for v in clipped_vertices) == pytest.approx(1.45)
        assert max(v[2] for v in full_vertices) > 2.0
    assert all(v[1] <= 1.0 for tri in clipped if tri[3] == "stair" for v in tri[:3])
    assert any(v[1] >= 1.0 for tri in full if tri[3] == "stair" for v in tri[:3])

    upper, _ = _build_scene_mesh(
        scene, mode="technical_hidden_line", stair_min_z_m=2.0,
        cut_z_m=2.5, only_stairs=True,
    )
    for style in ("stair", "frame"):
        vertices = [v for tri in upper if tri[3] == style for v in tri[:3]]
        assert min(v[2] for v in vertices) == pytest.approx(2.0)
        assert max(v[2] for v in vertices) == pytest.approx(2.5)


def test_p3_04_brief_contract_modern_parapet_parsing() -> None:
    parsed = _parse_roof("บ้าน 2 ชั้น หลังคาโมเดิร์นซ่อนหลังคา เมทัลชีท")
    assert parsed["type"] == "mono_pitch"
    assert parsed["parapet"] is True
    assert parsed["roof_style"] == "modern_parapet"
    assert parsed["slope"] == 5.0
    choices = _follow_up_choices(["supported_roof_type"], {})
    assert "หลังคาโมเดิร์นซ่อนหลังคา" in choices[ROOF_TYPE_QUESTION]


@pytest.mark.asyncio
async def test_p4_04_four_sweet_spot_generators_produce_valid_pdfs() -> None:
    snap = _sample_snapshot(modern_parapet=False)
    gen_input = GeneratorInput(
        project_id=uuid.uuid5(uuid.NAMESPACE_DNS, "p34-proj"),
        project_name="Thai BIM Sweet Spot House",
        project_code="P-BIM01",
        design_run_id=uuid.uuid5(uuid.NAMESPACE_DNS, "p34-run-2"),
        spec_version=1,
        spec_json=snap,
        calc_results={},
        boq_items=[],
        export_id=uuid.uuid5(uuid.NAMESPACE_DNS, "p34-exp-1"),
    )
    for gen, expected_pages, expected_token in (
        (CoverIndexGenerator(), 3, "A-00"),
        (OpeningDetailSheetGenerator(), 1, "D01"),
        (Arch3DSheetsGenerator(), 5, "A-12"),
        (StandardLintelDetailGenerator(), 1, "A-24"),
    ):
        res = await gen.generate(gen_input)
        assert res.file_format == "pdf"
        assert res.content.startswith(b"%PDF-")
        with pymupdf.open(stream=res.content, filetype="pdf") as pdf:
            assert len(pdf) == res.metadata["sheet_count"], res.document_code
            if isinstance(gen, OpeningDetailSheetGenerator):
                expected_pages += sum(len(res.metadata.get(key, ())) for key in
                                      ("open_area_details", "stair_details", "entry_stair_details",
                                       "opening_plans", "finish_sheets", "general_requirements"))
            elif isinstance(gen, StandardLintelDetailGenerator):
                expected_pages += len(res.metadata.get("opening_lintels", ()))
            elif isinstance(gen, Arch3DSheetsGenerator):
                assert res.metadata["sheet_ids"][:5] == [f"A-12/{i}" for i in range(1, 6)]
                assert res.metadata["has_stair_diagram"]
                expected_pages += len({view["sheet"] for view in res.metadata["section_views"]})
            elif isinstance(gen, CoverIndexGenerator):
                assert res.metadata["has_3d_cover_render"] and len(res.metadata["view_corners"]) == 4
            assert len(pdf) == expected_pages, (res.document_code, len(pdf), expected_pages)
            full_text = "\n".join(page.get_text() for page in pdf)
            assert expected_token in full_text
