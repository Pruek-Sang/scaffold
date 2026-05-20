"""Live DB schema verification — checks alembic_version and migration 019 columns."""
import os
import sys

try:
    import psycopg2
except ImportError:
    print("ERROR: psycopg2 not installed. Run: py -3 -m pip install psycopg2-binary")
    sys.exit(1)

URL = os.environ.get("LIVE_DB_URL", "").replace("+asyncpg", "")
if not URL:
    print("ERROR: LIVE_DB_URL env var not set")
    sys.exit(1)

conn = psycopg2.connect(URL)
cur = conn.cursor()

# 1. alembic_version
cur.execute("SELECT version_num FROM alembic_version")
rows = cur.fetchall()
print("=== alembic_version ===")
for r in rows:
    print(f"  version_num = {r[0]}")

# 2. bim.floors
cur.execute(
    "SELECT column_name, data_type, column_default "
    "FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='floors' "
    "ORDER BY ordinal_position"
)
print("\n=== bim.floors columns ===")
for r in cur.fetchall():
    print(f"  {r[0]}: {r[1]} (default: {r[2]})")

# 3. bim.rooms
cur.execute(
    "SELECT column_name, data_type "
    "FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='rooms' "
    "ORDER BY ordinal_position"
)
print("\n=== bim.rooms columns ===")
for r in cur.fetchall():
    print(f"  {r[0]}: {r[1]}")

# 4. bim.exports
cur.execute(
    "SELECT column_name, data_type "
    "FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='exports' "
    "ORDER BY ordinal_position"
)
print("\n=== bim.exports columns ===")
for r in cur.fetchall():
    print(f"  {r[0]}: {r[1]}")

# 5. bim.design_runs
cur.execute(
    "SELECT column_name, data_type "
    "FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='design_runs' "
    "ORDER BY ordinal_position"
)
print("\n=== bim.design_runs columns ===")
for r in cur.fetchall():
    print(f"  {r[0]}: {r[1]}")

# 6. Migration 019 column check
print("\n=== MIGRATION 019 STATUS ===")
required = {
    ("bim", "floors", "status"),
    ("bim", "floors", "source_spec_id"),
    ("bim", "rooms", "status"),
    ("bim", "rooms", "source"),
    ("bim", "rooms", "confidence"),
    ("bim", "rooms", "source_spec_id"),
    ("bim", "rooms", "source_mapping_run_id"),
    ("bim", "rooms", "name_th"),
    ("bim", "exports", "scope"),
    ("bim", "exports", "room_id"),
    ("bim", "design_runs", "assumptions"),
}

cur.execute(
    "SELECT table_schema, table_name, column_name "
    "FROM information_schema.columns "
    "WHERE table_schema='bim'"
)
existing = set(cur.fetchall())

for req in sorted(required):
    status = "OK" if req in existing else "MISSING"
    print(f"  {req[0]}.{req[1]}.{req[2]}: {status}")

cur.close()
conn.close()
