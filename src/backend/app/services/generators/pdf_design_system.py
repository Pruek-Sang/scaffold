"""Unified IngeTrazo-Grade PDF Design System & Bilingual Engineering Vocabulary.

Single source of truth for all non-electrical SCAFFOLD PDF reports (A4 Portrait)
and engineering drawing sheets (A3 Landscape).

Design guarantees:
- PDF/A-2b safe: uses embedded `Sarabun` / `Sarabun-Bold` TTF fonts and solid RGB
  tints only (zero alpha transparency channels that violate veraPDF PDF/A-2b).
- Unified typography hierarchy:
    * A4 Reports: Title 18pt, H1 13pt, H2 11pt, Body 10pt, Table 9.5pt, Footer 8pt.
    * A3 Sheets:  View Title 10.5pt bold, Table/Callouts 8.5-9.5pt, Hard floor >= 7.5pt.
- Balanced IngeTrazo 2-Zone A3 Sheet Composition:
    * Left 62% drawing viewport + Right 35% contextual info/schedule/detail/notes panel
      + compact bottom-right rounded Title Block (138 x 48 mm).
    * No giant 42-72pt diagonal watermarks obstructing drawings or tables.
- Unified Thai-primary + English-parenthetical construction language (zero raw Python
  formulas, zero snake_case keys, zero ALL-CAPS internal error codes, zero raw UUIDs).
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from app.services.opening_register import (
    OpeningScheduleType as OpeningScheduleType,
    opening_marks as opening_marks,
    opening_schedule_type as opening_schedule_type,
)
from unicodedata import category

from app.services.generators.artifact_render import render_source_date_label, render_source_time
from app.services.generators.document_labels import project_label
from app.services.generators.pdf_fonts import get_pdf_font_name
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

# ── Page Geometry Constants ───────────────────────────────────────────────

REPORT_PAGE_SIZE = A4  # 210 x 297 mm (595.28 x 841.89 pt)
REPORT_MARGIN_MM = 18.0
REPORT_MARGIN = REPORT_MARGIN_MM * mm
REPORT_PRINTABLE_W = (210.0 - 2.0 * REPORT_MARGIN_MM) * mm  # 174 mm

SHEET_A3_SIZE = landscape(A3)  # 420 x 297 mm (1190.55 x 841.89 pt)
SHEET_BORDER_INSET_MM = 10.0
SHEET_CORNER_RADIUS_MM = 3.0
GO_ENG_SIDEBAR_WIDTH_MM = 68.0

# 2-Zone A3 Landscape Grid (origin bottom-left, mm)
A3_LEFT_ZONE_MM = (14.0, 16.0, 248.0, 263.0)  # x, y_bot, w, h
A3_RIGHT_PANEL_MM = (266.0, 66.0, 140.0, 213.0)  # x, y_bot, w, h (above title block)
A3_TITLE_BLOCK_MM = (266.0, 14.0, 140.0, 48.0)  # x, y_bot, w, h (compact bottom-right)

# ── PDF/A-2b Safe Solid Color Palette (Zero Alpha) ────────────────────────

INK_PRIMARY = colors.HexColor("#0F172A")
INK_SECONDARY = colors.HexColor("#334155")
INK_MUTED = colors.HexColor("#64748B")
# Print ink and secondary linework sampled from the pinned IngeTrazo sheets.
DRAFTING_INK = colors.HexColor("#1E242C")
DRAFTING_SECONDARY = colors.HexColor("#2D374B")
ACCENT_NAVY = colors.HexColor("#0F4C81")
SLATE_HEADER = colors.HexColor("#1E293B")
SURFACE_ZEBRA = colors.HexColor("#F8FAFC")
SURFACE_CARD = colors.HexColor("#F1F5F9")
SURFACE_TINT_BLUE = colors.HexColor("#EFF6FF")
SURFACE_TINT_AMBER = colors.HexColor("#FFFBEB")
SURFACE_TINT_GREEN = colors.HexColor("#F0FDF4")
BORDER_STRONG = colors.HexColor("#334155")
BORDER_SUBTLE = colors.HexColor("#CBD5E1")
BORDER_LIGHT = colors.HexColor("#E2E8F0")

STATUS_PASS_FG = colors.HexColor("#166534")
STATUS_PRELIM_FG = colors.HexColor("#92400E")
STATUS_WARN_FG = colors.HexColor("#991B1B")

# IngeTrazo subtle architectural fills (PDF/A-2b solid light tints)
ARCH_ROOF_FILL = colors.HexColor("#CBD5E1")
ARCH_GLASS_FILL = colors.HexColor("#DBEAFE")
ARCH_WALL_CUT_FILL = colors.HexColor("#E2E8F0")
ARCH_CONCRETE_FILL = colors.HexColor("#D1D5DB")
ARCH_GROUND_FILL = colors.HexColor("#E5E7EB")
ARCH_LOT_FILL = colors.HexColor("#FAFAF9")
ARCH_FOOTING_FILL = colors.HexColor("#E2E8F0")

# ── Shared Bilingual Human Vocabulary ─────────────────────────────────────

_ROOM_TYPE_TH: dict[str, str] = {
    "living_room": "ห้องนั่งเล่น (Living Room)",
    "living": "ห้องนั่งเล่น (Living Room)",
    "dining_room": "ห้องรับประทานอาหาร (Dining Room)",
    "dining": "ห้องรับประทานอาหาร (Dining Room)",
    "kitchen": "ห้องครัว (Kitchen)",
    "bedroom": "ห้องนอน (Bedroom)",
    "master_bedroom": "ห้องนอนใหญ่ (Master Bedroom)",
    "bathroom": "ห้องน้ำ (Bathroom)",
    "toilet": "ห้องสุขา (Toilet)",
    "parking": "โรงจอดรถ (Parking)",
    "garage": "โรงจอดรถ (Garage)",
    "carport": "โรงจอดรถ (Carport)",
    "utility": "ห้องซักล้าง/อเนกประสงค์ (Utility Room)",
    "utility_room": "ห้องซักล้าง/อเนกประสงค์ (Utility Room)",
    "laundry": "ห้องซักล้าง (Laundry)",
    "hallway": "โถงทางเดิน (Hallway)",
    "corridor": "โถงทางเดิน (Corridor)",
    "foyer": "โถงทางเข้า (Foyer)",
    "balcony": "ระเบียง (Balcony)",
    "terrace": "เฉลียง/ระเบียง (Terrace)",
    "stair": "โถงบันได (Stairwell)",
    "stairwell": "โถงบันได (Stairwell)",
    "storage": "ห้องเก็บของ (Storage)",
    "office": "ห้องทำงาน (Home Office)",
    "roof": "หลังคา (Roof)",
    "default": "พื้นที่ใช้งานทั่วไป (General Residential)",
}

_DIRECTION_TH: dict[str, str] = {
    "north": "ทิศเหนือ (North)",
    "south": "ทิศใต้ (South)",
    "east": "ทิศตะวันออก (East)",
    "west": "ทิศตะวันตก (West)",
    "looking_north": "มองทิศเหนือ (Looking North)",
    "looking_south": "มองทิศใต้ (Looking South)",
    "looking_east": "มองทิศตะวันออก (Looking East)",
    "looking_west": "มองทิศตะวันตก (Looking West)",
    "front": "ด้านหน้า (Front)",
    "rear": "ด้านหลัง (Rear)",
    "back": "ด้านหลัง (Rear)",
    "left": "ด้านซ้าย (Left)",
    "right": "ด้านขวา (Right)",
}

_WARNING_CODE_TH: dict[str, str] = {
    "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW": "เชิงชาย: รอเลือกสเปกวัสดุและยืนยันราคาต่อหน่วยใน BOQ",
    "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT": "เชิงชาย: รอวิศวกรยืนยันรายละเอียดวัสดุและการยึดติดตั้ง",
    "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT": "ระบบระบายน้ำหลังคา: ตรวจขนาดราง ท่อและจุดรับน้ำปลายทาง",
    "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT": "กรอบหลังคา: รอตรวจสอบระยะยื่นชายคาและแนวรับน้ำหนัก",
    "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT": "โครงสร้างหลังคา: รอวิศวกรคำนวณและลงนามรับรองโครงถัก/แป",
    "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT": "ฝ้าชายคา: รอกำหนดรายละเอียดวัสดุฝ้าและโครงคร่าว",
    "OPENING_SECTION_ASSEMBLY_MISSING": "วงกบประตู-หน้าต่าง: รอระบุรายละเอียดหน้าตัดจากผู้ผลิต",
    "STOREY_JUNCTION_UNRESOLVED": "รอยต่อระหว่างชั้น: รอตรวจสอบรายละเอียดผนังชนท้องพื้น ค.ส.ล.",
    "FOUNDATION_IN_PROJECTION": "ฐานรากแสดงในแนวฉายเพื่ออ้างอิงตำแหน่ง (ดูแบบขยายในแผ่น C4)",
    "DERIVED_PRELIMINARY": "ค่าออกแบบเบื้องต้น (รอวิศวกรตรวจสอบ)",
    "NEEDS_DATA": "รอข้อมูลสนามเพิ่มเติม",
    "NEEDS_ENGINEER_INPUT": "รอวิศวกรตรวจสอบและรับรอง",
    "SEPTIC_TANK_OR_PUBLIC": "ถังบำบัดน้ำเสียสำเร็จรูป / บ่อพักระบายน้ำสาธารณะ",
}

_VALIDATION_RULE_TH: dict[str, str] = {
    "room count >= 1": "ตรวจสอบการกำหนดจำนวนห้องในโครงการ (Room Count)",
    "gfa calculation present": "ตรวจสอบการคำนวณพื้นที่ใช้สอยรวม (Gross Floor Area)",
    "all rooms have area_m2": "ตรวจสอบความครบถ้วนของพื้นที่รายห้องทุกห้อง (Per-Room Area)",
    "main breaker defined": "ตรวจสอบการกำหนดขนาดเมนเบรกเกอร์ไฟฟ้า (Main Breaker Sizing)",
    "circuits populated": "ตรวจสอบการจัดแบ่งวงจรย่อยไฟฟ้าครบถ้วน (Circuit Allocation)",
    "total demand calculated": "ตรวจสอบการคำนวณโหลดความต้องการไฟฟ้ารวม (Total Demand Load)",
    "dead load defined": "ตรวจสอบการกำหนดน้ำหนักบรรทุกคงที่โครงสร้าง (Dead Load Basis)",
    "footing design present": "ตรวจสอบการออกแบบฐานรากและกำลังรับน้ำหนักดิน (Foundation Design)",
    "fixture count > 0": "ตรวจสอบจำนวนสุขภัณฑ์และจุดจ่ายน้ำในระบบสุขาภิบาล (Fixture Count)",
    "dfu total computed": "ตรวจสอบการคำนวณหน่วยสุขภัณฑ์น้ำทิ้งรวม (Total DFU)",
    "daily demand estimated": "ตรวจสอบการประเมินปริมาณการใช้น้ำประจำวัน (Daily Water Demand)",
}

_UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
# Anchor to the generated suffix: a project code may itself contain a UUID.
_AUDIT_RUN_RE = re.compile(
    rf":v[0-9]+:run-(?P<run>{_UUID_RE.pattern})(?::exp-{_UUID_RE.pattern})?\Z",
    re.IGNORECASE | re.ASCII,
)


def short_audit_ref(raw_ref: str | None) -> str:
    """Print the design run from an audit tag or a standalone run reference."""
    text = str(raw_ref or "").strip()
    if not text:
        return "REF: SCAFFOLD"
    if text.upper().startswith("SCAFFOLD-RUN:"):
        audit = _AUDIT_RUN_RE.search(text)
        if audit is None:
            raise ValueError("Missing or invalid design run in PDF audit tag")
        return f"REF: {audit.group('run')[:8].upper()}"
    m = _UUID_RE.search(text)
    if m:
        return f"REF: {m.group(0)[:8].upper()}"
    return f"REF: {text[:16]}"


def humanize_room_type(raw: str | None) -> str:
    """Convert snake_case room_type keys into bilingual Thai (English) labels."""
    key = str(raw or "default").strip().lower().replace("-", "_").replace(" ", "_")
    if key in _ROOM_TYPE_TH:
        return _ROOM_TYPE_TH[key]
    return key.replace("_", " ").title()


def humanize_direction(raw: str | None) -> str:
    """Convert cardinal or section viewing directions into bilingual Thai (English) labels."""
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    if key in _DIRECTION_TH:
        return _DIRECTION_TH[key]
    return str(raw or "").replace("_", " ").title()


def fascia_budget_note(source: Any, gap: str) -> str | None:
    """Only describe a frozen provisional rate when every roof edge reconciles."""
    if re.sub(r"[^A-Z0-9]+", "_", gap.upper()).strip("_") != "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW":
        return None
    from app.services.calculators.roof_geometry import validate_roof_edge_trim

    spec = getattr(source, "spec_json", None) or {}
    budget = spec.get("boq_budget") or {}
    geometry = spec.get("architecture_geometry") or {}
    run = str(getattr(source, "design_run_id", ""))
    if not run or budget.get("run") != run or str(geometry.get("design_run_id")) != run:
        return None
    planes = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    items = [r for r in budget.get("items") or [] if str(r.get("ref")).startswith("fascia.")]
    if not planes or len(items) != len(planes):
        return None
    by_ref = {r["ref"]: r for r in items}
    rates = set()
    try:
        for plane in planes:
            props = plane["properties"]
            trim = validate_roof_edge_trim(props["edge_trim"], props["solved_geometry"])
            row = by_ref.pop(f"fascia.{plane['id']}")
            if (row["status"] != "PROVISIONAL" or row["unit"] != "m" or row["code"] != "ARCH-FASCIA-8"
                    or not row["source"] or not row["unit_price_thb"] > 0
                    or row["quantity"] != trim["quantities"]["fascia_length_m"]):
                return None
            rates.add(row["unit_price_thb"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if len(rates) != 1:
        return None
    return f"เชิงชาย PROVISIONAL / ARCH-FASCIA-8 / {rates.pop():g} THB/m"


def humanize_warning(raw: str | None, *, exact: bool = False) -> str:
    """Convert internal ALL-CAPS or snake_case engineering gap strings into readable Thai notes."""
    text = str(raw or "").strip()
    if not text:
        return ""
    norm = re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")
    if norm in _WARNING_CODE_TH:
        return _WARNING_CODE_TH[norm]
    if exact:
        return text
    for code, th_msg in _WARNING_CODE_TH.items():
        if code in norm:
            return th_msg
    # Clean residual snake_case tokens while keeping numbers/units readable
    if "_" in text and text.isupper():
        return text.replace("_", " ").capitalize()
    return text


def humanize_validation_rule(rule_text: str | None) -> str:
    """Translate validation rule identifiers into clear Thai-English compliance statements."""
    text = str(rule_text or "").strip()
    key = text.lower()
    if key in _VALIDATION_RULE_TH:
        return _VALIDATION_RULE_TH[key]
    return text.replace("_", " ")


def humanize_formula(raw_formula: str | None) -> str:
    """Replace raw Python variable expressions with clean mathematical engineering formulas."""
    text = str(raw_formula or "").strip()
    replacements = {
        "Q_day_L=occupants*demand_L_per_person_day+special_demand_L": "Q_day = จำนวนผู้อยู่อาศัย × อัตราใช้น้ำต่อคน + น้ำใช้พิเศษ (ลิตร/วัน)",
        "Q_day x reserve days x safety factor": "V_tank = Q_day × วันสำรองน้ำ × ตัวคูณความปลอดภัย (ลิตร)",
        "Runtime brief/spec": "ข้อมูลจากข้อกำหนดโครงการ (Project Brief)",
        "Frozen sanitary profile": "เกณฑ์มาตรฐานวิศวกรรมสุขาภิบาล (วสท.)",
        "Minimum sufficient catalog capacity, then unit count": "เลือกขนาดถังมาตรฐานที่ใกล้เคียงและเพียงพอที่สุด",
    }
    return replacements.get(text, text.replace("_", " "))


def humanize_status_label(status: str | None) -> tuple[str, colors.Color, colors.Color]:
    """Return (Thai-English status text, foreground color, light background tint)."""
    s = str(status or "preliminary").strip().lower()
    if s in {"pass", "passed", "ok", "approved", "verified"}:
        return "ผ่านเกณฑ์เบื้องต้น (PASS)", STATUS_PASS_FG, SURFACE_TINT_GREEN
    if s in {"needs_data", "needs_engineer_input", "incomplete"}:
        return "แบบเบื้องต้น · รอวิศวกรยืนยัน (Prelim)", STATUS_PRELIM_FG, SURFACE_TINT_AMBER
    return "แบบเบื้องต้น · รอวิศวกรรับรอง (Prelim)", STATUS_PRELIM_FG, SURFACE_TINT_AMBER


# ── A4 Report Typography & Platypus Helpers ───────────────────────────────


def build_report_styles() -> dict[str, ParagraphStyle]:
    """Return unified Sarabun ParagraphStyle dictionary for all A4 Portrait reports."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    return {
        "title": ParagraphStyle(
            "ScaffoldTitle",
            fontName=bold,
            fontSize=18,
            leading=23,
            textColor=INK_PRIMARY,
            spaceAfter=4,
            alignment=TA_LEFT,
        ),
        "subtitle": ParagraphStyle(
            "ScaffoldSubtitle",
            fontName=reg,
            fontSize=10,
            leading=14,
            textColor=INK_SECONDARY,
            spaceAfter=10,
            alignment=TA_LEFT,
        ),
        "h1": ParagraphStyle(
            "ScaffoldH1",
            fontName=bold,
            fontSize=13,
            leading=18,
            textColor=ACCENT_NAVY,
            spaceBefore=12,
            spaceAfter=6,
            alignment=TA_LEFT,
        ),
        "h2": ParagraphStyle(
            "ScaffoldH2",
            fontName=bold,
            fontSize=11,
            leading=15,
            textColor=INK_PRIMARY,
            spaceBefore=8,
            spaceAfter=4,
            alignment=TA_LEFT,
        ),
        "body": ParagraphStyle(
            "ScaffoldBody",
            fontName=reg,
            fontSize=10,
            leading=14.5,
            textColor=INK_PRIMARY,
            spaceAfter=5,
            alignment=TA_LEFT,
        ),
        "muted": ParagraphStyle(
            "ScaffoldMuted",
            fontName=reg,
            fontSize=8.5,
            leading=12,
            textColor=INK_MUTED,
            spaceAfter=4,
            alignment=TA_LEFT,
        ),
        "th": ParagraphStyle(
            "ScaffoldTH",
            fontName=bold,
            fontSize=9.5,
            leading=12.5,
            textColor=colors.white,
            alignment=TA_LEFT,
        ),
        "th_right": ParagraphStyle(
            "ScaffoldTHRight",
            fontName=bold,
            fontSize=9.5,
            leading=12.5,
            textColor=colors.white,
            alignment=TA_RIGHT,
        ),
        "th_center": ParagraphStyle(
            "ScaffoldTHCenter",
            fontName=bold,
            fontSize=9.5,
            leading=12.5,
            textColor=colors.white,
            alignment=TA_CENTER,
        ),
        "td": ParagraphStyle(
            "ScaffoldTD",
            fontName=reg,
            fontSize=9.5,
            leading=13,
            textColor=INK_PRIMARY,
            alignment=TA_LEFT,
        ),
        "td_bold": ParagraphStyle(
            "ScaffoldTDBold",
            fontName=bold,
            fontSize=9.5,
            leading=13,
            textColor=INK_PRIMARY,
            alignment=TA_LEFT,
        ),
        "td_right": ParagraphStyle(
            "ScaffoldTDRight",
            fontName=reg,
            fontSize=9.5,
            leading=13,
            textColor=INK_PRIMARY,
            alignment=TA_RIGHT,
        ),
        "td_right_bold": ParagraphStyle(
            "ScaffoldTDRightBold",
            fontName=bold,
            fontSize=9.5,
            leading=13,
            textColor=INK_PRIMARY,
            alignment=TA_RIGHT,
        ),
        "td_center": ParagraphStyle(
            "ScaffoldTDCenter",
            fontName=reg,
            fontSize=9.5,
            leading=13,
            textColor=INK_PRIMARY,
            alignment=TA_CENTER,
        ),
    }


def _esc(val: Any) -> str:
    return (
        str(val if val is not None else "-")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def build_fullwidth_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    *,
    col_ratios: Sequence[float] | None = None,
    alignments: Sequence[str] | None = None,
    total_width: float = REPORT_PRINTABLE_W,
    bold_last_row: bool = False,
    styles: dict[str, ParagraphStyle] | None = None,
) -> Table:
    """Build a full-width (174 mm on A4) ReportLab Table with dark-slate header and zebra rows."""
    st = styles or build_report_styles()
    n_cols = len(headers)
    if col_ratios and len(col_ratios) == n_cols:
        s_rat = sum(col_ratios)
        col_widths = [total_width * (r / s_rat) for r in col_ratios]
    else:
        col_widths = [total_width / max(1, n_cols)] * n_cols

    aligns = list(alignments) if alignments and len(alignments) == n_cols else ["LEFT"] * n_cols

    def _hdr_style(a: str) -> ParagraphStyle:
        return st["th_right"] if a == "RIGHT" else (st["th_center"] if a == "CENTER" else st["th"])

    def _cell_style(a: str, is_bold: bool) -> ParagraphStyle:
        if a == "RIGHT":
            return st["td_right_bold"] if is_bold else st["td_right"]
        if a == "CENTER":
            return st["td_center"]
        return st["td_bold"] if is_bold else st["td"]

    data: list[list[Any]] = [
        [Paragraph(_esc(h), _hdr_style(a)) for h, a in zip(headers, aligns, strict=True)]
    ]
    for r_idx, row in enumerate(rows):
        is_last = bold_last_row and r_idx == len(rows) - 1
        data.append(
            [
                cell if isinstance(cell, Paragraph) else Paragraph(_esc(cell), _cell_style(a, is_last))
                for cell, a in zip(row, aligns, strict=True)
            ]
        )

    tbl = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    ts_cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), SLATE_HEADER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 1), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, SLATE_HEADER),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER_SUBTLE),
    ]
    for r_i in range(1, len(data)):
        if r_i % 2 == 0:
            ts_cmds.append(("BACKGROUND", (0, r_i), (-1, r_i), SURFACE_ZEBRA))
    if bold_last_row and len(data) > 1:
        ts_cmds.append(("BACKGROUND", (0, -1), (-1, -1), SURFACE_CARD))
        ts_cmds.append(("LINEABOVE", (0, -1), (-1, -1), 0.8, BORDER_STRONG))
    tbl.setStyle(TableStyle(ts_cmds))
    return tbl


def build_kpi_card_row(
    cards: Sequence[tuple[str, str, str]],
    *,
    total_width: float = REPORT_PRINTABLE_W,
) -> Table:
    """Build a crisp horizontal row of KPI cards: [(label, value, sublabel), ...]."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    lbl_st = ParagraphStyle("KPILbl", fontName=reg, fontSize=8.5, leading=11, textColor=INK_MUTED)
    val_st = ParagraphStyle("KPIVal", fontName=bold, fontSize=14, leading=18, textColor=ACCENT_NAVY)
    sub_st = ParagraphStyle("KPISub", fontName=reg, fontSize=8.0, leading=10.5, textColor=INK_SECONDARY)

    n = max(1, len(cards))
    col_w = total_width / n
    cells = [
        [
            Paragraph(_esc(lbl), lbl_st),
            Paragraph(_esc(val), val_st),
            Paragraph(_esc(sub), sub_st),
        ]
        for lbl, val, sub in cards
    ]
    tbl = Table([cells], colWidths=[col_w] * n, hAlign="LEFT")
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SURFACE_CARD),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER_SUBTLE),
                ("INNERGRID", (0, 0), (-1, -1), 0.6, colors.white),
                ("LINEABOVE", (0, 0), (-1, 0), 2.2, ACCENT_NAVY),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return tbl


def build_2x2_card_grid(
    cards: Sequence[tuple[str, Sequence[tuple[str, str]]]],
    *,
    total_width: float = REPORT_PRINTABLE_W,
) -> Table:
    """Build a balanced 2x2 grid of discipline summary cards filling 100% of A4 width."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    hdr_st = ParagraphStyle("CardHdr", fontName=bold, fontSize=10.5, leading=14, textColor=ACCENT_NAVY, spaceAfter=4)
    row_st = ParagraphStyle("CardRow", fontName=reg, fontSize=9.5, leading=13.5, textColor=INK_PRIMARY)

    rendered_cards: list[list[Paragraph]] = []
    for title, kv_pairs in cards:
        flow: list[Paragraph] = [Paragraph(_esc(title), hdr_st)]
        for k, v in kv_pairs:
            flow.append(Paragraph(f"<b>{_esc(k)}:</b> {_esc(v)}", row_st))
        rendered_cards.append(flow)

    while len(rendered_cards) % 2 != 0:
        rendered_cards.append([Paragraph("", row_st)])

    grid_rows: list[list[Any]] = []
    for i in range(0, len(rendered_cards), 2):
        grid_rows.append([rendered_cards[i], rendered_cards[i + 1]])

    col_w = total_width / 2.0
    tbl = Table(grid_rows, colWidths=[col_w, col_w], hAlign="LEFT")
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SURFACE_ZEBRA),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER_SUBTLE),
                ("INNERGRID", (0, 0), (-1, -1), 4.0, colors.white),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return tbl


def make_report_page_decorator(
    *,
    doc_code: str,
    doc_title_th: str,
    project_name: str,
    project_code: str,
    short_ref: str,
    status_label: str = "แบบเบื้องต้น · รอวิศวกรรับรอง (PRELIMINARY)",
):
    """Return ReportLab `onFirstPage` / `onLaterPages` callback for clean A4 headers & footers."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)

    def _decorate(canvas: Canvas, doc: Any) -> None:
        canvas.saveState()
        pw, ph = doc.pagesize
        m = REPORT_MARGIN

        # Top subtle accent bar + running header
        canvas.setFillColor(ACCENT_NAVY)
        canvas.rect(m, ph - 11.5 * mm, pw - 2 * m, 1.4 * mm, fill=1, stroke=0)

        title = f"{doc_code} · {doc_title_th}"
        project = project_label(project_name, project_code)
        if doc_code == "OWNER-SUMMARY" and doc.page == 1 and project_code:
            existing = getattr(doc, "keywords", None) or ()
            parts = [existing] if isinstance(existing, str) else [str(item) for item in existing]
            parts.append(f"SCAFFOLD {doc_code} {project_code}")
            canvas.setKeywords(" ".join(dict.fromkeys(item.strip() for item in parts if item and item.strip())))
        width = pw - 2 * m
        gap = 4 * mm
        title_w = stringWidth(title, bold, 8.5)
        project_w = stringWidth(project, reg, 8.0)
        status_w = stringWidth(status_label, reg, 7.5)

        canvas.setFont(bold, 8.5)
        canvas.setFillColor(INK_PRIMARY)
        canvas.drawString(m, ph - 9.5 * mm, title)

        # Reserve separate rows within the 22 mm header when the two labels meet.
        canvas.setFillColor(INK_MUTED)
        canvas.setFont(reg, min(8.0, 8.0 * width / max(project_w, 1.0)))
        if title_w + gap + project_w <= width:
            canvas.drawRightString(pw - m, ph - 9.5 * mm, project)
        elif project_w + gap + status_w <= width:
            canvas.drawString(m, ph - 15.0 * mm, project)
        else:
            canvas.drawString(m, ph - 19.5 * mm, project)

        # Subtle right-aligned status pill under top accent (no giant diagonal watermark!)
        canvas.setFont(reg, 7.5)
        canvas.setFillColor(STATUS_PRELIM_FG)
        canvas.drawRightString(pw - m, ph - 15.0 * mm, status_label)

        # Bottom running footer line + Thai engineering disclaimer + page number
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.5)
        canvas.line(m, 13.5 * mm, pw - m, 13.5 * mm)

        canvas.setFont(reg, 7.8)
        canvas.setFillColor(INK_MUTED)
        canvas.drawString(
            m,
            9.5 * mm,
            f"เอกสารออกแบบเบื้องต้นโดย SCAFFOLD — ต้องผ่านการตรวจสอบและลงนามจากวิศวกร/สถาปนิกผู้มีใบอนุญาตก่อนก่อสร้าง · {short_ref}",
        )
        canvas.setFont(bold, 8.2)
        canvas.setFillColor(INK_SECONDARY)
        canvas.drawRightString(pw - m, 9.5 * mm, f"หน้า {doc.page}")
        canvas.restoreState()

    return _decorate


# ── A3 Engineering Sheet Helpers (IngeTrazo Style) ────────────────────────


def _issue_footer(c: Canvas, page_w: float, inset: float, font: str, size: float,
                  short_ref: str, baseline: float) -> None:
    """Leave accountable names and registration blank for actual signatures."""
    fields = "รุ่น ____   ผู้เขียน __________   ผู้ตรวจ __________   ผู้รับรอง __________   เลขใบอนุญาต __________"
    notice = f"SCAFFOLD PRELIMINARY · NOT FOR CONSTRUCTION — ENGINEER REVIEW REQUIRED · {short_ref}"
    available = page_w - 2 * inset - 4 * mm
    if c.stringWidth(notice + fields, font, size) > available:
        notice = "PRELIMINARY · NOT FOR CONSTRUCTION · ENGINEER REVIEW REQUIRED"
    if c.stringWidth(notice + fields, font, size) > available:
        fields = "รุ่น ____   ผู้เขียน ______   ผู้ตรวจ ______   ผู้รับรอง ______   เลขใบอนุญาต ______"
    if c.stringWidth(notice + fields, font, size) > available:
        notice = "PRELIMINARY · NOT FOR CONSTRUCTION"
    c.setFont(font, size)
    c.setFillColor(INK_MUTED)
    c.drawString(inset, baseline, notice)
    c.drawRightString(page_w - inset, baseline, fields)


def draw_dated_issue_footer(c: Canvas, page_w: float, inset: float, audit_tag: str) -> None:
    """Date the custom A2 and A6 frames using the same source clock as the other sheets."""
    date = render_source_time().strftime("%d %b %Y").upper()
    ref = f"{short_audit_ref(audit_tag)} · {render_source_date_label()} {date}"
    _issue_footer(c, page_w, inset, get_pdf_font_name(), 7.5, ref, 5.5 * mm)


def draw_ingetrazo_sheet_frame(
    c: Canvas,
    page_w: float,
    page_h: float,
    *,
    project_name: str,
    project_code: str,
    drawing_title_th: str,
    drawing_title_en: str,
    scale_text: str,
    sheet_no: str,
    status_text: str = "แบบเบื้องต้น · รอวิศวกรรับรอง",
    short_ref: str = "REF: SCAFFOLD",
    date_str: str | None = None,
) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float]]:
    """Draw IngeTrazo-style rounded A3 border, compact bottom-right Title Block & header status ribbon.

    Returns `(left_drawing_rect_pt, right_info_panel_rect_pt)` as `(x, y_bot, w, h)` in PDF points.
    """
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    inset = SHEET_BORDER_INSET_MM * mm
    rad = SHEET_CORNER_RADIUS_MM * mm
    today = date_str or render_source_time().strftime("%Y-%m-%d")

    c.saveState()
    # White clean sheet background
    c.setFillColor(colors.white)
    c.rect(0, 0, page_w, page_h, fill=1, stroke=0)

    # Outer IngeTrazo rounded frame
    c.setStrokeColor(SLATE_HEADER)
    c.setLineWidth(0.9)
    c.roundRect(inset, inset, page_w - 2 * inset, page_h - 2 * inset, rad, fill=0, stroke=1)

    # Subtle top status bar (replaces ugly giant diagonal watermarks)
    bar_h = 6.5 * mm
    bar_y = page_h - inset - bar_h
    c.setFillColor(SURFACE_CARD)
    c.rect(inset + 0.5, bar_y, page_w - 2 * inset - 1.0, bar_h - 0.5, fill=1, stroke=0)
    c.setStrokeColor(BORDER_SUBTLE)
    c.setLineWidth(0.5)
    c.line(inset, bar_y, page_w - inset, bar_y)

    c.setFont(bold, 9.0)
    c.setFillColor(INK_PRIMARY)
    c.drawString(inset + 4 * mm, bar_y + 2.0 * mm, f"{drawing_title_th}  |  {drawing_title_en}")
    c.setFont(reg, 8.0)
    c.setFillColor(STATUS_PRELIM_FG)
    c.drawRightString(page_w - inset - 4 * mm, bar_y + 2.0 * mm, f"สถานะ: {status_text}")

    # Compact IngeTrazo Title Block at bottom-right (140 x 48 mm)
    tb_w = min(140.0 * mm, page_w * 0.36)
    tb_h = 48.0 * mm
    tb_x = page_w - inset - tb_w - 2.0 * mm
    tb_y = inset + 2.0 * mm

    c.setFillColor(colors.white)
    c.setStrokeColor(SLATE_HEADER)
    c.setLineWidth(0.8)
    c.roundRect(tb_x, tb_y, tb_w, tb_h, 2.0 * mm, fill=1, stroke=1)

    # 6 horizontal rows inside title block
    label_col_w = 34.0 * mm
    row_specs = [
        ("โครงการ / PROJECT", project_label(project_name, project_code)),
        ("แบบแสดง / DRAWING", f"{drawing_title_th} ({drawing_title_en})"),
        ("มาตราส่วน / SCALE", scale_text),
        ("วันที่ / DATE", today),
        ("แผ่นที่ / SHEET", sheet_no),
        ("สถานะ / STATUS", status_text),
    ]
    n_rows = len(row_specs)
    row_h = tb_h / n_rows

    # Vertical divider between label column and value column
    c.setStrokeColor(BORDER_SUBTLE)
    c.setLineWidth(0.5)
    c.line(tb_x + label_col_w, tb_y, tb_x + label_col_w, tb_y + tb_h)

    for idx, (lbl, val) in enumerate(row_specs):
        ry_top = tb_y + tb_h - idx * row_h
        ry_bot = ry_top - row_h
        if idx > 0:
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.45)
            c.line(tb_x, ry_top, tb_x + tb_w, ry_top)
        # Subtle fill for label column
        c.setFillColor(SURFACE_ZEBRA)
        c.rect(tb_x + 0.5, ry_bot + 0.4, label_col_w - 0.8, row_h - 0.8, fill=1, stroke=0)

        c.setFont(bold, 7.8)
        c.setFillColor(INK_SECONDARY)
        c.drawString(tb_x + 2.2 * mm, ry_bot + row_h * 0.32, lbl)

        c.setFont(bold if idx in (0, 1, 4) else reg, 8.5 if idx in (0, 1) else 8.2)
        c.setFillColor(INK_PRIMARY if idx != 5 else STATUS_PRELIM_FG)
        # Fit text cleanly inside value column
        max_chars = 46 if idx in (0, 1) else 42
        disp_val = val if len(val) <= max_chars else val[: max_chars - 1] + "…"
        c.drawString(tb_x + label_col_w + 2.5 * mm, ry_bot + row_h * 0.32, disp_val)

    # Discreet bottom-left footer outside border
    _issue_footer(c, page_w, inset, reg, 7.5, short_ref, 5.5 * mm)

    c.restoreState()

    # Compute clean Left Drawing Zone and Right Info Panel above Title Block
    left_x = inset + 4.0 * mm
    left_y = inset + 5.0 * mm
    left_w = (tb_x - 4.0 * mm) - left_x
    left_h = (bar_y - 4.0 * mm) - left_y

    right_x = tb_x
    right_y = tb_y + tb_h + 4.0 * mm
    right_w = tb_w
    right_h = (bar_y - 4.0 * mm) - right_y

    return (left_x, left_y, left_w, left_h), (right_x, right_y, right_w, right_h)


def draw_ingetrazo_view_title(
    c: Canvas,
    center_x: float,
    y: float,
    title_th: str,
    title_en: str,
    scale_text: str,
) -> None:
    """Draw an IngeTrazo-style bold underlined view title + scale subtitle below a drawing."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    c.saveState()
    label = f"{title_th} ({title_en})" if title_en else title_th
    c.setFont(bold, 10.5)
    c.setFillColor(INK_PRIMARY)
    c.drawCentredString(center_x, y, label)
    tw = c.stringWidth(label, bold, 10.5)
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.9)
    c.line(center_x - tw / 2.0, y - 2.2, center_x + tw / 2.0, y - 2.2)

    c.setFont(reg, 8.5)
    c.setFillColor(INK_SECONDARY)
    c.drawCentredString(center_x, y - 12.0, f"มาตราส่วน {scale_text}")
    c.restoreState()


def draw_right_panel_table(
    c: Canvas,
    x: float,
    y_top: float,
    width: float,
    *,
    section_title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    col_ratios: Sequence[float] | None = None,
    right_align_cols: set[int] | None = None,
    font_size: float = 8.2,
    row_height: float = 14.5,
) -> float:
    """Draw a compact crisp table inside the A3 Right Info Panel and return next available y_top."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    n_cols = len(headers)
    if col_ratios and len(col_ratios) == n_cols:
        s_rat = sum(col_ratios)
        col_ws = [width * (r / s_rat) for r in col_ratios]
    else:
        col_ws = [width / max(1, n_cols)] * n_cols
    r_align = right_align_cols or set()

    c.saveState()
    cur_y = y_top
    # Section header
    c.setFont(bold, 9.5)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x, cur_y - 10.0, section_title)
    cur_y -= 14.0

    # Table header bar
    hdr_h = row_height + 2.0
    c.setFillColor(SLATE_HEADER)
    c.rect(x, cur_y - hdr_h, width, hdr_h, fill=1, stroke=0)
    c.setFont(bold, font_size)
    c.setFillColor(colors.white)
    cx = x
    for idx, (h_txt, cw) in enumerate(zip(headers, col_ws, strict=True)):
        if idx in r_align:
            c.drawRightString(cx + cw - 4.0, cur_y - hdr_h + 4.5, str(h_txt))
        else:
            c.drawString(cx + 4.0, cur_y - hdr_h + 4.5, str(h_txt))
        cx += cw
    cur_y -= hdr_h

    # Table body rows
    c.setFont(reg, font_size)
    for r_i, row in enumerate(rows):
        if r_i % 2 == 1:
            c.setFillColor(SURFACE_ZEBRA)
            c.rect(x, cur_y - row_height, width, row_height, fill=1, stroke=0)
        c.setStrokeColor(BORDER_LIGHT)
        c.setLineWidth(0.35)
        c.line(x, cur_y - row_height, x + width, cur_y - row_height)
        c.setFillColor(INK_PRIMARY)
        cx = x
        for idx, (val, cw) in enumerate(zip(row, col_ws, strict=True)):
            txt = str(val if val is not None else "-")
            # Truncate cleanly if text exceeds cell width
            while len(txt) > 3 and c.stringWidth(txt, reg, font_size) > cw - 7.0:
                txt = txt[:-2] + "…"
            if idx in r_align:
                c.drawRightString(cx + cw - 4.0, cur_y - row_height + 4.0, txt)
            else:
                c.drawString(cx + 4.0, cur_y - row_height + 4.0, txt)
            cx += cw
        cur_y -= row_height

    # Outer table border
    total_h = (y_top - 14.0) - cur_y
    c.setStrokeColor(BORDER_SUBTLE)
    c.setLineWidth(0.5)
    c.rect(x, cur_y, width, total_h, fill=0, stroke=1)
    c.restoreState()
    return cur_y - 10.0


def draw_right_panel_notes(
    c: Canvas,
    x: float,
    y_top: float,
    width: float,
    *,
    section_title: str,
    notes: Sequence[str],
    font_size: float = 8.2,
    line_height: float = 12.0,
    min_y: float = 190.0,
) -> float:
    """Draw cleanly wrapped bulleted engineering notes inside the A3 Right Info Panel."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    c.saveState()
    cur_y = y_top
    c.setFont(bold, 9.5)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x, cur_y - 10.0, section_title)
    c.setStrokeColor(ACCENT_NAVY)
    c.setLineWidth(0.6)
    c.line(x, cur_y - 12.5, x + width, cur_y - 12.5)
    cur_y -= 20.0

    c.setFont(reg, font_size)
    c.setFillColor(INK_PRIMARY)
    max_w = width - 8.0
    for note in notes:
        clean = humanize_warning(note)
        if not clean:
            continue
        words = clean.split()
        lines: list[str] = []
        buf = "•"
        for w in words:
            trial = f"{buf} {w}"
            if c.stringWidth(trial, reg, font_size) <= max_w:
                buf = trial
            else:
                lines.append(buf)
                buf = f"  {w}"
        if buf:
            lines.append(buf)
        for ln in lines:
            if cur_y < min_y:
                break
            c.drawString(x + 2.0, cur_y, ln)
            cur_y -= line_height
        cur_y -= 2.0
    c.restoreState()
    return cur_y - 6.0


def draw_typical_footing_section(
    c: Canvas,
    x: float,
    y_bot: float,
    width: float,
    height: float,
    *,
    footing_code: str,
    b_m: float,
    h_m: float,
    rebar_text: str,
    concrete_grade_ksc: float,
    cover_mm: float | None = None,
) -> None:
    """Draw a crisp IngeTrazo-inspired vector Typical Footing Section diagram on C4 Sheet 1."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    c.saveState()

    # Card frame
    c.setFillColor(colors.white)
    c.setStrokeColor(BORDER_SUBTLE)
    c.setLineWidth(0.6)
    c.roundRect(x, y_bot, width, height, 2.0 * mm, fill=1, stroke=1)

    c.setFont(bold, 11.0)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x + 4.0 * mm, y_bot + height - 15.0,
                 f"รูปตัดฐานราก {footing_code} (Footing Section / NTS)")

    # Diagram center geometry
    cx = x + width * 0.44
    pad_w = width * 0.48
    pad_h = height * 0.20
    pad_y = y_bot + height * 0.22
    ped_w = pad_w * 0.22
    ped_h = height * 0.36
    ped_y = pad_y + pad_h
    ngl_y = ped_y + ped_h * 0.72

    # Footing concrete pad
    c.setFillColor(ARCH_CONCRETE_FILL)
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.9)
    c.rect(cx - pad_w / 2.0, pad_y, pad_w, pad_h, fill=1, stroke=1)

    # Pedestal & column neck
    c.rect(cx - ped_w / 2.0, ped_y, ped_w, ped_h, fill=1, stroke=1)

    # Ground line (N.G.L.)
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(0.7)
    c.line(x + 6 * mm, ngl_y, cx - ped_w / 2.0, ngl_y)
    c.line(cx + ped_w / 2.0, ngl_y, x + width - 6 * mm, ngl_y)

    # Bottom steel reinforcement bars (dark navy) + dowel hooks
    c.setStrokeColor(ACCENT_NAVY)
    c.setLineWidth(1.3)
    rb_y = pad_y + 6.0
    c.line(cx - pad_w / 2.0 + 6.0, rb_y, cx + pad_w / 2.0 - 6.0, rb_y)
    c.line(cx - pad_w / 2.0 + 6.0, rb_y, cx - pad_w / 2.0 + 6.0, pad_y + pad_h - 5.0)
    c.line(cx + pad_w / 2.0 - 6.0, rb_y, cx + pad_w / 2.0 - 6.0, pad_y + pad_h - 5.0)
    # Column dowels
    c.line(cx - ped_w / 2.0 + 4.0, rb_y + 2.0, cx - ped_w / 2.0 + 4.0, ped_y + ped_h - 3.0)
    c.line(cx + ped_w / 2.0 - 4.0, rb_y + 2.0, cx + ped_w / 2.0 - 4.0, ped_y + ped_h - 3.0)

    # Clean right-side callouts (>= 10.0 pt Extra-Large)
    c.setFont(reg, 10.0)
    c.setFillColor(INK_PRIMARY)
    call_x = cx + pad_w / 2.0 + 6.0
    c.drawString(call_x, ngl_y + 3.0, "ระดับดิน (N.G.L.)")
    c.drawString(call_x, ped_y + ped_h * 0.30, "ตอม่อรับเสา")
    c.drawString(call_x, pad_y + pad_h * 0.52, f"B={b_m:.2f} หนา {h_m:.2f} ม.")
    c.drawString(x + 4 * mm, y_bot + 22.0, f"เหล็กเสริม: {rebar_text}")
    c.drawString(x + 4 * mm, y_bot + 8.0,
                 f"คอนกรีต fc' {concrete_grade_ksc:g} ksc"
                 + (f" · ระยะหุ้ม {cover_mm:g} มม." if cover_mm is not None else ""))
    # The run has no source for these site items, so the detail says so.
    c.drawString(x + 4 * mm, y_bot + 36.0, "ระดับก้นฐาน ทราย คอนกรีตหยาบ: รอผลดิน/วิศวกร")
    c.restoreState()


# ── GO-Engineering Extra-Large Hybrid Chrome & Adaptive Sheet System ──────


@dataclass(frozen=True)
class SheetTypography:
    """Extra-Large screen-readable typography scaled proportionally to ISO sheet size.

    Base values are calibrated on A3 (297 mm short edge) with a hard >= 10.0 pt
    floor and scaled by `short_edge_mm / 297.0` on larger sheets (e.g. x1.41 on A2)
    so full-page screen legibility stays identically bold across sheet sizes.
    """

    scale_factor: float
    sheet_title: float
    section_heading: float
    room_name: float
    body: float
    table_header: float
    min_label: float
    tb_label: float
    tb_value: float

    @classmethod
    def for_page(cls, page_size: tuple[float, float]) -> SheetTypography:
        short_mm = min(page_size[0], page_size[1]) / mm
        k = max(1.0, short_mm / 297.0)
        return cls(
            scale_factor=k,
            sheet_title=round(18.0 * k, 1),
            section_heading=round(14.0 * k, 1),
            room_name=round(13.5 * k, 1),
            body=round(11.5 * k, 1),
            table_header=round(11.0 * k, 1),
            min_label=round(10.5 * k, 1),
            tb_label=round(10.5 * k, 1),
            tb_value=round(11.5 * k, 1),
        )


def adaptive_sheet_viewport_mm(
    sheet_size: str,
    orientation: str,
    *,
    plan_width_ratio: float = 0.56,
) -> tuple[float, float, float, float]:
    """Return `(plan_w_mm, plan_h_mm, panel_w_mm, panel_h_mm)` for Hybrid Chrome.

    Used BEFORE rendering to select exact standard metric drawing scales so the
    chosen scale matches the real drawable plan zone 1:1.
    """
    from app.services.generators.drawing_conventions import paper_size_mm

    w_mm, h_mm = paper_size_mm(sheet_size, orientation)
    short_mm = min(w_mm, h_mm)
    k = max(1.0, short_mm / 297.0)
    inset = SHEET_BORDER_INSET_MM
    inner_w = w_mm - 2.0 * inset
    inner_h = h_mm - 2.0 * inset
    header_h = 14.0 * k
    gap = 4.0 * k

    if h_mm > w_mm:
        # Portrait: Top header + Full-width bottom title strip
        tb_h = 44.0 * k
        body_h = inner_h - header_h - tb_h - 2.0 * gap
        body_w = inner_w - 2.0 * gap
        plan_w = (body_w - gap) * plan_width_ratio
        panel_w = (body_w - gap) - plan_w
        return (plan_w, body_h, panel_w, body_h)

    # Landscape: Full-height Right Vertical Sidebar (GO Engineering style)
    sidebar_w = GO_ENG_SIDEBAR_WIDTH_MM * k
    body_w = inner_w - sidebar_w - 3.0 * gap
    body_h = inner_h - header_h - 2.0 * gap
    plan_w = (body_w - gap) * plan_width_ratio
    panel_w = (body_w - gap) - plan_w
    return (plan_w, body_h, panel_w, body_h)


def project_lines(c: Canvas, text: str, font: str, size: float, width: float, *, compact: bool = False) -> list[str]:
    """Measure the complete project identity at print size, keeping spaced words intact when possible.

    Compact mode is the final fallback for fixed-height fields after the smallest readable size.
    The same cluster boundaries apply to unspaced names and long project codes in either mode.
    """
    lines: list[str] = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}" if line else word
        if c.stringWidth(candidate, font, size) <= width:
            line = candidate
            continue
        if not compact and c.stringWidth(word, font, size) <= width:
            lines.append(line)
            line = word
            continue

        # A token wider than the field has to flow across lines. Keep the vowel or
        # tone mark with its base, including Thai preposed and spacing vowels.
        clusters: list[str] = []
        for char in word:
            if clusters and (
                category(char).startswith("M")
                or (clusters[-1] in "เแโใไ" and "ก" <= char <= "ฮ")
                or (
                    char in "ะาำ"
                    and any("ก" <= ch <= "ฮ" for ch in clusters[-1])
                    and (not any(ch in "ะาำ" for ch in clusters[-1])
                         or (char == "ะ" and clusters[-1].endswith("า")))
                )
            ):
                clusters[-1] += char
            else:
                clusters.append(char)
        space = " " if line else ""
        for cluster in clusters:
            candidate = line + space + cluster
            if c.stringWidth(candidate, font, size) > width:
                if not line or c.stringWidth(cluster, font, size) > width:
                    raise ValueError("A project title character exceeds the available width")
                lines.append(line)
                line = cluster
            else:
                line = candidate
            space = ""
    if line:
        lines.append(line)
    return lines or ["-"]


def _draw_project_lines(
    c: Canvas, x: float, top: float, lines: list[str], font: str, size: float,
) -> None:
    c.setFont(font, size)
    c.setFillColor(INK_PRIMARY)
    for i, line in enumerate(lines):
        c.drawString(x, top - (1.05 + i * 1.38) * size, line)


def _draw_fitted_lines(
    c: Canvas,
    x: float,
    y_top: float,
    max_w: float,
    text: str,
    *,
    font_name: str,
    font_size: float,
    max_lines: int = 2,
    leading: float | None = None,
    color: colors.Color = INK_PRIMARY,
) -> float:
    """Draw wrapped text within `max_w` up to `max_lines`, never dropping below `font_size`."""
    lead = leading if leading is not None else font_size * 1.38
    lines = simpleSplit(str(text or "-"), font_name, font_size, max(max_w, 10.0))
    if not lines:
        lines = ["-"]
    fitted: list[str] = []
    for line in lines:
        if c.stringWidth(line, font_name, font_size) <= max_w:
            fitted.append(line)
            continue
        fragments: list[str] = []
        for char in line:
            if fragments and category(char).startswith("M"):
                fragments[-1] += char
            else:
                fragments.append(char)
        chunk = ""
        for fragment in fragments:
            if chunk and c.stringWidth(chunk + fragment, font_name, font_size) > max_w:
                fitted.append(chunk)
                chunk = ""
            chunk += fragment
        if chunk:
            fitted.append(chunk)
    lines = fitted
    if len(lines) > max_lines:
        kept = lines[:max_lines]
        last = kept[-1]
        while len(last) > 2 and c.stringWidth(last + "…", font_name, font_size) > max_w:
            last = last[:-1]
        kept[-1] = last.rstrip() + "…"
        lines = kept
    c.setFont(font_name, font_size)
    c.setFillColor(color)
    cur_y = y_top - font_size * 1.05
    for ln in lines:
        c.drawString(x, cur_y, ln)
        cur_y -= lead
    return cur_y


def house_locator_rect(page_size: tuple[float, float]) -> tuple[float, float, float, float]:
    """Shared header bounds so the sheet title and locator use disjoint slots."""
    page_w, page_h = page_size
    typo = SheetTypography.for_page(page_size)
    k = typo.scale_factor
    inset = SHEET_BORDER_INSET_MM * mm
    header_h = 14.0 * k * mm
    header_y = page_h - inset - header_h
    is_portrait = page_h > page_w
    if is_portrait:
        # Leave right 33% clear for status pill
        right_edge = page_w - inset - (page_w - 2.0 * inset) * 0.33 - 2.0 * mm
        loc_w = 54.0 * k * mm
    else:
        sidebar_w = GO_ENG_SIDEBAR_WIDTH_MM * k * mm
        right_edge = page_w - inset - sidebar_w - 2.0 * k * mm
        loc_w = 84.0 * k * mm
    return (right_edge - loc_w, header_y + 1.0 * k * mm, loc_w, header_h - 2.0 * k * mm)


def draw_go_eng_hybrid_sheet_chrome(
    c: Canvas,
    page_w: float,
    page_h: float,
    *,
    project_name: str,
    project_code: str,
    drawing_title_th: str,
    drawing_title_en: str,
    scale_text: str,
    sheet_no: str,
    sheet_tag: str = "A3P",
    status_text: str = "แบบเบื้องต้น · รอวิศวกรรับรอง",
    short_ref: str = "REF: SCAFFOLD",
    date_str: str | None = None,
    plan_width_ratio: float = 0.56,
    show_side_panel: bool = True,
    reserve_house_locator: bool = False,
) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float], SheetTypography]:
    """Draw GO-Engineering Hybrid Sheet Chrome (Zero diagonal watermarks, Extra-Large >=10pt).

    - Landscape (`page_w >= page_h`): Full-Height Right Vertical Sidebar Title Block (68*k mm)
      + Clean Top Header Bar -> 3-column GO Engineering composition (Plan | Schedule | Sidebar).
    - Portrait (`page_h > page_w`): Full-Width Bottom Title Strip (42*k mm) + Clean Top Header
      Bar -> maximizes full width for Left Plan Zone + Right Schedule/Detail Column.

    Returns `(plan_rect_pt, side_panel_rect_pt, typo)` where rects are `(x, y_bot, w, h)`.
    """
    typo = SheetTypography.for_page((page_w, page_h))
    k = typo.scale_factor
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    inset = SHEET_BORDER_INSET_MM * mm
    gap = 4.0 * k * mm
    today = date_str or render_source_time().strftime("%d %b %Y").upper()
    is_portrait = page_h > page_w
    project = project_label(project_name, project_code)

    c.saveState()
    # Solid white background (PDF/A-2b safe)
    c.setFillColor(colors.white)
    c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)

    # Outer crisp border
    c.setStrokeColor(SLATE_HEADER)
    c.setLineWidth(1.1)
    c.rect(inset, inset, page_w - 2.0 * inset, page_h - 2.0 * inset, fill=0, stroke=1)

    header_h = 14.0 * k * mm

    def fit_header_title(line: str, width: float) -> str:
        size = typo.sheet_title
        if reserve_house_locator:
            left = house_locator_rect((page_w, page_h))[0]
            width = min(width, left - inset - 10.0 * k * mm)
            size = max(typo.min_label, min(size, (width - 0.1) / c.stringWidth(line, bold, 1)))
            c.setFont(bold, size)
        if c.stringWidth(line, bold, size) > width:
            line = drawing_title_en
        while len(line) > 8 and c.stringWidth(line, bold, size) > width:
            line = line[:-2] + "…"
        return line

    if is_portrait:
        tb_h = 44.0 * k * mm
        header_y = page_h - inset - header_h
        tb_y = inset

        # Top Header Strip (uses SURFACE_ZEBRA so RCP_LIGHT_FILL/SURFACE_CARD stays unique to symbols)
        c.setFillColor(SURFACE_ZEBRA)
        c.rect(inset + 0.6, header_y, page_w - 2.0 * inset - 1.2, header_h - 0.6, fill=1, stroke=0)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(1.4)
        c.line(inset, header_y, page_w - inset, header_y)

        # Left GO-Eng accent slash bar
        c.setFillColor(ACCENT_NAVY)
        c.rect(inset + 3.0 * k * mm, header_y + 2.8 * k * mm, 2.4 * k * mm, header_h - 5.6 * k * mm, fill=1, stroke=0)

        # Top title text
        c.setFont(bold, typo.sheet_title)
        c.setFillColor(INK_PRIMARY)
        title_line = f"{drawing_title_th}  |  {drawing_title_en}"
        max_title_w = (page_w - 2.0 * inset) * 0.66 - 9 * k * mm
        title_line = fit_header_title(title_line, max_title_w)
        c.drawString(inset + 7.5 * k * mm, header_y + header_h * 0.34, title_line)

        # Top-right clean status pill (solid tint, zero alpha)
        pill_txt = f"{status_text}"
        pill_font = typo.min_label
        pill_w = min(c.stringWidth(pill_txt, bold, pill_font) + 8.0 * k * mm, (page_w - 2.0 * inset) * 0.31)
        pill_h = header_h - 4.4 * k * mm
        pill_x = page_w - inset - pill_w - 2.5 * k * mm
        pill_y = header_y + 2.2 * k * mm
        c.setFillColor(SURFACE_TINT_AMBER)
        c.setStrokeColor(STATUS_PRELIM_FG)
        c.setLineWidth(0.7)
        c.roundRect(pill_x, pill_y, pill_w, pill_h, 1.8 * mm, fill=1, stroke=1)
        while len(pill_txt) > 6 and c.stringWidth(pill_txt, bold, pill_font) > pill_w - 4.0 * k * mm:
            pill_txt = pill_txt[:-2] + "…"
        c.setFont(bold, pill_font)
        c.setFillColor(STATUS_PRELIM_FG)
        c.drawCentredString(pill_x + pill_w / 2.0, pill_y + pill_h * 0.28, pill_txt)

        # Full-Width Bottom Title Strip (42*k mm tall across full inner width)
        inner_w = page_w - 2.0 * inset
        c.setFillColor(colors.white)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(1.0)
        c.rect(inset, tb_y, inner_w, tb_h, fill=1, stroke=1)

        col_ratios = (0.19, 0.39, 0.21, 0.21)
        col_xs = [inset]
        for r in col_ratios:
            col_xs.append(col_xs[-1] + inner_w * r)

        pad_x = 3.0 * k * mm
        b1_w = col_xs[2] - col_xs[1] - 2.0 * pad_x
        project_size = typo.tb_value
        project_rows = project_lines(c, project, bold, project_size, b1_w)
        long_project = len(project_rows) > 2
        if long_project:
            # Use a full-width band within the existing strip. The drawing keeps its original scale.
            band_title = f"PROJECT / โครงการ   {project}"
            band_w = inner_w - 2 * pad_x
            project_rows = project_lines(c, band_title, bold, project_size, band_w)
            if len(project_rows) > 4:
                project_size = typo.min_label
                project_rows = project_lines(c, band_title, bold, project_size, band_w)
                if len(project_rows) > 6:
                    project_rows = project_lines(c, band_title, bold, project_size, band_w, compact=True)
            if len(project_rows) > 6:
                raise ValueError("Project identity exceeds the full-width drawing title strip")
            _draw_project_lines(c, inset + pad_x, tb_y + tb_h - 0.7 * k * mm, project_rows, bold, project_size)
        # Six rows at the minimum size still leave two full-height metadata lines.
        dense = len(project_rows) > 4
        fields_h = (12.5 if dense else 20.0) * k * mm if long_project else tb_h

        # Block 0: Dark Brand Panel
        b0_w = col_xs[1] - col_xs[0]
        c.setFillColor(SLATE_HEADER)
        c.rect(col_xs[0], tb_y, b0_w, fields_h, fill=1, stroke=0)
        c.setFillColor(ACCENT_NAVY)
        c.rect(col_xs[0], tb_y, 3.0 * k * mm, fields_h, fill=1, stroke=0)
        c.setFont(bold, typo.section_heading)
        c.setFillColor(colors.white)
        brand_x = col_xs[0] + 5.5 * k * mm
        brand_baseline = 6.5 if dense else 14.0 if long_project else 31.0
        c.drawString(brand_x, tb_y + brand_baseline * k * mm, "SCAFFOLD")
        c.setFont(reg, typo.min_label)
        c.setFillColor(BORDER_LIGHT)
        if not dense:
            c.drawString(brand_x, tb_y + (8.0 if long_project else 23.0) * k * mm, "ARCH · ENG")
        c.drawString(brand_x, tb_y + (1.2 if dense else 2.7 if long_project else 6.0) * k * mm, short_ref[:16])

        # Vertical dividers for blocks 1..3
        c.setStrokeColor(BORDER_STRONG)
        c.setLineWidth(0.7)
        for cx in col_xs[1:-1]:
            c.line(cx, tb_y, cx, tb_y + fields_h)
        # Mid horizontal divider across blocks 1..3
        mid_y = tb_y + (fields_h if long_project else tb_h * 0.5)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.6)
        c.line(inset if long_project else col_xs[1], mid_y, col_xs[-1], mid_y)

        # Block 1 top: PROJECT, bottom: DRAWING
        if not long_project:
            c.setFont(bold, typo.tb_label)
            c.setFillColor(INK_MUTED)
            c.drawString(col_xs[1] + pad_x, tb_y + tb_h - 4.8 * k * mm, "PROJECT / โครงการ")
            _draw_project_lines(c, col_xs[1] + pad_x, tb_y + tb_h - 7.6 * k * mm, project_rows, bold, project_size)
        c.setFont(bold, typo.tb_label)
        c.setFillColor(INK_MUTED)
        if not dense:
            c.drawString(col_xs[1] + pad_x, mid_y - 4.8 * k * mm, "DRAWING / แบบ")
        field_top = mid_y - (1.0 if dense else 7.6) * k * mm
        _draw_fitted_lines(
            c, col_xs[1] + pad_x, field_top, b1_w,
            f"{drawing_title_th} ({drawing_title_en})",
            font_name=bold, font_size=typo.min_label, max_lines=2, color=INK_PRIMARY,
        )

        # Block 2 top: SHEET, bottom: SCALE
        b2_w = col_xs[3] - col_xs[2] - 2.0 * pad_x
        c.setFont(bold, typo.tb_label)
        c.setFillColor(INK_MUTED)
        if not dense:
            c.drawString(col_xs[2] + pad_x, tb_y + fields_h - 4.8 * k * mm, "SHEET / แผ่นที่")
        sheet_top = 1.0 if dense else 6.0 if long_project else 8.2
        _draw_fitted_lines(
            c, col_xs[2] + pad_x, tb_y + fields_h - sheet_top * k * mm, b2_w,
            f"{sheet_no}  ·  {today}" if dense else sheet_no,
            font_name=bold, font_size=typo.min_label if dense else typo.section_heading, max_lines=1, color=ACCENT_NAVY,
        )
        if not long_project:
            c.setFont(bold, typo.tb_label)
            c.setFillColor(INK_MUTED)
            c.drawString(col_xs[2] + pad_x, mid_y - 4.8 * k * mm, "SCALE / มาตราส่วน")
        scale_top = 6.3 if dense else 12.9 if long_project else 8.2
        _draw_fitted_lines(
            c, col_xs[2] + pad_x, mid_y - scale_top * k * mm, b2_w,
            f"SCALE {scale_text} @ {sheet_tag}" if not scale_text.upper().startswith("SCALE") else f"{scale_text} @ {sheet_tag}",
            font_name=bold, font_size=typo.tb_value, max_lines=1, color=INK_PRIMARY,
        )

        # Block 3 top: DATE, bottom: STATUS
        b3_w = col_xs[4] - col_xs[3] - 2.0 * pad_x
        if not long_project:
            c.setFont(bold, typo.tb_label)
            c.setFillColor(INK_MUTED)
            c.drawString(col_xs[3] + pad_x, tb_y + tb_h - 4.8 * k * mm, "DATE / วันที่")
            _draw_fitted_lines(
                c, col_xs[3] + pad_x, tb_y + tb_h - 8.2 * k * mm, b3_w,
                today, font_name=bold, font_size=typo.tb_value, max_lines=1, color=INK_PRIMARY,
            )
            c.setFont(bold, typo.tb_label)
            c.setFillColor(INK_MUTED)
            c.drawString(col_xs[3] + pad_x, mid_y - 4.8 * k * mm, "STATUS / สถานะ")
        elif not dense:
            _draw_fitted_lines(
                c, col_xs[3] + pad_x, mid_y - 0.9 * k * mm, b3_w,
                f"{today} · STATUS", font_name=bold, font_size=typo.tb_label, max_lines=1, color=INK_MUTED,
            )
        _draw_fitted_lines(
            c, col_xs[3] + pad_x, field_top, b3_w,
            status_text, font_name=bold, font_size=typo.min_label, max_lines=2, color=STATUS_PRELIM_FG,
        )

        # Body zones above bottom title strip
        body_x = inset + gap
        body_y = tb_y + tb_h + gap
        body_w = inner_w - 2.0 * gap
        body_h = (header_y - gap) - body_y
        if show_side_panel:
            plan_w = (body_w - gap) * plan_width_ratio
            panel_w = (body_w - gap) - plan_w
            plan_rect = (body_x, body_y, plan_w, body_h)
            panel_rect = (body_x + plan_w + gap, body_y, panel_w, body_h)
            # Subtle vertical separator between plan and right schedule column
            sep_x = body_x + plan_w + gap * 0.5
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.6)
            c.line(sep_x, body_y, sep_x, body_y + body_h)
        else:
            plan_rect = (body_x, body_y, body_w, body_h)
            panel_rect = (body_x + body_w, body_y, 0.0, body_h)

    else:
        # Landscape: full-height right-hand title block.
        sidebar_w = GO_ENG_SIDEBAR_WIDTH_MM * k * mm
        sb_x = page_w - inset - sidebar_w
        sb_y = inset
        sb_h = page_h - 2.0 * inset
        main_right = sb_x
        header_y = page_h - inset - header_h

        # Top Header Strip (left of sidebar; uses SURFACE_ZEBRA)
        c.setFillColor(SURFACE_ZEBRA)
        c.rect(inset + 0.6, header_y, main_right - inset - 0.6, header_h - 0.6, fill=1, stroke=0)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(1.4)
        c.line(inset, header_y, main_right, header_y)
        c.setFillColor(ACCENT_NAVY)
        c.rect(inset + 3.0 * k * mm, header_y + 2.8 * k * mm, 2.4 * k * mm, header_h - 5.6 * k * mm, fill=1, stroke=0)
        c.setFont(bold, typo.sheet_title)
        c.setFillColor(INK_PRIMARY)
        title_line = f"{drawing_title_th}  |  {drawing_title_en}"
        max_tw = (main_right - inset) - 12.0 * k * mm
        title_line = fit_header_title(title_line, max_tw)
        c.drawString(inset + 7.5 * k * mm, header_y + header_h * 0.34, title_line)

        # Right Vertical Sidebar container
        c.setFillColor(colors.white)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(1.1)
        c.rect(sb_x, sb_y, sidebar_w, sb_h, fill=1, stroke=1)

        # Top Brand Box inside Sidebar (GO Engineering style)
        project_pad = 2.5 * k * mm
        project_width = sidebar_w - 2.0 * project_pad
        small_project_lines = project_lines(c, project, bold, typo.min_label, project_width)
        compact_brand = len(small_project_lines) > 20
        brand_h = (10.5 if compact_brand else 34.0) * k * mm
        brand_y = sb_y + sb_h - brand_h
        c.setFillColor(SLATE_HEADER)
        c.rect(sb_x, brand_y, sidebar_w, brand_h, fill=1, stroke=0)
        c.setFillColor(ACCENT_NAVY)
        c.rect(sb_x, brand_y, 3.5 * k * mm, brand_h, fill=1, stroke=0)
        c.setFont(bold, typo.sheet_title)
        c.setFillColor(colors.white)
        brand_offset = (8.0 if compact_brand else 14.5) * k * mm
        c.drawString(sb_x + 6.5 * k * mm, brand_y + brand_h - brand_offset, "SCAFFOLD")
        c.setFont(reg, typo.min_label)
        c.setFillColor(BORDER_LIGHT)
        if compact_brand:
            c.drawRightString(sb_x + sidebar_w - 2.5 * k * mm, brand_y + 3.1 * k * mm, "ARCH · ENG")
        else:
            c.drawString(sb_x + 6.5 * k * mm, brand_y + 11.5 * k * mm, "ARCHITECTURE &")
            c.drawString(sb_x + 6.5 * k * mm, brand_y + 5.0 * k * mm, "ENGINEERING")

        # Bottom mini brand strip
        foot_h = 16.0 * k * mm
        c.setFillColor(SURFACE_ZEBRA)
        c.rect(sb_x + 0.5, sb_y + 0.5, sidebar_w - 1.0, foot_h - 0.5, fill=1, stroke=0)
        c.setStrokeColor(BORDER_STRONG)
        c.setLineWidth(0.7)
        c.line(sb_x, sb_y + foot_h, sb_x + sidebar_w, sb_y + foot_h)
        c.setFont(bold, typo.min_label)
        c.setFillColor(INK_SECONDARY)
        c.drawString(sb_x + 4.0 * k * mm, sb_y + 9.0 * k * mm, "SCAFFOLD ENGINE")
        c.setFont(reg, typo.min_label)
        c.setFillColor(INK_MUTED)
        c.drawString(sb_x + 4.0 * k * mm, sb_y + 3.2 * k * mm, short_ref[:18])

        # Stacked Sidebar Metadata Rows
        scale_disp = (
            f"SCALE {scale_text} @ {sheet_tag}"
            if not scale_text.upper().startswith("SCALE")
            else f"{scale_text} @ {sheet_tag}"
        )
        sb_fields = [
            ("PROJECT / โครงการ", project, typo.tb_value, INK_PRIMARY, 1.35),
            ("DRAWING / แบบ", f"{drawing_title_th} {drawing_title_en}", typo.tb_value, INK_PRIMARY, 1.35),
            ("SHEET / แผ่นที่", sheet_no, typo.section_heading, ACCENT_NAVY, 0.90),
            ("SCALE / มาตราส่วน", scale_disp, typo.tb_value, INK_PRIMARY, 0.90),
            ("DATE / วันที่", today, typo.tb_value, INK_PRIMARY, 0.85),
            ("STATUS / สถานะ", status_text, typo.min_label, STATUS_PRELIM_FG, 1.15),
        ]
        # Measure and draw the same text when the project borrows space from a field.
        sb_fields = [(label, value.replace("\n", " "), size, color, weight)
                     for label, value, size, color, weight in sb_fields]
        avail_sb_h = brand_y - (sb_y + foot_h)
        total_weight = sum(f[4] for f in sb_fields)
        cur_top = brand_y
        pad_x = 3.5 * k * mm
        inner_sb_w = sidebar_w - 2.0 * pad_x
        # Lend the project cell only unused space in the other fields. Reserve their labels,
        # line heights and bottom padding even when the drawing title occupies three lines.
        heights = [avail_sb_h * field[4] / total_weight for field in sb_fields]
        spare = []
        for h, (_, value, size, _, weight) in zip(heights[1:], sb_fields[1:], strict=True):
            rows = 3 if weight >= 1.3 else 2
            if c.stringWidth(value, bold, size) <= inner_sb_w:
                rows = 1
            spare.append(max(0.0, h - 9.0 * k * mm - rows * 1.38 * size))
        for project_size, compact in ((typo.tb_value, False), (typo.min_label, False), (typo.min_label, True)):
            project_rows = (small_project_lines if project_size == typo.min_label and not compact else
                            project_lines(c, project, bold, project_size, project_width, compact=compact))
            needed = 9.0 * k * mm + len(project_rows) * 1.38 * project_size
            extra = max(0.0, needed - heights[0])
            if extra <= sum(spare):
                if extra:
                    heights[0] += extra
                    for i, free in enumerate(spare, start=1):
                        heights[i] -= extra * free / sum(spare)
                break
        else:
            raise ValueError("Project identity exceeds the drawing title sidebar")
        for idx, (lbl, val, fsize, col, weight) in enumerate(sb_fields):
            rh = heights[idx]
            r_bot = cur_top - rh
            if idx > 0:
                c.setStrokeColor(BORDER_SUBTLE)
                c.setLineWidth(0.6)
                c.line(sb_x, cur_top, sb_x + sidebar_w, cur_top)
            c.setFont(bold, typo.tb_label)
            c.setFillColor(INK_MUTED)
            c.drawString(sb_x + pad_x, cur_top - 5.2 * k * mm, lbl)
            if idx == 0:
                _draw_project_lines(c, sb_x + project_pad, cur_top - 8.2 * k * mm, project_rows, bold, project_size)
            else:
                _draw_fitted_lines(
                    c, sb_x + pad_x, cur_top - 8.2 * k * mm, inner_sb_w,
                    val, font_name=bold, font_size=fsize,
                    max_lines=3 if weight >= 1.3 else 2, color=col,
                )
            cur_top = r_bot

        # Main canvas left of Sidebar
        body_x = inset + gap
        body_y = inset + gap
        body_w = (main_right - gap) - body_x
        body_h = (header_y - gap) - body_y
        if show_side_panel:
            plan_w = (body_w - gap) * plan_width_ratio
            panel_w = (body_w - gap) - plan_w
            plan_rect = (body_x, body_y, plan_w, body_h)
            panel_rect = (body_x + plan_w + gap, body_y, panel_w, body_h)
            sep_x = body_x + plan_w + gap * 0.5
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.6)
            c.line(sep_x, body_y, sep_x, body_y + body_h)
        else:
            plan_rect = (body_x, body_y, body_w, body_h)
            panel_rect = (body_x + body_w, body_y, 0.0, body_h)

    # Discreet bottom-left footer outside border (>= min_label = 10*k pt, strictly inside page!)
    _issue_footer(c, page_w, inset, reg, typo.min_label, short_ref, 4.5 * mm)

    c.restoreState()
    return plan_rect, panel_rect, typo


def draw_go_eng_view_title(
    c: Canvas,
    left_x: float,
    y_top: float,
    title_th: str,
    title_en: str,
    scale_text: str,
    typo: SheetTypography,
    *,
    max_width: float | None = None,
) -> float:
    """Draw a GO-Engineering bold section title line (`FLOOR PLAN / แปลนพื้น | SCALE 1:50`)."""
    bold = get_pdf_font_name(bold=True)
    c.saveState()
    fs = typo.section_heading
    c.setFont(bold, fs)
    c.setFillColor(INK_PRIMARY)
    scale_clean = scale_text if scale_text.upper().startswith("SCALE") else f"SCALE {scale_text}"
    line = f"{title_en} / {title_th}  |  {scale_clean}" if title_en else f"{title_th}  |  {scale_clean}"
    if max_width is not None and c.stringWidth(line, bold, fs) > max_width:
        # Keep English title + scale intact on one crisp line without colliding with side column
        short_en = f"{title_en}  |  {scale_clean}" if title_en else f"{title_th}  |  {scale_clean}"
        if c.stringWidth(short_en, bold, fs) <= max_width:
            line = short_en
        else:
            # Step down to body size (>= min_label) only if still wider than column
            fs = max(typo.body, typo.min_label)
            c.setFont(bold, fs)
            line = short_en
    c.drawString(left_x, y_top - fs, line)
    c.restoreState()
    return y_top - fs * 1.45


def _complete_panel_table_row(
    row: Sequence[Any], column_widths: Sequence[float], font: str, font_size: float, title: str,
) -> tuple[list[list[str]], float]:
    cells = [simpleSplit(str(value if value is not None else "—"), font, font_size, width - 6) or [""]
             for value, width in zip(row, column_widths, strict=True)]
    if any(stringWidth(line, font, font_size) > width - 6
           for cell, width in zip(cells, column_widths, strict=True) for line in cell):
        raise ValueError(f"{title}: source cell exceeds readable column width")
    return cells, font_size * 1.55 + (max(map(len, cells)) - 1) * (font_size * 1.20)


def fit_go_eng_panel_table_rows(
    rows: Sequence[Sequence[Any]], *, width: float, height: float,
    col_ratios: Sequence[float], typo: SheetTypography, section_title: str,
) -> int:
    """Count complete rows that fit within the drawn panel at its normal type size."""
    font = get_pdf_font_name(bold=False)
    size = max(typo.body, typo.min_label)
    column_widths = [width * ratio / sum(col_ratios) for ratio in col_ratios]
    available = height - typo.section_heading * 1.32 - 2.5 * typo.scale_factor - size * 1.70
    count = 0
    for row in rows:
        _, row_height = _complete_panel_table_row(row, column_widths, font, size, section_title)
        if row_height > available:
            break
        count += 1
        available -= row_height
    return count


def draw_go_eng_panel_table(
    c: Canvas,
    x: float,
    y_top: float,
    width: float,
    *,
    section_title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    typo: SheetTypography,
    col_ratios: Sequence[float] | None = None,
    right_align_cols: set[int] | None = None,
    font_size: float | None = None,
    min_y: float = 20.0,
    require_complete: bool = False,
) -> float:
    """Draw an Extra-Large (>=10*k pt) GO-Engineering table inside the side panel.

    Automatically enforces `font_size >= typo.min_label` and returns the next `y_top`.
    """
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    fs = max(float(font_size) if font_size is not None else typo.body, typo.min_label)
    sec_fs = typo.section_heading
    row_h = fs * 1.55
    hdr_h = fs * 1.70

    n_cols = len(headers)
    if col_ratios and len(col_ratios) == n_cols:
        s_rat = sum(col_ratios)
        col_ws = [width * (r / s_rat) for r in col_ratios]
    else:
        col_ws = [width / max(1, n_cols)] * n_cols
    r_align = right_align_cols or set()
    lines_by_row: list[list[list[str]]] = []
    leading = fs * 1.20
    if require_complete:
        measurements = [_complete_panel_table_row(row, col_ws, reg, fs, section_title) for row in rows]
        lines_by_row = [cells for cells, _ in measurements]
        table_height = sum(height for _, height in measurements)
        if y_top - sec_fs * 1.32 - 2.5 * typo.scale_factor - hdr_h - table_height < min_y:
            raise ValueError(f"{section_title}: complete schedule cannot fit at its print size")

    c.saveState()
    cur_y = y_top
    # Section header with GO-Eng underline accent
    c.setFont(bold, sec_fs)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x, cur_y - sec_fs, section_title)
    cur_y -= sec_fs * 1.32
    c.setStrokeColor(ACCENT_NAVY)
    c.setLineWidth(1.0)
    c.line(x, cur_y, x + width, cur_y)
    cur_y -= 2.5 * typo.scale_factor

    if cur_y - hdr_h < min_y:
        c.restoreState()
        return cur_y

    # Table header bar
    table_top_y = cur_y
    c.setFillColor(SLATE_HEADER)
    c.rect(x, cur_y - hdr_h, width, hdr_h, fill=1, stroke=0)
    c.setFont(bold, fs)
    c.setFillColor(colors.white)
    cx = x
    for idx, (h_txt, cw) in enumerate(zip(headers, col_ws, strict=True)):
        ht = str(h_txt)
        while len(ht) > 2 and c.stringWidth(ht, bold, fs) > cw - 5.0:
            ht = ht[:-2] + "…"
        ty = cur_y - hdr_h + (hdr_h - fs * 0.72) / 2.0
        if idx in r_align:
            c.drawRightString(cx + cw - 3.0, ty, ht)
        else:
            c.drawString(cx + 3.0, ty, ht)
        cx += cw
    cur_y -= hdr_h

    # Table body rows (multi-line safe if a cell wraps, or clean fit without dropping font below min_label)
    c.setFont(reg, fs)
    for r_i, row in enumerate(rows):
        cells = lines_by_row[r_i] if require_complete else []
        actual_h = row_h + (max(map(len, cells)) - 1) * leading if cells else row_h
        if cur_y - actual_h < min_y:
            break
        if r_i % 2 == 1:
            c.setFillColor(SURFACE_ZEBRA)
            c.rect(x, cur_y - actual_h, width, actual_h, fill=1, stroke=0)
        c.setStrokeColor(BORDER_LIGHT)
        c.setLineWidth(0.4)
        c.line(x, cur_y - actual_h, x + width, cur_y - actual_h)
        c.setFillColor(INK_PRIMARY)
        cx = x
        ty = cur_y - row_h + (row_h - fs * 0.72) / 2.0
        for idx, (val, cw) in enumerate(zip(row, col_ws, strict=True)):
            if cells:
                lines = cells[idx]
            else:
                txt = str(val if val is not None else "-")
                while len(txt) > 2 and c.stringWidth(txt, reg, fs) > cw - 5.0:
                    txt = txt[:-2] + "…"
                lines = [txt]
            for line_index, line in enumerate(lines):
                baseline = ty - line_index * leading
                if idx in r_align:
                    c.drawRightString(cx + cw - 3.0, baseline, line)
                else:
                    c.drawString(cx + 3.0, baseline, line)
            cx += cw
        cur_y -= actual_h

    # Outer table frame
    c.setStrokeColor(BORDER_SUBTLE)
    c.setLineWidth(0.6)
    c.rect(x, cur_y, width, table_top_y - cur_y, fill=0, stroke=1)
    c.restoreState()
    return cur_y - 6.0 * typo.scale_factor


def draw_go_eng_panel_notes(
    c: Canvas,
    x: float,
    y_top: float,
    width: float,
    *,
    section_title: str,
    notes: Sequence[str],
    typo: SheetTypography,
    font_size: float | None = None,
    min_y: float = 20.0,
    spill: list[str] | None = None,
) -> float:
    """Draw Extra-Large (>=10*k pt) numbered/bulleted notes in the side panel. Whole notes without room go to ``spill``."""
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    fs = max(float(font_size) if font_size is not None else typo.min_label, typo.min_label)
    sec_fs = typo.section_heading
    line_h = fs * 1.42

    c.saveState()
    cur_y = y_top
    if cur_y - sec_fs * 2.0 < min_y:
        c.restoreState()
        if spill is not None:
            spill.extend(clean for note in notes if (clean := humanize_warning(note)))
        return cur_y

    c.setFont(bold, sec_fs)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x, cur_y - sec_fs, section_title)
    cur_y -= sec_fs * 1.30
    c.setStrokeColor(ACCENT_NAVY)
    c.setLineWidth(1.0)
    c.line(x, cur_y, x + width, cur_y)
    cur_y -= fs * 1.25

    c.setFont(reg, fs)
    c.setFillColor(INK_PRIMARY)
    max_w = width - 4.0
    for note in notes:
        clean = humanize_warning(note)
        if not clean:
            continue
        lines = simpleSplit(f"• {clean}", reg, fs, max(max_w, 20.0))
        if spill is not None and (spill or cur_y - (len(lines) - 1) * line_h < min_y):
            spill.append(clean)
            continue
        for ln in lines:
            if cur_y < min_y:
                break
            c.drawString(x + 2.0, cur_y, ln)
            cur_y -= line_h
        cur_y -= 1.5 * typo.scale_factor
    c.restoreState()
    return cur_y - 4.0 * typo.scale_factor


def opening_schedule_groups(
    openings: Sequence[dict[str, Any]],
) -> list[tuple[str, str, str, float | None, float | None, int]]:
    """Assign one mark to each source-bound opening type and dimension pair."""
    grouped: dict[tuple[str, str, float | None, float | None], int] = {}
    for opening in openings:
        kind = str(opening.get("opening_type") or "").strip().lower()
        if kind not in {"door", "window"}:
            continue
        subtype = str(opening.get("opening_subtype") or "").strip()
        dims: list[float | None] = []
        for field in ("width_mm", "height_mm"):
            value = opening.get(field)
            dims.append(float(value) if isinstance(value, (int, float)) and not isinstance(value, bool)
                        and math.isfinite(value) and value > 0 else None)
        key = (kind, subtype, dims[0], dims[1])
        grouped[key] = grouped.get(key, 0) + 1
    counts = {"door": 0, "window": 0}
    groups = []
    for (kind, subtype, width, height), qty in sorted(
        grouped.items(), key=lambda row: (row[0][0], -(row[0][2] or 0), -(row[0][3] or 0), row[0][1]),
    ):
        counts[kind] += 1
        groups.append((f"{kind[0].upper()}{counts[kind]:02d}", kind, subtype, width, height, qty))
    return groups


def draw_door_window_elevation_cards(
    c: Canvas,
    x: float,
    y_top: float,
    width: float,
    *,
    groups: Sequence[tuple[str, str, str, float | None, float | None, int]],
    typo: SheetTypography,
    min_y: float = 20.0,
) -> float:
    """Draw GO-Engineering vector Door & Window Elevation cards from REAL persisted openings.

    Never invents dimensions — summarizes unique `(opening_type, width_mm, height_mm)`
    types from the actual persisted floor openings.
    """
    items = [(code, kind, subtype, width_mm, height_mm, qty)
             for code, kind, subtype, width_mm, height_mm, qty in groups if width_mm and height_mm]
    if not items:
        return y_top
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)
    k = typo.scale_factor
    sec_fs = typo.section_heading
    card_h = 46.0 * k * mm
    if y_top - (sec_fs * 1.6 + card_h) < min_y:
        return y_top
    shown = items[:3]

    c.saveState()
    cur_y = y_top
    c.setFont(bold, sec_fs)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x, cur_y - sec_fs, "รูปขยายช่องเปิด (OPENING DETAILS · NTS)")
    cur_y -= sec_fs * 1.32
    c.setStrokeColor(ACCENT_NAVY)
    c.setLineWidth(1.0)
    c.line(x, cur_y, x + width, cur_y)
    cur_y -= 3.0 * k * mm

    gap = 3.0 * k * mm
    cw = (width - gap * (len(shown) - 1)) / len(shown)
    card_bot = cur_y - card_h

    for i, (code, otype, osubtype, w_mm, h_mm, qty) in enumerate(shown):
        cx = x + i * (cw + gap)
        c.setFillColor(colors.white)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.6)
        c.roundRect(cx, card_bot, cw, card_h, 1.5 * mm, fill=1, stroke=1)

        # Code & qty header
        c.setFont(bold, typo.min_label)
        c.setFillColor(ACCENT_NAVY)
        c.drawCentredString(cx + cw / 2.0, cur_y - typo.min_label - 1.5 * mm, f"{code} ({qty})")

        # Schematic elevation box scaled proportionally to real w_mm x h_mm
        draw_area_h = card_h - 19.0 * k * mm
        draw_area_w = cw - 10.0 * k * mm
        scale_fit = min(draw_area_w / w_mm, draw_area_h / h_mm)
        ew = w_mm * scale_fit
        eh = h_mm * scale_fit
        ex = cx + (cw - ew) / 2.0
        ey = card_bot + 10.5 * k * mm + (draw_area_h - eh) / 2.0

        c.setStrokeColor(DRAFTING_INK)
        c.setLineWidth(1.0)
        if osubtype == "fixed_circular_infill":
            c.setFillColor(SURFACE_ZEBRA)
            c.rect(ex, ey, ew, eh, fill=1, stroke=1)
            c.setFillColor(ARCH_GLASS_FILL)
            c.circle(ex + ew / 2.0, ey + eh / 2.0, min(ew, eh) / 2, fill=1, stroke=1)
        else:
            c.setFillColor(ARCH_GLASS_FILL if otype == "window" else SURFACE_ZEBRA)
            c.rect(ex, ey, ew, eh, fill=1, stroke=1)
        # Size caption at bottom (>= min_label)
        c.setFont(reg, typo.min_label)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString(cx + cw / 2.0, card_bot + 3.0 * k * mm, f"{w_mm / 1000:.2f}×{h_mm / 1000:.2f}m")

    c.restoreState()
    return float(card_bot - 5.0 * k * mm)
