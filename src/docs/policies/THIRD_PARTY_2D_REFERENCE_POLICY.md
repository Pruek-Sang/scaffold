# Third-Party 2D Reference Policy

Date: 2026-10-04

## IngeTrazo Snapshot

- Upstream: https://github.com/ingelibre/ingetrazo
- Pinned commit: `6be29fe437a7cd992d4e079f71720821b25216b9`
- Location: `src/shared/third_party/ingetrazo_2d/upstream/`
- Inventory and per-file SHA-256: `src/shared/third_party/ingetrazo_2d/UPSTREAM_MANIFEST.json`
- License: GPL-3.0-or-later, retained verbatim in `upstream/LICENSE`.
- Status: imported reference snapshot; no production runtime import, dependency installation or application integration.

The source set covers sheet composition, physical scales, paper sizes, dimensions,
chain/radial/angular dimensions, leaders, text, north/scale marks, title blocks,
legends, primitive drawing/editing, hidden-line projection and DXF exchange.
Relevant upstream regression tests, editor resources, translations and all four
upstream example PDF sheets accompany it. Shared geometry and Qt viewport files
are identified separately because some 2D behavior lives inside mixed 3D modules.
This is not a standalone runnable extraction of the upstream application.

## Usage Rules

1. Keep upstream files byte-identical. Store SCAFFOLD adaptations outside the
   snapshot and identify their origin and license before incorporating code.
2. Keep upstream copyright, SPDX notices, AUTHORS and LICENSE with any copies.
   Storage here does not change SCAFFOLD's license or establish that GPL code can
   be incorporated into a differently licensed distributed application.
3. Use drafting and test approaches as references. SCAFFOLD's immutable models,
   formula registry, safety profiles and project lineage remain authoritative.
4. Explicitly convert upstream metres to SCAFFOLD millimetres; paper remains mm.
   Verify printed geometry and dimensions rather than trusting declared scale.
5. Do not import `.igz` model examples, Blender resources, solids tools or 3D
   exporters in this task. Deferred files remain listed in the manifest.
6. Exclude upstream tests from normal SCAFFOLD pytest collection and application
   packaging. They are reference tests; upstream test success is not SCAFFOLD
   correctness or live acceptance.
7. Refresh only through `scratch/import_ingetrazo_2d.ps1`, review selection and
   record the new commit, inventory and hashes. Do not silently track upstream HEAD.

## File Policy: SCAFFOLD Capability Gaps

Updated 2026-10-04; this is the missing/partial-capability register requested
by the user. Imported reference files are not enabled features. Status below
describes inspected implementation scope, not live acceptance. The detailed
adoption plan is section 6.7 of
`src/docs/outputs/PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`.

The ten-capability disposition is explicit in plan section 6.7.7
(IG-C01 through IG-C10): generated drawing improvements are current work;
interactive drawing/edit history/snapping/sheet editing/user templates/live
associative editing, terrain and CAD import have named follow-up deliverables.
Their presence in the plan does not activate the imported code. Section 6.5.4
adds readable multi-line 3P text and centred numeric cells across CAD/XLSX/PDF;
section 6.7.8 specifies Cloud execution, precise detail errors and bounded
evidence. Keep GAP-IG statuses until the applicable runtime proof exists.

| Gap ID | Capability / inspected status | Disposition and owner | Evidence required to change status |
|---|---|---|---|
| GAP-IG-01 | General solid-aware orthographic hidden-line removal: NOT PROVEN IN PRODUCT. Current architectural prism/roof projection is narrower than upstream `core/hlr.py` | Defer general HLR engine; fix demonstrated supported-view occlusion in `architectural_plan_geometry.py` / `dxf_section_elevation_views.py` only | Known depth/topology, red occlusion case, independent front/side/section visibility proof; no synthetic missing solids |
| GAP-IG-02 | Source-bound radial/angular dimension support: NOT LOCATED in inspected generator search; linear drafting exists | Conditional extension of current dimension/source map, task 24.4; not required on objects without applicable curved/angled geometry | Actual supported source case, native radius/angle measurement, correct displayed value and editable dimension; recheck owners before implementing |
| GAP-IG-03 | Complete multi-view material/edge/detail coverage: PARTIAL. Roof tile/metal recipes and elevation recess hatch exist, but that is not all-sheet/native/live proof | Extend existing roof/elevation/section profiles in tasks 25.4/30.5; no duplicate material renderer | Every applicable source instance/face, clipped holes, direction, native monochrome readability and unchanged graphic-only quantities |
| GAP-IG-04 | Terrain/chainage/profile composition: UNSUPPORTED IN THIS ADOPTION; source survey/terrain evidence not established | Defer; upstream `PerfilTerreno`/chainage helpers remain reference only | Separate requirements, surveyed source model, units/authority and cross-view tests before activation |
| GAP-IG-05 | IngeTrazo interactive composer, IGZ round-trip, generic ornamental arch/pergola/bench/fountain/solar-street-pole library and 3D rendering: NOT ACTIVATED | Defer outside 28I; do not copy example objects into residential models | Explicit scoped product request, source/calculation contracts, licensing/dependency review and runtime acceptance |
| GAP-IG-06 | Manufacturer-specific fixtures, multi-bowl contours, physical outlet/host proof: PARTIAL/UNSUPPORTED. Current `sanitary_fixture_presentation.py` supports single-bowl preliminary contours and reports host/outlet gaps | Refine existing five fixture types; preserve real placement/port gaps under tasks 27.3/33.4/33.9. No new product dimensions from fountain imagery | Selected catalog/profile dimensions and provenance, containment/clearance/port topology, count/route/BOQ parity and recognizable native contours |
| GAP-IG-07 | Consistent detail/view cross-reference and per-view radius/angle/caption coverage: NEEDS_EVIDENCE, not an assertion all links are absent | Audit current sheet index/contract and fill demonstrated gaps via tasks 23.3/24.4/31.3 | Each detail mark resolves to actual sheet/view and parent; exact scale, no dangling or duplicate references |
| GAP-IG-08 | Equal adopted detail across Canvas/PDF/DXF and required cloud/native checks: NEEDS_EVIDENCE | Tasks 34.3-37.4 through existing adapters/oracles; no parallel export path | Same selected run and model IDs, physical-scale/feature proof on downloaded bytes, complete execution inventory and final human review |

### Placement And Activation Rules

- Vendor sources, upstream documentation and four original PDFs stay together
  under `src/shared/third_party/ingetrazo_2d/upstream/`, byte-identical with
  original license and manifest hashes. Do not patch the vendor snapshot.
- SCAFFOLD plans, capability disposition and reference contracts belong in
  `src/docs/`; rendered inspection crops/temporary reports and helper scripts
  belong in `scratch/`. Do not promote scratch screenshots to product output.
- Production adaptations stay with their existing backend generator/profile
  owners or frontend Canvas owners. Reusable recipes must not create an
  implicit runtime dependency on the reference folder.
- The sample PDFs contain raster views and perspective illustrations as well
  as vector annotation. They are composition references, not native DXF
  completeness proof. The upstream R12 LINE exporter is not a replacement for
  SCAFFOLD native dimensions, blocks, HATCH, layouts and source XDATA.
- Roof/window/sanitary detail already implemented must be extended and tested,
  not mislabeled missing to justify a rewrite. Unknown coverage remains
  NEEDS_EVIDENCE until independently checked.
- A gap closes only with implementation, test, native/live and human evidence
  applicable to that feature, each recorded separately. A policy edit, vendor
  import, green upstream test or impressive reference PDF cannot close it.
- Do not implement deferred objects merely to match image density. No sample
  engineering values, material selections, prices or standards become product
  truth. Original Obsidian electrical references still govern E-601/E-602;
  these PDFs do not supply SLD symbols or a panel-schedule specification.


## Useful Entry Points

| Concern | Upstream file |
| --- | --- |
| Paper model and exact scale | `core/composition.py` |
| Editor and PDF painting | `views/composer.py` |
| Dimension and leader model | `core/dimension.py`, `core/textlabel.py` |
| Hidden-line classes and sections | `core/hlr.py`, `core/section.py` |
| DXF exchange | `formats/dxf_out.py`, `formats/dxf_in.py`, `formats/dwg_bridge.py` |
| Scale/text/leader regressions | `tests/test_composer_*.py`, `tests/test_cota_*.py` |
| Published drawing sheets | `examples/*.pdf` |

Agent context: read this policy together with `AGENT_GRAPH_TOOLING.md`, the active
Phase 28I contracts and the current CAD truth/native/live acceptance requirements.
