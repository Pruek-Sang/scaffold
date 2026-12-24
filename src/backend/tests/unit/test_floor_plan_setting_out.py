"""B13A: outside chains, columns and entry of the floor-plan sheet, with distances worked out by hand."""

import copy
from types import SimpleNamespace

import pymupdf
import pytest

from app.services.generators import floor_plan_pdf_generator as plan
from app.services.generators.floor_plan_setting_out import (
    ROW_PT, chain_labels, columns_inside_rooms, floor_columns, grid_chain, side_chains, stair_outlines,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.pilot_layout import canonical_muji_spans
from tests.helpers.document_source import check_floor_pdf
from tests.unit.test_floor_plan_pdf_annotations import _floor, _plan_hits, _source


def _room(name, kind, x, y, width, length):
    return SimpleNamespace(name=name, room_type=kind, x=x, y=y, width=width, length=length, boundary_points_mm=[])


def _wall(key, first, second):
    return {"id": key, "start_x_mm": first[0], "start_y_mm": first[1], "end_x_mm": second[0], "end_y_mm": second[1],
            "thickness_mm": 150}


def _opening(key, host, offset, width, kind="window"):
    return {"id": key, "host_wall_segment_id": host, "opening_type": kind,
            "position_along_wall_mm": offset, "width_mm": width, "height_mm": 1200}


# A 3 m carport on the left of a 4 m room, a stair well behind the room, and a second room behind the carport.
ROOMS = [_room("Carport", "parking", 0, 0, 3, 5), _room("Living", "living_room", 3, 0, 4, 5),
         _room("Store", "utility", 0, 5, 3, 3)]
WALLS = [
    _wall("front", (3000, 0), (7000, 0)), _wall("side", (3000, 5000), (3000, 0)),
    _wall("store-front", (0, 5000), (3000, 5000)), _wall("stair-back", (7000, 8000), (3000, 8000)),
    _wall("stair-front", (3000, 5000), (7000, 5000)), _wall("store-left", (0, 8000), (0, 5000)),
]
GRIDS = [{"axis_label": label, "axis_direction": axis, "position_m": at}
         for label, axis, at in (("A", "X", 0), ("B", "X", 3), ("C", "X", 7), ("1", "Y", 0), ("2", "Y", 5), ("3", "Y", 8))]
SHAFT = {"x_mm": 3000, "y_mm": 5000, "width_mm": 4000, "length_mm": 3000, "bottom_floor_number": 1, "top_floor_number": 2}


def test_side_chains_follow_openings_that_look_outside():
    openings = [
        _opening("front-window", "front", 500, 1800),
        _opening("carport-door", "side", 1000, 900, "door"),
        _opening("store-door", "store-front", 1000, 900, "door"),
        _opening("stair-window", "stair-back", 1000, 1500),
        _opening("stair-door", "stair-front", 1000, 900, "door"),
        _opening("cased", "front", 3000, 800, "opening"),
    ]
    chains = side_chains(ROOMS, stair_outlines([SHAFT], 1), WALLS, openings, GRIDS, (0, 0, 7000, 8000))
    # Store door and living window both look to the front and do not overlap: 1000 to 1900 and 3500 to 5300.
    assert chains["bottom"].points_mm == (0, 1000, 1900, 3000, 3500, 5300, 7000)
    assert chains["bottom"].opening_ids == ("store-door", "front-window")
    # The carport door starts 1000 mm from the back end of its wall, so it stands at 3100 to 4000.
    assert chains["left"].points_mm == (0, 3100, 4000, 5000, 8000) and chains["left"].opening_ids == ("carport-door",)
    # The stair well is inside the house although it is not a room: 7000 - 1000 - 1500 = 4500 to 6000.
    assert chains["top"].points_mm == (0, 3000, 4500, 6000, 7000)
    assert "right" not in chains
    named = {key for chain in chains.values() for key in chain.opening_ids}
    assert not named & {"stair-door", "cased"}


def test_an_opening_behind_another_is_reported_and_not_mixed_in():
    openings = [_opening("carport-door", "side", 1000, 900, "door"), _opening("front-window", "front", 500, 1800)]
    hidden = _wall("inner", (3000, 2000), (7000, 2000))
    court = [*ROOMS[:1], _room("Terrace", "terrace", 3, 0, 4, 2), _room("Living", "living_room", 3, 2, 4, 3), ROOMS[2]]
    front = _room("Porch room", "utility", 3, -2, 4, 2)
    outer = _wall("outer", (3000, -2000), (7000, -2000))
    chains = side_chains([*court, front], [], [*WALLS, hidden, outer], [
        _opening("outer-window", "outer", 500, 1000), _opening("inner-door", "inner", 1000, 900, "door"), *openings[:1],
    ], [], (0, -2000, 7000, 8000))
    assert chains["bottom"].opening_ids == ("outer-window",) and chains["bottom"].skipped_ids == ("inner-door",)
    assert chains["bottom"].points_mm == (0, 3500, 4500, 7000)


def test_narrow_distances_move_to_a_free_row():
    font = str(get_pdf_font_name(bold=False))
    labels = chain_labels((0, 3000, 3110, 3220, 6000), 72 / 25.4 / 75, font)
    assert [label.text for label in labels] == ["3000", "110", "110", "2780"]
    assert [label.row for label in labels] == [0, 1, 2, 0]
    assert ROW_PT == pytest.approx(3.2 * 72 / 25.4)
    assert grid_chain(GRIDS, "X", 0, 7000) == (0, 3000, 7000)
    assert grid_chain(GRIDS[:1], "X", 0, 7000) == ()


def test_a_column_off_the_walls_is_named():
    ancillary = {"columns_v2": [
        {"column_label": label, "floor_number": number, "x_m": x, "y_m": y, "section_width_m": .2, "section_depth_m": .2}
        for label, number, x, y in (("C-A1", 1, 0, 0), ("C-B1", 1, 3, 0), ("C-X", 1, 6.7, 2.5), ("C-X2", 2, 5, 2.5))
    ]}
    columns = floor_columns(ancillary, 1)
    assert [label for label, _shape in columns] == ["C-A1", "C-B1", "C-X"]
    walls = [*WALLS, _wall("right", (7000, 0), (7000, 5000))]
    # Column face 6700 + 100 and wall face 7000 - 75 leave 125 mm. The carport post is not inside a room.
    assert columns_inside_rooms(columns, ROOMS, walls) == [("C-X", "Living", pytest.approx(125))]


def _muji():
    source = _source([_floor(1, canonical_muji_spans(10.35, 10.35, 3.3, 5.8), muji=True)])
    source.spec_json["architecture_geometry"] = {"ancillary_geometry": {
        "structural_grids_v2": [
            {"axis_label": label, "axis_direction": axis, "position_m": at}
            for label, axis, at in (("A", "X", 0), ("B", "X", 3.3), ("C", "X", 6.75), ("D", "X", 10.35),
                                    ("1", "Y", 0), ("2", "Y", 5.8), ("3", "Y", 10.35))
        ],
        "columns_v2": [{"column_label": "C-C2", "floor_number": 1, "x_m": 6.75, "y_m": 5.8,
                        "section_width_m": .2, "section_depth_m": .2}],
    }}
    return source


@pytest.mark.asyncio
async def test_sheet_prints_the_chains_and_keeps_the_checked_dimensions():
    source = _muji()
    result = await plan.FloorPlanPDFGenerator().generate(source)
    assert result.metadata["drawing_scales"] == [75]
    check_floor_pdf(result.content, source)
    record, = result.metadata["setting_out"]
    assert record["grid_chains"] == {"top": [0, 3300, 6750, 10350], "left": [0, 5800, 10350]}
    # The three carport windows stand at 3030, 4030 and 5030 mm from the front, each 400 mm wide.
    left = record["opening_chains"]["left"]["points_mm"]
    assert left == pytest.approx([0, 3030, 3430, 4030, 4430, 5030, 5430, 5800, 10350])
    assert record["columns_inside_rooms"] == [{"column": "C-C2", "room": "Dining Room", "gap_mm": 125.0}]
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        page = pdf[0]
        text = " ".join(page.get_text().split())
        for note in record["notes"]:
            assert note in text, note
        assert "ห้องในบ้าน (9 ห้อง)" in text and "พื้นที่เปิด (Parking) 19.14" in text
        overall, = [rect for rect in _plan_hits(page, "10350 mm") if rect.width > rect.height]
        spacing = [rect for rect in _plan_hits(page, "3450") if rect.width > rect.height]
        assert spacing and all(rect.y0 > overall.y1 for rect in spacing)
        bubbles = [path["rect"] for path in page.get_drawings()
                   if path.get("width") == pytest.approx(0.7) and any(item[0] == "c" for item in path["items"])]
        assert len(bubbles) == 7
        assert not any(rect.intersects(hit) for rect in bubbles for hit in _plan_hits(page, "10350 mm"))
        solid = [path["rect"] for path in page.get_drawings() if path["type"] == "f"
                 and path["fill"] == pytest.approx((0.12, 0.16, 0.22), abs=0.001)]
        assert len(solid) == 1 and solid[0].width == pytest.approx(200 / 75 * 72 / 25.4, abs=0.02)


@pytest.mark.asyncio
async def test_rooms_with_sizes_only_still_make_a_plan():
    """An old project without saved coordinates gives a layout that has no stored origin."""
    source = _source([])
    source.dxf_composition = None
    source.rooms = [
        {"id": f"room-{i}", "name": name, "type": kind, "width_m": 5.0, "length_m": length, "area_m2": 5.0 * length,
         "floor_id": "floor-1", "floor_name": "Floor 1", "floor_number": 1}
        for i, (name, kind, length) in enumerate((("Living", "living_room", 6.0), ("Master", "master", 4.0)))
    ]
    result = await plan.FloorPlanPDFGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        text = " ".join(page.get_text() for page in pdf)
    assert "Living" in text and "Master" in text


@pytest.mark.asyncio
async def test_entry_of_the_3d_model_is_drawn_on_the_lowest_floor(monkeypatch):
    source = _muji()
    without = await plan.FloorPlanPDFGenerator().generate(copy.deepcopy(source))
    # The mocked scene also needs the DXF floor in metres for walk_clearance.
    floor, = source.dxf_composition.floors
    floor_id = str(floor.floor_id)
    source.spec_json["architecture_geometry"].update({
        "floors": [{"id": floor_id, "floor_number": floor.floor_number}],
        "rooms": floor.rooms,
        "boundaries": [
            {"room_id": room["id"], "floor_id": floor_id, "vertex_order": i, "x_m": x / 1000, "y_m": y / 1000}
            for room in floor.rooms for i, (x, y) in enumerate(room["boundary_vertices"])
        ],
        "walls": [
            {"id": wall["id"], "floor_id": floor_id,
             "start_x_m": wall["start_x_mm"] / 1000, "start_y_m": wall["start_y_mm"] / 1000,
             "end_x_m": wall["end_x_mm"] / 1000, "end_y_m": wall["end_y_mm"] / 1000,
             "thickness_m": wall["thickness_mm"] / 1000}
            for wall in floor.wall_segments
        ],
        "openings": [
            {"wall_segment_id": op["host_wall_segment_id"], "opening_type": op["opening_type"],
             "opening_subtype": op["opening_subtype"], "width_m": op["width_mm"] / 1000,
             "position_along_wall_m": op["position_along_wall_mm"] / 1000}
            for op in floor.openings
        ],
    })
    porch = [{"id": f"porch-{name}", "center_m": centre, "angle_deg": 0, "width_m": width, "depth_m": depth}
             for name, centre, width, depth in (("slab-1", [5.2, .1], 3.6, .85), ("step-1-1", [5.2, -.475], 3.6, .3),
                                                ("post-1", [6.78, -.1], .16, .16), ("portico-slab-1", [5.2, .1], 3.6, .85))]
    monkeypatch.setattr(plan, "compile_plan_scene", lambda _source: {"entry_porch": porch, "furniture": []})
    result = await plan.FloorPlanPDFGenerator().generate(source)
    check_floor_pdf(result.content, source)
    assert without.metadata["setting_out"][0]["entry_parts"] == 0
    assert result.metadata["setting_out"][0]["entry_parts"] == 4

    def printed(content):
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            return [path["rect"] for path in pdf[0].get_drawings()
                    if path.get("width") == pytest.approx(0.4) and path.get("color") == pytest.approx((.35, .40, .47), abs=.001)]

    assert not printed(without.content)
    step = 3600 / 75 * 72 / 25.4, 300 / 75 * 72 / 25.4
    assert any((rect.width, rect.height) == pytest.approx(step, abs=.05) for rect in printed(result.content))
