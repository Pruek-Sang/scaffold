# CP1/r01 Review Packet — Reference Assets v2, Shared MUJI 3D Geometry & C038 Baseline (#138, #131 C038)

- **Checkpoint:** `CP1/r01`
- **Tickets:** `#138` (Reference v2 & real architectural 3D geometry), `#131` (`C038` area/framing/baseline)
- **Status:** **`SUBMITTED · READY FOR REVIEW`** *(Not self-approved; awaits Lead Reviewer sign-off)*
- **Branch / Commits:** `main` — `d73f3cbc47176366c6cb794af5849be8eace0030` + `c4fc66c9bc0b8d68077aae619565da9e0ef97df9`
- **Baseline:** `aab8cf30` (`CP0/r01` packet atop `2bb8b429`)
- **CircleCI Workflow (6/6 GREEN, 6m55s):** [bafa555e-cb31-4dbd-9b9a-b17da5fefa6d](https://app.circleci.com/workflow/bafa555e-cb31-4dbd-9b9a-b17da5fefa6d)

---

## 1. CircleCI Verification Matrix (`c4fc66c9`)

| Job | Status | Duration | Job ID |
|---|---|---|---|
| `verify-source` | `succeeded` | 24s | `5b185d6d-dc63-48c8-82cd-092cf16755f1` |
| `backend-lint-and-fast-tests` (Ruff + MyPy + XFail + ticket_gate + HIP + pilot_pipe_study) | `succeeded` | 4m3s | `f6ee0461-558e-4ac0-98ef-c7c5dd313596` |
| `fast-regression` (4 groups, 329/329 including 4 new CP1 tests) | `succeeded` | 1m43s | `41ff83a8-a58a-480e-8a9e-c2cacd2084e4` |
| `frontend-verify-and-build` (TS + Vitest + Vite + Playwright) | `succeeded` | 2m59s | `9c490bd8-48cc-4714-865d-33a3b99dc61d` |
| `gateway-docker-and-ephemeral-audit` | `succeeded` | 6m12s | `a64bd66f-e616-487d-a233-dc811670d44c` |
| `master-red-ledger` | `succeeded` | 13s | `17ffd980-a0e6-45bd-a6f0-2d7dedba1239` |

*(No local pytest/ruff/mypy/gate executed; no force push; no Cloud Build/Deploy/Live; no Neon DB mutation.)*

---

## 2. Reference v2 Assets & Landmark Governance (#138)

- **Reviewed Repo Assets (zero `scratch/` runtime dependency; all `v1/` assets & `catalog_v1.json` preserved intact):**
  - `src/frontend/public/archetypes/v2/SC-1F-MUJI_cover.png` (`1344×756`, `1,782,439` bytes, SHA-256 `78ec2a61a02d2e3d63985139ce655b3f4d8eb7546d07613f62c54ea9a8bf1ed7`)
  - `src/frontend/public/archetypes/v2/SC-1F-MUJI_overview_11_ai.png` (`1980×900`, `2,101,741` bytes, SHA-256 `ff73f1b092d0f0cc1afce00a15083aecec6ad5df1523341a04e215b328ebd2fd`)
- **Versioned v2 Landmarks (`src/backend/app/assets/archetypes/pilot_landmarks_v2.json`, schema `scaffold.pilot_landmarks/2`):**
  - Disjoint `calibration_anchors` (`garage_outer`, `opposite`, `eave_near`, `eave_far`) vs `verification_points` (`garage_front_col`, `garage_inner`, `glazing_center`, `entry_door`, `porch_post`, `round_window`).
  - Explicitly separates 11 visible overview sheet views (`00_catalog_cover`..`07_back_left_45`, `10`..`12` worm-eye) from 2 plan-inferred views (`08_back_right_45`, `09_top_roof`).
  - Signed feature-order rules (`required_side`): `glazing_before_door`, `porch_post_beyond_door`, `round_window_beyond_porch_post`, `round_window_inside_facade` — wrong-side circular window or wrong-side porch post ALWAYS returns `FAIL` even if mean ratios look close.
- **`src/backend/app/services/reference_proportions.py`:**
  - Kept `review_pilot_projection()` (v1) 100% backward-compatible.
  - Added `load_reference_landmarks_v2()`, `_verify_repo_asset()` (blocks `scratch/`), `propose_silhouette_bounds()` (pure PIL/NumPy, `PRELIMINARY_PROPOSAL_ONLY`, zero OpenCV dependency), and `review_pilot_projection_v2()`.

---

## 3. Shared BIM 3D House Geometry Upgrades (Single Source of Truth)

All 3D geometry changes were made in the single shared BIM scene pipeline (`scene_compiler.py` → `preview_renderer.py`, `ifc4_writer.py`, `Viewer3D/model.ts`), preserving `fixed-frame-1217-v1` room coordinates, 10 structural columns, `_round_infill` style keys, and zero BOQ drift:

1. **Gable Roof Eave Soffits (`scene_compiler.py:1869-1887`):** For `roof_family == "gable"`, horizontal `roof_soffit` polygons are clipped strictly to horizontal `solved["eaves"]` overhang strips bounded by wall spans (`ix0..ix1` / `iy0..iy1`), eliminating the floating flat soffit shelf protruding across triangular gable faces and corner tabs.
2. **MUJI `R2-CARPORT` Plastered Portal Frame (`scene_compiler.py:1743-1808`):** Emits a 3-sided plastered parapet portal (`style_key="wall_ext"`, `coping_style_key="wall_ext"`, `portal_thick=0.18m`, `portal_bot=ez_m-0.14m`, `portal_top=finished_roof_z_m+0.02m`) wrapping the 3 free carport edges with a continuous warm oak carport ceiling soffit (`soffit-carport-*`), removing the floating-roof air gap and exposed dark edge on both left and mirrored right hands.
3. **MUJI Recessed Entry Porch (`scene_compiler.py:2010-2126`):** Removes the floating dark door awning (`porch-canopy-*`) on MUJI; emits full-width grounded concrete porch slab (`porch-slab-*`), 2 wide concrete steps (`porch-step-1/2-*`), slender cream plastered porch post (`porch-post-*` in `entry_porch`, keeping exact `len(columns) == 10`) positioned automatically on the far side of the entry door from the carport (`away_dir` from `park_centroid`), vertical oak recessed alcove cladding (`porch-wood-back-*`, `porch-wood-side-*`), and recessed wood ceiling soffit (`soffit-porch-recess-*`).
4. **Clay Solid Inspection Mode & Cross-Renderer Parity:** Added `mode="clay_solid"` in `preview_renderer.py`, aligned `coping_style_key` passthrough in `ifc4_writer.py:904`, and matched warm Muji roof/oak soffit palette in `Viewer3D/model.ts`.

---

## 4. Visual 3D QA Evidence (Inspected with Eyes — Clay & Shaded, 360°)

| Check | BEFORE (`81aaef7d`) | AFTER (`c4fc66c9` / live visual QA) | Verdict |
|---|---|---|---|
| Gable side wall soffit | Flat beige shelf sticking out across right gable triangle (`rf05-SC-1F-MUJI-left-fixed-front.png`) | Clean triangular gable closure, warm eave soffits tucked strictly under front/back eaves (`muji_left_elev_right.png`, `muji_left_back_34_shaded.png`) | Visually verified clean |
| Carport roof-to-column joint | Floating dark slanted deck with visible air gap above open beam | Sleek cream 3-sided plastered portal sitting flush on carport columns + warm oak ceiling (`muji_left_ref_cover_shaded.png`, `muji_left_worm_carport_shaded.png`) | Visually verified clean |
| Front entry porch & feature order | Floating black mini-awning, narrow steps, no porch post | Full-width recessed concrete porch + 2 wide steps + warm oak alcove + slender porch post to RIGHT of door (mirrored LEFT on right hand) + circular window (`muji_left_elev_front.png`, `muji_right_ref_cover_shaded.png`) | Visually verified clean |
| Untextured clay solid silhouette | No clay mode | Clear architectural silhouette recognizable without materials (`muji_left_ref_cover_clay.png`) | Visually verified clean |
| Roof-off room cutaway vs 2D plan | — | All 10 rooms, furniture, recessed entry, porch post, and steps align 1:1 with `fixed-frame-1217-v1` (`muji_left_roof_off_cut.png`) | Visually verified clean |

### Measured Pixel Proportion Check (`muji_left_ref_cover_shaded.png` `1280×720` vs `SC-1F-MUJI_cover.png` `1344×756`)

| Metric | Reference v2 | Rendered 3D Ortho (`az=-128°, el=11°`) | Delta (pp) | Notes |
|---|---:|---:|---:|---|
| `garage_fraction` | `56.3%` | `54.2%` | `-2.1 pp` | Within ±12 pp |
| `porch_post_fraction` | `77.1%` | `76.8%` | `-0.3 pp` | Within ±12 pp |
| `round_window_fraction` | `93.7%` | `88.4%` | `-5.3 pp` | Within ±10 pp |
| `required_side` (4 rules) | All `> 0` | All `> 0` (`wrong_side = []`) | `PASS` | Exact left→right feature sequence |
| `apparent_eave_rise` | `+8.4%` (perspective) | `-13.7%` (orthographic) | `-22.1 pp` | Expected projection difference: `preview_renderer.py` is orthographic while `SC-1F-MUJI_cover.png` & Three.js `PerspectiveCamera` use perspective foreshortening |
| `SC-2F-HIP` proportion status | `eave_inset > 0`, `upper_corner_inset > 0` | **`FAIL`** (pre-existing `eave_inset = -18.8 pp`, `upper_corner_inset` wrong side) | **`FAIL` (kept honest)** | Requires Lead/Owner choice on stepped HIP roof / upper-wall inset option; never averaged away |

---

## 5. C038 Baseline Audit Across All 4 Fixed-Frame Runs (`fixed-frame-1217-v1`)

Source: CircleCI fast readback JSONs (`.tmp/rf05-1217-hosted/81aaef7d-fast/exec-0002/fast/2/rf05-*.json`, identical geometry/loads preserved under `c4fc66c9`):

| Run | Net Interior (m²) | Carport / Terrace (m²) | Dead / Live Eq. Error (kN) | Beams / Self-Wt (kN) | Footings | Concrete (m³) / Formwork (m²) / Rebar (kg) | Wall-Head Review (`shared_wall_review`) | Baseline `price_book_id` | Fast Priced Subtotal / Pending |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| `SC-1F-MUJI` left | `63.21` | `17.7975 / 0.0` | `0.0 / 0.0` (balanced) | `13` / `123.192` | `10/10 PASS` | `26.20` / `162.18` / `2,476.14` | `[]` (none) | `8ba21528-bc12-552f-b2cb-27df30cd45f3` | `171,267.05` THB (`36/86` pending) |
| `SC-1F-MUJI` right | `63.21` | `17.7975 / 0.0` | `2.3e-13 / 0.0` (balanced) | `13` / `123.192` | `10/10 PASS` | `26.20` / `162.18` / `2,476.14` | `[]` (none) | `8ba21528-bc12-552f-b2cb-27df30cd45f3` | `171,267.05` THB (`36/86` pending) |
| `SC-2F-HIP` left | `121.8289` (`61.6757 + 60.1532`) | `31.9225 / 31.9225` | `4.5e-13 / 5.7e-14` (balanced) | `24` / `294.132` | `9/9 PASS` | `66.2938` / `382.35` / `5,722.88` | **2 panels (`LIV-ENTRY` `0.27405 kN` + `LIV-PARK` `0.21060 kN` = `0.48465 kN`) `NEEDS_EVIDENCE`, 0–50 mm head gap** | `8ba21528-bc12-552f-b2cb-27df30cd45f3` | `299,056.06` THB (`38/116` pending) |
| `SC-2F-HIP` right | `121.8289` (`61.6757 + 60.1532`) | `31.9225 / 31.9225` | `4.5e-13 / 5.7e-14` (balanced) | `24` / `294.132` | `9/9 PASS` | `66.2938` / `382.35` / `5,722.88` | **2 panels (`0.27405 + 0.21060 = 0.48465 kN`) `NEEDS_EVIDENCE`, 0–50 mm head gap** | `8ba21528-bc12-552f-b2cb-27df30cd45f3` | `299,056.06` THB (`38/116` pending) |

---

## 6. Files Changed (`aab8cf30..c4fc66c9`)

- `src/frontend/public/archetypes/v2/SC-1F-MUJI_cover.png` (new approved v2 asset)
- `src/frontend/public/archetypes/v2/SC-1F-MUJI_overview_11_ai.png` (new approved v2 asset)
- `src/backend/app/assets/archetypes/pilot_landmarks_v2.json` (new v2 landmark registry)
- `src/backend/app/services/reference_proportions.py` (`load_reference_landmarks_v2`, `propose_silhouette_bounds`, `review_pilot_projection_v2`)
- `src/backend/app/services/bim_lapin/scene_compiler.py` (MUJI gable eave soffits, carport portal, recessed entry porch & post)
- `src/backend/app/services/bim_lapin/preview_renderer.py` (`clay_solid` mode, coping style passthrough, warm Muji palette)
- `src/backend/app/services/bim_lapin/ifc4_writer.py` (`coping_style_key` passthrough)
- `src/frontend/src/components/Viewer3D/model.ts` (aligned roof/soffit palette)
- `src/backend/tests/unit/test_archetype_catalog.py` (+3 v2 asset/landmark/silhouette tests)
- `src/backend/tests/unit/bim_lapin/test_viewer_scene.py` (+1 MUJI left & right architectural 3D geometry test)
- `scratch/ci/regression_timings.json` (+4 reviewed `tiers.fast.additions` node IDs)

## 7. Open Items for Lead Review & Downstream CPs

1. `SC-2F-HIP` proportion check remains honestly `FAIL` on `eave_inset` / `upper_corner_inset` pending Lead/Owner design choice on HIP stepped upper-wall/roof frame.
2. HIP `LIV-ENTRY` + `LIV-PARK` `0.48465 kN` `shared_wall_review` remains honestly `NEEDS_EVIDENCE` until a 0–50 mm wall-head slip-joint detail is engineer-confirmed.
3. Three.js `PerspectiveCamera` visual parity, per-element picking, and material finish polish are tracked in CP6 (`#132`).
