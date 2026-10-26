import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.PLAYWRIGHT_BASE_URL;
if (!baseURL || !process.env.LIVE_API_URL) {
  throw new Error("Report-source E2E requires actual PLAYWRIGHT_BASE_URL and LIVE_API_URL; no mock fallback.");
}

export default defineConfig({
  testDir: "./e2e",
  testMatch: "report-source.e2e.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  timeout: 240_000,
  expect: { timeout: 30_000 },
  outputDir: process.env.REPORT_SOURCE_OUTPUT_DIR ?? "test-results/report-source",
  reporter: [["list"], ["junit", { outputFile: process.env.REPORT_SOURCE_JUNIT ?? "test-results/report-source.xml" }]],
  use: {
    ...devices["Desktop Chrome"],
    baseURL,
    viewport: { width: 1440, height: 1000 },
    screenshot: "only-on-failure",
    trace: "off",
    video: "off",
    navigationTimeout: 45_000,
    actionTimeout: 20_000,
  },
});
