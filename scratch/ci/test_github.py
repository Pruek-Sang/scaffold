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
        "gateway-docker-and-ephemeral-audit", "viewer-evidence", "master-red-ledger",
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
