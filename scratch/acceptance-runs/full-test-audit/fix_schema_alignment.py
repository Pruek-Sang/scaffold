"""Fix rooms.confidence column type: JSONB -> Numeric(3,2) to match ORM model."""
import os
import sys

try:
    import psycopg2
except ImportError:
    print("ERROR: psycopg2 not installed")
    sys.exit(1)

URL = os.environ.get("LIVE_DB_URL", "").replace("+asyncpg", "")
if not URL:
    print("ERROR: LIVE_DB_URL not set")
    sys.exit(1)

conn = psycopg2.connect(URL)
conn.autocommit = False
cur = conn.cursor()

# Check current type
cur.execute(
    "SELECT data_type FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='rooms' AND column_name='confidence'"
)
row = cur.fetchone()
current_type = row[0] if row else "NOT FOUND"
print(f"Current bim.rooms.confidence type: {current_type}")

if current_type == "jsonb":
    print("Converting JSONB -> Numeric(3,2)...")
    # Drop default if any, change type
    cur.execute("ALTER TABLE bim.rooms ALTER COLUMN confidence TYPE NUMERIC(3,2) USING NULL")
    print("  Converted successfully.")
elif "numeric" in current_type.lower():
    print("Already numeric. No change needed.")
else:
    print(f"Unexpected type: {current_type}. Attempting conversion...")
    cur.execute("ALTER TABLE bim.rooms ALTER COLUMN confidence TYPE NUMERIC(3,2) USING NULL")
    print("  Converted.")

# Also fix exports.scope — migration says server_default='project', NOT NULL
# My script created it nullable without default
cur.execute(
    "SELECT column_default, is_nullable FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='exports' AND column_name='scope'"
)
row = cur.fetchone()
if row:
    print(f"\nCurrent bim.exports.scope: default={row[0]}, nullable={row[1]}")
    if row[0] is None:
        print("Fixing exports.scope default and NOT NULL...")
        cur.execute("ALTER TABLE bim.exports ALTER COLUMN scope SET DEFAULT 'project'")
        cur.execute("ALTER TABLE bim.exports ALTER COLUMN scope SET NOT NULL")
        print("  Fixed.")
    else:
        print("  Already has default. OK.")

# Fix rooms.name_th — migration says String(200), I used VARCHAR(100)
cur.execute(
    "SELECT character_maximum_length FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='rooms' AND column_name='name_th'"
)
row = cur.fetchone()
if row:
    print(f"\nCurrent bim.rooms.name_th max_length: {row[0]}")
    if row[0] and int(row[0]) < 200:
        print("Extending to VARCHAR(200)...")
        cur.execute("ALTER TABLE bim.rooms ALTER COLUMN name_th TYPE VARCHAR(200)")
        print("  Extended.")
    else:
        print("  OK (already >= 200).")

# Fix floors.status — migration says NOT NULL with default 'preliminary'
# Fix rooms.status — same
# Fix rooms.source — same with default 'ai'
for table, col, expected_default, expected_nullable in [
    ("floors", "status", "'preliminary'::character varying", "NO"),
    ("rooms", "status", "'preliminary'::character varying", "NO"),
    ("rooms", "source", "'ai'::character varying", "NO"),
]:
    cur.execute(
        "SELECT column_default, is_nullable FROM information_schema.columns "
        f"WHERE table_schema='bim' AND table_name='{table}' AND column_name='{col}'"
    )
    row = cur.fetchone()
    if row:
        print(f"\n  bim.{table}.{col}: default={row[0]}, nullable={row[1]}")
        if row[0] is None:
            defaults = {"status": "'preliminary'", "source": "'ai'"}
            d = defaults.get(col, "'unknown'")
            print(f"  Fixing default to {d}...")
            cur.execute(f"ALTER TABLE bim.{table} ALTER COLUMN {col} SET DEFAULT {d}")
        if row[1] == "YES":
            print(f"  Fixing NOT NULL...")
            cur.execute(f"ALTER TABLE bim.{table} ALTER COLUMN {col} SET NOT NULL")

# Create missing indexes from migration
for idx_name, idx_ddl in [
    ("ix_bim_rooms_status", "CREATE INDEX ix_bim_rooms_status ON bim.rooms(status)"),
    ("ix_bim_exports_scope", "CREATE INDEX ix_bim_exports_scope ON bim.exports(scope)"),
    ("ix_bim_exports_room_id", "CREATE INDEX ix_bim_exports_room_id ON bim.exports(room_id)"),
]:
    try:
        cur.execute(idx_ddl)
        print(f"\n  Index {idx_name}: CREATED")
    except psycopg2.errors.DuplicateTable:
        print(f"\n  Index {idx_name}: already exists")

conn.commit()
print("\n=== Schema alignment complete ===")

# Verify
cur.execute(
    "SELECT column_name, data_type, column_default, is_nullable, character_maximum_length "
    "FROM information_schema.columns "
    "WHERE table_schema='bim' AND table_name='rooms' "
    "ORDER BY ordinal_position"
)
print("\nFinal bim.rooms columns:")
for r in cur.fetchall():
    print(f"  {r[0]}: {r[1]} (default={r[2]}, nullable={r[3]}, max_len={r[4]})")

cur.close()
conn.close()
