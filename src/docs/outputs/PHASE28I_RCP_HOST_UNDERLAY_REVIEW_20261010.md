# Phase 28I RCP Host Underlay - 2026-10-10

Status: local focused proof only; full acceptance NEEDS_EVIDENCE.

## Acceptance Contract

E-101/E-102 must include existing source walls, wall hatches, doors, windows
and stair context at the same WCS geometry as the corresponding A-201/A-202.
Do not synthesize missing openings, change engineering devices or loads,
copy room labels twice, or apply the legacy ceiling-view translation to host
architecture. Preserve selected physical viewport scale and bearing.

## Change And Root Cause

`discipline_dxf_package.py::_sheet_source_groups` previously selected only the
legacy RCP layout entities. Those entities did not include the floor's actual
architectural host ink. Add a separate source-backed host group with zero
translation and the same building-bearing transformation. The existing RCP
group retains its measured legacy-to-WCS translation. No calculator, API,
export/download contract, source geometry or source dimensions were changed.

## Evidence

- `scratch/rcp-host-underlay-red-20261010.xml`: one genuine assertion failure,
  missing source wall/door/window underlay. Earlier invocation/collection errors
  were setup mistakes, not domain red proof.
- `scratch/rcp-host-underlay-green-20261010.xml`: three PASS, zero errors/skips.
- `scratch/rcp-host-underlay-parity-20261010.xml`: three PASS, zero errors/skips.
  Existing east/south two-floor cases now independently read serialized A/E DXF
  and compare actual host entity types, source layers and geometric extents
  at 0.000001 mm rounding. Existing collision, text size, boundary and device
  annotation checks remain enforced; calculations remain unchanged.
- Scoped Ruff: PASS for producer and expanded existing mapper test file.
- `scratch/rcp-host-underlay-regression-20261010.xml`: all seven mapper tests
  selected by `-k rcp` PASS in 32.55 seconds, zero failures/errors/skips.

The synthetic offset case checks a 10000 mm legacy-view shift independently
of the unshifted source host and verifies source entities were not mutated.
The two exported scenario checks cover both floors and opposite wet-core sides.
They do not establish complete geometry topology parity or source-rich native
house acceptance. Seven RCP mapper tests are not the full Phase 28I regression
matrix and do not prove native or deployed acceptance.

## Remaining Gates

Actual frozen API-house E-201 joint routing remains unresolved; no new complete
native package, Ref80, deployed UI, same-run PDF/XLSX/BOQ, account isolation or
human approval is established. Published Obsidian images remain the earlier
complete native checkpoint, not proof of this change. New wall ink must still
be checked against actual dense-house labels and native plots.

Actions/GCS upload and deployment for this change: zero. No external reviewer
was invoked; self-review only. Keep original Phase 28I scope active.

## Independent Gate Follow-Up

`cad_truth_gate.py::_verify_plan_coordinate_parity` now includes lighting RCP,
comparing identified host architecture with the A floor plan using the existing
1 mm tolerance. The named check is `rcp_host_wcs_coordinate_parity`; it executes
in the existing package truth path, not a separate optional test-only verifier.
Room/furniture labels are excluded because RCP owns its ceiling annotations.

`scratch/rcp-host-gate-mutation-20261010.xml`: seven PASS, zero errors/skips,
40.50 seconds. The existing two rotated export scenarios independently mutate
an actual serialized RCP opening by 25 mm on each floor, require this named gate
to FAIL, then restore it. Normal generated truth remains PASS. Extent parity
does not prove arbitrary hatch/topology correctness; those remain separate gates.

The frozen-house replay session 68827 was started before this oracle edit.
Its producer hash snapshot became stale, so the exact owned replay Python
processes were stopped. It produced no accepted current-source receipt and is
not evidence of current full-house success or failure. Do not reuse that attempt
as PASS or reinterpret its termination as a domain routing failure. Re-run with
producer files frozen before native/deploy; E-201 remains unresolved.

## Real-Source Follow-Up And Regression Repair

The frozen-code full replay58769 completed with source unchanged and E-201
joint-route FAIL24, source `b48878ff-4faf-533e-adba-bde4c0f49a8b`.
`scratch/rcp-host-gate-canonical-source-20261010/routing-failure.json` SHA256
`7ddcf63f1e279db88ff44c89c474b1f07382d321da0957db60b701754b934182`.
Its incomplete electrical diagnostic exposed three E-101 text collision pairs:
`10.00 m / 4000`, `11.58 m / 2`, and duplicated `UP`. An initial ad-hoc reader
invocation omitted independent source device labels and reported spurious
reference mismatches; corrected input reports zero device annotation errors.
Do not count that incomplete invocation as a domain reference failure.

Host selection now excludes TEXT/MTEXT/ATTRIB/ATTDEF/DIMENSION: RCP retains its
own annotations while source host physical geometry is preserved. Expanded
existing offset test reproduces the duplicate stair-note bug (red1 FAIL).
`scratch/rcp-host-annotation-green-20261010.xml`: seven PASS, zero errors/skips,
36.13 seconds. Serialized host comparisons exclude annotation entity types,
not physical geometry; existing opening-shift mutations still fail.

`scratch/probe_canonical_rcp_only.py` deliberately isolates only electrical RCP
sheets and stops the generator after capturing them. It is not a full export,
does not waive E-201, and does not publish a ZIP. Source engineering data is
immutable; only a separately recorded diagnostic export UUID is assigned.
`scratch/rcp-host-geometry-only-canonical-20261010/receipt.json` SHA256
`71dfae1ef374bc11968dab1aed7c6fb5cde6ab3e748940432b1ca7601301efaf`.
Actual E-101/E-102: collision pairs, small text, device annotation errors,
clipped viewport entities, room/fixture overlaps, room/callout clearances,
paper text overlaps, leader overlaps and clipped paper entities all zero.
Both actual overview scales are1:100. Preferred1:50 enlarged zones are still
open; no scale relabeling is claimed. Producer/source/DXF hashes are retained
in the receipt. Native/Ref80/full-package/deployed/live/human remain unproven.
