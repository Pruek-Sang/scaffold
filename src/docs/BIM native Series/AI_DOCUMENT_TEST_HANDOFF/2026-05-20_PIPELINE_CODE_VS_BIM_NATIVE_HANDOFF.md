# SCAFFOLD Pipeline Code vs BIM Native Series Handoff

Date: 2026-05-20
Audience: AI agent / reviewer implementing document-quality tests and production-readiness evidence
Scope: Brief/RAG -> ProjectSpec -> Floor/Room -> DesignRun -> PDF/XLSX/DXF/ZIP documents

This handoff is not a product implementation plan. It is a code-and-test orientation packet so the next AI can verify whether generated documents are real, useful, traceable, and aligned with the BIM Native Series.

## 0. Purpose And Questions This Handoff Must Answer

The goal of this handoff is to make the next AI prove the real production pipeline, not just repeat that CI/CD is green.

It must answer these concrete questions:

1. How does the app call the backend query/API path from Brief to Canvas/Documents?
2. Which DB tables are involved in the current pipeline?
3. Which tests already exist, which ones have run in CI/CD, and what do they actually prove?
4. What does CD deploy and test, and which CD checks are blocking vs non-blocking?
5. What is the current Markdown/document source structure?
6. What still must be tested before claiming PDF/XLSX/DXF/ZIP output quality?

Target outcome:

```text
Thai user brief
  -> structured mapping with citations
  -> ProjectSpec + materialized Floor/Room rows
  -> DesignRun runtime data
  -> generated PDF/XLSX/DXF/ZIP files
  -> parser/live evidence proving the files match the same project/spec/run
```

This is a production-foundation proof, not a claim that the generated house is permit-ready or construction-ready.

## 1. Executive Verdict

Current code is structurally moving in the right direction:

- AI/Brief is not supposed to be the final source of truth.
- The backend maps user text into structured fields, stores a `ProjectSpec`, materializes `Floor` and `Room` rows, runs a `DesignRun`, then generates files from DB-backed runtime data.
- RAG is currently used as retrieval/citation context around brief mapping, not as the data source that directly writes PDF/XLSX/DXF files.
- Semantic tests now parse PDF/XLSX/DXF/ZIP files instead of only checking endpoint 200.

But do not claim document correctness yet without more evidence:

- Brief RAG currently calls retrieval with `embedding_mode="none"` in the brief endpoint, so this is keyword retrieval unless another endpoint/test explicitly uses Google/pgvector embeddings.
- Current tests prove file existence and some semantic content, but they do not prove professional completeness: formulas, price validity, CAD round-trip quality, collision/opening correctness, PDF/A, or full scenario coverage.
- Frontend Playwright smoke tests still use `page.route()` mocks for `/brief`, `/canvas`, and `/documents`; this is useful for UI contract but not live acceptance.
- Live artifact smoke covers one live XLSX path, but the review packet previously still lacked recorded `project_id -> spec_id -> design_run_id -> export_id` lineage evidence.
- Several Thai user-facing strings/code comments display as mojibake when read through PowerShell; verify actual file encoding and browser output before accepting UX/document language.

Correct production-level statement after current Wave 1-4 is:

> The foundation exists for traceable beta document generation, but production document correctness still requires stronger RAG source proof, A/B scenario matrix coverage, formula/price validation, visual UI proof, and CAD/document semantic depth.

## 2. Required Read Order For The Next AI

Read these before modifying tests or document generators:

1. `AGENTS.md`
2. `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
3. `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
4. `src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md`
5. `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_CATALOG.md`
6. `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md`
7. `src/docs/BIM native Series/SCAFFOLD_01_formula_registry.txt`
8. `src/docs/BIM native Series/SCAFFOLD_02_document_engine_spec.txt`
9. `src/docs/BIM native Series/SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt`
10. `src/docs/BIM native Series/SCAFFOLD_CALCULATION_ENGINE_SPEC.md`
11. `src/docs/BIM native Series/SCAFFOLD_VALIDATION_ENGINE_SPEC.md`
12. `src/docs/BIM native Series/SCAFFOLD_STORAGE_STRATEGY_SPEC.md`
13. `src/docs/BIM native Series/07_FAILURE_MODES.md`
14. `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md`

Interpretation rule:

- BIM Native docs define the target behavior.
- Current code defines what exists now.
- Tests must identify the delta. Do not fake compliance by weakening assertions.

## 3. Current Code Pipeline Map

### 3.0 Query / API Call Chain

Frontend API calls are centralized in:

- `src/frontend/src/services/scaffoldApi.ts`
- `apiRequest()` prepends `/api/v1`
- Therefore callers must pass paths such as `/brief/projects/{project_id}/turns`, not `/api/v1/brief/...`

Current important API path sequence:

| Purpose | Frontend/backend call | Main code path | Expected lineage |
|---|---|---|---|
| Current account | `GET /api/v1/me` | `src/backend/app/api/me.py` | `user_id`, roles, session state |
| Project selection | `GET /api/v1/projects` or canonical project route | project API + `project_members` access | Must not silently pick another user's project |
| Brief submit | `POST /api/v1/brief/projects/{project_id}/turns` | `Brief API -> NlpPipeline -> RAG -> ProjectSpec` | `project_id -> conversation_id -> message_id -> mapping_run_id -> spec_id` |
| Canvas data | `GET /api/v1/projects/{project_id}/canvas-data` | `canvas.py` + project access | Same `project_id` and latest/selected `spec_id/design_run_id` |
| Schedule data | `GET /api/v1/projects/{project_id}/schedule` | schedule API/service | Same project/spec-derived rooms |
| Create design run | `POST /api/v1/projects/{project_id}/design-runs` | `design_runs.py`, `DesignRunService` | `project_id -> spec_id -> design_run_id` |
| List run exports | `GET /api/v1/design-runs/{design_run_id}/exports` | export API/service | Every export must point to the same `design_run_id` |
| Generate export | `POST /api/v1/design-runs/{design_run_id}/exports/{document_code}` | `ExportService.generate_document()` | `export_id`, `document_code`, `content`, `metadata` |
| Download export | `GET /api/v1/exports/{export_id}/download` | export download API | Content type, disposition, bytes, lineage |
| Download package | `GET /api/v1/projects/{project_id}/packages/{audience}.zip` | `PackageBundleService` | Audience manifest + same project/export set |

Brief RAG query behavior:

```text
brief.py
  -> _search_rag_for_brief(...)
  -> if RAG_SERVICE_URL exists: RagClient.search(...)
  -> else: RagService(db).search(...)
  -> brief path currently calls embedding_mode="none"
  -> keyword search unless another caller explicitly requests google/vector mode
```

This means a reviewer must not claim "Brief uses pgvector/Google embeddings" unless live evidence shows that this specific path used vector search.

### 3.0.1 DB Table Inventory

Model declarations currently expose about 60 SQLAlchemy tables across auth, BIM core, RAG, catalog, run results, exports, discipline data, governance, audit, and ops/security. The full repository may have migration-only objects too, so DB introspection remains the final authority.

The Brief -> Documents path primarily involves these tables:

| Group | Tables | Why it matters |
|---|---|---|
| Auth/session/RBAC | `users`, `roles`, `user_roles`, `auth_sessions`, `project_members` | Proves account/project isolation before any project data is read. |
| AI governance | `ai_request_log`, `ai_token_usage`, `edit_quota_state` | Proves requests pass quota/governance before AI/RAG work. |
| Brief conversation | `projects`, `conversations`, `messages`, `brief_mapping_runs` | Stores user message, assistant response, mapping result, citations, and follow-up state. |
| Brief source of truth | `project_specs`, `default_values`, `floors`, `rooms` | Converts mapping into DB-backed runtime data. |
| RAG | `rag_sources`, `rag_chunks`, `rag_retrieval_log` | Proves citations come from ingested knowledge, not invented text. |
| Catalog/price/profile | `catalog_entries`, `price_books`, `price_book_items`, `standard_profiles`, `validation_rules` | Controls allowed catalog keys, price source, and validation/profile assumptions. |
| Run/calculation | `design_runs`, `calc_results`, `validation_results`, `boq_items`, `quantity_traces` | Holds calculation output and traceable BOQ quantities. |
| Export/files | `exports`, `document_chunks`, `project_files` | Stores generated bytes and download/package metadata. |
| Packages/signoff/audit | `sign_offs`, `audit_events`, `liability_events` | Controls contractor package visibility and approval trace. |

Minimum evidence chain for document correctness:

```text
users/auth_sessions
  -> project_members
  -> projects
  -> conversations/messages
  -> brief_mapping_runs
  -> project_specs
  -> floors/rooms
  -> design_runs
  -> calc_results/boq_items/quantity_traces
  -> exports
```

If a generated value cannot be traced to this chain, treat it as `NEEDS_EVIDENCE`.

### 3.1 Brief / RAG / Spec Pipeline

| Step | Current code | What it does | Risk / evidence needed |
|---|---|---|---|
| Frontend submit | `src/frontend/src/services/scaffoldApi.ts` -> `submitBriefTurn()` | Calls `/api/v1/brief/projects/{projectId}/turns` without duplicating `/api/v1`. | Verify live network calls do not hit `/api/v1/api/v1`. |
| Brief API | `src/backend/app/api/brief.py` | Auth/project access, AI governance gate, stores user message, runs NLP, calls RAG, stores assistant message. | Needs live proof account A cannot see B brief/message. |
| NLP mapping | `src/ai/nlp/pipeline.py`, `src/ai/rag/brief_contract.py` | Rule-based mapping of Thai/English brief into program/site/catalog/default fields. | Thai literals appear mojibake in shell output; verify extraction with real Thai golden cases. |
| RAG retrieval | `src/backend/app/services/rag/service.py`, `src/ai/rag/corpus.py` | Loads curated docs from `src/RAG Knowledge`, chunks them, searches by keyword/vector depending mode. | Brief endpoint uses `embedding_mode="none"`, so prove whether live system is vector-backed separately. |
| Spec compile | `src/ai/nlp/spec_compiler.py`, `ProjectSpec` model | Converts mapping into `ProjectSpec.spec_json`. | Test that all required scalar values are in `spec_json` with source/status/confidence. |
| Materialization | `src/backend/app/services/brief_materialization.py` | Creates `Floor` and `Room` rows from `ProjectSpec`; idempotent and preliminary. | Must prove bedroom/bathroom/floor counts map to actual room rows for multiple scenarios. |
| Design run | `src/backend/app/services/design_runs.py` | Builds runtime spec, calls calculator orchestrator, stores calc results and BOQ items. | Must prove assumptions and warnings are explicit, not silently invented. |
| Export generation | `src/backend/app/services/exports.py` | Loads project/rooms/calc/BOQ once, runs 16 generators, stores bytes in `bim.exports.content`. | Must prove each export includes lineage and semantic content. |

### 3.2 Document Pipeline

| Output | Current code | Current proof | Missing proof |
|---|---|---|---|
| PDF | `owner_summary_generator.py`, `floor_plan_pdf_generator.py`, calc generators | `src/backend/tests/semantic/test_pdf_content.py` uses `pypdf` and checks text/header/size. | PDF/A, template/source trace, full audit tag, page layout render, drawing completeness. |
| XLSX / BOQ | `boq_generator.py`, `schedule_generator.py` | `test_xlsx_content.py` opens with `openpyxl`, checks headers/rows/sheet names. | Formula correctness, price source, unit consistency, Thai/English header quality, all schedules by discipline. |
| DXF | `dxf_generator.py`, `pipe_layout_generator.py` | `test_dxf_content.py` opens with `ezdxf`, checks layers, units, appid, room text, north arrow. | Door/window openings, no collisions, dimension arrows, scale, XDATA object identity, AutoCAD round-trip. |
| ZIP packages | `package_bundles.py` | `test_zip_manifest.py` checks owner/engineer/contractor manifests and role rules. | Live package download proof, exact role visibility, manifest includes lineage and checksum. |

### 3.3 Markdown / Document Source Structure

There are two different "Markdown structures" to keep separate:

1. This handoff Markdown structure.
2. The production document source structure used before generating PDF/XLSX/DXF.

This handoff Markdown currently follows this structure:

```text
0. Purpose and questions
1. Executive verdict
2. Required read order
3. Current code pipeline map
4. Source of truth rules
5. RAG knowledge current code reality
6. BIM Native Series contract vs current code
7. Existing test coverage snapshot
8. Mandatory A/B scenario matrix
9. Document-specific acceptance criteria
10. Live acceptance evidence required
11. Concrete test expansion plan
12. Known code gaps to verify or fix
13. PASS / FAIL rules
14. Suggested commands
15. Work instructions for next AI
16. Summary for Cipher / reviewer
```

Production document generation is not currently proven to be Markdown-first.

Current inspected code path is closer to:

```text
DB runtime data
  -> ExportService GeneratorInput
  -> direct generator implementation
     - PDF: ReportLab-like Python generators
     - XLSX: openpyxl workbooks
     - DXF: ezdxf documents
     - ZIP: Python zip package assembly
  -> bim.exports.content bytes
```

If the product goal is "Markdown/HTML source before PDF", the next AI must add and test an explicit intermediate source layer, for example:

```text
ProjectSpec + DesignRun
  -> DocumentIR / Markdown source / template context
  -> renderer
  -> PDF/XLSX/DXF/ZIP
```

Do not pretend that direct ReportLab/openpyxl/ezdxf output already satisfies a Markdown-first document-engine contract unless there is a saved source/template artifact and a test for it.

## 4. Source Of Truth Rules

The next AI must enforce this mental model:

```text
User text
  -> Brief mapping
  -> ProjectSpec.spec_json
  -> Floor / Room rows
  -> DesignRun.input_snapshot + CalcResult + BOQItem
  -> ExportService GeneratorInput
  -> PDF / XLSX / DXF / ZIP
```

RAG is not the source of truth for generated files.

RAG should only:

- retrieve curated explanations, formula references, assumptions, standards, or glossary chunks;
- provide citations with `chunk_id`, `source_path`, `source_type`, `discipline`, and `score`;
- help explain why a value/rule/default was suggested.

DB/model objects are the source of truth for files:

- `bim.project_specs`
- `bim.floors`
- `bim.rooms`
- `bim.design_runs`
- `bim.calc_results`
- `bim.boq_items`
- `bim.exports`

Hard fail:

- If a PDF/XLSX/DXF value only appears in AI `response_text` but not in `ProjectSpec` or runtime data, it is not reliable.
- If RAG citation exists but cannot be traced to a real `src/RAG Knowledge` source or `bim.rag_chunks` row, it is not acceptable evidence.
- If document output has no trace to `project_id/spec_id/design_run_id/export_id`, it is not production-ready.

## 5. RAG Knowledge: Current Code Reality

### 5.1 Knowledge Sources

Current ingestion root:

- Default: `src/RAG Knowledge`
- Config: `src/backend/app/core/config.py` -> `RAG_KNOWLEDGE_ROOT`
- Loader: `src/ai/rag/corpus.py`

Current curated source files include:

- `01_source_registry.yaml`
- `03_standards_curated_excerpts.md`
- `04_formula_reference_cards.md`
- `05_validation_rule_explanations.md`
- `08_assumption_policy.md`
- `09_quality_gates.md`
- `10_design_profile_catalog.json`
- `11_room_program_templates.json`
- `15_document_catalog.md`
- `17_known_edge_cases.md`
- `18_engineer_review_and_conflict_policy.md`

The loader excludes:

- `qa/`
- files beginning with `SCAFFOLD_House_Builder_RAG_Knowledge_Base_Handoff`

So the large handoff PDF/docx is not intended as live RAG source.

### 5.2 Retrieval Modes

`RagService.search()` supports:

- `embedding_mode="none"` -> keyword search
- `embedding_mode="deterministic"` -> deterministic test embeddings
- `embedding_mode="google"` -> Google embedding provider and pgvector

The brief endpoint currently calls:

```text
intent="brief_mapping"
embedding_mode="none"
top_k=5
```

So for Brief Mode, prove citation quality as keyword retrieval unless code changes this path.

Required tests:

- `/api/v1/rag/status` shows `source_count > 0`, `chunk_count > 0`.
- If claiming vector RAG, `embedded_chunk_count > 0`, `vector_ready = true`, and search mode is `vector`.
- `/api/v1/rag/search` for house/BOQ/DXF/fixture/load-schedule prompts returns source paths from `src/RAG Knowledge`, not random docs.
- `BriefTurnResponse.citations[*].source_path` must correspond to real source docs and relevant chunks.

## 6. BIM Native Series Contract vs Current Code

### 6.1 AI Service Spec

BIM Native expectation:

- AI creates and modifies model state.
- AI should not directly generate DXF/LSP/PDF/XLSX deliverables.
- Downstream document/CAD services generate files from model state.

Current code alignment:

- Good: Brief API stores mapping/spec and document generators run separately.
- Risk: `response_text` and UI copy can look like the only output if frontend does not render mapping/lineage.
- Risk: mapping is rule-based and only partially catalog-backed; verify catalog keys against DB/catalog sources before expanding.

### 6.2 Document Engine Spec

BIM Native expectation:

- Exports carry `project_id`, `spec_version`, `design_run_id`, `export_id`, checksum/hash.
- PDF should include a trace code like `SCAFFOLD-RUN:{project_id}:{spec_version}:{design_run_id}:{export_id}`.
- PDF uses Markdown/HTML or versioned template flow before final rendering.
- XLSX BOQ has quantity trace.
- DXF is generated from drawing/model objects, not arbitrary UI pixels.

Current code alignment:

- Good: `Export` rows store `project_id`, `design_run_id`, file bytes, metadata.
- Good: generator base builds an audit tag with project code/spec/run.
- Gap: audit tag currently does not include `export_id` because `export.id` is generated after the generator returns.
- Gap: tests do not require checksum/hash or exact trace code.
- Gap: current PDF generators appear reportlab/direct generator based, not proven Markdown/HTML/Pandoc template flow.

### 6.3 Formula / Calculation Engine

BIM Native expectation:

- Formulas must have typed units, version/provenance, expected outputs, tolerance, and audit trail.
- Load schedule, WSFU/DFU, pump, septic, BTU, wire size, concrete/rebar, BOQ totals must be traceable.

Current code alignment:

- Good: `design_runs.py` stores `CalcResult`, `BOQItem`, `QuantityTrace`.
- Gap: many quantities/prices are preliminary defaults or estimated from room/layout data.
- Gap: tests verify row existence more than formula correctness.
- Gap: price source and unit source are not fully enforced in semantic tests.

### 6.4 DXF / CAD Spec

BIM Native expectation:

- DXF is AutoCAD-compatible, layer-standardized, unit-safe, and round-trip capable via XDATA.
- Door/window blocks/openings, room labels, dimensioning, arrows, grid, title/audit metadata, and failure handling should be explicit.

Current code alignment:

- Good: `DXFGenerator` uses `ezdxf`, R2010, mm units, layers, room polylines, text, dimensions, north arrow, and SCAFFOLD appid.
- Gap: no proof yet for door/window openings, wall joins, collision-free geometry, per-floor separation quality, block libraries, XDATA completeness, or AutoCAD round-trip.
- Gap: layout engine draws simplified room rectangles, not construction-ready CAD.

## 7. Existing Test Coverage Snapshot

### CI/CD test inventory

`CI Required` and `CD Deploy` test different things. Do not collapse them into "green = correct".

CI Required currently includes:

- backend lint/type checks;
- backend unit/NLP tests;
- frontend lint/tests/build when frontend files change;
- integration tests;
- migration checks and rollback verification;
- Docker build verification;
- limited live regression when configured.

CD Deploy currently includes these blocking pre-deploy gates:

| CD job | Blocking? | What it does |
|---|---:|---|
| `backend-test-gate` | Yes | Runs migrations on real Postgres service, seeds roles/catalog, then runs `pytest tests/ --ignore=tests/live/`. |
| `golden-test-gate` | Yes | Runs `pytest tests/golden/ -m "golden_fast or golden_full"`. |
| `frontend-test-gate` | Yes | Installs frontend deps, runs lint, tests, and build. |
| `ai-test-gate` | Yes | Runs AI/package checks configured in the workflow. |
| `build-push` | Yes | Builds/pushes gateway, RAG, and frontend Cloud Run images. |
| `deploy` | Yes | Deploys frontend, RAG, gateway as canary, checks revision readiness, smoke-tests gateway health, promotes traffic, and rolls back on failure. |
| `post-deploy-smoke` | Yes as a job, but see step notes | Runs live smoke tests against deployed services. |

Post-deploy smoke currently includes:

| Step | Blocking? | What it proves |
|---|---:|---|
| `scratch/test_post_deploy_brief.py` | Yes | Live Brief API returns a structured mapping shape. |
| `scratch/test_live_frontend_smoke.py` | Yes | Live frontend loads and basic pages respond. |
| `scratch/test_live_artifact_smoke.py` | No (`continue-on-error: true`) | Minimal live register/login/project/brief/design-run/export/download path for one artifact; useful evidence but not a deploy blocker. |
| `scratch/test_post_deploy_integration.py` | Yes | Live API/RAG/citation integration smoke. |
| `scratch/test_post_deploy_rag_auth.py` | Yes | Gateway-to-private-RAG auth behavior. |
| `src/frontend/e2e/live-integration.spec.ts` | Yes | Playwright live E2E against deployed frontend. |

Important implication:

- A green CD run proves deploy safety and selected live smoke checks.
- A green CD run does not by itself prove every PDF/XLSX/DXF/ZIP is professional, complete, price-valid, CAD-round-trip-safe, or aligned with every A/B scenario.
- Because `test_live_artifact_smoke.py` is non-blocking, artifact lineage evidence still needs to be captured in the review packet before claiming production document quality.

### Useful tests already present

| Test file | What it proves |
|---|---|
| `src/backend/tests/semantic/test_pdf_content.py` | PDF bytes parse; expected text/size/header exists. |
| `src/backend/tests/semantic/test_xlsx_content.py` | BOQ XLSX opens; headers/rows/sheets exist. |
| `src/backend/tests/semantic/test_dxf_content.py` | DXF opens; layers/units/appid/entities exist. |
| `src/backend/tests/semantic/test_zip_manifest.py` | Package role/manifest behavior; required docs not skipped. |
| `scratch/test_live_artifact_smoke.py` | Live register/login/project/brief/design-run/export/download path for one XLSX. |
| `scratch/test_post_deploy_brief.py` | Live brief endpoint shape and no-null mapping. |
| `src/frontend/e2e/frontend-smoke.spec.ts` | UI contract with mocked API; detects double `/api/v1` and basic layout. |

### What these tests do not prove yet

- RAG citations are actually relevant to the answer, not just present.
- The live Brief UI visually works without mocks.
- The live Canvas and Documents pages use the same `project_id/spec_id/design_run_id` created by the brief.
- All generated files contain the same scenario values across PDF/XLSX/DXF/ZIP.
- BOQ prices are market-valid or sourced from a price book.
- Electrical load schedule is complete enough for engineering review.
- Sanitary fixture schedule has correct counts per bathroom and WSFU/DFU totals.
- Civil/rebar/concrete values are formula-backed and unit-checked.
- DXF openings/door/window annotations are correct and non-colliding.
- PDF layout is render-checked as pages, not only text extracted.

## 8. Mandatory A/B Scenario Matrix

The next AI should add a reusable scenario matrix. Each scenario must be run through:

```text
Brief input
-> BriefTurnResponse mapping/unresolved/citations
-> ProjectSpec
-> Floor/Room rows
-> DesignRun
-> PDF/XLSX/DXF/ZIP outputs
```

### Baseline scenarios

| ID | Input intent | Expected checks |
|---|---|---|
| A | 2 floors, 3 bedrooms, 2 bathrooms, 50 sq.wah, north, 2.5M THB, 4 occupants, 1 parking | Canonical current case. All outputs must show 2 floors, 3 bed, 2 bath, 50 sq.wah, budget 2.5M, 4 occupants, 1 parking or explicit omission reason. |
| B | 3 floors, 4 bedrooms, 1 bathroom, 50 sq.wah, north, 5M THB, 4 occupants, 2 parking | Tests upper-floor room materialization, unusual bath ratio, parking count, bigger budget. |
| C | 1 floor, 2 bedrooms, 1 bathroom, 35 sq.wah, east, 1.8M THB, 2 occupants, no parking | Tests small house/minimal layout and missing/zero parking handling. |
| D | 2 floors, 3 bedrooms, 3 bathrooms, 80 sq.wah, west road, 3.5M THB, elderly user | Tests accessibility profile, west-facing/shading assumptions, extra bath count. |
| E | 2 floors, 4 bedrooms, Thai kitchen, heavy cooking, solar-ready, EV-ready | Tests catalog profile + electrical/solar/EV side effects in documents. |
| F | Missing plot width/depth/north direction | Must produce unresolved questions, not silently invent final dimensions. |

### Orientation / site permutations

Test at minimum:

- `north`
- `south`
- `east`
- `west`
- road at `front`
- road at `left`
- road at `right`
- road at `back`
- corner plot
- narrow-front plot

Expected behavior:

- Mapping stores the orientation/site constraint.
- Setbacks are calculated or marked as assumptions with rule/source.
- Floor plan/DXF should include the right north arrow/orientation metadata.
- Documents must not contradict the brief.

### Future / option flags

Test flags as independent dimensions:

- future second floor
- future extension
- elderly/wheelchair-ready
- Thai kitchen separate
- open kitchen
- solar-ready
- EV-ready
- flood-risk/coastal/corrosion risk

Expected behavior:

- AI maps to controlled catalog keys.
- ProjectSpec stores the flag.
- DesignRun assumptions show what is preliminary.
- Documents either include the effect or explicitly state "not generated in current LOD".

## 9. Document-Specific Acceptance Criteria

### 9.1 PDF

Minimum proof:

- File starts with `%PDF-`.
- Parser can extract text.
- Text contains project code/name, spec version, design run ID, document code, and `SCAFFOLD` branding.
- Text contains scenario values relevant to the document.
- Preliminary/engineer-review status is visible.
- PDF pages render to image without blank pages.

Stronger proof needed before production:

- PDF/A validation if BIM Native requirement remains active.
- Trace/audit tag includes `project_id`, `spec_version`, `design_run_id`, `export_id`.
- If the chosen architecture is Markdown/HTML -> PDF, save/test the intermediate source or template version.
- Validate page layout: no clipped tables, no overlapping titles, no missing units, readable Thai/English text.

### 9.2 XLSX / BOQ / Schedule

Minimum proof:

- `openpyxl` can load workbook.
- Required sheets exist and are meaningfully named.
- Headers include description, quantity, unit, unit price, total, source/trace where applicable.
- Rows match the scenario's rooms/program.
- Totals are numeric and non-negative.
- Units are explicit.
- File has audit metadata sheet or visible audit tag.

Stronger proof needed before production:

- BOQ price source is from `PriceBook`/catalog and not silently zero.
- Quantities tie to rooms/floors/calculation traces.
- Load schedule has circuit rows, watts, current, wire size, MCB, utilization.
- Fixture schedule has bathroom-derived toilet/sink/shower counts and WSFU/DFU.
- Rebar/concrete schedule ties to civil assumptions and formula versions.
- Formula cells or computed values match formula registry tolerances.

### 9.3 DXF / AutoCAD

Minimum proof:

- `ezdxf` can open file.
- DXF version is R2010-compatible unless intentionally changed.
- `$INSUNITS = 4` for millimeters.
- Required layers exist: wall, room text, dimensions, grid, north.
- There are closed room polylines.
- There is text for rooms and north arrow.
- `SCAFFOLD` appid exists.

Stronger proof needed before production:

- Every model object that should round-trip has XDATA or equivalent ID metadata.
- Door/window openings are represented and do not collide with walls.
- Dimension lines/arrows point to correct geometry.
- Per-floor layouts do not overlap incorrectly.
- Layer naming follows the BIM Native Series.
- Thai labels either render safely or degrade with documented fallback.
- AutoCAD/BricsCAD round-trip import smoke is added if tooling is available.

### 9.4 ZIP Packages

Minimum proof:

- ZIP opens.
- Manifest matches audience: owner, engineer, contractor.
- Owner package excludes engineer-only detail.
- Contractor package is blocked until signoff.
- Entries follow deterministic naming.

Stronger proof needed before production:

- Package includes manifest JSON/CSV with `project_id`, `spec_id`, `design_run_id`, `export_id`, `document_code`, checksum, status.
- All files inside package pass their own parser tests.
- Role permissions are tested live for User A/User B and role differences.

## 10. Live Acceptance Evidence Required

No mock, no fake, no bypass for final live acceptance.

Required live flow:

1. Register/login User A.
2. Create Project A.
3. Submit Scenario A Thai golden brief.
4. Record response:
   - `project_id`
   - `conversation_id`
   - `mapping_run_id`
   - `spec_id`
   - `citations[*].source_path`
5. Fetch project specs and verify `spec_id`.
6. Fetch Floor/Room or Canvas data and verify same project/spec lineage.
7. Create DesignRun and record `design_run_id`.
8. Generate PDF/XLSX/DXF and record each `export_id`.
9. Download and parse each file.
10. Download package ZIP and parse manifest/content.
11. Register/login User B and verify User B cannot access User A project/messages/exports/packages.
12. Save screenshots of `/brief`, `/canvas`, `/documents`.
13. Save network log proving real endpoints and no `page.route()` mocks.

Evidence folder:

```text
scratch/acceptance-runs/refactor-pre-phase24/
```

Review packet:

```text
scratch/acceptance-runs/refactor-pre-phase24/REVIEW_PACKET.md
```

Validator command:

```powershell
powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\acceptance-runs\refactor-pre-phase24\REVIEW_PACKET.md -Frontend -Backend -Documents
```

Note: the current validator script does not accept a `-LiveAcceptance` parameter unless it is updated later.

## 11. Concrete Test Expansion Plan

### 11.1 Backend semantic tests

Add or extend:

- `src/backend/tests/semantic/test_pipeline_lineage.py`
- `src/backend/tests/semantic/test_pdf_trace_and_layout.py`
- `src/backend/tests/semantic/test_xlsx_formula_and_price_content.py`
- `src/backend/tests/semantic/test_dxf_openings_and_xdata.py`
- `src/backend/tests/semantic/test_scenario_matrix.py`

Must assert:

- `BriefTurnResponse.mapping` equals expected scenario values.
- `ProjectSpec.spec_json` stores the same values.
- `Floor`/`Room` rows reflect floor/bed/bath counts or explicitly explain limitations.
- `DesignRun.input_snapshot` includes same spec.
- `CalcResult` exists per discipline.
- `BOQItem` quantities have `QuantityTrace`.
- Export metadata includes document code and lineage.
- Downloaded file content reflects same lineage.

### 11.2 RAG tests

Add or extend:

- `src/backend/tests/integration/test_rag_source_quality.py`
- `src/backend/tests/semantic/test_brief_citation_relevance.py`

Must assert:

- RAG status has sources/chunks.
- Search result source paths are from `src/RAG Knowledge`.
- Citation chunks are relevant to the query category.
- If `embedding_mode="google"` is claimed, embeddings exist and mode is vector.
- Golden eval covers formula, validation, document catalog, assumption policy, and design profiles.

### 11.3 Frontend live tests

Current `src/frontend/e2e/frontend-smoke.spec.ts` uses mocks. Keep it for UI contract, but add no-mock live tests:

- `src/frontend/e2e/live-brief-canvas-documents.spec.ts`

Must assert:

- `/brief` looks like chat: message thread, user bubble, assistant bubble, sticky composer, structured mapping cards, parameter panel, mini preview.
- `/brief` response renders `mapping`, `unresolved`, `confidence`, `follow_up_questions`, `citations`, `spec_id`.
- `/canvas` uses the same project/spec/design run lineage as Brief.
- `/documents` uses real exports; preview/download works or is disabled with a correct reason.
- There is no horizontal scroll at desktop, 1024px, and mobile.
- Copy is meaningful, not mojibake.
- Network log contains real endpoint calls and no `/api/v1/api/v1`.

### 11.4 File parser/live smoke

Extend `scratch/test_live_artifact_smoke.py`:

- Download PDF, XLSX, DXF, ZIP, not only one XLSX.
- Parse PDF text with `pypdf`.
- Parse XLSX with `openpyxl`.
- Parse DXF with `ezdxf`.
- Parse ZIP with `zipfile`.
- Print and save `project_id`, `spec_id`, `design_run_id`, `export_id`.
- Write a JSON evidence file for packet ingestion.

## 12. Known Code Gaps To Verify Or Fix

These are not automatic accusations; they are findings from code inspection that need proof or repair.

| Area | Finding | Risk |
|---|---|---|
| Thai strings | Several files show mojibake in PowerShell output, including `brief_contract.py`, generator names, frontend sample brief text. | User-facing Thai may be broken in UI/documents. |
| Brief RAG | Brief endpoint uses `embedding_mode="none"`. | "RAG uses vector/Google" is not proven for brief answers. |
| Mapping | Rule-based parser is stable but may not be fully DB catalog-backed. | AI/catalog keys may drift from controlled catalog source. |
| Materialization | Room templates are simple fixed layouts; bedroom count is mostly informational in `_select_layout`. | Scenario B/C/D may not create expected rooms exactly. |
| Generator input | Room floor name/number defaults in `_build_generator_input` should be verified against enriched `_floor_name/_floor_number`. | Documents may flatten floor metadata or label floors incorrectly. |
| BOQ prices | Price defaults can be zero if no price book/catalog price found. | Excel totals may be structurally valid but commercially useless. |
| Audit tag | Generator audit tag includes project code/spec/run, not export ID. | Fails BIM Native trace requirement if export-level trace is mandatory. |
| DXF geometry | Current DXF is simplified room rectangles. | Not construction-ready; openings/collisions/blocks not proven. |
| Frontend live proof | Mocked Playwright is not live acceptance. | CI green can hide deployed UX failure. |

## 13. PASS / FAIL Rules For The Next AI

### PASS

Only mark PASS when:

- Tests ran against current code.
- Required files were parsed by real libraries.
- Lineage is recorded from brief to export.
- RAG citations are traceable to real sources.
- UI screenshots/network evidence exists for live acceptance.
- User A/B isolation proof exists.

### NEEDS_EVIDENCE

Use this when:

- CI/CD is green but live evidence is missing.
- Tests are mocked but the claim is live behavior.
- File opens but content is not validated against brief.
- RAG status/search was not run.
- The evidence folder lacks IDs/logs/screenshots.

### FAIL

Use this when:

- Required artifact is missing.
- Parser cannot open file.
- Document contradicts brief/spec.
- User B can access User A data.
- Test was weakened, skipped, or replaced with fake data.
- Output has mojibake in user-visible copy.

## 14. Suggested Commands

Backend semantic:

```powershell
cd D:\Linux_Work\SCAFFOLD
pytest src\backend\tests\semantic -q
```

Live brief:

```powershell
cd D:\Linux_Work\SCAFFOLD
$env:LIVE_API_URL="https://<gateway-or-api-url>"
pytest scratch\test_post_deploy_brief.py -v
```

Live artifact:

```powershell
cd D:\Linux_Work\SCAFFOLD
$env:LIVE_API_URL="https://<gateway-or-api-url>"
pytest scratch\test_live_artifact_smoke.py -v
```

Frontend contract:

```powershell
cd D:\Linux_Work\SCAFFOLD\src\frontend
npm run test
npx playwright test e2e/frontend-smoke.spec.ts --project=chromium
```

RAG status/search:

```powershell
cd D:\Linux_Work\SCAFFOLD
pytest src\backend\tests\unit\test_rag_brief_contract.py -q
```

Review packet validation:

```powershell
cd D:\Linux_Work\SCAFFOLD
powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\acceptance-runs\refactor-pre-phase24\REVIEW_PACKET.md -Frontend -Backend -Documents
```

## 15. Work Instructions For The Next AI

1. Do not start from UI screenshots alone. Start from current code and DB lineage.
2. Do not treat `200 OK`, CI green, or CD green as document correctness.
3. Do not use `page.route()` in live acceptance tests.
4. Do not use `pytest.skip` for required artifacts.
5. Do not allow static document cards to count as real exports.
6. Do not claim vector RAG unless embeddings and vector search are proven.
7. Do not claim price correctness without price source and unit proof.
8. Do not claim DXF is AutoCAD-ready without `ezdxf` parse plus CAD-specific geometry/layer/XDATA assertions.
9. If a professional engineering formula is not implemented, mark it as preliminary/engineer review, not PASS.
10. Every defect should become one of:
    - product fix,
    - stricter test,
    - documented tech debt with file path, reason, risk, next action.

## 16. Summary For Cipher / Reviewer

Current code can generate files, and the pipeline is no longer just a frontend mock. The important question is no longer "does it output bytes?" The correct question is:

```text
Does the same structured brief data appear consistently and traceably in:
Brief mapping -> ProjectSpec -> Floor/Room -> DesignRun -> Calc/BOQ -> PDF/XLSX/DXF/ZIP?
```

If the answer is not proven with IDs, parser outputs, screenshots, and live network evidence, the verdict must be `NEEDS_EVIDENCE`, not PASS.
