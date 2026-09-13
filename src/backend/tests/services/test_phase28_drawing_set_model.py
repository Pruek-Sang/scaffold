"""Phase 28 drawing-set handoff and renderer-gate tests."""

from __future__ import annotations

import io
import hashlib
import json
import uuid
import zipfile

import pytest

from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFixtureInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    build_drawing_set_model,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.dxf_generator import DXFGenerator


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure drawing-model tests independent from DB role seeding."""


def _room(
    room_id: uuid.UUID,
    *,
    name: str = "Living",
    x_mm: float = 0.0,
    width_mm: float = 4_000.0,
) -> dict[str, object]:
    return {
        "id": room_id,
        "name": name,
        "room_type": "living_room",
        "boundary_vertices": [
            (x_mm, 0.0),
            (x_mm + width_mm, 0.0),
            (x_mm + width_mm, 5_000.0),
            (x_mm, 5_000.0),
        ],
        "area_m2": width_mm * 5_000.0 / 1_000_000.0,
        "source_status": "preliminary",
        "source_ref": {
            "source_table": "bim.room_boundary_vertices",
            "source_id": str(room_id),
        },
    }


def _input(
    *,
    floor_numbers: tuple[int, ...] = (1,),
    rooms: list[dict[str, object]] | None = None,
    fixtures: list[DXFFixtureInput] | None = None,
) -> GeneratorInput:
    project_id = uuid.UUID("10000000-0000-0000-0000-000000000001")
    spec_id = uuid.UUID("20000000-0000-0000-0000-000000000001")
    run_id = uuid.UUID("30000000-0000-0000-0000-000000000001")
    export_id = uuid.UUID("40000000-0000-0000-0000-000000000001")
    source_rooms = rooms or [
        _room(uuid.UUID("50000000-0000-0000-0000-000000000001"))
    ]
    floors = [
        DXFFloorInput(
            floor_id=uuid.UUID(f"60000000-0000-0000-0000-{number:012d}"),
            floor_number=number,
            level_z_mm=float((number - 1) * 3_000),
            footprint=[(-500.0, -500.0), (9_000.0, -500.0), (9_000.0, 6_000.0), (-500.0, 6_000.0)],
            rooms=list(source_rooms),
            wall_segments=[],
            openings=[],
        )
        for number in floor_numbers
    ]
    return GeneratorInput(
        project_id=project_id,
        project_name="Phase 28 Drawing House",
        project_code="P28-DRAWING",
        spec_id=spec_id,
        design_run_id=run_id,
        export_id=export_id,
        spec_version=1,
        dxf_composition=DXFCompositionInput(
            building_id=project_id,
            profile="phase28-drawing-set-test",
            floor_count=len(floors),
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=floors,
            fixtures=list(fixtures or []),
        ),
    )


def test_model_hash_is_stable_for_equivalent_entity_order() -> None:
    room_a = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000001"),
        name="Living",
    )
    room_b = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000002"),
        name="Kitchen",
        x_mm=4_000.0,
    )
    first = build_drawing_set_model(_input(rooms=[room_a, room_b]))
    second = build_drawing_set_model(_input(rooms=[room_b, room_a]))

    assert first.model_hash == second.model_hash
    assert first.validation.status == "PASS"
    assert first.source_map["entry_count"] == 3


def test_geometry_change_changes_semantic_hash() -> None:
    baseline = build_drawing_set_model(_input())
    changed_room = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000001"),
        width_mm=4_500.0,
    )
    changed = build_drawing_set_model(_input(rooms=[changed_room]))

    assert baseline.model_hash != changed.model_hash


def test_run_lineage_change_does_not_change_drawing_semantic_hash() -> None:
    baseline_input = _input()
    rerun_input = _input()
    rerun_input.design_run_id = uuid.UUID("30000000-0000-0000-0000-000000000099")
    rerun_input.export_id = uuid.UUID("40000000-0000-0000-0000-000000000099")

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert baseline.lineage != rerun.lineage
    assert baseline.model_hash == rerun.model_hash


def test_device_persistence_id_does_not_change_drawing_semantic_hash() -> None:
    baseline_input = _input()
    rerun_input = _input()
    assert baseline_input.dxf_composition is not None
    assert rerun_input.dxf_composition is not None
    baseline_input.dxf_composition.devices = [
        DXFDeviceInput(
            id=uuid.UUID("a0000000-0000-0000-0000-000000000001"),
            device_type="air_conditioner",
            mounting="wall",
            x_mm=1_000.0,
            y_mm=2_000.0,
            circuit_id="C-01",
            load_va=1_800.0,
            source_ref={"source_id": "db-row-a", "source_table": "bim.devices"},
        )
    ]
    rerun_input.dxf_composition.devices = [
        DXFDeviceInput(
            id=uuid.UUID("a0000000-0000-0000-0000-000000000099"),
            device_type="air_conditioner",
            mounting="wall",
            x_mm=1_000.0,
            y_mm=2_000.0,
            circuit_id="C-01",
            load_va=1_800.0,
            source_ref={"source_id": "db-row-b", "source_table": "bim.devices"},
        )
    ]

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert baseline.composition["devices"][0]["id"] != (
        rerun.composition["devices"][0]["id"]
    )
    assert baseline.model_hash == rerun.model_hash

    rerun_input.dxf_composition.devices[0].load_va = 2_400.0
    assert build_drawing_set_model(rerun_input).model_hash != baseline.model_hash


def test_repeated_circuit_devices_sort_by_semantic_placement_not_uuid() -> None:
    baseline_input = _input()
    rerun_input = _input()
    assert baseline_input.dxf_composition is not None
    assert rerun_input.dxf_composition is not None

    def device(device_id: str, room_id: str, x_mm: float) -> DXFDeviceInput:
        return DXFDeviceInput(
            id=uuid.UUID(device_id),
            device_type="lighting_outlet",
            mounting="ceiling",
            x_mm=x_mm,
            y_mm=2_000.0,
            circuit_id="C-01",
            room_id=room_id,
            load_va=100.0,
            source_ref={
                "source_id": device_id,
                "source_table": "bim.devices",
                "room_id": room_id,
            },
        )

    baseline_input.dxf_composition.devices = [
        device("a0000000-0000-0000-0000-000000000001", "ROOM-A", 1_000.0),
        device("a0000000-0000-0000-0000-000000000002", "ROOM-B", 3_000.0),
    ]
    rerun_input.dxf_composition.devices = [
        device("a0000000-0000-0000-0000-000000000099", "ROOM-B", 3_000.0),
        device("a0000000-0000-0000-0000-000000000098", "ROOM-A", 1_000.0),
    ]

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert [row["room_id"] for row in baseline.composition["devices"]] == [
        "ROOM-A",
        "ROOM-B",
    ]
    assert [row["room_id"] for row in rerun.composition["devices"]] == [
        "ROOM-A",
        "ROOM-B",
    ]
    assert baseline.model_hash == rerun.model_hash


def test_fixture_row_ids_do_not_change_drawing_semantic_hash() -> None:
    baseline_input = _input()
    rerun_input = _input()
    assert baseline_input.dxf_composition is not None
    assert rerun_input.dxf_composition is not None

    baseline_input.dxf_composition.fixtures = [
        DXFFixtureInput(
            id=uuid.UUID("b0000000-0000-0000-0000-000000000001"),
            fixture_id="SAN-FX-01",
            fixture_type="toilet",
            x_mm=1_000.0,
            y_mm=1_500.0,
            plumbing_fixture_id="fixture-row-a",
            source_ref={"source_id": "placement-row-a"},
        )
    ]
    rerun_input.dxf_composition.fixtures = [
        DXFFixtureInput(
            id=uuid.UUID("b0000000-0000-0000-0000-000000000099"),
            fixture_id="SAN-FX-01",
            fixture_type="toilet",
            x_mm=1_000.0,
            y_mm=1_500.0,
            plumbing_fixture_id="fixture-row-b",
            source_ref={"source_id": "placement-row-b"},
        )
    ]

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert baseline.composition["fixtures"][0]["plumbing_fixture_id"] != (
        rerun.composition["fixtures"][0]["plumbing_fixture_id"]
    )
    assert baseline.model_hash == rerun.model_hash


def test_non_contiguous_floors_fail_before_rendering() -> None:
    with pytest.raises(DrawingSetModelError, match="non_contiguous_floors"):
        build_drawing_set_model(_input(floor_numbers=(1, 3)))


def test_room_outside_floor_footprint_fails() -> None:
    outside = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000001"),
        x_mm=8_500.0,
        width_mm=2_000.0,
    )
    with pytest.raises(
        DrawingSetModelError,
        match="room_outside_floor_footprint",
    ):
        build_drawing_set_model(_input(rooms=[outside]))


def test_opening_that_exceeds_host_wall_fails() -> None:
    input_data = _input()
    assert input_data.dxf_composition is not None
    room_id = input_data.dxf_composition.floors[0].rooms[0]["id"]
    wall_id = uuid.UUID("70000000-0000-0000-0000-000000000001")
    input_data.dxf_composition.floors[0].wall_segments = [
        {
            "id": wall_id,
            "room_id": room_id,
            "start_x_mm": 0.0,
            "start_y_mm": 0.0,
            "end_x_mm": 4_000.0,
            "end_y_mm": 0.0,
            "thickness_mm": 150.0,
            "height_mm": 2_800.0,
            "source_status": "preliminary",
        }
    ]
    input_data.dxf_composition.floors[0].openings = [
        {
            "id": uuid.UUID("80000000-0000-0000-0000-000000000001"),
            "room_id": room_id,
            "host_wall_segment_id": wall_id,
            "opening_type": "door",
            "width_mm": 1_000.0,
            "height_mm": 2_100.0,
            "position_along_wall_mm": 3_500.0,
            "source_status": "preliminary",
        }
    ]

    with pytest.raises(DrawingSetModelError, match="opening_exceeds_host_wall"):
        build_drawing_set_model(input_data)


def test_preliminary_orphan_fixture_is_visible_warning_not_fake_verified() -> None:
    fixture = DXFFixtureInput(
        id=uuid.UUID("90000000-0000-0000-0000-000000000001"),
        fixture_type="toilet",
        x_mm=1_000.0,
        y_mm=1_000.0,
        floor_number=1,
        room_id="missing-room",
        source_status="preliminary",
    )
    model = build_drawing_set_model(_input(fixtures=[fixture]))

    assert model.validation.status == "PASS_WITH_WARNINGS"
    assert "orphan_fixture" in {issue.code for issue in model.validation.warnings}
    assert model.source_status == "derived_preliminary"


def test_verified_orphan_fixture_fails_closed() -> None:
    fixture = DXFFixtureInput(
        id=uuid.UUID("90000000-0000-0000-0000-000000000001"),
        fixture_type="toilet",
        x_mm=1_000.0,
        y_mm=1_000.0,
        floor_number=1,
        room_id="missing-room",
        source_status="engineer_verified",
    )
    with pytest.raises(DrawingSetModelError, match="orphan_fixture"):
        build_drawing_set_model(_input(fixtures=[fixture]))


def test_fixture_coordinate_outside_referenced_room_fails_before_rendering() -> None:
    room_id = uuid.UUID("50000000-0000-0000-0000-000000000001")
    fixture = DXFFixtureInput(
        id=uuid.UUID("90000000-0000-0000-0000-000000000001"),
        fixture_id="SAN-FX-01",
        fixture_type="toilet",
        x_mm=6_000.0,
        y_mm=1_000.0,
        floor_number=1,
        room_id=str(room_id),
        source_status="derived_preliminary",
    )

    with pytest.raises(DrawingSetModelError, match="fixture_outside_room"):
        build_drawing_set_model(_input(rooms=[_room(room_id)], fixtures=[fixture]))


@pytest.mark.asyncio
async def test_dxf_package_contains_hashed_drawing_set_proofs() -> None:
    result = await DXFGenerator().generate(_input())

    with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        drawing_set = manifest["drawing_set"]
        model = json.loads(bundle.read(drawing_set["proofs"]["model"]))
        validation = json.loads(bundle.read(drawing_set["proofs"]["validation"]))
        source_map = json.loads(bundle.read(drawing_set["proofs"]["source_map"]))

    assert drawing_set["model_hash"] == model["model_hash"]
    assert validation["status"] == "PASS"
    assert source_map["entry_count"] == len(source_map["entries"])
    assert result.metadata["drawing_set_model_hash"] == model["model_hash"]

    verdict = verify_dxf_zip_quality(result.content)
    drawing_checks = [
        check
        for check in verdict["checks"]
        if str(check.get("check", "")).startswith("drawing_set_")
    ]
    assert drawing_checks
    assert all(check["pass"] for check in drawing_checks)


@pytest.mark.asyncio
async def test_cad_oracle_rejects_semantically_tampered_drawing_model() -> None:
    generated = await DXFGenerator().generate(_input())
    with zipfile.ZipFile(io.BytesIO(generated.content)) as source:
        files = {name: source.read(name) for name in source.namelist()}

    manifest = json.loads(files["manifest.json"])
    model_path = manifest["drawing_set"]["proofs"]["model"]
    model = json.loads(files[model_path])
    model["composition"]["floors"][0]["rooms"][0]["area_m2"] = 999.0
    files[model_path] = json.dumps(
        model,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")

    # Updating the outer file hash is not enough: the independent semantic
    # hash must still expose geometry tampering.
    manifest["drawing_set"]["proof_hashes"]["model"] = hashlib.sha256(
        files[model_path]
    ).hexdigest()
    files["manifest.json"] = json.dumps(
        manifest,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")

    tampered = io.BytesIO()
    with zipfile.ZipFile(tampered, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, payload in files.items():
            bundle.writestr(name, payload)

    verdict = verify_dxf_zip_quality(tampered.getvalue())
    assert verdict["verdict"] == "FAIL"
    assert "Drawing set semantic model hash mismatch" in verdict["errors"]
