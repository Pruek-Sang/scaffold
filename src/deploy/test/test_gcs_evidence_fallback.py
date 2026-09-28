"""Tests for the GitHub-artifact-only GCS evidence fallback transport."""

from __future__ import annotations

import importlib.util
import io
import json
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

    upload_count = sum(
        step.get("uses") == "actions/upload-artifact@v4"
        for job in jobs.values()
        for step in job.get("steps", [])
    )
    assert upload_count == len(job_steps)
    assert sum(caps) == 200 * 1024 * 1024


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
