# SCAFFOLD BIM Native — GSD Roadmap

Status: Draft roadmap from GSD invocation + local handoff + visual references  
Source priority: Image 4 workflow > `SCAFFOLD_BIM_NATIVE_HANDOFF.md` > canonical DB/BIM docs > UI images 1–3  
Formal GSD state: `.planning/` not initialized yet; use this file as bootstrap input for `/gsd-new-project --auto` later.

## 0. Routing / Load Rules

- Start every DB/BIM task with `src/docs/CONTEXT_INDEX.md`.
- Treat `src/docs/SCAFFOLD_BIM_NATIVE_HANDOFF.md` as product/UI workflow source.
- Treat `src/docs/reference/BIM_DB_RECONCILED.md` as DB/BIM schema source.
- Treat raw logs as archive/rationale only.
- Any missing visual detail or unresolved technical/business decision is tagged `#Pending-Validation`.

## 1. Product North Star

SCAFFOLD = BIM-native Thai residential platform for houses ≤3 floors, covering Architecture + Electrical + Sanitary + Civil, where:

- brief/chat creates an initial model;
- model is the single source of truth;
- canvas/schedule are working views of the same model;
- engineers review/sign off;
- validation and document packages are generated from model state;
- audit/legal trace is preserved.

## 2. Authoritative Workflow (Image 4 Baseline)

1. Entry
   - login
   - project list
   - new project
   - open existing
2. Brief mode / chat
   - input: free-text Thai
   - AI extracts intent
   - ask 3 unknowns: land, occupants, orientation
   - audience: owner
   - output: initial model LOD 100–200
3. Model = single source of truth
   - every page below is a view of this one model
   - object graph examples:
     - building → floor → room → wall
     - door → window → beam → column
     - pipe → fixture → circuit → panel
     - solar → tank → pump → footing
   - each object has geometry + semantics + properties + status
   - status per property: confirmed / default / unknown / engineer-only
4. Working views — owner edits here
   - 4a Canvas 2D
     - click / drag / drop
     - typical for walls, doors, etc.
     - property panel right side
     - live clash detection
     - owner/contractor audience
   - 4b Canvas 3D
     - orbit / slice / hide
     - discipline filter: E/M/S
     - section box / walkthrough
     - visual clash viewer
     - owner/engineer audience
   - 4c Schedule
     - filter / sort / edit tabular object values
     - inline edit propagates to model
     - bulk update by type
     - engineer/contractor audience
5. Engineer review mode
   - engineer enters missing engineer-only properties
   - soil / rebar / fire clearance examples
   - comment on object
   - sign off per discipline
   - audience: licensed engineer
6. Validation report
   - input: none; auto-run
   - critical / warnings / info / passed
   - click issue → jump to object on canvas
   - audience: engineer / owner
7. Document center
   - live view
   - regenerate
   - download zip
   - architecture: floor plan PDF, CAD DXF, door/window XLSX, arch BOQ XLSX
   - electrical: load schedule, SLD PDF, electrical BOQ, AutoLISP script
   - sanitary: pipe layout PDF, fixture XLSX, pump/tank calc PDF, sanitary BOQ XLSX
   - civil: structural calc PDF, rebar schedule, concrete BOQ, load combinations PDF
   - output by audience: owner / engineer / contractor packages
8. Packages & audit
   - owner package: summary + visuals + budget
   - engineer package: calc + drawings + audit
   - contractor package: BOQ + drawings + specs
   - all docs use QR / run-id / traceability / legal evidence

## 3. Visual UI Constraints (Images 1–3)

### Image 1 — Canvas / Architecture View

- Top navigation: Architecture, Structural, Electrical, Sanitary.
- LOD badge: LOD 200.
- Warning badge: warning count visible.
- Left Type Catalog: Walls, Doors, Rooms.
- Center floor plan: selected room highlighted.
- Right property inspector: area, height, wall type, floor finish, outlets, AC load, warnings.
- Bottom actions: add wall, add door, add room, develop to LOD 300.
- Bottom status: object count + auto-defaults applied.

### Image 2 — Brief Mode / Live Preview

- Chat-like brief flow in Thai.
- AI assistant creates initial model and asks only a few confirmations.
- Live preview shows floor plans while chatting.
- Metrics shown: built area, budget estimate, setback status, solar yield.
- Object count, auto-default count, open questions, LOD visible.
- CTAs: open canvas, adjust rooms, send to engineer.

### Image 3 — Document Center

- Tabs: Brief, Canvas, Documents, Engineer review.
- Documents generated from current model.
- Per-document freshness status: live / stale / preliminary.
- Regenerate all + Download zip.
- Project packages separated by audience: Owner / Engineer / Contractor.
- Footer summary: total docs, live/stale/preliminary counts, export run tag.

## 4. Roadmap Format

Legend: `P0` blocker, `P1` core, `P2` later. `#Pending-Validation` means scope requires user clarification.

## 5. GSD Roadmap

### Phase 0 — GSD Bootstrap + Canonical Alignment [P0]

Goal: create formal project state and remove source-of-truth ambiguity.

- Create `.planning/PROJECT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md` via real `/gsd-new-project --auto` using this roadmap as input.
- Update canonical docs with Opus findings:
  - Wave 0 auth/audit bootstrap.
  - ADR-011 room as primary BIM unit.
  - ADR-012 catalog polymorphism JSONB.
  - ADR-004 source_table allow-list strategy.
- Confirm whether `src/docs/adr/*.md` is present and authoritative. #Pending-Validation
- Verify all raw context is archived/routed through `CONTEXT_INDEX.md`.

Deliverables:
- `.planning/*` formal GSD state.
- Updated canonical docs.
- Hermes sync.

### Phase 1 — Wave 0 DB Bootstrap [P0]

Goal: schemas, auth/admin baseline, audit baseline before any mutable product table.

- Create schemas: `bim`, `admin`, `audit`.
- Create admin/auth tables:
  - `admin.users`
  - `admin.auth_sessions`
  - `admin.roles`
  - `admin.user_roles`
- Create audit/legal tables:
  - `audit.audit_events`
  - `audit.liability_events`
- Add DB helper functions:
  - `set_updated_at()`
  - `log_audit_event()`
  - `record_liability_event()`
- Initialize Alembic under `src/database/migrations/`.

UAT:
- New user can exist before project creation.
- Audit event can be inserted append-only.
- No app source code hardcodes secrets.

### Phase 2 — Spec Compiler Model Core / LOD 100–200 [P0]

Goal: model single source of truth and object/property status pattern.

- Tables:
  - `bim.projects`
  - `bim.project_members`
  - `bim.conversations`
  - `bim.messages`
  - `bim.message_attachments`
  - `bim.floors`
  - `bim.rooms`
  - `bim.room_elements`
  - `bim.project_specs`
  - `bim.assumptions`
  - `bim.missing_inputs`
  - `bim.catalog_entries`
- Implement property status values:
  - confirmed
  - default
  - unknown
  - engineer_only
  - calculated
- Seed Type Catalog for Thai residential baseline.
- Import/convert Amadeus catalog seed subset if approved. #Pending-Validation

UAT:
- User brief creates project + floors + rooms + project_spec version.
- Auto-default count can be computed.
- Unknown/engineer-only fields appear in missing queue.

### Phase 3 — Brief Mode + Live Preview [P1]

Goal: Image 2 workflow.

- Thai free-text brief input.
- Extract intent using LLM/parser; LLM is extraction/explanation only.
- Required owner questions:
  - land area
  - occupants
  - orientation
- Auto-fill defaults.
- Generate LOD 100–200 initial model.
- Show live floor preview, object count, auto-default count, open questions, LOD.
- CTAs:
  - open canvas
  - adjust rooms
  - send to engineer

Pending:
- Exact 47 defaults list. #Pending-Validation
- Default values by province/climate/house type. #Pending-Validation

### Phase 4 — Canvas 2D Architecture Working View [P1]

Goal: Image 1 + Image 4 step 4a.

- Implement 2D floor plan view.
- Left Type Catalog panel.
- Right property inspector.
- Object selection and highlight.
- Add wall/door/room actions.
- Develop to LOD 300 action.
- Warning display at object/property level.
- Model update must persist through canonical model API, not UI-local state.

Pending:
- Canvas library: Konva/Fabric/custom SVG. #Pending-Validation
- Exact geometry representation for walls/rooms/openings. #Pending-Validation

### Phase 5 — Schedule Working View [P1]

Goal: Image 4 step 4c.

- Tabular object editor.
- Filter/sort/edit values.
- Inline edit updates model.
- Bulk update by type.
- Views for rooms, walls, doors/windows, loads, fixtures.
- Validation re-runs after edits.

Pending:
- Spreadsheet UX library. #Pending-Validation

### Phase 6 — Discipline Runtime Inputs [P1]

Goal: prepare electrical/sanitary/structural runtime tables and object links.

- Tables:
  - `bim.electrical_loads`
  - `bim.electrical_circuits`
  - `bim.electrical_circuit_loads`
  - `bim.plumbing_fixtures`
  - `bim.plumbing_segments`
  - `bim.structural_elements`
- Add discipline cards:
  - Architecture
  - Electrical
  - Sanitary
  - Structural
- Implement event bus reactions for basic cross-discipline invalidation.

Pending:
- Whether Solar is MVP or deferred. Current recommendation: defer. #Pending-Validation

### Phase 7 — Validation Engine + Issue Board [P1]

Goal: Image 4 step 6.

- Auto-run validation on model changes.
- Severity: critical / warning / info / passed.
- Click issue → jump to object on canvas.
- Rules are deterministic code, not LLM math.
- Persist validation results per design run.

Pending:
- Initial rule set per discipline. #Pending-Validation

### Phase 8 — Engineer Review + Sign-off [P1]

Goal: Image 4 step 5.

- RBAC: owner, engineer, contractor.
- Engineer-only properties unlock.
- Comment on object.
- Sign off per discipline.
- Lock signed objects or signed design run.
- Audit all sign-off events.

Pending:
- Thai professional liability wording and engineer license data fields. #Pending-Validation

### Phase 9 — Run/Results/BOQ [P1]

Goal: deterministic calculation output and traceability.

- Tables:
  - `bim.design_runs`
  - `bim.calc_results`
  - `bim.design_artifacts`
  - `bim.standard_profiles`
  - `bim.validation_rules`
  - `bim.validation_results`
  - `bim.price_books`
  - `bim.price_book_items`
  - `bim.boq_items`
  - `bim.quantity_traces`
- Implement immutable design runs.
- Store source trace: `discipline`, `source_table`, `source_id`.
- Snapshot BOQ prices.

Pending:
- Price book seed source. #Pending-Validation

### Phase 10 — Document Center [P1]

Goal: Image 3 + Image 4 step 7.

- Generate documents from model/run, not static manual files.
- Document types:
  - Architecture floor plan PDF
  - CAD DXF
  - Door/window schedule XLSX
  - Architecture BOQ XLSX
  - Electrical load schedule XLSX
  - Single-line diagram PDF
  - Electrical BOQ XLSX
  - AutoLISP script LSP
  - Sanitary pipe layout PDF
  - Fixture schedule XLSX
  - Pump/tank calc PDF
  - Sanitary BOQ XLSX
  - Civil structural calc PDF
  - Rebar schedule XLSX
  - Concrete BOQ XLSX
  - Load combinations PDF
- Freshness states:
  - live
  - stale
  - preliminary
- Regenerate all + download zip.
- Watermark + QR + run tag.

Pending:
- Exact document templates and Thai title blocks. #Pending-Validation

### Phase 11 — Packages & Audit [P1]

Goal: Image 4 step 8.

- Owner package: summary + visuals + budget.
- Engineer package: calc + drawings + audit.
- Contractor package: BOQ + drawings + specs.
- Every export tagged with project/run/spec version.
- Legal evidence captured for warnings/disclaimers.

Pending:
- Legal/disclaimer text. #Pending-Validation

### Phase 12 — Canvas 3D / Visual Clash [P2]

Goal: Image 4 step 4b.

- 3D orbit/slice/hide.
- Discipline filter E/M/S.
- Section box/walkthrough.
- Visual clash viewer.

Pending:
- Three.js vs Babylon.js. #Pending-Validation
- IFC library and export depth. #Pending-Validation

### Phase 13 — Advanced Disciplines / Solar / IFC [P2]

Goal: expand beyond stable 4-discipline MVP.

- Solar components and roof/structural/electrical integration.
- IFC 4.3 residential subset output.
- AutoCAD round-trip sync.
- Advanced clash detection.

Pending:
- Solar MVP scope. #Pending-Validation
- AutoCAD plugin implementation language and sync protocol. #Pending-Validation

## 6. Formal #Pending-Validation Queue

- Exact 47 auto-default fields.
- Exact 3 required brief questions wording and validation.
- Canvas library: Konva, Fabric, SVG, or custom.
- Backend final choice despite current FastAPI leaning.
- Auth provider: in-house/FastAPI, Supabase, Auth0, Clerk.
- 3D library: Three.js vs Babylon.js.
- IFC library: ifcopenshell vs web-ifc.
- MVP discipline scope: 4 disciplines vs Architecture + Electrical first.
- Solar timing: defer or include as future-mode placeholder.
- Price book seed source.
- Document templates/title blocks.
- Legal disclaimer wording.
- Engineer license/profile fields.
- AutoCAD plugin: one-way export vs round-trip.

## 7. GSD Bootstrap Recommendation

Run formal GSD initialization next:

```text
/gsd-new-project --auto @src/docs/GSD_ROADMAP_BIM_NATIVE.md
```

Then execute:

```text
/gsd-plan-phase 0
```

Do not start migration/code until Phase 0 resolves canonical docs and Wave 0 bootstrap.
