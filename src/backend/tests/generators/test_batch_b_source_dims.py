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

from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.floor_plan_pdf_generator import (
    FloorPlanPDFGenerator,
)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _make_input(source_status: str = "preliminary") -> GeneratorInput:
    """Create a minimal GeneratorInput with 2 rooms for dimension testing."""
    import uuid
    return GeneratorInput(
        project_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
        design_run_id=uuid.uuid4(),
        project_code="TEST-BATCH-B",
        project_name="Batch B Test House",
        spec_version=2,
        export_id=uuid.uuid4(),
        dxf_composition=DXFCompositionInput(
            building_id=uuid.uuid4(),  # different from design_run_id
            profile="simple_house",
            floor_count=2,
            source_status=source_status,
            stair_shaft=None,
            riser_zones=[],
            floors=[
                DXFFloorInput(
                    floor_id=uuid.uuid4(),
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {"name": "Living", "x": 0, "y": 0, "width_m": 4.0, "length_m": 5.0},
                        {"name": "Bedroom", "x": 5.0, "y": 0, "width_m": 3.5, "length_m": 4.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
                DXFFloorInput(
                    floor_id=uuid.uuid4(),
                    floor_number=2,
                    level_z_mm=3000.0,
                    footprint=[],
                    rooms=[
                        {"name": "Master", "x": 0, "y": 0, "width_m": 5.0, "length_m": 6.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
            ],
            devices=[],
            routes=[],
        ),
    )


def _generate_zip(input_data: GeneratorInput) -> bytes:
    """Generate DXF ZIP and return bytes."""
    gen = DXFGenerator()
    result = asyncio.run(gen.generate(input_data))
    return result.content


def _load_manifest(zip_bytes: bytes) -> dict:
    """Extract and parse manifest.json from ZIP."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        return json.loads(zf.read("manifest.json"))


# ── Positive tests ─────────────────────────────────────────────────────────────


class TestBatchBPositive:
    """Positive tests — prove product emits correct data."""

    def test_manifest_schema_v2(self) -> None:
        """Manifest must use schema v2 (supports proofs/hashes)."""
        zip_bytes = _generate_zip(_make_input())
        manifest = _load_manifest(zip_bytes)
        assert manifest["schema"] == "scaffold.dxf.manifest/2", (
            f"Expected schema v2, got {manifest['schema']}"
        )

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
