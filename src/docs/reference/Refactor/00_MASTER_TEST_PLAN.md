# Production Test Hardening — Master Plan

**Document:** `00_MASTER_TEST_PLAN.md`
**Created:** 2026-05-20
**Author:** Omnia (Head Maid)
**Based on:** `2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md` (prior agent)
**Location:** `src/docs/reference/Refactor/` · [Definition of Done](../SCAFFOLD_DEFINITION_OF_DONE.md)
**Audience:** Next AI agent (Claude Code / Codex / any) executing the test plan
**Status:** Reference plan. The seven handoff files live together here. Follow the current repository CI policy for execution. [Evidence tracker #42](https://github.com/Pruek-Sang/scaffold/issues/42)
**Scope:** L1 + L2 (production-grade) + L3 framework (foundation only)

---

## Table of Contents

```
0. How to Read This Plan (for AI agents)
1. Scope, Boundaries, and Non-Goals
2. The 6-File Map (what each file covers)
3. Source-of-Truth Rule
4. Test Levels (L1 / L2 / L3)
5. The Pipeline Under Test
6. Sequencing & Dependencies
7. Locked Decisions
8. Pending Decisions
9. Acceptance Criteria (project-level)
10. Evidence Layout (where artifacts land)
11. CI vs CD vs Live Gating
12. Test Markers (@current / @future)
13. How to Hand Off to Next Agent
14. Risk Register
15. Glossary
```

---

## 0. How to Read This Plan (for AI agents)

This plan is read by AI agents, not humans. Optimize for parseability:

```
- Headings use stable codes (00., 01., 02.) so you can cross-reference
- Every section has a single responsibility
- Every fact is sourced to either the prior handoff or the BIM Native Series spec
- No prose without action: every section either tells you what to do or what to check
- Code blocks are runnable patterns, not pseudocode
```

**Your reading protocol:**

```
1. Read this master plan end-to-end (this file)
2. Read 01_LINEAGE_AND_SCENARIO_MATRIX.md (foundation — all other files depend on it)
3. Open the file matching your assigned wave
4. Each wave file is self-contained — you should not need other wave files to do your wave
```

**If you are starting cold (no prior context):**

```
1. Read this file's Section 5 (pipeline) — understand the data flow
2. Read Section 3 (source-of-truth rule) — understand the assertion contract
3. Read Section 7 (locked decisions) — do not re-litigate them
4. Read your wave file
```

---

## 1. Scope, Boundaries, and Non-Goals

### 1.1 In Scope (L1 + L2 — Heavy Focus)

```
✓ Pipeline lineage proof:
    project_id → spec_id → run_id → export_id at every stage

✓ Semantic content tests per document type:
    PDF text matches Brief
    XLSX rows + formulas + units match
    DXF layers + scale + dimensions + openings match
    ZIP manifests match audience policy

✓ Multi-discipline coverage:
    Architecture (A1-A5)
    Electrical (E1-E5)
    Sanitary (S1-S3)
    Civil (C1-C3)

✓ Scenario matrix (6 baseline + permutations):
    Per prior handoff §8

✓ Live acceptance (no mocks):
    Real user register → login → project → brief → run → exports
    Real Playwright against Cloud Run

✓ User isolation:
    User A vs User B every project-scoped route
    Engineer vs Owner vs Contractor roles

✓ Encoding & language guard:
    English-first test fixtures
    Mojibake detection
    Thai content still works (at data level, not test level)

✓ Data pollution control:
    Test tenant isolation
    Cleanup contract
    RAG corpus user-data boundary

✓ Evidence & reproducibility:
    Review packet format
    Deterministic test seeds
    HAR + screenshots + parser outputs
    Validator script integration
```

### 1.2 In Scope (L3 — Foundation Only)

```
✓ Engineer signoff workflow tests (basic happy path + isolation)
✓ PDPA framework checklist (no legal implementation)
✓ Disaster Recovery drill protocol (1-page reference, not full DR plan)
✓ Chaos testing checklist (failure injection patterns, not full suite)
```

**Why foundation-only for L3:**

```
- L3 requires legal/ops/insurance input (PDPA, DR insurance)
- L3 requires production deployment maturity (chaos in prod is dangerous)
- This handoff documents the FRAMEWORK so next phase can build on it
- It does NOT implement the full enterprise governance stack
```

### 1.3 Out of Scope (Hard Lines)

```
✗ Construction-ready DXF (wall boolean joins, hatching, detail callouts)
    — covered by @future tests; not expected to pass on current code

✗ AutoCAD round-trip testing (requires real AutoCAD license + automation)
    — placeholder test exists with skip marker

✗ Visual PDF rendering comparison (pixel diff)
    — out of scope; we assert text + structure, not pixels

✗ Pricing data validity (market price accuracy)
    — only assert price source exists; not whether prices are commercially valid

✗ Performance testing / load testing
    — separate concern; not in this handoff

✗ Full PDPA legal compliance implementation
    — only checklist + framework; legal review separate

✗ DR runbook execution (only protocol, not real drill)
    — protocol document only

✗ Implementation of refactor recommendations (HTML/WeasyPrint migration)
    — recommendations included in 02_*; actual migration is separate work
```

### 1.4 Non-Goals (Explicit Negative Scope)

```
✗ Do NOT rewrite existing semantic tests — extend them
✗ Do NOT replace mocked frontend smoke tests — add live tests alongside
✗ Do NOT weaken existing assertions
✗ Do NOT skip tests that fail — mark @future or @flaky with rationale
✗ Do NOT change document generators except where refactor explicitly recommended
✗ Do NOT block CD on @future tests (they document gaps, don't gate deploy)
```

---

## 2. The 6-File Map

Each file is self-contained and has a clear ownership area.

```
00_MASTER_TEST_PLAN.md (this file)
   ENTRY POINT
   - Scope, sequencing, locked decisions, glossary
   - Read this first, then jump to your wave

01_LINEAGE_AND_SCENARIO_MATRIX.md
   FOUNDATION (all other files depend on it)
   - 6 baseline scenarios (A-F) per prior handoff §8
   - Orientation permutations (8)
   - Flag combinations (8)
   - Canonical fixture loader
   - Deterministic seed protocol
   - project_id → spec_id → run_id → export_id assertion helper
   - Reproducibility contract

02_DOCUMENT_SEMANTIC_TESTS.md
   PER-DISCIPLINE DEEP TESTS
   - PDF tests: A1-A5, E1-E5, S1-S3, C1-C3
   - XLSX tests: BOQ formulas, prices, WSFU/DFU, load schedule, rebar
   - DXF tests: scale, layers, openings, blocks, dimensions, XDATA
   - ZIP tests: manifest, audience policy, checksum
   - English-first fixture pattern
   - Mojibake guard
   - SECTION at end: refactor recommendations (HTML/WeasyPrint, YAML config)

03_LIVE_ACCEPTANCE_AND_ISOLATION.md
   NO-MOCK LIVE TESTS
   - Playwright vs Cloud Run deployment
   - Auth lifecycle (register → login → logout)
   - User A/B/C/D isolation matrix
   - Role-based access (Owner / Engineer / Contractor)
   - Screenshot + HAR collection
   - Engineer signoff workflow (L3 foundation)

04_RAG_AND_ENCODING_TESTS.md
   DATA CORRECTNESS GUARDS
   - RAG citation relevance (not just presence)
   - Source-path trace to src/RAG Knowledge
   - Embedding mode verification (keyword vs vector — claim must match reality)
   - Mojibake detection (Thai + EN paths)
   - English-first enforcement
   - RAG corpus boundary (Level C data pollution)
   - PDPA framework checklist (L3 foundation)

05_DATA_POLLUTION_AND_GOVERNANCE.md
   SAFETY & ISOLATION
   - Level A: test tenant isolation + cleanup contract
   - Level B: A/B isolation tests (live, extending Wave 1)
   - Level C: RAG corpus user-data boundary
   - Production safety rules
   - Rate limit awareness
   - Evidence retention policy
   - Chaos testing checklist (L3 foundation)
   - DR drill protocol (L3 foundation, 1 page)

06_REVIEW_PACKET_TEMPLATE.md
   EVIDENCE FORMAT
   - REVIEW_PACKET.md schema
   - lineage.json schema
   - Fingerprint contract (run_id, timestamp, env, commit_sha)
   - Required artifacts: screenshots, HAR, parser outputs
   - Validator command + automation
   - PASS / NEEDS_EVIDENCE / FAIL verdict rules
```

---

## 3. Source-of-Truth Rule

This is the single most important rule. The prior handoff makes it absolutely clear.

```
User text
   ↓ Brief mapping (RAG provides explanations only, NOT source data)
ProjectSpec.spec_json
   ↓ Materialization
Floor / Room rows
   ↓ DesignRunService
DesignRun.input_snapshot + CalcResult + BOQItem
   ↓ ExportService GeneratorInput
PDF / XLSX / DXF / ZIP

RULE: A value that appears in a generated document MUST be traceable
      back to a DB row (ProjectSpec, Room, CalcResult, BOQItem).

RULE: A value that only appears in AI response_text but not in DB
      is NOT acceptable. Tests must fail in this case.

RULE: A RAG citation must trace to a real source file in src/RAG Knowledge
      OR a real row in bim.rag_chunks. Otherwise the citation is fake.

RULE: Every test must record project_id, spec_id, run_id, export_id
      in evidence packet. No exceptions.
```

**Hard fail conditions:**

```
- PDF contains value not present in ProjectSpec/Room/CalcResult → FAIL
- XLSX BOQ price = 0 without an explicit "no price book" status → FAIL
- DXF dimensions don't match Room.area_sqm → FAIL
- ZIP manifest references file that's not in the ZIP → FAIL
- RAG citation source_path doesn't resolve to real file → FAIL
```

---

## 4. Test Levels (L1 / L2 / L3)

### 4.1 L1 — Foundation (existing + extended)

```
What it is:
    Semantic tests that parse the actual output file and assert content.

Status:
    Partially exists in src/backend/tests/semantic/
    Will be extended significantly in 02_DOCUMENT_SEMANTIC_TESTS.md

Examples:
    test_pdf_content.py        (extended in 02_*)
    test_xlsx_content.py       (extended in 02_*)
    test_dxf_content.py        (extended in 02_*)
    test_zip_manifest.py       (extended in 02_*)

Gate: Blocking on CI Required
```

### 4.2 L2 — Production-grade

```
What it is:
    Cross-stage lineage + live acceptance + isolation + reproducibility.

Status:
    Net-new in this handoff

Examples:
    01_LINEAGE_AND_SCENARIO_MATRIX (lineage)
    03_LIVE_ACCEPTANCE_AND_ISOLATION (live + isolation)
    04_RAG_AND_ENCODING_TESTS (RAG correctness)
    05_DATA_POLLUTION_AND_GOVERNANCE (governance)
    06_REVIEW_PACKET_TEMPLATE (evidence)

Gate: Live tests block CD post-deploy smoke
      Semantic + lineage tests block CI Required
```

### 4.3 L3 — Enterprise (foundation only in this handoff)

```
What it is:
    Engineer signoff workflow, PDPA, DR, chaos.

Status:
    Framework + checklist only in this handoff
    Implementation deferred to next phase

Examples:
    Engineer signoff in 03_LIVE_ACCEPTANCE_AND_ISOLATION (1 happy path test)
    PDPA checklist in 04_RAG_AND_ENCODING_TESTS
    Chaos checklist in 05_DATA_POLLUTION_AND_GOVERNANCE
    DR drill protocol in 05_DATA_POLLUTION_AND_GOVERNANCE

Gate: Non-blocking. Reference for next phase.
```

---

## 5. The Pipeline Under Test

This diagram is the contract. Every test references it.

```
┌─────────────┐
│ User text   │  Thai or EN brief
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────────────┐
│ POST /api/v1/brief/projects/{pid}/turns     │
│                                             │
│   1. NlpPipeline (rule-based mapping)       │
│   2. RagService.search() — explanations     │
│      (NOT source data)                      │
│   3. SpecCompiler → ProjectSpec.spec_json   │
│   4. Materialize → Floor/Room rows          │
│                                             │
│ Response: mapping_run_id, spec_id,          │
│           citations[*], unresolved[*]       │
└──────┬──────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────┐
│ POST /api/v1/projects/{pid}/design-runs     │
│                                             │
│   1. compile_runtime_house_spec()           │
│   2. calculator orchestrator → CalcResult   │
│   3. BOQ builder → BOQItem + QuantityTrace  │
│                                             │
│ Response: design_run_id, input_snapshot     │
└──────┬──────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────┐
│ POST /api/v1/design-runs/{rid}/exports      │
│                                             │
│   1. ExportService.build_generator_input()  │
│   2. Per-format generator:                  │
│        - PDF: ReportLab direct              │
│        - XLSX: openpyxl direct              │
│        - DXF: ezdxf direct                  │
│   3. bim.exports row stores bytes + meta    │
│                                             │
│ Response: export_id, status, audit_tag      │
└──────┬──────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────┐
│ GET /api/v1/exports/{eid}/download          │
│                                             │
│ Returns: PDF / XLSX / DXF bytes             │
└─────────────────────────────────────────────┘
```

**Cross-cutting concerns:**

```
Auth:        require_project_access dependency (Wave 1 of prior refactor)
Lineage:     audit_tag = SCAFFOLD-RUN:{project_id}:{spec_v}:{run_id}:{export_id}
RAG corpus:  src/RAG Knowledge/* (file-based) + bim.rag_chunks (indexed)
Evidence:    scratch/acceptance-runs/{date}_{scenario}/
```

---

## 6. Sequencing & Dependencies

```
File 00 (this file)
   ↓ (read)
File 01 (lineage + scenarios)
   ↓ (used by all below)
   ┌───────────────────────────────┐
   ▼                               ▼
File 02 (semantic tests)      File 04 (RAG + encoding)
   ↓                               ↓
   └───────┬───────────────────────┘
           ▼
       File 03 (live acceptance + isolation)
           ↓
       File 05 (data pollution + governance)
           ↓
       File 06 (review packet evidence)
```

**Execution order for the next agent:**

```
Day 1-2:    Read all 6 files; understand the pipeline + assertions
Day 3-4:    Implement File 01 (lineage helper, fixture loader)
Day 5-7:    Implement File 02 (semantic tests per discipline)
Day 8-9:    Implement File 04 (RAG + encoding) — can parallel with 02
Day 10-12:  Implement File 03 (live acceptance)
Day 13-14:  Implement File 05 (data pollution)
Day 15:     Implement File 06 (review packet generator)
Day 16:     Run full suite; produce review packet
Day 17:     Verdict + handoff
```

**Critical dependencies:**

```
File 02 needs File 01's fixture loader and lineage helper
File 03 needs File 01's scenarios and File 02's parser patterns
File 05 needs File 03's live evidence patterns
File 06 needs ALL prior files (it documents what they produce)
```

---

## 7. Locked Decisions

The next agent must NOT re-litigate these. They are committed.

| # | Decision | Source |
|---|---|---|
| L1 | Scope = L1+L2 strong, L3 foundation only | นายท่าน confirmed 2026-05-20 |
| L2 | 6-file structure (not 1, not 12) | Master plan §2 |
| L3 | English-first test fixtures | นายท่าน earlier instruction |
| L4 | Test markers: `@current` (passes today) + `@future` (will fail until impl) | Wave 4 prior pattern |
| L5 | Evidence path: `scratch/acceptance-runs/{date}_{scenario}/` | Prior handoff §10 |
| L6 | Validator: `scratch/governance/validate_review_packet.ps1` | Prior handoff §10 |
| L7 | Source of truth = DB rows, NOT RAG, NOT response_text | Prior handoff §4 |
| L8 | DXF test level = "engineer time-saving" (openings + blocks, not wall joins) | นายท่าน confirmed |
| L9 | Document workflow recommendation = Hybrid (HTML for PDF, YAML for XLSX/DXF) | Omnia recommendation |
| L10 | User isolation tested for: Owner, Engineer, Contractor roles | Per refactor Wave 1 pattern |
| L11 | Data pollution = Level A + B + C (all 3) | นายท่าน confirmed |
| L12 | L3 in this handoff = checklist + framework, NOT implementation | นายท่าน confirmed |
| L13 | Audience = AI agent reader (parseable, not narrative) | นายท่าน confirmed |
| L14 | Preserve Phase 11B + Wave 1-4 refactor tests unchanged | Earlier locked |
| L15 | No mocking in live acceptance tests | Prior handoff §15 |

---

## 8. Pending Decisions

Resolve these before the relevant file's implementation begins.

| # | Decision | Blocking Wave | Recommended Default |
|---|---|---|---|
| P1 | Test account credentials in deployed env (real registration vs seeded user) | 03 (live) | Real registration with throwaway emails |
| P2 | Live tests run frequency (every commit, daily, on-demand) | 03 | On-demand + nightly (cost concern) |
| P3 | PDF/A compliance enforcement (mandatory or warning) | 02 | Warning for v1; mandatory for v2 |
| P4 | RAG embedding mode for production (none / deterministic / google) | 04 | Brief requests keyword search (`none`) through both adapters. Tests use `none` or the offline deterministic provider. Google is optional for explicit RAG requests. No production vector coverage is claimed. |
| P5 | Cleanup tenant after each test (delete vs soft-delete) | 05 | Soft-delete with TTL purge |
| P6 | Evidence retention period (7 days / 30 days / 90 days) | 06 | 30 days for non-prod, 7 years for prod audit |
| P7 | Whether to commit binary expected artifacts (PNG/PDF) to git | 06 | LFS for > 100KB; gitignored snapshots in evidence folder |

**Resolution protocol:**

```
When you reach the relevant wave, look up the pending decision.
If it's still pending, use the recommended default and FLAG it
in your PR description as "decision used default — review needed".
```

---

## 9. Acceptance Criteria (Project-Level)

The full handoff is "DONE" only when ALL of these are true.

### 9.1 Test Coverage

```
☐ 01_LINEAGE_AND_SCENARIO_MATRIX implemented:
   ☐ 6 baseline scenarios (A-F) execute end-to-end
   ☐ 8 orientation permutations execute
   ☐ 8 flag combinations execute
   ☐ Lineage helper asserts project_id → spec_id → run_id → export_id
   ☐ Fixture loader works
   ☐ Deterministic seeds verified (re-run produces identical artifacts)

☐ 02_DOCUMENT_SEMANTIC_TESTS implemented:
   ☐ PDF tests for all A/E/S/C disciplines (@current passing)
   ☐ XLSX tests with formula + price + WSFU/DFU
   ☐ DXF tests covering scale, layers, dimensions, openings, blocks, XDATA
   ☐ ZIP tests for manifest + checksum + audience policy
   ☐ English-first fixtures used
   ☐ Mojibake guard passes
   ☐ @future tests documented (DXF wall joins, AutoCAD round-trip)

☐ 03_LIVE_ACCEPTANCE_AND_ISOLATION implemented:
   ☐ Live Playwright suite runs against Cloud Run
   ☐ User A/B isolation passes for every project-scoped route
   ☐ Role-based access (Owner/Engineer/Contractor) verified
   ☐ Screenshots collected for /brief, /canvas, /documents
   ☐ HAR network log proves no mocks
   ☐ Engineer signoff happy path passes (L3 foundation)

☐ 04_RAG_AND_ENCODING_TESTS implemented:
   ☐ RAG citation relevance test passes
   ☐ Source path trace verified
   ☐ Embedding mode matches claim
   ☐ Mojibake guard runs
   ☐ English-first enforcement
   ☐ RAG corpus boundary test passes
   ☐ PDPA checklist documented (L3 foundation)

☐ 05_DATA_POLLUTION_AND_GOVERNANCE implemented:
   ☐ Test tenant isolation pattern in use everywhere
   ☐ Cleanup contract verified (no junk in test DB after run)
   ☐ Production safety rules enforced
   ☐ Rate limit awareness in tests
   ☐ Chaos checklist documented (L3 foundation)
   ☐ DR drill protocol documented (L3 foundation)

☐ 06_REVIEW_PACKET_TEMPLATE implemented:
   ☐ REVIEW_PACKET.md format defined
   ☐ lineage.json schema in use
   ☐ Fingerprint scheme implemented
   ☐ Validator script integration verified
   ☐ Evidence artifacts collected for at least 1 full scenario
```

### 9.2 Code Quality

```
☐ All new tests pass on @current marker
☐ All @future tests have clear rationale + tracking issue
☐ No flaky tests introduced (3 consecutive runs all pass)
☐ Test execution time < 30 min for full suite (excluding live)
☐ Test execution time < 10 min for live suite
☐ No Phase 11B test broken
☐ No Wave 1-4 refactor test broken
```

### 9.3 Evidence

```
☐ Review packet produced for canonical scenario (A)
☐ Validator script run on the packet → green
☐ Packet includes:
   ☐ lineage.json with all IDs
   ☐ Screenshots for /brief, /canvas, /documents
   ☐ HAR network log
   ☐ Parser outputs for PDF/XLSX/DXF/ZIP
   ☐ User A/B isolation proof
☐ Re-running the same scenario produces a packet with same content (modulo timestamps)
```

### 9.4 Documentation

```
☐ Each wave file's "Status: COMPLETE" header set
☐ Master plan §9 checked off
☐ Pending decisions §8 resolved or explicitly deferred
☐ Refactor recommendations (HTML/WeasyPrint, YAML config) documented in 02_*
☐ Handoff to next phase prepared
```

---

## 10. Evidence Layout

All test evidence lives at this path:

```
scratch/acceptance-runs/
    2026-05-{NN}_{scenario_id}/
        REVIEW_PACKET.md                ← entry point
        lineage.json                    ← all IDs + sha256 hashes
        network.har                     ← HTTP traffic log
        screenshots/
            brief.png
            canvas.png
            documents.png
            engineer_signoff.png
        artifacts/
            floor_plans.pdf
            load_schedule.xlsx
            structural_calc.pdf
            architecture_boq.xlsx
            site_plan.dxf
            owner_package.zip
            engineer_package.zip
            contractor_package.zip
        parser_outputs/
            pdf_text_extraction.json
            xlsx_workbook_dump.json
            dxf_entity_list.json
            zip_manifest.json
        verdict.json                    ← PASS / NEEDS_EVIDENCE / FAIL per criterion
```

### 10.1 Fingerprint

Every evidence folder has a fingerprint to prove what code produced it:

```json
{
  "scenario_id": "A",
  "scenario_name": "canonical_2f_3br_2bath_50sqwah_north",
  "run_at": "2026-05-20T14:30:00+07:00",
  "env": "production",
  "deployment_url": "https://scaffold-gateway-rc5mtgajza-as.a.run.app",
  "commit_sha": "abc123def456",
  "branch": "main",
  "test_user": "test_a_20260520_143000@throwaway.scaffold.dev",
  "scaffold_version": "v0.11.3",
  "fingerprint": "sha256:..."
}
```

### 10.2 Validator

```powershell
powershell -ExecutionPolicy Bypass `
    -File scratch\governance\validate_review_packet.ps1 `
    -PacketPath scratch\acceptance-runs\2026-05-20_A\REVIEW_PACKET.md `
    -Frontend -Backend -Documents
```

Exit code 0 = packet complete + valid.
Exit code non-zero = missing artifacts or schema mismatch.

---

## 11. CI vs CD vs Live Gating

Three different gates with different responsibilities. The next agent must respect the distinction.

### 11.1 CI Required (PR gate)

```
What blocks PR merge:
- Backend lint/type
- Backend unit tests
- Frontend lint/test/build
- @current semantic tests (this handoff's File 02)
- @current lineage tests (this handoff's File 01)
- Migration check

What does NOT block PR merge:
- @future tests
- Live tests
- Visual regression
- Performance tests
```

### 11.2 CD Deploy Gate

```
What blocks deploy:
- All CI Required must be green
- Backend-test-gate (real Postgres)
- Golden-test-gate
- Build + push images
- Canary deploy + health check
- Post-deploy smoke (existing live smoke tests)

What does NOT block deploy:
- Live acceptance tests (this handoff's File 03) — run AFTER deploy
- Evidence packet generation — run AFTER deploy
```

### 11.3 Live Acceptance Gate (post-deploy)

```
What runs after deploy:
- This handoff's File 03 (live Playwright)
- This handoff's File 06 (review packet generation)

What it produces:
- Evidence packet per scenario
- Verdict file (PASS / NEEDS_EVIDENCE / FAIL)
- Notification on FAIL or NEEDS_EVIDENCE
```

### 11.4 Where Each File's Tests Run

```
File 01 (lineage):           CI Required + Live (post-deploy)
File 02 (semantic):          CI Required (@current); Manual (@future)
File 03 (live acceptance):   Live only (post-deploy or on-demand)
File 04 (RAG + encoding):    CI Required + Live (post-deploy)
File 05 (data pollution):    CI Required (most) + Live (some)
File 06 (review packet):     Generates evidence; not a test itself
```

---

## 12. Test Markers

Use these consistently across all wave files.

### 12.1 Definitions

```python
@pytest.mark.current
    Test asserts behavior that should pass on current code.
    Used in CI Required.

@pytest.mark.future
    Test asserts behavior that should pass once a specific gap is closed.
    Runs in dev/staging; does NOT block CI or CD.
    Each @future test has a comment with the tracking issue and the gap.

@pytest.mark.live
    Test requires a live deployed environment (not local).
    Reads PLAYWRIGHT_BASE_URL or LIVE_API_URL.
    Runs only when env var present.

@pytest.mark.golden_fast
    Quick golden workflow (smoke; runs in <30s).
    Subset of full golden suite.

@pytest.mark.golden_full
    Full A/B/C/D/E/F scenario matrix.
    Runs in CD post-deploy and nightly.

@pytest.mark.isolation
    User A/B isolation test. Requires test tenant setup/teardown.

@pytest.mark.evidence
    Test that produces evidence artifacts to disk.
    Outputs land in scratch/acceptance-runs/.

@pytest.mark.flaky
    Known flaky test with a tracking issue. Allowed in CI with retry.
    Should be either fixed or removed within 30 days.
```

### 12.2 Usage Examples

```python
@pytest.mark.current
@pytest.mark.golden_fast
def test_canonical_scenario_a_brief_response(client, canonical_brief_a):
    """Scenario A: 2 floor 3 BR 2 bath 50 sq.wah north."""
    ...

@pytest.mark.future
def test_dxf_door_openings_are_present(canonical_run_a):
    """
    @future: DXF generator doesn't yet emit door openings.
    Tracking: GH issue #482.
    Gap: ezdxf_generator.py emits simplified room rectangles only.
    """
    ...

@pytest.mark.live
@pytest.mark.evidence
@pytest.mark.golden_full
def test_live_canonical_scenario_a(playwright_page, evidence_dir):
    """Live no-mock acceptance for canonical scenario."""
    ...

@pytest.mark.isolation
def test_user_b_cannot_access_user_a_exports(client, user_a, user_b, project_of_a):
    ...
```

---

## 13. How to Hand Off to Next Agent

### 13.1 Pre-Flight (do before touching code)

```
1. Pull latest main; ensure CI is green
2. Read this file (00_) end-to-end
3. Read 01_LINEAGE_AND_SCENARIO_MATRIX.md end-to-end (it's the foundation)
4. Open the wave file you're assigned
5. Re-read §7 (locked decisions) and §8 (pending decisions)
6. Verify your test environment:
   - Backend: cd src/backend; pytest --collect-only
   - Frontend: cd src/frontend; npm install
   - Playwright: npx playwright install
   - Live URL: env var LIVE_API_URL set
```

### 13.2 Per-Commit Discipline

```
1. One PR per wave file (do NOT mix waves)
2. Commit message prefix: "test(handoff-2026-05-20-wave-N): ..."
3. Each commit < 500 LOC where possible
4. Tests added in same PR as new helpers
5. @future tests have tracking issue link in docstring
6. No "fix lint" or "fix CI" merge commits
```

### 13.3 PR Description Template

```markdown
## Test Handoff Wave N — {wave name}

Handoff source: src/docs/reference/Refactor/0N_*.md

### Tests Added
- backend/tests/semantic/test_<name>.py (@current)
- backend/tests/semantic/test_<name>.py (@future) [tracks #issue]
- frontend/e2e/<name>.spec.ts (@live)

### Acceptance Criteria (per wave doc §N)
- [ ] Criterion 1
- [ ] Criterion 2
- [ ] ...

### Evidence
- scratch/acceptance-runs/2026-05-NN_test/ included if applicable

### Risks
- ...

### Rollback Plan
- This is test-only; revert PR if unexpected failures occur
```

### 13.4 Sign-Off

```
When your wave is complete:
1. All acceptance criteria checked in PR description
2. Master plan §9 updated (check off your wave's items)
3. Wave doc updated: "Status: COMPLETE"
4. Hand off to next agent with summary
5. Notify นายท่าน (project owner)
```

---

## 14. Risk Register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Live tests hit prod data accidentally | Low | Critical | Test tenant isolation + LIVE_API_URL must point to non-prod |
| R2 | Test users accumulate in deployed DB | High | Medium | Cleanup contract in File 05; nightly purge |
| R3 | @future tests get muted and forgotten | Medium | High | Quarterly review; each has tracking issue with owner |
| R4 | Evidence packets balloon storage | Medium | Low | Retention policy (30 days dev; archive prod) |
| R5 | Playwright tests flaky vs Cloud Run | High | Medium | Retry 3x with exponential backoff; mark @flaky if persistent |
| R6 | RAG corpus changes break citation tests | Medium | High | Pin RAG corpus version in CI; rebuild embeddings as separate workflow |
| R7 | English-first fixtures miss Thai-specific bugs | Medium | Medium | Mojibake guard in File 04 catches encoding issues |
| R8 | DXF construction-ready features arrive — @future tests need updating | Medium | Low | Quarterly review; promote @future → @current when impl lands |
| R9 | Cloud Run deploy URL changes mid-run | Low | Medium | Capture URL in fingerprint; abort run on URL drift |
| R10 | Test execution time > 30 min | Medium | Medium | Parallel execution; tag slow tests; isolate live to nightly |

---

## 15. Glossary

| Term | Meaning |
|---|---|
| **L1 / L2 / L3** | Test maturity levels — see §4 |
| **Lineage** | Chain of IDs: project_id → spec_id → run_id → export_id |
| **Source of truth** | DB rows. NOT RAG, NOT AI response_text. See §3 |
| **Canonical brief** | The reference brief used across all tests — see 01_* |
| **Scenario A-F** | Six baseline scenarios — see 01_* |
| **@current / @future** | Test markers — see §12 |
| **Mojibake** | Garbled text from encoding mismatch (e.g., Thai displayed as ��) |
| **Evidence packet** | Folder of artifacts proving "test ran" — see 06_* |
| **Fingerprint** | Hash + metadata identifying a specific test run |
| **Audit tag** | `SCAFFOLD-RUN:{pid}:{spec_v}:{rid}:{eid}` |
| **WSFU / DFU** | Water Supply Fixture Unit / Drainage Fixture Unit (sanitary) |
| **XDATA** | Extended Entity Data in DXF — carries object_id for round-trip |
| **PDPA** | Thailand Personal Data Protection Act |
| **DR** | Disaster Recovery |
| **Chaos** | Chaos engineering: deliberate failure injection |
| **IDOR** | Insecure Direct Object Reference (auth vulnerability class) |
| **Audience** | Owner / Engineer / Contractor (role for package gating) |
| **Mocks** | Test doubles. PROHIBITED in live acceptance. OK in unit tests |
| **Throwaway email** | Disposable test email; never reused |
| **Tenant** | User account + their data (isolated unit) |

---

## End of Master Plan

```
Next agent: open 01_LINEAGE_AND_SCENARIO_MATRIX.md
Then proceed in dependency order (see §6)

Questions? Ask นายท่าน (project owner).
Locked decisions (§7) are not negotiable in this handoff.
```
