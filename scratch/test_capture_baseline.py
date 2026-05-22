from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest


def _load_module() -> ModuleType:
    module_path = Path(__file__).resolve().parents[1] / "src" / "deploy" / "infra" / "capture_baseline.py"
    spec = importlib.util.spec_from_file_location("capture_baseline", module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_main(module: ModuleType, payload: dict, args: list[str], monkeypatch) -> tuple[str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    monkeypatch.setattr(sys, "argv", ["capture_baseline.py", *args])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    module.main()
    return stdout.getvalue(), stderr.getvalue()


def test_selects_highest_status_traffic_baseline_without_corrupting_stdout(monkeypatch) -> None:
    module = _load_module()
    monkeypatch.setattr(module, "_get_revision_ready", lambda revision: "True")
    payload = {
        "status": {
            "traffic": [
                {"revisionName": "svc-older", "percent": 10},
                {"revisionName": "svc-stable", "percent": 90},
            ]
        },
        "spec": {"traffic": [{"revisionName": "svc-stable", "percent": 100}]},
    }

    stdout, stderr = _run_main(module, payload, ["--normalize-if-needed"], monkeypatch)

    assert stdout == "svc-stable"
    assert stderr == ""


def test_normalizes_stale_non_ready_spec_revision_to_ready_baseline(monkeypatch) -> None:
    module = _load_module()
    updates: list[str] = []

    def fake_ready(revision: str) -> str:
        return "False" if revision == "svc-failed" else "True"

    monkeypatch.setattr(module, "_get_revision_ready", fake_ready)
    monkeypatch.setattr(module, "_update_traffic", lambda baseline: updates.append(baseline))
    payload = {
        "status": {"traffic": [{"revisionName": "svc-stable", "percent": 100}]},
        "spec": {
            "traffic": [
                {"revisionName": "svc-stable", "percent": 90},
                {"revisionName": "svc-failed", "percent": 10},
            ]
        },
    }

    stdout, stderr = _run_main(module, payload, ["--normalize-if-needed"], monkeypatch)

    assert stdout == "svc-stable"
    assert updates == ["svc-stable"]
    assert "Normalizing svc-failed" in stderr
    assert "Normalized traffic to svc-stable=100" in stderr


def test_no_baseline_prints_empty_and_does_not_call_gcloud(monkeypatch) -> None:
    module = _load_module()
    monkeypatch.setattr(
        module,
        "_get_revision_ready",
        lambda revision: (_ for _ in ()).throw(AssertionError("should not be called")),
    )
    payload = {"status": {"traffic": []}, "spec": {"traffic": []}}

    stdout, stderr = _run_main(module, payload, ["--normalize-if-needed"], monkeypatch)

    assert stdout == ""
    assert stderr == ""


def test_unready_baseline_fails_before_normalizing_spec_traffic(monkeypatch) -> None:
    module = _load_module()
    updates: list[str] = []

    def fake_ready(revision: str) -> str:
        return "False" if revision == "svc-stable" else "False"

    monkeypatch.setattr(module, "_get_revision_ready", fake_ready)
    monkeypatch.setattr(module, "_update_traffic", lambda baseline: updates.append(baseline))
    payload = {
        "status": {"traffic": [{"revisionName": "svc-stable", "percent": 100}]},
        "spec": {
            "traffic": [
                {"revisionName": "svc-stable", "percent": 90},
                {"revisionName": "svc-failed", "percent": 10},
            ]
        },
    }

    with pytest.raises(SystemExit):
        _run_main(module, payload, ["--normalize-if-needed"], monkeypatch)

    assert updates == []


def test_ready_lookup_returns_empty_when_gcloud_executable_missing(monkeypatch) -> None:
    module = _load_module()

    def missing_gcloud(*args, **kwargs):
        raise FileNotFoundError("gcloud")

    monkeypatch.setattr(subprocess, "run", missing_gcloud)

    assert module._get_revision_ready("svc-missing") == ""
