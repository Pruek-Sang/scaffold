# Review Packet — Phase 21 C3 Service-to-Service Auth

## Task Identity
- **Task:** Phase 21 — C3 Service-to-Service Authentication + Auth Guard (TD-016, TD-017)
- **Phase:** 21
- **Worker:** Cipher (GLM 5.1 orchestrator)
- **Timestamp:** 2026-05-19
- **Target subsystem:** Backend API, RAG service, Cloud Run IAM
- **Worktree status:** Clean (all changes committed and pushed)

## Authority References
- `AGENTS.md` — project constitution
- `.planning/phases/21-c3-service-to-service-auth-planned/21-SPEC.md` — phase requirements R1-R8
- `.planning/phases/21-c3-service-to-service-auth-planned/21-01-SUMMARY.md` — execution summary
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` — live acceptance protocol
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md` — review packet contract
- `src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md` — refactor master plan
- `src/docs/reference/Refactor/01_WAVE1_AUTH_GUARD.md` — Wave 1 auth guard

## Acceptance Contract

| ID | Requirement | Level |
|----|------------|-------|
| R1 | RAG direct access returns 403 Forbidden | MUST |
| R2 | RAG IAM invoker = only scaffold-gateway-sa | MUST |
| R3 | Gateway health returns 200 alive | MUST |
| R4 | Gateway-to-RAG auth working (ID token) | MUST |
| R5 | No JWT_SECRET for s2s auth | MUST |
| R6 | Health checks independent of RAG public access | MUST |
| R7 | Brief works with citations (TD-016 RagCitation fix) | MUST |
| R8 | Auth guard prevents IDOR (TD-017 Wave 1) | MUST |

## Changed Files

| Path | Change Type | Owner Scope | Reason |
|------|------------|-------------|--------|
| `src/backend/app/security/__init__.py` | NEW | Security | Package init |
| `src/backend/app/security/project_access.py` | NEW | Security | TD-017: `require_project_access` dependency |
| `src/backend/app/api/projects.py` | MODIFY | API | TD-017: owner_id override, membership filter, auth guard |
| `src/backend/app/api/brief.py` | MODIFY | API | TD-016: `_hit_from_dict` nested citation fix + TD-017 route guard |
| `src/backend/app/api/rag.py` | MODIFY | API | TD-016: `_citation_from_hit` nested citation fix |
| `src/backend/app/api/canvas.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/specs.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/rooms.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/floors.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/conversations.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/design_runs.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/exports.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/sign_offs.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/validation.py` | MODIFY | API | TD-017: `require_project_access` |
| `src/backend/app/api/project_surface.py` | MODIFY | API | TD-017: `require_project_access` |
| `.github/workflows/ci-cd.yml` | MODIFY | CI/CD | RAG readiness check fix (retry loop + JSON parsing) |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|-------------|-------|----------|--------------|--------|-----|
| R1 | MUST | RAG URL returns HTTP 403 | `Invoke-WebRequest` against `https://scaffold-rag-rc5mtgajza-as.a.run.app/health` → 403 | PASS | none |
| R2 | MUST | `configure_rag_service_auth.sh` output: "Gateway SA confirmed as SOLE invoker" | CD run log Step 4 | PASS | none |
| R3 | MUST | Gateway `/health` returns `{"status":"alive"}` | `Invoke-RestMethod` → 200 OK | PASS | none |
| R4 | MUST | Brief returns 201 with citations from RAG | Brief POST → 201, mapping + citations present | PASS | none |
| R5 | MUST | No JWT_SECRET env var on gateway or RAG | CD deploy uses `RAG_AUTH_MODE=google-id-token`, no JWT_SECRET in env vars | PASS | none |
| R6 | MUST | Gateway `/health` independent of RAG public access | Health endpoint works, RAG returns 403 to public | PASS | none |
| R7 | MUST | Brief golden: floors=2, beds=3, baths=2, budget=2.5M, land=50sqw, orientation=north, citations=True | POST `/brief/projects/{id}/turns` → 201 with structured mapping | PASS | none |
| R8 | MUST | User B gets 404 on all project-scoped routes: projects, specs, brief, canvas, exports | IDOR checks with User B token → all 404 | PASS | none |

## Verification Log

### CI/CD Gates
```
CI run 26092138796 for 36cc5a5: SUCCESS (actionlint, test-backend, lint-backend all pass)
CD run 26092803943 for 36cc5a5: SUCCESS (all gates pass)
```

| Command | Cwd | Exit Code | Result |
|---------|-----|-----------|--------|
| `gh run view 26092138796 --json status,conclusion` | D:\Linux_Work\SCAFFOLD | 0 | CI success |
| `gh run view 26092803943 --json status,conclusion,jobs` | D:\Linux_Work\SCAFFOLD | 0 | CD success, all 9 jobs pass |
| `Invoke-RestMethod -Uri https://scaffold-gateway-.../health` | PowerShell | 0 | alive |
| `Invoke-WebRequest -Uri https://scaffold-rag-.../health` | PowerShell | 0 | HTTP 403 Forbidden |
| Brief POST golden input | PowerShell | 0 | HTTP 201, mapping+citations present |
| User B IDOR GET /projects/{id} | PowerShell | 0 | HTTP 404 |
| User B IDOR GET /projects/{id}/specs | PowerShell | 0 | HTTP 404 |
| User B IDOR POST /brief/projects/{id}/turns | PowerShell | 0 | HTTP 404 |
| User B IDOR GET /projects/{id}/canvas-data | PowerShell | 0 | HTTP 404 |
| User B IDOR GET /projects/{id}/exports | PowerShell | 0 | HTTP 404 |

### Live Acceptance (2026-05-19)
```
Gateway URL: https://scaffold-gateway-rc5mtgajza-as.a.run.app
Frontend URL: https://scaffold-web-portal-rc5mtgajza-as.a.run.app
RAG URL: https://scaffold-rag-rc5mtgajza-as.a.run.app (private, 403)

Test Users:
- User A: live-a-202605191529@scaffold-ci.example.com (ID: 30a1abfc-1cd4-4d21-b0bd-74e01af1fd8b)
- User B: live-b-202605191530@scaffold-ci.example.com

Project: cd982e3a-4bb6-4aa7-8138-66deaca196ad (code: LIVE-ACC-FINAL-202605191642)
Owner: 30a1abfc-1cd4-4d21-b0bd-74e01af1fd8b (matches User A token sub)

Brief Submission:
- Input: Thai golden brief (2 floors, 3 beds, 2 baths, 50sqw, north, 2.5M, 4 people, 1 car)
- Status: 201 Created
- Conversation ID: d5d4e0db-67ba-4a83-ba3c-dc366c4cec1c
- Mapping Run ID: 18eefa5d-e9fb-4a80-a9ac-4b788ed9de2f
- Mapping: program.floor_count=2, program.bedroom_count=3, program.bathroom_count=2, program.budget_million_thb=2.5, program.occupant_count=4, program.parking_count=1, site.land_area_sqw=50.0, site.front_orientation=north
- Unresolved: plot_width, plot_depth, north_direction, engineer_default_confirmation
- Confidence: overall=0.44
- Citations: present

Spec:
- ID: 662e517e-efea-453e-a254-0d8f1f8e455c
- Version: 1, status: draft, is_latest: true

IDOR Checks (User B → User A's resources):
- GET /projects/{id} → 404 PASS
- GET /projects/{id}/specs → 404 PASS
- POST /brief/projects/{id}/turns → 404 PASS
- GET /projects/{id}/canvas-data → 404 PASS
- GET /projects/{id}/exports → 404 PASS

RAG Direct Access:
- GET https://scaffold-rag-...run.app/health → 403 PASS
```

## Visual And Runtime Evidence

### API Responses (redacted secrets)
- Gateway health: `{"status":"alive"}` (HTTP 200)
- RAG direct: HTTP 403 Forbidden (no body)
- Brief POST response: 201 Created with `conversation_id`, `mapping_run_id`, structured `mapping`, `unresolved`, `confidence`, `citations`
- Project readback: `{"id":"cd982e3a-...","owner_id":"30a1abfc-...","name":"Live Acceptance Final"}`
- Spec lineage: `spec_id=662e517e-efea-453e-a254-0d8f1f8e455c` v1 draft is_latest=true, linked to `project_id=cd982e3a-4bb6-4aa7-8138-66deaca196ad`

### Network Evidence
- All requests via HTTPS to `scaffold-gateway-rc5mtgajza-as.a.run.app`
- Bearer token auth header present on all authenticated requests
- No `/api/v1/api/v1` path duplication observed

### Account Isolation Evidence
- User A token sub: `30a1abfc-1cd4-4d21-b0bd-74e01af1fd8b`
- User B token sub: different user ID
- User B → User A's project: 404 (no existence leak)
- User B → User A's specs: 404
- User B → User A's brief: 404
- User B → User A's canvas: 404
- User B → User A's exports: 404
- User B project list: total=0

### Export Lineage
- Exports endpoint returns `{"items":[],"total":0}` for the test project
- No design runs triggered yet (Wave 2 dependency)
- Export_id lineage: NOT_APPLICABLE for Phase 21 scope (exports require design runs which require Wave 2 floor/room materialization)

## Known Risks
1. **Canvas 404 when no floors** — Brief creates spec but doesn't materialize Floor/Room rows. This is a Wave 2 Data Contract issue, not a Phase 21 regression.
2. **CD RAG readiness check** was unreliable (JMESPath format issues). Fixed with retry loop + JSON/Python parsing.
3. **ProjectCreate schema requires owner_id** — frontend must send a dummy value; endpoint overrides it. This is a schema cleanup Tech Debt item.

## Unverified Items
- Canvas rendering with actual floor/room data (requires Wave 2 materialization)
- Document export end-to-end (PDF/XLSX/DXF magic bytes) — requires design run first
- Frontend UI screenshots — requires Playwright or manual browser testing

## Refactor Wave Status
- **Wave 1 Auth Guard:** Partially implemented via TD-017. `require_project_access` applied to 44 route invocations across 12 route files. IDOR protection verified live. Remaining: `require_design_run_access`, `require_export_access` for cross-project design run/export isolation.
- **Wave 2 Data Contract:** Not started. Brief→Floor/Room materialization not yet implemented.
- **Wave 3 Frontend Refactor:** Not started.
- **Wave 4 Semantic Tests:** Not started.
