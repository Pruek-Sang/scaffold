import { expect, test } from "@playwright/test";

let timestamp: string;
let authEmail: string;
let authPassword: string;

test.beforeAll(() => {
  timestamp = Date.now().toString();
  authEmail = `e2e-live-${timestamp}@scaffold-ci.example.com`;
  authPassword = "E2eLive!2026";
});

/**
 * End-to-end live integration test for the deployed SCAFFOLD application.
 *
 * Navigation strategy:
 *   GCS static hosting does NOT serve index.html for SPA routes — it returns
 *   a raw XML 404 error page (NoSuchKey).  This means page.goto("/register"),
 *   page.goto("/brief"), etc. will load an XML error, NOT the React SPA.
 *
 *   To avoid this, we ONLY load root "/" (which GCS always serves as 200 OK
 *   + index.html) and then use React Router's client-side navigation for ALL
 *   subsequent page transitions: clicking <Link> elements or sidebar
 *   <NavLink> components.
 *
 *   Flow: root "/" → RequireAuth → /login → click "สร้างบัญชี" → /register
 *         → submit → dashboard → sidebar links → brief / catalog
 */
test.describe("SCAFFOLD live integration (deployed)", () => {
  // Live E2E runs against deployed Cloud Run + GCS — needs generous timeout
  // to account for Cloud Run cold starts and CDN latency.
  test("register, login, brief chat, catalog search", { timeout: 180_000 }, async ({ page }) => {
    // ===================================================================
    // Step 0: Bootstrap SPA — load root "/" (guaranteed 200 from GCS)
    // ===================================================================
    // Use waitUntil: "load" (not "networkidle") to avoid waiting for the
    // React app's API call to /auth/refresh, which can take 10-30s on a
    // Cloud Run cold start.  We wait for the auth form separately below.
    await page.goto("/", { waitUntil: "load" });

    // Wait for the auth page to render.  RequireAuth calls refreshSession()
    // which fails (no cookie → 401) and redirects to /login via React Router.
    // The login form has input[type="email"] which is present on both login
    // and register forms.  Generous timeout to account for Cloud Run latency.
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 60_000,
    });

    // ===================================================================
    // Step 1: Register — click "สร้างบัญชี" link on login page
    // ===================================================================

    // Click the "สร้างบัญชี" link (React Router <Link> → client-side to /register)
    await page.getByRole("link", { name: /สร้างบัญชี/ }).click();

    // Wait for register form — name input has autoComplete="name" (unique to register)
    await expect(page.locator('input[autocomplete="name"]')).toBeVisible({
      timeout: 15_000,
    });

    // Fill registration form
    await page.locator('input[autocomplete="name"]').fill(`E2E Live ${timestamp}`);
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);

    // Submit
    await page.locator('button[type="submit"]').click();

    // Wait for redirect to dashboard — user display name should appear
    await expect(page.getByText("E2E Live").first()).toBeVisible({
      timeout: 30_000,
    });

    // ===================================================================
    // Step 2: Brief Mode — navigate via sidebar NavLink
    // ===================================================================

    // The sidebar auto-hides.  Hover over the sidebar area to reveal it,
    // then click the "Brief Mode" NavLink.
    // NavLink renders as <a href="/brief"> — force: true bypasses visibility.
    await page.locator('a[href="/brief"]').click({ force: true });

    // Wait for Brief Mode page to render (sidebar label text)
    await expect(page.getByText("Brief Mode").first()).toBeVisible({
      timeout: 15_000,
    });

    // Assert the textarea with expected placeholder
    const textarea = page.locator(
      "textarea[placeholder*='พิมพ์รายละเอียดอาคาร']",
    );
    await expect(textarea).toBeVisible({ timeout: 10_000 });

    // Type a brief query
    await textarea.fill("บ้าน 2 ชั้น 3 ห้องนอน");

    // Click the send button (lucide Send icon)
    const sendButton = page
      .locator("button")
      .filter({ has: page.locator("svg.lucide-send") });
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

    // ===================================================================
    // Step 3: Catalog — navigate via sidebar NavLink
    // ===================================================================

    // Attach console error listener BEFORE navigating
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });

    // Click sidebar NavLink to Catalog (client-side navigation)
    await page.locator('a[href="/catalog"]').click({ force: true });

    // Wait for the search input to appear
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
    await expect(
      page.getByText("ไม่สามารถโหลด").first(),
    ).not.toBeVisible({ timeout: 2_000 });
    await expect(page.getByText("error").first()).not.toBeVisible({
      timeout: 2_000,
    });

    // Assert the catalog section is present
    await expect(page.locator("[class*='catalog']").first()).toBeVisible();
  });
});
