"""
Seed controlled design brief catalog entries.

These rows extend bim.catalog_entries with the allowed taxonomy used by
natural-language brief mapping. The catalog is the source of truth; AI and RAG
may explain or map to these keys, but they must not invent replacement keys.

Usage:
    python src/database/seeds/seed_design_brief_catalog.py
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections import Counter
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

logger = structlog.get_logger()

NAMESPACE_DESIGN_BRIEF_CATALOG = uuid.UUID("64f23dc0-9bc5-4a6b-90c4-3bde8644751c")
SOURCE_VERSION = "2026-05-11"
DISCIPLINE = "brief"


def _entry(
    *,
    kind: str,
    code: str,
    name: str,
    description: str,
    unit: str,
    data: dict[str, Any],
) -> dict[str, Any]:
    source = {
        "type": "curated_seed",
        "version": SOURCE_VERSION,
        "owner": "SCAFFOLD controlled catalog",
    }
    merged_data = {
        "status": "active",
        "source": source,
        "rag_role": "explain_only",
        **data,
    }
    return {
        "id": uuid.uuid5(NAMESPACE_DESIGN_BRIEF_CATALOG, code),
        "kind": kind,
        "code": code,
        "name": name,
        "description": description,
        "unit": unit,
        "discipline": DISCIPLINE,
        "data": merged_data,
    }


DESIGN_BRIEF_CATALOG_ENTRIES: list[dict[str, Any]] = [
    _entry(
        kind="style_profile",
        code="PROFILE_STYLE_TROPICAL_MODERN_THAI",
        name="โมเดิร์นไทยเขตร้อน",
        description=(
            "บ้านโมเดิร์นที่เน้นชายคา กันแดด กันฝน ระบายอากาศดี "
            "และเหมาะกับภูมิอากาศร้อนชื้นของไทย"
        ),
        unit="profile",
        data={
            "label_th": "โมเดิร์นไทยเขตร้อน",
            "label_en": "Tropical Modern Thai",
            "keywords_th": ["โมเดิร์นไทย", "โปร่ง", "ลมผ่าน", "ชายคา", "เขตร้อน"],
            "design_bias": {
                "roof": ["wide_eaves", "ventilated_roof"],
                "openings": ["large_windows", "cross_ventilation"],
                "shading": ["deep_overhang", "vertical_fins"],
                "materials": ["concrete", "wood_accent", "metal_roof_optional"],
            },
            "compatible_lifestyles": [
                "family_with_elderly",
                "young_family",
                "multigeneration",
            ],
            "mapping_threshold": {"auto_suggest": 0.8, "confirm": 0.5},
        },
    ),
    _entry(
        kind="style_profile",
        code="PROFILE_STYLE_MINIMAL_COURTYARD",
        name="มินิมอลคอร์ตยาร์ด",
        description="บ้านเรียบ สว่าง มีลานกลางบ้านหรือช่องเปิดช่วยดึงแสงธรรมชาติ",
        unit="profile",
        data={
            "label_th": "มินิมอลคอร์ตยาร์ด",
            "label_en": "Minimal Courtyard",
            "keywords_th": ["มินิมอล", "ลานกลางบ้าน", "แสงธรรมชาติ", "สงบ"],
            "design_bias": {
                "layout": ["courtyard_core", "quiet_private_zones"],
                "openings": ["controlled_views", "skylight_optional"],
                "materials": ["light_concrete", "timber_accent", "matte_finish"],
            },
            "compatible_lifestyles": ["young_family", "work_from_home"],
            "mapping_threshold": {"auto_suggest": 0.8, "confirm": 0.5},
        },
    ),
    _entry(
        kind="style_profile",
        code="PROFILE_STYLE_COMPACT_URBAN",
        name="คอมแพกต์เมือง",
        description="บ้านพื้นที่จำกัดที่จัดฟังก์ชันแน่น อ่านง่าย และลดพื้นที่เสียเปล่า",
        unit="profile",
        data={
            "label_th": "คอมแพกต์เมือง",
            "label_en": "Compact Urban",
            "keywords_th": ["ทาวน์โฮม", "หน้าแคบ", "พื้นที่จำกัด", "เมือง"],
            "design_bias": {
                "layout": ["stacked_program", "storage_wall", "efficient_circulation"],
                "openings": ["front_back_ventilation", "privacy_screen"],
                "parking": ["integrated_front_parking"],
            },
            "compatible_lifestyles": ["young_family", "work_from_home"],
            "mapping_threshold": {"auto_suggest": 0.78, "confirm": 0.5},
        },
    ),
    _entry(
        kind="style_profile",
        code="PROFILE_STYLE_RESORT_AIRY",
        name="รีสอร์ตโปร่ง",
        description="บ้านพักอาศัยที่ให้ความรู้สึกผ่อนคลาย มีพื้นที่กึ่งนอกบ้านและลมธรรมชาติ",
        unit="profile",
        data={
            "label_th": "รีสอร์ตโปร่ง",
            "label_en": "Airy Resort",
            "keywords_th": ["รีสอร์ต", "โปร่ง", "พักผ่อน", "เฉลียง", "สวน"],
            "design_bias": {
                "layout": ["veranda", "garden_connection", "semi_outdoor_living"],
                "openings": ["wide_sliding_doors", "cross_ventilation"],
                "shading": ["deep_overhang", "covered_terrace"],
            },
            "compatible_lifestyles": ["multigeneration", "family_with_elderly"],
            "mapping_threshold": {"auto_suggest": 0.8, "confirm": 0.5},
        },
    ),
    _entry(
        kind="style_profile",
        code="PROFILE_STYLE_PRACTICAL_STANDARD",
        name="มาตรฐานประหยัดดูแลง่าย",
        description="บ้านเน้นงบประมาณ คุมงานง่าย วัสดุหาง่าย และลดรายละเอียดก่อสร้างซับซ้อน",
        unit="profile",
        data={
            "label_th": "มาตรฐานประหยัดดูแลง่าย",
            "label_en": "Practical Standard",
            "keywords_th": ["ประหยัด", "คุมงบ", "สร้างง่าย", "ดูแลง่าย"],
            "design_bias": {
                "layout": ["simple_grid", "repeatable_spans"],
                "materials": ["standard_block", "local_tile", "standard_roof"],
                "cost_control": ["low_custom_detail", "standard_opening_sizes"],
            },
            "compatible_lifestyles": ["young_family", "family_with_elderly"],
            "mapping_threshold": {"auto_suggest": 0.82, "confirm": 0.55},
        },
    ),
    _entry(
        kind="lifestyle_profile",
        code="PROFILE_LIFE_FAMILY_WITH_ELDERLY",
        name="ครอบครัวที่มีผู้สูงอายุ",
        description="ลดความเสี่ยงลื่นล้ม เดินสะดวก เข้าห้องน้ำง่าย และมีพื้นที่พักชั้นล่าง",
        unit="profile",
        data={
            "label_th": "ครอบครัวที่มีผู้สูงอายุ",
            "label_en": "Family With Elderly",
            "keywords_th": ["ผู้สูงอายุ", "พ่อแม่", "เดินสะดวก", "ห้องนอนชั้นล่าง"],
            "design_requirements": [
                "elder_friendly_bathroom",
                "low_threshold",
                "bedroom_or_rest_area_on_ground_floor",
                "safe_circulation",
            ],
            "validation_rules": [
                "ACCESS_BATHROOM_SAFETY_001",
                "ACCESS_STAIR_RISK_001",
                "ACCESS_GROUND_FLOOR_REST_001",
            ],
        },
    ),
    _entry(
        kind="lifestyle_profile",
        code="PROFILE_LIFE_YOUNG_FAMILY",
        name="ครอบครัวเริ่มต้น",
        description="เหมาะกับครอบครัวขนาดเล็กที่ต้องการพื้นที่ยืดหยุ่นและเติบโตได้",
        unit="profile",
        data={
            "label_th": "ครอบครัวเริ่มต้น",
            "label_en": "Young Family",
            "keywords_th": ["ครอบครัวเล็ก", "เด็ก", "อนาคต", "ยืดหยุ่น"],
            "design_requirements": [
                "child_safe_circulation",
                "flexible_room",
                "storage_growth",
            ],
            "validation_rules": ["ACCESS_CHILD_SAFETY_001"],
        },
    ),
    _entry(
        kind="lifestyle_profile",
        code="PROFILE_LIFE_WORK_FROM_HOME",
        name="ทำงานจากบ้าน",
        description="ต้องมีพื้นที่ทำงานเงียบ แสงดี และแยกจากพื้นที่รบกวน",
        unit="profile",
        data={
            "label_th": "ทำงานจากบ้าน",
            "label_en": "Work From Home",
            "keywords_th": ["ทำงานที่บ้าน", "โฮมออฟฟิศ", "ห้องทำงาน", "ประชุม"],
            "design_requirements": [
                "quiet_work_zone",
                "daylight_control",
                "data_power_readiness",
            ],
            "validation_rules": ["ELEC_WORKSPACE_OUTLET_001"],
        },
    ),
    _entry(
        kind="lifestyle_profile",
        code="PROFILE_LIFE_MULTIGENERATION",
        name="อยู่หลายรุ่น",
        description="บ้านสำหรับหลายวัย ต้องแยกความเป็นส่วนตัวและรองรับกิจกรรมหลายกลุ่ม",
        unit="profile",
        data={
            "label_th": "อยู่หลายรุ่น",
            "label_en": "Multigeneration",
            "keywords_th": ["หลายรุ่น", "ครอบครัวใหญ่", "พ่อแม่ลูก", "ญาติ"],
            "design_requirements": [
                "zoned_privacy",
                "shared_living_area",
                "ground_floor_rest_area",
            ],
            "validation_rules": [
                "ACCESS_GROUND_FLOOR_REST_001",
                "ARCH_PRIVACY_ZONE_001",
            ],
        },
    ),
    _entry(
        kind="accessibility_profile",
        code="PROFILE_ACCESS_NORMAL",
        name="การเข้าถึงมาตรฐาน",
        description="การใช้งานทั่วไป ไม่มีข้อกำหนดพิเศษด้านผู้สูงอายุหรือรถเข็น",
        unit="profile",
        data={
            "label_th": "การเข้าถึงมาตรฐาน",
            "label_en": "Normal Accessibility",
            "keywords_th": ["ทั่วไป", "มาตรฐาน", "ไม่มีข้อจำกัด"],
            "validation_rules": ["ARCH_BASIC_CIRCULATION_001"],
        },
    ),
    _entry(
        kind="accessibility_profile",
        code="PROFILE_ACCESS_ELDER_FRIENDLY",
        name="เหมาะกับผู้สูงอายุ",
        description="เน้นลดระดับต่างพื้น ห้องน้ำปลอดภัย และเส้นทางเดินชัดเจน",
        unit="profile",
        data={
            "label_th": "เหมาะกับผู้สูงอายุ",
            "label_en": "Elder Friendly",
            "keywords_th": ["ผู้สูงอายุ", "กันลื่น", "ราวจับ", "ต่างพื้นน้อย"],
            "validation_rules": [
                "ACCESS_BATHROOM_SAFETY_001",
                "ACCESS_STAIR_RISK_001",
                "ACCESS_THRESHOLD_001",
            ],
            "default_requirements": {
                "ground_floor_rest_area": True,
                "bathroom_grab_bar_ready": True,
            },
        },
    ),
    _entry(
        kind="accessibility_profile",
        code="PROFILE_ACCESS_WHEELCHAIR_READY",
        name="เตรียมพร้อมรถเข็น",
        description="รองรับระยะเลี้ยว ทางลาด ประตู และห้องน้ำสำหรับรถเข็น",
        unit="profile",
        data={
            "label_th": "เตรียมพร้อมรถเข็น",
            "label_en": "Wheelchair Ready",
            "keywords_th": ["รถเข็น", "ทางลาด", "ประตูกว้าง", "หมุนตัว"],
            "validation_rules": [
                "ACCESS_RAMP_001",
                "ACCESS_DOOR_WIDTH_001",
                "ACCESS_TURNING_RADIUS_001",
            ],
            "blocks_if_missing": ["plot_level_difference", "bathroom_clearance"],
        },
    ),
    _entry(
        kind="accessibility_profile",
        code="PROFILE_ACCESS_CHILD_SAFE",
        name="ปลอดภัยสำหรับเด็ก",
        description="ลดมุมเสี่ยง บันไดเสี่ยง และพื้นที่ที่เด็กเข้าถึงอันตราย",
        unit="profile",
        data={
            "label_th": "ปลอดภัยสำหรับเด็ก",
            "label_en": "Child Safe",
            "keywords_th": ["เด็ก", "ปลอดภัย", "บันได", "กันตก"],
            "validation_rules": ["ACCESS_CHILD_SAFETY_001", "ACCESS_BALUSTRADE_001"],
        },
    ),
    _entry(
        kind="kitchen_profile",
        code="PROFILE_KITCHEN_LIGHT_COOKING",
        name="ครัวเบา",
        description="เหมาะกับอุ่นอาหาร ทำอาหารไม่หนัก และเชื่อมพื้นที่ทานอาหารได้",
        unit="profile",
        data={
            "label_th": "ครัวเบา",
            "label_en": "Light Cooking",
            "keywords_th": ["ครัวเบา", "อุ่นอาหาร", "แพนทรี"],
            "design_requirements": ["basic_ventilation", "compact_counter"],
        },
    ),
    _entry(
        kind="kitchen_profile",
        code="PROFILE_KITCHEN_HEAVY_COOKING",
        name="ครัวหนัก",
        description="รองรับผัดทอด กลิ่น ควัน และการทำความสะอาดหนัก",
        unit="profile",
        data={
            "label_th": "ครัวหนัก",
            "label_en": "Heavy Cooking",
            "keywords_th": ["ครัวหนัก", "ผัด", "ทอด", "ควัน", "กลิ่น"],
            "design_requirements": [
                "strong_ventilation",
                "washable_surfaces",
                "wet_zone_separation",
            ],
            "validation_rules": ["MEP_KITCHEN_EXHAUST_001"],
        },
    ),
    _entry(
        kind="kitchen_profile",
        code="PROFILE_KITCHEN_THAI_SEPARATE",
        name="ครัวไทยแยก",
        description="แยกครัวไทยจากพื้นที่นั่งเล่น ลดกลิ่นและความร้อนเข้าบ้านหลัก",
        unit="profile",
        data={
            "label_th": "ครัวไทยแยก",
            "label_en": "Separate Thai Kitchen",
            "keywords_th": ["ครัวไทย", "แยกครัว", "หลังบ้าน", "กลิ่น"],
            "design_requirements": [
                "separated_kitchen_zone",
                "service_access",
                "strong_ventilation",
            ],
        },
    ),
    _entry(
        kind="kitchen_profile",
        code="PROFILE_KITCHEN_OPEN",
        name="ครัวเปิด",
        description="ครัวที่เป็นส่วนหนึ่งของพื้นที่นั่งเล่นหรือทานอาหาร",
        unit="profile",
        data={
            "label_th": "ครัวเปิด",
            "label_en": "Open Kitchen",
            "keywords_th": ["ครัวเปิด", "ไอส์แลนด์", "เชื่อมห้องนั่งเล่น"],
            "design_requirements": ["visual_connection", "odor_control"],
        },
    ),
    _entry(
        kind="budget_profile",
        code="PROFILE_BUDGET_COST_SENSITIVE",
        name="คุมงบเข้ม",
        description="เน้นลดต้นทุน ใช้วัสดุมาตรฐาน และหลีกเลี่ยงรายละเอียดก่อสร้างแพง",
        unit="profile",
        data={
            "label_th": "คุมงบเข้ม",
            "label_en": "Cost Sensitive",
            "keywords_th": ["ประหยัด", "งบจำกัด", "คุมราคา"],
            "cost_bias": ["standard_spans", "local_materials", "simple_roof"],
        },
    ),
    _entry(
        kind="budget_profile",
        code="PROFILE_BUDGET_PRACTICAL",
        name="งบใช้งานจริง",
        description="สมดุลระหว่างราคา ความทนทาน และคุณภาพงานมาตรฐาน",
        unit="profile",
        data={
            "label_th": "งบใช้งานจริง",
            "label_en": "Practical Budget",
            "keywords_th": ["ใช้งานจริง", "คุ้มค่า", "มาตรฐาน"],
            "cost_bias": ["durable_standard", "moderate_detail"],
        },
    ),
    _entry(
        kind="budget_profile",
        code="PROFILE_BUDGET_MID_RANGE_STANDARD",
        name="มาตรฐานกลาง",
        description="เพิ่มคุณภาพวัสดุและงานละเอียดขึ้นโดยยังควบคุมความซับซ้อนได้",
        unit="profile",
        data={
            "label_th": "มาตรฐานกลาง",
            "label_en": "Mid Range Standard",
            "keywords_th": ["กลาง", "คุณภาพดี", "วัสดุดี"],
            "cost_bias": ["selective_upgrade", "better_finish", "standard_detail"],
        },
    ),
    _entry(
        kind="budget_profile",
        code="PROFILE_BUDGET_PREMIUM_FINISH",
        name="วัสดุพรีเมียม",
        description="ให้ความสำคัญกับวัสดุ ผิวสัมผัส และรายละเอียดงานจบ",
        unit="profile",
        data={
            "label_th": "วัสดุพรีเมียม",
            "label_en": "Premium Finish",
            "keywords_th": ["พรีเมียม", "หรู", "วัสดุดี", "งานละเอียด"],
            "cost_bias": ["premium_finish", "custom_detail", "accent_materials"],
        },
    ),
    _entry(
        kind="room_program_template",
        code="TEMPLATE_ROOM_FAMILY_HOUSE_BASE",
        name="บ้านครอบครัวพื้นฐาน",
        description="ฐาน program สำหรับบ้านครอบครัว ปรับจำนวนห้องและที่จอดรถด้วย parameters",
        unit="template",
        data={
            "label_th": "บ้านครอบครัวพื้นฐาน",
            "label_en": "Family House Base",
            "default_program": {
                "bedroom": 3,
                "bathroom": 2,
                "living_room": 1,
                "kitchen": 1,
                "parking": 1,
            },
            "parameters": {
                "bedroom": {"min": 2, "max": 5},
                "bathroom": {"min": 1, "max": 4},
                "floor_count": {"allowed": [1, 2, 3]},
                "parking": {"min": 0, "max": 3},
            },
            "unresolved_required": [
                "plot_width",
                "plot_depth",
                "road_orientation",
                "parking_count",
            ],
        },
    ),
    _entry(
        kind="room_program_template",
        code="TEMPLATE_ROOM_FAMILY_HOUSE_2FLOOR_BASE",
        name="บ้านครอบครัว 2 ชั้น",
        description="ฐาน program บ้าน 2 ชั้นสำหรับครอบครัวไทยทั่วไป",
        unit="template",
        data={
            "label_th": "บ้านครอบครัว 2 ชั้น",
            "label_en": "Two-floor Family House",
            "default_program": {
                "bedroom": 3,
                "bathroom": 2,
                "living_room": 1,
                "kitchen": 1,
                "parking": 1,
                "floor_count": 2,
            },
            "parameters": {
                "bedroom": {"min": 2, "max": 5},
                "bathroom": {"min": 2, "max": 4},
                "floor_count": {"allowed": [2]},
                "parking": {"min": 0, "max": 3},
            },
            "style_compatibility": [
                "PROFILE_STYLE_TROPICAL_MODERN_THAI",
                "PROFILE_STYLE_MINIMAL_COURTYARD",
                "PROFILE_STYLE_PRACTICAL_STANDARD",
            ],
        },
    ),
    _entry(
        kind="room_program_template",
        code="TEMPLATE_ROOM_COMPACT_TOWNHOUSE_BASE",
        name="ทาวน์โฮมหน้าแคบ",
        description="ฐาน program สำหรับที่ดินหน้าแคบหรือบ้านเมืองพื้นที่จำกัด",
        unit="template",
        data={
            "label_th": "ทาวน์โฮมหน้าแคบ",
            "label_en": "Compact Townhouse",
            "default_program": {
                "bedroom": 2,
                "bathroom": 2,
                "living_room": 1,
                "kitchen": 1,
                "parking": 1,
                "floor_count": 2,
            },
            "parameters": {
                "plot_width_m": {"min": 4.0, "max": 8.0},
                "bedroom": {"min": 2, "max": 4},
                "floor_count": {"allowed": [2, 3]},
            },
            "unresolved_required": ["plot_width", "setback", "parking_count"],
        },
    ),
    _entry(
        kind="output_intent",
        code="INTENT_OUTPUT_OWNER_CONCEPT_PACK",
        name="ชุดแนวคิดสำหรับเจ้าของบ้าน",
        description="สรุป brief, layout intention, assumptions, missing inputs และภาพรวมแนวคิด",
        unit="pack",
        data={
            "label_th": "ชุดแนวคิดสำหรับเจ้าของบ้าน",
            "label_en": "Owner Concept Pack",
            "intended_user": "owner",
            "documents": [
                "project_brief",
                "concept_summary",
                "assumption_report",
                "missing_input_list",
            ],
            "requires_validation": True,
            "requires_engineer_review": False,
        },
    ),
    _entry(
        kind="output_intent",
        code="INTENT_OUTPUT_ENGINEER_REVIEW_PACK",
        name="ชุดตรวจโดยวิศวกร",
        description="รวมข้อมูลที่วิศวกรต้องใช้ตรวจ rule, assumptions และจุดเสี่ยง",
        unit="pack",
        data={
            "label_th": "ชุดตรวจโดยวิศวกร",
            "label_en": "Engineer Review Pack",
            "intended_user": "engineer",
            "documents": [
                "project_brief",
                "validation_report",
                "discipline_checklist",
                "assumption_report",
            ],
            "requires_validation": True,
            "requires_engineer_review": True,
        },
    ),
    _entry(
        kind="output_intent",
        code="INTENT_OUTPUT_CONTRACTOR_HANDOFF_PACK",
        name="ชุดส่งต่อให้ผู้รับเหมา",
        description="เอกสารส่งต่อหน้างานที่ต้องผ่าน validation และ review ก่อนใช้งานจริง",
        unit="pack",
        data={
            "label_th": "ชุดส่งต่อให้ผู้รับเหมา",
            "label_en": "Contractor Handoff Pack",
            "intended_user": "contractor",
            "documents": [
                "project_brief",
                "room_schedule",
                "material_takeoff",
                "boq_draft",
                "construction_notes",
                "assumption_report",
            ],
            "requires_validation": True,
            "requires_engineer_review": True,
        },
    ),
    _entry(
        kind="output_intent",
        code="INTENT_OUTPUT_PERMIT_PRECHECK_PACK",
        name="ชุดตรวจเบื้องต้นก่อนยื่นอนุญาต",
        description="ชุดเอกสารสำหรับตรวจความพร้อมด้านกฎอาคารก่อนเข้าสู่ขั้นตอนอนุญาต",
        unit="pack",
        data={
            "label_th": "ชุดตรวจเบื้องต้นก่อนยื่นอนุญาต",
            "label_en": "Permit Precheck Pack",
            "intended_user": "engineer",
            "documents": [
                "project_brief",
                "site_constraint_summary",
                "validation_report",
                "missing_input_list",
            ],
            "requires_validation": True,
            "requires_engineer_review": True,
        },
    ),
    _entry(
        kind="output_intent",
        code="INTENT_OUTPUT_BOQ_ESTIMATION_PACK",
        name="ชุดประเมิน BOQ",
        description="ชุดข้อมูลสำหรับประมาณราคาเบื้องต้นและ trace ที่มาของปริมาณ",
        unit="pack",
        data={
            "label_th": "ชุดประเมิน BOQ",
            "label_en": "BOQ Estimation Pack",
            "intended_user": "owner",
            "documents": [
                "project_brief",
                "material_takeoff",
                "boq_draft",
                "quantity_trace",
            ],
            "requires_validation": True,
            "requires_engineer_review": False,
        },
    ),
]


def normalize_async_database_url(database_url: str) -> str:
    """Ensure SQLAlchemy async engine gets an asyncpg URL."""
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return database_url


async def seed_design_brief_catalog(session: AsyncSession) -> dict[str, Any]:
    """
    Upsert controlled design brief catalog rows.

    Returns counts by action and by catalog kind.
    """
    inserted = 0
    updated = 0
    kind_counts: Counter[str] = Counter()

    for entry in DESIGN_BRIEF_CATALOG_ENTRIES:
        kind_counts[entry["kind"]] += 1
        result = await session.execute(
            text("""
                INSERT INTO bim.catalog_entries
                    (id, kind, code, name, description, manufacturer, model, unit,
                     discipline, data, is_active, created_at, updated_at)
                VALUES
                    (:id, :kind, :code, :name, :description, NULL, NULL, :unit,
                     :discipline, CAST(:data AS jsonb), true, now(), now())
                ON CONFLICT (code) DO UPDATE SET
                    kind = EXCLUDED.kind,
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    unit = EXCLUDED.unit,
                    discipline = EXCLUDED.discipline,
                    data = EXCLUDED.data,
                    is_active = EXCLUDED.is_active,
                    updated_at = now()
                RETURNING CASE WHEN xmax = 0 THEN 'inserted' ELSE 'updated' END
            """),
            {
                "id": entry["id"],
                "kind": entry["kind"],
                "code": entry["code"],
                "name": entry["name"],
                "description": entry["description"],
                "unit": entry["unit"],
                "discipline": entry["discipline"],
                "data": json.dumps(entry["data"], ensure_ascii=False),
            },
        )
        action = result.scalar_one()
        if action == "inserted":
            inserted += 1
        else:
            updated += 1

    await session.commit()
    summary = {
        "inserted": inserted,
        "updated": updated,
        "total": len(DESIGN_BRIEF_CATALOG_ENTRIES),
        "kinds": dict(sorted(kind_counts.items())),
    }
    logger.info("design_brief_catalog_seeded", **summary)
    return summary


async def main() -> None:
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.dev.ConsoleRenderer(),
        ]
    )
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is required")

    engine = create_async_engine(
        normalize_async_database_url(database_url),
        echo=False,
        pool_size=5,
        max_overflow=0,
    )
    try:
        async with AsyncSession(engine) as session:
            counts = await seed_design_brief_catalog(session)
            print(
                "[OK] Seeded design brief catalog: "
                f"{counts['inserted']} inserted, {counts['updated']} updated, "
                f"{counts['total']} total"
            )
            for kind, count in counts["kinds"].items():
                print(f"  {kind}: {count}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
