"""Phase 28 source-driven section and elevation DXF acceptance tests."""

from __future__ import annotations

import io
import json
import uuid
import zipfile

import ezdxf
import pytest

from app.services.generators.base import (
    DXFCompositionInput,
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
from app.services.generators.dxf_generator import DXFGenerator


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure generator tests independent from database role seeding."""


def _stable_uuid(label: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"scaffold-phase28:{label}")


def _source_ref(table: str, source_id: object) -> dict[str, str]:
    return {
        "source_table": table,
        "source_id": str(source_id),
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
                    }
                ],
                slab_thickness_mm=150.0,
            )
        )

    section_lines = []
    if include_section:
        section_lines.append(
            DXFSectionLineInput(
                section_id="A-A",
                start_x_mm=3_000.0,
                start_y_mm=-500.0,
                end_x_mm=3_000.0,
                end_y_mm=6_500.0,
                view_direction="NORTH",
                source_status="calculated",
                source_ref=_source_ref("bim.section_lines", "A-A"),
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
        site_boundary=DXFSiteBoundaryInput(
            vertices=[
                (-2_000.0, -3_000.0),
                (12_000.0, -3_000.0),
                (12_000.0, 10_000.0),
                (-2_000.0, 10_000.0),
            ],
            road_frontage_edges=[(0, 1)],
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
            },
        }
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
    assert _entities_with_xdata(document, "level_z_mm=3200")
    assert _entities_with_xdata(document, "ridge_elevation_mm=8400")
    assert _entities_with_xdata(document, "opening_id=" + str(_stable_uuid("floor-1-opening-south")))
    assert _entities_with_xdata(document, "footing_id=" + str(_stable_uuid("footing-1")))

    verdict = verify_dxf_zip_quality(generated.content)
    assert verdict["errors"] == []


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
    assert first_widths == [1_200.0, 1_200.0]
    assert second_widths == [1_800.0, 1_800.0]


@pytest.mark.asyncio
async def test_generator_does_not_invent_section_without_section_source() -> None:
    generated = await DXFGenerator().generate(
        _architectural_input(include_section=False)
    )
    manifest, document = _read_floor_one(generated.content)

    assert not any(
        name.startswith("SECTION-")
        for name in document.layout_names_in_taborder()
    )
    assert not any(
        sheet["layout_name"].startswith("SECTION-")
        for sheet in manifest["floors"][0]["auxiliary_sheets"]
    )
    assert not _entities_with_xdata(document, "SECTION_TITLE")
