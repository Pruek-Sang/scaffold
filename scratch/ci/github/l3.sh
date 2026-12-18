#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$PWD"
mkdir -p "$REPO_ROOT/_cb_live_report/l3"
export SCAFFOLD_VISUAL_RUN_ID="$RELEASE_BUILD"
rc=0
cd src/frontend

if [ "$rc" = "0" ]; then
  echo "=== [L3-1/2] Live Browser Report-Source & Download Journey ==="
  REPORT_SOURCE_OUTPUT_DIR=test-results/report-source \
  REPORT_SOURCE_JUNIT=test-results/report-source.xml \
  npm run e2e:report-source || rc=1
  cp -f test-results/report-source.xml "$REPO_ROOT/_cb_live_report/l3/05b-onprod-L3-report-source.xml" 2>/dev/null || rc=1

  echo "=== [L3-2/2] Live Visual Gate (Desktop / Tablet / Mobile) ==="
  npx playwright test e2e/live-visual.spec.ts \
    --project=visual-desktop \
    --project=visual-tablet \
    --project=visual-mobile \
    --retries=0 --workers=1 || rc=1
  cp -f test-results/visual-junit.xml "$REPO_ROOT/_cb_live_report/l3/05-onprod-L3-visual.xml" 2>/dev/null || rc=1
fi
printf '%s\n' "$rc" > "$REPO_ROOT/_cb_live_report/l3/onprod_L3.exit"
exit "$rc"
