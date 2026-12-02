#!/usr/bin/env bash
set -euo pipefail

case "$SCAFFOLD_CLOUD_BUILD_SUITE" in
  unit|integration|semantic) ;;
  *) echo "Unsupported full audit suite." >&2; exit 2 ;;
esac

receipts=/workspace/_cb_suite_receipts
mkdir -p "$receipts"
postgres_name="scaffold-cb-pg-$SCAFFOLD_CLOUD_BUILD_ID"
trap 'docker rm -f "$postgres_name" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$postgres_name" --network cloudbuild \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres pgvector/pgvector:pg16
for _ in {1..30}; do
  if docker exec "$postgres_name" pg_isready -h 127.0.0.1 -U postgres; then
    break
  fi
  sleep 2
done
docker exec "$postgres_name" pg_isready -h 127.0.0.1 -U postgres

# Install shared dependencies once. The Build workspace comes from the Git trigger.
docker build --file - --tag scaffold-cb-audit:local . <<'DOCKERFILE'
FROM node:20-bookworm-slim AS node
FROM python:3.12-slim-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && apt-get update && apt-get install -y --no-install-recommends \
        git default-jre-headless postgresql-client \
    && rm -rf /var/lib/apt/lists/*
COPY src/backend/requirements.txt /audit-deps/backend.txt
COPY scratch/ci/requirements.txt /audit-deps/ci.txt
RUN python -m pip install --no-cache-dir -r /audit-deps/backend.txt -r /audit-deps/ci.txt
DOCKERFILE

docker run --rm --network cloudbuild -i \
  --volume /workspace:/workspace --workdir /workspace \
  --env SCAFFOLD_CLOUD_BUILD_ID --env SCAFFOLD_CLOUD_BUILD_COMMIT \
  --env SCAFFOLD_CLOUD_BUILD_SUITE --env PGHOST="$postgres_name" \
  --env PGPASSWORD=postgres --env PGUSER=postgres --env ENVIRONMENT=test --env CI=true \
  --env PYTHONPATH=/workspace scaffold-cb-audit:local bash -seu <<'AUDIT'
git config --global --add safe.directory /workspace
test "$(git rev-parse HEAD)" = "$SCAFFOLD_CLOUD_BUILD_COMMIT"
python scratch/ci/install_verapdf.py --directory /tmp/scaffold-verapdf
export SCAFFOLD_VERAPDF=/tmp/scaffold-verapdf/installed/verapdf
"$SCAFFOLD_VERAPDF" --version
if [[ "$SCAFFOLD_CLOUD_BUILD_SUITE" != unit ]]; then
  npm --prefix src/frontend ci --ignore-scripts --no-audit --fund=false
fi

# CI gives each shard a clean database. Clone a migrated, seeded template here.
createdb scaffold_ci_template
export DATABASE_URL="postgresql+asyncpg://postgres:postgres@$PGHOST:5432/scaffold_ci_template"
(
  cd src/database/migrations
  alembic -x "sqlalchemy.url=postgresql+psycopg2://postgres:postgres@$PGHOST:5432/scaffold_ci_template" upgrade head
)
python src/database/seeds/seed_roles.py
python src/database/seeds/seed_standard_profiles.py
python src/database/seeds/seed_catalog_price_v2.py

suite="$SCAFFOLD_CLOUD_BUILD_SUITE"
receipts=/workspace/_cb_suite_receipts
audit_input=$(mktemp -d)
shard_status=0
for group in $(python -c 'from scratch.ci.cad_shards import GROUPS; import sys; print(*range(1, GROUPS[sys.argv[1]] + 1))' "$suite"); do
  database="scaffold_ci_$group"
  createdb --template=scaffold_ci_template "$database"
  export DATABASE_URL="postgresql+asyncpg://postgres:postgres@$PGHOST:5432/$database"
  receipt="$receipts/$suite-$group.json"
  python scratch/ci/cad_shards.py run --suite "$suite" --group "$group" \
    --output "$receipt" || shard_status=1
  if [[ -f "$receipt" ]]; then
    cp -- "$receipt" "$audit_input/"
  fi
  dropdb --force "$database"
done
python scratch/ci/cad_shards.py audit --suites "$suite" --directory "$audit_input" \
  --output "$receipts/audit.json"
exit "$shard_status"
AUDIT
