# Google Cloud Build — Lean 3-Tier CI / Safe Canary CD / On-Production LiveTest

All automatic CI, Production CD, On-Production LiveTest, and scheduled RAG evaluation
run natively on **Google Cloud Build (`asia-southeast1`)** with **0 GitHub Actions runner minutes**.

## 3-Tier Pipeline Architecture

| Tier | Trigger (`asia-southeast1`) | YAML Config | When It Runs | Purpose & Anti-Cheat Guarantee |
|---|---|---|---|---|
| **Tier 1 — Fast PR Gate** | `scaffold-ci-fast-pr` (PR → `^main$`) · `scaffold-ci-fast-push` (`^ci/.*$` / manual) | `ci-fast-verify.yaml` | Every PR to `main` (~4–6 min) | Parallel Ruff (`app/` + `src/ai/` + `cloudbuild/`), MyPy, XFail budget cap, static v1.1 catalog guard, Wave 1 contracts, Frontend lint/Prettier/TSC/Vitest (JUnit), 1 GiB Gateway Docker build + 32-code catalog smoke → single `summarize_junit.py` (`0` skips). |
| **Tier 2 — Auto CI/CD + On-Production LiveTest** | `scaffold-full-live-pipeline` (**Auto on push to `^main$`**) | `ci-live-pipeline.yaml` + `release.py` + `migrate.py` | Every push to `main` (single unified build; ignores `codex/*` sync) | 1. Full Pre-Deploy Gate (Backend + Frontend + 1 GiB Gateway + 512 MiB RAG + isolated PG16 migration pass 1/2 + 2-house 32-doc `veraPDF 1.30.4` audit)<br>2. Immutable `@sha256` digest publish<br>3. Safe Production deploy (`configure_rag_service_auth.sh` exclusive IAM → Cloud Run Job `scaffold-migrate` for Alembic + 45 PRELIMINARY + E2E accounts + 24h CI purge + AI quota reset → tagged zero-traffic Canaries → active smoke → 100% promote with reverse auto-rollback → live `/api/v1/rag/ingest`)<br>4. Parallel On-Production LiveTest (`Track L1`: `live_smoke_fast` + Thai Brief + RAG citations · `Track L2`: live 32/32 exports + `veraPDF 1.30.4` + `openpyxl` + `ezdxf` + `LAPIN-3D` IFC4 + RBAC `401/404/isolation/owner.zip 200/contractor.zip 409` + auto-cleanup · `Track L3`: Playwright Visual 3-viewport + Report-Source)<br>5. **Policy 2A Auto-Rollback:** If Canary, Track L1, or Track L2 fails, traffic automatically reverts to pre-deploy baselines. |
| **Tier 3A — Deep 8-Shard Suite Audit** | `scaffold-ci-full-audit` (Manual on `main`) | `ci-full-audit.yaml` | On-demand / pre-release | Full 8-shard `unit`, `integration`, or `semantic` inventory audit (`cad_shards.py audit`) on isolated PG16 + `veraPDF 1.30.4`. |
| **Tier 3B — Biweekly Thai RAG Golden Eval** | `scaffold-rag-golden-eval` (Cloud Scheduler 1st & 15th 03:00 ICT + Manual) | `ci-rag-golden-eval.yaml` | Scheduled / manual | Runs 20-case `src/ai/tests/test_golden_eval_runner.py` against live Production `scaffold-gateway`. |

## Honest Scope Boundary: Windows Native AutoCAD

Google Cloud Build executes Linux containers and cannot run licensed Windows AutoCAD 2026 (`accoreconsole.exe`).
To run native AutoCAD open/AUDIT/save/reopen verification against an exact deployed Cloud Build release:
1. Download the Cloud Build evidence archive from:
   `gs://scaffold-cd-evidence-gen-lang-client-0658701327/scaffold-evidence/normal/cloud-build/<BUILD_ID>/onprod-evidence.tar.gz`
2. Run `scratch/run_native_autocad_gate.ps1` on the licensed Windows workstation.

## Manual Emergency Rollback

```bash
bash src/deploy/infra/rollback.sh scaffold-web-portal <PREV_REV> --region=asia-southeast1 --project=gen-lang-client-0658701327
bash src/deploy/infra/rollback.sh scaffold-gateway    <PREV_REV> --region=asia-southeast1 --project=gen-lang-client-0658701327
bash src/deploy/infra/rollback.sh scaffold-rag        <PREV_REV> --region=asia-southeast1 --project=gen-lang-client-0658701327
```
