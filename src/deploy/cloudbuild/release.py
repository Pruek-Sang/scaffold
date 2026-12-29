"""Production Canary release, RAG ingest, and post-live rollback controller.

GitHub Actions deploys immutable images after checking a Full receipt.
Legacy providers are retained for historical contract tests.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PROJECT = "gen-lang-client-0658701327"
REGION = "asia-southeast1"
FAST = "22d9dc31-944c-4e16-904b-c6ec1ddd5420"
FULL = "5fdec17b-bcf9-49f4-ae68-39bd6e44521e"
REGISTRY = f"{REGION}-docker.pkg.dev/{PROJECT}/scaffold"
GATEWAY, WEB, RAG = "scaffold-gateway", "scaffold-web-portal", "scaffold-rag"
ORDER = (RAG, GATEWAY, WEB)
API = "https://scaffold-gateway-rc5mtgajza-as.a.run.app"
MIGRATE = "scaffold-migrate"
REPORT = Path("_cb_live_report")
STATE_FILE = REPORT / "release-state.json"
FAST_STEPS = {
    "backend-lint-and-fast-tests",
    "frontend-lint-and-types",
    "gateway-docker-smoke",
    "anti-cheat-summary",
}
REQUIRED_PRE_DEPLOY_STEPS = {
    "verify-source",
    "backend-lint-and-fast-tests",
    "frontend-verify-and-build",
    "build-gateway-production",
    "verify-rag-production",
    "live-27-end-to-end-audit",
    "master-red-ledger",
}
E2E_LIVE_EMAIL = os.environ.get("SMOKE_SEED_EMAIL", "e2e-live@scaffold-ci.example.com")
E2E_LIVE_PASSWORD = os.environ.get("SMOKE_SEED_PASSWORD", "")


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def cloud(*args: str):
    result = subprocess.run(
        [
            "gcloud",
            *args,
            f"--project={PROJECT}",
            f"--region={REGION}",
            "--quiet",
            "--format=json",
        ],
        stdout=subprocess.PIPE,
        text=True,
        check=True,
        timeout=520,
    )
    raw = (result.stdout or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def check_fast(build: dict, sha: str) -> None:
    params = build["substitutions"]
    require(
        build["buildTriggerId"] == FAST
        and build["status"] == "SUCCESS"
        and params["BRANCH_NAME"] == "main"
        and params["COMMIT_SHA"] == sha
        and params["_MAX_SKIPPED"] == "0"
        and build["source"]["gitSource"]["revision"] == sha
        and {s["id"] for s in build["steps"]} >= FAST_STEPS
        and all(
            s["status"] == "SUCCESS"
            and not s.get("allowFailure")
            and not s.get("allowExitCodes")
            for s in build["steps"]
        ),
        "Missing, superseded or failed main Fast build",
    )
    print("Verified main Fast", build["id"], sha, flush=True)


def check_self_contained_steps(build: dict) -> None:
    """Verify all mandatory pre-deploy steps in the current build passed cleanly."""
    steps_by_id = {s.get("id"): s for s in build.get("steps") or []}
    missing = REQUIRED_PRE_DEPLOY_STEPS - set(steps_by_id)
    require(not missing, f"Missing required pre-deploy steps: {sorted(missing)}")
    for step_id in sorted(REQUIRED_PRE_DEPLOY_STEPS):
        step = steps_by_id[step_id]
        require(
            step.get("status") == "SUCCESS"
            and not step.get("allowFailure")
            and not step.get("allowExitCodes"),
            f"Pre-deploy step not cleanly green: {step_id} ({step.get('status')})",
        )


def _has_transient_pre_deploy_step(build: dict) -> bool:
    """Return True if any required pre-deploy step is still lagging in API metadata."""
    steps_by_id = {s.get("id"): s for s in build.get("steps") or []}
    return any(
        steps_by_id.get(step_id, {}).get("status") in {"QUEUED", "WORKING", None}
        for step_id in REQUIRED_PRE_DEPLOY_STEPS
    )


def _circleci_gate(sha: str, build_id: str) -> None:
    """Fail-closed release gate when executing the parity pipeline on CircleCI."""
    require(
        os.environ.get("CIRCLECI") == "true"
        and os.environ.get("CIRCLE_BRANCH") == "main"
        and os.environ.get("CIRCLE_SHA1") == sha
        and os.environ.get("CIRCLE_PROJECT_USERNAME") == "Pruek-Sang"
        and os.environ.get("CIRCLE_PROJECT_REPONAME") == "scaffold"
        and os.environ.get("WEB_API_BASE_URL") == API
        and os.environ.get("PUBLISH_VERIFIED_IMAGES") == "true"
        and os.environ.get("DEPLOY_PRODUCTION") == "true",
        "CircleCI production release requires main branch, exact SHA, and production API",
    )
    for receipt in ("stage1.exit", "stage2.exit", "stage4.exit"):
        path = REPORT / receipt
        require(
            path.is_file() and path.read_text(encoding="utf-8").strip() == "0",
            f"CircleCI pre-deploy receipt missing or non-zero: {receipt}",
        )
    summary_path = REPORT / "master-summary.md"
    require(
        summary_path.is_file() and summary_path.stat().st_size > 0,
        "CircleCI master-red-ledger summary missing",
    )
    print("Verified CircleCI main release gate", build_id, sha, flush=True)


def github_gate(sha: str, build_id: str, mode: str) -> None:
    """Validate the running main dispatch and its exact local Full evidence."""
    from ticket_gate import REPO, WORKFLOW, fingerprint, git, validate_hosted

    env = os.environ
    run_id, attempt = env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"]
    deploying = mode == "deploy"
    require(
        mode in ("full", "live", "deploy")
        and env.get("RELEASE_MODE") == mode
        and env.get("RELEASE_PROVIDER") == "github-actions"
        and env.get("GITHUB_ACTIONS") == "true"
        and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
        and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and env.get("GITHUB_REF") == "refs/heads/main"
        and env.get("GITHUB_REPOSITORY") == REPO
        and env.get("GITHUB_WORKFLOW_REF") == f"{REPO}/{WORKFLOW}@refs/heads/main"
        and env.get("GITHUB_SHA") == sha == git("rev-parse", "HEAD")
        and re.fullmatch("[a-f0-9]{40}", sha)
        and build_id == f"{run_id}-{attempt}"
        and env.get("WEB_API_BASE_URL") == API
        and env.get("DEPLOY_PRODUCTION") == str(deploying).lower()
        and env.get("PUBLISH_VERIFIED_IMAGES") == str(deploying).lower(),
        "Invalid GitHub release context",
    )
    proof = json.loads((REPORT / "full-receipt.json").read_text(encoding="utf8"))
    validate_hosted(proof, sha, fingerprint(sha))
    verified_attempt = env.get("EVIDENCE_ATTEMPT", attempt)
    require(proof["provider"] == "github-actions" and proof["workflow"] == run_id
            and proof["attempt"] == verified_attempt, "Full receipt belongs to another run")
    if verified_attempt != attempt:
        require(deploying and agy_test() and re.fullmatch(r"[1-9][0-9]*", verified_attempt)
                and int(verified_attempt) < int(attempt), "Only AGY can retry a prior passing ledger")
    for name in ("stage1.exit", "stage2.exit", "stage4.exit"):
        require((REPORT / name).read_text().strip() == "0", "Pre-deploy stage failed")
    require((REPORT / "master-summary.md").stat().st_size > 0, "Missing summary")
    if deploying:
        remote = git("ls-remote", "--exit-code", f"https://github.com/{REPO}.git", "refs/heads/main")
        require(remote.split() == [sha, "refs/heads/main"], "main has moved since dispatch")


def migration_env() -> str:
    flag = "--set-env-vars=SCAFFOLD_PREPARE_LIVE_TEST=true"
    if os.environ.get("RELEASE_PROVIDER") != "github-actions":
        return flag
    if agy_test():
        flag += ",SCAFFOLD_AGY_BOOTSTRAP=true"
    import base64

    from argon2 import PasswordHasher

    primary = os.environ.get("SMOKE_SEED_PASSWORD", "")
    other = os.environ.get("SMOKE_ISOLATION_PASSWORD", "")
    require(min(len(primary), len(other)) >= 32 and primary != other, "Invalid smoke credentials")
    for key, value in (("LIVE", primary), ("ISOLATION", other)):
        verifier = PasswordHasher(time_cost=2).hash(value)
        encoded = base64.b64encode(verifier.encode("ascii")).decode("ascii")
        flag += f",SCAFFOLD_{key}_HASH_B64={encoded}"
    return flag


def gate(sha: str, build_id: str) -> None:
    require(re.fullmatch("[0-9a-f]{40}", sha), "Missing commit")
    provider = os.environ.get("RELEASE_PROVIDER", "cloudbuild").strip().lower()
    if provider == "github-actions":
        github_gate(sha, build_id, "deploy")
        return
    if provider == "circleci":
        _circleci_gate(sha, build_id)
        return
    require(provider == "cloudbuild", f"Unsupported release provider: {provider}")
    # Cloud Build's metadata REST API can lag the build VM's step transitions by
    # 1-5 seconds (e.g. showing the just-finished waitFor step as QUEUED/WORKING).
    # Retry ONLY while a required step is in a transient state; terminal failures
    # fail immediately without waiting.
    current = cloud("builds", "describe", build_id)
    for _ in range(8):
        if not _has_transient_pre_deploy_step(current):
            break
        time.sleep(3)
        current = cloud("builds", "describe", build_id)
    params = current["substitutions"]
    require(
        current["buildTriggerId"] == FULL
        and params["COMMIT_SHA"] == sha
        and params["BRANCH_NAME"] == "main"
        and params["_WEB_API_BASE_URL"] == API
        and params["_EVIDENCE_BUCKET"] == f"scaffold-cd-evidence-{PROJECT}"
        and params["_PUBLISH_VERIFIED_IMAGES"] == params["_DEPLOY_PRODUCTION"] == "true",
        "Production requires the main live trigger, evidence and production API",
    )
    check_self_contained_steps(current)
    require_fast = (
        os.environ.get(
            "REQUIRE_SEPARATE_FAST_BUILD",
            params.get("_REQUIRE_SEPARATE_FAST_BUILD", "false"),
        ).lower()
        == "true"
    )
    if require_fast:
        latest = cloud(
            "builds",
            "list",
            "--limit=1",
            f"--filter=buildTriggerId={FAST} AND substitutions.BRANCH_NAME=main",
        )
        require(len(latest) == 1, "Missing main Fast build")
        check_fast(latest[0], sha)
    else:
        print(
            "Verified self-contained main release gate",
            build_id,
            sha,
            flush=True,
        )


def service(name: str) -> dict:
    return cloud("run", "services", "describe", name)


def active(resource: dict) -> str:
    live = [row for row in resource["status"]["traffic"] if row.get("percent")]
    require(len(live) == 1 and live[0]["percent"] == 100, "Split or unknown traffic")
    return live[0]["revisionName"]


def images() -> dict[str, str]:
    refs: dict[str, str] = {}
    for name in (*ORDER, MIGRATE):
        ref = (REPORT / f"{name}.digest").read_text(encoding="utf-8").strip()
        require(
            re.fullmatch(re.escape(f"{REGISTRY}/{name}") + r"@sha256:[a-f0-9]{64}", ref),
            f"Missing exact publication digest for {name}",
        )
        refs[name] = ref
    return refs


def verify_rag_exclusive_iam() -> None:
    """Enforce Phase 21 exclusive Gateway->RAG IAM invoker binding."""
    env = {
        **os.environ,
        "CLOUDSDK_CORE_PROJECT": PROJECT,
        "GCP_PROJECT_ID": PROJECT,
        "GCP_REGION": REGION,
        "SCAFFOLD_RAG_SERVICE": RAG,
        "SCAFFOLD_GATEWAY_SERVICE": GATEWAY,
    }
    subprocess.run(
        ["bash", "src/deploy/infra/configure_rag_service_auth.sh"],
        env=env,
        check=True,
        timeout=180,
    )
    print("Verified exclusive Gateway->RAG IAM invoker policy", flush=True)


def agy_test() -> bool:
    flag = os.environ.get("AGY_TEST", "false")
    require(flag in ("true", "false"), "Invalid database target")
    if flag == "true":
        require(
            os.environ.get("RELEASE_PROVIDER") == "github-actions"
            and (os.environ.get("RELEASE_MODE"), os.environ.get("DEPLOY_PRODUCTION"))
            in {("deploy", "true"), ("preview", "false")},
            "AGY requires an explicit hosted deploy or isolated preview",
        )
    return flag == "true"


def bindings(name: str) -> dict[str, str]:
    if agy_test():
        return {"DATABASE_URL": "scaffold-agy-database-url:2", "SECRET_KEY": "scaffold-agy-secret-key:1"}
    result = {"DATABASE_URL": "scaffold-database-url:1", "SECRET_KEY": "scaffold-secret-key:1"}
    if name == GATEWAY:
        result["REDIS_URL"] = "scaffold-redis-url:latest"
    return result


def service_bindings(name: str) -> dict[str, str]:
    """The 3D and document R2 stores are optional and only the isolated test gateway needs them."""
    mapping = bindings(name)
    version = os.environ.get("AGY_R2_SECRET_VERSION", "")
    if name == GATEWAY and agy_test() and version:
        require(bool(re.fullmatch(r"[1-9][0-9]*", version)), "Pin an explicit AGY viewer secret version")
        mapping["SCAFFOLD_AGY_SCENE_R2"] = f"scaffold-agy-scene-r2:{version}"
    docs_version = os.environ.get("AGY_DOCS_R2_SECRET_VERSION", "")
    if name == GATEWAY and agy_test() and docs_version:
        require(bool(re.fullmatch(r"[1-9][0-9]*", docs_version)), "Pin an explicit AGY docs R2 secret version")
        mapping["SCAFFOLD_AGY_DOCS_R2"] = f"scaffold-agy-docs-r2:{docs_version}"
    return mapping


def docs_r2_mode() -> str:
    """Write mode for the document store. Always explicit, because Cloud Run keeps old variables.

    Without the pinned secret the gateway is told `read_only`, so a mode left by an
    earlier isolated release never carries over to another target.
    """
    if "SCAFFOLD_AGY_DOCS_R2" not in service_bindings(GATEWAY):
        return "read_only"
    mode = os.environ.get("AGY_DOCS_R2_MODE") or "dual"
    require(mode in ("read_only", "dual", "r2_primary"), "Unknown AGY docs R2 mode")
    return mode


def verify_bindings(name: str, container: dict) -> None:
    actual = {}
    for item in container["env"]:
        key = item["name"]
        if key in ("DATABASE_URL", "SECRET_KEY", "REDIS_URL", "SCAFFOLD_AGY_SCENE_R2", "SCAFFOLD_AGY_DOCS_R2"):
            ref = item["valueFrom"]["secretKeyRef"]
            require(key not in actual, "Duplicate secret binding")
            actual[key] = f"{ref['name']}:{ref['key']}"
    require(actual == service_bindings(name), "Unexpected database, session, Redis or R2 store binding")


def migrate(gateway: dict, image: str, tag: str) -> None:
    spec = gateway["spec"]["template"]["spec"]
    account = spec["serviceAccountName"]
    require(
        account == f"scaffold-gateway-sa@{PROJECT}.iam.gserviceaccount.com",
        "Gateway identity changed",
    )
    (binding,) = [
        e["valueFrom"]["secretKeyRef"]
        for e in spec["containers"][0]["env"]
        if e["name"] == "DATABASE_URL"
    ]
    if os.environ.get("RELEASE_PROVIDER") == "github-actions":
        # The service template may still describe an unpromoted or rolled back revision.
        secret, version = bindings(GATEWAY)["DATABASE_URL"].split(":")
        binding = {"name": secret, "key": version}
    # Single reusable Cloud Run Job resource; secret resolves strictly inside Cloud Run.
    print(f"Deploying and executing migration job {MIGRATE} (tag={tag})", flush=True)
    cloud(
        "run",
        "jobs",
        "deploy",
        MIGRATE,
        f"--image={image}",
        f"--service-account={account}",
        f"--set-secrets=DATABASE_URL={binding['name']}:{binding['key']}",
        migration_env(),
        "--tasks=1",
        "--max-retries=0",
        "--task-timeout=300s",
        "--execute-now",
        "--wait",
    )
    result = None
    for attempt in range(4):
        result = cloud(
            "run",
            "jobs",
            "executions",
            "list",
            f"--job={MIGRATE}",
            "--sort-by=~creationTimestamp",
            "--limit=1",
        )
        if result and len(result) == 1:
            st = result[0].get("status") or {}
            if st.get("succeededCount") == 1 or st.get("failedCount"):
                break
        if attempt < 3:
            time.sleep(3)
    require(
        result and len(result) == 1 and result[0]["status"].get("succeededCount") == 1,
        "Migration or database readback did not complete",
    )
    print("Verified database job", result[0]["metadata"]["name"], flush=True)


def fetch(url: str, *, timeout: int = 30) -> bytes:
    with urlopen(url, timeout=timeout) as response:
        require(
            response.status == 200 and response.geturl() == url,
            "Unexpected redirect/status",
        )
        return response.read(12_000_000)


def transient_failure(exc: BaseException) -> bool:
    if isinstance(exc, HTTPError):
        return exc.code in (408, 429, 500, 502, 503, 504)
    if isinstance(exc, URLError):
        exc = exc.reason
    return isinstance(exc, (TimeoutError, ConnectionError))


def agy_gateway_alive(url: str) -> None:
    """Allow a cold instance to start. Never retry a bad identity or payload."""
    for attempt in range(3):
        try:
            data = fetch(url + "/health", timeout=60)
        except (URLError, TimeoutError, ConnectionError) as exc:
            if attempt == 2 or not transient_failure(exc):
                raise
            time.sleep(4 * (attempt + 1))
        else:
            require(json.loads(data).get("status") == "alive", "Gateway offline")
            return


def smoke(name: str, url: str) -> None:
    require(url.startswith("https://") and url.endswith(".run.app"), "Unexpected service URL")
    if name == RAG:
        # Anonymous access must stay closed (401/403).
        try:
            fetch(url + "/health")
        except HTTPError as exc:
            require(exc.code in (401, 403), "Unexpected private RAG response")
        else:
            raise RuntimeError("RAG is publicly accessible")
    elif name == GATEWAY:
        for path, status in [
            ("/health", "alive"),
            ("/health/startup", "started"),
            ("/health/ready", "healthy"),
        ]:
            result = json.loads(fetch(url + path))
            require(result["status"] == status, f"Gateway failed {path}")
            if path != "/health":
                require(result["checks"]["database"]["status"] == "ok", "Database not ready")
    else:
        html = fetch(url + "/").decode("utf-8")
        require("<!doctype html>" in html.lower(), "Web root missing HTML doctype")
        require("listbucketresult" not in html.lower(), "Web root returned bucket XML")
        paths = re.findall(r'(?:src|href)="(/assets/[A-Za-z0-9_.-]+\.js)"', html)
        require(
            paths and any(API.encode() in fetch(url + p) for p in dict.fromkeys(paths)),
            "Web assets missing the production API",
        )
    print("HTTP verified", name, url, flush=True)


def probe(name: str, url: str) -> None:
    for attempt in range(5):
        try:
            smoke(name, url)
            return
        except (URLError, TimeoutError, OSError, RuntimeError, ValueError):
            if attempt == 4:
                raise
            time.sleep(8)


def ingest_rag(gateway_url: str) -> None:
    """Trigger idempotent RAG corpus ingest via live Gateway using seeded E2E account."""
    login_body = json.dumps(
        {"email": E2E_LIVE_EMAIL, "password": E2E_LIVE_PASSWORD}
    ).encode("utf-8")
    token = ""
    for attempt in range(4):
        req = Request(
            f"{gateway_url.rstrip('/')}/api/v1/auth/login",
            data=login_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=30) as resp:
                require(resp.status == 200, f"RAG ingest login HTTP {resp.status}")
                token = json.loads(resp.read())["access_token"]
                break
        except HTTPError as exc:
            if exc.code == 429 and attempt < 3:
                wait_s = int(exc.headers.get("Retry-After") or "65")
                print(f"RAG ingest login 429; retrying in {wait_s}s...", flush=True)
                time.sleep(wait_s)
                continue
            raise
    require(bool(token), "RAG ingest login returned empty token")

    payload: dict = {}
    for attempt in range(3):
        ingest_req = Request(
            f"{gateway_url.rstrip('/')}/api/v1/rag/ingest",
            data=json.dumps({"embedding_mode": "none"}).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(ingest_req, timeout=120) as resp:
                require(resp.status in (200, 201), f"RAG ingest HTTP {resp.status}")
                payload = json.loads(resp.read())
                break
        except HTTPError as exc:
            if exc.code in (502, 503, 504) and attempt < 2:
                time.sleep(5)
                continue
            raise
        except URLError:
            if attempt < 2:
                time.sleep(5)
                continue
            raise
    sources = int(payload.get("source_count", 0))
    chunks = int(payload.get("chunk_count", 0))
    require(sources > 0, f"RAG ingest returned 0 sources: {payload}")
    print(f"RAG corpus verified: sources={sources}, chunks={chunks}", flush=True)


def verify_revision(name: str, revision: str, digest: str) -> None:
    data = cloud("run", "revisions", "describe", revision)
    require(
        any(
            row["type"] == "Ready" and row["status"] == "True"
            for row in data["status"]["conditions"]
        ),
        f"Revision not ready: {revision}",
    )
    require(data["status"]["imageDigest"] == digest, f"Wrong digest: {revision}")
    container = data["spec"]["containers"][0]
    if name in (GATEWAY, RAG) and os.environ.get("RELEASE_PROVIDER") == "github-actions":
        verify_bindings(name, container)
        if name == GATEWAY:
            values = [e.get("value") for e in container["env"] if e["name"] == "TRUSTED_PROXY_IPS"]
            require(values == ['["169.254.169.126"]'], "Unexpected trusted ingress")
            modes = [e.get("value") for e in container["env"] if e["name"] == "SCAFFOLD_AGY_DOCS_R2_MODE"]
            require(modes == [docs_r2_mode()], "Unexpected document store mode")
    if name == GATEWAY:
        require(
            container["resources"]["limits"]["memory"] in {"1Gi", "1024Mi"},
            "Unexpected Gateway memory",
        )
    if name == RAG:
        require(
            container["startupProbe"]["httpGet"]["path"] == "/health",
            "RAG HTTP startup probe missing",
        )


def candidate(name: str, image: str, tag: str, previous: str) -> tuple[str, str]:
    require(active(service(name)) == previous, f"Traffic changed: {name}")
    extra: list[str] = []
    if name == RAG:
        extra = [
            "--startup-probe=httpGet.path=/health,httpGet.port=8080,timeoutSeconds=5,"
            "periodSeconds=10,failureThreshold=20"
        ]
    if name == GATEWAY:
        # A complete CAD package can take longer than the default five minutes.
        extra.append("--timeout=900s")
    if name == GATEWAY and os.environ.get("RELEASE_PROVIDER") == "github-actions":
        # Only the direct Cloud Run ingress peer observed on this service.
        extra.append(
            '--update-env-vars=TRUSTED_PROXY_IPS=["169.254.169.126"],'
            f"SCAFFOLD_AGY_DOCS_R2_MODE={docs_r2_mode()}"
        )
    if name in (GATEWAY, RAG) and os.environ.get("RELEASE_PROVIDER") == "github-actions":
        extra.append("--set-secrets=" + ",".join(f"{k}={v}" for k, v in service_bindings(name).items()))
    cloud(
        "run",
        "deploy",
        name,
        f"--image={image}",
        "--no-traffic",
        f"--tag={tag}",
        f"--revision-suffix={tag}",
        *extra,
    )
    result = service(name)
    require(active(result) == previous, f"Canary changed live traffic: {name}")
    (row,) = [v for v in result["status"]["traffic"] if v.get("tag") == tag]
    revision = row["revisionName"]
    require(revision == f"{name}-{tag}" and not row.get("percent"), "Unexpected tag assignment")
    verify_revision(name, revision, image)
    probe(name, row["url"])
    return revision, row["url"]


def traffic(name: str, revision: str) -> None:
    cloud("run", "services", "update-traffic", name, f"--to-revisions={revision}=100")
    require(active(service(name)) == revision, f"Traffic readback failed: {name}")
    print("Serving 100%", revision, flush=True)


def promote(old: dict[str, str], new: dict[str, str], urls: dict[str, str]) -> None:
    attempted: list[str] = []
    try:
        for name in ORDER:
            require(active(service(name)) == old[name], f"Traffic changed: {name}")
            attempted.append(name)
            traffic(name, new[name])
            probe(name, urls[name])
        for name in ORDER:
            require(active(service(name)) == new[name], "Production revision drift")
            probe(name, urls[name])
    except BaseException:
        failed: list[str] = []
        for name in reversed(attempted):
            try:
                serving = active(service(name))
                require(serving in (old[name], new[name]), "Concurrent traffic change")
                if serving == new[name]:
                    traffic(name, old[name])
                probe(name, urls[name])
            except Exception:
                failed.append(name)
        if failed:
            raise RuntimeError(f"Rollback needs attention: {failed}") from None
        print("Rollback verified", old, flush=True)
        raise


def save_state(payload: dict) -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def rollback_from_state() -> None:
    """Revert all promoted services back to pre-deploy baselines (Policy 2A)."""
    require(STATE_FILE.is_file(), f"Missing release state file for rollback: {STATE_FILE}")
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    old: dict[str, str] = state["old"]
    new: dict[str, str] = state["new"]
    urls: dict[str, str] = state["urls"]
    failed: list[str] = []
    print("INITIATING POST-LIVE AUTO-ROLLBACK TO PRE-DEPLOY BASELINES:", old, flush=True)
    for name in reversed(ORDER):
        try:
            serving = active(service(name))
            require(serving in (old[name], new[name]), f"Concurrent traffic change on {name}")
            if serving != old[name]:
                traffic(name, old[name])
            probe(name, urls[name])
        except Exception as exc:
            print(f"ERROR rolling back {name}: {exc}", file=sys.stderr, flush=True)
            failed.append(name)
    if failed:
        raise RuntimeError(f"Post-live rollback failed for: {failed}")
    state["rolled_back"] = True
    save_state(state)
    print("Post-live auto-rollback complete and verified:", old, flush=True)


def retry_context(sha: str, previous: dict[str, str], attempt: int) -> dict:
    """Bind the private checkpoint to the original, unmodified ledger and live baseline."""
    require(agy_test() and os.environ["RELEASE_MODE"] == "deploy", "AGY deploy only")
    evidence = ("full-receipt.json", "master-summary.md", "stage1.exit", "stage2.exit", "stage4.exit")
    return {
        "schema": 1, "stage": "pre_migration", "target": "agy_test",
        "project": PROJECT, "region": REGION, "sha": sha, "old": previous,
        "workflow": os.environ["GITHUB_RUN_ID"], "attempt": attempt,
        "evidence_attempt": os.environ["EVIDENCE_ATTEMPT"],
        "evidence": {name: hashlib.sha256((REPORT / name).read_bytes()).hexdigest() for name in evidence},
    }


def restore_candidate(sha: str, old: dict[str, str]) -> dict[str, str]:
    saved = json.loads((REPORT / "previous-retry.json").read_text(encoding="utf8"))
    refs = saved.pop("images")
    require(saved == retry_context(sha, old, int(os.environ["GITHUB_RUN_ATTEMPT"]) - 1),
            "AGY retry context changed")
    require(set(refs) == {*ORDER, MIGRATE}, "Incomplete candidate")
    for name in (*ORDER, MIGRATE):
        require(re.fullmatch(re.escape(f"{REGISTRY}/{name}") + r"@sha256:[a-f0-9]{64}", refs[name]),
                "Unexpected retry image")
        subprocess.run(["gcloud", "artifacts", "docker", "images", "describe", refs[name],
                        f"--project={PROJECT}", "--quiet"], check=True, timeout=60, stdout=subprocess.DEVNULL)
        (REPORT / f"{name}.digest").write_text(refs[name] + "\n", encoding="utf8")
    return images()


def release(sha: str, build_id: str) -> None:
    gate(sha, build_id)
    provider = os.environ.get("RELEASE_PROVIDER", "cloudbuild").strip().lower()
    clean_id = re.sub(r"[^a-z0-9]", "", build_id.lower())[:8] or "release0"
    tag = f"{'cc' if provider == 'circleci' else 'cb'}-{clean_id}"
    if provider == "github-actions":
        tag = f"gh-{build_id}"
    baseline = {name: service(name) for name in ORDER}
    old = {name: active(value) for name, value in baseline.items()}
    urls = {name: value["status"]["url"] for name, value in baseline.items()}
    require(urls[GATEWAY] == API, "API target differs from deployed service")
    hosted_agy = provider == "github-actions" and agy_test()
    resume = hosted_agy and os.environ["GITHUB_RUN_ATTEMPT"] != os.environ["EVIDENCE_ATTEMPT"]
    refs = restore_candidate(sha, old) if resume else images()
    print("Rollback baseline", json.dumps(old), flush=True)
    try:
        for name in ORDER:
            if name == GATEWAY and hosted_agy:
                # Only liveness on the old database. All checks still run on the candidate.
                agy_gateway_alive(urls[name])
            else:
                probe(name, urls[name])
    except (URLError, TimeoutError, ConnectionError) as exc:
        if hosted_agy and transient_failure(exc):
            record = retry_context(sha, old, int(os.environ["GITHUB_RUN_ATTEMPT"]))
            (REPORT / "retry.json").write_text(json.dumps({**record, "images": refs}), encoding="utf8")
        raise
    if hosted_agy:
        gate(sha, build_id)
    verify_rag_exclusive_iam()
    migrate(baseline[GATEWAY], refs[MIGRATE], tag)
    staged: list[str] = []
    stabilize_seconds = int(os.environ.get("CANARY_STABILIZE_SECONDS", "20"))
    try:
        canaries: dict[str, tuple[str, str]] = {}
        for name in ORDER:
            staged.append(name)
            canaries[name] = candidate(name, refs[name], tag, old[name])
        if stabilize_seconds > 0:
            time.sleep(stabilize_seconds)
        for name, (revision, url) in canaries.items():
            verify_revision(name, revision, refs[name])
            probe(name, url)
            if name == WEB and os.environ.get("RELEASE_PROVIDER") == "github-actions":
                marked = b"<title>[AGY TEST] SCAFFOLD" in fetch(url + "/")
                require(marked == agy_test(), "Website and database target disagree")
        gate(sha, build_id)
        new = {name: item[0] for name, item in canaries.items()}
        save_state(
            {
                "sha": sha,
                "build_id": build_id,
                "old": old,
                "new": new,
                "urls": urls,
                "promoted": False,
            }
        )
        promote(old, new, urls)
        save_state(
            {
                "sha": sha,
                "build_id": build_id,
                "old": old,
                "new": new,
                "urls": urls,
                "promoted": True,
            }
        )
        ingest_rag(urls[GATEWAY])
        print("Release verified", sha, json.dumps(new), flush=True)
    finally:
        for name in staged:
            try:
                if any(r.get("tag") == tag for r in service(name)["status"]["traffic"]):
                    cloud("run", "services", "update-traffic", name, f"--remove-tags={tag}")
            except Exception:
                print("WARN Check temporary tag", name, tag, flush=True)


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "verify-github":
        github_gate(os.environ["SOURCE_SHA"], os.environ["RELEASE_BUILD"], os.environ["RELEASE_MODE"])
        sys.exit(0)
    if action == "rollback":
        rollback_from_state()
        sys.exit(0)
    enabled = os.environ["DEPLOY_PRODUCTION"]
    require(enabled in {"true", "false"}, "Invalid deployment flag")
    if enabled == "true":
        {"gate": gate, "release": release}[action](
            os.environ["SOURCE_SHA"],
            os.environ["RELEASE_BUILD"],
        )
    else:
        print("Verification only, production disabled")
