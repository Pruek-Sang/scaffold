# Phase28I D8 North / Grid Cross-Space Collision

Goal ACTIVE. Local diagnosis, not Cloud acceptance. The D7 numerical clipping
repair does not close this independent, pre-existing readability defect.

## Root Cause Before Production Edits

Actual retained API ZIP `1e6a6071...` and D7 local regeneration `a7b37f9b...`
both contain N/C overlap on E-201-Z01 and E-202-Z01. Independent glyph bounding
boxes projected with the actual viewport yield 2.386057142857285 paper mm2
intersection on each sheet. North is Paper Space; grid C is Model Space.
Thus this is not missing source/device data or a D7 dimension-lane regression.

Owners:
- `discipline_dxf_package._draw_wcs_north_arrow`: source-crop-relative initial
  annotation position, without final plotted grid text occupancy.
- `_move_north_markers_to_paper`: projects the group without checking visible
  model glyphs at the final viewport transform.
- `cad_rendered_drafting_gate._paper_north_annotation_collisions`: compares
  only Paper Space text; `_model_metrics` consequently misses the cross-space
  collision even though both glyphs are visible in the actual native plot.

## Acceptance Contract / Dependency Order

1. RED first on immutable actual downloaded bytes: independently measure the
   saved N/C glyph intersection, then require the real reader to report it.
   Preserve positive clear/frozen/outside controls and transform variants.
2. Reader must project actual plotted model text and dimension numeral ink
   through viewport scale/twist/target. Respect frozen/off/nonplot layers and
   clip to the visible paper window; no sheet-ID visibility shortcut.
3. Producer must place the whole north annotation group deterministically in
   a clear, contained location before paper callout allocation. Move annotation
   only; preserve bearing/relative geometry/font/scale and all source geometry,
   device positions, measurements, names and inventory. No larger routing budget
   or broad collision waiver. Reject insufficient capacity explicitly.
4. Real saved DXF readback, original-source full generation, related regression,
   new native plots and eventual exact-SHA CI/Cloud/live must confirm the repair.
   Actual API/download helper must promote this failure; native/open success
   alone is not readability or Ref80 acceptance.

Executed before production repair:8FAIL4PASS52.09s,exit1,no errors/skips.
Raw scratch/phase28i-north-cross-space-red-20261105.log/.xml. Actual2sheet
reader negatives,4twist/target variants and2producer relocations fail;4hidden/
off/nonplot/outside controls pass. No core replacement or simulated API.
Bounded reader/producer repair is now under related tests,not yet proven.
D7 local151PASS and native44 scoped numerical PASS remain separate evidence;
full quality still FAIL on11auxiliary source/detail sheets. D2-D6B, D3 font
warnings, full-current regression and exact-SHA Cloud parity remain OPEN.

## Executed Local Repair

Reader now projects plotted Model Space glyphs/attributes/cached dimension
text through actual viewport matrix and clips visible ink before comparison.
Producer packs only the rigid north group using finite obstacle-boundary sweep
and merged forbidden-Y intervals;1paper mm text gap,explicit capacity rejection,
no added A* budget. Existing clear placements and all source/device/measurement/
viewport/font/bearing geometry remain unchanged.

43relatedPASS48.13s then197broadPASS508.44s,no errors/skips;overlap,not summed.
Real unchanged-source new ZIPa073948d...:4proofs byte-identical baseline.
AutoCAD44pages AUDIT/save/reopen/plot plus independent scale/drafting/table
reader scopedPASS. Actual E201-Z01/E202-Z01 PNGs viewed;N/Cintersection0mm2
in saved bytes.12font sessions released/file+registry unchanged;8Python font
warnings remain D3. Quality stillEXIT1/FAILauxiliary11sheets. Read the new
NORTH_CROSS_SPACE_REVIEW_PACKET. No new API/push/deploy/Cloud parity claim.
