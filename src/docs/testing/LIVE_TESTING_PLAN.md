# SCAFFOLD Live Testing Plan

> **Status**: Draft — 2026-05-14
> **Author**: Cipher (GLM 5.1) with Claude Opus + GPT-5.5 advisory
> **Goal**: Catch 80% of production bugs before users hit them

---

## 1. Current State

| What | Status |
|------|--------|
| CI unit tests | `pytest` (backend) + `vitest` (frontend) — running in CI |
| AI tests | `ruff lint` only — no runtime tests |
| Post-deploy smoke | `scratch/test_post_deploy_brief.py` — **BROKEN** (`@scaffold.test` reserved domain) |
| Golden eval | `src/ai/rag/golden_eval.py` exists — loads YAML cases but **not wired into CI** |
| Golden YAML file | **MISSING** — `golden_eval.py` references `src/RAG Knowledge/qa/golden_test_cases.yaml` which does not exist |
| Staging env | **MISSING** — no separate staging deployment |
| Test JWT path | **MISSING** — no service-account token minting for synthetic monitoring |
| Coverage | **~15% production confidence** |

### Critical Gaps (fix before anything else)

1. **No staging environment** — cannot do live testing against non-prod
2. **Broken smoke test** — `@scaffold.test` is a reserved TLD (RFC 2606), email-validator rejects with 422
3. **No golden YAML** — `golden_eval.py` loads from path that doesn't exist
4. **No test JWT issuance** — cannot mint short-lived tokens for monitoring
5. **No OpenAPI spec published** — Schemathesis needs a URL to consume

---

## 2. Testing Pyramid — 5 Layers

```
           ╱  L4  ╲         E2E + Visual + Load (nightly)
          ╱────────╲        Playwright + k6
         ╱   L3     ╲       Cross-service integration
        ╱────────────╲      pytest + httpx
       ╱     L2       ╲     RAG quality eval
      ╱────────────────╲    Golden cases + LLM-judge
     ╱       L1         ╲   API contract testing
    ╱────────────────────╲  Schemathesis + auth matrix
   ╱         L0          ╲  Synthetic health probes
  ╱────────────────────────╲ curl + GCP Uptime Checks
```

| Layer | Scope | # Tests | Frequency | Coverage |
|-------|-------|---------|-----------|----------|
| **L0** | Health probes | 8 | every 60s | 10% |
| **L1** | API contract | 60–90 | every PR | 20% |
| **L2** | RAG quality | 40–60 cases | nightly | 20% |
| **L3** | Integration | 25–35 | every PR (staging) | 15% |
| **L4** | E2E + visual + load | 30 flows | nightly + pre-release | 15% |
| | | **~280** | | **~80%** |

---

## 3. L0 — Synthetic Health Probes

**Goal**: Know within 60 seconds if anything is DOWN.

**8 probes** — run from GCP Cloud Monitoring Uptime Checks (3 regions):

| # | Probe | Expected |
|---|-------|----------|
| 1 | `GET gateway/health` | 200 within 2s |
| 2 | `GET gateway/ready` | 200 (checks DB + RAG reachable) |
| 3 | `GET rag/health` | 200 within 2s |
| 4 | `GET rag/ready` | 200 (checks Gemini API key valid) |
| 5 | `GET frontend/` | 200 + HTML contains `<div id="root">` |
| 6 | `GET frontend/assets/index-*.js` | 200 (no stale cache) |
| 7 | Signed JWT round-trip: gateway → RAG | 200 |
| 8 | DB connectivity canary: `SELECT 1` on Neon | 200 |

### What to build

- Add `/ready` endpoint to gateway and RAG (different from `/health` — readiness checks downstream deps)
- Wire GCP Uptime Checks → Slack webhook alert on 2 consecutive failures

### Action items

- [ ] Add `/ready` to gateway — check Neon `SELECT 1` + RAG `/health` reachable
- [ ] Add `/ready` to RAG — check Gemini API key via lightweight dry-run
- [ ] Create GCP Uptime Checks for all 8 probes
- [ ] Wire Slack alerting

---

## 4. L1 — API Contract & Schema Testing

**Goal**: All 25 endpoints respond correctly, conform to OpenAPI, handle auth.

### Tool: Schemathesis

Schemathesis reads FastAPI-generated OpenAPI spec and auto-generates property-based tests.

```bash
schemathesis run https://<GATEWAY_URL>/openapi.json \
  --checks all \
  --hypothesis-max-examples 30 \
  --auth-type Bearer \
  --header "Authorization: Bearer $TEST_JWT" \
  --workers 4
```

**What it catches**:
- 500s on edge-case inputs (empty strings, huge numbers, Unicode, SQL-ish payloads)
- Response schema violations
- Missing required fields
- Wrong status codes

### Auth Matrix Tests (~20 pytest cases)

For each protected endpoint, test 5 auth states:

| State | Expected |
|-------|----------|
| No token | 401 |
| Expired token | 401 |
| Valid token, wrong user's project | 403 |
| Valid token, correct user | 200 |
| Malformed JWT | 401 |

Parametrize across 25 endpoints × 5 states = 125 checks in ~20 test functions.

### Action items

- [ ] Publish OpenAPI spec to a known URL (FastAPI auto-generates `/openapi.json`)
- [ ] Add Schemathesis to CI pipeline (PR-triggered, runs against staging)
- [ ] Write auth matrix pytest suite
- [ ] Create test JWT minting endpoint (service-account-gated, 5-minute tokens)

---

## 5. L2 — RAG Quality Evaluation (highest ROI)

**Goal**: Thai construction text → correct structured spec extraction, reliably.

### Why this matters most
- RAG is the core value proposition
- LLM behavior is non-deterministic — regression testing is essential
- Thai NLP has unique edge cases (numerals, no spaces, mixed units)

### Structure: 4 sub-checks per golden case

#### Check 1: Liveness & latency
- Response received (no timeout, no 500)
- p95 latency < 30s, p50 < 12s

#### Check 2: Structural conformance (deterministic)
```python
REQUIRED_FIELDS = ["building", "floors", "rooms", "materials", "dimensions"]
assert all(f in response for f in REQUIRED_FIELDS)
assert isinstance(response["floors"], list)
```

#### Check 3: Value sanity (deterministic guardrails)
```python
assert 20 <= response["building"]["area_sqm"] <= 10000
assert 1 <= len(response["floors"]) <= 200
assert all(r["area_sqm"] > 0 for r in response["rooms"])
# Thai text present
assert any(0x0E00 <= ord(c) <= 0x0E7F for c in response["building"]["name"]) \
    or response["building"]["name"].isascii()
```

#### Check 4: Semantic correctness (LLM-as-judge, secondary only)

**⚠️ Key insight from GPT-5.5**: Do NOT use Gemini Flash to judge Gemini Pro — shared model-family bias creates correlated blind spots. Use rule-based validation as PRIMARY gate.

**Approach**:
1. Deterministic checks (1–3 above) are the PRIMARY quality gate
2. LLM-as-judge is SECONDARY — use a different model family if possible
3. For each case, store `expected_summary` in Thai
4. Judge prompt: "Does the extraction faithfully represent the expected meaning?"
5. Run 3 times per case (self-consistency), require ≥2/3 pass
6. Pin judge model version, temperature=0

### Thai NLP Edge Cases to Cover

Golden cases MUST cover these patterns:

| Category | Example |
|----------|---------|
| Thai numerals vs Arabic | `สามชั้น`, `3 ชั้น`, `ชั้น ๓` |
| No-space Thai text | `อาคารพักอาศัยสามชั้นมีห้องน้ำสองห้อง` |
| Mixed Thai/English | `steel frame`, `พื้น concrete`, `scaffold ชั้น` |
| Unit variants | `เมตร`, `ม.`, `m`, `ตร.ม.`, `sq.m.` |
| Ambiguous floor language | `ชั้นล่าง`, `ชั้นบน`, `ต่อเติมชั้นสอง` |
| Material synonyms | `เหล็ก`, `เหล็กกล่อง`, `ท่อเหล็ก`, `นั่งร้าน` |
| Negation | `ไม่รวมชั้นดาดฟ้า`, `ไม่มีห้องน้ำ` |
| Informal contractor language | typos, abbreviations |
| Safety-critical values | height, load, span, scaffold type |
| Long messy briefs | chat-message-style input |
| Under-specified briefs | model should ask clarification or return partial confidence |

### RAG Metrics to Track

| Metric | Target | Why |
|--------|--------|-----|
| `rag_pass_rate` | ≥95% | Overall quality |
| `rag_p95_latency_seconds` | <30s | User experience |
| `rag_structural_failure_rate` | 0% | Schema conformance |
| `rag_sanity_failure_rate` | <5% | Value reasonableness |
| `rag_semantic_judge_score` | ≥0.85 | Semantic faithfulness |
| `rag_hallucination_rate` | <5% | No fabricated values |
| `rag_tokenization_failure_rate` | 0% | Thai NLP reliability |
| `rag_cost_per_eval` | track | Budget control |

### pythainlp Tokenization Tests (separate, fast)

Test directly, not through Gemini:

```python
@pytest.mark.parametrize("text,expected_tokens", [
    ("อาคาร 3 ชั้น", ["อาคาร", " ", "3", " ", "ชั้น"]),
    ("ตร.ม.", [...]),
    # 20+ cases covering numerics, units, edge whitespace
])
def test_tokenization(text, expected_tokens):
    from pythainlp.tokenize import word_tokenize
    assert word_tokenize(text, engine="newmm") == expected_tokens
```

### Action items

- [ ] Create `src/RAG Knowledge/qa/golden_test_cases.yaml` with initial 20 cases
- [ ] Write `src/ai/tests/test_golden_eval_runner.py` — deterministic checks (1–3) as CI gate
- [ ] Write nightly LLM-judge harness (check 4) as separate GitHub Action
- [ ] Write pythainlp tokenization test suite
- [ ] Wire `golden_eval.py` into `nightly-rag-eval` GitHub Action
- [ ] Add custom metrics to Cloud Monitoring dashboard

---

## 6. L3 — Cross-Service Integration

**Goal**: Gateway ↔ RAG ↔ Neon wired correctly in deployed environment.

### Key flows (~30 tests)

```
 1. Register → login → JWT → create project (full happy path)
 2. Submit Thai brief → gateway proxies to RAG → result persisted → retrievable
 3. JWT issued by gateway is accepted by RAG (cross-service trust)
 4. JWT signed with wrong key rejected by RAG (negative case)
 5. Project owned by user A invisible to user B (multi-tenancy)
 6. Concurrent brief submissions don't corrupt state
 7. pgvector similarity search returns results in correct order
 8. Export DXF returns valid DXF bytes (magic-number check)
 9. Export BOQ Excel returns valid xlsx (openpyxl can open it)
10. Calculator endpoints return numerically correct values
```

### Fix the broken smoke test first

```python
# BEFORE (broken):
test_email = f"ci-smoke-{uuid.uuid4().hex[:8]}@scaffold.test"  # .test is reserved!

# AFTER (fixed):
test_email = f"ci-smoke-{uuid.uuid4().hex[:8]}@scaffold-ci.example.com"
```

`.example.com` is RFC 2606 reserved for testing — email-validator accepts it.

### Action items

- [ ] Fix `scratch/test_post_deploy_brief.py` — change `@scaffold.test` → `@scaffold-ci.example.com`
- [ ] Stand up staging environment (separate Cloud Run revisions + Neon branch)
- [ ] Write integration test suite (`pytest` + `httpx` against staging)
- [ ] Add `seed_test_user` + `purge_test_user` admin endpoints (service-account-gated)

---

## 7. L4 — E2E, Visual, and Load

### 7.1 E2E: Playwright

**15 critical user flows**:

| # | Flow | Why Critical |
|---|------|-------------|
| 1 | Anonymous loads landing page | Catches GCS deploy failures |
| 2 | Register → verify email → first login | Onboarding |
| 3 | Login → dashboard renders projects | Auth + data fetch |
| 4 | Create project → enter brief mode | Core entry |
| 5 | Submit Thai brief → see extraction | Core value proposition |
| 6 | Edit extracted spec → save | Edit loop |
| 7 | Generate DXF preview on canvas | Visual generation |
| 8 | Export DXF download | File delivery |
| 9 | Export BOQ Excel download | File delivery |
| 10 | Logout → protected route redirects | Session handling |
| 11 | Refresh token flow | Long sessions |
| 12 | 404 / unknown route | SPA routing |
| 13 | Mobile viewport: brief mode usable | Responsive |
| 14 | Slow network (3G throttle) | Resilience |
| 15 | Two users parallel: isolation holds | Multi-tenancy UI |

### 7.2 Visual Testing

**10 visual snapshots** (Playwright screenshots + pixel diff):

| Screen | What to check |
|--------|--------------|
| Landing page | Hero renders, no blank |
| Login form | Form fields visible |
| Dashboard empty | Empty state message |
| Dashboard with projects | Project cards render |
| Brief mode initial | Chat input visible |
| Brief mode mid-conversation | Messages rendered |
| Canvas with floor plan | Drawing visible |
| BOQ table preview | Table renders |
| Settings page | Form visible |
| Error toast | Toast appears |

**DXF visual validation**: Rasterize generated DXF to PNG (`ezdxf` + matplotlib), compare against golden PNGs for 5 reference specs.

### 7.3 Load Testing: k6

**5 scenarios** (weekly, not per-PR):

| Scenario | Load | SLO |
|----------|------|-----|
| Login spike | 100 RPS × 2min | p95 < 800ms, error < 1% |
| Brief submission | 10 RPS × 5min | p95 < 30s, error < 2% |
| Project list | 200 RPS × 2min | p95 < 400ms |
| DXF export | 5 RPS × 3min | p95 < 10s |
| Mixed realistic | 50 VUs × 10min | composite |

### Action items

- [ ] Set up Playwright test project (5 critical flows first)
- [ ] Add visual snapshot baselines (10 screens)
- [ ] Write k6 load scripts (5 scenarios)
- [ ] Create DXF → PNG rasterizer for visual regression

---

## 8. CI/CD Wiring

### PR pipeline (~15 min)

```
PR opened
  ├─ L0 probes against current prod (sanity)              ~30s
  ├─ Unit tests (existing pytest + vitest)                 ~2min
  ├─ Deploy to ephemeral staging (Cloud Run revision)      ~3min
  ├─ L1 Schemathesis + auth matrix against staging         ~3min
  ├─ L3 integration against staging                        ~4min
  ├─ L4 Playwright smoke (5 critical flows only)           ~3min
  └─ Total: ~15 min
```

### Merge to main

```
Merge to main
  ├─ Deploy to staging
  ├─ Full L4 (15 flows + 10 visual)                        ~8min
  ├─ Auto-promote to prod on green
  └─ Post-deploy L0 + L3 smoke against prod                ~2min
```

### Nightly (03:00 Bangkok time)

```
Nightly
  ├─ L2 RAG full eval (40–60 cases)                        ~8min
  ├─ L4 weekly: k6 load (Sundays)                          ~15min
  └─ Dashboard publish + Slack digest
```

---

## 9. Implementation Priority — What to Do This Week

### Day 1–2: Foundation
1. **Stand up staging environment** — Neon branch + separate Cloud Run revisions
2. **Fix broken smoke test** — `@scaffold.test` → `@scaffold-ci.example.com`

### Day 3: Highest ROI
3. **Create golden YAML** — `src/RAG Knowledge/qa/golden_test_cases.yaml` with 20 initial cases
4. **Wire `golden_eval.py` into nightly GitHub Action** — this is the single highest-ROI change

### Day 4: API coverage
5. **Add Schemathesis to PR pipeline** against staging — guaranteed to find bugs in week 1
6. **Add `/ready` endpoints** to gateway and RAG

### Day 5: E2E start
7. **Write 5 Playwright flows** (flows #1, #3, #4, #5, #7 from the table)

**Result**: ~50% coverage in one week. The remaining 30% is methodical buildout over the following month.

---

## 10. Risks & Trade-offs

| Risk | Mitigation |
|------|-----------|
| L2 is expensive (60 cases × 4 calls = 240 Gemini calls/night) | Budget ~$5–15/night — worth it for core value prop |
| LLM-as-judge is non-deterministic | Pin model version, temperature=0, require 2/3 consistency |
| Same-model judge bias (Gemini judging Gemini) | Use deterministic checks as PRIMARY gate; LLM-judge as SECONDARY |
| Flaky tests erode trust | Quarantine flakes to non-blocking lane immediately; fix root cause |
| Visual tests high maintenance | Limit to 10 stable screens; don't snapshot dynamic data |
| Staging ≠ Prod | Always run L0 + L3 smoke post-deploy in prod too |

---

## 11. Modern 2026 Tooling Reference

| Tool | Use Case | Status |
|------|----------|--------|
| **Schemathesis** | API contract fuzzing from OpenAPI | Recommended — L1 |
| **Playwright** | Browser E2E testing | Recommended — L4 |
| **k6** | Load/performance testing | Recommended — L4 weekly |
| **promptfoo** | Prompt/model regression eval | Consider for L2 — eval-as-code |
| **Percy** | Visual pixel diff | Consider for L4 — PR approval flow |
| **Stryker** | Mutation testing | Consider for auth + calculator modules |
| **Tracetest** | Trace-based testing (OpenTelemetry) | Future — assert on spans not just responses |
| **Braintrust / LangSmith** | LLM eval platform | Consider if self-hosted judge becomes unwieldy |

---

## 12. Test Infrastructure Prerequisites

Before any layer works, these must exist:

| Prerequisite | Status | Action |
|-------------|--------|--------|
| Staging environment | ❌ Missing | Provision `*-staging` Cloud Run + Neon branch |
| Test JWT minting | ❌ Missing | Service-account-gated admin endpoint |
| Golden YAML file | ❌ Missing | Create `src/RAG Knowledge/qa/golden_test_cases.yaml` |
| `/ready` endpoints | ❌ Missing | Add to gateway + RAG |
| OpenAPI spec URL | ⚠️ Auto-generated | Verify `/openapi.json` accessible |
| Smoke test domain | ❌ Broken | `@scaffold.test` → `@scaffold-ci.example.com` |
| Branch protection | ⚠️ Partial | `dismiss_stale_reviews` needs manual restore |

---

*This plan synthesizes recommendations from Claude Opus (architecture/strategy), GPT-5.5 (AI/RAG testing), and Cipher (domain knowledge — Thai construction, SCAFFOLD architecture).*
