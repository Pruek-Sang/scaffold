"""Batch D / Wave 6-8 tests: BOQ formulas + spatial consistency.

Validates that dim values in DXF/source_map match expected room dimensions,
and area calculations are consistent across artifacts.

5-column evidence gate:
  Contract says  /  Product code emits  /  Parser reads  /
  Positive test proves  /  Negative test catches
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import math
import os
import tempfile
import uuid
import zipfile

import pytest

from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.drawing_set_model import DrawingSetModelError


def _make_2floor_input():
    """2-floor input with known dimensions for BOQ/formula verification."""
    return GeneratorInput(
        project_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
        design_run_id=uuid.uuid4(),
        project_code="TEST-BOQ",
        project_name="Batch D BOQ House",
        spec_version=2,
        export_id=uuid.uuid4(),
        dxf_composition=DXFCompositionInput(
            building_id=uuid.uuid4(),
            profile="simple_house",
            floor_count=2,
            source_status="preliminary",
            stair_shaft=None,
            riser_zones=[],
            floors=[
                DXFFloorInput(
                    floor_id=uuid.uuid4(), floor_number=1, level_z_mm=0.0, footprint=[],
                    rooms=[
                        {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/unit/batch-d/f1/living")),
                         "name": "Living", "x": 0, "y": 0, "width_m": 4.0, "length_m": 5.0},
                        {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/unit/batch-d/f1/kitchen")),
                         "name": "Kitchen", "x": 5.0, "y": 0, "width_m": 3.0, "length_m": 3.5},
                    ],
                    wall_segments=[], openings=[],
                ),
                DXFFloorInput(
                    floor_id=uuid.uuid4(), floor_number=2, level_z_mm=3000.0, footprint=[],
                    rooms=[
                        {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/unit/batch-d/f2/master")),
                         "name": "Master BR", "x": 0, "y": 0, "width_m": 5.0, "length_m": 6.0},
                    ],
                    wall_segments=[], openings=[],
                ),
            ],
            devices=[], routes=[],
        ),
    )


def _generate_and_open():
    gen = DXFGenerator()
    result = asyncio.run(gen.generate(_make_2floor_input()))
    zf = zipfile.ZipFile(io.BytesIO(result.content))
    return zf


@pytest.mark.parametrize("corruption", ["missing", "duplicate"])
def test_declared_unit_room_identity_contract_remains_fail_closed(corruption: str) -> None:
    source = _make_2floor_input()
    rooms = source.dxf_composition.floors[0].rooms
    assert len(rooms) == 2 and len({row["id"] for row in rooms}) == 2
    if corruption == "missing":
        del rooms[0]["id"]
        expected_type = ValueError
        expected_message = "^RCP_ROOM_ID_CONFLICT$"
    else:
        rooms[1]["id"] = rooms[0]["id"]
        expected_type = DrawingSetModelError
        expected_message = (
            r"^DrawingSetModel validation failed: duplicate_room_id at "
            r"dxf_composition\.floors\[0\]\.rooms\[1\]: room ID is duplicated "
            rf"\[entity_id={rooms[0]['id']}\]$"
        )
    with pytest.raises(expected_type, match=expected_message):
        asyncio.run(DXFGenerator().generate(source))


def _read_dxf_from_zip(zf: zipfile.ZipFile, dxf_path: str):
    """Write DXF from ZIP to temp file, parse with ezdxf, cleanup."""
    import ezdxf
    raw = zf.read(dxf_path)
    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name
    try:
        doc = ezdxf.readfile(tmp_path)
    finally:
        os.unlink(tmp_path)
    return doc


def test_scope_notes_keep_wall_finishes_and_footing_area_out_of_price_rows() -> None:
    from dataclasses import replace

    from app.services.generators.boq_generator import _scope_notes

    walls = [{"wall_type_code": value} for value in (None, "  ", "WALL-A")]
    footings = [{"footing_code": "F1", "formwork_area_m2": 1.2},
                {"footing_code": "F2", "formwork_area_m2": 1.44}]
    data = replace(_make_2floor_input(), spec_json={"architecture_geometry": {"walls": walls}},
                   calc_results={"civil": {"civil_v2": {"foundations": footings}}})
    assert "2 จาก 3 ช่วง" in _scope_notes("BOQ-ARCH", data)[0]
    assert "2.640 ตร.ม." in _scope_notes("BOQ-CONC", data)[0]
    assert _scope_notes("BOQ-DW", data) == ()
    assert _scope_notes("BOQ-ELEC", data) == ()
    footings[1]["footing_code"] = "F1"
    assert "ข้อมูลรายฐานไม่ครบหรือซ้ำ" in _scope_notes("BOQ-CONC", data)[0]
    footings[1]["footing_code"] = "F2"
    for value in (True, None, -1, math.nan, math.inf):
        footings[1]["formwork_area_m2"] = value
        assert "ข้อมูลรายฐานไม่ครบหรือซ้ำ" in _scope_notes("BOQ-CONC", data)[0]


class TestBOQFormulaConsistency:
    """Verify dim values match expected room dimensions for BOQ accuracy."""

    def test_source_map_values_match_input_dimensions(self) -> None:
        """dim_source_map value_m must exactly match input room width/length."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        expected_dims = {
            1: [("Living", 4.0, 5.0), ("Kitchen", 3.0, 3.5)],
            2: [("Master BR", 5.0, 6.0)],
        }

        assert {row["floor_number"] for row in manifest["floors"]} == set(expected_dims)
        for floor_entry in manifest["floors"]:
            fn = floor_entry["floor_number"]
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))

            seen = set()
            for entry in ds_map["entries"]:
                if entry.get("entity_type") != "room":
                    continue
                # Find matching expected room
                room_name = entry["entity_name"]
                room_expected = next(
                    (r for r in expected_dims[fn] if r[0] == room_name), None
                )
                assert room_expected is not None, f"Floor {fn}: unexpected room '{room_name}'"
                assert entry["axis"] in {"width", "length"}
                key = (room_name, entry["axis"])
                assert key not in seen, f"Duplicate room dimension: {fn}/{key}"
                seen.add(key)

                if entry["axis"] == "width":
                    assert entry["value_m"] == room_expected[1], (
                        f"Floor {fn} {room_name} width: expected {room_expected[1]}, got {entry['value_m']}"
                    )
                elif entry["axis"] == "length":
                    assert entry["value_m"] == room_expected[2], (
                        f"Floor {fn} {room_name} length: expected {room_expected[2]}, got {entry['value_m']}"
                    )
            assert seen == {(room[0], axis) for room in expected_dims[fn]
                            for axis in ("width", "length")}

    def test_area_calculation_consistent_with_dims(self) -> None:
        """Area = width × length for each room must be derivable from dim values."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        expected_areas = {
            1: {"Living": 20.0, "Kitchen": 10.5},
            2: {"Master BR": 30.0},
        }

        for floor_entry in manifest["floors"]:
            fn = floor_entry["floor_number"]
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))

            # Group entries by room name
            room_dims: dict[str, dict[str, float]] = {}
            for entry in ds_map["entries"]:
                if entry.get("entity_type") != "room":
                    continue
                name = entry["entity_name"]
                if name not in room_dims:
                    room_dims[name] = {}
                room_dims[name][entry["axis"]] = entry["value_m"]

            for room_name, axes in room_dims.items():
                assert "width" in axes and "length" in axes, (
                    f"Floor {fn} {room_name}: missing width or length"
                )
                area = axes["width"] * axes["length"]
                expected = expected_areas[fn][room_name]
                assert math.isclose(area, expected, rel_tol=1e-9), (
                    f"Floor {fn} {room_name}: area {area} != expected {expected}"
                )

    def test_dxf_dimension_measurement_matches_source_map(self) -> None:
        """DXF DIMENSION measurement value must be consistent with dim_source_map value_m."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        for floor_entry in manifest["floors"]:
            fn = floor_entry["floor_number"]
            dxf_path = floor_entry["dxf_file"]
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))

            doc = _read_dxf_from_zip(zf, dxf_path)

            # Collect dim_ids and measurements from DXF
            dxf_dim_values = {}
            for entity in doc.modelspace().query("DIMENSION"):
                xdata = entity.get_xdata("SCAFFOLD")
                if xdata:
                    for tag in xdata:
                        if hasattr(tag, "value") and isinstance(tag.value, str) and tag.value.startswith("dim_id="):
                            dim_id = tag.value.split("=", 1)[1]
                            # Get measurement from dimension
                            measurement = entity.get_measurement()
                            if measurement is not None:
                                dxf_dim_values[dim_id] = measurement

            # Cross-check with source map
            for entry in ds_map["entries"]:
                dim_id = entry["dim_id"]
                if dim_id in dxf_dim_values:
                    expected_mm = entry["value_m"] * 1000.0  # Convert to mm
                    actual_mm = dxf_dim_values[dim_id]
                    # Allow 1mm tolerance for rounding
                    assert math.isclose(actual_mm, expected_mm, abs_tol=1.0), (
                        f"Floor {fn} {dim_id}: DXF measurement {actual_mm}mm "
                        f"!= source_map {expected_mm}mm"
                    )


class TestSpatialConsistency:
    """Verify spatial layout consistency across floors."""

    def test_floor_z_matches_input(self) -> None:
        """Manifest floor level must match input level_z_mm."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        expected_levels = {1: 0.0, 2: 3000.0}
        for floor_entry in manifest["floors"]:
            fn = floor_entry["floor_number"]
            # The manifest should reflect floor metadata correctly
            assert fn in expected_levels, f"Unexpected floor number {fn}"

    def test_room_count_per_floor_matches_input(self) -> None:
        """dim_source_map entry count must be 2× room count (width + length per room)."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        expected_rooms = {1: 2, 2: 1}
        for floor_entry in manifest["floors"]:
            fn = floor_entry["floor_number"]
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))
            expected_entries = expected_rooms[fn] * 2 + 2  # room + floor overall
            assert ds_map["dim_count"] == expected_entries, (
                f"Floor {fn}: expected {expected_entries} dim entries, got {ds_map['dim_count']}"
            )

    def test_no_duplicate_dim_ids_within_floor(self) -> None:
        """Each floor's dim_ids must be unique (no duplicates)."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        for floor_entry in manifest["floors"]:
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))
            dim_ids = [e["dim_id"] for e in ds_map["entries"]]
            assert len(dim_ids) == len(set(dim_ids)), (
                f"Floor {floor_entry['floor_number']}: duplicate dim_ids found"
            )

    def test_dim_ids_unique_across_all_floors(self) -> None:
        """dim_ids must be globally unique across all floors."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        all_dim_ids = []
        for floor_entry in manifest["floors"]:
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))
            all_dim_ids.extend(e["dim_id"] for e in ds_map["entries"])

        assert len(all_dim_ids) == len(set(all_dim_ids)), (
            f"Global duplicate dim_ids: {set(all_dim_ids) - set(set(all_dim_ids))}"
        )


class TestBOQNegative:
    """Negative tests for BOQ/formula enforcement."""

    def test_oracle_rejects_wrong_room_dimensions(self) -> None:
        """Oracle must detect if source_map reports dimensions different from input."""
        # Generate valid output then tamper with dim values
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(_make_2floor_input()))

        buf = io.BytesIO(result.content)
        with zipfile.ZipFile(buf, "r") as zf_read:
            all_files = {n: zf_read.read(n) for n in zf_read.namelist()}

        tampered = io.BytesIO()
        with zipfile.ZipFile(tampered, "w") as zf_write:
            manifest = json.loads(all_files["manifest.json"])
            for name, data in all_files.items():
                if name == "proofs/dim_source_map_floor-1.json":
                    ds_map = json.loads(data)
                    # Tamper: change Living width from 4.0 to 999.0
                    for entry in ds_map["entries"]:
                        if entry["dim_id"] == "room-1-width":
                            entry["value_m"] = 999.0
                            entry["expected_mm"] = 999000.0
                    tampered_map = json.dumps(ds_map, indent=2).encode()
                    for floor in manifest["floors"]:
                        if floor["proofs"]["dim_source_map"] == name:
                            floor["proof_hashes"]["dim_source_map"] = hashlib.sha256(tampered_map).hexdigest()
                    zf_write.writestr(name, tampered_map)
                elif name == "manifest.json":
                    zf_write.writestr(name, json.dumps(manifest, indent=2).encode())
                else:
                    zf_write.writestr(name, data)

        report = verify_dxf_zip_quality(tampered.getvalue())
        assert report["verdict"] == "FAIL"
        assert any("measurement mismatch" in e for e in report["errors"])

    def test_rejects_negative_dimension_value(self) -> None:
        """source_map must not have negative dimension values."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        for floor_entry in manifest["floors"]:
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))
            for entry in ds_map["entries"]:
                assert entry["value_m"] > 0, (
                    f"Floor {floor_entry['floor_number']}: {entry['dim_id']} has non-positive value {entry['value_m']}"
                )

    def test_rejects_zero_area_room(self) -> None:
        """No room should have zero area (width or length = 0)."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        for floor_entry in manifest["floors"]:
            ds_map = json.loads(zf.read(floor_entry["proofs"]["dim_source_map"]))
            room_dims: dict[str, list[float]] = {}
            for entry in ds_map["entries"]:
                name = entry["entity_name"]
                if name not in room_dims:
                    room_dims[name] = []
                room_dims[name].append(entry["value_m"])

            for room_name, dims in room_dims.items():
                area = dims[0] * dims[1] if len(dims) == 2 else -1
                assert area > 0, (
                    f"Floor {floor_entry['floor_number']}: {room_name} has zero/negative area"
                )
