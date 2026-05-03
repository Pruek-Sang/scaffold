# SCAFFOLD — Converged Execution Sequence

Status: Converged plan from Cipher synthesis + Gemini factual read + prior Opus strategic review  
Date: 2026-05-01  
Mode: SCAFFOLD-native workflow; GSD used as validation/advisor only, not workflow owner

## 1. Decision

SCAFFOLD will proceed using this execution control stack:

1. **Second Brain (`src/docs/`)** = canonical source of truth.
2. **Hermes** = cross-session memory and routing instructions.
3. **Cipher** = orchestrator and final integrator.
4. **Gemini** = repository/docs reader.
5. **DeepSeek** = implementation agent.
6. **GPT Reviewer** = logic/correctness/security gate.
7. **Claude Opus** = strategy/UX/frontend advisor when quota is available.
8. **GSD** = validation/structure/sanity-check advisor; not the master workflow unless explicitly requested.

## 2. Conflicts Resolved

| Conflict | Resolution |
|---|---|
| GSD roadmap vs SCAFFOLD-native roadmap | Keep `GSD_ROADMAP_BIM_NATIVE.md` as validation roadmap; final execution follows this converged document. |
| “Document is model view” vs “Document Generator” | A document is a generated **view/export** of model/run state, not an independent source of truth. |
| Brief-first UI vs DB-first implementation | DB/model foundation comes before production UI; UI mock/workflow remains reference. |
| 43-table schema vs thin-slice MVP | Use migration waves. Do not create all 43 tables at once. |
| Audit-by-design vs audit in later wave | Add Wave 0 audit/auth bootstrap before Wave 1. |
| Opus/GSD authority | Opus and GSD advise; Cipher decides and writes canonical docs. |

## 3. Non-Negotiable Architecture Locks

- Neon PostgreSQL remains primary DB.
- Supabase projects are reference/legacy knowledge only.
- `project_specs` is source of truth; chat messages are not.
- Model objects require persistent IDs and property status.
- Discipline runtime data must be separated; no god `project_items` table.
- `design_runs` are immutable.
- BOQ prices are snapshotted.
- Engineering formulas live in code; thresholds/profile/config live in DB.
- Audit/liability logs are append-only.
- Documents/exports are derived from model + design run state.

## 4. Final Execution Order

### Phase A — Canonical Patch Before Code

Goal: remove contradictions before migrations.

1. Update `BIM_DB_RECONCILED.md` with **Wave 0: Bootstrap**.
2. Add `ADR-011-room-as-primary-bim-unit.md`.
3. Add `ADR-012-catalog-polymorphism-jsonb.md`.
4. Update `ADR-004-polymorphic-result-trace.md` with `source_table` allow-list strategy.
5. Update `CONTEXT_INDEX.md` to point agents to this converged plan.
6. Sync Hermes.

Exit criteria:
- Agents can start from `CONTEXT_INDEX.md` + this file without reading raw logs.
- No unresolved contradiction blocks Wave 0.

### Phase B — Wave 0 DB Bootstrap

Goal: schemas, auth/admin, audit/legal baseline.

Tables/schemas:
- `bim` schema
- `admin` schema
- `audit` schema
- `admin.users`
- `admin.auth_sessions`
- `admin.roles`
- `admin.user_roles`
- `audit.audit_events`
- `audit.liability_events`

Functions:
- `set_updated_at()`
- `log_audit_event()`
- `record_liability_event()`

Exit criteria:
- Alembic initialized.
- Bootstrap migration runs cleanly.
- Audit table exists before product mutations.

### Phase C — Wave 1 Spec Compiler Core / LOD 100–200

Goal: create a minimal living model.

Tables:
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

Backend:
- Project CRUD
- Brief-to-draft spec skeleton
- Property status pattern
- Type catalog seed baseline

Exit criteria:
- Thai brief can create a project, floors, rooms, and spec version.
- Missing/assumption ledger exists.
- No calculation yet required.

### Phase D — Brief Mode + Live Preview UI

Goal: implement Image 2 flow after model foundation exists.

UI:
- Thai brief chat
- live preview
- built area / budget range / LOD / defaults count / open questions
- buttons: open canvas, adjust rooms, send to engineer

Backend:
- Extract intent only; no final engineering decisions by LLM.
- Defaults are visible assumptions.

Exit criteria:
- Owner can create LOD 100–200 model without long prompt.

### Phase E — Canvas 2D + Schedule Working Views

Goal: implement owner/contractor editable model views.

Canvas 2D:
- Type catalog left
- plan center
- property inspector right
- add wall/door/room
- warnings per selected object

Schedule:
- tabular edit
- bulk update by type
- inline edit propagates to model

Exit criteria:
- Canvas and schedule edit same underlying model, not duplicate state.

### Phase F — Discipline Runtime Inputs

Goal: prepare engineering system data.

Tables:
- `bim.electrical_loads`
- `bim.electrical_circuits`
- `bim.electrical_circuit_loads`
- `bim.plumbing_fixtures`
- `bim.plumbing_segments`
- `bim.structural_elements`

Exit criteria:
- Electrical/sanitary/structural cards can read/write structured model data.

### Phase G — Validation + Engineer Review

Goal: deterministic issue detection and sign-off workflow.

Features:
- Validation engine
- Issue board
- Click issue → jump to model object
- Engineer-only properties
- Sign-off per discipline
- Audit every sign-off

Exit criteria:
- System can distinguish owner-defaulted vs engineer-confirmed data.

### Phase H — Run / Results / BOQ

Goal: first real product value.

Tables:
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

Exit criteria:
- Calculation run is immutable.
- BOQ traces source object and price snapshot.

### Phase I — Document Center + Packages

Goal: generated views/exports from model/run state.

Documents:
- architecture PDF/DXF/schedules/BOQ
- electrical load schedule/SLD/BOQ/LSP
- sanitary layout/fixture/pump-tank/BOQ
- civil calc/rebar/concrete/load combinations

Packages:
- owner package
- engineer package
- contractor package

Exit criteria:
- Every export is tagged with project/spec/run/version and QR/run-id.

### Phase J — 3D / IFC / Solar / Advanced CAD

Goal: expand only after 2D/model/run/export foundation is stable.

Deferred:
- Canvas 3D
- IFC 4.3 export
- Solar integration
- AutoCAD round-trip
- advanced clash detection

## 5. First 7 Concrete Actions

1. Patch canonical docs for Wave 0 + ADR-011 + ADR-012 + ADR-004 allow-list.
2. Sync Hermes with routing rule: use `CONTEXT_INDEX.md` + `EXECUTION_SEQUENCE_CONVERGED.md` first.
3. Ask Opus to re-review when quota resets; do not block Phase A on Opus if changes are mechanical.
4. Initialize Alembic only after Phase A docs pass review.
5. Implement Wave 0 migration.
6. Implement Wave 1 schema + seed baseline catalog.
7. Build Brief Mode service/UI against Wave 1, not before.

## 6. #Pending-Validation Queue

- Exact 47 default fields.
- Canvas library: Konva/Fabric/SVG/custom.
- Auth provider final choice.
- 3D library: Three.js/Babylon.
- IFC library: ifcopenshell/web-ifc.
- MVP discipline depth: Architecture+Electrical first vs all 4 discipline shells.
- Solar timing.
- Price book seed source.
- Document templates/title blocks.
- Legal/disclaimer wording.
- Engineer license/profile fields.
- AutoCAD one-way export vs round-trip.
- Amadeus catalog import approval.

## 7. Agent Routing Rule

For future work:

1. Read `AGENTS.md`.
2. Read `src/docs/CONTEXT_INDEX.md`.
3. Read this file.
4. Read only the phase-specific canonical file/ADR.
5. Do not read raw logs unless explicitly investigating rationale.
