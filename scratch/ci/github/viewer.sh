#!/usr/bin/env bash
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
unset LIVE_API_URL LIVE_FRONTEND_URL PLAYWRIGHT_BASE_URL VITE_SCAFFOLD_API_BASE_URL
export CI=true SCAFFOLD_LIVE_E2E=0 SCAFFOLD_VISUAL_LIVE_GATE=0
export RF05_INPUT="$PWD"/_cb_live_report/matrix/fast
export RF05_OUTPUT="$PWD/_viewer_evidence"
mkdir -p "$RF05_OUTPUT"
cd src/frontend
npm ci --no-audit --fund=false
npx playwright install --with-deps --only-shell chromium
rc=0
npm run e2e -- e2e/viewer-evidence.spec.ts --project=chromium --workers=1 --retries=0 --reporter=list || rc=1
cd ../..
# A picture only counts for the project, spec and run that the document checks read.
python3 scratch/ci/viewer_evidence.py "$RF05_INPUT" "$RF05_OUTPUT" || rc=1
exit "$rc"
