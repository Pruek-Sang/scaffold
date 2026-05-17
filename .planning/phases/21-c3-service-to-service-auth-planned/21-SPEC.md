# Phase 21: C3 Service-to-Service Auth — Specification

**Created:** 2026-05-18
**GSD command:** `gsd-spec-phase 21 --auto`
**Ambiguity score:** 0.12 (gate: ≤ 0.20)
**Requirements:** 8 locked

## Goal

`scaffold-rag` changes from public unauthenticated Cloud Run access to Gateway-only authenticated access using Google Cloud Run service-to-service identity, while existing Gateway RAG flows, local development, deployment health checks, and golden/live smoke gates remain operational.

## Background

Phase 20 verified that `scaffold-rag` currently allows `allUsers` to invoke the service, which is Finding F-01 and the primary security trigger for this phase. The Cloud Run deployment workflow also currently deploys `scaffold-rag` with unauthenticated access enabled. Gateway-facing RAG functionality is currently implemented inside the Gateway codebase through local `RagService` calls from `src/backend/app/api/brief.py` and `src/backend/app/api/rag.py`, so Phase 21 must create or preserve a production Gateway-to-RAG execution path that satisfies the roadmap UAT: direct unauthenticated RAG requests fail, while Gateway-to-RAG requests succeed with a valid Cloud Run identity token.

Phase 20 also recorded Finding F-07: comments in the deployment/RAG entrypoint imply `JWT_SECRET` may be needed by the standalone RAG service, but the live `scaffold-rag` runtime has no `JWT_SECRET` configured. For this phase, service-to-service authentication is a Cloud Run IAM/proxy concern, not user JWT validation inside `scaffold-rag`.

## Requirements

1. **Remove public RAG invocation**: Production `scaffold-rag` MUST no longer allow unauthenticated public invocation.
   - Current: Phase 20 found `allUsers` has `roles/run.invoker` on `scaffold-rag`, and deployment uses unauthenticated Cloud Run access.
   - Target: Public unauthenticated callers cannot invoke `scaffold-rag` in production.
   - Acceptance: A direct unauthenticated request to the live `scaffold-rag` Cloud Run URL returns HTTP 403 or equivalent Cloud Run authentication rejection, not a successful application response.

2. **Gateway-only invoke identity**: The only production principal allowed to invoke `scaffold-rag` MUST be a Gateway runtime identity that is not shared with unrelated Cloud Run services.
   - Current: Phase 20 found Gateway/RAG/Web Portal all use the default compute service account, which is over-broad and shared.
   - Target: RAG invocation authorization is scoped to the Gateway runtime identity or an equivalent unique Gateway-only principal.
   - Acceptance: `gcloud run services get-iam-policy scaffold-rag` shows no `allUsers` member and shows the Gateway-only invoker principal as the authorized service-to-service caller.

3. **Gateway uses Cloud Run ID token for RAG HTTP calls**: Production Gateway-to-RAG HTTP calls MUST include a Google-signed Cloud Run ID token intended for the `scaffold-rag` service audience.
   - Current: Scout found no explicit external RAG HTTP client or ID-token acquisition in Gateway; RAG logic is currently called locally via `RagService`.
   - Target: Any production Gateway path that calls the standalone `scaffold-rag` Cloud Run service sends `Authorization: Bearer <Google ID token>` generated from the Gateway runtime identity.
   - Acceptance: Gateway RAG calls succeed after RAG public access is removed, and a verifier can confirm the request path uses Cloud Run identity-token authentication without logging token values.

4. **Preserve Gateway RAG behavior**: User-visible Gateway RAG endpoints and brief-mode citation behavior MUST continue to work after RAG public access is removed.
   - Current: `src/backend/app/api/rag.py` and `src/backend/app/api/brief.py` use local `RagService` calls inside the Gateway process.
   - Target: Existing authenticated Gateway endpoints preserve their behavior while satisfying the service-to-service auth boundary for standalone `scaffold-rag` usage.
   - Acceptance: Existing RAG status/search integration checks through Gateway pass with authenticated user JWTs, and brief-mode flows that request RAG citations do not regress.

5. **Explicit local development opt-out**: Local development MUST have an explicit service-auth opt-out or local-mode path that cannot silently apply to production.
   - Current: Local ergonomics are implicit because public RAG access and/or in-process `RagService` calls avoid Cloud Run identity-token requirements.
   - Target: Local mode is controlled by an explicit configuration flag or environment setting whose production value fails closed.
   - Acceptance: Local Gateway can call local/dev RAG without Google Cloud credentials when the explicit local setting is enabled; production deployment rejects or ignores the local bypass setting.

6. **Resolve `JWT_SECRET` ambiguity**: Phase 21 MUST remove or clearly neutralize the misleading implication that `scaffold-rag` needs `JWT_SECRET` for Cloud Run service-to-service authentication.
   - Current: Phase 20 found `JWT_SECRET` absent from live `scaffold-rag`; comments still imply it may be required.
   - Target: Documentation and code comments make clear that service-to-service auth uses Cloud Run IAM/ID tokens, while user JWT validation remains Gateway-owned unless a future phase explicitly changes that boundary.
   - Acceptance: No Phase 21 code path requires adding `JWT_SECRET` to `scaffold-rag` solely for Cloud Run service-to-service authentication, and any stale comment implying that requirement is removed or corrected.

7. **Deployment and health checks remain compatible**: CI/CD deployment and health checks MUST remain compatible with private RAG access.
   - Current: Deployment workflow currently permits unauthenticated RAG access; RAG container health checks run internally and do not require public access.
   - Target: Deployment removes public RAG access while preserving internal container health checks and live verification semantics.
   - Acceptance: The CD workflow can deploy `scaffold-rag` privately, internal health checks still pass, and live smoke checks are updated so they do not depend on unauthenticated external RAG access.

8. **No regression to existing quality gates**: Existing golden tests, required CI, and live smoke gates MUST remain green after the Phase 21 change.
   - Current: Phase 18/Track B established golden and live smoke gates, with artifact smoke non-blocking for a separate backend NLP issue.
   - Target: Phase 21 security hardening does not weaken or bypass those gates.
   - Acceptance: Required CI passes, golden tests remain green, Gateway health remains live, and any RAG-specific smoke expectation is updated to validate the new private-access behavior.

## Boundaries

**In scope:**
- Remove unauthenticated public invocation from production `scaffold-rag`.
- Ensure `scaffold-gateway` can invoke production `scaffold-rag` using Google Cloud Run service-to-service identity.
- Restrict RAG invocation to a Gateway-only runtime principal or equivalent unique Gateway-only identity.
- Add or update Gateway-side RAG service-call configuration needed to target standalone `scaffold-rag` safely.
- Preserve existing Gateway RAG endpoint behavior and brief-mode RAG citation behavior.
- Provide an explicit local-development bypass/local-mode path that fails closed in production.
- Correct stale `JWT_SECRET` comments/documentation for the service-to-service auth context.
- Update CI/CD deploy and smoke checks affected by private RAG access.

**Out of scope:**
- Migrating application secrets to Secret Manager — Phase 22 owns C2.
- Removing project-level Editor from the default compute service account globally — Phase 22 owns broad IAM least-privilege remediation, except any Gateway-only identity requirement needed for this phase.
- Rotating secrets, deleting orphaned Secret Manager entries, or assigning rotation owners — Phase 22 owns these actions.
- Rollback/canary deployment strategy — Phase 23 owns C4.
- Exporter worker isolation or async queue work — Phase 24 owns C5.
- Custom domain, CDN, load balancer, or GCS static hosting — C6 is excluded by user decision.
- User-facing JWT authentication redesign — existing Gateway user authentication remains the boundary for user sessions.
- RAG embedding generation or quality improvement — separate backlog/Track B work.
- Frontend UI redesign or user-visible workflow redesign.

## Constraints

- Do not expose tokens, secret values, database URLs, private keys, or reversible sensitive strings in logs, docs, tests, or scratch artifacts.
- Do not bypass CI/CD or weaken golden/live smoke gates.
- Production must fail closed: local bypass settings must not silently permit unauthenticated production RAG access.
- Cloud Run service-to-service authentication is enforced by Cloud Run IAM/proxy; application-level Google ID-token verification inside `scaffold-rag` is not required for this phase unless discuss/plan identifies a separate defense-in-depth need.
- Use `--update-env-vars` or equivalent non-destructive deployment behavior when changing Cloud Run configuration so existing secret-backed environment variables are not accidentally wiped.
- No local heavy verification on Drive C unless explicitly approved; heavy verification belongs on CI/cloud.
- Phase 21 must not start Phase 22-style secret migration or broad IAM cleanup beyond the Gateway-only invoker boundary needed for RAG privacy.

## Acceptance Criteria

- [ ] Direct unauthenticated requests to the live `scaffold-rag` Cloud Run URL return HTTP 403 or equivalent Cloud Run authentication rejection.
- [ ] `scaffold-rag` IAM policy has no `allUsers` invoker and authorizes only the Gateway runtime identity or equivalent unique Gateway-only principal for invocation.
- [ ] Gateway-to-RAG production requests succeed after RAG public access is removed, using Google Cloud Run ID-token authentication without logging token values.
- [ ] Existing Gateway RAG status/search endpoints still pass authenticated integration checks.
- [ ] Brief-mode flows that request RAG citations remain functional or fail with existing governed fallback behavior, not auth misconfiguration.
- [ ] Local development has an explicit documented opt-out/local-mode path that is disabled or rejected in production.
- [ ] `JWT_SECRET` is not introduced as a new RAG service-to-service auth dependency, and stale comments/docs implying that dependency are corrected.
- [ ] CD deploys private `scaffold-rag` successfully, internal health checks remain green, and live smoke tests validate the new private-access behavior.
- [ ] Existing required CI and golden tests remain green without bypasses.

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes |
|--------------------|-------|------|--------|-------|
| Goal Clarity       | 0.93  | 0.75 | ✓      | Roadmap and Phase 20 F-01 clearly define the security outcome. |
| Boundary Clarity   | 0.90  | 0.70 | ✓      | Track C explicitly separates C3 from C2/C4/C5/C6; out-of-scope list locks adjacent work. |
| Constraint Clarity | 0.78  | 0.65 | ✓      | `JWT_SECRET` ambiguity is resolved as non-service-to-service scope; local/prod bypass constraints are explicit. |
| Acceptance Criteria| 0.88  | 0.70 | ✓      | UAT is pass/fail: direct 403, Gateway success, local opt-out, health/CI/golden gates. |
| **Ambiguity**      | 0.12  | ≤0.20| ✓      | Gate passed. |

## Interview Log

| Round | Perspective | Question summary | Decision locked |
|-------|-------------|------------------|-----------------|
| 1 | Researcher | What exists today related to RAG access? | `scaffold-rag` is public; Gateway currently calls local `RagService`; no external ID-token path was found. |
| 2 | Researcher + Simplifier | What is the irreducible success condition? | Direct RAG public access must fail while Gateway-owned RAG flows keep working through Cloud Run identity. |
| 3 | Boundary Keeper | Which adjacent hardening work is excluded? | Secret migration, broad IAM cleanup, canary deploy, exporter worker, C6 hosting, and user JWT redesign are out of scope. |
| 4 | Failure Analyst | What would make the phase fail verification? | Public RAG remains accessible, Gateway cannot call RAG after privacy change, local bypass leaks into production, or CI/golden gates are weakened. |
| 5 | Seed Closer | How should the `JWT_SECRET` contradiction be handled? | Treat `JWT_SECRET` as not required for Cloud Run service-to-service auth; correct misleading comments/docs rather than adding a new RAG secret dependency. |

---

*Phase: 21-c3-service-to-service-auth-planned*
*Spec created: 2026-05-18*
*Next step: /gsd-discuss-phase 21 — implementation decisions for identity, Gateway HTTP client boundary, deployment edits, and verification commands*
