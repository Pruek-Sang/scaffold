"""
Seed bim.standard_profiles with TH_RESIDENTIAL_2026.
=====================================================
Idempotent: uses deterministic uuid5 per standard profile.
Safe to run multiple times — skips existing rows.

Usage:
    python src/database/seeds/seed_standard_profiles.py
"""

import json
import os
import uuid
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

logger = structlog.get_logger()

NAMESPACE_STANDARD = uuid.UUID("d3e4f5a6-b7c8-4d9e-8f0a-1b2c3d4e5f6a")

STANDARD_PROFILES: list[dict[str, Any]] = [
    {
        "code": "TH_RESIDENTIAL_2026",
        "name": "Thai Residential Building Standard 2026",
        "version": "2026-v1",
        "rules_json": {
            "max_floors": 3,
            "max_height_m": 12,
            "applicable_standards": ["กรมโยธา", "ม.ป.ท.", "วสท."],
            "default_wall_types": ["brick_masonry", "concrete_block"],
            "default_floor_types": ["reinforced_concrete"],
            "default_roof_types": ["metal_sheet", "concrete_tile"],
            "load_factors": {
                "live_load_residential_kPa": 2.0,
                "dead_load_factor": 1.4,
                "live_load_factor": 1.6,
            },
            "structural": {
                "profile_id": "TH_RESIDENTIAL_PRELIMINARY_STRUCTURAL/1",
                "reinforced_concrete_unit_weight_kn_m3": 24.0,
                "superimposed_dead_load_kn_m2": {
                    "floor_finish": 1.0,
                    "ceiling_mep": 0.5,
                    "partition_allowance": 1.0,
                },
                "live_load_kn_m2": {
                    "bedroom": 2.0,
                    "living_room": 2.0,
                    "bathroom": 2.0,
                    "kitchen": 3.0,
                    "balcony": 2.5,
                    "stair": 3.0,
                    "corridor": 3.0,
                    "roof": 1.0,
                    "parking": 2.5,
                    "default": 2.0,
                },
                "load_combinations": {
                    "strength_dead_only": {
                        "dead_factor": 1.4,
                        "live_factor": 0.0,
                    },
                    "strength_dead_live": {
                        "dead_factor": 1.2,
                        "live_factor": 1.6,
                    },
                },
                "minimum_preliminary_column_count": 4,
                "column_count_method": "max_room_half_minimum",
                "soil_bearing_kpa_default": 80.0,
                "soil_test_required": True,
                "structural_system": "Reinforced Concrete (RC)",
                "concrete_grade_ksc": 240.0,
                "steel_grade": "SD40",
            },
            "electrical": {
                "voltage_ln": 230,
                "voltage_ll": 400,
                "default_phase_count": 1,
                "branch_conductor_count_1ph": 3,
                "branch_conductor_count_3ph": 5,
                "frequency_hz": 50,
                "power_factor": 0.85,
                "outlet_unit_load_va": 180,
                "lights_per_sqm": 0.15,
                "watt_per_point": 12,
                "max_lights_per_circuit": 10,
                "max_outlets_per_circuit": 8,
                "demand_factor_general": 0.8,
                "demand_factor_lighting": 1.0,
                "heater_power_kw": 3.5,
                "ev_charger_power_kw": 7.0,
                "phase_imbalance_limit_pct": 15.0,
                "ampacity_derating_factor": 1.0,
                "ampacity_derating_basis": (
                    "reference ambient; one branch circuit per PVC conduit; "
                    "engineer to replace for grouping or elevated temperature"
                ),
                "conduit_material": "PVC",
                "wet_area_protection": "RCBO 30mA",
                "general_protection": "MCB",
                "meter_rating": "15(45)A",
                "default_panel_id": "LP-1",
                "branch_interrupting_capacity_ka": 6.0,
                "main_interrupting_capacity_ka": 10.0,
                "upstream_panel": "MDB",
                "panel_location": "INDOOR",
                "panel_mounting": "WALL MOUNTED",
                "grounding_system": "TN-C-S",
                "earth_bar": "50x6 mm copper earth bar at MDB",
                "earth_electrode": "Copper-clad rod 16 mm x 2.4 m",
                "earth_resistance_ohm": 5.0,
            },
            "sanitary": {
                "water_supply_pressure_min_kPa": 100,
                "sewer_type": "septic_tank_or_public",
                "demand_per_person_l_day": 200,
                "reserve_days": 1.0,
                "waste_diameter_mm": 50,
                "vent_diameter_mm": 50,
                "soil_diameter_mm": 100,
                "supply_diameter_mm": 20,
                "minimum_slope": "1:50",
                "slope_by_diameter_mm": {
                    "50": "1:50",
                    "75": "1:100",
                    "100": "1:100",
                    "150": "1:100",
                },
                "pump_head_m": 20.0,
                "pump_efficiency": 0.70,
                "drain_material": "PVC",
                "vent_material": "PVC",
                "supply_material": "PPR",
                "sewer_destination": "septic_tank_or_public",
                "cleanout_required": True,
            },
        },
    },
]


async def seed_standard_profiles(session: AsyncSession) -> int:
    """Seed standard profiles. Returns count of inserted rows."""
    inserted = 0
    for profile in STANDARD_PROFILES:
        profile_id = uuid.uuid5(NAMESPACE_STANDARD, profile["code"])
        # Use ON CONFLICT on (name, version) UK for idempotency
        result = await session.execute(
            text("""
                INSERT INTO bim.standard_profiles
                    (id, name, version, rules_json, is_active, created_at, updated_at)
                VALUES (:id, :name, :version, CAST(:rules_json AS jsonb), true, now(), now())
                ON CONFLICT (name, version) DO NOTHING
            """),
            {
                "id": profile_id,
                "name": profile["name"],
                "version": profile["version"],
                "rules_json": json.dumps(profile["rules_json"], ensure_ascii=False),
            },
        )
        if result.rowcount > 0:
            inserted += 1
            logger.info("seeded_standard_profile", code=profile["code"], id=str(profile_id))
        else:
            logger.info("standard_profile_exists", code=profile["code"])
    await session.commit()
    return inserted


async def get_standard_profile_id(session: AsyncSession, code: str = "TH_RESIDENTIAL_2026") -> uuid.UUID | None:
    """Get the UUID of a standard profile by lookup on (name, version).
    
    The deterministic UUID is used as a fallback, but we resolve by actual
    database lookup to handle the case where a profile already exists with
    a different ID (e.g., manually inserted).
    """
    # Find the profile data by code
    profile_data = next((p for p in STANDARD_PROFILES if p["code"] == code), None)
    if profile_data is None:
        return None
    result = await session.execute(
        text("SELECT id FROM bim.standard_profiles WHERE name = :name AND version = :version"),
        {"name": profile_data["name"], "version": profile_data["version"]},
    )
    return result.scalar_one_or_none()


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
            count = await seed_standard_profiles(session)
            print(f"\n✅ Seeded {count} standard profile(s) (skipped existing)")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
