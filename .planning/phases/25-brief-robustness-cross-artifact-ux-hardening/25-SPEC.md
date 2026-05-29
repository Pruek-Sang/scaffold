# Phase 25 — SPEC: Brief Robustness + Cross-Artifact Consistency + UX Hardening

**Phase:** 25
**Status:** PLANNED
**Depends on:** Phase 24 complete (all 5 post-deploy gates GREEN)
**Created:** 2026-05-29
**Owner:** Cipher

---

## 1. Problem Statement

Phase 24 proved that SCAFFOLD can:
- Create a project through UI
- Navigate to Brief
- Send a golden brief and get a real response with spec, mapping, citations
- Generate documents (PDF, XLSX, DXF) that open correctly
- Pass visual gate on all viewports

But Phase 24 does NOT prove:
1. The system handles incomplete, typo, or partially-forgotten briefs gracefully
2. Unresolved or inferred fields are visible to the user (not silently guessed)
3. All generated documents agree on the same numbers (one-house source of truth)

The most expensive bug class (per SCAFFOLD_CAD_QUALITY_GATE.md §9) is:
> PDF says 4000, DXF says 3850, source says 4100

This phase closes that gap incrementally.

---

## 2. Scope

### In Scope
- **Wave A:** Prompt robustness — 3 new live E2E scenarios (incomplete, typo, partial-forgot)
- **Wave B:** `!` Tooltip UX — source status visibility for unresolved/inferred fields
- **Wave C:** Shallow-to-medium cross-artifact consistency — normalized BOQ PDF/XLSX comparison and DXF dim_source_map verification
- **Wave D:** Deep CAD/PDF/DXF shared `dim_id` traceability — source map → DXF XDATA → PDF dimension label/metadata → parser verdict

### Non-Goals
- Big-bang refactor of generators
- Exact wording matching on assistant responses
- Layout/format 1:1 matching between PDF and XLSX
- A single all-subsystem rewrite. Full CAD/PDF/DXF `dim_id` traceability IS in scope, but must be reached through staged regression-safe commits.

---

## 3. Wave A — Prompt Robustness

### 3.1 Scenarios

| ID | Input | Expected Behavior |
|----|-------|-------------------|
| A-TYPO | Brief with Thai typos (e.g., "สร้างบาน 2 ช้น") | System catches main intent or asks politely; no crash; no hallucination |
| A-INCOMPLETE | "อยากสร้างบ้านสองชั้น" (no rooms, no land, no budget) | System asks follow-up OR generates draft with unresolved/preliminary fields; no fake critical values |
| A-PARTIAL | Has floors+rooms but forgot land area and budget | System generates draft as preliminary; missing fields clearly marked |

### 3.2 Behavior Contract

Tests assert behavior contracts, NOT exact wording:
- Response exists and is readable
- `spec_generated` is true OR `unresolved_fields` is non-empty
- If `spec_generated=true`, mapping values are plausible
- If spec is preliminary, `source_status` or equivalent marks exist
- No critical console errors
- Assistant message renders on UI

### 3.3 Regression Guard

Before any Wave A code change, verify:
- Chat route `/projects/:id/brief` opens
- Composer (textarea + send button) visible and enabled
- Network POST to `/brief/projects/:id/turns` works
- Response contains `project_id`, `response_text`
- User bubble + assistant bubble render on UI
- Existing golden brief test passes unchanged

---

## 4. Wave B — Source Status / `!` Tooltip UX

### 4.1 Backend Contract

Brief response should include per-field status where supported:
- `source_status`: `verified` | `preliminary` | `needs_data` | `inferred`
- If field was derived from user input → `verified`
- If field was inferred from defaults/heuristics → `inferred` or `preliminary`
- If field is missing and critical → `needs_data`

### 4.2 Frontend UX

- `!` icon appears next to unresolved/inferred fields
- Icon is focusable (keyboard accessible)
- Has `aria-label` describing the field status
- Tooltip on hover/focus explains: "This value was inferred / missing / needs confirmation"
- Works on mobile viewport

### 4.3 Test

- Send incomplete brief via live E2E
- Assert at least one `!` tooltip appears
- Assert tooltip has accessible label
- Assert tooltip content is readable

---

## 5. Wave C — Cross-Artifact Consistency

### 5.1 BOQ PDF vs BOQ XLSX

Compare normalized rows:
- Extract rows from BOQ XLSX (openpyxl)
- Extract text/tables from BOQ PDF (pypdf)
- Normalize: item_code, description, unit, quantity, amount, total
- Assert equivalent rows match

Tolerance policy:
- `4,100` vs `4100` → PASS (formatting difference)
- `4.10 m` vs `4100 mm` → PASS (unit conversion)
- Rounding within 0.5% → PASS
- Different quantity or wrong item code → FAIL

### 5.2 DXF Dimensions vs Source Map

- Read `dim_source_map` entries
- Parse DXF DIMENSION entities
- Compare `expected_mm` vs DXF measurement
- Must agree within `tolerance_mm`

### 5.3 Cross-Artifact Drift Detection

- If any pair (source vs DXF, source vs PDF, PDF vs XLSX) disagrees beyond tolerance → FAIL
- Record exact dim_id / item_code that drifts
- Do NOT fail on formatting differences

---

## 6. Wave D — Deep CAD/PDF/DXF Shared `dim_id` Traceability

Wave D is the final Phase 25 target, not a future-phase deferral. It implements
the deep path described in `SCAFFOLD_CAD_QUALITY_GATE.md` §9 while preserving
zero regression in the existing live chat/document/export gates.

### 6.1 Source Map Contract

Generation must emit `dim_source_map` during artifact generation, not reconstruct
it post-hoc. Each acceptance dimension entry must include:

- `dim_id` — stable key such as `A1-F1-OVR-X`
- `source` — source path such as `building.floor[1].footprint.width_mm`
- `expected_mm`
- `tolerance_mm`
- `source_status` — honest status (`verified`, `preliminary`, `needs_data`)
- `artifact_refs` where available (DXF entity handle, PDF label reference)

### 6.2 DXF Contract

- Every acceptance DXF DIMENSION must carry SCAFFOLD XDATA with the same `dim_id`
- Parser must locate DIMENSION entities by `dim_id`
- Parser must compare DXF measurement to `dim_source_map.expected_mm`
- Out-of-tolerance drift is a FAIL, not a warning
- `source_status="verified"` is allowed only when the source is real and parser-proven

### 6.3 PDF Contract

- PDF drawing labels must be traceable to the same `dim_id` where supported
- Acceptable trace mechanisms:
  - visible dim_id-adjacent label token in generated drawing text,
  - embedded metadata/annotation keyed by `dim_id`, or
  - deterministic label mapping emitted in an evidence JSON referenced by the export manifest
- Parser/verdict must join PDF label value to the same `dim_id` and compare it to DXF/source values

### 6.4 Parser / Verdict Contract

The cross-artifact verifier must join:

```text
source/dim_source_map.expected_mm
  ↔ DXF DIMENSION XDATA dim_id measurement
  ↔ PDF label/metadata dim_id value
```

Verdict behavior:
- PASS: all three agree within tolerance
- FAIL: any pair disagrees beyond tolerance
- NEEDS_DATA: required source is absent and honestly marked as such
- FAIL_CONTRACT: artifact claims `verified` without source + parser proof

### 6.5 Regression-Zero Policy

Wave D must not break any previously accepted user-facing behavior:

- Existing golden brief live E2E remains unchanged and passing
- Incomplete/typo/partial-forgot scenarios remain passing
- Chat route, composer, send button, backend response, assistant message all remain passing
- BOQ PDF/XLSX normalized comparison remains passing
- All 5 post-deploy gates remain GREEN after each Wave D slice

If a Wave D slice breaks existing chat, visual, file-open, or live-e2e behavior,
stop and fix the regression before continuing. Do not proceed to the next slice.

---

## 7. Execution Policy

1. Wave A first — test-only initially, no generator changes
2. CI → CD → all 5 post-deploy gates GREEN → proceed
3. Wave B — add backend status + frontend tooltip
4. CI → CD → all 5 post-deploy gates GREEN → proceed
5. Wave C — add normalized comparisons
6. CI → CD → all 5 post-deploy gates GREEN → proceed
7. Wave D — implement shared dim_id traceability in small slices:
   1. source map schema and local parser guard
   2. DXF XDATA dim_id emission + parser check
   3. PDF trace mechanism + parser check
   4. source ↔ DXF ↔ PDF verdict in live/file-open gate
8. CI → CD → all 5 post-deploy gates GREEN after each Wave D slice → done

Each wave is a separate commit chain. No big-bang refactor.

---

## 8. Acceptance Criteria

- [ ] 3 new live E2E scenarios pass (incomplete, typo, partial-forgot)
- [ ] Existing golden brief test unchanged and passing
- [ ] `!` tooltip visible on unresolved fields after incomplete prompt
- [ ] Tooltip accessible (aria-label, hover, focus)
- [ ] BOQ PDF normalized rows match BOQ XLSX normalized rows
- [ ] DXF dimensions match dim_source_map within tolerance
- [ ] PDF drawing dimension labels/metadata trace to the same `dim_id` as source map and DXF where supported
- [ ] Cross-artifact verifier joins source ↔ DXF ↔ PDF by shared `dim_id`
- [ ] Any source/PDF/DXF dimension drift beyond tolerance fails with exact `dim_id`
- [ ] No artifact claims `source_status="verified"` without real source + parser proof
- [ ] All 5 post-deploy gates GREEN after each wave and each Wave D slice
- [ ] No existing test deleted or weakened
- [ ] Review packet produced
