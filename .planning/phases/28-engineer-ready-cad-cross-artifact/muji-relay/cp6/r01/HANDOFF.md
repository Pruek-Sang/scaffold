# CP6/r01 Walkthrough & Handoff — #132 Single Viewer3D Per-Element Picking

- **Status:** `SUBMITTED · READY FOR REVIEW`
- **Verified HEAD:** `b664f3b107e28b6b381edd1e037277e90c11e954` (6/6 GREEN on CircleCI [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba))

## Summary

- Preserved the single React Three Fiber `Viewer3D` and single merged-surface draw-call budget while emitting per-element triangle-range metadata (`element_ranges`) from `_build_scene_mesh` → `_viewer_response` → `Viewer3D/model.ts` (`resolvePickedElement`) → `Viewer.tsx`.
- Clicking distinct walls/elements sharing the same material now resolves their real BIM logical IDs, while legacy scenes lacking `element_ranges` return `null` cleanly instead of guessing.
- Material/PBR lighting finish polish (`CP7`) remains cleanly separated for the next visual presentation sprint once Lead reviews CP1–CP6 geometry.
