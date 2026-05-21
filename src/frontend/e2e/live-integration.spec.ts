import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Page,
  type TestInfo,
} from "@playwright/test";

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
    await page.locator('input[autocomplete="name"]').fill(`E2E Live ${timestamp}`);
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText("E2E Live").first()).toBeVisible({
      timeout: 30_000,
    });

    const projectName = `E2E Project ${timestamp}`;
    const projectCode = `E2E-${timestamp}`;
    const apiContext = await createApiContext();
    let projectId = "";
    let accessToken = "";
    try {
      const loginResponse = await apiContext.post("/api/v1/auth/login", {
        data: { email: authEmail, password: authPassword },
      });
      expect(loginResponse.ok(), await loginResponse.text()).toBe(true);
      const loginBody = (await loginResponse.json()) as { access_token: string };
      accessToken = loginBody.access_token;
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
});
