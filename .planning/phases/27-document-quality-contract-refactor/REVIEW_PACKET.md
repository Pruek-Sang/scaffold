# Phase 27G Review Packet: Engineer-Ready MEP And Objective Live Raster Proof

## Task Identity

- Phase: `27G` within Phase 27 Document Quality Contract Refactor
- Worker: Codex / Artesia
- Date: 2026-07-14
- Branch: `codex/phase27g-engineer-ready-mep`
- Target: source-driven `PIPE-LAYOUT`, `SLD`, and `LOAD-SCHEDULE`, plus post-deploy objective raster evidence
- Worktree: isolated worktree `D:\Linux_Work\SCAFFOLD_phase27g`; the user's original dirty worktree was not modified

## Authority References

- `AGENTS.md`
- `.planning/phases/27-document-quality-contract-refactor/27-SPEC.md`
- `.planning/phases/27-document-quality-contract-refactor/27-CONTEXT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-PLAN.md`
- `.planning/phases/27-document-quality-contract-refactor/27-DOCUMENT-OUTPUT-CONTRACT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-REFERENCE-MATRIX.md`
- `.planning/phases/27-document-quality-contract-refactor/27-HANDOFF.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `scratch/obsidian_report_snapshot/Report  ความถูกต้อง.md`
- `C:\Users\Welcome\.config\opencode\skills\cipher-assistant\SKILL.md`
- `C:\Users\Welcome\.config\opencode\skills\ecc-coding-core\SKILL.md`
- `C:\Users\Welcome\.config\opencode\skills\deepseek-tui-integration\SKILL.md`

## Acceptance Contract

- `R1 MUST` Brief/runtime/profile inputs produce a frozen MEP design basis; generators must not copy numeric values from reference images.
- `R2 MUST` Sanitary output uses a traceable route model with fixtures, rooms, supply, drain/soil, vent, stack, diameter, slope, cleanout, and source status; multiple bathroom/floor inputs must alter the result.
- `R3 MUST` SLD uses a topology model and renders every actual circuit with utility, meter, main protection, panel, branches, grounding, labels, legend, and pagination without dropping circuits.
- `R4 MUST` Load Schedule contains every calculated circuit, selects 1-phase or 3-phase layout from source data, preserves A/B/C allocation, and exposes checkable workbook formulas and supporting calculation sheets.
- `R5 MUST` MEP rows and export metadata preserve project/spec/design-run lineage, source status, design-basis hash, source-model hash, and engineer-signoff status. Schema changes must be additive and preserve existing standard-profile keys.
- `R6 MUST` PDF acceptance uses objective rendered-byte evidence: PyMuPDF raster, page/drawing coverage, contrast, quadrant use, vector density, color systems, clipping, label-collision proxy, and model completeness. Blank PDFs with valid lineage must fail.
- `R7 MUST` Post-deploy evidence includes the exact deployed SLD and PIPE-LAYOUT bytes, oracle JSON, and PNG proof. Missing PyMuPDF/numpy or missing/forged PNG evidence must fail closed.
- `R8 MUST` Focused generator, migration, raster, golden-contract, lint, syntax, and regression suites pass without weakening existing tests.
- `R9 MUST` GitHub Actions CD and post-deploy live file-open jobs pass on `main`; new render tests must be observed in logs with zero skips and evidence artifacts must pass governance validation.
- `R10 MUST` No mock, placeholder, 200-only, file-size-only, parser-only, or skipped live requirement may produce PASS.
- `NG1 NON_GOAL` Construction-grade clash detection or engineer certification. Outputs remain preliminary engineer handoff and require signoff.

## Changed Files

| Area | Files | Reason |
|---|---|---|
| Runtime/source | `runtime_house_spec.py`, `runtime_spec.py`, `mep_design_basis.py`, `orchestrator.py`, `mep_geometry_enrichment.py` | Preserve Brief/profile inputs and calculate source-driven MEP values. |
| Persistence | `discipline.py`, `mep_materializer.py`, migrations `023`/`024`, standard-profile seed, `design_runs.py` | Persist traceable circuits, loads, fixtures, routes, frozen design basis, and diameter-specific sanitary slope policy. |
| Ledger/manifest | `house_source_ledger.py`, `generators/base.py`, `exports.py` | Give all three documents the same run-scoped source and hashes. |
| Models/renderers | `electrical_models.py`, `sanitary_route_model.py`, `sld_generator.py`, `pipe_layout_generator.py`, `schedule_generator.py` | Separate calculation/model/rendering, support variable circuit/fixture counts and page layouts. |
| Live proof | `scratch/post_test_oracles/__init__.py`, `scratch/test_live_file_open_artifacts.py`, governance assertion, workflow | Render deployed bytes and fail closed on weak or missing evidence. |
| Tests | Phase 27G unit/migration tests, generator tests, golden guards, format validators, Wave 0 contract test | Positive, negative, cross-document, formula, pagination, and anti-forgery coverage. |

## Evidence Matrix

| Req | Code evidence | Test/runtime evidence | Status | Remaining gap |
|---|---|---|---|---|
| R1 | Frozen design basis and profile-backed calculator inputs | Phase 27G basis hash/input-change tests | PASS_LOCAL | Confirm live export metadata hash after CD. |
| R2 | Sanitary ledger, floor-aware route graph, renderer, typed segment materializer | Multi-room/floor model tests; final-terminal and broken-backbone negative controls; real generated PDF raster oracle | PASS_LOCAL | Confirm deployed project route sources and preview bytes. |
| R3 | Electrical topology model and paginated SLD renderer | Large-panel pagination and real generated PDF raster oracle | PASS_LOCAL | Confirm all live calculated circuit ids appear after CD. |
| R4 | Panel schedule model and six-sheet XLSX renderer | Formula/structure/circuit completeness tests; generated workbook inspection | PASS_LOCAL | Confirm live workbook uses all deployed circuits. |
| R5 | Additive migrations, nested JSONB merge, geometry enrichment before atomic typed-row materialization, model/basis lineage, export metadata | Migration static contract; partial-riser regression; diameter-specific slope profile; Alembic head `024` | PASS_LOCAL | PostgreSQL upgrade and DB-backed service tests run in CI. |
| R6 | PyMuPDF/numpy render oracles and objective rubric | Positive SLD/Pipe PDFs pass; blank PDFs with valid lineage fail | PASS_LOCAL | Execute against deployed bytes. |
| R7 | Every rendered PNG page is bound to its oracle JSON and source PDF SHA-256; required workflow deps | Golden guards pass | PASS_LOCAL | Download and inspect live evidence artifact. |
| R8 | Focused and broad local suites | Current remediation selection `127 passed` before 13 DB-fixture setup errors; Ruff, mypy, py_compile, and diff check PASS | PASS_LOCAL | DB-backed tests did not execute locally because PostgreSQL/Docker were unavailable; CI PostgreSQL is mandatory. |
| R9 | Workflow wiring and live test names | PR/main CI reached green, but CD run `29278898593` failed its pre-deploy backend suite with four regressions; no deploy or live job ran. The four root causes now have local remediation. | NEEDS_EVIDENCE | Push remediation, rerun CI, deploy, inspect jobs/logs/artifacts. |
| R10 | Golden anti-bypass guards and no-skip live workflow | Golden suite passes locally | PASS_LOCAL | Observe live `Skipped: 0`. |

## Verification Log

| Command | CWD | Exit | Result |
|---|---|---:|---|
| Phase 27G focused contract | worktree root | 0 | `20 passed`; includes floor-aware final-terminal connectivity, both persisted plumbing-segment and pipe-route ledger round trips, raster negative controls, and independent broken sewer/vent/supply backbone controls. |
| Current CD-remediation selection: calculator + route model + Phase 27G + migration + Wave 0 + golden + design-run API | `src/backend` | nonzero setup | `127 passed`, `13 errors`; every error was a local PostgreSQL connection refusal in the session fixture before the affected test body. This is not a DB PASS and must be rerun in CI. |
| `py -3 -m ruff check` over every changed Python file | worktree root | 0 | All checks passed. |
| `git diff --check` | worktree root | 0 | No whitespace errors. |
| Pre-remediation `py -3 -m alembic -c alembic.ini heads` | `src/database/migrations` | 0 | Historical baseline was `023_mep_engineer_handoff (head)` before migration 024 was added. |
| PR CI run `29276129738` | GitHub-hosted PostgreSQL | nonzero | Migration upgrade/rollback/idempotent re-upgrade, build verification, and live regression passed. Backend/semantic gates correctly failed on missing `PyMuPDF`, mypy findings, and lost vertical-riser metadata. No PASS claimed. |
| PR CI run `29278057996` | GitHub-hosted PostgreSQL | 0 | Branch CI passed before merge. |
| Main CI run `29278492466` | GitHub-hosted PostgreSQL | 0 | Main integration CI passed after PR 66 merge. |
| CD run `29278898593` | GitHub-hosted PostgreSQL | 1 | Pre-deploy backend suite failed `4`; deploy and all live jobs did not run. No live PASS claimed. |
| RCA targeted pytest | `src/backend` | 0 | `26 passed`; covers migration 024, profile slope resolver, invalid electrical input, and failed-run persistence. |
| Direct service behavior | `src/backend` | 0 | `5 passed`; executes sanitary route and ledger assertions without the unavailable local PostgreSQL fixture. |
| `py -3 -m ruff check ...` | `src/backend` | 0 | All changed application and test files passed. |
| `py -3 -m mypy app` | `src/backend` | 0 | `Success: no issues found in 175 source files`. |
| `py -3 -m alembic -c alembic.ini heads` | `src/database/migrations` | 0 | `024_sanitary_slope_profile (head)`. |
| Current live-remediation generator and Phase 27G suites | worktree root | 0 | `67 passed`; covers VD-driven conductor upsizing, generated workbook units, exact fixture type extraction, source-driven raster/vector/cross-document controls, and preserves user-provided conductors as an explicit FAIL when VD is excessive. |
| Excel formula oracle unit tests | `src/frontend` | 0 | `13 passed`; valid direct/cross-sheet A1 references and generated formulas pass, while malformed, external-workbook, unparseable function arguments, and non-formula inputs fail. |
| Frontend type check and live Playwright discovery | `src/frontend` | 0 | TypeScript passes; all `18` deployed live E2E tests are discovered. This is not a deployed PASS. |
| Broad calculator/generator/Phase 27G/golden regression | worktree root | 0 | `482 passed`; includes calculator parity, document generators, Phase 27G positive/negative controls, and live anti-bypass contract guards. |
| Full frontend Vitest suite | `src/frontend` | 0 | `78 passed` across `11` files with coverage enabled. |
| Focused mypy and Python compile | worktree root | 0 | `19` changed/dependent backend source files type-check with no issues; all changed Python files compile. |

## Visual And Runtime Evidence

- Local positive controls generate SLD and PIPE-LAYOUT bytes from the real calculator, geometry enrichment, house ledger, manifest, and production metadata envelope before invoking the same raster oracles used live.
- Local negative controls attach valid lineage/model metadata to blank PDFs; both render oracles return FAIL and objective score below 80.
- Local generated Load Schedule contains `LOAD-SCHEDULE`, `_metadata`, `PER-ROOM-LOAD`, `DEMAND-CALC`, `VD-DETAIL`, and `COMPLIANCE`, with 22 actual circuit ids in the large-house scenario.
- Live PNG/JSON evidence is intentionally not claimed yet. Every rendered page must be listed in the oracle JSON with contiguous page index, source PDF SHA-256, PNG SHA-256, and exact byte size; the governance gate recomputes all bindings.

## Review Cycles

### GPT Secondary Review Round 1: FAIL

The full staged diff review found eight issues: weak PNG/source binding, first-page-only SLD raster checks, missing typed-row lineage/signoff, materialization before geometry enrichment, profile merge precedence, duplicate 3-phase headers, pagination-sensitive SLD count extraction, and partial-riser coverage/source-status risk.

Remediation applied before round 2:

- Render and bind every SLD/PIPE page; governance recomputes PNG hash/size and validates the source PDF hash.
- Evaluate every SLD page with diagram/schedule-specific contrast plus common coverage, density, quadrant, and collision checks.
- Enrich the immutable calculation snapshot from run/spec-scoped geometry before CalcResult and typed-row persistence.
- Materialize typed MEP rows inside a savepoint with design-basis hash, source-model hash, and pending engineer-signoff lineage.
- Preserve existing standard-profile MEP keys over migration defaults.
- Use unique odd/even 3-phase headers.
- Make model circuit IDs the pagination-safe cross-document identity contract; PDF text count remains diagnostic.
- Add a partial-riser-zone regression and conservative aggregate source-status handling.

### Persistence Review: PASS

GPT verified additive migration behavior, profile-rule preservation, run-scoped geometry precedence, atomic materialization, and rollback at source level. DB execution remained pending for CI PostgreSQL.

### Generator Review Round 8: FAIL

GPT found that the sanitary validator stopped at local stack/riser nodes and did not prove cross-floor continuity to the final sewer, roof vent, or water-main terminal.

Remediation applied:

- Route vertices now include floor identity.
- Inter-floor segments persist explicit start/end floor spans.
- Local stacks and risers are traversal nodes only; final terminals are sewer/septic, roof vent, and main water supply.
- Negative controls remove stack-out, vent riser, and supply riser independently and require failure.

### Generator Review Round 9: PASS

GPT inspected the current code and tests and returned PASS with no source/local blockers. It explicitly retained CI PostgreSQL and post-deploy preview/download/oracle evidence as required next evidence.

### CI Remediation Review: FAIL Then PASS

The first remediation review rejected the source because a top-level null floor span could mask preserved DB properties and because only the `plumbing_segments` ledger path had a round-trip test. Revision 2 treats null/empty spans as missing, preserves `fixture_id` and riser metadata for both geometry paths, and tests `pipe_routes` with ordered route vertices plus a null-envelope negative control. GPT returned source/local PASS while retaining CI and live proof as pending.

### CD 29278898593 Remediation Review: NEEDS_EVIDENCE

GPT reviewed the complete supplied remediation diff and migration 024 source. It found no source-code blocker in the electrical fail-closed validation, frozen-profile sanitary slope resolver, migration merge/downgrade logic, design-run rollback mock sequence, or honest `user_provided` status. The verdict remains `NEEDS_EVIDENCE`, not PASS, until GitHub-hosted PostgreSQL executes migration and DB-backed tests and post-deploy jobs verify the exact live SLD, PIPE-LAYOUT, and Load Schedule artifacts with zero skipped requirements.

### GLM Primary Review Availability

GLM review could not run: the configured model request returned provider errors (`400` for the unavailable model alias and `429` for insufficient provider resources). This is recorded as reviewer unavailable, not PASS. GPT review and automated gates do not erase this limitation.

### CD 29451205557 Live RCA And Remediation Review

The deployment itself promoted successfully, but live acceptance remained red: file-open reported `10 failed, 38 passed, 1 error`, E2E reported `2 failed, 16 passed, 0 skipped`, and the visual tests passed `6/6` before evidence upload failed because the GitHub artifact quota was full. No live PASS was claimed.

RCA found two source-lineage defects below the document renderers:

- Brief materialization stored a `BriefMappingRun` UUID in geometry `design_run_id`; export loading therefore found neither current-run geometry nor spec-level fallback geometry.
- Abbreviated child tables (`roof_plane_boundary_vertices`, `route_vertices`) were passed through the full-lineage loader and raised before later structural sources could load.

Remediation also makes workbook `metadata` public-but-hidden, fixes `1PH-230V` phase parsing, drives `PIPE-LAYOUT` and `FIXTURE-SCHEDULE` from the same validated `SanitaryRouteModel`, requires unique fixture identity and physical-instance quantity semantics, and tightens live fixture-ID reconciliation. Migration `025_brief_geometry_lineage` backs up and nulls only geometry IDs that match `bim.brief_mapping_runs` and do not match `bim.design_runs`; downgrade restores exact UUIDs.

Local evidence after reviewer revisions:

- `123 passed` across Phase 27G unit, migration-contract, golden live-contract, and generator tests.
- Ruff, Python compile, and `git diff --check` pass.
- GPT revision 1 and 2 rejected fixture text/identity/quantity gaps. Revision 3 found no remaining code blocker and returned `NEEDS_EVIDENCE` pending PostgreSQL and post-deploy proof.
- GLM remained unavailable with HTTP `400` for the configured model alias; this is not recorded as PASS.
- Historical SCAFFOLD artifacts from run `29161783322` were archived outside the repository before deletion from GitHub, freeing quota for fresh live evidence.

### CD 29456618857 Post-Deploy RCA

Deployment and migration 025 completed, but the final live gate remained red; no PASS is claimed. The deployed live-file-open job reached `45 passed` before three domain assertions and teardown failed. The live E2E job failed two journeys on the same valid cross-sheet Excel formula, while the visual test body passed before evidence upload hit GitHub's artifact quota.

Direct production replay isolated the remaining defects:

- Electrical circuits were sized for ampacity before geometry supplied route length, so a 32.5 m branch remained 4 mm² and exceeded the 3% branch VD limit. Source-driven sizing now selects the smallest standard conductor satisfying both ampacity and calculated VD, then recomputes ground and conduit data. Explicit user-provided wire is never silently upsized; it is retained and receives an honest PASS/FAIL VD result.
- `PER-ROOM-LOAD` used ASCII `mm2`; the workbook contract now emits `mm²` and explicit conduit units.
- The fixture-name oracle selected the adjacent `Fixture ID` column because it matched the word `fixture`. It now derives canonical fixture types from the already validated schedule rows; exact fixture-ID equality remains independently enforced.
- Playwright's formula regex rejected valid direct references such as `'PER-ROOM-LOAD'!G18`. The replacement grammar accepts only supported A1 references, arithmetic, and balanced function calls, rejects external workbook references and malformed input, and has positive/negative unit coverage.

The production replay also proved that this was not a missing-data workaround: the generated project contained 13 calculated circuits, 14,762.82 VA connected load, 13,322.82 VA demand load, exact SLD/Load Schedule circuit reconciliation, and nine exact PIPE/FIXTURE schedule fixture IDs. Those observations are RCA evidence only; the fixes still require merged CI, CD, and fresh post-deploy proof.

### CD 29456618857 Reviewer Follow-Up

GPT rejected the first local remediation because wire ownership was inferred from the whole circuit instead of the `wire_mm2` field, lighting continuity was case-sensitive, the Playwright formula grammar accepted arbitrary function names, and the workbook unit test did not bind the unit to the exact header cell. No PASS was claimed.

The revision now uses explicit `wire_source_status` field provenance and one shared route-wire resolver in both direct calculation and geometry enrichment. An engineer-provided standard conductor is retained and receives honest ampacity/VD PASS or FAIL evidence; a derived conductor is selected from the standard table to satisfy ampacity and VD. Lighting normalization is case-insensitive, formula functions are allowlisted to the generated `SUM` and `COUNTA` set, and exact `PER-ROOM-LOAD!K3/L3` unit headers are asserted.

Current local evidence after the reviewer revision:

- `34 passed` Phase 27G focused model/source/oracle tests.
- `36 passed` generator and real workbook parser tests.
- `485 passed` across calculators, generators, Phase 27G, and golden live-contract guards.
- `80 passed` frontend unit/contract tests, including 15 formula grammar cases.
- Ruff, mypy, TypeScript type-check, and `git diff --check` pass.
- Live production proof remains pending; local green is not recorded as delivery PASS.

GPT source-packet review then returned FAIL on two valid provenance/minimum-size findings and one transport-encoding false positive. The source file and parsed workbook contain the exact Unicode `mm²`; PowerShell converted the review packet display to `mm?`. The valid findings were remediated: derived sizing now recomputes from the standard table instead of treating a stale derived size as a lower bound, and route provenance is recorded separately without overwriting a user-provided circuit status. A stale 16 mm²-to-6 mm² regression and route/wire provenance assertions were added. Reviewer re-verification and live proof remain required.

GPT source-packet review round 2 remained FAIL on three provenance/compliance edges. The revision now obtains the reported VD limit from the same `calculate_voltage_drop` result, preserves legacy conductors with missing field provenance as `wire_source_status=needs_data` instead of overwriting them, and keeps circuit, route, wire, and voltage-drop statuses separate even when an explicit wire has no route. Generic `source_ref.source_status` no longer masks the circuit-level source in the electrical document model. Reviewer re-verification and live proof remain required.

GPT source-packet review round 3 found that direct calculation still inferred wire ownership from field presence while geometry correctly failed closed. The direct path now consumes `wire_source_status` when supplied, treats a conductor with missing provenance as `needs_data`, preserves it, and emits `unverified_wire_provenance_preserved`. Direct engineer-wire tests now supply explicit field provenance, and a separate legacy direct regression proves preservation without upgrading ownership. Reviewer re-verification and live proof remain required.

GPT source-packet review round 4 found the same inference risk for direct `route_length_m` and noted that routed sizing could return the largest standard conductor even when it failed ampacity. Direct route provenance now defaults to `needs_data` unless explicitly supplied, and routed derived sizing raises when the standard table has no ampacity-compliant conductor. Tests cover both the unknown-route provenance and fail-closed overflow behavior. Reviewer re-verification and live proof remain required.

GPT source-packet review round 5 found the remaining symmetric case: all standard conductors could satisfy ampacity yet fail VD, and the selector returned the final failing candidate. Derived routed sizing now raises when no standard size satisfies branch voltage drop; only explicit or legacy-preserved conductors may remain in output with an honest FAIL status. A long-route regression proves fail-closed behavior. Reviewer re-verification and live proof remain required.

GPT source-packet review round 6 found that the direct calculator still passed a
stale derived conductor as the route resolver's lower bound. The direct path now
passes a requested conductor only for `user_provided` or legacy `needs_data`
provenance. A direct `calculate_house()` regression proves that an existing
derived 16 mm² conductor is recomputed to the smallest compliant 6 mm² standard
size for the supplied load and route.

GPT source-packet review round 7 returned `NEEDS_EVIDENCE` with no remaining
static source blocker. The fixture workbook oracle was then hardened once more
to ignore hidden and very-hidden sheets, with a hidden decoy fixture regression,
so metadata sheets cannot contaminate fixture type/identity reconciliation.

Final local verification for this remediation:

- `492 passed` across calculators, generators, Phase 27G source/model/oracle
  tests, and golden live-contract guards.
- `80 passed` frontend tests, including 15 positive/negative Excel formula
  grammar cases.
- TypeScript type-check, Ruff, mypy, and `git diff --check` pass.
- GPT final local verdict remains `NEEDS_EVIDENCE`, not PASS, until merged CD
  and deployed live file-open, visual, and E2E jobs prove the real artifacts.

## Known Risks

- Migration `023` is additive but touches four populated tables; CI PostgreSQL migration and DB-backed service tests are required before merge.
- Migration `024` changes only the canonical standard-profile JSONB. It preserves profile-specific slope keys over defaults and keeps a downgrade backup, but still requires PostgreSQL upgrade/downgrade proof in CI.
- Migration `025` is scoped to spec-linked geometry whose stored `design_run_id` resolves to a Brief mapping run but not a Design run. Its backup/restore path and all listed production columns still require PostgreSQL execution in CI before merge.
- A live project without run-scoped room geometry must remain `needs_data` or `derived_preliminary`; the gate must fail if required source completeness is absent rather than relabeling it verified.
- Objective thresholds are guards, not engineer certification. The outputs remain preliminary and require engineer review.
- The Phase 27G diff is broad. Reviewer focus should include deletion/retry behavior in `materialize_mep_results`, design-run transaction boundaries, run-scoped geometry fallback, and hash consistency.

## Unverified Items

- `R9` is unverified until the branch is pushed, merged to `main`, and the post-deploy live jobs are inspected.
- PostgreSQL upgrade/downgrade and DB-backed service tests were not available locally because the configured database endpoint refused the connection.
- No final PASS or delivery claim is permitted while these items remain unverified.

---

# Phase 27H Review Packet: Stable Canvas, Persisted Layout Variants, And Sanitary DXF Lineage

## Task Identity

- Phase: `27H` within Phase 27 Document Quality Contract Refactor
- Worker: Codex / Artesia
- Date: 2026-07-22
- Branch: `codex/canvas-stability-layout-variants`
- Target: Canvas viewport stability, two deterministic room-layout variants, and geometry-driven sanitary DXF routing
- Worktree: isolated clean worktree `D:\Linux_Work\SCAFFOLD_canvasfix`; existing dirty worktrees were not changed

## Authority References

- `AGENTS.md`
- `.planning/phases/27-document-quality-contract-refactor/27-SPEC.md`
- `.planning/phases/27-document-quality-contract-refactor/27-PLAN.md`
- `.planning/phases/27-document-quality-contract-refactor/27-DOCUMENT-OUTPUT-CONTRACT.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/outputs/21A_DXF_OUTPUT_CONTRACT.md`

## Acceptance Contract

- `C1 MUST` Canvas viewport width, height, scale, and position stabilize after first fit; opening the page must not trigger unbounded growth or drift.
- `C2 MUST` Fresh Brief materialization persists non-overlapping room boundaries and supports at least `wet_core_left` and `wet_core_right` deterministic arrangements.
- `C3 MUST` Canvas renders persisted room geometry for the selected spec/design run and exposes its variant/source lineage; request-time repacking is fallback evidence, not acceptance.
- `C4 MUST` Confirmed or engineer-authored room geometry is preserved as one ownership unit when a later Brief revision is materialized.
- `C5 MUST` Sanitary routing changes when persisted wet-room geometry changes and the canonical DXF contains route polylines and trace labels from the run-scoped route source.
- `C6 MUST` Engineer-authored `PipeRoute` takes precedence; calculated `PlumbingSegment` is allowed only as traceable `derived_preliminary` fallback.
- `C7 MUST` Live acceptance uses the deployed UI/API without mocks and proves viewport stability, no room overlap, persisted geometry, and real DXF parseability.
- `C8 NON_GOAL` Construction-grade MEP clash detection or automatic engineer certification.

## Changed Files

| Area | Files | Reason |
|---|---|---|
| Canvas runtime | `CanvasViewport.tsx`, `canvasViewportMath.ts`, `styles.css` | Break the ResizeObserver height feedback loop, clamp wheel transforms, and keep a stable top datum. |
| Layout source | `layout_engine.py`, `brief_materialization.py`, `canvas.py`, Canvas schemas/types | Persist and project two source-traceable, non-overlapping room arrangements. |
| Sanitary CAD | `exports.py`, generator base and DXF generator | Feed persisted route geometry into `S-PIPE`, `S-VENT`, and `S-TEXT` layers with lineage labels. |
| Gates | focused backend/frontend tests and deployed live E2E/visual contracts | Prevent parser-only, request-time-layout, or single-frame fake green. |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `C1` | `MUST` | stable viewport math, bounded CSS frame, live stability attachment | frontend 85 tests, lint, type-check, production build | `PASS` | deployed 3-second stability sample pending |
| `C2` | `MUST` | variant selector and real-width row packing | focused layout/generator/golden suite `181 passed` | `PASS` | DB-backed materialization pending CI PostgreSQL |
| `C3` | `MUST` | Canvas API projects `RoomBoundaryVertex` before fallback | live test body requires `persisted_geometry` and no overlap | `NEEDS_EVIDENCE` | deploy and execute live test |
| `C4` | `MUST` | geometry ownership guard plus DB integration test | test body added | `NEEDS_EVIDENCE` | local PostgreSQL/Docker unavailable; CI must execute it |
| `C5` | `MUST` | room-shift route-model test and DXF route mapping | route model hash/coordinates change; `ezdxf` parses required layers | `PASS` | deployed export proof pending |
| `C6` | `MUST` | `_map_dxf_composition` source precedence | focused export payload and DXF tests | `PASS` | live source metadata inspection pending |
| `C7` | `MUST` | live E2E/visual assertions and golden guard | 26 deployed tests discovered; not executed locally | `NEEDS_EVIDENCE` | CI, CD, live artifacts, and anti-forgery gate |

## Verification Log

| Command | CWD | Exit | Result |
|---|---|---:|---|
| `py -3 -m pytest ...test_layout_engine.py ...test_generators.py ...test_phase27g_mep_contract.py ...golden... -q` | worktree root | 0 | `181 passed`; includes real DXF parsing and route/layout source contracts. |
| `py -3 -m mypy src/backend/app --ignore-missing-imports` | worktree root | 0 | No issues in 175 backend source files. |
| `py -3 -m ruff check ...` | worktree root | 0 | Changed backend/test scope passes. |
| `npm test -- --run` | `src/frontend` | 0 | `85 passed` across 13 files. |
| `npm run lint && npm run type-check && npm run build` | `src/frontend` | 0 | Frontend lint, TypeScript, and Vite production build pass. |
| `npx playwright test e2e/live-integration.spec.ts e2e/live-visual.spec.ts --list` | `src/frontend` | 0 | 26 deployed tests discovered; this is not a live PASS. |
| DB-backed `test_brief_materialization.py` | worktree root | setup blocked | PostgreSQL `localhost:5432` refused and Docker engine was unavailable; no DB PASS claimed. |

## Visual And Runtime Evidence

- Live visual test records viewport width, height, scale, x, and y twice across three seconds and attaches `canvas-viewport-stability.json`.
- Live integration rejects overlapping room rectangles and any fresh Canvas floor whose source is not `persisted_geometry`.
- DXF verification opens generated bytes with `ezdxf` and requires `S-PIPE`, `S-VENT`, and route labels on `S-TEXT`.
- Current deployed page could not be accepted from the in-app browser because that browser had no authenticated session; CD live credentials remain the required proof path.

## Known Risks

- The layouts are preliminary rectangular adjacency variants, not code-compliant architectural optimization.
- Sanitary routes are a basic engineer handoff and do not claim structural/electrical clash clearance.
- Existing projects retain their existing geometry/exports; acceptance must create a fresh project/spec/run after deployment.

## Unverified Items

- CI PostgreSQL must execute the two new materialization tests.
- CD must deploy the exact merged SHA and all post-deploy jobs, artifact uploads, evidence downloads, and anti-forgery checks must pass.
- No production PASS may be claimed until those live requirements are satisfied.
