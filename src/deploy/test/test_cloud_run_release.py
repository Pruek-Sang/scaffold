"""Offline failure-injection tests for src/deploy/cloudbuild/release.py."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

spec = importlib.util.spec_from_file_location(
    "cloud_run_release",
    Path(__file__).resolve().parents[1] / "cloudbuild/release.py",
)
assert spec is not None and spec.loader is not None
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
SHA = "a" * 40


def green_fast() -> dict:
    return {
        "id": "fast",
        "buildTriggerId": r.FAST,
        "status": "SUCCESS",
        "source": {"gitSource": {"revision": SHA}},
        "substitutions": {"BRANCH_NAME": "main", "COMMIT_SHA": SHA, "_MAX_SKIPPED": "0"},
        "steps": [{"id": name, "status": "SUCCESS"} for name in sorted(r.FAST_STEPS)],
    }


def green_full() -> dict:
    return {
        "id": "full-build-1",
        "buildTriggerId": r.FULL,
        "status": "WORKING",
        "substitutions": {
            "BRANCH_NAME": "main",
            "COMMIT_SHA": SHA,
            "_WEB_API_BASE_URL": r.API,
            "_EVIDENCE_BUCKET": f"scaffold-cd-evidence-{r.PROJECT}",
            "_PUBLISH_VERIFIED_IMAGES": "true",
            "_DEPLOY_PRODUCTION": "true",
            "_REQUIRE_SEPARATE_FAST_BUILD": "false",
        },
        "steps": [
            {"id": name, "status": "SUCCESS"}
            for name in sorted(r.REQUIRED_PRE_DEPLOY_STEPS)
        ],
    }


def test_exact_green_main() -> None:
    r.check_fast(green_fast(), SHA)


def test_self_contained_main_gate_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REQUIRE_SEPARATE_FAST_BUILD", raising=False)
    monkeypatch.setattr(r, "cloud", Mock(return_value=green_full()))
    r.gate(SHA, "full-build-1")


def test_self_contained_gate_rejects_missing_or_failed_predeploy_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken = green_full()
    broken["steps"][0]["status"] = "FAILURE"
    monkeypatch.setattr(r, "cloud", Mock(return_value=broken))
    with pytest.raises(RuntimeError, match="not cleanly green"):
        r.gate(SHA, "full-build-1")


@pytest.mark.parametrize("case", ["stale", "mirror", "failed", "partial", "bypass", "skips", "trigger"])
def test_reject_wrong_ci(case: str) -> None:
    build = green_fast()
    if case == "stale":
        build["source"]["gitSource"]["revision"] = "b" * 40
    elif case == "mirror":
        build["substitutions"]["BRANCH_NAME"] = "codex/other"
    elif case == "failed":
        build["status"] = "FAILURE"
    elif case == "partial":
        build["steps"].pop()
    elif case == "bypass":
        build["steps"][0]["allowFailure"] = True
    elif case == "skips":
        build["substitutions"]["_MAX_SKIPPED"] = "1"
    else:
        build["buildTriggerId"] = "other"
    with pytest.raises(RuntimeError):
        r.check_fast(build, SHA)


def resource(revision: str) -> dict:
    return {"status": {"url": r.API, "traffic": [{"revisionName": revision, "percent": 100}]}}


def test_agy_cold_gateway_uses_bounded_retries(monkeypatch):
    fetch = Mock(side_effect=[TimeoutError(), r.HTTPError(r.API, 503, "", {}, None), b'{"status":"alive"}'])
    pause = Mock()
    monkeypatch.setattr(r, "fetch", fetch)
    monkeypatch.setattr(r.time, "sleep", pause)
    r.agy_gateway_alive(r.API)
    assert [call.args for call in pause.call_args_list] == [(4,), (8,)]
    assert len(fetch.call_args_list) == 3
    for call in fetch.call_args_list:
        assert call.args == (r.API + "/health",) and call.kwargs == {"timeout": 60}


@pytest.mark.parametrize("bad", [b'{"status":"offline"}', b"{", r.HTTPError(r.API, 403, "", {}, None)])
def test_agy_does_not_retry_bad_payload_or_access(monkeypatch, bad):
    fetch = Mock(side_effect=[bad])
    monkeypatch.setattr(r, "fetch", fetch)
    with pytest.raises((RuntimeError, ValueError, r.HTTPError)):
        r.agy_gateway_alive(r.API)
    assert fetch.call_count == 1


@pytest.fixture
def agy_attempt(tmp_path, monkeypatch):
    for key, value in {
        "RELEASE_PROVIDER": "github-actions", "RELEASE_MODE": "deploy", "AGY_TEST": "true",
        "DEPLOY_PRODUCTION": "true", "GITHUB_RUN_ID": "555", "GITHUB_RUN_ATTEMPT": "1",
        "EVIDENCE_ATTEMPT": "1",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(r, "REPORT", tmp_path)
    for name in ("full-receipt.json", "master-summary.md", "stage1.exit", "stage2.exit", "stage4.exit"):
        (tmp_path / name).write_text("0")
    for name in (*r.ORDER, r.MIGRATE):
        (tmp_path / f"{name}.digest").write_text(f"{r.REGISTRY}/{name}@sha256:" + "b" * 64)
    monkeypatch.setattr(r, "service", lambda name: resource(name + "-old"))
    monkeypatch.setattr(r, "gate", Mock())
    monkeypatch.setattr(r, "probe", Mock())
    monkeypatch.setattr(r, "verify_rag_exclusive_iam", Mock())
    monkeypatch.setattr(r, "migrate", Mock(side_effect=TimeoutError("during migration")))
    monkeypatch.setattr(r, "fetch", Mock(side_effect=TimeoutError("cold gateway")))
    monkeypatch.setattr(r.time, "sleep", Mock())
    monkeypatch.setattr(r.subprocess, "run", Mock())
    return tmp_path


@pytest.mark.parametrize("fault", ["none", "sha", "traffic", "receipt", "target", "attempt", "workflow", "image"])
def test_failed_job_reuses_only_exact_pre_migration_candidate(agy_attempt, monkeypatch, fault):
    with pytest.raises(TimeoutError, match="cold gateway"):
        r.release(SHA, "555-1")
    assert r.fetch.call_count == 3
    r.migrate.assert_not_called()
    record = agy_attempt / "retry.json"
    previous = agy_attempt / "previous-retry.json"
    record.rename(previous)
    original = r.images()
    for p in agy_attempt.glob("*.digest"):
        p.unlink()
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    monkeypatch.setattr(r, "fetch", Mock(return_value=b'{"status":"alive"}'))
    if fault == "none":
        with pytest.raises(TimeoutError, match="during migration"):
            r.release(SHA, "555-2")
        assert r.images() == original and r.subprocess.run.call_count == 4
        r.migrate.assert_called_once()
        assert not record.exists()
        return
    bad = json.loads(previous.read_text())
    if fault == "receipt":
        (agy_attempt / "full-receipt.json").write_text("other")
    elif fault == "traffic":
        monkeypatch.setattr(r, "service", lambda name: resource("other"))
    elif fault == "image":
        bad["images"][r.RAG] = original[r.GATEWAY]
    else:
        bad[fault] = "other"
    previous.write_text(json.dumps(bad))
    with pytest.raises(RuntimeError):
        r.release(SHA, "555-2")
    r.migrate.assert_not_called()
    assert not record.exists()


def test_reject_split_traffic() -> None:
    data = resource("old")
    data["status"]["traffic"][0]["percent"] = 90
    data["status"]["traffic"].append({"revisionName": "other", "percent": 10})
    with pytest.raises(RuntimeError):
        r.active(data)


@pytest.mark.parametrize("failure", ["gate", "iam", "migration", "canary", "drift"])
def test_no_traffic_before_verified(monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    gate = Mock()
    iam = Mock()
    migration = Mock()
    rollout = Mock()
    ingest = Mock()
    canary = Mock(return_value=("new", r.API))
    failing = RuntimeError("injected")
    if failure == "gate":
        gate.side_effect = failing
    if failure == "iam":
        iam.side_effect = failing
    if failure == "migration":
        migration.side_effect = failing
    if failure == "canary":
        canary.side_effect = failing
    if failure == "drift":
        gate.side_effect = [None, failing]
    monkeypatch.setattr(r, "service", lambda name: resource("old"))
    monkeypatch.setattr(r, "images", lambda: dict.fromkeys((*r.ORDER, r.MIGRATE), "digest"))
    monkeypatch.setattr(r, "gate", gate)
    monkeypatch.setattr(r, "verify_rag_exclusive_iam", iam)
    monkeypatch.setattr(r, "migrate", migration)
    monkeypatch.setattr(r, "candidate", canary)
    monkeypatch.setattr(r, "verify_revision", Mock())
    monkeypatch.setattr(r, "probe", Mock())
    monkeypatch.setattr(r, "promote", rollout)
    monkeypatch.setattr(r, "ingest_rag", ingest)
    monkeypatch.setattr(r, "save_state", Mock())
    monkeypatch.setattr(r.time, "sleep", Mock())
    with pytest.raises(RuntimeError, match="injected"):
        r.release(SHA, "abcdef01")
    rollout.assert_not_called()
    ingest.assert_not_called()
    if failure == "gate":
        iam.assert_not_called()
        migration.assert_not_called()
    if failure in {"gate", "iam", "migration"}:
        canary.assert_not_called()


@pytest.mark.parametrize("failure", [None, "switch", "readback", "smoke"])
def test_promote_and_reverse_rollback(monkeypatch: pytest.MonkeyPatch, failure: str | None) -> None:
    old = {name: name + "-old" for name in r.ORDER}
    new = {name: name + "-new" for name in r.ORDER}
    state = old.copy()
    calls: list[tuple[str, str]] = []

    def switch(name: str, rev: str) -> None:
        calls.append((name, rev))
        if failure == "switch" and rev == new[r.WEB]:
            raise RuntimeError("switch")
        state[name] = rev
        if failure == "readback" and rev == new[r.WEB]:
            raise RuntimeError("readback")

    def smoke(name: str, url: str) -> None:
        if failure == "smoke" and name == r.WEB and state[name] == new[name]:
            raise RuntimeError("smoke")

    monkeypatch.setattr(r, "traffic", switch)
    monkeypatch.setattr(r, "service", lambda name: resource(state[name]))
    monkeypatch.setattr(r, "probe", smoke)
    if failure:
        with pytest.raises(RuntimeError, match=failure):
            r.promote(old, new, old)
        assert state == old
        assert calls[-2:] == [(r.GATEWAY, old[r.GATEWAY]), (r.RAG, old[r.RAG])]
    else:
        r.promote(old, new, old)
        assert state == new and calls == list(new.items())


def test_post_live_rollback_from_state_reverts_in_reverse_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    old = {name: name + "-old" for name in r.ORDER}
    new = {name: name + "-new" for name in r.ORDER}
    urls = {name: r.API for name in r.ORDER}
    state_file = tmp_path / "release-state.json"
    state_file.write_text(
        json.dumps({"sha": SHA, "build_id": "b1", "old": old, "new": new, "urls": urls}),
        encoding="utf-8",
    )
    current = new.copy()
    calls: list[tuple[str, str]] = []

    def switch(name: str, rev: str) -> None:
        calls.append((name, rev))
        current[name] = rev

    monkeypatch.setattr(r, "REPORT", tmp_path)
    monkeypatch.setattr(r, "STATE_FILE", state_file)
    monkeypatch.setattr(r, "traffic", switch)
    monkeypatch.setattr(r, "service", lambda name: resource(current[name]))
    monkeypatch.setattr(r, "probe", Mock())

    r.rollback_from_state()
    assert current == old
    assert calls == [(r.WEB, old[r.WEB]), (r.GATEWAY, old[r.GATEWAY]), (r.RAG, old[r.RAG])]
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["rolled_back"] is True


def test_bad_migration_receipt(monkeypatch: pytest.MonkeyPatch) -> None:
    gateway = {
        "spec": {
            "template": {
                "spec": {
                    "serviceAccountName": f"scaffold-gateway-sa@{r.PROJECT}.iam.gserviceaccount.com",
                    "containers": [
                        {
                            "env": [
                                {
                                    "name": "DATABASE_URL",
                                    "valueFrom": {
                                        "secretKeyRef": {"name": "database", "key": "latest"}
                                    },
                                }
                            ]
                        }
                    ],
                }
            }
        }
    }
    cli = Mock(side_effect=[{}, [{"status": {"failedCount": 1}}]])
    monkeypatch.setattr(r, "cloud", cli)
    with pytest.raises(RuntimeError, match="Migration"):
        r.migrate(gateway, "digest", "test")
    deploy_args = cli.call_args_list[0].args
    assert deploy_args[:4] == ("run", "jobs", "deploy", r.MIGRATE)
    assert "--set-secrets=DATABASE_URL=database:latest" in deploy_args
    assert "--set-env-vars=SCAFFOLD_PREPARE_LIVE_TEST=true" in deploy_args


def test_gate_retries_transient_queued_metadata_and_fails_immediately_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lagging = green_full()
    lagging["steps"] = [
        {"id": step_id, "status": "QUEUED" if step_id == "master-red-ledger" else "SUCCESS"}
        for step_id in sorted(r.REQUIRED_PRE_DEPLOY_STEPS)
    ]
    settled = green_full()
    cli = Mock(side_effect=[lagging, settled])
    monkeypatch.setattr(r, "cloud", cli)
    monkeypatch.setattr(r.time, "sleep", lambda _: None)
    r.gate(SHA, "rel")
    assert cli.call_count == 2

    failed = green_full()
    failed["steps"] = [
        {"id": step_id, "status": "FAILURE" if step_id == "master-red-ledger" else "SUCCESS"}
        for step_id in sorted(r.REQUIRED_PRE_DEPLOY_STEPS)
    ]
    cli_fail = Mock(return_value=failed)
    monkeypatch.setattr(r, "cloud", cli_fail)
    with pytest.raises(RuntimeError, match="master-red-ledger"):
        r.gate(SHA, "rel")
    assert cli_fail.call_count == 1


def test_circleci_release_gate_requires_exact_main_sha_and_zero_receipts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(r, "REPORT", tmp_path)
    monkeypatch.setenv("RELEASE_PROVIDER", "circleci")
    monkeypatch.setenv("CIRCLECI", "true")
    monkeypatch.setenv("CIRCLE_BRANCH", "main")
    monkeypatch.setenv("CIRCLE_SHA1", SHA)
    monkeypatch.setenv("CIRCLE_PROJECT_USERNAME", "Pruek-Sang")
    monkeypatch.setenv("CIRCLE_PROJECT_REPONAME", "scaffold")
    monkeypatch.setenv("WEB_API_BASE_URL", r.API)
    monkeypatch.setenv("PUBLISH_VERIFIED_IMAGES", "true")
    monkeypatch.setenv("DEPLOY_PRODUCTION", "true")

    # Missing receipts must fail closed
    with pytest.raises(RuntimeError, match="pre-deploy receipt missing"):
        r.gate(SHA, "5fdec17b-bcf9-49f4-ae68-39bd6e44521e")

    for name in ("stage1.exit", "stage2.exit", "stage4.exit"):
        (tmp_path / name).write_text("0\n", encoding="utf-8")
    (tmp_path / "master-summary.md").write_text("# PASS\n", encoding="utf-8")

    # Valid CircleCI gate passes without calling Cloud Build builds describe
    cli = Mock(side_effect=AssertionError("gcloud builds describe must not run for circleci gate"))
    monkeypatch.setattr(r, "cloud", cli)
    r.gate(SHA, "5fdec17b-bcf9-49f4-ae68-39bd6e44521e")

    # Non-zero receipt must fail closed
    (tmp_path / "stage4.exit").write_text("1\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="stage4.exit"):
        r.gate(SHA, "5fdec17b-bcf9-49f4-ae68-39bd6e44521e")

    # Non-main branch must fail closed
    (tmp_path / "stage4.exit").write_text("0\n", encoding="utf-8")
    monkeypatch.setenv("CIRCLE_BRANCH", "feature/test")
    with pytest.raises(RuntimeError, match="main branch"):
        r.gate(SHA, "5fdec17b-bcf9-49f4-ae68-39bd6e44521e")


def test_agy_requires_deploy_and_rejects_mixed_bindings(monkeypatch):
    monkeypatch.setenv("AGY_TEST", "true")
    monkeypatch.setenv("RELEASE_PROVIDER", "github-actions")
    monkeypatch.setenv("RELEASE_MODE", "live")
    monkeypatch.setenv("DEPLOY_PRODUCTION", "false")
    with pytest.raises(RuntimeError):
        r.agy_test()
    monkeypatch.setenv("RELEASE_MODE", "deploy")
    monkeypatch.setenv("DEPLOY_PRODUCTION", "true")
    target = {"DATABASE_URL": "scaffold-agy-database-url:2", "SECRET_KEY": "scaffold-agy-secret-key:1"}
    assert r.bindings(r.GATEWAY) == r.bindings(r.RAG) == target

    def container(mapping):
        return {"env": [
            {"name": k, "valueFrom": {"secretKeyRef": {"name": v.split(":")[0], "key": v.split(":")[1]}}}
            for k, v in mapping.items()
        ]}

    r.verify_bindings(r.GATEWAY, container(target))
    for key, bad in (("DATABASE_URL", "scaffold-agy-database-url:1"),
                     ("DATABASE_URL", "scaffold-agy-database-url:latest"),
                     ("DATABASE_URL", "scaffold-database-url:1"), ("SECRET_KEY", "scaffold-secret-key:1"),
                     ("REDIS_URL", "scaffold-redis-url:latest")):
        with pytest.raises(RuntimeError):
            r.verify_bindings(r.GATEWAY, container({**target, key: bad}))
    monkeypatch.setenv("AGY_TEST", "false")
    with pytest.raises(RuntimeError):
        r.verify_bindings(r.RAG, container(target))
    assert r.bindings(r.GATEWAY)["DATABASE_URL"] == "scaffold-database-url:1"


def test_3d_binding_requires_explicit_version_on_isolated_gateway(monkeypatch):
    monkeypatch.setenv("AGY_TEST", "true")
    monkeypatch.setenv("RELEASE_PROVIDER", "github-actions")
    monkeypatch.setenv("RELEASE_MODE", "deploy")
    monkeypatch.setenv("DEPLOY_PRODUCTION", "true")
    key = "SCAFFOLD_AGY_SCENE_R2"
    monkeypatch.delenv("AGY_R2_SECRET_VERSION", raising=False)
    assert key not in r.service_bindings(r.GATEWAY)
    monkeypatch.setenv("AGY_R2_SECRET_VERSION", "latest")
    with pytest.raises(RuntimeError):
        r.service_bindings(r.GATEWAY)
    monkeypatch.setenv("AGY_R2_SECRET_VERSION", "2")
    assert r.service_bindings(r.GATEWAY)[key] == "scaffold-agy-scene-r2:2"
    assert all(key not in r.service_bindings(name) for name in (r.RAG, r.WEB))
    assert key not in r.bindings(r.GATEWAY)
    monkeypatch.setenv("AGY_TEST", "false")
    assert key not in r.service_bindings(r.GATEWAY)


def test_docs_r2_binding_requires_explicit_version_on_isolated_gateway(monkeypatch):
    monkeypatch.setenv("AGY_TEST", "true")
    monkeypatch.setenv("RELEASE_PROVIDER", "github-actions")
    monkeypatch.setenv("RELEASE_MODE", "deploy")
    monkeypatch.setenv("DEPLOY_PRODUCTION", "true")
    key = "SCAFFOLD_AGY_DOCS_R2"
    monkeypatch.delenv("AGY_DOCS_R2_SECRET_VERSION", raising=False)
    assert key not in r.service_bindings(r.GATEWAY)
    monkeypatch.setenv("AGY_DOCS_R2_SECRET_VERSION", "latest")
    with pytest.raises(RuntimeError):
        r.service_bindings(r.GATEWAY)
    monkeypatch.setenv("AGY_DOCS_R2_SECRET_VERSION", "1")
    assert r.service_bindings(r.GATEWAY)[key] == "scaffold-agy-docs-r2:1"
    assert all(key not in r.service_bindings(name) for name in (r.RAG, r.WEB))
    assert key not in r.bindings(r.GATEWAY)
    monkeypatch.setenv("AGY_TEST", "false")
    assert key not in r.service_bindings(r.GATEWAY)


def test_docs_r2_mode_reaches_only_the_bound_gateway(monkeypatch):
    for key, value in {"AGY_TEST": "true", "RELEASE_PROVIDER": "github-actions",
                       "RELEASE_MODE": "deploy", "DEPLOY_PRODUCTION": "true",
                       "AGY_DOCS_R2_SECRET_VERSION": "1"}.items():
        monkeypatch.setenv(key, value)
    # An unset Actions variable arrives as an empty string.
    monkeypatch.setenv("AGY_DOCS_R2_MODE", "")
    assert r.docs_r2_mode() == "dual"
    monkeypatch.setenv("AGY_DOCS_R2_MODE", "r2_primary")
    assert r.docs_r2_mode() == "r2_primary"
    monkeypatch.setenv("AGY_DOCS_R2_SECRET_VERSION", "")
    assert r.docs_r2_mode() == "read_only"
    monkeypatch.setenv("AGY_DOCS_R2_SECRET_VERSION", "1")
    monkeypatch.setenv("AGY_TEST", "false")
    assert r.docs_r2_mode() == "read_only"
    monkeypatch.setenv("AGY_TEST", "true")
    monkeypatch.setenv("AGY_DOCS_R2_MODE", "primary")
    with pytest.raises(RuntimeError):
        r.docs_r2_mode()

    monkeypatch.setenv("AGY_DOCS_R2_MODE", "dual")
    calls = []
    revision = r.GATEWAY + "-t1"
    states = iter([
        resource("old"),
        {"status": {"traffic": [{"revisionName": "old", "percent": 100},
                                {"revisionName": revision, "tag": "t1", "url": "https://t1.run.app"}]}},
    ])
    monkeypatch.setattr(r, "service", lambda name: next(states))
    monkeypatch.setattr(r, "cloud", lambda *args: calls.append(args))
    monkeypatch.setattr(r, "verify_revision", Mock())
    monkeypatch.setattr(r, "probe", Mock())
    assert r.candidate(r.GATEWAY, "image", "t1", "old") == (revision, "https://t1.run.app")
    flags = [arg for arg in calls[0] if arg.startswith("--update-env-vars=")]
    assert flags == ['--update-env-vars=TRUSTED_PROXY_IPS=["169.254.169.126"],SCAFFOLD_AGY_DOCS_R2_MODE=dual']
    assert "--timeout=900s" in calls[0]


@pytest.mark.parametrize("live,allowed", [("dual", True), ("read_only", False), (None, False)])
def test_gateway_revision_must_run_the_requested_docs_mode(monkeypatch, live, allowed):
    for key, value in {"AGY_TEST": "true", "RELEASE_PROVIDER": "github-actions",
                       "RELEASE_MODE": "deploy", "DEPLOY_PRODUCTION": "true",
                       "AGY_DOCS_R2_SECRET_VERSION": "1", "AGY_DOCS_R2_MODE": "dual"}.items():
        monkeypatch.setenv(key, value)
    env = [{"name": k, "valueFrom": {"secretKeyRef": {"name": v.split(":")[0], "key": v.split(":")[1]}}}
           for k, v in r.service_bindings(r.GATEWAY).items()]
    env.append({"name": "TRUSTED_PROXY_IPS", "value": '["169.254.169.126"]'})
    if live:
        env.append({"name": "SCAFFOLD_AGY_DOCS_R2_MODE", "value": live})
    monkeypatch.setattr(r, "cloud", lambda *args: {
        "status": {"conditions": [{"type": "Ready", "status": "True"}], "imageDigest": "digest"},
        "spec": {"containers": [{"env": env, "resources": {"limits": {"memory": "1Gi"}}}]},
    })
    if allowed:
        r.verify_revision(r.GATEWAY, "rev", "digest")
    else:
        with pytest.raises(RuntimeError, match="document store mode"):
            r.verify_revision(r.GATEWAY, "rev", "digest")


@pytest.fixture
def preview_module(monkeypatch, tmp_path):
    import sys
    monkeypatch.setitem(sys.modules, "release", r)
    path = Path(__file__).resolve().parents[1] / "cloudbuild/preview.py"
    preview_spec = importlib.util.spec_from_file_location("isolated_preview", path)
    preview = importlib.util.module_from_spec(preview_spec)
    preview_spec.loader.exec_module(preview)
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"inputs": {"mode": "preview", "agy_test": "true", "confirm_production": "true"}}))
    for key, value in {
        "RELEASE_MODE": "preview", "RELEASE_PROVIDER": "github-actions", "DEPLOY_PRODUCTION": "false",
        "AGY_TEST": "true", "SOURCE_SHA": SHA, "GITHUB_SHA": SHA, "GITHUB_EVENT_PATH": str(event),
        "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": "refs/heads/main",
        "GITHUB_WORKFLOW_REF": f"{preview.REPO}/{preview.WORKFLOW}@refs/heads/main",
        "GITHUB_REPOSITORY": preview.REPO, "RUNNER_ENVIRONMENT": "github-hosted",
        "GITHUB_RUN_ID": "555", "GITHUB_RUN_ATTEMPT": "1", "RELEASE_BUILD": "555-1",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(preview, "read", lambda *args: SHA)
    return preview


@pytest.mark.parametrize("key,value", [
    ("AGY_TEST", "false"), ("DEPLOY_PRODUCTION", "true"), ("GITHUB_EVENT_NAME", "push"),
    ("GITHUB_REF", "refs/heads/topic"), ("SOURCE_SHA", "0" * 40), ("RUNNER_ENVIRONMENT", "self-hosted"),
])
def test_preview_denies_unapproved_contexts(preview_module, monkeypatch, key, value):
    preview_module.check_dispatch()
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError):
        preview_module.check_dispatch()


@pytest.mark.parametrize("field", ["agy_test", "confirm_production"])
def test_preview_requires_both_dispatch_confirmations(preview_module, field):
    event = Path(preview_module.os.environ["GITHUB_EVENT_PATH"])
    data = json.loads(event.read_text())
    data["inputs"][field] = "false"
    event.write_text(json.dumps(data))
    with pytest.raises(RuntimeError):
        preview_module.check_dispatch()


@pytest.mark.parametrize("fault", ["production", "old_database", "schema", "marker", "none"])
def test_preview_requires_isolated_site_and_stable_schema(preview_module, monkeypatch, fault):
    p = preview_module
    old = {name: name + "-gh-333-1" for name in r.ORDER}
    urls = {r.WEB: p.SITE, r.GATEWAY: r.API, r.RAG: "https://private.run.app"}

    def service(name):
        obj = resource(old[name])
        obj["status"]["url"] = urls[name]
        return obj

    def read(*args):
        if args[:2] == ("git", "diff"):
            return "src/database/migrations/versions/change.py" if fault == "schema" else ""
        if "attempts" in " ".join(args):
            return json.dumps({"event": "workflow_dispatch", "path": p.WORKFLOW,
                               "head_branch": "main", "head_sha": "b" * 40})
        return SHA

    entries = [
        {"name": "DATABASE_URL", "valueFrom": {"secretKeyRef": {"name": "scaffold-agy-database-url", "key": "2"}}},
        {"name": "SECRET_KEY", "valueFrom": {"secretKeyRef": {"name": "scaffold-agy-secret-key", "key": "1"}}},
    ]
    if fault == "production":
        entries[0]["valueFrom"]["secretKeyRef"]["name"] = "scaffold-database-url"
    if fault == "old_database":
        entries[0]["valueFrom"]["secretKeyRef"]["key"] = "1"
    monkeypatch.setattr(p, "read", read)
    monkeypatch.setattr(r, "service", service)
    monkeypatch.setattr(r, "cloud", lambda *args: {"spec": {"containers": [{"env": entries}]}})
    monkeypatch.setattr(r, "fetch", lambda url: b"normal" if fault == "marker" else b"<title>[AGY TEST] SCAFFOLD")
    monkeypatch.setattr(r, "probe", Mock())
    monkeypatch.setattr(r, "migrate", Mock(side_effect=AssertionError))
    monkeypatch.setattr(r, "candidate", lambda name, ref, tag, prev: (name + "-" + tag, urls[name]))
    monkeypatch.setattr(r, "promote", Mock())
    monkeypatch.setattr(p, "publish", Mock(return_value="test-digest"))
    if fault == "none":
        p.main()
        assert p.publish.call_count == 3
        r.promote.assert_called_once_with(old, {n: n + "-qa-555-1" for n in r.ORDER}, urls)
    else:
        with pytest.raises(RuntimeError):
            p.main()
        p.publish.assert_not_called()
        r.promote.assert_not_called()
    r.migrate.assert_not_called()
