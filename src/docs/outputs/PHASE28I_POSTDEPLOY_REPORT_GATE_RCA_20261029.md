# Post-Deploy Report Browser Coverage RCA

Status: RED_CONFIRMED / NOT_FIXED. Goal ACTIVE; no deploy.

## Context And Actual RED

Current worktree D:/Linux_Work/SCAFFOLD_canvas_detail; HEAD611abe5 with inherited
dirty edits. Read AGENTS, Phase28 SPEC/CONTEXT/28I-PLAN, current Goal attachment,
STATE/ROADMAP, SECOND_BRAIN_AGENT_OS, live acceptance/review packet contracts,
CAD_DOCUMENT_SKILL_ROUTING, CONTEXT_ROUTER, actual frontend configs/specs and
the current workflow. CodeGraph build_site_footprint resolves current src;
local RAG query returned ctx_59cef4d219_0004, ctx_56ce47dee8_0004 and
ctx_f7e9602ccc_0054. The corresponding original browser/PDF/source RCA reports
were reread. Graph and retrieval results are context, not execution proof.

Actual current guard execution on the explicit isolated PostgreSQL DSN:
2FAIL/6PASS,0errors/skips,1.96s, exit1. Retained log/JUnit:
scratch/phase28i-current-postdeploy-wiring-db-red-20261029.log/xml.
The first attempt omitted DATABASE_URL and produced8setup connection errors;
scratch/phase28i-current-postdeploy-wiring-red-20261029.log/xml is retained.
That attempt is infrastructure error, not engineering assertion RED.

## Root And Dependency Mapping

- .github/workflows/ci-cd.yml, jobs.post-deploy-live-e2e: invokes only
  e2e/live-integration.spec.ts, not the separate report-source or all-PDF
  configs. Their existence in package.json is not workflow execution.
- src/backend/tests/golden/test_phase28i_report_browser_gate_contract.py:
  actual R16-X-1-CI-WIRING and R17-REG-1-CI-WIRING assertions both fail.
- src/frontend/playwright.report-source.config.ts and
  playwright.pdf-incident.config.ts already select the real browser tests;
  both require actual frontend/gateway URLs, one worker, zero retries.
- src/frontend/e2e/report-source.e2e.ts and pdf-incident.e2e.ts create fresh
  accounts and actual projects; they archive their own projects but deliberately
  do not claim account or SQL hard-purge. The local runner owns independent
  exact-ID purge. It must not be invoked against Cloud merely by changing DSN.
- Existing test readbacks label their scope LOCAL/NOT_CLOUD, and default output
  directories/JUnit overlap between these two configs. Cloud adoption needs
  distinct output paths and truthful execution identity, not overwritten logs.

This is an orchestration/acceptance coverage defect, not evidence of a new
PDF engine cause, missing electrical values, or a proven Cloud runtime repair.
No production wire/source/scale algorithm should change for this defect.

## Required Repair And Acceptance

1. Preserve current assertion RED. Strengthen executable-command recognition
   for report-source as needed; echo/comment/config mentions are not execution.
2. Establish a real exact-owned Cloud test lifecycle using existing authorized
   identity/cleanup contracts. Do not silently leave registered accounts or
   treat project archive as account deletion. No production-wide cleanup.
3. Bind both unsuppressed browser commands to deploy frontend/gateway outputs
   and exact revision/run identity. Preserve actual UI login, Brief, Canvas,
   Generate, Preview, browser Download, all-page paint, resize/reopen and
   lineage/value predicates. Do not substitute seeded browser state or mocks.
4. Use separate evidence/JUnit paths. Independently require exact expected test
   inventory and passing setup/call/teardown or the Playwright equivalent;
   no skipped, retried, missing or partial suite can satisfy the gate.
5. Preserve the existing evidence size/retention budget. Do not add full CAD/PDF
   uploads for every successful case. Retain compact receipts and critical
   failure evidence; verify required files before transport.
6. Run current golden contract and related workflow/TypeScript/command-reader
   controls after source freeze ends, then actual local built frontend/API
   lifecycle and exact-SHA hosted/deployed browser runs. Configuration-only
   green is not Cloud PASS, local PASS is not Cloud parity.

Full CAD/native/Ref80/B1-B10 and source/physical-scale obligations remain intact.
Human CAD editing and independent business correctness remain user-DEFERRED,
not PASS. Current full CAD regression is running on frozen source; do not edit
its app, tests, frontend, workflow, CI harness or AGENTS before it terminates.
