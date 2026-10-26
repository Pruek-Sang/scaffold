# Phase 28I Stair Section And Proposed Slab Opening Checkpoint

## Task Identity

- Date: 2026-10-08. Worker/self-reviewer: Artesia.
- Workspace: `D:/Linux_Work/SCAFFOLD_canvas_detail`, existing branch
  `codex/phase28-engineer-ready-cad`; base HEAD
  `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
- Existing 28I-29/30/32/36/37 work, not a new phase or LOD350 implementation.
- Large inherited dirty worktree retained. No bulk staging, commit or deploy.
- Previous implementation goal turn: PROGRESS (void/path hardening receipt).
  This continuation: PROGRESS (actual section source/ink and native evidence).
- Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE. Full original goal remains ACTIVE.

## Authority References

`AGENTS.md`; `.planning/ROADMAP.md`, `STATE.md`, phase28 `SPEC`, `CONTEXT`,
`28I-PLAN`; approved attachment and canonical
`PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md` (29.1/29.3,30.1,32.1,
DR-07, A-501/A-502 reference contract); `SECOND_BRAIN_AGENT_OS.md`;
`50_LLM_WIKI/gpt-reviewer-operating-contract.md`;
`testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, `SCAFFOLD_CAD_QUALITY_GATE.md`;
`governance/REVIEW_PACKET_CONTRACT.md`;
`BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`.

Canonical CAD quality skill was refreshed. The full repository graph is not
current runtime proof; the receipt records current scoped AST call references.

## Acceptance Contract

1. MUST: source riser/tread/landing faces intersect actual finite section cuts;
   no generic stair box, uncut projected flight, or renderer-side stair solving.
2. MUST: actual editable section station/elevation agrees with frozen world XYZ
   for forward/reversed/cardinal, transverse, coplanar, oblique and partial cuts.
3. MUST: subtract only an explicitly declared preliminary slab-opening proposal;
   an old reservation alone is not authority to cut a slab.
4. MUST: source status/gaps stay visible; no inferred thickness, reinforcement,
   guard assembly, wood finish, headroom approval or reconciled BOQ claim.
5. MUST: independent actual-ink controls reject deleted/moved/misowned/hidden/
   white/transparent/duplicated edges and a refilled source void. Existing live
   file-open truth consumer must execute the same reader.
6. MUST: inspect actual native sheets, physical scale, text overlap and exact
   ZIP/member/DWG/PDF/image hashes. Native plots are not product PDF parity.
7. MUST for full goal, still OPEN: real Chat/Brief/DB/Canvas/product PDF/XLSX/
   BOQ, all references/sheets/categories, exact-SHA deployment/live UI/Files/
   isolation/cleanup and human native editing/review.
8. NON_GOAL of this checkpoint: claim LOD350 or approve construction safety.

## Changed Files

| File / owner | Change and reason |
|---|---|
| `calculators/stair_geometry.py` | Explicit `upper_slab_opening` proposal, referenced boundary, source rule/level/preliminary coordination status; quantity-coordination gap |
| `generators/stair_presentation.py` | Strict additive proposal validation; pure finite vertical-plane/source-face intersection; merge shared collinear intervals while preserving every surface owner |
| `generators/architectural_plan_geometry.py` | Optional explicit proposed void polygons subtract from already source-clipped slab spans |
| `generators/dxf_section_elevation_views.py` | Receive validated stair sources, emit actual editable cut surfaces and readable coordination notes; only explicit proposals clip upper slab |
| `generators/dxf_generator.py` | Forward existing plural/singular-compatible stair source to existing section owner |
| `generators/stair_section_proof.py` | Independent coordinate-bound/station oracle, actual coverage/ownership/visibility/hash/duplication checks; no solver/renderer calls |
| `generators/cad_truth_gate.py` | Independently compute slab intervals with footprint/void edge stations and midpoint exclusion; invoke actual stair section oracle |
| `generators/cad_native_scale_proof.py` | Separately measure actual native section stair strokes, including short risers; constrain both plotted axes even for legitimate transverse tread cuts |
| `generators/cad_package_contract.py` | Keep access/opening/quantity/guard/finish/headroom gap explicit, not final approval |
| Existing architectural/DrawingSet/truth tests | Real package and independent mutation controls; existing fixture/export reused |
| `scratch/build_stair_plan_probe.py` | Optional section TEST fixture on the existing generator path |
| `scratch/review_stair_section_checkpoint.py` | Exact file/hash/native/JUnit/AST/cost readback; explicitly local, not live |

No endpoint/auth/orchestration/calculation formula, electrical/sanitary quantity
or business PDF/XLSX logic was modified. New source JSON is additive to the
existing frozen stair source; no database migration was introduced.

## Source And Truth Boundaries

The calculator, not renderer, now declares `upper_slab_opening` with
`boundary_ref=upper_void_vertices_mm`, `floor_level_mm=top FFL`, source rule,
`derived_preliminary` and `needs_engineer_review`. Its payload hash covers the
declaration. Provided malformed/falsely approved proposals fail validation.
Old schema/1 sources without it remain compatible but retain a full slab and
the visible caption `slab opening not supplied`. No silent legacy upgrade.

This proposal is NOT an approved structural opening and does not deduct slab
concrete/finish from a ledger. That missing cross-artifact reconciliation is an
explicit source/quantity gap, not a completed invariant. No safety rating or
1900mm measured headroom is inferred from these lines.

Sections contain only faces intersecting the finite cut. A longitudinal cut
through the first flight shows that flight and its landings, not an invented
view of the return flight. A transverse cut through two treads shows two
horizontal surfaces at different actual elevations. No underside or guard
assembly is fabricated from the surface-only source.

## Verification Log

All commands used the named worktree and
`scratch/tooling/phase28i-checks/Scripts/python.exe`. Pytest used
`SCAFFOLD_SKIP_DB_SEED=1`; none of these are real DB acceptance.

| Evidence | Terminal result | Interpretation |
|---|---|---|
| `scratch/stair-section-red-20261008.xml` | 8 FAIL | Existing section function did not receive stair source; actual missing capability reproduced |
| `scratch/stair-section-ink-focused-20261008.xml` | 8 FAIL,2 PASS | Reader implementation defect: unsupported LAYER DXF transparency attribute, corrected using actual layer API |
| `scratch/stair-section-package-focused-20261008.xml` | 1 FAIL | Test initially queried CAD Quality rather than the actual live CAD truth consumer; corrected consumer, no assertion weakened |
| `scratch/stair-section-final-regression-20261008.xml` | 708 PASS,292.67s | Five-file broader baseline; predates the final transverse-native branch and five extra finite-cut cases |
| `scratch/stair-section-variation-final-20261008.xml` | 15 PASS,3.23s | Current architectural stair tests, including off-cut/coplanar/oblique/partial/legacy behavior |
| `scratch/stair-section-current-readers-regression-20261008.xml` | 439 PASS,56.59s | Current DrawingSet/truth/live-contract files; zero failures/errors/skips |
| Scoped Ruff / diff check | PASS | No lint errors or whitespace errors; Git CRLF notices only |

Do not add these overlapping runs into a unique-test count. The 439-case final
JUnit SHA256 is `7b08a4ce4f2224be980c8faf7f239b0937483a46cc33eb20fc7ec2061a6fdebd`.
Independent actual-ink mutation loops test seven bad entities in eight
cardinal/direction contexts; native controls additionally test correct, missing,
scaled and white output for plan/longitudinal/transverse views. Four real ZIP
member mutations update the member hash and still fail the specific section/
slab predicate, not merely a checksum comparison.

Existing live consumer `scratch/test_live_file_open_artifacts.py` invokes
`verify_cad_package_truth` on downloaded bytes; its architecture branch invokes
the new source/ink oracle. Existing native producer uses
`build_native_scale_report`. These are local code/contract facts, NOT a current
cloud execution claim.

The legacy generic current-state audit was attempted and FAILED before report
refresh: its own source-selected1:50 fixture had12422.8x10425.2mm rendered bounds
against20000x10100mm allowed. No old snapshot is promoted to current PASS; no
scale/bounds assertion was loosened to make that historical probe green.

## Visual And Runtime Evidence

Native source is a LOCAL TEST handoff, not a full-prompt house. It has two
source rooms, two floors, a 3m stair and two explicit TEST section cuts/slab
thickness150mm. No claim those inputs came from an authenticated Brief run.

| Case | ZIP SHA256 | Bytes | Actual AutoCAD result |
|---|---|---|---|
| Legacy shaft before | `01a848f2cc760bec17c54f9192aedf7a80987797d8fdf41f5dadd4bbb31231b7` | 107070 | AUDIT0 -> DWG -> reopen AUDIT0;6 plotted A sheets |
| Frozen surfaces/proposed opening after | `033049f396e3e6d96796be4dd331b8e174767c66b1a0a1a9cb5490642133133e` | 122497 | AUDIT0 -> DWG -> reopen AUDIT0;6 plotted A sheets |

Packages: `scratch/stair-section-probe-final-20261008/{before,after}.zip`.
Native roots: `scratch/acceptance-runs/stair-section-native-{before,after}-20261008`.
Both actual A-501/A-502 after sheets were visually inspected by Artesia.
Their two captions remain readable below the drawing without text overlap.

| Native measurement | Result |
|---|---|
| A-501/A-502 5m bar at1:50 | 99.991334mm,0.05mm metrology tolerance |
| A-501 actual cut stair strokes | 19 measured; maximum endpoint error0.0294122681 paper mm |
| A-502 actual transverse tread strokes | 2 measured; maximum endpoint error0.0245944644 paper mm |
| Floor stair strokes retained | 28 lower +56 upper measured; local native PASS |
| After independent cut truth / drafting / native scale | PASS for this TEST source |
| Overall CAD Quality | FAIL: source-incomplete sections/facades and missing paired product PDF evidence |

Initial native readback correctly exposed an inadequate oracle assumption:
`CAD_NATIVE_MODEL_INVENTORY:A-502` required nonparallel stroke directions even
though a transverse source cut has only horizontal treads. Revised metrology
requires separately located traces spanning both plotted axes and independently
matches every endpoint/length/vertical separation. It does not fit scale to ink.
Native missing/scaled/white controls still FAIL. Same native bytes were reread,
not regenerated to obtain a different picture.

Initial receipt retained: `scratch/stair-section-native-readback-initial-20261008.json`.
Final current receipt: `scratch/stair-section-current-checkpoint-20261008.json`,
SHA256 `bd4f7394129ed35becb405da70e92ec031c564928da65abf8a9c026a09b6edc7`.
Before receipt: `scratch/stair-section-before-checkpoint-20261008.json`.
Receipts bind19 current code/harness hashes, native logs/DWG/PDF/images and
unchanged nonstair composition fields. SHX comments are not visible-glyph OCR
proof. Automated native glyph-value acceptance still NEEDS_EVIDENCE.

## CAD Quality Matrix

All25 rows retained. Current evidence is TEST-local; no row has new live proof.

| Requirement | Doc row | Code exists | Parser/current evidence | Live/post-deploy | Status | Owner |
|---|---|---|---|---|---|---|
| AC1024/mm | 1 | Existing | ZIP/native AUDIT | None current | LOCAL_ONLY | Artesia |
| Canonical layers | 2 | Existing + stairs | Plan/cut ink visibility | None current | LOCAL_ONLY | Artesia |
| Audit XDATA/floor | 3 | Existing + surfaces | Source/surface/hash IDs | None current | LOCAL_ONLY | Artesia |
| Manifest lineage | 4 | Existing | Bound ZIP/member/source hashes | Not real run | LOCAL_ONLY | Artesia |
| Building != run | 5 | Existing | Regression sentinels | None current | LOCAL_ONLY | Artesia |
| Contiguous floors | 6 | Existing | Two floor FFL/source surfaces | No DB acceptance | LOCAL_ONLY | Artesia |
| Viewport == label | 7 | Existing | Native1:50 plan/sections | None current | LOCAL_ONLY | Artesia |
| Scale bar | 8 | Existing | Native99.991334mm/5m | None current | LOCAL_ONLY | Artesia |
| Dimension inventory | 9 | Existing | Retained source/numeric sentinels | None current | LOCAL_ONLY | Artesia |
| Dimension tolerance | 10 | Existing | Source map + actual numerical ink | Missing paired live | LOCAL_ONLY | Artesia |
| DIMSTYLE | 11 | Existing | Current reader regression | None current | LOCAL_ONLY | Artesia |
| Arrowheads | 12 | Existing | Prior full path/head DXF controls | No GUI editing | PARTIAL_SHALLOW | Artesia |
| Lineweights | 13 | Existing | Actual cut vs surface strokes | None current | LOCAL_ONLY | Artesia |
| Title fields | 14 | Existing | Native/ATTRIB collision checks | No full long-title matrix | PARTIAL_SHALLOW | Artesia |
| Source status | 15 | Explicit proposed/gap | No false opening/BOQ approval | None current | LOCAL_ONLY | Artesia |
| Product PDF/DXF scale | 16 | Existing | Native plot only, not paired product PDF | Missing | NEEDS_TEST_PROMOTION | Artesia |
| Product PDF/DXF dimensions | 17 | Existing | No new product PDF/XLSX pair | Missing | NEEDS_TEST_PROMOTION | Artesia |
| PDF mojibake | 18 | Existing | SHX metadata not glyph-value proof | Missing | NEEDS_TEST_PROMOTION | Artesia |
| No stacking | 19 | Existing | Frozen floor/cut presentation | None current | LOCAL_ONLY | Artesia |
| Fail-closed | 20 | Extended actual source/ink readers | Rehashed bad ink/refilled void rejected | None current | LOCAL_ONLY | Artesia |
| A6 section | 21 | Actual stair surfaces/proposed void | Finite/reverse/oblique/coplanar/native cuts | Full source/detail/human missing | PARTIAL_SHALLOW | Artesia |
| A7 roof | 22 | Existing | Not enhanced here; overhead/headroom OPEN | Missing | NEEDS_DATA | Artesia |
| X3 setback | 23 | Existing | Common envelope/access/site still OPEN | Missing | NEEDS_IMPLEMENTATION | Artesia |
| DIMSCALE/layout | 24 | Existing | Current reader regression/native bar | None current | LOCAL_ONLY | Artesia |
| Visual live | 25 | Existing shared consumers | Static local contracts only | Missing | SEPARATE_GATE_NOT_CAD_QUALITY | Artesia |

## Known Risks And Unverified Items

Full original scope remains mandatory: shared floor/site envelope and access
connectivity; materializer/persistence/realDB rollback; actual stair opening
deductions in relevant quantities; headroom/beam/roof coordination; guard and
finish profiles; Canvas stairs; full A/E/P/S reference detail/category80;
paired same-run product PDF/XLSX/DXF/BOQ; exact-SHA reviewed commit/deployment;
real UI Generate -> Files -> Preview -> Download/hash/isolation/cleanup; native
glyph/void/dashed/arrow metrology and human editability/engineer review.

No native plot or TEST truth PASS substitutes for these. Source-approved
structural opening design and complete house circulation are still required.
No test was removed or skipped to obtain this checkpoint.

New before/after native roots retain3,452,717 measured bytes total. Zero cloud
dispatches, Actions uploads or GCS upload bytes this checkpoint. No account-wide
quota/billing-resolution claim. Do not reuse the unmeasured4GB/CD estimate.
Cloud cost/safety preflight is still required before deployment.

GLM primary: NOT_RUN, user-directed self-review. GPT secondary: Artesia
self-review, not external reviewer PASS. Opus UX: NOT_RUN; no frontend code
changed. Delivery remains NEEDS_EVIDENCE; original goal ACTIVE.
