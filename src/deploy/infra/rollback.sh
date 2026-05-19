#!/usr/bin/env bash
# =============================================================================
# rollback.sh — Phase 23 (C4 Rollback & Canary Deployment)
#
# Durable IaC artifact under src/deploy/infra/.
# Reverts a Cloud Run service to a specified previous revision.
#
# Usage:  rollback.sh <service> <revision> [--region=<region>] [--project=<project>]
# Envs:   GCP_PROJECT_ID (fallback), GCP_REGION (fallback)
#
# Example:
#   rollback.sh scaffold-gateway scaffold-gateway-00049-ltl
#   rollback.sh scaffold-rag scaffold-rag-00030-tw6 --region=asia-southeast1
#
# Rollback does NOT change the service configuration (env vars, secrets, SA).
# It only shifts 100% of traffic to the specified revision. The revision's
# existing configuration is preserved.
#
# Safety:
#   - Requires exactly 2 positional args (service, revision).
#   - Verifies the target revision exists before switching traffic.
#   - Prints before/after traffic state for audit.
#   - Exits non-zero on any failure.
#
# Rollback triggers:
#   - Canary smoke test failure (automated by CD pipeline).
#   - Manual intervention (ops runs this script directly).
# =============================================================================
set -euo pipefail

# --- Parse args ---
if [ $# -lt 2 ]; then
  echo "Usage: rollback.sh <service> <revision> [--region=<region>] [--project=<project>]"
  echo ""
  echo "  service   Cloud Run service name (e.g. scaffold-gateway)"
  echo "  revision  Target revision to roll back to (e.g. scaffold-gateway-00049-ltl)"
  exit 1
fi

SERVICE="${1}"
TARGET_REVISION="${2}"
shift 2

REGION="${GCP_REGION:-asia-southeast1}"
PROJECT="${GCP_PROJECT_ID:-gen-lang-client-0658701327}"

# Parse optional flags
while [ $# -gt 0 ]; do
  case "${1}" in
    --region=*)  REGION="${1#--region=}";  shift ;;
    --project=*) PROJECT="${1#--project=}"; shift ;;
    *)           echo "Unknown flag: ${1}"; exit 1 ;;
  esac
done

echo "=== Rollback ==="
echo "Project:    ${PROJECT}"
echo "Region:     ${REGION}"
echo "Service:    ${SERVICE}"
echo "Target:     ${TARGET_REVISION}"
echo ""

# --- Step 1: Verify target revision exists ---
echo "--- Step 1: Verify target revision exists ---"
if ! gcloud run revisions describe "${TARGET_REVISION}" \
    --region="${REGION}" \
    --project="${PROJECT}" \
    --quiet > /dev/null 2>&1; then
  echo "FAIL: Target revision ${TARGET_REVISION} not found."
  echo "Available revisions:"
  gcloud run revisions list \
    --service="${SERVICE}" \
    --region="${REGION}" \
    --project="${PROJECT}" \
    --limit=5 \
    --format="table(name,status.conditions[0].status,metadata.creationTimestamp.date())" \
    --quiet 2>&1 || true
  exit 1
fi
echo "Target revision found."
echo ""

# --- Step 2: Show current traffic state ---
echo "--- Step 2: Current traffic state ---"
CURRENT_TRAFFIC=$(gcloud run services describe "${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT}" \
  --format="table[no-heading](status.traffic[].revisionName,status.traffic[].percent)" \
  --quiet 2>&1 || true)
echo "${CURRENT_TRAFFIC}"
echo ""

# --- Step 3: Switch traffic ---
echo "--- Step 3: Switching 100% traffic to ${TARGET_REVISION} ---"
gcloud run services update-traffic "${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT}" \
  --to-revisions="${TARGET_REVISION}=100" \
  --quiet
echo ""

# --- Step 4: Verify new traffic state ---
echo "--- Step 4: Verify new traffic state ---"
NEW_TRAFFIC=$(gcloud run services describe "${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT}" \
  --format="table[no-heading](status.traffic[].revisionName,status.traffic[].percent)" \
  --quiet 2>&1 || true)
echo "${NEW_TRAFFIC}"
echo ""

echo "=== Rollback complete ==="
echo "Service ${SERVICE} now serves 100% traffic from ${TARGET_REVISION}."
