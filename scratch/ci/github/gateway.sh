#!/usr/bin/env bash
set -euo pipefail
docker build -f Docker/Dockerfile.backend --target production -t scaffold-gateway-live:local .
docker run --rm --network=none --memory=1g --entrypoint=python scaffold-gateway-live:local -m pip check
docker run --rm -i --network=none --memory=1g --entrypoint=python scaffold-gateway-live:local \
  - --smoke-catalog < src/deploy/cloudbuild/run_live_27_audit.py
docker run --rm -i --network=none --memory=1g --entrypoint=python scaffold-gateway-live:local - < scratch/ci/github/check_dwg.py
docker run --rm --network=none --entrypoint=du scaffold-gateway-live:local -sh /opt/cadcraft

if [ "$DEPLOY" = "true" ]; then
  docker build -f Docker/Dockerfile.frontend-cloudrun \
    --build-arg VITE_AGY_TEST="${AGY_TEST:-false}" \
    --build-arg VITE_SCAFFOLD_API_BASE_URL="$WEB_API_BASE_URL" -t scaffold-web-live:local .
fi

# Both images import the Brief router with independent dependency sets. Check both on Fast.
docker build -f Docker/Dockerfile.rag --target production -t scaffold-rag-live:local .
docker run --rm --network=none --memory=512m --entrypoint=python scaffold-rag-live:local -m pip check

set -euo pipefail
REPO_ROOT="$PWD"
mkdir -p "$REPO_ROOT/_cb_live_report/live27" "$HOME/.cache/verapdf"
NET_NAME="scaffold-ci-net-${GITHUB_RUN_ID}"
PG_NAME="scaffold-live-pg-${GITHUB_RUN_ID}"
GW_NAME="scaffold-live-gw-${GITHUB_RUN_ID}"

cleanup() {
  echo "=== Gateway container memory/OOM & tail logs ==="
  docker inspect "$GW_NAME" --format 'OOMKilled={{.State.OOMKilled}} ExitCode={{.State.ExitCode}}' 2>/dev/null || true
  # Keep gateway request and session logs off the public runner log.
  docker rm -f "$GW_NAME" "$PG_NAME" >/dev/null 2>&1 || true
  docker network rm "$NET_NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker network create "$NET_NAME"

echo "=== Starting isolated PostgreSQL 16 (pgvector) ==="
docker run -d --name "$PG_NAME" --network "$NET_NAME" \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=scaffold_live \
  pgvector/pgvector:pg16

for _ in $(seq 1 30); do
  if docker exec "$PG_NAME" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
docker exec "$PG_NAME" pg_isready -h 127.0.0.1 -U postgres

echo "=== Building auditor container (Python 3.12 + Java for veraPDF 1.30.4) ==="
printf '%s\n' \
  'FROM scaffold-gateway-live:local' \
  'USER root' \
  'RUN apt-get update && apt-get install -y --no-install-recommends \' \
  '    curl ca-certificates default-jre-headless \' \
  '    && rm -rf /var/lib/apt/lists/*' \
  'WORKDIR /workspace' \
  'RUN python -m alembic --version' \
  | docker build --file - --tag scaffold-live-auditor:local .

echo "=== Testing exact migration image (031->head + idempotent pass 2 + live-test prep) ==="
docker run --rm --network "$NET_NAME" \
  -v "$REPO_ROOT:/workspace" -w /workspace \
  -e DATABASE_URL="postgresql+asyncpg://postgres:postgres@${PG_NAME}:5432/scaffold_live" \
  -e SYNC_DB_URL="postgresql+psycopg2://postgres:postgres@${PG_NAME}:5432/scaffold_live" \
  -e PYTHONPATH=/workspace/src/backend:/workspace \
  scaffold-live-auditor:local bash -ceu '
    cd /workspace/src/database/migrations
    python -m alembic -x "sqlalchemy.url=${SYNC_DB_URL}" upgrade 031_export_batches
    cd /workspace
    python src/database/seeds/seed_roles.py
  '
docker build -f src/deploy/cloudbuild/Dockerfile.migrate -t scaffold-migrate-live:local .
# Exercise the isolated seed and its replay before merging changes to the migration image.
if [[ "${AGY_TEST:-false}" == true || "${GITHUB_EVENT_NAME:-}" == pull_request ]]; then
  docker exec "$PG_NAME" createdb -U postgres scaffold_agy_test
  for pass in 1 2; do
    docker run --rm --network "$NET_NAME" \
      -e PGSSLMODE=disable -e SCAFFOLD_AGY_BOOTSTRAP=true -e SCAFFOLD_PREPARE_LIVE_TEST=true \
      -e DATABASE_URL="postgresql+asyncpg://postgres:postgres@${PG_NAME}:5432/scaffold_agy_test" \
      scaffold-migrate-live:local
  done
fi
for pass in 1 2; do
  docker run --rm --network "$NET_NAME" \
    -e PGSSLMODE=disable \
    -e SCAFFOLD_PREPARE_LIVE_TEST=true \
    -e DATABASE_URL="postgresql+asyncpg://postgres:postgres@${PG_NAME}:5432/scaffold_live" \
    scaffold-migrate-live:local
done
docker run --rm --network "$NET_NAME" \
  -v "$REPO_ROOT:/workspace" -w /workspace \
  -e DATABASE_URL="postgresql+asyncpg://postgres:postgres@${PG_NAME}:5432/scaffold_live" \
  -e SYNC_DB_URL="postgresql+psycopg2://postgres:postgres@${PG_NAME}:5432/scaffold_live" \
  -e PYTHONPATH=/workspace/src/backend:/workspace \
  scaffold-live-auditor:local bash -ceu '
    cd /workspace
    python src/database/seeds/seed_standard_profiles.py
    python src/database/seeds/seed_catalog_price_v2.py
    python src/database/seeds/seed_geometry_type_catalog.py
  '

echo "=== Starting EXACT built Production Gateway container (1 GiB, 1 CPU) ==="
docker run -d --name "$GW_NAME" --network "$NET_NAME" \
  --memory=1g --cpus=1 \
  -e ENVIRONMENT=development \
  -e DEBUG=false \
  -e DATABASE_SSL=false \
  -e DATABASE_URL="postgresql+asyncpg://postgres:postgres@${PG_NAME}:5432/scaffold_live" \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e AUTO_ISSUE_DOCUMENTS=false \
  scaffold-gateway-live:local

echo "=== Waiting for isolated Gateway /health/startup ==="
docker run --rm --network "$NET_NAME" -e GW_NAME="$GW_NAME" scaffold-live-auditor:local bash -ceu '
  for _ in $(seq 1 30); do
    if curl -sf "http://${GW_NAME}:8080/health/startup" >/dev/null 2>&1; then
      echo "[OK] Isolated 1 GiB Gateway is ready."
      exit 0
    fi
    sleep 2
  done
  echo "[FAIL] Gateway did not become ready in time" >&2
  exit 1
'

echo "=== Executing 2-House 31-Doc Export Audit (North 50 sq.w. + East 60 sq.w.) ==="
live_rc=0
docker run --rm --network "$NET_NAME" \
  -v "$REPO_ROOT:/workspace" -v "$HOME/.cache/verapdf:/verapdf-cache" -w /workspace \
  -e GW_NAME="$GW_NAME" \
  -e PYTHONPATH=/workspace/src/backend:/workspace \
  scaffold-live-auditor:local bash -ceu '
    if [ -x /verapdf-cache/installed/verapdf ]; then
      export SCAFFOLD_VERAPDF=/verapdf-cache/installed/verapdf
    else
      python scratch/ci/install_verapdf.py --directory /verapdf-cache
      export SCAFFOLD_VERAPDF=/verapdf-cache/installed/verapdf
    fi
    python src/deploy/cloudbuild/run_live_27_audit.py \
      --mode ephemeral \
      --base-url "http://${GW_NAME}:8080" \
      --out-dir /workspace/_cb_live_report/live27
  ' || live_rc=$?

# The drawings are a delivered file. Show a failure here without changing the verdict.
python3 scratch/ci/github/cad_result.py "$REPO_ROOT/_cb_live_report/live27/live_27_audit.json" \
  | tee -a "$GITHUB_STEP_SUMMARY" || true
if ! cp "$REPO_ROOT/_cb_live_report/live27/live_27_audit.xml" "$REPO_ROOT/_cb_live_report/02-live-27-audit.xml"; then
  live_rc=1
fi
if ! docker inspect "$GW_NAME" --format '{{.State.OOMKilled}}' | grep -qx false; then
  live_rc=1
fi
if ! docker exec "$GW_NAME" python -c '
from pathlib import Path
paths = [Path("/sys/fs/cgroup/memory.peak"),
         Path("/sys/fs/cgroup/memory/memory.max_usage_in_bytes")]
peak = int(next(path for path in paths if path.is_file()).read_text().strip())
print(f"Gateway peak RSS + cache cgroup bytes: {peak}")
raise SystemExit(not 0 < peak <= 1024**3)
' > "$REPO_ROOT/_cb_live_report/gateway-memory.txt"; then
  live_rc=1
fi
cat "$REPO_ROOT/_cb_live_report/gateway-memory.txt"
sudo chown -R "$(id -u):$(id -g)" "$HOME/.cache/verapdf" "$REPO_ROOT/_cb_live_report" 2>/dev/null || true
if [ "$live_rc" -ne 0 ]; then
  # Code locations only. Messages, requests and session data stay off the public log.
  echo "=== Gateway code locations before the failure ==="
  docker logs "$GW_NAME" 2>&1 | grep -oE '(app|src)/[A-Za-z0-9_/]+\.py\\?", line [0-9]+' | tail -n 40 || true
fi
printf '%s\n' "$live_rc" > "$REPO_ROOT/_cb_live_report/stage4.exit"
exit "$live_rc"
