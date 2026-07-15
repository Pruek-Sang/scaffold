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
