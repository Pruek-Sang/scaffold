"""Tests for A3/A4 schedules backed by materialized opening geometry."""

from __future__ import annotations

from io import BytesIO
import json
import uuid

import openpyxl
import pytest

from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.door_window_schedule_generator import (
    DoorWindowScheduleGenerator,
)
from tests.helpers.format_validators import validate_xlsx_format


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep this pure generator suite independent from the database fixture."""


def _input_with_openings() -> tuple[GeneratorInput, dict[str, str]]:
    project_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    wall_id = uuid.uuid4()
    door_id = uuid.uuid4()
    window_id = uuid.uuid4()
    input_data = GeneratorInput(
        project_id=project_id,
        project_name="Schedule Source House",
        project_code="SCH-01",
        design_run_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
        spec_version=1,
        dxf_composition=DXFCompositionInput(
            building_id=project_id,
            profile="architectural_baseline",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0,
                    footprint=[],
                    rooms=[{"id": room_id, "name": "Bedroom 1"}],
                    wall_segments=[
                        {
                            "id": wall_id,
                            "segment_order": 2,
                            "wall_type_code": "EXT",
                        }
                    ],
                    openings=[
                        {
                            "id": door_id,
                            "room_id": room_id,
                            "opening_type": "door",
                            "opening_subtype": "single_swing",
                            "width_mm": 800,
                            "height_mm": 2000,
                            "sill_height_mm": 0,
                            "position_along_wall_mm": 600,
                            "host_wall_segment_id": wall_id,
                            "swing_direction": "inward",
                            "swing_side": "left",
                            "status": "preliminary",
                        },
                        {
                            "id": window_id,
                            "room_id": room_id,
                            "opening_type": "window",
                            "opening_subtype": "sliding",
                            "width_mm": 1200,
                            "height_mm": 1200,
                            "sill_height_mm": 900,
                            "position_along_wall_mm": 1800,
                            "host_wall_segment_id": wall_id,
                            "status": "preliminary",
                        },
                    ],
                )
            ],
        ),
    )
    return input_data, {"door": str(door_id), "window": str(window_id)}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("document_code", "sheet_name", "expected_tag", "expected_id", "expected_width"),
    (
        ("A3", "DOOR-SCHEDULE", "D101", "door", 800),
        ("A4", "WINDOW-SCHEDULE", "W101", "window", 1200),
    ),
)
async def test_schedule_uses_only_matching_opening_geometry(
    document_code: str,
    sheet_name: str,
    expected_tag: str,
    expected_id: str,
    expected_width: int,
) -> None:
    input_data, ids = _input_with_openings()
    result = await DoorWindowScheduleGenerator(document_code).generate(input_data)

    validate_xlsx_format(result.content)
    workbook = openpyxl.load_workbook(BytesIO(result.content), data_only=False)
    worksheet = workbook[sheet_name]
    assert worksheet.cell(row=6, column=1).value == expected_tag
    assert worksheet.cell(row=6, column=6).value == expected_width
    assert worksheet.cell(row=5, column=12).value == "ชนิดตามแปลน"
    assert worksheet.cell(row=6, column=12).value == f"{expected_tag[0]}01"
    assert [worksheet.cell(row=6, column=c).value for c in (13, 14)] == (
        ["Bedroom 1", "ขวา"] if document_code == "A3" else ["-", "-"])
    metadata = dict(workbook["metadata"].values)
    assert workbook["metadata"].sheet_state == "hidden"
    assert json.loads(metadata["opening_ids"]) == [ids[expected_id]]
    assert openpyxl.load_workbook(BytesIO(result.content), data_only=True)[sheet_name]["F7"].value == 1
    assert worksheet.cell(row=7, column=1).value == "TOTAL OPENINGS"
    assert result.metadata["opening_ids"] == [ids[expected_id]]
    assert result.metadata["source_model"] == "dxf_composition.openings"


@pytest.mark.asyncio
async def test_schedule_changes_when_opening_geometry_changes() -> None:
    input_data, _ids = _input_with_openings()
    initial = await DoorWindowScheduleGenerator("A3").generate(input_data)
    input_data.dxf_composition.floors[0].openings[0]["width_mm"] = 1000
    changed = await DoorWindowScheduleGenerator("A3").generate(input_data)

    initial_width = openpyxl.load_workbook(BytesIO(initial.content)).active.cell(
        row=6,
        column=6,
    ).value
    changed_width = openpyxl.load_workbook(BytesIO(changed.content)).active.cell(
        row=6,
        column=6,
    ).value
    assert initial_width == 800
    assert changed_width == 1000
    assert initial.content != changed.content


@pytest.mark.asyncio
async def test_schedule_fails_closed_without_the_requested_opening_type() -> None:
    input_data, _ids = _input_with_openings()
    input_data.dxf_composition.floors[0].openings = [
        input_data.dxf_composition.floors[0].openings[0]
    ]

    with pytest.raises(ValueError, match="no matching openings"):
        await DoorWindowScheduleGenerator("A4").generate(input_data)
