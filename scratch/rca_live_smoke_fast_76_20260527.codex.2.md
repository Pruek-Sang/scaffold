VERDICT: ROOT_CAUSE_CONFIRMED

PROVEN_ROOT_CAUSE:
Live Smoke Fast run `26480879903` failed before any job step executed because GitHub refused to start the `ubuntu-latest` GitHub-hosted job due to account billing/spending-limit state. The check-run annotation explicitly says the job was not started because recent account payments failed or the spending limit needs to be increased; `steps=[]`, empty `runner_name`, and missing ordinary logs are consistent with pre-execution runner allocation failure, not product smoke logic.

DISPROVEN_HYPOTHESES:
- Product/API smoke assertion failure: disproven by `steps=[]`, no checkout/script execution, no runner assignment, and no ordinary step log.
- Cloud Run/live service regression as the immediate cause: disproven for this run because no HTTP smoke script step executed.
- PowerShell smoke script failure: disproven because `./scratch/live_smoke_fast.ps1` was never reached.
- CD post-deploy canonical smoke failure equivalence: not proven by this packet; the failing workflow uses `ubuntu-latest`, while the CD post-deploy smoke path uses `[self-hosted, Linux, X64, stable-ci]`.

EVIDENCE_USED:
- RCA packet: GitHub run metadata for run `26480879903`, job `77977618893`, conclusion `failure`, duration `2026-05-26T23:22:39Z` to `2026-05-26T23:22:41Z`, `steps=[]`.
- RCA packet: GitHub job API for job `77977618893`, `labels=["ubuntu-latest"]`, empty `runner_group_name`, empty `runner_name`, `steps=[]`.
- RCA packet: GitHub job log API returned HTTP 404 `BlobNotFound`.
- RCA packet: GitHub check-run annotation message: job was not started because recent account payments failed or spending limit needs to be increased.
- RCA packet: `.github/workflows/live-smoke-fast.yml` comparison showing Live Smoke Fast uses `ubuntu-latest`.
- RCA packet: `.github/workflows/ci-cd.yml` comparison showing CD post-deploy smoke uses `[self-hosted, Linux, X64, stable-ci]`.

FAIL_PATH:
`workflow_run` after `CD Deploy` -> `.github/workflows/live-smoke-fast.yml` -> job `Live smoke against Cloud Run` -> `runs-on: ubuntu-latest` -> GitHub-hosted runner allocation blocked by account billing/spending-limit -> job failed before checkout or `./scratch/live_smoke_fast.ps1`.

MINIMAL_FIX:
Change Live Smoke Fast off GitHub-hosted `ubuntu-latest` and onto the existing stable self-hosted runner class `[self-hosted, Linux, X64, stable-ci]`. Add a first diagnostic step that prints non-secret resolved live URLs, runner identity, event name, and triggering workflow conclusion. This preserves real live HTTP proof and fixes the proven allocation layer without touching product code or weakening smoke checks.

REGRESSION_TESTS:
- `gh workflow run live-smoke-fast.yml --ref main`
- `gh run list --workflow "Live Smoke Fast" --limit 3`
- `gh run view <new_run_id> --json status,conclusion,jobs,url`
- `gh run view <new_run_id> --log`
- Confirm the new run has real steps, non-empty runner metadata, diagnostic URL logging, and `JSON_RESULT_BEGIN` / `JSON_RESULT_END`.

DO_NOT_TOUCH:
- Product frontend/backend/API logic.
- Cloud Run services.
- Smoke assertions or live HTTP checks.
- Auth/account-isolation behavior.
- CD post-deploy canonical acceptance gating.
- Secrets, tokens, or raw credential values.

NEXT_COMMANDS:
- Inspect current workflow before editing: `Get-Content .github\workflows\live-smoke-fast.yml`
- Inspect smoke script contract: `Get-Content scratch\live_smoke_fast.ps1`
- After workflow change: `gh workflow run live-smoke-fast.yml --ref main`
- Then collect proof: `gh run view <new_run_id> --json status,conclusion,jobs,url`
- Then collect logs: `gh run view <new_run_id> --log`

CONFIDENCE:
HIGH
