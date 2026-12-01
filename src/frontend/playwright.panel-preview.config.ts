import { defineConfig } from "@playwright/test";
import reportSource from "./playwright.report-source.config";

export default defineConfig(reportSource, { testMatch: "panel-preview.e2e.ts" });
