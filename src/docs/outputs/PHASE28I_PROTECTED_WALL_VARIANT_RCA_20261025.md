# Phase28I Protected Wall Variant Reconciliation RCA

Status:LOCAL_ROOT_REPAIR_AND_API6_PASS. Goal full scope ACTIVE.
Parent:PHASE28I_E201_FRESH_API_BUDGET_RCA_20261025.md and latest native38 packet.
Actual API6PASS472.68s;1155inputs unchanged. Cloud/native-current still open.
No external reviewer,source lock removal or budget rise.

## Observed Failure And Data Flow

Original broad1765PASS1FAIL272.26s retained. Initial test used random project
UUID and omitted layout_variant,so legacy compatibility chose either left or
right. Same-spec second call always requested wet_core_right. This hidden test
input explains nondeterministic reproduction,not the engine's infeasibility.
Do not change UUID fallback or assume a passing random repeat repaired anything.

Test now explicitly covers left->left,left->right,right->left,right->right.
Actual DB4cases:3PASS1FAIL9.07s;only left->right fails. Raw log/XML and exact
source error at scratch/protected-wall-four-transition-red-20261025*. Production
bytes unchanged. Error:SiteInputError NEEDS_CLARIFICATION,site.layout,from
select_site_room_program.fit -> generate_layout -> place_fixed_rooms CP-SAT
INFEASIBLE. First sort-order room LIV-01 fixed at local(0,0.0001,4,5)metres;
actual wall/vertices/openings preserved in source constraints. Site usable
8.397x12.171m;source program7rooms with original dimensions. No value guessed.

## Owners Before Implementation

- layout_engine.select_layout_variant:legacy UUID fallback ONLY when source
  absent;new explicit source must not be silently overwritten.
- protected_layout_source.load_protected_program_source:owned wall protects
  entire room rectangle and actual aperture/exterior access. Captured source
  is the authority,not a new generated substitute.
- bounded_room_layout.place_fixed_rooms:hard wet-side half-plane constraints,
  fixed-room/aperture/public-door constraints and finite CP-SAT search.
- residential_site_program.select_site_room_program:retains selected profile
  when source protected;no automatic compacting/changing those dimensions.
- brief_materialization.materialize_brief_to_rooms:maps real infeasibility to
  structured clarification before persisting changed source.
- services/test_brief_materialization.py:old unconditional success expectation
  must not be weakened until policy/geometry root is independently established.

## Required Diagnostic / Acceptance

Re-run exact captured source with explicit wet-side/public-access combinations
using real generator and independent rectangle/lock checks. Determine whether
only the requested strict wet bank conflicts,public door source conflicts,or
the engine imposes a false condition. If feasible under current requested
semantics,fix general engine rule with RED. If truly source-conflicting,prove
explicit clarification and complete DB geometry/status/provenance immutability;
never convert arbitrary failures into passing negative tests. Original same-
side successful materialization and opposite-direction controls remain required.
No change to locked dimensions,source positions,scale,inventory or safety gates.

## Captured-Source Policy Diagnostic / Contract Correction

scratch/diagnose_phase28i_protected_wall_layout.py runs the real unmodified
generate_layout with exact captured program/protected constraints. Results:
left+public accessPASS,area_rows+public accessPASS,both with independent source
rectangle/containment/no-overlap checks;right+public access is proven CP-SAT
INFEASIBLE. Runs without public access time out within unchanged limits:UNKNOWN,
not evidence of geometric impossibility or permission to route through bedrooms.
No caller/solver monkeypatch,source resize or constraint suppression in product.
Receipt:scratch/protected-wall-policy-diagnostic-20261025.json.

Root is old test's unconditional successful rematerialization expectation after
an arbitrary variant change:it omitted the valid source-conflict clarification
branch already required by the plan. Production correctly keeps locks/dimensions
and rejects current requested public-access layout. It must NOT be changed to
silently area_rows fallback or profile shrink. This is a test-contract correction,
not a claim engine now automatically honors an infeasible right-side request.

Required corrected test:explicit4transitions;left->right expects exact typed
site.layout/NEEDS_CLARIFICATION with protected source and proven infeasibility
cause,then assert full actual DB geometry/status/provenance/assumptions unchanged.
Other3transitions must succeed with full protected-unit invariance. Only after
an explicit new area_rows user selection may the conflicting case succeed;
same locked unit and all room dimensions must still match. Persist actual test
spec changes before calls;never use random UUID parity to make a case pass.
No production change/skip/arbitrary-exception acceptance or weaker lock assertion.

## Superseding Correction: Door Ownership Was Missing From Diagnosis

Do NOT implement the preceding fixed left->right clarification expectation.
It was tested and failed DID_NOT_RAISE with another actual DB source. Raw trace
protected-wall-persisted-policy-trace-20261025.json proves actual source differs
in internal_apertures:one real source has the bathroom door hosted by Living,
the failed source stores the same physical interface on Bathroom instead.
Door ownership can depend on source IDs even when room placement is identical.
Thus four variant labels alone do not make a deterministic protected-source
fixture. Production bytes still unchanged;the attempted expectation was removed,
not accepted as a passing negative test. Four positive source-preservation
transitions/full unit and dimension checks remain enabled.

Confirmed code direction:load_protected_program_source selects Opening only
where room_id is protected,ignoring doors whose connects_to_room_id is protected.
That drops a shared aperture constraint and can falsely apply a wet-bank rule
to its neighbor. _refresh_preliminary_floor_openings likewise retains only
protected-host openings. Fix must preserve the actual shared interface in either
storage direction,without freezing unrelated rooms or changing lock status.
Incoming host may move only within real aperture/room constraints;rebase its
local offset from fixed physical world span,not move the door in world space.
Retain opening ID/dimensions/catalog/provenance and validate before mutation.
Add real DB incoming-door RED before implementation;no broad exception waiver.

## Confirmed RED And Root Repair

protected-incoming-door-red-20261025:1FAIL2.72s,
INCOMING_DOOR_CONSTRAINT_MISSING from a real generated UTL-01->BED-02 doorway.
No return/calc/database mocking. Root change after this RED:
protected_layout_source loads incoming door/host source,validates actual same-
floor owner/axis/host span/destination boundary,adds neighbor edge/span constraints
without locking its whole room. Frozen Decimal world span passes to opening
refresh. Refresh retains that actual opening ID/catalog/size/status/provenance,
rebases only its local wall offset after host motion,and validates full proposed
door graph before applying writes. No protection status added to neighbor rooms.
Defaults unchanged when no protected incoming aperture exists.

Five actual DB incoming-source/four positive-transition tests5PASS4.05s.
Added independent Decimal world-plane/span and complete incoming-row/protected-
room metadata assertions after real area_rows rematerialization. This is an
additional source topology check,not a negative exception waiver. Full original
unconditional successful four-transition expectation retained for these cases;
the attempted broad test-clarification shortcut is NOT delivered.

## Terminal Local Regression / Real API In Progress

All6actual internal door edges now tested in separate real DB materializations;
13focused controlsPASS6.89s. Five offsets changed while Decimal world spans,
opening identity/catalog/status/provenance and protected Room metadata remained
exact. Actual receipts under protected-incoming-all-edges-20261025,not hand-made
images or a UI claim. Incoming source query ordered by actual Opening.id.

protected-incoming-final-related-regression-20261025:1775PASS223.53s,
exit0,0errors/skips;1155runtime inputs/dependencies verified unchanged.
Freezecf75b1e8bdff8968f417bc705760142beeabe4e004e8526060ff37f1cfa90068.
This supersedes former1765PASS1FAIL only for the covered affected suite,not all
calculator/mapper/original Goal gates. Four positive initial/target transitions
and complete protected-unit/dimension checks remain;no clarification exception
accepted in their place. Fresh6actual API/DB/Generate/Download tests now running
under same freeze;do not infer their success from unit/integration regression.

New incoming invalid-source mutation cohort/legacy plot/full calculator/mapper/
finish-grid/capacity/Ref80/bathroom B1-B10/native/CI/exact-SHA Cloud/live still
OPEN. No deployment or Actions upload. Goal ACTIVE,not complete or blocked.
