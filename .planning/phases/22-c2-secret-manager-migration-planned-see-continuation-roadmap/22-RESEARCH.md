# Phase 22: C2 Secret Manager Migration — Research

**Date:** 2026-05-19
**Researcher:** deepseek-coder (research mode)
**Status:** Complete
**BLOCKED until Phase 21 verified.**

---

## 1. Current Secret State Summary

### 1.1 Cloud Run Secret References (from Phase 20 inventory)

| Service | Current Secret Refs | Plaintext Env Vars | Runtime SA |
|---------|-------------------|-------------------|-------------|
| `scaffold-gateway` | `DATABASE_URL` → `scaffold-database-url:1`, `SECRET_KEY` → `scaffold-secret-key:1` | `ENVIRONMENT`, `JWT_ALGORITHM`, `DATABASE_SSL`, `DEBUG`, `CORS_ORIGINS` | Default compute SA (`203658178245-compute@...`) |
| `scaffold-rag` | NONE | `ENVIRONMENT`, `JWT_ALGORITHM`, `DATABASE_SSL`, `DEBUG` | Default compute SA (same as above) |
| `scaffold-web-portal` | NONE | None (nginx static; no runtime env vars) | Default compute SA (same as above) |

### 1.2 GitHub Secrets Inventory (from Phase 20)

| Secret Name | Current Source | Target |
|-------------|---------------|--------|
| `GCP_SA_KEY` | GitHub Secret (long-lived JSON key) | **Eliminate via WIF** |
| `NEON_DATABASE_URL` | GitHub Secret | **Migrate to SM + CI SA accessor** |
| `GOOGLE_API_KEY` | GitHub Secret | **Migrate to SM** |
| `CODECOV_TOKEN` | GitHub Secret | **May remain** (Codecov-specific) |

### 1.3 Secret Manager Inventory

| Secret Name | Currently Referenced? | Classification |
|-------------|----------------------|----------------|
| `scaffold-database-url` | ✅ Yes (gateway) | ACTIVE |
| `scaffold-secret-key` | ✅ Yes (gateway) | ACTIVE |
| `gemini-key` | ❌ Not referenced | **ORPHANED** — investigate |
| `sigma-database-url` | ❌ Not referenced | **ORPHANED** — sigma project legacy |
| `sigma-gemini-key` | ❌ Not referenced | **ORPHANED** — sigma project legacy |
| `sigma-mistral-key` | ❌ Not referenced | **ORPHANED** — sigma project legacy |
| `sigma-supabase-service-key` | ❌ Not referenced | **ORPHANED** — sigma project legacy |
| `sigma-supabase-url` | ❌ Not referenced | **ORPHANED** — sigma project legacy |
| `spec-google-api-key` | ❌ Not referenced | **ORPHANED** — investigate |
| `spec-supabase-key` | ❌ Not referenced | **ORPHANED** — investigate |
| `spec-supabase-url` | ❌ Not referenced | **ORPHANED** — investigate |
| `supabase-service-key` | ❌ Not referenced | **ORPHANED** — unknown origin |
| `supabase-url` | ❌ Not referenced | **ORPHANED** — unknown origin |

---

## 2. Changes Needed

### 2.1 RAG Secret Migration

The RAG service currently has NO secrets via SM. After Phase 21 (which makes RAG private), RAG still needs DATABASE_URL for its own DB access. Steps:

1. Create SM secret `scaffold-rag-database-url` (or reuse `scaffold-database-url` with the same value — both Gateway and RAG connect to the same Neon DB).
2. Grant `secretmanager.secretAccessor` to `scaffold-rag-sa` on that secret.
3. Update CD workflow RAG deploy step: add `--update-secrets=DATABASE_URL=scaffold-rag-database-url:1` alongside existing `--update-env-vars`.
4. Deploy RAG with `--service-account=scaffold-rag-sa`.

**Decision needed:** Reuse `scaffold-database-url` for both Gateway and RAG (simpler, one secret to rotate), or create separate secrets per service (more granular, double rotation effort). Recommendation: reuse — both services connect to the same database.

### 2.2 Gateway Secret Consolidation

- Gateway already has `DATABASE_URL` and `SECRET_KEY` via SM.
- `JWT_ALGORITHM`, `DATABASE_SSL`, `DEBUG`, `CORS_ORIGINS` are non-sensitive config — leave as env var values.
- Ensure `--update-secrets` and `--update-env-vars` are both present in the same deploy command (Cloud Run replaces env-vars destructively).

### 2.3 Service Account Access

| SA | Secrets It Needs | Action |
|----|-----------------|--------|
| `scaffold-gateway-sa` (Phase 21) | `scaffold-database-url`, `scaffold-secret-key` | Add `secretmanager.secretAccessor` via per-secret IAM |
| `scaffold-rag-sa` (new) | `scaffold-database-url` | Create SA, add `secretmanager.secretAccessor` |
| Default compute SA | NONE (after migration) | Remove `secretmanager.secretAccessor` at project level |

### 2.4 CI/CD WIF Setup

**Workflow Identity Federation is the recommended approach** to eliminate `GCP_SA_KEY` GitHub Secret.

1. Create `scaffold-ci-sa` with required roles:
   - `roles/run.admin` (deploy Cloud Run)
   - `roles/artifactregistry.writer` (push images)
   - `roles/iam.serviceAccountUser` (act-as runtime SA)
   - `roles/secretmanager.secretAccessor` (access CI-needed secrets)
2. Create WIF pool and provider in GCP:
   ```bash
   gcloud iam workload-identity-pools create "scaffold-ci-pool" \
     --location="global" --project="${PROJECT_ID}"
   gcloud iam workload-identity-pools providers create-oidc "github-oidc" \
     --location="global" \
     --workload-identity-pool="scaffold-ci-pool" \
     --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
     --issuer-uri="https://token.actions.githubusercontent.com" \
     --project="${PROJECT_ID}"
   gcloud iam service-accounts add-iam-policy-binding "scaffold-ci-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
     --role="roles/iam.workloadIdentityUser" \
     --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/scaffold-ci-pool/attribute.repository/${GITHUB_REPOSITORY}" \
     --project="${PROJECT_ID}"
   ```
3. Update CI workflows:
   - Replace `google-github-actions/auth@v2` with `google-github-actions/auth@v2` using WIF:
     ```yaml
     - id: auth
       uses: google-github-actions/auth@v2
       with:
         workload_identity_provider: 'projects/123456789/locations/global/workloadIdentityPools/scaffold-ci-pool/providers/github-oidc'
         service_account: 'scaffold-ci-sa@${{ vars.GCP_PROJECT_ID }}.iam.gserviceaccount.com'
     ```
   - Remove `secrets.GCP_SA_KEY` reference.
   - Keep `secrets.NEON_DATABASE_URL` until SM accessor is proven for CI.

**Note:** The WIF pool ID `scaffold-ci-pool` and the CI SA name `scaffold-ci-sa` are conventions — they can be renamed during planning.

### 2.5 Rotation Policy Document

Create `src/docs/hardening/SECRET_ROTATION_POLICY.md` with:

| Secret | Owner | Cadence | Procedure | Rollback |
|--------|-------|---------|-----------|----------|
| `scaffold-database-url` | Platform | Quarterly | Create new version → update `--update-secrets` version → deploy | Restore previous version ref |
| `scaffold-secret-key` | Platform | Quarterly | Same pattern | Same |
| `GOOGLE_API_KEY` | Platform | Monthly | Regenerate in GCP Console → update SM version | Restore old key |
| `CODECOV_TOKEN` | Platform | Yearly | Regenerate in Codecov → update GitHub Secret | Restore old token |

### 2.6 Orphaned Secret Audit

Check each orphaned secret against:
- Cloud Run env vars (all 3 services)
- CI workflow references (4 workflow files)
- `.env.example` and `docker-compose.yml`

Classify as:
- **ACTIVE**: Referenced by at least one live consumer
- **ORPHANED_DELETED**: No references, safe to delete
- **ORPHANED_RETAINED**: No references but retained for documented rationale (e.g., sigma project may still exist separately)

---

## 3. Files Likely Modified

| File | Change Type | Action |
|------|-------------|--------|
| `src/deploy/infra/configure_rag_service_auth.sh` | **Modify** | Add secret accessor binding steps (or create separate script) |
| `src/deploy/infra/setup_secret_access.sh` | **New** | Dedicated SA + SM IAM setup script |
| `src/deploy/infra/setup_wif.sh` | **New** | WIF pool/provider + CI SA setup script |
| `.github/workflows/ci-cd.yml` | **Modify** | Add `--update-secrets` for RAG deploy; add `--service-account` for RAG; update WIF auth |
| `.github/workflows/ci-required.yml` | **Modify** | Switch to WIF auth |
| `.github/workflows/ci-nightly.yml` | **Modify** | Switch to WIF auth |
| `.github/workflows/nightly-rag-eval.yml` | **Modify** | Switch to WIF auth |
| `src/docs/hardening/SECRET_ROTATION_POLICY.md` | **New** | Rotation policy document |
| `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` | **Modify** | Update with execution status if needed |

---

## 4. Risks & Edge Cases

| Risk | Impact | Mitigation |
|------|--------|------------|
| Cloud Run `--update-secrets` without `--update-env-vars` wipes plain env vars | Lost non-secret config | Always include both in the same `gcloud run deploy` command |
| Secret version `:1` hardcoded in CD | New secret version = need to update CD | Use variable for version; document manual update procedure |
| WIF setup breaks CI | All CI jobs fail | Test WIF on a non-critical workflow first; keep `GCP_SA_KEY` as fallback until proven |
| Removing default compute SA secretAccessor breaks undeployed services | Services can't start | Verify all services have dedicated SA access BEFORE removal |
| Orphaned secret deletion | Irreversible if secret is actually needed | Retain 30 days; document rationale |
| RAG SA creation fails mid-CD | RAG deploy fails | Use idempotent script (describe-before-create pattern from Phase 21) |

---

*Phase: 22-c2-secret-manager-migration-planned-see-continuation-roadmap*
*Research complete: 2026-05-19*
