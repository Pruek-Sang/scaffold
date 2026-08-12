# Review Packet: Phase 28 Wave 1 Electrical Calculation Authority

## Task Identity

- Phase: `28-engineer-ready-cad-cross-artifact`
- Slice: Wave 28-1 electrical calculation authority
- Worker: Codex / Artesia
- Worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
- Branch: `codex/phase28-engineer-ready-cad`
- New worktree created: no

## Authority References

- `AGENTS.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-SPEC.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-PLAN.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-FORMULA-INVENTORY.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`

## Acceptance Contract

1. `R1 MUST`: SLD and Load Schedule consume calculator-owned circuit values;
   document models must not select breakers, wires, conduit, demand, or current.
2. `R2 MUST`: frozen design-run electrical values carry a deterministic evidence
   manifest with formula IDs, inputs, outputs, source references, and hash.
3. `R3 MUST`: an independent oracle recomputes branch and aggregate formulas and
   rejects tampering even if the manifest hash is recomputed.
4. `R4 MUST`: unversioned legacy snapshots remain renderable only through an
   explicitly audited compatibility projection; frozen-run disagreement fails.
5. `R5 MUST`: no product test is skipped, mocked for live acceptance, or weakened.
6. `R6 NON_GOAL`: this slice does not close quantity, sanitary, structural,
   database-backed semantic, native AutoCAD, or production live acceptance.

## Changed Files

| Path | Change | Reason |
|---|---|---|
| `src/backend/app/services/calculators/electrical_document.py` | add | calculator-owned document projection and independent evidence oracle |
| `src/backend/app/services/generators/electrical_models.py` | modify | remove document-layer formula ownership and require verified source values |
| `src/backend/app/services/design_runs.py` | modify | attach verified evidence before typed rows and CalcResult persistence |
| `src/backend/tests/services/test_phase28_calculation_evidence.py` | add | real-calculator variation, anti-forgery, legacy/frozen-source tests |
| `src/backend/tests/api/test_design_runs.py` | modify | prove manifest persistence through design-run orchestration |
| Phase 28 handoff/inventory | modify | record current checkpoint and remaining quantity defect |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `R1` | MUST | calculator module plus strict `electrical_models.py` inputs | generator and MEP suites | PASS | none locally |
| `R2` | MUST | `calculation_evidence_manifest` persisted in electrical CalcResult | design-run API unit assertion | PASS | DB row readback pending CI/live |
| `R3` | MUST | `verify_electrical_evidence_manifest()` | anti-forgery test mutates formula output and recomputes hash | PASS | none locally |
| `R4` | MUST | legacy aggregate audit notes and frozen-hash strict mode | dedicated legacy/frozen tests plus generator regression tests | PASS | none locally |
| `R5` | MUST | unchanged existing expectations and executed bodies | `187 passed`; no skip additions | PASS | DB suite unavailable locally |
| DB semantic persistence | MUST for phase closure | real PostgreSQL setup | local connection refused before bodies | NEEDS_EVIDENCE | execute in CI |
| Production live lineage | MUST for phase closure | deployed Brief to export flow | not run for this unpushed slice | NEEDS_EVIDENCE | post-deploy jobs |
| Native AutoCAD | MUST for phase closure | native open/save/audit | not part of this slice | NEEDS_EVIDENCE | native runner/manual sign-off |

## Verification Log

1. `py -3 -m pytest tests/calculators/test_orchestrator.py tests/api/test_design_runs.py tests/services/test_phase28_calculation_evidence.py -q`
   - Result: `52 passed`.
2. `py -3 -m pytest tests/test_generators.py tests/unit/test_phase27g_mep_contract.py tests/services/test_phase28_calculation_evidence.py tests/calculators/test_orchestrator.py tests/api/test_design_runs.py -q`
   - Result: `187 passed`.
3. Focused compatibility regression: three previously failing SLD/Load Schedule
   cases plus Phase 28 evidence tests.
   - Result: `8 passed`.
4. `py -3 -m ruff check ...`
   - Result: all checks passed.
5. Broad DB-dependent attempt reached `133 passed` and `27` setup errors because
   local PostgreSQL refused the connection. No DB-backed assertion was counted
   as PASS.

## Visual And Runtime Evidence

No UI, exported-file, deployed, or native AutoCAD evidence is claimed by this
calculator-only slice.

## Known Risks

- BOQ electrical cable persistence still contains a fixed `15 m` estimate.
- The current breaker oracle uses the repository standard MCB table; custom
  profile rating tables need their own manifest table hash.
- Local PostgreSQL is unavailable, so DB persistence remains unproved locally.

## Unverified Items

- Quantity, sanitary, and structural authority for Wave 28-1.
- CI execution of DB-backed semantic tests.
- Production Brief to CalcResult to PDF/XLSX/DXF lineage.
- Native AutoCAD open/save/audit and engineer sign-off.

Verdict for this slice: `PASS` locally. Phase 28 verdict: `NEEDS_EVIDENCE`.
