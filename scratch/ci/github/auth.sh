#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ "$RELEASE_MODE" == deploy || "$RELEASE_MODE" == live ]]
if [[ -z "${GCP_SA_KEY:-}" || "${#SMOKE_SEED_PASSWORD}" -lt 32 || "${#SMOKE_ISOLATION_PASSWORD}" -lt 32 ||
      "$SMOKE_SEED_PASSWORD" == "$SMOKE_ISOLATION_PASSWORD" ]]; then
  echo "::error::Missing or invalid production credentials"
  exit 1
fi
key="$(mktemp "$RUNNER_TEMP/cloud.XXXXXX")"
trap 'rm -f "$key"' EXIT
printf '%s' "$GCP_SA_KEY" > "$key"
unset GCP_SA_KEY SMOKE_SEED_PASSWORD SMOKE_ISOLATION_PASSWORD
if ! gcloud auth activate-service-account --key-file="$key" --project="$GCP_PROJECT_ID" --quiet \
    > "$RUNNER_TEMP/gcp-auth.log" 2>&1; then
  echo "::error::Cloud authentication failed"
  exit 1
fi
# Test object creation before making a release, with no customer data in the probe.
gcloud storage cp --if-generation-match=0 _cb_live_report/full-receipt.json \
  "gs://${EVIDENCE_BUCKET}/scaffold-evidence/normal/github-actions/${RELEASE_BUILD}/full-receipt.json" \
  > "$RUNNER_TEMP/gcs-check.log" 2>&1 || { echo "::error::Cannot store evidence"; exit 1; }
