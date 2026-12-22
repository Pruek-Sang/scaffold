#!/usr/bin/env bash
# Manual, isolated website only. No migration job or active production credentials.
set -euo pipefail
[[ "$GITHUB_EVENT_NAME" == workflow_dispatch && "$GITHUB_REF" == refs/heads/main ]]
[[ "$GITHUB_REPOSITORY" == Pruek-Sang/scaffold && "$RUNNER_ENVIRONMENT" == github-hosted ]]
[[ "$RELEASE_MODE" == preview && "$AGY_TEST" == true && "$DEPLOY_PRODUCTION" == false ]]
[[ "$(git rev-parse HEAD)" == "$SOURCE_SHA" && "$SOURCE_SHA" == "$GITHUB_SHA" ]]
case "$1" in
  build)
    docker build -f Docker/Dockerfile.frontend-cloudrun --build-arg VITE_AGY_TEST=true \
      --build-arg VITE_SCAFFOLD_API_BASE_URL="$WEB_API_BASE_URL" -t scaffold-web-portal:preview . &
    web=$!
    docker build -f Docker/Dockerfile.backend --target production -t scaffold-gateway:preview . &
    gateway=$!
    docker build -f Docker/Dockerfile.rag --target production -t scaffold-rag:preview . &
    rag=$!
    wait "$web"
    wait "$gateway"
    wait "$rag"
    for service in scaffold-rag scaffold-gateway; do
      docker run --rm --network=none --entrypoint=python "$service:preview" -m pip check
    done
    docker run --rm -i --network=none --entrypoint=python scaffold-gateway:preview \
      - --smoke-catalog < src/deploy/cloudbuild/run_live_27_audit.py
    ;;
  publish)
    umask 077
    key=$(mktemp "$RUNNER_TEMP/agy.XXXXXX")
    trap 'rm -f "$key"' EXIT
    printf '%s' "$GCP_SA_KEY" > "$key"
    unset GCP_SA_KEY
    gcloud auth activate-service-account --key-file="$key" --project="$GCP_PROJECT_ID" --quiet \
      > "$RUNNER_TEMP/agy-auth.log" 2>&1
    gcloud auth configure-docker "${GCP_REGION}-docker.pkg.dev" --quiet
    python src/deploy/cloudbuild/preview.py > "$RUNNER_TEMP/agy-preview.log" 2>&1
    ;;
  *) exit 2 ;;
esac
