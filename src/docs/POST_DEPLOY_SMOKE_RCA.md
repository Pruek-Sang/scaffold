# Post-Deploy Smoke Test — Root Cause Analysis

> **Document purpose**: Full RCA of why `post-deploy-smoke` failed 10+ consecutive times before finally passing on run `25930504099`. Written for multi-agent consensus review (Cipher + Claude Opus + GPT + other advisors).

> **Status**: ✅ RESOLVED — CD fully green as of 2026-05-15T19:15Z

---

## Architecture Context

```
GCS Static Hosting (SPA)  ──→  Cloud Run Gateway (API)  ──→  Cloud Run RAG
http://bucket.storage       https://gateway.run.app      https://scaffold-rag.run.app
        │                          │
   Serves index.html          /api/v1/* → FastAPI
   React SPA shell            /health → {"status":"alive"}
   React Router handles       Auth: JWT cookies
   all client-side routes
```

- **Frontend**: React 19 + React Router v7, served from GCS static bucket
- **Backend**: FastAPI on Cloud Run, PostgreSQL on Supabase
- **CI/CD**: GitHub Actions with self-hosted WSL2 Ubuntu runner
- **E2E**: Playwright + Chromium (headless) in `post-deploy-smoke` job

---

## Failure Timeline — Every Attempt and How Far It Got

### Attempt 1-5: GitHub Actions minutes exhausted
| Run | Result | How far | Root cause |
|-----|--------|---------|------------|
| Various | `build-push: failure` | CI never started | GitHub free tier 2000 min/month exhausted. Runner couldn't start. |

**Fix**: PR #31 — self-hosted runner (WSL2 Ubuntu 24.04, unlimited minutes)

---

### Attempt 6: GCS root `/` returns XML bucket listing
| Field | Value |
|-------|-------|
| **PR** | #32 (direct `/register` nav) |
| **Step reached** | Step 0: SPA bootstrap |
| **Error** | `page.goto("/")` → GCS returns XML `ListBucketResult` instead of index.html → React never loads → timeout |
| **How far** | 0/4 steps (couldn't even load the SPA) |

```
Expected: HTML page with React app
Got: <?xml version="1.0" encoding="UTF-8"?><ListBucketResult>...
```

**Root cause**: GCS static hosting endpoint `http://BUCKET.storage.googleapis.com/` returns bucket XML listing for root `/`, NOT index.html — despite `gsutil web set -m index.html`. The WebsiteConfiguration only works on the CNAME/custom domain endpoint, not the direct `storage.googleapis.com` endpoint.

**Fix**: PR #33 — client-side React Router navigation for ALL steps (navigate to `/register` via React Router after loading root `/` once). But this also failed because root `/` itself returns XML.

---

### Attempt 7: Root `/` still XML — need explicit `/index.html`
| Field | Value |
|-------|-------|
| **PR** | #34 (abandoned), #35 (Playwright config overhaul per Claude Opus), #36 (THE FIX) |
| **Step reached** | Step 0: SPA bootstrap |
| **Error** | Same XML bucket listing — `page.goto("/")` gets XML |
| **How far** | 0/4 steps |

**The key insight (PR #36)**: Only `page.goto("/index.html")` returns 200 OK with the SPA HTML shell. Root `/` always returns XML bucket listing regardless of WebsiteConfiguration.

**Fix**: Changed `page.goto("/")` → `page.goto("/index.html")`

---

### Attempt 8: Playwright timeout + `networkidle` cold start
| Field | Value |
|-------|-------|
| **PR** | #35 (Claude Opus advisory) |
| **Step reached** | Step 0: SPA bootstrap (partially) |
| **Error** | Test timeout 30s < assertion timeout 60s → test times out before assertion completes. Also `waitUntil: "networkidle"` waits for React's `refreshSession()` API call to Cloud Run (cold start 10-30s) |
| **How far** | 0/4 steps (intermittent) |

**Root cause**: Two compounding issues:
1. Default Playwright test timeout (30s) is SHORTER than the assertion timeout (60s) → test fails at 30s before assertion has a chance
2. `networkidle` waits for ALL network requests to finish, including React's `refreshSession()` which hits Cloud Run cold start (10-30s on first request)

**Fix** (per Claude Opus advisory):
- Global test timeout: 90s (Playwright config)
- `waitUntil: "domcontentloaded"` instead of `"networkidle"`
- `globalSetup` that pre-warms Cloud Run via `/health` endpoint (5 retries, 2s backoff)

---

### Attempt 9: Sidebar links — strict mode violation (duplicate elements)
| Field | Value |
|-------|-------|
| **PR** | #37 |
| **Step reached** | Step 0 ✅, Step 1 ✅ (register + login), Step 2 ❌ |
| **Error** | `strict mode violation: locator('a[href="/brief"]') resolved to 2 elements` |
| **How far** | 2/4 steps |

```
DOM has 2x <a href="/brief" class="nav-item" data-discover="true">Brief Mode</a>
Sidebar renders twice in the DOM — one visible, one hidden off-screen
Playwright strict mode rejects click when locator resolves to 2+ elements
```

**Root cause**: The sidebar component in App.tsx renders NavLink elements that appear twice in the DOM (likely one for mobile/drawer and one for desktop). Playwright's strict mode rejects `.click()` when a locator matches multiple elements.

**Fix**: Added `.first()` to all sidebar link selectors:
```typescript
// Before
await page.locator('a[href="/brief"]').click({ force: true });
// After
await page.locator('a[href="/brief"]').first().click({ force: true });
```

---

### Attempt 10: Sidebar auto-hide — "Element is outside of the viewport"
| Field | Value |
|-------|-------|
| **PR** | #37 (deployed), then #38 |
| **Step reached** | Step 0 ✅, Step 1 ✅, Step 2 ❌ |
| **Error** | `locator.click: Element is outside of the viewport` |
| **How far** | 2/4 steps |

```
Sidebar auto-hides: isSidebarOpen starts false (App.tsx line 644)
data-sidebar-state="closed" (App.tsx line 706)
<a href="/brief"> is in DOM but positioned off-screen
Even { force: true } doesn't help — Playwright rejects clicks outside viewport
```

**Root cause**: The sidebar has an auto-hide mechanism:
- `isSidebarOpen` starts as `false` (App.tsx:644)
- `.sidebar-hot-zone` button opens sidebar on `onMouseEnter` (App.tsx:708-716)
- Sidebar auto-closes 3 seconds after mouse leaves (App.tsx:664-669)
- Even with `{ force: true }`, Playwright rejects clicks on elements positioned outside the viewport

**Fix** (PR #38 — Option A: hover before click):
```typescript
// Open sidebar via hot-zone hover
await page.locator('.sidebar-hot-zone').hover();
// Wait for link to become visible
await page.locator('a[href="/brief"]').first().waitFor({ state: 'visible', timeout: 5_000 });
// Then click
await page.locator('a[href="/brief"]').first().click();
```

---

### Attempt 11: Catalog search input — strict mode violation again
| Field | Value |
|-------|-------|
| **PR** | #38 (deployed), then #39 |
| **Step reached** | Step 0 ✅, Step 1 ✅, Step 2 ✅ (Brief Mode!), Step 3 ❌ |
| **Error** | `strict mode violation: locator('input[type="search"], input[placeholder*="ค้นหา"]') resolved to 2 elements` |
| **How far** | 3/4 steps — closest yet! |

**Root cause**: Same duplicate-element pattern as sidebar links — the catalog search input also renders twice in the DOM (same sidebar duplication issue).

**Fix** (PR #39):
```typescript
const searchInput = page.locator(
  "input[type='search'], input[placeholder*='ค้นหา']",
).first();  // ← added .first()
```

---

### Attempt 12: ✅ SUCCESS — ALL GREEN
| Field | Value |
|-------|-------|
| **Run** | `25930504099` |
| **Result** | ✅ ALL 8 jobs passed |
| **Steps passed** | 0/4, 1/4, 2/4, 3/4, **4/4** |

---

## Root Cause Summary (The 5 distinct bugs)

| # | Bug | Layer | Detected at step | PR fix |
|---|-----|-------|-----------------|--------|
| 1 | GCS root `/` returns XML bucket listing, not index.html | **Infrastructure** (GCS config) | Step 0 | #36 |
| 2 | Playwright `networkidle` + 30s timeout vs Cloud Run cold start | **Test config** (Playwright) | Step 0 | #35 |
| 3 | Sidebar NavLink renders twice in DOM → strict mode violation | **Frontend** (React component) | Step 2 | #37 |
| 4 | Sidebar auto-hide → link outside viewport → click rejected | **Frontend** (UX interaction) | Step 2 | #38 |
| 5 | Catalog search input renders twice → strict mode violation | **Frontend** (React component) | Step 3 | #39 |

---

## Infrastructure Issues Encountered (non-code)

| Issue | Impact | Resolution |
|-------|--------|------------|
| GitHub Actions minutes exhausted | CI/CD completely blocked | Self-hosted WSL2 runner (PR #31) |
| Docker Desktop `docker_data.vhdx` grows to 32 GB | C: drive fills → WSL2 crashes → runner dies | Prune images + compact VHDX |
| WSL2 `ext4.vhdx` grows to 22 GB | Same — C: drive exhaustion | Compact VHDX (saved 4.66 GB) |
| C: drive 0 GB free | WSL2 `getpwuid failed` → can't start | Clean temp + recycle bin + caches |

---

## Key Files Reference

| File | Role |
|------|------|
| `src/frontend/e2e/live-integration.spec.ts` | Playwright E2E test (all 4 steps) |
| `src/frontend/e2e/global-setup.ts` | Pre-warms Cloud Run before tests |
| `src/frontend/playwright.config.ts` | 90s timeout, domcontentloaded, conditional globalSetup |
| `src/frontend/src/App.tsx` | Sidebar auto-hide mechanism (lines 644-720) |
| `.github/workflows/ci-cd.yml` | CD pipeline with post-deploy-smoke job |

---

## Advisor Contributions

| Advisor | Contribution | Impact |
|---------|-------------|--------|
| **Claude Opus** (`invoke_claude_opus_advisor.ps1`) | Diagnosed `networkidle` timeout → recommended `domcontentloaded`, 90s global timeout, backend warmup `globalSetup` | Fixed Step 0 bootstrap reliability |
| **GPT-5.5** (`chatgpt-reviewer`) | Code review on every PR — verified logic, completeness, robustness | Quality gate on all fixes |
| **Cipher** (GLM-5.1) | Primary strict reviewer — caught issues before GPT, orchestrated all fixes | Orchestrator + primary review |

---

## Lessons Learned

1. **GCS static hosting**: The `storage.googleapis.com` endpoint does NOT respect WebsiteConfiguration for root `/`. Always use `/index.html` explicitly.
2. **Playwright + SPA**: Never use `networkidle` with Cloud Run cold starts — use `domcontentloaded` + explicit `waitFor` assertions.
3. **React duplicate elements**: If a component renders elements twice (mobile + desktop), all Playwright selectors need `.first()` to avoid strict mode violations.
4. **Sidebar auto-hide**: E2E tests must interact with the UI the same way users do — hover to open, then click. Can't skip UI state changes.
5. **VHDX bloat**: Docker WSL2 virtual disks never shrink automatically. Schedule regular `compact vdisk` maintenance.

---

*Generated by Cipher (GLM-5.1) — 2026-05-15T19:20Z*
