"""Render the source-validated pump and water-supply calculation PDF (A4 Portrait)."""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.document_labels import project_label
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    REPORT_MARGIN,
    REPORT_PAGE_SIZE,
    build_fullwidth_table,
    build_kpi_card_row,
    build_report_styles,
    humanize_formula,
    humanize_status_label,
    make_report_page_decorator,
    short_audit_ref,
)
from app.services.generators.pump_calculation_model import (
    PumpCalculationModel,
    build_pump_calculation_model,
)

# Shared print-palette contract used by document readability tests.
TEXT = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
HEADER_BG = colors.HexColor("#F3F4F6")
LINE = colors.HexColor("#D1D5DB")
WHITE = colors.white
TEXT_COLOR = TEXT
LINE_COLOR = LINE
PANEL_BG2 = WHITE


def _outlet_label(input_data: GeneratorInput, fixture_id: str) -> str:
    """Name the outlet with the code PIPE-LAYOUT prints, or its record number when this Run has no such fixture."""
    from app.services.generators.sanitary_route_model import SanitaryRouteModelError, build_sanitary_route_model

    try:
        fixtures = build_sanitary_route_model(input_data).fixtures
    except SanitaryRouteModelError:
        return fixture_id
    return next((f"{item.display_id} · {item.room_name}" for item in fixtures
                 if item.fixture_id == fixture_id and item.display_id), fixture_id)


def _site_head_line(site: dict[str, Any] | None) -> str:
    """State the head from the storage tank to the last outlet, or why this Run cannot state it."""
    label = "รวมท่อจากถังน้ำถึงบ้าน"
    if site is None:
        return f"{label} NOT IN THIS RUN · ค่าข้างต้นยังไม่รวมท่อนอกบ้าน"
    if "required_m" not in site:
        return f"{label} {site['status']} · ค่าข้างต้นยังไม่รวมท่อนอกบ้าน · {' · '.join(site['missing'])}"
    review = "" if site["status"] == "WITHIN DESIGN" else " · ต้องทวนรุ่นปั๊มหรือขนาดท่อ"
    return f"{label} Hreq {site['required_m']:.3f} m · {site['status']} · ค่าออกแบบ {site['design_m']:g} m{review}"


class PumpCalcGenerator(BaseGenerator):
    """Render PUMP-CALC from a reconciled calculation model on unified A4 Portrait."""

    def document_code(self) -> str:
        return "PUMP-CALC"

    def document_name(self) -> str:
        return "Pump & Water Supply Calculation"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        model = build_pump_calculation_model(input_data)
        payload = model.to_payload()
        buf = io.BytesIO()
        is_preliminary = self.is_preliminary(input_data.spec_json)
        status_text, _, _ = humanize_status_label("preliminary" if is_preliminary else "pass")
        ref_tag = short_audit_ref(str(input_data.design_run_id))

        doc = SimpleDocTemplate(
            buf,
            pagesize=REPORT_PAGE_SIZE,
            topMargin=22 * mm,
            bottomMargin=20 * mm,
            leftMargin=REPORT_MARGIN,
            rightMargin=REPORT_MARGIN,
            title=f"รายการคำนวณปั๊มน้ำและระบบประปา - {input_data.project_code}",
            author="SCAFFOLD",
            creator="SCAFFOLD",
            subject=f"Design run {input_data.design_run_id} | Model {payload['model_hash'][:16]}",
        )
        styles = build_report_styles()
        story: list[Any] = []

        # Title & Executive KPI Cards
        story.append(Paragraph("รายการคำนวณปั๊มน้ำและถังเก็บน้ำ (Pump & Water Supply Calculation)", styles["title"]))
        story.append(
            Paragraph(
                f"โครงการ: {project_label(input_data.project_name, input_data.project_code)} · แบบรุ่น v{input_data.spec_version} · เกณฑ์มาตรฐานวิศวกรรมสุขาภิบาล (วสท.)",
                styles["subtitle"],
            )
        )
        story.append(
            build_kpi_card_row(
                [
                    ("ความต้องการใช้น้ำ/วัน", f"{self._number(model.daily_demand_l)} ลิตร", f"ผู้อยู่อาศัย {model.occupants} คน"),
                    ("ถังเก็บน้ำสำรองติดตั้ง", f"{self._number(model.tank_installed_l)} ลิตร", f"ต้องการขั้นต่ำ {self._number(model.tank_required_l)} ลิตร"),
                    ("อัตราการไหลสูงสุด (Peak)", f"{self._number(model.peak_flow_lpm)} LPM", f"WSFU {self._number(model.total_wsfu)} · DFU {self._number(model.total_dfu)}"),
                    ("กำลังปั๊มคำนวณ", f"{self._number(model.pump_power_w)} W", f"Head {self._number(model.pump_head_m)} ม."),
                ]
            )
        )
        story.append(Spacer(1, 5 * mm))

        self._append_demand_and_tank(story, styles, model)
        duty = model.duty
        if duty:
            selection = (
                f"PROVISIONAL · {duty['code']} · Q {duty['flow_lpm']:.3f} L/min · "
                f"H {duty['head_m']:g} m · H(Q) {duty['available_head_m']:.3f} m · "
                f"P1 max {duty['input_w']} W · {duty['current_a']:g} A"
            )
            story.append(Paragraph(selection, styles["muted"]))
            check = model.head_check
            if check:
                flag = "WITHIN DESIGN" if check["meets_design_head"] else "EXCEEDS DESIGN"
                story.append(Paragraph(
                    f"เฉพาะท่อในบ้าน Hreq {check['required_m']:.3f} m · {flag} · "
                    f"ยก {check['lift_m']:.3f} + ปลายทาง {check['residual_m']:.3f} "
                    f"+ เสียดทาน {check['friction_m']:.3f} + จุดต่อ {check['local_loss_m']:.3f} m"
                    f"<br/>{check['assumptions']}"
                    f"<br/>จุดที่ต้องการเฮดมากที่สุด {_outlet_label(input_data, check['fixture_id'])}", styles["muted"],
                ))
            if check or model.site_head:
                story.append(Paragraph(_site_head_line(model.site_head), styles["muted"]))
        story.append(PageBreak())
        self._append_fixture_and_pump(story, styles, model)
        if duty:
            a, b = duty["bracket_lpm_m"]
            story.append(Paragraph(
                f"{duty['code']} · Q {duty['flow_lpm']:.3f} L/min · H {duty['head_m']:g} m · "
                f"Q/H ({a[0]}, {a[1]}) – ({b[0]}, {b[1]}) · P1 {duty['input_w']} W",
                styles["muted"],
            ))
        self._append_pipe_basis(story, styles, model)

        if model.source_notes:
            story.append(Spacer(1, (1 if model.site_supply_mm else 3) * mm))
            story.append(Paragraph("หมายเหตุประกอบการคำนวณ (Calculation Notes)", styles["h2"]))
            for note in model.source_notes:
                story.append(Paragraph(f"• {note}", styles["muted"]))

        story.append(Spacer(1, (1 if model.site_supply_mm else 3) * mm))
        story.append(
            Paragraph(
                "หมายเหตุวิศวกรรมเบื้องต้น (Preliminary Basis): ความเร็วไหล แรงดันตกในเส้นท่อจริง แรงดันที่จุดใช้น้ำสูงสุด "
                "การเลือกกราฟการทำงานของปั๊ม (Pump Curve) และสเปกผู้ผลิต ต้องได้รับการตรวจสอบและลงนามโดยวิศวกรสุขาภิบาลก่อนติดตั้ง",
                styles["muted"],
            )
        )

        decorator = make_report_page_decorator(
            doc_code="PUMP-CALC",
            doc_title_th="รายการคำนวณปั๊มน้ำและระบบประปา",
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            short_ref=ref_tag,
            status_label=status_text,
        )
        doc.build(story, onFirstPage=decorator, onLaterPages=decorator)
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                "source_model_hash": payload["model_hash"],
                "pump_calculation_model_hash": payload["model_hash"],
                "source_model_schema": model.schema,
                "source_status": model.source_status,
                "daily_demand_l": model.daily_demand_l,
                "occupants": model.occupants,
                "demand_l_per_person_day": model.demand_l_per_person_day,
                "special_demand_l": model.special_demand_l,
                "daily_demand_formula": model.daily_demand_formula,
                "tank_required_l": model.tank_required_l,
                "tank_installed_l": model.tank_installed_l,
                "tank_unit_sizes_l": model.tank_unit_sizes_l,
                "tank_reserve_days": model.tank_reserve_days,
                "tank_safety_factor": model.tank_safety_factor,
                "tank_selection_status": model.tank_selection_status,
                "total_wsfu": model.total_wsfu,
                "total_dfu": model.total_dfu,
                "fixture_count": model.fixture_count,
                "peak_flow_lpm": model.peak_flow_lpm,
                "calculation_peak_flow_lpm": model.calculation_peak_flow_lpm,
                "peak_flow_gpm": model.peak_flow_gpm,
                "pump_flow_m3_s": model.pump_flow_m3_s,
                "pump_head_m": model.pump_head_m,
                "pump_efficiency": model.pump_efficiency,
                "fluid_density_kg_m3": model.fluid_density_kg_m3,
                "gravity_m_s2": model.gravity_m_s2,
                "pump_power_w": model.pump_power_w,
                **({"site_head": model.site_head} if model.site_head else {}),
                **({"site_supply_mm": model.site_supply_mm} if model.site_supply_mm else {}),
                "pump_power_formula": model.pump_power_formula,
                "pipe_sizes_mm": model.pipe_sizes_mm,
                "minimum_slope": model.minimum_slope,
                "soil_slope": model.soil_slope,
                "fixture_profile_id": model.fixture_profile_id,
                "demand_profile_id": model.demand_profile_id,
                "engineer_review_required": model.engineer_review_required,
                "renderer_calculation_policy": "display_only",
            },
        )

    def _append_demand_and_tank(
        self,
        story: list[Any],
        styles: dict[str, Any],
        model: PumpCalculationModel,
    ) -> None:
        story.append(Paragraph("1. ปริมาณการใช้น้ำประจำวัน (Daily Water Demand)", styles["h1"]))
        story.append(
            build_fullwidth_table(
                ["รายการ (Parameter)", "ค่า (Value)", "หน่วย (Unit)", "ที่มา / สูตรคำนวณ (Basis / Formula)"],
                [
                    ["จำนวนผู้อยู่อาศัย (Occupants)", model.occupants, "คน (person)", humanize_formula("Runtime brief/spec")],
                    [
                        "อัตราการใช้น้ำต่อคน (Demand rate)",
                        self._number(model.demand_l_per_person_day),
                        "ลิตร/คน/วัน",
                        humanize_formula("Frozen sanitary profile"),
                    ],
                    [
                        "ปริมาณใช้น้ำพิเศษ (Special demand)",
                        self._number(model.special_demand_l),
                        "ลิตร/วัน",
                        humanize_formula("Runtime brief/spec"),
                    ],
                    [
                        "ความต้องการใช้น้ำรวม (Total daily demand)",
                        self._number(model.daily_demand_l),
                        "ลิตร/วัน (L/day)",
                        humanize_formula(model.daily_demand_formula),
                    ],
                ],
                col_ratios=[28, 14, 16, 42],
                alignments=["LEFT", "RIGHT", "CENTER", "LEFT"],
                bold_last_row=True,
                styles=styles,
            )
        )
        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph("2. การกำหนดขนาดถังเก็บน้ำสำรอง (Water Tank Sizing)", styles["h1"]))
        tank_status_th = (
            "ถังเดี่ยวมาตรฐาน (Standard Single Tank)"
            if "single" in model.tank_selection_status.lower()
            else model.tank_selection_status.replace("_", " ").title()
        )
        story.append(
            build_fullwidth_table(
                ["รายการ (Parameter)", "ค่า (Value)", "หน่วย (Unit)", "ที่มา / สูตรคำนวณ (Basis / Formula)"],
                [
                    ["ระยะเวลาสำรองน้ำ (Reserve period)", self._number(model.tank_reserve_days), "วัน (day)", humanize_formula("Frozen sanitary profile")],
                    ["ตัวคูณความปลอดภัย (Safety factor)", self._number(model.tank_safety_factor), "เท่า (ratio)", humanize_formula("Frozen sanitary profile")],
                    ["ปริมาตรสำรองที่ต้องการ (Required storage)", self._number(model.tank_required_l), "ลิตร (L)", humanize_formula("Q_day x reserve days x safety factor")],
                    [
                        "ขนาดถังติดตั้งรวม (Installed tank bank)",
                        self._number(model.tank_installed_l),
                        "ลิตร (L)",
                        " + ".join(f"{int(v):,} ลิตร" for v in model.tank_unit_sizes_l),
                    ],
                    [
                        "สถานะการเลือกถัง (Selection status)",
                        tank_status_th,
                        "-",
                        humanize_formula("Minimum sufficient catalog capacity, then unit count"),
                    ],
                ],
                col_ratios=[28, 22, 14, 36],
                alignments=["LEFT", "RIGHT", "CENTER", "LEFT"],
                styles=styles,
            )
        )

    @staticmethod
    def _compact_page2_table(tbl: Table, *, padding: float = 2.5) -> Table:
        tbl.setStyle(
            TableStyle(
                [
                    ("TOPPADDING", (0, 0), (-1, 0), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 4),
                    ("TOPPADDING", (0, 1), (-1, -1), padding),
                    ("BOTTOMPADDING", (0, 1), (-1, -1), padding),
                ]
            )
        )
        return tbl

    def _append_fixture_and_pump(
        self,
        story: list[Any],
        styles: dict[str, Any],
        model: PumpCalculationModel,
    ) -> None:
        story.append(Paragraph("3. หน่วยสุขภัณฑ์และอัตราการไหลสูงสุด (Fixture Units & Peak Flow)", styles["h1"]))
        story.append(
            self._compact_page2_table(
                build_fullwidth_table(
                    ["รายการ (Parameter)", "ค่า (Value)", "หน่วย (Unit)", "แหล่งอ้างอิง (Source)"],
                    [
                        ["จำนวนสุขภัณฑ์ทั้งหมด (Fixture count)", model.fixture_count, "จุด (fixture)", "รายการสุขภัณฑ์ของโครงการ"],
                        ["หน่วยสุขภัณฑ์น้ำดีรวม (Total WSFU)", self._number(model.total_wsfu), "WSFU", f"มาตรฐานสุขาภิบาล ({model.fixture_profile_id})"],
                        ["หน่วยสุขภัณฑ์น้ำทิ้งรวม (Total DFU)", self._number(model.total_dfu), "DFU", "จากตารางรายการสุขภัณฑ์ (FIXTURE-SCHEDULE)"],
                        ["อัตราไหลสูงสุดแสดงผล (Peak flow)", self._number(model.peak_flow_lpm), "ลิตร/นาที (LPM)", f"ตาราง Hunter Curve ({model.demand_profile_id})"],
                        ["อัตราไหลคำนวณละเอียด (Calculation flow)", f"{model.calculation_peak_flow_lpm:.6f}", "ลิตร/นาที", "ค่าแปลงจากตารางความต้องการ โดยไม่ปัดเศษ"],
                        ["อัตราไหลสูงสุด (Peak flow GPM)", self._number(model.peak_flow_gpm), "GPM", "1 US gpm = 3.78541 ลิตร/นาที"],
                    ],
                    col_ratios=[35, 14, 15, 36],
                    alignments=["LEFT", "RIGHT", "CENTER", "LEFT"],
                    styles=styles,
                )
            )
        )
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph("4. กำลังไฟฟ้าปั๊มน้ำ (Pump Hydraulic Power)", styles["h1"]))
        story.append(
            self._compact_page2_table(
                build_fullwidth_table(
                    ["รายการ (Parameter)", "ค่า (Value)", "หน่วย (Unit)", "สูตร / เกณฑ์อ้างอิง (Formula / Basis)"],
                    [
                        ["อัตราการไหลคำนวณ (Flow Q)", f"{model.pump_flow_m3_s:.8f}", "m³/s", "Q = (L/min) / 60,000"],
                        ["เฮดรวมออกแบบ (Total head H)", self._number(model.pump_head_m), "เมตร (m)", "ความสูงอาคาร + แรงดันปลายทาง + สูญเสียในท่อ"],
                        ["ประสิทธิภาพปั๊ม (Efficiency eta)", self._number(model.pump_efficiency), "สัดส่วน", "เกณฑ์ออกแบบปั๊มน้ำบ้านพักอาศัย"],
                        ["ความหนาแน่นน้ำ (Density rho)", self._number(model.fluid_density_kg_m3), "กก./ม.³", "ค่าน้ำสะอาดมาตรฐานที่อุณหภูมิห้อง"],
                        ["ความเร่งโน้มถ่วง (Gravity g)", self._number(model.gravity_m_s2), "ม./วินาที²", "ค่ามาตรฐานสากล"],
                        ["กำลังไฟฟ้าปั๊มคำนวณ (Input power)", self._number(model.pump_power_w), "วัตต์ (W)", "P = (rho · g · Q · H) / eta"],
                    ],
                    col_ratios=[35, 14, 15, 36],
                    alignments=["LEFT", "RIGHT", "CENTER", "LEFT"],
                    bold_last_row=True,
                    styles=styles,
                )
            )
        )

    def _append_pipe_basis(
        self,
        story: list[Any],
        styles: dict[str, Any],
        model: PumpCalculationModel,
    ) -> None:
        def nominal(role: str) -> str:
            value = model.pipe_sizes_mm[role]
            return self._number(value) if value is not None else "NEEDS INPUT"

        sizes = model.site_supply_mm
        main_label = "เมนก่อนถัง" if "SW-02" in sizes else "เมนตามสเปก"
        # Keep the two sides of the tank on separate lines. Do not push the signed basis to a third sheet.
        stages = (("มิเตอร์", "SW-01"), ("ถัง", "SW-02"), ("ดูด", "SW-03"), ("หลังปั๊ม", "SW-04"))
        lines = [" · ".join(f"{role} {mark} DN{sizes[mark]}" for role, mark in pair if mark in sizes)
                 for pair in (stages[:2], stages[2:])]
        marks = Paragraph("SN · " + "<br/>".join(filter(None, lines)), styles["td"]) if sizes else None
        story.append(Spacer(1, (1 if sizes else 3) * mm))
        story.append(Paragraph("5. ขนาดท่อและเกณฑ์ความลาดเอียง (Pipe & Route Design Basis)", styles["h1"]))
        story.append(
            self._compact_page2_table(
                build_fullwidth_table(
                    ["ระบบท่อ (System)", "ขนาดท่อ (Nominal)", "หน่วย", "หมายเหตุวิศวกรรม (Engineering Status)"],
                    [
                        [f"{main_label} (Main supply)", nominal("supply"), "มม. (mm)",
                         marks if sizes else "ขนาดเบื้องต้น — ตรวจความเร็วไหลและแรงดันตก"],
                        ["ท่อแยกเข้าสุขภัณฑ์ (Supply branch)", nominal("branch_supply"), "มม. (mm)", "ขนาดท่อแขนงประจำจุดสุขภัณฑ์"],
                        ["ท่อแนวดิ่งน้ำดี (Supply riser)", nominal("riser_supply"), "มม. (mm)", "ประสานช่องชาร์ปท่อและตรวจแรงดันชั้นบน"],
                        ["ท่อน้ำทิ้ง (Waste branch)", nominal("waste"), "มม. (mm)", f"ความลาดเอียงขั้นต่ำ {model.minimum_slope}"],
                        ["ท่อโสโครก (Soil stack)", nominal("soil"), "มม. (mm)", f"ความลาดเอียงขั้นต่ำ {model.soil_slope or 'NEEDS INPUT'}"],
                        ["ท่ออากาศ (Vent)", nominal("vent"), "มม. (mm)", "ต่อระบายอากาศเหนือระดับหลังคาตามแบบ PIPE-LAYOUT"],
                    ],
                    col_ratios=[30, 14, 13, 43],
                    alignments=["LEFT", "RIGHT", "CENTER", "LEFT"],
                    styles=styles,
                ),
                padding=1.25 if sizes else 2.5,
            )
        )

    @staticmethod
    def _number(value: float) -> str:
        return f"{value:,.4f}".rstrip("0").rstrip(".")
