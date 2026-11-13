# Layout Engine Type RCA

Status: SCOPED_TYPE_CLEAN_DOMAIN_REGRESSION_RED; Goal ACTIVE/no deploy.

## Latest Checkpoint

Additional full opening/room-program/CI modules85PASS23.20s, exit0:
scratch/phase28i-layout-extra-ci-20261029.xml. Source AST comparison to HEAD,
normalizing only16positioned_room/resolved_room Name nodes back to room, is
exactly equal (AST_EQUIVALENT_AFTER_EXACT_LOCAL_RENAME). This demonstrates
the edit's scope, not resolution of the report's3FAIL/6ERROR. All failures and
setup errors remain required RCA work. Full backend140errors/35files remains
exit1. Full CAD/API/native/current-SHA CI/Cloud/live/Ref80/B1-B10 OPEN/no deploy.

## Current Evidence And Unresolved Report Failures

Scoped types14 ->0; full backend140errors/35files/245checked still exits1,
scratch/phase28i-full-type-after-layout-engine-20261029.log. Related layout
run133PASS/3FAIL/6ERROR16.69s exit1 at
scratch/phase28i-layout-engine-regression-20261029.xml. Do not call this PASS.
All three failures originate in report_source_regressions's direct derivation
of doors on the immutable recorded16Oct room coordinates: utility ground access
through bathroom, bedroom3/bathroom2 upper access through another private room.
Six setup errors occur before stair assertions: real placement rejects C-17
ROOM_DEVICE_INVENTORY_NEEDS_DATA. Their fixture supplies recorded room boundaries
and recomputed circuits without newer stair/site placement dependencies.

Do not invent a door across nonadjacent geometry, change the old immutable
snapshot or waive that inventory rejection. Next RCA must inspect physical
adjacency, current source/materialization dependencies, and the fresh actual
pipeline separately. Preserve negative proof of the historical defect and
require positive current-source proof; no assertion flip without that evidence.
The pure two-loop variable rename is not yet blamed for these failures.

Expanded direct-import CI guard now includes calculators/root test folders.
Actual1FAIL/8PASS17.66s identifies11missing layout modules at
scratch/phase28i-layout-engine-ci-red-20261029.xml. All11added to CAD lane,
including the failing report source regressions, not just passing modules.
This configuration repair does not resolve their domain failures.

Actual scoped14type errors exit1:
scratch/phase28i-layout-engine-type-red-20261029.log. Backend last154errors/
36files. Root in generate_layout: source room dict loop leaves room typed as
dict, then reservation collision and bounded-solver loops reuse it for
RoomLayout objects. Runtime object bindings are valid; this is not evidence
that valid placement coordinates are wrong.

Repair only the two positioned-room local names and references. Keep every
condition, collision equation, max/round, source order/ID, fixed coordinate,
reservation, public-access rule and bounded solver call/budget unchanged.
No new defaults, casts/Any escapes, ignored errors or dimension changes.

CodeGraph fuzzy output points into retained scratch copies; use current real
calculator and direct callers/tests as authoritative, not those historical
copies. RAG older Phase23 documents provide context, not current gate proof.
Run scoped/full types and all direct layout/room/stair/source test modules,
check direct CI inventory; report original full CAD/API/native/exact-SHA CI/
Cloud/live/Ref80/B1-B10 separately and honestly. No local-only completion claim.
