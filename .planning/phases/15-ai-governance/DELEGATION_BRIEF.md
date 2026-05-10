# BRIEF C: Phase 15 — AI Governance Layer

> **Target:** AI implementer (deepseek-coder or equivalent)
> **Goal:** Build Tier 4 governance layer that gates ALL AI requests
> **Stop condition:** All UAT criteria pass, CI green, NO CD deploy

---

## What Exists Today

### Backend Infrastructure (ALREADY LIVE, do NOT modify existing code)
- **FastAPI** app at `src/backend/`
- **Database:** PostgreSQL 16 (Neon), Alembic migrations
- **Auth:** JWT with roles (owner, engineer, contractor) — `src/backend/app/auth/`
- **RBAC:** Role-based access via `require_role()` dependency
- **Audit:** `audit.audit_events` table (append-only)

### Tables Already in DB (from earlier migrations)
- `audit.audit_events` — append-only event log
- `admin.users` — with role assignments
- `admin.roles` — owner, engineer, contractor

### Tables You Must Create (new migration)
- `bim.ai_request_log` — every AI invocation logged
- `bim.ai_token_usage` — daily rollup from ai_request_log
- `bim.edit_quota_state` — per-user-per-project quota tracking

---

## What You Must Build

### 1. Migration 012: AI Governance Tables

```sql
-- bim.ai_request_log (append-only, no UPDATE/DELETE)
CREATE TABLE bim.ai_request_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID REFERENCES bim.projects(id),
    user_id UUID NOT NULL REFERENCES admin.users(id),
    tier VARCHAR(10) NOT NULL,           -- 'tier1', 'tier2', 'tier3', 'tier4'
    request_type VARCHAR(50) NOT NULL,   -- 'brief_extract', 'qa', 'rag_query', 'edit_suggest'
    input_text TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost_estimate_thb NUMERIC(10,6),     -- Thai Baht
    model_used VARCHAR(100),
    governance_decision VARCHAR(20) NOT NULL, -- 'allow', 'deny_quota', 'deny_role', 'deny_tier'
    governance_latency_ms INTEGER,       -- must be < 50ms
    response_snippet TEXT,               -- first 200 chars of response
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Append-only trigger (reject UPDATE/DELETE)
-- Index on (user_id, created_at) for quota lookups
-- Index on (project_id, created_at) for project-scoped queries

-- bim.ai_token_usage (daily rollup)
CREATE TABLE bim.ai_token_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES admin.users(id),
    usage_date DATE NOT NULL,
    tier VARCHAR(10) NOT NULL,
    total_requests INTEGER NOT NULL DEFAULT 0,
    total_input_tokens BIGINT NOT NULL DEFAULT 0,
    total_output_tokens BIGINT NOT NULL DEFAULT 0,
    total_cost_thb NUMERIC(12,4) NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(user_id, usage_date, tier)
);

-- bim.edit_quota_state (per-user-per-project)
CREATE TABLE bim.edit_quota_state (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES admin.users(id),
    project_id UUID NOT NULL REFERENCES bim.projects(id),
    quota_tier VARCHAR(10) NOT NULL,     -- 'A', 'B', 'C', 'D'
    requests_used_today INTEGER NOT NULL DEFAULT 0,
    last_reset_date DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(user_id, project_id)
);
```

### 2. Governance Service (`src/backend/app/services/ai_governance/`)

```python
# governance.py — Core governance decision engine
class AIGovernanceService:
    """
    Tier 4 governance: rule-based, no LLM, <50ms decision time.
    
    Quota tiers per role:
      Owner:      Tier C — 50 Q&A/day (Phase 11 brief: 50 req/day)
      Engineer:   Tier C — 200 Q&A/day (Phase 11 brief: 200 req/day)
      Contractor: Tier C — 0 Q&A/day (always denied)
    
    Decision flow (<50ms):
      1. Check user role → determine tier
      2. Check quota state → requests_used_today vs limit
      3. If over quota → return DENY with reset_at timestamp
      4. If under quota → increment counter, return ALLOW
      5. Log decision to ai_request_log
    
    Cost estimation (Tier 1 Gemini Flash-Lite):
      Input: $0.0000375/1K tokens → ~฿0.0013/1K tokens
      Output: $0.00015/1K tokens → ~฿0.0052/1K tokens
    """
    
    async def check_quota(self, user_id, project_id) -> GovernanceDecision:
        """Check if user can make AI request. Returns in <50ms."""
        
    async def record_usage(self, user_id, project_id, tokens_in, tokens_out, ...) -> None:
        """Record actual usage after AI call completes."""
        
    async def get_daily_usage(self, user_id) -> DailyUsageSummary:
        """Get today's usage summary for a user."""
```

### 3. Governance Middleware (`src/backend/app/middleware/ai_governance.py`)

FastAPI dependency that:
- Intercepts any request to `/api/v1/ai/*` or `/api/v1/brief/*`
- Calls `governance.check_quota()`
- If DENY → returns 429 with body: `{"error": "E429003", "message": "AI request quota exceeded", "reset_at": "2026-05-12T00:00:00+07:00"}`
- If ALLOW → passes through, records usage after response

### 4. API Routes (`src/backend/app/api/ai_governance.py`)

```
GET /api/v1/ai/quota
  → Returns current user's quota state: {tier, requests_used_today, requests_limit, reset_at}

GET /api/v1/ai/usage?date=2026-05-11
  → Returns token usage for user on given date

GET /api/v1/ai/usage/project/{project_id}
  → Returns project-scoped AI usage (engineer/owner only)
```

### 5. Daily Rollup Worker (`src/backend/app/services/ai_governance/rollup.py`)

```python
async def daily_rollup():
    """
    Aggregate ai_request_log into ai_token_usage.
    Should run at midnight (cron job or manual trigger for now — 
    Phase 7B background jobs are deferred).
    
    For now: implement as a CLI command or API endpoint that can be triggered manually.
    """
```

### 6. Tests (`src/backend/tests/test_ai_governance.py`)

```python
# Test cases:
# 1. Owner Tier C: 50 req/day → 51st returns 429 with reset_at
# 2. Engineer Tier C: 200 req/day → allowed
# 3. Contractor Tier C: 0 req/day → always 403
# 4. Every AI request logged: input_tokens, output_tokens, cost_estimate_thb
# 5. Daily rollup: run worker → ai_token_usage row created for today
# 6. Governance decision time: <50ms (measured via time.perf_counter)
# 7. Quota resets at midnight (last_reset_date check)
```

---

## Quota Configuration

```python
# src/backend/app/constants/ai_quotas.py

ROLE_QUOTAS = {
    "owner": {
        "tier": "C",
        "brief_mode_daily_limit": 50,
        "qa_daily_limit": 50,
        "edit_suggest_daily_limit": 50,
    },
    "engineer": {
        "tier": "C",
        "brief_mode_daily_limit": 200,
        "qa_daily_limit": 200,
        "edit_suggest_daily_limit": 200,
    },
    "contractor": {
        "tier": "C",
        "brief_mode_daily_limit": 0,
        "qa_daily_limit": 0,
        "edit_suggest_daily_limit": 0,
    },
}

# Cost estimation (USD → THB at ~35 THB/USD)
COST_PER_1K_TOKENS = {
    "gemini-flash-lite": {
        "input_usd": 0.0000375,
        "output_usd": 0.00015,
    },
    "gemini-pro": {
        "input_usd": 0.00125,
        "output_usd": 0.005,
    },
}

THB_PER_USD = 35.0
```

---

## UAT Criteria (ALL must pass)

- [ ] Owner Tier C: 50 Q&A/day → 51st returns 429 with `reset_at`
- [ ] Engineer Tier C: 200 Q&A/day → allowed
- [ ] Contractor Tier C: 0 Q&A/day → always 403
- [ ] Every AI request logged: `input_tokens`, `output_tokens`, `cost_estimate_thb`
- [ ] Daily rollup: run worker → `ai_token_usage` row created for today
- [ ] Governance decision time: <50ms (measured via `/metrics` or test timer)
- [ ] Append-only: UPDATE/DELETE on `ai_request_log` → rejected by trigger

## CI Requirements

```bash
cd src/backend
pytest tests/test_ai_governance.py -v   # All 7 test cases
ruff check app/services/ai_governance/   # Lint
mypy app/services/ai_governance/         # Type check
alembic upgrade head                     # Migration applies cleanly
```

## IMPORTANT RULES

1. **Governance is rule-based (Tier 4)** — NO LLM calls for governance decisions
2. **<50ms decision time** — use DB query with proper indexes, no external calls
3. **Append-only audit** — ai_request_log must reject UPDATE/DELETE (trigger)
4. **Cost in Thai Baht** — convert from USD at 35 THB/USD
5. **Follow existing patterns** — look at `auth/`, `services/validation/`, `api/` for code style
6. **No placeholders, no TODOs** — complete implementation
7. **Do NOT deploy** — stop at CI green
8. **Do NOT modify existing migrations** — create new migration 012

## Reference Files to Read First

1. `src/backend/app/auth/dependencies.py` — pattern for role-based access
2. `src/backend/app/services/validation/engine.py` — pattern for service layer
3. `src/backend/app/services/events/event_bus.py` — pattern for event logging
4. `src/database/migrations/versions/010_model_runtime.py` — migration pattern
5. `src/backend/app/constants/engineer_fields.py` — constants pattern
6. `.planning/ROADMAP.md` Phase 15 section — full requirements
