# Phase28I Full-Suite Readiness RCA - 2026-10-21

## Task Identity

Artesia self-verification in D:/Linux_Work/SCAFFOLD_canvas_detail, branch
codex/phase28-engineer-ready-cad, HEAD299a94b6693ba2fc1a2620d8b5be5b0708818763.
Goal ACTIVE, NOT COMPLETE. The extensive pre-existing dirty worktree is retained.
This packet extends, not replaces, PHASE28I_RCP_NATIVE_CI_REVIEW_20261021.md.
No reviewers/subagents, no push/deploy/runner mutation or Actions upload here.

## Authority References

Read AGENTS.md, the Goal pasted-text plan, Phase28I PLAN and report root-cause
plan, SECOND_BRAIN_AGENT_OS, CAD_DOCUMENT_SKILL_ROUTING, AGENT_GRAPH_TOOLING,
LIVE_ACCEPTANCE_TEST_PROTOCOL and REVIEW_PACKET_CONTRACT. Skills: CAD quality,
graphify, aether-scaffold and local CI feedback ladder. The skill's historical
self-hosted topology is not assumed current: actual ci-required.yml uses
ubuntu-24.04 defaults and separate unit/integration/frontend jobs.

Canonical CodeGraph is fresh1290files/26995nodes/68306edges; docs graph385nodes/
4899edges. Agent BM25 freshness true,449files/10517chunks. Context query routed
AGENTS ctx_6bf20b94a2_0000 and prior review ctx_53779aba37_0008. Direct sources
below, not graph topology, establish the RCA. Product RAG/DB is not reindexed.

## Acceptance Contract

|ID|Level|Requirement|Current status|
|---|---|---|---|
|FS1|MUST|Keep measured approved HKCU font repair and native/source proofs separate from full-suite/Cloud acceptance|PASS for separation only|
|FS2|MUST|Run actual CI-scope local unit/integration/frontend commands; retain real nonzero exits and full tracebacks|FAIL: full baselines executed,7unit/33API failures retained|
|FS3|MUST|Do not weaken explicit site arithmetic/readiness/clarification to repair obsolete success fixtures|PASS: no production delta|
|FS4|MUST|Both consistent positive and original inconsistent negative cases retain exact values, dimensions, acknowledgement and correction assertions|PASS: targeted106tests, not full-suite acceptance|
|FS5|MUST|Source/dependency freeze before and after each cohort; no edits to frozen code while it runs|PASS for named1094paths in repair cohort; older inventory limitation retained|
|FS6|MUST|Real exact-SHA CI/CD/native/Cloud/live remains required; no claim from local unit/component tests|NEEDS_EVIDENCE|
|FS7|NON_GOAL|Redesign business documents, approve independent engineering values, or label deferred human CAD editing PASS|Deferred, unchanged|

## Environment And First Execution

CI command inspected directly: pytest tests/unit/ with coverage, integration/
separately, npm test with coverage. Initial venv command exited4 because
pytest-cov was absent; this is an environment error, NOT product RED.
Retained scratch/report-native-rcp-backend-unit-full-20261021.log.
Installed only in the existing checks environment: pytest-cov6.0.0,
coverage7.6.12, and local pytest8.4.2 (requirements demand>=8.3,<9; inherited
pytest9.1.1 was outside that constraint). No base pytest uninstall.
Runtime remains Windows/Python3.11.9, not CI's Linux/Python3.12: no parity claim.

Original1077file manifest SHA256
fe2d1e29c0e9fd4659441e13e4161a19ce953bdf8d817bd7826969fa953e7f94.
Ready-environment1077file manifest SHA256
063e9dfeeb9a0b8a1dc222c6899e54c42513dd3298f62af458cd633e31f94e25.
Paths: scratch/report-native-rcp-full-suite[-ready]-manifest-20261021.json.
No production/test bytes changed between these two snapshots.

Real test PostgreSQL identity read back before integration: database
scaffold_report_red_20261016,127.0.0.1:55439,data directory
D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/phase28i-postgres-isolated-20261009.
No Neon/Supabase/production DB, reset, truncate or migration downgrade.

## RCA Before Repair: Legacy Brief Success Fixtures

Actual independent replay: scratch/report-native-rcp-nlp-regression-red-20261021
(.log/.xml), exit1,6FAIL19PASS1.73s, no errors/skips. Full tracebacks retained.
No product change preceded it.

|Failing owner|Exact cause|Correct repair boundary|
|---|---|---|
|test_bug_fixes_phase25.py / TestBug1FollowUpSource.test_followups_do_not_reask_answered_fields|50sqwah+12x16m means200sqm vs192sqm; correct consistency question mentions width, so a substring ban mistakes valid clarification for reasking a missing width|Assert unresolved field identities and exact values; cover48positive and unchanged50negative|
|Same file / TestBug3EngineerAck.test_bare_yes_resolves_active_engineer_followup_without_lot_downgrade|Original prompt has TWO unresolved topics, not only engineer confirmation; a bare yes is correctly ambiguous|Use consistent success fixture and preserve original conflicting prompt as an explicit no-silent-resolution control|
|Same file / TestBug3EngineerAck.test_bare_no_resolves_active_engineer_followup_as_declined_without_lot_downgrade|COMPLETE_OWNER_BRIEF itself has the same conflicting dimensions/area|Correct only the positive test's area or dimensions, never runtime inputs|
|Same file / TestUnresolvedClassGuard.test_complete_mapping_has_no_unresolved|Mapping is populated but inconsistent; expected[] contradicts SV1|Parameterize exact valid/invalid arithmetic and unresolved result|
|Same file / TestUnresolvedClassGuard.test_full_brief_text_converges_to_empty_unresolved|North+engineer replies do not reconcile contradictory area|Keep original rejection coverage and a genuinely consistent convergence case|
|test_nlp_e2e.py / TestNLPPipelineE2E.test_correction_flow|Directly constructed50sqwah+12x16m state correctly fails readiness before the correction test even starts|Use a consistent baseline for the area-correction test; also assert changing area alone leaves old dimensions unchanged and readiness false|

Production ownership (not to be weakened):
src/shared/utils/site_dimensions.py::rectangular_area_conflict;
src/ai/rag/brief_contract.py::_site_area_conflict/_unresolved_fields;
src/ai/nlp/conversation_state.py::ConversationState._check_ready and advance_turn;
src/ai/contracts/brief_state_contract.py engineer acknowledgement guards.
Existing exact controls in test_phase28i_site_validation_workflow.py explicitly
reject50+12x16, preserve all three values, and accept confirmed48correction.
PHASE28I_SITE_CONSTRAINT_VALIDATION_20261019.md already specifies correcting
unrelated obsolete fixtures while retaining dedicated conflict rejection.
This is test-oracle maintenance backed by real RED, NOT permission to weaken
arithmetic, suppress tests, delete the user's original brief or alter production.

## Other Observed Results And Open Diagnostics

Frontend actual166tests/18files PASS66.68s, no test skips. Coverage51.18percent
statements/74.3branches/68.77functions: passing tests is NOT full UI coverage.
TypeScript, ESLint and production build exit0. Build preserves existing output
by writing a fresh scratch directory; its outside-root warning is retained.
Backend Ruff app/ exit0. No code changes required for these checks.

Full unit baseline also observed a raster failure in
test_phase27g_mep_contract.py::test_generated_mep_drawings_pass_objective_raster_oracles[False].
Its traceback/root cause is not yet known; do not classify or fix from its name.
Actual full936unit and121integration baselines are still running at this entry.
Results below must supersede this timestamped in-progress statement honestly.

### Direct Reference And Native Sample Recheck

Re-read the authoritative E-602 and A-401 vault notes, including their original
Comments/embedded reference links (not the historical automated PASS headings).
Viewed the actual Regular Font One-Floor E-602 and Two-Floor A-401 PNGs.
E-602 has readable actual16circuit1P rows/continued pages, but bus rating,
wire type and other source gaps remain NEEDS INPUT, not approved values.
A-401 from this explicitly incomplete C5 source still has sparse rectangular
facades and the visible warnings Roof covering profile missing and
Slab/storey source incomplete. That sample does NOT establish roof/material/
opening detail80percent of Ref, despite passing its scoped font/scale checks.
These are existing unclosed source/detail gates, not a new font regression.
Do not replace these images with richer-source outputs while retaining old
lineage, or claim all82pages meet the per-sheet human/reference contract.

### Additional Source Investigation While Frozen Baselines Run

Integration also exposes original report source constraints, stair lighting,
sanitary and orientation failures. Keep their actual baseline traceback before
repair; not every FAIL is a stale fixture. For pump membership, direct source
inspection identifies mep_geometry_enrichment.py::enrich_mep_calculations_with_geometry
lines62-69: when no proven room target exists, it uses the floor envelope for
length estimation AND overwrites circuit.room_ids with every floor room.
orchestrator.py::_calc_electrical preserves empty source_room_ids for a calculated
global pump, so enrichment can fabricate physical membership downstream.
The eventual repair must separate an estimate's geometry scope from device/
load membership, keep an honest placement gap or source-backed placement,
retain the actual pump inventory, and test calculator->persisted model->CAD.
Do not simply erase a pump, invent an explicit room, or weaken the report test.
No production or test edit has been made during these frozen baselines.

### Completed Full Unit Baseline

Observed terminal exit1:929PASS/7FAIL,936tests,0errors/0skips,1057.33s.
Raw log/XML: scratch/report-native-rcp-backend-unit-ready-20261021.*;
coverage XML: scratch/report-native-rcp-backend-unit-coverage-20261021.xml.
Coverage55percent is NOT a completeness/pass claim. Two existing warnings
concern synchronous event-bus test methods under a global asyncio marker;
neither is swallowed or edited to hide the7failures.

Six failures exactly reproduce the independent6FAIL19PASS Brief replay above.
Seventh traceback: test_phase27g_mep_contract.py:2188 expects the exact set of
intentional LOAD-SCHEDULE rejection diagnostics for missing panel source.
Actual extra failure is load_schedule_phase_columns_match_service; expected
load_schedule_main_panel_rows_equal_metadata_ids no longer fails.
Do NOT blindly replace that expected set. Inspect the source-incomplete3P
register contract and real workbook's phase/row values before deciding whether
the reader or test expectation is wrong. Source-complete[True] still PASS.

This Windows/3.11coverage run took17m37s versus the CI unit job's10minute limit.
That is a local runtime risk, not proof of Linux/3.12performance or permission
to increase budgets. Preserve per-test JUnit durations for later measured CI
capacity/sharding work without omitting a single test or lowering assertions.
Current integration is still running on unchanged source/dependency bytes.

### Freeze Inventory Coverage Gap (Before Harness Repair)

Direct import inspection finds two executed critical readers outside the1077
manifest: scratch/post_test_oracles/__init__.py (imported by the MEP unit test)
and scratch/test_live_file_open_artifacts.py. The source/dependency verification
is valid ONLY for its listed paths, not a claim that every executed local reader
was frozen. No edits to these readers occurred here, but a late hash cannot
retroactively prove pre-run capture. Late readback hashes, explicitly NOT a
pre-run receipt: post oracle e6c28bab51f0bcbcf80283b84306e5536c94f21f85b2439d3213e5d0f3807197;
live file-open fca49ff3e48b4d6e2e1b2788b2bc881b4d728502bfcf0f15a608b7b7e883d95a.
The freeze also omits src/deploy despite CI testing its evidence transport.

Owner: scratch/freeze_phase28i_test_sources.py::PATHS/snapshot. After the active
baseline terminates, add a genuine RED test requiring these actual source owners
and deploy transport/tests in snapshot.files, then extend the existing inventory.
Do not snapshot all scratch/** blindly: VCS-visible Python/PowerShell inventory
has5549paths including retained historical/tool sources; prefer the known runtime
owner roots. Old manifests/logs remain unchanged and keep their limited scope.
No production drawing/numeric change is needed for this evidence-harness repair.

## Completed Integration Baseline And Original Goal Subtasks

Terminal exit1:88PASS/33FAIL,121tests,0errors/0skips,1395.39s.
Raw full tracebacks: scratch/report-native-rcp-backend-integration-full-20261021.log
and .xml. JUnit SHA256
aec2147b1a89d9e39a6df85e3a0194ead243773792339d428b4b087e0aa07b4a.
The named1077source/dependency manifest verified unchanged after BOTH baselines;
the reader-coverage limitation above is not retroactively waived.
All3unwrapped actual complete-power-export cases PASS with full downloaded
power/RCP predicates. This does NOT supersede the33failed report checks.
Read-only exact-ID cleanup:84captured owned project IDs,0remaining, exit0;
scratch/report-native-rcp-integration-captured-cleanup-20261021.json.
This covers the captured84IDs, not all uncaptured auth/smoke resources.

The33failures below extend the original report tasks; no relaxation of scope.
Counts are cases, not33independent root causes. Only causes directly inspected
are confirmed; other rows require own RCA before production repair.

|ID|Cases|Observed actual failure / current classification|Acceptance before closure|
|---|---:|---|---|
|FS-A|2|Old general A-to-G/price fixtures use50sqwah+12x16m; actual API correctly preserves consistency clarification. Same obsolete input as unit cases, not yet changed in integration|Use transparent consistent positive fixture and retain original conflicting no-spec API control; then complete actual roundtrip/price-derived-value assertions|
|FS-B|2|Wet-core one-floor and7m-front-setback cases receive site.layout422. Candidate profile packing/fixture feasibility not yet classified|Independently prove envelope/program fit or honest specific clarification with unchanged source; preserve infeasible rollback and a truly feasible positive input, never shrink secretly|
|FS-C|2|Pump acquires all floor room_ids despite empty source_room_ids; implicit AC appears in utility/parking/hallway. Confirmed enrichment overwrite and _calc_hvac skips only bathroom|Separate route estimate scope from physical membership; explicit selection/preliminary conditioning policy; real calc/persisted-device/CAD/BOQ/value lineage all agree; retain pump and explicit non-default selections|
|FS-D|3|Utility, bedroom and bathroom access requires private-room transit|Public circulation graph and actual door endpoints connect every required room without routing through unrelated private spaces; exact persisted geometry/IDs and door clearances retained|
|FS-E|4|No actual light IDs or controlled stair-light IDs inside either floor's stair reservation|Source-backed luminaire each serving floor, real switch target IDs, geometric inclusion and inventory/count/phase/branch/BOQ propagation; no proximity-only credit|
|FS-F|2|P room name/reference glyph overlap; CW and DR identical monochrome dash/weight signatures|Actual paper-scale own-label bounds disjoint, leaders/scale protection preserved; distinct printed mono pipe signatures verified on every relevant P sheet without color-only credit|
|FS-G|2|Bottom/top stair landings lack public approach|Actual landing edges/source public circulation/door geometry provide a usable approach on both floors, not only a labelled stair rectangle|
|FS-H|4|Actual access/road outward vector opposes declared FRONT in N/E/S/W|One source WCS/local-to-compass convention agrees across site/road/entry/elevations/north arrow in all4orientations; no label-only bearing flip|
|FS-I|2|Roof floor ownership absent from export schema, both null and explicit host cases|Carry exact nullable source FK snapshot->hydration->export, never invent a host or infer structural bearing approval|
|FS-J|4|SLD actual text4.8pt/printed bus-port defects in1P/3P; ready/installed solar warnings absent from page|Actual PDF/CAD SLD printed glyph sizes, non-overlap and bus connection points satisfy contract; each actual source solar limitation appears readable and inside page, not metadata-only|
|FS-K|3|Sanitary main/branch roles lost: source25/32mm main missing and model/printed main incorrectly uses20/25mm branch|Source role IDs/nominal diameters remain distinct through calc/model/export/printed main and branch for all3inputs; do not recompute by picking convenient branch diameter|
|FS-L|2|Actual elevations/sections omit roof coordination gap identities|Every applicable source roof gap appears with visible correct roof/view identity; detailed components use actual profiles; no invented support/host/material or generic text-only approval|
|FS-M|1|Depicted car width1700mm has nominal portal bottleneck900mm|Source-backed vehicle entrance at least depicted necessary width, precise actual opening/room graph and symbol geometry; clearly no selected-vehicle/swept-path or turning certification|

This is a fresh measured mapping, not proof that every row's root cause has been
repaired. Read original report/ref images and current CodeGraph/DocGraph/BM25
before each dependent implementation. Keep unchanged passing wire minimum,
site/roof containment, source aliases, RCP curves/IDs/dimensions, actual panel
download and3full exports in regression. Do not add routing budget, alter scale,
hide devices, drop numeric values or replace critical failures with warnings.
Next production work: own RCA/RED for FS-C model semantics, then source/layout/
stair dependencies; no PDF/Excel redesign or independent business approval.

## Changed Files And Narrow Repair Verification

|File|Reason / actual edit|
|---|---|
|scratch/freeze_phase28i_test_sources.py|Add post-test reader roots and src/deploy to existing source inventory|
|src/backend/tests/unit/test_phase28i_freeze_owner_inventory.py|4real path/hash assertions against actual snapshot, not a fabricated manifest|
|src/backend/tests/unit/test_bug_fixes_phase25.py|Consistent48positive, original50conflict negative, exact unresolved identities/value preservation, ambiguous yes/no cannot clear area conflict|
|src/backend/tests/unit/test_nlp_e2e.py|Consistent50sqwah10x20positive baseline; confirmed60area does not rewrite10x20and correctly becomes unresolved/not-ready|
|This RCA and authority/status links|Record measured RED/limited fixes/remaining original Goal work, not full PASS|

Genuine freeze RED before helper repair:4FAIL1.60s,exit1,0errors/skips;
scratch/report-native-rcp-freeze-owner-red-20261021.log/.xml.
Narrow repair cohort:106PASS3.27s,exit0,0errors/skips;
scratch/report-native-rcp-fixture-inventory-repair-20261021.log/.xml.
Its JUnit SHA256
854e88f2ef42b88b1bb20cb69c157967c26f83e35c8119a70e2ecd2c3aaf5d41.
Named1094source/dependency freeze before/after:
scratch/report-native-rcp-full-suite-repair-manifest-20261021.json SHA256
729e63fd02afb4849304b033856616347ffa8635fdb4b633231267b2067aba0a.
Comparison: ONLY2existing unit files+freeze helper changed,17newly inventoried
paths (includes1new test);0removed,dependencies identical,0production code
delta. Actual drawing/engineering writers, scales, quantities and values not
changed. Ruff on the4edited Python files exit0.

No new mock/skip/xfail/suppression/project special case. Original full-suite
7FAIL/33FAIL logs are retained. The106selected PASS must NOT be relabelled a
full945unit rerun or combined with old929as unique passing tests. The seventh
unit diagnostic and integration33cases remain unclosed; integration2obsolete
fixtures are identified, NOT yet repaired or proven through their downstream path.

## Honest Handoff

This readiness pass is PROGRESS, not completed Goal or release readiness.
Full repository/service/golden/semantic/frontend E2E, per-sheet Ref80, original
source/program/WCS/hash/metadata and complete document display gates remain
required. Frontend166component tests/type/lint/build are not live browser proof.
Do not push/deploy a known-failing baseline or remove it from CI to proceed.
Native runner registry remains empty as last checked; do not guess its cause.
Cloud font/runtime/exact-SHA/real UI/download/isolation proof still OPEN.
Human CAD editing DEFERRED; business correctness discussion deferred, not PASS.

## Authority And Vault Preservation

Six authority entrypoints now start with the Current Full-Suite Readiness
checkpoint and link this measured mapping: AGENTS,STATE,ROADMAP,28I-PLAN,
report root-cause plan and the Goal's pasted-text plan. Earlier native-font
checkpoint retained as Previous, not erased or relabelled full acceptance.
Post-repair unit collection is945tests; collection is NOT execution/PASS.

Vault original report preimage212474bytes SHA256
af9f1ba72929a0540d362182ed4b1bc1459c97108dce262cd5d9c6bd48eac3fe,
backed up to scratch/vault-report-pre-full-suite-readiness-20261021.md.
Unique EOF append preserves the ENTIRE prior byte prefix exactly; measured
result215762bytes SHA256
edce03c3ce3cad2112cab714e2dec5a9af5d8811952444a013886c10de598693.
One new Full-Suite Readiness And Retained Report Failures section, no original
comment/reference/image changes. Existing native galleries are not duplicated.

Post-doc1094manifest scratch/report-native-rcp-full-suite-post-docs-manifest-20261021.json
SHA25618c7991816e50942d873dfb696604ed983316d8f4919f3a496f32a250a14a436
differs from the tested narrow-repair freeze ONLY in AGENTS.md status text;
no added/removed files or dependency/executable/test drift. This later hash
is a status-doc snapshot, not an additional full-suite execution.
Canonical CodeGraph synced1291files/27005nodes/68387edges, fresh. Deterministic
docs graph386nodes/4914edges and Graphify regenerated after status documents;
agent BM25 must rebuild after this final edit. No product RAG/DB sync.

## Runner And Cloud Boundary

Read-only GitHub runner API still returns total_count0/runners[]. Local .runner
metadata retains agentId25,name SCAFFOLD-AutoCAD-2026,correct repo URL. Latest
local Runner diagnostic is19Sep and says Listening for Jobs, not an explanation
of today's missing registration. Credentials/key files were not read or printed.
No registration/configuration/service mutation or guessed deletion cause.
Approved interactive-user Arial proof does not prove a service account/session
or the Cloud image. Exact-SHA CI/cloud/native/live and complete Goal remain OPEN.

## 2026-10-22 AC Source And Two Exposed Dependencies

Continue from PHASE28I_AC_CONDITIONING_SOURCE_REVIEW_20261022.md and its RCA.
FS-C default AC dependency locally corrected with frozen policy;explicit room
selection retained. JSON numeric-key serialization exposed a separate canonical
basis-hash defect,fixed after its own RED,not attributed to historical sanitary.
Long source IDs exposed a fixed-width table and XLSX print-grid issue;invalid
viewport mutations exposed a reciprocal-scale crash. Own genuine RED precedes
all repairs. Final937selected and5actual API PASS on frozen1098named paths;
fresh native3case42/42/40page proof,not full-suite or Cloud acceptance.
Expanded unit/calculator/service1907baseline1883PASS24FAIL is retained. Four
viewport cases freshly pass;other20observations remain open and are NOT a new
20FAIL result. Original33APIbaseline is historical,not silently declared green.
Pump/stairs/private access/other source and CAD issues still require own repair.
No deploy/push;GoalACTIVE. No human editing or business-correctness PASS claim.
