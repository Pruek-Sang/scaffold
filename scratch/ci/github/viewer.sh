#!/usr/bin/env bash
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
unset LIVE_API_URL LIVE_FRONTEND_URL PLAYWRIGHT_BASE_URL VITE_SCAFFOLD_API_BASE_URL
export CI=true SCAFFOLD_LIVE_E2E=0 SCAFFOLD_VISUAL_LIVE_GATE=0
export RF05_INPUT="$PWD"/_cb_live_report/matrix/fast
export RF05_OUTPUT="$PWD/_viewer_evidence"
mkdir -p "$RF05_OUTPUT"
python3 -B scratch/ci/viewer_inputs.py "$RF05_INPUT" "$RF05_OUTPUT"
cd src/frontend
npm ci --no-audit --fund=false
bash ../../scratch/ci/github/chromium.sh
rc=0
# The views are drawn in software and need two CPUs each. A private repository's runner has two in all.
workers=$(( $(nproc) / 2 ))
(( workers > 0 )) || workers=1
# Each case has an isolated browser context and case-qualified output files.
npm run e2e -- e2e/viewer-evidence.spec.ts --project=chromium --workers="$workers" --retries=0 --reporter=list || rc=1
cd ../..
# A picture only counts for the project, spec and run that the document checks read.
python3 scratch/ci/viewer_evidence.py "$RF05_INPUT" "$RF05_OUTPUT" || rc=1
exit "$rc"
