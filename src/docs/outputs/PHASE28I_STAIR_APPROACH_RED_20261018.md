# Phase28I - Sourced Public Stair Approach RED

## Task Identity

2026-10-18 Asia/Bangkok; Artesia self-test/self-review; STOP protocol Phase3.
Canonical dirty checkout D:/Linux_Work/SCAFFOLD_canvas_detail, HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Goal ACTIVE; no production repair,
push/deploy or all36baseline completion.

## Authority References And Context Receipt

AGENTS, active28-SPEC/28-CONTEXT/28I-PLAN, referenced Goal attachment,
ROADMAP/STATE, original Obsidian16Oct Report issuse,33+3coverage register,
LIVE_ACCEPTANCE_TEST_PROTOCOL/REVIEW_PACKET_CONTRACT and
CAD_DOCUMENT_SKILL_ROUTING remain authoritative. Prior-turn relevant CAD,
aether-scaffold and graph tooling reads remain applicable; no context reset.
No external reviewer/subagent/core mocks. Root mechanism/necessary-contact
contract recorded in RCA before tests under Physical Stair Approach RCA Before
New Tests. This maps R16-A201-1 and physical source part of R16-A202-1.

CodeGraph exact _stair_reservations query located173-181; source trace:
_plan_brief_stairs -> reserved rectangle -> room packing -> room-only opening
derivation -> immutable architecture snapshot -> real export composition ->
actual room/wall/opening/stair contributors. evaluate_circulation_connections
266-310 checks room graph connectedness but no landing/public floor approach.
exports._map_dxf_composition emits empty floor footprints. Graphs are navigation,
not proof that a traversable floor/porch exists inside the building bbox.

## Acceptance Contract

1. MUST: hydrate actual hash-verified recorded architecture through the real
   source/export mapper, and fresh real Brief/design/PostgreSQL export input.
   Do not substitute dummy geometry, mocked API/calculators or old output IDs.
2. MUST: execute real architectural and stair plan contributors; save/reopen
   actual DXF and compare actual stair steps/landings/arrow/labels with source.
3. MUST: at the actual landing Z, independently measure gap/contact against
   sourced nonprivate room polygons, without treating a bbox as circulation.
   One continuous landing-edge contact must meet actual source profile width;
   separate touches are not summed. .01model-mm is numeric tolerance only.
4. MUST: isolated bbox substitution must not manufacture a passing approach;
   simultaneous rigid translation of measured real polygons preserves results.
5. MUST: preserve full assertion RED/exits/source freeze, full fresh API input
   hash, exact project/spec/run lineage and independent owned-project cleanup.
6. NON_GOAL: necessary surface contact is NOT complete physical walkability.
   Walls, actual door portals/swings, obstacles, headroom, source-supported
   corridor/porch regions, street/vehicle access and full paths remain mandatory.
   No arbitrary corridor, room dimensions, supports or stair coordinates added.

## Verified RCA And Measurements

The actual U-stair geometry exists and is drawn from its source. Its source
floor_access landings are not integrated with generated floor circulation.
Lower access landing is(0,0)..(1000,1000) atZ0. Nearest allowed room is Living;
source closest points(1000,0) ->(3000,0) are2000mm apart.
Upper access landing is(1200,260)..(2200,1260) atZ3000. Nearest public room is
Hallway Floor2; closest points(2200,1260) ->(6000,4000) are
sqrt(3800^2+2740^2)=4684.8265709628995mm apart. Both have0mm contact width.
Actual source profile clear width is1000mm; this is not a new legal minimum.

These values agree between the retained report source and the two fresh API
cases. Kitchen/utility/parking are included as permissive nonprivate candidates
on the lower floor; excluding service rooms did not manufacture the failure.
Bedrooms/bathrooms cannot be counted as ordinary public circulation. The upper
private rooms are closer but do not establish the required public approach.

This proves missing SOURCED approach surfaces, not that an unknown real/as-built
floor cannot exist there. Existing empty footprint means there is no current
authority to fill those gaps using the house bbox. Future legitimate corridor/
porch/floor regions need source lineage and geometric validation, not necessarily
a new named room. Extend the oracle to that real contract when introduced;
do not lock the product to rooms-only representation or approve unsourced fill.

Actual stair source-edge/arrow/label controls pass. That does not certify the
whole layout, legal access, structural support, headroom or actual printed scale.
The renderer can faithfully draw a source with inadequate circulation.

## Changed Files

| File | Scope / reason |
|---|---|
|src/backend/tests/helpers/report_stair_approach.py|Actual stair/architecture contributor replay; independent source-polygon contact reader|
|src/backend/tests/services/test_phase28i_report_stair_approach.py|8real-source cases:2contact RED,2ink controls,2bbox and2rigid-translation controls|
|src/backend/tests/integration/test_phase28h_design_run_roundtrip.py|2fresh actual API/DB/design-source/stair contributor cases with complete source input|
|scratch/run_phase28i_sanitary_baseline.py|Explicit stair_approach family; prior targets/defaults unchanged|
|scratch/audit_phase28i_stair_approach_baseline.py|Actual DXF/source/JUnit/hash/nearest-point/cleanup receipt|
|RCA/coverage/Goal/phase/Obsidian|Report-specific source gap and honest remaining gates|

No product calculator, packing/opening/stair solver, source schema or renderer
was changed. Earlier dirty production edits predate this continuation. Isolated
altered/translated source shapes test the independent reader only; they are not
new actual product outputs or replacement production inputs.

## Evidence Matrix

| Requirement | Actual evidence | Status | Remaining gap |
|---|---|---|---|
|1|Real recorded-source mapper and2fresh Brief/design/DB source inputs|EVIDENCE_BOUND|Not full exported CAD or Cloud generation|
|2|Saved/reopened actual stair CAD; source edge/arrow/label readback|BOUNDED_CONTROL|No native plotted scale or overall layout approval|
|3|Both floors gap2000/4684.8266mm, contact0 vs source1000mm width|ASSERTION_RED|Production circulation integration not repaired|
|4|BBox cannot alter result; translated real polygons preserve measurements|BOUNDED_CONTROL|Not full doorway/obstacle/swept-body reader sensitivity|
|5|1001source files unchanged;6DXFs reopened;4owned projects absent; full API hash matches|EVIDENCE_BOUND|Not full regression/actual CI/Cloud|

## Verification Log

Cwd D:/Linux_Work/SCAFFOLD_canvas_detail. Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8.
Environment names PYTHONPATH, DATABASE_URL, DATABASE_SSL, DEBUG,
SCAFFOLD_SKIP_DB_SEED(unit only). Actual API uses isolated owned PostgreSQL55439.
No mocking core logic, skips/xfail, swallowed errors or hardcoded project fixes.

1. Initial command:
   scratch/run_phase28i_sanitary_baseline.py --output scratch/report-stair-approach-baseline-20261018 --family stair_approach.
   unit2FAIL6PASS7.91s/API2FAIL19.76s,0errors/skips, exits1/1.
   Before/after1001-source freeze matched; SHA256
   bb6dfc4699b57c990df64eec5dc632d2bf45928d51faecc2ef4ddeb112064823.
2. Self-review added full actual API source-input.json, allowing independent
   recomputation of recorded source_payload_sha256 rather than trusting a label.
   No product or acceptance predicate changed; original evidence retained.
3. Definitive command:
   scratch/run_phase28i_sanitary_baseline.py --output scratch/report-stair-approach-proof-20261018 --family stair_approach.
   unit2FAIL6PASS5.41s/API2FAIL15.92s,0errors/skips, exits1/1.
   Before/after1001source files unchanged; manifest SHA256
   13994a0db4c01186763c0f2dcaa67257f740fde7147249ac67bc7246426ba28c.
4. Independent auditor --base scratch/report-stair-approach-proof-20261018:
   exit0;6actual DXFs reopened, both complete fresh source hashes/lineages match,
   stair ink/readbacks repeat, independent nearest-point distances match and
   all4exact-owned projects across both runs absent. Audit0 binds actual RED,
   not correctness/production completion.
5. Ruff helper/unit/API/runner/auditor: exit0. Not the full repo suite.

## Visual And Runtime Evidence

scratch/report-stair-approach-proof-20261018 contains full unit.log/api.log,
JUnit, exact commands/exits/source-manifest, actual DXFs, full fresh API inputs,
readbacks and receipt.json. Actual API floor1/2DXFs were rendered to
actual-stair-approach-floor-1.png and-floor-2.png and visually inspected.
These are colored partial modelspace diagnostics, not canonical Latest CAD,
native plots or full disciplinary exports. They visibly show the isolated
stair/landing and do not invent missing corridor fill. No Actions upload,
push/deploy or Cloud mutation; owned local test DB remains available.

## Known Risks And Unverified Items

No wall/door/free-width/obstacle/headroom/full route claim follows from necessary
contact. Ground porch/street approach, vehicle profile/turning, legitimate
non-room floor-region schema, private-room transit repairs, stair lighting/
three-way circuits, roof host/support, business documents/prices/BOQ, current
full regression/native and exact-SHA CI/Cloud remain OPEN. Full36baseline is
incomplete; do not begin production repair before that gate or explicit user
sequencing change. Human actual CAD editing remains DEFERRED, not PASS.
