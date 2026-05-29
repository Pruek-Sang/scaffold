# RCA Packet — CI build-verify disk failure on self-hosted runner

## Status Flags

```text
PERSONA_LOCK=ON
RCA_GATE=ON
CODEX_RCA_REQUIRED=YES
GEMINI_ALLOWED=NO
```

## Current Git State

- Branch: `main`
- Current HEAD: `9a86acb8e490f0c264092a359f29fca4735e40f3`
- Recent relevant commits:
  - `e337d13` — `feat(geometry): BIM Geometry Runtime migration 020 + 12 SQLAlchemy models + test path fix`
  - `51134ad` — `fix(geometry): remove unused model imports`
  - `9a86acb` — `ci: prune docker cache before build verify`
- Dirty tree summary: unrelated pre-existing docs/scratch changes present; RCA-relevant CI workflow fix already committed in `9a86acb`.

## Failure Summary

- Workflow: `CI Required`
- Failed run: `26310255225`
- Commit: `51134ad5f3f77797db5b7812bdd47a8fe3f6fc67`
- Failed job: `build-verify`
- Failed job id: `77457099120`
- Failed step: `Build backend image (development target)`
- Error snippet:

```text
2026-05-22T20:28:46.9433172Z #10 18.64 ERROR: Could not install packages due to an OSError: [Errno 28] No space left on device
2026-05-22T20:28:47.7862389Z #10 ERROR: process "/bin/sh -c pip install --no-cache-dir -r requirements.txt" did not complete successfully: exit code: 1
2026-05-22T20:28:47.8636630Z ERROR: failed to build: failed to solve: process "/bin/sh -c pip install --no-cache-dir -r requirements.txt" did not complete successfully: exit code: 1
```

## Failing Command / Path

```text
CI Required -> build-verify -> docker/build-push-action@v6
-> Docker/Dockerfile.backend target=development
-> RUN pip install --no-cache-dir -r requirements.txt
-> OSError [Errno 28] No space left on device
```

## Runner Evidence

GitHub runner list:

```json
{
  "total_count": 2,
  "runners": [
    {
      "name": "scaffold-do-sgp1-runner",
      "os": "Linux",
      "status": "online",
      "busy": true,
      "labels": ["self-hosted", "Linux", "X64", "scaffold-ci", "docker"]
    },
    {
      "name": "scaffold-wsl2-runner",
      "os": "Linux",
      "status": "online",
      "busy": true,
      "labels": ["self-hosted", "Linux", "X64", "docker", "playwright"]
    }
  ]
}
```

Existing local maintenance script found:

- `scratch/maintenance/cleanup-runner-cache.ps1`
- It can run Docker prune, runner temp/work cleanup, `wsl fstrim`, and optional VHD/VHDX compact through `diskpart`.
- Relevant VHD/VHDX paths in script:
  - `C:\Users\Welcome\AppData\Local\wsl\{9a627410-a952-46c2-8de8-8cc606cbf04e}\ext4.vhdx`
  - `C:\Users\Welcome\AppData\Local\Docker\wsl\disk\docker_data.vhdx`
  - `C:\Users\Welcome\AppData\Local\Docker\wsl\main\ext4.vhdx`

## Hypotheses

1. Docker root `/var/lib/docker` or BuildKit overlay storage ran out of space during dependency installation.
   - Supported by exact `[Errno 28] No space left on device` in `pip install` inside Docker build.
2. Python dependency or code issue caused the build failure.
   - Disproved by later successful CI on the same code after CI cleanup workflow change; `lint-backend`, `test-backend`, `check-migrations`, and `document-semantic-gate` passed.
3. Migration/model changes caused build failure.
   - Disproved by failure occurring inside Docker image dependency install before app code execution; later `check-migrations` and `test-backend` passed.
4. GitHub-hosted Actions cache quota caused failure.
   - Not directly supported; failure occurred in container filesystem during `pip install`, not during `cache-to` or upload.

## Minimal Fix Applied

Commit `9a86acb` added a `Preflight Docker disk cleanup` step to `CI Required` `build-verify` before Buildx:

```bash
df -h / /var/lib/docker 2>/dev/null || df -h
docker system df || true
FREE_KB="$(df -Pk /var/lib/docker 2>/dev/null | awk 'NR==2 {print $4}')"
if [ "$FREE_KB" -lt 2097152 ]; then
  docker builder prune -af || true
  docker system prune -af || true
fi
docker system df || true
df -h / /var/lib/docker 2>/dev/null || df -h
```

## Post-Fix Evidence

- Successful CI run: `26310640339`
- Commit: `9a86acb8e490f0c264092a359f29fca4735e40f3`
- Overall conclusion: `success`
- `build-verify` job id: `77458264849`
- `build-verify` conclusion: `success`
- Relevant post-fix disk log:

```text
Disk before Docker cleanup:
Filesystem      Size  Used Avail Use% Mounted on
/dev/sdd       1007G   45G  912G   5% /
/dev/sdd       1007G   45G  912G   5% /var/lib/docker

Docker storage has enough free space; skipping prune.

Disk after Docker cleanup:
TYPE            TOTAL     ACTIVE    SIZE      RECLAIMABLE
Images          134       0         26.06GB   215.7MB (0%)
Containers      0         0         0B        0B
Local Volumes   26        0         5.655GB   5.655GB (100%)
Build Cache     17        0         1.12GB    568.1MB

Filesystem      Size  Used Avail Use% Mounted on
/dev/sdd       1007G   45G  912G   5% /
/dev/sdd       1007G   45G  912G   5% /var/lib/docker
```

Successful CI job evidence:

```text
detect: success
actionlint: success
lint-backend: success
test-backend: success
check-migrations: success
build-verify: success
document-semantic-gate: success
ci-pass: success
```

## Suspect Files / Functions / Workflows

- `.github/workflows/ci-required.yml` — `build-verify` job and new preflight cleanup step.
- `Docker/Dockerfile.backend` — dependency install layer where disk exhaustion surfaced.
- `scratch/maintenance/cleanup-runner-cache.ps1` — existing runner/VHD cleanup utility.

## Proposed Follow-Up / Hardening

1. Keep CI preflight disk diagnostic output on all Docker build jobs.
2. Add stricter threshold or prune BuildKit cache before build if `/var/lib/docker` free space below safe threshold.
3. Use `scratch/maintenance/cleanup-runner-cache.ps1 -ExpiresAt <future time> -DoCompact` only when runner is idle and elevated Windows shell is available.
4. Continue polling CD run `26311163347` for post-deploy result; CI green alone is not final acceptance.

## Regression Tests / Verification

- `gh run view 26310640339 --json status,conclusion,jobs`
- Confirm `build-verify` success and preflight disk logs present.
- CD deploy must complete successfully before final acceptance.

## DO_NOT_TOUCH

- Do not change product code to hide disk exhaustion.
- Do not weaken or skip Docker build verification.
- Do not delete production Docker volumes/images on a busy runner without bounded safety checks.
- Do not compact VHD/VHDX while WSL runner/build is busy.
- Do not expose secrets or runner credentials.
