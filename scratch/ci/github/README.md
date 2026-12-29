# SCAFFOLD on GitHub Actions

## AGY TEST recovery before migration

On a cold start the baseline Gateway liveness check allows 60 seconds per request. A timeout, a dropped connection or HTTP 408, 429, 500, 502, 503 or 504 can trigger two more requests after 4 and 8 seconds. A redirect, invalid response or access denial fails the check.

When the run summary says **AGY pre-migration retry available**, choose **Re-run failed jobs** on that deployment or use `gh run rerun RUN_ID --failed`. The successful ledger supplies the original attempt number. The retry downloads its original verdict and Full receipt and checks the current main SHA. It reads the private checkpoint from the immediately preceding attempt and verifies its workflow, target, region, baseline revisions, evidence hashes and four registry digests. It uses those same candidate images, then executes migration, canaries, promotion, L1, L3, L2 and rollback policy as usual.

A missing checkpoint, different source, expired evidence, changed traffic or missing image blocks reuse. After migration has started, inspect release state, live counts and rollback before a fresh authorized dispatch. The shortcut applies only to isolated AGY deployments. A resumed deployment preserves the original test attempt and cannot mint a new closure receipt for a different attempt.

Use [SCAFFOLD](https://github.com/Pruek-Sang/scaffold/actions/workflows/scaffold.yml) on standard GitHub-hosted Ubuntu. This replaces the CircleCI execution instructions. The Python release and report utilities retain their historic directory name. Google Cloud Build triggers stay disabled. Cloud Run hosts production.

| Mode | Side effects | Entry point |
|---|---|---|
| worker | Focused contracts with ephemeral PostgreSQL and a separate worker report | Push to the three worker namespaces below |
| fast | Ephemeral DB, browser, Docker audit and evidence | Every other branch push except the mirror, and every PR targeting main |
| full | Fast, Full + ROUND on isolated databases, all four production image builds, signed-in **synthetic** browser flows, evidence validation and release rehearsal. No cloud access. | Manual on main |
| probe | Anonymous GET only against the current production Gateway including DB readiness, Web bundle and private RAG boundary. No candidate or receipt. | Manual on main |
| live | Full gate, then real production API, browser and document tests with test data. Does not deploy a candidate. Requires smoke accounts initialized by this release process. | Explicit on main |
| deploy | Full gate, rebuild and audit the actual publishable images, publish by digest, migrate, probe tagged revisions, switch traffic, ingest RAG and test production. | Explicit on main |

```powershell
gh workflow run scaffold.yml --ref main -f mode=full
gh workflow run scaffold.yml --ref main -f mode=probe
gh run list --workflow scaffold.yml --limit 5
gh run view <run-id> --json headSha,status,conclusion,jobs
gh run download <run-id> --name full-receipt-<attempt> --dir .tmp/review/<run-id>
```

For a separately authorized Live Test or production change use the same dispatch with `mode=live` or `mode=deploy` and `-f confirm_production=true`. Do not launch a second deploy for a running release. Push and pull requests cannot select either mode. Full/live/deploy each run a complete gate. When retrying use **Re-run all jobs** to keep every artifact on one attempt. A superseded Fast run may be cancelled. A newer main revision blocks promotion of an older release.

## Parallel work and integration

Read the [central board](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md#parallel) and its JSON before starting. Codex records one base SHA, an editor per file, dependencies and the integration branch. Use one worktree per worker. Choose a lowercase prefix and a short task name.

| Push branch | First review | Handoff |
|---|---|---|
| `worker/claude/<task>` | #154 clearance and #153 pump calculations | Send changed geometry, slope, fixtures and boundary cases to Codex |
| `worker/agy/<task>` | #150 electrical and #152 cost | Check circuit and price references against the same model revision |
| `worker/codex/<task>` | #158 integration evidence | Check scene and drainage contracts, reconcile shared files |
| `integration/<batch>` | Codex assembles reviewed commits and runs Fast | One PR into main, then manual Full + ROUND on the merged SHA |

The three worker suites are fixed in [worker.py](worker.py). Their coverage is limited to those areas. Use an ordinary branch for changes outside that scope. A worker push produces `worker-<attempt>` only and cannot issue a closure receipt. A PR from any branch into main runs Fast. PRs and main pushes must pass the normal jobs including `master-red-ledger`. Match run ID, attempt, event, ref and commit when multiple branches point to the same SHA.

While a check runs, continue an independent task. If a worker fails, return the failed test name and run link to its editor. Resolve shared file conflicts in integration and repeat affected checks. Only Codex updates the board and closes issues after reviewing the artifacts. Keep workflow changes separate from a receipt-only closeout. The two commits have different source fingerprints.

## Acceptance

- Inspect the job graph, `verdict-<attempt>`, `viewer-<attempt>` and `full-receipt-<attempt>`. Match repository, main commit, source fingerprint, inventory, workflow ID and attempt. Full receipts are retained for 30 days. The viewer is retained for five days and the synthetic CI inputs for two days.
- For a reviewed issue only, import the completed receipt using `py -3.11 scratch/ci/ticket_gate.py import-full --ticket <number> --file .tmp/review/<run-id>/full-receipt.json` on clean main. Commit the receipt with the approved closure using the normal relay process. Push with `py -3.11 scratch/ci/ticket_gate.py push` after fast-forwarding the existing mirror. Never reuse a failed, mixed-attempt or stale receipt.
- Full counts cover the disjoint matrix. The master JUnit summary covers the pre-release jobs and Fast. Do not sum them. Keep DXF export callable and outside the automated gate. Existing viewer evidence is for MUJI and HIP. KAZE selection alone does not prove its geometry, 2D, engineering, budget or BOQ.

## Production operations

The production environment allows only the main branch. Use `GCP_SA_KEY` and separate random `SMOKE_SEED_PASSWORD` and `SMOKE_ISOLATION_PASSWORD` values. The migration job obtains its DB connection from the service binding, receives only Argon2id verifiers for the two test accounts and maintains scoped CI data older than 24 hours. Rotating the GitHub values takes effect on the database after a successful migration. Treat old fixture credentials as compromised. Never copy them back from history.

1. L1 checks API, Thai Brief and RAG. L3 runs one desktop journey from sign-in to opened documents. L2 then makes one PDF, one workbook and one IFC file, opens them and checks account isolation. Every document, the Owner ZIP and the account checks run against the released image in `gateway-docker-and-ephemeral-audit`. The report flow and three screen sizes run in `web-documents`, and optional BOQ work in `web-limits`. That job also issues every document of HIP right, HIP left and MUJI right in three versions, and fails when one document would take too long for the gateway on Cloud Run. Do not test document generation or room swaps by hand on the live site. Its server is billed for the time it runs.
2. A failed promotion restores service traffic. After promotion, failed publication or incomplete L1/L2 invokes rollback under policy 2A. L3 alone fails the workflow and keeps traffic unchanged. Live-only runs never change traffic. Traffic rollback cannot undo database migrations. Inspect Cloud Run revisions before any manual recovery. A cancelled runner can interrupt cleanup.
3. Public job output is limited to status and counts for live work. Logs, browser traces, raw failures and session data stay on the ephemeral runner. A compact release record is stored in the private evidence bucket under `scaffold-evidence/normal/github-actions/<run-id>-<attempt>/`. Review Cloud Run logs privately if a stage fails.

GitHub standard hosted compute is currently free for public repositories under [GitHub's terms](https://docs.github.com/en/billing/concepts/product-billing/github-actions). Storage has separate limits. Cloud Run, registry, storage, database and AI usage are billed by their providers.


### Database isolation and traffic

Fast and Full run against a fresh local PostgreSQL service on each hosted runner. Full and ROUND use distinct databases. The backend test bootstrap accepts only loopback scaffold_ci or scaffold_test and rejects URL query overrides. Nightly uses disposable services. Its schema and default checks target the current migrations. The old revision-018 assertion and populated RAG corpus checks still require their own seeded fixture.

Each Fast group records postgres-transfer.json for one complete three-revision journey. The counter is the host receive side of the PostgreSQL container interface and includes network overhead, background work and direct test reads. Nested request counters cover only HTTP handlers. They cannot be reconciled directly to billed Neon transfer. Manual Full checks individual generation. Push, PR and preview exercise batch generation for the first revision and reuse the two promotion batches. Fast runs documents, PDFs, Owner ZIP and other ZIP roles on independent PostgreSQL services. The ledger merges the four JUnit reports with core and rejects missing, failed, skipped or overlapping cases. Document counts, API downloads, MEP parity and evidence checks remain mandatory.

Production parity, live, deployment, RAG Golden Eval and Live Smoke Fast require an explicit confirm_production input. The anonymous probe still reads production readiness. None is part of manual Full. The production comparison only accepts a matching completed batch and stops on a transport error. A held or incomplete run is never a successful comparison.

## Isolated browser testing on the existing site

Only an explicit main deploy with confirm_production and agy_test both true switches the existing URLs to test mode. This changes the whole site for the test window. Use synthetic data and a fresh browser profile. Confirm the AGY TEST title, then create a test account via /register. Use src/docs/outputs/PR170_BROWSER_REVIEW/00_START.md for the manual checks.

The migration job and both backends pin the isolated database secret at version 2. Version 1 remains on the old revisions for rollback. Use a hosted AGY deploy for the database switch. Preview requires an already matching baseline. A separate session key prevents cross-environment tokens. Test throttling uses instance memory without production Redis. Only the empty scaffold_agy_test database can bootstrap. The old gateway needs liveness during a switch away from a suspended database. Full readiness, canaries and post-release checks still apply to the new deployment. To restore production after its database is healthy, use a separately authorized normal deploy with agy_test false. A failed deployment can restore the old revision even if its database is still suspended. Check serving revisions and secret references before opening the site.

## Quick browser preview

Use this mode only during an existing AGY test window on the shared URL. Everyone visiting the site will see the preview. Dispatch from main with both confirmations.

    gh workflow run scaffold.yml --ref main -f mode=preview -f agy_test=true -f confirm_production=true

Start a single browser check when the agy-preview job turns green and its summary shows the current revision. Confirm the AGY TEST marker before entering synthetic data. This job waits for the frontend, backend and gateway audit. It builds Web, API and RAG concurrently and checks the service bindings, previous release, schema history and canaries. It cannot initialize a database, run migrations or switch from the original database. Use the regular isolated deploy for schema, reference data or initialization changes.

Fast, Full, ROUND, room swap and Viewer continue independently. A preview is preliminary and cannot establish live acceptance. The normal deploy and live paths retain their existing checks. An unsuccessful canary leaves traffic alone and a failed promotion triggers traffic rollback. A later failure of a parallel suite leaves the isolated site available for diagnosis. Record that failure before any further use. Use the validated deploy path for release and clean up superseded images after verification.
