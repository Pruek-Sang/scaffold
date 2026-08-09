# Phase 28 Canonical Layer Inventory Baseline

Canonical authority:
`src/docs/reference/SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md`.

Current mismatch evidence:
`scratch/cad-quality-current-state/layer_naming_mismatch.md`.

## Decisions To Lock Before Generator Edits

- Architecture: `A-WALL`, `A-DOOR`, `A-WIND`, `A-ROOM`, `A-DIMS`,
  `A-GRID`, `A-ANNO`, `A-CEIL`, `A-ROOF`, `A-ELEV`.
- Electrical: one canonical choice for lighting/power/circuit/panel/text;
  current `E-LITE` versus `E-LIGHT` and `E-POWR` versus `E-POWER` must not
  remain split between generator and validators.
- Sanitary: one canonical choice for fixtures, supply, drain, vent, riser and
  text; current `S-PIPE-CW`, `S-PIPE-DR`, and `S-PIPE-VT` need explicit mapping.
- Civil/site: `C-SITE`, `C-SETBACK`, `C-ROAD`, structural C-* layers.
- Cross discipline: `X-TBLK`, `X-VPORT`, `X-NORT`, `X-SCBAR`.

Generator, drawing convention, format validator and CAD oracle must import the
same registry. No layer may be renamed in only one surface.

