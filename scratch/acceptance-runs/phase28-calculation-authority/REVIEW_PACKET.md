# Phase 28 Calculation Authority Review Packet

## Scope

- Runtime `civil` inputs survive Spec compilation and reach calculators.
- Persisted all-floor room inventories are not multiplied by floor count.
- Electrical conductor inventory uses three conductors for 1-phase branches
  and five for 3-phase branches, including protective earth.
- Cable quantities derive from persisted/derived route length, conductor count
  and the versioned waste factor. Missing routes remain `NEEDS_DATA`.
- Floor finish and slab quantities have calculator-owned evidence entries,
  source references, independent recomputation and anti-tamper hashes.
- BOQ persistence no longer assigns a sentinel room or fixed 15 m cable length.
- BOQ persistence no longer borrows or creates global catalog entries and no
  longer selects an arbitrary active price book.

## DB_GAP_CONFIRMED

`bim.boq_items.catalog_entry_id NOT NULL` could not represent a calculated
quantity awaiting exact product selection. Migration
`027_boq_catalog_selection_optional` relaxes only that constraint. It deletes
no rows, keeps the foreign key for selected products and makes downgrade fail
closed while unresolved rows exist.

Offline migration SQL:

```sql
ALTER TABLE bim.boq_items ALTER COLUMN catalog_entry_id DROP NOT NULL;
```

Alembic reports one head:
`027_boq_catalog_selection_optional`.

## Verification

- Ruff on all changed Python and migration files: PASS.
- Python compilation on runtime, evidence and migration modules: PASS.
- Focused calculation/design-run tests: `24 passed`.
- Calculator + Phase 27G + design-run regression after exact-catalog
  hardening: `471 passed`.
- Catalog/price DB suite: `35 setup errors` because local PostgreSQL refused
  the connection (`WinError 1225`). No test body ran, so these are not claimed
  as PASS. CI must execute them against its real PostgreSQL service.
- Alembic offline upgrade from revision 026 to 027: PASS.
- `git diff --check`: PASS.

## Non-Claims

- This packet does not claim Phase 28 complete.
- This packet does not claim production/live PASS.
- This packet does not certify price completeness where no exact catalog code
  or price book was selected.
- Native AutoCAD, cross-artifact and deployed user-journey proof remain later
  hard gates.
