# Phase28I Protected Layout Source RCA - 2026-10-24

Goal ACTIVE,full scope. Previous turn progressed actual no-site source,adapters
and native41page verification. Current source read with canonical CodeGraph,
AGENTS/Goal/STATE/28I plan and prior sketch RCA. No external reviewers/subagents.

## Root Owners Before Implementation

1. brief_materialization creates default stair pose before loading source locks;
   protected-source flag then disables moving that new default. Actual saved
   origin3375/11575.1mm is replaced by site corner in the failing solver input.
2. stair_room_layout has no actual fixed Room position or preserved aperture
   constraints. Skipping later Room writes cannot prevent new adjacent rooms
   from occupying/missing the actual protected wall/door destination.
3. bounded_room_layout/layout_engine have the same missing fixed-source input
   for one-floor programs. All solver paths must consume the same constraints.
4. Source protections are atomic:Room OR vertex/wall/opening ownership protects
   the Room's geometry. Current top-level Room reconciliation only checks Room
   status/source;it must retain the atomic ownership contract too.
5. Prior finite compact selection must be reused explicitly for source replay,
   not reset all other rooms to larger defaults or choose a new profile under
   a lock. Existing legacy Assumption has text only;parse ONLY a finite known
   profile identifier prefix,never infer dimensions from free prose.

## Acceptance

P1 MUST load actual locks/stair pose before default preflight. Re-solve current
levels/profile at saved pose;explicit design/protected stair conflicts reject.
P2 MUST feed exact rectangular Room/source dimensions/coordinates into solver,
plus actual preserved internal aperture contacts/exterior wall exposure. Unknown
Room/destination,nonrectangular/arc/mismatched source requires reconfirmation.
P3 MUST preserve atomic geometry/host spans/IDs;current Brief explicit dimension
or removed locked Room conflicts fail,not silently override. Reuse finite known
selected profile,disclose protected-source ownership,do not change solver budget.
P4 MUST actual DB same-spec replay for Room/vertex/wall/opening/stair locks,
including compact source;original different-spec positive remains enabled.
Negative removed/changed/unsupported source stays explicit and unchanged.
P5 MUST real broad/full API/saved/native and all original gates remain;no full
Goal/Ref80/CI/Cloud acceptance from these source checks. No deploy on RED.

## Existing Actual RED

Prior broad303PASS2FAIL23.87s,full traces in stair-sketch-wide-regression log.
Actual same-spec1RED2.97s source preimage proves original profile4x5m Room and
saved pose. Different-spec original test also RED. No failures suppressed or
converted to expected errors. New unit/expanded actual-source cases run before
production modifications;missing keyword/import failures are contract RED,
not counted as actual geometry defects.

## Actual RED / Dependency Evidence

Expanded baseline12FAIL2PASS9.12s,exit1:10actual DB original/compact ownership
cases fail default pose/lock,2pure adapter contract imports absent. First source
repair12PASS3FAIL10.63s:8atomic Room cases pass;2stair-only tests over-asserted
UNLOCKED Room pose,corrected to exact stair geometry +unchanged Room dimensions
(not weakening any actual lock). Original changed-program case remains RED.
Variant2RED3.00s proves wet-bank heuristic conflicts with actual fixed source;
source-constrained Rooms/destinations take priority over layout hints. Actual
external entry/exposure may be inside enlarged envelope,not on its perimeter.

Second15PASS1FAIL10.62s. Domain expansion13PASS8FAIL14.27s found5no-site extent
drifts,2actual public-door graph failures and1negative test adapter picked no
internal door on selected host. The source Room need not OWN the graph door;
adapter now corrupts an actual host door to foreign-floor destination. No
invented doors/stubs. Stable neutral-origin sketch sizing preserves original
disclosure while actual solver uses saved pose;absolute explicit pose still
bounds sketch. Actual opening forest now starts with retained real doors and
spans,then adds only editable hosts. No discarded protected tree edges.

Domain confirmation24PASS14.40s,exit0. Includes original/compact/no-site,all5
ownership kinds,one-floor fixed source and3actual conflict negatives. Retained
Room/walls/openings/vertices and actual stair geometry checked;stair-only locks
allow UNLOCKED Room placement to change,not source stair/dimensions.

Broader207PASS1FAIL30.55s,exit1. Old changed-program case still infeasible;do
NOT mark it PASS. Actual structured source/constraints/stairs captured in
scratch/protected-reconciliation-diagnostic-20261024/.../actual-protected-reconciliation-error.json.
Independent real-solver ablation confirms original program infeasible even
with all locks removed/free stair. First probe forgot WCS-to-local reservation
conversion,reported source error only;corrected confirmation log retained.
No ablated result counts as production acceptance. Source-aware finite compact
profiles on NEW specs skip protected/explicit dimensions;existing-spec profile
cannot silently change. This follows prior user approval for disclosed compact
defaults,not permission to resize any locked source. Still1FAIL24PASS15.59s:
even permitted compact choices cannot fit this new program under exact source.
Question raised whether unowned preliminary hallway may be lengthened openly
or user must clarify first. No new hallway sizing rule introduced meanwhile.

Additional real DB source-lineage RED1FAIL3.01s:protected stair source_spec_id
rebased to next spec but input_provenance.source_spec_id remained old. Owner is
_persist_stair_sources protected branch. Update ONLY that lineage field after
exact geometry preflight;preserve actual stair geometry/hash/status/pose.
Log:scratch/protected-stair-lineage-red-20261024.log/.xml. No mocks/suppression.

Current selected25PASS15.91s,exit0 after lineage fix. First actual5API PASS
340.65s and native41pages generic/RCP PASS on inventory72e25aba04056129e7c7a4d4293fbe9908452628f08ba6ae81630acc07f4d10d.
First broad325PASS2FAIL36.30s found a genuine regression:the provenance repair
also wrote metadata for a SAME-spec legacy protected stair. Original unit
test_same_spec_confirmed_stair_can_be_read_without_rewriting caught it. Repair
is now conditional on actual spec change;no same-spec rewrite.26selected PASS
15.31s,exit0,including actual new-spec lineage and original exact legacy unit.
Fresh API/native/broad verification restarted on final1137named inputs:
5a5b2adebdc114b017a5db7ad99d4ee156600fbc042cf71ae29dc64216da0707.
Earlier receipts kept,not relabelled final-source proof.

## S7 Follow-Up Evidence Boundaries

Old calculator fixture SHA256a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915
rechecked unchanged. Its3private-transit tests directly reconstruct OLD fixed
RoomLayout coordinates and derive doors;they do not call current Brief source
placement. Cannot repair an impossible old scene by painting a corridor or
overwriting this evidence. Trace original Brief/current source reconciliation
and retain old invalid scene as explicit negative before any adapter change.
Its6placement setup errors pass only circuits/Rooms into current placement API;
current stair source inventory path needs inspection before claiming an adapter
fix. Keep all3FAIL/6ERROR enabled and distinct from connection/native errors.
These observations are next RCA inputs,NOT closed issues or fabricated PASS.

## Final Current Local Evidence

Final26selected PASS15.31s,exit0,0errors/skips:
scratch/protected-source-legacy-confirm-20261024.log/.xml. Includes real DB
original/compact/no-site atomic source/one-floor/conflict/lineage tests,real
solver controls AND one pre-existing legacy mocked-DB adapter unit contract;
not26real API scenarios. No new core mock/skip/xfail/assertion suppression.

Final actual3complete Brief/Run/Generate/Download/DB-byte/source/CAD truth/
Power/RCP exports +2hosted-passage saved-DXF tests5PASS337.60s,exit0,0errors/skips:
scratch/protected-source-final-export-20261024.log/.xml. This normal-path cohort
is NOT the unresolved changed-program4bedroom/3bathroom scenario or a claimed
human editing/live Cloud proof. Final two-floor ZIP687145bytes SHA256
512e8570d0ecdc6e51be83e0c2e348ed0f9deee0943c6abb9f0d010c7765858d.

Final native scratch/acceptance-runs/protected-source-final-native-20261024:
actual4files A9/E17/P13/S2=41pages,open/save/reopen AUDIT0/0 and plot exit0.
Generic reader exit0 PASS41,all drafting/physical scale/schedule/panel errors[]:
scratch/protected-source-final-native-generic-20261024.json. Shared RCP reader
exit0 PASS18actual source arc legs,errors[]:
scratch/protected-source-final-native-rcp-20261024.json. Twelve font sidecars
confirm exact release/unchanged font+Registry;no installation repeated. Actual
current E201 inspected. Full41PNG gallery/captions copied with verified hashes:
vault Artifacts/2026-10-24 Protected Source Regression - Native CAD Snapshot.md.
Prior images/comments preserved. Not full Ref80/domain/LOD350 approval.

Final broader326PASS1FAIL37.31s,exit1,0errors/skips:
scratch/protected-source-final-wide-regression-20261024.log/.xml. Legacy rewrite
regression repaired;original changed-program test STILL RED. Whole calculators
rerun603PASS3FAIL6ERROR7.97s,exit1:
scratch/protected-source-calculators-regression-20261024.log/.xml. Prior mapper
12FAIL remains unrerun/unresolved this turn. No full-suite/Goal PASS inferred.

Named1137runtime/test/dependency inventory verified unchanged after final
API/native/regression before final status docs:
5a5b2adebdc114b017a5db7ad99d4ee156600fbc042cf71ae29dc64216da0707.
Earlier pre-legacy-fix API/native receipts remain immutable/historical;new
cohort truly reran after final code. Independent exact-owned local read-only
audit5final API projects/runs/specs/floors/rooms all0,exit0:
scratch/protected-source-final-owned-cleanup-20261024.log. Not unrelated cleanup
or all transaction-scoped service tests. No remote DB/product RAG/Actions upload.

## Remaining Decision And Full-Scope Gates

Pending user question:may UNOWNED preliminary hallway length grow openly on a
new requested program,or must clarify first? Locked Room/wall/aperture/stair
geometry and all numbers/scale remain protected either way. No hallway sizing
rule added yet. Existing authorization for disclosed compact profiles is NOT
extended silently to arbitrary hallway dimensions. Original positive test not
changed to xfail/expected error. Continue S7 source-adapter RCA above meanwhile.
All original per-sheet Ref80,physical source/value/scale checks,whole regression,
exact-SHA real CI/Cloud/live/isolation remain OPEN. Human CAD edit/business
correctness DEFERRED,not PASS. Self-review LOCAL_COMPONENT_PROGRESS,Goal ACTIVE.

## Final Evidence Preservation

Final1137named post-status inventoryd61340171188458bc5f8cf75f146fbbdc94b87e25e1aa2c28f7a4c21bc254aac
differs from tested5a5b2ade... inventory ONLY AGENTS.md status text;all listed
runtime/tests/dependencies unchanged. Scoped diff --check and11owner/test Ruff
exit0. Vault report exact256896old bytes preserved as prefix;new260975bytes
SHA2560301823a37426927696658a3bea8832f74e5913442f386edb9fa8d17e5c88621.
Latest Snapshot entire previous body preserved exactly after new pointer.
Fresh backups:scratch/vault-report-pre-protected-source-20261024.md and
scratch/vault-latest-pre-protected-source-20261024.md. All required API/native/
test sessions terminal;no live helper left pending. Canonical CodeGraph/docs
graph/Graphify/agent BM25 refresh after final docs,not product RAG/remote DB.
