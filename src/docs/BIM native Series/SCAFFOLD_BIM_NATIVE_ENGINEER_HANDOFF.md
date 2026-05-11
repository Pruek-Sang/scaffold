# SCAFFOLD BIM Native — Engineer Handoff

> **Purpose:** Define the workflow, responsibilities, liabilities, and communication patterns for transferring designs from SCAFFOLD AI to licensed Thai engineers for review and signoff.
> **Companion to:** `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` (what gets handed off) + `SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md` (how the design was created)
> **Reference:** `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (architecture), Royal Decree BE 2522, Civil Engineering Act
> **Version:** 1.0 (2026-05)
> **Audience:** Engineering reviewers, AI agents implementing review workflows, legal/compliance teams

---

## Table of Contents

```
0. How to Read This Document
1. Engineer Handoff Philosophy (4 principles)
2. The Three-Stage Handoff Lifecycle
3. Engineer Role & Responsibilities
4. The Engineer Review Workflow
5. Document Package Contents (P2 Engineer Package)
6. Round-Trip Protocol (CAD edits → SCAFFOLD model)
7. Signoff Process & Legal Implications
8. Liability Boundaries
9. Communication Patterns
10. Revision Management
11. Multi-Engineer Workflows
12. Disputes & Override Procedures
13. Engineer Onboarding to SCAFFOLD
14. Engineer Tools & Support
15. Compliance & Standards
16. Edge Cases
17. Audit Trail Specification
18. Versioning
```

---

## 0. How to Read This Document

This document defines the **post-AI workflow** — what happens after SCAFFOLD's AI has created a BIM model, generated documents, and presented them to an engineer for review.

```
Owner/Power User input (per AI_COMMAND_GUIDE)
         ↓
SCAFFOLD AI creates BIM model
         ↓
Documents generated (per DOCUMENT_CATALOG)
         ↓
═══ ENGINEER HANDOFF BEGINS HERE ═══
         ↓
Engineer reviews → revises → signs off
         ↓
Project enters construction phase
```

**For engineering reviewers:** This is your operating manual. Reading it cover-to-cover is recommended before first SCAFFOLD project.

**For AI agents:** When building review UI, ensure every interaction respects the liability boundaries in Section 8.

**For legal/compliance:** This document encodes Thai professional engineering practice. Updates require legal review.

---

## 1. Engineer Handoff Philosophy

### 1.1 Four Principles

#### Principle 1: Engineer signoff is the legal trigger

```
Before signoff:
   - Model is a DESIGN STUDY
   - Documents are DRAFTS
   - Liability: SCAFFOLD platform
   
After signoff:
   - Model is APPROVED FOR CONSTRUCTION
   - Documents are SEALED ENGINEERING DELIVERABLES
   - Liability: signed engineer (under PE license)
```

The signoff is not a software state change — it's a legal act under the Civil Engineering Act of Thailand. SCAFFOLD's job is to make that act **explicit, traceable, and revocable within the prescribed window**.

#### Principle 2: Engineer reviews the MODEL, not the document

```
WRONG: Engineer reviews PDF → annotates with red pen → signs PDF
RIGHT: Engineer reviews MODEL in Canvas → modifies engineer-only 
       properties → regenerates documents → signs MODEL state
```

Documents are *views* of the model (per Document Catalog Principle 1). Annotating a PDF doesn't change the model. SCAFFOLD enforces this by:
- PDFs are read-only (no edit field)
- Engineer modifications happen in Canvas via Property\<T\> editor
- Regeneration produces updated PDFs reflecting model state

#### Principle 3: Engineer-only properties are sacred

```
Properties marked `engineer_only: true` cannot be modified by:
- Owner
- Contractor
- Other engineers (without override procedure)
- AI (under any circumstance)

Examples of engineer-only properties:
- Load bearing (wall structural role)
- Beam dimensions
- Foundation type & sizing
- Wire size (if engineer specified)
- Specific equipment models (if engineer specified)
- Site soil bearing capacity
- Seismic zone factor
```

If a property starts as `default` and engineer modifies it, it transitions to `engineer_only` automatically. Engineer's edits *lock* the property.

#### Principle 4: Round-trip preserves engineer intent

```
SCAFFOLD generates DXF → engineer opens in AutoCAD → edits
                              ↓
                       Save DXF (XDATA preserved)
                              ↓
                       Upload back to SCAFFOLD
                              ↓
                  SCAFFOLD parses XDATA → diff
                              ↓
                  Apply engineer's changes to model
```

Engineer's CAD edits sync back to the BIM model. This is the **engineer's right** — SCAFFOLD's design must support it.

### 1.2 What Engineer Handoff Is NOT

- ❌ Not a PDF review (annotating PDF ≠ changing the model)
- ❌ Not a permission grant (engineer can't grant other people permissions)
- ❌ Not a rubber stamp (engineer must actually review)
- ❌ Not a substitute for professional judgment (AI suggests; engineer decides)
- ❌ Not perpetual (signoff valid for specific run; revisions require re-signoff)

---

## 2. The Three-Stage Handoff Lifecycle

### 2.1 Three Stages

```
┌─────────────────────────────────────────────────────────────┐
│                                                              │
│   STAGE 1: REVIEW                                            │
│   ─────────────────                                          │
│   Engineer assigned                                          │
│   ↓                                                          │
│   Engineer opens project, opens Canvas                       │
│   ↓                                                          │
│   Engineer reviews all engineer-only properties              │
│   ↓                                                          │
│   Engineer adds notes, modifies values, runs validation     │
│   ↓                                                          │
│   Status: for_review                                         │
│                                                              │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│   STAGE 2: SIGNOFF                                           │
│   ──────────────────                                         │
│   Engineer opens Engineer Review page                        │
│   ↓                                                          │
│   Sees discipline status panel                               │
│   ↓                                                          │
│   Selects disciplines to sign (Arch/Elec/Sani/Civ)           │
│   ↓                                                          │
│   Confirms by entering license number                        │
│   ↓                                                          │
│   System generates signed PDF + audit entry                  │
│   ↓                                                          │
│   Status: for_construction                                   │
│                                                              │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│   STAGE 3: HANDOFF TO CONTRACTOR                             │
│   ─────────────────────────────────                          │
│   Contractor package P3 unlocked                             │
│   ↓                                                          │
│   Contractor downloads ZIP                                   │
│   ↓                                                          │
│   Contractor uses for bidding/construction                   │
│   ↓                                                          │
│   Field changes flow back to engineer                        │
│   ↓                                                          │
│   Engineer either approves or requires revision              │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 Project States Throughout Lifecycle

| State | LOD | Status | Who can edit | Documents available |
|---|---|---|---|---|
| Brief mode | 100 | preliminary | Owner | Summary, partial floor plan |
| Design refined | 200 | for_review | Owner + AI | All discipline docs (draft) |
| Engineer reviewing | 200 | for_review | Owner + Engineer | All discipline docs (draft) |
| Awaiting signoff | 200 | for_review | Engineer only | All discipline docs (draft) |
| Signed off | 300+ | for_construction | Engineer only | Engineer-stamped docs |
| Construction phase | 350+ | for_construction | Engineer only | All including contractor pkg |
| As-built | 500 | as_built | Engineer only | Final stamped docs |

---

## 3. Engineer Role & Responsibilities

### 3.1 Engineer Types

| Type | License | Role | When Required |
|---|---|---|---|
| **PE (Civil)** | TIS-Civil | Structural review/sign | C1-C4 docs |
| **PE (Electrical)** | TIS-Electrical | Electrical system review/sign | E1-E5 docs |
| **PE (Sanitary)** | TIS-Sanitary | Plumbing/sanitary review/sign | S1-S4 docs |
| **Architect** | กท. | Architecture review/sign | A1-A5 docs |
| **Multidisciplinary PE** | All 4 | Full project signoff | Single project |

### 3.2 Engineer's Responsibilities Per Discipline

#### 3.2.1 Architectural Review

```
☐ Verify room dimensions meet TIS-1018 minimum
☐ Verify daylight compliance (TIS-1330)
☐ Verify ventilation requirements
☐ Verify fire egress paths
☐ Verify accessibility (if applicable)
☐ Approve wall, door, window types
☐ Sign A1 (Floor plans), A3-A5 (schedules + BOQ)
```

#### 3.2.2 Electrical Review

```
☐ Verify demand calculation
☐ Verify voltage drop ≤ 3% all circuits
☐ Verify all RCD circuits (วสท. 4.5.3)
☐ Verify breaker coordination
☐ Verify wire sizing per ampacity table
☐ Verify ground rod resistance ≤ 5Ω
☐ Approve panel layout
☐ Sign E1 (SLD), E2 (Load Schedule), E3-E5
```

#### 3.2.3 Sanitary Review

```
☐ Verify WSFU sizing
☐ Verify pipe diameter per UPC
☐ Verify slope (waste min 1:50)
☐ Verify vent sizing
☐ Verify tank capacity
☐ Verify septic placement (≥5m from property)
☐ Verify pump sizing
☐ Sign S1 (Pipe Layout), S2-S4
```

#### 3.2.4 Civil/Structural Review

```
☐ Verify load combinations (1.4D + 1.7L per ACI)
☐ Verify beam moment/shear calculations
☐ Verify column axial loads
☐ Verify footing bearing pressure
☐ Verify seismic detailing
☐ Verify rebar specifications
☐ Verify foundation type appropriate for soil
☐ Sign C1 (Structural Calc), C2-C4
```

### 3.3 Engineer's Authorities

```
✓ Modify any engineer-only property
✓ Override system defaults with engineer judgment
✓ Lock properties (mark engineer-only after edit)
✓ Add comments to any object
✓ Sign off discipline (one or all)
✓ Revoke signoff within 24 hours
✓ Initiate revision request

✗ Modify owner-specific data (e.g., owner name)
✗ Sign off other engineer's discipline
✗ Modify already-signed properties (without unsigning first)
✗ Override regulatory requirements
✗ Modify audit trail
```

### 3.4 Engineer's Limitations

```
Engineer CANNOT:
- Sign without license verification
- Sign for discipline outside their license type
- Sign for project outside their PE jurisdiction (regional)
- Sign on a project where they have undisclosed conflict of interest
- Sign in delegated capacity (must be personal)
- Sign after license has expired
```

Engineer **MAY** delegate review tasks to staff, but **MUST PERSONALLY** sign.

---

## 4. The Engineer Review Workflow

### 4.1 Engineer Onboarding (One-Time)

```
1. Engineer registers at SCAFFOLD platform
2. Provides PE license number + discipline
3. SCAFFOLD verifies with engineering council database
4. Approval granted → engineer account active
5. Engineer can be invited to projects
```

### 4.2 Per-Project Workflow

```
Step 1: Invitation
   ──────────────
   Owner invites engineer:
     /api/v1/projects/{id}/invite_engineer
     body: { engineer_email, disciplines[] }
   
   Engineer receives:
     - Email with project link
     - Project name + brief description
     - Disciplines to review
     - Estimated complexity (LOD/spec version)

Step 2: Engineer Accept
   ──────────────────
   Engineer clicks link, logs in
   
   System verifies:
     - Engineer has license for requested disciplines
     - No conflict of interest declared
     - Project within engineer's PE jurisdiction
   
   On accept:
     - Engineer added to project_engineers table
     - Role: engineer
     - Notifications enabled
     - Project moves to status='engineer_assigned'

Step 3: Engineer Review
   ──────────────────
   Engineer opens project, opens Canvas / Engineer Review page
   
   Reviews:
     - Brief mode conversation (for context)
     - All AI inferences and defaults
     - Calculated values (with formula reference)
     - Validation report
     - Project model
   
   Modifies:
     - Engineer-only properties via Property panel
     - Adds comments to objects
     - Triggers re-validation as needed
   
   Annotates:
     - Issues found
     - Recommendations
     - Required revisions

Step 4: Discipline Decision
   ────────────────────
   Per discipline, engineer chooses:
     ✓ Sign off (mark approved)
     ✗ Request revisions (specify what)
     ○ Skip (this discipline not engineer's expertise)
   
   Approval criteria (defined by engineer):
     - All engineer-only properties confirmed
     - Validation report shows no critical issues
     - Calculations verified by engineer
     - Standards compliance confirmed

Step 5: Signoff
   ──────────
   Engineer opens Sign Off panel
   
   Selects disciplines to sign
   
   Confirms:
     - License number (re-entered)
     - License valid (system checks)
     - No conflicts (engineer confirms)
   
   System generates:
     - Signed PDF (engineer name + license + signature + date)
     - Embedded XMP metadata in PDF
     - Updated audit trail
     - Project status → for_construction
     - All documents regenerate with engineer stamp

Step 6: Construction Phase
   ──────────────────────
   Contractor package P3 unlocked
   
   Engineer remains on call for:
     - Field clarifications
     - Site condition discoveries
     - Quality issues
     - Final as-built verification
```

### 4.3 Engineer Review UI

```
┌─────────────────────────────────────────────────────────────┐
│ [TopBar]                                                    │
├──┬──────────────────────────────────────────────────────────┤
│Si│ Engineer review                                         │
│de│ ──────────────────                                       │
│ba│ Project: บ้านนายท่าน · v3 · LOD 200                     │
│r │                                                          │
│  │ ┌─ Discipline status ──────────────────────────────────┐│
│  │ │ Architecture     ✓ Signed by ผม · 12 May 2026 14:30  ││
│  │ │ Electrical       ◌ 3 items pending review             ││
│  │ │   ├ Load schedule [Review]                            ││
│  │ │   ├ Single-line diagram [Review]                      ││
│  │ │   └ Lighting RCP [Review]                             ││
│  │ │ Sanitary         ⚠ 1 critical issue                   ││
│  │ │ Civil/Structural ◌ Not started                        ││
│  │ └──────────────────────────────────────────────────────┘│
│  │                                                          │
│  │ ┌─ Engineer-only properties (47) ──────────────────────┐│
│  │ │ ▌Wall load bearing             — pending  W1, W3     ││
│  │ │ ▌Beam dimensions               — pending  B1-B5      ││
│  │ │ ▌Foundation type               — pending  F1         ││
│  │ │ ... (44 more)                                         ││
│  │ │ [Bulk fill: I confirm all defaults are correct] ✓     ││
│  │ └──────────────────────────────────────────────────────┘│
│  │                                                          │
│  │ ┌─ My signoff ─────────────────────────────────────────┐│
│  │ │ I, นายสมศักดิ์ (PE 12345), have reviewed and approve  ││
│  │ │ Architecture / Electrical / Sanitary / Civil          ││
│  │ │ ☐ Architecture  ☐ Electrical  ☐ Sanitary  ☐ Civil    ││
│  │ │                                                       ││
│  │ │ Comments: [textarea]                                  ││
│  │ │                            [Cancel] [Sign off →]     ││
│  │ └──────────────────────────────────────────────────────┘│
└──┴──────────────────────────────────────────────────────────┘
```

(Component spec in `SCAFFOLD_COMPONENT_LIBRARY.md`, page spec in `SCAFFOLD_FRONTEND_HANDOFF.md` §6.6)

---

## 5. Document Package Contents (P2 Engineer Package)

The Engineer Package is what reaches the engineer. Per `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` §9.2.

### 5.1 P2 Contents

```
P2_engineer_package_{run_id}.zip
├── 01_Project_Brief_and_Standards.pdf  ★
├── 02_Single_Line_Diagram.pdf
├── 03_Load_Schedule.xlsx
├── 04_Lighting_RCP.pdf
├── 05_Receptacle_Plan.pdf
├── 06_AutoLISP_Plugin.lsp
├── 07_Pipe_Layout.pdf
├── 08_Fixture_Schedule.xlsx
├── 09_Pump_Tank_Calc.pdf
├── 10_Structural_Calc.pdf
├── 11_Rebar_Schedule.xlsx
├── 12_Load_Combinations.pdf
├── 13_Validation_Report.pdf
├── 14_DXF_Drawings/                    ★ Round-trip enabled
│   ├── proj_arch_v3.dxf
│   ├── proj_elec_v3.dxf
│   ├── proj_sani_v3.dxf
│   └── proj_civ_v3.dxf
├── 15_Audit_Trail.pdf
├── 16_Standards_Compliance.pdf
└── 17_Engineer_Signoff_Form.pdf        ★ Pre-filled
```

### 5.2 What Makes P2 Special

```
What only engineer sees:
✓ Complete audit trail (with all AI decisions)
✓ Engineer-only property summary
✓ Validation report with all issues
✓ Pre-filled signoff form
✓ Round-trip DXF files

What other audiences don't see:
✗ Internal AI confidence scores
✗ Engineer-only property values (until engineer fills)
✗ Audit pack details (only summary visible)
```

### 5.3 Critical Document: Standards Compliance

`16_Standards_Compliance.pdf` is unique to P2. It cross-references every calculation to the applicable standard:

```
Section 1: Standards Applied
  - วสท. 2001-56 (Electrical) → applied at: SLD, Load Schedule
  - วสท. 1018-2557 (Building) → applied at: Floor plans
  - TIS 1018-2557 (Concrete) → applied at: Structural Calc
  - ACI 318-19 (Concrete design) → applied at: Beam, Column, Footing
  - ASCE 7-22 (Loads) → applied at: Wind, Seismic
  - UPC 2018 → applied at: Pipe sizing, fixture demand
  
Section 2: Deviations / Overrides
  (Empty if engineer hasn't yet modified)
  
Section 3: Engineer's Decisions Required
  - Foundation type: AI suggests spread; verify with soil test
  - Wire size: AI sized for 6mm² assuming THW PVC; verify
  - ... (all engineer-only properties listed)
  
Section 4: Compliance Checklist
  ☐ All RCD circuits ≤ 30 mA: PASS
  ☐ Voltage drop ≤ 3%: PASS
  ☐ Daylight ratio ≥ 10%: 1 issue (Bedroom 2)
  ☐ Septic ≥ 5m from property: PASS
  ☐ Structural loads include seismic: PASS (Zone 1)
  ...
```

---

## 6. Round-Trip Protocol (CAD edits → SCAFFOLD model)

This is the critical workflow where engineer edits in AutoCAD sync back to SCAFFOLD.

### 6.1 Round-Trip Flow

```
1. Engineer downloads P2 package
   ↓
2. Opens 14_DXF_Drawings/proj_arch_v3.dxf in AutoCAD
   ↓
3. Sees all objects (walls, doors, windows, etc.)
   ↓
4. Engineer modifications:
   a. Move a wall
   b. Change door swing direction
   c. Add a beam
   d. Modify column dimensions
   ↓
5. Engineer saves DXF (file: proj_arch_v3_engineer.dxf)
   ↓
6. Engineer uploads back to SCAFFOLD
   ↓
7. SCAFFOLD parses XDATA
   ↓
8. Compute diff (changed vs original)
   ↓
9. Apply changes to model (engineer-only changes)
   ↓
10. Validate result
   ↓
11. Generate updated documents
   ↓
12. Notify engineer + flag for re-review
```

### 6.2 XDATA Schema

Every entity in SCAFFOLD-generated DXF carries XDATA:

```
appid: "SCAFFOLD"
xdata_1000:
  - object_id: "wall-abc-def-uuid"
  - kind: "wall"
  - type_code: "W1"
  - spec_version: 3
  - run_id: "009"
  - generated: "2026-05-12T14:30:00+07:00"
  - editable: ["geometry", "material", "thickness"]
  - read_only: ["load_bearing", "structural_role"]
```

### 6.3 What Engineer Can/Cannot Modify

```
Engineer CAN modify (sync back as engineer edit):
- Object positions (move walls, beams)
- Object dimensions (resize)
- Add new objects (engineer_drawn category)
- Modify type assignments (W1 → W2)
- Add annotations and notes

Engineer CANNOT modify (system ignores):
- Object IDs (system-generated)
- XDATA (system-maintained)
- Layer assignments (auto-derived)

Engineer DELETES an object:
- System asks: "Confirm deletion? This will remove [object] from model."
- Confirms → object marked for_deletion
- Engineer re-uploads → applied
- Audit trail records who/when/why
```

### 6.4 New Engineer-Drawn Objects

If engineer adds an object without XDATA (new line, block, etc.):

```
1. SCAFFOLD detects: no XDATA on this entity
2. Treats as 'engineer_drawn' category
3. AI attempts to classify (wall? beam? annotation?)
4. If classified with confidence > 0.8: import as typed object
5. If confidence < 0.8: prompt engineer to classify
6. Audit trail records: object_id, classifier, confidence
```

### 6.5 Conflict Resolution

```
Scenario: SCAFFOLD has modified model since engineer downloaded.

Detection:
   On upload, compare engineer's spec_version vs current
   
If spec_version older:
   System message: "Your DXF is based on spec v2; current is v3."
   Engineer chooses:
     a. Merge: SCAFFOLD attempts auto-merge (3-way diff)
     b. Override: engineer's changes win
     c. Re-download: get latest, redo
     
If spec_version same:
   Apply engineer's changes directly.
```

### 6.6 Round-Trip Edge Cases

```
Edge 6.6.1: Engineer's CAD version mismatch
  Solution: SCAFFOLD generates DXF in R2010 (universal)
           Engineer can save in any version; SCAFFOLD parses any

Edge 6.6.2: Block library mismatch
  Engineer uses different door block than SCAFFOLD
  Solution: SCAFFOLD recognizes type by XDATA, not block shape
           Engineer's custom block kept as visual only; SCAFFOLD updates type

Edge 6.6.3: XDATA stripped (engineer purged)
  Solution: SCAFFOLD detects missing XDATA, asks engineer to re-import
           Or apply heuristic matching (position-based)

Edge 6.6.4: Multiple engineers editing same DXF
  Solution: Locked at upload by first engineer
           Second must wait or merge after first signs off

Edge 6.6.5: Engineer adds non-BIM annotation
  Solution: Annotations preserved separately; don't affect calculations
           Stored as text layer in DXF, not part of object model
```

---

## 7. Signoff Process & Legal Implications

### 7.1 Pre-Signoff Checks

Before allowing signoff, SCAFFOLD verifies:

```
☑ Engineer license active (queried from engineering council)
☑ License covers requested discipline
☑ License covers project jurisdiction (Bangkok PE)
☑ No conflicts of interest declared
☑ No critical validation issues unresolved
☑ All engineer-only properties have values
☑ No simultaneous edit by another engineer
```

### 7.2 Signoff Steps

```
Step 1: Engineer clicks "Sign Off" on engineer review page
        
Step 2: Modal appears:
   "Sign Off Confirmation"
   
   You are about to sign off the following disciplines:
   ☑ Architecture (38 properties)
   ☐ Electrical (12 properties)
   ☐ Sanitary
   ☐ Civil
   
   By signing off, you certify that:
   - You have reviewed all engineer-only properties
   - You have verified compliance with applicable standards
   - You take legal responsibility for the design under your PE license
   - You understand this signoff is binding for 12 months
   - You agree to be available for field clarifications
   
   Re-enter your license number: [________]
   
   ☐ I confirm the above statements
   
   [Cancel]  [Sign Off →]
   
Step 3: System validates
   - License number matches database
   - License is active
   
Step 4: System generates:
   - Signed PDF (with engineer signature image)
   - Audit entry (immutable)
   - Updated documents (with engineer stamp)
   - Model state lock
   
Step 5: Engineer redirected to confirmation page:
   "Signoff Complete"
   Project status: For Construction
   Engineer-stamped documents are now official.
   
   Next steps:
   - Notify owner (auto-sent email)
   - Notify contractor (if assigned)
   - Project enters construction phase
```

### 7.3 Signed Document Identification

After signoff, all engineer-stamped documents include:

```
┌────────────────────────────────────────────────────────────┐
│                                                              │
│   ENGINEER SIGNOFF                                           │
│                                                              │
│   I, นายสมศักดิ์ จันทร์อังคาร (PE 12345),                 │
│   licensed civil engineer in Thailand, hereby certify       │
│   that I have reviewed and approve this design for          │
│                                                              │
│       PROJECT: บ้านนายท่าน                                  │
│       SPEC VERSION: v3                                       │
│       RUN ID: 009                                            │
│       LOD LEVEL: 350                                         │
│       DISCIPLINES: Architecture · Electrical                 │
│                                                              │
│   Signed: [SIGNATURE IMAGE]                                  │
│   Date: 12 May 2026 14:30:00 +07:00                          │
│   Signoff ID: SIGNOFF-arch-2026-05-12-1430                  │
│                                                              │
│   This signoff is valid for 12 months from date.            │
│   Revisions require re-signoff.                              │
│                                                              │
└────────────────────────────────────────────────────────────┘
```

### 7.4 Revoking Signoff

Engineers can revoke signoff within **24 hours** of signing:

```
1. Engineer clicks "Revoke Signoff" on the signoff
2. Reason required: dropdown + free text
3. System confirms: "Revoking signoff will:
   - Mark documents as 'revoked'
   - Notify all stakeholders
   - Move project back to 'for_review'
   - Generate revocation audit entry
   
   Are you sure? Yes / No"
4. Confirmed → revocation logged
5. Documents updated with "REVOKED" watermark
6. Project status reset
```

After 24 hours: revocation requires admin approval (legal review).

### 7.5 Legal Status of Signed Documents

```
Signed by engineer:
✓ Legal binding for construction
✓ Can be used for permitting application
✓ Subject to engineer's PE liability
✓ Insurance coverage applies (if engineer holds PE liability insurance)

Not signed by engineer:
✗ "Preliminary" only — NOT for construction
✗ Cannot be used for permitting
✗ Liability remains with SCAFFOLD platform
✗ Owner must understand: NOT a buildable design
```

### 7.6 Validity Period

```
Signed documents valid for: 12 months from signoff
                        OR until model changes (whichever first)

After 12 months without revision:
   - Documents marked as 'expired'
   - Engineer notified of expiration
   - May require re-signoff to remain valid

After ANY revision to engineer-only property:
   - Affected discipline signoff automatically revoked
   - Engineer notified to re-review
   - Project status changes to 'for_review' for that discipline
```

---

## 8. Liability Boundaries

### 8.1 SCAFFOLD's Liability

```
SCAFFOLD platform is liable for:
✓ Bugs in calculation engine producing wrong results
✓ Failure to apply correct standards in formulas
✓ Audit trail loss or tampering
✓ Document generation errors
✓ Loss of user data
✓ Standards reference errors (out-of-date)

SCAFFOLD platform is NOT liable for:
✗ Engineer's professional judgment
✗ Site conditions not represented in model
✗ Construction defects after signoff
✗ User errors in input
✗ Contractor's failure to follow drawings
✗ Building code changes after signoff
✗ Force majeure events
```

### 8.2 Engineer's Liability

```
Engineer is liable for:
✓ Verifying SCAFFOLD's calculations are correct
✓ Confirming standards compliance
✓ Modifying engineer-only properties appropriately
✓ Signoff decisions
✓ Field clarifications during construction
✓ As-built verification (if signed off through LOD 500)

Engineer is NOT liable for:
✗ SCAFFOLD platform bugs
✗ Loss of audit trail
✗ User-error in inputs (after disclosure)
✗ Decisions made before engineer was assigned
✗ Documents from other engineers (if multi-engineer project)
```

### 8.3 Owner's Liability

```
Owner is liable for:
✓ Accurate input data
✓ Disclosed conflicts of interest
✓ Compliance with terms of service
✓ Paying engineer fees
✓ Site preparation for construction

Owner is NOT liable for:
✗ AI inferences errors
✗ Calculation errors
✗ Engineer's recommendations they didn't request
```

### 8.4 Contractor's Liability

```
Contractor is liable for:
✓ Following stamped drawings
✓ Material quality per BOQ
✓ Workmanship standards
✓ Field changes (must notify engineer)
✓ As-built documentation accuracy

Contractor is NOT liable for:
✗ Drawing errors (engineer's responsibility)
✗ Unforeseen site conditions (notify engineer)
✗ Material substitutions (require engineer approval)
```

### 8.5 Liability Disclosure to Stakeholders

Every project document includes a liability disclosure:

```
DISCLAIMER

This document represents a building information model generated 
by SCAFFOLD AI from user input. The model has been reviewed by 
[ENGINEER NAME, PE LICENSE] and approved for construction.

The reviewing engineer takes legal responsibility for the design 
under their professional engineering license. The SCAFFOLD platform 
provides the modeling and calculation infrastructure but does not 
take legal responsibility for the design suitability.

Owner: Verify all aspects with assigned engineer before construction.
Contractor: Follow stamped drawings exactly; report any conflicts.

For questions, contact:
- Project: {owner_email}
- Engineer: {engineer_email}
- SCAFFOLD support: support@scaffold.app
```

---

## 9. Communication Patterns

### 9.1 In-Project Communication

```
Available channels:
- Object-level comments (attached to specific BIM objects)
- Discipline-level comments (attached to entire discipline)
- Project-level comments (attached to project)
- Direct message between collaborators
- Threaded discussions per issue

Notifications:
- Email (default for all)
- In-app (real-time)
- Webhook (for integrations)
```

### 9.2 Comment Threading

```
Wall W1 (Master Bedroom)
   ↓ Comment 1 (Owner):
     "ใหญ่กว่านี้ได้ไหม"
   ↓ Reply (Engineer):
     "พื้นที่จำกัด ขยายได้ 30cm เท่านั้น"
   ↓ Reply (Owner):
     "OK ใช้ 30 cm"
   ↓ System: Owner approved wall change
   ↓ Engineer: Updates wall thickness
   ↓ Audit: All actions logged
```

### 9.3 Issue Lifecycle

```
Issue States:
- Open: Just created, needs attention
- Acknowledged: Recipient has seen it
- In progress: Being worked on
- Resolved: Has been addressed
- Closed: Final state (resolved + confirmed)
- Reopened: Was closed but issue returned
```

### 9.4 Escalation

```
If engineer doesn't respond within 5 business days:
   1. System sends reminder to engineer
   2. Owner notified
   3. After 7 days: escalate to engineer manager (if firm)
   4. After 14 days: project flagged for re-assignment
   
For critical issues (safety, code violations):
   1. Immediate notification to all stakeholders
   2. Project paused until resolved
   3. Engineer must respond within 24 hours
```

---

## 10. Revision Management

### 10.1 Revision Triggers

```
Revision required when:
- Owner requests change to design
- Site conditions reveal new constraints
- Code change since signoff
- Engineer identifies error
- Validation rules updated
- Force majeure / scope change

Revision NOT required when:
- Engineer adds notes/annotations (no model change)
- Owner viewing project (no edits)
- Contractor questions during construction
- Document regeneration (same model)
```

### 10.2 Revision Workflow

```
1. Revision Requested
   - Source: Owner / Engineer / Contractor
   - Type: Minor / Major / Critical
   - Reason: text description
   
2. Revision Created
   - New design_run record
   - spec_version increments
   - Previous run kept as snapshot
   
3. Affected Disciplines
   - Auto-detected based on changed objects
   - Mark affected discipline signoffs as 'pending re-review'
   
4. Engineer Re-Review
   - Same as initial review workflow
   - Compare with previous version (diff view)
   - Decide: maintain signoff / require new signoff
   
5. Signoff Update
   - If maintains: signoff carries to new version
   - If requires new: engineer re-signs explicitly
   
6. Documents Regenerated
   - All affected documents updated
   - Old versions kept in audit pack
   - Owner/contractor notified
```

### 10.3 Revision Versioning

```
Version v3 r-009 (current)
Version v3 r-008 (previous spec version)
Version v2 r-007 (different spec)
Version v2 r-006 (earlier in v2)
Version v1 r-001 (initial)

Each revision has:
- Spec version (major changes increment v)
- Run ID (every saved iteration increments r)
- Engineer signoff status (per discipline)
- Document set (snapshot at this version)
```

---

## 11. Multi-Engineer Workflows

### 11.1 When Multiple Engineers

```
Use case 1: Different disciplines
   - Architect: Architecture only
   - Electrical PE: Electrical only
   - Structural PE: Civil/Structural only
   - Sanitary PE: Sanitary only
   
   Each handles their discipline; all four sign their part.

Use case 2: Same discipline (collaborative)
   - 2 engineers reviewing same discipline
   - Primary engineer + secondary (mentor/checker)
   - Both must sign for legal validity

Use case 3: Engineering firm (multi-engineer)
   - Firm has multiple licensed PEs
   - One primary signs; others may review
   - Firm's liability + primary engineer's liability
```

### 11.2 Roles in Multi-Engineer

```
Primary Engineer:
   - Has full edit rights
   - Signs final documents
   - Takes ultimate legal responsibility
   - Coordinates with other engineers
   
Secondary Engineer:
   - Reviews specific aspects (peer review)
   - Can suggest changes but cannot modify directly
   - May co-sign (depending on firm policy)
   - Liability per firm agreement
   
Reviewing Engineer:
   - Read-only access (compliance verification)
   - Cannot modify
   - May flag issues for primary engineer
   - Liability limited to disclosed observations
```

### 11.3 Conflict Resolution

```
If multiple engineers disagree:
1. Discussion in object/discipline comments
2. Primary engineer's judgment prevails
3. If disagreement persists: escalate to manager / firm
4. If still disagreed: project paused, owner decides
```

---

## 12. Disputes & Override Procedures

### 12.1 When Disputes Occur

```
Owner disagrees with engineer's design choice:
- Engineer's professional judgment binds
- Owner can choose: accept / find another engineer
- Cannot override engineer's design without new engineer

Engineer disagrees with SCAFFOLD AI inference:
- Engineer modifies the property
- AI explanation visible (audit trail)
- Engineer's choice prevails (engineer_only_locked)

Contractor objects to specification:
- Comment on the affected document/object
- Engineer evaluates: agree / disagree
- Engineer's decision prevails
```

### 12.2 Override of Standards

```
NEVER allowed:
✗ Override safety standards
✗ Skip required calculations
✗ Use materials below grade

SOMETIMES allowed (engineer's judgment with documentation):
~ Use alternative material with same safety rating
~ Apply different standard (with rationale)
~ Custom solution for unusual situation

ALWAYS allowed:
✓ Add safety margins above minimums
✓ Apply more conservative standards
✓ Add documentation/notes
```

---

## 13. Engineer Onboarding to SCAFFOLD

### 13.1 First-Time Setup

```
1. Engineer creates account
   - Email + password
   - Role: engineer
   - Discipline: Civil / Electrical / Sanitary / Architecture

2. License verification
   - Provides PE license number
   - SCAFFOLD queries engineering council
   - Verification typically 1-2 business days
   - On approval: engineer status = verified

3. Profile completion
   - Office address
   - Specialization
   - Years of experience
   - Available disciplines
   - Project preferences (residential / commercial)

4. Onboarding session (optional)
   - Live demo of SCAFFOLD review interface
   - Tutorial on round-trip CAD workflow
   - Review of liability and signoff process

5. First project
   - Owner invites to project
   - Engineer accepts
   - Review begins
```

### 13.2 Continuing Education

```
SCAFFOLD encourages:
- Annual standard updates (วสท., TIS, ACI revisions)
- Workshop attendance
- PE renewal tracking
- Certification of additional disciplines
```

---

## 14. Engineer Tools & Support

### 14.1 In-Platform Tools

```
For engineers in SCAFFOLD:
- Engineer Review page (specialized UI)
- Engineer-only Property panel
- Round-trip CAD workflow
- Standards reference browser
- Calculation trace viewer
- Validation rule library
- Discipline-specific dashboards
```

### 14.2 External Tools

```
SCAFFOLD compatible with:
- AutoCAD (all R2010+ versions)
- BricsCAD
- ZWCAD
- DraftSight
- Revit (via IFC import, Phase 2)
- ARCHICAD (via IFC, Phase 2)

For calculations:
- ETABS (structural — Phase 2)
- STAAD.Pro (structural — Phase 2)
- DIALux (lighting — Phase 2)
- EnergyPlus (HVAC — Phase 3+)
```

### 14.3 Support Channels

```
Engineer support tiers:
- Tier 1: Self-service (FAQ, documentation)
- Tier 2: Email support (response 1-2 business days)
- Tier 3: Phone support (for licensed engineers)
- Tier 4: On-call engineering consultant (for complex projects)
- Tier 5: Custom support contract (firms, enterprises)
```

---

## 15. Compliance & Standards

### 15.1 Standards Reference Hub

```
All engineer-relevant standards in one place:
- Thai standards (วสท., TIS, Royal Decrees)
- International standards (ACI, ASCE, IEC, UPC)
- Updates and revisions tracking
- Comparison with previous editions
- Industry interpretation guides
```

### 15.2 Code Updates

```
When code/standard updates:
- Affected projects flagged
- Affected calculations identified
- Engineer notified
- Re-signoff required if material change
- 30-day notice typical
- Grandfathering applies to in-construction projects
```

### 15.3 Engineering Council Coordination

```
SCAFFOLD coordinates with:
- กท. (Engineering Council of Thailand) — for PE license verification
- วสท. (Thai Engineering Association) — for standards reference
- Department of Industrial Works — for code interpretations
- Ministry of Industry — for material/equipment standards
```

---

## 16. Edge Cases

### 16.1 Engineer Becomes Unavailable

```
During Project:
   - Engineer's license suspended → project paused, notify owner
   - Engineer's death → owner must find replacement
   - Engineer firm dissolved → coordinate with firm administrator
   
SCAFFOLD's actions:
   - Project remains accessible (read-only) to all current viewers
   - Engineer's signed documents remain valid for their validity period
   - Owner has 30 days to find replacement
   - If no replacement: project status changes to 'orphaned'
```

### 16.2 Owner Becomes Unavailable

```
During engineer review:
   - Engineer continues review work
   - Cannot proceed with revisions requiring owner input
   - If owner ghosts > 90 days: project archived
   - Engineer can still sign off existing work
```

### 16.3 Disputed Signoff

```
Engineer signs but later wants to revoke (>24h):
   - Must apply through admin review
   - Legal team review required
   - Reasons must be documented
   - Owner notified throughout
   - Decision: maintain / revoke / require re-review
```

### 16.4 Engineer Wants to Sign Without Reviewing

```
SCAFFOLD prevention:
   - Cannot sign if any engineer-only property is unset
   - Cannot sign if validation has critical issues
   - Cannot sign if pre-signoff checks fail
   
Audit trail:
   - Records time spent in review
   - Records actions taken (modifications, queries)
   - Patterns of "rapid signoff" flagged for review
```

### 16.5 Engineer Discovers AI Error

```
Workflow:
1. Engineer identifies AI calculation/inference error
2. Modifies the affected property
3. Marks reason: "Corrected AI error"
4. Audit trail records: error type, correction
5. SCAFFOLD team notified
6. Reviewed by AI team
7. Fix deployed in next AI version
8. Engineers get patch notification
9. Engineer optionally re-runs validation
```

---

## 17. Audit Trail Specification

### 17.1 What's Audited

```
Every action affecting the model:
- User actions (clicks, edits, comments)
- AI inferences and decisions
- Engineer modifications
- Document generations
- Validation runs
- Signoff events
- Revocation events
- File uploads/downloads
- Permission changes
- System events (model state transitions)
```

### 17.2 Audit Entry Format

```json
{
  "id": "audit-uuid",
  "timestamp": "2026-05-12T14:30:00+07:00",
  "actor": {
    "type": "engineer" | "owner" | "ai" | "system",
    "user_id": "user-uuid",
    "name": "นายสมศักดิ์ จันทร์อังคาร"
  },
  "action": "engineer_signoff" | "property_edit" | "document_generate" | ...,
  "discipline": "architecture" | "electrical" | "sanitary" | "civil",
  "target": {
    "type": "object" | "document" | "discipline" | "project",
    "id": "target-uuid"
  },
  "details": {
    "before": {...},
    "after": {...},
    "rationale": "Free text",
    "standard_reference": "วสท. 2001-56 §4.5.3"
  },
  "audit_tag": "SCAFFOLD-RUN:proj-2026-001:v3:r-009"
}
```

### 17.3 Audit Retention

```
Active project: All audit entries retained
Archived project: Retained for 7 years (legal requirement)
After 7 years: Summarized and archived to cold storage
Audit access:
  - Engineer (their own actions): always
  - Owner (their project): always
  - Admin (anyone): with audit log
  - Court / Legal authority: subpoenaed
```

### 17.4 Audit Tampering Prevention

```
Audit entries are append-only:
- Immutable after creation
- Cryptographic signature per entry
- Hash chain across entries (Merkle tree)
- Periodic anchoring to immutable storage
- Tamper attempts logged and alarmed
```

---

## 18. Versioning

```
v1.0 (2026-05) Initial release
   - Three-stage handoff lifecycle
   - Round-trip CAD protocol
   - Signoff process and legal implications
   - Liability boundaries (all stakeholders)
   - Communication and revision workflows
   - Multi-engineer support
   - Compliance with Thai professional engineering practice

Pending v1.1:
   - International engineer support (PE in other jurisdictions)
   - Subcontractor specialist support (e.g., MEP firms)
   - Engineering firm dashboards
   - Insurance integration for liability
```

---

End of `SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md`. Read in conjunction with:
- `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` — what documents the engineer reviews
- `SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md` — what created the design the engineer is reviewing
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — backend architecture
- `SCAFFOLD_FRONTEND_HANDOFF.md` — engineer review UI

This document encodes Thai professional engineering practice. For legal jurisdiction outside Thailand, consult local engineering council standards.
