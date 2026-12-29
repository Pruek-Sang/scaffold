#!/usr/bin/env bash
set -euo pipefail
# The released image with the memory, processors and strict rules of the test web. A killed server
# starts again by itself, as it does there. The database is disposable.
family="$1" hand="$2" out="_cb_live_report/web-limits-$1-$2"
mkdir -p "$out"
export PYTHONPATH="$PWD/src/backend:$PWD/src:$PWD/src/ai:$PWD" DATABASE_SSL=false
export DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5432/scaffold_ci
python - "$out" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, "scratch/ci")
from regression import local_database, run_suite

local_database(5432, None)
run_suite("migrate", Path(sys.argv[1]).resolve())
PY
python src/database/seeds/seed_roles.py
python src/database/seeds/seed_standard_profiles.py
python src/database/seeds/seed_catalog_price_v2.py
python src/database/seeds/seed_geometry_type_catalog.py

# These seven modules do not receive the house parameters. Run them once on the
# smaller house in the required matrix. A standalone invocation still runs them.
if [[ "${GITHUB_ACTIONS:-}" != true || "$family $hand" == "muji right" ]]; then
  (cd src/backend && python -m pytest -c pytest.ini -o addopts= -q \
    tests/unit/test_pilot_promotion.py tests/unit/bim_lapin/test_banded_raster.py \
    tests/api/test_interrupted_documents.py tests/unit/test_ceiling_plan_door_clearance.py \
    tests/unit/test_eave_product_reference.py tests/unit/test_rainfall_reference.py \
    tests/unit/test_room_name_placement.py)
fi

docker build -q -f Docker/Dockerfile.backend --target production -t scaffold-gateway-limits:local .
docker run -d --name web-limits-gateway --network host --restart unless-stopped \
  --memory=1g --memory-swap=1g --cpus=2 \
  -e ENVIRONMENT=staging -e DEBUG=false -e DATABASE_SSL=false -e DATABASE_URL="$DATABASE_URL" \
  -e SECRET_KEY="$(openssl rand -hex 32)" -e JWT_ALGORITHM=HS256 \
  scaffold-gateway-limits:local uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log > /dev/null
trap 'docker rm -f web-limits-gateway > /dev/null' EXIT
curl -sf --retry 60 --retry-delay 1 --retry-all-errors http://127.0.0.1:8000/health/startup > /dev/null

export PY_SPY="$(command -v py-spy || true)"
python -u scratch/ci/github/web_limits.py "$family" "$hand" "$out" || {
  docker logs --tail 60 web-limits-gateway 2>&1 | grep -E 'File "|Error|Exception|Killed' | tail -20
  exit 1
}

# How long the DWG copies of this house take inside the same limits.
docker cp -q "$out/$family-$hand/FLR-PLAN-DXF.zip" web-limits-gateway:/tmp/cad.zip
docker exec -i web-limits-gateway python - /tmp/cad.zip < scratch/ci/github/check_dwg.py

# The workbooks of the first version, recalculated by LibreOffice. The gateway is no longer needed.
python -u scratch/ci/github/boq_recalc.py "$out/$family-$hand" "$out/boq-recalc"
