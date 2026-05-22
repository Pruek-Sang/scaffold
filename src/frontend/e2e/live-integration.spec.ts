import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Page,
  type TestInfo,
} from "@playwright/test";
import { promises as fs } from "node:fs";
import readXlsxFile from "read-excel-file/node";

const runLiveIntegration = process.env.SCAFFOLD_LIVE_E2E === "1";
const thaiGoldenBrief =
  "\u0e1a\u0e49\u0e32\u0e19 2 \u0e0a\u0e31\u0e49\u0e19 3 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 2 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33 \u0e17\u0e35\u0e48\u0e14\u0e34\u0e19 50 \u0e15\u0e23.\u0e27. \u0e2b\u0e31\u0e19\u0e2b\u0e19\u0e49\u0e32\u0e17\u0e34\u0e28\u0e40\u0e2b\u0e19\u0e37\u0e2d \u0e07\u0e1a 2.5 \u0e25\u0e49\u0e32\u0e19 \u0e2d\u0e22\u0e39\u0e48 4 \u0e04\u0e19 \u0e08\u0e2d\u0e14\u0e23\u0e16 1 \u0e04\u0e31\u0e19";

let timestamp: string;
let authEmail: string;
let authPassword: string;

type BriefTurnBody = {
  citations: unknown[];
  mapping: Record<string, unknown>;
  project_id: string;
  response_text: string;
  spec_generated: boolean;
  spec_id: string | null;
};

type DesignRunBody = {
  id: string;
  status: string;
};

type ExportBody = {
  id: string;
  document_code?: string;
  doc_code?: string;
};

function apiPath(url: string): string {
  return new URL(url).pathname;
}

function expectReadableText(text: string, label: string): void {
  expect(text, `${label} must not contain Unicode replacement characters`).not.toContain(
    "\uFFFD",
  );
  expect(text, `${label} must not contain question-mark mojibake`).not.toMatch(
    /\?{4,}/,
  );
  expect(text, `${label} must not contain common UTF-8 mojibake markers`).not.toMatch(
    /(\u00e0\u00b8|\u00c3|\u0e42\u20ac|\u0e50\u009f|(?:\u0e40\u0e18|\u0e40\u0e19){4,})/,
  );
}

async function expectXlsxParses(
  bytes: Buffer,
  label: string,
  testInfo: TestInfo,
): Promise<void> {
  const filePath = testInfo.outputPath(`${label}.xlsx`);
  await fs.writeFile(filePath, bytes);
  const rows = await readXlsxFile(filePath);
  expect(rows.length, `${label} XLSX parser must read at least one row`).toBeGreaterThan(0);
  const flattened = rows.flat().map((cell) => String(cell ?? "")).join("\n");
  expectReadableText(flattened, `${label} parsed XLSX text`);
}

function expectPdfStructureParses(bytes: Buffer, label: string): void {
  const text = bytes.toString("latin1");
  expect(text.startsWith("%PDF"), `${label} must start with PDF header`).toBe(true);
  expect(text.includes("%%EOF"), `${label} must contain PDF EOF marker`).toBe(true);
  expect(text, `${label} must contain at least one page object`).toMatch(/\/Type\s*\/Page\b/);
  expectReadableText(text.slice(0, 4096), `${label} PDF header/body sample`);
}

function expectDxfStructureParses(bytes: Buffer, label: string): void {
  const text = bytes.toString("utf-8");
  expect(text, `${label} must contain DXF SECTION records`).toMatch(/\bSECTION\b/);
  expect(text, `${label} must contain DXF ENTITIES or TABLES section`).toMatch(/\b(ENTITIES|TABLES)\b/);
  expect(text, `${label} must terminate with EOF`).toMatch(/\bEOF\b/);
  expectReadableText(text.slice(0, 4096), `${label} parsed DXF text`);
}

function unwrapMappingValue(value: unknown): unknown {
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    if (record._missing === true) {
      return null;
    }
    if ("value" in record) {
      return record.value;
    }
  }
  return value;
}

function lookupMappingValue(mapping: Record<string, unknown>, path: string): unknown {
  let current: unknown = mapping;
  for (const part of path.split(".")) {
    if (current && typeof current === "object" && part in current) {
      current = (current as Record<string, unknown>)[part];
    } else {
      return null;
    }
  }
  return unwrapMappingValue(current);
}

function expectNumericMapping(
  mapping: Record<string, unknown>,
  path: string,
  expected: number,
): void {
  const raw = lookupMappingValue(mapping, path);
  expect(raw, `${path} must exist in live brief mapping`).not.toBeNull();
  expect(Number(raw), `${path} must equal ${expected}`).toBe(expected);
}

function expectGoldenBriefMapping(mapping: Record<string, unknown>): void {
  expectNumericMapping(mapping, "program.floor_count", 2);
  expectNumericMapping(mapping, "program.bedroom_count", 3);
  expectNumericMapping(mapping, "program.bathroom_count", 2);
  expectNumericMapping(mapping, "site.land_area_sqw", 50);
  expectNumericMapping(mapping, "program.occupant_count", 4);
  expectNumericMapping(mapping, "program.parking_count", 1);
  const budget =
    lookupMappingValue(mapping, "program.budget_million_thb") ??
    lookupMappingValue(mapping, "budget_million_thb") ??
    lookupMappingValue(mapping, "budget.million_thb");
  expect(Number(budget), "budget must equal 2.5M THB").toBe(2.5);
  const orientation = lookupMappingValue(mapping, "site.front_orientation");
  expect(String(orientation).toLowerCase()).toContain("north");
}

async function attachScreenshot(
  page: Page,
  testInfo: TestInfo,
  name: string,
): Promise<void> {
  await testInfo.attach(name, {
    body: await page.screenshot({ fullPage: true }),
    contentType: "image/png",
  });
}

async function createApiContext(): Promise<APIRequestContext> {
  const liveApiUrl = process.env.LIVE_API_URL;
  expect(
    liveApiUrl,
    "LIVE_API_URL must be set; otherwise this test is not proving deployed gateway wiring.",
  ).toBeTruthy();

  return playwrightRequest.newContext({
    baseURL: liveApiUrl!,
    extraHTTPHeaders: { Accept: "application/json" },
  });
}

test.beforeAll(() => {
  timestamp = Date.now().toString();
  authEmail = `e2e-live-${timestamp}@scaffold-ci.example.com`;
  authPassword = "E2eLive!2026";
});

test.describe("SCAFFOLD live integration (deployed)", () => {
  test.skip(
    !runLiveIntegration,
    "Set SCAFFOLD_LIVE_E2E=1 and PLAYWRIGHT_BASE_URL to run no-mock deployed tests.",
  );

  test("frontend drives brief, canvas, and documents against deployed APIs", async ({
    page,
  }, testInfo) => {
    test.setTimeout(720_000); // 12 min — 120s initial wait + 4×65s retries + API calls + Cloud Run cold starts
    const apiCalls: string[] = [];
    const consoleErrors: string[] = [];
    page.on("request", (request) => {
      const path = apiPath(request.url());
      if (path.includes("/api/v1/")) {
        apiCalls.push(`${request.method()} ${path}`);
      }
    });
    page.on("console", (msg) => {
      if (msg.type() === "error" || msg.type() === "warning") {
        consoleErrors.push(`[${msg.type()}] ${msg.text()}`);
      }
    });
    page.on("pageerror", (error) => {
      consoleErrors.push(`[pageerror] ${error.message}\n${error.stack ?? ""}`);
    });

    const rootResponse = await page.goto("/", { waitUntil: "domcontentloaded" });
    expect(rootResponse?.ok(), "deployed frontend root must return 2xx").toBe(true);
    expect(
      rootResponse?.headers()["content-type"]?.toLowerCase() ?? "",
      "frontend root must serve HTML, not XML bucket listing",
    ).toContain("text/html");
    await expect(page.locator("text=ListBucketResult")).toHaveCount(0);

    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 60_000,
    });
    await expect(page).toHaveURL(/\/login(\?.*)?$/, { timeout: 10_000 });

    await page.goto("/register", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[autocomplete="name"]')).toBeVisible({
      timeout: 15_000,
    });
    // Rate-limit-aware registration loop (backend enforces 10 registrations/min).
    // CRITICAL: slowapi hit() increments counter even on 429 responses, so
    // every failed retry CONSUMES a slot. We must wait for the full 60s
    // sliding window to expire between retries to avoid self-reinforcing
    // saturation (each retry adds to the count, making recovery impossible).
    // Strategy: initial 120s wait + up to 4 attempts with 65s fixed backoff
    // (65s > 60s sliding window, guaranteeing window reset between retries).
    await page.waitForTimeout(120_000);
    let registrationOk = false;
    for (let regAttempt = 0; regAttempt < 4; regAttempt++) {
      // Re-navigate to get fresh form state
      await page.goto("/register", { waitUntil: "domcontentloaded" });
      await expect(page.locator('input[autocomplete="name"]')).toBeVisible({ timeout: 15_000 });
      await page.locator('input[autocomplete="name"]').fill(`E2E Live ${timestamp}`);
      await page.locator('input[type="email"]').fill(authEmail);
      await page.locator('input[type="password"]').fill(authPassword);
      await page.locator('button[type="submit"]').click();
      // Wait for either success ("E2E Live") or an error indicator
      const successLocator = page.getByText("E2E Live").first();
      registrationOk = await successLocator.isVisible({ timeout: 15_000 }).catch(() => false);
      if (registrationOk) break;
      // Fixed 65s backoff: UI-based registration cannot read Retry-After header
      // directly (no access to HTTP response object), so we use 65s which
      // exceeds the 60s window for all minute-based limits.
      // Each failed attempt consumes a slot (slowapi hit() behavior), so shorter
      // waits just add more rejected requests to the window.
      // Skip wait on final attempt — no point waiting before the assertion.
      if (regAttempt < 3) {
        console.log(`[E2E Register] Attempt ${regAttempt + 1} failed (possible 429), waiting 65s for sliding window reset...`);
        await page.waitForTimeout(65_000);
      }
    }
    expect(registrationOk, "E2E registration must succeed within retry budget").toBe(true);

    const projectName = `E2E Project ${timestamp}`;
    const projectCode = `E2E-${timestamp}`;
    const apiContext = await createApiContext();
    let projectId = "";
    let accessToken = "";
    try {
      // Login with 429 retry — read Retry-After header when available
      for (let loginAttempt = 0; loginAttempt < 4; loginAttempt++) {
        const loginResponse = await apiContext.post("/api/v1/auth/login", {
          data: { email: authEmail, password: authPassword },
        });
        if (loginResponse.ok()) {
          const loginBody = (await loginResponse.json()) as { access_token: string };
          accessToken = loginBody.access_token;
          break;
        }
        if (loginResponse.status() === 429) {
          const retryAfter = loginResponse.headers()["retry-after"];
          const delay = retryAfter ? Math.max(65_000, Number(retryAfter) * 1000) : 65_000;
          console.log(`[E2E Login] 429 on attempt ${loginAttempt + 1}/4, waiting ${delay / 1000}s (Retry-After=${retryAfter ?? "N/A"})...`);
          await page.waitForTimeout(delay);
          continue;
        }
        // Non-429 error
        expect(loginResponse.ok(), `Login failed: ${loginResponse.status()} ${await loginResponse.text()}`).toBe(true);
      }
      expect(accessToken, "E2E login must succeed within retry budget").toBeTruthy();
      const authHeaders = { Authorization: `Bearer ${accessToken}` };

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
      projectId = ((await projectResponse.json()) as { id: string }).id;
    } finally {
      await apiContext.dispose();
    }
    expect(projectId).toBeTruthy();

    await page.goto(`/projects/${projectId}/brief`, {
      waitUntil: "domcontentloaded",
    });
    await expect(page.getByTestId("brief-chat-shell")).toBeVisible({
      timeout: 15_000,
    });
    await page.getByTestId("brief-input").fill(thaiGoldenBrief);

    const briefResponsePromise = page.waitForResponse((response) => {
      return (
        apiPath(response.url()) === `/api/v1/brief/projects/${projectId}/turns` &&
        response.request().method() === "POST"
      );
    });
    await page.getByTestId("brief-send-button").click();
    const briefResponse = await briefResponsePromise;
    expect(briefResponse.ok(), await briefResponse.text()).toBe(true);
    const briefBody = (await briefResponse.json()) as BriefTurnBody;
    expect(briefBody.project_id).toBe(projectId);
    expect(briefBody.spec_generated).toBe(true);
    expect(briefBody.spec_id).toBeTruthy();
    expectReadableText(briefBody.response_text, "brief response_text");
    expectGoldenBriefMapping(briefBody.mapping);

    // Follow-up C: Assert mapping/preview panel shows golden brief values in UI
    const bodyText = await page.locator("body").innerText();

    // Assert visible values from golden brief: 2 floors, 3 bedrooms, 2 bathrooms
    expect(bodyText.toLowerCase(), "UI must show 2 floors/ชั้น").toMatch(/2\s*(ชั้น|floor)/i);
    expect(bodyText, "UI must show 3 bedrooms/ห้องนอน").toMatch(/3\s*ห้องนอน/);
    expect(bodyText, "UI must show 2 bathrooms/ห้องน้ำ").toMatch(/2\s*ห้องน้ำ/);

    // Follow-up C: Assert citation/source UI is visible (MANDATORY)
    // Phase 23.5 strict post-test acceptance: citations are not optional.
    // If RAG returns zero citations, this is NEEDS_EVIDENCE/FAIL, not PASS.
    const citations = briefBody.citations ?? [];
    expect(
      citations.length,
      "Brief response must include at least 1 RAG citation for live acceptance evidence",
    ).toBeGreaterThan(0);
    const citationPanel = page.locator("[data-testid='citation-list'], [data-testid='citations'], .citation, [class*='citation']");
    // Playwright-native: toBeVisible auto-retries until timeout — avoids
    // the Promise<number> trap of citationPanel.count().toBeGreaterThan(0).
    await expect(citationPanel.first(), "Citation panel must be visible when API returns citations").toBeVisible({ timeout: 15_000 });
    // Verify citation text is readable (no mojibake) and has source metadata.
    for (const [index, cit] of citations.entries()) {
      const citText = JSON.stringify(cit);
      expectReadableText(citText, `citation[${index}] data`);
      const citationRecord = cit as Record<string, unknown>;
      const hasSourceMetadata = Boolean(
        citationRecord.chunk_id ??
          citationRecord.source_path ??
          citationRecord.source ??
          citationRecord.title ??
          citationRecord.document_id,
      );
      expect(hasSourceMetadata, `citation[${index}] must include source metadata`).toBe(true);
      const rawScore = citationRecord.score ?? citationRecord.relevance_score;
      if (rawScore !== undefined && rawScore !== null) {
        expect(Number(rawScore), `citation[${index}] raw score must be non-negative`).toBeGreaterThanOrEqual(0);
      }
    }
    console.log(`[brief-citations] ${citations.length} citations returned and UI verified MANDATORY`);

    await expect(page.getByTestId("brief-assistant-message").last()).toBeVisible({
      timeout: 30_000,
    });
    expectReadableText(await page.locator("body").innerText(), "brief UI");
    await attachScreenshot(page, testInfo, "brief-live.png");

    const setupContext = await createApiContext();
    let designRunId = "";
    let exportId = "";
    try {
      const headers = { Authorization: `Bearer ${accessToken}` };
      const designRunResponse = await setupContext.post(
        `/api/v1/projects/${projectId}/design-runs`,
        {
          data: { spec_id: briefBody.spec_id },
          headers,
        },
      );
      expect(designRunResponse.ok(), await designRunResponse.text()).toBe(true);
      const designRunBody = (await designRunResponse.json()) as DesignRunBody;
      expect(designRunBody.status.toLowerCase()).toBe("completed");
      designRunId = designRunBody.id;

      const exportResponse = await setupContext.post(
        `/api/v1/design-runs/${designRunId}/exports/LOAD-SCHEDULE`,
        { headers },
      );
      expect(exportResponse.ok(), await exportResponse.text()).toBe(true);

      const exportsResponse = await setupContext.get(
        `/api/v1/design-runs/${designRunId}/exports`,
        { headers },
      );
      expect(exportsResponse.ok(), await exportsResponse.text()).toBe(true);
      const exportsBody = (await exportsResponse.json()) as ExportBody[];
      const loadSchedule = exportsBody.find((entry) =>
        String(entry.document_code ?? entry.doc_code ?? "")
          .toUpperCase()
          .includes("LOAD-SCHEDULE"),
      );
      expect(loadSchedule?.id, "LOAD-SCHEDULE export must exist").toBeTruthy();
      exportId = loadSchedule!.id;

      // 7a. Lineage Evidence Object — attach lineage after the full flow
      const lineage = {
        project_id: projectId,
        spec_id: briefBody.spec_id,
        design_run_id: designRunId,
        export_id: exportId,
        collected_at: new Date().toISOString(),
      };
      await testInfo.attach("lineage.json", {
        body: Buffer.from(JSON.stringify(lineage, null, 2)),
        contentType: "application/json",
      });

      // 7b. Multi-format File-Open Proof
      // Proper create-then-download pattern for each format.
      // Each export is created via POST, then downloaded via GET download endpoint;
      // magic-byte validation runs on the actual downloaded file bytes.

      // Helper: create an export and download its bytes
      async function createAndDownloadExport(
        docCode: string,
      ): Promise<{ exportId: string; downloadBytes: Buffer }> {
        const createResp = await setupContext.post(
          `/api/v1/design-runs/${designRunId}/exports/${docCode}`,
          { headers },
        );
        expect(
          createResp.ok(),
          `POST /exports/${docCode} must succeed: ${createResp.status()} ${await createResp.text()}`,
        ).toBe(true);
        const createBody = (await createResp.json()) as { id: string };
        const exportId = createBody.id;
        expect(exportId, `${docCode} export id must be returned`).toBeTruthy();

        const downloadResp = await setupContext.get(
          `/api/v1/exports/${exportId}/download`,
          { headers },
        );
        expect(
          downloadResp.ok(),
          `GET /exports/${exportId}/download for ${docCode} must succeed: ${downloadResp.status()}`,
        ).toBe(true);
        const downloadBytes = await downloadResp.body();
        expect(
          downloadBytes.byteLength,
          `downloaded ${docCode} bytes must not be empty`,
        ).toBeGreaterThan(0);
        return { exportId, downloadBytes: Buffer.from(downloadBytes) };
      }

      // BOQ-ARCH (XLSX) — verify PK ZIP magic header on downloaded bytes
      const boqResult = await createAndDownloadExport("BOQ-ARCH");
      expect(boqResult.downloadBytes[0], "BOQ-ARCH byte 0 must be 0x50 ('P')").toBe(0x50);
      expect(boqResult.downloadBytes[1], "BOQ-ARCH byte 1 must be 0x4B ('K')").toBe(0x4b);
      await expectXlsxParses(boqResult.downloadBytes, "export-BOQ-ARCH", testInfo);
      await testInfo.attach("export-BOQ-ARCH.bin", {
        body: boqResult.downloadBytes.slice(0, 256),
        contentType: "application/octet-stream",
      });

      // FLR-PLAN-DXF (DXF) — verify AC1024 or SECTION marker on downloaded bytes
      const dxfResult = await createAndDownloadExport("FLR-PLAN-DXF");
      const dxfHeaderText = dxfResult.downloadBytes.slice(0, 256).toString("utf-8");
      expect(
        dxfHeaderText.includes("AC1024") || dxfHeaderText.includes("SECTION") ||
          dxfHeaderText.includes("0"),
        "FLR-PLAN-DXF must contain AC1024, SECTION, or group code 0",
      ).toBe(true);
      expectDxfStructureParses(dxfResult.downloadBytes, "FLR-PLAN-DXF");
      await testInfo.attach("export-FLR-PLAN-DXF.bin", {
        body: dxfResult.downloadBytes.slice(0, 2048),
        contentType: "application/octet-stream",
      });
      // WARNING 1: Mojibake guard on DXF text content
      expectReadableText(dxfHeaderText, "FLR-PLAN-DXF header");

      // OWNER-SUMMARY (PDF) — verify %PDF magic bytes on downloaded bytes
      const pdfResult = await createAndDownloadExport("OWNER-SUMMARY");
      expect(pdfResult.downloadBytes[0], "OWNER-SUMMARY byte 0 must be 0x25 ('%')").toBe(0x25);
      expect(pdfResult.downloadBytes[1], "OWNER-SUMMARY byte 1 must be 0x50 ('P')").toBe(0x50);
      expect(pdfResult.downloadBytes[2], "OWNER-SUMMARY byte 2 must be 0x44 ('D')").toBe(0x44);
      expect(pdfResult.downloadBytes[3], "OWNER-SUMMARY byte 3 must be 0x46 ('F')").toBe(0x46);
      expectPdfStructureParses(pdfResult.downloadBytes, "OWNER-SUMMARY");
      await testInfo.attach("export-OWNER-SUMMARY.bin", {
        body: pdfResult.downloadBytes.slice(0, 256),
        contentType: "application/octet-stream",
      });
    } finally {
      await setupContext.dispose();
    }

    const canvasResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) === `/api/v1/projects/${projectId}/canvas-data`,
      { timeout: 60_000 },
    );
    await page.goto(`/projects/${projectId}/canvas`, {
      waitUntil: "domcontentloaded",
    });
    // Wait a bit to capture any render errors before the timeout
    await page.waitForTimeout(5_000);
    // Log console errors for diagnostics
    if (consoleErrors.length > 0) {
      console.log(
        `[canvas-diagnostics] Console errors after canvas navigation:\n${consoleErrors.join("\n")}`,
      );
    }
    // Log all API calls made so far
    console.log(
      `[canvas-diagnostics] API calls before canvas-data wait:\n${apiCalls.join("\n")}`,
    );
    // Take diagnostic screenshot of canvas state
    await attachScreenshot(page, testInfo, "canvas-before-wait.png");
    const canvasResponse = await canvasResponsePromise;
    expect(canvasResponse.ok(), await canvasResponse.text()).toBe(true);
    const canvasBody = (await canvasResponse.json()) as {
      floors: { rooms: unknown[] }[];
      project_id: string;
      run_id: string | null;
    };
    expect(canvasBody.project_id).toBe(projectId);
    expect(canvasBody.floors.length, "canvas-data must include floors").toBeGreaterThan(0);
    expect(
      canvasBody.floors.flatMap((floor) => floor.rooms).length,
      "canvas-data must include rooms",
    ).toBeGreaterThan(0);
    await expect(page.getByTestId("canvas-workbench")).toBeVisible({
      timeout: 30_000,
    });
    await attachScreenshot(page, testInfo, "canvas-live.png");

    const scheduleResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) === `/api/v1/projects/${projectId}/schedule`,
      { timeout: 60_000 },
    );
    const exportsResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) === `/api/v1/design-runs/${designRunId}/exports`,
      { timeout: 60_000 },
    );
    await page.goto(`/projects/${projectId}/documents`, {
      waitUntil: "domcontentloaded",
    });
    const scheduleResponse = await scheduleResponsePromise;
    expect(scheduleResponse.ok(), await scheduleResponse.text()).toBe(true);
    const scheduleBody = (await scheduleResponse.json()) as {
      design_run_id: string | null;
      project_id: string;
    };
    expect(scheduleBody.project_id).toBe(projectId);
    expect(scheduleBody.design_run_id).toBe(designRunId);
    const exportsUiResponse = await exportsResponsePromise;
    expect(exportsUiResponse.ok(), await exportsUiResponse.text()).toBe(true);
    await expect(page.getByTestId("documents-browser")).toBeVisible({
      timeout: 30_000,
    });
    const loadScheduleCard = page
      .getByTestId("document-card")
      .filter({ hasText: "LOAD-SCHEDULE" });
    await expect(loadScheduleCard).toBeVisible({ timeout: 30_000 });

    const downloadResponsePromise = page.waitForResponse((response) => {
      return apiPath(response.url()) === `/api/v1/exports/${exportId}/download`;
    });
    await loadScheduleCard.getByRole("button", { name: "Preview" }).click();
    const downloadResponse = await downloadResponsePromise;
    expect(downloadResponse.ok(), await downloadResponse.text()).toBe(true);
    await expect(page.getByRole("dialog")).toBeVisible({ timeout: 30_000 });
    await attachScreenshot(page, testInfo, "documents-live.png");

    expect(apiCalls).toContain(`POST /api/v1/brief/projects/${projectId}/turns`);
    expect(apiCalls).toContain(`GET /api/v1/projects/${projectId}/canvas-data`);
    expect(apiCalls).toContain(`GET /api/v1/projects/${projectId}/schedule`);
    expect(apiCalls).toContain(`GET /api/v1/design-runs/${designRunId}/exports`);
    expect(apiCalls).toContain(`GET /api/v1/exports/${exportId}/download`);
    const duplicatedApiPrefix = "/api/v1/" + "api/v1";
    expect(apiCalls.some((call) => call.includes(duplicatedApiPrefix))).toBe(false);
  });

  // 7d. User A/B Isolation Test
  test("account isolation blocks cross-user access to project resources", async ({
    page,
  }, testInfo) => {
    test.setTimeout(300_000); // 5 min — isolation needs API calls + rate limit backoff
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");

    // 1. Create user A + project + brief + design run + export
    const userATimestamp = Date.now().toString();
    const userAEmail = `e2e-isolation-a-${userATimestamp}@scaffold-ci.example.com`;
    const userAPassword = "IsolationA!2026";
    const userBEmail = `e2e-isolation-b-${userATimestamp}@scaffold-ci.example.com`;
    const userBPassword = "IsolationB!2026";

    // Register User A via UI
    await page.goto("/register", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[autocomplete="name"]')).toBeVisible({ timeout: 15_000 });
    await page.locator('input[autocomplete="name"]').fill(`User A ${userATimestamp}`);
    await page.locator('input[type="email"]').fill(userAEmail);
    await page.locator('input[type="password"]').fill(userAPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText("User A").first()).toBeVisible({ timeout: 30_000 });

    // Wait for rate limit sliding window reset (65s > 60s window)
    await page.waitForTimeout(65_000);

    // Create project + brief turn + design run + export for User A via API
    const apiContextA = await createApiContext();
    let userAProjectId = "";
    let userAAccessToken = "";
    let userASpecId = "";
    let userADesignRunId = "";
    let userAExportId = "";
    try {
      // Login User A with 429 retry
      for (let loginAttempt = 0; loginAttempt < 4; loginAttempt++) {
        const loginA = await apiContextA.post("/api/v1/auth/login", {
          data: { email: userAEmail, password: userAPassword },
        });
        if (loginA.ok()) {
          const loginABody = (await loginA.json()) as { access_token: string };
          userAAccessToken = loginABody.access_token;
          break;
        }
        if (loginA.status() === 429) {
          const retryAfter = loginA.headers()["retry-after"];
          const delay = retryAfter ? Math.max(65_000, Number(retryAfter) * 1000) : 65_000;
          console.log(`[E2E Isolation] User A login 429, waiting ${delay / 1000}s...`);
          await page.waitForTimeout(delay);
          continue;
        }
        expect(loginA.ok(), `User A login: ${loginA.status()} ${await loginA.text()}`).toBe(true);
      }
      expect(userAAccessToken, "User A login must succeed").toBeTruthy();
      const headersA = { Authorization: `Bearer ${userAAccessToken}` };

      const meA = await apiContextA.get("/api/v1/me", { headers: headersA });
      expect(meA.ok(), await meA.text()).toBe(true);
      const meABody = (await meA.json()) as { id: string };

      const projectResponse = await apiContextA.post("/api/v1/projects", {
        data: {
          code: `ISOL-A-${userATimestamp}`,
          name: `User A Isolation Project ${userATimestamp}`,
          owner_id: meABody.id,
        },
        headers: headersA,
      });
      expect(projectResponse.ok(), await projectResponse.text()).toBe(true);
      userAProjectId = ((await projectResponse.json()) as { id: string }).id;

      // Create brief turn to get a spec_id — use Thai golden brief to ensure is_ready=True
      const briefResponse = await apiContextA.post(
        `/api/v1/brief/projects/${userAProjectId}/turns`,
        { data: { input: { content: thaiGoldenBrief } }, headers: headersA },
      );
      expect(briefResponse.ok(), `Brief for isolation: ${await briefResponse.text()}`).toBe(true);
      const briefBody = (await briefResponse.json()) as { spec_id: string };
      userASpecId = briefBody.spec_id;
      expect(userASpecId, "spec_id must exist after brief turn").toBeTruthy();

      // Create design run
      const designRunResponse = await apiContextA.post(
        `/api/v1/projects/${userAProjectId}/design-runs`,
        { data: { spec_id: userASpecId }, headers: headersA },
      );
      expect(designRunResponse.ok(), `Design run for isolation: ${await designRunResponse.text()}`).toBe(true);
      const designRunBody = (await designRunResponse.json()) as { id: string };
      userADesignRunId = designRunBody.id;

      // Create export
      const exportResponse = await apiContextA.post(
        `/api/v1/design-runs/${userADesignRunId}/exports/LOAD-SCHEDULE`,
        { headers: headersA },
      );
      expect(exportResponse.ok(), `Export for isolation: ${await exportResponse.text()}`).toBe(true);
      const exportBody = (await exportResponse.json()) as { id: string };
      userAExportId = exportBody.id;
    } finally {
      await apiContextA.dispose();
    }
    expect(userAProjectId).toBeTruthy();
    expect(userADesignRunId).toBeTruthy();
    expect(userAExportId).toBeTruthy();

    // 2. Register User B via API (wait for rate limit sliding window reset)
    // Must wait 65s (>60s window) because hit() consumes slots even on 429
    await page.waitForTimeout(65_000);
    const apiContextB = await createApiContext();
    let userBAccessToken = "";
    let userBId = "";
    try {
      // Register User B with 429 retry
      for (let regBAttempt = 0; regBAttempt < 4; regBAttempt++) {
        const registerB = await apiContextB.post("/api/v1/auth/register", {
          data: {
            email: userBEmail,
            password: userBPassword,
            display_name: `User B ${userATimestamp}`,
          },
        });
        if (registerB.ok()) break;
        if (registerB.status() === 429) {
          const retryAfter = registerB.headers()["retry-after"];
          const delay = retryAfter ? Math.max(65_000, Number(retryAfter) * 1000) : 65_000;
          console.log(`[E2E Isolation] User B register 429, waiting ${delay / 1000}s...`);
          await page.waitForTimeout(delay);
          continue;
        }
        expect(registerB.ok(), `User B registration: ${await registerB.text()}`).toBe(true);
      }

      // Login User B with 429 retry
      for (let loginBAttempt = 0; loginBAttempt < 4; loginBAttempt++) {
        const loginB = await apiContextB.post("/api/v1/auth/login", {
          data: { email: userBEmail, password: userBPassword },
        });
        if (loginB.ok()) {
          const loginBBody = (await loginB.json()) as { access_token: string };
          userBAccessToken = loginBBody.access_token;
          break;
        }
        if (loginB.status() === 429) {
          const retryAfter = loginB.headers()["retry-after"];
          const delay = retryAfter ? Math.max(65_000, Number(retryAfter) * 1000) : 65_000;
          console.log(`[E2E Isolation] User B login 429, waiting ${delay / 1000}s...`);
          await page.waitForTimeout(delay);
          continue;
        }
        expect(loginB.ok(), `User B login: ${await loginB.text()}`).toBe(true);
      }
      expect(userBAccessToken, "User B login must succeed").toBeTruthy();
      const headersB = { Authorization: `Bearer ${userBAccessToken}` };

      const meB = await apiContextB.get("/api/v1/me", { headers: headersB });
      expect(meB.ok(), await meB.text()).toBe(true);
      userBId = ((await meB.json()) as { id: string }).id;
    } finally {
      await apiContextB.dispose();
    }
    expect(userBAccessToken).toBeTruthy();

    // 3. User B tries to access User A's resources (7 probes total)
    const probeApiContext = await createApiContext();
    const probeHeaders = { Authorization: `Bearer ${userBAccessToken}` };
    const isolationResults: Record<string, unknown>[] = [];

    async function probeEndpoint(method: string, url: string, expected: number): Promise<void> {
      let resp: Awaited<ReturnType<typeof probeApiContext.get>>;
      if (method === "GET") {
        resp = await probeApiContext.get(url, { headers: probeHeaders });
      } else if (method === "POST") {
        resp = await probeApiContext.post(url, { headers: probeHeaders, data: {} });
      } else {
        resp = await probeApiContext.get(url, { headers: probeHeaders });
      }
      isolationResults.push({
        endpoint: `${method} ${url}`,
        status: resp.status(),
        expected,
        pass: resp.status() === expected || resp.status() === 403,
      });
      expect(
        [expected, 403].includes(resp.status()),
        `User B accessing ${method} ${url} should return ${expected}/403, got ${resp.status()}`,
      ).toBe(true);
    }

    try {
      // Probe 1: GET project
      await probeEndpoint("GET", `/api/v1/projects/${userAProjectId}`, 404);
      // Probe 2: GET canvas-data
      await probeEndpoint("GET", `/api/v1/projects/${userAProjectId}/canvas-data`, 404);
      // Probe 3: GET schedule
      await probeEndpoint("GET", `/api/v1/projects/${userAProjectId}/schedule`, 404);
      // Probe 4: GET design-runs list
      await probeEndpoint("GET", `/api/v1/projects/${userAProjectId}/design-runs`, 404);
      // Probe 5: GET design-run by id
      await probeEndpoint("GET", `/api/v1/design-runs/${userADesignRunId}`, 404);
      // Probe 6: GET exports list
      await probeEndpoint("GET", `/api/v1/design-runs/${userADesignRunId}/exports`, 404);
      // Probe 7: GET export download
      await probeEndpoint("GET", `/api/v1/exports/${userAExportId}/download`, 404);
    } finally {
      await probeApiContext.dispose();
    }

    // 5. Attach isolation evidence
    await testInfo.attach("isolation-probe-results.json", {
      body: Buffer.from(JSON.stringify(isolationResults, null, 2)),
      contentType: "application/json",
    });
    await attachScreenshot(page, testInfo, "isolation-final-state.png");
  });
});
