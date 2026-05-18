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
