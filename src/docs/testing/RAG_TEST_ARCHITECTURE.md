# RAG Test Architecture — SCAFFOLD

> Adapted from ACA_Mozart RAG testing patterns, downscaled for SCAFFOLD scope.
> Last updated: 2026-05-15

---

## 1. Testing Layers

SCAFFOLD uses a 4-layer testing architecture for the RAG pipeline:

| Layer | Scope | Environment | Frequency |
|-------|-------|-------------|-----------|
| **L0** | Backend unit tests | CI (isolated PG) | Every push |
| **L1** | API integration tests | Post-deploy (live gateway) | Every deploy |
| **L2** | RAG golden eval | Post-deploy (live gateway) | Biweekly (1st/15th) |
| **L3** | Browser E2E | Post-deploy (live frontend+gateway) | Every deploy |

### L0 — Backend Unit Tests
- **Location:** `src/backend/tests/`
- **What:** Brief contract mapping, Thai preprocessing, schema validation
- **Runs in:** CI Required workflow (backend-test-gate)
- **No mocks** — uses real PostgreSQL (pgvector) service container

### L1 — API Integration Tests
- **Location:** `scratch/test_post_deploy_integration.py`
- **What:**
  - RAG status endpoint shape verification
  - Brief turn with citation validation (lenient for empty — CI may have no ingested data)
  - RAG search endpoint shape verification
  - Mapping depth, confidence range, follow-up questions validation
- **Runs in:** CD post-deploy-smoke job (after deploy succeeds)
- **Auth:** Module-scoped async fixture (`pytest_asyncio.fixture`) — one test user per run

### L2 — RAG Golden Eval
- **Location:** `src/ai/tests/test_golden_eval_runner.py` + `src/RAG Knowledge/qa/golden_test_cases.yaml`
- **What:** 20 curated Thai construction test cases across 8 categories
- **Categories:** residential_basic, commercial, scaffolding, thai_numerals, mixed_language, negation, underspecified, long_messy
- **Runs in:** Biweekly scheduled workflow (`nightly-rag-eval.yml` — 1st/15th at 03:00 BKK)
- **Validation:** 4 fuzzy checks per case — mapping key presence, mapping value type, retrieval topic match, follow-up question relevance

### L3 — Browser E2E
- **Location:** `src/frontend/e2e/live-integration.spec.ts`
- **What:**
  - Register → login → dashboard verification
  - Brief Mode: navigate, type query, wait for RAG response (30s timeout)
  - Catalog: search, console error detection
- **Runs in:** CD post-deploy-smoke job
- **Single test flow** — shared browser context preserves auth across steps

---

## 2. Golden Test Case Schema (Adapted from ACA_Mozart)

Each golden test case follows this structure:

```yaml
tests:
  - id: "TC-001"
    intent: "residential_basic"
    input: "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตร.ว."
    expected_mapping:
      building_type: "บ้านเดี่ยว"
      floors: "2"
      bedrooms: "3"
      bathrooms: "2"
      budget: "2500000"
      land_area: "50"
    expected_retrieval:
      - "residential"
      - "house"
      - "budget_constraint"
    must_ask:
      - "ความกว้างและความยาวของที่ดิน"
    forbidden: []
```

### Validation Rules (3-Layer, from ACA_Mozart)

| Layer | Check | Pass Criteria |
|-------|-------|---------------|
| **L0 — Structure** | Response shape | All required fields present (mapping, citations, follow_up_questions, spec_generated, mode, confidence) |
| **L1 — Parameter Extraction** | Mapping accuracy | All `expected_mapping` keys present with correct types |
| **L2 — Value Sanity** | Confidence & retrieval | Confidence values in [0, 1], retrieval topics match `expected_retrieval` |

### Special Cases (Adapted from ACA_Mozart `QACaseCategory`)

| Category | Description | Expected Behavior |
|----------|-------------|-------------------|
| `thai_numerals` | Thai digit input (๑, ๒, ๓) | Correctly convert and extract |
| `mixed_language` | Thai+English mix | Extract both language parts |
| `negation` | "ไม่รวม", "ไม่มี" | Set exclusion flags, add to `forbidden` list |
| `underspecified` | Vague input ("บ้านสวยๆ") | Generate `must_ask` follow-up questions |
| `long_messy` | Conversational multi-sentence | Extract all parameters despite noise |
| `out_of_scope` | Non-construction queries | `should_refuse: true` — respond gracefully |

---

## 3. ACA_Mozart → SCAFFOLD Adaptation

| Aspect | ACA_Mozart | SCAFFOLD (adapted) |
|--------|-----------|-------------------|
| Test case count | 12 engineering Q&A cases + stress + suite | 20 Thai construction cases |
| Domain | Electrical design (NEC/IEC) | General construction + scaffolding |
| Validation layers | 3 (L0 structure, L1 extraction, L2 sanity) | 3 (same) |
| `should_refuse` flag | Yes (out-of-scope queries) | Not yet — planned for future |
| `should_ask_clarification` flag | Yes (incomplete queries) | Implicit via `must_ask` field |
| RAG pipeline | Full MCP chain (RAG → Adapter → MCP Client → Core) | Simplified: RAG → Brief mapping |
| Embedding modes | Deterministic + Google | Deterministic (none) + Google |
| CI frequency | Per-phase | Every deploy (L1/L3) + biweekly (L2) |

### Key Differences
1. **Volume**: SCAFFOLD uses 20 cases vs ACA_Mozart's 12 + stress — broader coverage of construction types
2. **Scaffolding domain**: TC-007 to TC-010 cover scaffold-specific scenarios (steel, bamboo, mobile, system)
3. **Simpler chain**: No MCP adapter layer — RAG feeds directly into brief mapping
4. **Post-deploy focus**: L1/L3 tests run against live deployed services, not local mock

---

## 4. RAG Boundary & CoT Strategy

### Confidence Tiers
```python
_TIER_CONFIDENCE = {
    "tier1": 0.9,   # regex — high confidence
    "tier2": 0.75,  # pythainlp-enhanced — medium-high
    "tier3": 0.6,   # Gemini fallback — medium
}
```

### Escalation Logic
1. Tier 1 (regex) attempts extraction first
2. If critical fields unresolved → escalate to Tier 2 (pythainlp)
3. If still unresolved → escalate to Tier 3 (Gemini Flash Lite)
4. Follow-up questions generated for any fields remaining after all tiers

### Fallback Strategy
- Empty citations in L1 test: **acceptable** — CI environment may have no ingested knowledge
- Mapping must always be non-empty — at minimum, building_type and floors should be extracted
- Confidence values must be in [0, 1] range — validates tier weighting logic

---

## 5. Test Infrastructure Map

```
CI Required (every push)
├── backend-test-gate
│   ├── Lint (ruff) + Type check (mypy)
│   ├── Alembic migrations on pgvector
│   ├── Seed roles + catalog
│   └── pytest (real PG, no mocks)
├── frontend-test-gate
│   ├── Lint + vitest + build
│   └── Mocked E2E (frontend-smoke.spec.ts)
└── ai-test-gate
    └── Lint (ruff) for src/ai/

CD Deploy (after CI passes)
├── build-push (gateway + RAG images)
├── deploy (Cloud Run + GCS static)
└── post-deploy-smoke
    ├── L0: Brief smoke (test_post_deploy_brief.py)
    ├── L1: API integration (test_post_deploy_integration.py)
    └── L3: Browser E2E (live-integration.spec.ts)

Biweekly (1st/15th 03:00 BKK)
└── L2: RAG golden eval (nightly-rag-eval.yml)
    └── 20 golden cases → golden_eval_runner.py
```

---

## 6. Future Enhancements

1. **`should_refuse` / `should_ask_clarification` flags** — from ACA_Mozart pattern
2. **RAG boundary audit** — consult Claude CLI + GPT CLI on CoT strictness
3. **Playwright storageState** — refactor single test into multi-test with persisted auth
4. **Perf regression tracking** — log `latency_ms` from RAG search, alert on >2x increase
5. **RAG ingest smoke** — auto-ingest before L2 eval to ensure knowledge base is populated
6. **Multi-language cases** — add English-only test cases for mixed-language robustness

---

*Document version: 1.0 — Cipher — 2026-05-15*
