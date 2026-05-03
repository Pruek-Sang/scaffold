"""
Seed bim.validation_rules for the TH_RESIDENTIAL_2026 standard profile.
=======================================================================
16 default validation rules covering structural, architectural, electrical,
and sanitary requirements for Thai residential buildings ≤3 storeys.

Idempotent: uses deterministic uuid5 per rule_code.
Safe to run multiple times — skips existing rows.

Usage:
    python src/database/seeds/seed_validation_rules.py
"""

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# Add seeds dir to path for local imports (same pattern as run_all_seeds.py)
_SEEDS_DIR = Path(__file__).resolve().parent
if str(_SEEDS_DIR) not in sys.path:
    sys.path.insert(0, str(_SEEDS_DIR))

from seed_standard_profiles import NAMESPACE_STANDARD, get_standard_profile_id  # noqa: E402

logger = structlog.get_logger()

NAMESPACE_RULES = uuid.UUID("e4f5a6b7-c8d9-4e0f-8a1b-2c3d4e5f6a7b")

RULES: list[dict[str, Any]] = [
    {
        "rule_code": "FLOOR_COUNT_MAX",
        "description": "Floor count must not exceed 3 storeys for residential buildings",
        "severity": "error",
        "check_expression": {
            "field": "floor_count",
            "operator": "lte",
            "value": 3,
            "message_th": "จำนวนชั้นต้องไม่เกิน 3 ชั้น",
        },
    },
    {
        "rule_code": "BUILDING_HEIGHT_MAX",
        "description": "Building height must not exceed 12 meters",
        "severity": "error",
        "check_expression": {
            "field": "building_height_m",
            "operator": "lte",
            "value": 12.0,
            "message_th": "ความสูงอาคารต้องไม่เกิน 12 เมตร",
        },
    },
    {
        "rule_code": "MIN_ROOM_AREA",
        "description": "Minimum room area must be at least 6 square meters",
        "severity": "error",
        "check_expression": {
            "field": "room_area_sqm",
            "operator": "gte",
            "value": 6.0,
            "message_th": "พื้นที่ห้องต้องไม่น้อยกว่า 6 ตร.ม.",
        },
    },
    {
        "rule_code": "MIN_CEILING_HEIGHT",
        "description": "Minimum ceiling height must be at least 2.4 meters",
        "severity": "error",
        "check_expression": {
            "field": "ceiling_height_m",
            "operator": "gte",
            "value": 2.4,
            "message_th": "ความสูงเพดานต้องไม่น้อยกว่า 2.4 เมตร",
        },
    },
    {
        "rule_code": "MAX_SPAN_WITHOUT_BEAM",
        "description": "Maximum span without a beam must not exceed 6 meters",
        "severity": "warning",
        "check_expression": {
            "field": "span_m",
            "operator": "lte",
            "value": 6.0,
            "message_th": "ระยะพาดไม่ควรเกิน 6 เมตรโดยไม่มีคาน",
        },
    },
    {
        "rule_code": "MIN_LIVE_LOAD_RESIDENTIAL",
        "description": "Live load must be at least 2.0 kPa for residential floors",
        "severity": "error",
        "check_expression": {
            "field": "live_load_kPa",
            "operator": "gte",
            "value": 2.0,
            "message_th": "น้ำหนักบรรทุกจรต้องไม่น้อยกว่า 2.0 กิโลปาสกาล",
        },
    },
    {
        "rule_code": "MIN_STAIR_WIDTH",
        "description": "Minimum stair width must be at least 0.9 meters",
        "severity": "error",
        "check_expression": {
            "field": "stair_width_m",
            "operator": "gte",
            "value": 0.9,
            "message_th": "ความกว้างบันไดต้องไม่น้อยกว่า 0.9 เมตร",
        },
    },
    {
        "rule_code": "MIN_DOOR_WIDTH",
        "description": "Minimum door width must be at least 0.8 meters",
        "severity": "error",
        "check_expression": {
            "field": "door_width_m",
            "operator": "gte",
            "value": 0.8,
            "message_th": "ความกว้างประตูต้องไม่น้อยกว่า 0.8 เมตร",
        },
    },
    {
        "rule_code": "MIN_WINDOW_AREA_RATIO",
        "description": "Window area must be at least 10% of floor area for natural lighting",
        "severity": "warning",
        "check_expression": {
            "field": "window_area_ratio",
            "operator": "gte",
            "value": 0.10,
            "message_th": "พื้นที่หน้าต่างต้องไม่น้อยกว่า 10% ของพื้นที่พื้น",
        },
    },
    {
        "rule_code": "MIN_WATER_CLOSET_COUNT",
        "description": "At least 1 water closet per floor with habitable rooms",
        "severity": "error",
        "check_expression": {
            "field": "water_closet_count_per_floor",
            "operator": "gte",
            "value": 1,
            "message_th": "ต้องมีห้องน้ำอย่างน้อย 1 ห้องต่อชั้นที่มีห้องพักอาศัย",
        },
    },
    {
        "rule_code": "CIRCUIT_BREAKER_RATING",
        "description": "Circuit breaker must be rated for the connected load current",
        "severity": "error",
        "check_expression": {
            "field": "breaker_rated_current_a",
            "operator": "gte_field",
            "value_field": "circuit_demand_current_a",
            "message_th": "พิกัดเบรกเกอร์ต้องไม่น้อยกว่ากระแสโหลดของวงจร",
        },
    },
    {
        "rule_code": "MIN_WIRE_SIZE_BRANCH",
        "description": "Minimum wire size for branch circuits must be at least 2.5 mm² (THW)",
        "severity": "error",
        "check_expression": {
            "field": "wire_cross_section_sqmm",
            "operator": "gte",
            "value": 2.5,
            "message_th": "ขนาดสายวงจรย่อยต้องไม่น้อยกว่า 2.5 ตร.มม. (THW)",
        },
    },
    {
        "rule_code": "MIN_PLUMBING_FIXTURE_PRESSURE",
        "description": "Minimum water supply pressure at fixtures must be at least 100 kPa",
        "severity": "warning",
        "check_expression": {
            "field": "fixture_supply_pressure_kPa",
            "operator": "gte",
            "value": 100.0,
            "message_th": "แรงดันน้ำประปาที่จุดใช้งานต้องไม่น้อยกว่า 100 กิโลปาสกาล",
        },
    },
    {
        "rule_code": "MAX_ELECTRICAL_LOAD_PER_CIRCUIT",
        "description": "Maximum electrical load per branch circuit must not exceed 16 A for lighting, 20 A for general outlets",
        "severity": "error",
        "check_expression": {
            "field": "circuit_max_load_a",
            "operator": "lte",
            "value": 20.0,
            "message_th": "โหลดไฟฟ้าต่อวงจรต้องไม่เกิน 20 แอมแปร์ สำหรับวงจรทั่วไป",
        },
    },
    {
        "rule_code": "FIRE_RATING_STRUCTURAL",
        "description": "Structural elements must have minimum 1-hour fire resistance rating",
        "severity": "error",
        "check_expression": {
            "field": "fire_resistance_rating_minutes",
            "operator": "gte",
            "value": 60,
            "message_th": "องค์ประกอบโครงสร้างหลักต้องมีค่าทนไฟไม่น้อยกว่า 60 นาที",
        },
    },
    {
        "rule_code": "MAX_ELECTRICAL_LOAD_PER_CIRCUIT_LIGHTING",
        "description": "Maximum electrical load per lighting circuit must not exceed 16 A",
        "severity": "error",
        "check_expression": {
            "field": "lighting_circuit_max_load_a",
            "operator": "lte",
            "value": 16.0,
            "message_th": "โหลดไฟฟ้าต่อวงจรแสงสว่างต้องไม่เกิน 16 แอมแปร์",
        },
    },
]


async def seed_validation_rules(session: AsyncSession) -> int:
    """Seed validation rules. Returns count of inserted rows."""
    # Get the standard profile ID
    profile_id = await get_standard_profile_id(session, "TH_RESIDENTIAL_2026")
    if profile_id is None:
        logger.error("standard_profile_not_found")
        raise ValueError(
            "Standard profile 'TH_RESIDENTIAL_2026' not found. "
            "Run seed_standard_profiles.py first."
        )

    inserted = 0
    for rule in RULES:
        rule_id = uuid.uuid5(NAMESPACE_RULES, rule["rule_code"])
        # Use ON CONFLICT on (standard_profile_id, rule_code) UK for idempotency
        result = await session.execute(
            text("""
                INSERT INTO bim.validation_rules
                    (id, standard_profile_id, rule_code, description, severity,
                     rule_config, is_active, created_at)
                VALUES
                    (:id, :standard_profile_id, :rule_code, :description, :severity,
                     CAST(:rule_config AS jsonb), true, now())
                ON CONFLICT (standard_profile_id, rule_code) DO NOTHING
            """),
            {
                "id": rule_id,
                "standard_profile_id": profile_id,
                "rule_code": rule["rule_code"],
                "description": rule["description"],
                "severity": rule["severity"],
                "rule_config": json.dumps(rule["check_expression"], ensure_ascii=False),
            },
        )
        if result.rowcount > 0:
            inserted += 1
            logger.info("seeded_validation_rule", code=rule["rule_code"], id=str(rule_id))
        else:
            logger.info("validation_rule_exists", code=rule["rule_code"])
    await session.commit()
    return inserted


async def main() -> None:
    """Standalone runner."""
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.dev.ConsoleRenderer(),
        ]
    )
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is required")

    engine = create_async_engine(database_url, echo=False, pool_size=2, max_overflow=0)
    try:
        async with AsyncSession(engine) as session:
            count = await seed_validation_rules(session)
            print(f"\n✅ Seeded {count} validation rules (skipped existing)")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
