# Phase 24: C5 Exporter Worker Evaluation — Context

**Gathered:** 2026-05-19 (OpenCode mode — auto-derived from existing artifacts)
**Status:** Ready for planning (BLOCKED until Phase 23 verified)
**Prerequisite:** Phase 23 MUST be verified (canary/rollback infrastructure exists for whichever topology is chosen).

<domain>
## Phase Boundary

Phase 24 evaluates the SCAFFOLD document generation export pipeline architecture. It produces benchmarks, timeout analysis, alternative comparison, and a decision document with clear recommendation. It does NOT implement anything — all outputs are documents and benchmark scripts under `src/docs/decisions/` and `scratch/`.

This is an EVALUATION-ONLY phase. Implementation requires user approval and a separate phase.
</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**5 requirements are locked.** See `24-SPEC.md` for full requirements, boundaries, and acceptance criteria.

Downstream agents MUST read `24-SPEC.md` before planning or implementing.
</spec_lock>

<decisions>
## Implementation Decisions

### Benchmark Design
- **D-01:** Benchmark script goes to `scratch/bench_exporter.py` (scratch = temporary scripts per AGENTS.md).
- **D-02:** Benchmark uses the existing test database (Neon) with a realistic project that has all 16 generator types. Use an existing seed project or create a minimal fixture.
- **D-03:** Measure each generator individually: run it N times (N >= 5), record wall-clock time. Also measure package bundles (Owner/Engineer/Contractor) end-to-end.
- **D-04:** Report p50/p95/p99 in milliseconds. Include min/max for visibility.
- **D-05:** Benchmark must be reproducible: script accepts `--project-id` (or uses a default), `--iterations` (default 5), `--output` (JSON file path).
- **D-06:** Respect Drive C safety: if running locally, use a limited iteration count. Full benchmarks run on CI runner or cloud.

### Analysis Scope
- **D-07:** Three alternatives are mandatory: in-process (status quo), separate Cloud Run service, hybrid.
- **D-08:** For separate service alternative, sketch: REST API surface, auth boundary (reuse Phase 21 pattern), scaling config (min 0, max 10, CPU 1, memory 512Mi), CD changes (new deploy block), cost estimate.
- **D-09:** For in-process alternative, document: increased `--timeout=300`, streaming response via `StreamingResponse`, chunked JSON or SSE for progress updates, concurrency limits to avoid exhausting Gateway instance resources.
- **D-10:** For hybrid alternative, define threshold: small exports (1-2 docs) in-process, full packages and bulk exports sent to separate service.

### Decision Document Format
- **D-11:** Location: `src/docs/decisions/C5_EXPORTER_EVALUATION.md` per AGENTS.md (docs in `src/docs/`).
- **D-12:** Format: Executive summary → Benchmark data → Timeout analysis → Alternative comparison (pro/con table for each) → Recommendation → Migration plan (if applicable) → Appendices.
- **D-13:** Decision must be a single recommendation, not a "both are viable" non-decision. If the evaluator can't decide, list what evidence would break the tie.

### Evaluation Method
- **D-14:** Run benchmark on the CI runner (WSL2 Ubuntu) against live Neon, not a local PG instance, to measure realistic latency.
- **D-15:** Cold-start measurement: first request after deploy (cold proxy/functions). Warm measurement: subsequent requests.
- **D-16:** Include DB query overhead in the measurement (but don't separate it from generator time — total export time is what matters).
</decisions>

<canonical_refs>
## Canonical References

### Phase 24 Artifacts
- `24-SPEC.md`
- `24-RESEARCH.md`
- `24-DISCUSSION-LOG.md`

### Prerequisite Phases
- All Phase 21-23 artifacts
- Phase 17 (Document Generation Complete) — the subject of evaluation

### Application Code (read-only reference)
- `src/backend/app/api/exports.py` — export endpoint
- `src/backend/app/services/export/` — export service layer
- `src/backend/app/services/export/generators/` — individual generators

### Deployment
- `.github/workflows/ci-cd.yml` — current deploy pattern (for cost/effort estimation)

### Governance
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
</canonical_refs>

<code_context>
## Existing Code Insights

### Export Pipeline
- Entrypoint: `POST /api/v1/exports/generate` — triggers export generation.
- Service: `ExportService` with async methods.
- Generators: 16 files under `src/backend/app/services/export/generators/`.
- Formats: PDF (reportlab), XLSX (openpyxl), DXF (ezdxf), LSP (text).
- Packages: Owner Pack (6), Engineer Pack (19), Contractor Pack (10).
- Current timeout behavior: Cloud Run default 60s. No explicit timeout override in deploy config.

### Known Performance Concerns
- Some generators (PDF with complex layouts, DXF with many entities) may be slow.
- Package bundles concatenate individual generators with metadata (zip).
- No caching: every export regenerates from scratch.
- No streaming: response is buffered in memory until complete.

### Test Database
- Live Neon with 43+ tables, seeded with catalog data (4464 entries) and project data.
- A realistic project with all disciplines, rooms, elements exists (from Phase 17 testing).
</code_context>

<specifics>
## Specific Ideas

- Use the Golden Test infrastructure project for benchmarking — it's the most realistic project fixture.
- Benchmark should run on CI runner (WSL2 Ubuntu) not locally (Drive C safety).
- The benchmark itself should be a non-blocking step — it can be a throwaway script.
- Cost estimate for separate service: Cloud Run always-on min instance = ~$15-20/month for e2-small equivalent.
</specifics>

<deferred>
## Deferred Ideas

- Implementation of separate worker service — requires user approval after evaluation.
- Redis/arq-based async queue — TD-004; Phase 24 evaluates need but does not implement.
- Caching layer for exports — Phase 24 may recommend, but implementation is separate.
- Export progress SSE endpoint — would require Gateway code changes, out of scope for evaluation.
</deferred>

---

*Phase: 24-c5-exporter-worker-async-planned-see-continuation-roadmap*
*Context gathered: 2026-05-19*
*BLOCKED until Phase 23 verified. Evaluation-only.*
