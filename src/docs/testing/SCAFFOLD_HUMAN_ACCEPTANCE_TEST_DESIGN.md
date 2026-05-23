# SCAFFOLD — Human Acceptance Test Design

**Document:** `SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md`
**Created:** 2026-05-20
**Status:** LOCKED v1.1
**Audience:** AI agent implementing tests + นายท่าน (manual QA) + QA reviewer
**Depends on:** Test Handoff Files 01-06, File 03 (Live Acceptance),
`src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md`,
`src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md`,
`src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md`,
`src/docs/reference/SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md`,
`src/docs/reference/SCAFFOLD_TEST_HANDOFF_ADDENDUM_v1.1.md`,
`src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md`
**Purpose:** Test cases that prove the app works like a real human uses it —
            not just "tests are green"

---

## Table of Contents

```
0. Why This Document Exists (read this first)
1. The Trust Problem — Why "Green Tests" Aren't Enough
2. The 5 Levels of Test Confidence
3. The Human Journey — What We Actually Test
4. Strict Visibility + Clickability (not just "element exists")
5. Semantic Result Reading (result matches what you typed)
6. Visual Regression (see it with your eyes)
7. Canvas Verification (the drawing actually appears)
8. File Open + Content Verification (the file is really correct)
9. The Anti-Self-Deception Rules
10. How to Reduce Bugs to Minimum (the real question)
11. Automated Spec (for AI agent + CI)
12. Manual QA Checklist (for นายท่าน to click through)
13. Acceptance Criteria
14. Glossary
15. Post-Test Hardening Packet
```

---

## 0. Why This Document Exists (read this first)

```
นายท่าน said:
"แม้ตอนนี้จะใช้ Playwright แต่ไม่เชื่อใจ"
"อยากได้เคสที่เปิด Frontend จริง ไล่กด 1 2 3 ว่ากดได้"
"พิมพ์ข้อความ อ่านผลลัพธ์ จิ้ม Canvas ว่ารูปขึ้น"
"จิ้มหน้าเปิดไฟล์ ว่าทำงานจริง ข้อมูลข้างในถูกต้อง"
"ไม่ได้จบสายตรง ไม่รู้ว่าเขา test กันยังไงให้ bug น้อยสุด"

This document answers ALL of that.

It is written for someone who is NOT a software engineer.
It explains the WHY before the HOW.
It gives นายท่าน a checklist to click through personally.
It gives the AI agent a spec to automate.
```

### 0.1 The One-Sentence Summary

```
"A test should fail when a real human would be unhappy,
 and pass only when a real human would be satisfied."

If a test passes but a human clicking through would hit a bug,
the test is LYING. This document is about catching liars.
```

---

## 1. The Trust Problem — Why "Green Tests" Aren't Enough

### 1.1 The Story of the Lying Test

```
Imagine this test:

   test("brief page works", () => {
       const page = open("/brief");
       expect(page.hasElement("send-button")).toBe(true);
   });

It passes. Green checkmark. Everyone happy.

BUT in reality:
   - The send button is there in the HTML...
   - ...but it's hidden behind a loading spinner that never disappears
   - ...or it's grayed out (disabled) and can't be clicked
   - ...or clicking it does nothing because the handler is broken

The test said GREEN. The user sees a broken page.
THIS is why นายท่าน doesn't trust tests. นายท่าน is RIGHT.
```

### 1.2 The Three Lies Tests Tell

```
LIE 1: "The element exists" (but user can't see or use it)
   element in HTML ≠ element visible ≠ element clickable

LIE 2: "The page loaded" (but with wrong data)
   page rendered ≠ page shows correct content

LIE 3: "No error thrown" (but result is nonsense)
   code didn't crash ≠ result is meaningful

This document catches all three lies.
```

### 1.3 Why Playwright Alone Isn't Enough

```
Playwright is a good tool. But how you USE it matters:

WEAK Playwright (lies easily):
   await page.locator("#send").click();   // clicks even if invisible
   expect(await page.locator("#result").count()).toBe(1);  // exists ≠ correct

STRONG Playwright (this document):
   const btn = page.locator("#send");
   await expect(btn).toBeVisible();        // must be SEEN
   await expect(btn).toBeEnabled();        // must be CLICKABLE
   await btn.click();
   await expect(page.locator("#result")).toContainText("3 bedrooms");  // CORRECT content
   await screenshot("after-send.png");     // HUMAN can verify
```

We keep Playwright. We make it strict. We add eyes (screenshots).

---

## 2. The 5 Levels of Test Confidence

```
For someone not from software, here's how much to trust each test type:

┌──────────────────────────────────────────────────────────────────┐
│ Level 1: Unit test          │ Trust: ★☆☆☆☆                       │
│ "Does this small function    │ Catches: logic bugs in isolation   │
│  return the right number?"   │ Misses: everything about real use  │
├──────────────────────────────────────────────────────────────────┤
│ Level 2: Mocked test         │ Trust: ★★☆☆☆                       │
│ "If backend SAYS X,          │ Catches: UI display bugs           │
│  does UI show X?"            │ Misses: whether backend really     │
│ (uses page.route fake data)  │         says X                     │
├──────────────────────────────────────────────────────────────────┤
│ Level 3: Live E2E            │ Trust: ★★★☆☆                       │
│ "Open real server, click,    │ Catches: integration bugs          │
│  check element appears"      │ Misses: invisible/wrong content    │
│ (File 03 is here)            │                                    │
├──────────────────────────────────────────────────────────────────┤
│ Level 4: Human-Mimicking     │ Trust: ★★★★☆  ← THIS DOCUMENT     │
│ "Open real server, verify    │ Catches: visible/clickable/correct │
│  visible + clickable +       │ Misses: subjective UX quality      │
│  content correct + see it"   │                                    │
├──────────────────────────────────────────────────────────────────┤
│ Level 5: Manual QA           │ Trust: ★★★★★                       │
│ "A human clicks through       │ Catches: everything a human sees   │
│  and judges"                 │ Misses: nothing — but slow + costly │
│ (Manual checklist §12)       │                                    │
└──────────────────────────────────────────────────────────────────┘

นายท่าน's gut feeling = Level 3 is not enough. CORRECT.
This document brings us to Level 4 (automated) + Level 5 (manual checklist).
```

---

## 3. The Human Journey — What We Actually Test

### 3.1 The Journey (exactly what นายท่าน described)

```
Step 1:  Open the website (real, deployed)
Step 2:  Sign up / log in (real account)
Step 3:  Create a new project
Step 4:  Go to Brief page
Step 5:  See the input box (verify it's THERE and USABLE)
Step 6:  Type a house description ("2-story, 3 bedrooms, north")
Step 7:  Click Send (verify button is clickable, then click)
Step 8:  Wait for AI response (verify it appears)
Step 9:  READ the response (verify it makes sense — mentions 3 bedrooms)
Step 10: Click to Canvas page
Step 11: SEE the floor plan drawing appear (verify it renders)
Step 12: Verify the drawing matches (2 floors, rooms present)
Step 13: Click to Documents page
Step 14: Click Generate on a document
Step 15: Click Download
Step 16: OPEN the downloaded file
Step 17: READ the content (verify it's correct — has the right numbers)

Every step: screenshot. Every step: strict check. Every step: human-verifiable.
```

### 3.2 What Each Step Proves

```
Step       Proves                          Catches bug like...
──────────────────────────────────────────────────────────────────
1-2        Site loads + auth works         "login button does nothing"
3          Project creation works          "create fails silently"
4-5        Brief UI is usable              "input box is hidden"
6-7        Input + send works              "send button is disabled"
8-9        AI pipeline works + correct      "response is empty / wrong"
10-12      Canvas renders correctly        "blank canvas / wrong floors"
13-15      Document generation works       "generate spins forever"
16-17      File is real + correct          "PDF is corrupt / wrong data"
```

---

## 4. Strict Visibility + Clickability

This is the heart of catching LIE 1.

### 4.1 The Rules

```
Before clicking ANYTHING, verify (in order):

1. Element EXISTS in the page
2. Element is VISIBLE (not display:none, not opacity:0, not off-screen)
3. Element is in the VIEWPORT (scrolled into view)
4. Element is ENABLED (not disabled, not grayed out)
5. Element is NOT COVERED (no spinner/modal on top of it)
6. Element is STABLE (not still animating/moving)

ONLY THEN: click.

If any of 1-6 fail → test fails with a CLEAR message about WHICH check failed.
```

### 4.2 Implementation (Playwright strict mode)

```typescript
// src/frontend/e2e/helpers/strict_interactions.ts

import { type Page, type Locator, expect } from "@playwright/test";


/**
 * Click an element ONLY after proving a human could click it.
 * Throws a descriptive error if any precondition fails.
 */
export async function humanClick(
  page: Page,
  selector: string,
  description: string,
): Promise<void> {
  const el = page.locator(selector);

  // 1. EXISTS
  const count = await el.count();
  if (count === 0) {
    throw new Error(`[humanClick] "${description}" — element NOT FOUND: ${selector}`);
  }
  if (count > 1) {
    throw new Error(
      `[humanClick] "${description}" — ${count} elements match ${selector}; ` +
      `selector is ambiguous (a human wouldn't know which to click)`,
    );
  }

  // 2. VISIBLE
  await expect(el, `"${description}" must be visible`).toBeVisible({ timeout: 10000 });

  // 3. IN VIEWPORT (scroll into view; fail if can't)
  await el.scrollIntoViewIfNeeded();
  const box = await el.boundingBox();
  if (!box) {
    throw new Error(`[humanClick] "${description}" — has no bounding box (not rendered)`);
  }

  // 4. ENABLED
  await expect(el, `"${description}" must be enabled (not grayed out)`).toBeEnabled({
    timeout: 5000,
  });

  // 5. NOT COVERED — Playwright's click does this check automatically with
  //    { trial: true } first, but we make it explicit
  try {
    await el.click({ trial: true });  // dry-run: checks if click WOULD work
  } catch (e) {
    throw new Error(
      `[humanClick] "${description}" — element is COVERED by something ` +
      `(spinner? modal? overlay?). A human would be blocked. Detail: ${e}`,
    );
  }

  // 6. STABLE — wait for no movement (Playwright auto-waits, but be explicit)
  await page.waitForTimeout(150);  // small settle time for animations

  // ALL CHECKS PASSED → actually click
  await el.click();
}


/**
 * Type into a field ONLY after proving a human could type there.
 */
export async function humanType(
  page: Page,
  selector: string,
  text: string,
  description: string,
): Promise<void> {
  const el = page.locator(selector);

  await expect(el, `"${description}" must exist`).toHaveCount(1);
  await expect(el, `"${description}" must be visible`).toBeVisible({ timeout: 10000 });
  await el.scrollIntoViewIfNeeded();
  await expect(el, `"${description}" must be editable`).toBeEditable({ timeout: 5000 });

  await el.click();           // focus
  await el.fill("");          // clear
  await el.fill(text);        // type

  // VERIFY the text actually went in (catches "input ignores typing")
  const actualValue = await el.inputValue();
  if (actualValue !== text) {
    throw new Error(
      `[humanType] "${description}" — typed "${text}" but field shows "${actualValue}". ` +
      `The input is not accepting text correctly.`,
    );
  }
}


/**
 * Verify an element is visible AND has meaningful content (not blank).
 */
export async function humanCanSee(
  page: Page,
  selector: string,
  description: string,
): Promise<string> {
  const el = page.locator(selector);
  await expect(el, `"${description}" must be visible`).toBeVisible({ timeout: 15000 });

  const text = (await el.textContent()) || "";
  if (text.trim().length === 0) {
    // Could be an image/canvas — check it has size
    const box = await el.boundingBox();
    if (!box || box.width < 5 || box.height < 5) {
      throw new Error(
        `[humanCanSee] "${description}" — visible but EMPTY ` +
        `(no text, no size). A human would see nothing.`,
      );
    }
  }
  return text;
}
```

### 4.3 Why This Catches Real Bugs

```
Bug: "Send button is there but disabled until form validates"
   → humanClick checks toBeEnabled() → FAILS with clear message

Bug: "Loading spinner covers the button forever"
   → humanClick trial-click → FAILS "element is COVERED"

Bug: "Input box exists but JavaScript handler is broken, typing does nothing"
   → humanType verifies inputValue === text → FAILS

Bug: "Two buttons both match #submit"
   → humanClick count check → FAILS "selector is ambiguous"

These are EXACTLY the bugs that slip past weak tests.
```

---

## 5. Semantic Result Reading

This catches LIE 3 — "no error" but result is nonsense.

### 5.1 The Principle

```
After the AI responds to "2-story house, 3 bedrooms, north",
the test must verify the RESULT MATCHES THE INPUT:

   ✓ Response mentions "3 bedrooms" (or shows 3 bedroom rooms)
   ✓ Response mentions "2 floors" / "2-story"
   ✓ Response mentions "north" orientation
   ✗ Response does NOT say "south" (would be wrong)
   ✗ Response does NOT show 5 bedrooms (would be wrong)

This is "reading the result like a human would."
```

### 5.2 Implementation

```typescript
// src/frontend/e2e/helpers/semantic_checks.ts

import { type Page, expect } from "@playwright/test";


export interface ExpectedBriefResult {
  floor_count: number;       // 2
  bedroom_count: number;     // 3
  bathroom_count: number;    // 2
  orientation: string;       // "north"
  forbidden_terms: string[]; // ["south", "east", "west"] — wrong orientations
}


/**
 * Read the brief response and verify it semantically matches the input.
 */
export async function verifyBriefResultMakesSense(
  page: Page,
  expected: ExpectedBriefResult,
): Promise<{ passed: boolean; issues: string[] }> {
  const issues: string[] = [];

  // Get the full response text the user would read
  const responseArea = page.locator('[data-testid="chat-bubble-assistant"]').last();
  await expect(responseArea).toBeVisible({ timeout: 30000 });
  const responseText = ((await responseArea.textContent()) || "").toLowerCase();

  // CHECK 1: orientation present
  if (!responseText.includes(expected.orientation.toLowerCase())) {
    issues.push(
      `Response should mention orientation "${expected.orientation}" but doesn't`,
    );
  }

  // CHECK 2: forbidden orientations absent
  for (const forbidden of expected.forbidden_terms) {
    if (responseText.includes(forbidden.toLowerCase())) {
      issues.push(
        `Response mentions WRONG orientation "${forbidden}" — user said "${expected.orientation}"`,
      );
    }
  }

  // CHECK 3: floor count (look for "2 floor", "2-story", "two story")
  const floorPatterns = [
    `${expected.floor_count} floor`,
    `${expected.floor_count}-story`,
    `${expected.floor_count} story`,
    `${numberToWord(expected.floor_count)} story`,
    `${numberToWord(expected.floor_count)} floor`,
  ];
  if (!floorPatterns.some((p) => responseText.includes(p))) {
    issues.push(
      `Response should indicate ${expected.floor_count} floors but no mention found`,
    );
  }

  // CHECK 4: bedroom count
  const bedroomPatterns = [
    `${expected.bedroom_count} bedroom`,
    `${numberToWord(expected.bedroom_count)} bedroom`,
  ];
  if (!bedroomPatterns.some((p) => responseText.includes(p))) {
    issues.push(
      `Response should indicate ${expected.bedroom_count} bedrooms but no mention found`,
    );
  }

  return { passed: issues.length === 0, issues };
}


function numberToWord(n: number): string {
  const words = ["zero", "one", "two", "three", "four", "five", "six"];
  return words[n] || String(n);
}


/**
 * Verify Canvas shows the right number of floors + rooms.
 */
export async function verifyCanvasMatchesBrief(
  page: Page,
  expected: ExpectedBriefResult,
): Promise<{ passed: boolean; issues: string[] }> {
  const issues: string[] = [];

  // Count floor elements
  const floors = page.locator('[data-testid="canvas-floor"]');
  const floorCount = await floors.count();
  if (floorCount !== expected.floor_count) {
    issues.push(
      `Canvas shows ${floorCount} floors, expected ${expected.floor_count}`,
    );
  }

  // Count room elements
  const rooms = page.locator('[data-testid="canvas-room"]');
  const roomCount = await rooms.count();
  const minRooms = expected.bedroom_count + expected.bathroom_count;
  if (roomCount < minRooms) {
    issues.push(
      `Canvas shows ${roomCount} rooms, expected at least ${minRooms} ` +
      `(${expected.bedroom_count} bed + ${expected.bathroom_count} bath)`,
    );
  }

  // Count bedroom-type rooms specifically
  const bedrooms = page.locator('[data-testid="canvas-room"][data-room-kind="bedroom"]');
  const bedroomCount = await bedrooms.count();
  if (bedroomCount !== expected.bedroom_count) {
    issues.push(
      `Canvas shows ${bedroomCount} bedrooms, expected ${expected.bedroom_count}`,
    );
  }

  return { passed: issues.length === 0, issues };
}
```

### 5.3 The Three Depths of Result Reading (per นายท่าน Q2 = A+B+C)

```
Depth A: "Result appeared + has content"
   → humanCanSee() — element visible + not blank

Depth B: "Result matches what I typed"
   → verifyBriefResultMakesSense() — 3 bedrooms in → 3 bedrooms out

Depth C: "Content inside downloaded file is correct"
   → §8 file content verification — open PDF, read "3 bedrooms"

All three implemented. All three required.
```

---

## 6. Visual Regression (see it with your eyes)

This catches bugs that NO text check can catch — layout breakage, overlaps, blank renders.

### 6.1 The Principle

```
Some bugs have no error and no wrong text — they just LOOK wrong:
   - Floor plan renders as a black box
   - Text overlaps and is unreadable
   - Button moved off-screen
   - Canvas is blank white

Text checks can't catch these. Only EYES can.
So we take screenshots + compare against a known-good baseline.
```

### 6.2 Implementation

```typescript
// src/frontend/e2e/helpers/visual_regression.ts

import { type Page, expect } from "@playwright/test";


/**
 * Capture a screenshot and compare against the stored baseline.
 * On first run, the baseline is created. On later runs, it's compared.
 * Fails if pixels differ beyond threshold.
 */
export async function visualCheck(
  page: Page,
  name: string,
  options: { maxDiffPixelRatio?: number; fullPage?: boolean } = {},
): Promise<void> {
  const { maxDiffPixelRatio = 0.02, fullPage = false } = options;

  // Wait for the page to settle (no network, no animation)
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(500);

  // Playwright's built-in screenshot comparison
  await expect(page).toHaveScreenshot(`${name}.png`, {
    maxDiffPixelRatio,   // allow 2% pixel difference (fonts/antialiasing)
    fullPage,
    animations: "disabled",  // freeze animations for stable comparison
  });
}


/**
 * Verify a Canvas element actually rendered something (not blank).
 * Catches "blank canvas" bug that element-exists checks miss.
 */
export async function verifyCanvasNotBlank(
  page: Page,
  canvasSelector: string = '[data-testid="canvas-page"] canvas',
): Promise<void> {
  const canvas = page.locator(canvasSelector).first();
  await expect(canvas).toBeVisible({ timeout: 15000 });

  // Read the canvas pixel data; verify it's not all one color (blank)
  const isBlank = await canvas.evaluate((el: HTMLCanvasElement) => {
    const ctx = el.getContext("2d");
    if (!ctx) return true;  // no context = blank

    const { width, height } = el;
    if (width === 0 || height === 0) return true;  // zero-size = blank

    const imageData = ctx.getImageData(0, 0, width, height);
    const data = imageData.data;

    // Sample pixels; if all identical → blank
    const firstPixel = [data[0], data[1], data[2], data[3]];
    let differentPixelFound = false;
    for (let i = 0; i < data.length; i += 4 * 100) {  // sample every 100 pixels
      if (
        data[i] !== firstPixel[0] ||
        data[i + 1] !== firstPixel[1] ||
        data[i + 2] !== firstPixel[2]
      ) {
        differentPixelFound = true;
        break;
      }
    }
    return !differentPixelFound;  // all same = blank
  });

  if (isBlank) {
    throw new Error(
      `[verifyCanvasNotBlank] Canvas is BLANK (all one color). ` +
      `The drawing did not render. A human would see an empty box.`,
    );
  }
}
```

### 6.3 Baseline Management

```
First run:    Playwright saves screenshots as "baseline" (golden images)
              Stored in: src/frontend/e2e/__screenshots__/

Later runs:   New screenshot compared pixel-by-pixel to baseline
              If diff > 2% → FAIL + saves diff image showing what changed

When UI changes intentionally:
   Run: npx playwright test --update-snapshots
   Review the new baselines (look at them with your eyes!)
   Commit the new baselines

CAUTION: Only update baselines after a HUMAN confirms the new look is correct.
         Auto-updating baselines = defeating the purpose.
```

---

## 7. Canvas Verification

The specific concern นายท่าน raised: "จิ้ม Canvas ว่ารูปขึ้น" (verify the drawing appears).

### 7.1 Three Checks for Canvas

```
Check 1: Canvas element exists + visible
   → humanCanSee()

Check 2: Canvas is NOT blank (actually drew something)
   → verifyCanvasNotBlank() (§6.2)

Check 3: Canvas content matches brief (right floors/rooms)
   → verifyCanvasMatchesBrief() (§5.2)

Plus: Screenshot for human eyes (§6.2 visualCheck)
```

### 7.2 The Full Canvas Test

```typescript
// part of src/frontend/e2e/human-journey.spec.ts

test("Canvas renders the floor plan correctly", async ({ page }) => {
  // ... (assume already logged in + brief submitted) ...

  // Navigate to Canvas
  await humanClick(page, '[data-testid="nav-canvas"]', "Canvas navigation link");

  // Check 1: Canvas page loaded
  await humanCanSee(page, '[data-testid="canvas-page"]', "Canvas page");

  // Check 2: Canvas not blank
  await verifyCanvasNotBlank(page);

  // Check 3: Content matches
  const result = await verifyCanvasMatchesBrief(page, {
    floor_count: 2,
    bedroom_count: 3,
    bathroom_count: 2,
    orientation: "north",
    forbidden_terms: ["south"],
  });
  expect(result.passed, result.issues.join("; ")).toBe(true);

  // Check 4: Human-verifiable screenshot
  await visualCheck(page, "canvas-2floor-3bed", { fullPage: true });

  // Bonus: can the user interact? (zoom, pan)
  await humanClick(page, '[data-testid="canvas-zoom-in"]', "Canvas zoom-in button");
  await page.waitForTimeout(300);
  await visualCheck(page, "canvas-zoomed-in");
});
```

---

## 8. File Open + Content Verification

The concern: "จิ้มหน้าเปิดไฟล์ ว่าทำงานจริง ข้อมูลข้างในถูกต้อง" (open file, verify content correct).

### 8.1 The Flow

```
1. Click Generate (humanClick)
2. Wait for generation to finish (verify status changes)
3. Click Download (humanClick)
4. Capture the downloaded file
5. OPEN the file (parse PDF/XLSX)
6. READ the content
7. VERIFY content matches brief (3 bedrooms → file says 3 bedrooms)
```

### 8.2 Implementation

```typescript
// src/frontend/e2e/helpers/file_verification.ts

import { type Page, type Download, expect } from "@playwright/test";
import * as fs from "fs/promises";
import * as path from "path";


/**
 * Generate + download a document, then verify its content.
 */
export async function generateDownloadAndVerify(
  page: Page,
  docCode: string,
  evidenceDir: string,
  expectedContent: string[],   // strings that MUST appear in the file
): Promise<{ passed: boolean; issues: string[]; filePath: string }> {
  const issues: string[] = [];

  // 1. Generate
  const generateBtn = `[data-doc-code="${docCode}"] button[data-action="generate"]`;
  if (await page.locator(generateBtn).isVisible()) {
    await humanClick(page, generateBtn, `Generate button for ${docCode}`);
  }

  // 2. Wait for ready status (verify status really changes — not stuck)
  const statusSelector = `[data-doc-code="${docCode}"][data-doc-status]`;
  await expect(
    page.locator(statusSelector),
    `${docCode} should reach "live"/"ready" status`,
  ).toHaveAttribute("data-doc-status", /live|ready/, { timeout: 60000 });

  // 3. Download
  const downloadBtn = `[data-doc-code="${docCode}"] button[data-action="download"]`;
  const downloadPromise = page.waitForEvent("download", { timeout: 30000 });
  await humanClick(page, downloadBtn, `Download button for ${docCode}`);
  const download: Download = await downloadPromise;

  // 4. Save the file
  const ext = docCode.match(/A[345]|E2|S2|C2/) ? "xlsx" : "pdf";
  const filePath = path.join(evidenceDir, "downloads", `${docCode}.${ext}`);
  await fs.mkdir(path.dirname(filePath), { recursive: true });
  await download.saveAs(filePath);

  // 5. Verify file is not empty / not corrupt
  const stat = await fs.stat(filePath);
  if (stat.size < 1024) {
    issues.push(`${docCode} file is suspiciously small (${stat.size} bytes) — likely corrupt`);
    return { passed: false, issues, filePath };
  }

  // 6+7. Open + verify content
  const contentCheck = await verifyFileContent(filePath, ext, expectedContent);
  issues.push(...contentCheck.issues);

  return { passed: issues.length === 0, issues, filePath };
}


/**
 * Open a PDF or XLSX and verify expected strings appear.
 * This runs in a Node context (not browser), so we shell out to a parser.
 */
async function verifyFileContent(
  filePath: string,
  ext: string,
  expectedContent: string[],
): Promise<{ issues: string[] }> {
  const issues: string[] = [];

  // Extract text via a backend parser endpoint OR a node library
  // For PDF: pdf-parse; for XLSX: xlsx (SheetJS)
  let extractedText = "";

  if (ext === "pdf") {
    extractedText = await extractPdfText(filePath);
  } else if (ext === "xlsx") {
    extractedText = await extractXlsxText(filePath);
  }

  const lowerText = extractedText.toLowerCase();

  for (const expected of expectedContent) {
    if (!lowerText.includes(expected.toLowerCase())) {
      issues.push(
        `File ${path.basename(filePath)} should contain "${expected}" but it's MISSING. ` +
        `The file opened but the content is wrong.`,
      );
    }
  }

  // Mojibake check
  if (lowerText.includes("\ufffd") || lowerText.includes("à¸")) {
    issues.push(`File ${path.basename(filePath)} has GARBLED TEXT (mojibake)`);
  }

  return { issues };
}


async function extractPdfText(filePath: string): Promise<string> {
  // Use pdf-parse (npm package)
  const pdfParse = (await import("pdf-parse")).default;
  const buffer = await fs.readFile(filePath);
  const data = await pdfParse(buffer);
  return data.text;
}


async function extractXlsxText(filePath: string): Promise<string> {
  // Use SheetJS
  const XLSX = await import("xlsx");
  const buffer = await fs.readFile(filePath);
  const wb = XLSX.read(buffer, { type: "buffer" });
  let allText = "";
  for (const sheetName of wb.SheetNames) {
    const sheet = wb.Sheets[sheetName];
    allText += XLSX.utils.sheet_to_txt(sheet) + "\n";
  }
  return allText;
}
```

### 8.3 The Full File Test

```typescript
test("Documents generate, download, and contain correct data", async ({ page }) => {
  // ... (logged in + brief submitted + on documents page) ...

  // Test A1 Floor Plan PDF
  const a1Result = await generateDownloadAndVerify(
    page,
    "A1",
    evidenceDir,
    ["floor plan", "bedroom", "north"],  // must appear in the PDF
  );
  expect(a1Result.passed, a1Result.issues.join("; ")).toBe(true);

  // Test A5 BOQ XLSX
  const a5Result = await generateDownloadAndVerify(
    page,
    "A5",
    evidenceDir,
    ["description", "quantity", "total", "thb"],  // BOQ columns
  );
  expect(a5Result.passed, a5Result.issues.join("; ")).toBe(true);
});
```

---

## 9. The Anti-Self-Deception Rules

How to make sure the test isn't lying to itself. This is critical.

### 9.1 The Rules

```
Rule 1: Never use page.route() in human-journey tests.
   Mocking = testing a fake. We test the real thing.

Rule 2: Never assert only ".count() > 0" or ".exists()".
   Existence ≠ usability. Always check visible + enabled.

Rule 3: Never click without humanClick() (visible+enabled+not-covered).
   Direct .click() can click invisible elements = lying.

Rule 4: Never trust "no error thrown" as success.
   Always assert POSITIVE content (the right text appeared).

Rule 5: Always screenshot at every meaningful step.
   A human reviewer must be able to see what happened.

Rule 6: Never auto-update visual baselines without human review.
   Auto-accept = the test approves its own bugs.

Rule 7: Every assertion failure must say WHY in plain language.
   "expect(true).toBe(false)" is useless.
   "Send button is disabled — user can't submit" is useful.

Rule 8: Test the SAD path too (what if AI returns nothing?).
   A test that only checks success misses half the bugs.

Rule 9: If a test is flaky (passes sometimes), it's a LIAR. Fix or delete.
   A flaky test trains you to ignore failures = worse than no test.

Rule 10: Read the result like a skeptical human, not a hopeful one.
   "Does this PROVE it works?" not "Could this mean it works?"

Rule 11: A current requirement may not disappear behind skip/pass.
   If a document, DB field, UI action, citation, or artifact is marked current,
   the test must fail when it is absent. Use future markers only when the
   product requirement is explicitly deferred with a written rationale.

Rule 12: Post-test evidence is mandatory, not optional.
   A release is not accepted from CI/CD green alone. Post-test must save
   screenshots, network snippets, lineage IDs, artifact hashes, parsed file
   evidence, isolation proof, and the review packet verdict.

Rule 13: Audience ZIP packages are their own product surface.
   A single export download does not prove owner.zip, engineer.zip, or
   contractor.zip. Each package must be opened and checked separately.

Rule 14: DB/data-contract gaps block document acceptance.
   Do not accept A6/A7/C4/X3 from text labels alone if the model lacks the
   required source data such as section lines, roof geometry, footing data,
   lot boundary, setbacks, wall graph, or opening placement.

Rule 15: RAG citations are strict when RAG is in the journey.
   If the brief answer claims source-backed guidance, citations must be
   non-empty and must resolve to curated source metadata. Conditional
   "if citations exist" checks are too weak for post-test.

Rule 16: Negative controls must fail.
   The post-test suite must prove its own guards by feeding known-bad samples:
   mojibake text, corrupt file bytes, fake citation source paths, missing
   required documents, and cross-account downloads.
```

### 9.2 The Skeptic's Questions (for every test)

```
Before trusting a test, ask:

1. "If the feature were broken, would this test fail?"
   If not → the test is useless.

2. "Could this test pass while a user sees a bug?"
   If yes → the test is lying.

3. "Am I checking what the user SEES, or just what the code DOES?"
   User-visible > internal state.

4. "Did I verify the CONTENT, or just that something appeared?"
   Content correctness > mere presence.

5. "Would I bet money this feature works, based on this test?"
   If not → strengthen the test.
```

---

## 10. How to Reduce Bugs to Minimum (the real question)

นายท่าน asked: "เขา test กันยังไงให้ bug น้อยสุด" — here's the honest answer.

### 10.1 The Truth About Zero Bugs

```
Honest truth: you can NEVER reach zero bugs. Anyone who says otherwise is lying.

The goal is not "zero bugs."
The goal is "no SERIOUS bug reaches the user, and bugs that do are found FAST."

This is achievable. Here's how.
```

### 10.2 The Bug-Reduction Pyramid

```
                    ┌─────────────┐
                    │  Manual QA  │  ← slowest, catches UX bugs
                    │  (humans)   │     (a few per release)
                    └─────────────┘
                  ┌─────────────────┐
                  │ Human-Journey   │  ← this document
                  │ E2E (Level 4)   │     (run before each release)
                  └─────────────────┘
                ┌─────────────────────┐
                │  Live E2E (Level 3) │  ← File 03
                │  (run after deploy) │     (run on every deploy)
                └─────────────────────┘
              ┌─────────────────────────┐
              │  Integration (Level 2)  │  ← File 02
              │  (run on every commit)  │
              └─────────────────────────┘
            ┌─────────────────────────────┐
            │     Unit tests (Level 1)    │  ← fastest, most numerous
            │   (run on every save)       │     (hundreds, run constantly)
            └─────────────────────────────┘

More tests at the bottom (fast, cheap).
Fewer at the top (slow, thorough).
Each layer catches what the layer below missed.
```

### 10.3 The 7 Habits That Minimize Bugs

```
Habit 1: Test the user journey, not just functions.
   A function can be perfect while the journey is broken.

Habit 2: Make tests FAIL LOUD with clear messages.
   A test that fails confusingly will be ignored.

Habit 3: Run tests automatically (CI), not "when I remember."
   Humans forget. Machines don't.

Habit 4: Fix flaky tests immediately. Never tolerate them.
   One flaky test poisons trust in ALL tests.

Habit 5: When a bug is found, write a test that catches it FIRST,
         then fix the bug.
   This guarantees the bug never returns. (Regression prevention.)

Habit 6: Review screenshots/visuals with human eyes before release.
   Some bugs only eyes can catch.

Habit 7: Test the SAD paths (errors, empty, slow) as much as happy paths.
   Users hit sad paths constantly. Most bugs live there.
```

### 10.4 The Bug-Found-When Matrix (cost of finding bugs late)

```
When bug is found        Cost to fix      How this doc helps
─────────────────────────────────────────────────────────────────
While coding (unit)      1× (minutes)     Level 1 tests
On commit (integration)  3× (hours)       Level 2 (File 02)
After deploy (live E2E)  10× (half day)   Level 3 (File 03)
Human-journey test       15× (a day)      Level 4 (THIS DOC)
Manual QA before launch  30× (days)       Level 5 (§12 checklist)
Customer reports it      100× (reputation + emergency fix + trust loss)

GOAL: catch bugs as far LEFT as possible.
This document catches them at Level 4 — before customers do.
```

### 10.5 Realistic Bug Budget for SCAFFOLD MVP

```
Per DoD §6 (Go-Live criteria):
   P1 (critical, blocks use):     0 open at launch
   P2 (major, workaround exists): < 5 open, all documented
   P3 (minor, cosmetic):          < 20 open, in backlog

This is NOT "zero bugs." This is "no bug that ruins the user's day."
That's what realistic, fundable software looks like.
```

---

## 11. Automated Spec (for AI agent + CI)

### 11.1 The Master Human-Journey Test File

```typescript
// src/frontend/e2e/human-journey.spec.ts
/**
 * THE HUMAN JOURNEY TEST
 *
 * Mimics a real person using SCAFFOLD end-to-end.
 * NO MOCKS. Strict visibility. Semantic verification. Visual diff.
 *
 * This is the test นายท่าน asked for:
 * "open frontend, click 1-2-3, type, read result, check canvas, open file"
 *
 * Runs against deployed Cloud Run (SCAFFOLD_LIVE_E2E=1).
 */

import { test, expect } from "@playwright/test";

import { generateTestUser, registerAndLogin } from "./helpers/test_user";
import { humanClick, humanType, humanCanSee } from "./helpers/strict_interactions";
import {
  verifyBriefResultMakesSense,
  verifyCanvasMatchesBrief,
} from "./helpers/semantic_checks";
import { visualCheck, verifyCanvasNotBlank } from "./helpers/visual_regression";
import { generateDownloadAndVerify } from "./helpers/file_verification";
import { startEvidenceCollection, saveScreenshot } from "./helpers/evidence";


const LIVE = process.env.SCAFFOLD_LIVE_E2E === "1";
test.skip(!LIVE, "Human journey runs only in live mode (SCAFFOLD_LIVE_E2E=1)");

test.describe.configure({ mode: "serial" });


test("THE HUMAN JOURNEY — full click-through, real, verified", async ({ page, context }) => {
  const user = generateTestUser("journey");
  const today = new Date().toISOString().slice(0, 10);
  const evidenceDir = `scratch/human-journey/${today}`;
  await startEvidenceCollection(context, evidenceDir);

  const expectedResult = {
    floor_count: 2,
    bedroom_count: 3,
    bathroom_count: 2,
    orientation: "north",
    forbidden_terms: ["south"],
  };

  // ═══ STEP 1: Open + sign up ═══════════════════════════════
  await registerAndLogin(page, user);
  await saveScreenshot(page, evidenceDir, "step01_logged_in.png");
  await visualCheck(page, "01_home_after_login");

  // ═══ STEP 2: Create project ═══════════════════════════════
  await humanClick(page, '[data-testid="new-project-btn"]', "New Project button");
  await humanType(page, '[data-testid="project-name-input"]', "Human Journey Test", "Project name");
  await humanClick(page, '[data-testid="create-project-submit"]', "Create Project submit");
  await page.waitForURL(/\/projects\/[^/]+/);
  await saveScreenshot(page, evidenceDir, "step02_project_created.png");

  // ═══ STEP 3: Go to Brief ══════════════════════════════════
  await humanClick(page, '[data-testid="nav-brief"]', "Brief navigation");

  // ═══ STEP 4: Verify input box is THERE and USABLE ═════════
  await humanCanSee(page, '[data-testid="brief-composer"]', "Brief input area");
  await saveScreenshot(page, evidenceDir, "step04_brief_page.png");
  await visualCheck(page, "04_brief_empty");

  // ═══ STEP 5: Type the house description ═══════════════════
  await humanType(
    page,
    '[data-testid="brief-composer-textarea"]',
    "I want a two-story house with 3 bedrooms, 2 bathrooms, facing north, on a 50 sq.wah lot, budget 2.5 million baht",
    "Brief description input",
  );
  await saveScreenshot(page, evidenceDir, "step05_typed_brief.png");

  // ═══ STEP 6: Click Send (verify clickable first) ══════════
  await humanClick(page, '[data-testid="brief-composer-send"]', "Send button");

  // ═══ STEP 7: Wait for + READ the AI response ══════════════
  await humanCanSee(page, '[data-testid="chat-bubble-assistant"]', "AI response");
  await saveScreenshot(page, evidenceDir, "step07_ai_response.png");
  await visualCheck(page, "07_brief_response");

  // ═══ STEP 8: Verify response MAKES SENSE ══════════════════
  const briefCheck = await verifyBriefResultMakesSense(page, expectedResult);
  expect(briefCheck.passed, `Brief result issues: ${briefCheck.issues.join("; ")}`).toBe(true);

  // ═══ STEP 9: Go to Canvas ═════════════════════════════════
  await humanClick(page, '[data-testid="nav-canvas"]', "Canvas navigation");
  await humanCanSee(page, '[data-testid="canvas-page"]', "Canvas page");

  // ═══ STEP 10: Verify drawing ACTUALLY RENDERED ════════════
  await verifyCanvasNotBlank(page);
  await saveScreenshot(page, evidenceDir, "step10_canvas_rendered.png");
  await visualCheck(page, "10_canvas", { fullPage: true });

  // ═══ STEP 11: Verify Canvas matches brief ═════════════════
  const canvasCheck = await verifyCanvasMatchesBrief(page, expectedResult);
  expect(canvasCheck.passed, `Canvas issues: ${canvasCheck.issues.join("; ")}`).toBe(true);

  // ═══ STEP 12: Go to Documents ═════════════════════════════
  await humanClick(page, '[data-testid="nav-documents"]', "Documents navigation");
  await humanCanSee(page, '[data-testid="documents-page"]', "Documents page");
  await saveScreenshot(page, evidenceDir, "step12_documents_page.png");

  // ═══ STEP 13: Generate + Download + VERIFY CONTENT ════════
  const a1 = await generateDownloadAndVerify(page, "A1", evidenceDir,
    ["floor plan", "bedroom", "north"]);
  expect(a1.passed, `A1 file issues: ${a1.issues.join("; ")}`).toBe(true);

  const a5 = await generateDownloadAndVerify(page, "A5", evidenceDir,
    ["description", "quantity", "total"]);
  expect(a5.passed, `A5 file issues: ${a5.issues.join("; ")}`).toBe(true);

  await saveScreenshot(page, evidenceDir, "step13_documents_complete.png");

  // ═══ DONE — full journey verified ════════════════════════
  console.log("✓ Human journey complete. Evidence:", evidenceDir);
});


// ═══════════════════════════════════════════════════════════
// SAD PATH TESTS (per Anti-Self-Deception Rule 8)
// ═══════════════════════════════════════════════════════════

test("SAD PATH: empty brief shows helpful error, not crash", async ({ page }) => {
  const user = generateTestUser("sadempty");
  await registerAndLogin(page, user);
  // ... navigate to brief ...
  await humanClick(page, '[data-testid="new-project-btn"]', "New Project");
  // ... (project setup) ...

  // Click send with EMPTY input
  const sendBtn = page.locator('[data-testid="brief-composer-send"]');
  // Send should be DISABLED when input is empty (good UX)
  const isDisabled = await sendBtn.isDisabled();
  if (!isDisabled) {
    // If not disabled, clicking should show an error, not crash
    await sendBtn.click();
    await expect(
      page.locator('[data-testid="error-message"], [role="alert"]'),
    ).toBeVisible({ timeout: 5000 });
  }
  // Either way: no crash, page still usable
  await expect(page.locator('[data-testid="brief-composer"]')).toBeVisible();
});


test("SAD PATH: navigating to canvas before brief shows empty state", async ({ page }) => {
  const user = generateTestUser("sadcanvas");
  await registerAndLogin(page, user);
  // ... create project but DON'T submit brief ...

  await humanClick(page, '[data-testid="nav-canvas"]', "Canvas navigation");
  // Canvas should show a helpful "no design yet" message, not a blank crash
  await expect(
    page.locator('[data-testid="canvas-empty-state"], [data-testid="canvas-page"]'),
  ).toBeVisible({ timeout: 10000 });
});
```

### 11.2 CI Configuration

```yaml
# .github/workflows/human-journey.yml

name: human-journey-acceptance

on:
  workflow_run:
    workflows: ["deploy"]
    types: [completed]
  workflow_dispatch:   # allow manual trigger

jobs:
  human-journey:
    if: ${{ github.event.workflow_run.conclusion == 'success' }}
    runs-on: ubuntu-latest
    env:
      SCAFFOLD_LIVE_E2E: "1"
      LIVE_API_URL: ${{ secrets.LIVE_API_URL }}
      PLAYWRIGHT_BASE_URL: ${{ secrets.PLAYWRIGHT_BASE_URL }}
    steps:
      - uses: actions/checkout@v4
      - name: Install Playwright
        run: |
          cd src/frontend
          npm install
          npx playwright install --with-deps chromium
      - name: Run human journey
        run: |
          cd src/frontend
          npx playwright test e2e/human-journey.spec.ts --reporter=html
      - name: Upload evidence + screenshots
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: human-journey-evidence
          path: |
            scratch/human-journey/
            src/frontend/playwright-report/
            src/frontend/test-results/
            src/frontend/e2e/__screenshots__/
```

---

## 12. Manual QA Checklist (for นายท่าน to click through)

This is for นายท่าน to use personally — print it, open the website, and tick each box.
No coding needed.

### 12.1 How to Use This Checklist

```
1. Open the deployed website in your browser (Chrome recommended)
2. Have this checklist beside you
3. Click through each step
4. Tick ✓ if it works, ✗ if it doesn't
5. For any ✗, write what you saw
6. A release is GO only if all "CRITICAL" items are ✓
```

### 12.2 The Checklist

```
═══════════════════════════════════════════════════════════════
SCAFFOLD MANUAL QA CHECKLIST
Date: ___________  Tester: ___________  Build: ___________
═══════════════════════════════════════════════════════════════

PART 1: SIGN UP / LOGIN
[ ] CRITICAL  Website opens (no error page)
[ ] CRITICAL  Sign-up form appears
[ ] CRITICAL  Can type email + password
[ ] CRITICAL  Sign-up button works (account created)
[ ] CRITICAL  After signup, I land on home/projects page
[ ]           Log out works
[ ]           Log back in works
Notes: _______________________________________________

PART 2: CREATE PROJECT
[ ] CRITICAL  "New Project" button is visible
[ ] CRITICAL  Clicking it opens a form
[ ] CRITICAL  Can type a project name
[ ] CRITICAL  Create button works (project appears)
[ ]           Project appears in my project list
Notes: _______________________________________________

PART 3: BRIEF (the chat)
[ ] CRITICAL  Brief page opens
[ ] CRITICAL  I can SEE the text input box clearly
[ ] CRITICAL  I can click into the box and type
[ ] CRITICAL  My typed text appears in the box
[ ] CRITICAL  Send button is visible
[ ] CRITICAL  Send button is clickable (not grayed out after typing)
[ ] CRITICAL  After send, my message appears in the chat
[ ] CRITICAL  AI responds within 30 seconds
[ ] CRITICAL  AI response mentions what I asked (3 bedrooms, north, etc.)
[ ]           AI response does NOT contradict me (no "south" if I said "north")
[ ]           Response is in readable text (no garbled characters)
Type this exact brief: "two-story house, 3 bedrooms, 2 bathrooms,
   facing north, 50 sq.wah, budget 2.5 million baht"
What did the AI say? _______________________________________
Notes: _______________________________________________

PART 4: CANVAS (the drawing)
[ ] CRITICAL  Canvas page opens when I click it
[ ] CRITICAL  A floor plan drawing APPEARS (not blank white)
[ ] CRITICAL  I can count the floors — there are 2
[ ] CRITICAL  I can see rooms in the drawing
[ ]           Rooms have labels (Bedroom, Bathroom, etc.)
[ ]           The drawing isn't cut off or overlapping
[ ]           I can zoom in/out
[ ]           I can pan/move the drawing
How many floors do you see? ______
How many rooms can you count? ______
Notes: _______________________________________________

PART 5: DOCUMENTS (the files)
[ ] CRITICAL  Documents page opens
[ ] CRITICAL  I can see a list of documents (A1, A5, etc.)
[ ] CRITICAL  "Generate" button works (status changes to ready)
[ ] CRITICAL  Generation finishes within 1 minute (not stuck spinning)
[ ] CRITICAL  "Download" button works (file downloads)
[ ] CRITICAL  Downloaded PDF opens (not corrupt)
[ ] CRITICAL  PDF content is readable (no garbled text)
[ ] CRITICAL  PDF content matches my brief (mentions bedrooms, north)
[ ]           Downloaded Excel (BOQ) opens
[ ]           Excel has numbers, not empty cells
[ ]           Excel total is a real number (not 0 or blank)
Open the A1 floor plan PDF. Does it show a floor plan? ______
Open the A5 BOQ Excel. Is there a total cost? ______
Notes: _______________________________________________

PART 6: THINGS THAT SHOULD GO WRONG GRACEFULLY
[ ]           If I send an empty brief, I get a helpful message (not crash)
[ ]           If I go to Canvas before briefing, I see "no design yet"
[ ]           If I refresh the page, my work is still there
[ ]           Slow internet: page shows loading, not freezes
Notes: _______________________________________________

PART 7: LOOK + FEEL
[ ]           Text is readable (not too small, not overlapping)
[ ]           Buttons look clickable
[ ]           Nothing is cut off at screen edges
[ ]           Works on my phone screen (if mobile expected)
[ ]           Colors/layout look professional
Notes: _______________________________________________

═══════════════════════════════════════════════════════════════
VERDICT:
[ ] GO     — all CRITICAL items ✓, ready to show customers
[ ] NO-GO  — at least one CRITICAL item ✗ (list below)

Failed CRITICAL items: _____________________________________
Tester signature: ___________  Date: ___________
═══════════════════════════════════════════════════════════════
```

### 12.3 When to Run the Manual Checklist

```
- Before every Beta release (full checklist)
- Before GA launch (full checklist + 2 different testers)
- After any major change to Brief / Canvas / Documents
- Whenever an automated test result feels suspicious

Manual QA is slow but catches what machines miss.
Run it at milestones, not every commit.
```

---

## 13. Acceptance Criteria

```
☐ src/frontend/e2e/helpers/strict_interactions.ts (humanClick, humanType, humanCanSee)
☐ src/frontend/e2e/helpers/semantic_checks.ts (verify result matches input)
☐ src/frontend/e2e/helpers/visual_regression.ts (visualCheck, verifyCanvasNotBlank)
☐ src/frontend/e2e/helpers/file_verification.ts (generate+download+verify content)
☐ src/frontend/e2e/human-journey.spec.ts (the master journey test)
☐ Sad path tests included (empty brief, premature canvas)
☐ Visual baselines created + reviewed by human
☐ CI workflow human-journey.yml configured
☐ Manual QA checklist (§12) printable + usable by non-engineer
☐ All assertions have plain-language failure messages (Rule 7)
☐ NO page.route() anywhere in human-journey tests (Rule 1)
☐ Every step has a screenshot (Rule 5)
☐ Tests pass on deployed Cloud Run
☐ นายท่าน can run §12 checklist personally and understand every step
☐ Post-test case packet exists at `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md`
☐ Post-test gate checks all 21 DoD v1.1 document codes or fails/blocks with explicit missing-code evidence
☐ Current A6/A7/C4/X3 acceptance cannot pass via skip/pass placeholders
☐ DB/data-contract readiness for section, roof, foundation, and site data is checked before accepting generated docs
☐ Audience ZIP packages are opened and verified separately from single-export downloads
☐ Review packet strict validator result is included in post-test evidence
```

## 14. Glossary

| Term | Meaning |
|---|---|
| **Human-journey test** | A test that mimics a real person clicking through (Level 4) |
| **humanClick** | Strict click: verify visible+enabled+not-covered first (§4.2) |
| **humanType** | Strict typing: verify text actually entered (§4.2) |
| **Semantic verification** | Checking result MATCHES input, not just "appeared" (§5) |
| **Visual regression** | Screenshot comparison to catch visual bugs (§6) |
| **Baseline** | The known-good screenshot to compare against |
| **Blank canvas check** | Verify the drawing rendered, not empty (§6.2) |
| **Sad path** | What happens when things go wrong (empty input, errors) (§9 Rule 8) |
| **Flaky test** | A test that passes sometimes — a liar, must be fixed (§9 Rule 9) |
| **False confidence** | A green test that doesn't actually prove anything (§1) |
| **Regression** | A bug that comes back after being fixed (§10.3 Habit 5) |
| **P1/P2/P3** | Bug severity: critical / major / minor (§10.5) |
| **Manual QA** | A human clicking through (Level 5) (§12) |
| **CRITICAL item** | Checklist item that blocks release if failed (§12.2) |

---

## 15. Post-Test Hardening Packet

The actionable post-test cases for this version live in:

`src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md`

That packet is the handoff target for implementation. It is intentionally
stricter than the base human-journey design:

1. It treats CI/CD green as a prerequisite, not acceptance.
2. It requires no-mock/no-fake live evidence for Brief -> Canvas -> Documents.
3. It blocks current requirements that only pass because a test skipped them.
4. It adds DoD v1.1 coverage for the 21-document set and the new A6/A7/C4/X3 docs.
5. It requires DB/data-contract proof before accepting geometry-heavy documents.
6. It requires post-test evidence that a human reviewer can inspect later.

If this file and the post-test packet conflict, use the stricter rule.

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.1 | 2026-05-22 | Artesia + นายท่าน | Added post-test hardening rules and linked Phase 23.5 post-test case packet |
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial human acceptance test design |

---

## End of Human Acceptance Test Design

```
This document answers นายท่าน's distrust of "green tests."

It does NOT abandon Playwright — it makes Playwright STRICT and HONEST:
   - humanClick proves a human could click (not just code)
   - semantic checks prove the result is correct (not just present)
   - visual diff lets human eyes verify (not just text)
   - file verification proves content is right (not just downloaded)
   - manual checklist lets นายท่าน verify personally

The goal is not zero bugs (impossible).
The goal is: no serious bug reaches a customer, and bugs are found fast.

A test should fail when a human would be unhappy.
A test should pass only when a human would be satisfied.

When in doubt, ask the Skeptic's Question (§9.2):
   "If this feature were broken, would this test catch it?"
```
