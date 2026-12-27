#!/usr/bin/env bash
# Run from src/frontend after npm ci on a GitHub-hosted runner.
set -euo pipefail
pw=./node_modules/.bin/playwright

# The minimal runner can launch Chromium without any Thai glyphs. Use the
# repository fonts for browser evidence, including runners without apt access.
font_dir="${XDG_DATA_HOME:-$HOME/.local/share}/fonts/scaffold"
install -d "$font_dir"
install -m 0644 ../backend/app/assets/fonts/Sarabun-{Regular,Bold}.ttf "$font_dir/"
if command -v fc-cache >/dev/null; then
  fc-cache -f "$font_dir"
fi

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
  const thai = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    ctx.font = '36px sans-serif'
    const glyph = letter => {
      ctx.clearRect(0, 0, canvas.width, canvas.height)
      ctx.fillText(letter, 8, 48)
      return canvas.toDataURL()
    }
    return new Set(['', 'ก', 'ข', 'ม'].map(glyph)).size === 4
  })
  if (!thai) throw new Error('Thai glyphs are missing or indistinguishable in browser evidence')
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
echo "Locked Chromium shell launched and rendered distinct Thai glyphs."
