# 🏗️ SCAFFOLD BIM — เอกสารที่ต้องสร้าง (Residential ≤ 3 Floors)

> **Scope:** บ้านพักอาศัย ≤ 3 ชั้น, โครงสร้างคอนกรีตเสริมเหล็ก, ฐานรากแผ่  
> **Disciplines:** ไฟฟ้า + โครงสร้าง + สถาปัตยกรรม + สุขาภิบาล  
> **เป้าหมาย:** NLP → BIM Spec → Multi-discipline Design → BOQ + IFC

---

## 📊 Context: SCAFFOLD vs Mozart

| Layer | Mozart (Electrical Only) | SCAFFOLD (BIM) |
|-------|--------------------------|----------------|
| Disciplines | 1 (Electrical) | **4** (E + Structural + Architectural + Sanitary) |
| Standards | วสท. 2001-56, NEC, IEC | + ACI 318, มยผ., Building Code, วสท. สุขาภิบาล |
| Data Models | RoomInput, ElectricalLoad | + Beam, Column, Slab, Footing, Wall, Door, Window |
| Output | Load Schedule, BOQ, SLD | + Structural report, Architectural plans, Sanitary layout |
| IFC | — | IFC 4.3 (residential subset) |
| NLP Pipeline | 1 pipeline | 4 pipelines (1 per discipline) |

---

## 📋 เอกสารทั้งหมด (35 ไฟล์)

```
SCAFFOLD/docs/
│
├── 📄 00_PROJECT_CHARTER.md
│      วิสัยทัศน์ SCAFFOLD, mission, scope, success criteria
│      Path: docs/00_PROJECT_CHARTER.md
│
├── 📄 01_BIM_EXECUTION_PLAN.md
│      BEP — BIM Execution Plan: LOD, CDE, deliverables, roles,
│      information requirements (EIR), MIDP/TIDP, clash matrix
│      Path: docs/01_BIM_EXECUTION_PLAN.md
│
├── 📁 domain/                             🧠 Domain Knowledge
│   ├── 📁 electrical/
│   │   ├── 📄 standards.md               วสท. 2001-56, NEC 2023 tables (residential LV)
│   │   │   Path: docs/domain/electrical/standards.md
│   │   ├── 📄 catalog.md                 อุปกรณ์ไฟฟ้า: สาย THW, เบรกเกอร์, เต้ารับ, RCD
│   │   │   Path: docs/domain/electrical/catalog.md
│   │   └── 📄 rules.md                   Derating, kA, N-G link, RCD requirements
│   │       Path: docs/domain/electrical/rules.md
│   │
│   ├── 📁 structural/
│   │   ├── 📄 standards.md               ACI 318-19, มยผ. (Concrete design, rebar)
│   │   │   Path: docs/domain/structural/standards.md
│   │   ├── 📄 catalog.md                 คอนกรีต, เหล็กเส้น, ขนาดฐานรากมาตรฐาน
│   │   │   Path: docs/domain/structural/catalog.md
│   │   ├── 📄 rules.md                   Beam sizing, Column sizing, Slab thickness,
│   │   │                                  Footing sizing, Deflection limits
│   │   │   Path: docs/domain/structural/rules.md
│   │   └── 📄 load_tables.md             Dead load, Live load (residential),
│   │                                      Wind load (≤ 15m height)
│   │       Path: docs/domain/structural/load_tables.md
│   │
│   ├── 📁 architectural/
│   │   ├── 📄 standards.md               กฎหมายควบคุมอาคาร, EIT accessibility,
│   │   │                                  minimum room sizes, fire escape
│   │   │   Path: docs/domain/architectural/standards.md
│   │   ├── 📄 room_templates.md          ห้องนอน, ห้องน้ำ, ห้องครัว, ห้องนั่งเล่น:
│   │   │                                  min area, door/window requirements, fixture count
│   │   │   Path: docs/domain/architectural/room_templates.md
│   │   └── 📄 catalog.md                 ประตู, หน้าต่าง, ผนัง, หลังคา, วัสดุปูพื้น
│   │       Path: docs/domain/architectural/catalog.md
│   │
│   └── 📁 sanitary/
│       ├── 📄 standards.md               วสท. สุขาภิบาล, UPC (residential fixture units)
│       │   Path: docs/domain/sanitary/standards.md
│       ├── 📄 catalog.md                 ท่อ PVC, ฟิตติ้ง, สุขภัณฑ์, ปั๊มน้ำ, แท้งค์น้ำ
│       │   Path: docs/domain/sanitary/catalog.md
│       └── 📄 rules.md                   Fixture unit calculation, pipe sizing,
│                                          vent pipe rules, slope requirements
│           Path: docs/domain/sanitary/rules.md
│
├── 📁 models/                             📐 BIM Data Models
│   ├── 📄 building_model.md              Building, Floor, Zone, Room — hierarchy
│   │   Path: docs/models/building_model.md
│   ├── 📄 element_model.md               Wall, Slab, Beam, Column, Footing, Stair,
│   │                                      Roof — all BIM elements
│   │   Path: docs/models/element_model.md
│   ├── 📄 opening_model.md               Door, Window, Vent — with dimensions + material
│   │   Path: docs/models/opening_model.md
│   ├── 📄 load_model.md                  Dead load, Live load, Wind load —
│   │                                      applied to elements
│   │   Path: docs/models/load_model.md
│   ├── 📄 material_model.md              Concrete grade, Rebar grade, Brick type,
│   │                                      Mortar, Wood, Glass
│   │   Path: docs/models/material_model.md
│   └── 📄 ifc_mapping.md                 SCAFFOLD internal model ↔ IFC 4.3 entities:
│                                          IfcBuilding, IfcWall, IfcBeam, IfcColumn, etc.
│       Path: docs/models/ifc_mapping.md
│
├── 📁 pipelines/                          🔄 NLP → BIM Pipelines
│   ├── 📄 electrical_pipeline.md         User Thai text → Room extraction →
│   │                                      Load assignment → Load Schedule → BOQ
│   │   Path: docs/pipelines/electrical_pipeline.md
│   ├── 📄 structural_pipeline.md         Room + Load data → Dead/Live load calc →
│   │                                      Beam/Column/Footing sizing → Rebar schedule
│   │   Path: docs/pipelines/structural_pipeline.md
│   ├── 📄 architectural_pipeline.md      Room list + constraints → Door/Window placement →
│   │                                      Wall material assignment → Finish schedule
│   │   Path: docs/pipelines/architectural_pipeline.md
│   └── 📄 sanitary_pipeline.md           Room list → Fixture count → Fixture units →
│                                          Pipe network sizing → Sanitary layout
│       Path: docs/pipelines/sanitary_pipeline.md
│
├── 📁 outputs/                            📄 Output Templates
│   ├── 📄 load_schedule.md               Electrical load schedule table format
│   │   Path: docs/outputs/load_schedule.md
│   ├── 📄 boq_electrical.md              BOQ — สายไฟ, เบรกเกอร์, ท่อ, เต้ารับ, อุปกรณ์
│   │   Path: docs/outputs/boq_electrical.md
│   ├── 📄 boq_structural.md              BOQ — คอนกรีต, เหล็กเส้น, ไม้แบบ, ทราย, หิน
│   │   Path: docs/outputs/boq_structural.md
│   ├── 📄 boq_architectural.md           BOQ — ผนัง, ประตู, หน้าต่าง, กระเบื้อง, สี
│   │   Path: docs/outputs/boq_architectural.md
│   ├── 📄 boq_sanitary.md                BOQ — ท่อ, ฟิตติ้ง, สุขภัณฑ์, ปั๊ม, แท้งค์
│   │   Path: docs/outputs/boq_sanitary.md
│   ├── 📄 structural_report.md           Calculation report: beam, column, footing
│   │   Path: docs/outputs/structural_report.md
│   └── 📄 ifc_export_spec.md             IFC export: what entities, LOD, property sets
│       Path: docs/outputs/ifc_export_spec.md
│
├── 📁 examples/                           💬 Usage Examples
│   ├── 📄 house_1floor_basic.md          บ้านชั้นเดียว: 2 ห้องนอน, 1 ห้องน้ำ, 1 ครัว
│   │   Path: docs/examples/house_1floor_basic.md
│   ├── 📄 house_2floor_full.md           ⭐ บ้าน 2 ชั้น: 3 ห้องนอน, 2 ห้องน้ำ, ครัวหนัก
│   │   Path: docs/examples/house_2floor_full.md
│   └── 📄 house_3floor_townhome.md       ทาวน์โฮม 3 ชั้น: 3 นอน, 3 น้ำ, จอดรถ
│       Path: docs/examples/house_3floor_townhome.md
│
└── 📁 rag_knowledge/                      🤖 RAG Knowledge (for NLP)
    ├── 📄 standard/                       Copy all standards from domain/
    │   Path: docs/rag_knowledge/standard/
    ├── 📄 example/                        Usage examples for LLM few-shot training
    │   Path: docs/rag_knowledge/example/
    └── 📄 mcp/                            MCP spec for BIM Core (like Mozart)
        Path: docs/rag_knowledge/mcp/
```

---

## 📊 Summary

| Category | Files | Description |
|----------|-------|-------------|
| Core Docs | 2 | Charter + BEP |
| Domain (Electrical) | 3 | Standards + Catalog + Rules |
| Domain (Structural) | 4 | Standards + Catalog + Rules + Load Tables |
| Domain (Architectural) | 3 | Standards + Room Templates + Catalog |
| Domain (Sanitary) | 3 | Standards + Catalog + Rules |
| Models | 6 | Building, Element, Opening, Load, Material, IFC |
| Pipelines | 4 | 1 per discipline |
| Outputs | 7 | Templates + Reports + IFC spec |
| Examples | 3 | 1-floor, 2-floor, 3-floor |
| RAG Knowledge | 3 | Standard copy, Examples, MCP spec |
| **TOTAL** | **35 files** | |

---

## 🚫 Excluded (Phase 2)

- Steel structure (AISC)
- Deep foundation (pile)
- HVAC, Fire Protection
- Elevator
- 4D/5D/6D/7D
- COBie, BCF
- Commercial / High-rise / Industrial

---

*Generated: 2026-04-30 — by Cipher (AI Assistant)*  
*For full context, read: `docs/00_PROJECT_CHARTER.md` and `docs/01_BIM_EXECUTION_PLAN.md`*
