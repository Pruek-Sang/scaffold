# Phase28I Power Landing Hint Contract Review

## Task Identity

2026-10-13, Artesia self-review in D:/Linux_Work/SCAFFOLD_canvas_detail,
codex/phase28-engineer-ready-cad. Original goal ACTIVE. Narrow production repair
to power-side candidate construction; full CAD/Ref80/native/live/truth scope
unchanged. No external reviewer, subagent, DB start, upload, dispatch or deploy.

## Authority References

AGENTS.md; mandatory pasted-text-1.txt; phase28 SPEC/CONTEXT/28I-PLAN;
ROADMAP/STATE; agent OS/operating contracts; LIVE_ACCEPTANCE_TEST_PROTOCOL;
REVIEW_PACKET_CONTRACT; CAD quality skill and25-row quality gate; BIM Native
DXF composition/source hierarchy. The user's own-outline overview approval is
retained; no approval to relax scale/font/clearance/budgets is inferred.
Previous routing-work-meter report/checkpoint and exact e012... source read.

## Acceptance Contract

| ID | Level | Requirement | Status |
|---|---|---|---|
|R1|MUST|Power side hints include the same exact4mm landing declared to the router|Red4FAIL -> green4PASS in existing test|
|R2|MUST|Do not alter sources, scale, fonts, clearances, counts or budgets|Actual35 before/after request comparison unchanged except hints|
|R3|MUST|Preserve existing regressions and independent delivered-DXF metrology|Broad849=848PASS/1FAIL before final zero fix; final critical675=674PASS/1FAIL|
|R4|MUST|Required CI executes the strengthened control without extra evidence uploads|Existing document-semantic-gate collects node exactly once; wiring only|
|R5|MUST|Complete real-source package and mandatory native/live/Ref/truth gates|FAIL E201 / NEEDS_EVIDENCE; no complete current ZIP|

## Changed Files

- discipline_dxf_package.py: power left/right hint corridor is clamped to the
  plan side of the actual landing start, so it cannot retrace the reserved
  four-mm landing. Include that exact start explicitly in each hint. Lighting
  RCP retains its previous hint construction; top/bottom recipe unchanged.
  Adjacent duplicate hint vertices are removed without deleting the explicit
  four-mm landing or changing source/text geometry.
- Existing four-side mapper test: capture the actual router requests, require
  nonempty side hints and exact declared landing endpoints, then run the real
  router and all existing delivered-DXF identity/geometry/font/scale/collision
  assertions. No weakened assertion, mock geometry, new fixture or skipped case.
- Existing actual-round-device test: a zero-length delivered segment is a hard
  assertion failure before vector division, not a RuntimeWarning/NaN that may
  accidentally pass clearance. Existing truth test adds serialized zero-segment
  mutations at both0/90-degree twists; new reader rejects them independently.
- cad_rendered_drafting_gate.py: the delivered power-polyline reader now rejects
  adjacent duplicate vertices with source-specific zero-length error. It still
  collects inward-outline errors; do not mask an older hard-fail condition.
- ci-required.yml: add this existing parametrized node to the current required
  document-semantic job, plus the existing actual-round-device control. No new
  job, upload, timeout or storage producer. Complete truth module already
  collects the two new zero-segment mutations.
- Scratch weighted-priority and barrier-lower-bound trials are NOT promoted.
  Both preserve the100000/24 ceilings and both FAIL actual retained36.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
|R1|MUST|power-preferred-landing-red/green XML|4FAIL before,4PASS after; scales50/75 and twists0/90|PASS local control|Not complete current house/native|
|R2|MUST|Old/new35 request JSON and original source|Only preferred_routes differ in11 requests; original source SHA unchanged|PASS nonmutation|No new printed all-document parity|
|R3|MUST|Broad849 XML and final critical675 XML|848PASS/1FAIL before final zero fix;674PASS/1FAIL final,0error/skip/warnings|FAIL overall|Retained full36 failure not waived; no final full-mapper rerun|
|R4|MUST|Required workflow parsed; collection uniqueness checked|Same job/node, no extra upload|PASS wiring only|Cloud execution not run|
|R5|MUST|preferred-landing-real-source-v2 failure JSON/DXF|FAIL E201;35 requests,31 path exhaustions/12 sources,24 plans|FAIL|No ZIP/native/live proof|

### All25 CAD Requirements

| Row | Requirement | Relevant local evidence | Live/Post-deploy | Status |
|---|---|---|---|---|
|1|AC1024/mm|Existing actual DXF readback retained|Absent|NEEDS_EVIDENCE|
|2|Layers|No layer change|Absent|NEEDS_EVIDENCE|
|3|Floor XDATA|Source IDs/coordinates retained|Absent|NEEDS_EVIDENCE|
|4|Manifest lineage|Exact source/code receipts; no current ZIP|Absent|NEEDS_EVIDENCE|
|5|Different buildings|Broad local module regression executed before final zero fix|Absent|NEEDS_EVIDENCE|
|6|Floor inventory|Complete current package missing|Absent|NEEDS_EVIDENCE|
|7|Viewport/title scale|Actual view bounds and declared scale unchanged|Absent|NEEDS_EVIDENCE|
|8|Scale bar|No new native measurement|Absent|NEEDS_EVIDENCE|
|9|Dimension inventory|Source and test assertions unchanged|Absent|NEEDS_EVIDENCE|
|10|Source tolerance|Same35 anchors/landings/obstacles|Absent|NEEDS_EVIDENCE|
|11|DIMSTYLE|No style edits|Absent|NEEDS_EVIDENCE|
|12|Dimension arrows|No new native check|Absent|NEEDS_EVIDENCE|
|13|Lineweights|No weight changes|Absent|NEEDS_EVIDENCE|
|14|Title fields|No title edits|Absent|NEEDS_EVIDENCE|
|15|source_status|Preliminary/gap flags retained|Absent|NEEDS_EVIDENCE|
|16|PDF/DXF scale|No current complete same-run pair|Absent|NEEDS_EVIDENCE|
|17|PDF/DXF values|No new all-document truth claim|Absent|NEEDS_EVIDENCE|
|18|PDF text|No business PDF rewrite|Absent|NEEDS_EVIDENCE|
|19|No stacking|Current full joint routing still fails|Absent|FAIL|
|20|Fail-closed|Incomplete routing rejected, not delivered|Absent|FAIL full acceptance|
|21|Section markers|Not newly native-reviewed|Absent|NEEDS_EVIDENCE|
|22|Roof geometry|Not newly native-reviewed|Absent|NEEDS_EVIDENCE|
|23|Setbacks|No fresh site/native proof|Absent|NEEDS_EVIDENCE|
|24|Layout DIMSCALE|Unchanged scale assertions|Absent|NEEDS_EVIDENCE|
|25|Live visual gate|Required CI collects strengthened test; not executed|Absent|NEEDS_EVIDENCE|

## Verification Log

Owned Python3.11.9, PYTHONPATH=src/backend;src, DB seeding disabled.
The red failure is the actual incorrect preferred-route tail, not missing
test setup. Green4PASS in5.41s. Scoped Ruff PASS; workflow YAML parses and
collects both strengthened nodes once. Broad entire annotation/truth/mapper/
placement modules:849 cases,848PASS/1 retained36FAIL,1285.76s. Four warnings
exposed duplicate vertices; that run is BEFORE final cleanup/oracle changes.
The strengthened zero-segment red run has8FAIL/4PASS, then12PASS with
RuntimeWarning treated as error. Independent serialized zero mutations first
FAIL2 (reader accepted them); final combined controls46PASS,7.43s, no warnings.
An intermediate oracle run44PASS/2FAIL exposed masking of existing inward
diagnostics by early continue. Final guard retains both independent errors;
the unchanged inward assertions PASS. All intermediate receipts preserved.
Final entire103 annotation/492 truth/30 placement modules plus all16 required
mapper nodes:675=674PASS/1 retained36FAIL,209.71s,0error/skip/warnings; no
deselection/xfail. Final full mapper matrix was NOT rerun after zero cleanup.

## Visual And Runtime Evidence

Real original API source:
scratch/dedicated-source-api-v4-20261013/test_phase28i_two_floor_brief_0/source-input.json,
SHA256 e0124f79bc703393feed9c786aa7c777e63196dfa464fcc43de96865626176c9.
Fresh generator replay kept those bytes unchanged and returned FAIL E201.
Comparison to prior capture proves35 source IDs/anchors/landings/obstacles/
circles/alternatives and viewport bounds identical.11 preferred-route lists
changed, from zero usable declarations to149 hints in total. Hints are NOT a
certificate that all joint routes exist or are readable.
Final-v2 replay rechecks exact same35 geometry/source and all149 hints have
no adjacent duplicate vertices. No original source is repaired in place.

Native/live wiring was read, not executed: ci-cd.yml invokes
scratch/build_cad_rendered_drafting_evidence.py on four deployed packages and
hash-bound native evidence; its build_rendered_cad_drafting_report reaches
_model_metrics -> _power_device_annotation_errors, including the new guard.
That wiring is not deployed or native acceptance proof.

Weighted priority1.1 trial:1FAIL,98.425s,54 path exhaustions/19 sources.
Single-barrier lower-bound trial:1FAIL,192.378s,27/13. Neither promoted.
The generator repair does not solve global routing: actual E201 now reports
31 exhaustions/12 sources versus16/7 previously. This adverse search result
must not be described as improved full-sheet readability or a completed fix.
Current route code keeps only the shortest preferred hint in each variant;
an observed mini-case confirms two clear declared hints become one initial
candidate. Retaining verified alternatives is next; it is not yet implemented.
No current complete package/native screenshot replaces the historical35 images.

## Known Risks

Correct hints alone are insufficient. Their greedy preferred-path choice may
make full routing search worse, as the retained actual replay demonstrates.
Do not deploy this as a whole-sheet repair or silently waive frozen36. Keep
source/physical host/height/route gaps, same-run document accuracy, naming and
minimum-wire questions open. No construction safety or LOD350 assertion.

## Unverified Items

Final full mapper matrix after zero cleanup, complete real-source package,
native AUDIT/save/reopen/editing and exact printed metrology, changed-sheet
Ref80 categories, same-run all-document truth, deployed Files/Download/
account isolation/cleanup and human review. No upload/dispatch/deploy; billing
NOT_QUERIED. Goal ACTIVE; overall LOCAL_PARTIAL / REGRESSION_OPEN.
Exact-content/evidence ledger: scratch/power-landing-hint-checkpoint-20261013.json.
