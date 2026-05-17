# Phase 21: c3-service-to-service-auth-planned - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-05-18
**Phase:** 21-c3-service-to-service-auth-planned
**Areas discussed:** Gateway to RAG Call Boundary, Service Accounts and IAM, Local Development Auth Mode, JWT_SECRET Ambiguity, CI/CD and Verification, Preserve Existing Gateway RAG Behavior, Rollout Risk, Agent/Cipher customization follow-up

---

## Gateway to RAG Call Boundary

| Option | Description | Selected |
|--------|-------------|----------|
| Reusable Gateway RAG client/dependency | Centralize HTTP, auth token acquisition, token caching, timeout/retry, structured errors | ✓ |
| Endpoint-local HTTP/auth logic | Each endpoint manages HTTP/auth directly | |
| Keep local `RagService` only | Avoid external HTTP boundary in Phase 21 | |
| Other | User-defined approach | |

**User's choice:** Accepted Cipher recommendation for sustainable and easy-to-debug architecture.
**Notes:** User emphasized durability, easy repair, and easy debugging. Cipher locked a reusable client/dependency and production fail-closed behavior.

---

## Service Accounts and IAM

| Option | Description | Selected |
|--------|-------------|----------|
| Manual service account creation | Create once manually and store IDs in GitHub Variables | |
| Terraform/IaC | Manage service accounts, IAM, and Cloud Run configuration in `src/deploy/infra` | ✓ |
| gcloud in CI/CD | Idempotent `gcloud` commands directly inside workflow | |
| Other | User-defined approach | |

**User's choice:** B1 = Terraform/IaC.
**Notes:** User first selected temporary default compute SA usage for B2. Cipher explained the SPEC risk because default compute SA is shared. User accepted the hybrid correction: create/use Gateway-only identity first, keep RAG runtime identity cleanup deferred if safe.

| Option | Description | Selected |
|--------|-------------|----------|
| Create only Gateway SA first | Gateway gets dedicated runtime identity; RAG runtime may remain default temporarily | ✓ |
| Create Gateway SA and RAG SA | Split both runtime identities in Phase 21 | |
| Keep shared default compute SA for all services | Revoke public access but keep shared identity | |
| Other | User-defined approach | |

**User's choice:** Accepted Cipher recommendation Q1 = Hybrid: `scaffold-gateway-sa` first, revoke `allUsers`, bind `roles/run.invoker` only to Gateway identity.
**Notes:** Full RAG SA split remains deferred to Phase 22 unless required by planning.

---

## Local Development Auth Mode

| Option | Description | Selected |
|--------|-------------|----------|
| Explicit local bypass env | Local-only `RAG_AUTH_MODE=local-bypass` style setting, production fail-closed | ✓ |
| Mock google-auth | Tests/local runs mock ID token acquisition | |
| docker-compose local unauthenticated network | Local containers communicate without auth | |
| Other | User-defined approach | |

**User's choice:** Delegated to Cipher: choose lowest machine impact, best result, lowest cost. Then accepted Cipher recommendation Q3 = explicit local-only bypass with production fail-closed.
**Notes:** Cipher explained that bypass means local development only, not production security bypass. Production encountering bypass config should fail startup.

---

## JWT_SECRET Ambiguity

| Option | Description | Selected |
|--------|-------------|----------|
| Remove/correct stale service-to-service implication | Do not require `JWT_SECRET` for Cloud Run ID-token auth | ✓ |
| Clarify as future direct user-auth only | Keep comment but explicitly out of scope | |
| Conditional user JWT validation | Enable app-level JWT validation if env var exists | |
| Other | User-defined approach | |

**User's choice:** Delegated to Cipher.
**Notes:** Cipher locked removal/correction of stale implication and no new `JWT_SECRET` dependency for RAG service-to-service auth.

---

## CI/CD and Verification

| Option | Description | Selected |
|--------|-------------|----------|
| Update deploy/IAM | Private RAG deploy flags, service account, IAM binding | |
| Update smoke/health | No direct unauthenticated RAG dependency in existing checks | |
| Add direct 403 and Gateway success tests | Validate private RAG and Gateway path | |
| All of the above | Full verification package | ✓ |
| Other | User-defined approach | |

**User's choice:** E1 = All of the above.
**Notes:** User wants tests placed according to existing pipeline taxonomy so local/cloud and light/heavy test execution remains clear.

| Option | Description | Selected |
|--------|-------------|----------|
| Inline CI/CD workflow check | Add direct checks to workflow | |
| Scratch integration test invoked by workflow | Script/test file in `scratch/` and workflow calls it | ✓ |
| Both script and inline workflow | Script plus minimal workflow orchestration | ✓ |
| Other | User-defined approach | |

**User's choice:** Follow existing pipeline placement.
**Notes:** Planner should inspect current workflow and put 403/Gateway checks where comparable live smoke checks already run.

---

## Preserve Existing Gateway RAG Behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Proxy all `/rag/*` to external RAG | Standalone RAG owns all RAG behavior | |
| Hybrid local/external path | Keep selected local `RagService` paths temporarily | |
| Standalone RAG owner + Gateway proxy/orchestrator | Clean service boundary with Gateway as auth/orchestration layer | ✓ |
| Other | User-defined approach | |

**User's choice:** No strong preference; requested sustainable and easy-to-fix architecture.
**Notes:** Cipher locked standalone RAG owner + Gateway proxy/orchestrator as target, while allowing staged migration if planner needs to reduce regression risk.

| Option | Description | Selected |
|--------|-------------|----------|
| Fail closed with structured error | Tell user feature is unavailable instead of hiding auth/network failure | ✓ |
| Non-production local fallback only | Local/dev may fall back to local `RagService` | ✓ |
| Production fallback to local `RagService` | Preserve availability at cost of hiding boundary failure | |
| Other | User-defined approach | |

**User's choice:** Fail closed with structured user-visible error, following Cipher's recommendation.
**Notes:** Production must not silently bypass the new service boundary.

---

## Rollout Risk

| Option | Description | Selected |
|--------|-------------|----------|
| Single PR | Code + IAM/privacy + verification in one PR | |
| Two PRs | Add support first, then close public access | |
| Staged flags | Deploy support first, then flip IAM/Cloud Run | ✓ |
| Other | User-defined approach | |

**User's choice:** No strong preference as long as work completes.
**Notes:** Cipher grants planner discretion to pick the safest completion path. Staged support-first rollout is preferred when it reduces live breakage risk.

---

## Agent/Cipher Customization Follow-Up

**User's choice:** After planning, add rules to AGENTS/Cipher so Cipher continuously crosschecks current work against PLAN/ROADMAP and `src/docs/BIM native Series/`, and after session compaction rereads must-read files such as `SKILL.md` and `AGENTS.md`.
**Notes:** User provided external sources to audit for coding skill/DeepSeek tooling:
- `https://github.com/affaan-m/everything-claude-code`
- `https://github.com/Hmbown/DeepSeek-TUI`

---

## Claude's Discretion

- Choose the sustainable/easy-debug architecture when the user has no strong preference.
- Minimize local machine impact and cost.
- Fail closed in production.
- Do not leak tokens or chain-of-thought.
- Keep CI/golden/live smoke gates strict.

## Deferred Ideas

- Full RAG runtime service-account split and default compute SA deprivileging — Phase 22 unless Phase 21 planning requires it.
- Secret Manager migration and broad IAM cleanup — Phase 22.
- External skill installation and DeepSeek-TUI integration — separate customization/integration task after source audit.
