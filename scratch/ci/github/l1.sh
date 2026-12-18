#!/usr/bin/env bash
set -euo pipefail
mkdir -p _cb_live_report/l1
rc=0
echo "=== [L1-1/2] Live Smoke Fast ==="
python scratch/live_smoke_fast.py \
  --api-url "$LIVE_API_URL" \
  --frontend-url "$LIVE_FRONTEND_URL" \
  --rag-url "$LIVE_RAG_URL" || rc=1

echo "=== [L1-2/2] Live Thai Brief Convergence + Mandatory RAG Citations ==="
pytest scratch/test_post_deploy_brief.py scratch/test_post_deploy_integration.py \
  -o asyncio_default_fixture_loop_scope=module \
  -o asyncio_default_test_loop_scope=module \
  --junitxml="_cb_live_report/l1/03-onprod-L1-api-rag.xml" \
  -v --tb=short || rc=1
printf '%s\n' "$rc" > _cb_live_report/l1/onprod_L1.exit
exit "$rc"
