# Phase 28I Power Zone Source Foundation

Status: PARTIAL implementation; full goal ACTIVE/NEEDS_EVIDENCE.

## Requirement And Implemented Surface

Power zones must use source WCS crops, keep original geometry coordinates,
reserve readable annotation space, and plot at physical1:50. Whole-floor
overview and every source device must remain accounted for; no scale-label
substitution, omission or font shrinking is permitted.

`discipline_dxf_package.py::_sheet_source_groups` now supports an explicitly
contracted `power_plan` with `source_plan_zone` cropping. Missing mode, bounds
or source ID, nonfinite/reversed bounds and empty source geometry fail closed.
The group retains source WCS coordinates and propagates crop metadata to the
existing viewport projection path. Complete device blocks inside the source
crop and their linked labels are selected together; edge-cut devices are not
represented by a misleading half-symbol. The full source remains unchanged.

## Verification

`scratch/power-zone-source-foundation-20261010.xml`: ten PASS, zero failures,
errors/skips,31.76 seconds: three crop-source cases plus seven existing RCP
regressions. The positive case verifies inside/edge/outside device ownership,
linked annotation inventory, unchanged source positions, source crop metadata,
and a fail-closed50-only fit policy. A5000mm model span corresponds to100mm at
the selected denominator; this is unit fit arithmetic, not native measurement.
Missing crop mode and reversed source bounds are rejected. Scoped Ruff PASS.

## Deliberately Not Claimed

Automatic zone generation is not enabled. A tentative contract activation was
removed in this turn because the existing per-floor room oracle expects whole
rooms and whole-floor geometry; activating crops without its corresponding
per-zone inventory/coverage checks would either regress exports or create a
false-green omission risk. No engineering/source data or existing endpoint was
changed. Existing generated electrical contracts remain unchanged.

Do not mark source-backed1:50 zones complete from this foundation. Next work:

- Atomic zone contract/renderer/oracle ownership: partial-room context versus
  named complete rooms, source device coverage including crop-edge devices,
  one complete overview and source-bound detail/continuation references.
- Independent per-instance/source coordinate and actual serialized viewport
  checks, missing-zone/device/room and wrong-scale mutations.
- Real dense-house routing/composition at1:50 plus readable overview; E-201
  remains unresolved. No renderer retry budget or clearance is weakened.
- Native plot/AUDIT/DWG reopen, mandatory Ref80, same-run documents and
  deployed/live/isolation/human gates remain part of the original goal.

Actions/GCS upload and deployment: zero. Self-review only. No new phase,
worktree or parallel generation/download API.
