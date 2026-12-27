"""Wave C — Cross-artifact BOQ consistency tests.

C1: BOQ PDF vs BOQ XLSX Normalized Comparison
C2: DXF Dimensions vs dim_source_map (supplement)
C3: 4-Way Drift Detection
C4: Cross-artifact consistency checks
"""

from __future__ import annotations

import asyncio
import io
import json
import math
import uuid
import zipfile

from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.boq_generator import BOQGenerator
from app.services.generators.cross_artifact_verifier import (
    cross_artifact_verify,
    extract_boq_pdf_text,
    extract_boq_xlsx_rows,
    verify_four_way_drift,
)
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.dim_label_map_emit import verify_pdf_overall_dimensions
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator


def _with_truth_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    completed: list[dict[str, object]] = []
    for raw_row in rows:
        row = dict(raw_row)
        source_id = uuid.uuid4()
        unit_price = float(row["unit_price_thb"])
        row.update(
            {
                "item_id": str(uuid.uuid4()),
                "source_table": "calc_results",
                "source_id": str(source_id),
                "quantity_evidence_id": f"QTY-{source_id}",
                "quantity_source_status": "calculated",
                "price_snapshot": {
                    "price_source_status": "PROVISIONAL",
                    "unit_price": unit_price,
                    "currency": "THB",
                    "source_meta": {
                        "supplier": "Wave C Test Catalog",
                        "source_url": "https://example.com/wave-c-test-catalog",
                        "captured_date": "2026-08-14",
                        "region": "TH",
                        "vat_basis": "VAT_INCLUDED",
                    },
                },
            }
        )
        completed.append(row)
    return completed


def _make_boq_input() -> GeneratorInput:
    """Create a GeneratorInput with realistic BOQ items and DXF composition."""
    design_run_id = uuid.uuid4()
    return GeneratorInput(
        project_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
        design_run_id=design_run_id,
        project_code="TEST-WAVE-C",
        project_name="Wave C Test House",
        spec_version=2,
        export_id=uuid.uuid4(),
        boq_items=_with_truth_rows([
            {
                "discipline": "architecture",
                "section": "wall_finish",
                "description": "Wall plaster finish (includes vertical + horizontal surfaces)",
                "quantity": 145.0,
                "unit": "sq.m",
                "unit_price_thb": 180.0,
                "total_price_thb": 26100.0,
            },
            {
                "discipline": "architecture",
                "section": "floor_finish",
                "description": "Ceramic floor tile 60x60 cm",
                "quantity": 95.5,
                "unit": "sq.m",
                "unit_price_thb": 350.0,
                "total_price_thb": 33425.0,
            },
            {
                "discipline": "civil",
                "section": "concrete",
                "description": "Ready-mix concrete (fc=240 ksc)",
                "quantity": 45.0,
                "unit": "cu.m",
                "unit_price_thb": 2800.0,
                "total_price_thb": 126000.0,
            },
            {
                "discipline": "electrical",
                "section": "wiring",
                "description": "THW cable 2.5 mm² (copper)",
                "quantity": 350.0,
                "unit": "m",
                "unit_price_thb": 45.0,
                "total_price_thb": 15750.0,
            },
            {
                "discipline": "sanitary",
                "section": "piping",
                "description": "PVC pipe class 13.5 (1/2 inch)",
                "quantity": 120.0,
                "unit": "m",
                "unit_price_thb": 85.0,
                "total_price_thb": 10200.0,
            },
        ]),
        calc_results={
            "architecture": {
                "gfa_m2": 120.0,
                "rooms": [
                    {"name": "Living", "type": "living", "area_m2": 30.0},
                    {"name": "Kitchen", "type": "kitchen", "area_m2": 15.0},
                    {"name": "Master BR", "type": "bedroom", "area_m2": 20.0},
                ],
                "floor_count": 1,
            },
        },
        spec_json={"lod_level": 300},
        dxf_composition=DXFCompositionInput(
            building_id=uuid.uuid4(),
            profile="simple_house",
            floor_count=2,
            source_status="preliminary",
            stair_shaft=None,
            riser_zones=[],
            floors=[
                DXFFloorInput(
                    floor_id=uuid.uuid4(),
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/unit/wave-c/f1/living")),
                         "name": "Living", "x": 0, "y": 0, "width_m": 6.0, "length_m": 5.0},
                        {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/unit/wave-c/f1/kitchen")),
                         "name": "Kitchen", "x": 6.0, "y": 0, "width_m": 4.0, "length_m": 4.0},
                        {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/unit/wave-c/f1/master")),
                         "name": "Master BR", "x": 0, "y": 5.0, "width_m": 5.0, "length_m": 6.0},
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
                        {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/unit/wave-c/f2/bedroom")),
                         "name": "BR 2", "x": 0, "y": 0, "width_m": 4.0, "length_m": 4.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
            ],
            devices=[],
            routes=[],
        ),
    )


def _make_budget_input(ratings: tuple[int, ...]) -> tuple[GeneratorInput, dict, dict]:
    """Leave one RCBO per rating without a project price, then freeze the budget as a Run does.

    The reference table covers 6, 10 and 16 A. Another rating stays in scope without any rate.
    """
    from app.services.calculators.boq_budget import build_budget
    from app.services.calculators.estimate_reference import regional_snapshot
    from app.services.calculators.public_price_reference import bundled_snapshot
    from app.services.generators.base import required_generator_lineage
    from app.services.generators.estimate_review import estimate_review

    run = _make_boq_input()
    run.dxf_composition = None
    circuits, held, measured = [], [], []
    for number, rating in enumerate(ratings, 1):
        cid = f"C-{number:02d}"
        circuits.append({
            "circuit_id": cid, "type": "general", "power_w": 1000, "poles": 1, "breaker_a": rating,
            "ic_ka": 6, "rcd_type": "RCBO 30mA", "requires_rcd": True,
        })
        held.append({
            "kind": "branch_breaker", "discipline": "electrical", "section": "branch_protection",
            "description": f"RCBO {cid}", "quantity": 1, "unit": "each",
            "status": "PRELIMINARY", "price_status": "UNPRICED", "finding": "รอยืนยันรุ่น",
            "quantity_evidence_id": f"boq.electrical.branch_breaker.{cid}",
            "required_protection": {"type": "RCBO 30mA", "ic_ka": 6, "poles": 1, "rating_a": rating,
                                    "requires_rcd": True},
            "quantity_source_refs": [
                {"source_table": "bim.calc_results", "source_field": f"electrical.circuits[{cid}].{field}"}
                for field in ("breaker_a", "ic_ka", "rcd_type")
            ],
        })
        measured.append({**held[-1], "catalog_code": f"REQUIREMENT-{cid}-1P-{rating}A"})
    priced = [
        {key: item[key] for key in ("quantity_evidence_id", "discipline", "section", "quantity", "unit")}
        for item in run.boq_items
    ]
    run.calc_results.update(boq={"items": priced + measured}, electrical={"circuits": circuits})
    run.spec_json.update(
        preliminary_boq_parameter_register=held,
        architecture_geometry=required_generator_lineage(run),
        regional_cost_reference=regional_snapshot(),
        public_price_reference=bundled_snapshot(),
    )
    review = estimate_review(run, include_supplement=True)
    budget = build_budget(run, review)
    run.spec_json.update(boq_budget=budget, boq_budget_review_version=1)
    return run, review, budget


def _round_amount(amount: float) -> float:
    """Round to 2 decimal places for comparison."""
    return round(amount, 2)


def _read_floor_measurements(archive: zipfile.ZipFile, source_map) -> dict[str, float]:
    import ezdxf

    document = ezdxf.read(io.StringIO(
        archive.read(f"dxf/floor-{source_map['floor_number']}.dxf").decode("utf-8-sig")
    ))
    expected_ids = [entry["dim_id"] for entry in source_map["entries"]]
    assert expected_ids and all(expected_ids)
    assert len(expected_ids) == len(set(expected_ids))
    measurements: dict[str, float] = {}
    for entity in document.modelspace().query("DIMENSION"):
        ids = [tag.value.split("=", 1)[1] for tag in entity.get_xdata("SCAFFOLD")
               if isinstance(tag.value, str) and tag.value.startswith("dim_id=")]
        assert len(ids) == 1 and ids[0] not in measurements
        value = float(entity.get_measurement())
        assert math.isfinite(value) and value > 0
        measurements[ids[0]] = value
    assert set(measurements) == set(expected_ids)
    return measurements


# ═══════════════════════════════════════════════════════════════════════
# C1: BOQ PDF vs BOQ XLSX Normalized Comparison
# ═══════════════════════════════════════════════════════════════════════


class TestC1BoqXlsxPdfComparison:
    """BOQ XLSX ↔ Owner Summary PDF row comparison."""

    GENERATED_XLSX: bytes | None = None
    GENERATED_PDF: bytes | None = None

    @classmethod
    def setup_class(cls) -> None:
        """Generate artifacts once for all C1 tests."""
        inp = _make_boq_input()

        # Generate BOQ XLSX
        boq_gen = BOQGenerator("BOQ-ARCH")
        xlsx_result = asyncio.run(boq_gen.generate(inp))
        cls.GENERATED_XLSX = xlsx_result.content

        # Generate Owner Summary PDF
        pdf_gen = OwnerSummaryGenerator()
        pdf_result = asyncio.run(pdf_gen.generate(inp))
        cls.GENERATED_PDF = pdf_result.content

    def test_boq_xlsx_rows_extractable(self) -> None:
        """BOQ XLSX rows must be extractable with openpyxl."""
        xlsx_rows = extract_boq_xlsx_rows(self.GENERATED_XLSX)
        assert len(xlsx_rows) >= 1, (
            f"Expected at least 1 BOQ row, got {len(xlsx_rows)}"
        )
        # Check first row has description and quantity
        row0 = xlsx_rows[0]
        assert row0["description"], "First BOQ row missing description"
        assert row0["quantity"] > 0, "First BOQ row has zero quantity"
        assert row0["unit"], "First BOQ row missing unit"

    def test_owner_summary_pdf_boq_rows_extractable(self) -> None:
        """Owner Summary PDF must contain BOQ section text with extractable rows."""
        pdf_rows = extract_boq_pdf_text(self.GENERATED_PDF)
        # PDF extraction should yield at least 1 row for meaningful comparison
        assert len(pdf_rows) >= 1, (
            f"BOQ extraction from PDF returned {len(pdf_rows)} rows, "
            "expected >= 1 for meaningful cross-artifact comparison"
        )
        # Verify the PDF bytes contain cost-related text
        pdf_text = self._extract_all_pdf_text(self.GENERATED_PDF)
        assert "Cost Breakdown" in pdf_text or "cost" in pdf_text.lower(), (
            "Owner Summary PDF should contain cost breakdown section"
        )

        # Rows without a project price are outside this table only. The whole-house
        # budget may already hold them at a provisional rate, so the note names its total.
        import re

        import pymupdf

        def compact(pdf_bytes: bytes) -> str:
            with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
                return "".join("".join(page.get_text().split()) for page in pdf)

        def disclosed_counts(pdf_bytes: bytes) -> list[str]:
            """Read the count as run_live_27_audit.verify_market_boq_total reads the issued PDF."""
            with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
                printed = " ".join(" ".join(page.get_text().split()) for page in pdf)
            return re.findall(r"ยอดนี้ยังไม่รวม\s+(\d+)\s+รายการที่รอราคา", printed)

        pending = _make_boq_input()
        pending.boq_items = [
            *pending.boq_items,
            *(
                {
                    "discipline": "electrical",
                    "section": "branch_protection",
                    "description": f"RCBO C-{number:02d}",
                    "quantity": 1.0,
                    "unit": "each",
                    "unit_price_thb": 0.0,
                    "total_price_thb": 0.0,
                    "price_status": "UNPRICED",
                }
                for number in (1, 2)
            ),
        ]
        pending_pdf = asyncio.run(OwnerSummaryGenerator().generate(pending)).content
        pending_text = compact(pending_pdf)
        priced_text = compact(self.GENERATED_PDF)
        note = (
            "ราคาโครงการในตารางนี้ · ยอดนี้ยังไม่รวม 2 รายการที่รอราคาโครงการ "
            "ไม่ใช่จำนวนที่ต้องหักจากงบประมาณทั้งหลัง"
        )
        # The count stands once, inside the full note that names the table it belongs to.
        assert pending_text.count("".join(note.split())) == 1
        assert pending_text.count("ยอดนี้ยังไม่รวม") == 1
        assert disclosed_counts(pending_pdf) == ["2"]
        assert "ยอดนี้ยังไม่รวม" not in priced_text and disclosed_counts(self.GENERATED_PDF) == []
        assert "รายการที่รอราคาโครงการ" not in priced_text
        assert "211,475.00" in pending_text and "211,475.00" in priced_text

        # One document with both totals. The budget comes from the same review and pricing
        # steps that freeze it on a Run, and the generator replays it before printing.
        import pytest

        budget_totals = []
        for ratings, missing, status, other, label in (
            ((10, 10), [], "PROVISIONAL", "INCOMPLETE", "งบเบื้องต้นรวมภาษี"),
            ((10, 10, 20), ["boq.electrical.branch_breaker.C-03"], "INCOMPLETE", "PROVISIONAL",
             "ยอดเฉพาะส่วนที่มีอัตรารวมภาษี"),
        ):
            run, review, budget = _make_budget_input(ratings)
            project_total, budget_total = review["priced_total_thb"], budget["budget_total_thb"]
            waiting = {row["ref"] for row in review["pending"]}
            assert review["pending_count"] == len(waiting) == len(ratings)
            assert not review["conflicts"] and not review["unmatched_ids"]
            assert {row["ref"] for row in budget["items"]} == waiting - set(missing)
            assert budget["status"] == status and budget["unmatched"] == missing
            assert budget["subtotal_thb"] > 0
            assert budget_total == pytest.approx(project_total + budget["subtotal_thb"] + budget["vat_thb"])
            budget_totals.append(budget_total)

            summary = asyncio.run(OwnerSummaryGenerator().generate(run)).content
            with pymupdf.open(stream=summary, filetype="pdf") as pdf:
                pages = ["".join(page.get_text().split()) for page in pdf]
            run_note = "".join(note.replace(" 2 ", f" {len(ratings)} ").split())
            cost_page, = [text for text in pages if run_note in text]
            assert "".join(pages).count("ยอดนี้ยังไม่รวม") == 1
            assert disclosed_counts(summary) == [str(len(ratings))]
            assert f"ยอดโครงการรวมภาษี{project_total:,.2f}บาท" in cost_page
            assert f"{label}{budget_total:,.2f}บาท·{status}" in cost_page
            assert f"ยังไม่มีอัตรา{len(missing)}แถว" in cost_page and other not in cost_page
        # The row without a rate changes the status and the counts, never the amount.
        assert budget_totals[0] == budget_totals[1]

    def test_boq_xlsx_pdf_normalized_rows_match(self) -> None:
        """Normalized BOQ rows from XLSX and PDF must agree within 0.5%.

        Note: Owner Summary PDF contains discipline-level cost summary (not
        itemized BOQ), so comparison is done by aggregating XLSX rows by
        discipline and matching against PDF summary rows by amount.
        """
        xlsx_rows = extract_boq_xlsx_rows(self.GENERATED_XLSX)
        pdf_rows = extract_boq_pdf_text(self.GENERATED_PDF)
        # PDF extraction MUST yield at least 1 row for meaningful comparison
        assert len(pdf_rows) >= 1, (
            f"PDF BOQ extraction returned {len(pdf_rows)} rows, "
            "expected >= 1 for meaningful cross-artifact comparison"
        )

        # For the Owner Summary format, the PDF rows contain discipline totals.
        # Compare each PDF summary row amount against the total of matching
        # XLSX item amounts (within 0.5% tolerance).
        xlsx_total_by_disc: dict[str, float] = {}
        for r in xlsx_rows:
            desc = r.get("description", "").lower()
            amt = r.get("amount", 0.0)
            # Map descriptions to disciplines based on known test data
            if "concrete" in desc:
                xlsx_total_by_disc["civil"] = xlsx_total_by_disc.get("civil", 0.0) + amt
            elif "plaster" in desc or "tile" in desc:
                xlsx_total_by_disc["architecture"] = xlsx_total_by_disc.get("architecture", 0.0) + amt
            elif "cable" in desc or "wiring" in desc:
                xlsx_total_by_disc["electrical"] = xlsx_total_by_disc.get("electrical", 0.0) + amt
            elif "pipe" in desc:
                xlsx_total_by_disc["sanitary"] = xlsx_total_by_disc.get("sanitary", 0.0) + amt

        # Track match count to prevent zero-match false PASS (WARNING 4)
        match_count = 0
        for pdf_row in pdf_rows:
            pdf_desc = pdf_row.get("description", "").lower()
            pdf_amount = pdf_row.get("amount", 0.0)
            if pdf_amount <= 0:
                continue
            # Find matching discipline in XLSX totals
            matched_disc = None
            for disc, total in xlsx_total_by_disc.items():
                if disc in pdf_desc:
                    matched_disc = disc
                    break
            if matched_disc is None:
                continue
            match_count += 1
            xlsx_amount = xlsx_total_by_disc[matched_disc]
            if xlsx_amount > 0 and pdf_amount > 0:
                ratio = xlsx_amount / pdf_amount
                assert math.isclose(ratio, 1.0, rel_tol=0.005), (
                    f"Discipline '{matched_disc}' total mismatch: "
                    f"XLSX={xlsx_amount:.2f}, PDF={pdf_amount:.2f}, ratio={ratio:.6f}"
                )

        # Assert at least 1 discipline was matched (prevents zero-match false PASS)
        assert match_count > 0, (
            f"Expected at least 1 discipline match between XLSX and PDF, "
            f"got {match_count}. XLSX disciplines: {set(xlsx_total_by_disc.keys())}, "
            f"PDF rows: {len(pdf_rows)}"
        )

    def test_boq_grand_total_within_half_percent(self) -> None:
        """Grand total in XLSX vs PDF must agree within 0.5%.

        Note: BOQ-ARCH XLSX contains only architecture items while Owner
        Summary PDF contains all disciplines. The grand total comparison
        is only meaningful when the PDF contains discipline-specific totals
        that can be matched; otherwise we verify the architecture total
        from PDF matches XLSX architecture total.
        """
        xlsx_rows = extract_boq_xlsx_rows(self.GENERATED_XLSX)
        pdf_rows = extract_boq_pdf_text(self.GENERATED_PDF)

        xlsx_total = sum(r["amount"] for r in xlsx_rows if r["amount"] > 0)
        # XLSX grand total must be > 0 (meaningful)
        assert xlsx_total > 0, (
            f"BOQ XLSX grand total is {xlsx_total}, expected > 0"
        )

        # Match architecture total from PDF (BOQ-ARCH XLSX only has ARCH items)
        arch_total_pdf = sum(
            r["amount"] for r in pdf_rows
            if r["amount"] > 0 and "architecture" in r.get("description", "").lower()
        )

        if arch_total_pdf > 0:
            ratio = xlsx_total / arch_total_pdf
            assert math.isclose(ratio, 1.0, rel_tol=0.005), (
                f"Architecture total mismatch: XLSX={xlsx_total:.2f}, "
                f"PDF(ARCH)={arch_total_pdf:.2f}, ratio={ratio:.6f}"
            )

    @staticmethod
    def _extract_all_pdf_text(pdf_bytes: bytes) -> str:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(pdf_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages)


# ═══════════════════════════════════════════════════════════════════════
# C2: DXF Dimensions vs dim_source_map
# ═══════════════════════════════════════════════════════════════════════


class TestC2DimSourceMapDxfMeasurement:
    """Dimensional agreement: dim_source_map ↔ DXF DIMENSION entities."""

    def test_dim_source_map_expected_mm_matches_dxf_measurement(self) -> None:
        """For each dim_id in source map, DXF DIMENSION measurement
        matches expected_mm within tolerance."""
        inp = _make_boq_input()
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(inp))
        zf = zipfile.ZipFile(io.BytesIO(result.content))

        source_map_count = 0
        for name in zf.namelist():
            if not name.startswith("proofs/dim_source_map_"):
                continue
            ds_map = json.loads(zf.read(name))
            floor_num = ds_map["floor_number"]
            fn = str(floor_num)
            dxf_measurements = _read_floor_measurements(zf, ds_map)
            source_map_count += 1

            # Compare each source_map entry
            for entry in ds_map.get("entries", []):
                dim_id = entry.get("dim_id", "")
                expected_mm = float(entry.get("expected_mm", 0))
                tolerance_mm = float(entry.get("tolerance_mm", 1.0))
                actual_mm = dxf_measurements.get(dim_id)

                assert actual_mm is not None, (
                    f"Floor {fn}: dim_id '{dim_id}' from source map "
                    f"not found in DXF DIMENSION XDATA"
                )
                assert math.isclose(actual_mm, expected_mm, abs_tol=tolerance_mm), (
                    f"Floor {fn}: {dim_id} measurement mismatch: "
                    f"expected {expected_mm:.3f}mm, got {actual_mm:.3f}mm "
                    f"(tolerance {tolerance_mm:.3f}mm)"
                )
        assert source_map_count == len(inp.dxf_composition.floors)


# ═══════════════════════════════════════════════════════════════════════
# C3: 4-Way Drift Detection
# ═══════════════════════════════════════════════════════════════════════


class TestC3FourWayDrift:
    """4-way drift: source_map / DXF / PDF / XLSX consistency."""

    def test_floor_pdf_dimension_drift_from_source(self) -> None:
        """No dimension drift > tolerance between any artifact pair."""
        inp = _make_boq_input()
        from tests.helpers.document_source import floor_sources
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(inp))
        source_maps, floor_models = floor_sources(inp)
        assert set(source_maps) == set(floor_models) == {"1", "2"}
        assert verify_pdf_overall_dimensions(pdf.content, source_maps, list(source_maps), floor_models) == []

        import pymupdf

        with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
            overall, = [row for row in source_maps["1"]["entries"]
                        if row["dim_id"] == "floor-1-overall-width"]
            labels = document[0].search_for(f"{overall['expected_mm']:.0f} mm")
            assert len(labels) == 1
            document[0].add_redact_annot(labels[0])
            document[0].apply_redactions()
            corrupted_pdf = document.tobytes()
        errors = verify_pdf_overall_dimensions(corrupted_pdf, source_maps, list(source_maps), floor_models)
        assert "Floor 1: PDF overall dimension width label/stroke/scale does not match source" in errors

    def test_four_way_drift_with_xlsx_trace_data(self) -> None:
        """4-way drift with XLSX Trace data detects source↔XLSX drift.

        Creates XLSX rows with Trace dim_id:quantity pairs and verifies
        that verify_four_way_drift detects mismatches.
        """
        inp = _make_boq_input()
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(inp))
        zf = zipfile.ZipFile(io.BytesIO(result.content))

        # Get dim_source_map
        ds_map_path = next(
            (n for n in zf.namelist() if n.startswith("proofs/dim_source_map_")),
            None,
        )
        assert ds_map_path is not None, "No dim_source_map found in ZIP"
        ds_map = json.loads(zf.read(ds_map_path))
        entries = ds_map.get("entries", [])
        assert len(entries) >= 1, "Expected at least 1 source_map entry"

        # Build XLSX Trace data: match source_map value_m for some dim_ids,
        # and deliberately mismatch others to confirm drift detection.
        xlsx_quantities: dict[str, float] = {}
        mismatched_dim_id: str | None = None
        for entry in entries:
            dim_id = entry.get("dim_id", "")
            value_m = float(entry.get("value_m", 0))
            if value_m > 0:
                if mismatched_dim_id is None:
                    # Deliberately use a wrong quantity to trigger drift
                    xlsx_quantities[dim_id] = value_m * 10.0
                    mismatched_dim_id = dim_id
                else:
                    xlsx_quantities[dim_id] = value_m

        assert mismatched_dim_id is not None, "No dim_id with value_m>0 found"

        dxf_measurements = _read_floor_measurements(zf, ds_map)

        # Get dim_label_map for PDF labels
        dim_label_path = ds_map_path.replace(
            "dim_source_map", "dim_label_map"
        )
        dlm = json.loads(zf.read(dim_label_path))
        pdf_labels = {entry["dim_id"]: float(entry["label_text"]) for entry in dlm["entries"]}
        assert set(pdf_labels) == set(dxf_measurements)

        # Run 4-way drift WITH xlsx_quantities
        baseline = verify_four_way_drift(
            ds_map, dxf_measurements, pdf_labels,
            xlsx_quantities={entry["dim_id"]: float(entry["value_m"]) for entry in entries},
            tolerance=0.005, tolerance_mm=1.0,
        )
        assert baseline["drifts"] == []
        drift_result = verify_four_way_drift(
            ds_map,
            dxf_measurements,
            pdf_labels,
            xlsx_quantities=xlsx_quantities,
            tolerance=0.005,
            tolerance_mm=1.0,
        )

        # We expect at least one source_map_vs_xlsx drift (the mismatched dim_id)
        xlsx_drifts = [
            d for d in drift_result["drifts"]
            if "xlsx" in d.get("pair", "")
        ]
        assert len(xlsx_drifts) == 1 and drift_result["drifts"] == xlsx_drifts, (
            f"Expected exactly the one changed XLSX dimension, got {len(xlsx_drifts)}. "
            f"All drifts: {drift_result['drifts']}"
        )
        # Confirm the drift mentions the mismatched dim_id
        drift_dim_ids = {d["dim_id"] for d in xlsx_drifts}
        assert drift_dim_ids == {mismatched_dim_id}, (
            f"Expected mismatched dim_id '{mismatched_dim_id}' in XLSX drifts, "
            f"got dim_ids: {drift_dim_ids}"
        )

        zf.close()


# ═══════════════════════════════════════════════════════════════════════
# C4: Cross-artifact consistency checks
# ═══════════════════════════════════════════════════════════════════════


class TestC4CrossArtifactConsistency:
    """Full cross-artifact verifier: PASS on valid, FAIL on drift."""

    def test_cross_artifact_verdict_needs_pdf_on_valid_dxf_output(self) -> None:
        """A valid DXF-only package cannot claim cross-artifact PASS."""
        inp = _make_boq_input()
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(inp))
        report = cross_artifact_verify(result.content)
        assert report["verdict"] == "NEEDS_EVIDENCE", (
            "DXF-only cross-artifact verification must remain NEEDS_EVIDENCE: "
            f"{report['errors'][:3]}"
        )

    def test_cross_artifact_verdict_fails_on_drift(self) -> None:
        """Inject drift into dim_source_map, verifier returns FAIL with dim_id."""
        inp = _make_boq_input()
        gen = DXFGenerator()
        result = asyncio.run(gen.generate(inp))

        # Manually tamper: read ZIP, modify a dim_source_map entry's expected_mm
        buf = io.BytesIO(result.content)
        with zipfile.ZipFile(buf, "r") as zf_read:
            all_files = {n: zf_read.read(n) for n in zf_read.namelist()}

        tampered = io.BytesIO()
        with zipfile.ZipFile(tampered, "w") as zf_write:
            for name, data in all_files.items():
                if name.startswith("proofs/dim_source_map_"):
                    ds_map = json.loads(data)
                    for entry in ds_map.get("entries", []):
                        # Drastically change expected_mm to force FAIL
                        entry["expected_mm"] = entry.get("expected_mm", 0) * 1000.0
                    zf_write.writestr(name, json.dumps(ds_map, indent=2))
                else:
                    zf_write.writestr(name, data)

        report = cross_artifact_verify(tampered.getvalue())
        assert report["verdict"] == "FAIL", (
            "Cross-artifact verifier should FAIL on tampered dim_source_map"
        )
        # Should report at least one error mentioning measurement mismatch
        error_text = " ".join(report["errors"]).lower()
        assert any(term in error_text for term in ("measurement", "mismatch", "drift")), (
            f"Errors should mention measurement mismatch: {report['errors'][:3]}"
        )


class TestNegativeRegressionR6:
    """Regression tests for Round 6 review fixes:
    - missing/empty dxf_file
    - missing dim_label_map proof
    - BOQ XLSX present but no Trace column
    """

    def test_verifier_fails_on_empty_dxf_file(self) -> None:
        """R6 CRITICAL 1: Empty dxf_file in manifest must cause FAIL."""
        from app.services.generators.cross_artifact_verifier import cross_artifact_verify

        gen = DXFGenerator()
        result = asyncio.run(gen.generate(_make_boq_input()))
        buf = io.BytesIO(result.content)
        with zipfile.ZipFile(buf, "r") as zf:
            bundle = {n: zf.read(n) for n in zf.namelist()}

        # Tamper manifest: clear dxf_file for floor 1
        manifest = json.loads(bundle["manifest.json"])
        manifest["floors"][0]["dxf_file"] = ""

        # Rebuild bundle with tampered manifest
        bundle["manifest.json"] = json.dumps(manifest).encode()

        report = cross_artifact_verify(bundle)
        assert report["verdict"] == "FAIL"
        assert any("dxf_file" in e and ("missing" in e.lower() or "empty" in e.lower()) for e in report["errors"]), (
            f"Expected dxf_file error: {report['errors'][:3]}"
        )

    def test_verifier_fails_on_missing_dim_label_map_proof(self) -> None:
        """R6 CRITICAL 3: Missing dim_label_map proof must cause FAIL."""
        from app.services.generators.cross_artifact_verifier import cross_artifact_verify

        gen = DXFGenerator()
        result = asyncio.run(gen.generate(_make_boq_input()))
        buf = io.BytesIO(result.content)
        with zipfile.ZipFile(buf, "r") as zf:
            bundle = {n: zf.read(n) for n in zf.namelist()}

        # Remove dim_label_map proof references from manifest
        manifest = json.loads(bundle["manifest.json"])
        for floor in manifest["floors"]:
            if "dim_label_map" in floor.get("proofs", {}):
                del floor["proofs"]["dim_label_map"]
            if "dim_label_map" in floor.get("proof_hashes", {}):
                del floor["proof_hashes"]["dim_label_map"]
        bundle["manifest.json"] = json.dumps(manifest).encode()

        report = cross_artifact_verify(bundle)
        assert report["verdict"] == "FAIL"
        assert any("dim_label_map" in e for e in report["errors"]), (
            f"Expected dim_label_map error: {report['errors'][:3]}"
        )

    def test_verdict_includes_failed_checks(self) -> None:
        """R6 WARNING 6: Checks with pass=False must cause FAIL even if errors list is empty initially."""
        from app.services.generators.cross_artifact_verifier import cross_artifact_verify

        gen = DXFGenerator()
        result = asyncio.run(gen.generate(_make_boq_input()))
        buf = io.BytesIO(result.content)
        with zipfile.ZipFile(buf, "r") as zf:
            bundle = {n: zf.read(n) for n in zf.namelist()}

        # Valid DXF-only bundle still needs the real floor-plan PDF.
        report = cross_artifact_verify(bundle, skip_verdict_proof_check=True)
        assert report["verdict"] == "NEEDS_EVIDENCE", (
            f"DXF-only bundle should need PDF evidence: {report['errors'][:3]}"
        )
