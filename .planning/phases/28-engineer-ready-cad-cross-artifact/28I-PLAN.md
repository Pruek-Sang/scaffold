# Phase 28I - Engineer-Takeover CAD Truth Audit And Accuracy Closure

## Goal checkpoint — 2026-11-26

The new horizontal eave seat profile independently replays cut-adjusted
gross footprint from the downloaded CAD. On original Batch B geometry
with the profile explicitly selected, two coplanar beams contribute a
combined 20,000 mm² at each of four heads. The local API calibration CAD
and A7 report that same area. Unit 140 PASS. Actual API and A6 3 PASS,
original Batch B 2 FAIL on missing roof source, all on one source freeze.
Release 1 still requires fitted member and connection source evidence,
the original paired checks, required CI, deployment and the live journey.

Section envelope interference is now recomputed from frozen sections and
cuts. Original Batch B shows 252 untrimmed overlaps, with 82 away from
shared analytical endpoints. A separate seat screen found physical
horizontal eave candidates on all four heads and a legacy pitched-seat
datum mismatch on two. Assembly/seat design still needs closure. Latest
unit 139 PASS, local API/A6 3 PASS and original Batch B 2 FAIL.

Declared release rotation checks report signed demand relative to the
joint. The original Batch B purlin-release sensitivity reaches 7.44 mrad.
Local CAD and A7 agree on the calibration shortfall, with 3 mm CAD
notes at 1:150. Actual API and A6 all pass, and both original Batch B
quality checks still fail on structural source completeness. Required
CI, deployment and live URL verification remain pending.

Explicit physical-end bending releases are supported in new Run analyses
and recompute from downloaded CAD. Unit 137 PASS and real API/A6 3 PASS
with both original Batch B failures. Original-geometry sensitivity
confirms restraint changes materially alter calculated demands and can
introduce instability. Actual joint and restraint evidence remains open.
See the latest handoff before resuming the first release.

Bearing contact follow-up checks six signed simultaneous actions at the
physical column head. 136 unit PASS and 3 API/A6 PASS with both original
Batch B failures. Actual ZIP reread recomputes four intentionally
undersized contact checks and all five DXFs audit clean. Original Batch B
replay identifies seven node role patterns with 154 ends still lacking
connection details. [Bearing evidence](../../../src/docs/outputs/PHASE28I_WELD_COMPONENT_REVIEW_PACKET_20261126.md).

Independent delivered member-search replay now passes on the actual CAD
ZIP, including support/roof/frame binding and old Run preservation. Unit
134 PASS; actual API/A6/incomplete input 4 PASS and original Batch B 2 FAIL.
All 1357 source/dependency inputs verified unchanged. The release gates
remain open on roof structural source completeness. [Delivery evidence](../../../src/docs/outputs/PHASE28I_MEMBER_SEARCH_DELIVERY_REVIEW_PACKET_20261126.md).

Latest AR3 member search rebuilds actual geometry/self-weight/frame results,
selects minimum weight within declared member bounds and freezes/replays
the complete search. Three final receipts total120PASS/originalBatchB2FAIL,
including bothA6 and actual new-run CAD/A7. Seven changed inputs verified
unchanged;local selector117PASS. Four-support API source genuinely exhausts
the family. Positive retry uses eight explicit calibration columns, with
171members and342missing end details. Complete joint/restraint/default
source and independent delivered-search rationale remainOPEN. No firstCI/
deploy/live/item3;Redis unchanged. Read [current search packet](../../../src/docs/outputs/PHASE28I_MEMBER_SEARCH_REVIEW_PACKET_20261126.md).

Preceding weld checkpoint follows.

Release 1 OPEN. Latest same-source run 69 PASS / original Batch B 2 FAIL, no errors/skips, including 66 frame controls, real two-new-run CAD/A7 downloads and A6 both variants. Declared flat-face fillet welds now calculate source-bound end-action utilization and display matching CAD/A7 warnings. The deliberately undersized API calibration reports SHORTFALL and 269 missing end details. The original 77-member Batch B source still has no connection details. AutoCAD opened/saved/reopened A-ARCH with zero audit errors/fixes and plotted eight architecture layouts. A-301 scale 1:200 was physically checked within 0.01 mm on paper. Complete joint/restraint/candidate/assembly evidence and both original gates remain open. Required CI, deployment, URL acceptance and item 3 remain pending. [Evidence and next steps](../../../src/docs/outputs/PHASE28I_HANDOFF_20261125_BATCH_B_A6.md) and [scoped weld review packet](../../../src/docs/outputs/PHASE28I_WELD_COMPONENT_REVIEW_PACKET_20261126.md).

## Release Priority Update - 2026-11-24

Stop cosmetic CAD iterations once the output is presentable and readable.
Prioritize document legibility: large enough text at actual print scale,
clear grouping, sensible wrapping/alignment, and visible missing-source notices.
Treat 80-90% as a presentation target, not permission to publish wrong source
values or omit mandatory data. The suggested +/-0.5 is not a blanket tolerance:
retain existing checks unless a specific quantity, unit, and basis are agreed.
Close the remaining release-critical source failures, run focused checks and
required CI, then deploy promptly and use the live Generate/Open/Download flow
on the exact deployed revision to surface failures. Do not wait on cosmetic polish.

## Approved Two-Release Order - 2026-11-23

Latest BB02:automatic candidate framing GEOMETRY now survives actual NEW-run
snapshot/calculation/export;135members/4real bearings in one-floor calibration.
Raw note/paper units/WCS recovery156PASS/2originalBatchBFAIL271.82s,1349inputs
unchanged then freeze ENDED. Cold11DXFs0audit/fix,PDF-A2b,owned6projects0 and
CI selector116LOCALPASS,not hosted. This is not automatic default two-floor
support/profile/section/load/drainage/assembly design. Continue AR1/AR2actual
upper supports (current source first_floor only),then AR3-AR7. Original2gates
remain OPEN;no first deploy/item3/full/native/Ref80/Cloud. See integrity RCA
"BB02 Automatic Framing Geometry RCA";no reviewer calls/new gallery.

Prior BB02: OPTIONAL product frame-demand adapter now connects actual
member/bearing source to canonical model and independent delivered readback.
Final74PASS/2original BatchBFAIL153.09s,including corrected real API/A6/A7/CAD.
Cold inspection exposed and repaired sampled deflection extrema after2RED;
sixDXFs0audit/fix,PDF-A2b,local CI selector115PASS. Not automatic member/section
generation,not hosted/full/native/Cloud acceptance. Original source2gates
still OPEN;no deploy/item3. See RCA "BB02 Product Frame Demands And Actual
Extrema" before continuing AR1-AR7. Freeze ENDED; no reviewer calls.

2026-11-24 authorization: implement automatic preliminary roof design from
actual NEW-run geometry with an explicit standards/profile basis and visible
assumptions. Not a waiver or engineer approval. Follow AR1-AR7 in integrity
RCA "BB02 Authorized Automatic Preliminary Roof Design": standards/qualified
engine -> actual supports -> load paths/member selection -> full drainage
and assemblies -> frozen shared evidence -> original positive/negative and
real API tests -> first CI/Cloud/local parity. Do not feed C/Z sections into
the solid-rectangular calculator or change locked/old geometry. Both original
Batch B gates and A6 must close on the same source before item 3/deploy.
Prior AR1 first prerequisite had real isolated proof:PyNiteFEA3.2.1 passes12
analytic orientation/load cases and repeat/instability/unit-scale controls.
Not product adoption,an actual project design,or completion of AR1. See
single qualification receipt/RCA;do not substitute this for original gates.

Current item 2: limited source-bound member mechanics and saved readback
are implemented locally; frozen 40 PASS / 2 original Batch B FAIL, including
both real A6/A7/CAD API cases. No whole-roof approval or source-gap waiver.
CI inventory now includes whole member/storey/visibility/parking modules:
114 selector PASS and 50 selected actual PASS (overlap), not hosted CI.
Actual assembly/load/drainage/junction sources and both original gates
remain OPEN. No first deploy or item 3. Read integrity RCA
"BB02 Member Calculation Source Boundary" for exact RED/recovery evidence.

First make A6 and the two original Batch B/source gates genuinely usable.
Prove affected outputs locally, then send that exact commit/package to
required CI and first deploy; do not run the separate whole local audit as
a prerequisite, bypass CI, or mistake the first release for Goal closure.
Verify Cloud Documents generate/open/download and CAD parity with the local
package. Keep bathroom B1-B10 and previous references/requirements intact.
Show available section PDF with its existing document group. Then audit
all sheets/Ref80, cross-file values and PDF/A, fix findings, and deploy and
verify a second time before closing the Goal.

Release-1 progress: A6 source parity and real local Generate/Download
verified; grouped Documents exposes A6 under CAD Set. Batch B original
two cases remain RED; see integrity RCA "BB02 A6 Canonical Section PDF"
for the current blockers. No first deployment yet.

Do not begin item 3 until both prerequisites are verified on the same current
state, including A6 regression alongside Batch B. See "Batch B: Physical
Storey Junction" for the targeted contact fix and its remaining source gaps.

Supplied gutter and downstream ratings now checked across the entire
declared linked chain; see integrity RCA "BB02 Roof Conveyance Rating
Evidence". Missing real data and both original Batch B gates remain open.

Declared member-seat to column-head alignment now validated in the model
handoff, source map and saved-model reader. Latest combined local run:
91 PASS including A6, 2 original Batch B FAIL. Actual support, roof-edge
assembly and drainage inputs plus physical junctions remain open.
See integrity RCA "BB02 Declared Roof Bearing Geometry". No deploy or item 3.

Latest: exact frozen roof warning readback on ELEV and ROOF-PLAN; 97 local
PASS including A6, 2 original Batch B FAIL. Continue source work in item 2:
implicit whole-spec rectangular roof and count-derived eave, and preserve
actual wall/slab and missing engineer inputs. See "BB02 Frozen Roof Gap Readback".

Draft roof eave now uses the selected floor and actual exterior wall tops.
Real API A6/A7/CAD parity at +5.800 m verified; 12 scoped PASS, 2 original
Batch B FAIL. Proposed roof coverage by level and real engineer inputs
remain open. See "BB02 Source-Owned Roof Eave". No deploy or item 3.

Frozen storey coverage is now plotted in A-301 and paired A7. Real local
download proof: five exact zones, 1:75 A7 coverage, 1:100 A7 drainage,
A6 at 1:75. Latest 12 scoped PASS, 2 original Batch B FAIL. Native A-301
also exposed existing dimension ink crossing its two labels. Keep item
2 open for that, actual pitched zones and engineering source gaps; see
integrity RCA "BB02 Storey Roof Coverage Basis". No deploy or item 3.

A-301 final numeric fit repaired without moving its measure endpoints.
Exact local API ZIP AutoCAD print at 1:150: both numeric labels clear,
1.89 paper mm to their main lines. Latest 12 scoped PASS including A6/A7,
2 original Batch B FAIL. Continue actual pitched roof and source gaps in
item 2. See "BB02 A-301 Final Dimension Ink". No first deploy or item 3.

Declared irregular mono-pitch outlines now survive DB/API/CAD and A6/A7
at physical scale without bridging the recess. Declared irregular gables
now do too: same-source exact ridge measured in CAD and A7, A6/A7 1:75.
15 scoped PASS, both original Batch B FAIL. The default roof, multi-level
assembly and engineering input gaps are still open. See "BB02 Declared
Gable With a Recess". No first CI/deploy or item 3.

Version 2 declared drainage checks split catchments without counting area
twice. Exact A6/A7 1:75 and saved CAD/PDF readback, 53 scoped PASS and
both original Batch B FAIL. Multi-level roof surfaces, physical junctions
and actual engineered source data remain required; see "BB02 Declared
Split Catchments". No first CI/deploy or item 3.

## Authorized PDF/A Addition - 2026-11-14

Latest item 2: optional explicit per-storey roof declarations now generate
five actual source-bound surfaces in real DB/API/CAD/A6/A7, preserving the
editable parent. Coordination CAD A0/1:100; standalone PDFs retain measured
scale per cut. 17 scoped PASS (both API cases), 2 original Batch B FAIL;
1340 source inputs unchanged. Default Brief conversion, multi-level visible
linework and actual support/drainage/junction closure remain open. See
"BB02 Declared Storey Roof Surfaces". No first CI/deploy or item 3.

Latest material visibility: actual face-height ordering clips roof hatch
under higher faces without changing quantities or source contours.
5 scoped PASS including both actual API cases; original Batch B 2 FAIL.
Full hidden-edge/elevation coordination and structural/drainage source
closure remain open; see "BB02 Roof Plan Material Occlusion".

BB01: declared facade source and roof drainage PLAN geometry now exercised in
Batch B. A2/CAD architecture-only pairing 64 checks PASS, missing-source
notices preserved. Latest 6 scoped PASS / 2 original full quality FAIL.
BB02 structural/hydraulic evidence remains open; do not promote plan ink
to that evidence. Full suite, native, Ref80 and exact-SHA Cloud still open.

BB02 now validates supplied ratings and independently reads them back from
A-301, ROOF-PLAN and A7 at physical scale. See the integrity RCA,
"BB02 Hydraulic Drawing Readback". Real project ratings and roof structure
remain open. Run only affected checks while closing roots, then one full
release verification sequence.

BB02 member source: explicitly supplied member axes are checked and drawn in
A-301 and ROOF-PLAN at actual scale. See integrity RCA, "BB02 Roof Member
Source". Do not interpret axes as verified support or approval. Member
axes now project in finite CAD sections and as hidden references in paired
A-401/A2. See "BB02 Member Section And Elevation Projection". A6 PDF section
parity, project bearing evidence and Batch B remain open.


HU18-HU19:21/21 original CI03 Integration failures have scoped local repairs;
not a single rerun of the whole current suite. Parking original API target
now passes real CAD/A2 Generate and Download;2 API PASS127.21s,790 CAD truth
checks,6 DXFs 0 audit errors/fixes,4 elevation PDF pages. Open bay has source
owner/width/front host and no invented frame/swing. BatchB2 remains RED on
four elevations and roof plan (16.41s). Full current/Ref80/native/exact-SHA
CI/Cloud/live/PDF-A closure remains OPEN; no deploy. See HU19 integrity RCA.


USER EXECUTION POLICY2026-11-17:prioritize OPEN failures and focused change-
specific regression controls. Do not repeatedly rerun already stable unrelated
modules for every repair. Batch the remaining root fixes,then perform ONE full
current regression/CI/deploy/native/live closure sequence. This changes cadence,
NOT acceptance,scale/source/value/Ref80/PDF-A requirements or RED-first rules.
Do not label an old full run as proof for newly changed sources.

CURRENT HU14-HU17:20of original21CI03integration failures SCOPED repaired,
1OPEN(actual parking vehicle access). Initial source hallway+atomic revision
carry31affectedPASS;power crop complete source landing/paper32focusedPASS.
Original solar full API1PASS165.93s,4actual downloads/770CAD truth/parity/source
unchanged;6DXFs0audit-fix. Wet-core2API/setback2API pass with independently
proven original impossible sites retained as real negatives,not product lot
growth. Ruff9/Mypy5PASS,1333source/deps/HEAD unchanged then freeze ENDED;14owned
IDs0. Original parking/BatchB/source/Ref80/hosted E201/full/native/exact-SHA
Cloud/live/PDF-A OPEN. No new full/hosted/push/deploy/native/gallery;ONE full
closure after roots. Read integrity RCA HU14-HU17 for acceptance/exact logs.

PRIOR HU13:17of original21CI03integration failures SCOPED repaired,4then OPEN.
Original A-to-G1PASS314.33s now proves BOTH actual downloaded CADs and all5
semantic repeat pairs. Raw hashes remain different/validated;explicit snapshot
binding preserves physical semantics and exact legacy hash interpretation.
Current27focusedPASS includes source-map column/drainage negative controls;
11readerRED/7source-mapRED/selector1RED before fixes. Actual5DXFs0audit/fix,
891truth+17proof checks PASS.1332files/deps/HEAD verified then freeze ENDED,
Ruff7/Mypy2PASS. No new full/hosted/push/deploy/native/gallery. Remaining4
wet-core/solar,setback,parking and original BatchB/source/Ref80/hosted E201/
full/native/exact-SHA Cloud/live/PDF-A remain OPEN. ONE full closure after roots.
Read integrity RCA HU13;do not count overlapping scoped receipts as full green.

PRIOR HU09-HU12:16of original21CI03integration failures SCOPED repaired,
5OPEN. E101 paper capacity2RED->15focusedPASS;actual full CAD replay and891
truth checks PASS. A-to-G realAPI1FAIL322.83s reaches BOTH CAD generation and
fails semantic hash at devices.properties.lineage.design_basis_hash. HU13 MUST
map/validate exact source-run proof vs complete physical model BEFORE changing
semantic canonicalization;corrupt/foreign proofs and real geometry/value changes
must still reject/change hash. Do not rerun stable suites after each repair.
Remaining wet-core/solar,A-to-G,setback,parking plus BatchB/source/Ref80/hosted
E201/full/native/exact-SHA Cloud/live/PDF-A remain OPEN. Original price mutation
PASS retained;basic delivered4file/all5sanitary corruption controls PASS offline,
NOT last whole API PASS.1329files/deps/HEAD verified then freeze ENDED;
Ruff6/Mypy4PASS. No new full/hosted/push/deploy/native/gallery.

PRIOR HU06-HU08:15of original21CI03integration failures SCOPED repaired;
6remain OPEN. HU06 approved-profile/room polygon/Decimal oracle8PASS plus
original2API/selector3PASS128.99s through real Generate/Download. HU07 positive
Brief area repaired only in test input;original2API still physical-layout FAIL.
HU08 actual migration/refusal2PASS14.61s retains ALL electrical fields;owned
temporary DB removed,old roomless facts untouched.1324files/deps/HEAD verified
then freeze ENDED,Ruff9PASS. No new full/CI/push/deploy/native/gallery.
Next acceptance:independent infeasibility proof before any fixture/outcome
changes;retain positive workflow coverage and user geometry. Close remaining
6original cases/BatchB/source/Ref80 and replace existing core-generator
observational monkeypatch with real artifact/lineage readback preserving all
assertions. Then ONE full current/raw/native/exact-SHA CI/Cloud/live/PDF-A
closure. Read integrity RCA HU06-HU08 for exact receipts;Goal ACTIVE.

HU04 frontage subtask SCOPED repaired:actual access-containing road normal
drives CAD/PDF north,facade role/bearing and package WCS. Original4API PASS
32.43s after6genuine source/WCS/ambiguity/CI RED;34focused controls and actual
full6DXFs/model/frontage truth/0audit-fix pass. No source coordinate/value/scale
change. A1/A2/X3 orientation/PDF-A2b proof only,not full document correctness.
HU05 discovered A1 scale-bar defect(100mm fixed at all scales):7RED/1control
PASS,then8controls PASS;final actual A1 both floor rulers/PDF-A1PASS5.42s.
Read integrity RCA for precise receipts and own invalid setup classification.
Together with prior8scoped closures,this is12of old21;9old cases remain OPEN.
Final1321files/deps/HEAD unchanged then freeze ENDED,all executions terminal.
New work LOCAL/HEAD c26b508,no new full/CI/push/deploy/native/gallery. Next keep
closing9old cases/BatchB/source/Ref80;adapt raw regression comparisons to the
independently correct shared frame,never whitelist arbitrary geometry changes.
ONE full current/native/exact-SHA Cloud/live/PDF-A closure after remaining roots;
all original source/scale/value/Ref80 scope unchanged,Goal ACTIVE.

CI03 execution2026-11-17:c26b508 normal branch push;actual Required43957604301
FAIL/PR merge0214d1b0;CAD43957610907 exact branch CANCELLED after25m job limits.
COMPLETEsemantic1754PASS2originalBatchBFAIL;COMPLETEintegration117PASS21FAIL,
correct JSON/JUnit uploads. Unit7/8:2103PASS32setupERROR/missing304nodes;CAD4/8
2122PASS/API1/4:18PASS incomplete. No full acceptance. Current E20164s A*
path_expansion remains;do not infer closure from RT01 local or old joint
microprofile. All28receipts source/deps agree;1317local files/HEAD unchanged,
freeze ENDED before checkpoints. RCA/profile exact failing stage before more
engine edits;repair stale integration helpers without excluding actual stair/
dynamic sanitary sheets. Physical counter/vehicle failures remain separate.
No budget/scale/clearance/value/assertion relaxation,CD/main/native/gallery.
Original source/Ref80/full/exact-SHA Cloud/live/PDF-A remain,Goal ACTIVE.

RT01 execution2026-11-17:retain original64s/3800000state/source/scale/clearance
contracts. Actual hint predicate/duplicate interval work2RED before pure exact
pruning+bounded2048entry immutable interval cache. Same319hint output hash;
whole10modules588PASS715.49s,cold original replay1PASS(overlap),real PG/API4
PASS530.18s,independent cold22DXFs0audit/fix/all room/wall/opening/device fields
exact/owned projects0. Raw5DXFs+3proofs fresh BYTErepeat,not wholeZIP or native.
Ruff5/Mypy254/ActionlintPASS;1317unchanged then freeze ENDED before checkpoints.
OriginalBatchB2FAIL21.34s/refreshed matrixFAIL remain. Push coherent CI02+RT01
candidate on existing branch for actual full hosted diagnostics,no CD/main.
All22integration/BB01-03/source/Ref80/full/native/exact-SHA Cloud/live and PDF-A
scope unchanged. Previous interruption from stale pause handling is INCOMPLETE,
not engineeringRED/PASS;entire cold retry above completed after active resume.

CI02 diagnostic2026-11-17:keep whole8group integration and complete receipt
audit;normal PR115branch push36ff87ee produced actual CI43900405927/CAD
43900454449FAIL,CD skipped. API72PASS exact branch;other full lanes remain
FAIL (unit12routing setupERROR,semantic/CAD shared legacy capture helper
failures plus BatchB2). Integration8logs116PASS22FAIL and missing receipts:
fix root-relative workflow output,not runner semantics. Legacy RoofPlane
helper must retain ALL original fields plus ONLY absent optional-null ID/
layout keys;fixture unchanged,explicit layouts retained. After2RED1PASS,
whole6affected modules262PASS916.27s;actual workflow-style collect writes
correct JSON/XML,138collected17assigned0events,NOT integration PASS. Freeze
1317unchanged then ENDED;Actionlint/RuffPASS. CI02 local only;next close real
64s routing and all22integration roots mapped in integrity RCA,then current
full/native/exact-SHA CI/deploy/Cloud/live. Ref80/source/scale/value/anti-cheat/
PDF-A and all original scope unchanged. No new gallery or production redesign.

NEWEST BB02B scoped shared-consumer closure2026-11-16:preserve explicit roof
layout/sourceID through JSON/DB PDF adapters;A7 plots same actual mm gutter/
flow/outlet geometry and diameters as CAD. Reject competing legacy source
before conversion;never infer hydraulic sizing or clear engineering gaps.
447affectedPASS/current stronger reader+CI115PASS(overlap)/real owned-input
API1PASS;actual2pageA7/PDF-A2b1.30.4/saved CAD truth/owned0;no-layout complete
text/vector/page-bounds exact. Final1317unchanged then freeze ENDED,Ruff9/
Mypy254PASS. Original BatchB2FAIL16.20s/25row qualityFAIL remain;full BB01/
BB02-BB03/source/Ref80/current whole/native/exact-SHA CI/Cloud gates unchanged.
No new commit/push/deploy or gallery/native replacement. Read integrity RCA BB02B.

NEWEST C2 authorized NEW-run source proposal SCOPED LOCAL closure2026-11-16:
private AI/preliminary/unprotected walls end at actual next FFL minus slab
thickness ONLY under complete net slab coverage. Preserve old/locked/structural
walls,stair voids/setbacks,all XY/openings and actual editable DB source.
Rebuild dependent profiles and recalculate existing outputs from one snapshot;
disclose per-wall before/after and gross source-segment side areas,not masonry
BOQ/structural approval. Reader must recompute and reject source/quantity drift.
API1RED/loader1RED/reader+CI4RED ->whole affected280PASS/API2PASS/cold6DXFs/
44wall sources exact/owned0. Each actual case6walls2.8->2.85m and18preserved,
delta0.930000m2. Freeze1314unchanged then ENDED;Ruff9/Mypy254PASS. Complete
PRE-C2 unit2400PASS audited,not post-C2 full green. Original BatchB2FAIL
18.63s remain;original source/Ref80/all-current/native/exact-SHA CI/Cloud
acceptance unchanged. Whole new source module/full real API file registered;
not hosted proof. No commit/push/deploy. Read integrity RCA C2 current execution.

NEWEST BB02A/RH01:read integrity RCA Latest Roof Source Closure2026-11-16.
Explicit mm roof drainage PLAN source/consumer/source-map/per-instance saved
DXF reader after genuine REDs. Keep all hydraulic/structural gaps;no guessed
positions,diameters,capacity or sections. Real roof floor_id/null transport
repaired after original2RED;nonnull FK validated and null compatibility/real
FK hash behavior proved after additional REDs. Whole affected322PASS128.34s;
real PG/API3PASS153.47s/cold6DXFs0fixes/6roof projections/18visible gaps/owned0.
Roof-host module/API2cases added after2CI REDs,not hosted execution. Source
freeze7bdef118...1312unchanged then ENDED;Ruff/Mypy253PASS. Original BatchB
2FAIL16.92s/fresh25row matrixFAIL remain. BB01/full BB02-BB03/source/Ref80/full
current/native/exact-SHA CI/Cloud still mandatory. Goal ACTIVE,no push/deploy.
Next BB02:real structural/hydraulic source and shared PDF/legacy-consumer
reconciliation;PLAN geometry support alone must not clear engineering gaps.

Earlier FR06/07:complete unit2351audited2349PASS2FAIL/7053phases,0ERROR/SKIP/XFAIL.
Independent historical150/2000mm wall omissions and real restoration controls
justify only their exact failed-check obligations;archives remain FAIL/unchanged.
Helper1RED before repair;whole affected178PASS347.64s;fresh real one-floor
API1PASS153.27s/cold5DXFs0fixes/2wet views/owned0. Actual hosted timeout10/15m
annotations led to2RED then bounded30m job ceilings(not routing budgets);
missing CAD-module2RED before whole spatial-basis registration. Source freeze
349c7eb0...1311unchanged then ENDED;Ruff/Mypy252/ActionlintPASS. Current unit
2354COLLECTED ONLY,not whole-green. Original whole local/BB01-03/source/Ref80/
native/exact-SHA CI/Cloud gates remain. No commit/push/deploy or Goal closure.
Read integrity RCA FR06/07;retain old2351FAIL and do not mix source fingerprints.

RR03H newest2026-11-16:whole110PASS458.77s,0FAIL/ERROR/SKIP. Original raw
replay proves all5DXFs and real second-generation BYTErepeat;3historical source
proofs remain exact. Floor2139/A2541/E6588/P2584/S482retained records all compare
after only independently bounded migrations;all16floor mutations reject.
Source-note/style additions,NTS-only bar removals,source/paper/port/scale/
owner/font/CLASS tags remain checked. No production or immutable fixture edit
for H. Cold5DXFs/550owners0fixes/8fresh files exact;762producer files/dependencies
matched across independent generations. Freeze d0c2f400...1311unchanged then
ENDED,Ruff/Mypy252PASS. Prior93FAIL is historical,not a current open raw issue.
Keep standalone A2/NTS finalization AFTER raw-source capture,2.5paper-mm text,
3mm actual-glyph band,NTS-only bay isolation and adaptiveACI7 on both backgrounds.
Original8CAD FAILs now all have scoped repairs,not whole-suite acceptance.
Next source/BatchB/Ref80/full/native/exact-SHA CI/Cloud. No commit/deploy yet;
preserve the original Goal,PDF/A scope and business/human-edit deferrals.

RR01-03 current2026-11-16:original strict replay stillFAIL atA-ARCH. Historical
expected-only ATTRIBowner repair after5RED,8controlsPASS;wholeunit27PASS1FAIL,
adjacent paper2PASS on explicit localDB retry. Cold550rawowners/5DXFs0fixes;
P2584/S482raw groups exact after independently bounded historical repairs.
5DXFs+3source proof bytes match independent fresh generations;6roof source
views and12circuit/38symbol/37connection/9SLDnote readback pass. A/E/floor full
changed-tag migration/source/scale remains required;no current-owner waiver,
immutable archive replacement,full/native/CI/Cloud claim. Read RR RCA/receipts.

EL01-03:old3RED then whole related89PASS(actual1P/3P CAD+XLSX source/math,
full headers and real serialized mutations),no production guard changes.
PD01-03 SCOPED LOCAL2026-11-16:whole11modules126PASS723s,actualE3rooms/devices/
paper/embeddedglyphs at1:50 and floorPDF1:75against same-runCADsource;real
wrong-scale/missing-vector negatives and same-source smaller-sheet capacity.
General A0-A4format guard fixed after4RED;no production PDF/value changes.
Cold BOTH downloaded PDFs4pages PDF-A2b1.30.4PASS,4PNGs visually checked,
owned projects0,Ruff6PASS. Freeze8e746e25...1307unchanged then ENDED.
Independent oldsemantic25now23scopedPASS/2BatchBroof unresolved;220unexecuted
not proven. Raw replay/BatchB/source/Ref80/full/native/CI/Cloud remain OPEN.
Never waive physical scale or infer correctness from export metadata alone.

LC01/02:legacy room identity fixtures completed after2actualRED,whole24PASS;
complete source dimensions/actual PDF label-stroke-scale/removal negative,
no swallowed parser errors. Oldsemantic25FAIL has18scopedPASS/7oldunresolved,
220old unexecuted;not whole regression or waiver. LC03full/actual workbook/
source/Ref80/native/exact-SHA CI/Cloud remains required. Read current RCA.

EngineerZIP409:EZ01RCA identified9fixture statuses lost at _normalise_fixtures;
EZ02actual3RED before declared-row-status fallback,whole related116PASS.
Both original ZIP API cases1PASS each and cold50entries/32CADpayloads/6DXFs/
8XLSX/8PDF-A2b PASS,owned projects0. Keep100percent/missing-source rejection.
EZ03full registered Brief/source/parity/native/exact-SHA CI/Cloud remains OPEN.
See current integrity RCA;no source/number/geometry/default backfill or waiver.

BatchB dependency clarification2026-11-15:read current integrity RCA section
"BatchB Engine Capability Dependency". BB01complete floor/storey/fascia/
opening source;BB02typed structural/drainage inputs consumed by solved-roof
engine/schema/export/renderer/readers;BB03complete-source positives and real
missing/wrong-source negatives. All remain required. The solved-roof drawing
path currently emits structural/drainage NEEDS_DATA unconditionally;do not
delete gaps,switch renderer paths or weaken two full PASS assertions to hide it.
Follow the user's authorized dependency-wise RCA/RED repair order. A full
baseline may be interrupted by host shutdown;after verifying termination,
source/dependencies and partial execution receipts,bounded fixes with genuine
RED may proceed. A new complete regression remains mandatory before release;
diagnostic CI is not release/native/Cloud acceptance. Goal remains ACTIVE.

Full-run followup2026-11-15(Current integrity RCA has actual logs/coordinates):
Current evidence:FR01/FR02 SCOPED LOCAL PASS(809/95/API2+cold),not full/native
closure. Ceiling negative43PASS preserves all5roof gaps;strict raw replay
FR03still OPEN. Seven original8CAD failures have scoped reruns. FR04current
whole/semantic/unit/API/native/exact-SHA CI/Cloud remains OPEN after two actual
host shutdowns. Source/schema/Ref80/EngineerZIP409RCA are not waived.
- [ ] FR01:P702final wall context and dimension framing must converge together;
  actual0/90degree sources retain every wall/opening and original measurements,
  1:25scale,readable2.5mmtext,zero final numeral/wall collisions;wall-deletion
  negative remains RED. No missing context accepted to make framing easy.
- [ ] FR02:reproduce all4solar/CT SLDvariants;distinguish declared blank MText
  columns from actual glyph ink. Require real glyph/wire collision negatives,
  source/port/numeric parity and paper readability,not panel-specific waivers.
- [ ] FR03:inventory all immutable historical replay differences and ceiling-
  finish scorecard differences;preserve every legitimate missing-source gap,
  raw owner/block/layout/value invariant and fresh-repeat determinism. No
  replacing archived evidence or blanket metadata/geometry normalization.
- [ ] FR04:complete every registered local lane after host shutdown interrupted
  CAD7/8;validate unchanged1305file/dependency source first,reuse only terminal
  receipts at original paths. Independent complete/disjoint per-phase/JUnit
  audit must reject missing/duplicate receipts. FAIL stays FAIL. Exact-SHA
  hosted/deployed browser/native gates follow actual local repair/regression.

User explicitly includes PDF/A in this Goal. This is a targeted exception to
business-document deferral, not a redesign/pricing or human-CAD-editing task.
Contract/RCA:src/docs/outputs/PHASE28I_SLD_PDF_RED_20261018.md,
"PDF/A Scope, Baseline And Closure Contract - 2026-11-14" (PA01-PA07).

- [x] Independently validate real API-downloaded SLD.pdf with pinned veraPDF
  1.30.4/PDF-A2b:exit1,3failed rules/2144checks;retain exact original bytes.
- [x] PA01 LOCAL: inventory20PDF types:15registry,3engineer review outputs,
  CADassumptions and ZIPcover;all source serializer paths inventoried. Actual
  Cloud/single-batch/role-isolated execution remains PA06-PA07.
- [ ] PA01 execution: prove actual PDF formats across registry, single/batch export,
  artifact orchestrator and engineer review packs; no hidden export-path omission.
- [x] PA02-PA03 LOCAL: replace PDF/A placeholder with real RED, implement one shared
  archival path after RCA, preserving source values, vectors, page geometry,
  readable fonts, links and metadata lineage. No metadata-only compliance claim.
- [x] PA04-PA05 LOCAL: independent full validator and negative controls plus actual
  multipage/Thai/1P/3P content/render/scale/readability regression, no mocks/skips.
- [ ] PA06-PA07: same pinned profile on exact-SHA CI and real Cloud/browser
  downloaded bytes, zero missing inventory; bounded existing evidence transport.

Target PDF/A-2b, not PDF/A-2u/PDF-UA or engineering approval. All original CAD,
numeric/source/full/native/live gates stay. Baseline is FAIL; Goal ACTIVE.

Current final-crop source checkpoint2026-11-15:Goal ACTIVE;release FAIL_RELEASE_NOT_READY.
RCA:src/docs/outputs/PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md.
All3historical wall/opening placeholders are now real source-to-ink tests:
21A/E/P/floor views(11cropped),10full closed material-region views,all source
wall/opening IDs,thickness/apertures/geometry/XDATA and25real ink mutations.
Initial150PASS286.74s before final-crop production repair is historical.

New actual API1PASS1FAIL exposed P703missing600mm:final dimension framing
moved crop25mm beyond the source selector. Exact captured-input RED1FAIL88.52s,
then runtime-reader deletion RED1PASS1FAIL97.03s preceded both bounded repairs.
Final context imports only real newly relevant walls/hatches/complete joinery;
Source positions,scale,numbers,budgets and geometric PASS criteria stay intact.
Runtime truth also checks final crop;malformed final bounds fail closed.

Whole related890unique cases:887PASS3FAIL427.23s,0ERROR/SKIP. All new source/
crop/runtime controls pass. Three stale non-power-A3 expectations hit the
previously authorized E601A2/NTS contract;unchanged contract SHA was proved.
Exact test-only correction3PASS5.16s;do NOT relabel the old890run green or
call these separate results a current full regression.

Fresh actual1P/3PAPI2PASS361.74s,exit0;independent saved-byte cold audit PASS:
each18circuits/4disciplines/41sheets/32payloads/6raw-DXF roundtrips and21/10/21
plan-source views. Same downloaded SLDs validate pinned veraPDF1.30.4/2b
DIRECTLY in API tests and cold audit. Source/CAD/PDF/ports/metadata/frontend
reader agree;owned projects0. No native/browser/Cloud acceptance claimed.
Receipts:scratch/phase28i-wet-final-context-{final.xml,sld-policy-fixed.xml,
api-current.xml,api-cold.json}. Frozen1305files SHA256
bafeca61251758a78493905dbd73084cab53e13f21fec3aa45a3c2035512f17e
verified unchanged through API/cold audits. Runtime/deps identical to890run;
only2test files changed. Freeze ENDED before checkpoints;all owned jobs terminal.
Mypy252/Ruff PASS. Actual failed input is one pinned regression fixture.

Old BatchB20PASS2FAIL remains OPEN:complete declared source is still required;
do not invent source,erase gaps or narrow full PASS assertions.
DI03-DI06 have bounded LOCAL/API evidence,not native/Cloud/Ref80 closure.
Original source/Ref80/current full regression/fresh native/exact-SHA hosted/
Cloud/live and hydraulic/catalog safety remain OPEN. No commit/push/deploy.
Business redesign/pricing/human CADediting remain deferred;counts overlap.

- [x] LOCAL nominal Main/Branch/Riser source/evidence/model/PDF parity.
- [x] Actual local API5 and CAD-SLD1P/3P2;independent saved-file readback.
- [x] Pinned validator in7jobs;whole source/role/evidence lane inventory.
- [ ] Full/current native/exact-SHA hosted/deployed Cloud/browser acceptance.
- [ ] Hydraulic/catalog/pressure/velocity/final pump-selection safety.
These bounded completions do not close the entire R16-PUMP-2/Goal.

Integrity continuation:DI01-DI06 in
src/docs/outputs/PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md.
All6historical requirements remain active;first repair missing whole-payload
ZIP inventory after actual RED,then promote actual BOQ/formula/units/totals.
Keep all-DXF round trip/two-face walls/closed source wall envelope/opening
lineage and placement explicitly OPEN until real independent proof exists.
No fake block requirement,bbox substitute,skip suppression or source mutation.

Historical intermediate execution follows (not the current failure inventory):

Execution update:15actual producer gate replaces the PDF/A skip;shared
archival serialization wired explicitly across15PDFproducers,review generators
and CADassumptions. Main matrix12PDFPASS3FAIL(A7notes/PUMPledger/SLDlong token).
5real preservation/missing-metadata/ICC/font controlsPASS;adjacent174PASS6FAIL
needs source-fixture RCA. PA01-PA07 are NOT collectively closed:role/assumption
font validation,remaining roots,all6other placeholders,full/native/hosted/live
remain. Roof cold-source datum now locally closed after2RED/48PASS and actual
current1P/3Pdownload readback,not a source/Ref80/native/Cloud approval.

## Current Full Regression Verification - 2026-11-13

- [x] Push0b52877and run actual hosted8CAD/4API:3728PASS16FAIL/68APIpassed
  calls;independent dependency aggregation correctly FAILS. Required CI also
  FAILs,not deploy. Diagnose all16outcomes and preserve actual logs/receipts.
- [x] Followup RCA/3genuine CI-routing RED ->318boundedPASS;CI-ORMmypy249,
  Ruff/actionlintPASS. Keep exact inventory and use8way whole unit/semantic,
  not timeout suppression;include2missing DWS readers,actual requirements and
  1e-9model-mm-only arithmetic equality. Original engineering rules unchanged.
- [x] Actual0b1P/3PAPI/native41/cold41/RCP18each;vault41updated IN PLACE.
- [x] Prove archived-facade root with actual3.12RED2FAIL/6controls:1ULP float
  sum/hash drift. Preserve v1ordered fold across4sum sites,strict validators
  unchanged. Both runtimes8PASS;whole roof/arch/source repeat/CI301PASS.
- [ ] Confirm runtime correction and hosted dependency identity on fresh full
  exact-SHA Required/CAD/Cloud/UI. No accepted extra negative or hash waiver.

- [x] Actual native E601header overlap RCA and genuine multiscale RED before
  measured final-font disclosure band repair;bounded final48PASS55.63s,
  mypy249PASS. Preserve prior negative,do not call new native PASS yet.
- [x] Real Node workbook-consumer dependencies for the4API-owning hosted
  shards;missing dependency wiring had genuine RED before repair.

- [x] New CAD/web SLDcontent contract:actual same-run CAD/PDF1P/3P2PASS,
  shared source warnings after4RED,surrounding174PASS,coldfile pairsPASS;
  no model-hash-only acceptance. CAD E601+E602versus PDFdiagram+detail.
- [x] Real-browser SLD/CADGenerate/Preview/Download guard+final file-content
  reader wired after1RED;CI/golden288PASS. --list is collection ONLY.
- [ ] New native after CADwarning note,expanded hosted/exact-SHA Cloud/UI
  execution. Prior galleries/native below precede this newest note change.

- [x] All8CAD3704PASS11112events and all4API61PASS183events,independent complete/
  disjoint/source/dependency/JUnit audits and terminal exit0 at607d748d... .
- [x] Verify Windows reboot14:48:33+07/old handles missing/source unchanged;
  partial API2not counted. Recovery15196/API2launcher18692verifiedlive.
- [x] Complete unchanged-harness API2-4serial recovery,same existing isolated
  DB/no reset,retained CAD/API1byte hashes and interrupted log;then whole API
  independent audit/finalsource check. That SOURCE FREEZE ENDED before PDF edits.
- [x] Fresh actual607CAD native41/cold41/RCP18,8AUDIT0/0,12font releases;
  vault41images updated in place with exact hashes/comments preserved.
- [x] Historical SLD PDF/solar display RCA and genuine RED;readable principal/
  17cell fields,real bus contacts,source warnings,measured wrapping/pagination.
  Whole25PASS/API7PASS;not new full or Cloud acceptance.
- [x] Missing canary-coverage1RED before existing shard registration extension.
- [x] Surrounding229PASS,canary/golden287PASS,final actual PDFAPI5PASS,
  paper-space6solar-state controls,mypy249/RuffPASS. Real local3Psource replay
  truth/native41/cold41/RCP18PASS;not a new persisted API export.
- [ ] Coherent source snapshot/expanded8CAD/4APIhosted diagnostic after PDF
  edits;fresh expanded local whole is not inferred from old607results.
  Per-instance Ref80/9source sheets/exact-SHA required CI/Cloud remain.
Current packet owns liveness;old3644/31020notes below are historical.

Current source607d748d...:batch228PASS/golden-CI286PASS/separate newZIPfont
readerPASS,scoped only. Fresh full supervisor3644/runner27592verifiedlive,
3704CADinventory(collection-only notPASS),8CAD/4API at scratch/phase28i-current-full.
SOURCE FREEZE ACTIVE until both complete audits/finalsame-source check.
Do not edit runtime/tests/AGENTS/CI/deps/HEAD meanwhile. Current packet owns
actual liveness/results;older source/PIDchecklists below are historical.

- [x] Complete baseline/independent audits/finalsame-source4a4bfd92...check:
  CAD3683PASS7FAIL/API61PASS,0error/skip/xfail. Old execution freeze ENDED.
- [x] Group7failures by proved historical foundation(6)/empty legacy DTO(1)
  roots;preserve immutable negatives and exact other comparisons.
- [x] Actual source-label2RED1.85s BEFORE group/name producer repair.
- [ ] Consolidated8whole-module execution/source recheck atc8b8f339...,
  then fresh registered full/native/exact-SHA CI/deploy/Cloud/live acceptance.
Current packet owns latest status. No extra backups/galleries or cosmetic scope.
The old live-PID checklist below is historical,not current process evidence.

Current V2supervisor30844/runner3444live;CADworkers23268/29996/2084/30016
executing,3690CADinventory from collection-only baseline. Source4a4bfd92...
freeze ACTIVE until both terminal audits/finalsame-source check. Initial3432
attempt failed before pytest due launcher absolute-vs-relative path mismatch;
raw failure retained. Onlynew scratchlauncherfixed,freshfoundation-full-v2root.

- [x] Revalidate canonical source4a4bfd92...and HEAD611abe5a...,agent BM25fresh.
- [x] Verify old index-refresh handle missing/no process;do not restart blindly.
- [x] Start existing isolated local PG55439without reset;verify listener5892.
- [x] Verify WMIhidden supervisor3432live,official8CAD/4APIgroups,fresh evidence
  root scratch/phase28i-foundation-full-20261113;no reused results/core mocks.
- [ ] Both suites terminal,complete independent inventory/JUnit/source/dependency
  audits and finalsame-source check. SOURCE FREEZE ACTIVE until then.
- [ ] Original source/per-instance Ref80/exact-SHA CI/deploy/Cloud/live acceptance.
Current packet owns actual statuses;PIDparagraph is not liveness by itself.

## Authorized New-Run Foundation Alignment - 2026-11-07

Read outputs/PHASE28I_FOUNDATION_SOURCE_ALIGNMENT_RCA_20261107.md.
User explicitly approves same-source preliminary foundation repair for NEW
runs only:actual unique footing support IDs,one civil profile/soil basis,
resize only unlocked AI preliminary geometry before freeze,disclose assumptions
and recompute quantities. Preserve protected and old frozen data/formulas.
- [x] Source origin RCA and genuine2Unit+realAPI1RED111.41s,exit1.
- [x] Source-corner DXF repair and independent spatial truth rejection of old
  actual600mm-shifted contours;actual labels/IDs/geometry checked.
- [x] Red-first count/bearing/sizing/quantity tests and versioned implementation.
  Genuine precision2RED also preceded stricter v3evidence;raw HVAC source value
  preserved for NEW policy,legacyv1/v2unchanged. Snapshot assigned only after
  coordination so ORM persists the actual source. Current4a4bfd92...surrounding
  982PASS252.53s/mypy249/RuffPASS,actual API ZIP357dd363...native41/cold41/RCP18
  PASS,8AUDIT0/0,12fonts restored. Four printed footing sizes independently
  verified at1:100. All owned processes terminal;execution freeze ENDED.
  S101still preliminary footprint graphics,not complete structural detailing.
- [ ] Full/current native/Ref80/exact-SHA CI/Cloud/live;not engineer signoff.
No approval inferred for pending catalog/road source decisions. Goal ACTIVE.

## Current C1 Source Transport Gate - 2026-11-07

- [x] Actual immutable-source Unit and real Brief/Run/PG API2RED13.99s before
  mapper/schema repair;no fake coordinates or mocked core.
- [x] After transport1UnitPASS,spatial7FAIL2PASS4.47s before validator edits;
  existing actual geometry falsely missing and6corruptions not rejected.
- [x] First10PASS;surrounding267PASS1FAIL retained actual legacy public-hash
  regression;new+old2RED before fixing ONLYempty extension. Fresh surrounding-
  fixed269PASS200.98s,0error/skip;Ruff/backend mypy248PASS. Actual API ZIP903d...
  contains4columns/4source entries,0false missing-column warnings. Source5c782bb2...
  not a full sharded/source-before-after/native/Cloud audit. Typed transport/
  whole XYcontainment is not bearing/Zapproval. Legacy missing-source explicit.
- [ ] Fresh full/current native/Ref80/exact-SHA hosted/Cloud/live acceptance.
  Old1f5CAD3652/API61/native41is historical after C1source changes.

Read current packet and REMAINING_SOURCE_TRANSPORT RCA. Goal ACTIVE.

## Current Integer-Key Verification Gate - 2026-11-07

Authority:current E201INDEX_AND_METADATA packet and routing RCA in src/docs/outputs.
- [x] Actual new633313af...input profiling separates176rail/29joint queries;
  profiling affects wall time,not unobserved throughput acceptance. No eviction
  at maximum61229/100000cache;actual redundant float-key work identified.
- [x] Portable actual query/source/API400 fixture+same hosted-lane registration;
  corrected genuine5RED13.21s before integer-key repair,no fabricated geometry.
- [x] Scoped6PASS,unchanged routes/states/predicates/budgets;unprofiled public-
  router A/B5round~9.68percent lowercomponentCPU,not whole-sheet acceptance.
- [x] Current full API61PASS/183events,0error/skip/xfail;independent exact
  inventory/JUnit/source/dependency/revision auditPASS exit0,integer-full-api root.
- [x] Full CAD3652PASS/10956events,0FAIL/ERROR/SKIP/XFAIL;independent complete/
  disjoint/JUnit/source/dependency/HEAD auditPASS exit0. Same-source durable-v2
  recovery runs whole5-8,copies SHA-bound1-4;old incomplete logs preserved.
  Full-suite freeze ENDED after both terminal audits and final1f5aece3...check.
- [x] Current full APIdeadline cases PASS under original64s/3.8M/ink/source/
  scale rules;not an all-hardware or universal input latency guarantee.
- [x] Current actual ZIPf1552fb8...nativev2TERMINAL exit0:41A9/E17/P13/S2pages,
  cold41/RCP18PASS,8AUDIT0/0,12fonts restored exact file/registry. Final1f5aece3...
  unchanged;observation freeze ENDED. Fresh41gallery/Latest index with old bytes/
  comments preserved. Actual E201/A401/E602/P701/P702visually inspected.
- [ ] All-source/all-instance Ref80/exact-SHA CI/Cloud/live OPEN. E602longUUID
  and actual source gaps are not approved by native readback. Do not rebind old
  d297native41to current code.
- [ ] RCAfollowup:PHASE28I_REMAINING_SOURCE_TRANSPORT_RCA_20261107.md. Actual
  current ZIPf1552fb8...still9source-gap scorecards. Preserve actual4column UUID/
  floor/XY/provenance through schema+export+validation after genuine RED;
  do not invent50mmwall/slab infill or21missing opening section-depth profiles.
  Keep original source/legacy/quantity/full/native/Cloud obligations.

No label numbering/source mutation in this repair. Goal ACTIVE,deferred scopes
unchanged,no commit/push/deploy/external reviewers. Earlier checkpoints historical.

## Current Complete Endpoint Gate / Original Scope Retained - 2026-11-07

Read src/docs/outputs/PHASE28I_E201_INDEX_AND_METADATA_REVIEW_PACKET_20261107.md.
- [x] Genuine actual-path RED1FAIL before equivalent endpoint ordering repair;
  exact path/states/geometry retained,129763->377sort operations,not a proved
  whole-sheet speedup. Original64s/3.8M/ink/source/scale rules retained.
- [x] Fresh full8registered CAD execution3647PASS/10941actual events;independent
  complete/disjoint/JUnit/source/dependency/HEAD audit PASS,exit0.
- [x] Fresh full4serial API execution61cases/183events;independent audit keeps
  FAIL(exit1),60PASS1FAIL,0error/skip/xfail. This task records complete execution,
  NOT successful API acceptance. Source d297d2e9...unchanged;freeze ENDED after
  both terminal audits and final source check. Two fresh CADrepeats PASS.
- [x] Actual current NEW-floor API ZIP756b2494...native41/cold41/RCP18PASS,
  8AUDIT0/0,12fonts restored;new41image gallery/Latest index with old comments
  preserved. Native proof belongs to exporteffa919f...,not failedcanonical.
- [ ] Close actual canonical-basic E201deadline:owner41/candidate_conflicts,
  1020030states/64.000s. Meter ACTUAL admission/static/joint work;no time/state
  budget increase,case-specific labels,source edits or evidence-only green.
- [ ] Keep real59device/32ordinal comparison as an RCA clue:UUIDordering
  dependency is confirmed,sole deadline cause is NOT. Do not alter existing
  labels;general builder behavior changes need actual RED/controls first.
- [ ] Original9source-gap scorecards/all-instance Ref80/exact-SHA CI/deploy/
  Cloud/live parity;no parser/native-only full Goal PASS.

Approved floors remain NEW-run-only/disclosed/from actual source minus stair
voids with quantities recalculated;old snapshots untouched. Goal ACTIVE.
Business correctness/human editing DEFERRED;Snapshot UI PLAN ONLY.No deployment.
Earlier dated checkpoints below are historical,not current running processes.

## Current Endpoint Work Gate - 2026-11-07

Read src/docs/outputs/PHASE28I_E201_INDEX_AND_METADATA_REVIEW_PACKET_20261107.md
and routing/class-order RCAs. Original Goal/acceptance not reduced.
- [x] Indexed owner ink/conflict-mask/class-order general repair after RED.
- [x] Complete registered42e4ae54source full execution/audit:CAD3645PASS1FAIL,
  API60PASS1FAIL;all original failures retained,not full acceptance.
- [x] Actual formerly failing canonical API export and39native/cold/RCP26
  proof published separately;not either remaining failed source context.
- [x] Actual static path endpoint redundant-work RED1FAIL before minimal
  equivalent-ordering repair;first1PASS with exact route/states/geometry.
- [ ] Fresh endpoint full8CAD/4serial API executions and independent audits,
  currently source-frozen d297d2e9...;do not edit source/tests/CI/deps mid-run.
- [ ] Stable whole-sheet deadline closure under original64s/3.8Mbudget.
- [ ] Current native/source/each-instance Ref80/exact-SHA CI/Cloud/live gates.

Disclosed preliminary floors remain NEW-run-only,not legacy backfill.
Business correctness/human editing DEFERRED;Snapshot Files UI PLAN ONLY.
Goal ACTIVE,no push/deploy/external reviewers. Historical checkpoints below.

## Current Final Ink Checkpoint - 2026-11-07

Read src/docs/outputs/PHASE28I_WET_FINAL_INK_REVIEW_PACKET_20261107.md.
- [x] Source-bound genuine P702capacity RED before shared numeric-lane repair.
- [x] Whole normal producer/font/pitch/capacity32PASS96events,independent audit.
- [x] Exact source/model/JUnit binding;semantic regression native42/cold42/
  RCP32PASS,8AUDIT0/0,12fonts restored;42real images in separate vault note.
- [ ] Fresh full8CAD/4serial API execution/audits;source freeze until terminal.
- [ ] E201intermittent64s RCA/RED/general repair under original budget,not a
  success-only replay or cap/scale/source/ink waiver.
- [ ] Original source gaps/all-instance Ref80/exact-SHA CI/Cloud/live.

Prior full baseline3613PASS8FAIL/API60PASS1FAIL retained;not current PASS.
Initial missing-DB CAD setup launch stopped and kept,separate fresh DB run.
Semantic regression gallery is not the primary new-floor source,new API export
or Cloud. Goal ACTIVE;deferred scopes/standards unchanged,no deployment.

## Shared Door Current Checkpoint - 2026-11-06

Read src/docs/outputs/PHASE28I_WET_SHARED_DOOR_REVIEW_PACKET_20261106.md.
- [x] Actual selector RED3FAIL2PASS and independent-reader RED1 before repair.
- [x] Complete source-connected doors/crop/paper,without changing geometry,
  scale or foreign fixture containment;25local controls and whole normal10PASS.
- [x] Exact56b9e984...local replay native41/cold41/RCP18PASS,8AUDIT0/0,
  12fonts restored;new41image gallery.P701/P702changed,other39PNG byte-identical.
- [x] Fresh related whole8modules1108PASS/3324observed phase events;independent
  same1108baseline complete/disjoint auditPASS. Initial1106PASS2FAIL and first
  authoring retry retained;test-only roots corrected without runtime waiver.
- [x] Actual local API8PASS948.57s/24events/5downloaded ZIPs,independent source/
  hash/lineage auditPASS;same frozen70ae64bf...source/dependencies/HEAD.
  All executions/audits terminal,freeze ENDED.Never rebind native export IDs.
- [ ] Full source/per-instance Ref80/full CAD/exact-SHA CI/Cloud/live.

Goal ACTIVE;new floor derivation remains explicit NEW-run-only permission,
not approval to rebuild legacy models.Business correctness/human editing
DEFERRED,Snapshot UI PLAN ONLY.No deploy.Local evidence is not Cloud proof.

## Sanitary Installation Disclosure Checkpoint - 2026-11-06

Read outputs/PHASE28I_SANITARY_INSTALLATION_DISCLOSURE_REVIEW_PACKET_20261106.md
and companion RCA under src/docs.Actual4RED before contract/reader repair;
another4RED before approval/discipline guards.Final affected62PASS336.29s,
fresh frozen-API-source replay native41/cold41PASS,RCP18arc legsPASS;
8AUDIT0/0and12font resources restored. No new API/download or Cloud claim.
41unedited images in separate vault Sanitary Source Disclosure CAD checkpoint.

- [x] Bind nominal fixture host/outlet/installation-clearance gaps after
  schedule pagination;actual floor/room scope,existing gaps retained.
- [x] Reject missing/forged codes,ledger severity/discipline/duplicates,
  file/sheet approval and foreign room/floor on saved/reopened real paper.
- [x] Current normal source generator full truth/footer/PDF/JSON/model parity;
  old exact ZIPs remain negative,all20facade checks still PASS.
- [ ] Full current CAD8shards STOPPED after confirmed caller regression.
  Completed shard2:445PASS3FAIL;others/API INCOMPLETE,not PASS. All owned
  processes terminal before repair. Four direct test callers now bind source;
  static caller guard RED1preceded repair. Whole affected795PASS1005.23s,
  exact baseline-inventory audit,0error/skip,2existing warnings.
  Preserve logs/receipts;full current/API retry remains required.
- [ ] Physical fixture host/outlet/product/installation source and original
  BC10/Ref80/source/full/API/exact-SHA CI/Cloud/live gates remain OPEN.
- [ ] Existing BC10connected-door omission is now measured on actual P702:
  source/overview/zone2LINE+1ARC,detail1LINE for a Utility->Bathroom opening.
  Read PHASE28I_WET_SHARED_DOOR_CONTEXT_RCA_20261106.md before RED/repair.
  Preserve source connection/host identity and complete leaf/swing;expand
  crop/paper if needed,not door/room/scale. No global neighbor-containment waiver.

Disclosure does not approve physical clearances.No fixture/scale/value moves,
no missing-source or acceptance waiver.Goal ACTIVE;no deploy.Previous source
freeze ended only after all owned processes stopped;old run is not rebound.
Final producer601.074s (prior108.821s) is a throughput observation,not a PASS;
actual shared annotation/bbox stacks retained. Do not infer a specific sheet
or increase budgets. All owned executions terminal;full/API retry still OPEN.

## Full Profile Facade Datum Local Closure - 2026-11-06

See src/docs/outputs/PHASE28I_FULL_PROFILE_FACADE_DATUM_REVIEW_PACKET_20261106.md.
Actual RED precedes reader-only envelope repair;392relatedPASS/1176events,
8actual API PASS/24events/5ZIPdownloads,independently audited/source-frozen.
New affected-case native38/44and cold/RCP PASS,strict6CAD repeat/4original
proofs retained. No physical scale/value/source change. Next BC10P701door/
nominal-shower clearance/disclosure audit,remaining source/Ref80/full current/
exact-SHA CI/Cloud/live gates. Goal ACTIVE;deferred scopes unchanged,no deploy.

## Final Local New-Floor API Native Checkpoint - 2026-11-06

Read outputs/PHASE28I_NEW_FLOOR_API_NATIVE_CHECKPOINT_20261106.md under src/docs.
370relatedPASS/1110events independent audit,legacy6CAD byte repeat/4original
proofs retained;actual public API1PASS,new downloaded ZIPnative41/cold41PASS,
8AUDIT0/0,12font sessions restored,RCP18arc legsPASS.41actual native images in
separate vault note.9source-gap scorecards stillFAIL;all original source/value/
scale/readability/Ref80/full/exact-SHA CI/Cloud/live obligations remain. Goal
ACTIVE,not release/LOD350. Older pending paragraphs are historical. No deploy.

## Latest Actual Floor Export - 2026-11-06

Goal ACTIVE. F1-F3and full-region projection transport now locally connected.
Whole source/projection/support78PASS129.17s;actual Brief/Run/PostgreSQL ->
Generate -> Download ZIP -> independent truth1PASS123.10s,EXIT0. See floor
review packet/RCA for exact inputs/raw RED chronology/ZIP SHA. Older241audit
and native44are historical scopes. Current broad/byte regression,new-floor
native,all-source/Ref80/full/exact-SHA CI/Cloud/live remain OPEN. No old-run
migration or original acceptance reduction. Older pending paragraphs are history.

## Current Authorized Floor Foundation - 2026-11-06

Goal ACTIVE;all original source/value/scale/Ref80/native/API/Cloud gates retained.
Read src/docs/outputs/PHASE28I_FLOOR_SOURCE_REVIEW_PACKET_20261106.md and source
RCA before edits/status. F1source topology/lineage and F2explicit snapshot
capture/restore implemented;F3version2volume/gravity/evidence locally coupled.
Actual numeric RED preceded repair;whole related225PASS43.40s,not full suite.
Final observed241PASS/723events/source-freeze independently audited;actual6CAD
members byte-repeat and4original proof bytes preserved;independent0differences.
Public new-run policy/CAD export/projections still unconnected;actual API1RED
not fixed. No old-run migration/rebinding of metadata native44to this feature.
Next:complete export/full-region projection then new API/native/full/exact-SHA
CI/Cloud/live. Human editing/business-document correctness remain DEFERRED.

## Current Crop Metadata Closure / Frozen Native39 / API Runtime OPEN - 2026-10-27

Goal ACTIVE;full original Ref80/exact-scale/value/bathroom B1-B10 retained.
Read PHASE28I_WET_DIMENSION_CROP_RCA_20261026.md and
PHASE28I_E201_ROUTING_THROUGHPUT_RCA_20261027.md in src/docs/outputs.
P702 real producer1RED exposed stale crop metadata after viewport recentering.
Renderer now emits actual frame bounds and retains original source bounds;
no truth/rendered gate exemption,source/geometry/value/scale change.
Final18targetedPASS27.30s;related729PASS57.47s,0error/skip;counts overlap.
Same immutable source full regeneration truthPASS;wet P701/P702 critical0,
four owned dimensions at1:25. ZIP
ab0aa9f35f164dc94f77e3e0a06c67d83fbbe9e177073bfaf394981895cc5aee.
Fresh frozen-source native39 A8/E21/P8/S2 PASS physical scale/drafting/tables;
RCP26arc legsPASS;P702 image inspected;12font sessions released/file+registry unchanged.
1176inputs unchanged through replay/tests/native/readers;freeze
dfd209e9185a6e7867e1d33d5b63eac936b35d4dd37f20a1c03806da4cac8242.
This is FROZEN REGENERATION,not new API/Cloud. Last real API/serial64s FAILs
remain;later same-source capture run succeeded and captured NO exception.
No router optimization or stable-throughput PASS. Old failing ZIP/native
kept separately;no latest-gallery replacement with diagnostic images.
8hosted-shard lane implemented;local protocol33PASS and actual14CAD smoke
cases across8groupsPASS. Full1366CAD/4API collection partition complete,
NOT full execution. Actual collect-only receipts rejected as execution.
Actionlint/Ruff pass;1181inputs unchanged through runtime/collection checks.
Read PHASE28I_CAD_SHARD_REVIEW_20261027.md. Current-SHA hosted run OPEN.
NEXT review/commit coherent runtime/tests/fixtures/harness before push/dispatch;
no blanket stage of inherited dirty tree,no old299a94b relabeled latest.
After-exception request capture helper ready;no tracing/budget increase.
Full API/regression/old-run hashes/rotations/Ref80/B1-B10/exact-SHA CI/Cloud/live
OPEN. No new source push/deploy. Human CAD edit/business correctness DEFERRED.

## Previous E201-Z01 Admission / Frozen Export Checkpoint - 2026-10-26

Goal ACTIVE,full original Ref80/exact-scale/value/bathroom B1-B10 retained.
Read PHASE28I_E201Z01_RAIL_ADMISSION_RCA_20261026.md and sanitary sweep RCA.
Exact actual E201-Z01 1:50 allocation captured:25labels/27fixed text boxes.
Greedy admission missed feasible allocation. Bounded deterministic seed-side
fallback keeps original costs/geometry/text/guards;2real capture RED ->2PASS.
Broad1305tests:1292PASS13FAIL812.90s;NOT green. Named old12FAIL comparison:
11common,old rotated-RCP no longer fails,2new names (dimension prohibition and
house matrix leader metric). No causal/regression waiver. Dimension/media
test conflicts with approved B2/A2 contract;strengthened per-sheet owner/value/
media/scale checks now targeted1PASS22.60s. Full suite not rerun afterwards.
Exact failed API source now LOCAL frozen replay full ZIP/truthPASS/source
unchanged;ZIPf2cda3e5dce1cd2a1bcbdb37460480d902e8cfb44d5fd579ac1a0df9ab7fca3c.
1163inputs unchanged;freeze d3a792f9bdcf052d88364e9fd9884d1362bc74a3c7e654b1df41f98168bf1b46.
Independent ZIP source sweep42pairs/0conflicts and8owned detail dimensionsPASS.
This is NOT new API/download/native/Cloud proof. Actual API repeat,current
native/all remaining failures/old-run hash compatibility/S5protected mutations/
full Ref80/bathroom B1-B10/CI/exact-SHA Cloud/live remain OPEN.
No deploy/upload or scope reduction. Human edit/business correctness DEFERRED.

## Previous Sanitary Placement / Electrical API Rail FAIL - 2026-10-26

Goal ACTIVE,full original Ref80/exact-scale/value/bathroom B1-B10 unchanged.
Read PHASE28I_SANITARY_DOOR_SWEEP_RCA_20261026.md latest terminal checkpoint.
Calculator now owns preliminary positions using frozen door/room/profile
policy,OR-Tools/Shapely;no fixture resize or CAD-only shift. Actual2source
positive tests pass,including unchanged500x700WC/no old door-sector collision.
Shared profile moved to services/sanitary_fixture_profile.py to avoid renderer
import cycle. OR-Tools9.12 affine Abs defect independently diagnosed and
avoided via explicit zero-offset delta;no library patch or budget increase.
Related112PASS17.25s;CAD-related856PASS49.12s. Not complete S2-S6 acceptance.
Actual API after local PG port repair:1FAIL58.52s,Generate400 E400001.
Failing sourceID72c84867-e63c-5e0d-b058-ad5a95521cc1 is a RECEPTACLE,
not sanitary fixture;shared rail reports no collision-free callout position.
Do not infer causality/regression from WC placement until exact-source RCA.
1161inputs verified unchanged;freeze536c50bfa79e65d2e7f420e761fd0c4b0d62303dd53e2e61d53c6ccdaa19bd5c.
Download/current native/scale/live NOT EXECUTED. Previous2DB connection errors
are infrastructure errors,not product RED. All raw logs and actual source kept.
No deploy/upload/remote DB changes. S5geometry mutations/protected sources,
actual sweep/export/native and old-run hash compatibility remain OPEN.
Human CAD edit/business correctness DEFERRED,not PASS. Self-review only.

## Previous Sanitary Spatial Failure - 2026-10-26

Goal ACTIVE,full original scope/bathroom B1-B10 unchanged.
Read PHASE28I_SANITARY_DOOR_SWEEP_RCA_20261026.md S1-S6 and dimension RCA.
Actual native P703 door/WC interference confirmed in source:42pairs,1FAIL;
actual contour overlap55666.07mm2,not only bounding-box overlap.
Root:room-relative fallback fixture anchors persist without frozen door/swing
spatial input. Repair upstream source placement,not CAD-only symbol movement.
Require frozen spatial contract,deterministic preliminary packing,locked-source
preservation,recalculated routes/hashes/persistence and actual API/native proof.
S1 geometry basis now frozen as sanitary_spatial_source/1 with actual owners,
metre coordinates and independent deep copies;5real snapshot RED then final
local110PASS5.54s. Profile/policy and planner consumption still OPEN;collision
NOT_FIXED. Newly reconstructed basis hashes change;old-run compatibility and
fresh API/native/Cloud must be checked,not inferred from previous results.
No source shift/size reduction/hidden fixture to fake acceptance. NOT_FIXED.
Dimension ownership/1:25style repaired;local replay truthPASS/native44generic
PASS but P702 upside-down3000 exposed orientation gap. Orientation unit RED
then7PASS and related790PASS43.91s;new native verification still OPEN.
Prior API6/native screenshots predate orientation fix;do not relabel as current.
Full Ref80/exact-scale/value/CI/Cloud/live and other original gaps remain OPEN.
No deploy/upload. Human CAD edit/business correctness DEFERRED,not PASS.

## Previous Wet-Room Detail Dimensions - 2026-10-25

Goal ACTIVE,full original scope and bathroom B1-B10 unchanged.
Read PHASE28I_WET_ROOM_DIMENSION_RCA_20261025.md.
Actual API source audit:4wet-room detail sheets omitted both room dimensions
because overview A-DIMS suppression also affected detail selection.
Real DXF2RED ->2PASS;restore original owned dim_id/entities only,no overview
change. Actual four-room selection nowPASS;related785PASS35.93s.
Fresh full frozen-source regeneration now being checked;selection PASS is NOT
delivered/native dimension acceptance. Crops/text/native/source-map still open.
Prior API6/native44 are historical before this renderer change,not current proof.
No deploy or scope reduction. Full Ref80/exact-scale/value/CI/Cloud remain open.

## Previous Protected Incoming Aperture / API6 - 2026-10-25

Goal ACTIVE;full original scope and bathroom B1-B10 unchanged.
Confirmed root:incoming shared doors were omitted from protected-room source
constraints and opening refresh. Real incoming-door RED preceded repair.
Preserve actual world aperture span/identity/metadata;rebase only local host
offset. No neighbor lock,scale/font/value waiver or negative-test shortcut.
Focused13PASS;affected1775PASS223.53s,0errors/skips.
Fresh actual API/DB/Generate/Download6PASS472.68s,exit0;1155runtime inputs
verified unchanged. Evidence:scratch/protected-incoming-six-api-20261025.log/xml;
freeze cf75b1e8bdff8968f417bc705760142beeabe4e004e8526060ff37f1cfa90068.
Read PHASE28I_PROTECTED_WALL_VARIANT_RCA_20261025.md and
PHASE28I_PROTECTED_INCOMING_APERTURE_REVIEW_20261025.md.
Prior native38 predates this source repair,not current native/Cloud proof.
Incoming invalid-source mutations,current native-all,Ref80,bathroom B1-B10,
finish-grid/capacity/calculator/mapper/CI/exact-SHA Cloud/live remain OPEN.
No push/deploy/upload. Human edit/business correctness DEFERRED,not PASS.

## Previous Parallel Root Fix And Native38 - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. Read
PHASE28I_E201_FRESH_API_BUDGET_RCA_20261025.md,
PHASE28I_SANITARY_REPORT_INK_RCA_20261025.md and
PHASE28I_LINEAGE_PARALLEL_INK_REVIEW_20261025.md.
R1 extent root:graphic provenance POINT and stale north;named normal-code
XRECORD/final-ink north fix. Retained report glyph overlap and primary BW pipe
distinction repaired. Parallel root:dynamic leaders were solid rectangles,
sealing source anchors although perpendicular crossings approved. New separate
parallel-only constraints keep fixed ink/strict defaults/all final guards/caps.
Real minimal4RED2PASS and actual13request RED -> PASS;expanded38controlsPASS.
Final affected1765PASS1FAIL272.26s,0errors/skips,1155inputs verified unchanged.
Remaining FAIL is protected-wall Brief rematerialization,not sanitary routing.
Next MUST isolate explicit initial left/right,actual protected source/structured
error;no lock/source/clarification waiver and no random retry counted as repair.
Exact failed onefloor source now full local ZIP/truthPASS0eed225bf1665358c0693c5c814dc92cc627eb6dca6d5b11ec2652b82f9205b7.
Native same ZIP38primary pages A8/E21/P7/S2 AUDIT0/0;scale/drafting/schedules
PASS,RCP26arc legsPASS. Genuine local export ID,NOT fresh API/Cloud proof.
Legacy1floor native metadata readbackPASS1record;legacy plot OPEN:canonical-ID
harness rejects old layout names. Earlier real6API4PASS2FAIL remains historical.
New Obsidian38image gallery explicitly FROZEN_SOURCE_REPLAY;old comments kept.
Bathroom32component register planning ONLY,B1-B10 not delivered. Full Ref80/
source/value/exact-scale/finish-grid/capacity/calculator/mapper/all native/full
API/CI/exact-SHA Cloud/live remain OPEN. No deploy/upload/remote DB changes;
human CAD editing/business correctness DEFERRED,not PASS. No external reviewers.

## Previous Sanitary Crop Label Ownership - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. Read
PHASE28I_SANITARY_CROP_LABEL_RCA_20261025.md. V1 root confirmed on actual old
source:raw fixture text selected by its own bounds despite owner outside crop.
General complete-fixture ownership fix,RED4FAIL2PASS then related1026PASS73.92s.
Exact old frozen source regenerated truthPASS,composition unchanged,fixture13/
route40 retained;shower/FD still on P201/P211/P702. Fixed ZIP7d3a7ca0519d02ad276a5d4d388c87b6a6c8b3d33866cd6e29b51598e93c428f.
Native same replay44primary pages AUDIT0/0,scale/drafting/schedulesPASS,RCP21
arc legsPASS;1151inputs verified unchanged after native. This is FROZEN SOURCE
REPLAY,NOT a new API/Cloud export. Obsidian P212 before/after note has exact
actual native images. Prior latest API gallery predates this fix;do not relabel.
V1 observed cohort repaired,not universal rotated/crop acceptance. Next add
rotated/source-presentation controls and fresh full API/regression before deploy.
Full Ref80/exact-scale/value/bathroom B1-B10/finish-grid/capacity/calculator/
mapper/extra2legacy native/all native/CI/exact-SHA Cloud/live remain OPEN.
No deploy/upload/remote DB changes. Human edit/business correctness DEFERRED.

## Previous Serialized Finish Truth / Actual Native Checkpoint - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. New reader-owned delivered-DXF
finish schedule gate:real9RED then9PASS;combined CAD truth/source754PASS66.44s.
One stale A3 expectation corrected to previously approved linked A2/1:100,
with stricter exact scale/allowed-scales assertions;production paper unchanged.
Fresh actual expanded2floor4bed3bath API1PASS145.20s,including downloaded bytes
matching persisted DB/source,Canvas,power/RCP/truth. NOT all6API cases rerun.
Same ZIP45f9c1eeff36a83d0d438ad84ebf8553f294dadfe64a4117fd74c0a3a87d706d
native4primary files44pages AUDIT0/0/open-save-reopen-plot;generic scale/text/
panel/sanitary schedulesPASS,RCP21arc legsPASS. Extra2legacy DXFs not native.
1150inputs verified unchanged after API/native before status docs;see freeze
ceiling-finish-expanded-api-runtime-freeze-20261025.json. New verified44image
vault gallery and Latest link;old comments retained. Current actual project
has no finish source,so this does not certify real supplied-finish native ink.
Previous934PASS predates new serialized gate;full affected rerun still required.
Read latest legacy fixture RCA/review packet. Grid mutation/cropped source/P212,
calculator3FAIL6ERROR/prior mapper12FAIL/bathroom B1-B10/Ref80/full native-all/
exact-scale-value/CI/exact-SHA Cloud/live OPEN. No deploy/upload/remote DB change.
Human edit/business correctness DEFERRED,not PASS. Self-review only.


## Current Finish Source And PDF Conflict Checkpoint - 2026-10-25

Goal ACTIVE,full original scope plus bathroom B1-B10. Supersedes historical
779PASS2FAIL status below. Explicit frozen architecture.ceiling_finishes now
feeds shared CAD/PDF source validation,clipped grids and readable schedules;
missing data remains a named gap,no inferred finish or approval. PDF duplicate
Room finish override reproduced3FAIL,then root merge guard;focused58PASS.
Fresh affected32module934cases934PASS179.07s,exit0,0errors/skips.1150source/
dependency inputs verified unchanged;receipt ceiling-finish-pdf-conflict-final-
related-regression-20261025.log/xml and matching runtime-freeze JSON in scratch.
Read PHASE28I_LEGACY_TRACE_FIXTURE_RCA_20261025.md F7/latest checkpoint.
Production changed:prior actual6API/native44 are historical,NOT proof of this
revision. Two interrupted DB-unavailable/recovering runs are not passes.
Calculator3FAIL6ERROR/prior mapper12FAIL/V1P212/full Ref80/exact-scale/value/
new bathroom B1-B10/native-all/CI/exact-SHA Cloud/live remain OPEN. Next prove
serialized finish tamper detection and actual new native/API outputs;do not
substitute local934PASS for those gates. No deployment/upload/remote DB changes.
Human CAD edit/business correctness DEFERRED,not PASS. Self-review only.


## Legacy Trace Traversed / Finish Source F7 - 2026-10-25

F1-F4 adapter repair implemented without production engine/guard changes.
Independent8PASS/actual generator3PASS/RuffPASS;full781cases779PASS2FAIL146.01s.
Two positive B quality tests retain original assertions and expose unconditional
legacy RCP finish needs_data. Add MUST F7 from current legacy fixture RCA:
authoritative per-Room finish contract first,RED supplied/missing/invalid source,
source-bound material/grid rendering/shared RCP consumers;unknown source stays
explicit gap,never profile/Ref values invented by renderer. Full affected rerun
required after production changes. Current1148inputs verified unchanged.
Prior actual6API/native44 same-engine receipts not newly rerun. Calculator/
mapper/V1/P212and full bathroom B1-B10/Ref80/value/scale/native-all/CI/exact-SHA
Cloud/live remain OPEN. No deployment or whole Goal PASS;deferrals unchanged.

## Shared Frame Implemented / Legacy Source Tests OPEN - 2026-10-25

T1-T3 source framing locally proven:11controls,fresh6API,expanded primary44
native pages/generic/RCP PASS;see visual-frame RCA/review packet. Not all native
artifacts or Ref80/whole release acceptance. T4 remains OPEN:broader737PASS36FAIL
at old missing Room IDs;current calculators603PASS3FAIL6ERROR. Add MUST F1-F6
in PHASE28I_LEGACY_TRACE_FIXTURE_RCA_20261025.md before adapters change. Retain
old negative cases/source evidence,repair true source IDs/ownership/hosts,
rerun intended trace/scale assertions and full applicable regression. V1 MUST
audit P212 crop-edge model labels' source/crop ownership before Ref80;no hidden
items for prettier output. Original mapper/CI/exact-SHA Cloud/live and all
new bathroom B1-B10 remain required. No deploy,Human edit/business DEFERRED.

## Authorized Bathroom Reference Addendum - 2026-10-25

Add B1-B10 MUST tasks from
src/docs/outputs/PHASE28I_BATHROOM_REFERENCE_DETAIL_ADDENDUM_20261025.md.
Use its companion PHASE28I_BATHROOM_COMPONENT_REFERENCE_REGISTER_20261025.md
BC01-BC32 as the per-component checklist;each applicable part needs source,
recipe,independent negative test and actual native/live proof before closure.
Exact user image register +per-component recipe/source/readback;5logical CAD
groups:plans,sections/elevations,fixture installation,water/drain/vent and
schedules/key. Preserve existing P401/P601/P602/P7xx IDs and all rooms;paginate
as needed,not five-file truncation. Add actual-source bathroom3D presentation
with source-aligned quantities/equipment tables;no Ref values/unmodeled items/
unverified prices as truth. Existing business correctness/human edit deferrals
remain;this newly authorized presentation is planned,not PASS. Close current
P1-P6 sanitary landing and T1-T4 shared stair visual-frame dependencies first.
Keep full original Ref80/exact-scale/value/whole-regression/native/CI/exact-SHA
Cloud/live,strict RED-first and economical evidence gates. No current deploy.

## Current Hallway / Power Departure Acceptance - 2026-10-25

Goal ACTIVE,original scope unchanged. H1-H5 source progress and current raw RED
in src/docs/outputs/PHASE28I_HALLWAY_SOURCE_DESIGN_RCA_20261024.md. Final related
664PASS102.94s after actual door-gap clipping. NEW real API still FAIL98.04s:
E202-Z02 leader crosses its own physical source circle. E201 static UP blocker
traversed after actual landing ink avoidance/A2 overview100;details remain50.
1. MUST add generic source-owned outward-departure constraint to router request,
   candidate selection and search after actual RED;post-route guard stays.
2. MUST preserve exact source anchors,radii,text,scale,circle0.5mm overview
   buffers,clearances,inventory and pooled budgets. No project-ID workaround.
3. MUST rerun affected regression/actual full API/native and source/hash proofs.
   A frozen replay advancing one sheet is NOT a complete downloaded package.
4. MUST close original calculator3FAIL6ERROR/prior mapper12FAIL with real RCA,
   retain all-sheet Ref80/value/physical-scale and exact-SHA CI/Cloud/live gates.
5. Human edit/business correctness remain DEFERRED;no new images until actual
   complete native artifacts. Preserve old user comments and evidence bytes.
No push/deploy/Actions upload/remote DB/product RAG mutation. Self-review only.

## Authorized Hallway Source Design - 2026-10-24

Latest human permits disclosed UNOWNED preliminary hallway length design on
new Brief;not locked/explicit geometry changes. Read current H1-H6 acceptance
in src/docs/outputs/PHASE28I_HALLWAY_SOURCE_DESIGN_RCA_20261024.md. Implement
after actual RED:bounded source variable in final existing compact attempt,
no budget growth,structured spec-bound persistence/exact replay,real geometry/
public door/landing/DB/export proof. All original Goal gates remain required.
Older pending-question text below is historical,superseded by this decision.


## Current Atomic Protected Source Checkpoint - 2026-10-24

Goal ACTIVE,original objective. Read current P1-P5 and exact RED chronology in
src/docs/outputs/PHASE28I_PROTECTED_LAYOUT_SOURCE_RCA_20261024.md and packet.
Atomic Room/vertex/wall/opening/stair source pose now loaded before preflight,
fixed coordinates/dimensions/actual door spans/exposure constrain joint and
one-floor engines. Known profile reuse/no-site stable sizing/spec lineage fixed.
26selected PASS15.31s;final5actual API PASS337.60s;native41pages generic/RCP PASS.
Broad326PASS1FAIL37.31s:changed4bed/3bath layout still infeasible even approved
compact unowned defaults. Question pending:openly grow unowned hallway or ask
clarification first? No new sizing rule/no weakened lock/no xfail. Keep original
positive test RED until true policy/source solution. Existing-spec profile
cannot change silently;new specs may compact ONLY unlocked default dimensions,
with disclosure under prior user authorization. No blanket protected-size change.
S7 whole calculators603PASS3FAIL6ERROR7.97s/prior mapper12FAIL open;inspect old
frozen coordinates and placement adapter without replacing historical evidence.
S8 full original Ref80/value/scale/exact-SHA CI/Cloud/live retained. New41page
vault gallery preserves comments. No deploy;deferred items not PASS.

## Current No-Site Sketch / Protected Replay OPEN - 2026-10-24

Goal ACTIVE,original objective. Read current K1-K6 and next fixed-source contract
in src/docs/outputs/PHASE28I_STAIR_SKETCH_RECONCILIATION_RCA_20261024.md;packet
PHASE28I_STAIR_SKETCH_REVIEW_PACKET_20261024.md. No-site source sketch now joint,
original dimensions,no fake site/compact fallback. Source test adapters fixed;
positive program reconciliation uses explicit consistent lot,original infeasible
small-lot/2car case preserved.5actual API PASS352.94s,native41pages generic/RCP
PASS. Broad303PASS2FAIL:protected SAME/Different-spec replay. Next load actual
protected coordinates/doors/stair pose into solver before default preflight;
prove exact replay/feasible update or explicit real-conflict reconfirmation.
Do not only change pose without fixed Room constraints or weaken old test.
Whole calculators603PASS3FAIL6ERROR8.85s;prior mapper12FAIL/unrerun. Full original
Ref80/value/scale/exact-SHA CI/Cloud/live OPEN. No deployment. Human edit/business
correctness DEFERRED. Fresh41page gallery preserves previous comments/images.

## Current Source-Hosted Stair Access Checkpoint - 2026-10-24

Goal ACTIVE,original objective unchanged. Read
src/docs/outputs/PHASE28I_STAIR_HOSTED_ACCESS_RCA_20261024.md H1-H5 and exact
5broader failures;review packet PHASE28I_STAIR_HOSTED_ACCESS_REVIEW_PACKET_20261024.md.
S5 actual hosted passage locally established:1000mm/full2800mm source host in
captured case,real non-Room destination,no painted gap/fake entry.42snapshot
controls and12actual API PASS375.78s;native41pages generic/RCP PASS. Not full
physical walkability/headroom/structure/Ref80 or all-authoring acceptance.
Next source-complete snapshot/ordinary-vs-passage test adapters after real RED,
then S6 no-site sketch and protected DIFFERENT-spec reconciliation;separately
prove same-spec replay. Broad291PASS5FAIL must pass without waived guards.
Keep infeasible50sq.wah/2car case as actual source-bound negative;positive
reconciliation needs genuinely sufficient declared site,not shrunken parking.
S7 original calculators3FAIL6ERROR/mapper12FAIL and S8 full original source/
value/scale/Ref80/exact-SHA CI/Cloud/live stay OPEN. Human edit/business
correctness DEFERRED. New41page vault gallery preserves comments. No deploy.

## Current Stair Contact / Native Crop Checkpoint - 2026-10-24

Goal ACTIVE,original scope retained. Read
src/docs/outputs/PHASE28I_STAIR_APPROACH_LAYOUT_RCA_20261024.md S1-S8.
176selected PASS13.43s;actual10API PASS411.10s;native41pages generic/RCP PASS.
Both actual public landing contacts1000mm,but the wall/hosted access opening
is still OPEN. Next source non-Room stair destination/opening,not CAD-only
wall deletion or an exterior-door/fake-Room shortcut. No-site/protected replay,
whole regression/Ref80/value/scale/exact-SHA CI/Cloud/live stay required.
Calculators3FAIL6ERROR and previous mapper12FAIL remain RED. No deployment.

## Current Public Layout Source Repair - 2026-10-24

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUBLIC_LAYOUT_SOURCE_RCA_20261024.md.
Public room placement/door4actual API PASS;3full CAD exports PASS377.09s;
107selected PASS. Native4files39pages open/AUDIT/reopen/plot,RCP18arcs PASS,
but generic native E202Z02 axis-inventory FAIL. Stair approach0contact stillFAIL.
Mapper267PASS12FAIL;calculators603PASS3FAIL6setupERROR. No full-suite/Ref80/
exact-SHA CI/Cloud/live/Goal PASS. Current39page vault snapshot preserves history.
Next source stair approach and regression/native RCA;no deployment/guard reduction.

## Current Public Circulation Evidence OPEN - 2026-10-24

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUBLIC_CIRCULATION_RCA_20261024.md.
CAD manifest/Canvas public door-graph evidence fixed,not actual layout.
89selected backend/167frontend/type/lint/build PASS;whole calculators603PASS
3FAIL6setupERROR8.83s,exit1. Original access/stair-approach failures OPEN.
Actual3export confirmation3PASS324.19s,exit0:ZIP/Canvas/truth/Power/RCP checked.
Original access API3FAIL1PASS20.42s. First failed test cohort retained. No deployment.
Source layout/door constraints and full original native/Ref80/CI/Cloud/live remain.

## Current Stair Runtime / Full Export OPEN - 2026-10-24

Current explicit-owner repair supersedes2PASS1FAIL checkpoint below. Fresh actual
full API3PASS520.53s,exit0,all3cases Run/Generate/Download/truth/Power/RCP checked.
See src/docs/outputs/PHASE28I_EXPLICIT_LOAD_OWNERSHIP_RCA_20261024.md. Broad
calculators587PASS3FAIL6setupERROR,not zero-regression/full release. Utility/
private-room access and old stair-source adapter remain OPEN;native/Ref80/Cloud
still required. Goal ACTIVE,no deployment.

Latest full API cohort2PASS1FAIL331.84s,exit1:one-floor and two-floor actual
Generate/download/truth/Power/RCP pass;canonical-basic Run Design fails owner
resolution for explicit AC loads. Full log/JUnit/receipt:
scratch/stair-full-export-three-cases-20261024. Not native/Cloud/full Goal PASS.
Do not fabricate Room association;next explicit-load source ownership RCA.

Goal ACTIVE. Supersedes older source-only checkpoint statements below. Stair
engine, source-owned placement, frozen-source materialization and physical-floor
export now integrated. Actual API through RCP ink/controls/PDF checked locally;
full-suite/native/Ref80/CI/Cloud remain OPEN. Read current24Oct entries in
src/docs/outputs/PHASE28I_STAIR_CONTROL_SOURCE_RCA_20261023.md.
26existing source/leader tests PASS;actual API4PASS before latest scope changes.
New actual scope-negative case PASS14.46s;paper continuation case PASS17.08s.
Full CAD export initially FAIL unregistered E-ANNO,then FAIL E101 static leader.
Registered E-TEXT and existing measured paper-note recipe now used;full rerun
must decide remaining blocker. Partial render/component PASS is not full export.
Standalone PDF paper retries only explicit layout-capacity errors;never source
errors. Previous independent scale/text audit applies only to captured artifact.
Stair context,physical links,negative ownership coverage,full regression/native/
Cloud and current graph/vault refresh remain tracked. No push/deploy yet.


## Current Stair Source Component / Runtime Hook OPEN - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_STAIR_CONTROL_SOURCE_RCA_20261023.md.
ST4 source foundation now implemented:actual validated floor-access landings,
source floor/project/spec/geometry hash,deterministic contained light/switch
anchors and frozen policy;not installed wiring/lux/host approval. Shared pure
stair_surface_source validator extracted verbatim;old renderer imports remain.
All9definitions/entire normalized prefix unchanged. Fresh-process import avoids
generator/ezdxf initialization after own RED.225selected PASS294.98s,0errors/skips.
Broader pre-extraction371PASS15FAIL882.79s retained,not zero-regression/waived.
Actual API source/spatial2PASS but original stair4FAIL22.73s;fresh inventory
unit6FAIL2PASS1.62s. Component is NOT hooked into engine/placement/persistence/
mapper/RCP yet,so actual generated/persisted stair lights remain missing.
Next coupled source loads + common circuit/served-floor scope + placement +
RCP projection. Mapper also overwrites device floor with circuit origin;must
preserve actual physical floor under validated scope,not disable guards.
Independent audit:6captured owned projects/rows absent. Existing named backend
delta basis policy + renderer import extraction;new helper/shared validator.
No new migration/remote DB/native/images/push/deploy/Actions upload. Full suites/
Ref80/scale/value/exact-SHA CI/Cloud/live OPEN. Deferred tasks not PASS. Refresh
canonical agent graphs/BM25 after final docs,not product RAG. Do NOT close ST1/
ST2/ST3/ST5/ST6 or overall Goal from this source-component PASS.



## Current Native Font Session Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_NATIVE_FONT_RECURRENCE_RCA_20261023.md.
Same exact old/current electrical sources,host/harness/version: baseline FAIL,
existing Arial session resource loaded PASS,removed FAIL again. Not pump-source
regression or proof of absent registry. Bounded native child preparation now
loads/removes ONLY existing Regular resource;no install/registry/fontmap/source
mutation. Actual repaired2x19electrical pages AUDIT0/0/shared RCP font+16arcs
per case PASS;6command receipts show exact release and unchanged file/keys.
Real lifecycle success/error checked. CI lifecycle step/ordering test added;
actual test receipts/failures in RCA,not a claimed remote execution. Native
harness56631886b5f891138be72876205b5e1dd3c0542bec6b790727db5a11fca76f9d.
E201 actual replotted Living Room now one readable ArialMT line;no all-room/
leader/Ref80 closure inferred. This does NOT permanently fix arbitrary GUI
sessions or prove service/Session0/Cloud parity. Full A/P/S/native/full suites,
stair/source/routing/value/Ref80/exact-SHA CI/Cloud/live remain OPEN. No new
API/DB/push/deploy/Actions upload. Human edit/business correctness DEFERRED.
Refresh canonical CodeGraph/docs graph/agent BM25 after final docs,not product RAG.


## Current Exterior Pump / Native Font Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md.
ES2/3 pump engine-site policy/route targets/NULL typed owner/export locally
checked after actual RED. Final1107freeze74102343950a95853d37b24adf78621962370a342f69e677d7d6858d29dc7ad2:
171controls PASS34.80s +6API/semantic PASS23.71s,exits0/0,0errors/skips.
Fresh actual1P CAD/XLSX/SLD;42native pages AUDIT0/0,generic scale/numeric PASS42,
combined native FAIL E101/E102 Arial-ItalicMT,16curve legs retained. Registry/
GDI Regular present;compare known-good old source same host before host/code fix.
E201 room-name/area crowding needs reread. ES4 stair source/control and full
regression/other unassigned equipment/legacy A-to-G/Ref80/value/exact-SHA CI/
Cloud OPEN. No new migration/remote DB/push/deploy/upload. Deferred tasks not PASS.

## Current Electrical Spatial Source Checkpoint - 2026-10-23

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md.
ES1-ES9 now map exact source,placement,DB,export,RCP/native/Cloud acceptance.
Own actual RED before source-freeze/schema repairs. ES1 dependency locally
checked: copy applicable immutable spatial source after architecture; hash
changes for stairs/site,not new run UUID;forward same source to calculator.
ES5 foundation LOCAL DB_GAP_CONFIRMED;030onlyoptional room on3tables,no fake
Room/data rewrite;floor/FKs retained. Final1104freeze
e0d52b85bfca8735b3ebad26e2b6ca3272ae628d7d2dcb48f5093759f7e87e35 unchanged.
114controls PASS4.55s and actual API4PASS1FAIL22.53s,exits0/1,0errors/skips.
Real write/up-down/refused-lossy-down/9FK controls pass. Pump still indoor;
stair4API FAIL and source membership/placement/export/RCP remain OPEN.
Next general source algorithms + materializer/export,not visual-only fix.
3legacy panel/HVAC FAIL retained;1P export PASS pre-schema,not native/Cloud.
16owned test projects/rows0. No remote DB/push/deploy/upload/gallery churn.
Full regression/Ref80/scale/value/native/exact-SHA CI/Cloud/live still binding.
Human CAD edit/business correctness DEFERRED,not PASS. Refresh agent indices.

## Current Scale Audit Role And Label Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_SCALE_AUDIT_VIEWPORT_RCA_20261022.md.
SCALE-AUD-1 locally checked;real role/finite ratio/plotted SCALE and mutations.
982selected PASS184.27s,exit0,0errors/skips;durable result recorded.
Additional whole-layout coverage:49focused PASS25.28s,exit0,0errors/skips;
overlaps982,not a combined1031run. Final1101freeze253fcbd4cb0ac5309e1461d0d9f6a343edac9a4f785438197644d6f0fab9c3da.
Broad-cohort1101freeze828d47c5265ef68281c80716d2a9219e7fc63d231954467b3946877dae5f1b61
unchanged before/after.0product writer/dependency delta;no new native/API/images.
Fresh25-row scale LOCAL_ONLY,not all25PASS/Ref80/Cloud. Other20observations,
full suites/source/metadata/document display/exact-SHA CI/Cloud/live OPEN.
Runner API0;no push/deploy/upload. Next EL-SPATIAL-1 needs own real schema/
persistence/geometry RCA+RED before migration,no fake room/renderer-only circles.
Human CAD editing/business correctness DEFERRED,not PASS. Refresh agent graphs/
BM25 after final docs,not product RAG/DB. Goal remains ACTIVE.

## Previous AC Source, Panel Identity And Viewport Checkpoint - 2026-10-22

Goal ACTIVE, NOT COMPLETE. Read
src/docs/outputs/PHASE28I_AC_CONDITIONING_SOURCE_REVIEW_20261022.md and its RCA.
Default preliminary AC now exactly5eligible report rooms;explicit kitchen
quantity/power/IDs preserved. Frozen HVAC policy and JSON-key canonical hash.
Expanded1883PASS24FAIL and7PASS1API FAIL retained;not a green full baseline.
Own panel/viewport RED12FAIL2PASS plus2empty-inventory FAIL precede repairs.
Final1098freeze bb42a6da64b64f2305e19d8b40aeafef7328d35b2fa657f6b31df4b44abf414e:
937selected PASS190.81s +5actual API PASS423.37s,0errors/skips,exits0/0.
Fresh native3actual cases4files each42/42/40pages,AUDIT0/0;generic scale/numeric
and shared RCP regular-font/16arc-leg checks per case locally PASS.84new default
1P/3P vault images preserve earlier comments.16captured local projects/runs/rooms0.
Four viewport cases now pass;other20observations OPEN,not a fresh20FAIL run.
Pump/stair/access/routing/dimension/SLD,full suites,Ref80/source/metadata/document
display and exact-SHA CI/Cloud/live OPEN. Runner API0;no push/deploy/upload.
Human CAD editing DEFERRED;business correctness deferred,not PASS. Refresh graphs/
agent BM25 after final docs,not product RAG/DB. Do not deploy known FAIL.

## Previous Full-Suite Readiness Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read
src/docs/outputs/PHASE28I_FULL_SUITE_RCA_20261021.md before continuing.
Approved HKCU Arial repair/native proofs below remain scoped and unchanged.
Fresh full unit:929PASS7FAIL1057.33s; actual integration88PASS33FAIL1395.39s,
exits1/1,0errors/skips. Full tracebacks retained; NOT release ready.
Frontend166tests/type/lint/build and backend Ruff PASS, not live UI acceptance.
Original1077source/dependency bytes verified unchanged for listed paths only;
inventory omitted post-test readers/deploy. Genuine4FAIL precedes harness fix.
Narrow106PASS3.27s after ONLY2legacy unit fixtures+freeze inventory repair,
1new4case source-owner test;0production delta/dependency change. Original
50sqwah+12x16conflict preserved as negative controls, not silently reconciled.
New1094source freeze729e63fd02afb4849304b033856616347ffa8635fdb4b633231267b2067aba0a.
Not a full-suite rerun/green; seventh unit diagnostic and33API cases stay OPEN.
FS-A through FS-M in the RCA map all33cases to original report acceptance:
source pump/implicit AC, room/stair access, stair light IDs/controls, P glyph/
mono distinctions,4orientation WCS,roof FK/gaps,SLD text/solar limits,main/branch
roles,parking portal,feasibility and2legacy API fixtures. Own RCA/RED per repair.
3full actual power/RCP exports PASS;84captured owned project IDs absent after
cleanup. Neither supersedes failures or proves all uncaptured resource cleanup.
No push/deploy/Actions upload. Native runner registry empty as last checked.
Cloud font/exact-SHA/CI/live,Ref80/source/metadata/document display remain OPEN.
Human CAD editing DEFERRED; business correctness discussion deferred, not PASS.
Refresh canonical graphs/agent BM25 after final docs, never product RAG/DB.

## Previous Native RCP CI / Regular Font Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_RCP_NATIVE_CI_REVIEW_20261021.md
and PHASE28I_RCP_NATIVE_CI_RCA_20261021.md before continuing.
Shared native font/glyph/arc proof now blocks builder and anti-forgery replay;
both CI environments install pinned dependencies. Genuine real-file RED first.
Salted matching ties exposed separate RED; integer graph-kind keys give exact
four-hash-seed replay, preserving global one-to-one matching and0.05mm tolerance.
User APPROVED HKCU-only Arial repair: backup,109->110user values, one existing
font resource loaded; other user values/HKLM/system font bytes unchanged.
Fresh SAME-source native4files each39+43pages AUDIT0/0; full generic/scale/
numeric/font/curve and shared-builder LOCAL replays PASS.11RCP pages ArialMT,
42arc legs,48full name/ref pairs+21compact refs,0checked device-glyph overlaps.
New82 Regular Font vault images/short titles preserve old comments/failed proof.
Final1077freeze67e03720636d777b1e6519424d25182a46899cce2f75286f184ef5c620f0aa80:
1052selected PASS307.85s+3realAPI PASS377.83s,0errors/skips,exits0/0.
Independent3ZIP/20power/20RCP/68control instances/4corruptions/3owned cleanup0.
Only new native proof production owner versus C5 reader; no engineering writer,
coordinate/value/scale delta. Verified source before this later status-doc edit.
Native82 uses original C5 API ZIPs; final3API are separate lineages, not newly
native-plotted. Do not merge IDs or call these local results Cloud acceptance.
Windows native runner readiness must be re-established; latest registry empty.
No new exact-SHA remote CI/deploy. Check current runner account/session first.
Cloud font-metric parity, full Ref80/source/program/WCS/hash/metadata/document
display/full repository+frontend suites and exact-SHA CI/cloud/live remain OPEN.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
complete available number/material/quantity/unit display still required.
Refresh canonical CodeGraph/DocGraph/agent BM25 after final docs, not product RAG.

## Historical C5 Source / Native Font Host Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_RCP_C5_REVIEW_20261021.md
and PHASE28I_RCP_C5_FONT_BOUNDARY_RCA_20261021.md before further repair.
C5a true bulged/ARC collision + closing edges LOCAL_CHECKED; explicit regular
source metadata present.4FAIL2PASS precedes repair, extra ARC/closing2FAIL kept.
Frozen1063source33494abb58f1a0fad8ead7ad2c7c872395addbd7fffccc9257546c436e1838c9:
1335PASS702.77s; realAPI2FAIL1PASS354.87s because new font reader wrongly required
model text on legitimate paper-only R03/R08. Actual6source-backed paper fields
are present. Added2genuine reader RED; include Paper Space, not arbitrary text.
Retry1064sourcef8d0eb0e7f7d8bfd1aa2b68796ae67b3937c77c68da397831f4ab646835775fe:
753PASS64.79s+3realAPI PASS389.17s,0errors/skips,exits0/0; independently ZERO
production delta versus1335baseline. Not the same frozen test-reader bytes.
Independent3ZIP/20power/20RCP/68control instances/4corruptions/3owned cleanup0.
Additional exact-owned failed+successful6project cleanup READ ONLY confirms0left.
Fresh native4files each39one-floor/43two-floor: AUDIT0/0, generic all82
drafting/scale/schedule/panel checks PASS. Actual R06 full names readable, no
overlap. Strong combined native verdict FAIL: all11RCP pages use Arial-ItalicMT,
not declared Regular;42source arc legs match,48name/ref pairs+21compact refs,
zero checked device-glyph overlaps. Do NOT accept Italic to turn tests green.
Controlled real-source subset diagnostics reject lowercase/absolute filename
workarounds; invalid Arial Regular family falls back. No host paths shipped.
Read-only Windows font registry has0arial.ttf registrations although regular
file exists and Bold/Italic registered. Causal repair still unproven. Awaiting
user approval to restore ONLY current-user registration with backup; no registry
write or font-file replacement done. No completion/block/paused claim.
Both new82-image C5 vault galleries bind combined FAIL and preserve old comments.
Source/dependencies1064files verified after native before this status update.
Next: approved host font repair + new native exact-face proof; shared CI font/
arc promotion and actual Cloud font-metric parity. Docker explicitly bundles
Sarabun assets only; running Cloud font inventory NOT verified. Do not assume.
Full source/program/WCS/hash/Ref80/full suite/metadata/documentDP2-DP6 and
exact-SHA CI/cloud/live stay OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
complete number/material/quantity/unit display still required. Refresh canonical
CodeGraph/DocGraph/agent BM25 after final docs, never product RAG/DB.

## Historical RCP Curve / Native C5 Checkpoint - 2026-10-21

C5 detailed RCA: src/docs/outputs/PHASE28I_RCP_C5_FONT_BOUNDARY_RCA_20261021.md.
Actual4FAIL2PASS precedes regular-family metadata and true-curve boundary repair.
Extra ARC/closing-edge controls exposed2FAIL7PASS; corrected751PASS59.16s.
Native before-fix receipt still FAIL on font mismatch/wrapped names. Full new
cohort/API/native verification pending; do not call C5 or Goal complete yet.

Goal ACTIVE, NOT COMPLETE. Read RCP_CURVE_REPAIR_RCA_20261021.md and
RCP_CURVE_REPAIR_REVIEW_20261021.md under src/docs/outputs before further edits.
RCP C1-C3 LOCAL_CHECKED: actual2FAIL4PASS and12FAIL1PASS precede editable
source-room-contained dashed arcs; aliases/room/duplicate validation and true
curved-ink consumers. Preserve anchors/pairs/circuits/values/cables/scales/budgets.
Frozen1061source b88db3fbdf00a2a027f81435b249bc346e8b67a0e705497038d9195dee96b309:
1157selected regression PASS370.92s,3real API PASS372.36s, exits0/0,0errors/skips.
Independent3ZIP/20power/20RCP namespaces/68control instances;4corruptions rejected,
3owned projects absent. Supplemental legacy architectural169PASS323.16s, exit0.
Fresh native two-floor4files43pages full PASS. One-floor4files39pages AUDIT0/0,
scale/schedule/panel PASS, overall FAIL: E-101-R06 readability0; actual names
L-C-01-5/L-C-01-4 visibly overlap. No whole CAD/native/Ref80/Goal PASS or deploy.
Next RCP C5: differential RED for remaining RCP-specific raw-polyline-chord
boundary reader; independently measure native MTEXT glyph/wrapping/bounds and
source-equivalent ID/order admission before root repair. Do not shrink fonts,
hide labels, alter source coordinates/scale or suppress readability.
Strict native arc42legs PASS with3actual-stroke negative controls per source;
initial16FAIL and6FAIL measurement receipts retained. Same-subpath cubic joins
and full fixed-source dash/geometry one-to-one ownership, tolerance0.05mm kept.
New82native PNGs/short titles in separate vault RCP Curves Two-Floor/One-Floor
snapshots; one-floor inventory honestly FAIL, old images/comments preserved.
Source/dependencies reverified1061files after native, before this status edit.
C5/full source/program/WCS/hash/Ref80/full suite/metadata/documentDP2-DP6 and
exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
but complete number/material/quantity/unit display remains required.
Refresh canonical CodeGraph/DocGraph/agent BM25; not default checkout or product RAG.

## Historical Native Dash Metrology Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. D1-D4 LOCAL_PROVEN checked native scope; read
src/docs/outputs/PHASE28I_NATIVE_DASH_METROLOGY_REVIEW_20261021.md and RCA companion.
Actual native RED10FAIL1PASS precedes source-pattern/A-aligned dash matching.
Source full extent/pattern drives expected intervals, no fitted geometry,
silent gap filling, source-ID special case, N/A or0.05mm tolerance waiver.
Real short stair edges ADD constraints; both-axis checks remain unchanged.
49focused actual-native/fragment/source/frame/crop controls PASS59.13s.
Frozen1057source0792d4142a251f4fdbe861e2094a987a4619fa7acf76f6374abed34ad159691b:
1100unit/service/native/render-contractPASS329.08s,3real API PASS358.23s,
exits0/0,0errors/skips. Independent3ZIP/20power sheets/4corruptions/3owned-project
cleanup exit0. Only native scale proof/helper production delta, no drawing writer.
Actual same-byte two-floor native43PASS, old81errors->0; constraints1169->1383,
no old inventories/axes/handles/expected lengths removed. Paper bars/walls/cells
unchanged. Retained one-floor39PASS and ENTIRE control JSON identical.
Source/DWG/PDF/PNG/AUDIT logs hash-bound; not new renders/new-project native/Cloud.
Source/dependencies reverified1057files after audits before this later status edit.
Curved RCP2 remains a genuine drawing gap: RCP_CONTROL add_line in
dxf_architectural_views.draw_reflected_ceiling_view; separate RCA/RED next.
Source/program/WCS/hash/C1-C4/Ref80/full suite/metadata paper scope/documentDP2-DP6
and exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD editing DEFERRED. Business-document correctness discussion deferred,
but complete number/material/quantity/unit display and CAD correctness required.
Refresh canonical CodeGraph/Doc Graph/agent-local RAG, not default checkout.

## Historical RCP Text Accounting Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. T1-T4 local checked scope is now proven; read
src/docs/outputs/PHASE28I_RCP_TEXT_ACCOUNTING_REVIEW_20261021.md and RCA companion.
Collected16FAIL10PASS38.69s precedes semantic RCP device/room ID+field counting.
No arbitrary text/title/legend admission, zero-text/scale/target/collision waiver.
Corrected26PASS75.48s with intact positive baselines before every corruption.
Frozen1054source516dc9be37658a53437a7dfb9b22192ca441a9be93d13358f6fd5346a9da453d:
1051unit/service/render-contractPASS340.51s,3real API PASS492.85s,0errors/skips.
Independent3ZIP/20power sheets/4corruptions/3owned-project cleanup exit0.
Initial cleanup audit WinError1225 preserved; reopened exact existing local PG16
cluster/database55439, no reset, then full audit exit0. Not a Neon/Cloud outage.
Same-byte actual39page native reinspection PASS/exit0, all scale/cell reports and
other model/pixel metrics unchanged; only two text inventories corrected.
R03/R05 each6source-backed paper labels/readability100. Not a new render or
native verification of newly created projects. Old failed receipts stay intact.
Source/dependencies1054files reverified before this later authority update.
Gate885d8324318f18f965fbe34cc842e0255b5d350e018dd8662c08d9b8156a2b4f.
Older two-floor81overhead/HIDDEN failures, strict native controls/curved RCP2,
source/program/WCS/hash/C1-C4/Ref80/full-suite/documentDP2-DP6/metadata paper scope
and exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred, but
document display completeness and CAD correctness remain required.
Use and refresh canonical CodeGraph/Doc Graph/agent-local RAG, not default index.

## Historical Routing Ink / Actual API Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read PHASE28I_ROUTING_INK_REVIEW_20261021.md
and PHASE28I_ROUTING_ONEFLOOR_RCA_20261021.md under src/docs/outputs/.
This supersedes the older E-201 generation-failure checkpoint below, not its
retained historical evidence. Full-generator baseline1PASS was NOT RED;
deterministic actual work guard1FAIL1PASS preceded the narrow exact-ink index.
No budget, scale, font, source coordinate, engineering value or A* domain waiver.
Actual transformed-path62520equivalence controls; expensive circle checks
790078->19202 on identical7815paths, not whole-export latency proof.
Frozen1052source de55c8a47d473d2941a965fbc7eab67ec023d8646d8928756ec2d13febea75ba:
314unit/servicePASS186.52s plus3real API PASS412.64s, zero errors/skips, exits0.
Independent3ZIP/20power-sheet/source/scale/label/critical checks,4corruptions
rejected and3owned projects absent from real DB; audit exit0. Not full regression.
Native fresh one-floor4files39pages open/AUDIT/save/reopen/plot0found/0fixed.
All39scale checks and checked native schedule/panel cells PASS; full native FAIL,
exit1: E-101-R03/R05 readability score0 because domain text inventory counted0,
despite labels visible in plot. Investigate source-backed RCP annotation accounting;
do not omit labels, waive text_count or call them unreadable without diagnosis.
New39-image one-floor snapshot is separate from earlier43-image two-floor notes.
Older two-floor native81overhead/HIDDEN errors and strict baseline controls,
curved RCP2, original source/program/WCS/hash/C1-C4/Ref80/full regression,
documentDP2-DP6 and exact-SHA CI/cloud/live remain OPEN. Package-level A3 default
versus actual E-201 A2 metadata scope also needs consumer audit, not scale guessing.
No push/deploy/Actions upload. Human CAD editing DEFERRED, not PASS.
Authority status updates follow the frozen cohort; do not claim every current
authority-doc byte belongs to that1052source freeze. Production router held fixed.
Use canonical CodeGraph/Doc Graph/agent-local RAG; refresh after final docs edits.

## Historical Native Owner / Graph Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_NATIVE_OWNER_REVIEW_20261021.md
and PHASE28I_NATIVE_INK_FOLLOWUP_20261020.md before the next repair.
E-201 unchanged-source RCA/ordered acceptance tasks are now in
src/docs/outputs/PHASE28I_ROUTING_ONEFLOOR_RCA_20261021.md (R1-R4).
Capture actual parameters; retain the passing full-generator baseline and prove
deterministic measured-work RED before repair. Retain all budgets and gates.
CAD complete AND correct; non-CAD documents display all available numbers/
materials/quantities/units, independent business-document correctness deferred.
Actual owner6RED1PASS precedes repairs; A-201 actual1:150, not guessed1:100.
Scale-derived dimension clearance/finite glyph-span lanes and sanitary exact-font
width/horizontal reflow preserve source values/coordinates/fonts/scales/budgets.
Focused213PASS3FAIL: curved RCP convention2 plus native overhead1. Retained289PASS.
Frozen1048source actual API first2FAIL1PASS465.98s, serial1FAIL2PASS545.80s;
same manifest d3c594dac936070663c19d2ba1a1eb5f70cb9e93a27d281ce46c91d917a247c9.
One-floor E-201 still64s path-expansion exhaustion; no extra budget/CPU excuse.
Two-floor/Basic complete real ZIPs. Fresh native two-floor4files43pages AUDIT0/0;
drafting PASS0errors,43paper-bar checks PASS, schedule/panel cells PASS checked
fields only. Full native FAIL:81overhead/HIDDEN/applicability/axis errors A15/E48/P18.
No scale tolerance/axis waiver. Strict negative controls now require intact
positive baseline; earlier green negatives are NOT differential proof while it is RED.
New43native images/short descriptions in separate21Oct vault note, not Cloud,
not relabelled old project, no old comments overwritten. Native/Ref80/all source/
original C1-C4/program/WCS/hash and DP2-DP6/full regression/exact-SHA CI/cloud/live
remain OPEN. No push/deploy/Actions upload. Human CAD edit DEFERRED.
Use canonical CodeGraph + Doc Graph + agent-local RAG before each scoped repair;
refresh/verify final hashes after edits; graph freshness is not runtime approval.
Frozen runs predate this authority-doc update and stricter test-only guard;
production bytes held unchanged. See review for exact raw logs and boundaries.

## Current Fixed-Text / Native CAD Checkpoint - 2026-10-20

Previous goal turn PROGRESS; Goal ACTIVE, NOT COMPLETE. Latest CAD correctness /
document-display scope below stays authoritative. Read
src/docs/outputs/PHASE28I_FIXED_PAPER_INK_REVIEW_20261020.md and
PHASE28I_NATIVE_INK_FOLLOWUP_20261020.md before further repairs.
Fixed label admission now sees occupied paper text; measured full-label11mm
pitch/staircase/source anchors/fonts/scale/24plans/3.8M/64s budgets retained.
Genuine16RED ->16PASS; extended26+retained controls320PASS45.49s.
Frozen1046source:289retainedPASS45.13s, actual complete CAD3API PASS378.49s;
193architecture/RCP PASS316.38s; source reverified unchanged afterwards.
Independent3ZIPs/20power sheets: no fixed-paper label collision; forced N-overlap
caught on every sheet. Wire/source/scale readback8overviews,49branch occurrences,
3owned projects absent. Previous one-floor E-201-Z03 generation block resolved
locally; not proof every report/CAD requirement is correct.
Native actual2floor API4files43pages (A9/E20/P12/S preliminary2) open/AUDIT/save/
reopen/plot clean. Comprehensive native inspector STILL FAIL/exit1: A-2012700
wall/grid collision;P-202 Hallway name0.85457mm beyond declared printable edge;
E-201-Z02 insufficient independent stair-axis metrology. No scale tolerance or
predicate waived; not all native/Ref80 accepted. Native panel/sanitary schedule
cell checks PASS their checked fields only. Existing broad/site/program/WCS/hash
and document DP2-DP6/full regression/exact-SHA CI/cloud/live remain OPEN.
43actual native images copied with hashes into NEW Obsidian artifact snapshot;
old comments/primary Latest snapshot untouched, not relabelled as Cloud output.
No push/deploy/Actions upload. Human CAD edit DEFERRED, not PASS.

## Latest User Scope - CAD Correct; Documents Display Complete - 2026-10-20

This supersedes the blanket document deferral below. CAD MUST be complete and
correct, including source engineering/geometry/scale/detail/readability and
Ref80/native/exact-SHA CI/cloud/live. Non-CAD PDF/Excel/BOQ work now includes
complete display of available calculation results, numbers, units, materials
and quantities in actual preview AND downloaded files. Independent business-
document engineering correctness, template redesign and new reference selection
remain DEFERRED_USER_DISCUSSION, not PASS. Do not defer shared defects affecting
CAD, fabricate missing values, skip tests or treat display parity as safety.
Read src/docs/outputs/PHASE28I_CAD_AND_DOCUMENT_DISPLAY_SCOPE_20261020.md:
DP1-DP6 distinguish writer/consumer/UI/formula-result/material/page coverage.
DP1 writer repair LOCAL_PROVEN after genuine RED:14unit+2actualAPI PASS;
16actual CAD/XLSX pairs reopened,12before/after engineering/value/style cases,
4actual consumers pass,4owned projects absent. Built-frontend2FAIL remains
DP2/DP3: continuation/rows/totals inaccessible. See
PHASE28I_PANEL_EMPTY_HEADER_REVIEW_20261020.md. No full display/CAD/deploy PASS.
Fix report omissions through RCA/real RED/root repair/readback, preserving source
values/run identity and every required row/sheet/page. Track CAD correctness and
document presentation separately. Goal NOT COMPLETE; no unverified deploy claim.

## Current Wire-Minimum / CAD-Only Checkpoint - 2026-10-20

Supersedes the older measurement/wire status below. Goal NOT COMPLETE.
Latest user instruction remains CAD and underlying calculations first;
PDF/Excel/BOQ redesign/example selection DEFERRED_USER_DISCUSSION, not PASS.
Read src/docs/outputs/PHASE28I_WIRE_MINIMUM_REVIEW_PACKET_20261020.md and
PHASE28I_CAD_REGRESSION_TRIAGE_20261020.md before the next repair.
Four-module source minimum repair follows actual84RED plus existing4RED;
latest focused92PASS. Frozen1045source cohort verified unchanged:
wire_unit361PASS1FAIL; unit202PASS; architecture193PASS; annotation294PASS;
actualAPI10PASS; original11PASS2FAIL; compatibility97PASS2FAIL.
Total1168PASS5FAIL,0errors/skips, overall exit1, no suppressed failures.
Independent scratch/report-wire-minimum-verified-final-20261020/receipt.json:
3actual downloaded ZIPs,54branch occurrences,10overview sheets/10dimensions;
source minimum/evidence/topology/glyph wire/PE/conduit/drop and scale readback
pass;23owned projects absent;3actual old wrong-wire ZIPs rejected.
Reader first failed on an old missing evidence field; source-first ordering
fixed without dropping any check. Integrity exit0 is NOT release acceptance.
E-201 fixed N/name collision remains8focused RED without producer repair.
Broad12CAD/quality failures still need controlled causality/repair;6exploratory
PDF connection setup errors retained, not proof of a Neon/Supabase outage.
Original finite-profile/protected-WCS issues, historical sanitary hash,
all-sheet numerical/Ref80/native/exact-SHA CI/cloud/live remain OPEN.
No push/deploy/upload or new native snapshot. Human CAD edit DEFERRED.

## User Sequencing Amendment - CAD First - 2026-10-20

Latest direct instruction: finish CAD and its underlying calculations first.
PDF/Excel/BOQ redesign and selecting new open-source document examples are
DEFERRED_USER_DISCUSSION, not PASS and not deleted from future work. Do not
expand business-document production work in this CAD round. Shared calculation/
evidence code consumed by CAD remains in scope; necessary read-only compatibility
checks do not constitute a document redesign. Preserve exact scale, source
numbers/geometry, readable text, Ref80, regression and CAD native/CI/cloud/live
criteria. Goal stays ACTIVE; no false whole-program/document closure.

## Current Measurement / Source-Domain Checkpoint - 2026-10-20

Supersedes checkpoint status below; Goal ACTIVE and full scope unchanged.
Read src/docs/outputs/PHASE28I_MEASUREMENT_DOMAIN_REVIEW_PACKET_20261020.md
and PHASE28I_ROUTED_WIRE_MINIMUM_RCA_20261020.md before further repairs.
E-101 vertical measurement text root repaired after genuine10FAIL3PASS, then
13PASS; endpoints/values/font/source/scale/routing budgets unchanged.
Power light_switch layer now follows resolved semantic type; ceiling_light
joins the narrow luminaire exclusions, switches/unknowns remain mandatory.
Optional source None no longer becomes literal None text. Genuine12FAIL and
additional12FAIL preceded repair;12PASS includes actual erased-light/Power-switch
controls. Broad unchanged architectural3FAIL now passes in193-test cohort.
Fresh1044source cohort stable:unit202PASS52.23s; architecture193PASS320.97s;
annotation294PASS43.12s; actualAPI9PASS145.00s; original11PASS2FAIL394.52s;
compatibility97PASS2FAIL13.34s.0errors/skips; retained failures NOT suppressed.
Legacy architecture/compatibility injected controls are not blanket no-mock proof.
Independent scratch/report-measurement-domain-verified-20261020/receipt.json
reopens3actual downloaded ZIPs, checks source glyphs/optional fields, real
dimension lines, printed/viewport/scale-bar ratios and exact-owned cleanup.
Audit exit0 is integrity only; release FAIL. Software E-101 render inspected,
NOT Native CAD and not a Latest Snapshot replacement. No push/deploy/upload.
Original onefloor E-201-Z03 continuation, finite-profile7m-front and4bed2bath2car
program expectations, protected-room fixed-WCS repacking remain RED/OPEN.
E-201 zero-replacement replay FAIL102.875s identifies Receptacle outlet name
overlapping fixed PAPER north label N while fitting its rail. Read
PHASE28I_POWER_NORTH_LABEL_RCA_20261020.md: N1-N4 fixed-text-aware label admission
RED/repair, not wire routing or a waived collision check. Focused RED still OPEN.
IMPORTANT engineering block: actual API source16circuits has1.5mm2 wire against
its own declared2.5mm2 minimum. Existing real-engine report tests reconfirm
4FAIL1.87s (0errors/skips): enrichment drops the lower bound; evidence gate does
not reject it. This is existing R16-E601/E602 scope, NOT a new external legal
minimum claim. No engineering producer/evidence-gate repair yet. Prioritize W1-W5
RCA/RED -> generic source repair -> fresh cross-document verification; do not
overwrite CAD numbers or treat source/byte parity as engineering correctness.
Legacy power readback helper's fourth-alias oracle coverage also needs RED/repair.
Full36report/business/PDF/XLSX/BOQ/prices/Ref80/surfaces/compass/native/exact-SHA
CI/Cloud/live and historical sanitary hash remain OPEN. Human CAD edit DEFERRED.

## Current Compact-Source Checkpoint - 2026-10-20

Goal ACTIVE; full scope unchanged. Read
src/docs/outputs/PHASE28I_SITE_LAYOUT_BOUNDS_20261019.md.
User-approved explicit default-only compact profiles now materialize original50
sqwah10x20m without reducing sourced2m sides/front3/rear2 or changing counts,
parking/stairs/explicit dimensions. Original profile first; only proven
infeasibility permits finite versioned fallback, not timeout or arbitrary errors.
Actual room rows/Assumption API/frozen Run source_assumptions carry dimensions,
profile and review basis. Original2floor known room inventory93.26m2/ground53m2,
not complete slab/building approval. Full wall faces/roof bounds independently read.
X3 wrong default4m setbacks repaired from boundary source after actual1PDF+8unit
RED; fractional label rounding repaired after its own1PDF RED. Same source rules
reach snapshot/directDB; conflicts/invalid declarations reject, no tolerance
widening. Current177unit PASS; corrected actualAPI8PASS1FAIL72.85s. Original13
tests unchanged:10PASS3FAIL260.76s; compatibility98PASS1FAIL12.84s (legacy coverage
includes injected controls, NOT blanket no-mock acceptance). No errors/skips in
these completed cohorts. Prior wrong-argument test/9DB connection errors are
instrumentation/infra, not product RED; raw logs retained. Owned localDB restarted
only after verifying no listener; no Neon/Supabase or Cloud modification.
1042files stable per cohort; only named-argument test correction between cohorts.
Independent receipt scratch/report-compact-source-verified-20261020/receipt.json:
4actual sources, room/calculation parity, physical1:50 setback lines/labels,
previous wrong4m PDF rejected, floor-aware25fixture/system XY paths,88owned
project IDs absent. Integrity exit0 is NOT release PASS. Metadata edits follow.
Canonical-basic fullCAD ZIP/power readback passes; other two exports remain RED:
E-101 vertical dimension text14.50m covers switch anchor (owner confirmed;
4326expansions, not routing-budget exhaustion); E-201-Z03 needs continuation.
Original7m-front and1floor4bed2bath2car/50sqwah impossible-program expectations
remain RED, not silent shrink. A prior confirmed-room overlap is not resolved by
a later passing UUID variant; fixed-room constraints still need stable RED/repair.
Complete wall/non-room surfaces, compass, X3 typography/titleblock/road label,
all-document assumption display/business quantities/prices/full-suite/Ref80/
native/exact-SHA CI/Cloud/live remain OPEN. Human CAD editing DEFERRED.
No push/deploy/Actions upload; no overall CAD/X3/engineering acceptance.

## Approved Compact-Profile Dependency - 2026-10-19

User explicitly approved automatic compact preliminary room-profile selection
with disclosed sizes/assumptions and full downstream recalculation. This replaces
the pending preference in PHASE28I_SITE_LAYOUT_BOUNDS_20261019.md, not the Goal.

- CP1: try the original source program first; fallback only on proven geometric
  infeasibility, never a search timeout, invalid geometry or arbitrary exception.
- CP2: use a finite versioned preliminary profile, not continuous scaling or
  project-ID special cases. Keep room counts, plot, setbacks, parking and stairs.
- CP3: never shrink explicit Brief overrides or protected/user/engineer source;
  reject incompatible locked input with clarification/reconfirmation and rollback.
- CP4: persist selected dimensions and per-room profile provenance/assumptions;
  actual Run snapshots, calculations and generated documents consume those rows.
- CP5: prospective RED then unit/API original50sqwah flow and unchanged original
  regression cases; independently check all source wall faces and roof bounds.
- CP6: actual CAD/PDF physical scale, readable labels and full CI/Cloud/native/live
  gates remain mandatory. Rectangle fit is not circulation or engineering approval.

Current pre-profile evidence supersedes the older checkpoint below:149unit PASS,
new API1FAIL4PASS, original13API FAIL at Brief422. Separate55sqwah diagnostic is
not the baseline. Its X3 serialized geometry passes strict unchanged tolerance;
CAD E-101 remains RED: SW-C-02-2 anchor inside fixed text ink. No deploy/upload.

## Previous Ground-Coverage Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence; full scope unchanged.
Read src/docs/outputs/PHASE28I_SOURCE_FOOTPRINT_MODEL_20261019.md.
X3 unordered mixed-floor fill repaired to source-owned ground ROOM COVERAGE,
not a complete building/slab envelope. Actual exterior walls remain unclosed;
wall/non-room surface gaps remain visible in PDF/metadata (needs_data).
Snapshot/directDB readers preserve floor/room/boundary/wall IDs and share typed
regions/holes/components. Invalid ownership/rings fail closed; no hull/bbox,
stair reservation fill, coordinate/scale/font/engineering/budget changes.
Genuine13unit RED + added2PDF RED and actual API/UI malformed-file RED precede
topology fix. Two separate UI blockers repaired after their own RED: absent X3
card and optional-export manifest omission (generic registered-contract binding).
Latest15unit PASS/API2FAIL5PASS; actual production-built UI1PASS16.0s proves
Generate/Preview/Download same bytes/hash and source geometry at true1:50.
39document checks,33manifest/Phase27,59frontend compatibility PASS. Annotation
289PASS60.15s/actual fullCAD3API PASS427.22s;20power sheets and3A-ARCH roads
reopened. Compatibility194+74PASS includes legacy injected controls, not blanket
no-mock acceptance; validation27PASS/API2FAIL8PASS30.92s. No errors/skips.
Independent receipt scratch/report-source-footprint-verified-20261019/receipt.json:
66.5m2 known ground rooms, altered-source/upper-floor/shrunk-PDF controls,
33recorded owned projects absent.1033source hashes stable per cohort; subsequent
checkpoint/docs/index edits explicit. Audit exit0 is integrity, NOT Goal PASS.
Building-setback/roof-lot remain RED. Complete floor/wall/stair surfaces, compass,
X3 titleblock/footer/road-label layout, full36report/business/full-suite/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. Human CAD edit DEFERRED, not PASS.
No migration/push/deploy/Actions upload; no overall X3 or construction approval.

## Previous Frontage Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence, full scope unchanged.
Read src/docs/outputs/PHASE28I_SITE_FRONTAGE_REPAIR_20261019.md and prior site
validation/static-feedback packets. Three producer files repair outgoing
frontage flags, snapshot/direct-DB PDF road fallback (unknown width staysNone),
single ink per road and X3 true depth/fitting paper at unchanged1:50. Fresh
create/revise source and actual X3 metadataA1/50 proved; source coordinates,
plot/room/device/engineering values/fonts/routing budgets unchanged.
Genuine corrected4unit/9API RED and added2unit/2download number/page RED preceded
their fixes. Latest8unit PASS/API2FAIL10PASS46.83s; original building-setback/
roof-lot failures still RED. Validation27PASS/API2FAIL8PASS; legacy194+74PASS
includes injected controls, not all no-mock acceptance.39retained document
checks PASS. Annotation289PASS40.21s/actual fullCAD3API PASS386.19s;3A-ARCH
files have1source road each,20power sheets reopened;91recorded projects absent.
Actual visual inspection + independent retained-download checker newly confirms
X3_FOOTPRINT_TOPOLOGY RED in4actual PDF/source pairs (source ring crossing6,8m);
also invalid in6pre-repair sources. This is NOT fixed or full Unit/API/E2E
coverage. Do not claim X3 usable because road/scale checks pass. Add source-owned
floor/region rings/holes/components; never bbox/convex-hull away missing geometry.
Original36report rows plus this blocking dependency/full-suite/business/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. Original1:100oracle and mistargeted
legacy test-edit failures are instrumentation, NOT product RED; traces retained,
unrelatedA6/A7 restored, final diff X3-only.1025source hashes stable per cohort;
later metadata/test-only/doc changes explicit. No migration/push/deploy/Actions
upload. Human actual CAD edit DEFERRED, not PASS. Audit exit0 is integrity only.

## Previous Source-Truth Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence, full scope unchanged.
Read src/docs/outputs/PHASE28I_SITE_CONSTRAINT_VALIDATION_20261019.md, preceding
SITE_ALIAS_REPAIR and STATIC_POWER_FEEDBACK packets. Explicit area conflicts
now require clarification; no setback clamp, nonpositive envelope rejected
before writes; corrected aliases/readiness and pending-confirmation generation
guard repaired. Actual revision422/9-table rollback and feasible7m source proved.
Latest27unit PASS; actual site API3FAIL7PASS31.31s,0errors/skips, exits0/1.
Frontage/building-setback/roof-lot containment remain RED. Previous5unit site
failures now pass. Compatibility194+74PASS includes old injected controls, NOT
blanket no-mock acceptance. Annotation289PASS44.18s/full actual CAD3API PASS406.06s,
20power sheets rechecked;74distinct recorded owned projects absent across runs.
Original5API fixture errors are NOT product RED; genuine12unit RED preceded
repair, corrected API8assertion RED is RETROSPECTIVE exact-old-source replay.
Additional overflow2unit/1JSON500 RED repaired. Missing shared module in BOTH
Docker layouts:2genuine import RED->2PASS after exact-module COPY; isolated
Python layout/value/deletion checks are NOT actual Linux/container/Cloud proof.
1021CAD/1022final-site source freezes stable during tests; later checkpoint-doc
edits explicit. No migration/renderer/font/scale/budget override. Historical
timeout stability/sanitary hash/all other report/business/full-suite/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. No push/deploy/Actions upload.
Human actual CAD edit DEFERRED, not PASS. Audit exit0 means integrity, not closure.

## Site Validation Dependency Tasks - 2026-10-19

New source-layout dependency: read
src/docs/outputs/PHASE28I_SITE_LAYOUT_BOUNDS_20261019.md before repairs.
- SB1 LOCAL PROVEN for covered cases: fixed-size solver and finite-profile
  selection pass deterministic source tests after genuine RED; no solver resize.
- SB2 LOCAL PROVEN for covered sources: independent wall faces/stair/roof/source
  counts checked; this is not circulation, net clear area or construction approval.
- SB3 LOCAL PARTIAL: explicit locked impossible programs reject with9-table
  rollback; original7m auto-profile success expectation remains RED, not clamped.
- SB4 PARTIAL: lock/explicit-size/WCS guards pass; prior retained confirmed-room
  overlap needs deterministic fixed-source reservation RED/repair, not a waiver.
- SB5 PARTIAL: actual1:50 PDF/source/decimal/setback-line proof passes, old wrong
  PDF rejected; only canonical-basic fullCAD passes. E-101/E-201-Z03 still fail.
- SB6 OPEN: full local/Ref80/native/exact-SHA CI/Cloud/live/business gates remain.
- CP7 NEXT: measurement orientation/ink RED then repair generic dimension labels;
  preserve endpoints/values/text size/source device and routing budget.
- CP8 NEXT: dense E-201-Z03 readable continuation under approved split-detail
  contract, every source ID visible/referenced; no missing labels or weaker gates.
- CP9 NEXT: include actual protected room WCS envelopes as fixed packing source;
  stable actual API + unit RED, no mutation of confirmed/engineer geometry.
- CP10 NEXT: explicit infeasible-program/rollback contract and missing-source
  setback gap; do not invent dimensions/default truth or shrink until green.

Acceptance SV1-SV6 and full RCA live in
src/docs/outputs/PHASE28I_SITE_CONSTRAINT_VALIDATION_20261019.md.

- SV1/SV2 LOCAL_PROVEN: preserve every explicit site number, reject conflicting
  rectangular area or nonpositive envelope, no source/default setback clamp.
- SV3/SV4 LOCAL_PROVEN: actual Brief correction/confirmation, no pending-old
  spec publication, actual422/9-table rollback, feasible7m survives run source.
- SV5 PARTIAL: genuine unit RED, disclosed retrospective exact-old API RED,
  actual-file regression and projected runtime dependency tests. Do not count
  original5fixture failures as engineering RED. Full suite still required.
- NEXT-SITE-1 PARTIAL_REPAIR: single outgoing frontage now proved in actual source,
  PDF and3downloaded A-ARCH files. Compass/entry/setback frame agreement for
  N/E/S/W remains OPEN/previously RED; no title/arrow-only workaround.
- NEXT-SITE-2 OPEN/RED: actual footprint must lie inside source setback envelope
  at full geometry, not just dimensions; preserve setbacks/rooms/scale or return
  explicit unbuildable/clarification status instead of shrinking source values.
- NEXT-SITE-3 OPEN/RED: actual roof must respect source lot geometry/overhang
  constraints, independently read exported edges and host frame; no eave shift
  or plot enlargement just to make a test pass.
- NEXT-SITE-4 PARTIAL_LOCAL_PROVEN: source-owned ground-room regions/holes/
  components replace mixed-floor bow-tie after genuine unit/API/actual UI RED.
  Current15unit PASS;3new real API and actual UI download pass. This is known
  ROOM COVERAGE only. Complete exterior enclosure/non-room/stair/slab source
  remains OPEN with visible gaps, not an inferred or approved full footprint.
  Keep building/roof containment, compass and whole-sheet layout OPEN; no hull/
  bbox/reference copying, hidden gaps or renderer-only placement correction.
- RELEASE OPEN: original report36coverage plus new footprint blocker/full local/regression/business/cross-doc/
  native/Ref80/exact-SHA CI/Cloud/live; packaging import is not a cloud build.
  Human actual CAD editing remains DEFERRED. No source/scale/font/budget waiver.


## Approved Dependency Sequencing - 2026-10-19

Direct user approval: fix a blocking dependency after its own documented RCA
and genuine RED, then execute downstream checks. This supersedes older wording
requiring the entire36row baseline before ANY production repair; it does not
waive any issue, safety/scale/source criterion, regression, native/live or release
gate. No mock/suppression/special-case fix. Keep unexecuted downstream checks OPEN.
Static landing feedback has actual RED in PHASE28I_STATIC_POWER_FEEDBACK_RED_20261019.md;
its bounded root repair may now proceed under original3.8M/64s/24plan caps.

## Static Landing Feedback RED - 2026-10-19

Goal ACTIVE. Read src/docs/outputs/PHASE28I_STATIC_POWER_FEEDBACK_RED_20261019.md.
Unpatched replay captures20actual E-201-Z05 requests; source/endpoint clear but
compulsory4mm landing_start lies inside fixed ink. Exact blocker owner UNKNOWN.
New actual-source unit1FAIL4PASS3.27s,0errors/skips; typed reflow feedback absent,
working/independent-clearance/invalid/sheet-budget controls pass.1016source hashes
unchanged; no production repair. First outer-only capture/importer error is
instrumentation, not product RED. Prior actual API2PASS1FAIL remains separate.
Keep3.8M/64s/24plans, all text/source/clearance; no blanket ValueError retries.
Full36baseline/caller/path-budget/legal-relayout/native/Cloud/business gates
OPEN. No push/deploy/Actions upload; human CAD edit DEFERRED, Goal not complete.

## Current Power Export Checkpoint - 2026-10-19

Goal ACTIVE. Read src/docs/outputs/PHASE28I_POWER_EXPORT_RED_20261019.md.
Actual unit289PASS44.65s/API2PASS1FAIL378.14s,0errors/skips. Two downloaded
ZIPs/all14power sheets retain source devices/names/links and measured1:100
overviews/1:50details; no native/Ref80/safety approval. Canonical-basic now
fails E-201-Z05,R-C-07-5,static-path ValueError bypassing existing typed joint
reflow. Retained frozen Basic separately fails64s; original3.8M/64s/24plans stay.
Two initial test-oracle mistakes preserved/corrected, not product RED. Reaudit
checks1014unchanged sources,4actual-file reader controls,8owned projects absent.
Old frozen report sanitary hash mismatch is not explained by fresh passes.
Full36baseline/production repair/full regression/exact-SHA CI/Cloud/native and
business documents remain OPEN. No push/deploy/Actions upload; human CAD edit
DEFERRED. Test static failure feedback without retrying invalid source/budget,
moving devices, shrinking text or weakening clearance. Existing25row gate stays.

## Parking Portal / UUID Entry RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PARKING_ACCESS_RED_20261018.md.
Actual unit2FAIL6PASS/API1FAIL1PASS,0errors/skips: depicted1700mm car body versus
900mm optimistic nominal portal bottleneck; UUID-only inputs change exterior
entry Living->Parking without moving geometry. Source-order/door/body/readers
and explicit unwalled-boundary input control pass, NOT real vehicle/swept access.
Old31opening tests use stable uuid5 IDs and omit these predicates; their PASS
does not prove vehicle access or semantic determinism.1013source hashes unchanged;
8actual DXFs reopened;6owned projects absent. Intermediate UUID evidence-write
error retained as instrumentation, not engineering RED. R16-A201-3 PARTIAL_RED.
Required repair must source vehicle/entry/road intent, preserve explicit geometry,
handle open bays and separate pedestrian/vehicle access, and choose semantic/
geometric/site-based tie breaks rather than UUIDs. No fixed3000mm or car shrink.
Selected vehicle/profile, frame-height, street/turning/swept path and persisted
API/native/Cloud invariance still OPEN. Full36baseline incomplete.
No production repair/push/deploy/Actions upload; human actual CAD edit DEFERRED.


## Roof View Source Coordination RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ROOF_VIEWS_RED_20261018.md.
Actual unit2FAIL8PASS/API2FAIL,0errors/skips: existing roof structure/footprint/
soffit source limitations absent from4elevations and2sections. Independent roof
XYZ/fascia/finite-cut and3geometry+3visibility reader controls pass, NOT bearing.
1011source hashes unchanged;12actual DXFs+3altered control copies reopened;
2owned projects absent. Source side fascia reaches5800wall-top in projection,
so a universal200mm visible-gap claim is not reproduced; support remains unproven.
R16-A401/A501 PARTIAL_RED for disclosure only. Required work: preserve visible
source-owned limitations and independently resolve physical host/bearing/roof/
wall/slab assemblies; warning text alone cannot close the original physical issue.
No invented columns, eave lowering or fascia-as-beam claims. Component nominal
1:50 note checks do NOT prove final viewport/paper/native scale/readability.
Full36baseline/production repair/full regression/exact-SHA CI/Cloud remain OPEN.
No production source change/push/deploy/Actions upload; human CAD edit DEFERRED.


## Pump Main / Branch Role RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUMP_ROLE_RED_20261018.md.
Actual unit9FAIL5PASS/API3FAIL,0errors/skips: original main25/branch20 and
explicit32/20,32/25 lose main at calculator; model/PDF Main supply prints branch.
Source fixture/flow/tank/power and2deleted-cell controls pass, not pipe sizing.
Old numeric tests compared branch on both sides: retained sanitary56PASS/API2PASS
cannot detect this role defect.1009source hashes unchanged;17actual RED PDFs
reopened,6owned projects absent; retained2PDFs/2owned projects independently checked.
Initial quantity-reader KeyErrors were test instrumentation, logs retained.
R16-PUMP-2 PARTIAL_RED. Required repair: normalize old/nested inputs with provenance,
retain separate main/branch/riser in calculator/ledgers/all consumers; main nominal
must equal source, never hardcode25/32 or enlarge fixture branches to fix the label.
Actual ID/catalog/material/class, velocity authority, pressure/losses/head/curve
remain OPEN; requested nominal values and preliminary20m head are NOT approved.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD edit DEFERRED; original scale/truth/business/Cloud gates stay.



## Solar Source Warning RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SOLAR_SLD_RED_20261018.md.
Actual unit2FAIL9PASS/API2FAIL1PASS,0errors/skips: ready and installed retain
roof/string/MPPT warnings in source/metadata but omit all3from actual PDF pages.
None/target energy/panel/intent/raw+persisted BOQ and5reader controls pass, NOT
approved PV capacity/manufacturer/utility/roof safety.1007source hashes unchanged;
14actual PDFs+3altered reader-control copies reopened;12owned projects absent.
Two intermediate font-control failures were test instrumentation, logs retained,
not product RED. Prior SLD rerun unchanged4FAIL5PASS/API2FAIL;11PDFs reopened.
R16-E601-2 PARTIAL_RED: actual usable roof, selected string/inverter/service/
protection/utility and wrong-source AC eligibility remain OPEN. Required repair
must expose every existing source limitation with readable>=2.5mm declared cap
height, preserve none/ready/installed and all quantities, then prove actual
downloads/native/live; never invent ratings or resize PV to a report constant.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD edit DEFERRED; original source/scale/business/Cloud gates stay.

## Roof Host Identity Transport RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ROOF_HOST_RED_20261018.md.
Actual unit2FAIL5PASS/API2FAIL,0errors/skips: existing RoofPlane.floor_id survives
immutable snapshot hydration but is omitted by export plane mapping, for null
and explicit actual-floor input states. Actual roof face/edge/area/dimension
controls and3wrong-host/missing/duplicate reader controls pass. Explicit FK
association is an owned test-DB input variation, NOT pure UI, historical input,
production fix or engineer/bearing approval.1005source hashes unchanged;6actual
DXFs reopened; full fresh sources/snapshots bound;4owned projects absent.
R16-A301-1 PARTIAL_RED; actual per-storey host regions, supports/load path and
section/roof/wall XYZ still OPEN. Preserve null as unknown, never guess columns
or lower eaves to hide a gap. No DB migration inferred from this existing field.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD editing stays DEFERRED; original scale/truth/document gates stay.

## Four-Direction Site / Facade RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ORIENTATION_RED_20261018.md.
Definitive actual unit4FAIL9PASS/API4FAIL,0errors/skips: actual access-containing
road normal is180deg opposite declared FRONT for N/E/S/W. Real north/title/
emitted-wall XYZ/baseline/site numbers and5corruption controls pass. Runtime
orientation propagates correctly using canonical site.front_orientation;
initial site.orientation API variations were invalid test setup, NOT proof of
requested-direction RED or a product mapper bug. Original logs/audit failure
retained.1003source hashes unchanged;17actual DXFs reopened; full fresh source/
revised spec/runtime values bound;12exact-owned projects across3runs absent.
R16-A101-2 PARTIAL_RED. Shared frontage/layout/entrance/road/setback/facade frame
needs coordination, not arrow-only reversal or cosmetic title swap. Final
package WCS/native scale/all facade/hidden-line/roof support still OPEN.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD editing DEFERRED; all earlier engineering/document gates stay.

## Sourced Stair Approach RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_STAIR_APPROACH_RED_20261018.md.
Actual unit2FAIL6PASS/API2FAIL,0errors/skips: lower/upper floor_access landings
have0source nonprivate surface contact versus1000mm source-profile width;
nearest gaps2000/4684.8266mm. Stair source-edge/arrow/label ink and isolated bbox/
rigid-translation reader controls pass, NOT full physical route/native approval.
Room-only circulation and reserved shaft do not source the missing corridor.
Do not fill with building bbox or guess a porch/doorway. Legitimate future
source-backed non-room floor regions must be supported, not forced into rooms.
1001source hashes unchanged;6actual DXFs reopened; complete fresh API source
hashes/IDs checked and4owned projects absent. R16-A201-1 now PARTIAL_RED; upper
physical source gap supplements existing private-transit RED. Wall/door/obstacle/
headroom/street/vehicle/full-path gates remain OPEN. Full36baseline incomplete;
no production repairs/push/deploy/Actions upload; human CAD edit DEFERRED.

## RCP Control Convention RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_RCP_CONTROL_CONVENTION_RED_20261018.md.
New actual unit2FAIL4PASS/API1FAIL1PASS,0errors/skips:17source-matched links
are LINE with zero chord departure, not the requested curves. Effective BYLAYER
dash[.5,.25]/0.18mm already passes; initial solid hypothesis contradicted, no
fabricated dash RED. Two entity/layer sensitivity controls retain actual IDs/
anchors.999source hashes matched;8actual DXFs reopened,4owned projects absent.
Prior RCP8unit/2API rerun unchanged2FAIL6PASS/1FAIL1PASS and numeric collisions
remain. Geometric curvature/pattern checks are NOT native printed dash/scale,
physical cables or three-way/stair approval. SLD checkpoint below remains.
Full36baseline/production repairs/full regression/exact-SHA CI/Cloud OPEN.
No production code change/push/deploy/Actions uploads; human CAD edit DEFERRED.

## Actual SLD PDF RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SLD_PDF_RED_20261018.md.
Actual unit4FAIL5PASS and real API2FAIL,0errors/skips, exits1/1. Both phases
retain21circuits and all17detail fields; numeric parity is not safety approval.
All408measured principal/detail spans per API PDF have embedded-font declared
cap height1.1853mm versus2.5mm minimum;20of21printed branch starts do not join
their actual phase bus ink. This is schematic PDF evidence, NOT installed
wiring/current E-601 CAD/native proof. Independent audit reopened11actual PDFs,
checked998unchanged source files and6exact-owned projects absent. Initial
None-width oracle error and earlier limited-ID text check remain historical.
Require actual bus taps/ports, readable principal/detail text and pagination
without hiding circuits, changing values or treating crossings as junctions.
Full36baseline, production repair, full regression and exact-SHA CI/Cloud remain
OPEN. Human actual CAD editing DEFERRED; no push/deploy/Actions upload.

## Panel Consumer And Actual Documents UI RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PANEL_CONSUMER_UI_RED_20261018.md.
Actual source/CAD/XLSX retain21circuits; parity/layout/sensitivity controls pass,
NOT safety/eligibility approval. Installed reader1P rejects empty inlineStrA14;
3P parses but actual web preview exposes only4of21circuits/no continuation or
totals. Unit1FAIL11PASS, real API1FAIL1PASS and production-built Documents UI
2FAIL,0errors/skips. UI variation uses real API phase revision/design, not a
claimed pure-UI setup. Actual downloads=Blob=manifest. Both XLSX summaries lack
cached formula values; parser, preview paging/truncation and caching are separate
issues.14actual CAD/workbook pairs reopened;9owned projects/3browser users absent.
996source freezes bound; initial NumPy-bool evidence error is NOT product RED.
Required fix: compatible blank-cell serialization + observable parser errors,
all-source worksheet/column access and verified formula-result display, retaining
formulas/centred readable cells and no invented physical ways. No repair starts
before full36baseline gate; no production change/push/deploy/Cloud acceptance.

## RCP RED And User PDF Recovery Checkpoint - 2026-10-18

Goal ACTIVE after explicit continuation; earlier paused observation is history.
Read src/docs/outputs/PHASE28I_RCP_RED_20261018.md: unit2FAIL6PASS and actual
API1FAIL1PASS, no errors/skips. Vertical dimension lines cross their own numeric
text bounds on both floors; values match source. Exact17control edges and four
reader corruption controls pass, NOT physical wiring/stair/native acceptance.
Six actual DXFs reopened,990source hashes unchanged before docs edits; four
owned projects absent. R16-E101102-2 now PARTIAL_RED, full36baseline incomplete.
User now confirms web PDF opens/downloads again: USER_REPORTED_RECOVERED /
INTERMITTENT_CAUSE_UNKNOWN, not a code-fix or historical/Cloud PASS. Retain all
PDF/CI regression gates, no need to force the user to reproduce. No production
repair/push/deploy this checkpoint; human CAD edit remains DEFERRED.

Same-day A-301 continuation: read src/docs/outputs/PHASE28I_ROOF_RED_20261018.md.
Roof unit1FAIL5PASS and real API1FAIL1PASS, no errors/skips:13.08m own-line/text
bbox collision. Actual frozen face/edge/area/dimension controls plus four reader
corruption controls pass, NOT host/support design or native paper acceptance.
Eight actual DXFs reopened,992source hashes unchanged, two owned projects
absent. Actual RCP/roof zoom images inspected, no canonical house replacement.
No production engineering repair/full36baseline/CI/Cloud/deploy completion.

## Web PDF Incident Checkpoint - 2026-10-18

Goal ACTIVE. Human17Oct report says all web PDF preview/download fail;
OWNER-SUMMARY screenshot retained, CAD download UNTESTED. Add R17-PDF-1/2
andR17-REG-1: original33plus3=36tracked issue rows. Read
src/docs/outputs/PHASE28I_WEB_PDF_INCIDENT_20261018.md. Require real all-PDF
canvas paint/page frames/loading-error-retry and independent browser download/
same-byte lineage gates, old+fresh exports and15-17revision/asset/config/runtime
timeline. Current all-document UI loop lacks PDF paint checks but DOES test
downloads; prior local PUMP evidence is not current Cloud proof. Dedicated
local dev6PASS +actual production-build6PASS now cover6PDFcodes/22pages per run,
same-byte download, actual resize/canvas ink/reopen; each run's6owned accounts/
projects independently absent. CI command guard2FAIL6PASS,0errors/skips:
post-deploy commands missing. Public viewer/worker bytes match local build, not
full runtime or original user URL. Actual incident RCA/reproduction andCloud
execution OPEN. No production viewer fix/deploy or weakening of earlier scale,
engineering truth, source inventory, cost/routing or human-edit deferral gates.

## Actual Sanitary CAD RED Baseline - 2026-10-17

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SANITARY_RED_20261017.md.
Unit17cases8FAIL9PASS; real API P plan component2FAIL,0errors/skips, exit1both.
Same-owner glyph overlap/reader exemption and CW/DR monochrome identity RED.
986source hashes matched;4owned projects independently absent.26ordinary routes
and3P401risers parity plus8serialized media/scale controls are bounded, not
full-export/native/Cloud or hydraulic acceptance. Initial riser-oracle error
and local DB setup errors kept separate.33coverage rows updated; full baseline,
production repairs/full regression/CI/deploy/Goal completion remain OPEN.
Keep all prior per-sheet Ref detail/true scale/source/numeric/routing budgets.
Human CAD editing stays DEFERRED. No new GSD execution or scope reduction.

## Actual Architectural CAD Baseline - 2026-10-16

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ARCHITECTURAL_RED_20261016.md.
Actual counter/door sweep collision RED in recorded source andfresh API/DB.
Source7cases1FAIL6PASS; API3cases1FAIL2PASS,0errors/skips, exit1both. Numeric
dimension controls pass without forcing equal floor sizes;4real-output reader
controls reject corrupted dimensions.10partial saved DXFs reopened;983source
hashes unchanged;3new owned projects independently absent.33coverage rows
updated. No production engineering fix/full baseline/native/CI/Cloud/deploy.

## Stair RED / Complete Issue Inventory - 2026-10-16

Goal ACTIVE. Read
`src/docs/outputs/PHASE28I_STAIR_RED_AND_ISSUE_COVERAGE_20261016.md`.
Four new real-placement unit RED andfour real API/DB RED: no stair lights or
controlled stair-light IDs on either floor. Bedroom/bathroom one-light locks
pass2controls. Whole source module17cases15FAIL2PASS;0errors/skips, exit1.
981source hashes unchanged during run;4owned projects independently absent.
All33issue rows now have explicit executed/partial/missing baseline status.
Inventory written does not mean full baseline complete. Production repairs,
full report E2E/native/CI/Cloud/deploy and historical hash/docs gates still OPEN.

## Real Browser RED And PUMP UI - 2026-10-16

Goal ACTIVE. Read `src/docs/outputs/PHASE28I_REAL_BROWSER_RED_20261016.md`.
Normal-renderer actual UI creates model/Canvas:1case assertion FAIL,5predicates
(lot/provenance/wire/AC/name-area overlap);0errors/skips, exit1.5of6room labels
overlap. UI PUMP Generate/Preview2distinct pages/Download matches exact Blob/
manifest bytes; bounded evidence, not safety/all-document approval. New CI
golden guard1FAIL exposes absent post-deploy command.980source hashes matched;
6owned browser accounts/projects independently deleted, original IDs preserved.
Original26unit+10API and all33baseline/remaining root-cause/regression/native/
Cloud/business-document gates OPEN. No engineering production fix or deploy.

## Site/PUMP Baseline Continuation - 2026-10-16

Goal ACTIVE; prior turn PROGRESS. Read
`src/docs/outputs/PHASE28I_SITE_PUMP_BASELINE_20261016.md` first.
Combined28unit/12API:26+10assertion FAIL,4bounded controls PASS,0errors/skips;
both processes exit1. Pre/post977product/test source hashes matched;20new owned
projects queried,0remaining. Explicit lot50becomes runtime default80 from alias
loss; setbacks/frontage/roof-lot predicates also RED. NEW actual product PUMP
PDF downloaded/rendered,8numeric rows/page-bound controls PASS, not all-cell/
safety/historical/Cloud acceptance. No production repair, full33baseline/E2E,
CI/Cloud/deploy yet. Existing scope/clearances/budgets/hash/docs gates unchanged.

## Genuine Partial RED / PUMP Decision - 2026-10-16

Goal ACTIVE. Read `src/docs/outputs/PHASE28I_REPORT_RED_BASELINE_20261016.md`.
11unit and6real API/PostgreSQL assertion failures, exit1,0errors/skips:
wire below own minimum, invented pump membership, unselected AC, private-room
transit.15owned test projects independently queried:0remaining. Full33-issue
baseline/E2E remains OPEN; no production repairs or CI/Cloud/deploy this round.
User confirms original PUMP PDF unavailable. Generate a NEW source-bound product
PDF with explicit assumptions; historical identity stays NOT_REPRODUCED. No
guessed safety values or weakening of actual-ID/pressure/head/authority gates.
This supersedes earlier "no new RED"/"ask for original PDF" text below only.
Preserve existing routing budget/export/hash/business/native/live constraints.

## Source RCA Continuation - 2026-10-16

Goal API now ACTIVE after user continuation; older usageLimited checkpoints
are history. Read `src/docs/outputs/PHASE28I_REPORT_SOURCE_RCA_20261016.md`
with the33-issue protocol plan before any production edit.
Real retained P-1aa567 source/readback and both native-package manifests bind
to the same project/spec/run. Found16circuits below their own declared wire
minimum: geometry enrichment loses the lower bound when re-sizing. Its
route-target fallback also turns an unlocated pump into all ground-floor
room membership, then one Living Room placement. Source door graph confirms
utility-via-bath, private-bedroom transit and900mm Parking pedestrian entry.
Current evidence contradicts blanket "wrong-room controls/no pipes" claims:
17control edges are room-local; actual P-201/P-211 DXF/native pipe paths exist.
Readability, physical wiring/pipe validity and all acceptance criteria remain OPEN.

Inspection receipts: `scratch/report-source-identity-audit-20261016/receipt.json`,
`scratch/report-source-audit-20261016/geometry-inventory.json` and
`native-pipe-presence.json` in that last folder. These are RCA data, not
new-report RED tests or engineering PASS. Exact report PUMP PDF still missing;
1178bounded PDFs searched,3older unrelated matches rejected,1025large/long
files unsearched. User asked for exact source while other RCA continues.
No production changes/new RED/CI/deploy/cloud/uploads; original search/routing/
scale/inventory/ref/document gates remain. Human CAD edit stays DEFERRED.

## STOP Protocol / Report Issue Amendment - 2026-10-16

Newest user instruction supersedes the earlier "optimize planner next" step.
Stop production edits until Context -> RCA -> genuine RED evidence gates are
complete. Detailed mandatory issue/test/RCA register:
`src/docs/outputs/PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md`.
It covers all16report items as33measurable issue rows plus existing blockers:
site/setbacks/orientation, public/stair/vehicle access, dimension truth,
host roof/support XYZ, HVAC eligibility/stair controls/pump location,
electrical protection/PV/schedule, visible sanitary routes, pump actual-ID
sizing and complete cross-document lineage. Every row requires Unit + real
Integration + E2E/downloaded-file coverage, native/cloud where applicable.
No core mocks, skips/xfail, weak assertions, ID-based exceptions, generated-
JSON patching or safety values copied from report recommendations.

Report exact path: `C:/Users/Welcome/Documents/Obsidian Vault/CAD Design Review - Phase 28I/Artifacts/2026-10-16   Report issuse.md`.
All16text items read; corresponding available CAD images inspected. Exact
PUMP-CALC page2/source not located; evidence recovery remains Phase1 OPEN.
RCA mechanisms recorded; full causal reproduction and new RED tests NOT DONE.
Genuine assertion-red logs must be shown before production fixes; infrastructure
failures are not defect proof. An initially green historical case must be
investigated, not artificially failed or declared closed.

Existing A2/true100, circle0.5mm scope, text/scale/inventory/clearance/search-budget,
Ref detail and per-sheet criteria remain unchanged. New source/design defects
are correctness prerequisites to PDF/XLSX/BOQ, not unrestricted cosmetic expansion.
Human CAD editing remains DEFERRED. Exact historical sanitary mismatch and
three incomplete API variants remain OPEN.

Interrupted router work is retained:289annotation checks PASS66.362s, but
preceding Basic replay FAIL136.860s at64s cap,831301/3800000states. No full
replay after preferred-validation change, no current Basic complete ZIP/native,
no new report test execution or broad-suite proof. Old1220PASS is historical.
No push/deploy/Cloud proof in this amendment. Goal tool reports usageLimited;
editing this referenced plan does not resume the scheduler or mark completion.
Artesia self-tests/self-reviews; no Claude/GLM/separate GPT reviewer/subagents.

## Current Larger-Sheet Verification - 2026-10-16

Larger-paper/true1:100 approval implemented with standard A2 landscape;
A3 defaults and1:50 details preserved. Sheet-specific actual DXF media/size,
viewport/title/bar, native PDF and post-deploy consumer controls implemented.
Current local regression1220PASS110.07s, no skips;245unselected mapper tests
are not claimed tested. Native wet-core dimension-fix c8fdc9b0:4clean AutoCAD
roundtrips,46pages; independent drafting, scale/model, panel/sanitary cells PASS.
Source/model/dimension/calculation/topology/panel proof bytes unchanged.
Basic A2/100 now reaches joint planning but complete export STILL FAILS:
serial117.875s, sheet64second time cap,970565/3800000states. No other workers
were running; concurrency is not the sole cause. Keep budget/clearance/source
unchanged; optimize joint planning next, do not relabel controls as output PASS.
No current complete A2 Basic ZIP/native proof or fresh full API matrix.
Read PHASE28I_A2_OVERVIEW_REVIEW_20261016.md. Historical sanitary exact RCA,
Solar/current API, exact-SHA deploy/live and business docs remain OPEN.
No push/deploy/cloud uploads; canonical vault house images unchanged.
Goal ACTIVE/NEEDS_EVIDENCE; human CAD editing DEFERRED.

## Approved Larger Overview Sheet - 2026-10-16

Human decision: use a larger physical sheet and a true1:100 overview for the
Basic E-201 clearance blocker; retain0.5mm overview-circle clearance.
Use standard A2 landscape594x420mm when the linked power overview cannot fit
A3 at1:100. Keep A3 for unaffected sheets and1:50 enlarged details.
Source geometry, device inventory/radii, text minima, engineering values and
routing budgets stay unchanged. Do not substitute a1:100 title for a1:150
viewport or silently accept0.3mm clearance. Verify actual DXF paper size/media,
viewport ratio, scale bar, paper clipping and native PDF dimensions; Cloud/live
consumers must enforce the same sheet-specific contract. Oversized A2 must
fail closed, not auto-reduce the approved scale. Implementation is in progress.
Wet-core dimension-band fix: focused9PASS; complete frozen-source export
c8fdc9b0f79229e99c3a037ea6d52f8abb86d63d3cf33ffe18a72e4c87024c4c,
truth PASS165.218s. Its native/broad/API checks are not yet current.
Earlier1004tests and native46page results refer to the preceding producer.
Goal remains ACTIVE/NEEDS_EVIDENCE; exact historical sanitary RCA,
fresh complete-source matrix, exact-SHA deploy/live and business docs OPEN.

## Verification Checkpoint - Native Wet-Core (2026-10-16)
Current combined regression1004PASS73.76s. Wet-core source now generates a
complete ZIP2ac797c45f1e2ce80fe1f776d3645c384cb5b4a6709ff11dfb627f65c855e9e2;
same-byte independent current-reader truth845PASS. Original FAIL9 receipt
remains immutable. AutoCAD4discipline roundtrips/plots complete: A8/E27/P9/S2,
46pages; independent scale and table numeric checks PASS. Native drafting
STILL FAILS E-201 dimension3000 against actual wall geometry (one instance).
Not an annotation-leader failure: actual dimension handle9F4 room-2-width
glyph intersects wall9C0, A-WALL-F1-PWR. Do not weaken numerical clearance.
Basic1:150 overview0.397562mm maximum circle gap still awaits human decision;
no further buffer/scale change is approved. Fresh API matrix on current density
revision, Solar, exact historical sanitary RCA, exact-SHA cloud/live and business
documents remain OPEN. No push/deploy/cloud upload. Human editing DEFERRED.
Goal ACTIVE/NEEDS_EVIDENCE. Read PHASE28I_RCP_DENSITY_REVIEW_20261016.md;
older running/checkpoint statements below are history, not current verdicts.

## Execution Checkpoint - Overview Buffer And Detail Density (2026-10-16)
Approved0.5mm overview circle buffer implemented without radius/source/scale
changes. Current combined annotation/truth/source-crop regression1001PASS74.91s,
no skips. Real API4case matrix on the preceding density revision:1PASS3FAIL
422.67s. The2floor3P case passed687CAD truth checks,download/ORM/parity and
consumed DXF/PIPE hash agreement; all4owned projects independently cleanup0.
Wet-core then advanced past E-201 into an overfull43label E-201-Z03 detail.
Density-based source-zone splitting and preserved original room boundary
context now implemented; full same-source replay is running, not yet accepted.
Basic1:150 overview remains geometrically impossible at0.5mm: maximum gap
0.397562mm. Pending human choice: larger sheet/true1:100 versus explicit0.3mm
exception. Do not silently change scale, circle size or minimum clearance.
Read PHASE28I_RCP_DENSITY_REVIEW_20261016.md and immutable receipts. Native,
fresh full API matrix, historical exact sanitary RCA and exact-SHA cloud/live
remain OPEN. Goal ACTIVE/NEEDS_EVIDENCE; no push/deploy or cloud upload.

## Approved Overview Circle Buffer - 2026-10-16
Human answer: use0.5mm ONLY around schematic circles in overview, with tests
measuring actual paper distance. Actual symbol radius/ink, source positions,
engineering scale, names/numbers and circuit ordering must not change.
Rectangular/text buffers remain1mm; default/full-detail routing remains1mm.
No actual ink collisions, shared leader trunks or unreadable names allowed.
Apply consistently to static rail measurement, hints, joint search and final
actual-DXF metrology; do not shrink circles or increase the sheet search budget.
This supersedes the old1mm circular-buffer rule only in this explicit scope.
Implementation/tests are in progress, not accepted complete output.
Latest baseline API regression:1FAIL217.609s, RCP reader used the legacy generic
viewport height instead of the explicit210mm RCP zone;25/26-label full sheets
were incorrectly required to split. Preserve its failure and add24/25/26/27
boundary tests. See PHASE28I_RCP_DENSITY_REVIEW_20261016.md.
Goal remains ACTIVE/NEEDS_EVIDENCE; historical sanitary exact RCA, complete
variants/native/exact-SHA cloud/live and business documents are still open.

## Execution Checkpoint - Sanitary Order (2026-10-16)
Goal resumed after the earlier paused amendment. Approved bounded CAD scope
still applies: generation/hash fixes, then product PDF/XLSX/BOQ; human editing
DEFERRED, standards unchanged. Local order defect reproduced and fixed:
52sanitary tests,2actual artifact-parity controls and910annotation/truth tests
PASS. Actual complete-source2floor3P API case1PASS121.50s: consumed DXF/PIPE
hashes equal metadata, download parity PASS, exact owned project cleanup0.
Historical exact
hash mismatch remains NEEDS_EVIDENCE; three dense generation cases and full
native/live gates remain OPEN. No push/deploy/global PASS. Read
src/docs/outputs/PHASE28I_SANITARY_ORDER_REVIEW_20261016.md for exact scope,
retained failure and consumed-input API evidence status.

## Current Checkpoint - Variations And Native Coverage (2026-10-15)

Four-house generator matrix PASS242.72s after fixing late E/P schematic-layer
freezing: annotation now uses final plotted context before measuring local banks.
No furniture/source values/scale/targets removed or moved. Annotation/truth872
tests PASS; electrical model module144PASS. Matrix independently checks57A/E/P
annotation sheets and preserves all generated source/CAD/PDF/XLSX/parity reports.
Actual native variation2 drafting/tables PASS but SCALE FAIL on E-201-Z02/Z04:
insufficient independent wall-axis constraints. Legacy fixtures contain only
four exterior wall_segments per floor, with explicit door/roof gaps. Do not
weaken the native criterion, invent walls or call the full variation gate PASS.
Use complete authoritative source-backed variants for closure and native proof.
Native Excel uncovered false-green3P coverage: the script read the chunk
descriptor as if it were the full registry. It now uses the canonical parser
and fails empty/missing/hidden/unregistered page/cell coverage.20focused controls
PASS; actual corrected1P3pages/3P5pages checked, no split/###, support words intact.
Original zero-page3P receipt remains historical invalid coverage.
Current retained API-source ZIPa17765e4d7b7047f3e72cb02d3649ca27bff5fc3e6aef2bb0e7f9174b9f638f6:
truth PASS, fresh AutoCAD4clean roundtrips/40pages drafting/scale/tables PASS.
Four proof JSON byte-identical. Only E-201/E-202 native images changed;38others
unchanged. Two newest images/short captions added to existing vault notes.
Review src/docs/outputs/PHASE28I_VARIATION_AND_EXCEL_COVERAGE_REVIEW_20261015.md.
Full Goal ACTIVE/NEEDS_EVIDENCE. No cloud dispatch/push/deploy/phase/LOD350 PASS.
Earlier sections below are historical checkpoints, not current global verdicts.


## Current Checkpoint - Local Power Banks (2026-10-15)

The four E local-bank failures are now fixed; current two-module regression
866PASS83.05s, no skips. Power names use measured local source banks and visible
stair steps; independent readers reject remote/aligned/tiny-step banks. Separate
groups are allowed. Keep readable top/bottom banks and numerical Scale/dimension
text clear; source geometry, names, device targets and engineering scale stay.
Frozen source export ZIP30cd9f40f8f32096fe43eeeea55817ee11e25259e9c2a14df5f9e8531a3a9f1e.
The old room-bounds consumer rejected8valid local name handles; preserve its FAIL
receipt. Corrected consumer on identical ZIP passes;16negative/positive side/twist
controls keep source-overlap/outside-reservation/legacy-policy failures binding.
Four source proof JSONs and all model DIMENSION/INSERT attributes equal prior.
Fresh AutoCAD4clean roundtrips/40pages: independent drafting/scale/table PASS.
Six power native images changed; other34PNG hashes equal prior. Updated six
existing vault notes/captions and latest index; original comments/Refs retained.
Review src/docs/outputs/PHASE28I_LOCAL_SOURCE_BANKS_REVIEW_20261015.md.
Full variation/business docs/UI/live/isolation/cost/human gates remain OPEN.
Goal ACTIVE/NEEDS_EVIDENCE; no cloud dispatch/push/deploy/phase/LOD350 PASS.
Earlier checkpoint sections below are history, not the newest failure count.


## Current Checkpoint - Sanitary Joint Leaders (2026-10-15)

P collision RCA fixed by routing room/fixture leaders jointly around measured
text, while keeping readable label positions, anchors, source and scale intact.
Generated P plans/zones/details explicitly allow approved perpendicular
annotation crossings; shared trunks/self-crossings/text obstruction still fail.
Actual room-leader geometry is now included in independent native collection.
Frozen e012 export COMPLETE/truthPASS291.297s; ZIP
837c548b37e0fbe207686a897a392d47eb6b32e6ebea8abd29f10f5a98380661.
Drawing/calculation/topology/panel proof JSON remain byte-identical to prior.
AutoCAD4clean roundtrips/40pages: drafting/scale/panel/sanitary reports PASS,
zero trunks/parallel-ink/text-bound intersections. This supersedes the prior
seven-P-sheet automated failure, not human/Ref80/live acceptance.
Full focused modules809PASS/4existing E local-bankFAIL177.49s; additional
real-export/policy regressions26PASS43.92s. No skips or weakened thresholds.
All40native images hash-copied into the existing Obsidian notes with captions,
comments/Refs preserved. Source export_id remains null; this is local replay.
Next: finish E visible local staircase placement and independent native/live
bank checks, then full variation, business documents, UI/live/cost/human gates.
Goal remains ACTIVE/NEEDS_EVIDENCE; no push/deploy/phase closure.
Review: src/docs/outputs/PHASE28I_SANITARY_JOINT_LEADER_REVIEW_20261015.md.

## Human Amendment - Protect Numbers And Retain Readable Banks (2026-10-15)

Keep annotation leaders and names clear of dimension numerals, scale text and
scale-bar labels. Separate leaders/groups and extra space are allowed; there
is no requirement to join their landings or keep adjacent banks touching.
Readable existing top/bottom banks may stay unchanged. The local visible
staircase correction targets crowded/ambiguous banks; do not force every
readable top/bottom bank into a new staircase.

The producer now reserves cached paper-DIMENSION text, paper scale notes and
title-block attributes in addition to model text. The independent actual-DXF
reader checks leaders against real text in both spaces at the actual viewport
transform, including90-degree twist. The cross-discipline check rejects actual
text-ink obstruction; readable nearby leaders are allowed. Existing power-only
1mm clearance checks remain binding. Perpendicular leader crossings do not
permit crossing numerical text. Source dimensions, device positions, circuits,
names, quantities and scale remain binding.

Focused local controls:12producer and24independent reader cases PASS. Producer
controls detour around model/paper dimensions and printed1:50 notes with readable
name positions unchanged on all four sides. Reader mutations reject actual
number/scale collisions for A/E/P and0/90-degree views. Full regression/source
replay and native/live evidence must be recorded before wider acceptance.
The earlier four local-bank placement failures remain open.

Current verification: annotation235PASS/4known local-bankFAIL; full truth module
560PASS41.80s after the readable-close control. Frozen e012 replay COMPLETE/
truthPASS; ZIPfc843197c4ad6c82aeb3fd322769c3cfacb76866b0391a4dce9d421454c15c9c.
Drawing/calculation/topology/panel proof bytes equal the previous package.
AutoCAD4disciplines/40pages opened/saved/reopened/plotted. Native scale, panel
and sanitary schedule reports pass. Independent drafting still FAILS seven
P sheets:201,202,211,212,701,702,703 (15text-bound intersections; shared trunks
also remain on201/202). No additional text-clearance violations on A/E/S.
These are measured DXF text bounds plus native plots, not a human glyph verdict.
Do not inherit older native PASS. Full closure and live deployment remain
NEEDS_EVIDENCE. Review: src/docs/outputs/PHASE28I_NUMERIC_ANNOTATION_CLEARANCE_REVIEW_20261015.md.

## Human Amendment - Local Visible Staircase Banks (2026-10-15)

Reference: C:/Users/Welcome/Downloads/S__18317318.jpg. Red markup illustrates
separate parallel leaders; orange/yellow boxes locate the actual names. Markup
lengths are illustrative, not fixed coordinates or engineering source geometry.
Names AND landings must step visibly in both axes, in compact groups near the
source region. Do not send every label to the viewport/sheet perimeter. A
0.5mm name offset is not sufficient visual proof; 0.5mm is a line-clearance
baseline, distinct from name placement. Keep perpendicular crossings allowable,
but reject merged/indistinguishable parallel legs. Preserve source anchors,
names, inventory, circuits, dimensions, engineering values and actual scale.

Regression contract:
- Read emitted and reopened DXF TEXT/leader geometry, not planner success flags.
- Test visibly staggered names, not elbows only. The three-label fixture uses
  one nominal text height (3mm paper) as its visible name-step baseline. This
  is a test/design baseline, not a statutory rule or a number read from the photo.
- Hold sources, scale, transform, obstacles and available local space fixed;
  growing an unused viewport margin must not drag a feasible local bank outward.
- Keep real glyph bounds disjoint and targets traceable; mutation controls for
  aligned names, elbow-only stairs, shared trunks and wrong owners must fail.
- Apply final actual-output checks to A/E/P/S where external banks exist.
  Local unit coverage alone cannot close native/live/human review.
- Live/Cloud must use the same downloaded export and native rendered sheets,
  report sheet/source IDs and paper-space measurements, and reject absent bank
  coverage. Do not regenerate a substitute package or treat legacy PASS as proof.

Current test-only checkpoint: four new actual-producer DXF regression cases
FAIL (both sides: 0.5mm name step; 50mm outward drift under empty-margin growth).
No skip/xfail/assertion weakening. Existing 0.75mm low-level pitch tests remain
arithmetic tests, not visual acceptance. Local-bank producer correction and
independent live/native bank consumers remain REQUIRED, NOT IMPLEMENTED by
this amendment. No deploy or phase closure; retain NEEDS_EVIDENCE.

## Human Amendment - Ordered External Leader Banks (2026-10-14)

Human clarification: TEXT positions themselves must form a staircase, not a
straight column with staggered elbows alone. Left/right banks require monotone
nonzero horizontal offsets between successive name landings and ordered vertical
rows; top/bottom banks require ordered horizontal rows and staggered vertical
landings. Keep names horizontal, paired secondary IDs attached, and measured
text bounds disjoint. Mirror direction per side; choose one staircase direction
per bounded bank. Split long banks into explicitly separated groups when the
reserved band cannot contain all measured text; never hide a label to fit.
Independent DXF/native/live tests must reject an aligned text column even if
leader spacing passes, and reject a staircase of elbows with aligned names.
No fixed number of labels or character-count-only fit rule is acceptable.

This latest instruction supersedes cosmetic tolerance only for shared or crowded
parallel leader spans. Perpendicular point crossings may remain warnings;
parallel leaders must not share a trunk or appear merged in plotted output.
Use monotone staircase/fan-out banks: stagger each elbow and landing, choose
consistent L-up or L-down within a bank, mirror where appropriate, and retain
an independently traceable target for every label. Check horizontal AND vertical
legs. Internal/external labels may coexist; do not force names inside rooms.

Proposed drafting baseline (not a claimed statutory standard): 0.5 mm paper
centerline spacing and at least 0.3 mm clear ink-edge gap. Resolve actual plotted
lineweights; minimum center spacing is max(0.5, 0.3 + (w1+w2)/2) mm.
Do not default to 0.2 mm. If banks cannot fit, reserve more annotation space or
use correctly scaled enlarged sheets; never stretch source geometry or reduce
readable text. Names, anchors, scale, dimensions, circuits and calculated values
remain hard requirements.

Re-audit all A/E/P/S sheets from the frozen final ZIP and native output. Independent
actual-geometry checks must distinguish crossings from positive parallel common
spans and report sheet, source pair, orientation, spacing, ink gap and location.
Add mutations for shared trunks, too-close parallel legs, reversed bank ordering,
wrong targets and unreadable text to existing local/cloud/live file-open checks.
Native/human review must confirm orderly fan-out, not metadata alone.
The previous 40-sheet automated PASS is historical under the previous criterion;
new fan-out acceptance remains NEEDS_EVIDENCE until this audit and fixes complete.
User references: S__18300946.jpg, S__18300945.jpg and annotated E201 screenshot
codex-clipboard-09c6d3aa-fbe5-4d8a-9715-d43ef841b7e9.png. Markup is reference,
not newly generated program evidence. Keep old receipts immutable.
## Human Amendment - Annotation Readability Tolerance (2026-10-14)

Latest human approval supersedes the earlier blanket zero-crossing cosmetic
rule for annotation leaders. It does NOT authorize bypassing tests or changing
engineering truth. Allow mixed internal/external labels, modest leader
crossings and imperfect visual symmetry when every name/reference remains
readable and its target unambiguous. These are NOT electrical wire connections.
Keep text-text readability, complete source inventory, correct anchors/names,
scale/dimensions, actual circuit connectivity and calculator/ledger values hard.
No shared indistinguishable leader trunk, hidden device or invented input.
Use a larger drafting area/enlarged sheets if necessary; never stretch geometry
or relabel scale without matching viewport/title/DIMSTYLE/scale-bar truth.
A recorded minor annotation crossing is a presentation warning, not automatic
whole-export failure. Source/scale/unreadable text/wrong target remain hard FAIL.
Update producer AND independent actual-DXF/native/live consumers and existing
mutation controls together; approval metadata alone does not prove readable ink.
Local/cloud/native/live/human and all-sheet Ref80 gates remain mandatory.

## Current Execution - Local CAD/Native Gates Recovered (2026-10-14)

RCA fixed: approved annotation fallback no longer reinstates strict crossing
fences; actual near-shared ink uses native1mm model tolerance converted with
the actual viewport. Source-proven plan-zone stair geometry may be cropped;
clipped text/foreign/unproven/outside content still fails. No wiring/source/
quantity/calculator/font/scale mutation; same3.8M/64s/24plan budget.
Retained36 fixture unchanged:PASS22.39s. Full affected CAD modules957PASS,
0fail/error/skip,1107.03s; includes4-scenario source-driven variation/export
parity and large/narrow/wet-room cases. Native panel metrology mutations12PASS.
Final immutable e012 replay COMPLETE/truth PASS,120.719s. ZIP SHA
b131437f808f191d5ca3d4778bad5c6021262ac8eb899782c2e83c49110e06b0.
Actual AutoCAD4 disciplines AUDIT/save/reopen/AUDIT0errors,40pages A9/E17/P12/S2.
Independent native readback40drafting PASS,4scale reports PASS, electrical
E6027pages/152checks PASS and sanitary354checks PASS. E201 score99/overlap0,
35 approved mutual crossings warnings; P211/P212 score100/clipping error0.
These are LOCAL automated scores, not Ref80 likeness/human/engineer approval.
Source/calculation/drawing/topology/panel truth diff structured-equal to prior
same-e01262cf ZIP. Source export_id=null; transport UUID is not persisted/live.
40 new actual native PNGs copied hash-verified to existing Obsidian sheet notes;
old images/comments/Refs retained. No AI replacement, no inferred approval.
Owned local proof38,032,461bytes; vault copies15,370,620bytes; uploads/dispatch0.
Source HVAC/supply/physical-way/protection intent gaps remain OPEN.
No commit/push/deploy or full-repository/cloud/live/Ref80/LOD350/Phase PASS.
Goal ACTIVE/NEEDS_EVIDENCE. Next: business-document numeric/print correctness,
source-intent gaps, matched before/after crops, human/edit/Ref80, normal-CD
baseline/mutation/shared-export cost routing and genuine Files/UI/isolation/
cleanup/cloud gates; do not treat the recovered CAD subset as full closure.
Review: src/docs/outputs/PHASE28I_NATIVE_TRUNK_CROP_REVIEW_20261014.md.
Registry: scratch/native-trunk-crop-final-checkpoint-20261014.json.
Billing NOT_QUERIED_LOCAL_ONLY; local bytes are not monthly cost/hard cap.

## Historical Execution - Earlier Complete Local Package / Native Readback (2026-10-14)

Fixed exact cropped room11 native4000 ownership obstruction: partial power-zone
views no longer borrow a dimension from an excluded complete owner room.
Source dimension4000/definition points/overview/full-owner zone remain unchanged.
Explicit default-false actual source-circle outline policy also supports power
details; source centres/names/values/scale remain unchanged. Actual-DXF0/90
wrong-name/shifted-target+forged-dot controls remain hard FAIL.
Fresh immutable e012 replay COMPLETE ZIP, source truth PASS,106.547s.
ZIP SHA62cf978e9fd3be38f81807675151d6145360e0f3425d3587c7c0a55c116ab108.
72 selected export/scale/source controls PASS; full truth/native/rendered
contract module498PASS,0fail/error/skip. Scoped Ruff PASS. No test skipped.
Native AutoCAD4 disciplines AUDIT/save/reopen/AUDIT0errors;40pages A9/E17/P12/S2.
Exact ZIP/member/DWG/PDF/PNG binding: native scale reports4PASS; sanitary native
schedule-cell report PASS. Drafting37PASS/3FAIL: E201 near-shared leader pair
(0.007823mm paper separation), P211/P212 one clipped stair polyline each.
E20135 mutual crossings recorded as approved warnings, not wire connections.
Scores/category failures retained; not an all-sheet native/Ref80/human PASS.
Prior frozen36 annotation failure remains; full annotation NOT rerun this turn.
40 actual native PNGs copied hash-verified into existing review vault; comments/
Refs/history preserved with local drafting verdict per sheet. No AI substitutions.
Source export_id=null; local transport UUID is not a persisted/live UI export.
No source/calculator/quantity/circuit changes; HVAC/supply/protection gaps OPEN.
No commit/push/deploy/cloud dispatch/upload or full-phase/LOD350/live PASS.
Goal ACTIVE/NEEDS_EVIDENCE. Next reconcile near-trunk plotted tolerance and
prove P211/P212 intentional crop/source visibility; then remaining regression/
native/live/business PDF-XLSX/BOQ/human gates, not cosmetic zero-crossing work.
Review: src/docs/outputs/PHASE28I_NATIVE_DIMENSION_OWNER_REVIEW_20261014.md.
Registry: scratch/native-dimension-owner-checkpoint-20261014.json;
owned local proof40,862,350bytes; vault copy15,370,689bytes; uploaded/dispatch0.
Billing NOT_QUERIED_LOCAL_ONLY. This is NOT a monthly cloud cost/hard cap.

## Historical Execution - Earlier Approved Annotation Crossings / Dimension Obstruction (2026-10-14)

Implemented explicit default-false annotation crossing policy; power plans opt
in per latest human approval. Producer and independent actual-DXF/native reader
retain source/anchor/text/symbol/self/trunk checks; record permitted mutual
crossings as warnings, not wire connections or automatic whole-export failure.
Existing source mutations now run strict/approved at0/90:32PASS. Actual-DXF
reader13PASS; existing4 exports+20paper/scale+16source controls40PASS(163.03s).
Full annotation188=187PASS/1FAIL; frozen36 unchanged and still fails shared-route
planning at64s. Approved crossing does not hide this remaining failure.
Fresh e012 replay progresses past E201 annotation generation, then FAIL E202-Z01.
Exact capture: C-17 AC in Bedroom1 anchor lies in native DIMENSION4000 text
(handle1F59, A-DIMS-F2-PWRZONE01). No new ZIP/E201 readback/native/human PASS.
Next inspect dim_id/call order and move dimension presentation while retaining
4000/source definition points/actual scale; do not suppress a numeric obstruction.
No source/quantity/position/calculator changes; same3.8M/64s/24plan budget.
No deploy/upload/Phase/LOD350/Ref80/native/live/human PASS; HVAC/supply gaps OPEN.
Goal ACTIVE/NEEDS_EVIDENCE. Review:
src/docs/outputs/PHASE28I_APPROVED_ANNOTATION_CROSSINGS_REVIEW_20261014.md.
Registry: scratch/annotation-crossing-approved-checkpoint-20261014.json.
Older execution records below are historical, not current-code acceptance.

## Historical Execution - Rejected Inverse Trial / Export Regression Recovered (2026-10-14)

Inverse blocker repair passed small0/90/context controls but regressed all4
existing whole-export sentinels (20paper checks passed,4export FAIL). Exact
trial core/tests/source receipts preserved; removed only owned inverse branch
and3 trial controls. Original181 test bytes restored SHAef98964e3dc70a411da76e0114607fc184f43b34e256775577fabead3e4e1ebd.
Final restored annotation181=180PASS/1FAIL,0error/skip; mandatory36 still time64s.
Existing4 whole exports+20paper/scale checks24PASS(223.76s), no weakened fixture.
Fresh immutable e012 source still FAIL E201 after24plans,1,762,895states,
88.703s whole exporter; no state/time-budget exhaustion, no ZIP/native image.
Retained final geometry gate and3.8M/64s/24plan policy. No source/quantity/
font/scale/calculator changes. Inverse prioritization is rejected, not accepted
from small controls; next work must prove whole-scene compatible domains.
Electrical RCA recheck13PASS remains panel-only; HVAC/supply source gaps OPEN.
No deploy/upload/Phase/Ref80/native/live/human PASS. Goal ACTIVE/NEEDS_EVIDENCE.
Review: src/docs/outputs/PHASE28I_INVERSE_CUT_REPAIR_REVIEW_20261014.md.
Registry: scratch/inverse-cut-checkpoint-20261014.json (owned bytes/hashes;
cloud uploads/dispatch0,billing NOT_QUERIED_LOCAL_ONLY).
Older execution records below are historical, not current-code acceptance.

## Historical Execution - Final Route Output Gate / Rejected Cut Hints (2026-10-14)

Every completed joint return, including greedy fallback, now checks actual
source anchors/landings/bounds/simple cardinal geometry/fixed ink/circles and
bilateral inter-leader clearance. Real greedy float-contact RED and5 corrupt
selection RED controls now fail closed; valid output control retained.
Original174 cases unchanged; added7 final-output cases. Final181=180PASS/1FAIL,
0error/skip. Existing4 whole-export sentinels+20paper/scale checks PASS(336.64s).
Mandatory36 remains FAIL64s/2,019,879states; no fixture/assertion weakened.
Dynamic blocker-dogleg trial and5 owned trial controls removed after actual
source/frozen failures; exact .py.txt snapshots/failed receipts retained.
Independent audits found no direct fixed-endpoint/tail contradiction in36/35;
this excludes one simple cause, NOT a route PASS or feasibility proof.
Final e012 export still FAIL E201 at rail_reflow_complete,1,400,480states,
observed65.157s cooperative check/146.140s whole export; overrun rejected.
Same3.8M/64s/24plan/CSP policy; no source/font/scale/quantity/calculator change.
No ZIP/new native image, deploy/upload or Phase/Ref80/live/human PASS.
Measured owned local evidence19,922,729bytes; Actions/GCS upload/dispatch0;
billing NOT_QUERIED_LOCAL_ONLY. Goal ACTIVE/NEEDS_EVIDENCE; HVAC/supply gaps open.
Next: richer compatible multi-bend domains for actual simultaneous cuts,
not more budget, hidden labels, relocated equipment or an easier fixture.
Review: src/docs/outputs/PHASE28I_JOINT_OUTPUT_SEAL_REVIEW_20261014.md.
Checkpoint: scratch/joint-output-seal-checkpoint-20261014.json.
Older execution records below are historical, not current-code acceptance.

## Historical Execution - Joint Rail Feedback / Exact Collision Matrix (2026-10-14)

Power annotations now feed structured joint conflicts back into measured rail
placement; source labels/anchors/fonts remain unchanged. Failed own ink is
discarded without touching existing notes. One3.8M-state/64s budget,2+6+8+8=24
plans and the same total CSP ceiling cover all layouts. Fixed source ink/static
costs/prepared placement reused only within one unchanged sheet invocation.
Candidate masks precompute segment geometry once and require both directional
float-clearance checks; real1mm/nextafter RED control now passes.
Final annotation174=173PASS/1FAIL,0error/skip; mandatory36 exceeds3.8M at62.516s.
Existing4 whole-export sentinels+20scale/geometry checks PASS(210.97s);
full electrical-model/panel130PASS(50.04s). Not full890/native/live acceptance.
Final e012 source still FAIL E201 after4layouts/24plans,1,762,895states,
87.422s whole export; no time/path-budget exhaustion, no ZIP/new native image.
Preparation timing disproved text-layout bottleneck; exact matrix removed
repeated pair geometry but cannot create a compatible domain. Next: actual
simultaneous-cut route/placement alternatives, not more budget or fewer labels.
Frozen source/calculator values unchanged; HVAC/supply RCA gaps remain OPEN.
Measured owned local evidence41,718,572bytes; Actions/GCS upload/dispatch0;
billing NOT_QUERIED_LOCAL_ONLY. Goal ACTIVE/NEEDS_EVIDENCE, no deploy/Phase PASS.
Review: src/docs/outputs/PHASE28I_JOINT_RAIL_FEEDBACK_REVIEW_20261014.md.
Checkpoint: scratch/joint-rail-feedback-checkpoint-20261014.json.
Older results below are historical and not current-code acceptance.

## Historical Execution - Exact Path Cache / RCA Recheck (2026-10-14)

Exact-equivalent completed path queries are cached locally(max256); budget
errors are never cached and one-attempt/legacy policies remain unchanged.
Actual before capture79calls/63unique; after cache0duplicate calls. Rejected
14mm all-unused-landing spacing broke4export sentinels; restored8mm and
actual selected-ink assertions. Final4SLD sentinels PASS,20scale mapper PASS;
full annotation162=161PASS/1FAIL,0error/skip. Retained36 still FAIL64s.
Final immutable e012 export FAIL E201/SW-C-01-3 atjoint24 attempts,
2,429,902states,104.641s; path budget not exhausted. No ZIP/new native image.
Next: joint-conflict feedback into approved mixed layout, not budget increases.
Independent electrical RCA recheck:69load placements/21circuits, Lighting and
Receptacle separate; actual panel DXF/XLSX source errors0. Blank historical
E602 was main-renderer/acceptance coupling, not missing loads. HVAC default
selection and phase aliases remain OPEN; source parity is not design approval.
Measured owned evidence14,823,051bytes, uploads/dispatch0; billing NOT_QUERIED.
No deploy/full matrix/live/native/human/Ref80/Phase PASS; Goal ACTIVE.
Review: src/docs/outputs/PHASE28I_EXACT_PATH_CACHE_REVIEW_20261014.md.
Checkpoint: scratch/exact-cache-checkpoint-20261014.json.
RCA: src/docs/outputs/PHASE28I_ELECTRICAL_SCHEDULE_RCA_20261014.md.
Older execution results below are historical, not acceptance of current bytes.

## Historical Execution - Horizontal Hints And Joint Cuts (2026-10-14)

Bounded4 exact horizontal-landing hints now cover all four rails and both
measured top/bottom glyph edges. Distinct corridors avoid sub-mm duplicates;
failed declared/generated joint domains repair actual cuts before eager pairs.
Same source/font/scale,3.8M states/64s,24-plan/CSP totals; old assertions retained.
Final annotation155=154PASS/1FAIL,0error/skip; actual scale/round-target mapper20PASS.
Retained36 still FAIL at64s. Latest whole e012 replay FAIL E201/PMP-C-21-1,
3,026,974 states/64s,108.891s whole export; no ZIP/native image or deploy/upload.
Actual profiling78 path calls found repeated expensive NO_PATH queries; verify
full query keys before caching completed results, never cache budget errors.
Then joint-conflict feedback into approved mixed placement remains needed.
Measured owned local evidence2,758,857bytes; Actions/GCS0; not a billing claim.
RCA source HVAC/supply gaps still OPEN. Four older SLD sentinels/full matrix not
rerun after this change. Goal ACTIVE/NEEDS_EVIDENCE, not Phase/Ref80/live PASS.
Review: src/docs/outputs/PHASE28I_HORIZONTAL_HINT_JOINT_CUT_REVIEW_20261014.md.
Checkpoint: scratch/joint-cut-hint-checkpoint-20261014.json. Older results below
are historical, not acceptance of the latest partial routing implementation.

## Current Execution - Rejected Routing Trials (2026-10-14)

Bend-aware lower bound and shared reverse room-port search did not close the
mandatory routes. Small correctness controls passed; full trial147 gave
146PASS/1FAIL. Actual e012 source still FAIL R-C-05-1 at3,509,909 states/64s.
All trial implementation/test additions were removed from active code after
preserving exact .py.txt snapshots and failed receipts. Active producer/tests
match previous proven-domain checkpoint byte-for-byte; restored18 focused
controls PASS. No source/font/scale/quantity or budget change, no new ZIP/native
image, no deploy/upload. Baseline4 local SLD sentinels and143PASS/1FAIL remain
the executed baseline, not re-labeled current phase PASS. Next work: layout/
domain coupling under approved mixed annotations, not repeated promotion of
these rejected search strategies. Goal active. Review:
src/docs/outputs/PHASE28I_BEND_ROOM_PORT_REJECTED_REVIEW_20261014.md.

## Current Execution - Routing Sentinel Recovery (2026-10-14)

Closed-axis interval index preserves exact collision boundaries. Verified
multiple preferred domains are selected before unnecessary detour searches;
same shared3.8M states/64s,24-plan/CSP ceilings, no source/font/scale changes.
Four existing SLD export sentinels PASS locally (350.59s total): noSolar normal,
noSolar CT metering, ready, installed. Older notes calling the CT variant EV
were inaccurate; no EV matrix claim. Final routing module144=143PASS/1FAIL,
0error/skip; controlled regressions from intermediate trials corrected with
all original assertions retained. Full890/current whole matrix NOT rerun.
Actual e012 source replay FAIL E201 R-C-05-1 in Kitchen at(2812.5,4267.5)mm,
3.8M states/58.171s; no complete ZIP. Retained36 still FAIL. Goal active;
no deploy/upload/native promotion or phase/Ref80/live/human PASS. Snapshot
source export_id=null; replay declares a local-only transport ID, not a DB/UI
export. Review: src/docs/outputs/PHASE28I_PROVEN_DOMAIN_ROUTING_REVIEW_20261014.md.
Earlier E602 and routing receipts remain historical exact evidence.

## Current Execution - E-602 Main Register Local Evidence (2026-10-13)

Goal is active per current service readback. Implemented missing/partial-way-map
3P main register: every actual circuit visible, A/B/C from source, gaps retained.
Complete physical maps retain odd/even. Summary follows actual body; balanced
continuations preserve fonts and device groups. Current frozen e012 source:
21 circuits, Connected26430.33VA/Demand24990.33VA unchanged, main rows16+5.
Final electrical model module130PASS; balanced adapters108PASS. Actual DXF/XLSX
readers clean. AutoCAD AUDIT/save/reopen/AUDIT found/fixed0, native7 pages and
152 numeric ink checks PASS locally. This is panel-only production-renderer
probe, NOT a complete public/UI export or Ref80/live/human/Phase PASS.
E201 routing, retained36 and three export regressions remain OPEN; no full890
rerun, deploy/upload or engineering source approval. Source9AC including
Parking/Hallway still requires design validation. Native XLSX print ink not
re-proven. Obsidian E602/latest index now show7 exact native panel images,
preserving old Ref/comments and clear local-only scope. Review:
src/docs/outputs/PHASE28I_PANEL_MAIN_REGISTER_REVIEW_20261013.md.
Older usageLimited/requirements-only entries describe earlier turns.

## Human Requirement - Electrical Schedule Reference Quality (2026-10-13)

Applies to the existing Goal and electrical deliverables, especially E-602.
The three user-supplied comparison images are acceptance references:
codex-clipboard-52ee5d5d-e7ff-4249-b962-5756f9bac65c.png (current output),
codex-clipboard-8fa83281-4470-48b7-be8a-88e685164aa0.png (1P reference),
codex-clipboard-92cc92b8-ca08-404a-a061-b71e8f7149f5.png (3P reference).
Re-read the corresponding Obsidian E-602 comments and embedded originals before
implementation. This addition records requirements; it does not claim a fix.

- Electrical sheets must not look less professional than the approved Ref.
  Compare hierarchy, readable plotted typography, table proportions, alignment,
  lineweights and symbol clarity at equal physical page size. Existing Ref80
  scoring is not permission for conspicuous empty or unreadable circuit bodies.
  Human visual review remains required; numerical/structural green is insufficient.
- Investigate the shown empty central circuit body from actual source through
  row generation, pagination, clipping/layers and native plot. Do not assume it
  is an intentional spare allowance or diagnose the cause from a screenshot.
  A populated panel with absent circuit rows is a hard FAIL even if totals exist.
- Make header, circuit body, phase totals, load classification and panel totals
  a coherent contiguous table. Size the body from actual wrapped rows, with
  controlled cell padding. No unexplained fixed-height void between headings
  and totals. Explicit source-backed SPACE/SPARE rows may reserve slots; retain
  their borders and labels, distinguishing unused space from installed spare
  breakers. Never invent circuits or ratings to fill the page.
- 1P uses the approved single-phase reference structure: panel metadata,
  circuit description, poles, breaker rating/type/interrupting rating, wire,
  conduit and connected load, followed by feeder and load summaries.
- 3P uses the approved opposing odd/even circuit arrangement, aligned central
  A/B/C phase columns, source-backed multipole spans, per-phase totals and load
  classification/panel summary. Do not copy reference voltages, currents,
  demand factors, phases, circuit counts or protection values into our model.
- Choose 1P/3P from each actual panel's supply configuration. Both appear only
  for distinct source panels requiring both, clearly identified; never emit two
  alternative templates for one panel as if both were applicable.
- Wrap long headings/descriptions to two or more lines as needed; increase
  row height from measured glyph bounds. Numeric cells are horizontally and
  vertically centered, with consistent units/precision. Keep established plotted
  font minima (at least 2.5 mm); do not compress glyphs or shrink to fit.
  If rows exceed usable paper space, paginate with repeated headings and panel
  identity, continuation references and correctly distinguished totals.
- Crosscheck actual displayed CAD/PDF/XLSX circuit IDs, poles, phases, loads,
  breaker/wire/conduit values and sums against the same run/model. Missing
  engineering inputs remain visible gaps. Panel schedules are NTS where
  appropriate; page readability must not change engineering or drawing scales.
- Extend existing local AND required cloud/live file-open checks to inspect
  delivered bytes and rendered pages: missing body/rows, clipped or overlapping
  text, wrong template/phase placement, incorrect totals, off-center numbers,
  and unexplained body voids must produce sheet/panel/cell-specific failures.
  Include mutations deleting a circuit row, blanking the body, shifting a number,
  shrinking text, swapping a phase and changing a total; metadata alone cannot
  pass. Native and human gates use these same exported artifacts.
- Reuse the existing export registry and critical crops/reports under the
  approved evidence budget. No extra export per oracle or full redundant upload.
  Requirements-only update; existing regression/native/live blockers stay open.

## Human Decision - Mixed Internal/External Annotations (2026-10-13)

This additive authorization applies to the existing Goal and Phase28I, not a
new phase or permission to weaken acceptance. Internal, external or mixed
annotation placement is allowed. Readability and source truth take precedence
over forcing every label inside a room or using one placement style everywhere.

- Keep readable room names/areas inside. Move colliding or unreadable labels
  to the nearest suitable outside side with a clear path and measured space.
- Arrange external labels in ordered rows or stepped landings, referring to
  the approved review images and drafting references. Each required leader
  must identify its actual room/device; no ambiguous shared trunk or crossings.
- Place text along a readable landing; do not rotate it into an unreadable
  orientation. Retain plotted font minima and actual measured glyph clearance.
- Dimension lines and annotation leaders have separate roles. A dimension may
  have a proper text gap, but its value must come from actual source geometry.
  Do not invent a dimension or substitute a name leader for a dimension.
- Do not move source devices, resize the building, distort geometry, relabel
  scale, change quantities or engineering calculations to improve appearance.
- If the sheet remains dense after external placement, use the existing
  source-backed enlarged sheets. Do not hide required items or shrink text.
- Retain approved overview codes/legend/detail links and own-symbol-edge
  targets; this decision does NOT waive required leader/identity checks.
- Keep the approved pooled resource ceiling and economical evidence policy.
  No budget increase, relaxed collision check, skipped proof or fake PASS.
- First repair routing and the three export regressions, rerun the full
  regression suite, then verify actual output/native/live and same-run
  PDF/XLSX/DXF values and scale. Missing source data remains an explicit gap.

Update scope for this turn: requirements/docs only; no renderer edit, test run,
deployment or acceptance claim. Previous failures remain open. The Goal service
currently reports usageLimited; this document update does not resume or complete
the Goal. Historical ACTIVE entries below describe earlier snapshots.

2026-10-13 measured envelopes / approved pooled search REGRESSION_OPEN:
Human approved whole-sheet pooling without more overall work. Shared cap
3,800,000 states/64s includes static rails and joint routing; no source/font/
scale/clearance reductions. Measured glyph targeted21PASS plus caller50PASS.
Broad890=881PASS/9FAIL; five observer interface failures subsequently fixed,
final targeted28PASS. Full890 NOT rerun; retained36 and three export variation
budget regressions remain OPEN. Actual unchanged e012 source FAIL E201,
R-C-05-4,3,502,977 states/64s; no complete ZIP/current native/live/Ref80 proof.
No commit/push/deploy/upload. Original goal ACTIVE. Review/checkpoint:
PHASE28I_MEASURED_ENVELOPES_POOLED_BUDGET_REVIEW_20261013.md;
scratch/pooled-sheet-budget-checkpoint-20261013.json. Older entries historical.

2026-10-13 preferred domain retention LOCAL_PARTIAL / REGRESSION_OPEN:
All verified declared power hints retained; malformed/zero hints rejected.
Whole859=858PASS/1 retained36FAIL,0error/skip/warnings. Actual unchanged35/source
still FAIL E20131/12 path exhaustions,24plans; no complete ZIP/native/live.
Measured compact3mm glyph envelope3.832879mm still gets11mm two-line pitch;
actualgap7.167121mm. Next per-source measured single/two-line reservations,
preserving font sizes/2mm clearance/legacy policies and whole-source gates.
Reverse-cut trial FAIL, not promoted. No budget increase/upload/deploy.
See PHASE28I_PREFERRED_DOMAIN_RETENTION_REVIEW_20261013.md/exact checkpoint.

2026-10-13 power landing hints LOCAL_PARTIAL / REGRESSION_OPEN:
Power side hints match declared4mm landing; remove adjacent zero segments.
Independent delivered reader rejects zero segments and retains inward errors.
Broad849=848PASS/1 frozen36FAIL BEFORE zero fix; final critical675=674PASS/
1FAIL,0error/skip/warnings. Actual unchanged35-source replay still FAIL E201:
31 path exhaustions/12 sources,24plans. Other geometry/source fields identical;
149 hints only, no complete ZIP/native/live/Ref80/all-document closure.
Existing CI controls wired; no upload/dispatch/deploy or budget increase.
Next retain verified preferred alternatives rather than only the shortest.
See PHASE28I_POWER_LANDING_HINT_REVIEW_20261013.md and exact checkpoint.

2026-10-13 continuation: approved own-outline recheck40PASS; unchanged actual35
work meter247 calls/3829440 expansions/16 path exhaustions, routing still FAIL.
Two additional full36 trials FAIL; far-visibility trial cancelled/inconclusive;
none promoted. See PHASE28I_ROUTING_WORK_METER_REVIEW_20261013.md and checkpoint.
No shared-budget approval/change, production edits, DB/upload/dispatch/deploy.

2026-10-13 routing search-budget truth LOCAL_PARTIAL / REGRESSION_OPEN:
Final critical642=641PASS/1 frozen36FAIL, no errors/skips,172.05s.
Production change ONLY error classification/counters; routes/source/scale/font/
clearance/100000 path ceiling/24 joint attempts unchanged.3 new negative controls
PASS, already collected by the existing required CI module; wiring not execution.
Frozen36 FAIL reveals path34 exhaustions/13 sources despite CSP18/864 steps.
Final actual e012... frozen API-source replay unchanged still FAIL E201:
35 requests, path16 exhaustions/7 sources, CSP184/840, plan24. Seven means SIX
devices plus Bathroom1 room label (12 boundary ports), not seven devices.
No complete ZIP/native/current35-sheet/live/Ref80/all-document closure.
All8 full36 ranking/domain/dominance/tree/grid trials FAIL and NOT PROMOTED.
Three-source cluster can route, but pair/cluster is not complete inventory proof.
Actual full exhausted-source identities/code/source/negative trials bound in
routing-budget-truth-checkpoint-20261013.json; selected local5507946bytes.
Review PHASE28I_ROUTING_SEARCH_BUDGET_REVIEW_20261013.md. Low-level bounded
geometric search/domain repair remains next, not higher limits or omitted labels.
No DB opened, upload/dispatch/deploy0; billing NOT_QUERIED; original goal ACTIVE.
Older entries below are historical, not a substitute for current complete proof.

2026-10-13 dedicated source coordination LOCAL_PARTIAL / REGRESSION_OPEN:
Dedicated AC/heater/pump/motor/EV preliminary placements now belong to the
persisted source model; raw/ref/room quantities validated, existing base
placements retained. Final source unit30PASS, provenance controls12PASS.
Final critical639=638PASS/1 frozen36FAIL, no errors/skips. Broad846=843PASS/
3FAIL was BEFORE final repair: two pump fallback repeat regressions now pass
their unchanged controls; no final full-mapper rerun claimed.
Final actual API/DB attempt4 reads12 dedicated circuit instances, pump
calc/BOQ/DB/CAD-source1, exact persisted coordinates/reference; no source
placement issues.21-circuit/12-field numeric sentinel unchanged; not printed
all-document or physical route truth. C13 new source(1333.3,6746.7)mm no longer
coincides with kitchen outlet(1500,5580)mm. Old ca8... source left unchanged.
Public FLR-PLAN-DXF still FAIL E201 joint routes24 attempts after source checks,
122.45s; pending R-C-05-1, conflict R-C-05-4 with pump/switch/outlet routes.
no complete ZIP/native/new35-sheet images/live/Ref80 closure. Current broad
unfiltered regression verdict is in dedicated-placement-broad-20261013.xml,
not inferred from unit controls. Placement host/height/physical clearance/
physical route remain needs_data; existing centroid route estimate unchanged.
Cross-project reference numbering/minimum-wire questions OPEN. Existing CI
job adds cheap placement controls; wiring only, no extra upload/timeout.
Owned API projects0, owned PostgreSQL stopped; uploads/dispatch/deploy0.
Review PHASE28I_DEDICATED_SOURCE_PLACEMENT_REVIEW_20261013.md and exact-content
dedicated-placement-final-checkpoint-20261013.json. Original goal ACTIVE.
Older entries below are historical; new source checks are not full acceptance.

2026-10-13 nearest rail / own-circle / sanitary-fit LOCAL_PARTIAL:
Unaccepted packing-primary-cost experiment WITHDRAWN; retained dense top/bottom
assertions restored unchanged. Final609=608PASS/1 frozen36FAIL, no errors/skips.
Actual own visible ring ports now supported only for centre-blocked compact
E201/E202 overviews; source centres/IDs/sizes unchanged, details retain centre
targets. Independent raw-primitive reader rejects wrong/hidden/off-ring/inward
targets; BYLAYER/BYBLOCK/BYOBJECT inheritance and opaque overrides checked.
Sanitary information55mm matches real title/warning bounds; usable body163mm;
existing oversized overview100/zones50/detail25 package controls2PASS, no font/
padding/allowed-scale relaxation. Full fresh mapper/native/live not rerun.
Actual sourceca8... unchanged still FAIL E201 R-C-04-7: C13 AC Kitchen and
receptacle share(1500,5580)mm. Own ring is enclosed by real other-device ink;
do not ignore obstacles or move frozen source in renderer. Next source-owned
preliminary placement coordination/new actual API run, with count/route/host
truth. Review PHASE28I_OWN_CIRCLE_AND_SANITARY_FIT_REVIEW_20261013.md; exact
hashes/cost in power-outline-checkpoint-20261013.json, selected local3538606bytes.
Uploads/dispatch/deploy0. Complete actual ZIP/Ref80/same-run documents/native/
live/human closure OPEN; original goal ACTIVE. Older entries are historical.

2026-10-12 packed travel / dedicated quantity LOCAL_PARTIAL / REGRESSION_OPEN:
Final critical572=569PASS/3FAIL; full mapper221=218PASS/3FAIL, no skips/errors.
Packing policy UNACCEPTED: two retained dense top/bottom caller assertions fail
and are now required CI controls; frozen36 routing and oversized P201 fit FAIL.
Old frozen sourcef6... INVALID: C21 calculation1/BOQ1 but physical6;
independently rejected before rendering, never repaired in place.
Final actual API/DB sourceca8c... reads12 dedicated circuit counts; pump1/
calculation1/BOQ1,82 devices. Export still FAIL E201 R-C-04-1 static rail access
at1:100; no ZIP/native/live proof. Same-prompt device geometry/circuits agree
between two API runs, but reference numbering changes: determinism OPEN.
Mapper repeat provenance/idempotence repaired;12 count/provenance and2 dense
caller cases wired in existing CI job (not cloud execution). Both owned API
projects0, PostgreSQL stopped. Historical geometry parity/native35 do NOT prove
old physical quantities correct. Review PHASE28I_PACKED_TRAVEL_AND_QUANTITY_
REVIEW_20261012.md; exact hashes/local byte ledger packed-travel-quantity-
checkpoint-20261012.json. Uploads/dispatch/deploy0; Ref80/same-run all-document/
live/human closure OPEN; original goal ACTIVE.

2026-10-12 HUMAN_APPROVED overview outline targets:
E201/E202 overview leaders may terminate on the actual visible outline of
their own source-linked device, not only its centre. No device location, ID,
quantity, symbol size, load or BOQ change. Source-backed1:50 details retain
full names/references/independent leaders. Approval is not implementation or
native/live acceptance; independent target/identity/clearance controls required.
Earlier unanswered-preference entries below are historical and superseded.

2026-10-12 retained power route options LOCAL_PARTIAL / REGRESSION_OPEN:
All already-computed measured-edge/room-port alternatives retained in joint
domains without extra searches per expansion or increased limits. Final556:555PASS/1 retained
frozen36FAIL; actual API37 still FAIL24. Serialized source/658 physical/718
model/12 room values/source shapes unchanged; five mutations rejected;1:100.
Global selector pump/left-side conflicts precede final greedy-error pair;
reciprocal/local-cut/ranking experiments remain diagnostics, not implementation.
All handles terminal; no full ZIP/native/Ref80/live/all-doc closure or upload/
dispatch/deploy. Review PHASE28I_RETAINED_POWER_ROUTE_OPTIONS_REVIEW_20261012.md;
checkpoint power-all-detours-final-checkpoint-20261012.json. Goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 power legend band LOCAL_PARTIAL / REGRESSION_OPEN:
Three-column English legend and detail links reuse the existing lower key band;
information60mm/body158mm restored, actual API overview now1:100, not1:150.
Source-centre static access failure cleared without moving devices/altering
symbols or1mm clearance. Full37 joint plan still FAIL24 (63fe3c6d blocked by
e722d031); returned two-source paths/hints do NOT complete the global set.
Focused38PASS, independent footer3PASS, rotated2PASS; final critical555 cases
554PASS/1 retained frozen36FAIL, no skips/errors. Physical658/model718/printed
room12/source shapes equal, five mutations rejected; not all-document parity.
All handles terminal. No current full ZIP/native/Ref80/live/all-document proof.
Review PHASE28I_POWER_LEGEND_BAND_REVIEW_20261012.md; checkpoint selected local
receipts2162369bytes, uploads/dispatch/deploy0. Goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 source admission / glyph fit LOCAL_PARTIAL / REGRESSION_OPEN:
Compound declaration/legend erasure now checked from source size/actual scale;
final truth458PASS, delivered-byte tampering1PASS; no missing-layer crash.
Measured vertical/horizontal glyph landings repaired; physical A3 fit shared
by renderer and crop contract; locked padding1.05 (old reviewer1.15 corrected).
E201/E202 code overviews now always have1:50 full-name source details, including
small floors. Tuple/asdict blind test replaced with real JSON readback.
Rotated source scenarios2PASS; focused31PASS; final critical555 cases554PASS/
1 retained frozen36FAIL. Broad760 intermediate751PASS/9FAIL, no skips/errors;
missing-layer failure subsequently fixed, not a full post-guard mapper rerun.
Actual API source still fails static access at1:150:43 device+5 room callouts;
switch6a814dfb is close to outlet2691488b's expanded ink. No source moved.
Physical658/source symbol shapes retained; all printed room values NOT proved
because failure precedes text emission. Outline-target preference asked async,
not applied without human answer. All handles terminal; uploads/dispatch/
deploy0. Review PHASE28I_SOURCE_ADMISSION_AND_GLYPH_FIT_REVIEW_20261012.md and
power-admission-fit-checkpoint-20261012.json. Goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 linked power overview LOCAL_PARTIAL / REGRESSION_OPEN:
Human-approved E201/E202 codes + plotted English legend + explicit1:50 links
implemented; existing source zones force every device's full-name paper leader.
Independent truth/native readers and required CI gain controls; wiring only.
Focused28PASS; final751 cases742PASS/9FAIL, no errors/skips. Three failures
include power leader-to-glyph misses/overview coverage; others routing blockers.
Actual37 still FAIL24, no complete ZIP;658 physical rows/718 model entities/
12 room values/source shapes equal, five mutations rejected. Compound deletion
of overview mode plus legend/links admits a component-level bypass: confirmed,
not full ZIP/live proof. Close admission, compact landing/fit and joint routing
before deploy. Review PHASE28I_LINKED_POWER_OVERVIEW_REVIEW_20261012.md.
All owned test/replay handles terminal; uploads/dispatch/deploy0. Original
goal ACTIVE/NEEDS_EVIDENCE; no Ref80/native/current35/all-document/live closure.

2026-10-12 HUMAN_APPROVED power overview presentation amendment:
E-201/E-202 whole-floor overviews may use readable physical device references,
a plotted legend with full English names, and explicit links to source-backed
1:50 enlarged sheets. Every device must retain its physical ID, location and
numbers; every enlarged device needs its full name, reference and independent
leader. Compact mode is allowed only with complete, verified enlarged coverage,
not a metadata-only declaration or a missing-detail fallback. Geometry remains
1:1 mm; loads/routes/BOQ and other disciplines/RCP are unchanged. Independent
DXF/native/live consumers must reject missing links/details, wrong labels,
scale, omitted devices and unreadable overlaps. Implementation and current
complete ZIP/native/live proof remain NEEDS_EVIDENCE; original goal ACTIVE.


2026-10-12 horizontal depth rotation LOCAL_PARTIAL: equal-X top power ties
now preserve the 90-degree right-rail depth order; legacy/strict X unchanged.
Red1FAIL/3PASS -> final full528 cases527PASS/1 retained frozen36FAIL, no skips.
Retained source26 corridor-hint hypothesis disproved: all hints empty, paths
unchanged/18 conflicting pairs. Fresh actual37 still FAIL24 and all37 placements
unchanged;658 physical records/12 room values equal, five mutations rejected.
All final replay producer hashes bound, not current complete ZIP/native/Ref80/live.
Review PHASE28I_HORIZONTAL_DEPTH_ROTATION_REVIEW_20261012.md; local receipts
2415021bytes, uploads/dispatch/deploy0. Original goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 own landing clearance LOCAL_PARTIAL: actual C-03 path can return
within0.05mm of its own4mm landing, invisible to older fixed/pair checks.
Router red4 -> focused7PASS; independent DXF reader red4FAIL/4PASS -> final
433 truthPASS and focused24PASS using actual viewport units at1:50/1:150,
0/90. Earlier router/old-reader516 cases515PASS/1 frozen36FAIL, not a final
combined run. Retained32 paths now reveal two near-landing violations.
Actual37/local26 still FAIL24;658 physical/source shapes and12 room values
unchanged. New native drafting predicate is wired, not deployed; file-open
truth is a separate stage. No ZIP/native35/Ref80/live closure or uploads.
Review PHASE28I_OWN_LANDING_CLEARANCE_REVIEW_20261012.md; original goal ACTIVE.

2026-10-12 power rail reflection LOCAL_PARTIAL: strict Y ordering retained,
equal-Y left/right depth order now mirrors under the power opt-in policy;
legacy sanitary unchanged. Red1 -> focused10PASS; final truth/annotation
511PASS/1 frozen36FAIL, no skips/errors. Actual37 and existing SLD scenario26
still FAIL24;26 individual routes and three failed-owner pairs are clear,
but complete joint layout is NOT proved. Physical658/source shapes/room12
unchanged; five corruptions rejected. Cooperative-cut trial failed and was
removed; router restored exactly. No ZIP/native35/Ref80/live/deploy closure.
Review PHASE28I_POWER_RAIL_REFLECTION_REVIEW_20261012.md; goal ACTIVE.

2026-10-12 power dimension source access LOCAL_PARTIAL: actual oversized
E201 source91edd622 is blocked by room-5-width3400 native glyph, not a rail
endpoint. Power dimension placement now avoids tagged devices at unchanged
paper clearance; endpoints/values/symbols remain. Native-font red4 -> final
readback7PASS; routing/truth509PASS/5FAIL; architecture169PASS, no skips/errors.
Oversized mapper now reaches joint routing but FAILs; actual37 FAIL24 remains.
Physical658/source shapes/printed room12 equal, five corruptions rejected.
Required CI gains four cheap cases, no extra job/upload/timeout; wiring only.
No current complete ZIP/native35/Ref80/all-document/live/deploy closure. Review
PHASE28I_POWER_DIMENSION_SOURCE_ACCESS_REVIEW_20261012.md. Original goal ACTIVE.

2026-10-12 missing-layout consumer LOCAL_SCOPED_PASS: three demonstrated
KeyError sites now return named FAIL checks for missing A/RCP/power/sanitary
plan or wet-detail sheets. Red5+12 -> final truth425PASS and delivered-byte
mutation test1PASS. Four actual cached ZIP controls reject missing sheets with
stored proofs intact; cached baseline remains FAIL under newer contracts.
No full mapper rerun or drawing/source/scale change; actual E201 routing and
Ref/native/all-document/live gates still OPEN. Existing live reader uses the
same verifier, but wiring is not deployed execution. Review PHASE28I_MISSING_
LAYOUT_CONSUMER_REVIEW_20261012.md; uploads/dispatch/deploy0. Goal ACTIVE.

2026-10-12 power static rail travel LOCAL_PARTIAL / REGRESSION_OPEN: actual
fixed glyph/circle paths guide four-side allocation; focused17PASS includes two
omission controls. Broad annotation82PASS/1 frozen36FAIL; mapper185PASS/6FAIL;
shared584PASS, all terminal/no skips. Actual source37 still FAIL24, no ZIP.
Geometry658/source blocks/printed room12 unchanged; five corruptions rejected.
Static travel about0.95% shorter is NOT joint quality proof. Missing-layout
truth-reader error and power/package failures remain open; do not assume they
are inherited. Review PHASE28I_POWER_RAIL_TRAVEL_REVIEW_20261012.md. No uploads,
dispatch, deploy or new Obsidian35/native/Ref80/LOD350 closure. Goal ACTIVE.

2026-10-12 room access placement LOCAL_PARTIAL: power room labels preserve one
already-clear source departure without reserving every ray. Actual-font/helper/
caller0/90 and four omission controls pass. Current regression733PASS/retained
frozen36FAIL1; actual source37 requests still FAIL24. Dining Room moves to a
visible paper callout;658 physical rows/source symbol shapes and12 actual printed
room values unchanged, five corruptions rejected. Not all entity bytes equal,
not complete CAD/PDF/XLSX parity. Next joint room ink/rail side/leader selection;
no retry/clearance/font reduction. Review PHASE28I_ROOM_ACCESS_LAYOUT_REVIEW_
20261012.md; uploads/dispatch/deploy0, original goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 power corridor diagnostics LOCAL_PARTIAL: optional source-leg guard
validated at0/90 with bad inputs, real boxes/circles and omission mutations.
Final annotation62PASS/retained36FAIL1; trial related modules584PASS are a separate
experimental code state. Candidate expansion did not complete actual E201 and
was removed. Failed-source719model entities/all blocks/numbers unchanged;
not full document parity. Actual ink owners Kitchen/9.0m2 and DIMENSION3000 leave
1.465010mm local clear interval at1mm clearance; not infeasibility proof.
Next coupled room/dimension/leader placement, not more retries. Evidence17files
2639589bytes; uploads/dispatch/deploy0. Review PHASE28I_POWER_CORRIDOR_DIAGNOSTIC_
REVIEW_20261012.md. No new actual ZIP/native/live/Ref80/LOD350 closure; goal ACTIVE.

2026-10-11 exported default plot contract LOCAL_PARTIAL: source layouts now
pin High Quality Print and installed ISO_full_bleed_A3 landscape media.
Native reopen preflight checks every saved layout before publish; final
consumer rejects matching clean-view receipts with wrong source plot settings.
Red8FAIL/3PASS -> green11PASS; critical636PASS/actual36FAIL1; final consumer194PASS.
Four existing variations and six source proofs unchanged;18DXFs/72 mutation controls.
Fresh A8/E9/P7 native drafting/scale/sanitary cells24PASS; default P701 no
plot-device override170mm->169.978901mm at unchanged0.05mm tolerance.
265 owned local evidence files23543116bytes, uploads/dispatch/deploy0.
Review PHASE28I_DEFAULT_PLOT_CONTRACT_REVIEW_20261011.md; original goal ACTIVE.
Not actual-house35/Ref80/same-run-all-documents/live/LOD350 closure.

2026-10-11 native PublishExecute precision LOCAL_PARTIAL: existing native gate
now explicitly uses High Quality Print without changing source geometry or
0.05mm tolerance. Frozen A8/E9/P7 native AUDIT/DWG/reopen/plot and independent
drafting/scale/sanitary cells24PASS. P701170mm->169.978901mm, P702168mm->167.968074mm.
Final focused102PASS; critical454PASS/1 retained actual36 routingFAIL. Production
loader keeps SECURELOAD enabled and restores bounded TRUSTEDPATHS before publish.
Native trial directories33030774bytes including retries, uploads0, deploy0.
Not actual-house35/Ref80/same-run-all-documents/live/LOD350 closure. Review
PHASE28I_NATIVE_PUBLISH_PRECISION_REVIEW_20261011.md. Original goal ACTIVE.

2026-10-11 native parallel-wall metrology LOCAL_PARTIAL: source wall separation
now constrains the transverse axis; no room/crop edge substitution or tolerance
change. Reader/live-consumer controls80PASS; critical453PASS/actual36FAIL1.
Frozen P702 local scalePASS; P701170mm->169.947163mm FAIL retained at0.05mm.
Existing24-page native bytes reused, draftingPASS; no current actual-house ZIP,
live/deploy/Ref80/LOD350 closure. Precision-v1 override invalid, v2 verified but
same cropFAIL; neither is acceptance. Review
PHASE28I_NATIVE_PARALLEL_WALL_REVIEW_20261011.md. New local evidence1081536bytes,
uploads0. Original goal ACTIVE.

2026-10-11 power search policy LOCAL_PARTIAL: goal-directed ties scoped to joint
power; legacy caller interface restored. Critical439PASS/actual36FAIL1; existing
four variations PASS, six proofs unchanged all4. Old-priority mutations exhaust
100001 states versus current1204 at0/90; ceilings unchanged. Fresh native24
draftingPASS, P701/P702 physical wall-scale FAIL retained. Actual source replay
still E201 SW-C-01-1 FAIL24; no complete ZIP/live/deploy/Ref80. Review
PHASE28I_POWER_SEARCH_POLICY_REVIEW_20261011.md. This continuation13677754 local
evidence bytes; all search-policy trials22509096; uploads0. Original goal ACTIVE.

2026-10-11 wet-detail source crop LOCAL_PARTIAL: independent source subdivision
repair restores all4 variations; rotated/deleted/hidden/frozen/nonplot controls
promoted into existing CI. Controls85PASS, critical437PASS/1 actual36 routingFAIL;
actual ZIP mutations10 rejected, six proofs unchanged in all4 cases. Native24
draftingPASS; P-701 clipped length error0.052837mm and P-701/P-702 wall-axis FAIL
retained at0.05mm tolerance. Review PHASE28I_WET_DETAIL_SOURCE_CROP_REVIEW_20261011.md.
Local evidence11847756bytes, uploads0; no live/deploy/Ref80/LOD350 closure. Goal ACTIVE.

2026-10-11 wet-detail wall candidate NOT ACCEPTED: selection/mutation controls
13PASS and subdivision1PASS; critical352PASS/1 retained actual36 routingFAIL.
Variation scenario2 P-701 parent-wall oracle FAIL5/4; source-subdivision versus
viewport relevance unresolved. Two captures only, no new native/live/deploy.
Previous native-axis P-701/P-702 FAIL retained. Review
PHASE28I_WET_DETAIL_WALL_CONTEXT_REVIEW_20261011.md; goal ACTIVE, no Ref80/LOD350.

2026-10-11 native crop/source context LOCAL_PARTIAL: nonplotted clipping
false failure repaired; sanitary zones keep complete room outlines/names together
and preserve physical walls/fixtures. Existing truth checks every overview/zone
against source rooms; paired deletion and hidden fixture rejected. Legacy A-ANNO
label regression caught red and restored. Frozen48 controls and four-scenario
variation PASS; critical352PASS/1 retained actual36FAIL, no skips. NativeA8/E9/P7
draftingPASS, P-701/P-702 wall-axis scale proofFAIL; six immutable proofs unchanged.
Review PHASE28I_NATIVE_CROP_SOURCE_CONTEXT_REVIEW_20261011.md. No current full
actual-house ZIP/deploy/live/upload/Ref80/LOD350 closure. Original goal ACTIVE.


2026-10-11 power-zone visibility LOCAL_PARTIAL: E-201 and its source zones
shared PWR layers, plotting duplicate ink. Source-scoped PWRZONE roles now
isolate each view; exact first-case collisions49->0, foreign ink125/82/86->0.
Four-scenario variation PASS; immutable six source proofs unchanged. Existing
Cloud/native consumer rejects old ZIP and forged clean receipt. Before/after
native A8/E9/P7 plotted; full native drafting/metrology still FAIL (E-201-Z02,
P-211,P-701/P-702). Critical319PASS/1 retained actual36 FAIL. Review
PHASE28I_POWER_ZONE_VISIBILITY_REVIEW_20261011.md. No live/deploy/upload;
Obsidian actual-house snapshot unchanged. Goal ACTIVE, no Ref80/LOD350 closure.

2026-10-11 constrained rail admission LOCAL_PARTIAL: captured26-label mapper
scenario previously rejected Air-conditioning unit38.81mm when flexible labels
filled its only legal bands. Power-only constrained-first recovery now places
all26; names/anchors/8mm gaps retained; prior feasible36 allocation unchanged.
Omission mutation rejected. Full critical315PASS/1 retained fixed36 FAIL;
selected mapper15PASS. Full target generator still E-201 joint routing FAIL24,
pending17; not an SLD/package PASS. Review PHASE28I_CONSTRAINED_RAIL_ADMISSION_
REVIEW_20261011.md. No current ZIP/native/live/Ref80/deploy/upload. Goal ACTIVE;
next coupled route feasibility/source-backed overflow, not hidden labels.

2026-10-11 nearest-boundary priority LOCAL_PARTIAL: wrong-side top/bottom
regression13PASS/2FAIL ->15PASS; omission mutation rejects both new cases.
Actual full source still E-201 FAIL24/SW-C-01-1,pending42; no complete ZIP.
Serialized source/modelspace/blocks/36 anchors unchanged,1:100,72 lines>=2.5mm.
Final critical313PASS/1FAIL; full mapper179PASS/6FAIL, no skips. Fixed36,
paper rail overflow and E-201 variation collisions remain; no regression-free
claim. Details: PHASE28I_NEAREST_BOUNDARY_PRIORITY_REVIEW_20261011.md.
No native/live/Ref80/deploy/uploads. Goal ACTIVE; next couple label placement
with route feasibility, not more retries or hidden labels.

2026-10-11 power rail rebalance LOCAL_PARTIAL: actual36 travel5361.68->4743.91mm,
source anchors/modelspace/blocks unchanged,diagnostic viewport1:100 and72 text
lines>=2.5mm.40 focused annotation/265 truth/4 rotation PASS; fixed36 blocker
not hidden in normal CI. Actual full generator still E-201 FAIL24/SW-C-01-3,
pending14; no current ZIP/native/live/Ref80/deploy. Review
PHASE28I_POWER_RAIL_REBALANCE_REVIEW_20261011.md. Goal ACTIVE. Next joint
placement/source-geometry feasibility, not merely shorter labels or more retries.

2026-10-11 actual36 power gate FAIL: exact source fixture rejects complete
E-201 routing;39 annotation/265 truth sentinels pass separately. Current router
replay FAIL24/223.156s. Pair-only trial also FAIL and was removed. CI Required
includes both critical modules in its existing document job, no new uploads/
jobs/timeouts. Review PHASE28I_ACTUAL_POWER_CONFLICT_GATE_REVIEW_20261011.md.
Next joint rail placement/routing, not more fixed-order attempts. Goal ACTIVE;
full source/ZIP/native/Cloud/Ref80 and original closure remain incomplete.

2026-10-11 self-landing/serialized oracle LOCAL_PARTIAL: actual R-C-04-3
backtracking fixed, independent1/36 PASS only. Final304 PASS, rotation19 PASS;
own-polyline corruptions now fail existing DXF/native Cloud reader locally.
Actual isolated RCP two floors pass current oracle. Complete36 pre-fix replay
CANCELLED for verified landing defect, not timeout or PASS; resource risk
remains. Current whole source/ZIP/native/Cloud/Ref80 UNPROVEN, goal ACTIVE.
Review PHASE28I_SELF_LANDING_AND_DXF_ORACLE_REVIEW_20261011.md. Next profile
and complete joint routing; do not reduce inventory/clearance/scale/fonts.

2026-10-11 power boundary admission LOCAL_PARTIAL: isolate power retries after
actual E-101 regression; source E-101/E-102 restored at1:100/zero metrics.
Real25-request fixture, final298 PASS/no skips, mutations rejected. Full
source still FAIL E-201/24 with81 queued plans; no current ZIP/native/deploy.
Review PHASE28I_BOUNDARY_PRIORITY_AND_RCP_ISOLATION_20261011.md. Goal ACTIVE.

2026-10-10 provisional-hint repair LOCAL_PARTIAL: routing34/truth262 PASS;
mutation rejected. Actual36 frozen replay still FAIL24,19 plans pending.
Review PHASE28I_CONFLICTING_HINT_REVIEW_20261010.md. Next inspect joint rail
placement/routing; E-201 not closed. No full native/live/deploy/Ref80 claim.

2026-10-10 joint FIFO retry LOCAL_PARTIAL: routing33/truth262 PASS, mutation
rejected; actual36 frozen requests still FAIL24 at Water pump,9 plans pending.
Review PHASE28I_JOINT_FIFO_REVIEW_20261010.md; repair joint reservation/placement
geometry next, not more attempts or reduced text. No native/live/deploy claim.

2026-10-10 reservation retry LOCAL_PARTIAL: stale future path regression and
mutation verified; routing32 PASS. Actual36 frozen paper replay still FAIL24,
407.89s; E-201 not closed. Error diagnostics now expose source/blocker chain.
Review PHASE28I_JOINT_RESERVATION_REVIEW_20261010.md; no native/live/deploy claim.

2026-10-10 source-driven power zones LOCAL_PARTIAL: automatic oversized-floor
contracts now active, full overview retained, zone scale50/fail-closed. Missing
ALL zones rejected independently from source WCS dimensions. Final262/10 PASS
without skips; actual frozen source contract has4 zones, not full-house output
proof. E-201 overview routing/native/live/Ref80 remain OPEN. Review
PHASE28I_POWER_AUTO_ZONE_REVIEW_20261010.md; goal ACTIVE, no deploy/uploads.

2026-10-10 power-zone authority LOCAL_PARTIAL: actual device coverage/visibility/
scale and source-crop room inventory now checked; overview cannot be replaced
by last zone. Partial room labels/outlines omitted only in zones, physical
walls preserved. Truth260/source-RCP10 PASS/no skips; source-driven required
zone contracts/missing-all-zones control and full native/live remain open.
Review PHASE28I_POWER_ZONE_AUTHORITY_REVIEW_20261010.md; original goal ACTIVE.

2026-10-10 power-zone source foundation PARTIAL: explicit validated WCS power
crops now supported; complete device+label groups selected together. Ten
source/RCP tests PASS/no skips. Auto zone contracts remain disabled pending
atomic room/device coverage oracles; no actual1:50/native/live/Ref80 PASS.
Review PHASE28I_POWER_ZONE_SOURCE_FOUNDATION_20261010.md; full goal ACTIVE.

2026-10-10 source-backed RCP follow-up: full replay terminal E-201 FAIL24;
three duplicate E-101 host annotation collisions repaired by selecting host
geometry only. Regression7 PASS/no skips; isolated real-source E-101/E-102
readback zero text/device/room/leader collisions/clipping at actual1:100.
Receipt rcp-host-geometry-only-canonical-20261010/receipt.json; not complete
native/live/Ref80. Preferred1:50 zones and full original closure remain open.

2026-10-10 RCP gate follow-up: package truth now compares identified RCP/A
host coordinates with existing1mm tolerance. Serialized opening25mm mutations
are rejected on both floors in east/south cases; RCP7 PASS/no skips. Replay68827
stopped because producer hash changed mid-attempt; no current-house proof.

2026-10-10 current local checkpoint: power own-glyph routing/readback now
checks all paper text (including untagged text) and reserves a 2mm text
approach for top/bottom power labels. Focused mapper73 PASS; actual frozen
house remains E-201 joint-route FAIL24, not the older FAIL3 below. RCP host
underlay now retains source walls/openings/stair context as a separate WCS
group, avoiding legacy ceiling-view offsets. Domain red1 FAIL -> focused3
PASS; serialized A/E host extents agree in east/south two-floor scenarios.
Review PHASE28I_RCP_HOST_UNDERLAY_REVIEW_20261010.md. No complete new native
package, deployed/live/human/Ref80 or full same-run acceptance. Goal ACTIVE;
earlier checkpoint headings are historical, not current renderer approval.

2026-10-09 newest measured horizontal/landing checkpoint: opt-in power packing
uses actual Arial name/reference widths, preserves anchors/X ordering, and
reserves8mm between measured envelopes for existing4mm landings. Default
sanitary/RCP behavior unchanged. Actual long-reference top/bottom reproductions
red2 FAIL -> green; current focused73/truth262 PASS with zero skips/errors.
Actual failed-source allocation36 labels now13L/7R/8T/8B; this is not full CAD
acceptance. Frozen API source remains unchanged; full E-201 export still FAIL
Water pump/C-21 joint-routing cycle across3 geometric orders. No complete current
ZIP/native/Ref80/live/human/deploy. Actual viewport1:100, not relabelled1:50.
Next resolve deterministic alternate paths or indexed source-backed1:50 power
zones/continuations retaining whole-floor overview/all source IDs/names/codes.
No font shrink/source moves/clearance relaxation. Existing1.5mm text approach
still needs the plan's2mm profile check; no waiver. All P/RCP/section/same-run/
native/live/human gates remain. Receipt scratch/power-landing-checkpoint-20261009.json
SHA256 c2c8e12c27aa68893b6a427a6c579d43978e9efad2d3913f1939ece827ac6524.
Review src/docs/outputs/PHASE28I_POWER_LANDING_REVIEW_PACKET_20261009.md.
Local attempt2,073,008bytes; uploads/dispatch/deploy0. Goal ACTIVE/NEEDS_EVIDENCE;
close28I before LOD350. Older checkpoints below are historical, not current PASS.

2026-10-09 newest four-sided power/readback checkpoint: reserve explicit
45mm side/20mm top/32mm bottom bands before scale selection; horizontal full
names and secondary codes have measured glyph bounds and individual landings.
Independent readers now check actual physical bands, source anchors and Y/X
ordering, not placement declarations. False sides, outside/unreserved bands,
swapped top labels/landings and invalid actual scale are rejected. Valid red8
FAIL; current focused71/truth253/wiring3 PASS, zero failures/errors/skips.
Actual unchanged API source still FAIL E-201 R-C-06-5 allocation among34 device
requests+2 room labels. No complete current ZIP/native/live/human/Ref80/deploy.
Next inspect actual paper capacity/source clusters and implement readable
allocation or source-backed details/continuations, retaining full overview,
all device IDs/names/codes, exact scales and source coordinates. Do not hide
requests, shrink fonts or weaken clearances. Inline full names/P composition/
RCP host underlay/section source/full same-run documents/live/human stay OPEN.
Receipt scratch/power-four-side-checkpoint-20261009.json SHA256
549d63000c4a5caa3d3ef4f247b63820da8ffe9ec81e3c53775c881bfc627a38.
Review src/docs/outputs/PHASE28I_POWER_FOUR_SIDE_REVIEW_PACKET_20261009.md.
Local attempt123,879bytes; Actions/GCS uploads,dispatch,deploy0. Goal ACTIVE.
Close28I before LOD350; prior checkpoints below are historical, not PASS.


2026-10-09 newest power switch/source checkpoint: circuit load_type lighting
previously misclassified actual switches as lighting_fixture. Source device
type now wins; editable switch block uses100mm ring/one diagonal. Independent
reader checks DrawingSet device type and actual ring/stroke, not semantic
declaration alone. Red12 FAIL; final focused55/truth247 PASS, zero skips/errors.
Actual immutable API/DB source still FAIL E-201 static leader clearance at
SW-C-01-5 against R-C-04-8. Source unchanged; partial DXF is diagnostic only.
No current complete ZIP/native/live/Ref80 approval. Historical35 native hashes
revalidated only. Next source-bound dense power detail/continuation or safe
exact routing preserving overview/scale/all source devices/names/codes/anchors.
Inline full-name coverage/P composition/RCP underlay/section source/full same-run
documents/live/human OPEN. Receipt scratch/power-switch-checkpoint-20261009.json
SHA256 cb061225da3cd2d3c48556ccffe043905bccf68a41a4bf19240d841f7777b9ed.
Review src/docs/outputs/PHASE28I_POWER_SWITCH_SOURCE_REVIEW_PACKET_20261009.md.
Local attempt1,747,582bytes; Actions/GCS upload/dispatch/deploy0. Goal ACTIVE.
Older checkpoints are historical, not full Phase28I or LOD350 PASS.


2026-10-09 newest sanitary persistence/section note checkpoint: actual JSON
roundtrip exposed float-key demand-curve hash drift (red1 FAIL). Producer now
freezes string evidence keys before hashing, without formula/value changes or
rehashing old invalid runs. Current calculator81 PASS, CAD/calculation/annotation
327 PASS, full architecture169 PASS, focused notes40 PASS, zero skips/errors.
Strengthened actual Brief/DB/API download1 PASS: persisted/source/ZIP calculation
audits exactly match after JSON serialization; arithmetic truth PASS123 formulas,
authority NEEDS_REVIEW. Exact ZIPfc6e1494143cb14cd4276d69d7f2e0fff9879eb6746c95632aa371f4a25e5e8c,
runf2e80d67-b887-489b-a42d-6624c5a33be9. Native35 clean AUDIT/DWG/reopen/plot;
independent A/E/P/S scale PASS, A-501/502 remain1:75. Measured source-note rails
keep every slab/opening/stair/projection warning; A-501/502 drafting100/zero
collisions, source unchanged in focused tests. Actual A-501 overlap mutation FAIL.
Drafting still FAIL E-201/E-202/P-211/P-212; quality11 auxiliary categories FAIL.
Sections still lack slab/opening assembly source: drafting100 is not Ref80.
RCP architectural host underlay/full Ref80/PDF-XLSX/Files/live/isolation/human OPEN.
Receipt scratch/sanitary-section-checkpoint-20261009.json SHA256
54e3f71f1d60f880365392f050aac22dcddb604062bb6dc0f678662a64542d02.
Review src/docs/outputs/PHASE28I_SANITARY_HASH_SECTION_NOTE_REVIEW_PACKET_20261009.md.
Both owned API projects0, PostgreSQL stopped; native16,821,378bytes and API retry
plus final8,600,669 local bytes. Actions/GCS upload/dispatch/deploy0.
Next fix actual dense power-label conflicts, P composition and source gaps;
full goal ACTIVE/NEEDS_EVIDENCE. Prior checkpoints below are historical.


Status: IN EXECUTION

2026-10-09 newest joint routing/API/native checkpoint: actual two-floor local
Brief/DB export now downloads successfully, not merely a frozen diagnostic.
Pure joint RCP planning preserves source anchors,1mm clearance and individual4mm
landings without UUID shuffling, omitted targets or smaller fonts.
Independent device-coordinate oracle red1 FAIL exposed view roundoff5e-12mm:
only set cardinality is normalized at0.000001mm; all raw copies/IDs still use
the existing1mm checks. Current truth/annotation246 PASS, RCP/SLD/rotation10
PASS and strengthened actual API download/independent ZIP truth1 PASS.
Exact API ZIPd2b03c4c7de7188a6141a1fce15066b333b2f167ddfe60d6c7bb0939744dceff,
runfc282989-1f9e-4ad0-acd6-06580229a8f9. Native35 A9/E12/P12/S2 clean
AUDIT/DWG/reopen/plot; independent native scale PASS for this source-rich house.
Drafting still FAIL A-501/E-201/E-202/P-211/P-212; sanitary calculation-manifest
hash mismatch FAIL and auxiliary semantic/quality FAIL. E-101 room outlines
have no architectural wall/opening host ink: readable names are not Ref80 proof.
Next fix those actual-sheet/source failures, preserving this real fixture.
Full Ref80/same-run PDF/XLSX/BOQ/Canvas/Files/deployed UI/isolation/human OPEN.
Receipt scratch/canonical-joint-routing-checkpoint-20261009.json SHA256
d64956a8f1cb8eeb6a6cb1c506d93f258af6f33706b0e439c1279c579e95afbc.
Review src/docs/outputs/PHASE28I_CANONICAL_JOINT_ROUTING_REVIEW_PACKET_20261009.md.
Owned API projects0; PostgreSQL stopped. Native16,757,065/API8,364,320 local
bytes in this checkpoint; Actions/GCS uploads,cloud dispatch/deploy0.
Goal ACTIVE/NEEDS_EVIDENCE. Earlier red export/source checkpoints below are
historical; no old gate or LOD350 implementation is silently closed.

2026-10-09 real API/DB source checkpoint: isolated PostgreSQL16.15 + vector0.8.6
at127.0.0.1:55439, actual migrations001..029 and production StandardProfile seed.
Real two-floor Brief initially409: compiler emitted a null storey height.
The existing preliminary3m profile is now frozen with provenance before source
materialization; prior resolved height survives revision and explicit invalid
input is not replaced. Red4 FAIL/5 PASS; compiler/materialization109 PASS.
Actual source has11 rooms,44 wall rows, openings and a two-flight stair.
Canvas API room/wall/opening IDs and wall coordinates match the same snapshot;
BOQ independent arithmetic checks pass. This is local ASGI + real PostgreSQL,
not deployed browser/UI acceptance or the complete canonical EV/AC scenario.
Actual CAD export remains FAIL_E101_LEADER_ROUTING, not an accepted package.
Reproduced split-circuit duplicate switches/lights: shared per-room inventory
allocation now preserves circuit counts/controls/IDs at distinct preliminary
anchors. RCP room edges offer source-bound alternate targets to avoid dimension
ink; fixed device routes use geometric rail order rather than UUID order.
False provenance flag leaves no longer become truthy Solar/EV flags.
Current scoped source/adapter/snapshot regression200 PASS; existing RCP/SLD7
PASS; focused boundary-anchor/order2 PASS, no skips/errors in these suites.
Dense actual-house routing still fences in a device despite clear endpoints;
joint route/slot resolution or explicit source-backed continuation is NEXT,
without hiding targets, lowering1mm clearance, shrinking fonts or changing scale.
No new native/physical-scale proof for this house. Mandatory Ref80, full same-run
PDF/XLSX/BOQ/Canvas/Files, deployed UI/isolation and human editing remain OPEN.
Receipt scratch/canonical-api-source-checkpoint-20261009.json SHA256
5a280f3aaf5706d38d097c722b3a179ed4e67ac7c855706a3c806e59aca28d8b.
Owned API projects remaining0; owned PostgreSQL stopped, runtime/data retained.
Local source/diagnostic/JUnit files16,768,762bytes; uploads/dispatch/deploy0.
Diagnostic partial DXFs are not deliverables. Goal ACTIVE/NEEDS_EVIDENCE.
Review packet src/docs/outputs/PHASE28I_CANONICAL_API_SOURCE_REVIEW_PACKET_20261009.md.
Earlier checkpoints below remain historical and do not override this red export.

2026-10-09 snapshot wall-lineage checkpoint: freeze/restore reject orphan and
wrong project/spec/floor/room geometry rows; no silent floor-based wall loss.
Red-before24 missing-rejection FAIL/1 valid two-floor adapter PASS; current
snapshot33 PASS and combined462 PASS, no failures/errors/skips. Exact retained
ZIP/source/native26 bindings revalidated, no new export or plot. Local source
has7 rooms but4 exterior/0 interior walls; P-211/702/703/full quality stay FAIL.
This guard does not invent missing walls or close full canonical DB/live/human/
Ref80/same-run acceptance. Receipt scratch/snapshot-wall-lineage-checkpoint-20261009.json
SHA256f840771bbe1090eecc027550ced31ea027ea0071420a7d9d70d891103e5c313f.
Review packet src/docs/outputs/PHASE28I_SNAPSHOT_WALL_LINEAGE_REVIEW_PACKET_20261009.md.
Goal ACTIVE/NEEDS_EVIDENCE; uploads/deploy/LOD3500.

2026-10-09 newest full-footprint crop amendment: genuine oversized-detail
anchor-inside/body-outside bug reproduced, then source-envelope crops and
complete-group renderer selection repaired at unchanged1:25. Independent
analytical source/actual-visible overview-zone-detail coverage passes31/31
views,9/9 fixtures; five actual rehashed ZIP controls FAIL. Current425 reader/
consumer/convention tests and82 scoped product mapper tests PASS, no failures/
errors/skips. One exact frozen-source regeneration and fresh native26 clean
AUDIT/DWG/reopen/plot; source/model proof bytes, geometry and dimensions
unchanged. Drafting metrics unchanged; A/E native scale PASS, P-211/702/703
wall constraints/full quality still FAIL. Ref80/full source/same-run/live/human
mandatory and OPEN. Final receipt scratch/sanitary-full-crop-bound-checkpoint-20261009.json
SHA256acb9fae3c28e490d865e97697e5b02b11e7df05cb03d73c28e3fa9de98261a6e.
New owned export/native roots10,924,234bytes; no cloud/deploy/upload/LOD350.
Goal ACTIVE/NEEDS_EVIDENCE. Earlier31/33 diagnosis and396/737 suites below
are historical before this coverage repair, not current full variation proof.

2026-10-09 newest cropped native wall reader: red-before1 FAIL;53 focused PASS
and396 current reader/live-contract/drawing-convention tests PASS34.68s with
no failures/errors/skips. Bound native26 pages/all44 hashes unchanged; no new
exports/plots. P-212/P-701 now measured from actual clipped edges at0.05mm,
two-axis/translation-only requirements unchanged. P-211/702/703 remain FAIL;
source crop inventory31/33 remains red. Receipt
scratch/native-cropped-wall-checkpoint-20261009.json SHA256
ed0909a29e9be9f16cd62be9a1f4758c7c5a86479f1fe866faff0cde35d7dbe6.
Next full-fixture/union coverage and genuine source-wall gaps, then all full
Ref/same-run/live/human gates. Goal ACTIVE/NEEDS_EVIDENCE; no deploy/upload.
Prior737 PASS is historical before this reader repair, not current full suite.

2026-10-09 newest physical room-clearance repair: red-before1 FAIL, focused4
PASS135.01s including actual0.5mm inset/wall-overlap controls. New native26
clean AUDIT/save/reopen/plot, all26 drafting PASS; E-101 inset1.03333mm,
E-201 wall violations0. Byte-identical source,28 RCP parts/16 dimensions/24
device transforms/fixed A86/E58/P327 primitives unchanged. A/E native scale
PASS, P scale/fixture crop inventory still FAIL. Current broader regression
completed737 PASS992.58s, before the newer cropped-wall reader. Source-gap and omitted clipped
wall inventory are distinct; no room-outline substitution for verified walls.
Receipt scratch/room-paper-clearance-final-checkpoint-20261009.json
SHA256afde9c71f159351e90fa43d1e7fb4ec88bfff7950ad8a7f07f7495386bc177f8.
Full original goal ACTIVE/NEEDS_EVIDENCE; Ref/same-run/live/human OPEN,
no deploy/upload/LOD350. See latest room review amendment.

2026-10-09 newest landing reservation: focused4 PASS in89.58s; current broader
suite737 PASS in1244.64s, exit0/no skips, before further room-clearance changes.
Future4mm landings are reserved before prior leaders, no
source move/assertion relaxation. New east25/default3P26 native pages clean
AUDIT/save/reopen/plot; both E-101 leader checks0. East source byte-identical,
28 RCP parts/16 dimension pairs/24 power transforms unchanged; only E-101
metrics change, other24 unchanged. Default source truth/drafting still FAIL:
Kitchen0.82549mm inset<1mm, E-201 three wall-clearance/readability failures,
P full-footprint vs anchor-only crop inventory31/33 (fixtures retained in
overview/adjacent zone/details). These and P scale/source/Ref/live/human remain
mandatory repairs, not accepted exceptions. Native receipt
scratch/rcp-landing-final-checkpoint-20261009.json SHA256
d668c70069e20107e1dc1efce2f607e87e4b190984af6f40f4e3dbc3a3e772c8.
Next fix physical room/wall margins and independent crop-coverage contract;
no deploy/upload/new phase/LOD350. Full goal ACTIVE/NEEDS_EVIDENCE.

2026-10-08 latest RCP checkpoint: current broader regression FAIL,
102 PASS/1 FAIL in590.00s, exit1/--maxfail=1. Existing SLD fixture (solar none)
raises CAD_TEXT_LAYOUT_OVERFLOW on E-101 source
51000000-0000-0000-0000-000000000007, no clear leader path. Earlier737 PASS is
historical power-only evidence, not current-code acceptance. Focused4 PASS and
separate native25-page east case fix crossing1/trunk1/device-errors4 ->0, while
preserving28 RCP parts/16 dimensions/24 power device transforms. Source data
differs only in runtime0 ->15ms; raw hashes are not identical. Resolve the
failed fixture without weakening assertions, then rerun; full goal remains
ACTIVE/NEEDS_EVIDENCE, P/source/Ref/live/human OPEN, no deploy/upload/LOD350.
See newest RCP checkpoint in PHASE28I_ROOM_ANNOTATION_REVIEW_PACKET_20261008.md
and terminal scratch/rcp-leader-current-regression-20261008.xml (SHA256
6a1893bdf840793cc53835cbbf650236246e1e07583c45bd89a81cf8614c352e).

2026-10-08 newer power room-symbol amendment: fresh native25 A8/E8/P9 pages,
clean AUDIT/save/reopen/plot; actual8 room-symbol pairs now0 with byte-identical
full source, unchanged16 dimension endpoint pairs/24 device transforms. Only
E-201 drafting metrics changed; other24 unchanged. Shared independent truth/
drafting/live readers now enforce power room name/area/outline/anchor/clearance.
Current seven-file regression737 PASS in990.02s, zero failures/errors/skips;
older735 below is historical. Final current code/JUnit/native bound receipt
`scratch/power-symbol-final-checkpoint-20261008.json`, SHA256
`7bfd3a351fb7d5034a6c10b133bfcdc84e52377ba164a49c512a0b7e34d15ba0`.
Full goal ACTIVE/NEEDS_EVIDENCE; E-101/P/source/reference/live/human remain OPEN.
No deploy/upload. Review packet newest power room-symbol amendment is authority.

2026-10-08 later power amendment: latest seven-file scoped regression735 PASS,
zero failures/errors/skips; a strengthened existing variation test first
reproduced C-02/3800 overlap. Current E-201 native text collisions3 ->0;
all25 A8/E8/P9 pages clean AUDIT/save/reopen/plot, other24 drafting metrics
unchanged;16 dimension endpoint pairs and24 source device transforms unchanged.
Complete acceptance remains FAIL/NEEDS_EVIDENCE: independently exposed8 power
symbol vs room-name/area overlap pairs, E-101 crossing/trunk, source detail,
P wall-axis metrology, authenticated cross-artifact/live/human gates. Next
extend independent E symbol/text collision gate and room-label placement, then
remaining E/P/source work. Exact current receipt/remaining failures in
`PHASE28I_ROOM_ANNOTATION_REVIEW_PACKET_20261008.md` power amendment and
`scratch/power-dimension-final-checkpoint-20261008.json`, SHA256
`4cf44947bcb768aa854cf2925179455708fe8bf687566e5bc18efb77f90ee918`.
No deploy/upload/new phase/scope reduction. Earlier733 checkpoint is historical.

2026-10-08 room-annotation checkpoint: current scoped regression733 PASS,
zero failures/errors/skips. Full measured source-linked room names/areas,
door/fixture obstacles, dimension-ink positioning and deterministic bounded
leader fallback are locally checked with actual corrupted-output controls.
Five paired after A native pages pass physical scale/drafting; source SHA and
all26 dimension endpoints/IDs unchanged. Full quality still FAIL for missing
facade source. Actual complete east variation native25 A/E/P pages remains
FAIL: E-101 leader crossing/shared trunk, E-201 text/dimension collisions,
P-211/701/702/703 insufficient independent wall-axis proof. RCA separates
visible cropped walls ignored by reader (211/701) from no visible wall context
(702/703). Continue E readability, cropped native metrology and source/context
repair before full source/reference/same-run/live/human acceptance. Exact
current receipt and25-row matrix:
`src/docs/outputs/PHASE28I_ROOM_ANNOTATION_REVIEW_PACKET_20261008.md`.
No new phase, commit, deploy, cloud upload or original-scope reduction.
Earlier checkpoint claims below are historical, not current acceptance.

2026-09-12 live-failure checkpoint: CD `34486228786` deployed PR #106 but
failed live E2E/file-open before native validation. The current local patch
corrects two false-negative gate assumptions and two product-data defects
without weakening expected values: site lot/plot aliases are synchronized on
explicit spec revision, and wet-core variants are actually placed on the
requested side. The exact two-floor live-B room-program shape now exports with
standard sanitary scales. Repeated sanitary zones/details use indexed
controlled view roles (`ZONE01`, `ZONE02`, `DTL01`, ...) so each viewport sees
only its own projected context; these are not room/component layers. Four local
ZIPs pass semantic validation, AutoCAD Core Console 69/69, and rendered
drafting 97/97 (minimum sheet 97.75, minimum category 88.74). The scoped
regression suite passes 179 tests. Local PostgreSQL is unavailable, and the
patch is neither committed nor deployed; Waves 28I-17, 28I-19 and 28I-20 stay
open.

2026-09-10 readability/export checkpoint: the current uncommitted patch keeps
the existing pipeline and fixes the current package contract rather than
relaxing the drawing gate.  A first controlled render (v2) failed 6 of 98
sheets when RCP content leaked into power-plan viewports and a roof annotation
leaked into the site viewport.  The failure was reproduced before the fix.
The v3 package assigns only controlled semantic view roles (`RCP`, `PWR`,
`ZONE`, `DTL`, `SITE`, `ROOF`) to otherwise canonical discipline/floor layers;
it does not create per-room, per-component, or per-sheet layers.  Current
local evidence is AutoCAD Core Console `PASS` across canonical/A/B/C with
zero open/reopen AUDIT errors and rendered drafting `PASS` for 98/98 sheets
(minimum sheet 97.75/100, minimum category 88.74/100).  Evidence remains
`LOCAL_ONLY`: exact-SHA CI/CD, deployed Preview/Download bytes, live cleanup,
and AutoCAD GUI human editability remain mandatory and open.  The next CD must
also prove the current discipline-aware ZIP manifest, DrawingSet export
lineage, and Documents generation polling fixes.

2026-09-09 execution checkpoint: approved reconciled closure detail is
`src/docs/outputs/PHASE28I_HUMAN_READABILITY_CLOSURE.md`; current evidence and
25-row baseline are `src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`.
Continue 21 → 22 export blocker → 23–27 → 28–32 → 33–36 → 37 → 38 in the
existing worktree. Historical local COMPLETE statuses below do not close
live acceptance: CD `33975818580` on `dbbcf8b` failed CAD export/native skipped.
Canonical implementation worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
Baseline source SHA: `869c45e86f1a6c0d347876074a9df30bc2ee8b34`

## Objective

Deliver an engineer-takeover baseline, not a construction or permit set, through
one source-owned pipeline:

```text
Prompt -> Brief -> Spec -> Design Run -> Calculators -> Ledgers
       -> Drawing Models -> Canvas/PDF/XLSX/DXF -> Oracles -> Native -> Human
```

The target ZIP is discipline based: `A-ARCH.dxf`, `E-ELECTRICAL.dxf`,
`P-SANITARY.dxf`, and conditional `S-STRUCTURAL-PRELIM.dxf`. The existing
`floor-*.dxf` package remains for one compatibility cycle and cannot be called
the Phase 28I package.

## Hard Contract

- Truth and cross-artifact shared values: exactly 100% after canonical unit and
  display-rounding normalization. Coordinate export tolerance is at most 1 mm;
  money tolerance is 0.01 THB.
- Drafting: every mandatory sheet and every drafting category is at least
  80/100. Scores are never averaged across a failing sheet or category.
- Native: production bytes open, AUDIT, save DWG, reopen and AUDIT in AutoCAD.
- Human: AutoCAD GUI layer isolation, entity edits, plotting and save/reopen are
  externally signed off.
- Structural output remains `NEEDS_ENGINEER_INPUT`; no source geometry is
  invented to fill a sheet quota.
- `semantic_presence_score` is informational. It cannot produce final PASS.
- Every sheet states lineage, standards/profile versions, source status,
  assumptions/gaps and `NOT FOR CONSTRUCTION`.
- No runtime LLM or reference image may create engineering values, geometry,
  routes, prices or quantities.

## Execution Checklist

| Wave | Exit condition | Status |
|---|---|---|
| 28I-0 | Freeze source SHA, deployed artifacts and existing native evidence | COMPLETE |
| 28I-1 | Old-defect matrix classifies FIXED/PARTIAL/UNPROVEN/REGRESSED | COMPLETE |
| 28I-2 | Versioned authority registry; nonofficial sources are reference only | COMPLETE |
| 28I-3 | Semantic score split from truth/drafting/native/human final gate | COMPLETE |
| 28I-4 | Prompt/Brief/Spec provenance proves no field first appears in renderer | PARTIAL_LOCAL |
| 28I-5 | Formula authority and independent recompute report | TRUTH_PASS_AUTHORITY_NEEDS_REVIEW |
| 28I-6 | Unit/rounding/conversion audit | LOCAL_COMPLETE |
| 28I-7 | Package/file/sheet/truth/gap contracts embedded in delivered ZIP | LOCAL_COMPLETE |
| 28I-8 | WCS, origin, orientation, scale, styles, layers and title blocks | LOCAL_AUTOMATED_PASS_NEEDS_HUMAN_LIVE |
| 28I-9 | A-ARCH discipline package from source architecture model | PARTIAL_CI_DB_PASS_LIVE_PENDING |
| 28I-10 | E-ELECTRICAL package with plan/SLD/schedule parity | LOCAL_COMPLETE_NEEDS_LIVE_HUMAN |
| 28I-11 | P-SANITARY floor plans/riser/schedules with route parity | LOCAL_TRUTH_DRAFTING_NATIVE_PASS_NEEDS_LIVE |
| 28I-12 | Conditional structural preliminary package with visible gaps | LOCAL_CONTRACT_COMPLETE_NOT_GENERATED_NO_SOURCE |
| 28I-13 | Canvas/PDF/XLSX/DXF exact parity | NEEDS_LIVE_ARTIFACT_REGISTRY |
| 28I-14 | Discipline split delivered; legacy retained one deployment | LOCAL_COMPLETE_V2_NAMESPACE |
| 28I-15 | DWS/style/parser/reference/editability/native automation | LOCAL_COMPLETE_NEEDS_DEPLOYED_BYTES |
| 28I-16 | Rendered layout clipping/readability/lineweight rubric | LOCAL_AUTOMATED_PASS_HUMAN_UNPROVEN |
| 28I-17 | Human AutoCAD GUI sign-off | PENDING |
| 28I-18 | Variation and tamper matrix | LOCAL_ABC_PASS_EXTENDED_MATRIX_OPEN |
| 28I-19 | Exact-SHA deploy and live UI/Preview/Download/native evidence | PENDING |
| 28I-20 | Post-parity refactor, review packet, handoff and main merge | PENDING |

## Readability Correction Track

This track is deliberately narrower than a renderer rewrite. It corrects the
paper-space defects observed in the native AutoCAD plot while preserving the
source-owned model-space geometry. Its evidence is local until Wave 28I-19
proves the same bytes through the deployed UI.

| Sub-wave | Scope | Status | Evidence / remaining boundary |
|---|---|---|---|
| 28I-8a | Pin A3 plot settings, margins and printable rectangle before viewport calculation | COMPLETE_LOCAL | A3 `420 x 297 mm`, direct DXF margin reads and a negative viewport-margin test prevent printer-default clipping. |
| 28I-8b | Use per-sheet viewport policy rather than shrinking source geometry around title metadata | COMPLETE_LOCAL_NEEDS_DEPLOYED_BYTES | P-201/P-202 request `1:50`; oversized floors retain a 1:75 overview and emit source-backed sanitary coordination zones at `1:50`. Current wet rooms emit `1:25` details. Crop geometry, true north and fixture coverage are checked within 1 mm. |
| 28I-8c | Move sanitary labels from model-space congestion to Paper Space callout rails | COMPLETE_LOCAL | Fixture leaders and short aliases keep source ID/status in XDATA. Route geometry remains editable in Model Space while printed route IDs/diameters/slopes are referenced to P-602, avoiding duplicate leader bundles. Legends define `CW`, `DR`, `VT`, `WC`, `LAV`, `SHR`, `FD`, `KS`. |
| 28I-8d | Remove plot-visible raw design-run/export UUIDs and hashes | COMPLETE_LOCAL | IDs remain invisible title-block attributes plus manifest/XDATA; a tamper test fails visible raw UUID/hash text. |
| 28I-8e | Preserve valid preliminary provenance in plotted title blocks | COMPLETE_LOCAL | `calculated`, `derived_preliminary`, `explicit_design_input` and `profile_default` display as `preliminary`; unknown/missing remains `needs_data`. |
| 28I-14a | Use discipline-owned v2 target layers in new packages without breaking the legacy floor package | COMPLETE_LOCAL | New P package targets `P-PIPE-*`, `P-FIXT`, `P-RISER`, `P-ANNO`; new structural package targets `S-*`. Source `S-*`/`C-*` lineage remains XDATA and the legacy floor DXFs retain their old layers for one compatibility release. |
| 28I-9a | Fail closed when architecture source lacks site, roof, sections, door or window geometry | COMPLETE_LOCAL | Omit unsupported sheets or emit blocking `EngineeringGap`; never synthesize door/window geometry to improve a score. |
| 28I-9b | Confirm actual project materialization supplies door/window lineage and level/opening dimensions | CI_DB_PASS_LIVE_PENDING | Run Design rematerializes a legacy source model that has complete walls but no door while preserving protected user/engineer rooms. Both real-PostgreSQL recovery tests passed in CI run `33913866714`; production project proof remains open. |
| 28I-10a | Verify electrical legend, plan, SLD and schedule expose the same circuit/device IDs and field values | PENDING_LIVE | Local parity exists; deployed Preview/Download must use the same export hash. |
| 28I-11a | Verify sanitary plan, riser and schedules share fixture/route IDs, diameter, slope and flow direction | LOCAL_PASS_PENDING_LIVE | SanitaryRouteModel owns aliases; plans keep route entities/XDATA and reference P-602 for route fields. CAD/PDF/XLSX local parity and complete PDF slope labels pass; routes, formulas and source quantities are unchanged. |
| 28I-13a | Build one deployed artifact registry for Canvas/PDF/XLSX/DXF Preview and Download | PENDING | This is the next correctness gate after a scoped commit/deploy. |
| 28I-17a | Perform GUI human editability walkthrough | PENDING | Isolate layers; edit MText/DIMENSION/BLOCK/polyline; move a fixture; plot, save, reopen and record results. |

The local readability track does **not** prove construction readiness,
production bytes, human GUI editability, BOQ correctness or cross-artifact
parity. Those remain separate gates above.

## Approved 28I-21 Through 38 Tracking

The 2026-09-05 table below is a historical checkpoint, not the current
acceptance verdict. The 2026-09-27 delta after the table supersedes its
CI/PR and native-evidence status. Neither checkpoint closes Phase 28I.

Checkpoint: 2026-09-05. Implementation remains in the existing canvas-detail
worktree on `codex/phase28-engineer-ready-cad`. Product implementation commit
`917f34f` and origin/main integration commit `ddcb866e` are pushed to PR #102;
the current patch aligns stale CI oracles without changing runtime code.
`LOCAL_PASS` never means deployed or engineer-approved.

| Wave | Verified work | Remaining exit condition | Status |
|---|---|---|---|
| 28I-21 | Existing branch/worktree and old evidence retained; observed scale/alias/hidden-gap defects recorded; product implementation committed as `917f34f` | Final exact-SHA CI/CD identity | COMPLETE_IMPLEMENTATION |
| 28I-22 | Red assertions reproduced cross-sheet alias drift, empty zones, clipping, route-leader congestion and missing opening-gap captions; seeded mutations fail | Rerun exact-SHA CI after oracle alignment | CI_REPAIR_IN_PROGRESS |
| 28I-23 | Compact A3 information band and drawing/rail zones | AutoCAD GUI engineer plot review | LOCAL_AGENT_VISUAL_REVIEW |
| 28I-24 | Standard scale and 0/90-degree solver preserves WCS; oversized sanitary floors emit useful source-backed 1:50 zones, not empty floor tiles | Deployed-byte and GUI proof | COMPLETE_LOCAL |
| 28I-25 | All 98 current rendered sheets report no text below 2.5 mm | Prove broader real-project/style coverage | LOCAL_MATRIX_PASS |
| 28I-26 | External fixture rails use actual WCS-to-paper anchors; route fields reference P-602 instead of crossing the plan | Human leader/room/symbol GUI sign-off | LOCAL_AGENT_VISUAL_REVIEW |
| 28I-27 | Source-owned fixture/route references; printed CAD/PDF and fixture XLSX agree locally | Live artifact registry | PARTIAL_LOCAL |
| 28I-28 | Missing opening classes are detected in source model | Production project lineage | CI_DB_PASS_LIVE_PENDING |
| 28I-29 | Missing doors/windows produce explicit gaps; no invented geometry | Live proof that deterministic materialization repairs AI preliminary rows without changing protected geometry | CI_DB_PASS_LIVE_PENDING |
| 28I-30 | Source door/window layers are retained when present; A/E/P context sheets inherit missing-source warnings. DXF now plots no invented door leaf/arc when the persisted swing is absent or unsupported; missing width/swing blocks final status. | Source-complete real project, deployed-byte plot and GUI symbols review | PARTIAL_LOCAL |
| 28I-31 | P plumbing/S structural namespace with legacy source XDATA | Validate all layer/style edge cases; this is a SCAFFOLD profile, not ISO certification | LOCAL_ONLY |
| 28I-32 | Plot-visible UUID/hash removed; full identity retained in manifest/XDATA/invisible attributes | Live same-byte preview/download proof | LOCAL_ONLY |
| 28I-33 | Local exact fixture/route fields, IDs, coordinates, useful-zone coverage and alias oracles; duplicate decorative sanitary fixtures removed | DB/live source round-trip | PARTIAL_LOCAL |
| 28I-34 | PDF/XLSX/CAD fixture alias parity; PDF no longer truncates slope ratios | BOQ/Canvas/complete artifact registry proof from one deployed run | PARTIAL |
| 28I-35 | Documents verifies required proofs, schemas, file/sheet/gap/omission inventories and bytes/hash; CI-compatible browser-crypto harness passes all 57 Documents tests and the full frontend suite passes 163/163 with coverage | Mounted UI/live/independent API lineage and actual CAD-content proof remain open | PARTIAL_LOCAL_CI_RERUN_PENDING |
| 28I-36 | Semantic score remains informational; independent v26 drafting gate evaluated 98/98 sheets at 100 with no clipping/collision/raw-ID failure; human review rejected and removed duplicate wet-room labels that the automated score missed | Human and deployed-live gates | LOCAL_AUTOMATED_PASS |
| 28I-37 | v26 variation tests pass; AutoCAD 2026 Core Console produced 69/69 native assertions and rendered 98 sheets from the same four ZIP hashes | Exact-SHA CI/live and human GUI evidence; no tests removed yet | LOCAL_NATIVE_PASS |
| 28I-38 | Existing worktree/branch preserved; implementation pushed and PR #102 open; CI run `33913866714` exposed stale test contracts, not accepted as green | Commit oracle alignment, obtain exact-SHA green CI/CD, then merge PR #102 | CI_REPAIR_IN_PROGRESS |

### 2026-09-27 Delta On The Same 28I Track

Work remains in `D:\Linux_Work\SCAFFOLD_canvas_detail` on
`codex/phase28-engineer-ready-cad`; PR #115 carries the scoped renderer,
Canvas and evidence-transport changes. CI success on an earlier commit does
not certify later patches. The exact final HEAD still requires CI and CD.

| Work items | Evidence now | Remaining gate | Status |
|---|---|---|---|
| 21-23 | Old plots and local exports are tied to their own run/export/hash; A3 bands and full-name callouts are implemented. Architectural room DIMENSION entities remain in A-ARCH but are not duplicated on the sanitary overlay, where they crossed room names. Obsidian guidance was compared against rendered sheets. | Deployed-byte and human GUI comparison at the same sheet scale | PARTIAL_LOCAL |
| 24-25 | Model WCS remains 1:1 mm; sanitary 1:50 plans, 1:25 details and oversized-plan fallback are locally tested. | Native plot and font/long-name proof for final HEAD | PARTIAL_LOCAL |
| 26-27 | Four-sided source-owned English labels with secondary schedule references are implemented. A native P-201 inspection found a room label crossing fixture/pipe geometry despite a prior semantic PASS; the room placer and an independent rendered gate now treat both as obstacles. | Final-HEAD native plot and live source/alias parity | PARTIAL_LOCAL |
| 28-30 | Missing opening facts remain explicit `ARCH_DOOR_SOURCE_GAP`; no door or swing is fabricated. | Real source-complete project and live plot | SOURCE_GAP_DECLARED |
| 31-33 | Discipline/floor/view layers and XDATA identity remain; fixture geometry is separate from schematic decoration. | Human isolate/edit and live quantity-neutrality proof | PARTIAL_LOCAL |
| 34-35 | White Canvas and selected-run query key are implemented; Documents inventory retains ZIP/PDF/XLSX and manifest-only preview wording. | Live Generate -> Files -> Preview -> Download on one run/export and account isolation | PARTIAL_LOCAL |
| 36 | Existing drafting oracle now hard-fails a room label crossed by source fixture, sanitary route or dimension-line geometry; mutation controls and generator integration tests pass locally. | Final-HEAD native rendered score and anti-forgery on deployed bytes | PARTIAL_LOCAL |
| 37-38 | Dedicated private GCS bucket and WIF fallback are provisioned. GitHub Actions remains primary; fallback occurs only after a real artifact upload failure. Local GCS upload/download verifies hash/generation. PR #115 is open. | Final-HEAD CI, guarded merge to main, then exact-main-SHA CD/OIDC, live/native/human gates before Phase closure | NEEDS_EVIDENCE |

No source-gap, skipped live step, old native verdict or semantic-presence score
may be promoted to an engineer-ready PASS. The GCS cost envelope and
retention settings are evidence-specific, not a billing hard cap.
The focused local CAD suites passed 84/84 on 2026-09-27; this is not a substitute
for the exact-HEAD CI suite or live UI and native deployed-byte gates.

### 2026-09-27 Adjacent-Room Drafting Follow-Up

- The prior full native-rendered report failed 12 sheets despite native
  open/AUDIT success. Architectural room labels crossed schematic fixtures and
  room dimensions; electrical context also exposed decorative A-FIXT overlays.
- The scoped CAD patch freezes A-FIXT only in E/P viewports, keeps source
  entities in Model Space, repositions room labels within their source bounds,
  gaps architectural grids around labels, and places room dimensions on the
  side with fewer neighboring-room intersections. Dimension measurement points
  and source IDs are unchanged. No calculator, Brief, PDF, XLSX, or Canvas
  business logic changed in this follow-up.
- Current local canonical/A/B/C ZIP hashes: canonical
  `8a471542262b73f8e1e47540a2d9b9d0ef136eac5f56fa827374cfc717efa81f`,
  A `6eba966c1716a52002a2ce1d3a165c3a5d119d10f8eecad6d1977db81c2830bf`,
  B `a31ecf45c173aee9c4bd10eee9066ce0e7361ad709b871a762c3b14ae53b82eb`,
  C `e9435eb43e23466a479a8bb47c791d54fe4e316560e43189e865f5518e61efb5`.
- AutoCAD 2026 Core Console local round-trip passed 69/69 assertions on those
  ZIPs. The native-rendered drafting report passed 100/100 sheets, minimum
  total score 97.56 and minimum category score 87.82. These scores test
  drafting/readability metrics, not construction readiness or reference-image
  similarity. The B A-202 native plot was inspected after the bathroom
  dimension moved out of Bedroom 2.
- Exact-commit CI/CD, deployed UI Files/Preview/Download bytes, live cleanup,
  GCS failover, and human AutoCAD GUI editability remain mandatory evidence.
  Phase 28I remains `NEEDS_EVIDENCE`; do not merge from local results alone.

The current canonical/A/B/C CAD packages emit 2/2/3/4 source-room-bound details,
all at actual viewport scale 1:25. Missing boundaries cause explicit omission
gaps rather than a silent scale reduction. An oversized wet room with fixture
coordinates is subdivided into source-backed 1:25 details; without coordinates
it fails closed with a visible engineering gap. Detail geometry and crop
register to the same WCS as the parent plan; fixture copies and aggregate room
coverage are checked.
Oversized floor plans now retain an overview and emit 0/1/1/2 useful sanitary
coordination zones at 1:50 for canonical/A/B/C. Zone bounds derive from fixture
rooms and route vertices, so an empty architectural tile cannot satisfy the gate.
Wet-room detail titles own the room name; duplicate model-space room labels are
suppressed only on detail sheets so Paper Space fixture leaders cannot cross
them. Floor-plan labels and all source boundary/XDATA remain intact.

The whole-room decorative-fixture suppression was overbroad: it removed kitchen
counters/stoves. The corrected predicate matches room plus fixture type, with
preservation and deletion-tamper tests. Details also had a shadowed room selector;
a same-floor multi-room regression test caught and now guards that correction.
The four-direction matrix additionally caught a neighboring-room fixture
leaking into a detail crop. Detail fixture selection now follows the contracted
room; wall/opening context is retained. The north arrow stays inside the crop.

Test-cost audit: normal CD still invokes the complete file-open suite and the
native runner still requires canonical/A/B/C. Consolidation must update the
producer scenario profile, native consumer, rendered evidence and anti-forgery
aggregator together, with requirement/negative-control coverage retained.
No test removal or workflow reduction was made in this checkpoint. Local v26
evidence is bound to four ZIP SHA-256 values in `28I-HANDOFF.md`. The product
implementation is committed, but these local ZIPs are still not deployed-byte
evidence and cannot satisfy the live or human gates.

The existing derived route builder numbers route IDs in fixture input order.
The new alias reordering test covers a frozen source model and renderer crops;
it does not claim upstream reordered input produces identical route IDs.

Layer convention references: [NCS layer hierarchy](https://www.nationalcadstandard.org/ncs6/pdfs/ncs6_clg_lnf.pdf)
and [Autodesk viewport scaling](https://help.autodesk.com/cloudhelp/2021/ENU/AutoCAD-Core/files/GUID-A576A246-5D21-45C8-8C12-F1FA2F9E373D.htm).
NCS describes P as Plumbing and S as Structural. SCAFFOLD abbreviations and
`ANNO` groups are project conventions; they must not be labelled ISO 13567
conformance without a separate compliance audit.

## Latest Checkpoint

### 2026-09-27 Room-label false-green follow-up

- A stricter rendered oracle found 15 sheets with a room label crossed by a wall
  or a Paper Space sanitary leader even though the earlier native and drafting
  gates were green. This was a real readability defect, not an engineering
  formula change.
- Sanitary plan and zone room names now use source-linked Paper Space rails;
  the room boundary remains editable in Model Space. Architectural room-label
  placement includes source wall segments as obstacles. The independent gate
  checks visible wall/leader intersections and exact paper-name equality to
  the source room name. For source-plan zones, the validated source crop, not
  the larger A3 viewport, determines which room owns a required label.
- Wrong or deleted room names fail the mutation test. The local current-code
  packages are in
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-room-rail-final-20260927`;
  canonical/A/B/C ZIP SHA-256 values are respectively
  `b6bf1fb24dac9cede537c05263de70b01c662ba230ed966c77ffb11e9efb2a1a`,
  `04ed68a727d66570d6b2d0524333c64bf38e35443bb77f28da22ad6c3e55ef44`,
  `29b1fa729c07cc2ae3465329e273a922d7bc4b1884471cfd82058b280f78a8ae`,
  and `21b84162378a72ed4c2c5768c5675264dc96f9d0c26e07b0595d4a57f04c1df4`.
- On those exact local ZIP bytes, AutoCAD Core Console passed 69/69 assertions
  and the independent rendered gate passed 100/100 sheets (minimum sheet
  97.56; minimum category 87.82). Drafting unit tests passed 56/56, MEP DXF
  mapper tests passed 22/22, and scoped mypy/Ruff passed. These are synthetic
  local sources; the package's cross-artifact verdict remains `NEEDS_EVIDENCE`
  because no paired floor-plan PDF was supplied.
- The new source changes still need exact-commit CI, same-run production
  Files/Preview/Download proof, deployed-byte native rerun, GCS failover proof
  after a real Actions upload failure, and human AutoCAD GUI edit/plot sign-off.
  Do not merge or mark 28I complete from the local score.

## Boundaries

### 2026-09-28 Paper callout clearance checkpoint

- PR #115 CI run `36323026517` passed on `8f9aac3`; its `trigger-cd` job
  correctly skipped for a pull request. It is not production live evidence.
- Native inspection of P-201 still found adjacent two-line sanitary labels only
  about 1 mm apart. A stricter independent Paper Space oracle requiring 2 mm
  measured separation failed 17 sheets from the prior four local ZIPs before
  the renderer change. The pure placement helper now reserves 9.5 mm pitch
  instead of 7.5 mm; it does not change the DrawingSet or engineering values.
- Current synthetic canonical/A/B/C ZIP hashes are respectively
  `1139c839189ec3b0dcbac9c246dab0cc9ffa8cdc262645a5075ba864cade45ab`,
  `abe015811397f3f7edcda4530c15d3320319431ac12c570cb434f81aac5e5258`,
  `42ab42e0bd173b693498b5a0594394fe45e761597945b92de3cbc227f34d92e8`,
  and `58e4b7cd652d6915743afe0ee31ffd3b7411c7a2ba9ced908d4b65fd7b36ba82`.
  AutoCAD Core Console passed 69/69 assertions on those bytes; native-rendered
  drafting passed 100/100 sheets, minimum sheet 97.56 and category 87.82,
  with zero P-201 paper callout collisions. Local MEP mapper tests passed
  22/22; drafting contracts passed 57 tests, while four additional DB-fixture
  tests could not start because local PostgreSQL refused connections.
- This does not close Phase 28I. Exact-new-SHA CI, deployed same-byte UI
  Files/Preview/Download, live/native proof, paired Floor Plan PDF/DXF and
  human AutoCAD GUI edit/plot sign-off remain required. Keep
  `FINAL_NEEDS_EVIDENCE`.
- A subsequent paired local probe found a separate overall-width drift:
  the DXF dimension used source room and wall-segment bounds (10,000 mm),
  while the PDF used only room bounds (6,200 mm). A red-before regression now
  requires `verify_dxf_zip_quality` to compare the same input's PDF and DXF.
  The PDF bounds use the same room+wall extent source; canonical/A/B/C paired
  local probes pass. This proves numeric dimension parity for those synthetic
  inputs only. The PDF still needs independent wall/opening visual coverage
  and deployed export-byte proof; do not elevate the final verdict.

- Do not rewrite `dxf_generator.py` wholesale or refactor it together with
  `dxf_architectural_views.py`.
- Do not modify a calculator formula solely because an old standard name is
  present. First bind an authority clause and add an independent regression
  fixture.
- Do not add a database migration without a tracked `DB_GAP_CONFIRMED` record.
- Do not alter Pipe Layout PDF unless exact ledger parity proves a regression.
- HVAC, fire protection and geotechnical CAD are unsupported in this phase and
  must be reported rather than synthesized.

## 2026-09-28 Persisted Floor PDF Wall/Opening Follow-Up

- The paired-dimension fix did not make the Floor Plan PDF visually equivalent
  to CAD: persisted rooms were still drawn as filled/stroked rectangles, with
  no source wall thickness or opening gaps. A red-before PDF vector test
  reproduced the missing 1,200 mm window gap on a 1:50 source-backed sheet.
- Wall intervals/faces now come from one pure geometry helper shared by the
  existing DXF wall contributor and Floor Plan PDF. PDF fills persisted room
  polygons, then plots wall faces, source windows and door thresholds. It draws
  a door leaf/arc only when persisted swing fields are valid. One-room overall
  dimensions are not duplicated as room dimensions.
- Local architectural, CAD-contract and MEP-mapper regression: 103 passed.
  Existing Floor Plan PDF generator selection: 3 passed. Scoped mypy passed.
  Structured comparison of old/new DXF A-WALL/A-DOOR/A-WIND entities found
  equal geometry and counts on both canonical floors. Rendered PDF visual
  inspection confirms the gap, wall faces and single overall labels for this
  synthetic one-room fixture only.
- 28I-13 and 28I-34 remain PARTIAL_LOCAL: no multi-room human readability
  verdict, one-run deployed PDF/DXF/Canvas registry, production-byte native
  round-trip, or AutoCAD GUI sign-off was obtained from this local repair.
  Final Phase 28I verdict remains `NEEDS_EVIDENCE`.
- The local synthetic native rerun on code SHA `0d8cef2` produced four ZIPs
  (canonical/A/B/C) and AutoCAD Core Console passed 69/69 assertions, including
  AUDIT, DWG round-trip and plots. Canonical ZIP SHA-256:
  `980a9ebd5c7fd9c5b80915c4ad1d9c9a6b7decedbcc58706c7b6aef7337ff374`.
  The plot still declares an architecture door source gap; the native result
  does not replace a source-complete real-house or GUI review.
- CI Required `36396760629` passed on `9fede13` (the PDF wall/opening and
  native-evidence commits). A subsequent five-room Scenario A PDF visual
  inspection found its source room subdivisions too faint when only persisted
  walls were stroked. The PDF now draws only interior source-polygon boundary
  edges as thin dashed lines and labels them `not walls`; exterior room edges
  are omitted so they cannot bridge a source window/door gap. Focused tests
  prove the partition is plotted while exterior edges are not. This follow-up
  still requires CI on its new SHA and does not close readability/live gates.

### 2026-09-28 Paired PDF dimension-oracle checkpoint

- A red-before mutation showed `verify_dxf_zip_quality` returned `PASS` for a
  two-page PDF containing only expected dimension numbers, with no plan or
  plotted dimensions. The old extractor searched the whole PDF for each floor.
- The cross-artifact gate now accepts only Floor Plan PDF candidates. It checks
  each page's level title, outermost horizontal/vertical overall dimension
  label, adjacent drawn stroke, and stroke length under the printed scale
  against the source map. Room-label extraction is limited to the matching
  floor page. The logic lives in the existing PDF trace module.
- Numeric-only and swapped-page mutations now fail. Paired generator output
  still passes. Focused paired tests passed 24/24 after page scoping; broader
  CAD/MEP tests passed 50/50 before that final change. No calculator, PDF/DXF
  renderer, API or production data changed.
- This does not prove every room dimension's geometric anchor, PDF wall parity,
  a source-complete real project, or Production Preview/Download bytes. Native
  deployed-byte and AutoCAD GUI evidence remain open. Final verdict remains
  `NEEDS_EVIDENCE`.

### 2026-09-28 Room-dimension trace follow-up

- A second red-before mutation removed a 5,000 mm room-width label while the
  same number remained elsewhere on the PDF page; the paired gate still said
  `PASS`. The PDF trace verifier now projects each source room bound from the
  DrawingSet through the independently measured overall strokes and checks
  horizontal/vertical dimension labels at that room's edges. Malformed drawing
  model evidence returns `FAIL` rather than crashing the oracle.
- Focused dimension tests passed 14/14; related cross-artifact tests passed
  19/19. Local canonical and Scenario A paired PDF/ZIP bytes passed the updated
  verifier; these are synthetic artifacts, not deployed export bytes. No
  renderer, calculator or export endpoint was changed in this follow-up.
- CI Required run `36402676666` for prior SHA `800e418` did not execute any
  steps: GitHub annotated the jobs with an Actions budget block. GCS evidence
  storage fallback does not replace Actions runner budget. Do not count this
  CI run, local pairs or native screenshots as live Phase 28I acceptance.
