# Phase 24: C5 Exporter Worker Evaluation — Specification

**Created:** 2026-05-19
**GSD command:** manual GSD (OpenCode mode — no gsd-sdk available)
**Ambiguity score:** 0.18 (gate: ≤ 0.20)
**Requirements:** 5 locked
**Prerequisite:** Phase 23 MUST be verified (canary/rollback infrastructure exists for whichever topology is chosen).

> **EVALUATION-ONLY PHASE.** Phase 24 produces a decision document and non-invasive recommendations. It does NOT implement a worker, change deployment, or modify application code. Implementation, if recommended, requires a separate phase with user approval.

---

## Goal

Evaluate whether the SCAFFOLD document generation pipeline (16 generators, package bundles) should run as a separate Cloud Run service, a long-running batch job, or stay in-process within the Gateway — producing a benchmark-backed recommendation document with architecture sketch, IaC/CD changes, cost estimate, and migration plan IF a separate service is recommended.

---

## Background

SCAFFOLD's document generation pipeline (Phase 13/17) currently runs in-process within the Gateway FastAPI process. The Gateway deploys as `scaffold-gateway` on Cloud Run with:

- Default request timeout: 60s (configurable up to 3600s for async).
- 16 document generators: PDF (reportlab), XLSX (openpyxl), DXF (ezdxf), AutoLISP text.
- Package bundles: Owner Pack (6 docs), Engineer Pack (19 files), Contractor Pack (10 files).
- Export is synchronous in-process: a single `generate_all(project_id)` call runs all 16 generators in sequence (or with limited concurrency via `asyncio.gather`).

Known issues (from STATE.md and tech debt):
- **TD-004**: Phase 7B async worker infrastructure deferred — exports run synchronous. Export of all 16 docs may timeout on large projects (Cloud Run 60s default).
- Current Cloud Run timeout for Gateway: unknown (likely 60s default).
- No streaming or chunked transfer encoding for large exports.
- No separate worker service exists.
- Export is triggered by user via `/api/v1/exports/generate` (part of Phase 17).

The question Phase 24 must answer: **Should we keep document generation in-process, or spin it out to a separate service?**

---

## Requirements

1. **Performance benchmark**: Collect in-process export latency for worst-case scenarios under realistic load, reported with p50/p95/p99 latency per generator and for full package bundles.
   - Current: No benchmark data exists. Timeout risk is suspected but unmeasured.
   - Target: A benchmark script (`scratch/bench_exporter.py`) produces measured latency data for all 16 generators individually and for package bundles.
   - Acceptance: Benchmark output shows p50/p95/p99 for each generator and each package bundle. Results are stored in a machine-readable format (JSON) and a human-readable summary.

2. **Cloud Run timeout analysis**: Determine whether in-process export fits within Cloud Run timeout limits or requires async/worker architecture.
   - Current: Cloud Run default timeout is 60s. Unknown how close exports approach this limit.
   - Target: Analysis document listing all 16 generators with expected output size and measured processing time, compared against Cloud Run timeout limits.
   - Acceptance: Each generator has a row in a timeout risk table. If any generator exceeds 50% of timeout, it is flagged YELLOW. If any exceeds 80%, it is flagged RED.

3. **Architecture analysis**: Evaluate at least 3 alternatives:
   a) **In-process (status quo)** — keep exports in Gateway, possibly with streaming/chunked responses or increased timeout.
   b) **Separate Cloud Run service** — create `scaffold-exporter` as a standalone Cloud Run service with its own scaling, invoked via HTTP from Gateway.
   c) **Hybrid** — in-process for small exports (< 2 docs), separate service for large exports (full packages) or async queue-based.
   - Acceptance: Each alternative has a pro/con table covering: cost, complexity, latency, scalability, auth boundary, deployment impact, and maintenance burden.

4. **Recommendation document**: Produce a decision document at `src/docs/decisions/C5_EXPORTER_EVALUATION.md` with:
   - Benchmark data summary.
   - Timeout analysis.
   - Alternative comparison.
   - Clear recommendation (separate service / stay in-process / hybrid).
   - If separate service recommended: architecture sketch, IaC changes, CD changes, cost estimate, migration plan.
   - If in-process recommended: mitigation for any timeout risks (streaming, increased timeout, concurrency limits).
   - Acceptance: Document is reviewed by Cipher + user. Decision is recorded and actionable.

5. **Non-invasive recommendations only**: Phase 24 MUST NOT modify application code, deploy new services, change CD workflows, or implement any alternative.
   - Current: No code changes in Phase 24 scope.
   - Target: All outputs are documents and benchmark scripts under `src/docs/decisions/` and `scratch/`.
   - Acceptance: `git diff --stat` after Phase 24 shows only files under `src/docs/decisions/` and `scratch/`.

---

## Boundaries

**In scope:**
- Performance benchmarking of existing export pipeline.
- Cloud Run timeout analysis.
- Architecture analysis of 3+ alternatives.
- Decision document with architecture sketch and migration plan (if needed).
- All deliverables are documents and benchmark scripts only.

**Out of scope:**
- Implementation of any alternative — requires separate phase with user approval.
- Changes to Gateway, RAG, or frontend application code.
- CI/CD or infrastructure changes.
- Creation of new Cloud Run services or workers.
- Secret Manager migration (Phase 22), service auth (Phase 21), rollback/canary (Phase 23).
- C6 hosting (excluded by user).

---

## Constraints

- No application code changes. Everything is `scratch/` scripts and `src/docs/decisions/` documents.
- Benchmark must run against a real (or realistically seeded) database — no mock-only benchmarks.
- Benchmark must respect Drive C safety: heavy benchmark runs belong on CI/cloud.
- Cost estimates for separate service must be explicit: Cloud Run minimum instances (1), vCPU/memory per instance, estimated monthly cost.
- Decision document must be actionable: someone reading it can decide YES/NO and know exactly what to implement.
- All benchmarks and analysis must be reproducible by another agent.

---

## Acceptance Criteria

- [ ] `scratch/bench_exporter.py` exists and produces measurable latency output.
- [ ] Timeout risk analysis table covers all 16 generators.
- [ ] Architecture analysis covers in-process / separate service / hybrid alternatives.
- [ ] `src/docs/decisions/C5_EXPORTER_EVALUATION.md` exists with clear recommendation.
- [ ] If separate service recommended: architecture sketch + IaC/CD changes + cost estimate + migration plan.
- [ ] If in-process recommended: timeout mitigation strategies documented.
- [ ] No application code, CD workflow, or infrastructure files modified.
- [ ] Review evidence: benchmark data, analysis, and decision doc reviewed by Cipher.

---

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes |
|--------------------|-------|------|--------|-------|
| Goal Clarity       | 0.82  | 0.75 | ✓      | Evaluation-only phase; decision document output. |
| Boundary Clarity   | 0.86  | 0.70 | ✓      | No implementation; docs + benchmarks only. |
| Constraint Clarity | 0.78  | 0.65 | ✓      | No code changes; Drive C; reproducible benchmarks. |
| Acceptance Criteria| 0.80  | 0.70 | ✓      | Specific evidence requirements for each alternative. |
| **Ambiguity**      | 0.18  | ≤0.20| ✓      | Gate passed. Higher than other phases due to unresolved evaluation outcome. |

---

*Phase: 24-c5-exporter-worker-async-planned-see-continuation-roadmap*
*Spec created: 2026-05-19*
*BLOCKED until Phase 23 verified. Evaluation-only.*
