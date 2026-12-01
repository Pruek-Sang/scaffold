# Phase28I Retained Power Route Options Review

## Task Identity

2026-10-12; Artesia self-review, canonical SCAFFOLD_canvas_detail worktree,
codex/phase28-engineer-ready-cad. Original goal remains ACTIVE. Previous reply
only confirmed an already-recorded human decision; no new implementation was
made in that reply. This turn fixes a demonstrated candidate-domain omission,
not the still-failing complete CAD package. No worktree, phase, commit or deploy
was created. Inherited dirty work and frozen regression fixtures were preserved.

## Authority References

- AGENTS.md; mandatory pasted-text-1.txt, including human-approved E201/E202
  references + English legend + source-backed 1:50 full-name detail coverage.
- .planning/ROADMAP.md, STATE.md and phase28 28-SPEC.md, 28-CONTEXT.md, 28I-PLAN.md.
  Generic SPEC.md/CONTEXT.md names do not exist here; the actual prefixed files
  were read instead.
- SECOND_BRAIN_AGENT_OS.md, DEEPSEEK_ROLE_CONTRACT.md,
  OBSIDIAN_OPENCODE_SECOND_BRAIN.md, REPO_INTEGRATION_PLAN.md; relevant reviewer,
  ECC and BIM Native context/handoff contracts.
- CAD quality skill and SCAFFOLD_CAD_QUALITY_GATE.md;
  LIVE_ACCEPTANCE_TEST_PROTOCOL.md; REVIEW_PACKET_CONTRACT.md.
- PHASE28I_POWER_LEGEND_BAND_REVIEW_20261012.md, current frozen source and actual
  failed replay receipts. Codegraph lookup did not surface this untracked router;
  exact current file reads were used, not the graph as runtime evidence.

## Acceptance Contract

| ID | Level | Requirement | Current Verdict |
|---|---|---|---|
| R1 | MUST | Joint power domains retain every already-computed, clear measured-edge/room-port path, not just the shortest | PASS locally: real geometric red/green domain control |
| R2 | MUST | No additional searches per variant expansion; preserve attempt/selection budgets and legacy policy | PASS locally: 4/6 real path calls and selector budget2 in the two-source controls; no limit changed. Global retry counts/runtime can differ |
| R3 | MUST | Keep source points, quantities, symbol shapes, numbers, physical scale and clearance unchanged | Scoped local PASS: independent serialized parity and five rejected mutations; not all-document acceptance |
| R4 | MUST | Complete the real source package and mandatory frozen36 routing test | FAIL: actual37 and frozen36 still fail within24 attempts |
| R5 | MUST | Required CI/live/native consumers enforce current controls without dropping proof | Existing CI wiring includes the full modified module; cloud/native/live execution NEEDS_EVIDENCE |
| R6 | MUST | Ref80 every required sheet/category and same-run CAD/PDF/XLSX/BOQ/Canvas truth | NEEDS_EVIDENCE; no new full package/native/all-document proof |

## Changed Files

- `src/backend/app/services/generators/orthogonal_annotation_route.py`: inside
  power-only joint planning, neighbour expansion and selected-blocker expansion
  now keep all unique routes returned by `plan_options`. Previously `plan_one`
  computed those same variants and returned only the cheapest. Fixed ink,
  anchors, actual measured landings, own-landing protection and clearance tests
  are unchanged. Retaining each expansion's already-computed routes adds no
  A* invocation to that expansion; the overall retry trajectory can change.
  No random geometry or budget increase.
- Existing `test_sanitary_annotation_layout.py`: extend the existing fence test
  with two actual measured label edges. Read the first candidate domain, require
  both independently clear detours and validate returned geometry/endpoints.
  Count real A* calls and selector budget; old single-edge case is retained.
- Owned scratch diagnostic script: captures actual selector domains/cuts and
  process-only alternatives. No experimental reciprocal/local-cut/ranking policy
  has been promoted. First reciprocal receipt lacks selector observations due
  to the diagnostic hook being overwritten by module execution; that instrument
  was corrected before the actual-domain capture. Do not use the empty capture
  as domain evidence.
- Review/checkpoint/status documents only otherwise. No calculator, API, auth,
  business PDF/XLSX, source placement, viewport policy or fixture edits.

## Evidence Matrix

| Requirement | Evidence | Verification | Status | Gap |
|---|---|---|---|---|
| R1 | `power-all-detours-red-20261012.xml` | Before fix:1PASS/1FAIL; the main-edge detour is absent while alternative edge survives | PASS for demonstrated defect | Complete global feasibility not proved |
| R1/R2 | focused and budget-control JUnit | 5PASS focused;2PASS exact 4/6 path calls and selector budget2 | PASS locally | Does not imply native/rendered output success |
| R3 | `power-all-detours-source-parity-20261012.json` | 658 physical rows,718 model entities,12 room values and source shapes unchanged; five mutations rejected | PASS scoped | Current complete ZIP and all documents absent |
| R4 | `power-all-detours-final-critical-20261012.xml` | Unfiltered annotation98 + truth458:556 total,555PASS/1FAIL,0 errors/skips | FAIL | Frozen36 complete-layout failure retained |
| R4 | `power-all-detours-actual-source-20261012/routing-failure.json` | Real immutable API/DB source,37 requests,24 attempts, no complete ZIP | FAIL | E201 global routing still inconclusive |
| R5 | `assert_ci_cad_critical_scope.py` | Required job collects the entire annotation/truth modules with no deselection or continue-on-error;15-minute timeout unchanged | NEEDS_EVIDENCE | Wiring only, no cloud dispatch |
| R6 | No current full/native/live proof | No reference-image substitution; historical35 native sheets remain historical | NEEDS_EVIDENCE | Full acceptance scope remains open |

Final critical time169.81s. An earlier unfiltered run also returned555PASS/1FAIL
in167.75s before the explicit path-call assertions were added; it is not the
final exact-test-source receipt. Final run includes those assertions. Existing
full mapper matrix was not rerun, and no all-regression-clean claim is made.

### All25 Quality Requirements

| Row | Requirement | Current Code/Parser Evidence | Live/Post-deploy | Status / Owner |
|---|---|---|---|---|
|1|AC1024/mm|Physical units4 and serialized parity retained|Absent|NEEDS_EVIDENCE / CAD|
|2|Canonical layers|No layer mutation; source tags/geometry unchanged|Absent|NEEDS_EVIDENCE / CAD|
|3|Audit XDATA per floor|Same source symbol serialization|Absent|NEEDS_EVIDENCE / CAD|
|4|Manifest lineage|Immutable source + exact producer binding, no ZIP|Absent|NEEDS_EVIDENCE / exports|
|5|Different buildings by run|No new variation matrix|Absent|NEEDS_EVIDENCE / model|
|6|Contiguous floor inventory|Actual package incomplete|Absent|NEEDS_EVIDENCE / CAD|
|7|Viewport/title scale|Actual E201 denominator100 and310x158mm viewport retained|Absent|NEEDS_EVIDENCE / native|
|8|Scale bar|No new native metrology|Absent|NEEDS_EVIDENCE / native|
|9|Dimension inventory|658 physical rows unchanged|Absent|NEEDS_EVIDENCE / CAD|
|10|Source dimension tolerance|Serialized endpoints unchanged;1mm mutation rejected|Absent|NEEDS_EVIDENCE / truth|
|11|Locked DIMSTYLE|No complete native audit|Absent|NEEDS_EVIDENCE / native|
|12|Dimension arrows|No complete native audit|Absent|NEEDS_EVIDENCE / native|
|13|Lineweights|Source unchanged; no new all-sheet plot|Absent|NEEDS_EVIDENCE / native|
|14|Ten title fields|No current complete source package|Absent|NEEDS_EVIDENCE / CAD|
|15|source_status|No gap/status suppression|Absent|NEEDS_EVIDENCE / source|
|16|PDF/DXF scale parity|No current complete pair|Absent|NEEDS_EVIDENCE / documents|
|17|PDF/DXF dimension parity|No current complete pair|Absent|NEEDS_EVIDENCE / documents|
|18|PDF mojibake|No new product PDF|Absent|NEEDS_EVIDENCE / documents|
|19|No floor stacking|Source geometry unchanged; actual output incomplete|Absent|NEEDS_EVIDENCE / CAD|
|20|Fail-closed verdict|Actual37 and frozen36 failures remain blocking|Absent|FAIL / gates|
|21|Section markers|Not freshly inspected complete|Absent|NEEDS_EVIDENCE / CAD|
|22|Roof geometry|Not freshly inspected complete|Absent|NEEDS_EVIDENCE / CAD|
|23|Setbacks|Not freshly verified|Absent|NEEDS_EVIDENCE / source|
|24|Layout DIMSCALE|No all-sheet native measurement|Absent|NEEDS_EVIDENCE / native|
|25|Live visual gate|Current module collected, not cloud-executed|Absent|NEEDS_EVIDENCE / live|

## Verification Log

Canonical cwd `D:/Linux_Work/SCAFFOLD_canvas_detail`; Python3.11.9 in owned
phase28i-checks runtime; PYTHONPATH=`src/backend;src`, DB seeding disabled.
No tests deselected in the final critical run. Red/focused runs intentionally
select the regression control and are labelled focused. Actual source replay
exit1 is retained, not caught as acceptance. Ruff and scoped diff/wiring checks
pass. Exact hashes, terminal suite counts and selected local bytes are bound by
`scratch/power-all-detours-final-checkpoint-20261012.json` after final collection.

## Visual And Runtime Evidence

Actual immutable source SHA256:
`f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61`.
Current renderer source is unchanged. The actual E201 viewport remains1:100;
physical310x158mm bounds and model units remain unchanged. The incomplete DXF
is diagnostic only, never a finished deliverable or replacement review image.

The captured pre-fix selector fails first on left-side requests17/19/22 involving
pump request0 and other left-side paths, not on the last greedy error's pair3/2.
The failed pair's two returned paths already appear in the global candidate
domains; seeding them cannot prove the whole set. Removing preferred hints
changes zero static paths and does not resolve the global set. These facts rule
out further blind hint-only retries as the immediate remedy.

Filtered reciprocal expansion and conflict-local expansion are process-only
diagnostics, not independently accepted/native output. Neither completes the
whole37 set under the unchanged24-attempt limit. With the retained-options fix,
a reciprocal trial adds16 options but still fails. Its policy remains unmerged.
An additional neighbour-priority trial is tracked separately in the checkpoint;
it adds14 options but still fails and is not promoted. Do not infer completion
from deeper selector progress or extra path counts.

## Known Risks

- Actual37/frozen36 global routing remains incomplete. More retained paths can
  increase conflict-matrix work. Each expansion computes the same variants,
  and explicit search ceilings are unchanged; total real-source invocations
  are not proven equal because retry choices differ. Do not claim the full
  mapper/runtime budget from the simple two-source call-count control.
- Fixed paper-side assignments and simultaneous path dependencies need further
  geometric review. Single-pair or partial-domain feasibility is not full CAD.
- Outline-target preference remains unanswered/unimplemented; centres retained.
- All-device full names on source details and Ref80/native legibility need
  complete output; actual numbers are not yet proven across current PDF/XLSX.
- No Actions/GCS upload or dispatch/deploy in this turn. Selected local bytes
  are measured, not billed storage. Monthly billing was not queried. No budget
  alert or local receipt is represented as a guaranteed cloud hard cap.

## Unverified Items

Current complete ZIP, native DXF AUDIT/DWG/reopen, exact plotted scale/curve/ink
checks, Ref80 per required sheet/category, human edits, same-run all-document
parity and deployed UI/file-open/isolation/cleanup remain open. No skipped,
budget-exhausted or native-unavailable result is counted as PASS. External
reviewers/subagents were not invoked; this is Artesia self-review only.

VERDICT: FAIL for full mandatory CAD acceptance; R1-R3 have bounded local proof,
R4 fails and R5-R6 need actual execution. Original goal ACTIVE/NEEDS_EVIDENCE.
