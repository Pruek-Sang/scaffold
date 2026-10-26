# Phase28I E-602 Main Register RCA And Local Native Review

## Task Identity

2026-10-13, Artesia self-review, canonical D:/Linux_Work/SCAFFOLD_canvas_detail,
codex/phase28-engineer-ready-cad. Existing dirty worktree preserved. Goal active
per current get_goal response; not complete. LOCAL_PARTIAL, full CAD regression
and deployed/human closure remain open. No external reviewer/subagent calls.

## Authority References

AGENTS.md; Goal-referenced pasted-text-1.txt (Electrical Schedule Reference Quality);
28-SPEC, 28-CONTEXT, 28I-PLAN, ROADMAP/STATE; SECOND_BRAIN_AGENT_OS;
AGENT_GRAPH_TOOLING/CAD_DOCUMENT_SKILL_ROUTING; CAD quality skill and gate;
REVIEW_PACKET_CONTRACT; LIVE_ACCEPTANCE_TEST_PROTOCOL; IngeTrazo policy;
Obsidian E-602 comments and the user's three comparison images.

## Acceptance Contract

|ID|Level|Requirement|
|---|---|---|
|R1|MUST|All source circuits appear in main schedule pages, even without physical way assignments|
|R2|MUST|Known physical odd/even layout remains source-driven; partial map cannot hide unassigned circuits|
|R3|MUST|Measured readable cells, centered numbers, contiguous summary, balanced continuation pages|
|R4|MUST|CAD/XLSX independent readers reject missing rows, changed phases, alignment and body voids|
|R5|MUST|Actual immutable source -> renderer -> native roundtrip/PDF, hashes bound|
|R6|MUST|Full source design validation, current complete package, Ref80, native/edit/live/human closure|

## Changed Files

- electrical_panel_presentation.py: 3P logical load register for absent/partial
  way map; real source phase columns/known ways; source geometry and calculation
  unchanged. Complete map retains opposing physical layout and multipole spans.
  Totals follow actual body and align with phase columns. Group-aware page
  partition minimizes page count then balances used space; final totals appear
  once, with continuation references and repeated headings.
- electrical_model_proof.py: independently checks actual main register text and
  phases against model, including missing-way cases; checks real DXF grid gap
  and centered phase cells. No compositor import for the verdict.
- Existing test_phase27_electrical_models.py: missing/partial/dense cases,
  balanced pages, actual DXF/XLSX deletion/phase/centering/void mutations.
- document_semantic_expectations.py: validates register headers from source way
  availability and requires main inventory, not only detail inventory.
- test_generators.py: correct typed numeric-current assertion (numbers, not
  strings); removed its unused local variable. No numeric tolerance relaxed.
- Scratch-only current panel probe/native wrapper/inspector/vault publisher.
  Production renderer and existing native harness reused; no new product API.

## Evidence Matrix

|Requirement|Evidence|Status|Remaining gap|
|---|---|---|---|
|R1-R4|Final full electrical-model module130PASS; balanced adapter selection108PASS|LOCAL_ONLY|Full890 not rerun; no current deployed test execution|
|R1-R3|Actual v3 source receipt;21 circuits,16+5 rows across2 main pages|LOCAL_ONLY|Physical way map still absent, no invented positions|
|R4|6 new red failures before renderer fix; visible source/grid mutation tests green|LOCAL_ONLY|Rendered native text/category coverage beyond numeric metrology still open|
|R5|AutoCAD open/AUDIT/save/reopen/AUDIT and7-page PDF; native numeric152 checks|LOCAL_ONLY|This is panel-only renderer probe, not complete FLR-PLAN-DXF ZIP/UI export|
|R6|Existing retained36 and three E201 export regressions|FAIL_CONTRACT|Routing repair, full regression, live/isolation/cleanup/human proof|

### CAD Gate25 Rows

Existing whole-house status is retained, with panel-specific evidence added.
Artesia owns remaining verification/fixes; no global row is promoted from this probe.

|Row|Requirement|Code/parser evidence|Live/post-deploy|Status|Fix owner|
|---|---|---|---|---|---|
|1|AC1024/mm|Existing full-house contract; local panel parser|Absent|NEEDS_EVIDENCE|Artesia|
|2|Layers|Registry retained; per-sheet panel layers|Absent|NEEDS_EVIDENCE|Artesia|
|3|Floor XDATA|Existing contract; panel has no floor geometry|Absent|NEEDS_EVIDENCE|Artesia|
|4|Manifest lineage|Panel-only source/hash receipts, no complete current ZIP|Absent|NEEDS_EVIDENCE|Artesia|
|5|Different buildings|Existing controls, not full variation matrix this turn|Absent|NEEDS_EVIDENCE|Artesia|
|6|Floor inventory|Current full export absent|Absent|NEEDS_EVIDENCE|Artesia|
|7|Viewport/title scale|Panel NTS bay100 preserved; no house-scale change|Absent|NEEDS_EVIDENCE|Artesia|
|8|Scale bar|No new dimensional sheet proof|Absent|NEEDS_EVIDENCE|Artesia|
|9|Dimension inventory|Not changed/tested in panel probe|Absent|NEEDS_EVIDENCE|Artesia|
|10|Source tolerance|Frozen e012 source immutable|Absent|NEEDS_EVIDENCE|Artesia|
|11|DIMSTYLE|Not changed|Absent|NEEDS_EVIDENCE|Artesia|
|12|Arrowheads|Not changed|Absent|NEEDS_EVIDENCE|Artesia|
|13|Lineweights|Panel grid/native plot inspected; whole-house proof open|Absent|NEEDS_EVIDENCE|Artesia|
|14|Title fields|Real source identity/NTS/warning in native panel|Absent|NEEDS_EVIDENCE|Artesia|
|15|Source status|Way/engineering gaps visible, no inferred capacities|Absent|NEEDS_EVIDENCE|Artesia|
|16|PDF/DXF scale|Panel native numeric transform checked, house scale unproven|Absent|NEEDS_EVIDENCE|Artesia|
|17|PDF/DXF values|Panel model/DXF/XLSX and native numeric checks only|Absent|NEEDS_EVIDENCE|Artesia|
|18|PDF text|Panel native numeric ink proof; business PDF untouched|Absent|NEEDS_EVIDENCE|Artesia|
|19|No stacking/readability|Panel improved; E201 routing unresolved|Absent|FAIL_CONTRACT|Artesia|
|20|Fail-closed|New readers reject empty main register; full exporter still fails closed|Absent|NEEDS_EVIDENCE|Artesia|
|21|Section markers|No fresh native proof|Absent|NEEDS_EVIDENCE|Artesia|
|22|Roof geometry|No fresh native proof|Absent|NEEDS_EVIDENCE|Artesia|
|23|Setbacks|No fresh native proof|Absent|NEEDS_EVIDENCE|Artesia|
|24|Layout DIMSCALE|No change|Absent|NEEDS_EVIDENCE|Artesia|
|25|Live visual gate|Required CI includes full electrical test module; current execution absent|Absent|NEEDS_EVIDENCE|Artesia|

## Verification Log

Owned Python3.11.9, PYTHONPATH=src/backend;src, SCAFFOLD_SKIP_DB_SEED=1,
UTF8. First red command used wrong seed-env name and had6 setup errors; no
product test ran. Corrected red:6 actual FAIL, proving missing body/fixed void.
First green123PASS. Expanded126PASS/3FAIL were new test inputs lacking spec_id;
fixed fixture identity, not bypassing generator lineage. Adapter selection first
101PASS/2FAIL exposed obsolete physical-only semantic header and numeric string
assertion; updated strict header/typed contracts and main inventory coverage.
Final full module130PASS; final balanced selection108PASS (includes load schedule
tests), no skips/errors. Scoped Ruff PASS. Initial unbalanced actual probe and
native receipts retained, finalv3 immutable receipt is the authority.

## Visual And Runtime Evidence

RCA: retained native screenshot DXF is byte-identical to Obsidian's complete
2026-10-10 artifact, SHA5fcdfed6fe19489af47fc2e1c49d050360318e39a6594ba640f6f3eecaf85db7.
It contains21 circuit details across D01-D05 but zero circuit rows on E-602.
Cause: renderer conditioned 3P main body on physical circuit_slots, replaced
missing map with one note, and anchored totals at a fixed bottom position.
The old source reader accepted detail-only inventory, missing main coverage.

Latest current API source SHA:
e0124f79bc703393feed9c786aa7c777e63196dfa464fcc43de96865626176c9.
Local finalv3 uses this source, not old native project geometry/UUIDs.
21 circuits:3 lighting,6 receptacle,2 heaters,9 AC,1pump. Connected26430.33VA,
demand24990.33VA unchanged. Actual DXF/XLSX readers return no source errors.
Native AUDIT found/fixed0 on open/reopen. Native PDF7 pages; independent glyph
metrology152 checks, no errors. Main pages are16+5 actual circuit rows; final
phase/category/panel totals contiguous. Source phase/pole values not modified.

Receipts: scratch/panel-main-register-actual-v3-20261013/receipt.json;
scratch/acceptance-runs/panel-main-register-native-v3-20261013/
panel-native-receipt.json and panel-native-numeric-report.json.
Obsidian E-602 and latest index updated with7 real native images and exact
artifact hashes in Artifacts/2026-10-13-panel-register/review-inventory.json.
Previous references/comments retained. No inferred human approval.

## Known Risks

Physical way map/bus capacity/main-device type/poles/feeder/protection inputs
remain gaps. Logical register truth does not prove factory terminal positions.
The9AC source includes Parking/Hallway; validate intended design, quantity and
profile policy before engineering acceptance. Light/receptacle source circuit
separation is present; full instance-to-circuit/calculation validation remains.
Formatting does not certify cable/breaker sizing, illumination or constructability.
Required cloud module/readers use stronger checks automatically, but wiring is
not proof of executed cloud/live tests. No deployment while regressions remain.

## Unverified Items

Full890 regression, complete current house package, mixed E201 annotation repair,
all-sheet/category Ref80, native editability/human review, same-run business
PDF/XLSX/BOQ/Canvas/File UI and live account isolation/cleanup. Native workbook
print ink not re-proven this turn. No LOD350 or Phase28I completion claim.
Cloud dispatch/upload0. Billing NOT_QUERIED; local bytes measured in separate
checkpoint, not claimed as cloud billing or a guaranteed hard cap.
