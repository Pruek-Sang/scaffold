# Tech Debt Registry — SCAFFOLD

> Decisions deferred, features designed but not built, and known shortcuts.
> Review before each milestone to decide what to promote.

---

## Active Debt

### TD-001: In-House Code Muncher (jcodemunch Replacement)

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — not worth building now |
| **Design doc** | `src/docs/50_LLM_WIKI/in-house-code-muncher-design.md` |
| **Decision date** | 2026-05-03 |
| **Deferred until** | Codebase exceeds ~1000+ files OR review token costs become dominant bottleneck |
| **Why deferred** | Current `read offset` + `grep` + `summary` flow covers 90%+ of token savings. Building 5-tool MCP server for marginal 10-20% gain is overkill. |
| **What we use instead** | `read` with offset/limit, `grep`, Cipher's own summarization before review |
| **Reserved path** | `src/ai/mcp/code_muncher_server.py` |

---

### TD-002: CI/CD Hardening and Production Deploy Completion

| Field | Value |
|-------|-------|
| **Status** | 🟡 Active — partially mitigated; CD path now isolated to SCAFFOLD registry |
| **Source** | CI/CD implementation review after `ci-required.yml` and `ci-cd.yml` creation |
| **Decision date** | 2026-05-03 |
| **Affected files** | `.github/workflows/ci-required.yml`, `.github/workflows/ci-cd.yml`, `Docker/Dockerfile.frontend`, `src/frontend/package.json`, `src/frontend/package-lock.json` |
| **Why deferred** | Current priority is to establish a working PR gate and deploy skeleton. Production deploy target and final release strategy are not decided yet. |
| **Risk if ignored** | CI confusion, non-deterministic frontend installs, incomplete deploy automation, unsafe production schema rollout, and weaker supply-chain guarantees. |

#### Completed / Mitigated Items

- ✅ Legacy `.github/workflows/ci.yml` removed to prevent duplicate CI/CD runs and branch protection confusion.
- ✅ `ci-cd.yml` no longer targets GHCR; Docker pushes now resolve to Google Artifact Registry repository `scaffold` only.
- ✅ `ci-cd.yml` now includes a safety guard that fails before push if project, region, repository, or service image path does not match SCAFFOLD.
- ✅ SCAFFOLD Artifact Registry repository exists at `asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold`.
- ✅ `ci-required.yml` now includes an unconditional `actionlint` job wired into `ci-pass`.
- ✅ Frontend dependency installation is deterministic via committed `src/frontend/package-lock.json` and `npm ci` in CI/CD and Docker builds.
- ✅ SARIF uploads are fork-safe in PR workflows and explicitly non-PR-only in CD.

#### Debt Items

1. **Remove or disable legacy CI workflow**
   - Status: ✅ Completed — `.github/workflows/ci.yml` was removed.
   - Previous risk: duplicate CI runs, branch protection confusion, and unclear required checks.

2. **Add GitHub Actions static validation**
   - Status: ✅ Completed — `ci-required.yml` now runs `actionlint` on every PR/manual run and includes it in `ci-pass`.
   - Previous risk: YAML/expression mistakes only surfaced after push.

3. **Make frontend dependency installation deterministic**
   - Status: ✅ Completed — `src/frontend/package-lock.json` is committed, workflows use `npm ci`, and `Docker/Dockerfile.frontend` uses `npm ci`.
   - Previous risk: CI could drift when transitive dependency versions changed.

4. **Decide real deployment target**
   - `ci-cd.yml` now pushes images to SCAFFOLD's Google Artifact Registry repository, but deploy job is still a structured placeholder.
   - Risk: pipeline is CD-shaped but not actual continuous delivery.
   - Target fix: implement Cloud Run deployment for `scaffold-gateway` and `scaffold-frontend` without touching existing `frontend`, `gateway`, `sigma-*`, `mozart-*`, or other services.

5. **Add staging/production migration strategy**
   - CI validates Alembic migrations against a service container, but deploy does not yet run migrations against staging/production Neon.
   - Risk: application deploy can race ahead of schema changes and fail at runtime.
   - Target fix: add gated Alembic migration step before app rollout, with rollback policy documented.

6. **Separate real integration tests from production database**
   - Current CI/CD design discussion allows real DB/API integration tests, but the safe target database is not finalized.
   - Risk: CI or integration tests can accidentally write destructive test data into production, repeating the class of failure already experienced in sigma-alpha.
   - Target fix: create a dedicated Neon CI branch or staging database for live integration tests; reserve production DB access for post-deploy smoke tests that are read-only or explicitly transaction-scoped.

7. **Harden Trivy action pinning**
   - Trivy currently uses `aquasecurity/trivy-action@master`.
   - Risk: mutable action reference can change behavior without review.
   - Target fix: pin to a version tag or commit SHA during security hardening.

8. **Make SARIF upload fork-safe**
   - Status: ✅ Completed — PR SARIF upload is guarded against forked PRs; CD SARIF upload is guarded as non-PR only.
   - Previous risk: external PRs could fail for permission reasons unrelated to code quality.

9. **Scan production images before publishing deployment tags**
   - Current CD pushes images to SCAFFOLD's Google Artifact Registry before blocking Trivy scan.
   - Risk: vulnerable images can exist in registry even if deploy is stopped.
   - Target fix: scan local image before push or push quarantine tags first, then promote tags after scan passes.

10. **Finalize branch protection rules**
   - Required GitHub check should point to `ci-pass` from `ci-required.yml`.
   - Risk: old/incorrect checks may allow bad merges or block good PRs.
   - Target fix: configure branch protection after first successful workflow run.

#### Promotion Trigger

Promote TD-002 to active implementation when either:
- deploy target is selected, OR
- first production/staging deployment is scheduled, OR
- branch protection is being finalized for `main` / `develop`.

---

### TD-003: Redis / Queue / Cache Layer Deferred

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — not required for current BIM-native phase |
| **Source** | Review of legacy CI Redis service and BIM-native roadmap needs |
| **Decision date** | 2026-05-03 |
| **Affected areas** | Backend cache, background jobs, realtime collaboration, RAG cache, CI service containers |
| **Why deferred** | Current backend/API, database, CRUD, CI/CD, and early RAG planning do not require Redis. Adding it now would create unnecessary infrastructure, secrets, cost, and CI complexity. |
| **Risk if ignored** | Low for current phase. Risk increases when long-running jobs, realtime collaboration, rate limiting, or high-volume RAG caching become active requirements. |
| **What we use instead** | PostgreSQL/Neon for persistent state; GitHub Actions PostgreSQL service container for CI tests; no Redis service until a concrete runtime dependency exists. |

#### Deferred Use Cases

1. **RAG / LLM response cache**
   - Useful when repeated prompt/context calls become expensive or slow.
   - Not required while RAG service shape is still being designed.

2. **Background job queue**
   - Useful for drawing export, BOQ generation, batch calculations, OCR, and long-running pipeline runs.
   - Not required until SCAFFOLD has worker services or async job execution.

3. **Realtime collaboration / WebSocket presence**
   - Useful for multi-user project editing, live design sessions, or room-level collaboration.
   - Not required for current CRUD/API phase.

4. **Rate limiting / distributed locks**
   - Useful once public traffic, paid LLM calls, or concurrent design runs need protection.
   - Not required before public production traffic.

#### Promotion Trigger

Promote TD-003 to active implementation when any of these become true:
- a worker service is introduced,
- RAG/LLM cache hit rate becomes a cost or latency bottleneck,
- realtime collaboration is scheduled,
- public API rate limiting becomes required,
- design/export jobs need queue-backed status tracking.

---

### TD-004: Redis Provisioning + arq Worker Pool + Rate Limit Upgrade (ex-Phase 7B)

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — มีคนค่อยใช้ (จนกว่าจะมี user จริง) |
| **Source** | Phase 7 architecture decision — Redis ยังไม่จำเป็นสำหรับ 0-user platform |
| **Decision date** | 2026-05-04 |
| **Affected areas** | Rate limiting, background jobs, TOTP session flags, arq worker pool |
| **Why deferred** | ตอนนี้ไม่มี user จริง — Cloud Run ทำงาน 1 instance, rate limiting ใช้ in-memory (slowapi) เพียงพอ, ไม่มี background job ที่ต้อง queue, TOTP session ใช้ DB column แทน Redis flag, Provisioning Upstash Redis = cost + ops overhead โดยไม่มีประโยชน์ทันที |
| **Risk if ignored** | ต่ำ — ถ้ามี user 10+ พร้อมกันหรือเปิดเกิน 1 Cloud Run instance → rate limit ไม่แชร์ระหว่าง instance |
| **What we use instead** | Phase 7: slowapi (in-memory rate limit), PostgreSQL `admin.auth_sessions` (session + TOTP flag), ไม่มี background job |
| **Promotion trigger** | มี user จริง 10+ concurrent หรือ Cloud Run scale > 1 instance หรือ background job จำเป็น (drawing export, BOQ generation, daily rollup) |

#### Scope (เมื่อ promote แล้วทำอะไรบ้าง)

1. **Provision Upstash Redis** — `rediss://` TLS connection, Cloud Run secret
2. **ย้าย rate limit** — จาก in-memory slowapi → Redis sliding window counter
3. **เพิ่ม arq worker pool** — background job infrastructure
   - Job queue API: `POST /api/v1/jobs` → 202 + job_id → `GET /api/v1/jobs/{id}` → status
   - Job states: queued → running → completed / failed
   - Dead-letter queue after 3 retries
   - Job status persisted in DB
4. **ย้าย TOTP session flag** — จาก DB column → Redis `2fa:{session_id}` TTL key
5. **อัปเดต health check** — Redis เปลี่ยนจาก non-critical → critical dependency

#### ไฟล์ที่ต้องสร้าง/แก้เมื่อ promote

| ไฟล์ | การเปลี่ยนแปลง |
|------|-----------------|
| `src/backend/app/auth/rate_limit.py` | ย้ายจาก slowapi → Redis sliding window |
| `src/backend/app/middleware/rate_limit.py` | ASGI middleware ใช้ Redis client |
| `src/backend/app/core/config.py` | เพิ่ม `REDIS_TLS`, rate limit Redis-specific config |
| `src/backend/app/api/health.py` | Redis → critical check |
| `src/backend/app/workers/` | NEW: arq worker + job handlers |
| `src/backend/app/api/jobs.py` | NEW: job queue API |
| `src/backend/app/models/jobs.py` | NEW: job status ORM model |
| `src/database/migrations/versions/009_jobs.py` | NEW: job status table |
| Cloud Run config | เพิ่ม Upstash Redis secret volume |

#### Original ROADMAP reference

Phase 7B เดิมใน ROADMAP: "Background Job Infrastructure (2 weeks)" — depends on Phase 7, blocks Phase 13, Phase 15

---

## Resolved Debt

*None yet — project is early stage.*

---

## XFail Debt (Test Quality)

> **Policy:** `src/docs/testing/xfail-policy.md`
> **Budget file:** `xfail_budget.yml`
> **Closure requires:** reading xfail-policy.md + budget check + PR

### TD-005: asyncpg Connection Pool Race in Test Fixtures (XF-POOL-RACE)

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — xfail applied, fix in Phase 8 Wave 5 |
| **Source** | CI ephemeral PG — `asyncpg.exceptions.InterfaceError: cannot perform operation: another operation is in progress` |
| **Decision date** | 2026-05-05 |
| **Affected tests** | ~15 tests (test_auth.py, test_totp.py, test_session_isolation.py) |
| **Root cause** | Conftest `async_client` fixture reuses asyncpg connection across concurrent tasks. `ASGITransport` + SQLAlchemy async session sharing causes pool race. |
| **Risk if ignored** | Medium — same pattern may exist in production request handlers under load |
| **Target fix** | Refactor conftest to use isolated connection-per-test or transaction-rollback pattern |
| **Closes when** | Tests pass 50x in a loop without flake on ephemeral PG |
| **Budget** | XF-POOL-RACE count → 0 by Phase 8 Wave 5 exit |

### TD-006: PG Version Mismatch — updated_at Trigger Tests (XF-PG-TRIGGER)

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — xfail applied, fix in Phase 8 Wave 5 |
| **Source** | `test_wave_1_catalog_price.py::TestMigrationLiveDB` — trigger tests fail on PG 16-alpine |
| **Decision date** | 2026-05-05 |
| **Affected tests** | 4 tests (test_updated_at_trigger_catalog_entries, price_books, standard_profiles; test_insert_select_round_trip) |
| **Root cause** | CI uses `postgres:16-alpine` while production Neon is PG 16 (non-alpine). Alpine variant has different trigger behavior or timezone handling. |
| **Risk if ignored** | Low for test — but PG version divergence between CI and prod is a CI hygiene defect |
| **Target fix** | Pin CI PG service container to match production Neon PG version exactly |
| **Closes when** | All trigger tests pass on CI ephemeral PG; CI PG version == production PG version |
| **Budget** | XF-PG-TRIGGER count → 0 by Phase 9 |

### TD-007: Auth Tests Assume Implicit DB State (XF-AUTH-STATE)

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — xfail applied, fix in Phase 8 Wave 4-5 |
| **Source** | Auth integration tests fail on ephemeral PG because they depend on specific DB state (seeded users, role assignments) that doesn't exist in CI |
| **Decision date** | 2026-05-05 |
| **Affected tests** | ~10-15 tests (test_auth.py auth flow tests, test_rbac.py role tests) |
| **Root cause** | Tests rely on `test_user` fixture assumptions or implicit data that isn't seeded. `conftest.py` creates a test user but tests need specific users with specific roles. |
| **Risk if ignored** | Medium — auth is the security layer; tests failing means we can't verify auth doesn't regress |
| **Target fix** | Refactor auth tests to seed their own state via fixtures with no implicit dependencies; ensure seed_roles.py provides enough data for all role-dependent tests |
| **Closes when** | All auth tests pass on ephemeral PG without xfail |
| **Budget** | XF-AUTH-STATE count → 0 by Phase 8 Wave 5 exit |

### TD-008: CRUD Test State Dependency (XF-LEGACY → reclassify)

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — xfail applied, MUST reclassify within 1 phase |
| **Source** | Various CRUD integration tests fail on ephemeral PG (catalog, projects, floors, rooms, elements, specs, conversations) |
| **Decision date** | 2026-05-05 |
| **Affected tests** | ~20-30 tests across 7 CRUD test files |
| **Root cause** | Tests create entities but don't clean up properly, causing UK violations on subsequent runs. Also some tests assert `not_found` behavior that requires empty DB state. |
| **Risk if ignored** | Medium — CRUD is the data layer; untested CRUD = silent data corruption risk |
| **Target fix** | Triage each failing CRUD test individually into XF-AUTH-STATE, XF-POOL-RACE, or fix inline |
| **Closes when** | All XF-LEGACY reclassified into specific reason codes; targeted fixes applied |
| **Budget** | XF-LEGACY count → 0 by Phase 9 (hard deadline — no XF-LEGACY enters Phase 10) |

### TD-009: XFail Budget Ratchet Infrastructure

| Field | Value |
|-------|-------|
| **Status** | 🟡 Active — needs CI enforcement step |
| **Source** | Claude Opus xfail lifecycle policy recommendation |
| **Decision date** | 2026-05-05 |
| **Affected files** | `xfail_budget.yml`, `ci-cd.yml` (backend-test-gate) |
| **Root cause** | Without ratchet, xfail count can silently grow, defeating the purpose |
| **Target fix** | 1. Create `xfail_budget.yml` with per-phase budget; 2. Add CI step that counts xfail markers and fails if over budget |
| **Closes when** | CI step active + budget file committed + budget enforced on every PR |

---

### TD-010: Track B B2 Runtime Budget

| Field | Value |
|-------|-------|
| **Status** | 🟡 Pending |
| **Source** | `.planning/ROADMAP.md`, `.planning/STATE.md` |
| **Decision date** | 2026-05-18 |
| **Affected areas** | CI/CD pipeline, runtime budget, developer feedback loop |
| **Why pending** | Monitoring and enforcing CI duration over multiple runs is pending. |
| **Risk if ignored** | CI duration may exceed acceptable limits, slowing feedback loops and increasing cost. |
| **Target fix** | Define runtime budget thresholds, collect timing evidence, and optimize or split tests when the budget is exceeded. |

### TD-011: Track B B3 Weekly Regression Testing

| Field | Value |
|-------|-------|
| **Status** | 🟡 Pending |
| **Source** | `.planning/ROADMAP.md`, `.planning/STATE.md` |
| **Decision date** | 2026-05-18 |
| **Affected areas** | Regression testing, CI scheduling, release confidence |
| **Why pending** | Weekly regression schedule at 1x/week per user decision is pending. |
| **Risk if ignored** | Regressions in existing functionality may remain undetected for too long. |
| **Target fix** | Establish scheduled weekly regression workflow and publish pass/fail evidence. |

### TD-012: Track B B4 Move Heavy Tests to Cloud

| Field | Value |
|-------|-------|
| **Status** | 🟡 Pending |
| **Source** | `.planning/ROADMAP.md`, `.planning/STATE.md` |
| **Decision date** | 2026-05-18 |
| **Affected areas** | Testing infrastructure, Drive C safety, developer ergonomics |
| **Why pending** | Heavy verification still needs to move to CI/cloud to keep local Drive C safe. |
| **Risk if ignored** | Local heavy tests can consume disk/CPU, destabilize the development machine, and slow iteration. |
| **Target fix** | Move computationally heavy verification to cloud/CI and keep local checks lightweight by default. |

### TD-013: Branch Protection Manual Restore

| Field | Value |
|-------|-------|
| **Status** | 🟡 Pending |
| **Source** | `.planning/STATE.md` |
| **Decision date** | 2026-05-18 |
| **Affected areas** | GitHub repository settings, merge safety |
| **Why pending** | GitHub branch protection settings require manual restore. |
| **Risk if ignored** | Required checks, approvals, or admin enforcement may remain inconsistent, allowing unsafe merges. |
| **Target fix** | Restore branch protection manually, then document or automate the restoration procedure. |

### TD-014: RAG Embedding Generation Outstanding

| Field | Value |
|-------|-------|
| **Status** | 🟡 Pending |
| **Source** | `.planning/STATE.md`, `.planning/ROADMAP.md` |
| **Decision date** | 2026-05-18 |
| **Affected areas** | RAG pipeline, semantic search, retrieval quality |
| **Why pending** | 53 chunks exist but 0 have embeddings; embedding pipeline has not yet been run. |
| **Risk if ignored** | Semantic search and RAG query quality remain degraded or non-functional. |
| **Target fix** | Execute and verify the RAG embedding pipeline for all document chunks. |

### TD-015: Artifact Smoke Non-Blocking Due to `spec_generated=False`

| Field | Value |
|-------|-------|
| **Status** | 🟡 Pending |
| **Source** | `.planning/ROADMAP.md`, `.planning/STATE.md` |
| **Decision date** | 2026-05-18 |
| **Affected areas** | CI/CD, artifact generation, NLP backend behavior |
| **Why pending** | Artifact smoke is non-blocking while `spec_generated=False` tracks a backend NLP gap. |
| **Risk if ignored** | Artifact generation regressions may be hidden by a non-blocking smoke gate. |
| **Target fix** | Resolve the backend NLP gap causing `spec_generated=False`, then restore artifact smoke as a blocking confidence gate when appropriate. |

### TD-016: XLSX Export `inlineStr` Cell Type Incompatible with `read-excel-file`

| Field | Value |
|-------|-------|
| **Status** | ✅ Closed — CD run `26709773085` and `26713039714` post-deploy-live-e2e pass; XLSX generators use shared strings (`t="s"`) with explicit guards; regression tests `test_boq_arch_no_inline_str_cells` + `test_schedule_xlsx_no_inline_str_cells` in `test_xlsx_content.py` confirm no inlineStr cells. Closed 2026-05-31. |
| **Source** | CD run `26331086781` post-deploy-live-e2e failure |
| **Decision date** | 2026-05-23 |
| **Affected areas** | XLSX export generators, frontend E2E live integration test, BOQ documents (BOQ-ARCH, BOQ-ELEC, BOQ-SAN, BOQ-CONC, BOQ-DW, schedules) |
| **Root cause** | Backend XLSX generators (via `openpyxl` or equivalent) emit cells with `t="inlineStr"` (inline string) at row A36+ in certain BOQ sheets. The frontend's `read-excel-file` library (used in `live-integration.spec.ts` line 78) does not support the `inlineStr` cell type and throws: `Error: Unsupported "inline string" cell value structure: <c r="A36" s="3" t="inlineStr"></c>`. Retried 3 times, all fail. |
| **Error trace** | `parseCellValue → parseCell → parseCells → parseSheet → readXlsx → readXlsxFileContents → readXlsxFileNode → expectXlsxParses → live-integration.spec.ts:440` |
| **Risk if ignored** | High — frontend cannot parse any BOQ XLSX that contains inline strings; live E2E test permanently blocked; post-deploy-live-gate never passes. |
| **Target fix options** | **Option A (backend fix):** Change XLSX generator to use shared strings (`t="s"`) instead of inline strings — set `ws.cell().value = "text"` (openpyxl default) and avoid `ws.cell().data_type = "s"` override. **Option B (frontend fix):** Upgrade `read-excel-file` to version that supports `inlineStr`, or switch to `xlsx` or `exceljs` parser. **Option C (both):** Fix backend + upgrade frontend for defense-in-depth. |
| **Closes when** | `post-deploy-live-e2e` passes `expectXlsxParses` for all BOQ documents on deployed Cloud Run with real data. |
| **Blocking commit** | `a31800453e9c6bf099156bcd88e86404edd2cf07` — seed sys.path fix commit where this was first observed as the only remaining CD failure. All 3 other post-deploy jobs (smoke, catalog-guard, live-file-open) already pass at this commit. |
| **Related files** | `src/backend/app/services/generators/` (all BOQ generators), `src/frontend/e2e/live-integration.spec.ts` (line 78: `readXlsxFile`), `src/backend/app/services/calculators/boq.py` |
| **Note** | This is a pre-existing product bug in the XLSX generation pipeline, NOT a regression from the SlowAPI FailOpenLimiter or async driver normalization fixes (commits `1992612` and `a318004`). It was hidden while register returned 500 because the E2E test never reached the XLSX download step. |

---

## Review Schedule

- **Before Phase 4 (Discipline Runtime):** Review TD-001 — codebase growing, worth it yet?
- **Before Phase 6 (Drawing/Export):** Full tech debt audit before production readiness
- **Before Phase 13 (Document Generation):** Review TD-004 — background jobs needed for export
- **Before Phase 15 (Daily Rollup Worker):** TD-004 MUST be resolved — arq requires Redis
