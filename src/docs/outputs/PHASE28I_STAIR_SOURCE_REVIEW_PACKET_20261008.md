# Phase 28I Stair Source And Canonical Source-Map Review

## Task Identity

Date: 2026-10-08. Owner: Artesia. Status: LOCAL_PARTIAL / NEEDS_EVIDENCE.
Workspace: `D:\Linux_Work\SCAFFOLD_canvas_detail` only.
Branch: `codex/phase28-engineer-ready-cad`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
This is an uncommitted working-tree checkpoint, NOT a deployed revision.
Original Phase28I goal remains ACTIVE. No LOD350 implementation expansion.

## Authority And Acceptance Contract

Read the approved attachment `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`,
canonical `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`, active Phase28
SPEC/CONTEXT/28I-PLAN, BIM Native source-of-truth index, CAD Quality section12,
Live Acceptance Protocol and Review Packet Contract. This slice implements
28I-29 source handoff and corrects an independently reproduced truth defect.
It does not replace required stair materialization/drawing in 28I-29/30/34.

Acceptance for this slice:

- Frozen stair IDs, floor range, coordinates, properties and provenance reach
  the actual DXF package; metres convert to millimetres exactly once.
- Plural shafts coexist with detached singular compatibility data; consumers
  cannot mutate their frozen source or sibling export through shared aliases.
- Invalid geometry/floor/source identity fails with a source path, not an
  invented default, uncaught overflow or mixed-type sorting exception.
- Every delivered source-map path identifies its actual serialized instance.
  Rehashed wrong-target, missing and duplicate paths must fail the existing
  CAD Quality parser used by live file-open, independently of the producer.
- Missing flights/landing/treads/headroom remain visibly unresolved; a valid
  shaft footprint is not a complete or engineer-approved staircase.
- Native scale, actual output and source bindings are inspected separately
  from full reference-detail, cross-document, live and human acceptance.

## Changed Files

| File | Purpose |
|---|---|
| `src/backend/app/services/exports.py` | Remove unconditional shaft data drop; preserve actual source identity/units/properties with project/spec validation |
| `src/backend/app/services/generators/base.py` | Add plural transport and detached singular compatibility; preserve existing positional inputs |
| `src/backend/app/services/generators/drawing_set_model.py` | Validate/hash/trace shafts, reject concave-footprint conflicts, sort accepted numeric transports and handle overflow; derive source-map paths from canonical serialized order |
| `src/backend/app/services/generators/cad_package_contract.py` | Honest stair-detail gap on affected plans/sections/index; prevent index footer from claiming no gaps |
| `src/backend/app/services/generators/cad_quality.py` | Independent source-target inventory and exact path/type/ID checks, including omissions and duplicates |
| `src/backend/tests/unit/test_export_geometry_payload.py` | Actual source adapter, units, detached nested data and invalid-source cases |
| `src/backend/tests/services/test_phase28_drawing_set_model.py` | Geometry/source/hash invariants, all-collection path binding and actual ZIP rehashed mutations |
| `src/backend/tests/test_architecture_snapshot.py` | Actual snapshot serialization/restoration to export handoff, without mutable aliases |
| `scratch/probe_current_cad_native.ps1` | Explicit local stair fixture scope using existing native harness |
| `scratch/inspect_stair_handoff_native.py` | Earlier immutable native readback |
| `scratch/review_stair_source_handoff.py` | Rebuild actual package from retained source, compare unchanged meaning, independently read fresh native bytes and bind final tests/current code hashes |

No route/auth/permission, calculator, BOQ, PDF/XLSX business logic or frontend
was changed in this slice. The source-map correction applies to all existing
mapped collections, so the final reader/truth contracts were also rerun.
Other inherited dirty files are not reviewed or approved by this packet.

## Reproduction And Verification Log

- Earlier adapter RED: 8 failures; model RED: 15 failures. Source snapshot
  initially failed because its test incorrectly marked an editable spec row
  as run-owned; only that fixture was corrected, not snapshot immutability.
- Self-review RED: numeric transport strings caused `str`/`int` sorting
  TypeError; extreme integer caused OverflowError instead of a source error.
- Existing equivalent-order test exposed different source maps for identical
  semantic models. Fresh readback found two wall paths pointing at the wrong
  canonical indices. The initial readback refused this mismatch; no assertion
  was removed to make it green.
- Three rehashed ZIP mutations exposed missing parser target checks. The new
  reader rejects wrong-target, omitted and duplicate paths even when model,
  source-map file and outer manifest hashes have all been updated.
- Final five-file source/model/snapshot/truth/live-test-contract regression:
  **405 PASS, 0 failures/errors/skips**, 33.25s. JUnit:
  `scratch/stair-source-canonical-final-reader-20261008.xml`.
  SHA-256: `43154bcf80eeddb73a2002d2881b058d7ee3100f4c9eac1c0a7293d3ce5f2538`.
  Live-test-contract tests inspect acceptance-test code; they are NOT a live
  browser run. Truth/source tests execute locally, without a production DB.
- Earlier broad four-file regression: 308 PASS. It predates the final footer,
  source-map and reader changes. Earlier two-file architecture/MEP render
  regression: 257 PASS, 560.50s; started before canonical-map/reader changes.
  Neither count is represented as final-current coverage or added to 405.
- Ruff scoped checks, Python compilation and scoped `git diff --check` pass.
  Git reports ordinary LF/CRLF conversion warnings, not whitespace errors.

## Exact Evidence

Final readback:
`scratch/stair-source-self-review-final-20261008.json`.
SHA-256: `c95b023f324bbca01408f188e25ff56c69c84d03ddbe9d141fd1b644dce75a45`.
It records current code hashes, exact test receipt, actual native byte bindings,
six unchanged model-meaning predicates and both corrected source paths.
The actual newly generated model equals the currently validated model, including
the corrected source map. Geometry, source IDs/references and semantic model
hash are unchanged; only incorrect map paths were repaired.

| Artifact | SHA-256 |
|---|---|
| Current TEST ZIP, `scratch/stair-source-canonical-map-20261008.zip` (95,564 bytes) | `04aade5ca7cf27a3a744d2d0c0d36f4c3eb43ce70ea5dc94fc788e4f920e7244` |
| Actual A-ARCH DXF member | `9ddfdffbb5b73196686e1d2885bed564783a98d1a5b01611500dcc0caf008767` |
| Actual native PDF | `9be77b5146fc16dca31014b9cc857d51af490042c0b044a88f634fb0895b0d45` |
| Earlier immutable stair checkpoint, retained | `7071afb8b34282589615c88f164e1eb41b6360184a548051cd485a69c0fcb2e1` |

Native directory:
`scratch/acceptance-runs/phase28i-stair-handoff-20261008/native-canonical-map/`.
Actual AutoCAD2026 Core Console opened DXF, AUDITed, saved DWG, reopened and
AUDITed again, then plotted that exact DWG. All AUDIT error/fix counts are zero.
Ten file bindings cover source DXF, DWG, logs, PDF and all four page images.

## Visual And Runtime Evidence

Fresh actual A-000/A-201/A-202/A-401 were visually inspected, not reference
images or manifest placeholders. A-000 now prints seven declared gaps and
wraps the stair warning; it does not print `GAPS: NONE DECLARED`.
A-201/A-202 are deliberately sparse source TEST floors, not the canonical
full requested house. Actual stair flights are still absent, visibly declared.
A-401 still contains source-incomplete facade rectangles with roof/slab warnings.
This is a failed detail requirement, not approval because a file opened.

Native scale: PASS. At 1:50 the 5m bar measures 99.991334mm vs 100mm;
at 1:100 it measures 49.995667mm vs 50mm. All16 actual model-wall projections
pass the existing 0.05mm paper tolerance; maximum endpoint error 0.028030mm.
A-000 is NTS and not counted as a measured-scale drawing.
Native drafting: PASS for these four TEST pages only.
Original CAD Quality: **FAIL**, with `ELEV-SOUTH/NORTH/WEST/EAST` below the
source-completeness contract. The final source-target parser passes the real
corrected package while rejecting corruptions; it does not override that FAIL.
Outlined SHX/native text is not automated glyph-by-glyph readability proof.

## CAD Quality Matrix

All25 rows remain required. Code/parser cells describe this slice's proof,
not the whole product. Live/post-deploy proof is absent for every row here.

| Requirement | Doc row | Code exists | Parser test / actual evidence | Live/post-deploy | Status | Owner |
|---|---|---|---|---|---|---|
| AC1024/mm | 1 | Existing generator | Actual ZIP parser | None | LOCAL_ONLY | Artesia |
| Canonical layers | 2 | Existing registry | Actual ZIP parser | None | LOCAL_ONLY | Artesia |
| Audit XDATA per floor | 3 | Existing tags | Full field audit not renewed | None | PARTIAL_SHALLOW | Artesia |
| Manifest lineage | 4 | Existing export + map repair | Actual hashes, path/type/ID and rehashed mutations | None | LOCAL_ONLY | Artesia |
| Building != run | 5 | Existing identity check | Actual ZIP parser | None | LOCAL_ONLY | Artesia |
| Contiguous floors | 6 | Existing validation | Invalid stair floor/range and two-floor fixture | None | LOCAL_ONLY | Artesia |
| Viewport == scale label | 7 | Existing viewport policy | Three measured native sheets | None | LOCAL_ONLY | Artesia |
| Scale bar | 8 | Existing scale bar | Actual native measurements | None | LOCAL_ONLY | Artesia |
| Dimension count >=4 | 9 | Existing generator | Actual sparse TEST parser only | None | PARTIAL_SHALLOW | Artesia |
| Dimension tolerance | 10 | Existing dimension map | Native wall metrology is not full dimension-value proof | None | PARTIAL_SHALLOW | Artesia |
| DIMSTYLE locked | 11 | Existing styles | Full style lock not renewed | None | PARTIAL_SHALLOW | Artesia |
| Arrowheads | 12 | Existing styles | Dedicated row proof not renewed | None | NEEDS_TEST_PROMOTION | Artesia |
| Layer lineweights | 13 | Existing registry | Actual ZIP predicate | None | LOCAL_ONLY | Artesia |
| Title block fields | 14 | Existing title renderer | Actual native gap/footer inspection | None | LOCAL_ONLY | Artesia |
| Source status | 15 | Shaft gap preserved | needs_data / NEEDS_ENGINEER_INPUT remains visible | None | LOCAL_ONLY | Artesia |
| Product PDF/DXF scale | 16 | Existing generators | AutoCAD PDF is not product floor-plan PDF | None | PARTIAL_SHALLOW | Artesia |
| Product PDF/DXF dimensions | 17 | Existing cross-artifact gate | Paired product PDF absent | None | NEEDS_TEST_PROMOTION | Artesia |
| PDF mojibake | 18 | Existing font paths | Full Thai/native glyph proof absent | None | NEEDS_TEST_PROMOTION | Artesia |
| Combined no stacking | 19 | Existing view isolation | Sparse native fixture only | None | PARTIAL_SHALLOW | Artesia |
| Fail-closed verdict | 20 | Existing quality gate + new target check | Three rehashed mutations reject; real source-incomplete CAD FAIL retained | None | LOCAL_ONLY | Artesia |
| A6 sections | 21 | Source-gap contract | Stair/cut/slab sources unresolved | None | NEEDS_IMPLEMENTATION | Artesia |
| A7 roof | 22 | Existing roof generator | No roof source in this TEST | None | NEEDS_DATA | Artesia |
| X3 setbacks | 23 | Existing site generator | No surveyed site in this TEST | None | NEEDS_DATA | Artesia |
| DIMSCALE per layout | 24 | Existing styles | Full style-row proof not renewed | None | NEEDS_TEST_PROMOTION | Artesia |
| Visual live gate | 25 | Existing Playwright/live reader | Local native + static contract tests are not UI live proof | None | SEPARATE_GATE_NOT_CAD_QUALITY | Artesia |

## Cost Ledger

Fresh native directory: 1,200,774 bytes (~1.15MiB). Prior three native
diagnostics: 2,891,393 bytes, retained including sparse-wall FAIL evidence.
Combined native files: 4,092,167 bytes (~3.90MiB), excluding JUnit/checkpoint
JSON and separate source ZIPs. No cloud dispatch/deploy, Actions upload or GCS
upload in this slice. No claim about current cloud quota or production bill.

## Open Work And Next Action

`brief_materialization.py` still does not persist generated stair shafts;
`room_program.py` and `layout_engine.py` still do not reserve the shared
two-flight/landing stair void before room packing. The adapter no longer drops
existing source, but it cannot replace that missing source pipeline. Next
implementation is the approved deterministic, versioned-profile stair source,
reservation and actual plan/section/Canvas rendering, preserving locked rooms.
Do not spend successive turns only improving gap warnings or green gates.

Full requested Brief/DB lineage, real flights/landings/treads/headroom/void,
all-sheet Ref detail >=80, product PDF/XLSX/BOQ parity, selected-run Canvas and
Files inventory, deployed UI/download/hash/account isolation/cleanup, native
variation matrix and human editing remain OPEN. No native-unavailable,
budget-blocked, skipped or source-gap state is promoted to PASS.

GLM primary: NOT_RUN, user-directed self-review.
GPT secondary: Artesia self-review, not an external reviewer PASS.
Opus UX: NOT_RUN, no frontend edit.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE. Goal remains ACTIVE.
