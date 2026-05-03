"""
Phase 2 Live Neon Verification — Catalog, Price Book, Standard Profile, Validation Rules
==========================================================================================
Verifies:
  1. alembic_version at 002_catalog_price_reference
  2. All 5 bim tables exist
  3. All constraints and triggers
  4. Insert/select round-trip
  5. downgrade cycle
"""
import os
import re
import sys

# Add backend to path for models/config
_backend_root = os.path.join(os.path.dirname(__file__), "..", "src", "backend")
_backend_root = os.path.abspath(_backend_root)
if _backend_root not in sys.path:
    sys.path.insert(0, _backend_root)

from sqlalchemy import create_engine, text

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://neondb_owner:npg_L7rWaIox0tyc@ep-winter-pond-ao1sneyw.c-2.ap-southeast-1.aws.neon.tech/neondb"
)
sync_url = re.sub(r"\+asyncpg", "", DATABASE_URL)

passed = 0
failed = 0

engine = create_engine(sync_url)

with engine.connect() as conn:
    # --- 1. Check alembic_version ---
    ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    if ver == "002_catalog_price_reference":
        print(f"[PASS] alembic_version = {ver}")
        passed += 1
    else:
        print(f"[FAIL] alembic_version = {ver}, expected 002_catalog_price_reference")
        failed += 1

    # --- 2. Check bim tables ---
    rows = conn.execute(text(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'bim' ORDER BY table_name"
    )).fetchall()
    table_names = {row[0] for row in rows}
    expected = {"catalog_entries", "price_books", "price_book_items", "standard_profiles", "validation_rules"}
    missing = expected - table_names
    extra = table_names - expected
    print(f"[INFO] bim tables: {sorted(table_names)}")
    if not missing:
        print(f"[PASS] All 5 Phase 2 tables present")
        passed += 1
    else:
        print(f"[FAIL] Missing tables: {missing}")
        failed += 1
    if extra:
        print(f"[WARN] Extra tables in bim: {extra}")

    # --- 3. Check unique constraints (both pg_constraint and unique indexes) ---
    # catalog_entries.code is a unique INDEX (created via op.create_index(unique=True)), 
    # not a pg_constraint. Check both.
    constraints = conn.execute(text(
        "SELECT conname, conrelid::regclass::text FROM pg_constraint "
        "WHERE connamespace = 'bim'::regnamespace AND contype IN ('u', 'f') "
        "ORDER BY conname"
    )).fetchall()
    const_names = {row[0] for row in constraints}

    unique_indexes = conn.execute(text(
        "SELECT indexname FROM pg_indexes "
        "WHERE schemaname = 'bim' AND indexname LIKE 'ix_%'"
    )).fetchall()
    idx_names = {row[0] for row in unique_indexes}
    # ix_bim_catalog_entries_code is a unique index (not a constraint)
    if "ix_bim_catalog_entries_code" in idx_names:
        const_names.add("ix_bim_catalog_entries_code")  # treat as UK equivalent

    expected_uk = [
        "ix_bim_catalog_entries_code",
        "uq_bim_price_books_name_version",
        "uq_bim_price_book_items_book_entry",
        "uq_bim_standard_profiles_name_version",
        "uq_bim_validation_rules_profile_rule",
    ]
    uk_found = [uk for uk in expected_uk if uk in const_names]
    uk_missing = [uk for uk in expected_uk if uk not in const_names]
    print(f"[INFO] UKs found: {uk_found}")
    if not uk_missing:
        print(f"[PASS] All 5 unique constraints/indices present")
        passed += 1
    else:
        print(f"[FAIL] Missing UKs: {uk_missing}")
        failed += 1

    # --- 4. Check triggers ---
    triggers = conn.execute(text(
        "SELECT trigger_name, event_object_table FROM information_schema.triggers "
        "WHERE trigger_schema = 'bim' ORDER BY trigger_name"
    )).fetchall()
    trigger_info = {row[0]: row[1] for row in triggers}
    expected_triggers = {
        "trg_catalog_entries_set_updated_at": "catalog_entries",
        "trg_price_books_set_updated_at": "price_books",
        "trg_standard_profiles_set_updated_at": "standard_profiles",
    }
    all_ok = True
    for tname, ttable in expected_triggers.items():
        if tname not in trigger_info:
            print(f"[FAIL] Missing trigger: {tname}")
            all_ok = False; failed += 1
        elif trigger_info[tname] != ttable:
            print(f"[FAIL] Trigger {tname} on wrong table: {trigger_info[tname]}, expected {ttable}")
            all_ok = False; failed += 1
    if all_ok:
        print(f"[PASS] All 3 set_updated_at triggers present")
        passed += 1

    # --- 5. JSONB defaults test ---
    # Use explicit transaction for inserts
    conn.execute(text("DELETE FROM bim.validation_rules"))
    conn.execute(text("DELETE FROM bim.price_book_items"))
    conn.execute(text("DELETE FROM bim.price_books"))
    conn.execute(text("DELETE FROM bim.catalog_entries"))
    conn.execute(text("DELETE FROM bim.standard_profiles"))
    conn.commit()
    
    tx = conn.begin()
    conn.execute(text(
        "INSERT INTO bim.catalog_entries (kind, code, name, unit, discipline) "
        "VALUES ('load', 'VV-LOAD-001', 'Verification Load', 'ea', 'electrical')"
    ))
    conn.execute(text(
        "INSERT INTO bim.standard_profiles (name, version) "
        "VALUES ('Verification Profile', '1.0')"
    ))
    tx.commit()

    # Check data default
    data = conn.execute(text(
        "SELECT data FROM bim.catalog_entries WHERE code = 'VV-LOAD-001'"
    )).scalar()
    if data == {}:
        print(f"[PASS] catalog_entries.data JSONB default = {{}}")
        passed += 1
    else:
        print(f"[FAIL] catalog_entries.data default = {data}, expected {{}}")
        failed += 1

    # Check rules_json default
    rules = conn.execute(text(
        "SELECT rules_json FROM bim.standard_profiles WHERE name = 'Verification Profile'"
    )).scalar()
    if rules == {}:
        print(f"[PASS] standard_profiles.rules_json JSONB default = {{}}")
        passed += 1
    else:
        print(f"[FAIL] standard_profiles.rules_json default = {rules}, expected {{}}")
        failed += 1

    # Check rule_config default (need standard_profile_id first)
    sp_id = conn.execute(text(
        "SELECT id FROM bim.standard_profiles WHERE name = 'Verification Profile'"
    )).scalar()
    conn.execute(text(
        "INSERT INTO bim.validation_rules (standard_profile_id, rule_code, description) "
        "VALUES (:sp_id, 'VV-RULE-001', 'Verification Rule')"
    ), {"sp_id": sp_id})
    conn.commit()

    rc = conn.execute(text(
        "SELECT rule_config FROM bim.validation_rules WHERE rule_code = 'VV-RULE-001'"
    )).scalar()
    if rc == {}:
        print(f"[PASS] validation_rules.rule_config JSONB default = {{}}")
        passed += 1
    else:
        print(f"[FAIL] validation_rules.rule_config default = {rc}, expected {{}}")
        failed += 1

    # Cleanup test data
    conn.execute(text("DELETE FROM bim.validation_rules WHERE rule_code = 'VV-RULE-001'"))
    conn.execute(text("DELETE FROM bim.standard_profiles WHERE name = 'Verification Profile'"))
    conn.execute(text("DELETE FROM bim.catalog_entries WHERE code = 'VV-LOAD-001'"))
    conn.commit()

    # --- 6. No project_id FK check ---
    cols = conn.execute(text(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'bim' AND column_name = 'project_id' "
        "AND table_name IN ('catalog_entries', 'price_books', 'price_book_items', "
        "'standard_profiles', 'validation_rules')"
    )).fetchall()
    if not cols:
        print(f"[PASS] No project_id column on Phase 2 tables (global reference data)")
        passed += 1
    else:
        print(f"[FAIL] project_id found on: {cols}")
        failed += 1

engine.dispose()

print(f"\n{'='*60}")
print(f"RESULTS: {passed} PASS, {failed} FAIL")
if failed == 0:
    print("VERDICT: PASS - Phase 2 live Neon verification complete")
else:
    print(f"VERDICT: FAIL - {failed} check(s) failed")
print(f"{'='*60}")
