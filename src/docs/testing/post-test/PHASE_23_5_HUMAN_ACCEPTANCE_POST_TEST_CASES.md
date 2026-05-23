# Phase 23.5 Human Acceptance Post-Test Cases

**Document:** `PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md`
**Status:** READY FOR IMPLEMENTATION
**Created:** 2026-05-22
**Audience:** Cipher, test implementer, live acceptance reviewer, human QA reviewer
**Parent:** `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md`

---

## 1. Purpose

These are the post-test cases that run after the normal pre-live gates and
after a deployed build exists. They are designed to catch false confidence:
CI/CD green, mocked browser checks, skipped current requirements, corrupt
downloads, missing DB source data, and review packets without real evidence.

Post-test acceptance is stricter than a green pipeline. A release passes only
when the product works through the real user loop and leaves evidence a human
reviewer can inspect later.

---

## 2. Required References

Read these before implementing or reviewing the post-test suite:

| Path | Why it matters |
|---|---|
| `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md` | Human-level interaction rules |
| `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` | Live proof and isolation protocol |
| `src/docs/governance/REVIEW_PACKET_CONTRACT.md` | Evidence packet contract |
| `src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md` | CAD/BIM layers, geometry conventions, and cross-document consistency |
| `src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md` | 21-document DoD scope |
| `src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md` | A6/A7/C4/X3 catalog requirements |
| `src/docs/reference/SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md` | PDF/XLSX/DXF/ZIP layout rules |
| `src/docs/reference/SCAFFOLD_TEST_HANDOFF_ADDENDUM_v1.1.md` | Semantic tests for new docs |

---

## 2.1 Strict Coverage Contract By Reference File

Every row below must resolve to `PASS`, `FAIL`, or `NEEDS_EVIDENCE` in
`coverage-matrix.json`. "Covered" means parsed artifact evidence, lineage,
source-data proof, and review-packet rows exist for the same run. A sentence in
`REVIEW_PACKET.md` without artifact-backed proof is not coverage.

| Reference file | Requirements pulled into post-test | Covering test cases | Blocking rule |
|---|---|---|---|
| `SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md` | X3/A6/A7/C4 layer/entity conventions, title/audit behavior, and A1/X3/A6/A7/C4/C1/C2 consistency | PT-DOC-003, PT-DOC-004, PT-DOC-005, PT-DOC-006, PT-DB-001, PT-LAYOUT-001, PT-TEST-001 | Text-only labels cannot satisfy geometry/layer requirements; missing source geometry is `FAIL` for current docs |
| `SCAFFOLD_DEFINITION_OF_DONE_v1.1.md` | All 21 documents for Scenario A, all current docs passing acceptance, strict review packet, and human/engineer signoff evidence | PT-DOC-001, PT-DOC-002, PT-DOC-003, PT-DOC-004, PT-DOC-005, PT-DOC-006, PT-PACKET-001, PT-MAN-001 | CI/CD green without 21-document current/future evidence is `NEEDS_EVIDENCE` or `FAIL`, never `PASS` |
| `SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md` | A6/A7/C4/X3 registry entries, filenames, dependencies, required source fields, and current/future classification | PT-DOC-001, PT-CAT-001, PT-DB-001, PT-PACKET-001 | Missing catalog/API surface for A6/A7/C4/X3 blocks acceptance even if files can be hand-generated |
| `SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md` | A3/A4 sheet sizes, title blocks, fonts/no mojibake, XLSX `_metadata`, ZIP `cover.pdf`, `manifest.json`, hashes, and audience folders | PT-DOC-002, PT-LAYOUT-001, PT-ZIP-001, PT-NEG-001 | Magic-byte checks alone are insufficient; parser-open, metadata, manifest, and layout evidence are required |
| `SCAFFOLD_TEST_HANDOFF_ADDENDUM_v1.1.md` | Current semantic tests for A6/A7/C4/X3, no placeholder pass, no skip-as-success, and cross-document semantic checks | PT-TEST-001, PT-DOC-003, PT-DOC-004, PT-DOC-005, PT-DOC-006, PT-NEG-001 | `pytest.skip("missing in run")`, empty `pass`, or "if present then check" cannot satisfy a current requirement |

---

## 3. Non-Negotiable Post-Test Invariants

| ID | Invariant | Blocking rule |
|---|---|---|
| PT-INV-01 | No mock live acceptance | No `page.route()` or fake API response in post-test live path |
| PT-INV-02 | No fake evidence | Screenshots, network snippets, hashes, and parsed file text must come from the same run |
| PT-INV-03 | No current skip | A `current` requirement missing from the product is a failure, not a skip |
| PT-INV-04 | No placeholder pass | Placeholder `pass`, empty assertions, and "if present then check" patterns cannot satisfy acceptance |
| PT-INV-05 | No CI-only acceptance | CI/CD green is prerequisite evidence only; post-test must verify the deployed product |
| PT-INV-06 | No DB-blind document acceptance | Geometry-heavy docs need source data proof before visual/PDF text acceptance |
| PT-INV-07 | No silent mojibake | Thai/English text must pass mojibake guards in UI, API JSON, PDF text, XLSX cells, DXF text, and ZIP manifest/readme |
| PT-INV-08 | No weak RAG citations | Source-backed RAG answers require non-empty citations with resolvable source metadata |
| PT-INV-09 | No package assumption | Single-export download proof does not prove audience ZIP packages |
| PT-INV-10 | Negative controls must fail | The suite must prove its own guards with known-bad samples |
| PT-INV-11 | Reference coverage must be traceable | Every current MUST/checklist item in the five v1.1/addendum references maps to a post-test case or explicit future rationale |

---

## 4. Evidence Output Contract

Each post-test run writes to:

```text
scratch/acceptance-runs/post-test-<yyyymmdd-hhmm>/
```

Required artifacts:

| Artifact | Required contents |
|---|---|
| `run-context.json` | commit SHA, CI run URL, deploy URLs, runner_name per job, test command, timestamp |
| `lineage.json` | project_id, spec_id, design_run_id, export_ids, package URLs |
| `screenshots/` | login/project/brief/canvas/documents/download states |
| `network/` | redacted request/response snippets for brief, canvas-data, exports, packages |
| `artifacts/` | downloaded PDF/XLSX/DXF/ZIP bytes or metadata if bytes are not retained |
| `artifact-index.json` | filename, document_code, audience, byte size, SHA-256, parser result |
| `coverage-matrix.json` | reference file, requirement id/section, test case, evidence artifact, verdict, rationale |
| `db-contract.json` | presence/absence of DB/source fields needed by A6/A7/C4/X3 |
| `negative-controls.json` | known-bad samples executed and confirmed failing |
| `REVIEW_PACKET.md` | rendered review packet for the run |
| `verdict.json` | PASS/FAIL/NEEDS_EVIDENCE with reasons |

Secrets and tokens must be redacted. Store names and IDs only.

---

## 5. Canonical Scenario

Use Scenario A unless the phase explicitly chooses a different fixture.

Human brief text:

```text
two-story detached house, 3 bedrooms, 2 bathrooms, facing north,
50 square wah lot, 2.5 million THB budget, owner wants solar-ready roof
```

Expected semantic facts:

| Field | Expected |
|---|---|
| floor_count | 2 |
| bedroom_count | 3 |
| bathroom_count | 2 |
| front_orientation | north |
| land_area_sqw | 50 |
| budget_thb | 2500000 |
| solar_ready | true or explicitly declined with reason |

---

## 6. Post-Test Cases

### PT-HUM-001: Real Frontend Entry And Auth

**Goal:** Prove the deployed frontend is a usable app, not a static placeholder
or storage listing.

**Steps:**
1. Open the deployed frontend root URL.
2. Assert HTML title/body identify SCAFFOLD and are not object-storage XML.
3. Register or log in with a real test account.
4. Save screenshot after authentication.

**Must fail if:**
- The root page is XML, bucket listing, blank, or login controls are unusable.
- Auth is bypassed by injecting local storage or fake tokens.

**Evidence:** `screenshots/01_frontend-root.png`, `network/auth.json`.

### PT-HUM-002: Brief To Structured Model With Strict RAG Evidence

**Goal:** Prove a human brief creates a meaningful project/spec with honest
source handling.

**Steps:**
1. Create a project from the UI.
2. Submit the canonical brief through the visible composer.
3. Assert the UI response mentions the expected semantic facts.
4. Capture backend response snippets for spec/mapping/brief result.
5. If RAG citations are returned, assert they are non-empty, curated, and
   include source metadata. If RAG is configured as required for the route,
   absence of citations is a failure.

**Must fail if:**
- The result is generic text without the expected facts.
- Citations are empty, fake, or point to user uploads/test data.
- Thai/English response text contains mojibake markers.

**Evidence:** `screenshots/02_brief-result.png`, `network/brief.json`,
`lineage.json`.

### PT-HUM-003: Canvas Is Human-Visible And Semantically Consistent

**Goal:** Prove the canvas displays a real drawing derived from the brief.

**Steps:**
1. Navigate from Brief to Canvas via UI.
2. Assert canvas/page is visible, enabled, and not covered by overlays.
3. Run a non-blank pixel check on the drawing region.
4. Assert visible labels/floor controls indicate two floors and room labels.
5. Save full-page and canvas-cropped screenshots.

**Must fail if:**
- Canvas is blank or only a placeholder.
- Labels/floor count disagree with the brief.
- The drawing is clipped, hidden, or unreadable.

**Evidence:** `screenshots/03_canvas-full.png`,
`screenshots/03_canvas-crop.png`, `network/canvas-data.json`.

### PT-DOC-001: 21-Document Catalog And Current/Future Contract

**Goal:** Prevent false green from testing only the old 16-document surface.

**Steps:**
1. Query the live document catalog/API surface.
2. Build a table for A1-A7, E1-E5, C1-C4, S1-S3, X1-X3.
3. Mark each row `current`, `future`, or `missing`.
4. Fail if any DoD v1.1 document is claimed current but not generatable.
5. Fail if A6/A7/C4/X3 tests skip instead of returning explicit
   `FAIL` or `NEEDS_EVIDENCE`.

**Must fail if:**
- The system reports acceptance while any required current document is absent.
- The run still only proves the old 16-document set.

**Evidence:** `artifact-index.json`, `verdict.json`.

### PT-DOC-002: Single-Export File-Open Proof

**Goal:** Prove generated files open and contain expected content.

**Steps:**
1. Generate and download each current document through UI/API lineage.
2. Verify magic bytes and parser open:
   - PDF starts with `%PDF` and text extracts.
   - XLSX starts with `PK` and opens with workbook parser.
   - DXF includes AC1024/R2010-compatible header and parses with ezdxf.
3. Verify no mojibake in extractable text.
4. Verify artifact SHA-256 and byte size are recorded.

**Must fail if:**
- Any current artifact is zero-byte, corrupt, unreadable, or semantically empty.
- The test checks magic bytes only but not parser/text content.

**Evidence:** `artifacts/`, `artifact-index.json`.

### PT-DOC-003: A6 Building Sections Acceptance

**Goal:** Prove A6 is not a text-only fake section sheet.

**Steps:**
1. Confirm section source data exists: section_id, start/end points, cut
   direction, floor elevations, wall thickness, foundation reference, roof
   reference.
2. Generate A6 sections.
3. Assert at least A-A and B-B exist or the run fails with missing evidence.
4. Parse PDF text for section IDs, FFL labels, ceiling heights, wall thickness,
   ground line, foundation, and roof structure.
5. Cross-check A1 contains matching section markers.

**Must fail if:**
- DB/model has no section-line data and the document is still marked current.
- A6 passes with generic labels only.

**Evidence:** `db-contract.json`, `artifacts/A6_*`, `network/exports-a6.json`.

### PT-DOC-004: A7 Roof Plan Acceptance

**Goal:** Prove the roof plan is generated from roof/footprint data.

**Steps:**
1. Confirm source data for roof type, slope, outline, material, drainage, and
   solar zone when solar-ready is requested.
2. Generate A7.
3. Assert PDF text/metadata includes roof type, slope ratio/arrow text,
   material, gutter/downspout/drainage, scale, north arrow, and audit tag.
4. Cross-check roof outline source matches the top-floor/A1 footprint.

**Must fail if:**
- Roof data is absent but A7 is accepted as current.
- Solar-ready request disappears without explicit rationale.

**Evidence:** `db-contract.json`, `artifacts/A7_*`.

### PT-DOC-005: C4 Foundation Plan Acceptance

**Goal:** Prove foundation output is backed by structural and soil data.

**Steps:**
1. Confirm source data for column/grid locations, footing tags/sizes, grade
   beams, soil type, bearing capacity, foundation depth, and engineer notes.
2. Generate C4.
3. Parse PDF for footing schedule, footing tags, soil/bearing block, engineer
   supervision note, and audit tag.
4. Cross-check C4 footing count/sizes against C1 column load assumptions and
   C2 rebar schedule references when available.

**Must fail if:**
- Soil/bearing values are missing or appear as unsupported guesses.
- C4 is accepted without footing/source data.

**Evidence:** `db-contract.json`, `artifacts/C4_*`.

### PT-DOC-006: X3 Site Plan Acceptance

**Goal:** Prove site layout is legal-context aware and source-backed.

**Steps:**
1. Confirm source data for lot boundary/dimensions, road frontage, building
   footprint, setbacks, utilities, FAR/coverage, and orientation.
2. Generate X3.
3. Parse PDF for lot boundary labels, building footprint, four setback values,
   driveway/access, utility points, north arrow, FAR/coverage, and audit tag.
4. Verify setbacks meet configured legal minimums for the scenario.

**Must fail if:**
- Only `land_area_sqw` exists without lot polygon/dimensions and X3 is accepted.
- Front/side/rear setbacks contradict the current legal/default contract.

**Evidence:** `db-contract.json`, `artifacts/X3_*`.

### PT-CAT-001: Catalog Registry And Filename Contract

**Goal:** Prove the live catalog implements the v1.1/v2 document scope, not an
old document list with manually attached files.

**Steps:**
1. Query the live document catalog/API and UI Documents page.
2. Assert A6, A7, C4, and X3 are present with stable document codes, labels,
   expected output formats, audience visibility, and current/future state.
3. Generate or request each current new document and assert filenames match the
   catalog addendum pattern:
   - `A6_section_<section_id>_<project_id_short>.pdf`
   - `A7_roof_plan_<project_id_short>.pdf`
   - `C4_foundation_plan_<project_id_short>.pdf`
   - `X3_site_plan_<project_id_short>.pdf`
4. Record dependency/source-field availability for each document.
5. Write one `coverage-matrix.json` row per catalog addendum section.

**Must fail if:**
- A6/A7/C4/X3 are absent from the live catalog but the release is marked
  accepted.
- A document is downloadable only by hardcoded URL and not discoverable through
  the product catalog.
- Filename, document code, or audience routing disagrees with the catalog.

**Evidence:** `network/document-catalog.json`, `artifact-index.json`,
`coverage-matrix.json`.

### PT-LAYOUT-001: Layout Specification And Package Structure

**Goal:** Prove generated artifacts follow the layout specification, not just
valid file extensions.

**Steps:**
1. For every current PDF, parse page sizes/orientation and assert A6, A7, C4,
   and X3 are A3 landscape unless explicitly documented otherwise.
2. Parse extractable text for title block fields, scale, north arrow where
   applicable, audit tag, drawing code, and no mojibake.
3. For current XLSX outputs, open workbooks and assert required sheets plus a
   hidden `_metadata` sheet with provenance/audit values.
4. For current DXF outputs, parse layers/styles and assert standard text style,
   units, title/audit entities, and no geometry on forbidden placeholder layers.
5. For ZIP packages, assert `cover.pdf`, `manifest.json`, SHA-256 values,
   audience folders, and manifest entries match actual bytes.

**Must fail if:**
- The test only checks `%PDF`, `PK`, or `AC1024` without parsing content.
- `_metadata`, manifest hashes, title blocks, or audience folders are missing.
- Thai/English text extracts as mojibake.

**Evidence:** `artifact-index.json`, `artifacts/*`, `coverage-matrix.json`.

### PT-DB-001: Geometry Source Data Contract

**Goal:** Prevent geometry-heavy documents from passing when the database/model
does not contain the data needed to generate them honestly.

**Steps:**
1. Inspect live API/model responses used by the generator and write
   `db-contract.json`.
2. For A6, require section line points/direction, floor elevations, wall
   thickness, roof reference, and foundation reference.
3. For A7, require top-floor footprint, roof type, slope, drainage path,
   material, and solar-ready handling when requested.
4. For C4, require column/grid locations, footing tags/sizes, grade beams, soil
   type or explicit unavailable rationale, bearing capacity, and engineer note.
5. For X3, require lot boundary/dimensions, road frontage, building footprint,
   setbacks, utilities, orientation, and FAR/coverage values or explicit
   unavailable rationale.
6. Fail current documents when required source fields are absent; only future
   documents may carry explicit rationale.

**Must fail if:**
- A current A6/A7/C4/X3 document is accepted from guessed/default geometry.
- The generator fabricates engineering/legal values without a source field or
  declared provisional status.
- DB gaps are hidden in the review packet instead of becoming `FAIL` or
  `NEEDS_EVIDENCE`.

**Evidence:** `db-contract.json`, `network/model-source-data.json`,
`coverage-matrix.json`.

### PT-TEST-001: Handoff Test-Quality Gate

**Goal:** Prove the test suite itself obeys the handoff addendum and cannot
greenwash current requirements.

**Steps:**
1. Scan current semantic tests for A6, A7, C4, X3, catalog, layout, package,
   lineage, RAG, encoding, and isolation requirements.
2. Fail any `@pytest.mark.current` test that uses placeholder `pass`, empty
   assertions, broad `pytest.skip`, or "if output exists then check" logic.
3. Require explicit `@future` rationale for unsupported DB/model capabilities.
4. Require negative controls for corrupt files, mojibake, missing citations,
   missing documents, and cross-account leakage.
5. Write `coverage-matrix.json` rows mapping handoff addendum test classes to
   implemented post-test cases.

**Must fail if:**
- A current requirement can disappear by not being generated.
- The test passes without opening/parsing the artifact.
- Future classification has no reason, owner, or unblock condition.

**Evidence:** `coverage-matrix.json`, `negative-controls.json`,
`verdict.json`.

### PT-ZIP-001: Audience ZIP Package Proof

**Goal:** Prove owner, engineer, and contractor package downloads are valid
products, not inferred from single-export checks.

**Steps:**
1. Download `owner.zip`, `engineer.zip`, and `contractor.zip` when authorized.
2. Open each with zip parser.
3. Assert `cover.pdf`, `manifest.json`, expected audience folders, expected
   document set, SHA-256 per file, byte sizes, audit tags, and no forbidden
   cross-audience leakage.
4. Assert unauthorized roles cannot download other audience packages.

**Must fail if:**
- Package has no manifest/cover when the layout spec requires them.
- Owner package includes engineer-only details.
- Contractor package bypasses signoff lock.

**Evidence:** `artifacts/*zip`, `artifact-index.json`, `network/packages.json`.

### PT-ISO-001: User A/B Isolation From UI To Download

**Goal:** Prove user isolation across project, canvas, exports, preview, and
package downloads.

**Steps:**
1. User A creates a project and generates at least one artifact.
2. User B logs in through UI.
3. User B attempts direct URLs/API calls for User A project, canvas-data,
   export download, preview, and packages.
4. Assert 401/403/404 and no leaked bytes/content.

**Must fail if:**
- User B can list, preview, or download User A data.
- Error body leaks private project metadata.

**Evidence:** `network/isolation.json`, `screenshots/isolation-denied.png`.

### PT-NEG-001: Guardrail Negative Controls

**Goal:** Prove the test harness fails on bad evidence.

**Steps:**
1. Feed known mojibake text to the text guard and assert it fails.
2. Feed corrupt PDF/XLSX/DXF/ZIP bytes to file-open guards and assert failures.
3. Feed a fake citation source path outside curated knowledge and assert failure.
4. Remove one required current document from an in-memory manifest and assert
   the 21-doc guard fails.
5. Attempt a fake cross-account download and assert the isolation guard fails
   if bytes are returned.

**Must fail if:**
- Any known-bad sample passes.

**Evidence:** `negative-controls.json`.

### PT-RUN-001: CI/CD And Runner Evidence Is Attached

**Goal:** Prove where the post-test ran and prevent "green but unassigned"
reports.

**Steps:**
1. Capture CI run ID, workflow name, job IDs, job conclusions, and runner_name.
2. Include post-deploy job assignment. If a job was skipped, record `skipped`
   and do not claim runner evidence for it.
3. Link the post-test evidence directory to the CI/CD run.

**Must fail if:**
- Post-deploy tests are claimed but the job was skipped/not assigned.
- Runner proof comes only from local runner service status.

**Evidence:** `run-context.json`.

### PT-PACKET-001: Review Packet Strict Validator

**Goal:** Make the post-test result reviewable and enforceable.

**Steps:**
1. Build `REVIEW_PACKET.md` from the same evidence directory.
2. Include acceptance contract, requirements matrix, lineage, runtime evidence,
   visual evidence, file-open evidence, isolation evidence, known risks, and
   verdict.
3. Run `scratch/governance/validate_review_packet.ps1 -Strict`.
4. Store validator command, exit code, stdout/stderr summary, and verdict.

**Must fail if:**
- Strict validator fails.
- The packet says PASS while any current requirement is missing evidence.

**Evidence:** `REVIEW_PACKET.md`, `verdict.json`.

### PT-MAN-001: Human Reviewer Checklist

**Goal:** Keep a human-visible final check for the flows automation cannot
fully judge.

**Steps:**
1. Print or render the manual checklist from the parent document.
2. Human reviewer opens screenshots and downloaded artifacts.
3. Human reviewer signs GO/NO-GO with failed critical items listed.

**Must fail if:**
- Any CRITICAL manual item is failed or left blank.

**Evidence:** `manual-review.md` or signed checklist scan/photo metadata.

---

## 7. Suggested Execution Order

1. Fast local gates: lint/type/unit/static current tests.
2. Deploy/CD gate: produce live URLs and CI run IDs.
3. Post-test live UI journey: PT-HUM-001 through PT-HUM-003.
4. Reference coverage proof: PT-DOC-001 through PT-TEST-001.
5. Document and package proof: PT-DOC-002 through PT-ZIP-001.
6. Trust-layer proof: PT-ISO-001, PT-NEG-001, PT-RUN-001.
7. Review packet: PT-PACKET-001.
8. Human reviewer: PT-MAN-001.

Do not run post-test as a replacement for pre-live tests. It is a release
evidence bridge.

---

## 8. Implementation Targets

Expected code/test landing zones when this packet is implemented:

| Target | Purpose |
|---|---|
| `src/frontend/e2e/live-integration.spec.ts` | UI-driven live journey and screenshots |
| `scratch/test_live_file_open_artifacts.py` | Live file-open, package, RAG, and negative controls |
| `src/backend/tests/golden/test_live_acceptance_test_contracts.py` | Static guard against weak/mocked live tests |
| `src/backend/tests/semantic/` | Current semantic proof for generated docs |
| `src/backend/tests/semantic/test_future_document_quality.py` | Explicit future cases with rationale |
| `scratch/acceptance-runs/` | Generated post-test evidence only |
| `scratch/acceptance-runs/<run>/coverage-matrix.json` | Machine-readable trace from five v1.1/addendum references to evidence |

---

## 9. Commands

Recommended command shapes after implementation:

```powershell
py -3 -m pytest src/backend/tests/golden -m golden_fast -q
py -3 -m pytest src/backend/tests/semantic -m current -q
py -3 -m pytest scratch/test_live_file_open_artifacts.py -q
cd src/frontend
$env:SCAFFOLD_LIVE_E2E = "1"
$env:PLAYWRIGHT_BASE_URL = "<deployed frontend URL>"
npm exec -- playwright test e2e/live-integration.spec.ts --project=chromium
cd ../..
powershell -ExecutionPolicy Bypass -File scratch/governance/validate_review_packet.ps1 -Strict -PacketPath scratch/acceptance-runs/<run>/REVIEW_PACKET.md
```

Replace `<deployed frontend URL>` and `<run>` with real values from the active
deployment and evidence directory. Do not commit secrets or raw tokens.

---

## 10. Final Gate

Post-test verdict rules:

| Verdict | Meaning |
|---|---|
| PASS | All current cases pass, strict review packet passes, human critical checklist passes |
| FAIL | Product behavior is wrong, unsafe, corrupt, inaccessible, or inconsistent |
| NEEDS_EVIDENCE | Product may work, but required proof is missing or incomplete |

`PASS` also requires `coverage-matrix.json` to contain no missing current rows
for the five v1.1/addendum reference files listed in section 2.1.

No release should be called accepted from `NEEDS_EVIDENCE`.
