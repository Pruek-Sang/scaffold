"""GitHub-hosted CI and main-only closure contracts."""
import json
from io import BytesIO
from zipfile import ZipFile

import pytest
import yaml

import full_matrix
import ticket_gate as gate


def workflow():
    return yaml.safe_load((gate.ROOT / gate.WORKFLOW).read_text(encoding="utf8"))


def test_agy_retry_keeps_ledger_and_all_live_checks():
    jobs = workflow()["jobs"]
    ledger = jobs["master-red-ledger"]
    assert ledger["outputs"]["evidence_attempt"] == "${{ steps.evidence.outputs.attempt }}"
    job = jobs["production"]
    assert job["env"]["EVIDENCE_ATTEMPT"] == "${{ needs.master-red-ledger.outputs.evidence_attempt }}"
    downloads = [s["with"]["name"] for s in job["steps"] if "download-artifact" in s.get("uses", "")]
    assert downloads == ["verdict-${{ env.EVIDENCE_ATTEMPT }}", "full-receipt-${{ env.EVIDENCE_ATTEMPT }}"]
    build, = [s for s in job["steps"] if "gateway.sh" in s.get("run", "")]
    assert "env.EVIDENCE_ATTEMPT == github.run_attempt" in build["if"]
    checks = [s for s in job["steps"] if any(f"/l{n}.sh" in s.get("run", "") for n in (1, 2, 3))]
    assert len(checks) == 3 and all("EVIDENCE_ATTEMPT" not in s.get("if", "") for s in checks)
    publish = (gate.ROOT / "scratch/ci/github/publish.sh").read_text()
    assert publish.index("release.py gate") < publish.index("previous-retry.json") < publish.index("docker push")


def test_hosted_push_and_full_contract():
    config = workflow()
    jobs = config["jobs"]
    assert config["permissions"] == {"contents": "read"}
    assert all(job["runs-on"] == "ubuntu-24.04" for job in jobs.values())
    assert set(config[True]) == {"push", "pull_request", "workflow_dispatch"}
    assert config[True]["workflow_dispatch"]["inputs"]["mode"]["default"] == "fast"
    for name in ("backend-lint-and-fast-tests", "gateway-docker-and-ephemeral-audit",
                 "frontend-verify-and-build", "fast-regression", "full-regression"):
        assert jobs[name]["needs"] == "verify-source"
        assert name in jobs["master-red-ledger"]["needs"]
        assert "secrets." not in str(jobs[name])
    for name in ("fast-regression", "full-regression"):
        assert jobs[name]["strategy"]["matrix"]["part"] == list(range(full_matrix.PARTS))
        assert jobs[name]["services"]["postgres"]["env"]["POSTGRES_DB"] == "scaffold_ci"
    assert "if" not in jobs["fast-regression"]
    assert jobs["full-regression"]["if"] == "needs.verify-source.outputs.full == 'true'"
    assert jobs["viewer-evidence"]["needs"] == "fast-regression"
    assert "viewer-evidence" in jobs["master-red-ledger"]["needs"]
    assert "full-regression.result == 'success'" in jobs["master-red-ledger"]["if"]
    old = yaml.safe_load((gate.ROOT / ".circleci/config.yml").read_text(encoding="utf8"))
    assert all(w["when"] is False for w in old["workflows"].values())


def test_matrix_identity_rejects_mixed_attempts_and_local_runner(monkeypatch):
    monkeypatch.setattr(full_matrix, "git", lambda *a: "a" * 40 if a[0] == "rev-parse" else "")
    monkeypatch.setattr(full_matrix, "fingerprint", lambda sha: "b" * 64)
    for key, value in dict(GITHUB_ACTIONS="true", RUNNER_ENVIRONMENT="github-hosted",
                           GITHUB_REPOSITORY=gate.REPO, GITHUB_SHA="a" * 40,
                           GITHUB_RUN_ID="123", GITHUB_RUN_ATTEMPT="1").items():
        monkeypatch.setenv(key, value)
    first = full_matrix.identity()
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    assert full_matrix.identity() != first
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "self-hosted")
    with pytest.raises(ValueError):
        full_matrix.identity()


def test_only_exact_main_dispatch_artifact_can_be_imported(monkeypatch):
    proof = dict(provider="github-actions", repository=gate.REPO, path=gate.WORKFLOW,
                 workflow="123", attempt="2", revision="a" * 40, source_sha256="b" * 64,
                 inventory="c" * 64, groups=[dict(full=600, round=15)] * 4,
                 fast_groups=[dict(fast=80)] * 4,
                 counts=dict(fast=320, full=2400, round=60, smoke=18, vitest=255,
                             regressions=0, round_failures=0))
    gate.validate_hosted(proof, proof["revision"], proof["source_sha256"])
    run = dict(head_sha=proof["revision"], run_attempt=2, head_branch="main",
               head_repository=dict(full_name=gate.REPO), path=gate.WORKFLOW,
               event="workflow_dispatch", conclusion="success")
    jobs = [dict(name=k, conclusion="success") for k in (
        "verify-source", "backend-lint-and-fast-tests", "frontend-verify-and-build",
        "gateway-docker-and-ephemeral-audit", "viewer-evidence", "room-swap-journey", "web-documents", "master-red-ledger",
        "web-limits (hip right)", "web-limits (muji right)", "web-limits (hip left)",
        *(f"{t}-regression ({i})" for t in ("fast", "full") for i in range(4)))]
    archive = BytesIO()
    with ZipFile(archive, "w") as z:
        z.writestr("full-receipt.json", json.dumps(proof))

    def reply(command):
        url = command[-1]
        if url.endswith("artifacts/44/zip"):
            return archive.getvalue()
        if "artifacts?" in url:
            return json.dumps(dict(artifacts=[dict(id=44, name="full-receipt-2", expired=False)]))
        if "attempts/2/jobs?" in url:
            return json.dumps(dict(total_count=len(jobs), jobs=jobs))
        assert url.endswith("runs/123")
        return json.dumps(run)

    monkeypatch.setattr(gate.subprocess, "check_output", reply)
    gate.verify_remote_receipt(proof, proof["revision"])
    for key, value in (("head_branch", "other"), ("head_sha", "d" * 40),
                       ("event", "pull_request"), ("run_attempt", 1), ("conclusion", "failure")):
        with monkeypatch.context() as ctx:
            ctx.setitem(run, key, value)
            with pytest.raises(RuntimeError):
                gate.verify_remote_receipt(proof, proof["revision"])
    with pytest.raises(RuntimeError, match="differs"):
        gate.verify_remote_receipt({**proof, "inventory": "f" * 64}, proof["revision"])
    jobs.pop()
    with pytest.raises(RuntimeError, match="Missing"):
        gate.verify_remote_receipt(proof, proof["revision"])


WORKER_PUSH = (
    "github.event_name == 'push' && "
    "(startsWith(github.ref, 'refs/heads/worker/claude/') || "
    "startsWith(github.ref, 'refs/heads/worker/agy/') || "
    "startsWith(github.ref, 'refs/heads/worker/codex/'))"
)


def test_worker_routes_are_disjoint_from_integration():
    config = workflow()
    jobs = config["jobs"]
    scoped = jobs["worker-scoped"]
    assert scoped["if"] == WORKER_PUSH
    assert f"({WORKER_PUSH} && 'worker')" in config["run-name"]
    assert jobs["verify-source"]["if"] == f"inputs.mode != 'probe' && !({WORKER_PUSH})"
    assert config[True]["push"] == {"branches-ignore": ["codex/phase28-engineer-ready-cad"]}
    assert config[True]["pull_request"] == {"branches": ["main"]}
    assert "worker-scoped" not in jobs["master-red-ledger"]["needs"]
    assert "needs.verify-source.result == 'success'" in jobs["master-red-ledger"]["if"]
    assert not scoped.get("continue-on-error") and not scoped.get("needs")
    assert "worker.py" in str(scoped["steps"])
    assert "full-receipt" not in str(scoped)
    assert "ticket_gate.py push" not in str(scoped)


def test_only_explicit_production_dispatch_may_use_secrets():
    config = workflow()
    jobs = config["jobs"]
    assert set(config[True]["workflow_dispatch"]["inputs"]["mode"]["options"]) == {"fast", "full", "probe", "live", "deploy", "preview"}
    assert jobs["verify-source"]["if"] == f"inputs.mode != 'probe' && !({WORKER_PUSH})"
    assert "inputs.mode == 'probe'" in jobs["public-health"]["if"]
    assert "production" not in jobs["public-health"].get("environment", "")
    for name, job in jobs.items():
        if name not in {"production", "agy-preview"}:
            assert "secrets." not in str(job) and "environment" not in job
    preview = jobs["agy-preview"]
    assert preview["environment"] == "production"
    assert set(preview["needs"]) == {"verify-source", "frontend-verify-and-build",
                                     "backend-lint-and-fast-tests", "gateway-docker-and-ephemeral-audit"}
    assert preview["env"]["DEPLOY_PRODUCTION"] == "false"
    for guard in ("inputs.mode == 'preview'", "inputs.agy_test && inputs.confirm_production",
                  "github.ref == 'refs/heads/main'", "github.event_name == 'workflow_dispatch'",
                  "github.repository == 'Pruek-Sang/scaffold'", "needs.verify-source.outputs.full == 'true'"):
        assert guard in preview["if"]
    assert "full|live|deploy|preview)" in str(jobs["verify-source"]["steps"])
    assert "secrets." not in str(preview["steps"][:-1])
    assert "publish.sh" not in str(preview)
    assert "SMOKE_SEED_PASSWORD" not in str(preview)
    job = jobs["production"]
    assert job["environment"] == "production" and job["needs"] == "master-red-ledger"
    for condition in ("github.event_name == 'workflow_dispatch'", "github.ref == 'refs/heads/main'",
                      "needs.master-red-ledger.result == 'success'",
                      "(inputs.mode == 'deploy' || inputs.mode == 'live')"):
        assert condition in job["if"]
    publish, = [step for step in job["steps"] if step.get("id") == "publish"]
    assert publish["if"] == "inputs.mode == 'deploy'"
    assert "upload-artifact" not in str(job)
    assert "pull_request_target" not in config[True]
    assert "gcloud builds" not in str(config)
    assert all("persist-credentials" in step["with"] and not step["with"]["persist-credentials"]
               for job in jobs.values() for step in job["steps"] if step.get("uses", "").startswith("actions/checkout"))


def test_live_policy_and_incomplete_evidence(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(gate.ROOT / "scratch" / "ci" / "github"))
    import live_result as live

    for track, names in live.TRACKS.items():
        folder = tmp_path / track.lower()
        folder.mkdir()
        (folder / f"onprod_{track}.exit").write_text("0")
        assert live.passed(track, tmp_path) == 0
        for name in names:
            (folder / name).write_text("<testsuite><testcase/></testsuite>")
        assert live.passed(track, tmp_path) == len(names)
        for bad in ("", "<testsuite/>", "<testcase><skipped/></testcase>", "<testcase><failure/></testcase>"):
            (folder / names[0]).write_text(bad)
            assert live.passed(track, tmp_path) == 0
    counts = {"L1": 9, "L2": 92, "L3": 5}
    assert live.decide("live", False, False, counts) == (True, False)
    assert live.decide("deploy", True, True, counts) == (True, False)
    assert live.decide("deploy", True, False, counts) == (False, True)
    assert live.decide("deploy", False, False, counts) == (False, False)
    # A short release check still fails when one of its own checks goes missing.
    short = dict(live.MINIMUM)
    assert live.decide("deploy", True, True, short) == (True, False)
    for track in short:
        assert live.decide("deploy", True, True, {**short, track: short[track] - 1}) == (False, False)
    for track in counts:
        bad_counts = {**counts, track: 0}
        assert live.decide("deploy", True, True, bad_counts) == (False, track != "L3")
        assert live.decide("live", False, False, bad_counts) == (False, False)


def test_github_release_refuses_stale_main_or_ambiguous_evidence(monkeypatch, tmp_path):
    from src.deploy.cloudbuild import release

    env = dict(RELEASE_MODE="deploy", RELEASE_PROVIDER="github-actions", GITHUB_ACTIONS="true",
               RUNNER_ENVIRONMENT="github-hosted", GITHUB_EVENT_NAME="workflow_dispatch",
               GITHUB_REF="refs/heads/main", GITHUB_REPOSITORY=gate.REPO,
               GITHUB_WORKFLOW_REF=f"{gate.REPO}/{gate.WORKFLOW}@refs/heads/main",
               GITHUB_SHA="a" * 40, WEB_API_BASE_URL=release.API, DEPLOY_PRODUCTION="true",
               PUBLISH_VERIFIED_IMAGES="true", GITHUB_RUN_ID="123", GITHUB_RUN_ATTEMPT="2")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(release, "REPORT", tmp_path)
    monkeypatch.setattr(gate, "git", lambda *a: env["GITHUB_SHA"] if a[0] == "rev-parse"
                        else env["GITHUB_SHA"] + "\trefs/heads/main")
    monkeypatch.setattr(gate, "fingerprint", lambda sha: "b" * 64)
    for number in (1, 2, 4):
        (tmp_path / f"stage{number}.exit").write_text("0")
    (tmp_path / "master-summary.md").write_text("summary")
    proof = dict(provider="github-actions", repository=gate.REPO, path=gate.WORKFLOW,
                 workflow="123", attempt="2", revision=env["GITHUB_SHA"], source_sha256="b" * 64,
                 inventory="c" * 64, groups=[dict(full=600, round=15)] * 4,
                 fast_groups=[dict(fast=80)] * 4,
                 counts=dict(fast=320, full=2400, round=60, smoke=18, vitest=255,
                             regressions=0, round_failures=0))
    receipt = tmp_path / "full-receipt.json"
    receipt.write_text(json.dumps(proof))
    release.gate(env["GITHUB_SHA"], "123-2")
    for key, value in (("GITHUB_EVENT_NAME", "push"), ("GITHUB_REF", "refs/heads/other"),
                       ("RELEASE_MODE", "live"), ("RUNNER_ENVIRONMENT", "self-hosted"),
                       ("GITHUB_RUN_ATTEMPT", "3")):
        with monkeypatch.context() as ctx:
            ctx.setenv(key, value)
            with pytest.raises(RuntimeError):
                release.gate(env["GITHUB_SHA"], "123-2")
    with monkeypatch.context() as ctx:
        ctx.setattr(gate, "git", lambda *a: env["GITHUB_SHA"] if a[0] == "rev-parse" else "new")
        with pytest.raises(RuntimeError, match="main has moved"):
            release.gate(env["GITHUB_SHA"], "123-2")
    receipt.write_text(json.dumps({**proof, "attempt": "1"}))
    with pytest.raises(RuntimeError, match="another run"):
        release.gate(env["GITHUB_SHA"], "123-2")


def test_migration_receives_distinct_verifiers_only(monkeypatch):
    import secrets
    from argon2 import PasswordHasher
    from src.deploy.cloudbuild import release
    from src.database.seeds import seed_e2e_test_accounts as seed

    monkeypatch.setenv("RELEASE_PROVIDER", "github-actions")
    primary, secondary = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    monkeypatch.setenv("SMOKE_SEED_PASSWORD", primary)
    monkeypatch.setenv("SMOKE_ISOLATION_PASSWORD", primary)
    with pytest.raises(RuntimeError):
        release.migration_env()
    monkeypatch.setenv("SMOKE_ISOLATION_PASSWORD", secondary)
    args = release.migration_env()
    assert primary not in args and secondary not in args
    for pair in args.split("=", 1)[1].split(","):
        monkeypatch.setenv(*pair.split("=", 1))
    assert PasswordHasher().verify(seed._password_hash("e2e-live"), primary)
    assert PasswordHasher().verify(seed._password_hash("e2e-isolation"), secondary)
    monkeypatch.delenv("SCAFFOLD_LIVE_HASH_B64")
    monkeypatch.setenv("PGSSLMODE", "require")
    with pytest.raises(RuntimeError):
        seed._password_hash("e2e-live")


@pytest.fixture
def viewer_package(tmp_path):
    """A complete synthetic evidence package. Every case below breaks one thing in it."""
    from hashlib import sha256

    import viewer_evidence as viewer

    stamp = {"source": "a" * 40, "workflow": "123", "attempt": "1"}
    tested, images = tmp_path / "tested", tmp_path / "images"
    (tested / "0").mkdir(parents=True)
    images.mkdir()
    for family in viewer.FAMILIES:
        for hand in viewer.HANDS:
            for version, pattern in viewer.VERSIONS.items():
                case = pattern.format(family, hand)
                owner = {**stamp, "project": f"p-{family}-{hand}", "spec": "s-" + case, "run": "r-" + case}
                shots = {}
                for name in viewer.required_shots(case):
                    content = f"{case}-{name}".encode()
                    (images / f"{case}-{name}.png").write_bytes(content)
                    shots[name] = sha256(content).hexdigest()
                (tested / "0" / f"consistency-{case}.json").write_text(json.dumps(owner), encoding="utf8")
                (images / f"{case}.json").write_text(json.dumps({**owner, "shots": shots}), encoding="utf8")
    return lambda: {case: rows for case, rows in viewer.check(tested, images, stamp).items() if rows}, images


def test_complete_viewer_package_is_accepted(viewer_package):
    import viewer_evidence as viewer

    check, _ = viewer_package
    assert check() == {}
    scene = {"element_ranges": {"rain": [
        {"id": f"{p}:outlet-{p}", "category": "rain_pit"} for p in ("main", "carport")
    ]}}
    reports = {p: {"passes": True, "missing": {}, "shortfalls": {}, "receiver_schedule": [{
        "receiver_ref": f"outlet-{p}", "status": "OK", "design_flow_lpm": 25,
        "capacity_lpm": 25, "capacity_ref": "fixture-25",
    }]} for p in ("main", "carport")}
    rain = {"run": "r", "by_plane": reports}
    assert not viewer.drainage_findings("r", rain, scene)
    assert viewer.drainage_findings("foreign", rain, scene)
    assert viewer.drainage_findings("r", dict(rain, by_plane={"main": reports["main"]}), scene)
    rows = reports["carport"]["receiver_schedule"]
    rows.append(dict(rows[0]))
    assert viewer.drainage_findings("r", rain, scene)
    rows.pop()
    for change in (dict(capacity_lpm=24.999), dict(capacity_lpm=None), dict(capacity_ref=""), dict(status="UNRATED")):
        original = rows[0]
        rows[0] = dict(original, **change)
        assert viewer.drainage_findings("r", rain, scene)
        rows[0] = original


def test_viewer_image_from_another_project_is_rejected(viewer_package):
    check, images = viewer_package
    first, second = images / "muji-left-front.png", images / "muji-right-front.png"
    content = first.read_bytes()
    first.write_bytes(second.read_bytes())
    second.write_bytes(content)
    assert check().keys() == {"muji-left", "muji-right"}


def test_viewer_run_borrowed_from_another_version_is_rejected(viewer_package):
    check, images = viewer_package
    path = images / "mujiswap-left.json"
    shown = json.loads(path.read_text(encoding="utf8"))
    path.write_text(json.dumps({**shown, "run": "r-muji-left"}), encoding="utf8")
    problems = check()
    assert problems.keys() == {"mujiswap-left"} and "run" in problems["mujiswap-left"][0]


def test_missing_swap_back_images_are_rejected(viewer_package):
    check, images = viewer_package
    for path in images.glob("mujiback-right*"):
        path.unlink()
    assert check().keys() == {"mujiback-right"}


@pytest.mark.parametrize("case, removed", [("muji-left", "rearLeft"), ("hipback-right", "plan-2d-floor-2")])
def test_missing_view_cannot_be_replaced_with_an_extra_thumbnail(viewer_package, case, removed):
    check, images = viewer_package
    path = images / f"{case}.json"
    record = json.loads(path.read_text(encoding="utf8"))
    record["shots"]["thumbnail"] = record["shots"].pop(removed)
    (images / f"{case}-{removed}.png").rename(images / f"{case}-thumbnail.png")
    path.write_text(json.dumps(record), encoding="utf8")
    assert check().keys() == {case}
