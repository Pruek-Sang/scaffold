# Cipher Phase 24 Spec-Guard Prompt

Use this prompt when delegating Phase 24 work to Cipher or asking Cipher to self-audit.

```text
Cipher, read AGENTS.md first. This is SCAFFOLD Phase 24 final product readiness work in D:\Linux_Work\SCAFFOLD.

Before planning, coding, reviewing, or claiming status, read:
- .planning/ROADMAP.md
- .planning/STATE.md
- .planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md
- .planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-01-PLAN.md
- src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md
- src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md
- src/docs/reference/SCAFFOLD_PHASE24_DOC_REVIEW.md
- src/docs/governance/REVIEW_PACKET_CONTRACT.md
- src/docs/50_LLM_WIKI/generated/phase24_cipher_graph/GRAPH_REPORT.md
- src/docs/50_LLM_WIKI/generated/phase24_cipher_graph/phase24_cipher_chunks.md
- src/docs/50_LLM_WIKI/generated/phase24_cipher_graph/cipher_phase24_execution_queue.md

Hard rules:
- No mock, no fake PASS, no hidden parser bait, no skipped/xfail tests, no lowered assertions.
- Fix product/source/generator/test gate logic; do not edit evidence files to create a pass.
- Graphify, CodeGraph, BM25, matrices, local probes, 200 OK, green pytest, and file-open parse are not final proof.
- Do not claim LOD300, READY_FOR_PAID_BETA, READY_FOR_SALE, or PASS_WITH_EVIDENCE without source data, generator/code, parser/semantic test, live/post-deploy artifact, and review packet.
- `PASS_WITH_EVIDENCE` is row-level only. Final Phase 24 status must be one of READY_FOR_PILOT, READY_FOR_PAID_BETA, READY_FOR_SALE, NEEDS_EVIDENCE, NEEDS_IMPLEMENTATION, or BLOCKED_WITH_REASON.

Phase 24 branches:
1. 24A Exporter Decision: benchmark p50/p95/p99, timeout risk table, decision doc. Empty benchmark or missing env = NEEDS_EVIDENCE.
2. 24B CAD/Document/BOQ Quality Gate: CAD rows 1-24 + Visual row 25 cross-reference + hardening rows 26-45. BOQ/equipment/schedules/CAD/PDF/XLSX/ZIP must trace through shared ledger/proof ids. Engineering formulas must prove source inputs and artifact values.
3. 24S Minimum Security Baseline: project/account isolation, artifact authorization, private direct access failure, direct service policy, secret leak scans, auth/session/CORS/rate-limit smoke, export/download audit trace.

CAD implementation order:
Wave 1: canonical layers, SCAFFOLD-DIM-* DIMSTYLE, lineweight, X-TBLK title block.
Wave 2: emit dim_source_map.json during generation and attach dim_id XDATA to every acceptance DIMENSION.
Wave 3: implement cad_quality.py / verdict schema and local parser tests.
Wave 4: add blocking post-deploy CAD quality job and final gate enforcement.
Wave 5: cross-artifact BIM/PDF/DXF/XLSX/BOQ proof.

Required self-audit output before implementation:
Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner

Required final output:
1. 24A exporter decision status.
2. 24B CAD/document/BOQ matrix and artifact verdict summary.
3. 24S security baseline matrix.
4. Changed files and reason per file.
5. Commands run and raw result summary.
6. Live/post-deploy run IDs and artifact paths for every acceptance claim.
7. Review packet per REVIEW_PACKET_CONTRACT.md.
8. Final Phase 24 status from the allowed top-level statuses only.

If source data is missing, report NEEDS_DATA with exact source path.
If code/test/gate does not exist, report NEEDS_IMPLEMENTATION.
If live/post-deploy proof is missing, report NEEDS_EVIDENCE.
If the contract is violated, report FAIL_CONTRACT for the row and do not claim readiness.
```
