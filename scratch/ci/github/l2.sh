#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$PWD"
mkdir -p "$REPO_ROOT/_cb_live_report/l2/onprod_live32" "$HOME/.cache/verapdf"

if [ ! -x "$HOME/.cache/verapdf/installed/verapdf" ]; then
  python scratch/ci/install_verapdf.py --directory "$HOME/.cache/verapdf"
fi
export SCAFFOLD_VERAPDF="$HOME/.cache/verapdf/installed/verapdf"
export PYTHONPATH="$REPO_ROOT/src/backend:$REPO_ROOT"

# Every document of two houses was checked in the released image on GitHub. Here one file of each
# format proves that this site, its database and its storage can still make and return documents.
rc=0
python src/deploy/cloudbuild/run_live_27_audit.py \
  --mode smoke \
  --base-url "$LIVE_API_URL" \
  --out-dir "$REPO_ROOT/_cb_live_report/l2/onprod_live32" || rc=$?
if ! cp "$REPO_ROOT/_cb_live_report/l2/onprod_live32/live_27_audit.xml" "$REPO_ROOT/_cb_live_report/l2/04-onprod-L2-32docs-rbac.xml"; then
  rc=1
fi
printf '%s\n' "$rc" > "$REPO_ROOT/_cb_live_report/l2/onprod_L2.exit"
exit "$rc"
