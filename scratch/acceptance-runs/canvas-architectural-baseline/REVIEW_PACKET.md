# Phase 27G Canvas, MEP, And DXF Consolidation Review Packet

## Task Identity

- Task: Complete the source-driven Canvas architectural baseline, preserve the pending Phase 27G MEP work, and prove the paired `FLR-PLAN-PDF` / `FLR-PLAN-DXF` contract.
- Phase: Phase 27G focused continuation of Phase 27.
- Branch: `codex/canvas-architectural-baseline`.
- Base: `origin/main@ad08be23542261a3c3f150dccfd487b92c0b7292`.
- Worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`.
- Date: 2026-08-01 Asia/Bangkok.
- Consolidation: the preserved Phase 27G tracked changes were committed separately and then integrated into this branch. Historical preservation commits are not merge sources.

## Authority References

- `AGENTS.md`
- `.planning/phases/27-document-quality-contract-refactor/27-SPEC.md`
- `.planning/phases/27-document-quality-contract-refactor/27-CONTEXT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-PLAN.md`
- `.planning/phases/27-document-quality-contract-refactor/27-DOCUMENT-OUTPUT-CONTRACT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-HANDOFF.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/BIM native Series/SCAFFOLD_CALCULATION_ENGINE_SPEC.md`
- Obsidian snapshot `scratch/obsidian_report_snapshot/Report  ความถูกต้อง.md`
- Local project and electrical chunk corpora under `google_drive_mcp_standalone`
- User-provided Thai residential floor-plan, sanitary, SLD, and panel-schedule references
- Obsidian `Prototype/DRAFT   Guideline DXF for Autocad.md`

`src/docs/governance/REPO_FOCUS.md` does not exist in this checkout. No replacement authority was invented.

## Required Pipeline

```text
Brief UI
-> extracted/spec fields
-> calculation and discipline ledgers
-> persisted architecture/MEP geometry
-> Canvas / PDF / DXF renderers
-> UI Preview and Download
-> parser, visual, lineage, and cross-artifact oracles
```

Renderers must not calculate product values independently. Reference images and local audit fixtures are not product data.

## Acceptance Contract

| ID | Requirement | Current status |
|---|---|---|
| R1 | Brief controls floor count, room program, wet-core preference, and deterministic layout variant. | `LOCAL_PASS` |
| R2 | Canvas renders persisted rooms, walls, openings, dimensions, and source status without frontend repacking or cumulative fit drift. | `LOCAL_PASS` |
| R3 | Canvas presents a readable white drawing sheet with room-specific color/detail while preserving stable dimensions and responsive constraints. | `LOCAL_PASS`; deployed visual proof pending |
| R4 | `FLR-PLAN-DXF` consumes the same positioned geometry, uses millimetres/canonical layers, and preserves editable entities, lineage, per-floor scale, DIMSTYLE, source maps, persisted sanitary fixtures/routes, RCP, roof, and site sheets. | `LOCAL_PASS`; AutoCAD pending |
| R5 | `FLR-PLAN-PDF` and DXF use the same sheet code, per-floor scale, and source room dimensions. | `LOCAL_TEST_ONLY`; deployed paired proof pending |
| R6 | Electrical and sanitary outputs consume ledgers/calculation results; breaker, wire, conduit, voltage drop, phase, fixture, route, pump, and source profile values are not copied from reference images. | `LOCAL_PASS`; DB/live proof pending |
| R7 | Live E2E must create a new project through UI, submit a real Thai Brief, run design, inspect Canvas, generate documents, preview/download the UI export, compare absolute Canvas/DXF room, wall, and opening geometry, reject a translated negative control, parse files, attach evidence, and delete only the test project. | `NEEDS_LIVE_EVIDENCE` |
| R8 | Real AutoCAD must open, inspect layers, edit, save, reopen, and plot the downloaded DXF before compatibility is claimed. | `NEEDS_AUTOCAD_EVIDENCE` |
| R9 | Historical worktrees must be preserved until their tracked/untracked evidence is archived, then removed one by one after the integrated branch is merged. | `PENDING_AFTER_MERGE` |
| R10 | No construction-grade, clash-free, engineer-approved, or measured 80% similarity claim is allowed from local parser tests. | `ENFORCED_NON_GOAL` |

## Implemented Scope

- Real Brief field `program.layout_variant` accepts wet-core left/right intent and reaches spec materialization.
- Residential room program, two deterministic layout variants, hosted openings, walls, room lineage, and ancillary architecture snapshots are persisted server-side.
- Canvas uses backend geometry and renders a stable white sheet, pastel room zones, wall/opening shapes, basic residential symbols, dimensions, scale, north arrow, floors, and readable source status.
- DXF emits per-floor modelspace and `Layout1`, canonical architecture/MEP layers, room/wall/opening geometry, editable detail entities, XDATA, dynamic scale-specific DIMSTYLE, title block `A1-01`, source status, and proof maps.
- DXF emits editable named paper-space sheets for each floor's RCP plus source-driven roof and site plans. Every auxiliary entity carries its sheet binding, and every named sheet has one viewport and a matching sheet/title/scale/status/lineage title block.
- Persisted `bim.plumbing_fixture_placements` rows become editable `S-FIXT` symbols and labels with fixture/source XDATA. `bim.pipe_routes` and source-driven plumbing segments remain editable `S-PIPE`/`S-VENT` polylines; DB route vocabulary (`supply_cold`, `supply_hot`, `drainage`, `vent`, `rainwater`) is normalized only at the DXF convention boundary.
- Floor Plan PDF selects a scale from source bounds and publishes the same scale and source dimensions used by the DXF contract.
- Electrical calculation uses sourced service breaker ratings and records `elec_panel_main_breaker@SCAFFOLD_CALCULATION_ENGINE_SPEC-3.4`.
- Electrical and sanitary ledgers/models preserve breaker, wire, conduit, phase, load, voltage-drop, fixtures, route vertices, pump basis, and discipline source status.
- The pure-UI E2E journey clicks `Generate all`, opens each card's `Preview`, downloads from the modal, and proves preview/download hashes match the same UI-facing export ID.
- Its DXF oracle compares absolute Canvas coordinates to `A-ROOM`, `A-WALL`, `A-DOOR`, and `A-WIND` source geometry within 2 mm. A synthetic 100 mm whole-sheet translation must be rejected, so origin normalization cannot hide a shifted drawing.

## Local Verification

### 2026-08-02 CD follow-up

- Main CD run `30712551016` failed before deployment. No Cloud Run or live PASS is claimed from that run.
- Backend RCA: the snapshot writer accepted an immutable `baseline_room_unit`, while the loader incorrectly required every hydrated room to contain complete `run_scoped` wall geometry. The loader now accepts a dimension-only room only when its recorded lineage is `baseline_room_unit`; invalid lineage, `run_scoped` without geometry, and partial geometry still fail closed.
- AI RCA: the CD runner installed Ruff `0.16.1`, while the prior local check used `0.15.12`. Source code was updated for `0.16.1`; lint rules and workflow commands were not changed.
- Local proof: Ruff `0.16.1` over `src/ai` passed; the architecture/Canvas/generator regression set passed `122` tests; AI/golden checks passed `47` tests with `20` existing environment skips; focused snapshot/geometry checks passed `6` tests; an inline negative control accepted a dimension-only baseline and rejected partial geometry.
- PostgreSQL-backed `test_export_service.py` bodies remain `NEEDS_CI_DB` because no local PostgreSQL or Docker engine is running. They must pass in CI/CD before deployment.
- GPT CLI review timed out without a verdict. Reviewer status is `UNAVAILABLE`, not `PASS`; CI/CD and live evidence remain mandatory.

| Command / scope | Result |
|---|---|
| Backend calculators, Brief/spec, architecture snapshots, Canvas schema, geometry selection, generators, Phase 27G contract, and live anti-bypass contracts | `399 passed` |
| CAD foundation, source dimensions, cross-artifact, BOQ formulas, and dimension traceability | `53 passed` |
| CAD negative controls: wrong scale-bar geometry, undersized title text, and sanitary line without `pipe_type` | `3/3 rejected as FAIL` |
| Frontend component/unit suite | `17 files / 109 passed` |
| Frontend TypeScript, ESLint, Prettier, production build | `PASS` |
| Focused Python mypy and Ruff | `PASS` |
| Semantic-gate compatibility repair: floor-plan contracts + CAD foundation | `11 passed`; Ruff/mypy `PASS` |
| CAD audit and artifact regeneration | `PASS as local evidence pack` |
| `git diff --check` | `PASS`; line-ending warnings only |
| Current Phase 27G DXF continuation: generators, CAD source/cross-artifact/dimension oracles, export mapping, electrical contracts | `180 passed` |
| Current service-ledger and DB-payload pure tests | `31 passed` |
| Current negative controls: removed fixture source XDATA and mismatched RCP title block | `2/2 rejected as FAIL` |
| Current DB-backed export and semantic suites | test bodies did not start because PostgreSQL refused the local connection (`WinError 1225`); `NEEDS_CI_DB`, not PASS or product FAIL |
| Current frontend regression | type-check/lint/build `PASS`; `17 files / 109 tests passed` |
| Current Ruff + mypy | `PASS`; mypy checked `181 source files` |
| CI semantic scale correction | `81` generator/CAD tests + `51` CAD foundation/cross-artifact tests passed; Ruff and focused mypy passed |

The CAD-only files use no database, so their local rerun set
`SCAFFOLD_SKIP_DB_SEED=1` to avoid an unrelated autouse role-seed connection;
all 53 test bodies ran. An initial invocation without that setting completed
9 assertions and reported 44 setup errors because local PostgreSQL refused
the connection (`WinError 1225`). Those setup errors are neither product
failures nor a PASS. DB-backed coverage remains `NEEDS_CI_DB`.

`npm audit --omit=dev` reports the current React Router RSC-action advisory
against `7.18.2`. SCAFFOLD uses client-side browser routing and does not expose
React Router RSC actions, but no patched npm release is currently available.
This is recorded as a residual dependency risk; the project was not
downgraded to an older version with known prior advisories to manufacture a
green audit.

## CAD Probe Evidence

The probe is a deterministic local audit fixture, explicitly marked `not_live_product_data=true`. It is not accepted as live evidence.

The current engineer-baseline package is also local-only evidence. Its CAD oracle reports `local_verdict=PASS` and overall `NEEDS_EVIDENCE` because the package intentionally contains no live Floor Plan PDF. It includes one persisted fixture, cold-water/drain/vent route semantics, two RCP layouts, title-block checks, and anti-tamper tests. The default Mode 1 contract now packages even a single-floor house as ZIP with `manifest.json`, `dim_source_map.json`, `cad_quality_oracle.json`, and the physical DXF; raw one-file output is reserved for explicit Mode 2. No AutoCAD PASS is claimed.

- Package SHA-256: `66093e423774e12756972f6cd3e42dd68ec540aaa503e7431442734f07c55514`
- Package bytes: `25582`
- `scratch/acceptance-runs/canvas-architectural-baseline/generated-dxf/engineer-baseline-package.zip`
- `scratch/acceptance-runs/canvas-architectural-baseline/generated-dxf/engineer-baseline-cad-oracle.json`
- `scratch/acceptance-runs/canvas-architectural-baseline/generated-dxf/floor-1-engineer-baseline.png`

- Floor 1: 173444 bytes, SHA-256 `0eb7f858b09e51b2b23fbf32f1e6e4d7423bc4ee01bb67b428b82123c934ce3a`
- Floor 2: 139680 bytes, SHA-256 `16f7a646fdb74553689b394ab1377230ebbb865dec4fd5720e11408c12bb8142`
- ZIP: 34640 bytes, SHA-256 `b3d0233443dba61186a96339a716f238224eb87ff343a79fc4cd94fc3c53ae1e`
- Manifest SHA-256: `ac7b982d40c3349cd4d86fc8c554afb4e9f68277fabacaf83129a26c88b84d52`
- Floors: 1 and 2, each `1:75`, one `Layout1` viewport, scale-specific `SCAFFOLD-DIM-PLAN-1-75`
- Architecture source status: `preliminary`
- Electrical, sanitary, and civil status in this architecture-only probe: `needs_data`
- Audit now reports PDF/DXF scale and dimension reconciliation as `LOCAL_TEST_ONLY`, not deployed PASS.

Tracked evidence:

- `scratch/cad-quality-current-state/artifacts/dxf/floor-1.dxf`
- `scratch/cad-quality-current-state/artifacts/dxf/floor-2.dxf`
- `scratch/cad-quality-current-state/artifacts/probe-flr-plan-dxf.zip`
- `scratch/cad-quality-current-state/artifacts/manifest.json`
- `scratch/cad-quality-current-state/artifacts/probe-summary.json`
- `scratch/cad-quality-current-state/cad_one_house_reality_probe.json`
- `scratch/cad-quality-current-state/cad_quality_current_state_audit.json`

## Review Findings And Corrections

The independent strict reviews returned `FAIL` and identified:

- missing `1:75` DIMSTYLE,
- sheet code drift from `A1-01`,
- stale audit/evidence wording,
- layout variant not exposed through the real Brief contract,
- no exact Canvas-to-DXF coordinate comparison,
- weak source trace for the service main breaker,
- and absent deployed/AutoCAD proof.

The latest GPT review then identified two additional code blockers. Both are
addressed in the current diff and covered by focused tests:

- default single-floor Mode 1 no longer bypasses ZIP, manifest, source-map, and
  CAD-oracle production; only explicit Mode 2 returns raw DXF;
- sanitary source status is now rolled up from persisted fixtures and routes,
  so a verified fixture-only floor cannot be mislabeled `needs_data`.

The final staged-patch GPT review returned `NEEDS_EVIDENCE`, with `R1`, `R2`,
and `R4` as `PASS` and explicitly reported no remaining code-level blocker.
Its remaining items are the CI DB, deployed visual/live journey, real AutoCAD,
and post-merge worktree evidence listed below. GLM remained unavailable because
the provider returned HTTP 429 (no quota/resource pack); Claude Opus remained
unavailable because its CLI OAuth token had expired (HTTP 401). Neither provider
failure is treated as reviewer PASS.

The implementation now addresses those code-level items, including the later reviewer finding that a normalized room-only oracle could hide whole-sheet translation and did not prove UI export binding. The strengthened oracle covers absolute rooms, unique walls, and opening spans inside the pure-UI Generate/Preview/Download journey. Deployed and AutoCAD proof remain open by design. GLM and Claude availability are reported in their reviewer logs; provider failure is never converted into reviewer PASS.

CI run `30594282753` exposed four semantic-contract regressions after the
source-driven DXF changes. Product code now keeps room labels on canonical
`A-ROOM`, normalizes legacy `utility` input before HVAC/RCD calculation, and
uses the available A3 drawing band instead of an extra hidden 30 mm inset so
the 10.0 x 8.5 m semantic house fits honestly at 1:50. The semantic DXF
allowlist was stale relative to the already-enforced `X-VPORT` non-plot
paper-space contract; adding that one canonical layer is a contract correction,
not a skip, assertion removal, or broader unknown-layer allowance.
The next CI run exposed two more stale assertions: one queried room labels from
`A-ANNO` even though the canonical room layer is `A-ROOM`, and one required
exact generic names such as `LIVING` while the real Brief-owned labels are
`LIVING ROOM` and `BATHROOM 1`. The corrected tests still require the canonical
layer, expected label families, closed/snapped room geometry, and at least two
distinct residential room types.

PR CI run `30710924381` then executed all 234 document semantic bodies and
failed one unchanged contract because the 10.0 x 8.5 m residential PDF reported
`1:75` instead of the required fitting `1:50`. Root cause was an inflated
model-space evidence envelope that reserved 2.6 m vertically for delivery
notes already repeated in the paper-space title block. Product code now places
those notes in paper space, uses a compact 100 mm grid extension and 300 mm
overall-dimension offset, and selects the shared PDF/DXF scale from the actual
visible model envelope. The first post-fix reviewer correctly rejected a
500 mm lower grid tail that could be cropped; the compact grid extension closes
that defect in product geometry. No test was skipped, weakened, or edited for
this correction. The focused local suites above pass; the unchanged DB-backed
semantic body remains for the next CI run.

The final scale-correction GPT review (`019fbe83-0ef7-7db0-9832-ec59ea069ce5`)
returned `NEEDS_EVIDENCE` with no remaining code-level blocker. It confirmed the
1:50 envelope and compact-grid crop correction while retaining CI, deployed
live, real AutoCAD, and post-merge consolidation as mandatory open evidence.

PR CI run `30713734708` passed, including the PostgreSQL-backed backend suite.
PR `#77` was merged as `07cc6399826d18b0e0a003f08d1bcba000442719`, and main CI
run `30713961810` passed all required jobs. CD run `30714168671` then stopped in
`backend-test-gate` before migrations or tests because mypy 2.3 rejected the
optional Gemini SDK fallback class as a duplicate definition. AI lint, frontend,
and golden gates passed, but deploy and every post-deploy live job were skipped;
that run is therefore `FAIL`, never live evidence.

The follow-up keeps the optional SDK import lazy while storing the SDK's concrete
`APIError` type on the extractor instance after client initialization. This
preserves the narrow expected-error boundary without a duplicate module-level
symbol or broad `Exception` catch. The unchanged backend tree passes exact local
`mypy 2.3.0` across all 181 source files; exact Ruff 0.16.1 and focused snapshot
tests are rerun before the follow-up commit. No product test, workflow, migration,
skip, or artifact-persistence rule is changed by this correction.

### 2026-08-03 live-evidence repair before the next main CD

- The prior post-deploy `file-open` job could not reach its test body because the
  workflow environment lacked the SQLAlchemy async extra. The workflow now
  installs the dependency required by the existing real file-open harness; no
  assertion, skip rule, artifact upload, or gate policy was weakened.
- The harness had a local Python binding error: `TestLSPExport` asserted the
  shared pipeline `spec_id` without first reading it from the same live-pipeline
  payload. It now reads that value before the assertion. This restores the
  existing lineage check rather than changing its expected value.
- The public Canvas payload now emits the documented `run_scoped` lineage while
  retaining the internal snapshot representation. This lets the UI/live oracle
  distinguish persisted design-run geometry from a baseline-only room unit.
- `FLR-PLAN-DXF` now carries an editable, model-space `FLOOR PLAN - LEVEL n`
  title on `A-ANNO` with SCAFFOLD lineage XDATA. This makes the floor semantic
  inspectable by the existing DXF live oracle rather than relying on paper-space
  title-block text.
- Load Schedule demand formulas now sum the real `PER-ROOM-LOAD` circuit rows
  directly. The prior `SUMIF`/`IF` formulas were valid Excel functions but were
  not supported by the production preview formula evaluator, causing a live
  discrepancy. The renderer does not introduce reference-image values or
  fabricated totals.
- Standard electrical profile data and additive migration `026` expose an
  explicit ampacity derating factor and basis. Existing profile values override
  the default, and downgrade restores the exact JSON backup. This is preliminary
  engineering data, not a construction or clash-free claim.
- Local verification on this staged scope: `203 passed` backend contract,
  snapshot, generator, CAD, and live-acceptance tests; frontend `17 files / 109
  passed`; Python compile, Ruff, mypy (`181` source files), Alembic head `026`,
  workflow YAML syntax, and `git diff --check` passed. The warning-only ezdxf /
  pyparsing deprecations did not change test verdicts.

The next main CD must still execute the PostgreSQL-backed test bodies and every
post-deploy job. Local proof above is intentionally recorded as `LOCAL_PASS`;
Cloud Run live proof and real AutoCAD open-edit-save-reopen-plot proof remain
`NEEDS_EVIDENCE`.

### Production RCA repair pending deployment

CD run `30839836300` is a real production `FAIL`, not a partial PASS. Its
three failing post-deploy jobs were classified before this patch:

- `post-deploy-live-visual` sampled every wall at its midpoint. That point can
  intentionally be erased by a persisted door/window opening. The test now
  selects a deterministic uncut span from the same `wall_segment_id` and
  opening coordinates, preserves the `>= 0.75` wall threshold, and fails when
  a wall has no drawable span. This corrects an invalid anchor rather than
  lowering the visual contract.
- `post-deploy-live-e2e` shadowed the parsed DXF mapping named `actual` with a
  scalar room measurement. The geometry assertion then dereferenced a float
  instead of the parsed floor. Renaming that loop variable restores the exact
  existing Canvas-to-DXF assertion and translation negative control.
- `post-deploy-live-file-open` received actual calculated circuit rows, but
  the runtime fallback omitted the same residential derating profile already
  installed by migration `026` and the standard-profile seed. The fallback now
  uses the identical declared `1.0` reference condition and basis text. It is
  emitted as `profile_default`, remains hashable in the design basis, and a
  Brief or stored StandardProfile overrides it. It is not copied from a panel
  reference image or presented as site-verified installation data.
- The CAD oracle remains unchanged. The live file-open test now retains the
  exact downloaded DXF/ZIP and paired PDF, verifies persisted byte count and
  SHA-256, and records their relative artifact paths in lineage before running
  the existing CAD gate. A remaining CAD failure can therefore be reproduced
  from the same bytes instead of guessed from a summary JSON.

Local verification for this repair:

| Scope | Result |
|---|---|
| `test_phase27g_mep_contract.py` | `52 passed` |
| Frontend TypeScript + ESLint | `PASS` |
| Playwright discovery for the modified deployed E2E/visual suites | `26 tests parsed` |
| CAD downloaded-artifact persistence helper | byte-for-byte round-trip `PASS` |
| `git diff --check` | `PASS` |

The broad scratch-file Ruff check still reports an existing unrelated
`F841` at `scratch/test_live_file_open_artifacts.py:1746`; it was not altered
or suppressed by this repair. No final Ruff or live acceptance claim is made
from that result. The next main CI/CD run must execute the configured checks,
deploy, preserve artifacts, and make all four post-deploy jobs pass.

## Live Evidence Required Before PASS

1. Push and merge the reviewed commit to `main`.
2. CI runs DB-backed suites with its PostgreSQL service.
3. CD deploys backend/frontend revisions and Cloud Run traffic points to those revisions.
4. `post-deploy-live-file-open`, `post-deploy-live-e2e`, `post-deploy-live-visual`, and the final anti-forgery gate all run their test bodies without skip/bypass.
5. The live E2E creates a fresh project, proves `wet_core_left`, compares absolute Canvas room/wall/opening geometry with the DXF from the same UI export ID, rejects a 100 mm translation, opens Preview, downloads and parses the same bytes, uploads evidence, and deletes only that test project.
6. The downloaded DXF is manually opened and exercised in real AutoCAD.

## Honest Verdict

- Local implementation and static/parser contracts: `PASS`
- Final GPT staged-patch code review: `NO_CODE_BLOCKER`; overall `NEEDS_EVIDENCE`
- GLM primary / Opus UX reviewers: `PROVIDER_UNAVAILABLE`; not PASS
- Local DB-backed suite: `NEEDS_CI_DB`
- Production deployment and live user journey: `NEEDS_LIVE_EVIDENCE`
- Real AutoCAD compatibility: `NEEDS_AUTOCAD_EVIDENCE`
- Engineer/construction suitability: `NOT_CLAIMED`

### Production RCA repair: CD `30847991737`

The next deployment must prove this repair from fresh production exports. The
previous CD produced real downloaded artifacts, so the faults were diagnosed
from the files and screenshot rather than inferred from a green CI summary.

- `post-deploy-live-file-open` found two cross-floor sanitary risers rendered
  in the `FLR-PLAN-DXF` modelspace. Their vertical coordinates expanded the
  floor-plan extent beyond its `Layout1` viewport even though the individual
  CAD layers and entities parsed correctly. Route direction and floor span are
  now preserved from persisted payloads. Vertical risers are excluded from the
  2D floor plan and rendered only in a source-traceable `SAN-RISER` auxiliary
  sheet. Horizontal sanitary routes remain editable `S-PIPE`/`S-VENT` plan
  geometry.
- `post-deploy-live-visual` inspected the midpoint of a persisted opening.
  A door/window midpoint is intentionally a white opening gap, not the brown
  door leaf or teal window line. Canvas now exposes its actual model scale and
  plan offset. The visual oracle derives the same door-leaf/window-line anchor
  as the renderer and retains the `>= 0.60` pixel-hit threshold. Generic wall
  openings remain excluded because they have no coloured symbol to inspect.
- A focused source-payload test proves the route metadata is retained; a DXF
  test proves vertical risers appear only on `SAN-RISER` with full XDATA and do
  not expand the floor-plan viewport. A Canvas unit test locks the renderer
  coordinate metadata used by the deployed visual oracle.

Status before the next CD:

- Targeted backend generator/export tests: `LOCAL_PASS`
- Frontend type/lint/unit checks: `LOCAL_PASS`
- Final CI/CD, evidence download, Cloud Run traffic/revision, UI preview, and
  AutoCAD open-edit-save-reopen evidence: `NEEDS_EVIDENCE`
- No local or CI-only result is treated as a production PASS.
