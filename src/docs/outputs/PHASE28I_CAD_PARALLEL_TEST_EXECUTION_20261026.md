# Phase28I Hosted CAD Test Execution

Status:8SHARD_IMPLEMENTED_LOCAL_VERIFIED;CURRENT_SHA_HOSTED_EXECUTION_PENDING.
Full Goal,Ref80,exact scale,source/value consistency and RED-first remain.
Human authorizes GitHub Actions parallel tests;not premature production deploy.

## Verified Historical Baseline - 2026-10-26

Local9file regression:1352PASS1209.31s,exit0,0fail/error/skip. This includes
the original7file1318case cohort plus site/annotation additions;not the entire
repository test suite. Source/dependency freeze1171files unchanged before and
after both local runs;SHA256b6aa3030b94a2f8bf55769fd1bf51de273a3a5311256af4cc683da4849eb5e32.
Real local API4case matrix:3PASS1FAIL610.84s,exit1. Canonical-basic downloads
but P701 wet-room dimension ink clips;downstream checks for that case stop.
Expanded/brief-default/report-two-floor pass. No new native/Cloud acceptance.

GitHub old run36435624073 was rejected before a runner started:
"The job was not started because an Actions budget is preventing further use."
Fresh manual non-deploy canary40340473617 completed SUCCESS on2026-10-26,
HEAD299a94b6693ba2fc1a2620d8b5be5b0708818763. Runner proof,backend golden
and frontend quick checks succeeded;Docker is not part of quick scope.
This disproves a CURRENT total hosted-runner block,not an unlimited budget
or8available slots. It does NOT test the current dirty CAD worktree.
No self-hosted runner registered in repository API at inspection time.
Receipts:scratch/github-hosted-canary-40340473617-20261026.json and local
annotation-site-broad-regression / annotation-site-api-matrix log/XML.

## Execution Contract

1. Extend existing manual hosted canary,not CD. Add explicit CAD scope and
   maximum8concurrent deterministic shards,fail-fast false. All shard failures
   remain failures;no continue-on-error/skip/xfail or reduced assertions.
2. Partition collected parameterized NODE IDs,not just files. The current
   large mapper file contains most runtime. Global aggregation must prove
   disjoint assigned IDs,the exact union equals the collected inventory,
   identical source/tree hashes,and every assigned test executed successfully.
   Collection errors,missing shards,empty assignment/unreported execution,
   failure/skip/cancellation and nonzero exits must block the gate.
3. Use real PostgreSQL service per API shard. Keep ownership/readback/download/
   actual file/source/dimension/geometry assertions;never substitute fake cloud
   or calculation responses. Unit pure-geometry and API queues remain distinct.
4. Commit a coherent reviewed source snapshot before dispatching current CAD
   proof. Include required new files/fixtures/owners and document references;
   do not blanket-stage the inherited dirty tree,drop changes,commit secrets,
   or call an old remote HEAD the current source. Verify exact SHA at all jobs.
5. Native AutoCAD remains a separate Windows/licensed-runner requirement.
   Ubuntu-hosted CAD/parser PASS does not replace native AUDIT/save/reopen/plot
   or exact-SHA deployed live/isolation/cleanup evidence. Restore/register the
   authorized existing native runner before that lane;do not invent licensing.
6. Cache dependency downloads,not test verdicts. Upload compact JUnit,source
   hashes,node inventories and failure seed/coordinates with bounded retention.
   Keep large CAD/PDF/screenshots only for critical failed cases or deliberate
   bounded native evidence. Do not replicate all artifacts on every shard.

## Throughput And Honest Case Counts

Read actual JUnit timings,then balance heavy test IDs. Simple longest-first
assignment of this1352case receipt to8slots predicts test-only max244.75s
and137.08s for each remaining slot. This is an ESTIMATE,not a measured hosted
speedup;installation,collection,CPU differences and queue time remain. The
single245s house-variation test limits speedup unless independently split by
its actual scenario boundaries without losing cross-case assertions.

800000cheap deterministic geometry/property samples can be a later bounded
stress lane ONLY after a pilot measures cost and independent oracle quality.
Do not create800000full house/API/native exports or inflate a test count by
repeating assertions. Distinguish sample count,pytest cases,export scenarios
and native sheets. Preserve reproducible seeds and failing input;check actual
scale transforms,curve endpoints,containment,nonshared leaders,protected ink
and topology where that domain applies. Stress samples do not replace real
user journeys or completeness against BC01-BC32/other applicable Ref details.

## Current Next Actions

Updated2026-10-27:final frame/crop-metadata producer18targeted/729relatedPASS,
full same-source regeneration truth/wet readbackPASS and frozen native39PASS;
not new API or Cloud proof. Actual API/serial64s failures remain;later identical
source generation succeeded WITHOUT router repair. Throughput is intermittent,
not fixed. See PHASE28I_WET_DIMENSION_CROP_RCA_20261026.md and separate E201 RCA.
Manual cad scope is implemented in github-hosted-canary.yml:8CAD groups,
4real API groups,PostgreSQL per runner,fail-fast false,max-parallel8.
pytest-split0.11.0 least_duration uses actual1352-case JUnit scheduling weights;
weights never count as test verdicts. Protocol32RED ->33PASS,exit0.
Actual14CAD smoke cases executed across8groups,exact disjoint unionPASS.
Full collection1366CAD plus4API cases partitioned without missing/duplicates;
this is COLLECTION ONLY,not1370executed passes. Actual collection receipts
are rejected by execution audit with COLLECTION_IS_NOT_EXECUTION,exit1.
Actionlint1.7.12 caught invalid job.services context in job-level env;fixed
by binding the isolated port at step scope.Final actionlint/Ruff/diff pass.
1181source/dependency inputs unchanged throughout runtime/collection checks;
freeze17ada6ba08cf05cca6517b80fc61eefe8fce8a32b2c6f1e496e8128813a4cd2d.
Authority document updates follow this verification,not a new runtime result.
NEXT review/commit coherent current runtime/tests/fixtures/harness source and
dispatch that exact SHA,not historical299a94b.Dirty source is not uploaded or
blanket-staged.No current CAD hosted run,push or deploy claimed yet.
Read PHASE28I_CAD_SHARD_REVIEW_20261027.md for commands/receipt paths.
The no-tracing after-exception capture helper remains ready for actual
failures;do not rerun broad local captures indefinitely before this lane.
No speculative router optimization without actual failed geometry/work RED.
CPU isolation is useful,not proof runtime meets acceptance. Keep required
CI/CD gates intact. This lane is implemented but NOT hosted-proven or deployed.

Primary matrix reference:
https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/run-job-variations
