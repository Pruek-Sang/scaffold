# Phase 24 Cipher Spec-Guard Graph Report

Generated: 2026-05-28

This report compresses the current Phase 24 operating state into graph communities. It is intended to prevent Cipher from drifting from the written contracts while implementing or reviewing the final SCAFFOLD readiness phase.

## Executive Verdict

Phase 24 is not an exporter-only evaluation anymore. It is the final product readiness gate before the planned programming pause.

Phase 24 has three required branches:

1. `24A Exporter Decision`: benchmark and decide in-process vs worker vs hybrid exporter architecture.
2. `24B CAD / Document / BOQ Quality Gate`: prove artifact correctness from source model to generated files and packages.
3. `24S Minimum Security Baseline`: prove basic project/account isolation, artifact authorization, direct access controls, secret leak checks, and audit traces.

Cipher must not collapse these branches into a single green CI claim. Green CI can support evidence, but it is not the readiness decision.

## Community 1 - Phase 24 Readiness Status

Canonical source: `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md`

Top-level status must be exactly one of:

- `READY_FOR_PILOT`: honest proof chain exists; remaining gaps are explicit and not fake PASS.
- `READY_FOR_PAID_BETA`: pilot criteria plus minimum security baseline, role isolation, artifact authorization, and package access proof.
- `READY_FOR_SALE`: paid-beta criteria plus external/security review or pentest, privacy/data-retention policy, backup/incident policy, and no blocking quality gaps.
- `NEEDS_EVIDENCE`: product may work, but required live/post-deploy evidence is missing.
- `NEEDS_IMPLEMENTATION`: required product/test/security behavior does not exist.
- `BLOCKED_WITH_REASON`: external data, credentials, reviewer, or user decision blocks progress.

`PASS_WITH_EVIDENCE` is row-level only. It is not a valid Phase 24 top-level status.

## Community 2 - 24A Exporter Decision

Required outcome:

- `scratch/bench_exporter.py` or equivalent benchmark command.
- Non-empty p50/p95/p99 export latency results.
- Timeout risk table for generators and package bundles.
- Decision doc: `src/docs/decisions/C5_EXPORTER_EVALUATION.md`.
- Clear recommendation: in-process, worker, or hybrid.

Fail-closed rules:

- Empty benchmark = `NEEDS_EVIDENCE`.
- Missing live DB/env = `NEEDS_EVIDENCE` with exact missing env/tool.
- Do not change product architecture under 24A unless the decision explicitly requires it.

## Community 3 - 24B CAD Quality Core

Canonical sources:

- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md`
- `scratch/cad-quality-current-state/cad_quality_current_state_audit.md`
- `scratch/cad-quality-current-state/cad_one_house_reality_probe.md`
- `scratch/cad-quality-current-state/layer_naming_mismatch.md`

CAD Quality base matrix:

- Rows 1-24 are CAD/parser quality rows.
- Row 25 is a cross-reference to Visual Live Gate and remains a separate UI gate.
- Hardening rows 26-45 extend the CAD gate with canonical layers, discipline entity proof, XDATA, title block, manifest proofs, routing, and cross-reference requirements.

Minimum implementation waves:

1. Layer, DIMSTYLE, lineweight, title block.
2. `dim_source_map.json` plus `dim_id` XDATA.
3. `cad_quality.py` parser and verdict schema.
4. Blocking post-deploy CAD quality job.
5. Cross-artifact BIM/PDF/DXF/XLSX/BOQ proof.

Do not start Wave 4 until Waves 1-3 produce local/parser evidence.

## Community 4 - CAD Honesty Lock

`source_status="verified"` is forbidden unless all conditions hold:

1. `manifest building_id` is a real source id and is not equal to `design_run_id`.
2. Every acceptance DIMENSION has `dim_id` XDATA with appid `SCAFFOLD`.
3. Every acceptance DIMENSION uses `SCAFFOLD-DIM-*`.
4. `Standard` or `ISO-25` on an acceptance DIMENSION is `FAIL_CONTRACT`.
5. `dim_source_map_floor-{N}.json` is present, referenced by manifest proofs, and hash-matched.
6. A live/post-deploy parser asserted the above on a fresh artifact.

If any condition fails, maximum honest status is `preliminary`.

If source model is absent, status is `needs_data:<exact_source_path>`.

The current-state probe under `scratch/cad-quality-current-state/artifacts/` is a staleable local snapshot. It must never be cited as `PASS_WITH_EVIDENCE`.

## Community 5 - CAD Hardening Rows 26-45

Hardening adds the discipline-level details that prevent fake CAD quality:

- Canonical layer names only. Legacy aliases such as `E-LITE`, `E-POWR`, `S-PIPE-CW`, and `S-PIPE-DR` must not be accepted as final canonical names.
- Civil layers and XDATA must exist when civil source exists.
- Electrical devices and circuits need `device_id`, `circuit_id`, `panel_ref`, typed vertices, panel symbol XDATA, main breaker, labels, and proof JSON.
- Sanitary pipes need `route_id`, type, diameter, slope, fixture connections, direction arrows, slope labels, and proof JSON.
- Civil/structural members need grid/column/footing/beam XDATA and no orphan relationships.
- Title block must move to `X-TBLK` with a block and 10 ATTDEF-equivalent fields.
- `A-TITLE` legacy entities must not remain in final quality output.
- Manifest must reference `dim_source_map` and proof hashes.
- Site boundary routes to X3, roof routes to A7, footings route to C4.

## Community 6 - BOQ / Equipment / Schedule Consistency

BOQ is not allowed to be an independent text table.

Required invariant:

```text
source model/equipment item
  -> discipline calculation/document
  -> CAD/PDF/XLSX artifact
  -> BOQ item
  -> QuantityTrace
  -> ZIP/package manifest
```

Every billable BOQ row must resolve to a Canonical Item Ledger id shared with the discipline schedule or CAD artifact that produced it.

Fail-closed rules:

- BOQ row without ledger source = `FAIL_CONTRACT`.
- Schedule/CAD item missing from BOQ = `FAIL_CONTRACT`.
- Missing source model = `NEEDS_DATA:<exact_source_path>`.

## Community 7 - Engineering Calculation Trace

Phase 24B must not accept keyword-only engineering proof.

Examples:

- Electrical load balance must prove panel/circuit source, phase assignment, load values, and schedule output.
- Voltage drop may be `PASS_WITH_EVIDENCE` only when route length, voltage, current, conductor size, and resistance exist per circuit.
- Missing voltage-drop route length = `NEEDS_DATA: electrical.circuits[].route_length_m`.
- Computed voltage drop without route length = `FAIL_CONTRACT`.
- Pump, structural, load schedule, and BOQ formulas need source fields, formula inputs, computed output, artifact value, and parser verdict.

## Community 8 - 24S Minimum Security Baseline

24S is not a full pentest, but it is blocking for paid beta readiness.

Required proof:

- User A cannot read/download user B project/spec/design-run/export/package.
- Owner/engineer/contractor package access follows role and sign-off policy.
- Private artifacts are not publicly reachable by direct URL.
- Direct service/RAG/exporter access fails without required gateway/auth identity.
- Secret leak scans include repo tree, CI logs, generated artifacts, review packets, screenshots, traces, and packages.
- Any unscanned secret surface = `NEEDS_EVIDENCE`.
- Auth refresh/session/CORS/basic rate-limit behavior has a smoke check.
- Export/download creates an audit/security event or equivalent trace.

Missing credentials or missing live env is `NEEDS_EVIDENCE`, not PASS.

## Community 9 - Review Packet and Final Delivery

Every code/config deliverable must produce a review packet per `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.

Required final output:

1. Phase 24A exporter decision summary.
2. Phase 24B quality matrix and artifact verdict summary.
3. Phase 24S security baseline matrix.
4. One top-level readiness status.
5. Commands, run IDs, artifact paths, and remaining risks.

If Phase 24 ends below desired readiness, document the gap and stop programming work anyway per the user's Phase 24 boundary decision.

## Known Current-State Warnings

The latest committed current-state audit said CAD quality is still mostly below the locked bar:

- `building_id = design_run.id` risk exists in export lineage.
- DIMSTYLE is not locked to `SCAFFOLD-DIM-*`.
- `dim_source_map.json` and `dim_id` XDATA are missing.
- Layer naming has canonical mismatch risk around electrical and sanitary names.
- Title block is not the locked `X-TBLK` 10-field schema.
- Cross-artifact PDF/DXF/BIM/BOQ proof is not implemented.

These warnings are snapshot facts and can become stale after implementation. Cipher must refresh the current-state matrix after code/doc changes.
