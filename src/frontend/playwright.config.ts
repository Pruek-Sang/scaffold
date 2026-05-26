import { defineConfig, devices } from "@playwright/test";
import { fileURLToPath } from "node:url";
import path from "node:path";

const port = Number(process.env.PLAYWRIGHT_PORT ?? 3210);
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? `http://127.0.0.1:${port}`;
const liveApiUrl = process.env.LIVE_API_URL ?? "";

const isVisualGate = process.env.SCAFFOLD_VISUAL_LIVE_GATE === "1";
const isLive = process.env.SCAFFOLD_LIVE_E2E === "1";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: isVisualGate
    ? [
        ["list"],
        ["junit", { outputFile: "test-results/visual-junit.xml" }],
        ["json", { outputFile: "test-results/visual-results.json" }],
        ["html", { outputFolder: "playwright-report", open: "never" }],
      ]
    : process.env.CI
      ? "github"
      : "list",

  // Global test timeout — MUST exceed the longest assertion timeout used
  // in any test.  Live E2E tests need generous budgets for Cloud Run cold
  // starts (10–30s) and React hydration.
  timeout: 90_000,

  // Default assertion timeout (overridable per-assertion).
  expect: { timeout: 30_000 },

  // Navigation and action timeouts.
  use: {
    baseURL,
    navigationTimeout: 45_000,
    actionTimeout: 15_000,
    // Capture ALL artifacts for live E2E evidence (not just on-failure)
    screenshot: process.env.SCAFFOLD_LIVE_E2E === "1" ? "on" : "only-on-failure",
    trace: process.env.SCAFFOLD_LIVE_E2E === "1" ? "on" : "retain-on-failure",
    video: process.env.SCAFFOLD_LIVE_E2E === "1" ? "on" : "retain-on-failure",
    // Capture HAR for network evidence in live E2E
    ...(process.env.SCAFFOLD_LIVE_E2E === "1"
      ? { har: "e2e/evidence/live-e2e.har" }
      : {}),
  },

  // When running against a deployed backend (LIVE_API_URL set), pre-warm
  // Cloud Run to eliminate cold-start latency before tests begin.
  globalSetup: liveApiUrl
    ? path.resolve(path.dirname(fileURLToPath(import.meta.url)), "e2e/global-setup")
    : undefined,

  webServer: process.env.PLAYWRIGHT_BASE_URL
    ? undefined
    : {
        command: `npm run dev -- --host 127.0.0.1 --port ${port} --strictPort --mode e2e`,
        reuseExistingServer: !process.env.CI,
        timeout: 120_000,
        url: baseURL,
      },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "visual-desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
      testMatch: "**/live-visual.spec.ts",
    },
    {
      name: "visual-tablet",
      use: { ...devices["Desktop Chrome"], viewport: { width: 768, height: 1024 }, isMobile: true, hasTouch: true },
      testMatch: "**/live-visual.spec.ts",
    },
    {
      name: "visual-mobile",
      use: { ...devices["Pixel 5"], viewport: { width: 390, height: 844 } },
      testMatch: "**/live-visual.spec.ts",
    },
  ],
});
