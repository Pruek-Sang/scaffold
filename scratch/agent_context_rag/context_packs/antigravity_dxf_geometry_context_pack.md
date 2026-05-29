CONTEXT_PACK
Query: DXF composition v2 geometry GeneratorInput one composite DXF per floor riser routes preview_only preliminary
Index: 239 files, 7146 chunks

Top Sources:
1. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1154
   score: 65.121
   heading: Acceptance Criteria
   chunk_id: ctx_331d918378_0046
   excerpt: ocks PASS. Any claimed A6/A7/C4/X3 construction-grade proof from preview_only geometry blocks PASS. This is how the pipeline avoids "green but fake" document acceptance. ``` ## Acceptance Criteria ``` COMPOSITION (PART 1) ☐ Output is ONE composite DXF PER FLOOR (multi-floor = multiple files, by floor only) ☐ One canonical house model per design_run; exports are views (many files OK) ☐ Single modelspace, R2010, $INSUNITS=4 (mm) ☐ No Xref used ☐ No DWG produced (MVP) ☐ No merge-after (Importer) used ☐ Audit tag present in XDATA, survives (not stripped) RE...

2. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1245
   score: 57.647
   heading: Proves every promised section exists. Cipher/CI runs this from repo root.
   chunk_id: ctx_5bf16da24b_0050
   excerpt: pecific export record/file under the parent `FLR-PLAN-DXF` (§4.9) | | **preview_only** | Geometry status allowed for owner preview but blocked from construction PASS (§4.10) | --- ## Self-Audit (machine-checked completeness — run this) ```powershell # scratch/verify_dxf_composition_spec.ps1 # Proves every promised section exists. Cipher/CI runs this from repo root. Set-StrictMode -Version Latest $Doc = "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md" $Text = Get-Content -Path $Doc -Raw -Encoding UTF8 $Required = @( "# SCAFFOLD — DXF Comp...

3. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1190
   score: 57.203
   heading: Glossary
   chunk_id: ctx_99ddd57581_0047
   excerpt: or_to_floor_height_mm, footprint ☐ stair_shaft + riser_zones align across floors (or NEEDS_DATA) ☐ Default = one composite DXF per floor; combined = side-by-side+gap, never stacked ☐ Paperspace layouts (FLOOR-1/2/3/COMPOSITE) optional ☐ Routes have typed vertices (waypoint/turn/junction/riser/home_run) + IDs (§4.3) ☐ Pipes have slope/direction-arrow/cleanout/vent-riser (§4.3) ☐ Profile chosen from model (simple/townhome/corner/three_floor), not hardcoded ☐ Missing data → NEEDS_DATA/PRELIMINARY, never faked construction-grade (§4.5) ☐ Collision guards: r...

4. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1320
   score: 55.652
   heading: End of PART 1-5 (v2)
   chunk_id: ctx_1753b1232f_0053
   excerpt: / อาร์ทีเซีย | Fix stale v1 header and self-audit target; add implementation data contract, export/package mapping, preview-geometry guard, and minimum post-test obligations | --- ## End of PART 1-5 (v2) ``` Decided (no contradiction): SCAFFOLD has ONE canonical house model per design_run; document exports are VIEWS (many files OK). DXF composition = ONE composite DXF PER FLOOR — all systems in one floor's modelspace, layer- separated, toggle to focus. A 2-floor house = 2 floor DXFs in one package, each tracing to the same model. Split is by FLOOR only,...

5. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:874
   score: 49.904
   heading: 4.8 Implementation Data Contract (B8 — current code vs required model)
   chunk_id: ctx_0ac8494bc4_0036
   excerpt: e" provable. Without per-file lineage, you can't prove floor-2.dxf is the same house as floor-1.dxf. With it, the whole package is verifiably one canonical model's views. ``` ## 4.8 Implementation Data Contract (B8 — current code vs required model) ``` This section locks the bridge between the spec and the real codebase. It exists to prevent implementers from hiding source data inside loose spec_json blobs or patching only DXFGenerator until tests go green. CURRENT CODE FACTS (verified against the repo): - GeneratorInput currently exposes project/design...

6. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1
   score: 49.759
   heading: 0. Completeness Contract (read first — audited at the end)
   chunk_id: ctx_cc5a536195_0000
   excerpt: # SCAFFOLD — DXF Composition Spec (Single-File, Composite) v2 PART 1-5 **Document:** `SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` **Created:** 2026-05-22 **Status:** LOCKED v2.0 — PART 1-5 (model + refactor + overlap + multi-floor + minimum test obligations). PART 6 (test-file implementation handoff) next round. **Audience:** Cipher (implementer) + นายท่าน + reviewer **References (no guessing):** Implementation Guide (tier), Canonical (layer/audit/marker), uploaded handoff (real generators), web-verified ezdxf behavior **Decides:** SCAFFOLD has ONE canonical h...

7. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:12
   score: 48.906
   heading: 0. Completeness Contract (read first — audited at the end)
   chunk_id: ctx_96840b7758_0001
   excerpt: S of it. DXF composition = ONE composite DXF **per floor** (not per project, not per discipline), composite modelspace, layer-separated. No Xref. No DWG (MVP). No merge-after. --- ## 0. Completeness Contract (read first — audited at the end) ``` v2 adds: contradiction fixes (Feedback 1) + multi-floor model contract (Feedback 2). The Self-Audit (§ end) proves each exists. If any is unchecked, NOT done. FIXES (Feedback 1 — Model vs View / per-floor) [ ] 1.0 Model vs View distinction (one model, many view files) [ ] header/LOCKED/save lines say "per FLOOR"...

8. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1237
   score: 46.783
   heading: Self-Audit (machine-checked completeness — run this)
   chunk_id: ctx_e3e15dbf95_0049
   excerpt: s) | | **typed vertex** | A route point with meaning (turn/junction/riser/home_run) | | **flexibility profile** | House-type routing strategy (simple/townhome/corner/three_floor) | | **NEEDS_DATA / PRELIMINARY** | Honest markers when source data is missing (§4.5) | | **collision guard** | A rule catching wrong geometry (room overlap, etc.) (§4.6) | | **dxf_composition** | Typed generator payload required before construction-grade composition (§4.8) | | **child export** | Floor-specific export record/file under the parent `FLR-PLAN-DXF` (§4.9) | | **prev...

9. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md:574
   score: 46.478
   heading: Glossary
   chunk_id: ctx_3724fd45f4_0023
   excerpt: hat's inside the building. OVERLAP GUARD (becomes a test in PART 4): - bbox(X-TBLK) does not intersect bbox(A-WALL). - bbox(X-NORT) does not intersect bbox(A-WALL). ``` --- ## Acceptance Criteria ``` COMPOSITION (PART 1) ☐ Output is ONE DXF per FLOOR (multi-floor = multiple files, by floor only) ☐ Single modelspace, R2010, $INSUNITS=4 (mm) ☐ No Xref used ☐ No DWG produced (MVP) ☐ No merge-after (Importer) used ☐ Audit tag present in XDATA, survives (not stripped) REFACTOR (PART 2) ☐ Generators converted to contributors (contribute(msp, gi)) ☐ CompositeA...

10. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md:628
   score: 45.577
   heading: Revisions
   chunk_id: ctx_ef18309dd0_0025
   excerpt: verlapping | | **discipline prefix** | A-/E-/S- layer name start, enables whole-system toggle | | **per floor** | One composite DXF per building floor (the only valid split) | --- ## Self-Audit (machine-checked completeness — run this) ```bash # scripts/verify/audit_dxf_composition_spec.sh # Proves every promised section exists. Cipher/CI runs this. set -uo pipefail DOC="SCAFFOLD_DXF_COMPOSITION_SPEC.md" required=( "## 1.1 One Modelspace" "## 1.2 Why NOT Xref" "## 1.3 Why NOT DWG" "## 1.4 Why NOT Merge-After" "## 1.5 AutoCAD Example" "## 1.6 LOCKED Deci...

11. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:904
   score: 44.006
   heading: 4.8 Implementation Data Contract (B8 — current code vs required model)
   chunk_id: ctx_0bbca60e20_0037
   excerpt: E RUNTIME SOURCE TABLES / MODELS (can be mapped, not guessed): - RoomBoundaryVertex / WallSegment / Opening - ElectricalDevicePlacement - PipeRoute - SiteBoundaryVertex - RoofPlane / RoofPlaneBoundaryVertex - StructuralGrid / Column / Footing MISSING FIRST-CLASS SOURCE DATA (must be added or explicitly NEEDS_DATA): - stair_shaft with stable x/y footprint across floors - riser_zones[] with system type, x/y footprint, floor span - electrical route vertices with typed vertex role: waypoint, turn, junction, home_run, riser_up, riser_down - pipe route vertic...

12. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1045
   score: 43.706
   heading: 4.10 Preliminary Geometry Guard (B10 — current generator cannot be construction proof)
   chunk_id: ctx_0ab15b965b_0041
   excerpt: t floor's DXF - stack floor 2 over floor 1 in the same coordinates - use multiple discipline files as the split - claim "one house" without per-file lineage proving it ``` ## 4.10 Preliminary Geometry Guard (B10 — current generator cannot be construction proof) ``` This is the anti-fake rule for the current implementation. CURRENT ACCEPTABLE USE: Existing room-size / row-packing geometry can remain for: - owner preview - preliminary schematic - early floor-plan visualization - smoke/file-open parser proof CURRENT FORBIDDEN CLAIM: Existing row-packed roo...

13. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:238
   score: 42.949
   heading: PART 2 — GENERATOR REFACTOR
   chunk_id: ctx_a056b5461b_0010
   excerpt: ill holds everything. This is the "one drawing, every system, toggle to focus" behavior — delivered by layers in a single modelspace. No tabs to switch, no files to reference. ``` ## 1.6 LOCKED Decisions ``` ┌─────────────────────────────────────────────────────────────┐ │ LOCKED — DXF COMPOSITION (do not re-litigate) │ ├─────────────────────────────────────────────────────────────┤ │ 1. Output: ONE composite DXF PER FLOOR (R2010 / AC1024) │ │ Multi-floor project = multiple floor DXFs in ONE package │ │ Split is by FLOOR only — never by discipline, neve...

14. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:72
   score: 42.404
   heading: 1.0 Model vs View — the distinction that resolves everything
   chunk_id: ctx_9f0ea04c98_0003
   excerpt: false PASS) META (3) [ ] Completeness Contract (this box) [ ] Acceptance Criteria [ ] Glossary TOTAL: 35 required checks + Self-Audit. Audited by grep at the end. ``` --- # PART 1 — COMPOSITION MODEL ## 1.0 Model vs View — the distinction that resolves everything ``` The single most important idea in this spec (and the source of the earlier contradiction). Read this before anything else. ONE HOUSE = ONE canonical MODEL (the source of truth) MANY FILES = MANY VIEWS of that model (normal + correct) THE MODEL (one per design_run — never "many files = one h...

15. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:980
   score: 41.991
   heading: 4.9 Export / Package Mapping (B9 — how per-floor DXFs surface)
   chunk_id: ctx_e19844113d_0039
   excerpt: } } RULE: The assembler may read spec_json only as a backward-compatible source while migrating, but the implementation handoff must explicitly map each field to a typed source table/model or mark it NEEDS_DATA. Loose "whatever is in spec_json" is not an acceptable construction-grade contract. ``` ## 4.9 Export / Package Mapping (B9 — how per-floor DXFs surface) ``` The product currently has one public document code: FLR-PLAN-DXF. This spec requires one composite DXF per floor. Therefore the implementation must choose one of these explicit surfaces; it...

16. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:677
   score: 41.149
   heading: 4.2 Floor Arrangement Rule (B2 — how floors lay out)
   chunk_id: ctx_0cce47774e_0028
   excerpt: t, see §4.5): If the model lacks per-floor footprint or stair/riser alignment, those parts are NEEDS_DATA — composition does not invent floor outlines or shaft positions. ``` ## 4.2 Floor Arrangement Rule (B2 — how floors lay out) ``` DEFAULT (the locked output): ONE composite DXF per floor. house_proj123_floor1.dxf, house_proj123_floor2.dxf, ... Each: that floor's modelspace, all disciplines, layer-separated. OPTIONAL combined DXF (if a single file is explicitly requested): Floors placed SIDE-BY-SIDE in modelspace, NEVER stacked on same coords: Floor 1...

Required Reads:
- src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md
- src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md

Agent Instruction:
- Read the listed sources before planning or editing.
- Include these chunk_ids/source paths in CONTEXT_RECEIPT.
- If the task also changes code, run CodeGraph for impacted symbols.
