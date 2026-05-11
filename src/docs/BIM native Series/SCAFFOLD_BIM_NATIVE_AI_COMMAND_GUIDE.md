# SCAFFOLD BIM Native — AI Command Guide

> **Purpose:** Complete specification of how users (Owner / Engineer / Contractor / Developer) command SCAFFOLD's AI to create and refine BIM models.
> **Companion to:** `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` (what gets produced) + `SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md` (post-creation handoff)
> **Reference:** `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (architecture), `SCAFFOLD_01_formula_registry.txt` (calculation reference), `ACA_Mozart_KNOWHOW.md` (Mozart precedent)
> **Version:** 1.0 (2026-05)
> **Audience:** AI agents implementing the Brief/Detailed/Structured pipelines; frontend developers building chat UI

---

## Table of Contents

```
0. How to Read This Guide
1. Command Philosophy (4 principles)
2. The Three Tier Model (Brief / Detailed / Structured)
3. Mode Selection Rules
4. TIER 1 — Brief Mode (Thai conversational)
5. TIER 2 — Detailed Mode (Mozart-style structured prompt)
6. TIER 3 — Structured Input (JSON / Form / Spreadsheet)
7. Cross-Tier Mode Switching
8. Discipline-Specific Prompt Templates
9. AI Inference Rules (what AI guesses vs asks)
10. Edge Cases & Ambiguity Handling
11. Confidence Scoring
12. Error Recovery
13. Prompt Engineering Best Practices
14. Integration with Document Catalog
15. Versioning
```

---

## 0. How to Read This Guide

Each tier section follows the same template:

```
Tier N — Mode name
├─ Use case          When this tier fits
├─ Audience          Who uses it
├─ Input format      What the user provides
├─ AI behavior       How AI processes it
├─ Output            What gets created in the model
├─ Confidence band   Resulting LOD level
├─ Templates         Concrete prompt examples (with annotations)
├─ Limitations       What this tier cannot do
└─ Pipeline          Backend processing flow
```

**For AI agents:** When implementing the conversational layer, read the relevant tier end-to-end. Templates in section 8 are copy-paste ready.

**For UX designers:** Tier choice should be **automatic** — user shouldn't see "Brief mode vs Detailed mode" toggle. UI infers from input length and structure.

---

## 1. Command Philosophy

### 1.1 Four Principles

#### Principle 1: AI creates the model, not the document

```
WRONG (Mozart pattern):
   User prompt → AI → document
   
RIGHT (SCAFFOLD pattern):
   User prompt → AI → BIM model → engine → document
```

Documents are *views* of the model (per Document Catalog Principle 1). AI's job is to populate the model, not generate text reports.

#### Principle 2: AI defaults beat AI guessing

```
WRONG: AI estimates BTU from training data ("ห้องนี้น่าจะ 12,000 BTU")
RIGHT: AI applies formula from formula_registry:
       BTU = floor_area × 700 (วสท. residential ความเย็น)
       For 18 m² → 12,600 BTU → round up → 13,000 BTU = 13k unit
```

Every numeric output traces to a formula or catalog default. Never invent.

#### Principle 3: Ambiguity = ask the user, not silently choose

```
WRONG: User says "ห้องน้ำ" — AI silently picks "ห้องน้ำเล็ก 4 m² + WC + อ่างล้างหน้า"
RIGHT: AI either:
   a) sets it as 'default' value with 'confidence: 0.6' so it shows
      in the UI as a yellow stripe, OR
   b) asks "ห้องน้ำกว้างประมาณกี่ตารางเมตร เจ้าค่ะ?"
```

AI explicitly distinguishes:
- Confirmed (user said it)
- Default (AI applied a standard default)
- Calculated (AI ran a formula)
- Unknown (must ask)

#### Principle 4: Three tiers, one model

Whether the user uses Brief / Detailed / Structured input, the **resulting model is structurally identical**. Documents generated from the model are identical. The only difference is **how fast the model reaches a given LOD**.

```
Brief input    →  reaches LOD 200 in 5 minutes  (lots of defaults)
Detailed input →  reaches LOD 200 in 30 seconds (most properties confirmed)
Structured     →  reaches LOD 200 instantly     (all properties set)
```

### 1.2 What SCAFFOLD AI Is NOT

- ❌ Not a chat AI wrapper (Brief uses chat *as input*; the database is BIM-native)
- ❌ Not a CAD assistant (AI doesn't draw lines; AI creates *typed objects*)
- ❌ Not a calculator (AI doesn't compute final values; engine does)
- ❌ Not a final authority (engineer signs off — AI is *assist*)
- ❌ Not a Thai language model only (Thai is primary; English supported)

---

## 2. The Three Tier Model

### 2.1 Overview Table

| Aspect | Tier 1 — Brief | Tier 2 — Detailed | Tier 3 — Structured |
|---|---|---|---|
| **Input** | Thai sentence (50-200 chars) | Thai paragraph (500-2,000 chars) | JSON / Form / XLSX |
| **User effort** | < 1 minute | 5-15 minutes | 30-60 minutes |
| **AI inference** | Heavy (estimates 80%+) | Light (estimates 20-30%) | None (direct map) |
| **Initial LOD** | 100 | 200 | 200+ |
| **Audience** | Owner, casual user | Power user, contractor | Engineer, developer |
| **Persona** | Conversational | Form-like | Technical |
| **Default values** | ~47 system defaults | ~12 system defaults | Custom or zero |
| **Iteration** | Required (back-and-forth) | Minimal (refinements) | Direct edit |
| **Best for** | Initial sketch | Project scoping | Production model |

### 2.2 Decision Tree

```
User input arrives
       │
       ▼
   What format?
       │
       ├─ JSON / Form / Spreadsheet → Tier 3 (Structured)
       │
       ├─ Multi-paragraph (>500 chars) with rooms/loads → Tier 2 (Detailed)
       │
       └─ Single sentence / casual Thai → Tier 1 (Brief)
       
       ↓ Each tier produces a Project
       ↓ Project enters Canvas at appropriate LOD
       ↓ User refines through any tier (mode switching)
```

### 2.3 Mode Indication (UX)

The user doesn't pick the mode — the input determines it. UI shows the inferred mode subtly:

```
┌─────────────────────────────────────────────────────────────┐
│                                                              │
│  [Textarea/Input]                                            │
│                                                              │
│  บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ครัวหนัก งบ 2.5 ล้าน      │
│                                                              │
│                                                              │
│  Mode: Brief · 47 defaults will be applied · LOD 100         │
│                                                              │
│                                          [Continue →]        │
└─────────────────────────────────────────────────────────────┘

→ User pastes longer Mozart-style prompt:

┌─────────────────────────────────────────────────────────────┐
│  [Textarea/Input]                                            │
│                                                              │
│  ช่วยออกแบบระบบไฟฟ้าสำหรับบ้านพักอาศัย 2 ชั้น                │
│  ตามมาตรฐานไทย วสท.                                          │
│                                                              │
│  รายละเอียดอาคาร:                                            │
│  - ระบบไฟฟ้า: 1 เฟส 230V                                    │
│  - ระบบสายดิน: TT                                            │
│  ...                                                          │
│                                                              │
│  Mode: Detailed (Electrical-focused) · 12 defaults · LOD 200│
│                                                              │
│                                          [Continue →]        │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Mode Selection Rules

### 3.1 Automatic Mode Detection

```python
def detect_mode(user_input: str | dict | file) -> Tier:
    """Detect command tier from user input."""
    
    # Tier 3: JSON, Form data, or file upload
    if isinstance(user_input, dict):
        return Tier.STRUCTURED
    if isinstance(user_input, File):
        if user_input.suffix in ('.json', '.xlsx', '.csv'):
            return Tier.STRUCTURED
    
    # Tier 1 or 2: Text input
    text = user_input.strip()
    
    if len(text) < 200:
        return Tier.BRIEF
    
    # Check for Detailed mode markers
    detailed_markers = [
        'รายละเอียด',
        'ห้อง', 'ขนาด', 'ตร.ม.',
        'แอร์', 'BTU', 'kW', 'W',
        'มาตรฐาน',
        'เงื่อนไข',
        'ระบบไฟฟ้า', 'ระบบสายดิน',
    ]
    
    marker_count = sum(1 for m in detailed_markers if m in text)
    
    if marker_count >= 3 and len(text) > 500:
        return Tier.DETAILED
    
    if len(text) > 200:
        return Tier.BRIEF  # Long but conversational
    
    return Tier.BRIEF
```

### 3.2 Override

User can explicitly select mode via:
- "/" command: `/detailed`, `/structured`, `/brief`
- Frontend toggle (hidden in settings; default auto)
- Backend API: explicit `tier` parameter

### 3.3 Mid-Conversation Mode Switch

User starts in Brief, then provides Mozart-style data → AI seamlessly upgrades to Detailed:

```
Brief turn 1:  User: "บ้าน 2 ชั้น 3 ห้องนอน"
              AI: "รับทราบ — สร้าง model LOD 100 แล้ว..."
              
Brief turn 2:  User: [pastes Mozart-style detailed prompt]
              AI: "Detailed input detected. Upgrading model to LOD 200..."
                  → Re-runs through Detailed pipeline
                  → Updates existing model (not create new)
                  → Preserves user's explicit values from turn 1
```

---

## 4. TIER 1 — Brief Mode

### 4.1 Use Case

Owner-driven initial input. User describes the project in 1-3 Thai sentences. AI does heavy inference using defaults.

### 4.2 Audience

- Homeowner who hasn't started designing
- Real estate buyer evaluating a lot
- Developer doing rough costing
- Casual user exploring SCAFFOLD

### 4.3 Input Format

```
Thai sentence(s), 50-300 characters.
Casual register acceptable.
May include English numbers/units mixed in.
Optional emojis OK.
```

**Examples:**

```
✅ "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ครัวหนัก งบ 2.5 ล้าน อยากมี solar"
✅ "ทาวน์เฮาส์ 4 ชั้น โครงการ ม.รามคำแหง 80 ตร.วา"
✅ "บ้านสวน 1 ชั้น 80 m² ที่ดิน 100 วา ทิศใต้ครัว"
✅ "อยากได้บ้าน 2 ห้องนอน 1 ห้องนั่งเล่น ครัวเปิด พื้นที่ราว 100 ตรม"
```

### 4.4 AI Behavior

```
Step 1: Parse keywords (Thai NLP)
   - Story count: "2 ชั้น" → floors=2
   - Bedroom count: "3 ห้องนอน" → bedrooms=3
   - Bathroom count: "2 ห้องน้ำ" → bathrooms=2
   - Kitchen type: "ครัวหนัก" → kitchen_grade=heavy
   - Budget: "งบ 2.5 ล้าน" → budget=2,500,000 THB
   - Solar: "มี solar" → roof_solar_ready=True

Step 2: Apply system defaults (Tier 1 default set)
   - 47 values from formula_registry
   - Each marked status='default', source='system_default'
   - Confidence: 0.6-0.8 (lower than user-confirmed)

Step 3: Generate initial geometry
   - Use TypeCatalog defaults (W1 wall, D1 door, etc.)
   - Apply spatial template based on bedroom count
   - 2BR_2BR template / 3BR_2BR template / etc.

Step 4: Run validation
   - Check critical violations (negative areas, missing required rooms)
   - Generate up to 5 follow-up questions
   - Pick the 3 MOST critical to ask

Step 5: Generate ChatBubble response
   - Streaming, in Thai
   - Use Omnia persona (sg. = "Omnia", addressing user as "นายท่าน")
   - Include inline summary card + follow-up questions
```

### 4.5 Brief Mode Output (Model State)

After Brief mode, the model has:

| Aspect | State |
|---|---|
| LOD | 100 (Concept) |
| Rooms | Created from spatial template + bedroom count |
| Wall types | All W1 (default) |
| Door types | D1 (default) |
| Window types | WD1 (default) |
| Lighting | Auto-placed by lux requirement |
| Receptacles | Auto-placed by spacing rule (วสท.) |
| Plumbing fixtures | Per bathroom standard layout |
| Electrical loads | Estimated from formula_registry |
| Structural | Default 200mm slab, columns at corners |
| Confidence | 0.6-0.8 most properties |
| Open questions | 3-5 questions to ask user |

### 4.6 Brief Mode Templates

#### Template 4.6.1: Single-Sentence House

**User input:**
```
บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ครัวหนัก งบ 2.5 ล้าน อยากมี solar ในอนาคต
```

**AI parsing:**
```json
{
  "extracted": {
    "floors": 2,
    "bedrooms": 3,
    "bathrooms": 2,
    "kitchen_grade": "heavy",
    "budget_thb": 2500000,
    "solar_ready": true
  },
  "defaults_to_apply": [
    "wall_external_thickness_mm = 200 (วสท.)",
    "wall_internal_thickness_mm = 100",
    "ceiling_height_m = 2.7",
    "floor_to_floor_m = 3.0",
    "occupants_estimated = 4 (3BR + 1)",
    "main_entrance_orientation = south",
    "main_breaker_amp = 63 (estimated load)",
    "solar_capacity_kwp = 5 (roof reserved)",
    "...44 more defaults"
  ],
  "questions_priority": [
    "ที่ดินกี่ตารางวา",
    "ผู้อยู่อาศัยกี่คน",
    "ทิศหน้าบ้าน"
  ]
}
```

**AI response (streaming, Thai):**
```
รับทราบเจ้าค่ะ — Omnia สร้าง Initial Model ให้แล้ว
กำลังใช้ค่ามาตรฐานบ้านไทย 47 ค่า

[Card: "🪛 สิ่งที่ถูกสร้างอัตโนมัติ"]
• Building · 2 floors · ~140 m²
• 3 bedrooms (1 master + 2 standard)
• 2 bathrooms (1 ต่อชั้น)
• Heavy kitchen + dining + living
• Stair core (กลางอาคาร)
• Roof reserved for solar 5 kWp

[Card amber: "ขอข้อมูลเพิ่ม 3 จุดเท่านั้น"]
1. ที่ดินกี่ตารางวา?
2. ผู้อยู่อาศัยกี่คน?
3. ทิศหน้าบ้าน?

ที่เหลือ Omnia เดาให้แล้ว — แก้ที่หลังบน Canvas ได้เจ้าค่ะ
```

#### Template 4.6.2: Townhouse

**User input:**
```
ทาวน์เฮาส์ 4 ชั้น โครงการ ม.รามคำแหง 80 ตร.วา
```

**AI parsing:**
```json
{
  "extracted": {
    "type": "townhouse",
    "floors": 4,
    "lot_size_wa": 80,
    "location": "ราม"
  },
  "implied_defaults": [
    "Narrow plot (~5m wide × 16m deep typical townhouse)",
    "Setback 0 (party walls common in townhouse)",
    "Floors: GF=garage, 1F=living, 2F=master, 3F=BR2+3, 4F=multipurpose",
    "Total area: ~160m² typical 4-story townhouse"
  ]
}
```

**AI response:**
```
รับทราบเจ้าค่ะ — สร้าง townhouse 4 ชั้นให้แล้ว

[Summary card]
• Lot: 80 ตร.วา (320 m²)
• Total floor area: ~160 m²
• Per floor: 40 m² × 4 = 160 m²
• Front: 5m × Depth: 16m (typical townhouse)
• GF: garage + entrance
• 1F: living + kitchen + bath
• 2F: master bedroom + bath
• 3F: 2 bedrooms + bath
• 4F: multipurpose / utility

[Questions card]
• ต้องการห้องสมุดชั้น 4 หรือเปลี่ยนเป็น roof deck?
• ครัวเปิดหรือปิด?
• Garage รถ 1 หรือ 2 คัน?
```

#### Template 4.6.3: Garden House

**User input:**
```
บ้านสวน 1 ชั้น 80 m² ที่ดิน 100 วา ทิศใต้ครัว
```

**AI parsing:**
```json
{
  "extracted": {
    "type": "single_story_residential",
    "floors": 1,
    "area_sqm": 80,
    "lot_size_wa": 100,
    "orientation_kitchen": "south"
  },
  "implied_defaults": [
    "Larger lot allows more open layout",
    "Garden buffer 5-10m all sides typical",
    "Vaulted ceiling possible for living",
    "Outdoor area: covered terrace common"
  ]
}
```

**AI response:**
```
รับทราบเจ้าค่ะ — บ้านสวน 1 ชั้น ขนาด 80 m²

[Summary]
• Lot: 100 ตร.วา (400 m²)
• House: 80 m² + 12 m² covered terrace
• Layout: open plan living/dining/kitchen + 2BR + 2 BATH
• Kitchen ทิศใต้ (ตามที่ระบุ) — มีลมระบาย
• Roof: gable + 2.5m overhang
• Garden buffer: 6m front, 5m back, 4m sides

[Questions]
• ห้องนอนกี่ห้อง?
• ต้องการ master suite (BR+walk-in+bath) หรือแยกกัน?
• มี solar?
```

### 4.7 Brief Mode Limitations

❌ **Cannot handle:**
- Specific room dimensions (e.g., "ห้องนั่งเล่น 4×6")
- Specific load specifications (e.g., "แอร์ 18,000 BTU")
- Engineering specifics (TT vs TN system, breaker brands)
- Custom architectural features (atrium, mezzanine)
- Multi-building projects

For those, user should switch to **Tier 2 (Detailed)**.

### 4.8 Brief Mode Pipeline

```
User input
   │
   ▼
[Thai NLP layer]                      ← regex + LLM
   ├─ Extract: floors, BR count, BATH count, etc.
   │
   ▼
[Spatial template selector]
   ├─ Match: 3BR_2BR_2story / etc.
   │
   ▼
[BIM model generator]                 ← creates typed objects
   ├─ Apply: TypeCatalog defaults (W1, D1, WD1, etc.)
   ├─ Place: rooms, walls, doors, windows
   │
   ▼
[System defaults applier]
   ├─ Apply: 47 properties from default set
   ├─ Mark: status='default', confidence=0.6-0.8
   │
   ▼
[Auto-fixture placer]
   ├─ Lighting: per lux requirement
   ├─ Outlets: per spacing rule
   ├─ Plumbing: per fixture standard
   │
   ▼
[Validation runner]
   ├─ Critical violations (must fix)
   ├─ Warnings (could fix)
   │
   ▼
[Question generator]
   ├─ Priority: critical first, lowest effort first
   ├─ Limit: 3-5 questions max
   │
   ▼
[ChatBubble response generator]
   ├─ Omnia persona (Thai)
   ├─ Streaming output
   ├─ Cards: summary + questions
   │
   ▼
Model in DB (LOD 100) + Chat response streamed
```

---

## 5. TIER 2 — Detailed Mode (Mozart-style)

### 5.1 Use Case

User provides a detailed, structured Thai prompt with rooms, dimensions, loads, conditions — similar to Mozart's input pattern. AI fills gaps but defaults are minimal.

### 5.2 Audience

- Power user familiar with the prompt structure
- Contractor doing project scoping
- Engineer preparing initial spec for review
- AI agent (other system) integrating with SCAFFOLD

### 5.3 Input Format

Plain text Thai, structured into sections. Keywords like "รายละเอียด", "ขนาด", "ห้อง" signal Detailed mode.

**Section structure (recommended):**

```
ภารกิจ / Purpose statement
   ↓
[เงื่อนไขทั่วไป / General conditions]
   - ระบบไฟฟ้า
   - ระบบสายดิน
   - สถานที่
   ↓
[พื้นที่และห้อง / Rooms and areas]
   - ห้อง...: ขนาด, ชั้น
   ↓
[โหลด / Loads — discipline specific]
   - ห้อง...: รายการโหลด
   ↓
[เงื่อนไขเฉพาะ / Special conditions]
   - แยกวงจร...
   - มาตรฐาน...
```

### 5.4 AI Behavior

```
Step 1: Parse sections (regex + LLM)
   - Identify section headers ("รายละเอียดอาคาร", "พื้นที่และห้อง", etc.)
   - Extract structured data from each section

Step 2: Map to BIM model
   - Each room → Room object with name, area, floor
   - Each load → ElectricalLoad / Fixture object
   - Each condition → engineering constraint

Step 3: Apply calculations
   - Run formula_registry calculations
   - Mark results: status='calculated', confidence=1.0

Step 4: Identify gaps
   - What was mentioned but not specified
   - What standard requires but user didn't include
   - Generate questions only for these gaps

Step 5: Generate response
   - Thai, Omnia persona
   - Less chatty than Brief (user is expert)
   - Inline summary of what was created
   - Confirmation of inferences applied
```

### 5.5 Detailed Mode Output (Model State)

After Detailed mode, the model has:

| Aspect | State |
|---|---|
| LOD | 200 (Design Intent) |
| Rooms | Created with user-specified dimensions |
| Wall types | User-specified or W1 default |
| Loads | User-specified, mapped to Circuit objects |
| Circuits | Auto-grouped per discipline rules |
| Calculations | Run automatically (load, wire, breaker) |
| Confidence | 0.9-1.0 most properties (USR or CALC) |
| Open questions | 0-2 only (gaps in user input) |

### 5.6 Mozart-Style Template (Annotated)

The exact Mozart prompt the user showed:

```
ช่วยออกแบบระบบไฟฟ้าสำหรับบ้านพักอาศัย 2 ชั้น ตามมาตรฐานไทย วสท.

รายละเอียดอาคาร:
- ระบบไฟฟ้า: 1 เฟส 230V          ← SCAFFOLD parses: voltage_system="1-phase 230V"
- ระบบสายดิน: TT                  ← SCAFFOLD parses: ground_system="TT"
- สถานที่: กรุงเทพฯ                ← SCAFFOLD parses: location="Bangkok"

พื้นที่และห้อง:
1. ห้องนั่งเล่น ชั้น 1 ขนาด 30 ตร.ม.    ← Room(name="Living", floor=1, area=30)
2. ห้องครัว ชั้น 1 ขนาด 15 ตร.ม.          ← Room(name="Kitchen", floor=1, area=15)
3. ห้องน้ำ ชั้น 1 ขนาด 4 ตร.ม.            ← Room(name="Bath", floor=1, area=4)
4. ห้องนอนใหญ่ ชั้น 2 ขนาด 18 ตร.ม.       ← Room(name="MasterBR", floor=2, area=18)
5. ห้องนอนเล็ก ชั้น 2 ขนาด 12 ตร.ม.       ← Room(name="BR2", floor=2, area=12)
6. ห้องน้ำ ชั้น 2 ขนาด 5 ตร.ม.            ← Room(name="Bath", floor=2, area=5)

โหลดไฟฟ้า:
- ห้องนั่งเล่น: แอร์ 18,000 BTU ×1, เต้ารับ 16A ×6
                  ↑                  ↑
                  ElectricalLoad     ReceptacleGroup
                  (AC, 18kBTU)       (6 outlets, 16A)
                  
- ห้องครัว: เตา Induction 3,000W ×1, ไมโครเวฟ 1,500W ×1,
           หม้อหุงข้าว 800W ×1, ตู้เย็น 300W ×1, เต้ารับ 16A ×8
                  ↑
                  All become ElectricalLoad objects with watts + count
                  
- ห้องน้ำ 1F: เครื่องทำน้ำอุ่น 3,500W ×1   ← WaterHeater object (3.5kW)
- ห้องนอนใหญ่: แอร์ 12,000 BTU ×1, เต้ารับ 16A ×4
- ห้องนอนเล็ก: แอร์ 9,000 BTU ×1, เต้ารับ 16A ×3
- ห้องน้ำ 2F: เครื่องทำน้ำอุ่น 3,500W ×1

เงื่อนไข:
- แยกวงจรครัวหนัก                   ← Circuit constraint: kitchen=dedicated
- RCD ทุกเต้ารับ                    ← Circuit constraint: all_outlets=RCBO
- แยกวงจรแอร์                       ← Circuit constraint: AC=dedicated per unit
- มาตรฐาน วสท.                      ← Code standard: TIS 2001-56
```

**AI parses → model state:**

```json
{
  "building": {
    "floors": 2,
    "rooms": [
      {"name": "Living", "floor": 1, "area_sqm": 30},
      {"name": "Kitchen", "floor": 1, "area_sqm": 15},
      {"name": "Bath1", "floor": 1, "area_sqm": 4},
      {"name": "MasterBR", "floor": 2, "area_sqm": 18},
      {"name": "BR2", "floor": 2, "area_sqm": 12},
      {"name": "Bath2", "floor": 2, "area_sqm": 5}
    ]
  },
  "electrical": {
    "system": {
      "voltage": "230V",
      "phases": 1,
      "ground": "TT",
      "location": "Bangkok"
    },
    "loads": [
      {"room": "Living", "type": "AC", "btu": 18000, "watts_calc": 1980},
      {"room": "Living", "type": "ReceptacleGroup", "count": 6, "ampere": 16},
      {"room": "Kitchen", "type": "Induction", "watts": 3000},
      {"room": "Kitchen", "type": "Microwave", "watts": 1500},
      {"room": "Kitchen", "type": "RiceCooker", "watts": 800},
      {"room": "Kitchen", "type": "Refrigerator", "watts": 300},
      {"room": "Kitchen", "type": "ReceptacleGroup", "count": 8, "ampere": 16},
      {"room": "Bath1", "type": "WaterHeater", "watts": 3500},
      {"room": "MasterBR", "type": "AC", "btu": 12000, "watts_calc": 1320},
      {"room": "MasterBR", "type": "ReceptacleGroup", "count": 4, "ampere": 16},
      {"room": "BR2", "type": "AC", "btu": 9000, "watts_calc": 990},
      {"room": "BR2", "type": "ReceptacleGroup", "count": 3, "ampere": 16},
      {"room": "Bath2", "type": "WaterHeater", "watts": 3500}
    ],
    "circuit_constraints": [
      "kitchen_heavy_dedicated",
      "all_outlets_rcbo",
      "ac_dedicated_per_unit"
    ],
    "standard": "TIS_2001-56"
  }
}
```

**AI then runs calculations and produces:**

- Load schedule (E2)
- SLD (E1)
- Lighting RCP (E3)
- Receptacle plan (E4)
- AutoLISP plugin (E5)
- Electrical BOQ

All at LOD 200, **status: for_review** (engineer hasn't signed off yet).

### 5.7 Detailed Mode Templates

#### Template 5.7.1: Electrical-Focused (Mozart-style — the user's example)

Shown in 5.6 above.

#### Template 5.7.2: Architecture-Focused

```
ช่วยออกแบบบ้านพักอาศัย 2 ชั้น ตามมาตรฐานไทย

รายละเอียดอาคาร:
- ที่ดิน 60 ตารางวา
- ทิศหน้าบ้าน: ใต้
- งบประมาณ: 2.5 ล้านบาท

พื้นที่และห้อง:
ชั้น 1:
- โถงทางเข้า 6 ตร.ม.
- ห้องนั่งเล่น 25 ตร.ม.
- ห้องครัว 12 ตร.ม.
- ห้องอาหาร 10 ตร.ม.
- ห้องน้ำ 4 ตร.ม.

ชั้น 2:
- บันได 4 ตร.ม. (กลาง)
- โถง 5 ตร.ม.
- ห้องนอนใหญ่ 18 ตร.ม. + walk-in 5 ตร.ม. + bath 6 ตร.ม.
- ห้องนอน 2 14 ตร.ม.
- ห้องน้ำกลาง 5 ตร.ม.

วัสดุ:
- ผนังภายนอก: อิฐบล็อก 200 มม. ฉาบสองด้าน
- ผนังภายใน: อิฐมอญ 100 มม.
- พื้น: คอนกรีตเสริมเหล็ก
- หลังคา: กระเบื้องลอน
- ฝ้า: ยิปซัมบอร์ด

เงื่อนไข:
- ระยะถอย: หน้า 4 ม., หลัง 2 ม., ข้าง 2 ม.
- ความสูงพื้นจรดเพดาน: 2.7 ม. (ทั้งสองชั้น)
- ความสูงพื้นชั้น 1 จรดพื้นชั้น 2: 3.2 ม.
- มาตรฐาน วสท., TIS 1018
```

**AI maps to:** Building, Room, Wall, Floor, Roof, Constraint objects with all properties set USR or CALC.

#### Template 5.7.3: Sanitary-Focused

```
ช่วยออกแบบระบบสุขาภิบาลสำหรับบ้านพักอาศัย 2 ชั้น

รายละเอียดอาคาร:
- จำนวนผู้อยู่อาศัย: 4 คน
- พื้นที่: 140 ตร.ม. (2 ชั้น)
- ระดับน้ำท่วม: ไม่มี

สุขภัณฑ์:
ชั้น 1 ห้องน้ำ:
- โถสุขภัณฑ์ 4.5 ลิตร ×1
- อ่างล้างหน้า ×1
- ฝักบัว ×1
- เครื่องทำน้ำอุ่น 3,500W ×1

ชั้น 2 ห้องน้ำใหญ่:
- โถสุขภัณฑ์ 4.5 ลิตร ×1
- อ่างล้างหน้า ×2
- อ่างอาบน้ำ ×1
- เครื่องทำน้ำอุ่น 4,500W ×1

ชั้น 2 ห้องน้ำกลาง:
- โถสุขภัณฑ์ 4.5 ลิตร ×1
- อ่างล้างหน้า ×1
- ฝักบัว ×1
- เครื่องทำน้ำอุ่น 3,500W ×1

ห้องครัว:
- อ่างล้างจาน 2 หลุม ×1
- เครื่องล้างจาน ×1

ระบบ:
- แหล่งน้ำ: ประปา (PEA, 3 bar)
- ความสูงถัง: เหนือพื้นชั้น 2 (gravity feed)
- ระบบน้ำเสีย: septic + soakaway
- มาตรฐาน วสท., UPC 2018
```

#### Template 5.7.4: Civil/Structural

```
ช่วยออกแบบโครงสร้างสำหรับบ้านพักอาศัย 2 ชั้น

ข้อมูลโครงสร้าง:
- ขนาดบ้าน: 10 × 14 ม. (140 ตร.ม.) ต่อชั้น
- ความสูงพื้นชั้น 1 จรดพื้นชั้น 2: 3.2 ม.
- ความสูงพื้นชั้น 2 จรดหลังคา: 3.2 ม.

วัสดุ:
- คอนกรีต: f'c = 240 ksc (24 MPa)
- เหล็ก: fy = 4,000 ksc (392 MPa) — DB16+, fy = 2,800 ksc (274 MPa) — DB12-
- หลังคา: ทรัส steel + กระเบื้องลอน

โหลด:
- Live Load: 200 kg/m² (residential)
- Dead Load: คิดจาก material (auto)
- Wind: 80 km/hr (Bangkok)
- Seismic: Zone 1 (Bangkok)

ดิน:
- ดินเหนียวอ่อน 1.5 ม. แรก
- ดินเหนียวแข็ง 1.5-5 ม.
- กำลังรับน้ำหนัก: 8 t/m² (สมมุติ — ต้อง verify)

โครงสร้าง:
- ระบบเสา-คาน: คอนกรีตเสริมเหล็ก
- ระยะห่างเสา: ทั่วไป 3-4 ม.
- พื้น: post-tensioned slab หรือ flat slab
- ฐานราก: spread footing (ดินดี) หรือ piles (ดินอ่อน)

มาตรฐาน:
- ACI 318-19 (concrete design)
- วสท. 1018-2557 (Thai building code)
- TIS 24-2548 (rebar)
- Royal Decree BE 2522
```

### 5.8 Detailed Mode Pipeline

```
Detailed text input
   │
   ▼
[Section parser]                       ← regex + LLM
   ├─ Detect section headers
   ├─ Extract structured data per section
   │
   ▼
[Domain mapper]
   ├─ Architecture: rooms, walls, floors
   ├─ Electrical: loads, circuits, panels
   ├─ Sanitary: fixtures, pipes
   ├─ Civil: members, loads, materials
   │
   ▼
[BIM model populator]
   ├─ Create or update typed objects
   ├─ Set Property<T>.status = 'user_confirmed' (USR)
   │
   ▼
[Calculation engine]
   ├─ Run formula_registry calculations
   ├─ Set Property<T>.status = 'calculated' (CALC)
   │
   ▼
[Default gap filler]
   ├─ For unstated values, apply system defaults
   ├─ Set Property<T>.status = 'default' (DEF) with low confidence
   │
   ▼
[Validation runner]
   ├─ Check all standard compliance
   ├─ Identify code violations
   │
   ▼
[Gap question generator]
   ├─ Only for critical missing data
   ├─ Often 0-2 questions
   │
   ▼
[Response generator]
   ├─ Confirmation of model state
   ├─ Open questions (if any)
   ├─ Reference to documents that will be generated
   │
   ▼
Model in DB (LOD 200) + Response
```

---

## 6. TIER 3 — Structured Input

### 6.1 Use Case

User provides data in a non-conversational format — JSON, filled form, uploaded spreadsheet. AI does no inference; data maps directly to the model.

### 6.2 Audience

- Engineer with existing design specs
- Developer importing from another system
- Power user filling structured forms
- API consumer / programmatic integration

### 6.3 Input Formats

#### 6.3.1 JSON

The full BIM model schema (per `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md`):

```json
{
  "project_meta": {
    "name": "บ้านนายท่าน",
    "location": "Bangkok",
    "lot_size_sqm": 240
  },
  "building": {
    "floors": [
      {
        "level": 1,
        "rooms": [
          {
            "name": "ห้องนั่งเล่น",
            "name_en": "Living",
            "area_sqm": 30,
            "ceiling_height_m": 2.7,
            "loads": [
              {"type": "AC", "btu": 18000, "model": "Daikin FTKM"},
              {"type": "ReceptacleGroup", "count": 6, "ampere": 16}
            ]
          }
        ]
      }
    ]
  },
  "electrical": {
    "voltage_system": "230V_1ph",
    "ground_system": "TT",
    "standard": "TIS_2001-56"
  }
}
```

#### 6.3.2 Filled Form (Frontend UI)

A multi-step form in SCAFFOLD UI that captures the same data as the JSON above, field-by-field.

```
Step 1: Project Info
  - Name: [text]
  - Location: [city dropdown]
  - Lot Size: [number] ตร.วา

Step 2: Floors
  - Number of floors: [number]
  - For each floor:
    - Floor name: [text]
    - Add rooms: [list]

Step 3: Rooms (per floor)
  - For each room:
    - Name: [text]
    - Type: [dropdown: bedroom/bathroom/kitchen/living/...]
    - Area: [number] ม²
    - Loads: [add multiple]

Step 4: Electrical System
  - Voltage: [dropdown: 230V_1ph / 400V_3ph]
  - Ground: [dropdown: TT / TN / IT]
  - Standard: [dropdown: วสท. / IEC]

Step 5: Loads (per room)
  - Type: [dropdown: AC / Outlet / Light / WaterHeater / ...]
  - Quantity: [number]
  - Specs: [conditional fields based on type]

Step 6: Review & Submit
  - Confirmation page with all data
```

#### 6.3.3 Spreadsheet Upload

XLSX with predefined sheet structure:

```
Sheet 1: "Project_Info"
  A1: Project name
  A2: Location
  A3: Lot size (ตร.วา)
  
Sheet 2: "Rooms"
  Row 1: Headers (Name, Floor, Area_sqm, ...)
  Row 2+: One row per room

Sheet 3: "Loads"
  Row 1: Headers (Room, Type, Quantity, Watts/BTU, ...)
  Row 2+: One row per load

Sheet 4: "Materials" (optional)
Sheet 5: "Conditions" (optional)
```

### 6.4 AI Behavior

```
Step 1: Parse format
   - JSON: validate against schema
   - Form: collect submitted fields
   - XLSX: parse sheets

Step 2: Direct map to BIM model
   - No NLP, no inference
   - Each field → typed property
   - Set status='user_confirmed' for all explicit fields

Step 3: Calculation engine runs (same as Tier 2)

Step 4: Validation runner runs

Step 5: Response
   - Brief confirmation
   - Pointer to Canvas/Documents
```

### 6.5 Structured Mode Output (Model State)

After Structured mode, the model has:

| Aspect | State |
|---|---|
| LOD | 200+ (depending on input completeness) |
| Inferred values | Only where user explicitly omitted (rare) |
| User confirmed | Nearly 100% of properties |
| Confidence | 1.0 for explicit, 0.0 for omitted |
| Open questions | 0-1 (only for truly required missing data) |

### 6.6 Structured Mode Templates

#### Template 6.6.1: JSON Sample

```json
{
  "project_meta": {
    "name": "บ้านนายท่าน",
    "location": "กรุงเทพมหานคร",
    "lot_size_wa": 60,
    "owner_email": "owner@example.com"
  },
  "building": {
    "floors_count": 2,
    "floors": [
      {
        "level": 1,
        "rooms": [
          {"name_th": "ห้องนั่งเล่น", "area_sqm": 30, "ceiling_height_m": 2.7,
           "loads": [
             {"type": "AC", "btu": 18000},
             {"type": "ReceptacleGroup", "count": 6, "ampere": 16}
           ]
          },
          {"name_th": "ห้องครัว", "area_sqm": 15,
           "loads": [
             {"type": "InductionStove", "watts": 3000},
             {"type": "Microwave", "watts": 1500},
             {"type": "RiceCooker", "watts": 800},
             {"type": "Refrigerator", "watts": 300},
             {"type": "ReceptacleGroup", "count": 8, "ampere": 16}
           ]
          },
          {"name_th": "ห้องน้ำ", "area_sqm": 4,
           "loads": [{"type": "WaterHeater", "watts": 3500}]
          }
        ]
      },
      {
        "level": 2,
        "rooms": [
          {"name_th": "ห้องนอนใหญ่", "area_sqm": 18,
           "loads": [
             {"type": "AC", "btu": 12000},
             {"type": "ReceptacleGroup", "count": 4, "ampere": 16}
           ]
          },
          {"name_th": "ห้องนอนเล็ก", "area_sqm": 12,
           "loads": [
             {"type": "AC", "btu": 9000},
             {"type": "ReceptacleGroup", "count": 3, "ampere": 16}
           ]
          },
          {"name_th": "ห้องน้ำ", "area_sqm": 5,
           "loads": [{"type": "WaterHeater", "watts": 3500}]
          }
        ]
      }
    ]
  },
  "electrical_system": {
    "voltage": 230,
    "phases": 1,
    "ground": "TT",
    "location": "Bangkok",
    "standard": "TIS_2001-56",
    "constraints": {
      "kitchen_dedicated": true,
      "all_outlets_rcbo": true,
      "ac_dedicated_per_unit": true,
      "rcd_sensitivity_ma": 30
    }
  },
  "request_documents": [
    "single_line_diagram",
    "load_schedule",
    "lighting_rcp",
    "receptacle_plan",
    "autolisp",
    "electrical_boq"
  ]
}
```

**Equivalent to:** The exact Mozart prompt example, but as structured JSON.

#### Template 6.6.2: Multi-Step Form (Frontend)

```
┌─────────────────────────────────────┐
│ Step 1 / 6: Project Info             │
├─────────────────────────────────────┤
│ Project name:                        │
│ [บ้านนายท่าน                       ] │
│                                       │
│ Location:                            │
│ [กรุงเทพมหานคร            ▾]         │
│                                       │
│ Lot size:                            │
│ [60] ตร.วา                           │
│                                       │
│ Floors:                              │
│ [2] ชั้น                              │
│                                       │
│                                       │
│              [Cancel] [Next →]       │
└─────────────────────────────────────┘
```

(Subsequent steps populate rooms, loads, etc.)

#### Template 6.6.3: XLSX Upload

```
File: scaffold_input.xlsx

Sheet "Project_Info":
A1: name
B1: บ้านนายท่าน
A2: location
B2: Bangkok
A3: lot_size_wa
B3: 60

Sheet "Rooms":
A1: name | B1: floor | C1: area_sqm | D1: ceiling_height_m
A2: ห้องนั่งเล่น | B2: 1 | C2: 30 | D2: 2.7
A3: ห้องครัว | B3: 1 | C3: 15 | D3: 2.7
...

Sheet "Loads":
A1: room | B1: type | C1: quantity | D1: btu_or_watts
A2: ห้องนั่งเล่น | B2: AC | C2: 1 | D2: 18000
A3: ห้องนั่งเล่น | B3: ReceptacleGroup | C3: 6 | D3: -
...
```

### 6.7 Structured Mode Limitations

✅ **Excellent for:**
- Bulk import from other systems
- Engineer-controlled precise input
- Automated/API integration
- Multi-project batch generation

⚠️ **Less useful for:**
- Owner casual user (Tier 3 has steep learning curve)
- Initial exploratory design (Tier 1 better)
- Iterative refinement (chat-based Tier 1/2 better)

### 6.8 Structured Mode Pipeline

```
JSON / Form / XLSX input
   │
   ▼
[Schema validator]                     ← zod (JSON) / validators
   ├─ JSON: validate against schema
   ├─ Form: required fields check
   ├─ XLSX: sheet/column validation
   │
   ▼
[Direct mapper]
   ├─ Each field → typed property
   ├─ status='user_confirmed' for all
   │
   ▼
[Same as Tier 2 from here]
   ├─ Calculation engine
   ├─ Default gap filler
   ├─ Validation runner
   ├─ Document generator
   │
   ▼
Model in DB (LOD 200+) + Brief response
```

---

## 7. Cross-Tier Mode Switching

### 7.1 Use Cases

```
Scenario 1: Brief start, then upgrade
  User: "บ้าน 2 ชั้น 3 ห้องนอน"        ← Tier 1
  AI: creates model LOD 100
  
  User: [pastes full Mozart prompt]    ← Tier 2 (auto-detected)
  AI: detects mode change, updates same model
  AI response: "Detailed input detected. Upgrading to LOD 200..."

Scenario 2: Brief start, refine via Canvas
  User: "บ้าน 2 ชั้น"
  AI: LOD 100 created
  User: [opens Canvas, drags wall to make room larger]
  AI: no chat — direct model edit via Canvas
  
Scenario 3: Engineer takes over
  User (owner): "บ้าน 2 ชั้น 3 ห้องนอน"
  AI: LOD 100
  User (engineer): [opens Engineer Review, signs off architecture]
  AI: doesn't intervene; engineer signoff updates model status
  
Scenario 4: Mid-conversation correction
  User: "บ้าน 3 ชั้น"
  AI: creates LOD 100 with 3 floors
  User: "ขอ 2 ชั้นแทน"           ← Tier 1, correction
  AI: detects correction, updates model: floors=2
  AI: removes 3rd floor, redistributes rooms
```

### 7.2 Switching Algorithm

```python
def handle_user_input(input, current_state):
    # Detect tier from input
    detected_tier = detect_mode(input)
    
    # Check if mode upgrade
    if current_state.lod < tier_to_lod[detected_tier]:
        # Upgrade
        return process_with_tier(input, detected_tier, existing_model=current_state.model)
    elif current_state.lod > tier_to_lod[detected_tier]:
        # Refinement (Brief-style update on Detailed model)
        return refine_existing(input, current_state)
    else:
        # Same tier, treat as continuation
        return continue_with_tier(input, detected_tier, current_state)
```

### 7.3 Model Preservation Rules

When switching tiers:
- **Preserve all USR (user-confirmed) properties** from previous tier
- **Recompute all CALC (calculated) properties**
- **Re-apply DEF (defaults)** with new tier's default set
- **Keep all engineering signoffs** (engineer notes don't reset)

---

## 8. Discipline-Specific Prompt Templates

For Tier 2 (Detailed mode), here are full templates per discipline. AI agents can reference these to know what fields to expect.

### 8.1 Architecture Template

```
ภารกิจ: ออกแบบสถาปัตยกรรม

อาคาร:
- ประเภท: residential / townhouse / commercial
- จำนวนชั้น: 
- พื้นที่ที่ดิน:
- พื้นที่ใช้สอย:
- ทิศทาง:
- งบประมาณ:

วัสดุ:
- ผนัง: ภายนอก / ภายใน (concrete/brick/...)
- พื้น: (concrete slab/raised wood/...)
- หลังคา: (gable/hip/flat/...)
- ฝ้าเพดาน:

ระยะถอย:
- หน้า / หลัง / ข้าง

ห้องและพื้นที่:
[ชั้น 1 / 2 / ...]
- ห้อง...: ขนาด ตร.ม.

ตัวเลือกเสริม:
- balcony / terrace
- garage / carport
- garden / pond
```

### 8.2 Electrical Template

```
ภารกิจ: ออกแบบระบบไฟฟ้า

ระบบ:
- แรงดัน: 230V/400V
- จำนวนเฟส:
- ระบบสายดิน: TT / TN / IT
- มาตรฐาน: วสท. / IEC

อาคารและห้อง:
[ตามแบบสถาปัตย์]

โหลด:
[ห้อง] [โหลด+watts/BTU+จำนวน]

วงจร:
- รวมหรือแยก: หลายอย่างต่อวงจร / ดigeneous per item
- RCD: ทุกวงจร / เฉพาะที่ต้อง
- AC: เดียวกัน / แยกต่อ unit

ระบบเสริม:
- Solar PV
- Generator backup
- EV charger
- Smart home (KNX/Zigbee/Z-Wave)

ตู้:
- Main breaker location
- Sub-panel ถ้ามี

มาตรฐาน:
- ตามไหน
```

### 8.3 Sanitary Template

```
ภารกิจ: ออกแบบระบบสุขาภิบาล

ระบบ:
- แหล่งน้ำ: ประปา / บ่อบาดาล / ผสม
- ความดัน: bar
- ระบบน้ำเสีย: septic / รวมน้ำเสีย / soakaway / public sewer

อาคารและจำนวนผู้อยู่:

สุขภัณฑ์:
[ห้อง] [สุขภัณฑ์+specs+จำนวน]

ระบบไฮดรอลิก:
- ถังเก็บน้ำ: ปริมาตร / ระดับติดตั้ง
- ปั๊ม: อัตโนมัติ / ตามต้องการ
- ระบบเหลือ:

มาตรฐาน:
- วสท. / UPC / IPC
```

### 8.4 Civil/Structural Template

```
ภารกิจ: ออกแบบโครงสร้าง

อาคาร:
- ขนาดและจำนวนชั้น
- ความสูงพื้นชั้น
- ระบบโครงสร้าง: RC / steel / wood / mixed

วัสดุ:
- คอนกรีต: f'c ksc
- เหล็ก: fy ksc
- หลังคา structure: ...

ดิน:
- ผลการสำรวจ (หรือสมมุติ)
- กำลังรับน้ำหนัก
- ระดับน้ำใต้ดิน

ฐานราก:
- ระบบ: spread / mat / pile
- ขนาดสมมุติ:

โหลด:
- Live Load: kg/m²
- Wind: km/hr (per location)
- Seismic: Zone

มาตรฐาน:
- ACI 318
- วสท. 1018
- TIS 24
- Royal Decree BE 2522
```

### 8.5 Solar PV Template (Phase 2+)

```
ภารกิจ: ออกแบบระบบ Solar PV

ขนาด:
- ติดตั้ง: kWp
- พื้นที่หลังคา: ตร.ม.
- ทิศทาง: ใต้/ตะวันออก/ตะวันตก
- มุมเอียง: องศา

อุปกรณ์:
- แผงโซลาร์: brand/model
- Inverter: brand/model
- Battery: kWh (ถ้ามี)
- กระบวนการ on-grid / off-grid / hybrid

การเชื่อม:
- กับ MDP หลัก: yes/no
- bidirectional meter

มาตรฐาน:
- กฟผ. / PEA
- IEC 61730 (PV safety)
- IEC 62109 (inverter)
```

---

## 9. AI Inference Rules

### 9.1 What AI Always Infers

AI **must** apply these defaults if not specified:

```
Architecture:
- Floor-to-floor height: 3.0m (residential)
- Ceiling height: 2.7m
- External wall thickness: 200mm
- Internal wall thickness: 100mm
- Door width: 900mm (standard)
- Window: 1500 × 1200 mm (typical living)
- Roof overhang: 600mm minimum
- Stair: 250×175mm tread/riser

Electrical:
- 1-phase 230V (if not specified and total demand < 100A)
- 3-phase 400V (if total demand ≥ 100A)
- TT system (Bangkok standard)
- RCD 30mA (residential)
- Main breaker: based on calculated demand
- Wire: 2.5mm² (lighting), 4mm² (general), 6mm² (heavy)

Sanitary:
- 1 toilet, 1 sink, 1 shower per bathroom
- Water tank: 1000L (4 occupants)
- Septic: 1500L
- Pump: 25m head (typical 2-story)

Civil:
- Soil bearing: 8 t/m² (Bangkok assumption)
- Spread footing for 1-2 stories
- f'c = 240 ksc
- fy = 4000 ksc (DB16+)
```

### 9.2 What AI Never Guesses

```
NEVER infer:
- Engineer-only properties (load bearing, structural specs)
- Brand names (no "ABB" without user spec)
- Site-specific conditions (soil, seismic)
- Building code variations from default
- Legal/zoning compliance details

If asked, AI says:
"ส่วนนี้ต้องการ engineer confirm เจ้าค่ะ"
or
"ผมต้องการข้อมูลเฉพาะของไซต์งานเพิ่มเติม"
```

### 9.3 Confidence Levels

```python
# AI sets confidence based on input source:
USER_CONFIRMED = 1.0     # Explicit from user
DETAILED_INPUT = 0.95    # From Detailed mode prompt
STRUCTURED = 1.0          # From form/JSON
SYSTEM_DEFAULT = 0.6      # Standard default value
INFERRED = 0.5            # AI inference from context (rare)
GUESS = 0.2               # No good basis (AVOID; ask instead)
```

### 9.4 When to Ask vs Default

```
Question criteria (ask if ALL are true):
✓ Property is critical to design
✓ Default value has confidence < 0.7
✓ User input doesn't imply a specific value
✓ Engineer would always ask this

If ANY of above false → apply default + mark with low confidence
```

---

## 10. Edge Cases & Ambiguity

### 10.1 Common Edge Cases

#### Edge 10.1.1: Contradictory information

```
User says: "บ้าน 2 ชั้น 3 ห้องนอน 50 ตร.ม."

Problem: 50 ตร.ม. ÷ 2 floors = 25 ตร.ม./floor
         3 bedrooms + bath + kitchen + living = won't fit in 25 ตร.ม.

AI response:
   "ขออภัยเจ้าค่ะ — 50 ตร.ม. รวม 3 ห้องนอนใน 2 ชั้นอาจคับแคบ
   ปกติบ้าน 3 ห้องนอนต้องการอย่างน้อย 100-120 ตร.ม.
   นายท่านต้องการให้:
   • ลดเหลือ 1-2 ห้องนอน หรือ
   • ขยายเป็น 100-120 ตร.ม.?"
```

#### Edge 10.1.2: Missing required info

```
User says: "ออกแบบไฟฟ้าให้หน่อย"

Problem: No project, no rooms, no loads specified.

AI response:
   "เพื่อออกแบบระบบไฟฟ้าได้ Omnia ต้องการข้อมูลพื้นฐานก่อน:
   1. บ้านกี่ชั้น และ พื้นที่ประมาณเท่าไหร่?
   2. มีห้องอะไรบ้าง?
   3. มีอุปกรณ์ไฟฟ้าหลักอะไรบ้าง?
   
   หรือ นายท่านอาจเริ่มจาก Brief mode — บอก Omnia เป็นประโยคสั้นๆ
   ว่าอยากได้บ้านแบบไหน?"
```

#### Edge 10.1.3: Out-of-scope request

```
User says: "ออกแบบโรงงานพันสายไฟใต้ดิน 3 เฟส 1500A"

Problem: Industrial > residential scope; commercial-grade load.

AI response:
   "ขออภัยเจ้าค่ะ — SCAFFOLD ปัจจุบันรองรับ:
   • บ้านพักอาศัย 1-4 ชั้น
   • ทาวน์เฮาส์ 4 ชั้น
   • ร้านค้า/สำนักงานขนาดเล็ก (Phase 2+)
   
   โครงการระดับโรงงานควรใช้ระบบ BIM specialized
   (Revit MEP / AutoCAD Plant3D ฯลฯ)"
```

#### Edge 10.1.4: Cross-discipline conflict

```
User specifies in different turns:
   "ครัวรวมห้องน้ำ"   ← architecturally weird
   "RCD all outlets"   ← electrical std
   "no septic"          ← sanitary problem

AI response:
   "ขอสรุปประเด็นที่ต้องชี้แจง:
   • ครัวกับห้องน้ำในไทยมักแยกกัน เพราะ:
     - กลิ่นและน้ำใช้กันคนละแบบ
     - ความปลอดภัย electrical (RCD ในครัวต้อง 30mA)
   • โดยไม่มี septic — น้ำเสียจะไปทางไหน?
   
   แนะนำให้:
   1. แยกครัว-ห้องน้ำ
   2. ติด septic 1,500L (ตาม Royal Decree BE 2522)
   3. RCD ทุกตู้ที่ใกล้น้ำ
   
   นายท่านโอเคไหม?"
```

### 10.2 Ambiguity Resolution Pattern

```
1. Detect ambiguity (multiple valid interpretations)
2. Generate top 2-3 interpretations
3. Ask user to confirm: "ผมตีความว่า [interp 1] / [interp 2] — อันไหนถูก?"
4. Apply chosen interpretation
5. Log decision in audit trail
```

---

## 11. Confidence Scoring

### 11.1 Confidence Per Source

```
Source            Confidence
─────────────────  ────────────
User explicit      1.0
User inferred*     0.85
Detailed input     0.95
Structured JSON    1.0
Form submission    1.0
XLSX upload         1.0
Catalog default    0.75
Standard formula   1.0 (for calc results)
System default     0.6
AI inference       0.5
AI guess           0.2 (avoid!)

* User explicitly stated but with ambiguity:
  "บ้าน 2 ชั้น 3 ห้องนอน" — bedrooms confirmed, floor distribution inferred.
```

### 11.2 Aggregate Project Confidence

```
project_confidence = weighted_avg(
    property_confidence
    weighted by importance to design
)

LOD vs Project Confidence:
  LOD 100: avg ≥ 0.6 (concept stage)
  LOD 200: avg ≥ 0.8 (design intent)
  LOD 300: avg ≥ 0.9 (detailed)
  LOD 350+: avg ≥ 0.95 (signed off)
```

### 11.3 Confidence-Based UI Behavior

```
0.95-1.0 confidence: shown as confirmed (green stripe) ✓
0.7-0.95:            shown as default (yellow stripe) ✦
0.5-0.7:             shown with hint "ต้องการ confirm" (mild warning)
<0.5:                shown as unknown (red stripe) ⚠
```

---

## 12. Error Recovery

### 12.1 AI Parsing Failure

When AI can't extract structured data from input:

```
1. Log error to audit trail
2. Show user generic chat-style error:
   "Omnia ฟังไม่ออก ขออภัยเจ้าค่ะ
    ลองพิมพ์ใหม่ในรูปแบบ:
    'บ้าน X ชั้น Y ห้องนอน ขนาด Z ตร.ม.'
    หรือ paste prompt แบบ Mozart-style ได้เจ้าค่ะ"
3. Offer one-click examples: [Brief example] [Detailed example] [Structured]
```

### 12.2 Backend Failure

When backend service is down:

```
1. UI shows banner: "การประมวลผลขัดข้อง — ลองใหม่อีกครั้ง"
2. Save user input locally (don't lose draft)
3. Retry with exponential backoff
4. After 3 failures: alert engineer / admin
```

### 12.3 Model Validation Failure

When generated model violates fundamental rules:

```
1. Show error to user but don't expose internals:
   "ไม่สามารถสร้าง model ตามที่ระบุได้ — ตรวจสอบความถูกต้องของข้อมูล"
2. Internal: log full validation error
3. Suggest 1-3 alternatives:
   - "ลองลดจำนวน [ห้อง/ชั้น/...]?"
   - "ลองเปลี่ยน [parameter] เป็น [alt]?"
   - "ลองคุยกับ engineer เพื่อ override?"
```

---

## 13. Prompt Engineering Best Practices

### 13.1 For Frontend Engineers Building Brief Mode

```
DO:
- Stream AI responses (incremental)
- Show typing indicator
- Save chat history to DB (not localStorage)
- Render Markdown in responses (bold, lists)
- Render inline cards in bot bubbles
- Allow keyboard Enter to send
- Show character/word count subtly
- Provide example prompts initially
- Highlight Thai/English mixed input handling

DON'T:
- Block UI during streaming
- Lose draft on tab switch
- Show raw JSON in chat (use formatted cards instead)
- Allow message > 10,000 chars (likely structured data, not chat)
- Mix Thai and English in one bubble (split by language)
```

### 13.2 For Backend AI Engineers

```
DO:
- Use streaming Server-Sent Events
- Cache parsed sections (avoid re-parsing on retry)
- Log every AI inference to audit trail
- Set max_tokens to 4000 (covers full chat response)
- Use system prompt with persona + 5 Mental Models
- Inject formula_registry as RAG context
- Validate output JSON before returning

DON'T:
- Use temperature > 0.7 (too creative for engineering)
- Allow recursion (chain-of-thought stays within turn)
- Skip status field on returned properties
- Mix domains (electrical AI handles only electrical)
- Forget to set confidence (always set!)
```

### 13.3 Prompt Template Structure

```
System prompt (Omnia persona):
   You are Omnia, the chief AI assistant for SCAFFOLD BIM Native.
   ...
   
   Critical Rules:
   - Always work in BIM mental model (objects, not drawings)
   - Always set Property<T>.status correctly
   - Always reference formula_registry for calculations
   - Always include confidence
   - Always respond in Thai (primary) with English fallback

System context:
   {full ${SCAFFOLD_DESIGN.md} content}
   {full ${SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md} content}
   {relevant formula_registry sections}

User input:
   {user's text/JSON/form data}

Instructions:
   Parse the user input.
   Identify tier (Brief / Detailed / Structured).
   Generate model state JSON.
   Generate chat response (if Brief/Detailed).
   Validate against standards.
   Return both.
```

---

## 14. Integration with Document Catalog

### 14.1 Flow

```
Tier 1/2/3 input
       │
       ▼
   Brief / Detailed / Structured pipeline
       │
       ▼
   BIM Model in DB
       │
       ▼ (asynchronously)
   Document Generator (per SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md)
       │
       ├─ A1: Floor plans
       ├─ E1: SLD
       ├─ E2: Load schedule
       ├─ ... (all 17 documents)
       │
       ▼
   Documents available in Document Center
```

### 14.2 Tier → LOD → Documents Map

```
Tier 1 (Brief):
   Output LOD: 100
   Available documents: X1 (summary), partial A1 (preliminary)
   Status: preliminary
   
Tier 2 (Detailed) with sufficient input:
   Output LOD: 200
   Available documents: All 17 (status: for_review)
   
Tier 3 (Structured) with full input:
   Output LOD: 200+
   Available documents: All 17 (status: for_review or for_construction)
```

### 14.3 Engineer Signoff Pathway

```
After Tier 2 or Tier 3 input:
   1. Model at LOD 200
   2. AI generates all documents (P2 engineer package)
   3. Engineer opens P2 package
   4. Reviews & either:
      - Signs off → status = for_construction
      - Requests revisions → status remains for_review
      - Rejects → user must revise model
   5. After signoff: model LOD 350, P3 (contractor package) available
```

---

## 15. Versioning

```
v1.0 (2026-05) Initial release
   - 3 tier model (Brief / Detailed / Structured)
   - Mode detection algorithm
   - Discipline-specific templates (5 templates)
   - Confidence scoring
   - Edge case handling
   - Integration with document catalog
   - Reference: Mozart prompt example (Tier 2 standard)

Pending v1.1:
   - English-language prompt templates (alt to Thai)
   - Multi-turn refinement strategies
   - More discipline templates (HVAC, fire alarm, security)
   - Voice input (Phase 2)
```

---

End of `SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md`. Read in conjunction with:
- `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` — what gets produced from AI commands
- `SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md` — what happens after AI command → engineer
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — backend architecture
- `SCAFFOLD_01_formula_registry.txt` — calculation reference
- `ACA_Mozart_KNOWHOW.md` — Tier 2 precedent
