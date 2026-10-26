# Phase28I Power Rail Reflection And Joint Conflict Review

## Task Identity

2026-10-12; Artesia self-review; canonical SCAFFOLD_canvas_detail worktree,
branch codex/phase28-engineer-ready-cad; inherited dirty work preserved.
Original goal ACTIVE. Previous turn made progress on native dimension access.
This turn proves and repairs a reflected placement invariant and isolates the
remaining multi-owner routing problem. No complete-house acceptance claim.

## Authority References

AGENTS.md; mandatory pasted-text-1.txt; current phase28 SPEC/CONTEXT/28I-PLAN;
STATE/ROADMAP; SECOND_BRAIN_AGENT_OS; LIVE_ACCEPTANCE_TEST_PROTOCOL;
REVIEW_PACKET_CONTRACT; SCAFFOLD_CAD_QUALITY_GATE/skill and BIM Native DXF
composition contract. Retained CAD Design Review - Phase28I comments/ref gaps
remain open. Original25-row matrix and prior power-dimension packet retained.

## Acceptance Contract

| ID | Level | Requirement | Evidence / status |
|---|---|---|---|
| R1 | MUST | Equal-Y power sources preserve their depth order under left/right reflection | Red1 -> mirrored/distinct-Y controls PASS; anchors/names/inventory unchanged |
| R2 | MUST | Strict Y ordering, legacy sanitary policy, glyph spacing and deterministic reverse-input behavior remain | Focused10 PASS; existing26/36-source allocation fixtures unchanged |
| R3 | MUST | Actual source measurements/geometry/room values remain |658 physical rows/12 printed room strings/source symbol shapes equal; five corruptions rejected |
| R4 | MUST | Do not treat individually clear paths or clear pairs as a complete layout | Actual37 and SLD-scenario26 still FAIL24; complete ZIP absent |
| R5 | MUST | Required CI still collects all current critical controls, without extra uploads/jobs | Existing wiring check PASS only; no cloud execution |
| R6 | MUST | Original all-sheet/native/Ref80/scale/same-run/live closure | NEEDS_EVIDENCE, not met by this scoped change |

## Changed Files

- `sanitary_annotation_layout.py`: strict Y remains the primary vertical
  ordering key. Power's opt-in nearest-boundary policy reverses equal-Y depth
  order on the left only, so left/right reflection agrees. The same ordering
  is used for band travel scoring and emitted positions; legacy sanitary
  callers retain their previous X tie rule. No anchor/scale/font/capacity change.
- Existing annotation test module: two mirror/distinct-Y controls. Two older
  spacing checks previously overspecified ascending X on BOTH rails for equal
  Y. Red mirror evidence proves that expectation is asymmetric. They now
  independently order ties by distance from the respective boundary, retaining
  source inventory, minimum11mm pitch, glyph bounds, travel and reverse-input
  assertions. Neither calls the new placement key to decide its expectation.
- Owned scratch source freeze and pair inspector. Original fixture JSONs,
  native images and Obsidian comments are untouched.
- Trial cooperative-cut extension to orthogonal router was REMOVED after both
  source26 and frozen36 still failed. Final router SHA256 is again
  c8736290e4896467e3557d0cda441ccbdb9759c52134d78f563ddfbcbd2e0b45.
  No experimental route policy is promoted based on more candidate paths.

## Evidence Matrix

| Receipt | Outcome | Scope |
|---|---|---|
| power-rail-reflection-red-20261012.xml |1 FAIL | Equal-Y source-to-label order changes under reflection before fix |
| power-rail-reflection-placement-final-20261012.xml |10 PASS | Two new controls plus existing allocation/actual-font caller cases |
| power-rail-reflection-truth-regression-20261012.xml |511 PASS /1 FAIL | Full87 annotation +425 truth; retained frozen36 failure; no skips/errors |
| power-rail-reflection-sld-baseline-20261012.xml |1 FAIL | Existing SLD/package scenario still fails in E201 |
| power-rail-reflection-source-parity-20261012.json |Scoped PASS |658 physical records,12 actual printed room values, five negative controls |
| power-rail-reflection-actual-source-20261012 |Actual37 FAIL24 | No new complete ZIP; not a Ref score or native PASS |
| sld-nine-routing-failure-20261012 |Actual local mapper scenario26 FAIL24 | Historical scratch name is misleading:20 devices+6 rooms, not9 requests |
| sld-26-joint-conflicts-20261012.json |26 individually clear /18 pair conflicts;3 failed-owner pairs clear | Reuses stored geometry, no regeneration; not global feasibility proof |
| sld-26-path-readback-20261012.json |26 single paths+6 pair paths validated; two mutations rejected | Independent source/landing/bounds/orthogonality/rectangle/circle coordinate predicates; not global-layout PASS |
| power-coupled-cut-annotation-regression-20261012.xml |86 PASS /1 FAIL | Removed trial; cannot claim this as final-code coverage |
| sld-26-coupled-cut-20261012 |FAIL24 retained | Removed trial creates22 candidates but still does not complete layout |

Earlier focused output8PASS/2FAIL reflects the two obsolete equal-Y tie
expectations, not dropped inventory or relaxed clearance. Initial inspector
asserting9 requests was INVALID and corrected before producing its valid
receipt. Nine/eleven in the error describe pending retry PLANS, not labels.
Neither that naming correction nor a change of failed owner proves progress
in whole-house readiness.

### All25 Quality Requirements

| Row | Requirement | Current evidence | Live/post-deploy | Status |
|---|---|---|---|---|
|1|AC1024/mm|INSUNITS4 retained; no fresh complete audit|Absent|PARTIAL|
|2|Canonical layers|Not freshly audited complete|Absent|NEEDS_EVIDENCE|
|3|Audit XDATA per floor|Source tags/geometry retained|Absent|PARTIAL|
|4|Manifest lineage|Frozen source hash; no complete current ZIP|Absent|NEEDS_EVIDENCE|
|5|Building differs from run|Not freshly verified|Absent|NEEDS_EVIDENCE|
|6|Contiguous floor inventory|No complete current ZIP|Absent|NEEDS_EVIDENCE|
|7|Viewport/title scale|No scale change; not full native35|Absent|PARTIAL|
|8|Scale bar|No new physical metrology|Absent|NEEDS_EVIDENCE|
|9|Dimension inventory|658 physical rows equal; no all-sheet audit|Absent|PARTIAL|
|10|Dimension source tolerance|Endpoints and numeric text retained|Absent|PARTIAL|
|11|Locked DIMSTYLE|Unchanged; not freshly certified all sheets|Absent|PARTIAL|
|12|Dimension arrows|Not freshly verified|Absent|NEEDS_EVIDENCE|
|13|Layer lineweights|Not freshly verified|Absent|NEEDS_EVIDENCE|
|14|Ten title fields|Not freshly verified|Absent|NEEDS_EVIDENCE|
|15|source_status|Gaps retained; full inventory open|Absent|PARTIAL|
|16|PDF/DXF scale parity|No current same-run complete pair|Absent|NEEDS_EVIDENCE|
|17|PDF/DXF dimension parity|No current same-run complete pair|Absent|NEEDS_EVIDENCE|
|18|PDF mojibake|No current product PDF|Absent|NEEDS_EVIDENCE|
|19|No floor stacking|No current complete package|Absent|NEEDS_EVIDENCE|
|20|Fail-closed verdict|Actual failures retained; CI wiring intact|Absent|PARTIAL|
|21|Section markers|Not freshly verified complete|Absent|NEEDS_EVIDENCE|
|22|Roof geometry|Not freshly verified complete|Absent|NEEDS_EVIDENCE|
|23|Setback compliance|Not freshly verified complete|Absent|NEEDS_EVIDENCE|
|24|Layout DIMSCALE|Unchanged; no new all-layout native proof|Absent|PARTIAL|
|25|Live visual gate|Not executed|Absent|NEEDS_EVIDENCE|

## Verification Log

Existing Python3.11.9 in canonical cwd; PYTHONPATH src/backend;src; DB seed off.
Focused final10 exit0 in2.70s. Final-code annotation/truth512 cases exit1:
511PASS/1 frozen36FAIL,148.31s, no skips/errors. Existing SLD baseline exits1
in60.70s. Actual37 and frozen SLD26 replay both exit1 with bounded routing
errors; source hashes and all nine producer hashes match final code after
removing the trial. Pair inspector exits0 in4.82s, no new export generation.
Scoped Ruff/diff-check PASS. Existing required CI job includes the entire
annotation/truth modules and power dimension control, unchanged15-minute
timeout/no additional upload; wiring only, no cloud run.

## Visual And Runtime Evidence

Actual source37 retains source SHA256
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61.
Model718, requests37 and658 physical records remain; printed room strings12
and source symbol shapes match. Only equal-Y label presentation positions
change. Native/current35 images were not generated or replaced.

The smaller diagnostic reuses the EXISTING SLD mapper spec:1 floor,3 bedrooms,
2 bathrooms,3 phases,solar none,wet_core_left. It is NOT a deployed Chat output
or an alternative to the mandatory real house. Source SHA256
e509ddf5ee984618367c644e772e678478dad0422ca44266f42cd34aa1202289.
All26 individual paths satisfy their original fixed ink;18 pairs conflict
when using those paths simultaneously. Three conflicting pairs involving the
failed C-03 source can each be planned clear together, independently checked
at1mm clearance. Separate coordinate readback validates all26 single paths
and the six paths in three pairs without importing the routing algorithm;
wrong source-point and circle-clearance mutations fail. This disproves a
missing individual route explanation, but
does NOT prove a globally compatible26-path layout exists within current bands.

## Known Risks

- Actual37, local mapper26 and unchanged frozen36 routing failures remain.
- Reflection ordering alone does not resolve path domains/global topology.
- Trial cooperative cuts can consume all24 attempts before the greedy phase;
  rejected trial is not retained just because its candidate count increases.
- Next investigate global compatible path selection/landing/side composition
  with retained26 geometry; do not merely increase retry/grid limits or shrink
  font/clearance, drop a source, or rewrite the frozen36 fixture.
- Whole mapper matrix not rerun; older counts cannot be projected to current.

## Unverified Items

All current mandatory sheets/Ref categories>=80, physical native scale,
editable AutoCAD takeover, same-run PDF/XLSX/BOQ/Canvas, deployed Files/download/
hash/isolation/cleanup and engineer approval remain OPEN. No LOD350 claim.
No external reviewer, commit, merge, Actions/GCS upload, dispatch, deploy or
billing change. Original goal ACTIVE/NEEDS_EVIDENCE. Cost ledger includes trials
and source copies; do not call local evidence bytes a measured monthly bill.
