#!/usr/bin/env bash
# =============================================================================
# deploy_service.sh — Phase 23 (C4 Canary Deployment)
#
# Reusable Cloud Run deploy script with canary support.
# All three SCAFFOLD services (gateway, RAG, web-portal) use this same script
# with different parameters — satisfying the R5 refactoring requirement.
#
# Usage:
#   deploy_service.sh \
#     --service <name> \
#     --image <url> \
#     [--region <region>] \
#     [--project <project>] \
#     [--canary] \
#     [--canary-percent <N>] \
#     -- \
#     <gcloud flags...>
#
# The '--' separator divides script flags from gcloud deploy flags.
# Everything after '--' is passed verbatim to 'gcloud run deploy'.
#
# Canary mode (--canary):
#   1. Saves previous revision name (for rollback)
#   2. Early output: script writes prev_revision + deploy_url
#      to GITHUB_OUTPUT before deploy, so the CD pipeline rollback step
#      has baseline data even if deploy fails.
#   3. Deploys with --no-traffic
#   4. Routes canary-percent to new revision (rest to previous)
#
# Non-canary mode (default):
#   Deploys normally with 100% traffic to latest.
#
# Outputs (GITHUB_OUTPUT):
#   prev_revision  — revision name before deploy (empty if first deploy)
#   new_revision   — new revision name after deploy
#   deploy_url     — Cloud Run service URL
#
# Examples:
#   # Canary deploy of gateway
#   deploy_service.sh \
#     --service=scaffold-gateway \
#     --image=asia-southeast1-docker.pkg.dev/.../scaffold-gateway:abc123 \
#     --canary --canary-percent=10 \
#     -- \
#     --allow-unauthenticated \
#     --cpu=1 --memory=512Mi \
#     --service-account=scaffold-gateway-sa@...iam.gserviceaccount.com \
#     --update-env-vars=ENVIRONMENT=production
#
#   # Non-canary deploy of frontend
#   deploy_service.sh \
#     --service=scaffold-web-portal \
#     --image=asia-southeast1-docker.pkg.dev/.../scaffold-web-portal:abc123 \
#     -- \
#     --allow-unauthenticated --port=80 --cpu=1 --memory=256Mi
#
# Failure conditions:
#   - Missing required flags (--service, --image)
#   - gcloud deploy fails
#   - Revision not found after deploy
#   - Canary traffic routing fails
#
# Timeouts:
#   - gcloud deploy: controlled by gcloud defaults (~10 min)
#   - Revision lookup: immediate
#   - Traffic routing: immediate
# =============================================================================
set -euo pipefail

# ---------------------------------------------------------------------------
# Parse script flags (before --)
# ---------------------------------------------------------------------------
SERVICE=""
IMAGE=""
REGION="${GCP_REGION:-asia-southeast1}"
PROJECT="${GCP_PROJECT_ID:-gen-lang-client-0658701327}"
CANARY="false"
CANARY_PERCENT=10

# Collect gcloud flags after --
DEPLOY_ARGS=()
PARSE_SCRIPT_FLAGS=true

while [ $# -gt 0 ]; do
  if [ "${PARSE_SCRIPT_FLAGS}" = "true" ]; then
    case "${1}" in
      --service=*)        SERVICE="${1#--service=}";        shift ;;
      --image=*)          IMAGE="${1#--image=}";            shift ;;
      --region=*)         REGION="${1#--region=}";          shift ;;
      --project=*)        PROJECT="${1#--project=}";        shift ;;
      --canary)           CANARY="true";                    shift ;;
      --canary-percent=*) CANARY_PERCENT="${1#--canary-percent=}"; shift ;;
      --)                 PARSE_SCRIPT_FLAGS=false;         shift ;;
      -h|--help)
        echo "Usage: deploy_service.sh --service <name> --image <url> [--canary] [--canary-percent N] -- <gcloud flags>"
        exit 0 ;;
      *)                  echo "FAIL: Unknown script flag: ${1}"; exit 1 ;;
    esac
  else
    DEPLOY_ARGS+=("$1")
    shift
  fi
done

# ---------------------------------------------------------------------------
# Validate required inputs
# ---------------------------------------------------------------------------
if [ -z "${SERVICE}" ]; then
  echo "FAIL: --service is required"
  exit 1
fi
if [ -z "${IMAGE}" ]; then
  echo "FAIL: --image is required"
  exit 1
fi
if [ "${CANARY_PERCENT}" -lt 1 ] || [ "${CANARY_PERCENT}" -gt 100 ]; then
  echo "FAIL: --canary-percent must be 1-100, got ${CANARY_PERCENT}"
  exit 1
fi

echo "======================================================="
echo "Deploy Service"
echo "======================================================="
echo "Service:        ${SERVICE}"
echo "Image:          ${IMAGE}"
echo "Region:         ${REGION}"
echo "Project:        ${PROJECT}"
echo "Canary mode:    ${CANARY}"
echo "Canary percent: ${CANARY_PERCENT}%"
echo "Extra flags:    ${#DEPLOY_ARGS[@]}"
echo ""

# ---------------------------------------------------------------------------
# Pre-deploy: save service URL (known before deploy)
# ---------------------------------------------------------------------------
SERVICE_URL=$(gcloud run services describe "${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT}" \
  --format="value(status.url)" \
  --quiet 2>/dev/null || echo "")
if [ -z "${SERVICE_URL}" ]; then
  echo "WARNING: Could not get service URL for ${SERVICE} before deploy. Early deploy_url output will be empty."
else
  echo "Service URL: ${SERVICE_URL}"
fi
echo ""

# ---------------------------------------------------------------------------
# Step 1: Save previous revision (canary rollback target)
# ---------------------------------------------------------------------------
PREV_REVISION=""
if [ "${CANARY}" = "true" ]; then
  echo "--- Step 1: Save previous revision ---"
  PREV_REVISION=$(gcloud run services describe "${SERVICE}" \
    --region="${REGION}" \
    --project="${PROJECT}" \
    --format="value(status.traffic[0].revisionName)" \
    --quiet 2>/dev/null || echo "")

  if [ -z "${PREV_REVISION}" ]; then
    echo "No previous revision found (first deploy). Canary will route 100% to new."
  else
    echo "Previous revision: ${PREV_REVISION}"
  fi
  echo ""
fi

# ---------------------------------------------------------------------------
# Early output: write prev_revision + deploy_url to GITHUB_OUTPUT before
# the deploy step. This ensures that if gcloud run deploy fails, the CD
# pipeline rollback step can still consume these values from the step
# outputs. Final output block (after success) will overwrite with the
# full set including new_revision.
# ---------------------------------------------------------------------------
OUTPUT_FILE="${GITHUB_OUTPUT:-/dev/null}"
{
  echo "prev_revision=${PREV_REVISION}"
  echo "deploy_url=${SERVICE_URL}"
} >> "${OUTPUT_FILE}"

# ---------------------------------------------------------------------------
# Step 2: Deploy with --no-traffic (canary) or normal
# ---------------------------------------------------------------------------
TRAFFIC_FLAG=""
if [ "${CANARY}" = "true" ]; then
  TRAFFIC_FLAG="--no-traffic"
fi

echo "--- Step 2: Deploy ${SERVICE} ---"
# shellcheck disable=SC2086
gcloud run deploy "${SERVICE}" \
  --image="${IMAGE}" \
  --region="${REGION}" \
  --platform=managed \
  ${TRAFFIC_FLAG} \
  "${DEPLOY_ARGS[@]}" \
  --quiet

echo "Deploy completed."
echo ""

# ---------------------------------------------------------------------------
# Step 3: Get new revision name
# ---------------------------------------------------------------------------
echo "--- Step 3: Identify new revision ---"
NEW_REVISION=$(gcloud run revisions list \
  --service="${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT}" \
  --limit=1 \
  --sort-by=~metadata.creationTimestamp \
  --format="value(name)" \
  --quiet 2>/dev/null || echo "")

if [ -z "${NEW_REVISION}" ]; then
  echo "FAIL: Could not find new revision for ${SERVICE}"
  exit 1
fi
echo "New revision: ${NEW_REVISION}"
echo ""

# ---------------------------------------------------------------------------
# Step 4: Route canary traffic (canary mode only)
# ---------------------------------------------------------------------------
if [ "${CANARY}" = "true" ]; then
  echo "--- Step 4: Route canary traffic ---"
  if [ -n "${PREV_REVISION}" ]; then
    REMAINING=$((100 - CANARY_PERCENT))
    echo "Routing: ${CANARY_PERCENT}% → ${NEW_REVISION}, ${REMAINING}% → ${PREV_REVISION}"
    gcloud run services update-traffic "${SERVICE}" \
      --region="${REGION}" \
      --project="${PROJECT}" \
      --to-revisions="${NEW_REVISION}=${CANARY_PERCENT},${PREV_REVISION}=${REMAINING}" \
      --quiet
  else
    echo "No previous revision — routing 100% to ${NEW_REVISION}"
    gcloud run services update-traffic "${SERVICE}" \
      --region="${REGION}" \
      --project="${PROJECT}" \
      --to-revisions="${NEW_REVISION}=100" \
      --quiet
  fi
  echo "Canary traffic routed."
  echo ""
fi

# ---------------------------------------------------------------------------
# Step 5: Refresh service URL after successful deploy/traffic routing
# ---------------------------------------------------------------------------
SERVICE_URL=$(gcloud run services describe "${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT}" \
  --format="value(status.url)" \
  --quiet 2>/dev/null || echo "")
if [ -z "${SERVICE_URL}" ]; then
  echo "FAIL: Could not get service URL for ${SERVICE} after deploy"
  exit 1
fi
echo "Service URL: ${SERVICE_URL}"
echo ""

# ---------------------------------------------------------------------------
# Final output to GitHub Actions (overwrites early output with full set)
# ---------------------------------------------------------------------------
{
  echo "prev_revision=${PREV_REVISION}"
  echo "new_revision=${NEW_REVISION}"
  echo "deploy_url=${SERVICE_URL}"
} > "${OUTPUT_FILE}"

echo "======================================================="
echo "Deploy complete: ${SERVICE}"
echo "  Revision: ${NEW_REVISION}"
echo "  URL:      ${SERVICE_URL}"
echo "  Canary:   ${CANARY} (${CANARY_PERCENT}%)"
echo "======================================================="
