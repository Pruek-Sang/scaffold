# SCAFFOLD CI/CD Remediation Plan — Phase 7→8W3 Backend/Database Gate

> Generated: 2026-05-05 | Source: Gemini Reader Audit + GSD Research + GPT CLI Analysis
> Principle: ZERO mocks, ZERO fakes, ZERO bypasses. Real PostgreSQL, real migrations, real tests.

---

## 1. Current State (What's Broken)

```
ci-cd.yml: test-gate (1 monolithic job)
├── ruff          ✅ PASS
├── mypy          ✅ PASS (64→0)
├── eslint        ❌ FAIL — no frontend code
├── tsc           ❌ FAIL
├── prettier      ❌ FAIL
├── alembic       ⏸️  NEVER RUNS
├── pytest        ⏸️  NEVER RUNS
├── docker build  ⏸️  NEVER RUNS
└── deploy        ⏸️  PLACEHOLDER
```

---

## 2. Target State

```
ci-cd.yml:
├── backend-test-gate (JOB 1 — ACTIVE)
│   ├── ruff             ✅ must pass
│   ├── mypy             ✅ must pass
│   ├── alembic upgrade  ✅ must pass
│   ├── seed roles       ✅ must pass (admin.roles)
│   ├── seed catalog     ✅ must pass (bim.catalog_entries)
│   ├── pytest           ✅ must pass
│   ├── backend docker   ✅ must pass
│   └── trivy (exit:1)   ✅ must pass
│
├── frontend-test-gate (JOB 2 — DISABLED)
│   └── echo "SKIPPED: frontend not implemented (Phase 10+)"
│
├── build-push (JOB 3)
│   ├── backend image    ✅ build + push + trivy:1
│   └── frontend image   ⏭️  skip (no frontend)
│
└── deploy (JOB 4 — PLACEHOLDER)
    └── echo "DEPLOY: manual gcloud run deploy"

ci-required.yml (PR gate — fix 2 things):
├── Trivy exit-code: 0 → 1 (for HIGH/CRITICAL)
└── build-verify: frontend build → skip if no src/frontend/src/*
```

---

## 3. Exact Changes

### 3.1 ci-cd.yml — Replace `test-gate` job

```yaml
  # =========================================================================
  # Job 2a: Backend Test Gate (Phase 7-8 active)
  # =========================================================================
  backend-test-gate:
    needs: setup
    runs-on: ubuntu-latest
    timeout-minutes: 20
    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_USER: ${{ env.CI_DB_USER }}
          POSTGRES_PASSWORD: ${{ env.CI_DB_PASSWORD }}
          POSTGRES_DB: ${{ env.CI_DB_NAME }}
        ports:
          - 5432:5432
        options: >-
          --health-cmd pg_isready
          --health-interval 5s
          --health-timeout 5s
          --health-retries 10
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Setup Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: "pip"
          cache-dependency-path: src/backend/requirements.txt

      - name: Install backend dependencies
        run: pip install --no-cache-dir -r src/backend/requirements.txt

      - name: Backend lint (ruff)
        run: ruff check src/backend/app/ --output-format=github

      - name: Backend type check (mypy)
        run: mypy src/backend/app/ --ignore-missing-imports

      - name: Run Alembic migrations (test DB)
        run: |
          cd ${{ github.workspace }}/src/database/migrations
          alembic -x "sqlalchemy.url=postgresql+psycopg2://${{ env.CI_DB_USER }}:${{ env.CI_DB_PASSWORD }}@${{ env.CI_DB_HOST }}:${{ env.CI_DB_PORT }}/${{ env.CI_DB_NAME }}" upgrade head
        env:
          DATABASE_URL: postgresql+asyncpg://${{ env.CI_DB_USER }}:${{ env.CI_DB_PASSWORD }}@${{ env.CI_DB_HOST }}:${{ env.CI_DB_PORT }}/${{ env.CI_DB_NAME }}

      - name: Seed reference data (roles + catalog)
        run: |
          python src/database/seeds/seed_roles.py
          python src/database/seeds/seed_catalog_price_v2.py
        env:
          DATABASE_URL: postgresql+asyncpg://${{ env.CI_DB_USER }}:${{ env.CI_DB_PASSWORD }}@${{ env.CI_DB_HOST }}:${{ env.CI_DB_PORT }}/${{ env.CI_DB_NAME }}

      - name: Run backend tests
        working-directory: src/backend
        run: pytest tests/ -v --cov=app --cov-report=xml --cov-report=term
        env:
          DATABASE_URL: postgresql+asyncpg://${{ env.CI_DB_USER }}:${{ env.CI_DB_PASSWORD }}@${{ env.CI_DB_HOST }}:${{ env.CI_DB_PORT }}/${{ env.CI_DB_NAME }}
          ENVIRONMENT: test

      - name: Upload backend coverage
        uses: codecov/codecov-action@v4
        with:
          token: ${{ secrets.CODECOV_TOKEN }}
          file: src/backend/coverage.xml
          flags: backend,cd-gate
          fail_ci_if_error: false

      - name: Backend test gate passed
        run: echo "All backend tests passed for ${{ needs.setup.outputs.environment }} deploy."

  # =========================================================================
  # Job 2b: Frontend Test Gate (DISABLED — Phase 10+)
  # =========================================================================
  frontend-test-gate:
    needs: setup
    runs-on: ubuntu-latest
    timeout-minutes: 1
    steps:
      - name: Frontend gate (placeholder)
        run: echo "SKIPPED: Frontend not implemented yet (Phase 10+). No-op gate passes."
```

### 3.2 ci-cd.yml — Fix `build-push` frontend

In the `build-push` job, add `continue-on-error: true` ONLY for frontend build step, OR use a conditional:
```yaml
      - name: Build and push frontend image (skip — Phase 10+)
        run: echo "SKIPPED: no frontend Dockerfile targets implemented yet"
```

### 3.3 ci-required.yml — Fix Trivy

Line 350 + 359: change `exit-code: "0"` → `exit-code: "1"`

### 3.4 ci-required.yml — Fix build-verify frontend

Add conditional: skip frontend Docker build if `src/frontend/src/` is empty.

---

## 4. What is NOT Mocked (verification)

| Concern | Status | Evidence |
|---------|:---:|---------|
| Real PostgreSQL | ✅ | `postgres:16-alpine` service container |
| Real migrations | ✅ | `alembic upgrade head` on ephemeral PG |
| Real seed data | ✅ | `seed_roles.py` + `seed_catalog_price_v2.py` using `DATABASE_URL` |
| Real tests | ✅ | pytest with ASGITransport → FastAPI app → real DB queries |
| Real Docker build | ✅ | `docker build` with production target |
| Real vulnerability scan | ✅ | Trivy with `exit-code:1` on HIGH/CRITICAL |
| No mock DB | ✅ | No sqlite://, no :memory:, no fake adapters |
| No bypass | ✅ | No `|| true`, no `continue-on-error` on critical steps |

---

## 5. Additions from Claude CLI Review

Three items Claude caught that were missing from the initial plan:

| # | Addition | Priority | Where |
|---|----------|:---:|--------|
| 1 | **Branch protection update** — after splitting `test-gate` → `backend-test-gate` + `frontend-test-gate`, GitHub branch protection rules must be updated to reference the new job names. Old rule `test-gate` will hang forever. | 🔴 | GitHub Settings → Branches → main → Required status checks |
| 2 | **SBOM artifact** — add `anchore/sbom-action` to generate software bill of materials for supply-chain auditability. | 🟡 | `build-push` job |
| 3 | **Coverage threshold** — add `--cov-fail-under=60` to pytest to establish a minimum coverage baseline. Start low, increase over time. | 🟡 | `backend-test-gate` pytest step |

---

## 6. What is Deferred (not ignored, just waiting)

| Item | Phase | Reason |
|------|:---:|--------|
| Frontend lint/test/build | 10+ | no frontend code exists |
| RAG/AI tests | 12+ | no RAG implementation |
| Deploy to Cloud Run (automated) | 8W5 | currently manual gcloud deploy |
| Codecov fail_ci_if_error:true | 8W5 | needs coverage baseline first |
| Phase 8B Model Runtime tests | 8B | not implemented yet |

---

## 7. Rollback Plan (if CI breaks)

```bash
git revert <commit>  # single commit = single revert
# OR
gh run rerun <run-id>  # re-run previous green run
```

No schema changes, no DB migrations — 100% CI YAML changes only.

---

## 8. Success Criteria

- [ ] `backend-test-gate` job shows GREEN on push to main
- [ ] Backend lint (ruff) = 0 errors
- [ ] Backend mypy = 0 errors
- [ ] Alembic migrations = upgrade head succeeds
- [ ] Seed roles = 3 roles inserted
- [ ] Seed catalog = 4,462 items inserted
- [ ] Pytest = all tests pass (or skip with clear reason)
- [ ] Backend Docker build = succeeds
- [ ] Trivy = blocks on HIGH/CRITICAL CVEs
- [ ] Frontend gate = SKIPPED (no-op, not FAIL)
