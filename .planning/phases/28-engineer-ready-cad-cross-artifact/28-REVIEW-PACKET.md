# Phase 28 Review Packet

## Wave 28-1: Calculation Authority

### Scope

- electrical, sanitary, structural and quantity values are owned by calculators
  and frozen evidence manifests, not by PDF/XLSX/DXF renderers
- this checkpoint adds the structural profile, independent structural oracle,
  display-only STR-CALC renderer and reversible profile data migration
- no production project, catalog, user, price book or export data is modified by
  local verification

### Structural Source Ownership

| Concern | Owner after change | Renderer policy |
|---|---|---|
| slab and superimposed dead loads | frozen structural StandardProfile + civil calculator | display only |
| room live loads | frozen room type/area + structural profile | display only |
| strength combinations | frozen structural profile + civil calculator | display only |
| water/solar/HVAC supplemental dead load | sanitary/solar/HVAC calculator outputs | display only |
| preliminary column/footing basis | civil calculator | display only, preliminary label required |
| material basis | frozen structural profile | display only |
| seismic values | explicit frozen Brief site data | fail closed or `NEEDS_SITE_DATA` |

### Evidence

| Gate | Result | Evidence |
|---|---|---|
| targeted Ruff | PASS | all changed structural/calculation/test files passed |
| calculation/generator regression | PASS | `90 passed` after the migration test was added |
| broader calculator/generator regression | PASS | `492 passed` before the migration test addition |
| structural tamper oracle | PASS | changed room and footing outputs fail independent recomputation even after manifest re-hash |
| Alembic revision graph | PASS | one head: `028_structural_calculation_profile` |
| migration PostgreSQL round-trip | NEEDS_EVIDENCE | local PostgreSQL unavailable; CI must execute the test body, not skip it |
| DB-backed semantic DXF suite | NEEDS_EVIDENCE | must execute in CI against disposable PostgreSQL |
| native AutoCAD open/audit/save/reopen | NEEDS_EVIDENCE | Wave 28-11 |
| deployed Brief-to-artifact journey | NEEDS_EVIDENCE | Wave 28-11 |

### Migration Safety

- upgrade stores the complete previous `rules_json` under
  `_migration_028_rules_backup` before filling missing structural defaults
- existing structural values win over migration defaults
- downgrade restores the exact backup JSON
- the migration test uses the disposable CI database and a rollback-only test
  transaction; it must not point at production

### Delivery Verdict

`REVIEW_READY_LOCAL`, not Phase PASS. Wave 28-1 remains open until its DB test
body executes successfully in CI. Phase 28 remains open until all drawing,
cross-artifact, native AutoCAD and live acceptance gates pass.
