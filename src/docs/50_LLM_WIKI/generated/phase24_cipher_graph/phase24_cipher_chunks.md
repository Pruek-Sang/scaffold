# Phase 24 Cipher Chunk Pack

Generated: 2026-05-28

Use these chunks as a compact prompt/memory pack. Each chunk is intentionally fail-closed.

## CHUNK P24-ROOT

Phase 24 is the final SCAFFOLD product readiness gate before the planned programming pause. It is not exporter-only. It has three branches: 24A Exporter Decision, 24B CAD/Document/BOQ Quality Gate, and 24S Minimum Security Baseline. If Phase 24 ends below desired readiness, document the gap and stop programming anyway per user decision.

## CHUNK P24-STATUS

Top-level final status must be exactly one of `READY_FOR_PILOT`, `READY_FOR_PAID_BETA`, `READY_FOR_SALE`, `NEEDS_EVIDENCE`, `NEEDS_IMPLEMENTATION`, or `BLOCKED_WITH_REASON`. `PASS_WITH_EVIDENCE` is row-level only and cannot be the final Phase 24 status.

## CHUNK P24A-EXPORTER

24A preserves original C5 exporter evaluation. Required proof: benchmark script/command, non-empty p50/p95/p99 latency results, timeout risk table, and `src/docs/decisions/C5_EXPORTER_EVALUATION.md` with one clear recommendation. Empty benchmark or missing env is `NEEDS_EVIDENCE`, not PASS.

## CHUNK P24B-CAD-BASE

24B promotes shallow file-open/keyword checks into source-linked quality proof. Read `SCAFFOLD_CAD_QUALITY_GATE.md` and `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md`. Base rows 1-24 are CAD/parser rows; row 25 is Visual Live Gate cross-reference; hardening rows 26-45 add discipline XDATA, canonical layers, title block, manifest proofs, and routing.

## CHUNK P24B-CAD-HONESTY

Never mark `source_status="verified"` unless real building id, DIMENSION `dim_id` XDATA, `SCAFFOLD-DIM-*`, `dim_source_map` hash, manifest proof, and live/post-deploy parser proof all exist. `Standard` or `ISO-25` on acceptance DIMENSION = `FAIL_CONTRACT`. Missing source = `needs_data:<path>`. Otherwise max status is `preliminary`.

## CHUNK P24B-CAD-WAVES

Implementation order: Wave 1 layer/DIMSTYLE/lineweight/title block; Wave 2 `dim_source_map.json` + `dim_id` XDATA; Wave 3 `cad_quality.py` verdict; Wave 4 blocking post-deploy CAD quality job; Wave 5 BIM/PDF/DXF/XLSX/BOQ cross-artifact proof. Do not start Wave 4 until Waves 1-3 have local/parser evidence.

## CHUNK P24B-HARDENING-26-45

Hardening rows 26-45 require canonical layer names only, electrical/sanitary/civil entity XDATA, typed circuit/pipe/member proof, `X-TBLK` 10-field title block, no legacy `A-TITLE`, manifest proof hashes, `dim_source_map` references, site boundary to X3, roof to A7, footings to C4, and cross-references in older docs.

## CHUNK P24B-BOQ

BOQ must derive from the Canonical Item Ledger shared with electrical, sanitary, civil/structural, architectural, CAD, schedules, equipment/device lists, and generated artifacts. Required chain: source item -> discipline calculation/document -> CAD/PDF/XLSX artifact -> BOQ item -> QuantityTrace -> ZIP/package manifest. BOQ row without ledger source = `FAIL_CONTRACT`; schedule/CAD item missing from BOQ = `FAIL_CONTRACT`; missing source model = `NEEDS_DATA:<path>`.

## CHUNK P24B-CALC

Engineering validity cannot be keyword-only. Formula proof needs source fields, formula inputs, calculation output, artifact value, and parser verdict. Voltage drop requires route length, voltage, current, conductor size, and resistance. Missing `electrical.circuits[].route_length_m` = `NEEDS_DATA`; computed VD without route length = `FAIL_CONTRACT`.

## CHUNK P24S-SECURITY

24S is minimum security baseline, not full pentest. Required: project/account isolation, owner/engineer/contractor artifact authorization, private direct artifact access fails, direct service/RAG/exporter access policy verified, secret leak scan across repo/logs/artifacts/review packets/screenshots/traces/packages, auth/session/CORS/rate-limit smoke, export/download audit trace. Any unscanned secret surface = `NEEDS_EVIDENCE`.

## CHUNK PROOF-BOUNDARY

Graphify, CodeGraph, BM25, matrices, local probes, green pytest, file-open parse, keyword presence, and `200 OK` are not final acceptance proof. Required chain: source data -> generator/code -> parser/semantic test -> live/post-deploy artifact -> review packet.

## CHUNK CURRENT-SNAPSHOT

The current CAD snapshot under `scratch/cad-quality-current-state/` is useful but staleable. Known gaps included: building id/run id lineage risk, unlocked DIMSTYLE, missing `dim_source_map`, missing `dim_id` XDATA, title block not `X-TBLK`, canonical layer mismatch, and missing cross-artifact proof. Refresh after code/doc changes.

## CHUNK CIPHER-DELIVERY

Cipher final output must include changed files, reason per file, contract mapping, commands run, raw result summary, artifacts generated, live/post-deploy run IDs for acceptance claims, review packet, remaining `NEEDS_DATA` / `NEEDS_EVIDENCE` / `NEEDS_IMPLEMENTATION` / `FAIL_CONTRACT` items, and one valid top-level Phase 24 readiness status.
