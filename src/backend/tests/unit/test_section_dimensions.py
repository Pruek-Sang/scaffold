"""Section cuts, grid dimensions, level steps and ceiling heights of the two reviewed houses."""
from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import ezdxf
import pytest

from app.services.calculators.section_station import CrossWall, OpenArea, clear_section_station
from app.services.generators.base import DXFFloorInput, DXFSectionLineInput
from app.services.generators.cad_truth_gate import _verify_section_dimensions
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_generator import DXFGenerator, _plan_grid_axes
from app.services.generators.dxf_section_elevation_views import draw_section_views, section_framing_sources
from app.services.generators.section_dimensions import (
    grid_dimensions,
    grid_stations,
    level_dimensions,
    section_dimension_grids,
    section_levels,
    vehicle_clearance,
)
from app.services.generators.section_pdf_projection import _label

# Walls that run along section A-A on either floor: position across the cut, in metres.
HIP_WALLS = [3.075, 7.315, 8.465, 8.875, 10.625, 11.275, 11.725, 13.925]
MUJI_WALLS = [3.075, 3.675, 6.575, 6.875, 8.875, 10.075, 11.275, 13.425]
MUJI_CROSS_WALLS = [2.075, 5.375, 7.575, 8.825, 9.125, 10.625, 12.425]

HOUSES: dict[str, dict[str, Any]] = {
    "HIP": {
        "levels": [0.0, 3200.0], "wall_height": 3100.0,
        "grids": {"X": {"A": 2.075, "B": 7.875, "C": 12.425}, "Y": {"1": 3.075, "2": 8.875, "3": 13.925}},
        "A-A": ((1075.0, 9150.0), (13425.0, 9150.0), "looking_north"),
        "B-B": ((8535.0, 2075.0), (8535.0, 14925.0), "looking_west"),
        "expected": {"A-A": ["5.80", "4.55", "10.35", "3.20", "3.10"],
                     "B-B": ["5.80", "5.05", "10.85", "3.20", "3.10"]},
        "labels": {"WALL HEAD +6.30m"},
    },
    "MUJI": {
        "levels": [500.0], "wall_height": 3200.0,
        "grids": {"X": {"A": 2.075, "B": 5.375, "C": 8.825, "D": 12.425}, "Y": {"1": 3.075, "2": 8.875, "3": 13.425}},
        "A-A": ((1975.0, 8250.0), (13025.0, 8250.0), "looking_north"),
        "B-B": ((7250.0, 2475.0), (7250.0, 14025.0), "looking_west"),
        "expected": {"A-A": ["3.30", "3.45", "3.60", "10.35", "0.50", "3.20"],
                     "B-B": ["5.80", "4.55", "10.35", "0.50", "3.20"]},
        "labels": {"WALL HEAD +3.70m", "GL +0.00m"},
    },
}


def house(name: str) -> tuple[list[DXFFloorInput], list[dict[str, Any]], list[DXFSectionLineInput]]:
    data = HOUSES[name]
    floors = []
    for number, level in enumerate(data["levels"], 1):
        floor = DXFFloorInput(uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}-{number}"), number, level,
                              [], [], [], [], slab_thickness_mm=150.0)
        floor.wall_segments.extend({
            "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}-{number}-{side}")), "source_status": "preliminary",
            "start_x_mm": x0, "start_y_mm": y0, "end_x_mm": x1, "end_y_mm": y1,
            "thickness_mm": 150.0, "height_mm": data["wall_height"],
        } for side, (x0, y0, x1, y1) in {
            "west": (2075.0, 3075.0, 2075.0, 13425.0), "south": (2075.0, 3075.0, 12425.0, 3075.0)}.items())
        floors.append(floor)
    grids = [{"id": f"G-{label}", "axis_direction": axis, "axis_label": label, "position_m": position}
             for axis, rows in data["grids"].items() for label, position in rows.items()]
    lines = [DXFSectionLineInput(section, *data[section][0], *data[section][1], data[section][2], "calculated")
             for section in ("A-A", "B-B")]
    return floors, grids, lines


def add_ceiling(floor: DXFFloorInput, corners: tuple[float, float, float, float], height: float,
                drop: tuple[float, float, float] | None = None) -> str:
    x0, y0, x1, y1 = corners
    room_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"room-{corners}"))
    finish: dict[str, Any] = {
        "schema": "scaffold.ceiling_finish/1", "room_id": room_id, "floor_id": str(floor.floor_id),
        "finish_id": str(uuid.uuid4()), "height_above_floor_mm": height, "material_ref": "ARCH-CEIL-GYP9",
        "source_status": "derived_preliminary", "pattern": {"kind": "plain"},
        "source_ref": {"source_id": str(uuid.uuid4()), "source_path": "architecture.ceiling_finishes[0]"},
    }
    if drop is not None:
        left, right, level = drop
        finish["beam_drops"] = [{
            "drop_id": str(uuid.uuid4()), "beam_id": str(uuid.uuid4()), "beam_code": "B2-01",
            "height_above_floor_mm": level, "polygon_mm": [[left, y0], [right, y0], [right, y1], [left, y1]]}]
    floor.rooms.append({"id": room_id, "name": "Living Room", "room_type": "living_room", "ceiling_finish": finish,
                        "boundary_vertices": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]})
    return room_id


def parking_bay() -> tuple[list[DXFFloorInput], list[dict[str, Any]], list[DXFSectionLineInput], list[dict[str, Any]]]:
    """HIP section C-C: an open front, a closed rear wall, a terrace above and beams B2-01 and B2-03."""
    floors, grids, _ = house("HIP")
    lower, upper = floors
    # The front has no wall. The rear wall is closed.
    lower.wall_segments[:] = [{
        "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "rear")), "source_status": "preliminary",
        "start_x_mm": 2075.0, "start_y_mm": 8875.0, "end_x_mm": 7875.0, "end_y_mm": 8875.0,
        "thickness_mm": 150.0, "height_mm": 3050.0,
    }]
    upper.wall_segments[:] = upper.wall_segments[:1]
    upper.footprint.extend([(2075.0, 3075.0), (12425.0, 3075.0), (12425.0, 13925.0), (2075.0, 13925.0)])
    for floor, name in ((lower, "Parking"), (upper, "Terrace")):
        floor.rooms.append({"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "name": name, "room_type": name.lower(),
                            "boundary_vertices": [[2075.0, 3075.0], [7875.0, 3075.0], [7875.0, 8875.0], [2075.0, 8875.0]]})
    beams = [{"id": code, "beam_code": code, "floor_id": str(upper.floor_id), "start_x_m": 2.075, "start_y_m": y,
              "end_x_m": 7.875, "end_y_m": y, "width_m": .2, "depth_m": depth, "top_z_m": 3.2}
             for code, y, depth in (("B2-01", 3.075, .55), ("B2-03", 8.875, .60))]
    line = DXFSectionLineInput("C-C", 4975.0, 2075.0, 4975.0, 14925.0, "looking_west", "calculated")
    return floors, grids, [line], beams


def drawing(floors: list[DXFFloorInput], grids: list[dict[str, Any]] | None, lines: list[DXFSectionLineInput],
            beams: list[dict[str, Any]] | None = None, outside_ground_mm: float | None = None) -> Any:
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    for layer in ("A-ELEV", "A-ANNO", "A-WALL", "A-WIND", "A-CEIL", "A-GRID", "C-FOOT"):
        document.layers.new(layer)
    draw_section_views(document.modelspace(), floors, None, None, lines, offset_x=2000, offset_y=1000,
                       audit_tag="unit-dimensions", grid_sources=grids, dimension_grids=grids, beam_sources=beams,
                       outside_ground_mm=outside_ground_mm)
    return document


def verify(document: Any, floors: list[DXFFloorInput], grids: list[dict[str, Any]] | None,
           lines: list[DXFSectionLineInput], beams: list[dict[str, Any]] | None = None,
           ) -> tuple[list[dict[str, Any]], list[str]]:
    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    payload = {
        "floors": [asdict(floor) for floor in floors], "section_lines": [asdict(line) for line in lines],
        "structural_v2": {"grids": [{"axis": row["axis_direction"], "label": row["axis_label"],
                                     "position_mm": row["position_m"] * 1000} for row in grids or []],
                          "beams": [{"code": row["beam_code"], **{f"{key}_mm": row[f"{key}_m"] * 1000 for key in (
                              "start_x", "start_y", "end_x", "end_y", "width", "depth", "top_z")}} for row in beams or []]},
    }
    _verify_section_dimensions(document=document, file_name="A-ARCH.dxf", composition=payload,
                               tolerance_mm=.5, checks=checks, errors=errors)
    return checks, errors


def tags(entity: Any) -> list[str]:
    return [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)] if entity.has_xdata(APPID_SCAFFOLD) else []


def marked(document: Any, marker: str, *required: str) -> list[Any]:
    return [entity for entity in document.modelspace() if {marker, *required} <= set(tags(entity))]


def test_hip_cut_leaves_the_wall_it_followed_and_muji_cuts_stay() -> None:
    walls = [CrossWall(position, .15) for position in HIP_WALLS]
    # Parking and terrace share one outline, one floor above the other.
    open_areas = [OpenArea(3.075, 8.875, 5.8), OpenArea(3.075, 8.875, 5.8)]
    station = clear_section_station(8.5, (3.075, 13.925), walls, open_areas)
    assert station == pytest.approx(9.15)
    assert all(abs(station - position) >= .275 - 1e-9 for position in HIP_WALLS)
    # Without open areas the nearest clear side wins.
    assert clear_section_station(8.5, (3.075, 13.925), walls) == pytest.approx(8.19)
    assert clear_section_station(8.25, (3.075, 13.425), [CrossWall(y, .15) for y in MUJI_WALLS]) == 8.25
    assert clear_section_station(7.25, (2.075, 12.425), [CrossWall(x, .15) for x in MUJI_CROSS_WALLS]) == 7.25


def test_cut_without_a_clear_side_keeps_its_place_and_bad_limits_stop() -> None:
    crowded = [CrossWall(value / 10, .15) for value in range(0, 41, 3)]
    assert clear_section_station(2.0, (0.0, 4.0), crowded) == 2.0
    for limits in ((4.0, 0.0), (0.0, float("nan"))):
        with pytest.raises(ValueError, match="finite building limits"):
            clear_section_station(2.0, limits, [])


@pytest.mark.parametrize("section", ["A-A", "B-B"])
@pytest.mark.parametrize("name", ["HIP", "MUJI"])
def test_section_shows_each_bay_the_total_and_every_level_step(name: str, section: str) -> None:
    floors, grids, lines = house(name)
    document = drawing(floors, grids, lines)
    checks, errors = verify(document, floors, grids, lines)
    assert errors == [] and len(checks) == 2
    owned = f"section_id={section}"
    texts = [entity.dxf.text for entity in marked(document, "SECTION_DIMENSION_LABEL", owned)]
    # MUJI's south wall is not on A-A, but the west wall is, so both cuts know the wall head.
    assert texts == HOUSES[name]["expected"][section]
    bays = [float(entity.dxf.text) for entity in marked(document, "SECTION_DIMENSION_LABEL", owned,
                                                        "dimension_kind=grid_bay")]
    (total,) = marked(document, "SECTION_DIMENSION_LABEL", owned, "dimension_kind=grid_total")
    assert sum(bays) == pytest.approx(float(total.dxf.text), abs=1e-9)
    labels = {entity.dxf.text for marker in ("SECTION_WALL_HEAD_LEVEL", "SECTION_GROUND_LEVEL")
              for entity in marked(document, marker, owned)}
    assert labels == HOUSES[name]["labels"]
    _check_view_layers(document, owned)


def _check_view_layers(document: Any, owned: str) -> None:
    from io import BytesIO

    import pymupdf
    from pypdf import PdfReader
    from reportlab.pdfgen.canvas import Canvas

    from app.services.generators.pdf_archival import finalize_archival_pdf
    from app.services.generators.section_pdf_projection import _VIEW_LAYERS, _draw

    rows = [row for row in marked(document, owned)
            if set(tags(row)) & {"SECTION_GRID", "SECTION_LEVEL", "SECTION_DIMENSION", "SECTION_DIMENSION_LABEL"}]
    labels = [_label(row, 100) for row in rows if row.dxftype() == "TEXT"]
    buffer = BytesIO()
    canvas = Canvas(buffer)
    for _ in range(2):
        _draw(canvas, rows, labels, 100, (0, 0))
        canvas.drawString(30, 30, "PRELIMINARY")
        canvas.showPage()
    canvas.save()
    data = finalize_archival_pdf(buffer.getvalue(), layers=_VIEW_LAYERS)
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        groups = pdf.get_ocgs().values()
        assert {group["name"] for group in groups} == {"แนวกริด", "เส้นมิติ", "ระดับพื้น"}
        assert all(group["on"] for group in groups)
    reader = PdfReader(BytesIO(data), strict=True)
    assert len(reader.pages) == 2
    for page in reader.pages:
        properties = page["/Resources"]["/Properties"]
        stream = page.get_contents().get_data()
        for key, name in _VIEW_LAYERS.items():
            assert properties["/" + key]["/Name"] == name
            assert f"/OC /{key} BDC".encode() in stream
        assert stream.count(b" BDC") == stream.count(b"EMC")



def test_dimension_check_rejects_wrong_missing_moved_hidden_and_duplicated_values() -> None:
    floors, grids, lines = house("HIP")

    def line(document: Any, kind: str) -> Any:
        return marked(document, "SECTION_DIMENSION", "section_id=A-A", f"dimension_kind={kind}")[0]

    def label(document: Any, kind: str) -> Any:
        return marked(document, "SECTION_DIMENSION_LABEL", "section_id=A-A", f"dimension_kind={kind}")[0]

    changes: dict[str, Callable[[Any], Any]] = {
        "value '5.70'": lambda document: label(document, "grid_bay").dxf.set("text", "5.70"),
        "value '10.45'": lambda document: label(document, "grid_total").dxf.set("text", "10.45"),
        "value ''": lambda document: document.modelspace().delete_entity(label(document, "level_step")),
        "missing dimensions": lambda document: document.modelspace().delete_entity(line(document, "grid_bay")),
        "has no source": lambda document: line(document, "grid_total").translate(100, 0, 0),
        "hidden": lambda document: line(document, "level_step").dxf.set("invisible", 1),
        "differ in number": lambda document: document.modelspace().add_entity(label(document, "grid_bay").copy()),
    }
    for message, change in changes.items():
        document = drawing(floors, grids, lines)
        assert verify(document, floors, grids, lines)[1] == []
        change(document)
        assert any(message in error for error in verify(document, floors, grids, lines)[1]), message


def test_run_without_the_civil_v2_grid_keeps_its_earlier_section() -> None:
    floors, _, lines = house("HIP")
    document = drawing(floors, None, lines)
    for marker in ("SECTION_DIMENSION", "SECTION_DIMENSION_LABEL", "SECTION_WALL_HEAD_LEVEL", "SECTION_CEILING_HEIGHT"):
        assert marked(document, marker) == []
    assert verify(document, floors, None, lines) == ([], [])
    assert section_dimension_grids({}) is None
    assert section_dimension_grids({"architecture_geometry": {"ancillary_geometry": {"structural_grids_v2": []}}}) is None


def test_ceiling_height_and_lowered_strip_follow_the_room_finish() -> None:
    floors, grids, lines = house("HIP")
    room = add_ceiling(floors[0], (7875.0, 7315.0, 12425.0, 10625.0), 2700.0, drop=(12296.0, 12425.0, 2571.0))
    document = drawing(floors, grids, lines[:1])
    assert verify(document, floors, grids, lines[:1])[1] == []
    (height,) = marked(document, "SECTION_CEILING_HEIGHT", f"room_id={room}")
    assert height.dxf.text == "CH 2.70"
    (ground,) = marked(document, "SECTION_GROUND")
    boards = {tuple(round(value) for value in (row.dxf.start.x - ground.dxf.start.x, row.dxf.start.y - ground.dxf.start.y,
                                               row.dxf.end.x - ground.dxf.start.x, row.dxf.end.y - ground.dxf.start.y))
              for row in marked(document, "SECTION_CEILING_FINISH")}
    # The main board stops at the beam strip; the strip hangs lower and closes at both ends.
    assert boards == {(6800, 2700, 11221, 2700), (11221, 2571, 11350, 2571),
                      (11221, 2571, 11221, 2700), (11350, 2571, 11350, 2700)}
    height.dxf.text = "CH 2.60"
    assert any("ceiling height" in error for error in verify(document, floors, grids, lines[:1])[1])


def test_parking_cut_states_the_free_height_under_the_member_that_limits_it() -> None:
    floors, grids, lines, beams = parking_bay()
    document = drawing(floors, grids, lines, beams)
    assert verify(document, floors, grids, lines, beams)[1] == []
    assert {entity.dxf.text for entity in marked(document, "SECTION_ROOM_NAME")} == {"Parking", "Terrace"}
    (note,) = marked(document, "SECTION_VEHICLE_CLEARANCE")
    # The rear beam is lower than the front one, but it stands on a closed wall.
    assert note.dxf.text == "CLEAR UNDER B2-01"
    (value,) = marked(document, "SECTION_DIMENSION_LABEL", "dimension_kind=vehicle_clear")
    assert value.dxf.text == "2.65"
    changes: dict[str, Callable[[], Any]] = {
        "clearance notes": lambda: note.dxf.set("text", "CLEAR UNDER B2-03"),
        "value '2.75'": lambda: value.dxf.set("text", "2.75"),
    }
    for message, change in changes.items():
        change()
        assert any(message in error for error in verify(document, floors, grids, lines, beams)[1]), message
    # The designed ring beams of a Run are cut over their walls and leave the vehicle height alone.
    ring = {"code": "RB-03", "start_mm": [2075.0, 8875.0], "end_mm": [7875.0, 8875.0], "top_mm": 5983.0,
            "design": {"width_mm": 150, "depth_mm": 400}}
    spec: dict[str, Any] = {"architecture_geometry": {"ancillary_geometry": {"beams_v2": beams}}}
    assert section_framing_sources(spec) == beams
    spec["architecture_geometry"]["ancillary_geometry"]["roof_structure_v2"] = {"ring_beams": [ring]}
    framed = drawing(floors, grids, lines, section_framing_sources(spec))
    assert verify(framed, floors, grids, lines, beams)[1] == []
    (cut,) = marked(framed, "SECTION_BEAM", "beam_code=RB-03")
    xs, ys = zip(*cut.get_points("xy"), strict=True)
    # The cut starts at y 2.075 m, so the 150 mm beam on y 8.875 m lies at 6.725 to 6.875 m along it.
    assert (min(xs) - 2000, max(xs) - 2000) == pytest.approx((6725.0, 6875.0))
    assert max(ys) - min(ys) == pytest.approx(400.0)
    order = [tags(entity)[0] for entity in framed.modelspace() if tags(entity)]
    assert order.index("SECTION_WALL") < max(i for i, name in enumerate(order) if name == "SECTION_BEAM")
    lower = [{**beams[0], "depth_m": .75}, beams[1]]
    stale = drawing(floors, grids, lines, beams)
    assert any("vehicle_clear" in error for error in verify(stale, floors, grids, lines, lower)[1])


def test_vehicle_clearance_uses_the_wall_over_an_open_side_then_the_slab() -> None:
    span, beam = (1000.0, 6800.0), ("B2-01", (900.0, 2650.0, 1100.0, 3200.0))
    head, slab = (925.0, 2600.0, 1075.0, 3050.0), (925.0, 3050.0, 6875.0, 3200.0)
    found = vehicle_clearance(span, 0.0, [beam], [head], [slab])
    assert found is not None and (found.member, found.underside_mm) == ("OPENING HEAD", 2600.0)
    found = vehicle_clearance(span, 0.0, [], [], [slab])
    assert found is not None and (found.member, found.underside_mm, found.station_mm) == ("SLAB", 3050.0, 2450.0)
    # A beam at the ground and a light roof give no value to print.
    assert vehicle_clearance(span, 0.0, [("GB-01", (900.0, -600.0, 1100.0, -150.0))], [], []) is None


def test_uneven_values_print_with_one_precision_and_close_levels_do_not_collide() -> None:
    assert [row.text for row in grid_dimensions([0.0, 3333.0, 10350.0])] == ["3.333", "7.017", "10.350"]
    assert [row.kind for row in grid_dimensions([0.0, 4000.0])] == ["grid_bay"]
    assert grid_dimensions([1000.0]) == []
    assert section_levels([0.0, 3200.0], 6300.0, 7396.0) == ([0.0, 3200.0, 6300.0, 7396.0], True)
    # A roof cut 200 mm above the wall head leaves no room for a second label.
    assert section_levels([500.0], 3700.0, 3900.0) == ([0.0, 500.0, 3900.0], False)
    assert [row.text for row in level_dimensions([0.0, 500.0, 3700.0, 6261.0])] == ["0.500", "3.200", "2.561"]
    grids = [{"axis_direction": "X", "axis_label": "A", "position_m": 2.0},
             {"axis_direction": "X", "axis_label": "B", "position_m": 99.0},
             {"axis_direction": "Y", "axis_label": "1", "position_m": 1.0}]
    assert grid_stations(grids, (0.0, 0.0), (1.0, 0.0), 5000.0) == [2000.0]


@pytest.mark.parametrize("scale", [75, 100])
@pytest.mark.parametrize("name", ["HIP", "MUJI"])
def test_section_texts_stay_apart_at_the_printed_size(name: str, scale: int) -> None:
    floors, grids, lines = house(name)
    add_ceiling(floors[0], (7875.0, 7315.0, 12425.0, 10625.0), 2700.0)
    document = drawing(floors, grids, lines)
    for section in lines:
        rows = [_label(entity, scale) for entity in document.modelspace()
                if entity.dxftype() == "TEXT" and f"sheet_layout=SECTION-{section.section_id}" in tags(entity)
                and "SECTION_SLAB_GAP" not in tags(entity)]
        assert len(rows) > 10
        for index, first in enumerate(rows):
            for second in rows[index + 1:]:
                a, b = first.bounds, second.bounds
                assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (first.text, second.text)


@pytest.mark.parametrize("offset", [(2075.0, 3075.0), (20000.0, 0.0)])
def test_plan_axes_carry_the_names_and_positions_of_the_column_lines(offset: tuple[float, float]) -> None:
    """MUJI has four lines across. Three even axes would put the name B on another line."""
    bounds = (2075.0, 3075.0, 12425.0, 13425.0)
    across = {"A": 2.075, "B": 5.375, "C": 9.125, "D": 12.425}
    along = {"1": 3.075, "2": 8.875, "3": 13.425}
    rows = [{"axis_direction": direction, "axis_label": label, "position_m": position}
            for direction, lines in (("Y", along), ("X", across)) for label, position in lines.items()]
    rows.append({"axis_direction": "X", "axis_label": "E", "position_m": 15.0})

    axes = _plan_grid_axes(rows, bounds)
    assert axes[0] == tuple((label, 1000 * value) for label, value in across.items())
    assert axes[1] == tuple((label, 1000 * value) for label, value in along.items())
    assert [x for _name, x in _plan_grid_axes([], bounds)[0]] == [2075.0, 7250.0, 12425.0]

    space = ezdxf.new("R2010", setup=True)
    space.appids.add(APPID_SCAFFOLD)
    model = space.modelspace()
    DXFGenerator()._draw_grid(model, axes, 10350.0, 10350.0, *offset, "audit", source_origin=bounds[:2])
    heads = list(model.query("INSERT"))
    names = {round(name.dxf.align_point.x - offset[0] + bounds[0]): name.dxf.text
             for head in heads for name in head.attribs if not name.is_invisible and name.dxf.text.isalpha()}
    assert names == {round(1000 * value): label for label, value in across.items()}
    circles = [part for head in heads for part in head.virtual_entities() if part.dxftype() == "CIRCLE"]
    assert len(model.query("LINE")) == len(heads) == len(circles) == 7


@pytest.mark.parametrize("name", sorted(HOUSES))
@pytest.mark.parametrize(("ground", "text"), [(-150.0, "-0.15"), (-175.0, "-0.175"), (-600.0, "-0.60")])
def test_draft_ground_is_drawn_apart_from_the_datum(name: str, ground: float, text: str) -> None:
    """REF02: datum, finished floor and draft ground are three levels. No structure level moves."""
    floors, grids, lines = house(name)
    plain, split = drawing(floors, grids, lines), drawing(floors, grids, lines, outside_ground_mm=ground)
    checks, errors = verify(split, floors, grids, lines)
    assert errors == [] and len(checks) == 2
    for line in lines:
        owned = f"section_id={line.section_id}"
        datum, = marked(split, "SECTION_GROUND", owned)
        before, = marked(plain, "SECTION_GROUND", owned)
        assert (datum.dxf.start, datum.dxf.end) == (before.dxf.start, before.dxf.end)
        earth, = marked(split, "SECTION_OUTSIDE_GROUND", owned)
        assert earth.dxf.start.y - datum.dxf.start.y == pytest.approx(ground)
        label, = marked(split, "SECTION_OUTSIDE_GROUND_LEVEL", owned)
        assert label.dxf.text == f"OUTSIDE GROUND {text}m (DRAFT)"
        words = [e.dxf.text for e in marked(split, "SECTION_LEVEL", owned) + marked(split, "SECTION_GROUND_LEVEL", owned)
                 if e.dxftype() == "TEXT"]
        assert any("DATUM" in w for w in words) and not any("GL" in w for w in words)
        others = [e for e in marked(split, "SECTION_LEVEL", owned) + marked(split, "SECTION_GROUND_LEVEL", owned)
                  if e.dxftype() == "TEXT"]
        assert all(abs(e.dxf.align_point.y - label.dxf.align_point.y) >= 200 for e in others)


def test_ground_at_the_datum_keeps_the_earlier_drawing() -> None:
    floors, grids, lines = house("HIP")
    for ground in (None, 0.0):
        document = drawing(floors, grids, lines, outside_ground_mm=ground)
        assert marked(document, "SECTION_OUTSIDE_GROUND") == []
        assert any(e.dxf.text.endswith("/ GL") for e in marked(document, "SECTION_LEVEL") if e.dxftype() == "TEXT")
