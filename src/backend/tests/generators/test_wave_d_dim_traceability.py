"""Wave D — Dimension traceability tests.

D1: dim_source_map Schema Validation
D2: DXF XDATA dim_id Emission
D3: PDF Trace Mechanism (dim_label_map)
D4: Parser/Verdict Contract
D5: Review Packet Evidence
D6: Live Gate Compatibility
"""

from __future__ import annotations

import asyncio
import io
import json
import math
import os
import re
import tempfile
import zipfile
from typing import Any

import pytest

from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.cross_artifact_verifier import (
    cross_artifact_verify,
)
from app.services.generators.dim_label_map_emit import (
    parse_dim_label_map,
)
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.floor_plan_pdf_generator import (
    FloorPlanPDFGenerator,
)
from tests.helpers.declared_trace_sources import declared_trace_id, real_trace_export


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep this pure generator suite independent from the database fixture."""


def _make_input() -> GeneratorInput:
    """Create a multi-floor GeneratorInput for D traceability tests."""
    design_run_id = declared_trace_id("wave-d", "run")
    return GeneratorInput(
        project_id=declared_trace_id("wave-d", "project"),
        spec_id=declared_trace_id("wave-d", "spec"),
        design_run_id=design_run_id,
        project_code="TEST-WAVE-D",
        project_name="Wave D Traceability Test",
        spec_version=2,
        export_id=declared_trace_id("wave-d", "export"),
        boq_items=[
            {
                "discipline": "architecture",
                "section": "wall_finish",
                "description": "Wall plaster finish",
                "quantity": 100.0,
                "unit": "sq.m",
                "unit_price_thb": 180.0,
                "total_price_thb": 18000.0,
            },
            {
                "discipline": "civil",
                "section": "concrete",
                "description": "Ready-mix concrete",
                "quantity": 30.0,
                "unit": "cu.m",
                "unit_price_thb": 2800.0,
                "total_price_thb": 84000.0,
            },
        ],
        calc_results={
            "architecture": {
                "gfa_m2": 60.0,
                "rooms": [
                    {"name": "Room A", "type": "bedroom", "area_m2": 20.0},
                    {"name": "Room B", "type": "living", "area_m2": 20.0},
                    {"name": "Room C", "type": "bedroom", "area_m2": 20.0},
                ],
                "floor_count": 2,
            },
        },
        spec_json={"lod_level": 300},
        dxf_composition=DXFCompositionInput(
            building_id=declared_trace_id("wave-d", "building"),
            profile="simple_house",
            floor_count=2,
            source_status="preliminary",
            stair_shaft=None,
            riser_zones=[],
            floors=[
                DXFFloorInput(
                    floor_id=declared_trace_id("wave-d", "floor:1"),
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {"id": str(declared_trace_id("wave-d", "room:1:a")), "name": "Room A", "x": 0, "y": 0, "width_m": 5.0, "length_m": 4.0},
                        {"id": str(declared_trace_id("wave-d", "room:1:b")), "name": "Room B", "x": 5.0, "y": 0, "width_m": 4.0, "length_m": 5.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
                DXFFloorInput(
                    floor_id=declared_trace_id("wave-d", "floor:2"),
                    floor_number=2,
                    level_z_mm=3000.0,
                    footprint=[],
                    rooms=[
                        {"id": str(declared_trace_id("wave-d", "room:2:c")), "name": "Room C", "x": 0, "y": 0, "width_m": 5.0, "length_m": 4.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
            ],
            devices=[],
            routes=[],
        ),
    )


def _generate_zip() -> tuple[bytes, dict[str, Any]]:
    """Generate DXF ZIP and return (bytes, manifest dict)."""
    inp = _make_input()
    content = real_trace_export(inp)
    zf = zipfile.ZipFile(io.BytesIO(content))
    manifest = json.loads(zf.read("manifest.json"))
    zf.close()
    return content, manifest


# ═══════════════════════════════════════════════════════════════════════
# D1: dim_source_map Schema Validation
# ═══════════════════════════════════════════════════════════════════════


class TestD1DimSourceMapSchema:
    """dim_source_map schema fields and format validation."""

    def test_dim_source_map_has_required_schema_fields(self) -> None:
        """dim_source_map must have schema, design_run_id, floor_number,
        entries with dim_id, value_m, expected_mm, tolerance_mm, source_status."""
        zip_bytes, manifest = _generate_zip()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

        for entry in manifest["floors"]:
            ds_map_path = entry["proofs"]["dim_source_map"]
            ds_map = json.loads(zf.read(ds_map_path))

            # Top-level required fields
            assert "schema" in ds_map, "Missing 'schema' in dim_source_map"
            assert ds_map["schema"] == "scaffold.dim_source_map/1", (
                f"Unexpected schema: {ds_map['schema']}"
            )
            assert "design_run_id" in ds_map, "Missing 'design_run_id' in dim_source_map"
            assert isinstance(ds_map["design_run_id"], str), "design_run_id must be string"
            assert "floor_number" in ds_map, "Missing 'floor_number' in dim_source_map"
            assert isinstance(ds_map["floor_number"], int), "floor_number must be int"

            # Entry-level required fields
            entries = ds_map.get("entries", [])
            assert len(entries) >= 2, (
                f"Expected >= 2 entries, got {len(entries)}"
            )
            for ei, e in enumerate(entries, start=1):
                assert "dim_id" in e, f"Entry #{ei} missing 'dim_id'"
                assert isinstance(e["dim_id"], str), f"Entry #{ei} dim_id must be string"
                assert "value_m" in e, f"Entry #{ei} missing 'value_m'"
                assert isinstance(e["value_m"], (int, float)), (
                    f"Entry #{ei} value_m must be numeric"
                )
                assert "expected_mm" in e, f"Entry #{ei} missing 'expected_mm'"
                assert isinstance(e["expected_mm"], (int, float)), (
                    f"Entry #{ei} expected_mm must be numeric"
                )
                assert "tolerance_mm" in e, f"Entry #{ei} missing 'tolerance_mm'"
                assert isinstance(e["tolerance_mm"], (int, float)), (
                    f"Entry #{ei} tolerance_mm must be numeric"
                )
                assert "source_status" in e, f"Entry #{ei} missing 'source_status'"
                assert e["source_status"] in ("verified", "preliminary", "needs_data"), (
                    f"Entry #{ei} invalid source_status: {e['source_status']}"
                )

        zf.close()

    def test_dim_id_format_stable(self) -> None:
        """dim_id follows stable format like 'room-N-axis'."""
        zip_bytes, manifest = _generate_zip()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

        dim_id_pattern = re.compile(
            r"^(?:room-\d+-(?:width|length)|"
            r"floor-\d+-overall-(?:width|length))$"
        )
        for entry in manifest["floors"]:
            ds_map_path = entry["proofs"]["dim_source_map"]
            ds_map = json.loads(zf.read(ds_map_path))
            for e in ds_map.get("entries", []):
                dim_id = e.get("dim_id", "")
                assert dim_id_pattern.match(dim_id), (
                    f"dim_id '{dim_id}' does not match expected pattern "
                    f"'room-<N>-(width|length)' or "
                    f"'floor-<N>-overall-(width|length)'"
                )

        zf.close()


# ═══════════════════════════════════════════════════════════════════════
# D2: DXF XDATA dim_id Emission
# ═══════════════════════════════════════════════════════════════════════


class TestD2DxfXdataDimId:
    """Every DIMENSION entity in DXF has SCAFFOLD XDATA with dim_id."""

    def test_every_dxf_dimension_has_scaffold_xdata_dim_id(self) -> None:
        """Every DIMENSION entity in DXF has SCAFFOLD XDATA with dim_id."""
        import ezdxf

        zip_bytes, manifest = _generate_zip()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

        for entry in manifest["floors"]:
            dxf_path = entry["dxf_file"]
            raw = zf.read(dxf_path)

            with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name
            try:
                doc = ezdxf.readfile(tmp_path)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

            dim_entities = list(doc.modelspace().query("DIMENSION"))
            assert len(dim_entities) >= 2, (
                f"Floor {entry['floor_number']}: expected >= 2 DIMENSION entities, "
                f"got {len(dim_entities)}"
            )

            for idx, entity in enumerate(dim_entities, start=1):
                try:
                    xdata = entity.get_xdata("SCAFFOLD")
                except Exception:
                    xdata = None
                assert xdata is not None, (
                    f"Floor {entry['floor_number']}: DIMENSION #{idx} "
                    f"missing SCAFFOLD XDATA"
                )
                has_dim_id = any(
                    getattr(tag, "value", "").startswith("dim_id=")
                    for tag in xdata
                )
                assert has_dim_id, (
                    f"Floor {entry['floor_number']}: DIMENSION #{idx} "
                    f"XDATA missing dim_id= tag"
                )

        zf.close()

    def test_xdata_dim_id_matches_source_map(self) -> None:
        """XDATA dim_ids are subset of source map dim_ids."""
        import ezdxf

        zip_bytes, manifest = _generate_zip()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

        for entry in manifest["floors"]:
            fn = entry["floor_number"]
            dxf_path = entry["dxf_file"]
            ds_map_path = entry["proofs"]["dim_source_map"]

            ds_map = json.loads(zf.read(ds_map_path))
            map_dim_ids = {e["dim_id"] for e in ds_map.get("entries", [])}

            raw = zf.read(dxf_path)
            with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name
            try:
                doc = ezdxf.readfile(tmp_path)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

            dxf_dim_ids: set[str] = set()
            for entity in doc.modelspace().query("DIMENSION"):
                try:
                    xdata = entity.get_xdata("SCAFFOLD")
                except Exception:
                    continue
                if xdata:
                    for tag in xdata:
                        value = getattr(tag, "value", None)
                        if isinstance(value, str) and value.startswith("dim_id="):
                            dxf_dim_ids.add(value.split("=", 1)[1])

            # Every dim_id in DXF XDATA must be in source map
            excess = dxf_dim_ids - map_dim_ids
            assert not excess, (
                f"Floor {fn}: DXF has dim_ids not in source map: {sorted(excess)}"
            )

        zf.close()


# ═══════════════════════════════════════════════════════════════════════
# D3: PDF Trace Mechanism
# ═══════════════════════════════════════════════════════════════════════


class TestD3PdfTrace:
    """PDF trace mechanism: dim_label_map emission and traceability."""

    def test_pdf_has_dim_label_mapping_json(self) -> None:
        """Export includes a dim_label_map.json that maps dim_id → label text."""
        zip_bytes, manifest = _generate_zip()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

        has_label_map = False
        for name in zf.namelist():
            if "dim_label_map" in name and name.endswith(".json"):
                has_label_map = True
                data = json.loads(zf.read(name))
                assert "schema" in data, "dim_label_map missing schema field"
                assert "entries" in data, "dim_label_map missing entries array"
                assert len(data["entries"]) >= 1, "dim_label_map has no entries"
                for entry in data["entries"]:
                    assert "dim_id" in entry, "dim_label_map entry missing dim_id"
                    assert "label_text" in entry, "dim_label_map entry missing label_text"
                    assert "unit" in entry, "dim_label_map entry missing unit"
                    assert entry["unit"] == "mm", f"Expected unit=mm, got {entry['unit']}"

        assert has_label_map, "dim_label_map.json not found in ZIP export"
        zf.close()

    def test_pdf_dimension_labels_trace_to_dim_id(self) -> None:
        """PDF dimension label values match dim_source_map values within tolerance."""
        zip_bytes, manifest = _generate_zip()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

        for entry in manifest["floors"]:
            ds_map_path = entry["proofs"]["dim_source_map"]
            dim_label_path = entry["proofs"].get("dim_label_map", "")
            if not dim_label_path or dim_label_path not in zf.namelist():
                continue

            ds_map = json.loads(zf.read(ds_map_path))
            dim_label_bytes = zf.read(dim_label_path)
            label_map = parse_dim_label_map(dim_label_bytes)

            # For each entry in dim_source_map, check label_map exists
            for src_e in ds_map.get("entries", []):
                dim_id = src_e.get("dim_id", "")
                expected_mm = float(src_e.get("expected_mm", 0))
                assert dim_id in label_map, (
                    f"dim_id '{dim_id}' in source map but not in dim_label_map"
                )
                label_entry = label_map[dim_id]
                label_text = label_entry.get("label_text", "")
                try:
                    label_value = float(label_text)
                except (ValueError, TypeError):
                    continue  # skip non-numeric labels
                # Verify label matches expected_mm within tolerance
                tolerance_mm = float(src_e.get("tolerance_mm", 1.0))
                assert math.isclose(label_value, expected_mm, abs_tol=tolerance_mm), (
                    f"dim_id '{dim_id}': label '{label_text}' ({label_value}mm) "
                    f"does not match expected {expected_mm}mm "
                    f"(tolerance {tolerance_mm}mm)"
                )

        zf.close()


# ═══════════════════════════════════════════════════════════════════════
# D4: Parser/Verdict Contract
# ═══════════════════════════════════════════════════════════════════════


class TestD4ParserVerdictContract:
    """Parser/verdict contract rules."""

    def test_cross_artifact_verifier_joins_source_dxf_pdf(self) -> None:
        """Verifier joins source/dim_source_map → DXF measurement by dim_id."""
        zip_bytes, _manifest = _generate_zip()
        report = cross_artifact_verify(zip_bytes)

        # Verifier must check dxf_dim_agreement (joins by dim_id)
        dim_checks = [
            c for c in report.get("checks", [])
            if c.get("check") == "dxf_dim_agreement"
        ]
        assert len(dim_checks) >= 1, (
            "Cross-artifact verifier missing 'dxf_dim_agreement' checks"
        )
        for c in dim_checks:
            assert c["pass"], f"DXF dim agreement check failed for floor {c.get('floor')}"

    def test_verified_without_proof_fails(self) -> None:
        """source_status='verified' without parser proof is rejected."""
        inp = _make_input()

        # Set source_status to "verified" (will be rejected by verifier
        # because there's no full live proof chain)
        if inp.dxf_composition:
            inp.dxf_composition.source_status = "verified"

        gen = DXFGenerator()
        result = asyncio.run(gen.generate(inp))
        report = verify_dxf_zip_quality(result.content)
        assert report["verdict"] == "FAIL", (
            "verify_dxf_zip_quality should FAIL when source_status=verified "
            "without full proof chain"
        )
        error_text = " ".join(report.get("errors", [])).lower()
        assert "verified" in error_text, (
            f"Errors should mention 'verified': {report['errors'][:3]}"
        )


# ═══════════════════════════════════════════════════════════════════════
# D5: Review Packet Evidence
# ═══════════════════════════════════════════════════════════════════════


class TestD5ReviewPacketEvidence:
    """Review packet must include cross-artifact verdict."""

    def test_review_packet_includes_cross_artifact_verdict(self) -> None:
        """Export includes cross_artifact_verdict.json in manifest proofs."""
        zip_bytes, manifest = _generate_zip()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

        names = zf.namelist()
        assert "proofs/cross_artifact_verdict.json" in names, (
            "cross_artifact_verdict.json missing from ZIP proofs"
        )

        verdict_data = json.loads(zf.read("proofs/cross_artifact_verdict.json"))
        assert "verdict" in verdict_data, "cross_artifact_verdict missing 'verdict'"
        assert "checks" in verdict_data, "cross_artifact_verdict missing 'checks'"
        assert "errors" in verdict_data, "cross_artifact_verdict missing 'errors'"
        assert "schema" in verdict_data, "cross_artifact_verdict missing 'schema'"
        assert verdict_data["schema"] == "scaffold.cross_artifact_verdict/1", (
            f"Unexpected schema: {verdict_data.get('schema')}"
        )

        zf.close()


# ═══════════════════════════════════════════════════════════════════════
# D6: Live Gate Compatibility
# ═══════════════════════════════════════════════════════════════════════


class TestD6LiveGateCompatibility:
    """All existing gates still pass after Wave C+D changes."""

    def test_dimension_numbers_without_floor_plan_are_not_pdf_proof(self) -> None:
        """A list of expected numbers is not a plotted dimension on each floor."""
        from reportlab.pdfgen import canvas

        inp = _make_input()
        dxf = asyncio.run(DXFGenerator().generate(inp))
        with zipfile.ZipFile(io.BytesIO(dxf.content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            labels_by_floor = [
                json.loads(bundle.read(floor["proofs"]["dim_label_map"]))["entries"]
                for floor in manifest["floors"]
            ]

        output = io.BytesIO()
        pdf = canvas.Canvas(output)
        for index, labels in enumerate(labels_by_floor):
            pdf.drawString(40, 800, f"Floor {index + 1} dimension values")
            pdf.drawString(40, 785, "SCALE 1:50")
            for row_index, label in enumerate(labels):
                pdf.drawString(40, 770 - row_index * 14, f"{label['label_text']} mm")
            pdf.showPage()
        pdf.save()

        report = verify_dxf_zip_quality(
            dxf.content,
            floor_plan_pdf_bytes=output.getvalue(),
        )
        assert report["verdict"] == "FAIL"
        assert any("PDF overall dimension" in error for error in report["errors"])

    def test_pdf_pages_swapped_between_floors_fail(self) -> None:
        """A matching dimension somewhere in the PDF is not floor-specific proof."""
        import pymupdf

        inp = _make_input()
        dxf = asyncio.run(DXFGenerator().generate(inp))
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(inp))
        with pymupdf.open(stream=pdf.content, filetype="pdf") as source:
            assert len(source) == 2
            with pymupdf.open() as swapped:
                swapped.insert_pdf(source, from_page=1, to_page=1)
                swapped.insert_pdf(source, from_page=0, to_page=0)
                swapped_bytes = swapped.tobytes()

        report = verify_dxf_zip_quality(
            dxf.content,
            floor_plan_pdf_bytes=swapped_bytes,
        )
        assert report["verdict"] == "FAIL"
        assert any("PDF overall dimension" in error for error in report["errors"])

    def test_room_dimension_elsewhere_on_page_is_not_plot_proof(self) -> None:
        """The same number on another room edge cannot replace a missing label."""
        import pymupdf

        inp = _make_input()
        dxf = asyncio.run(DXFGenerator().generate(inp))
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(inp))
        with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
            page = document[0]
            room_width_labels = [
                line
                for block in page.get_text("dict")["blocks"]
                for line in block.get("lines", [])
                if "".join(span["text"] for span in line["spans"]) == "5000 mm"
                and line["dir"][0] > 0.98
            ]
            assert len(room_width_labels) == 1
            page.add_redact_annot(pymupdf.Rect(room_width_labels[0]["bbox"]), fill=(1, 1, 1))
            page.apply_redactions(images=0, graphics=0, text=0)
            tampered = document.tobytes()

        report = verify_dxf_zip_quality(dxf.content, floor_plan_pdf_bytes=tampered)
        assert report["verdict"] == "FAIL"
        assert any("PDF room dimension" in error for error in report["errors"])

    def test_paired_pdf_with_invalid_drawing_model_fails_closed(self) -> None:
        inp = _make_input()
        dxf = asyncio.run(DXFGenerator().generate(inp))
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(inp))
        with zipfile.ZipFile(io.BytesIO(dxf.content)) as archive:
            bundle = {name: archive.read(name) for name in archive.namelist()}
        bundle["proofs/drawing_set_model.json"] = b"{"
        bundle["evidence/floor-plan.pdf"] = pdf.content

        report = cross_artifact_verify(bundle)
        assert report["verdict"] == "FAIL"
        assert any("drawing model is invalid" in error for error in report["errors"])

    def test_all_existing_gates_still_pass(self) -> None:
        """verify_dxf_zip_quality still passes on valid output."""
        import pymupdf

        inp = _make_input()

        # Use default source_status="preliminary" to avoid verified reject
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(inp))
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(inp))

        report = verify_dxf_zip_quality(
            result.content,
            floor_plan_pdf_bytes=pdf.content,
        )
        # verify_dxf_zip_quality must PASS on valid output.
        # If it fails, log all errors for diagnosis.
        assert report["verdict"] == "PASS", (
            f"verify_dxf_zip_quality FAIL on valid output: "
            f"{report.get('errors', [])[:5]}"
        )
        with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
            page = document[0]
            references = page.search_for(f"REF: {str(inp.design_run_id)[:8].upper()}")
            assert references
            for reference in references:
                page.add_redact_annot(reference)
            page.apply_redactions(images=0, graphics=0, text=0)
            missing_reference = document.tobytes()
        rejected = verify_dxf_zip_quality(result.content, floor_plan_pdf_bytes=missing_reference)
        assert rejected["verdict"] == "FAIL"
        assert "Cross-artifact: Floor 1: PDF design run differs from CAD or is absent on the sheet" in rejected["errors"]
