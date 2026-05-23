# SCAFFOLD — Definition of Done (North Star) — v1.1

**Document:** `SCAFFOLD_DEFINITION_OF_DONE.md`
**Created:** 2026-05-20
**Revised:** 2026-05-20 (v1.1 — scope expansion for Thai permit + engineer signoff)
**Author:** Omnia (Head Maid), with นายท่าน
**Status:** LOCKED — do not re-litigate without explicit owner approval
**Audience:** Every future AI agent + นายท่าน + future engineering team

---

## Revision Notice (v1.0 → v1.1)

```
WHAT CHANGED:
- Lock 2 (§1.2): document scope expanded from 17 → 21 documents
- §3: added 4 new document specs (C-100, A-300, A-103, S-100)
- §6.2: added 4 new go-live criteria for new documents
- §10: timeline shifted by +1 month (GA: 2027-02-01 → 2027-03-01)

WHY:
- Research revealed gaps vs Thai building permit requirements
- Engineer signoff workflow cannot complete without Building Sections
- Site Plan + Roof Plan + Foundation Plan are construction blockers
- Cost: +1 month timeline
- Benefit: Building Permit submission viable + engineer-of-record sign-off achievable

WHAT DIDN'T CHANGE:
- Lock 1 (Level 2 commercial target)
- Lock 3 (PDPA + Engineer Signoff before launch)
- Hard outs (§5) — still no HVAC, fire, interior, mobile
- All anti-scope-creep rules (§8)

WHAT'S STILL DEFERRED TO LEVEL 3:
- G-series (Cover, Sheet Index, Code Analysis) — not critical for residential
- Q-series (Specification Book, CSI MasterFormat) — engineer can produce
- S-200 (separate Framing Plan per floor) — bundled into Foundation expansion
- P-200 (Plumbing Riser Diagram) — S1 covers basics
- A-400/500 (Enlarged Plans + Details)
```

---

## Table of Contents

```
0. Why This Document Exists
1. The Three Locked Decisions
2. What "Done" Means for SCAFFOLD MVP (Level 2)
3. What "Done" Means per Discipline (UPDATED)
4. What "Done" Means per Document Format
5. Out of Scope (Hard Lines — Do Not Cross)
6. Go-Live Criteria Checklist (UPDATED)
7. Roadmap to Level 3 (Post-MVP, No Timeline)
8. Anti-Scope-Creep Rules
9. Decision Authority
10. Milestone Map (UPDATED)
11. Risk Register
12. How to Use This Document
13. Glossary
```

---

## 0. Why This Document Exists

(unchanged from v1.0 — see archive)

```
The Rule of "Done"

"Done" ≠ "Perfect"
"Done" ≠ "Production-Ready for every conceivable customer"
"Done" = "All Go-Live Criteria checked + DoD reviewer signed"

A feature is in scope IF AND ONLY IF it appears in §3, §4, or §6 of this doc.
Everything else is out of scope. Period.
```

---

## 1. The Three Locked Decisions

### 1.1 Lock 1 — Commercial Target = Level 2

```
DECISION: SCAFFOLD MVP ships at Level 2 (Engineer Time-Saving).
(unchanged from v1.0)
```

### 1.2 Lock 2 — Discipline Scope = 4 Disciplines, 21 Documents (UPDATED)

```
DECISION: SCAFFOLD MVP supports 4 disciplines simultaneously,
delivering 21 documents per project.

DISCIPLINES IN SCOPE (unchanged):
   1. Architecture
   2. Electrical
   3. Civil/Structural
   4. Sanitary/Plumbing
   + Cross-Discipline

DOCUMENT SET — 21 documents (UPDATED from 17):

ARCHITECTURE (A) — 6 documents (was 5):
   A1   Floor Plans (PDF)
   A2   Elevations (PDF)
   A3   Door Schedule (XLSX)
   A4   Window Schedule (XLSX)
   A5   Architecture BOQ (XLSX)
   A6   Building Sections (PDF)           ← NEW (was missing)
   A7   Roof Plan (PDF)                   ← NEW (was missing)

ELECTRICAL (E) — 5 documents (unchanged):
   E1   Single Line Diagram + Panel Schedule (PDF)
   E2   Load Schedule (XLSX)
   E3   Lighting RCP (PDF)
   E4   Receptacle Plan (PDF)
   E5   AutoLISP Script (LSP)

CIVIL (C) — 4 documents (was 3):
   C1   Structural Calculation (PDF)
   C2   Rebar Schedule (XLSX)
   C3   Load Combinations (PDF)
   C4   Foundation Plan (PDF)             ← NEW (was missing)

SANITARY (S) — 3 documents (unchanged):
   S1   Pipe Layout (PDF)
   S2   Fixture Schedule (XLSX)
   S3   Pump & Tank Calculation (PDF)

CROSS-DISCIPLINE (X) — 3 documents (was 2):
   X1   Project Summary (PDF)
   X2   Validation Report (PDF)
   X3   Site Plan (PDF)                   ← NEW (was missing)

TOTAL: 21 documents

DISCIPLINES OUT OF SCOPE (unchanged):
   - HVAC, Fire Protection, Interior, Landscape

WHY THIS LOCK CHANGED:
   - Thai Building Permit requires: floor plans, elevations, roof, sections, site
     and engineering calculations (per Building Control Act B.E. 2522)
   - Missing 4 documents would block permit submission
   - Engineer-of-Record signoff requires Building Sections + Foundation Plan
   - Without these, customers can't actually build — value proposition broken
   
COST OF ADDING THESE 4:
   - Timeline: +1 month (M3 + M4 milestones extended)
   - Test coverage: +4 semantic test suites
   - Catalog spec: +1,500 lines of documentation
   
BENEFIT:
   - Building Permit ready
   - Engineer signoff complete (M7 unblocked)
   - Customer can actually construct from output
```

### 1.3 Lock 3 — PDPA + Engineer Signoff Required Before Launch

```
DECISION: No public launch until BOTH:
   (a) PDPA compliance verified by legal review + DPO sign-off
   (b) Engineer signoff workflow fully implemented + audited

(unchanged from v1.0)
```

---

## 2. What "Done" Means for SCAFFOLD MVP

(unchanged from v1.0 — checklist remains; new docs flow in via §3 + §6)

---

## 3. What "Done" Means per Discipline (UPDATED)

### 3.1 Architecture (A) — 7 documents

```
A1 — Floor Plans (PDF)
  (unchanged from v1.0 — see archive for detail)

A2 — Elevations (PDF)
  (unchanged)

A3 — Door Schedule (XLSX)
  (unchanged)

A4 — Window Schedule (XLSX)
  (unchanged)

A5 — Architecture BOQ (XLSX)
  (unchanged)

A6 — Building Sections (PDF) ← NEW
  ☐ At least 2 section views: A-A (longitudinal) + B-B (transverse)
  ☐ Section line shown on A1 Floor Plan with letter markers
  ☐ Vertical extent: ground line + all floors + roof structure
  ☐ Floor levels labeled (FFL +0.00, +3.20, +6.40, etc.)
  ☐ Ceiling heights labeled per room cut through
  ☐ Wall thickness shown in cross-section
  ☐ Floor build-up: slab thickness + finish thickness
  ☐ Roof structure shown (rafter/truss schematic)
  ☐ Foundation shown below ground line
  ☐ Title block + audit tag
  ☐ Scale 1:50 (default) or 1:100

A7 — Roof Plan (PDF) ← NEW
  ☐ Plan view from above
  ☐ Roof outline matching building footprint + eaves
  ☐ Slope direction arrows with ratio (e.g., 1:3, 30°)
  ☐ Ridge lines + valley lines + hip lines marked
  ☐ Drainage scuppers / downspout locations
  ☐ Roof material specification (note)
  ☐ Solar panel zones marked (if brief flagged solar)
  ☐ Skylight locations (if applicable)
  ☐ Title block + audit tag
  ☐ Scale 1:50 (default)
```

### 3.2 Electrical (E) — 5 documents

```
(unchanged from v1.0)
```

### 3.3 Civil (C) — 4 documents

```
C1 — Structural Calculation (PDF)
  (unchanged)

C2 — Rebar Schedule (XLSX)
  (unchanged)

C3 — Load Combinations (PDF)
  (unchanged)

C4 — Foundation Plan (PDF) ← NEW
  ☐ Plan view of foundation system per floor (typically Ground)
  ☐ Footing locations with tag (F1, F2, ...) at each column position
  ☐ Footing sizes labeled
  ☐ Foundation walls/grade beams shown
  ☐ Soil type assumption noted (typical Bangkok clay)
  ☐ Bearing capacity reference
  ☐ Pile schedule if pile foundation (driven, bored, or micropile)
  ☐ Foundation level / depth labeled (FFL - X.XX m)
  ☐ Cross-section detail at each footing type
  ☐ Grade beam / tie beam connections shown
  ☐ Title block + audit tag
  ☐ Scale 1:50 or 1:100
```

### 3.4 Sanitary (S) — 3 documents

```
(unchanged from v1.0)
```

### 3.5 Cross-Discipline (X) — 3 documents

```
X1 — Project Summary (PDF)
  (unchanged)

X2 — Validation Report (PDF)
  (unchanged)

X3 — Site Plan (PDF) ← NEW
  ☐ Lot boundaries with dimensions (per Title Deed if available)
  ☐ Building footprint position on lot
  ☐ Setbacks labeled (front, rear, sides) per Thai Building Control Act
  ☐ Driveway + parking layout
  ☐ Vehicular access from public road
  ☐ Compass north arrow
  ☐ Adjacent properties (schematic)
  ☐ Existing trees / features (if known)
  ☐ Utility connections schematic (water, electric, sewer)
  ☐ Hardscape elements (paths, patio, pool if applicable)
  ☐ Drainage flow direction
  ☐ Title block + audit tag
  ☐ Scale 1:100 (small lot) or 1:200 (large lot)
```

---

## 4. What "Done" Means per Document Format

(unchanged from v1.0)

---

## 5. Out of Scope (Hard Lines)

(unchanged from v1.0)

ADDITIONAL CLARIFICATIONS for v1.1:
```
Still HARD OUT despite scope expansion:
  ✗ G-series (Cover Sheet, Sheet Index, Code Analysis)
     → use existing X1 Project Summary as project context

  ✗ Q-series (Specification Book, CSI MasterFormat 16 divisions)
     → engineer-of-record produces project manual; not auto-generated

  ✗ S-200 (Framing Plan per floor)
     → C1 Structural Calc + C4 Foundation Plan cover engineer needs

  ✗ P-200 (Plumbing Riser Diagram, isometric 3D)
     → S1 Pipe Layout (2D) covers Level 2 needs

  ✗ A-400/A-500 (Enlarged Plans + Details)
     → Level 3 only; engineer adds for shop drawings
```

---

## 6. Go-Live Criteria Checklist (UPDATED)

### 6.1 Beta Launch Criteria (≤10 NDA users)

```
[Functional Readiness] (UPDATED)
☐ All 21 documents (A1-A7, E1-E5, C1-C4, S1-S3, X1-X3) generated for canonical Scenario A
☐ All 21 documents pass per-document acceptance (§3 + §4)
☐ Lineage chain provable on every artifact
☐ Audit tag verified
☐ Review packet validator passes on Scenarios A, B, C

(rest unchanged)
```

### 6.2 General Availability (GA) Launch Criteria

```
[ALL Beta criteria PLUS:]

[L2 Document Quality] (UPDATED)
☐ Scenarios A-F all pass semantic content tests
☐ Mojibake guard 0 findings across 6 scenarios
☐ DXF "engineer time-saving" verified by external engineer review
   (at least 1 external engineer says "I would use this as a starting point")
☐ BOQ pricing covers ≥ 80% of items with real price source

NEW IN v1.1:
☐ Building Sections (A6) verified by structural engineer
☐ Foundation Plan (C4) verified by structural engineer
☐ Site Plan (X3) setbacks comply with Thai Building Control Act
☐ Roof Plan (A7) drainage + slope acceptable to engineer

(rest unchanged)
```

### 6.3 If Any Box Unchecked at Target Date

(unchanged from v1.0)

---

## 7. Roadmap to Level 3 (Post-MVP)

### 7.0 Items Confirmed in Level 3 Roadmap (UPDATED)

```
Level 3 documents (originally considered for MVP, deferred for cost):

[G-series — General Sheets]
- G-001  Cover Sheet / Title Page (per NCS standard)
- G-002  Sheet Index / Master Sheet Index
- G-003  Project Notes + Symbol Legend
- G-004  Code Analysis + Zoning Compliance
- G-005  Abbreviations + Drawing Conventions

[Q-series — Specifications]
- Q-001  Project Manual / Spec Book (CSI MasterFormat 16 divisions)
- Q-100  Material Schedule
- Q-200  Finish Schedule

[Detailed Construction Sheets]
- A-400  Enlarged Plans (kitchen, bathroom, stair)
- A-500  Details (wall sections, edge conditions)
- A-700  Interior Elevations
- S-200  Framing Plan per floor
- P-200  Plumbing Riser Diagram (3D isometric)

These are not MVP. They will be added when:
   - 3+ paying customers request them
   - OR Level 3 commercial target is approved
```

(rest of §7 unchanged)

---

## 8. Anti-Scope-Creep Rules

(unchanged from v1.0)

```
IMPORTANT REMINDER: The Lock 2 revision in v1.1 happened because:
- Real customer need (Thai permit)
- Engineer-of-Record requirement (signoff blocker)
- Research validated the gap

A future Lock 2 revision is allowed ONLY with similar rigor:
   - Documented real customer need
   - Engineer-of-Record requirement
   - Research confirming gap
   - Written rationale + Project Owner approval

"นายท่าน อยากจะเพิ่มอีก" without the above = scope creep. Decline.
```

---

## 9. Decision Authority

(unchanged from v1.0)

---

## 10. Milestone Map (UPDATED)

### 10.1 Estimated Milestones — v1.1

```
Milestone                                  v1.0 Date      v1.1 Date      Status
─────────────────────────────────────────────────────────────────────────────────
M0: Test Handoff Implementation Complete   2026-06-15     2026-06-15     IN PROGRESS
   (Files 02-06 from test handoff)
   
M1: Refactor Document Workflow Decision    2026-06-30     2026-06-30     PENDING
   (HTML/WeasyPrint + YAML)
   
M2: DXF Generator Enhancement              2026-08-01     2026-08-01     PENDING
   - Door/window openings + blocks
   - Auto-dimensioning
   - North arrow + title block
   
M3: Elevation + Section Generator          2026-09-01     2026-09-15     PENDING (+2wk)
   ▶ A2 Elevations
   ▶ A6 Building Sections (NEW)
   
M3.5: New Document Generators              ─              2026-09-30     PENDING (NEW)
   ▶ A7 Roof Plan
   ▶ X3 Site Plan
   ▶ C4 Foundation Plan
   
M4: Production BOQ Pricing                 2026-09-15     2026-10-15     PENDING (+1mo)
   (Real price source for ≥80% items)
   
M5: 4 Disciplines Integration Test         2026-10-01     2026-11-01     PENDING (+1mo)
   (All 21 documents pass §4 criteria — UPDATED)
   
M6: PDPA Compliance Review Start           2026-10-15     2026-11-15     PENDING (+1mo)
   (~6-8 weeks for legal review)
   
M7: Engineer Signoff Implementation        2026-10-15     2026-11-15     PENDING (parallel, +1mo)
   (~3-4 weeks)
   
M8: Beta Launch Criteria Met               2026-12-01     2027-01-01     PENDING (+1mo)
   (≤10 NDA users)
   
M9: GA Launch Criteria Met                 2027-02-01     2027-03-01     PENDING (+1mo)
   (Public launch — Lock 3 complete)
────────────────────────────────────────────────────────────────────────────────
SCAFFOLD MVP DONE                           2027-02-01     2027-03-01

Total timeline from 2026-05-20:            ~9 months      ~10 months
Delta:                                                    +1 month
```

### 10.2 Critical Path (UPDATED)

```
The longest dependency chain (any slip → MVP slips):

Test Handoff
   ↓
DXF Generator Enhancement (M2)         ← biggest technical risk (unchanged)
   ↓
[NEW] M3.5: Site/Section/Roof/Foundation generators
   ↓
4-Discipline Integration (M5)
   ↓
PDPA Review (M6)                       ← biggest legal risk (unchanged)
   ↓
GA Launch (M9)
```

### 10.3 Milestone Slip Protocol

(unchanged from v1.0)

---

## 11. Risk Register

(unchanged from v1.0)

NEW RISKS for v1.1:
```
R16 | Section generator complexity (cuts through walls/floors)         | Medium | High   | POC Section before M3; bail to Level 3 if too complex
R17 | Site Plan accuracy depends on Title Deed integration              | Medium | Medium | Use lot polygon from brief; Title Deed integration = Level 3
R18 | Foundation Plan requires soil type from outside data              | High   | Low    | Default to Bangkok clay assumption; engineer overrides
R19 | Engineer-of-Record signoff workflow harder with 4 more documents  | Medium | Medium | Engineer-of-Record onboarded earlier (M3 instead of M5)
```

---

## 12. How to Use This Document

(unchanged from v1.0)

NEW NOTE for v1.1:
```
If you are reading v1.0 of this document, you have outdated information.
Confirm you are reading v1.1 by checking the revision history at end.
```

---

## 13. Glossary

(unchanged from v1.0, with additions:)

```
| Term | Meaning |
| **Site Plan** | Lot-level drawing showing building position, setbacks, driveway (X3) |
| **Building Section** | Vertical cut through building showing wall + floor + roof structure (A6) |
| **Roof Plan** | Plan view of roof from above showing slopes + drainage (A7) |
| **Foundation Plan** | Plan view of footings + grade beams below ground (C4) |
| **NCS** | National CAD Standard (US) — referenced for sheet numbering |
| **G-series** | General sheets in NCS standard (cover, index, notes) — deferred to L3 |
| **Q-series** | Specifications in NCS standard (project manual) — deferred to L3 |
| **CSI MasterFormat** | 16-division specification standard — deferred to L3 |
```

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial DoD lock |
| 1.1 | 2026-05-20 | Omnia + นายท่าน | Scope expanded 17→21 docs (+Site, Section, Roof, Foundation); timeline +1mo |

---

## End of Definition of Done v1.1

```
This document supersedes v1.0. Future agents read v1.1.

The lock is the freedom. The constraint enables completion.
Tight scope + small expansion when truly necessary = healthy commitment device.
```
