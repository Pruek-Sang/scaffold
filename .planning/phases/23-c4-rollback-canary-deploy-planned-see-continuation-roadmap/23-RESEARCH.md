# Phase 23: C4 Rollback & Canary Deployment — Research

**Date:** 2026-05-19
**Researcher:** deepseek-coder (research mode)
**Status:** Complete
**BLOCKED until Phase 22 verified.**

---

## 1. Current Deploy Architecture

### 1.1 Current `gcloud run deploy` Command (ci-cd.yml)

Each service is deployed with a pattern similar to:

```yaml
- name: Deploy gateway to Cloud Run
  run: |
    gcloud run deploy "${SERVICE}" \
      --image="${IMAGE}" \
      --region="${REGION}" \
      --platform=managed \
      --allow-unauthenticated \
      --update-env-vars="ENVIRONMENT=${ENV},..." \
      --update-secrets="DATABASE_URL=scaffold-database-url:1,..." \
      --service-account="scaffold-gateway-sa@..." \
      --quiet
```

**Key observations:**
- No `--no-traffic` flag — deploy goes directly to 100% traffic.
- No traffic splitting after deploy.
- No automated rollback on smoke failure.
- Env vars and secrets are hardcoded per-service (duplicated across 3 deploy blocks).

### 1.2 Traffic Management

Cloud Run revisions are versioned. Each new deploy creates a new revision. Currently:
- All traffic goes to the latest revision immediately.
- Previous revisions remain available for manual rollback via `gcloud run services update-traffic --to-revisions=PREV=100`.
- No automated tracking of which revision was previous.

### 1.3 Health Checks After Deploy

- **Gateway:** `curl -f -o /dev/null -w "%{http_code}" <gateway-url>/health` — expects 200.
- **RAG:** `gcloud run revisions list --service=<service>` (Phase 21 change from direct curl).
- **Web Portal:** `curl -f -o /dev/null -w "%{http_code}" <portal-url>/` — expects 200.
- **Smoke:** `pytest scratch/test_post_deploy_*.py` — calls Gateway with auth.

---

## 2. Changes Needed

### 2.1 Rollback Script

**Location:** `src/deploy/infra/rollback.sh`

**Signature:**
```bash
rollback.sh <service> [<revision>] [--dry-run]
```

- If `<revision>` is omitted or "previous", auto-detect the previous revision by listing revisions sorted by creation timestamp, excluding the current serving revision.
- Use `gcloud run services update-traffic --to-revisions=<revision>=100`.
- Support `--dry-run` for safe testing.
- Validate revision exists before updating traffic.

**Auto-detect previous revision:**
```bash
# Get current serving revision
CURRENT=$(gcloud run services describe "${SERVICE}" --region="${REGION}" \
  --format="value(status.latestReadyRevisionName)" --quiet)

# Get the revision deployed just before current
PREVIOUS=$(gcloud run revisions list --service="${SERVICE}" --region="${REGION}" \
  --filter="metadata.name!=${CURRENT}" \
  --sort-by=~metadata.creationTimestamp --limit=1 \
  --format="value(metadata.name)" --quiet)
```

### 2.2 Composite Action

**Location:** `.github/actions/deploy-cloud-run/action.yml`

**Inputs:**
- `service-name` — Cloud Run service name
- `image-url` — Fully qualified image URL
- `region` — GCP region
- `env-vars` — Comma-separated `KEY=value` pairs
- `secrets` — Comma-separated `KEY=secret:version` pairs
- `service-account` — Runtime SA email
- `allow-unauthenticated` — true/false
- `canary-enabled` — true/false (default true)
- `canary-percentage` — integer (default 10)
- `canary-duration-seconds` — integer (default 120)
- `health-check-command` — shell command for health check
- `smoke-test-command` — shell command for smoke tests
- `project-id` — GCP project ID

**Steps:**
1. Capture current revision: `gcloud run services describe <service>` extract `status.latestReadyRevisionName`.
2. Deploy new revision: `gcloud run deploy <service> --image=... --no-traffic --update-env-vars=... --update-secrets=... --service-account=...`.
3. Traffic split: `gcloud run services update-traffic --to-revisions=LATEST=<canary-percentage>`.
4. Wait: `sleep <canary-duration>`.
5. Run smoke tests.
6. If smoke pass: `gcloud run services update-traffic --to-revisions=LATEST=100`.
7. If smoke fail: `rollback.sh <service> <pre-deploy-revision>`; exit 1.

### 2.3 CD YAML Changes

Before refactoring, the 3 deploy blocks (gateway, RAG, web-portal) each look like:

```yaml
gateway-service.yml:  # current, ~20 lines
  gcloud run deploy scaffold-gateway --image=... --region=... --allow-unauthenticated \
    --update-env-vars="ENVIRONMENT=${ENV},JWT_ALGORITHM=HS256,..." \
    --update-secrets="DATABASE_URL=scaffold-database-url:1,SECRET_KEY=scaffold-secret-key:1" \
    --service-account="scaffold-gateway-sa@${PROJECT}.iam.gserviceaccount.com"
```

After refactoring:

```yaml
- name: Deploy gateway
  uses: ./.github/actions/deploy-cloud-run
  with:
    service-name: ${{ vars.SCAFFOLD_GATEWAY_SERVICE }}
    image-url: ${{ steps.build-gateway.outputs.image }}
    region: ${{ vars.GCP_REGION }}
    service-account: scaffold-gateway-sa@${{ vars.GCP_PROJECT_ID }}.iam.gserviceaccount.com
    allow-unauthenticated: 'true'
    env-vars: ENVIRONMENT=${{ env.ENV }},JWT_ALGORITHM=HS256,...
    secrets: DATABASE_URL=scaffold-database-url:1,SECRET_KEY=scaffold-secret-key:1
    canary-enabled: 'true'
    canary-duration-seconds: ${{ vars.CANARY_DURATION_SECONDS || 120 }}
    health-check-command: 'curl -f -o /dev/null -w "%{http_code}" <url>/health'
```

---

## 3. Files Likely Created/Modified

| File | Change Type | Action |
|------|-------------|--------|
| `src/deploy/infra/rollback.sh` | **New** | Rollback script |
| `.github/actions/deploy-cloud-run/action.yml` | **New** | Composite action for deploy |
| `.github/workflows/ci-cd.yml` | **Modify** | Replace inline deploy blocks with composite action calls |

---

## 4. Risks & Edge Cases

| Risk | Impact | Mitigation |
|------|--------|------------|
| Rollback to revision with different env vars | Service misconfiguration | Rollback must re-apply original env vars from the deploy step that created the revision |
| Canary traffic split during concurrent production deploys | Split targets wrong revision | Use explicit `--to-revisions=LATEST=10` (Cloud Run resolves LATEST at command time) |
| Smoke tests flaky during canary | False positive rollback | Ensure smoke tests are deterministic; use retry for network-sensitive tests |
| Pre-deploy revision capture fails (first deploy of a service) | No revision to roll back to | Skip rollback on first deploy; only enable canary when `latestReadyRevisionName` exists |
| Composite action breaks one service but not others | Partial deploy failure | Each service uses its own composite action call with independent error handling |

---

*Phase: 23-c4-rollback-canary-deploy-planned-see-continuation-roadmap*
*Research complete: 2026-05-19*
