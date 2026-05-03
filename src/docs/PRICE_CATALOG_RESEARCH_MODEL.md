---
title: "Price & Catalog Research Model SPEC"
created: "2026-05-03"
status: DRAFT — awaiting owner review
type: spec
tags: [price, catalog, research-model, seed, spec, phase-2]
importance: core
---

# Price & Catalog Research Model SPEC

> **Phase 2 Roadmap deliverable.**
> Defines how prices and catalogs are structured, source-tracked, and verified
> **before** writing seed scripts (Phase 3).
> This document is the contract that Phase 3 seed scripts must follow.

---

## 1. Purpose

ตาราง `bim.catalog_entries`, `bim.price_books`, `bim.price_book_items` ถูกสร้างแล้ว (Phase 1/2 DB migration) แต่ยังไม่มีข้อมูล

เอกสารนี้นิยาม:

1. **Catalog `kind` enumeration** — ค่า kind ที่ถูกต้อง (15 ค่า เริ่มต้น)
2. **Catalog `data` JSONB shape contract** — โครงสร้าง JSON ต่อ kind
3. **Catalog `discipline` values** — engineering discipline ที่ถูกต้อง
4. **Catalog `unit` values** — หน่วยที่ใช้
5. **Price source metadata policy** — ราคามาจากไหน น่าเชื่อถือแค่ไหน
6. **Price verification workflow** — ราคาต้องผ่านอะไรก่อนใช้
7. **Price status & confidence** — informational vs legal-authoritative
8. **Effective date range policy** — เมื่อไหร่ราคาหมดอายุ
9. **Seed scope** — Phase 3 จะใส่อะไรบ้าง (30-50 รายการแรก)

---

## 2. Catalog `kind` Enumeration

> **Decision: TEXT with app-layer validation** (not PostgreSQL ENUM)
> เหตุผล: เพิ่ม kind ใหม่ไม่ต้อง migrate schema (ADR-012, D08)

### 2.1 Initial 15 kinds (Phase 3 seed scope)

| # | kind | Discipline | Thai | Example data fields |
|---|------|-----------|------|---------------------|
| 1 | `wall_type` | architectural | ผนัง | thickness_mm, layers[], fire_rating_min, cost_per_sqm_thb |
| 2 | `door_type` | architectural | ประตู | width_mm, height_mm, material, fire_rating_min, cost_per_unit_thb |
| 3 | `window_type` | architectural | หน้าต่าง | width_mm, height_mm, frame_material, glass_type, cost_per_unit_thb |
| 4 | `floor_finish` | architectural | พื้น/ฟินิช | material, size_mm, cost_per_sqm_thb |
| 5 | `circuit_breaker` | electrical | เบรกเกอร์ | poles, rated_current_a, trip_curve, breaking_capacity_ka, cost_per_unit_thb |
| 6 | `cable_type` | electrical | สายไฟ | conductor_material, cross_section_sqmm, insulation, ampacity_a, cost_per_m_thb |
| 7 | `outlet_type` | electrical | เต้ารับ | receptacle_count, rated_current_a, grounding, cost_per_unit_thb |
| 8 | `light_fixture` | electrical | หลอดไฟ/โคมไฟ | wattage_w, lumen, color_temp_k, cost_per_unit_thb |
| 9 | `main_panel` | electrical | แผงไฟหลัก | capacity_a, phases, busbar_type, cost_per_unit_thb |
| 10 | `pipe_material` | sanitary | ท่อ | nominal_size_inch, material, pressure_class, cost_per_m_thb |
| 11 | `sanitary_fixture` | sanitary | สุขภัณฑ์ | type, flush_volume_l, wsfu, dfu, cost_per_unit_thb |
| 12 | `water_tank` | sanitary | ถังน้ำ | capacity_l, material, cost_per_unit_thb |
| 13 | `water_pump` | sanitary | ปั๊มน้ำ | flow_rate_lpm, head_m, power_w, cost_per_unit_thb |
| 14 | `concrete_grade` | civil | คอนกรีต | fc_mpa, ec_mpa, cost_per_cum_thb |
| 15 | `rebar_grade` | civil | เหล็กเส้น | yield_strength_mpa, available_diameters_mm[], cost_per_kg_thb |

### 2.2 Future kinds (NOT in Phase 3, but reserved)

| kind | Discipline | Note |
|------|-----------|------|
| `solar_panel` | solar | PV module specs |
| `solar_inverter` | solar | Inverter specs |
| `roof_type` | architectural | หลังคา |
| `footing_type` | civil | ฐานราก |
| `beam_section` | civil | คาน |
| `column_section` | civil | เสา |
| `ventilation_fan` | sanitary | พัดลมระบายอากาศ |
| `water_heater` | sanitary | เครื่องทำน้ำอุ่น |

### 2.3 App-layer validation rule

Python code จะ maintain allow-list:

```python
VALID_KINDS = {
    "wall_type", "door_type", "window_type", "floor_finish",
    "circuit_breaker", "cable_type", "outlet_type", "light_fixture", "main_panel",
    "pipe_material", "sanitary_fixture", "water_tank", "water_pump",
    "concrete_grade", "rebar_grade",
}

def validate_catalog_kind(kind: str) -> None:
    if kind not in VALID_KINDS:
        raise ValueError(f"Invalid catalog kind: {kind!r}. Must be one of {sorted(VALID_KINDS)}")
```

---

## 3. Catalog `data` JSONB Shape Contract

แต่ละ kind มี JSONB shape เฉพาะ — **app-layer validation ต้องตรวจสอบก่อน INSERT/UPDATE**

### 3.1 Common fields (ทุก kind มี)

| Field | Type | Required | Note |
|-------|------|----------|------|
| `standard_ref` | string | recommended | มาตรฐานอ้างอิง เช่น "มอก. 11-2553" |
| `applicable_for` | string[] | optional | พื้นที่ใช้งาน เช่น ["bedroom", "bathroom"] |
| `note` | string | optional | หมายเหตุเพิ่มเติม |

### 3.2 Per-kind shape definitions

> ดูรายละเอียดครบใน Appendix B ของ `SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md` (lines 478-742)
> Cipher จะไม่ซ้ำทุก field ที่นี่ — แต่จะนิยาม **required fields ที่ต้องมี**:

| kind | Required data fields | Unit for price |
|------|---------------------|----------------|
| `wall_type` | thickness_mm, layers[] | ea (per ตรม. ก่อ) |
| `door_type` | width_mm, height_mm, material | ea (per บาน) |
| `window_type` | width_mm, height_mm, frame_material | ea (per บาน) |
| `floor_finish` | material, size_mm | ea (per ตรม.) |
| `circuit_breaker` | poles, rated_current_a, trip_curve | ea (per ตัว) |
| `cable_type` | conductor_material, cross_section_sqmm, ampacity_a | m (per เมตร) |
| `outlet_type` | receptacle_count, rated_current_a | ea (per ตัว) |
| `light_fixture` | wattage_w, lumen | ea (per ตัว) |
| `main_panel` | capacity_a, phases | ea (per ตัว) |
| `pipe_material` | nominal_size_inch, material | m (per เมตร) |
| `sanitary_fixture` | type, flush_volume_l (if WC), wsfu or dfu | ea (per ตัว) |
| `water_tank` | capacity_l, material | ea (per ใบ) |
| `water_pump` | flow_rate_lpm, head_m | ea (per ตัว) |
| `concrete_grade` | fc_mpa | m³ (per ลูกบาศก์เมตร) |
| `rebar_grade` | yield_strength_mpa | kg (per กิโลกรัม) |

### 3.3 Validation approach

```python
# ใช้ Pydantic model ต่อ kind
from pydantic import BaseModel

class CableTypeData(BaseModel):
    conductor_material: str          # "copper"
    cross_section_sqmm: float        # 2.5
    insulation: str                  # "PVC"
    voltage_rating_v: int            # 450
    ampacity_a: float                # 21
    resistance_ohm_per_km: float     # 7.41
    standard_ref: str | None = None  # "มอก. 11-2553"

# Before INSERT:
validated = CableTypeData(**raw_data)
catalog_entry.data = validated.model_dump()
```

---

## 4. Catalog `discipline` Values

| discipline | Thai | Kind count |
|-----------|------|-----------|
| `architectural` | สถาปัตยกรรม | 4 (wall, door, window, floor) |
| `electrical` | ไฟฟ้า | 5 (breaker, cable, outlet, light, panel) |
| `sanitary` | สุขาภิบาล | 4 (pipe, fixture, tank, pump) |
| `civil` | โยธา | 2 (concrete, rebar) |
| `solar` | โซลาร์เซลล์ | 0 (future) |

---

## 5. Catalog `unit` Values

| unit | Thai | Used by |
|------|------|---------|
| `ea` | ชิ้น/ตัว/บาน/ใบ | breaker, outlet, light, panel, fixture, tank, pump, door, window |
| `m` | เมตร | cable, pipe |
| `m²` | ตารางเมตร | wall, floor_finish |
| `m³` | ลูกบาศก์เมตร | concrete |
| `kg` | กิโลกรัม | rebar |
| `set` | ชุด | (future: installation kit) |

---

## 6. Price Source Metadata Policy

### 6.1 Problem

ประเทศไทย **ไม่มี API กลางแห่งชาติรวมราคาวัสดุ** — ข้อมูลกระจายใน PDF/Excel/เว็บไซต์:

| Source | Type | Reliability | Coverage |
|--------|------|-------------|----------|
| สำนักงบประมาณ (บัญชีราคามาตรฐานฯ) | PDF (annual) | ราคารัฐบาล — ต่ำกว่าตลาด | อาคารทั้งหลัง (ต่อ ตรม.) |
| กรมโยธา (ราคากลาง) | PDF/Excel (quarterly) | ราคารัฐบาล — งานโยธา | วัสดุก่อสร้างบางรายการ |
| SCG / ทุนพรี / CP แคตตาล็อก | PDF/เว็บ | ราคาผู้ผลิต — สูงกว่าตลาด | ปูน, หลังคา, กระเบื้อง |
| ไทวัสดุ / Global House / Thai Watsadu | เว็บ (scrape) | ราคาปลีก — สูงที่สุด | วัสดุก่อสร้างทั่วไป |
| Schneider / ABB / Hager แคตตาล็อก | PDF | ราคาผู้ผลิต — MSRP | อุปกรณ์ไฟฟ้า |
| Thai Pipe / ท่อตราช้าง / Hero | PDF/เว็บ | ราคาผู้ผลิต — MSRP | ท่อ PVC |
| American Standard / Cotto / TOTO | PDF/เว็บ | ราคาผู้ผลิต — MSRP | สุขภัณฑ์ |
| วิศวกร/ผู้รับเหมา (ประสบการณ์) | มือ (manual entry) | ราคาตลาดจริง — น่าเชื่อถือสูงสุด | ขึ้นกับผู้ให้ข้อมูล |

### 6.2 Price source classification

```python
class PriceSource(str, Enum):
    """แหล่งที่มาของราคา"""
    GOVERNMENT_OFFICIAL = "government_official"   # สำนักงบ, กรมโยธา
    MANUFACTURER_CATALOG = "manufacturer_catalog" # SCG, Schneider, Thai Pipe
    RETAIL_WEB = "retail_web"                     # ไทวัสดุ, Global House
    CONTRACTOR_EXPERIENCE = "contractor_experience" # วิศวกร/ผู้รับเหมา
    MARKET_SURVEY = "market_survey"               # สำรวจตลาดเอง
    AI_ESTIMATE = "ai_estimate"                   # AI ประมาณการ (not recommended)
```

### 6.3 How source is tracked

**ตาราง `price_book_items` ปัจจุบัน ไม่มีคอลัมน์ `source`**

มี 2 ทางเลือก:

#### Option A: เก็บใน `price_books.name` / `price_books` metadata (ใช้ name field encode)

```
price_books:
  name = "ราคาตลาด 2026-Q2 (ไทวัสดุ+ผู้รับเหมา)"
  version = "2026-Q2-v1"
```

- ✅ ไม่ต้องเปลี่ยน schema
- ❌ ไม่ query ได้แบบ structured

#### Option B: เพิ่ม JSONB column `source_meta` ใน `price_book_items` (recommended)

```sql
ALTER TABLE bim.price_book_items
    ADD COLUMN source_meta JSONB NOT NULL DEFAULT '{}';

-- Example value:
-- {
--   "source": "retail_web",
--   "source_name": "ไทวัสดุ สาขาบางนา",
--   "source_date": "2026-04-15",
--   "source_url": "https://www.thaiwatsadu.com/...",
--   "confidence": "high",
--   "verified_by": null,
--   "verified_at": null,
--   "notes": "ราคาปลีก อาจสูงกว่าราคาผู้รับเหมา 15-25%"
-- }
```

- ✅ Query ได้ (`source_meta->>'source'`, `source_meta->>'confidence'`)
- ✅ ย้อนรอยได้ว่าราคามาจากไหน
- ✅ Phase 3 seed ใส่ `source_meta` ไปด้วย
- ❌ ต้องเพิ่ม migration

#### **Recommendation: Option B**

เพิ่ม `source_meta JSONB` column ใน `price_book_items` ผ่าน Alembic migration `007_price_source_meta.py`

---

## 7. Price Verification Workflow

### 7.1 Status flow

```
draft → unverified → verified → frozen
                                    ↓
                              (in boq_items via snapshot)
```

| Status | Meaning | Who can set |
|--------|---------|-------------|
| `draft` | ราคาเบื้องต้น จาก AI หรือ estimate | System/AI |
| `unverified` | ราคาที่มีแหล่งอ้างอิงแล้ว แต่ยังไม่มีคนตรวจ | System (seed) |
| `verified` | วิศวกร/ผู้รับเหมายืนยันแล้ว | Engineer role only |
| `frozen` | ราคาถูก snapshot ลง BOQ แล้ว (immutable) | System (BOQ snapshot) |

### 7.2 Confidence levels

```python
class PriceConfidence(str, Enum):
    HIGH = "high"         # ผู้รับเหมา/วิศวกรยืนยัน หรือ ราคาจากแคตตาล็อกปัจจุบัน
    MEDIUM = "medium"     # ราคาจากเว็บไซต์ปลีก หรือ ราคาอายุ > 6 เดือน
    LOW = "low"           # AI estimate หรือ ราคาจากแหล่งไม่น่าเชื่อถือ
```

### 7.3 How status is tracked

status และ confidence อยู่ใน `source_meta` JSONB:

```json
{
  "source": "contractor_experience",
  "source_name": "คุณสมชาย ผู้รับเหมาไฟฟ้า",
  "source_date": "2026-04-20",
  "confidence": "high",
  "status": "unverified",
  "verified_by": null,
  "verified_at": null
}
```

เมื่อวิศวกร verify:
```json
{
  "status": "verified",
  "verified_by": "uuid-of-engineer",
  "verified_at": "2026-04-21T10:30:00+07:00"
}
```

---

## 8. Effective Date Range Policy

### 8.1 Rules

| Rule | Description |
|------|-------------|
| `effective_from` | REQUIRED — วันที่ราคาเริ่มใช้ได้ |
| `effective_to` | NULL = ยังใช้ได้; set date = ราคาหมดอายุ |
| Price book naming | `name` = ชื่อชุดราคา, `version` = "2026-Q2-v1" |
| One active book | ในเวลาเดียวกัน ควรมี price book active ไม่เกิน 1 เล่มต่อ source |
| No overlap | ราคาเดียวกัน ใน source เดียวกัน ต้องไม่มี effective range ทับซ้อน |

### 8.2 Example

```
price_books:
  id: uuid-1
  name: "ราคาตลาด 2026-Q2"
  version: "2026-Q2-v1"
  effective_from: 2026-04-01
  effective_to: NULL           ← ยังใช้ได้
  is_active: true

  id: uuid-2
  name: "ราคาตลาด 2026-Q1"
  version: "2026-Q1-v1"
  effective_from: 2026-01-01
  effective_to: 2026-03-31     ← หมดอายุแล้ว
  is_active: false
```

---

## 9. Price Data: Informational vs Legal-Authoritative

### 9.1 Key distinction

| Aspect | Informational (seed) | Legal-Authoritative |
|--------|---------------------|---------------------|
| **Source** | Catalog, web, estimate | Engineer-verified + source-tracked |
| **Use** | Reference, planning, estimate | Contract, BOQ, bidding |
| **Stored in** | `price_book_items` | `boq_items` (snapshot at design run) |
| **Mutable?** | Yes (update price book) | **No** (frozen in BOQ) |
| **Liability** | None — disclaimer applies | Engineer + platform share liability |
| **When** | Phase 3 seed → ongoing | Phase 5+ design run → contract |

### 9.2 Disclaimer

ทุก price book item ที่ status ≠ `verified` ต้องแสดง disclaimer:

> ⚠️ ราคานี้เป็นข้อมูลอ้างอิงเบื้องต้น ไม่ใช่ราคากลางตามกฎหมาย
> กรุณาตรวจสอบราคาจริงกับผู้รับเหมา/ซัพพลายเออร์ในพื้นที่ก่อนใช้ในสัญญา

### 9.3 When do prices become legal-authoritative?

```
price_book_items (informational)
        ↓ design run executed
boq_items (snapshotted = legal-authoritative)
        ↓ engineer signs off
liability_events (recorded)
```

BOQ snapshot mechanism per ADR-006:
- `boq_items.unit_price_snapshot` = ราคาตอน snapshot (immutable)
- `boq_items.price_book_item_id` = อ้างอิง source
- ราคาใน `price_book_items` เปลี่ยนทีหลัง → ไม่กระทบ BOQ ที่ snapshot แล้ว

---

## 10. Phase 3 Seed Scope

### 10.1 What gets seeded

| Table | Rows | Content |
|-------|------|---------|
| `bim.catalog_entries` | ~30-50 | 15 kinds × 2-4 entries each |
| `bim.price_books` | 1 | "ราคาตลาด 2026-Q2" |
| `bim.price_book_items` | ~30-50 | ราคา per catalog entry |
| `admin.roles` | 3 | owner, engineer, contractor |
| `bim.standard_profiles` | 1 | TH_RESIDENTIAL_2026 |
| `bim.assumptions` | ~47 | Default assumptions |
| `bim.validation_rules` | ~15-20 | Basic validation rules |

### 10.2 Priority entries (ต้องมีก่อน)

**Electrical (ไฟฟ้า):**
- สาย THW 1×2.5 mm², 1×4 mm², 1×6 mm², 1×10 mm²
- MCB 1P 16A, 20A, 32A, 63A
- เต้ารับคู่ 16A
- ดาวน์ไลท์ LED 6W, 12W
- แผงไฟหลัก 1-phase 63A

**Sanitary (สุขาภิบาล):**
- ท่อ PVC ขนาด 1", 2", 3", 4"
- สุขภัณฑ์ชักโครกนั่งราบ
- โถล้าง
- ฝักบัว
- ถังเก็บน้ำ PE 500L, 1000L

**Civil (โยธา):**
- คอนกรีต C20, C25, C30
- เหล็ก SD40

**Architectural (สถาปัตย์):**
- ผนังอิฐมอญ 100mm, 150mm
- ประตูไม้อัด 800mm
- หน้าต่างอลูมิเนียม 1500×1100mm

### 10.3 Price sources for initial seed

| Entry | Source | Confidence |
|-------|--------|-----------|
| สาย THW, MCB | Schneider/Yazaki catalog 2026 | medium |
| เต้ารับ, ดาวน์ไลท์ | ไทวัสดุเว็บ Apr 2026 | medium |
| ท่อ PVC | Thai Pipe catalog 2026 | medium |
| สุขภัณฑ์ | Cotto/American Standard catalog | medium |
| คอนกรีต, เหล็ก | กรมโยธา ราคากลาง Q2/2026 | medium |
| ประตู, หน้าต่าง | ไทวัสดุ/Global House web | low |

**ทุกรายการจะมี `status: "unverified"` และ `confidence: "medium"` หรือ `"low"`**

### 10.4 Seed script requirements

1. **Idempotent** — `INSERT ... ON CONFLICT DO NOTHING` (by code for catalog, by UK for price_book_items)
2. **Deterministic UUIDs** — ใช้ `uuid5(namespace, code)` เพื่อให้ re-run ได้โดยไม่ duplicate
3. **Source metadata** — ทุก price_book_item ต้องมี `source_meta` JSONB
4. **Rollback-safe** — seed script มี counterpart downgrade script
5. **Location** — `src/database/seeds/seed_catalog_price.py`

---

## 11. Schema Change Required

### Migration: `007_price_source_meta.py`

```sql
-- Add source_meta JSONB column to price_book_items
ALTER TABLE bim.price_book_items
    ADD COLUMN source_meta JSONB NOT NULL DEFAULT '{}';

COMMENT ON COLUMN bim.price_book_items.source_meta IS
    'Price provenance metadata: source, confidence, status, verification tracking. '
    'JSONB structure: {source, source_name, source_date, source_url, confidence, '
    'status, verified_by, verified_at, notes}';
```

**Impact:**
- Existing `price_book_items` rows: `source_meta` defaults to `{}`
- No data loss, no FK changes, no index changes
- Backward compatible — app code that doesn't use `source_meta` still works

---

## 12. Open Questions for Owner

| # | Question | Default (if no answer) |
|---|----------|----------------------|
| Q1 | เห็นด้วยกับ Option B (เพิ่ม `source_meta` JSONB column) ไหม? | Yes → proceed with migration 007 |
| Q2 | 15 kinds เพียงพอสำหรับ Phase 3 seed? หรือต้องเพิ่ม/ลด? | Proceed with 15 |
| Q3 | ราคาเริ่มต้น 30-50 รายการ เหมาะสมไหม? หรือต้องการให้เพิ่ม/ลด? | Proceed with ~40 |
| Q4 | ต้องการให้ Phase 3 seed ใส่ `standard_profiles` (TH_RESIDENTIAL_2026) ด้วยไหม? | Yes — include |
| Q5 | ต้องการให้ seed ราคาจาก "บัญชีราคามาตรฐานฯ" (สำนักงบ) ด้วยไหม? (ใช้เป็น reference lower-bound) | No — ข้อมูลเป็นราคาอาคารทั้งหลัง ไม่ใช่ราคาวัสดุแยกชิ้น |

---

## Appendix A: `price_book_items.source_meta` JSONB Schema

```jsonc
{
  // Required fields:
  "source": "retail_web | manufacturer_catalog | contractor_experience | government_official | market_survey | ai_estimate",
  "confidence": "high | medium | low",
  "status": "draft | unverified | verified | frozen",
  "source_date": "2026-04-15",           // ISO date — when source was checked

  // Optional fields:
  "source_name": "ไทวัสดุ สาขาบางนา",    // Human-readable source name
  "source_url": "https://...",           // URL if from web
  "verified_by": "uuid-or-null",         // User UUID who verified
  "verified_at": "2026-04-21T10:30:00+07:00", // ISO timestamp
  "notes": "ราคาปลีก อาจสูงกว่าราคาผู้รับเหมา 15-25%",
  "region": "กรุงเทพมหานคร",            // ราคาแตกต่างตามภูมิภาค
  "price_type": "retail | wholesale | contractor | msrp"
}
```

## Appendix B: Relationship to Existing Schema

```
catalog_entries (1) ──→ (N) price_book_items (N) ←── (1) price_books
                              │
                              ├── unit_price (NUMERIC 12,2)
                              ├── currency (THB default)
                              └── source_meta (JSONB) ← NEW in migration 007
                                  ├── source
                                  ├── confidence
                                  ├── status
                                  └── verified_by/at

design_runs ──→ boq_items (price-snapshotted per ADR-006)
                    │
                    ├── unit_price_snapshot ← frozen copy of price_book_items.unit_price
                    ├── price_book_item_id ← reference to source
                    └── NOT affected by future price_book_items changes
```

## Appendix C: References

- [ADR-006: BOQ Price Snapshots](adr/ADR-006-boq-price-snapshots.md)
- [ADR-012: Catalog Polymorphism JSONB](adr/ADR-012-catalog-polymorphism-jsonb.md)
- [BIM_DB_RECONCILED.md](reference/BIM_DB_RECONCILED.md) — §F (Catalog/Price/BOQ)
- [SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md](SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md) — Appendix B (Type Catalog)
- [ROADMAP.md](../../.planning/ROADMAP.md) — Phase 2 (Research Model)
- [STATE.md](../../.planning/STATE.md) — ALL 6 DB phases complete
