# Roadmap — SCAFFOLD Thai Residential BIM Platform

> Recommended phases based on ingested docs and dependency analysis.
> Phases build on each other — each produces working artifacts that unblock the next.

---

## Recommended Phase Order

### Phase 0: GSD / Second Brain Bootstrap (Current)

**Status:** IN PROGRESS

**Goal:** Establish `.planning/` structure from source docs, create handoff infrastructure, document locked decisions and open questions.

**Deliverables:**
- `.planning/PROJECT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`
- `.planning/INGEST-CONFLICTS.md`
- `.planning/intel/*.md` (synthesis, decisions, requirements, constraints, context)
- `bridge/latest-handoff.json`

**Depends on:** Nothing

---

### Phase 1: Neon DB Wave 0 Foundation

**Goal:** Create foundational PostgreSQL schemas (`bim`, `admin`, `audit`), admin/auth tables, audit/legal infrastructure, and utility functions.

**Tables to create:**
- `admin.users`, `admin.auth_sessions`, `admin.roles`, `admin.user_roles`
- `audit.audit_events`, `audit.liability_events`
- Functions: `set_updated_at()`, `log_audit_event()`, `record_liability_event()`

**NOT in scope:** No product/BIM tables yet. No seed data yet.

**Addresses issues from Phase B Brief:** Migration ordering, Alembic config, naming conventions, extension setup.

**Depends on:** Phase 0 (GSD bootstrap), Neon project access, Alembic initialization discussion.

---

### Phase 2: Price & Catalog Research Model/Spec

**Goal:** Define the research model and specification for how prices and catalogs are structured *before* writing seed data. This phase defers to the owner's question about "ราคากลาง" (central/reference price) and defines:

- Source metadata schema for `price_books` / `price_book_items`
- Verification workflow for prices (how is a price "verified"?)
- Confidence/status tracking for price data
- Effective date range policies
- Catalog `kind` enumeration (25+ kinds across 4 disciplines)
- Price seed source policy: seed data is informational, NOT legal-authoritative until verified

**Approach:**
1. Document the research/price model (a short SPEC or markdown doc in `src/docs/`)
2. Owner reviews and approves the model
3. Model becomes the contract for Phase 3 seed scripts

**Depends on:** Phase 1 (schemas exist to host price_books/catalog tables)

**Key recommendation:** Price seed should NOT be legal-authoritative until verified and source-tracked. The `price_book_items` table captures source metadata, but the BOQ snapshot (Phase 6) is what freezes prices for contracts.

---

### Phase 3: Catalog / Price Seed Pipeline

**Goal:** After the research model is approved, write idempotent seed scripts for catalog and price data.

**Scope:**
- `bim.catalog_entries` seed (~250 rows across 25+ kinds from v2 Appendix B + BIM_DB_DESIGN.md)
- `bim.price_books` seed (initial 2026-Q2 price book)
- `bim.price_book_items` seed (prices per catalog entry)
- `bim.standard_profiles` seed (TH_RESIDENTIAL_2026 profile)
- `admin.roles` seed (owner, engineer, contractor)
- 47 default values for `bim.assumptions` seed
- Seed scripts in `src/database/seeds/`, idempotent (INSERT ... ON CONFLICT)

**Depends on:** Phase 2 (research model approved), Phase 1 (schemas exist)

---

### Phase 4: BIM Core Project/Spec/Room Model

**Goal:** Wave 1 tables — project creation, spec versioning, room schedule, assumptions, missing inputs.

**Tables:** `bim.projects`, `bim.project_members`, `bim.floors`, `bim.rooms`, `bim.room_elements`, `bim.project_specs`, `bim.assumptions`, `bim.missing_inputs`, `bim.conversations`, `bim.messages`, `bim.message_attachments`

**Deliverables:**
- Alembic migration for Wave 1 tables
- SQLAlchemy model classes
- Basic CRUD services for project/room/element
- Golden Test Case input ("บ้าน 2 ชั้น 3 ห้องนอน") integration test

**Depends on:** Phase 1 (foundation), Phase 3 (catalog seed)

---

### Phase 5: Discipline Runtime Tables

**Goal:** Wave 2 tables — per-discipline runtime data for Electrical, Sanitary, Civil.

**Tables:** `bim.electrical_loads`, `bim.electrical_circuits`, `bim.electrical_circuit_loads`, `bim.plumbing_fixtures`, `bim.plumbing_segments`, `bim.structural_elements`, `bim.solar_components`

**Addresses U01 (geometry strategy):** Must be resolved before or during this phase since runtime data may reference room geometry.

**Depends on:** Phase 4 (rooms/elements exist)

---

### Phase 6: Design Runs / Results / BOQ Snapshotting

**Goal:** Wave 3 tables — calculation pipeline with immutable results and price-frozen BOQ.

**Tables:** `bim.design_runs`, `bim.calc_results`, `bim.design_artifacts`, `bim.validation_rules`, `bim.validation_results`, `bim.boq_items`, `bim.quantity_traces`, `bim.price_books`, `bim.price_book_items` (reference tables created earlier, but wired here)

**BOQ snapshot freezes price at design_run time per ADR-006.**

**Depends on:** Phase 3 (catalog/price seed), Phase 4 (spec/rooms), Phase 5 (discipline runtime)

---

### Phase 7: UI / AI Integration and Governance

**Goal:** Frontend implementation (React 18 + Zustand + Konva.js) integrated with backend services. AI 4-tier architecture operational.

**Sub-phases:**
- 7a: Brief Mode (chat → structured spec)
- 7b: Canvas 2D (object-oriented editing)
- 7c: Canvas 3D (Three.js)
- 7d: Engineer Review / Schedule View
- 7e: AI Tier integration (NLP Extractor, Co-Pilot, RAG, Governance Layer with Token Quotas)
- 7f: Document Center (lazy generation with QR/watermark)

**AI integration proper:**
- Tier 1: Gemini Flash-Lite for Thai NLP extraction
- Tier 2: Claude Sonnet / Gemini Pro for engineering reasoning
- Tier 3: pgvector RAG with agentic orchestration
- Tier 4: Rule-based governance layer (pre-validate edits, check quotas, estimate costs)

**Depends on:** Phase 4–6 (backend services and data model)

---

### Phase 8: Validation, Audit, UAT, Performance

**Goal:** Wave 4 tables (drawing/export/files/RAG), validation engine, audit governance hardening, performance optimization, pre-launch UAT.

**Scope:**
- `bim.drawing_layers`, `bim.drawing_objects`, `bim.project_files`, `bim.exports`, `bim.document_chunks`
- Validation engine deterministic rules (pass/fail, warnings)
- Cross-discipline clash detection
- Engineer sign-off with liability transfer
- Error handling per Appendix v2.1 K
- Observability dashboard
- Golden Test Case e2e verification

**Depends on:** Phase 6 (BOQ/results), Phase 7 (UI/AI)

---

## Answer to Owner's Neon/ราคากลาง Question

| Question | Answer |
|----------|--------|
| **Neon first?** | Yes — Phase 1 creates Neon schemas and admin/audit foundation. No product tables until Phase 4. |
| **ราคากลาง seeding?** | Phase 2 (research model) defines *how* prices are structured, source-tracked, and verified. Phase 3 writes actual seed scripts. Prices are NOT legal-authoritative until verified and source metadata is complete. |
| **Why not seed immediately?** | Price data without a research model risks needing schema changes later. Defining the verification workflow and source metadata contract first is cheaper than migrating seed data. |
| **When do prices become "frozen"?** | BOQ snapshots at design run time (Phase 6). Price book updates after that point do NOT retroactively change completed project BOQs. |

## Key Cross-Cutting Recommendation

**Price seed should NOT be legal-authoritative until verified and source-tracked.** The `price_book_items` table must include source metadata (provenance, confidence/status, effective date range) from Phase 2. The BOQ snapshot mechanism (ADR-006) freezes prices at contract/bid time, providing the legal and audit boundary.
