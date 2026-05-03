# 🗄️ BIM Database & Document Design — Complete Reference
# ═══════════════════════════════════════════════════════════════════════════
# SCAFFOLD BIM: แนวคิดการออกแบบฐานข้อมูลและเอกสารสำหรับสร้างบ้าน 1 หลัง
# อ้างอิงจาก: ACA_Mozart amadeus.catalog (118 rows, 17+ kinds)
# ขยายสำหรับ: ไฟฟ้า 3-phase + Solar + โยธา + ประปา + เอกสารก่อสร้าง
# ═══════════════════════════════════════════════════════════════════════════

---

## 📋 TABLE OF CONTENTS

1. [Core Philosophy: Polymorphic Catalog](#1-core-philosophy)
2. [Database Schema — All Tables](#2-database-schema)
3. [Catalog — All Kinds & Rows](#3-catalog)
4. [Documents — What a House Needs](#4-documents)
5. [Single Line Diagram Components](#5-sld-components)
6. [BOQ Generation Pipeline](#6-boq-pipeline)
7. [Reference: Mozart's Existing Catalog](#7-mozart-reference)

---

## 1. CORE PHILOSOPHY

### Why Polymorphic Catalog (แบบ Mozart)?

```
❌ Traditional: 1 table per component type → 30+ tables → schema hell
✅ Polymorphic: 1 table + kind + JSONB → 1 schema → infinite components

Mozart's genius:
  CREATE TABLE catalog (
    id UUID,
    kind TEXT,        -- COMPONENT, CABLE_SPEC, CONCRETE, REBAR, PIPE, ...
    name TEXT UNIQUE,  
    data JSONB,       -- {price_thb, specs, dimensions, standards, ...}
    meta JSONB,       -- {tags, source, manufacturer, deprecated, ...}
    is_active BOOLEAN,
    ...
  );

  → One query: SELECT * FROM catalog WHERE kind = 'REBAR' AND is_active = true;
  → One BOQ: SUM all catalog rows where data->>'price_thb' IS NOT NULL
  → Extensible: add new kind without schema migration
```

### Data Volume Estimate

```
CATALOG (static reference data):
  Electrical:     ~140 rows (118 Mozart + 3-phase + solar)
  Civil:          ~50 rows  (concrete, rebar, formwork, pile, steel, roof, wall, paint)
  Sanitary:       ~60 rows  (pipes, fittings, valves, pumps, tanks, septic, ware)
  ─────────────────────────
  TOTAL:          ~250 rows

PROJECT (dynamic per house):
  projects:       1 row
  rooms:          ~10 rows  (ห้องนอน, ห้องน้ำ, ครัว, นั่งเล่น, ...)
  loads:          ~50 rows  (แอร์, เต้ารับ, ไฟ, น้ำอุ่น, คาน, เสา, ท่อ, ...)
  calc_results:   ~100 rows (1 result per formula per discipline)
  exports:        ~10 rows  (DXF, SKP, SLD, BOQ, Reports)
  ─────────────────────────
  TOTAL:          ~170 rows per project

COMPARISON:
  Sigma-Alpha:    millions of rows (time-series production data)
  SCAFFOLD BIM:   ~250 catalog + ~170 per project = lightweight
```

---

## 2. DATABASE SCHEMA

### 2.1 All Tables (8 tables)

```sql
-- ═══════════════════════════════════════════════════════════════════════
-- SCHEMA: bim
-- ═══════════════════════════════════════════════════════════════════════
CREATE SCHEMA IF NOT EXISTS bim;

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 1: catalog — Polymorphic component/reference catalog
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.catalog (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    kind            TEXT NOT NULL,       -- polymorphic type (25+ kinds)
    name            TEXT NOT NULL UNIQUE,-- unique component code
    description     TEXT,
    discipline      TEXT NOT NULL,       -- 'electrical', 'civil', 'sanitary', 'common'
    sub_discipline  TEXT,                -- 'lighting', 'rebar', 'pipe', 'valve', etc.
    version         TEXT DEFAULT '1.0.0',
    is_active       BOOLEAN DEFAULT true,
    data            JSONB NOT NULL DEFAULT '{}',  -- specs, prices, dimensions
    meta            JSONB DEFAULT '{}',           -- tags, source, manufacturer
    tags            TEXT[] DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

-- Indexes
CREATE INDEX idx_bim_catalog_kind ON bim.catalog(kind);
CREATE INDEX idx_bim_catalog_discipline ON bim.catalog(discipline);
CREATE INDEX idx_bim_catalog_active ON bim.catalog(kind, is_active) WHERE is_active = true;
CREATE INDEX idx_bim_catalog_sub ON bim.catalog(discipline, sub_discipline);
CREATE INDEX gin_bim_catalog_data ON bim.catalog USING gin(data);
CREATE INDEX gin_bim_catalog_meta ON bim.catalog USING gin(meta);
CREATE INDEX idx_bim_catalog_price ON bim.catalog((data->>'price_thb')) 
    WHERE data->>'price_thb' IS NOT NULL;

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 2: projects — โปรเจกต์ออกแบบบ้าน
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.projects (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,           -- "บ้านนายสมหญิง"
    building_type   TEXT DEFAULT 'residential',
    num_floors      INT DEFAULT 1,
    land_area_sqm   FLOAT,
    built_area_sqm  FLOAT,
    status          TEXT DEFAULT 'draft',    -- draft, spec_generated, configured, calculated, exported
    spec_json       JSONB,                   -- Mozart ProjectInputSpec (original)
    config_json     JSONB,                   -- Wizard config overrides
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 3: rooms — ห้องในโปรเจกต์
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.rooms (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID REFERENCES bim.projects(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,           -- "ห้องนอน 1"
    room_type       TEXT NOT NULL,           -- bedroom, bathroom, kitchen, living, garage, exterior
    area_sqm        FLOAT,
    floor           INT DEFAULT 1,
    width_m         FLOAT,
    length_m        FLOAT,
    template_code   TEXT,                    -- RT-BEDROOM-STD, RT-BATHROOM-STD, ...
    custom_props    JSONB,                  -- {window_count, door_location, ceiling_height, ...}
    sort_order      INT DEFAULT 0,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_bim_rooms_project ON bim.rooms(project_id);

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 4: loads — โหลด/องค์ประกอบทุกศาสตร์
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.loads (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID REFERENCES bim.projects(id) ON DELETE CASCADE,
    room_id         UUID REFERENCES bim.rooms(id) ON DELETE SET NULL,
    discipline      TEXT NOT NULL,           -- electrical, civil, sanitary
    load_type       TEXT NOT NULL,           -- ac, water_heater, outlet, beam, column, pipe, septic, ...
    catalog_ref     TEXT,                    -- references bim.catalog.name (COMP-AC-12000BTU, REBAR-DB16-SD40)
    specs           JSONB NOT NULL,          -- discipline-specific specs
    quantity        INT DEFAULT 1,
    floor           INT DEFAULT 1,
    notes           TEXT,
    created_at      TIMESTAMPTZ DEFAULT now()
);

-- specs JSONB examples by discipline:
-- Electrical: {"power_watts":1200, "voltage_v":230, "phase":"single", "is_continuous":true, "breaker_a":16}
-- Civil:      {"beam_width_mm":300, "beam_depth_mm":500, "f_c_mpa":24, "fy_mpa":400, "span_m":4}
-- Sanitary:   {"pipe_diameter_mm":25, "pipe_material":"PVC", "length_m":15, "class":13.5}

CREATE INDEX idx_bim_loads_project ON bim.loads(project_id);
CREATE INDEX idx_bim_loads_discipline ON bim.loads(project_id, discipline);
CREATE INDEX idx_bim_loads_room ON bim.loads(room_id);

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 5: calc_results — ผลคำนวณ (cache + audit)
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.calc_results (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID REFERENCES bim.projects(id) ON DELETE CASCADE,
    load_id         UUID REFERENCES bim.loads(id) ON DELETE CASCADE,
    discipline      TEXT NOT NULL,
    formula_name    TEXT NOT NULL,           -- beam_flexure, wire_sizing, septic_volume, ...
    input_data      JSONB,                   -- snapshot of inputs
    output_data     JSONB,                   -- CalcResult {value, breakdown, explanation, confidence, warnings}
    calculated_at   TIMESTAMPTZ DEFAULT now(),
    UNIQUE(project_id, load_id, formula_name)  -- one result per load+formula
);

CREATE INDEX idx_bim_calc_project ON bim.calc_results(project_id);
CREATE INDEX idx_bim_calc_discipline ON bim.calc_results(project_id, discipline);

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 6: exports — ไฟล์ที่ export แล้ว
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.exports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID REFERENCES bim.projects(id) ON DELETE CASCADE,
    format          TEXT NOT NULL,           -- dxf, skp, sld, boq, report, rebar_schedule, pipe_schedule
    discipline      TEXT,                    -- electrical, civil, sanitary, all
    file_path       TEXT,
    file_size_bytes BIGINT,
    metadata        JSONB,                   -- {pages, drawing_count, ...}
    exported_at     TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_bim_exports_project ON bim.exports(project_id);

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 7: wizard_state — Wizard progress
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.wizard_state (
    project_id      UUID PRIMARY KEY REFERENCES bim.projects(id) ON DELETE CASCADE,
    current_step    INT DEFAULT 1,           -- 1=Input, 2=Review, 3=Civil, 4=Electrical, 5=Sanitary, 6=Calculate
    civil_config    JSONB,
    electrical_config JSONB,
    sanitary_config JSONB,
    completed_steps INT[] DEFAULT '{}',
    updated_at      TIMESTAMPTZ DEFAULT now()
);

-- ═══════════════════════════════════════════════════════════════════════
-- TABLE 8: boq_items — Bill of Quantities (สามารถสร้างจาก catalog + calc)
-- ═══════════════════════════════════════════════════════════════════════
CREATE TABLE bim.boq_items (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID REFERENCES bim.projects(id) ON DELETE CASCADE,
    discipline      TEXT NOT NULL,
    section         TEXT NOT NULL,           -- "ฐานราก", "เสา", "คาน", "ระบบไฟฟ้า", "ระบบประปา", ...
    item_code       TEXT,                    -- catalog reference
    description     TEXT NOT NULL,
    quantity        FLOAT NOT NULL,
    unit            TEXT NOT NULL,           -- m, m², m³, ตัว, ชุด, ตัน, kg, ...
    unit_price_thb  FLOAT,
    total_price_thb FLOAT,
    source          TEXT,                    -- 'catalog', 'calculated', 'manual'
    notes           TEXT
);

CREATE INDEX idx_bim_boq_project ON bim.boq_items(project_id);
CREATE INDEX idx_bim_boq_discipline ON bim.boq_items(project_id, discipline);
```

---

## 3. CATALOG — ALL KINDS & ESTIMATED ROWS

### 3.1 Electrical (สืบทอดจาก Mozart + เพิ่ม)

```
ELECTRICAL — COMPONENT (~35 rows)
  COMP-AC-12000BTU          แอร์ 12000BTU               ฿15,000/ตัว
  COMP-AC-18000BTU          แอร์ 18000BTU               ฿22,000/ตัว
  COMP-AC-24000BTU          แอร์ 24000BTU               ฿30,000/ตัว
  COMP-OUTLET-16A           เต้ารับ 16A                  ฿45/ตัว
  COMP-OUTLET-WATERPROOF    เต้ารับกันน้ำ IP65          ฿285/ตัว
  COMP-OUTLET-20A-SINGLE    เต้ารับเดี่ยว 20A           ฿65/ตัว
  COMP-SWITCH-1GANG         สวิตช์ 1 ทาง                ฿35/ตัว
  COMP-SWITCH-2WAY          สวิตช์ 2 ทาง                ฿55/ตัว
  COMP-DIMMER               ดิมเมอร์                      ฿120/ตัว
  COMP-DOWNLIGHT-9W         ดาวน์ไลท์ LED 9W            ฿195/ตัว
  COMP-DOWNLIGHT-24W        ดาวน์ไลท์ LED 24W           ฿295/ตัว
  COMP-WALLLAMP-12W         โคมไฟติดผนัง 12W            ฿350/ตัว
  COMP-CEILING-FAN-60W      พัดลมเพดาน 60W              ฿890/ตัว
  COMP-WATER-HEATER-3.5kW   เครื่องทำน้ำอุ่น 3.5kW      ฿3,500/ตัว
  COMP-WATER-HEATER-4.5kW   เครื่องทำน้ำอุ่น 4.5kW      ฿4,500/ตัว
  COMP-PUMP-750W            ปั๊มน้ำ 750W                 ฿4,500/ตัว
  COMP-OVEN-3.0kW           เตาอบไฟฟ้า 3.0kW            ฿8,000/ตัว
  COMP-INDUCTION-3.5kW      เตาแม่เหล็กไฟฟ้า 3.5kW      ฿12,000/ตัว
  COMP-MAIN-MCB             Main Breaker 100A            ฿2,500/ตัว
  COMP-SPD                  Surge Protector              ฿1,200/ตัว
  COMP-KWH-METER            มิเตอร์การไฟฟ้า              ฿3,000/ตัว
  COMP-LOAD-CENTER          Load Center / Consumer Unit  ฿4,500/ตัว
  COMP-GROUND-ROD           หลักดิน 2.4m                 ฿350/แท่ง
  COMP-JUNCTION-BOX         Junction Box                 ฿85/ตัว
  COMP-HANDY-BOX            Handy Box                    ฿55/ตัว
  COMP-SURFACE-BOX          Surface Box                  ฿45/ตัว
  COMP-DOORBELL             กริ่งหน้าบ้าน                ฿250/ตัว
  COMP-OUTLET-RJ45          LAN Outlet                   ฿120/ตัว
  COMP-OUTLET-TV            TV Outlet (Coax)             ฿85/ตัว
  COMP-EXHAUST-25W          พัดลมดูดอากาศ 25W           ฿650/ตัว
  COMP-GATE-MOTOR           มอเตอร์ประตูรั้ว             ฿8,500/ตัว

ELECTRICAL — 3-PHASE (เพิ่มใหม่ ~5 rows)
  COMP-MAIN-MCCB-3P-100A    Main MCCB 3P 100A            ฿8,500/ตัว
  COMP-MAIN-MCCB-3P-200A    Main MCCB 3P 200A            ฿15,000/ตัว
  COMP-BREAKER-3P-32A       Breaker 3P 32A               ฿850/ตัว
  COMP-BREAKER-3P-63A       Breaker 3P 63A               ฿1,200/ตัว
  COMP-PHASE-CHANGEOVER     Phase Changeover Switch      ฿3,500/ตัว

ELECTRICAL — SOLAR (เพิ่มใหม่ ~8 rows)
  COMP-SOLAR-PANEL-550W     แผงโซลาร์ 550W              ฿5,500/แผง
  COMP-SOLAR-INVERTER-5kW   Inverter 5kW 1ph             ฿35,000/ตัว
  COMP-SOLAR-INVERTER-10kW  Inverter 10kW 3ph            ฿65,000/ตัว
  COMP-SOLAR-DC-CABLE-4MM   สาย DC 4mm²                  ฿25/ม.
  COMP-SOLAR-DC-CABLE-6MM   สาย DC 6mm²                  ฿35/ม.
  COMP-SOLAR-DC-DISCONNECT  DC Disconnect Switch         ฿2,500/ตัว
  COMP-SOLAR-MOUNTING       ชุดขาตั้ง mounting            ฿1,500/แผง
  COMP-SOLAR-METER-BIDIR    Bidirectional Meter           ฿8,000/ตัว

ELECTRICAL — CABLE_SPEC (~15 rows)
  CABLE-THW-1.5-MM2         สาย THW 1.5mm²               ฿5.5/ม.
  CABLE-THW-2.5-MM2         สาย THW 2.5mm²               ฿8.5/ม.
  CABLE-THW-4.0-MM2         สาย THW 4.0mm²               ฿13/ม.
  CABLE-THW-6.0-MM2         สาย THW 6.0mm²               ฿20/ม.
  CABLE-THW-10.0-MM2        สาย THW 10mm²                ฿33/ม.
  CABLE-THHN-1.5-MM2        สาย THHN 1.5mm²              ฿6.5/ม.
  CABLE-THHN-2.5-MM2        สาย THHN 2.5mm²              ฿10/ม.
  CABLE-THHN-4.0-MM2        สาย THHN 4.0mm²              ฿16/ม.
  CABLE-XLPE-10.0-MM2       สาย XLPE 10mm²               ฿35/ม.
  CABLE-XLPE-16.0-MM2       สาย XLPE 16mm²               ฿55/ม.
  CABLE-XLPE-25.0-MM2       สาย XLPE 25mm²               ฿85/ม.
  CABLE-VAF-2x2.5           สาย VAF 2×2.5mm²             ฿28/ม.
  CABLE-VAF-2x4.0           สาย VAF 2×4.0mm²             ฿45/ม.
  CABLE-NYY-2x2.5           สาย NYY 2×2.5mm² (ใต้ดิน)    ฿35/ม.
  CABLE-NYY-2x4.0           สาย NYY 2×4.0mm² (ใต้ดิน)    ฿55/ม.

ELECTRICAL — OTHER (~12 rows from Mozart)
  CIRCUIT_TEMPLATE (~7): CKT-LIGHT-01, CKT-OUTLET-01, CKT-AC-01, CKT-WET-HEATER, 
                         CKT-KITCHEN-HEAVY, CKT-PUMP-01, CKT-BATHROOM-01
  VALIDATION_RULE (~9): VR001-VR005, VAL-CLEARANCE, VAL-VD-230V, VAL-VD-400V-3P
  DERATING_FACTOR (~6): DF001-DF004
  PLACEMENT_RULE (~6): RULE-LIVING-OUTLET, RULE-KITCHEN-OUTLET, RULE-BATH-OUTLET, ...
  GEOMETRY_FILTER (~4): GEOM-CEILING-ROUTING, GEOM-WALL-CONDUIT, GEOM-UNDERGROUND, GEOM-BATHROOM-ZONE
  ROOM_TEMPLATE (~6): RT-BEDROOM-STD, RT-LIVING-STD, RT-KITCHEN-STD, RT-BATHROOM-STD, ...
  ZONE_BUNDLE (~6): BUNDLE-*-OUTLET-v1, BUNDLE-*-LIGHT-v1
```

### 3.2 Civil/Structural (ใหม่ทั้งหมด ~50 rows)

```
CIVIL — CONCRETE (~5 rows)
  CONC-18MPA-READYMIX       คอนกรีตผสมเสร็จ 180ksc      ฿1,750/ลบ.ม.
  CONC-24MPA-READYMIX       คอนกรีตผสมเสร็จ 240ksc      ฿1,950/ลบ.ม.
  CONC-28MPA-READYMIX       คอนกรีตผสมเสร็จ 280ksc      ฿2,150/ลบ.ม.
  CONC-32MPA-READYMIX       คอนกรีตผสมเสร็จ 320ksc      ฿2,400/ลบ.ม.
  CONC-LEVELING-20MPA       คอนกรีตปรับระดับ              ฿1,800/ลบ.ม.

CIVIL — REBAR (~12 rows)
  REBAR-RB6-SR24            เหล็กเส้นกลม RB6              ฿28/เส้น
  REBAR-RB9-SR24            เหล็กเส้นกลม RB9              ฿55/เส้น
  REBAR-DB10-SD40           เหล็กข้ออ้อย DB10 SD40        ฿25/เส้น
  REBAR-DB12-SD40           เหล็กข้ออ้อย DB12 SD40        ฿38/เส้น
  REBAR-DB16-SD40           เหล็กข้ออ้อย DB16 SD40        ฿68/เส้น
  REBAR-DB20-SD40           เหล็กข้ออ้อย DB20 SD40        ฿105/เส้น
  REBAR-DB25-SD40           เหล็กข้ออ้อย DB25 SD40        ฿165/เส้น
  REBAR-DB12-SD50           เหล็กข้ออ้อย DB12 SD50        ฿42/เส้น
  REBAR-DB16-SD50           เหล็กข้ออ้อย DB16 SD50        ฿75/เส้น
  REBAR-DB20-SD50           เหล็กข้ออ้อย DB20 SD50        ฿115/เส้น
  REBAR-DB25-SD50           เหล็กข้ออ้อย DB25 SD50        ฿180/เส้น
  REBAR-WIRE-BINDING        ลวดผูกเหล็ก                   ฿45/กก.

CIVIL — FORMWORK (~3 rows)
  FORMWORK-WOOD-PLY         ไม้แบบไม้อัด                   ฿350/ตร.ม.
  FORMWORK-STEEL-PANEL      แบบเหล็ก                      ฿80/ตร.ม./เที่ยว
  FORMWORK-PROP             ไม้ค้ำยัน                      ฿25/ท่อน

CIVIL — PILE (~5 rows)
  PILE-BORED-D350           เสาเข็มเจาะ 0.35m             ฿900/ม.
  PILE-BORED-D400           เสาเข็มเจาะ 0.40m             ฿1,050/ม.
  PILE-BORED-D500           เสาเข็มเจาะ 0.50m             ฿1,200/ม.
  PILE-BORED-D600           เสาเข็มเจาะ 0.60m             ฿1,500/ม.
  PILE-DRIVEN-I220          เสาเข็มตอก I-shape            ฿750/ม.

CIVIL — STRUCTURAL STEEL (~6 rows)
  STEEL-WF-200x100          WF 200×100 SS400              ฿38/กก.
  STEEL-WF-250x125          WF 250×125 SS400              ฿38/กก.
  STEEL-WF-300x150          WF 300×150 SS400              ฿40/กก.
  STEEL-C-CHANNEL-100x50    C-channel 100×50              ฿35/กก.
  STEEL-PLATE-6MM           เหล็กแผ่น 6mm                 ฿32/กก.
  STEEL-PLATE-9MM           เหล็กแผ่น 9mm                 ฿32/กก.

CIVIL — ROOF (~6 rows)
  ROOF-TILE-CPAC-MONIER     กระเบื้องลอนคู่ CPAC          ฿85/แผ่น
  ROOF-TILE-CONCRETE-FLAT   กระเบื้องแผ่นเรียบ            ฿65/แผ่น
  ROOF-METAL-SHEET-PU       เมทัลชีท PU Foam              ฿280/ตร.ม.
  ROOF-STRUCTURE-STEEL      โครงหลังคาเหล็ก                ฿450/ตร.ม.
  ROOF-INSULATION-FOIL      ฉนวนกันความร้อน               ฿120/ตร.ม.
  ROOF-FASCIA-BOARD         ไม้เชิงชาย                     ฿180/ม.

CIVIL — WALL (~5 rows)
  WALL-BRICK-SMALL          อิฐมอญ                         ฿3.5/ก้อน
  WALL-BLOCK-QCON           อิฐมวลเบา Q-Con               ฿28/ก้อน
  WALL-GYPSUM-BOARD         ผนังเบายิปซัม                  ฿180/ตร.ม.
  WALL-RENDER-CEMENT        ปูนฉาบ                         ฿65/ตร.ม.
  WALL-SMARTBOARD           Smartboard (ภายนอก)           ฿350/ตร.ม.

CIVIL — FLOOR FINISH (~5 rows)
  FLOOR-TILE-60x60          กระเบื้อง 60×60cm              ฿220/ตร.ม.
  FLOOR-GRANITE             หินแกรนิต                      ฿850/ตร.ม.
  FLOOR-LAMINATE-8MM        ลามิเนต 8mm                    ฿350/ตร.ม.
  FLOOR-POLISHED-CEMENT     ปูนขัดมัน                       ฿180/ตร.ม.
  FLOOR-SCREED              ปูนปรับระดับ                    ฿120/ตร.ม.

CIVIL — PAINT (~3 rows)
  PAINT-PRIMER-INTERIOR     สีรองพื้นภายใน                 ฿60/ตร.ม.
  PAINT-TOPCOAT-INTERIOR    สีทับหน้าภายใน                 ฿85/ตร.ม.
  PAINT-EXTERIOR-WEATHER    สีภายนอกกัน UV                 ฿120/ตร.ม.
```

### 3.3 Sanitary/Plumbing (ใหม่ทั้งหมด ~60 rows)

```
SANITARY — PVC PIPE (~12 rows)  [มอก.17]
  PIPE-PVC-1/2IN-CL13.5     ท่อ PVC ½" Class 13.5         ฿12/ม.
  PIPE-PVC-3/4IN-CL13.5     ท่อ PVC ¾" Class 13.5         ฿18/ม.
  PIPE-PVC-1IN-CL13.5       ท่อ PVC 1" Class 13.5         ฿28/ม.
  PIPE-PVC-1.25IN-CL13.5    ท่อ PVC 1¼" Class 13.5        ฿40/ม.
  PIPE-PVC-1.5IN-CL13.5     ท่อ PVC 1½" Class 13.5        ฿55/ม.
  PIPE-PVC-2IN-CL13.5       ท่อ PVC 2" Class 13.5         ฿75/ม.
  PIPE-PVC-3IN-CL13.5       ท่อ PVC 3" Class 13.5         ฿120/ม.
  PIPE-PVC-4IN-CL13.5       ท่อ PVC 4" Class 13.5         ฿180/ม.
  PIPE-PVC-1IN-CL8.5        ท่อ PVC 1" Class 8.5 (สุขา)   ฿22/ม.
  PIPE-PVC-2IN-CL8.5        ท่อ PVC 2" Class 8.5 (สุขา)   ฿60/ม.
  PIPE-PVC-3IN-CL8.5        ท่อ PVC 3" Class 8.5 (สุขา)   ฿95/ม.
  PIPE-PVC-4IN-CL8.5        ท่อ PVC 4" Class 8.5 (สุขา)   ฿150/ม.

SANITARY — PPR PIPE (~5 rows)  [น้ำร้อน]
  PIPE-PPR-20MM             ท่อ PPR 20mm (น้ำร้อน)         ฿35/ม.
  PIPE-PPR-25MM             ท่อ PPR 25mm                    ฿50/ม.
  PIPE-PPR-32MM             ท่อ PPR 32mm                    ฿75/ม.
  PIPE-PPR-40MM             ท่อ PPR 40mm                    ฿110/ม.
  PIPE-PPR-63MM             ท่อ PPR 63mm                    ฿180/ม.

SANITARY — FITTINGS (~10 rows)
  FITTING-ELBOW-90-PVC-1IN  ข้องอ 90° PVC 1"              ฿12/ตัว
  FITTING-TEE-PVC-1IN       สามทาง PVC 1"                 ฿18/ตัว
  FITTING-COUPLING-PVC-1IN  ข้อต่อตรง PVC 1"              ฿8/ตัว
  FITTING-REDUCER-PVC-2x1   ข้อลด PVC 2"×1"               ฿25/ตัว
  FITTING-CAP-PVC-1IN       ฝาครอบ PVC 1"                 ฿6/ตัว
  FITTING-UNION-PVC-1IN     Union PVC 1"                   ฿35/ตัว
  FITTING-ELBOW-90-PPR-25   ข้องอ 90° PPR 25mm            ฿25/ตัว
  FITTING-TEE-PPR-25        สามทาง PPR 25mm               ฿38/ตัว
  FITTING-COUPLING-PPR-25   ข้อต่อตรง PPR 25mm            ฿18/ตัว
  FITTING-VALVE-SOCKET-PVC  บอลวาล์ว PVC                   ฿85/ตัว

SANITARY — VALVES (~5 rows)
  VALVE-GATE-BRONZE-1IN     ประตูน้ำทองเหลือง 1"           ฿350/ตัว
  VALVE-BALL-PVC-1IN        บอลวาล์ว PVC 1"               ฿85/ตัว
  VALVE-CHECK-PVC-1IN       เช็ควาล์ว PVC 1"              ฿120/ตัว
  VALVE-FOOT-PVC-1IN        ฟุตวาล์ว PVC 1"               ฿95/ตัว
  VALVE-PRESSURE-REDUCING   วาล์วลดแรงดัน                  ฿850/ตัว

SANITARY — PUMPS (~4 rows)
  PUMP-CONST-150W           ปั๊มแรงดันคงที่ 150W           ฿3,500/ตัว
  PUMP-CONST-250W           ปั๊มแรงดันคงที่ 250W           ฿4,500/ตัว
  PUMP-CONST-400W           ปั๊มแรงดันคงที่ 400W           ฿6,500/ตัว
  PUMP-SUBMERSIBLE-1HP      ปั๊มซับเมอร์ส 1HP               ฿8,500/ตัว

SANITARY — TANKS (~4 rows)
  TANK-WATER-SS-1000L       ถังน้ำสแตนเลส 1000L            ฿6,500/ถัง
  TANK-WATER-SS-2000L       ถังน้ำสแตนเลส 2000L            ฿12,000/ถัง
  TANK-SEPTIC-1600L         ถังบำบัด 1600L                 ฿6,000/ถัง
  TANK-SEPTIC-2000L         ถังบำบัด 2000L                 ฿8,500/ถัง

SANITARY — GREASE TRAP (~3 rows)
  TRAP-GREASE-20L           บ่อดักไขมัน 20L (บ้าน)          ฿1,200/ถัง
  TRAP-GREASE-100L          บ่อดักไขมัน 100L (ร้านอาหารเล็ก) ฿4,500/ถัง
  TRAP-GREASE-500L          บ่อดักไขมัน 500L (ร้านอาหารใหญ่) ฿12,000/ถัง

SANITARY — SANITARY WARE (~12 rows)
  WARE-WC-ONE-PIECE         ส้วมชิ้นเดียว                  ฿3,500/ชุด
  WARE-WC-TWO-PIECE         ส้วมสองชิ้น                    ฿2,500/ชุด
  WARE-WASHBASIN-PEDESTAL   อ่างล้างหน้าขาตั้ง             ฿1,800/ชุด
  WARE-WASHBASIN-COUNTER    อ่างล้างหน้าเคาน์เตอร์          ฿2,500/ชุด
  WARE-SHOWER-MIXER         ฝักบัวชุดผสม                   ฿1,500/ชุด
  WARE-SHOWER-RAIN          ฝักบัว Rain Shower             ฿3,500/ชุด
  WARE-KITCHEN-SINK-DBL     อ่างครัว 2 หลุม                ฿2,800/ชุด
  WARE-FAUCET-KITCHEN       ก๊อกน้ำครัว                    ฿850/ตัว
  WARE-FAUCET-WASHBASIN     ก๊อกอ่างล้างหน้า               ฿650/ตัว
  WARE-HOSE-BIBB            ก๊อกน้ำสวน                     ฿350/ตัว
  WARE-URINAL               โถปัสสาวะ                      ฿2,800/ชุด
  WARE-MIRROR               กระจกเงา                       ฿450/ชิ้น
```

---

## 4. DOCUMENTS — WHAT A HOUSE NEEDS

### 4.1 Document Inventory (12+ types)

```
╔═══════════════════════════════════════════════════════════════════════╗
║                    BIM DOCUMENT OUTPUT                                ║
╠═══════════════════════════════════════════════════════════════════════╣
║                                                                       ║
║  📐 DESIGN DOCUMENTS (แบบก่อสร้าง)                                     ║
║  ┌─────────────────────────────────────────────────────────────┐     ║
║  │ 1. ARCHITECTURAL PLAN     แปลนสถาปัตยกรรม                    │     ║
║  │ 2. STRUCTURAL PLAN        แปลนโครงสร้าง                       │     ║
║  │ 3. ELECTRICAL PLAN        แปลนไฟฟ้า                           │     ║
║  │ 4. PLUMBING PLAN          แปลนประปา-สุขาภิบาล                │     ║
║  │ 5. SINGLE LINE DIAGRAM    Single Line Diagram (SLD)          │     ║
║  └─────────────────────────────────────────────────────────────┘     ║
║                                                                       ║
║  📊 SCHEDULES (ตารางประกอบแบบ)                                        ║
║  ┌─────────────────────────────────────────────────────────────┐     ║
║  │ 6. LOAD TABLE             ตารางโหลดไฟฟ้า                      │     ║
║  │ 7. 3-PHASE SCHEDULE       ตารางบาลานซ์ 3 เฟส                 │     ║
║  │ 8. SOLAR SCHEDULE         ตารางระบบโซลาร์เซลล์               │     ║
║  │ 9. REBAR SCHEDULE         ตารางเหล็กเสริม                     │     ║
║  │ 10. CONCRETE SCHEDULE     ตารางปริมาณคอนกรีต                │     ║
║  │ 11. PIPE SCHEDULE         ตารางท่อและข้อต่อ                   │     ║
║  │ 12. FIXTURE SCHEDULE      ตารางสุขภัณฑ์                        │     ║
║  └─────────────────────────────────────────────────────────────┘     ║
║                                                                       ║
║  💰 COST DOCUMENTS (เอกสารราคา)                                        ║
║  ┌─────────────────────────────────────────────────────────────┐     ║
║  │ 13. BOQ ELECTRICAL        บัญชีราคางานไฟฟ้า                   │     ║
║  │ 14. BOQ CIVIL             บัญชีราคางานโยธา                    │     ║
║  │ 15. BOQ SANITARY          บัญชีราคางานประปา                  │     ║
║  │ 16. COST SUMMARY          สรุปราคารวมทุกหมวด                 │     ║
║  └─────────────────────────────────────────────────────────────┘     ║
║                                                                       ║
║  📋 QA DOCUMENTS (เอกสารตรวจสอบ)                                       ║
║  ┌─────────────────────────────────────────────────────────────┐     ║
║  │ 17. COMPLIANCE REPORT      รายงานตรวจสอบมาตรฐาน               │     ║
║  │ 18. CONSTRUCTABILITY       รายงานความพร้อมก่อสร้าง            │     ║
║  └─────────────────────────────────────────────────────────────┘     ║
║                                                                       ║
╚═══════════════════════════════════════════════════════════════════════╝
```

### 4.2 Document Detail — What Each Contains

```
DOCUMENT 1: ARCHITECTURAL PLAN (แปลนสถาปัตยกรรม)
  Format: DXF, PDF
  Content:
    - Floor plans with dimensions
    - Room labels and areas
    - Door and window schedules
    - Floor level annotations
  Source: rooms table + room dimensions from config

DOCUMENT 2: STRUCTURAL PLAN (แปลนโครงสร้าง)
  Format: DXF, PDF
  Content:
    - Column grid layout with dimensions
    - Beam layout with sizes
    - Slab thickness annotations
    - Foundation/pile layout
    - Stair detail
    - Roof truss layout
  Source: civil calc results + catalog rebar sizes

DOCUMENT 3: ELECTRICAL PLAN (แปลนไฟฟ้า)
  Format: DXF
  Content:
    - Outlet positions (per room, per placement rule)
    - Switch positions
    - Light fixture positions
    - AC/Water heater positions
    - Panel/MDB location
    - Conduit routing (ceiling/wall)
  Source: placement rules + component catalog + calc results

DOCUMENT 4: PLUMBING PLAN (แปลนประปา)
  Format: DXF
  Content:
    - Water supply pipe routing
    - Drainage pipe routing with slopes
    - Vent pipe routing
    - Pump location
    - Water tank location
    - Septic tank location with setbacks
    - Grease trap location
  Source: sanitary calc results + catalog pipe sizes

DOCUMENT 5: SINGLE LINE DIAGRAM (SLD)
  Format: SVG, DXF
  Content:
    ┌──────────────────────────────────────────────────────┐
    │  MEA METER → MAIN MCB 100A → SPD → LOAD CENTER      │
    │  ├── C1: LIGHTING (10A, THW 1.5mm²)                  │
    │  ├── C2: OUTLET ล่าง (20A, THW 2.5mm²)               │
    │  ├── C3: OUTLET บน (20A, THW 2.5mm²)                │
    │  ├── C4: AC1 ห้องนอน1 (20A, THW 2.5mm²)             │
    │  ├── C5: AC2 ห้องนอน2 (20A, THW 2.5mm²)             │
    │  ├── C6: WATER HEATER (25A, RCBO, THW 4mm²)          │
    │  └── C7: PUMP (16A, THW 2.5mm²)                     │
    │  GROUND: ROD 2.4m + 10mm² GROUND WIRE                │
    └──────────────────────────────────────────────────────┘
  Source: panel_schedule + circuit_grouper + breaker_selector + cable_spec catalog

DOCUMENT 6: LOAD TABLE (ตารางโหลดไฟฟ้า)
  Format: Excel, PDF
  Content:
    | วงจร | ห้อง | โหลด | กำลัง(W) | กระแส(A) | เบรกเกอร์ | สาย |
    |------|------|------|---------|---------|----------|-----|
    | C1   | ทั้งหมด | แสงสว่าง | 480W | 2.1A | 16A | THW 1.5mm² |
    | C2   | ชั้น1 | เต้ารับ | 1800W | 7.8A | 20A | THW 2.5mm² |
    | ...  | ...  | ...  | ... | ... | ... | ... |
    Demad Factor: 0.7 → Total Demand: XX kW, Main Breaker: 100A
  Source: panel_schedule + load_calculator + breaker_selector

DOCUMENT 7: 3-PHASE SCHEDULE (ตารางบาลานซ์ 3 เฟส)
  Format: Excel, PDF
  Content:
    | Phase | Loads | kW | A | % of Total |
    |-------|-------|----|---|-----------|
    | L1    | AC1, AC2, Lights F1 | 4.2 | 18.3 | 35% |
    | L2    | Outlets F1, Kitchen | 5.1 | 22.2 | 42% |
    | L3    | AC3, Water Heater  | 2.8 | 12.2 | 23% |
    Imbalance: 19% → OK (< 20%)
  Source: phase_balance injector + load_calculator

DOCUMENT 8: SOLAR SCHEDULE (ตารางโซลาร์)
  Format: Excel, PDF
  Content:
    | รายการ | Spec | จำนวน | หน่วย |
    |--------|------|-------|------|
    | แผงโซลาร์ 550W | Mono PERC | 10 | แผง |
    | Inverter 5kW | 1ph 230V | 1 | ตัว |
    | DC Cable 4mm² | — | 30 | เมตร |
    | AC Breaker | 32A 2P | 1 | ตัว |
    | Bidirectional Meter | — | 1 | ตัว |
    Net Metering: 5.5kW → ผ่าน MEA/PEA (≤10kW)
  Source: solar_cell injector + solar catalog

DOCUMENT 9: REBAR SCHEDULE (ตารางเหล็กเสริม)
  Format: Excel, PDF
  Content:
    | Baht | Member | Pos | Type | Dia | Qty | Length(mm) | Weight(kg) |
    |------|--------|-----|------|-----|-----|-----------|-----------|
    | B1   | Beam G1 | Bot | DB16 | SD40 | 3 | 4000 | 23.7 |
    | B1   | Beam G1 | Top | DB12 | SD40 | 2 | 4000 | 7.1 |
    | C1   | Col A1  | Main| DB20 | SD40 | 4 | 3200 | 31.6 |
    | C1   | Col A1  | Stir| RB6  | SR24 | 20 | 1200 | 5.3 |
    | ...  | ...     | ... | ...  | ... | ... | ... | ... |
    TOTAL: DB16=150kg, DB12=80kg, DB20=120kg, RB6=45kg → 395kg
  Source: beam/column/slab calc results + rebar catalog

DOCUMENT 10: CONCRETE SCHEDULE (ตารางคอนกรีต)
  Format: Excel, PDF
  Content:
    | Element | Dimensions | Volume (m³) | Grade | Price/m³ | Cost |
    |---------|-----------|-------------|-------|----------|------|
    | Footing F1-F4 | 1.2×1.2×0.4m | 0.58×4=2.30 | 240ksc | ฿1,950 | ฿4,485 |
    | Columns C1-C4 | 0.3×0.3×3.2m | 0.29×4=1.15 | 240ksc | ฿1,950 | ฿2,243 |
    | Beams 1F | 0.3×0.5×(4+4+4+4)m | 2.40 | 240ksc | ฿1,950 | ฿4,680 |
    | Slab 1F | 8×8×0.15m | 9.60 | 240ksc | ฿1,950 | ฿18,720 |
    | Slab 2F | 8×8×0.15m | 9.60 | 240ksc | ฿1,950 | ฿18,720 |
    | Stair | — | 1.20 | 240ksc | ฿1,950 | ฿2,340 |
    | TOTAL | — | 26.25 m³ | — | — | ฿51,188 |
  Source: civil calc results (volumes) + concrete catalog (prices)

DOCUMENT 11: PIPE SCHEDULE (ตารางท่อ)
  Format: Excel, PDF
  Content:
    | Line | From | To | Type | Material | Dia | Length(m) | Price/m | Cost |
    |------|------|-----|------|---------|-----|----------|---------|------|
    | PW-1 | Meter | Tank | Supply | PVC CL13.5 | 1" | 15 | ฿28 | ฿420 |
    | PW-2 | Tank | Pump | Supply | PVC CL13.5 | 1" | 3 | ฿28 | ฿84 |
    | PW-3 | Pump | House | Supply | PPR | 25mm | 20 | ฿50 | ฿1,000 |
    | DR-1 | House | Septic | Drain | PVC CL8.5 | 4" | 12 | ฿150 | ฿1,800 |
    | VT-1 | Septic | Roof | Vent | PVC CL8.5 | 2" | 8 | ฿60 | ฿480 |
    | ...  | ...  | ...  | ... | ... | ... | ... | ... | ... |
    TOTAL: PVC 1"=18m(฿504), PVC 4"=12m(฿1,800), PPR 25mm=20m(฿1,000), Fittings=฿2,500
  Source: sanitary calc results + pipe catalog

DOCUMENT 12: FIXTURE SCHEDULE (ตารางสุขภัณฑ์)
  Format: Excel, PDF
  Content:
    | Room | Fixture | Model | Qty | Unit Price | Total |
    |------|---------|-------|-----|-----------|-------|
    | Bath 1 | WC One-Piece | American Std | 1 | ฿3,500 | ฿3,500 |
    | Bath 1 | Washbasin | Cotto | 1 | ฿1,800 | ฿1,800 |
    | Bath 1 | Shower Mixer | Hafele | 1 | ฿1,500 | ฿1,500 |
    | Bath 1 | Mirror | — | 1 | ฿450 | ฿450 |
    | Bath 2 | ... | ... | ... | ... | ... |
    | Kitchen | Sink Double | Teka | 1 | ฿2,800 | ฿2,800 |
    | Kitchen | Faucet | Grohe | 1 | ฿850 | ฿850 |
    | Garden | Hose Bibb | — | 2 | ฿350 | ฿700 |
    TOTAL FIXTURES: ฿15,800
  Source: rooms (bathroom/kitchen counts) + sanitary ware catalog

DOCUMENT 13-15: BOQ (บัญชีราคา) — 3 disciplines
  Format: Excel
  Structure (shared):
    | ลำดับ | รายการ | จำนวน | หน่วย | ราคา/หน่วย | รวม |
    |-------|--------|-------|------|----------|------|
  Source: ALL catalog rows where price exists × calculated quantities

DOCUMENT 16: COST SUMMARY (สรุปราคา)
  Format: Excel, PDF
  Structure:
    ┌────────────────────────────────────────┐
    │  COST SUMMARY — บ้านนายสมหญิง           │
    ├────────────────────────────────────────┤
    │  หมวดที่ 1: งานฐานราก-เสาเข็ม    ฿XXX  │
    │  หมวดที่ 2: งานโครงสร้าง          ฿XXX  │
    │  หมวดที่ 3: งานหลังคา             ฿XXX  │
    │  หมวดที่ 4: งานผนัง-ฉาบ-ทาสี     ฿XXX  │
    │  หมวดที่ 5: งานพื้น-ผิวพื้น        ฿XXX  │
    │  หมวดที่ 6: งานประตู-หน้าต่าง     ฿XXX  │
    │  หมวดที่ 7: งานระบบไฟฟ้า          ฿XXX  │
    │  หมวดที่ 8: งานระบบประปา          ฿XXX  │
    │  หมวดที่ 9: งานสุขภัณฑ์           ฿XXX  │
    │  หมวดที่ 10: งานบ่อบำบัด-ถังน้ำ   ฿XXX  │
    ├────────────────────────────────────────┤
    │  รวมค่าวัสดุและค่าแรง                ฿XXX │
    │  ค่าออกแบบ+วิศวกรรม (10%)            ฿XXX │
    │  Contingency (5%)                     ฿XXX │
    ├────────────────────────────────────────┤
    │  GRAND TOTAL                          ฿XXX │
    └────────────────────────────────────────┘

DOCUMENT 17: COMPLIANCE REPORT
  Format: PDF, Markdown
  Content: Electrical NEC/วสท. checks, Civil ACI checks, Sanitary UPC checks

DOCUMENT 18: CONSTRUCTABILITY REPORT
  Format: PDF, Markdown
  Content: Clash detection results, coordination issues, construction sequence
```

---

## 5. SLD COMPONENTS

### Single Line Diagram — Data Sources

```
SLD Layer 1: SERVICE ENTRANCE
  └── COMP-KWH-METER      ← from catalog
  └── COMP-MAIN-MCB       ← from breaker_selector (rating from calc)
  └── COMP-SPD            ← from catalog

SLD Layer 2: DISTRIBUTION
  └── COMP-LOAD-CENTER    ← from catalog  
  └── GROUND ROD          ← from wire_sizer (ground wire size from calc)

SLD Layer 3: BRANCH CIRCUITS
  └── CKT-LIGHT-01        ← from circuit_grouper
  └── CKT-OUTLET-01       ← from circuit_grouper
  └── CKT-AC-01           ← from circuit_grouper
  └── CKT-WET-HEATER      ← from circuit_grouper (RCBO flag)
  └── CKT-PUMP-01         ← from circuit_grouper

Each branch shows:
  - Circuit name & number
  - Breaker rating (from breaker_selector)
  - Wire size (from wire_sizer)
  - Load description (from room_defaults + lighting_calculator)
  - Cable spec (from CABLE_SPEC catalog)

SLD Layer 4: SOLAR (if present)
  └── SOLAR PANELS        ← from solar_cell injector
  └── INVERTER            ← from solar_cell injector
  └── DC DISCONNECT       ← from solar catalog
  └── BIDIRECTIONAL METER ← from solar catalog
```

---

## 6. BOQ GENERATION PIPELINE

```
STEP 1: Quantity Takeoff (จาก Calc Results)
  Electrical: wire_sizer → cable length per circuit × cable price/m
              breaker_selector → breaker count × breaker price
              room_defaults → outlet count × outlet price
              lighting_calculator → light count × light price
  
  Civil:      beam calc → rebar weight × rebar price/kg
              column calc → rebar weight + concrete volume
              slab calc → concrete volume × concrete price/m³
              footing calc → concrete volume + rebar weight
              pile calc → pile length × pile price/m
  
  Sanitary:   water_supply → pipe length × pipe price/m
              drainage → pipe length + fitting count
              septic → tank price
              pump → pump price
              fixture schedule → fixture count × fixture price

STEP 2: Price Lookup (จาก Catalog)
  For each calculated quantity:
    SELECT data->>'price_thb' FROM bim.catalog 
    WHERE name = '{component_code}' AND is_active = true

STEP 3: BOQ Assembly
  Group by:
    - Discipline (electrical / civil / sanitary)
    - Section (ฐานราก, เสา, คาน, พื้น, หลังคา, ไฟฟ้าแสงสว่าง, ไฟฟ้ากำลัง, ประปา, สุขา)
    - Item type (material / labor)

STEP 4: Export
  Format: Excel (openpyxl) with:
    - Sheet 1: Electrical BOQ
    - Sheet 2: Civil BOQ
    - Sheet 3: Sanitary BOQ
    - Sheet 4: Cost Summary
    - Sheet 5: Catalog Reference (prices used)
```

---

## 7. MOZART REFERENCE

### Mozart's amadeus.catalog (existing — DO NOT MODIFY)

```
Schema:       amadeus.catalog
Location:     D:\Linux_Work\ACA_Mozart\mcp_core_v2\catalog_rows.csv
SQL:          D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\amadeus_catalog_complete.sql
Total Rows:   ~118

Kinds (confirmed):
  COMPONENT        ~30   — devices with prices, specs, dimensions, AutoLISP block names
  CABLE_SPEC       ~10   — wires with ₿/m, ampacity, resistance
  APPLIANCE        ~13   — appliances with power, breaker, wire recommendations
  CIRCUIT_TEMPLATE ~7    — circuit designs (breaker, cable, VD limit)
  ROOM_TEMPLATE    ~6    — room configs with default appliances
  ZONE_BUNDLE      ~6    — predefined component bundles per room type
  VALIDATION_RULE  ~9    — compliance checks
  DERATING_FACTOR  ~6    — DF001-DF004 plus legacy
  PLACEMENT_RULE   ~6    — device placement rules per zone
  ROUTING_RULE     ~1    — cable routing rules
  GEOMETRY_FILTER  ~4    — routing geometry filters
  PANELBOARD       ~1    — DB-1 main panel
  ELECTRICAL_STANDARD ~1 — STD-TH-2563
  DEVICE_PROFILE   ~1    — device specifications
  QA_PLAN          ~2    — design + installation QA checklists
  PROJECT_CONFIG   ~1    — project layer mapping
  RULE_PROFILE     ~1    — standards compliance profiles

Views (12+):
  amadeus.v_components
  amadeus.v_placement_rules
  amadeus.v_validation_rules
  amadeus.v_project_configs
  amadeus.v_geometry_filters
  amadeus.v_qa_plans
  amadeus.v_panelboards
  amadeus.v_circuit_templates
  amadeus.v_routing_rules
  amadeus.v_zone_bundles
  amadeus.v_cable_specs
  amadeus.v_appliances
  amadeus.v_room_templates

Key Design Pattern:
  - Polymorphic: 1 table for ALL component types
  - JSONB data: flexible specs per kind
  - is_active: soft delete for versioning
  - Views: typed access per kind (not required but clean)
  - Price in data JSONB: ready for BOQ generation
```

---

## END OF DOCUMENT

```
สรุปตัวเลข:
  ┌─────────────────────────────────────────┐
  │ BIM Catalog     ~250 rows × 25+ kinds   │
  │ Project Tables  8 tables                │
  │ Documents       18 types                │
  │ BOQ Sections    3 disciplines × ~5 sections each │
  │ SLD Layers      4 layers                │
  │ ─────────────────────────────────────── │
  │ DB Complexity   Light (~250 catalog +   │
  │                 ~170 per project)       │
  │                 vs Sigma-Alpha (~10M+)  │
  └─────────────────────────────────────────┘
```
