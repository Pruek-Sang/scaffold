import { expect, request as playwrightRequest, test } from "@playwright/test";

const runLiveIntegration = process.env.SCAFFOLD_LIVE_E2E === "1";

let timestamp: string;
let authEmail: string;
let authPassword: string;

function expectReadableUiText(text: string): void {
  expect(text, "UI text must not contain Unicode replacement characters").not.toContain(
    "\uFFFD",
  );
  expect(text, "UI text must not contain raw question-mark mojibake").not.toMatch(
    /\?{4,}/,
  );
  expect(text, "UI text must not contain common UTF-8 mojibake markers").not.toMatch(
    /(à¸|Ã|โ€|๐|(?:เธ|เน){4,})/,
  );
}

test.beforeAll(() => {
  timestamp = Date.now().toString();
  authEmail = `e2e-live-${timestamp}@scaffold-ci.example.com`;
  authPassword = "E2eLive!2026";
});

/**
 * End-to-end live integration test for the deployed SCAFFOLD application.
 *
 * Navigation strategy (based on Claude Opus advisory):
 *   GCS static hosting does NOT serve index.html for SPA routes — it returns
 *   a raw XML 404 error page (NoSuchKey).  Only root "/" returns 200 OK.
 *
 *   We load root "/" once with waitUntil: "domcontentloaded" (NOT
 *   "networkidle" which waits for the React app's API calls to Cloud Run,
 *   causing cold-start timeouts).  Then we wait for user-visible state
 *   (the auth form) using web-first assertions.  All subsequent navigation
 *   uses React Router client-side links (Link / NavLink clicks).
 *
 *   Flow: root "/" → RequireAuth → /login → click "สร้างบัญชี" → /register
 *         → submit → dashboard → sidebar NavLinks → brief / catalog
 */
test.describe("SCAFFOLD live integration (deployed)", () => {
  test.skip(
    !runLiveIntegration,
    "Set SCAFFOLD_LIVE_E2E=1 and PLAYWRIGHT_BASE_URL to run no-mock deployed tests.",
  );

  test("register, login, brief chat, catalog search", async ({ page }) => {
    // ===================================================================
    // Step 0: Bootstrap SPA — load /index.html from GCS
    // ===================================================================
    // GCS static hosting does NOT serve index.html for root "/" — it
    // returns a raw XML bucket listing.  The WebsiteConfiguration
    // (gsutil web set) is not taking effect.  Explicitly request
    // /index.html instead, which returns the SPA's HTML shell (200 OK).
    // Use "domcontentloaded" — fires when HTML is parsed, which for an
    // SPA shell is essentially immediate.
    await page.goto("/index.html", { waitUntil: "domcontentloaded" });

    // RequireAuth calls refreshSession() which fails (no cookie → 401).
    // React Router Navigate fires → URL changes to /login → auth form renders.
    // Wait for the auth form to appear.  Use 60s assertion timeout to
    // accommodate Cloud Run cold starts (globalSetup pre-warms, but first
    // request may still be slow).  Global test timeout is 90s (config) so
    // this assertion has room to complete.
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 60_000,
    });

    // Diagnostic: verify we actually landed on /login (not stuck on /).
    // This assertion produces a clear failure message if the redirect
    // didn't happen, unlike "element not found" which is ambiguous.
    await expect(page).toHaveURL(/\/login(\?.*)?$/, { timeout: 5_000 });

    // ===================================================================
    // Step 1: Register — click "สร้างบัญชี" link on login page
    // ===================================================================

    // Click the "สร้างบัญชี" link (React Router <Link> → client-side /register)
    await page.getByRole("link", { name: /สร้างบัญชี/ }).click();

    // Wait for register form — name input has autoComplete="name" (unique)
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
    // Step 2: Create project through the deployed gateway API so
    //         brief/canvas/documents have a real project context.
    // ===================================================================
    const liveApiUrl = process.env.LIVE_API_URL;
    expect(
      liveApiUrl,
      "LIVE_API_URL must be set for live integration; otherwise this test is not proving backend wiring.",
    ).toBeTruthy();

    const projectName = `E2E Project ${timestamp}`;
    const projectCode = `E2E-${timestamp}`;

    const apiContext = await playwrightRequest.newContext({
      baseURL: liveApiUrl!,
      extraHTTPHeaders: { Accept: "application/json" },
    });
    let projectId: string | undefined;
    try {
      const loginResponse = await apiContext.post("/api/v1/auth/login", {
        data: { email: authEmail, password: authPassword },
      });
      expect(loginResponse.ok(), await loginResponse.text()).toBe(true);
      const loginBody = (await loginResponse.json()) as { access_token: string };
      const authHeaders = {
        Authorization: `Bearer ${loginBody.access_token}`,
      };

      const meResponse = await apiContext.get("/api/v1/me", {
        headers: authHeaders,
      });
      expect(meResponse.ok(), await meResponse.text()).toBe(true);
      const me = (await meResponse.json()) as { id: string };

      const projectResponse = await apiContext.post("/api/v1/projects", {
        data: {
          code: projectCode,
          name: projectName,
          owner_id: me.id,
        },
        headers: authHeaders,
      });
      expect(projectResponse.ok(), await projectResponse.text()).toBe(true);
      const projectBody = (await projectResponse.json()) as { id: string };
      projectId = projectBody.id;
    } finally {
      await apiContext.dispose();
    }

    expect(projectId).toBeDefined();
    console.log(
      `  [E2E] Created project ${projectCode} with ID ${projectId}`,
    );

    // ===================================================================
    // Step 3: Brief Mode — navigate directly to projects/:id/brief
    // ===================================================================

    // Navigate directly to the project's brief page (skips the project
    // picker since we already have a project and its ID).
    await page.goto(`/projects/${projectId}/brief`, {
      waitUntil: "domcontentloaded",
    });

    // Wait for Brief Mode page to render (sidebar label text)
    await expect(page.getByText("Brief Mode").first()).toBeVisible({
      timeout: 15_000,
    });

    // Assert the textarea with expected placeholder
    const textarea = page.locator(
      "textarea[placeholder*='พิมพ์รายละเอียดอาคาร']",
    );
    await expect(textarea).toBeVisible({ timeout: 10_000 });

    // Type the full golden brief query.
    await textarea.fill(
      "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน",
    );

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
    expectReadableUiText(await page.locator("body").innerText());

    // ===================================================================
    // Step 4: Catalog — navigate via sidebar NavLink
    // ===================================================================

    // Attach console error listener BEFORE navigating
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });

    // Open sidebar via hot-zone, then click Catalog NavLink
    await page.locator('.sidebar-hot-zone').hover();
    await page.locator('a[href="/catalog"]').first().waitFor({ state: 'visible', timeout: 5_000 });
    await page.locator('a[href="/catalog"]').first().click();

    // Wait for the search input to appear (use .first() — sidebar renders
    // duplicate elements, causing strict mode violation with 2+ matches)
    const searchInput = page.locator(
      "input[type='search'], input[placeholder*='ค้นหา']",
    ).first();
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
