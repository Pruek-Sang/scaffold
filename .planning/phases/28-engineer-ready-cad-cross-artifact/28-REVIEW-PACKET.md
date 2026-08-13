# Phase 28 Review Packet

## Task Identity

- task: Phase 28 post-closure SLD and Load Schedule refinement
- phase: 28, engineer-ready CAD and cross-artifact baseline
- worker: Artesia / Codex
- checkpoint date: 2026-08-13 Asia/Bangkok
- subsystem: electrical document models, PDF/XLSX renderers and live oracles
- worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
- branch: `codex/phase28-engineer-ready-cad`
- status: baseline deployed; refinement local-pass and awaiting exact-SHA live proof

## Authority References

- `AGENTS.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-SPEC.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-PLAN.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-FORMULA-INVENTORY.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `C:\Users\Welcome\Documents\Obsidian Vault\Prototype\DRAFT   Guideline DXF for Autocad.md`
- `C:\Users\Welcome\Documents\Obsidian Vault\Prototype\Detail.md`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| `R1` | MUST | Render every calculated circuit exactly once; no source circuit may become SPARE. |
| `R2` | MUST | SLD and Load Schedule must share circuit ID, breaker, wire, load and phase values from the same electrical models. |
| `R3` | MUST | 1-phase and 3-phase workbooks must be readable and auditable; 3-phase must expose odd/even wire and conduit values. |
| `R4` | MUST | SLD must be a real topology diagram with formal source, protection, panel, branch, load and ground symbols. |
| `R5` | MUST | Renderers may format and serialize but may not choose or replace engineering values. |
| `R6` | MUST | Local tests, lint, typing, formula, raster and semantic oracles must pass without mock product data or bypass. |
| `R7` | MUST | Exact-SHA CI/CD and deployed Preview/Download/live oracle evidence must pass before the refinement is called production PASS. |
| `R8` | SHOULD | Visual composition should follow the supplied references while remaining source-driven and variable across house scenarios. |
| `R9` | NON_GOAL | This change does not certify construction readiness or replace engineer review. |

## Changed Files

| Path | Change | Owner scope | Reason |
|---|---|---|---|
| `src/backend/app/services/generators/schedule_generator.py` | modify | XLSX renderer | professional 1P/3P panel layout and source-backed summaries |
| `src/backend/app/services/generators/sld_generator.py` | modify | PDF renderer | formal electrical symbols and readable branch topology |
| `scratch/post_test_oracles/__init__.py` | modify | live evidence oracle | mirrored conductor checks and SLD formal-device proof |
| `src/backend/tests/test_generators.py` | modify | generator regression | layout, formula, completeness and merged-header assertions |
| `src/backend/tests/unit/test_phase27g_mep_contract.py` | modify | MEP contract | source parity, raster and formal-symbol assertions |
| `src/backend/tests/golden/test_live_acceptance_test_contracts.py` | modify | anti-regression | prevent weakening mirrored 3P contract |
| `src/backend/tests/helpers/document_semantic_expectations.py` | modify | semantic parser | canonical 3P header alternatives |
| Phase 28 review/handoff/scorecard | modify | governance | separate baseline live proof from refinement status |

## Requirement Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `R1` | MUST | `PanelScheduleModel.circuits`; 1P 11 rows, 3P 22 rows | generator and MEP suites | PASS | none locally |
| `R2` | MUST | shared topology/schedule model and live oracle code | semantic and golden contract suites | PASS | deployed refinement bytes pending |
| `R3` | MUST | regenerated XLSX and Excel-exported one-page PDFs | visual inspection plus mirrored-size oracle | PASS | deployed workbook pending |
| `R4` | MUST | formal-device metadata and PDF vector renderer | raster oracle, PDF render and visual inspection | PASS | deployed SLD pending |
| `R5` | MUST | model-owned phase demand currents and calculator trace | code review, formula and tamper tests | PASS | none locally |
| `R6` | MUST | 231 focused tests plus Ruff/mypy/diff check | commands in verification log | PASS | repository CI pending |
| `R7` | MUST | no evidence exists for refinement commit yet | exact-SHA CI/CD/live | NEEDS_EVIDENCE | push, deploy and live proof required |
| `R8` | SHOULD | supplied reference structure and rendered screenshots | manual comparison | PASS | engineer visual sign-off remains useful |
| `R9` | NON_GOAL | preliminary watermark/source status | document text and metadata | NOT_APPLICABLE | engineer approval remains external |

## Verification Log

All commands ran from `D:\Linux_Work\SCAFFOLD_canvas_detail` with exit code 0:

```text
py -3 -m pytest -q src/backend/tests/test_generators.py                         -> 80 passed
py -3 -m pytest -q src/backend/tests/unit/test_phase27g_mep_contract.py        -> 54 passed
py -3 -m pytest -q src/backend/tests/golden/test_live_acceptance_test_contracts.py -> 60 passed
Phase 28 calculation/model/DXF suites                                          -> 37 passed
py -3 -m ruff check <ten intended Python files>                                -> PASS
py -3 -m mypy schedule_generator.py sld_generator.py --ignore-missing-imports  -> PASS
git diff --check                                                               -> PASS
```

## Visual And Runtime Evidence

- `scratch/acceptance-runs/phase28-local-electrical-refinement/load-schedule-1phase-header-page-1.png`
- `scratch/acceptance-runs/phase28-local-electrical-refinement/load-schedule-3phase-header-page-1.png`
- `scratch/acceptance-runs/phase28-local-electrical-refinement/sld-1phase-page-1.png`
- `scratch/acceptance-runs/phase28-local-electrical-refinement/sld-3phase-page-1.png`
- both workbook sheets were regenerated after the header patch and exported
  through desktop Excel before inspection
- baseline production evidence and IDs are recorded under Baseline Production
  Closure; those IDs do not certify the current refinement bytes

## Scope

This packet covers calculator evidence, DrawingSet models, source-driven
architectural/MEP DXF, cross-artifact parity, engineer package anti-tamper,
variation tests and native AutoCAD local verification.

It does not claim construction-grade engineering approval. Synthesized geometry
remains `derived_preliminary` and must be reviewed by an engineer.

## Ownership Boundaries

| Layer | Owns | Must not own |
|---|---|---|
| Brief/Spec | user intent and selected design basis | rendered artifact values |
| calculators/evidence | formulas, units, rounding and resolved engineering values | drawing coordinates |
| DrawingSet/discipline models | topology, geometry and source maps | independent engineering recalculation |
| renderers | visual layout and file serialization | fallback engineering values |
| package/oracles | byte/hash/lineage/parity verification | product-data substitution |

## Main Changes

- calculator evidence is attached before render and independently verified
- electrical devices are materialized from calculated circuits and room source
- sanitary synthesized risers/outlets carry deterministic source references
- DXF includes editable RCP, roof, site, section, four elevations and MEP layers
  when their canonical source data exists
- source-rich sheets use objective >=80 scorecards; missing source hard-fails
- SLD, Load Schedule, Pipe Layout and DXF carry shared artifact traces
- engineer package verifies exact bytes, hashes, design run and source model
- canonical DXF linetypes remain valid over repeated export generation

## Evidence Matrix

| Gate | Verdict | Evidence |
|---|---|---|
| full backend type check | PASS | mypy, 192 source files |
| scoped lint | PASS | all changed/new Phase 28 Python files |
| pure model/render/parity | PASS | 85 tests |
| migrated PostgreSQL package/RBAC | PASS | 7 tests |
| DB semantic DXF/electrical placement | PASS | 17 tests |
| structural migration round-trip | PASS | 1 test, upgrade and downgrade body executed on disposable PostgreSQL |
| fresh migration chain | PASS | empty disposable database upgraded from base through 027/028; one Alembic head |
| full local backend suite | NO_VERDICT | process reached the bounded 30-minute timeout without a summary; exact-SHA CI remains authoritative |
| variation matrix | PASS_LOCAL | four distinct house scenarios, 100% source completeness |
| architectural scorecards | PASS_LOCAL_WITH_SOURCE | every source-rich sheet and category >=80 |
| anti-forgery | PASS_LOCAL | re-hashed manifest/scorecard/DXF tampering rejected |
| native AutoCAD local | PASS | both floors open/audit/save/reopen, 0 errors |
| baseline exact-SHA CI | PASS | main `858b97a`; CI run `31713050864` |
| baseline CD/canary/migration | PASS | CD run `31713595283` and all required live jobs passed |
| baseline deployed Brief-to-download | PASS | project/spec/design-run/export lineage recorded below |
| baseline native AutoCAD on deployed bytes | PASS | both deployed floor DXFs audit/save/reopen with zero errors |
| SLD/XLSX refinement exact-SHA CI/CD/live | NEEDS_EVIDENCE | local change is not deployed yet; previous evidence cannot certify new bytes |

## Native Local Evidence

- scenario: 2 floors, 4 bedrooms, 3 bathrooms, 3-phase, solar,
  `wet_core_left`
- package SHA-256:
  `d0d076c56d0eff3fc6670f63927a01a81a4201b1122d432f9b8299888c046eb0`
- floor 1 SHA-256:
  `e856be74c96fa0c0508380f23c724ec42ae824be35778d0670893d2005eba73a`
- floor 2 SHA-256:
  `3bc9e0c8dd277b0520a2bf985764683e246ee73ebf81807c0314c6868caab748`
- drawing set model hash:
  `63ec874272f4bc2a362515d86f37b7d26b8fd0a7cfca3b5e9f741077ed04784d`

## Known Limits

- The native local scenario intentionally has no confirmed site, roof or
  section source, so its ZIP contains floor/RCP/sanitary sheets only. The
  source-rich architectural fixture proves those other views locally but is
  not production evidence.
- A zero-error AutoCAD AUDIT proves file compatibility, not engineering design
  approval, clash-free routing or visual equivalence to the Obsidian examples.
- Production live and manual visual sign-off remain mandatory hard gates.
- The broad local suite is not counted as PASS or FAIL because it returned no
  test summary before the bounded timeout. Focused results remain valid but do
  not replace the repository-wide CI gate.

## Baseline Production Closure

The Phase 28 CAD and cross-artifact baseline was merged to `main` at
`858b97a45b1fad3bf25b12dfce04f405b76266f4`. The following evidence applies to
that exact baseline only:

- CI run `31713050864`: PASS
- CD run `31713595283`: PASS, including live file-open, E2E, visual and final
  anti-forgery gates
- live project `02db37b5-fcf6-4899-a8b2-79570b5cce54`
- live spec `ffcce855-6692-4d99-b20a-d35de687e12f`
- live design run `f18af84c-8bd5-4f37-9b48-8b6aa2124523`
- deployed DXF export `4475e277-78dc-4986-bad8-df6b00ed757b`
- deployed SLD export `0cbd2190-38d7-48e4-9ca7-e8a98e0bb9af`
- live evidence artifacts `9187316791`, `9187238728` and `9187142412`
- native AutoCAD 2026: floor 1 `1300` objects, floor 2 `800` objects; both
  open/audit/save/reopen with zero errors

The production source status was `preliminary`. This is an editable engineer
handoff baseline, not a construction-ready or engineer-approved claim.

## Post-Closure Electrical Document Refinement

The current unmerged refinement closes the remaining SLD and Load Schedule
presentation gaps without moving engineering authority into a renderer:

- 1-phase workbook renders all `11/11` calculated circuits
- 3-phase workbook renders all `22/22` calculated odd/even circuits, with wire
  and conduit evidence visible on both sides
- phase totals, demand values and demand currents come from
  `PanelScheduleModel`; displayed current formulas divide by source `voltage_ln`
- SLD renders utility, kWh meter, MCCB, panel, bus groups, branch breakers,
  load terminals and ground from `ElectricalTopologyModel`
- SLD circuit IDs, breaker ratings, wire labels, load VA and phases reconcile to
  the same source rows as Load Schedule
- regenerated 1-phase and 3-phase XLSX files were exported through desktop
  Excel to one-page PDFs and visually inspected after the header-layout change

Current refinement verification:

```text
generator regression: 80 passed
MEP document contract: 54 passed
live acceptance contract tests: 60 passed
Phase 28 calculation/model/DXF suites: 37 passed
Ruff: PASS
mypy, schedule + SLD generators: PASS
git diff --check: PASS
```

This refinement remains `LOCAL_PASS_AWAITING_EXACT_SHA_LIVE` until its own
commit passes CI, CD, deployed Preview/Download parsing and live oracles.

## Unverified Items

- exact refinement commit has not yet run in repository CI
- refined SLD/PDF and Load Schedule/XLSX bytes have not yet been downloaded
  from the deployed product
- deployed Preview and Download identity for the refined exports is not yet
  proven by export ID, SHA-256 and model hash
- native AutoCAD does not need to be rerun unless the deployed DXF bytes change;
  this refinement does not modify the DXF generator
- professional engineering approval and construction suitability remain outside
  automated acceptance

## GPT Secondary Review

Review-only verification was run against the complete uncommitted scoped diff.
The reviewer made no file changes and returned:

```text
VERDICT: NEEDS_EVIDENCE
R1-R6: PASS
R7: NEEDS_EVIDENCE
```

The blocker is exact-SHA CI/CD/live evidence for the refinement. The reviewer
explicitly rejected reusing baseline `858b97a` evidence for the new bytes and
required deployed Preview/Download hashes, export IDs, model hashes, parser
results, visual oracles and shared design-run lineage.

## Delivery Verdict

Baseline Phase 28: `PASS_WITH_EVIDENCE` for an engineer-handoff baseline.

Current SLD/XLSX refinement: `REVIEW_READY_LOCAL`. Do not attribute the
baseline production evidence to the refinement bytes; merge only after its own
exact-SHA CI/CD/live closure.
