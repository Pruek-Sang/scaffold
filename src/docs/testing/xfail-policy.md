# XFail Policy — SCAFFOLD Test Quality Gate

> **Policy version:** 1.0 | **Date:** 2026-05-05 | **Source:** Claude Opus Advisory + GPT CLI Analysis
> **Read this before adding/removing any xfail marker.**

## Principle

**xfail is a contract, not a hiding place.** Every xfail marker must carry: reason code, owner, ticket number, closing condition, and `strict=True`.

## Reason Codes

| Code | Description | Cluster | Max Lifetime |
|------|-------------|---------|:---:|
| `XF-POOL-RACE` | asyncpg connection pool race in test fixtures | ~15 tests | Phase 8 Wave 5 |
| `XF-PG-TRIGGER` | PG version mismatch — trigger behavior diff | ~4 tests | Phase 9 |
| `XF-AUTH-STATE` | Auth tests assume implicit DB state | ~10-15 tests | Phase 8 Wave 5 |
| `XF-SQL-BUG` | SQL syntax error in test query | ~3 tests | Immediate fix |
| `XF-PHASE8B` | Depends on Model Runtime primitives not yet built | ~0-5 tests | Phase 8B exit |
| `XF-LEGACY` | Unclassified — MUST reclassify within 1 phase | ~14 tests | Phase 9 (hard) |

## Marker Template

```python
@pytest.mark.xfail(
    reason="XF-POOL-RACE: asyncpg connection reused across tasks. "
           "Owner: @cipher. Ticket: TD-005. "
           "Closes when: conftest uses transaction-rollback fixture.",
    strict=True,
)
```

## Rules

1. **strict=True is mandatory** — if the underlying bug is fixed, the test will XPASS (fail loudly), forcing marker removal
2. **No XF-FLAKY** — flaky tests must be fixed or deleted, not xfailed
3. **XF-LEGACY max 1 phase** — must be reclassified or fixed before next phase boundary
4. **XF-SQL-BUG max same sprint** — query bugs must be fixed immediately
5. **Budget enforced per phase** — see `xfail_budget.yml`

## Workflow

```
Triage (cluster by root cause)
    │
    ├── Fix-now (≤30 min) ──→ Remove test from xfail set
    │
    └── XFail (defer) ──→ Create GH issue with reason code
              │
              ├── Apply marker (strict=True, full template)
              │
              ├── CI GREEN (xfail = expected failure)
              │
              ├── [time passes, underlying fix lands]
              │
              ├── strict=True flips xpass → CI RED
              │
              └── Remove marker → CI GREEN → close issue
```

## Budget Ratchet

| Phase | Max XFail Budget |
|-------|:---:|
| 8 Wave 4 | 30 |
| 8 Wave 5 | 10 |
| 8B | 5 |
| 9 | 0 (hard) |

**Enforcement:** CI counts xfail markers and fails if current count exceeds phase budget.

## Adding New XFail

1. Does the failure match an existing reason code? → Use it
2. Is it a new root cause? → Create TD-00x in tech-debt registry first
3. Does it push xfail count over budget? → Must fix some old ones first
4. Apply marker with full template + strict=True
5. CI must stay GREEN

## Removing XFail

1. Underlying fix lands in a PR
2. `strict=True` flips xfail → xpass → test FAILS
3. Remove the marker in the SAME PR as the fix
4. Verify CI GREEN after removal
5. Update `xfail_budget.yml` count
6. Close associated TD/issue

## Related

- `src/docs/tech-debt/TECH_DEBT_REGISTRY.md` — TD-005 through TD-009
- `xfail_budget.yml` — per-phase budget tracking
- `.github/workflows/ci-cd.yml` — backend-test-gate enforcement
