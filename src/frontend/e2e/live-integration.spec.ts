import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

let timestamp: string;
let authEmail: string;
let authPassword: string;

test.beforeAll(() => {
  timestamp = Date.now().toString();
  authEmail = `e2e-live-${timestamp}@scaffold-ci.example.com`;
  authPassword = "E2eLive!2026";
});

/**
 * Helper: navigate to a path using the baseURL from playwright config.
 * The baseURL is set via PLAYWRIGHT_BASE_URL env var (the deployed GCS URL).
 *
 * GCS static hosting returns 404 for SPA routes (/register, /brief, etc.)
 * because there is no actual object at that path — only index.html exists.
 * The 404 fallback serves index.html but with HTTP 404 status, which can
 * cause Playwright's default navigation to fail. We use waitUntil: "commit"
 * to avoid aborting on non-200 status codes, then let React Router handle
 * the route client-side.
 */
async function go(page: Page, path: string): Promise<void> {
  await page.goto(path, { waitUntil: "commit" });
}

test.describe("SCAFFOLD live integration (deployed)", () => {
  test("register, login, brief chat, catalog search", async ({ page }) => {
    // ===== Step 0: Bootstrap SPA — load root first so GCS serves 200 =====
    await page.goto("/", { waitUntil: "networkidle" });
    // Wait for the React app to boot (brand mark or any element)
    await expect(page.locator("body")).not.toBeEmpty({ timeout: 20_000 });

    // ===== Step 1: Register =====
    // After root load, RequireAuth calls refreshSession (no session → 401).
    // With retry:false the redirect to /login is fast.  Wait for the URL
    // to change (React Router Navigate), then navigate to /register.
    await page.waitForURL(
      (url) => url.pathname === "/login",
      { timeout: 20_000 },
    );

    // Click the "สร้างบัญชี" link (client-side React Router navigation)
    await page.getByRole("link", { name: /สร้างบัญชี/ }).click();
    await page.waitForURL(
      (url) => url.pathname === "/register",
      { timeout: 10_000 },
    );

    // Fill the registration form using stable HTML attributes
    await page.locator('input[autocomplete="name"]').fill(`E2E Live ${timestamp}`);
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);

    // Submit registration
    await page.locator('button[type="submit"]').click();

    // Wait for redirect to dashboard (authenticated workspace)
    await page.waitForURL(
      (url) => url.pathname === "/",
      { timeout: 20_000 },
    );
    await expect(page.getByText("E2E Live").first()).toBeVisible();

    // ===== Step 2: Brief Mode =====
    // Use client-side navigation by clicking the sidebar link instead of goto
    await page.click('a[href="/brief"]');
    await page.waitForLoadState("domcontentloaded");

    // Wait for "Brief Mode" eyebrow text (visible label above the heading)
    await expect(
      page.getByText("Brief Mode").first(),
    ).toBeVisible({ timeout: 15_000 });

    // Assert the textarea with expected placeholder
    const textarea = page.locator(
      "textarea[placeholder*='พิมพ์รายละเอียดอาคาร']",
    );
    await expect(textarea).toBeVisible();

    // Type a brief query
    await textarea.fill("บ้าน 2 ชั้น 3 ห้องนอน");

    // Click the send button (lucide Send icon)
    const sendButton = page.locator("button").filter({ has: page.locator("svg.lucide-send") });
    if (await sendButton.isVisible()) {
      await sendButton.click();
    } else {
      // Fallback: press Enter
      await textarea.press("Enter");
    }

    // Wait for a response (chat bubble or property badge)
    const chatBubble = page.locator(
      "[class*='chat-bubble'], [class*='message'], [class*='PropertyBadge']",
    );
    await expect(chatBubble.first()).toBeVisible({ timeout: 30_000 });

    // ===== Step 3: Catalog =====
    // Attach console error listener BEFORE navigating
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });

    await go(page, "/catalog");

    // Wait for the page to render after SPA navigation
    await page.waitForLoadState("domcontentloaded");

    // Wait for the search input
    const searchInput = page.locator(
      "input[type='search'], input[placeholder*='ค้นหา']",
    );
    await expect(searchInput).toBeVisible({ timeout: 15_000 });

    // Type "ปูน" in the search
    await searchInput.fill("ปูน");

    // Wait a brief moment for client-side filter
    await page.waitForTimeout(1_000);

    // Assert no JS errors
    expect(consoleErrors.length).toBe(0);

    // Assert the page didn't crash (no error text visible)
    await expect(page.getByText("ไม่สามารถโหลด").first()).not.toBeVisible({
      timeout: 2_000,
    });
    await expect(page.getByText("error").first()).not.toBeVisible({
      timeout: 2_000,
    });

    // Assert the catalog section is present
    await expect(page.locator("[class*='catalog']").first()).toBeVisible();
  });
});
