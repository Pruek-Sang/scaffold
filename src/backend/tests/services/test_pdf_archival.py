"""Actual-engine PDF/A conversion, independent validation and lossless ink controls."""
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import zipfile

import pymupdf
from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject
import pytest

from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.sld_generator import SLDGenerator
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from tests.helpers.pdfa_validator import validate_pdfa_file
from tests.helpers.report_panel_cad import recompute_panel_input
from app.services.generators.electrical_models import build_electrical_models
from tests.helpers.report_sld_pdf import verify_sld_values, sld_cap_metrics
from tests.helpers.report_pump_roles import verify_pump_arithmetic
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.pump_calculation_model import build_pump_calculation_model, PumpCalculationModelError
from tests.semantic.test_future_document_quality import captured_pdf_source


@pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
@pytest.mark.parametrize("dated", [False, True], ids=["generated", "design-source"])
def test_actual_project_package_cover_is_archival(audience, dated, tmp_path):
    from datetime import datetime, timezone
    from uuid import uuid5

    from app.services.generators.artifact_render import artifact_render_scope
    from app.services.package_bundles import _generate_cover_pdf
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = captured_pdf_source(raw)
    before = asdict(source)
    stamp = datetime(2026, 12, 12, 17, 3, tzinfo=timezone.utc) if dated else None
    with artifact_render_scope(stamp, uuid5(source.design_run_id, f"scaffold-package/{audience}")):
        content = _generate_cover_pdf(source.project_name, source.project_code, audience, source.design_run_id)
    path = tmp_path / f"{audience}-cover.pdf"
    path.write_bytes(content)
    validate_pdfa_file(path)
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(BytesIO(content)))
    writer.pages[0].pop(NameObject("/Group"))
    stream = BytesIO()
    writer.write(stream)
    original = stream.getvalue()
    with pymupdf.open(stream=original, filetype="pdf") as implicit, pymupdf.open(stream=content, filetype="pdf") as explicit:
        assert implicit[0].get_text("rawdict") == explicit[0].get_text("rawdict")
        assert implicit[0].get_drawings() == explicit[0].get_drawings()
    # The source lacked a valid blending colour space. Compare archival ink
    # against an independently declared RGB group, not that undefined state.
    writer.pages[0][NameObject("/Group")] = DictionaryObject({
        NameObject("/S"): NameObject("/Transparency"),
        NameObject("/CS"): NameObject("/DeviceRGB"), NameObject("/I"): BooleanObject(True),
    })
    stream = BytesIO()
    writer.write(stream)
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as rgb, pymupdf.open(stream=content, filetype="pdf") as archived:
        assert rgb[0].get_pixmap().samples == archived[0].get_pixmap().samples, "PDFA_COVER_RGB_RENDER_CHANGED"
    with pymupdf.open(path) as document:
        assert len(document) == 1
        text = " ".join(document[0].get_text().split())
        assert source.project_name in text and source.project_code in text
        assert str(source.design_run_id)[:8] in text
        assert f"{audience.title()} Pack" in text and "PRELIMINARY" in text
        assert "SCAFFOLD" in text and "วิศวกร" in text
        recipients = {"owner": "เจ้าของบ้าน", "engineer": "วิศวกร", "contractor": "ผู้รับเหมา"}
        assert [key for key, name in recipients.items() if f"ชุดเอกสารสำหรับ{name}" in text] == [audience]
        assert f"รหัสโครงการ {source.project_code}" in text
        assert f"รอบออกแบบ {str(source.design_run_id)[:8]}" in text
        assert "แบบเบื้องต้น" in text and "ห้ามใช้ก่อสร้าง" in text
        if dated:
            assert "เวลาอ้างอิงของแบบ 2026-12-12 17:03 UTC" in text
            assert "เวลาสร้างเอกสาร" not in text
        else:
            assert "เวลาสร้างเอกสาร" in text and "เวลาอ้างอิงของแบบ" not in text
        page = document[0]
        watermark, = page.search_for("PRELIMINARY")
        header_bottom = max(
            shape["rect"].y1 for shape in page.get_drawings() if shape["rect"].width >= page.rect.width - 1
        )
        footer, = page.search_for("เอกสารนี้จัดทำโดยระบบ")
        assert header_bottom < watermark.y0 < watermark.y1 < footer.y0
    assert asdict(source) == before and fixture.read_bytes() == raw


@pytest.mark.parametrize("code", ["AUDIT-PACK", "VALIDATION-REPORT", "CALC-APPENDIX", "CAD-ASSUMPTIONS"])
def test_review_and_cad_support_pdfs_archive_actual_source(code, tmp_path):
    from app.services.generators.audit_pack_generator import (
        AuditPackInput, AuditPackPDFGenerator, SimpleReviewPDFGenerator,
    )
    from app.services.generators.cad_package_contract import build_cad_package_contract
    from app.services.generators.cad_package_support import build_assumptions_and_gaps_pdf

    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_api_expanded_20261106.zip"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "086865e437b4cacde1e598cdaf825f0b69ded7c04bc510ed07c7c64e4ae05e14"
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        model = json.loads(archive.read("proofs/drawing_set_model.json"))
        gaps = json.loads(archive.read("proofs/engineering_gaps.json"))
    before = json.dumps(model, sort_keys=True), json.dumps(gaps, sort_keys=True)
    counts = model["validation"]["counts"]
    rows = [{"source_inventory": key, "count": value} for key, value in sorted(counts.items())]
    project_name = "โครงการตรวจแบบ " + model["lineage"]["project_id"]
    if code == "AUDIT-PACK":
        content = AuditPackPDFGenerator().generate(AuditPackInput(
            project_code=model["lineage"]["project_id"], project_name=project_name,
            spec_version=1, design_run_id=model["lineage"]["design_run_id"],
            validation_summary=counts, export_list=rows,
        ))
    elif code == "CAD-ASSUMPTIONS":
        contract = build_cad_package_contract(model)
        content = build_assumptions_and_gaps_pdf(contract, gaps)
    else:
        title = {"VALIDATION-REPORT": "Validation Report", "CALC-APPENDIX": "Calculation Appendix"}[code]
        content = SimpleReviewPDFGenerator().generate(title=title, project_name=project_name, rows=rows)
    path = tmp_path / f"{code}.pdf"
    path.write_bytes(content)
    validate_pdfa_file(path)
    with pymupdf.open(path) as document:
        text = " ".join(" ".join(page.get_text().split()) for page in document)
        if code == "CAD-ASSUMPTIONS":
            body, separator, appendix = text.partition("Technical reference")
            assert not any(key in body for key in (
                "main_breaker_type", "main_breaker_poles", "bus_rating_a", "usable_ways", "module_capacity",
            ))
            assert separator and "รายการ" in body
            assert all("NOT FOR CONSTRUCTION" in page.get_text() for page in document)
            assert contract.drawing_model_hash in appendix
            for value in model["lineage"].values():
                assert str(value) not in body
                assert str(value) in appendix
            for gap in gaps["gaps"]:
                assert gap["code"] not in body and gap["code"] in appendix
            assert "NEEDS_ENGINEER_INPUT" not in body and "needs_data" not in body
            for page in document:
                for word in page.get_text("words"):
                    assert word[0] >= 30 and word[2] <= page.rect.width - 30
            for value in model["lineage"].values():
                assert str(value) in text
            for gap in gaps["gaps"]:
                assert gap["code"] in text
            assert "NOT FOR CONSTRUCTION" in text
        else:
            assert project_name in text
            for key, value in counts.items():
                assert f"{key} {value}" in text
        for page in document:
            assert tuple(page.rect) == pytest.approx((0., 0., 595.2756, 841.8898), abs=0.001)
            for font in page.get_fonts(full=True):
                if font[1] in {"Type1", "TrueType", "Type0"} and "Sarabun" in font[3]:
                    assert document.extract_font(font[0])[3], (code, font)
    assert before == (json.dumps(model, sort_keys=True), json.dumps(gaps, sort_keys=True))
    assert fixture.read_bytes() == raw


@pytest.mark.asyncio
async def test_actual_pump_calculation_remains_traceable_with_unapproved_geometry(tmp_path):
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = captured_pdf_source(raw)
    before = asdict(source)
    assert source.calc_results["sanitary"]["source_status"] == "derived_preliminary"
    assert source.house_ledger["sanitary"]["source_status"] == "needs_data"
    model = build_pump_calculation_model(source)
    result = await PumpCalcGenerator().generate(source)
    path = tmp_path / "actual-source-PUMP-CALC.pdf"
    path.write_bytes(result.content)
    validate_pdfa_file(path)
    with pymupdf.open(path) as document:
        verify_pump_arithmetic(document, model, source)
        printed = " ".join(" ".join(page.get_text().split()) for page in document)
        assert "P = (rho · g · Q · H) / eta" in printed and "\x00" not in printed
        assert model.source_status == source.calc_results["sanitary"]["source_status"]
        assert model.engineer_review_required
        assert any("GEOMETRY SOURCE STATUS: needs_data" in note for note in model.source_notes)
        for note in model.source_notes:
            assert " ".join(note.split()) in printed
    assert asdict(source) == before and fixture.read_bytes() == raw


@pytest.mark.parametrize("case", ["promoted_status", "coherent_override", "ledger_only"])
def test_pump_source_scope_controls_do_not_promote_or_change_hydraulic_truth(case):
    from copy import deepcopy
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    source = captured_pdf_source(fixture.read_bytes())
    calc = source.calc_results["sanitary"]
    if case == "promoted_status":
        calc["source_status"] = "needs_data"
        source.house_ledger["sanitary"]["source_status"] = "engineer_verified"
        with pytest.raises(PumpCalculationModelError, match="source_status='needs_data'"):
            build_pump_calculation_model(source)
    elif case == "coherent_override":
        ledger = source.house_ledger["sanitary"]
        ledger["source_status"] = calc["source_status"]
        ledger["pump_basis"] = deepcopy(calc["pump_basis"])
        ledger["pump_basis"]["head_m"] += 1.
        ledger["pump_power_w"] = calc["pump_power_w"] * ledger["pump_basis"]["head_m"] / calc["pump_basis"]["head_m"]
        with pytest.raises(PumpCalculationModelError, match="conflicting hydraulic source"):
            build_pump_calculation_model(source)
    else:
        source.house_ledger["sanitary"] = deepcopy(calc)
        source.calc_results["sanitary"] = {}
        model = build_pump_calculation_model(source)
        assert model.daily_demand_l == calc["daily_demand_l"]
        assert model.pump_power_w == calc["pump_power_w"]
        assert model.source_status == calc["source_status"]


@pytest.mark.asyncio
@pytest.mark.parametrize("long_identifier", [False, True])
async def test_captured_sld_identifier_uses_readable_measured_columns(long_identifier, tmp_path):
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = captured_pdf_source(raw)
    target = next(circuit for circuit in source.calc_results["electrical"]["circuits"]
                  if any(len(word) == 36 for word in circuit["description"].split()))
    original_word = next(word for word in target["description"].split() if len(word) == 36)
    if long_identifier:
        target["description"] = target["description"].replace(original_word, original_word + "-" + original_word)
        for circuit in source.house_ledger["electrical"]["circuits"]:
            if circuit["circuit_id"] == target["circuit_id"]:
                circuit["description"] = target["description"]
    before = asdict(source)
    topology, _ = build_electrical_models(source)
    result = await SLDGenerator().generate(source)
    path = tmp_path / "actual-source-SLD.pdf"
    path.write_bytes(result.content)
    validate_pdfa_file(path)
    expected_paper = (841., 594.)  # Preserve the unbroken source ID and two legible bus rows.
    assert result.metadata["diagram_row_count"] == 2 and result.metadata["diagram_sheet_count"] == 1
    assert tuple(result.metadata["paper_size_mm"]) == pytest.approx(expected_paper, abs=1e-8)
    with pymupdf.open(path) as document:
        verify_sld_values(document, topology, source.calc_results["electrical"], paper_size_mm=expected_paper)
        metrics = sld_cap_metrics(document, topology)
        assert all(row["declared_cap_height_mm"] >= 2.5 and row["inside_page"] for row in metrics)
        text = " ".join(page.get_text() for page in document)
        assert " ".join(target["description"].split()) in " ".join(text.split())
        # Read type and VA in the target branch's physical bay, independent of the schedule.
        target_labels = [row for row in metrics if row["circuit_id"] == target["circuit_id"]
                         and row["role"] in {"diagram_load", "diagram_type", "diagram_va"}]
        assert len(target_labels) == 3 and len({row["page"] for row in target_labels}) == 1
        assert {row["role"]: row["text"] for row in target_labels} == {
            "diagram_load": f"LOAD {target['circuit_id']}",
            "diagram_type": target["load_type"],
            "diagram_va": f"{target['load_va']:g} VA",
        }
    assert asdict(source) == before and fixture.read_bytes() == raw


@pytest.mark.asyncio
@pytest.mark.parametrize("repeat", [1, 300])
async def test_actual_roof_notes_continue_without_losing_source_or_scale(repeat, tmp_path):
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = captured_pdf_source(raw)
    roof = source.geometry_data.roof_planes[0]
    if repeat > 1:
        roof.gaps = [*roof.gaps, " ".join([roof.gaps[0]] * repeat)]
    before = asdict(source)
    result = await RoofPlanGenerator().generate(source)
    path = tmp_path / "actual-A7.pdf"
    path.write_bytes(result.content)
    validate_pdfa_file(path)
    mm = 72. / 25.4
    with pymupdf.open(path) as document:
        assert len(document) == result.metadata["sheet_count"]
        if repeat == 1:
            assert len(document) == 1
        else:
            assert len(document) >= 2
        assert f"run-{source.design_run_id}" in document.metadata["subject"]
        text = " ".join(page.get_text() for page in document)
        normalized = " ".join(text.split())
        for current in source.geometry_data.roof_planes:
            solved = current.solved_geometry
            assert f"PLAN AREA {solved['plan_area_m2']:.2f}m2 / ROOF AREA {solved['surface_area_m2']:.2f}m2" in normalized
            for code in set(current.gaps) | set(solved["gaps"]):
                if len(code.split()) < 2:
                    assert code.replace("_", " ") in normalized
        if repeat > 1:
            assert normalized.count(roof.gaps[0].replace("_", " ")) >= repeat
        overview = document[0]
        scale = int(re.search(r"SCALE 1:(\d+)", overview.get_text())[1])
        # Inspect serialized operands, not MuPDF's float32 page-coordinate boxes.
        operators = PdfReader(path).pages[0].get_contents().operations
        rectangles = [values for values, operator in operators if operator == b"re"]
        bars = [tuple(map(float, rect)) for rect in rectangles
                if abs(float(rect[2]) - 1000. / scale * mm) < 1e-5
                and abs(float(rect[3]) - 3.2 * mm) < 1e-5]
        assert len(bars) == 5
        bars.sort()
        assert all(abs(left[0] + left[2] - right[0]) < 1e-4 and left[1] == right[1]
                   for left, right in zip(bars, bars[1:]))
        continuation_rows = []
        for index, page in enumerate(document):
            spans = [span for block in page.get_text("dict")["blocks"] if block["type"] == 0
                     for line in block["lines"] for span in line["spans"] if span["text"].strip()]
            assert spans and all(span["size"] >= 10.0 for span in spans)
            assert all(page.rect.contains(pymupdf.Rect(span["bbox"])) for span in spans)
            if index:
                assert "ROOF SOURCE NOTES" in page.get_text() and "NTS" in page.get_text()
                assert f"REF: {str(source.design_run_id)[:8].upper()}" in page.get_text()
                assert str(source.design_run_id) not in page.get_text()
                body = sorted((pymupdf.Rect(span["bbox"]) for span in spans), key=lambda r: r.y0)
                assert all(a.y1 < b.y0 for a, b in zip(body, body[1:])), "A7_CONTINUATION_TEXT_ROWS_OVERLAP"
                continuation_rows.append(len(body) - 3)  # exclude heading and two footer lines
        if len(continuation_rows) > 1:
            assert continuation_rows[-1] >= continuation_rows[-2] / 2, "A7_SPARSE_LAST_NOTE_SHEET"
    assert asdict(source) == before and fixture.read_bytes() == raw


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_real_sld_archival_preserves_each_page_and_source(phase_count, tmp_path):
    source = await recompute_panel_input(phase_count)
    before = asdict(source)
    raw = (await SLDGenerator().generate(source)).content
    converted = finalize_archival_pdf(raw)
    path = tmp_path / f"SLD-{phase_count}P.pdf"
    path.write_bytes(converted)
    validate_pdfa_file(path)
    original, current = pymupdf.open(stream=raw, filetype="pdf"), pymupdf.open(stream=converted, filetype="pdf")
    with original, current:
        assert len(original) == len(current) >= 2
        for a, b in zip(original, current, strict=True):
            assert a.rect == b.rect and a.rotation == b.rotation
            assert a.get_text("rawdict") == b.get_text("rawdict")
            assert a.get_drawings() == b.get_drawings()
            assert a.get_links() == b.get_links()
            first, second = a.get_pixmap(), b.get_pixmap()
            assert (first.width, first.height) == (second.width, second.height)
            assert sha256(first.samples).digest() == sha256(second.samples).digest(), "PDFA_RENDER_CHANGED"
    assert before == asdict(source)
    (tmp_path / "content-proof.json").write_text(json.dumps({"phase_count": phase_count,
        "original_sha256": sha256(raw).hexdigest(), "archival_sha256": sha256(converted).hexdigest(),
        "all_page_text_vectors_pixels_equal": True}), encoding="utf-8")


@pytest.mark.asyncio
@pytest.mark.parametrize("missing", ["/Metadata", "/OutputIntents", "/FontFile2"])
async def test_independent_validator_rejects_removed_archival_obligation(missing, tmp_path):
    source = await recompute_panel_input(3)
    raw = finalize_archival_pdf((await SLDGenerator().generate(source)).content)
    original = tmp_path / "actual-positive.pdf"
    original.write_bytes(raw)
    validate_pdfa_file(original)
    writer = PdfWriter(clone_from=PdfReader(BytesIO(raw)))
    if missing == "/FontFile2":
        fonts = writer.pages[0]["/Resources"]["/Font"]
        descriptor = next(font.get_object()["/FontDescriptor"] for font in fonts.values()
                          if "/FontDescriptor" in font.get_object())
        del descriptor[NameObject(missing)]
    else:
        del writer.root_object[NameObject(missing)]
    path = tmp_path / "altered-actual-pdf-negative.pdf"
    writer.write(path)
    with pytest.raises(AssertionError, match="PDFA_NONCOMPLIANT"):
        validate_pdfa_file(path)
    assert original.read_bytes() == raw


@pytest.mark.parametrize("existing_identity", [False, True])
def test_archival_preserves_or_derives_deterministic_trailer_identity(existing_identity):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=300)
    if existing_identity:
        writer.generate_file_identifiers()
    stream = BytesIO()
    writer.write(stream)
    original = stream.getvalue()
    before = PdfReader(BytesIO(original), strict=True)
    if existing_identity:
        expected = [item.original_bytes for item in before.trailer["/ID"]]
    else:
        assert "/ID" not in before.trailer
        expected = [sha256(original).digest()[:16]] * 2
    content = finalize_archival_pdf(original)
    assert finalize_archival_pdf(original) == content
    after = PdfReader(BytesIO(content), strict=True)
    assert [item.original_bytes for item in after.trailer["/ID"]] == expected
    assert after.pages[0].mediabox == before.pages[0].mediabox
    assert after.pages[0].cropbox == before.pages[0].cropbox
