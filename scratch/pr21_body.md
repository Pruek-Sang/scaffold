## Summary

3 changes to establish testing infrastructure:

### 1. Fix broken smoke test
- **Root cause**: `@scaffold.test` is a reserved TLD per RFC 6761 — email-validator rejects it with 422
- **Fix**: Change to `@scaffold-ci.example.com` (RFC 2606 reserved, accepted by email-validator)
- **Impact**: Post-deploy smoke test will pass again

### 2. Create golden test cases YAML
- **File**: `src/RAG Knowledge/qa/golden_test_cases.yaml` — 20 Thai construction RAG evaluation cases
- **8 categories**: residential_basic(3), commercial(3), scaffolding(4), thai_numerals(2), mixed_language(2), negation(2), underspecified(2), long_messy(2)
- **Consumed by**: `src/ai/rag/golden_eval.py`

### 3. Live testing plan
- **File**: `src/docs/testing/LIVE_TESTING_PLAN.md` — 5-layer testing strategy (L0-L4)
- **Target**: ~280 automated checks, ~80% bug coverage

## Review Gate
- GLM-5.1 primary review: PASS
- GPT-5.5 secondary verification: PASS (R2)
- Opus UX review: SKIPPED (not frontend)
