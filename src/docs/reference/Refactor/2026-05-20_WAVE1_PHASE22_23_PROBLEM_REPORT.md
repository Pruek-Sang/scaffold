# 2026-05-20 Wave 1 / Phase 22-23 Problem Report

This report documents the current compatibility and evidence gaps between:

- Refactor Wave 1: auth/project/child-resource access guards
- Phase 22: Secret Manager and service-account runtime baseline
- Phase 23: canary deployment and rollback baseline

It is written for Cipher before any Phase 24 implementation.

## Required Reading Anchor

This report is not the full source of truth by itself. Before using this report
for any gate decision, Cipher must read:

`src/docs/reference/Refactor/2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md`

That file explains the required post-compaction read order, how Phase 22/23
relate to Refactor Waves 1-4, and why the compatibility gate is a guardrail
instead of permission to skip Refactor.

Cipher must re-read that anchor itself after every compaction/context reset. Do
not delegate that re-read to Gemini or a summary-only helper.

## Executive Verdict

Wave 1, Phase 22, and Phase 23 are architecturally compatible. They do not
fight each other:

- Wave 1 protects backend routes at application level.
- Phase 22 protects runtime secret access and service-account scope.
- Phase 23 protects deployment rollout and rollback behavior.

But the evidence is not clean enough to say "everything is production PASS":

- Phase 22 runtime is in good shape for Gateway and RAG.
- Phase 23 infrastructure exists and appears to be preventing unsafe promotion.
- Wave 1 code exists, but its CI/CD evidence is mixed.
- Latest Cloud Run ready revisions are not the same revisions receiving 100%
  traffic.

## Observed Repo State

Current relevant commits:

```text
2743fbe test(governance): add live acceptance packet fixtures
374ab6c docs(refactor): track refactor governance docs
0301a03 feat(data-contract): Wave 2 - runtime spec adapter, brief materialization, provenance tracking
d8124dc fix(lint): remove unused imports - uuid from design_runs, ProjectMember from project_access
e41a38e feat(auth): Wave 1 child-resource access guards (DesignRun + Export IDOR fix)
877f6d3 docs(gate): Compatibility Gate PASS - GPT + Opus both approve Phase 24
1989498 fix(deploy): Gateway --update-secrets + rollback hardening + compatibility gate v2
1b98e5f feat(deploy): Phase 23 canary deployment + rollback script + CD refactor (R1-R5)
916585e docs(phase-22): RAG secret access IaC script + rotation policy
e43410a feat(cd): RAG uses scaffold-rag-sa + Secret Manager refs (Phase 22 Wave 1+2)
```

## Wave 1 Status

Wave 1 added meaningful code:

- `src/backend/app/security/project_access.py`
- `require_project_access(...)`
- `require_design_run_access(...)`
- `require_export_access(...)`
- `src/backend/app/api/design_runs.py` uses design-run access dependency
- `src/backend/app/api/exports.py` uses design-run/export/project access dependencies
- `src/backend/tests/test_child_resource_access.py`

### Wave 1 Evidence Gap

GitHub Actions evidence is mixed:

- `e41a38e` CI Required run `26109313795`: failed.
- `d8124dc` CI Required run `26110681402`: success.
- `d8124dc` CD Deploy run `26111465536`: failed.

The CD failure was in `backend-test-gate`:

```text
ERROR tests/test_child_resource_access.py::TestDesignRunAccess::test_owner_can_get_design_run
Failed: ScopeMismatch: You tried to access the module scoped fixture test_engine
with a session scoped request object.
```

The same fixture scope error affected multiple child-resource tests.

### Required Wave 1 Closure

Cipher must not treat Wave 1 as fully PASS until it can show one of these:

1. Child-resource tests now pass in the current CI/CD path, with run URL.
2. The failing CD run was superseded by a later clean CD run, with run URL.
3. The remaining issue is marked BLOCKED/NEEDS_EVIDENCE with exact reason and
   no claim of PASS.

Do not fix this by deleting tests, reducing coverage, skipping tests, or
weakening IDOR assertions.

## Phase 22 Runtime Status

Cloud Run evidence shows Gateway and RAG use Secret Manager refs and dedicated
service accounts.

Gateway:

```text
serviceAccountName = scaffold-gateway-sa@gen-lang-client-0658701327.iam.gserviceaccount.com
DATABASE_URL = secretKeyRef scaffold-database-url:1
SECRET_KEY = secretKeyRef scaffold-secret-key:1
RAG_AUTH_MODE = google-id-token
```

RAG:

```text
serviceAccountName = scaffold-rag-sa@gen-lang-client-0658701327.iam.gserviceaccount.com
DATABASE_URL = secretKeyRef scaffold-database-url:1
SECRET_KEY = secretKeyRef scaffold-secret-key:1
```

Open Phase 22 items:

- CI still uses `GCP_SA_KEY` instead of Workload Identity Federation.
- Frontend still uses the default compute service account. This is less severe
  than Gateway/RAG if no secrets are mounted into frontend, but should be
  recorded as ops tech debt.

## Phase 23 Status

Phase 23 deploy/canary/rollback wiring exists:

- `src/deploy/infra/rollback.sh`
- `.github/workflows/ci-cd.yml` canary deploy steps
- `.github/workflows/ci-cd.yml` promote-to-100% step
- `.github/workflows/ci-cd.yml` rollback-on-failure step

The current Cloud Run state shows latest ready revisions are not necessarily
the same revisions receiving 100% traffic:

```text
Gateway latest ready: scaffold-gateway-00056-knj
Gateway 100% traffic: scaffold-gateway-00055-wgf

RAG latest ready: scaffold-rag-00036-22k
RAG 100% traffic: scaffold-rag-00035-cq6

Frontend latest ready: scaffold-web-portal-00014-nr5
Frontend 100% traffic: scaffold-web-portal-00013-8kn
```

This is not automatically bad. It likely means the canary/no-traffic revision
was created but not promoted, or rollback kept traffic on the previous stable
revision. However, Cipher must report this as evidence and must not say latest
`main` is live unless traffic confirms it.

## Compatibility Matrix

| Pair | Compatibility | Required care |
|---|---|---|
| Wave 1 + Phase 22 | Compatible | Auth guard uses normal backend runtime; preserve secret refs/service account. |
| Wave 1 + Phase 23 | Compatible | Canary can deploy guard code, but tests must pass before promotion. |
| Phase 22 + Phase 23 | Compatible | CD must keep `--update-secrets` and dedicated service accounts. |
| Wave 2 + Wave 1 | Compatible but gated | Wave 2 routes/data must keep Wave 1 access policy and isolation proof. |
| Wave 3 + Phase 23 | Compatible | Frontend canary protects UI deploy, but visual/live proof still required. |
| Wave 4 + all prior | Depends on prior gates | Semantic tests are meaningful only after data lineage and UI wiring are stable. |

## Required Next Order

Cipher should use this order:

1. Wave 1 evidence closure.
2. Wave 2 CI/type/data-lineage repair.
3. Wave 3 frontend refactor and no-silent-fallback fixes.
4. Wave 4 semantic and no-mock live acceptance proof.
5. Phase 24 only after the above is PASS or explicitly BLOCKED/NEEDS_EVIDENCE.

## Hard Rules For Cipher

- Do not claim Wave 1 PASS from code presence alone.
- Do not claim Phase 22/23 PASS from docs alone; record live Cloud Run state.
- Do not edit Phase 22/23 deploy files unless a failing test/log proves the
  deploy layer itself is broken.
- Do not weaken auth or child-resource tests.
- Do not skip required artifact tests.
- Do not use endpoint `200 OK` as acceptance.
- Do not use mocked Playwright tests as live proof.
- Do not say latest `main` is live unless Cloud Run traffic revision confirms it.

## What The Review Packet Must Say

Before Phase 24, `scratch/acceptance-runs/refactor-pre-phase24/REVIEW_PACKET.md`
must explicitly include:

- Wave 1: PASS/FAIL/BLOCKED/NEEDS_EVIDENCE
- Phase 22 runtime: PASS/FAIL/BLOCKED/NEEDS_EVIDENCE
- Phase 22 WIF/default-compute-SA ops debt: recorded or closed
- Phase 23 canary/rollback: PASS/FAIL/BLOCKED/NEEDS_EVIDENCE
- Cloud Run latest-ready vs traffic revision table
- Wave 2: PASS/FAIL/BLOCKED/NEEDS_EVIDENCE
- Wave 3: PASS/FAIL/BLOCKED/NEEDS_EVIDENCE
- Wave 4: PASS/FAIL/BLOCKED/NEEDS_EVIDENCE
- Ready for Phase 24: YES/NO
