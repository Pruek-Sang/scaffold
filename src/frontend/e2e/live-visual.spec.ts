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
const SEED_LIVE_PASSWORD = process.env.SMOKE_SEED_PASSWORD ?? "";
const SEED_LIVE_DISPLAY = "E2E Live Test";
const VISUAL_GATE_BRIEF =
  "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m " +
  "depth 20 m facing north north aligns with front budget 2.5 million " +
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

interface CanvasResponsiveLayoutMetrics extends CanvasViewportMetrics {
  frameHeight: number;
  frameWidth: number;
  gridTemplateColumns: string;
  panelX: number;
  viewportWidth: number;
}

function apiPath(url: string): string {
  return new URL(url).pathname;
}

function sha256Hex(bytes: Buffer): string {
  return createHash("sha256").update(bytes).digest("hex");
}

async function waitForDocumentCardsToBecomeLive(
  page: Page,
  codes: readonly string[],
): Promise<void> {
  await expect
    .poll(
      async () => {
        const statuses = await Promise.all(
          codes.map(async (code) => {
            const card = page
              .getByTestId("document-card")
              .filter({ hasText: code });
            if ((await card.count()) !== 1) {
              return null;
            }
            return card.getAttribute("data-status");
          }),
        );
        return statuses.every((status) => status === "live");
      },
      {
        intervals: [1_000, 2_000, 3_000],
        timeout: 180_000,
      },
    )
    .toBe(true);

  for (const code of codes) {
    const card = page.getByTestId("document-card").filter({ hasText: code });
    await expect(card.getByRole("button", { name: "Preview" })).toBeVisible();
  }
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
  let previous = await readMetrics();
  let consecutiveStableSamples = 0;
  await expect
    .poll(
      async () => {
        const current = await readMetrics();
        const isStable =
          Math.abs(current.width - previous.width) <= 1 &&
          Math.abs(current.height - previous.height) <= 1 &&
          Math.abs(current.scale - previous.scale) <= 0.001 &&
          Math.abs(current.x - previous.x) <= 1 &&
          Math.abs(current.y - previous.y) <= 1;
        consecutiveStableSamples = isStable ? consecutiveStableSamples + 1 : 0;
        previous = current;
        return consecutiveStableSamples;
      },
      {
        intervals: [250],
        message: "Canvas viewport must converge after responsive layout",
        timeout: 10_000,
      },
    )
    .toBeGreaterThanOrEqual(4);

  const before = previous;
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

async function readCanvasResponsiveLayout(
  page: Page,
): Promise<CanvasResponsiveLayoutMetrics> {
  return page.getByTestId("canvas-viewport-fill").evaluate((element) => {
    const frame = element.closest(".canvas-stage-frame");
    const panel = element.closest(".canvas-panel");
    const workbench = element.closest('[data-testid="canvas-workbench"]');
    if (!(frame instanceof HTMLElement) || !(panel instanceof HTMLElement)) {
      throw new Error("Canvas viewport must remain inside its drawing frame");
    }
    if (!(workbench instanceof HTMLElement)) {
      throw new Error(
        "Canvas viewport must remain inside the canvas workbench",
      );
    }
    const panelRect = panel.getBoundingClientRect();
    if (
      element.clientHeight <= 0 ||
      element.clientHeight > frame.clientHeight ||
      element.clientWidth > frame.clientWidth
    ) {
      throw new Error(
        `Canvas viewport (${element.clientWidth}x${element.clientHeight}) must fit inside .canvas-stage-frame (${frame.clientWidth}x${frame.clientHeight})`,
      );
    }
    return {
      // Konva owns .canvas-viewport-fill (inside .canvas-stage-frame below the
      // 60px floating room-selector strip). Compare Stage size to its exact box.
      frameHeight: element.clientHeight,
      frameWidth: element.clientWidth,
      gridTemplateColumns: getComputedStyle(workbench).gridTemplateColumns,
      height: Number(element.getAttribute("data-viewport-height") ?? "0"),
      panelX: Math.round(panelRect.x),
      scale: Number(element.getAttribute("data-stage-scale") ?? "0"),
      viewportWidth: window.innerWidth,
      width: Number(element.getAttribute("data-viewport-width") ?? "0"),
      x: Number(element.getAttribute("data-stage-x") ?? "0"),
      y: Number(element.getAttribute("data-stage-y") ?? "0"),
    };
  });
}

function expectCanvasViewportMatchesFrame(
  metrics: CanvasResponsiveLayoutMetrics,
  label: string,
): void {
  expect(
    Math.abs(metrics.width - metrics.frameWidth),
    `${label}: Canvas Stage width must match its visible drawing frame`,
  ).toBeLessThanOrEqual(1);
  expect(
    Math.abs(metrics.height - metrics.frameHeight),
    `${label}: Canvas Stage height must match its visible drawing frame`,
  ).toBeLessThanOrEqual(1);
}

interface CanvasPixelMetrics {
  architecturalCyanFraction: number;
  chromaticFraction: number;
  darkInkFraction: number;
  lightSheetFraction: number;
  opaqueFraction: number;
  roomFillFraction: number;
  samples: number;
}

interface CanvasAnchorFloor {
  origin_x?: number;
  origin_y?: number;
  openings?: Array<{
    opening_type?: string;
    position_along_wall_m?: number;
    swing_direction?: string | null;
    swing_side?: string | null;
    wall_segment_id?: string;
    width_m?: number;
  }>;
  wall_segments?: Array<{
    end_x?: number;
    end_y?: number;
    start_x?: number;
    start_y?: number;
    wall_segment_id?: string;
  }>;
}

async function assertGeometryPixelAnchors(
  page: Page,
  floor: CanvasAnchorFloor,
): Promise<{
  drawableWallCount: number;
  fullyOpenedWallCount: number;
  fullyOpenedWallHitCount: number;
  openingHitFraction: number;
  renderableOpeningCount: number;
  wallHitFraction: number;
}> {
  const metrics = await page
    .getByTestId("canvas-viewport-fill")
    .evaluate((element, floorData) => {
      const canvas = element.querySelector("canvas");
      if (!(canvas instanceof HTMLCanvasElement)) {
        throw new Error("Canvas scene layer is unavailable");
      }
      const context = canvas.getContext("2d", { willReadFrequently: true });
      if (!context) {
        throw new Error("Canvas 2D context is unavailable");
      }
      const image = context.getImageData(0, 0, canvas.width, canvas.height);
      const cssToPixelX = canvas.width / Math.max(canvas.clientWidth, 1);
      const cssToPixelY = canvas.height / Math.max(canvas.clientHeight, 1);
      const stageScale = Number(element.dataset.stageScale ?? "1");
      const stageX = Number(element.dataset.stageX ?? "0");
      const stageY = Number(element.dataset.stageY ?? "0");
      const metersToPixels = Number(element.dataset.metersToPx ?? "0");
      const planOffsetX = Number(element.dataset.planOffsetX ?? "0");
      const planOffsetY = Number(element.dataset.planOffsetY ?? "0");
      const originX = floorData.origin_x ?? 0;
      const originY = floorData.origin_y ?? 0;
      if (metersToPixels <= 0) {
        throw new Error("Canvas must expose its model-to-pixel scale");
      }
      const walls = floorData.wall_segments ?? [];
      const wallById = new Map(
        walls.map((wall) => [wall.wall_segment_id, wall]),
      );

      const toCanvasPixel = (x: number, y: number) => ({
        x:
          (stageX +
            stageScale * (planOffsetX + (x - originX) * metersToPixels)) *
          cssToPixelX,
        y:
          (stageY +
            stageScale * (planOffsetY + (y - originY) * metersToPixels)) *
          cssToPixelY,
      });
      const hasPixelNear = (
        center: { x: number; y: number },
        radiusCss: number,
        predicate: (
          red: number,
          green: number,
          blue: number,
          alpha: number,
        ) => boolean,
      ) => {
        const radiusX = Math.max(Math.ceil(radiusCss * cssToPixelX), 2);
        const radiusY = Math.max(Math.ceil(radiusCss * cssToPixelY), 2);
        for (
          let y = Math.floor(center.y - radiusY);
          y <= center.y + radiusY;
          y += 1
        ) {
          for (
            let x = Math.floor(center.x - radiusX);
            x <= center.x + radiusX;
            x += 1
          ) {
            if (x < 0 || y < 0 || x >= canvas.width || y >= canvas.height) {
              continue;
            }
            const offset = (y * canvas.width + x) * 4;
            if (
              predicate(
                image.data[offset] ?? 0,
                image.data[offset + 1] ?? 0,
                image.data[offset + 2] ?? 0,
                image.data[offset + 3] ?? 0,
              )
            ) {
              return true;
            }
          }
        }
        return false;
      };

      let wallHits = 0;
      let drawableWallCount = 0;
      const fullyOpenedWallIds = new Set<string>();
      for (const wall of walls) {
        if (
          wall.start_x === undefined ||
          wall.start_y === undefined ||
          wall.end_x === undefined ||
          wall.end_y === undefined
        ) {
          continue;
        }
        if (!wall.wall_segment_id) {
          throw new Error("Persisted wall is missing wall_segment_id");
        }
        const dx = wall.end_x - wall.start_x;
        const dy = wall.end_y - wall.start_y;
        const length = Math.hypot(dx, dy);
        if (length <= 0) {
          throw new Error(
            `Persisted wall ${wall.wall_segment_id} has zero length`,
          );
        }
        // Door/window rendering intentionally erases the parent wall. Probe a
        // declared wall span that is outside every persisted opening instead.
        const openingIntervals = (floorData.openings ?? [])
          .filter((opening) => opening.wall_segment_id === wall.wall_segment_id)
          .map((opening) => {
            const clearanceM = 0.1;
            const start = Math.max(
              0,
              ((opening.position_along_wall_m ?? 0) - clearanceM) / length,
            );
            const end = Math.min(
              1,
              ((opening.position_along_wall_m ?? 0) +
                (opening.width_m ?? 0) +
                clearanceM) /
                length,
            );
            return { end, start };
          })
          .sort((left, right) => left.start - right.start);
        const drawableSpans: Array<{ end: number; start: number }> = [];
        let cursor = 0;
        for (const interval of openingIntervals) {
          if (interval.start > cursor) {
            drawableSpans.push({ end: interval.start, start: cursor });
          }
          cursor = Math.max(cursor, interval.end);
        }
        if (cursor < 1) {
          drawableSpans.push({ end: 1, start: cursor });
        }
        const anchorSpan = drawableSpans.reduce<{
          end: number;
          start: number;
        } | null>(
          (longest, span) =>
            !longest || span.end - span.start > longest.end - longest.start
              ? span
              : longest,
          null,
        );
        if (!anchorSpan || anchorSpan.end - anchorSpan.start < 0.015) {
          fullyOpenedWallIds.add(wall.wall_segment_id);
          continue;
        }
        drawableWallCount += 1;
        const anchorFraction = (anchorSpan.start + anchorSpan.end) / 2;
        const anchor = toCanvasPixel(
          wall.start_x + dx * anchorFraction,
          wall.start_y + dy * anchorFraction,
        );
        if (
          hasPixelNear(
            anchor,
            4,
            (red, green, blue, alpha) =>
              alpha > 32 && red < 110 && green < 110 && blue < 110,
          )
        ) {
          wallHits += 1;
        }
      }

      let openingHits = 0;
      let renderableOpeningCount = 0;
      const fullyOpenedWallHits = new Set<string>();
      for (const opening of floorData.openings ?? []) {
        const wall = wallById.get(opening.wall_segment_id);
        if (
          !wall ||
          wall.start_x === undefined ||
          wall.start_y === undefined ||
          wall.end_x === undefined ||
          wall.end_y === undefined
        ) {
          continue;
        }
        const dx = wall.end_x - wall.start_x;
        const dy = wall.end_y - wall.start_y;
        const length = Math.hypot(dx, dy);
        if (length <= 0) {
          continue;
        }
        const openingType = opening.opening_type?.toLowerCase();
        if (
          openingType !== "door" &&
          openingType !== "window" &&
          openingType !== "opening"
        ) {
          continue;
        }
        const openingWidth = opening.width_m ?? 0;
        if (openingWidth <= 0) {
          continue;
        }
        const tangent = { x: dx / length, y: dy / length };
        const normal = { x: -tangent.y, y: tangent.x };
        const startOffset = opening.position_along_wall_m ?? 0;
        const openingStart = {
          x: wall.start_x + tangent.x * startOffset,
          y: wall.start_y + tangent.y * startOffset,
        };
        const probePoint =
          openingType === "window"
            ? {
                x:
                  openingStart.x +
                  tangent.x * (openingWidth / 2) +
                  normal.x * 0.035,
                y:
                  openingStart.y +
                  tangent.y * (openingWidth / 2) +
                  normal.y * 0.035,
              }
            : openingType === "opening"
              ? {
                  x: openingStart.x + tangent.x * (openingWidth / 2),
                  y: openingStart.y + tangent.y * (openingWidth / 2),
                }
              : (() => {
                  const hingeOnRight =
                    opening.swing_side?.toLowerCase() === "right";
                  const opensOutward =
                    opening.swing_direction?.toLowerCase() === "outward";
                  const hinge = hingeOnRight
                    ? {
                        x: openingStart.x + tangent.x * openingWidth,
                        y: openingStart.y + tangent.y * openingWidth,
                      }
                    : openingStart;
                  const swingNormal = opensOutward
                    ? { x: -normal.x, y: -normal.y }
                    : normal;
                  return {
                    x: hinge.x + swingNormal.x * (openingWidth / 2),
                    y: hinge.y + swingNormal.y * (openingWidth / 2),
                  };
                })();
        const anchor = toCanvasPixel(probePoint.x, probePoint.y);
        renderableOpeningCount += 1;
        if (
          hasPixelNear(anchor, 10, (red, green, blue, alpha) => {
            if (alpha <= 32) {
              return false;
            }
            const expectedColors =
              openingType === "window"
                ? [[14, 116, 144]]
                : openingType === "opening"
                  ? [[71, 85, 105]]
                  : [
                      [154, 91, 36],
                      [183, 121, 31],
                    ];
            return expectedColors.some(
              ([expectedRed, expectedGreen, expectedBlue]) =>
                Math.abs(red - expectedRed) <= 28 &&
                Math.abs(green - expectedGreen) <= 28 &&
                Math.abs(blue - expectedBlue) <= 28,
            );
          })
        ) {
          openingHits += 1;
          if (fullyOpenedWallIds.has(opening.wall_segment_id ?? "")) {
            fullyOpenedWallHits.add(opening.wall_segment_id ?? "");
          }
        }
      }

      return {
        drawableWallCount,
        fullyOpenedWallCount: fullyOpenedWallIds.size,
        fullyOpenedWallHitCount: fullyOpenedWallHits.size,
        openingHitFraction: openingHits / Math.max(renderableOpeningCount, 1),
        renderableOpeningCount,
        wallHitFraction: wallHits / Math.max(drawableWallCount, 1),
      };
    }, floor);

  expect(
    metrics.drawableWallCount,
    "At least one persisted wall span must remain visibly rendered outside openings",
  ).toBeGreaterThan(0);
  expect(
    metrics.wallHitFraction,
    "Persisted wall coordinates must produce dark pixels at their rendered anchors",
  ).toBeGreaterThanOrEqual(0.75);
  expect(
    metrics.fullyOpenedWallHitCount,
    "A wall consumed by door/window openings must still prove a visible persisted opening",
  ).toBe(metrics.fullyOpenedWallCount);
  expect(
    metrics.openingHitFraction,
    "Persisted opening coordinates must produce door/window pixels at their rendered anchors",
  ).toBeGreaterThanOrEqual(0.6);
  expect(
    metrics.renderableOpeningCount,
    "Brief-derived floor must include at least one renderable door or window",
  ).toBeGreaterThan(0);
  return metrics;
}

async function assertArchitecturalCanvasPixels(
  page: Page,
): Promise<CanvasPixelMetrics> {
  const metrics = await page
    .getByTestId("canvas-viewport-fill")
    .locator("canvas")
    .first()
    .evaluate((canvas: HTMLCanvasElement) => {
      const context = canvas.getContext("2d", { willReadFrequently: true });
      if (!context) {
        throw new Error("Canvas 2D context is unavailable");
      }
      const image = context.getImageData(0, 0, canvas.width, canvas.height);
      const step = Math.max(
        1,
        Math.floor(Math.min(canvas.width, canvas.height) / 240),
      );
      let samples = 0;
      let opaque = 0;
      let lightSheet = 0;
      let darkInk = 0;
      let chromatic = 0;
      let roomFill = 0;
      let architecturalCyan = 0;
      const roomFillPalette = [
        [232, 238, 245],
        [242, 238, 230],
        [245, 232, 226],
        [246, 237, 206],
        [221, 241, 242],
        [232, 229, 242],
        [228, 231, 235],
      ];
      const near = (
        actualRed: number,
        actualGreen: number,
        actualBlue: number,
        target: number[],
        tolerance: number,
      ) =>
        Math.abs(actualRed - target[0]) <= tolerance &&
        Math.abs(actualGreen - target[1]) <= tolerance &&
        Math.abs(actualBlue - target[2]) <= tolerance;
      for (let y = 0; y < canvas.height; y += step) {
        for (let x = 0; x < canvas.width; x += step) {
          const offset = (y * canvas.width + x) * 4;
          const red = image.data[offset];
          const green = image.data[offset + 1];
          const blue = image.data[offset + 2];
          const alpha = image.data[offset + 3];
          samples += 1;
          if (alpha < 16) {
            continue;
          }
          opaque += 1;
          if (red > 225 && green > 225 && blue > 225) {
            lightSheet += 1;
          }
          if (red < 95 && green < 95 && blue < 95) {
            darkInk += 1;
          }
          if (Math.max(red, green, blue) - Math.min(red, green, blue) >= 8) {
            chromatic += 1;
          }
          if (
            roomFillPalette.some((target) => near(red, green, blue, target, 5))
          ) {
            roomFill += 1;
          }
          if (
            near(red, green, blue, [39, 130, 164], 12) ||
            near(red, green, blue, [14, 116, 144], 12)
          ) {
            architecturalCyan += 1;
          }
        }
      }
      return {
        architecturalCyanFraction: architecturalCyan / samples,
        chromaticFraction: chromatic / samples,
        darkInkFraction: darkInk / samples,
        lightSheetFraction: lightSheet / samples,
        opaqueFraction: opaque / samples,
        roomFillFraction: roomFill / samples,
        samples,
      };
    });

  expect(
    metrics.opaqueFraction,
    "Canvas must render an opaque drawing sheet",
  ).toBeGreaterThan(0.2);
  expect(
    metrics.lightSheetFraction,
    "Canvas must visibly use a white drawing surface",
  ).toBeGreaterThan(0.12);
  expect(
    metrics.darkInkFraction,
    "Canvas must contain visible wall and annotation ink",
  ).toBeGreaterThan(0.001);
  expect(
    metrics.chromaticFraction,
    "Canvas must contain visible room and dimension colour",
  ).toBeGreaterThan(0.004);
  expect(
    metrics.roomFillFraction,
    "Canvas must render the architectural room-fill palette, not generic UI colour alone",
  ).toBeGreaterThan(0.004);
  expect(
    metrics.architecturalCyanFraction,
    "Canvas must render source dimensions or window detail in architectural cyan",
  ).toBeGreaterThan(0.00005);
  return metrics;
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
    { headers: authHeaders, timeout: 60_000 },
  );
  expect(
    deleteResponse.status(),
    "Visual live cleanup must archive only the project created by this test",
  ).toBe(204);

  const readbackResponse = await page.request.get(
    `${liveApiUrl}/api/v1/projects/${projectId}`,
    { headers: authHeaders, timeout: 60_000 },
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
      // Chromium leaves the address out of the text of a failed request.
      const { url } = msg.location();
      const source = msg.text().startsWith("Failed to load resource") && url;
      errors.push(`[${msg.type()}] ${msg.text()}${source ? ` ${url}` : ""}`);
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
      // A run that passes shows them too. The path holds no query and no token.
      console.log(`[visual-gate] 401 ${response.request().method()} ${pathname}`);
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
    const agy = process.env.AGY_TEST === "true";
    const title = "SCAFFOLD | Residential BIM Workspace";
    await expect(page).toHaveTitle(agy ? "[AGY TEST] " + title : title);
    if (agy) {
      await expect(page.locator(".auth-card .eyebrow")).toContainText("AGY TEST");
    } else {
      await expect(page.getByText(/AGY TEST/i)).toHaveCount(0);
    }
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

      const runButton = page.getByTestId("brief-run-design-model-button");
      await expect(runButton).toBeEnabled({ timeout: 30_000 });
      const designRunResponse =
        await test.step("Create one design run and wait for its response", async () => {
          // The tablet run on build f5aa373b returned 201 after 183.743 s.
          // Allow four minutes for this single POST within the six-minute
          // journey. Keep the slow-response warning and never resubmit.
          const start = Date.now();
          const [response] = await Promise.all([
            page.waitForResponse(
              (r) =>
                apiPath(r.url()) ===
                  `/api/v1/projects/${projectId}/design-runs` &&
                r.request().method() === "POST",
              { timeout: 240_000 },
            ),
            runButton.click(),
          ]);
          const elapsed = Date.now() - start;
          if (elapsed > 120_000) {
            console.warn(`[visual-gate] slow design-runs POST: ${elapsed} ms`);
          }
          return response;
        });
      const designRunResponseText = await designRunResponse.text();
      expect(designRunResponse.ok(), designRunResponseText).toBe(true);
      const designRunBody = JSON.parse(designRunResponseText) as {
        id: string;
        status: string;
      };
      expect(designRunBody.status).toBe("completed");

      // ── 2. Canvas page ─────────────────────────────────────────────────
      // Register the observer before navigation. A fast response can precede
      // DOMContentLoaded, especially when the application shell is cached.
      const [canvasResponse] = await Promise.all([
        page.waitForResponse(
          (response) =>
            apiPath(response.url()) ===
              `/api/v1/projects/${projectId}/canvas-data` &&
            response.request().method() === "GET",
          { timeout: 60_000 },
        ),
        page.goto(`${liveFrontendUrl}/projects/${projectId}/canvas`, {
          waitUntil: "domcontentloaded",
        }),
      ]);
      const canvasResponseText = await canvasResponse.text();
      expect(canvasResponse.ok(), canvasResponseText).toBe(true);
      const canvasBody = JSON.parse(canvasResponseText) as {
        floors?: Array<{
          floor_id?: string;
          floor_name?: string;
          circulation_component_count?: number;
          circulation_connected_room_count?: number;
          circulation_room_count?: number;
          circulation_status?: "complete" | "incomplete" | "empty";
          geometry_lineage_status?: string;
          layout_source_status?: string;
          layout_variant?: string;
          origin_x?: number;
          origin_y?: number;
          openings?: Array<{
            design_run_id?: string | null;
            opening_type?: string;
            position_along_wall_m?: number;
            source_spec_id?: string;
            wall_segment_id?: string;
            width_m?: number;
          }>;
          rooms?: Array<{
            design_run_id?: string | null;
            dimension_source?: string;
            geometry_lineage_status?: string;
            room_id?: string;
            source_spec_id?: string;
            source_status?: string;
          }>;
          wall_segments?: Array<{
            design_run_id?: string | null;
            end_x?: number;
            end_y?: number;
            source_spec_id?: string;
            start_x?: number;
            start_y?: number;
            wall_segment_id?: string;
          }>;
        }>;
        run_id?: string | null;
      };
      expect(
        canvasBody.run_id,
        "Visual gate canvas-data must use the UI-created design run",
      ).toBe(designRunBody.id);
      expect(canvasBody.floors?.length).toBeGreaterThan(0);
      for (const floor of canvasBody.floors ?? []) {
        if ((floor.rooms?.length ?? 0) === 0) {
          expect(floor.layout_source_status).toBe("empty");
          expect(floor.geometry_lineage_status).toBe("empty");
          expect(floor.circulation_status).toBe("empty");
          expect(floor.wall_segments ?? []).toHaveLength(0);
          expect(floor.openings ?? []).toHaveLength(0);
          continue;
        }
        expect(
          floor.layout_source_status,
          "Fresh live Canvas must use persisted Brief geometry",
        ).toBe("persisted_geometry");
        expect(
          ["run_scoped", "baseline_room_units", "mixed_atomic_room_units"],
          "Fresh live Canvas must expose an explicitly complete atomic geometry lineage",
        ).toContain(floor.geometry_lineage_status);
        expect(["wet_core_left", "wet_core_right", "area_rows"]).toContain(
          floor.layout_variant,
        );
        expect(
          floor.circulation_status,
          "Fresh live Canvas must expose a connected preliminary circulation baseline",
        ).toBe("complete");
        expect(floor.circulation_connected_room_count).toBe(
          floor.circulation_room_count,
        );
        expect(floor.circulation_component_count).toBe(1);
        for (const room of floor.rooms ?? []) {
          expect(room.source_spec_id).toBe(briefBody.spec_id);
          expect(room.design_run_id).toBe(designRunBody.id);
          expect(room.source_status).toBeTruthy();
          expect(room.geometry_lineage_status).not.toBe("incomplete");
          expect([
            "persisted_room",
            "persisted_boundary",
            "run_calculation",
          ]).toContain(room.dimension_source);
        }
        const wallIds = new Set(
          (floor.wall_segments ?? []).map((wall) => wall.wall_segment_id),
        );
        expect(
          wallIds.size,
          "Visual gate needs persisted wall geometry",
        ).toBeGreaterThan(0);
        expect(
          floor.openings?.length ?? 0,
          "Visual gate needs persisted door/window geometry",
        ).toBeGreaterThan(0);
        for (const wall of floor.wall_segments ?? []) {
          expect(wall.source_spec_id).toBe(briefBody.spec_id);
          expect(wall.design_run_id).toBe(designRunBody.id);
        }
        for (const opening of floor.openings ?? []) {
          expect(wallIds.has(opening.wall_segment_id)).toBe(true);
          expect(opening.source_spec_id).toBe(briefBody.spec_id);
          expect(opening.design_run_id).toBe(designRunBody.id);
        }
      }
      await page.waitForTimeout(5_000);
      await assertNoHorizontalOverflow(page);

      // Four-state canvas check:
      // - New project (no design run) → empty state DOM must be visible
      // - Has design run → canvas must have rendered content (not blank)
      // - Workbench visible, canvas blank → HARD FAIL
      // - No empty state, no rendered content → HARD FAIL
      const canvasState = await assertCanvasState(page);
      const originalCanvasViewport = page.viewportSize();
      const canvasPanelBox = await page
        .getByRole("region", { name: "2D model canvas" })
        .boundingBox();
      const toolsBox = await page
        .getByRole("region", { name: "Canvas tools" })
        .boundingBox();
      expect(canvasPanelBox).not.toBeNull();
      expect(toolsBox).not.toBeNull();
      expect(
        (canvasPanelBox?.y ?? 0) <= (toolsBox?.y ?? 0) + 1,
        "Responsive Canvas must stay above the tool catalog in the first viewport",
      ).toBe(true);

      for (const [floorIndex, activeFloor] of (
        canvasBody.floors ?? []
      ).entries()) {
        if ((activeFloor.rooms?.length ?? 0) === 0) {
          continue;
        }
        await page.getByTestId(`canvas-floor-tab-${floorIndex}`).click();
        const canvasViewport = page.getByTestId("canvas-viewport-fill");
        await expect(canvasViewport).toHaveAttribute(
          "data-floor-id",
          activeFloor.floor_id ?? "",
        );
        await expect(canvasViewport).toHaveAttribute(
          "data-architectural-detail",
          "rendered",
        );
        await expect(canvasViewport).toHaveAttribute(
          "data-wall-count",
          String(activeFloor.wall_segments?.length ?? 0),
        );
        await expect(canvasViewport).toHaveAttribute(
          "data-opening-count",
          String(activeFloor.openings?.length ?? 0),
        );
        await expect(canvasViewport).toHaveAttribute(
          "data-invalid-opening-count",
          "0",
        );
        expect(
          Number(
            await canvasViewport.getAttribute(
              "data-rendered-plan-detail-count",
            ),
          ),
          `${activeFloor.floor_name ?? floorIndex} must render Brief-derived room-use plan detail`,
        ).toBeGreaterThan(0);
        const viewportFitRatio = Number(
          await canvasViewport.getAttribute("data-fit-ratio"),
        );
        expect(
          viewportFitRatio,
          `Generated ${activeFloor.floor_name ?? floorIndex} must fit the viewport`,
        ).toBeGreaterThanOrEqual(0.4);
        expect(
          viewportFitRatio,
          `Generated ${activeFloor.floor_name ?? floorIndex} must not overflow the fitted viewport`,
        ).toBeLessThanOrEqual(1.01);
        const viewportStability = await assertCanvasViewportStable(page);
        const fittedScale = Number(
          await canvasViewport.getAttribute("data-stage-scale"),
        );
        const zoomDirection = fittedScale < 2.3 ? "in" : "out";
        await page
          .getByRole("button", {
            name: zoomDirection === "in" ? "Zoom in" : "Zoom out",
          })
          .click();
        const zoomedScale = expect.poll(
          async () =>
            Number(await canvasViewport.getAttribute("data-stage-scale")),
          {
            message: "Canvas zoom control must change the rendered scale",
          },
        );
        if (zoomDirection === "in") {
          await zoomedScale.toBeGreaterThan(fittedScale);
        } else {
          await zoomedScale.toBeLessThan(fittedScale);
        }
        await page.getByRole("button", { name: "Fit drawing" }).click();
        await expect
          .poll(
            async () =>
              Math.abs(
                Number(await canvasViewport.getAttribute("data-stage-scale")) -
                  fittedScale,
              ),
            {
              message:
                "Fit drawing must restore the source-derived floor transform",
            },
          )
          .toBeLessThan(0.002);
        const postControlStability = await assertCanvasViewportStable(page);
        const canvasPixelMetrics = await assertArchitecturalCanvasPixels(page);
        const anchorMetrics = await assertGeometryPixelAnchors(
          page,
          activeFloor,
        );
        await testInfo.attach(`canvas-floor-${floorIndex}-evidence.json`, {
          body: Buffer.from(
            JSON.stringify(
              {
                anchorMetrics,
                canvasPixelMetrics,
                postControlStability,
                viewportStability,
                zoomDirection,
              },
              null,
              2,
            ),
          ),
          contentType: "application/json",
        });
        await page.screenshot({
          animations: "disabled",
          fullPage: false,
          path: path.join(
            VERDICT_DIR,
            `screenshots/canvas-floor-${floorIndex}-${testInfo.project.name}.png`,
          ),
          timeout: 60_000,
        });
      }
      if (originalCanvasViewport) {
        const preResizeStability = await assertCanvasViewportStable(page);
        const preResizeLayout = await readCanvasResponsiveLayout(page);
        expectCanvasViewportMatchesFrame(preResizeLayout, "Before resize");
        const alternateViewport = {
          height: Math.max(720, originalCanvasViewport.height),
          width: originalCanvasViewport.width >= 900 ? 760 : 1280,
        };
        await page.setViewportSize(alternateViewport);
        await assertNoHorizontalOverflow(page);
        const alternateStability = await assertCanvasViewportStable(page);
        const alternateLayout = await readCanvasResponsiveLayout(page);
        expectCanvasViewportMatchesFrame(alternateLayout, "After resize");
        expect(
          Math.abs(
            alternateLayout.viewportWidth - preResizeLayout.viewportWidth,
          ),
          "Responsive proof must exercise a genuinely different browser viewport",
        ).toBeGreaterThan(200);
        if (
          preResizeLayout.viewportWidth <= 1180 !==
          alternateLayout.viewportWidth <= 1180
        ) {
          expect(
            alternateLayout.gridTemplateColumns,
            "Canvas workbench must switch its layout at the responsive breakpoint",
          ).not.toBe(preResizeLayout.gridTemplateColumns);
        }
        await page.setViewportSize(originalCanvasViewport);
        const restoredStability = await assertCanvasViewportStable(page);
        const restoredLayout = await readCanvasResponsiveLayout(page);
        expectCanvasViewportMatchesFrame(restoredLayout, "After restore");
        expect(
          Math.abs(
            restoredLayout.viewportWidth - preResizeLayout.viewportWidth,
          ),
          "Browser viewport must restore after the responsive proof",
        ).toBeLessThanOrEqual(1);
        const responsiveTransformDelta = {
          scale: Math.abs(
            alternateStability.after.scale - restoredStability.after.scale,
          ),
          x: Math.abs(alternateStability.after.x - restoredStability.after.x),
          y: Math.abs(alternateStability.after.y - restoredStability.after.y),
        };
        await testInfo.attach("canvas-responsive-refit-evidence.json", {
          body: Buffer.from(
            JSON.stringify(
              {
                alternateStability,
                alternateViewport,
                alternateLayout,
                preResizeLayout,
                responsiveTransformDelta,
                restoredLayout,
                restoredStability,
              },
              null,
              2,
            ),
          ),
          contentType: "application/json",
        });
        // A responsive reflow can preserve an identically sized drawing frame.
        // In that case a stable, source-derived transform is the correct result;
        // frame-to-stage equality above proves the Stage did not retain stale size.
      }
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
      for (const code of ["SLD", "PIPE-LAYOUT", "LOAD-SCHEDULE"]) {
        const card = page.getByTestId("document-card").filter({
          has: page.getByText(code, { exact: true }),
        });
        const issued = page.waitForResponse(
          (response) =>
            apiPath(response.url()) ===
              "/api/v1/design-runs/" + designRunBody.id + "/exports/" + code &&
            response.request().method() === "POST",
          { timeout: 120_000 },
        );
        await card
          .getByRole("button", { name: "Generate", exact: true })
          .click();
        const response = await issued;
        expect(response.ok(), await response.text()).toBe(true);
        await expect(card).toHaveAttribute("data-status", "live", {
          timeout: 120_000,
        });
      }
      await waitForDocumentCardsToBecomeLive(page, [
        "SLD",
        "PIPE-LAYOUT",
        "LOAD-SCHEDULE",
      ]);
      await assertNoHorizontalOverflow(page);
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
          ).toMatch(/^(?:application|text)\/javascript(?:;|$)/i);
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
      await expect(loadScheduleDialog).toContainText(/CKT|Circuit/i);
      await expect(loadScheduleDialog).toContainText("C-01");
      await expect(loadScheduleDialog).toContainText(
        /PANEL BOARD LP-1|LOAD SCHEDULE|CONNECTED LOAD/i,
      );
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
