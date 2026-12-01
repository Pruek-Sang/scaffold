# Phase28I Validation Snapshot Review

## Task Identity

Artesia self-review,2026-10-27.Canonical canvas_detail feature branch.
Publish the actual current CAD validation source,not historical299a94b.
Previous goal turn made concrete orchestration/local evidence progress.
This snapshot is WORK IN PROGRESS for hosted tests,not merge/deploy approval.
No Claude/GLM/separate GPT/subagent.No production DB or billing changes.

## Authority References

AGENTS;28-SPEC/CONTEXT/28I-PLAN;STATE/ROADMAP;Goal attachment;
PHASE28I_CAD_SHARD_REVIEW_20261027.md;LIVE_ACCEPTANCE_TEST_PROTOCOL;
REVIEW_PACKET_CONTRACT;THIRD_PARTY_2D_REFERENCE_POLICY;
INGECAD_066_REFERENCE_POLICY;current crop metadata/routing RCAs.

## Acceptance Contract

V1 MUST explicit per-file stage manifest;preserve all excluded dirty content.
V2 MUST required runtime/tests/fixtures/native/CI dependencies included.
V3 MUST original source fixtures/vendor bytes remain exact across Git storage.
V4 MUST secret review before push;do not hide scanner findings or print keys.
V5 MUST run actual hosted CAD1366/API4 on resulting exact SHA.No old-SHA
canary relabeled latest.No skipped/missing/xfail acceptance.
V6 MUST keep all existing Ref80/scale/source/value/native/live/bathroom work
OPEN until actual evidence closes it.No production deploy from manual canary.

## Changed Files

Snapshot captures already-developed Phase28I backend/calculators/generators,
AI Brief/site contract,typed frontend/readback,tests/actual recorded fixtures,
Docker source inclusion,CI required/native/evidence hardening,reference policies,
RCA/plans and required harnesses.These are prior work,not newly fixed or newly
verified production behavior merely because a commit now includes them.
Manifest selects changed files from frozen source roots plus explicit authority/
reference/harness paths;no blanket git add.Excluded scratch captures/reports,
tool runtimes and user content remain untouched and uncommitted.

New publication changes:byte-preserving .gitattributes for fixtures and both
reference snapshots;.gitignore excludes only generated backend scratch XML;
prepare_phase28i_validation_snapshot.py verifies hashes/syntax and emits an
explicit pathspec/copy for security review.No engineering or renderer edits.

## Evidence Matrix

V1 initial candidate865files54.82MiB;paths/bytes/hashes recorded in
scratch/phase28i-publish-candidate-20261027/manifest.json.Not a final SHA.
V2 AST/source-reference check identified missing untracked native helpers
inspect_panel_excel_physical_grid.py and read_native_panel_registry.py;
both added to explicit scope before staging.Final closure audit still required.
V3 working-byte check IngeTrazo247matches pinned manifest;IngeCAD33 selected
source bytes checked by revised preparation tool.Staged blob validation follows.
V4 scanner and per-finding review below.No actual credential found in reviewed
findings;scanner output itself remains NONZERO,not clean.
V5 OPEN pending actual push/dispatch/run IDs/results.
V6 unchanged full Goal ACTIVE;no native/Cloud/live/Ref80 completion inferred.

## Verification Log

Current runtime/dependencies compared with previous1181-input execution freeze:
only AGENTS.md authority text differs;no engine/dependency change.
77control testsPASS4.33s,exit0:33receipt protocol +44GCS evidence transport tests.
scratch/phase28i-publish-control-tests-20261027.log/xml.
All three workflow actionlint checks exit0:
scratch/phase28i-publish-actionlint-20261027.log.
Selected non-vendor Python compiled without executing core/import side effects.
No full current CAD/API execution claimed by compile/control checks.

Preparation initially rejected BOM-prefixed manifest;read utf-8-sig without
altering pinned source bytes.An auxiliary summary accidentally invoked git diff
per excluded path,emitted repeated line-ending warnings and was stopped as an
owned process(exit1).Replaced with one captured git diff call.No source/index
changed by that failed summary;do not count it as verification success.

## Security Review

Gitleaks8.30.1 official checksum-verified binary,default detector,no ignore
baseline/suppression;--ignore-gitleaks-allow --redact=100 --max-archive-depth2.
Initial candidate scan124.97MB decoded/archive content,12findings,exit1.
Raw RED result:phase28i-publish-secret-scan-20261027.log;redacted JSON kept in
candidate directory.No raw credentials reproduced in documentation.

All12 inspected findings are generic-api-key false positives:
- STATE:1245,AGENTS:1319,28I-PLAN:1375:pytest failure/count prose.
- phase28i_rcp_joint_requests.json:1:api_source_sha256 and capture_sha256
  provenance,typed64hex digests,not an API credential.
- POWER_RAIL_REBALANCE:93-94,POWER_AUTO_ZONE:57-58,ROUTING_ONEFLOOR:176-177,
  SELF_LANDING_AND_DXF_ORACLE:69-70:recorded API-source/ZIP SHA256 digests.
- RCP_DENSITY:109,REPORT_SOURCE_RCA:10,STAIR_RED_AND_ISSUE_COVERAGE:178:
  pytest API-test node names/status counts,not credential material.
- IngeTrazo views/main_window.py:400:literal toolbar preference key in
  _place_new_toolbars;AST confirms key passed to st.value/st.setValue.
  Pinned upstream bytes unchanged;not auth/client/transport credentials.

This is explicit per-finding review,NOT a clean scanner result or test exception.
Final candidate must be scanned again if content changes;new findings require
review before push.Not a reason to change engineering assertions or ignore tests.

## Visual And Runtime Evidence

No new CAD drawing or native screenshot generated by publication tooling.
Prior frozen native39 remains historical/local;not exact-SHA Cloud proof.

## Known Risks

Large accumulated source snapshot:feature-branch tests may reveal portability,
Linux fonts,dependency or hidden integration defects.That is a real FAIL,not
a reason to weaken or skip assertions.Same-source API64s intermittent issue
remains unclosed.No claim the whole repository or Ref/B1-B10 is green.

## Unverified Items

Final staged byte/dependency closure,exact commit/push,hosted run results,
native exact source,full regression and eventual deployed live evidence OPEN.

## Publication Checkpoint

Preparation v2:868explicit files;IngeTrazo247and IngeCAD33source hashes verified.
Required native helpers added;v2secret scan same12reviewed false positives,
exit1 retained.No ignore file/rule changes.Snapshot also includes both pinned
reference selection scripts for reproducibility;neither runs during CI/runtime.
Staged blob verifier independently reads Git index in one batch,requires exact
selected inventory and exact fixture/upstream bytes;other source may differ
only by CRLF/LF normalization.It does not reconstruct fixtures or change truth.
Final validation snapshot is a feature-branch CI input,not full code-review or
production-release PASS.No deployment may bypass existing hard gates.

v3staged871files:777byte-exact;94owned source files differ only by Git CRLF/LF
normalization.All fixtures and280pinned upstream files remain byte-exact.
Source-reference closure audit finds0existing untracked dependencies omitted.
Full diff whitespace exit2 records original upstream whitespace and captured
fixture CRLF/trailing strings;these immutable inputs MUST NOT be reformatted.
Owned source check permits CRLF and excludes immutable fixture/vendor inputs
whose exactness is separately verified.Two owned Markdown EOF blanks corrected.
Candidate trees ignored as generated scratch copies so graph/commits do not
absorb duplicate source.The owned staging operation is refreshed with an
explicit pathspec;unstaging does not restore/delete any working-tree content.
