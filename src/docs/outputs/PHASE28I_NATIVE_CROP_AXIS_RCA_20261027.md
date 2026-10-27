# Native Crop Axis Proof RCA

Status: LOCAL_AND_HOSTED_METROLOGY_VERIFIED; deployed live and full Goal remain OPEN.

Hosted run40461177108 on232fe46e83dfd7ce24459ab000f418a23eecd8f8:
eight disjoint CAD shards execute1498/1498 tests and four real isolated DB API
cases execute4/4 successfully. Receipt: `scratch/phase28i-hosted-232fe46-audit-20261027/cad-aggregate.json`.
Overall canary remains FAIL on independent missing post-deploy browser gates;
this is hosted test execution, not deployed Cloud/native/live acceptance.

## Verified Local Result

Actual full regeneration and fresh AutoCAD 2026 roundtrip/save/reopen/plot:
`scratch/acceptance-runs/native-axis-final-20261027/`, A8/E12/P10, 30 sheets.
Independent `scratch/phase28i-native-axis-final-inspection-20261027.json`:
PASS, no drafting, physical-scale, sanitary-schedule or panel-cell errors.
Source package SHA256:
`7659f33dfe0fa168ee23bc50cf6b5b37a6796716694be89cbb6bb597b255b31c`.
This is actual LOCAL regression-source replay, not API/cloud/live proof and
not full Ref80/bathroom acceptance. Old failing native artifacts remain intact.

`scratch/phase28i-native-axis-final-regression-20261027.xml`: 142 PASS, no
skip/error/xfail. Covers new real native/PDF mutations and old wall, simple-dash,
overhead, owner, north, wet-room generation and stair framing controls.
`scratch/phase28i-native-axis-final-source-freeze-20261027.json` independently
verified 1,186 source files and the installed dependency inventory unchanged through these runs.
Focused mypy on new grid/scale and changed stair files exits 0. Full-repo CI
type/semantic issues remain separate failures, not waived by this result.

The combined report preserves the original failing wall-only report; it adds
full source-resolved two-axis grid proof only when at least two distinct real
wall edges pass every original endpoint/length check. Missing, shifted or
duplicated wall controls remain FAIL. No scale, model values, source geometry,
plotting tolerance or engineering calculation was changed to satisfy the check.

## Evidence

Actual local AutoCAD 2026 roundtrip/plot:
`scratch/acceptance-runs/grid-clearance-native-20261027/`.
Independent inspection: `scratch/phase28i-grid-clearance-native-inspection-20261027.json`.
All 30 sheets have no rendered drafting errors. E-201-Z02 and P-211 retain
`CAD_NATIVE_MODEL_INVENTORY` because their visible source walls are parallel.
Their individual wall endpoint/length checks pass, but those alone are not
accepted as independent two-axis physical-scale proof. No tolerance change.

## Owners And Cause

- `cad_package_contract.py`: source-plan zones select the real bounded region.
- `discipline_dxf_package.py`: produces source-linked model geometry and actual
  1:50 paper viewports; no model or calculation change is proposed here.
- `cad_native_scale_proof.py::_native_wall_measurement`: independently verifies
  source-wall edges against native PDF strokes, and requires independent axes.
- `cad_native_line_pattern.py`: supports two-component dash/gap only. Real
  A-GRID uses CENTER with four signed components. Native grid diagnostics fail
  closed rather than treating the dash-dot pattern as a continuous edge.

This is incomplete metrology coverage, not evidence of a known physical-scale
deviation. It must not be resolved by waiving the missing-axis error, lowering
the 5 mm constraint or changing the existing 0.05 mm tolerance.

## Source-Resolved Additional Proof

Implement additional grid metrology, retaining every existing wall check:

1. Freeze the actual source ZIP, native PDFs and binding receipt as local
   regression evidence. Never label it API/cloud or fabricate native strokes.
2. Require source-proven `source_plan_zone` metadata, matching viewport source
   ID/bounds, plotted A-GRID entities and source-owned axes.
3. Resolve the numeric alternating linetype from the DXF, including global,
   entity and paper-space scale. Reject shape/text/zero-dot/unsupported patterns.
4. Derive A-aligned stroke phase from full source endpoints, not observed PDF.
   Preserve phase when the viewport clips through a dash or gap.
5. Compare all visible native grid strokes, lengths, gaps, endpoints and axis
   locations at the unchanged 0.05 mm paper tolerance. No affine scale fitting.
6. Source grid-label/bubble bounds can partition the comparison domain, but
   must be reported and excluded symmetrically from source and native ink.
   Never mask arbitrary observed differences; reject insufficient unmasked
   support. Group collinear source fragments to avoid losing/duplicating ink.
7. Require two real independent grid axes, each with at least 5 mm unmasked
   measured source support. Keep complete source-wall endpoint/length proof.
8. Preserve the original wall-only failure in the combined report. A combined
   proof may pass only if every wall geometry check and the full two-axis grid
   proof pass. Any unrelated wall/page/bar/metadata failure remains a failure.

## Red-First Acceptance

Actual fixture `phase28i_native_crop_axis_20261027.zip` SHA256
`c12a8f77610948cf01c4091a984ba3880defcb009cd8955285b560c33d07cdf3`
contains the unchanged generated ZIP, actual native E/P PDFs and binding receipt.
Initial two real scale tests FAIL with the original wall-axis inventory error.
Numeric source-phase measurement reproduces both grids without fitting.
Native edge quantization requires retaining short positive strokes, rather
than dropping actual strokes below tolerance. Missing source intervals shorter
than 0.05 mm only at viewport boundaries are explicitly unresolved and never
count toward the required 5 mm independent support. Missing resolved boundary
or any interior source stroke still fails.

Real-source mutations exposed two initial ownership holes (removed grid/source
layer) and two forged annotation-radius passes. Native ink must be fully bound
to source axes or verified source annotations. Before a source bubble can mask
ink, require native radial samples at its actual centre/radius in all quadrants;
grid-label masks must remain inside that validated bubble. Do not trust a
source-only bounding box to explain away a missing native stroke. The mask is
not a certificate of complete bubble rendering and contributes no axis proof.

- Actual two-sheet native fixture fails the current implementation first.
- Exact source/PDF pairs pass only after the new measurements exist.
- Mutate real DXF grid position/length/phase/gap, delete/hide axes, alter crop
  ownership or remove source annotations: tests must identify the failed sheet
  and geometry. No project-ID exception or synthetic native PDF replacement.
- Dash metrology unit controls cover forward/reversed lines, 0/90 degrees,
  crop through dash/gap, duplicate/missing strokes, wrong phase, wrong scale,
  partial/complete source masks, unsupported patterns and bounded work.
- Existing simple-dash, wall, scale-bar, source-crop, native and hosted tests
  must rerun without skips, xfails, mocks, relaxed tolerances or weaker asserts.
- Then rerun a fresh full native package and exact-SHA hosted/live verification.

## References

[Autodesk: Simple Custom Linetypes](https://help.autodesk.com/cloudhelp/2023/ENU/AutoCAD-Customization/files/GUID-EF1DF0A9-2088-487C-8085-16FEE6425405.htm)
documents A-alignment, endpoint strokes, sequential signed components and
continuous treatment for lines shorter than a pattern. Its rule informs the
source-phase algorithm; matching the actual native PDF remains required.
[Autodesk: About Linetypes](https://help.autodesk.com/view/ACD/2026/ENU/?caas=caas%2Fdocumentation%2FACDLT%2F2014%2FENU%2Ffiles%2FGUID-20B4D4B3-1220-426A-847B-5BBE36EC6FDF-htm.html)
describes object/global scaling and paper-space linetype scaling.
