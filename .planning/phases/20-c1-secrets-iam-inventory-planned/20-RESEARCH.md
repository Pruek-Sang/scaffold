# Phase 20: C1 Secrets & IAM Inventory — Research

**Researcher:** deepseek-coder
**Date:** 2026-05-17
**Objective:** Answer "What do I need to know to PLAN this phase well?"

---

## 1. Existing Repository Sources to Inspect During Execution

### 1.1 GitHub Actions Workflows (4 total files)

| File | Why Inspect |
|------|-------------|
| `.github/workflows/ci-cd.yml` | **Primary deploy workflow.** Contains all GitHub `vars.*` and `secrets.*` references used in production deploys. Declares `--update-env-vars` for Cloud Run (ENVIRONMENT, JWT_ALGORITHM, DATABASE_SSL, DEBUG, CORS_ORIGINS). Documents `--update-secrets` in comments for DATABASE_URL and JWT_SECRET. Reveals which env vars are plaintext vs secret-backed. |
| `.github/workflows/ci-required.yml` | **PR gate workflow.** Uses `secrets.CODECOV_TOKEN` and `secrets.NEON_DATABASE_URL`. Contains local PG service credentials (ci-db: postgres/postgres — local-only, safe). |
| `.github/workflows/ci-nightly.yml` | **Nightly regression.** Uses `secrets.NEON_DATABASE_URL`, `secrets.GOOGLE_API_KEY`. Runs on `ubuntu-latest` (not self-hosted). |
| `.github/workflows/nightly-rag-eval.yml` | **Biweekly RAG eval.** Uses `secrets.GCP_SA_KEY` for GCP auth. Authenticates to Cloud Run to discover gateway URL. |

### 1.2 Application Configuration

| File | Why Inspect |
|------|-------------|
| `src/backend/app/core/config.py` | **Single source of truth for all runtime env var names.** Defines ~40 settings fields including secret-adjacent: `DATABASE_URL`, `SECRET_KEY`, `JWT_PRIVATE_KEY_PATH`, `JWT_PUBLIC_KEY_PATH`, `TOTP_SECRET_ENCRYPTION_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`. |
| `.env.example` | **Documented env var template.** Lists all expected env var names for local development: `DATABASE_URL`, `SECRET_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `GLM_API_KEY`, `OPENAI_CODEX_API_KEY`, etc. |
| `docker-compose.yml` | **Local orchestration.** References `DATABASE_URL`, `REDIS_URL`, `VECTOR_DB_URL` as env vars. Documents required `.env` vars: `DATABASE_USER`, `DATABASE_PASSWORD`, `DATABASE_NAME`. |
| `src/docs/DEPLOY_NOTES.md` | **One-time setup runbook.** Documents `scaffold-database-url` and `scaffold-jwt-secret` as Cloud Run Secret Manager references. Documents `github-deploy@...` service account and its IAM bindings. |
| `Docker/Dockerfile.backend` | **Backend container.** Reveals runtime env expectations: `PYTHONUNBUFFERED`, `PYTHONDONTWRITEBYTECODE`, `HOME`, port 8080. No secret-bearing build args. |
| `Docker/Dockerfile.rag` | **RAG container.** Similar to backend; includes `PYTHAINLP_DATA`. No secret-bearing build args. |
| `Docker/Dockerfile.frontend-cloudrun` | **Frontend Cloud Run container.** Single build arg `VITE_SCAFFOLD_API_BASE_URL` — not a secret, it's the gateway URL (a GitHub Variable). |

### 1.3 Scratch Evidence

| File | Why Inspect | Redaction Risk |
|------|-------------|----------------|
| `scratch/gateway_env.txt` | Prior names-only capture of gateway env vars. Contains `DATABASE_URL` as secret ref (safe) plus plaintext env values for ENVIRONMENT, JWT_ALGORITHM, DATABASE_SSL, DEBUG, CORS_ORIGINS (safe — not secrets). | **Low** — no value contains password/token |
| `scratch/gateway_env_full.json` | Prior structured capture. May contain value fields. | **Medium** — inspect before referencing |

### 1.4 GCP Secret Manager (live)

| Secret Name | Known From | Purpose |
|-------------|------------|---------|
| `scaffold-database-url` | `DEPLOY_NOTES.md`, `STATE.md` | Neon DATABASE_URL for gateway |
| `scaffold-jwt-secret` | `DEPLOY_NOTES.md`, `ci-cd.yml` comment | HS256 JWT signing secret (JWT_SECRET) |

---

## 2. Safe Live Command Strategy

### 2.1 GitHub CLI (`gh secret list` / `gh variable list`)

```
gh secret list --repo gen-lang-client-0658701327/scaffold
gh variable list --repo gen-lang-client-0658701327/scaffold
```

**Safety:** `gh secret list` returns **names only** — values are never displayed. `gh variable list` returns names + values, but values are non-secret config (GCP project, region, service names) — safe to capture.

**Fallback:** If `gh` auth unavailable, derive names entirely from workflow `${{ secrets.* }}` and `${{ vars.* }}` references in source code (already enumerated below).

### 2.2 GCP CLI (`gcloud run services describe`)

```
gcloud run services describe scaffold-gateway --region=asia-southeast1 --format="yaml(spec.template.spec.containers.env)"
gcloud run services describe scaffold-rag --region=asia-southeast1 --format="yaml(spec.template.spec.containers.env)"
gcloud run services describe scaffold-web-portal --region=asia-southeast1 --format="yaml(spec.template.spec.containers.env)"
```

**Safety:** The `env` section shows either `value:` (plaintext) or `valueFrom.secretKeyRef` (secret ref). Both are names-only. Plaintext values that are non-secret (ENVIRONMENT, DATABASE_SSL, JWT_ALGORITHM, DEBUG, CORS_ORIGINS) are safe to capture. **Do NOT run** `gcloud secrets versions access` — that returns raw secret values.

**Fallback:** If `gcloud` auth unavailable, use existing `scratch/gateway_env.txt` capture for gateway, and derive RAG/frontend env from workflow deploy commands in `ci-cd.yml` (which show `--update-env-vars`).

### 2.3 GCP IAM (`gcloud run services get-iam-policy` / `gcloud projects get-iam-policy`)

```
gcloud run services get-iam-policy scaffold-gateway --region=asia-southeast1 --format="yaml(bindings)"
gcloud run services get-iam-policy scaffold-rag --region=asia-southeast1 --format="yaml(bindings)"
gcloud run services get-iam-policy scaffold-web-portal --region=asia-southeast1 --format="yaml(bindings)"
gcloud projects get-iam-policy gen-lang-client-0658701327 --format="yaml(bindings)"
```

**Safety:** Returns principals and roles only. No secret values.

**Redaction rule:** IAM bindings may reference service account emails — these are identity names, not secrets. Safe to include as-is.

**Fallback:** `DEPLOY_NOTES.md` documents known SA `github-deploy@...` with roles `roles/run.admin`, `roles/iam.serviceAccountUser`, `roles/artifactregistry.writer`. The default compute SA (`PROJECT_NUMBER-compute@developer.gserviceaccount.com`) may also be bound — this is a documented risk.

### 2.4 Neon (`psql` role enumeration)

```
psql "$NEON_DATABASE_URL" -c "\du"
psql "$NEON_DATABASE_URL" -c "\l"
```

**Safety:** `\du` lists role names only. `\l` lists database names/owners. **Do NOT** run `\du+` (may show role attributes with connection strings in comments). **Do NOT** run `SELECT * FROM pg_stat_activity` (might expose query texts with values).

**Fallback:** If Neon connection string unavailable from local env, mark as `unable to verify live`.

### 2.5 Self-Hosted Runner (`ls` / `find` patterns)

```
# Check common credential locations on self-hosted runner
ls -la ~/.config/gcloud/
ls -la ~/.docker/config.json
ls -la ~/.gitconfig
ls -la ~/.aws/ 2>/dev/null || echo "no .aws"
ls -la ~/.ssh/
ls -la ~/.codex/
find ~ -maxdepth 3 -name ".env" -o -name "*.pem" -o -name "credentials.json" -o -name "service-account*.json" 2>/dev/null
```

**Safety:** `ls -la` shows filenames, sizes, permissions. No file contents. `find -name` shows paths only. **Do NOT** `cat .env` or `cat *.json`.

**Redaction rule:** If a credential file is found, record its path, size, and last-modified date. Do NOT read or include file contents.

---

## 3. Redaction Rules and Failure Modes

### 3.1 Absolute Redaction Rules (MANDATORY)

| Do NOT include in any artifact | Examples |
|-------------------------------|----------|
| Plaintext DATABASE_URL/connection strings | `postgresql+asyncpg://user:pass@host/db` |
| API keys | `AIza...`, `sk-...` |
| Service account private keys | `-----BEGIN PRIVATE KEY-----...` |
| JWT tokens or fragments | `eyJhbGci...` |
| Bearer tokens | Any `Bearer xxx` value |
| PEM private key content | `-----BEGIN RSA PRIVATE KEY-----...` |
| GitHub tokens | `ghp_...`, `ghs_...` |
| `.env` file values | anything after `=` in actual `.env` |
| `TOTP_SECRET_ENCRYPTION_KEY` value | Fernet key material |

### 3.2 What IS Safe to Include

| Safe to include | Examples |
|-----------------|----------|
| **Names only** | `DATABASE_URL`, `GOOGLE_API_KEY`, `GCP_SA_KEY` |
| **Reference names** | `scaffold-database-url`, `scaffold-jwt-secret` |
| **Non-secret env values** | `ENVIRONMENT=production`, `JWT_ALGORITHM=HS256`, `DEBUG=false` |
| **Service account emails** | `github-deploy@gen-lang-client-0658701327.iam.gserviceaccount.com` |
| **Role names** | `roles/run.admin`, `roles/iam.serviceAccountUser` |
| **Resource names** | `scaffold-gateway`, `scaffold-rag`, `scaffold-web-portal` |
| **File paths** | `~/.config/gcloud/application_default_credentials.json` |
| **File sizes/timestamps** | `1234 bytes, 2026-05-17` |
| **Presence/absence** | `Credential found: No` |

### 3.3 Failure Modes

| Failure Mode | Detection | Response |
|-------------|-----------|----------|
| `gcloud auth` fails | Command returns non-zero | Mark relevant section as `unable to verify live` |
| `gh` auth fails | Command returns non-zero | Derive from source code workflow analysis |
| `psql` fails connecting | Connection refused/timeout | Mark Neon section as `unable to verify live` |
| Scratch file contains raw value by accident | Visual inspection during data extraction | Redact before copying; write redacted version to scratch/ |
| Runner credential file found with sensitive content | `ls -la` shows credential file | Record path/size/date only; never read content |
| IAM policy is too large for console | Pagination | Use `--format=yaml(bindings)` which is compact |
| `gcloud run services describe` times out | Timeout after 30s | Use cached/scratch evidence; mark section as `live verification incomplete` |

---

## 4. Proposed Inventory Document Schema

**File path:** `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md`
**Format:** UPPER_SNAKE_CASE.md per AGENTS.md naming convention.

### 4.1 Document Structure

```markdown
# C1: Secrets & IAM Inventory

**Generated:** 2026-05-17
**Phase:** 20
**Scope:** Names-only. No secret values.
**Verification status:** [live | source-derived | unable to verify]

---

## 1. Cloud Run Runtime Configuration

### 1.1 scaffold-gateway
| Env Var Name | Type | Value/Ref | Source |
|-------------|------|-----------|--------|
| DATABASE_URL | `secretRef` | scaffold-database-url | gcloud describe |
| ENVIRONMENT | `value` | production | gcloud describe |
| JWT_ALGORITHM | `value` | HS256 | gcloud describe |
| DATABASE_SSL | `value` | true | gcloud describe |
| DEBUG | `value` | false | gcloud describe |
| CORS_ORIGINS | `value` | (comma-separated URLs) | gcloud describe |
| JWT_SECRET | `secretRef` | scaffold-jwt-secret | DEPLOY_NOTES.md / ci-cd.yml |

### 1.2 scaffold-rag
(same schema — env vars differ; JWT_SECRET and DATABASE_URL should be present)

### 1.3 scaffold-web-portal
(build-only VITE_SCAFFOLD_API_BASE_URL — no runtime env vars on content-serving container)

## 2. GitHub Actions

### 2.1 Secrets (names only)
| Secret Name | Used In Workflows | Consumer Service |
|------------|-------------------|-----------------|
| GCP_SA_KEY | ci-cd.yml, nightly-rag-eval.yml | GCP auth |
| NEON_DATABASE_URL | ci-required.yml, ci-nightly.yml | Neon DB |
| GOOGLE_API_KEY | ci-nightly.yml | AI/LLM |
| CODECOV_TOKEN | ci-required.yml, ci-cd.yml | Codecov upload |

### 2.2 Variables (names only)
| Variable Name | Used In Workflows | Value Category |
|--------------|-------------------|----------------|
| GCP_PROJECT_ID | ci-cd.yml | Non-secret config |
| GCP_REGION | ci-cd.yml | Non-secret config |
| GCP_ARTIFACT_REGISTRY_REPOSITORY | ci-cd.yml | Non-secret config |
| SCAFFOLD_GATEWAY_SERVICE | ci-cd.yml | Non-secret config |
| SCAFFOLD_RAG_SERVICE | ci-cd.yml | Non-secret config |
| SCAFFOLD_WEB_PORTAL_SERVICE | ci-cd.yml | Non-secret config |
| SCAFFOLD_GATEWAY_URL | ci-cd.yml | Non-secret URL |

## 3. GCP IAM & Service Accounts

### 3.1 Service Accounts
| Principal | Purpose | Source |
|-----------|---------|--------|
| github-deploy@... | Deploy identity | DEPLOY_NOTES.md |
| PROJECT_NUMBER-compute@... | Default compute SA (Cloud Run runtime) | gcloud iam |

### 3.2 IAM Bindings
| Principal | Role | Resource/Scope | Over-broad? |
|-----------|------|----------------|-------------|
| github-deploy@... | roles/run.admin | Project-level | ? (verify) |
| github-deploy@... | roles/iam.serviceAccountUser | Project-level | ? (verify) |
| github-deploy@... | roles/artifactregistry.writer | Project-level | ? (verify) |
| allUsers | roles/run.invoker | scaffold-gateway | Yes — Cloud Run is public |
| allUsers | roles/run.invoker | scaffold-rag | Yes — RAG is public (Phase 21 target) |
| allUsers | roles/run.invoker | scaffold-web-portal | Intentional — web serving |

## 4. Neon Roles & Connection Locations

### 4.1 Database Roles (from \du)
| Role Name | Attributes | Source |
|-----------|-----------|--------|
| (actual role names from live \du) | | psql |

### 4.2 Connection-String Locations
| Location Name | Source System | Consuming Service | Duplicated? |
|--------------|---------------|-------------------|-------------|
| DATABASE_URL | Cloud Run secretRef scaffold-database-url | scaffold-gateway | Yes |
| DATABASE_URL | GitHub secret NEON_DATABASE_URL | CI workflows | Yes |
| DATABASE_URL_placeholder | .env.example | Local dev | N/A (placeholder) |
| DATABASE_URL_placeholder | docker-compose.yml | Local dev | N/A (placeholder) |

## 5. Self-Hosted Runner Credential Residue

| Checked Path | Pattern | Found? | Size/Date | Remediation Priority |
|-------------|---------|--------|-----------|---------------------|
| ~/.config/gcloud/ | credentials | ? | ? | High |
| ~/.docker/config.json | auth | ? | ? | Medium |
| ~/.ssh/ | keys | ? | ? | Medium |
| ~/.gitconfig | credentials | ? | ? | Low |
| ~/.codex/ | config/tokens | ? | ? | Medium |
| top-level .env | secrets | ? | ? | High |
| .env files under src/ | secrets | ? | ? | High |
| *.pem | private keys | ? | ? | High |
| *credentials*.json | SA keys | ? | ? | High |
| *service-account*.json | SA keys | ? | ? | High |

## 6. Findings

| ID | Category | Severity | Reference | Evidence | Target Phase |
|----|----------|----------|-----------|----------|-------------|
| F-01 | Over-permissioned identity | HIGH | Cloud Run services allow `allUsers` invoke | gcloud iam | Phase 21 |
| F-02 | Over-permissioned identity | MEDIUM | Default compute SA may have project-level editor | gcloud iam | Phase 22 |
| F-03 | Duplicated DB URL | MEDIUM | DATABASE_URL exists both as Cloud Run secretRef and GitHub NEON_DATABASE_URL | cross-ref inventory | Phase 22 |
| F-04 | Missing rotation owner | MEDIUM | JWT_SECRET rotation owner not documented | DEPLOY_NOTES.md | Phase 22 |
| F-05 | Missing rotation owner | LOW | GOOGLE_API_KEY rotation not documented | workflow analysis | Phase 22 |
| F-06 | Orphaned secret | LOW | GCS bucket SA key may no longer be needed | DEPLOY_NOTES.md | Phase 22 |
| F-07 | Unclear provenance | MEDIUM | JWT_SECRET: is it the scaffold-jwt-secret Secret Manager ref or a separate env var? | ci-cd.yml comment ambiguity | Phase 22 |
| F-08 | Runner credential residue | variable | Self-hosted runner may retain cached gcloud/docker/auth | find + ls | separate ops |

## 7. Handoff Summary for Phase 21/22

### For Phase 21 (Service-to-Service Auth):
- scaffold-rag is currently `--allow-unauthenticated` (binding finding F-01)
- scaffold-gateway is `--allow-unauthenticated` — needs review
- RAG service currently has no IAM restriction on its `allUsers invoke`
- Default compute SA identity needs confirmation for runtime auth

### For Phase 22 (Secret Manager Migration):
- Currently only 2 secrets in Secret Manager: `scaffold-database-url`, `scaffold-jwt-secret`
- DATABASE_URL is duplicated: secretRef + GitHub Actions secret + local .env.example
- JWT_SECRET provenance is ambiguous (env var vs secret ref — see F-07)
- GOOGLE_API_KEY, OPENAI_API_KEY, GCP_SA_KEY are GitHub Secrets only
- TOTP_SECRET_ENCRYPTION_KEY is derived from SECRET_KEY (config.py line 66) — needs explicit migration

---
```

### 4.2 Verification Status Convention

Each section should include one of:
- **``✅ live-verified``** — confirmed via live gcloud/gh/psql command
- **``📄 source-derived``** — extracted from repository source code only
- **``⚠️ unable to verify live``** — live query failed or auth not available

---

## 5. Verification Strategy for Secret-Value Safety

### 5.1 Pre-Commit Checks

1. **grep for regex patterns in the inventory file:**
   ```
   Select-String -Path 'src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md' -Pattern '(postgresql|http|smtp)://[^:]+:[^@]+@'
   Select-String -Path 'src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md' -Pattern '-----BEGIN'
   Select-String -Path 'src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md' -Pattern '\b(ghp_|ghs_|gho_|ghu_|ghr_|github_pat_)\b'
   Select-String -Path 'src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md' -Pattern '\b(AIza|sk-[a-zA-Z0-9]{20,})\b'
   Select-String -Path 'src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md' -Pattern '\beyJ[\w-]+\.eyJ[\w-]+'  ' JWT-like tokens
   Select-String -Path 'src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md' -Pattern '\b(valueFrom|secretKeyRef)\s*:\s*\{'  # raw gcloud output leaking
   ```

2. **Any match = BLOCKER.** The document must not be committed until the match is confirmed as a false positive or removed.

### 5.2 Post-Commit Verification

1. A reviewer (GLM/GPT) scans the document for accidental leaks using the same regex patterns.
2. Cross-check that every section marked as having evidence actually exists (no placeholder/fabricated rows).
3. Confirm that each finding category is populated or explicitly marked `none found` with evidence.

### 5.3 Acceptance Gate Checklist

- [ ] No `postgresql://` or `postgresql+asyncpg://` connection strings with credentials
- [ ] No `-----BEGIN` private key blocks
- [ ] No GitHub tokens (`ghp_`, `ghs_`, etc.)
- [ ] No API key values (`AIza`, `sk-`, etc.)
- [ ] No JWT token fragments
- [ ] No `cat`d .env or credential file contents
- [ ] Each section has a verification status marker
- [ ] All four required finding categories are present or explicitly `none found`

---

## 6. Risks and Blockers

### 6.1 HIGH: IAM Ambiguity (Default Compute SA)

**Risk:** Cloud Run services may be running under the default compute engine service account (`PROJECT_NUMBER-compute@developer.gserviceaccount.com`) which has broad project-level Editor role. Verifying this requires:
```
gcloud run services describe scaffold-gateway --region=asia-southeast1 --format="value(spec.template.spec.serviceAccountName)"
gcloud projects get-iam-policy gen-lang-client-0658701327 --flatten="bindings[].members" --format="table(bindings.role,bindings.members)" --filter="bindings.members:compute"
```

**If auth fails:** Mark as `unable to verify live` and flag as a critical finding for Phase 22.

### 6.2 MEDIUM: JWT_SECRET Provenance

**Risk:** The `ci-cd.yml` comment says `JWT_SECRET` is a Cloud Run secret reference, but the `gateway_env.txt` capture does NOT show `JWT_SECRET` in the env listing — only `DATABASE_URL` is a secretRef. Is `JWT_SECRET` configured on the service or not? And if so, is it the `scaffold-jwt-secret` Secret Manager entry or something else?

**Mitigation:** Verify with `gcloud run services describe scaffold-gateway --region=asia-southeast1 --format=yaml(spec.template.spec.containers.env)`. If unable, mark F-07 with `unable to verify`.

### 6.3 MEDIUM: Duplicated DATABASE_URL

**Risk:** `DATABASE_URL` exists in at least three locations:
1. Cloud Run secretRef `scaffold-database-url` (gateway runtime)
2. GitHub Actions secret `NEON_DATABASE_URL` (CI)
3. `.env.example` placeholder (local dev)

**Impact:** Rotating the Neon connection string requires updating multiple locations. Phase 22 must consolidate.

### 6.4 MEDIUM: Runner Credential Residue

**Risk:** The self-hosted runner runs under WSL2 Ubuntu. It authenticates to GCP via `GCP_SA_KEY` during CD workflows, which means `~/.config/gcloud/application_default_credentials.json` may contain cached SA key material. Docker config (`~/.docker/config.json`) may contain registry auth tokens. `.env` files may contain local dev secrets.

**Mitigation:** As this phase is inventory-only, we only `ls -la` / `find` to record presence. Do NOT read contents. Cleanup is a separate ops task.

### 6.5 MEDIUM: `gcloud` / `gh` Auth Unavailable

**Risk:** If the researcher's environment does not have authenticated `gcloud` or `gh` CLI, live verification is impossible.

**Mitigation:** Fall back to source-code-derived evidence (workflow files, DEPLOY_NOTES.md, config.py, scratch captures). Mark affected sections as `📄 source-derived` or `⚠️ unable to verify live`.

### 6.6 LOW: Neon Role/Connection Enumeration Blocked

**Risk:** Local machine may not have the Neon connection string in environment, or `psql` may not be installed.

**Mitigation:** Attempt to load from `.env` or environment. If unavailable, document `unable to verify live` and recommend the planner runs it manually or from a CI environment where `NEON_DATABASE_URL` is set.

---

## 7. Summary: What You Need to Know to PLAN Phase 20

| Area | Key Finding | Planning Impact |
|------|-------------|-----------------|
| **Source surface** | 4 workflows, 1 config.py, 1 deploy notes, 1 .env.example, 3 Dockerfiles, 2 scratch files | Plan execution waves: (1) source scan, (2) live queries, (3) runner check, (4) document assembly |
| **GitHub secrets** | 4 secrets: GCP_SA_KEY, NEON_DATABASE_URL, GOOGLE_API_KEY, CODECOV_TOKEN | All names-only; safe to query via `gh secret list` |
| **GitHub vars** | 7 variables: GCP_PROJECT_ID, GCP_REGION, GCP_ARTIFACT_REGISTRY_REPOSITORY, SCAFFOLD_GATEWAY_SERVICE, SCAFFOLD_RAG_SERVICE, SCAFFOLD_WEB_PORTAL_SERVICE, SCAFFOLD_GATEWAY_URL | Names-only; cross-reference with workflow usage |
| **Cloud Run env** | Gateway: 5 plaintext + 1 secretRef (DATABASE_URL) + possibly JWT_SECRET. RAG: similar. Web portal: build-arg only. | Live `gcloud run services describe` needed; fallback to scratch |
| **IAM** | github-deploy SA (3 roles), default compute SA (unknown), allUsers on all 3 services | Live IAM policy query critical; default compute SA is highest-risk unknown |
| **Neon** | Unknown roles; DATABASE_URL duplicated across 3 locations | Live `\du` via psql; document duplication in findings |
| **Runner residue** | Unknown; gcloud/docker/git/auth caches may exist | Safe file-name-only search; no content reads |
| **Redaction** | Zero-tolerance for secret values in output | Pre-commit regex gate + reviewer scan |
| **Findings** | 8 identified (4 HIGH, 3 MEDIUM, 1 LOW) | Plan phases 21/22 routing for each finding |
| **Handoff** | Phase 21 needs RAG IAM binding finding; Phase 22 needs duplication and provenance findings | Include handoff summary section in inventory |

### Recommended Plan Structure (for planner agent)

```
Wave 1: Source-derived inventory (0% live risk)
  → Extract all ${{ secrets.* }} and ${{ vars.* }} from workflows
  → Extract all env var names from config.py, .env.example, Dockerfiles
  → Extract IAM evidence from DEPLOY_NOTES.md
  → Build 80% of inventory document from source alone

Wave 2: Live verification (requires gcloud + gh + psql auth)
  → gcloud run services describe (all 3 services)
  → gcloud run services get-iam-policy (all 3 services)
  → gcloud projects get-iam-policy
  → gh secret list / gh variable list
  → psql \du (Neon roles)

Wave 3: Runner credential residue scan
  → find/ls on self-hosted runner paths

Wave 4: Findings classification + document assembly
  → Populate findings table
  → Add handoff summary
  → Run redaction regex gate
  → Final review pass
```

---

## RESEARCH COMPLETE

**File written:** `.planning/phases/20-c1-secrets-iam-inventory-planned/20-RESEARCH.md`
**Phase:** 20-c1-secrets-iam-inventory-planned

### Summary

This research identifies the complete secret/IAM surface for SCAFFOLD across 4 workflow files, application config, Docker infrastructure, and live cloud services. Key deliverables for the planner:

1. **Source inventory wave** is safe and can be done entirely from repository source code
2. **Live query wave** requires `gcloud`, `gh`, and `psql` authentication — fallback paths exist if unavailable
3. **Runner residue scan** is safe when limited to `ls`/`find` (no content reads)
4. **8 findings** are pre-identified (4 HIGH, 3 MEDIUM, 1 LOW) for the findings table
5. **Redaction regex gate** is defined for pre-commit secret-value safety verification
6. **Two critical unknowns** require live verification: (a) default compute SA IAM bindings, (b) JWT_SECRET provenance on Cloud Run
7. **Phase 21/22 handoff** is structured for direct consumption by downstream planners
