# Phase28I - Main Versus Branch Pump Source-Role RED

## Task Identity

2026-10-18, Artesia self-inspection. Phase28I/R16-PUMP-2, Goal ACTIVE,
Root-Cause Engineering Protocol Phase3. Canonical worktree
D:/Linux_Work/SCAFFOLD_canvas_detail, branch codex/phase28-engineer-ready-cad,
dirty HEAD299a94b6693ba2fc1a2620d8b5be5b0708818763. Existing dirty production
edits preserved; no production repair/push/deploy or Actions upload here.

## Authority References

AGENTS.md; active28-SPEC/CONTEXT/28I-PLAN and ROADMAP/STATE; Goal attachment
2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt; original Obsidian
Artifacts/2026-10-16   Report issuse.md item16. Read root-cause amendment,
SOURCE_RCA section6, sanitary formulas/BRIEF_MODE_DEFAULTS and actual code.
SECOND_BRAIN_AGENT_OS, CAD_DOCUMENT_SKILL_ROUTING, graph index/tooling,
LIVE_ACCEPTANCE_TEST_PROTOCOL/REVIEW_PACKET_CONTRACT and applicable skills apply.
Historical original PUMP PDF is user-confirmed UNAVAILABLE, not replaced by
these newly generated real documents.

## Acceptance Contract

1. MUST preserve existing nominal INPUT roles separately: original recorded
   main25/branch20 and explicit input variations main32/branch20,main32/branch25.
   They are input tests, not selected catalog dimensions or safe sized pipes.
2. MUST retain exact main input in calculator route constraint
   main_supply_diameter_mm (new required source-role contract); branch fixture
   supplies stay the actual branch input. Existing generic supply is not a
   substitute for the missing main role. No renderer-side sizing or constants.
3. MUST have the pump model and actual PDF Main supply numeric cell represent
   the main input, not branch. Preserve original sources and verify three
   boundaries separately before any corrective production implementation.
4. MUST independently check fixture IDs/counts/WSFU/DFU, daily demand/tank,
   GPM-to-unrounded-LPM/Q conversion, P=rho*g*Q*H/eta and eight actual PDF cells.
   These are bounded parity controls, not proof the assumed head/efficiency are
   physically correct or a real pump/pipe selection is approved.
5. MUST use actual calculators/generator and actual API Brief/revise/design/
   download, bind project/spec/run/export/source/model/manifest/hash. No core
   mocks, suppression, xfail or project-specific production branching.
6. MUST prove actual reader catches deleted main label and numeric cell on
   separate real-output copies; retain original product PDFs unmodified.
7. MUST independently reopen saved PDFs, verify unchanged source hashes,
   declared input variation only and exact-owned test-project cleanup.
8. NON_GOAL: complete actual-ID/catalog/velocity/pressure/head-loss/curve/
   authority/native/live/Cloud approval in this nominal-role checkpoint. All
   remain OPEN requirements of R16-PUMP-2 and the full Goal.

## Root Cause And Dependency Map

Recorded runtime sanitary section has legacy dotted/property-wrapped
water_supply.pipe_size_main25 and pipe_size_branch20. Canonical explicit API
revisions use nested sanitary.water_supply.pipe_size_main/pipe_size_branch;
these reach runtime with exact32/20 or32/25 values.

_calc_sanitary in calculators/orchestrator.py reads only the branch input into
supply_size, otherwise profile supply20. It does not consume pipe_size_main or
emit a main-role constraint. Actual non-floor-drain fixture supplies track this
branch input correctly. sanitary_document._resolve_route_constraints has no
required main-role field. PumpCalculationModel copies supply_diameter_mm into
pipe_sizes_mm.supply. PumpCalcGenerator._append_pipe_basis labels that same
value Main supply. Thus main INPUT is lost and a branch role is mislabeled.
Do not enlarge all fixture branches or alter drawing text alone to hide it.

### Why Previous Numeric Tests Were Green

The earlier actual PUMP numeric test compares PDF Main supply to
route_constraints.supply_diameter_mm. Both contain the same branch value, so
numeric parity passes while the source role is wrong. The new tests compare
calculator/model/printed main independently to the distinct original main INPUT.
The old bounded parity checks remain useful but never established hydraulic
selection, nominal-role correctness, or safety.

| Actual input | Calculator main role | Model/PDF Main supply | Fixture branch |
|---|---|---|---|
|Recorded/fresh original main25,branch20|Missing|20|20|
|Explicit main32,branch20|Missing|20|20|
|Explicit main32,branch25|Missing|25|25|

The mutation of explicit branch changes the wrongly printed main; changing
main alone does not. This is observed actual output, not a guessed visual fix.
Existing JSON/ledgers can represent separate roles; no migration is inferred.
Future implementation must normalize old/canonical input with provenance and
propagate main/branch/riser through all consumers without changing input values.

## Hydraulic Boundary

Nominal25/32 parity is NOT selected actual internal diameter. Current source
profile calls supply material PPR while legacy input also contains a PVC-class
default; product/class identity still needs explicit resolution. The actual
calculator uses preliminary head20m/efficiency0.7 for power, not a complete
route/pressure/curve calculation. Existing pipe_velocity/Hazen-Williams/head
primitives are not invoked by its current sizing path.

The [ICC2018 AppendixP sizing method](https://codes.iccsafe.org/content/IRC2018/appendix-p-sizing-of-water-piping-system)
considers demand, available pressure and pipe/fitting losses. Primary search
excerpt read; direct page fetch403, not claimed as a full document read or Thai
authority. Do not treat the report's2m/s proposal as a universal applicable
threshold, calculate actual velocity with nominal diameter, or claim a25/32
replacement is safe. Real ID/material/class, velocity/authority, pressure,
elevation/friction/fittings/residual head and manufacturer curve remain OPEN.

## Changed Files

| File | Scope |
|---|---|
|tests/helpers/report_pump_roles.py|Recorded-input recomputation, exact cells, independent numeric/role readback|
|tests/services/test_phase28i_report_pump_roles.py|12actual input/audit cases plus2deleted-output reader controls|
|tests/integration/test_phase28h_design_run_roundtrip.py|3real API source/design/download nominal-role cases|
|scratch/run_phase28i_sanitary_baseline.py|pump_roles and retained pump_controls targets; previous targets retained|
|scratch/audit_phase28i_pump_role_baseline.py|Independent actual PDF/source/variant/hash/JUnit/owned-cleanup receipt|
|RCA/coverage/phase/Goal/Obsidian|New partial role defect and explicit unresolved engineering requirements|

No production calculator/model/renderer/schema repaired in this checkpoint.

## Evidence Matrix

| Requirement | Actual evidence | Status | Remaining gap |
|---|---|---|---|
|1-3|9unit and3API assertion RED across three source/model/printed boundaries|ASSERTION_RED|No root-cause repair|
|4|3unit source arithmetic/PDF controls and actual API pre-assert readbacks pass|BOUNDED_CONTROL|Head/efficiency are preliminary, not selected equipment/route proof|
|5|Real Brief/design/download and exact canonical runtime source values retained|EVIDENCE_BOUND|Not pure UI/manual/historical reproduction or Cloud|
|6|2deleted actual label/number reader controls pass|BOUNDED_CONTROL|Not full glyph/clipping/native quality|
|7|1009source hashes unchanged;17actual PDFs reopened;6owned projects absent|EVIDENCE_BOUND|Not full regression|
|8|Hydraulic/native/Cloud requirements preserved explicitly|OPEN|No safety/Goal/LOD350 completion claim|

## Verification Log

Cwd canonical worktree; Python scratch/tooling/phase28i-checks/Scripts/python.exe
-X utf8; isolated real PostgreSQL55439/scaffold_report_red_20261016.

1. Initial --family pump_roles --output scratch/report-pump-role-baseline-20261018:
   unit12FAIL2PASS3.96s/API3FAIL17.92s,0errors/skips, exits1/1. These FAILs
   were missing-quantity KeyErrors in the NEW test helper, not engineering RED.
   Actual calculator fixture rows represent individual IDs and omit quantity;
   corrected reader to honor per-row1default, validate positive integer quantities,
   unique IDs and full sums. Original logs and unchanged1009-source freeze retained.
2. Definitive --family pump_roles --output scratch/report-pump-role-proof-20261018:
   unit9FAIL5PASS4.03s/API3FAIL17.27s,0errors/skips, exits1/1. Full traceback
   identifies boundary/expected/actual nominal values; no production edit.
   1009source hashes unchanged, manifestSHA256
   1d126d1aab98a4eb4d16ac79003d4646ee8d2fceb951a6dd866b6afa57d283a3.
3. Independent auditor --base scratch/report-pump-role-proof-20261018 exit0:
  17actual PDFs reopened; source/model/manifest/download hashes and all3API
   identity sets checked; recorded unit inputs differ only by declared nested
   main/branch inputs;6exact-owned projects from both runs absent. Receipt0
   binds genuine RED and controls, not a correct main design or safe pump.
4. Retained controls --family pump_controls --output
   scratch/report-pump-retained-controls-20261018: sanitary unit56PASS0.72s,
   existing actual API PDF numeric/layout2PASS13.30s,0errors/skips, exits0/0.
   Same1009-source manifest as definitive RED run. Separate --retained-controls
   auditor exit0,2actual PDFs reopened and2owned projects absent. Its
   controls-receipt.json explicitly says parity, not main-role/safety PASS.
5. Extended audit script with the separate retained-controls mode after first
   RED receipt. Original receipt.json preserved with historical auditor hash;
   reran full RED reopen/variant/source/cleanup audit with current script into
   reaudit-receipt.json, exit0,17PDFs/6owned projects again. No receipt overwritten,
   no new test project, no altered product output or engineering threshold.
6. Ruff helper/unit/API/runner/auditor exit0; not the complete repo suite.
7. Canonical5entry checkpoints and Goal attachment synchronized. Original vault
   before113289bytes/SHA256
   ae8a6664047b97f947c80a31c9f19f6b9d2126123cadbad4cd884887da9356e5;
   after117660bytes/SHA256
   87f50d68a014fcad81691fe3ee97351dc23403938d878e668b5e43176046c486.
   Exact complete old-byte prefix verified unchanged after append.

## Visual And Runtime Evidence

Viewed actual API page2 raster
scratch/report-pump-role-proof-20261018/actual-api-main32-branch25-page2.png:
Main supply25 is the branch value although explicit main input32 reaches source.
Actual Q0.0010409882m3/s, head20m,efficiency0.7,power291.8W remain source parity,
not physical sizing approval. Original PDF, full inputs/model/readbacks/logs/
JUnit/receipt retained. No canonical Latest CAD Snapshot replaced by test images.
Actions uploads0; no native/publication/live/Cloud/deploy claim.

## Known Risks And Unverified Items

R16-PUMP-2 PARTIAL_RED only. Actual ID/material/pressure class, source provenance,
velocity criterion authority, upstream pressure, losses/elevation/critical path,
pump curve/operating point/efficiency and cross-document/CAD/BOQ propagation are
unverified. Existing historical sanitary hash, all36baseline, production repair,
complete regression and exact-SHA CI/Cloud remain OPEN. Human actual CAD edit
DEFERRED. No production repair before full baseline gate or explicit sequencing
change. Do not claim this packet closes hydraulic design or the complete Goal.
