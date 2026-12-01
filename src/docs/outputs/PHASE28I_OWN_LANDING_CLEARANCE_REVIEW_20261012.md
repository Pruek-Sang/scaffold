# Phase28I Own Landing Clearance Review

## Task Identity

2026-10-12; Artesia self-review in canonical SCAFFOLD_canvas_detail worktree,
branch codex/phase28-engineer-ready-cad. Original goal ACTIVE. Previous turn
made progress on reflected label placement and retained-path diagnostics.
This turn repairs a concrete readability defect in both routing and independent
DXF readback. Current complete-house routing is still FAIL, not closed.

## Authority References

AGENTS.md; mandatory pasted-text-1.txt; phase28 SPEC/CONTEXT/28I-PLAN;
STATE/ROADMAP; SECOND_BRAIN_AGENT_OS; LIVE_ACCEPTANCE_TEST_PROTOCOL;
REVIEW_PACKET_CONTRACT; SCAFFOLD_CAD_QUALITY_GATE/skill; BIM Native DXF
composition contract; prior reflection/power-dimension packets. Current
ci-required and ci-cd native/final consumer wiring inspected, not executed.

## Acceptance Contract

| ID | Level | Requirement | Evidence / status |
|---|---|---|---|
| R1 | MUST | Reject0.05mm near-backtracking over the owner's own4mm landing | Router red4 -> green;0/90 rotation and preferred/nonpreferred paths |
| R2 | MUST | Preserve actual source, individual landing, scale, other ink and ceilings | Focused controls and actual658/12 geometry/value parity;24 attempts/100000 states unchanged |
| R3 | MUST | Independent DXF reader detects the same defect using actual viewport units | Reader red4FAIL/4PASS -> final13PASS;1:50/1:150 and0/90; declared1:100 cannot override geometry |
| R4 | MUST | Existing clear/self-cross/backtrack/shared-trunk/endpoint and RCP controls remain | Final433 truth cases PASS; earlier router/old-reader516 cases515PASS/1 frozen36FAIL |
| R5 | MUST | Promote into the existing required/native/live evidence path | Modules already selected in required CI; post-deploy native builder uses independent reader; wiring only |
| R6 | MUST | Original all-sheet/Ref80/physical native/same-run/live closure | NEEDS_EVIDENCE; actual37 and local mapper26 still FAIL24 |

## Changed Files

- `orthogonal_annotation_route.py`: reserve perpendicular ink clearance along
  the interior of an actual committed source/landing leg, leaving its active
  junction open. Grid includes those real strip edges. Preferred paths are
  checked too, so an existing0.05mm loop cannot bypass A*. No clearance/font/
  scale/source change or raised search limit. Uses nextafter only to exclude
  the exact legal junction, not to shrink the1mm perpendicular clearance.
- `cad_rendered_drafting_gate.py`: independently project earlier segments into
  their final landing axes, detecting near-backtracking at actual model-per-
  paper scale from the viewport. Existing exact crossing/overlap predicates
  remain; no duplicate count for those already failing shapes. Errors identify
  source and actual paper gap, e.g. SOURCE-SELF self near landing0.050mm.
- Existing annotation/truth modules: four routing and eight reader controls.
  No extra test module/job or blanket variation generation. Earlier assertions,
  immutable frozen36/RCP25 input fixtures and minimum text sizes retained.
- Owned retained-path audit and review/checkpoint/header updates only.

## Evidence Matrix

| Receipt | Outcome | Scope |
|---|---|---|
| power-own-landing-clearance-red-20261012.xml |4 FAIL | Actual geometric0.05mm loop reproduced before fix |
| power-own-landing-clearance-fixed-20261012.xml |7 PASS | Four new routing cases+three existing landing controls |
| power-own-landing-clearance-regression-20261012.xml |515PASS/1FAIL | Full91 annotation+425 truth before independent reader edit; frozen36 remains FAIL |
| power-own-landing-reader-red-20261012.xml |4FAIL/4PASS | Old reader accepts bad near-loop while correctly accepting1.05mm |
| power-own-landing-reader-fixed-valid-20261012.xml |13 PASS | New8 plus existing crossing/trunk/endpoint controls |
| power-own-landing-reader-truth-final-20261012.xml |433 PASS | Full final-code truth module; no skips/errors |
| power-own-landing-final-focused-20261012.xml |24 PASS | Final router/reader/actual-font caller controls; overlaps above suites |
| own-landing-retained-paths-20261012.json |FAIL:2 of32 recorded paths | Old C-03 single path and one pair path have0.05mm own-landing gap |
| power-own-landing-source-parity-20261012.json |Scoped PASS | Actual658 physical rows/source shapes/12 room values unchanged; five corruptions rejected |
| power-own-landing-actual-source-20261012 |Actual37 FAIL24 | No complete ZIP; no current native images |
| sld-26-own-landing-clearance-20261012 |Local mapper26 FAIL24 | Original source retained; no complete ZIP |

The initial reader integration accidentally passed a one-element tuple for
the viewport scale and failed13 cases; corrected before final verification.
That failed integration receipt is retained but is not acceptance evidence.
Do not sum overlapping suites or infer a new full524-case run from them.

### All25 Quality Requirements

| Row | Requirement | Current evidence | Live/post-deploy | Status |
|---|---|---|---|---|
|1|AC1024/mm|INSUNITS4 retained; not complete fresh package audit|Absent|PARTIAL|
|2|Canonical layers|Not freshly certified complete|Absent|NEEDS_EVIDENCE|
|3|Audit XDATA per floor|Source symbols/endpoints/tags retained|Absent|PARTIAL|
|4|Manifest lineage|Source hash bound; complete ZIP absent|Absent|NEEDS_EVIDENCE|
|5|Building differs by run|Not freshly checked|Absent|NEEDS_EVIDENCE|
|6|Contiguous floor inventory|Complete output absent|Absent|NEEDS_EVIDENCE|
|7|Viewport/title scale|Reader uses actual projection despite false declaration; not all35|Absent|PARTIAL|
|8|Scale bar|No new physical native metrology|Absent|NEEDS_EVIDENCE|
|9|Dimension inventory|Physical record inventory658 unchanged|Absent|PARTIAL|
|10|Dimension source tolerance|Measurement endpoints/values unchanged|Absent|PARTIAL|
|11|Locked DIMSTYLE|Unchanged; not all styles freshly certified|Absent|PARTIAL|
|12|Dimension arrows|Not freshly checked|Absent|NEEDS_EVIDENCE|
|13|Lineweights|Not freshly checked|Absent|NEEDS_EVIDENCE|
|14|Ten title fields|Not freshly checked|Absent|NEEDS_EVIDENCE|
|15|source_status|Gaps retained; full inventory open|Absent|PARTIAL|
|16|PDF/DXF scale parity|No current complete pair|Absent|NEEDS_EVIDENCE|
|17|PDF/DXF dimension parity|No current complete pair|Absent|NEEDS_EVIDENCE|
|18|PDF mojibake|No current product PDF|Absent|NEEDS_EVIDENCE|
|19|No floor stacking|No current complete package|Absent|NEEDS_EVIDENCE|
|20|Fail-closed verdict|Near-loop now rejected by byte reader; actual routing FAIL retained|Absent|PARTIAL|
|21|Section markers|Not freshly checked complete|Absent|NEEDS_EVIDENCE|
|22|Roof geometry|Not freshly checked complete|Absent|NEEDS_EVIDENCE|
|23|Setback compliance|Not freshly checked complete|Absent|NEEDS_EVIDENCE|
|24|Layout DIMSCALE|Actual projection used for clearance; not all native sheets|Absent|PARTIAL|
|25|Live visual gate|Native/final wiring inspected only|Absent|NEEDS_EVIDENCE|

## Verification Log

Existing Python3.11.9, canonical cwd, PYTHONPATH src/backend;src, DB seed off.
Router-focused7 exit0 in1.84s. Earlier516-suite exit1 in184.67s with515PASS/
retained frozen36FAIL. Final reader13 exit0 in3.22s; full final truth433 exit0
in26.49s; final focused24 exit0 in3.72s. Both actual37/local26 replay commands
exit1 with real bounded routing errors. Retained path audit exit1 records
two observed0.05mm violations. Geometry parity exit0. Ruff/diff-check PASS.
No current full mapper run, cloud run or native execution claimed.

## Visual And Runtime Evidence

Retained C-03 path folds back alongside its own final landing at0.05mm paper
gap. It passed old fixed-ink/pair tests because those did not check clearance
against the owner's own tail. The new independent reader invalidates that
limited readability inference; old receipts are not rewritten.

Actual37 replay retains source hash
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61;
718 model entities,37 requests,658 physical records and12 room strings match
the prior replay. Source symbol shapes and five independent mutation controls
match. Those signatures allow presentation movement; not every entity byte is
claimed equal and this is not full PDF/XLSX/BOQ/Canvas parity.

Replays finished BEFORE the independent reader-only change. The final checkpoint
binds replay generator/router hashes separately from the final reader hash;
do not call those complete-package/final-reader execution proofs.

Live file-open uses verify_cad_package_truth for truth. Readability is separately
handled by ci-cd's Evaluate every native-rendered CAD sheet step invoking
build_cad_rendered_drafting_evidence.py, which imports this updated independent
reader, returns nonzero on FAIL, and emits hash/lineage-bound reports consumed
by the final anti-forgery gate. Source inspection is wiring evidence only.
No new screenshots/Obsidian replacements or reference-image substitution.

## Known Risks

- Global selection of noncrossing routes remains unresolved in37/26/frozen36.
- Preferred and generated paths now share own-tail clearance; this removes
  unsafe candidates rather than proving a global solution exists.
- RCP25 existing routes pass the earlier full router regression; no new native
  RCP set was opened/plotted in this turn.
- Independent reader covers near-return to the final landing, not a general
  minimum separation audit of every pair of self-segments anywhere on a route.
- Eight synthetic DXF write/readback controls are not deployed UI/native proof.

## Unverified Items

Complete current ZIP, every Ref sheet/category>=80, actual native physical scale,
engineer-editable takeover, same-run PDF/XLSX/BOQ/Canvas, deployed UI/Files/
download/isolation/cleanup and engineer approval remain OPEN. No LOD350 claim.
No paid reviewer/subagent, commit, merge, Actions/GCS upload, dispatch or deploy.
Monthly billing NOT_QUERIED. Original goal ACTIVE/NEEDS_EVIDENCE.
