## Summary
- Add `scratch/test_live_frontend_smoke.py` — 3 tests: root HTML check, /health JSON xfail on GCS, SPA fallback
- Add `scratch/test_live_artifact_smoke.py` — full pipeline smoke: register, login, project, brief, design run, LOAD-SCHEDULE export, download, strict XLSX validation (exact MIME, PK magic bytes, .xlsx filename)
- Add `tests/__init__.py` — enables `from tests.golden...` imports in CI
- Add `golden-test-gate` CI job — runs 170 golden tests as pre-deploy gate before build-push
- Increase post-deploy-smoke timeout to 25 minutes

## Why
Production has no live smoke tests. Golden tests run locally only. This adds pre-deploy golden gate and post-deploy live smoke to catch regressions before they reach production.

## Test Plan
- [ ] `golden-test-gate` job runs 170 golden tests and passes
- [ ] Post-deploy smoke runs live frontend + artifact tests against production
- [ ] `tests/__init__.py` resolves `from tests.golden...` imports in CI

## Track
Track A5+A6 + Track B1 of Production Recovery Plan
