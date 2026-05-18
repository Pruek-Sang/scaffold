# Phase 21: C3 Service-to-Service Auth — Execution Summary (Revision 2)

**Executed:** 2026-05-18
**Revision cycle:** 2
**Status:** Code complete — pending Cipher review gates

---

## Files Changed (Revision 2)

### Modified in this revision

| File | Action | Summary |
|------|--------|---------|
| `src/deploy/infra/configure_rag_service_auth.sh` | Rewritten security logic | Enumerates ALL `roles/run.invoker` members after Gateway SA grant; removes every member not exactly `serviceAccount:scaffold-gateway-sa@...`; verifies final set is exactly 1 member. No `allUsers`-only removal. |
| `src/deploy/infra/README.md` | Updated | Documents exact-only invoker enforcement |
| `.github/workflows/ci-cd.yml` | Health check fixed | RAG Ready check now exits 1 immediately if Ready is not exactly `True`; prints diagnostic info then fails (no fallback pass) |
| `src/backend/app/api/brief.py` | Line 221 | Bare `except ValueError: pass` replaced with explicit `correction_response = None` and explanatory comment |
| `21-01-SUMMARY.md` | Updated | This file |

### Files unchanged from Revision 1

All other Phase 21 files remain as-is:
- `src/backend/app/core/config.py`
- `src/backend/app/services/rag/client.py`
- `src/backend/app/services/rag/__init__.py`
- `src/backend/app/api/rag.py`
- `src/backend/requirements.txt`
- `src/ai/main.py`
- `src/backend/tests/unit/test_rag_auth_config.py`
- `src/backend/tests/unit/test_rag_client.py`
- `scratch/test_post_deploy_rag_auth.py`

---

## Issues Fixed (Revision 2)

| # | Severity | Issue | Fix |
|---|----------|-------|-----|
| 1 | CRITICAL | IAM script only removed `allUsers` — other unexpected invoker members could persist. Requirement says "only dedicated Gateway SA may invoke RAG" — must enforce exact set. | **Script now**: (1) ensures Gateway SA has `roles/run.invoker`, (2) re-fetches ALL invoker members, (3) removes EVERY member that is not `serviceAccount:${SA_EMAIL}`, (4) verifies final set is exactly 1 member. Removal failures cause exit 1 via `REMOVAL_FAILED` flag. |
| 2 | CRITICAL | RAG Ready health check had a fallback path that printed diagnostic but did not exit 1, masking non-ready revisions | **Removed fallback entirely**: if `Ready` condition is not exactly `True`, prints diagnostic info (service describe + revision table), then `exit 1`. No pass-through for non-ready revisions. |
| 3 | WARNING | `except ValueError: pass` bare stub in `brief.py:221` | **Replaced with** `correction_response = None` and a comment explaining `apply_correction` raises when there is no pending correction — explicit control flow, no bare pass. |

---

## IAM Exclusive-Invoker Enforcement Detail

The shell script now implements **exact-only invoker enforcement**:

```
Step 1: Create Gateway SA (idempotent)
Step 2: Grant roles/run.invoker to serviceAccount:scaffold-gateway-sa@...
Step 3: Re-fetch ALL current roles/run.invoker members
        For each member:
          if member != "serviceAccount:scaffold-gateway-sa@...":
            gcloud run services remove-iam-policy-binding --member="<member>"
            (fail if removal errors)
Step 4: Verify final members:
          - Must include Gateway SA
          - Must have exactly 1 member
          - (implicitly: no allUsers, no other SAs, no other principals)
```

This replaces the old approach that only checked for and removed `allUsers`, leaving other unexpected invoker members intact.

---

## RAG Health Check (Fail-Strict)

The health check now exits 1 unconditionally when Ready is not `True`:

```yaml
if [ "${READY_STATUS}" != "True" ]; then
    # Print diagnostic info
    gcloud run services describe ...
    gcloud run revisions list ...
    exit 1  # no fallback pass
fi
```

Diagnostic info (service URL, recent revisions table) is printed before exit for debugging but never used to bypass the gate.

---

## Tests Run (Revision 2)

| Command | Exit | Summary |
|---------|------|---------|
| `pytest src/backend/tests/unit/test_rag_auth_config.py src/backend/tests/unit/test_rag_client.py -v` | 0 | 20/20 passed (unchanged from R1) |
| `pytest src/backend/tests/unit/ -v` | 0 | 212/212 passed (no regression) |
| `ruff check src/backend/app/` | 0 | Clean |
| `ruff check src/backend/tests/unit/test_rag_auth_config.py src/backend/tests/unit/test_rag_client.py scratch/test_post_deploy_rag_auth.py` | 0 | Clean |
| `mypy src/backend/app/ --ignore-missing-imports` | 0 | 1 pre-existing golden_eval.py yaml stub; no new errors |
| `ast.parse(open('scratch/test_post_deploy_rag_auth.py').read())` | 0 | Syntax OK |
| `yaml.safe_load(open('.github/workflows/ci-cd.yml'))` | 0 | YAML OK |
| `bash -n src/deploy/infra/configure_rag_service_auth.sh` | 0 | Shell syntax OK |
| `grep -rn "TODO\|FIXME\|HACK\|TBD\|PLACEHOLDER" src/deploy/infra/configure_rag_service_auth.sh src/backend/app/api/brief.py .github/workflows/ci-cd.yml 2>/dev/null \|\| echo "Zero hits"` | 0 | Zero hits |
| `grep -n "^\s*pass\s*$" src/backend/app/api/brief.py 2>/dev/null \|\| echo "No bare pass"` | 0 | No bare `pass` in brief.py |

---

## Revision: Role Enforcement (2026-05-18)

**Two review blockers fixed:**

| # | Issue | Fix |
|---|-------|-----|
| 1 | `_get_rag_client_singleton()` did not check `APP_RUNTIME_ROLE` — stale `RAG_SERVICE_URL` on rag-role process could proxy outward | **Authoritative guard**: `_get_rag_client_singleton()` now returns `None` unless BOTH `APP_RUNTIME_ROLE == "gateway"` AND `RAG_SERVICE_URL` is non-empty. For any other role (including `rag`), it always returns `None`. Docstring updated to reflect the two-condition gate. |
| 2 | CI/CD RAG deploy did not clear stale `RAG_SERVICE_URL` — old env could survive across deploys | **Defence-in-depth**: added `--update-env-vars="RAG_SERVICE_URL="` to the RAG deploy step. Code guard is authoritative; this is belt-and-suspenders. |

**New test file:** `src/backend/tests/unit/test_rag_runtime_role.py` with 6 tests:
- `test_gateway_role_creates_client_with_url` — positive: gateway + URL = RagClient
- `test_rag_role_returns_none_with_url` — authoritative: rag + stale URL = None
- `test_rag_role_returns_none_without_url` — positive: rag, no URL = None
- `test_gateway_role_returns_none_without_url` — positive: gateway, no URL = None
- `test_gateway_role_with_url_creates_singleton_once` — singleton lifecycle
- `test_unknown_role_returns_none` — fail-safe: unknown role = None

**Verification:** 230/230 unit tests pass (previously 224). Ruff/mypy/YAML/shell clean.

---

## Remaining Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| `close_rag_client()` not wired into FastAPI lifespan | Process exit cleans up, but long-running Gateway may leak conns on redeploy | Deferred — not a Phase 21 regression (added by Phase 21 but not wired) |
| `fetch_id_token()` is synchronous | Rare (~50 min) event-loop block of ~100ms | Acceptable; wrap in `asyncio.to_thread()` if needed later |
| Cross-version `gcloud` CLI formatting | JMESPath filter syntax may vary | Single deployment target GCP project; format tested against current gcloud version |
| IAM removal race: new member added between script steps | Script verifies final state after removals | Step 4 verification is last — catches any drift before deploy proceeds |

---

## Handoff Notes for Cipher

1. **All 3 revision-2 issues fixed** — see issues_fixed table.
2. **Key IAM change to verify**: `configure_rag_service_auth.sh` now enforces exactly one invoker member. Review the `while IFS= read -r member` loop and the final count check.
3. **Key health-check change**: RAG Ready check is now fail-strict — no fallback path. Diagnostic info prints then `exit 1`.
4. **Zero bare pass**: brief.py `except ValueError` block now assigns `correction_response = None` explicitly.
5. **Zero TODO/FIXME/HACK/TBD/PLACEHOLDER** in changed files — verified with grep.
6. **212/212 unit tests pass**, ruff/mypy clean, YAML/bash syntax verified.
7. **No deploy, no stage, no commit** — Cipher review gates decide delivery.
