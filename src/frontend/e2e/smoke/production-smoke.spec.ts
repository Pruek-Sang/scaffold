/**
 * Frontend Production Smoke — verifies the deployed UI loads + critical elements exist.
 * Fast. Runs after deploy. < 30 seconds.
 *
 * Gate: SCAFFOLD_SMOKE=1 env must be set.
 * No mocks. Real deployed frontend.
 *
 * Reference: SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md §5.4
 */

import { expect, test } from "@playwright/test";

const SMOKE = process.env.SCAFFOLD_SMOKE === "1";
test.skip(!SMOKE, "Smoke disabled — set SCAFFOLD_SMOKE=1");

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || "https://scaffold-gateway-rc5mtgajza-as.a.run.app";

test.describe("Production Smoke — Frontend", () => {
  test("homepage loads without server error", async ({ page }) => {
    const response = await page.goto(BASE_URL, { waitUntil: "networkidle", timeout: 30000 });

    // Must not be a server error
    expect(response?.status()).toBeLessThan(500);

    // Page must have meaningful content — not blank, not XML bucket listing
    const body = await page.locator("body").textContent();
    expect(body).toBeTruthy();
    expect(body!.length).toBeGreaterThan(50);

    // Must not be an XML bucket listing (Cloud Storage fallback)
    const isXmlListing = body!.includes("<ListBucketResult>");
    expect(isXmlListing).toBe(false);
  });

  test("login page renders critical form elements", async ({ page }) => {
    await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle", timeout: 30000 });

    // Login form must have email and password inputs
    await expect(page.locator('input[name="email"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('input[name="password"]')).toBeVisible();
    await expect(page.locator('button[type="submit"]')).toBeVisible();
  });

  test("no JavaScript crash on page load", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));

    await page.goto(BASE_URL, { waitUntil: "networkidle", timeout: 30000 });

    expect(errors, `JS errors on load: ${errors.join("; ")}`).toHaveLength(0);
  });
});
