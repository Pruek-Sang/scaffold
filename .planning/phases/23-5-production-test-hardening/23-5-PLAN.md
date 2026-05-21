# Phase 23.5 Plan — Production Test Hardening / DoD Evidence Foundation

**Status:** Planned  
**Depends on:** Phase 23 evidence and current Refactor/DoD crosscheck  
**Blocks:** Phase 24 exporter-worker evaluation until reviewed/approved

## Objective

Build the minimum reusable evidence foundation that converts current CI/CD/live success into reproducible DoD evidence without expanding product scope.

## Waves

### Wave 0 — Test Foundation Infrastructure

- Add scenario YAML fixtures A-F.
- Add orientation permutations and flag combinations.
- Add fixture loader.
- Add lineage helper for `project_id → spec_id → design_run_id → export_id`.
- Add scenario runner for Scenario A current export path.

### Wave 1 — Foundation Tests + Marker Contract

- Add foundation tests for fixture loader and lineage helper.
- Register pytest markers: `current`, `future`, `live`, `golden_fast`, `golden_full`, `isolation`, `evidence`, `flaky`.
- Verify full test collection has no unknown marker warnings.

### Wave 2 — Semantic Current/Future Split

- Extend existing semantic PDF/XLSX/DXF/ZIP tests around current generator support.
- Mark unavailable construction-ready capabilities as `@future` with rationale.
- Preserve existing passing semantic coverage.

### Wave 3 — RAG / Encoding / Pollution Guardrails

- Add current-mode RAG source-path and citation honesty tests.
- Add mojibake/Thai encoding guard tests.
- Add source-path boundary check so RAG does not treat user data as trusted corpus.

### Wave 4 — Review Packet Builder + Scenario A Evidence

- Build Scenario A evidence packet structure.
- Feed packet into `scratch/governance/validate_review_packet.ps1` strict mode.
- Require explicit PASS or NEEDS_EVIDENCE; no silent pass.

## Acceptance Gates Before Phase 24

- Wave 0 + Wave 1 complete.
- Scenario A fixture-driven lineage test passes.
- Existing semantic tests still pass.
- At least one Scenario A review packet validates in strict mode.
- Legacy `_build_house_spec()` risk is covered by an active-path test or queued cleanup task.

## Verification Commands

```powershell
cd D:\Linux_Work\SCAFFOLD
py -3 -m pytest src/backend/tests --collect-only -q
py -3 -m pytest src/backend/tests/foundation -v --tb=short
py -3 -m pytest src/backend/tests/semantic -m current -v --tb=short
powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\acceptance-runs\YYYY-MM-DD_A\REVIEW_PACKET.md -Frontend -Backend -Documents -Strict
```

## Non-Goals

- No new A2/E3/E4/C3 generator implementation in this phase.
- No full PDPA/legal implementation.
- No DR/chaos drill execution.
- No exporter-worker product refactor until Phase 24.
