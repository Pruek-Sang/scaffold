#!/usr/bin/env bash
# Run from src/frontend after npm ci on a GitHub-hosted runner.
set -euo pipefail
pw=./node_modules/.bin/playwright
if ! "$pw" install --with-deps --only-shell chromium; then
  # An unrelated apt feed can reject apt update before Chromium is downloaded.
  # Keep apt signature checks intact. Only use libraries already on this runner.
  echo "::warning::Browser setup failed. Checking the locked Chromium shell against runner libraries."
  "$pw" install --only-shell chromium
  node --input-type=module <<'JS'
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
fi
