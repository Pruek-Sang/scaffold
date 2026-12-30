#!/usr/bin/env bash
# Exercise the release nginx configuration against the existing CI build only.
set -euo pipefail
root="$PWD"
(cd src/frontend && node ../../Docker/precompress-web.mjs)
dist="$root/src/frontend/dist"
tmp="$(mktemp -d)"
id="$(docker run -d --rm -p 127.0.0.1::80 \
  -v "$root/Docker/nginx-cloudrun.conf:/etc/nginx/nginx.conf:ro" \
  -v "$dist:/usr/share/nginx/html:ro" nginx:1.25-alpine)"
trap 'docker stop "$id" >/dev/null 2>&1 || true' EXIT
url="http://$(docker port "$id" 80/tcp)"
curl -fsS --retry 10 --retry-all-errors --retry-delay 1 "$url/health" > /dev/null
curl -fsS -D "$tmp/spa" "$url/projects/test/documents" -o "$tmp/page"
cmp "$tmp/page" "$dist/index.html"
grep -qi '^Cache-Control: no-cache' "$tmp/spa"
if grep -qi 'immutable' "$tmp/spa"; then exit 1; fi
for ext in js css mjs; do
  packed="$(find "$dist/assets" -name "*.$ext.gz" -print -quit)"
  if [[ "$ext" = mjs && -z "$packed" ]]; then continue; fi
  test -n "$packed"
  raw="${packed%.gz}"
  asset="$url/${raw#"$dist"/}"
  curl -fsS -H 'Accept-Encoding: gzip' -H 'Via: 1.1 test' -D "$tmp/headers" "$asset" -o "$tmp/encoded"
  grep -qi '^Content-Encoding: gzip' "$tmp/headers"
  grep -qi '^Cache-Control: .*immutable' "$tmp/headers"
  grep -qi '^Vary: .*Accept-Encoding' "$tmp/headers"
  if [[ "$ext" = mjs ]]; then grep -qi '^Content-Type: application/javascript' "$tmp/headers"; fi
  cmp "$packed" "$tmp/encoded"
  gzip -dc "$tmp/encoded" | cmp - "$raw"
  curl -fsS -H 'Accept-Encoding: identity' "$asset" | cmp - "$raw"
  echo "Static delivery verified for ${raw##*/}"
done
