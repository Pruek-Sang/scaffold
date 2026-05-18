## Summary

Golden eval runner + biweekly CI workflow for RAG quality regression testing.

### 1. Golden eval runner (`src/ai/tests/test_golden_eval_runner.py`)
- Loads 20 Thai construction golden test cases from YAML
- Session-scoped auth fixture (1 CI user for all 20 cases)
- 4 fuzzy checks per case: liveness, structural conformance, value sanity (0 < n < 100M), expected key overlap (>=50%)
- Random password per run, negative value guard, fail-fast on empty cases

### 2. Biweekly CI workflow (`.github/workflows/nightly-rag-eval.yml`)
- Runs every 1st and 15th at 03:00 Bangkok time
- Also triggerable via workflow_dispatch
- GCP auth -> gcloud discovers gateway URL -> pytest golden eval
- Empty URL guard to prevent silent skips

## Review Gate
- GLM-5.1 primary review: PASS (after value sanity bound fix)
- GPT-5.5 secondary: PASS (R3 — fixed hardcoded password + negative value edge case)
- Opus UX review: SKIPPED (not frontend)
