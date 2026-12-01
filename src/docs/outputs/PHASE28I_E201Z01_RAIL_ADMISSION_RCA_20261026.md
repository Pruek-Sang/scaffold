# E201-Z01 Callout Rail Admission RCA

Status:ACTUAL_ALLOCATION_RED_WITH_FEASIBILITY_WITNESS;not routing/native PASS.
Full Goal/Ref80/exact scale/source/readability/bathroom scope unchanged.

Actual API Generate400fail captured without replacing any core function:
scratch/electrical-rail-actual-capture-20261026/failed-allocations.json,
SHA0679fac83d557121f8f55a0de12faaa61db36bb2f721c2a7911755463e6f53fa.
Original frozen API source SHA f8a655db621331933341cd7e2849ba41bfae0de9616f3e068c59c3e3bcce4935.
Full local generation reproduces same exception/source ID and exit1;source
bytes and GeneratorInput verified unchanged. Traceback retained beside capture.

## Exact Scope

E-201-Z01,power_plan1:50,25callouts,27fixed-text rectangles.
Viewport paper bounds55/109/365/267mm;gutter7mm,side width45mm,
top20mm/bottom32mm bands,0.5mm staircase,local banks112.49458..303.75542mm.
Failure device72c84867-e63c-5e0d-b058-ad5a95521cc1,receptacleR-C-06-3,
anchor215.637/187.046095mm,measured label width34.384038mm.
All4static side travel costs finite. Actual room/card/source metadata kept.

## Root And Witness

sanitary_annotation_layout.layout_sanitary_paper_callouts.admit greedily chooses
one side per label. After failure it retries a constrained-name-first ordering,
but never reconsiders an early admitted label's side. Real data has a feasible
allocation. Allocation-only diagnostic changes one artificial admission priority
and finds all25placements after6trials,keeping original anchors/text measurements/
frames/fixed ink. This is NOT a real path-cost,route or engineering PASS.
Receipt:scratch/electrical-rail-order-witness-20261026.json.
Do not ship a source-ID exception or zero out measured travel costs.

## Repair Contract

Keep already successful layouts unchanged. Only after both existing orderings
fail,try a finite deterministic seed-and-side reallocation:each actual callout
and each finite permitted side once,then admit remaining labels in stable
constrained order. Use original measured travel costs and all existing text/
stairs/frame/fixed-ink checks;never alter the source/cost matrix or hide a row.
Finite bound<=4*callout_count plans,allocation only;no A*/routing cap increase.
Require source-complete placement and independent pair/fixed-text rectangle
checks. Actual captured RED precedes fix;then rerun exact full source/API and
actual native/live before claiming repair. Routing may still fail independently.

## Implemented Allocation Repair

Actual captured fixture copied byte-exact into
tests/fixtures/phase28i_e201z01_rail_admission_20261026.json.
New actual-source tests2RED reproduce the exact original device exception,
including reversed callout input order. After bounded seed-side fallback2PASS
7.33s;each asserts all25unchanged callouts,unchanged complete input arguments,
independent Shapely measured-label rectangles against each other/fixed text and
deterministic repeated output. No measured cost replacement in production/tests.
Original diagnostic priority matrix remains explicitly artificial witness only.

admit now accepts internal only_side option. After both legacy greedy orderings
fail,try each finite original side per constrained-order seed,reset all rail
state,admit that seed then original remaining constrained order. Keep all band/
stair/text/width/ink guards and leave previously successful paths unchanged.
No source-ID branches or A*/states/wall/24plan cap edits. Scoped RuffPASS.
Related shared-rail/mapper/fixed-ink/CAD-truth regression is running;full exact
source export,new API/native and Cloud remain unverified. Goal ACTIVE.

## Terminal Broad Regression

e201z01-rail-admission-related-20261026.log/xml:1292PASS13FAIL812.90s,
exit1,0errors/skips. Shared rail tests,new actual-source allocator controls,
fixed-ink and CAD-truth scopes passed;13failures are in mapper module.
Do not infer all13are new regressions:historical mapper12FAIL remains documented
but requires named evidence comparison. Current failures include2legacy detail
reservation assertions,1dimension-wall collision,3pump-room/quantity cases,
1global sanitary dimension exclusion,4SLD crossing assertions,1house matrix
leader metric and1live-scenario sanitary leader metric. Keep all raw failures.

Global sanitary dimension exclusion conflicts with authorized bathroom B2/BC14:
wet-room details now must carry original owned dimensions. Replace only that
obsolete all-P prohibition with per-sheet overview exclusion,detail-owner/ID
inventory and original numerical measurement proof. Prior actual8dimension
DXF/native evidence supports this contract update;do not weaken other failures.

Targeted dimension-contract rerun reached later stale blanket A3 media assertion:
actual594mm versus old420mm. User already authorized larger paper/overview1:100.
Require actual per-sheet manifest policy paper format,exact ISO dimensions,
unchanged10mm margins/plot origin and viewport physical scale/inside-paper
checks;do not remove media/scale verification or treat this as renderer repair.
Receipt:sanitary-detail-dimension-contract-20261026.xml1FAIL21.58s.

## Named Baseline And Contract Verification

Structured XML comparison receipt:e201z01-rail-baseline-comparison-20261026.json.
Baseline public-power-crop-mapper-regression-20261024.xml had12FAIL;current
broad run13FAIL. Eleven named failures common;old rotated RCP case no longer
fails. Newly failing names:global sanitary dimension prohibition and house
variation matrix leader metric. This is named-result comparison,not causal
bisect or proof remaining bugs are acceptable. Keep all13original failures.

Updated only global-dimension/media test per authorized contract. It now proves
overview contains no architectural dimensions;every wet-room detail has exactly
its two original owned dim_id values and unchanged measurements within1e-6mm,
plus>=2.5mm dimension text. Physical paper must equal declared A2/A3 policy,
default A3 only for absent policy;all margins/plot origins and viewport bounds
remain checked. Added view-height/paper-height exact scale assertion1e-9abs.
First media update failed on None policy (record kept),then exact canonical
default handling;targeted final1PASS22.60s. Full1305suite NOT rerun after this
contract update;do not extrapolate a new aggregate green count.

## Exact Frozen Source Export After Repair

Full LOCAL frozen-source replay exited0,truthPASS/errors[],source unchanged.
ZIP f2cda3e5dce1cd2a1bcbdb37460480d902e8cfb44d5fd579ac1a0df9ab7fca3c,
scratch/e201z01-rail-admission-full-replay-20261026/package.zip.
New genuine local export220adb49-7316-4ef6-9b5d-4f334759facc,NOT persisted API.
1163runtime/dependency inputs verified unchanged;freeze manifestSHA
d3a792f9bdcf052d88364e9fd9884d1362bc74a3c7e654b1df41f98168bf1b46.
Independent delivered-ZIP source audit42door/solid-fixture pairs,0conflicts,
exit0 (e201z01-replay-door-fixture-sweep-20261026.json). This is preliminary
source footprint/contour interference scope,not installation/code certification.
Serialized detail reader8dimensions/4rooms/value/1:25stylePASS,exit0
(e201z01-replay-wet-dimensions-20261026.json). Native/crop visibility separately
unverified;actual API repeat/old-run compatibility/all remaining regression/
native/full Ref80/bathroom B1-B10/CI/exact-SHA Cloud/live remain OPEN.
No push/deploy/upload,remote DB changes or scope reduction. Goal ACTIVE.
