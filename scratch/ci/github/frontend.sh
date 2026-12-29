#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$PWD"
mkdir -p "$REPO_ROOT/_cb_live_report"
rc=0
cd src/frontend
npm ci --no-audit --fund=false || rc=1
if [ "$rc" = "0" ]; then
  npm run lint || rc=1
  npm run format:check || rc=1
  npx tsc --noEmit || rc=1
  npx vitest run --reporter=default --reporter=junit \
    --outputFile="$REPO_ROOT/_cb_live_report/01b-frontend-vitest.xml" || rc=1
  unset LIVE_API_URL LIVE_FRONTEND_URL PLAYWRIGHT_BASE_URL
  export CI=true SCAFFOLD_LIVE_E2E=0 SCAFFOLD_VISUAL_LIVE_GATE=0
  export PLAYWRIGHT_JUNIT_OUTPUT_FILE="$REPO_ROOT/_cb_live_report/01d-frontend-smoke.xml"
  bash ../../scratch/ci/github/chromium.sh || rc=1
  npm run e2e -- e2e/frontend-smoke.spec.ts --project=chromium \
    --workers=2 --retries=0 --reporter=junit --output="$REPO_ROOT/_cb_live_report/smoke" || rc=1
  test -s "$PLAYWRIGHT_JUNIT_OUTPUT_FILE" || rc=1
  # The smoke pages stand in for Konva. This one draws with the real renderer.
  RF05_INPUT=real-konva npm run e2e -- e2e/plan-redraw.spec.ts --project=chromium \
    --workers=1 --retries=0 --reporter=list --output="$REPO_ROOT/_cb_live_report/plan-redraw" || rc=1
  # A late answer of one revision must not show on another.
  npm run e2e -- e2e/late-answers.spec.ts --project=chromium \
    --workers=2 --retries=0 --reporter=list --output="$REPO_ROOT/_cb_live_report/late-answers" || rc=1
  VITE_SCAFFOLD_API_BASE_URL="$WEB_API_BASE_URL" npm run build || rc=1
fi
printf '%s\n' "$rc" > "$REPO_ROOT/_cb_live_report/stage2.exit"
exit "$rc"
