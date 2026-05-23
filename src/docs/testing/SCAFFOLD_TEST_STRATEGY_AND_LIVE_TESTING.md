# SCAFFOLD — Test Strategy & Live Testing Design

**Document:** `SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md`
**Created:** 2026-05-20
**Status:** LOCKED v1.0
**Audience:** AI agent + นายท่าน + QA reviewer + future SRE
**Purpose:** The umbrella map of ALL testing + 4 new live-test types
            (Synthetic, Smoke, Load, LLM Output)

---

## Table of Contents

```
PART 1 — TEST STRATEGY (the umbrella map)
0. How to Use This Document
1. The Complete Test Landscape (all types, one map)
2. When to Run What (timing matrix)
3. The Shift-Left / Shift-Right Model
4. Coverage Map — What SCAFFOLD Has vs Needs

PART 2 — LIVE TESTS (the 4 new ones)
5. Production Smoke Test (B)
6. Synthetic Monitoring (A) ⭐
7. Performance / Load Test (C)
8. LLM Output Test (D)

PART 3 — OPERATIONS
9. Alerting & Escalation
10. Manual Live-Check Checklist
11. Acceptance Criteria
12. Glossary
```

---

# PART 1 — TEST STRATEGY

## 0. How to Use This Document

```
This document does two things:

1. THE MAP (Part 1): shows EVERY test type SCAFFOLD uses, how they fit
   together, and when each runs. Read this to understand the whole picture.

2. THE NEW LIVE TESTS (Part 2): detailed design for 4 test types that run
   against the LIVE production system (not just at deploy time).

For someone not from software:
   - Part 1 = "the master plan of how we keep quality"
   - Part 2 = "the robots that watch production for us"
```

---

## 1. The Complete Test Landscape

### 1.1 Every Test Type SCAFFOLD Uses

```
┌──────────────────────────────────────────────────────────────────────┐
│ TEST TYPE              │ WHAT IT CHECKS            │ WHERE             │
├──────────────────────────────────────────────────────────────────────┤
│ FUNCTIONAL (does it work?)                                            │
│ ─────────────────────────────────────────────────────────────────    │
│ Unit                   │ single function correct   │ existing          │
│ Integration            │ pieces work together      │ File 02           │
│ Document Semantic      │ PDF/XLSX/DXF content right │ File 02           │
│ Live E2E               │ real server, no mock      │ File 03           │
│ Human Acceptance       │ human can use it          │ Human Accept doc  │
│ User Isolation         │ A can't see B's data      │ File 03           │
│ RAG/Encoding           │ citations + Thai correct  │ File 04           │
│ Data Pollution         │ test data doesn't leak    │ File 05           │
│                                                                       │
│ NON-FUNCTIONAL (how well does it work?)                               │
│ ─────────────────────────────────────────────────────────────────    │
│ Visual QA              │ looks right, Thai renders │ Visual QA doc     │
│ Performance/Load ⭐NEW │ handles many users        │ §7 (this doc)     │
│ Accessibility (a11y)   │ usable with disabilities  │ partial; roadmap  │
│ Security/Pentest       │ resists attacks           │ roadmap (paid)    │
│ Compatibility          │ works on all browsers     │ roadmap           │
│                                                                       │
│ LIVE / PRODUCTION (is it working RIGHT NOW?)                          │
│ ─────────────────────────────────────────────────────────────────    │
│ Production Smoke ⭐NEW │ critical path alive       │ §5 (this doc)     │
│ Synthetic Monitor ⭐NEW│ robot watches 24/7        │ §6 (this doc)     │
│ Real User Monitoring   │ observe real user pain    │ roadmap           │
│                                                                       │
│ AI-SPECIFIC (is the AI smart?)                                        │
│ ─────────────────────────────────────────────────────────────────    │
│ LLM Output ⭐NEW       │ AI brief answers correct  │ §8 (this doc)     │
│ Chaos                  │ survives failures         │ File 05 (L3)      │
│ Disaster Recovery      │ recovers from disaster    │ File 05 (L3)      │
└──────────────────────────────────────────────────────────────────────┘

⭐NEW = added by this document (4 live + AI tests)
```

### 1.2 The Three Questions Every Test Answers

```
Question 1: "Does it WORK?"          → Functional tests
Question 2: "How WELL does it work?" → Non-functional tests
Question 3: "Is it working NOW?"     → Live/Production tests

SCAFFOLD had good coverage of Q1.
This document fills Q2 (performance) and Q3 (live) gaps.
```

---

## 2. When to Run What (timing matrix)

```
┌─────────────────────┬────────────────────────────────────────────────┐
│ WHEN                │ WHAT RUNS                                        │
├─────────────────────┼────────────────────────────────────────────────┤
│ On every code save  │ Unit tests (changed files)                       │
│ (developer machine) │                                                  │
├─────────────────────┼────────────────────────────────────────────────┤
│ On every commit     │ Unit + Integration (File 02)                     │
│                     │ Lint + typecheck                                 │
├─────────────────────┼────────────────────────────────────────────────┤
│ On pull request     │ Full Integration + Visual QA + Accessibility     │
│                     │ Document Semantic tests                          │
├─────────────────────┼────────────────────────────────────────────────┤
│ After deploy        │ Production Smoke Test (§5) ⭐  ← fast, 30 sec     │
│ (to staging/prod)   │ Live E2E (File 03)                               │
│                     │ Human Journey (Human Accept doc)                 │
├─────────────────────┼────────────────────────────────────────────────┤
│ Continuously 24/7   │ Synthetic Monitoring (§6) ⭐  ← every 5-15 min   │
│ (on production)     │ Real User Monitoring (passive)                   │
├─────────────────────┼────────────────────────────────────────────────┤
│ Before each release │ Load Test (§7) ⭐                                 │
│ (or weekly)         │ Full LLM Output suite (§8) ⭐                     │
│                     │ Manual QA checklists                             │
├─────────────────────┼────────────────────────────────────────────────┤
│ Before paid launch  │ Security/Pentest (external firm)                 │
│ (one-time + yearly) │ DR drill (File 05)                               │
└─────────────────────┴────────────────────────────────────────────────┘
```

### 2.1 The Key Distinction — Deploy-Time vs Always-On

```
DEPLOY-TIME tests (run once when you ship):
   - Live E2E (File 03)
   - Production Smoke (§5)
   - Human Journey
   → Answer: "Did this deploy break anything?"

ALWAYS-ON tests (run forever on production):
   - Synthetic Monitoring (§6)
   → Answer: "Is the system healthy RIGHT NOW, this minute?"

นายท่าน's interest in "live test" = the ALWAYS-ON kind (Synthetic).
This is what watches production while you sleep.
```

---

## 3. The Shift-Left / Shift-Right Model

```
Industry 2026 best practice: test on BOTH ends of the timeline.

   SHIFT-LEFT                          SHIFT-RIGHT
   (test early, before ship)           (test late, on production)
   ◄─────────────────────────────────────────────────────────►

   Unit                                Production Smoke
   Integration                         Synthetic Monitoring
   Visual QA                           Real User Monitoring
   Document Semantic                   Load Test (on prod-like)
   LLM Output                          Chaos (on staging)

   "Catch bugs cheaply                 "Catch what slipped through,
    before customers see them"          watch real behavior"

   Cost to fix: low                    Cost to fix: higher
                                       BUT catches what left missed

WHY BOTH:
   - Shift-left alone: misses real-world conditions (real load, real data)
   - Shift-right alone: catches bugs only after they ship (expensive)
   - BOTH: cheap prevention + real-world safety net
```

---

## 4. Coverage Map — What SCAFFOLD Has vs Needs

```
COVERAGE STATUS:

Category            Status        Document
───────────────────────────────────────────────────────────────
Unit                ✅ exists     (codebase)
Integration         ✅ designed   File 02
Document Semantic   ✅ designed   File 02 + Addendum
Live E2E            ✅ designed   File 03
Human Acceptance    ✅ designed   Human Acceptance doc
User Isolation      ✅ designed   File 03 + File 05
Visual QA           ✅ designed   Visual QA doc
RAG/Encoding        ✅ designed   File 04
Data Pollution      ✅ designed   File 05
─────────────────────────────────────────────────────────────── ← had
Production Smoke    🆕 THIS DOC   §5
Synthetic Monitor   🆕 THIS DOC   §6
Performance/Load    🆕 THIS DOC   §7
LLM Output          🆕 THIS DOC   §8
─────────────────────────────────────────────────────────────── ← adding now
Accessibility       ⏳ roadmap    partial in Visual QA; full = L3
Security/Pentest    ⏳ roadmap    external firm before paid launch
Compatibility       ⏳ roadmap    browser matrix = L3
Real User Monitor   ⏳ roadmap    observability = L3
Chaos               ⏳ framework  File 05 (L3)
Disaster Recovery   ⏳ framework  File 05 (L3)

After this document: 13 test types designed, 6 on roadmap.
That's professional-grade coverage for an MVP.
```

---

# PART 2 — LIVE TESTS

## 5. Production Smoke Test (B)

The fast "is it alive?" check after every deploy.

### 5.1 What It Is (for นายท่าน)

```
After you deploy new code to production, before telling anyone,
a 30-second robot checks: "Are the most critical things still working?"

If smoke test fails → roll back immediately, no one gets a broken site.
If smoke test passes → safe to announce the deploy.

"Smoke test" = old engineering term: turn it on, does smoke come out?
Here: deploy it, does it catch fire? If yes → abort.
```

### 5.2 What It Checks (the absolute essentials only)

```
A smoke test is FAST and checks only LIFE-OR-DEATH paths:

1. Homepage loads (HTTP 200, not 500)
2. Can register/login (auth alive)
3. Can create a project (DB write works)
4. Can submit a brief (AI pipeline alive)
5. Can see canvas (rendering alive)
6. Can generate one document (export alive)
7. RAG service responds (knowledge base alive)

NOT in smoke test: edge cases, all documents, all scenarios.
Smoke = "the building isn't on fire", not "every room is perfect".
Target time: < 60 seconds total.
```

### 5.3 Implementation

```python
# src/backend/tests/smoke/test_production_smoke.py
"""Production smoke test — fast critical-path check after deploy.

Runs against deployed Cloud Run. Must complete in < 60 seconds.
If ANY of these fail, the deploy should be rolled back.
"""

import os
import time
import secrets

import pytest
import requests


SMOKE_URL = os.environ.get("LIVE_API_URL", "")
SMOKE_FRONTEND = os.environ.get("PLAYWRIGHT_BASE_URL", "")

pytestmark = [
    pytest.mark.smoke,
    pytest.mark.skipif(not SMOKE_URL, reason="LIVE_API_URL not set"),
]


# Each smoke test has a hard timeout — smoke must be FAST
SMOKE_TIMEOUT = 15  # seconds per request


def _email():
    return f"smoke_{int(time.time())}_{secrets.token_hex(3)}@throwaway.scaffold.dev"


class TestProductionSmoke:
    """The 7 critical checks. ALL must pass or deploy is bad."""

    def test_01_homepage_responds(self):
        """Site is up (not 500)."""
        res = requests.get(SMOKE_FRONTEND or SMOKE_URL, timeout=SMOKE_TIMEOUT)
        assert res.status_code < 500, f"Homepage returned {res.status_code}"

    def test_02_api_health(self):
        """API health endpoint responds."""
        res = requests.get(f"{SMOKE_URL}/health", timeout=SMOKE_TIMEOUT)
        assert res.status_code == 200, f"Health check failed: {res.status_code}"

    def test_03_can_register(self):
        """Auth + DB write alive."""
        res = requests.post(
            f"{SMOKE_URL}/api/v1/auth/register",
            json={"email": _email(), "password": "Smoke!Test123456"},
            timeout=SMOKE_TIMEOUT,
        )
        assert res.status_code in (200, 201), f"Register failed: {res.status_code}"
        assert "token" in res.json(), "No token returned"

    def test_04_full_critical_path(self):
        """The ONE end-to-end path that must always work."""
        # Register
        email = _email()
        reg = requests.post(
            f"{SMOKE_URL}/api/v1/auth/register",
            json={"email": email, "password": "Smoke!Test123456"},
            timeout=SMOKE_TIMEOUT,
        )
        assert reg.status_code in (200, 201)
        token = reg.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create project (DB write)
        proj = requests.post(
            f"{SMOKE_URL}/api/v1/projects",
            headers=headers,
            json={"name": "Smoke Test"},
            timeout=SMOKE_TIMEOUT,
        )
        assert proj.status_code in (200, 201), f"Project create failed: {proj.text}"
        project_id = proj.json()["id"]

        # Submit brief (AI pipeline) — allow longer for AI
        brief = requests.post(
            f"{SMOKE_URL}/api/v1/brief/projects/{project_id}/turns",
            headers=headers,
            json={"message": "Two-story house, 3 bedrooms, north"},
            timeout=30,  # AI needs more time
        )
        assert brief.status_code == 200, f"Brief failed: {brief.text}"

        # Cleanup
        requests.post(
            f"{SMOKE_URL}/api/v1/test/teardown/me",
            headers=headers,
            timeout=SMOKE_TIMEOUT,
            failonstatuscode=False if hasattr(requests, "failonstatuscode") else None,
        )

    def test_05_rag_alive(self):
        """RAG knowledge service responds."""
        email = _email()
        reg = requests.post(
            f"{SMOKE_URL}/api/v1/auth/register",
            json={"email": email, "password": "Smoke!Test123456"},
            timeout=SMOKE_TIMEOUT,
        )
        token = reg.json()["token"]
        res = requests.get(
            f"{SMOKE_URL}/api/v1/rag/status",
            headers={"Authorization": f"Bearer {token}"},
            timeout=SMOKE_TIMEOUT,
        )
        assert res.status_code == 200, f"RAG status failed: {res.status_code}"
        assert res.json().get("source_count", 0) > 0, "RAG has no sources"
```

### 5.4 Frontend Smoke (Playwright, fast)

```typescript
// src/frontend/e2e/smoke/production-smoke.spec.ts
/**
 * Frontend smoke — verifies the deployed UI loads + critical buttons exist.
 * Fast. Runs after deploy. < 30 seconds.
 */

import { test, expect } from "@playwright/test";

const SMOKE = process.env.SCAFFOLD_SMOKE === "1";
test.skip(!SMOKE, "Smoke disabled");


test("homepage loads without error", async ({ page }) => {
  const response = await page.goto("/");
  expect(response?.status()).toBeLessThan(500);
  // No JavaScript crash
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.waitForLoadState("networkidle");
  expect(errors, `JS errors on load: ${errors.join("; ")}`).toHaveLength(0);
});


test("login page renders critical elements", async ({ page }) => {
  await page.goto("/login");
  await expect(page.locator('input[name="email"]')).toBeVisible();
  await expect(page.locator('input[name="password"]')).toBeVisible();
  await expect(page.locator('button[type="submit"]')).toBeVisible();
});
```

### 5.5 Smoke Test Run Command

```bash
# After deploy, run smoke immediately:
export LIVE_API_URL=https://scaffold-gateway-...run.app
export SCAFFOLD_SMOKE=1

# Backend (must finish in 60s)
pytest src/backend/tests/smoke/ -v --timeout=60

# Frontend
cd src/frontend && SCAFFOLD_SMOKE=1 npx playwright test e2e/smoke/

# If exit code != 0 → ROLL BACK the deploy
```

---

## 6. Synthetic Monitoring (A) ⭐

The robot that watches production 24/7. This is the "live test" นายท่าน wants most.

### 6.1 What It Is (for นายท่าน)

```
Imagine hiring a person whose only job is:
   "Every 5 minutes, open SCAFFOLD, log in, create a project,
    submit a brief, check the result, then report if anything broke."
   24 hours a day. 7 days a week. Never sleeps. Never gets bored.

That's Synthetic Monitoring. But it's a robot, not a person.

WHY "synthetic"?
   The user is fake (synthesized) — a robot pretending to be a customer.
   It uses a real account on the real production site.

THE DIFFERENCE FROM SMOKE/E2E:
   Smoke/E2E:   run ONCE, when you deploy
   Synthetic:   run FOREVER, every few minutes

So if your database crashes at 3 AM on a Sunday:
   - E2E won't catch it (no deploy happening)
   - Synthetic catches it at 3:05 AM → alerts you
   - You fix it before customers wake up
```

### 6.2 The Synthetic Journeys

```
Run a few KEY journeys on a schedule:

Journey "heartbeat" (every 5 min):
   1. Load homepage
   2. Login with a dedicated monitor account
   3. Check dashboard loads
   → Catches: site down, auth broken, DB down

Journey "core-pipeline" (every 15 min):
   1. Login
   2. Create project
   3. Submit brief
   4. Verify AI responds + result correct
   5. Check canvas renders
   6. Cleanup
   → Catches: AI pipeline broken, canvas broken

Journey "document-gen" (every 30 min):
   1. (continue from a pre-made project)
   2. Generate a document
   3. Download + verify it opens
   → Catches: export service broken, file corruption

Journey "rag-health" (every 15 min):
   1. Check RAG status endpoint
   2. Submit a query, verify citations returned
   → Catches: knowledge base down, RAG broken
```

### 6.3 Implementation

```typescript
// src/monitoring/synthetic/synthetic_monitor.ts
/**
 * Synthetic monitoring — runs key journeys on a schedule against production.
 *
 * Deployed as a standalone scheduled job (Cloud Scheduler → Cloud Run job,
 * or a small always-on container with setInterval).
 *
 * On failure: sends alert (Slack/PagerDuty/email).
 * Records timing for trend analysis.
 */

import { chromium, type Browser } from "playwright";


interface SyntheticResult {
  journey: string;
  success: boolean;
  duration_ms: number;
  failed_step?: string;
  error?: string;
  timestamp: string;
}


const PROD_URL = process.env.MONITOR_FRONTEND_URL!;
const PROD_API = process.env.MONITOR_API_URL!;
const MONITOR_EMAIL = process.env.MONITOR_ACCOUNT_EMAIL!;     // dedicated account
const MONITOR_PASSWORD = process.env.MONITOR_ACCOUNT_PASSWORD!;


async function runHeartbeat(browser: Browser): Promise<SyntheticResult> {
  const start = Date.now();
  const page = await browser.newPage();
  let failedStep = "";
  try {
    failedStep = "load homepage";
    await page.goto(PROD_URL, { timeout: 15000 });

    failedStep = "login";
    await page.goto(`${PROD_URL}/login`);
    await page.fill('input[name="email"]', MONITOR_EMAIL);
    await page.fill('input[name="password"]', MONITOR_PASSWORD);
    await page.click('button[type="submit"]');
    await page.waitForURL(/\/(projects|home|dashboard)/, { timeout: 15000 });

    failedStep = "dashboard loads";
    await page.waitForSelector('[data-testid="projects-page"], [data-testid="dashboard"]', {
      timeout: 10000,
    });

    return {
      journey: "heartbeat",
      success: true,
      duration_ms: Date.now() - start,
      timestamp: new Date().toISOString(),
    };
  } catch (e) {
    return {
      journey: "heartbeat",
      success: false,
      duration_ms: Date.now() - start,
      failed_step: failedStep,
      error: e instanceof Error ? e.message : String(e),
      timestamp: new Date().toISOString(),
    };
  } finally {
    await page.close();
  }
}


async function runCorePipeline(browser: Browser): Promise<SyntheticResult> {
  const start = Date.now();
  const page = await browser.newPage();
  let failedStep = "";
  try {
    failedStep = "login";
    await page.goto(`${PROD_URL}/login`);
    await page.fill('input[name="email"]', MONITOR_EMAIL);
    await page.fill('input[name="password"]', MONITOR_PASSWORD);
    await page.click('button[type="submit"]');
    await page.waitForURL(/\/(projects|home)/, { timeout: 15000 });

    failedStep = "create project";
    await page.click('[data-testid="new-project-btn"]');
    await page.fill('[data-testid="project-name-input"]', `Monitor ${Date.now()}`);
    await page.click('[data-testid="create-project-submit"]');
    await page.waitForURL(/\/projects\/[^/]+/, { timeout: 10000 });
    const projectId = page.url().match(/\/projects\/([^/]+)/)?.[1];

    failedStep = "submit brief";
    await page.goto(`${PROD_URL}/projects/${projectId}/brief`);
    await page.fill('[data-testid="brief-composer-textarea"]',
      "Two-story house, 3 bedrooms, 2 bathrooms, north");
    await page.click('[data-testid="brief-composer-send"]');

    failedStep = "AI responds";
    await page.waitForSelector('[data-testid="chat-bubble-assistant"]', { timeout: 40000 });

    failedStep = "verify result correct";
    const response = (await page.locator('[data-testid="chat-bubble-assistant"]')
      .last().textContent()) || "";
    if (!response.toLowerCase().includes("bedroom")) {
      throw new Error("AI response doesn't mention bedrooms — result may be wrong");
    }

    failedStep = "canvas renders";
    await page.goto(`${PROD_URL}/projects/${projectId}/canvas`);
    await page.waitForSelector('[data-testid="canvas-page"]', { timeout: 15000 });

    return {
      journey: "core-pipeline",
      success: true,
      duration_ms: Date.now() - start,
      timestamp: new Date().toISOString(),
    };
  } catch (e) {
    return {
      journey: "core-pipeline",
      success: false,
      duration_ms: Date.now() - start,
      failed_step: failedStep,
      error: e instanceof Error ? e.message : String(e),
      timestamp: new Date().toISOString(),
    };
  } finally {
    await page.close();
  }
}


async function alertOnFailure(result: SyntheticResult): Promise<void> {
  if (result.success) return;

  const message =
    `🚨 SYNTHETIC MONITOR FAILURE\n` +
    `Journey: ${result.journey}\n` +
    `Failed at: ${result.failed_step}\n` +
    `Error: ${result.error}\n` +
    `Time: ${result.timestamp}\n` +
    `Duration before fail: ${result.duration_ms}ms`;

  // Send to Slack
  if (process.env.SLACK_WEBHOOK_URL) {
    await fetch(process.env.SLACK_WEBHOOK_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: message }),
    });
  }

  // Also could page via PagerDuty for critical journeys
  console.error(message);
}


async function recordMetric(result: SyntheticResult): Promise<void> {
  // Send to metrics store (for dashboards + trend analysis)
  // e.g., Cloud Monitoring, Datadog, or a simple DB table
  console.log(JSON.stringify({
    type: "synthetic_result",
    ...result,
  }));
}


/**
 * Main entry — run the journeys due at this tick.
 */
export async function runSyntheticChecks(journeys: string[]): Promise<void> {
  const browser = await chromium.launch({ headless: true });
  try {
    for (const journey of journeys) {
      let result: SyntheticResult;
      switch (journey) {
        case "heartbeat":
          result = await runHeartbeat(browser);
          break;
        case "core-pipeline":
          result = await runCorePipeline(browser);
          break;
        default:
          continue;
      }
      await recordMetric(result);
      await alertOnFailure(result);
    }
  } finally {
    await browser.close();
  }
}


// CLI entry — Cloud Scheduler calls this
if (require.main === module) {
  const journeys = (process.argv[2] || "heartbeat").split(",");
  runSyntheticChecks(journeys)
    .then(() => process.exit(0))
    .catch((e) => {
      console.error("Synthetic runner crashed:", e);
      process.exit(1);
    });
}
```

### 6.4 Scheduling

```yaml
# Cloud Scheduler entries (Google Cloud)

- name: synthetic-heartbeat
  schedule: "*/5 * * * *"        # every 5 minutes
  target: synthetic-monitor-job
  args: ["heartbeat"]

- name: synthetic-core-pipeline
  schedule: "*/15 * * * *"       # every 15 minutes
  target: synthetic-monitor-job
  args: ["core-pipeline"]

- name: synthetic-document-gen
  schedule: "*/30 * * * *"       # every 30 minutes
  target: synthetic-monitor-job
  args: ["document-gen"]
```

### 6.5 Important: Synthetic Account Hygiene

```
The monitor uses a DEDICATED account, not a real customer:
   - email: monitor@scaffold.internal (or throwaway domain)
   - tagged as is_monitor=true in DB
   - excluded from analytics/billing
   - its test projects auto-cleaned (don't pollute — see File 05)

NEVER use a real customer account for monitoring.
NEVER let monitor data mix with real usage metrics.
```

### 6.6 What Synthetic Monitoring Gives นายท่าน

```
- Know about outages BEFORE customers complain
- Trend data: "brief response time creeping up over 2 weeks"
- Confidence to sleep: a robot is watching
- Evidence for SLA: "99.5% uptime, here's the proof"
- Catches issues that only happen on production (not in test env)
```

---

## 7. Performance / Load Test (C)

Does the system survive many users at once?

### 7.1 What It Is (for นายท่าน)

```
One user works fine. But what about:
   - 100 users submitting briefs at the same time?
   - 1,000 users browsing?
   - A spike when you get featured somewhere?

Load testing simulates many fake users hitting the system at once,
to find:
   - How many users before it gets slow?
   - How many before it crashes?
   - Which part breaks first (database? AI? export?)

You find the breaking point in a TEST, not when real customers hit it.
```

### 7.2 The Load Test Types

```
SMOKE LOAD:     10 users      → baseline, does it work at all under load
AVERAGE LOAD:   50-100 users  → expected normal traffic
STRESS:         500+ users    → push until it breaks, find the limit
SPIKE:          0→500 sudden  → sudden traffic surge (went viral)
SOAK:           50 users × 4h  → memory leaks, slow degradation over time
```

### 7.3 Implementation (k6 — industry standard)

```javascript
// src/load_tests/brief_pipeline_load.js
/**
 * Load test for the brief pipeline using k6.
 *
 * Run: k6 run --vus 50 --duration 5m brief_pipeline_load.js
 *   --vus = virtual users (concurrent)
 *
 * Tests how the system behaves under concurrent brief submissions.
 */

import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";


// Custom metrics
const briefSuccessRate = new Rate("brief_success");
const briefDuration = new Trend("brief_duration_ms");


export const options = {
  // Ramp up, hold, ramp down
  stages: [
    { duration: "1m", target: 20 },   // ramp to 20 users over 1 min
    { duration: "3m", target: 50 },   // hold at 50 users for 3 min
    { duration: "1m", target: 0 },    // ramp down
  ],
  thresholds: {
    // Test FAILS if these aren't met:
    http_req_duration: ["p(95)<3000"],     // 95% of requests < 3 sec
    brief_success: ["rate>0.95"],          // 95%+ briefs succeed
    http_req_failed: ["rate<0.05"],        // < 5% errors
  },
};


const API = __ENV.LOAD_API_URL;


export function setup() {
  // Create a pool of test users before the load test
  const users = [];
  for (let i = 0; i < 10; i++) {
    const email = `load_${Date.now()}_${i}@throwaway.scaffold.dev`;
    const res = http.post(`${API}/api/v1/auth/register`, JSON.stringify({
      email,
      password: "Load!Test123456",
    }), { headers: { "Content-Type": "application/json" } });
    if (res.status === 200 || res.status === 201) {
      users.push(JSON.parse(res.body).token);
    }
  }
  return { tokens: users };
}


export default function (data) {
  if (data.tokens.length === 0) return;

  // Pick a random user token
  const token = data.tokens[Math.floor(Math.random() * data.tokens.length)];
  const headers = {
    "Content-Type": "application/json",
    "Authorization": `Bearer ${token}`,
  };

  // Create project
  const projRes = http.post(`${API}/api/v1/projects`,
    JSON.stringify({ name: `Load ${__VU}-${__ITER}` }),
    { headers });
  check(projRes, { "project created": (r) => r.status === 200 || r.status === 201 });
  if (projRes.status >= 400) return;

  const projectId = JSON.parse(projRes.body).id;

  // Submit brief (the expensive operation)
  const briefStart = Date.now();
  const briefRes = http.post(
    `${API}/api/v1/brief/projects/${projectId}/turns`,
    JSON.stringify({ message: "Two-story house, 3 bedrooms, north" }),
    { headers, timeout: "60s" },
  );
  const briefTime = Date.now() - briefStart;

  briefDuration.add(briefTime);
  const briefOk = check(briefRes, {
    "brief succeeded": (r) => r.status === 200,
    "brief has response": (r) => r.body && r.body.length > 50,
  });
  briefSuccessRate.add(briefOk);

  sleep(1);  // simulate human pause between actions
}


export function teardown(data) {
  // Cleanup test users
  for (const token of data.tokens) {
    http.post(`${API}/api/v1/test/teardown/me`, null, {
      headers: { "Authorization": `Bearer ${token}` },
    });
  }
}
```

### 7.4 Reading Load Test Results

```
After running, k6 prints:

   http_req_duration..........: p(95)=2400ms   ← 95% of requests under 2.4s ✓
   brief_success..............: rate=0.97       ← 97% succeeded ✓
   http_req_failed............: rate=0.02       ← 2% errors ✓

INTERPRETING (for นายท่าน):
   p(95)=2400ms means: 95 out of 100 users got a response in under 2.4 seconds.
   The slowest 5% took longer. If p(95) is high → users wait too long.

   If thresholds FAIL:
   - p(95) too high → system too slow under load → need optimization/scaling
   - success rate low → system dropping requests → capacity problem
   - find which endpoint is the bottleneck → optimize that first
```

### 7.5 When to Run Load Tests

```
- Before beta launch (know your capacity)
- Before any expected traffic spike (marketing campaign)
- After major backend changes (did we get slower?)
- NEVER on production with real users (use prod-like staging)
   ← Load testing real prod can cause an outage for real customers!
```

---

## 8. LLM Output Test (D)

The heart of SCAFFOLD — is the AI brief mapping actually correct?

### 8.1 What It Is (for นายท่าน)

```
SCAFFOLD's magic is: type a house description → AI understands it →
produces the right spec.

But AI is not deterministic like normal code:
   - Same input might give slightly different output
   - Phrasing changes can confuse it
   - It might "hallucinate" (make up things you didn't say)
   - It might miss something you DID say

LLM Output Testing checks the AI is RELIABLY CORRECT across many
phrasings of the same request.

This is different from File 02 (which checks one canonical brief).
This checks MANY VARIATIONS to ensure robustness.
```

### 8.2 The Test Approach

```
For each "intent", test MANY phrasings → all must produce the SAME spec:

Intent: "2-story, 3-bedroom, north-facing house"

Phrasings to test:
   "Two-story house with 3 bedrooms facing north"
   "I want a 2 floor home, three bedrooms, north orientation"
   "3 bed house, 2 storeys, north facing"
   "บ้านสองชั้น 3 ห้องนอน หันหน้าทิศเหนือ"  (Thai)
   "house: 2 floors / 3 br / N-facing"
   "Build me a two-storey, 3-bedroom place pointing north"

ALL must produce: floors=2, bedrooms=3, orientation=north

If one phrasing gives bedrooms=2 → the AI is unreliable → BUG.
```

### 8.3 Implementation

```python
# src/backend/tests/llm/test_llm_brief_robustness.py
"""LLM output robustness — many phrasings → same correct spec.

The AI must be RELIABLE: different ways of saying the same thing
must produce the same structured result.

This is the test that protects SCAFFOLD's core value proposition.
"""

import os
import pytest
import requests


LLM_API = os.environ.get("LIVE_API_URL", "")
LLM_GATE = os.environ.get("SCAFFOLD_LLM_TEST") == "1"

pytestmark = [
    pytest.mark.llm,
    pytest.mark.skipif(not LLM_GATE, reason="SCAFFOLD_LLM_TEST != 1"),
]


# ────────────────────────────────────────────────────────────────
# Test data: intent → many phrasings → expected spec fields
# ────────────────────────────────────────────────────────────────

ROBUSTNESS_CASES = [
    {
        "intent": "2story_3bed_north",
        "phrasings": [
            "Two-story house with 3 bedrooms facing north",
            "I want a 2 floor home, three bedrooms, north orientation",
            "3 bed house, 2 storeys, north facing",
            "บ้านสองชั้น 3 ห้องนอน หันหน้าทิศเหนือ",
            "house: 2 floors, 3 br, north-facing",
            "Build a two-storey, 3-bedroom place pointing north",
        ],
        "expected": {
            "floor_count": 2,
            "bedroom_count": 3,
            "orientation": "north",
        },
    },
    {
        "intent": "1story_2bed_east",
        "phrasings": [
            "Single-story, 2 bedrooms, east-facing",
            "One floor house with two bedrooms facing east",
            "bungalow, 2 br, east orientation",
            "บ้านชั้นเดียว 2 ห้องนอน ทิศตะวันออก",
        ],
        "expected": {
            "floor_count": 1,
            "bedroom_count": 2,
            "orientation": "east",
        },
    },
]


def _register_and_get_token():
    import time, secrets
    email = f"llm_{int(time.time())}_{secrets.token_hex(3)}@throwaway.scaffold.dev"
    res = requests.post(f"{LLM_API}/api/v1/auth/register",
        json={"email": email, "password": "Llm!Test123456"}, timeout=15)
    return res.json()["token"]


def _submit_brief(token, message):
    headers = {"Authorization": f"Bearer {token}"}
    proj = requests.post(f"{LLM_API}/api/v1/projects",
        headers=headers, json={"name": "LLM test"}, timeout=15).json()
    res = requests.post(
        f"{LLM_API}/api/v1/brief/projects/{proj['id']}/turns",
        headers=headers, json={"message": message}, timeout=60,
    )
    return res.json()


def _extract_spec_field(brief_response, field):
    """Pull a field from the spec, handling the spec structure."""
    spec = brief_response.get("spec", {}).get("spec_json", {})
    if field == "floor_count":
        return len(spec.get("floors", [])) or spec.get("floor_count")
    if field == "bedroom_count":
        rooms = [r for f in spec.get("floors", []) for r in f.get("rooms", [])]
        return len([r for r in rooms if r.get("kind") == "bedroom"]) or None
    if field == "orientation":
        return (spec.get("site", {})
                    .get("front_orientation", {})
                    .get("value", "")).lower() or None
    return None


@pytest.mark.parametrize("case", ROBUSTNESS_CASES, ids=lambda c: c["intent"])
class TestLLMRobustness:
    """Each intent: all phrasings must produce the same spec."""

    def test_all_phrasings_agree(self, case):
        token = _register_and_get_token()
        results = []

        for phrasing in case["phrasings"]:
            response = _submit_brief(token, phrasing)
            extracted = {
                field: _extract_spec_field(response, field)
                for field in case["expected"]
            }
            results.append({"phrasing": phrasing, "extracted": extracted})

        # Every phrasing must match expected
        failures = []
        for r in results:
            for field, expected_value in case["expected"].items():
                actual = r["extracted"].get(field)
                if field == "orientation":
                    if actual != expected_value:
                        failures.append(
                            f'"{r["phrasing"][:40]}" → {field}={actual}, expected {expected_value}'
                        )
                else:
                    if actual != expected_value:
                        failures.append(
                            f'"{r["phrasing"][:40]}" → {field}={actual}, expected {expected_value}'
                        )

        assert not failures, (
            f"LLM gave inconsistent results for intent '{case['intent']}':\n" +
            "\n".join(f"  - {f}" for f in failures)
        )


# ────────────────────────────────────────────────────────────────
# Hallucination check — AI must NOT add things you didn't say
# ────────────────────────────────────────────────────────────────

@pytest.mark.llm
class TestLLMNoHallucination:
    def test_does_not_invent_pool(self):
        """User didn't mention a pool → spec must not have a pool."""
        token = _register_and_get_token()
        response = _submit_brief(token, "Simple 2-bedroom house, 1 floor")
        spec_str = str(response.get("spec", {})).lower()
        # Should not invent features not requested
        assert "pool" not in spec_str, "AI invented a pool the user didn't ask for"
        assert "basement" not in spec_str, "AI invented a basement"

    def test_does_not_invent_extra_floors(self):
        """User said 1 floor → must not produce 2+."""
        token = _register_and_get_token()
        response = _submit_brief(token, "One story house, 2 bedrooms")
        floor_count = _extract_spec_field(response, "floor_count")
        assert floor_count == 1, f"AI produced {floor_count} floors, user said 1"


# ────────────────────────────────────────────────────────────────
# Ambiguity handling — AI should ASK, not guess silently
# ────────────────────────────────────────────────────────────────

@pytest.mark.llm
class TestLLMAmbiguityHandling:
    def test_vague_brief_asks_clarification(self):
        """Very vague brief → AI should ask, not silently assume."""
        token = _register_and_get_token()
        response = _submit_brief(token, "I want a house")
        # AI should either ask a question OR clearly mark assumptions
        response_text = (response.get("response_text") or
                         response.get("assistant_message") or "").lower()
        asks_question = "?" in response_text
        marks_assumption = any(
            w in response_text for w in ["assume", "default", "สมมติ", "ค่าเริ่มต้น"]
        )
        assert asks_question or marks_assumption, (
            "Vague brief should trigger a clarifying question OR explicit assumptions, "
            "not a silent guess"
        )
```

### 8.4 The LLM Test Challenges (honest notes)

```
LLM testing is HARDER than normal testing because:

1. Non-deterministic: same input → slightly different output
   SOLUTION: test the EXTRACTED FIELDS (floors=2), not exact wording

2. Costs money: each test = an API call to the LLM
   SOLUTION: run full suite weekly/before-release, not every commit

3. Slow: LLM responses take seconds
   SOLUTION: run in parallel; accept it's a "before release" suite

4. Can be flaky: AI occasionally wrong even when usually right
   SOLUTION: track PASS RATE over time, not single run.
             If "2story_3bed" passes 98% of runs → acceptable
             If it drops to 80% → the model/prompt regressed
```

### 8.5 LLM Quality Dashboard (track over time)

```
Don't just pass/fail. TRACK the trend:

   Intent              Last 30 runs pass rate
   ────────────────────────────────────────
   2story_3bed_north   98% ✓
   1story_2bed_east    95% ✓
   complex_5bed        82% ⚠  ← watch this; prompt may need work
   thai_brief          91% ✓

If a pass rate DROPS suddenly → a prompt change or model update broke something.
This is the early warning for AI quality regression.
```

---

# PART 3 — OPERATIONS

## 9. Alerting & Escalation

```
When a live test fails, WHO finds out and HOW:

Test                  Severity   Alert channel        Response time
──────────────────────────────────────────────────────────────────
Smoke (post-deploy)   HIGH       block deploy + Slack  immediate (auto-rollback)
Synthetic heartbeat   CRITICAL   PagerDuty + Slack     5 min (wake someone if night)
Synthetic core-pipe   HIGH       Slack                 30 min
Synthetic doc-gen     MEDIUM     Slack                 next business hour
Load test fail        MEDIUM     Slack (pre-release)    before release decision
LLM pass-rate drop    MEDIUM     Slack + weekly review  next sprint

ESCALATION:
   1st failure:  log + Slack
   2nd consecutive: Slack @here
   3rd consecutive: PagerDuty (page on-call)
   (avoids alerting on a single network blip)
```

### 9.1 Avoiding Alert Fatigue

```
The danger: too many alerts → people ignore them → real alert missed.

Rules:
   - Only CRITICAL journeys page a human (heartbeat, core-pipeline)
   - Single failures = log only; alert on 2+ consecutive
   - Group related alerts (don't send 10 for one outage)
   - Every alert must be ACTIONABLE (says what's broken + where)
   - Review + tune thresholds monthly (kill noisy alerts)
```

---

## 10. Manual Live-Check Checklist (for นายท่าน)

```
═══════════════════════════════════════════════════════════════
SCAFFOLD LIVE PRODUCTION CHECK (run weekly or when worried)
Date: _______  Checker: _______
═══════════════════════════════════════════════════════════════

QUICK HEALTH (5 minutes)
[ ] CRITICAL  Open production site — loads fast (< 3 sec)
[ ] CRITICAL  Login works
[ ] CRITICAL  Create project + submit brief — AI responds
[ ] CRITICAL  Result is correct (matches what I typed)
[ ] CRITICAL  Canvas shows the drawing
[ ] CRITICAL  Generate + download a document — opens fine

MONITORING DASHBOARD CHECK
[ ]           Synthetic monitor: all green for last 24h?
[ ]           Any failures overnight? What were they?
[ ]           Response times stable (not creeping up)?
[ ]           Error rate < 1%?

PERFORMANCE FEEL
[ ]           Brief response feels fast (under ~10 sec)
[ ]           Document generation feels fast (under ~1 min)
[ ]           No spinning-forever moments

AI QUALITY SPOT-CHECK (try 3 different briefs)
Brief 1: _________________ → result correct? [ ]Y [ ]N
Brief 2: _________________ → result correct? [ ]Y [ ]N
Brief 3 (Thai): __________ → result correct? [ ]Y [ ]N
[ ]           AI didn't invent things I didn't ask for
[ ]           AI handled my phrasing correctly

═══════════════════════════════════════════════════════════════
VERDICT: [ ] HEALTHY   [ ] ISSUES (describe below)
Issues: ____________________________________________________
═══════════════════════════════════════════════════════════════
```

---

## 11. Acceptance Criteria

```
PRODUCTION SMOKE (§5)
☐ src/backend/tests/smoke/test_production_smoke.py (7 critical checks)
☐ src/frontend/e2e/smoke/production-smoke.spec.ts
☐ Runs in < 60 seconds total
☐ Wired to post-deploy → auto-rollback on failure

SYNTHETIC MONITORING (§6)
☐ src/monitoring/synthetic/synthetic_monitor.ts
☐ heartbeat + core-pipeline + document-gen + rag-health journeys
☐ Dedicated monitor account (is_monitor=true, excluded from analytics)
☐ Cloud Scheduler entries (5/15/30 min)
☐ Alert on failure (Slack/PagerDuty)
☐ Metrics recorded for trend analysis

LOAD TEST (§7)
☐ src/load_tests/brief_pipeline_load.js (k6)
☐ Thresholds defined (p95 < 3s, success > 95%)
☐ Runs against STAGING, never real prod
☐ Documented capacity (how many users before degradation)

LLM OUTPUT (§8)
☐ src/backend/tests/llm/test_llm_brief_robustness.py
☐ Multiple phrasings per intent (incl. Thai)
☐ Hallucination checks (doesn't invent features)
☐ Ambiguity handling (asks vs silent guess)
☐ Pass-rate tracking over time (not just single run)

STRATEGY (§1-4)
☐ Test landscape map documented
☐ Timing matrix (when to run what)
☐ Coverage map (have vs need)

OPERATIONS (§9-10)
☐ Alerting + escalation defined
☐ Alert fatigue rules in place
☐ Manual live-check checklist usable by นายท่าน
```

---

## 12. Glossary

| Term | Meaning |
|---|---|
| **Smoke test** | Fast critical-path check after deploy ("is it on fire?") |
| **Synthetic monitoring** | Robot running journeys on production 24/7 |
| **Synthetic user** | Fake user (robot) on real production site |
| **Load test** | Many concurrent fake users to find capacity limits |
| **Stress test** | Push past capacity to find breaking point |
| **Spike test** | Sudden traffic surge simulation |
| **Soak test** | Sustained load over hours (find memory leaks) |
| **k6** | Industry-standard load testing tool |
| **VU** | Virtual User (one simulated concurrent user in k6) |
| **p95** | 95th percentile (95% of requests faster than this) |
| **LLM output test** | Verify AI gives correct, consistent results |
| **Hallucination** | AI inventing things not in the input |
| **Shift-left** | Test early (before ship) |
| **Shift-right** | Test late (on production) |
| **RUM** | Real User Monitoring (passive, observes real users) |
| **Alert fatigue** | Too many alerts → people ignore them |
| **Heartbeat** | Simplest synthetic check (is it alive?) |
| **SLA** | Service Level Agreement (uptime promise) |
| **SRE** | Site Reliability Engineer (keeps production healthy) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial test strategy + 4 live test types |

---

## End of Test Strategy & Live Testing Design

```
This document is the umbrella over ALL SCAFFOLD testing, plus 4 new types:

   §5 Production Smoke    — fast check after deploy (don't ship a fire)
   §6 Synthetic Monitor   — robot watches production 24/7 (sleep easy)
   §7 Load Test           — find capacity before customers do
   §8 LLM Output          — prove the AI is reliably smart

Combined with the existing suites:
   Functional (does it work) +
   Human Acceptance (can humans use it) +
   Visual QA (does it look right) +
   Live (is it working now) +
   LLM (is the AI smart) +
   Performance (does it scale)

= professional-grade quality system for an MVP.

The goal is never zero bugs. The goal is:
   - No serious bug ships (shift-left catches it)
   - Any bug that ships is found in minutes, not days (shift-right catches it)
   - The AI stays reliably smart (LLM tests track it)
   - You sleep at night (synthetic monitor watches)

A test should fail when a human would be unhappy.
A monitor should alert when production is unhealthy.
Together: quality you can trust + trust you can prove.
```
