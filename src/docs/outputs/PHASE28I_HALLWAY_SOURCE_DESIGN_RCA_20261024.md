# Phase28I Preliminary Hallway Source Design RCA - 2026-10-24

Goal ACTIVE, original scope unchanged. Artesia self-review only.

## Context And Authority

Read AGENTS, Goal attachment, STATE/ROADMAP/28I-PLAN, protected-layout RCA
and packet, CAD skill/routing, graph instructions, canonical CodeGraph context
for select_site_room_program, docs graph and agent BM25. Navigation is not
runtime acceptance. Existing broad326PASS1FAIL is real source evidence, not
Cloud proof. Human CAD editing/business-document correctness remain DEFERRED.

Latest human decision call_401a34b7d6f040c9b2d49e9c8a4eb9bd authorizes
openly designing a longer UNOWNED preliminary hallway when a new Brief adds
rooms. It does not authorize changing locked Rooms/walls/openings/stairs,
explicit dimensions, physical scale, inventory, tolerances or solver budgets.

## Root Owners Before Production Changes

1. room_program.build_residential_room_program creates a fixed4m upper hall.
2. residential_site_program.select_site_room_program tries only fixed-size
   original/compact/narrow programs. A wider site alone cannot provide public
   door frontage when the source hallway stays4m for more private Rooms.
3. stair_room_layout.place_stair_connected_floors has fixed-size intervals;
   it cannot design a longer public hall while pinning the actual stair and
   protected Room/door coordinates. Renderer changes cannot repair this.
4. brief_materialization and protected_layout_source currently preserve only
   finite profile identity. A new variable dimension needs structured, spec-bound
   persistence and exact replay, not dimensions inferred from human prose.

The existing4bed/3bath test remains positive and RED. Hallway insufficiency is
the current hypothesis to test, not a guarantee that authorization alone fits.

## Acceptance And Subtasks

H1 MUST prove RED on current real solver and changed-spec DB source before
implementation; preserve logs and old failures. No core mocks/skips/xfail.
H2 MUST extend only unowned standard_preliminary hallway LENGTH, never width,
in the final existing finite compact attempt. Use a bounded integer source
variable inside the declared envelope, no extra retries or increased budgets.
Fixed protected and explicit dimensions remain fixed, even if that means FAIL.
H3 MUST use solved dimensions for Room area/boundaries/walls/openings and all
downstream calculation/export source. Disclose room/floor, old/new dimensions,
reason and preliminary status. No CAD-only stretch or unpriced fake corridor.
H4 MUST persist structured spec-bound choice and replay exactly on the same
spec, including with atomic locks. Malformed/conflicting records must fail
explicitly; new specs may design again only within the authorized policy.
H5 MUST independently check exact locks, site/shaft/pairwise non-overlap,
public-door graph and landing contact; negative locked/explicit/infeasible
controls stay active. Determinism and actual DB replay need proof.
H6 MUST rerun affected broad suites and real source/export/native checks. Keep
all original Ref80/scale/text/value/CI/exact-SHA Cloud/live/isolation gates;
no release claim from a passing component or DB test. Original calculators
3FAIL6ERROR/prior mapper12FAIL are unresolved, not waived by this change.

## Evidence

Fresh baseline5FAIL6.57s,exit1,0errors/skips:
scratch/hallway-source-red-20261024.log/.xml. Four unit contract tests reject
the absent policy keyword;the actual DB positive fails genuine fixed-size
layout infeasibility across all permitted profiles. These are distinct REDs,
not five independently reproduced geometry failures. Local DB listener55439 was absent and
pg_ctl confirmed terminal; restarting only the existing isolated local cluster.
Connection failure is infrastructure, not engineering RED or a Neon incident.

First engine4PASS8.33s. Actual DB+source expansion26PASS1FAIL26.88s,exit1:
scratch/hallway-source-first-db-20261024.log/.xml. Real solver now fits but
new assertion catches source disclosure vs persisted Room length mismatch.
Root:Room.width_m/length_m are Numeric(6,2),while geometry solver ticks0.1mm.
The new dimension must be DESIGNED on the1cm Room-schema domain before
placement,not rounded after solving. Original coordinates/locks keep0.1mm.
Also minimize added hall length inside existing budget;do not publish an
arbitrarily maximal hall merely because a feasibility solution was found.

After schema-domain repair24PASS3FAIL21.48s revealed unintended opt-in for
initial,not expanded,programs. Handler now requires a genuinely larger NEW
program and a preexisting source inventory;initial/same-spec cases keep old
policy. Next explicit left/right expansion controls26PASS2FAIL22.91s:
left fits but exact geometry replay repacks unowned Rooms;right still infeasible.
Replay root is solving another packing problem with chosen dimensions instead
of consuming actual saved baseline source. Replay must pin existing complete
spec-bound source without changing its ownership status.

Captured right-source diagnostic holds ALL coordinates/ports/stair locks fixed
and varies only wet-bank layout preference:wet_core_right fails,area_rows and
wet_core_left both fit with hallway5.3m,source stair remains(5.5,5.0)m.
scratch/hallway-source-variant-diagnosis-20261024.log is DIAGNOSTIC,not product
acceptance. Root is the half-envelope wet-bank heuristic conflicting with real
fixed landing and door frontage. In final authorized hall-design slot only,
this preliminary pattern yields to actual source/public contacts,disclosed;
no geometry/portal/scale/door/overlap constraint is relaxed. No extra solve slot.

Retained-source confirmation28PASS24.00s,exit0,0errors/skips:
scratch/hallway-source-retained-confirm-20261024.log/.xml. New left/right
changed programs fit and replay exact Room dimensions,vertex/wall/opening IDs
and geometry,including saved stair payload. Complete current spec source pins
replay without changing user ownership statuses. Opening refresh validates and
retains real existing apertures rather than deleting/recreating them on replay.
One old negative adapter assumed Living owned a door;now it corrupts an actual
ground-floor forest door and confirms that real host,then rejects a foreign-floor
destination. No manufactured source door or waived assertion.

Record-corruption expansion17PASS1FAIL8.15s proves schema-precision hole:
scratch/hallway-record-corruption-red-20261024.log/.xml. Replay accepted a
0.1mm length not representable in Numeric(6,2). Shared domain precision now
drives solver AND record validation,with actual ORM scale assertions.

Fresh broad347PASS53.36s,exit0,0errors/skips:
scratch/hallway-source-wide-regression-20261024.log/.xml. Covers old327-case
group with original positive expanded to explicit left/right,plus19new hallway
domain/design/replay/corruption controls. Includes inherited unit adapter mocks;
NOT347real API journeys. No core mock added. Source/test/dependency freeze1139
named inputs SHA256a735145860191ad492f18ce8acd61afb338795b8d8c0ba0be94f992175bea94e.
Actual complete API export cohort now running,including a NEW protected-source
expansion scenario;no API/native/Cloud result claimed before terminal evidence.

## Actual Full Export RED And Next Owner

Terminal actual6API:5PASS1FAIL424.34s,exit1,0errors/skips:
scratch/hallway-source-full-export-20261024.log/.xml. Three standard complete
exports and2hosted-passage controls pass. NEW protected4bed/3bath expansion
completes real source/calculation/readback and exact protected geometry but
Generate returns400,not a downloadable package. Message:E-201 source
afa740ab-241c-5952-89f8-93ed73380e0b needs a source-backed detail:no clear
static rail path. It is the real roomless stair switch C-11 at6375,7335mm,
not a missing circuit or permission failure. Source/1139input inventory
verified unchanged after tests. No new native/Cloud PASS or replacement image.

Next owner:discipline_dxf_package._draw_rcp_room_paper_callout_attempt static
source rail admission at source anchors/real fixed glyphs and actual ring
outline. Need unpatched exception-context replay before renderer edits;
user already permits source-backed detail/capacity handling,not hiding source
or tolerances. Preserve actual RED and diagnose ink ownership first.

Unpatched frozen-source replay FAIL34.02s,exit1,same actual E201 switch:
scratch/hallway-power-unpatched-context-20261024/receipt.json and failure-context.json.
Zero core replacements,source unchanged;observer reads exception frames only.
The blocking real glyph is A-STAIR direction_label UP,not a circuit or dim number.
Actual viewport scale150;all ring ports lie within its1mm text clearance.
Root owner:stair_presentation.draw_stair_plan initially centers UP/DN;later
discipline_dxf_package._normalize_text_for_scale enlarges glyphs but does not
coordinate actual device/static text ink. Existing landing crop clamp already
has actual source-surface ownership. Extend that recipe with forbidden glyph
translation regions,inside the same visible landing,then invoke at final power
text scale. Never move landing/devices or shrink/hide UP/DN. True insufficient
space remains explicit capacity error. New real-source crop tests run RED first.

## Continuation - 2026-10-25

New crop controls2RED8PASS5.71s ->first repair9PASS1FAIL6.24s:the positive
test incorrectly reused an actual395mm cropped strip with no space for its
new obstacle. Positive now uses that SAME actual full1000mm source landing;
all old clipped-capacity tests unchanged.10PASS5.44s. Frozen full-source replay
still FAIL32.69s:actual UP at1:150 genuinely has insufficient landing space
for unchanged text/device1mm clearance. No false capacity acceptance.

Second owner:cad_package_contract._electrical_contract only locks1:100 when
its source-box fit predicts overflow;the later real annotation fit can instead
choose1:150 on A3. This violates the approved larger-paper1:100 overview recipe
for these crowded views. Make linked E201/E202 overviews declared A2/1:100,
unchanged1:50 linked details. No silent scale substitution or text shrinking.
Real-source contract RED precedes change;full export/native still required.

Existing earlier power fixture3PASS3.11s was already A2,NOT the reproducer.
Captured actual failing source through unchanged drawing-set builder into
phase28i_hallway_power_contract_source_20261025.json (SHA256
3c976b36b8e1a28c364f138064dd496c234d4ca0f2db828a2df158d25f4bfdb7),
bound to actual API source ebede12484309acfd17dba8001ff671bfee9054b2573db7ce3cf93951fe37bb1.
Actual contract1RED2PASS3.63s ->13crop/policy controls PASS5.66s.
New frozen-source full replay FAIL83.33s but advances past E201 to E202-Z02:
actual Receptacle outlet38eb2650-b231-5fba-9a68-cb5e8015c7ee starts at bottom
circle port(217.09,224.38590476) then turns UP through its own ring before
leaving. Guard correctly rejects. Request currently excludes own circle and
does not encode permitted outward departure;fix router request/candidates/
search,not the post-route guard. Own-circle physical constraint is distinct
from approved0.5mm buffers to OTHER circles. Full new export still FAIL,not PASS.

Expanded current663tests662PASS1FAIL106.62s (no errors/skips) exposed a second
real source replay contradiction. Focused1PASS1FAIL5.83s captures exact source:
scratch/hallway-replay-current-diagnostic-20261025/.../actual-protected-replay-error.json.
Initial naive rectangle check mixed floors and is NOT root evidence. Correct
floor-filtered actual source check finds ZERO exterior exposure collisions,
but retained door to Floor2 BED-02 extends to9.6153m vs Room end9.3903m.
See scratch/hallway-replay-constraint-diagnosis-20261025.log. No constraint waived.
Root:opening_layout._fit_opening_position centers a door in the gap before a
reserved span without capping that gap at actual available contact end. A
reserved stair/other door beyond the contact can pull a new aperture225mm past
its destination. Must cap the usable gap before centering;keep real recorded
old aperture contradiction and source guards. New narrow unit RED first.

## Current Final Evidence - 2026-10-25

Contact-gap unit1FAIL31PASS1.00s,exit1:
scratch/hallway-contact-gap-red-20261025.log/.xml. General gap_end now capped
at free_end before centering,not a project-ID fix.32opening tests +2actual
left/right protected expansion/replay34PASS4.94s,exit0. Exact original
Room/vertices/walls/openings/stair/record replay assertions unchanged.

Final expanded group664PASS102.94s,exit0,0errors/skips:
scratch/hallway-contact-final-regression-20261025.log/.xml. Includes source,
actual isolated DB,opening/contact,existing annotation and bounded ink-work
controls. Some inherited unit tests replace adapters;no new core mocks and
NOT664API journeys. Earlier663group662PASS1FAIL remains retained,honestly
classified;it found the real door-contact bug,not waived source constraints.

Latest NEW actual protected-source expansion API1FAIL98.04s,exit1,0errors/skips:
scratch/hallway-contact-final-api-20261025.log/.xml. Actual Brief/baseline Run,
DB authoring/spec revise/new Run/calculation/protected-source readback succeed;
Generate400:E202-Z02 source8f94cbe3-4baa-5706-9995-b78ad872ae15 leader crosses
its source outline. No package/download/native/gallery exists for this cohort.
Frozen-source old-ID replay and NEW actual-ID API both demonstrate general
departure defect. Do not merely add a source-ID exception or change a fixture.
Original6API5PASS1FAIL424.34s is PRE presentation/door repairs,not current full
API PASS. Source-only/individual-sheet progress is not output acceptance.

Current1140named runtime/test/dependency inventory:
scratch/hallway-contact-final-runtime-freeze-20261025.json SHA256
d12f1cbe6dea2b02f9f1a7bfe9498a1fa8b9d2180344e62b8f454210e829900f,
verified unchanged after final executions BEFORE status documents. No edits
during tests. Earlier inventories are historical,not relabelled current.
Independent exact-owned read-only local DB audit6original API projects and
1latest project confirms all projects/runs/specs/floors/rooms0. No unrelated
deletes or remote DB work. PostgreSQL restart was ONLY isolated localhost55439.

Whole calculator rerun before contact fix603PASS3FAIL6ERROR9.20s,exit1:
scratch/hallway-source-calculators-regression-20261024.log/.xml. Frozen old
private-transit scene/placement adapter issues remain enabled;not rerun after
contact fix and not declared closed. Prior full mapper12FAIL unrerun. Existing
ci-cd.yml Run backend tests command collects tests/ including new files/API
parameter;this is inspected wiring,NOT executed Cloud evidence. No new Actions
uploads/storage use,push/deploy or product RAG/remote DB mutation.

## Next Safe Action / Full Goal Still Open

Add source-outline outward departure to orthogonal annotation request,candidate
generation/selection and search,with actual retained route RED. Preserve0.5mm
overview buffer to OTHER rings;own-ring departure is a separate physical
constraint. A boundary anchor may go outward/tangent,not back through its ring;
center-origin policy must remain explicit and not be confused with edge-origin.
Current post-route guard stays. Do not only filter a final route and pretend
the planner searched valid alternatives,or add unbudgeted retries.

Then rerun relevant full regression/actual complete exports/native,all original
Ref80/value/scale/text/CI/exact-SHA Cloud/live/isolation gates. No new native
images substituted for the prior verified41page gallery. Human edit/business
correctness DEFERRED,not PASS. Goal ACTIVE,LOCAL_COMPONENT_PROGRESS only.

## Preservation / Context Closure

All18changed owner/test paths Ruff exit0;scoped git diff --check exit0 (line
ending warnings only). Original vault report260975bytes SHA256
0301823a37426927696658a3bea8832f74e5913442f386edb9fa8d17e5c88621
preserved as EXACT byte prefix. Append-only new report263773bytes SHA256
54d021b63672d85c09d2ff7ca30c580b57769fb4cc846e70c27d1bc8bc0ff177.
Backup:scratch/vault-report-pre-hallway-design-20261025.md. No prior images,
comments or latest snapshot were overwritten. Header statuses now point to
this source/actual RED,not the older pending hallway question. Canonical
CodeGraph/docs graph/Graphify/agent BM25 refreshed after status docs;agent
navigation only,not product RAG or acceptance. No required exec/test/native
session left pending at handoff. Goal remains ACTIVE;next action above.

Final whitespace check found one extra trailing newline in the new opening
unit test. Removed ONLY that newline,proved reconstructing it restores the
EXACT tested file hash9f791d663dc392797fa8c7c384d90ae6b63bb1e1baeb2a638bff01b780b28989.
No test logic/assertion changed.32opening tests rerun PASS0.77s;scoped diff
--check now exit0. The original664/API receipts remain bound to d12f1cbe...
inventory,not relabelled. Post-handoff inventory captures AGENTS status and
this format-only test change;production source/dependencies unchanged.
