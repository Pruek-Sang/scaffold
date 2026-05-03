"""Quick Neon verification script — all phases"""
import os
import sqlalchemy as sa

url = os.environ.get("DATABASE_URL", "")
if "+asyncpg" in url:
    url = url.replace("+asyncpg", "")

engine = sa.create_engine(url)
with engine.connect() as conn:
    tables = conn.execute(sa.text(
        "SELECT table_schema, table_name FROM information_schema.tables "
        "WHERE table_schema IN ('admin','bim','audit') "
        "ORDER BY table_schema, table_name"
    )).fetchall()

    rev = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()

    triggers = conn.execute(sa.text(
        "SELECT count(*) FROM information_schema.triggers "
        "WHERE trigger_schema IN ('admin','bim','audit')"
    )).scalar()

    print(f"Revision: {rev}")
    print(f"Tables: {len(tables)}")
    print(f"Triggers: {triggers}")
    print()
    for s, t in tables:
        print(f"  {s}.{t}")
