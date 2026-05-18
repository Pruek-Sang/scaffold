## Summary
- Add `Docker/Dockerfile.frontend-cloudrun` — multi-stage node:20-alpine to nginx:1.25-alpine with build-time assertion for non-empty `VITE_SCAFFOLD_API_BASE_URL`
- Add `Docker/nginx-cloudrun.conf` — SPA fallback, `/health` JSON endpoint, security headers, no upstream proxy
- Rewrite `.github/workflows/ci-cd.yml` — frontend deploys to Cloud Run (not GCS), strict HTML health check (rejects XML), CORS with dynamic frontend URL, deploy order: frontend then gateway then RAG, `--update-env-vars` for gateway+RAG
- Add Cloud Run Dockerfile build verification to `.github/workflows/ci-required.yml`

## Why
GCS static hosting returns XML `ListBucketResult` at root URL when accessed via `BUCKET.storage.googleapis.com` (only works with custom domain + CNAME). Cloud Run with nginx serves proper SPA and allows health checks.

## Test Plan
- [ ] CI build-push job builds `Dockerfile.frontend-cloudrun` successfully
- [ ] CD deploys `scaffold-web-portal` Cloud Run service
- [ ] Strict HTML health check passes (`<!doctype html>` found, no XML)
- [ ] Gateway CORS includes Cloud Run frontend URL
- [ ] Manual: visit Cloud Run URL, SPA loads

## Track
Track A2+A3+A4 of Production Recovery Plan
