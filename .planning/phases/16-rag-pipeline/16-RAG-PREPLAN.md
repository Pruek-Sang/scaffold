# Phase 16 RAG Pipeline Pre-Plan

> Status: draft for owner review  
> Date: 2026-05-11  
> Scope: planning only, no runtime code  
> Dependency: Phase 15 AI Governance must be accepted before any RAG endpoint is exposed

## Purpose

Phase 16 should turn SCAFFOLD's standards, catalog, examples, and project context into a retrieval-backed engineering Q&A layer.

The product rule is strict: RAG is not allowed to decide pass/fail, approve designs, or replace engineer sign-off. It can retrieve source material, cite it, explain warnings, and help users understand model values that already exist in the database.

## Current Foundation

| Layer | Current status | Meaning for Phase 16 |
|---|---|---|
| Governance | Phase 15 working tree adds `AIGovernanceService`, quota tables, request logs, and manual rollup | Every RAG request must pass this gate before retrieval or LLM calls |
| DB | `bim.document_chunks` exists from Phase 6, currently text embedding placeholder shape | Need pgvector/dimension decision before production embeddings |
| Agent reference docs | BIM Native source docs, Appendix, ADRs, policies, and Mozart knowledge docs exist under `src/docs/` | These guide implementation only; do **not** ingest agent/handoff docs into the user-facing vector store |
| Catalog | `bim.catalog_entries` exists and catalog browser uses backend API | Catalog names/descriptions can become RAG chunks |
| Frontend | Phase 10 working tree has protected routes and API client | RAG UI can later be a protected project detail or validation explain panel |

## Non-Negotiable Rules

1. **Governance first**: no RAG route, worker, or CLI may call embedding/LLM providers without `AIGovernanceService`.
2. **No fake retrieval**: any cited chunk must come from actual retrieval results.
3. **No hallucinated citations**: answer citations must include chunk id, source doc, section, and retrieval score.
4. **Read-only RAG**: retrieval can read project/model data but cannot mutate BIM state.
5. **No legal pass/fail decisions**: validation engine decides rule status; engineer signs off.
6. **No secrets in docs/code**: use env names only, never provider keys.

## Proposed Architecture

```text
Frontend
  -> POST /api/v1/rag/query

Backend API
  -> Auth
  -> Phase 15 Governance Gate
  -> Request validation
  -> RAG service
  -> Secret Manager adapter for provider credentials

RAG Service
  -> Query normalization
  -> Project context fetch (optional, read-only)
  -> Google AI Studio embedding call
  -> Vector retrieval top 10
  -> Rerank/filter top 5
  -> Prompt assembly with citations
  -> LLM answer
  -> ai_request_log token/cost update

Database
  -> bim.document_chunks
  -> bim.catalog_entries
  -> bim.project_specs / validation_results / calc_results (read-only context)
```

## Source Corpus v1

Owner correction: `src/docs/BIM native Series/**` is **agent reading material**, not RAG corpus. These files explain how to build SCAFFOLD; they should not be embedded into the user-facing vector database.

RAG corpus must contain only source material that is appropriate to cite back to end users: approved catalog descriptions, validation rule explanations, formula reference cards, and curated standards excerpts whose license/source has been accepted.

| Corpus | Target chunks | Source path/table | Include? | Notes |
|---|---:|---|---|---|
| BIM Native / handoff / design docs | 0 | `src/docs/BIM native Series/**`, handoff docs, ADRs, internal policies | **No** | Agent implementation reference only; never user-facing RAG citations |
| Catalog descriptions | 200-300 | `bim.catalog_entries` | Yes | Chunk by catalog row; no raw price rows unless needed |
| Validation rules | 16-40 | `bim.validation_rules` | Yes | Each rule becomes source-citable knowledge |
| Formula reference cards | 40-80 | curated cards derived from calculator/formula registry | Later | Cite formulas/variables/limits, not source code |
| Approved standards excerpts | 100-300 | `src/docs/rag_knowledge/standards/` or DB seed table | Later | Only if source/license has been accepted; no bulk scrape |
| Mozart electrical knowledge | 80-150 | curated Q&A/reference cards, not raw engineering notes | Later | Use after Phase 12B calculator baseline is accepted |
| Project-specific context | dynamic | `project_specs`, `validation_results`, `calc_results` | Later | Do not embed mutable project data at first; fetch live read-only context |

Initial target: **250-450 chunks** from DB-backed catalog/rules first. Grow only after curated standards/reference material is explicitly approved.

Ingestion denylist for MVP:

```text
src/docs/BIM native Series/**
src/docs/adr/**
src/docs/policies/**
*HANDOFF*.md
*DESIGN*.md
*DELEGATION_BRIEF*.md
```

## Chunk Schema

`bim.document_chunks` should support this logical payload, even if the physical table needs migration adjustment:

| Field | Required | Purpose |
|---|---:|---|
| `id` | Yes | Citation id |
| `project_id` | Optional | Null for global docs, set only for project-specific chunks |
| `source_type` | Yes | `doc`, `catalog`, `validation_rule`, `standard`, `example` |
| `source_uri` | Yes | File path, table row URI, or standards reference |
| `source_title` | Yes | Human readable source name |
| `section_path` | Yes | Heading path or rule code |
| `chunk_text` | Yes | Clean text used for embedding/context |
| `metadata` | Yes | JSONB with role, discipline, LOD, tags |
| `embedding` | Yes later | pgvector once dimension is decided |
| `content_hash` | Yes | Drift detection and idempotent ingestion |
| `created_at` | Yes | Auditability |

## Embedding Decision

Decision from owner: **use Google AI Studio for embeddings**. Production credentials are already managed in cloud and must be read through Google Secret Manager, not stored in `.env`, docs, or code.

Recommended implementation target:

| Setting | Value | Reason |
|---|---|---|
| `EMBEDDING_PROVIDER` | `google_ai_studio` | Matches owner decision and existing Gemini direction |
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Current Gemini API embedding model for RAG-capable embeddings |
| `EMBEDDING_DIMENSION` | `768` | Good first cut for Thai/English docs, lower Neon storage/index cost |
| `EMBEDDING_DISTANCE` | `cosine` | Matches normalized semantic retrieval behavior |
| `GOOGLE_AI_STUDIO_API_KEY_SECRET_NAME` | env name only | Runtime resolves the actual key from Secret Manager |
| `GOOGLE_CLOUD_PROJECT` | env name only | Required to address the correct Secret Manager project |

Implementation note: if the cloud project only exposes `gemini-embedding-001`, keep the same abstraction and dimension setting. For non-default dimensions with Embeddings 1, the embedding service must normalize vectors before storing or searching.

| Option | Pros | Cons | When to choose |
|---|---|---|---|
| Google AI Studio embeddings | Fits existing Gemini/Tier 1 direction, owner-approved cloud API path | Requires Secret Manager wiring and model/dimension lock | **Chosen for Phase 16** |
| OpenAI embeddings | Strong multilingual retrieval, stable APIs | Cost, external dependency outside current owner decision | Fallback only if Google retrieval quality fails eval |
| Local embeddings | No external cost for ingestion | Lower quality and more infra tuning | Good for offline dev/eval only |

Recommended for first implementation: **provider abstraction + Google AI Studio provider only**, not multiple live providers. Use `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION`, `GOOGLE_AI_STUDIO_API_KEY_SECRET_NAME`, and `GOOGLE_CLOUD_PROJECT` env names only.

## Secret Manager Boundary

Production and staging must not read raw provider keys from committed files or frontend environment variables.

```text
Backend startup/request
  -> read GOOGLE_AI_STUDIO_API_KEY_SECRET_NAME
  -> Google Secret Manager access_secret_version(...)
  -> cache secret in process memory with short TTL
  -> construct embedding client server-side only
```

Rules:

- Frontend never sees `GOOGLE_API_KEY` or any AI Studio key.
- Docs and logs show provider/model/secret name only, never secret value.
- Local development may use `GOOGLE_API_KEY` from an uncommitted local `.env`, but production path stays Secret Manager.
- Secret Manager access failure must fail closed: no embedding call, no fake vector, return provider configuration error.
- Phase 15 governance must run before any Secret Manager read that leads to a provider call.

## Retrieval Flow

1. Validate request and authenticate user.
2. Run Phase 15 governance for `request_kind="rag_query"`.
3. Resolve Google AI Studio credential through Secret Manager.
4. Normalize Thai/English query without LLM if possible.
5. Embed query with Google AI Studio using the configured model/dimension.
6. Retrieve top 10 vector matches from global chunks.
7. Add optional live project context if `project_id` is present and user has access.
8. Rerank top 10 to top 5 using keyword overlap at MVP; cross-encoder can come later.
9. Assemble prompt with only retrieved chunks and live context.
10. Call Tier 2 model for answer.
11. Return answer with citations and confidence notes.
12. Update request log token counts and latency.

## API Surface Draft

```text
POST /api/v1/rag/query
  body:
    {
      "project_id": "uuid | null",
      "question": "string",
      "mode": "explain_validation | catalog_help | general_engineering",
      "discipline": "architecture | electrical | sanitary | civil | null"
    }

  response:
    {
      "answer": "string",
      "citations": [
        {
          "chunk_id": "uuid",
          "source_title": "string",
          "source_uri": "string",
          "section_path": "string",
          "score": 0.0
        }
      ],
      "governance": {
        "remaining_count": 49,
        "reset_at": "datetime"
      }
    }
```

Do not expose a direct frontend provider call. Frontend calls backend only.

## Suggested File Placement

```text
src/ai/rag/
  __init__.py
  chunking.py
  ingestion.py
  retrieval.py
  rerank.py
  prompts.py
  service.py

src/backend/app/api/
  rag.py

src/backend/app/schemas/
  rag.py

src/database/migrations/versions/
  013_rag_pgvector_document_chunks.py

src/docs/operations/
  RAG_INGESTION_RUNBOOK.md

scratch/
  rag_eval_queries.md
  rag_ingest_dry_run_results.json
```

## Migration 013 Draft Intent

Embedding provider/dimension is now selected for the first implementation: Google AI Studio, `gemini-embedding-2`, `768` dimensions.

- Enable `vector` extension if available.
- Convert or add `embedding vector(768)` on `bim.document_chunks`.
- Add `source_type`, `source_uri`, `source_title`, `section_path`, `content_hash`, and metadata indexes if missing.
- Add an HNSW cosine index after initial ingestion quality is confirmed; exact search is acceptable for the first dry run.
- Keep downgrade safe enough for local/dev; production downgrade should not silently delete indexed knowledge.

## Evaluation Set

Create at least 10 eval questions before implementation:

| # | Query | Expected source family |
|---:|---|---|
| 1 | ทำไม voltage drop ถึงเกิน limit ในวงจรนี้? | Electrical standard + calc result context |
| 2 | owner เห็น engineer_only field ได้แค่ไหน? | Governance/RBAC/Property status docs |
| 3 | เอกสารไหนอยู่ใน Owner Pack? | Handoff document generation section |
| 4 | LOD 100 กับ LOD 200 ต่างกันอย่างไร? | Handoff + default/LOD docs |
| 5 | ทำไม chat message ไม่ใช่ source of truth? | ADR/project spec docs |
| 6 | validation warning อธิบายได้ไหมแต่ตัดสิน pass/fail ได้ไหม? | AI governance + validation docs |
| 7 | ใช้ catalog entry อย่างไรกับ Type Catalog? | ADR-012 + catalog docs |
| 8 | RAG อ่าน project data แล้วแก้ข้อมูลได้ไหม? | Read-only RAG rule |
| 9 | contractor ใช้ AI Q&A ได้ไหม? | AI governance quota docs |
| 10 | เอกสาร stale คืออะไร? | Handoff document policy |

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Source docs contain duplicates or old versions | Wrong citations | Source allowlist and precedence rules before ingestion |
| Mixed Thai mojibake in older docs | Poor retrieval | Normalize encoding or exclude corrupted sections |
| Provider dimension changes | Migration churn | Lock provider/model/dimension in env and docs |
| RAG answers sound authoritative | Liability risk | Add answer disclaimer and keep validation/sign-off boundaries explicit |
| Project data embedded too early | Stale or leaked context | Start with global docs, fetch project context live only |
| Governance logs lack token update | Cost blind spot | Ensure post-answer token usage update path before public route |

## Acceptance Checklist For Implementation

- [ ] Phase 15 governance accepted and committed.
- [ ] `document_chunks` target schema confirmed.
- [ ] Embedding provider/model/dimension selected.
- [ ] Source allowlist approved.
- [ ] Ingestion dry run reports chunk counts and skipped files.
- [ ] Retrieval eval set created before LLM answer generation.
- [ ] API returns citations for every answer.
- [ ] No RAG endpoint works without auth + governance gate.
- [ ] No frontend direct AI/provider calls.
- [ ] No fake retrieval fixtures in commit-ready code.

## Recommended Next Step

Do not implement the full RAG runtime yet. First create a short source allowlist and ingestion dry-run script that only reports:

- file/table source
- section count
- estimated chunks
- skipped sections and why
- encoding problems
- duplicate source candidates

That gives the owner a visible corpus map before any paid embedding call.
