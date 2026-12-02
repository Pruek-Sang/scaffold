# Cloud Build Direct CI/CD (Zero GitHub Actions Minutes)

This directory contains Google Cloud Build pipelines triggered directly from GitHub
(via Cloud Build 2nd-gen GitHub App connection) so CI/CD runs on GCP without
consuming GitHub Actions runner minutes.

## Pipelines

| File | Purpose | Anti-Cheat Guarantee |
|---|---|---|
| `ci-fast-verify.yaml` | Fast PR/Push gate: Ruff, Mypy, Frontend Lint/Prettier/TS, Fast Contract/BOQ/CAD Tests, Gateway Docker Build + 1 GiB `pip check` + 27-export ASGI check | Fail-closed via `summarize_junit.py`: requires `>= 30` tests, `0` failures, `0` errors, `0` skips |
| `ci-full-audit.yaml` | Full suite verification (`integration`, `unit`, or `semantic`) with clean PostgreSQL 16 (`pgvector`), Alembic, 3 seeds, SHA-pinned `veraPDF 1.30.4`, `cad_shards.py run` + `cad_shards.py audit` | Enforces complete test inventory (no dropped/skipped tests) via `cad_shards.py audit` + `summarize_junit.py` |
| `summarize_junit.py` | Standalone stdlib JUnit/receipt parser + Markdown table printer + optional GitHub Commit Status / PR Comment reporter | Fails if 0 reports, `< --min-tests`, any failure/error, or `> --max-skipped` |

## One-Time Setup: Connect GitHub Repo to Cloud Build (2nd-Gen)

1. Grant Cloud Build P4SA (`service-203658178245@gcp-sa-cloudbuild.iam.gserviceaccount.com`)
   Secret Manager Admin so Cloud Build can store the GitHub OAuth token, OR connect
   directly in GCP Console:
   - Open: `https://console.cloud.google.com/cloud-build/repositories/2nd-gen?project=gen-lang-client-0658701327`
   - Click **Link Repository** → choose region `asia-southeast1` → connect `Pruek-Sang/scaffold`.
2. Create Triggers pointing to:
   - **PR / Push Fast Gate:** `src/deploy/cloudbuild/ci-fast-verify.yaml`
   - **Manual Full Suite Audit:** `src/deploy/cloudbuild/ci-full-audit.yaml`
3. Once linked, every push/PR automatically shows live **Pending / Pass / Fail**
   status under GitHub **Checks** with a direct link to the streaming Cloud Build log.
