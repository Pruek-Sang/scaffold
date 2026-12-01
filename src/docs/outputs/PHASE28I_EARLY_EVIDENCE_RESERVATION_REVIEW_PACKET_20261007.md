# Phase 28I Early Evidence Reservation Review Packet

Date: 2026-10-07. Status: LOCAL IMPLEMENTED; cloud/cost closure NEEDS_EVIDENCE.

## Acceptance Contract

Approved plan requires stopping expensive acceptance work before consuming
resources when the evidence budget cannot be reserved. Previous size checks
and monthly reservations happened after the tests. This patch moves byte
reservations before file-open/native/E2E/visual work without double counting
the eventual archive. It does not implement a real billing hard cap.

## Changes And Review

Existing reserve_budget supports pending ceiling and settlement phases using
the same generation-guarded ledger. Pending amounts count against total cap,
including concurrent jobs. Upload requires a real preflight ceiling, settles
to measured archive bytes, and commits exact size. Retry must match committed
size; it cannot reduce it again. Missing/oversized reservations fail before
writing evidence payload. Invalid ledger checks remain. Historical committed
entries without preflight fields remain readable for existing downloads.

New `.github/actions/reserve-evidence-budget/action.yml` validates enabled/WIF
configuration, uses authenticated existing helper CLI `reserve`, and runs
before expensive dependencies/tools. Four job ceilings retain the approved
20/50/70/60 MiB allocation. Uploader requires both early budget outcome and
post-test size outcome, then calls upload with --require-preflight. No Actions
storage fallback. Existing file-open Python 3.12 remains unchanged; preflight
uses that version for that job, 3.11 elsewhere.

Pending reservations from failed/cancelled jobs remain charged conservatively;
there is no automatic release or deletion of mandatory proof. Settlement is
not release of incurred operations/runner spend. No ledger/bucket/IAM/billing
settings changed. Self-review only; no external reviewer PASS.

## Verification

Final transport + live consumer regression: 204 PASS, zero skips, 8.37s;
`scratch/gcs-early-reservation-final-all-20261007.xml`. Existing tests verify
four early step positions and same producer reservation IDs/caps, real CLI
pending reservation, settlement/retry without double charge, concurrent-job
capacity blocking, missing preflight before payload upload, and actual routing
shell rejection for failed/skipped/cancelled early budget. Ruff and scoped
diff whitespace checks PASS. These are local tests, not cloud concurrency or
actual WIF token-exchange evidence.

Read-only actual WIF provider inspection: ACTIVE; GitHub issuer, fixed repo ID
and owner ID; ref refs/heads/main, workflow
Pruek-Sang/scaffold/.github/workflows/ci-cd.yml@refs/heads/main and production
environment required. No widening of trust for an easier test workflow.
Two initial CLI queries failed (PowerShell argument interpolation and project
number versus project ID); corrected read-only query resolves project ID and
returns provider condition. No dispatch/push/deploy/token exchange claimed.

## Exact Working Hashes

| Artifact | SHA-256 |
| --- | --- |
| ci-cd.yml | fb5e01472af3d3e5f5f4a9d9b127988bb5d30f9218c725ee9035f8d85642fa76 |
| reserve-evidence-budget/action.yml | 1bf7ebd2f8544e1d7b4f0b4f7fd056880c82f6c9d4938968caa9300c4e473c3b |
| upload-evidence-fallback/action.yml | 9d2443ab457b763ac6a4f0f1aeff094570cef51c16eec8f587c87326fb55002e |
| gcs_evidence_fallback.py | e84c9672660cefbd21541ef54a1123257f03e280bb8f2ac92b8a3d00831fe0c8 |
| test_gcs_evidence_fallback.py | 5c7c1e8606c9ac5ef08381e36e31a93742d21c202d2e3395e4a6700986131aa3 |
| Final test receipt | 6d0c56fbe0094699b5c3b0893d248d0529b083cf88682afd912912a112ae5121 |

## Remaining Gates

Current patch is uncommitted, not a deployed SHA. Actual WIF/upload/download
generation/hash roundtrip, measured retained inventory, operation/retry/egress
cost and stale/fresh billing fail-closed policy remain OPEN. Static conservative
cost envelope is not actual billing or a guaranteed hard cap. Lifecycle is
asynchronous. This job preflight protects post-deploy evidence checks, not
build/deployment/runner costs or every cloud resource.

No payload upload or Actions artifact usage; read-only provider metadata query
only. Original CAD detail/scale/source/native/human and full Brief -> documents
-> Canvas/live/isolation obligations remain OPEN. Full goal is not complete.
