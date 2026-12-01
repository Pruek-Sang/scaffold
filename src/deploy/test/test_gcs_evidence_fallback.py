"""Tests for bounded GCS-primary CD evidence and legacy stored schema compatibility."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml


def _transport_module():
    path = Path(__file__).parents[1] / "infra" / "gcs_evidence_fallback.py"
    spec = importlib.util.spec_from_file_location("gcs_evidence_fallback", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


transport = _transport_module()


def test_cd_evidence_budget_covers_all_upload_producers() -> None:
    workflow_path = Path(__file__).parents[3] / ".github/workflows/ci-cd.yml"
    workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    job_steps = {
        "post-deploy-live-file-open": (
            "measure-post-test-evidence",
            "post-test-evidence-route",
        ),
        "post-deploy-native-autocad": (
            "measure-native-evidence",
            "native-evidence-route",
        ),
        "post-deploy-live-e2e": (
            "measure-live-e2e-evidence",
            "live-e2e-evidence-route",
        ),
        "post-deploy-live-visual": (
            "measure-visual-evidence",
            "visual-evidence-route",
        ),
    }
    caps = []
    for job_name, (measure_id, route_id) in job_steps.items():
        steps = {step.get("id"): step for step in jobs[job_name]["steps"]}
        cap = int(steps[route_id]["with"]["max-run-bytes"])
        measure = steps[measure_id]
        if "with" in measure:
            assert int(measure["with"]["max-run-bytes"]) == cap
        else:
            assert f"--max-run-bytes '{cap}'" in measure["run"]
        caps.append(cap)

    actions_uploads = [
        (job_name, step["with"]["path"])
        for job_name, job in jobs.items()
        for step in job.get("steps", [])
        if step.get("uses") == "actions/upload-artifact@v4"
    ]
    assert actions_uploads == [
        ("store-release-checks", "${{ runner.temp }}/cd-release-checks.json"),
    ], "Only the compact outcome receipt belongs in Actions storage"
    receipt, upload = jobs["store-release-checks"]["steps"]
    assert 'test "$(wc -c < "$receipt")" -le 8192' in receipt["run"]
    assert upload["with"]["name"] == "cd-release-checks-${{ github.run_id }}-attempt-${{ github.run_attempt }}"
    assert upload["with"]["if-no-files-found"] == "error"
    assert jobs["store-release-checks"]["if"] == "always()"
    assert sum(caps) == 200 * 1024 * 1024
    for job_name, (_, route_id) in job_steps.items():
        steps = {step.get("id"): step for step in jobs[job_name]["steps"]}
        assert "upload-outcome" not in steps[route_id]["with"]
        assert not steps[route_id].get("continue-on-error", False)
        early = steps["reserve-evidence-budget"]
        assert early["uses"] == "./.github/actions/reserve-evidence-budget"
        for field in ("reservation-prefix", "reservation-id", "max-run-bytes", "monthly-reservation-bytes"):
            assert early["with"][field] == steps[route_id]["with"][field]
        assert steps[route_id]["with"]["budget-outcome"] == "${{ steps.reserve-evidence-budget.outcome }}"
        ordered = jobs[job_name]["steps"]
        early_index = ordered.index(early)
        expensive_names = ("Live file-open artifact proof", "Download deployed file-open evidence",
                           "Setup Node.js for live E2E", "Install frontend dependencies")
        matching = [index for index, step in enumerate(ordered) if step.get("name") in expensive_names]
        assert matching and early_index < min(matching), job_name
        if job_name == "post-deploy-live-file-open":
            assert early["with"]["python-version"] == "3.12", "Keep file-open parser runtime unchanged"
    consumers = [step for job in jobs.values() for step in job.get("steps", [])
                 if step.get("uses") == "./.github/actions/download-evidence-fallback"]
    assert len(consumers) == 5  # Native source plus four final aggregator inputs.
    for step in consumers:
        assert "needs." in step["with"]["transport"]
        assert "needs." in step["with"]["object-prefix"]


@pytest.mark.parametrize("enabled,preflight,budget,success", [
    ("true", "success", "success", True), ("false", "success", "success", False),
    ("true", "failure", "success", False), ("true", "skipped", "success", False),
    ("true", "cancelled", "success", False), ("", "success", "success", False),
    ("true", "success", "failure", False), ("true", "success", "skipped", False),
    ("true", "success", "cancelled", False),
])
def test_primary_route_runs_real_shell_and_fails_closed(tmp_path, enabled, preflight, budget, success):
    root = Path(__file__).parents[3]
    action = yaml.safe_load((root / ".github/actions/upload-evidence-fallback/action.yml").read_text())
    route = next(step for step in action["runs"]["steps"] if step.get("id") == "route")
    bash = shutil.which("bash")
    git_bash = Path("C:/Program Files/Git/bin/bash.exe")
    if os.name == "nt" and git_bash.exists():
        bash = str(git_bash)
    assert bash, "Bash is required to execute the actual composite routing contract"
    output = tmp_path / "route-output.txt"
    env = {**os.environ, "ENABLED": enabled, "PREFLIGHT_OUTCOME": preflight,
           "BUDGET_OUTCOME": budget,
           "OBJECT_PREFIX": "proof/sha/run/attempt/job", "GITHUB_OUTPUT": output.as_posix()}
    result = subprocess.run([bash, "-c", route["run"]], env=env, capture_output=True, text=True)
    assert (result.returncode == 0) is success, result.stdout + result.stderr
    if success:
        assert output.read_text().splitlines() == [
            "transport=gcs", "object_prefix=proof/sha/run/attempt/job"]
    else:
        assert "::error::" in result.stdout
        assert not output.exists(), "Failed preflight/disabled GCS must publish no usable route"


def test_primary_consumer_has_no_actions_storage_backdoor():
    root = Path(__file__).parents[3]
    action = yaml.safe_load((root / ".github/actions/download-evidence-fallback/action.yml").read_text())
    steps = action["runs"]["steps"]
    assert not any(step.get("uses", "").startswith("actions/download-artifact") for step in steps)
    rejection = next(step for step in steps if step["name"] == "Reject an unknown evidence transport")
    assert rejection["if"] == "inputs.transport != 'gcs'"
    assert "exit 1" in rejection["run"]


def test_required_ci_retains_attempts_without_reusing_past_shards():
    workflow_path = Path(__file__).parents[3] / ".github/workflows/ci-required.yml"
    jobs = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))["jobs"]
    suffix = "-attempt-${{ github.run_attempt }}"
    for job_name, prefix in (("test-backend", "python-unit"), ("document-semantic-gate", "python-semantic"),
                             ("integration", "integration")):
        upload, = [s for s in jobs[job_name]["steps"] if s.get("uses") == "actions/upload-artifact@v4"]
        assert upload["with"]["name"] == prefix + "-${{ matrix.group }}" + suffix
        assert "retention-days" in upload["with"]
        assert not upload["with"].get("overwrite")
    for job_name, prefix in (("python-suite-audit", "python"), ("integration-suite-audit", "integration")):
        download, = [s for s in jobs[job_name]["steps"] if s.get("uses") == "actions/download-artifact@v4"]
        assert download["with"]["pattern"] == prefix + "-*" + suffix


def _source(root: Path, *, suffix: str = "") -> Path:
    source = root / f"evidence{suffix}"
    (source / "nested").mkdir(parents=True)
    (source / "verdict.json").write_text('{"verdict":"PASS"}', encoding="utf-8")
    (source / "nested" / "native.log").write_text("AUDIT passed\n", encoding="utf-8")
    return source


def test_local_fallback_round_trip_verifies_archive_and_member_hashes(tmp_path: Path) -> None:
    source = _source(tmp_path)
    store = transport.LocalObjectStore(tmp_path / "store")

    uploaded = transport.upload_evidence(
        store,
        source=source,
        object_prefix="scaffold-evidence/repo/sha/run/attempt/file-open",
        reservation_prefix="scaffold-evidence/repo",
        reservation_id="run/attempt/file-open",
        max_run_bytes=1024 * 1024,
        monthly_limit_bytes=1024 * 1024,
        month="2026-09",
    )
    downloaded = transport.download_evidence(
        store,
        object_prefix=uploaded["object_prefix"],
        destination=tmp_path / "downloaded",
        reservation_prefix="scaffold-evidence/ledger/repo",
        reservation_id="run/attempt/final/file-open",
        month="2026-09",
    )

    assert uploaded["transport"] == "gcs_fallback"
    assert downloaded["archive_sha256"] == uploaded["archive_sha256"]
    assert downloaded["manifest_sha256"]
    assert downloaded["reservation"]["id"] == "run/attempt/file-open"
    assert (tmp_path / "downloaded" / "verdict.json").read_text(encoding="utf-8") == (
        source / "verdict.json"
    ).read_text(encoding="utf-8")
    assert (tmp_path / "downloaded" / "nested" / "native.log").read_text(encoding="utf-8") == "AUDIT passed\n"

    receipt_path = tmp_path / "downloaded-cli" / "evidence-transport-receipt.json"
    assert transport.main(
        [
            "--local-root",
            str(tmp_path / "store"),
            "download",
            "--object-prefix",
            uploaded["object_prefix"],
            "--destination",
            str(tmp_path / "downloaded-cli"),
            "--reservation-prefix",
            "scaffold-evidence/ledger/repo",
            "--reservation-id",
            "run/attempt/local-cli/file-open",
            "--month",
            "2026-09",
            "--receipt-path",
            str(receipt_path),
        ]
    ) == 0
    assert json.loads(receipt_path.read_text(encoding="utf-8"))["manifest_sha256"]


def test_gcs_client_uses_the_resolved_cli_path_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_run(command: list[str], **_kwargs: object):
        calls.append(command)
        return type("Result", (), {"returncode": 0, "stdout": "test-token"})()

    monkeypatch.setattr(transport.shutil, "which", lambda _name: "C:/SDK/gcloud.CMD")
    monkeypatch.setattr(transport.subprocess, "run", fake_run)

    transport.GoogleCloudStorage("private-evidence-bucket")

    assert calls == [["C:/SDK/gcloud.CMD", "auth", "print-access-token"]]


def test_retry_preserves_immutable_object_generations(tmp_path: Path) -> None:
    source = _source(tmp_path)
    store = transport.LocalObjectStore(tmp_path / "store")
    arguments = dict(
        source=source,
        object_prefix="scaffold-evidence/normal/repo/sha/run/attempt/file-open",
        reservation_prefix="scaffold-evidence/ledger/repo",
        reservation_id="run/attempt/file-open",
        max_run_bytes=1024 * 1024,
        monthly_limit_bytes=1024 * 1024,
        month="2026-09",
    )
    first = transport.upload_evidence(store, **arguments)
    second = transport.upload_evidence(store, **arguments)

    assert second["manifest_generation"] == first["manifest_generation"]
    archive = store.read(f"{first['object_prefix']}/evidence.zip")
    assert archive.generation == "1"
    with zipfile.ZipFile(io.BytesIO(archive.payload)) as contents:
        assert all(
            member.date_time == (1980, 1, 1, 0, 0, 0)
            for member in contents.infolist()
        )
    assert store.read(first["manifest_object"]).generation == "1"


def test_fallback_rejects_archive_tampering_before_extracting(tmp_path: Path) -> None:
    source = _source(tmp_path)
    store = transport.LocalObjectStore(tmp_path / "store")
    uploaded = transport.upload_evidence(
        store,
        source=source,
        object_prefix="scaffold-evidence/repo/sha/run/attempt/native",
        reservation_prefix="scaffold-evidence/repo",
        reservation_id="run/attempt/native",
        max_run_bytes=1024 * 1024,
        monthly_limit_bytes=1024 * 1024,
        month="2026-09",
    )
    store.write(f"{uploaded['object_prefix']}/evidence.zip", b"tampered")

    with pytest.raises(transport.EvidenceTransportError, match="SHA-256"):
        transport.download_evidence(
            store,
            object_prefix=uploaded["object_prefix"],
            destination=tmp_path / "downloaded",
            reservation_prefix="scaffold-evidence/ledger/repo",
            reservation_id="run/attempt/final/native",
            month="2026-09",
        )


def test_fallback_rejects_replaced_archive_even_when_bytes_are_identical(tmp_path: Path) -> None:
    source = _source(tmp_path)
    store = transport.LocalObjectStore(tmp_path / "store")
    uploaded = transport.upload_evidence(
        store,
        source=source,
        object_prefix="scaffold-evidence/repo/sha/run/attempt/visual",
        reservation_prefix="scaffold-evidence/repo",
        reservation_id="run/attempt/visual",
        max_run_bytes=1024 * 1024,
        monthly_limit_bytes=1024 * 1024,
        month="2026-09",
    )
    archive_key = f"{uploaded['object_prefix']}/evidence.zip"
    store.write(archive_key, store.read(archive_key).payload)

    with pytest.raises(transport.EvidenceTransportError, match="generation"):
        transport.download_evidence(
            store,
            object_prefix=uploaded["object_prefix"],
            destination=tmp_path / "downloaded",
            reservation_prefix="scaffold-evidence/ledger/repo",
            reservation_id="run/attempt/final/visual",
            month="2026-09",
        )


def test_monthly_download_cap_blocks_another_consumer(tmp_path: Path) -> None:
    source = _source(tmp_path)
    store = transport.LocalObjectStore(tmp_path / "store")
    uploaded = transport.upload_evidence(
        store,
        source=source,
        object_prefix="scaffold-evidence/normal/repo/sha/run/attempt/e2e",
        reservation_prefix="scaffold-evidence/ledger/repo",
        reservation_id="run/attempt/e2e",
        max_run_bytes=1024 * 1024,
        monthly_limit_bytes=1024 * 1024,
        month="2026-09",
    )
    archive_size = uploaded["archive_size_bytes"]
    transport.download_evidence(
        store,
        object_prefix=uploaded["object_prefix"],
        destination=tmp_path / "first",
        reservation_prefix="scaffold-evidence/ledger/repo",
        reservation_id="run/attempt/first/e2e",
        month="2026-09",
        monthly_download_limit_bytes=archive_size,
    )

    with pytest.raises(transport.EvidenceTransportError, match="monthly cap"):
        transport.download_evidence(
            store,
            object_prefix=uploaded["object_prefix"],
            destination=tmp_path / "second",
            reservation_prefix="scaffold-evidence/ledger/repo",
            reservation_id="run/attempt/second/e2e",
            month="2026-09",
            monthly_download_limit_bytes=archive_size,
        )


def test_cost_envelope_rejects_raised_upload_limit() -> None:
    with pytest.raises(transport.EvidenceTransportError, match="cost envelope"):
        transport._check_cost_envelope(30 * transport.GIB, 8 * transport.GIB)


def test_measure_enforces_the_same_compressed_limit_as_the_transports(tmp_path: Path) -> None:
    source = _source(tmp_path)

    measured = transport.measure_evidence(source, max_run_bytes=1024 * 1024)
    assert measured["transport"] == "preflight"
    assert measured["archive_size_bytes"] > 0

    with pytest.raises(transport.EvidenceTransportError, match="cap"):
        transport.measure_evidence(source, max_run_bytes=1)


def test_measure_rejects_oversized_source_even_when_archive_is_small(
    tmp_path: Path,
) -> None:
    source = tmp_path / "compressible"
    source.mkdir()
    (source / "repeat.txt").write_bytes(b"A" * 8192)

    with pytest.raises(transport.EvidenceTransportError, match="source.*cap"):
        transport.measure_evidence(source, max_run_bytes=1024)

    store = transport.LocalObjectStore(tmp_path / "store")
    with pytest.raises(transport.EvidenceTransportError, match="source.*cap"):
        transport.upload_evidence(
            store,
            source=source,
            object_prefix="scaffold-evidence/repo/sha/run/attempt/compressible",
            reservation_prefix="scaffold-evidence/ledger/repo",
            reservation_id="run/attempt/compressible",
            max_run_bytes=1024,
            monthly_limit_bytes=1024 * 1024,
            month="2026-09",
        )


def test_monthly_reservation_rejects_a_second_run_over_budget(tmp_path: Path) -> None:
    store = transport.LocalObjectStore(tmp_path / "store")
    first = _source(tmp_path, suffix="-one")
    second = _source(tmp_path, suffix="-two")
    transport.upload_evidence(
        store,
        source=first,
        object_prefix="scaffold-evidence/repo/sha/run-one/attempt/file-open",
        reservation_prefix="scaffold-evidence/repo",
        reservation_id="run-one/attempt/file-open",
        max_run_bytes=1024 * 1024,
        monthly_limit_bytes=500,
        month="2026-09",
    )

    with pytest.raises(transport.EvidenceTransportError, match="monthly cap"):
        transport.upload_evidence(
            store,
            source=second,
            object_prefix="scaffold-evidence/repo/sha/run-two/attempt/file-open",
            reservation_prefix="scaffold-evidence/repo",
            reservation_id="run-two/attempt/file-open",
            max_run_bytes=1024 * 1024,
            monthly_limit_bytes=500,
            month="2026-09",
        )


@pytest.mark.parametrize("mutation", [
    "negative", "boolean", "fractional", "string", "wrong_total", "over_cap",
    "changed_limit", "missing_total", "not_mapping", "bad_json", "bad_key",
])
def test_corrupt_budget_ledger_fails_without_writing_or_reusing_retry(tmp_path, mutation):
    store = transport.LocalObjectStore(tmp_path / "store")
    key = "ledger/reservations/2026-10.json"
    state = {"schema": transport.SCHEMA_VERSION, "month": "2026-10",
             "monthly_limit_bytes": 100, "reserved_bytes": 90,
             "reservations": {"prior": 90}}
    if mutation in {"negative", "boolean", "fractional", "string"}:
        state["reservations"]["prior"] = {
            "negative": -90, "boolean": True, "fractional": 90.5, "string": "90"}[mutation]
        state["reserved_bytes"] = state["reservations"]["prior"]
    elif mutation == "wrong_total":
        state["reserved_bytes"] = 0
    elif mutation == "over_cap":
        state["reservations"]["prior"] = state["reserved_bytes"] = 110
    elif mutation == "changed_limit":
        state["monthly_limit_bytes"] = 200
    elif mutation == "missing_total":
        del state["reserved_bytes"]
    elif mutation == "bad_key":
        state["reservations"] = {"": 90}
    payload = (b"[]" if mutation == "not_mapping" else b"{" if mutation == "bad_json"
               else json.dumps(state).encode())
    store.write(key, payload)
    before = store.read(key)
    for reservation_id, size in (("next", 20), ("prior", 90)):
        with pytest.raises(transport.EvidenceTransportError):
            transport.reserve_budget(store, reservation_prefix="ledger", reservation_id=reservation_id,
                                     required_bytes=size, monthly_limit_bytes=100, month="2026-10")
        assert store.read(key) == before, "Corrupt ledger must not be repaired/reset silently"


@pytest.mark.parametrize("field,value", [
    ("required_bytes", True), ("required_bytes", 1.5), ("required_bytes", -1),
    ("monthly_limit_bytes", False), ("monthly_limit_bytes", 100.5),
    ("reservation_id", ""), ("reservation_id", "../other"),
    ("month", "2026-1"), ("month", "../../other"),
])
def test_bad_reservation_request_is_rejected_before_store_access(field, value):
    class NoAccessStore:
        def read(self, _key):
            raise AssertionError("Invalid request must not read cloud objects")

        def write(self, *_args, **_kwargs):
            raise AssertionError("Invalid request must not write cloud objects")

    arguments = dict(reservation_prefix="ledger", reservation_id="job", required_bytes=20,
                     monthly_limit_bytes=100, month="2026-10")
    arguments[field] = value
    with pytest.raises(transport.EvidenceTransportError):
        transport.reserve_budget(NoAccessStore(), **arguments)


def test_budget_conflict_rereads_competing_reservation_before_acceptance(tmp_path):
    local = transport.LocalObjectStore(tmp_path / "store")
    key = "ledger/reservations/2026-10.json"

    class CompetingStore:
        injected = False

        def read(self, name):
            return local.read(name)

        def write(self, name, payload, *, if_generation_match=None):
            if not self.injected:
                self.injected = True
                competing = {"schema": transport.SCHEMA_VERSION, "month": "2026-10",
                             "monthly_limit_bytes": 100, "reserved_bytes": 60,
                             "reservations": {"other-job": 60}}
                local.write(name, json.dumps(competing).encode(), if_generation_match=0)
                raise transport.GenerationMismatch("Another job won the CAS")
            return local.write(name, payload, if_generation_match=if_generation_match)

    with pytest.raises(transport.EvidenceTransportError, match="monthly cap"):
        transport.reserve_budget(CompetingStore(), reservation_prefix="ledger",
                                 reservation_id="this-job", required_bytes=70,
                                 monthly_limit_bytes=100, month="2026-10")
    state = json.loads(local.read(key).payload)
    assert state["reservations"] == {"other-job": 60}
    assert state["reserved_bytes"] == 60


def test_pending_budget_blocks_other_jobs_then_settles_without_double_count(tmp_path):
    store = transport.LocalObjectStore(tmp_path / "store")
    args = dict(reservation_prefix="ledger", monthly_limit_bytes=100, month="2026-10")
    first = transport.reserve_budget(store, reservation_id="job", required_bytes=80, phase="pending", **args)
    assert first["reserved_bytes"] == 80
    with pytest.raises(transport.EvidenceTransportError, match="monthly cap"):
        transport.reserve_budget(store, reservation_id="other", required_bytes=30, phase="pending", **args)
    settled = transport.reserve_budget(store, reservation_id="job", required_bytes=20, phase="settle", **args)
    assert settled["reserved_bytes"] == 20 and settled["pending_reservations"] == []
    retry = transport.reserve_budget(store, reservation_id="job", required_bytes=20, phase="settle", **args)
    assert retry == settled
    with pytest.raises(transport.EvidenceTransportError, match="different size"):
        transport.reserve_budget(store, reservation_id="job", required_bytes=10, phase="settle", **args)
    with pytest.raises(transport.EvidenceTransportError, match="no early"):
        transport.reserve_budget(store, reservation_id="absent", required_bytes=10, phase="settle", **args)


def test_upload_requires_real_pending_reservation_and_ceiling(tmp_path):
    source = _source(tmp_path)
    store = transport.LocalObjectStore(tmp_path / "store")
    args = dict(source=source, object_prefix="proof/run/job", reservation_prefix="ledger",
                reservation_id="job", max_run_bytes=1000, monthly_limit_bytes=1000,
                month="2026-10", require_preflight=True)
    with pytest.raises(transport.EvidenceTransportError, match="no early"):
        transport.upload_evidence(store, **args)
    with pytest.raises(transport.ObjectNotFound):
        store.read("proof/run/job/evidence.zip")
    assert transport.main(["--local-root", str(tmp_path / "store"), "reserve",
                           "--reservation-prefix", "ledger", "--reservation-id", "job",
                           "--max-run-bytes", "1000", "--monthly-reservation-bytes", "1000",
                           "--month", "2026-10"]) == 0
    report = transport.upload_evidence(store, **args)
    state = json.loads(store.read("ledger/reservations/2026-10.json").payload)
    assert state["reserved_bytes"] == report["archive_size_bytes"] < 1000
    assert state["pending_reservations"] == []
