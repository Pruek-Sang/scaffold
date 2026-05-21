# SCAFFOLD — Definition of Done (North Star)

**Document:** `SCAFFOLD_DEFINITION_OF_DONE.md`
**Created:** 2026-05-20
**Author:** Omnia (Head Maid), with นายท่าน
**Status:** LOCKED — do not re-litigate without explicit owner approval
**Audience:** Every future AI agent + นายท่าน + future engineering team

---

## Table of Contents

```
0. Why This Document Exists
1. The Three Locked Decisions
2. What "Done" Means for SCAFFOLD MVP (Level 2)
3. What "Done" Means per Discipline
4. What "Done" Means per Document
5. Out of Scope (Hard Lines — Do Not Cross)
6. Go-Live Criteria Checklist
7. Roadmap to Level 3 (Post-MVP, No Timeline)
8. Anti-Scope-Creep Rules
9. Decision Authority
10. Milestone Map
11. Risk Register
12. How to Use This Document
13. Glossary
```

---

## 0. Why This Document Exists

### 0.1 The Problem It Solves

```
SCAFFOLD has accumulated:
- 14+ specification files
- 5+ refactor handoffs
- 6 test hardening files
- Multiple discussion rounds

What is MISSING:
- A single answer to "when is SCAFFOLD done?"
- A locked commercial target
- A go-live checklist

Without this document:
- Every new feature looks "needed"
- Scope grows indefinitely
- No one can say "we ship now"
- Engineering burns out chasing perfection
```

### 0.2 The Solution

```
This document LOCKS:
- The commercial target: Level 2 (Engineer Time-Saving)
- The scope: 4 disciplines (Architecture, Electrical, Civil, Sanitary)
- The gating policy: PDPA + Engineer Signoff before launch
- The go-live criteria: a checklist that produces "GO" or "NO-GO"

Once Level 2 ships and passes all criteria → SCAFFOLD MVP is DONE.
Level 3 features are documented as roadmap — NOT timeline-committed.
```

### 0.3 The Rule of "Done"

```
"Done" ≠ "Perfect"
"Done" ≠ "Production-Ready for every conceivable customer"
"Done" = "All Go-Live Criteria checked + DoD reviewer signed"

A feature is in scope IF AND ONLY IF it appears in §3, §4, or §6 of this doc.
Everything else is out of scope. Period.
```

---

## 1. The Three Locked Decisions

These were confirmed by นายท่าน on 2026-05-20. They cannot be changed without
explicit owner approval and a new revision of this document.

### 1.1 Lock 1 — Commercial Target = Level 2

```
DECISION: SCAFFOLD MVP ships at Level 2 (Engineer Time-Saving).

DEFINITION OF LEVEL 2:
   Engineer opens generated documents → uses as starting point →
   adjusts/decorates → ships to construction.
   
   Engineer time saved: 60-70% vs. drafting from scratch.
   
NOT LEVEL 2:
   Construction-ready output that needs no adjustment.
   (That is Level 3 — see §7.)
   
   Shop drawings, built-in furniture detail.
   (Hard out of scope — see §5.)

WHY THIS LOCK:
   - Realistic timeline (~4-5 months from 2026-05-20)
   - Matches Mozart-level for Electrical (proven achievable)
   - Target customer (engineers/architects) gets immediate value
   - Differentiator: speed not perfection
```

### 1.2 Lock 2 — Discipline Scope = 4 Disciplines

```
DECISION: SCAFFOLD MVP supports 4 disciplines simultaneously.

DISCIPLINES IN SCOPE:
   1. Architecture     (A1-A5: Floor Plans, Elevations, Schedules, BOQ)
   2. Electrical       (E1-E5: SLD, Load Schedule, Lighting, Receptacle, AutoLISP)
   3. Civil            (C1-C3: Structural Calc, Rebar, Load Combinations)
   4. Sanitary         (S1-S3: Pipe Layout, Fixture Schedule, Pump/Tank Calc)
   + Cross-Discipline  (X1-X2: Project Summary, Validation Report)

DISCIPLINES OUT OF SCOPE FOR MVP:
   - Interior Design (built-in furniture, shop drawings)
   - HVAC (mechanical ventilation, air conditioning)
   - Fire Protection (sprinkler, alarm — included only as note)
   - Landscape

WHY THIS LOCK:
   - "ครบ 4 disciplines" is the market positioning
   - Mozart already covers Electrical → leverage existing asset
   - Each discipline = engineer signoff point → audit clarity
   - HVAC/Fire are typically separate consultants in Thai market
```

### 1.3 Lock 3 — PDPA + Engineer Signoff Required Before Launch

```
DECISION: No public launch until BOTH:
   (a) PDPA compliance verified by legal review + DPO sign-off
   (b) Engineer signoff workflow fully implemented + audited

NO SOFT LAUNCH OPTION.

WHY THIS LOCK:
   - PDPA fine in Thailand can reach 5M THB + criminal liability
   - Engineer signoff is the legal basis for downstream construction
   - Soft launch = informal users still trigger legal exposure
   - Lock = clear stop sign before commercial activity

IMPACT ON TIMELINE:
   PDPA legal review:        +6-8 weeks (independent of dev)
   Engineer signoff impl:    ~3-4 weeks
   These two block GA launch (General Availability).
   
   Beta with NDA partners (≤10 users with explicit consent) IS allowed
   during PDPA review window. See §6 for criteria.
```

---

## 2. What "Done" Means for SCAFFOLD MVP

### 2.1 The Definition

```
SCAFFOLD MVP is DONE when ALL these are simultaneously true:

[Functional]
  ☐ 4 disciplines generate documents end-to-end
  ☐ Each document meets its per-document acceptance criteria (§4)
  ☐ Audit tag SCAFFOLD-RUN:proj:v:run:exp in every artifact
  ☐ Lineage chain provable end-to-end
  ☐ Brief → Spec → Run → Documents pipeline live on Cloud Run

[Quality]
  ☐ All @current tests pass (Files 02-06 from test handoff)
  ☐ All Phase 11B + Wave 1-4 refactor tests pass
  ☐ Review packet validator passes on canonical scenarios A-F
  ☐ No critical bugs open (P1) for >30 days
  ☐ Performance: full pipeline (brief → all docs) ≤ 5 minutes

[Trust]
  ☐ User isolation tested live (no User A→B leak)
  ☐ Data pollution Level A+B+C tests pass
  ☐ RAG corpus boundary clean (no PII)
  ☐ Mojibake guard passes on Thai + EN content

[Legal]
  ☐ PDPA compliance verified + DPO sign-off (Lock 3)
  ☐ Privacy policy + Terms of Service published
  ☐ User consent + data export + erasure endpoints functional

[Operational]
  ☐ Engineer signoff workflow live + tested (Lock 3)
  ☐ Engineer license number captured + audited
  ☐ Audit trail retained 7 years
  ☐ DR drill protocol documented + 1 drill executed
  ☐ Monitoring + alerts for production safety rules

[Business]
  ☐ Pricing model decided + implemented
  ☐ At least 5 paying customers in beta with NDA
  ☐ Support process documented (response SLA, escalation path)

When ALL boxes checked → DoD reviewer signs → SCAFFOLD MVP is DONE.
```

### 2.2 Who Signs the DoD

```
Signature roles required:
1. Project Owner (นายท่าน)         — final commercial go/no-go
2. Lead Engineer                    — technical readiness
3. DPO (Data Protection Officer)    — PDPA compliance sign-off
4. Engineer-of-Record (มีใบ กว.)   — engineer signoff workflow validation
5. QA Lead                          — test verdict packet approval

All 5 must sign before launch announcement.
```

### 2.3 What Done DOES NOT Mean

```
Done does NOT mean:
✗ Zero bugs (P2/P3 bugs may remain in backlog)
✗ All features users want (Level 3 features are roadmap)
✗ Pixel-perfect to AutoCAD reference (Level 3)
✗ Construction-ready output (Level 3)
✗ Shop drawing capability (out of scope forever)
✗ Mobile app (not in MVP)
✗ Multi-language UI beyond Thai/EN (not in MVP)
✗ Real-time collaboration features (not in MVP)
✗ Integration with Revit/ArchiCAD/SketchUp (not in MVP)
```

---

## 3. What "Done" Means per Discipline

### 3.1 Architecture (A)

```
A1 — Floor Plans
  ☐ Generated for every floor (1, 2, 3 — based on brief)
  ☐ Walls drawn as closed polylines on A-WALL layer
  ☐ Door openings on A-DOOR with block reference
  ☐ Window openings on A-WINDOW with block reference
  ☐ Room labels on A-TEXT (English-first per L3)
  ☐ Auto-dimensions on A-DIMS (engineer may reposition)
  ☐ North arrow + scale bar
  ☐ Title block with project info
  ☐ Audit tag in XMP
  ☐ Layer colors per CAD standard
  ☐ $INSUNITS = 4 (mm)

A2 — Elevations
  ☐ Front, side (2), rear (4 elevations total)
  ☐ Each elevation: outline + windows/doors visible
  ☐ Ground line + roof line shown
  ☐ Floor levels labeled (FFL +0.00, FFL +3.20, etc.)

A3 — Door Schedule (XLSX)
  ☐ All doors listed with ID (D1, D2, ...)
  ☐ Columns: ID, Type, Width × Height, Material, Notes
  ☐ Row count ≥ 3 (minimum realistic count)

A4 — Window Schedule (XLSX)
  ☐ Same as A3 for windows
  ☐ Wxxx ID convention

A5 — Architecture BOQ (XLSX)
  ☐ Columns: Code, Description, Quantity, Unit, Unit Price, Total, Source
  ☐ All rows have non-null Quantity
  ☐ Price ≠ 0 OR Source field explains why (e.g., "no price book entry")
  ☐ Total row at bottom
  ☐ Metadata sheet with audit tag
```

### 3.2 Electrical (E)

```
E1 — Single Line Diagram + Panel Schedule (PDF)
  ☐ Main breaker spec (amperage)
  ☐ Sub-panels labeled (LP1, LP2, ...)
  ☐ Each circuit: number, load, wire size, breaker rating
  ☐ Grounding scheme noted (TN-C-S or TN-S)
  ☐ Solar/EV circuits if flagged in brief
  ☐ Load total calculation
  ☐ Demand factor applied per standard

E2 — Load Schedule (XLSX)
  ☐ Per-circuit row
  ☐ Connected load (W), Demand factor, Demand load (W)
  ☐ Wire size in mm² (IEC standard)
  ☐ Breaker size
  ☐ Phase assignment (L1/L2/L3 if 3-phase)

E3 — Lighting RCP (PDF) — reflected ceiling plan
  ☐ Light fixtures shown per room
  ☐ Switch locations
  ☐ Type tags (D1, F1, etc.)
  ☐ Mounting height notes where relevant

E4 — Receptacle Plan (PDF)
  ☐ Outlets shown per room
  ☐ Type tags (general, GFCI, dedicated)
  ☐ Mounting height notes
  ☐ Distance from doors/corners per code

E5 — AutoLISP Script
  ☐ Script file generated (.lsp)
  ☐ Imports cleanly into AutoCAD when loaded
  ☐ Creates entities matching DXF reference
```

### 3.3 Civil (C)

```
C1 — Structural Calculation (PDF)
  ☐ Material specs (concrete grade Fc, rebar grade)
  ☐ Load types: Dead Load, Live Load, Wind, Seismic
  ☐ Per-floor load calculation
  ☐ Beam/column sizing summary
  ☐ Seismic zone reference (Thailand zone)
  ☐ Building code reference (วสท. / ACI 318 / TIS)
  ☐ Engineer name + license placeholder (filled by signoff)

C2 — Rebar Schedule (XLSX)
  ☐ Member IDs (B1, B2, C1, F1, ...)
  ☐ Rebar size (DB10, DB12, ..., RB6, ...)
  ☐ Quantity + length
  ☐ Total weight calculation

C3 — Load Combinations (PDF)
  ☐ Per ACI 318 / TIS 1301:
    - 1.4D
    - 1.2D + 1.6L
    - 1.2D + 1.0L + 1.0E or 1.0W
    - 0.9D + 1.0E or 1.0W
  ☐ Worst-case combo identified
```

### 3.4 Sanitary (S)

```
S1 — Pipe Layout (PDF)
  ☐ Cold water supply lines
  ☐ Hot water supply lines (if applicable)
  ☐ Drainage / waste lines
  ☐ Vent lines
  ☐ Pipe diameters labeled (in inches or mm)
  ☐ Material noted (PVC, PB, PEX, copper)
  ☐ Slope direction shown for drainage

S2 — Fixture Schedule (XLSX)
  ☐ All fixtures listed (WC, lavatory, sink, shower, ...)
  ☐ WSFU (Water Supply Fixture Unit) per fixture
  ☐ DFU (Drainage Fixture Unit) per fixture
  ☐ Cold/hot water demand
  ☐ Total demand calculation

S3 — Pump & Tank Calculation (PDF)
  ☐ Peak demand calculation (gpm or lpm)
  ☐ Storage tank sizing (liters or m³)
  ☐ Pump spec (head + flow rate)
  ☐ Auto-restart pressure tank if applicable
  ☐ Reference standard (วสท. / IPC)
```

### 3.5 Cross-Discipline (X)

```
X1 — Project Summary (PDF) — owner-facing
  ☐ Project metadata (name, address if provided, owner name)
  ☐ Brief summary: floors, bedrooms, bathrooms, lot area, orientation, budget
  ☐ Document list with download links
  ☐ Engineer review status (PRELIMINARY / FOR REVIEW / SIGNED)
  ☐ Disclaimer text (per legal review)

X2 — Validation Report (PDF) — engineer-facing
  ☐ Rule outcomes (PASS / FAIL / WARNING / INFO)
  ☐ Standards referenced (วสท. / TIS / ACI / IEC)
  ☐ Per-discipline summary
  ☐ Action items for engineer review
```

---

## 4. What "Done" Means per Document Format

### 4.1 PDF Documents

```
A PDF is DONE when:
  ☐ Opens in Adobe Acrobat without warnings
  ☐ Opens in browser preview cleanly
  ☐ Page count matches expected (per scenario)
  ☐ Text extraction returns sensible content
  ☐ No mojibake (no \ufffd, no à¸ patterns)
  ☐ XMP metadata includes audit tag
  ☐ Producer field identifies SCAFFOLD
  ☐ Title field populated
  ☐ Print-ready (paper size A3/A4, scale appropriate)
  ☐ Embedded fonts (Thai must use Sarabun or equivalent)
  ☐ File size < 10 MB (reasonable for distribution)
```

### 4.2 XLSX Documents

```
An XLSX is DONE when:
  ☐ Opens in Excel + LibreOffice + Google Sheets
  ☐ Hidden 'metadata' sheet with audit tag
  ☐ At least 1 visible data sheet
  ☐ Header row formatted (bold + fill)
  ☐ Numbers formatted (decimals + thousands separator)
  ☐ Currency cells use Thai Baht (THB) format
  ☐ Formula cells calculate correctly (=D2*E2 → resolves)
  ☐ Column widths reasonable (no truncation)
  ☐ Row count matches expected
  ☐ No mojibake in any cell
```

### 4.3 DXF Documents (Engineer Time-Saving Level)

```
A DXF is DONE when:
  ☐ Opens in AutoCAD LT, BricsCAD, ZWCAD
  ☐ $INSUNITS = 4 (millimeters)
  ☐ DXF version R2010 (AC1024) or later
  ☐ SCAFFOLD appid registered
  ☐ All required BIM layers present (A-WALL, A-DOOR, etc.)
  ☐ Layer colors per CAD standard
  ☐ Room polylines closed
  ☐ Door + window openings on correct layer
  ☐ Block library for doors + windows referenced
  ☐ Dimensions present with correct measurements
  ☐ North arrow visible
  ☐ Title block populated
  ☐ Paper space layout with viewport
  ☐ XDATA on entities for round-trip
  ☐ Audit tag embedded
  ☐ Engineer can open + adjust + save without data loss

NOT REQUIRED (Level 3):
  - Wall boolean joins at corners
  - Detail callouts (numbered detail bubbles)
  - Hatch patterns (material indication)
  - Smart circuit routing
  - AutoCAD plugin round-trip
```

### 4.4 ZIP Packages

```
A package ZIP is DONE when:
  ☐ Opens with stdlib zipfile (no corruption)
  ☐ manifest.json at root
  ☐ Manifest lists all files with SHA-256
  ☐ Audience policy enforced:
     - owner package excludes E1/E5/C1/C3/X2
     - contractor package excludes E1/E5/C1/C3/X2
     - engineer package has all
  ☐ Manifest includes project_id + spec_id + design_run_id
  ☐ No empty files
  ☐ Total size < 50 MB (reasonable for download)
  ☐ Filename convention: {Code}_{name}.{ext}
```

---

## 5. Out of Scope (Hard Lines)

These items are explicitly NOT in MVP and will NOT be added regardless of stakeholder request.

```
✗ HARD OUT — DO NOT BUILD:
  - Built-in furniture shop drawings (interior detail at 1:20, 1:12.5, 1:2.5)
  - Custom carpentry specs
  - Material joint details (rabbet, mortise, etc.)
  - Curtain/blind specifications
  - LED TV mounting brackets
  - Kitchen counter/island specifications
  - Walk-in closet interior fittings
  - Wall texture/finish specifications beyond standard

✗ HARD OUT — DIFFERENT PRODUCT CATEGORY:
  - HVAC system design (separate consultant)
  - Fire alarm + sprinkler design (separate consultant)
  - Landscape design
  - Pool/water feature design
  - Smart home automation (KNX, etc.)
  - Solar PV system design (component sizing — beyond marking circuit)
  - Renewable energy beyond basic solar provision

✗ HARD OUT — INFRASTRUCTURE:
  - Mobile native app (iOS/Android)
  - Real-time multiplayer editing
  - Offline mode
  - Integration with Revit, ArchiCAD, SketchUp, Vectorworks
  - 3D rendering (photorealistic)
  - VR/AR visualization
  - BIM IFC import/export
  - GIS integration

✗ HARD OUT — REGIONAL EXPANSION:
  - Building codes outside Thailand
  - Currencies other than THB
  - Languages other than Thai + English
  - Permit submission integration with non-Thai authorities

✗ HARD OUT — AI FEATURES:
  - Code generation for arbitrary scripts
  - Conversational AI beyond Brief mapping
  - Multi-modal input (voice, image, sketch)
  - Self-improving generators (RL/RLHF)
```

### 5.1 What Triggers a Hard Out

```
If a stakeholder requests a feature, check:
  1. Is it in §3 or §4? → in scope, build it
  2. Is it in §5? → out of scope, decline
  3. Is it neither? → propose to Project Owner with cost/value analysis;
                     do NOT build until approved + added to §3/§4

Default: when in doubt, it's OUT.
```

---

## 6. Go-Live Criteria Checklist

This is the gate. SCAFFOLD goes live when ALL boxes check.

### 6.1 Beta Launch Criteria (≤10 NDA users)

```
[Functional Readiness]
☐ All 17 documents (A1-X2) generated for canonical Scenario A
☐ All 17 documents pass per-document acceptance (§4)
☐ Lineage chain provable on every artifact
☐ Audit tag verified
☐ Review packet validator passes on Scenarios A, B, C

[Test Coverage]
☐ All @current tests pass (test handoff Files 02-06)
☐ All Phase 11B + Wave 1-4 refactor tests pass
☐ Live acceptance tests pass on Cloud Run
☐ User isolation matrix passes
☐ No P1 bugs open

[Beta Operational]
☐ Test tenant cleanup contract verified
☐ Rate limit awareness in tests
☐ Soft-delete + nightly purge running
☐ RAG corpus boundary audit running

[Beta Legal]
☐ Beta agreement signed by all NDA users
☐ Beta terms cover liability disclaimer
☐ User consent recorded
☐ Limited PDPA notice in place (full PDPA before GA)

[Beta Monitoring]
☐ Logging + alerting configured
☐ Error rate dashboard
☐ Per-user usage dashboard
☐ DPO contact info published

BETA = ≤10 users with explicit NDA. NOT public.
```

### 6.2 General Availability (GA) Launch Criteria

```
[ALL Beta criteria PLUS:]

[PDPA Compliance — Lock 3]
☐ Full PDPA legal review completed
☐ DPO designated + signed off
☐ Privacy Policy published (Thai + English)
☐ Terms of Service published
☐ Data export endpoint functional + tested
☐ Data erasure endpoint functional + tested
☐ Consent versioning live
☐ Cross-border data flow documented + agreements signed
☐ Breach notification workflow tested

[Engineer Signoff — Lock 3]
☐ Engineer signoff workflow live
☐ Engineer license number captured + verified
☐ Audit trail for every signoff action
☐ Revocation workflow (within 30-day window)
☐ Notification protocol live
☐ At least 3 engineers signed off on test projects
☐ One full signoff cycle audited end-to-end

[L2 Document Quality]
☐ Scenarios A-F all pass semantic content tests
☐ Mojibake guard 0 findings across 6 scenarios
☐ DXF "engineer time-saving" verified by external engineer review
   (at least 1 external engineer says "I would use this as a starting point")
☐ BOQ pricing covers ≥ 80% of items with real price source

[Business Readiness]
☐ Pricing model implemented + tested
☐ Payment processing live (Stripe or local equivalent)
☐ At least 5 paying beta customers OR letter-of-intent
☐ Support process documented (SLA: 24h response)
☐ Onboarding documentation complete
☐ Public-facing website live

[Operational Readiness]
☐ DR drill executed at least once
☐ Backup/restore tested
☐ Monitoring + paging setup
☐ Incident response playbook current
☐ On-call rotation defined

[Sign-Off Roster — §2.2]
☐ Project Owner (นายท่าน) signed
☐ Lead Engineer signed
☐ DPO signed
☐ Engineer-of-Record signed
☐ QA Lead signed

WHEN ALL CHECKED → SCAFFOLD GOES LIVE.
```

### 6.3 If Any Box Unchecked at Target Date

```
Rule: launch slips. Do not skip a box.

Each unchecked box at target date triggers:
  1. Document why it's unchecked (root cause)
  2. Estimate completion (in business days)
  3. Decide: wait OR change scope (move item to Level 3 roadmap)
  4. Project Owner approves the decision

Never launch with unchecked boxes "to be done after".
That is how scope creep happens AFTER launch.
```

---

## 7. Roadmap to Level 3 (Post-MVP)

These are documented for clarity but DO NOT have committed timelines.

```
Level 3 Features (no timeline commitment):

[DXF Construction-Ready]
- Wall corner boolean joins
- Detail callouts (numbered bubbles → detail sheets)
- Hatch patterns (concrete, brick, insulation, etc.)
- Schedule of finishes
- Smart dimension auto-positioning
- AutoCAD plugin round-trip protocol

[Electrical Production-Grade]
- Circuit routing pathfinding (A* through walls/voids)
- Cable tray + conduit sizing
- Voltage drop calculations per circuit
- Short circuit analysis
- Equipotential bonding diagram
- Lightning protection (if applicable)

[Sanitary Production-Grade]
- Detailed isometric diagrams (3D pipe runs)
- Fixture trim spec selection
- Hot water recirculation design
- Stormwater management

[Civil Production-Grade]
- Foundation detail (per soil type)
- Footing schedule
- Column detail with rebar arrangement
- Beam detail with stirrup spacing
- Slab reinforcement layout
- Connection details
- Anchor bolt schedules

[Cross-Discipline]
- BIM coordination report (clash detection)
- 3D model export (IFC)
- Sun study + shading analysis
- Energy code compliance report

[Platform Features]
- Multi-user collaboration (real-time)
- Version history + comments per document
- Mobile companion app (read-only)
- Integration with Revit/ArchiCAD (one-way export)
- White-label for B2B partners
```

### 7.1 Adding to Roadmap

```
A feature can be added to Level 3 roadmap if:
1. ≥3 paying customers request it
2. OR it's a regulatory requirement
3. OR it unblocks a strategic partnership

A feature does NOT get added because:
✗ Someone thinks it would be nice
✗ Stakeholder pressure
✗ Competitive feature parity
✗ "It's only a small feature"
```

---

## 8. Anti-Scope-Creep Rules

The discipline that makes Definition of Done useful.

### 8.1 The Rules

```
Rule 1: Every PR/feature MUST reference a DoD section.
   PR description includes: "Scope: §3.X" or "Scope: §6.X"
   PRs without reference are auto-rejected.

Rule 2: Feature requests go through a 1-week intake window.
   - Submit to backlog with rationale
   - DoD reviewer evaluates: in scope (§3/§4)? out of scope (§5)? roadmap (§7)?
   - Verdict published in writing
   - Implementation does NOT start until verdict is "in scope" or "approved addition"

Rule 3: "Quick wins" are NOT a free pass.
   Even a 1-hour task must reference DoD.
   Accumulated quick wins are how scope creeps.

Rule 4: Refactors are evaluated against DoD.
   Refactor justified IF AND ONLY IF:
   - It unblocks a §3/§4/§6 item
   - OR it removes a §5 (out-of-scope) violation
   - Refactor for elegance alone = deferred to post-MVP

Rule 5: Tests don't auto-justify code.
   "We need this for tests" is not a DoD reference.
   Tests must serve a §3/§4/§6 item.

Rule 6: Documentation expansion is not free.
   Every new spec file requires DoD reference.
   Documentation for documentation's sake = stop.

Rule 7: Customer requests don't override DoD.
   "Customer X asked for Y" → check §5 → if out of scope → decline politely.
   Do not promise → see §7 (roadmap) without DoD reviewer approval.

Rule 8: Bugs are exception, not scope addition.
   Bug = code does not do what DoD says it should.
   Fixing bug = in scope by definition.
   "While I'm here, let me add Z" = NOT in scope.
```

### 8.2 Anti-Pattern Watchlist

```
RED FLAGS for scope creep:

🚩 "We should also support..."
    → Stop. Check §5. Likely out of scope.

🚩 "This refactor will also improve..."
    → Stop. Focus on the one DoD item.

🚩 "Just a small additional feature..."
    → Stop. Small features add up to big delays.

🚩 "Customer X really needs..."
    → Stop. Customer X is welcome to wait for Level 3
       or sponsor it explicitly.

🚩 "While we're refactoring..."
    → Stop. Refactor what's listed; not more.

🚩 "This is a nice-to-have..."
    → Stop. Nice-to-haves are §7 roadmap, not MVP.

🚩 "If we don't do this now, it'll be harder later..."
    → Stop. Future-proofing is a form of scope creep.
       Add to §7 roadmap with rationale.

🚩 "It's basically the same as what we're doing..."
    → Stop. Basically = different. Check §3/§4 explicitly.
```

### 8.3 What to Do Instead

```
When tempted to expand scope:
1. Write the idea in a "Scope Parking Lot" file
2. Tag it with: discipline, complexity estimate, customer demand level
3. Revisit AFTER MVP launch
4. If 3+ customers ask for it post-launch → promote to §7 roadmap
5. If not → stays parked
```

---

## 9. Decision Authority

Who decides what.

### 9.1 Project Owner (นายท่าน) Decides

```
- Locked decisions (§1) — can override but requires written rationale
- Beta vs GA launch date
- Pricing model
- New features added to §7 roadmap
- Hard outs added or removed from §5
- Investment decisions (hire, contract, infrastructure)
- Strategic partnerships
```

### 9.2 Lead Engineer Decides

```
- Technical implementation approach for §3/§4 items
- Refactor decisions (within Rule 4 boundaries)
- Library/framework choices
- Test strategy
- CI/CD pipeline changes
- Architecture decisions
```

### 9.3 DoD Reviewer Decides (rotating role)

```
- Whether a PR aligns with DoD
- Verdict on feature request intake
- Whether a refactor justifies §3/§4 reference
- Whether a "quick win" is actually in scope
- Whether documentation expansion is justified
```

### 9.4 DPO Decides

```
- PDPA compliance interpretation
- Data flow approvals
- Breach response decisions
- User consent policy
```

### 9.5 Engineer-of-Record Decides

```
- Engineer signoff workflow validation
- Discipline-specific document acceptance
- Standard references (วสท. / TIS interpretation)
- License-related questions
```

### 9.6 What If Roles Conflict?

```
Conflict resolution order:
1. Did anyone violate §1 (locked decisions)?
   → Locked decisions win. Re-litigate via formal revision only.

2. Did anyone violate §5 (hard outs)?
   → Hard out wins. Decline.

3. Is it a §3/§4 vs §7 question?
   → DoD reviewer decides.

4. Is it a legal/PDPA question?
   → DPO decides.

5. Is it a discipline standard question?
   → Engineer-of-Record decides.

6. Is it a commercial direction question?
   → Project Owner decides.

7. Otherwise:
   → Lead Engineer + DoD reviewer + Project Owner consensus.
```

---

## 10. Milestone Map

A timeline view of how to get from here to DONE.

### 10.1 Estimated Milestones

```
Milestone                                  Estimated Date    Status
────────────────────────────────────────────────────────────────────
M0: Test Handoff Implementation Complete   2026-06-15        IN PROGRESS
   (Files 02-06 from test handoff)
   
M1: Refactor Document Workflow Decision    2026-06-30        PENDING
   (HTML/WeasyPrint + YAML — see File 02 §13)
   
M2: DXF Generator Enhancement              2026-08-01        PENDING
   - Door/window openings + blocks
   - Auto-dimensioning
   - North arrow + title block
   
M3: Elevation + Section Generator          2026-09-01        PENDING
   (Architecture A2 + Civil C1 expansion)
   
M4: Production BOQ Pricing                 2026-09-15        PENDING
   (Real price source for ≥80% items)
   
M5: 4 Disciplines Integration Test         2026-10-01        PENDING
   (All 17 documents pass §4 criteria)
   
M6: PDPA Compliance Review Start           2026-10-15        PENDING
   (~6-8 weeks for legal review)
   
M7: Engineer Signoff Implementation        2026-10-15        PENDING (parallel)
   (~3-4 weeks)
   
M8: Beta Launch Criteria Met               2026-12-01        PENDING
   (≤10 NDA users)
   
M9: GA Launch Criteria Met                 2027-02-01        PENDING
   (Public launch — Lock 3 complete)
────────────────────────────────────────────────────────────────────
SCAFFOLD MVP DONE                           2027-02-01

Total timeline from 2026-05-20:            ~9 months
```

### 10.2 Critical Path

```
The longest dependency chain (any slip → MVP slips):

Test Handoff
   ↓
DXF Generator Enhancement (M2)         ← biggest technical risk
   ↓
4-Discipline Integration (M5)
   ↓
PDPA Review (M6)                       ← biggest legal risk
   ↓
GA Launch (M9)

PDPA review can run parallel to other work but starts late
because Privacy Policy depends on final feature set.
```

### 10.3 Milestone Slip Protocol

```
If any milestone slips by > 2 weeks:
1. Document root cause
2. Identify which DoD items are affected
3. Project Owner decides:
   - Wait (extend MVP timeline)
   - Cut scope (move item to §7 roadmap)
   - Hire/contract for acceleration
4. Update §10.1 dates
5. Re-publish this document with revision number
```

---

## 11. Risk Register

The risks that could derail "Done".

| # | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | DXF generator doesn't reach Level 2 quality | Medium | Critical | Engineer review at M2; escalate to Project Owner if not passing | Lead Engineer |
| R2 | PDPA review takes > 8 weeks | High | High | Engage legal counsel by M5; parallel-track with dev | Project Owner + DPO |
| R3 | BOQ pricing source unreliable | High | Medium | Curated price book + clear "no price" status; partner with supplier | Lead Engineer |
| R4 | Engineer signoff workflow rejected by Engineer-of-Record | Medium | Critical | Engineer-of-Record review at M1; iterate before M7 | Engineer-of-Record |
| R5 | Scope creep from stakeholder requests | High | High | Anti-scope-creep rules §8; DoD reviewer empowered to decline | DoD Reviewer |
| R6 | Cost of Cloud Run + LLM exceeds budget | Medium | Medium | Cost tracking dashboard; LLM budget cap; cache responses | Lead Engineer |
| R7 | Test users accumulate in deployed DB | Medium | Low | Soft-delete + purge (test handoff File 05) | Lead Engineer |
| R8 | Mojibake regression after launch | Low | High | Mojibake guard in CI (File 02 §10); production monitoring | QA Lead |
| R9 | Cross-tenant isolation breach | Low | Critical | Live isolation tests (File 03 §5); penetration test before GA | Lead Engineer + Security |
| R10 | RAG corpus leaks user data | Low | Critical | Continuous audit job (File 05 §4.1); DPO escalation path | Lead Engineer + DPO |
| R11 | Engineers don't sign off (commercial risk) | Medium | Critical | Engineer-of-Record onboarded by M5; revenue share | Project Owner |
| R12 | No customer demand at GA | Medium | High | Beta program builds pipeline; pricing validation in beta | Project Owner |
| R13 | Refactor (HTML/WeasyPrint) takes longer than estimated | Medium | Medium | Pilot with A1 first (POC); decide go/no-go on full migration | Lead Engineer |
| R14 | Thai font rendering issues in PDF | Low | Medium | Sarabun font embedded; manual visual check per scenario | QA Lead |
| R15 | AutoCAD compatibility drift across versions | Low | Medium | Test against LT2020+ at M5; document supported versions | QA Lead |

---

## 12. How to Use This Document

### 12.1 If You Are a New AI Agent

```
1. Read this document end-to-end before doing anything
2. Cross-check your task against §3, §4, §5, §6
3. If task is in §3/§4 → proceed
4. If task is in §5 → decline, point to this doc
5. If task is in §7 → ask Project Owner for approval first
6. If task is unclear → ask DoD reviewer

At end of every task, ask:
  "Did I check this against DoD?"
  "Does this scope my work toward §3/§4/§6?"
```

### 12.2 If You Are an Engineer

```
1. PR description must reference DoD section (Rule 1 in §8)
2. Before estimating, check §3/§4 acceptance criteria
3. Don't add "improvements" beyond DoD reference
4. Refactor justification = DoD reference + Rule 4
5. Escalate scope questions to DoD reviewer immediately
```

### 12.3 If You Are นายท่าน (Project Owner)

```
1. This document is YOUR commitment device
2. Use §8 anti-scope-creep rules when stakeholders pressure
3. Sign off only at GA criteria (§6.2)
4. Update §10 dates honestly (real estimates, not aspirational)
5. Revise this document only with written rationale
```

### 12.4 If You Are a Stakeholder

```
1. Feature request → submit to backlog
2. Wait for DoD reviewer verdict
3. If in §5 → accept "out of scope" verdict
4. If §7 roadmap → understand "no timeline commitment"
5. If §3/§4 → engineering will deliver per milestone
```

### 12.5 Revision Protocol

```
This document is LOCKED. To change it:
1. Propose revision in writing
2. Document affected stakeholders
3. Project Owner approves
4. Increment revision number
5. Notify all parties
6. Update §1 if locks change
7. Re-publish

Revisions are tracked at end of document.
```

---

## 13. Glossary

| Term | Meaning |
|---|---|
| **DoD** | Definition of Done — this document |
| **MVP** | Minimum Viable Product — SCAFFOLD at Level 2 |
| **Level 2** | Engineer Time-Saving (locked target — §1.1) |
| **Level 3** | Production-Ready (roadmap — §7) |
| **Lock** | Decision that cannot be changed without revision (§1) |
| **In scope** | Listed in §3, §4, or §6 |
| **Out of scope** | Listed in §5 or implied by absence from §3/§4 |
| **Roadmap** | Listed in §7 — no timeline commitment |
| **Beta** | ≤10 NDA users (§6.1) |
| **GA** | General Availability — public launch (§6.2) |
| **DoD Reviewer** | Rotating role; decides scope alignment |
| **DPO** | Data Protection Officer — PDPA compliance owner |
| **Engineer-of-Record** | Licensed engineer (มี กว.) who validates signoff workflow |
| **Scope Parking Lot** | Document where deferred ideas live (§8.3) |
| **Hard Out** | Explicit exclusion (§5) — never built |
| **Quick Win** | Small task — still requires DoD reference (Rule 3) |
| **Mojibake** | Garbled text from encoding mismatch |
| **WSFU** | Water Supply Fixture Unit (sanitary) |
| **DFU** | Drainage Fixture Unit (sanitary) |
| **กว.** | Thai engineer license (วุฒิวิศวกร) |
| **วสท.** | สมาคมวิศวกรรมสถานแห่งประเทศไทย — Thai engineering association |
| **TIS** | Thai Industrial Standard |
| **PDPA** | Thailand Personal Data Protection Act, B.E. 2562 (2019) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial DoD lock |

---

## Acknowledgments

```
This document exists because นายท่าน asked the right question:
"แบบไหน คือเรียกว่าเสร็จ เรียกว่าใช้งานได้?"

Without that question, SCAFFOLD would have continued to grow features
indefinitely. With it, there is now a clear stop sign.

Locked decisions in §1 are the commitment. Everything else in this
document serves to enforce them.

When in doubt: re-read §0.3 — "Done ≠ Perfect. Done = All criteria checked."
```

---

## End of Definition of Done

```
This is the north star. Every future decision references it.
Every PR cites a DoD section. Every milestone serves a DoD criterion.

If this document is being ignored:
  → escalate to Project Owner
  → if Project Owner is being pressured:
    → re-read §0 (why this document exists)
    → return to §1 (the locked decisions)

The lock is the freedom. The constraint enables completion.
```
