# RCA Packet — CD Deploy 26295850808 deploy failure after RAG import fix

## Status flags

- PERSONA_LOCK=ON
- RCA_GATE=ON
- CODEX_RCA_REQUIRED=YES
- GEMINI_ALLOWED=NO

## Incident summary

- Workflow: `CD Deploy`
- Run ID: `26295850808`
- Run URL: `https://github.com/Pruek-Sang/scaffold/actions/runs/26295850808`
- Head SHA: `50e35eef20b351b30cc439e64d3a4b0d04d31b22`
- Branch: `main`
- Failed job: `deploy`
- Failed job database ID: `77410115471`
- Failed step: `Deploy RAG (canary, no-traffic)`
- Result: `deploy=failure`; all post-deploy jobs skipped:
  - `post-deploy-smoke=skipped`
  - `post-deploy-live-file-open=skipped`
  - `post-deploy-live-e2e=skipped`
  - `post-deploy-catalog-guard=skipped`
  - `post-deploy-live-gate=skipped`

## Current repo state

- Branch: `main`
- HEAD: `50e35eef20b351b30cc439e64d3a4b0d04d31b22`
- Dirty tree summary at collection time:
  - Modified unrelated/local: `bridge/latest-handoff.json`, `src/docs/PHASE_23_5_TRADEOFF_REPORT.md`
  - Many unrelated untracked docs/scratch/reference files remain present.
  - This RCA packet is new in `scratch/`.
- Do not stage unrelated files.

## Preceding RCA/fix context

Previous CD run `26293507087` failed because revision `scaffold-rag-00070-cs7` crashed on import:

```text
File "/app/app/services/generators/floor_plan_pdf_generator.py", line 46
SCAFFOLD_ROOT = Path(__file__).resolve().parents[5]
IndexError: 5
```

Codex RCA confirmed that root cause. Commit `50e35ee` replaced `parents[5]` with app-relative font path derivation and WSL Docker production image verification passed:

```bash
docker build -f Docker/Dockerfile.backend --target production -t scaffold-rag:rca-26293507087 .
docker run --rm --entrypoint python scaffold-rag:rca-26293507087 -c 'import main; print(42)'
# printed 42
```

CI Required `26295398639` for `50e35ee` succeeded before this CD run.

## CD job metadata for run 26295850808

- `ci-gate=success`
- `setup=success`
- `frontend-test-gate=success`
- `ai-test-gate=success`
- `backend-test-gate=success`
- `golden-test-gate=success`
- `deploy-safety-guard=success`
- `build-push-gateway=success`
- `build-push-rag=success`
- `build-push-frontend=success`
- `deploy=failure`

## Exact failing deploy log snippet

```text
Deploy Service
Service:        scaffold-rag
Image:          asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/scaffold-rag:50e35eef20b351b30cc439e64d3a4b0d04d31b22
Region:         asia-southeast1
Project:        gen-lang-client-0658701327
Canary mode:    true
Canary percent: 10%

--- Step 1: Save previous revision ---
Previous revision: scaffold-rag-00069-pr5

--- Step 2: Deploy scaffold-rag ---
Deploying container to Cloud Run service [scaffold-rag] in project [gen-lang-client-0658701327] region [asia-southeast1]
Deploying...
Setting IAM Policy............done
Creating Revision....................failed
Deployment failed
ERROR: (gcloud.run.deploy) Revision 'scaffold-rag-00070-cs7' is not ready and cannot serve traffic. The user-provided container failed to start and listen on the port defined provided by the PORT=8080 environment variable within the allocated timeout.
Logs URL: https://console.cloud.google.com/logs/viewer?project=gen-lang-client-0658701327&resource=cloud_run_revision/service_name/scaffold-rag/revision_name/scaffold-rag-00070-cs7
Process completed with exit code 1.
```

Rollback evidence:

```text
CANARY FAILURE — AUTO-ROLLBACK INITIATED
Rolling back scaffold-web-portal to scaffold-web-portal-00047-2r8...
Service scaffold-web-portal now serves 100% traffic from scaffold-web-portal-00047-2r8.
All services rolled back successfully.
Canary deployment failed. Rollback attempted for all services.
```

## Cloud Run service/revision evidence

Command:

```powershell
gcloud run services describe "scaffold-rag" --region="asia-southeast1" --project="gen-lang-client-0658701327" --format="yaml(metadata.name,status.latestCreatedRevisionName,status.latestReadyRevisionName,status.traffic,spec.template.spec.containers[0].image)"
```

Observed:

```yaml
metadata:
  name: scaffold-rag
spec:
  template:
    spec:
      containers:
      - image: asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/scaffold-rag:50e35eef20b351b30cc439e64d3a4b0d04d31b22
status:
  latestCreatedRevisionName: scaffold-rag-00071-vbv
  latestReadyRevisionName: scaffold-rag-00069-pr5
  traffic:
  - percent: 100
    revisionName: scaffold-rag-00069-pr5
```

Command:

```powershell
gcloud run revisions describe "scaffold-rag-00071-vbv" --region="asia-southeast1" --project="gen-lang-client-0658701327" --format="yaml(metadata.name,metadata.creationTimestamp,status.conditions,spec.containers[0].image)"
```

Observed:

```yaml
metadata:
  creationTimestamp: '2026-05-22T15:23:31.067816Z'
  name: scaffold-rag-00071-vbv
spec:
  containers:
  - image: asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/scaffold-rag@sha256:7c0b92a19b9a2db5f7c63f618ea3dd69573bf9672e714a8837ddde71d089a913
status:
  conditions:
  - lastTransitionTime: '2026-05-22T15:23:32.938405Z'
    status: 'True'
    type: Ready
  - lastTransitionTime: '2026-05-22T15:23:32.866991Z'
    message: Container image import completed in 1.29s.
    status: 'True'
    type: ContainerReady
```

Command:

```powershell
gcloud run revisions list --service="scaffold-rag" --region="asia-southeast1" --project="gen-lang-client-0658701327" --limit=6 --format="table(metadata.name,metadata.creationTimestamp,status.conditions[0].type,status.conditions[0].status,spec.containers[0].image)"
```

Observed:

```text
NAME                    CREATION_TIMESTAMP           TYPE   STATUS  IMAGE
scaffold-rag-00071-vbv  2026-05-22T15:23:31.067816Z  Ready  True    asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/scaffold-rag@sha256:7c0b92a19b9a2db5f7c63f618ea3dd69573bf9672e714a8837ddde71d089a913
scaffold-rag-00070-cs7  2026-05-22T14:38:58.494124Z  Ready  False   asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/scaffold-rag@sha256:b98d8ac86b1b1822ab39549fc97fbcdf0d62d3cf9ed80755dba181d20b3d7f3b
scaffold-rag-00069-pr5  2026-05-22T11:07:22.518073Z  Ready  True    asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/scaffold-rag@sha256:c23b0e4b31b19fb9dbc250577db105bd926018444bdbb6c2f5ae1592e79c4a55
```

Command for failed-revision logs:

```powershell
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=scaffold-rag AND resource.labels.revision_name=scaffold-rag-00070-cs7" --project="gen-lang-client-0658701327" --limit=120 --format="value(timestamp,severity,textPayload)"
```

Observed logs are only the old `2026-05-22T14:39` `IndexError: 5` stack trace for revision `00070-cs7`; no new logs from 15:23 for `00070` were returned.

Command for latest revision logs:

```powershell
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=scaffold-rag AND resource.labels.revision_name=scaffold-rag-00071-vbv" --project="gen-lang-client-0658701327" --limit=120 --format="value(timestamp,severity,textPayload)"
```

Observed: no output; revision is Ready and apparently not yet serving traffic.

## Relevant deploy script behavior

`src/deploy/infra/deploy_service.sh`:

- Saves previous revision using `status.traffic[0].revisionName`.
- Runs `gcloud run deploy ... --no-traffic ... --quiet` under `set -euo pipefail`.
- Because `gcloud run deploy` returned nonzero, script exits before Step 3 (`gcloud run revisions list`) and Step 5 canary traffic routing.
- Existing script does not recover when `gcloud run deploy` returns nonzero while Cloud Run actually created a newer Ready revision.

## Hypotheses

1. **Primary hypothesis:** Cloud Run created a new ready revision `scaffold-rag-00071-vbv` for image `50e35ee`, but `gcloud run deploy` failed due the stale previous failed revision `scaffold-rag-00070-cs7` still being non-ready/latest error context. The deploy script treats the nonzero exit as fatal before discovering and routing the ready latest revision.
2. Previous code fix failed. Evidence against: `00071-vbv` is Ready=True, production Docker `import main` succeeded, and logs for `00071-vbv` show no error.
3. Port misconfiguration/timeout remains. Evidence against: `00071-vbv` Ready=True and no startup logs; error references old `00070-cs7` logs only.
4. Existing failed revision `00070-cs7` pollutes Cloud Run/gcloud readiness checks. Evidence for: failed deploy log names `00070-cs7`, while service `latestCreatedRevisionName` is `00071-vbv` and Ready=True.

## Proposed minimal fix / recovery options

Need Codex RCA to choose safe path before action. Possible minimal recoveries:

- Manual recovery without code: route canary traffic to the ready revision `00071-vbv` and old stable `00069-pr5`, then run post-deploy checks manually or rerun CD if script can then continue.
- Script fix: make `deploy_service.sh` recover from a nonzero `gcloud run deploy` if a new revision newer than deploy start exists, uses the target image digest/tag, and has `Ready=True`; then continue to Step 3/Step 5. Must not mask real deploy failures.
- Operational cleanup: delete/avoid stale failed revision `00070-cs7` if allowed, then rerun CD. Need confirmation that deletion is safe and supported.

## Regression tests / validation after fix

- If script changes: shell syntax check for `src/deploy/infra/deploy_service.sh`.
- Verify Cloud Run current service state before traffic changes.
- Verify canary route to `00071-vbv` or next ready revision.
- Verify CD rerun or manual post-deploy gates:
  - deploy success
  - post-deploy-smoke success
  - post-deploy-live-file-open success
  - post-deploy-live-e2e success
  - post-deploy-catalog-guard success
  - post-deploy-live-gate success

## DO_NOT_TOUCH boundaries

- Do not weaken deploy/post-deploy/live gate semantics.
- Do not change secrets, Cloud credentials, DB URLs, IAM/service accounts.
- Do not change product code unless RCA disproves the ready-revision evidence.
- Do not claim PASS from ready revision alone; post-deploy live gates still required.
- Do not stage unrelated docs/scratch/bridge files.
