"""Apply migration 019_room_provenance to live Neon DB."""
import os
import sys

try:
    import psycopg2
    from psycopg2 import sql
except ImportError:
    print("ERROR: psycopg2 not installed. Run: py -3 -m pip install psycopg2-binary")
    sys.exit(1)

URL = os.environ.get("LIVE_DB_URL", "").replace("+asyncpg", "")
if not URL:
    print("ERROR: LIVE_DB_URL env var not set")
    sys.exit(1)

conn = psycopg2.connect(URL)
conn.autocommit = False
cur = conn.cursor()

# 1. Verify current state
cur.execute("SELECT version_num FROM alembic_version")
current = cur.fetchone()[0]
print(f"Current alembic_version: {current}")

if current == "019_room_provenance":
    print("Migration 019 already applied. Nothing to do.")
    cur.close()
    conn.close()
    sys.exit(0)

# 2. Apply columns
STEPS = [
    # (description, SQL)
    ("bim.floors.status", "ALTER TABLE bim.floors ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'preliminary'"),
    ("bim.floors.source_spec_id", "ALTER TABLE bim.floors ADD COLUMN source_spec_id UUID"),
    ("bim.rooms.status", "ALTER TABLE bim.rooms ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'preliminary'"),
    ("bim.rooms.source", "ALTER TABLE bim.rooms ADD COLUMN source VARCHAR(20) NOT NULL DEFAULT 'ai'"),
    ("bim.rooms.confidence", "ALTER TABLE bim.rooms ADD COLUMN confidence JSONB"),
    ("bim.rooms.source_spec_id", "ALTER TABLE bim.rooms ADD COLUMN source_spec_id UUID"),
    ("bim.rooms.source_mapping_run_id", "ALTER TABLE bim.rooms ADD COLUMN source_mapping_run_id UUID"),
    ("bim.rooms.name_th", "ALTER TABLE bim.rooms ADD COLUMN name_th VARCHAR(100)"),
    ("bim.exports.scope", "ALTER TABLE bim.exports ADD COLUMN scope VARCHAR(20)"),
    ("bim.exports.room_id", "ALTER TABLE bim.exports ADD COLUMN room_id UUID"),
    ("bim.design_runs.assumptions", "ALTER TABLE bim.design_runs ADD COLUMN assumptions JSONB"),
]

print("\nApplying columns...")
for desc, ddl in STEPS:
    try:
        cur.execute(ddl)
        print(f"  {desc}: ADDED")
    except psycopg2.errors.DuplicateColumn:
        print(f"  {desc}: already exists (OK)")

# 3. Apply foreign keys
FKS = [
    ("fk_bim_floors_source_spec_id",
     "ALTER TABLE bim.floors ADD CONSTRAINT fk_bim_floors_source_spec_id "
     "FOREIGN KEY (source_spec_id) REFERENCES bim.project_specs(id) ON DELETE SET NULL"),
    ("fk_bim_rooms_source_spec_id",
     "ALTER TABLE bim.rooms ADD CONSTRAINT fk_bim_rooms_source_spec_id "
     "FOREIGN KEY (source_spec_id) REFERENCES bim.project_specs(id) ON DELETE SET NULL"),
    ("fk_bim_rooms_source_mapping_run_id",
     "ALTER TABLE bim.rooms ADD CONSTRAINT fk_bim_rooms_source_mapping_run_id "
     "FOREIGN KEY (source_mapping_run_id) REFERENCES bim.brief_mapping_runs(id) ON DELETE SET NULL"),
    ("fk_bim_exports_room_id",
     "ALTER TABLE bim.exports ADD CONSTRAINT fk_bim_exports_room_id "
     "FOREIGN KEY (room_id) REFERENCES bim.rooms(id) ON DELETE SET NULL"),
]

print("\nApplying foreign keys...")
for desc, ddl in FKS:
    try:
        cur.execute(ddl)
        print(f"  {desc}: ADDED")
    except psycopg2.errors.DuplicateObject:
        print(f"  {desc}: already exists (OK)")

# 4. Create indexes
INDEXES = [
    ("ix_bim_floors_source_spec_id", "CREATE INDEX ix_bim_floors_source_spec_id ON bim.floors(source_spec_id)"),
    ("ix_bim_rooms_source_spec_id", "CREATE INDEX ix_bim_rooms_source_spec_id ON bim.rooms(source_spec_id)"),
]

print("\nCreating indexes...")
for desc, ddl in INDEXES:
    try:
        cur.execute(ddl)
        print(f"  {desc}: CREATED")
    except psycopg2.errors.DuplicateTable:
        print(f"  {desc}: already exists (OK)")

# 5. Update alembic_version
cur.execute("UPDATE alembic_version SET version_num = '019_room_provenance'")
print("\nalembic_version updated to 019_room_provenance")

conn.commit()
print("\n=== Migration 019 applied successfully ===")

# 6. Verify
cur.execute("SELECT version_num FROM alembic_version")
print(f"Verified alembic_version: {cur.fetchone()[0]}")

# Count new columns
cur.execute(
    "SELECT COUNT(*) FROM information_schema.columns "
    "WHERE table_schema='bim' AND column_name IN ("
    "  'status','source_spec_id','source','confidence',"
    "  'source_mapping_run_id','name_th','scope','room_id','assumptions'"
    ")"
)
count = cur.fetchone()[0]
print(f"Total migration 019 columns found: {count}/11")

cur.close()
conn.close()
print("Done.")
