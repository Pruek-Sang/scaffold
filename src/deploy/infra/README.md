# SCAFFOLD Infrastructure (src/deploy/infra/)

## Phase 21: C3 Service-to-Service Auth

### `configure_rag_service_auth.sh`
Durable IaC-as-script for Gateway-exclusive RAG authentication.

**Inputs** (env vars):
- `GCP_PROJECT_ID` — GCP project ID
- `GCP_REGION` — Cloud Run region
- `SCAFFOLD_RAG_SERVICE` — Cloud Run service name for scaffold-rag
- `SCAFFOLD_GATEWAY_SERVICE` — Cloud Run service name for scaffold-gateway

**Behavior**:
- Fully idempotent. Safe to run multiple times.
- Creates `scaffold-gateway-sa` if it does not already exist.
- Binds `roles/run.invoker` on `scaffold-rag` to the Gateway SA.
- Enumerates all current `roles/run.invoker` members; removes any member
  that is not exactly `serviceAccount:scaffold-gateway-sa@<project>.iam.gserviceaccount.com`.
- Verifies the final invoker member set is exactly one member (the Gateway SA).
- Fails with exit code 1 if any removal fails or if final verification fails.

**Exclusive invoker guarantee**: After this script runs, the only principal
with `roles/run.invoker` on `scaffold-rag` is the dedicated Gateway SA.
No `allUsers`, no other service accounts, no other principals.

**Migration to Terraform**: This is IaC-as-script per CONTEXT.md D-05.
Phase 22 can rewrite this as Terraform resources (google_service_account,
google_cloud_run_service_iam_member) without changing the security contract.

## Phase 28I: Evidence Transport Fallback

GitHub Actions artifacts are the primary evidence transport.  The workflow only
uses `gcs_evidence_fallback.py` after `actions/upload-artifact@v4` returns an
actual `failure`; a successful GitHub upload never creates a GCS copy.

The fallback is failure-only. Repository variables control whether the route
is available; a missing variable or failed size preflight blocks CD rather
than silently accepting missing evidence:

| Repository variable | Purpose | Safe default |
| --- | --- | --- |
| `GCS_EVIDENCE_FALLBACK_ENABLED` | Allows the failure-only fallback | `false` |
| `GCS_EVIDENCE_FALLBACK_BUCKET` | Dedicated private evidence bucket | unset |
| `GCS_EVIDENCE_FALLBACK_WIF_PROVIDER` | GitHub OIDC Workload Identity Provider | unset |
| `GCS_EVIDENCE_FALLBACK_SERVICE_ACCOUNT` | Least-privilege WIF service account | unset |
| `GCS_EVIDENCE_FALLBACK_MAX_RUN_BYTES` | Maximum compressed evidence archive per fallback job | `209715200` (200 MiB) |
| `GCS_EVIDENCE_FALLBACK_MONTHLY_RESERVATION_BYTES` | Generation-guarded monthly archive reservation | `10737418240` (10 GiB) |

The dedicated bucket `scaffold-cd-evidence-gen-lang-client-0658701327` was
created in `asia-southeast1` with Standard class, uniform bucket-level access,
public access prevention, versioning off, and soft delete disabled. It is not
the frontend bucket. The WIF provider restricts GitHub's immutable repository
ID, owner ID, `refs/heads/main`, this exact `ci-cd.yml` workflow, and the
`production` environment. The
dedicated service account has object access only on the evidence bucket. No
service-account key is stored for this fallback. GitHub OIDC from the deployed
workflow remains unverified until the next exact-SHA CD run.

Lifecycle is an external bucket control and is therefore an acceptance
precondition, not an implied property of the Python uploader:

- Delete `scaffold-evidence/normal/` objects after 7 days.
- Keep any future closure package under a separate `scaffold-evidence/closure/`
  prefix with its own 30-day rule.  No current workflow writes closure evidence.
- Keep `scaffold-evidence/ledger/` reservations for 45 days so the monthly
  cap cannot reset when normal evidence expires after 7 days.
- Disable versioning and soft delete only for this recreatable evidence bucket
  after the administrator accepts that lifecycle deletion is irreversible.

The uploader writes `evidence.zip` first and `manifest.json` last.  Each
manifest records archive/member SHA-256 values and its monthly reservation;
the downloader refuses to extract on a hash, size, prefix, or member mismatch.
It also writes `evidence-transport-receipt.json` for the final gate, so the
review packet can identify the selected transport and GCS manifest generation.

The enforced guards are 200 MiB per job, 10 GiB cumulative monthly uploads,
and 8 GiB cumulative monthly downloads. A conservative cost envelope uses
$0.05/GiB-month storage, $0.30/GiB Internet egress, and $0.20 operations
allowance, yielding $3.10 at the configured caps; the code rejects an
envelope of $4 or more. These are estimates, not a billing hard cap. The
100 THB monthly Cloud Storage budget alert is project-wide, includes other
buckets, and is not an automatic stop. Its 50/90/100% notices complement,
but do not replace, the byte and cost guards. Current prices and THB billing
can differ from this USD envelope; inspect actual billing before raising caps.
See https://cloud.google.com/storage/pricing and
https://docs.cloud.google.com/billing/docs/how-to/budgets.

A 25,714-byte local authenticated upload/download with matching archive hash,
manifest generation, and member hashes was verified on 2026-09-27. This does
not prove GitHub OIDC, the live UI flow, or final Phase 28I acceptance.
