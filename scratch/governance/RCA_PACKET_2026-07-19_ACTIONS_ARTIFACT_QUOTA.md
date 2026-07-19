# SCAFFOLD RCA Packet

## Task Identity

- Task: Close post-deploy live evidence and RAG cold-start failures after Phase 27G deploy
- Owner/Agent: Artesia / Codex
- Date: 2026-07-19
- Workdir: `D:\Linux_Work\SCAFFOLD_phase27g`
- Branch: `main`
- Commit: `ff490ee2b818cb6b4fea5d5281b141696a34fe2a`
- Dirty tree summary: clean before this RCA packet

## Trigger

- Trigger type: `CI_CD_FAIL`
- Severity: blocking governance gate; deployed product tests themselves passed
- Blocking gate: `post-deploy-live-gate`
- User-facing impact: production is deployed, but the CD workflow cannot retain
  or re-download review evidence; one rerun also timed out before the valid RAG
  status response arrived

## Failure Evidence

- Run id / job ids:
  - CD run `29678505032`
  - file-open job `88172061892`
  - live E2E job `88172061874`
  - visual job `88172061866`
  - final live gate job `88172592182`
- Failing step: each live job's `actions/upload-artifact@v4` step
- Failing command or request: GitHub Actions artifact creation
- Exact error snippet:

```text
Failed to CreateArtifact: Artifact storage quota has been hit.
Unable to upload any new artifacts. Usage is recalculated every 6-12 hours.
```

- Body results before upload:
  - initial live file-open job `88172061892`: `48 passed in 90.78s`,
    including SLD, load schedule, pipe route/render, CAD, AutoLISP,
    cross-document, Thai render, and X2 oracles
  - live E2E: `18 passed (5.2m)`, `Skipped: 0`, `Failures: 0`, `Errors: 0`;
    proof bindings match commit `ff490ee...` and run `29678505032`
  - live visual: `6 passed (2.8m)`, `Skipped: 0`, `Failures: 0`
- Failed-job rerun evidence:
  - rerun live file-open job `88173819779`: `47 passed, 1 failed`
  - `test_rag_has_sources` used a 15-second client timeout
  - the GitHub runner recorded `ReadTimeout(15)` before it received a response
  - an uncorrelated Cloud Run log near the same window showed an HTTP 200 RAG
    status request after roughly 15.5 seconds, but the packet lacks a trace id
    proving it was the same request; that server timing is supporting context,
    not root-cause proof
  - artifact upload still failed independently after the rerun
- Current artifact API:

```json
{"artifacts":[],"total_count":0}
```

- Current cache API:

```json
{"active_caches_count":549,"active_caches_size_in_bytes":9778441817}
```

GitHub documents separate included limits for artifact storage and cache
storage. Cache usage is below the 10 GB repository cache limit. GitHub also
documents that artifact storage usage can take 6-12 hours to update.

## Environment Evidence

- Frontend URL:
  `https://scaffold-web-portal-rc5mtgajza-as.a.run.app`
- Gateway URL:
  `https://scaffold-gateway-rc5mtgajza-as.a.run.app`
- Production HTML:
  - status `200`
  - title `SCAFFOLD | Residential BIM Workspace`
  - case-insensitive `Mockup` count `0`
- Relevant env/secret names only:
  - `GCP_PROJECT_ID`
  - `GCP_REGION`
  - `GCP_SA_KEY`
  - `SCAFFOLD_GATEWAY_URL`
- No GCS bucket variable or repository storage target is configured.

## Suspect Path

- Suspect workflow:
  `.github/workflows/ci-cd.yml`
- Suspect steps:
  - `Upload post-test evidence`
  - `Upload live E2E evidence`
  - `Upload visual gate artifacts`
  - `Download post-test evidence`
- Product generators, API routes, DB tables, and live assertions are not on the
  failing path.

## Hypotheses

| ID | Hypothesis | Evidence For | Evidence Against / Disproof Needed | Status |
|---|---|---|---|---|
| H1 | Phase 27G product or live assertions failed | Overall CD is red | All three live test bodies and no-skip/proof guards passed before upload | DISPROVEN |
| H2 | Evidence directories were empty or misnamed | Artifact creation failed | Upload action reached CreateArtifact; visual reported 68 files; file-open generated verdict/evidence during 48 tests | DISPROVEN |
| H3 | GitHub artifact usage accounting has not recalculated after prior cleanup | Artifact API has zero current artifacts; error explicitly says recalculation takes 6-12 hours | Re-run after the documented window must prove upload works | ROOT_CAUSE_CANDIDATE |
| H4 | Actions caches directly exhausted artifact quota | Cache usage is high at 9.78 GB | GitHub publishes separate 10 GB cache and artifact limits; cache is below its limit | DISPROVEN |
| H5 | A safe alternate durable evidence store already exists | GCP auth exists in deploy jobs | No configured GCS bucket or existing storage target was found in repo variables/workflow | DISPROVEN_FOR_CURRENT_CONFIG |
| H6 | Rerun file-open product semantics failed | Rerun reported one failed test | GitHub recorded client `ReadTimeout(15)` before any semantic response assertion; initial attempt passed the same source assertion | NOT_PROVEN; CLIENT_ENVELOPE_FAILURE CONFIRMED |

## Proposed Minimal Fix

- Proposed fix:
  1. Do not weaken the RAG source assertion or any document oracle.
  2. Give only the RAG status probe a 35-second client timeout, which exceeds
     the gateway's 30-second downstream envelope, and record latency plus the
     timeout value in evidence.
  3. Wait for GitHub artifact usage recalculation.
  4. Run CI/CD for the new commit and require all three evidence uploads plus
     the final anti-forgery gate to pass.
- Why this fixes the root cause:
  it addresses the external quota-accounting state without weakening evidence
  persistence or acceptance assertions.
- Files expected to change:
  - `scratch/test_live_file_open_artifacts.py`
  - golden guard covering the timeout and retained source assertion
- Files/systems to avoid touching:
  - document generators and source ledgers
  - live test expectations and no-skip guards
  - database schema/data
  - production Cloud Run revisions
  - artifact upload failure semantics

## Regression Tests

- Targeted command:
  `gh run list --branch main --limit 10 --repo Pruek-Sang/scaffold`
- Acceptance checks:
  - three live jobs conclude `success`
  - artifacts for file-open, E2E, and visual evidence exist
  - final gate downloads `post-test-evidence-29678505032`
  - `assert_live_acceptance_evidence.py` verifies run/SHA/gateway binding
  - final `post-deploy-live-gate` concludes `success`
- Production title check:
  deployed HTML remains `SCAFFOLD | Residential BIM Workspace` with no
  `Mockup` text.

## Evidence Gaps

- GitHub does not expose artifact billing usage to the current CLI token
  (`user/settings/billing/actions` returns 404).
- The exact artifact deletion timestamp is unavailable.
- Recalculation completion can only be proven by a successful artifact create.
- The new 35-second RAG envelope still requires a fresh deployed run; local
  source inspection is not acceptance.
- The nearby Cloud Run HTTP 200 timing has no request trace/correlation id and
  must not be used as proof that it was the same request.
- No approved alternate durable storage bucket exists.

## Requested Codex RCA Output

Codex RCA must return only:

```text
VERDICT: ROOT_CAUSE_CONFIRMED | NEEDS_MORE_EVIDENCE | WRONG_HYPOTHESIS

PROVEN_ROOT_CAUSE:

DISPROVEN_HYPOTHESES:

EVIDENCE_USED:

FAIL_PATH:

MINIMAL_FIX:

REGRESSION_TESTS:

DO_NOT_TOUCH:

NEXT_COMMANDS:

CONFIDENCE:
```
