"""A-12 page one: visible floor, complete text boxes and table fallback."""

from typing import Any
import unicodedata

import pytest
from PIL import Image
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely.geometry import box

from app.services.bim_lapin.preview_renderer import render_scene_preview_png
from app.services.generators.arch_3d_sheets_generator import (
    _cutaway_caption,
    _label_box,
    _label_pixels_clear,
    _project_cutaway_point,
    _rgb_reader,
    _room_inventory,
    _wrap_room_name,
)
from app.services.generators.pdf_fonts import get_pdf_font_name


@pytest.mark.parametrize("blocked", [(10, 10), (19, 19), (10, 19), (19, 10), (15, 15)])
def test_entire_label_must_be_clear(blocked: tuple[int, int]) -> None:
    mask = Image.new("L", (40, 40), 255)
    crop = [5, 5, 35, 35]
    origin = (30.0, 40.0)
    # Fractional PDF edges, rounded out to pixels x=[10,20), y=[10,20).
    bounds = (32.6, 47.6, 37.4, 52.4)
    assert _label_pixels_clear(mask, bounds, crop, origin, 0.5)
    mask.putpixel(blocked, 0)
    assert not _label_pixels_clear(mask, bounds, crop, origin, 0.5)


def test_label_wider_than_cropped_view_is_rejected() -> None:
    mask = Image.new("L", (40, 40), 255)
    assert not _label_pixels_clear(mask, (0, 0, 31, 10), [5, 5, 35, 35], (0, 0), 1)


@pytest.mark.parametrize("supersample", [1, 2])
@pytest.mark.parametrize("obstacle", ["empty", "furniture", "wall"])
def test_rendered_obstacles_block_floor_label(supersample: int, obstacle: str) -> None:
    scene: dict[str, Any] = {
        "slabs": [{
            "id": "slab", "z_top_m": 0.0, "thickness_m": 0.15,
            "exterior_m": [[0, 0], [8, 0], [8, 8], [0, 8]],
        }],
        "furniture": [{
            "id": "table", "x_m": 3.0, "y_m": 3.0, "z_bottom_m": 0.0,
            "width_m": 2.0, "depth_m": 2.0, "height_m": 0.75,
        }] if obstacle == "furniture" else [],
        "walls": [{
            "id": "wall", "start_m": [2.0, 4.0], "end_m": [6.0, 4.0],
            "length_m": 4.0, "thickness_m": 0.2, "height_m": 2.8,
        }] if obstacle == "wall" else [],
    }
    projection: dict[str, Any] = {}
    png = render_scene_preview_png(
        scene, mode="technical_hidden_line", cut_z_m=1.45, show_site=False,
        show_roof=False, width=320, height=280, azimuth_deg=-40, elevation_deg=35,
        supersample=supersample, projection_out=projection,
    )
    crop: list[int] = []
    _rgb_reader(png, crop_out=crop)
    mask = projection["label_safe"]
    assert mask.size == (320, 280)
    origin = (15.0, 20.0)
    for point, expected in [((4.0, 4.0, 0.0), obstacle == "empty"), ((2.0, 2.0, 0.0), True)]:
        x, y = _project_cutaway_point(point, projection, crop, origin, 0.5)
        bounds = (x - 3, y - 2, x + 3, y + 2)
        assert _label_pixels_clear(mask, bounds, crop, origin, 0.5) is expected


def test_label_moves_only_to_a_fully_clear_box_inside_its_room() -> None:
    mask = Image.new("L", (100, 60), 255)
    mask.paste(0, (45, 0, 55, 60))
    room = box(5, 5, 95, 55)
    occupied = [box(5, 5, 45, 55)]
    crop = [0, 0, 100, 60]
    rect = _label_box(room, mask, crop, (0, 0), 1, 24, 12, occupied)
    assert rect is not None
    assert room.covers(rect)
    assert rect.disjoint(occupied[0])
    assert rect.bounds[0] >= 55
    assert _label_pixels_clear(mask, rect.bounds, crop, (0, 0), 1)


def test_no_label_if_room_too_small_hidden_or_already_labelled() -> None:
    mask = Image.new("L", (80, 40), 255)
    crop = [0, 0, 80, 40]
    small = box(0, 0, 19, 30)
    room = box(0, 0, 80, 40)
    assert _label_box(small, mask, crop, (0, 0), 1, 20, 12, []) is None
    assert _label_box(room, mask, crop, (0, 0), 1, 20, 12, [room]) is None
    mask.paste(0, (0, 0, 80, 40))
    assert _label_box(room, mask, crop, (0, 0), 1, 20, 12, []) is None


def test_inventory_keeps_unplaced_thai_name_separate_by_floor() -> None:
    spaces: list[dict[str, Any]] = [
        {"id": "room", "floor_id": floor, "floor_number": n, "code": "R",
         "name": "ห้องนอน", "area_sqm": 8.5}
        for n, floor in enumerate(("lower", "upper"), start=1)
    ]
    missing, labelled = _room_inventory(spaces, {("upper", "room")})
    assert missing == [("F1", "ห้องนอน", "8.5 ตร.ม.")]
    assert labelled == [("F2", "ห้องนอน", "8.5 ตร.ม.")]


def test_cut_height_is_relative_and_both_absolute_levels_use_source() -> None:
    storey = {"id": "upper", "floor_number": 2, "elevation_m": 3.125}
    floor = {"id": "upper", "floor_number": 2, "level_z_m": 3.125}
    spec = {"_architecture_geometry_snapshot": {"floors": [floor]}}
    assert _cutaway_caption(spec, storey, 4.575) == (
        "FFL +3.125 ม. | ตัดสูง 1.45 ม. จาก FFL | ระดับตัด +4.575 ม."
    )


@pytest.mark.parametrize("source", [{}, {"level_z_m": 3.1}, {"id": "other", "level_z_m": 3.0}])
def test_unverified_elevation_is_not_printed_as_absolute_ffl(source: dict[str, Any]) -> None:
    storey = {"id": "upper", "floor_number": 2, "elevation_m": 3.0}
    floor = {"id": "upper", "floor_number": 2, **source}
    spec = {"architecture_geometry": {"floors": [floor]}}
    assert _cutaway_caption(spec, storey, 4.45) == "ตัดสูง 1.45 ม. จาก FFL | ไม่มีระดับ FFL ยืนยัน"


def test_unspaced_thai_inventory_name_wraps_without_losing_marks() -> None:
    name = "ห้องน้ำชั้นล่าง" * 4
    font = get_pdf_font_name(bold=False)
    width = stringWidth("ห้องน้ำชั้น", font, 11.5)
    lines = _wrap_room_name(name, font, 11.5, width).splitlines()
    assert len(lines) > 1
    assert "".join(lines) == name
    assert all(not unicodedata.category(line[0]).startswith("M") for line in lines)
    assert all(stringWidth(line, font, 11.5) <= width for line in lines)
