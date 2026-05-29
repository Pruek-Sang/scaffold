# RCA Packet — WSL ghost runner / golden-test-gate hang

## Incident

- Date: 2026-05-24
- Workflow: `CD Deploy`
- Run ID: `26365262994`
- Job: `golden-test-gate`
- Failing / stuck step: `Run golden full tests (170 tests — pre-deploy gate)`
- Command shown in GitHub Actions UI:
  - `pytest tests/golden/ -v -m "golden_fast or golden_full" --tb=short`
- Symptom: UI showed pytest session header and then no progress for ~14 minutes; job/run later cancelled.

## Repository State

- Workdir: `D:\Linux_Work\SCAFFOLD`
- Branch: `main`
- HEAD / origin/main at evidence time: `64a86a25932c978e432e8f5b235ebf8469c46f75`
- Recent commits:
  - `64a86a2 fix(cd): pin deploy pipeline to stable runner`
  - `cc36af0 fix(cd): run live e2e in playwright container`
  - `778e090 fix(cd): route live e2e off wsl runner`
  - `7374dd5 docs(context): add agent graph tooling`
  - `078d34f fix(post-test): use extracted headers from shared_pipeline not bare post_headers`
- Dirty tree has unrelated files and must not be staged/touched for this RCA:
  - `bridge/latest-handoff.json`
  - `scratch/context_graph/generate_scaffold_docs_graph.py`
  - `scratch/invoke_codex_rca.ps1`
  - `src/docs/50_LLM_WIKI/AGENT_GRAPH_TOOLING.md`
  - generated graph files under `src/docs/50_LLM_WIKI/generated/`
  - `src/docs/PHASE_23_5_TRADEOFF_REPORT.md`
  - `src/docs/README.md`
  - `src/docs/reference/Refactor/files.zip`
  - untracked live/semantic tests and scratch files

## Context Routing Evidence

- Selected route from `src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md`: `CI/CD runner / deploy failure`
- Must-read docs used:
  - `src/docs/BIM native Series/SCAFFOLD_OBSERVABILITY_SPEC.md`
  - `src/docs/BIM native Series/07_FAILURE_MODES.md`
  - `.github/workflows/`
- Graph query used:
  - `powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "WSL self hosted GitHub Actions runner golden-test-gate pytest hang ghost runner CI/CD runner deploy failure" --budget 1200`
- Graph returned:
  - `Failure Modes / Recovery`
  - `DEPLOY_NOTES.md — One-Time Setup & Operational Runbook`
  - related topics: frontend/canvas/UX, brief/NLP/RAG, security/governance, storage/artifact/package

## Workflow / Code Evidence

Relevant file: `.github/workflows/ci-cd.yml`

```yaml
golden-test-gate:
  needs: setup
  runs-on: [self-hosted, Linux, X64, scaffold-ci]
  timeout-minutes: 10
  steps:
    - name: Checkout repository
      uses: actions/checkout@v4
    - name: Setup Python 3.12
      uses: actions/setup-python@v5
      with:
        python-version: "3.12"
    - name: Install backend dependencies
      run: pip install --no-cache-dir -r src/backend/requirements.txt
    - name: Run golden full tests (170 tests — pre-deploy gate)
      working-directory: ${{ github.workspace }}
      run: pytest tests/golden/ -v -m "golden_fast or golden_full" --tb=short
      env:
        ENVIRONMENT: test
        PYTHONPATH: ${{ github.workspace }}/src/backend:${{ github.workspace }}
```

The current workflow selector is generic `scaffold-ci`; at the incident run, the job was assigned to the WSL runner.

## GitHub Actions Evidence

Command:

```powershell
gh run view 26365262994 --json jobs,conclusion,status,createdAt,updatedAt,url,headSha --jq '{...}'
```

Facts from run JSON:

- Run `26365262994`:
  - `status=completed`
  - `conclusion=cancelled`
  - `headSha=cc36af0dba05cc52dbdcf0a396c69e63984cfa83`
  - created `2026-05-24T15:29:03Z`, updated `2026-05-24T15:47:02Z`
- Job `golden-test-gate`:
  - started `2026-05-24T15:31:53Z`
  - completed `2026-05-24T15:46:54Z`
  - conclusion `cancelled`
  - step `Run golden full tests (170 tests — pre-deploy gate)` started `2026-05-24T15:32:02Z`
  - that step remained `status=in_progress` with no completion timestamp in the API payload
- Job log shows runner:
  - `Runner name: 'scaffold-wsl2-runner'`
  - `Machine name: 'DESKTOP-IIF400D'`

User screenshot shows pytest reached:

```text
Run pytest tests/golden/ -v -m "golden_fast or golden_full" --tb=short
============================= test session starts ==============================
platform linux -- Python 3.12.13, pytest-8.4.2, pluggy-1.6.0 -- /home/elcomemaster/actions-runner/_work/_tool/Python/3.12.13/x64/bin/python
cachedir: .pytest_cache
rootdir: /home/elcomemaster/actions-runner/_work/scaffold/scaffold
configfile: pyproject.toml
plugins: cov-7.1.0, anyio-4.13.0, asyncio-1.3.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
```

No `collected ... items` line is visible in screenshot, so the visible symptom is a hang during/just before collection or output flush, not a normal test assertion failure.

## Runner API Evidence

Command:

```powershell
gh api repos/Pruek-Sang/scaffold/actions/runners --paginate --jq '.runners[] | {id,name,status,busy,labels:[.labels[].name]}'
```

Output:

```json
{"busy":false,"id":23,"labels":["self-hosted","Linux","X64","scaffold-ci","docker"],"name":"scaffold-do-sgp1-runner","status":"online"}
{"busy":true,"id":21,"labels":["self-hosted","Linux","X64","docker","playwright"],"name":"scaffold-wsl2-runner","status":"offline"}
```

Interpretation:

- Stable DigitalOcean runner is online and idle.
- WSL runner is `offline` while GitHub still marks it `busy`.
- WSL runner currently does not advertise `scaffold-ci`, but the incident job had already been scheduled on WSL under earlier runner/workflow state.

## Local WSL Evidence

Command:

```powershell
wsl.exe -d Ubuntu -- bash -lc "echo 'runner processes:'; ps -eo pid,ppid,stat,etime,cmd | grep -E 'Runner\.(Listener|Worker)|actions-runner|pytest|python|node|docker' | grep -v grep || true; ..."
```

Output excerpt:

```text
runner processes:
    165       1 Ss         00:04 /bin/bash /home/elcomemaster/actions-runner/runsvc.sh
    215     165 Sl         00:04 ./externals/node20/bin/node ./bin/RunnerService.js
    294     215 Sl         00:04 /home/elcomemaster/actions-runner/bin/Runner.Listener run --startuptype service
    300       1 Ssl        00:04 /usr/bin/dockerd -H fd:// --containerd=/run/containerd/containerd.sock
systemd services:
  actions.runner.Pruek-Sang-scaffold.scaffold-wsl2-runner.service loaded active running GitHub Actions Runner (Pruek-Sang-scaffold.scaffold-wsl2-runner)
```

Follow-up process check:

```text
168 /bin/bash /home/elcomemaster/actions-runner/runsvc.sh
294 /home/elcomemaster/actions-runner/bin/Runner.Listener run --startuptype service
```

No `Runner.Worker` and no `pytest` process are currently running in WSL.

## Reproduction / Local Probe

Command:

```powershell
wsl.exe -d Ubuntu -- bash -lc "cd /mnt/d/Linux_Work/SCAFFOLD && python3 --version && timeout 90s python3 -m pytest tests/golden/ -v -m 'golden_fast or golden_full' --tb=short --maxfail=1"
```

Output:

```text
Python 3.12.3
/usr/bin/python3: No module named pytest
```

This does not reproduce the Actions venv exactly. Actions used setup-python toolcache Python 3.12.13 with installed requirements. Local WSL base Python lacks pytest.

## Hypotheses

1. Primary: WSL runner became disconnected/offline while GitHub still retained the job as busy, producing a ghost-runner state. Evidence: GitHub API shows `scaffold-wsl2-runner` `offline` + `busy=true`, while local WSL has only `Runner.Listener`, no `Runner.Worker`, no pytest.
2. Secondary: The pytest command hung during collection/import on the WSL runner. Evidence: visible log reached pytest header but not `collected ...`; however current local process evidence cannot prove the original test process state because the job is already cancelled.
3. Disfavored: A normal test assertion failure. Evidence: there is no FAIL stack trace, no collected tests line, and GitHub step remained in-progress until cancellation.
4. Disfavored: Missing dependencies in the Actions job. Evidence: Actions installed backend requirements and launched pytest successfully; local base WSL missing pytest is not equivalent to the Actions toolcache environment.

## Proposed Minimal Fix Candidates

Do not implement before Codex RCA verdict.

1. Ensure `golden-test-gate` and other CD pre-deploy gates cannot run on WSL by requiring a stable-runner-specific label or by ensuring WSL never carries `scaffold-ci`.
2. Keep WSL runner only for explicit `playwright` work, or remove/disable WSL from GitHub Actions if it cannot stay awake reliably.
3. Add a runner diagnostic preflight step to CD jobs: print `RUNNER_NAME`, `RUNNER_OS`, `RUNNER_ARCH`, `github.run_id`, `head_sha`, disk/memory, and fail fast if WSL is selected for non-playwright CD gates.
4. Add `pytest-timeout` or a wrapper timeout for golden tests to get a Python stack dump instead of a silent hang, without weakening the assertions.
5. Repair WSL runner ghost state operationally: restart runner service/WSL, and if GitHub still shows offline+busy, remove/re-register the WSL runner.

## Regression / Verification Commands

- `gh api repos/Pruek-Sang/scaffold/actions/runners --paginate --jq '.runners[] | {name,status,busy,labels:[.labels[].name]}'`
- `gh run list --workflow "CI Required" --limit 5 --json databaseId,status,conclusion,headSha,url`
- `gh run list --workflow "CD Deploy" --limit 5 --json databaseId,status,conclusion,headSha,url`
- On next CD run, verify `golden-test-gate` runner name is `scaffold-do-sgp1-runner` or another stable non-WSL runner.
- Verify `golden-test-gate` completes or fails with a bounded timeout and useful logs; no silent in-progress pytest step.

## DO_NOT_TOUCH

- Do not weaken `tests/golden/` assertions.
- Do not mark golden tests skipped to make CD green.
- Do not fake artifact acceptance or replace real parser/file-open evidence.
- Do not stage unrelated dirty files listed above.
- Do not change live DB, Cloud Run services, or secrets for this runner RCA.
