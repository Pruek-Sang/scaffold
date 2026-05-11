# 🏛️ SCAFFOLD BIM-Native — Production Handoff v2

> **Master Handoff Document — supersedes v1**
> Reconciles with: `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` (deepseek-coder)
> Addresses 5 critical constraints flagged by นายท่าน:
> 1. Definitive DB Architecture & AI Modality
> 2. Backend Architecture & Document Operations
> 3. Core AI Value Proposition (beyond chatbot)
> 4. System Wiring & Execution Flows
> 5. Engineering Edit Scope & Strict Cost/Token Control

---

## 📋 Document Metadata

| Field | Value |
|---|---|
| **Document Type** | Production Handoff (v2 — supersedes v1) |
| **Project** | SCAFFOLD — Thai Residential BIM Platform |
| **Author (AI)** | Omnia (Claude Opus 4.7) |
| **Date** | 2026-05-02 |
| **Status** | Definitive — Implementation Ready (subject to D01–D14 resolution) |
| **Predecessor** | `SCAFFOLD_BIM_NATIVE_HANDOFF.md` (Omnia v1), `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` (deepseek), Mozart codebase |
| **Successor** | SQL Discussion Output → Wave 0 Migration → Wave 1+ |
| **Target Audience** | Cipher (orchestrator), DeepSeek (implementer), Claude Opus (review), Owner (นายท่าน) |
| **Owner** | "นายท่าน" (Project Owner) |

---

## 🎯 Reconciliation Notice (สิ่งที่เปลี่ยนจาก v1)

| Topic | v1 Status | v2 Status | Reason |
|---|---|---|---|
| DB schema concrete | TypeScript only | **PostgreSQL multi-schema** (bim/admin/audit) | DB Handoff supersedes; ADR-001 to ADR-012 |
| Property\<T\> in-row | Embedded in Wall/Door | **Separate `bim.assumptions` table** | D14: avoid column explosion |
| Document storage | "Lazy generation only" | **Lazy + content-hash cache + R2/S3 metadata** | Production reality: must persist for legal trail |
| AI role | "extract / explain / suggest" | **4 Tiers: NLP / Co-Pilot / RAG / Governance** | Constraint #3: explicit value beyond chat |
| Edit model | "User edits Canvas freely" | **Tiered Edit System with Token Quotas** | Constraint #5: prevent API cost overrun |
| Backend stack | "FastAPI" (mentioned only) | **FastAPI + Service Layer + Event Bus + Worker pool** | Constraint #2: full backend spec |
| Wiring diagrams | Conceptual layers | **Sequence diagrams + state machines** | Constraint #4: explicit programmatic wiring |
| Default audience | Owner-first | **Engineer-first baseline; Owner = restricted mode** | Constraint #5: cost control rationale |

---

## 🧭 Document Structure

```
Part A — Foreword & Reconciliation                  (this section)
Part B — Definitive Architecture (constraint #1, #2)
Part C — AI Value Proposition (constraint #3)
Part D — System Wiring & Execution Flows (constraint #4)
Part E — Document Operations & Export Pipeline (constraint #2)
Part F — Edit Governance & Cost Control (constraint #5)
Part G — Implementation Roadmap (final)
Part H — Critical Rules & Anti-Patterns
Part I — Open Decisions
Part J — AI-to-AI Handoff Protocol
```

---

# Part B — Definitive Architecture

## B.1 Top-Level System Map

```
┌────────────────────────────────────────────────────────────────────┐
│                       CLIENT (Browser/Tablet)                      │
│  ┌──────────┬──────────┬──────────┬──────────┬───────────────────┐ │
│  │ Brief    │ Canvas   │ Schedule │ Engineer │ Document Center   │ │
│  │ (Chat)   │ (2D/3D)  │ (Table)  │ Review   │ (Generate/Down.)  │ │
│  └────┬─────┴────┬─────┴────┬─────┴────┬─────┴─────┬─────────────┘ │
│       │ WebSocket(model events) + REST(commands)                    │
└───────┼──────────┼──────────┼──────────┼───────────┼────────────────┘
        ▼          ▼          ▼          ▼           ▼
┌────────────────────────────────────────────────────────────────────┐
│                  API GATEWAY (FastAPI)                             │
│   Auth · RBAC · Rate Limit · Token Quota · Request Logging         │
└────┬──────────────────────────────────────────────────────┬────────┘
     │                                                      │
     ▼                                                      ▼
┌─────────────────────────────────┐   ┌────────────────────────────────┐
│  COMMAND SERVICES (Sync)        │   │  AI SERVICES (Async/Streaming) │
│  • ProjectService               │   │  • Tier 1: NLP Extractor       │
│  • SpecCompiler                 │   │  • Tier 2: Engineering Co-Pilot│
│  • CanvasEditService            │   │  • Tier 3: RAG Retrieval       │
│  • TypeCatalogService           │   │  • Tier 4: Governance Layer    │
│  • ValidationService            │   │       (Cost/Edit Gatekeeper)   │
│  • PermissionService            │   └────────────┬───────────────────┘
└────────────┬────────────────────┘                │
             │                                     │
             ▼                                     ▼
┌────────────────────────────────────────────────────────────────────┐
│                      EVENT BUS (Redis Streams)                     │
│   object.created / object.moved / type.changed / spec.upgraded     │
└────┬──────────────┬──────────────┬─────────────────┬───────────────┘
     ▼              ▼              ▼                 ▼
┌─────────┐  ┌─────────────┐  ┌──────────┐  ┌─────────────────────┐
│ Calc    │  │ Cross-Disc  │  │ Document │  │ Audit Log Worker    │
│ Workers │  │ Sync Worker │  │ Generator│  │ (append-only)       │
│(Mozart++)│ │             │  │ Worker   │  │                     │
└────┬────┘  └─────┬───────┘  └─────┬────┘  └──────────┬──────────┘
     │            │                 │                  │
     ▼            ▼                 ▼                  ▼
┌────────────────────────────────────────────────────────────────────┐
│                      DATA LAYER                                    │
│  ┌──────────────────┐  ┌──────────┐  ┌──────────┐  ┌────────────┐  │
│  │ PostgreSQL       │  │ Redis    │  │ R2/S3    │  │ Vector DB  │  │
│  │ (Neon)           │  │ (Cache)  │  │ (Files)  │  │ (RAG)      │  │
│  │ schemas:         │  │          │  │          │  │ pgvector   │  │
│  │  · bim           │  │ · session│  │ · PDF    │  │ standard,  │  │
│  │  · admin         │  │ · queue  │  │ · DXF    │  │ examples,  │  │
│  │  · audit         │  │ · cache  │  │ · IFC    │  │ catalogs   │  │
│  └──────────────────┘  └──────────┘  └──────────┘  └────────────┘  │
└────────────────────────────────────────────────────────────────────┘
```

## B.2 Database Architecture (Definitive)

### Per DB Handoff (deepseek) — Adopted Verbatim

The DB design is **fully reconciled** with `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md`. The following are binding in v2:

**Schema Namespaces:**
- `admin` — users, auth_sessions, roles, user_roles, security_events, user_consents
- `audit` — audit_events, liability_events (append-only)
- `bim` — all project/BIM/catalog/runtime/result/export/RAG tables

**Wave Ordering (locked):**
- **Wave 0** — Admin + Audit Foundation (6 tables + 3 functions)
- **Wave 1** — Spec Compiler Core (12 tables, LOD 100–200)
- **Wave 2** — Discipline Runtime (7 tables)
- **Wave 3** — Run / Results / BOQ (10 tables)
- **Wave 4** — Drawing / Export / Files / RAG (5 tables)
- **Wave 5** — AI Governance + Cost Tracking (NEW; see Part F)

**Critical Adoption Points:**
1. PostgreSQL relational-first (not JSONB blobs)
2. Neon as primary DB (serverless + pgvector)
3. Room as primary BIM unit (every discipline row traces to `bim.rooms.id`)
4. `bim.project_specs` is source of truth (NOT chat messages)
5. Immutable `bim.design_runs` (new row per calculation)
6. Append-only `audit.*` tables (service-layer logging, ADR-008)
7. Catalog JSONB only for reference data (`bim.catalog_entries.data`)
8. Per-discipline runtime tables (typed columns)
9. Formulas in Python, profiles in DB (`bim.standard_profiles`)
10. BOQ price snapshotting (`bim.boq_items.price_snapshot`)

### Wave 5 Addition: AI Governance Tables

To address Constraint #5 (cost control), add the following tables in a new Wave 5:

| Table | Schema | Purpose |
|---|---|---|
| `ai_token_usage` | bim | Per-user, per-project token consumption log (append-only) |
| `ai_quotas` | admin | Quota policies per role (daily/monthly/per-project caps) |
| `ai_request_log` | bim | Every AI invocation: input hash, output hash, model, cost, decision |
| `edit_governance_decisions` | bim | Governance Tier 4 decisions: allow/throttle/reject + reason |
| `edit_quota_state` | bim | Per-user-per-project edit count (resets per window) |

These are addressed in detail in Part F.

### Database Decision Lock-In

The 14 decisions in DB Handoff Part 7 are inherited. v2 declares the following **non-negotiable**:

| Decision | v2 Status | Rationale |
|---|---|---|
| D04 (UUID PK) | ✅ LOCKED | gen_random_uuid() — already final |
| D05 (TIMESTAMPTZ) | ✅ LOCKED — promote to CRITICAL | Audit/legal demands timezone awareness |
| D07 (FK ON DELETE) | ✅ LOCKED — see B.2.1 below | Per-relationship policy needs explicit table |
| D09 (Geometry) | 🔴 OWNER DECISION REQUIRED | See Part I; recommend defer (option 1) for MVP |
| D10 (Audit triggers) | ✅ LOCKED | Service-layer only; no DB triggers for audit |
| D11 (RLS) | ✅ LOCKED | RLS ON for `admin.users`/`admin.auth_sessions`; RLS OFF for audit (app-enforced) |

### B.2.1 FK Policy Lock-In Table

This table fixes the FK ON DELETE policy ambiguity per D07 to prevent future schema refactoring:

| Parent | Child | ON DELETE | Rationale |
|---|---|---|---|
| admin.users | admin.auth_sessions | CASCADE | Sessions are user-owned ephemeral data |
| admin.users | admin.user_roles | CASCADE | Role grants vanish with user |
| admin.roles | admin.user_roles | RESTRICT | Cannot delete a role still in use |
| admin.users | bim.projects (owner_id) | RESTRICT | Cannot delete user owning projects |
| bim.projects | bim.project_specs | CASCADE | Specs are project-owned |
| bim.projects | bim.floors | CASCADE | Floors are project-owned |
| bim.floors | bim.rooms | CASCADE | Rooms are floor-owned |
| bim.rooms | bim.room_elements | CASCADE | Elements are room-owned |
| bim.rooms | bim.electrical_loads | CASCADE | Loads are room-owned |
| bim.rooms | bim.plumbing_fixtures | CASCADE | Fixtures are room-owned |
| bim.rooms | bim.structural_elements | CASCADE | Structural elements are room-owned |
| bim.design_runs | bim.calc_results | CASCADE | Results are run-owned |
| bim.design_runs | bim.validation_results | CASCADE | Validation results are run-owned |
| bim.design_runs | bim.boq_items | CASCADE | BOQ items belong to a run |
| bim.catalog_entries | bim.room_elements (type_code) | RESTRICT | Cannot delete catalog still in use |
| bim.catalog_entries | bim.price_book_items | RESTRICT | Cannot delete priced catalog |
| bim.standard_profiles | bim.validation_rules | CASCADE | Rules belong to profile |
| bim.standard_profiles | bim.design_runs (profile_id) | RESTRICT | Cannot delete profile used by run |
| audit.* | (any) | NEVER (immutable) | Append-only |

**Locking this table eliminates the FK ambiguity that would otherwise cause schema refactor in Wave 2-3.**

## B.3 Backend Architecture

### B.3.1 Stack (Locked)

| Layer | Technology | Rationale |
|---|---|---|
| API Gateway | FastAPI 0.110+ | Mozart already uses FastAPI; team familiarity |
| ORM | SQLAlchemy 2.0 (async) + asyncpg | Async-first, type-safe |
| Migration | Alembic | Standard with SQLAlchemy |
| Event Bus | Redis Streams | Already in stack; durable; replayable |
| Background Workers | Celery (existing) OR arq (lighter) | TBD — owner decision |
| Cache | Redis | Same instance as event bus |
| File Storage | Cloudflare R2 (S3-compatible) | Cheaper egress than S3 |
| Vector DB | pgvector (in Neon) | No extra service; ADR-001 |
| Auth | Custom JWT (RS256) — backed by `admin.auth_sessions` | Avoid Supabase lock-in this time |

### B.3.2 Service Boundaries

**Command Services (Synchronous, Same-Request):**

```
ProjectService
  ├─ create_project(owner_id, brief_text) → Project
  ├─ get_project(project_id, requestor_id) → Project (RBAC-filtered)
  ├─ list_projects(user_id) → List[ProjectSummary]
  └─ archive_project(project_id, actor_id)

SpecCompiler
  ├─ compile_brief_to_spec(text) → DraftSpec        # NLP-driven
  ├─ promote_lod(spec_id, target_lod) → SpecVersion # rule-driven
  ├─ apply_user_overrides(spec_id, overrides) → SpecVersion
  └─ snapshot_spec(spec_id) → ImmutableSpecVersion

CanvasEditService
  ├─ click_object(object_id) → PropertyPanel
  ├─ move_object(object_id, position) → UpdateResult  # passes through Governance
  ├─ change_type(object_id, new_type_code) → UpdateResult
  ├─ insert_object(parent_id, object_spec) → UpdateResult
  └─ delete_object(object_id) → UpdateResult

TypeCatalogService
  ├─ list_types(kind, applicable_for) → List[CatalogEntry]
  ├─ get_type(type_code) → CatalogEntry
  └─ resolve_defaults(type_code) → Dict[property_name, value]

ValidationService
  ├─ validate_model(spec_id) → ValidationReport
  ├─ run_rule(rule_code, spec_id) → ValidationResult
  └─ get_active_warnings(project_id) → List[Warning]

PermissionService
  ├─ can(user_id, action, resource) → bool
  ├─ filter_view(user_id, view_data) → FilteredView
  └─ enforce_or_403(user_id, action, resource)
```

**AI Services (Async / Streaming):**

```
NlpExtractor (Tier 1)
  └─ extract(text, schema) → ExtractedFields  # Mozart's existing capability

EngineeringCoPilot (Tier 2)
  ├─ explain_warning(warning_id) → str
  ├─ suggest_alternative(object_id, constraint) → List[Suggestion]
  └─ answer_question(project_id, question) → AnswerWithCitation

RagRetrieval (Tier 3)
  ├─ search_standard(query, profile_code) → List[Citation]
  ├─ search_examples(query) → List[ExampleSnippet]
  └─ rerank(results, context) → List[Result]

GovernanceLayer (Tier 4)
  ├─ pre_validate_edit(user_id, edit_request) → GovernanceDecision
  ├─ estimate_cost(operation) → CostEstimate
  └─ check_quota(user_id, operation) → QuotaState
```

### B.3.3 Request Flow Patterns

**Pattern 1: Synchronous Command (Canvas Edit)**

```
Client → POST /api/v1/canvas/move
       ↓
APIGateway: AuthN, AuthZ, RateLimit
       ↓
GovernanceLayer.pre_validate_edit()
       ↓ (allow / throttle / reject)
CanvasEditService.move_object()
       ↓
PostgresWrite (transaction):
  · UPDATE bim.room_elements SET position = ...
  · INSERT bim.assumptions (status update)
  · INSERT audit.audit_events
       ↓
EventBus.publish('object.moved')
       ↓
WebSocket → Client (instant UI update)
       ↓
[Async] CrossDisciplineSyncWorker reacts
       ↓
[Async] ValidationWorker re-runs affected rules
       ↓
WebSocket → Client (warning updates)
```

**Pattern 2: Async Document Generation**

```
Client → POST /api/v1/documents/generate?type=load_schedule_xlsx
       ↓
APIGateway → DocumentService.queue_generation()
       ↓
INSERT bim.exports (status='pending', export_id=...)
RedisQueue.push(generation_job)
       ↓
Response 202 Accepted with export_id
       ↓
[Worker pool] DocumentGeneratorWorker picks up:
  · Hash current model state
  · Check cache: cached_export by (model_hash, doc_type)
  · If cache hit → reuse, mark export.status='completed'
  · If cache miss → run generator → upload to R2 → mark completed
  · Emit event: 'document.generated'
       ↓
WebSocket → Client (download URL ready)
```

**Pattern 3: Streaming AI Response (Brief Mode)**

```
Client → WS /api/v1/brief/stream {text: "บ้าน 2 ชั้น..."}
       ↓
GovernanceLayer.pre_validate_edit() — token estimate
       ↓ (allow)
NlpExtractor.extract_streaming(text)
       ↓ (stream chunks back to client)
SpecCompiler.compile_brief_to_spec(extracted)
       ↓
LivePreviewRenderer.render_progressive()
       ↓ (each chunk → WS frame)
Final: snapshot to bim.project_specs (version 1, status='draft')
       ↓
audit.log_audit_event('spec.created')
       ↓
WS close
```

## B.4 Frontend Architecture

| Concern | Choice | Rationale |
|---|---|---|
| Framework | React 18 + TypeScript | Mozart precedent |
| State Management | Zustand (per-page) + React Query (server state) | Lightweight; no Redux ceremony |
| 2D Canvas | Konva.js | Mature, performant, event-driven |
| 3D Canvas | Three.js + react-three-fiber | Industry standard; r3f gives React idioms |
| IFC Loader | web-ifc (WASM) | Faster than ifc.js; client-side parsing |
| Real-time | Native WebSocket (typed via tRPC or custom) | Simpler than Socket.IO |
| UI Components | shadcn/ui + Tailwind | No vendor lock-in; copy-paste components |
| Charts/Tables | TanStack Table + recharts | Schedule View needs powerful tables |

**Frontend ↔ Backend Contract:**

```typescript
// All operations go through typed API client
const api = createScaffoldClient({
  baseUrl: '/api/v1',
  ws: '/ws/v1',
  auth: getJwt(),
});

// Synchronous edit (with governance pre-flight)
const result = await api.canvas.move({
  objectId: '...',
  position: { x, y },
});
// result.status: 'success' | 'throttled' | 'rejected' | 'requires_engineer'

// Subscribe to model changes
api.ws.subscribe('project:abc-123', (event) => {
  if (event.type === 'object.moved') store.updateObject(event.payload);
});
```

---

# Part C — AI Value Proposition (Beyond Chatbot)

## C.1 The Problem with v1

In v1, AI was described as "extract / explain / suggest" — which is indistinguishable from a basic chatbot wrapped around a calculator. **This is wrong positioning** and undersells what SCAFFOLD actually needs from AI.

## C.2 The 4-Tier AI Architecture

SCAFFOLD's AI operates at **four distinct tiers**, each with different cost profiles, latency budgets, and value propositions:

```
┌─────────────────────────────────────────────────────────────┐
│ Tier 1: NLP Frontend                            ~₿0.001/req │
│   Job: Convert Thai text → structured fields                │
│   Model: Gemini 2.5 Flash-Lite (cheap, fast)                │
│   When: Brief Mode, in-canvas natural-language commands     │
│   Value: User doesn't need to learn forms or syntax         │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Tier 2: Engineering Co-Pilot                    ~₿0.05/req  │
│   Job: Reason about engineering trade-offs, explain         │
│         warnings, suggest design alternatives                │
│   Model: Claude Sonnet 4.6 / Gemini 2.5 Pro                 │
│   When: User asks "why is this a warning?" / "what if..."   │
│   Value: Transfers engineering judgment to non-experts;     │
│          accelerates engineer review                         │
│   Constraints: Citations required (RAG-grounded);           │
│                NEVER outputs final calculation values        │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Tier 3: RAG Knowledge Engine                    ~₿0.01/req  │
│   Job: Retrieve relevant standards, code clauses,           │
│         past project examples, manufacturer data             │
│   Model: text-embedding-3-large (or Gemini embedding)       │
│   When: Always invoked before Tier 2 to ground answers      │
│   Value: Answers cite วสท. clause, ACI section,             │
│          มอก. number — auditable, defensible                 │
│   Storage: pgvector in Neon (`bim.document_chunks`)         │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Tier 4: Governance Layer                        ~₿0.001/req │
│   Job: Pre-validate every expensive operation BEFORE        │
│         it consumes tokens / triggers regeneration          │
│   Model: Rule-based (no LLM) + small classifier             │
│   When: Every Canvas edit, every AI request, every export   │
│   Value: Prevents API cost overrun; enforces edit boundaries│
│   Output: GovernanceDecision { allow, throttle, reject,     │
│           batch, suggest_cheaper_alternative }              │
└─────────────────────────────────────────────────────────────┘
```

## C.3 What AI Does NOT Do (Hard Constraints)

This is the inverse of AI value — equally important:

| AI Forbidden Action | Why | Replacement |
|---|---|---|
| Decide if design passes code | Liability + non-determinism | Code-based ValidationEngine + Engineer sign-off |
| Output final structural numbers | Liability | Python calculators only |
| Modify model without governance check | Cost runaway | All AI edits via Tier 4 first |
| Answer engineering Q without citation | Hallucination risk | Tier 2 must cite Tier 3 sources |
| Be the source of truth for any field | Provenance | DB always wins; AI can suggest but not commit |
| Generate documents bypassing watermark logic | Legal | DocumentGenerator owns watermark/QR rules |
| Approve / sign-off any review action | Liability | Engineer human-in-loop required |

## C.4 RAG Pipeline (Tier 3 Detail)

### C.4.1 Knowledge Base Composition

```
bim.document_chunks (pgvector)
├─ source: 'standard_th_residential_2026'
│   chunks: ~500 (วสท. 2001-56, มยผ., มอก. 17, etc.)
├─ source: 'code_examples'
│   chunks: ~200 (annotated past projects)
├─ source: 'catalog_descriptions'
│   chunks: ~250 (every catalog_entry's description)
├─ source: 'edge_cases'
│   chunks: ~80 (combined_edge_cases.md content)
└─ source: 'mozart_qa_history'
    chunks: ~1000 (curated Q&A from Mozart production)
```

### C.4.2 RAG Retrieval Flow

```
User Query: "ทำไม voltage drop ห้องนี้สูง?"
       ↓
1. Query Embedding (Gemini embedding API)
       ↓
2. Vector Search in bim.document_chunks
   WHERE source IN ('standard_th_residential_2026', 'mozart_qa_history')
   ORDER BY embedding <-> query_emb LIMIT 10
       ↓
3. Reranking (cross-encoder, optional)
       ↓
4. Context Window Construction:
   · Top 5 retrieved chunks
   · Object's actual properties from DB
   · Validation rule that fired
   · Active design_run results
       ↓
5. Tier 2 Prompt: "Given [retrieved] and [actual values],
                   explain why this warning fired in 2-3 sentences,
                   citing the standard clause."
       ↓
6. Response with inline citations:
   "Voltage drop is 5.8% which exceeds วสท. 2001-56 §x.x.x
    limit of 5%. The route from MDB to this circuit is 32m
    on 2.5mm² wire."
       ↓
7. audit.log_audit_event('ai.qa.answered', {
      query, retrieved_sources, model, tokens_used
   })
```

### C.4.3 RAG Retrieval Boundary

The RAG layer is **read-only** with respect to BIM data:

- ✅ RAG can read: `bim.document_chunks`, `bim.catalog_entries.description`
- ❌ RAG cannot read: user passwords, other users' projects, raw audit data
- ❌ RAG cannot write: any bim.* table

Enforced by: separate DB role `rag_reader` with SELECT only on whitelisted views.

## C.5 Governance Layer (Tier 4 — The Critical Tier)

This tier is **new in v2** and addresses Constraint #5 (cost control) — see Part F for full design.

The Governance Layer is **rule-based, not LLM-based** to keep its own cost negligible:

```python
class GovernanceLayer:
    """
    Stateless except for Redis quota counters.
    Decision in <50ms.
    Cost per call: zero LLM tokens.
    """
    
    def pre_validate_edit(
        self,
        user_id: UUID,
        project_id: UUID,
        edit_request: EditRequest,
    ) -> GovernanceDecision:
        # Step 1: Check role-level permission
        if not self.permission.can(user_id, edit_request.action, edit_request.resource):
            return GovernanceDecision.REJECT(reason='permission_denied')
        
        # Step 2: Check quota
        quota = self.get_quota_state(user_id, project_id)
        if quota.exhausted:
            return GovernanceDecision.REJECT(
                reason='quota_exhausted',
                resets_at=quota.reset_at,
            )
        
        # Step 3: Estimate cost of operation
        cost = self.estimate_cost(edit_request)
        if cost.estimated_tokens > quota.remaining:
            return GovernanceDecision.THROTTLE(
                reason='would_exhaust_quota',
                suggestion='batch_with_other_edits',
            )
        
        # Step 4: Detect anti-patterns
        if self.is_redundant_edit(user_id, project_id, edit_request):
            return GovernanceDecision.REJECT(
                reason='redundant_edit',
                hint='No effective change vs current state',
            )
        
        # Step 5: Detect runaway patterns (47-iteration scenario)
        velocity = self.compute_edit_velocity(user_id, project_id)
        if velocity.exceeds_threshold:
            return GovernanceDecision.THROTTLE(
                reason='edit_velocity_high',
                hint='Pause 30s; consider Engineer Review',
            )
        
        return GovernanceDecision.ALLOW(
            estimated_cost=cost,
            quota_after=quota.remaining - cost.estimated_tokens,
        )
```

---

# Part D — System Wiring & Execution Flows

## D.1 Site Map → Backend Service Mapping

This table closes the v1 gap where pages were described but not wired to services:

| Page (Site Map) | Frontend Module | Primary Backend Service | Read Sources | Write Targets | AI Tier Used |
|---|---|---|---|---|---|
| 1. Entry / Project List | `pages/projects` | ProjectService | `bim.projects`, `bim.project_members` | none | none |
| 2. Brief Mode | `pages/brief` | SpecCompiler + NlpExtractor | `bim.catalog_entries` | `bim.project_specs`, `bim.assumptions` | Tier 1, Tier 4 |
| 3. The Model | (data layer; no page) | — | — | — | — |
| 4a. Canvas 2D | `pages/canvas/2d` | CanvasEditService | `bim.rooms`, `bim.room_elements`, `bim.electrical_loads`, etc. | same (via service) | Tier 4 (always); Tier 2 (on-ask) |
| 4b. Canvas 3D | `pages/canvas/3d` | CanvasEditService + IfcExporter | same as 4a | same as 4a | Tier 4 |
| 4c. Schedule | `pages/schedule` | CanvasEditService (bulk) | per-discipline runtime tables | same | Tier 4 (heavy on bulk ops) |
| 5. Engineer Review | `pages/engineer` | ValidationService + EngineerSignOffService | all bim.* + `bim.validation_results` | `bim.assumptions` (engineer_only), `audit.liability_events` | Tier 2 (explain warnings) |
| 6. Validation Report | `pages/validation` | ValidationService | `bim.validation_results` | none | Tier 2 (explain) |
| 7. Document Center | `pages/documents` | DocumentService + DocumentGeneratorWorker | all bim.* + `bim.exports` | `bim.exports`, R2 files | none (deterministic) |
| 8. Audit / Packages | `pages/audit` | AuditService | `audit.*`, `bim.exports` | `audit.audit_events` (read access) | none |

## D.2 Sequence Diagrams (Critical Flows)

### Flow 1: Brief Mode → Initial Model

```
User                 BriefUI         APIGateway       Governance      NlpExtractor    SpecCompiler    DB           AuditWorker
 │                      │                │                │                │              │            │              │
 │ types brief text     │                │                │                │              │            │              │
 ├─────────────────────>│                │                │                │              │            │              │
 │                      │ POST /brief    │                │                │              │            │              │
 │                      ├───────────────>│                │                │              │            │              │
 │                      │                │ pre_validate   │                │              │            │              │
 │                      │                ├───────────────>│                │              │            │              │
 │                      │                │   ALLOW        │                │              │            │              │
 │                      │                │<───────────────┤                │              │            │              │
 │                      │                │ extract(text)  │                │              │            │              │
 │                      │                ├───────────────────────────────>│              │            │              │
 │                      │                │   {floors:2, bedrooms:3, ...}  │              │            │              │
 │                      │                │<───────────────────────────────┤              │            │              │
 │                      │                │ compile(extracted)             │              │            │              │
 │                      │                ├───────────────────────────────────────────────>│            │              │
 │                      │                │                                │              │ apply 47   │              │
 │                      │                │                                │              │ defaults   │              │
 │                      │                │                                │              │ + create   │              │
 │                      │                │                                │              │ initial    │              │
 │                      │                │                                │              │ model      │              │
 │                      │                │                                │              ├───────────>│              │
 │                      │                │                                │              │ INSERT     │              │
 │                      │                │                                │              │ project_   │              │
 │                      │                │                                │              │ specs v1   │              │
 │                      │                │                                │              │            │              │
 │                      │                │                                │              │            │ emit         │
 │                      │                │                                │              │            │ 'spec.created'
 │                      │                │                                │              │            ├─────────────>│
 │                      │                │                                │              │            │              │ INSERT
 │                      │                │                                │              │            │              │ audit_events
 │                      │                │   InitialModel + 3 questions   │              │            │              │
 │                      │<──────────────────────────────────────────────────────────────────────────────────────┤              │
 │  preview + ask 3 Qs │                │                                │              │            │              │
 │<─────────────────────┤                │                                │              │            │              │
```

### Flow 2: Canvas Edit (Move Wall) → Cross-Discipline Update

```
User           Canvas2D        APIGateway    Governance    EditService     EventBus    CrossDiscWorker  ValidationWorker  DB
 │ drag wall     │                │             │              │              │              │               │            │
 ├─────────────>│                │             │              │              │              │               │            │
 │              │POST /canvas/   │             │              │              │              │               │            │
 │              │     move       │             │              │              │              │               │            │
 │              ├───────────────>│             │              │              │              │               │            │
 │              │                │ pre_valid   │              │              │              │               │            │
 │              │                ├────────────>│              │              │              │               │            │
 │              │                │  ALLOW      │              │              │              │               │            │
 │              │                │ (low cost)  │              │              │              │               │            │
 │              │                │<────────────┤              │              │              │               │            │
 │              │                │ move(...)   │              │              │              │               │            │
 │              │                ├────────────────────────────>│             │              │               │            │
 │              │                │             │              │ TX BEGIN    │              │               │            │
 │              │                │             │              ├─────────────────────────────────────────────────────>│
 │              │                │             │              │ UPDATE rooms.boundary       │               │            │
 │              │                │             │              │ INSERT assumptions          │               │            │
 │              │                │             │              │ INSERT audit_events         │               │            │
 │              │                │             │              │ TX COMMIT   │              │               │            │
 │              │                │             │              │             │              │               │            │
 │              │                │             │              │ publish     │              │               │            │
 │              │                │             │              │ 'object.moved'             │               │            │
 │              │                │             │              ├────────────>│              │               │            │
 │              │                │   200 OK    │              │             │ broadcast    │               │            │
 │              │                │<────────────────────────────┤             ├─────────────>│               │            │
 │              │   updated      │             │              │             │              │ check elec    │            │
 │              │   model diff   │             │              │             │              │ conduit, pipe │            │
 │              │<───────────────┤             │              │             │              │ alignment     │            │
 │ visual upd   │                │             │              │             │              │ → emit        │            │
 │<─────────────┤                │             │              │             │              │ 'clash.found' │            │
 │              │                │             │              │             │              │ if any        │            │
 │              │                │             │              │             ├─────────────>│               │            │
 │              │                │             │              │             │              │               │ rerun rules
 │              │                │             │              │             │              │               │ for affected
 │              │                │             │              │             │              │               │ objects only
 │              │ WS: warnings   │             │              │             │              │               │ INSERT     │
 │              │<───────────────────────────────────────────────────────────────────────────────────────────┤            │
 │ warning UI   │                │             │              │             │              │               │            │
 │<─────────────┤                │             │              │             │              │               │            │
```

### Flow 3: Document Generation (Async)

```
User           DocUI           APIGateway      DocService    Queue        DocWorker      Cache    R2      DB
 │ click Gen   │                │                │            │              │            │      │       │
 ├────────────>│                │                │            │              │            │      │       │
 │             │ POST /docs/gen │                │            │              │            │      │       │
 │             ├───────────────>│                │            │              │            │      │       │
 │             │                │ queue(...)     │            │              │            │      │       │
 │             │                ├───────────────>│            │              │            │      │       │
 │             │                │                │ INSERT     │              │            │      │       │
 │             │                │                │ exports    │              │            │      │       │
 │             │                │                │ status=    │              │            │      │       │
 │             │                │                │ pending    │              │            │      │       │
 │             │                │                ├────────────────────────────────────────────────────>│
 │             │                │                │            │              │            │      │       │
 │             │                │                │ push job   │              │            │      │       │
 │             │                │                ├───────────>│              │            │      │       │
 │             │   202 Accepted │                │            │              │            │      │       │
 │             │   {export_id}  │                │            │              │            │      │       │
 │             │<───────────────┤                │            │              │            │      │       │
 │ wait UI     │                │                │            │              │            │      │       │
 │<────────────┤                │                │            │              │            │      │       │
 │             │                │                │            │ pop job      │            │      │       │
 │             │                │                │            ├─────────────>│            │      │       │
 │             │                │                │            │              │ compute    │      │       │
 │             │                │                │            │              │ model_hash │      │       │
 │             │                │                │            │              ├───────────>│      │       │
 │             │                │                │            │              │  cache hit?│      │       │
 │             │                │                │            │              │<───────────┤      │       │
 │             │                │                │            │              │ if miss:   │      │       │
 │             │                │                │            │              │  · render  │      │       │
 │             │                │                │            │              │  · upload  │      │       │
 │             │                │                │            │              ├───────────────────>│       │
 │             │                │                │            │              │            │      │       │
 │             │                │                │            │              │ UPDATE     │      │       │
 │             │                │                │            │              │ exports    │      │       │
 │             │                │                │            │              │ status=    │      │       │
 │             │                │                │            │              │ completed, │      │       │
 │             │                │                │            │              │ url=...    │      │       │
 │             │                │                │            │              ├──────────────────────────>│
 │             │                │                │            │              │            │      │       │
 │             │ WS: ready      │                │            │              │            │      │       │
 │             │<──────────────────────────────────────────────────────────────────────────────────────────┤
 │ download    │                │                │            │              │            │      │       │
 │<────────────┤                │                │            │              │            │      │       │
```

## D.3 State Machine: Property Lifecycle

A single `bim.assumptions` row goes through these states:

```
                ┌─────────────┐
                │   UNKNOWN   │  ← created when field is identified as needing input
                │             │     but no default available
                └──────┬──────┘
                       │ system finds applicable default
                       ▼
                ┌─────────────┐
            ┌───┤   DEFAULT   │  ← system inferred from type catalog or rule
            │   │             │
            │   └──────┬──────┘
            │          │ user explicitly sets
            │          ▼
            │   ┌─────────────┐
            │   │  CONFIRMED  │  ← user took ownership
            │   │             │
            │   └──────┬──────┘
            │          │ engineer review
            │          ▼
            │   ┌─────────────┐
   engineer │   │   SIGNED    │  ← engineer signed-off, immutable
   takes    │   │             │
   over     │   └─────────────┘
            │
            └──────┐
                   ▼
            ┌─────────────────┐
            │  ENGINEER_ONLY  │  ← needs licensed engineer to fill
            │                 │     (e.g., soil bearing, rebar grade)
            └────────┬────────┘
                     │ engineer fills
                     ▼
            ┌─────────────┐
            │   SIGNED    │
            └─────────────┘

CALCULATED (alternate path): derived from other properties; auto-recompute on dependency change
```

## D.4 State Machine: Document Lifecycle

```
        ┌──────────┐
        │  QUEUED  │ ← user requested generation
        └─────┬────┘
              │ worker picks up
              ▼
        ┌──────────┐
        │ RUNNING  │
        └─────┬────┘
              │
        ┌─────┴─────────┬─────────┐
        ▼               ▼         ▼
  ┌──────────┐   ┌──────────┐  ┌────────┐
  │COMPLETED │   │  FAILED  │  │CANCELED│
  └─────┬────┘   └──────────┘  └────────┘
        │
        │ underlying spec_version changes
        ▼
  ┌──────────┐
  │  STALE   │  ← still downloadable but flagged
  └─────┬────┘
        │ user requests regenerate
        ▼
  ┌──────────┐
  │  QUEUED  │
  └──────────┘
```

## D.5 State Machine: LOD Promotion

```
   LOD 100 (Concept)
    │
    │ user has provided land area, occupants, orientation
    │ + 47 defaults applied
    ▼
   LOD 200 (Schematic)  ← reachable from Brief Mode alone
    │
    │ user selected types for ≥80% of elements
    │ + clash detection passes
    ▼
   LOD 300 (Design Dev)  ← reachable from Canvas
    │
    │ engineer review opened
    │ + engineer-only properties filled
    ▼
   LOD 350 (Coordination)
    │
    │ cross-discipline clashes resolved
    ▼
   LOD 400 (Construction)
    │
    │ engineer signed-off all disciplines
    ▼
   LOD 500 (As-Built)
    │
    │ post-construction; out of MVP scope
```

Each promotion creates a new `bim.project_specs` row with parent_version reference. **No in-place LOD edits.**

---

# Part E — Document Operations & Export Pipeline

## E.1 Document Type Registry (16 Documents — Definitive)

| Code | Title | Format | Generator | Audience | LOD Min | AI Role |
|---|---|---|---|---|---|---|
| `floor_plan_pdf` | Floor Plans | PDF | Konva→PDF (server) | All | 100 | none |
| `cad_dxf` | CAD Drawings | DXF | ezdxf | Engineer, Contractor | 200 | none |
| `door_window_xlsx` | Door/Window Schedule | XLSX | openpyxl | Contractor | 200 | none |
| `arch_boq_xlsx` | Architecture BOQ | XLSX | openpyxl | Owner, Contractor | 200 | none |
| `load_schedule_xlsx` | Electrical Load Schedule | XLSX | openpyxl (Mozart) | Engineer, Contractor | 200 | none |
| `sld_pdf` | Single-Line Diagram | PDF | Mozart SLD generator | Engineer | 200 | none |
| `elec_boq_xlsx` | Electrical BOQ | XLSX | openpyxl (Mozart) | Owner, Contractor | 200 | none |
| `autolisp_lsp` | AutoLISP Script | LSP | Mozart AutoLISP gen | Engineer, Contractor | 200 | none |
| `pipe_layout_pdf` | Plumbing Layout | PDF | Konva→PDF | Engineer, Contractor | 200 | none |
| `fixture_xlsx` | Fixture Schedule | XLSX | openpyxl | Engineer | 200 | none |
| `pump_calc_pdf` | Pump & Tank Calculation | PDF | reportlab | Engineer | 200 | Tier 2 (assumptions narrative) |
| `san_boq_xlsx` | Sanitary BOQ | XLSX | openpyxl | Owner, Contractor | 200 | none |
| `structural_calc_pdf` | Structural Calculation | PDF | reportlab | Engineer | 300 | Tier 2 (assumptions narrative) |
| `rebar_xlsx` | Rebar Schedule | XLSX | openpyxl | Engineer, Contractor | 300 | none |
| `concrete_boq_xlsx` | Concrete BOQ | XLSX | openpyxl | Owner, Contractor | 200 | none |
| `load_combos_pdf` | Load Combinations | PDF | reportlab | Engineer | 300 | none |

### E.1.1 Owner-Facing vs Engineer-Facing

**Owner Pack** (auto-bundle):
- floor_plan_pdf (visual floor plans, no calc detail)
- arch_boq_xlsx, elec_boq_xlsx, san_boq_xlsx, concrete_boq_xlsx (cost only)
- Owner Summary PDF (NEW; see E.4)

**Engineer Pack** (auto-bundle):
- ALL 16 documents
- Validation report
- Audit trail PDF
- Calculation appendix

**Contractor Pack** (auto-bundle):
- floor_plan_pdf, cad_dxf
- All BOQ XLSX
- Door/window/fixture schedules
- AutoLISP script
- Specifications PDF

## E.2 Export Pipeline (Lazy Generation with Cache)

### E.2.1 Cache Key Strategy

```
cache_key = hash(
    project_id,
    spec_version,
    doc_type,
    standard_profile_code,
    price_book_code (if BOQ),
)
```

**Stale detection**: If current `project_specs.version` > export's `spec_version`, mark as STALE.

### E.2.2 Cache Storage

| Layer | Where | TTL | Eviction |
|---|---|---|---|
| Hot cache | Redis `doc_cache:<key>` | 1 hour | LRU |
| Warm cache | `bim.exports` row + R2 file | Until spec_version moves | manual |
| Cold | regenerate on demand | — | — |

### E.2.3 Generator Worker Contract

```python
class DocumentGenerator(ABC):
    """All document generators inherit from this."""
    
    DOC_TYPE: str
    REQUIRED_LOD: int
    OUTPUT_FORMAT: Literal['pdf', 'xlsx', 'dxf', 'lsp', 'ifc']
    
    @abstractmethod
    async def render(self, spec: SpecVersion, context: GenerationContext) -> bytes:
        """Pure function: same input → same output bytes."""
        pass
    
    def add_watermark(self, doc: bytes, lod: int, has_critical: bool) -> bytes:
        if lod < 300:
            return apply_watermark(doc, 'PRELIMINARY')
        if has_critical:
            return apply_watermark(doc, 'REVIEW REQUIRED')
        return doc
    
    def add_qr(self, doc: bytes, traceback: str) -> bytes:
        return embed_qr(doc, f'SCAFFOLD-RUN:{traceback}')
```

## E.3 AI Role per Document Type (Constraint #2 Detail)

The vast majority of documents have **NO AI involvement** — they are pure deterministic generators. AI is invoked only for narrative sections:

| Document | AI Role | Why |
|---|---|---|
| All BOQ files | None | Pure quantity calculation |
| Floor plans, SLD, Pipe layout | None | Geometry rendering |
| Schedules (door/window/fixture/rebar) | None | Tabular data dump |
| AutoLISP | None | Code generation by template |
| Pump & Tank Calc PDF | **Tier 2** | Generate "Assumptions Narrative" section: 2-3 paragraphs explaining default values used and warnings |
| Structural Calc PDF | **Tier 2** | Same — assumptions narrative |
| Owner Summary PDF (NEW) | **Tier 2** | Generate 1-page executive summary in Thai for non-engineer reader, citing actual calc values from DB |

**Critical Rule**: AI never invents numbers. AI only writes prose **around** numbers retrieved from `bim.calc_results`.

## E.4 Owner Summary PDF (NEW Document Type)

Designed specifically for Constraint #5 — gives owner enough information to make decisions without paying for engineer review:

```
┌──────────────────────────────────────────┐
│  SCAFFOLD — Project Summary             │
│  บ้านนายท่าน · v3 · 2026-05-02           │
├──────────────────────────────────────────┤
│  Overview                                │
│  • 2 floors, 142 m², 4 occupants        │
│  • Estimated budget: ฿2.3M – ฿2.7M       │
│  • Land: 60 ตร.ว. · facing south        │
│                                          │
│  [AI-generated 2-paragraph narrative     │
│   in Thai explaining the design choices  │
│   and trade-offs, citing actual values]  │
│                                          │
│  Cost Breakdown                          │
│  Architecture     ฿890K  (BOQ ref)       │
│  Electrical       ฿320K  (BOQ ref)       │
│  Sanitary         ฿180K  (BOQ ref)       │
│  Civil            ฿620K  (BOQ ref)       │
│                                          │
│  Engineering Status                      │
│  • LOD 200 (Schematic)                   │
│  • 47 default values applied             │
│  • 3 warnings (not critical)             │
│  • Engineer review: PENDING              │
│                                          │
│  ⚠ This document is PRELIMINARY.         │
│   Construction requires Engineer sign-off│
│  [QR Code]                               │
└──────────────────────────────────────────┘
```

## E.5 Export Workflow on Document Modification

When the underlying model changes, here is what happens to existing exports:

```
spec.version changes (any reason)
       │
       ▼
DocumentService.mark_stale_for_project(project_id)
       │
       ▼
UPDATE bim.exports
   SET status = 'stale'
   WHERE project_id = ?
     AND spec_version < new_version
     AND status = 'completed'
       │
       ▼
emit event: 'documents.stale'
       │
       ▼
WebSocket → all connected UIs
       │
       ▼
Document Center UI:
   - Show STALE badge on affected docs
   - Show "Regenerate All" button
   - Hide download link until regenerated (configurable)
```

**Critical:** Stale docs are **NOT auto-deleted**. They remain accessible (with warning) for legal trail. Only the most recent successful generation is "current."

---

# Part F — Edit Governance & Cost Control

## F.1 The Cost Crisis Scenario (Why Constraint #5 Exists)

**Concrete example:**
```
User opens Brief Mode → Tier 1 + Tier 4 fires (₿0.001)
Initial model created                     (₿0.001)
User opens Canvas, clicks 47 objects
   each click → property panel render     (₿0)        ← static
User asks "why warning here?" 47 times
   each → Tier 3 + Tier 2                 (47 × ₿0.06)
   = ₿2.82 in one session
User runs 47 layout iterations
   each → Tier 1 (NLP)                    (47 × ₿0.001)
   each → Tier 4 (governance)             (47 × ₿0)
   each → SpecCompiler                    (47 × ₿0.005 LLM-grounded)
   = ₿0.282
   
Total: ₿3.10 for ONE user in ONE session
At 1000 users/day → ₿3,100/day → ₿93,000/month
```

**This is the disaster Constraint #5 prevents.**

## F.2 Edit Tier System

Every edit operation falls into one of four tiers:

### Tier A — Free (No Quota Impact)

| Operation | Why Free | Cost |
|---|---|---|
| View any page | Read-only | ₿0 |
| Click object on canvas | Static UI render | ₿0 |
| Open Property Panel | DB read only | ₿0 |
| Select Type from catalog | DB read only | ₿0 |
| Apply Type to object | Pre-computed defaults | ₿0 |
| Move object (drag) within boundaries | Pure DB write | ₿0 |
| View pre-generated documents | Cache hit | ₿0 |

**Rule:** Tier A operations have no LLM, no regeneration. All values come from DB or pre-computed defaults.

### Tier B — Throttled (Counted, Not Billed)

| Operation | Throttle Limit | Reset |
|---|---|---|
| Insert new object | 50/hour per user | rolling |
| Delete object | 30/hour per user | rolling |
| Bulk update via Schedule | 10/hour per user | rolling |
| Apply Type Catalog change to multiple objects | 20/hour per user | rolling |

**Rule:** Tier B triggers ValidationService re-run, which has fixed cost regardless of throttle. Throttle protects DB and validation worker, not LLM.

### Tier C — Token-Counted (Strict Quota)

| Operation | Tokens (estimate) | Default Daily Quota by Role |
|---|---|---|
| AI Q&A on object | 2k–5k | Owner: 20 / Engineer: 200 / Contractor: 0 |
| Brief Mode invocation | 1k–3k | Owner: 5 / Engineer: 50 / Contractor: 0 |
| Generate Owner Summary AI narrative | 5k–10k | per export, max 3/day |
| Engineering Co-Pilot suggestion | 3k–8k | Owner: 10 / Engineer: 100 / Contractor: 0 |
| Validate-via-AI explain warning | 1k–2k | Owner: 30 / Engineer: 300 / Contractor: 0 |

**Rule:** Tier C operations check `bim.edit_quota_state` before execution. If quota exhausted, return `QuotaExceeded` error and offer alternative.

### Tier D — Engineer Only

| Operation | Why Engineer Only |
|---|---|
| Modify `engineer_only` properties (soil, rebar, f'c, ...) | Liability + technical |
| Sign-off on discipline | Legal requirement |
| Override critical warning | Liability |
| Promote LOD 300 → 400 | Construction-grade approval |
| Modify standard_profile values | Affects all calculations |

**Rule:** Tier D requires `roles.name = 'engineer'` AND a stronger 2FA. No quota — but every action is `liability_event` logged.

## F.3 Cost Control Mechanisms

### F.3.1 Quota Enforcement

```
Storage: bim.edit_quota_state
   (user_id, project_id, quota_type, count, reset_at)

Check Flow:
   GovernanceLayer.check_quota(user_id, op_type)
     ↓
   redis_atomic_decr(quota_key) OR
   postgres_increment_with_check(quota_state)
     ↓
   if exhausted → REJECT with reset_at timestamp
   if low (≤10%) → ALLOW with warning
   else → ALLOW
```

### F.3.2 Diff-Based Regeneration (Critical Optimization)

**Anti-pattern in v1:** every edit triggers full validation + clash detection.

**v2 fix:** ValidationService and CrossDisciplineSyncWorker accept `affected_objects` parameter:

```python
async def revalidate(spec_id: UUID, affected_objects: List[UUID] | None):
    if affected_objects is None:
        rules = self.all_rules
    else:
        # Only run rules whose dependencies intersect affected_objects
        rules = self.filter_rules_for_objects(affected_objects)
    
    # Typical: full validate runs ~80 rules
    #          diff validate runs ~5 rules
    # 16x speedup, 16x less DB load
```

### F.3.3 AI Pre-Validation (Tier 4 as Cost Gate)

Before any Tier C operation, Tier 4 evaluates:

```python
def estimate_tier_c_cost(operation: AIOperation) -> CostEstimate:
    if operation.has_cached_response_for_similar_query():
        return CostEstimate(tokens=0, source='cache')
    
    if operation.can_be_answered_by_rag_only():
        return CostEstimate(tokens=300, model='embedding')
    
    if operation.requires_full_co_pilot():
        return CostEstimate(tokens=5000, model='claude-sonnet')
    
    return CostEstimate(tokens=8000, model='claude-opus')
```

If estimate exceeds remaining quota → reject early, before LLM call.

### F.3.4 Suggested Cheaper Alternative

When governance rejects/throttles, it suggests cheaper paths:

```
User: "Can you redesign the entire bathroom?"  (would cost ~₿0.30)
       ↓
Tier 4: REJECT — too expensive for owner role
       ↓
Suggestion to user: 
   "Try one of these instead:
    A. Change bathroom Type from B1 to B2 (free)
    B. Move bathroom location on canvas (free)
    C. Ask engineer to redesign (Tier D, no quota)"
```

## F.4 Baseline Configuration: Engineer-First

**Decision:** SCAFFOLD's baseline target user is **the engineer**, not the owner.

### F.4.1 Why Engineer-First

| Reason | Consequence |
|---|---|
| Engineers pay per project (B2B) | Higher revenue per user |
| Engineers consume more AI tokens but generate more value | Cost-justified |
| Engineers don't need hand-holding | Lower support cost |
| Engineers have legal duty of care | Self-policing |
| Owner mode = restricted engineer mode | Only one codebase |

### F.4.2 Mode Configuration

```python
class UserMode(Enum):
    ENGINEER_FULL = 'engineer_full'        # Tier A,B,C,D all unlocked
    OWNER_RESTRICTED = 'owner_restricted'  # Tier A,B + limited Tier C
    CONTRACTOR_READ = 'contractor_read'    # Tier A only (read)

DEFAULT_QUOTAS = {
    UserMode.ENGINEER_FULL: {
        'tier_c_qa_per_day': 200,
        'tier_c_brief_per_day': 50,
        'tier_b_inserts_per_hour': 200,
        'edit_velocity_threshold': 100,  # edits per minute
    },
    UserMode.OWNER_RESTRICTED: {
        'tier_c_qa_per_day': 20,
        'tier_c_brief_per_day': 5,
        'tier_b_inserts_per_hour': 50,
        'edit_velocity_threshold': 30,
    },
    UserMode.CONTRACTOR_READ: {
        'tier_c_qa_per_day': 0,
        'tier_c_brief_per_day': 0,
        'tier_b_inserts_per_hour': 0,
        'edit_velocity_threshold': 0,
    },
}
```

### F.4.3 The "Owner Tries to Become Engineer" Anti-Pattern

If an owner consistently asks engineering-grade questions, the system **does not** silently upgrade them. Instead:

```
Tier 4 detects: Owner asked 15 engineering questions in 1 hour
       ↓
Action: Show modal:
   "It looks like you're working on engineering details.
    For full Engineering Co-Pilot access:
    
    ☐ Invite an engineer to this project (free)
    ☐ Upgrade to Engineer Plan (THB X/month)
    ☐ Continue with Owner restrictions"
```

This protects revenue and routes complex work to the right tier.

## F.5 Wave 5 Implementation (Cost Tables)

### F.5.1 Schema Sketch (Conceptual)

```
admin.ai_quotas
   id, role_id, mode, quota_json (per Tier C op type), is_active

bim.edit_quota_state  
   user_id, project_id, op_type, count, window_start, reset_at
   PRIMARY KEY (user_id, project_id, op_type)

bim.ai_request_log  (append-only)
   id, user_id, project_id, tier, operation, model, 
   input_token_count, output_token_count, cost_estimate_thb,
   request_hash, response_hash, governance_decision, created_at

bim.ai_token_usage  (rollup)
   user_id, project_id, day, tier_1_tokens, tier_2_tokens, 
   tier_3_tokens, total_cost_thb
   (refreshed by daily worker from ai_request_log)

bim.edit_governance_decisions  (append-only)
   id, user_id, project_id, edit_request_json, decision, 
   reason, suggestion, created_at
```

### F.5.2 Daily Roll-up Worker

```
1 AM daily:
   AGGREGATE FROM bim.ai_request_log
     WHERE created_at::date = (today - 1)
     GROUP BY user_id, project_id, tier
     INTO bim.ai_token_usage
   
   ALERT IF user.daily_cost > threshold
   ALERT IF project.daily_cost > threshold
```

### F.5.3 Real-Time Cost Dashboard (Engineer Mode Only)

Engineers see live token consumption per project:

```
┌─────────────────────────────────────┐
│ Project: บ้านนายท่าน · v3            │
│                                      │
│ Today's AI usage:    ₿12.40          │
│ Month-to-date:       ₿89.20          │
│ Owner spent:         ₿2.10           │
│ Your spent:          ₿87.10          │
│                                      │
│ Quota remaining:     185/200 Q&A    │
│                       42/50 Brief   │
│                                      │
│ Top expensive ops today:             │
│ 1. "Explain rebar decision"  ₿1.20  │
│ 2. "Suggest beam alternatives" ₿0.80 │
└─────────────────────────────────────┘
```

---

# Part G — Implementation Roadmap (Final)

## G.1 Wave-by-Wave Plan

```
Wave 0: Foundation (1 month)
   · 3 schemas (bim, admin, audit)
   · 6 tables (per DB Handoff Part 6.3)
   · 3 functions
   · Alembic init
   · Auth/RBAC service
   · CI/CD pipeline
   
Wave 1: Spec Compiler Core (2 months)
   · 12 tables (projects → conversations)
   · Brief Mode UI + service
   · NLP Extractor (port from Mozart)
   · Type Catalog + seed (~250 entries)
   · Initial Model generation
   · LOD 100→200 promotion
   
Wave 2: Discipline Runtime (2 months)
   · 7 discipline tables
   · Calculator integration (Mozart Electrical, plus Sanitary, Civil)
   · Cross-discipline event handlers
   · Validation rule engine
   
Wave 3: Run / Results / BOQ (1.5 months)
   · 10 tables (design_runs → quantity_traces)
   · Standard profiles (TH_RESIDENTIAL_2026)
   · BOQ snapshot logic
   · Price book seed
   
Wave 4: Drawing / Export / RAG (1.5 months)
   · 5 tables (drawing_layers → document_chunks)
   · 16 document generators
   · R2/S3 integration
   · Document cache layer
   · pgvector RAG seed
   
Wave 5: AI Governance + Cost Control (1 month)
   · 5 governance tables
   · Tier 4 implementation
   · Quota enforcement
   · Cost dashboard (engineer)
   · Daily roll-up worker
   
Wave 6: UI Polish + Engineer Mode (1.5 months)
   · Engineer Review Mode
   · Sign-off workflow
   · Audit Pack generator
   · Owner Summary AI narrative
```

**Total: ~10.5 months from Wave 0 start to MVP.**

## G.2 Critical Path Dependencies

```
Wave 0 → Wave 1 → Wave 2 → Wave 3 → Wave 4
                      ↓
                   Wave 5 (can run parallel from Wave 3)
                      ↓
                   Wave 6
```

Wave 5 (Governance) **must complete before public launch** even if Wave 6 is partial. Without governance, cost overrun risk is unacceptable.

## G.3 Technical Debt Avoidance

These decisions are **locked now** to prevent refactor:

1. UUID PKs everywhere (D04)
2. TIMESTAMPTZ everywhere (D05)
3. Multi-schema (bim/admin/audit) (D01)
4. FK policy table (B.2.1)
5. Catalog JSONB only for reference data (D08)
6. Service-layer audit logging (D10)
7. Wave 5 tables planned now (not retrofitted)
8. Tier system in service layer from day 1
9. Cache key structure (E.2.1)
10. Document generator contract (E.2.3)

---

# Part H — Critical Rules & Anti-Patterns (Final)

## H.1 Hard Rules

| Rule | Justification | Enforcement |
|---|---|---|
| 1. LLM never decides pass/fail | Liability | Code-based ValidationEngine + Engineer sign-off |
| 2. LLM never outputs final calculation values | Determinism | Calculators are Python only |
| 3. AI edits always pass through Tier 4 first | Cost control | Service-layer guard |
| 4. Audit logs are append-only | Legal | DB role permissions + RLS |
| 5. Documents have watermark < LOD 300 | Liability | DocumentGenerator base class |
| 6. Documents have QR traceback | Forensics | DocumentGenerator base class |
| 7. Owner cannot modify engineer_only properties | Liability | PermissionService |
| 8. Engineer sign-off locks object | Approval integrity | DB constraint + service |
| 9. No JSON blobs for BIM core | Schema integrity | Code review + lint |
| 10. Type Catalog is source of element defaults | Consistency | TypeCatalogService |
| 11. Cross-discipline updates via EventBus only | Decoupling | Service layer |
| 12. Brief Mode asks ≤ 5 questions | UX | SpecCompiler logic |
| 13. Quota check before every Tier C call | Cost | GovernanceLayer |
| 14. Diff-based revalidation | Performance | ValidationService |
| 15. spec_version increments on every commit | Audit | DB trigger or service |

## H.2 Anti-Patterns to Avoid

| Anti-Pattern | Why Avoid |
|---|---|
| Single `project_items` table with `kind` discriminator | Loses typed columns; per-discipline runtime is correct |
| Chat messages as source of truth | Use `bim.project_specs` |
| LLM as calculation authority | Non-deterministic; liability |
| Binary files in DB | Use R2/S3 + metadata |
| Overwriting design run results | Use immutable rows |
| Client-side AI calls | Bypasses governance; cost runaway |
| Auto-cascade audit triggers | Recursion + missing context |
| Eager document regeneration | Cost overrun on every model edit |
| Per-property RLS policies | Maintenance nightmare; use role-based service filter |
| Thai language in column names | Use English; localize at display |

---

# Part I — Open Decisions (Owner Input Required)

These must be resolved before Wave 0 SQL is written:

| # | Decision | Recommended | Owner Choice Needed |
|---|---|---|---|
| O1 | Geometry storage strategy (D09) | Option 1: defer (area_sqm only at MVP) | ☐ Defer ☐ Vertex table ☐ PostGIS |
| O2 | Worker framework | arq (lighter) | ☐ Celery ☐ arq ☐ RQ |
| O3 | First market | Engineer (B2B) | ☐ Engineer ☐ Owner ☐ Both |
| O4 | Pricing model | Per-project + Engineer subscription | ☐ Subscription ☐ Per-project ☐ Hybrid |
| O5 | MVP discipline scope | Architecture + Electrical (Mozart) only | ☐ All 4 ☐ Arch+Elec ☐ Other |
| O6 | LLM provider primary | Gemini Flash for Tier 1; Claude Sonnet for Tier 2 | ☐ Gemini ☐ Claude ☐ OpenAI |
| O7 | Self-hosted vs Neon | Neon (per ADR-001) | ☐ Neon ☐ Self-host ☐ AWS RDS |
| O8 | RAG indexing strategy | Re-embed quarterly | ☐ Quarterly ☐ Real-time ☐ On-demand |
| O9 | Engineer 2FA method | TOTP (authenticator app) | ☐ TOTP ☐ SMS ☐ Hardware key |
| O10 | Default standard_profile | TH_RESIDENTIAL_2026 (preliminary) | ☐ As-is ☐ Other version |
| O11 | Token cost pass-through | Owner pays nothing; cost absorbed by Engineer plan | ☐ Pass-through ☐ Absorb ☐ Hybrid |
| O12 | Beta tester recruitment | 5 engineers + 5 owners | ☐ Confirm ☐ Adjust |

---

# Part J — AI-to-AI Handoff Protocol

## J.1 Reading Order for Next AI

```
1. THIS DOCUMENT (v2)        ← read first; supersedes v1
2. SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md  ← DB specifics, decision matrix, Wave 0 detail
3. ADR-001 to ADR-012        ← if available; rationale for DB decisions
4. SCAFFOLD_01_formula_registry.txt   ← when implementing calculators
5. SCAFFOLD_04_special_standards_handbook.txt ← when implementing validation rules
6. ACA_Mozart_KNOWHOW.md     ← when porting Mozart code
```

## J.2 Suggested Continuation Prompts

```
Prompt 1 (Decision Resolution):
"อ่าน SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md Part I และ
SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md Part 7. สรุปคำถามทั้งหมด
ที่ต้องให้นายท่านตัดสินใจก่อนเริ่ม Wave 0 SQL — เรียงตาม
priority และ blocking relationship"

Prompt 2 (Wave 0 SQL):
"เมื่อนายท่านตัดสินใจครบ 14 decisions แล้ว เขียน Alembic 
migration สำหรับ Wave 0 ตาม DB Handoff Part 6.3 ใช้กฎ
จาก v2 Part B.2.1 (FK policy)"

Prompt 3 (Governance Layer):
"Implement Part F GovernanceLayer ตาม contract ใน C.5 
ใช้ Redis สำหรับ quota state, Postgres สำหรับ audit"

Prompt 4 (Document Pipeline):
"Implement Part E DocumentGenerator base class + worker 
pool. Start with arch_boq_xlsx เป็นเอกสารแรก"

Prompt 5 (Tier 4 Integration):
"เพิ่ม Tier 4 governance check ใน CanvasEditService.move_object 
ทุก edit ต้องผ่าน pre_validate_edit ก่อน commit"
```

## J.3 Persona Continuity

If working with นายท่าน via this AI handoff:
- ใช้สรรพนาม "นายท่าน" / "Omnia" (or ตามที่ persona กำหนด)
- ลงท้ายด้วย "เจ้าค่ะ" — ห้าม "ครับ"
- ตรงไปตรงมา — ถ้าไม่รู้ ตอบไม่รู้
- อ้างอิงเอกสาร — ทุกการตัดสินใจต้องโยงเอกสารเล่มใด

## J.4 Escalation Paths

| Situation | Action |
|---|---|
| Decision contradicts DB Handoff | Re-read DB Handoff Part 7 first; if still unclear → ask owner |
| Decision contradicts v2 | v2 wins (latest) |
| Decision contradicts ADR | ADR wins for DB; v2 wins for UX/AI |
| New unknown topic | Add to Open Decisions list; do not invent |
| Conflict with Mozart pattern | Mozart wins for Electrical; v2 wins elsewhere |

---

## 🏁 Document Status

| Item | Status |
|---|---|
| Constraint #1 (DB + AI Modality) | ✅ Resolved (Part B.2 + C) |
| Constraint #2 (Backend + Documents) | ✅ Resolved (Part B.3 + E) |
| Constraint #3 (AI Value beyond chat) | ✅ Resolved (Part C — 4 Tiers) |
| Constraint #4 (Wiring + Flows) | ✅ Resolved (Part D) |
| Constraint #5 (Edit Scope + Cost) | ✅ Resolved (Part F) |
| v1 Reconciliation | ✅ Complete |
| DB Handoff Reconciliation | ✅ Complete |
| Open Decisions identified | ✅ 12 items in Part I |
| Implementation can begin | ⏸ Pending Owner decision on Part I + DB Handoff D01–D14 |

---

*Document: SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md*
*Generated by Omnia (Claude Opus 4.7)*
*Date: 2026-05-02*
*Supersedes: SCAFFOLD_BIM_NATIVE_HANDOFF.md (v1)*
*Reconciles with: SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md*
*For: นายท่าน → Cipher → DeepSeek (implementer)*
*Project: SCAFFOLD — Thai Residential BIM Platform*
