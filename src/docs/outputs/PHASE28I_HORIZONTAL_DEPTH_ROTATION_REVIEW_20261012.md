# Phase28I Horizontal Depth Rotation Review

## Task Identity

2026-10-12; Artesia self-review; canonical SCAFFOLD_canvas_detail worktree,
branch codex/phase28-engineer-ready-cad. Inherited dirty work preserved.
Original goal ACTIVE. Previous status-only user response did not close any
implementation requirement. This continuation repairs a demonstrated cardinal
rotation defect and rejects a proposed corridor-hint explanation for source26.
Actual complete-house E201 routing remains FAIL.

## Authority References

AGENTS.md; phase28 SPEC/CONTEXT/28I-PLAN; STATE/ROADMAP;
SECOND_BRAIN_AGENT_OS; mandatory pasted-text-1.txt; CAD quality skill/contract;
BIM Native DXF composition; LIVE_ACCEPTANCE_TEST_PROTOCOL;
REVIEW_PACKET_CONTRACT. Latest Obsidian complete35 snapshot remains the
2026-10-09 generation, not current renderer/native/live proof.

## Acceptance Contract

| ID | Level | Requirement | Outcome |
|---|---|---|---|
| R1 | MUST | Equal-axis power label depth ordering survives 0/90-degree paper rotation | Red1FAIL/3PASS; final four controls PASS |
| R2 | MUST | Strict X ordering, readable spacing, identity and deterministic input reversal remain | Final full528 cases527PASS/1 retained frozen36FAIL; source26 admission control retains full measured bounds/gap assertions |
| R3 | MUST | Actual source geometry and values do not change | Actual37 replay source unchanged; physical658/room12/symbol shapes equal; five mutations rejected |
| R4 | MUST | Critical controls remain in normal CI without expensive extra jobs/uploads | Existing required modules collected once, no filter/continue-on-error; workflow-wiring check only |
| R5 | MUST | Complete current source-derived CAD, native scale, Ref80 and same-run documents/live | NOT MET; actual37 and frozen36 still FAIL, no complete current ZIP |

## Changed Files

- `sanitary_annotation_layout.py`: explicit horizontal side-aware key. Power
  opt-in top ties use increasing Y, bottom ties decreasing Y, with X still
  primary. This is the 90-degree transform of the existing right/left rail
  top-to-bottom order. Admission, travel scoring and final placement use the
  same key. Legacy non-opt-in reflow retains decreasing Y. No source geometry,
  scale, font, clearance, capacity or routing/search budget change.
- Existing `test_sanitary_annotation_layout.py`: four left/right x 0/90 cases,
  adversarial source IDs, fixed full names/anchors, reverse input, rail identity
  and measured spacing. Source26 spacing oracle now derives tie depth from
  distance to the physical boundary rather than requiring decreasing Y on
  both horizontal sides. It does not call the production ordering key.
- `scratch/inspect_preferred_route_bias.py`: retained source-only diagnostic.
  It compares singleton routes with/without corridor hints, binds the router
  hash and attempts one complete bounded plan; no DB/export generation.
- This review and current execution headers/checkpoint only. Frozen fixtures,
  Obsidian comments/images, workflow configuration, calculators and other
  inherited changes were not edited.

## Evidence Matrix

| Receipt | Result | Scope |
|---|---|---|
| power-horizontal-depth-red-20261012.xml |1FAIL/3PASS | Right rail order reverses when rotated to top before fix |
| power-horizontal-depth-annotation-20261012.xml |93PASS/1FAIL, one deselected | Intermediate diagnostic excludes frozen36; failure is old source26 tie oracle, preserved and corrected; NOT final regression proof |
| power-horizontal-depth-full-20261012.xml |527PASS/1FAIL,528 total, no skips/errors | Full final95 annotation+433 truth; no filter; actual frozen36 routing FAIL retained |
| sld-26-preferred-bias-20261012.json |26 unchanged paths /18 conflicting pairs /bounded FAIL24 | Hypothesis disproved for this source: every preferred_routes list empty. No router policy edit based on it |
| power-horizontal-depth-actual-source-20261012 |Actual37 FAIL24 | Replays immutable API/DB source;34 devices+3 rooms; no complete ZIP |
| power-horizontal-depth-source-parity-20261012.json |Scoped PASS |658 physical records,718 model entities,12 printed room strings/source symbol shapes equal; five corrupted values/geometry rejected |

Actual37 placements are unchanged in all37 rows, not simply unchanged device
coordinates. The repaired equal-X top tie is therefore NOT the reason this
house is still blocked and is not claimed as a complete-house improvement.
Pending_plans17 describes retries, not17 labels left to draw. Both static
anchor and landing are clear; complete joint routing remains unproven.

### All25 Quality Requirements

| Row | Requirement | Current evidence | Live/post-deploy | Status |
|---|---|---|---|---|
|1|AC1024/mm|Source physical records retained, no fresh complete package|Absent|PARTIAL|
|2|Canonical layers|Unchanged, no complete audit|Absent|NEEDS_EVIDENCE|
|3|Audit XDATA per floor|Source symbols/tags retained|Absent|PARTIAL|
|4|Manifest lineage|Immutable source/replay hashes, no complete ZIP|Absent|NEEDS_EVIDENCE|
|5|Building differs by run|Not freshly checked|Absent|NEEDS_EVIDENCE|
|6|Contiguous floor inventory|Current complete output absent|Absent|NEEDS_EVIDENCE|
|7|Viewport/title scale|Unchanged; not fresh all35 metrology|Absent|PARTIAL|
|8|Scale bar|No new native metrology|Absent|NEEDS_EVIDENCE|
|9|Dimension inventory|658 physical records preserved|Absent|PARTIAL|
|10|Dimension source tolerance|Endpoints/values equal, five mutations rejected|Absent|PARTIAL|
|11|Locked DIMSTYLE|Not freshly audited complete|Absent|NEEDS_EVIDENCE|
|12|Dimension arrows|Not freshly checked|Absent|NEEDS_EVIDENCE|
|13|Lineweights|Not freshly checked|Absent|NEEDS_EVIDENCE|
|14|Ten title fields|Not freshly checked complete|Absent|NEEDS_EVIDENCE|
|15|source_status|Source/gaps unchanged|Absent|PARTIAL|
|16|PDF/DXF scale parity|No current complete pair|Absent|NEEDS_EVIDENCE|
|17|PDF/DXF dimension parity|No current complete pair|Absent|NEEDS_EVIDENCE|
|18|PDF mojibake|No current product PDF|Absent|NEEDS_EVIDENCE|
|19|No floor stacking|No current complete package|Absent|NEEDS_EVIDENCE|
|20|Fail-closed verdict|Frozen36/actual37 FAIL retained|Absent|PARTIAL|
|21|Section markers|Not freshly checked|Absent|NEEDS_EVIDENCE|
|22|Roof geometry|Not freshly checked complete|Absent|NEEDS_EVIDENCE|
|23|Setback compliance|Not freshly checked|Absent|NEEDS_EVIDENCE|
|24|Layout DIMSCALE|Unchanged, no new all-sheet native check|Absent|NEEDS_EVIDENCE|
|25|Live visual gate|Required wiring only|Absent|NEEDS_EVIDENCE|

## Verification Log

Canonical cwd; Python3.11.9; PYTHONPATH src/backend;src; DB seeding disabled.
Red rotation control exit1,1FAIL/3PASS in2.48s. Intermediate annotation exit1,
93PASS/1 obsolete tie expectation in18.76s, one frozen case deselected for
diagnosis. Final unfiltered annotation/truth exit1,527PASS/1 frozen36FAIL in
170.45s; no skips/errors. Actual immutable source replay exit1; parity exit0.
Ruff and scoped git diff --check PASS. Required-CI wiring check exit0:
WORKFLOW_WIRING_ONLY_NOT_CLOUD_EXECUTION. Full mapper matrix not rerun.

## Visual And Runtime Evidence

The new red/green control transforms the same two source anchors through
0/90 degrees, then independently reads the returned source and label order.
It is a pure placement control, not a native plot or human Ref acceptance.
Source26 captured admission fixture proves inventory, full glyph reservation
and gap remain; neither its coordinates nor source IDs were regenerated.

Actual source SHA256:
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61.
All replay producer hashes bind current code, including the final independent
reader; no post-replay producer edit. Actual37 failure source is R-C-05-7,
782fed5d-1757-5072-9a17-5de7ebb22d41, at unchanged paper anchor
(159.73647364909942,177.61888133755838) and landing(49.5,149).
The incomplete DXF is diagnostic-only, not a customer CAD deliverable.

## Known Risks

- Static rail admission and fixed label placement are chosen before global
  path compatibility. Current37 FAIL unchanged; do not infer infeasibility
  from bounded retries or claim the top tie repair resolved its bottleneck.
- Source26's corridor-hint explanation is ruled out, but it still has18
  interacting static path pairs. Individual clear routes are not global proof.
- Legacy and strict-axis controls pass current local suites; no new native
  rotation set, cloud execution or full Ref scoring was performed.
- Physical parity intentionally allows annotation positions/ignores grid
  presentation; it is not all-file-byte or all-document numeric parity.

## Unverified Items

Actual E201 complete joint routing, full source/native35, per-sheet/category
Ref80, physical scale, same-run PDF/XLSX/BOQ/Canvas, deployed UI/Files/download,
account isolation/cleanup, human editing and engineer approval remain OPEN.
Next work must couple feasible rail/landing placement with whole-set routing,
or implement the already authorized source-backed detail linkage; neither may
omit source labels/devices, move engineering geometry or lower readability.
Original goal remains ACTIVE/NEEDS_EVIDENCE. No LOD350 claim. No commit/merge,
push/deploy/dispatch or Actions/GCS uploads. Monthly global billing NOT_QUERIED.
No external reviewer/subagent called per user restriction; self-review only.
