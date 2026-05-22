# RCA Packet — CD Deploy 26293507087 deploy failure

## Status flags

- PERSONA_LOCK=ON
- RCA_GATE=ON
- CODEX_RCA_REQUIRED=YES
- GEMINI_ALLOWED=NO

## Incident summary

- Workflow: `CD Deploy`
- Run ID: `26293507087`
- Run URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26293507087`
- Head SHA: `3baddc7baef27c6cc2e984549e02fad8d77fa5e9`
- Branch: `main`
- Failed job: `deploy`
- Failed job database ID: `77402092804`
- Failed step: `Deploy RAG (canary, no-traffic)` / Cloud Run traffic route to `scaffold-rag-00070-cs7`
- Result: `deploy=failure`; all post-deploy jobs skipped:
  - `post-deploy-smoke=skipped`
  - `post-deploy-live-file-open=skipped`
  - `post-deploy-live-e2e=skipped`
  - `post-deploy-catalog-guard=skipped`
  - `post-deploy-live-gate=skipped`

## Current repo state

- Branch: `main`
- HEAD: `3baddc7baef27c6cc2e984549e02fad8d77fa5e9`
- Dirty tree summary at collection time:
  - Modified unrelated/local: `bridge/latest-handoff.json`, `src/docs/PHASE_23_5_TRADEOFF_REPORT.md`
  - Untracked unrelated docs/scratch/reference files remain present.
  - RCA packet file itself is new in `scratch/`.
- Do not stage unrelated files.

## CI/CD evidence

CI Required `26292950647` for the same HEAD succeeded before CD started:

- `detect=success`
- `actionlint=success`
- `lint-frontend=success`
- `check-migrations=success`
- `build-verify=success`
- `lint-backend=success`
- `test-backend=success`
- `test-frontend=success`
- `live-regression=success`
- `document-semantic-gate=success`
- `integration=success`
- `ci-pass=success`

CD Deploy `26293507087` job metadata:

- `ci-gate=success`
- `setup=success`
- `golden-test-gate=success`
- `frontend-test-gate=success`
- `backend-test-gate=success`
- `ai-test-gate=success`
- `deploy-safety-guard=success`
- `build-push-rag=success`
- `build-push-frontend=success`
- `build-push-gateway=success`
- `deploy=failure`

## Exact failing deploy log snippet

```text
Deploy Service
Service:        scaffold-rag
Image:          asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/scaffold-rag:3baddc7baef27c6cc2e984549e02fad8d77fa5e9
Region:         asia-southeast1
Project:        gen-lang-client-0658701327
Canary mode:    true
Canary percent: 10%

--- Step 1: Save previous revision ---
Previous revision: scaffold-rag-00069-pr5

--- Step 2: Deploy scaffold-rag ---
Service [scaffold-rag] revision [scaffold-rag-00070-cs7] has been deployed and is serving 0 percent of traffic.

--- Step 5: Route canary traffic ---
Routing: 10% → scaffold-rag-00070-cs7, 90% → scaffold-rag-00069-pr5
Routing traffic........................................................................................................................................failed
Updating traffic failed
URL: https://scaffold-rag-rc5mtgajza-as.a.run.app
Traffic:
  90%  (currently 100%) scaffold-rag-00069-pr5
  10%  (currently -)    scaffold-rag-00070-cs7
ERROR: (gcloud.run.services.update-traffic) The user-provided container failed to start and listen on the port defined provided by the PORT=8080 environment variable within the allocated timeout. This can happen when the container port is misconfigured or if the timeout is too short. The health check timeout can be extended. Logs for this revision might contain more information.
Logs URL: https://console.cloud.google.com/logs/viewer?project=gen-lang-client-0658701327&resource=cloud_run_revision/service_name/scaffold-rag/revision_name/scaffold-rag-00070-cs7
Process completed with exit code 1.
```

Auto-rollback evidence:

```text
CANARY FAILURE — AUTO-ROLLBACK INITIATED
Rolling back scaffold-web-portal to scaffold-web-portal-00047-2r8...
Service scaffold-web-portal now serves 100% traffic from scaffold-web-portal-00047-2r8.
All services rolled back successfully.
Canary deployment failed. Rollback attempted for all services.
```

## Cloud Run revision log evidence

Command used:

```powershell
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=scaffold-rag AND resource.labels.revision_name=scaffold-rag-00070-cs7" --project="gen-lang-client-0658701327" --limit=80 --format="value(timestamp,severity,textPayload)"
```

Observed stack trace:

```text
2026-05-22T14:39:20.312864Z ERROR Traceback (most recent call last):
  File "/usr/local/bin/uvicorn", line 6, in <module>
    sys.exit(main())
  File "/usr/local/lib/python3.12/site-packages/uvicorn/main.py", line 609, in run
    config.load_app()
  File "/usr/local/lib/python3.12/site-packages/uvicorn/config.py", line 415, in load_app
    return import_from_string(self.app)
  File "/usr/local/lib/python3.12/site-packages/uvicorn/importer.py", line 19, in import_from_string
    module = importlib.import_module(module_str)
  File "/app/main.py", line 112, in <module>
    app = create_application()
  File "/app/main.py", line 89, in create_application
    from app.api.rag import router as rag_router
  File "/app/app/api/__init__.py", line 18, in <module>
    from app.api.sign_offs import router as sign_offs_router
  File "/app/app/api/sign_offs.py", line 32, in <module>
    from app.services.engineer_signoff import (
  File "/app/app/services/engineer_signoff.py", line 17, in <module>
    from app.services.generators.audit_pack_generator import (
  File "/app/app/services/generators/__init__.py", line 21, in <module>
    from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
  File "/app/app/services/generators/floor_plan_pdf_generator.py", line 46, in <module>
    SCAFFOLD_ROOT = Path(__file__).resolve().parents[5]
                    ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 5
2026-05-22T14:39:20.795116705Z WARNING Container called exit(1).
2026-05-22T14:39:20.883182Z ERROR Default STARTUP TCP probe failed 1 time consecutively for container "scaffold-rag-1" on port 8080. The instance was not started.
Connection failed with status CANCELLED.
```

## Relevant code path

- `Docker/Dockerfile.backend` production layout:
  - `WORKDIR /app`
  - `COPY src/backend/app/ ./app/`
  - `COPY src/backend/main.py .`
  - Therefore deployed file path is `/app/app/services/generators/floor_plan_pdf_generator.py`.
- `src/backend/app/services/generators/floor_plan_pdf_generator.py` current code:
  - line 46: `SCAFFOLD_ROOT = Path(__file__).resolve().parents[5]`
  - lines 51-62 use `SCAFFOLD_ROOT / "src" / "backend" / "app" / "assets" / "fonts" / ...`

## Hypotheses

1. **Primary hypothesis:** `Path(__file__).resolve().parents[5]` assumes repository source layout and raises `IndexError` inside the production Cloud Run image where the file path is `/app/app/services/generators/floor_plan_pdf_generator.py`. This import-time exception prevents uvicorn from importing `main:app`; Cloud Run cannot start, so traffic routing fails.
2. Port misconfiguration or timeout. Evidence against: stack trace shows Python import-time `IndexError` before app starts; Docker command uses uvicorn `--port 8080`, matching Cloud Run PORT.
3. Missing Sarabun font asset. Evidence against: missing font should only cause candidate path `.exists()` to be false if path creation succeeds; the observed failure occurs before font existence checks due to invalid `parents[5]`.
4. Secrets/DB/runtime env issue. Evidence against: stack trace occurs during module import before DB connection or request handling.

## Proposed minimal fix

Avoid fixed `parents[5]` at import time. Compute font candidates relative to the current app package path and include deployment-safe absolute fallback paths. For example:

- Define `GENERATOR_DIR = Path(__file__).resolve().parent`.
- Define `APP_DIR = GENERATOR_DIR.parents[1]` or another safe derived path that exists for both source tree and `/app/app` image layout.
- Candidate paths should include:
  - `APP_DIR / "assets" / "fonts" / "Sarabun-Regular.ttf"`
  - `APP_DIR / "assets" / "fonts" / "THSarabunNew.ttf"`
  - source-tree-compatible fallback if needed, but without out-of-range indexing.
  - system font paths.
- Add/import regression that verifies `floor_plan_pdf_generator` imports under a simulated deployment-like short path, or at minimum add a unit test that the module imports and font candidate construction never raises.

## Regression tests to run after fix

- `py -3 -m py_compile src/backend/app/services/generators/floor_plan_pdf_generator.py`
- `py -3 -m pytest src/backend/tests/semantic/test_v1_1_catalog_guard.py -q`
- `py -3 -m pytest src/backend/tests/golden/test_live_acceptance_test_contracts.py -q`
- `py -3 -m pytest src/backend/tests/exports/test_a6_a7_c4_x3_future.py --collect-only -q`
- `cd src/frontend; npm exec tsc -- --noEmit`
- Push to trigger CI/CD, then verify post-deploy jobs.

## DO_NOT_TOUCH boundaries

- Do not weaken or skip live acceptance tests.
- Do not change CD gate semantics to ignore deploy failure.
- Do not change Cloud Run port/timeout unless logs disprove code import failure.
- Do not modify secrets, Cloud credentials, DB URLs, or service accounts.
- Do not stage unrelated docs/scratch files.
- Do not remove Sarabun tracking guard; fix the path logic only.
