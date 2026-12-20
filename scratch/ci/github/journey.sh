#!/usr/bin/env bash
set -euo pipefail
# Real web page, real API and a disposable database. No stub and no production address.
mkdir -p _cb_live_report/journey
export PYTHONPATH="$PWD/src/backend:$PWD/src:$PWD/src/ai:$PWD" DATABASE_SSL=false
export DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5432/scaffold_ci
python - <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, "scratch/ci")
from regression import local_database, run_suite

local_database(5432, None)
run_suite("migrate", Path("_cb_live_report/journey").resolve())
PY
python src/database/seeds/seed_roles.py

export ENVIRONMENT=development DEBUG=false CORS_ORIGINS=http://127.0.0.1:3210
export COOKIE_SECURE=false COOKIE_SAME_SITE=lax SECRET_KEY="$(openssl rand -hex 32)"
(cd src/backend && exec uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log) \
  > "$RUNNER_TEMP/journey-api.log" 2>&1 &
pids=($!)
trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT

cd src/frontend
npm ci --no-audit --fund=false
npx playwright install --with-deps --only-shell chromium
export LIVE_API_URL=http://127.0.0.1:8000 PLAYWRIGHT_BASE_URL=http://127.0.0.1:3210
VITE_SCAFFOLD_API_BASE_URL="$LIVE_API_URL" npm run build
npx vite preview --host 127.0.0.1 --port 3210 --strictPort > "$RUNNER_TEMP/journey-web.log" 2>&1 &
pids+=($!)
for url in "$LIVE_API_URL/health/startup" "$PLAYWRIGHT_BASE_URL"; do
  curl -sf --retry 60 --retry-delay 1 --retry-all-errors "$url" > /dev/null
done

rc=0
npx playwright test --config playwright.room-swap.config.ts || rc=1
cp test-results/room-swap.xml ../../_cb_live_report/journey/
cp test-results/room-swap/*/*.{png,json} ../../_cb_live_report/journey/ 2>/dev/null || true
exit "$rc"
