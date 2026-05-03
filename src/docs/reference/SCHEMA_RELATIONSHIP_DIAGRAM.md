# SCAFFOLD BIM Native — Schema Relationship Diagram (Reconciled Canonical)

## Scope

Canonical ERD for the BIM Native series, reconciled against `BIM_DB_RECONCILED.md` and all ADRs.
Covers Wave 0 through Wave 4 (no speculative wave 5 tables) and enforces the canonical source-of-truth boundaries:

- `bim.project_specs` is the versioned source of truth for project intent (ADR-002).
- `bim.design_runs` are immutable (ADR-005).
- `audit.*` is append-only (ADR-008).
- JSONB is allowed for catalog/reference data, canonical snapshots (audit/legal/design_run/BOQ/calc/validation/drawing), result payloads, geometry data, and price snapshots where ADR-approved. Runtime discipline source rows remain strictly relational (ADR-003, ADR-012, ADR-006).
- Runtime discipline data stays relational (ADR-003).
- `bim.rooms` is the primary BIM unit — all discipline runtime data traces to `room_id` (ADR-011).
- A denormalized `floor_id` column exists on discipline runtime tables and `calc_results` for direct floor-scoped queries (ADR-011 §Negative/Neutral).
- Polymorphic trace columns (`source_table`, `source_id`) require application-layer allow-lists (ADR-004).

## Schema Organization

| Schema | Contents | Access |
|--------|----------|--------|
| `admin` | Auth, sessions, roles, security, consents | Auth/admin services only |
| `bim` | Projects, specs, rooms, discipline data, runs, results, BOQ, catalog, drawings, exports, RAG | Application CRUD |
| `audit` | Append-only audit and liability events | Service layer only (INSERT) |

## Mermaid ER Diagram

```mermaid
erDiagram
  %% ── admin schema ──
  admin_users ||--o{ admin_auth_sessions : opens
  admin_users ||--o{ admin_user_roles : assigned
  admin_roles ||--o{ admin_user_roles : grants
  admin_users ||--o{ admin_user_roles : granted_by
  admin_users ||--o{ admin_security_events : triggers
  admin_users ||--o{ admin_user_consents : accepts

  %% ── bim schema — root entities ──
  admin_users ||--o{ bim_projects : owns
  bim_projects ||--o{ bim_project_members : has
  bim_projects ||--o{ bim_project_specs : versions
  bim_projects ||--o{ bim_floors : contains
  bim_projects ||--o{ bim_conversations : discussion
  bim_conversations ||--o{ bim_messages : messages
  bim_messages ||--o{ bim_message_attachments : attachments
  bim_projects ||--o{ bim_document_chunks : knowledge
  bim_projects ||--o{ bim_project_files : files

  %% ── bim schema — assumption/missing-input attach to project_specs ──
  bim_project_specs ||--o{ bim_assumptions : metadata
  bim_project_specs ||--o{ bim_missing_inputs : gaps

  %% ── bim schema — spatial hierarchy ──
  bim_floors ||--o{ bim_rooms : contains
  bim_rooms ||--o{ bim_room_elements : architectural

  %% ── bim schema — discipline runtime (room-anchored) ──
  bim_rooms ||--o{ bim_electrical_loads : anchors
  bim_rooms ||--o{ bim_electrical_circuits : anchors
  bim_electrical_circuits ||--o{ bim_electrical_circuit_loads : junction
  bim_rooms ||--o{ bim_plumbing_fixtures : anchors
  bim_rooms ||--o{ bim_plumbing_segments : anchors
  bim_rooms ||--o{ bim_structural_elements : anchors
  bim_rooms ||--o{ bim_solar_components : anchors

  %% ── bim schema — catalog / price (global reference data, NOT project-owned) ──
  %% catalog_entries and price_books are global; relationships shown as conceptual links
  bim_catalog_entries ||--o{ bim_price_book_items : priced_in
  bim_price_books ||--o{ bim_price_book_items : contains

  %% ── bim schema — design runs (immutable root for results) ──
  bim_projects ||--o{ bim_design_runs : executed
  bim_project_specs ||--o{ bim_design_runs : inputs
  bim_standard_profiles ||--o{ bim_design_runs : governs
  bim_price_books ||--o{ bim_design_runs : selected_for

  bim_design_runs ||--o{ bim_calc_results : produces
  bim_design_runs ||--o{ bim_validation_results : validates
  bim_design_runs ||--o{ bim_design_artifacts : artifacts
  bim_design_runs ||--o{ bim_boq_items : prices
  bim_design_runs ||--o{ bim_drawing_objects : draws
  bim_design_runs ||--o{ bim_exports : exports

  bim_boq_items ||--o{ bim_quantity_traces : traces
  bim_calc_results ||--o{ bim_quantity_traces : traces

  bim_standard_profiles ||--o{ bim_validation_rules : defines

  %% ── bim schema — drawing layers ──
  bim_projects ||--o{ bim_drawing_layers : layer_defs

  %% ── audit schema — relationships to admin/bim ──
  admin_users ||--o{ audit_audit_events : logged_as_actor
  admin_users ||--o{ audit_liability_events : logged_as_user
  bim_projects ||--o{ audit_audit_events : scoped
  bim_projects ||--o{ audit_liability_events : scoped
  bim_design_runs ||--o{ audit_liability_events : legal_touchpoint

  %% ── admin.users ──
  admin_users {
    uuid id PK
    text email UK
    text full_name
    text status
    timestamptz created_at
    timestamptz updated_at
  }

  admin_auth_sessions {
    uuid id PK
    uuid user_id FK
    text refresh_token_hash
    timestamptz expires_at
    timestamptz revoked_at
  }

  admin_roles {
    uuid id PK
    text code UK
    text name
  }

  admin_user_roles {
    uuid id PK
    uuid user_id FK
    uuid role_id FK
    uuid granted_by FK
    %% UK (user_id, role_id)
  }

  admin_security_events {
    uuid id PK
    uuid user_id FK
    text event_type
    jsonb metadata
    inet ip_address
    timestamptz created_at
  }

  admin_user_consents {
    uuid id PK
    uuid user_id FK
    text consent_type
    text version
    jsonb content_snapshot
    timestamptz accepted_at
  }

  %% ── bim.projects ──
  bim_projects {
    uuid id PK
    uuid owner_id FK
    text code UK
    text name
    text status
    timestamptz created_at
    timestamptz updated_at
  }

  bim_project_members {
    uuid id PK
    uuid project_id FK
    uuid user_id FK
    text role
    timestamptz joined_at
  }

  bim_project_specs {
    uuid id PK
    uuid project_id FK
    int version
    text status
    jsonb spec_json
    text source_type
    uuid source_message_id
    uuid created_by FK
    timestamptz created_at
    %% UK (project_id, version)
  }

  bim_assumptions {
    uuid id PK
    uuid project_spec_id FK
    text field_path
    text assumption_text
    numeric confidence
    text source
    timestamptz created_at
  }

  bim_missing_inputs {
    uuid id PK
    uuid project_spec_id FK
    text field_path
    text reason
    text severity
    timestamptz created_at
  }

  %% ── bim spatial ──
  bim_floors {
    uuid id PK
    uuid project_id FK
    int floor_number
    text name
    numeric area_sqm
  }

  bim_rooms {
    uuid id PK
    uuid floor_id FK
    uuid project_id FK
    text room_code
    text name
    text room_type
    numeric area_sqm
    numeric width_m
    numeric length_m
    int sort_order
    timestamptz created_at
    timestamptz updated_at
  }

  bim_room_elements {
    uuid id PK
    uuid room_id FK
    text element_type
    text catalog_ref
    int quantity
    %% UNRESOLVED — pending Phase B SQL discussion: metadata JSONB for room elements (ADR-012 defers runtime JSONB decision)
  }

  %% ── bim discipline runtime ──
  bim_electrical_loads {
    uuid id PK
    uuid project_id FK
    uuid room_id FK
    uuid design_run_id FK
    uuid floor_id FK %% denormalized — see ADR-011 §Negative/Neutral
    text load_type
    text catalog_ref
    int quantity
    text source
    %% UNRESOLVED — pending Phase B SQL discussion: whether metadata JSONB is acceptable on runtime tables (ADR-012)
  }

  bim_electrical_circuits {
    uuid id PK
    uuid project_id FK
    uuid room_id FK
    uuid design_run_id FK
    uuid floor_id FK %% denormalized — see ADR-011 §Negative/Neutral
    text circuit_label
    text circuit_type
    int breaker_amps
    text cable_spec
  }

  bim_electrical_circuit_loads {
    uuid id PK
    uuid circuit_id FK
    uuid load_id FK
  }

  bim_plumbing_fixtures {
    uuid id PK
    uuid project_id FK
    uuid room_id FK
    uuid design_run_id FK
    uuid floor_id FK %% denormalized — see ADR-011 §Negative/Neutral
    text fixture_type
    text catalog_ref
    int quantity
    text source
    %% UNRESOLVED — pending Phase B SQL discussion: whether metadata JSONB is acceptable on runtime tables (ADR-012)
  }

  bim_plumbing_segments {
    uuid id PK
    uuid project_id FK
    uuid room_id FK
    uuid design_run_id FK
    uuid floor_id FK %% denormalized — see ADR-011 §Negative/Neutral
    text pipe_material
    numeric diameter_mm
    numeric length_m
    text segment_type
  }

  bim_structural_elements {
    uuid id PK
    uuid project_id FK
    uuid room_id FK
    uuid design_run_id FK
    uuid floor_id FK %% denormalized — see ADR-011 §Negative/Neutral
    text element_type
    text catalog_ref
    int quantity
    text source
    %% UNRESOLVED — pending Phase B SQL discussion: whether metadata JSONB is acceptable on runtime tables (ADR-012)
  }

  bim_solar_components {
    uuid id PK
    uuid project_id FK
    uuid room_id FK
    uuid design_run_id FK
    uuid floor_id FK %% denormalized — see ADR-011 §Negative/Neutral
    text component_type
    text catalog_ref
    int quantity
    text source
    %% UNRESOLVED — pending Phase B SQL discussion: whether metadata JSONB is acceptable on runtime tables (ADR-012)
  }

  %% ── bim catalog / price (global reference) ──
  bim_catalog_entries {
    uuid id PK
    text kind
    text code UK
    text name
    text description
    text manufacturer
    text model
    text unit
    text discipline
    jsonb data
    boolean is_active
    timestamptz created_at
    timestamptz updated_at
  }

  bim_price_books {
    uuid id PK
    text name
    text version
    date effective_from
    date effective_to
    boolean is_active
  }

  bim_price_book_items {
    uuid id PK
    uuid price_book_id FK
    uuid catalog_entry_id FK
    numeric unit_price
    text currency
    timestamptz created_at
  }

  bim_standard_profiles {
    uuid id PK
    text name
    text version
    jsonb rules_json
    boolean is_active
  }

  bim_validation_rules {
    uuid id PK
    uuid standard_profile_id FK
    text rule_code
    text description
    text severity
    jsonb rule_config
    boolean is_active
  }

  %% ── bim design runs ──
  bim_design_runs {
    uuid id PK
    uuid project_id FK
    uuid spec_id FK
    uuid standard_profile_id FK
    uuid price_book_id FK
    text status
    jsonb input_snapshot
    jsonb result_summary
    timestamptz started_at
    timestamptz finished_at
    uuid created_by FK
    timestamptz created_at
  }

  bim_calc_results {
    uuid id PK
    uuid design_run_id FK
    uuid project_id FK
    uuid room_id FK
    uuid floor_id FK %% denormalized — see ADR-011 §Negative/Neutral
    text discipline
    text calculator_name
    text source_table
    uuid source_id
    jsonb input_data
    jsonb output_data
    jsonb warnings
    int duration_ms
    timestamptz created_at
    %% source_table/source_id = polymorphic trace to any runtime row
  }

  bim_validation_results {
    uuid id PK
    uuid design_run_id FK
    uuid project_id FK
    uuid validation_rule_id FK
    text result
    text source_table
    uuid source_id
    jsonb details
    timestamptz created_at
    %% source_table/source_id = polymorphic trace
  }

  bim_design_artifacts {
    uuid id PK
    uuid design_run_id FK
    text artifact_type
    text format
    jsonb content
    text file_path
    bigint file_size_bytes
    timestamptz created_at
  }

  bim_boq_items {
    uuid id PK
    uuid design_run_id FK
    uuid project_id FK
    uuid catalog_entry_id FK
    uuid price_book_id FK
    text discipline
    text section
    text description
    float quantity
    text unit
    float unit_price_thb
    float total_price_thb
    text source_table
    uuid source_id
    jsonb price_snapshot
    timestamptz created_at
    %% unit_price_thb is snapshotted — authoritative (not FK)
    %% source_table/source_id = polymorphic trace
  }

  bim_quantity_traces {
    uuid id PK
    uuid boq_item_id FK
    uuid calc_result_id FK
    uuid room_id FK
    float quantity
    text unit
  }

  %% ── bim drawing / export ──
  bim_drawing_layers {
    uuid id PK
    uuid project_id FK
    text layer_name
    text color
    text linetype
    int sort_order
  }

  bim_drawing_objects {
    uuid id PK
    uuid project_id FK
    uuid design_run_id FK
    uuid room_id FK
    text geometry_type
    text source_table
    uuid source_id
    jsonb geometry
    jsonb properties
    text layer_name
    timestamptz created_at
    %% source_table/source_id = polymorphic trace to runtime row
  }

  bim_project_files {
    uuid id PK
    uuid project_id FK
    text file_name
    text file_path
    text content_type
    bigint file_size_bytes
    text storage_key
    timestamptz created_at
  }

  bim_exports {
    uuid id PK
    uuid project_id FK
    uuid design_run_id FK
    text format
    text file_path
    bigint file_size_bytes
    jsonb metadata
    timestamptz exported_at
  }

  bim_document_chunks {
    uuid id PK
    uuid project_id FK
    text chunk_text
    vector embedding
    jsonb metadata
    timestamptz created_at
  }

  bim_conversations {
    uuid id PK
    uuid project_id FK
    int conversation_no
    text title
    timestamptz created_at
  }

  bim_messages {
    uuid id PK
    uuid conversation_id FK
    uuid author_id FK
    text role
    text content
    jsonb metadata
    timestamptz created_at
  }

  bim_message_attachments {
    uuid id PK
    uuid message_id FK
    text file_name
    text file_path
    text content_type
    bigint file_size_bytes
  }

  %% ── audit schema ──
  audit_audit_events {
    uuid id PK
    uuid project_id FK
    uuid actor_user_id FK
    text event_type
    text entity_type
    uuid entity_id
    jsonb before_json
    jsonb after_json
    jsonb metadata
    inet ip_address
    text user_agent
    timestamptz created_at
    %% APPEND-ONLY — no UPDATE, DELETE, TRUNCATE
  }

  audit_liability_events {
    uuid id PK
    uuid project_id FK
    uuid design_run_id FK
    uuid user_id FK
    text event_type
    text disclaimer_version
    jsonb content_snapshot
    timestamptz accepted_at
    inet ip_address
    text user_agent
    timestamptz created_at
    %% APPEND-ONLY — no UPDATE, DELETE, TRUNCATE
  }
```

## Phase / Wave Mapping (Reconciled with BIM_DB_RECONCILED.md)

| Wave | Phase | Tables Created | Canonical Ref |
|------|-------|---------------|---------------|
| **Wave 0** | Schema Bootstrap + Auth + Audit | Schemas: `bim`, `admin`, `audit` | Reconciled §Wave 0 |
| | | `admin.users`, `admin.auth_sessions`, `admin.roles`, `admin.user_roles` | |
| | | `audit.audit_events`, `audit.liability_events` | |
| | | DB functions: `set_updated_at()`, `log_audit_event()`, `record_liability_event()` | |
| **Wave 1** | Spec Compiler MVP | `bim.projects`, `bim.project_members`, `bim.project_specs` | Reconciled §Wave 1 |
| | | `bim.floors`, `bim.rooms`, `bim.room_elements` | |
| | | `bim.assumptions`, `bim.missing_inputs` | |
| | | `bim.conversations`, `bim.messages`, `bim.message_attachments` | |
| | | `bim.catalog_entries` \* | |
| **Wave 2** | Discipline Inputs | `bim.electrical_loads`, `bim.electrical_circuits`, `bim.electrical_circuit_loads` | Reconciled §Wave 2 |
| | | `bim.plumbing_fixtures`, `bim.plumbing_segments` | |
| | | `bim.structural_elements`, `bim.solar_components` | |
| **Wave 3** | Run / Results / BOQ | `bim.design_runs`, `bim.calc_results`, `bim.design_artifacts` | Reconciled §Wave 3 |
| | | `bim.standard_profiles`, `bim.validation_rules`, `bim.validation_results` | |
| | | `bim.boq_items`, `bim.quantity_traces` | |
| | | `bim.price_books`, `bim.price_book_items` \* | |
| **Wave 4** | Drawing / Export / Files | `bim.drawing_layers`, `bim.drawing_objects` | Reconciled §Wave 4 |
| | | `bim.project_files`, `bim.exports`, `bim.document_chunks` | |
| | | `admin.security_events`, `admin.user_consents` | |

> **Note:** `audit.audit_events` and `audit.liability_events` are created in Wave 0 but expanded in Wave 4 when export/liability workflows are implemented. Catalog and price data are global reference data, not project-owned.
>
> \* Wave assignment inferred — `BIM_DB_RECONCILED.md` does not explicitly assign catalog/price to a wave number. Catalog/type baseline data (`catalog_entries`) fits Wave 1 (conceptual baseline); price books belong with BOQ/run pipeline in Wave 3 (price-snapshotted computation).

## Source-of-Truth Rules

| Entity | Source of Truth | Stored In |
|--------|----------------|-----------|
| Project specification | Versioned `bim.project_specs` | `bim.project_specs` |
| Room definition | `bim.rooms` table | `bim.rooms` |
| Discipline runtime data | Per-discipline tables (room-anchored) | `bim.electrical_loads`, `bim.plumbing_fixtures`, etc. |
| Calculation results | `bim.calc_results` (per design run) | `bim.calc_results` |
| BOQ prices | Snapshotted in `boq_items.price_snapshot` (canonical) and `boq_items.unit_price_thb` (authoritative scalar snapshot) | `bim.boq_items` |
| Catalog data | `bim.catalog_entries` (polymorphic, global) | `bim.catalog_entries` |
| Price book | `bim.price_books` + `bim.price_book_items` | `bim.price_books` |
| Standard profiles | `bim.standard_profiles` (global) | `bim.standard_profiles` |
| Validation results | `bim.validation_results` (per design run) | `bim.validation_results` |
| Drawing objects | `bim.drawing_objects` (per design run) | `bim.drawing_objects` |
| Audit trail | `audit.audit_events` (immutable) | `audit.audit_events` |
| Legal evidence | `audit.liability_events` (immutable) | `audit.liability_events` |

## Design Rules

1. `bim.project_specs` is the compiled source of truth. Chat history is not source of truth (ADR-002).
2. `bim.rooms` is the primary spatial anchor for all discipline runtime data (ADR-011).
3. `bim.design_runs` are immutable after finalize — no UPDATE to its result rows (ADR-005).
4. `audit.*` is append-only — no UPDATE, DELETE, or TRUNCATE (ADR-008).
5. Polymorphic trace columns (`source_table`, `source_id`) require application-layer allow-lists (ADR-004).
6. JSONB is allowed for catalog/reference data, canonical snapshots (audit/legal/design_run/BOQ/calc/validation/drawing), result payloads, geometry data, and price snapshots where ADR-approved. Runtime discipline source rows remain strictly relational (ADR-003, ADR-012, ADR-006). Some runtime tables have a `%% UNRESOLVED` note — a Phase B SQL discussion will determine whether metadata JSONB is acceptable on runtime rows (per ADR-012 deferral).
7. Catalog entries, price books, and standard profiles are **global reference data** — not project-owned children.
8. `assumptions` and `missing_inputs` attach to `project_specs` (the versioned source of truth), not to `projects` directly (ADR-002).
9. `drawing_objects` and `exports` are children of `design_runs` — never orphaned at the project level (ADR-005, Reconciled §G).
10. `catalog_entries`, `price_books`, and `standard_profiles` do **not** have a project FK — they are global reference/lookup data shared across projects.

## Index / Constraint Notes

- `admin.users.email` unique
- `admin.roles.code` unique
- `admin.user_roles (user_id, role_id)` unique
- `bim.projects (owner_id, code)` indexed
- `bim.project_specs (project_id, version)` unique
- `bim.catalog_entries.code` unique
- `bim.catalog_entries (kind, code)` indexed
- `bim.conversations (project_id, conversation_no)` unique
- `bim.design_runs (project_id, created_at)` indexed
- `bim.rooms (floor_id, room_code)` indexed
- `bim.calc_results (design_run_id, discipline)` indexed
- `bim.calc_results (source_table, source_id)` indexed (polymorphic trace)
- `bim.validation_results (design_run_id)` indexed
- `bim.boq_items (design_run_id)` indexed
- `bim.drawing_objects (design_run_id)` indexed

## Polymorphic Trace Coverage

The following tables use `source_table` + `source_id` for polymorphic traceability back to originating runtime rows:

| Table | source_table Values (Allow-List) | source_id References |
|-------|----------------------------------|---------------------|
| `bim.calc_results` | `electrical_loads`, `electrical_circuits`, `plumbing_fixtures`, `plumbing_segments`, `structural_elements`, `solar_components`, `room_elements` | UUID of row in the referenced table |
| `bim.validation_results` | Same set as `calc_results` + `calc_results` (validation of results) | UUID of row in the referenced table |
| `bim.boq_items` | `calc_results`, `electrical_loads`, `electrical_circuits`, `plumbing_fixtures`, `plumbing_segments`, `structural_elements`, `solar_components`, `room_elements` | UUID of row in the referenced table |
| `bim.drawing_objects` | `electrical_loads`, `electrical_circuits`, `plumbing_fixtures`, `plumbing_segments`, `structural_elements`, `solar_components`, `room_elements`, `calc_results`, `design_artifacts` | UUID of row in the referenced table |

**Design rule:** All writes to these tables MUST validate `source_table` against the application-layer allow-list (Python enum or constant module). No FK is enforced at the DB level due to the polymorphic nature (ADR-004).

## Anti-Patterns to Avoid

| Anti-Pattern | Why | Instead |
|-------------|-----|---------|
| Generic mixed-discipline runtime table | Data pollution, no meaningful constraints | Per-discipline tables (ADR-003) |
| Treating chat/messages as source of truth | Unversioned, unverifiable | `project_specs` versioned rows (ADR-002) |
| Mutable finalized runs/results | Loss of audit trail, broken exports | Immutable design runs (ADR-005) |
| JSONB for runtime discipline entities | No type safety, no constraints | Relational typed columns (ADR-003) |
| Catalog as project-owned child | Global data duplicated per project | Global `catalog_entries` with no project FK (ADR-012) |
| Price book as project-owned child | Inflates project scope | Global `price_books` with no project FK |
| Drawing objects as project-direct child | Orphaned from design run source | Child of `design_runs` (ADR-005) |
| Assumptions/missing_inputs as project-direct child | Loses spec-version context | Attach to `project_specs` (ADR-002) |
| Hidden FK behavior for polymorphic columns | Phantom references, no validation | Application-layer allow-list (ADR-004) |

## Tables Not Backed by Canonical Docs

The following tables appeared in the previous ERD draft but are **not** present in the canonical `BIM_DB_RECONCILED.md` or any accepted ADR. They are excluded from this diagram pending canonical justification:

| Previous Table | Reason for Exclusion |
|----------------|---------------------|
| `bim.ai_request_log` | Not in reconciled docs; speculative Wave 5. Do not add until canonical docs define AI governance. |
| `bim.ai_token_usage` | Same as above — speculative cost tracking. |
| `bim.edit_governance_decisions` | Not in reconciled docs; governance mechanism not yet defined. |
| `bim.edit_quota_state` | Not in reconciled docs; quota system not yet defined. |
| `bim.object_locks` | Not in reconciled docs; concurrency/locking strategy not yet designed. |
| `bim.comments` | Not in reconciled docs; conversations/messages cover discussion needs. |
| `bim.project_invitations` | Not in reconciled docs; invitation flow not yet designed — `project_members` covers membership. |

If these tables are justified by future canonical documents, they should be added with clear canonical references.

## Change Summary (vs. Previous ERD Draft)

1. **Schema prefix normalization** — All tables now use canonical three-part names (`admin.users`, `bim.projects`, `audit.audit_events`) per ADR-009.
2. **Added canonical tables** — `admin.security_events`, `admin.user_consents`, `bim.room_elements`, `bim.design_artifacts`, `bim.drawing_layers`, `bim.project_files`, `bim.validation_results` (was missing from Mermaid).
3. **Fixed catalog/price/profile ownership** — `bim.catalog_entries`, `bim.price_books`, `bim.standard_profiles` no longer have `project_id` FK. They are global reference data per ADR-012 and Reconciled §F.
4. **Fixed `assumptions`/`missing_inputs` attach point** — Now children of `bim.project_specs` (the versioned SoT), not `bim.projects` (per ADR-002 §Implementation Notes and Reconciled §C).
5. **Fixed `drawing_objects` parent** — Now children of `bim.design_runs` per ADR-005 and Reconciled §G ("never orphaned").
6. **Fixed audit schema relationships** — `audit.audit_events` links to `admin.users` (actor) and `bim.projects`; `audit.liability_events` links to `admin.users`, `bim.projects`, and `bim.design_runs` (per ADR-008).
7. **Added polymorphic trace notes** — Explicit documentation of `source_table`/`source_id` coverage across `calc_results`, `validation_results`, `boq_items`, and `drawing_objects` (per ADR-004).
8. **Added missing `validation_results`** — Was referenced in phase mapping but absent from Mermaid diagram. Now present with `source_table`/`source_id` polymorphic trace columns.
9. **Naming alignment** — `version` (not `version_no`) per ADR-002; consistent `created_at`/`updated_at` naming; discipline table names match ADR-003.
10. **Phase/Wave mapping reconciled** — Aligned with BIM_DB_RECONCILED.md waves. Audit tables appear in Wave 0 (schema) and Wave 4 (liability workflows). Catalog/price in Wave 2. `design_artifacts` in Wave 3.
11. **Removed non-canonical tables** — `bim.ai_request_log`, `bim.ai_token_usage`, `bim.edit_governance_decisions`, `bim.edit_quota_state`, `bim.object_locks`, `bim.comments`, `bim.project_invitations` excluded until justified by canonical docs.
12. **Added columns to `bim.rooms`** — `room_type`, `width_m`, `length_m`, `sort_order` per ADR-011 §Implementation Notes.
13. **Added `admin.security_events` and `admin.user_consents`** — Per Reconciled §A (present in raw_summary, acknowledged in canonical).
14. **Added `bim.design_artifacts`** — Per Reconciled §E and Wave 3 — intermediate artifacts like SLD JSON, pipe graphs.
15. **Naming drift fix — `bim.rooms.room_name` → `name`** per ADR-011 Implementation Notes (which uses `name`, not `room_name`). Added missing `updated_at` to `bim.rooms` per same ADR.
16. **Added denormalized `floor_id`** to all discipline runtime tables (`electrical_loads`, `electrical_circuits`, `plumbing_fixtures`, `plumbing_segments`, `structural_elements`, `solar_components`) and `calc_results` per ADR-011 §Negative/Neutral.
17. **Removed JSONB from runtime tables** — Removed `jsonb specs` from `electrical_loads`, `plumbing_fixtures`, `structural_elements`, `solar_components` and `jsonb properties` from `room_elements`. Replaced with `%% UNRESOLVED` notes deferring the final decision on runtime metadata JSONB to Phase B SQL discussion (ADR-012).
18. **Wave mapping fix** — `catalog_entries` moved to Wave 1 (conceptual baseline), `price_books`/`price_book_items` moved to Wave 3 (BOQ/run pipeline). Added footnote explaining inference from BIM_DB_RECONCILED.md silence on wave assignment.
19. **BOQ wording fix** — `unit_price_thb` changed from "display convenience" to "authoritative scalar snapshot" per ADR-006.
20. **Polymorphic allow-list fix** — Removed "plus self-referencing for cross-calc" from `calc_results` source_table allow-list; ADR-004 does not explicitly endorse self-referencing.

## Related Documents

- [BIM_DB_RECONCILED.md](BIM_DB_RECONCILED.md) — Canonical schema direction (primary reference)
- [BIM_DB_RATIONALE.md](BIM_DB_RATIONALE.md) — Design rationale for all major decisions
- [ADR-002: Project Spec Source of Truth](../adr/ADR-002-project-spec-source-of-truth.md)
- [ADR-003: Discipline-Separated Runtime Tables](../adr/ADR-003-discipline-runtime-tables.md)
- [ADR-004: Polymorphic Result Trace](../adr/ADR-004-polymorphic-result-trace.md)
- [ADR-005: Immutable Design Runs](../adr/ADR-005-immutable-design-runs.md)
- [ADR-006: BOQ Price Snapshots](../adr/ADR-006-boq-price-snapshots.md)
- [ADR-008: Append-Only Audit/Liability](../adr/ADR-008-append-only-audit-liability.md)
- [ADR-009: Schema Namespaces](../adr/ADR-009-schema-namespaces.md)
- [ADR-011: Room as Primary BIM Unit](../adr/ADR-011-room-as-primary-bim-unit.md)
- [ADR-012: Catalog Polymorphism JSONB](../adr/ADR-012-catalog-polymorphism-jsonb.md)
