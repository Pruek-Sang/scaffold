# C1: Secrets & IAM Inventory

**Generated:** 2026-05-18
**Phase:** 20 (Track C1 — Phase 20)
**Scope:** Names, references, and categories only. No secret values. No literal env values.
**Verification status:** Mixed — see per-section markers (✅ live-verified | 📄 source-derived | ⚠️ unable to verify live)

---

## 1. Cloud Run Runtime Configuration

> **Verification status:** ✅ live-verified (via `gcloud run services describe` on 2026-05-18)

### 1.1 scaffold-gateway
| Env Var Name | Type | Value/Ref | Category | Evidence Source |
|---|---|---|---|---|
| `DATABASE_URL` | `secretRef` | `scaffold-database-url:1` | connection-string-secret | gcloud describe ✅ |
| `SECRET_KEY` | `secretRef` | `scaffold-secret-key:1` | signing-key-secret | gcloud describe ✅ |
| `ENVIRONMENT` | `value` | literal present | non-secret-config | gcloud describe ✅ |
| `JWT_ALGORITHM` | `value` | literal present | non-secret-config | gcloud describe ✅ |
| `DATABASE_SSL` | `value` | literal present | boolean-config | gcloud describe ✅ |
| `DEBUG` | `value` | literal present | boolean-config | gcloud describe ✅ |
| `CORS_ORIGINS` | `value` | literal present | origin-list-config | gcloud describe ✅ |
| `JWT_SECRET` | `absent` | not configured | — | gcloud describe ✅ |

**Runtime SA:** `203658178245-compute@developer.gserviceaccount.com` (default compute SA)

### 1.2 scaffold-rag
| Env Var Name | Type | Value/Ref | Category | Evidence Source |
|---|---|---|---|---|
| `ENVIRONMENT` | `value` | literal present | non-secret-config | gcloud describe ✅ |
| `JWT_ALGORITHM` | `value` | literal present | non-secret-config | gcloud describe ✅ |
| `DATABASE_SSL` | `value` | literal present | boolean-config | gcloud describe ✅ |
| `DEBUG` | `value` | literal present | boolean-config | gcloud describe ✅ |
| `DATABASE_URL` | `absent` | not configured | — | gcloud describe ✅ |
| `JWT_SECRET` | `absent` | not configured | — | gcloud describe ✅ |

**Runtime SA:** `203658178245-compute@developer.gserviceaccount.com` (default compute SA)

> **Note (F-07):** The ci-cd.yml deploy comment for RAG states "DATABASE_URL and JWT_SECRET are already configured as secret references on the Cloud Run service (set via Cloud Console or prior deploy)". However, live `gcloud run services describe scaffold-rag` shows NO secrets configured. These env vars appear to be absent in the RAG runtime. This finding is flagged in F-07.

### 1.3 scaffold-web-portal
| Env Var Name | Type | Value/Ref | Category | Evidence Source |
|---|---|---|---|---|
| *(no runtime env vars)* | — | Build-only: `VITE_SCAFFOLD_API_BASE_URL` | build-arg (from GitHub Variable) | gcloud describe ✅ |

**Runtime SA:** `203658178245-compute@developer.gserviceaccount.com` (default compute SA)

> The frontend Cloud Run container is an nginx static-file server. The only env-sensitive configuration is the build-time arg `VITE_SCAFFOLD_API_BASE_URL` (set from GitHub Variable `SCAFFOLD_GATEWAY_URL`). No runtime env vars exist.

---

## 2. GitHub Actions Secrets & Variables

> **Verification status:** 📄 source-derived (extracted from workflow files). `gh secret list` / `gh variable list` returned HTTP 404 — repo not accessible from current token. All names confirmed via regex extraction from 4 workflow files.

### 2.1 Secrets (names only)
| Secret Name | Used In Workflows | Consumer Service |
|---|---|---|
| `GCP_SA_KEY` | ci-cd.yml (deploy), nightly-rag-eval.yml (GCP auth) | GCP auth |
| `NEON_DATABASE_URL` | ci-required.yml (live regression), ci-nightly.yml (nightly regression) | Neon PostgreSQL |
| `GOOGLE_API_KEY` | ci-nightly.yml (live tests with AI calls) | Google AI API |
| `CODECOV_TOKEN` | ci-required.yml (coverage upload), ci-cd.yml (coverage upload) | Codecov |

### 2.2 Variables (names only)
| Variable Name | Used In Workflows | Category |
|---|---|---|
| `GCP_PROJECT_ID` | ci-cd.yml | project-id-variable |
| `GCP_REGION` | ci-cd.yml | region-variable |
| `GCP_ARTIFACT_REGISTRY_REPOSITORY` | ci-cd.yml | artifact-registry-repository-variable |
| `SCAFFOLD_GATEWAY_SERVICE` | ci-cd.yml | service-name-variable |
| `SCAFFOLD_RAG_SERVICE` | ci-cd.yml | service-name-variable |
| `SCAFFOLD_WEB_PORTAL_SERVICE` | ci-cd.yml | service-name-variable |
| `SCAFFOLD_GATEWAY_URL` | ci-cd.yml | gateway-url-variable |

---

## 3. GCP IAM & Service Accounts

> **Verification status:** ✅ live-verified (via `gcloud projects get-iam-policy` and `gcloud run services get-iam-policy` on 2026-05-18)

### 3.1 Service Accounts
| Principal | Purpose | Source |
|---|---|---|
| `github-deploy@gen-lang-client-0658701327.iam.gserviceaccount.com` | Primary CD deploy identity (deploys Cloud Run, pushes images, uploads frontend) | gcloud IAM ✅ |
| `github-actions@gen-lang-client-0658701327.iam.gserviceaccount.com` | Secondary deploy identity (unknown — may be legacy or alternate) | gcloud IAM ✅ |
| `sigma-alpha-deployer@gen-lang-client-0658701327.iam.gserviceaccount.com` | Third deploy identity (likely from sigma-alpha project) | gcloud IAM ✅ |
| `spec-ci-deploy@gen-lang-client-0658701327.iam.gserviceaccount.com` | Deploy identity for spec CI | gcloud IAM ✅ |
| `203658178245-compute@developer.gserviceaccount.com` | **Default compute SA** — used as runtime identity for ALL 3 Cloud Run services | gcloud IAM ✅ |
| `203658178245@cloudservices.gserviceaccount.com` | GCP cloud services SA | gcloud IAM ✅ |

### 3.2 IAM Bindings
| Principal | Role | Resource/Scope | Over-broad? |
|---|---|---|---|
| `allUsers` | `roles/run.invoker` | `scaffold-gateway` (Cloud Run) | **Yes** — public internet access |
| `allUsers` | `roles/run.invoker` | `scaffold-rag` (Cloud Run) | **Yes** — RAG is publicly accessible (Phase 21 target) |
| `allUsers` | `roles/run.invoker` | `scaffold-web-portal` (Cloud Run) | **Intentional** — web serving |
| `203658178245-compute@developer.gserviceaccount.com` | `roles/editor` | Project-level | **Yes** — default compute SA has project Editor (over-broad) |
| `github-deploy@...` | `roles/run.admin` | Project-level | **No** — required for Cloud Run deploy |
| `github-actions@...` | `roles/run.admin` | Project-level | **No** — required for deploy |
| `sigma-alpha-deployer@...` | `roles/run.admin` | Project-level | **Likely unused** — orphan? |
| `spec-ci-deploy@...` | `roles/run.admin` | Project-level | **No** — required for CI |
| `github-deploy@...` | `roles/iam.serviceAccountUser` | Project-level | **No** — required to act-as runtime SA |
| `github-actions@...` | `roles/iam.serviceAccountUser` | Project-level | **No** |
| `sigma-alpha-deployer@...` | `roles/iam.serviceAccountUser` | Project-level | **Likely unused** |
| `spec-ci-deploy@...` | `roles/iam.serviceAccountUser` | Project-level | **No** |
| `github-deploy@...` | `roles/artifactregistry.writer` | Project-level | **No** — required for image push |
| `github-actions@...` | `roles/artifactregistry.writer` | Project-level | **No** |
| `sigma-alpha-deployer@...` | `roles/artifactregistry.writer` | Project-level | **Likely unused** |
| `spec-ci-deploy@...` | `roles/artifactregistry.writer` | Project-level | **No** |
| `203658178245-compute@...` | `roles/secretmanager.secretAccessor` | Project-level | **Yes** — compute SA can access all secrets |
| `github-deploy@...` | `roles/secretmanager.secretAccessor` | Project-level | **No** — needed for deploy |
| `github-actions@...` | `roles/secretmanager.secretAccessor` | Project-level | **No** |
| `sigma-alpha-deployer@...` | `roles/secretmanager.secretAccessor` | Project-level | **Likely unused** |
| `spec-ci-deploy@...` | `roles/secretmanager.secretAccessor` | Project-level | **No** |
| `github-deploy@...` | `roles/logging.logWriter` | Project-level | **No** |
| `spec-ci-deploy@...` | `roles/logging.logWriter` | Project-level | **No** |
| `github-deploy@...` | `roles/monitoring.metricWriter` | Project-level | **No** |
| `spec-ci-deploy@...` | `roles/monitoring.metricWriter` | Project-level | **No** |
| `github-deploy@...` | `roles/storage.admin` | Project-level | **Yes** — storage.admin is broad; `storage.objectAdmin` on specific bucket would suffice |
| `spec-ci-deploy@...` | `roles/storage.admin` | Project-level | **Yes** — same concern |
| `pruek050201@gmail.com` | `roles/owner` | Project-level | **Yes** — human owner, but owner role is highest privilege |

---

## 4. Neon Roles & Connection-String Locations

> **Verification status:** ⚠️ unable to verify live (psql CLI not available in this runtime; Neon connection string exists in `.env` but was not loaded by safety policy)

### 4.1 Database Roles
| Role Name | Attributes | Source |
|---|---|---|
| `unable to verify live` | — | Run `psql "$NEON_DATABASE_URL" -c "\du"` from CI or a machine with psql installed |

### 4.2 Connection-String Locations
| Location Name | Source System | Consuming Service/Workflow | Duplicated? |
|---|---|---|---|
| `DATABASE_URL` | Cloud Run secretRef `scaffold-database-url:1` | scaffold-gateway runtime | **Yes** (see F-03) |
| `NEON_DATABASE_URL` | GitHub Actions secret | CI workflows (ci-required, ci-nightly) | **Yes** (see F-03) |
| `DATABASE_URL` | `.env.example` template | Local dev | Local template only |
| `DATABASE_URL` | `docker-compose.yml` env | Local dev | Local template only |

---

## 5. Self-Hosted Runner Credential Residue

> **Verification status:** ✅ live-verified (via WSL2 `ls -la` and `find` commands on self-hosted runner at 2026-05-18)

| Checked Path | Pattern | Found? | Details | Remediation Priority |
|---|---|---|---|---|
| `~/.config/gcloud/` | credentials (access_tokens.db, credentials.db, legacy_credentials/) | **Yes** | 12288 bytes each; access_tokens.db, credentials.db present | **HIGH** |
| `~/.docker/config.json` | registry auth token | **Yes** | 104 bytes | **MEDIUM** |
| `~/.gitconfig` | git credentials | **Yes** | 3570 bytes (expected) | **LOW** |
| `~/.ssh/` | SSH keys | **No** | Directory does not exist | **LOW** |
| `~/.aws/` | AWS credentials | **No** | Directory exists but empty | **LOW** |
| `~/.codex/` | Codex CLI config/tokens | **No** | Not present on WSL2 | **LOW** |
| `~/.hermes/.env` | secrets | **Yes** | Found via `find` | **HIGH** |
| `~/actions-runner/.env` | secrets | **Yes** | Found via `find` | **HIGH** |
| `*.pem` files (depth 3) | private keys | **No** | Not found in WSL2 home | **LOW** |
| `*credentials*.json` | SA keys | **No** | Not found in WSL2 home | **LOW** |
| `*service-account*.json` | SA keys | **No** | Not found in WSL2 home | **LOW** |

---

## 6. Findings

| ID | Category | Severity | Reference | Evidence | Target Phase |
|---|---|---|---|---|---|
| **F-01** | Over-permissioned identity | **HIGH** | scaffold-rag allows `allUsers` invoke | gcloud run services get-iam-policy scaffold-rag → `allUsers: roles/run.invoker` ✅ | Phase 21 |
| **F-02** | Over-permissioned identity | **CRITICAL** | Default compute SA (`203658178245-compute@...`) has project-level `roles/editor` | gcloud projects get-iam-policy ✅ — SA used as runtime identity for ALL 3 Cloud Run services | Phase 22 |
| **F-03** | Duplicated database URL | **MEDIUM** | DATABASE_URL exists in 3+ distinct locations | Cross-reference: Cloud Run secretRef `scaffold-database-url:1`, GitHub secret `NEON_DATABASE_URL`, `.env.example` template, `docker-compose.yml` local template | Phase 22 |
| **F-04** | Missing rotation owner | **MEDIUM** | `scaffold-secret-key` (SECRET_KEY) rotation owner not documented | `SECRET_KEY` is a secretRef on gateway (`scaffold-secret-key:1`) with no rotation policy | Phase 22 |
| **F-05** | Missing rotation owner | **LOW** | `GOOGLE_API_KEY` rotation not documented | Workflow analysis — only used in ci-nightly.yml; no rotation cadence documented | Phase 22 |
| **F-06** | Orphaned secret | **MEDIUM** | Multiple Secret Manager secrets may be orphaned: `gemini-key`, `sigma-database-url`, `sigma-gemini-key`, `sigma-mistral-key`, `sigma-supabase-service-key`, `sigma-supabase-url`, `spec-google-api-key`, `spec-supabase-key`, `spec-supabase-url`, `supabase-service-key`, `supabase-url` | gcloud secrets list ✅ — 13 total secrets; only `scaffold-database-url` and `scaffold-secret-key` are actively referenced by Cloud Run services | Phase 22 |
| **F-07** | Unclear secret provenance | **MEDIUM** | JWT_SECRET/RAG secrets: ci-cd.yml comment says DATABASE_URL and JWT_SECRET are configured on RAG, but live `gcloud describe scaffold-rag` shows NO secret references or env vars for either | Compare ci-cd.yml comment (line 614-616) vs live gcloud ✅ output — mismatch suggests secrets were removed during redeploy or were never applied | Phase 22 |
| **F-08** | Runner credential residue | **HIGH** | GCloud credentials cache found on self-hosted runner; 2 `.env` files found containing potential secrets | WSL2 `ls -la` + `find` ✅ — gcloud access_tokens.db + credentials.db present; `/home/elcomemaster/.hermes/.env` and `/home/elcomemaster/actions-runner/.env` present | separate ops |
| **F-09** | Over-provisioned deploy identities | **MEDIUM** | 4 deploy SAs exist (`github-deploy`, `github-actions`, `sigma-alpha-deployer`, `spec-ci-deploy`) with overlapping permissions; `sigma-alpha-deployer` may be orphaned | gcloud IAM ✅ — all 4 have identical bindings on run.admin, artifactregistry.writer, iam.serviceAccountUser, secretmanager.secretAccessor | Phase 22 |
| **F-10** | Broad storage.admin role | **MEDIUM** | `github-deploy` and `spec-ci-deploy` have project-level `roles/storage.admin` instead of bucket-scoped `roles/storage.objectAdmin` | gcloud IAM ✅ — storage.admin is broader than necessary for GCS frontend upload | Phase 22 |

---

## 7. Handoff Summary for Phase 21/22

### For Phase 21 (Service-to-Service Auth)
- **F-01**: scaffold-rag is `--allow-unauthenticated` with `allUsers: roles/run.invoker` — currently publicly accessible. Phase 21 must restrict this.
- **F-02 (partial)**: All 3 Cloud Run services run as the default compute SA (`203658178245...@developer.gserviceaccount.com`). This SA has `roles/editor`. For service-to-service auth, Phase 21 may need to create dedicated runtime SAs with least privilege.
- **Gateway IAM**: scaffold-gateway is also `allUsers: run.invoker` — this is intentional (API endpoint), but Phase 21 should evaluate whether gateway needs `--no-allow-unauthenticated` with frontend using IAP or service account impersonation.

### For Phase 22 (Secret Manager Migration)
- **Current Secret Manager inventory (13 secrets):** `gemini-key`, `scaffold-database-url`, `scaffold-secret-key`, `sigma-database-url`, `sigma-gemini-key`, `sigma-mistral-key`, `sigma-supabase-service-key`, `sigma-supabase-url`, `spec-google-api-key`, `spec-supabase-key`, `spec-supabase-url`, `supabase-service-key`, `supabase-url`
- **Actively referenced by Cloud Run:** `scaffold-database-url` (DATABASE_URL), `scaffold-secret-key` (SECRET_KEY) — only 2 of 13 are actively consumed.
- **F-03**: DATABASE_URL is duplicated across Cloud Run secretRef, GitHub Actions secret, and local templates (.env.example, docker-compose.yml). Consolidation target for Phase 22.
- **F-04**: SECRET_KEY rotation owner and policy is not documented.
- **F-06**: 11 secrets may be orphaned. Audit required.
- **F-07**: JWT_SECRET provenance on RAG is ambiguous — comment says configured, live says absent.
- **F-09**: 4 deploy SAs with overlapping permissions — consolidate.
- **F-10**: storage.admin is broader than needed.

### Env Vars Requiring Secret Manager Migration (names only)
| Env Var | Current Source | Proposed Migration |
|---|---|---|
| `DATABASE_URL` | Cloud Run secretRef `scaffold-database-url:1` | Already in SM — consolidate GitHub secret |
| `SECRET_KEY` | Cloud Run secretRef `scaffold-secret-key:1` | Already in SM — add rotation policy |
| `NEON_DATABASE_URL` | GitHub Actions secret | Migrate to Secret Manager; use accessor from CI |
| `GCP_SA_KEY` | GitHub Actions secret | Migrate to Workload Identity Federation (preferred) or SM |
| `GOOGLE_API_KEY` | GitHub Actions secret | Migrate to Secret Manager |
| `CODECOV_TOKEN` | GitHub Actions secret | May remain as GitHub secret (Codecov-specific) |

---

## 8. Secret Manager Inventory

> **Verification status:** ✅ live-verified (via `gcloud secrets list` on 2026-05-18)

| Secret Name | Purpose | Actively Referenced by Cloud Run? | Orphan Risk |
|---|---|---|---|
| `scaffold-database-url` | Neon DATABASE_URL for scaffold-gateway | ✅ Yes (gateway secretRef) | Low |
| `scaffold-secret-key` | SECRET_KEY for scaffold-gateway JWT/encryption | ✅ Yes (gateway secretRef) | Low |
| `gemini-key` | Gemini API key (unknown origin) | ❌ Not referenced | **High** |
| `sigma-database-url` | Sigma-alpha project database URL | ❌ Not referenced | **High** |
| `sigma-gemini-key` | Sigma-alpha Gemini key | ❌ Not referenced | **High** |
| `sigma-mistral-key` | Sigma-alpha Mistral key | ❌ Not referenced | **High** |
| `sigma-supabase-service-key` | Sigma-alpha Supabase key | ❌ Not referenced | **High** |
| `sigma-supabase-url` | Sigma-alpha Supabase URL | ❌ Not referenced | **High** |
| `spec-google-api-key` | Spec CI Google API key | ❌ Not referenced | **Medium** |
| `spec-supabase-key` | Spec CI Supabase key | ❌ Not referenced | **Medium** |
| `spec-supabase-url` | Spec CI Supabase URL | ❌ Not referenced | **Medium** |
| `supabase-service-key` | Supabase service key (unknown origin) | ❌ Not referenced | **High** |
| `supabase-url` | Supabase URL (unknown origin) | ❌ Not referenced | **High** |

---

## Appendix: Source-Derived Env Var Reference

> This section documents all environment variable names extracted from `src/backend/app/core/config.py`, `.env.example`, Dockerfiles, and `docker-compose.yml`. Categorized as `secret-adjacent` or `non-secret`.

### From `config.py` (Pydantic Settings — ~52 fields)
| Env Var Name | Category | Consuming Service | Notes |
|---|---|---|---|
| `DATABASE_URL` | **secret-adjacent** | backend, rag | Default: template marker; always override |
| `SECRET_KEY` | **secret-adjacent** | backend | Gateway runtime uses `scaffold-secret-key` |
| `JWT_PRIVATE_KEY_PATH` | **secret-adjacent** | backend | Path to PEM file |
| `JWT_PUBLIC_KEY_PATH` | **secret-adjacent** | backend | Path to PEM file |
| `TOTP_SECRET_ENCRYPTION_KEY` | **secret-adjacent** | backend | Derived from SECRET_KEY if empty |
| `GOOGLE_API_KEY` | **secret-adjacent** | backend, ai | Google AI API |
| `OPENAI_API_KEY` | **secret-adjacent** | backend, ai | OpenAI API |
| `SUPABASE_URL` | **secret-adjacent** | backend | Not currently used in config |
| `SUPABASE_SERVICE_ROLE_KEY` | **secret-adjacent** | backend | Not currently used in config |
| `REDIS_URL` | **non-secret** | backend | Redis connection string (local default) |
| `VECTOR_DB_URL` | **non-secret** | backend | Vector DB URL (local default) |
| `MCP_CORE_URL` | **non-secret** | backend | MCP server URL |
| `CORS_ORIGINS` | **non-secret** | backend | Comma-separated allowed origins |
| `ENVIRONMENT` | **non-secret** | all | environment-name enum (values omitted) |
| `DEBUG` | **non-secret** | all | Boolean |
| `DATABASE_SSL` | **non-secret** | backend | Boolean |
| `JWT_ALGORITHM` | **non-secret** | backend | jwt-algorithm enum (values omitted) |
| `LOG_LEVEL`, `HOST`, `PORT`, `ALLOWED_HOSTS`, `JWT_KID`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `TOTP_ISSUER_NAME`, `COOKIE_*`, `RATE_LIMIT_*`, `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `LLM_*`, `RAG_*`, `MCP_TIMEOUT`, `PROMETHEUS_ENABLED`, `OTEL_ENABLED`, `TRUSTED_PROXY_IPS` | **non-secret** | backend | Operational config |

### Dockerfile Runtime Env
| File | Env Var | Value Category | Category |
|---|---|---|---|
| `Dockerfile.backend` | `PYTHONUNBUFFERED` | runtime flag present | Non-secret |
| `Dockerfile.backend` | `PYTHONDONTWRITEBYTECODE` | runtime flag present | Non-secret |
| `Dockerfile.backend` | `HOME` | home path configured (literal omitted) | Non-secret |
| `Dockerfile.rag` | `PYTHONUNBUFFERED` | runtime flag present | Non-secret |
| `Dockerfile.rag` | `PYTHONDONTWRITEBYTECODE` | runtime flag present | Non-secret |
| `Dockerfile.rag` | `HOME` | home path configured (literal omitted) | Non-secret |
| `Dockerfile.rag` | `PYTHAINLP_DATA` | data path configured (literal omitted) | Non-secret |
| `Dockerfile.frontend-cloudrun` | `VITE_SCAFFOLD_API_BASE_URL` | build arg reference | Non-secret (GitHub Variable) |

### `.env.example` Names Not in `config.py`
| Env Var | Notes |
|---|---|
| `APP_ENV` | Possibly legacy — not in config.py |
| `API_VERSION` | Not in config.py |
| `BACKEND_HOST`, `BACKEND_PORT` | Not in config.py (HOST, PORT used instead) |
| `FRONTEND_PORT` | Frontend-only |
| `VITE_API_URL`, `VITE_WS_URL` | Frontend build-time |
| `GLM_API_KEY` | Review gate agent (not in config.py backend) |
| `OPENAI_CODEX_API_KEY` | Review gate agent (not in config.py backend) |
| `PROMETHEUS_PORT`, `GRAFANA_PORT` | Monitoring |
| `VECTOR_DB_BACKEND` | Not in config.py |

---

## Verification Status Legend

| Marker | Meaning |
|---|---|
| ✅ live-verified | Confirmed via live gcloud/gh/wsl command at inventory time |
| 📄 source-derived | Extracted from repository source code only |
| ⚠️ unable to verify live | Live query failed, CLI not available, or auth insufficient |

---

*Document generated: 2026-05-18*
*Phase: 20-c1-secrets-iam-inventory-planned*
*Plan: 20-01 (execute)*
*Next: Handoff to GLM review gate, then GPT review gate, then Cipher final delivery*
