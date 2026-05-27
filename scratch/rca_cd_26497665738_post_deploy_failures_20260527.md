# RCA Packet — CD Deploy 26497665738 post-deploy failures

## Incident

- Repository: `Pruek-Sang/scaffold`
- Local branch: `main`
- Local HEAD: `3e6592d920cdf2a1564543ba08aadc299ffdfbbc`
- Failed remote run: `26497665738`
- Failed remote run URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26497665738`
- Failed remote run head SHA: `bd37652ffa91b66a7ca966d44bea73d9ee18debb`
- Latest queued/in-progress CD for current HEAD: `26498641395` at `3e6592d920cdf2a1564543ba08aadc299ffdfbbc`
- Related successful CI for current HEAD: `26497896099` concluded `success`
- Related successful Live Smoke Fast for current HEAD:
  - `26497914706` workflow_dispatch concluded `success`
  - `26498983181` workflow_run concluded `success`

## Dirty Tree Summary

Pre-existing dirty tree is large and mostly unrelated. Do not stage broad changes.

Relevant expected files if a fix is confirmed:

- `.github/workflows/ci-cd.yml`
- `src/frontend/e2e/live-integration.spec.ts`
- `src/frontend/e2e/live-visual.spec.ts`
- Optional targeted tests under `scratch/` only if needed

## Failed Jobs and Steps

### 1. `post-deploy-live-e2e` — job `78033383471`

- Job URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26497665738/job/78033383471`
- Failing step: `Live E2E test against deployed frontend`
- Command:
  - `npx playwright test e2e/live-integration.spec.ts --project=chromium --workers=1`
- Environment:
  - `PLAYWRIGHT_BASE_URL=https://scaffold-web-portal-rc5mtgajza-as.a.run.app`
  - `LIVE_API_URL=https://scaffold-gateway-rc5mtgajza-as.a.run.app`
  - `SCAFFOLD_LIVE_E2E=1`
- Log evidence:
  - Backend health was warm: `[global-setup] Backend warm after 1 attempt(s)`.
  - Test executed live flow and proved many live APIs:
    - `[brief-citations] 5 citations returned and UI verified MANDATORY`
    - `GET /api/v1/projects/<projectId>/canvas-data`
    - documents download response matched status `200`
  - Diagnostics show console error:
    - `[error] Failed to load resource: the server responded with a status of 401 ()`
  - Diagnostics show exact API calls immediately around the console 401:
    - `POST /api/v1/auth/refresh`
    - `POST /api/v1/auth/login`
    - `GET /api/v1/me`
    - later repeated `POST /api/v1/auth/refresh` and `GET /api/v1/me`
  - Final failure:
    - `Error: Live E2E must have zero critical console errors. Got 1:`
    - `[error] Failed to load resource: the server responded with a status of 401 ()`
    - Assertion site: `src/frontend/e2e/live-integration.spec.ts:1047`

### 2. `post-deploy-live-visual` — job `78033383546`

- Job URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26497665738/job/78033383546`
- Failing steps:
  - `Run visual live gate`
  - `Run JUnit no-skip guard` only because JUnit records six failures; skip count is zero.
- Command:
  - `npx playwright test e2e/live-visual.spec.ts --project=visual-desktop --project=visual-tablet --project=visual-mobile --workers=1`
- Evidence:
  - All six visual tests failed across desktop/tablet/mobile.
  - Common error:
    - `Error: Login page must have zero critical console errors. Got 1:`
    - `[error] Failed to load resource: the server responded with a status of 401 ()`
    - Assertion site: `src/frontend/e2e/live-visual.spec.ts:302`
  - Full-flow visual tests failed similarly:
    - `Error: All pages must have zero critical console errors. Got 1:`
    - `[error] Failed to load resource: the server responded with a status of 401 ()`
    - Assertion site: `src/frontend/e2e/live-visual.spec.ts:429`
  - JUnit guard evidence:
    - `Tests: 6`
    - `Skipped: 0`
    - `Failures: 6`

### 3. `post-deploy-smoke` — job `78033383706`

- Job URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26497665738/job/78033383706`
- Failing step: `Run actions/checkout@v4`
- Evidence:
  - Checkout attempted to delete workspace contents.
  - Many permission warnings under `src/frontend/node_modules` and `src/frontend/test-results`.
  - Final checkout failure:
    - `Unable to clean or reset the repository. The repository will be recreated instead.`
    - `File was unable to be removed Error: EACCES: permission denied, rmdir '/home/actions/actions-runner/_work/scaffold/scaffold/src/frontend/node_modules/.bin'`
  - All actual smoke test steps were skipped because checkout failed before tests:
    - `Brief smoke test against live API` skipped
    - `Live frontend smoke test` skipped
    - `Live artifact smoke test` skipped
    - `API integration test` skipped
    - `RAG auth verification` skipped

### 4. `post-deploy-catalog-guard` — job `78033383605`

- Job URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26497665738/job/78033383605`
- Failing step: `Run actions/checkout@v4`
- Evidence:
  - Checkout attempted to delete workspace contents.
  - Final checkout failure:
    - `File was unable to be removed Error: EACCES: permission denied, rmdir '/home/actions/actions-runner/_work/scaffold/scaffold/src/frontend/node_modules/.bin'`
  - Actual catalog guard tests were skipped because checkout failed before tests.

### 5. `post-deploy-live-gate` — job `78034140156`

- Job URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26497665738/job/78034140156`
- Failing step: `Checkout repository`
- Evidence:
  - Same class of checkout failure occurred before the gate status could run.
  - The gate would fail anyway because `post-deploy-live-e2e`, `post-deploy-live-visual`, `post-deploy-smoke`, and `post-deploy-catalog-guard` did not pass.

## Suspect Code Paths

### Console 401 gate

- `src/frontend/e2e/live-integration.spec.ts`
  - `INTEGRATION_AUTH_PROBE_401_PATHS = ["/api/v1/me", "/api/v1/auth/refresh"]`
  - `extractIntegrationReferencedAuthPath()` parses only explicit URL/path text from console message.
  - `isIntegrationAuthProbe401Error()` suppresses only when the console message itself references the exact auth-probe path.
  - Failure line: `criticalErrors` assertion at line `1047`.
- `src/frontend/e2e/live-visual.spec.ts`
  - `AUTH_PROBE_401_PATHS = ["/api/v1/me", "/api/v1/auth/refresh"]`
  - `extractReferencedAuthPath()` parses only explicit URL/path text from console message.
  - `isAuthProbe401Error()` suppresses only when the console message itself references the exact auth-probe path.
  - Failure lines: line `302` and line `429`.

Observed browser console text from Chromium is generic:

```text
[error] Failed to load resource: the server responded with a status of 401 ()
```

It does not include `/api/v1/me` or `/api/v1/auth/refresh`, even though response/request diagnostics observed those exact endpoints. This may mean the filter is too strict for Chromium's console payload format after the Phase 23.7 tightening.

### Checkout cleanup

- `.github/workflows/ci-cd.yml`
  - Several pre-deploy/self-hosted jobs include a pre-checkout step:
    - `Clean stale workspace artifacts (Docker-assisted)`
    - `docker run --rm -v "${GITHUB_WORKSPACE}:/workspace" alpine sh -c "rm -rf /workspace/src/frontend/node_modules /workspace/src/frontend/test-results"`
  - Missing pre-checkout cleanup in post-deploy jobs:
    - `post-deploy-smoke` line `1268`
    - `post-deploy-live-file-open` line `1323`
    - `post-deploy-live-e2e` line `1375` (container job)
    - `post-deploy-catalog-guard` line `1437`
    - `post-deploy-live-visual` line `1468`
    - `post-deploy-live-gate` line `1543`
  - Post-deploy E2E/visual jobs run Node/Playwright and leave `src/frontend/node_modules` / `src/frontend/test-results` in the shared self-hosted workspace. Later jobs' checkout clean then cannot remove some files due permissions.

## Hypotheses

1. **H1 — Test filter bug after Phase 23.7 tightening:**
   - The new exact-path filter requires console text to include the endpoint path, but Chromium's resource-error console message is generic and omits the URL.
   - Network/request diagnostics still show the exact 401 sources are `/api/v1/auth/refresh` and `/api/v1/me`.
   - Minimal fix likely must preserve the policy: only suppress exact auth-probe 401s (`/api/v1/me`, `/api/v1/auth/refresh`) and not unrelated/generic 401s. Candidate: track all 401 response paths/counts, then allow a generic Chromium 401 console message only when all observed 401 responses during that page/session are exact known auth probes and there is a remaining one-to-one auth-probe 401 budget.

2. **H2 — Product/auth runtime regression:**
   - The app might be causing real unauthenticated API calls outside the accepted auth probes.
   - Evidence currently weakens this hypothesis because diagnostics only list exact known auth probes around the console 401, and the flow otherwise succeeded (brief citations, canvas-data, downloads).
   - Needs Codex confirmation by inspecting the test code and failure logs.

3. **H3 — Self-hosted runner workspace ownership bug:**
   - Checkout failures are caused by stale `src/frontend/node_modules` and `src/frontend/test-results` files left with permissions that the next host job cannot remove.
   - Evidence: checkout fails before tests with EACCES under those exact paths; existing successful jobs use Docker-assisted pre-checkout cleanup but affected post-deploy jobs do not.

4. **H4 — GitHub checkout service/network issue:**
   - Disfavored. Logs show local file removal EACCES, not remote fetch/auth/network failure.

## Proposed Minimal Fixes for Codex Review

Do not implement until Codex RCA confirms.

1. Preserve exact auth-probe-only policy but make the filter compatible with Chromium's generic console error text:
   - Track all 401 responses for the page/session.
   - Suppress generic `status of 401` console messages only if:
     - at least one exact auth-probe 401 was observed on `/api/v1/me` or `/api/v1/auth/refresh`,
     - no non-auth-probe 401 response was observed,
     - and there is remaining auth-probe 401 count budget so each generic console message consumes one observed exact auth-probe 401.
   - Still suppress direct path-bearing console messages only when the exact path is one of the two allowed auth probes.
   - Do not suppress `/api/v1/me-extra`, `/api/v1/me/settings`, `/api/v1/auth/refresh-extra`, or any non-auth 401.

2. Add pre-checkout stale workspace cleanup to post-deploy jobs in `.github/workflows/ci-cd.yml`:
   - For host jobs: Docker-assisted cleanup before `actions/checkout@v4`.
   - For container job `post-deploy-live-e2e`: direct `rm -rf` before checkout inside the container, because Docker socket may not be available inside the Playwright container.
   - Consider applying to `post-deploy-live-gate` too so the final gate can report actual job statuses instead of failing at checkout.

## Regression Tests / Verification Candidates

Local/CI syntax:

```powershell
npx tsc --noEmit --pretty false
py -3 -m py_compile scratch/test_live_file_open_artifacts.py scratch/test_accepted_needs_evidence_contract.py
```

Targeted static/unit guard candidates:

```powershell
py -3 -m pytest scratch/test_accepted_needs_evidence_contract.py -q
```

Workflow validation:

```powershell
gh run view <run-id> --json status,conclusion,jobs
```

Required remote verification after fixes:

- CI Required for new HEAD must pass.
- CD Deploy for new HEAD must reach final `post-deploy-live-gate` success.
- Visual Live Gate must be blocking and pass with `Skipped: 0`.
- Live Smoke Fast should remain green on self-hosted runner.

## DO_NOT_TOUCH

- Do not weaken visual/live E2E acceptance from blocking to warn-only.
- Do not bypass console error gate.
- Do not broaden 401 suppression to all generic 401 messages.
- Do not mock live APIs or page routes.
- Do not change secrets or Cloud Run service configs unless logs prove product runtime failure.
- Do not remove accepted `NEEDS_EVIDENCE` metadata enforcement.
- Do not use `git add .`.
