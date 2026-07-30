"""Ad hoc one-house DXF composition contract tests.

This file is intentionally placed in scratch/ because it is a focused review
gate for AI-generated DXF composition work. It does not replace the full
Track B post-deploy suite.

Contract under test:
  - One canonical house may have up to 3 floors in the MVP path.
  - Mode 1 returns one ZIP package containing one composite DXF per floor.
  - Mode 2 returns one combined DXF with floor regions separated horizontally.
  - DXF bytes must parse with ezdxf and expose SCAFFOLD lineage XDATA.
  - Every generated floor must include closed room-boundary polygons on the
    canonical A-ROOM layer; legacy A-ROOM-AREA entities are forbidden.
  - Preview/default geometry must not be mistaken for DB-verified construction
    source data.
"""

from __future__ import annotations

import io
import json
import sys
import uuid
import zipfile
from hashlib import sha256
from pathlib import Path
from typing import Any

import ezdxf
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "src" / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.generators.base import (  # noqa: E402
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.drawing_conventions import APPID_SCAFFOLD  # noqa: E402
from app.services.generators.dxf_generator import DXFGenerator  # noqa: E402


PROJECT_ID = uuid.UUID("20000000-0000-0000-0000-000000000010")
SPEC_ID = uuid.UUID("20000000-0000-0000-0000-000000000015")
DESIGN_RUN_ID = uuid.UUID("20000000-0000-0000-0000-000000000020")
EXPORT_ID = uuid.UUID("20000000-0000-0000-0000-000000000030")
BUILDING_ID = uuid.UUID("20000000-0000-0000-0000-000000000040")


def _room(room_id: str, name: str, x: float, y: float) -> dict[str, Any]:
    return {
        "id": uuid.UUID(room_id),
        "name": name,
        "type": "living_room" if "living" in name.lower() else "bedroom",
        "room_type": "living_room" if "living" in name.lower() else "bedroom",
        "x": x,
        "y": y,
        "width_m": 4.0,
        "length_m": 5.0,
        "area_m2": 20.0,
    }


def _floor(floor_number: int) -> DXFFloorInput:
    floor_uuid = uuid.UUID(f"20000000-0000-0000-0000-00000000010{floor_number}")
    return DXFFloorInput(
        floor_id=floor_uuid,
        floor_number=floor_number,
        level_z_mm=(floor_number - 1) * 3000.0,
        footprint=[(0.0, 0.0), (9000.0, 0.0), (9000.0, 8000.0), (0.0, 8000.0)],
        rooms=[
            _room(
                f"20000000-0000-0000-0000-000000000{floor_number}01",
                f"Living F{floor_number}",
                0.0,
                0.0,
            ),
            _room(
                f"20000000-0000-0000-0000-000000000{floor_number}02",
                f"Bedroom F{floor_number}",
                4.2,
                0.0,
            ),
        ],
        wall_segments=[],
        openings=[],
    )


def _generator_input(
    *,
    mode: str = "mode_1",
    source_status: str = "verified",
    floors: list[DXFFloorInput] | None = None,
) -> GeneratorInput:
    floor_items = floors if floors is not None else [_floor(1), _floor(2), _floor(3)]
    return GeneratorInput(
        project_id=PROJECT_ID,
        project_name="One House Contract",
        project_code="ONE-HOUSE",
        design_run_id=DESIGN_RUN_ID,
        spec_version=3,
        spec_id=SPEC_ID,
        export_id=EXPORT_ID,
        spec_json={
            "version": 3,
            "lod_level": 300,
            "dxf_composition_mode": mode,
            "site": {"front_orientation": "east"},
        },
        dxf_composition=DXFCompositionInput(
            building_id=BUILDING_ID,
            profile="detached_house",
            floor_count=len(floor_items),
            stair_shaft=None,
            riser_zones=[],
            source_status=source_status,
            floors=floor_items,
        ),
    )


def _read_dxf(dxf_bytes: bytes) -> Any:
    return ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))


def _xdata_text(entity: Any) -> str:
    try:
        return " ".join(str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD))
    except Exception:
        return ""


def _floor_anchor_points(doc: Any) -> list[Any]:
    return [
        entity
        for entity in doc.modelspace()
        if entity.dxftype() == "POINT" and "floor:" in _xdata_text(entity)
    ]


def _assert_common_dxf_contract(doc: Any) -> None:
    assert doc.dxfversion == "AC1024"
    assert doc.header.get("$INSUNITS") == 4
    assert APPID_SCAFFOLD in {appid.dxf.name for appid in doc.appids}
    room_boundaries = list(doc.modelspace().query('LWPOLYLINE[layer=="A-ROOM"]'))
    assert room_boundaries, "Expected canonical A-ROOM boundary polygons"
    assert all(entity.closed and len(entity) >= 4 for entity in room_boundaries)
    assert not list(
        doc.modelspace().query('*[layer=="A-ROOM-AREA"]')
    ), "Legacy A-ROOM-AREA entities must not be emitted"


def test_contract_file_does_not_hide_current_claims_with_runtime_skip() -> None:
    """This ad hoc gate must expose regressions; future gaps belong in docs."""

    source = Path(__file__).read_text(encoding="utf-8")
    forbidden = "pytest." + "skip("
    assert forbidden not in source, (
        "Do not hide this DXF one-house contract with runtime skips. "
        "If Mode 1/2 is not implemented, keep the failing evidence visible "
        "or move the claim to a separate @future test file."
    )


@pytest.mark.asyncio
async def test_mode_1_one_house_three_floor_package_contract() -> None:
    """Mode 1 is the MVP: one house package, one composite DXF per floor."""
    result = await DXFGenerator().generate(_generator_input(mode="mode_1"))

    assert result.file_format == "zip"
    assert result.metadata["floor_count"] == 3

    with zipfile.ZipFile(io.BytesIO(result.content)) as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        expected_dxf = {"dxf/floor-1.dxf", "dxf/floor-2.dxf", "dxf/floor-3.dxf"}
        assert expected_dxf.issubset(names)

        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert manifest["project_id"] == str(PROJECT_ID)
        assert manifest["spec_id"] == str(SPEC_ID)
        assert manifest["design_run_id"] == str(DESIGN_RUN_ID)
        assert manifest["export_id"] == str(EXPORT_ID)
        assert manifest["building_id"] == str(BUILDING_ID)
        assert len(manifest["floors"]) == 3

        for item in manifest["floors"]:
            dxf_bytes = zf.read(item["dxf_file"])
            assert item["sha256"] == sha256(dxf_bytes).hexdigest()
            assert item["bytes"] == len(dxf_bytes)
            assert item["source_status"] == "verified"

            doc = _read_dxf(dxf_bytes)
            _assert_common_dxf_contract(doc)
            anchors = _floor_anchor_points(doc)
            assert len(anchors) == 1
            anchor_xdata = _xdata_text(anchors[0])
            assert f"floor:{item['floor_number']}" in anchor_xdata
            assert f"project_id:{PROJECT_ID}" in anchor_xdata
            assert f"spec_id:{SPEC_ID}" in anchor_xdata
            assert f"design_run_id:{DESIGN_RUN_ID}" in anchor_xdata
            assert f"export_id:{EXPORT_ID}" in anchor_xdata
            assert item["circulation"]["status"] == "incomplete"
            assert item["circulation"]["room_count"] == 2


@pytest.mark.asyncio
async def test_mode_2_combined_dxf_separates_three_floor_regions() -> None:
    """Mode 2 may exist, but it must not stack all floors at the same origin."""
    result = await DXFGenerator().generate(_generator_input(mode="mode_2"))

    assert result.file_format == "dxf"
    assert result.metadata["floor_count"] == 3

    doc = _read_dxf(result.content)
    _assert_common_dxf_contract(doc)
    anchors = _floor_anchor_points(doc)
    assert len(anchors) == 3

    anchor_xs = sorted(float(anchor.dxf.location.x) for anchor in anchors)
    assert anchor_xs[1] - anchor_xs[0] >= 5000.0
    assert anchor_xs[2] - anchor_xs[1] >= 5000.0


@pytest.mark.asyncio
async def test_db_verified_composition_does_not_emit_default_openings_without_source_openings() -> None:
    """DB-verified geometry must not invent door/window entities from no source data."""

    result = await DXFGenerator().generate(
        _generator_input(mode="mode_1", source_status="verified", floors=[_floor(1)])
    )

    assert result.file_format == "dxf"
    doc = _read_dxf(result.content)

    doors = list(doc.modelspace().query('INSERT[layer=="A-DOOR"]'))
    windows = list(doc.modelspace().query('INSERT[layer=="A-WIND"]'))
    legacy_windows = list(doc.modelspace().query('*[layer=="A-WINDOW"]'))
    assert not doors, "DB-verified DXF emitted door blocks even though source openings are empty"
    assert not windows, "DB-verified DXF emitted window blocks even though source openings are empty"
    assert not legacy_windows, "Legacy A-WINDOW layer must never be emitted"


@pytest.mark.asyncio
async def test_preview_room_list_fallback_is_labelled_needs_data_not_pass() -> None:
    """Row-packing fallback can generate preview output, but must stay non-acceptance grade."""

    floor_id = uuid.UUID("20000000-0000-0000-0000-000000000501")
    preview_input = GeneratorInput(
        project_id=PROJECT_ID,
        project_name="Preview Only House",
        project_code="PREVIEW-HOUSE",
        design_run_id=DESIGN_RUN_ID,
        spec_version=3,
        spec_id=SPEC_ID,
        export_id=EXPORT_ID,
        rooms=[
            {
                "id": uuid.UUID("20000000-0000-0000-0000-000000000601"),
                "name": "Preview Living",
                "type": "living_room",
                "room_type": "living_room",
                "width_m": 4.0,
                "length_m": 5.0,
                "area_m2": 20.0,
                "floor_id": floor_id,
                "floor_name": "Ground Floor",
                "floor_number": 1,
            }
        ],
        spec_json={"version": 3, "lod_level": 200, "dxf_composition_mode": "mode_1"},
    )

    result = await DXFGenerator().generate(preview_input)
    assert result.file_format == "dxf"
    assert result.metadata["floor_count"] == 1
    assert "audit_tag" in result.metadata
    assert result.metadata.get("source_status") not in {"verified", "db_verified", "pass", "construction_grade"}


@pytest.mark.asyncio
async def test_dxf_generation_rejects_missing_spec_or_export_lineage() -> None:
    missing_spec = _generator_input()
    missing_spec.spec_id = None
    with pytest.raises(ValueError, match="spec_id is required"):
        await DXFGenerator().generate(missing_spec)

    missing_export = _generator_input()
    missing_export.export_id = None
    with pytest.raises(ValueError, match="export_id is required"):
        await DXFGenerator().generate(missing_export)
