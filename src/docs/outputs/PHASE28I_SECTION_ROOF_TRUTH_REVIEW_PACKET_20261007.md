# Phase 28I Section Roof Truth Review Packet

Date: 2026-10-07. Status: LOCAL PARTIAL; full goal NEEDS_EVIDENCE.

## Acceptance Contract

Plan D-SECTION requires actual section intersections and consistent levels
across source/model/views. Existing drawing helper already cuts frozen roof
faces at the actual finite source section. Existing final package truth branch
did not independently require those cut intervals. This closes that verifier
gap, not roof assembly/detail or live acceptance.

## Changes

`cad_truth_gate.py::_verify_section_roof_projection` independently intersects
validated source face edges with the source section, clips to finite cut length
and compares actual editable DXF interval endpoints, roof ID and geometry hash.
It is mandatory in the existing architecture truth branch. Missing, duplicated,
wrong-source or moved intervals, hidden/non-plotted edges, white/transparent
overrides, curved vertices and wrong elevation/extrusion fail with section and
entity diagnostics. No renderer helper is called to compute expected intervals.
Source-less legacy roofs are not certified by this frozen-face-only check.
No calculator, model, layout, dimension or API changes.

Existing `test_section_roof_cut_passes_through_frozen_faces_at_actual_cut_location`
now exercises final truth reader for gable/hip/mono roofs, two source cuts each,
and eight actual entity mutations. Original independent source-face coordinate
assertions remain. Initial 3 FAIL exposed an incomplete direct test fixture:
it had entities on A-ROOF but no registered layer. Fixture now explicitly creates
that layer; visibility gate was not weakened. Initial red receipt preserved at
`scratch/roof-section-truth-focused-20261007.xml`.

## Verification

Focused intermediate 3 PASS. Final hardened CAD-truth plus roof controls:
109 PASS, 146 deselected, zero selected skips, 8.99 seconds.
Receipt: `scratch/roof-section-final-guard-regression-20261007.xml`.
Pinned Ruff and scoped diff whitespace check PASS.
Broad architecture/truth regression: 255 PASS, zero skips, 216.11 seconds;
`scratch/roof-section-truth-regression-20261007.xml`. It started before the
last white/wrong-plane hardening. Final 109-test receipt above executes that
final hardening; do not call the broad receipt final-byte full-suite proof.

Actual retained ZIP previously round-tripped/plotted through AutoCAD is read
again with final verifier: source truth PASS; A-A two intervals and B-B three
intervals. Same package SHA, not a newly generated house/export/native plot.
Receipt: `scratch/roof-section-retained-package-truth-final-20261007.json`.
Earlier native aggregate FAIL E-601/S-101 remains FAIL; paper scale PASS does
not substitute for all dimensional/reference detail proof.

## Exact Hashes

| Artifact | SHA-256 |
| --- | --- |
| cad_truth_gate.py | ec7e9982831cb43ed314dae2f68ef33b3f580ae7ebac72ab6d9e70f4cdbbddf1 |
| test_phase28_architectural_dxf_views.py | 04123a2d4a4419ec3b66dace4ebf646631fe47adf0d207d09138b8d7ca89bbb1 |
| Final source truth receipt | c9baa86e13f2c35cf7ca4fb88727ffd64a0f691843d99dafb07b286a10862168 |
| Retained native source ZIP | 3e602ead60a9e072abdba11416a29c0547b909bb27062bfe3f6461e37198ce2f |

## Review And Limits

Self-review only, no external reviewer PASS. Working bytes uncommitted, not
deployed SHA. Real Brief/persisted snapshot, selected-run UI/Files/download,
all source/engineering/detail proof, strict cloud execution, account isolation,
human edits and GCS-primary/budget closure remain OPEN. Roof assembly thickness,
finish sections/trim and source gaps are not invented by this verification.
No deploy, Actions/GCS upload, paid service or additional native image package.
