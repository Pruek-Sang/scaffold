# Phase28I Report - Partial Genuine RED Baseline 2026-10-16

Newer combined execution: [site/PUMP checkpoint](PHASE28I_SITE_PUMP_BASELINE_20261016.md)
records26unit+10API assertion failures and NEW actual API PUMP PDFs. This
11+6checkpoint and its receipts remain history, not current combined totals.

Status: 11 UNIT ASSERTION FAILURES + 6 REAL API ASSERTION FAILURES.
Not repaired, not full-report baseline, not E2E/native/Cloud acceptance.
Canonical checkout: D:/Linux_Work/SCAFFOLD_canvas_detail; dirty baseline HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Goal remains ACTIVE.

Read [the complete 33-issue contract](PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md)
and [source RCA](PHASE28I_REPORT_SOURCE_RCA_20261016.md) with this checkpoint.
This is Phase3 work for already documented causal edges, not authorization to
skip remaining Phase1/2/3 obligations or start production repairs.

## Latest Human Decision: No Original PUMP PDF

The user answered that the original PUMP-CALC page2 PDF is unavailable and
authorized proceeding without it. Stop treating rediscovery as a global hold.
Historical PDF identity remains UNAVAILABLE / NOT REPRODUCED, never PASS.
R16-PUMP-1 now requires a NEW actual product-generated PDF with real immutable
project/spec/run/export/hash identity, exact flow and displayed rounding checks.
Do not substitute it as the old file or invent its old export ID.

Any derived design choice must carry its actual input/provenance and explicit
assumption status. Missing actual pipe ID/material/class, pressure, fittings,
pump curve or applicable design criteria cannot be guessed into verified safety.
The user permits moving forward, not fabricated historical evidence. Keep the
R16-PUMP-2 sizing/pressure/head/authority acceptance unchanged. A new PUMP PDF
has NOT yet been generated in this checkpoint.

## Test Inputs And No-Mock Boundary

New recorded INPUT fixture:
`src/backend/tests/fixtures/phase28i_report_20261016_recorded_input.json`,
SHA256 a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915.
Mechanically extracted from actual retained API readback/source e0124f79...;
no cached calculation outputs or fake engineering results are in this fixture.
The test validates its schema/hash and immutable run identity.

Unit tests hydrate RuntimeHouseSpec, execute calculate_house (all9disciplines
return ok, errors[]), then real geometry enrichment. Opening tests call the
real derive_preliminary_openings on recorded room geometry; NetworkX3.6.1 is
the independent public/private reachability oracle, now declared in backend
development requirements instead of relying on an incidental local install.
This proves source topology, not physical walkable clearance/stair access.

One reader negative control changes only the declared minimum on an isolated
copy of REAL calculated output to the next standard size above its wire. It
must be rejected with a minimum-wire error. This is deliberately invalid test
input, never an exported artifact or a mock of core logic. It stays sensitive
after the producer is repaired; all other wire tests inspect unmodified real
producer output. No mocks, skip/xfail, swallowed errors or project-ID branches
were added to these tests.

The Integration suite uses real Brief/spec/design/calculation/BOQ API paths
and actual PostgreSQL persistence, production migrations and production standard
profile seeds. ASGI HTTP is in-process; it is NOT browser E2E or Cloud proof.
Auth fixture values are not function arguments printed in RED tracebacks.

## Executed Results

| Run | Actual outcome | Evidence |
|---|---|---|
| Final Unit/engine/opening baseline | 11failed, 0errors, 0skips; exit1; 1.74s | scratch/report-source-baseline-red-20261016.log and .xml |
| Final real API/PostgreSQL baseline | 6failed, 0errors, 0skips; exit1; 22.44s | scratch/report-api-source-baseline-red-20261016.log and .xml |
| First API attempt on empty owned DB | 3SETUP ERRORS: admin.roles absent; NOT defect RED | scratch/report-api-red-20261016.log and .xml |
| Actual Alembic upgrade through029 | exit0; existing migrations, no schema edits | scratch/report-api-migration-20261016.log |
| Earlier actual API red after migration | 3assertion failures, exit1;16.18s | scratch/report-api-red-after-migration-20261016.log and .xml |
| Expanded API precursor | 6assertion failures, exit1;23.32s | scratch/report-api-source-circulation-red-20261016.log and .xml |
| Existing opening-layout controls, unchanged | 31passed,0fail/errors/skips; exit0;0.72s | scratch/report-existing-opening-controls-20261016.log and .xml |
| Independent receipt/cleanup/security inspection | exit0;15owned project IDs queried,0remaining; no JWT/auth bearer in final RED logs | scratch/report-red-checkpoint-20261016/receipt.json |
| Ruff: both test modules, extraction and receipt helpers | exit0, all checks passed | actual terminal execution; not engineering acceptance |

The receipt binds log/JUnit/test/fixture/requirements hashes. Its timing is
explicitly POST_RUN_CHECKPOINT, NOT a pre-run full-tree freeze. Before any
production repair, freeze the full tested dirty source/dependency manifest and
complete the remaining required baseline inventory. Do not retrofit its timing.

The unchanged31opening tests pass while all3new circulation tests fail on this
same production baseline. This reproduces the coverage gap: the existing
component-connected predicate does not imply privacy/public-access validity.
It is not evidence that all older tests are worthless or deliberately cheated;
retain them as adjacency/opening controls and add the missing design predicates.

### Genuine Failure Examples

```text
R16-E601-1/R16-E602-1: routed sizing lost declared wire minimum
minimum_mm2=2.5, before_mm2=2.5, after_mm2=1.5

R16-E201-2: route-length estimation invented equipment room membership
source_room_ids=[], after_room_ids=[six ground-floor room IDs]

R16-E201-1/R16-E202-1: no explicit AC selection
parking/utility/hallway: occupant_load_btu=800, selected_btu=9000

R16-A201-2: generated utility access requires private-room transit
exterior -> Parking -> Living -> Kitchen -> Bathroom1 -> Utility

R16-A202-1: generated upper access requires another private room
Hallway -> Bedroom1 -> Bedroom3 / Bathroom2

test_r16_e601_evidence_gate_rejects_wire_below_declared_minimum
Failed: DID NOT RAISE ElectricalCalculationEvidenceError
```

These are actual assertion failures, not expected text fabricated for a log.
Full tracebacks, source IDs and actual values are in the original logs above.

## Issue Coverage: Partial, Not All33

| Issue rows | Unit proof | Real API proof | Still missing |
|---|---|---|---|
| R16-E601-1 / R16-E602-1 | 3load types lose own minimum; reader accepts invalid minimum | persisted16undersized rows | clauses/derating/fault/RCD, actual SLD/schedule/all formats |
| R16-E201-2 | route estimation invents pump membership | persists fallback floor-room IDs | correct sourced host, placement, actual cable/maintenance geometry |
| R16-E201-1 / R16-E202-1 | parking/utility/hallway get unselected AC | same real API inventory defect | kitchen/explicit exceptions and every downstream ledger/document |
| R16-A201-2 | real opening producer requires bathroom transit | same persisted topology | actual passage/door swept geometry/native/UI |
| R16-A202-1 | bed3/shared bath require bedroom transit | same persisted topology | stair landing connection and physical clearances/native/UI |

All remaining source/setback/orientation/roof/vehicle/stair/furniture/dimension,
control/wire/pipe/leader ink, PV, panel layout, sanitary/PUMP and cross-document
predicates remain OPEN. Existing complete-export/routing-budget and historical
sanitary hash blockers are unchanged. No initial green historical observation
is forced red merely to satisfy wording; distinguish NOT_REPRODUCED from PASS.

## Reproduction

Working directory is the canonical checkout. Environment names only are shown;
the actual local DB uses127.0.0.1:55439/scaffold_report_red_20261016, no cloud DB.

```powershell
$env:PYTHONPATH='src/backend;src'
$env:PYTHONIOENCODING='utf-8'
$env:SCAFFOLD_SKIP_DB_SEED='1'
& .\scratch\tooling\phase28i-checks\Scripts\python.exe -X utf8 -m pytest src/backend/tests/calculators/test_phase28i_report_source_regressions.py -q --tb=long --junitxml=scratch/report-source-baseline-red-20261016.xml

# DATABASE_URL must point to the isolated, migrated, owned local test database.
Remove-Item Env:SCAFFOLD_SKIP_DB_SEED -ErrorAction SilentlyContinue
& .\scratch\tooling\phase28i-checks\Scripts\python.exe -X utf8 -m pytest src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_real_api_source_design_constraints -q --tb=long --basetemp=scratch/report-api-source-baseline-red-20261016 --junitxml=scratch/report-api-source-baseline-red-20261016.xml
```

The original runs redirected all output to their matching .log and preserved
$LASTEXITCODE. Do not overwrite these evidence files on a later rerun: choose
fresh owned basetemp/log/JUnit names. The receipt helper accepts observed exit
codes, independently checks assertion-only JUnit and queries exact owned IDs.

## Deliberate Boundary

No engineering production code changed in this checkpoint. Only tests, recorded
inputs, test dependency, scratch evidence helpers and plan/report context changed.
No full regression, E2E, new native plot/PUMP PDF, CI/CD, push/deploy, Cloud API
or Actions upload. Human CAD edit remains DEFERRED; no engineering/global PASS.
Next work remains the required report-wide baseline/independent oracles, then
same-test root fixes, full local regression and exact-SHA CI/Cloud/native/live.
