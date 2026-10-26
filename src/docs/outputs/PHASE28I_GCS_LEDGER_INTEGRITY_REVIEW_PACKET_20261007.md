# Phase 28I GCS Ledger Integrity Review Packet

Date: 2026-10-07. Status: LOCAL PARTIAL; cloud/budget closure NEEDS_EVIDENCE.

## Acceptance Contract

Approved cost policy requires fail-closed byte/operation reservations when
billing is stale. Existing byte ledger could silently coerce negative, boolean,
fractional or string sizes; ignore wrong/missing aggregate totals; accept a
changed stored cap; or return an existing retry before validating the full
ledger. This patch closes demonstrated ledger integrity defects, not the full
early-run cost/billing gate.

## Changes And Review

`src/deploy/infra/gcs_evidence_fallback.py::reserve_budget` now requires positive
integer request/cap values, safe nonempty identity and canonical YYYY-MM before
object access. Existing ledger must be a compatible mapping with unchanged
integer cap, valid positive integer entries and exact aggregate sum within
cap. Full validation precedes idempotent retry acceptance. Corrupt state is
rejected without resetting or writing it. Existing generation-guarded CAS and
valid retry semantics remain; a competing write forces reread and a fresh cap
check. Stored schema/receipt contracts are unchanged.

Self-review only. No external reviewer PASS. No production ledger, bucket,
IAM, billing or limits changed. Working bytes are uncommitted/not deployed.

## Verification

Actual initial red control: 8 FAIL, 3 PASS across eleven ledger mutations;
`scratch/gcs-ledger-corruption-red-20261007.xml`. Failure includes silent
acceptance and non-mapping JSON AttributeError, not an invented assertion-only
claim. Fixed intermediate transport regression: 29 PASS.

Final existing transport + live consumer tests: 199 PASS, zero skips, 9.27s;
`scratch/gcs-ledger-final-regression-20261007.xml`. Final controls also cover
nine invalid request cases before any object access, corrupt retry acceptance
and a simulated CAS competitor reserving 60/100 bytes before this job tries
70: reread must reject and preserve the competitor's state. These are local
object-store/shell tests, not actual distributed cloud load or billing proof.
Pinned Ruff and scoped diff whitespace checks PASS.

## Exact Working Hashes

| Artifact | SHA-256 |
| --- | --- |
| gcs_evidence_fallback.py | 086e5844962917141c26d59759c2f6b7a5f5096e2383ae3d0c4a5f4c31630f32 |
| test_gcs_evidence_fallback.py | 28330105d1da8a64471025cccf29ea258a0353684d0e6ea4b0a359d859fcd560 |
| Initial red receipt | 18224d6a29fcae5a0a388e0c2f1c7a5e184d58a05f7e9f749eee937de111618f |
| Final combined receipt | 31e311c248d42617f1d9f9b844becc16c43b9cd9d752671659763c37b639ce81 |

## Remaining Gates

Early reservations before expensive jobs, measured operation/retry/egress
cost, real billing/staleness policy, WIF/ref/environment and manifest-last
cloud roundtrip remain OPEN. Static cost envelope/lifecycle is not a guaranteed
billing hard cap. Local corruption rejection must not be reported as live
budget acceptance. No paid service, network upload or Actions storage used
in this turn; only local tests and small XML receipts.

All original CAD reference/source/scale/readability/native/human and full
Brief -> Spec -> calculation -> files -> Canvas/live isolation requirements
remain OPEN. Full goal is not complete and must not be narrowed to ledger work.
