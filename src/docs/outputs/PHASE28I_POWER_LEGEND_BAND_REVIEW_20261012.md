# Phase28I Power Legend Band Review

## Task Identity

2026-10-12; Artesia self-review; canonical SCAFFOLD_canvas_detail worktree,
codex/phase28-engineer-ready-cad. Original goal ACTIVE, no new worktree or phase.
Previous goal turn made verified progress. This turn removes unnecessary
overview reduction without moving source devices or weakening1mm clearance.
Actual whole-house package still fails complete joint routing.

## Authority References

AGENTS.md; mandatory pasted-text-1.txt; 28-SPEC/28-CONTEXT/28I-PLAN;
STATE/ROADMAP; CAD quality skill/contract; BIM Native source-of-truth;
LIVE_ACCEPTANCE_TEST_PROTOCOL; REVIEW_PACKET_CONTRACT;
PHASE28I_SOURCE_ADMISSION_AND_GLYPH_FIT_REVIEW_20261012.md.
Human-approved E201/E202 codes + English legend + linked1:50 full-name details.
Outline-target question remains unanswered/unimplemented; centre anchors retained.

## Acceptance Contract

| ID | Requirement | Evidence |
|---|---|---|
| R1 MUST | Preserve actual printed English names and every detail link | Three independent serialized footer controls pass1/5 types and1/2/8 links; actual glyph bounds,3mm height and no overlaps |
| R2 MUST | Reuse physical reserved A3 space, not alter source scale numbers | Actual source model needs149.553mm at1:100; full158mm body bay restored. Actual viewport denominator100, not merely title changed |
| R3 MUST | Excess footer inventory expands a reserved band before fitting | Bottom legend reservation and extra label offset; large eight-link control passes within actual reserved bounds |
| R4 MUST | Source/device/dimension/room values unchanged |658 physical records,718 model entities,12 actual room strings/source symbol shapes equal; five corruptions rejected |
| R5 MUST | Complete actual routing/native/Ref80/live/all-document proof | NOT MET; real37 set still FAIL24; valid failed pair alone does not prove the whole set |

## Changed Files

- `cad_package_contract.py`: optional bottom-legend reservation; three-column
  English legend and three-column detail-link row counts. E201/E202 reuse the
  existing lower legend/key area instead of increasing the information band.
  Up to three rows keep original60mm information/32mm bottom band. Larger
  inventory increases the bottom band by only necessary5mm rows before fit.
  Existing enlarged50 crops/source inventory unchanged.
- `discipline_dxf_package.py`: actual viewport-relative footer positions;
  measured glyph bounds enforced inside the declared reserved region. Bottom
  callouts shift only by extra reserved rows so labels cannot occupy the legend
  block. No font reduction, aspect distortion, source position change, target
  offset, clearance/search-budget change or hidden numeric marker.
- Existing mapper tests: three native-DXF text readback controls, glyph
  dimensions/height/full inventory/actual bounds/no overlaps; no new suite.
- Existing required CI/wiring assertion adds those three cheap controls; no
  new job/upload/timeout/filter/continue-on-error.
- Owned pair-domain scratch experiment, parity/checkpoint/review documents.
  Frozen fixture/router, calculators/ledgers/API/auth and other dirty work
  preserved. No Obsidian screenshot/reference replacement.

## Evidence Matrix

| Receipt | Result | Scope |
|---|---|---|
| power-legend-band-focused-20261012.xml |38PASS| Existing source contracts, mutation controls and glyph/fit controls; focused |
| power-legend-band-paper-readback-20261012.xml |3PASS| Independently reads every emitted footer glyph/link from DXF; no native plot claim |
| power-legend-band-rotated-20261012.xml |2PASS| Two real synthetic generator/truth cases, not saved API/live source |
| power-legend-band-critical-20261012.xml |554PASS/1FAIL;555 total| Unfiltered annotation/truth;163.69s; no errors/skips; frozen36 stillFAIL |
| power-legend-band-actual-source-20261012 |Actual37 FAIL24| Immutable API source, now actual1:100 rather than1:150; no complete ZIP |
| power-legend-band-source-parity-20261012.json |Scoped PASS|658 physical/718 model/12 actual room values/source shapes unchanged, five mutations rejected |
| power-pair-domain-20261012.json |Pair returned / whole37 inconclusive| Existing router on failed pair retains all fixed ink; pair hints still do not complete the global set. Not independent acceptance |

Actual source SHA256:
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61.
Final failing source R-C-04-2 /63fe3c6d-0af6-5123-bfaf-20c358934fff,
blocked by e722d031-a7e9-59b5-bd35-b76b6eb7fa12. Neither static anchor nor
landing is blocked. Pending_plans18 means retry states, not18 missing devices.

### All25 Quality Requirements

| Row | Requirement | Code/parser evidence | Live/post-deploy | Status / owner |
|---|---|---|---|---|
|1|AC1024/mm|Physical model parity retained|Absent|PARTIAL / CAD|
|2|Canonical layers|No new model layer, only footer text|Absent|PARTIAL / CAD|
|3|Audit XDATA per floor|Source symbols/tags retained|Absent|PARTIAL / CAD|
|4|Manifest lineage|Current immutable source/producer binding; no ZIP|Absent|NEEDS_EVIDENCE / exports|
|5|Different buildings by run|Two rotated scenarios, not full variation rerun|Absent|NEEDS_EVIDENCE / model|
|6|Contiguous floor inventory|Actual complete output absent|Absent|NEEDS_EVIDENCE / CAD|
|7|Viewport/title scale|Actual1:100 denominator and readable physical footer|Absent|PARTIAL / native|
|8|Scale bar|No fresh native metrology|Absent|NEEDS_EVIDENCE / native|
|9|Dimension inventory|658 physical rows retained|Absent|PARTIAL / CAD|
|10|Source dimension tolerance|Exact endpoints retained; mutation rejected|Absent|PARTIAL / truth|
|11|Locked DIMSTYLE|No current all-layout native audit|Absent|NEEDS_EVIDENCE / native|
|12|Dimension arrows|No current all-layout native audit|Absent|NEEDS_EVIDENCE / native|
|13|Lineweights|No current all-sheet native audit|Absent|NEEDS_EVIDENCE / native|
|14|Ten title fields|No current complete source ZIP|Absent|NEEDS_EVIDENCE / CAD|
|15|source_status|No gaps/status suppression|Absent|PARTIAL / source|
|16|PDF/DXF scale parity|No current complete pair|Absent|NEEDS_EVIDENCE / documents|
|17|PDF/DXF dimension parity|No current complete pair|Absent|NEEDS_EVIDENCE / documents|
|18|PDF mojibake|No current product PDF|Absent|NEEDS_EVIDENCE / documents|
|19|No floor stacking|No complete actual package|Absent|NEEDS_EVIDENCE / CAD|
|20|Fail-closed verdict|Actual37/frozen routing failures retained|Absent|PARTIAL / gates|
|21|Section markers|Not freshly audited complete|Absent|NEEDS_EVIDENCE / CAD|
|22|Roof geometry|Not freshly audited complete|Absent|NEEDS_EVIDENCE / CAD|
|23|Setbacks|Not freshly verified|Absent|NEEDS_EVIDENCE / source|
|24|Layout DIMSCALE|No all-sheet native measurement|Absent|NEEDS_EVIDENCE / native|
|25|Live visual gate|Same source readers and cheap CI wiring only|Absent|NEEDS_EVIDENCE / live|

## Verification Log

Canonical Python3.11.9, PYTHONPATH src/backend;src, DB seeding disabled.
Focused38, independent footer3 and rotated2 pass. Actual source and pair/global
experiment terminal. Final unfiltered critical counts must be read from final
JUnit/checkpoint; no broad mapper rerun or cloud result inferred. Ruff/scoped
diff and workflow-wiring checks pass;15-minute existing CI job unchanged.

## Visual And Runtime Evidence

Source overview fit restores the actual physical body bay: information60mm,
bottom32mm/top20mm,310x158mm model viewport at1:100. Prior unnecessary information
reservation reduced the body to132mm and forced1:150. Declared title is not
used as scale proof: readback measures actual view_height/paper_height.

Static switch/outlet clearance failure at1:150 is removed without moving either
device. Full37 joint routing remains inconclusive. Valid two-path result is not
whole-house proof; seeded hints did not resolve the complete set and were not
promoted. The incomplete source DXF must not be delivered as a finished house.
Old complete35 Obsidian/native snapshot remains historical, not this renderer.

## Known Risks

- Global static-candidate ranking and one-sided replans can omit a pair-compatible
  alternative; successful pair still may conflict with other committed leaders.
  Further work must prove a complete independent path set, not increase retries
  or merely prefer a returned path.
- Footer/label reservation must be checked on native plotted bytes across all
  changed layouts; local font geometry is not engineer/Ref acceptance.
- Parity ignores relocated text/grid presentation;12 actual room strings are
  proved here, but this is not every byte or PDF/XLSX/BOQ/Canvas numeric parity.

## Unverified Items

Current complete editable CAD, per-sheet/category Ref80, native open/AUDIT/DWG/
reopen, exact plotted metrology, same-run PDF/XLSX/BOQ/Canvas, deployed UI/Files/
download, isolation/cleanup and human editing remain OPEN. No LOD350/phase PASS.
Original goal ACTIVE/NEEDS_EVIDENCE. No commit/push/deploy/cloud dispatch or
Actions/GCS uploads. Monthly billing NOT_QUERIED. Selected local receipts/bytes
and final producer hashes in checkpoint are not a global storage/billing cap.
