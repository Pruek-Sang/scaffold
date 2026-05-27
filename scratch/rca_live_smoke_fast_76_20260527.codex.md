VERDICT: NEEDS_MORE_EVIDENCE

PROVEN_ROOT_CAUSE:
NOT_PROVEN

DISPROVEN_HYPOTHESES:
- Product logic or live HTTP smoke assertion failure: packet shows `steps: []`, so checkout and `./scratch/live_smoke_fast.ps1` did not execute.
- Canonical CD post-deploy smoke failure: packet evidence is for workflow `Live Smoke Fast`, run `26480879903`, job `Live smoke against Cloud Run`; it does not prove failure in `ci-cd.yml` post-deploy smoke.

EVIDENCE_USED:
- RCA packet: run `26480879903`, job `77977618893`, conclusion `failure`, started `2026-05-26T23:22:39Z`, completed `2026-05-26T23:22:41Z`, `steps: []`.
- RCA packet: `.github/workflows/live-smoke-fast.yml` described as `workflow_run` after `CD Deploy`, runner `ubuntu-latest`, steps checkout then `./scratch/live_smoke_fast.ps1`.
- RCA packet: log not found and runner name unavailable.

FAIL_PATH:
`CD Deploy` workflow_run event -> `.github/workflows/live-smoke-fast.yml` -> job `Live smoke against Cloud Run` -> job failed before checkout/script steps were recorded.

MINIMAL_FIX:
NONE until more evidence. A first diagnostic step that prints non-secret resolved URLs, runner metadata, event name, and triggering workflow conclusion is safe instrumentation, but changing from `ubuntu-latest` to `[self-hosted, Linux, X64, stable-ci]` is not yet proven as the smallest root-cause fix.

REGRESSION_TESTS:
- `gh workflow run live-smoke-fast.yml --ref main`
- `gh run view <new_run_id> --json status,conclusion,jobs,url`
- `gh run view <new_run_id> --log`
- Confirm job has non-empty steps, real runner metadata, and `JSON_RESULT_BEGIN` / `JSON_RESULT_END`.

DO_NOT_TOUCH:
- Product frontend/backend code.
- `scratch/live_smoke_fast.ps1` smoke assertions.
- Auth/account-isolation behavior.
- CD post-deploy smoke canonical gate.

NEXT_COMMANDS:
- `git show 592f72c642194c98ee22b76372eeb2021ac1cfad:.github/workflows/live-smoke-fast.yml`
- `git show 592f72c642194c98ee22b76372eeb2021ac1cfad:scratch/live_smoke_fast.ps1`
- `gh api repos/Pruek-Sang/scaffold/actions/jobs/77977618893 --jq '{status,conclusion,runner_name,runner_group_name,labels,steps,check_run_url}'`
- `gh api repos/Pruek-Sang/scaffold/actions/jobs/77977618893/logs --include`
- `gh api "$(gh api repos/Pruek-Sang/scaffold/actions/jobs/77977618893 --jq .check_run_url)" --jq '{output,annotations_url}'`
- `gh api "$(gh api repos/Pruek-Sang/scaffold/actions/jobs/77977618893 --jq .check_run_url)/annotations"`

CONFIDENCE:
MEDIUM
