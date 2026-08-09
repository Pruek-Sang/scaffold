# Phase 28 CONTEXT

## Canonical Workspace

- Worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
- Branch: `codex/phase28-engineer-ready-cad`
- No additional worktree may be created for this phase.
- Starting base: `origin/main` at merge commit `d4a6afe`.

## Required Reading

- `AGENTS.md`
- `.planning/phases/27-document-quality-contract-refactor/*`
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/reference/SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md`
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`
- `src/docs/reference/Refactor/05_DATA_POLLUTION_AND_GOVERNANCE.md`
- Obsidian `Prototype/DRAFT   Guideline DXF for Autocad.md`

## Verified Current Baseline

- Current DXF package is R2010/AC1024, millimetres, per-floor composite DXF in
  a ZIP with manifest, XDATA and dimension source maps.
- Local evidence covers floor plans and RCP more deeply than roof/site; native
  AutoCAD proof is absent.
- Current CAD audit reports zero `PASS_WITH_EVIDENCE` rows out of 25 because
  most proof is local-only and section/roof/site/live rows remain incomplete.
- The previous Run Design failure on an old project was caused by incomplete
  persisted atomic room geometry, not a missing latest spec. The repair is
  deployed, but project-specific acceptance still requires a new user retry.

## Confirmed Ownership Defect

`src/backend/app/services/generators/electrical_models.py` currently performs
fallback breaker, wire, conduit, current, demand, phase, and voltage-drop
calculations. This violates the Phase 28 renderer/model ownership rule. Move
this behavior incrementally to calculator/ledger authority with semantic
regression tests before deleting any fallback path.

## Evidence Locations

- Current CAD audit: `scratch/cad-quality-current-state/`
- Existing local render evidence:
  `scratch/acceptance-runs/canvas-architectural-baseline/`
- Previous deployed evidence:
  `scratch/acceptance-runs/phase28-live-d4a6afe/`

Existing evidence is baseline input only. It cannot be relabeled as Phase 28
PASS without rerunning the current code and satisfying native/live gates.

