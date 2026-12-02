#!/usr/bin/env bash
set -euo pipefail

if [[ ! "$GITHUB_SHA" =~ ^[a-f0-9]{40}$ || "$(git rev-parse HEAD)" != "$GITHUB_SHA" ]]; then
  echo "::error::Gateway checkout differs from the CD commit."
  exit 1
fi

context_dir=$(mktemp -d "$RUNNER_TEMP/scaffold-gateway.XXXXXXXX")
if [[ "$context_dir" != "$RUNNER_TEMP"/scaffold-gateway.* ]]; then
  echo "::error::Unexpected gateway build context path."
  exit 1
fi
trap 'rm -rf -- "$context_dir"' EXIT

# Archive the production Dockerfile inputs from Git so credentials and local
# runner files cannot enter the Cloud Build source upload.
git archive "$GITHUB_SHA" -- .dockerignore Docker/Dockerfile.backend \
  src/backend/app src/backend/main.py src/backend/requirements.txt \
  src/ai src/shared/utils/site_dimensions.py |
  tar -xf - -C "$context_dir"

image_ref="$GATEWAY_IMAGE:$GITHUB_SHA"
cloud_scope=(--project="$GCP_PROJECT_ID" --region="$GCP_REGION" --quiet)
printf '### Gateway Cloud Build\n\n- Commit `%s`\n' "$GITHUB_SHA" >> "$GITHUB_STEP_SUMMARY"
if ! build_id=$(gcloud builds submit "$context_dir" "${cloud_scope[@]}" \
  --config=src/deploy/docker/cloudbuild-gateway.yaml \
  --ignore-file=/dev/null \
  --substitutions="_IMAGE=$GATEWAY_IMAGE,_REVISION=$GITHUB_SHA,_SOURCE_URL=https://github.com/$GITHUB_REPOSITORY" \
  --async --format='value(id)'); then
  printf -- '- Submission failed. See the step log.\n' >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi
if [[ ! "$build_id" =~ ^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$ ]]; then
  echo "::error::Cloud Build did not return a valid build ID."
  exit 1
fi
build_url="https://console.cloud.google.com/cloud-build/builds;region=$GCP_REGION/$build_id?project=$GCP_PROJECT_ID"
printf -- '- Build [`%s`](%s)\n' "$build_id" "$build_url" >> "$GITHUB_STEP_SUMMARY"
printf 'Gateway Cloud Build %s\n' "$build_url"

previous_status=
while :; do
  if ! result=$(gcloud builds describe "$build_id" "${cloud_scope[@]}" --format=json); then
    printf -- '- Could not read the final Cloud Build status.\n' >> "$GITHUB_STEP_SUMMARY"
    exit 1
  fi
  status=$(jq -er '.status' <<< "$result")
  if [[ "$status" != "$previous_status" ]]; then
    printf 'Cloud Build %s status %s\n' "$build_id" "$status"
    previous_status=$status
  fi
  case "$status" in
    PENDING|QUEUED|WORKING) sleep 10 ;;
    SUCCESS) break ;;
    *)
      printf -- '- Cloud Build status `%s`\n' "$status" >> "$GITHUB_STEP_SUMMARY"
      echo "::error::Gateway Cloud Build did not succeed. See the linked build for logs."
      exit 1
      ;;
  esac
done
printf -- '- Cloud Build status `%s`\n' "$status" >> "$GITHUB_STEP_SUMMARY"

if ! digest=$(jq -er --arg image "$image_ref" '
  [.results.images[]? | select(.name == $image) | .digest]
  | select(length == 1) | .[0]' <<< "$result") ||
  [[ ! "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]; then
  echo "::error::Cloud Build did not publish a valid digest for the commit-tagged gateway image."
  printf -- '- Commit-tagged image digest missing or invalid.\n' >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi
printf -- '- Published image `%s@%s`\n' "$GATEWAY_IMAGE" "$digest" >> "$GITHUB_STEP_SUMMARY"

# Keep the pre-existing branch/production aliases on the same registry digest.
while IFS= read -r tag; do
  if [[ -z "$tag" || "$tag" == "$image_ref" ]]; then
    continue
  fi
  gcloud artifacts docker tags add "$GATEWAY_IMAGE@$digest" "$tag" --project="$GCP_PROJECT_ID" --quiet
done <<< "$GATEWAY_TAGS"

printf 'digest=%s\n' "$digest" >> "$GITHUB_OUTPUT"
