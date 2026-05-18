# Phase 21: C3 Service-to-Service Auth — Research

**Date:** 2026-05-18
**Researcher:** deepseek-coder (research mode)
**Status:** Complete

---

## 1. Current Architecture Summary

### 1.1 Gateway (`scaffold-gateway`) → RAG (`scaffold-rag`) Relationship

**Current state:** The Gateway and RAG share backend application code. Both are built from the same `src/backend/app/` package. RAG is a standalone FastAPI app at `src/ai/main.py` that mounts the same route modules (`app.api.rag`, `app.api.brief`) with the same auth dependencies.

**The Gateway calls RAG logic in-process** — not over HTTP. Both `src/backend/app/api/brief.py` (line 184) and `src/backend/app/api/rag.py` (lines 34, 50, 61, 77, 110) instantiate and call `RagService(db)` directly inside the Gateway process:

```python
# src/backend/app/api/brief.py:184
rag_result = await RagService(db).search(...)
```

**There is no existing Gateway-side HTTP client for external RAG calls.** No `RAG_SERVICE_URL`, `RAG_AUTH_MODE`, or ID-token acquisition exists in the codebase today. The RAG configuration in `config.py` only covers embedding-related settings (`RAG_EMBEDDING_MODEL`, `RAG_EMBEDDING_DIM`, `RAG_KNOWLEDGE_ROOT`) — no service URL or auth mode.

**The standalone `scaffold-rag` Cloud Run service** (defined in `Docker/Dockerfile.raft`) is currently deployed with `--allow-unauthenticated` (ci-cd.yml line 623) and uses `allUsers: roles/run.invoker` IAM binding (Phase 20, F-01). It is fully public.

### 1.2 RAG Endpoints

All RAG endpoints are defined in `src/backend/app/api/rag.py` and mounted by both the Gateway and the standalone RAG:

| Endpoint | Auth Required | Used In Smoke Tests |
|---|---|---|
| `GET /api/v1/rag/status` | `get_current_user` | `test_post_deploy_integration.py:97` ✅ |
| `POST /api/v1/rag/ingest/dry-run` | `require_role("Project Owner", "Design Engineer")` | No |
| `POST /api/v1/rag/ingest` | `require_role(...)` | No |
| `POST /api/v1/rag/search` | `get_current_user` | `test_post_deploy_integration.py:230` ✅ |
| `POST /api/v1/rag/eval/golden` | `require_role(...)` | No |

**These endpoints already require user JWT authentication** — the RAG service already validates user tokens via `get_current_user`/`require_role`. However, this is **application-level auth, not Cloud Run IAM auth**. A user with a valid JWT can currently call RAG directly without going through the Gateway.

### 1.3 Brief Mode RAG Citations

`src/backend/app/api/brief.py:184` calls `RagService(db).search()` directly in-process. Citations flow through the `RagCitation` schema (defined in `app.schemas.rag`) and are returned in the `BriefTurnResponse`. The citations are embedded in the assistant message metadata (brief.py:264-272) and returned as structured `RagCitation` objects (brief.py:290).

### 1.4 Health Checks

- **Gateway** (`src/backend/app/api/health.py`): `/health` (liveness, process-only), `/health/ready` (readiness — checks DB, Redis, VectorDB), `/health/startup` (startup — checks DB). All are internal container checks, not dependent on external Cloud Run services.
- **RAG standalone** (`src/ai/main.py:97-105`): `/health` (liveness, process-only). No readiness/startup probes. Internal container check only.
- **CD workflow** (`ci-cd.yml:641-695`): After deploy, runs direct `curl` health checks against each Cloud Run service's `/health` endpoint. These use the public Cloud Run URL.

### 1.5 CI/CD Deploy for RAG

In `ci-cd.yml:598-636`:

```yaml
gcloud run deploy "${SERVICE}" \
  --image="${IMAGE}" \
  --region="${REGION}" \
  --platform=managed \
  --allow-unauthenticated \
  --update-env-vars="ENVIRONMENT=${ENV}" \
  --update-env-vars="JWT_ALGORITHM=HS256" \
  --update-env-vars="DATABASE_SSL=true" \
  --update-env-vars="DEBUG=false" \
  --quiet
```

Key observations:
- Uses `--allow-unauthenticated` — must change to `--no-allow-unauthenticated`.
- Uses `--update-env-vars` (non-destructive) — correct pattern, preserves existing secret references.
- Comment on lines 614-618 says "DATABASE_URL and JWT_SECRET are already configured as secret references" — **Phase 20 confirmed this is FALSE** (F-07). No secret references exist on `scaffold-rag` today.
- The deploy uses `HS256` for `JWT_ALGORITHM` — this is used for user JWT validation within the RAG app itself (since RAG mounts the same auth dependencies).

### 1.6 Post-Deploy Smoke Tests

`scratch/test_post_deploy_integration.py` (run in ci-cd.yml:747):
1. Registers a throw-away user via the Gateway URL.
2. Logs in, gets a user JWT.
3. Tests: `test_rag_status_authenticated`, `test_brief_turn_citations_and_mapping_depth`, `test_rag_search_authenticated`.

**These tests call the Gateway, not the RAG directly.** The Gateway internally calls `RagService` in-process. So these tests will keep passing when the RAG Cloud Run service becomes private — as long as the Gateway's in-process RAG path is preserved and the Gateway's external RAG client path (if introduced) uses the same internal logic.

### 1.7 IaC / Control-Plane State

`src/deploy/infra/` is the IaC control-plane location per CONTEXT.md D-05 ("Manage service accounts and IAM using Terraform/IaC under `src/deploy/infra` as the preferred durable control plane"). Currently the `src/deploy/infra/` directory does not exist and must be created.

Phase 21 uses a durable, idempotent IaC-as-script approach (`src/deploy/infra/configure_rag_service_auth.sh`) rather than a full Terraform workspace. This satisfies CONTEXT.md D-05 because:
- It is a source-controlled artifact under `src/deploy/infra/`, not ad hoc inline gcloud commands.
- It is invoked from the CD workflow, providing the same durability and traceability as Terraform.
- It can be migrated to Terraform in Phase 22 without changing the security contract.

Rationale: A fresh CI runner with a Terraform local backend would not have persistent state, making `google_service_account` _not_ idempotent across runs. The script-based approach with `gcloud iam service-accounts describe` before `create` provides correct idempotence without requiring state persistence.

Full Terraformification of all Cloud Run services, deploy SAs, and broad IAM cleanup remains Phase 22 scope.

### 1.8 JWT_SECRET Ambiguity

Only one reference to `JWT_SECRET` exists in the codebase, in `src/ai/main.py:16`:

```python
# Auth is inherited from the mounted route modules (get_current_user,
# require_role). The RAG service requires the same JWT_SECRET as the
# gateway so that forwarded tokens validate correctly.
```

This comment is misleading for two reasons:
1. The RAG service **does not use** any `JWT_SECRET` env var for Cloud Run service-to-service auth. Cloud Run ID tokens are verified by Cloud Run's IAM layer.
2. The comment is about **user JWT validation** (the application-level auth dependency for user-facing endpoints in the RAG service). `JWT_ALGORITHM=HS256` is set as an env var, but there's no `JWT_SECRET` env var actually defined or consumed in config.py for HS256 HMAC key derivation.

The existing user auth in the RAG routes uses RS256 (PEM files) or HS256 (shared secret). The `JWT_ALGORITHM` env var switches between them. Running `JWT_ALGORITHM=HS256` with no `JWT_SECRET` set means it would fall back to `SECRET_KEY` ("change-me-in-production") for HMAC signing. **The stale comment should be corrected to clarify that user JWT validation uses `JWT_ALGORITHM` + `SECRET_KEY`/PEM, and Cloud Run service-to-service auth uses Google Cloud IAM ID tokens, not JWT_SECRET.**

---

## 2. Changes Needed (Read-Only Surface Analysis)

### 2.1 Gateway RAG Client — New Code Needed

| Item | Detail |
|---|---|
| **What** | A reusable HTTP client class/dependency for Gateway-to-standalone-RAG calls |
| **Key behaviors** | HTTP transport, timeout (e.g., 30s), retry (1-2 attempts), structured errors, production fail-closed |
| **ID token acquisition** | Use `google.auth.default()` + `google.auth.transport.requests.Request()` + ID token for `scaffold-rag` audience |
| **ID token caching** | Cache per safe lifetime (e.g., 60 min, but Google default is 1h; safer to refresh < lifetime) |
| **Config needed** | `RAG_SERVICE_URL` (str), `RAG_AUTH_MODE` (enum: `local-bypass` \| `google-id-token`), `RAG_TIMEOUT` (int) |

**New file likely:** `src/backend/app/services/rag/client.py`

### 2.2 Config Changes

| Field | New Settings in `config.py` |
|---|---|
| `RAG_SERVICE_URL` | `str = ""` — URL of standalone scaffold-rag (empty = in-process mode / local) |
| `RAG_AUTH_MODE` | `str = "local-bypass"` (dev default, production must reject this) |
| `RAG_TIMEOUT` | `int = 30` — HTTP client timeout in seconds |

**Validation:** In production (`ENVIRONMENT=production`), `RAG_AUTH_MODE=local-bypass` must be rejected. `RAG_AUTH_MODE=google-id-token` with `RAG_SERVICE_URL=""` (empty) must also be rejected because production must use the standalone `scaffold-rag`. Unknown auth mode values (anything other than `local-bypass` or `google-id-token`) must also raise a startup error. All three failure modes must be enforced at `Settings` construction time.

### 2.3 Service Account & IAM

| Item | Detail |
|---|---|
| **Gateway SA** | Create `scaffold-gateway-sa@{PROJECT_ID}.iam.gserviceaccount.com` |
| **IAM Binding** | Grant `roles/run.invoker` on `scaffold-rag` to `scaffold-gateway-sa` |
| **Gateway Runtime** | Change `scaffold-gateway` to run as `scaffold-gateway-sa` |
| **RAG IAM** | Remove `allUsers: roles/run.invoker` from `scaffold-rag` |

**Implementation vehicle (locked by CONTEXT.md D-05):** IaC-as-script under `src/deploy/infra/`. Create a durable, idempotent shell script `src/deploy/infra/configure_rag_service_auth.sh` that creates the Gateway SA, binds `roles/run.invoker`, and removes `allUsers`. The CD workflow calls `bash src/deploy/infra/configure_rag_service_auth.sh` — not inline ad hoc commands. This is IaC under `src/deploy/infra/` and can be migrated to Terraform in Phase 22. See PLAN.md Wave 2 Task 2.1 for details.

### 2.4 CI/CD Changes

| Location | Change | Rationale |
|---|---|---|
| `ci-cd.yml:623` | `--allow-unauthenticated` → `--no-allow-unauthenticated` | Remove public RAG access |
| `ci-cd.yml` (new step before RAG deploy) | `bash src/deploy/infra/configure_rag_service_auth.sh` | Create Gateway SA and bind IAM (idempotent) |
| `ci-cd.yml` (Gateway deploy) | `--service-account=scaffold-gateway-sa@...` | Run Gateway as dedicated SA |
| `ci-cd.yml:641-695` | Health checks updated (revision metadata instead of curl to private RAG) | Private RAG + no broad IAM |
| `ci-cd.yml:747` | Smoke tests remain unchanged (call Gateway, not RAG directly) | No change needed |

**New smoke test needed:** Direct unauthenticated RAG 403 verification. Place in `scratch/test_post_deploy_rag_auth.py` — called from CD workflow after deploy.

### 2.5 RAG Entrypoint Comment Fix

`src/ai/main.py` lines 14-18: Correct the stale `JWT_SECRET` comment. The RAG service authenticates user JWTs using `JWT_ALGORITHM` + `SECRET_KEY` (or PEM files). The Cloud Run service-to-service auth is handled by Cloud Run IAM, not the application.

### 2.6 Existing Test Surface

| Test File | Impact | Notes |
|---|---|---|
| `src/backend/tests/db/test_rag_pgvector.py` | Low — tests RagService in-process via DB session | No change needed |
| `src/backend/tests/unit/test_rag_brief_contract.py` | Low — pure unit tests | No change needed |
| `scratch/test_post_deploy_integration.py` | Low — calls Gateway, which will keep using internal RagService or new client | Should pass as-is |
| `scratch/test_post_deploy_brief.py` | Low — calls Gateway | Should pass as-is |

---

## 3. Verification Surfaces

| Check | How | When |
|---|---|---|
| Direct RAG 403 | `curl https://scaffold-rag-...a.run.app/health` → must return 403 or Cloud Run auth rejection | Post-deploy |
| Gateway RAG success | Run `scratch/test_post_deploy_integration.py` against Gateway URL → all pass | Post-deploy |
| IAM no `allUsers` | `gcloud run services get-iam-policy scaffold-rag` → no `allUsers` member | Post-IAM-change |
| IAM has Gateway SA | `gcloud run services get-iam-policy scaffold-rag` → shows `serviceAccount:scaffold-gateway-sa@...` as invoker | Post-IAM-change |
| Local bypass works | Set `RAG_AUTH_MODE=local-bypass` in dev → Gateway RAG flows work without GCP creds | Local test |
| Local bypass fails in prod | Set `RAG_AUTH_MODE=local-bypass` with `ENVIRONMENT=production` → Gateway startup fails | Unit test |
| CI golden tests | Full CI pipeline passes | PR |
| CD health checks | Gateway + Frontend + RAG health checks pass | CD |

---

## 4. Risks & Edge Cases

| Risk | Impact | Mitigation |
|---|---|---|
| RAG health check after `--no-allow-unauthenticated` | CD health check runs `curl` directly against RAG Cloud Run URL — will get 403 | The RAG health check in CD (ci-cd.yml:685-695) calls the RAG container's external URL. After removing public access, this `curl` will get a Cloud Run IAM rejection (403), not the application's 200. **Must either:** (a) authenticate the health check with Gateway SA credentials, or (b) rely on the container-internal health check via Cloud Run's internal health checks (container port check). Simplest fix: use `gcloud run services describe` to confirm service is deployed, or deploy with `--no-allow-unauthenticated` and use a different health check method. |
| Gateway SA creation fails | Gateway cannot be assigned new SA | Add retry or use fallback — but better to make it fail-stop in CD |
| Gateway SA does not yet exist for health check token acquisition | Gateway health check for RAG fails | Ensure SA is created BEFORE deploying Gateway with the new RAG client |
| ID token expiration | Gateway RAG calls fail if token is stale | Cache ID tokens and refresh before expiry (safe lifetime << token lifetime) |
| `local-bypass` vs production | Security bypass if production accidentally uses local mode | Startup validation: reject `local-bypass` when `ENVIRONMENT=production`; also reject unknown auth modes and empty `RAG_SERVICE_URL` in production |
| RAG internal route still requires user JWT | Even with Cloud Run IAM, the RAG application still validates user JWTs | This is correct — user auth and service auth are independent layers |
| Post-deploy integration tests call Gateway, not RAG | Tests may not prove Gateway→RAG auth works | Add a specific Gateway→RAG success check (via the Gateway's external RAG client proxy) |
| CD `--update-env-vars` does not accept `--no-allow-unauthenticated` | The `--no-allow-unauthenticated` flag is a deploy-time flag, not an env var | Add the flag directly to `gcloud run deploy` for scaffold-rag, alongside `--update-env-vars` |

---

## 5. Key File Reference

| File | Role | Likely Change |
|---|---|---|
| `src/backend/app/core/config.py` | Settings singleton | Add `RAG_SERVICE_URL`, `RAG_AUTH_MODE`, `RAG_TIMEOUT`; add production validation |
| `src/backend/app/services/rag/client.py` | **New** — Gateway RAG HTTP client | Create reusable client with ID-token support |
| `src/backend/app/services/rag/__init__.py` | Package init | Export new client |
| `src/backend/app/api/rag.py` | RAG API routes | Route-level change depends on architecture decision |
| `src/backend/app/api/brief.py` | Brief mode | Route-level change depends on architecture decision |
| `src/ai/main.py` | Standalone RAG entrypoint | Fix stale JWT_SECRET comment |
| `.github/workflows/ci-cd.yml` | CD pipeline | RAG deploy: `--no-allow-unauthenticated`, add SA creation, IAM binding, Gateway SA assignment; add RAG 403 smoke; fix health check for private RAG |
| `scratch/test_post_deploy_rag_auth.py` | **New** — RAG auth verification smoke | Test direct 403 + Gateway success |
| `src/backend/tests/unit/test_rag_client.py` | **New** — Unit tests for RAG client | Test token caching, auth mode switching, production fail-closed |
| `src/deploy/infra/configure_rag_service_auth.sh` | **New** — durable IaC script | Idempotent SA + IAM binding script; callable from CD |
| `src/deploy/infra/README.md` | **New** — IaC documentation | Documents inputs, behavior, migration path |
| `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` | Phase 20 inventory | Cross-reference after Phase 21 changes |

### No-Change Files (verified)

| File | Why No Change |
|---|---|
| `Docker/Dockerfile.rag` | RAG container composition unchanged |
| `src/backend/app/services/rag/service.py` | RAG business logic unchanged |
| `src/backend/app/models/rag.py` | ORM models unchanged |
| `src/backend/tests/db/test_rag_pgvector.py` | In-process DB tests, no auth dependency |
| `src/backend/tests/unit/test_rag_brief_contract.py` | Pure unit tests |
| `src/backend/app/api/health.py` | Gateway health checks unchanged — new RAG health check approach is in CD workflow, not app code |
| `.github/workflows/ci-required.yml` | PR gate — only relevant if new tests added to required CI |
