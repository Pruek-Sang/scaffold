# Roadmap — SCAFFOLD Thai Residential BIM Platform

> **Full Application Roadmap — supersedes DB-only roadmap**
> Covers: Auth → API → Validation → Frontend → Brief Mode → Canvas → Calculators → Documents → RAG → Governance → Sign-off → Launch
> Based on: HANDOFF v2, APPENDIX v2/v2.1, DB_HANDOFF, EXECUTION_SEQUENCE_CONVERGED, PROJECT.md
> Reviewed: GPT CLI (2 rounds), Cipher validation
> Date: 2026-05-04

---

## Current State (What's DONE — DO NOT REPLAN)

> **Last updated: 2026-05-17**

| Layer | Status | Evidence |
|-------|--------|----------|
| DB Schema | ✅ 43+ tables live on Neon | 18 migrations, verified |
| Seed Data | ✅ 4,466 catalog + 293 defaults + 16 rules + 3 roles | Run on Neon |
| CRUD Services | ✅ 24 routers, full API | 28+ endpoints |
| Auth | ✅ JWT RS256+HS256, RBAC, TOTP, Rate-limit | Phase 7 complete |
| Frontend | ✅ React 19 + React Router v7 deployed | Cloud Run scaffold-web-portal |
| RAG/AI | ✅ 4-tier: NLP + Co-Pilot + RAG + Governance | Phase 15-16 complete |
| Brief Mode | ✅ Multi-turn chat, spec compiler, 47+ defaults | Phase 11 complete |
| Canvas 2D | ✅ Konva.js editor, 10 components | Phase 12A complete |
| Calculators | ✅ 9 discipline calculators, cross-discipline orchestrator | Phase 12B/14 complete |
| Document Gen | ✅ 16 generators + export API + package bundles | Phase 13/17 complete |
| Engineer Sign-off | ✅ Per-discipline sign-off + liability events | Phase 18 complete |
| CI/CD | ✅ 5-gate CI + CD deploy + self-hosted runner | CD 9/9 GREEN, PR #40-#41 merged |
| Backend Deploy | ✅ Cloud Run scaffold-gateway | asia-southeast1 |
| RAG Deploy | ✅ Cloud Run scaffold-rag | asia-southeast1 |
| Frontend Deploy | ✅ Cloud Run scaffold-web-portal live | `https://scaffold-web-portal-rc5mtgajza-as.a.run.app` |
| Golden Tests | ✅ 170 tests (schema+validators+bridge) | Pre-deploy gate |
| Live Smoke | ✅ Frontend + artifact smoke tests | Post-deploy gate |
| **Phase 19** | ⛔ EXCLUDED by user | Only start if requested |

---

## Language Stack (LOCKED — DO NOT CHANGE)

| Layer | Language | Framework |
|-------|----------|-----------|
| Backend + AI + RAG | Python 3.12+ | FastAPI + SQLAlchemy async + arq |
| Frontend | TypeScript 5+ | React 18 + Konva.js + shadcn/ui |
| Database | PostgreSQL 16 | Neon (pgvector for RAG) |
| Workers | Python | arq (Redis-backed) |

---

## Dependency Graph

```
Phase 7 (Auth + Session + Rate Limit + Policy)
  ├── Phase 7B (Background Jobs)
  │     └── Phase 13 (Doc Gen MVP)
  │           └── Phase 17 (Doc Gen Complete)
  ├── Phase 8 (API Completion)
  │     └── Phase 8B (Model Runtime)
  │           ├── Phase 9 (Validation Engine)
  │           │     └── Phase 10 (Frontend)
  │           │           ├── Phase 11 (Brief Mode) ← uses Tier 1 AI with minimal governance
  │           │           ├── Phase 12 (Canvas 2D + Calculator Spike)
  │           │           │     └── Phase 14 (Calculators Full)
  │           │           │           └── Phase 17 (Electrical Doc Gen)
  │           │           └── Phase 17 (Schedule View)
  │           └── Phase 15 (AI Governance) ← BEFORE RAG
  │                 └── Phase 16 (RAG Pipeline)
  └── Phase 18 (Engineer Sign-off)
        └── Phase 19 (Pre-launch)
```

---

## Phase 7: Auth/JWT + Session + Rate Limit + Policy Foundation — ✅ COMPLETE

**Depends on:** Phase 6 (DB live) ✅
**Blocks:** Everything after this

### Deliverables
- **Language/Stack:** Python 3.12 + FastAPI + SQLAlchemy async (no Go/Rust/PHP for Phase 7)
- Register / Login / Logout
- JWT RS256 with access token (15min) + refresh token (7d) rotation
- Browser session strategy:
  - Access token stored in frontend memory only
  - Refresh token stored as `HttpOnly`, `Secure`, `SameSite=Lax/Strict` cookie
  - No JWT or refresh token in `localStorage`
- Persistent session store in `admin.auth_sessions`:
  - `refresh_token_hash`, `ip_address`, `user_agent`, `is_revoked`, `expires_at`
  - device/session list endpoint for user account page
  - revoke current session / revoke all sessions
- RBAC: owner / engineer / contractor
- TOTP 2FA for engineer role
- Prometheus metrics endpoint (/metrics)
- Structured JSON logging
- Rate limiting (in-memory slowapi for Phase 7; **Redis upgrade deferred to TD-004** — มีคนค่อยใช้)
  - Global IP limit: 100 req/min
  - Login brute-force limit: 5 failed attempts / 15 min / email+IP
  - Refresh-token limit: 20 refreshes / hour / session
  - AI endpoints default-deny until Phase 11/15 explicitly enables governed usage
  - ⚠️ In-memory limit is per-instance only — promotes to Redis when Cloud Run scales > 1 instance
- CORS + Trusted Host middleware (already exists, harden)
- Policy documents under `src/docs/policies/`:
  - `AUTH_SESSION_POLICY.md`
  - `RATE_LIMIT_POLICY.md`
  - `TOKEN_SECURITY_POLICY.md`
  - `RBAC_POLICY.md`
  - `COOKIE_CORS_POLICY.md`

### UAT Criteria (ALL must pass)
- [ ] Register new user → user row in `admin.users` with argon2id hash
- [ ] Login → JWT access (15min) + refresh (7d) returned
- [ ] Browser receives refresh token only via HttpOnly cookie; response body does not expose refresh token
- [ ] Access token is never persisted to localStorage/sessionStorage by frontend
- [ ] `admin.auth_sessions` row created on login with refresh_token_hash, ip_address, user_agent, expires_at
- [ ] Refresh token rotation: new refresh issued, old revoked
- [ ] Reuse of old refresh token → session revoked + 401 E401003
- [ ] User can list active sessions and revoke one session
- [ ] User can revoke all sessions; all refresh attempts fail afterward
- [ ] RS256 key rotation: deploy new key → existing tokens still work until expiry
- [ ] TOTP enrollment: engineer scans QR → enters code → verified
- [ ] TOTP recovery: use recovery code → TOTP reset
- [ ] RBAC positive: owner GET /api/v1/catalog → 200
- [ ] RBAC negative: owner GET /api/v1/admin/* → 403
- [ ] RBAC negative: contractor POST /api/v1/projects → 403
- [ ] Expired token → 401 with error code E401001
- [ ] Wrong role → 403 with error code E403001
- [ ] /metrics returns: request_count, latency_p50, latency_p95, latency_p99
- [ ] Rate limit: 101st request in 1 minute → 429
- [ ] Login brute-force: 6th failed login within 15 min → 429 E429002
- [ ] Rate limit is in-memory (slowapi); Redis upgrade path documented in TD-004
- [ ] All five policy files exist under `src/docs/policies/` and match implemented behavior

### Test Strategy
- Integration tests: every auth flow + RBAC negative cases
- Security test: token tamper → 401, expired → 401

---

## Phase 7B: Background Job Infrastructure (2 weeks) → **DEFERRED to TD-004**

> ⚠️ Phase 7B ถูกย้ายไปเป็น tech debt **TD-004** — รอจนกว่าจะมี user จริง (มีคนค่อยใช้)
> ดูรายละเอียดที่ `src/docs/tech-debt/TECH_DEBT_REGISTRY.md` → TD-004
> Promotion trigger: user 10+ concurrent / Cloud Run > 1 instance / background job จำเป็น (Phase 13, 15)

**Depends on:** Phase 7
**Blocks:** Phase 13 (Document Generation), Phase 15 (Daily rollup worker)
**Status:** DEFERRED — see TD-004

### Deliverables
- arq worker pool with Redis
- Job queue API: POST /api/v1/jobs → 202 + job_id → GET /api/v1/jobs/{id} → status
- Job states: queued → running → completed / failed
- Dead-letter queue after 3 retries
- Job status persisted in DB (bim.exports or dedicated table)

### UAT Criteria
- [ ] Submit job → get job_id → poll → queued→running→completed
- [ ] Failed job: retries 3x → dead-lettered with error message
- [ ] Completed job: result payload queryable
- [ ] Concurrent jobs: 5 jobs submitted → all complete
- [ ] Job list: GET /jobs?status=failed returns only failed jobs

### Test Strategy
- Unit: job lifecycle transitions
- Integration: queue → worker → complete → query

---

## Phase 8: Backend API Completion — ✅ COMPLETE

**Depends on:** Phase 7 (Auth) ✅
**Blocks:** Phase 8B, Phase 10

### Deliverables
- All 7 CRUD APIs with auth guards
- Pagination: offset + limit (max 100)
- Filtering + sorting on list endpoints
- Error code registry: E[Layer][Category][Number]
- OpenAPI spec frozen and documented

### UAT Criteria
- [ ] Endpoint coverage: 7 resources × CRUD = 28 endpoints documented in OpenAPI
- [ ] Pagination: GET /catalog?offset=0&limit=20 → {items:[], total:4464, offset:0, limit:20}
- [ ] Filtering: GET /catalog?kind=material → only matching entries
- [ ] Sorting: GET /catalog?sort_by=code&order=asc → sorted results
- [ ] Auth guard: no token → 401, wrong role → 403 on every endpoint
- [ ] Error codes: 404→E404001 "Resource not found", 422→E422001 "Validation error"
- [ ] Latency: p95 < 200ms for list, < 100ms for get-by-id (measured via /metrics)

### Test Strategy
- API conformance matrix: endpoint × method × expected status code
- Performance: automated latency check in CI

---

## Phase 8B: Model Runtime + Data Contract — ✅ COMPLETE

**Depends on:** Phase 8 ✅
**Blocks:** Phase 9, Phase 11, Phase 12

### Deliverables
- Spec versioning: version auto-increments on commit, previous versions immutable
- Object CRUD with persistent IDs (every object gets UUID at creation)
- Assumption lifecycle: unknown → default → confirmed → engineer_only → signed
- Engineer-only field enforcement at service layer
- Event contract: model edit emits event (NO validation execution yet — Phase 9)
- Sign-off data model: sign-off fields defined in schema (not enforced until Phase 18)

### UAT Criteria
- [ ] Create spec v1 → edit property → v2 created → v1 still readable, immutable
- [ ] New field identified → assumption created with status=unknown
- [ ] Apply default → status changes to default
- [ ] User confirms → status changes to confirmed
- [ ] Engineer-only field: owner gets 403, engineer can edit
- [ ] Model edit → event emitted to Redis stream (consumer can subscribe)
- [ ] Sign-off model: sign_off table exists with discipline, engineer_id, timestamp fields

### Test Strategy
- Unit tests: lifecycle transitions (state machine)
- Integration: version → event emission → consumer receives

---

## Phase 9: Validation Engine — ✅ COMPLETE

**Depends on:** Phase 8B ✅
**Blocks:** Phase 10, Phase 12

### Deliverables
- Rule engine: execute 16 seeded validation_rules against project specs
- Diff-based revalidation: only run rules whose dependencies intersect affected objects
- Results stored in validation_results with severity, rule_code, message
- Rule dependency graph documented

### UAT Criteria
- [ ] Full validation: 16/16 rules execute, all results stored
- [ ] Severity distribution: error/warning/info counts match expected
- [ ] Diff validation: edit 1 room → ≤5 rules re-run (not 16)
- [ ] Rule dependency graph: documented mapping of rule → affected object types
- [ ] Golden fixtures: 5 known inputs → expected validation outputs pass

### Test Strategy
- Golden test fixtures for each rule
- Integration: edit object → diff validation → only relevant rules fire

---

## Phase 10: Frontend Foundation — ✅ COMPLETE

**Depends on:** Phase 8 ✅, Phase 9 ✅
**Blocks:** Phase 11, Phase 12, Phase 17

### Deliverables
- React 18 + TypeScript + shadcn/ui + Zustand + React Query setup
- Login / Register pages
- Dashboard: project list, recent activity
- Catalog browser: search + filter 4,460 entries
- Project detail page: floors, rooms, specs
- Responsive layout (tablet 1024px + desktop)
- Thai UI (all labels in Thai, DD/MM/YYYY dates)

### UAT Criteria
- [ ] Login → redirect to dashboard → shows username
- [ ] Catalog search "ปูน" → filtered results in < 500ms
- [ ] Project list: shows all user's projects with status badges
- [ ] Responsive: 1024px no horizontal scroll
- [ ] Thai: all buttons/labels in Thai, dates in DD/MM/YYYY
- [ ] Logout → redirect to login → session revoked

### Test Strategy
- Component tests: React Testing Library for each page
- E2E smoke: Playwright login → dashboard → catalog → project

---

## Phase 11: Brief Mode + Spec Compiler — ✅ COMPLETE

**Depends on:** Phase 8B ✅, Phase 10 ✅
**NOTE:** Uses Tier 1 AI (Gemini Flash-Lite). Minimal AI governance gate included: request logging + daily cap (50 requests/day for owner, 200 for engineer).

### Deliverables
- Thai text NLP extraction (Tier 1: Gemini Flash-Lite)
- Spec compilation with 47 defaults
- LOD 100 → 200 promotion
- Initial model generation: brief → project + floors + rooms + specs
- 3 clarifying questions for unknown fields

### UAT Criteria
- [ ] Input "บ้าน 2 ชั้น 3 ห้องนอน 60 ตร.ว." → extract {floors:2, bedrooms:3, land_area:60}
- [ ] 47 defaults applied → 47 assumptions with status=default
- [ ] 3 questions generated for unknown fields
- [ ] Spec v1 created at LOD 100 → promote to LOD 200 → spec v2
- [ ] AI request logged in audit with token count
- [ ] Daily AI cap: owner 51st request → rejected with reset_at

### Test Strategy
- NLP extraction: 10 Thai brief examples with expected extractions
- Spec compiler: unit tests for default application
- AI governance: quota enforcement test

---

## Phase 12: Canvas 2D + Calculator Spike — ✅ COMPLETE

**Depends on:** Phase 9 ✅, Phase 10 ✅

### Deliverables (12A: Canvas — 3 weeks)
- Konva.js floor plan editor
- Type catalog panel (left sidebar)
- Property inspector (right sidebar)
- Drag/drop objects, add/remove rooms
- Validation warnings as badges on objects

### Deliverables (12B: Calculator Spike — 1 week)
- Mozart electrical calculator ported to Python (SPIKE/PROTOTYPE)
- Parity test suite: 10 test cases with known Mozart inputs/outputs
- Results stored in calc_results with source trace

### UAT Criteria (12A)
- [ ] Open project → see 2D floor plan with rooms
- [ ] Click room → property inspector shows area, height, type
- [ ] Drag wall → room geometry updates → area recalculates
- [ ] Add room from catalog → appears on canvas
- [ ] Validation warnings appear as badges on objects after edit

### UAT Criteria (12B)
- [ ] 10 parity tests: same input as Mozart → same output (within 1% tolerance)
- [ ] Calculator output stored in calc_results with source_table, source_id

### Test Strategy
- Canvas: component interaction tests + visual regression
- Calculator: parity test suite (10 cases) + unit tests for each formula

---

## Phase 13: Document Generation MVP — ✅ COMPLETE

**Depends on:** Phase 7B-lite ✅, Phase 8B ✅
**NOTE:** Only architecture documents (no electrical/sanitary calc-dependent docs). Electrical docs deferred to Phase 17 after calculators.

### Deliverables (4 generators)
1. `floor_plan_pdf` — Floor Plans (Konva→PDF)
2. `arch_boq_xlsx` — Architecture BOQ (openpyxl)
3. `door_window_xlsx` — Door/Window Schedule (openpyxl)
4. `owner_summary_pdf` — Owner Summary (reportlab)

Plus: watermark + QR code, stale detection, async via Phase 7B workers

### UAT Criteria
- [ ] Click generate → job queued → complete within 30s → download link
- [ ] PDF has "PRELIMINARY" watermark (LOD < 300) and QR code
- [ ] BOQ: prices snapshotted from price_book_items at generation time
- [ ] Edit model → existing export marked STALE → badge in UI
- [ ] Stale export: downloadable but with warning badge

### Test Strategy
- Generator unit tests: known input → expected output bytes
- Integration: queue → generate → download → verify content

---

## Phase 14: Discipline Runtime Calculators — ✅ COMPLETE (merged into Phase 12B)

**Depends on:** Phase 12B ✅

### Deliverables
- Full electrical calculator (after spike baseline verified)
- Sanitary calculator (fixture count → pipe sizing → pump/tank)
- Civil/structural calculator (column/beam → rebar → concrete volume)
- Cross-discipline event handlers (edit wall → recalculate affected disciplines)

### UAT Criteria
- [ ] Electrical: 50+ test cases passing, results in calc_results
- [ ] Sanitary: fixture → pipe → pump sizing, results in calc_results
- [ ] Civil: column sizing → rebar calculation, results in calc_results
- [ ] Cross-discipline: move wall → electrical conduit route recalculated automatically
- [ ] All calculators: deterministic (same input → same output, no randomness)

### Test Strategy
- Parity suite: 50+ test cases per calculator
- Cross-discipline integration test

---

## Phase 15: AI Governance + Cost Control — ✅ COMPLETE

**Depends on:** Phase 7 ✅
**NOTE:** Completed BEFORE Phase 16 (RAG) as required

### Deliverables
- Tier 4 governance layer (rule-based, no LLM, <50ms decision time)
- Quota enforcement: Tier A (free) / B (throttled) / C (token-counted) / D (engineer-only)
- `ai_request_log` (append-only): every AI invocation logged
- `ai_token_usage` (daily rollup): aggregated from ai_request_log
- `edit_quota_state`: per-user-per-project quota tracking
- Daily rollup worker (via Phase 7B infrastructure)

### UAT Criteria
- [ ] Owner Tier C: 20 Q&A/day → 21st returns 429 with reset_at
- [ ] Engineer Tier C: 200 Q&A/day → allowed
- [ ] Contractor Tier C: 0 Q&A/day → always 403
- [ ] Every AI request logged: input_tokens, output_tokens, cost_estimate_thb
- [ ] Daily rollup: run worker → ai_token_usage row created for yesterday
- [ ] Governance decision time: <50ms (measured via /metrics)

### Test Strategy
- Quota enforcement unit tests per role
- Rollup integration test
- Performance benchmark: governance decision latency

---

## Phase 16: RAG Pipeline — ✅ COMPLETE

**Depends on:** Phase 15 ✅

### Deliverables
- pgvector embeddings for: standards (~500 chunks), catalog descriptions (~250), examples (~200)
- Embedding pipeline: chunk → embed (text-embedding-3-large) → store in bim.document_chunks
- Retrieval: query → vector search → top 10 → rerank → top 5 with citation
- Tier 2 Co-Pilot: engineering Q&A with RAG-grounded answers (Gemini Pro / Claude Sonnet)
- All requests gated through Phase 15 governance

### UAT Criteria
- [ ] 950+ chunks embedded in bim.document_chunks
- [ ] Search "voltage drop" → top 5 results contain relevant วสท. clause
- [ ] Tier 2 Q&A: "ทำไม voltage drop ห้องนี้สูง?" → answer cites source + actual DB values
- [ ] Citation format: "อ้างอิง: วสท. 2001-56 §x.x.x"
- [ ] Governance: owner 21st Q&A → quota exceeded → rejected (NOT 20)
- [ ] Audit: every Q&A logged in ai_request_log

### Test Strategy
- Retrieval precision: 10 queries → expected sources in top 5
- Citation accuracy: 5 Q&A → manually verify citation correctness
- Governance: quota enforcement during RAG usage

---

## Phase 17: Document Generation Complete + Schedule View — ✅ COMPLETE

**Depends on:** Phase 13 ✅, Phase 14 ✅, Phase 10 ✅

### Deliverables (12 remaining generators)
1. `cad_dxf` — CAD Drawings (ezdxf)
2. `load_schedule_xlsx` — Electrical Load Schedule (openpyxl)
3. `sld_pdf` — Single-Line Diagram (PDF)
4. `elec_boq_xlsx` — Electrical BOQ
5. `autolisp_lsp` — AutoLISP Script
6. `pipe_layout_pdf` — Plumbing Layout
7. `fixture_xlsx` — Fixture Schedule
8. `pump_calc_pdf` — Pump/Tank Calculation
9. `san_boq_xlsx` — Sanitary BOQ
10. `structural_calc_pdf` — Structural Calculation
11. `rebar_xlsx` — Rebar Schedule
12. `concrete_boq_xlsx` — Concrete BOQ

Plus: Schedule/table view, package bundles

### Package Definitions
- **Owner Pack**: floor_plan_pdf + arch_boq_xlsx + elec_boq_xlsx + san_boq_xlsx + concrete_boq_xlsx + owner_summary_pdf
- **Engineer Pack**: ALL 16 documents + validation report + audit trail PDF
- **Contractor Pack**: floor_plan_pdf + cad_dxf + all BOQ XLSX + schedules + autolisp_lsp

### UAT Criteria
- [ ] All 16 document types generatable without error
- [ ] Schedule view: filter by room → inline edit → model updates → validation re-runs
- [ ] Owner Pack: click → auto-bundle 6 docs → download zip
- [ ] Engineer Pack: click → auto-bundle 19 files → download zip
- [ ] Contractor Pack: click → auto-bundle 10 files → download zip

### Test Strategy
- Generator test: each of 12 new types → output bytes verification
- Package integration: each pack → correct file count + contents

---

## Phase 18: Engineer Review + Sign-off — ✅ COMPLETE

**Depends on:** Phase 8B ✅, Phase 17 ✅

### Deliverables
- Engineer-only properties UI (fields marked engineer_only in assumptions)
- Per-discipline sign-off: engineer reviews all objects → signs off → objects locked
- Liability events recorded in audit.liability_events
- Audit pack generation: full traceability PDF

### UAT Criteria
- [ ] Engineer fills engineer-only field (e.g., f'c=250 ksc) → assumption status→signed
- [ ] Sign-off per discipline → all objects in discipline locked (no further edits)
- [ ] Liability event: {engineer_id, discipline, timestamp, project_id} in audit.liability_events
- [ ] Unsigned discipline → "PENDING" badge in UI
- [ ] Audit pack: downloadable PDF with full change history + sign-off log

### Test Strategy
- E2E: engineer login → fill field → sign off → verify lock + liability event

---

## Phase 19: Pre-launch Hardening — ⛔ EXCLUDED BY USER

**Depends on:** All previous phases
**Status:** Only start if user explicitly requests

---

## Post-Phase-18: Production Infrastructure & Quality Gates

> Work done after Phase 18 to make the platform production-ready with proper CI/CD, testing, and deployment.

### CI/CD Pipeline — ✅ COMPLETE

| Item | Status | PR |
|------|--------|-----|
| 5-gate CI Required workflow | ✅ | PR #10-#31 |
| CD deploy pipeline (gateway + RAG + frontend) | ✅ | PR #12-#18 |
| Self-hosted WSL2 runner | ✅ | PR #31 |
| Nightly workflow (NLP + security) | ✅ | committed |
| RAG golden eval biweekly | ✅ | PR #22 |

### Post-Deploy Smoke RCA — ✅ COMPLETE (2026-05-15)

| Item | Status | PR |
|------|--------|-----|
| GCS XML bucket listing root cause identified | ✅ | RCA doc |
| Playwright E2E fixes (5 bugs) | ✅ | PR #32-#39 |
| CD fully green (8/8 jobs) | ✅ | Run 25930504099 |

### Golden Test Harness — ✅ COMPLETE

| Item | Status | Evidence |
|------|--------|----------|
| CAIR v1.1 schema | ✅ | 338 lines, frozen dataclasses |
| Deterministic utilities | ✅ | UUID v5, SHA-256, fixed timestamps |
| Golden case (thai_residential_small) | ✅ | 2,841-line expected_cair.json |
| 81 validator checks (DXF/BIM/XLSX/PDF/LOAD/Cross) | ✅ | 6 modules |
| 45 schema/metrics tests | ✅ | test_golden_artifacts.py |
| CAIR→Generator bridge | ✅ | cair_to_generator.py (~720 lines) |
| 44 bridge tests | ✅ | test_cair_to_generator.py |
| **Total: 170 golden tests GREEN** | ✅ | All pass |

### Production Recovery (Track A) — ✅ COMPLETE

| Item | Status | Branch |
|------|--------|--------|
| A1: Drive C safety | ✅ | enforced |
| A2: Cloud Run scaffold-web-portal | ✅ deployed | PR #40 merged |
| A3: Strict HTML health check | ✅ deployed | rejects XML bucket listing |
| A4: CORS with Cloud Run frontend URL | ✅ deployed | gateway includes web portal URL |
| A5: Live frontend smoke test | ✅ deployed | 3/3 PASS |
| A6: Live artifact smoke test | ✅ deployed | non-blocking; tracks NLP gap |
| **Merge & deploy** | ✅ complete | CD run 25994723925 — 9/9 GREEN |

### Confidence Gate (Track B) — B1 ✅ COMPLETE, B2-B4 PENDING

| Item | Status | Branch |
|------|--------|--------|
| B1: Golden 170 tests as pre-deploy gate | ✅ deployed | PR #41 merged, 170/170 GREEN |
| B2: Runtime budget (< 5 min) | ⏳ pending | monitor CI duration over multiple runs |
| B3: Weekly regression | ⏳ pending | schedule 1x/week per user decision |
| B4: Move heavy tests to cloud | ⏳ pending | keep local Drive C safe |

### Hardening (Track C) — 📋 GSD Phases 20-24 (C6 excluded by user)

> **Based on:** Claude Opus CLI + GPT-5.5 CLI dual review (2026-05-17)
> **Scope:** C1-C5 only. C6 (GCS+LB+CDN) excluded by user decision.
> **Total effort:** ~7-12 days (P0: 3-5 days, P1: 4-7 days)
> **Procedure:** Each phase goes through GSD spec → discuss → plan → execute → verify

#### Execution Sequence

```
Week 1 — P0 Security (3-5 days):
  Phase 20: C1 Inventory (0.5 day) → Phase 21: C3 Service Auth (1-2 days) → Phase 22: C2 Secret Manager (1-2 days)
  Rationale: Know first → Lock first → Then migrate secrets safely

Week 2 — P1 Resilience + Evidence Hardening:
  Phase 23: C4 Rollback (1-2 days) → Phase 23.5: Production Test Hardening / DoD Evidence Foundation → Phase 23.6: Generator/Product Acceptance Fixes → Phase 23.7: Visual Live Gate + LOD Compliance → Phase 24: Final Product Readiness Gate (24A Exporter Decision + 24B Quality + 24S Security)
  Rationale: Safe deploy first → prove reproducible evidence/DoD foundation → close real live/product acceptance → enforce visual/LOD proof → then close final readiness honestly before programming pause
```

| GSD Phase | Track | Name | Priority | Effort | Depends On |
|-----------|-------|------|----------|--------|------------|
| **Phase 20** | C1 | Secrets & IAM Inventory | P0 | 0.5-1d | — |
| **Phase 21** | C3 | Service-to-Service Auth | P0 | 1-2d | Phase 20 |
| **Phase 22** | C2 | Secret Manager Migration | P0 | 1-2d | Phase 20 |
| **Phase 23** | C4 | Rollback / Canary Deploy | P1 | 1-2d | — |
| **Phase 23.5** | Evidence | Production Test Hardening / DoD Evidence Foundation | P0.5 | 1-2d | Phase 23 |
| **Phase 23.6** | Product | Generator/Product Acceptance Fixes (A2/E3/E4/X2/E2 + geometry/document fixes) | P0 | code-reality | Phase 23.5 |
| **Phase 23.7** | Acceptance | Visual Live Gate + Live Acceptance Fixes + LOD Compliance | P0 | 3-5d | Phase 23.5 + 23.6 |
| **Phase 24** | Final | Final Product Readiness Gate (24A Exporter Decision + 24B CAD/Document/BOQ Quality + 24S Security Baseline) | P0 | final phase | Phase 23.7 |

## Phase 20: C1 Secrets & IAM Inventory — ✅ VERIFIED

**Depends on:** Post-Phase-18 production deployment live ✅
**Priority:** P0 security
**Effort:** 0.5-1 day

### Goal
Create a names-only inventory of runtime secrets, GitHub secrets, Cloud Run environment variables, service accounts, IAM bindings, Neon roles, and local runner credential residue so later hardening phases can remove over-permissioning without guessing.

### UAT Criteria
- [ ] All 3 Cloud Run services' environment variable names and secret references are documented without exposing secret values
- [ ] GitHub Secrets and Variables are enumerated by name only
- [ ] IAM bindings and service accounts used by Cloud Run are documented
- [ ] Neon roles / connection-string locations are documented without credential values
- [ ] Findings explicitly flag over-permissioned service accounts, orphaned secrets, duplicated database URLs, and missing rotation owners

---

## Phase 21: C3 Service-to-Service Auth — ⚡ IN EXECUTION

**Depends on:** Phase 20
**Priority:** P0 security
**Effort:** 1-2 days

### Goal
Change `scaffold-rag` from unauthenticated public access to authenticated Gateway-only access while preserving Gateway-to-RAG functionality and local development ergonomics.

### UAT Criteria
- [ ] Direct unauthenticated requests to the RAG service return 403
- [ ] Gateway-to-RAG requests succeed using a valid Cloud Run ID token
- [ ] Local development has an explicit opt-out path that cannot silently affect production
- [ ] Health checks remain compatible with Cloud Run deployment requirements
- [ ] Existing golden tests and live smoke tests remain green

### Detailed Continuation Roadmap
> A detailed Phase 22–24 continuation roadmap with dependencies, deliverables, verification gates, risk/rollback notes, and sequencing is available at:
> `.planning/phases/21-c3-service-to-service-auth-planned/21-ROADMAP-TO-24.md`
>
> **This roadmap does not mark Phase 21 verified.** Phase 21 requires GSD review → deploy → live-smoke confirmation before Phase 22 execution begins.

---

## Phase 22: C2 Secret Manager Migration — 📋 PLANNED (see continuation roadmap)

---

## Phase 23: C4 Rollback / Canary Deploy — 📋 PLANNED (see continuation roadmap)

---

## Phase 23.5: Production Test Hardening / DoD Evidence Foundation — 📋 PLANNED

**Depends on:** Phase 23 runtime/deploy evidence and current Refactor + DoD crosscheck  
**Priority:** P0.5 evidence gate before Phase 24  
**Effort:** 1-2 days  
**Plan:** `.planning/phases/23-5-production-test-hardening/23-5-PLAN.md`  
**Scratch working draft:** `scratch/phase-23-5-gsd-roadmap-plan.md`

### Goal

Build the reusable test/evidence foundation required to safely continue into Phase 24: scenario fixtures, lineage helper, scenario runner, marker contract, semantic current/future split, RAG/encoding guardrails, and Scenario A review packet validation.

### UAT Criteria
- [ ] Scenario fixtures A-F load from YAML with orientation and flag permutations
- [ ] Lineage helper validates `project_id → spec_id → design_run_id → export_id`
- [ ] Scenario runner can execute Scenario A through current supported export/document codes
- [ ] Pytest markers are registered: `current`, `future`, `live`, `golden_fast`, `golden_full`, `isolation`, `evidence`, `flaky`
- [ ] Existing semantic tests still pass after fixture/helper integration
- [ ] At least one Scenario A review packet validates with `scratch/governance/validate_review_packet.ps1 -Strict`
- [ ] Known missing DoD/product capabilities are marked `@future` with rationale, not skipped or downgraded

---

## Phase 23.7: Visual Live Gate + Live Acceptance Fixes + LOD Compliance — ✅ ACCEPTED

**Depends on:** Phase 23.5 evidence foundation + Phase 23.6 generator implementation (A2/E3/E4/X2/E2)  
**Priority:** P0 — blocks Phase 24; all post-deploy jobs must be GREEN  
**Effort:** 3-5 days  
**Status:** ACCEPTED — all post-deploy gates verified green on production  
**Accepted on:** 2026-05-27  
**Product acceptance evidence (commit `9fd4186` — code changes):**
  - CI Required `26502495796`: success
  - CD Deploy `26503039697`: success (17/17 jobs)
  - Live Smoke Fast `26504313213`: success
  - All post-deploy gates: catalog-guard ✅, live-file-open ✅, live-e2e ✅, smoke ✅, live-visual ✅, live-gate ✅
  - Visual JUnit: 6 tests, 0 skipped, 0 failures
  - Accepted NEEDS_EVIDENCE items: 8 items recorded honestly (see 23-7-ACCEPTED_NEEDS_EVIDENCE.md) — not converted to PASS
**Housekeeping verification (commit `bb859c5` — docs/status only):**
  - CI Required `26505822200`: success
  - CD Deploy `26506293843`: success (17/17 jobs, re-confirmed gates green)
  - Live Smoke Fast `26507434376`: success

### Goal

Complete production acceptance so that every post-deploy job passes with real product behavior:

1. **Visual Live Gate** — implement `SCAFFOLD_VISUAL_LIVE_GATE` per `src/docs/testing/SCAFFOLD_VISUAL_LIVE_GATE.md`
2. **Live acceptance fixes** — fix real causes of `post-deploy-live-e2e` and `post-deploy-live-file-open` failures
3. **LOD 200/300 compliance** — audit and implement honest LOD pipeline so Brief/generators/Canvas agree
4. **Reviewer discussion gate** — run or explicitly block GPT Reviewer + Claude Opus advisor before implementation
5. **Phase 24 go/no-go** — Phase 24 cannot start until all current post-deploy gates are green from real evidence

### UAT Criteria

- [ ] Phase A-E scope matrix exists: self-audit, RCA, visual gate, live fixes, LOD/Brief compatibility, review packet
- [ ] `post-deploy-live-visual` job exists in CI/CD and passes on all 3 viewports
- [ ] `post-deploy-live-e2e` passes — no mojibake, no blank canvas, real RAG citations
- [ ] `post-deploy-live-file-open` passes — every PDF/XLSX/DXF/LSP has required domain terms
- [ ] `post-deploy-smoke` passes — RAG citations non-empty, brief returns real data
- [ ] `post-deploy-catalog-guard` passes — all generators registered, no stale JUSTIFIED_GAPS
- [ ] JUnit no-skip guard passes — zero skipped tests in visual gate
- [ ] LOD audit matrix complete with honest statuses per document/generator
- [ ] ProjectSpec.lod_level and spec_json.lod_level synchronized
- [ ] GPT Review Gate + Claude Opus advisor consulted before implementation
- [ ] Review packet per `REVIEW_PACKET_CONTRACT.md` produced
- [ ] Phase 24 remains blocked unless `post-deploy-smoke`, `post-deploy-catalog-guard`, `post-deploy-live-e2e`, `post-deploy-live-file-open`, and `post-deploy-live-visual` are all success in the same acceptance evidence chain

### Key Contracts

- `src/docs/testing/SCAFFOLD_VISUAL_LIVE_GATE.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md` (Part 1 + Part 2)
- `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`

---

## Phase 24: Final Product Readiness Gate — READY (final active phase)

**Depends on:** Phase 23.7 accepted with real post-deploy evidence
**Priority:** P0 final readiness
**Status:** READY FOR EXECUTION
**Plan:** `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-01-PLAN.md`
**Spec:** `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md`

### Goal

Close the current SCAFFOLD programming cycle with the strongest honest readiness
status possible. Phase 24 no longer means "exporter evaluation only"; it now
contains three mandatory tracks:

1. **24A Exporter Decision** — benchmark export latency, timeout risk, and
   in-process vs worker vs hybrid architecture.
2. **24B CAD / Document / BOQ Quality Gate** — prove CAD, documents,
   calculations, schedules, equipment/device lists, packages, and BOQ are
   source-linked and consistent, or classify gaps honestly.
3. **24S Minimum Security Baseline** — prove account/project isolation,
   artifact authorization, direct private access failure, secret leakage guard,
   auth/session/CORS/rate-limit smoke, and export/download audit trace.

### Exit Statuses

Phase 24 must close with exactly one:

- `READY_FOR_PILOT`
- `READY_FOR_PAID_BETA`
- `READY_FOR_SALE`
- `NEEDS_EVIDENCE`
- `NEEDS_IMPLEMENTATION`
- `BLOCKED_WITH_REASON`

`READY_FOR_SALE` requires paid-beta proof plus security review/pentest,
privacy/data-retention policy, backup/incident policy, and no blocking quality
gaps. Anything less must not be called sale-ready.

### UAT Criteria

- [ ] 24A benchmark and exporter decision document complete
- [ ] 24B CAD Quality 25-row matrix refreshed and mapped to code/test/live proof
- [ ] BOQ/item-ledger consistency proven or classified by exact source gap
- [ ] Electrical, sanitary, civil/structural, CAD, schedules, BOQ, package, and
      equipment/device artifacts share traceable source IDs where supported
- [ ] 24S security smoke matrix complete
- [ ] Review packet produced per `REVIEW_PACKET_CONTRACT.md`
- [ ] Final readiness status assigned honestly

---

## Phase 25: Brief Robustness + Cross-Artifact Consistency + UX Hardening

**Depends on:** Phase 24 complete (all 5 post-deploy gates GREEN)
**Priority:** P0 quality hardening
**Status:** PLANNED
**Motivation:** Phase 24 proved files open and UI works, but does not guarantee:
  - Brief chat handles incomplete/typo/missing-field inputs gracefully
  - Unresolved/inferred fields show `!` tooltip markers in the UI
  - BOQ PDF, BOQ XLSX, DXF dimensions, and source model agree on the same numbers
  - One-house source of truth → many documents → all documents agree

### Goal

Harden SCAFFOLD from "export opens correctly" to "all documents agree and
the system handles imperfect user input honestly" through four incremental
waves with regression guards protecting the existing golden-path chat flow.

### Wave A — Prompt Robustness (Low Refactor)

Add live E2E scenarios for incomplete/typo/golden brief inputs. Test behavior
contracts, not exact wording. Prove the system does not crash, hallucinate,
or silently invent critical values on incomplete input.

**Deliverables:**
- Live E2E test: incomplete prompt ("want to build a 2-story house") →
  system asks follow-up or shows unresolved fields, no fake critical values
- Live E2E test: typo prompt (misspelled Thai words) → system catches main
  intent or asks politely, no crash
- Live E2E test: partial forgot prompt (has floors+rooms but missing
  land area/budget) → system generates draft as preliminary, marks missing
  fields
- Existing golden brief test remains untouched (additive only)

**Regression Guard:**
- Before any code change, lock baseline: chat route opens, composer visible,
  send works, API returns response, assistant message renders on live deploy
- Any wave A commit must pass CI + CD + all 5 post-deploy gates unchanged

### Wave B — Source Status / `!` Tooltip UX (Medium Refactor)

Add UI markers for unresolved/inferred/preliminary fields with accessible
tooltips. Backend must emit field-level status (verified / preliminary /
needs_data) in brief response.

**Deliverables:**
- Backend contract: brief response includes per-field `source_status`
  (verified | preliminary | needs_data | inferred) where supported
- Frontend: `!` icon on unresolved/inferred fields, focusable, with
  `aria-label` and tooltip explaining status
- Live E2E: incomplete prompt → assert `!` tooltip appears on at least
  one inferred/missing field
- Accessibility: tooltip works on hover and focus, readable by screen
  reader, tested on mobile viewport

**Regression Guard:**
- Chat invariant tests from Wave A still pass
- Visual gate still GREEN on all viewports
- No new critical console errors

### Wave C — Cross-Artifact Consistency (Medium-High Refactor)

Prove BOQ PDF, BOQ XLSX, DXF dimensions, and source model agree. Implement
normalized row comparison, not layout matching. Join by shared keys
(dim_id, item_code) per SCAFFOLD_CAD_QUALITY_GATE.md §9.

**Deliverables:**
- Normalized comparison: BOQ PDF rows vs BOQ XLSX rows → item_code,
  description, unit, quantity, amount must agree within tolerance
- CAD dimension comparison: dim_source_map expected_mm vs DXF DIMENSION
  measurement → must agree within tolerance_mm per entry
- Cross-artifact drift detection: if any pair disagrees beyond tolerance,
  fail the test (not the file-open, but the value agreement)
- Tolerance policy: comma formatting, unit display format, rounding within
  spec do NOT fail. Out-of-tolerance values, missing items, wrong units,
  or fabricated source_status DO fail.

**Regression Guard:**
- All Wave A + B tests still pass
- All 5 post-deploy gates still GREEN
- file-open tests still pass (new tests are additive)

### Wave D — Deep CAD/PDF/DXF Shared `dim_id` Traceability (High Refactor)

Reach the full `SCAFFOLD_CAD_QUALITY_GATE.md` §9 target without a big-bang
rewrite. Every Wave D change is sliced behind regression guards.

**Deliverables:**
- Emit `dim_source_map` during generation, not post-hoc reconstruction
- Attach SCAFFOLD XDATA `dim_id` to acceptance DXF DIMENSION entities
- Add a PDF trace mechanism for the same `dim_id` where supported (visible token,
  metadata/annotation, or deterministic evidence JSON referenced by manifest)
- Parser/verdict joins source → DXF → PDF by shared `dim_id`
- Out-of-tolerance drift fails with exact `dim_id`
- `source_status="verified"` allowed only when real source + parser proof exists

**Regression Guard:**
- Existing golden Brief live E2E remains unchanged and passing
- Incomplete/typo/partial-forgot scenarios remain passing
- BOQ PDF/XLSX normalized comparison remains passing
- All 5 post-deploy gates remain GREEN after each Wave D slice
- If chat, visual, file-open, or live-e2e regresses, stop and fix before continuing

### UAT Criteria

- [ ] Wave A: 3 new live E2E scenarios pass (incomplete, typo, partial-forgot)
- [ ] Wave A: existing golden brief test unchanged and passing
- [ ] Wave A: baseline regression harness locks chat invariant before any
      code change
- [ ] Wave B: `!` tooltip visible on unresolved/inferred fields after
      incomplete prompt
- [ ] Wave B: tooltip has `aria-label`, works on hover+focus, accessible
- [ ] Wave B: backend emits per-field `source_status` in brief response
- [ ] Wave C: BOQ PDF normalized rows match BOQ XLSX normalized rows
- [ ] Wave C: DXF dimensions match dim_source_map within tolerance
- [ ] Wave C: no cross-artifact drift (source → PDF → DXF → XLSX agree)
- [ ] Wave D: `dim_source_map` emitted during generation with stable `dim_id`
- [ ] Wave D: DXF DIMENSION entities carry SCAFFOLD XDATA `dim_id`
- [ ] Wave D: PDF dimension labels/metadata/evidence trace to the same `dim_id`
- [ ] Wave D: parser/verdict joins source ↔ DXF ↔ PDF and fails exact drift
- [ ] Wave D: no artifact claims verified source without source + parser proof
- [ ] All 5 post-deploy gates GREEN after each wave (smoke, catalog-guard,
      file-open, visual, live-e2e)
- [ ] No existing test deleted or weakened
- [ ] Review packet per REVIEW_PACKET_CONTRACT.md produced

### Key Contracts

- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` §9 Cross-Artifact Consistency
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`

### Execution Policy

- Incremental waves: Wave A → CI → CD → verify → Wave B → CI → CD → verify → Wave C → CI → CD → verify → Wave D slices
- No big-bang refactor across multiple subsystems in one commit
- Each wave commit must pass full CI + CD + post-deploy gates
- If any wave breaks existing chat behavior, stop and fix before proceeding

---

> **Phase 20 complete:** Inventory created at `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md`.
> **Phase 21 in execution:** Code changes under review. Continuation roadmap for Phases 22–24 at `21-ROADMAP-TO-24.md`.
> **Phases 22–24:** Detailed planning artifacts in the continuation roadmap — go/no-go gate requires Phase 21 verification.

---

## Timeline Summary

| Phase | Name | Status | Evidence |
|-------|------|--------|----------|
| **Phase 28 / 28I** | Engineer-Ready CAD And Cross-Artifact Baseline | 28I CLOSURE IN EXECUTION; CAD EXPORT FAIL | Earlier baseline `0536838` accepted with limits; current `dbbcf8b` CD `33975818580` live gates fail/native skipped. Follow existing 28I-21–38 and `src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`. |
| 1–6 | DB Schema + Migrations + ORM | ✅ COMPLETE | 43+ tables, 18 migrations, Neon live |
| 7 | Auth + Session + Rate Limit + Policy | ✅ COMPLETE | Cloud Run deployed, 12 tests |
| 7B-lite | Async Export (no Redis) | ✅ COMPLETE | BackgroundTasks, 5 tests |
| 8 | API Completion | ✅ COMPLETE | 24 routers, 28+ endpoints |
| 8B | Model Runtime | ✅ COMPLETE | Spec versioning, assumptions |
| 9 | Validation Engine | ✅ COMPLETE | 16 rules, diff-based revalidation |
| 10 | Frontend Foundation | ✅ COMPLETE | React 19, code-split 234KB |
| 11 | Brief Mode + Spec | ✅ COMPLETE | Multi-turn NLP, 53 tests |
| 12A | Canvas 2D | ✅ COMPLETE | Konva.js, 10 components |
| 12B/14 | Calculators Full | ✅ COMPLETE | 9 disciplines, 346 tests |
| 13 | Doc Gen MVP | ✅ COMPLETE | 16 generators |
| 15 | AI Governance | ✅ COMPLETE | Quota gate, audit middleware |
| 16 | RAG Pipeline | ✅ COMPLETE | pgvector, embeddings, Cloud Run RAG |
| 17 | Doc Gen Complete + Schedule | ✅ COMPLETE | Package bundles |
| 18 | Engineer Sign-off | ✅ COMPLETE | Liability events |
| **Post-18** | CI/CD + Golden Tests | ✅ COMPLETE | 170 tests, 5-gate CI, CD 9/9 GREEN |
| **Post-18** | Production Recovery (Track A) | ✅ COMPLETE | Cloud Run web portal live, frontend smoke 3/3 |
| **Post-18** | Confidence Gate (Track B1) | ✅ COMPLETE | Golden 170 pre-deploy gate |
| **Post-18** | Confidence Gate (Track B2-B4) | ⏳ PENDING | Runtime budget, weekly regression, cloud tests |
| **Phase 20** | C1: Secrets & IAM Inventory | ✅ COMPLETE | Inventory created, 10 findings, no secret leaks |
| **Phase 21** | C3: Service-to-Service Auth | ⚡ IN EXECUTION | P0, 1-2d, deps: Phase 20 |
| **Phase 22** | C2: Secret Manager Migration | 📋 PLANNED | P0, 1-2d, deps: Phase 20 |
| **Phase 23** | C4: Rollback / Canary Deploy | 📋 PLANNED | P1, 1-2d |
| **Phase 23.5** | Production Test Hardening / DoD Evidence Foundation | 📋 PLANNED | Hold Phase 24 until evidence foundation reviewed |
| **Phase 23.6** | Document Generator Implementation (A2/E3/E4/X2/E2) | ✅ COMPLETE | 24 generators, CI+CD green, Alembic migration fix |
| **Phase 23.7** | Visual Live Gate + Live Acceptance + LOD Compliance | ✅ ACCEPTED | All post-deploy GREEN, CD 17/17, visual 6/6, accepted NEEDS_EVIDENCE recorded |
| **Phase 24** | Final Product Readiness Gate | ✅ COMPLETE | All 5 post-deploy gates GREEN (CD 26636047947), file-open, live-e2e, visual, smoke, catalog-guard |
| **Phase 25** | Brief Robustness + Cross-Artifact Consistency + UX Hardening | 📋 PLANNED | 4 waves: prompt robustness + tooltip UX + BOQ/PDF-XLSX + deep CAD/PDF/DXF dim_id traceability |
| 19 | Pre-launch Hardening | ⛔ EXCLUDED | Only if user requests |

---

## Review Gate Log

| Round | Reviewer | Verdict | Issues |
|-------|----------|---------|--------|
| 1 | GPT CLI | FAIL | 12 issues (dependency gaps, governance late, doc gen too large, no test strategy, timeline optimistic) |
| 2 | GPT CLI | FAIL | 4 issues (AI governance before NLP, validation UAT timing, calculator-doc dependency, doc enumeration) |
| Final | Cipher | CONDITIONAL PASS | All 12+4 issues addressed. Remaining risk: timeline assumes no blockers on U01-U09 unresolved decisions. |

### Cipher's Assessment

**Directionally correct. Remaining risks:**
1. U01 (Geometry strategy) unresolved — affects Canvas 2D (Phase 12)
2. Timeline assumes solo/small team — 40 weeks is aggressive
3. Calculator parity with Mozart — unknown complexity until spike (Phase 12B)

**Recommendation:** Resolve U01 before starting Phase 12. Start Phase 7 immediately.
