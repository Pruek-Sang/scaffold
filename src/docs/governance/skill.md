# SCAFFOLD Subsystem Execution Playbook

> **Mandatory read โ€” complements the Constitution with per-subsystem execution best practices.**
> Every agent must follow the playbook section matching their assigned subsystem.

---

## 1. Backend (`src/backend/`)

### Before writing:
- Read `src/docs/openapi/` (if exists) for API contracts.
- Read `src/database/schemas/` for existing models.
- Confirm the phase plan specifies API design (REST, GraphQL, or gRPC).

### During implementation:
- Every endpoint must have: **validation** (Pydantic/serde) + **auth** check + **error handler**.
- Use dependency injection for DB sessions, auth, and config โ€” never hardcode.
- Write typed request/response models. Avoid `Dict[str, Any]` unless wrapping external APIs.
- Keep business logic out of route handlers โ’ delegate to service layer.

### CRUD + Auth Verification (REQUIRED before handoff):
```
1. Can unauthenticated user access? โ’ Must return 401/403.
2. Can user A access user B's resource? โ’ Must enforce ownership scoping.
3. Create returns 201 with Location header? โ’ Must.
4. Update returns 200 with full resource body? โ’ Must.
5. Delete returns 204 with no body? โ’ Must.
6. List returns paginated results (cursor or page)? โ’ Should.
```
If any check fails, fix before handoff. Do not defer.

### Test expectations:
- At minimum: **1 happy path + 1 auth failure + 1 validation failure** per endpoint.
- Use factory fixtures, not real database in unit tests (use mock or test DB).
- Test file must live alongside code: `src/backend/app/api/tests/test_<endpoint>.py`.

---

## 2. Frontend (`src/frontend/`)

### Before writing:
- Read `src/docs/openapi/` to understand the API contract being consumed.
- Read the UI-SPEC.md from the phase plan (if applicable).
- Confirm the component tree and state management approach.

### During implementation:
- Components: one file per component. Keep presentation vs. container separate.
- State: use React hooks (useState/useReducer) or a global store (Zustand/Redux) โ€” never prop-drill more than 3 levels without justification.
- API calls: centralize in `src/frontend/src/services/`. Do not inline `fetch` in components.
- Error states: every data-fetching component must render loading, empty, error, and success states.
- Accessibility: semantic HTML, proper ARIA labels, keyboard navigation.

### Test expectations:
- Component rendering tests for each state (loading, error, empty, populated).
- Don't test implementation details โ€” test user-facing behavior (text visible, button clickable).

### Verification before handoff:
```
1. All states visible (loading โ’ error โ’ empty โ’ data) โ€” cycle through manually or in test.
2. Responsive at 375px, 768px, 1024px, 1440px.
3. No console errors/warnings in dev mode.
4. API errors surface user-readable messages (not raw JSON or stack traces).
```

---

## 3. AI / RAG (`src/ai/`)

### Before writing:
- Read `src/docs/rag_knowledge/` for the knowledge base structure.
- Understand the chunking strategy (token-based, semantic, sliding window).
- Confirm the embedding model and vector store (FAISS, PGVector, etc.).

### RAG Implementation Rules:
1. **Real chunking, real retrieval** โ€” The pipeline must call actual chunking logic and actual vector search. No mock `retrieve_top_k` that returns hardcoded results.
2. **Chunk overlap** โ€” Default to 10-15% overlap between chunks to avoid boundary drop. Document the overlap strategy.
3. **Metadata preservation** โ€” Every chunk must carry: source document path, chunk index, page/section reference if available.
4. **Retrieval diversity** โ€” If using top-k, apply MMR (Maximum Marginal Relevance) or a diversity re-ranker to avoid near-duplicate results.
5. **Reranking** โ€” After vector retrieval, run a cross-encoder reranker (or at minimum a keyword overlap filter) before passing to LLM context.

### Truthfulness (Reinforced from Constitution):
- **No fake chunks** โ€” Every chunk must be derived from a real document in the knowledge base.
- **No fake retrieval** โ€” If you say "retrieved 3 chunks", the code must have called the retrieval function.
- **No hallucinated citations** โ€” Never output a citation to a document that was not actually retrieved.
- **Chunk IDs must be traceable** โ€” A retrieved chunk's ID must let the reader find the original source.

### Evaluation requirements:
- Retrieval recall@k and precision@k must be measurable. Include an eval script in `src/ai/tests/`.
- Test with at least 3 queries per document category.
- Log actual retrieval latency (p95 should be < 500ms for local FAISS, < 2s for remote vector DB).

### Pipeline structure:
```
Document โ’ Chunker โ’ Embedder โ’ Vector Store
                                    โ“
Query โ’ Embedder โ’ Vector Search โ’ Reranker โ’ LLM Context Builder โ’ LLM โ’ Response
```
Every arrow must be a real function call. No shortcuts.

---

## 4. Database (`src/database/`)

### Before writing:
- Read `src/database/schemas/` for existing models.
- Read `src/database/migrations/` for migration history.
- Confirm whether the environment uses PostgreSQL (production) or SQLite (dev).

### Migration Rules:
1. **Reversible** โ€” Every migration must have both `up` and `down`. No destructive-only migrations.
2. **Named with timestamp or sequential number** โ€” Follow existing convention in `migrations/`.
3. **Idempotent** โ€” Running the same migration twice must be safe (`IF NOT EXISTS`, `CREATE OR REPLACE`, etc.).
4. **No data loss without approval** โ€” Dropping a column or table requires explicit phase plan approval. Do not do it unilaterally.

### Seed Data:
1. **Deterministic** โ€” Seeds must produce the same output every time. No random UUIDs, no `NOW()` in primary/foreign key fields. Use fixed IDs.
2. **Referentially intact** โ€” Foreign keys must chain correctly. Seed parent rows before children.
3. **Environment-aware** โ€” Seeds for dev should be realistic but small (< 100 rows per table). No production data in dev seeds.
4. **Self-contained** โ€” A seed file must be runnable standalone (no cross-file dependencies unless documented).

### Verification before handoff:
```
1. Migration up succeeds โ’ migration down succeeds (round-trip).
2. Seeds produce deterministic output on both up and down.
3. SELECT query on all seeded tables returns expected row counts.
4. No orphaned foreign keys.
```

---

## 5. Deploy / CI (`src/deploy/`)

### Before writing:
- Read `.github/workflows/` for existing CI pipelines.
- Read `Docker/` for existing build configurations.
- Confirm the deployment target (local Docker, staging, prod K8s).

### Rules:
- All secrets must be injected via environment variables or secrets manager โ€” never baked into images.
- Docker images must be tagged with both `latest` and a unique version/commit-sha tag.
- Terraform: use remote state (S3/Backend), never local. Tag all resources.
- CI: every pipeline must have a `dry-run` / `plan-only` mode for PRs.

### Verification before handoff:
```
1. docker-compose up builds and starts all services.
2. Health check endpoint returns 200.
3. CI pipeline runs green in dry-run mode.
4. Terraform plan shows expected changes (no unexpected destroys).
```

---

## 6. Shared (`src/shared/`)

### Purpose:
- Types, constants, utility functions reused across subsystems.

### Rules:
- **No business logic** in shared code โ€” shared is for contracts and helpers only.
- **No runtime dependencies** unless they are already project-wide (e.g., pydantic).
- **Tested** โ€” every utility function needs at minimum a happy-path test.

### Verification before handoff:
```
1. Imported successfully by at least 2 subsystems (backend + frontend or backend + ai).
2. No circular imports.
3. No side effects on import.
```

---

## 7. Docs (`src/docs/`)

### Purpose:
- Specs, plans, architecture decisions, domain knowledge, governance.

### Rules:
- Every doc must have a clear audience (humans, agents, or both).
- Agent-facing docs must be structured for efficient reading: tables, bullet lists, hierarchical headings. Avoid prose walls.
- Use `90_TEMPLATES/` as starting points for decisions, notes, and wiki entries.
- Keep the README index up to date when adding new doc folders.
- **Do not put runtime configuration, build scripts, or credentials in docs.**

### Verification before handoff:
```
1. Discoverable โ€” listed in src/docs/README.md or referenced from AGENTS.md.
2. No broken wikilinks or relative paths.
3. File follows naming convention (UPPER_SNAKE_CASE.md for specs, kebab-case for folders).
4. Readable in plain text (no HTML-only content).
```

---

## 8. Test-Failure Recovery Protocol

> **When local tests fail, follow this exact sequence. Do not guess.**

```
Step 1: REPRODUCE
  โ’ Run the failing test(s) 3 times. Is it flaky or deterministic?

Step 2: ISOLATE
  โ’ Identify the specific assertion that fails. What is the expected value vs. actual value?

Step 3: INSPECT THE SMALLEST DIFF
  โ’ Look at git diff for the files involved in the test.
  โ’ Run `git log --oneline -5` to understand recent changes.
  โ’ Check if the test was already failing before your changes (git stash, run test, git stash pop).

Step 4: DIAGNOSE
  โ’ Is the test wrong (stale expectation)? Fix the test.
  โ’ Is the code wrong (logic error)? Fix the code.
  โ’ Is the environment wrong (missing dep, wrong DB)? Fix the environment.

Step 5: FIX
  โ’ Apply the smallest possible fix. One assertion change, one logic guard, one import.

Step 6: RERUN
  โ’ Run only the failing test file first. If it passes, run the full test suite.
  โ’ If it still fails, go back to Step 2.

Step 7: BROADEN (only after success)
  โ’ Now broaden scope: run integration tests, lint, type checks.
  โ’ If any of these fail, apply the same narrow-fix protocol.
```

**Do not skip steps. Do not "try random fixes." Do not add `noqa` or `# type: ignore` unless you can explain exactly why it's safe.**

---

*Execution playbook v1.0 โ€” Effective immediately for all subsystem agents.*
