VERDICT: ROOT_CAUSE_CONFIRMED

PROVEN_ROOT_CAUSE:
The workflow reached the self-hosted Linux runner, then failed before running the smoke script because the job invoked `pwsh` and the runner did not have PowerShell Core installed. The diagnostic output reports `pwsh_version=missing`, and the failing step terminates with `##[error]pwsh: command not found`; because no `JSON_RESULT_BEGIN` was emitted, the live smoke product checks never executed.

DISPROVEN_HYPOTHESES:
- Product smoke logic failed: disproven by the failing step error occurring at process launch and by absence of `JSON_RESULT_BEGIN`; `scratch/live_smoke_fast.ps1` never started.
- Previous GitHub-hosted runner allocation issue is still the blocker: disproven by job metadata showing runner labels `["self-hosted", "Linux", "X64", "stable-ci"]`, runner name `scaffold-do-sgp1-runner-2`, and successful setup/checkout steps.

EVIDENCE_USED:
- RCA packet run evidence: run id `26497158443`, job id `78028086696`, runner `scaffold-do-sgp1-runner-2`, conclusion `failure`.
- RCA packet diagnostic output: `pwsh_version=missing`.
- RCA packet failing step log: `##[error]pwsh: command not found`.
- RCA packet suspect path: `.github/workflows/live-smoke-fast.yml` step `Run fast live smoke` uses `shell: pwsh`.
- RCA packet suspect path: `scratch/live_smoke_fast.ps1` requires PowerShell Core on Linux.
- Repository file inspection was attempted but unavailable in this environment due shell/codegraph tool failures, so file contents beyond the packet were not independently re-read.

FAIL_PATH:
`workflow_dispatch` -> `.github/workflows/live-smoke-fast.yml` -> job `Live smoke against Cloud Run` on `scaffold-do-sgp1-runner-2` -> step `Run fast live smoke` -> `shell: pwsh` -> runner cannot resolve `pwsh` -> script process never starts -> no live smoke JSON/result emitted.

MINIMAL_FIX:
Replace the `pwsh` workflow step with a Python 3 live smoke script that preserves the same deployed-service checks and `JSON_RESULT_BEGIN` / `JSON_RESULT_END` contract; update only `.github/workflows/live-smoke-fast.yml` and the corresponding `scratch/live_smoke_fast.py` test utility. Do not change product frontend/backend logic for this incident.

REGRESSION_TESTS:
- `py -3 scratch/live_smoke_fast.py --api-url <gateway> --frontend-url <frontend> --rag-url <rag>`
- `python3 scratch/live_smoke_fast.py --api-url "$LIVE_API_URL" --frontend-url "$LIVE_FRONTEND_URL" --rag-url "$LIVE_RAG_URL"` on Linux runner-equivalent environment.
- `gh workflow run live-smoke-fast.yml --ref main`
- `gh run view <new_run_id> --log` and confirm self-hosted runner metadata plus `JSON_RESULT_BEGIN` / `JSON_RESULT_END`.

DO_NOT_TOUCH:
- Product frontend/backend/RAG service logic.
- Auth, deployed service behavior, or smoke check strength.
- Live acceptance assertions for gateway health, readiness, frontend HTML/health/fallback, direct RAG 403, API register/login/project/brief flow, and gateway RAG status/search.
- Secrets, environment values, or Cloud Run service configuration unless later evidence shows a separate failure after the script actually runs.

NEXT_COMMANDS:
- Read `.github/workflows/live-smoke-fast.yml` and confirm the failing step declares `shell: pwsh`.
- Read `scratch/live_smoke_fast.ps1` and map each check to the Python replacement one-for-one.
- Add `scratch/live_smoke_fast.py` preserving exit codes and JSON markers.
- Update `.github/workflows/live-smoke-fast.yml` to invoke `python3 scratch/live_smoke_fast.py ...`.
- Run `python3 scratch/live_smoke_fast.py --help` or equivalent argument validation locally.
- Dispatch `gh workflow run live-smoke-fast.yml --ref main`.
- Collect `gh run view <new_run_id> --log`.

CONFIDENCE:
HIGH
