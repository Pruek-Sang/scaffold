# Phase 28I Section Cut Poche Review Packet

Date: 2026-10-07. Status: LOCAL PARTIAL; full goal NEEDS_EVIDENCE.

## Acceptance Contract

Approved plan tasks 25.4/30.5 and D-SECTION require native cut material
excluding openings/voids. Previous genuine A-501 plot had no cut poche even
though the generic drafting score was 100. This change adds generic solid
architectural cut poche, not an inferred concrete/brick material or BOQ item.
Source dimensions, source gaps, calculations and API contracts are unchanged.

## Changes And Ownership

- `dxf_section_elevation_views.py`: wall material spans already clipped around
  actual source apertures, and slab spans already clipped to footprint/voids,
  receive separate editable HATCH entities on registered A-WALL-HATCH. BYLAYER
  color, source section/floor/wall/span references and graphic-only recipe.
- `cad_truth_gate.py`: mandatory architectural truth branch now checks actual
  hatch boundaries against contours checked by the independent source host
  and slab projection gates. Missing/duplicate/foreign fills, filled voids,
  hidden/frozen entities, white/transparent overrides and curved boundaries
  fail. It does not call the renderer's clipping helper to judge source truth.
- Existing architectural tests extended, not a parallel export pipeline.
  Four normal/reversed/oblique/parallel cuts retain independent area/void
  checks and nine actual entity mutation controls per cut.

## Verification

First implementation regression: 255 PASS, zero skips, architecture plus CAD
truth files; `scratch/section-poche-regression-20261007.xml`. This predates the
final BYLAYER/white/transparency/bulge hardening and is not final-byte proof.

Final revision: 10 focused wall/slab tests PASS, 106 CAD truth tests PASS, and
the existing full explicit-source joinery export/PDF/mutation test PASS.
Receipts: `scratch/section-poche-focused-final-20261007.xml`,
`scratch/section-poche-final-truth-20261007.xml`,
`scratch/section-poche-final-source-20261007.xml`. Zero selected skips.
Pinned Ruff and scoped diff whitespace checks pass.

Actual AutoCAD 2026 AUDIT -> DWG -> reopen -> AUDIT -> native PDF/PNG,
complete final ZIP A/E/S inventory: 18 pages. Exact bound inspector result
is FAIL, not PASS: E-601 composition/editability and S-101 editability remain
red. All 18 paper scale checks PASS; this does not prove every section/roof
dimension or every reference detail. All nine A generic drafting checks PASS.
Visual inspection of actual A-501/A-502 output shows solid cut walls/slabs
and preserved opening voids; no human editing acceptance is claimed.

Evidence root:
`scratch/acceptance-runs/phase28i-section-poche-final-20261007/`.
Native images: `native/a-arch-rendered-layouts/layout-7.png` and `layout-8.png`.
Final root: 88 files, 4,428,418 bytes. Intermediate native root preserved:
`scratch/acceptance-runs/phase28i-section-poche-20261007/`,
84 files, 4,212,958 bytes. No Actions/GCS upload, paid service or deployment.

## Exact Hashes

SHA-256:

| Artifact | Hash |
| --- | --- |
| dxf_section_elevation_views.py | 00ef5f058a0eac75188246829e73a3ced865b3ecd439036256fdcb58f3c6901f |
| cad_truth_gate.py | a322794ef81239eedf4e9dde43323c06cb4e57ccd364d8cbb9a31917f1495123 |
| test_phase28_architectural_dxf_views.py | 6021eb09117c536a50788d9ebe4b0d4fd29d19dccac6a88a5d07ab9386b7ca60 |
| Final pytest/test_source_joinery_reaches_re0/joinery-package.zip | 3e602ead60a9e072abdba11416a29c0547b909bb27062bfe3f6461e37198ce2f |
| scratch/section-poche-final-native-20261007.json | aaa53b56ef2d9a5be0e5b95c1e52c0bfe31778c328585f2dc2f6f9a86b6586bf |

## Limits And Review

Explicit TEST source fixture, not persisted real Brief/design-run. No sanitary
source inventory in this fixture; A/E/S is not a substitute for complete A/P/E
live proof. No inference of stairs, roof section assemblies or hidden structural
components. Full component reference/native detail coverage, all source truth,
selected-run UI/Files/download/isolation/cleanup, cloud execution, human edits
and GCS-primary cost gates remain OPEN. Current patch is uncommitted; hashes
bind working bytes, not a deployed Git SHA. Self-review performed; no external
reviewer PASS, Phase PASS, LOD350 or construction approval claimed.
