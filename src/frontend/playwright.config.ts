import { defineConfig, devices } from "@playwright/test";
import { fileURLToPath } from "node:url";
import path from "node:path";

const port = Number(process.env.PLAYWRIGHT_PORT ?? 3210);
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? `http://127.0.0.1:${port}`;
const liveApiUrl = process.env.LIVE_API_URL ?? "";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? "github" : "list",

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
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
    video: "retain-on-failure",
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
  ],
});
