# 🏛️ SCAFFOLD BIM-Native — Conversation Handoff Document

> **เอกสารส่งต่อ (Handoff Document) สำหรับ AI/Developer ตัวต่อไป**
> สรุปการสนทนา + แนวทางเชิงเทคนิค + Code Logic Layer

---

## 📋 Document Metadata

| Field | Value |
|---|---|
| **Document Type** | AI-to-AI Handoff Document |
| **Project** | SCAFFOLD — Thai Residential BIM Platform |
| **Author (AI)** | Omnia (Claude Opus 4.7) |
| **Date** | 2026-05-02 |
| **Conversation Range** | "BIM-Native Reset" → "Competitive Reality Check" |
| **Purpose** | ส่งต่อแนวคิด UX/Architecture ให้ AI/Dev คนถัดไป implement ต่อ |
| **Predecessor** | ACA Mozart (Electrical-only NLP, Production) |
| **Owner** | "นายท่าน" (Project Owner) |

---

## 🎯 Executive Summary

นายท่านมี **Mozart** เป็น Electrical Design AI (Production) และต้องการขยายเป็น **SCAFFOLD** ที่ครอบคลุม BIM 4 ศาสตร์ (Architecture + Electrical + Sanitary + Civil) สำหรับบ้านไทย ≤ 3 ชั้น

**Core Insight ที่ตกผลึกในการสนทนา:**

1. **อย่าคิดแบบ "Mozart 2.0"** — BIM ไม่ใช่ Calculator with NLP frontend แต่เป็น **Living Model**
2. **อย่าใช้ Form-Centric UX** — ผู้ใช้ทำงานบน **Object** ไม่ใช่กรอกฟอร์ม
3. **อย่าแข่งกับ ARCHITEChTURES โดยตรง** — หา Niche ที่ฝรั่งทำไม่ได้: **Thai 4-discipline residential**

---

## 📜 Part 1: Conversation Log (Detailed)

### 🔄 Phase 1: The Reset

**Trigger:** นายท่านบอกว่า "Mozart มีไว้ให้รู้ว่าเคยทำแบบนั้น ตอนนี้กุอยากได้ที่เหมาะกับ BIM"

**Omnia Response:** ขออภัยที่ลากกรอบ Mozart มาครอบ → คิดใหม่จากศูนย์ในมุม BIM-Native

**Key Realization:**
```
Mozart    = Calculator with NLP frontend
            (List of loads → Calculation → Tables)

BIM       = Living Model with Multiple Views
            (Geometry + Relationships → Single Source of Truth)
```

### 🧠 Phase 2: BIM-Native Principles

วาง 4 หลักการที่ตกลงกัน:

#### Principle 1: Object-Oriented, Not Form-Oriented
```
❌ Mozart way:  "ห้องนี้มีปลั๊กกี่ตัว?" → form
✅ BIM way:     [วาง Wall object] → wall มี property ในตัว
```

#### Principle 2: Relationships First, Geometry Second
```
Door knows:
  - มันอยู่ใน Wall ไหน
  - Wall นั้นอยู่ใน Room ไหน  
  - Room นั้นอยู่ใน Floor ไหน
  - Fire compartment ไหน
```

#### Principle 3: The Model is the Document
```
1 Model
   ├─ View: Floor Plan       ← มอง Top-down ที่ height = 1.2m
   ├─ View: Section A-A       ← Cut บนเส้น A-A
   ├─ View: Schedule of Doors ← Filter: type=Door
   ├─ View: BOQ               ← Filter: ทุก object, sum quantity
   └─ View: 3D Walkthrough    ← Render
```
**ไม่มีการ "Generate Document"** — Document คือ View ของ Model

#### Principle 4: LOD is Time, Not Detail
```
LOD 100  → Concept (กล่องๆ)
LOD 200  → Schematic (มีความหนา ความสูง)
LOD 300  → Design Dev (รู้ material, layer)
LOD 350  → Coordination (รู้ relationship MEP)
LOD 400  → Construction (รายละเอียดก่อสร้าง)
LOD 500  → As-Built (ที่สร้างเสร็จจริง)
```

### 🏗️ Phase 3: 3-Layer Architecture (First Proposal)

Omnia เสนอ 3 ชั้นแรก:
1. Conversational Core (Chat)
2. Visual Canvas (2D/3D)
3. Professional Detail (Engineer)

**นายท่าน Response:** ขอ Mockup จริง → Omnia สร้าง Canvas Workspace mockup

### 🎨 Phase 4: First Canvas Mockup

แสดงหน้า Canvas พร้อม:
- ซ้าย: Type Catalog (W1, W2, D1, D2)
- กลาง: Floor Plan + clickable rooms
- ขวา: Property Panel + Warning

**นายท่าน Response:** "ไม่เข้าใจ มี Canvas mock มั้ย" → ทำให้เห็นภาพชัด

### 💬 Phase 5: Brief Mode Mockup

สร้างหน้าเริ่มโปรเจกต์ — Chat-based + Live Preview
- AI ถามเฉพาะ 3 คำถามที่เดาไม่ได้: ที่ดิน, คน, ทิศ
- 47 ค่าที่เหลือใช้ Default
- Live Preview ขวาแสดง Floor Plan ที่กำลัง generate

### 📂 Phase 6: Document Center Discussion

**นายท่านถาม 3 คำถามคม:**

> Q1: รูปแรก Canvas คือหน้าที่ 2 และ Chat คือหน้าแรกใช่มั้ย?
> Q2: เก็บเอกสารไว้ไหน? (ตารางโหลด, BOQ, SLD, Civil, ประปา + Excel/PDF)
> Q3: ถามน้อยขนาดนั้น ข้อมูลจะพอหรอ?

**Omnia ตอบ:**

A1: **ไม่ใช่ "หน้า" — เป็น "Tab/View"** ของ Workspace เดียว

A2: **Document Center** = View หนึ่งของ Model
- Generate on-demand (ไม่ใช่ไฟล์ถาวร)
- 16 documents 4 หมวด (Arch + Elec + San + Civil)
- Status: live / stale / preliminary

A3: **ไม่พอครบเจ้าค่ะ** — ใช้ Layered Information:
```
Brief (3 Q)        → Concept Model (LOD 100-200)    → เจ้าของบ้าน
Canvas (~30 Q)     → Schematic Model (LOD 200-300)  → +AI default
Engineer (~200 Q)  → Construction Model (LOD 300+)  → วิศวกรเท่านั้น
```

**Critical Rule:** ห้ามถามเจ้าของบ้านเรื่องที่เขา**ตอบไม่ได้** (เช่น Soil bearing) → ใช้ default + warning + ส่งให้วิศวกร

### 🗺️ Phase 7: Full Site Map

นายท่านขอ "ภาพรวมทุกหน้า" → Omnia สร้าง Site Map 8 ส่วน:

| # | หน้า | Audience | Output |
|---|---|---|---|
| 1 | Entry | ทุกคน | Login, project list |
| 2 | Brief Mode | Owner | Initial Model (LOD 100-200) |
| 3 | The Model | (data layer) | SSOT |
| 4a | Canvas 2D | Owner + Contractor | Floor plan editing |
| 4b | Canvas 3D | Owner + Engineer | 3D + clash visual |
| 4c | Schedule | Engineer + Contractor | Tabular bulk edit |
| 5 | Engineer Review | Engineer ONLY | LOD 300+ upgrade |
| 6 | Validation Report | Engineer + Owner | Warnings + jump-to-object |
| 7 | Document Center | ทุกคน | 16 documents |
| 8 | Packages & Audit | ทุกคน | Owner/Engineer/Contractor packs |

### 🌍 Phase 8: Competitive Reality Check

**นายท่านถาม:** "ทำถูกตั้งแต่แรก สินะที่มี"

**Omnia ตอบตรงไปตรงมา:** ใช่เจ้าค่ะ — ลอกโครงจาก:
- Revit (1997) → Type Catalog
- AIA LOD Spec (2008) → Progressive Resolution
- ISO 19650 (2018) → Document Engine
- ARCHITEChTURES (2019) → Generative + Real-time BIM
- Maket.ai (2021) → Plain-English Input

**สิ่งที่ "ใหม่" ใน SCAFFOLD = การประกอบทุกอย่างให้เข้ากับบริบทไทย + Mozart MEP**

### 🎯 Phase 9: Market Position

**นายท่านถาม:** "ครบจบแบบเรา ถามได้แปลน ได้เอกสาร อะไรแบบนี้หรอ"

**Omnia ตอบ:** **ไม่มีเจ้าค่ะ**

| เจ้า | Arch | Elec | San | Civil | ไทย |
|---|---|---|---|---|---|
| ARCHITEChTURES | ✅ | ❌ | ❌ | ❌ | ❌ |
| Maket | ✅ | ❌ | ❌ | ❌ | ❌ |
| Revit | ✅ | ✅ | ✅ | ✅ | ❌ |
| **SCAFFOLD** | ✅ | ✅ | ✅ | ✅ | ✅ |

**Niche ที่ SCAFFOLD ชนะได้:** Thai 4-discipline residential ≤ 3 floors

---

## 🏗️ Part 2: Technical Architecture & Code Logic

### 📐 Section 2.1: System Architecture (Layer View)

```
┌─────────────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER                           │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌──────────┐ │
│  │ Brief   │ │ Canvas  │ │ Canvas  │ │Schedule │ │Document  │ │
│  │ Mode    │ │   2D    │ │   3D    │ │  View   │ │ Center   │ │
│  │ (Chat)  │ │         │ │         │ │         │ │          │ │
│  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘ └────┬─────┘ │
└───────┼───────────┼───────────┼───────────┼───────────┼───────┘
        │           │           │           │           │
        └───────────┴───────────┴───────────┴───────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                  APPLICATION LAYER                              │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐    │
│  │ NLP Service  │  │View Service  │  │Validation Service  │    │
│  │ (Mozart++)   │  │              │  │                    │    │
│  └──────┬───────┘  └──────┬───────┘  └──────┬─────────────┘    │
│         │                 │                  │                  │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐    │
│  │ Calculation  │  │Type Catalog  │  │Document Generator  │    │
│  │ Engine       │  │ Service      │  │                    │    │
│  └──────┬───────┘  └──────┬───────┘  └──────┬─────────────┘    │
└─────────┼─────────────────┼──────────────────┼─────────────────┘
          │                 │                  │
          └─────────────────┼──────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                    DOMAIN LAYER (THE MODEL)                     │
│                                                                 │
│   ┌───────────────────────────────────────────────────────┐    │
│   │              Single Source of Truth                   │    │
│   │   Building → Floor → Space → Element                  │    │
│   │   (geometry + semantics + properties + status)        │    │
│   └───────────────────────────────────────────────────────┘    │
│                                                                 │
│   ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐         │
│   │ Event Bus│ │Constraint│ │Type Cata-│ │  LOD     │         │
│   │          │ │ Solver   │ │ log      │ │ Manager  │         │
│   └──────────┘ └──────────┘ └──────────┘ └──────────┘         │
└─────────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                  PERSISTENCE LAYER                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────┐    │
│  │PostgreSQL│  │  Redis   │  │  Object  │  │  Audit Log   │    │
│  │(Model)   │  │ (Cache)  │  │ Storage  │  │ (Append-only)│    │
│  └──────────┘  └──────────┘  └──────────┘  └──────────────┘    │
└─────────────────────────────────────────────────────────────────┘
```

### 📐 Section 2.2: Data Model (Conceptual Schema)

#### Core Hierarchy

```typescript
interface Project {
  id: UUID;
  name: string;
  owner_id: UUID;
  spec_versions: SpecVersion[];
  current_version: number;
  standard_profile: 'TH_RESIDENTIAL_2026';
  audit_log: AuditEvent[];
}

interface SpecVersion {
  version: number;
  parent_version: number | null;
  building: Building;
  created_at: timestamp;
  created_by: UUID;
  status: 'draft' | 'preliminary' | 'engineer_reviewed' | 'final';
  lod_level: 100 | 200 | 300 | 350 | 400 | 500;
}

interface Building {
  id: UUID;
  name: string;
  site: Site;
  floors: Floor[];
  envelope: BuildingEnvelope;
}

interface Floor {
  id: UUID;
  floor_number: number;
  elevation: number;        // meters above ground
  height: number;           // floor-to-floor height
  spaces: Space[];          // rooms
  structural_grid: Grid;
}

interface Space {
  id: UUID;                 // Persistent GUID
  type: SpaceType;          // bedroom, bathroom, kitchen, etc.
  name: string;
  area: number;             // computed from boundary
  boundary: Polygon;        // 2D polygon
  height: number;           // ceiling height
  elements: Element[];      // walls, doors, windows in this space
  fixtures: Fixture[];      // sanitary fixtures
  electrical: ElectricalLayout;
  status_map: PropertyStatusMap;  // confirmed/default/unknown
}

type Element = 
  | Wall 
  | Door 
  | Window 
  | Beam 
  | Column 
  | Slab 
  | Pipe 
  | Conduit 
  | Fixture;
```

#### Property Status (Critical Pattern)

```typescript
enum PropertyStatus {
  CONFIRMED = 'confirmed',      // user explicitly set
  DEFAULT = 'default',           // system inferred
  UNKNOWN = 'unknown',           // needs human input
  ENGINEER_ONLY = 'engineer_only', // only licensed engineer can fill
  CALCULATED = 'calculated',     // derived from other properties
}

interface Property<T> {
  value: T;
  status: PropertyStatus;
  source: 'user' | 'system_default' | 'type_catalog' | 'calculation' | 'engineer';
  confidence: number;            // 0.0 - 1.0
  last_modified: timestamp;
  modified_by: UUID;
}

// Example
interface Wall {
  id: UUID;
  type_id: string;               // reference to Type Catalog
  thickness: Property<number>;   // Property<100mm, status=DEFAULT, source=type_catalog>
  height: Property<number>;
  fire_rating: Property<number>; // Property<60min, status=DEFAULT, source=type_catalog>
  load_bearing: Property<boolean>; // status=ENGINEER_ONLY initially
}
```

#### Type Catalog Pattern

```typescript
interface TypeCatalog {
  walls: WallType[];
  doors: DoorType[];
  windows: WindowType[];
  spaces: SpaceType[];
  beams: BeamType[];
  pipes: PipeType[];
  // ... per discipline
}

interface WallType {
  code: string;                  // "W1", "W2", etc.
  name: string;                  // "ผนังภายในก่ออิฐ"
  thickness: number;             // mm
  layers: MaterialLayer[];       // brick + plaster
  fire_rating: number;           // minutes
  acoustic_rating: number;       // dB
  thermal_u_value: number;       // W/m²K
  cost_per_sqm: number;          // THB
  applicable_for: string[];      // ['interior', 'partition']
}

// Example data (Thailand)
const TH_WALL_CATALOG: WallType[] = [
  {
    code: 'W1',
    name: 'ผนังภายในก่ออิฐครึ่งแผ่น',
    thickness: 100,
    layers: [
      { material: 'brick', thickness: 70 },
      { material: 'plaster', thickness: 15 }, // both sides
    ],
    fire_rating: 60,
    cost_per_sqm: 850,
    applicable_for: ['interior', 'partition'],
  },
  {
    code: 'W2', 
    name: 'ผนังภายนอกก่ออิฐ',
    thickness: 200,
    layers: [
      { material: 'brick', thickness: 170 },
      { material: 'plaster', thickness: 15 },
    ],
    fire_rating: 120,
    cost_per_sqm: 1450,
    applicable_for: ['exterior'],
  },
  // ...
];
```

### 📐 Section 2.3: Brief Mode Logic

```python
class BriefModeService:
    """
    หน้าแรก: Chat → Initial Model
    เป้าหมาย: ถามให้น้อยที่สุด สร้าง Model ให้เร็วที่สุด
    """
    
    REQUIRED_QUESTIONS = [
        'land_area_sqw',      # ที่ดิน (จำเป็นเพื่อ setback check)
        'occupants',          # ผู้อยู่ (จำเป็นเพื่อ tank/septic)
        'orientation',        # ทิศ (จำเป็นเพื่อ solar/light)
    ]
    
    DEFAULT_VALUES = {
        # Architecture
        'wall_thickness_interior': 100,    # mm
        'wall_thickness_exterior': 200,
        'ceiling_height': 2700,            # mm
        'floor_to_floor': 3500,
        'roof_overhang': 1000,
        
        # Electrical (per room defaults)
        'outlets_per_bedroom': 4,
        'outlets_per_bathroom': 1,
        'outlets_per_kitchen': 8,
        'lights_per_room_per_sqm': 0.15,   # 1 light per 6.7 sqm
        
        # Sanitary
        'water_demand_per_person': 200,    # L/day
        'reserve_days': 1,
        'septic_retention_days': 1.5,
        
        # Civil
        'soil_bearing_default': 80,        # kPa (Bangkok soft clay)
        'concrete_grade': 'fc24',          # 24 MPa
        'rebar_grade': 'SD40',             # 400 MPa
        
        # 47 total defaults...
    }
    
    async def process_brief(self, user_text: str) -> InitialModel:
        # Step 1: NLP Extract intent
        extracted = await self.nlp.extract({
            'floors': int,
            'bedrooms': int,
            'bathrooms': int,
            'kitchen_type': 'heavy' | 'light',
            'budget': float,
            'parking': int,
            'special_requests': List[str],
        }, from_text=user_text)
        
        # Step 2: Identify missing required fields
        missing = self.identify_missing(extracted)
        
        # Step 3: Generate questions ONLY for required missing
        if missing:
            return BriefResponse(
                status='need_input',
                questions=missing,
                preview_model=self.generate_preliminary(extracted),
            )
        
        # Step 4: Generate Initial Model (LOD 100-200)
        model = await self.generate_initial_model(
            spec=extracted,
            defaults=self.DEFAULT_VALUES,
        )
        
        # Step 5: Mark every default with status
        for prop in model.iterate_properties():
            if prop.was_user_set:
                prop.status = PropertyStatus.CONFIRMED
            elif prop.from_type_catalog:
                prop.status = PropertyStatus.DEFAULT
            else:
                prop.status = PropertyStatus.DEFAULT
        
        return BriefResponse(
            status='ready',
            model=model,
            audit={
                'confirmed_count': model.count_by_status(CONFIRMED),
                'default_count': model.count_by_status(DEFAULT),
                'open_questions': 0,
            },
        )
```

### 📐 Section 2.4: Canvas (View) Logic

```typescript
class CanvasService {
  /**
   * Canvas เป็น View ของ Model — ไม่ใช่ Editor แยก
   * ทุก action commit ลง Model ทันที
   */
  
  async onObjectClick(objectId: UUID): Promise<PropertyPanel> {
    const obj = await this.model.get(objectId);
    return this.renderPropertyPanel(obj);
  }
  
  async onObjectDrag(
    objectId: UUID, 
    newPosition: Point
  ): Promise<UpdateResult> {
    // 1. Validate move (collision, boundary)
    const validation = await this.validator.validate({
      object: objectId,
      new_position: newPosition,
    });
    
    if (validation.has_critical) {
      return { status: 'blocked', errors: validation.errors };
    }
    
    // 2. Update Model
    await this.model.update(objectId, { position: newPosition });
    
    // 3. Emit event for cross-discipline sync
    await this.eventBus.emit('object.moved', {
      object_id: objectId,
      old_position: obj.position,
      new_position: newPosition,
    });
    
    // 4. Other disciplines react
    //    → Electrical: re-route conduit if wall moved
    //    → Sanitary: re-route pipe if shaft affected
    //    → Civil: re-check beam if structural wall
    
    // 5. Return diff for UI to update
    return {
      status: 'success',
      affected_objects: validation.affected,
      regenerated_views: ['floor_plan', '3d', 'schedule'],
    };
  }
  
  async onTypeChange(
    objectId: UUID, 
    newTypeCode: string
  ): Promise<UpdateResult> {
    const newType = await this.typeCatalog.get(newTypeCode);
    
    // Apply ALL properties from type catalog at once
    const updates = {
      type_id: newTypeCode,
      thickness: { value: newType.thickness, status: 'default' },
      fire_rating: { value: newType.fire_rating, status: 'default' },
      thermal_u_value: { value: newType.thermal_u_value, status: 'default' },
      // ... 20+ properties from one click
    };
    
    await this.model.bulkUpdate(objectId, updates);
    return { status: 'success', updated_props: 20 };
  }
}
```

### 📐 Section 2.5: Event Bus Pattern (Cross-Discipline Sync)

```python
class EventBus:
    """
    หัวใจของ Cross-Discipline Coordination
    เมื่อ object เปลี่ยน → discipline อื่นๆ react
    """
    
    SUBSCRIBERS = {
        'object.moved': [
            ElectricalDiscipline.on_object_moved,
            SanitaryDiscipline.on_object_moved,
            CivilDiscipline.on_object_moved,
        ],
        'object.created': [
            ValidationService.run_validation,
            ClashDetector.check_clash,
        ],
        'space.boundary_changed': [
            ElectricalDiscipline.recalculate_layout,
            HVACDiscipline.recalculate_load,  # Phase 2
        ],
        'wall.type_changed': [
            CivilDiscipline.recheck_load_path,
            EnergyService.recalculate_u_value,
        ],
    }
    
    async def emit(self, event_type: str, payload: dict):
        # Run all subscribers in parallel
        subscribers = self.SUBSCRIBERS.get(event_type, [])
        results = await asyncio.gather(*[
            subscriber(payload) for subscriber in subscribers
        ])
        
        # Collect any new warnings/clashes
        for result in results:
            if result.warnings:
                await self.warning_service.add(result.warnings)
        
        # Notify UI to refresh affected views
        await self.notify_ui({
            'event': event_type,
            'affected_views': self.compute_affected_views(results),
        })
```

### 📐 Section 2.6: Document Generator (Lazy Generation)

```python
class DocumentGenerator:
    """
    เอกสาร = View ของ Model
    Generate on-demand เท่านั้น ไม่เก็บเป็นไฟล์ถาวร
    """
    
    GENERATORS = {
        'floor_plan_pdf':       FloorPlanPdfGenerator,
        'cad_dxf':              DxfGenerator,
        'door_window_xlsx':     DoorWindowScheduleGenerator,
        'arch_boq_xlsx':        ArchBoqGenerator,
        'load_schedule_xlsx':   LoadScheduleGenerator,
        'sld_pdf':              SldPdfGenerator,
        'elec_boq_xlsx':        ElecBoqGenerator,
        'autolisp_lsp':         AutoLispGenerator,
        'pipe_layout_pdf':      PipeLayoutPdfGenerator,
        'fixture_xlsx':         FixtureScheduleGenerator,
        'pump_calc_pdf':        PumpCalcPdfGenerator,
        'san_boq_xlsx':         SanBoqGenerator,
        'structural_calc_pdf':  StructuralCalcGenerator,
        'rebar_xlsx':           RebarScheduleGenerator,
        'concrete_boq_xlsx':    ConcreteBoqGenerator,
        'load_combos_pdf':      LoadCombosPdfGenerator,
    }
    
    async def generate(
        self, 
        doc_type: str, 
        model: Model,
        requestor_role: 'owner' | 'engineer' | 'contractor',
    ) -> Document:
        # 1. Check if model state is "stale" since last generation
        cached = await self.cache.get(doc_type, model.version)
        if cached and not cached.is_stale:
            return cached
        
        # 2. Get generator
        generator = self.GENERATORS[doc_type](model)
        
        # 3. Apply role-based filtering
        if requestor_role == 'owner':
            generator.set_filter('hide_engineer_details')
        
        # 4. Generate (with watermark if preliminary)
        doc = await generator.run()
        
        if model.lod_level < 300:
            doc.add_watermark('PRELIMINARY')
        
        if model.has_open_critical_warnings:
            doc.add_watermark('REVIEW REQUIRED')
        
        # 5. Add traceback QR
        doc.add_qr_code(
            f'SCAFFOLD-RUN:{model.project_id}:{model.version}:{doc.id}'
        )
        
        # 6. Audit log
        await self.audit.log({
            'event': 'document.generated',
            'doc_type': doc_type,
            'model_version': model.version,
            'requestor': requestor_role,
            'has_watermark': bool(doc.watermarks),
        })
        
        # 7. Cache + return
        await self.cache.set(doc_type, model.version, doc)
        return doc
```

### 📐 Section 2.7: Validation Engine

```python
class ValidationEngine:
    """
    Auto-run on every model change
    LLM ห้ามตัดสิน Pass/Fail Final
    Code-based rules ตัดสิน
    """
    
    SEVERITY_LEVELS = ['critical', 'warning', 'info']
    
    RULES = {
        'electrical': [
            BathroomMustHaveRcboRule,
            VoltageDropMaxRule,           # < 5%
            ConductorAmpacityRule,
            DedicatedCircuitRule,         # heavy loads
        ],
        'sanitary': [
            PipeSlopeMinRule,             # 1/100
            VentRequiredRule,
            PipeVelocityMaxRule,          # 2.4 m/s
            WsftMaxPerPipeRule,
        ],
        'civil': [
            BeamSpanMaxRule,
            ColumnSpacingRule,
            FootingAreaRule,
            WaterTankRoofRequiresEngineerReview,
        ],
        'cross_discipline': [
            PipeBeamClashRule,
            ConduitPlumbingClearanceRule,
            ElectricalPanelLocationRule,
            WetShaftAlignmentRule,
        ],
    }
    
    async def validate(self, model: Model) -> ValidationReport:
        report = ValidationReport()
        
        for discipline, rules in self.RULES.items():
            for rule_cls in rules:
                rule = rule_cls(model)
                result = await rule.evaluate()
                
                if not result.passed:
                    report.add_issue({
                        'rule': rule_cls.__name__,
                        'discipline': discipline,
                        'severity': result.severity,
                        'message': result.message,
                        'affected_objects': result.objects,
                        'suggestion': result.suggestion,
                    })
        
        return report
```

### 📐 Section 2.8: Permission Matrix (RBAC)

```python
PERMISSIONS = {
    'owner': {
        'can_view': ['brief', 'canvas_2d', 'canvas_3d', 'documents'],
        'can_edit': ['brief', 'canvas_2d', 'space_layout'],
        'can_change_property': ['type_catalog_selection', 'finish_selection'],
        'can_generate_doc': ['owner_pack'],
        'cannot': ['engineer_review', 'sign_off', 'change_engineer_props'],
    },
    'engineer': {
        'can_view': ['*'],
        'can_edit': ['*', 'engineer_only_props'],
        'can_change_property': ['*'],
        'can_generate_doc': ['*'],
        'can_sign_off': ['per_discipline'],
    },
    'contractor': {
        'can_view': ['canvas_2d', 'canvas_3d', 'schedule', 'documents'],
        'can_edit': [],  # READ ONLY
        'can_generate_doc': ['contractor_pack'],
        'cannot': ['edit_anything'],
    },
}
```

---

## 🎨 Part 3: UI/UX Specifications (Per Page)

### 🎨 Page 1: Entry / Project List

**Purpose:** จุดเข้าระบบ + เลือกโปรเจกต์
**Audience:** ทุกคน
**Layout:**
```
┌──────────────────────────────────────────────┐
│  SCAFFOLD                          [Login]    │
├──────────────────────────────────────────────┤
│                                               │
│   [+ New Project]                             │
│                                               │
│   Recent Projects:                            │
│   ┌────────┐ ┌────────┐ ┌────────┐           │
│   │บ้าน A   │ │บ้าน B   │ │บ้าน C   │          │
│   │v3       │ │v1       │ │v7       │         │
│   │LOD 300  │ │LOD 200  │ │LOD 100  │         │
│   └────────┘ └────────┘ └────────┘           │
└──────────────────────────────────────────────┘
```

### 🎨 Page 2: Brief Mode

**Purpose:** เริ่มโปรเจกต์ใหม่ — Chat + Live Preview
**Audience:** เจ้าของบ้าน
**Layout:**
- Left (60%): Chat conversation
- Right (40%): Live model preview (auto-update เมื่อ AI generate)

**Critical Logic:**
1. User พิมพ์ภาษาไทย → NLP extract
2. ระบบ identify required missing fields (max 3)
3. Auto-fill 47 defaults
4. แสดง preview ทันทีไม่ต้องรอ user ตอบครบ
5. ปุ่ม CTA: "เปิด Canvas →" / "ปรับห้อง" / "ส่งวิศวกร"

### 🎨 Page 3: Canvas 2D (Main Workspace)

**Purpose:** แก้ Model แบบ visual บน Floor Plan
**Audience:** เจ้าของบ้าน + ผู้รับเหมา
**Layout:** 3-column
```
┌─────────┬────────────────────┬──────────┐
│ Type    │                    │Property  │
│ Catalog │   Floor Plan       │ Panel    │
│         │   (clickable)      │          │
│ Walls   │                    │ Selected:│
│  [W1]*  │   [room]  [room]   │ Master   │
│  [W2]   │   [room]  [room]   │ bedroom  │
│  [W3]   │                    │          │
│         │                    │ Area: 18 │
│ Doors   │   [+] [+] [+]      │ Type: W1 │
│  [D1]   │                    │ ...      │
│  [D2]   │                    │ ⚠ Warn   │
└─────────┴────────────────────┴──────────┘
       Discipline Filter: [Arch][Elec][San][Civil]
```

**Critical Interactions:**
- Click object → highlight + property panel right
- Drag wall → real-time clash detection
- Type change → auto-update 20+ properties
- Ctrl+Z / Ctrl+Y → version control

### 🎨 Page 4: Canvas 3D

**Purpose:** ดู 3D + Visual Clash Detection
**Audience:** เจ้าของบ้าน + วิศวกร
**Critical Features:**
- Orbit camera (pan, zoom, rotate)
- Discipline filter (toggle layers)
- Section box (cut through building)
- Clash highlight (red where pipe-vs-beam, etc.)
- First-person walkthrough mode

### 🎨 Page 5: Schedule View

**Purpose:** ตารางทุก Object ของระบบ (เหมือน Excel)
**Audience:** วิศวกร + ผู้รับเหมา
**Critical Features:**
- Filter by type, floor, discipline
- Inline edit propagates to 3D/2D
- Bulk update (เลือกทุก W1 → เปลี่ยนเป็น W2)
- Export to Excel directly

### 🎨 Page 6: Engineer Review Mode

**Purpose:** วิศวกรเติม 200+ engineer-only properties
**Audience:** วิศวกรที่มีใบอนุญาต
**Critical Features:**
- Sidebar list ทุก property ที่ status=ENGINEER_ONLY
- Click → jump to object บน canvas
- Comment per object
- Sign-off per discipline (digital signature)
- Lock object after sign-off

### 🎨 Page 7: Validation Report

**Purpose:** แสดง warnings ทั้งหมดในรูปแบบเรียงลำดับความสำคัญ
**Audience:** วิศวกร + เจ้าของบ้าน
**Layout:**
```
Critical (3)
├─ Bathroom 2F missing RCBO    [Jump to →]
├─ Pipe crosses beam at A-3    [Jump to →]
└─ Footing area undersized     [Jump to →]

Warnings (12)
├─ ...

Info (47)
├─ ...

Passed Checks (89)
└─ ...
```

### 🎨 Page 8: Document Center

**Purpose:** Generate + Download เอกสารทั้งหมด
**Audience:** ทุกคน (filter ตาม role)
**Layout:**
- Group by discipline (Arch / Elec / San / Civil)
- Card per document with:
  - Format badge (PDF/XLSX/DXF/LSP)
  - Status (live / stale / preliminary)
  - File size
  - Last generated time
- Bottom: Package Section (Owner / Engineer / Contractor pack)

### 🎨 Page 9: Audit Log

**Purpose:** ตรวจสอบประวัติการแก้ไข + Legal Evidence
**Audience:** ทุกคน (full access for engineer)
**Critical Features:**
- Append-only log (ห้ามลบ)
- Filter by user, date, action type
- Export to PDF for legal evidence
- QR code traceback to specific version

---

## 🔐 Part 4: Critical Rules (Hard Constraints)

### Rule 1: LLM ห้ามตัดสิน Pass/Fail Final
```python
# WRONG
if llm.evaluate("does this design pass code?"):
    mark_as_approved()

# RIGHT
result = ValidationEngine.run_rules(model)  # deterministic code
if result.all_passed and engineer.signed_off:
    mark_as_approved()
```

### Rule 2: ห้ามถามเจ้าของบ้านสิ่งที่เขาตอบไม่ได้
```python
FORBIDDEN_OWNER_QUESTIONS = [
    'soil_bearing_capacity',
    'rebar_grade',
    'concrete_fc',
    'wind_load_factor',
    'load_combination_method',
    # → ใช้ default + warning + ส่งวิศวกร
]
```

### Rule 3: ทุก Object ต้องมี Persistent GUID
```python
# WRONG
def render_floor_plan(model):
    for room in model.rooms:
        new_id = uuid4()  # ❌ สร้างใหม่ทุกครั้ง
        ...

# RIGHT
def render_floor_plan(model):
    for room in model.rooms:
        # ใช้ room.id เดิมตลอดอายุโปรเจกต์
        ...
```

### Rule 4: เอกสารทุกฉบับต้องมี Watermark + QR
```python
def generate_document(model, doc_type):
    doc = render(model, doc_type)
    
    if model.lod < 300:
        doc.add_watermark('PRELIMINARY')
    
    doc.add_qr_code(traceback_url(model, doc))
    doc.add_disclaimer(STANDARD_DISCLAIMER)
    
    return doc
```

### Rule 5: ห้ามใช้ JSON blob เก็บข้อมูล BIM
```python
# WRONG
class Wall:
    data: dict  # ❌ ไม่มี schema, ไม่ trace ได้

# RIGHT  
class Wall(IfcWall):
    type_id: str
    thickness: Property[float]
    fire_rating: Property[int]
    # ... typed schema ตาม IFC 4.3
```

---

## 🎯 Part 5: Decisions Log (สิ่งที่ตกลงกันแล้ว)

| # | Decision | Rationale |
|---|---|---|
| D1 | ใช้ BIM-Native UX ไม่ใช่ Form-Centric | ลด input explosion problem |
| D2 | Brief Mode ถามแค่ 3 คำถาม | ลด friction สำหรับเจ้าของบ้าน |
| D3 | Type Catalog เป็นหัวใจ | 1 click → 20+ properties |
| D4 | 3-tier Audience: Owner/Engineer/Contractor | ลด cognitive load ต่อคน |
| D5 | Document = View of Model (lazy generation) | ไม่มีปัญหาเอกสาร out-of-sync |
| D6 | LOD Progressive (100→500) | ปรับขั้นตามความพร้อม |
| D7 | Property Status (confirmed/default/unknown/engineer_only) | Trace ได้ + ส่งวิศวกรเฉพาะที่จำเป็น |
| D8 | Niche: Thai 4-discipline ≤ 3 floors | หลีกเลี่ยงการชนกับ ARCHITEChTURES |
| D9 | Reuse Mozart MEP engine | Asset ที่ฝรั่งไม่มี |
| D10 | IFC 4.3 (residential subset) เป็น output | Compatible กับ Revit/ArchiCAD |
| D11 | LLM ใช้ extract/explain เท่านั้น ไม่คำนวณ final | Liability + determinism |
| D12 | Auto-default 47 fields ใน Brief | UX win |

---

## 🚧 Part 6: Open Questions (ยังไม่ตัดสินใจ)

| # | Question | Notes |
|---|---|---|
| Q1 | ใช้ Three.js หรือ Babylon.js สำหรับ 3D? | ทั้งคู่ใช้ได้ — Three.js community ใหญ่กว่า |
| Q2 | Backend: Python (FastAPI) หรือ Node.js? | Mozart ใช้ Python อยู่แล้ว → FastAPI |
| Q3 | IFC library: ifcopenshell หรือ web-ifc? | web-ifc เร็วกว่า แต่ ifcopenshell complete กว่า |
| Q4 | Database: PostgreSQL หรือ Graph DB? | PostgreSQL + pgvector น่าจะพอ |
| Q5 | Auth: Supabase (เหมือน Mozart) หรือ Auth0? | Supabase ถูกกว่า |
| Q6 | Pricing model: SaaS subscription หรือ pay-per-project? | TBD |
| Q7 | First market: B2C เจ้าของบ้าน หรือ B2B ผู้รับเหมา? | TBD |
| Q8 | MVP scope: 4 disciplines หรือเริ่ม 1-2 ก่อน? | แนะนำเริ่ม Architecture + Electrical (Mozart) |

---

## 🚀 Part 7: Recommended Implementation Order

### Phase 0: Foundation (Month 1-2)
- [ ] Setup repository structure
- [ ] Define complete TypeScript/Python types (Model, Element, Property)
- [ ] Implement Type Catalog Service (TH residential)
- [ ] Setup PostgreSQL schema with versioning
- [ ] Implement Property Status pattern

### Phase 1: Brief Mode (Month 2-3)
- [ ] Reuse Mozart NLP for extraction
- [ ] Implement DEFAULT_VALUES for 47 fields
- [ ] Build Brief Mode chat UI (React)
- [ ] Build Live Preview component (canvas 2D)
- [ ] Generate Initial Model (LOD 100-200)

### Phase 2: Canvas 2D (Month 3-5)
- [ ] Build canvas with click/drag (Konva.js หรือ Fabric.js)
- [ ] Integrate Type Catalog dropdown
- [ ] Property Panel component
- [ ] Real-time validation
- [ ] Event Bus for cross-discipline sync

### Phase 3: Document Center (Month 5-6)
- [ ] BOQ generators (XLSX) — reuse Mozart pattern
- [ ] PDF report generators
- [ ] DXF generator (ezdxf library)
- [ ] AutoLISP generator (port from Mozart)
- [ ] Watermark + QR system

### Phase 4: Canvas 3D (Month 6-8)
- [ ] Three.js scene setup
- [ ] IFC element rendering
- [ ] Section box + walkthrough
- [ ] Visual clash detection

### Phase 5: Engineer Review (Month 8-10)
- [ ] RBAC implementation
- [ ] Engineer-only property unlock
- [ ] Sign-off workflow
- [ ] Audit log + legal export

### Phase 6: Other Disciplines (Month 10-12)
- [ ] Sanitary discipline (formula already exists)
- [ ] Civil discipline (preliminary calc)
- [ ] Solar (Phase 2)

---

## 📚 Part 8: Reference Documents (in conversation)

นายท่านมีเอกสารพื้นฐานครบแล้ว — ใช้เป็น reference:

1. `SCAFFOLD_01_formula_registry.txt` — สูตรคำนวณทุก discipline
2. `SCAFFOLD_02_document_engine_spec.txt` — Document engine spec
3. `SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt` — Text-to-2D pipeline
4. `SCAFFOLD_04_special_standards_handbook.txt` — Standards reference
5. `SCAFFOLD_BIM_DOCUMENTS.md` — 35-file documentation plan
6. `civil_formulas.md` — Civil engineering formulas (ACI, AISC, ASCE)
7. `sanitary_formulas.md` — Sanitary formulas (UPC, ASPE)
8. `combined_edge_cases.md` — 12 cross-discipline edge cases
9. `ACA_Mozart_KNOWHOW.md` — Mozart system knowledge

---

## 🎯 Part 9: Success Criteria (วัดผลยังไงว่าทำสำเร็จ)

### MVP Success Criteria
- [ ] User พิมพ์ "บ้าน 2 ชั้น 3 ห้องนอน" → ได้ Floor Plan ใน <30 วินาที
- [ ] AI ถามไม่เกิน 5 คำถามใน Brief Mode
- [ ] เจ้าของบ้านใช้ได้โดยไม่ต้องเทรน
- [ ] วิศวกรเปิด Engineer Mode ได้ทันที (no friction)
- [ ] ทุก output มี watermark + QR + audit log
- [ ] Cross-discipline clash detection ทำงาน real-time
- [ ] Export DXF เปิดใน AutoCAD ได้ถูกต้อง 100%

### Quality Gates
- [ ] ทุก property มี source trace ได้
- [ ] ทุก calculation deterministic (same input = same output)
- [ ] ทุก document re-generate ได้ ไม่ต้องเก็บไฟล์
- [ ] LOD upgrade ไม่ต้อง regenerate model จากศูนย์

### Legal/Liability Gates
- [ ] Disclaimer แสดงทุก export
- [ ] Engineer sign-off lock object after approval
- [ ] Audit log append-only, traceable
- [ ] PRELIMINARY watermark for LOD < 300

---

## 🧠 Part 10: Critical Insights to Preserve

### Insight 1: BIM ไม่ใช่ Drawing Tool
> "BIM = การจัดการสารสนเทศของอาคาร — คำสำคัญคือ Information ไม่ใช่ Drawing"

ทุก decision ต้องคิดว่า **information flow ไหน** ไม่ใช่แค่ "วาดรูปยังไง"

### Insight 2: Object Has 3 Layers
```
Layer 1: GEOMETRY     (shape, size, position)
Layer 2: SEMANTICS    (นี่คือ "ผนังภายใน" "เสา load-bearing")
Layer 3: PROPERTIES   (material, fire-rating, U-value)
```

ขาดชั้นไหนชั้นหนึ่งคือไม่ใช่ BIM

### Insight 3: Type Catalog คือ Gold
ปัญหา "input ระเบิด" แก้ด้วย Type Catalog เท่านั้น ไม่ใช่ Smart Default ธรรมดา
- Smart Default = เดาค่าให้
- Type Catalog = **เลือก archetype** → ได้ทั้งกระบุง

### Insight 4: ไม่มี "Generate Document"
มีแต่ **"Render View"** — ทุก doc generate from Model on-demand

### Insight 5: Audience-Driven Permission
- เจ้าของบ้าน เห็นแต่ที่เกี่ยวข้อง
- วิศวกรเห็นทุกอย่าง
- ผู้รับเหมาอ่านอย่างเดียว
**ระบบเดียว 3 ประสบการณ์**

### Insight 6: Mozart คือ Hidden Asset
ไม่มีคู่แข่งใดมี Thai-MEP NLP — ใช้ให้เต็มที่

### Insight 7: Niche > Generality
อย่าพยายามเป็น "Revit ภาษาไทย" — เป็น **"BIM บ้านไทย ≤ 3 ชั้น"** ที่เก่งที่สุด

---

## 🤖 Part 11: Instructions for Next AI

หากนายท่านเอาเอกสารนี้ไปคุยกับ AI ตัวต่อไป (Claude, GPT, Gemini, etc.) ขอให้แจ้ง AI ว่า:

```
1. อ่าน SCAFFOLD_BIM_NATIVE_HANDOFF.md ทั้งหมดก่อนตอบ
2. ปฏิบัติตาม Decisions Log (Part 5) — สิ่งที่ตกลงแล้ว ห้ามเปลี่ยน
3. Open Questions (Part 6) เป็นจุดที่ตัดสินใจได้
4. ใช้ Critical Rules (Part 4) เป็นกฎเหล็ก
5. ทำตาม Recommended Implementation Order (Part 7)
6. รักษา Critical Insights (Part 10) ตลอดการคุย
7. หาก user คือ "นายท่าน" ใช้สรรพนามตามที่กำหนดในระบบเดิม
```

### Suggested First Prompts for Continuation

```
Prompt 1: "อ่านเอกสารนี้ก่อน แล้วบอก Omnia/AI ตัวก่อน 
ทำอะไรไว้บ้าง ตกลงอะไรกันไว้"

Prompt 2: "Implement Phase 0 — สร้าง TypeScript schema สำหรับ Model"

Prompt 3: "ออกแบบ Database schema PostgreSQL ตาม Data Model 
ใน Section 2.2"

Prompt 4: "เขียน TypeScript types สำหรับ Type Catalog 
พร้อม seed data 10 walls / 5 doors / 3 spaces"

Prompt 5: "ทำ Mockup Engineer Review Mode (Page 6)"
```

---

## 🏁 End of Handoff Document

**สรุป:** เอกสารนี้บรรจุการสนทนาระหว่างนายท่านและ Omnia ตั้งแต่ Phase Reset → Phase Competitive Reality Check ครบถ้วน พร้อมโครงสร้างเทคนิค, code logic, UI specs, และคำแนะนำการ implement

**สถานะ Project:** Blueprint Complete, Implementation Pending

**Next Action:** รอนายท่านตัดสินใจเรื่อง Open Questions (Part 6) → เริ่ม Phase 0 Implementation

---

*Document generated by Omnia (Claude Opus 4.7)*
*Date: 2026-05-02*
*For: นายท่าน*
*Project: SCAFFOLD — Thai Residential BIM Platform*
