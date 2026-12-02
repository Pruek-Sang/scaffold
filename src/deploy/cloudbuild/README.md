# Cloud Build CI and GitHub reporting

This directory contains Google Cloud Build pipelines triggered directly from GitHub
(via Cloud Build 2nd-gen GitHub App connection) so CI/CD runs on GCP without
consuming GitHub Actions runner minutes.

## Pipelines

| File | Purpose | Anti-Cheat Guarantee |
|---|---|---|
| `ci-fast-verify.yaml` | Fast PR/Push gate: Ruff, Mypy, Frontend Lint/Prettier/TS, Fast Contract/BOQ/CAD Tests, Gateway Docker Build + 1 GiB `pip check` + 27-export ASGI check | Fail-closed via `summarize_junit.py`: requires `>= 30` tests, `0` failures, `0` errors, `0` skips |
| `ci-full-audit.yaml` | Full suite verification (`integration`, `unit`, or `semantic`) with clean PostgreSQL 16 (`pgvector`), Alembic, 3 seeds, SHA-pinned `veraPDF 1.30.4`, `cad_shards.py run` + `cad_shards.py audit` | Enforces complete test inventory (no dropped/skipped tests) via `cad_shards.py audit` + `summarize_junit.py` |
| `ci-live-pipeline.yaml` | All-in-one CI/CD + Real Live 27/27 Audit (`scaffold-full-live-pipeline`): Ruff/Mypy/Fast tests + Frontend lint/Docker build + Production Gateway `1 GiB` build + Live HTTP 27/27 x 2 houses (North 50 sq.w. + East 60 sq.w.) against PG16 + `veraPDF 1.30.4` + CAD Truth + A2 vs CAD + BOQ #10 source gate | Non-aborting red collector (`fail-fast=false`), fails closed via `summarize_junit.py` (`0` skipped, `0` failed) so every genuine system red is visible in one run |
| `summarize_junit.py` | Standalone stdlib JUnit/receipt parser + Markdown table printer + optional GitHub Commit Status / PR Comment reporter | Fails if 0 reports, `< --min-tests`, any failure/error, or `> --max-skipped` |

## Running and reading the gates

- PR and push triggers run the Fast Gate. GitHub shows the native Google Cloud
  Build check against the tested commit even when Actions runner minutes are
  unavailable.
- Full Audit is manual. Choose one suite with `_SUITE`. Each suite executes
  all eight shards, checks their inventory against the Cloud Build ID and Git
  checkout, and requires the complete audit plus the JUnit verdict. Each shard
  receives a fresh database cloned from the migrated and seeded template.
- The optional **Cloud Build Result** workflow reads an existing native check.
  Select the same ref, gate, and build ID. It uses one short Actions job.
  Missing, incomplete, and unsuccessful checks all prevent a green result.
- Fast Gate and Full Audit cover different test sets. The required CI check
  and the production post-deploy live gate retain their existing conditions.
  Confirm Cloud Build allowance before starting a manual Full Audit.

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
