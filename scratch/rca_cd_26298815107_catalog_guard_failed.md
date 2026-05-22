# RCA Packet — CD Deploy 26298815107 post-deploy-catalog-guard failure

## Status flags

- PERSONA_LOCK=ON
- RCA_GATE=ON
- CODEX_RCA_REQUIRED=YES
- GEMINI_ALLOWED=NO

## Incident summary

- Workflow: `CD Deploy`
- Run ID: `26298815107`
- Run URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26298815107`
- Head SHA: `00ab468a93fdaa4bac293812c9e1ebe10f7c41ff`
- Branch: `main`
- Failed job: `post-deploy-catalog-guard`
- Failed job database ID: `77420882421`
- Deploy job result: `success`
- post-deploy-smoke: `success`
- post-deploy-live-file-open: `success`
- post-deploy-catalog-guard: `failure`
- post-deploy-live-e2e: still in progress when this packet was created
- Acceptance verdict: NOT PASS; live gate cannot pass while catalog guard failed.

## Current repo state

- Branch: `main`
- HEAD: `00ab468a93fdaa4bac293812c9e1ebe10f7c41ff`
- Dirty tree summary at evidence collection time:
  - Modified unrelated/local: `bridge/latest-handoff.json`, `src/docs/PHASE_23_5_TRADEOFF_REPORT.md`
  - Many unrelated untracked docs/scratch/reference files remain present.
  - This RCA packet is new in `scratch/`.
- Do not stage unrelated files.

## Failure evidence

Command used to fetch logs before full run completed:

```powershell
gh api repos/Pruek-Sang/scaffold/actions/jobs/77420882421/logs
```

Key log snippet:

```text
2026-05-22T16:32:07.8409006Z ##[group]Run py -3 -m pytest src/backend/tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
2026-05-22T16:32:07.8410473Z py -3 -m pytest src/backend/tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
2026-05-22T16:32:07.8434503Z shell: /usr/bin/bash -e {0}
...
2026-05-22T16:32:07.8531945Z /home/actions/actions-runner/_work/_temp/3356b76e-1d30-453a-a934-389351e6517f.sh: line 1: py: command not found
2026-05-22T16:32:07.8575355Z ##[error]Process completed with exit code 127.
```

The catalog guard tests did not execute. This is not a product assertion failure and must not be fixed by weakening or skipping tests.

## Relevant workflow code

`.github/workflows/ci-cd.yml` around post-deploy-catalog-guard:

```yaml
post-deploy-catalog-guard:
  needs: deploy
  runs-on: self-hosted
  timeout-minutes: 15
  steps:
    - uses: actions/checkout@v4
    - name: Setup Python 3.12
      uses: actions/setup-python@v5
      with:
        python-version: "3.12"
    - name: Install backend deps
      run: pip install -r src/backend/requirements.txt pytest
    - name: Run v1.1 catalog guard tests
      run: py -3 -m pytest src/backend/tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
```

The job runs on Linux self-hosted runner (`shell: /usr/bin/bash -e`). `py -3` is a Windows Python launcher command and is not available on this runner.

Repo grep evidence:

```text
.github/workflows/ci-cd.yml:1268: run: py -3 -m pytest src/backend/tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
```

## Hypotheses

1. **Primary hypothesis:** The post-deploy catalog guard workflow uses the Windows-specific `py -3` launcher on a Linux self-hosted runner. The shell cannot find `py`, so the job exits 127 before running tests.
2. Catalog guard assertion/product failure. Evidence against: pytest never starts; failure occurs at shell command lookup.
3. Missing backend dependencies. Evidence against: dependency install step completed and failure occurs at `py` command lookup.
4. Database setup failure. Evidence against: no DB connection attempted; pytest did not start.

## Proposed minimal fix

Change only the workflow command from Windows launcher to the Python interpreter provided by `actions/setup-python` on Linux:

```yaml
run: python -m pytest src/backend/tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
```

or `python3 -m pytest`. Prefer `python -m pytest` because `actions/setup-python` adds the configured Python to PATH and this is consistent cross-platform.

This raises the pipeline to execute the strict test; it does not weaken the test.

## Regression tests / validation

- YAML parse for `.github/workflows/ci-cd.yml`.
- Grep workflow to ensure no `py -3` remains in Linux GitHub Actions jobs.
- Rerun CI/CD and verify `post-deploy-catalog-guard` actually executes pytest.
- If pytest then fails assertions, perform a new RCA/product fix; do not weaken tests.

## DO_NOT_TOUCH boundaries

- Do not skip, xfail, soften, or remove `test_v1_1_catalog_guard.py`.
- Do not change catalog guard semantics or expected DoD coverage.
- Do not touch product code for this RCA unless a later actual test assertion failure proves a product gap.
- Do not change secrets, DB URLs, IAM/service accounts, deploy gates, or live acceptance gate semantics.
- Do not stage unrelated dirty/untracked files.
