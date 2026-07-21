import { expect, test, type Page } from "@playwright/test";
import { createHash } from "node:crypto";
import {
  writeFileSync,
  readFileSync,
  existsSync,
  mkdirSync,
  renameSync,
} from "node:fs";
import * as path from "node:path";
import { getDocument, OPS } from "pdfjs-dist/legacy/build/pdf.mjs";

/**
 * SCAFFOLD Visual Live Gate — E2E visual regression against deployed frontend.
 *
 * Contract: SCAFFOLD_VISUAL_LIVE_GATE.md
 * Requires both SCAFFOLD_LIVE_E2E=1 and SCAFFOLD_VISUAL_LIVE_GATE=1 to run.
 * Uses real auth + real APIs — NO page.route() mocks.
 */

// ── Gate guard ──────────────────────────────────────────────────────────────
const runVisualGate =
  process.env.SCAFFOLD_VISUAL_LIVE_GATE === "1" &&
  process.env.SCAFFOLD_LIVE_E2E === "1";

const liveFrontendUrl =
  process.env.LIVE_FRONTEND_URL ?? process.env.PLAYWRIGHT_BASE_URL ?? "";
const liveApiUrl = process.env.LIVE_API_URL ?? "";

// ── Seed account credentials (matching seed_e2e_test_accounts.py) ──────────
const SEED_LIVE_EMAIL = "e2e-live@scaffold-ci.example.com";
const SEED_LIVE_PASSWORD = "E2eLive!2026";
const SEED_LIVE_DISPLAY = "E2E Live Test";
const VISUAL_GATE_BRIEF =
  "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 12 m " +
  "depth 16 m facing north north aligns with front budget 2.5 million " +
  "4 people parking 1 car architecture electrical sanitary structural " +
  "BOQ engineer confirm later";

interface VisualExportRecord {
  doc_code?: string;
  document_code?: string;
  file_size_bytes?: number;
  id: string;
}

interface PreviewExportBinding {
  document_code: string;
  export_id: string;
  page_count?: number;
  pixel_coverage?: number;
  sha256: string;
  vector_operation_count?: number;
}

interface CanvasViewportMetrics {
  height: number;
  scale: number;
  width: number;
  x: number;
  y: number;
}

function apiPath(url: string): string {
  return new URL(url).pathname;
}

function sha256Hex(bytes: Buffer): string {
  return createHash("sha256").update(bytes).digest("hex");
}

// ── Verdict file path ──────────────────────────────────────────────────────
const VERDICT_DIR = path.resolve(
  import.meta.dirname,
  "evidence",
  "live-visual",
);
const VERDICT_FILE = path.join(VERDICT_DIR, "visual-verdict.json");
const VERDICT_TEMP_FILE = path.join(
  VERDICT_DIR,
  `visual-verdict-${process.pid}.tmp`,
);
const VISUAL_SUITE_RUN_ID =
  process.env.SCAFFOLD_VISUAL_RUN_ID ??
  (process.env.GITHUB_RUN_ID
    ? `${process.env.GITHUB_RUN_ID}-${process.env.GITHUB_RUN_ATTEMPT ?? "1"}`
    : `local-${process.ppid}`);

// ── Helper: assert no horizontal overflow ──────────────────────────────────
async function assertNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return { scrollWidth: doc.scrollWidth, clientWidth: doc.clientWidth };
  });
  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth + 1);
}

async function assertCanvasViewportStable(
  page: Page,
): Promise<{ after: CanvasViewportMetrics; before: CanvasViewportMetrics }> {
  const viewport = page.getByTestId("canvas-viewport-fill");
  await expect(viewport).toBeVisible({ timeout: 30_000 });
  const readMetrics = async (): Promise<CanvasViewportMetrics> =>
    viewport.evaluate((element) => ({
      height: Number(element.getAttribute("data-viewport-height") ?? "0"),
      scale: Number(element.getAttribute("data-stage-scale") ?? "0"),
      width: Number(element.getAttribute("data-viewport-width") ?? "0"),
      x: Number(element.getAttribute("data-stage-x") ?? "0"),
      y: Number(element.getAttribute("data-stage-y") ?? "0"),
    }));
  const before = await readMetrics();
  await page.waitForTimeout(3_000);
  const after = await readMetrics();

  expect(before.width).toBeGreaterThan(0);
  expect(before.height).toBeGreaterThan(0);
  expect(
    Math.abs(after.width - before.width),
    "Canvas width must stop growing",
  ).toBeLessThanOrEqual(1);
  expect(
    Math.abs(after.height - before.height),
    "Canvas height must stop growing",
  ).toBeLessThanOrEqual(1);
  expect(
    Math.abs(after.scale - before.scale),
    "Canvas auto-fit scale must stabilize",
  ).toBeLessThanOrEqual(0.001);
  expect(
    Math.abs(after.x - before.x),
    "Canvas must not drift horizontally",
  ).toBeLessThanOrEqual(1);
  expect(
    Math.abs(after.y - before.y),
    "Canvas must not drift vertically",
  ).toBeLessThanOrEqual(1);
  return { after, before };
}

// ── Track 401 responses from known unauthenticated auth-probe endpoints ────
// Only EXACT paths /api/v1/me and /api/v1/auth/refresh are allowed.
// Suffix/child paths like /api/v1/me-extra or /api/v1/me/settings are NOT allowed.
const AUTH_PROBE_401_PATHS: readonly string[] = [
  "/api/v1/me",
  "/api/v1/auth/refresh",
];

async function assertRenderedPdfCanvas(page: Page): Promise<{
  height: number;
  pixelCoverage: number;
  width: number;
}> {
  const canvas = page.getByTestId("pdf-preview-canvas");
  await expect(canvas).toHaveAttribute("data-rendered", "true", {
    timeout: 60_000,
  });
  const metrics = await canvas.evaluate((element) => {
    const renderedCanvas = element as HTMLCanvasElement;
    return {
      height: renderedCanvas.height,
      pixelCoverage: Number(renderedCanvas.dataset.pixelCoverage ?? "0"),
      width: renderedCanvas.width,
    };
  });
  expect(
    metrics.width,
    "The deployed PDF preview must render a real page-width canvas",
  ).toBeGreaterThan(500);
  expect(
    metrics.height,
    "The deployed PDF preview must render a real page-height canvas",
  ).toBeGreaterThan(350);
  expect(
    metrics.pixelCoverage,
    "The deployed PDF preview canvas must contain non-white document pixels",
  ).toBeGreaterThan(0.005);
  return metrics;
}

async function readBoundPreviewBlob(
  page: Page,
  expectedExportId: string,
): Promise<Buffer> {
  const dialog = page.getByRole("dialog");
  await expect(dialog).toHaveAttribute(
    "data-preview-export-id",
    expectedExportId,
    { timeout: 30_000 },
  );
  await expect(dialog).toHaveAttribute("data-preview-object-url", /^blob:/, {
    timeout: 30_000,
  });
  await expect(dialog).toHaveAttribute("data-preview-byte-size", /^[1-9]\d*$/, {
    timeout: 30_000,
  });
  const objectUrl = await dialog.getAttribute("data-preview-object-url");
  expect(
    objectUrl,
    "The preview must expose the exact in-memory Blob consumed by the viewer",
  ).toMatch(/^blob:/);
  const byteValues = await page.evaluate(async (url) => {
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Preview Blob fetch failed with HTTP ${response.status}`);
    }
    return Array.from(new Uint8Array(await response.arrayBuffer()));
  }, objectUrl!);
  const bytes = Buffer.from(byteValues);
  const advertisedSize = Number(
    await dialog.getAttribute("data-preview-byte-size"),
  );
  expect(bytes.length).toBe(advertisedSize);
  expect(bytes.length).toBeGreaterThan(100);
  return bytes;
}

async function inspectDownloadedPdf(
  bytes: Buffer,
  documentCode: "PIPE-LAYOUT" | "SLD",
): Promise<{
  pageCount: number;
  sha256: string;
  text: string;
  vectorOperationCount: number;
}> {
  expect(bytes.subarray(0, 4).toString("ascii")).toBe("%PDF");
  const loadingTask = getDocument({ data: new Uint8Array(bytes) });
  const pdf = await loadingTask.promise;
  const vectorOperators = new Set<number>([
    OPS.constructPath,
    OPS.stroke,
    OPS.closeStroke,
    OPS.fillStroke,
    OPS.eoFillStroke,
  ]);

  try {
    const firstPage = await pdf.getPage(1);
    const textContent = await firstPage.getTextContent();
    const text = textContent.items
      .map((item) => ("str" in item ? item.str : ""))
      .join(" ");
    const operatorList = await firstPage.getOperatorList();
    const vectorOperationCount = operatorList.fnArray.filter((operator) =>
      vectorOperators.has(operator),
    ).length;

    expect(
      vectorOperationCount,
      `${documentCode} first preview page must contain a real vector drawing`,
    ).toBeGreaterThanOrEqual(25);
    const normalizedText = text.toUpperCase();
    const requiredTerms =
      documentCode === "SLD"
        ? ["ELECTRICAL PUBLIC", "METER", "MAIN", "PANEL", "C-01", "GROUND"]
        : ["SUPPLY", "DRAIN", "VENT", "STACK", "SLOPE", "DN"];
    for (const term of requiredTerms) {
      expect(
        normalizedText,
        `${documentCode} first preview page must contain ${term}`,
      ).toContain(term);
    }

    return {
      pageCount: pdf.numPages,
      sha256: sha256Hex(bytes),
      text,
      vectorOperationCount,
    };
  } finally {
    await pdf.destroy();
  }
}

async function archiveVisualTestProject(
  page: Page,
  projectId: string,
  authHeaders: Record<string, string>,
): Promise<void> {
  const deleteResponse = await page.request.delete(
    `${liveApiUrl}/api/v1/projects/${projectId}`,
    { headers: authHeaders },
  );
  expect(
    deleteResponse.status(),
    "Visual live cleanup must archive only the project created by this test",
  ).toBe(204);

  const readbackResponse = await page.request.get(
    `${liveApiUrl}/api/v1/projects/${projectId}`,
    { headers: authHeaders },
  );
  expect(
    readbackResponse.status(),
    "Archived visual test project must be hidden from active product access",
  ).toBe(404);
}

/**
 * Observed 401 response accounting for a page session.
 *
 * - `authProbePaths`: set of exact auth-probe paths that returned 401.
 * - `authProbeBudget`: count of generic 401 console messages still eligible for
 *   suppression.  Each generic 401 consumes one budget unit.
 * - `nonAuthProbePaths`: set of paths that returned 401 but are NOT allowed
 *   auth probes.  If non-empty, NO generic 401 may be suppressed.
 * - `nonAuthProbeCount`: total non-auth-probe 401 responses observed.
 */
interface Page401Account {
  readonly authProbePaths: Set<string>;
  authProbeBudget: number;
  readonly nonAuthProbePaths: Set<string>;
  nonAuthProbeCount: number;
}

function createPage401Account(): Page401Account {
  return {
    authProbePaths: new Set(),
    authProbeBudget: 0,
    nonAuthProbePaths: new Set(),
    nonAuthProbeCount: 0,
  };
}

/**
 * Extract the exact API path from a console error message.
 * Tries URL parsing first (for absolute URLs), then falls back to
 * boundary-safe path extraction for relative-path references.
 * Returns null if no known auth-probe path can be extracted.
 */
function extractReferencedAuthPath(msgText: string): string | null {
  // Try absolute URL parsing first — if the message contains a full URL,
  // extract the pathname and check for exact match.
  const urlMatch = msgText.match(/https?:\/\/[^\s"')}\]]+/);
  if (urlMatch) {
    try {
      const pathname = new URL(urlMatch[0]).pathname;
      if (AUTH_PROBE_401_PATHS.some((p) => pathname === p)) {
        return pathname;
      }
    } catch {
      // ignore malformed URLs
    }
  }

  // Fall back to boundary-safe regex matching for relative-path references.
  // The regex ensures the path is either at a word boundary or preceded
  // by a slash/quote/space, and followed by a boundary (end-of-string,
  // space, quote, paren, or JSON delimiters). This prevents
  //   /api/v1/me-extra   or   /api/v1/me/settings
  // from matching /api/v1/me.
  for (const probePath of AUTH_PROBE_401_PATHS) {
    const escaped = probePath.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const boundaryRe = new RegExp(
      `(?:^|[\\s"'/(])${escaped}(?=$|[\\s"'),}\\]])`,
    );
    if (boundaryRe.test(msgText)) {
      return probePath;
    }
  }

  return null;
}

/**
 * Determine whether a console error message should be suppressed as a
 * known auth-probe 401.  Uses response-based 401 accounting:
 *
 * 1. If the console message itself contains an exact known auth-probe path,
 *    suppress it if that path was observed as a 401 response.
 * 2. If the console message is a generic "status of 401" (no path embedded),
 *    suppress it ONLY if:
 *    a. No non-auth-probe 401 response was observed in the session,
 *    b. At least one auth-probe 401 was observed,
 *    c. There is remaining budget (authProbeBudget > 0).
 * 3. Each suppressed generic 401 consumes one budget unit.
 *
 * This prevents unlimited hiding while still tolerating Chromium's
 * generic console error format for known auth probes.
 */
function isAuthProbe401Error(
  msgText: string,
  account: Page401Account,
): boolean {
  const is401Pattern =
    msgText.includes("status of 401") || msgText.includes("401 ()");
  if (!is401Pattern) {
    return false;
  }

  // Case 1: Console message contains an explicit path reference.
  const referencedPath = extractReferencedAuthPath(msgText);
  if (referencedPath !== null && account.authProbePaths.has(referencedPath)) {
    return true;
  }

  // Case 2: Generic 401 console message (no path) — budget-based suppression.
  if (account.nonAuthProbePaths.size > 0) {
    // Observed a non-auth-probe 401 response — do NOT suppress anything.
    return false;
  }
  if (account.authProbeBudget <= 0) {
    return false;
  }
  account.authProbeBudget--;
  return true;
}

// ── Helper: capture console errors for a page ──────────────────────────────
function captureConsoleErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error" || msg.type() === "warning") {
      errors.push(`[${msg.type()}] ${msg.text()}`);
    }
  });
  page.on("pageerror", (error) => {
    errors.push(`[pageerror] ${error.message}\n${error.stack ?? ""}`);
  });
  return errors;
}

/**
 * Observe ALL 401 responses during a page session, both auth-probe and
 * non-auth-probe.  Populates the Page401Account for later filtering.
 *
 * For each observed auth-probe 401, the budget is incremented so that
 * generic Chromium 401 console messages can be suppressed one-for-one.
 * Non-auth-probe 401 paths are tracked separately and prevent generic
 * suppression.
 */
function observePage401s(page: Page): Page401Account {
  const account = createPage401Account();
  page.on("response", (response) => {
    if (response.status() === 401) {
      const pathname = new URL(response.url()).pathname;
      if (AUTH_PROBE_401_PATHS.some((p) => pathname === p)) {
        account.authProbePaths.add(pathname);
        account.authProbeBudget++;
      } else {
        account.nonAuthProbePaths.add(pathname);
        account.nonAuthProbeCount++;
      }
    }
  });
  return account;
}

function filterNonCriticalConsoleErrors(
  errors: string[],
  account: Page401Account,
): string[] {
  return errors.filter(
    (e) =>
      !e.includes("Download the React DevTools") &&
      !e.includes("favicon.ico") &&
      !isAuthProbe401Error(e, account),
  );
}

// ── Helper: write verdict JSON ─────────────────────────────────────────────
interface VisualTestResult {
  pageName: string;
  viewport: string;
  passed: boolean;
  consoleErrors: number;
  horizontalOverflow: boolean;
  screenshotPath: string;
  error?: string;
}

type VisualTestScope = "journey" | "login";

interface VisualEvidenceResult extends VisualTestResult {
  runId: string;
  testScope: VisualTestScope;
}

function existingVisualResults(): VisualEvidenceResult[] {
  if (!existsSync(VERDICT_FILE)) {
    return [];
  }
  try {
    const existing = JSON.parse(readFileSync(VERDICT_FILE, "utf-8")) as {
      suite_run_id?: string;
      results?: VisualEvidenceResult[];
    };
    if (
      existing.suite_run_id !== VISUAL_SUITE_RUN_ID ||
      !Array.isArray(existing.results)
    ) {
      return [];
    }
    return existing.results;
  } catch {
    return [];
  }
}

function writeVerdict(
  testScope: VisualTestScope,
  results: VisualTestResult[],
  runId: string,
): void {
  if (results.length === 0) {
    throw new Error("Visual verdict cannot be written without results");
  }
  const viewport = results[0].viewport;
  if (results.some((result) => result.viewport !== viewport)) {
    throw new Error("A visual verdict update must target exactly one viewport");
  }
  const retainedResults = existingVisualResults().filter(
    (result) => result.testScope !== testScope || result.viewport !== viewport,
  );
  const evidenceResults: VisualEvidenceResult[] = results.map((result) => ({
    ...result,
    runId,
    testScope,
  }));
  const aggregateResults = [...retainedResults, ...evidenceResults];
  const verdict = {
    verdict: aggregateResults.every((result) => result.passed)
      ? "PASS"
      : "FAIL",
    suite_run_id: VISUAL_SUITE_RUN_ID,
    timestamp: new Date().toISOString(),
    total_tests: aggregateResults.length,
    pass_count: aggregateResults.filter((result) => result.passed).length,
    fail_count: aggregateResults.filter((result) => !result.passed).length,
    results: aggregateResults,
  };
  if (!existsSync(VERDICT_DIR)) {
    mkdirSync(VERDICT_DIR, { recursive: true });
  }
  writeFileSync(VERDICT_TEMP_FILE, JSON.stringify(verdict, null, 2), "utf-8");
  renameSync(VERDICT_TEMP_FILE, VERDICT_FILE);
  // eslint-disable-next-line no-console
  console.log(`[visual-gate] Verdict written to ${VERDICT_FILE}`);
}

function writePendingVerdict(
  testScope: VisualTestScope,
  pageName: string,
  viewport: string,
  runId: string,
): void {
  writeVerdict(
    testScope,
    [
      {
        pageName,
        viewport,
        passed: false,
        consoleErrors: 0,
        horizontalOverflow: false,
        screenshotPath: "",
        error: "The live visual journey did not reach its final assertions.",
      },
    ],
    runId,
  );
}

// ── Helper: check canvas state — strict four-state logic ───────────────────
// State 1: NEW project (no design run) → empty state DOM MUST be visible → PASS
// State 2: Has design run → canvas must have non-blank rendered content → PASS
// State 3: Has design run → canvas is blank → HARD FAIL (not soft)
// State 4: No empty state AND no rendered content → HARD FAIL (not assumed new project)
async function assertCanvasState(
  page: Page,
): Promise<{ state: "empty_state" | "rendered"; description: string }> {
  // Check for production empty-state using any of the valid selectors:
  //   1. page.getByTestId("canvas-empty-state")   — test id
  //   2. .canvas-empty-state[aria-label]           — aria-label on empty-state element
  //   3. section.canvas-empty-state                — semantic section element
  // Two content variants: (1) "No project is selected" (2) "Canvas is waiting for a generated model"
  const emptyStateVisible =
    (await page
      .getByTestId("canvas-empty-state")
      .first()
      .isVisible()
      .catch(() => false)) ||
    (await page
      .locator(".canvas-empty-state[aria-label]")
      .first()
      .isVisible()
      .catch(() => false)) ||
    (await page
      .locator("section.canvas-empty-state")
      .first()
      .isVisible()
      .catch(() => false));
  if (emptyStateVisible) {
    throw new Error(
      "Canvas visual gate reached an empty-state placeholder. " +
        "The full visual flow must create a design run before accepting Canvas.",
    );
  }

  // Check for canvas workbench (design run exists and is loaded)
  const workbenchVisible = await page
    .getByTestId("canvas-workbench")
    .isVisible()
    .catch(() => false);
  if (workbenchVisible) {
    // Workbench is visible but verify canvas actually rendered content (not just shell)
    const canvasHasContent = await page.evaluate(() => {
      const canvases = document.querySelectorAll("canvas");
      for (const c of canvases) {
        if (c.width > 0 && c.height > 0) {
          const ctx = c.getContext("2d");
          if (ctx) {
            const imageData = ctx.getImageData(0, 0, c.width, c.height);
            for (let i = 0; i < imageData.data.length; i += 4) {
              if (
                imageData.data[i] !== 255 ||
                imageData.data[i + 1] !== 255 ||
                imageData.data[i + 2] !== 255
              ) {
                return true;
              }
            }
          }
        }
      }
      return false;
    });
    // HARD FAIL on blank canvas (not soft)
    expect(
      canvasHasContent,
      "Canvas workbench is visible but canvas is all-blank — visual defect. Phase 23.7 visual contract: blank canvas is blocking.",
    ).toBe(true);
    return {
      state: "rendered",
      description: "Canvas has design run with rendered content",
    };
  }

  // No empty state AND no workbench — check if any canvas element has content
  const anyCanvasNonBlank = await page.evaluate(() => {
    const canvases = document.querySelectorAll("canvas");
    for (const c of canvases) {
      if (c.width > 0 && c.height > 0) {
        const ctx = c.getContext("2d");
        if (ctx) {
          const imageData = ctx.getImageData(0, 0, c.width, c.height);
          for (let i = 0; i < imageData.data.length; i += 4) {
            if (
              imageData.data[i] !== 255 ||
              imageData.data[i + 1] !== 255 ||
              imageData.data[i + 2] !== 255
            ) {
              return true;
            }
          }
        }
      }
    }
    return false;
  });
  if (anyCanvasNonBlank) {
    return {
      state: "rendered",
      description: "Canvas element has rendered content",
    };
  }

  // HARD FAIL: no empty state DOM and no rendered content.
  // Previously this returned empty_ok (assumed new project), which was a false-green.
  // Phase 23.7: missing empty state is a defect, not a pass.
  const domSnapshot = await page.evaluate(() =>
    document.body.innerHTML.substring(0, 2000),
  );
  throw new Error(
    "Canvas state assertion failed: no empty-state placeholder found AND no rendered canvas content detected. " +
      "This could mean the canvas page failed to load or the empty-state DOM is missing. " +
      "Requires human inspection. DOM snapshot:\n" +
      domSnapshot,
  );
}

// ── Test suite ─────────────────────────────────────────────────────────────
test.describe("SCAFFOLD visual live gate", () => {
  test.skip(
    !runVisualGate,
    "Set SCAFFOLD_VISUAL_LIVE_GATE=1 and SCAFFOLD_LIVE_E2E=1 to run visual gate tests.",
  );

  test.beforeAll(() => {
    expect(
      liveFrontendUrl,
      "LIVE_FRONTEND_URL or PLAYWRIGHT_BASE_URL must be set for visual live gate",
    ).toBeTruthy();
    expect(
      liveApiUrl,
      "LIVE_API_URL must be set for visual live gate (real API calls only)",
    ).toBeTruthy();
  });

  // ── Login page ───────────────────────────────────────────────────────────
  test("login page renders without visual defects", async ({
    page,
  }, testInfo) => {
    const errors = captureConsoleErrors(page);
    const page401Account = observePage401s(page);
    const runId = `${testInfo.project.name}-${Date.now()}`;
    writePendingVerdict(
      "login",
      "login-incomplete",
      testInfo.project.name,
      runId,
    );

    await page.goto(liveFrontendUrl, { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 60_000,
    });
    await expect(page).toHaveTitle("SCAFFOLD | Residential BIM Workspace");
    expect((await page.title()).toLowerCase()).not.toContain("mockup");
    await assertNoHorizontalOverflow(page);

    const screenshotPath = `screenshots/login-${testInfo.project.name}.png`;
    await page.screenshot({
      path: path.join(VERDICT_DIR, screenshotPath),
      fullPage: true,
    });

    const criticalErrors = filterNonCriticalConsoleErrors(
      errors,
      page401Account,
    );
    expect(
      criticalErrors,
      `Login page must have zero critical console errors. Got ${criticalErrors.length}:\n${criticalErrors.join("\n")}`,
    ).toHaveLength(0);
    writeVerdict(
      "login",
      [
        {
          pageName: "login",
          viewport: testInfo.project.name,
          passed: criticalErrors.length === 0,
          consoleErrors: criticalErrors.length,
          horizontalOverflow: false,
          screenshotPath,
        },
      ],
      runId,
    );
  });

  // ── Full flow: login → brief → canvas → documents ───────────────────────
  test("brief, canvas, and documents pages render without visual defects", async ({
    page,
  }, testInfo) => {
    test.setTimeout(360_000); // 6 min
    const errors = captureConsoleErrors(page);
    const page401Account = observePage401s(page);
    const results: VisualTestResult[] = [];
    const runId = `${testInfo.project.name}-${Date.now()}`;
    const projectCode = `VISUAL-${Date.now()}`;
    const projectName = `Visual Gate ${Date.now()}`;
    const isMobileViewport = testInfo.project.name.includes("mobile");
    writePendingVerdict(
      "journey",
      "journey-incomplete",
      testInfo.project.name,
      runId,
    );

    // ── Authenticate via UI ──────────────────────────────────────────────
    await page.goto(liveFrontendUrl, { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 60_000,
    });
    await page.locator('input[type="email"]').fill(SEED_LIVE_EMAIL);
    await page.locator('input[type="password"]').fill(SEED_LIVE_PASSWORD);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    // Fetch a token only for deterministic cleanup after the UI journey.
    const loginResp = await page.request.post(
      `${liveApiUrl}/api/v1/auth/login`,
      {
        data: { email: SEED_LIVE_EMAIL, password: SEED_LIVE_PASSWORD },
      },
    );
    expect(
      loginResp.ok(),
      `Login API must succeed: ${loginResp.status()}`,
    ).toBe(true);
    const { access_token: accessToken } = (await loginResp.json()) as {
      access_token: string;
    };
    const authHeaders = { Authorization: `Bearer ${accessToken}` };

    let cleanupProjectId: string | null = null;
    try {
      // Create the project through the deployed UI so the visual gate follows
      // the same entry path as an owner, not an API-only setup shortcut.
      await page.goto(liveFrontendUrl, { waitUntil: "domcontentloaded" });
      const createProjectButton = page.getByTestId(
        "dashboard-create-project-button",
      );
      await expect(createProjectButton).toBeVisible({ timeout: 30_000 });
      await createProjectButton.click();
      await expect(page.getByTestId("create-project-form")).toBeVisible({
        timeout: 15_000,
      });
      await page.getByTestId("project-name-input").fill(projectName);
      await page.getByTestId("project-code-input").fill(projectCode);
      const projectResponsePromise = page.waitForResponse(
        (response) =>
          apiPath(response.url()) === "/api/v1/projects" &&
          response.request().method() === "POST",
        { timeout: 30_000 },
      );
      await page.getByTestId("create-project-submit").click();
      const projectResp = await projectResponsePromise;
      expect(projectResp.ok(), await projectResp.text()).toBe(true);
      const { id: projectId } = (await projectResp.json()) as { id: string };
      cleanupProjectId = projectId;
      await expect(page).toHaveURL(
        new RegExp(`/projects/${projectId}/brief$`),
        { timeout: 15_000 },
      );

      // ── 1. Brief page ──────────────────────────────────────────────────
      await expect(page.getByTestId("brief-chat-shell")).toBeVisible({
        timeout: 15_000,
      });
      await assertNoHorizontalOverflow(page);

      const briefScreenshot = `screenshots/brief-${testInfo.project.name}.png`;
      await page.screenshot({
        path: path.join(VERDICT_DIR, briefScreenshot),
        fullPage: true,
      });
      results.push({
        pageName: "brief",
        viewport: testInfo.project.name,
        passed: true,
        consoleErrors: errors.length,
        horizontalOverflow: false,
        screenshotPath: briefScreenshot,
      });

      const briefResponsePromise = page.waitForResponse(
        (response) =>
          apiPath(response.url()) ===
            `/api/v1/brief/projects/${projectId}/turns` &&
          response.request().method() === "POST",
        { timeout: 120_000 },
      );
      await page.getByTestId("brief-input").fill(VISUAL_GATE_BRIEF);
      await page.getByTestId("brief-send-button").click();
      const briefResponse = await briefResponsePromise;
      const briefResponseText = await briefResponse.text();
      expect(briefResponse.ok(), briefResponseText).toBe(true);
      const briefBody = JSON.parse(briefResponseText) as {
        spec_generated?: boolean;
        spec_id?: string | null;
        unresolved?: string[];
      };
      expect(
        briefBody.spec_generated,
        "Visual full-flow gate must generate a spec from the deployed brief UI",
      ).toBe(true);
      expect(
        briefBody.spec_id,
        "Visual full-flow gate requires spec_id",
      ).toBeTruthy();
      expect(
        briefBody.unresolved ?? [],
        "Visual full-flow brief must be complete before canvas/documents are accepted",
      ).toEqual([]);

      const designRunResponsePromise = page.waitForResponse(
        (response) =>
          apiPath(response.url()) ===
            `/api/v1/projects/${projectId}/design-runs` &&
          response.request().method() === "POST",
        { timeout: 120_000 },
      );
      await expect(
        page.getByTestId("brief-run-design-model-button"),
      ).toBeEnabled({
        timeout: 30_000,
      });
      await page.getByTestId("brief-run-design-model-button").click();
      const designRunResponse = await designRunResponsePromise;
      const designRunResponseText = await designRunResponse.text();
      expect(designRunResponse.ok(), designRunResponseText).toBe(true);
      const designRunBody = JSON.parse(designRunResponseText) as {
        id: string;
        status: string;
      };
      expect(designRunBody.status).toBe("completed");

      // ── 2. Canvas page ─────────────────────────────────────────────────
      await page.goto(`${liveFrontendUrl}/projects/${projectId}/canvas`, {
        waitUntil: "domcontentloaded",
      });
      const canvasResponse = await page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname ===
          `/api/v1/projects/${projectId}/canvas-data`,
        { timeout: 60_000 },
      );
      const canvasResponseText = await canvasResponse.text();
      expect(canvasResponse.ok(), canvasResponseText).toBe(true);
      const canvasBody = JSON.parse(canvasResponseText) as {
        floors?: Array<{
          layout_source_status?: string;
          layout_variant?: string;
          rooms?: unknown[];
        }>;
        run_id?: string | null;
      };
      expect(
        canvasBody.run_id,
        "Visual gate canvas-data must use the UI-created design run",
      ).toBe(designRunBody.id);
      expect(canvasBody.floors?.length).toBeGreaterThan(0);
      for (const floor of canvasBody.floors ?? []) {
        expect(
          floor.layout_source_status,
          "Fresh live Canvas must use persisted Brief geometry",
        ).toBe("persisted_geometry");
        expect(["wet_core_left", "wet_core_right", "area_rows"]).toContain(
          floor.layout_variant,
        );
      }
      await page.waitForTimeout(5_000);
      await assertNoHorizontalOverflow(page);

      // Four-state canvas check:
      // - New project (no design run) → empty state DOM must be visible
      // - Has design run → canvas must have rendered content (not blank)
      // - Workbench visible, canvas blank → HARD FAIL
      // - No empty state, no rendered content → HARD FAIL
      const canvasState = await assertCanvasState(page);
      const viewportFitRatio = Number(
        await page
          .getByTestId("canvas-viewport-fill")
          .getAttribute("data-fit-ratio"),
      );
      expect(
        viewportFitRatio,
        "Generated canvas must fit the viewport; tiny top-left drawings are a visual regression",
      ).toBeGreaterThanOrEqual(0.4);
      const viewportStability = await assertCanvasViewportStable(page);
      await testInfo.attach("canvas-viewport-stability.json", {
        body: Buffer.from(JSON.stringify(viewportStability, null, 2)),
        contentType: "application/json",
      });
      // eslint-disable-next-line no-console
      console.log(
        `[visual-gate] Canvas state: ${canvasState.state} — ${canvasState.description}`,
      );

      const canvasScreenshot = `screenshots/canvas-${testInfo.project.name}.png`;
      await page.screenshot({
        animations: "disabled",
        fullPage: !isMobileViewport,
        path: path.join(VERDICT_DIR, canvasScreenshot),
        timeout: 60_000,
      });
      results.push({
        pageName: "canvas",
        viewport: testInfo.project.name,
        passed: true,
        consoleErrors: errors.length,
        horizontalOverflow: false,
        screenshotPath: canvasScreenshot,
      });

      // ── 3. Documents page ──────────────────────────────────────────────
      const scheduleResponsePromise = page.waitForResponse(
        (response) =>
          apiPath(response.url()) === `/api/v1/projects/${projectId}/schedule`,
        { timeout: 60_000 },
      );
      await page.goto(`${liveFrontendUrl}/projects/${projectId}/documents`, {
        waitUntil: "domcontentloaded",
      });
      const scheduleResponse = await scheduleResponsePromise;
      const scheduleResponseText = await scheduleResponse.text();
      expect(scheduleResponse.ok(), scheduleResponseText).toBe(true);
      const scheduleBody = JSON.parse(scheduleResponseText) as {
        design_run_id?: string | null;
      };
      expect(
        scheduleBody.design_run_id,
        "Documents page must use the UI-created design run",
      ).toBe(designRunBody.id);
      const generateAllButton = page.getByRole("button", {
        name: /Generate all/i,
      });
      await expect(generateAllButton).toBeEnabled({ timeout: 30_000 });
      const generateAllResponsePromise = page.waitForResponse(
        (response) =>
          apiPath(response.url()) ===
            `/api/v1/design-runs/${designRunBody.id}/exports` &&
          response.request().method() === "POST",
        { timeout: 120_000 },
      );
      await generateAllButton.click();
      const generateAllResponse = await generateAllResponsePromise;
      expect(generateAllResponse.ok(), await generateAllResponse.text()).toBe(
        true,
      );
      await page.waitForTimeout(5_000);
      await assertNoHorizontalOverflow(page);
      await expect(page.getByTestId("document-card")).toHaveCount(16, {
        timeout: 60_000,
      });
      const exportsReadback = await page.request.get(
        `${liveApiUrl}/api/v1/design-runs/${designRunBody.id}/exports`,
        { headers: authHeaders },
      );
      expect(exportsReadback.ok(), await exportsReadback.text()).toBe(true);
      const exportRows = (await exportsReadback.json()) as VisualExportRecord[];
      const exportByCode = new Map(
        exportRows.map((row) => [
          String(row.document_code ?? row.doc_code ?? "").toUpperCase(),
          row,
        ]),
      );
      const previewBindings: PreviewExportBinding[] = [];

      for (const documentProof of [
        { code: "SLD", filename: "SLD.pdf" },
        { code: "PIPE-LAYOUT", filename: "PIPE-LAYOUT.pdf" },
      ] as const) {
        const expectedExport = exportByCode.get(documentProof.code);
        expect(
          expectedExport?.id,
          `${documentProof.code} must have a generated export id`,
        ).toBeTruthy();
        expect(
          expectedExport?.file_size_bytes ?? 0,
          `${documentProof.code} export must contain non-trivial bytes`,
        ).toBeGreaterThan(100);
        const card = page
          .getByTestId("document-card")
          .filter({ hasText: documentProof.code });
        const previewButton = card.getByRole("button", { name: "Preview" });
        await expect(previewButton).toBeVisible({ timeout: 60_000 });
        const previewDownloadPromise = page.waitForResponse(
          (response) =>
            apiPath(response.url()) ===
              `/api/v1/exports/${expectedExport!.id}/download` &&
            response.request().method() === "GET",
          { timeout: 120_000 },
        );
        const pdfWorkerResponsePromise =
          documentProof.code === "SLD"
            ? page.waitForResponse(
                (response) =>
                  response.url().includes("/assets/pdf.worker.min-") &&
                  response.url().endsWith(".mjs"),
                { timeout: 120_000 },
              )
            : null;
        await previewButton.click();
        const previewDownload = await previewDownloadPromise;
        expect(
          previewDownload.ok(),
          `${documentProof.code} UI preview download must succeed`,
        ).toBe(true);
        const previewBytes = await readBoundPreviewBlob(
          page,
          expectedExport!.id,
        );
        const pdfEvidence = await inspectDownloadedPdf(
          previewBytes,
          documentProof.code,
        );

        const dialog = page.getByRole("dialog");
        await expect(dialog).toBeVisible({ timeout: 30_000 });
        if (pdfWorkerResponsePromise) {
          const pdfWorkerResponse = await pdfWorkerResponsePromise;
          expect(
            pdfWorkerResponse.ok(),
            "The deployed PDF.js worker asset must load successfully",
          ).toBe(true);
          const workerContentType =
            pdfWorkerResponse.headers()["content-type"] ?? "";
          expect(
            workerContentType,
            "The deployed PDF.js module worker must use a JavaScript MIME type",
          ).toMatch(/^application\/javascript(?:;|$)/i);
        }
        await expect(
          dialog.getByRole("button", {
            name: `Download ${documentProof.filename}`,
          }),
          `${documentProof.code} must expose its canonical download filename`,
        ).toBeVisible({ timeout: 30_000 });
        const pdfMetrics = await assertRenderedPdfCanvas(page);
        previewBindings.push({
          document_code: documentProof.code,
          export_id: expectedExport!.id,
          page_count: pdfEvidence.pageCount,
          pixel_coverage: pdfMetrics.pixelCoverage,
          sha256: pdfEvidence.sha256,
          vector_operation_count: pdfEvidence.vectorOperationCount,
        });
        const previewScreenshot = `screenshots/documents-${documentProof.code}-${testInfo.project.name}.png`;
        await page.screenshot({
          animations: "disabled",
          fullPage: false,
          path: path.join(VERDICT_DIR, previewScreenshot),
          timeout: 60_000,
        });
        results.push({
          pageName: `documents-${documentProof.code}-preview-${pdfMetrics.pixelCoverage.toFixed(4)}`,
          viewport: testInfo.project.name,
          passed: true,
          consoleErrors: errors.length,
          horizontalOverflow: false,
          screenshotPath: previewScreenshot,
        });
        await dialog.getByRole("button", { name: "Close" }).click();
        await expect(dialog).toBeHidden({ timeout: 15_000 });
      }

      const loadScheduleCard = page
        .getByTestId("document-card")
        .filter({ hasText: "LOAD-SCHEDULE" });
      const loadScheduleExport = exportByCode.get("LOAD-SCHEDULE");
      expect(
        loadScheduleExport?.id,
        "LOAD-SCHEDULE must have a generated export id",
      ).toBeTruthy();
      const loadScheduleDownloadPromise = page.waitForResponse(
        (response) =>
          apiPath(response.url()) ===
            `/api/v1/exports/${loadScheduleExport!.id}/download` &&
          response.request().method() === "GET",
        { timeout: 120_000 },
      );
      await loadScheduleCard.getByRole("button", { name: "Preview" }).click();
      const loadScheduleDownload = await loadScheduleDownloadPromise;
      expect(
        loadScheduleDownload.ok(),
        "LOAD-SCHEDULE UI preview download must succeed",
      ).toBe(true);
      const loadScheduleBytes = await readBoundPreviewBlob(
        page,
        loadScheduleExport!.id,
      );
      expect(loadScheduleBytes.subarray(0, 2).toString("ascii")).toBe("PK");
      previewBindings.push({
        document_code: "LOAD-SCHEDULE",
        export_id: loadScheduleExport!.id,
        sha256: sha256Hex(loadScheduleBytes),
      });
      const loadScheduleDialog = page.getByRole("dialog");
      await expect(loadScheduleDialog).toBeVisible({ timeout: 30_000 });
      await expect(
        loadScheduleDialog.getByRole("button", {
          name: "Download LOAD-SCHEDULE.xlsx",
        }),
        "The live workbook preview must expose the canonical XLSX filename",
      ).toBeVisible({ timeout: 30_000 });
      const workbookRows = loadScheduleDialog.locator(
        ".xlsx-preview-table tbody tr",
      );
      await expect(workbookRows.first()).toBeVisible({ timeout: 30_000 });
      expect(
        await workbookRows.count(),
        "The deployed load schedule preview must show real circuit rows",
      ).toBeGreaterThanOrEqual(10);
      await expect(loadScheduleDialog).toContainText("Circuit");
      await expect(loadScheduleDialog).toContainText("CONNECTED LOAD");
      const workbookScreenshot = `screenshots/documents-LOAD-SCHEDULE-${testInfo.project.name}.png`;
      await page.screenshot({
        animations: "disabled",
        fullPage: false,
        path: path.join(VERDICT_DIR, workbookScreenshot),
        timeout: 60_000,
      });
      results.push({
        pageName: "documents-LOAD-SCHEDULE-preview",
        viewport: testInfo.project.name,
        passed: true,
        consoleErrors: errors.length,
        horizontalOverflow: false,
        screenshotPath: workbookScreenshot,
      });
      await loadScheduleDialog.getByRole("button", { name: "Close" }).click();
      await testInfo.attach("preview-export-bindings.json", {
        body: Buffer.from(
          JSON.stringify(
            {
              project_id: projectId,
              spec_id: briefBody.spec_id,
              design_run_id: designRunBody.id,
              bindings: previewBindings,
            },
            null,
            2,
          ),
        ),
        contentType: "application/json",
      });

      const documentsScreenshot = `screenshots/documents-${testInfo.project.name}.png`;
      await page.screenshot({
        animations: "disabled",
        fullPage: !isMobileViewport,
        path: path.join(VERDICT_DIR, documentsScreenshot),
        timeout: 60_000,
      });
      results.push({
        pageName: "documents",
        viewport: testInfo.project.name,
        passed: true,
        consoleErrors: errors.length,
        horizontalOverflow: false,
        screenshotPath: documentsScreenshot,
      });

      // ── Final: assert no console errors and write verdict ──────────────
      const criticalErrors = filterNonCriticalConsoleErrors(
        errors,
        page401Account,
      );
      expect(
        criticalErrors,
        `All pages must have zero critical console errors. Got ${criticalErrors.length}:\n${criticalErrors.join("\n")}`,
      ).toHaveLength(0);
      writeVerdict("journey", results, runId);
    } finally {
      if (cleanupProjectId) {
        await archiveVisualTestProject(page, cleanupProjectId, authHeaders);
      }
    }
  });
});
