"""Unit tests verifying TO-ANTIGRAVITY review fixes A1-A5 and RD-xx / RC-xx storm drainage BOQ pricing."""

from __future__ import annotations

from decimal import Decimal
import io
from uuid import uuid4

from openpyxl import load_workbook
import pytest
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.boq_budget import build_budget
from app.services.calculators.engineering_adjudication_register import (
    build_cross_file_reconciliation,
    build_engineer_adjudication_packets,
)
from app.services.calculators.estimate_reference import preliminary_price_data
from app.services.calculators.public_price_reference import bundled_snapshot, unbilled_price_snapshot
from app.services.generators.base import GeneratorInput
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.unbilled_work import unbilled_work
from app.services.price_review import verify_budget
from tests.unit.test_phase28i_estimate_review import sample


def _make_pdf_with_text(text: str, subject: str) -> bytes:
    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf)
    c.setSubject(subject)
    c.drawString(40, 750, text)
    c.save()
    return buf.getvalue()


def _base_input() -> GeneratorInput:
    return GeneratorInput(
        project_id=uuid4(),
        project_name="โครงการทดสอบทวนผล A1-A5",
        project_code="AGY-REV",
        design_run_id=uuid4(),
        spec_version=1,
        spec_id=uuid4(),
        export_id=uuid4(),
        rooms=[
            {"id": "rm-park", "name": "Carport", "room_type": "parking"},
            {"id": "rm-liv", "name": "Living", "room_type": "living"},
        ],
        calc_results={
            "civil": {
                "civil_v2": {
                    "profile": {
                        "materials": {"main_rebar_grade": "SD40", "tie_rebar_grade": "SR24", "fc_mpa": 23.54, "fy_main_mpa": 390, "fy_tie_mpa": 235},
                        "soil": {"bearing_capacity_kpa": 35.0, "source_status": "profile_assumed"},
                        "seismic": {"province": "กรุงเทพมหานคร", "status": "EXEMPT_LOW_RISE_HOUSE"},
                    },
                    "foundations": [
                        {"footing_code": "PC1", "foundation_type": "pile_cap", "pile_count": 4, "pile_diameter_mm": 220.0},
                    ],
                    "rebar_takeoff": {
                        "rebar_rows": [
                            {"no": 1, "member_id": "C-A1-F1", "category": "column", "element": "C-A1-F1 Column Main (DB16)", "size_mm": 16, "length_m": 3.80, "qty": 4, "weight_kg": 24.02, "grade": "SD40", "remark": "vertical"},
                        ],
                        "summary": {"total_rebar_kg": 24.02},
                    },
                }
            },
            "electrical": {
                "main_breaker_a": 50,
                "total_demand_w": 8400,
                "circuits": [{"circuit_id": "C-03", "load_type": "receptacle", "connected_load_va": 1800}],
                "coordination_devices": [
                    {"id": "rcpt-ext-1", "label": "R-CP1", "device_type": "receptacle", "room_id": "rm-park", "x_m": 1.2, "y_m": 1.5},
                    {"id": "rcpt-int-1", "label": "R-LV1", "device_type": "receptacle", "room_id": "rm-liv", "x_m": 4.0, "y_m": 3.0},
                ],
            },
        },
        boq_items=[],
        spec_json={
            "architecture_geometry": {
                "floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.50}],
                "rooms": [
                    {"id": "rm-park", "name": "Carport", "room_type": "parking"},
                    {"id": "rm-liv", "name": "Living", "room_type": "living"},
                ],
                "walls": [{"id": "w1", "floor_id": "f1", "thickness_m": 0.15}],
                "openings": [],
                "ancillary_geometry": {
                    "foundations_v2": [
                        {"footing_code": "PC1", "foundation_type": "pile_cap", "pile_count": 4, "pile_diameter_mm": 220.0},
                    ],
                    "roof_structure_v2": {
                        "ring_beams": [
                            {
                                "code": "RB-01",
                                "beam_id": "rb-01",
                                "columns": ["C-A1", "C-B1"],
                                "clear_mm": 3800.0,
                                "half_mm": 100.0,
                                "top_mm": 3400.0,
                                "bottom_mm": 3050.0,
                                "start_mm": [0.0, 0.0],
                                "end_mm": [4000.0, 0.0],
                                "design": {
                                    "width_mm": 200, "depth_mm": 350, "bar_mm": 12,
                                    "bars_each_face": 2, "link_mm": 6, "link_pitch_mm": 150,
                                    "cover_mm": 25, "callout": "บน 2-DB12 ล่าง 2-DB12 RB6@150",
                                    "passed": True, "ratio": 0.62,
                                },
                            }
                        ],
                        "gables": [],
                        "seats": [],
                    },
                },
            }
        },
    )


def test_x2_beam_soffit_and_drift_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.calculators import engineering_adjudication_register as register

    inp = _base_input()
    geom = inp.spec_json["architecture_geometry"]
    geom.update(floors=[{"id": "f2"}], openings=[{"id": "w"}])
    row = {"type": "window", "number": "W207", "lintel": None, "over": {"beam": "RB-02", "clear_mm": 133}}
    monkeypatch.setattr(register, "opening_details", lambda _: [row])
    check = register._check_ref01(inp)
    assert check["outcome"] == "WARNING" and "W207 ใช้ท้องคาน RB-02 อุด 133 มม." in check["reason"]
    assert "ขาดผลคำนวณ" not in check["reason"]
    assert register.cross_file_table_rows([check])[0][-1].startswith("ต้องทวน")
    row["over"] = {"beam": "RB-02", "clear_mm": -10}
    assert register._check_ref01(inp)["outcome"] == "FAIL"
    for over in (None, {"beam": "RB-02", "clear_mm": 150}):
        row["over"] = over
        assert "ขาดผลคำนวณทับหลัง W207" in register._check_ref01(inp)["reason"]

    inp.calc_results["civil"]["civil_v2"]["lateral_analysis"] = {
        "failed": [], "sliding": {"passed": True},
        "storeys": [{"storey": 2, "axis": axis, "wind_drift_ratio": ratio} for axis, ratio in (("X", 265), ("Y", 276))],
    }
    drift = register._check_ref22(inp)
    assert drift["outcome"] == "FAIL" and "เกินเกณฑ์ทวน 2" in drift["val_b"]
    assert "ยังไม่ได้ตรวจ" in drift["val_b"]
    assert all(text in drift["reason"] for text in ("h/265", "h/276", "แผ่นดินไหว"))


def test_decision_references_match_the_house_and_cross_wall_section(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.calculators import engineering_adjudication_register as register

    data = _base_input()
    geom = data.spec_json["architecture_geometry"]
    geom["openings"] = [{"id": "door"}]
    rows = [{"number": "D101", "wall_mm": 150, "lintel": {
        "design": {"code": "L1", "section_mm": [100, 150]}, "post": {"code": "P1", "section_mm": [100, 150]}}},
        {"number": "D102", "wall_mm": 150, "lintel": {"design": {"code": "L5", "section_mm": [150, 400]}}}]
    monkeypatch.setattr(register, "opening_details", lambda _: rows)
    electrical = data.calc_results["electrical"]
    electrical["voltage_ln"] = 230
    electrical["circuits"][0].update(connected_load_va=1260, poles=1, breaker_a=6)
    for arch, excluded in (("SC-1F-MUJI", {1, 2, 6, 7, 9, 10, 13}), ("SC-2F-HIP", {3, 4, 5})):
        geom["pilot_layout"] = {"archetype_id": arch}
        refs = {p["id"]: p["reference"] for p in build_engineer_adjudication_packets(data)}
        assert {i for i in range(1, 14) if "ไม่ใช้กับแบบ" in refs[f"REF30-{i:02d}"]} == excluded
        assert "P1 150 / ผนัง 150 มม. ต่าง +0 มม." in refs["REF27"]
        assert "L1 100 / ผนัง 150 มม. ต่าง +50 มม." in refs["REF27"]
        assert "ยังไม่ระบุขนาดสายเมน" in refs["REF30-08"]
        assert ("D102" in refs["REF30-04"]) == ("MUJI" in arch)
        assert "C-03" in refs["REF39"] and "120 VA" in refs["REF39"]
        if "HIP" in arch:
            assert "RB-07 ไม่พบใน Run นี้" in refs["REF30-02"]
        assert ("50 A" in refs["REF30-07"]) == ("HIP" in arch)


def test_a1_a2_a3_honest_not_checked_and_real_ifc_pdf_reads():
    inp = _base_input()
    # 1. Without rendered artifacts: REF02 and REF20 MUST be NOT_CHECKED (never PASS!).
    checks = {c["ref"]: c for c in build_cross_file_reconciliation(inp)}
    assert checks["REF02"]["outcome"] == "NOT_CHECKED"
    assert checks["REF20"]["outcome"] == "NOT_CHECKED"

    # 2. A1 (REF31): Counts real exterior/carport receptacles (1 in Carport, not 0!) and never claims IP55 is already specified.
    packets = {p["id"]: p for p in build_engineer_adjudication_packets(inp)}
    assert "1 จุด" in packets["REF31"]["reference"]
    assert "R-CP1" in packets["REF31"]["reference"]
    assert "รอวิศวกรระบุชนิดกันน้ำ" in packets["REF31"]["reference"]
    assert "IP55" not in packets["REF31"]["reference"]
    # All 13 REF30 rows exist individually
    assert sum(1 for k in packets if k.startswith("REF30-")) == 13

    # 3. With real BIM-MODEL IFC text and matching/mismatching A6 & X3 PDFs:
    subject = f"SCAFFOLD-RUN:TEST:v1:run-{inp.design_run_id}:exp-{uuid4()}"
    run_prop = f"#1=IFCPROPERTYSINGLEVALUE('DesignRunId',$,IFCTEXT('{inp.design_run_id}'),$);"
    ifc_driven_4 = "\n".join([
        run_prop,
        "#50=IFCRECTANGLEPROFILEDEF(.AREA.,$,#12,0.22,0.22);",
        *(f"#{100+i}=IFCPILE('guid{i}',#1,'P{i}',$,$,#20,#51,$,.DRIVEN.,$);" for i in range(4)),
    ])
    a6_ok = _make_pdf_with_text("SECTION A-A  GROUND LEVEL +0.000", subject)
    x3_ok = _make_pdf_with_text("SITE PLAN  GROUND LEVEL +0.000", subject)
    checks_ok = {
        c["ref"]: c
        for c in build_cross_file_reconciliation(
            inp, rendered_artifacts={"BIM-MODEL": ifc_driven_4, "A6": a6_ok, "X3": x3_ok}
        )
    }
    # A free-standing square profile cannot prove an I-section.
    assert checks_ok["REF20"]["outcome"] == "NOT_CHECKED"
    assert "HOLD" in checks_ok["REF20"]["reason"]
    with_note = ifc_driven_4.replace(",$,$,#20", ",'Illustrative pile length; verify engineer''s design',$,#20")
    with_note += "\n#200=IFCPROPERTYSINGLEVALUE('GeometryRole',$,IFCLABEL('ENVELOPE_ONLY'),$);"
    noted = {c["ref"]: c for c in build_cross_file_reconciliation(inp, rendered_artifacts={"BIM-MODEL": with_note})}
    assert noted["REF20"]["outcome"] == "NOT_CHECKED"
    assert noted["REF20"]["val_b"] == "DRIVEN 4 ต้น"
    assert checks_ok["REF02"]["outcome"] == "PASS"

    # Two houses can share a level. Check the full export identity before comparing values.
    for invalid in (
        _make_pdf_with_text("GROUND LEVEL +0.000", f"Design run {uuid4()}"),
        _make_pdf_with_text("GROUND LEVEL +0.000", "untagged"),
        _make_pdf_with_text("GROUND LEVEL +0.000", f"{subject} run-{uuid4()}"),
        b"%PDF-broken",
    ):
        wrong = build_cross_file_reconciliation(inp, {"A6": invalid, "X3": x3_ok})
        assert next(c for c in wrong if c["ref"] == "REF02")["outcome"] == "NOT_CHECKED"
    for invalid_ifc in (ifc_driven_4.replace(run_prop, ""), ifc_driven_4 + run_prop.replace(
        str(inp.design_run_id), str(uuid4())
    )):
        wrong = build_cross_file_reconciliation(inp, {"BIM-MODEL": invalid_ifc})
        assert "DesignRunId" in next(c for c in wrong if c["ref"] == "REF20")["reason"]

    # Mismatched A6 (-0.150) vs X3 (+0.000) and BORED round IFC pile -> FAIL!
    a6_bad = _make_pdf_with_text("SECTION A-A  GROUND LEVEL -0.150", subject)
    ifc_bored = run_prop + "\n#50=IFCCIRCLEPROFILEDEF(.AREA.,$,#12,0.11);\n#100=IFCPILE('g1',#1,'P1',$,$,#20,#51,$,.BORED.,$);"
    checks_bad = {
        c["ref"]: c
        for c in build_cross_file_reconciliation(
            inp, rendered_artifacts={"BIM-MODEL": ifc_bored, "A6": a6_bad, "X3": x3_ok}
        )
    }
    assert checks_bad["REF02"]["outcome"] == "FAIL"
    assert checks_bad["REF20"]["outcome"] == "FAIL"

    # 4. Each side names its file, and the page that prints the value once the file was opened.
    assert "A6 ยังไม่ได้เปิดไฟล์" in checks["REF02"]["doc_a"] and "C4 ยังไม่ได้เปิดไฟล์" in checks["REF20"]["doc_a"]
    assert "A6 หน้า 1" in checks_ok["REF02"]["doc_a"] and "X3 หน้า 1" in checks_ok["REF02"]["doc_b"]
    assert "#100" in checks_ok["REF20"]["doc_b"] and "ไม่มีเลขหน้า" in checks_ok["REF20"]["doc_b"]
    c4 = _make_pdf_with_text("FOUNDATION SCHEDULE PC10  PC1  4x I-22 PILES", subject)
    opened = {c["ref"]: c for c in build_cross_file_reconciliation(inp, rendered_artifacts={"C4": c4, "STR-CALC": x3_ok})}
    assert "C4 หน้า 1" in opened["REF20"]["doc_a"] and "STR-CALC ไม่พบค่าในไฟล์" in opened["REF20"]["doc_a"]
    assert opened["REF02"]["outcome"] == "NOT_CHECKED"
    # A page that prints only PC10 does not show PC1.
    c4 = _make_pdf_with_text("FOUNDATION SCHEDULE PC10", subject)
    opened = {c["ref"]: c for c in build_cross_file_reconciliation(inp, rendered_artifacts={"C4": c4})}
    assert "C4 ไม่พบค่าในไฟล์" in opened["REF20"]["doc_a"]


def test_a_pass_needs_the_value_in_the_file_that_was_opened():
    from app.services.calculators.engineering_adjudication_register import _with_pages

    spots = [("PUMP-CALC", ("SW-01",))]
    for pages, outcome, place in (
        (["cover", "SW-01 25", "SW-01 25", "SW-010"], "PASS", "PUMP-CALC หน้า 2-3"),
        (["cover"], "NOT_CHECKED", "PUMP-CALC ไม่พบค่าในไฟล์"), (None, "NOT_CHECKED", "PUMP-CALC ยังไม่ได้เปิดไฟล์"),
    ):
        check = {"ref": "REF28", "doc_a": "ข้อ 5", "outcome": "PASS", "reason": ""}
        _with_pages(check, "doc_a", spots, {"PUMP-CALC": pages})
        assert (check["outcome"], check["doc_a"]) == (outcome, f"ข้อ 5 · {place}")


@pytest.mark.asyncio
async def test_a5_rebar_schedule_keeps_main_sheet_parity_and_separates_rb_tab():
    inp = _base_input()
    res = await ScheduleGenerator("REBAR-SCHEDULE").generate(inp)
    wb = load_workbook(io.BytesIO(res.content))
    main_ws = wb["REBAR-SCHEDULE"]
    int_rows = [r for r in main_ws.iter_rows(values_only=True) if isinstance(r[0], int)]
    # Main worksheet keeps strict 1-to-1 parity with rebar_takeoff['rebar_rows'] (1 row)!
    assert len(int_rows) == 1 and int_rows[0][0] == 1
    # RB-* concrete ring beams live on their dedicated worksheet with anti-double-billing note.
    assert "คานรัดหัวเสา RB" in wb.sheetnames
    rb_ws = wb["คานรัดหัวเสา RB"]
    rb_text = "\n".join(str(c) for row in rb_ws.iter_rows(values_only=True) for c in row if c is not None)
    assert "RB-01 Roof Ring Beam Main" in rb_text
    assert "RB-01 Roof Ring Beam Stirrup" in rb_text
    assert "unbilled.ring_bars" in rb_text


def test_storm_drain_rd_and_chamber_rc_boq_pricing_and_no_double_count():
    data = sample()
    data.dxf_composition = None
    data.spec_json.update(
        architecture_geometry={"floors": [], "walls": [], "openings": [], "ancillary_geometry": {}},
        public_price_reference=bundled_snapshot(),
        preliminary_price_book=preliminary_price_data(),
        preliminary_price_origin="bundled",
        unbilled_price_reference=unbilled_price_snapshot(3),
        comparable_pricing_version=1,
    )
    data.calc_results["boq"]["items"] = data.calc_results["boq"]["items"][:1]
    data.calc_results["sanitary"] = {
        "route_measurements": {
            "model_hash": "storm-hash-01",
            "site_works": {
                "schema": "scaffold.sanitary_site_works/1",
                "model_hash": "storm-hash-01",
                "status": "DRAFTED",
                "pipes": [
                    {"id": "RD-01", "system": "storm", "from": "RI-01", "to": "RC-01", "material": "PVC", "diameter_mm": 100, "length_m": 8.5, "points": [[0.0, 0.0, -0.35], [8.5, 0.0, -0.35]]},
                    {"id": "RD-02", "system": "storm", "from": "RC-01", "to": "RO-01", "material": "PVC", "diameter_mm": 100, "length_m": 3.5, "points": [[8.5, 0.0, -0.35], [12.0, 0.0, -0.35]]},
                ],
                "nodes": [
                    {"id": "RI-01", "kind": "rain_inlet", "system": "storm"},
                    {"id": "RC-01", "kind": "storm_chamber", "system": "storm", "side_m": 0.3},
                    {"id": "RO-01", "kind": "storm_outfall", "system": "storm"},
                ],
            }
        }
    }
    scope = unbilled_work(data)
    review = dict(
        conflicts=[], unmatched_ids=[],
        priced_total_thb=sum(float(r.get("total_price_thb") or 0) for r in data.boq_items),
        prices=[{"ref": r["quantity_evidence_id"], "unit": r["unit"], "quantity": r["quantity"], "amount": r.get("total_price_thb")} for r in data.boq_items],
        pending=[], scope=scope,
    )
    budget = build_budget(data, review)
    verify_budget(data, review, budget)
    by_ref = {r["ref"]: r for r in budget["items"]}
    assert by_ref["unbilled.site_storm"]["quantity"] == 12.0
    assert by_ref["unbilled.site_storm"]["total_price_thb"] > 0
    assert by_ref["unbilled.site_storm_chamber"]["quantity"] == 1
    assert by_ref["unbilled.site_storm_chamber"]["total_price_thb"] == Decimal("172")

    # Project-priced storm row deducts paid quantity so RD-xx is never double-counted!
    data.boq_items.append({
        **data.boq_items[0],
        "quantity_evidence_id": "san.storm.1",
        "discipline": "sanitary",
        "kind": "site_storm",
        "unit": "m",
        "quantity": 12.0,
        "unit_price_thb": 320.0,
        "total_price_thb": 3840.0,
    })
    scope_paid = unbilled_work(data)
    storm_row = next(r for r in scope_paid if r["ref"] == "unbilled.site_storm")
    assert storm_row["status"] == "INCLUDED"
