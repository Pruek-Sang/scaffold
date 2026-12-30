#!/usr/bin/env bash
set -euo pipefail
# Real web page, real API and a disposable database. No stub and no production address.
# room_swap swaps rooms. web_documents makes and opens documents on three screen sizes.
suite="${1:-room_swap}"
[[ "$suite" == room_swap || "$suite" == web_documents ]]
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
if [[ "$suite" == web_documents ]]; then
  python src/database/seeds/seed_standard_profiles.py
  python src/database/seeds/seed_catalog_price_v2.py
  python src/database/seeds/seed_geometry_type_catalog.py
  # The page test signs in as the smoke account. Its password lives only in this job.
  SMOKE_SEED_PASSWORD="$(openssl rand -hex 24)"
  export SMOKE_SEED_PASSWORD
  # These pages press Generate for single files. The automatic set has its own tests.
  export AUTO_ISSUE_DOCUMENTS=false
  SCAFFOLD_LIVE_HASH_B64="$(python -c 'import base64, os
from argon2 import PasswordHasher
print(base64.b64encode(PasswordHasher(time_cost=2).hash(os.environ["SMOKE_SEED_PASSWORD"]).encode()).decode())')" \
    python src/database/seeds/seed_e2e_test_accounts.py > /dev/null
fi

export ENVIRONMENT=development DEBUG=false CORS_ORIGINS=http://127.0.0.1:3210
export COOKIE_SECURE=false COOKIE_SAME_SITE=lax SECRET_KEY="$(openssl rand -hex 32)"
(cd src/backend && exec uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log) \
  > "$RUNNER_TEMP/journey-api.log" 2>&1 &
pids=($!)
trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT

cd src/frontend
npm ci --no-audit --fund=false
bash ../../scratch/ci/github/chromium.sh
export LIVE_API_URL=http://127.0.0.1:8000 PLAYWRIGHT_BASE_URL=http://127.0.0.1:3210
VITE_SCAFFOLD_API_BASE_URL="$LIVE_API_URL" npm run build
npx vite preview --host 127.0.0.1 --port 3210 --strictPort > "$RUNNER_TEMP/journey-web.log" 2>&1 &
pids+=($!)
for url in "$LIVE_API_URL/health/startup" "$PLAYWRIGHT_BASE_URL"; do
  curl -sf --retry 60 --retry-delay 1 --retry-all-errors "$url" > /dev/null
done

rc=0
if [[ "$suite" == web_documents ]]; then
  out=../../_cb_live_report/journey
  REPORT_SOURCE_JUNIT=test-results/report-source.xml npm run e2e:report-source || rc=1
  # The next run empties test-results.
  cp test-results/report-source.xml "$out/" || rc=1
  SCAFFOLD_LIVE_E2E=1 SCAFFOLD_VISUAL_LIVE_GATE=1 npx playwright test e2e/live-visual.spec.ts \
    --project=visual-desktop --project=visual-tablet --project=visual-mobile --retries=0 --workers=1 || rc=1
  cp test-results/visual-junit.xml "$out/" || rc=1
  cp -r e2e/evidence/live-visual/screenshots "$out/" 2>/dev/null || true
  # A skipped page is not a checked page.
  if grep -l "<skipped" "$out"/*.xml; then rc=1; fi
  exit "$rc"
fi
npx playwright test --config playwright.room-swap.config.ts || rc=1
cp test-results/room-swap.xml ../../_cb_live_report/journey/
cp test-results/room-swap/*/*.{png,json} ../../_cb_live_report/journey/ 2>/dev/null || true
exit "$rc"
