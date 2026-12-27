"""Build Markdown and JSON review-packet artifacts.

Per 06_REVIEW_PACKET_TEMPLATE.md and REVIEW_PACKET_CONTRACT.md:
- Writes fingerprint.json, lineage.json, verdict.json, and REVIEW_PACKET.md
- REVIEW_PACKET.md includes Task Identity, Authority References, Acceptance
  Contract, Changed Files, Evidence Matrix, Verification Log, Visual and
  Runtime Evidence, Known Risks, and Unverified Items sections.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.services.review_packet.fingerprint import build_fingerprint, write_fingerprint
from app.services.review_packet.lineage_writer import REQUIRED_LINEAGE_FIELDS, write_lineage
from app.services.review_packet.verdict import RequirementResult, decide_verdict


@dataclass(frozen=True)
class ReviewPacketInput:
    """Inputs needed to create one review packet folder."""

    scenario_id: str
    scenario_name: str
    environment: str
    authority_references: tuple[str, ...]
    requirements: tuple[RequirementResult, ...]
    changed_files: tuple[str, ...]
    verification_commands: tuple[tuple[str, int], ...]
    lineage: dict[str, Any]
    visual_evidence: tuple[str, ...] = field(default_factory=tuple)
    runtime_evidence: tuple[str, ...] = field(default_factory=tuple)
    risks: tuple[str, ...] = field(default_factory=tuple)
    unverified_items: tuple[str, ...] = field(default_factory=tuple)
    deployment_url: str | None = None
    run_at: str | None = None
    requirement_labels: dict[int, str] | None = None
    task_scope: str = "backend"


def build_review_packet(packet_dir: Path, packet: ReviewPacketInput) -> Path:
    """Write fingerprint, lineage, verdict, and REVIEW_PACKET.md.

    Writes four required Tier 1 artifacts (fingerprint.json, lineage.json,
    verdict.json, REVIEW_PACKET.md) to packet_dir.
    Returns the path to REVIEW_PACKET.md.
    """

    packet_dir.mkdir(parents=True, exist_ok=True)
    fingerprint = build_fingerprint(
        scenario_id=packet.scenario_id,
        scenario_name=packet.scenario_name,
        environment=packet.environment,
        deployment_url=packet.deployment_url,
        run_at=packet.run_at,
    )
    write_fingerprint(packet_dir, fingerprint)
    write_lineage(packet_dir, packet.lineage)
    verdict = decide_verdict(list(packet.requirements))

    # Build criteria_evaluated list from requirements for richer verdict.json
    criteria_evaluated: list[dict[str, str]] = []
    for result in packet.requirements:
        criteria_evaluated.append(
            {
                "criterion": result.requirement,
                "status": result.status,
                "detail": result.evidence if result.status == "PASS" else result.gap,
            }
        )

    verdict_payload: dict[str, Any] = {
        "$schema": "https://scaffold.dev/schemas/verdict.v1.json",
        "verdict": verdict,
        "scenario_id": packet.scenario_id,
        "decided_at": packet.run_at or "",
        "criteria_evaluated": criteria_evaluated,
        "failures": [
            result.__dict__
            for result in packet.requirements
            if result.status == "FAIL"
        ],
        "warnings": [],
        "needs_evidence_items": [
            result.__dict__
            for result in packet.requirements
            if result.status == "NEEDS_EVIDENCE"
        ],
    }
    (packet_dir / "verdict.json").write_text(
        json.dumps(verdict_payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    markdown = _render_markdown(packet, verdict)
    packet_path = packet_dir / "REVIEW_PACKET.md"
    packet_path.write_text(markdown, encoding="utf-8")
    return packet_path


def _render_requirement_row(
    index: int, result: RequirementResult, labels: dict[int, str] | None
) -> str:
    """Render a single requirement table row with R-numbered ID.

    Keep the actual requirement visible even when a short label is supplied.
    Strict validation infers which artifacts are required from this text.
    """
    req_id = f"R{index + 1}"
    parts = [req_id]
    for value in ((labels or {}).get(index), result.requirement):
        if value:
            cell = " ".join(value.splitlines()).strip().replace("|", "&#124;")
            if cell and cell not in parts:
                parts.append(cell)
    display_id = " \u2014 ".join(parts)
    return (
        f"| {display_id} | {result.level} | {result.evidence} "
        f"| {result.verification} | {result.status} | {result.gap} |"
    )


def _render_markdown(packet: ReviewPacketInput, verdict: str) -> str:
    """Render a complete REVIEW_PACKET.md with all required sections."""
    command_rows = "\n".join(
        f"| `{command}` | {'PASS' if exit_code == 0 else 'FAIL'} | {exit_code} |"
        for command, exit_code in packet.verification_commands
    )
    requirement_rows = "\n".join(
        _render_requirement_row(index, result, packet.requirement_labels)
        for index, result in enumerate(packet.requirements)
    )
    visual_lines = (
        [f"- {item}" for item in packet.visual_evidence]
        if packet.visual_evidence
        else ["- Visual evidence — no evidence applicable; task scope is backend-only with no UI scope"]
    )
    runtime_lines = (
        [f"- {item}" for item in packet.runtime_evidence]
        if packet.runtime_evidence
        else ["- Runtime evidence — no evidence applicable; static analysis packet with no live runtime scope"]
    )
    risk_lines = [f"- {risk}" for risk in packet.risks] if packet.risks else ["- (none)"]
    unverified_lines = [f"- {item}" for item in packet.unverified_items] if packet.unverified_items else ["- (none)"]

    return "\n".join(
        [
            "# SCAFFOLD Review Packet",
            "",
            "## Task Identity",
            f"- **Scenario:** {packet.scenario_id} / {packet.scenario_name}",
            f"- **Environment:** {packet.environment}",
            f"- **Deployment URL:** {packet.deployment_url or 'N/A'}",
            f"- **Run at:** {packet.run_at or 'N/A'}",
            f"- **Verdict:** {verdict}",
            *[f"- {key}={packet.lineage[key]}" for key in REQUIRED_LINEAGE_FIELDS],
            "",
            "## Authority References",
            *[f"- `{reference}`" for reference in packet.authority_references],
            "",
            "## Acceptance Contract",
            "| Requirement | Level | Evidence | Verification | Status | Gap |",
            "|---|---|---|---|---|---|",
            requirement_rows,
            "",
            "## Changed Files",
            *[f"- `{path}`" for path in packet.changed_files],
            "",
            "## Evidence Matrix",
            "| Requirement | Level | Evidence | Verification | Status | Gap |",
            "|---|---|---|---|---|---|",
            requirement_rows,
            "",
            "## Verification Log",
            "| Command | Result | Exit code |",
            "|---|---|---:|",
            command_rows,
            "",
            "## Visual and Runtime Evidence",
            "",
            "### Visual Evidence",
            *visual_lines,
            "",
            "### Runtime Evidence",
            *runtime_lines,
            "",
            "## Known Risks",
            *risk_lines,
            "",
            "## Unverified Items",
            *unverified_lines,
            "",
            "---",
            "",
            "## Related Files",
            "- `fingerprint.json` — env + commit identification",
            "- `lineage.json` — full ID chain + hashes",
            "- `verdict.json` — verdict reasoning + failures",
            "",
        ]
    )
