# 🏛️ SCAFFOLD BIM-Native — Appendix to Handoff v2

> **ไฟล์เสริม (Appendix) ของ SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md**
> ครอบคลุม: Code examples (recovered v1), Catalog by discipline, Agentic RAG (แก้ไข), Infrastructure, Golden Test Case
> อ่านคู่กับ v2 เสมอ — ไฟล์นี้ไม่ standalone

---

## 📋 Appendix Metadata

| Field | Value |
|---|---|
| **Parent Document** | SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md |
| **Author** | Omnia (Claude Opus 4.7) |
| **Date** | 2026-05-02 |
| **Purpose** | เติม Code examples, Catalog detail, Agentic RAG architecture, Infra specs, และ Golden Test Case |

---

# Appendix A — Recovered Code Examples (from v1)

> เนื้อหาส่วนนี้ถูก recover จาก SCAFFOLD_BIM_NATIVE_HANDOFF.md (v1) เพื่อให้ v2 เป็น **true superset**

## A.1 Data Model (TypeScript Interfaces)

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

## A.2 Property\<T\> Pattern

```typescript
enum PropertyStatus {
  CONFIRMED = 'confirmed',
  DEFAULT = 'default',
  UNKNOWN = 'unknown',
  ENGINEER_ONLY = 'engineer_only',
  CALCULATED = 'calculated',
}

interface Property<T> {
  value: T;
  status: PropertyStatus;
  source: 'user' | 'system_default' | 'type_catalog' | 'calculation' | 'engineer';
  confidence: number;            // 0.0 - 1.0
  last_modified: timestamp;
  modified_by: UUID;
}

// Example: Wall with Property<T> tracking
interface Wall {
  id: UUID;
  type_id: string;
  thickness: Property<number>;     // {value: 100, status: DEFAULT, source: type_catalog}
  height: Property<number>;
  fire_rating: Property<number>;   // {value: 60, status: DEFAULT, source: type_catalog}
  load_bearing: Property<boolean>; // {status: ENGINEER_ONLY}
}
```

**DB mapping (reconcile with DB Handoff):**
Property\<T\> maps to the **`bim.assumptions` table** — NOT embedded in each element table:

```
bim.assumptions:
  id UUID PK
  project_id UUID FK → bim.projects
  spec_version INT
  source_table TEXT          -- e.g. 'room_elements'
  source_row_id UUID         -- e.g. the wall row UUID
  field_name TEXT             -- e.g. 'thickness'
  value_json JSONB            -- e.g. {"value": 100}
  status TEXT                 -- 'confirmed' | 'default' | 'unknown' | 'engineer_only' | 'calculated'
  source TEXT                 -- 'user' | 'system_default' | 'type_catalog' | 'calculation' | 'engineer'
  confidence REAL
  modified_by UUID
  modified_at TIMESTAMPTZ
```

## A.3 Type Catalog (Full Thai Example)

```typescript
interface WallType {
  code: string;
  name: string;
  thickness: number;      // mm
  layers: MaterialLayer[];
  fire_rating: number;    // minutes
  acoustic_rating: number; // dB
  thermal_u_value: number; // W/m²K
  cost_per_sqm: number;   // THB
  applicable_for: string[];
}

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
    acoustic_rating: 35,
    thermal_u_value: 3.2,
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
    acoustic_rating: 45,
    thermal_u_value: 2.1,
    cost_per_sqm: 1450,
    applicable_for: ['exterior'],
  },
];
```

## A.4 BriefModeService (Full Python)

```python
class BriefModeService:
    """Brief Mode: Chat → Initial Model (LOD 100-200)"""

    REQUIRED_QUESTIONS = [
        'land_area_sqw',
        'occupants',
        'orientation',
    ]

    DEFAULT_VALUES = {
        # Architecture
        'wall_thickness_interior': 100,
        'wall_thickness_exterior': 200,
        'ceiling_height': 2700,
        'floor_to_floor': 3500,
        'roof_overhang': 1000,
        # Electrical
        'outlets_per_bedroom': 4,
        'outlets_per_bathroom': 1,
        'outlets_per_kitchen': 8,
        'lights_per_room_per_sqm': 0.15,
        # Sanitary
        'water_demand_per_person': 200,
        'reserve_days': 1,
        'septic_retention_days': 1.5,
        # Civil
        'soil_bearing_default': 80,
        'concrete_grade': 'fc24',
        'rebar_grade': 'SD40',
        # 47 total defaults...
    }

    async def process_brief(self, user_text: str) -> InitialModel:
        extracted = await self.nlp.extract({
            'floors': int,
            'bedrooms': int,
            'bathrooms': int,
            'kitchen_type': 'heavy' | 'light',
            'budget': float,
            'parking': int,
            'special_requests': List[str],
        }, from_text=user_text)

        missing = self.identify_missing(extracted)

        if missing:
            return BriefResponse(
                status='need_input',
                questions=missing,
                preview_model=self.generate_preliminary(extracted),
            )

        model = await self.generate_initial_model(
            spec=extracted,
            defaults=self.DEFAULT_VALUES,
        )

        for prop in model.iterate_properties():
            if prop.was_user_set:
                prop.status = PropertyStatus.CONFIRMED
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

## A.5 EventBus (Cross-Discipline Sync)

```python
class EventBus:
    """Cross-discipline coordination via events"""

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
            HVACDiscipline.recalculate_load,
        ],
        'wall.type_changed': [
            CivilDiscipline.recheck_load_path,
            EnergyService.recalculate_u_value,
        ],
    }

    async def emit(self, event_type: str, payload: dict):
        subscribers = self.SUBSCRIBERS.get(event_type, [])
        results = await asyncio.gather(*[
            subscriber(payload) for subscriber in subscribers
        ])
        for result in results:
            if result.warnings:
                await self.warning_service.add(result.warnings)
        await self.notify_ui({
            'event': event_type,
            'affected_views': self.compute_affected_views(results),
        })
```

## A.6 ValidationEngine (Full Rules)

```python
class ValidationEngine:
    """Deterministic code-based validation. LLM NEVER decides Pass/Fail."""

    RULES = {
        'electrical': [
            BathroomMustHaveRcboRule,
            VoltageDropMaxRule,         # < 5%
            ConductorAmpacityRule,
            DedicatedCircuitRule,       # heavy loads
        ],
        'sanitary': [
            PipeSlopeMinRule,           # 1/100
            VentRequiredRule,
            PipeVelocityMaxRule,        # 2.4 m/s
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

## A.7 RBAC Permission Matrix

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
        'can_edit': [],
        'can_generate_doc': ['contractor_pack'],
        'cannot': ['edit_anything'],
    },
}
```

## A.8 UI/UX Specifications (Per Page)

### Site Map (8 ส่วน): Entry → Brief → Canvas 2D/3D → Schedule → Engineer Review → Validation → Document Center → Packages & Audit

### Page 1: Entry / Project List
```
┌──────────────────────────────────────────────┐
│  SCAFFOLD                          [Login]    │
├──────────────────────────────────────────────┤
│   [+ New Project]                             │
│   Recent Projects:                            │
│   ┌────────┐ ┌────────┐ ┌────────┐           │
│   │บ้าน A   │ │บ้าน B   │ │บ้าน C   │          │
│   │v3       │ │v1       │ │v7       │         │
│   │LOD 300  │ │LOD 200  │ │LOD 100  │         │
│   └────────┘ └────────┘ └────────┘           │
└──────────────────────────────────────────────┘
```

### Page 2: Brief Mode
- Left (60%): Chat conversation
- Right (40%): Live model preview
- Critical: AI ถาม ≤5 คำถาม, preview ทันทีไม่รอตอบครบ

### Page 3: Canvas 2D (Main Workspace)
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

### Page 4: Canvas 3D — Orbit, discipline filter, section box, clash highlight
### Page 5: Schedule — Filter/sort/inline-edit tabular view
### Page 6: Engineer Review — fill ENGINEER_ONLY props + comment + sign-off
### Page 7: Validation Report — critical/warning/info with jump-to-object
### Page 8: Document Center — 16 docs × 4 disciplines + packages
### Page 9: Audit — append-only log + legal export

## A.9 Critical Insights (7 Items from v1)

### Insight 1: BIM ไม่ใช่ Drawing Tool
> "BIM = การจัดการสารสนเทศของอาคาร — คำสำคัญคือ Information ไม่ใช่ Drawing"

### Insight 2: Object Has 3 Layers
```
Layer 1: GEOMETRY     (shape, size, position)
Layer 2: SEMANTICS    (นี่คือ "ผนังภายใน" "เสา load-bearing")
Layer 3: PROPERTIES   (material, fire-rating, U-value)
```
ขาดชั้นไหนชั้นหนึ่งคือไม่ใช่ BIM

### Insight 3: Type Catalog คือ Gold
- Smart Default = เดาค่าให้
- Type Catalog = **เลือก archetype** → ได้ทั้งกระบุง

### Insight 4: ไม่มี "Generate Document" — มีแต่ "Render View"
ทุก doc generate from Model on-demand + add_qr_code(traceback_url) ทุกฉบับ

### Insight 5: Audience-Driven Permission
ระบบเดียว 3 ประสบการณ์ (Owner / Engineer / Contractor)

### Insight 6: Mozart คือ Hidden Asset
ไม่มีคู่แข่งใดมี Thai-MEP NLP

### Insight 7: Niche > Generality
เป็น "BIM บ้านไทย ≤ 3 ชั้น" ที่เก่งที่สุด — ไม่ใช่ "Revit ภาษาไทย"

## A.10 Decisions Log (v1 — ตกลงกันแล้ว)

| # | Decision | Rationale |
|---|---|---|
| D1 | BIM-Native UX ไม่ใช่ Form-Centric | ลด input explosion problem |
| D2 | Brief Mode ถามแค่ 3 คำถาม | ลด friction |
| D3 | Type Catalog เป็นหัวใจ | 1 click → 20+ properties |
| D4 | 3-tier Audience | ลด cognitive load ต่อคน |
| D5 | Document = View of Model | ไม่มี out-of-sync |
| D6 | LOD Progressive (100→500) | ปรับขั้นตามความพร้อม |
| D7 | Property Status pattern | Trace ได้ + ส่งวิศวกรเฉพาะที่จำเป็น |
| D8 | Niche: Thai ≤ 3 floors | หลีกเลี่ยง ARCHITEChTURES |
| D9 | Reuse Mozart MEP | Asset ที่ฝรั่งไม่มี |
| D10 | IFC 4.3 output | Compatible กับ Revit/ArchiCAD |
| D11 | LLM extract/explain only | Liability + determinism |
| D12 | Auto-default 47 fields | UX win |

---

# Appendix B — Type Catalog by Discipline

> ตอบประเด็นนายท่าน: Catalog ต้องแยก discipline

**Storage:** ทุก discipline ใช้ตาราง `bim.catalog_entries` เดียว โดยแยกด้วย `kind` column
แต่ `data` (JSONB) schema ต่างกันต่อ kind — ตัวอย่างด้านล่างเป็น **contract ที่ต้อง validate ด้วย app code**

## B.1 Architecture Catalog

### kind = 'wall_type'
```json
{
  "code": "W1",
  "name": "ผนังภายในก่ออิฐครึ่งแผ่น",
  "data": {
    "thickness_mm": 100,
    "layers": [
      {"material": "brick", "thickness_mm": 70},
      {"material": "plaster", "thickness_mm": 15}
    ],
    "fire_rating_min": 60,
    "acoustic_rating_db": 35,
    "thermal_u_value": 3.2,
    "cost_per_sqm_thb": 850,
    "applicable_for": ["interior", "partition"],
    "standard_ref": "มอก. 77-2545"
  }
}
```

### kind = 'door_type'
```json
{
  "code": "D1",
  "name": "ประตูไม้อัดภายใน",
  "data": {
    "width_mm": 800,
    "height_mm": 2000,
    "material": "plywood_hollow",
    "fire_rating_min": 0,
    "hardware": "lever_handle",
    "swing_direction": "inward",
    "cost_per_unit_thb": 3500,
    "applicable_for": ["bedroom", "bathroom"]
  }
}
```

### kind = 'window_type'
```json
{
  "code": "WN1",
  "name": "หน้าต่างบานเลื่อนอลูมิเนียม",
  "data": {
    "width_mm": 1500,
    "height_mm": 1100,
    "sill_height_mm": 900,
    "frame_material": "aluminum",
    "glass_type": "clear_6mm",
    "u_value": 5.8,
    "shgc": 0.82,
    "cost_per_unit_thb": 4200,
    "applicable_for": ["bedroom", "living"]
  }
}
```

### kind = 'floor_finish'
```json
{
  "code": "FL1",
  "name": "กระเบื้องเซรามิก 40×40",
  "data": {
    "material": "ceramic_tile",
    "size_mm": "400x400",
    "thickness_mm": 8,
    "slip_resistance": "R10",
    "cost_per_sqm_thb": 350,
    "applicable_for": ["living", "bedroom", "kitchen"],
    "standard_ref": "มอก. 2398-2560"
  }
}
```

## B.2 Electrical Catalog

### kind = 'circuit_breaker'
```json
{
  "code": "MCB-20A",
  "name": "MCB 1P 20A C-curve",
  "data": {
    "poles": 1,
    "rated_current_a": 20,
    "trip_curve": "C",
    "breaking_capacity_ka": 6,
    "brand_default": "Schneider",
    "cost_per_unit_thb": 250,
    "standard_ref": "IEC 60898-1"
  }
}
```

### kind = 'cable_type'
```json
{
  "code": "THW-2.5",
  "name": "สาย THW 1×2.5 mm²",
  "data": {
    "conductor_material": "copper",
    "cross_section_sqmm": 2.5,
    "insulation": "PVC",
    "voltage_rating_v": 450,
    "ampacity_in_conduit_a": 21,
    "resistance_ohm_per_km": 7.41,
    "cost_per_m_thb": 12,
    "standard_ref": "มอก. 11-2553"
  }
}
```

### kind = 'outlet_type'
```json
{
  "code": "OUT-2G",
  "name": "เต้ารับคู่ 16A มีกราวด์",
  "data": {
    "receptacle_count": 2,
    "rated_current_a": 16,
    "grounding": true,
    "mounting": "flush",
    "cost_per_unit_thb": 120,
    "standard_ref": "มอก. 166-2549"
  }
}
```

### kind = 'light_fixture'
```json
{
  "code": "LED-DL6",
  "name": "ดาวน์ไลท์ LED 6W",
  "data": {
    "wattage_w": 6,
    "lumen": 480,
    "color_temp_k": 4000,
    "cri": 80,
    "mounting": "recessed",
    "cutout_mm": 90,
    "cost_per_unit_thb": 180,
    "standard_ref": "มอก. 2489-2561"
  }
}
```

## B.3 Sanitary Catalog

### kind = 'pipe_material'
```json
{
  "code": "PVC-C13",
  "name": "ท่อ PVC ชั้น 13.5 ขนาด 4 นิ้ว",
  "data": {
    "nominal_size_inch": 4,
    "outer_diameter_mm": 114,
    "inner_diameter_mm": 105.6,
    "pressure_class": "13.5",
    "material": "PVC",
    "max_pressure_bar": 13.5,
    "roughness_c": 150,
    "cost_per_m_thb": 85,
    "standard_ref": "มอก. 17-2561"
  }
}
```

### kind = 'sanitary_fixture'
```json
{
  "code": "WC-S",
  "name": "สุขภัณฑ์ชักโครกนั่งราบ",
  "data": {
    "type": "water_closet",
    "flush_type": "siphon",
    "flush_volume_l": 6,
    "trap_size_mm": 100,
    "wsfu": 4,
    "dfu": 4,
    "min_vent_size_inch": 2,
    "cost_per_unit_thb": 3500,
    "standard_ref": "มอก. 792-2554"
  }
}
```

### kind = 'water_tank'
```json
{
  "code": "TANK-1000",
  "name": "ถังเก็บน้ำ PE 1000 ลิตร",
  "data": {
    "capacity_l": 1000,
    "material": "polyethylene",
    "diameter_mm": 1120,
    "height_mm": 1400,
    "weight_empty_kg": 25,
    "weight_full_kg": 1025,
    "inlet_size_inch": 1,
    "outlet_size_inch": 1,
    "cost_per_unit_thb": 4500
  }
}
```

## B.4 Civil Catalog

### kind = 'concrete_grade'
```json
{
  "code": "C24",
  "name": "คอนกรีตกำลังอัด 240 ksc",
  "data": {
    "fc_mpa": 24,
    "fc_ksc": 240,
    "ec_mpa": 23200,
    "slump_cm": "7.5-10",
    "max_aggregate_mm": 19,
    "cost_per_cum_thb": 2200,
    "standard_ref": "มาตรฐาน วสท. + มยผ. 1332-57"
  }
}
```

### kind = 'rebar_grade'
```json
{
  "code": "SD40",
  "name": "เหล็กเส้นกลม SD40",
  "data": {
    "yield_strength_mpa": 400,
    "ultimate_strength_mpa": 570,
    "elongation_pct": 9,
    "available_diameters_mm": [6, 9, 12, 16, 20, 25],
    "cost_per_kg_thb": 28,
    "standard_ref": "มอก. 24-2559"
  }
}
```

### kind = 'soil_profile'
```json
{
  "code": "SOIL-BKK-SOFT",
  "name": "ดินเหนียวอ่อน กรุงเทพ (default)",
  "data": {
    "bearing_capacity_kpa": 80,
    "bearing_capacity_tsqm": 8,
    "classification": "CH (fat clay)",
    "water_table_m": 1.5,
    "requires_pile": false,
    "note": "ค่า default สำหรับ กทม. ต้องทดสอบจริงก่อนก่อสร้าง",
    "status": "engineer_only"
  }
}
```

---

# Appendix C — Agentic RAG Architecture (แก้ไข v2 Part C.4)

> ปรับปรุงจาก v2: เปลี่ยนจาก **static RAG** → **Agentic RAG** ตามข้อเสนอแนะนายท่าน
> ตอบคำถาม: "ถ้า RAG เข้าถึง code ได้ มันจะไม่พ้น secret ใช่มั้ย"

## C.1 ทำไมต้องเปลี่ยนจาก RAG → Agentic RAG

**ปัญหาของ RAG ธรรมดา:**

```
User: "ทำไม voltage drop ห้องนี้สูง?"

RAG ธรรมดา:
  ✅ ค้น วสท. 2001-56 ได้ → "voltage drop ≤ 5%"
  ❌ ค้น DB calc_results ไม่ได้ → ไม่รู้ว่าค่าจริง = 5.8%
  ❌ ค้น formula ไม่ได้ → ไม่รู้ว่า ΔV = (2 × L × I × R) / 1000
  
  ผลลัพธ์: ตอบได้แค่ "ตามมาตรฐาน voltage drop ต้องไม่เกิน 5%"
           ← ไม่มีประโยชน์ เพราะไม่บอกว่าทำไม "ห้องนี้" สูง
```

**Agentic RAG แก้ปัญหานี้:**

```
User: "ทำไม voltage drop ห้องนี้สูง?"

Agentic RAG:
  Step 1: Agent วิเคราะห์คำถาม → ต้องการ 3 ข้อมูล
  Step 2: เลือก Tool → DB Query + Standard Search + Formula Lookup
  Step 3: รวมทุกอย่าง → ตอบเฉพาะเจาะจง:

  "Voltage drop ห้อง Master Bedroom ชั้น 2 = 5.8%
   เกินมาตรฐาน วสท. 2001-56 §x.x.x ที่กำหนดไว้ ≤ 5%
   สาเหตุ: ระยะสายจาก MDB = 32m, ขนาดสาย 2.5mm²
   แนะนำ: เพิ่มขนาดสายเป็น 4mm² จะลด drop เหลือ 3.2%"
```

## C.2 Agentic RAG Architecture for SCAFFOLD

```
User Query
    │
    ▼
┌────────────────────────────────────────────────────────────────┐
│  ORCHESTRATOR (LLM — Claude Sonnet / Gemini Pro)              │
│                                                                │
│  1. วิเคราะห์คำถาม → กำหนด Plan                                │
│  2. เลือก Tools ที่ต้องใช้                                      │
│  3. เรียก Tools ตามลำดับ                                        │
│  4. ตรวจสอบ: ข้อมูลพอหรือยัง? → ถ้าไม่พอ loop เรียก Tool เพิ่ม   │
│  5. สังเคราะห์คำตอบ พร้อม citation                              │
│  6. Return พร้อม source trace                                  │
│                                                                │
│  Tools Available (whitelisted):                                │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Tool 1: DB Reader          (read-only SQL)              │  │
│  │ Tool 2: Standard Retriever (vector search)              │  │
│  │ Tool 3: Formula Reference  (lookup table, NOT code)     │  │
│  │ Tool 4: Catalog Lookup     (bim.catalog_entries)        │  │
│  │ Tool 5: Validation Reader  (bim.validation_results)     │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                │
│  Tools BLOCKED (hardcoded deny list):                          │
│  ❌ Write to any table                                         │
│  ❌ Access source code / environment variables                 │
│  ❌ Access admin.users / admin.auth_sessions                   │
│  ❌ Access audit.* tables                                      │
│  ❌ Access other users' projects                               │
│  ❌ Call external APIs                                          │
│  ❌ Execute arbitrary Python/SQL                               │
└────────────────────────────────────────────────────────────────┘
```

## C.3 Security Sandbox (ตอบคำถาม Secret Exposure)

**หลักการ: Agent ไม่เห็น code — เห็นแค่ผลลัพธ์ของ code**

### Layer 1: Separate DB Role

```sql
-- Agent ใช้ role นี้เท่านั้น — ไม่ใช่ app role
CREATE ROLE agent_reader;

-- เฉพาะ SELECT บน table ที่อนุญาต
GRANT SELECT ON bim.calc_results TO agent_reader;
GRANT SELECT ON bim.rooms TO agent_reader;
GRANT SELECT ON bim.room_elements TO agent_reader;
GRANT SELECT ON bim.validation_results TO agent_reader;
GRANT SELECT ON bim.catalog_entries TO agent_reader;
GRANT SELECT ON bim.document_chunks TO agent_reader;

-- ห้ามเด็ดขาด
REVOKE ALL ON admin.users FROM agent_reader;
REVOKE ALL ON admin.auth_sessions FROM agent_reader;
REVOKE ALL ON audit.audit_events FROM agent_reader;

-- Row-level: เห็นเฉพาะ project ที่ user มีสิทธิ์
ALTER TABLE bim.rooms ENABLE ROW LEVEL SECURITY;
CREATE POLICY agent_project_filter ON bim.rooms
  FOR SELECT TO agent_reader
  USING (project_id = current_setting('app.current_project_id')::uuid);
```

### Layer 2: Tool Contract (ไม่ใช่ Arbitrary SQL)

```python
class AgentDbReader:
    """
    Agent เรียก method — ไม่ได้เขียน SQL เอง
    ทุก query สร้างจาก parameterized template
    """

    ALLOWED_QUERIES = {
        'get_calc_result': """
            SELECT field_name, value, unit, formula_ref
            FROM bim.calc_results
            WHERE room_id = :room_id AND run_id = :run_id
        """,
        'get_room_elements': """
            SELECT element_type, type_code, props_json
            FROM bim.room_elements
            WHERE room_id = :room_id
        """,
        'get_validation_issues': """
            SELECT rule_code, severity, message, suggestion
            FROM bim.validation_results
            WHERE run_id = :run_id AND room_id = :room_id
        """,
    }

    async def execute(self, query_name: str, params: dict) -> list[dict]:
        if query_name not in self.ALLOWED_QUERIES:
            raise PermissionError(f"Query '{query_name}' not allowed")
        
        sql = self.ALLOWED_QUERIES[query_name]
        async with self.pool.acquire() as conn:
            # Force agent_reader role
            await conn.execute("SET ROLE agent_reader")
            await conn.execute(
                f"SET app.current_project_id = '{params['project_id']}'"
            )
            rows = await conn.fetch(sql, **params)
        return [dict(row) for row in rows]
```

### Layer 3: Formula Reference (ไม่ใช่ Source Code)

```python
class FormulaReference:
    """
    Agent เห็น "reference card" ของสูตร — ไม่เห็น implementation
    เหมือนเปิดตำราดู ไม่ใช่เปิด source code
    """

    FORMULAS = {
        'voltage_drop': {
            'name': 'Voltage Drop',
            'formula': 'ΔV = (2 × L × I × ρ) / (A × 1000)',
            'variables': {
                'L': 'cable length (m)',
                'I': 'current (A)',
                'ρ': 'resistivity (Ω·mm²/m)',
                'A': 'conductor cross-section (mm²)',
            },
            'limit': '≤ 5% (วสท. 2001-56)',
            'standard_ref': 'วสท. 2001-56 §x.x.x',
        },
        'pipe_velocity': {
            'name': 'Pipe Flow Velocity',
            'formula': 'v = Q / A = Q / (π × d² / 4)',
            'variables': {
                'Q': 'flow rate (m³/s)',
                'd': 'internal diameter (m)',
            },
            'limit': '≤ 2.4 m/s (supply), ≤ 1.2 m/s (drain)',
            'standard_ref': 'ASPE Data Book Vol.2',
        },
        # ... ทุกสูตรใน formula_registry
    }

    def lookup(self, formula_name: str) -> dict | None:
        return self.FORMULAS.get(formula_name)
```

**สรุป: Agent ไม่เห็น `app/calculators/voltage_drop.py` — เห็นแค่ "reference card" ที่บอกว่าสูตรอะไร ค่าอะไร limit เท่าไหร่**

## C.4 Agentic RAG vs Pure RAG — Decision Matrix

| Criteria | Pure RAG (v2 เดิม) | Agentic RAG (แก้ไข) | Winner |
|---|---|---|---|
| ค้นมาตรฐาน | ✅ | ✅ | เสมอ |
| อ่านค่าจริงจาก DB | ❌ | ✅ | Agentic |
| อ้างอิงสูตร | ❌ | ✅ | Agentic |
| ตอบเฉพาะเจาะจง | ❌ | ✅ | Agentic |
| Cost | ต่ำ (~฿0.01/req) | สูงกว่า (~฿0.05/req) | RAG |
| Secret exposure risk | ต่ำมาก | **ต้องคุมด้วย sandbox** | RAG |
| Implementation complexity | ง่าย | ปานกลาง | RAG |
| User value | ต่ำ (แค่ quote มาตรฐาน) | **สูงมาก** (ตอบได้ว่าทำไม) | Agentic |

**คำตัดสิน: ใช้ Agentic RAG** — แต่ต้อง implement sandbox (Layer 1-3) ก่อนเปิดใช้งาน

## C.5 Agentic RAG — Token Cost Control

Agentic RAG มี cost สูงกว่า pure RAG เพราะ:
- LLM ต้องวางแผน (1 call)
- เรียก tools 2-5 ครั้ง
- สังเคราะห์คำตอบ (1 call)

**รวม: ~3-7 LLM calls ต่อ 1 คำถาม**

**Control strategy:**

```python
class AgenticRagCostController:
    MAX_TOOL_CALLS_PER_QUESTION = 5
    MAX_TOKENS_PER_QUESTION = 8000
    CACHE_TTL_SECONDS = 300  # 5 min

    async def answer(self, question: str, context: dict) -> AgentResponse:
        # Step 1: Check cache (same question + same model state)
        cache_key = hash(question + context['spec_version'])
        cached = await self.cache.get(cache_key)
        if cached:
            return cached  # ฿0

        # Step 2: Run agent with limits
        response = await self.orchestrator.run(
            question=question,
            tools=self.allowed_tools,
            max_iterations=self.MAX_TOOL_CALLS_PER_QUESTION,
            max_tokens=self.MAX_TOKENS_PER_QUESTION,
            stop_if_confident=True,  # หยุดเร็วถ้าได้คำตอบแล้ว
        )

        # Step 3: Cache result
        await self.cache.set(cache_key, response, ttl=self.CACHE_TTL_SECONDS)

        # Step 4: Log cost
        await self.log_cost(question, response.total_tokens, response.model)

        return response
```

---

# Appendix D — Infrastructure & DevOps

## D.1 Language Stack (Locked)

| Layer | Language | Version | Rationale |
|---|---|---|---|
| Backend API | **Python 3.12+** | FastAPI 0.110+ | Mozart precedent + async |
| Frontend | **TypeScript 5+** | React 18 | Team familiarity |
| Database | PostgreSQL 16 | via Neon serverless | pgvector + multi-schema |
| IaC | Terraform | latest | Cloud Run + R2 |
| Migration | Python (Alembic) | — | SQLAlchemy integration |

## D.2 Gateway Architecture

```
Internet
    │
    ▼
┌──────────────────────────────────────┐
│  Cloudflare (CDN + WAF + DDoS)      │
│  • SSL termination                   │
│  • Rate limiting (global)             │
│  • Bot protection                    │
└─────────────┬────────────────────────┘
              │
              ▼
┌──────────────────────────────────────┐
│  Nginx (Reverse Proxy)               │
│  ─────────────────────────────────   │
│  location /api/ → FastAPI:8000       │
│  location /ws/  → FastAPI:8000 (WS)  │
│  location /     → React Static (R2)  │
│                                      │
│  Config:                             │
│  • client_max_body_size 50m          │
│  • proxy_read_timeout 120s           │
│  • WebSocket upgrade headers         │
│  • gzip on (text/html, app/json)     │
│  • X-Request-ID header injection     │
└─────────────┬────────────────────────┘
              │
              ▼
┌──────────────────────────────────────┐
│  FastAPI (Application Server)        │
│  ─────────────────────────────────   │
│  Middleware stack:                    │
│  1. RequestIdMiddleware              │
│  2. CORSMiddleware                   │
│  3. AuthMiddleware (JWT RS256)       │
│  4. RateLimitMiddleware (per-user)   │
│  5. GovernanceMiddleware (Tier 4)    │
│  6. AuditMiddleware (log mutations)  │
│                                      │
│  Workers: uvicorn --workers 4        │
└──────────────────────────────────────┘
```

## D.3 Deployment

```
Development:
  docker compose up
  ├─ api (FastAPI + hot reload)
  ├─ worker (arq / celery)
  ├─ postgres (local, seeded)
  ├─ redis
  └─ frontend (vite dev server)

Production (Google Cloud Run — same as Mozart):
  ├─ api service (Cloud Run, min-instances=0, max=10)
  ├─ worker service (Cloud Run, min-instances=1)
  ├─ Neon PostgreSQL (serverless, asia-southeast1)
  ├─ Upstash Redis (serverless)
  ├─ Cloudflare R2 (file storage)
  └─ Cloudflare (CDN + DNS)
```

## D.4 CI/CD Pipeline (GitHub Actions)

```yaml
# .github/workflows/ci.yml
name: SCAFFOLD CI

on: [push, pull_request]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: ruff check src/backend/
      - run: mypy src/backend/ --strict
      - run: npx eslint src/frontend/

  test-db:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_PASSWORD: test
        ports: ['5432:5432']
    steps:
      - run: alembic upgrade head
      - run: pytest src/backend/tests/db/ -v

  test-api:
    runs-on: ubuntu-latest
    needs: test-db
    steps:
      - run: pytest src/backend/tests/api/ -v

  test-frontend:
    runs-on: ubuntu-latest
    steps:
      - run: npx vitest run

  deploy:
    if: github.ref == 'refs/heads/main'
    needs: [lint, test-db, test-api, test-frontend]
    steps:
      - run: gcloud run deploy scaffold-api --source .
```

---

# Appendix E — Golden Test Case: "บ้าน 1 หลัง"

> ตอบคำถามนายท่าน: test case ควรเป็นยังไง ถึงจะ test ระดับบ้าน 1 หลังให้ถูกมาตรฐาน

## E.1 Golden Input

```json
{
  "brief_text": "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน 4 คน จอดรถ 1 คัน",
  "land_area_sqw": 50,
  "occupants": 4,
  "orientation": "north",
  "floors": 2,
  "bedrooms": 3,
  "bathrooms": 2,
  "kitchen_type": "heavy",
  "budget_thb": 2500000,
  "parking": 1
}
```

## E.2 Expected Model Output (LOD 200)

```
Building:
  Name: "บ้านพักอาศัย 2 ชั้น"
  Floors: 2
  Total area: ~142 m² (±15%)

Floor 1:
  Living room:    ~24 m²
  Kitchen:        ~12 m² (heavy)
  Bathroom 1:     ~4 m²
  Car port:       ~15 m²
  Stair:          ~6 m²
  Corridor:       ~4 m²

Floor 2:
  Master bedroom: ~18 m²
  Bedroom 2:      ~14 m²
  Bedroom 3:      ~12 m²
  Bathroom 2:     ~4 m²
  Balcony:        ~6 m²
  Corridor:       ~6 m²

Defaults applied: 47
Confirmed by user: 8 (from brief text)
Engineer-only fields: ~200 (all DEFAULT status)
```

## E.3 Validation Rules — Expected Results

### Must PASS (Critical)

| Rule | Check | Expected |
|---|---|---|
| **SetbackCheck** | ระยะร่นหน้า ≥ 3m, ข้าง ≥ 2m, หลัง ≥ 2m (กทม.) | PASS (ที่ดิน 50 ตร.ว. = ~200m², พอถอยร่น) |
| **BuildingCoverage** | BCR ≤ 70% | PASS (142/200 = 71% → **WARNING** ถ้าเกิน) |
| **FloorToFloor** | ≥ 2.6m clear height (พ.ร.บ.ควบคุมอาคาร) | PASS (default 3.5m floor-to-floor - 0.2m slab = 3.3m clear) |
| **MinRoomArea** | ห้องนอน ≥ 9m² | PASS (smallest = 12m²) |
| **BathroomRCBO** | ทุก bathroom ต้องมี RCBO | PASS (auto-assigned) |
| **StairWidth** | ≥ 90cm | PASS (default) |

### Must WARN (Non-Critical)

| Rule | Check | Expected Warning |
|---|---|---|
| **SoilBearingDefault** | ใช้ค่า default 8 t/m² | ⚠ "ค่าดิน default กทม. — ต้องทดสอบก่อนก่อสร้าง" |
| **VoltageDropNearLimit** | สายยาวที่สุดอาจใกล้ 5% | ⚠ "ตรวจสอบ voltage drop ห้อง Master Bedroom ชั้น 2" |
| **SepticDefaultSize** | ใช้ค่า default 1.5 วัน retention | ⚠ "ขนาดบ่อเกรอะ default — วิศวกรตรวจสอบ" |
| **BudgetVsEstimate** | Budget 2.5M vs estimated ~2.3-2.7M | ⚠ "งบประมาณอาจตึง — แนะนำปรึกษาผู้รับเหมา" |

### Must FAIL (if input changes)

| Rule | Trigger | Expected Error |
|---|---|---|
| **MinRoomArea** | ถ้า bedroom 3 = 8m² | ❌ "ห้องนอนต้อง ≥ 9m² ตามกฎหมาย" |
| **SetbackViolation** | ถ้า land = 30 ตร.ว. | ❌ "ที่ดินเล็กเกินไป ไม่สามารถถอยร่นได้" |
| **OverBudget** | ถ้า budget = 1.5M | ❌ "งบประมาณต่ำกว่าประมาณการขั้นต่ำ" |

## E.4 Expected BOQ Output (±25% at LOD 200)

| Discipline | Estimated Range | Key Items |
|---|---|---|
| **Architecture** | ฿750K–1,050K | โครงสร้าง, ผนัง, หลังคา, ประตู, หน้าต่าง |
| **Electrical** | ฿250K–400K | สาย, breaker, เต้ารับ ~60 จุด, ไฟ ~25 จุด, MDB |
| **Sanitary** | ฿130K–220K | ท่อ PVC, fixtures 8 ตัว, ถังเก็บ 1000L, บ่อเกรอะ |
| **Civil** | ฿450K–750K | คอนกรีต ~25 m³, เหล็ก ~2000 kg, แบบหล่อ |
| **Total** | ฿1,580K–2,420K | |

## E.5 Expected Document Generation

| Document | Format | Must Contain | Must NOT Contain |
|---|---|---|---|
| Floor Plan | PDF | ทุกห้อง + ขนาด + ชื่อ | ค่าคำนวณวิศวกรรม |
| Load Schedule | XLSX | ทุกห้อง + โหลดรวม | ค่า default ที่ยังไม่ confirm |
| SLD | PDF | Main → Sub → Branch circuits | ค่า breaking capacity (engineer) |
| Pipe Layout | PDF | เส้นท่อ + fixture locations | ค่า hydraulic calc (engineer) |
| Arch BOQ | XLSX | รายการ + ราคา + ปริมาณ | ราคาแรงงาน (ใช้อัตราถัวเฉลี่ย) |
| **ALL documents** | ALL | PRELIMINARY watermark + QR | ❌ ไม่มี "APPROVED" stamp |

## E.6 Test Automation Strategy

```python
class GoldenTestHouse:
    """
    End-to-end test: Input brief → validate complete house
    Run after every Wave deployment
    """

    GOLDEN_INPUT = {
        'brief_text': 'บ้าน 2 ชั้น 3 ห้องนอน...',
        # ... full input from E.1
    }

    async def test_brief_to_model(self):
        """Wave 1: Brief → Model generation"""
        response = await self.api.post('/brief', json=self.GOLDEN_INPUT)
        model = response.json()

        # Structural checks
        assert model['floors'] == 2
        assert len(model['rooms']) >= 8
        assert model['lod_level'] == 200
        assert model['defaults_applied'] == 47

        # Area sanity
        total_area = sum(r['area'] for r in model['rooms'])
        assert 100 < total_area < 200  # reasonable for 50 sqw

    async def test_validation_rules(self):
        """Wave 2-3: Run validation on golden house"""
        report = await self.api.get(f'/validation/{self.project_id}')
        issues = report.json()['issues']

        critical = [i for i in issues if i['severity'] == 'critical']
        warnings = [i for i in issues if i['severity'] == 'warning']

        # No critical issues for valid input
        assert len(critical) == 0, f"Unexpected critical: {critical}"

        # Expected warnings
        warning_rules = {i['rule'] for i in warnings}
        assert 'SoilBearingDefault' in warning_rules
        assert 'SepticDefaultSize' in warning_rules

    async def test_boq_range(self):
        """Wave 3: BOQ within expected range"""
        boq = await self.api.get(f'/documents/generate?type=arch_boq_xlsx')
        total = boq.json()['grand_total_thb']

        assert 1_500_000 < total < 2_500_000

    async def test_document_generation(self):
        """Wave 4: All 16 documents generate without error"""
        for doc_type in DocumentGenerator.GENERATORS.keys():
            response = await self.api.post(
                f'/documents/generate',
                json={'type': doc_type, 'project_id': self.project_id}
            )
            assert response.status_code == 202  # accepted

            # Poll until complete
            export = await self.wait_for_export(response.json()['export_id'])
            assert export['status'] == 'completed'
            assert export['has_watermark'] == True  # LOD 200 = preliminary

    async def test_cross_discipline_clash(self):
        """Wave 2: Move a wall → check electrical/plumbing react"""
        # Move bathroom wall to overlap with electrical panel location
        result = await self.api.post('/canvas/move', json={
            'object_id': self.bathroom_wall_id,
            'position': {'x': 5.0, 'y': 3.0},  # overlapping panel
        })

        # Should succeed but generate clash warning
        assert result.json()['status'] == 'success'

        # Check clash detection fired
        warnings = await self.api.get(f'/validation/{self.project_id}')
        clash_warnings = [
            w for w in warnings.json()['issues']
            if w['rule'] in ('PipeBeamClashRule', 'ElectricalPanelLocationRule')
        ]
        assert len(clash_warnings) > 0

    async def test_agentic_rag_answer(self):
        """Wave 5: AI answers domain question correctly"""
        response = await self.api.post('/ai/ask', json={
            'project_id': self.project_id,
            'question': 'ทำไมถึงมี warning เรื่อง voltage drop?',
        })
        answer = response.json()

        # Must cite standard
        assert 'วสท' in answer['text'] or '2001-56' in answer['text']

        # Must reference actual values from model
        assert any(
            kw in answer['text']
            for kw in ['5%', 'voltage drop', 'mm²', 'สาย']
        )

        # Must have source trace
        assert len(answer['sources']) >= 2  # DB + standard
```

## E.7 Test Pyramid

```
                  /\
                 /  \     E2E: Golden House Test (1 test, runs weekly)
                /    \    - Full brief → model → validate → docs
               /──────\
              /        \  Integration: Cross-discipline (10 tests, per PR)
             /          \ - Wall move → electrical react
            /            \ - Room resize → sanitary react
           /──────────────\
          /                \ API: Service layer (50 tests, per PR)
         /                  \ - BriefModeService, CanvasEditService
        /                    \ - ValidationService, DocumentService
       /──────────────────────\
      /                        \ Unit: Pure functions (200+ tests, per PR)
     /                          \ - Calculators, Type Catalog, Governance
    /____________________________\
```

---

# Appendix F — v1 Success Criteria (Preserved)

## F.1 MVP Success Criteria

- [ ] User พิมพ์ "บ้าน 2 ชั้น 3 ห้องนอน" → ได้ Floor Plan ใน <30 วินาที
- [ ] AI ถามไม่เกิน 5 คำถามใน Brief Mode
- [ ] เจ้าของบ้านใช้ได้โดยไม่ต้องเทรน
- [ ] วิศวกรเปิด Engineer Mode ได้ทันที
- [ ] ทุก output มี watermark + QR + audit log
- [ ] Cross-discipline clash detection ทำงาน real-time
- [ ] Export DXF เปิดใน AutoCAD ได้ถูกต้อง 100%

## F.2 Quality Gates

- [ ] ทุก property มี source trace ได้
- [ ] ทุก calculation deterministic (same input = same output)
- [ ] ทุก document re-generate ได้ ไม่ต้องเก็บไฟล์
- [ ] LOD upgrade ไม่ต้อง regenerate model จากศูนย์

## F.3 Legal/Liability Gates

- [ ] Disclaimer แสดงทุก export
- [ ] Engineer sign-off lock object after approval
- [ ] Audit log append-only, traceable
- [ ] PRELIMINARY watermark for LOD < 300

---

# Appendix G — Reference Documents

| # | Document | Relevance |
|---|---|---|
| 1 | SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md | **Parent** — อ่านก่อนไฟล์นี้ |
| 2 | SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md | DB schema + decisions |
| 3 | SCAFFOLD_01_formula_registry.txt | สูตรคำนวณทุก discipline |
| 4 | SCAFFOLD_02_document_engine_spec.txt | Document engine spec |
| 5 | SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt | Text-to-2D pipeline |
| 6 | SCAFFOLD_04_special_standards_handbook.txt | Standards reference |
| 7 | civil_formulas.md | Civil engineering formulas |
| 8 | sanitary_formulas.md | Sanitary formulas |
| 9 | combined_edge_cases.md | 12 cross-discipline edge cases |
| 10 | ACA_Mozart_KNOWHOW.md | Mozart system knowledge |
| 11 | ADR-001 to ADR-012 | Architecture decisions |

---

*Appendix generated by Omnia (Claude Opus 4.7)*
*Date: 2026-05-02*
*Companion to: SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md*
*Project: SCAFFOLD — Thai Residential BIM Platform*
