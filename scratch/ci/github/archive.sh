#!/usr/bin/env bash
set -euo pipefail
# No console logs, browser traces, HAR, raw XML failure strings or access tokens in archives.
cd _cb_live_report
if [[ -f retry.json && ! -e release-state.json ]]; then
  gcloud storage cp --if-generation-match=0 retry.json \
    "gs://${EVIDENCE_BUCKET}/scaffold-evidence/normal/github-actions/${RELEASE_BUILD}/retry.json"
  echo 'AGY pre-migration retry available. Use Re-run failed jobs on this run.' >> "$GITHUB_STEP_SUMMARY"
fi
files=(full-receipt.json master-summary.md)
for evidence in release-state.json *.digest l*/onprod_*.exit live-counts.json; do
  if [[ -f "$evidence" ]]; then files+=("$evidence"); fi
done
tar -czf "$RUNNER_TEMP/onprod-evidence.tar.gz" "${files[@]}"
gcloud storage cp --if-generation-match=0 "$RUNNER_TEMP/onprod-evidence.tar.gz" \
  "gs://${EVIDENCE_BUCKET}/scaffold-evidence/normal/github-actions/${RELEASE_BUILD}/onprod-evidence.tar.gz"
