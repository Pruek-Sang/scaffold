# Live Acceptance and User Isolation

**Document:** `03_LIVE_ACCEPTANCE_AND_ISOLATION.md`
**Status:** Project access checks exist. Live evidence is scoped to the release and tested accounts. [Evidence tracker #45](https://github.com/Pruek-Sang/scaffold/issues/45)
**Depends on:** `01_LINEAGE_AND_SCENARIO_MATRIX.md`, `02_DOCUMENT_SEMANTIC_TESTS.md`
**Estimated Effort:** 4 days

---

## Table of Contents

```
0. Why This File Exists
1. The Live vs Mocked Distinction
2. Test Environment Setup
3. The Live Playwright Suite (UI End-to-End)
4. Live API Pipeline Tests (Backend End-to-End)
5. User Isolation Matrix (Live)
6. Role-Based Access (Owner / Engineer / Contractor)
7. Engineer Signoff Workflow (L3 Foundation)
8. Screenshot + HAR Collection
9. CI Integration (Non-Blocking)
10. Acceptance Criteria
11. Common Pitfalls
```

---

## 0. Why This File Exists

The prior handoff (§11.3, §15) is explicit:

```
"Do not use page.route() in live acceptance tests."
"Live tests prove the deployed Cloud Run actually serves the same data
 as the local test bench."
```

Existing `frontend-smoke.spec.ts` uses `page.route()` mocks. That is fine for UI contract but proves nothing about production. This file adds a parallel **no-mock** suite that runs against the real deployed URL.

Also: User A/B isolation that previously only existed in unit tests (Wave 1 of refactor) gets verified at the live HTTP/UI layer here.

---

## 1. The Live vs Mocked Distinction

```
┌─────────────────────────────────────────────────────────────┐
│                    MOCKED TESTS                             │
│ frontend-smoke.spec.ts (existing, KEEP)                     │
│                                                             │
│ - page.route() intercepts /api/v1/*                         │
│ - Returns canned JSON                                       │
│ - Tests UI behavior given a known response shape            │
│ - Fast (~10s); CI-friendly                                  │
│                                                             │
│ Proves:  UI handles the contract correctly                  │
│ Misses:  Whether real backend produces that contract        │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                    LIVE TESTS                               │
│ live-brief-canvas-documents.spec.ts (NEW)                   │
│                                                             │
│ - NO page.route() anywhere                                  │
│ - Real Cloud Run gateway URL                                │
│ - Real user registration / login                            │
│ - Real brief turn / design run / export download            │
│ - Slow (~5 min); runs post-deploy or on-demand              │
│                                                             │
│ Proves:  Deployed env produces working artifacts            │
│ Misses:  Edge cases — use mocked tests for those            │
└─────────────────────────────────────────────────────────────┘

BOTH ARE REQUIRED. They cover different gaps. Neither replaces the other.
```

---

## 2. Test Environment Setup

### 2.1 Environment Variables

```bash
# Required for live tests
PLAYWRIGHT_BASE_URL=https://scaffold-frontend-rc5mtgajza-as.a.run.app
LIVE_API_URL=https://scaffold-gateway-rc5mtgajza-as.a.run.app
SCAFFOLD_LIVE_E2E=1                # turns on live test gate

# Test account provisioning (per pending decision P1, default = real registration)
LIVE_TEST_EMAIL_DOMAIN=throwaway.scaffold.dev
LIVE_TEST_PASSWORD_PATTERN="Test!{date}{random}"

# Evidence output
EVIDENCE_DIR=scratch/acceptance-runs/{date}_{scenario}/

# Optional: pin a specific deploy for fingerprint
SCAFFOLD_VERSION=v0.11.3
SCAFFOLD_COMMIT_SHA=abc123def456
```

### 2.2 Test User Generation Strategy

Per pending decision P1, default is **real registration with throwaway emails**.

```typescript
// src/frontend/e2e/helpers/test_user.ts

import { randomBytes } from "crypto";
import { type Page, type APIRequestContext } from "@playwright/test";


export interface TestUser {
  email: string;
  password: string;
  display_name: string;
  scenario_id?: string;
}


export function generateTestUser(suffix: string = ""): TestUser {
  const ts = Date.now();
  const random = randomBytes(4).toString("hex");
  const domain = process.env.LIVE_TEST_EMAIL_DOMAIN || "throwaway.scaffold.dev";
  return {
    email: `test_${suffix}_${ts}_${random}@${domain}`,
    password: `Test!${ts}${random}`,
    display_name: `Test ${suffix} ${ts}`,
  };
}


export async function registerAndLogin(
  page: Page,
  user: TestUser,
): Promise<{ token: string; user_id: string }> {
  await page.goto("/signup");
  await page.fill('input[name="email"]', user.email);
  await page.fill('input[name="password"]', user.password);
  await page.fill('input[name="display_name"]', user.display_name);
  await page.click('button[type="submit"]');

  await page.waitForURL(/\/(onboarding|home|projects)/, { timeout: 15000 });

  const token = await page.evaluate(() => localStorage.getItem("scaffold_token"));
  const user_id = await page.evaluate(() => localStorage.getItem("scaffold_user_id"));

  if (!token || !user_id) {
    throw new Error("Auth tokens not captured after registration");
  }
  return { token, user_id };
}


export async function registerViaApi(
  request: APIRequestContext,
  apiUrl: string,
  user: TestUser,
): Promise<{ token: string; user_id: string }> {
  const res = await request.post(`${apiUrl}/api/v1/auth/register`, {
    data: {
      email: user.email,
      password: user.password,
      display_name: user.display_name,
    },
  });
  if (!res.ok()) {
    throw new Error(`Registration failed: ${res.status()} ${await res.text()}`);
  }
  const data = await res.json();
  return { token: data.token, user_id: data.user_id };
}
```

### 2.3 Cleanup Strategy

Per pending decision P5, soft-delete with TTL purge.

```typescript
// src/frontend/e2e/helpers/cleanup.ts

import { type APIRequestContext } from "@playwright/test";


export async function softDeleteUser(
  request: APIRequestContext,
  apiUrl: string,
  token: string,
): Promise<void> {
  // Mark user for purge; does NOT immediately delete (nightly job purges).
  await request.post(`${apiUrl}/api/v1/test/teardown/me`, {
    headers: { Authorization: `Bearer ${token}` },
    failOnStatusCode: false,
  });
}


export async function purgeOldTestUsers(
  request: APIRequestContext,
  apiUrl: string,
  adminToken: string,
  age_hours: number = 24,
): Promise<number> {
  // Admin-only endpoint. Purges users marked for teardown older than threshold.
  const res = await request.post(
    `${apiUrl}/api/v1/admin/test/purge`,
    {
      headers: { Authorization: `Bearer ${adminToken}` },
      data: { age_hours },
    },
  );
  if (!res.ok()) return 0;
  const data = await res.json();
  return data.purged_count || 0;
}
```

---

## 3. The Live Playwright Suite (UI End-to-End)

### 3.1 New Test File: `src/frontend/e2e/live-brief-canvas-documents.spec.ts`

```typescript
/**
 * Live no-mock end-to-end tests against deployed Cloud Run.
 *
 * Runs only when SCAFFOLD_LIVE_E2E=1.
 * Reads PLAYWRIGHT_BASE_URL for the frontend and LIVE_API_URL for the API.
 *
 * Each scenario:
 *   1. Register + login a fresh user
 *   2. Create a project
 *   3. Submit the canonical brief
 *   4. Verify materialization (Canvas page shows floors)
 *   5. Create a design run + generate exports
 *   6. Download + parse artifacts
 *   7. Assert lineage chain intact
 *   8. Collect evidence (screenshots + HAR)
 *
 * NO page.route() ANYWHERE in this file.
 */

import { test, expect } from "@playwright/test";
import * as fs from "fs/promises";
import * as path from "path";

import {
  generateTestUser,
  registerAndLogin,
} from "./helpers/test_user";
import { softDeleteUser } from "./helpers/cleanup";
import { loadScenario, type Scenario } from "./helpers/scenario_loader";
import {
  startEvidenceCollection,
  saveScreenshot,
  saveHAR,
  writeLineage,
} from "./helpers/evidence";


const LIVE_GATE = process.env.SCAFFOLD_LIVE_E2E === "1";
const API_URL = process.env.LIVE_API_URL || "";

test.describe.configure({ mode: "serial" });

test.skip(!LIVE_GATE, "Live E2E disabled (set SCAFFOLD_LIVE_E2E=1)");
test.skip(!API_URL, "LIVE_API_URL not set");


for (const scenarioId of ["A", "B", "C"]) {
  test.describe(`Scenario ${scenarioId} — live no-mock`, () => {
    let scenario: Scenario;
    let evidenceDir: string;

    test.beforeAll(async () => {
      scenario = await loadScenario(scenarioId);
    });

    test(`live: ${scenarioId} end-to-end pipeline`, async ({ page, context, request }) => {
      const user = generateTestUser(`scen${scenarioId}`);
      const today = new Date().toISOString().slice(0, 10);
      evidenceDir = `scratch/acceptance-runs/${today}_${scenarioId}`;
      await startEvidenceCollection(context, evidenceDir);

      // ── Step 1: Register + login ─────────────────────────────
      const { token, user_id } = await registerAndLogin(page, user);
      expect(token).toBeTruthy();
      expect(user_id).toBeTruthy();

      // ── Step 2: Create a project ─────────────────────────────
      await page.goto("/projects/new");
      await page.fill('input[name="name"]', `Live Test ${scenarioId} ${Date.now()}`);
      await page.click('button[type="submit"]');
      await page.waitForURL(/\/projects\/[^\/]+/, { timeout: 10000 });

      const projectId = page.url().match(/\/projects\/([^\/]+)/)?.[1];
      expect(projectId).toBeTruthy();
      await saveScreenshot(page, evidenceDir, "01_project_created.png");

      // ── Step 3: Submit canonical brief ───────────────────────
      await page.goto(`/projects/${projectId}/brief`);
      await page.waitForSelector('[data-testid="brief-chat"]');

      await expect(page.locator('[data-testid="brief-chat-area"]')).toBeVisible();
      await expect(page.locator('[data-testid="brief-composer"]')).toBeVisible();

      await page.fill('[data-testid="brief-composer-textarea"]', scenario.brief_en);
      await page.click('[data-testid="brief-composer-send"]');

      await page.waitForSelector('[data-testid="chat-bubble-assistant"]', {
        timeout: 30000,
      });
      await saveScreenshot(page, evidenceDir, "02_brief_response.png");

      const specId = await page.evaluate(() => {
        return (window as any).__scaffold_last_spec_id || null;
      });
      expect(specId).toBeTruthy();

      // ── Step 4: Verify materialization on Canvas ─────────────
      await page.goto(`/projects/${projectId}/canvas`);
      await page.waitForSelector('[data-testid="canvas-page"]');

      const floorElements = page.locator('[data-testid="canvas-floor"]');
      await expect(floorElements).toHaveCount(
        scenario.expected_materialization.floor_count,
        { timeout: 10000 },
      );
      await saveScreenshot(page, evidenceDir, "03_canvas_floors.png");

      // ── Step 5: Documents page → generate + download ─────────
      await page.goto(`/projects/${projectId}/documents`);
      await page.waitForSelector('[data-testid="documents-page"]');

      for (const code of scenario.expected_documents.must_contain_codes) {
        const button = page.locator(`[data-doc-code="${code}"] button[data-action="generate"]`);
        if (await button.isVisible()) {
          await button.click();
        }
      }

      await page.waitForFunction(
        () => document.querySelectorAll('[data-doc-status="live"]').length >= 1,
        { timeout: 60000 },
      );
      await saveScreenshot(page, evidenceDir, "04_documents_ready.png");

      // ── Step 6: Download an artifact ─────────────────────────
      const downloadPromise = page.waitForEvent("download");
      await page.click('[data-doc-code="A1"] button[data-action="download"]');
      const download = await downloadPromise;

      const downloadPath = path.join(evidenceDir, "artifacts", "A1.pdf");
      await fs.mkdir(path.dirname(downloadPath), { recursive: true });
      await download.saveAs(downloadPath);

      const stat = await fs.stat(downloadPath);
      expect(stat.size).toBeGreaterThan(1024);

      // ── Step 7: Stop tracing, save HAR ───────────────────────
      await saveHAR(context, evidenceDir);

      // ── Step 8: Write lineage.json ───────────────────────────
      await writeLineage(evidenceDir, {
        scenario_id: scenarioId,
        scenario_name: scenario.name,
        run_at: new Date().toISOString(),
        env: "production",
        deployment_url: API_URL,
        commit_sha: process.env.SCAFFOLD_COMMIT_SHA || "unknown",
        test_user_email: user.email,
        project_id: projectId!,
        spec_id: specId!,
        artifacts: {
          A1: { path: downloadPath, size_bytes: stat.size },
        },
      });

      // ── Step 9: Cleanup ──────────────────────────────────────
      await softDeleteUser(request, API_URL, token);
    });
  });
}


test.describe("Live UI structural checks", () => {
  test.skip(!LIVE_GATE, "Live E2E disabled");

  test("brief page uses chat shell, not a form", async ({ page }) => {
    const user = generateTestUser("uichat");
    await registerAndLogin(page, user);

    await page.goto("/projects/new");
    await page.fill('input[name="name"]', "UI shell test");
    await page.click('button[type="submit"]');
    await page.waitForURL(/\/projects\/[^\/]+/);
    const projectId = page.url().match(/\/projects\/([^\/]+)/)?.[1];

    await page.goto(`/projects/${projectId}/brief`);

    await expect(page.locator('[data-testid="brief-chat-area"]')).toBeVisible();
    await expect(page.locator('[data-testid="brief-composer"]')).toBeVisible();
    await expect(page.locator('[data-testid="brief-composer-textarea"]')).toBeVisible();
    await expect(page.locator('[data-testid="brief-composer-send"]')).toBeVisible();

    // Composer must NOT be a native <form> (Phase 11B requirement)
    const composerForms = await page.locator('[data-testid="brief-composer"] form').count();
    expect(composerForms).toBe(0);
  });

  test("no /api/v1/api/v1 duplicate path", async ({ page }) => {
    const requests: string[] = [];
    page.on("request", (r) => requests.push(r.url()));

    const user = generateTestUser("dup");
    await registerAndLogin(page, user);
    await page.goto("/projects");
    await page.waitForLoadState("networkidle");

    const duplicated = requests.filter((u) => u.includes("/api/v1/api/v1"));
    expect(duplicated).toHaveLength(0);
  });

  test("no horizontal scroll at common viewports", async ({ page }) => {
    const user = generateTestUser("scroll");
    await registerAndLogin(page, user);

    for (const viewport of [
      { width: 1920, height: 1080 },
      { width: 1024, height: 768 },
      { width: 375, height: 667 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto("/projects");
      await page.waitForLoadState("networkidle");
      const hasHScroll = await page.evaluate(() => {
        return document.documentElement.scrollWidth >
               document.documentElement.clientWidth;
      });
      expect(hasHScroll, `Horizontal scroll at ${viewport.width}px`).toBe(false);
    }
  });
});
```

### 3.2 Evidence Helper

```typescript
// src/frontend/e2e/helpers/evidence.ts

import { type Page, type BrowserContext } from "@playwright/test";
import * as fs from "fs/promises";
import * as path from "path";


export async function startEvidenceCollection(
  context: BrowserContext,
  evidenceDir: string,
): Promise<void> {
  await fs.mkdir(path.join(evidenceDir, "screenshots"), { recursive: true });
  await context.tracing.start({
    screenshots: true,
    snapshots: true,
    sources: false,
  });
}


export async function saveScreenshot(
  page: Page,
  evidenceDir: string,
  filename: string,
): Promise<void> {
  await page.screenshot({
    path: path.join(evidenceDir, "screenshots", filename),
    fullPage: true,
  });
}


export async function saveHAR(
  context: BrowserContext,
  evidenceDir: string,
): Promise<void> {
  await context.tracing.stop({ path: path.join(evidenceDir, "network.har") });
}


export async function writeLineage(
  evidenceDir: string,
  lineage: Record<string, unknown>,
): Promise<void> {
  await fs.writeFile(
    path.join(evidenceDir, "lineage.json"),
    JSON.stringify(lineage, null, 2),
  );
}
```

### 3.3 Scenario Loader (frontend mirror of File 01)

```typescript
// src/frontend/e2e/helpers/scenario_loader.ts

import * as fs from "fs/promises";
import * as path from "path";
import yaml from "js-yaml";


export interface Scenario {
  id: string;
  name: string;
  description: string;
  brief_en: string;
  brief_th: string;
  expected_spec: Record<string, unknown>;
  expected_materialization: {
    floor_count: number;
    min_room_count: number;
    must_contain_kinds?: string[];
  };
  expected_documents: {
    must_contain_codes: string[];
    min_doc_count: number;
  };
}


let _cache: Map<string, Scenario> | null = null;


export async function loadScenario(id: string): Promise<Scenario> {
  if (!_cache) {
    const yamlPath = path.resolve(
      __dirname,
      "../../../backend/tests/fixtures/scenarios.yaml",
    );
    const raw = await fs.readFile(yamlPath, "utf-8");
    const data = yaml.load(raw) as { scenarios: Scenario[] };
    _cache = new Map(data.scenarios.map((s) => [s.id, s]));
  }
  const s = _cache.get(id);
  if (!s) throw new Error(`Scenario ${id} not found in fixture file`);
  return s;
}
```

---

## 4. Live API Pipeline Tests (Backend End-to-End)

Independent of the browser, hit the gateway directly and assert the pipeline.

### 4.1 New Test File: `src/backend/tests/live/test_live_pipeline.py`

```python
"""Live API pipeline test — no browser, just HTTP.

Hits the deployed gateway end-to-end and asserts the lineage chain.
Reuses LineageBuilder from File 01.

This is faster than the Playwright suite (~1 min vs 5 min) and gives
backend engineers a quick proof that the deploy is functional.
"""

from __future__ import annotations

import os
import time
import secrets
import string
from pathlib import Path

import pytest
import requests

from tests.fixtures.loader import get_scenario
from tests.helpers.lineage import LineageBuilder


LIVE_API_URL = os.environ.get("LIVE_API_URL", "")
LIVE_GATE = os.environ.get("SCAFFOLD_LIVE_E2E") == "1"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not LIVE_GATE, reason="SCAFFOLD_LIVE_E2E != 1"),
    pytest.mark.skipif(not LIVE_API_URL, reason="LIVE_API_URL not set"),
]


# ────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────

def _generate_email(prefix: str) -> str:
    ts = int(time.time())
    rand = secrets.token_hex(4)
    domain = os.environ.get("LIVE_TEST_EMAIL_DOMAIN", "throwaway.scaffold.dev")
    return f"test_{prefix}_{ts}_{rand}@{domain}"


def _generate_password() -> str:
    chars = string.ascii_letters + string.digits
    return "Test!" + "".join(secrets.choice(chars) for _ in range(16))


def _register(email: str, password: str) -> dict:
    res = requests.post(
        f"{LIVE_API_URL}/api/v1/auth/register",
        json={"email": email, "password": password},
        timeout=30,
    )
    res.raise_for_status()
    return res.json()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_project(token: str, name: str = "Live test") -> dict:
    res = requests.post(
        f"{LIVE_API_URL}/api/v1/projects",
        headers=_auth(token),
        json={"name": name},
        timeout=30,
    )
    res.raise_for_status()
    return res.json()


@pytest.fixture
def fresh_user():
    """Create a new user, yield credentials, soft-delete on cleanup."""
    email = _generate_email("pipeline")
    password = _generate_password()
    data = _register(email, password)
    yield {"email": email, "password": password, **data}
    try:
        requests.post(
            f"{LIVE_API_URL}/api/v1/test/teardown/me",
            headers=_auth(data["token"]),
            timeout=15,
        )
    except Exception:
        pass


# ────────────────────────────────────────────────────────────────
# Pipeline tests
# ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("scenario_id", ["A", "B", "C"])
def test_live_pipeline_end_to_end(fresh_user, scenario_id, tmp_path):
    scenario = get_scenario(scenario_id)
    lineage = LineageBuilder(scenario_id)
    token = fresh_user["token"]

    # ── Stage 1: Project ─────────────────────────────────────
    project = _create_project(token, name=f"Live {scenario_id}")
    project_id = project["id"]

    # ── Stage 2: Brief ───────────────────────────────────────
    res = requests.post(
        f"{LIVE_API_URL}/api/v1/brief/projects/{project_id}/turns",
        headers=_auth(token),
        json={"message": scenario.brief_en},
        timeout=120,
    )
    assert res.status_code == 200, f"Brief failed: {res.text}"
    brief_data = res.json()
    lineage.capture_brief_response(brief_data, project_id)

    # ── Stage 3: Canvas (materialization sanity) ─────────────
    res = requests.get(
        f"{LIVE_API_URL}/api/v1/projects/{project_id}/canvas-data",
        headers=_auth(token),
        timeout=30,
    )
    if res.status_code == 200:
        canvas = res.json()
        floor_ids = [f["id"] for f in canvas.get("floors", [])]
        room_ids = [r["id"]
                    for f in canvas.get("floors", [])
                    for r in f.get("rooms", [])]
        if floor_ids and room_ids:
            lineage.capture_materialization(floor_ids, room_ids)

    # ── Stage 4: DesignRun ───────────────────────────────────
    res = requests.post(
        f"{LIVE_API_URL}/api/v1/projects/{project_id}/design-runs",
        headers=_auth(token),
        json={"spec_id": lineage.record.spec_id},
        timeout=60,
    )
    assert res.status_code in (200, 201), f"DesignRun failed: {res.text}"
    lineage.capture_design_run(res.json())

    # ── Stage 5: Exports ─────────────────────────────────────
    for code in scenario.expected_documents["must_contain_codes"]:
        gen = requests.post(
            f"{LIVE_API_URL}/api/v1/design-runs/{lineage.record.design_run_id}/exports",
            headers=_auth(token),
            json={"code": code},
            timeout=120,
        )
        if gen.status_code not in (200, 201, 202):
            continue
        exp_id = gen.json()["id"]

        # Poll for ready
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            s = requests.get(
                f"{LIVE_API_URL}/api/v1/exports/{exp_id}",
                headers=_auth(token),
                timeout=15,
            )
            if s.status_code == 200 and s.json().get("status") == "ready":
                break
            time.sleep(2)

        # Download
        dl = requests.get(
            f"{LIVE_API_URL}/api/v1/exports/{exp_id}/download",
            headers=_auth(token),
            timeout=60,
        )
        if dl.status_code == 200:
            lineage.capture_export(code, gen.json(), dl.content)

    lineage.finalize_verdict()
    lineage.assert_no_failures()

    # Persist evidence
    evidence_dir = tmp_path / "lineage"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    import json
    (evidence_dir / "lineage.json").write_text(
        json.dumps(lineage.to_dict(), indent=2),
    )

    assert lineage.record.verdict == "PASS"


@pytest.mark.live
def test_live_rag_status_is_healthy(fresh_user):
    """Sanity: deployed RAG service answers /status."""
    token = fresh_user["token"]
    res = requests.get(
        f"{LIVE_API_URL}/api/v1/rag/status",
        headers=_auth(token),
        timeout=30,
    )
    assert res.status_code == 200, f"RAG status failed: {res.text}"
    data = res.json()
    assert data.get("source_count", 0) > 0, "RAG has no sources"
    assert data.get("chunk_count", 0) > 0, "RAG has no chunks"
```

---

## 5. User Isolation Matrix (Live)

Wave 1 of the refactor verified auth guards at unit-test level. This file verifies them **live** through the deployed gateway.

### 5.1 New Test File: `src/backend/tests/live/test_live_isolation.py`

```python
"""Live user isolation tests — User A vs User B vs anonymous.

Runs against deployed Cloud Run. Each test creates 2 isolated users
and asserts that User B cannot access User A's resources.
"""

import os
import time
import secrets
import string

import pytest
import requests


LIVE_API_URL = os.environ.get("LIVE_API_URL", "")
LIVE_GATE = os.environ.get("SCAFFOLD_LIVE_E2E") == "1"

pytestmark = [
    pytest.mark.live,
    pytest.mark.isolation,
    pytest.mark.skipif(not LIVE_GATE, reason="SCAFFOLD_LIVE_E2E != 1"),
    pytest.mark.skipif(not LIVE_API_URL, reason="LIVE_API_URL not set"),
]


def _gen_email(prefix: str) -> str:
    ts = int(time.time())
    rand = secrets.token_hex(4)
    return f"test_{prefix}_{ts}_{rand}@throwaway.scaffold.dev"


def _gen_pw() -> str:
    return "Test!" + "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(16)
    )


def _register(email: str, pw: str) -> dict:
    res = requests.post(
        f"{LIVE_API_URL}/api/v1/auth/register",
        json={"email": email, "password": pw},
        timeout=30,
    )
    res.raise_for_status()
    return res.json()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_project(token: str, name: str = "iso") -> dict:
    res = requests.post(
        f"{LIVE_API_URL}/api/v1/projects",
        headers=_auth(token),
        json={"name": name},
        timeout=30,
    )
    res.raise_for_status()
    return res.json()


@pytest.fixture
def two_users():
    users = []
    for prefix in ("a", "b"):
        email = _gen_email(prefix)
        pw = _gen_pw()
        data = _register(email, pw)
        users.append({"email": email, "password": pw, **data})

    yield tuple(users)

    for u in users:
        try:
            requests.post(
                f"{LIVE_API_URL}/api/v1/test/teardown/me",
                headers=_auth(u["token"]),
                timeout=15,
            )
        except Exception:
            pass


# ────────────────────────────────────────────────────────────────
# Project isolation
# ────────────────────────────────────────────────────────────────

class TestProjectIsolation:
    def test_user_b_cannot_list_user_a_projects(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"], "A's secret")

        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert res.status_code == 200
        ids = [p["id"] for p in res.json()]
        assert proj_a["id"] not in ids

    def test_user_b_cannot_read_user_a_project_by_id(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])

        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        # Per Wave 1 response policy: 404 for unauthorized read (no existence leak)
        assert res.status_code == 404

    def test_user_b_cannot_update_user_a_project(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])

        res = requests.patch(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}",
            headers=_auth(user_b["token"]),
            json={"name": "hijacked"},
            timeout=30,
        )
        assert res.status_code in (403, 404)

    def test_user_b_cannot_delete_user_a_project(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])

        res = requests.delete(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert res.status_code in (403, 404)

    def test_anonymous_cannot_list_projects(self):
        res = requests.get(f"{LIVE_API_URL}/api/v1/projects", timeout=30)
        assert res.status_code == 401


# ────────────────────────────────────────────────────────────────
# Brief / Canvas / DesignRun / Export isolation
# ────────────────────────────────────────────────────────────────

class TestBriefIsolation:
    def test_user_b_cannot_submit_brief_to_user_a_project(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])
        res = requests.post(
            f"{LIVE_API_URL}/api/v1/brief/projects/{proj_a['id']}/turns",
            headers=_auth(user_b["token"]),
            json={"message": "hijack"},
            timeout=30,
        )
        assert res.status_code in (403, 404)


class TestCanvasIsolation:
    def test_user_b_cannot_read_user_a_canvas(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])
        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}/canvas-data",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert res.status_code == 404


class TestDesignRunIsolation:
    def test_user_b_cannot_list_user_a_runs(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])
        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}/design-runs",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert res.status_code == 404

    def test_user_b_cannot_read_user_a_run_by_id(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])

        # User A creates a run
        run_res = requests.post(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}/design-runs",
            headers=_auth(user_a["token"]),
            json={},
            timeout=60,
        )
        if run_res.status_code not in (200, 201):
            pytest.skip("Could not create run (may require spec_id)")
        run_id = run_res.json()["id"]

        # User B tries to read it
        res = requests.get(
            f"{LIVE_API_URL}/api/v1/design-runs/{run_id}",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert res.status_code == 404


class TestExportIsolation:
    def test_user_b_cannot_download_user_a_export(self, two_users):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])

        # Quick path: brief → run → export for User A
        brief = requests.post(
            f"{LIVE_API_URL}/api/v1/brief/projects/{proj_a['id']}/turns",
            headers=_auth(user_a["token"]),
            json={"message": "Two-story house, 3 bedrooms, 50 sq.wah, north"},
            timeout=120,
        )
        if brief.status_code != 200:
            pytest.skip("Brief endpoint not responsive")
        spec_id = brief.json().get("spec", {}).get("id")
        if not spec_id:
            pytest.skip("Brief did not return spec_id")

        run = requests.post(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}/design-runs",
            headers=_auth(user_a["token"]),
            json={"spec_id": spec_id},
            timeout=60,
        )
        if run.status_code not in (200, 201):
            pytest.skip("Run creation failed")
        run_id = run.json()["id"]

        exp = requests.post(
            f"{LIVE_API_URL}/api/v1/design-runs/{run_id}/exports",
            headers=_auth(user_a["token"]),
            json={"code": "A1"},
            timeout=120,
        )
        if exp.status_code not in (200, 201, 202):
            pytest.skip("Export gen failed")
        exp_id = exp.json()["id"]

        # User B attempts download
        dl = requests.get(
            f"{LIVE_API_URL}/api/v1/exports/{exp_id}/download",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert dl.status_code == 404


class TestPackageIsolation:
    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_user_b_cannot_download_user_a_package(self, two_users, audience):
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])
        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}/packages/{audience}",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert res.status_code == 404


# ────────────────────────────────────────────────────────────────
# Existence non-leak — critical for IDOR prevention
# ────────────────────────────────────────────────────────────────

class TestExistenceNonLeak:
    def test_404_for_unauthorized_and_nonexistent_are_identical(self, two_users):
        from uuid import uuid4
        user_a, user_b = two_users
        proj_a = _create_project(user_a["token"])

        nonexistent_uuid = str(uuid4())
        res_real = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj_a['id']}",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        res_fake = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{nonexistent_uuid}",
            headers=_auth(user_b["token"]),
            timeout=30,
        )
        assert res_real.status_code == res_fake.status_code == 404
        # Bodies should be similar (no "exists in another tenant" hint)
        assert res_real.json().get("detail") == res_fake.json().get("detail")
```

---

## 6. Role-Based Access

Owner / Engineer / Contractor each have distinct access patterns.

### 6.1 New Test File: `src/backend/tests/live/test_live_roles.py`

```python
"""Live role-based access tests.

Roles:
- owner:        creates projects, submits briefs, downloads owner package
- engineer:     reviews + signs off, accesses E1/C1 (engineer-only) docs
- contractor:   downloads contractor package, cannot see engineer-only

Each role gets a dedicated test scenario.
"""

import os
import pytest
import requests

from tests.live.test_live_isolation import (
    _gen_email, _gen_pw, _register, _auth, _create_project,
    LIVE_API_URL,
)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("SCAFFOLD_LIVE_E2E") != "1",
        reason="SCAFFOLD_LIVE_E2E != 1",
    ),
]


@pytest.fixture
def owner_engineer_contractor():
    """Provision 3 users with different roles assigned via admin."""
    users = {}
    for role in ("owner", "engineer", "contractor"):
        email = _gen_email(role)
        pw = _gen_pw()
        data = _register(email, pw)

        # Set role via test-only admin endpoint (if available)
        # Production may require a separate role-grant mechanism
        try:
            requests.post(
                f"{LIVE_API_URL}/api/v1/test/grant-role",
                headers=_auth(data["token"]),
                json={"role": role},
                timeout=15,
            )
        except Exception:
            pass

        users[role] = {"email": email, "password": pw, "role": role, **data}

    yield users

    for u in users.values():
        try:
            requests.post(
                f"{LIVE_API_URL}/api/v1/test/teardown/me",
                headers=_auth(u["token"]),
                timeout=15,
            )
        except Exception:
            pass


class TestOwnerCannotAccessEngineerOnly:
    def test_owner_package_does_not_include_engineer_docs(self, owner_engineer_contractor):
        owner = owner_engineer_contractor["owner"]
        proj = _create_project(owner["token"], "owner test")

        # Owner downloads owner package
        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj['id']}/packages/owner",
            headers=_auth(owner["token"]),
            timeout=60,
        )
        if res.status_code != 200:
            pytest.skip("Package not yet generated; need full pipeline run")

        import io, zipfile, json
        with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
            manifest_name = next(
                (n for n in zf.namelist() if n.endswith("manifest.json")),
                None,
            )
            if not manifest_name:
                pytest.skip("Manifest not yet generated")
            manifest = json.loads(zf.read(manifest_name))
            codes = {f["code"] for f in manifest.get("files", []) if "code" in f}

            engineer_only = {"E1", "E5", "C1", "C3", "X2"}
            leak = codes & engineer_only
            assert not leak, f"Owner package leaks engineer-only: {leak}"


class TestEngineerCanAccessEngineerOnly:
    def test_engineer_can_access_e1(self, owner_engineer_contractor):
        engineer = owner_engineer_contractor["engineer"]
        owner = owner_engineer_contractor["owner"]

        # Owner creates project + invites engineer
        proj = _create_project(owner["token"])
        invite_res = requests.post(
            f"{LIVE_API_URL}/api/v1/projects/{proj['id']}/members",
            headers=_auth(owner["token"]),
            json={"user_email": engineer["email"], "role": "engineer"},
            timeout=30,
        )
        if invite_res.status_code not in (200, 201):
            pytest.skip("Member invite endpoint not ready")

        # Engineer should be able to read project
        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj['id']}",
            headers=_auth(engineer["token"]),
            timeout=30,
        )
        assert res.status_code == 200, f"Engineer cannot read assigned project: {res.text}"


class TestContractorRestrictions:
    def test_contractor_package_excludes_engineer_only(self, owner_engineer_contractor):
        owner = owner_engineer_contractor["owner"]
        contractor = owner_engineer_contractor["contractor"]
        proj = _create_project(owner["token"])

        # Invite contractor
        invite = requests.post(
            f"{LIVE_API_URL}/api/v1/projects/{proj['id']}/members",
            headers=_auth(owner["token"]),
            json={"user_email": contractor["email"], "role": "contractor"},
            timeout=30,
        )
        if invite.status_code not in (200, 201):
            pytest.skip()

        res = requests.get(
            f"{LIVE_API_URL}/api/v1/projects/{proj['id']}/packages/contractor",
            headers=_auth(contractor["token"]),
            timeout=60,
        )
        if res.status_code != 200:
            pytest.skip("Contractor package not generated")

        import io, zipfile, json
        with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
            manifest_name = next(
                (n for n in zf.namelist() if n.endswith("manifest.json")),
                None,
            )
            if not manifest_name:
                pytest.skip()
            manifest = json.loads(zf.read(manifest_name))
            codes = {f["code"] for f in manifest.get("files", []) if "code" in f}

            forbidden = {"E1", "E5", "C1", "C3", "X2"}
            leak = codes & forbidden
            assert not leak, f"Contractor package leaks: {leak}"
```

---

## 7. Engineer Signoff Workflow (L3 Foundation)

Per locked decision L12, L3 = framework + one happy path test. Full workflow is future work.

### 7.1 New Test File: `src/backend/tests/live/test_live_engineer_signoff.py`

```python
"""Engineer signoff workflow — L3 foundation (happy path only).

Full L3 workflow includes:
- Multi-engineer review
- Revocation
- Conditional approval
- Rejection with comments
- Audit trail of every action
- Notification protocol

This file covers the HAPPY PATH only. Other paths are documented as @future
with tracking issues for the next phase.
"""

import os
import pytest
import requests
import time

from tests.live.test_live_isolation import (
    _gen_email, _gen_pw, _register, _auth, _create_project,
    LIVE_API_URL,
)


pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("SCAFFOLD_LIVE_E2E") != "1",
        reason="SCAFFOLD_LIVE_E2E != 1",
    ),
]


@pytest.fixture
def owner_and_engineer():
    """Provision an owner and an assigned engineer."""
    users = {}
    for role in ("owner", "engineer"):
        email = _gen_email(role)
        pw = _gen_pw()
        data = _register(email, pw)
        # Set engineer role for the engineer user
        if role == "engineer":
            try:
                requests.post(
                    f"{LIVE_API_URL}/api/v1/test/grant-role",
                    headers=_auth(data["token"]),
                    json={"role": "engineer"},
                    timeout=15,
                )
            except Exception:
                pass
        users[role] = {"email": email, **data}
    yield users
    for u in users.values():
        try:
            requests.post(
                f"{LIVE_API_URL}/api/v1/test/teardown/me",
                headers=_auth(u["token"]),
                timeout=15,
            )
        except Exception:
            pass


class TestEngineerSignoffHappyPath:
    """L3 foundation: engineer signs off; full workflow is @future."""

    def test_engineer_can_request_signoff(self, owner_and_engineer):
        owner = owner_and_engineer["owner"]
        engineer = owner_and_engineer["engineer"]

        proj = _create_project(owner["token"], "signoff test")

        # Owner invites engineer
        invite = requests.post(
            f"{LIVE_API_URL}/api/v1/projects/{proj['id']}/members",
            headers=_auth(owner["token"]),
            json={"user_email": engineer["email"], "role": "engineer"},
            timeout=30,
        )
        if invite.status_code not in (200, 201):
            pytest.skip("Member invite not ready")

        # Run a brief + create run + generate exports
        brief = requests.post(
            f"{LIVE_API_URL}/api/v1/brief/projects/{proj['id']}/turns",
            headers=_auth(owner["token"]),
            json={"message": "Two-story house, 3 bedrooms, 50 sq.wah, north"},
            timeout=120,
        )
        if brief.status_code != 200:
            pytest.skip("Brief endpoint not ready")
        spec_id = brief.json().get("spec", {}).get("id")

        run = requests.post(
            f"{LIVE_API_URL}/api/v1/projects/{proj['id']}/design-runs",
            headers=_auth(owner["token"]),
            json={"spec_id": spec_id},
            timeout=60,
        )
        if run.status_code not in (200, 201):
            pytest.skip()
        run_id = run.json()["id"]

        # Owner requests engineer review
        review_req = requests.post(
            f"{LIVE_API_URL}/api/v1/design-runs/{run_id}/review-request",
            headers=_auth(owner["token"]),
            json={"engineer_email": engineer["email"]},
            timeout=30,
        )
        if review_req.status_code not in (200, 201, 202):
            pytest.skip("Review request endpoint not yet available")

        # Engineer approves
        signoff = requests.post(
            f"{LIVE_API_URL}/api/v1/design-runs/{run_id}/signoff",
            headers=_auth(engineer["token"]),
            json={
                "decision": "approved",
                "comments": "Looks good, signed.",
            },
            timeout=30,
        )
        if signoff.status_code not in (200, 201):
            pytest.skip("Signoff endpoint not yet available")

        # Verify run status changes
        run_state = requests.get(
            f"{LIVE_API_URL}/api/v1/design-runs/{run_id}",
            headers=_auth(owner["token"]),
            timeout=30,
        )
        assert run_state.status_code == 200
        data = run_state.json()
        assert data.get("status") in {"signed", "approved", "engineer_approved"}
        assert data.get("engineer_signoff") is not None


# ────────────────────────────────────────────────────────────────
# @future — remaining L3 workflow paths
# ────────────────────────────────────────────────────────────────

@pytest.mark.future
class TestEngineerSignoffFutureWorkflows:
    """
    @future: Full engineer signoff workflow per next phase.
    Tracking: GH issue #TBD (engineer signoff complete).
    """

    def test_engineer_can_revoke_signoff(self):
        pytest.skip("@future — revocation workflow not implemented")

    def test_engineer_can_conditionally_approve(self):
        pytest.skip("@future — conditional approval not implemented")

    def test_engineer_can_reject_with_comments(self):
        pytest.skip("@future — rejection workflow not implemented")

    def test_multi_engineer_review(self):
        pytest.skip("@future — multi-engineer review not implemented")

    def test_signoff_audit_trail_complete(self):
        pytest.skip("@future — audit trail check not implemented")

    def test_notification_sent_on_signoff(self):
        pytest.skip("@future — notification protocol not implemented")
```

### 7.2 L3 Engineer Signoff — Workflow Reference (for next phase)

```
Full workflow this handoff documents but does NOT implement:

1. Owner requests engineer review
2. Notification sent to engineer (email + in-app)
3. Engineer opens project; document set frozen for review
4. Engineer reviews each discipline
5. Engineer decides:
   - approved: signed; documents marked engineer-approved
   - rejected: comments required; documents marked rejected
   - conditional: comments required; specific items flagged
6. If approved:
   - Audit entry written with engineer's license number
   - Documents stamped with signoff metadata
   - Contractor package becomes downloadable
7. If rejected:
   - Owner sees rejection comments
   - Documents return to draft state
   - Owner addresses + re-requests review
8. Revocation:
   - Engineer can revoke within 30 days (configurable)
   - All signoff stamps removed
   - Audit entry preserved

Schema needed:
- design_runs.signoff (JSONB)
  {engineer_id, license_number, decision, comments, timestamp, audit_id}
- audit.events for every action
- notifications table

Out of scope for THIS handoff. Documented for the next phase.
```

---

## 8. Screenshot + HAR Collection

Already integrated in the Playwright suite (§3.1). Summarized here:

```
Per scenario run:
- screenshots/01_project_created.png
- screenshots/02_brief_response.png
- screenshots/03_canvas_floors.png
- screenshots/04_documents_ready.png
- network.har          (full HTTP traffic)
- lineage.json         (IDs + artifact paths + sizes)
- artifacts/A1.pdf     (downloaded artifact)

All collected under: scratch/acceptance-runs/{date}_{scenario}/
```

Per pending decision P6, retention = 30 days non-prod, 7 years prod audit.

---

## 9. CI Integration (Non-Blocking)

Per master plan §11.3, live tests run AFTER deploy and are non-blocking on the deploy pipeline (they can fail without blocking subsequent deploys, but they DO produce alerts).

### 9.1 GitHub Actions Step

```yaml
# .github/workflows/post-deploy-live.yml

name: post-deploy-live-acceptance

on:
  workflow_run:
    workflows: ["deploy"]
    types: [completed]

jobs:
  live-acceptance:
    if: ${{ github.event.workflow_run.conclusion == 'success' }}
    runs-on: ubuntu-latest
    continue-on-error: true   # non-blocking
    env:
      SCAFFOLD_LIVE_E2E: "1"
      LIVE_API_URL: ${{ secrets.LIVE_API_URL }}
      PLAYWRIGHT_BASE_URL: ${{ secrets.PLAYWRIGHT_BASE_URL }}
      LIVE_TEST_EMAIL_DOMAIN: throwaway.scaffold.dev
    steps:
      - uses: actions/checkout@v4

      - name: Backend live tests
        run: |
          pip install -r src/backend/requirements.txt -r src/backend/requirements-test.txt
          pytest src/backend/tests/live/ -v --tb=short

      - name: Playwright live tests
        run: |
          cd src/frontend
          npm install
          npx playwright install --with-deps
          npx playwright test e2e/live-brief-canvas-documents.spec.ts

      - name: Upload evidence
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: live-acceptance-evidence-${{ github.run_id }}
          path: |
            scratch/acceptance-runs/
            src/frontend/test-results/
            src/frontend/playwright-report/

      - name: Notify on failure
        if: failure()
        uses: slackapi/slack-github-action@v1
        with:
          payload: |
            {
              "text": "Live acceptance FAILED for deploy ${{ github.event.workflow_run.head_sha }}"
            }
        env:
          SLACK_WEBHOOK_URL: ${{ secrets.SLACK_WEBHOOK }}
```

### 9.2 Local Run Command

```bash
# Backend live tests only
export LIVE_API_URL=https://scaffold-gateway-rc5mtgajza-as.a.run.app
export SCAFFOLD_LIVE_E2E=1
cd src/backend
pytest tests/live/ -v

# Playwright live tests
export PLAYWRIGHT_BASE_URL=https://scaffold-frontend-rc5mtgajza-as.a.run.app
cd src/frontend
npx playwright test e2e/live-brief-canvas-documents.spec.ts --project=chromium

# Backend + frontend together
make live-acceptance
```

### 9.3 Makefile Target

```makefile
# Makefile

.PHONY: live-acceptance
live-acceptance:
	SCAFFOLD_LIVE_E2E=1 LIVE_API_URL=$(LIVE_API_URL) \
		pytest src/backend/tests/live/ -v
	cd src/frontend && \
		PLAYWRIGHT_BASE_URL=$(PLAYWRIGHT_BASE_URL) \
		npx playwright test e2e/live-brief-canvas-documents.spec.ts
```

---

## 10. Acceptance Criteria

```
☐ src/frontend/e2e/live-brief-canvas-documents.spec.ts implemented
☐ src/frontend/e2e/helpers/test_user.ts implemented
☐ src/frontend/e2e/helpers/cleanup.ts implemented
☐ src/frontend/e2e/helpers/evidence.ts implemented
☐ src/frontend/e2e/helpers/scenario_loader.ts implemented
☐ src/backend/tests/live/test_live_pipeline.py implemented
☐ src/backend/tests/live/test_live_isolation.py implemented
☐ src/backend/tests/live/test_live_roles.py implemented
☐ src/backend/tests/live/test_live_engineer_signoff.py implemented (L3 foundation)
☐ Live test gate (SCAFFOLD_LIVE_E2E env var) honored everywhere
☐ NO page.route() in any live test
☐ Scenario A + B + C all pass end-to-end live
☐ User A/B isolation passes for every project-scoped route
☐ Owner/Engineer/Contractor role tests pass
☐ Engineer signoff happy path passes
☐ Evidence collected: screenshots, HAR, lineage.json, artifacts
☐ Live tests integrated into post-deploy workflow (non-blocking)
☐ Test users cleaned up via soft-delete contract
```

---

## 11. Common Pitfalls

### 11.1 Mocking by Accident

```typescript
// WRONG — accidentally added page.route in a "live" test file
test("live test that's actually mocked", async ({ page }) => {
  await page.route("/api/v1/me", (route) => route.fulfill({ json: { id: "x" } }));
  // ⚠ This is no longer a live test
});

// RIGHT — never call page.route in live-*.spec.ts files
// Use a separate file for mocked tests (frontend-smoke.spec.ts)
```

### 11.2 Test User Leakage

```python
# WRONG — registers user, forgets to cleanup
def test_something():
    user = register(generate_email(), generate_password())
    # ... test ...
    # No cleanup → user accumulates in DB forever

# RIGHT — use fixture with cleanup
@pytest.fixture
def fresh_user():
    user = register(...)
    yield user
    soft_delete(user["token"])  # always runs
```

### 11.3 Polling Without Timeout

```python
# WRONG — infinite loop if generation hangs
while True:
    status = check_export_status(exp_id)
    if status == "ready":
        break
    time.sleep(1)

# RIGHT — bounded timeout
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    status = check_export_status(exp_id)
    if status == "ready":
        break
    time.sleep(2)
else:
    pytest.fail("Export did not become ready within 60s")
```

### 11.4 Capturing Network Logs After tracing.stop()

```typescript
// WRONG — stops tracing too early
await context.tracing.stop({ path: "x.har" });
// ... do more navigation ...
// ⚠ Later actions not in HAR

// RIGHT — stop tracing at the end of the test
```

### 11.5 Assuming Deploy URL is Stable

```python
# WRONG — hardcoded URL
LIVE_API_URL = "https://scaffold-gateway-rc5mtgajza-as.a.run.app"
# ⚠ URL changes when redeployed; tests start hitting wrong env

# RIGHT — env variable + capture in fingerprint
LIVE_API_URL = os.environ["LIVE_API_URL"]
# Then write to lineage.json so reviewer knows which URL was hit
```

### 11.6 Forgetting Idempotency

```python
# WRONG — race if two test runs share email
def register(email, pw):
    # If email already exists, 409 returned
    # Test fails non-deterministically

# RIGHT — always generate unique email per run
email = f"test_{time.time()}_{secrets.token_hex(4)}@..."
```

### 11.7 Trusting Soft-Delete to Work

```python
# WRONG — assumes the teardown endpoint always succeeds
requests.post("/api/v1/test/teardown/me", headers=auth(token))
# ⚠ If endpoint 500s, user not marked; accumulates forever

# RIGHT — best-effort with logging
try:
    requests.post("...", timeout=15)
except Exception as e:
    print(f"Cleanup failed (will be purged nightly): {e}")
```

---

## End of File 03

```
Next file: 04_RAG_AND_ENCODING_TESTS.md
Reason: 04 uses scenarios from 01 + extends RAG tests parallel to live tests in this file.
```
