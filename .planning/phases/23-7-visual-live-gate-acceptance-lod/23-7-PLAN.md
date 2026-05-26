# PLAN — Phase 23.7: Visual Live Gate + Live Acceptance Fixes + LOD Compliance

**Phase:** 23.7
**Status:** PLAN (pending execution)
**Author:** Cipher (with GPT Reviewer + Claude Opus Advisor input)
**Date:** 2026-05-26
**Priority:** P0 — blocks Phase 24

---

## Pre-Implementation Notes

This plan incorporates feedback from:
- **GPT Reviewer** (5 warnings): incomplete mojibake RCA, domain-term gaming risk, premature visual gate blocking, underspecified LOD, missing evidence manifest
- **Claude Opus Advisor**: LOD audit before domain terms, 3-layer mojibake isolation, visual gate advisory-only in 23.7, spec-driven assertions, gate contract matrix, rollback plan

Key principle: **This is a "truth restoration" phase, not a feature phase.**

---

## Execution Waves

### Wave 0: Gate Contract Matrix (no code changes)
**Priority:** P0
**Effort:** 30 min
**Type:** Documentation only

Create `src/docs/testing/GATE_CONTRACT_MATRIX.md` documenting all 5 post-deploy gates:

| Gate | What It Asserts | What It Does NOT Assert | Runtime | Blocking? | Owner |
|------|----------------|------------------------|---------|-----------|-------|
| post-deploy-smoke | API health, RAG citations, brief turn | Visual rendering, file content quality | ~2 min | Yes | Backend |
| post-deploy-catalog-guard | All generators registered, no stale gaps | Generator output correctness | ~1 min | Yes | Backend |
| post-deploy-live-e2e | PDF structure, DXF structure, mojibake, font embedding | Visual layout, responsive design | ~15 min | Yes | Frontend |
| post-deploy-live-file-open | Domain terms present in every document | Document accuracy or data lineage | ~10 min | Yes | Full-stack |
| post-deploy-live-visual | Console errors, overflow, blank canvas on 3 viewports | Pixel-perfect rendering, cross-browser | ~8 min | Advisory (23.7), Blocking (23.8+) | Frontend |

**Verification:** File exists with complete matrix.

---

### Wave 1: Mojibake RCA — Three-Layer Isolation
**Priority:** P0
**Effort:** 2-3 hours
**Type:** Diagnostic + Fix

#### Step 1.1: L1 — Source literal inspection
```bash
# Check if Python source file itself has encoding issues
py -3 -c "
with open('src/backend/app/services/generators/owner_summary_generator.py', 'rb') as f:
    data = f.read()
# Check for BOM, encoding markers
print('BOM:', data[:3])
# Find Thai text lines
for i, line in enumerate(data.split(b'\n'), 1):
    if b'\\xe0' in line or b'\\xe0\\xb8' in line:
        print(f'Line {i}: {line[:120]}')"
```

Expected: Thai literals are valid UTF-8 in source.

#### Step 1.2: L2 — Runtime in-memory check
Add temporary logging to `owner_summary_generator.py`:
```python
# Before doc.build()
import sys
thai_strings = [
    "สถาปัตยกรรม", "ไฟฟ้า", "สุขาภิบาล", "โครงสร้าง",
    "รายงานนี้สร้างโดยอัตโนมัติ",
]
for s in thai_strings:
    logger.info("thai_literal_check", extra={
        "string": s,
        "len": len(s),
        "utf8_bytes": s.encode("utf-8").hex(),
        "roundtrip": s == s.encode("utf-8").decode("utf-8"),
    })
```

Run generator locally and check logs.

#### Step 1.3: L3 — Extracted PDF text check
```python
# Use pdfplumber or pypdf to extract text from generated PDF
import pdfplumber  # or pypdf
with pdfplumber.open("test_owner_summary.pdf") as pdf:
    for page in pdf.pages:
        text = page.extract_text()
        # Check for \u00c3 pattern in extracted text
        if "\u00c3" in text:
            print("DOUBLE ENCODING DETECTED")
        # Check if Thai chars survive
        if any(c in text for c in "สถาปัตย"):
            print("THAI CHARS SURVIVED EXTRACTION")
```

#### Step 1.4: Root Cause Classification

| Finding | Root Cause | Fix |
|---------|-----------|-----|
| L1 corrupt | Source encoding bug | Fix source file encoding |
| L2 corrupt | Runtime coercion | Fix encoding boundary in generator |
| L2 OK, L3 corrupt (visual OK) | Font CMap/subsetting issue | Fix font registration or CID map |
| L2 OK, L3 corrupt (visual broken) | Double-encoding at writer boundary | Fix PDF writer encoding config |
| L3 OK, test false positive | Test regex matches valid Thai UTF-8 in binary read | Fix test to use proper text extraction |

**Most likely per Opus:** Font subsetting without proper ToUnicode CMap — renders correctly but text extraction produces mojibake.

#### Step 1.5: Fix + Regression Protection

After root cause confirmed:
1. Apply minimal fix to correct layer
2. Add byte-level golden test for Thai chars in OWNER-SUMMARY PDF
3. Add unit test: generate OWNER-SUMMARY → extract text → assert Thai chars present and correct
4. Do NOT patch strings without knowing the layer

**Rollback plan:** If fix changes PDF bytes for all generators, re-baseline golden tests. Old documents remain stable (not regenerated). Only new generations use fixed encoding.

**Verification:** Post-deploy live-e2e passes mojibake check.

---

### Wave 2: LOD Compliance Audit (read-only)
**Priority:** P0
**Effort:** 2-3 hours
**Type:** Audit + Data Model

#### Step 2.1: Declare LOD data model

Add to each generator or registry:

```python
@dataclass
class GeneratorLODProfile:
    code: str  # e.g., "OWNER-SUMMARY"
    lod_level: int  # 200 or 300
    lod_completeness: str  # "complete", "partial", "needs_data"
    lod_notes: str  # Human-readable explanation
    missing_terms_if_preliminary: list[str]  # Terms expected at LOD 300 but not yet present
```

#### Step 2.2: Audit all 24 generators

For each generator, classify:

| Status | Meaning |
|--------|---------|
| `verified` | LOD 300, all domain terms present, construction-grade |
| `preliminary` | LOD 200, schematic output, PRELIMINARY watermark, honest about limitations |
| `needs_data` | Generator exists but cannot produce meaningful output without more spec_json data |

Output: `src/docs/testing/LOD_AUDIT_MATRIX.md`

#### Step 2.3: Sync lod_level

Check `ProjectSpec.lod_level` vs `spec_json.lod_level`:
- If mismatch → decide which is source of truth and sync
- Source of truth: `ProjectSpec.lod_level` (DB model)

**Verification:** LOD audit matrix complete, lod_level synchronized.

---

### Wave 3: Domain Terms Remediation (spec-driven)
**Priority:** P0
**Effort:** 4-6 hours
**Type:** Code fixes
**Depends on:** Wave 2 (LOD audit informs which generators need real fix vs honest preliminary status)

#### Principle
**Terms must derive from `spec_json` / `ProjectSpec` data, NOT hardcoded labels.**

#### Step 3.1: For each of 11 failing generators

Based on LOD audit:

**If generator is LOD 200 / `preliminary`:**
- Ensure missing terms are listed in `missing_terms_if_preliminary`
- Ensure PRELIMINARY watermark is present
- Ensure test marks this as `@preliminary` (expected gap, not a bug)
- Do NOT add hardcoded fake terms

**If generator is LOD 300 / `verified`:**
- Fix generator to include real domain terms from spec_json data
- Add terms to section headers, table content, or labels using real data

#### Step 3.2: Specific generator fixes

| Generator | Missing Term | Fix Strategy (spec-driven) |
|-----------|-------------|---------------------------|
| OWNER-SUMMARY | bedroom | Include `rooms` list from `calc_results.architecture.rooms` → names containing "bedroom" |
| STR-CALC | tbc | Include material spec from `calc_results.civil` → "TBC" (timber/brick/concrete) designation |
| PUMP-CALC | capacity | Include `calc_results.sanitary.pump_capacity` or `spec_json.sanitary.pump.flow_rate_lps` |
| SLD | mccb | Include electrical `calc_results.electrical.protection_devices` → MCCB listing |
| PIPE-LAYOUT | soil | Include `spec_json.sanitary.pipe_types` → "soil" pipe designation |
| AUTOLISP | command | Include actual AutoLISP `(command ...)` expressions from generator output |
| A6 (section) | FFL | Include `spec_json.architecture.finish_levels` → "FFL" Finished Floor Level |
| A7 (roof plan) | ridge | Include `calc_results.architecture.roof` → "ridge" from geometry |
| C4 (foundation) | F1/footing | Include `calc_results.civil.foundations` → footing schedule "F1" |
| X3 (site plan) | lot/site | Include `spec_json.site.lot_number` or site boundary data |
| X2 (validation) | A3 | Include reference to "A3" drawing code in cross-reference table |

#### Step 3.3: Update file-open tests to be spec-driven

Instead of hardcoded term lists, tests should:
1. Read the same `spec_json` used by generators
2. Extract canonical domain terms from spec
3. Assert those specific terms appear in generated output

**Verification:** Post-deploy file-open tests pass with real data-derived terms.

---

### Wave 4: Visual Live Gate (advisory-only)
**Priority:** P1
**Effort:** 4-6 hours
**Type:** New infrastructure
**Blocking:** NO — advisory in 23.7, promote to blocking in 23.8+

#### Step 4.1: Update playwright.config.ts

```ts
const isLive = process.env.SCAFFOLD_LIVE_E2E === "1";
const isVisualGate = process.env.SCAFFOLD_VISUAL_LIVE_GATE === "1";

// Add to projects array:
{
  name: "visual-desktop",
  use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
  testMatch: "**/live-visual.spec.ts",
},
{
  name: "visual-tablet",
  use: { ...devices["iPad Pro 11"], viewport: { width: 768, height: 1024 } },
  testMatch: "**/live-visual.spec.ts",
},
{
  name: "visual-mobile",
  use: { ...devices["Pixel 5"], viewport: { width: 390, height: 844 } },
  testMatch: "**/live-visual.spec.ts",
},
```

Reporter per contract:
```ts
reporter: isVisualGate
  ? [
      ["list"],
      ["junit", { outputFile: "test-results/visual-junit.xml" }],
      ["json", { outputFile: "test-results/visual-results.json" }],
      ["html", { outputFolder: "playwright-report", open: "never" }],
    ]
  : process.env.CI
    ? "github"
    : "list",
```

#### Step 4.2: Create live-visual.spec.ts

Per SCAFFOLD_VISUAL_LIVE_GATE.md §5:
- Read `LIVE_FRONTEND_URL` + `LIVE_API_URL` (fail if missing)
- Real auth flow (same as live-integration.spec.ts)
- Capture console errors + page errors before navigation
- Assert empty at end of each test
- `assertNoHorizontalOverflow()` helper
- Canvas nonblank check (pixel sampling or DOM-presence)
- Screenshot evidence for every page × viewport

Pages to cover:
1. Login/register → auth form visible
2. Project/brief → input usable
3. Brief conversation → response area no overlap
4. Canvas → nonblank, no overflow
5. Documents → cards visible, download reachable

#### Step 4.3: Create JUnit skip guard

`scratch/governance/assert_playwright_junit_no_skips.js`:
- Parse `test-results/visual-junit.xml`
- Fail if total tests = 0, skipped > 0, or file missing

#### Step 4.4: Add CD job `post-deploy-live-visual`

In `.github/workflows/ci-cd.yml`:
- Runs after deploy, parallel to existing post-deploy jobs
- Sets `SCAFFOLD_LIVE_E2E=1`, `SCAFFOLD_VISUAL_LIVE_GATE=1`
- Uploads artifacts with `if: always()`

**DO NOT add to `post-deploy-live-gate.needs` in 23.7.**
Add `continue-on-error: true` for advisory mode.
Wire into blocking gate only after 2 weeks of stable runs (Phase 23.8+).

#### Step 4.5: Evidence directory

Create `src/frontend/e2e/evidence/live-visual/` with:
- `visual-verdict.json`
- `console-errors.json`
- `screenshots/`

**Verification:** CD run includes visual job, passes on all 3 viewports (advisory).

---

### Wave 5: Review Packet + Final Integration
**Priority:** P0
**Effort:** 1-2 hours
**Type:** Documentation

#### Step 5.1: Review packet per REVIEW_PACKET_CONTRACT.md

Evidence manifest:
- Mojibake RCA writeup (3-layer findings)
- Sample before/after OWNER-SUMMARY PDFs
- LOD audit matrix (CSV + markdown)
- Domain-term fix evidence (spec_json → generator → PDF text extraction)
- Visual gate dry-run report with flake stats
- Gate contract matrix
- All CD job logs (smoke, catalog-guard, live-e2e, file-open, live-visual)
- Rollback plan documentation

#### Step 5.2: Self-audit checks

```powershell
# Visual gate infrastructure
rg -n "post-deploy-live-visual|SCAFFOLD_VISUAL_LIVE_GATE|live-visual.spec" .github/workflows src/frontend

# Playwright projects
rg -n "visual-desktop|visual-tablet|visual-mobile|chromium" src/frontend/playwright.config.ts

# No page.route() in visual spec
rg -n "page\.route\(" src/frontend/e2e/live-visual.spec.ts

# No skip in visual spec
rg -n "skip\(|test\.skip|describe\.skip" src/frontend/e2e/live-visual.spec.ts

# No hardcoded Helvetica/Courier in generators
rg -n '"Helvetica"' src/backend/app/services/generators/
rg -n '"Courier"' src/backend/app/services/generators/

# Font registration check
rg -n "get_pdf_font_name" src/backend/app/services/generators/
```

**Verification:** All self-audit checks pass, review packet complete.

---

## Execution Order Summary

```
Wave 0: Gate Contract Matrix (documentation)
   ↓
Wave 1: Mojibake RCA + Fix (highest urgency, binary, reproducible)
   ↓
Wave 2: LOD Compliance Audit (informs domain-term work)
   ↓
Wave 3: Domain Terms Remediation (spec-driven, informed by Wave 2)
   ↓
Wave 4: Visual Live Gate (advisory-only, not blocking)
   ↓
Wave 5: Review Packet + Final Integration
```

## Risk Register

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|-----------|
| Mojibake is font CMap issue affecting all generators | Medium | High | Fix at font registration layer, re-baseline all golden tests |
| Visual gate flakes on CI runner font differences | High | Medium | Advisory-only in 23.7, measure for 2 weeks before blocking |
| Domain term fixes require spec_json fields that don't exist | Medium | Medium | Mark as `needs_data` in LOD audit, don't fake it |
| PDF byte changes break downstream golden tests | Low | High | Re-baseline in same commit, document in rollback plan |
| Self-hosted runner Playwright browser install fails | Low | Medium | Pin Playwright version, cache browser binaries |

## Acceptance Checklist

- [ ] Wave 0: Gate contract matrix documented
- [ ] Wave 1: Mojibake RCA complete with 3-layer evidence, fix applied, live-e2e passes
- [ ] Wave 2: LOD audit matrix complete for all 24 generators, lod_level synced
- [ ] Wave 3: All 11 domain-term failures resolved (real data or honest preliminary status)
- [ ] Wave 4: Visual gate runs advisory in CD, 3 viewports pass
- [ ] Wave 5: Review packet complete with evidence manifest
- [ ] `post-deploy-smoke` still passes
- [ ] `post-deploy-catalog-guard` still passes
- [ ] No hardcoded Helvetica/Courier in any generator
- [ ] No `page.route()` in live-visual.spec.ts
- [ ] No skip patterns in live-visual.spec.ts
