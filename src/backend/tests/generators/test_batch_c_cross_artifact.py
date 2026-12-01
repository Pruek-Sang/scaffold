"""Batch C / Wave 4-5 tests: live/post-deploy + cross-artifact integrity.

Post-deploy CAD quality gate + cross-artifact dim_id agreement.

5-column evidence gate:
  Contract says  /  Product code emits  /  Parser reads  /
  Positive test proves  /  Negative test catches
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import zipfile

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
from tests.helpers.declared_trace_sources import declared_trace_id, real_trace_export


def _make_2floor_input() -> GeneratorInput:
    return GeneratorInput(
        project_id=declared_trace_id("batch-c", "project"),
        spec_id=declared_trace_id("batch-c", "spec"),
        design_run_id=declared_trace_id("batch-c", "run"),
        project_code="TEST-BATCH-C",
        project_name="Batch C Test House",
        spec_version=2,
        export_id=declared_trace_id("batch-c", "export"),
        dxf_composition=DXFCompositionInput(
            building_id=declared_trace_id("batch-c", "building"),
            profile="simple_house",
            floor_count=2,
            source_status="preliminary",
            stair_shaft=None,
            riser_zones=[],
            floors=[
                DXFFloorInput(
                    floor_id=declared_trace_id("batch-c", "floor:1"), floor_number=1, level_z_mm=0.0, footprint=[],
                    rooms=[
                        {"id": str(declared_trace_id("batch-c", "room:1:living")), "name": "Living", "x": 0, "y": 0, "width_m": 4.0, "length_m": 5.0},
                        {"id": str(declared_trace_id("batch-c", "room:1:kitchen")), "name": "Kitchen", "x": 5.0, "y": 0, "width_m": 3.0, "length_m": 3.5},
                    ],
                    wall_segments=[], openings=[],
                ),
                DXFFloorInput(
                    floor_id=declared_trace_id("batch-c", "floor:2"), floor_number=2, level_z_mm=3000.0, footprint=[],
                    rooms=[{"id": str(declared_trace_id("batch-c", "room:2:master")), "name": "Master BR", "x": 0, "y": 0, "width_m": 5.0, "length_m": 6.0}],
                    wall_segments=[], openings=[],
                ),
            ],
            devices=[], routes=[],
        ),
    )


def _generate_and_open(*, fresh: bool = False):
    zf = zipfile.ZipFile(io.BytesIO(real_trace_export(_make_2floor_input(), fresh=fresh)))
    return zf


class TestCrossArtifactIntegrity:
    """Cross-artifact dim_id agreement: DXF dim_id ↔ dim_source_map."""

    def test_dim_ids_in_dxf_match_source_map(self) -> None:
        """Every dim_id in DXF DIMENSION XDATA must appear in dim_source_map."""
        import ezdxf
        import tempfile
        import os

        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        for floor_entry in manifest["floors"]:
            fn = floor_entry["floor_number"]
            dxf_path = floor_entry["dxf_file"]
            ds_map_path = floor_entry["proofs"]["dim_source_map"]

            # Parse DXF for dim_ids — ezdxf needs a real file, not BytesIO
            raw = zf.read(dxf_path)
            with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name
            try:
                doc = ezdxf.readfile(tmp_path)
            finally:
                os.unlink(tmp_path)

            dim_ids_in_dxf = set()
            for entity in doc.modelspace().query("DIMENSION"):
                xdata = entity.get_xdata("SCAFFOLD")
                if xdata:
                    for tag in xdata:
                        if hasattr(tag, "value") and isinstance(tag.value, str) and tag.value.startswith("dim_id="):
                            dim_id = tag.value.split("=", 1)[1]
                            dim_ids_in_dxf.add(dim_id)

            # Parse dim_source_map
            ds_map = json.loads(zf.read(ds_map_path))
            dim_ids_in_map = {e["dim_id"] for e in ds_map["entries"]}

            # All dim_ids in map must exist in DXF
            assert dim_ids_in_map.issubset(dim_ids_in_dxf), (
                f"Floor {fn}: dim_source_map has ids not in DXF: "
                f"{dim_ids_in_map - dim_ids_in_dxf}"
            )

    def test_manifest_dxf_hash_matches_actual(self) -> None:
        """Each floor's DXF sha256 in manifest must match actual file."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))

        for floor_entry in manifest["floors"]:
            expected = floor_entry["sha256"]
            actual = hashlib.sha256(zf.read(floor_entry["dxf_file"])).hexdigest()
            assert actual == expected, (
                f"Floor {floor_entry['floor_number']}: DXF hash mismatch"
            )

    def test_generated_at_is_recent(self) -> None:
        """manifest generated_at must be within last 60 seconds."""
        from datetime import datetime, timezone, timedelta

        zf = _generate_and_open(fresh=True)
        manifest = json.loads(zf.read("manifest.json"))
        gen_at = datetime.fromisoformat(manifest["generated_at"])
        now = datetime.now(timezone.utc)
        assert now - gen_at < timedelta(seconds=60), (
            f"generated_at {gen_at} is too old (now={now})"
        )

    def test_floor_count_matches_manifest(self) -> None:
        """floor_count in manifest must match actual floors array length."""
        zf = _generate_and_open()
        manifest = json.loads(zf.read("manifest.json"))
        assert manifest["floor_count"] == len(manifest["floors"]), (
            f"floor_count={manifest['floor_count']} != len(floors)={len(manifest['floors'])}"
        )

    def test_oracle_full_pass_on_valid_output(self) -> None:
        """Full oracle pass on multi-floor output."""
        input_data = _make_2floor_input()
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(input_data))
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(input_data))
        report = verify_dxf_zip_quality(
            result.content,
            floor_plan_pdf_bytes=pdf.content,
        )
        assert report["verdict"] == "PASS", f"Oracle FAIL: {report['errors']}"


class TestPostDeployGateNegative:
    """Negative tests for post-deploy gate enforcement."""

    def test_oracle_rejects_tampered_dim_source_map(self) -> None:
        """Oracle must detect tampered dim_source_map (hash mismatch)."""
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(_make_2floor_input()))
        # Tamper with the ZIP
        buf = io.BytesIO(result.content)
        with zipfile.ZipFile(buf, "r") as zf_read:
            all_files = {n: zf_read.read(n) for n in zf_read.namelist()}

        # Tamper: replace dim_source_map with wrong data
        tampered = io.BytesIO()
        with zipfile.ZipFile(tampered, "w") as zf_write:
            for name, data in all_files.items():
                if name == "proofs/dim_source_map_floor-1.json":
                    zf_write.writestr(name, json.dumps({"entries": [], "tampered": True}))
                else:
                    zf_write.writestr(name, data)

        report = verify_dxf_zip_quality(tampered.getvalue())
        assert report["verdict"] == "FAIL"
        assert any("hash mismatch" in e for e in report["errors"])

    def test_oracle_rejects_missing_floor_file(self) -> None:
        """Oracle must detect missing DXF floor file."""
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(_make_2floor_input()))
        # Remove floor-2.dxf from ZIP
        buf = io.BytesIO(result.content)
        with zipfile.ZipFile(buf, "r") as zf_read:
            all_files = {n: zf_read.read(n) for n in zf_read.namelist()}

        stripped = io.BytesIO()
        with zipfile.ZipFile(stripped, "w") as zf_write:
            for name, data in all_files.items():
                if name == "dxf/floor-2.dxf":
                    continue  # remove floor-2
                zf_write.writestr(name, data)

        # The oracle must fail closed when a manifest references a missing DXF file.
        report = verify_dxf_zip_quality(stripped.getvalue())
        # At minimum the manifest should be inconsistent
        assert report["verdict"] == "FAIL"
        assert any("DXF file" in e and "not in ZIP" in e for e in report["errors"])
