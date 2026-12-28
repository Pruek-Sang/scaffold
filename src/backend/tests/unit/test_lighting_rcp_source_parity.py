"""Source-driven Lighting RCP parity tests for Phase 28."""

from __future__ import annotations

import asyncio
import uuid
from copy import deepcopy
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from pypdf import PdfReader
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.lighting_rcp_generator import (
    LightingRCPGenerator,
    _draw_control_path,
    _draw_switch_symbol,
    _label_leader,
    _leader_crossings,
    _leader_is_clear,
    _room_captions,
)
from tests.helpers.report_rcp_pdf import RCP_LIGHT_FILL, RCP_SYMBOL_INK


def _id(label: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"phase28-rcp:{label}")


def _device(
    label: str,
    *,
    device_type: str,
    x_mm: float,
    y_mm: float,
    controlled_ids: list[str] | None = None,
) -> DXFDeviceInput:
    circuit_id = "LGT-01"
    properties: dict[str, object] = {
        "placement_model_hash": "placement-model-v1",
    }
    if controlled_ids is not None:
        properties["controlled_device_ids"] = controlled_ids
    return DXFDeviceInput(
        id=_id(label),
        device_type=device_type,
        mounting="wall" if "switch" in device_type else "ceiling",
        x_mm=x_mm,
        y_mm=y_mm,
        label=label,
        floor_number=1,
        source_status="derived_preliminary",
        circuit_id=circuit_id,
        phase="A",
        breaker_a=10.0,
        wire_size_mm2=1.5,
        load_va=36.0,
        room_id=str(_id("room-1")),
        properties=properties,
        source_ref={
            "source_table": "bim.electrical_device_placements",
            "source_id": str(_id(label)),
            "source_model_hash": "electrical-topology-v1",
        },
    )


def _input(*, light_count: int, width_m: float = 6.0, length_m: float = 4.0) -> GeneratorInput:
    room_id = _id("room-1")
    lights = [
        _device(
            f"LGT-01-{index}",
            device_type="light",
            x_mm=1_500.0 + (index - 1) * 2_000.0,
            y_mm=2_000.0,
        )
        for index in range(1, light_count + 1)
    ]
    switch = _device(
        "SW-LGT-01",
        device_type="switch",
        x_mm=400.0,
        y_mm=400.0,
        controlled_ids=[str(device.id) for device in lights],
    )
    composition = DXFCompositionInput(
        building_id=_id("building"),
        profile="phase28-rcp-parity",
        floor_count=1,
        stair_shaft=None,
        riser_zones=[],
        source_status="derived_preliminary",
        devices=[*lights, switch],
    )
    vertices = [
        (0.0, 0.0),
        (width_m, 0.0),
        (width_m, length_m),
        (0.0, length_m),
    ]
    return GeneratorInput(
        project_id=_id("project"),
        project_name="Phase 28 RCP House",
        project_code="P28-RCP",
        design_run_id=_id("design-run"),
        spec_version=1,
        spec_id=_id("spec"),
        rooms=[
            {
                "id": str(room_id),
                "name": "Living Room",
                "room_type": "living_room",
                "area_m2": width_m * length_m,
            }
        ],
        spec_json={
            "lod_level": 200,
            "room_boundary_vertices": [
                {
                    "room_id": str(room_id),
                    "vertex_order": index,
                    "x_m": x_m,
                    "y_m": y_m,
                }
                for index, (x_m, y_m) in enumerate(vertices)
            ],
        },
        dxf_composition=composition,
    )


def _text(content: bytes) -> str:
    reader = PdfReader(BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


@pytest.mark.parametrize(("height", "note"), [
    (None, "Switch mounting height needs input"),
    (1200.0, "Switch mounting height: +1.2 m AFFL (all S tags)"),
])
def test_rcp_switch_mounting_note_uses_the_source_height(height, note) -> None:
    source = _input(light_count=1)
    source.dxf_composition.devices = [
        replace(row, mounting_height_mm=height) if row.device_type == "switch" else row
        for row in source.dxf_composition.devices
    ]
    result = asyncio.run(LightingRCPGenerator().generate(source))
    text = _text(result.content)
    assert note in text
    if height is None:
        assert "m AFFL" not in text


def test_rcp_layout_follows_drawing_positions_when_device_ids_change() -> None:
    source = _input(light_count=2)
    composition = source.dxf_composition
    assert composition is not None
    devices = composition.devices

    def render(ids: list[uuid.UUID]) -> bytes:
        replacements = {str(device.id): str(identity) for device, identity in zip(devices, ids, strict=True)}
        updated = []
        for device, identity in zip(devices, ids, strict=True):
            properties = dict(device.properties)
            if "controlled_device_ids" in properties:
                properties["controlled_device_ids"] = [
                    replacements[str(controlled)] for controlled in properties["controlled_device_ids"]
                ]
            updated.append(replace(device, id=identity, properties=properties,
                                   source_ref={**device.source_ref, "source_id": str(identity)}))
        reissued = replace(source, dxf_composition=replace(composition, devices=updated))
        return asyncio.run(LightingRCPGenerator().generate(reissued)).content

    ids = [uuid.UUID(int=number) for number in range(1, len(devices) + 1)]
    first = render(ids)
    second = render(list(reversed(ids)))
    with pymupdf.open(stream=first, filetype="pdf") as a, pymupdf.open(stream=second, filetype="pdf") as b:
        assert a[0].get_text("blocks") == b[0].get_text("blocks")
        assert a[0].get_drawings() == b[0].get_drawings()


def test_rcp_schedule_names_the_lamps_of_each_switch() -> None:
    source = _input(light_count=2)
    text = " ".join(_text(asyncio.run(LightingRCPGenerator().generate(source)).content).split())
    assert "Living Room > L1 L2" in text and "NO SWITCH" not in text
    assert "2 lights" in text and "not a conduit route" in text and "E-04" not in text

    composition = source.dxf_composition
    assert composition is not None
    first, second, switch = composition.devices
    one = replace(switch, properties={**switch.properties, "controlled_device_ids": [str(first.id)]})
    pair = _device("SW-LGT-02", device_type="switch", x_mm=5_600.0, y_mm=400.0, controlled_ids=[str(first.id)])

    def render(devices: list[DXFDeviceInput], runs: dict[str, float] | None = None) -> str:
        changed = replace(source, dxf_composition=replace(composition, devices=devices),
                          calc_results={"electrical": {"branch_run_levels": runs}} if runs else {})
        return " ".join(_text(asyncio.run(LightingRCPGenerator().generate(changed)).content).split())

    # A lamp without a switch is reported. A lamp of two switches asks for two-way switches.
    assert "NO SWITCH: L2" in render([first, second, one])
    assert render([first, second, one, pair]).count("2-WAY > L1") == 2
    assert "(conduit: E-04)" in render([first, second, switch], {"floor-1": 2.7})


def test_lighting_rcp_uses_exact_source_device_inventory() -> None:
    result = asyncio.run(LightingRCPGenerator().generate(_input(light_count=2)))
    text = _text(result.content)

    assert result.metadata["fixture_count"] == 2
    assert result.metadata["switch_count"] == 1
    assert result.metadata["circuit_ids"] == ["LGT-01"]
    assert result.metadata["source_model_hashes"] == ["electrical-topology-v1"]
    assert result.metadata["placement_model_hashes"] == ["placement-model-v1"]
    assert set(result.metadata["device_ids"]) == {
        str(_id("LGT-01-1")),
        str(_id("LGT-01-2")),
        str(_id("SW-LGT-01")),
    }
    assert "LGT-01-1" in text
    assert "LGT-01-2" in text
    assert "SW-LGT-01" in text
    assert "LGT-01-3" not in text
    assert "Fixture spacing" not in text


def test_lighting_rcp_changes_only_when_source_inventory_changes() -> None:
    two_lights = asyncio.run(LightingRCPGenerator().generate(_input(light_count=2)))
    three_lights = asyncio.run(LightingRCPGenerator().generate(_input(light_count=3)))

    assert two_lights.metadata["fixture_count"] == 2
    assert three_lights.metadata["fixture_count"] == 3
    assert two_lights.metadata["device_ids"] != three_lights.metadata["device_ids"]
    assert "LGT-01-3" not in _text(two_lights.content)
    assert "LGT-01-3" in _text(three_lights.content)


@pytest.mark.parametrize("width_m,length_m,scale", [(6, 4, 50), (24, 16, 150)])
def test_rcp_pdf_scale_is_physical_and_title_fields_stay_in_the_frame(width_m, length_m, scale) -> None:
    source = _input(light_count=2, width_m=width_m, length_m=length_m)
    source.project_name = "Residential Lighting Coordination With Long Source Project Name " * 2
    result = asyncio.run(LightingRCPGenerator().generate(source))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        outlines = [path["rect"] for path in page.get_drawings()
                    if path["type"] == "s" and path["color"] == pytest.approx((.2, .2, .2), abs=.001)]
        assert len(outlines) == 1
        actual = (outlines[0].width * 25.4 / 72, outlines[0].height * 25.4 / 72)
        assert actual == pytest.approx((width_m * 1000 / scale, length_m * 1000 / scale), rel=0, abs=.0001)
        text = page.get_text()
        assert f"SCALE 1:{scale}" in text
        assert "TRACE: SEE PDF METADATA" in text
        points_per_mm = 72 / 25.4
        inset = 10 * points_per_mm
        title_bounds, = [path["rect"] for path in page.get_drawings()
                         if path["fill"] == (1, 1, 1)
                         and path["rect"].height == pytest.approx(page.rect.height - 2 * inset, abs=.01)
                         and path["rect"].x1 == pytest.approx(page.rect.width - inset, abs=.01)]
        assert title_bounds.width / points_per_mm == pytest.approx(68, abs=.01)
        title_spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
                       for line in block["lines"] for span in line["spans"]
                       if span["bbox"][0] >= title_bounds.x0 and span["bbox"][1] >= title_bounds.y0
                       and span["bbox"][3] <= title_bounds.y1]
        assert len(title_spans) >= 7
        assert all(title_bounds.contains(pymupdf.Rect(span["bbox"])) for span in title_spans)


def _assert_readable_pdf(content: bytes) -> None:
    reader = PdfReader(BytesIO(content))
    for index, source_page in enumerate(reader.pages):
        with pymupdf.open(stream=content, filetype="pdf") as document:
            _assert_readable_page(document[index], source_page)


def _assert_readable_page(page, source_page) -> None:
    cap_heights = {}
    for resource in source_page["/Resources"]["/Font"].values():
        font = resource.get_object()
        descriptor = font.get("/FontDescriptor")
        if descriptor is not None:
            name = str(font["/BaseFont"]).lstrip("/").split("+")[-1]
            cap_heights[name] = float(descriptor.get_object()["/CapHeight"])
    lines = [line for block in page.get_text("dict")["blocks"] if "lines" in block
             for line in block["lines"]]
    assert all(line["dir"] == pytest.approx((1, 0), abs=.001) for line in lines), "Warnings must not be diagonal over the plan"
    spans = [span for line in lines for span in line["spans"] if span["text"].strip()]
    for span in spans:
        assert span["font"] in cap_heights, "Readable cap height requires embedded font evidence"
        actual_height_mm = span["size"] * cap_heights[span["font"]] / 1000 * 25.4 / 72
        minimum = 3.5 if span["text"] in {"Living Room", "Upper Bedroom"} else 2.5
        assert actual_height_mm >= minimum - .001, (span["text"], actual_height_mm)
    symbol_bounds = [path["rect"] for path in page.get_drawings()
                     if path["fill"] is not None
                     and (path["fill"] == pytest.approx(RCP_LIGHT_FILL, abs=.001)
                          or path["fill"] == pytest.approx(RCP_SYMBOL_INK, abs=.001))]
    for span in spans:
        assert not any(pymupdf.Rect(span["bbox"]).intersects(bounds) for bounds in symbol_bounds), span["text"]
    text_bounds = [pymupdf.Rect(span["bbox"]) for span in spans]
    assert not any(first.intersects(second) for index, first in enumerate(text_bounds)
                   for second in text_bounds[index + 1:]), "Actual plotted text boxes overlap"
    assert "NOT FOR CONSTRUCTION" in page.get_text()


@pytest.mark.parametrize("width_m,length_m", [(6, 4), (24, 16)])
def test_rcp_actual_pdf_text_is_readable_horizontal_and_clear_of_symbols(width_m, length_m) -> None:
    source = _input(light_count=2, width_m=width_m, length_m=length_m)
    result = asyncio.run(LightingRCPGenerator().generate(source))
    _assert_readable_pdf(result.content)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        leaders = [item for path in page.get_drawings()
                   if path["color"] == pytest.approx((.25, .25, .25), abs=.001)
                   and path["type"] == "s" and path["fill"] is None
                   for item in path["items"] if item[0] == "l"]
        symbols = [path["rect"] for path in page.get_drawings()
                   if path["fill"] == pytest.approx(RCP_LIGHT_FILL, abs=.001)
                   or path["fill"] == pytest.approx(RCP_SYMBOL_INK, abs=.001)]
        assert len(symbols) == 3
        for symbol in symbols:
            assert any(symbol.contains(segment[1]) or symbol.contains(segment[2])
                       for segment in leaders), "Every device label needs a real leader to its symbol"
        labels = [pymupdf.Rect(span["bbox"])
                  for block in page.get_text("dict")["blocks"] if "lines" in block
                  for line in block["lines"] for span in line["spans"]]
        for _, start, end in leaders:
            assert start.x == pytest.approx(end.x, abs=.001) or start.y == pytest.approx(end.y, abs=.001)
            bounds = pymupdf.Rect(start, end).normalize()
            bounds = bounds + (-.25, -.25, .25, .25)
            for label in labels:
                assert not bounds.intersects(label), "Leader crosses actual plotted text"


@pytest.mark.parametrize("mutation", ["overlap", "rotation", "small_text"])
def test_rcp_readability_oracle_rejects_tampered_pdf(mutation) -> None:
    result = asyncio.run(LightingRCPGenerator().generate(_input(light_count=2)))
    _assert_readable_pdf(result.content)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        if mutation == "overlap":
            symbol = next(path["rect"] for path in page.get_drawings()
                          if path["fill"] == pytest.approx(RCP_LIGHT_FILL, abs=.001))
            point, rotation, size = symbol.tl + (0, 6), 0, 12
        else:
            point, rotation, size = pymupdf.Point(40, 140), (90 if mutation == "rotation" else 0), 5
        font_path = Path(__file__).resolve().parents[2] / "app/assets/fonts/Sarabun-Regular.ttf"
        page.insert_font(fontname="tamper", fontfile=str(font_path))
        page.insert_text(point, "TAMPER", fontname="tamper", fontsize=size, rotate=rotation)
        expected_error = "Warnings" if mutation == "rotation" else "TAMPER"
        with pytest.raises(AssertionError, match=expected_error):
            _assert_readable_pdf(document.tobytes())


def test_rcp_missing_font_metrics_fail_closed(monkeypatch) -> None:
    monkeypatch.setattr("app.services.generators.lighting_rcp_generator._font", lambda bold=False: "Helvetica")
    with pytest.raises(ValueError, match="measurable capital height"):
        asyncio.run(LightingRCPGenerator().generate(_input(light_count=2)))


def test_rcp_light_switch_is_not_counted_or_drawn_as_a_second_light() -> None:
    source = _input(light_count=1)
    assert source.dxf_composition is not None
    source.dxf_composition.devices[-1].device_type = "light_switch"
    result = asyncio.run(LightingRCPGenerator().generate(source))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        shapes = [path for page in document for path in page.get_drawings()]
        assert sum(path["fill"] == pytest.approx(RCP_LIGHT_FILL, abs=.001) for path in shapes) == 1
        assert sum(path["fill"] == pytest.approx(RCP_SYMBOL_INK, abs=.001) for path in shapes) == 1
    assert result.metadata["fixture_count"] == 1
    assert result.metadata["switch_count"] == 1


def test_rcp_switch_tip_does_not_hide_a_nearby_door_crossing() -> None:
    door = [((22 * mm, 10 * mm), (22 * mm, 14 * mm))]
    label = LightingRCPGenerator()._find_plan_label(
        lines=["S3"], anchor=(20 * mm, 12 * mm), allowed=(0, 0, 40 * mm, 24 * mm),
        height_mm=2.65, occupied=[], segments=[], label_obstacles=door, leader_barriers=door,
        switch=True, clear_only=True,
    )
    assert label is not None and label.leader
    assert _leader_is_clear(label.leader, door)


def test_rcp_s7_uses_the_other_elbow_unless_a_door_blocks_it() -> None:
    tip = (20 * mm, 12 * mm)
    label = (24 * mm, 21 * mm, 28 * mm, 25 * mm)
    control = [(tip, (27 * mm, 16 * mm))]
    route = _label_leader(tip, label, [], control, clear=3.2 * mm)
    assert route and _leader_crossings(route, control, 3.2 * mm) == 0
    door = [((18 * mm, 18 * mm), (22.4 * mm, 18 * mm))]
    constrained = _label_leader(tip, label, [], control, door, 3.2 * mm)
    assert constrained and _leader_is_clear(constrained, door)
    assert _leader_crossings(constrained, control, 3.2 * mm) == 1


def test_rcp_l4_tries_a_different_tag_position_if_the_leader_crosses_a_control() -> None:
    control = [((24 * mm, 10 * mm), (24 * mm, 14 * mm))]
    label = LightingRCPGenerator()._find_plan_label(
        lines=["L4"], anchor=(20 * mm, 12 * mm), allowed=(0, 0, 40 * mm, 24 * mm),
        height_mm=2.65, occupied=[], segments=control, clear_only=True,
    )
    assert label and label.leader and label.crossings == 0
    assert _leader_crossings(label.leader, control) == 0


def test_rcp_hall_uses_a_readable_short_name_before_smaller_print() -> None:
    # The strip fits a full-height short name or a reduced single-line long name.
    plan = LightingRCPGenerator()._plan_room_caption(
        _room_captions("Hallway Floor 1", None, "R1", 3.55, 2.65),
        anchor=(16 * mm, 5 * mm), allowed=(0, 0, 32 * mm, 10 * mm),
        occupied=[], segments=[], door_lines=[], wall_lines=[], tags=[], tag_height_mm=2.65,
    )
    assert plan is not None
    caption, label, _ = plan
    assert label.lines == ("Hall 1",) and caption.height_mm == 3.55


def test_rcp_control_breaks_at_solid_leader_without_erasing_leader_or_ends() -> None:
    data = BytesIO()
    size = (40 * mm, 30 * mm)
    paper = Canvas(data, pagesize=size)
    # At 20 pt the dash is starting. The vertical leader crosses its ink at 21 pt.
    start = (5 * mm, 15 * mm)
    cross = start[0] + 21
    leader = ((cross, 10 * mm), (cross, 20 * mm))
    paper.setLineWidth(0.35)
    paper.line(*leader[0], *leader[1])
    _draw_control_path(paper, [start, (35 * mm, start[1])], [], size, [leader])
    paper.showPage()
    paper.save()
    with pymupdf.open(stream=data.getvalue(), filetype="pdf") as doc:
        image = doc[0].get_pixmap(matrix=pymupdf.Matrix(10, 10), colorspace=pymupdf.csGRAY)

        def ink(offset: float) -> int:
            return image.pixel(round(10 * (start[0] + offset)), round(10 * start[1]))[0]

        assert ink(21) < 100
        assert ink(20.4) > 245 and ink(21.8) > 245
        assert ink(1) < 150 and ink(17) < 150 and ink(25) < 150 and ink(84.5) < 150


def test_rcp_lamp_remains_clear_of_foreign_control_and_adjacent_switch_ink() -> None:
    # The path crosses a third lamp and the base of a neighbouring switch
    # extends 0.5 mm into the same circle. Inspect the printed ink, not the path bounds.
    data = BytesIO()
    size = (40 * mm, 30 * mm)
    paper = Canvas(data, pagesize=size)
    lamp = (20 * mm, 15 * mm)
    paper.setLineWidth(0.45)
    paper.circle(*lamp, 3 * mm)
    _draw_control_path(paper, [(5 * mm, 15 * mm), (35 * mm, 15 * mm)], [lamp], size)
    _draw_switch_symbol(paper, (20 * mm, 20.5 * mm), [lamp], size)
    paper.showPage()
    paper.save()
    with pymupdf.open(stream=data.getvalue(), filetype="pdf") as document:
        image = document[0].get_pixmap(dpi=508, colorspace=pymupdf.csGRAY)

        def ink(x_mm: float, y_mm: float) -> int:
            return image.pixel(round(20 * x_mm), round(20 * (30 - y_mm)))[0]

        assert min(ink(x / 10, 15) for x in range(180, 221)) > 245
        assert min(ink(x / 10, 15) for x in range(70, 131)) < 140
        assert ink(20, 17.7) > 245
        assert ink(20, 18) < 100 and ink(20, 19) < 100


def _two_floor_input(*, upper_width_m: float = 6) -> GeneratorInput:
    source = _input(light_count=1)
    second_room = str(_id("room-2"))
    first_vertices = [(0, 0), (6000, 0), (6000, 4000), (0, 4000)]
    upper_vertices = [(0, 0), (upper_width_m * 1000, 0),
                      (upper_width_m * 1000, 4000), (0, 4000)]
    source.rooms[0]["floor_number"] = 1
    upper = {"id": second_room, "name": "Upper Bedroom", "floor_number": 2}
    source.rooms.append(upper)
    composition = source.dxf_composition
    assert composition is not None
    composition.floor_count = 2
    composition.floors = [
        DXFFloorInput(_id("floor-1"), 1, 0, first_vertices,
                      [{**source.rooms[0], "boundary_vertices": first_vertices}], [], []),
        DXFFloorInput(_id("floor-2"), 2, 3000, upper_vertices,
                      [{**upper, "boundary_vertices": upper_vertices}], [], []),
    ]
    upper_light = replace(composition.devices[0], id=_id("upper-light"),
                          room_id=second_room, floor_number=2, label="UPPER-LIGHT")
    upper_switch = replace(composition.devices[1], id=_id("upper-switch"),
                           room_id=second_room, floor_number=2, label="UPPER-SWITCH",
                           properties={"controlled_device_ids": [str(upper_light.id)]})
    composition.devices.extend([upper_light, upper_switch])
    source.spec_json["room_boundary_vertices"].extend(
        {"room_id": second_room, "vertex_order": index, "x_m": x / 1000, "y_m": y / 1000}
        for index, (x, y) in enumerate(upper_vertices))
    return source


def _assert_floor_pages(content: bytes, source: GeneratorInput, expected_scales: tuple[int, ...]) -> None:
    composition = source.dxf_composition
    assert composition is not None
    with pymupdf.open(stream=content, filetype="pdf") as document:
        assert len(document) == len(composition.floors), "Each source floor needs a real PDF page"
        for index, floor in enumerate(sorted(composition.floors, key=lambda item: item.floor_number)):
            page = document[index]
            text = page.get_text()
            assert f"LEVEL {floor.floor_number}" in text
            assert f"({index + 1}/{len(document)})" in text
            names = {room["name"] for room in floor.rooms}
            for room in source.rooms:
                assert (room["name"] in text) == (room["name"] in names), "A floor label leaked or was omitted"
            devices = [item for item in composition.devices if item.floor_number == floor.floor_number]
            for device in composition.devices:
                assert (device.label in text) == (device in devices), "Actual device labels must belong to this floor"
            outlines = [path["rect"] for path in page.get_drawings()
                        if path["type"] == "s" and path["color"] == pytest.approx((.2, .2, .2), abs=.001)]
            assert len(outlines) == len(floor.rooms)
            scale = expected_scales[index]
            assert f"SCALE 1:{scale}" in text
            for bounds, room in zip(outlines, floor.rooms, strict=True):
                vertices = room["boundary_vertices"]
                expected = ((max(x for x, _ in vertices) - min(x for x, _ in vertices)) / scale,
                            (max(y for _, y in vertices) - min(y for _, y in vertices)) / scale)
                assert (bounds.width * 25.4 / 72, bounds.height * 25.4 / 72) == pytest.approx(expected, abs=.0001)
            lights = [path for path in page.get_drawings()
                      if path["fill"] == pytest.approx(RCP_LIGHT_FILL, abs=.001)]
            switches = [path for path in page.get_drawings()
                        if path["fill"] == pytest.approx(RCP_SYMBOL_INK, abs=.001)]
            assert len(lights) == sum(item.device_type == "light" for item in devices)
            assert len(switches) == sum(item.device_type == "switch" for item in devices)


@pytest.mark.parametrize("upper_width_m,scales", [(6, (50, 50)), (24, (50, 75))])
def test_rcp_overlapping_floor_coordinates_have_separate_physical_pages(tmp_path, upper_width_m, scales) -> None:
    source = _two_floor_input(upper_width_m=upper_width_m)
    original = deepcopy(source)
    result = asyncio.run(LightingRCPGenerator().generate(source))
    assert source == original, "The presentation adapter must not mutate the frozen source"
    (tmp_path / "source-floor-rcp.pdf").write_bytes(result.content)
    _assert_floor_pages(result.content, source, scales)
    _assert_readable_pdf(result.content)
    assert result.metadata["drawing_scale"] == (scales[0] if len(set(scales)) == 1 else None)
    assert [page["floor_number"] for page in result.metadata["pages"]] == [1, 2]
    assert set(result.metadata["device_ids"]) == {str(item.id) for item in source.dxf_composition.devices}
    reversed_source = deepcopy(source)
    reversed_source.rooms.reverse()
    reversed_source.dxf_composition.floors.reverse()
    reversed_source.dxf_composition.devices.reverse()
    rerun = asyncio.run(LightingRCPGenerator().generate(reversed_source))
    with pymupdf.open(stream=result.content, filetype="pdf") as first, pymupdf.open(stream=rerun.content, filetype="pdf") as second:
        assert [page.get_text() for page in first] == [page.get_text() for page in second]
        assert [page.get_drawings() for page in first] == [page.get_drawings() for page in second]


@pytest.mark.parametrize("mutation,error", [
    ("missing_floor", "RCP_FLOOR_INVENTORY"),
    ("wrong_device_floor", "RCP_DEVICE_FLOOR"),
    ("wrong_room_floor", "RCP_ROOM_FLOOR"),
    ("missing_room_lineage", "RCP_ROOM_FLOOR"),
    ("geometry_drift", "RCP_ROOM_GEOMETRY"),
    ("cross_floor_control", "RCP_CONTROL_FLOOR"),
    ("orphan_device", "RCP_DEVICE_ROOM"),
])
def test_rcp_floor_source_conflicts_fail_before_drawing(mutation, error) -> None:
    source = _two_floor_input()
    composition = source.dxf_composition
    if mutation == "missing_floor":
        composition.floors.pop()
    elif mutation == "wrong_device_floor":
        composition.devices[-1].floor_number = 1
    elif mutation == "wrong_room_floor":
        source.rooms[-1]["floor_number"] = 1
    elif mutation == "missing_room_lineage":
        composition.floors.clear()
        for room in source.rooms:
            room.pop("floor_number")
    elif mutation == "geometry_drift":
        source.spec_json["room_boundary_vertices"][-1]["x_m"] += .01
    elif mutation == "cross_floor_control":
        composition.devices[-1].properties["controlled_device_ids"] = [str(composition.devices[0].id)]
    else:
        composition.devices[-1].room_id = "missing-source-room"
    with pytest.raises(ValueError, match=error):
        asyncio.run(LightingRCPGenerator().generate(source))


@pytest.mark.parametrize("mutation", ["drop_floor", "swap_pages"])
def test_floor_page_oracle_rejects_tampered_actual_pdf(mutation) -> None:
    source = _two_floor_input()
    result = asyncio.run(LightingRCPGenerator().generate(source))
    _assert_floor_pages(result.content, source, (50, 50))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        if mutation == "drop_floor":
            document.delete_page(1)
        else:
            document.select([1, 0])
        with pytest.raises(AssertionError):
            _assert_floor_pages(document.tobytes(), source, (50, 50))


def test_rcp_can_use_frozen_composition_geometry_without_spec_reconstruction() -> None:
    source = _two_floor_input()
    source.spec_json.pop("room_boundary_vertices")
    result = asyncio.run(LightingRCPGenerator().generate(source))
    _assert_floor_pages(result.content, source, (50, 50))
    _assert_readable_pdf(result.content)


def test_rcp_readability_oracle_checks_upper_page_not_only_the_first() -> None:
    source = _two_floor_input()
    result = asyncio.run(LightingRCPGenerator().generate(source))
    _assert_readable_pdf(result.content)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        upper = document[1]
        symbol = next(path["rect"] for path in upper.get_drawings()
                      if path["fill"] == pytest.approx(RCP_LIGHT_FILL, abs=.001))
        font_path = Path(__file__).resolve().parents[2] / "app/assets/fonts/Sarabun-Regular.ttf"
        upper.insert_font(fontname="tamper", fontfile=str(font_path))
        upper.insert_text(symbol.tl + (0, 6), "TAMPER", fontname="tamper", fontsize=12)
        with pytest.raises(AssertionError, match="TAMPER"):
            _assert_readable_pdf(document.tobytes())


def test_room_leader_targets_clear_interior_without_moving_the_fixture():
    from reportlab.lib.units import mm
    from app.services.generators.lighting_rcp_generator import _label_leader, _room_leader_anchor

    # QA-HARD13, Cross Hall. The centre is just outside a symbol, but
    # inside the 1 mm leader clearance so every route used to be blocked.
    outline = [(-65., -24.), (65., -24.), (65., 24.), (-65., 24.)]
    center = (0., 0.)
    obstacle = (0.688 * mm, -12., 20., 5.)
    caption = (-135., -8., -76., 8.)
    assert _label_leader(center, caption, [obstacle]) is None
    target = _room_leader_anchor(center, outline, [obstacle])
    assert -65 < target[0] < obstacle[0] - 1.35 * mm and -24 < target[1] < 24
    assert _label_leader(target, caption, [obstacle])
    assert _room_leader_anchor(center, outline, []) == center
    assert _room_leader_anchor(center, outline, [obstacle]) == target


def test_room_leader_rejects_fully_occupied_room_and_avoids_concave_void():
    from app.services.generators.lighting_rcp_generator import RCPLayoutCapacityError, _room_leader_anchor

    outline = [(0., 0.), (60., 0.), (60., 16.), (16., 16.), (16., 60.), (0., 60.)]
    x, y = _room_leader_anchor((30., 30.), outline, [])
    assert 0 < x < 60 and 0 < y < 60 and min(x, y) < 16
    with pytest.raises(RCPLayoutCapacityError, match="no clear interior"):
        _room_leader_anchor((30., 30.), outline, [(0., 0., 60., 60.)])


def test_room_leader_uses_direct_route_only_when_elbows_are_blocked():
    from reportlab.lib.units import mm
    from app.services.generators.lighting_rcp_generator import _label_leader

    start = (0., 0.)
    caption = (40. + mm, 40., 60., 50.)
    obstacles = [(35., -2., 44., 6.), (-2., 34., 6., 44.)]
    diagonal = [(start, (40., 40.))]
    assert _label_leader(start, caption, obstacles) == diagonal
    assert _label_leader(start, caption, obstacles, diagonal) is None
    assert _label_leader(start, caption, obstacles + [(18., 18., 22., 22.)]) is None


def test_rcp_material_register_retains_catalog_key_and_thai_description():
    from io import BytesIO

    import pymupdf
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen.canvas import Canvas
    from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
    from app.services.generators.thai_boq_forms import CATALOG_TH

    material = "CLG-KNAUF-CONCEALED-STD-9"
    stream = BytesIO()
    size = landscape(A3)
    canvas = Canvas(stream, pagesize=size)
    LightingRCPGenerator()._draw_ceiling_material_register(
        canvas, size, {material: "CF1", "CUSTOM-CEILING": "CF2"}, "QA-HARD13",
    )
    canvas.save()
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as document:
        register = " ".join(document[-1].get_text().split())
        assert f"CF1 {material}" in register
        assert CATALOG_TH[material] in register
        assert register.count("CUSTOM-CEILING") == 1


@pytest.mark.parametrize(("sheet", "portrait"), [("A3", True), ("A2", True), ("A2", False)])
def test_rcp_register_runs_on_to_another_page_and_loses_no_beam_strip(sheet, portrait):
    from io import BytesIO
    from types import SimpleNamespace

    import pymupdf
    from reportlab.pdfgen.canvas import Canvas
    from app.services.generators.lighting_rcp_generator import (LightingRCPGenerator, RCPLayoutCapacityError,
                                                                paper_size_pt)

    rooms = [{"id": f"room-{n:02d}", "name": f"Room {n:02d}"} for n in range(24)]
    finishes = {room["id"]: SimpleNamespace(material_ref="CUSTOM", height_mm=2700.0, drops=[
        SimpleNamespace(height_mm=2500.0 + n, beam_code=f"TB-{i:02d}{n}", drop_id=f"{i}{n}", beam_id=f"beam{i:02d}{n}xx")
        for n in range(2)]) for i, room in enumerate(rooms)}
    spec = {
        "hip_ceiling_review_version": 1,
        "brief_ceiling_targets": [{"room_id": r["id"], "target_m": 2.7, "target_source": "brief"} for r in rooms],
        "preliminary_ceiling_parameter_register": [
            {"room_id": r["id"], "catalog_source": {"environment": "interior_dry"}} for r in rooms],
    }
    stream = BytesIO()
    size = paper_size_pt(sheet, "portrait" if portrait else "landscape")
    canvas = Canvas(stream, pagesize=size)

    def draw():
        LightingRCPGenerator()._draw_ceiling_material_register(
            canvas, size, {"CUSTOM": "CF1"}, "QA-RUN-ON", views=[SimpleNamespace(floor_number=1, rooms=rooms)],
            finishes=finishes, spec=spec)

    if sheet == "A3":
        # The next sheet size comes first.
        with pytest.raises(RCPLayoutCapacityError, match="paper height"):
            draw()
        return
    draw()
    canvas.save()
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as document:
        pages = [page.get_text() for page in document if page.get_text().strip()]
        assert len(pages) > 1
        assert all("CEILING MATERIAL REGISTER" in text and "NOT FOR CONSTRUCTION" in text for text in pages)
        assert all("(CONTINUED)" in text for text in pages[1:]) and "(CONTINUED)" not in pages[0]
        whole = " ".join(pages)
        assert all(whole.count(drop.beam_code) == 1 for finish in finishes.values() for drop in finish.drops)
        assert all("Beam ID" in text or "Below = shortfall" in text for text in pages[1:])
        assert whole.count("CF tags identify the allowance") == 1
        for page in document:
            assert all(page.rect.contains(pymupdf.Rect(word[:4])) for word in page.get_text("words"))
