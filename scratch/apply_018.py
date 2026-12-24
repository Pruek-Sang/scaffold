"""Apply migration 018_fix_voltage_230v on Neon."""
import asyncio
import os

import asyncpg


def database_dsn() -> str:
    dsn = os.environ.get("NEON_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("NEON_DATABASE_URL or DATABASE_URL must be set")
    return dsn.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg2://", "postgresql://"
    )


async def main() -> None:
    conn = await asyncpg.connect(database_dsn())
    try:
        # 1. Check current version
        version = await conn.fetchval("SELECT version_num FROM alembic_version")
        print(f"Current alembic version: {version}")

        if version == "018_fix_voltage_230v":
            print("Already at 018 — skipping")
            return

        # 2. Fix voltage 220V -> 230V
        result = await conn.execute(
            "UPDATE bim.default_values "
            "SET default_value = '230', "
            "    source_standard = 'PEA/MEA nominal 230V/400V per IEC 60038 / วสท. 2001-56 §4.1' "
            "WHERE key = 'electrical.supply.voltage' AND default_value = '220'"
        )
        print(f"  -> Voltage update: {result}")

        # 3. Add foundation warning
        await conn.execute("""
            INSERT INTO bim.default_values
                (key, default_value, unit, data_type, discipline, subcategory,
                 source_standard, source_article, applicability, confidence,
                 notes_th, is_engineer_only)
            VALUES
                ('civil.foundation.type_note',
                 'requires_geotechnical_design', 'text', 'string', 'civil', 'foundation',
                 'วสท. 1008-38 §4.2 — Bangkok soft clay commonly requires pile foundation',
                 NULL, 'always', 'high',
                 'คำเตือน: ดินกรุงเทพเป็น soft clay ต้องมี soil report ก่อนออกแบบฐานราก',
                 true)
            ON CONFLICT (key) DO NOTHING
        """)
        print("  -> Foundation warning inserted")

        # 4. Add soil bearing warning
        await conn.execute("""
            INSERT INTO bim.default_values
                (key, default_value, unit, data_type, discipline, subcategory,
                 source_standard, source_article, applicability, confidence,
                 notes_th, is_engineer_only)
            VALUES
                ('civil.soil.bearing_note',
                 'requires_site_investigation', 'text', 'string', 'civil', 'soil',
                 'วสท. มาตรฐานดิน — 80 kPa is Bangkok assumption only',
                 NULL, 'always', 'high',
                 'คำเตือน: ค่า bearing capacity 80 kPa เป็น assumption เท่านั้น ต้องมี soil test',
                 true)
            ON CONFLICT (key) DO NOTHING
        """)
        print("  -> Soil bearing warning inserted")

        # 5. Update alembic version
        await conn.execute(
            "UPDATE alembic_version SET version_num = '018_fix_voltage_230v'"
        )
        print("  -> Alembic version updated to 018_fix_voltage_230v")

        # 6. Verify
        v = await conn.fetchval(
            "SELECT default_value FROM bim.default_values WHERE key = 'electrical.supply.voltage'"
        )
        print(f"\nVerification:")
        print(f"  Voltage: {v}V")
        count = await conn.fetchval("SELECT count(*) FROM bim.default_values")
        print(f"  Total defaults: {count}")
        fn = await conn.fetchrow(
            "SELECT key, default_value, is_engineer_only FROM bim.default_values "
            "WHERE key = 'civil.foundation.type_note'"
        )
        print(f"  Foundation warning: {fn['default_value']} (engineer_only={fn['is_engineer_only']})")

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
