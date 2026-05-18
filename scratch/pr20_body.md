## Summary
Six-layer fix for RAG service HTTP 500 on Cloud Run, addressing root causes at every layer.

## Changes

| # | Change | File | Impact |
|---|--------|------|--------|
| A | `adduser --home /home/app` + `ENV HOME=/home/app` | `Docker/Dockerfile.rag` | Prevents pythainlp crash on /nonexistent |
| B | Separate `src/ai/requirements.txt` with `pythainlp>=5.0.0` | `src/ai/requirements.txt` (NEW) | RAG gets pythainlp back |
| C | Build-time `word_tokenize` smoke test + `PYTHAINLP_DATA` | `Docker/Dockerfile.rag` | Fails build if pythainlp broken |
| D | Shallow `/health` — no DB query | `src/ai/main.py` | No DB dependency for liveness |
| E | CORS: `cors_origins_list` + `allow_credentials=False` | `src/ai/main.py` | Matches gateway PR #17 |
| F | Remove `--workers 2` | `Docker/Dockerfile.rag` | Cloud Run scales horizontally |

## Root Cause
pythainlp `get_pythainlp_data_path()` calls `os.makedirs()` which fails when HOME=/nonexistent. PYTHAINLP_DATA env var redirects to /opt/pythainlp-data.

## Review Gate
- GLM-5.1 (Primary): PASS
- GPT-5.5 Round 1: FAIL (corpus || true)
- Revision: smoke test approach
- GPT-5.5 Round 2: PASS

## Test Plan
- [x] Dockerfile syntax valid
- [x] pythainlp smoke test passes
- [ ] CI pipeline passes (5 gates)
- [ ] CD deploy: all 3 health checks green
