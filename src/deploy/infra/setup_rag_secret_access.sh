#!/usr/bin/env bash
# =============================================================================
# setup_rag_secret_access.sh — Phase 22 (C2 Secret Manager Migration)
#
# Durable IaC artifact under src/deploy/infra/.
# Creates scaffold-rag-sa, grants secretAccessor on shared secrets,
# and verifies the final state.
#
# This is IaC-as-script, satisfying Phase 22 R1-R2.
#
# Usage:  setup_rag_secret_access.sh
# Envs:   GCP_PROJECT_ID, GCP_REGION, SCAFFOLD_RAG_SERVICE
# =============================================================================
set -euo pipefail

# --- Inputs ---
PROJECT_ID="${GCP_PROJECT_ID:?GCP_PROJECT_ID is required}"
REGION="${GCP_REGION:?GCP_REGION is required}"
RAG_SERVICE="${SCAFFOLD_RAG_SERVICE:?SCAFFOLD_RAG_SERVICE is required}"

RAG_SA="scaffold-rag-sa@${PROJECT_ID}.iam.gserviceaccount.com"
FULL_SA_MEMBER="serviceAccount:${RAG_SA}"

echo "=== Phase 22: setup RAG secret access ==="
echo "Project:       ${PROJECT_ID}"
echo "Region:        ${REGION}"
echo "RAG service:   ${RAG_SERVICE}"
echo "RAG SA:        ${RAG_SA}"
echo ""

# ------------------------------------------------------------------
# Step 1: Create RAG SA (idempotent — describe first)
# ------------------------------------------------------------------
echo "--- Step 1: RAG service account ---"
if gcloud iam service-accounts describe "${RAG_SA}" \
    --project="${PROJECT_ID}" --quiet > /dev/null 2>&1; then
  echo "RAG SA ${RAG_SA} already exists — skipping creation."
else
  echo "Creating RAG SA ${RAG_SA}..."
  gcloud iam service-accounts create scaffold-rag-sa \
    --display-name="SCAFFOLD RAG Runtime SA" \
    --project="${PROJECT_ID}" \
    --quiet
  echo "RAG SA created."
fi
echo ""

# ------------------------------------------------------------------
# Step 2: Grant secretAccessor on scaffold-database-url
# ------------------------------------------------------------------
echo "--- Step 2: Grant secretAccessor on scaffold-database-url ---"
gcloud secrets add-iam-policy-binding scaffold-database-url \
  --member="${FULL_SA_MEMBER}" \
  --role="roles/secretmanager.secretAccessor" \
  --project="${PROJECT_ID}" \
  --quiet
echo "Granted secretAccessor on scaffold-database-url to ${RAG_SA}."
echo ""

# ------------------------------------------------------------------
# Step 3: Grant secretAccessor on scaffold-secret-key
# ------------------------------------------------------------------
echo "--- Step 3: Grant secretAccessor on scaffold-secret-key ---"
gcloud secrets add-iam-policy-binding scaffold-secret-key \
  --member="${FULL_SA_MEMBER}" \
  --role="roles/secretmanager.secretAccessor" \
  --project="${PROJECT_ID}" \
  --quiet
echo "Granted secretAccessor on scaffold-secret-key to ${RAG_SA}."
echo ""

# ------------------------------------------------------------------
# Step 4: Verify final state
# ------------------------------------------------------------------
echo "--- Step 4: Verify secret access ---"
for SECRET in scaffold-database-url scaffold-secret-key; do
  MEMBERS=$(gcloud secrets get-iam-policy "${SECRET}" \
    --project="${PROJECT_ID}" \
    --flatten="bindings[].members" \
    --filter="bindings.role=roles/secretmanager.secretAccessor AND bindings.members=${FULL_SA_MEMBER}" \
    --format="value(bindings.members)" \
    --quiet 2>&1 || true)
  if echo "${MEMBERS}" | grep -q "${RAG_SA}"; then
    echo "  ${SECRET}: ${RAG_SA} has secretAccessor ✓"
  else
    echo "FAIL: ${RAG_SA} does NOT have secretAccessor on ${SECRET}"
    exit 1
  fi
done
echo ""

echo "=== Phase 22 RAG secret access setup complete ==="
