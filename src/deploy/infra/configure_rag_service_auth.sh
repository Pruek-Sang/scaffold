#!/usr/bin/env bash
# =============================================================================
# configure_rag_service_auth.sh — Phase 21 (C3 Service-to-Service Auth)
#
# Durable IaC artifact under src/deploy/infra/.
# Creates scaffold-gateway-sa, binds it as the ONLY invoker of scaffold-rag,
# removes all other roles/run.invoker members (including allUsers), and
# verifies the final invoker member set is exactly one member.
#
# This is IaC-as-script, satisfying CONTEXT.md D-05. Can be migrated to
# Terraform in Phase 22 without changing the security contract.
#
# Usage:  configure_rag_service_auth.sh
# Envs:   GCP_PROJECT_ID, GCP_REGION, SCAFFOLD_RAG_SERVICE,
#         SCAFFOLD_GATEWAY_SERVICE (or positional args)
# =============================================================================
set -euo pipefail

# --- Inputs ---
PROJECT_ID="${GCP_PROJECT_ID:?GCP_PROJECT_ID is required}"
REGION="${GCP_REGION:?GCP_REGION is required}"
RAG_SERVICE="${SCAFFOLD_RAG_SERVICE:?SCAFFOLD_RAG_SERVICE is required}"
GATEWAY_SERVICE="${SCAFFOLD_GATEWAY_SERVICE:?SCAFFOLD_GATEWAY_SERVICE is required}"

SA_EMAIL="scaffold-gateway-sa@${PROJECT_ID}.iam.gserviceaccount.com"
FULL_SA_MEMBER="serviceAccount:${SA_EMAIL}"

echo "=== Phase 21: configure RAG service auth ==="
echo "Project:         ${PROJECT_ID}"
echo "Region:          ${REGION}"
echo "RAG service:     ${RAG_SERVICE}"
echo "Gateway service: ${GATEWAY_SERVICE}"
echo "Gateway SA:      ${SA_EMAIL}"
echo ""

# ------------------------------------------------------------------
# Helper: get flattened roles/run.invoker members for the RAG service
# ------------------------------------------------------------------
get_invoker_members() {
  gcloud run services get-iam-policy "${RAG_SERVICE}" \
    --region="${REGION}" \
    --flatten="bindings[].members" \
    --filter="bindings.role=roles/run.invoker" \
    --format="value(bindings.members)" \
    --quiet
}

# ------------------------------------------------------------------
# Step 1: Create Gateway SA (idempotent — describe first)
# ------------------------------------------------------------------
echo "--- Step 1: Gateway service account ---"
if gcloud iam service-accounts describe "${SA_EMAIL}" \
    --project="${PROJECT_ID}" --quiet > /dev/null 2>&1; then
  echo "Gateway SA ${SA_EMAIL} already exists — skipping creation."
else
  echo "Creating Gateway SA ${SA_EMAIL}..."
  gcloud iam service-accounts create scaffold-gateway-sa \
    --display-name="SCAFFOLD Gateway Runtime SA" \
    --project="${PROJECT_ID}" \
    --quiet
  echo "Gateway SA created."
fi
echo ""

# ------------------------------------------------------------------
# Step 2: Ensure Gateway SA has roles/run.invoker on scaffold-rag
# ------------------------------------------------------------------
echo "--- Step 2: Grant roles/run.invoker to Gateway SA ---"
CURRENT_MEMBERS="$(get_invoker_members)"
if echo "${CURRENT_MEMBERS}" | grep -Fxq "${FULL_SA_MEMBER}"; then
  echo "Gateway SA ${SA_EMAIL} already has roles/run.invoker — skipping grant."
else
  echo "Granting roles/run.invoker to ${SA_EMAIL} on ${RAG_SERVICE}..."
  gcloud run services add-iam-policy-binding "${RAG_SERVICE}" \
    --region="${REGION}" \
    --member="${FULL_SA_MEMBER}" \
    --role="roles/run.invoker" \
    --quiet
  echo "Binding added."
fi
echo ""

# ------------------------------------------------------------------
# Step 3: Remove ALL roles/run.invoker members EXCEPT Gateway SA
# ------------------------------------------------------------------
echo "--- Step 3: Remove non-Gateway invoker members ---"
# Re-fetch members now that Gateway SA has been added in Step 2
ALL_MEMBERS="$(get_invoker_members)"
REMOVAL_FAILED=0

while IFS= read -r member; do
  [ -z "${member}" ] && continue
  if [ "${member}" != "${FULL_SA_MEMBER}" ]; then
    echo "Removing member '${member}' from roles/run.invoker on ${RAG_SERVICE}..."
    if ! gcloud run services remove-iam-policy-binding "${RAG_SERVICE}" \
      --region="${REGION}" \
      --member="${member}" \
      --role="roles/run.invoker" \
      --quiet; then
      echo "FAIL: Could not remove invoker member '${member}'."
      REMOVAL_FAILED=1
    else
      echo "Successfully removed '${member}'."
    fi
  fi
done <<< "${ALL_MEMBERS}"

if [ "${REMOVAL_FAILED}" = "1" ]; then
  echo "FAIL: One or more invoker member removals failed."
  exit 1
fi
echo ""

# ------------------------------------------------------------------
# Step 4: Verify final IAM policy — exactly one member: Gateway SA
# ------------------------------------------------------------------
echo "--- Step 4: Verify final IAM policy ---"
FINAL_MEMBERS="$(get_invoker_members)"

# Count members and check they are exactly the Gateway SA
MEMBER_COUNT=0
FOUND_GATEWAY_SA=false
while IFS= read -r member; do
  [ -z "${member}" ] && continue
  MEMBER_COUNT=$((MEMBER_COUNT + 1))
  if [ "${member}" = "${FULL_SA_MEMBER}" ]; then
    FOUND_GATEWAY_SA=true
  fi
done <<< "${FINAL_MEMBERS}"

if [ "${FOUND_GATEWAY_SA}" != "true" ]; then
  echo "FAIL: Gateway SA ${SA_EMAIL} is NOT bound as invoker!"
  exit 1
fi

if [ "${MEMBER_COUNT}" -ne 1 ]; then
  echo "FAIL: Expected exactly 1 roles/run.invoker member (Gateway SA), found ${MEMBER_COUNT}."
  echo "Current members:"
  echo "${FINAL_MEMBERS}"
  exit 1
fi

echo "Gateway SA ${SA_EMAIL} confirmed as the SOLE invoker."
echo "Verified exactly 1 roles/run.invoker member."
echo ""

echo "=== Phase 21 auth configuration complete ==="
