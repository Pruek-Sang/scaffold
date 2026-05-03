"""Result builder — assemble final DesignResult from all calculation outputs.

เครื่องมือประกอบผลลัพธ์การออกแบบระบบไฟฟ้าที่สมบูรณ์
จากผลการคำนวณจากโมดูลต่างๆ

References:
    วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
    NEC NFPA 70 — National Electrical Code
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..models.contracts import (
    BreakerSelection,
    CircuitGroup,
    ComplianceIssue,
    ConduitSizingResult,
    DesignRequest,
    DesignResult,
    WireSizingResult,
)

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    """Return current UTC time."""
    return datetime.now(timezone.utc)


class ResultBuilder:
    """Build the final DesignResult from all calculation outputs.

    เครื่องมือประกอบผลลัพธ์การออกแบบระบบไฟฟ้าที่สมบูรณ์

    This is the final assembly step that aggregates outputs from:
        - Load calculation (load_calculator.py)
        - Voltage drop calculation (voltage_drop.py)
        - Breaker selection (breaker_selector.py)
        - Conduit sizing
        - Compliance checking (compliance_checker.py)
        - Circuit grouping (circuit_grouper.py)

    Typical usage::

        builder = ResultBuilder()
        result = builder.build(
            request=design_request,
            calculations=load_calc_result,
            wire_sizing=wire_sizing_dict,
            breaker_selections=breaker_dict,
            conduit_sizing=conduit_dict,
            compliance_report=compliance_dict,
            grouped_circuits=circuits_list,
        )
        # result is a complete DesignResult
    """

    def __init__(self) -> None:
        """Initialise the result builder.

        เตรียมอุปกรณ์ประกอบผลลัพธ์
        """
        logger.debug("ResultBuilder initialised")

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def build(
        self,
        request: DesignRequest,
        calculations: Dict[str, Any],
        wire_sizing: Dict[str, Any],
        breaker_selections: Dict[str, Any],
        conduit_sizing: Dict[str, Any],
        compliance_report: Dict[str, List[ComplianceIssue]],
        grouped_circuits: List[CircuitGroup],
        warnings: Optional[List[str]] = None,
        errors: Optional[List[str]] = None,
    ) -> DesignResult:
        """Assemble all calculation outputs into a complete DesignResult.

        ประกอบผลลัพธ์ทั้งหมดเข้าด้วยกันเป็น DesignResult ที่สมบูรณ์

        This method:
        1. Copies all calculation outputs into the result structure.
        2. Normalises wire sizing and breaker selections to their
           respective model types (WireSizingResult, BreakerSelection).
        3. Adds metadata: request_id, timestamp.
        4. Validates that the result has no missing mandatory fields.

        Args:
            request: Original design request (for request_id reference).
                     คำขอออกแบบเดิม (สำหรับ request_id)
            calculations: Raw calculation results dict.
                          ผลการคำนวณแบบละเอียด
            wire_sizing: Wire sizing results keyed by load_id or circuit_id.
                         ผลการออกแบบขนาดสายไฟฟ้า
            breaker_selections: Breaker selections keyed by load_id or circuit_id.
                                ผลการเลือกเซอร์กิตเบรกเกอร์
            conduit_sizing: Conduit sizing results keyed by circuit_id.
                            ผลการออกแบบขนาดท่อร้อยสาย
            compliance_report: Compliance issues grouped by category.
                               รายงานการตรวจสอบมาตรฐาน
            grouped_circuits: List of grouped branch circuits.
                              วงจรย่อยที่จัดกลุ่มแล้ว
            warnings: Optional list of warning messages.
                      คำเตือน (ถ้ามี)
            errors: Optional list of error messages.
                    ข้อผิดพลาด (ถ้ามี)

        Returns:
            Complete DesignResult object.
            ผลการออกแบบระบบไฟฟ้าที่สมบูรณ์
        """
        # ── Normalise wire sizing ─────────────────────────────────────────
        normalised_wire: Dict[str, WireSizingResult] = {}
        for key, value in wire_sizing.items():
            if isinstance(value, WireSizingResult):
                normalised_wire[key] = value
            elif isinstance(value, dict):
                # Attempt to construct from dict
                try:
                    normalised_wire[key] = WireSizingResult(**value)
                except Exception as exc:
                    logger.warning(
                        "Failed to normalise wire_sizing[%s]: %s — skipping",
                        key,
                        exc,
                    )
            else:
                logger.warning(
                    "Unsupported wire_sizing type for key %s: %s — skipping",
                    key,
                    type(value).__name__,
                )

        # ── Normalise breaker selections ──────────────────────────────────
        normalised_breakers: Dict[str, BreakerSelection] = {}
        for key, value in breaker_selections.items():
            if isinstance(value, BreakerSelection):
                normalised_breakers[key] = value
            elif isinstance(value, dict):
                try:
                    normalised_breakers[key] = BreakerSelection(**value)
                except Exception as exc:
                    logger.warning(
                        "Failed to normalise breaker_selections[%s]: %s — skipping",
                        key,
                        exc,
                    )
            else:
                logger.warning(
                    "Unsupported breaker_selections type for key %s: %s — skipping",
                    key,
                    type(value).__name__,
                )

        # ── Normalise conduit sizing ──────────────────────────────────────
        normalised_conduit: Dict[str, ConduitSizingResult] = {}
        for key, value in conduit_sizing.items():
            if isinstance(value, ConduitSizingResult):
                normalised_conduit[key] = value
            elif isinstance(value, dict):
                try:
                    normalised_conduit[key] = ConduitSizingResult(**value)
                except Exception as exc:
                    logger.warning(
                        "Failed to normalise conduit_sizing[%s]: %s — skipping",
                        key,
                        exc,
                    )
            else:
                logger.warning(
                    "Unsupported conduit_sizing type for key %s: %s — skipping",
                    key,
                    type(value).__name__,
                )

        # ── Build compliance report dict ──────────────────────────────────
        # compliance_report is already Dict[str, List[ComplianceIssue]]
        normalised_compliance: Dict[str, List[ComplianceIssue]] = {}
        for category, issues in compliance_report.items():
            if isinstance(issues, list):
                validated: List[ComplianceIssue] = []
                for issue in issues:
                    if isinstance(issue, ComplianceIssue):
                        validated.append(issue)
                    elif isinstance(issue, dict):
                        try:
                            validated.append(ComplianceIssue(**issue))
                        except Exception as exc:
                            logger.warning(
                                "Failed to normalise compliance issue in '%s': %s — skipping",
                                category,
                                exc,
                            )
                normalised_compliance[category] = validated
            else:
                logger.warning(
                    "Compliance category '%s' is not a list — skipping",
                    category,
                )

        # ── Assemble final result ─────────────────────────────────────────
        result = DesignResult(
            request_id=request.session_id,
            calculations=calculations,
            wire_sizing=normalised_wire,
            breaker_selections=normalised_breakers,
            conduit_sizing=normalised_conduit,
            compliance_report=normalised_compliance,
            grouped_circuits=grouped_circuits,
            warnings=warnings or [],
            errors=errors or [],
            completed_at=_utc_now(),
        )

        logger.info(
            "DesignResult built: request_id=%s, "
            "%d circuits, %d wire sizing entries, "
            "%d breaker entries, %d compliance categories, "
            "%d warnings, %d errors",
            result.request_id,
            len(result.grouped_circuits),
            len(result.wire_sizing),
            len(result.breaker_selections),
            len(result.compliance_report),
            len(result.warnings),
            len(result.errors),
        )

        return result
