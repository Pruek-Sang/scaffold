# RCA Packet — Live Smoke Fast #76 Failing Before Execution

## Trigger

User reported Live Smoke Fast #76 is still failing and instructed not to call all live workflows green.

## Run Evidence

- Run id: `26480879903`
- Workflow: `Live Smoke Fast`
- Event: `workflow_run`
- Branch: `main`
- Head SHA: `592f72c642194c98ee22b76372eeb2021ac1cfad`
- Run URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26480879903`
- Job URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26480879903/job/77977618893`
- Job conclusion: `failure`
- Job started: `2026-05-26T23:22:39Z`
- Job completed: `2026-05-26T23:22:41Z`
- Steps array from GitHub API: `[]`
- Runner name from user evidence: empty / unavailable
- Log from user evidence: not found

GitHub CLI metadata collected locally:

```json
{
  "conclusion": "failure",
  "databaseId": 26480879903,
  "event": "workflow_run",
  "headBranch": "main",
  "headSha": "592f72c642194c98ee22b76372eeb2021ac1cfad",
  "jobs": [
    {
      "completedAt": "2026-05-26T23:22:41Z",
      "conclusion": "failure",
      "databaseId": 77977618893,
      "name": "Live smoke against Cloud Run",
      "startedAt": "2026-05-26T23:22:39Z",
      "status": "completed",
      "steps": [],
      "url": "https://github.com/Pruek-Sang/scaffold/actions/runs/26480879903/job/77977618893"
    }
  ],
  "workflowName": "Live Smoke Fast"
}
```

## Current Workflow Comparison

### `.github/workflows/live-smoke-fast.yml`

- Trigger: `workflow_dispatch` and `workflow_run` after `CD Deploy`.
- Runner: `ubuntu-latest`.
- Env URL source: dispatch inputs, repo variables, then hardcoded Cloud Run URLs.
- Steps:
  1. checkout
  2. run `./scratch/live_smoke_fast.ps1` with `shell: pwsh`

### `.github/workflows/ci-cd.yml` post-deploy smoke

- Job: `post-deploy-smoke`
- Runner: `[self-hosted, Linux, X64, stable-ci]`
- URL source: `needs.deploy.outputs.gateway_url`, `needs.deploy.outputs.frontend_url`, `needs.deploy.outputs.rag_url`.
- Runs multiple pytest smoke suites after deploy.

## Suspected Root Cause

Because `steps=[]`, no checkout/script step ran. This points to workflow/runner allocation or GitHub-hosted runner infrastructure before execution, not product logic. The current fast workflow uses `ubuntu-latest`, while canonical CD gates use the stable self-hosted runner pool.

## Additional Evidence Collected After Codex `NEEDS_MORE_EVIDENCE`

GitHub job API for job `77977618893`:

```json
{
  "check_run_url": "https://api.github.com/repos/Pruek-Sang/scaffold/check-runs/77977618893",
  "conclusion": "failure",
  "labels": ["ubuntu-latest"],
  "runner_group_name": "",
  "runner_name": "",
  "status": "completed",
  "steps": []
}
```

GitHub job log API returned HTTP 404 `BlobNotFound`, confirming no ordinary step log exists.

GitHub check-run annotations for check run `77977618893` returned the concrete failure message:

```json
[
  {
    "annotation_level": "failure",
    "path": ".github",
    "start_line": 1,
    "end_line": 1,
    "message": "The job was not started because recent account payments have failed or your spending limit needs to be increased. Please check the 'Billing & plans' section in your settings"
  }
]
```

This directly proves the failure happened before execution due to GitHub-hosted runner billing/spending-limit allocation for `ubuntu-latest`, not due to product logic or smoke assertions.

## Decision Under Analysis

Keep Live Smoke Fast as an operator fast check, but make it use the same stable self-hosted runner class as CD post-deploy where possible. It should not replace CD post-deploy smoke as canonical acceptance.

## Proposed Minimal Fix

1. Change `live-smoke-fast.yml` job runner from `ubuntu-latest` to `[self-hosted, Linux, X64, stable-ci]`.
2. Add a first real step that prints resolved `LIVE_API_URL`, `LIVE_FRONTEND_URL`, `LIVE_RAG_URL`, runner name, event name, and triggering workflow conclusion.
3. Rename env vars to match CD live-contract names where possible: `LIVE_API_URL`, `LIVE_FRONTEND_URL`, `LIVE_RAG_URL`.
4. Keep the same no-mock HTTP smoke script and preserve `JSON_RESULT_BEGIN` / `JSON_RESULT_END` output.
5. Verify by triggering `workflow_dispatch` and showing actual steps/logs plus `JSON_RESULT`.

## Constraints / DO_NOT_TOUCH

- Do not weaken smoke checks.
- Do not mock/fake/bypass deployed services.
- Do not call all live workflows green until Live Smoke Fast has real logs.
- Do not make Live Smoke Fast canonical over CD post-deploy-live-gate unless separately approved.
- Do not touch product code for this RCA unless logs later prove a product failure.

## Regression / Verification Commands

- `gh workflow run live-smoke-fast.yml --ref main`
- `gh run list --workflow "Live Smoke Fast" --limit 3`
- `gh run view <new_run_id> --json status,conclusion,jobs,url`
- `gh run view <new_run_id> --log` and confirm actual steps plus `JSON_RESULT_BEGIN` / `JSON_RESULT_END`.

## RCA Request

Confirm whether the root cause is sufficiently proven as runner/workflow allocation before execution, and whether moving to the stable self-hosted runner plus first-step URL logging is the smallest safe fix.
