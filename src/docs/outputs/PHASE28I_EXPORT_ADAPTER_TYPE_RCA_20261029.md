# Export Adapter Type RCA

Status: LOCAL_VERIFIED / RELEASE_OPEN; Goal ACTIVE/no deploy.

Complete CAD3111/3111PASS, all8partitions exit0, exact-inventory/source/dependency
audit passed at scratch/phase28i-full-cad-type-closure-20261029/coverage-audit.json.
No errors/skips/xfail; historical UNIT mock compatibility tests are included,
not zero-mock live proof. Same-source real PG/API baseline completed56PASS4FAIL
for the obsolete Arial-only helper, documented/fixed in API RCP font reader RCA.
Only helper/tests changed after3111; current3126CAD cases are collected only.
Fresh real PG/API recheck completed60/60PASS with strict4partition audit;
native/exact-SHA hosted/Cloud/live/Ref80/B1-B10 OPEN.

Both full backend mypy commands now exit0/245files, including cold
--no-incremental; full app Ruff exits0. Raw scratch logs are
phase28i-full-type-closure-fixed-20261029.log,
phase28i-full-type-closure-cold-20261029.log and
phase28i-backend-ruff-closure-20261029.log. CI coverage guard detected the two
actual RCP PDF modules missing from the lane; both added in full, alongside
new direct geometry/physical column witnesses. Combined guard/source139PASS
31.30s, zero errors/skips. Full frozen CAD execution now passed with an audited
exact3111inventory under scratch/phase28i-full-cad-type-closure-20261029.

Actual scoped8errors/4files, exit1:
scratch/phase28i-export-adapter-type-red-20261029.log. schedule_generator reuses
string value for panel metadata dictionary. elevation_generator maps nullable
raw wall/floor source through float and has untyped roof edge/covering lists.
lighting_rcp_generator divides by an Any font cap metric and uses implicit None
in a correctly optional scale return. exports stair mapper sends optional raw
source through float inside its existing invalid-number sentinel wrapper.

Repair exact roles/containers and explicit numeric presence, float font metric,
explicit None return. Preserve source fields, selected scales, dimension values,
error wrappers, source-missing rejection, all actual drawing formulas and print
calibration. No0/default source, casts/Any escape, mocks, suppressed tests or
document redesign. Existing math.nan invalid sentinel still fails existing
finite-source validation; never export it. Full backend types and actual related
tests must run on settled app code before any deployment claim.

First full type recheck4errors2files exposed an existing roof XY endpoint name
reused as facade datum scalar and ReportLab mm imported as Any. Rename only
datum endpoint and normalize the existing numeric library unit with float(mm),
not a changed unit constant or cast. Exact roof/FFL/label positions remain.
