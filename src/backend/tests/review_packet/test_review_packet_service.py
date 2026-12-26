"""Current tests for File 06 review packet builder and schema helpers."""

from __future__ import annotations

import json
import uuid

import pytest

from app.services.review_packet import (
    RequirementResult,
    ReviewPacketInput,
    build_fingerprint,
    build_review_packet,
    decide_verdict,
    verify_fingerprint,
)


pytestmark = [pytest.mark.current, pytest.mark.governance]


def test_fingerprint_self_hash_detects_tampering() -> None:
    fingerprint = build_fingerprint(
        scenario_id="A",
        scenario_name="canonical",
        environment="test",
        commit_sha="abc123",
        branch="test-branch",
        run_at="2026-05-20T00:00:00Z",
    )

    assert verify_fingerprint(fingerprint)
    fingerprint["scenario_name"] = "changed"
    assert not verify_fingerprint(fingerprint)


def test_verdict_blocks_missing_must_evidence() -> None:
    assert decide_verdict(
        [
            RequirementResult(
                requirement="R1",
                level="MUST",
                status="NEEDS_EVIDENCE",
                evidence="missing file-open evidence",
                gap="need parser output",
            )
        ]
    ) == "NEEDS_EVIDENCE"


def test_verdict_passes_when_all_must_requirements_pass() -> None:
    assert decide_verdict(
        [
            RequirementResult(
                requirement="R1",
                level="MUST",
                status="PASS",
                evidence="lineage.json",
            ),
            RequirementResult(
                requirement="R2",
                level="SHOULD",
                status="NEEDS_EVIDENCE",
                evidence="optional screenshot",
                gap="not required for this unit test",
            ),
        ]
    ) == "PASS"


def test_build_review_packet_writes_required_files(tmp_path) -> None:
    run_id = str(uuid.uuid4())
    packet_path = build_review_packet(
        tmp_path,
        ReviewPacketInput(
            scenario_id="A",
            scenario_name="canonical",
            environment="test",
            authority_references=(
                "AGENTS.md",
                "src/docs/governance/REVIEW_PACKET_CONTRACT.md",
            ),
            requirements=(
                RequirementResult(
                    requirement="R1",
                    level="MUST",
                    status="PASS",
                    evidence="lineage.json has project_id/spec_id/design_run_id",
                ),
            ),
            changed_files=("src/backend/tests/review_packet/test_review_packet_service.py",),
            verification_commands=(("pytest src/backend/tests/review_packet -q", 0),),
            lineage={
                "project_id": str(uuid.uuid4()),
                "spec_id": str(uuid.uuid4()),
                "design_run_id": run_id,
                "export_id": str(uuid.uuid4()),
            },
            runtime_evidence=(
                "User A/User B isolation test evidence: 404 cross-user access",
                "PDF file-open parser evidence available",
            ),
            visual_evidence=("Playwright screenshot evidence available",),
            risks=("unit packet only; live evidence is produced by live suite",),
            unverified_items=("none",),
            run_at="2026-05-20T00:00:00Z",
        ),
    )

    assert packet_path.exists()
    assert (tmp_path / "fingerprint.json").exists()
    assert (tmp_path / "lineage.json").exists()
    assert (tmp_path / "verdict.json").exists()
    packet_text = packet_path.read_text(encoding="utf-8")
    assert "## Evidence Matrix" in packet_text
    assert "## Visual and Runtime Evidence" in packet_text
    assert "## Known Risks" in packet_text
    assert "## Unverified Items" in packet_text
    assert "## Changed Files" in packet_text
    verdict = json.loads((tmp_path / "verdict.json").read_text(encoding="utf-8"))
    assert verdict["verdict"] == "PASS"
    assert "criteria_evaluated" in verdict
    assert "failures" in verdict
    assert "needs_evidence_items" in verdict


def test_review_packet_builder_fixture_writes_packet(review_packet_builder) -> None:
    packet_path = review_packet_builder()

    assert packet_path.name == "REVIEW_PACKET.md"
    packet_text = packet_path.read_text(encoding="utf-8")
    assert "## Authority References" in packet_text
    assert "## Evidence Matrix" in packet_text
    assert (packet_path.parent / "fingerprint.json").exists()
    assert (packet_path.parent / "lineage.json").exists()


def test_canonical_packet_replays_and_rejects_missing_artifacts(tmp_path):
    """Offline contract fixtures only. Never publish these as live evidence."""
    import subprocess
    from pathlib import Path

    from tests.fixtures.loader import get_scenario

    scenario = get_scenario("A")
    validator = Path(__file__).resolve().parents[4] / "scratch/governance/validate_review_packet.ps1"
    fields = ("project_id", "spec_id", "design_run_id", "export_id")
    lineage = {key: str(uuid.UUID(int=i)) for i, key in enumerate(fields, 1)}
    fixture = ReviewPacketInput(
        scenario_id=scenario.id,
        scenario_name=scenario.name,
        environment="offline-contract-fixture",
        authority_references=("src/docs/governance/REVIEW_PACKET_CONTRACT.md",),
        requirements=(
            RequirementResult(requirement="Live acceptance contract", level="MUST", status="PASS",
                              evidence="Scenario A fixture exercises project_id, spec_id, design_run_id, export_id"),
        ),
        changed_files=("scratch/governance/validate_review_packet.ps1",),
        verification_commands=(("offline contract fixture", 0),),
        lineage=lineage,
        visual_evidence=("UI network trace capture.har",),
        runtime_evidence=(
            "Documents file-open parser fixture for export_id",
            "User A and User B isolation fixture returned 404",
            "fixture-run-01",
        ),
        risks=("Only the validator is exercised here.",),
        run_at="2026-05-20T00:00:00Z",
    )
    packet = build_review_packet(tmp_path / "first", fixture)
    replay = build_review_packet(tmp_path / "second", fixture)
    assert packet.read_text(encoding="utf-8").count("Live acceptance contract") == 2
    for name in ("REVIEW_PACKET.md", "fingerprint.json", "lineage.json", "verdict.json"):
        assert (packet.parent / name).read_bytes() == (replay.parent / name).read_bytes()
    fingerprint = json.loads((packet.parent / "fingerprint.json").read_bytes())
    assert verify_fingerprint(fingerprint)
    revision = fingerprint["code_version"]["commit_sha"]
    packet.write_text(packet.read_text(encoding="utf-8") + revision + "\n", encoding="utf-8")
    inputs = {
        "runner-evidence.json": {"run_id": "fixture-run-01", "head_sha": revision},
        "file-open-evidence.json": [{"export_id": lineage["export_id"], "opened": True}],
        "isolation_proof/cross_access_attempts.json": [{"route": "/fixture", "status": 404}],
        "capture.har": {"log": {"version": "1.2", "entries": [{"request": {"method": "GET"}}]}},
    }
    replay.write_text(replay.read_text(encoding="utf-8") + revision + "\n", encoding="utf-8")
    for report in (packet, replay):
        for name, data in inputs.items():
            path = report.parent / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")

    def contents(report):
        return {p.relative_to(report.parent): p.read_bytes()
                for p in report.parent.rglob("*") if p.is_file()}

    assert contents(packet) == contents(replay)
    for key, value in lineage.items():
        assert f"{key}={value}" in packet.read_text(encoding="utf-8")

    def validate():
        return subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-File", str(validator),
             "-PacketPath", str(packet), "-Strict"],
            capture_output=True, text=True, timeout=30,
        )

    valid = validate()
    assert valid.returncode == 0, valid.stdout + valid.stderr
    for name in (*inputs, "lineage.json", "fingerprint.json", "verdict.json"):
        path = packet.parent / name
        saved = path.read_bytes()
        path.unlink()
        failed = validate()
        assert failed.returncode == 1 and name.split("/")[-1] in failed.stdout, (
            name, failed.stdout, failed.stderr
        )
        path.write_bytes(saved)
    for name, invalid in (
        ("isolation_proof/cross_access_attempts.json", [{"route": "/fixture", "status": 200}]),
        ("file-open-evidence.json", [{"export_id": lineage["export_id"], "opened": False}]),
        ("file-open-evidence.json", [{"export_id": "another_export", "opened": True}]),
        ("verdict.json", {"verdict": "NEEDS_EVIDENCE"}),
        ("lineage.json", {**lineage, "export_id": None}),
        ("lineage.json", {**lineage, "project_id": lineage["spec_id"]}),
        ("lineage.json", {**lineage, "spec_id": lineage["project_id"]}),
        ("lineage.json", {**lineage, "design_run_id": str(uuid.UUID(int=99))}),
        ("verdict.json", {"verdict": "PASS", "scenario_id": "B"}),
    ):
        path = packet.parent / name
        saved = path.read_bytes()
        path.write_text(json.dumps(invalid), encoding="utf-8")
        failed = validate()
        assert failed.returncode == 1 and "VALIDATION: FAIL" in failed.stdout
        path.write_bytes(saved)
