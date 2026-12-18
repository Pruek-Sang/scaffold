# SCAFFOLD on GitHub Actions

Use [SCAFFOLD](https://github.com/Pruek-Sang/scaffold/actions/workflows/scaffold.yml) on standard GitHub-hosted Ubuntu. This replaces the CircleCI execution instructions. The Python release and report utilities retain their historic directory name. Google Cloud Build triggers stay disabled. Cloud Run hosts production.

| Mode | Side effects | Entry point |
|---|---|---|
| fast | Ephemeral DB, browser, Docker audit and evidence | Push or PR into main. The mirror push is excluded. |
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

For a separately authorized Live Test or production change use the same dispatch with `mode=live` or `mode=deploy`. Do not launch a second deploy for a running release. Push and pull requests cannot select either mode. Full/live/deploy each run a complete gate. When retrying use **Re-run all jobs** to keep every artifact on one attempt. A superseded Fast run may be cancelled. A newer main revision blocks promotion of an older release.

## Acceptance

- Inspect the job graph, `verdict-<attempt>`, `viewer-<attempt>` and `full-receipt-<attempt>`. Match repository, main commit, source fingerprint, inventory, workflow ID and attempt. Full receipts are retained for 30 days. The viewer is retained for five days and the synthetic CI inputs for two days.
- For a reviewed issue only, import the completed receipt using `py -3.11 scratch/ci/ticket_gate.py import-full --ticket <number> --file .tmp/review/<run-id>/full-receipt.json` on clean main. Commit the receipt with the approved closure using the normal relay process. Push with `py -3.11 scratch/ci/ticket_gate.py push` after fast-forwarding the existing mirror. Never reuse a failed, mixed-attempt or stale receipt.
- Full counts cover the disjoint matrix. The master JUnit summary covers the pre-release jobs and Fast. Do not sum them. Keep DXF export callable and outside the automated gate. Existing viewer evidence is for MUJI and HIP. KAZE selection alone does not prove its geometry, 2D, engineering, budget or BOQ.

## Production operations

The production environment allows only the main branch. Use `GCP_SA_KEY` and separate random `SMOKE_SEED_PASSWORD` and `SMOKE_ISOLATION_PASSWORD` values. The migration job obtains its DB connection from the service binding, receives only Argon2id verifiers for the two test accounts and maintains scoped CI data older than 24 hours. Rotating the GitHub values takes effect on the database after a successful migration. Treat old fixture credentials as compromised. Never copy them back from history.

1. L1 checks API, Thai Brief and RAG. L3 runs the report/download flow and three browser sizes. L2 then verifies real document exports, PDF validation, BOQ and account isolation.
2. A failed promotion restores service traffic. After promotion, failed publication or incomplete L1/L2 invokes rollback under policy 2A. L3 alone fails the workflow and keeps traffic unchanged. Live-only runs never change traffic. Traffic rollback cannot undo database migrations. Inspect Cloud Run revisions before any manual recovery. A cancelled runner can interrupt cleanup.
3. Public job output is limited to status and counts for live work. Logs, browser traces, raw failures and session data stay on the ephemeral runner. A compact release record is stored in the private evidence bucket under `scaffold-evidence/normal/github-actions/<run-id>-<attempt>/`. Review Cloud Run logs privately if a stage fails.

GitHub standard hosted compute is currently free for public repositories under [GitHub's terms](https://docs.github.com/en/billing/concepts/product-billing/github-actions). Storage has separate limits. Cloud Run, registry, storage, database and AI usage are billed by their providers.
