# Phase 27G Canvas, MEP, And DXF Consolidation Review Packet

## Task Identity

- Task: Complete the source-driven Canvas architectural baseline, preserve the pending Phase 27G MEP work, and prove the paired `FLR-PLAN-PDF` / `FLR-PLAN-DXF` contract.
- Phase: Phase 27G focused continuation of Phase 27.
- Branch: `codex/canvas-architectural-baseline`.
- Base: `origin/main@b03aff1f4171d3af21619890003942202e8f94d5`.
- Worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`.
- Date: 2026-07-31 Asia/Bangkok.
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
| R4 | `FLR-PLAN-DXF` consumes the same positioned geometry, uses millimetres/canonical layers, and preserves editable entities, lineage, per-floor scale, DIMSTYLE, and source maps. | `LOCAL_PASS`; AutoCAD pending |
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
- Floor Plan PDF selects a scale from source bounds and publishes the same scale and source dimensions used by the DXF contract.
- Electrical calculation uses sourced service breaker ratings and records `elec_panel_main_breaker@SCAFFOLD_CALCULATION_ENGINE_SPEC-3.4`.
- Electrical and sanitary ledgers/models preserve breaker, wire, conduit, phase, load, voltage-drop, fixtures, route vertices, pump basis, and discipline source status.
- The pure-UI E2E journey clicks `Generate all`, opens each card's `Preview`, downloads from the modal, and proves preview/download hashes match the same UI-facing export ID.
- Its DXF oracle compares absolute Canvas coordinates to `A-ROOM`, `A-WALL`, `A-DOOR`, and `A-WIND` source geometry within 2 mm. A synthetic 100 mm whole-sheet translation must be rejected, so origin normalization cannot hide a shifted drawing.

## Local Verification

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

The first independent strict reviews returned `FAIL` and identified:

- missing `1:75` DIMSTYLE,
- sheet code drift from `A1-01`,
- stale audit/evidence wording,
- layout variant not exposed through the real Brief contract,
- no exact Canvas-to-DXF coordinate comparison,
- weak source trace for the service main breaker,
- and absent deployed/AutoCAD proof.

The implementation now addresses those code-level items, including the later reviewer finding that a normalized room-only oracle could hide whole-sheet translation and did not prove UI export binding. The strengthened oracle covers absolute rooms, unique walls, and opening spans inside the pure-UI Generate/Preview/Download journey. Deployed and AutoCAD proof remain open by design. External GLM/Claude/GPT wrapper runs were unavailable because of provider/model/OAuth/Windows launcher failures, so no formal external reviewer PASS is claimed.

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

## Live Evidence Required Before PASS

1. Push and merge the reviewed commit to `main`.
2. CI runs DB-backed suites with its PostgreSQL service.
3. CD deploys backend/frontend revisions and Cloud Run traffic points to those revisions.
4. `post-deploy-live-file-open`, `post-deploy-live-e2e`, `post-deploy-live-visual`, and the final anti-forgery gate all run their test bodies without skip/bypass.
5. The live E2E creates a fresh project, proves `wet_core_left`, compares absolute Canvas room/wall/opening geometry with the DXF from the same UI export ID, rejects a 100 mm translation, opens Preview, downloads and parses the same bytes, uploads evidence, and deletes only that test project.
6. The downloaded DXF is manually opened and exercised in real AutoCAD.

## Honest Verdict

- Local implementation and static/parser contracts: `PASS`
- Local DB-backed suite: `NEEDS_CI_DB`
- Production deployment and live user journey: `NEEDS_LIVE_EVIDENCE`
- Real AutoCAD compatibility: `NEEDS_AUTOCAD_EVIDENCE`
- Engineer/construction suitability: `NOT_CLAIMED`
