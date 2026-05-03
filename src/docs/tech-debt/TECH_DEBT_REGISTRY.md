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

## Review Schedule

- **Before Phase 4 (Discipline Runtime):** Review TD-001 — codebase growing, worth it yet?
- **Before Phase 6 (Drawing/Export):** Full tech debt audit before production readiness
- **Before Phase 13 (Document Generation):** Review TD-004 — background jobs needed for export
- **Before Phase 15 (Daily Rollup Worker):** TD-004 MUST be resolved — arq requires Redis
