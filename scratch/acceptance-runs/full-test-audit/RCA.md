# Full Test Audit — RCA Report (Updated)

**Date:** 2026-05-20
**HEAD:** 841c71a
**CI run:** 26158184643 (SUCCESS 11/11)
**CD run:** 26158774222 (SUCCESS 9/9)

---

## Test Results Summary

| Suite | Total | Passed | Failed | Skipped | Runner |
|-------|-------|--------|--------|---------|--------|
| CD backend tests | 1116 | 1116 | 0 | 4 xfail | pytest (CD) |
| CD frontend tests | 21 | 21 | 0 | 0 | vitest |
| Frontend lint + build | — | clean | 0 | — | ESLint + Vite |
| Live frontend smoke | 3 | 3 | 0 | 0 | pytest |
| Live post-deploy brief | 2 | 2 | 0 | 0 | pytest |
| Live post-deploy integration | 3 | 3 | 0 | 0 | pytest |
| Live post-deploy RAG auth | 3 | 3 | 0 | 0 | pytest |
| **Live artifact smoke** | 1 | **0** | **1** | 0 | pytest |
| **Live frontend E2E** | 1 | **0** | **1** | 0 | Playwright |
| Frontend E2E local | 4 | 4 | 0 | 0 | Playwright |
| **TOTAL** | | | **2 FAILED** | | |

---

## ISOLATION TEST — Proven Root Cause

### Test: Brief via PowerShell UTF-8 (known-good encoding)
**Input:** `"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตรวา"`

**Result:**
```
floor_count: 2          ✅ extracted
bedroom_count: 3        ✅ extracted  
bathroom_count: 2       ✅ extracted
budget_million_thb: 2.5 ✅ extracted
land_area_sqw: 50.0     ✅ extracted
occupant_count: _missing ❌
parking_count: _missing  ❌
front_orientation: _missing ❌
spec_generated: False
```

### Conclusions (EVIDENCE-BASED)

**C1: Server-side NLP extraction WORKS for Thai** — when Thai text arrives intact via proper UTF-8 encoding, the NLP pipeline extracts core fields correctly. This is NOT a product bug in the NLP pipeline.

**C2: httpx on Windows corrupts Thai text** — `httpx.AsyncClient` on Windows Python sends Thai characters as `????` in JSON body, causing NLP to receive garbage input and return all `_missing`. This is a CLIENT-SIDE encoding issue in test code.

**C3: `spec_generated=False` because 3 critical fields are missing** — `_CRITICAL_READY_FIELDS` requires `occupant_count`, `front_orientation`, and `land_area_sqw`. The brief input `"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตรวา"` does NOT contain orientation or occupant count, so these legitimately remain unresolved.

**C4: `response_text` is mojibake** — Thai text in the response shows as garbled characters (e.g., `¡ÃÐ¤ÓÂèÍÂ brief`). This is a SERVER-SIDE encoding issue in the Cloud Run response pipeline, NOT client-side.

---

## FAILURE 1: Live Artifact Smoke — DUAL ROOT CAUSE

### Root Cause A: httpx Thai encoding on Windows (TEST CODE)
- httpx on Windows corrupts Thai → NLP receives `????` → all mapping `_missing`
- **Evidence:** Same brief via PowerShell UTF-8 returns extracted values
- **Layer:** Test client code
- **Fix:** Configure httpx to use UTF-8 encoding explicitly, or use `content=bytes` with `charset=utf-8`

### Root Cause B: Incomplete brief input (TEST FIXTURE)
- Golden brief `"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตร.ว."` is missing:
  - `occupant_count` (e.g., "อยู่ 4 คน")
  - `front_orientation` (e.g., "หันหน้าทิศเหนือ")
  - `parking_count` (e.g., "จอดรถ 1 คัน")
- These are in `_CRITICAL_READY_FIELDS` → `state.is_ready = False` → no spec generated
- **Layer:** Test fixture (golden brief text)
- **Fix:** Expand golden brief to include ALL critical fields: "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน"

### Root Cause C: Server-side response_text mojibake (PRODUCT CODE)
- `response_text` contains garbled Thai text in Cloud Run response
- **Evidence:** PowerShell UTF-8 request shows garbled `response_text` despite correct extraction
- **Layer:** Backend response encoding
- **Blast radius:** Affects all Thai text in brief responses, but does NOT affect structured data (mapping fields are correct)
- **Fix:** Investigate response encoding chain: `_compose_response_text()` → FastAPI JSON serialization → Cloud Run response

---

## FAILURE 2: Live E2E — Missing Project Step (TEST CODE)

### Root Cause: E2E test doesn't create project before navigating to /brief
- After Wave 3 removed `projects.items[0]` fallback, BriefChat shows "ยังไม่มีโปรเจกต์" without a project
- **Evidence:** Page snapshot shows `region "ยังไม่มีโปรเจกต์"` instead of textarea
- **Layer:** E2E test fixture
- **Fix:** Add project creation step via API between registration and brief navigation
- **Correctness:** This is a TEST FIX, not a product bug — the product behavior is correct per Wave 3 requirement R14/R15

---

## RAG Status

| Metric | Value | Status |
|--------|-------|--------|
| source_count | 18 | OK |
| chunk_count | 53 | OK |
| embedded_chunk_count | 0 | NEEDS_SETUP |
| vector_ready | false | NEEDS_SETUP |
| keyword search (Thai UTF-8) | 5 hits | WORKS |
| keyword search (English) | 5 hits | WORKS |
| vector search (google) | 503 | NOT CONFIGURED |

**Classification:** Pre-existing configuration gap. Not blocking for Wave 1-4 acceptance.

---

## Fix Plan — Ordered Sub-Problems

### SP1: Fix httpx Thai encoding in test code [TEST CODE, BLOCKING]
**File:** `scratch/test_live_artifact_smoke.py`
**Change:** Send Thai text as UTF-8 bytes with `content-type: application/json; charset=utf-8`
**Scope:** ~10 lines
**Blast radius:** Only affects test code
**Verification:** Rerun `test_live_artifact_smoke.py` and confirm NLP extraction works

### SP2: Expand golden brief to include all critical fields [TEST FIXTURE, BLOCKING]
**Files:** `scratch/test_live_artifact_smoke.py`, `src/backend/tests/fixtures/canonical_brief.json`
**Change:** Add "อยู่ 4 คน จอดรถ 1 คัน หันหน้าทิศเหนือ" to golden brief text
**Scope:** ~5 lines
**Blast radius:** Only affects test fixtures
**Verification:** Confirm `spec_generated=True` and `spec_id` is populated

### SP3: Fix E2E test — add project creation [TEST CODE, BLOCKING]
**File:** `src/frontend/e2e/live-integration.spec.ts`
**Change:** After registration, create a project via API before navigating to /brief
**Scope:** ~20 lines
**Blast radius:** Only affects E2E test
**Verification:** Rerun live E2E and confirm textarea is visible

### SP4: Fix server-side response_text mojibake [PRODUCT CODE, HIGH]
**Files:** `src/backend/app/api/brief.py` → `_compose_response_text()`
**Change:** Ensure response text is UTF-8 encoded in FastAPI JSONResponse
**Scope:** Investigation needed (~1 hour), fix likely ~5-10 lines
**Blast radius:** Affects all Thai text in brief responses, but does NOT affect structured data
**Verification:** Submit brief via PowerShell, confirm `response_text` is readable Thai

### SP5: RAG vector setup [CONFIGURATION, DEFERRED]
**Scope:** Set up Google embedding API key in Cloud Run secrets, run embedding job
**Classification:** Deferred — not blocking Wave 1-4 acceptance
**Required:** `GOOGLE_API_KEY` or `GOOGLE_EMBEDDING_API_KEY` secret in Cloud Run

---

## Pre-existing vs Regression

| Issue | Pre-existing | Regression | Evidence |
|-------|-------------|------------|----------|
| SP1: httpx Thai encoding | YES | NO | PowerShell UTF-8 works, httpx doesn't |
| SP2: Incomplete golden brief | YES | NO | Brief never had all critical fields |
| SP3: E2E missing project | Partially | YES | Wave 3 removed fallback, test not updated |
| SP4: Response mojibake | YES | NO | Pre-existing Cloud Run encoding issue |
| SP5: RAG vector not configured | YES | NO | Never configured |

**The ONLY Wave 1-4 regression is SP3** (E2E test not updated for no-fallback behavior). All other issues are pre-existing.
