# Phase 20 UAT — C1 Secrets & IAM Inventory

**GSD command:** `gsd-verify-work 20`
**Verification date:** 2026-05-18
**Overall verdict:** ✅ PASS — inventory accepted with documented operational limitations

---

## 1. Scope Verified

Phase 20 required a durable, names-only inventory of SCAFFOLD runtime secrets, environment variable names, IAM/service-account posture, Neon database access references, and local self-hosted runner credential residue. The verification target is documentation/evidence only; no runtime secret rotation, IAM mutation, service auth change, or runner cleanup was in scope.

Primary artifact verified:

- `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md`

Supporting evidence verified:

- `scratch/phase20_github_secrets_redacted.txt`
- `scratch/phase20_cloudrun_env_redacted.json`
- `scratch/phase20_iam_bindings.yaml`
- `scratch/phase20_neon_roles_redacted.txt`
- `scratch/phase20_runner_residue.txt`
- `.planning/phases/20-c1-secrets-iam-inventory-planned/20-01-SUMMARY.md`

---

## 2. Requirement Coverage

| Requirement | Result | Evidence |
|---|---:|---|
| SPEC-REQ-01 — Create durable inventory under `src/docs/` | ✅ PASS | `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` exists and is the canonical inventory |
| SPEC-REQ-02 — Document Cloud Run env var names and secret references for Gateway/RAG/Web Portal | ✅ PASS | Inventory includes `scaffold-gateway`, `scaffold-rag`, and `scaffold-web-portal` names/references only |
| SPEC-REQ-03 — Enumerate GitHub Actions secrets and variables by name only | ✅ PASS | Source-derived fallback captured names only after live `gh` list returned HTTP 404 |
| SPEC-REQ-04 — Document GCP IAM bindings and service accounts | ✅ PASS | Inventory and IAM evidence include Cloud Run runtime SA and deploy/service-account bindings by principal/role |
| SPEC-REQ-05 — Document Neon roles / connection-string locations without credential values | ✅ PASS_WITH_LIMITATION | Connection-string locations are documented; live role enumeration marked unable to verify because `psql` is unavailable |
| SPEC-REQ-06 — Document runner credential-residue locations | ✅ PASS | Runner evidence lists paths/sizes/dates only; no file contents read |
| SPEC-REQ-07 — No plaintext secret values or reversible sensitive strings | ✅ PASS | Reader audit and regex gate found no literal secret values in durable or scratch artifacts |
| SPEC-REQ-08 — Produce classified findings for downstream remediation | ✅ PASS | Inventory contains F-01..F-10 with severity, category, evidence, and target phase/remediation notes |

---

## 3. UAT Criteria Results

| UAT Criterion | Result | Notes |
|---|---:|---|
| All 3 Cloud Run services' environment variable names and secret references are documented without exposing secret values | ✅ PASS | Gateway/RAG/Web Portal covered; RAG lack of live secret refs is explicitly captured as a finding |
| GitHub Secrets and Variables are enumerated by name only | ✅ PASS | Live GitHub API was unavailable to current token; source-derived fallback is documented and redacted |
| IAM bindings and service accounts used by Cloud Run are documented | ✅ PASS | Includes default compute runtime SA and deploy/service accounts |
| Neon roles / connection-string locations are documented without credential values | ✅ PASS_WITH_LIMITATION | Connection locations documented; live role names blocked by missing `psql` |
| Findings explicitly flag over-permissioned service accounts, orphaned secrets, duplicated database URLs, and missing rotation owners | ✅ PASS | Covered by F-01..F-10 |

---

## 4. Verification Tests

| Test ID | Test | Result |
|---|---|---:|
| UAT-20-01 | Reader audit of SPEC, CONTEXT, PLAN, SUMMARY, inventory, and redacted evidence | ✅ PASS |
| UAT-20-02 | Requirement coverage check for SPEC-REQ-01..08 | ✅ PASS |
| UAT-20-03 | Secret-value safety inspection for durable inventory and Phase 20 scratch evidence | ✅ PASS |
| UAT-20-04 | Findings completeness check for over-permissioning, orphaned secrets, duplicated database URL references, missing rotation owner, unclear provenance, and runner residue | ✅ PASS |
| UAT-20-05 | File-placement policy check against AGENTS.md | ✅ PASS |

---

## 5. Accepted Limitations / Follow-Up

These are not Phase 20 blockers because the phase is inventory-only and the limitations are explicitly recorded in the inventory:

1. `gh secret list` / `gh variable list` returned HTTP 404 for the current token; GitHub inventory used source-derived fallback.
2. Neon live role enumeration could not run because `psql` is not installed in the execution environment.
3. The exact purpose/orphaned status of unreferenced Secret Manager secrets requires Phase 22 investigation before deletion or rotation.
4. The `scaffold-rag` public invoker exposure is intentionally deferred to Phase 21.
5. Runtime service-account narrowing and deploy-service-account consolidation are intentionally deferred to Phase 22.

---

## 6. Downstream Routing

| Finding group | Routed phase |
|---|---|
| Public `scaffold-rag` invocation / service-to-service auth gap | Phase 21 |
| Secret Manager migration, orphaned secrets, duplicated DB URL references, missing rotation owners | Phase 22 |
| Deploy/rollback hardening | Phase 23 |
| Exporter worker isolation | Phase 24 |

---

## 7. Final UAT Decision

✅ **Phase 20 is verified complete.**

The inventory meets the locked Phase 20 requirements and UAT criteria without exposing secret values. Remaining issues are correctly classified as downstream remediation work, not Phase 20 execution defects.
