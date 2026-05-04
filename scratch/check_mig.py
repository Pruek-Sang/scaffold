"""Quick check: verify migration 008 columns exist on Neon."""
import os
import asyncio
from dotenv import load_dotenv
load_dotenv("D:/Linux_Work/SCAFFOLD/.env")

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

URL = os.getenv("DATABASE_URL")

async def main():
    engine = create_async_engine(URL)
    async with engine.connect() as conn:
        # Check TOTP columns on admin.users
        r = await conn.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='admin' AND table_name='users' "
            "AND column_name LIKE '%totp%' ORDER BY column_name"
        ))
        print("admin.users TOTP columns:")
        for row in r:
            print(f"  - {row[0]}")

        # Check 2FA columns on admin.auth_sessions
        r2 = await conn.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='admin' AND table_name='auth_sessions' "
            "AND column_name IN ('is_2fa_verified', 'twofactor_verified_at') "
            "ORDER BY column_name"
        ))
        print("admin.auth_sessions 2FA columns:")
        for row in r2:
            print(f"  - {row[0]}")

        # Check totp_recovery_codes table exists
        r3 = await conn.execute(text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='admin' AND table_name='totp_recovery_codes'"
        ))
        rows = r3.fetchall()
        print(f"admin.totp_recovery_codes table: {'EXISTS' if rows else 'MISSING'}")

    await engine.dispose()

asyncio.run(main())
