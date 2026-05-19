# Secret Rotation Policy — SCAFFOLD

**Status:** Active
**Owner:** DevOps / Cipher
**Created:** 2026-05-19
**Review cadence:** Quarterly

---

## Active Secrets

| Secret Name | Type | Used By | Rotation Cadence | Rotation Owner | Procedure | Rollback |
|-------------|------|---------|-----------------|----------------|-----------|----------|
| `scaffold-database-url` | Neon PostgreSQL connection string | Gateway, RAG | 90 days | DevOps | 1. Create new Neon branch or rotate password in Neon console. 2. Create new SM version: `gcloud secrets versions add scaffold-database-url --data-file=-`. 3. Update Cloud Run services with new version ref. 4. Verify health endpoints. | Revert Cloud Run `--update-secrets` to previous version number. |
| `scaffold-secret-key` | JWT signing key (HS256) | Gateway, RAG | 180 days | DevOps | 1. Generate new key: `openssl rand -hex 64`. 2. Create new SM version. 3. Update BOTH services simultaneously (gateway + RAG) to avoid token invalidation window. 4. Existing sessions invalidated — users re-login. | Revert to previous SM version. All active sessions re-validate. |
| `gemini-key` | Google Gemini API key | RAG (AI inference) | 365 days | DevOps | 1. Create new API key in Google Cloud Console. 2. Update SM version. 3. Verify RAG health. | Revert to previous SM version. |

## Orphaned Secrets — Retained with Rationale

| Secret Name | Classification | Retention Rationale |
|-------------|---------------|-------------------|
| `sigma-database-url` | ORPHANED_RETAINED | Legacy project reference — may be needed for data migration audit |
| `sigma-gemini-key` | ORPHANED_RETAINED | Legacy project reference — same as above |
| `sigma-mistral-key` | ORPHANED_RETAINED | Legacy project reference — same as above |
| `sigma-supabase-service-key` | ORPHANED_RETAINED | Legacy Supabase instance — retained for potential data recovery |
| `sigma-supabase-url` | ORPHANED_RETAINED | Legacy Supabase instance — same as above |
| `spec-google-api-key` | ORPHANED_RETAINED | Spec project reference — may be needed for migration audit |
| `spec-supabase-key` | ORPHANED_RETAINED | Spec project reference — same as above |
| `spec-supabase-url` | ORPHANED_RETAINED | Spec project reference — same as above |
| `supabase-service-key` | ORPHANED_RETAINED | Previous Supabase instance — retained for potential recovery |
| `supabase-url` | ORPHANED_RETAINED | Previous Supabase instance — same as above |

## Rollback Procedure

For each secret rotation:
1. Identify the previous SM version number (from `gcloud secrets versions list <name>`).
2. Update Cloud Run service(s) with `--update-secrets=<ENV_VAR>=<secret_name>:<prev_version>`.
3. Verify health endpoints return 200.
4. Verify application logs show successful DB/JWT connections.

## Notes

- Default compute SA (`*-compute@developer.gserviceaccount.com`) retains `secretmanager.secretAccessor` on some secrets for backward compatibility. Future cleanup should scope this down to only the dedicated runtime SAs.
- WIF (Workload Identity Federation) for CI is planned but not yet implemented — CI still uses `GCP_SA_KEY` GitHub Secret.
