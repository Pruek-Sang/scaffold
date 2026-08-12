"""Source-driven Lighting RCP parity tests for Phase 28."""

from __future__ import annotations

import asyncio
import uuid
from io import BytesIO

from pypdf import PdfReader

from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    GeneratorInput,
)
from app.services.generators.lighting_rcp_generator import LightingRCPGenerator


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


def _input(*, light_count: int) -> GeneratorInput:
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
        (6.0, 0.0),
        (6.0, 4.0),
        (0.0, 4.0),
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
                "area_m2": 24.0,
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
