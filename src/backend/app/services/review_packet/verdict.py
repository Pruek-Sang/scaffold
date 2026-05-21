"""Review packet verdict calculation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


RequirementLevel = Literal["MUST", "SHOULD", "NON_GOAL"]
RequirementStatus = Literal["PASS", "FAIL", "NEEDS_EVIDENCE", "NOT_APPLICABLE"]
PacketVerdict = Literal["PASS", "FAIL", "NEEDS_EVIDENCE"]


@dataclass(frozen=True)
class RequirementResult:
    """One requirement row in the review packet evidence matrix."""

    requirement: str
    level: RequirementLevel
    status: RequirementStatus
    evidence: str
    verification: str = "see Verification Log"
    gap: str = "none"


def decide_verdict(results: list[RequirementResult]) -> PacketVerdict:
    """Return PASS only when every MUST requirement has evidence and passes."""

    must_results = [result for result in results if result.level == "MUST"]
    if any(result.status == "FAIL" for result in must_results):
        return "FAIL"
    if any(result.status == "NEEDS_EVIDENCE" for result in must_results):
        return "NEEDS_EVIDENCE"
    if not must_results:
        return "NEEDS_EVIDENCE"
    return "PASS"
