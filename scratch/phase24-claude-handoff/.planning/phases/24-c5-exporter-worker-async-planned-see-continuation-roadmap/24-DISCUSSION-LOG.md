# Phase 24: C5 Exporter Worker Evaluation — Discussion Log

> **Historical note (2026-05-28):** This discussion log records the original
> Phase 24A exporter-evaluation scope only. It is not the current Phase 24
> boundary. The canonical current scope is `24-SPEC.md`: Final Product
> Readiness Gate with 24A Exporter Decision, 24B CAD/Document/BOQ Quality Gate,
> and 24S Minimum Security Baseline.

**GSD command:** manual GSD (OpenCode mode — gsd-sdk not available)
**Date:** 2026-05-19
**Method:** Auto-derived from existing artifacts (21-ROADMAP-TO-24.md, Phase 13/17 context, tech debt TD-004)

---

## Round 1 — User Request

**User said:** "Run the manual GSD planning procedure for SCAFFOLD Phases 22-24 by creating future planning artifacts only."

**Historical Phase 24A scope confirmed at the time:** C5 Exporter Worker Evaluation — evaluation-only track: benchmark current export pipeline, decide whether separate exporter worker is needed, produce decision doc and non-invasive recommendations.

## Discussion Summary

Since no interactive `gsd:discuss-phase` was available, decisions derived from:

1. **21-ROADMAP-TO-24.md** — originally established C5 as evaluation-only, with specific deliverables. This has since been superseded by `24-SPEC.md`.
2. **Phase 13/17 artifacts** — established the existing 16-generator export pipeline.
3. **Tech debt TD-004** — documented the deferred async worker requirement.
4. **Application code structure** — `src/backend/app/services/export/generators/` has 16 files.

### Key Decisions

| Decision | Rationale |
|----------|-----------|
| Evaluation-only; no implementation | User explicitly specified; roadmap confirms |
| 3 alternatives mandatory (in-process / separate service / hybrid) | Covers full decision space |
| Benchmark script at scratch/bench_exporter.py | Scratch for temporary scripts per AGENTS.md |
| Decision doc at src/docs/decisions/ | Docs location per AGENTS.md |
| Reproducible benchmark required | Another agent must be able to verify |
| Cost estimate for separate service required | User needs to evaluate $$$ trade-off |
| Use Golden Test project for benchmarking | Most realistic production-like fixture |
| Run on CI runner, not local | Drive C safety |

### Questions Raised (Unresolved)

| Question | Status |
|----------|--------|
| What is the current Cloud Run Gateway timeout? | Need to read `gcloud run services describe scaffold-gateway` or check `--timeout` in CD |
| Are there any export errors for large projects in production logs? | Need to check Cloud Run logging |
| How much memory does a full package export consume? | Should be measured by benchmark |
| Should benchmark include cold-start vs warm? | Yes — cold-start matters for post-deploy exports |

---

*Phase: 24-c5-exporter-worker-async-planned-see-continuation-roadmap*
*Discussion logged: 2026-05-19*
