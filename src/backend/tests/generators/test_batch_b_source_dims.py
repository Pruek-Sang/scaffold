"""Batch B / Wave 2-3 tests: source-linked dimensions + cad_quality oracle.

5-column evidence gate per item:
  Contract says  /  Product code emits  /  Parser reads  /
  Positive test proves  /  Negative test catches
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

import asyncio
from typing import Any, Callable

from app.services.calculators.roof_geometry import solve_rectangular_roof
from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFixtureInput,
    DXFFloorInput,
    DXFRoofInput,
    GeneratorInput,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.floor_plan_pdf_generator import (
    FloorPlanPDFGenerator,
)
from tests.helpers.declared_trace_sources import (
    declared_placement_hash, declared_room_walls, declared_trace_id, real_trace_export,
)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _make_input(source_status: str = "preliminary") -> GeneratorInput:
    """Small declared UNIT source; not a persisted engineering/live project."""
    floor_one_light_id = declared_trace_id("batch-b", "light:1")
    floor_two_light_id = declared_trace_id("batch-b", "light:2")
    first_room_id = str(declared_trace_id("batch-b", "room:1:bathroom"))
    upper_room_id = str(declared_trace_id("batch-b", "room:2:master"))
    data = GeneratorInput(
        project_id=declared_trace_id("batch-b", "project"),
        spec_id=declared_trace_id("batch-b", "spec"),
        design_run_id=declared_trace_id("batch-b", "run"),
        project_code="TEST-BATCH-B",
        project_name="Batch B Test House",
        spec_version=2,
        export_id=declared_trace_id("batch-b", "export"),
        dxf_composition=DXFCompositionInput(
            building_id=declared_trace_id("batch-b", "building"),
            profile="simple_house",
            floor_count=2,
            source_status=source_status,
            stair_shaft=None,
            riser_zones=[],
            floors=[
                DXFFloorInput(
                    floor_id=declared_trace_id("batch-b", "floor:1"),
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {"id": first_room_id, "name": "Bathroom", "room_type": "bathroom",
                         "x": 0, "y": 0, "width_m": 4.0, "length_m": 5.0},
                        {"id": str(declared_trace_id("batch-b", "room:1:bedroom")),
                         "name": "Bedroom", "room_type": "bedroom", "x": 5.0, "y": 0, "width_m": 3.5, "length_m": 4.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
                DXFFloorInput(
                    floor_id=declared_trace_id("batch-b", "floor:2"),
                    floor_number=2,
                    level_z_mm=3000.0,
                    footprint=[],
                    rooms=[
                        {"id": upper_room_id, "name": "Master", "room_type": "bedroom",
                         "x": 0, "y": 0, "width_m": 5.0, "length_m": 6.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
            ],
            devices=[
                DXFDeviceInput(
                    id=floor_one_light_id,
                    device_type="ceiling_light",
                    mounting="ceiling",
                    x_mm=2000.0,
                    y_mm=2500.0,
                    floor_number=1,
                    label="LT-F1-01",
                    circuit_id="LGT-F1-01",
                    phase="A",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": str(floor_one_light_id),
                    },
                ),
                DXFDeviceInput(
                    id=declared_trace_id("batch-b", "switch:1"),
                    device_type="switch_1way",
                    mounting="wall",
                    x_mm=300.0,
                    y_mm=0.0,
                    floor_number=1,
                    label="SW-F1-01",
                    circuit_id="LGT-F1-01",
                    phase="A",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    mounting_height_mm=1200.0,
                    host_wall_segment_id="F1-WALL-ENTRY",
                    properties={"controlled_device_ids": [str(floor_one_light_id)]},
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": "SW-F1-01",
                    },
                ),
                DXFDeviceInput(
                    id=floor_two_light_id,
                    device_type="ceiling_light",
                    mounting="ceiling",
                    x_mm=2500.0,
                    y_mm=3000.0,
                    floor_number=2,
                    label="LT-F2-01",
                    circuit_id="LGT-F2-01",
                    phase="B",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": str(floor_two_light_id),
                    },
                ),
                DXFDeviceInput(
                    id=declared_trace_id("batch-b", "switch:2"),
                    device_type="switch_1way",
                    mounting="wall",
                    x_mm=300.0,
                    y_mm=0.0,
                    floor_number=2,
                    label="SW-F2-01",
                    circuit_id="LGT-F2-01",
                    phase="B",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    mounting_height_mm=1200.0,
                    host_wall_segment_id="F2-WALL-ENTRY",
                    properties={"controlled_device_ids": [str(floor_two_light_id)]},
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": "SW-F2-01",
                    },
                ),
            ],
            fixtures=[
                DXFFixtureInput(
                    id=declared_trace_id("batch-b", "fixture:wc"),
                    fixture_type="toilet",
                    x_mm=1200.0,
                    y_mm=1200.0,
                    floor_number=1,
                    room_id=first_room_id,
                    drain_size_mm=100.0,
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.plumbing_fixture_placements",
                        "source_id": str(declared_trace_id("batch-b", "fixture:wc")),
                        "display_id": "L01-WC-01",
                    },
                )
            ],
            routes=[],
        ),
    )
    composition = data.dxf_composition
    assert composition is not None
    roof_id = str(declared_trace_id("batch-b", "roof"))
    solved_roof = solve_rectangular_roof(
        footprint_mm=[(-75., -75.), (8575., -75.), (8575., 6075.), (-75., 6075.)],
        roof_type="gable_roof", slope_deg=30., eave_elevation_mm=6000., overhang_mm=0.,
    )
    composition.roof = DXFRoofInput(planes=[{
        "id": roof_id, "label": "DECLARED UNIT ROOF", "roof_type_code": "gable_roof",
        "slope_deg": 30., "slope_direction_deg": 90., "overhang_mm": 0.,
        "material": "concrete_tile", "eave_elevation_mm": solved_roof["eave_elevation_mm"],
        "ridge_elevation_mm": solved_roof["ridge_elevation_mm"],
        "vertices": [point[:2] for point in solved_roof["boundary_mm"]],
        "properties": {"solved_geometry": solved_roof, "gaps": solved_roof["gaps"]},
        "source_status": "preliminary",
        "source_ref": {"source_table": "declared_unit_roof", "source_id": roof_id},
    }])
    for floor in composition.floors:
        floor.wall_segments = [wall for room in floor.rooms
                               for wall in declared_room_walls("batch-b", room, height_mm=3000.)]
        # These independent UNIT room volumes have no shared walls.
        for wall in floor.wall_segments:
            wall["is_exterior"] = True
        for room in floor.rooms:
            room["ceiling_finish"] = {
                "schema": "scaffold.ceiling_finish/1",
                "finish_id": str(declared_trace_id("batch-b", f"finish:{room['id']}")),
                "room_id": room["id"], "floor_id": str(floor.floor_id),
                "height_above_floor_mm": 2700., "material_ref": "DECLARED-UNIT-GYPSUM",
                "pattern": {"kind": "plain"}, "source_status": "explicit_design_input",
                "source_ref": {"source_id": str(data.spec_id), "source_path": "architecture.ceiling_finishes"},
            }
        room_id = first_room_id if floor.floor_number == 1 else upper_room_id
        host = next(wall for wall in floor.wall_segments if wall["room_id"] == room_id)
        for device in composition.devices:
            if device.floor_number == floor.floor_number:
                device.room_id = room_id
                device.source_ref["source_id"] = str(device.id)
                if device.mounting == "wall":
                    device.host_wall_segment_id = host["id"]
    from copy import deepcopy

    data.spec_json["architecture"] = {"ceiling_finishes": deepcopy([
        room["ceiling_finish"] for floor in composition.floors for room in floor.rooms])}
    source_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = source_hash
    return data


def _generate_zip(input_data: GeneratorInput) -> bytes:
    """Generate DXF ZIP and return bytes."""
    return real_trace_export(input_data)


def _load_manifest(zip_bytes: bytes) -> dict:
    """Extract and parse manifest.json from ZIP."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        return json.loads(zf.read("manifest.json"))


def _mutate_first_floor_dxf(
    zip_bytes: bytes,
    mutator: Callable[[Any], None],
) -> bytes:
    """Rewrite one DXF inside a package while preserving manifest hash integrity."""
    import ezdxf

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as source:
        files = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(files["manifest.json"])
    floor = manifest["floors"][0]
    dxf_path = floor["dxf_file"]
    document = ezdxf.read(io.StringIO(files[dxf_path].decode("utf-8")))
    mutator(document)
    output = io.StringIO()
    document.write(output)
    dxf_bytes = output.getvalue().encode("utf-8")
    files[dxf_path] = dxf_bytes
    floor["sha256"] = hashlib.sha256(dxf_bytes).hexdigest()
    files["manifest.json"] = json.dumps(
        manifest,
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")

    package = io.BytesIO()
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as target:
        for name, payload in files.items():
            target.writestr(name, payload)
    return package.getvalue()


# ── Positive tests ─────────────────────────────────────────────────────────────


class TestBatchBPositive:
    """Positive tests — prove product emits correct data."""

    def test_manifest_schema_v3(self) -> None:
        """Current manifest includes all v2 proofs plus final payload inventory."""
        from tests.helpers.cad_archive_readback import assert_complete_inventory

        zip_bytes = _generate_zip(_make_input())
        manifest = _load_manifest(zip_bytes)
        assert manifest["schema"] == "scaffold.dxf.manifest/3", (
            f"Expected schema v3, got {manifest['schema']}"
        )
        assert_complete_inventory(zip_bytes)

    def test_building_id_differs_from_design_run_id(self) -> None:
        """building_id MUST differ from design_run_id."""
        inp = _make_input()
        zip_bytes = _generate_zip(inp)
        manifest = _load_manifest(zip_bytes)
        assert manifest["building_id"] != manifest["design_run_id"], (
            f"building_id must differ from design_run_id — both are {manifest['building_id']}"
        )

    def test_source_status_is_preliminary_not_verified(self) -> None:
        """source_status must be 'preliminary' (not 'verified') without full proof chain."""
        zip_bytes = _generate_zip(_make_input(source_status="preliminary"))
        manifest = _load_manifest(zip_bytes)
        for floor in manifest["floors"]:
            assert floor["source_status"] != "verified", (
                f"Floor {floor['floor_number']}: source_status should not be 'verified' without dim_id+DIMSTYLE+proofs"
            )

    def test_dim_source_map_exists_per_floor(self) -> None:
        """Each floor must have a dim_source_map_floor-N.json in proofs/."""
        zip_bytes = _generate_zip(_make_input())
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = zf.namelist()
            manifest = json.loads(zf.read("manifest.json"))
            for floor in manifest["floors"]:
                path = floor["proofs"]["dim_source_map"]
                assert path in names, f"Missing {path} in ZIP. Files: {names}"

    def test_dim_source_map_has_entries(self) -> None:
        """dim_source_map must have >= 2 entries per floor (room width + length)."""
        zip_bytes = _generate_zip(_make_input())
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            data = json.loads(zf.read("proofs/dim_source_map_floor-1.json"))
            entries = data["entries"]
            assert len(entries) >= 4, (
                f"Expected >= 4 dim entries (2 rooms × 2 dims), got {len(entries)}"
            )
            # Each entry must have dim_id
            for entry in entries:
                assert "dim_id" in entry, f"Entry missing dim_id: {entry}"
                assert "expected_mm" in entry, f"Entry missing expected_mm: {entry}"
                assert "tolerance_mm" in entry, f"Entry missing tolerance_mm: {entry}"
                assert entry.get("source_status") in {"preliminary", "needs_data"}, (
                    f"Entry has dishonest source_status: {entry}"
                )

    def test_proof_hash_matches(self) -> None:
        """proof_hashes.dim_source_map must match SHA-256 of the actual file."""
        zip_bytes = _generate_zip(_make_input())
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            manifest = json.loads(zf.read("manifest.json"))
            for floor in manifest["floors"]:
                ds_path = floor["proofs"]["dim_source_map"]
                expected_hash = floor["proof_hashes"]["dim_source_map"]
                actual_hash = hashlib.sha256(zf.read(ds_path)).hexdigest()
                assert actual_hash == expected_hash, (
                    f"Floor {floor['floor_number']}: hash mismatch"
                )

    def test_source_status_by_discipline_present(self) -> None:
        """Each floor manifest must include source_status_by_discipline."""
        zip_bytes = _generate_zip(_make_input())
        manifest = _load_manifest(zip_bytes)
        for floor in manifest["floors"]:
            ssd = floor.get("source_status_by_discipline")
            assert ssd is not None, (
                f"Floor {floor['floor_number']}: missing source_status_by_discipline"
            )
            assert "architecture" in ssd, "Must include architecture discipline"

    def test_cad_quality_oracle_passes(self) -> None:
        """CAD quality oracle must return PASS for valid output."""
        input_data = _make_input()
        zip_bytes = _generate_zip(input_data)
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(input_data))
        result = verify_dxf_zip_quality(
            zip_bytes,
            floor_plan_pdf_bytes=pdf.content,
        )
        assert result["verdict"] == "PASS", (
            f"Oracle FAIL: {result['errors']}"
        )

    def test_cad_quality_oracle_requires_paired_pdf(self) -> None:
        """A locally valid DXF stays NEEDS_EVIDENCE without its paired PDF."""
        zip_bytes = _generate_zip(_make_input())
        result = verify_dxf_zip_quality(zip_bytes)
        assert result["local_verdict"] == "PASS"
        assert result["verdict"] == "NEEDS_EVIDENCE"


# ── Negative tests ─────────────────────────────────────────────────────────────


class TestBatchBNegative:
    """Negative tests — prove parser catches contract violations."""

    def test_oracle_rejects_missing_roof_profile_source(self) -> None:
        source = _make_input()
        assert source.dxf_composition is not None
        source.dxf_composition.roof = None
        raw = _generate_zip(source)
        result = verify_dxf_zip_quality(raw)
        assert result["verdict"] == "FAIL"
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            cards = json.loads(archive.read(manifest["sheet_scorecards"]["proof"]))
        elevations = [row for row in cards["scorecards"] if row["model_kind"] == "building_elevation"]
        assert len(elevations) == 4
        assert all("missing_required_geometry:roof_profile" in row["hard_failures"] for row in elevations)

    def test_oracle_rejects_missing_exterior_dimension_source(self) -> None:
        source = _make_input()
        assert source.dxf_composition is not None
        for floor in source.dxf_composition.floors:
            for wall in floor.wall_segments:
                wall.pop("is_exterior")
        source_hash = declared_placement_hash(source.dxf_composition)
        for device in source.dxf_composition.devices:
            device.source_ref["source_model_hash"] = source_hash
        result = verify_dxf_zip_quality(_generate_zip(source))
        assert result["verdict"] == "FAIL"
        assert any("CAD_DIMENSION_GRAPHICS: A-ARCH.dxf/A-401" in error for error in result["errors"])

    def test_oracle_catches_missing_proofs(self) -> None:
        """Oracle must FAIL if proofs/ is missing."""
        # Create a minimal ZIP without proofs
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "b-123",
                "design_run_id": "dr-456",
                "floors": [{"floor_number": 1, "source_status": "preliminary", "proofs": {}}],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL", "Oracle should FAIL on missing proofs"

    def test_oracle_catches_building_id_equals_design_run_id(self) -> None:
        """Oracle must FAIL if building_id == design_run_id."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "same-id",
                "design_run_id": "same-id",
                "floors": [],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"
        assert any("building_id" in e for e in result["errors"])

    def test_oracle_catches_verified_without_proofs(self) -> None:
        """Oracle must FAIL if source_status='verified' without full proof chain."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "b-1",
                "design_run_id": "dr-2",
                "floors": [{
                    "floor_number": 1,
                    "source_status": "verified",
                    "proofs": {"dim_source_map": "proofs/dim_source_map_floor-1.json"},
                    "proof_hashes": {"dim_source_map": "fake"},
                }],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"
        assert any("verified" in e for e in result["errors"])

    def test_oracle_catches_schema_v1(self) -> None:
        """Oracle must FAIL if manifest uses schema v1 (no proofs support)."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/1",
                "building_id": "b-1",
                "design_run_id": "dr-2",
                "floors": [],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"

    def test_oracle_catches_hash_mismatch(self) -> None:
        """Oracle must FAIL if proof_hashes doesn't match actual file hash."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            ds_map = json.dumps({"entries": [{"dim_id": "r1-w"}]}).encode()
            zf.writestr("proofs/dim_source_map_floor-1.json", ds_map)
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "b-1",
                "design_run_id": "dr-2",
                "floors": [{
                    "floor_number": 1,
                    "source_status": "preliminary",
                    "source_status_by_discipline": {"architecture": "preliminary"},
                    "proofs": {"dim_source_map": "proofs/dim_source_map_floor-1.json"},
                    "proof_hashes": {"dim_source_map": "wrong_hash"},
                }],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"
        assert any("hash mismatch" in e for e in result["errors"])

    def test_oracle_catches_scale_bar_with_wrong_geometry(self) -> None:
        """A scale label cannot conceal a paper-space bar with the wrong width."""
        def stretch_scale_bar(document: Any) -> None:
            layout = document.layouts.get("Layout1")
            segments = [
                entity
                for entity in layout
                if entity.dxftype() == "LWPOLYLINE"
                and str(entity.dxf.layer) == "X-SCBAR"
            ]
            segment = max(
                segments,
                key=lambda entity: max(
                    float(point[0]) for point in entity.get_points("xy")
                ),
            )
            points = list(segment.get_points("xyseb"))
            right = max(float(point[0]) for point in points)
            segment.set_points(
                [
                    (
                        float(point[0]) + 10.0
                        if float(point[0]) == right
                        else float(point[0]),
                        *point[1:],
                    )
                    for point in points
                ],
                format="xyseb",
            )

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            stretch_scale_bar,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("scale bar" in error for error in result["errors"])

    def test_oracle_catches_title_block_text_below_contract_height(self) -> None:
        """Title-block lineage remains readable at the locked 2.5 mm minimum."""
        def shrink_title_text(document: Any) -> None:
            layout = document.layouts.get("Layout1")
            title = next(
                entity
                for entity in layout
                if entity.dxftype() == "INSERT"
                and str(entity.dxf.name) == "SCAFFOLD-TITLEBLOCK"
            )
            title.attribs[0].dxf.height = 2.0

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            shrink_title_text,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("title block" in error for error in result["errors"])

    def test_oracle_catches_sanitary_route_without_pipe_type(self) -> None:
        """A colored line on S-PIPE is not a sanitary route without semantics."""
        def relabel_plain_line(document: Any) -> None:
            line = next(
                entity
                for entity in document.modelspace()
                if entity.dxftype() == "LINE"
            )
            line.dxf.layer = "S-PIPE"

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            relabel_plain_line,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("pipe_type" in error for error in result["errors"])

    def test_oracle_catches_sanitary_fixture_without_source_lineage(self) -> None:
        """An editable fixture symbol cannot pass after its DB source is removed."""

        def remove_fixture_source(document: Any) -> None:
            fixture = next(
                entity
                for entity in document.modelspace()
                if str(entity.dxf.layer) == "S-FIXT"
            )
            fixture.set_xdata(
                "SCAFFOLD",
                [
                    tag
                    for tag in fixture.get_xdata("SCAFFOLD")
                    if getattr(tag, "value", None)
                    != "source_table=bim.plumbing_fixture_placements"
                ],
            )

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            remove_fixture_source,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("fixture source XDATA" in error for error in result["errors"])

    def test_oracle_catches_auxiliary_entity_without_sheet_lineage(self) -> None:
        """Named CAD sheets cannot pass when an entity loses its sheet binding."""

        def remove_rcp_sheet_binding(document: Any) -> None:
            for entity in document.modelspace():
                try:
                    xdata = list(entity.get_xdata("SCAFFOLD"))
                except Exception:
                    continue
                if not any(
                    getattr(tag, "value", None) == "sheet_layout=RCP-F1"
                    for tag in xdata
                ):
                    continue
                entity.set_xdata(
                    "SCAFFOLD",
                    [
                        tag
                        for tag in xdata
                        if getattr(tag, "value", None) != "sheet_layout=RCP-F1"
                    ],
                )
                return
            raise AssertionError("generated RCP-F1 entity not found")

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            remove_rcp_sheet_binding,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("entity lineage" in error for error in result["errors"])

    def test_oracle_catches_auxiliary_title_block_mismatch(self) -> None:
        """A named sheet cannot pass with a title block from another drawing."""

        def tamper_rcp_title(document: Any) -> None:
            layout = document.layouts.get("RCP-F1")
            title = next(
                entity
                for entity in layout
                if entity.dxftype() == "INSERT"
                and str(entity.dxf.name) == "SCAFFOLD-TITLEBLOCK"
            )
            drawing_title = next(
                attribute
                for attribute in title.attribs
                if str(attribute.dxf.tag) == "DRAWING_TITLE"
            )
            drawing_title.dxf.text = "TAMPERED SHEET"

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            tamper_rcp_title,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("RCP-F1 title block" in error for error in result["errors"])
