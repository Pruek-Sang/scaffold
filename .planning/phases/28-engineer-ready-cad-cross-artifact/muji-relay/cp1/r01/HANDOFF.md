# CP1/r01 Walkthrough & Handoff — #138 + #131 C038

- **Status:** `SUBMITTED · READY FOR REVIEW`
- **Verified HEAD:** `c4fc66c9bc0b8d68077aae619565da9e0ef97df9` (6/6 GREEN on CircleCI [bafa555e-cb31-4dbd-9b9a-b17da5fefa6d](https://app.circleci.com/workflow/bafa555e-cb31-4dbd-9b9a-b17da5fefa6d))

## What Was Done

1. **Staged Approved Reference v2 Assets:** Copied `SC-1F-MUJI_cover.png` (`78ec2a61...`) and `SC-1F-MUJI_overview_11_ai.png` (`ff73f1b0...`) into `src/frontend/public/archetypes/v2/`, preserving all `v1/` catalog files and digests untouched.
2. **Versioned v2 Landmark Screening:** Created `pilot_landmarks_v2.json` (`scaffold.pilot_landmarks/2`) with disjoint calibration anchors vs verification points, explicit separation of 11 visible overview views vs 2 plan-inferred views (`08_back_right_45`, `09_top_roof`), and signed feature-order failure rules; extended `reference_proportions.py` with `load_reference_landmarks_v2`, `propose_silhouette_bounds` (PIL/NumPy only), and `review_pilot_projection_v2`.
3. **Upgraded Shared BIM 3D House Geometry:** Fixed three visual defects in the single shared `scene_compiler.py` → `preview_renderer.py` / `ifc4_writer.py` / `Viewer3D` pipeline:
   - Clipped gable horizontal soffits to horizontal eave spans so no flat soffit shelf or corner tab protrudes across gable triangles.
   - Wrapped MUJI `R2-CARPORT` 3 free edges in a sleek cream plastered portal beam (`wall_ext`) with warm oak underside soffit (eliminating the floating roof air gap).
   - Replaced the floating black door canopy on MUJI with a full-width grounded concrete recessed porch, 2 wide concrete steps, vertical oak alcove cladding, recessed soffit, and slender cream porch post on the far side of the entry door from the carport (mirrored automatically on left/right hands, preserving exact 10 structural columns).
   - Added `clay_solid` geometry-first inspection mode.
4. **Visual QA + C038 Baseline:** Visually inspected 15 rendered PNGs (clay solid + shaded, cover angle, mirrored right hand, worm-eye carport joint, back 3/4, roof-off cutaway, and 4 elevations) and audited all 4 fixed-frame runs (`MUJI L/R`, `HIP L/R`), keeping HIP `eave_inset` (`FAIL`) and HIP `0.48465 kN` wall-head joint (`NEEDS_EVIDENCE`) 100% honest.

## Handoff to CP2 (`#139`)

- Baseline fixed frame (`fixed-frame-1217-v1`, MUJI `10.50×10.50` / `63.21 m²`, HIP `10.50×11.00` / `121.8289 m²`) and `price_book_id` (`8ba21528-bc12-552f-b2cb-27df30cd45f3`) are recorded cleanly for CP2 room re-layout and CP5 BOQ comparison.
- Proceeding immediately to CP2 (`#139`) per autonomous overnight directive.
