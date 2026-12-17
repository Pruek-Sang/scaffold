# CP6/r01 Review Packet — Single Viewer3D Per-Element Triangle-Range Picking (#132)

- **Checkpoint:** `CP6/r01`
- **Ticket:** `#132` (`C047–C048`)
- **Status:** **`SUBMITTED · READY FOR REVIEW`** *(Not self-approved; awaits Lead Reviewer sign-off)*
- **Branch / Commits:** `main` — `f5c2a8b3` (feat) + `b664f3b1` (Prettier wrap), verified 6/6 GREEN on `b664f3b107e28b6b381edd1e037277e90c11e954`
- **CircleCI Workflow (6/6 GREEN, 6m34s):** [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba)

---

## 1. Root Cause Fixed

Previously, `bim_lapin.py::_viewer_response` merged all triangles sharing a visual style (e.g., `"wall_ext"`) without retaining logical BIM element ID ranges, and `Viewer3D/model.ts` set `mesh.name = style`. As a result, clicking two distinct exterior walls returned `"wall_ext"` instead of each wall's real BIM ID.

## 2. Implemented Changes (Single Source of Truth, Zero Extra Draw Calls)

1. **`src/backend/app/services/bim_lapin/preview_renderer.py`:**
   - Added optional `element_meta_out: dict[int, dict[str, str | None]] | None = None` to `_build_scene_mesh` (100% backward-compatible with all existing callers).
   - Tracks real logical BIM `id`, `category`, and `floor_id` for every emitted element (`stairs`, `slabs`, `walls`, `openings`, `columns`, `storey_trim_bands`, `entry_porch`, `gable_walls`, `roof_planes`, `roof_fascia`, `roof_soffit`, `parapet_walls`).
2. **`src/backend/app/api/bim_lapin.py`:**
   - `_viewer_response` emits compact contiguous triangle ranges `element_ranges[surface_key]` (`{start, count, id, category, floor_id}`) alongside `surfaces[surface_key]` — preserving merged single-draw-call geometries and zero `input_snapshot` leakage.
3. **`src/frontend/src/components/Viewer3D/scene.ts`, `model.ts`, `Viewer.tsx`:**
   - Added typed `ElementRange` + optional `element_ranges` on `Scene`, validated strictly in `validateScene` (bounds-checked against `surfaces[style].length / 9`).
   - Added `resolvePickedElement(hit)` in `model.ts`: maps `hit.faceIndex` on merged surface meshes back to exact `{id, category, floor_id, style}`; resolves individual foundation/pedestal/MEP meshes by their existing logical ID; returns `null` on legacy scenes lacking `element_ranges` (never guesses `"wall_ext"` as a logical element ID).
   - Wired `Viewer.tsx` click handler (`filterSectionHits` → `resolvePickedElement(hit)?.id ?? ""`).

## 3. Verification (`b664f3b1` — 6/6 GREEN on CircleCI)

- **Backend (`test_viewer_scene.py` in `fast-regression`, 340/340):** `test_cp6_viewer_response_emits_per_element_triangle_ranges_for_merged_surfaces` verifies two walls (`"wall-south"`, `"wall-north"`) merged into `"wall_ext"` emit exact contiguous ranges summing to `len(wall_coords) // 9`.
- **Frontend (`Viewer3D/model.test.ts` in `frontend-verify-and-build`, 25/25 files / 203/203 Vitest + ESLint 0 warnings + Prettier + `tsc` + Vite build):** Verifies distinct `faceIndex` resolution on merged `"wall_ext"`, individual MEP mesh picking, `null` on legacy scenes without `element_ranges`, and rejection of out-of-bounds triangle ranges.
