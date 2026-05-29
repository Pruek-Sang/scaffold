# SCAFFOLD — Document Detail Specification (LOD 300) — PART 2

**Document:** `SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md`
**Status:** LOCKED v1.0 — continuation of Part 1
**Covers:** Electrical (E1-E5), Sanitary (S1-S3 deepened), Cross-Discipline (X1-X3),
            Semantic Test Mapping, Acceptance Criteria

---

## 6. Electrical Documents Detail

Electrical was already deep (Mozart legacy). LOD 300 mainly adds phase split + completeness.

### 6.1 E1 — Single Line Diagram + Panel Schedule (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Service entrance (from utility) with meter
☐ Main breaker (MDB) with rating (A)
☐ Main bus
☐ Sub-panels (LP1, LP2...) with feeder size
☐ Every branch circuit shown:
   - circuit number
   - description (which load)
   - breaker rating (A)
   - wire size (mm²)
   - cable type (e.g., THW, NYY)
☐ Grounding system (TN-C-S) with earth electrode
☐ Equipotential bonding (water pipe, structure)
☐ Solar/EV circuits (if brief flagged)
☐ Panel schedule table (per panel):
   circuit #, description, load (W), breaker, wire, phase
☐ Total connected load
☐ Total demand load (after demand factor)
☐ Voltage/phase declaration (220V 1φ or 380V 3φ)
☐ Title block + audit tag

LOD 300 DELTA:
   + Equipotential bonding (was: missing)
   + Cable type per circuit (was: just wire size)
   + Feeder sizing for sub-panels (was: missing)
```

### 6.2 E2 — Load Schedule (LOD 300, PHASE SPLIT) ← นายท่าน's concern

```
นายท่าน said: "Load schedule 1 phase, 3 phase" should be distinguished.

LOD 300 = phase-aware load schedule.

STRUCTURE:

§1 — SERVICE DECLARATION
   ☐ Determine service type:
      Single-phase 220V (typical small residential)
      Three-phase 380V/220V (larger residential, heavy loads)
   ☐ State which, with reasoning (total load threshold)

§2 — LOAD SCHEDULE TABLE
   For SINGLE-PHASE:
      Columns: Ckt#, Description, Connected(W), DemandFactor,
               Demand(W), Wire(mm²), Breaker(A)
      One phase column (L-N)

   For THREE-PHASE:  ← the split นายท่าน wants
      Columns: Ckt#, Description, Connected(W), DemandFactor,
               Demand(W), Wire(mm²), Breaker(A), PHASE(L1/L2/L3)
      Phase balancing section:
         L1 total load
         L2 total load
         L3 total load
         Imbalance check (max 10-15% between phases)

§3 — DEMAND CALCULATION
   ☐ Per-category demand factors (lighting 100%, outlets 70%, etc.)
   ☐ Total connected load
   ☐ Total demand load
   ☐ Main breaker sizing from demand
   ☐ Service capacity check

§4 — PHASE BALANCE (3φ only)
   ☐ Loads distributed across L1/L2/L3
   ☐ Imbalance within acceptable range
   ☐ Largest single load doesn't overload one phase

REQUIREMENTS:
   ☐ If total demand > threshold (e.g., 1φ limit) → recommend 3φ
   ☐ Phase column present when 3φ
   ☐ Phase balance table when 3φ
   ☐ Wire sizing per IEC 60364 / วสท.

LOD 300 DELTA:
   + Service type determination (1φ vs 3φ) — was: assumed 1φ
   + Phase assignment column (3φ) — was: missing
   + Phase balance check — was: missing
   + Demand factor per category — was: flat
```

### 6.3 E3 — Lighting RCP (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Reflected ceiling plan (mirror of floor plan)
☐ Light fixtures per room (≥ 1 per room)
☐ Fixture types tagged (downlight, pendant, fluorescent)
☐ Fixture schedule (type, wattage, lumens, mounting)
☐ Switch locations
☐ Switch types (1-gang, 2-gang, dimmer, 2-way)
☐ Switch-to-fixture associations (circuit lines or callouts)
☐ Ceiling height per room (RCP shows ceiling)
☐ Emergency/exit lighting (if applicable)
☐ Legend + north + scale + title block + audit tag
```

### 6.4 E4 — Receptacle Plan (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Outlets per room (≥ code minimum)
☐ Outlet types (general, GFCI, dedicated, floor)
☐ GFCI in wet areas (bathroom, kitchen, outdoor) — code requirement
☐ Dedicated circuits (AC, water heater, etc.)
☐ Mounting heights noted (standard 300mm, counter 1100mm)
☐ Outlet-to-circuit associations
☐ Spacing per code (outlets within X m on each wall)
☐ Legend + north + scale + title block + audit tag

LOD 300 DELTA:
   + GFCI placement in wet areas (code-critical)
   + Mounting heights (was: missing)
   + Code-compliant spacing
```

### 6.5 E5 — AutoLISP Script (LOD 300 = produces LOD 300 drawing)

```
LOD 300 = the script, when run, produces a LOD 300 drawing:
☐ Script imports into AutoCAD without error
☐ Creates entities on correct layers (per BIM Convention §03.3)
☐ Produces dimensions, not just geometry
☐ Includes block insertions (fixtures, symbols)
☐ Sets up layers, linetypes, text styles
☐ Header comment with audit tag + generation info
☐ Idempotent (running twice doesn't duplicate)
```

---

## 7. Sanitary Documents Detail (DEEPENED)

Sanitary was shallow (layout + list + calc). Now LOD 300 with riser + drainage depth.

### 7.1 S1 — Pipe Layout (LOD 300, DEEPENED) ← นายท่าน's concern

```
นายท่าน said: "เอกสารวางท่อ" should have proper depth.

BEFORE (shallow): single layout with some pipes.

AFTER (LOD 300): complete plumbing layout with all systems + riser.

REQUIRED STRUCTURE:

§1 — COLD WATER SUPPLY PLAN
   ☐ Supply lines from meter/tank to every fixture
   ☐ Pipe diameters labeled (1/2", 3/4", 1")
   ☐ Material (PP-R, PVC)
   ☐ Shut-off valve locations
   ☐ Pressure zones

§2 — HOT WATER SUPPLY PLAN (if applicable)
   ☐ Hot water lines from heater
   ☐ Pipe diameters + material (PP-R PN20)
   ☐ Water heater location

§3 — DRAINAGE / WASTE PLAN
   ☐ Drainage lines from every fixture
   ☐ Pipe diameters (2", 3", 4")
   ☐ Slope direction + ratio (→ 1:100)
   ☐ Floor drains
   ☐ Cleanout locations
   ☐ Connection to main sewer/septic

§4 — VENT PLAN
   ☐ Vent stack from drainage
   ☐ Vent through roof
   ☐ Vent diameters

§5 — RISER DIAGRAM  ← NEW DEPTH (was missing)
   ☐ Vertical schematic showing pipes between floors
   ☐ Fixture connections per floor
   ☐ Stack continuity
   ☐ Vent termination

REQUIREMENTS:
   ☐ Every fixture from S2 connected (supply + drain)
   ☐ Pipe diameters per fixture unit calculation (S3)
   ☐ Slopes meet minimum (§ BIM Convention 09.4.5)
   ☐ Legend (pipe types, fixtures) + north + scale + title block

LOD 300 DELTA:
   + Separate supply/hot/drainage/vent layers (was: combined)
   + Riser diagram (was: missing entirely)
   + Slope annotations (was: missing)
   + Cleanout + valve locations (was: missing)
   + Connection to main/septic (was: missing)
```

### 7.2 S2 — Fixture Schedule (LOD 300 table)

```
LOD 300 = complete fixture list with units for sizing:

Columns:
   ID (tag)
   Fixture type (WC, lavatory, shower, sink, etc.)
   Location (room)
   WSFU cold (Water Supply Fixture Unit)
   WSFU hot
   DFU (Drainage Fixture Unit)
   Trap size
   Supply connection size
   Quantity
   Brand/spec placeholder

Requirements:
   ☐ Every fixture from S1 appears
   ☐ WSFU/DFU per วสท./IPC values
   ☐ Totals (used in S3 sizing)
```

### 7.3 S3 — Pump & Tank Calculation (LOD 300, DEEPENED)

```
LOD 300 = complete water system sizing calc.

REQUIRED STRUCTURE:

§A — DEMAND CALCULATION
   ☐ Total WSFU (from S2)
   ☐ Peak demand (gpm/lpm) via Hunter's curve or วสท. method
   ☐ Daily consumption estimate (occupants × usage)

§B — STORAGE TANK SIZING
   ☐ Required storage volume (daily demand × reserve factor)
   ☐ Tank dimensions
   ☐ Underground vs overhead decision
   ☐ Roof tank sizing (if gravity feed)

§C — PUMP SIZING
   ☐ Required flow rate (peak demand)
   ☐ Required head (height + friction + residual pressure)
   ☐ Pump power calculation
   ☐ Pump selection (HP/kW)
   ☐ Pressure tank sizing (for auto-pump)

§D — DRAINAGE CHECK
   ☐ Total DFU (from S2)
   ☐ Main drain sizing
   ☐ Slope verification

§E — HOT WATER (if applicable)
   ☐ Heater sizing (occupants × demand)

REQUIREMENTS:
   ☐ Formulas shown (not just results)
   ☐ Code references (วสท. 2001, IPC)
   ☐ Cross-reference to S1 (pipe sizes) + S2 (fixtures)

LOD 300 DELTA:
   + Demand calc method shown (was: result only)
   + Storage + pump + pressure tank (was: partial)
   + Drainage check (was: missing)
   + Hot water sizing (was: missing)
```

---

## 8. Cross-Discipline Documents Detail

### 8.1 X1 — Project Summary (LOD 200 — owner-facing, less detail OK)

```
X1 is OWNER-facing → LOD 200 (overview) is appropriate, not LOD 300.

ELEMENT CHECKLIST:
☐ Cover page
☐ Table of contents
☐ Project overview (floors, beds, baths, area, orientation, budget)
☐ Design summary (in plain language)
☐ Document list (all 22 docs with status)
☐ Drawing thumbnails (optional)
☐ Engineer review status
☐ Next steps for owner
☐ Disclaimer
☐ Audit tag

Note: X1 is intentionally LESS technical (owner reads it).
Detail lives in the discipline documents; X1 is the friendly summary.
```

### 8.2 X2 — Validation Report (LOD 300 data)

```
X2 is ENGINEER-facing → LOD 300 (complete rule outcomes).

ELEMENT CHECKLIST:
☐ Per-discipline validation results
☐ Each rule: PASS / FAIL / WARNING / INFO
☐ Standards referenced per rule (วสท./TIS/ACI/IEC)
☐ Cross-document consistency checks:
   - A1 room count = A6 section rooms
   - C1 columns = C4 footings
   - S1 fixtures = S2 schedule
   - E1 circuits = E2 schedule
☐ LOD 300 completeness check per document
☐ Element count verification (per §3 contract)
☐ Action items for engineer
☐ Overall verdict
☐ Audit tag

LOD 300 DELTA:
   + Cross-document consistency (was: per-doc only)
   + Element count verification (was: missing)
   + LOD completeness gate (was: missing)
```

### 8.3 X3 — Site Plan (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Lot boundary with dimensions
☐ Building footprint positioned
☐ All 4 setbacks dimensioned + labeled
☐ Setback compliance table (4 rows, PASS/FAIL each)
☐ Driveway from public road
☐ Parking layout
☐ North arrow (large)
☐ Adjacent properties (4 sides)
☐ Utility connections (water, electric, sewer) with symbols
☐ Drainage flow direction
☐ Hardscape (paths, patio)
☐ FAR (Floor Area Ratio) calculation
☐ Building height note
☐ Building Control Act reference
☐ Scale + title block + audit tag
```

---

## 9. Semantic Test Mapping

Maps LOD 300 elements → tests that verify them (fixes "test too shallow" problem).

### 9.1 The Problem This Solves

```
นายท่าน noted: "หลาย test ยังเช็คแค่เปิดไฟล์ได้/metadata มี
                ไม่ได้เช็คว่า layout/ตาราง/diagram ถูกชนิดจริง"

LOD 300 needs LOD 300 tests:
   SHALLOW test:  "PDF opens + has metadata"  ← current, insufficient
   LOD 300 test:  "PDF has ≥ 4 dimension strings, fixtures in wet rooms,
                   section markers, beam table with N rows"  ← required
```

### 9.2 Element → Test Mapping (per document)

```
Document  LOD 300 element             Test assertion
─────────────────────────────────────────────────────────────────────
A1        dimension strings ≥ 4       count dimension entities in DXF
A1        fixtures in wet rooms       assert WC/lavatory blocks present
A1        door swing + tag            count door blocks with swing arc
A1        section markers ≥ 2         assert A-A/B-B markers present
A1        legend                      assert legend block exists

A6        sections ≥ 2                count section sheets
A6        FFL per floor               count FFL labels = floor_count
A6        wall thickness labels       regex for "NNN mm" thickness

C1        beam table rows             parse table, count beam rows ≥ 1
C1        column table rows           parse table, count column rows ≥ 1
C1        slab table rows             parse table, count slab rows ≥ 1
C1        formula derivations ≥ 3     count formula blocks

C2        rebar rows ≥ members        cross-check with C1 member count
C3        combinations = 6            assert U1-U6 present
C4        footing cross-section       assert detail present

E2        phase column (if 3φ)        assert L1/L2/L3 column when 3φ
E2        phase balance table         assert balance section when 3φ

S1        supply + drain + vent       assert all 3 systems on layers
S1        riser diagram               assert riser section present
S1        slope annotations           regex for "1:NN" slopes
S3        demand + tank + pump        assert all 3 calc sections

X2        cross-doc consistency       run consistency checks
X2        element count verification  verify each doc meets §3 counts
```

### 9.3 The LOD 300 Test Pattern

```python
# Pattern for a LOD 300 semantic test (not shallow)

# SHALLOW (insufficient):
def test_c1_exists():
    assert c1_pdf.opens()
    assert c1_pdf.has_metadata()
    # ← passes even if C1 is empty!

# LOD 300 (sufficient):
def test_c1_has_complete_member_design():
    text = extract_pdf_text(c1_pdf)

    # Beam table present + populated
    beam_rows = count_table_rows(text, section="BEAM DESIGN")
    assert beam_rows >= 1, "C1 missing beam design table"

    # Column table present + populated
    column_rows = count_table_rows(text, section="COLUMN DESIGN")
    assert column_rows >= 1, "C1 missing column design table"

    # Slab table present
    assert "SLAB DESIGN" in text, "C1 missing slab design"

    # Formulas shown (not just results)
    formula_count = count_formulas(text)
    assert formula_count >= 3, "C1 shows results without derivation"

    # Cross-check: beams in C1 = rebar rows in C2
    c1_beams = extract_beam_tags(text)
    c2_members = extract_rebar_members(c2_xlsx)
    assert set(c1_beams).issubset(set(c2_members)), \
        "C1 beams missing from C2 rebar schedule"
```

### 9.4 Where These Tests Live

```
These extend the existing test suites:
   - Test Handoff File 02 (Document Semantic) → add LOD 300 assertions
   - Test Handoff File 02 Addendum → already has A6/A7/C4/X3 basics
   - This mapping → upgrades all from "shallow" to "LOD 300"

New test files:
   src/backend/tests/exports/test_lod300_completeness.py
      → verifies every document meets its §3 element counts
   src/backend/tests/exports/test_cross_document_consistency.py
      → verifies X2 cross-checks (already stubbed in Addendum)
```

---

## 10. Acceptance Criteria

### 10.1 Per-Discipline LOD 300 Completeness

```
ARCHITECTURE
☐ A1 has all §4.1 elements (hatch, fixtures, dimensions, sections markers)
☐ A2 has 4 elevations with FFL + windows accurate
☐ A3/A4 schedules complete (every door/window, every column)
☐ A5 BOQ quantities traceable to model, prices sourced
☐ A6 sections with FFL + ceiling heights + foundation
☐ A7 roof with slopes + drainage

CIVIL (the big balance fix)
☐ C1 has beam table (all beams) ← was missing
☐ C1 has column table (all columns) ← was missing
☐ C1 has slab table ← was missing
☐ C1 has formula derivations ≥ 3
☐ C2 rebar rows ≥ member count
☐ C3 all 6 load combinations
☐ C4 footing cross-sections + grade beams

ELECTRICAL
☐ E1 SLD complete with bonding + cable types
☐ E2 phase split (1φ/3φ determination + phase column + balance) ← was missing
☐ E3 lighting per room + fixture schedule
☐ E4 receptacles + GFCI in wet areas
☐ E5 AutoLISP produces LOD 300 drawing

SANITARY (the other balance fix)
☐ S1 has supply + hot + drainage + vent ← was combined
☐ S1 has riser diagram ← was missing
☐ S1 has slope annotations ← was missing
☐ S2 fixture schedule with WSFU/DFU
☐ S3 demand + tank + pump + drainage + hot water ← was partial

CROSS-DISCIPLINE
☐ X1 owner summary (LOD 200 OK)
☐ X2 cross-document consistency checks
☐ X3 site plan with setback compliance
```

### 10.2 Universal LOD 300 Gates

```
☐ Every drawing has dimension strings (≥ §3 count)
☐ Every drawing has legend + north + scale
☐ Every schedule fully populated (no TBD/0 in critical cells)
☐ Every calc shows formulas (not just results)
☐ Every document meets its §3 element count contract
☐ No mojibake anywhere (fixes the existing bug นายท่าน found)
☐ All disciplines reach depth parity (no Drawing+BOQ-only discipline)
```

### 10.3 Balance Verification

```
☐ Civil C1 substance ≈ Electrical E1+E2 substance (member tables)
☐ Sanitary S1+S3 substance ≈ Electrical depth (riser + full calc)
☐ No discipline is "second-class" (Drawing + BOQ only)
☐ Engineer-of-Record confirms each discipline is sign-able
```

### 10.4 Test Depth Upgrade

```
☐ Shallow tests upgraded to LOD 300 (per §9.2 mapping)
☐ test_lod300_completeness.py verifies element counts
☐ test_cross_document_consistency.py verifies X2 checks
☐ No test passes on an empty/placeholder document
☐ Tests verify "right kind of content" not just "file opens"
```

---

## 11. Glossary

| Term | Meaning |
|---|---|
| **LOD** | Level of Development (BIM detail/completeness standard) |
| **LOD 200** | Design — approximate, not buildable |
| **LOD 300** | Construction Documents — buildable, engineer-signable |
| **LOD 350** | Coordination — LOD 300 + clash detection (roadmap) |
| **Dimension string** | Chain of dimensions (outside→inside) |
| **Poché / hatch** | Fill pattern on cut walls in plan/section |
| **FFL** | Finished Floor Level |
| **Member table** | Table listing all beams/columns/slabs with design data |
| **WSFU** | Water Supply Fixture Unit |
| **DFU** | Drainage Fixture Unit |
| **Riser diagram** | Vertical schematic of plumbing between floors |
| **Phase balance** | Distributing 3φ loads evenly across L1/L2/L3 |
| **Depth parity** | All disciplines equally complete (the balance goal) |
| **Element count contract** | Countable minimums a test can verify (§3) |
| **Shallow test** | Test that only checks "file opens" (insufficient) |
| **Balance principle** | Enrich documents (depth) not multiply them (count) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial LOD 300 detail spec, balanced disciplines |

---

## End of Document Detail Specification (Part 2)

```
This document (Parts 1+2) fixes the two gaps นายท่าน found:

GAP 1 (ความละเอียดไม่เคยกำหนด):
   → LOD 300 defined per document
   → Element count contract (§3) makes "detailed enough" countable
   → Universal requirements (§1) set the construction-ready baseline

GAP 2 (discipline ไม่สมดุล):
   → Civil C1 deepened: beam + column + slab tables (was: dump file)
   → Sanitary S1 deepened: supply + drainage + vent + riser (was: combined)
   → Sanitary S3 deepened: full demand + tank + pump calc
   → Electrical E2: phase split 1φ/3φ + balance (was: assumed 1φ)
   → Balance through DEPTH (richer files), not COUNT (no scope explosion)

Result: 22 documents, each LOD 300, all disciplines sign-able.
Timeline: +1 month (per นายท่าน's accepted trade-off).

The lock holds: no discipline is second-class.
An engineer can review and sign every document.
A builder can build from every drawing.
A test verifies real content, not just "file opens."
```
