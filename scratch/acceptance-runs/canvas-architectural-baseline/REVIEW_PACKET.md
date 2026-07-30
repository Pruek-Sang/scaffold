# Canvas Architectural Baseline Review Packet

## Task Identity

- Task: Source-driven Canvas and `FLR-PLAN-DXF` architectural baseline
- Phase: Phase 27 focused Canvas/CAD continuation
- Worker: Codex / Artesia
- Timestamp: 2026-07-27 Asia/Bangkok
- Target subsystem: Brief materialization, Canvas 2D, DXF export, live acceptance
- Branch: `codex/canvas-architectural-baseline`
- Base: `origin/main@b03aff1f4171d3af21619890003942202e8f94d5`
- Worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
- Isolation: `D:\Linux_Work\SCAFFOLD_phase27g` was inspected but not modified because it contains unrelated uncommitted Phase 27G work.

## Authority References

- `AGENTS.md`
- `src/docs/governance/constitution.md`
- `src/docs/governance/skill.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/phases/27-document-quality-contract-refactor/27-SPEC.md`
- `.planning/phases/27-document-quality-contract-refactor/27-CONTEXT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-PLAN.md`
- `.planning/phases/27-document-quality-contract-refactor/27-DOCUMENT-OUTPUT-CONTRACT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-HANDOFF.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/SECOND_BRAIN_AGENT_OS.md`
- `src/docs/DEEPSEEK_ROLE_CONTRACT.md`
- `src/docs/OBSIDIAN_OPENCODE_SECOND_BRAIN.md`
- `src/docs/REPO_INTEGRATION_PLAN.md`
- `C:\Users\Welcome\.codex\skills\aether-scaffold\SKILL.md`
- `C:\Users\Welcome\.agents\skills\scaffold-cad-quality-gate\SKILL.md`
- User-provided Thai residential floor-plan and construction-sheet references

`src/docs/governance/REPO_FOCUS.md` was requested by the frontend skill but does not exist in this checkout. No substitute authority was invented.

## Acceptance Contract

1. `R1` `MUST`: Brief values determine floor count, room program, room names/types, and one of multiple deterministic layout variants.
2. `R2` `MUST`: Canvas renders persisted room, wall, and opening geometry from the backend without repacking it in the frontend.
3. `R3` `MUST`: Canvas has stable fit behavior and source-driven residential visual details; resizing must not create cumulative zoom/position drift.
4. `R4` `MUST`: `FLR-PLAN-DXF` consumes the same positioned geometry, remains editable, uses millimeters and canonical layers, and preserves lineage/XDATA/manifest proof.
5. `R5` `MUST`: Reference images are visual guidance only. Product quantities, dimensions, rooms, and openings must not be copied or mocked from them.
6. `R6` `MUST`: Focused backend, frontend, parser, lint, build, and CAD audit verification must pass without weakening tests.
7. `R7` `MUST_POST_DEPLOY`: A new live project must complete the real Brief -> design run -> Canvas -> Documents -> Generate -> Preview -> Download path; the deployed DXF must parse with `ezdxf` and pass the live CAD oracle.
8. `R8` `MUST_MANUAL`: The exported DXF must be opened in real AutoCAD before claiming AutoCAD compatibility. `ezdxf` proof is necessary but not equivalent to AutoCAD proof.
9. `R9` `MUST`: Unrelated dirty Phase 27G work and historical worktrees must not be modified, moved, reset, or merged into this change.
10. `R10` `NON_GOAL`: This slice does not claim construction-grade drawings, clash detection, engineer sign-off, roof/elevation/section completion, or measured 80% similarity.

## Changed Files

| Path | Change type | Owner scope | Reason |
|---|---|---|---|
| `src/backend/app/services/calculators/room_program.py` | add | Backend calculation | Convert Brief counts to a typed residential room program. |
| `src/backend/app/services/calculators/opening_layout.py` | add | Backend calculation | Derive preliminary hosted door/window openings with source rules. |
| `src/backend/app/services/calculators/layout_engine.py` | modify | Backend calculation | Use shared wall centrelines and deterministic left/right wet-core variants. |
| `src/backend/app/services/brief_materialization.py` | modify | Backend service | Persist Brief-derived rooms, walls, openings, geometry lineage, and variant. |
| `src/backend/app/api/canvas.py` | modify | Backend API | Return persisted architectural geometry and lineage to Canvas. |
| `src/backend/app/schemas/canvas.py` | modify | Backend schema | Type wall/opening/lineage DTOs. |
| `src/backend/app/services/exports.py` | modify | Export service | Feed persisted composition to DXF and expose source metadata. |
| `src/backend/app/services/generators/dxf_generator.py` | modify | CAD export | Render source geometry, hosted openings, editable room details, dimensions, title block, XDATA, and manifest. |
| `src/frontend/src/components/Canvas2D/*` | add/modify | Frontend Canvas | Stable white-sheet viewport, wall/opening geometry, room-specific details, accessible room list, fit metrics. |
| `src/frontend/src/services/scaffoldApi.ts` | modify | Frontend API | Type new Canvas geometry fields. |
| `src/frontend/src/styles.css` | modify | Frontend layout | Keep Canvas primary on narrow viewports. |
| `src/backend/tests/**` | add/modify | Backend tests | Prove Brief variation, geometry persistence, DXF structure, lineage, and no invented openings. |
| `src/frontend/src/components/Canvas2D/*.test.*` | add/modify | Frontend tests | Prove stable viewport and source-driven visual details. |
| `src/frontend/e2e/live-integration.spec.ts` | modify | Live E2E | Bind Canvas and exact downloaded DXF to the pure UI journey. |
| `src/frontend/e2e/live-visual.spec.ts` | modify | Live visual | Assert stable framing and architectural-detail metrics on deployed Canvas. |
| `scratch/cad_quality_current_state_audit.py` | modify | Audit | Generate the probe from production room/layout/opening functions instead of fake geometry. |
| `scratch/test_dxf_one_house_contract.py` | modify | Audit test | Align the focused gate with the canonical `A-ROOM` layer and reject legacy `A-ROOM-AREA` entities. |
| `scratch/cad-quality-current-state/**` | regenerate | Evidence | Store parseable probe DXFs, ZIP, hashes, audit verdicts, and rendered PNGs. |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `R1` | `MUST` | `room_program.py`, `brief_materialization.py`, `layout_engine.py` | Focused backend suite; explicit left/right variant and one/two-floor cases | `PASS` | none |
| `R2` | `MUST` | Canvas API/schema and `CanvasViewport.tsx` | Backend geometry payload tests plus frontend component tests | `PASS` | none |
| `R3` | `MUST` | `canvasViewportMath`, `CanvasViewport.tsx`, visual E2E assertions | 107 frontend tests, rendered probe images, lint, type-check, build | `PASS` | Deployed browser proof is tracked by `R7`. |
| `R4` | `MUST` | `dxf_generator.py`, regenerated DXF/ZIP/manifest | `ezdxf` focused tests, one-house gate, CAD audit, SHA-256 artifact summary, one `Layout1` viewport per floor at `1:50` | `PASS` | Real AutoCAD is tracked by `R8`. |
| `R5` | `MUST` | Source refs/status in room/opening/DXF models | Tests assert no opening is invented when source is absent; audit uses production functions | `PASS` | Reference similarity is not a quantity source. |
| `R6` | `MUST` | Test and build logs in Verification Log | Focused backend 107/107; frontend 107/107; live contract 59/59; DXF one-house 6/6; Ruff/mypy/lint/type-check/build/audit pass | `PASS` | DB-backed suites cannot start on this machine because PostgreSQL is unavailable. |
| `R7` | `MUST_POST_DEPLOY` | `.github/workflows/ci-cd.yml`, live E2E and file-open tests | Pending branch push, merge, deploy, artifact download, and final live gate | `NEEDS_EVIDENCE` | Must run on the deployed revision with a newly created project. |
| `R8` | `MUST_MANUAL` | Generated `probe-flr-plan-dxf.zip` | Pending user/engineer AutoCAD open and inspection | `NEEDS_EVIDENCE` | No AutoCAD verdict exists yet. |
| `R9` | `MUST` | Worktree isolation | Dirty Phase 27G worktree status inspected; this branch changes only its own worktree | `PASS` | none |
| `R10` | `NON_GOAL` | Source status and audit wording | Outputs are marked `preliminary` or `derived_preliminary` | `NOT_APPLICABLE` | Construction-grade completion is intentionally not claimed. |

## Verification Log

| Command | CWD | Exit | Summary |
|---|---|---:|---|
| `py -3 -m pytest tests/test_generators.py tests/unit/test_export_geometry_payload.py tests/test_canvas_schema.py tests/test_geometry_selection.py tests/test_opening_layout.py tests/test_room_program.py tests/test_layout_engine.py -q` | `src/backend` | `0` | 107 passed; only upstream `ezdxf` deprecation warnings. |
| `npm test -- --run` | `src/frontend` | `0` | 17 files, 107 tests passed. |
| `npm run lint` | `src/frontend` | `0` | PASS. |
| `npm run type-check` | `src/frontend` | `0` | TypeScript strict check PASS. |
| `npm run build` | `src/frontend` | `0` | Production build PASS. |
| `py -3 -m ruff check <changed backend files>` | repo root | `0` | Changed Python files PASS. |
| `py -3 -m mypy app/api/canvas.py app/schemas/canvas.py app/services/brief_materialization.py app/services/calculators/opening_layout.py app/services/exports.py app/services/geometry_selection.py` | `src/backend` | `0` | Six changed production modules pass mypy. |
| `py -3 -m pytest src/backend/tests/golden/test_live_acceptance_test_contracts.py -q` | repo root | `0` | 59 live-test contract and anti-bypass checks passed, including execution of the exact embedded DXF ZIP validator against the tracked probe archive. |
| `py -3 -m pytest scratch/test_dxf_one_house_contract.py -q` | repo root | `0` | 6 mode, lineage, canonical-layer, no-invented-opening, and paperspace viewport contracts passed. |
| `py -3 -m ruff check scratch/test_dxf_one_house_contract.py` | repo root | `0` | Focused DXF contract lint PASS. |
| `py -3 scratch/cad_quality_current_state_audit.py` | repo root | `0` | Audit completed and produced honest PASS/gap matrix. |
| `py -3 scratch/save_cad_probe_artifacts.py` | repo root | `0` | Regenerated DXF/ZIP/manifest and rendered evidence. |
| `git diff --check` | repo root | `0` | No whitespace errors; line-ending warnings only. |
| `py -3 -m pytest tests/generators/test_drawing_convention.py tests/generators/test_batch_a_cad_foundation.py tests/generators/test_batch_b_source_dims.py -q` | `src/backend` | `1` | 12 tests passed; 13 DB-backed cases could not start because local PostgreSQL refused connection. |
| `py -3 -m pytest tests/generators/test_batch_c_cross_artifact.py tests/generators/test_batch_d_boq_formulas.py tests/generators/test_wave_d_dim_traceability.py -q` | `src/backend` | `1` | 27 DB-backed cases could not start for the same local PostgreSQL connection failure. |

The DB connection failures are environment blockers, not product PASS and not assertion failures. CI must run them with its configured database.

## Visual And Runtime Evidence

- `scratch/cad-quality-current-state/artifacts/floor-1-modelspace-dark.png`
- `scratch/cad-quality-current-state/artifacts/floor-2-modelspace-dark.png`
- `scratch/cad-quality-current-state/artifacts/floor-1-layout1-dark.png`
- `scratch/cad-quality-current-state/artifacts/floor-2-layout1-dark.png`
- `scratch/cad-quality-current-state/artifacts/dxf/floor-1.dxf`
- `scratch/cad-quality-current-state/artifacts/dxf/floor-2.dxf`
- `scratch/cad-quality-current-state/artifacts/probe-flr-plan-dxf.zip`
- `scratch/cad-quality-current-state/artifacts/probe-summary.json`
- Floor 1 DXF: 170849 bytes, SHA-256 `ed9d5950cb4c31e18f3b673fb163ad2d1507a35f70cd8e8b9ac549b019641742`
- Floor 2 DXF: 136855 bytes, SHA-256 `34d6f6cbe1d82020fc0b8562004e745bffe5e82cafa35866731097f848f18448`
- ZIP: 34031 bytes, SHA-256 `f20e2ee5207cf49bed938a9f5bc2285f0a296d2e6a7f95d6d3aa0adc2e55c7cb`
- Manifest SHA-256: `faf7d8a4b1566d0f906c704c9be61a6db9ddb808f7c6ab7cf84eccd82c885e56`
- Probe metadata: 48 architectural detail entities; source status `derived_preliminary`.
- Each floor has one `Layout1` viewport, model/paper ratio `50.0`, a populated title block, contiguous floor number, and matching parser re-hash.
- Model-space and paperspace PNGs were rendered from the exact extracted DXFs for visual sanity inspection. They show room walls, hosted doors/windows, room-specific fixtures/furniture, grids, north arrow, scale bar, and title block. The renderer does not substitute for AutoCAD plot verification.
- Live file-open workflow installs `ezdxf` and parses every deployed floor DXF.
- Live pure-UI journey creates a real project, submits a real Brief, runs design from UI, opens Canvas/Documents, generates exports, previews, downloads the exact card export, parses artifacts, and cleans up the test project.

## Known Risks

- AutoCAD-specific display, proxy-object, plot-style, and command behavior is not proven by `ezdxf`.
- The generated paperspace viewport and title block are parser-proven, but plot appearance and CTB/STB behavior remain unverified outside real AutoCAD.
- Residential symbols are deliberately derived presentation geometry with `quantity_source=false`; BOQ/calculation code must not count them.
- Very small rooms can still have dense labels/symbols. Width-aware labels reduce clipping but do not replace drafting review.
- Existing projects persist old room geometry. Acceptance must use a newly created project or explicitly regenerate its design data.
- Full local integration coverage is blocked until PostgreSQL is available.

## Unverified Items

- Deployed Cloud Run revision and traffic for this branch.
- Live Canvas framing and detail metrics after deployment.
- Live DXF export from a newly created Brief project.
- Downloaded live DXF `ezdxf`/CAD oracle evidence and artifact hashes.
- Real AutoCAD open, layer inspection, edit, save, and plot behavior.
- Engineer validation of construction suitability.
