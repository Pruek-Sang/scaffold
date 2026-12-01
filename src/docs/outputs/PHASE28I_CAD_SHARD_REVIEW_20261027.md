# Phase28I CAD Shard Execution Review

## Task Identity

2026-10-27;Artesia self-review;canonical canvas_detail worktree.
Scope:test orchestration only.No production geometry,scale,calculation or
routing budget change.No external reviewer.No production deploy authorization
inferred from this canary.Nonempty inherited dirty worktree remains untouched.

## Authority References

AGENTS.md;28-SPEC/CONTEXT/28I-PLAN;ROADMAP/STATE;SECOND_BRAIN_AGENT_OS;
CAD_DOCUMENT_SKILL_ROUTING;AGENT_GRAPH_TOOLING;LIVE_ACCEPTANCE_TEST_PROTOCOL;
REVIEW_PACKET_CONTRACT;PHASE28I_CAD_PARALLEL_TEST_EXECUTION_20261026.md;
PHASE28I_E201_ROUTING_THROUGHPUT_RCA_20261027.md.

## Acceptance Contract

R1 MUST up to8 hosted CAD shards,fail-fast false,real PostgreSQL per API shard.
R2 MUST exact collected node inventory equals disjoint assigned union;every
assigned setup/call/teardown passed.No skip/xfail/missing/cancelled acceptance.
R3 MUST same revision/run/attempt/source/dependencies;no source drift or dirty
CI checkout;local smoke cannot masquerade as hosted proof.
R4 MUST bounded compact evidence,2day retention;no full success CAD uploads.
R5 MUST actual same-SHA hosted execution before hosted PASS.Native/Cloud/live
remain separate gates;800000 repetitions are not800000 engineering scenarios.

## RCA Before Implementation

Existing github-hosted-canary.yml has quick/full scopes only.No CAD node-level
partition,inventory observer or cross-shard aggregator exists.The old canary
proves runner availability on299a94b,not current dirty CAD source.No production
root cause is attributed to this missing orchestration facility.

Owner:scratch/ci/cad_shards.py collection observer,runner and audit_reports;
workflow:github-hosted-canary.yml new isolated cad-shards job and final audit.
Use pytest-split0.11.0 least_duration rather than custom partition algorithms.
Source/library provenance:https://github.com/jerry-git/pytest-split and
https://pypi.org/project/pytest-split/ .MIT;dev-only,not runtime dependency.

## Changed Files

scratch/ci/:orchestration and protocol tests;workflow:manual CAD lane;
freeze helper:include CI source;execution plan:verified status only.
Root .gitignore:add scratch/tooling/ exclusion without altering existing rules;
graph operating contract:document actual generated-dependency pollution.

## Evidence Matrix

R1 implemented:8CAD groups,4API scenarios,separate ephemeral PG per runner;
fail-fast false,max-parallel8.No mocked core/API or extra routing budget.
R2-R3 protocol33PASS and14actual CAD smoke executions across8groups;exact
disjoint union/no missing setup/call/teardown/source drift. Full1366CAD and4API
collection partitions verified,NOT executed full-suite PASS.CI dirty-source/
same-SHA/run identity gates implemented;actual hosted proof still OPEN.
R4 implemented:compact receipts/JUnit2days;only critical API failure inputs
and package retained;no whole success CAD folders copied.
R5 OPEN:no current SHA hosted run,commit/push or production deploy.
Receipt mutation tests are protocol unit messages,not mocked engineering/API
execution or Cloud evidence.

## Verification Log

Before runner implementation:32FAIL1.23s,exit1,0error/skip.
scratch/cad-shards-protocol-red-20261027.log/xml.
Initial fixture placement produced32setup errors;corrected to execute the
missing-runner assertion in test bodies before retaining this actual RED.

Final protocol33PASS1.79s,exit0;cad-shards-protocol-final-20261027.log/xml.
Actual smoke8groups/14casesPASS;cad-shard-verified-20261027/*.json/xml and
cad-shard-verified-audit-20261027.json.Mode LOCAL_ONLY,not parallel hosted proof.
Full collection1366CAD/4API:cad-shard-collection-20261027/;selection audit
cad-shard-selection-audit-20261027.json.CAD groups1/192/194/196/196/196/196/195
reflect measured work,not equal case counts.Group1contains one244.749s case.
1352existing IDs matched actual JUnit timing weights;14new tests have no
historical weights.Library default mean is scheduling only,not fake timings.
API group IDs are selected by library,not assumed to match parameter order.
Negative actual collection control rejected with
SHARD_suite=cad group=1 COLLECTION_IS_NOT_EXECUTION,exit1;
cad-shard-collect-not-pass-20261027.log.
Actionlint1.7.12 official checksum-verified Windows binary:job-level job.services
env context RED;move port binding to step env;final exit0.
cad-shards-actionlint-20261027.log;Ruff/diff exit0.
Freeze1181inputs unchanged through execution and collection:
cad-shards-runtime-freeze-20261027.json;
SHA17ada6ba08cf05cca6517b80fc61eefe8fce8a32b2c6f1e496e8128813a4cd2d.
Authority documentation updated after verification.No production source change.

Commands from canonical root:
`python -m pytest scratch/ci/test_cad_shards.py -q --tb=short`
`python scratch/ci/cad_shards.py run --suite smoke --group N --local --output scratch/<new>/smoke-N.json`
`python scratch/ci/cad_shards.py audit --directory scratch/<new> --output scratch/<new-audit>.json --local-smoke`
`python scratch/ci/cad_shards.py run --suite cad --group N --local --collect-only --output scratch/<collection>/cad-N.json`
`actionlint .github/workflows/github-hosted-canary.yml`

## Context Receipt

CodeGraph context:test_phase28i_report_actual_complete_power_export confirmed
real Brief/spec/run/ExportService/source/download path;no engine change here.
Docs graph431nodes/5472edges read:parallel execution contract,routing RCA and
live acceptance protocol.BM25 ctx_025f7f1a8c_0001/ctx_12ac4fc9c9_0000 route to
the authoritative execution plan and28I-PLAN.Refreshed after final doc updates.

Graph verification found another real tooling defect:incremental sync said
up-to-date but audit_reports was absent.Full rebuild indexed4418generated
tool/cache files because scratch/tooling was not ignored.Stopped only owned
index process(exit1,not a successful rebuild),added precise tooling exclusion
and restarted full index;scratch/ci remains included.No source/tool files
deleted.No production graph/DB/embeddings touched.Final symbol/index checks
must follow before claiming graph freshness.

## Visual And Runtime Evidence

No new native render or deployed Cloud result is claimed by this CI change.

## Known Risks

8 shards trade extra setup/collection cost for turnaround;single heavy pytest
case remains indivisible.API budget failures must remain failures,not retries
until green.Dependency timing cache is not verdict cache.

## Unverified Items

Current coherent source commit/push,hosted run,API/native/live closure remain
OPEN.Do not dispatch historical HEAD and relabel it latest.
