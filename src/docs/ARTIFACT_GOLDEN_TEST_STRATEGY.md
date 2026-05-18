# SCAFFOLD — Unified Artifact Golden Test + Dynamic Preview Strategy

> **Version:** 1.1  
> **Date:** 2026-05-16  
> **Status:** REVISED — Multi-Agent Consensus Applied  
> **Author:** Cipher (GLM-5.1)  
> **Consensus Agents:** Claude Opus (CONCERNS→PASS path), Copilot (CONCERNS→PASS path)  
> **Scope:** Merges (A) Artifact Validation Architecture + (B) Dynamic Preview Coverage Gaps  
> **Revision Note:** v1.1 incorporates all Claude Opus + Copilot consensus feedback (§11)  

---

## 0. Executive Summary

SCAFFOLD มีเอกสาร spec ระดับ STRONG และ CD ที่เขียวทุก job แต่ยังขาด **executable golden artifact harness** ที่พิสูจน์ว่า output ถูกจริง และ **dynamic preview test suite** ที่พิสูจน์ว่า UI เปลี่ยนตามบทสนทนาถูกต้อง

เอกสารนี้รวมสองแผนเข้าด้วยกัน:
1. **Artifact Golden Test Architecture** — สร้าง Canonical Artifact IR → generate → validate
2. **Dynamic Preview Coverage** — สร้าง test ครอบคลุมทุก behavior ที่ขาด

**หลักเด็ดขาด:** เข้มกว่านี้ได้ แต่ห้ามลด spec การ test ทุกกรณี

---

## 1. Current State Assessment

### 1.1 สิ่งที่มีอยู่แล้ว (PASS)

| Category | Status | Evidence |
|----------|--------|----------|
| RAG Golden Cases | ✅ 20 cases | `golden_test_cases.yaml` + `test_golden_eval_runner.py` |
| Generator Format Tests | ✅ 10 generators | `test_generators.py` — magic bytes + headers |
| Export Service Integration | ✅ 5 tests | `test_export_service.py` — BYTEA round-trip |
| Live Wave 1D Smoke | ✅ Schema + NLP + RAG | `test_wave1d_smoke.py` |
| Live Wave 2/3 Package | ✅ Signoff + RBAC | `test_wave_2_3_live.py` |
| BriefChat Unit Tests | ✅ 5 tests | `BriefChat.test.tsx` — send, conversation_id, error, property, correction |
| E2E Playwright | ✅ 4 steps | `live-integration.spec.ts` — login, brief, catalog |
| NLP Pipeline Tests | ✅ 3 suites | `test_conversation_state.py`, `test_nlp_negative.py`, `test_nlp_e2e.py` |
| Calculator Tests | ✅ 5 suites | wire sizer, voltage drop, solar, sanitary, RCD |
| DB Migration Tests | ✅ 7+ suites | Wave 0–6, discipline, ops security, catalog/price |
| Brief Fix Tests | ✅ 720 lines | `test_brief_fixes.py` — budget false positive, multi-turn correction, RAG citations |

### 1.2 สิ่งที่ขาด (GAPS — Must Fill)

#### Gap A: Artifact Validation

| Gap | Severity | Description |
|-----|----------|-------------|
| No Artifact IR schema | CRITICAL | ไม่มี canonical intermediate representation — renderer แต่ละตัวคิดเอง |
| No DXF geometry validator | CRITICAL | `test_generators.py` เช็คแค่ `"SECTION"` ใน bytes — ไม่เช็ค layers/blocks/coordinates/XDATA/wall closure |
| No BIM inventory validator | CRITICAL | ไม่มี test เช็ค room/component completeness, ID uniqueness, host validation |
| No XLSX cell-level validator | HIGH | เช็คแค่ magic bytes `PK\x03\x04` — ไม่เช็ค sheet/header/cell/formula/total |
| No PDF content validator | HIGH | เช็คแค่ `%PDF` magic — ไม่เช็ค PDF/A, text extraction, metadata, table data |
| No load table golden test | HIGH | calculator tests มีแล้ว แต่ไม่มี end-to-end golden load table → BOQ → XLSX chain |
| No cross-artifact consistency | CRITICAL | ไม่มี test ว่า BIM count = DXF count = BOQ count = PDF table count |
| No golden dataset | HIGH | `tests/golden/` directory ไม่มี — ต้องสร้าง expected artifacts |

#### Gap B: Dynamic Preview

| Gap | Severity | Description |
|-----|----------|-------------|
| Initial empty state | CRITICAL | ไม่มี test ว่า preview/image ต้อง **ไม่มี** ก่อน chat |
| First turn generates preview | CRITICAL | ไม่มี test ว่า preview โผล่หลัง brief turn |
| Multi-turn preview change | CRITICAL | ไม่มี test ว่า preview hash/version เปลี่ยนหลังแก้ค่า |
| Value update on UI | HIGH | correction flow มีใน backend แต่ frontend test ไม่ assert UI value |
| API error fallback | HIGH | error bubble test มี แต่ไม่เช็ค stale preview protection |
| Multi-conversation isolation | HIGH | conversation_id test มี แต่ไม่เช็ค preview/state แยก |
| Preview ↔ Artifact IR link | HIGH | ไม่มี test ว่า preview hash = artifact IR version |
| PreviewPanel not connected | CRITICAL | `BriefModePage.tsx` มี PreviewPanel แต่ `/brief` route ใช้ `BriefChat` (no preview) |

---

## 2. Architecture: Compute Once → Render Many → Validate Many

### 2.1 Canonical Artifact IR (CAIR)

```
Brief / RAG / NLP Pipeline
         ↓
   BriefIR (Requirement JSON)
         ↓
   Canonical Artifact IR (CAIR)
   ├── spatial_ir: rooms, walls, coordinates, openings, floor plans
   ├── component_ir: BIM objects, IDs, source, confidence, room assignments
   ├── load_ir: load table, formulas, audit trail, discipline breakdown
   ├── boq_ir: quantities, units, unit prices, section totals
   ├── report_ir: sections, references, compliance notes, sign-off data
   └── engineering_ir: floor-to-floor, ceiling height, wall thickness, structural params
         ↓
   Renderers (one per artifact format)
   ├── DXF Renderer → .dxf
   ├── BIM JSON Renderer → .json (IFC-ready)
   ├── XLSX Renderer → .xlsx (BOQ schedules)
   ├── PDF Renderer → .pdf (reports)
   ├── LSP Renderer → .lsp (AutoLISP scripts)
   └── Canvas Renderer → preview image/SVG
         ↓
   Golden Validators (one per artifact + cross-artifact)
```

### 2.2 Key Invariants

1. **Single Source of Truth:** ทุก renderer รับ input จาก CAIR เดียวกัน — ห้ามคำนวณซ้ำ
2. **Deterministic Generation:** seed, UUID namespace, fixed clock → same CAIR = same output
3. **Round-Trip Provable:** `CAIR → DXF → Parse → CAIR'` ต้อง match ภายใน tolerance
4. **Cross-Artifact Consistency:** BIM count = DXF count = BOQ count = PDF count
5. **No Mock Data in Golden Tests:** golden dataset ต้องเป็น real brief → real CAIR → real artifacts
6. **Tolerance per Artifact:** geometry ±1mm, currency ±0.01 THB, areas ±0.01 sqm

---

## 3. Golden Test Harness Design

### 3.1 Directory Structure

```
tests/golden/
├── README.md                           ← How to run + approve golden tests
├── conftest.py                         ← Shared fixtures: CAIR loader, validators
├── cases/
│   ├── thai_residential_small/
│   │   ├── input_brief.th.txt          ← "บ้าน 2 ชั้น 3 ห้องนอน งบ 2.5 ล้าน ที่ดิน 50 ตร.ว."
│   │   ├── expected_extraction.json    ← Expected NLP extraction output
│   │   ├── expected_cair.json          ← Expected Canonical Artifact IR
│   │   ├── expected_dxf_metrics.json   ← DXF: layer count, entity count, wall count, etc.
│   │   ├── expected_xlsx_metrics.json  ← XLSX: sheet names, row counts, totals
│   │   ├── expected_pdf_metrics.json   ← PDF: page count, text sections, metadata
│   │   ├── expected_bim_metrics.json   ← BIM: room count, component count per room type
│   │   └── expected_boq_metrics.json   ← BOQ: section totals, quantity counts
│   │
│   ├── condo_unit/
│   │   ├── input_brief.th.txt
│   │   └── ... (same structure)
│   │
│   ├── mixed_use_floor/
│   │   ├── input_brief.th.txt
│   │   └── ... (same structure)
│   │
│   ├── ambiguous_brief/
│   │   ├── input_brief.th.txt          ← "อยากได้บ้านสวยๆ" — should produce questions
│   │   ├── expected_questions.json     ← Must-ask questions
│   │   └── expected_unresolved.json    ← Fields that must remain unresolved
│   │
│   └── load_heavy/
│       ├── input_brief.th.txt          ← Full engineering brief
│       ├── expected_load_table.json    ← Complete load calculation result
│       └── ... (same structure)
│
├── validators/
│   ├── __init__.py
│   ├── dxf_validator.py                ← ezdxf-based geometry validation
│   ├── bim_validator.py                ← Component completeness + inventory
│   ├── xlsx_validator.py               ← openpyxl cell-level validation
│   ├── pdf_validator.py                ← PDF/A + text extraction + metadata
│   ├── load_validator.py               ← Load table formula + tolerance
│   ├── boq_validator.py                ← BOQ total + cross-artifact consistency
│   └── cross_artifact.py               ← BIM↔DXF↔BOQ↔PDF consistency checker
│
├── test_golden_artifacts.py            ← Parametrized: runs all cases × all validators
├── test_dxf_roundtrip.py              ← CAIR → DXF → parse → CAIR' comparison
├── test_cross_artifact_consistency.py  ← BIM=DXF=BOQ=PDF count consistency
└── approval/
    └── (empty — golden baselines approved via --approve flag)
```

### 3.2 CAIR Schema (TypeScript-style for clarity)

```typescript
interface CanonicalArtifactIR {
  // Metadata
  ir_version: "1.0";
  generator_version: string;
  seed: number;
  generated_at: string;  // ISO 8601, deterministic clock
  brief_hash: string;    // SHA-256 of input brief
  
  // Spatial
  spatial_ir: {
    floors: Array<{
      floor_number: number;
      floor_to_floor_m: number;
      rooms: Array<{
        room_id: string;        // Deterministic UUID v5
        room_type: string;      // "bedroom", "bathroom", "kitchen", etc.
        room_code: string;      // "1F-BED-01"
        area_sqm: number;
        width_m: number;
        length_m: number;
        position_x_mm: number;  // Bottom-left corner
        position_y_mm: number;
        walls: Array<{
          wall_id: string;
          start: [number, number];  // mm
          end: [number, number];    // mm
          thickness_mm: number;
          is_exterior: boolean;
          has_opening: boolean;
        }>;
        openings: Array<{
          opening_id: string;
          type: "door" | "window" | "opening";
          wall_id: string;
          position_on_wall: number;  // 0.0–1.0
          width_mm: number;
          height_mm: number;
          sill_height_mm: number;    // windows only
        }>;
      }>;
    }>;
  };
  
  // Components (BIM objects)
  component_ir: {
    components: Array<{
      component_id: string;     // Deterministic UUID v5
      object_type: string;      // "light", "switch", "outlet", "toilet", etc.
      catalog_ref: string;      // Catalog entry code
      room_id: string;          // Parent room
      floor_number: number;
      position_x_mm: number;
      position_y_mm: number;
      host_id: string | null;   // Wall ID if mounted
      source: "brief" | "template" | "default" | "ai_inferred";
      confidence: number;       // 0.0–1.0
      discipline: string;       // "arch", "elec", "plumb", "structural", "solar"
    }>;
  };
  
  // Load calculations
  load_ir: {
    loads: Array<{
      load_id: string;
      room_id: string;
      load_type: string;        // "lighting", "convenience", "ac", "dedicated"
      demand_w: number;
      circuit_phase: 1 | 3;
      notes: string;
    }>;
    circuits: Array<{
      circuit_id: string;
      circuit_label: string;
      circuit_type: string;     // "lighting", "convenience", "dedicated", "ac"
      breaker_amps: number;
      wire_size_mm2: number;
      connected_load_ids: string[];
      total_demand_w: number;
      voltage_drop_pct: number;
    }>;
    summary: {
      total_connected_w: number;
      total_demand_w: number;
      main_breaker_amps: number;
      panel_phases: number;
    };
    audit_trail: Array<{
      formula: string;
      inputs: Record<string, number>;
      result: number;
      unit: string;
      standard_ref: string;
    }>;
  };
  
  // BOQ
  boq_ir: {
    items: Array<{
      item_id: string;
      catalog_entry_id: string;
      section: string;          // "arch", "elec", "plumb", etc.
      description: string;
      quantity: number;
      unit: string;
      unit_price_thb: number;
      total_price_thb: number;
      source_calc_ids: string[]; // Links to load_ir or spatial_ir
    }>;
    section_totals: Record<string, number>;
    grand_total_thb: number;
  };
  
  // Report
  report_ir: {
    sections: Array<{
      section_id: string;
      title: string;
      discipline: string;
      content_type: "text" | "table" | "drawing_ref";
      content: string | Record<string, unknown>;
      page_number: number;
    }>;
    compliance_notes: string[];
    sign_off_data: {
      disciplines: string[];
      required_signatures: string[];
    };
    metadata: {
      ir_hash: string;
      generator_version: string;
      audit_id: string;
    };
  };
  
  // Engineering
  engineering_ir: {
    floor_to_floor_m: number;
    ceiling_height_m: number;
    wall_exterior_mm: number;
    wall_interior_mm: number;
    slab_thickness_mm: number;
    foundation_type: string;
    roof_type: string;
    structural_system: string;
  };
}
```

---

## 4. Validator Specifications

### 4.1 DXF Validator (`validators/dxf_validator.py`)

**Library:** `ezdxf`  
**Severity:** CRITICAL (biggest gap)

| Check ID | Check | What to Assert | Tolerance |
|----------|-------|-----------------|-----------|
| DXF-01 | File validity | `ezdxf.readfile()` succeeds, no audit errors | — |
| DXF-02 | Units | `$INSUNITS == 4` (millimeters) | Exact |
| DXF-03 | Layers present | All expected layers exist: `wall`, `door`, `window`, `annotation`, `electrical`, `plumbing`, `structural`, `symbol` | Exact match |
| DXF-04 | Blocks defined | All door/window/fixture/symbol blocks present | Exact match |
| DXF-05 | XDATA on entities | Critical entities have `object_id`, `type_code`, `spec_version` in XDATA | Exact match |
| DXF-06 | Entity counts | Wall/door/window/symbol count matches CAIR | Exact count |
| DXF-07 | Coordinate tolerance | All coordinates within ±1mm of CAIR | ±1mm |
| DXF-08 | Wall closure | Each room's walls form closed polygon (gap < 0.1mm) | 0.1mm |
| DXF-09 | Room polygon validity | No self-intersection, area > 0, area within ±0.01 sqm of CAIR | ±0.01 sqm |
| DXF-10 | Skew/alignment | Walls that should be orthogonal within ±0.5° | ±0.5° |
| DXF-11 | Symbol placement | Symbols inside room boundaries or on host wall | ±1mm |
| DXF-12 | No duplicate geometry | No two entities at same coordinates (±0.01mm) | 0.01mm |
| DXF-13 | Round-trip | `CAIR → DXF → Parsed IR'` diff < tolerance per field | Per-field |

### 4.2 BIM Inventory Validator (`validators/bim_validator.py`)

**Severity:** CRITICAL

| Check ID | Check | What to Assert |
|----------|-------|-----------------|
| BIM-01 | Required rooms | Rooms per brief/template present |
| BIM-02 | Required components | Components per room type template present |
| BIM-03 | ID uniqueness | No duplicate `component_id` |
| BIM-04 | Parent/child valid | Component belongs to valid room/floor/system |
| BIM-05 | Host validation | Door/window on wall, fixture in room |
| BIM-06 | Source/confidence | Every object has source + confidence score |
| BIM-07 | Unknown flag | AI-inferred objects flagged with confidence < 1.0 |
| BIM-08 | Quantity totals | Component count matches CAIR |
| BIM-09 | No duplicates | No two objects at same role+location |
| BIM-10 | Cross-artifact | BIM count = DXF symbol count = BOQ line items |

#### Room Template Requirements (per room type)

```python
ROOM_TEMPLATE_REQUIREMENTS = {
    "bathroom": {
        "required": ["door", "light", "switch", "floor_drain", "sanitary_fixture", "exhaust_fan", "plumbing_point"],
        "optional": ["water_heater", "mirror", "towel_rack"],
    },
    "bedroom": {
        "required": ["door", "light", "switch", "outlet"],
        "optional": ["ac_unit", "ceiling_fan"],
    },
    "kitchen": {
        "required": ["light", "switch", "outlet", "plumbing_point", "floor_drain"],
        "optional": ["range_hood_outlet", "dishwasher_outlet"],
    },
    "living_room": {
        "required": ["light", "switch", "outlet"],
        "optional": ["ac_unit", "tv_outlet", "ceiling_fan"],
    },
    # ... additional room types
}
```

### 4.3 XLSX Validator (`validators/xlsx_validator.py`)

**Library:** `openpyxl`  
**Severity:** HIGH

| Check ID | Check | What to Assert |
|----------|-------|-----------------|
| XLSX-01 | File opens | `openpyxl.load_workbook()` succeeds |
| XLSX-02 | Sheet names | Expected sheets present |
| XLSX-03 | Headers | Row 1 headers match expected |
| XLSX-04 | Cell values | Specific cells match CAIR values |
| XLSX-05 | Formulas | Key cells have correct formulas |
| XLSX-06 | Number format | Currency/date/number formats correct |
| XLSX-07 | Hidden audit sheet | Audit sheet exists (hidden) with formula trail |
| XLSX-08 | BOQ total | Grand total = sum of all line items |
| XLSX-09 | BOQ quantity | Line item quantity matches BIM inventory count |
| XLSX-10 | Workbook JSON normalization | Convert to `sheet→row→col→value` JSON for diff |

### 4.4 PDF Validator (`validators/pdf_validator.py`)

**Library:** `PyMuPDF` (fitz), `veraPDF` (PDF/A)  
**Severity:** HIGH

| Check ID | Check | What to Assert |
|----------|-------|-----------------|
| PDF-01 | File opens | `fitz.open()` succeeds |
| PDF-02 | PDF/A compliance | `veraPDF` validation passes (if available) |
| PDF-03 | Text extraction | Key headings/numbers present in extracted text |
| PDF-04 | Metadata | `ir_hash`, `generator_version`, `audit_id` in metadata |
| PDF-05 | Page count | Matches expected |
| PDF-06 | Table extraction | Key table data matches CAIR |
| PDF-07 | Visual regression | Masked diff against baseline (timestamp regions masked) |

### 4.5 Load Table Validator (`validators/load_validator.py`)

**Severity:** HIGH

| Check ID | Check | What to Assert |
|----------|-------|-----------------|
| LOAD-01 | Golden calculation JSON | Output matches expected to tolerance |
| LOAD-02 | Formula audit trail | Every calculation has formula + inputs + standard ref |
| LOAD-03 | Unit consistency | All units correct throughout |
| LOAD-04 | Monotonicity | More area/rooms → load must not decrease |
| LOAD-05 | Rounding policy | Canonical value preserved, display rounding separate |
| LOAD-06 | Wire size selection | Selected wire ampacity >= calculated load |
| LOAD-07 | Voltage drop | Branch circuits ≤ 3% |

### 4.6 RAG / Brief Extraction Validator

**Severity:** STRONG (existing) → must enhance

| Check ID | Check | What to Assert |
|----------|-------|-----------------|
| RAG-01 | Field precision/recall | Per-field precision >= 0.9, recall >= 0.85 |
| RAG-02 | Thai numeral normalization | "สามห้องนอน" → `bedrooms=3` |
| RAG-03 | Confidence calibration | Confidence correlates with correctness |
| RAG-04 | Citation/evidence | Every extracted field has source evidence |
| RAG-05 | Ambiguity detection | Ambiguous brief → must_ask questions, not hallucination |
| RAG-06 | Forbidden fields | No hallucinated fields outside brief scope |
| RAG-07 | F1 threshold | F1 >= 0.85 overall per case |

### 4.7 Cross-Artifact Consistency Validator (`validators/cross_artifact.py`)

**Severity:** CRITICAL — the ultimate integration test

| Check ID | Check | What to Assert |
|----------|-------|-----------------|
| XART-01 | Room count | BIM rooms = DXF rooms = PDF table rows = XLSX schedule rows |
| XART-02 | Component count | BIM components = DXF symbols = BOQ line items |
| XART-03 | Area totals | PDF total area = XLSX area column sum = BIM room area sum |
| XART-04 | Cost totals | BOQ grand total = XLSX total = PDF report total |
| XART-05 | Floor count | All artifacts agree on number of floors |
| XART-06 | Engineering params | floor-to-floor, ceiling height consistent across all artifacts |

---

## 5. Dynamic Preview Test Suite

### 5.1 Test Architecture

```
Frontend Test Layers:
├── Unit (Vitest)          — BriefChat component behavior
├── Integration (Vitest)   — BriefChat + API mock + PreviewPanel
└── E2E (Playwright)       — Full live flow against deployed backend
```

### 5.2 Test Cases

#### P0 — Must Have (Critical Path)

| Test ID | Test Name | Layer | What to Assert |
|---------|-----------|-------|----------------|
| PV-01 | Initial empty state | E2E | `/brief` page loads, no preview/image/canvas rendered, empty placeholder visible |
| PV-02 | First turn generates preview | E2E | Type brief → submit → preview appears → preview shows correct floor/room count |
| PV-03 | Preview version increments | Unit | After API response, `artifact_snapshot.version` increments from 0 to 1 |
| PV-04 | Multi-turn preview change | E2E | Turn 1: floors=2 → preview v1. Turn 2: "แก้เป็น 3 ชั้น" → preview v2, floors=3 |
| PV-05 | Old value not stale | Unit | After correction, property panel shows new value, old value gone from summary |
| PV-06 | API error preserves preview | Unit | API 500 → error bubble shown, existing preview NOT overwritten, retry option visible |
| PV-07 | Multi-conversation isolation | Integration | Conv A: 2 floors → preview A. Conv B: 1 floor → preview B. Switch to A → preview A restored |
| PV-08 | Timeout fallback | Unit | API timeout (>10s) → error bubble, stale preview preserved |
| PV-09 | Preview hash matches artifact | Integration | `preview_hash == CAIR.spatial_ir.hash` |
| PV-10 | Property panel = artifact IR | Integration | Property badge values == CAIR spatial values |

#### P1 — Enhanced Coverage

| Test ID | Test Name | Layer | What to Assert |
|---------|-----------|-------|----------------|
| PV-11 | RAG fail shows citation error | Unit | RAG service down → citation badge shows "ไม่สามารถตรวจสอบแหล่งอ้างอิง" |
| PV-12 | Correction confirm applies | Unit | Correction confirm → merged_mapping updated, preview recalculated |
| PV-13 | Correction reject preserves | Unit | Correction reject → merged_mapping unchanged, preview unchanged |
| PV-14 | Ambiguous response keeps pending | Unit | Ambiguous answer → pending correction stays, preview unchanged |
| PV-15 | Canvas entity count changes | Integration | 2 rooms → N entities. 3 rooms → M entities. M > N |
| PV-16 | Property dedup latest wins | Unit | Turn 1: area=50. Turn 2: area=100. Panel shows 100 |
| PV-17 | Preview loading state | Unit | While API pending → loading spinner on preview area |
| PV-18 | Concurrent turns queued | Unit | Send 2 messages rapidly → responses processed sequentially, preview consistent |

### 5.3 E2E Test Flow (Playwright)

```typescript
// Pseudocode for brief-dynamic-preview.spec.ts

describe("Brief Dynamic Preview", () => {
  
  test("PV-01: Initial empty state", async ({ page }) => {
    await login(page);
    await navigateToBrief(page);
    // Assert: no preview canvas/image rendered
    await expect(page.locator('[data-testid="preview-canvas"]')).not.toBeVisible();
    // Assert: empty placeholder visible
    await expect(page.locator('[data-testid="preview-placeholder"]')).toBeVisible();
    await expect(page.locator('[data-testid="preview-placeholder"]')).toContainText(
      "พิมพ์ brief"
    );
  });
  
  test("PV-02 + PV-04: Generate then change preview", async ({ page }) => {
    await login(page);
    await navigateToBrief(page);
    
    // Turn 1: 2 floors
    await sendMessage(page, "บ้าน 2 ชั้น 3 ห้องนอน งบ 2.5 ล้าน ที่ดิน 50 ตร.ว.");
    await expect(page.locator('[data-testid="preview-canvas"]')).toBeVisible({ timeout: 60000 });
    await expect(page.locator('[data-testid="property-floor-count"]')).toHaveText("2");
    
    // Turn 2: change to 3 floors
    await sendMessage(page, "แก้เป็น 3 ชั้น");
    await expect(page.locator('[data-testid="property-floor-count"]')).toHaveText("3", { timeout: 60000 });
    // Assert preview version changed
    const versionAfter = await page.locator('[data-testid="preview-version"]').textContent();
    expect(versionAfter).not.toBe("v1");
  });
  
  test("PV-07: Multi-conversation isolation", async ({ page }) => {
    await login(page);
    
    // Conversation A
    await navigateToBrief(page);
    await sendMessage(page, "บ้าน 2 ชั้น");
    await expect(page.locator('[data-testid="property-floor-count"]')).toHaveText("2");
    
    // Switch to Conversation B
    await page.click('[data-testid="new-conversation"]');
    await sendMessage(page, "บ้าน 1 ชั้น");
    await expect(page.locator('[data-testid="property-floor-count"]')).toHaveText("1");
    
    // Switch back to A
    await page.click('[data-testid="conversation-list"] >> text=2 ชั้น');
    await expect(page.locator('[data-testid="property-floor-count"]')).toHaveText("2");
  });
});
```

### 5.4 Test Data Attributes Required

เพื่อให้ E2E test ทำงานได้ ต้องเพิ่ม `data-testid` attributes ใน components:

| Component | data-testid Needed | Purpose |
|-----------|-------------------|---------|
| PreviewPanel / Canvas | `preview-canvas` | Assert preview visibility |
| Preview placeholder | `preview-placeholder` | Assert empty state |
| Preview version | `preview-version` | Assert version increment |
| Property badge: floor count | `property-floor-count` | Assert floor count |
| Property badge: area | `property-property-area` | Assert area value |
| New conversation button | `new-conversation` | Create conversation B |
| Conversation list item | `conversation-list` | Switch conversations |
| Loading spinner | `preview-loading` | Assert loading state |
| Error bubble | `error-bubble` | Assert error display |

---

## 6. Implementation Roadmap

### Phase 1: Foundation (P0 — Must Do First)

**Goal:** สร้างแกนกลาง CAIR + golden dataset + DXF/BIM validators

| Step | Deliverable | Files | Priority |
|------|------------|-------|----------|
| 1.1 | CAIR schema definition | `src/backend/app/services/artifacts/cair_schema.py` | CRITICAL |
| 1.2 | Deterministic generation utilities | `src/backend/app/services/artifacts/deterministic.py` | CRITICAL |
| 1.3 | Golden test harness framework | `tests/golden/conftest.py` | CRITICAL |
| 1.4 | Golden case: thai_residential_small | `tests/golden/cases/thai_residential_small/*` | CRITICAL |
| 1.5 | Golden case: condo_unit | `tests/golden/cases/condo_unit/*` | CRITICAL |
| 1.6 | Golden case: ambiguous_brief | `tests/golden/cases/ambiguous_brief/*` | HIGH |
| 1.7 | DXF validator | `tests/golden/validators/dxf_validator.py` | CRITICAL |
| 1.8 | BIM inventory validator | `tests/golden/validators/bim_validator.py` | CRITICAL |
| 1.9 | Parametrized golden test runner | `tests/golden/test_golden_artifacts.py` | CRITICAL |
| 1.10 | CI integration: `pytest -m golden_fast` | `pyproject.toml` / CI workflow | HIGH |

### Phase 2: Dynamic Preview Tests (P0 — Frontend)

**Goal:** ครอบคลุมทุก behavior ที่ขาด

| Step | Deliverable | Files | Priority |
|------|------------|-------|----------|
| 2.1 | Add `data-testid` attributes | `BriefChat.tsx`, preview components | CRITICAL |
| 2.2 | Unit tests: preview state | `BriefChat.test.tsx` (extend) | CRITICAL |
| 2.3 | E2E: initial empty state (PV-01) | `brief-dynamic-preview.spec.ts` | CRITICAL |
| 2.4 | E2E: generate + change (PV-02, PV-04) | `brief-dynamic-preview.spec.ts` | CRITICAL |
| 2.5 | E2E: error fallback (PV-06, PV-08) | `brief-dynamic-preview.spec.ts` | HIGH |
| 2.6 | E2E: multi-conversation (PV-07) | `brief-dynamic-preview.spec.ts` | HIGH |
| 2.7 | Integration: preview ↔ artifact IR (PV-09, PV-10) | `BriefDynamicPreview.test.tsx` | HIGH |

### Phase 3: Artifact Deep Validation (P1)

| Step | Deliverable | Files | Priority |
|------|------------|-------|----------|
| 3.1 | DXF round-trip test | `tests/golden/test_dxf_roundtrip.py` | CRITICAL |
| 3.2 | XLSX cell-level validator | `tests/golden/validators/xlsx_validator.py` | HIGH |
| 3.3 | PDF content validator | `tests/golden/validators/pdf_validator.py` | HIGH |
| 3.4 | Load table validator | `tests/golden/validators/load_validator.py` | HIGH |
| 3.5 | Golden case: load_heavy | `tests/golden/cases/load_heavy/*` | HIGH |
| 3.6 | Golden case: mixed_use_floor | `tests/golden/cases/mixed_use_floor/*` | MEDIUM |

### Phase 4: Cross-Artifact + Enterprise Hardening (P1/P2)

| Step | Deliverable | Files | Priority |
|------|------------|-------|----------|
| 4.1 | Cross-artifact consistency test | `tests/golden/test_cross_artifact_consistency.py` | CRITICAL |
| 4.2 | RAG golden F1 thresholds | Enhance `test_golden_eval_runner.py` | HIGH |
| 4.3 | Property-based geometry tests | `tests/golden/test_property_based_geometry.py` | MEDIUM |
| 4.4 | Mutation tests on validators | `tests/golden/test_validator_mutations.py` | MEDIUM |
| 4.5 | Golden approval workflow | `tests/golden/approval/` CLI | MEDIUM |

---

## 7. Risk Mitigation

| Risk | Mitigation |
|------|------------|
| Golden diff เปราะ (fragile) | Normalize DXF/XLSX/PDF before diff, never raw binary compare |
| timestamp/uuid cause false failures | Inject fixed clock + deterministic UUID v5 namespace |
| DXF raw byte diff flaky | Diff canonical geometry JSON extracted from DXF, not bytes |
| PDF font/render varies across machines | Pin fonts, mask dynamic regions in visual regression |
| Tolerance too wide → misses bugs | Separate tolerance per artifact type, per field |
| Tolerance too narrow → flaky | Golden approval workflow with `--approve` flag |
| LLM judge unstable | Use ONLY for narrative/report prose, NEVER for geometry/numbers |
| Dev regenerates golden carelessly | Require `--approve` + review label in git |
| PreviewPanel not in current route | Route fix or test against BriefModePage + BriefChat integration |
| E2E test depends on live API | Use `globalSetup` warmup, 60s timeout, retry on cold start |

---

## 8. Test Count Summary

### New Tests to Write

| Category | Test Count | Test IDs |
|----------|-----------|----------|
| DXF Validator | 13 checks | DXF-01 to DXF-13 |
| BIM Validator | 10 checks | BIM-01 to BIM-10 |
| XLSX Validator | 10 checks | XLSX-01 to XLSX-10 |
| PDF Validator | 7 checks | PDF-01 to PDF-07 |
| Load Validator | 7 checks | LOAD-01 to LOAD-07 |
| RAG Enhancement | 7 checks | RAG-01 to RAG-07 |
| Cross-Artifact | 6 checks | XART-01 to XART-06 |
| Dynamic Preview | 18 tests | PV-01 to PV-18 |
| **TOTAL** | **78 checks/tests** | |

### Golden Cases to Create

| Case | Brief | Key Properties |
|------|-------|----------------|
| thai_residential_small | "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตร.ว." | Standard Thai house |
| condo_unit | "คอนโด 1 ห้องนอน 35 ตร.ม. ชั้น 12" | High-rise unit |
| mixed_use_floor | "อาคารพาณิชย์ 3 ชั้น หน้ากว้าง 5 เมตร ลึก 15 เมตร" | Commercial + residential |
| ambiguous_brief | "อยากได้บ้านสวยๆ งบไม่เกิน 3 ล้าน" | Must produce questions |
| load_heavy | Full engineering brief with all disciplines | Electrical + plumbing + structural + solar |

---

## 9. Acceptance Criteria

ก่อนถือว่า strategy นี้ complete ต้องผ่านทั้งหมด:

- [ ] CAIR schema defined + validated against golden cases
- [ ] 5 golden cases created with full expected metrics
- [ ] DXF validator: 13/13 checks passing
- [ ] BIM validator: 10/10 checks passing
- [ ] XLSX validator: 10/10 checks passing
- [ ] PDF validator: 7/7 checks passing
- [ ] Load validator: 7/7 checks passing
- [ ] Cross-artifact: 6/6 consistency checks passing
- [ ] Dynamic preview E2E: PV-01 through PV-10 passing
- [ ] Dynamic preview unit: PV-11 through PV-18 passing
- [ ] All `data-testid` attributes added to components
- [ ] CI pipeline includes `pytest -m golden_fast`
- [ ] Cross-check against this document: zero gaps

---

## 10. Cross-Check Checklist

หลังจาก implement ทุกอย่าง ใช้ checklist นี้ verify:

### From Plan A (Artifact Validation):
- [ ] Artifact IR / CAIR schema exists and is versioned
- [ ] Deterministic generation: seed, UUID, fixed clock
- [ ] `tests/golden/` directory with 5 cases
- [ ] DXF: units, layers, blocks, XDATA, entity counts, wall closure, coordinate tolerance, round-trip
- [ ] BIM: room/component completeness, ID uniqueness, parent/child, host validation
- [ ] XLSX: workbook JSON, sheet/header/cell, formula, BOQ total, BOQ quantity
- [ ] PDF: PDF/A, text extraction, metadata, visual regression (masked)
- [ ] Load: golden calculation, formula audit, tolerance, unit consistency
- [ ] Cross-artifact: BIM = DXF = BOQ = PDF counts

### From Plan B (Dynamic Preview):
- [ ] Initial empty state — no preview before chat
- [ ] First turn generates preview
- [ ] Multi-turn preview changes
- [ ] Value update on UI matches backend
- [ ] API error fallback preserves stale preview
- [ ] Multi-conversation isolation — preview per conversation
- [ ] Preview hash = artifact IR version
- [ ] Property panel = artifact IR values
- [ ] RAG fail → citation error (not crash)
- [ ] Loading state during API call
- [ ] Concurrent turns handled correctly

---

## 11. Multi-Agent Consensus — v1.1 Revisions

> **วันที่:** 2026-05-16  
> **Agents:** Claude Opus (CONCERNS), Copilot (CONCERNS)  
> **Cipher Decision:** รับทั้งหมด — ปรับ strategy ตาม consensus  

### 11.1 CAIR Schema Additions (Accepted — All 7 Blockers)

| # | Addition | Source | Phase |
|---|----------|--------|-------|
| 1 | `coordinate_system` block (origin, axis convention, units enum) | Claude Opus A.1#1 | 1 |
| 2 | `revision_chain` (parent_ir_id, revision_index, derivation_diff) | Claude Opus A.1#2 | 1 |
| 3 | `unresolved_fields[]` + `must_ask_questions[]` | Claude Opus A.1#3 | 1 |
| 4 | `brief_text` (canonical) + `brief_language` + `brief_hash` | Claude Opus A.1#4 | 1 |
| 5 | `tolerance_policy` block (geometry, currency, area, rounding) | Claude Opus A.1#5 | 1 |
| 6 | `catalog_snapshot_hash` / `catalog_version` | Claude Opus A.1#6 + Copilot#2 | 1 |
| 7 | `currency_code` (explicit, default THB) | Claude Opus A.1#7 | 1 |

### 11.2 CAIR Domain Additions (Phase 3)

| # | Addition | Source |
|---|----------|--------|
| 8 | `stairs[]`, `elevators[]`, `voids[]`, `shafts[]` in spatial_ir | Claude Opus A.2#8 |
| 9 | `door_swing` / `door_handing` in openings | Claude Opus A.2#9 |
| 10 | Window `azimuth` / `orientation` | Claude Opus A.2#10 |
| 11 | MEP routing IR (pipe runs, conduit paths, riser locations) | Claude Opus A.2#11 |
| 12 | Structural grid (columns/grid lines) | Claude Opus A.2#12 |
| 13 | `component_ir.parent_component_id` for assemblies | Claude Opus A.2#13 |
| 14 | Circuit ↔ Component FK integrity | Claude Opus A.2#14 |
| 15 | `audit_trail.standard_ref` structured as {standard, edition, clause} | Claude Opus A.2#15 |
| 16 | `change_log` / `derivation_log` per field | Claude Opus A.2#16 |

### 11.3 New Validator Checks (Accepted — All)

#### DXF — 5 new checks (DXF-14 to DXF-18)

| Check | Description | Source |
|-------|-------------|--------|
| DXF-14 | Layer color/lineweight against Thai BIM/AIA convention | Claude Opus B.1 |
| DXF-15 | Thai text style / font registration | Claude Opus B.1 |
| DXF-16 | Door swing direction matches CAIR | Claude Opus B.1 |
| DXF-17 | Sheet/paper space + title block present | Claude Opus B.1 |
| DXF-18 | Dimension entity accuracy (DIMSTYLE + annotation values) | Claude Opus B.1 |

#### BIM — 4 new checks (BIM-11 to BIM-14)

| Check | Description | Source |
|-------|-------------|--------|
| BIM-11 | Discipline coverage per room type | Claude Opus B.2 |
| BIM-12 | Every electrical component has circuit_id (no orphan loads) | Claude Opus B.2 |
| BIM-13 | Clash detection — no overlapping 3D footprints | Claude Opus B.2 |
| BIM-14 | Code clearance (toilet 600mm, panel 750mm, etc.) | Claude Opus B.2 |

#### Load — 7 new checks (LOAD-08 to LOAD-14) — SAFETY CRITICAL

| Check | Description | Source |
|-------|-------------|--------|
| LOAD-08 | Demand factor application (PEA/MEA or NEC 220) | Claude Opus B.3 |
| LOAD-09 | Diversity factor for residential | Claude Opus B.3 |
| LOAD-10 | Spare capacity ≥ 20–25% | Claude Opus B.3 |
| LOAD-11 | Conduit fill calculation | Claude Opus B.3 |
| LOAD-12 | Neutral conductor sizing for 3-phase | Claude Opus B.3 |
| LOAD-13 | Grounding electrode conductor sizing | Claude Opus B.3 |
| LOAD-14 | Available short-circuit current sanity check | Claude Opus B.3 |

#### XLSX — 3 new checks (XLSX-11 to XLSX-13)

| Check | Description | Source |
|-------|-------------|--------|
| XLSX-11 | Section subtotals reconcile to grand total | Claude Opus B.4 |
| XLSX-12 | Thai VAT (7%) row present + correct | Claude Opus B.4 |
| XLSX-13 | Every catalog_ref is valid FK | Claude Opus B.4 |

#### PDF — 5 new checks (PDF-08 to PDF-12)

| Check | Description | Source |
|-------|-------------|--------|
| PDF-08 | Signature blocks for required disciplines | Claude Opus B.4 |
| PDF-09 | Security scan: no embedded scripts/JBIG2/ZIP slip/SMB callbacks | Claude Opus B.4 |
| PDF-10 | TOC matches sections | Claude Opus B.4 |
| PDF-11 | PDF/UA accessibility tags | Claude Opus B.4 |
| PDF-12 | Security scan for XLSX/DXF (macros, ZIP slip) | Claude Opus B.4 |

#### Cross-Artifact — 4 new checks (XART-07 to XART-10)

| Check | Description | Source |
|-------|-------------|--------|
| XART-07 | Circuit IDs in load_ir match electrical components in BIM | Claude Opus B.5 |
| XART-08 | Component positions in DXF lie within assigned room boundary | Claude Opus B.5 |
| XART-09 | Spec versions consistent across all artifacts | Claude Opus B.5 |
| XART-10 | Every BOQ line traces to an audit_trail entry | Claude Opus B.5 |

### 11.4 New Dynamic Preview Tests (Accepted — All)

#### Resilience/Lifecycle (PV-19 to PV-23)

| Test | Description | Source |
|------|-------------|--------|
| PV-19 | Browser refresh mid-conversation — state survives | Claude Opus C.1 |
| PV-20 | Back-button → return to /brief — preview restored | Claude Opus C.1 |
| PV-21 | Auth token expiry mid-turn → 401 → graceful re-auth | Claude Opus C.1 |
| PV-22 | Network offline mid-turn → queued/failed cleanly | Claude Opus C.1 |
| PV-23 | Two tabs same conversation → deterministic last-write-wins | Claude Opus C.1 |

#### Safety/Security (PV-24 to PV-26)

| Test | Description | Source |
|------|-------------|--------|
| PV-24 | XSS in brief text — script/img onerror/zero-width chars | Claude Opus C.2 |
| PV-25 | Extremely large brief (10k+ chars) — graceful rejection | Claude Opus C.2 |
| PV-26 | Empty/whitespace brief — input validation feedback | Claude Opus C.2 |

#### UX Correctness (PV-27 to PV-31)

| Test | Description | Source |
|------|-------------|--------|
| PV-27 | Ambiguous brief shows questions NOT preview | Claude Opus C.3 |
| PV-28 | Undo/revert change | Claude Opus C.3 |
| PV-29 | Citation panel updates in sync with preview (race-free) | Claude Opus C.3 |
| PV-30 | Accessibility — screen reader announces preview change | Claude Opus C.3 |
| PV-31 | Mobile viewport — preview degrades gracefully | Claude Opus C.3 |

#### Assertion Tightening (Existing tests)

| Test | Fix | Source |
|------|-----|--------|
| PV-04 | Assert `versionAfter === "v2"` (not just `!== "v1"`) | Claude Opus C.4 |
| PV-15 | Assert exact `M === expected`, not just `M > N` | Claude Opus C.4 |
| PV-07 | Also assert preview hash differs and citations differ | Claude Opus C.4 |

### 11.5 Phase Reordering (Accepted)

| Change | Rationale | Source |
|--------|-----------|--------|
| Cross-artifact stub (XART-01) → Phase 1 | Catch divergence between validators early | Claude Opus D.1 |
| Approval workflow → Phase 1.3 | Governance from day 1, prevent golden rot | Claude Opus D.2 |
| Phase 2 → split 2A (frontend) + 2B (validators) | Independent tracks can parallelize | Claude Opus D.3 |
| data-testid → component PRs, not test workstream | Organizational correctness | Claude Opus D.4 |

### 11.6 Additional Risks (Accepted)

| Risk | Mitigation | Source |
|------|------------|--------|
| LLM determinism not contractual | Snap-to-template normalization layer | Claude Opus E |
| Catalog drift | catalog_snapshot_hash in CAIR (already added) | Claude Opus E |
| Currency rounding cascade | Explicit policy: round at total only | Claude Opus E |
| Snapshot bloat in git | Store only normalized JSON metrics + content hash, use Git LFS for raw | Claude Opus E |
| Floating-point across CPU/arch | Pin numpy BLAS or use Decimal for currency | Claude Opus E |
| Visual regression false positives | SSIM threshold, not pixel diff | Claude Opus E |
| Test data legal/PII | All golden cases synthetic + CONTRIBUTING note | Claude Opus E |
| Artifact security | Security validator for embedded scripts | Claude Opus E |
| CI cost | `golden_fast` (<2min, PR gate) vs `golden_full` (nightly) | Claude Opus E |
| --approve flag abuse | Require PR label + CODEOWNERS gating | Claude Opus E |
| pytest-xdist contention | Per-worker schemas or read-only catalog | Claude Opus E |
| TZ in deterministic clock | Pin to UTC, document | Claude Opus E |
| Schema migration tooling | Include in approval workflow | Claude Opus E |

### 11.7 Copilot Additional Concerns (Accepted)

| Concern | Mitigation |
|---------|------------|
| Determinism contract missing | Add explicit section: IDs, ordering, rounding rules |
| Golden baseline governance | Covered by approval workflow (Phase 1.3) |
| Schema evolution plan | Covered by migration tooling |
| Failure triage design | Add validator_failure → root-cause category mapping |
| Non-functional targets | Add latency/throughput/memory budgets |
| Locale/encoding edge cases | Thai Unicode/font/number formatting across all artifacts |

### 11.8 Updated Test Count

| Category | v1.0 Count | v1.1 Added | v1.1 Total |
|----------|-----------|-----------|-----------|
| DXF | 13 | +5 | **18** |
| BIM | 10 | +4 | **14** |
| XLSX | 10 | +3 | **13** |
| PDF | 7 | +5 | **12** |
| Load | 7 | +7 | **14** |
| RAG | 7 | — | **7** |
| Cross-Artifact | 6 | +4 | **10** |
| Dynamic Preview | 18 | +13 | **31** |
| **TOTAL** | **78** | **+41** | **119** |

Actual CI test executions: 5 cases × 88 artifact checks ≈ 440 + 31 preview tests = **~471 test executions**

### 11.9 Revised Implementation Roadmap

#### Phase 1: Foundation + Governance (P0 — Must Do First)

| Step | Deliverable | Priority |
|------|------------|----------|
| 1.1 | CAIR schema v1.1 (with all §11.1 additions) | CRITICAL |
| 1.2 | Deterministic generation utilities (seed, UUID v5, fixed UTC clock) | CRITICAL |
| 1.3 | Golden test harness + approval workflow (`--approve` + CODEOWNERS) | CRITICAL |
| 1.4 | Golden case: thai_residential_small (full expected metrics) | CRITICAL |
| 1.5 | Minimal cross-artifact stub (XART-01: BIM↔DXF room count) | CRITICAL |
| 1.6 | Security validator skeleton (embedded scripts scan) | HIGH |
| 1.7 | CI: `golden_fast` (<2min PR gate) + `golden_full` (nightly) | HIGH |

#### Phase 2A: Dynamic Preview Tests (Frontend — Parallel Track)

| Step | Deliverable | Priority |
|------|------------|----------|
| 2A.1 | Add `data-testid` attributes to components (via component PR) | CRITICAL |
| 2A.2 | PV-01 to PV-10 (critical path E2E) | CRITICAL |
| 2A.3 | PV-11 to PV-18 (enhanced coverage unit/integration) | HIGH |
| 2A.4 | PV-19 to PV-23 (resilience/lifecycle) | HIGH |
| 2A.5 | PV-24 to PV-26 (safety/security) | HIGH |
| 2A.6 | PV-27 to PV-31 (UX correctness) | MEDIUM |

#### Phase 2B: Artifact Validators (Backend — Parallel Track)

| Step | Deliverable | Priority |
|------|------------|----------|
| 2B.1 | DXF validator (18 checks) + golden case verification | CRITICAL |
| 2B.2 | BIM validator (14 checks) + golden case verification | CRITICAL |
| 2B.3 | Golden cases: condo_unit + ambiguous_brief + load_heavy + mixed_use_floor | HIGH |
| 2B.4 | Load validator (14 checks) — SAFETY CRITICAL | CRITICAL |
| 2B.5 | XLSX validator (13 checks) | HIGH |
| 2B.6 | PDF validator (12 checks) | HIGH |
| 2B.7 | Full cross-artifact validator (10 checks) | CRITICAL |

#### Phase 3: Enterprise Hardening

| Step | Deliverable | Priority |
|------|------------|----------|
| 3.1 | DXF round-trip test | CRITICAL |
| 3.2 | CAIR domain additions (§11.2: stairs, MEP, structural grid) | HIGH |
| 3.3 | Property-based geometry tests | MEDIUM |
| 3.4 | Mutation tests on validators | MEDIUM |
| 3.5 | Failure triage mapping + non-functional targets | MEDIUM |
| 3.6 | Schema evolution/migration tooling | MEDIUM |

---

*"The tests don't prove the building is safe. They prove the process that designed the building is reliable." — Cipher*

---

## Appendix A: Consensus Verdict

| Agent | Verdict | Key Blockers |
|-------|---------|-------------|
| Claude Opus | CONCERNS → PASS path defined | CAIR schema gaps, LOAD safety, cross-artifact phase, security |
| Copilot | CONCERNS → PASS path defined | Agrees with Opus, adds: determinism contract, NFR targets, locale |
| GPT-5.5 | Pending (will verify during code review gate) | — |
| Gemini | Surveyed codebase (confidence=high) | — |
| **Cipher** | **REVISED v1.1 — All consensus items accepted** | Implementation begins after this revision |
