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
 */
async function go(page: Page, path: string): Promise<void> {
  await page.goto(path, { waitUntil: "networkidle" });
}

test.describe("SCAFFOLD live integration (deployed)", () => {
  test("register, login, brief chat, catalog search", async ({ page }) => {
    // ===== Step 1: Register =====
    await go(page, "/register");

    await expect(
      page.getByRole("heading", { name: "สร้างบัญชี workspace" }),
    ).toBeVisible({ timeout: 15_000 });

    const displayName = `E2E Live ${timestamp}`;

    await page.getByLabel("ชื่อที่แสดง").fill(displayName);
    await page.getByLabel("อีเมล").fill(authEmail);
    await page.getByLabel("รหัสผ่าน").fill(authPassword);

    await page.getByRole("button", { name: "สร้างบัญชีและเข้าใช้งาน" }).click();

    // Wait for redirect to dashboard
    await expect(page.getByLabel("SCAFFOLD")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText("E2E Live").first()).toBeVisible();

    // ===== Step 2: Brief Mode =====
    await go(page, "/brief");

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
