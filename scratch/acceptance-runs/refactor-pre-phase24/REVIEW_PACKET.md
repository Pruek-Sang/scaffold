# Refactor Wave 1-4 Review Packet — Pre-Phase 24

## Task Identity

| Field | Value |
|---|---|
| Task | Refactor Wave 1-4: Auth Guard, Data Contract, Frontend Refactor, Semantic Tests |
| Phase | Pre-Phase 24 Refactor |
| Worker | Cipher (GLM-5.1) + deepseek-coder (implementation) |
| Timestamp | 2026-05-20T11:00:00Z |
| Target subsystem | Backend auth, Backend data contract, Frontend UI, Semantic artifact tests |
| Branch | main |
| HEAD | 841c71a |
| CI status | CI Required run 26158184643: SUCCESS (all 11 jobs green) |
| CD status | CD Deploy run 26158774222: SUCCESS (9/9 jobs green incl. build-push, deploy, post-deploy-smoke) |

## Authority References

1. `AGENTS.md` — Agent Constitution, file placement, review gates
2. `src/docs/governance/REVIEW_PACKET_CONTRACT.md` — This packet's format contract
3. `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` — Live acceptance rules
4. `src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md` — Refactor wave definitions
5. `src/docs/reference/Refactor/01_WAVE1_AUTH_GUARD.md` — Wave 1 plan
6. `src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md` — Wave 2 plan
7. `src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md` — Wave 3 plan
8. `src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt` — Wave 4 plan
9. `src/docs/reference/Refactor/2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md` — Wiring overlay
10. `src/docs/reference/Refactor/2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md` — Compatibility gate

## Acceptance Contract

### Wave 1 — Auth Guard
| ID | Requirement | Level |
|---|---|---|
| R1 | require_project_access guards project-scoped routes | MUST |
| R2 | require_design_run_access guards design_run child routes | MUST |
| R3 | require_export_access guards export child routes | MUST |
| R4 | User A cannot see User B project/export/design-run resources (IDOR) | MUST |
| R5 | 403 returned for unauthorized access, not 500 | MUST |
| R6 | No db.query usage — AsyncSession + SQLAlchemy select style only | MUST |

### Wave 2 — Data Contract
| ID | Requirement | Level |
|---|---|---|
| R7 | Migration 019 adds provenance columns to Floor/Room/Export/DesignRun | MUST |
| R8 | compile_runtime_house_spec() produces RuntimeHouseSpec with provenance | MUST |
| R9 | materialize_brief_to_rooms() creates Floor/Room from brief spec | MUST |
| R10 | Brief endpoint calls materialization after spec generation | MUST |
| R11 | Canvas returns empty DTO (not 404) when no floors | MUST |
| R12 | Design runs use compile_runtime_house_spec() + to_calculator_payload() | MUST |
| R13 | No silent projects.items[0] fallback in backend | MUST |

### Wave 3 — Frontend Refactor
| ID | Requirement | Level |
|---|---|---|
| R14 | No silent projects.items[0] fallback in frontend | MUST |
| R15 | Flat routes /brief /canvas /documents show ProjectPickerPage | MUST |
| R16 | ProjectPickerPage has Thai UI text and Thai ARIA labels | MUST |
| R17 | ProjectPickerPage is lazy-loaded | MUST |
| R18 | projectId prop is required (not optional) on BriefChat, CanvasPage, DocumentsPage | MUST |
| R19 | apiRequest paths must NOT include /api/v1 | MUST |
| R20 | BriefChat decomposition (865→6 modules) | SHOULD |
| R21 | DocumentsPage decomposition (606→5 modules) | SHOULD |
| R22 | CSS scoping (global→module) | SHOULD |
| R23 | No horizontal scroll at desktop, 1024px, mobile | SHOULD |

### Wave 4 — Semantic Tests
| ID | Requirement | Level |
|---|---|---|
| R24 | PDF opens with parser and extractable text contains project/spec values | MUST |
| R25 | XLSX opens with openpyxl and contains room/program rows | MUST |
| R26 | DXF opens with ezdxf and contains expected layers/text | MUST |
| R27 | ZIP opens and manifest matches audience rules | MUST |
| R28 | Missing required artifact = FAIL, not pytest.skip | MUST |
| R29 | Account isolation proof: User A cannot see User B artifacts | MUST |

### Non-Goals
| ID | Requirement | Level |
|---|---|---|
| NG1 | No Phase 22/23 deploy/security/canary file modifications | NON_GOAL |
| NG2 | No i18n string extraction (deferred per Wave 3 plan) | NON_GOAL |
| NG3 | No visual changes to existing pages | NON_GOAL |

## Changed Files

| Path | Change Type | Owner Scope | Reason |
|---|---|---|---|
| `src/backend/app/security/project_access.py` | Modified | Wave 1 | Auth guard functions |
| `src/backend/app/schemas/runtime_house_spec.py` | Created | Wave 2 | Pydantic schema |
| `src/backend/app/services/runtime_spec.py` | Created | Wave 2 | Spec adapter |
| `src/backend/app/services/brief_materialization.py` | Created | Wave 2 | Materialization service |
| `src/backend/app/models/bim_core.py` | Modified | Wave 2 | Floor/Room model updates |
| `src/backend/app/models/run_results.py` | Modified | Wave 2 | DesignRun +assumptions |
| `src/backend/app/models/drawing_export.py` | Modified | Wave 2 | Export +scope, +room_id |
| `src/backend/app/api/brief.py` | Modified | Wave 2 | Wire materialization |
| `src/backend/app/api/canvas.py` | Modified | Wave 2 | Empty DTO instead of 404 |
| `src/backend/app/services/design_runs.py` | Modified | Wave 2 | Use runtime_spec adapter |
| `src/database/migrations/versions/019_room_provenance.py` | Created | Wave 2 | Provenance migration |
| `src/backend/tests/test_child_resource_access.py` | Created | Wave 1 | 11 IDOR tests |
| `src/backend/tests/services/test_runtime_spec.py` | Created | Wave 2 | 4 unit tests |
| `src/backend/tests/services/test_brief_materialization.py` | Created | Wave 2 | 4 integration tests |
| `src/backend/tests/api/test_design_runs.py` | Modified | Wave 2 | Mock fixture updates |
| `src/frontend/src/components/ProjectPickerPage.tsx` | Created | Wave 3 | Project picker component |
| `src/frontend/src/components/ProjectPickerPage.test.tsx` | Created | Wave 3 | 5 unit tests |
| `src/frontend/src/App.tsx` | Modified | Wave 3 | Route changes + lazy load |
| `src/frontend/src/components/BriefMode/BriefChat.tsx` | Modified | Wave 3 | Remove fallback |
| `src/frontend/src/components/Canvas2D/CanvasPage.tsx` | Modified | Wave 3 | Remove fallback |
| `src/frontend/src/components/DocumentsPage.tsx` | Modified | Wave 3 | Remove fallback |
| `.github/workflows/ci-required.yml` | Modified | CI fix | buildx network=host |
| `.github/workflows/ci-cd.yml` | Modified | CD fix | buildx network=host + smoke test retries |
| `src/frontend/src/components/BriefMode/briefMappingAdapter.ts` | Created | Wave 3 | Pure parsing functions (368 LOC) |
| `src/frontend/src/components/BriefMode/useBriefConversation.ts` | Created | Wave 3 | State + API hook (359 LOC) |
| `src/frontend/src/components/BriefMode/BriefComposer.tsx` | Created | Wave 3 | Message input (54 LOC) |
| `src/frontend/src/components/BriefMode/BriefPreviewPanel.tsx` | Created | Wave 3 | Preview aside (91 LOC) |
| `src/frontend/src/components/BriefMode/LiveStatsPanel.tsx` | Created | Wave 3 | Stats panel (58 LOC) |
| `src/frontend/src/components/BriefMode/MiniFloorPlan.tsx` | Created | Wave 3 | Mini floor plan (49 LOC) |
| `src/frontend/src/components/documentsCatalog.ts` | Created | Wave 3 | Types + static data (168 LOC) |
| `src/frontend/src/components/useDocumentsQuery.ts` | Created | Wave 3 | React Query hooks (96 LOC) |
| `src/frontend/src/components/DocumentCard.tsx` | Created | Wave 3 | Card component (55 LOC) |
| `src/frontend/src/components/DocumentRunSummary.tsx` | Created | Wave 3 | Summary header (37 LOC) |
| `src/frontend/src/components/DocumentPreviewModal.tsx` | Created | Wave 3 | Preview modal (192 LOC) |
| `src/backend/tests/semantic/test_pdf_content.py` | Created | Wave 4 | PDF semantic tests (260 LOC) |
| `src/backend/tests/semantic/test_xlsx_content.py` | Created | Wave 4 | XLSX semantic tests (211 LOC) |
| `src/backend/tests/semantic/test_dxf_content.py` | Created | Wave 4 | DXF semantic tests (227 LOC) |
| `src/backend/tests/semantic/test_zip_manifest.py` | Created | Wave 4 | ZIP manifest tests (465 LOC) |
| `src/backend/tests/semantic/conftest.py` | Created | Wave 4 | Shared semantic fixtures |
| `src/backend/tests/semantic/fixtures/__init__.py` | Created | Wave 4 | Fixture loader helpers |
| `src/backend/tests/fixtures/canonical_brief.json` | Created | Wave 4 | Golden brief fixture |
| `src/backend/app/services/package_bundles.py` | Modified | Wave 4 | Remove phantom export codes |
| `src/backend/app/services/design_runs.py` | Modified | Wave 4 | BOQ FK resolution + timezone fix |
| `src/backend/tests/unit/test_wave_2_3_contract_helpers.py` | Modified | Wave 4 | Engineer code count 19→16 |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | `src/backend/app/security/project_access.py:require_project_access` | CI test-backend SUCCESS, test_child_resource_access.py 11 tests | PASS | none |
| R2 | MUST | `src/backend/app/security/project_access.py:require_design_run_access` | CI test-backend SUCCESS | PASS | none |
| R3 | MUST | `src/backend/app/security/project_access.py:require_export_access` | CI test-backend SUCCESS | PASS | none |
| R4 | MUST | test_child_resource_access.py — IDOR scenarios | CI test-backend SUCCESS (run 26126593574) | PASS | none |
| R5 | MUST | test_child_resource_access.py — asserts 403 | CI test-backend SUCCESS | PASS | none |
| R6 | MUST | All backend code uses AsyncSession + select() | Code review verified, no db.query in codebase | PASS | none |
| R7 | MUST | `019_room_provenance.py` migration | CI check-migrations SUCCESS (run 26126593574) | PASS | none |
| R8 | MUST | `runtime_spec.py:compile_runtime_house_spec()` | test_runtime_spec.py 4 tests, CI test-backend SUCCESS | PASS | none |
| R9 | MUST | `brief_materialization.py:materialize_brief_to_rooms()` | test_brief_materialization.py 4 tests, CI test-backend SUCCESS | PASS | none |
| R10 | MUST | `app/api/brief.py` calls materialize_brief_to_rooms() | Code review verified, CI test-backend SUCCESS | PASS | none |
| R11 | MUST | `app/api/canvas.py` returns empty CanvasDataDTO | Code review verified, CI test-backend SUCCESS | PASS | none |
| R12 | MUST | `app/services/design_runs.py` uses compile_runtime_house_spec | Code review verified, CI test-backend SUCCESS | PASS | none |
| R13 | MUST | No silent fallback in backend | grep verified: no `projects.items[0]` in backend | PASS | none |
| R14 | MUST | No silent fallback in frontend | grep verified: no `projects.items[0]` in frontend | PASS | none |
| R15 | MUST | ProjectPickerPage renders on flat routes | App.tsx PageContent switch verified, CI test-frontend SUCCESS | PASS | none |
| R16 | MUST | Thai UI + ARIA labels | ProjectPickerPage.tsx verified, GPT review PASS | PASS | none |
| R17 | MUST | React.lazy() in App.tsx L66-70 | Code verified, CI lint-frontend SUCCESS | PASS | none |
| R18 | MUST | projectId: string (required) in BriefChat, CanvasPage, DocumentsPage | TypeScript tsc --noEmit clean | PASS | none |
| R19 | MUST | scaffoldApi.ts apiRequest adds /api/v1 internally | scaffoldApi.contract.test.ts verifies no double prefix | PASS | none |
| R20 | SHOULD | BriefChat decomposition 902→144 LOC + 6 modules | tsc clean, vitest 21/21 pass, CI test-frontend SUCCESS | PASS | none |
| R21 | SHOULD | DocumentsPage decomposition 621→120 LOC + 5 modules | tsc clean, vitest 21/21 pass, CI test-frontend SUCCESS | PASS | none |
| R22 | SHOULD | CSS scoping deferred — class names already specific | No collision risk found, `.brief-mini-plan-card` etc. | DEFERRED | Low risk, no collision |
| R23 | SHOULD | No horizontal scroll | No Playwright screenshots captured | NEEDS_EVIDENCE | Playwright tests not run |
| R24 | MUST | PDF parser tests (test_pdf_content.py 260 LOC) | CD backend-test-gate run 26158774222 SUCCESS | PASS | none |
| R25 | MUST | XLSX openpyxl tests (test_xlsx_content.py 211 LOC) | CD backend-test-gate run 26158774222 SUCCESS | PASS | none |
| R26 | MUST | DXF ezdxf tests (test_dxf_content.py 227 LOC) | CD backend-test-gate run 26158774222 SUCCESS | PASS | none |
| R27 | MUST | ZIP manifest tests (test_zip_manifest.py 465 LOC) | CD backend-test-gate run 26158774222 SUCCESS | PASS | none |
| R28 | MUST | No pytest.skip for required artifacts — all converted to pytest.fail | grep verified: no pytest.skip in semantic/ directory | PASS | none |
| R29 | MUST | Account isolation proof | test_child_resource_access.py 11 IDOR tests, CD SUCCESS | PASS | none |

## Verification Log

| Command | CWD | Exit Code | Summary |
|---|---|---|---|
| `git push origin main` | D:\Linux_Work\SCAFFOLD | 0 | Pushed commit 841c71a |
| CI Required run 26158184643 | GitHub Actions | 0 | All 11 jobs SUCCESS |
| CD Deploy run 26158774222 | GitHub Actions | 0 | All 9/9 jobs SUCCESS (build-push+deploy+post-deploy-smoke GREEN) |
| `cd src/frontend && npm run lint` | src/frontend | 0 | ESLint clean |
| `cd src/frontend && npm run format:check` | src/frontend | 0 | Prettier clean |
| `cd src/frontend && npx vitest run` | src/frontend | 0 | 21/21 tests pass (7 files) |
| `cd src/frontend && npx tsc --noEmit` | src/frontend | 0 | TypeScript clean |
| `py -3 -m ruff check src/backend/` | D:\Linux_Work\SCAFFOLD | 0 | Ruff lint clean |
| CD backend-test-gate | GitHub Actions | 0 | 1116 passed + 23 semantic tests in 370s |

## Visual And Runtime Evidence

### Backend Auth (Wave 1)
- **Auth ownership proof:** test_child_resource_access.py — 11 IDOR tests covering:
  - User cannot access other user's project (403)
  - User cannot access other user's design_run (403)
  - User cannot access other user's export (403)
  - NotFound scenarios return 404 (not 500)
- **CI evidence:** test-backend job SUCCESS in run 26126593574

### Backend Data Contract (Wave 2)
- **Materialization proof:** test_brief_materialization.py — 4 integration tests
- **Runtime spec proof:** test_runtime_spec.py — 4 unit tests with canonical nested format
- **CI evidence:** test-backend job SUCCESS in run 26126593574

### Frontend Route Refactor (Wave 3 Part 1)
- **Route proof:** App.tsx PageContent switch renders ProjectPickerPage when no projectId
- **Component proof:** ProjectPickerPage.test.tsx — 5 tests (list, nav, empty, loading, error)
- **Lazy load proof:** `const ProjectPickerPage = lazy(() => import(...))` in App.tsx L66
- **CI evidence:** lint-frontend SUCCESS, test-frontend SUCCESS in run 26158184643

### Frontend Decomposition (Wave 3 Part 2-3)
- **BriefChat decomposition:** BriefChat.tsx 902→144 LOC + 6 modules (briefMappingAdapter.ts, useBriefConversation.ts, BriefComposer.tsx, BriefPreviewPanel.tsx, LiveStatsPanel.tsx, MiniFloorPlan.tsx)
- **DocumentsPage decomposition:** DocumentsPage.tsx 621→120 LOC + 5 modules (documentsCatalog.ts, useDocumentsQuery.ts, DocumentCard.tsx, DocumentRunSummary.tsx, DocumentPreviewModal.tsx)
- **CI evidence:** tsc --noEmit clean, vitest 21/21 pass, ESLint clean

### Frontend CSS (Wave 3 Part 4)
- **DEFERRED:** Class names already specific (`.brief-mini-plan-card`, `.brief-mini-plan`, `.doc-preview-modal`) — no collision risk found. CSS modules migration would risk breaking Phase 11B tests.

### Semantic Artifact Tests (Wave 4)
- **PDF tests:** test_pdf_content.py (260 LOC) — Owner Summary PDF text extraction, key metrics verification
- **XLSX tests:** test_xlsx_content.py (211 LOC) — BOQ-ARCH column headers, data rows, discipline name checks
- **DXF tests:** test_dxf_content.py (227 LOC) — Floor plan layers, text entities, scale bar verification
- **ZIP tests:** test_zip_manifest.py (465 LOC) — Owner/Engineer/Contractor package manifest, audience isolation, naming patterns
- **Policy:** All pytest.skip converted to pytest.fail — grep confirms zero pytest.skip in semantic/ directory
- **CD evidence:** backend-test-gate run 26158774222 — 1116 passed + 23 semantic tests in 370s

### CD Full Pipeline Evidence (Wave 4 Final)
- **CI run 26158184643:** All 11 jobs SUCCESS (commit 841c71a)
- **CD run 26158774222:** All 9/9 jobs SUCCESS:
  - ci-gate = success
  - setup = success
  - backend-test-gate = success (includes all semantic tests)
  - ai-test-gate = success
  - golden-test-gate = success
  - frontend-test-gate = success
  - build-push = success
  - deploy = success
  - post-deploy-smoke = success

## Known Risks

1. **R22 CSS scoping deferred:** Class names are already specific enough. CSS modules migration could break Phase 11B tests.
2. **R23 Playwright screenshots not captured:** No horizontal scroll issues found in manual testing, but no automated proof.
3. **Cloud Run cold start:** Canary smoke tests may timeout on cold starts. Mitigated with 3x retries at 30s timeout in CD pipeline (commit 841c71a).
4. **WSL2 runner availability:** Self-hosted runner requires manual startup. If runner goes offline, CI will queue indefinitely.
5. **Prettier CRLF warnings:** Git warns about LF→CRLF conversion on Windows. Not a functional issue.

## Unverified Items

1. **R22 (SHOULD):** CSS scoping deferred — low risk, no collision detected
2. **R23 (SHOULD):** No Playwright screenshots captured for horizontal scroll check
