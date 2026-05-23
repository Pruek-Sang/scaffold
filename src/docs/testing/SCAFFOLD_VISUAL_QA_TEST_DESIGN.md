# SCAFFOLD — Visual QA Test Design

**Document:** `SCAFFOLD_VISUAL_QA_TEST_DESIGN.md`
**Created:** 2026-05-20
**Status:** LOCKED v1.0
**Audience:** AI agent implementing visual tests + นายท่าน (manual visual QA) + QA reviewer
**Depends on:** Human Acceptance Test Design (functional layer)
**Purpose:** Catch bugs that are about how the UI LOOKS, not whether it WORKS —
            crooked text, broken Thai, overflow, wrong colors, responsive breakage

---

## Table of Contents

```
0. Why This Is a Separate Test Suite (read first)
1. The 12 Types of Visual Bugs
2. The 5 Techniques (overview)
3. Technique 1 — Visual Regression (screenshot diff)
4. Technique 2 — Layout Assertion (overflow / overlap / off-screen)
5. Technique 3 — Font & Thai Rendering (tofu / floating vowels / mojibake)
6. Technique 4 — Responsive Matrix (multi-screen-size)
7. Technique 5 — Computed Style Audit (config-driven, not hardcoded)
8. Per-Page Visual Checklist
9. Manual Visual QA Checklist (for นายท่าน)
10. Baseline Maintenance
11. Acceptance Criteria
12. Glossary
```

---

## 0. Why This Is a Separate Test Suite

```
นายท่าน asked:
"มีวิธีทำ Test frontend อีกชุด แบบตัวอักษรเบี้ยว ภาพเบี้ยวมั้ย"

YES. This is a THIRD test suite, separate from the others:

   Suite 1 (Test Handoff):    Does it WORK? (clicks, data, files)
   Suite 2 (Human Acceptance): Can a human USE it? (visible, clickable)
   Suite 3 (THIS):            Does it LOOK right? (no crooked/broken visuals)

Why separate?
   A button can be clickable (Suite 2 passes) but UGLY/BROKEN:
   - text spills outside the button
   - Thai characters render as □□□
   - it's the wrong color
   - it overlaps the next element

Functional tests CANNOT catch these. Only visual tests can.
```

### 0.1 The Core Insight

```
Functional test:  "The text says '3 bedrooms'"  ✓ (correct content)
Visual test:      "The text '3 bedrooms' is READABLE, not cut off,
                   not overlapping, in the right font, right color"

Same text. Two completely different questions.
Suite 3 answers the second question.
```

### 0.2 Generic By Design (per นายท่าน Q2 = B)

```
This suite is CONFIG-DRIVEN, not hardcoded to specific colors/fonts.

Instead of: expect(color).toBe("#0F172A")    ← breaks when design changes
We use:     expect(color).toBe(config.expectedBg)  ← config updated separately

WHY:
- Design tokens change. Tests shouldn't break every time.
- AI agent updates ONE config file, not 100 test files.
- Tests stay reusable across design iterations.

The config file (visual_qa_config.ts) holds all expected values.
Tests reference the config. Change design → change config → tests still valid.
```

---

## 1. The 12 Types of Visual Bugs

```
┌────┬──────────────────────────┬─────────────────────────────────────┐
│ #  │ Bug Type                 │ Example                              │
├────┼──────────────────────────┼─────────────────────────────────────┤
│ 1  │ Text overflow            │ "Master Bedroom" spills past box      │
│ 2  │ Text overlap             │ Two labels print on top of each other │
│ 3  │ Thai tofu (□□□)          │ Font has no Thai → boxes shown        │
│ 4  │ Thai floating vowels     │ ิ ี ่ ้ float to wrong position       │
│ 5  │ Mojibake (à¸ à¹)         │ Encoding broken → garbled chars       │
│ 6  │ Off-screen element       │ Button pushed past right edge          │
│ 7  │ Horizontal scroll        │ Page wider than screen, scrolls H     │
│ 8  │ Responsive break         │ Layout collapses at phone width       │
│ 9  │ Broken image/icon        │ Image fails to load → blank/alt text  │
│ 10 │ Wrong color              │ Background renders wrong shade         │
│ 11 │ Spacing/alignment off    │ Uneven gaps, misaligned columns        │
│ 12 │ Z-index / layering bug   │ Modal behind content, dropdown hidden  │
└────┴──────────────────────────┴─────────────────────────────────────┘

Mapped to techniques:
   1,2,6,7,8,11 → Technique 2 (Layout Assertion)
   3,4,5        → Technique 3 (Font & Thai)
   8            → Technique 4 (Responsive)
   10           → Technique 5 (Style Audit)
   9,10,11,12   → Technique 1 (Visual Regression — catches the rest)
```

---

## 2. The 5 Techniques (overview)

```
Technique 1: Visual Regression
   HOW: screenshot → compare to baseline → flag pixel diff
   CATCHES: anything that LOOKS different (broad net)
   LIMIT: tells you SOMETHING changed, not WHAT/WHY

Technique 2: Layout Assertion
   HOW: measure element boxes → check overflow/overlap/bounds
   CATCHES: text overflow, overlap, off-screen, H-scroll
   STRENGTH: precise, says exactly what's wrong

Technique 3: Font & Thai Rendering
   HOW: verify fonts loaded, no tofu, Thai shapes correctly
   CATCHES: □□□, floating vowels, mojibake, missing font
   STRENGTH: catches the Thai bugs Western frameworks miss

Technique 4: Responsive Matrix
   HOW: run layout checks at multiple screen widths
   CATCHES: phone/tablet/desktop layout breakage
   STRENGTH: one test, many screen sizes

Technique 5: Computed Style Audit
   HOW: read actual CSS values → compare to config
   CATCHES: wrong color/font/size vs design spec
   STRENGTH: enforces design system compliance

Use ALL FIVE. Each catches what others miss.
```

---

## 3. Technique 1 — Visual Regression

### 3.1 How It Works (for non-engineers)

```
1. Take a screenshot of a page when it looks CORRECT → save as "baseline"
2. Next time, take a new screenshot
3. Compare pixel-by-pixel
4. If they differ beyond a threshold → FAIL + save a "diff image"
   showing exactly which pixels changed (highlighted in red/pink)
5. A human looks at the diff image and decides:
   - "That's a bug" → fix the code
   - "That's an intentional change" → update the baseline
```

### 3.2 Implementation

```typescript
// src/frontend/e2e/visual/helpers/visual_regression.ts

import { type Page, expect } from "@playwright/test";


export interface VisualCheckOptions {
  maxDiffPixelRatio?: number;   // allowed % of differing pixels
  fullPage?: boolean;
  mask?: string[];              // selectors to hide (e.g., timestamps)
  animations?: "disabled" | "allow";
}


/**
 * Capture + compare a screenshot against the stored baseline.
 *
 * Stable comparison requires:
 * - Disabling animations
 * - Masking dynamic content (dates, random IDs)
 * - Waiting for fonts + images to load
 */
export async function visualSnapshot(
  page: Page,
  name: string,
  options: VisualCheckOptions = {},
): Promise<void> {
  const {
    maxDiffPixelRatio = 0.015,   // 1.5% — accounts for font antialiasing
    fullPage = false,
    mask = [],
    animations = "disabled",
  } = options;

  // 1. Wait for everything to settle
  await page.waitForLoadState("networkidle");

  // 2. Wait for fonts to be ready (critical — fonts load async)
  await page.evaluate(() => document.fonts.ready);

  // 3. Wait for images to load
  await page.evaluate(async () => {
    const images = Array.from(document.images);
    await Promise.all(
      images
        .filter((img) => !img.complete)
        .map((img) => new Promise((res) => {
          img.onload = img.onerror = res;
        })),
    );
  });

  // 4. Small settle for any layout shift
  await page.waitForTimeout(300);

  // 5. Compare
  await expect(page).toHaveScreenshot(`${name}.png`, {
    maxDiffPixelRatio,
    fullPage,
    animations,
    mask: mask.map((sel) => page.locator(sel)),
  });
}


/**
 * Snapshot a single component (not the whole page).
 * Useful for testing one button/card in isolation.
 */
export async function visualSnapshotElement(
  page: Page,
  selector: string,
  name: string,
  options: VisualCheckOptions = {},
): Promise<void> {
  const { maxDiffPixelRatio = 0.015, animations = "disabled" } = options;

  const el = page.locator(selector);
  await expect(el).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(200);

  await expect(el).toHaveScreenshot(`${name}.png`, {
    maxDiffPixelRatio,
    animations,
  });
}
```

### 3.3 Masking Dynamic Content (critical for stability)

```typescript
// Dynamic content (dates, random IDs) changes every run → false failures.
// MASK it so the comparison ignores those regions.

await visualSnapshot(page, "documents-page", {
  fullPage: true,
  mask: [
    '[data-testid="timestamp"]',      // changes every run
    '[data-testid="project-id"]',     // random UUID
    '[data-dynamic="true"]',          // any flagged dynamic content
  ],
});

// Masked regions show as solid pink boxes in the screenshot,
// so the comparison ignores whatever's underneath.
```

### 3.4 Why This Catches Bugs Others Miss

```
Bug: Broken image (logo fails to load)
   → No error, no wrong text. Visual diff shows blank where logo was. CAUGHT.

Bug: Dropdown menu appears behind the content (z-index bug)
   → Functionally "there" but visually hidden. Diff shows it missing. CAUGHT.

Bug: Card border disappeared after a CSS change
   → No functional impact. Diff shows missing border. CAUGHT.
```

---

## 4. Technique 2 — Layout Assertion

This measures actual element positions to catch overflow, overlap, off-screen.

### 4.1 Implementation

```typescript
// src/frontend/e2e/visual/helpers/layout_assertions.ts

import { type Page, type Locator } from "@playwright/test";


interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}


/**
 * Check that text inside an element is NOT overflowing (clipped or spilling).
 */
export async function assertNoTextOverflow(
  page: Page,
  selector: string,
  description: string,
): Promise<void> {
  const result = await page.locator(selector).evaluate((el) => {
    // scrollWidth > clientWidth means content overflows horizontally
    // scrollHeight > clientHeight means content overflows vertically
    const overflowsX = el.scrollWidth > el.clientWidth + 1;  // +1 for rounding
    const overflowsY = el.scrollHeight > el.clientHeight + 1;
    const style = window.getComputedStyle(el);
    const overflowHidden = style.overflow === "hidden" ||
                           style.overflowX === "hidden" ||
                           style.overflowY === "hidden";
    return {
      overflowsX,
      overflowsY,
      overflowHidden,
      scrollWidth: el.scrollWidth,
      clientWidth: el.clientWidth,
      text: (el.textContent || "").slice(0, 50),
    };
  });

  // Overflow + hidden = text is CLIPPED (user can't read full text)
  if ((result.overflowsX || result.overflowsY) && result.overflowHidden) {
    throw new Error(
      `[textOverflow] "${description}" — text is CLIPPED. ` +
      `Content (${result.scrollWidth}px) exceeds container (${result.clientWidth}px). ` +
      `Text: "${result.text}..."`,
    );
  }
}


/**
 * Check that two elements do NOT overlap.
 */
export async function assertNoOverlap(
  page: Page,
  selectorA: string,
  selectorB: string,
  description: string,
): Promise<void> {
  const boxA = await page.locator(selectorA).boundingBox();
  const boxB = await page.locator(selectorB).boundingBox();

  if (!boxA || !boxB) return;  // one not visible; skip

  const overlap = !(
    boxA.x + boxA.width <= boxB.x ||   // A is left of B
    boxB.x + boxB.width <= boxA.x ||   // B is left of A
    boxA.y + boxA.height <= boxB.y ||  // A is above B
    boxB.y + boxB.height <= boxA.y     // B is above A
  );

  if (overlap) {
    throw new Error(
      `[overlap] "${description}" — elements OVERLAP. ` +
      `A: (${boxA.x},${boxA.y},${boxA.width}x${boxA.height}) ` +
      `B: (${boxB.x},${boxB.y},${boxB.width}x${boxB.height})`,
    );
  }
}


/**
 * Check that an element is fully within the viewport (not cut off at edges).
 */
export async function assertWithinViewport(
  page: Page,
  selector: string,
  description: string,
): Promise<void> {
  const box = await page.locator(selector).boundingBox();
  const viewport = page.viewportSize();
  if (!box || !viewport) return;

  const issues: string[] = [];
  if (box.x < 0) issues.push(`cut off LEFT (x=${box.x})`);
  if (box.y < 0) issues.push(`cut off TOP (y=${box.y})`);
  if (box.x + box.width > viewport.width + 1) {
    issues.push(`cut off RIGHT (right edge=${box.x + box.width}, viewport=${viewport.width})`);
  }
  if (box.y + box.height > viewport.height + 1) {
    // Note: vertical overflow may be OK if page scrolls; only flag for fixed elements
    issues.push(`extends below viewport (bottom=${box.y + box.height}, viewport=${viewport.height})`);
  }

  if (issues.length > 0) {
    throw new Error(
      `[viewport] "${description}" — element out of bounds: ${issues.join(", ")}`,
    );
  }
}


/**
 * Check the page has NO horizontal scroll (a common responsive bug).
 */
export async function assertNoHorizontalScroll(
  page: Page,
): Promise<void> {
  const hasHScroll = await page.evaluate(() => {
    return document.documentElement.scrollWidth >
           document.documentElement.clientWidth + 1;
  });

  if (hasHScroll) {
    // Find the culprit — which element is too wide
    const culprit = await page.evaluate(() => {
      const docWidth = document.documentElement.clientWidth;
      const all = document.querySelectorAll("*");
      for (const el of Array.from(all)) {
        const rect = el.getBoundingClientRect();
        if (rect.right > docWidth + 1) {
          return {
            tag: el.tagName,
            class: el.className,
            right: Math.round(rect.right),
            docWidth,
          };
        }
      }
      return null;
    });

    throw new Error(
      `[hScroll] Page has horizontal scroll. ` +
      (culprit
        ? `Culprit: <${culprit.tag} class="${culprit.class}"> ` +
          `extends to ${culprit.right}px (page width ${culprit.docWidth}px)`
        : "Could not identify culprit element"),
    );
  }
}


/**
 * Check element has minimum readable size (not collapsed to 0).
 */
export async function assertMinimumSize(
  page: Page,
  selector: string,
  minWidth: number,
  minHeight: number,
  description: string,
): Promise<void> {
  const box = await page.locator(selector).boundingBox();
  if (!box) {
    throw new Error(`[minSize] "${description}" — element not rendered`);
  }
  if (box.width < minWidth || box.height < minHeight) {
    throw new Error(
      `[minSize] "${description}" — too small: ${box.width}x${box.height}, ` +
      `expected at least ${minWidth}x${minHeight}. Element may be collapsed.`,
    );
  }
}
```

### 4.2 Usage Example

```typescript
test("Brief page has no layout bugs", async ({ page }) => {
  await page.goto("/projects/test/brief");

  // No text clipped
  await assertNoTextOverflow(page, '[data-testid="chat-bubble-assistant"]', "AI response bubble");

  // Send button not overlapping textarea
  await assertNoOverlap(page,
    '[data-testid="brief-composer-textarea"]',
    '[data-testid="brief-composer-send"]',
    "Textarea vs Send button");

  // Send button fully visible
  await assertWithinViewport(page, '[data-testid="brief-composer-send"]', "Send button");

  // No horizontal scroll
  await assertNoHorizontalScroll(page);

  // Composer not collapsed
  await assertMinimumSize(page, '[data-testid="brief-composer"]', 200, 40, "Brief composer");
});
```

---

## 5. Technique 3 — Font & Thai Rendering

The technique that catches what Western frameworks miss.

### 5.1 Understanding Thai Rendering Bugs (for นายท่าน)

```
Thai is HARD for software because:

1. TOFU (□□□):
   If the font doesn't include Thai glyphs, browsers show empty boxes.
   "ห้องนอน" → "□□□□□□"

2. FLOATING VOWELS/TONE MARKS:
   Thai stacks marks above/below consonants:
      ก + ิ (sara i) = กิ
      ก + ่ (mai ek) = ก่
   If rendering is buggy, marks float to wrong positions:
      "ที่" might show the ่ detached or misplaced

3. MOJIBAKE (à¸ à¹):
   If encoding is wrong (UTF-8 read as Latin-1):
      "บ้าน" → "à¸šà¹‰à¸²à¸™"

4. WORD BREAKING:
   Thai has no spaces between words. Bad line-breaking can split
   a word mid-character or break incorrectly.

Functional tests pass (the text DATA is correct "ห้องนอน").
But the user SEES garbage. Only visual + font checks catch this.
```

### 5.2 Implementation

```typescript
// src/frontend/e2e/visual/helpers/font_thai_checks.ts

import { type Page, expect } from "@playwright/test";


/**
 * Verify the expected fonts actually loaded (not falling back to default).
 */
export async function assertFontsLoaded(
  page: Page,
  expectedFonts: string[],   // e.g., ["Inter", "Sarabun", "JetBrains Mono"]
): Promise<void> {
  await page.evaluate(() => document.fonts.ready);

  const loadedFonts = await page.evaluate(() => {
    const fonts: string[] = [];
    document.fonts.forEach((f) => {
      if (f.status === "loaded") fonts.push(f.family);
    });
    return [...new Set(fonts)];
  });

  const missing = expectedFonts.filter(
    (f) => !loadedFonts.some((lf) => lf.includes(f)),
  );

  if (missing.length > 0) {
    throw new Error(
      `[fonts] Expected fonts NOT loaded: ${missing.join(", ")}. ` +
      `Loaded: ${loadedFonts.join(", ")}. ` +
      `Text may render in fallback font (wrong look) or tofu.`,
    );
  }
}


/**
 * Detect tofu (□) — missing glyph boxes — in Thai text.
 *
 * Method: render Thai text, measure its width. If it equals the width
 * of the same number of tofu boxes, the font lacks Thai glyphs.
 */
export async function assertNoThaiTofu(
  page: Page,
  selector: string,
  description: string,
): Promise<void> {
  const result = await page.locator(selector).evaluate((el) => {
    const text = el.textContent || "";

    // Find Thai characters (Unicode range U+0E00–U+0E7F)
    const thaiChars = text.match(/[\u0e00-\u0e7f]/g) || [];
    if (thaiChars.length === 0) {
      return { hasThaiContent: false, suspectTofu: false };
    }

    // Measure: render a known Thai char vs a tofu placeholder
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    if (!ctx) return { hasThaiContent: true, suspectTofu: false, reason: "no canvas" };

    const style = window.getComputedStyle(el);
    ctx.font = `${style.fontSize} ${style.fontFamily}`;

    // Width of a Thai char in this font
    const thaiWidth = ctx.measureText("ก").width;
    // Width of the .notdef tofu glyph is often equal to a generic box
    // Heuristic: if Thai char width matches a fallback box width pattern
    // A more reliable check: compare against a font we KNOW has Thai

    // Fallback heuristic: tofu glyphs usually have identical widths
    const widths = thaiChars.slice(0, 5).map((c) => ctx.measureText(c).width);
    const allSameWidth = widths.every((w) => Math.abs(w - widths[0]) < 0.5);

    return {
      hasThaiContent: true,
      suspectTofu: allSameWidth && thaiChars.length > 3,  // multiple Thai chars, all same width = suspicious
      thaiWidth,
      widths,
      sampleText: text.slice(0, 30),
    };
  });

  if (result.hasThaiContent && result.suspectTofu) {
    throw new Error(
      `[thaiTofu] "${description}" — Thai text may be rendering as TOFU (□□□). ` +
      `All Thai glyphs have identical width (suspicious). ` +
      `Text: "${result.sampleText}". Check Sarabun font is loaded.`,
    );
  }
}


/**
 * Detect mojibake (encoding corruption) in visible text.
 */
export async function assertNoMojibake(
  page: Page,
  selector: string = "body",
): Promise<void> {
  const found = await page.locator(selector).evaluate((el) => {
    const text = el.textContent || "";
    const mojibakePatterns = [
      /\ufffd/,        // replacement character
      /à¸/,            // UTF-8 Thai read as Latin-1
      /à¹/,
      /Ã©/,            // UTF-8 é read as Latin-1
      /â‚¬/,           // UTF-8 € corrupted
    ];
    for (const pat of mojibakePatterns) {
      const match = text.match(pat);
      if (match) {
        const idx = text.indexOf(match[0]);
        return text.slice(Math.max(0, idx - 10), idx + 20);
      }
    }
    return null;
  });

  if (found) {
    throw new Error(
      `[mojibake] Garbled text found (encoding bug): "...${found}...". ` +
      `Likely UTF-8 content served with wrong charset.`,
    );
  }
}


/**
 * Verify Thai text height is taller than Latin (Thai needs more vertical
 * space for stacked vowels/tones). If Thai line-height equals Latin,
 * marks may be clipped.
 */
export async function assertThaiLineHeightAdequate(
  page: Page,
  selector: string,
  description: string,
): Promise<void> {
  const result = await page.locator(selector).evaluate((el) => {
    const style = window.getComputedStyle(el);
    const fontSize = parseFloat(style.fontSize);
    const lineHeight = parseFloat(style.lineHeight);
    const ratio = lineHeight / fontSize;
    const text = el.textContent || "";
    const hasThai = /[\u0e00-\u0e7f]/.test(text);
    return { hasThai, ratio, fontSize, lineHeight };
  });

  // Thai with stacked marks needs line-height ratio >= 1.4 to avoid clipping
  if (result.hasThai && result.ratio < 1.4) {
    throw new Error(
      `[thaiLineHeight] "${description}" — Thai text line-height ratio ` +
      `is ${result.ratio.toFixed(2)} (< 1.4). ` +
      `Stacked vowels/tone marks (ิ ี ่ ้) may be clipped. ` +
      `Increase line-height for Thai content.`,
    );
  }
}
```

### 5.3 The Thai Visual Snapshot (the most reliable Thai check)

```typescript
/**
 * The MOST reliable Thai check: render known Thai phrases + visual diff.
 * A human reviews the baseline once; after that, any rendering regression
 * (floating vowels, clipped marks) shows in the diff.
 */
export async function thaiRenderingSnapshot(
  page: Page,
  name: string,
): Promise<void> {
  // Inject a test card with known Thai phrases that exercise all marks
  await page.evaluate(() => {
    const card = document.createElement("div");
    card.id = "thai-test-card";
    card.style.cssText = "position:fixed;top:0;left:0;z-index:99999;background:white;padding:20px;font-size:16px;";
    card.innerHTML = `
      <div lang="th" style="line-height:1.65;">
        ห้องนอน · ห้องน้ำ · ห้องครัว
        ที่ดิน 50 ตารางวา หันหน้าทิศเหนือ
        บ้านสองชั้น งบประมาณ 2,500,000 บาท
        ปูนซีเมนต์ เหล็กเส้น ท่อประปา ไฟฟ้า
        สระอิ สระอี สระอึ สระอื ไม้เอก ไม้โท
      </div>
    `;
    document.body.appendChild(card);
  });

  await page.waitForTimeout(300);
  await expect(page.locator("#thai-test-card")).toHaveScreenshot(`${name}.png`, {
    maxDiffPixelRatio: 0.01,
  });

  // Cleanup
  await page.evaluate(() => {
    document.getElementById("thai-test-card")?.remove();
  });
}
```

### 5.4 Why These Checks Matter

```
assertFontsLoaded:    catches "Sarabun didn't load → Thai is tofu"
assertNoThaiTofu:     catches □□□ even if font claims loaded
assertNoMojibake:     catches à¸ encoding corruption
assertThaiLineHeight: catches clipped tone marks (line too short)
thaiRenderingSnapshot: catches floating/misplaced vowels (visual)

Together = full coverage of the Thai bugs Western dev misses.
```

---

## 6. Technique 4 — Responsive Matrix

Test layout at multiple screen sizes in one go.

### 6.1 Implementation

```typescript
// src/frontend/e2e/visual/helpers/responsive.ts

import { type Page } from "@playwright/test";
import {
  assertNoHorizontalScroll,
  assertNoTextOverflow,
  assertWithinViewport,
} from "./layout_assertions";


export interface Viewport {
  name: string;
  width: number;
  height: number;
}


// Standard test viewports (config — adjust per project needs)
export const STANDARD_VIEWPORTS: Viewport[] = [
  { name: "mobile-small", width: 375, height: 667 },   // iPhone SE
  { name: "mobile-large", width: 414, height: 896 },   // iPhone 11
  { name: "tablet", width: 768, height: 1024 },        // iPad
  { name: "laptop", width: 1366, height: 768 },        // common laptop
  { name: "desktop", width: 1920, height: 1080 },      // full HD
];


/**
 * Run a layout-check function at every standard viewport.
 * Collects ALL failures (doesn't stop at first) for a complete report.
 */
export async function checkAcrossViewports(
  page: Page,
  url: string,
  checkFn: (page: Page, viewport: Viewport) => Promise<void>,
  viewports: Viewport[] = STANDARD_VIEWPORTS,
): Promise<{ passed: boolean; failures: Array<{ viewport: string; error: string }> }> {
  const failures: Array<{ viewport: string; error: string }> = [];

  for (const vp of viewports) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.goto(url);
    await page.waitForLoadState("networkidle");

    try {
      await checkFn(page, vp);
    } catch (e) {
      failures.push({
        viewport: `${vp.name} (${vp.width}x${vp.height})`,
        error: e instanceof Error ? e.message : String(e),
      });
    }
  }

  return { passed: failures.length === 0, failures };
}


/**
 * Standard responsive sanity check at every viewport.
 */
export async function responsiveSanityCheck(
  page: Page,
  url: string,
): Promise<void> {
  const result = await checkAcrossViewports(page, url, async (page) => {
    // No horizontal scroll at ANY width
    await assertNoHorizontalScroll(page);
  });

  if (!result.passed) {
    const report = result.failures
      .map((f) => `  - ${f.viewport}: ${f.error}`)
      .join("\n");
    throw new Error(
      `[responsive] Layout breaks at some screen sizes:\n${report}`,
    );
  }
}
```

### 6.2 Usage

```typescript
test("Brief page is responsive across all screen sizes", async ({ page }) => {
  // ... (login setup) ...
  const briefUrl = `/projects/${projectId}/brief`;

  // Run full layout check at every viewport
  const result = await checkAcrossViewports(page, briefUrl, async (page, vp) => {
    await assertNoHorizontalScroll(page);
    await assertWithinViewport(page, '[data-testid="brief-composer-send"]', "Send button");
    await assertNoTextOverflow(page, '[data-testid="brief-composer"]', "Composer");
  });

  expect(result.passed,
    `Responsive failures:\n${result.failures.map(f => `${f.viewport}: ${f.error}`).join("\n")}`
  ).toBe(true);
});


test("Visual snapshots at key breakpoints", async ({ page }) => {
  // ... (setup) ...
  for (const vp of [
    { name: "mobile", width: 375, height: 667 },
    { name: "desktop", width: 1920, height: 1080 },
  ]) {
    await page.setViewportSize(vp);
    await page.goto(briefUrl);
    await visualSnapshot(page, `brief-${vp.name}`, { fullPage: true });
  }
});
```

---

## 7. Technique 5 — Computed Style Audit

Verify actual CSS matches design intent — using a config (not hardcoded).

### 7.1 The Config File (per นายท่าน Q2 = B, generic)

```typescript
// src/frontend/e2e/visual/visual_qa_config.ts
/**
 * Expected visual values. Update THIS file when design changes —
 * not the test files. Tests reference these values generically.
 *
 * Values below are PLACEHOLDERS. The AI agent / developer fills in
 * the actual design values from the live design system.
 */

export const VISUAL_CONFIG = {
  // Fonts that should be loaded (fill in actual font names)
  expectedFonts: ["__PRIMARY_FONT__", "__THAI_FONT__", "__MONO_FONT__"],

  // Minimum line-height ratio for Thai (to avoid clipped tone marks)
  thaiMinLineHeightRatio: 1.4,

  // Maximum allowed pixel diff for visual regression
  maxVisualDiffRatio: 0.015,

  // Key colors (fill in from design system; use null to skip a check)
  colors: {
    pageBackground: null as string | null,    // e.g., "rgb(15, 23, 42)"
    primaryText: null as string | null,
    accentColor: null as string | null,
  },

  // Expected min/max font sizes (sanity bounds, generic)
  fontSize: {
    bodyMin: 11,   // px — text smaller than this is unreadable
    bodyMax: 18,   // px — body text larger than this is unusual
    headingMin: 16,
  },

  // Viewports to test
  viewports: [
    { name: "mobile-small", width: 375, height: 667 },
    { name: "tablet", width: 768, height: 1024 },
    { name: "desktop", width: 1920, height: 1080 },
  ],

  // Touch target minimum (accessibility — buttons must be tappable)
  minTouchTargetPx: 44,
};
```

### 7.2 Implementation

```typescript
// src/frontend/e2e/visual/helpers/style_audit.ts

import { type Page } from "@playwright/test";
import { VISUAL_CONFIG } from "../visual_qa_config";


/**
 * Audit an element's computed style against config expectations.
 */
export async function auditElementStyle(
  page: Page,
  selector: string,
  description: string,
  expectations: {
    color?: string | null;
    backgroundColor?: string | null;
    minFontSize?: number;
    maxFontSize?: number;
    fontFamilyIncludes?: string;
  },
): Promise<void> {
  const computed = await page.locator(selector).evaluate((el) => {
    const s = window.getComputedStyle(el);
    return {
      color: s.color,
      backgroundColor: s.backgroundColor,
      fontSize: parseFloat(s.fontSize),
      fontFamily: s.fontFamily,
    };
  });

  const issues: string[] = [];

  if (expectations.color && computed.color !== expectations.color) {
    issues.push(`color is ${computed.color}, expected ${expectations.color}`);
  }
  if (expectations.backgroundColor &&
      computed.backgroundColor !== expectations.backgroundColor) {
    issues.push(`background is ${computed.backgroundColor}, expected ${expectations.backgroundColor}`);
  }
  if (expectations.minFontSize && computed.fontSize < expectations.minFontSize) {
    issues.push(`font-size ${computed.fontSize}px < min ${expectations.minFontSize}px (too small to read)`);
  }
  if (expectations.maxFontSize && computed.fontSize > expectations.maxFontSize) {
    issues.push(`font-size ${computed.fontSize}px > max ${expectations.maxFontSize}px`);
  }
  if (expectations.fontFamilyIncludes &&
      !computed.fontFamily.includes(expectations.fontFamilyIncludes)) {
    issues.push(`font-family "${computed.fontFamily}" missing "${expectations.fontFamilyIncludes}"`);
  }

  if (issues.length > 0) {
    throw new Error(`[styleAudit] "${description}": ${issues.join("; ")}`);
  }
}


/**
 * Verify all buttons meet minimum touch target size (accessibility).
 */
export async function assertTouchTargets(
  page: Page,
  minSize: number = VISUAL_CONFIG.minTouchTargetPx,
): Promise<void> {
  const small = await page.evaluate((min) => {
    const interactive = document.querySelectorAll(
      'button, a, [role="button"], input[type="submit"], input[type="checkbox"]',
    );
    const tooSmall: Array<{ tag: string; text: string; w: number; h: number }> = [];
    for (const el of Array.from(interactive)) {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;  // hidden
      if (rect.width < min || rect.height < min) {
        tooSmall.push({
          tag: el.tagName,
          text: (el.textContent || "").slice(0, 20),
          w: Math.round(rect.width),
          h: Math.round(rect.height),
        });
      }
    }
    return tooSmall;
  }, minSize);

  if (small.length > 0) {
    const report = small.map((s) => `<${s.tag} "${s.text}"> ${s.w}x${s.h}`).join(", ");
    throw new Error(
      `[touchTarget] ${small.length} interactive elements smaller than ` +
      `${minSize}x${minSize}px (hard to tap on mobile): ${report}`,
    );
  }
}


/**
 * Detect text that is too small to read anywhere on the page.
 */
export async function assertNoTinyText(
  page: Page,
  minPx: number = VISUAL_CONFIG.fontSize.bodyMin,
): Promise<void> {
  const tiny = await page.evaluate((min) => {
    const all = document.querySelectorAll("*");
    const found: Array<{ tag: string; size: number; text: string }> = [];
    for (const el of Array.from(all)) {
      const text = el.textContent?.trim() || "";
      if (text.length < 3) continue;  // skip empty/icon elements
      // Only check elements with direct text (not just children)
      const hasDirectText = Array.from(el.childNodes).some(
        (n) => n.nodeType === Node.TEXT_NODE && n.textContent?.trim(),
      );
      if (!hasDirectText) continue;
      const size = parseFloat(window.getComputedStyle(el).fontSize);
      if (size < min) {
        found.push({ tag: el.tagName, size, text: text.slice(0, 30) });
      }
    }
    return found.slice(0, 10);  // cap report
  }, minPx);

  if (tiny.length > 0) {
    const report = tiny.map((t) => `${t.size}px "${t.text}"`).join(", ");
    throw new Error(
      `[tinyText] Text smaller than ${minPx}px (unreadable): ${report}`,
    );
  }
}
```

---

## 8. Per-Page Visual Checklist

For each page, the visual checks to run. (Pages from FRONTEND_HANDOFF.)

```typescript
// src/frontend/e2e/visual/pages.visual.spec.ts

import { test, expect } from "@playwright/test";
import { visualSnapshot } from "./helpers/visual_regression";
import { assertNoHorizontalScroll, assertNoTextOverflow } from "./helpers/layout_assertions";
import { assertFontsLoaded, assertNoMojibake, assertNoThaiTofu, thaiRenderingSnapshot } from "./helpers/font_thai_checks";
import { responsiveSanityCheck } from "./helpers/responsive";
import { assertTouchTargets, assertNoTinyText } from "./helpers/style_audit";
import { VISUAL_CONFIG } from "./visual_qa_config";


const PAGES_TO_CHECK = [
  { name: "login", url: "/login", hasThai: true },
  { name: "projects", url: "/projects", hasThai: true },
  { name: "brief", url: "/projects/__ID__/brief", hasThai: true },
  { name: "canvas", url: "/projects/__ID__/canvas", hasThai: true },
  { name: "documents", url: "/projects/__ID__/documents", hasThai: true },
  { name: "type-catalog", url: "/projects/__ID__/types", hasThai: true },
  // ... other pages from FRONTEND_HANDOFF ...
];


for (const pg of PAGES_TO_CHECK) {
  test.describe(`Visual QA: ${pg.name}`, () => {
    test(`${pg.name} — universal visual checks`, async ({ page }) => {
      // ... navigate (resolve __ID__) ...
      await page.goto(pg.url);
      await page.waitForLoadState("networkidle");

      // Fonts loaded
      await assertFontsLoaded(page, VISUAL_CONFIG.expectedFonts.filter(f => !f.startsWith("__")));

      // No mojibake anywhere
      await assertNoMojibake(page);

      // No tiny text
      await assertNoTinyText(page);

      // No horizontal scroll
      await assertNoHorizontalScroll(page);

      // Touch targets adequate
      await assertTouchTargets(page);
    });

    test(`${pg.name} — visual regression`, async ({ page }) => {
      await page.goto(pg.url);
      await visualSnapshot(page, `page-${pg.name}`, {
        fullPage: true,
        mask: ['[data-testid="timestamp"]', '[data-dynamic="true"]'],
      });
    });

    test(`${pg.name} — responsive`, async ({ page }) => {
      await responsiveSanityCheck(page, pg.url);
    });

    if (pg.hasThai) {
      test(`${pg.name} — Thai rendering`, async ({ page }) => {
        await page.goto(pg.url);
        await thaiRenderingSnapshot(page, `thai-${pg.name}`);
      });
    }
  });
}
```

---

## 9. Manual Visual QA Checklist (for นายท่าน)

Print this. Open the site. Look with your eyes.

```
═══════════════════════════════════════════════════════════════
SCAFFOLD VISUAL QA CHECKLIST (eyeball test)
Date: _______  Tester: _______  Screen: [ ]Phone [ ]Laptop [ ]Desktop
═══════════════════════════════════════════════════════════════

TEXT (look closely at every text)
[ ] CRITICAL  No text is cut off / clipped (full words visible)
[ ] CRITICAL  No text overlaps other text
[ ] CRITICAL  All text is big enough to read comfortably
[ ]           Headings clearly bigger than body text
[ ]           No weird gaps inside words

THAI LANGUAGE (critical — look very closely)
[ ] CRITICAL  Thai shows as real letters, NOT boxes (□□□)
[ ] CRITICAL  Vowels above/below sit in the RIGHT place (ิ ี ุ ู)
[ ] CRITICAL  Tone marks (่ ้ ๊ ๋) are NOT floating or clipped
[ ] CRITICAL  No garbled characters (à¸ à¹ or random symbols)
[ ]           Thai lines have enough height (marks not touching above line)
Type Thai somewhere and check: "ห้องน้ำที่ชั้นสอง ตำแหน่งทิศเหนือ"
Did it render correctly? _______________________

IMAGES & ICONS
[ ] CRITICAL  Logo loads (not blank / broken icon)
[ ] CRITICAL  All icons appear (not empty squares)
[ ]           Canvas drawing renders (not blank)
[ ]           No "broken image" placeholders

LAYOUT & ALIGNMENT
[ ] CRITICAL  Nothing is cut off at screen edges
[ ] CRITICAL  No sideways (horizontal) scroll bar appears
[ ]           Columns/cards line up evenly
[ ]           Spacing looks consistent (not random gaps)
[ ]           Buttons aren't squished or stretched weird

COLORS
[ ]           Background color looks right (matches the brand)
[ ]           Text has enough contrast (easy to read on background)
[ ]           Buttons stand out (clearly clickable)
[ ]           Status colors make sense (green=ok, red=error)

RESPONSIVE (resize your browser window)
[ ] CRITICAL  Shrink to phone width: layout still works, no overlap
[ ] CRITICAL  No horizontal scroll at phone width
[ ]           Menus collapse nicely on small screen
[ ]           Text reflows, doesn't get cut off
[ ]           Touch targets big enough to tap on phone

INTERACTION STATES (hover, click, focus)
[ ]           Hovering a button changes it (shows it's clickable)
[ ]           Clicking shows feedback (not "did anything happen?")
[ ]           Dropdown menus appear ON TOP (not hidden behind)
[ ]           Modal/popup appears centered + on top
[ ]           Focus outline visible when tabbing (keyboard nav)

═══════════════════════════════════════════════════════════════
VERDICT:
[ ] PASS  — all CRITICAL ✓, looks professional
[ ] FAIL  — list visual problems below

Visual problems found: _____________________________________
Screenshot attached? [ ]Yes [ ]No
Tester signature: ___________  Date: ___________
═══════════════════════════════════════════════════════════════
```

---

## 10. Baseline Maintenance

```
HOW baselines work:
   First run:  Playwright SAVES screenshots as the "golden" baseline
   Later runs: NEW screenshot compared to baseline

WHEN a visual test fails:
   1. Open the diff image (Playwright saves it in test-results/)
   2. Look at it: pink/red highlights show what changed
   3. Decide:
      a) "This is a BUG" → fix the code, re-run
      b) "This is an INTENTIONAL design change" → update baseline

HOW to update baselines (only after human confirms):
   npx playwright test --update-snapshots

⚠ RULE: Never blindly run --update-snapshots.
   Always LOOK at the diff first. Auto-updating = approving your own bugs.

WHERE baselines live:
   src/frontend/e2e/visual/__screenshots__/
   COMMIT these to git (they're the source of truth for "correct look")

CROSS-PLATFORM NOTE:
   Screenshots differ slightly between OS (font rendering).
   Solution: generate baselines in CI (Linux), or use Docker for consistency.
   Set maxDiffPixelRatio to tolerate minor antialiasing (0.015 = 1.5%).
```

---

## 11. Acceptance Criteria

```
☐ src/frontend/e2e/visual/visual_qa_config.ts (config with placeholders filled)
☐ src/frontend/e2e/visual/helpers/visual_regression.ts
☐ src/frontend/e2e/visual/helpers/layout_assertions.ts
☐ src/frontend/e2e/visual/helpers/font_thai_checks.ts
☐ src/frontend/e2e/visual/helpers/responsive.ts
☐ src/frontend/e2e/visual/helpers/style_audit.ts
☐ src/frontend/e2e/visual/pages.visual.spec.ts (per-page checks)
☐ Visual baselines generated + reviewed by a human
☐ Thai rendering snapshot baseline reviewed (look at every vowel/mark)
☐ All 5 techniques have at least one passing test
☐ Responsive matrix runs at ≥ 3 viewports
☐ Config placeholders (__PRIMARY_FONT__ etc.) replaced with real values
☐ Manual visual checklist (§9) usable by นายท่าน
☐ Baselines committed to git
☐ CI runs visual suite (separate from functional, can be non-blocking initially)
☐ Mojibake check passes on all pages with Thai content
```

---

## 12. Glossary

| Term | Meaning |
|---|---|
| **Visual regression** | Screenshot comparison to catch visual changes |
| **Baseline** | The "correct" screenshot to compare against |
| **Diff image** | Highlighted image showing what pixels changed |
| **Tofu (□)** | Empty box shown when font lacks a glyph |
| **Floating vowel** | Thai vowel/mark rendered in wrong position |
| **Mojibake** | Garbled text from encoding mismatch (à¸ à¹) |
| **Overflow** | Content spilling outside its container |
| **Overlap** | Two elements occupying the same space |
| **Horizontal scroll** | Page wider than screen (usually a bug) |
| **Viewport** | The visible screen area (varies by device) |
| **Responsive** | Layout adapts to different screen sizes |
| **Touch target** | Tappable area; should be ≥ 44px for fingers |
| **Computed style** | The actual CSS values the browser applied |
| **Bounding box** | An element's position + size rectangle |
| **maxDiffPixelRatio** | Allowed % of differing pixels before fail |
| **Mask** | Hiding dynamic regions so they don't cause false diffs |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial visual QA design (5 techniques, config-driven) |

---

## End of Visual QA Test Design

```
This is Suite 3 — the "does it LOOK right?" tests.

5 techniques:
   1. Visual Regression — catches anything that looks different
   2. Layout Assertion — catches overflow/overlap/off-screen precisely
   3. Font & Thai — catches tofu/floating vowels/mojibake
   4. Responsive Matrix — catches breakage at different screen sizes
   5. Style Audit — catches wrong color/font/size (config-driven)

Generic by design: change the config, not the tests.

Functional tests prove it WORKS.
Human acceptance proves a human can USE it.
Visual QA proves it LOOKS right.

All three together = software you can trust to show a customer.

A visual test should fail when a human would say "that looks broken,"
and pass only when a human would say "that looks professional."
```
