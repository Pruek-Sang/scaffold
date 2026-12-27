#!/usr/bin/env bash
# Run from src/frontend after npm ci on a GitHub-hosted runner.
set -euo pipefail
pw=./node_modules/.bin/playwright

# Hosted runners often have the libraries already. An apt mirror can hang
# before Playwright downloads its pinned browser, so try the shell first.
timeout --kill-after=15s 5m "$pw" install --only-shell chromium
check_chromium() {
  timeout --kill-after=5s 1m node --input-type=module <<'JS'
import { chromium } from '@playwright/test'
const browser = await chromium.launch({ headless: true })
try {
  const page = await browser.newPage()
  await page.setContent('<p>Chromium ready</p>')
  if (await page.locator('p').textContent() !== 'Chromium ready') process.exitCode = 1
} finally {
  await browser.close()
}
JS
}

if ! check_chromium; then
  echo "::warning::Chromium could not launch. Installing system libraries with a bounded wait."
  timeout --kill-after=15s 3m "$pw" install-deps chromium
  check_chromium
fi
echo "Locked Chromium shell launched and rendered the readiness page."
