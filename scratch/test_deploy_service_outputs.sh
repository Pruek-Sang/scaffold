#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

cat > "${TMP_DIR}/gcloud" <<'MOCK_GCLOUD'
#!/usr/bin/env bash
set -euo pipefail

if [ "$1 $2 $3" = "run services describe" ]; then
  for arg in "$@"; do
    case "${arg}" in
      --format=value\(status.url\))
        echo "https://svc.example.test"
        exit 0
        ;;
      --format=value\(status.traffic\[0\].revisionName\))
        echo "mock previous lookup failure" >&2
        exit 1
        ;;
    esac
  done
fi

if [ "$1 $2 $3" = "run deploy svc" ]; then
  echo "mock deploy failure" >&2
  exit 42
fi

echo "unexpected gcloud call: $*" >&2
exit 99
MOCK_GCLOUD
chmod +x "${TMP_DIR}/gcloud"

OUTPUT_FILE="${TMP_DIR}/github-output.txt"
set +e
PATH="${TMP_DIR}:${PATH}" GITHUB_OUTPUT="${OUTPUT_FILE}" \
  bash "${ROOT_DIR}/src/deploy/infra/deploy_service.sh" \
    --service=svc \
    --image=registry.example.test/project/repo/svc:test \
    --region=test-region \
    --project=test-project \
    --canary \
    --canary-percent=10 \
    -- \
    --allow-unauthenticated >/tmp/deploy-service-test.out 2>/tmp/deploy-service-test.err
STATUS=$?
set -e

if [ "${STATUS}" -ne 42 ]; then
  echo "expected deploy script to preserve gcloud deploy exit 42, got ${STATUS}" >&2
  cat /tmp/deploy-service-test.out >&2 || true
  cat /tmp/deploy-service-test.err >&2 || true
  exit 1
fi

if ! grep -qx 'prev_revision=' "${OUTPUT_FILE}"; then
  echo "expected empty prev_revision output, got:" >&2
  cat "${OUTPUT_FILE}" >&2
  exit 1
fi

if grep -q 'mock previous lookup failure' "${OUTPUT_FILE}"; then
  echo "stderr from failed previous revision lookup leaked into GITHUB_OUTPUT" >&2
  cat "${OUTPUT_FILE}" >&2
  exit 1
fi

if ! grep -qx 'deploy_url=https://svc.example.test' "${OUTPUT_FILE}"; then
  echo "expected clean deploy_url output, got:" >&2
  cat "${OUTPUT_FILE}" >&2
  exit 1
fi

echo "deploy_service early output stderr guard passed"

SUCCESS_TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}" "${SUCCESS_TMP_DIR}"' EXIT
URL_CALLS_FILE="${SUCCESS_TMP_DIR}/url-calls"
printf '0' > "${URL_CALLS_FILE}"

cat > "${SUCCESS_TMP_DIR}/gcloud" <<'SUCCESS_GCLOUD'
#!/usr/bin/env bash
set -euo pipefail

if [ "$1 $2 $3" = "run services describe" ]; then
  for arg in "$@"; do
    case "${arg}" in
      --format=value\(status.url\))
        count=$(cat "${URL_CALLS_FILE}")
        count=$((count + 1))
        printf '%s' "${count}" > "${URL_CALLS_FILE}"
        if [ "${count}" -eq 1 ]; then
          echo "https://pre.example.test"
        else
          echo "https://post.example.test"
        fi
        exit 0
        ;;
      --format=value\(status.traffic\[0\].revisionName\))
        echo "svc-prev"
        exit 0
        ;;
    esac
  done
fi

if [ "$1 $2 $3" = "run deploy svc" ]; then
  exit 0
fi

if [ "$1 $2 $3" = "run revisions list" ]; then
  echo "svc-new"
  exit 0
fi

if [ "$1 $2 $3" = "run services update-traffic" ]; then
  exit 0
fi

echo "unexpected gcloud call: $*" >&2
exit 99
SUCCESS_GCLOUD
chmod +x "${SUCCESS_TMP_DIR}/gcloud"

SUCCESS_OUTPUT_FILE="${SUCCESS_TMP_DIR}/github-output.txt"
PATH="${SUCCESS_TMP_DIR}:${PATH}" GITHUB_OUTPUT="${SUCCESS_OUTPUT_FILE}" URL_CALLS_FILE="${URL_CALLS_FILE}" \
  bash "${ROOT_DIR}/src/deploy/infra/deploy_service.sh" \
    --service=svc \
    --image=registry.example.test/project/repo/svc:test \
    --region=test-region \
    --project=test-project \
    --canary \
    --canary-percent=10 \
    -- \
    --allow-unauthenticated >/tmp/deploy-service-success-test.out 2>/tmp/deploy-service-success-test.err

if ! grep -qx 'prev_revision=svc-prev' "${SUCCESS_OUTPUT_FILE}"; then
  echo "expected final prev_revision=svc-prev, got:" >&2
  cat "${SUCCESS_OUTPUT_FILE}" >&2
  exit 1
fi

if ! grep -qx 'new_revision=svc-new' "${SUCCESS_OUTPUT_FILE}"; then
  echo "expected final new_revision=svc-new, got:" >&2
  cat "${SUCCESS_OUTPUT_FILE}" >&2
  exit 1
fi

if ! grep -qx 'deploy_url=https://post.example.test' "${SUCCESS_OUTPUT_FILE}"; then
  echo "expected final deploy_url to be refreshed after deploy, got:" >&2
  cat "${SUCCESS_OUTPUT_FILE}" >&2
  exit 1
fi

if grep -q 'https://pre.example.test' "${SUCCESS_OUTPUT_FILE}"; then
  echo "pre-deploy URL leaked into final successful outputs" >&2
  cat "${SUCCESS_OUTPUT_FILE}" >&2
  exit 1
fi

if [ "$(cat "${URL_CALLS_FILE}")" -lt 2 ]; then
  echo "expected service URL to be queried before and after deploy" >&2
  exit 1
fi

echo "deploy_service success output refresh guard passed"
