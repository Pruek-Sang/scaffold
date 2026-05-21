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
