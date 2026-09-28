"""Phase 28 source-driven section and elevation DXF acceptance tests."""

from __future__ import annotations

import hashlib
import io
import json
import uuid
import zipfile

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


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure generator tests independent from database role seeding."""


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
        for item in drawing["items"]
        if item[0] == "l"
    ]
    assert "source room boundaries (not walls)" in document[0].get_text()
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
    generated = await DXFGenerator().generate(_architectural_input())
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
    assert verdict["errors"] == []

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
    assert architecture_contract["final_status"] == "NEEDS_ENGINEER_REVIEW"
    assert architecture_contract["gaps"] == []
    assert {
        sheet["sheet_id"] for sheet in architecture_contract["sheets"]
    } == expected_architecture_layouts
    assert not list(architecture.audit().errors)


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
    assert verify_dxf_zip_quality(generated.content)["errors"] == []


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
    assert scorecards["semantic_presence_verdict"] == "PASS"
    assert scorecards["local_verdict"] == "PASS"
    assert scorecards["final_verdict"] == "NEEDS_EVIDENCE"
    assert "human_gui_editability" in scorecards["unverified_final_gates"]
    assert (
        "drafting_semantic_presence"
        in scorecards["contract"]["semantic_categories"]
    )
    assert "drafting_visual_quality" not in scorecards["contract"][
        "semantic_categories"
    ]
    assert scorecards["sheet_count"] == manifest["auxiliary_sheet_count"]
    assert all(
        scorecard["semantic_presence_score"] >= 80.0
        and scorecard["semantic_presence_verdict"] == "PASS"
        and scorecard["score"] == scorecard["semantic_presence_score"]
        and scorecard["local_verdict"] == "PASS"
        and all(
            category["percent"] >= 80.0
            for category in scorecard["category_scores"].values()
        )
        for scorecard in scorecards["scorecards"]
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
async def test_scorecard_proof_is_recomputed_instead_of_trusted() -> None:
    generated = await DXFGenerator().generate(_architectural_input())
    with zipfile.ZipFile(io.BytesIO(generated.content)) as source:
        bundle = {name: source.read(name) for name in source.namelist()}

    proof_path = "proofs/drawing_sheet_scorecards.json"
    proof = json.loads(bundle[proof_path])
    proof["scorecards"][0]["score"] = 12.0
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
        expected = f"GAP: {gap['code']} / {gap['message']}"
        assert expected in reconstructed.values(), "Full source warning must survive page boundaries"
    for standard in structural["standards"]:
        assert (f"STANDARD: {standard['authority_id']} / {standard['version']} / "
                f"{standard['activation_status']}") in reconstructed.values()
    assert "NOT FOR CONSTRUCTION - ENGINEER REVIEW REQUIRED" in reconstructed.values()
    # Negative control: dropping a visible continuation fragment loses source truth.
    assert len(note_entities) > 1
    removed = note_entities.pop(-2)
    removed_index = next(value.split("=", 1)[1] for value in _xdata(removed)
                         if value.startswith("basis_source_note_index="))
    tampered = "".join(entity.dxf.text for entity in note_entities
                       if "basis_source_note_index=" + removed_index in _xdata(entity))
    assert tampered != reconstructed[removed_index]
