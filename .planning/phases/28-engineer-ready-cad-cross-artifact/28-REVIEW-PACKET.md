# Phase 28 Review Packet

## Task Identity

- task: Phase 28 post-closure SLD and Load Schedule refinement
- phase: 28, engineer-ready CAD and cross-artifact baseline
- worker: Artesia / Codex
- checkpoint date: 2026-08-13 Asia/Bangkok
- subsystem: electrical document models, PDF/XLSX renderers and live oracles
- worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
- branch: `codex/phase28-engineer-ready-cad`
- status: baseline and electrical-document refinement deployed with exact-SHA live proof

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
| `R2` | MUST | shared topology/schedule model and deployed oracle evidence | CI semantic gate plus live SLD/Load Schedule oracle | PASS | none for exercised 1-phase live scenario |
| `R3` | MUST | regenerated XLSX, Excel-exported local PDFs and deployed workbook | visual inspection plus local 3P and live 1P parsing | PASS | 3-phase remains local/CI, not live-proven |
| `R4` | MUST | formal-device metadata and deployed PDF vector renderer | live raster/vector oracle and UI Preview screenshot | PASS | none for exercised 1-phase live scenario |
| `R5` | MUST | model-owned phase demand currents and calculator trace | code review, formula and tamper tests | PASS | none locally |
| `R6` | MUST | 231 focused local tests plus exact-SHA repository gates | local commands, CI `31721056369`, CD backend/golden gates | PASS | none |
| `R7` | MUST | merge `0536838`, CI/CD/live evidence and downloaded artifacts | CD `31721590904`, final live gate and evidence inspection | PASS | none for exercised live scenario |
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
- current deployed evidence was downloaded from artifacts `9190585624`,
  `9190513386` and `9190435926` under
  `scratch/acceptance-runs/phase28-live-31721590904/`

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
| SLD/XLSX refinement exact-SHA CI/CD/live | PASS | merge `0536838`; CI `31721056369`; CD `31721590904`; final live gate `94528708716` |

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

The merged and deployed refinement closes the remaining SLD and Load Schedule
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
main CI 31721056369: PASS
CD 31721590904: PASS
Live Smoke Fast 31724342520: PASS
```

Deployed live evidence for merge `0536838e9d638a0700e7512b0f87e202b3d782f8`:

- project `f371b91a-03e8-4c45-8adc-2f299be73298`
- spec `5d8ce1df-f318-40b5-b2f9-8f2edde2543a`
- design run `0643d61e-501e-4e9d-b0d5-d966159f8279`
- SLD topology oracle: `23/23` assertions, `22/22` circuit IDs, no value mismatch
- SLD render oracle: `22/22` assertions, objective score `100%`, `49` formal symbols
- Load Schedule oracle: `28/28` assertions, `22` actual rows, connected
  `26,515.04 VA`, demand `25,075.04 VA`
- overall live verdict: `42/42` coverage rows, `0` failures and `0`
  `NEEDS_EVIDENCE`
- Preview screenshots and downloaded parser artifacts were produced by the same
  deployed run; the final gate downloaded and validated the evidence artifacts

The deployed scenario is `1PH-230V`. The 3-phase odd/even layout and mirrored
wire/conduit contract are covered by local rendering and repository CI, but are
not represented as 3-phase live proof.

## Residual Limits

- 3-phase rendering is local/CI proven, not yet exercised by the deployed live
  variation scenario
- native AutoCAD was not rerun for this electrical-document-only refinement;
  the DXF generator and DXF runtime contract did not change
- source status remains `derived_preliminary` and every affected artifact still
  requires engineer sign-off
- professional engineering approval, coordination/clash review and construction
  suitability remain outside automated acceptance

## GPT Secondary Review

Review-only verification was run against the complete pre-merge scoped diff.
The reviewer made no file changes and returned:

```text
VERDICT: NEEDS_EVIDENCE
R1-R6: PASS
R7: NEEDS_EVIDENCE
```

The reviewer's only blocker was exact-SHA CI/CD/live evidence. That blocker is
now closed by merge `0536838`, CI `31721056369`, CD `31721590904`, downloaded
Preview/file-open/visual evidence and the shared project/spec/design-run
lineage above. No reviewer code finding remained open.

## Delivery Verdict

Phase 28 and the SLD/XLSX refinement: `PASS_WITH_EVIDENCE` for a preliminary
engineer-handoff baseline. This verdict is evidence-bound to the exact SHAs and
run IDs in this packet; it is not construction approval. The 3-phase document
variant remains local/CI proven until a future deployed variation run exercises
that service type.

## Phase 28H Pre-Commit Review Packet

Status: `LOCAL_PASS / LIVE_NEEDS_EVIDENCE`.

This section supersedes any older Phase 28 closure claim for the Phase 28H
changes. The earlier `42/42` live result does not cover the new Solar, BOQ,
SLD-symbol, electrical-DXF or native-deployed-byte contracts.

| Gate | Result | Evidence |
|---|---:|---|
| Focused Solar/BOQ/SLD/DXF contracts | PASS | `56 passed`, plus `5 passed` SLD/DXF and `65 passed` golden live-contract tests |
| Local A-G DB/API variation | PASS | `1837/1837` assertions; scoped cleanup PASS |
| Full backend regression | PASS | `2057 passed`, `90 skipped`, `4 xfailed`; `0` Phase 28H skips |
| Frontend regression | PASS | lint PASS, `109` tests PASS, production build PASS |
| Python static checks | PASS | app Ruff and mypy (`193` files) PASS; final scoped changed-file Ruff still required after documentation patch |
| Native AutoCAD local | PASS | 4 packages, 5 floors, `23/23`; DXF open/AUDIT/save DWG/reopen/AUDIT with `0 found / 0 fixed` |
| Native runner availability | PASS | private repository runner `SCAFFOLD-AutoCAD-2026` online with `Windows/X64/autocad` labels |
| Exact-SHA CI/CD/live/native | NEEDS_EVIDENCE | no Phase 28H commit or deployed run exists yet |

Local artifact anchors:

- variation: `scratch/acceptance-runs/phase28h-local-rerun-auth-25690820-193027`
- native: `scratch/acceptance-runs/phase28h-native-auth-25690820-195046/native-autocad-verdict.json`
- full backend JUnit: `D:/Linux_Work/scratch/phase28h-full-backend.xml`

At the pre-commit checkpoint, the allowed verdict remained `NEEDS_EVIDENCE`
until one exact commit SHA passed CI, migration/canary/traffic promotion, live
A-G truth oracles, Preview and Download byte binding, native AutoCAD on the
downloaded deployed packages, evidence upload/download, scoped cleanup and the
final anti-forgery gate. The addendum below records that closure.

## Phase 28H Exact-SHA Closure Addendum

Status: `PASS_WITH_EVIDENCE` for the automated preliminary engineer-handoff
contract. This is not construction approval.

| Requirement | Level | Exact-SHA evidence | Status | Remaining gap |
|---|---|---|---|---|
| Solar state/provenance and A-G variation | MUST | live oracle `1837/1837` on six fresh projects | PASS | engineer approval for installed systems |
| BOQ discipline, price, amount, total and tamper truth | MUST | live BOQ oracle `90/90` | PASS | none for Phase 28H contract |
| SLD exact fields, symbols, composition and lineage | MUST | topology `27/27`; weighted render rubric `100/100` | PASS | construction design review remains external |
| Load Schedule source/formula parity | MUST | live oracle `32/32` | PASS | none for Phase 28H contract |
| Electrical/Solar DXF and native compatibility | MUST | AutoCAD 2026 native gate `23/23` on deployed packages | PASS | not a certification of constructability |
| Exact deployment and anti-forgery | MUST | CI `32761112599`; CD `32761730704`; final job `97565339181` | PASS | none |

Evidence artifacts:

- `post-test-evidence-32761730704`, artifact `9534737855`
- `native-autocad-evidence-32761730704`, artifact `9535527807`
- `live-e2e-evidence-32761730704`, artifact `9534105210`
- `visual-gate-evidence-32761730704`, artifact `9534024737`

The clean live verdict contains `44` coverage rows, `30` artifacts, `32`
lineage records, `5` DB contracts and `6` negative controls, with no fail or
needs-evidence row. Final anti-forgery verified all required proof files,
environment bindings, timestamps, oracle verdicts and 26 proof-index paths.

Declared residual: the architectural DXF package's own
`cross_artifact_verdict.json` remains `NEEDS_EVIDENCE` only for comparing floor
dimension labels against floor PDFs that are exported separately and are not
embedded in the DXF ZIP. Every sheet score is `92.86-100`, and the separate
Phase 28H live/native gates passed. Do not reinterpret this addendum as full
architectural package certification.
