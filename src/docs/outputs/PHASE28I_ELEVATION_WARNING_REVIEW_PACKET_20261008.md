# Phase 28I Elevation Warning Layout Review Packet

## Task Identity

- Worker: Artesia; date: 2026-10-08.
- Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`, branch
  `codex/phase28-engineer-ready-cad`, base HEAD
  `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
- Scope: original 28I-25 typography/layout and 28I-36 drafting review.
  No new phase/worktree, LOD350 implementation, source-value fabrication,
  endpoint/auth/calculator/PDF/XLSX business changes or wholesale staging.
- Inherited dirty files remain; hashes identify working files, not a deployed
  committed revision. Delivery is LOCAL_PARTIAL / NEEDS_EVIDENCE.

## Authority References

Current `AGENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, Phase 28
SPEC/CONTEXT/28I-PLAN, `src/docs/SECOND_BRAIN_AGENT_OS.md`,
`src/docs/SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md`,
`src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`,
`src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, and
`src/docs/governance/REVIEW_PACKET_CONTRACT.md`.

Closure authority: `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md` and
`C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
Previous auxiliary/XYZ/joinery packets remain open, not replaced by this slice.

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | Preserve every source warning and its source/status metadata |
| R2 | MUST | Measure final font bounds; separate rows below each elevation; no text collision/clipping or sub-2.5mm DXF text |
| R3 | MUST | Normal and missing-font cases pass; actual coordinate-overlap mutation fails independent existing oracle |
| R4 | MUST | Compare same source before/after; actual AutoCAD AUDIT/DWG/reopen/plot and all inventory hashes bind |
| R5 | MUST | Preserve physical scale and detect other-sheet regression; source-incomplete output must still fail overall quality |
| R6 | MUST for closure | Full Brief/DB, reference detail, native font/ink, live Files/Download/isolation, human edits and exact-SHA deploy proof |
| R7 | NON_GOAL | Invent fascia/slab/opening assemblies, waive failed sheets, expand into LOD350 or call local fixture production proof |

## Changed Files

| File | Narrow owned change |
|---|---|
| `src/backend/app/services/generators/dxf_section_elevation_views.py` | Deterministic measured warning rail and raw view bounds including its ink |
| `src/backend/app/services/generators/discipline_dxf_package.py` | Refit rail at actual viewport scale before existing four-view grid placement |
| `src/backend/tests/services/test_phase28_architectural_dxf_views.py` | Two parameter cases in existing suite, full export/no-source-mutation and actual coordinate mutation |
| `scratch/inspect_elevation_warning_native.py` | Read-only exact ZIP/native/hash/scale/drafting/current-quality inspection |
| This packet, canonical plan and attachment checkpoint | Scope, evidence and unresolved gates |

## Reproduction And Fix

Opening-assembly and fascia warnings both used model Y=-400; slab warning
used -600 regardless of final font. Real compound source gaps yielded four
A-401 text collision pairs. The helper now anchors below physical geometry,
uses actual ezdxf font ink bounds, reserves 4 paper mm from geometry and
1.5 paper mm between rows, sorts by gap marker/source plane/text rather than
transient handles, and retains full warning text. Existing final-scale fit
re-measures each facade before grid packing. Model source values do not change.

The focused fixture fixes its own historical roof source-ref/id mismatch
before reproducing the actual layout bug. It does not patch product source.
Intermediate fixture/setup errors and misplaced-patch failure receipts remain
under scratch; final tests ran only after correcting those faults.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | All 10 warnings in normal/missing-font exports; deep-equal input composition | Existing architectural suite | PASS | Local fixture only |
| R2 | MUST | Measured rows, complete raw bounds, final DXF >=2.5mm and no A-401 clipping | Existing font-bbox oracle: 4 collisions before, 0 after | PASS | Native outline glyph metrology separate |
| R3 | MUST | Real coordinates moved back onto another warning without changing tags/source | Existing independent oracle detects colliding text | PASS | Not a production cloud invocation |
| R4 | MUST | Three DrawingSet proof members byte-identical; 72 native artifact bindings | Before/after AutoCAD A9/E7/S2 inventory, 18 pages each | PASS | No P file in this fixture; not full scenario matrix |
| R5 | MUST | All three native scale reports PASS; no PASS-to-FAIL sheet change | A-401 only changed drafting scores; current CAD Quality remains FAIL | PASS | Other pre-existing output failures still block closure |
| R6 | MUST | Missing exact-SHA deployment/UI/human/full-Brief/reference proof | Local diagnostics cannot substitute | NEEDS_EVIDENCE | All original mandatory gates remain |

## Verification Log

Cwd for commands: `D:/Linux_Work/SCAFFOLD_canvas_detail`.

- Focused existing architectural tests: 3 PASS, 149 deselected, 10.87s.
  `scratch/elevation-warning-focused-verified-20261008.xml`.
- Four existing regression files: architectural views, CAD truth contracts,
  MEP mapper, live acceptance contracts; 598 PASS, 0 failures/errors/skips,
  614.14s, exit 0. Environment `SCAFFOLD_SKIP_DB_SEED=1` means pure tests,
  not DB proof. `scratch/elevation-warning-regression-20261008.xml`, SHA-256
  `384079390d2372fa1c0699f0572937c2f4c4628628a98a61a71c685a7652acaf`.
- Existing `scratch/probe_current_cad_native.ps1`: actual AutoCAD 2026,
  before and after each exit 0. Open/save AUDIT and reopen AUDIT found/fixed
  0 errors for each of three files. Reopened DWG hashes equal plot inputs.
  The generic probe scope tag is LOCAL_ONLY_SOURCE_JOINERY_FIXTURE; the
  actual content here is the compound-warning TEST fixture, not joinery
  approval or user Brief output.
- `scratch/inspect_elevation_warning_native.py --output
  scratch/elevation-warning-final-checkpoint-20261008.json --junit
  scratch/elevation-warning-regression-20261008.xml`: exit 0, no regeneration.
  Receipt SHA-256 `e8fe7f325bfe10339ee5ab46119fc00c9b391a58c26e53336d3c813b405ba031`.
- Ruff: both changed generator modules, existing test file and inspector PASS.

## Visual And Runtime Evidence

Native directory: `scratch/acceptance-runs/phase28i-elevation-warning-20261008`.
Before/after A-401: `native-before/a-arch-rendered-layouts/layout-6.png` and
`native-after/a-arch-rendered-layouts/layout-6.png`. Both full sheets inspected;
same source and same 1:150, no resized screenshot measurements as scale proof.
After image SHA-256 `089aec7f0d73eeb5103849d8121fc7b35c7a6baf723a91fdd4911dca217e0f01`.

- Before ZIP: `6ca2c54853fd2b785d2c85a35b60823db22176b72b8edbc0bc5b13b3f48b8c5b`.
- After ZIP: `2dfbc2c9b16fbcbe7d679ffc3784bee98f7674eb2a600e7eb7104ee744d2733e`.
- After A-DXF: `94ef2a8859cdfede42579a612d330989419ca5540638169bdd634bc31dd883d0`.
- After reopened A-DWG: `3e460a963bb670d81e0ebf7b7356071e523ba059afdc5aefffc001badf613852`.
- After native A-PDF: `db39bd95fd4b1bae93dc4cb1769eadcaa49e80214d3e493ee9ac71acb20d6982`.

Actual 5m native A-401 scale bar measures 33.316332mm vs 33.333333mm at
1:150; error 0.017002mm within existing 0.05mm tolerance, unchanged before/
after. All actual native scale reports PASS, including applicable wall checks.
This is not a claim that the four-view overview became 1:50.

A-401's existing drafting readability changes 0 -> 100 and its drafting
verdict FAIL -> PASS. Overall drafting still FAIL: unchanged E-601 composition
0/editability30 and S-101 editability30. Original CAD Quality still FAIL on
nine source-incomplete auxiliary layouts; paired product floor PDF evidence
is absent. No threshold lowered or source gap suppressed.

## CAD Quality Matrix Coverage

All 25 original rows remain required, no live/post-deploy proof in this slice.
Owner A = Artesia/28I. Previous row matrix is retained with these fresh limits:

| Requirement | Doc row | Code / parser evidence | Live/post-deploy | Status | Owner |
|---|---|---|---|---|---|
| AC1024/mm | 1 | Current exact package verifier | None | LOCAL_ONLY | A |
| Canonical layers | 2 | Current exact package verifier | None | LOCAL_ONLY | A |
| Audit XDATA per floor | 3 | Tags preserved; full field audit not renewed | None | PARTIAL_SHALLOW | A |
| Manifest lineage | 4 | Actual ZIP/member/native hash bindings | None | LOCAL_ONLY | A |
| Building != run | 5 | Current identity predicate | None | LOCAL_ONLY | A |
| Contiguous floors | 6 | No new full-row receipt | None | NEEDS_TEST_PROMOTION | A |
| Viewport == scale label | 7 | Actual all18 native denominator checks | None | LOCAL_ONLY | A |
| Scale bar | 8 | Actual all18 native measurements | None | LOCAL_ONLY | A |
| Dimension count >=4 | 9 | All required counts not renewed | None | NEEDS_TEST_PROMOTION | A |
| Dimension tolerance | 10 | Partial source-map proof inherited | None | PARTIAL_SHALLOW | A |
| DIMSTYLE locked | 11 | Complete style lock not renewed | None | PARTIAL_SHALLOW | A |
| Arrowheads | 12 | Dedicated row proof not renewed | None | NEEDS_TEST_PROMOTION | A |
| Layer lineweights | 13 | Current exact package predicate | None | LOCAL_ONLY | A |
| Title block fields | 14 | Current package/native sheet inspection | None | LOCAL_ONLY | A |
| Source-status enum | 15 | Valid enum; actual gaps still hard FAIL | None | LOCAL_ONLY | A |
| Product PDF/DXF scale | 16 | Native AutoCAD PDF is NOT product floor PDF | None | PARTIAL_SHALLOW | A |
| Product PDF/DXF dimensions | 17 | Paired product dimensions absent | None | NEEDS_TEST_PROMOTION | A |
| PDF mojibake | 18 | No complete Thai/native text proof | None | NEEDS_TEST_PROMOTION | A |
| Combined no stacking | 19 | Four elevations separated; not all combined modes | None | PARTIAL_SHALLOW | A |
| Fail-closed verdict | 20 | Source-incomplete current package FAIL | None | LOCAL_ONLY | A |
| A6 sections | 21 | Actual assembly/slab/footing source gaps | None | FAIL_CONTRACT | A |
| A7 roof | 22 | Actual drainage/structure source gaps | None | FAIL_CONTRACT | A |
| X3 setbacks | 23 | No surveyed-site renewal | None | PARTIAL_SHALLOW | A |
| DIMSCALE per layout | 24 | Full style-row proof not renewed | None | NEEDS_TEST_PROMOTION | A |
| Visual live gate | 25 | Local actual native is NOT live UI journey | None | SEPARATE_GATE_NOT_CAD_QUALITY | A |

## Known Risks

Warnings are finite existing generator strings, not an arbitrary long-note
pagination implementation. The native A-401 PDF has no extractable text
spans (outlined SHX); visual inspection and DXF measured-font collision
proof do not establish automated native glyph-by-glyph metrology. No native
text extraction PASS is claimed. Complete source assemblies/ref recipes,
reference-detail score >=80 per required sheet/category and human edits remain
separate gates. A blank facade must not acquire invented windows to pass.

## Cost Ledger

Measured before/after native evidence directory: 7,984,712 bytes (~7.61MiB).
Local native execution only; new cloud dispatch/deploy=0, Actions upload=0,
GCS upload=0. No production billing/quota statement. Retain failure receipts;
do not upload duplicated full before/after packages into normal Actions storage.

## Unverified Items

Full requested Brief/DB lineage, product PDF/XLSX/Canvas/Files inventory,
physical XYZ connectivity/takeoff/BOQ, all required reference-detail/native
variations, readable native glyph oracle for outlined text, human editing,
exact-SHA deployed UI/isolation/cleanup and GCS/WIF/cost roundtrip remain OPEN.
Scope remains original Phase28I; LOD350 is a future gap assessment, not a
completion label or permission to expand this renderer patch.

GLM primary: NOT_RUN (user-directed self-review).
GPT secondary: Artesia self-review, no external reviewer PASS.
Opus UX: NOT_RUN; no frontend edit.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE; goal remains ACTIVE.
