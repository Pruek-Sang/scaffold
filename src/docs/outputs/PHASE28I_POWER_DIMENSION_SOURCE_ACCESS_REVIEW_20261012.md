# Phase28I Power Dimension Source Access Review

## Task Identity

2026-10-12; Artesia self-review. Canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`.
Original goal remains ACTIVE. This turn diagnoses and repairs native dimension
ink blocking a fixed electrical source, not the whole joint routing problem.
Inherited dirty work is preserved; no external reviewer or subagent invoked.

## Authority References

AGENTS.md; mandatory pasted-text-1.txt; phase28 SPEC/CONTEXT/28I-PLAN;
ROADMAP/STATE; SECOND_BRAIN_AGENT_OS; LIVE_ACCEPTANCE_TEST_PROTOCOL;
REVIEW_PACKET_CONTRACT; SCAFFOLD_CAD_QUALITY_GATE and its skill;
BIM Native DXF composition contract. Previous missing-layout and power-rail
review packets remain historical, not fresh whole-house acceptance.

## Acceptance Contract

| ID | Level | Requirement | Current evidence |
|---|---|---|---|
| R1 | MUST | Diagnose actual all-four-rail failure before altering routing policy | Existing oversized mapper scenario reproduced; room-5-width native3400 glyph blocks source91edd622 within1mm paper clearance |
| R2 | MUST | Move presentation dimension ink, never device/source measurement endpoints or values | Four native-font cases at1:50/1:150, horizontal/vertical; DXF write/readback; blocked-band mutation rejected |
| R3 | MUST | Keep unrelated floor dimension/grid behavior | Existing adjacent-room and occupied-grid controls retained |
| R4 | MUST | Retain all real source/room/symbol data during actual replay |658 physical rows,12 printed room values, source symbol shapes and37 requests equal; five negative controls rejected |
| R5 | MUST | Promote cheap critical control to existing required CI without extra storage/jobs | Four cases in existing required document job; wiring check only, no cloud execution |
| R6 | MUST | Complete current generation, joint routing, native scale, Ref80 and live gates | FAIL/NEEDS_EVIDENCE; current whole-house replay and oversized package still fail joint routing |

## Changed Files

- `discipline_dxf_package.py`: optional model-space device clearance in room
  dimension placement. Only power owner passes its existing clearance, including
  actual selected scale on the second reflow. Compare real native dimension
  glyph bounds against tagged electrical symbol geometry before preferring
  another band. Floor-plan caller keeps the old default. No search ceiling,
  font height, scale denominator, model coordinates or engineering values change.
- Existing mapper test: four real Arial/DIMSTYLE controls, actual DXF readback,
  immutable source endpoints/symbols/tags/measurement and blocked-band mutation.
- Existing ci-required document-semantic job: add only that node id; existing
  modules and failing joint-routing control remain. No timeout/upload/job added.
- `assert_ci_cad_critical_scope.py`: require exactly one selection of new control.
- Owned scratch diagnostic and checkpoint; existing plan/state headers only.

## Evidence Matrix

| Receipt | Result | Scope |
|---|---|---|
| static-rail-endpoint-diagnostic-v2-20261012.json | Actual root cause reproduced | Anchor blocked by3400 DIMENSION; four nominal endpoints clear; sampled alternate routes absent because start is blocked |
| power-dimension-source-clearance-native-valid-red-20261012.xml |4 FAIL before fix | Real font/styles, geometric predicate fails; no missing-API exception counted |
| power-dimension-source-clearance-readback-final-20261012.xml |7 PASS | Four added cases plus three existing dimension controls; no skips |
| power-dimension-oversized-source-20261012.xml |1 FAIL retained | Original all-static-rails error gone; now E201 joint routing fails with22 pending plans |
| power-dimension-routing-truth-regression-20261012.xml |509 PASS /5 FAIL |425 truth,85 annotation,4 SLD-package variants; five routing failures retained; no skips/errors |
| power-dimension-architecture-regression-20261012.xml |169 PASS |Full existing architecture module; no skips/errors |
| power-dimension-source-parity-20261012.json |Scoped PASS | Actual failed replay658/12 source values and five mutations; not full document parity |
| power-dimension-source-access-20261012/routing-failure.json |FAIL24 retained | Actual37 requests, no blocked final anchor or landing; complete ZIP absent |

The initial diagnostic v1 used a segment predicate on a zero-length point and
misreported rectangular point clearance; it is INVALID and superseded by v2's
direct rectangle/circle point predicate. Earlier fixture preparation with a
nonexistent DimStyle method and transient overrides is not acceptance evidence.
No historical receipt is rewritten or summed into unique passing coverage.

### CAD Quality Matrix: All25 Requirements

| Row | Requirement | This turn evidence | Live/post-deploy | Status |
|---|---|---|---|---|
|1|AC1024/mm|INSUNITS4 retained in failed source replay|Absent|PARTIAL|
|2|Canonical layers|No fresh complete-package audit|Absent|NEEDS_EVIDENCE|
|3|Audit XDATA per floor|Source/symbol/measurement references unchanged|Absent|PARTIAL|
|4|Manifest lineage|Frozen source hash; no complete current ZIP|Absent|NEEDS_EVIDENCE|
|5|Building differs from run|Not freshly verified|Absent|NEEDS_EVIDENCE|
|6|Contiguous floor inventory|No complete current ZIP|Absent|NEEDS_EVIDENCE|
|7|Viewport equals title scale|Focused1:50/1:150 model clearance; not all35|Absent|PARTIAL|
|8|Scale bar matches|No new native physical metrology|Absent|NEEDS_EVIDENCE|
|9|Minimum dimension inventory|Physical row inventory unchanged; no all-sheet audit|Absent|PARTIAL|
|10|Dimension source tolerance|Native readback endpoints/values unchanged; actual658 rows match|Absent|PARTIAL|
|11|Locked DIMSTYLE|Focused real2.5mm plotted text preserved; not all styles|Absent|PARTIAL|
|12|Dimension arrows|Not freshly verified|Absent|NEEDS_EVIDENCE|
|13|Layer lineweights|Not freshly verified|Absent|NEEDS_EVIDENCE|
|14|Ten title fields|Not freshly verified|Absent|NEEDS_EVIDENCE|
|15|source_status enum|Gaps retained; no full inventory audit|Absent|PARTIAL|
|16|PDF/DXF scale parity|No current same-run complete pair|Absent|NEEDS_EVIDENCE|
|17|PDF/DXF dimension parity|No current same-run complete pair|Absent|NEEDS_EVIDENCE|
|18|PDF mojibake|No current product PDF|Absent|NEEDS_EVIDENCE|
|19|Combined-floor no stacking|No current complete output|Absent|NEEDS_EVIDENCE|
|20|Verdict fail-closed|Actual routing FAIL retained; required CI control wired|Absent|PARTIAL|
|21|Emitted section markers|No current complete output|Absent|NEEDS_EVIDENCE|
|22|Emitted roof geometry|No current complete output|Absent|NEEDS_EVIDENCE|
|23|Emitted setback compliance|No current complete output|Absent|NEEDS_EVIDENCE|
|24|Layout DIMSCALE|Focused actualfont/readback; no all-layout native audit|Absent|PARTIAL|
|25|Live visual gate|Not executed|Absent|NEEDS_EVIDENCE|

## Verification Log

Canonical cwd; existing Python3.11.9; PYTHONPATH src/backend;src; DB seed off.
Seven final focused cases exit0 in4.13s. Oversized original mapper case exit1
in71.14s. Regression complete JUnit514 cases/5 failures/0 errors/skips in466.561s;
its original handle94034 is missing and no matching process remains. Actual
replay handle75803 likewise missing, with completed error receipt and source/
producer hashes matching current files; do not restart just because output
handle expired. This records terminal artifacts, not an observed shell exit
code for those two missing handles. Source parity command exits0.
Scoped Ruff and git diff --check PASS. Required CI wiring PASS only, not a
cloud/local equivalence or deployed test result. Architecture module exits0
with169PASS in245.25s. Full mapper is not rerun.

## Visual And Runtime Evidence

Actual oversized source is a Receptacle outlet /C-06 at model
(6066.666667,12133.333333)mm; paper(217.081661,216.877448)mm. Blocking native
room-5-width3400 glyph paper box(214.125876,212.900806,223.148557,216.159645)mm.
Anchor lies within the1mm clearance. Final per-label landings and all joint
leaders still have to clear every other glyph/device/leader.

Actual immutable-source replay SHA256
`f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61`.
Model718 entities and37 requests remain;658 physical records,12 room strings
and source-symbol blocks match prior replay. Dimension display line/text
placement is intentionally excluded from physical signatures; all source
endpoints and numeric text remain included. Not all CAD entity bytes match.
Current actual routing fails at source60b7ebff after24 attempts/pending20;
this differs from the previous owner but is NOT whole-house success.

No new all35/native plots or replacement Obsidian images. Retained9Oct image
set is not relabeled current. No current complete package is delivered.

## Known Risks

- Static access improvement does not solve joint text/side/landing topology.
- Single nominal endpoint per rail remains a separate limitation; this actual
  case was a blocked source, not evidence that multi-goal routing is the fix.
- Existing SLD variants still fail during E201 package rendering, not on their
  SLD assertions. They are not deselected or called inherited without proof.
- Device symbol bounding boxes are conservative; no clearance is relaxed.
- Full mapper matrix not rerun. Do not extrapolate selected counts to it.
- Frozen-house arithmetic123 and old native scale proofs remain historical.

## Unverified Items

Whole current ZIP, all35 Ref/native/human review, physical plotted scale,
same-run PDF/XLSX/BOQ/Canvas, deployed Generate/Files/Download/auth/isolation/
cleanup and engineer acceptance remain OPEN. LOD350 not claimed. No paid
reviewer, Actions/GCS upload, dispatch, deployment, commit or merge. Monthly
billing NOT_QUERIED. Original goal ACTIVE/NEEDS_EVIDENCE, not COMPLETE.
