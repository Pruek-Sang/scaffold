# RCA Packet — Live Smoke Fast workflow_dispatch run 26497158443

## Trigger

After commit/push `bd37652 fix(phase-23.7): tighten live acceptance gates`, Cipher dispatched `Live Smoke Fast` via workflow_dispatch to verify the new self-hosted runner path. The remote run failed.

## Current Branch / Commit / Dirty Tree

- Branch: `main`
- Head commit pushed: `bd37652ffa91b66a7ca966d44bea73d9ee18debb`
- Commit message: `fix(phase-23.7): tighten live acceptance gates`
- Dirty tree after commit still contains unrelated pre-existing local docs/scratch changes not staged in this commit.

## Run Evidence

- Run id: `26497158443`
- Workflow: `Live Smoke Fast`
- Event: `workflow_dispatch`
- Run URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26497158443`
- Job id: `78028086696`
- Job name: `Live smoke against Cloud Run`
- Runner labels: `["self-hosted", "Linux", "X64", "stable-ci"]`
- Runner name: `scaffold-do-sgp1-runner-2`
- Machine name from setup log: `Scaffold-runner`
- Conclusion: `failure`

## Step Evidence

Steps were no longer empty; the previous GitHub-hosted runner allocation issue is fixed.

Successful steps:
- `Set up job`
- `Diagnose runner and resolved URLs`
- `Checkout repository`

Diagnostic output:

```text
runner_name=scaffold-do-sgp1-runner-2
runner_os=Linux
event_name=workflow_dispatch
trigger_workflow=workflow_dispatch
trigger_conclusion=N/A
LIVE_API_URL=https://scaffold-gateway-rc5mtgajza-as.a.run.app
LIVE_FRONTEND_URL=https://scaffold-web-portal-rc5mtgajza-as.a.run.app
LIVE_RAG_URL=https://scaffold-rag-rc5mtgajza-as.a.run.app
pwsh_version=missing
```

Failing step:

```text
Run fast live smoke
./scratch/live_smoke_fast.ps1 `
  -ApiUrl "${env:LIVE_API_URL}" `
  -FrontendUrl "${env:LIVE_FRONTEND_URL}" `
  -RagUrl "${env:LIVE_RAG_URL}"
##[error]pwsh: command not found
```

No `JSON_RESULT_BEGIN` was emitted because the script never started.

## Suspect Files / Code Paths

- `.github/workflows/live-smoke-fast.yml`
  - Step `Run fast live smoke` uses `shell: pwsh`.
- `scratch/live_smoke_fast.ps1`
  - PowerShell implementation works locally on Windows but requires PowerShell Core on Linux self-hosted runner.

## Hypotheses

1. Root cause is runner toolchain mismatch: stable Linux runner does not have `pwsh`, and workflow invokes a PowerShell script.
2. Product smoke logic did not fail because `scratch/live_smoke_fast.ps1` never executed.
3. The previous GitHub-hosted runner allocation issue is fixed because job now starts on self-hosted runner and reaches real steps.

## Proposed Minimal Fix

Avoid adding a PowerShell dependency to stable CI runners. Implement a Python equivalent of the fast live smoke script and update `live-smoke-fast.yml` to run it with `python3`, which is already used throughout CD jobs. Preserve the same checks and `JSON_RESULT_BEGIN` / `JSON_RESULT_END` output:

- Gateway `/health` expects 200.
- Gateway `/health/ready` expects 200.
- Frontend `/` expects 200 and HTML without `ListBucketResult`.
- Frontend `/health` expects 200 and JSON.
- Frontend SPA fallback expects 200 and HTML.
- Direct RAG `/health` expects 403.
- Register/login/project/brief real API flow expects 200/201 and mapping + mode.
- Gateway RAG status/search expects 200/200 and hits field.

## Regression Tests

- Local: `py -3 scratch/live_smoke_fast.py --api-url <gateway> --frontend-url <frontend> --rag-url <rag>`.
- Remote: `gh workflow run live-smoke-fast.yml --ref main` after commit/push.
- Collect: `gh run view <new_run_id> --log`, confirm runner diagnostics and `JSON_RESULT_BEGIN` / `JSON_RESULT_END`.

## DO_NOT_TOUCH

- Do not weaken smoke checks.
- Do not mock/fake/bypass deployed services.
- Do not change product frontend/backend logic for this failure.
- Do not claim remote green until new workflow_dispatch run succeeds with logs and JSON_RESULT.

## RCA Request

Confirm whether root cause is sufficiently proven as missing `pwsh` on the self-hosted Linux runner and whether replacing the workflow step with a Python script preserving the same live checks is the smallest safe fix.
