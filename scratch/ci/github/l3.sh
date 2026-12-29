#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$PWD"
mkdir -p "$REPO_ROOT/_cb_live_report/l3"
export SCAFFOLD_VISUAL_RUN_ID="$RELEASE_BUILD"
rc=0
cd src/frontend

# The report flow and all three screen sizes run on GitHub. See web_documents in journey.sh.
npx playwright test e2e/live-visual.spec.ts --project=visual-desktop --retries=0 --workers=1 || rc=1
cp -f test-results/visual-junit.xml "$REPO_ROOT/_cb_live_report/l3/05-onprod-L3-visual.xml" 2>/dev/null || rc=1
printf '%s\n' "$rc" > "$REPO_ROOT/_cb_live_report/l3/onprod_L3.exit"
exit "$rc"
