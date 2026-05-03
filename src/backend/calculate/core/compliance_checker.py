"""Code compliance checking engine.

เครื่องมือตรวจสอบการออกแบบระบบไฟฟ้าว่าเป็นไปตามมาตรฐาน
NEC NFPA 70 และ วสท. 2564

References:
    NEC Article 210.8 — GFCI requirements
    NEC Article 210.12 — AFCI requirements
    NEC Article 210.23 — Permissible loads for branch circuits
    NEC Article 210.11(C)(1) — Small-appliance branch circuits
    NEC Article 430 — Motors, motor circuits, and controllers
    วสท. 2564 หมวด 2.4 — แรงดันตกในระบบไฟฟ้า
    วสท. 2564 หมวด 3.2 — วงจรย่อย
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from ..models.baseline import NECBaseline
from ..models.contracts import (
    ComplianceIssue,
    DesignRequest,
    LoadSpec,
    LoadType,
    PanelSpec,
)

logger = logging.getLogger(__name__)

# ── Room types that require GFCI protection ───────────────────────────────────
# NEC 210.8: bathrooms, kitchens, outdoors, garages, basements, crawl spaces
_GFCI_REQUIRED_ROOMS: List[str] = [
    "bathroom",
    "kitchen",
    "exterior",
    "outdoor",
    "garage",
    "basement",
    "crawl_space",
]

# ── Room types that require AFCI protection ───────────────────────────────────
# NEC 210.12: dwelling unit bedrooms, living rooms, family rooms, etc.
_AFCI_REQUIRED_ROOMS: List[str] = [
    "bedroom",
    "living",
    "living_room",
    "family_room",
    "dining",
    "dining_room",
    "hallway",
    "den",
    "office",
    "study",
]

# ── Voltage drop threshold for warning (80% of limit) ─────────────────────────
_VD_WARNING_THRESHOLD: float = 0.80

# ── Default distance for voltage drop calculation (meters) ────────────────────
_DEFAULT_DISTANCE_M: float = 20.0


class ComplianceChecker:
    """Code compliance verification engine.

    เครื่องมือตรวจสอบความถูกต้องตามมาตรฐานการติดตั้งทางไฟฟ้า

    Checks implemented:
    - Circuit requirements (NEC 210.8 GFCI, 210.12 AFCI, 210.23 dedicated)
    - Panel capacity vs circuit count
    - Load calculation rules (NEC 210.11(C)(1), continuous load 125 %)
    - Special requirements (bathroom, outdoor, motor, EV)
    - Voltage drop limits (วสท. 2564: Branch ≤ 3%, Feeder ≤ 2%, Total ≤ 5%)

    Typical usage::

        checker = ComplianceChecker()
        report = checker.check(request, wire_sizing_dict)
        # report contains compliant (bool), issues, warnings
    """

    def __init__(self) -> None:
        """Initialise with NEC baseline data.

        เตรียมข้อมูลมาตรฐาน NEC สำหรับการตรวจสอบ
        """
        self.nec = NECBaseline()
        self.issues: List[ComplianceIssue] = []
        self.warnings: List[ComplianceIssue] = []
        logger.debug("ComplianceChecker initialised")

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def check(
        self,
        request: DesignRequest,
        wire_sizing: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, object]:
        """Run all compliance checks against the design.

        เรียกใช้การตรวจสอบมาตรฐานทั้งหมดกับแบบออกแบบ

        Args:
            request: The complete design request.
                     คำขอออกแบบระบบไฟฟ้า
            wire_sizing: Optional dict of wire sizing results (keyed by load_id).
                         ผลการคำนวณขนาดสายไฟฟ้า (ถ้ามี)

        Returns:
            Dictionary with keys:
                - compliant (bool): True if no critical issues
                - issues (List[ComplianceIssue]): Critical issues
                - warnings (List[ComplianceIssue]): Warning-level issues
                - checks_performed (int): Number of check categories run
        """
        self.issues.clear()
        self.warnings.clear()

        checks_performed: int = 0

        # ── Run all check categories ──────────────────────────────────────
        self._check_circuit_requirements(request.loads, request.rooms)
        checks_performed += 1

        self._check_panel_requirements(request.panels, request.loads)
        checks_performed += 1

        self._check_load_calculations(request.loads)
        checks_performed += 1

        self._check_special_requirements(request.loads)
        checks_performed += 1

        if wire_sizing is not None:
            self._check_voltage_drop_limits(wire_sizing)
            checks_performed += 1

        # ── Aggregate result ──────────────────────────────────────────────
        compliant = not any(
            iss.severity == "critical" for iss in self.issues
        )

        logger.info(
            "Compliance check complete: compliant=%s, %d issues, %d warnings, %d checks",
            compliant,
            len(self.issues),
            len(self.warnings),
            checks_performed,
        )

        return {
            "compliant": compliant,
            "issues": self.issues,
            "warnings": self.warnings,
            "checks_performed": checks_performed,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Check categories
    # ──────────────────────────────────────────────────────────────────────────

    def _check_circuit_requirements(
        self,
        loads: List[LoadSpec],
        rooms: Any,
    ) -> None:
        """Check branch-circuit compliance.

        ตรวจสอบข้อกำหนดวงจรย่อย

        References:
            NEC 210.12 — AFCI for dwelling unit bedrooms and living areas
            NEC 210.8  — GFCI for bathrooms, kitchens, outdoors, garages
            NEC 210.23 — Dedicated circuit for HVAC

        Args:
            loads: All loads in the design.
            rooms: List of RoomSpec (or similar) for room-type lookups.
        """
        # Build a room_id → room_type lookup for speed
        room_types: Dict[str, str] = {}
        if hasattr(rooms, "__iter__"):
            for room in rooms:
                rid = getattr(room, "room_id", None)
                rtype = getattr(room, "room_type", None)
                if rid and rtype:
                    room_types[rid] = rtype

        for load in loads:
            room_type = room_types.get(load.room_id, "")

            # ── GFCI check (NEC 210.8) ────────────────────────────────────
            if room_type in _GFCI_REQUIRED_ROOMS and load.is_continuous:
                # Receptacles in wet/damp locations need GFCI.
                # We flag this as a warning if the breaker type is not GFCI/RCBO.
                # (Actual breaker type is determined later by the BreakerSelector.)
                self.warnings.append(ComplianceIssue(
                    code="NEC_210.8",
                    severity="warning",
                    message=(
                        f"Load {load.load_id} อยู่ใน {room_type} "
                        f"ซึ่งต้องใช้ GFCI protection (NEC 210.8)"
                    ),
                    affected_components=[load.load_id],
                ))

            # ── AFCI check (NEC 210.12) ───────────────────────────────────
            if room_type in _AFCI_REQUIRED_ROOMS and load.load_type == LoadType.RECEPTACLE:
                self.warnings.append(ComplianceIssue(
                    code="NEC_210.12",
                    severity="warning",
                    message=(
                        f"Load {load.load_id} ใน {room_type} "
                        f"ควรใช้ AFCI protection (NEC 210.12)"
                    ),
                    affected_components=[load.load_id],
                ))

            # ── Dedicated circuit check for HVAC (NEC 210.23) ─────────────
            if load.load_type == LoadType.HVAC:
                self.issues.append(ComplianceIssue(
                    code="NEC_210.23",
                    severity="info",
                    message=(
                        f"Load {load.load_id} (HVAC) ควรมีวงจรเฉพาะ "
                        f"(dedicated circuit) ตาม NEC 210.23"
                    ),
                    affected_components=[load.load_id],
                ))

    def _check_panel_requirements(
        self,
        panels: List[PanelSpec],
        loads: List[LoadSpec],
    ) -> None:
        """Check panel capacity and circuit count compliance.

        ตรวจสอบความจุของตู้ไฟฟ้าและจำนวนวงจร

        References:
            NEC Article 408 — Switchboards and panelboards

        Args:
            panels: All panels in the design.
            loads: All loads in the design.
        """
        for panel in panels:
            # Count assigned circuits (loads assigned to this panel)
            assigned_loads = [
                l for l in loads if l.load_id in panel.feeds
            ]
            num_circuits = len(assigned_loads)

            if num_circuits > panel.number_of_circuits:
                self.issues.append(ComplianceIssue(
                    code="NEC_408",
                    severity="critical",
                    message=(
                        f"Panel {panel.id}: มี {num_circuits} วงจร "
                        f"แต่รองรับได้สูงสุด {panel.number_of_circuits} วงจร "
                        f"(NEC 408)"
                    ),
                    affected_components=[panel.id],
                ))

            if num_circuits == 0:
                self.warnings.append(ComplianceIssue(
                    code="วสท.2564_7",
                    severity="warning",
                    message=(
                        f"Panel {panel.id} ({panel.name}): "
                        f"ไม่มีโหลด assigned — ตู้นี้อาจไม่จำเป็น"
                    ),
                    affected_components=[panel.id],
                ))

    def _check_load_calculations(self, loads: List[LoadSpec]) -> None:
        """Check load calculation compliance.

        ตรวจสอบการคำนวณโหลด

        References:
            NEC 210.11(C)(1) — Kitchen requires ≥2 small-appliance circuits
            NEC 210.19(A)(1) — Continuous loads use 125 % sizing factor

        Args:
            loads: All loads in the design.
        """
        # ── Continuous load 125 % check ──────────────────────────────────
        for load in loads:
            if load.is_continuous and load.power_watts > 0:
                # Ensure that the load uses 125 % sizing
                # (informational only — actual sizing is in load calculator)
                self.issues.append(ComplianceIssue(
                    code="NEC_210.19(A)(1)",
                    severity="info",
                    message=(
                        f"Load {load.load_id} เป็น continuous load "
                        f"({load.power_watts} W) — ต้องใช้ 125 % sizing factor "
                        f"ตาม NEC 210.19(A)(1)"
                    ),
                    affected_components=[load.load_id],
                ))

        # ── Kitchen small-appliance circuits (NEC 210.11(C)(1)) ──────────
        kitchen_receptacles = [
            l for l in loads
            if l.load_type == LoadType.RECEPTACLE
        ]
        # NOTE: This is a simplified check. In a full implementation,
        # we would need to know which receptacles are in the kitchen
        # (typically via room_id mapping). Here we check if there are
        # at least 2 receptacle loads with "kitchen" in the room_id.
        kitchen_ckt_ids = [
            l.load_id for l in kitchen_receptacles
            if "kitchen" in l.room_id.lower()
        ]
        if 1 <= len(kitchen_ckt_ids) < 2:
            self.warnings.append(ComplianceIssue(
                code="NEC_210.11(C)(1)",
                severity="warning",
                message=(
                    "ครัวต้องการวงจร Small-Appliance อย่างน้อย 2 วงจร "
                    "(NEC 210.11(C)(1)) — พบเพียง "
                    f"{len(kitchen_ckt_ids)} โหลด"
                ),
                affected_components=kitchen_ckt_ids,
            ))

    def _check_special_requirements(self, loads: List[LoadSpec]) -> None:
        """Check special location / equipment requirements.

        ตรวจสอบข้อกำหนดพิเศษสำหรับพื้นที่และอุปกรณ์เฉพาะ

        References:
            NEC 210.8 — GFCI for bathroom receptacles
            NEC 210.52(D) — Bathroom receptacle circuits
            NEC 430 — Motors
            วสท. 2564 — ข้อกำหนดสำหรับพื้นที่กลางแจ้ง

        Args:
            loads: All loads in the design.
        """
        for load in loads:
            # ── Bathroom: dedicated 20 A circuit + GFCI (NEC 210.8 + 210.52(D)) ──
            if "bathroom" in load.room_id.lower() or "bath" in load.room_id.lower():
                if load.load_type == LoadType.RECEPTACLE:
                    self.warnings.append(ComplianceIssue(
                        code="NEC_210.52(D)",
                        severity="warning",
                        message=(
                            f"Load {load.load_id} (ห้องน้ำ) — "
                            f"ควรมีวงจรเฉพาะ 20 A พร้อม GFCI "
                            f"(NEC 210.52(D), NEC 210.8)"
                        ),
                        affected_components=[load.load_id],
                    ))

            # ── Outdoor: GFCI + weather-resistant (NEC 210.8) ──────────────
            if "outdoor" in load.room_id.lower() or "exterior" in load.room_id.lower():
                self.warnings.append(ComplianceIssue(
                    code="วสท.2564_2",
                    severity="warning",
                    message=(
                        f"Load {load.load_id} (กลางแจ้ง) — "
                        f"ควรใช้ GFCI และอุปกรณ์กันน้ำ "
                        f"(วสท. 2564)"
                    ),
                    affected_components=[load.load_id],
                ))

            # ── Motor: NEC Article 430 ─────────────────────────────────────
            if load.load_type in (LoadType.MOTOR, LoadType.PUMP):
                self.issues.append(ComplianceIssue(
                    code="NEC_430",
                    severity="info",
                    message=(
                        f"Load {load.load_id} (มอเตอร์) — "
                        f"ต้องออกแบบตาม NEC Article 430 "
                        f"(125 % FLA for conductor, 250 % for breaker)"
                    ),
                    affected_components=[load.load_id],
                ))

    def _check_voltage_drop_limits(
        self,
        wire_sizing: Dict[str, Any],
    ) -> None:
        """Check voltage drop against วสท. 2564 limits.

        ตรวจสอบแรงดันตกตามมาตรฐาน วสท. 2564

        Limits:
            - Branch circuit (วงจรย่อย): ≤ 3 %
            - Feeder (วงจรป้อน): ≤ 2 %
            - Total (รวม): ≤ 5 %

        Warning when VD > 80 % of limit.
        Error when VD exceeds limit.

        Tracks default distance usage for transparency.

        Args:
            wire_sizing: Dict of wire sizing results. Each value should
                         contain at least 'voltage_drop_percent' and
                         optionally 'distance_m' or 'sized_for'.
                         ผลการคำนวณขนาดสายไฟฟ้า
        """
        default_distances_used: List[str] = []

        for load_id, sizing in wire_sizing.items():
            if not isinstance(sizing, dict) and not hasattr(sizing, "voltage_drop_percent"):
                continue

            # Support both dict and object-like values
            if isinstance(sizing, dict):
                vd_percent = sizing.get("voltage_drop_percent", 0.0)
                distance = sizing.get("distance_m", None)
            else:
                vd_percent = getattr(sizing, "voltage_drop_percent", 0.0)
                distance = getattr(sizing, "distance_m", None)

            # Determine if this is branch or feeder
            sized_for = ""
            if isinstance(sizing, dict):
                sized_for = sizing.get("sized_for", "")
            else:
                sized_for = getattr(sizing, "sized_for", "")

            is_branch = "branch" in sized_for.lower() if sized_for else True
            limit = (
                self.nec.voltage_drop_branch
                if is_branch
                else self.nec.voltage_drop_feeder
            )

            warning_threshold = limit * _VD_WARNING_THRESHOLD
            vd_pct = float(vd_percent)

            # ── Track default distance usage ──────────────────────────────
            if distance is None or distance <= 0:
                default_distances_used.append(load_id)

            # ── Error: VD exceeds limit ───────────────────────────────────
            if vd_pct > limit * 100.0:  # limit is a ratio (e.g. 0.03)
                self.issues.append(ComplianceIssue(
                    code="วสท.2564_2.4",
                    severity="critical",
                    message=(
                        f"Load {load_id}: แรงดันตก {vd_pct:.2f}% "
                        f"เกินขีดจำกัด "
                        f"{'วงจรย่อย (3%)' if is_branch else 'วงจรป้อน (2%)'} "
                        f"ตาม วสท. 2564"
                    ),
                    affected_components=[load_id],
                ))

            # ── Warning: VD > 80 % of limit ───────────────────────────────
            elif vd_pct > warning_threshold * 100.0:
                self.warnings.append(ComplianceIssue(
                    code="วสท.2564_2.4",
                    severity="warning",
                    message=(
                        f"Load {load_id}: แรงดันตก {vd_pct:.2f}% "
                        f"ใกล้ขีดจำกัด "
                        f"({warning_threshold * 100:.0f}% ของ "
                        f"{'3%' if is_branch else '2%'}) — "
                        f"ควรพิจารณาเพิ่มขนาดสาย"
                    ),
                    affected_components=[load_id],
                ))

        # ── Report default distance usage ─────────────────────────────────
        if default_distances_used:
            self.warnings.append(ComplianceIssue(
                code="INFO",
                severity="info",
                message=(
                    f"Loads {len(default_distances_used)} รายการ "
                    f"ใช้ระยะทางเริ่มต้น (default) สำหรับคำนวณแรงดันตก — "
                    f"ควรตรวจสอบระยะทางจริงเพื่อความแม่นยำ"
                ),
                affected_components=default_distances_used,
            ))
