# Phase 21: c3-service-to-service-auth-planned - Context

**Gathered:** 2026-05-18
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 21 delivers production service-to-service authentication for `scaffold-gateway` → `scaffold-rag`: remove public invocation from `scaffold-rag`, allow Gateway-only invocation using Cloud Run identity, preserve existing Gateway RAG behavior, keep local development explicit and safe, and update CI/CD verification without weakening golden/live gates.

</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**8 requirements are locked.** See `21-SPEC.md` for full requirements, boundaries, and acceptance criteria.

Downstream agents MUST read `21-SPEC.md` before planning or implementing. Requirements are not duplicated here.

**In scope (from SPEC.md):**
- Remove unauthenticated public invocation from production `scaffold-rag`.
- Ensure `scaffold-gateway` can invoke production `scaffold-rag` using Google Cloud Run service-to-service identity.
- Restrict RAG invocation to a Gateway-only runtime principal or equivalent unique Gateway-only identity.
- Add or update Gateway-side RAG service-call configuration needed to target standalone `scaffold-rag` safely.
- Preserve existing Gateway RAG endpoint behavior and brief-mode RAG citation behavior.
- Provide an explicit local-development bypass/local-mode path that fails closed in production.
- Correct stale `JWT_SECRET` comments/documentation for the service-to-service auth context.
- Update CI/CD deploy and smoke checks affected by private RAG access.

**Out of scope (from SPEC.md):**
- Migrating application secrets to Secret Manager — Phase 22 owns C2.
- Removing project-level Editor from the default compute service account globally — Phase 22 owns broad IAM least-privilege remediation, except any Gateway-only identity requirement needed for this phase.
- Rotating secrets, deleting orphaned Secret Manager entries, or assigning rotation owners — Phase 22 owns these actions.
- Rollback/canary deployment strategy — Phase 23 owns C4.
- Exporter worker isolation or async queue work — Phase 24 owns C5.
- Custom domain, CDN, load balancer, or GCS static hosting — C6 is excluded by user decision.
- User-facing JWT authentication redesign — existing Gateway user authentication remains the boundary for user sessions.
- RAG embedding generation or quality improvement — separate backlog/Track B work.
- Frontend UI redesign or user-visible workflow redesign.

</spec_lock>

<decisions>
## Implementation Decisions

### Gateway to RAG Call Boundary
- **D-01:** Use a reusable Gateway-side RAG client/dependency as the single integration boundary for external `scaffold-rag` calls. It should centralize HTTP client lifecycle, timeouts, retries, token acquisition, token caching, structured errors, and non-secret observability.
- **D-02:** Prefer a sustainable, easy-to-debug architecture: standalone `scaffold-rag` becomes the clear RAG service owner, while `scaffold-gateway` acts as authenticated proxy/orchestrator for user-facing flows.
- **D-03:** Preserve existing Gateway behavior during the transition. The planner may stage migration from local `RagService` calls to the external client where it reduces regression risk, but the final Phase 21 verification must prove the Cloud Run service-to-service path works.
- **D-04:** Production failures in Gateway → RAG auth/network calls must fail closed with structured, user-visible errors. Do not silently fall back to local `RagService` in production because that would hide service-boundary/auth regressions.

### Service Accounts and IAM
- **D-05:** Manage service accounts and IAM using Terraform/IaC under `src/deploy/infra` as the preferred durable control plane.
- **D-06:** Phase 21 should use the lowest-impact path that still satisfies the Gateway-only identity requirement: create or designate a dedicated `scaffold-gateway-sa`, run Gateway with that identity, revoke `allUsers` from `scaffold-rag`, and bind `roles/run.invoker` on `scaffold-rag` only to `scaffold-gateway-sa`.
- **D-07:** It is acceptable for the `scaffold-rag` runtime identity itself to stay on the default compute service account temporarily if the planner proves this does not preserve public invoke access. Full `scaffold-rag-sa` creation, default compute SA deprivileging, and broad IAM cleanup remain Phase 22 unless required to satisfy Phase 21 verification.
- **D-08:** Do not accept a plan that keeps Gateway on the shared default compute service account while claiming Gateway-only invocation, because the default compute SA is shared by other services and fails the intent of Gateway-only identity.

### Local Development Auth Mode
- **D-09:** Use an explicit local mode with minimal machine impact and low cost: e.g., `RAG_AUTH_MODE=local-bypass` or equivalent, allowed only when the environment is explicitly local/development.
- **D-10:** Production must fail closed if it detects local bypass configuration. Startup failure is preferred over silently ignoring bypass values because it exposes misconfiguration immediately and prevents security drift.
- **D-11:** Token/COT economy requirement: do not persist or expose chain-of-thought; do not log tokens; cache Cloud Run ID tokens according to their safe lifetime rather than fetching a token per downstream call.

### JWT_SECRET Ambiguity
- **D-12:** Resolve the stale `JWT_SECRET` ambiguity by removing or correcting comments/docs that imply `scaffold-rag` needs `JWT_SECRET` for Cloud Run service-to-service authentication.
- **D-13:** Do not introduce `JWT_SECRET` as a new RAG service-to-service auth dependency in Phase 21. Existing user JWT authentication remains Gateway-owned unless a future phase explicitly changes that boundary.

### CI/CD and Verification
- **D-14:** Implement all verification categories: private RAG deploy/IAM binding, smoke/health updates that do not rely on unauthenticated RAG access, direct unauthenticated RAG 403 verification, and Gateway-path success verification.
- **D-15:** Place verification according to the existing pipeline taxonomy: lightweight checks stay in the current CI/CD workflow path; heavier cloud/live checks stay in cloud/live pipeline stages. Prefer a script in `scratch/` invoked by the workflow when that matches existing pipeline style.
- **D-16:** CD must use non-destructive Cloud Run env update behavior such as `--update-env-vars` where env changes are needed, so existing secret-backed env vars are not wiped.
- **D-17:** Required CI, golden tests, Gateway health, and live smoke gates remain mandatory. No CI bypass, no spec downgrade, and no replacement of broken checks with weaker checks.

### Rollout and Risk
- **D-18:** User does not require a specific rollout shape as long as the work is completed safely. Planner should choose the most reliable path: staged support-first rollout is preferred if it materially reduces live breakage risk.
- **D-19:** If a single PR is used, it must still include a safe order of operations: code/config support, IAM binding, remove public access, then verify direct 403 and Gateway success.

### Claude's Discretion
- Cipher may choose concrete implementation details where the user delegated judgment, but must optimize for: sustainable architecture, easy debugging, minimum local machine impact, low operating cost, production fail-closed behavior, and strict alignment with `21-SPEC.md`.
- Cipher must reject shortcuts that keep public RAG access, hide production failures through local fallback, or create untracked/manual-only IAM state without documenting the durable path.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Locked Phase Requirements
- `.planning/phases/21-c3-service-to-service-auth-planned/21-SPEC.md` — locked requirements, boundaries, constraints, and acceptance criteria for Phase 21.
- `.planning/ROADMAP.md` — Track C phase sequencing and Phase 21 UAT criteria.
- `.planning/STATE.md` — current project state and known blockers.

### Prior Security Inventory
- `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` — Phase 20 source of truth for public RAG invocation, default compute SA risk, `JWT_SECRET` ambiguity, and IAM findings.
- `.planning/phases/20-c1-secrets-iam-inventory-planned/20-UAT.md` — accepted Phase 20 verification and downstream routing.

### Gateway/RAG Code
- `src/backend/app/api/brief.py` — current brief-mode flow calls local `RagService` for citations.
- `src/backend/app/api/rag.py` — current Gateway RAG endpoints use local `RagService`.
- `src/backend/app/services/rag/service.py` — reusable RAG business logic currently shared by Gateway and standalone RAG container.
- `src/backend/app/core/config.py` — existing RAG config names and application environment controls.
- `src/ai/main.py` — standalone RAG service entrypoint and stale `JWT_SECRET` comment location.

### Deployment and Verification
- `.github/workflows/ci-cd.yml` — current Cloud Run deploy flags, health checks, and live smoke behavior that Phase 21 must update.
- `Docker/Dockerfile.rag` — standalone RAG container composition.
- `scratch/test_post_deploy_integration.py` — existing post-deploy integration patterns for authenticated Gateway RAG calls.

### Domain Docs to Crosscheck
- `src/docs/BIM native Series/` — user explicitly requires future Cipher planning to crosscheck BIM Native Series docs when relevant.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `app.services.rag.RagService` — existing RAG business logic; planner must decide how to preserve behavior while introducing an external service boundary.
- `src/backend/app/core/config.py` settings model — natural home for new typed config such as RAG service URL, auth mode, timeout, retry budget, and production fail-closed validation.
- Existing authenticated Gateway test patterns in `scratch/test_post_deploy_integration.py` — usable as reference for live Gateway path checks.

### Established Patterns
- Gateway currently exposes user-facing authenticated endpoints and internally calls service classes directly.
- RAG standalone Cloud Run container already includes backend app code through `Docker/Dockerfile.rag`, so shared business logic exists but service boundaries are muddled.
- CI/CD currently deploys Cloud Run services from `.github/workflows/ci-cd.yml` and performs live smoke checks after deployment.

### Integration Points
- Gateway RAG client should connect at `src/backend/app/api/rag.py` and `src/backend/app/api/brief.py` without spreading token logic into endpoint handlers.
- Standalone `scaffold-rag` access changes connect through Cloud Run IAM, deploy flags, and workflow verification.
- Local development mode should be configured centrally, not per endpoint.

</code_context>

<specifics>
## Specific Ideas

- User prioritizes sustainable, easy-to-fix, easy-to-debug architecture over a quick brittle patch.
- User accepts Cipher's recommendations for: Gateway reusable RAG client, hybrid Gateway-only service account approach, fail-closed production local-bypass behavior, and removing/correcting stale `JWT_SECRET` service-to-service implications.
- User wants test placement to follow the existing pipeline split so local/cloud and light/heavy tests remain easy to swap and reason about.

</specifics>

<deferred>
## Deferred Ideas

- Full `scaffold-rag-sa` runtime identity split and default compute service account deprivileging — Phase 22 unless Phase 21 planning proves it is mandatory for Gateway-only invocation.
- Secret Manager migration, orphaned secret cleanup, rotation ownership, and broad IAM cleanup — Phase 22.
- Detailed service-to-service auth observability beyond non-secret structured errors/logs — possible future hardening.
- Enforcing RAG `agent_reader` DB role — database/security hardening item unless Phase 22 absorbs it.
- Everything Claude Code skill installation and DeepSeek-TUI integration — separate Agent/Cipher customization task after this context is committed and external sources are audited.

</deferred>

---

*Phase: 21-c3-service-to-service-auth-planned*
*Context gathered: 2026-05-18*
