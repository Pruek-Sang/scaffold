# Phase 28 Baseline Scorecard

Status values are evidence states, not quality claims.

| Surface | Current evidence | Baseline verdict | Primary gap |
|---|---|---|---|
| Floor Plan DXF F1/F2 | local parser/render | LOCAL_ONLY | deployed and native AutoCAD proof |
| RCP F1/F2 | local parser/render | LOCAL_ONLY | complete circuit/material parity and live proof |
| Roof Plan | partial local rendering | NEEDS_IMPLEMENTATION | complete source-driven geometry and CAD rows |
| Site Plan | partial local rendering | NEEDS_IMPLEMENTATION | lot/setback/utilities trace and CAD rows |
| Sections/Elevations | PDF generators exist | NEEDS_IMPLEMENTATION | shared DXF drawing model and transform proof |
| Canvas | deployed visual checks | PARTIAL_PASS | all scenario variants and cross-artifact parity |
| SLD | deployed PDF oracle | PARTIAL_PASS | DXF electrical layer parity and 80-point rubric |
| Load Schedule | deployed XLSX oracle | PARTIAL_PASS | variation matrix and 100% actual-source proof |
| Pipe Layout | deployed PDF oracle | PARTIAL_PASS | editable DXF sanitary parity and route clashes |
| CAD 25-row gate | current audit | FAIL/NEEDS_EVIDENCE | 0/25 PASS_WITH_EVIDENCE |
| Native AutoCAD | no accepted evidence | NEEDS_EVIDENCE | open/audit/save/reopen on exact ZIP |

Detailed row baseline remains in
`scratch/cad-quality-current-state/cad_quality_current_state_audit.md`.

## Reproducible Verification - 2026-08-09

Commands were run from `src/backend` with `PYTHONPATH` set to that directory.
`SCAFFOLD_SKIP_DB_SEED=1` disables only the session role seed; it does not skip
product assertions or replace product data.

| Scope | Result | Evidence state |
|---|---:|---|
| Electrical model, sanitary route model, Phase 27G MEP contract | `62 passed` | `LOCAL_PASS` |
| CAD foundation, source dimensions, cross-artifact, dimension traceability | `46 passed` | `LOCAL_PASS` |
| Semantic DXF content/full suites | `25 setup errors` | `NEEDS_ENVIRONMENT` |

The 25 semantic cases did not execute because their DB-backed fixture could not
connect to local PostgreSQL (`WinError 1225`). They are not counted as failed
product assertions and are not counted as PASS. CI and live evidence must show
the same test bodies executing against an isolated test database before this
gap can close.

```powershell
$env:PYTHONPATH=(Resolve-Path '.').Path
$env:SCAFFOLD_SKIP_DB_SEED='1'
py -3 -m pytest tests/services/test_phase27_electrical_models.py `
  tests/services/test_phase27_sanitary_route_model.py `
  tests/unit/test_phase27g_mep_contract.py -q

py -3 -m pytest tests/semantic/test_dxf_content.py `
  tests/semantic/test_dxf_full.py `
  tests/generators/test_batch_a_cad_foundation.py `
  tests/generators/test_batch_b_source_dims.py `
  tests/generators/test_batch_c_cross_artifact.py `
  tests/generators/test_wave_d_dim_traceability.py -q
```
