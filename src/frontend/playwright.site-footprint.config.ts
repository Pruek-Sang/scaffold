import { defineConfig } from "@playwright/test";
import reportSource from "./playwright.report-source.config";

export default defineConfig(reportSource, {
  testMatch: "site-footprint.e2e.ts",
  timeout: 240_000,
});
