# Phase28I Sanitary Order Regression Review

## Task Identity
2026-10-16; Artesia self-review; existing Phase28I, canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, existing dirty branch. No new phase,
worktree, external reviewer, push, deployment or cloud upload in this checkpoint.
Previous goal turn yielded a reproducible order-only defect (progress).

## Authority References
- AGENTS.md; active 28-SPEC.md/28-CONTEXT.md/28I-PLAN.md; ROADMAP/STATE.
- Goal attachment, Approved Scope Amendment dated2026-10-16: bounded CAD fixes
  before product documents; human editing DEFERRED, never PASS.
- SECOND_BRAIN_AGENT_OS.md; CONTEXT_ROUTER.md; document-generator specification;
  LIVE_ACCEPTANCE_TEST_PROTOCOL.md; REVIEW_PACKET_CONTRACT.md; CAD quality gate.

## Acceptance Contract
- R1 MUST: identical route facts in different persistence row orders yield
  identical annotations and semantic hash, without dropping hash fields.
- R2 MUST: changed engineering facts still change the model hash.
- R3 MUST: retain and explain the historical mismatch, not replace it with a
  new passing artifact or infer its sole cause from an unrelated reproduction.
- R4 MUST: actual API exports record consumed inputs/models; preserve lineage,
  metadata/download parity, complete inventory and source immutability.
- R5 MUST: outstanding E-101/density variants, full relevant regression and
  exact-SHA live evidence remain required before bounded CAD exit.
- R6 NON_GOAL: extra CAD cosmetics, new features, LOD350 or human-edit acceptance.

## Changed Files
- sanitary_route_model.py: choose the existing12-route overview annotation
  subset by assigned model references and geometry before truncation, instead
  of DB-return order. Nullable riser floors sort explicitly. No source geometry,
  routes, fixture inventory, engineering values or semantic hash fields removed.
- test_phase27_sanitary_route_model.py:5 materialized-order variants compare
  unchanged route facts, actual annotations and model hashes. Diameter mutation
  remains a negative control; construction must not mutate its source.
- test_phase28h_design_run_roundtrip.py: read-only observers around actual DXF
  and PIPE generator calls retain consumed input/full sanitary model, assert
  input immutability and same consumed-model hash versus PIPE metadata. No
  fake generator result, calculator or DB response.
- scratch/probe_sanitary_hash_order.py: immutable retained-download diagnostic;
  historical first12 selector reproduced only for comparison, not runtime.

## Evidence Matrix
|Requirement|Level|Evidence|Verification|Status|Gap|
|---|---|---|---|---|---|
|R1/R2|MUST|sanitary-order-red-20261016.xml; sanitary-order-final-20261016.xml|Before:4FAIL/1PASS on order cases; after:52PASS3.94s full sanitary module|PASS local scope|No broad/live claim|
|R1/R2|MUST|sanitary-order-artifact-parity-20261016.xml|Actual generated MEP artifacts agree; other-Brief trace rejected;2PASS25.15s|PASS local scope|Not deployed UI|
|R3|MUST|sanitary-retained-order-diagnostic-20261016.json|Old input/metadata fingerprints retained;9fixtures/29routes equal; old selector order-dependent, new4variants same hash|NEEDS_EVIDENCE|Original per-export room/node/annotation payloads absent; exact historical cause not yet proven|
|R4|MUST|sanitary-consumed-api-20261016.xml and matching scratch output directory|Real ASGI/PostgreSQL run:1PASS121.50s; consumed DXF/PIPE model hashes equal PIPE metadata; actual ORM/download parity PASS; independently queried owned project count0 after teardown|PASS local API scope|Not deployed UI or other density variants|
|R5 partial|MUST|sanitary-order-core-regression-20261016.xml|Current annotation/truth modules910PASS76.92s, no skips|PASS tested modules|Not entire backend or full variation/native/live gate|
|R5|MUST|Existing failing complete-source variations retained|No density renderer change in this checkpoint|OPEN|Three variants, complete regression/native/live remain|

## Verification Log
- Fresh sanitary module:52PASS3.94s, no skips.
- Current annotation/truth modules:910PASS76.92s, no skips.
- Fresh actual MEP parity/other-Brief rejection:2PASS25.15s.
- Actual complete-source2floor3P API case:1PASS121.50s,6deselected; no skips.
  Consumed DXF/PIPE model hash and PIPE metadata all equal
  `ca2342b91b8407e575b40b8b0e6be5baed5ee80f1c2f17a21c977c18cc585c49`.
  Package SHA256:
  `95a7974de3f9a3cd19f048c1f6b1cf9e60c873928f8e28f8e870a3585691bb1a`.
  Retained local output directory10122895bytes (not cloud upload/egress).
  Independent psql query for the exact project.json UUID returned0 remaining
  rows in bim.projects after fixture cleanup. No unrelated projects deleted.
- Ruff passed producer, sanitary tests and diagnostic; integration module Ruff
  and compileall passed.
- Earlier broad two-module attempt was intentionally stopped after proving the
  initial sort mishandled nullable riser floors. The floor fix was made while
  that process had the earlier module loaded; that mixed-version attempt is
  INVALID/INTERRUPTED, not a green run. No complete broad-suite verdict claimed.
- Historical075eae... and408b5e... mismatch receipts remain unchanged.

## Visual And Runtime Evidence
This checkpoint changes selection determinism, not CAD source geometry or
scale. Prior native40 evidence belongs to its previous exact bytes, not a new
native acceptance for this producer. No new Ref80/native/live verdict inferred.

## Known Risks
Selection of overview annotations can change after deterministic sorting;
newly generated artifacts need exact-byte visual/native checks. Full route
inventory remains intact. Old export metadata lacks room/node/annotation
payloads, so matching fixture/route trace values alone cannot close its hash RCA.

## Unverified Items
Historical exact hash RCA, three generation blockers, broad regression,
current exact-SHA native/live/account isolation/cleanup/cost gates and product
PDF/XLSX/BOQ price/provenance correctness. Full Phase28I NEEDS_EVIDENCE.
