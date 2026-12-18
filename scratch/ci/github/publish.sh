#!/usr/bin/env bash
set -euo pipefail
[[ "$RELEASE_MODE" == deploy && "$DEPLOY_PRODUCTION" == true ]]
python src/deploy/cloudbuild/release.py gate
gcloud auth configure-docker "${GCP_REGION}-docker.pkg.dev" --quiet
export RELEASE_REGISTRY="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/scaffold"
items=(
  'scaffold-gateway-live:local scaffold-gateway'
  'scaffold-web-live:local scaffold-web-portal'
  'scaffold-rag-live:local scaffold-rag'
  'scaffold-migrate-live:local scaffold-migrate'
)
for item in "${items[@]}"; do
  source="${item%% *}"
  service="${item#* }"
  release_image="${RELEASE_REGISTRY}/${service}:${SOURCE_SHA}-${RELEASE_BUILD}"
  docker tag "$source" "$release_image"
  docker push "$release_image"
  docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$release_image" \
    | grep -F "${RELEASE_REGISTRY}/${service}@sha256:" > "_cb_live_report/${service}.digest"
  test "$(wc -l < "_cb_live_report/${service}.digest")" = 1
done


python src/deploy/cloudbuild/release.py release
