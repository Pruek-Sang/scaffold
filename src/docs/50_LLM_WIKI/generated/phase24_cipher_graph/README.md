# Phase 24 Cipher Spec-Guard Graph

Generated: 2026-05-28

Purpose: compress the current Phase 24 / CAD Quality / BOQ / Security readiness contracts into a small graph pack that Cipher can read before planning, coding, or reviewing. This pack is a navigation aid, not runtime proof.

## Files

| File | Use |
| --- | --- |
| `GRAPH_REPORT.md` | Human-readable summary, communities, and fail-closed rules. |
| `phase24_cipher_graph.mmd` | Mermaid graph for quick visual traversal. |
| `phase24_cipher_graph.json` | GraphRAG-ready nodes and edges with source references. |
| `phase24_cipher_chunks.md` | Chunked reading pack for Cipher prompts and memory. |
| `cipher_phase24_spec_guard_prompt.md` | Ready-to-send guard prompt for Cipher. |
| `cipher_phase24_execution_queue.md` | Ordered task queue distilled from the Phase 24 session context. |

## Mandatory Rule

This graph does not replace the source contracts. Cipher must still read:

1. `AGENTS.md`
2. `.planning/ROADMAP.md`
3. `.planning/STATE.md`
4. `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md`
5. `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-01-PLAN.md`
6. `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
7. `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md`
8. `src/docs/reference/SCAFFOLD_PHASE24_DOC_REVIEW.md`
9. `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
10. `src/docs/50_LLM_WIKI/generated/phase24_cipher_graph/cipher_phase24_execution_queue.md`

If any source contract disagrees with this generated pack, the source contract wins and this pack must be refreshed.

## Proof Boundary

Graphify, CodeGraph, BM25, matrices, local probes, file-open checks, green pytest, and `200 OK` are not final acceptance proof.

For Phase 24 readiness claims, Cipher must provide:

```text
source data -> generator/code -> parser/semantic test -> live/post-deploy artifact -> review packet
```

No top-level Phase 24 status may be `PASS_WITH_EVIDENCE`. Top-level status must be one of:

- `READY_FOR_PILOT`
- `READY_FOR_PAID_BETA`
- `READY_FOR_SALE`
- `NEEDS_EVIDENCE`
- `NEEDS_IMPLEMENTATION`
- `BLOCKED_WITH_REASON`
