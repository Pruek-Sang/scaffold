# SCAFFOLD Visual Live Gate

**Document:** `src/docs/testing/SCAFFOLD_VISUAL_LIVE_GATE.md`  
**Status:** REVIEWED v1.1 - implementation contract  
**Scope:** post-deploy live visual acceptance only  
**Audience:** Cipher, Antigravity, frontend implementer, reviewer, CD maintainer  
**Last checked against repo:** 2026-05-26

This contract turns visual breakage into a post-deploy failure. It is not a
general design guide and it is not a replacement for functional E2E tests.

The gate must run after CD against the deployed frontend/API. A local pass is
not sufficient for final acceptance.

---

## 1. Current Repo Reality

These facts were checked against the current codebase before this contract was
rewritten:

| Area | Current reality | Impact |
|---|---|---|
| Workflow | Active post-deploy jobs live in `.github/workflows/ci-cd.yml` | Do not create a detached `.github/workflows/post-deploy-live.yml` unless the pipeline is explicitly split later. |
| Existing live E2E | `post-deploy-live-e2e` runs `npx playwright test e2e/live-integration.spec.ts --project=chromium --workers=1` | Keep this path working. Do not rename/remove the `chromium` project. |
| Playwright config | `src/frontend/playwright.config.ts` defines `chromium` and three visual projects | Keep the existing projects and viewports intact. |
| Evidence mode | Live mode keeps screenshots and network/API proof; trace/video are retained on failure | Successful trace/video from every test duplicated smaller verdict and screenshot evidence and exceeded the Phase 28I cost envelope. |
| Existing helpers | No current `attachConsoleNetworkMonitor`, `assertWithinViewport`, `registerAndLogin`, or `generateTestUser` helper was found | Implement helpers in `src/frontend/e2e/helpers/` or inline them in the new spec. Do not import helpers that do not exist. |
| Stable selectors | Some selectors exist, but many proposed selectors do not | Prefer accessible role/text locators. Add `data-testid` only where required and keep names stable. |
| DXF download behavior | `live-integration.spec.ts` already validates raw DXF or ZIP-wrapped DXF via `validateDxfOrZip()` | Visual gate should not regress this behavior or assume FLR-PLAN-DXF is always a raw `.dxf` byte stream. |

---

## 2. Non-Negotiable Rules

1. This is a post-CD test. It must run against `LIVE_FRONTEND_URL` and
   `LIVE_API_URL`, not local mocks.
2. No `page.route()` or fake API responses.
3. No fake `localStorage` auth. Use the same real auth path as the current live
   E2E flow.
4. No broad skip. Missing required env must fail the job.
5. No "if present then check" for current visual requirements.
6. A console error, page error, blank canvas, horizontal overflow, or missing
   required screenshot is a test failure.
7. If a page or document is not supported yet, write `NEEDS_EVIDENCE` to the
   evidence verdict. Do not mark it PASS.
8. Do not weaken existing `post-deploy-live-e2e`, file-open, catalog guard, or
   post-deploy gate jobs.

---

## 3. Visual Gate Coverage

The gate must cover the pages users actually touch in the live flow:

| Page / state | Required proof |
|---|---|
| Login/register | Real page loads as SPA, no XML fallback, auth form visible, no console/page errors. |
| Project/brief entry | Main shell visible, brief input usable, no layout collapse. |
| Brief conversation | User text submitted, response/citation area does not overlap or clip. |
| Canvas | Canvas or preview area visible and nonblank; no offscreen toolbar or horizontal overflow. |
| Documents | Document cards/list visible, download controls reachable, no clipped titles/actions. |
| Error/empty state, when naturally encountered | User-readable state visible and not raw stack/JSON. |

Minimum viewport matrix:

| Project | Viewport |
|---|---|
| `visual-desktop` | 1440 x 900 |
| `visual-tablet` | 768 x 1024 |
| `visual-mobile` | 390 x 844 |

The existing `chromium` project must remain available for the current live E2E.

---

## 4. Playwright Config Contract

Implementation target: `src/frontend/playwright.config.ts`

Required changes:

1. Preserve the current `chromium` project.
2. Add visual-only projects:
   - `visual-desktop`
   - `visual-tablet`
   - `visual-mobile`
3. Enable JUnit/HTML/JSON reporters for the visual gate without breaking the
   current GitHub reporter behavior.
4. Preserve required live evidence capture while bounding storage:
   - screenshot on in live mode
   - trace and video retained on failure, including retries
   - network/API response receipt and artifact hashes retained for successful flows
   - no missing required proof may be silently dropped to satisfy a byte cap

Recommended pattern:

```ts
const isLive = process.env.SCAFFOLD_LIVE_E2E === "1";
const isVisualGate = process.env.SCAFFOLD_VISUAL_LIVE_GATE === "1";

reporter: isVisualGate
  ? [
      ["list"],
      ["junit", { outputFile: "test-results/visual-junit.xml" }],
      ["json", { outputFile: "test-results/visual-results.json" }],
      ["html", { outputFolder: "playwright-report", open: "never" }],
    ]
  : process.env.CI
    ? "github"
    : "list";
```

Do not remove the existing `chromium` project.

---

## 5. Live Visual Spec Contract

Implementation target: `src/frontend/e2e/live-visual.spec.ts`

The spec must:

1. Read `PLAYWRIGHT_BASE_URL` or `LIVE_FRONTEND_URL`.
2. Read `LIVE_API_URL`.
3. Fail if required env is missing.
4. Use real auth and real API/network calls.
5. Capture console errors and page errors before navigation.
6. Assert console/page errors are empty at the end of every test.
7. Capture screenshot evidence for every tested page and viewport.
8. Save a machine-readable verdict file under `src/frontend/e2e/evidence/`.

Minimum helper assertions:

```ts
async function assertNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return { scrollWidth: doc.scrollWidth, clientWidth: doc.clientWidth };
  });
  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth + 1);
}

async function assertElementWithinViewport(locator: Locator, label: string): Promise<void> {
  const box = await locator.boundingBox();
  expect(box, `${label} has no bounding box`).not.toBeNull();
  if (!box) return;
  const viewport = locator.page().viewportSize();
  expect(viewport, "viewport missing").not.toBeNull();
  if (!viewport) return;
  expect(box.x, `${label} left is offscreen`).toBeGreaterThanOrEqual(0);
  expect(box.y, `${label} top is offscreen`).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width, `${label} right is offscreen`).toBeLessThanOrEqual(viewport.width + 1);
  expect(box.y + box.height, `${label} bottom is offscreen`).toBeLessThanOrEqual(viewport.height + 1);
}
```

Canvas nonblank check:

```ts
const pixels = await canvas.evaluate((node: HTMLCanvasElement) => {
  const ctx = node.getContext("2d");
  if (!ctx) return { sampled: 0, nonBlank: 0 };
  const { width, height } = node;
  const image = ctx.getImageData(0, 0, width, height).data;
  let sampled = 0;
  let nonBlank = 0;
  for (let i = 0; i < image.length; i += 4 * 200) {
    sampled += 1;
    if (image[i] !== 255 || image[i + 1] !== 255 || image[i + 2] !== 255) {
      nonBlank += 1;
    }
  }
  return { sampled, nonBlank };
});
expect(pixels.nonBlank).toBeGreaterThan(0);
```

If the canvas implementation is SVG/Konva wrapper instead of a direct canvas,
the test may use screenshot pixel checks, but it must still prove nonblank
rendering.

---

## 6. Selector Contract

Do not assume these selectors already exist. The implementer must inspect the
frontend and choose one of two approaches:

1. Prefer accessible selectors:
   - roles: `button`, `navigation`, `main`, `textbox`, `heading`
   - labels and visible text
2. Add stable `data-testid` only where accessible selectors are not stable
   enough.

If adding `data-testid`, use this stable set:

| Area | Suggested `data-testid` |
|---|---|
| App shell | `app-shell` |
| Main content | `main-content` |
| Primary nav | `primary-nav` |
| Brief page | `brief-page` |
| Brief input | existing `brief-input` |
| Brief send | existing `brief-send-button` |
| Canvas page | `canvas-page` |
| Canvas workbench | existing `canvas-workbench` |
| Canvas stage | `canvas-stage` |
| Documents page | `documents-page` |
| Documents browser | existing `documents-browser` |
| Document card | existing `document-card` |

Adding test IDs is product code. It must be minimal and must not alter behavior.

---

## 7. CD Job Contract

Implementation target: `.github/workflows/ci-cd.yml`

Add a new job named `post-deploy-live-visual` after deploy and before the final
post-deploy gate.

It must:

1. Use the same deployed URLs as `post-deploy-live-e2e`.
2. Run on a reliable Playwright-capable runner.
3. Install Playwright browsers and system dependencies.
4. Run:

```bash
npx playwright test e2e/live-visual.spec.ts \
  --project=visual-desktop \
  --project=visual-tablet \
  --project=visual-mobile \
  --workers=1
```

5. Set:

```yaml
SCAFFOLD_LIVE_E2E: "1"
SCAFFOLD_VISUAL_LIVE_GATE: "1"
PLAYWRIGHT_BASE_URL: ${{ needs.deploy.outputs.frontend_url }}
LIVE_FRONTEND_URL: ${{ needs.deploy.outputs.frontend_url }}
LIVE_API_URL: ${{ needs.deploy.outputs.gateway_url }}
```

6. Upload artifacts with `if: always()`:
   - `src/frontend/playwright-report/**`
   - `src/frontend/test-results/**`
   - `src/frontend/e2e/evidence/**`

7. Add `post-deploy-live-visual` to `post-deploy-live-gate.needs`.

The gate must fail when `post-deploy-live-visual` is not `success`.

---

## 8. Skip Count Contract

The visual gate must not pass because all tests skipped.

Required:

1. Generate JUnit XML from the actual Playwright run.
2. Parse the JUnit XML after the run.
3. Fail if:
   - total tests is zero
   - skipped current tests is greater than zero
   - the XML file is missing

Suggested script path:

```text
scratch/governance/assert_playwright_junit_no_skips.js
```

Do not use collection-only checks as proof. Collection proves tests exist, not
that they ran.

---

## 9. Evidence Contract

The visual gate must write or upload:

```text
src/frontend/e2e/evidence/live-visual/
  run-context.json
  visual-verdict.json
  console-errors.json
  screenshots/
  network/
```

`visual-verdict.json` minimum schema:

```json
{
  "verdict": "PASS",
  "run_id": "github-actions-run-id",
  "frontend_url": "https://...",
  "api_url": "https://...",
  "viewports": ["visual-desktop", "visual-tablet", "visual-mobile"],
  "pages_checked": ["login", "brief", "canvas", "documents"],
  "console_error_count": 0,
  "page_error_count": 0,
  "horizontal_overflow_count": 0,
  "blank_canvas_count": 0,
  "screenshots": []
}
```

If any required proof is missing, verdict must be `FAIL` or `NEEDS_EVIDENCE`,
not `PASS`.

---

## 10. What This Gate Catches

This gate is designed to catch:

1. Deployed frontend returns XML or broken shell.
2. Desktop passes but mobile/tablet layout collapses.
3. Horizontal overflow.
4. Main content hidden behind nav/header.
5. Text/button clipping.
6. Console errors and page errors.
7. Blank canvas/preview.
8. Missing visual evidence artifacts.
9. All-tests-skipped false green.

It is not yet a pixel-perfect screenshot baseline system. That can be added
later as a separate visual regression suite with controlled baselines.

---

## 11. Acceptance Criteria

The Visual Live Gate is accepted only when:

1. `post-deploy-live-visual` exists in `.github/workflows/ci-cd.yml`.
2. It runs after deploy against the live frontend/API.
3. It runs on `visual-desktop`, `visual-tablet`, and `visual-mobile`.
4. It has zero current skipped tests.
5. It fails on console/page errors.
6. It fails on horizontal overflow.
7. It fails on blank canvas/preview.
8. It uploads screenshots, JUnit, verdict, and compact API response evidence;
   failed attempts retain trace/video. Missing required evidence fails the gate.
9. `post-deploy-live-gate` depends on and enforces the visual job result.
10. Existing `post-deploy-live-e2e` still passes unchanged.

Until all criteria are met, status is `NEEDS_IMPLEMENTATION`, not PASS.

---

## 12. Self-Audit

Run these checks before asking for review:

```powershell
rg -n "post-deploy-live-visual|SCAFFOLD_VISUAL_LIVE_GATE|live-visual.spec" .github/workflows src/frontend
rg -n "visual-desktop|visual-tablet|visual-mobile|chromium" src/frontend/playwright.config.ts
rg -n "page\\.route\\(" src/frontend/e2e/live-visual.spec.ts
rg -n "skip\\(|test\\.skip|describe\\.skip" src/frontend/e2e/live-visual.spec.ts
```

Expected:

1. Visual job and env are present.
2. `chromium` still exists.
3. No `page.route()` in the live visual spec.
4. No broad skip in the live visual spec.
5. JUnit skip-count guard runs after the Playwright command.

---

## 13. Review Guidance

Reviewers must classify the implementation as:

| Verdict | Meaning |
|---|---|
| `PASS` | Post-CD visual gate ran and produced real live evidence. |
| `NEEDS_IMPLEMENTATION` | Contract exists but code/workflow not implemented yet. |
| `NEEDS_EVIDENCE` | Code exists but no post-CD run artifacts prove it. |
| `FAIL` | Gate exists but can fake green, skip all tests, or miss required visual failures. |

Do not accept "CI green" alone as visual acceptance.
