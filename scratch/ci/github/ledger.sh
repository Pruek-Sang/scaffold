#!/usr/bin/env bash
set -euo pipefail
s1="$(cat _cb_live_report/stage1.exit 2>/dev/null || echo 1)"
s2="$(cat _cb_live_report/stage2.exit 2>/dev/null || echo 1)"
s4="$(cat _cb_live_report/stage4.exit 2>/dev/null || echo 1)"
echo "=================================================================="
echo "PRE-DEPLOY STAGE EXITS: stage1_backend=$s1 | stage2_frontend=$s2 | stage4_ephemeral32=$s4"
echo "=================================================================="
flags=()
if [[ "$FULL" == true ]]; then
  flags+=(--full)
fi
python scratch/ci/ticket_gate.py reports "${flags[@]}"
report_rc=0
python src/deploy/cloudbuild/summarize_junit.py \
  --junit-glob="_cb_live_report/01*.xml" \
  --junit-glob="_cb_live_report/regression-fast.xml" \
  --junit-glob="_cb_live_report/02-*.xml" \
  --context="github-actions/pre-deploy-gate" \
  --min-tests=150 \
  --max-skipped=0 \
  --github-repo="$GITHUB_REPOSITORY" \
  --commit-sha="$GITHUB_SHA" \
  --build-url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID" \
  --output-markdown="_cb_live_report/master-summary.md" || report_rc=$?
test "$s1" = "0"
test "$s2" = "0"
test "$s4" = "0"
exit "$report_rc"
