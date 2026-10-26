# Phase 28I Power Switch Source And Annotation Review

Date: 2026-10-09. Worker/self-reviewer: Artesia.
Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`; inherited dirty worktree.
Goal ACTIVE. Complete export FAIL; full acceptance NEEDS_EVIDENCE.
No commit, push, Cloud dispatch, upload or deploy in this checkpoint.

## Authority And Acceptance

Read AGENTS, ROADMAP/STATE, Phase28 SPEC/CONTEXT/28I-PLAN, mandatory attachment,
native composition/detail specification, CAD quality, LIVE_ACCEPTANCE_TEST_PROTOCOL
and REVIEW_PACKET_CONTRACT together. The preceding LOD350 conversation was
NO_PROGRESS. This checkpoint changes product code and obtains actual-source
failure evidence. No original28I requirement is waived; LOD350 stays separate.

| Requirement | Actual evidence | Status |
|---|---|---|
| Switch is not a luminaire on a lighting circuit |Red12 FAIL; green12 PASS included in final55. Actual incomplete E-201 retains every F1 switch ID and ring/stroke|LOCAL_ONLY|
| Independent reader detects wrong detail |Serialized block swap, false semantic and missing diagonal each rejected with device ID across3 type spellings|LOCAL_ONLY|
| Readable names/anchors/physical text |Existing external name/ref/anchor/dot/font/symbol and wall/opening/stair/dimension/grid controls in final55|LOCAL_ONLY; not every actual sheet|
| Complete dense power plan |Frozen actual API/DB source aborts E-201 at SW-C-01-5 static routing clearance|FAIL_CONTRACT|
| Source values/coordinates preserved |Replay verifies unchanged GeneratorInput; only diagnostic export ID differs explicitly|LOCAL_ONLY|
| Current native/scale/Ref80 |No complete current ZIP or native run. Historical35 hashes revalidated only|NEEDS_TEST_PROMOTION|
| Full documents/live/isolation/human |Original gates not completed in this checkpoint|NEEDS_TEST_PROMOTION|

## Root Cause And Scoped Changes

ElectricalContributor searched combined load_type/device_type for `light`
before recognizing switches. Source `switch` on a `lighting` circuit became
`lighting_fixture`, including its physical block and external English name.
Device switch type now wins. Shared registry adds the existing RCP convention:
100mm model ring and one diagonal(-70,-70) to(70,70), not a luminaire cross.
This is presentation, not an installation clearance or additional load.

The drafting reader receives device types from hash-checked DrawingSet source,
independently of exported semantic declarations. It measures actual virtual
CIRCLE/LINE geometry after serialization and rejects missing/wrong switch ring,
stroke or semantic. External name independently expects `Switch`; inline source
reference remains checked. No calculator/route/BOQ/API/auth/download change.
Full English names for EVERY remaining inline power label are NOT complete.

Prior unclosed work remains: constrained power names can transfer to individually
anchored rails; wall/opening/stair/dimension/grid ink is protected. Bounded joint
routing retries dynamic fences but propagates static uncertainty. No smaller
fonts/clearance, omitted devices or silent partial plan. Synthetic routing PASS
does not close actual dense layouts.

## Actual Remaining Failure

Run: `f2e80d67-b887-489b-a42d-6624c5a33be9`.
Frozen source SHA256:
`f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61`.
Source:
`scratch/canonical-api-sanitary-section-final-db-20261009/test_phase28i_two_floor_brief_0/source-input.json`.
Fresh terminal diagnostic:
`scratch/power-switch-corrected-source-20261009/routing-failure.json`.

`E-201: CAD_TEXT_LAYOUT_OVERFLOW` at device
`6a814dfb-387b-5653-92bc-0c05e98b13bb`, now correctly `Switch / SW-C-01-5`,
source anchor(333.3,4413.3)mm. Actual serialized blocker bounds map to
`2691488b-9a75-553c-8c56-3c97bbe60852`, `R-C-04-8`, anchor(187.5,4267.5)mm.
The blocker is a conservative routing rectangle plus1mm paper clearance;
this is NOT proof of a physical installation clash. Failed partial DXF is
diagnostic only, NOT deliverable.

Next: source-bound power detail/continuation or geometrically accurate safe
routing preserving full overview, physical scale, all source anchors/devices,
full names and secondary codes. Do not patch frozen source positions or relax
clearance to force a green ZIP. P-211/P-212 composition, RCP underlay and source
section assemblies remain separate unresolved work.

## Verification And Binding

| Terminal verification | Result |
|---|---|
| `test_phase28_mep_dxf_mapper.py -k power_switch_uses` before/after |12 FAIL ->12 PASS; included in55, not additional unique coverage|
| Existing mapper power/room-dimension/RCP focused selection |55 PASS135.73s; zero errors/skips|
| Existing CAD truth + sanitary annotation modules |247 PASS59.18s; zero errors/skips|
| Actual immutable source full DXF generation |FAIL E-201; source unchanged; no complete package|
| Ruff scoped files and git diff --check |PASS; Git LF/CRLF normalization warnings only|

Receipt `scratch/power-switch-checkpoint-20261009.json`, SHA256
`cb061225da3cd2d3c48556ccffe043905bccf68a41a4bf19240d841f7777b9ed`,
binds source/current replay producer hashes, partial switch inventory/geometry,
blocker attribution, JUnit/helper/test hashes, old native bindings and local cost.
It does NOT bind a successful current ZIP/native run.
JUnit: `scratch/power-switch-final-regression-20261009.xml` and
`scratch/power-switch-final-truth-20261009.xml`.
Full variation/Cloud/native/human gates NOT run. Cloud reader wiring is
implementation, NOT deployed passing evidence.

## Full CAD Matrix: Current Evidence Availability

The25 rows are CAD quality section12. Code/parser existence outside scoped
tests is NOT re-audited. Missing current complete output prevents promotion
of historical proof. Owner: Phase28I implementation/verification, plus UI row25.

|Row|Requirement|Current evidence|Status|
|---|---|---|---|
|1|AC1024/mm|Partial only; full ZIP absent|NEEDS_TEST_PROMOTION|
|2|Canonical layers|Full current discipline set absent|NEEDS_TEST_PROMOTION|
|3|Audit XDATA/floor|Partial switch tags only|PARTIAL_SHALLOW|
|4|Manifest lineage|Current complete manifest absent|NEEDS_TEST_PROMOTION|
|5|Building differs from run|Current manifest pair absent|NEEDS_TEST_PROMOTION|
|6|Contiguous floors|Full current output absent|NEEDS_TEST_PROMOTION|
|7|Viewport/title scale|Historical native only|NEEDS_TEST_PROMOTION|
|8|Scale bar matches|Current native absent|NEEDS_TEST_PROMOTION|
|9|At least4 dimensions|Current complete A output absent|NEEDS_TEST_PROMOTION|
|10|Dimension tolerance|Scoped tests not full source-map proof|NEEDS_TEST_PROMOTION|
|11|Locked DIMSTYLE|Current full layout proof absent|NEEDS_TEST_PROMOTION|
|12|Arrow styles|Current full proof absent|NEEDS_TEST_PROMOTION|
|13|Layer lineweights|Current full plotted proof absent|NEEDS_TEST_PROMOTION|
|14|Title block10 fields|Current full layouts absent|NEEDS_TEST_PROMOTION|
|15|Source status enum|Partial switch status only|PARTIAL_SHALLOW|
|16|PDF/DXF scale match|Current same-run pair absent|NEEDS_TEST_PROMOTION|
|17|PDF/DXF dimension agreement|Current same-run source map absent|NEEDS_TEST_PROMOTION|
|18|No PDF mojibake|Current PDF not inspected|NEEDS_TEST_PROMOTION|
|19|No stacked floors|Current full package absent|NEEDS_TEST_PROMOTION|
|20|Fail-closed verdict|Local explicit FAIL; Cloud not rerun|LOCAL_ONLY|
|21|Section markers|Current complete/native A6 absent|NEEDS_TEST_PROMOTION|
|22|Roof geometry|Current complete/native A7 absent|NEEDS_TEST_PROMOTION|
|23|Setbacks|Current complete/native X3 absent|NEEDS_TEST_PROMOTION|
|24|Layout DIMSCALE|Current native layouts absent|NEEDS_TEST_PROMOTION|
|25|Live visual clean|Browser live not run|SEPARATE_GATE_NOT_CAD_QUALITY|

## Cost And Review

Newest local failed attempt1,747,582 logical bytes. Prior external retry roots
1,778,424 and1,747,944bytes retained; not global disk use or monthly billing.
Actions/GCS uploads0; dispatch0; deploy0. Required red proof retained.
Owned verification sessions terminal. Self-review complete for scoped changes;
external providers/subagents NOT called, per user instruction. Full delivery
FAIL/NEEDS_EVIDENCE. Do not merge or mark Phase28I complete from this packet.
