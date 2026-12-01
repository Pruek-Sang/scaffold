# Phase28I - Roof / Floor Identity Transport RED

## Task Identity

2026-10-18 Asia/Bangkok; Artesia self-test/self-review, STOP protocol Phase3.
Canonical dirty checkout D:/Linux_Work/SCAFFOLD_canvas_detail, HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Goal ACTIVE; full36baseline incomplete.
No production repair, push/deploy, migration or engineering approval.

## Authority References And Context Receipt

AGENTS, active28-SPEC/28-CONTEXT/28I-PLAN, ROADMAP/STATE, referenced Goal,
R16-A301-1/roof-host/section source requirements, original Obsidian report,
LIVE_ACCEPTANCE_TEST_PROTOCOL/REVIEW_PACKET_CONTRACT and CAD_DOCUMENT_SKILL_ROUTING.
Relevant CAD/aether-scaffold/graph context retained without a reset; no external
reviewer/subagent. Source RCA Roof Host Identity Transport RCA Before New Tests
was written before execution. CodeGraph exact _map_dxf_composition query plus
source inspection traced ORM -> immutable snapshot -> export plane dictionary.
Graphs and an FK are not roof-bearing evidence.

## Acceptance Contract

1. MUST: preserve the existing RoofPlane.floor_id from frozen source through
   actual snapshot hydration and actual export mapping. Unknown remains explicit
   null; assigned value remains the same actual existing floor ID.
2. MUST: use actual recorded source with explicit input variations and fresh real
   Brief/design/PostgreSQL source; no mocked ORM query/generator/calculator.
3. MUST: real roof contributor output retains source faces/edges/area/dimension
   values and does not mutate source inputs during host transport inspection.
4. MUST: reader rejects missing/duplicated planes and distinguishes a present
   wrong floor value from correct identity; no dict-collapse false green.
5. MUST: preserve full RED logs/exits/source freeze and full fresh source hashes,
   independently reopen actual DXFs and verify exact-owned project cleanup.
6. NON_GOAL: an ownership/level FK does not establish per-storey host coverage,
   bearing/support assembly, structural load path, roof/wall/slab XYZ consistency
   or actual engineer/native/Cloud acceptance. Do not guess those from the FK.

## Verified RCA

RoofPlane ORM already has nullable floor_id. architecture_snapshot serializes
and hydrates that field. exports._map_dxf_composition roof dictionaries omit it;
the dict-based roof plane can represent the field without a new DB migration.

| Source state | Hydrated snapshot | Exported drawing plane | Result |
|---|---|---|---|
|Unassigned floor_id=null|null|field absent|Unresolved source state is omitted|
|Actual existing project floor ID|same exact ID|field absent|Assigned identity lost|

The normal Brief path currently creates an unassigned roof. The assigned case
is a controlled INPUT variation, not a claim that the original report had an
assigned host or that the agent repaired its design. Real API test setup changes
only the FK on its owned editable roof row before running the real design; the
selected floor already exists in that same project/spec. The actual design then
freezes the value, which is present in the full source but lost at the mapper.
This is not a pure-UI input workflow or human-engineer sign-off.

Unit variants clone the hash-verified real recorded input and change only that
same existing association. Original fixture bytes and geometry are untouched.
They are explicitly not relabeled as the historical immutable run. Actual fresh
API inputs provide independent persisted-design evidence for both states.

The FK defect is a source transport issue. It does NOT prove the roof is unsafe
or justify lowering eave6000to wall-top5800. Existing bearing/host-region gaps
still need geometric/assembly evidence; adding columns or a plausible hatch
cannot substitute for it. Unknown material covering profiles observed during
the preceding facade check also remain a separate rendering/source gap.

## Changed Files

| File | Scope / reason |
|---|---|
|src/backend/tests/helpers/report_roof_host.py|Independent source/hydration/export identity and exact plane inventory reader|
|src/backend/tests/services/test_phase28i_report_roof_host.py|7cases:2identity RED,2snapshot/geometry controls,3altered-output reader controls|
|src/backend/tests/integration/test_phase28h_design_run_roundtrip.py|2real API/design/DB-input cases with full source/snapshot/host/roof readback|
|scratch/run_phase28i_sanitary_baseline.py|Explicit roof_host family; all prior targets/default retained|
|scratch/audit_phase28i_roof_host_baseline.py|Independent variants/full source/DXF/JUnit/exits/cleanup receipt|
|RCA/coverage/Goal/phase/Obsidian|Report-specific metadata defect and still-open physical criteria|

No production source/schema/generator/calculator/WCS/roof geometry was edited.
Earlier dirty production work predates this continuation. Altered output copies
test readers only and are not published as repaired CAD or product output.

## Evidence Matrix

| Requirement | Actual evidence | Status | Remaining gap |
|---|---|---|---|
|1|Both source states hydrate; both exported dictionaries omit floor_id|ASSERTION_RED|No product mapper repair|
|2|Actual recorded hydration and2fresh Brief/design/DB-input source variations|EVIDENCE_BOUND|Not pure UI input or original historical hosted roof|
|3|Actual saved/reopened roof faces/edges/area/dimension parity; unchanged sources|BOUNDED_CONTROL|Existing numerical text collision, host/bearing/scale/native remain|
|4|Wrong actual floor ID, missing and duplicate roof copies detected|BOUNDED_CONTROL|Not all malformed/cross-project structural model cases|
|5|1005source hashes;6actual DXFs;4owned projects absent; full source hashes|EVIDENCE_BOUND|Not full regression or actual CI/Cloud|

## Verification Log

Cwd D:/Linux_Work/SCAFFOLD_canvas_detail. Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8. Real API uses owned
isolated PostgreSQL55439, with exact-owned FK input changes only. No core mocks,
skips/xfail, swallowed exceptions or project-specific production special cases.

1. Initial command:
   scratch/run_phase28i_sanitary_baseline.py --output scratch/report-roof-host-baseline-20261018 --family roof_host.
   Unit2FAIL2PASS3.66s/API2FAIL11.98s,0errors/skips, exits1/1.
   Before/after1005-source freeze matched; manifest SHA256
   17fe65f4d2ae429ce377330c4bec051721b4cd9e688dc954fa4ef24ab01cba7f.
2. Strengthened reader inventory checks so repeated IDs cannot collapse in a
   dict; added wrong-host/missing/duplicate actual-output controls. No production,
   geometry or identity-acceptance threshold change. First evidence retained.
3. Definitive command:
   scratch/run_phase28i_sanitary_baseline.py --output scratch/report-roof-host-proof-20261018 --family roof_host.
   Unit7cases2FAIL5PASS4.27s/API2cases2FAIL12.40s,0errors/skips, exits1/1.
4. Before/after1005source files unchanged; manifest SHA256
   607b43043412e46390adc9d88ee42cb91e796a15ab726355a0d2443df5968cb6.
5. Independent auditor --base scratch/report-roof-host-proof-20261018:
   exit0;6actual DXFs reopened, unit variants differ ONLY in declared real-floor
   association, full fresh source hashes/IDs/snapshots bound; all4exact-owned
   projects across both runs independently absent. Audit0 binds genuine RED,
   not a safe roof or completed drawing.
6. Ruff helper/unit/API/runner/auditor exit0. Not all repo tests.
7. Vault append guard initially failed: a repeated tail sentence inserted the
   new checkpoint before the preceding orientation section. Removed ONLY that
   new section; exact previous105392bytes/SHA256
   8d514b3b217cd97bdc4578aacdb91834437ecd3e896e8abed72d846eed9ea07d
   restored. Reappended using unique full EOF context; current108886bytes retains
   that exact105392-byte prefix. This was an editing-placement error, not an
   engineering RED; original user comments/images remain unchanged.

## Visual And Runtime Evidence

Definitive scratch/report-roof-host-proof-20261018 retains full unit.log/api.log,
JUnit, commands/exits/source-manifest, unit source-variant.json, full actual API
source-input.json, architecture/identity/geometry readbacks, actual-roof.dxf and
receipt.json. These are partial actual roof components and source evidence, not
a downloaded complete CAD package, newly native-published house or fake corrected
image. No canonical Latest CAD replacement or cosmetic evidence edit. Actions
uploads0; no push/deploy, Cloud mutation or external reviewer.

## Known Risks And Unverified Items

Per-storey irregular/stepped host regions, unsupported spans/bearing assemblies,
wall/slab/roof section intersections and authority remain OPEN. R16-A401-1 and
R16-A501-1 are NOT closed by FK transport evidence. Floor footprint synthesis,
roof covering/profile/source material issues, existing roof dimension ink,
actual paper/native scale, business/prices/BOQ, all36baseline, current complete
regression and exact-SHA CI/Cloud remain OPEN. Human actual CAD editing stays
DEFERRED, not PASS. No production repair before full baseline gate or explicit
user sequencing change; no Goal/LOD350 or safety-completion claim.
