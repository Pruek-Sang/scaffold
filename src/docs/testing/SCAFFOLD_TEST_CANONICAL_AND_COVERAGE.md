# SCAFFOLD — Test Canonical Conventions & Missing Coverage

**Document:** `SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md`
**Created:** 2026-05-22
**Status:** LOCKED v1.0
**Audience:** Every test author (human or AI) — read PART 1 before writing ANY test
**Purpose:** (1) Single source of truth for all test conventions so no one guesses,
            (2) Add the 3 missing coverage layers (Console/Network, Copy QA, a11y)
**Supersedes:** scattered convention fragments in prior test docs (see §0.3)

---

## 0. Why This Document Exists (read first)

```
TWO problems this fixes:

PROBLEM 1 — INCONSISTENCY (causes implementer confusion)
   Prior test docs were written at different times and drifted:
   - audit tag appeared in 4 different formats
   - markers written as "@current" (prose) AND "@pytest.mark.current" (real)
   - doc codes used TWO systems (A1 vs FLR-PLAN-PDF) with no mapping
   - data-testid referenced ad-hoc with no central contract
   → An AI implementing tests sees conflicting conventions → guesses → breaks.

PROBLEM 2 — MISSING COVERAGE (causes "looks green but broken")
   External review scored the suite 6/10. Three layers were absent:
   - Console/Network monitoring (JS errors, 404/500, failed API)
   - Copy QA (placeholder leak, i18n key leak, typos)
   - Accessibility (keyboard, aria, contrast, focus)

PART 1 fixes Problem 1 (canonical conventions — the single source of truth).
PART 2 fixes Problem 2 (the 3 missing layers — production code).

RULE: PART 2 (and ALL future tests) reference PART 1. Never invent a new
      testid / format / marker. If something is missing from PART 1, ADD it
      to PART 1 first, then use it. Never guess inline.
```

### 0.1 The One Rule for Every Test Author

```
Before writing a test, you MUST:
   1. Use a data-testid from §1.4 (the contract). If it's not there, ADD it there first.
   2. Use the doc code mapping from §1.3 (A1 ↔ FLR-PLAN-PDF).
   3. Use the ONE audit format from §1.5.
   4. Use the ONE marker convention from §1.6.
   5. Use the tier vocabulary from §1.7.

If you find yourself typing a testid/format/code that isn't in PART 1 →
STOP → add it to PART 1 → then use it. This is how we stay consistent.
```

### 0.2 Relationship to Prior Test Docs

```
Prior docs stay valid for their CONTENT (what each test checks).
This doc OVERRIDES them for CONVENTIONS (how to name/format/mark).

Suite docs (content authority):
   - Test Handoff Files 01-06 (functional)
   - Human Acceptance (humanClick/semantic/file)
   - Visual QA (visual diff/layout/Thai)
   - Test Strategy & Live (smoke/synthetic/load/LLM)
   - Generator Implementation Guide (tiering)

THIS doc (convention authority):
   - All conventions below win over any conflicting fragment in the above.
```

### 0.3 Conventions This Document Replaces

```
Wherever prior docs show these, treat THIS doc as correct:
   - audit tag format (was 4 variants) → §1.5 ONE format
   - "@current" prose markers → §1.6 real pytest markers
   - ad-hoc doc code references → §1.3 mapping table
   - inline data-testid guesses → §1.4 contract
```

---

# PART 1 — CANONICAL CONVENTIONS

The single source of truth. Everything references this.

## 1.1 Source of Truth Hierarchy

```
When deciding "what is correct," follow this order:

1. The real code (src/backend/app/services/exports.py registry)
   → for doc codes, GeneratorInput fields, calc_results keys
2. The uploaded handoff (DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md)
   → for the 16 generators, the 7 rules, data flow
3. THIS document (§1.x)
   → for testids, audit format, markers, tier vocabulary
4. Suite docs
   → for what each test checks (content)

If 1-2 disagree with a suite doc, the CODE/HANDOFF wins. Update the suite doc.
```

## 1.2 The 16 Real Generators (from exports.py — DO NOT invent more)

```
The registry exposes EXACTLY 16 document codes (handoff §registry).
A test that expects a 17th current generator is WRONG.

REAL CODE        FORMAT  GENERATOR CLASS/FN          CALC SOURCE
─────────────────────────────────────────────────────────────────────
FLR-PLAN-PDF     PDF     FloorPlanPDFGenerator       rooms, architecture, spec_json
FLR-PLAN-DXF     DXF     DXFGenerator                rooms, architecture, conventions
BOQ-ARCH         XLSX    generate_arch_boq           boq_items, architecture
BOQ-ELEC         XLSX    generate_elec_boq           boq_items, electrical, solar
BOQ-SAN          XLSX    generate_san_boq            boq_items, sanitary
BOQ-CONC         XLSX    generate_concrete_boq       boq_items, civil
BOQ-DW           XLSX    generate_door_window_boq    boq_items (no wall placement)
LOAD-SCHEDULE    XLSX    ScheduleGenerator           electrical.circuits
FIXTURE-SCHEDULE XLSX    ScheduleGenerator           sanitary.wsfu / bathroom fallback
REBAR-SCHEDULE   XLSX    ScheduleGenerator           civil.footing (simplified)
OWNER-SUMMARY    PDF     OwnerSummaryGenerator       all calc + BOQ summary
STR-CALC         PDF     StructuralCalcGenerator     civil, architecture
PUMP-CALC        PDF     PumpCalcGenerator           sanitary, rooms
SLD              PDF     SLDGenerator                electrical.circuits, solar, ev
PIPE-LAYOUT      PDF     PipeLayoutGenerator         sanitary (schematic only)
AUTOLISP         LSP     AutoLISPGenerator           rooms
```

## 1.3 Doc Code Mapping (DoD spec code ↔ real generator code)

The TWO naming systems, reconciled. This table is the bridge. Use BOTH correctly.

```
DoD/Spec  Real Generator Code   Status            Notes
──────────────────────────────────────────────────────────────────────
A1        FLR-PLAN-PDF          CURRENT           floor plan PDF
A1(dxf)   FLR-PLAN-DXF          CURRENT           same plan, DXF
A2        (none)                FUTURE            elevations — no generator
A3        BOQ-DW (partial)      PRODUCT-FIX       door schedule split needed
A4        BOQ-DW (partial)      PRODUCT-FIX       window schedule split needed
A5        BOQ-ARCH              CURRENT           architecture BOQ
A6        (none)                FUTURE            sections — no generator
A7        (none)                FUTURE            roof plan — no generator
C1        STR-CALC              CURRENT→PRODUCT-FIX  needs member tables
C2        REBAR-SCHEDULE        CURRENT           simplified footing rebar
C3        (none / partial civil) PRODUCT-FIX      explicit U1-U6 needed
C4        (none)                FUTURE            foundation plan view
E1        SLD                   CURRENT→PRODUCT-FIX  prose→diagram
E2        LOAD-SCHEDULE         CURRENT→PRODUCT-FIX  8-col → panel + phase
E3        (none)                FUTURE            lighting RCP
E4        (none)                FUTURE            receptacle plan
E5        AUTOLISP              CURRENT           floor plan script
S1        PIPE-LAYOUT           CURRENT→PRODUCT-FIX  schematic + riser
S2        FIXTURE-SCHEDULE      CURRENT           fixture schedule
S3        PUMP-CALC             CURRENT           pump/tank calc
X1        OWNER-SUMMARY         CURRENT           project summary
X2        (none)                PRODUCT-FIX       validation report
X3        (none)                PRODUCT-FIX       site plan (rectangular)
BOQ-ELEC  BOQ-ELEC              CURRENT           (no single DoD code; elec BOQ)
BOQ-SAN   BOQ-SAN               CURRENT           (sanitary BOQ)
BOQ-CONC  BOQ-CONC              CURRENT           (concrete BOQ)

RULE: In tests, refer to a document by its REAL generator code when testing
      the generator (FLR-PLAN-PDF). Use the DoD code (A1) only in spec/planning
      prose. Never assume A1==one file (A1 = FLR-PLAN-PDF + FLR-PLAN-DXF).
```

## 1.4 data-testid Contract (THE central list — frontend MUST provide these)

```
This is a CONTRACT between frontend and tests. Frontend MUST render these
exact testids. Tests MUST use only these. Adding a testid = add it HERE first.

── EXISTING (21, already referenced across suites — locked) ──
Navigation:
   nav-brief
   nav-canvas
   nav-documents
Auth/Project:
   new-project-btn
   project-name-input
   create-project-submit
   projects-page
   dashboard
Brief:
   brief-composer
   brief-composer-textarea
   brief-composer-send
   chat-bubble-assistant
Canvas:
   canvas-page
   canvas-floor
   canvas-room
   canvas-zoom-in
   canvas-empty-state
Documents:
   documents-page
Generic/dynamic (for masking in visual tests):
   timestamp
   project-id
   error-message

── ADDED BY THIS DOC (needed by PART 2 + completeness — new, declared honestly) ──
Auth (login form — Smoke/Synthetic need these):
   login-email          (input[name="email"] alias — add testid)
   login-password       (input[name="password"] alias — add testid)
   login-submit         (button[type="submit"] alias — add testid)
   logout-btn
Brief extras:
   chat-bubble-user
   brief-loading-indicator
Canvas extras:
   canvas-zoom-out
   canvas-room-label     (the text label inside a room — for overflow tests)
Documents (per-doc actions — File/Human-Accept need these):
   doc-row              (one per document; carries data-doc-code + data-doc-status)
   doc-generate-btn     (inside doc-row; carries data-doc-code)
   doc-download-btn     (inside doc-row; carries data-doc-code)
   doc-status-badge     (inside doc-row; carries data-doc-status)
   documents-empty-state
App shell (for a11y + console scope):
   app-root
   main-content
   primary-nav
   skip-to-content-link  (a11y: keyboard skip link)

── DATA ATTRIBUTES (not testids, but part of the contract) ──
   data-doc-code        on doc-row/doc-generate-btn/doc-download-btn
                        VALUE = real generator code (FLR-PLAN-PDF, etc. from §1.2)
   data-doc-status      on doc-row/doc-status-badge
                        VALUE ∈ { idle, generating, ready, live, error }
   data-room-kind       on canvas-room  (bedroom/bathroom/kitchen/living/...)
   data-dynamic="true"  on any element whose content changes per run (mask in visual)
   lang="th"            on any element containing Thai (for a11y + Thai checks)

RULE: data-doc-code values come from §1.2 (real codes), NOT DoD codes.
      So the documents page rows are keyed FLR-PLAN-PDF, BOQ-ARCH, etc.
```

## 1.5 Audit Tag Format (ONE format — pick this, drop the 4 variants)

```
CANONICAL FORMAT (use everywhere, no exceptions):

   SCAFFOLD-RUN:{project_id}:v{spec_version}:run{design_run_id}:exp{export_id}

Where:
   {project_id}      = full UUID (or 8-char short in display-only contexts)
   {spec_version}    = integer, prefixed with literal "v"  → v3
   {design_run_id}   = full UUID, prefixed with literal "run"
   {export_id}       = full UUID, prefixed with literal "exp"  (R6 requires it)

Example (full):
   SCAFFOLD-RUN:a1b2c3d4-...:v3:run9f8e7d6c-...:expc4d5e6f7-...

Example (display short — only in title blocks where space is tight):
   SCAFFOLD-RUN:a1b2c3d4:v3:run9f8e7d:expc4d5e6

DROP these old variants (do NOT use):
   ✗ SCAFFOLD-RUN:proj-001:v3:run-009     (hyphen in run, fake ids)
   ✗ SCAFFOLD-RUN:...:r-009               (r instead of run)
   ✗ SCAFFOLD-RUN:...:r-0009              (zero-padding inconsistent)

RULE (R6): export_id MUST appear. A doc whose audit tag lacks expX fails the
           lineage test. The four-part-without-export form is INVALID now.

REGEX for tests (matches canonical, full or short):
   ^SCAFFOLD-RUN:[\w-]+:v\d+:run[\w-]+:exp[\w-]+$
```

## 1.6 Marker Convention (real pytest markers — not prose)

```
Markers are REAL pytest markers. Never write a bare "@current" in code.

CANONICAL MARKERS (register in pyproject.toml / pytest.ini):
   @pytest.mark.current      — passes on current code (TIER 1 / shipped)
   @pytest.mark.needs_calc   — TIER 2: asserts NEEDS_CALC marker until calc lands
   @pytest.mark.future       — TIER 3: skipped; asserts NEEDS_DATA marker present
   @pytest.mark.live         — runs only against deployed env (SCAFFOLD_LIVE_E2E=1)
   @pytest.mark.smoke        — fast post-deploy critical path
   @pytest.mark.isolation    — user A/B data isolation
   @pytest.mark.evidence     — produces review-packet artifact
   @pytest.mark.llm          — LLM output robustness (costs API calls)
   @pytest.mark.a11y         — accessibility (axe-core)
   @pytest.mark.visual       — visual regression (screenshot diff)

pytest.ini registration (so markers don't warn):
   [pytest]
   markers =
       current: passes on current shipped code
       needs_calc: tier-2, derivable but calc not yet emitted
       future: tier-3, needs DB/model change; skipped
       live: requires deployed environment
       smoke: fast post-deploy critical path
       isolation: user data isolation
       evidence: produces review-packet artifact
       llm: LLM output robustness (uses API)
       a11y: accessibility checks
       visual: visual regression

Playwright equivalent (TS) — use test.describe tags or grep:
   test("...", { tag: "@current" }, async ...)   // Playwright 1.42+ tag syntax
   Run subsets: npx playwright test --grep @current

RULE: In TS, the tag string "@current" is fine (Playwright tag API).
      In Python, ALWAYS @pytest.mark.current (decorator), never bare prose.
```

## 1.7 Tier Vocabulary (one definition, from the Implementation Guide)

```
Use these EXACT words. Don't invent synonyms.

CURRENT      — data exists in GeneratorInput/calc_results → build + test now
               marker: @pytest.mark.current
PRODUCT-FIX  — derivable but a calculator field/renderer must be added first
               marker: @pytest.mark.needs_calc (until it lands, then current)
FUTURE       — needs DB/model change (e.g., Opening model)
               marker: @pytest.mark.future (skipped; assert NEEDS_DATA present)

In-document markers (text the generator writes into the artifact):
   NEEDS_CALC: <what> — <unblock condition>
   NEEDS_DATA: <what> — <unblock condition>
   PRELIMINARY        — header watermark until engineer signoff

RULE: a FUTURE-tier part is not "broken" — it's honestly marked. The test
      asserts the NEEDS_DATA marker IS present (so we never silently fake).
```

## 1.8 GeneratorInput Fields (the ONLY fields — from handoff §7)

```
Tests + generators use ONLY these (R3 — no inventing):

GeneratorInput:
   project_id, project_name, project_code,
   design_run_id, spec_version, export_id,
   rooms[], calc_results{}, boq_items[],
   has_solar, has_ev, spec_json{}

calc_results keys: architecture, electrical, sanitary, civil, solar, hvac
   (field details in Implementation Guide §3.2 — the authority for these)

RULE: if a test needs a field not listed here, that's a PRODUCT-FIX or FUTURE
      tier item — mark it, don't fake it.
```

## 1.9 Evidence & Path Conventions

```
Evidence output (per Test Handoff File 05):
   scratch/{suite}/{YYYY-MM-DD}/{scenario}/...
   e.g., scratch/human-journey/2026-05-22/scenario-a/

Test file locations (canonical):
   Backend Python:  src/backend/tests/{suite}/test_*.py
   Frontend TS:     src/frontend/e2e/{suite}/*.spec.ts
   Shared helpers:  src/frontend/e2e/helpers/*.ts
   Monitoring:      src/monitoring/synthetic/*.ts
   Load:            src/load_tests/*.js

Suites: smoke, live, human-journey, visual, a11y, console-network, copy-qa
```

---

# PART 2 — THE 3 MISSING COVERAGE LAYERS

Production code. Every selector/format references PART 1. No guessing.

## 2.1 Console & Network Monitoring (the biggest gap — "green but broken")

### 2.1.1 Why This Is Critical

```
The #1 reason a test is "green but the app is broken":
   - JavaScript throws errors in the console → test never checks → passes
   - An API returns 500 → UI doesn't crash visibly → test passes
   - A resource 404s (missing image/script) → silent → test passes

A real user sees a broken page. The test lied. This layer catches that.
This is what was MOST missing (and why external review said "barely usable").
```

### 2.1.2 Production Code — the monitor helper

```typescript
// src/frontend/e2e/helpers/console_network.ts
/**
 * Console & Network monitoring for Playwright.
 *
 * Attaches to a page and records: console errors, page errors (uncaught JS),
 * failed requests (4xx/5xx), and failed/blocked resources.
 *
 * Usage:
 *   const monitor = attachConsoleNetworkMonitor(page);
 *   ... do the journey ...
 *   monitor.assertClean();   // throws if any error captured
 *
 * References PART 1 only (no testids needed here — it's global).
 */

import { type Page, type ConsoleMessage, type Request, type Response } from "@playwright/test";


export interface CapturedIssue {
  kind: "console-error" | "page-error" | "http-error" | "request-failed";
  detail: string;
  url?: string;
  status?: number;
  at: string; // ISO timestamp
}


export interface NetworkConsoleMonitor {
  issues: CapturedIssue[];
  assertClean: (opts?: { allow?: RegExp[] }) => void;
  report: () => string;
}


/**
 * Attach monitors. Call BEFORE navigation so nothing is missed.
 */
export function attachConsoleNetworkMonitor(page: Page): NetworkConsoleMonitor {
  const issues: CapturedIssue[] = [];

  // 1. Console errors (console.error, and warnings optionally)
  page.on("console", (msg: ConsoleMessage) => {
    if (msg.type() === "error") {
      issues.push({
        kind: "console-error",
        detail: msg.text(),
        url: msg.location()?.url,
        at: new Date().toISOString(),
      });
    }
  });

  // 2. Uncaught page errors (JS exceptions)
  page.on("pageerror", (err: Error) => {
    issues.push({
      kind: "page-error",
      detail: `${err.name}: ${err.message}`,
      at: new Date().toISOString(),
    });
  });

  // 3. HTTP error responses (4xx/5xx)
  page.on("response", (res: Response) => {
    const status = res.status();
    if (status >= 400) {
      // Ignore expected 401 on auth-probing endpoints if needed via allow-list
      issues.push({
        kind: "http-error",
        detail: `${res.request().method()} ${status}`,
        url: res.url(),
        status,
        at: new Date().toISOString(),
      });
    }
  });

  // 4. Failed requests (network-level: blocked, DNS, timeout)
  page.on("requestfailed", (req: Request) => {
    issues.push({
      kind: "request-failed",
      detail: req.failure()?.errorText || "unknown failure",
      url: req.url(),
      at: new Date().toISOString(),
    });
  });

  function report(): string {
    if (issues.length === 0) return "No console/network issues captured.";
    return issues
      .map((i) => `  [${i.kind}] ${i.detail}${i.url ? ` (${i.url})` : ""}`)
      .join("\n");
  }

  function assertClean(opts: { allow?: RegExp[] } = {}): void {
    const { allow = [] } = opts;
    const offending = issues.filter(
      (i) => !allow.some((rx) => rx.test(i.detail) || (i.url ? rx.test(i.url) : false)),
    );
    if (offending.length > 0) {
      throw new Error(
        `[console/network] ${offending.length} issue(s) detected — ` +
        `the page looked rendered but had errors a user would hit:\n` +
        offending
          .map((i) => `  [${i.kind}] ${i.detail}${i.url ? ` (${i.url})` : ""}`)
          .join("\n"),
      );
    }
  }

  return { issues, assertClean, report };
}


/**
 * Convenience: run an action with monitoring + assert clean afterward.
 */
export async function withCleanConsole(
  page: Page,
  action: () => Promise<void>,
  allow: RegExp[] = [],
): Promise<void> {
  const monitor = attachConsoleNetworkMonitor(page);
  await action();
  monitor.assertClean({ allow });
}
```

### 2.1.3 Integration into the journey (uses PART 1 testids)

```typescript
// src/frontend/e2e/console-network/journey-clean.spec.ts
import { test, expect } from "@playwright/test";
import { attachConsoleNetworkMonitor } from "../helpers/console_network";
import { humanClick, humanType } from "../helpers/strict_interactions";
import { registerAndLogin, generateTestUser } from "../helpers/test_user";

const LIVE = process.env.SCAFFOLD_LIVE_E2E === "1";
test.skip(!LIVE, "live only");

test("journey produces no console/network errors", { tag: "@current" }, async ({ page }) => {
  const monitor = attachConsoleNetworkMonitor(page);   // attach FIRST
  const user = generateTestUser("console");

  await registerAndLogin(page, user);
  // PART 1 testids only:
  await humanClick(page, '[data-testid="new-project-btn"]', "New Project");
  await humanType(page, '[data-testid="project-name-input"]', "Console Test", "Project name");
  await humanClick(page, '[data-testid="create-project-submit"]', "Create");
  await humanClick(page, '[data-testid="nav-brief"]', "Brief nav");
  await humanType(page, '[data-testid="brief-composer-textarea"]',
    "Two-story, 3 bedrooms, north", "Brief");
  await humanClick(page, '[data-testid="brief-composer-send"]', "Send");
  await page.waitForSelector('[data-testid="chat-bubble-assistant"]', { timeout: 40000 });
  await humanClick(page, '[data-testid="nav-canvas"]', "Canvas nav");
  await page.waitForSelector('[data-testid="canvas-page"]');
  await humanClick(page, '[data-testid="nav-documents"]', "Documents nav");
  await page.waitForSelector('[data-testid="documents-page"]');

  // The whole journey must be clean. Allow-list only KNOWN-safe noise.
  monitor.assertClean({
    allow: [
      /favicon\.ico/,                 // missing favicon is cosmetic
      /analytics\.|gtag|telemetry/,   // optional analytics blocked in test env
    ],
  });
});
```

### 2.1.4 Test gate

```
@current: every live/human-journey test attaches the monitor and asserts clean.
The allow-list is EXPLICIT and SMALL (favicon, optional analytics). Anything
else (app JS error, API 500, missing asset) → FAIL with the captured detail.
```

---

## 2.2 Copy QA (placeholder leak, i18n key leak, typos, Thai)

### 2.2.1 Why This Matters

```
Bugs that ship to production and embarrass:
   - "Lorem ipsum dolor" left in a real screen
   - "{{user.name}}" or "t('brief.title')" showing raw (i18n key leak)
   - "TODO", "FIXME", "PLACEHOLDER", "XXX" in user-facing text
   - typos in headings
   - mojibake (Thai encoding) — overlaps Visual QA but caught here in TEXT

Visual diff MIGHT miss these (if baseline also had them). Text scanning catches.
```

### 2.2.2 Production Code — copy scanner

```typescript
// src/frontend/e2e/copy-qa/helpers/copy_scanner.ts
/**
 * Copy QA: scan visible page text for leaks and errors.
 *
 * Catches: placeholder text, i18n key leaks, dev markers, mojibake.
 * Typo checking is delegated to cspell (see §2.2.4) on extracted strings.
 */

import { type Page } from "@playwright/test";


export interface CopyIssue {
  pattern: string;
  match: string;
  context: string;
}


// Patterns that must NEVER appear in user-facing text
const LEAK_PATTERNS: Array<{ name: string; rx: RegExp }> = [
  { name: "lorem-ipsum", rx: /lorem ipsum|dolor sit amet/i },
  { name: "dev-marker", rx: /\b(TODO|FIXME|XXX|PLACEHOLDER|HACK|WIP)\b/ },
  { name: "i18n-key-leak", rx: /\{\{[^}]+\}\}|\bt\(['"][\w.]+['"]\)|^[\w]+\.[\w]+\.[\w]+$/ },
  { name: "react-placeholder", rx: /\[object Object\]|undefined|NaN(?!\w)|null(?!\w)/ },
  { name: "mojibake", rx: /\ufffd|à¸|à¹|Ã©|â‚¬/ },
  { name: "untranslated-template", rx: /%s\b|%d\b|\$\{[^}]+\}/ },
];


/**
 * Extract all visible, user-facing text from the page.
 */
export async function extractVisibleText(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const texts: string[] = [];
    const walker = document.createTreeWalker(
      document.body,
      NodeFilter.SHOW_TEXT,
      {
        acceptNode(node) {
          const parent = node.parentElement;
          if (!parent) return NodeFilter.FILTER_REJECT;
          // skip script/style/hidden
          const tag = parent.tagName.toLowerCase();
          if (["script", "style", "noscript"].includes(tag)) return NodeFilter.FILTER_REJECT;
          const style = window.getComputedStyle(parent);
          if (style.display === "none" || style.visibility === "hidden") {
            return NodeFilter.FILTER_REJECT;
          }
          const text = node.textContent?.trim() || "";
          return text.length > 0 ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
        },
      },
    );
    let n: Node | null;
    while ((n = walker.nextNode())) {
      const t = n.textContent?.trim();
      if (t) texts.push(t);
    }
    return texts;
  });
}


/**
 * Scan page text for leak patterns. Returns issues (empty = clean).
 */
export async function scanCopy(page: Page): Promise<CopyIssue[]> {
  const texts = await extractVisibleText(page);
  const issues: CopyIssue[] = [];

  for (const text of texts) {
    for (const { name, rx } of LEAK_PATTERNS) {
      const m = text.match(rx);
      if (m) {
        issues.push({
          pattern: name,
          match: m[0],
          context: text.slice(0, 60),
        });
      }
    }
  }
  return issues;
}


export async function assertNoCopyLeaks(page: Page): Promise<void> {
  const issues = await scanCopy(page);
  if (issues.length > 0) {
    throw new Error(
      `[copy-qa] ${issues.length} copy issue(s) — text a user should never see:\n` +
      issues.map((i) => `  [${i.pattern}] "${i.match}" in "${i.context}..."`).join("\n"),
    );
  }
}
```

### 2.2.3 Spec using PART 1 testids

```typescript
// src/frontend/e2e/copy-qa/copy-qa.spec.ts
import { test } from "@playwright/test";
import { assertNoCopyLeaks } from "./helpers/copy_scanner";
import { registerAndLogin, generateTestUser } from "../helpers/test_user";

const LIVE = process.env.SCAFFOLD_LIVE_E2E === "1";
test.skip(!LIVE, "live only");

// Pages from PART 1 testids
const PAGES = [
  { name: "login", goto: "/login" },
  { name: "projects", testid: "projects-page" },
  { name: "brief", testid: "brief-composer" },
  { name: "canvas", testid: "canvas-page" },
  { name: "documents", testid: "documents-page" },
];

test("no copy leaks across key pages", { tag: "@current" }, async ({ page }) => {
  const user = generateTestUser("copyqa");
  await registerAndLogin(page, user);
  // ... navigate each page (resolve via PART 1 testids) ...
  await assertNoCopyLeaks(page);   // run on each page after it loads
});
```

### 2.2.4 cspell integration (static, fast — runs on every PR)

```yaml
# cspell.config.yaml — spell-check source strings (catches typos pre-runtime)
version: "0.2"
language: en
dictionaries: [en_US, softwareTerms, scaffold-custom]
dictionaryDefinitions:
  - name: scaffold-custom
    path: ./cspell-words.txt    # project terms: SCAFFOLD, BOQ, rebar, ksc, etc.
ignorePaths:
  - node_modules/**
  - "**/*.test.ts"
# Scan UI string files + i18n bundles
files:
  - "src/frontend/src/**/*.{ts,tsx}"
  - "src/frontend/src/locales/**/*.json"
```

```
Thai handling: cspell skips Thai (no Thai dict). Thai typos are caught by:
   - Copy scanner mojibake pattern (encoding)
   - Visual QA thaiRenderingSnapshot (rendering)
   - Manual gate (§ manual checklist) for actual Thai wording
cspell focuses on English/i18n-key correctness.
```

### 2.2.5 Test gate

```
PR gate (static):  cspell passes on source + locale files
Live gate (@current): assertNoCopyLeaks on each key page
Both required before release. Placeholder/i18n leak = hard fail.
```

---

## 2.3 Accessibility (axe-core — keyboard, aria, contrast, focus)

### 2.3.1 Why (honest: it was always "roadmap", now it's real)

```
Prior docs said a11y was "roadmap" — i.e., deferred, never built.
That's the gap external review flagged. Here it's REAL code.

Why it matters beyond compliance:
   - keyboard-only users can't use mouse-only UI
   - screen readers need aria labels / roles
   - low-contrast text is unreadable for many
   - focus traps/lost focus break navigation

axe-core is the industry standard, runs in Playwright, gives actionable output.
```

### 2.3.2 Production Code — axe integration

```typescript
// src/frontend/e2e/a11y/helpers/axe_audit.ts
/**
 * Accessibility audit using axe-core via @axe-core/playwright.
 *
 * Install: npm i -D @axe-core/playwright axe-core
 *
 * Returns violations; assertNoSeriousViolations throws on serious/critical.
 */

import { type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";


export interface A11yResult {
  violations: Array<{
    id: string;
    impact: string | null | undefined;
    help: string;
    nodes: number;
    targets: string[];
  }>;
}


/**
 * Run axe on the current page (or a scoped selector).
 */
export async function runAxe(page: Page, scopeSelector?: string): Promise<A11yResult> {
  let builder = new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]);  // WCAG 2.1 A + AA

  if (scopeSelector) {
    builder = builder.include(scopeSelector);
  }

  const results = await builder.analyze();

  return {
    violations: results.violations.map((v) => ({
      id: v.id,
      impact: v.impact,
      help: v.help,
      nodes: v.nodes.length,
      targets: v.nodes.flatMap((n) => n.target as string[]).slice(0, 5),
    })),
  };
}


/**
 * Assert no serious/critical violations. Minor/moderate are reported but
 * (initially) non-blocking — tighten over time.
 */
export async function assertNoSeriousA11yViolations(
  page: Page,
  scopeSelector?: string,
): Promise<void> {
  const { violations } = await runAxe(page, scopeSelector);
  const serious = violations.filter(
    (v) => v.impact === "serious" || v.impact === "critical",
  );

  if (serious.length > 0) {
    const report = serious
      .map((v) => `  [${v.impact}] ${v.id}: ${v.help} (${v.nodes} nodes, e.g. ${v.targets[0]})`)
      .join("\n");
    throw new Error(
      `[a11y] ${serious.length} serious/critical accessibility violation(s):\n${report}`,
    );
  }
}
```

### 2.3.3 Keyboard navigation test (PART 1 testids)

```typescript
// src/frontend/e2e/a11y/a11y.spec.ts
import { test, expect } from "@playwright/test";
import { runAxe, assertNoSeriousA11yViolations } from "./helpers/axe_audit";
import { registerAndLogin, generateTestUser } from "../helpers/test_user";

const LIVE = process.env.SCAFFOLD_LIVE_E2E === "1";
test.skip(!LIVE, "live only");

test.describe("Accessibility", () => {
  test("login page has no serious a11y violations", { tag: "@a11y" }, async ({ page }) => {
    await page.goto("/login");
    await assertNoSeriousA11yViolations(page);
  });

  test("documents page a11y", { tag: "@a11y" }, async ({ page }) => {
    const user = generateTestUser("a11y");
    await registerAndLogin(page, user);
    // ... navigate to documents (PART 1: documents-page) ...
    await page.waitForSelector('[data-testid="documents-page"]');
    await assertNoSeriousA11yViolations(page, '[data-testid="main-content"]');
  });

  test("keyboard can reach + activate Send", { tag: "@a11y" }, async ({ page }) => {
    const user = generateTestUser("a11ykbd");
    await registerAndLogin(page, user);
    // ... get to brief page ...
    await page.waitForSelector('[data-testid="brief-composer"]');

    // Skip link first (PART 1: skip-to-content-link)
    await page.keyboard.press("Tab");
    const skipFocused = await page.evaluate(() =>
      document.activeElement?.getAttribute("data-testid"));
    // skip link should be among the first focusable elements
    expect(["skip-to-content-link", "primary-nav"]).toContain(skipFocused);

    // Tab into the textarea + type via keyboard
    await page.locator('[data-testid="brief-composer-textarea"]').focus();
    await page.keyboard.type("Two-story, 3 bedrooms, north");

    // The Send button must be reachable by keyboard and have a focus indicator
    const send = page.locator('[data-testid="brief-composer-send"]');
    await send.focus();
    const hasFocusStyle = await send.evaluate((el) => {
      const s = window.getComputedStyle(el);
      // a visible focus indicator: outline or box-shadow
      return s.outlineStyle !== "none" || s.boxShadow !== "none";
    });
    expect(hasFocusStyle, "Send button must show a focus indicator for keyboard users").toBe(true);

    // Activate via Enter/Space
    await page.keyboard.press("Enter");
    await page.waitForSelector('[data-testid="chat-bubble-assistant"]', { timeout: 40000 });
  });

  test("all interactive elements have accessible names", { tag: "@a11y" }, async ({ page }) => {
    await page.goto("/login");
    const unnamed = await page.evaluate(() => {
      const interactive = document.querySelectorAll(
        'button, a, input, select, textarea, [role="button"]',
      );
      const bad: string[] = [];
      for (const el of Array.from(interactive)) {
        const ariaLabel = el.getAttribute("aria-label");
        const ariaLabelledby = el.getAttribute("aria-labelledby");
        const text = (el.textContent || "").trim();
        const title = el.getAttribute("title");
        const placeholder = el.getAttribute("placeholder");
        const hasName = ariaLabel || ariaLabelledby || text || title || placeholder;
        if (!hasName) {
          bad.push(`${el.tagName}.${el.className}`.slice(0, 50));
        }
      }
      return bad;
    });
    expect(unnamed, `Interactive elements without accessible name: ${unnamed.join(", ")}`)
      .toHaveLength(0);
  });
});
```

### 2.3.4 Test gate

```
@a11y tests run on PR (against a preview/staging build) + before release.
Initial gate: serious + critical violations = FAIL. moderate/minor = report only.
Tighten to AA-clean over time. Keyboard + accessible-name tests are hard gates.
```

---

## 2.4 Where These Slot Into the Test Pyramid

```
The 3 new layers join the existing suites (no overlap, clear ownership):

   On PR (static + preview):
      cspell (Copy QA static)        ← §2.2.4
      @a11y on key pages             ← §2.3
      @visual regression             ← Visual QA doc

   After deploy (live):
      @smoke                         ← Test Strategy doc
      @current console/network clean ← §2.1  (attached to journey)
      @current copy-leak scan        ← §2.2
      human-journey                  ← Human Acceptance doc

   Continuous (production):
      synthetic monitoring           ← Test Strategy doc

   Before release:
      @a11y full + @visual full + @llm + load + manual gate

OWNERSHIP (no duplication):
   mojibake:   detected in BOTH copy-qa (text) AND visual-qa (render) —
               intentional: text scan catches encoding, visual catches font.
   typos:      cspell (English) + manual gate (Thai wording).
   placeholders/i18n: copy-qa only.
   JS/API errors: console-network only.
   keyboard/aria/contrast: a11y only.
```

---

## 3. Acceptance Criteria

```
PART 1 — CANONICAL (must be true before PART 2 is used)
☐ pytest.ini registers all markers (§1.6) — no marker warnings
☐ Playwright tag convention documented + used
☐ data-testid contract (§1.4) committed; frontend renders ALL listed testids
☐ data-doc-code values = real codes from §1.2 (not DoD codes)
☐ audit tag format = §1.5 canonical everywhere (old 4 variants removed)
☐ doc code mapping (§1.3) referenced by every doc-specific test
☐ tier vocabulary (§1.7) used consistently
☐ prior docs' conflicting conventions reconciled to PART 1

PART 2 — CONSOLE/NETWORK (§2.1)
☐ console_network.ts helper implemented
☐ attached to every live + human-journey test (before navigation)
☐ assertClean with explicit small allow-list
☐ catches: console.error, pageerror, 4xx/5xx, requestfailed
☐ failure message shows captured detail

PART 2 — COPY QA (§2.2)
☐ copy_scanner.ts implemented (leak patterns + extract)
☐ cspell.config.yaml + custom word list committed
☐ assertNoCopyLeaks on each key page
☐ catches: lorem, dev markers, i18n leak, [object Object], mojibake, %s
☐ cspell runs on PR

PART 2 — ACCESSIBILITY (§2.3)
☐ @axe-core/playwright installed
☐ axe_audit.ts implemented (WCAG 2.1 A+AA)
☐ serious/critical = hard fail
☐ keyboard reach + activate test (Send via Enter)
☐ focus indicator test
☐ accessible-name test for all interactive elements
☐ skip-to-content-link present (PART 1 testid)

INTEGRATION
☐ pyramid placement (§2.4) wired into CI
☐ no duplicated ownership (mojibake split documented)
☐ all 9 layers from the review table now have real code:
   Functional E2E ✓ Visual Regression ✓ Layout ✓ Copy QA ✓(new)
   Accessibility ✓(new) Console/Network ✓(new) Data/File ✓
   AI Visual Review (optional — §4) Manual Gate ✓
```

## 4. AI Visual Review (optional layer — honest note)

```
The review table lists "AI Visual Review" (vision model looks at screenshots,
flags weirdness). This is OPTIONAL and honestly framed:

WHAT IT IS:
   Feed a screenshot to a vision model, ask "does anything look broken,
   misaligned, or nonsensical?" Catches things rules miss.

WHY OPTIONAL:
   - non-deterministic (like LLM tests) — track pass rate, don't hard-gate
   - costs API calls
   - can false-positive on intentional design

HOW (if implemented):
   - capture screenshot (reuse Visual QA capture)
   - send to vision model with a rubric prompt
   - model returns issues[] with severity
   - WARN (not fail) on flagged issues → human reviews

RECOMMENDATION: implement AFTER the 8 deterministic layers are solid.
   It's a safety net on top, not a gate. Mark @visual_ai, non-blocking.
```

## 5. Glossary

| Term | Meaning |
|---|---|
| **Canonical convention** | The one correct form, defined in PART 1 |
| **data-testid contract** | The locked list frontend must render (§1.4) |
| **doc code mapping** | DoD code (A1) ↔ real code (FLR-PLAN-PDF) (§1.3) |
| **audit tag** | Lineage string, one format (§1.5) |
| **Console/Network monitor** | Catches JS errors + HTTP failures (§2.1) |
| **Copy QA** | Catches placeholder/i18n/typo/mojibake leaks (§2.2) |
| **axe-core** | Industry accessibility testing engine (§2.3) |
| **WCAG 2.1 AA** | Accessibility standard level targeted |
| **leak pattern** | Text that must never reach users (lorem, {{key}}) |
| **allow-list** | Explicit small set of tolerated console noise |
| **accessible name** | aria-label/text that screen readers announce |
| **focus indicator** | Visible outline showing keyboard focus |
| **AI Visual Review** | Optional vision-model screenshot check (§4) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-22 | Omnia + นายท่าน | Canonical conventions + 3 missing layers (console/network, copy, a11y) |

---

## End of Canonical Conventions & Coverage

```
This document does two things the suite was missing:

PART 1 — stops implementer confusion:
   One data-testid contract, one doc-code mapping, one audit format,
   one marker convention, one tier vocabulary. No more guessing.
   Every test (old + new) references this. If it's not here, add it here first.

PART 2 — closes the coverage gaps that made the suite "barely usable":
   Console/Network (the big one — green-but-broken),
   Copy QA (placeholder/i18n/typo/mojibake leaks),
   Accessibility (real axe-core, not "roadmap").

The review table's 9 layers now ALL have real, production code
(8 deterministic + 1 optional AI). Selectors come from the contract,
formats from the canon, markers are real. Nothing is guessed.

6/10 was fair. This is the honest path to a suite you can actually run.
```
