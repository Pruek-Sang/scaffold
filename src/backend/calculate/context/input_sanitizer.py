"""Input sanitizer — pre-flight validation of DesignRequest before pipeline execution.

ตัวตรวจสอบความถูกต้องของคำขอออกแบบ ก่อนเข้าสู่กระบวนการคำนวณ

This injector validates the DesignRequest BEFORE any core calculation runs.
It checks:

  1. Load validity: all load_ids are unique, power_watts > 0, qty > 0.
  2. Room existence: every load.room_id refers to a room in the request.
  3. Total residential load ≤ MAX_RESIDENTIAL_LOAD_KW (วสท. 2564 guideline).
  4. Room count per floor ≤ MAX_ROOMS_PER_FLOOR.
  5. HVAC / AC loads per room ≤ MAX_AC_PER_ROOM.
  6. Panel references: every load referenced in panel.feeds exists.

Returns a dict with is_valid, errors (list), warnings (list) — the
pipeline should abort execution if is_valid is False.

References:
    NEC Article 220 — Load calculations
    วสท. 2564 หมวด 3 — การคำนวณโหลด
    วสท. 2564 หมวด 7.1 — ข้อกำหนดทั่วไปของตู้ไฟฟ้า
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any, Dict, List

from ..models.contracts import DesignRequest, LoadType

logger = logging.getLogger(__name__)


class InputSanitizer:
    """Pre-flight validation of DesignRequest before pipeline execution.

    ตรวจสอบความถูกต้องของคำขอออกแบบก่อนการคำนวณ

    Limits (วสท. 2564 residential thumb-rules):
        - MAX_RESIDENTIAL_LOAD_KW: 30.0 kW
        - MAX_ROOMS_PER_FLOOR: 20
        - MAX_AC_PER_ROOM: 2
    """

    # ── Validation limits ────────────────────────────────────────────────────
    # ค่าจำกัดตามมาตรฐานวสท. 2564 และแนวปฏิบัติที่ดี
    MAX_RESIDENTIAL_LOAD_KW: float = 30.0
    MAX_ROOMS_PER_FLOOR: int = 20
    MAX_AC_PER_ROOM: int = 2

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def sanitize(self, request: DesignRequest) -> Dict[str, Any]:
        """Run all validation checks on a DesignRequest.

        ตรวจสอบความถูกต้องของ DesignRequest ทั้งหมด

        Args:
            request: The DesignRequest to validate.

        Returns:
            Dict with keys:
                - is_valid (bool): True if no errors (warnings alone are OK).
                - errors (List[str]): Critical issues that block calculation.
                - warnings (List[str]): Non-critical issues.
        """
        errors: List[str] = []
        warnings: List[str] = []

        self._validate_load_uniqueness(request, errors)
        self._validate_load_power(request, errors)
        self._validate_load_qty(request, errors)
        self._validate_room_existence(request, errors)
        self._validate_total_load(request, warnings)
        self._validate_rooms_per_floor(request, warnings)
        self._validate_ac_per_room(request, warnings)
        self._validate_panel_feeds(request, errors, warnings)

        is_valid = len(errors) == 0

        if is_valid:
            logger.info(
                "InputSanitizer: request '%s' passed all %d checks "
                "(errors=%d, warnings=%d)",
                request.session_id,
                len(errors) + len(warnings),
                len(errors),
                len(warnings),
            )
        else:
            logger.error(
                "InputSanitizer: request '%s' FAILED (%d error(s), %d warning(s))",
                request.session_id,
                len(errors),
                len(warnings),
            )
            for e in errors:
                logger.error("  Sanitizer error: %s", e)

        return {
            "is_valid": is_valid,
            "errors": errors,
            "warnings": warnings,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal validation methods
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _validate_load_uniqueness(
        request: DesignRequest,
        errors: List[str],
    ) -> None:
        """Check that all load_ids are unique.

        ตรวจสอบว่า load_id ทั้งหมดไม่ซ้ำกัน

        Args:
            request: DesignRequest to check.
            errors: Accumulated error list (appended in place).
        """
        ids = [load.load_id for load in request.loads]
        duplicates = {lid for lid, count in Counter(ids).items() if count > 1}
        if duplicates:
            errors.append(
                f"Duplicate load_ids found: {', '.join(sorted(duplicates))}. "
                f"Each load must have a unique load_id."
            )

    @staticmethod
    def _validate_load_power(
        request: DesignRequest,
        errors: List[str],
    ) -> None:
        """Check that all loads have positive power_watts.

        ตรวจสอบว่าโหลดทุกตัวมีกำลังไฟฟ้ามากกว่า 0

        Args:
            request: DesignRequest to check.
            errors: Accumulated error list (appended in place).
        """
        for load in request.loads:
            if load.power_watts <= 0:
                errors.append(
                    f"Load '{load.load_id}' has invalid power_watts={load.power_watts}. "
                    f"Power must be positive (> 0 W)."
                )

    @staticmethod
    def _validate_load_qty(
        request: DesignRequest,
        errors: List[str],
    ) -> None:
        """Check that all loads have positive quantity.

        ตรวจสอบว่าโหลดทุกตัวมีจำนวนมากกว่า 0

        Args:
            request: DesignRequest to check.
            errors: Accumulated error list (appended in place).
        """
        for load in request.loads:
            if load.qty <= 0:
                errors.append(
                    f"Load '{load.load_id}' has invalid qty={load.qty}. "
                    f"Quantity must be positive (> 0)."
                )

    @staticmethod
    def _validate_room_existence(
        request: DesignRequest,
        errors: List[str],
    ) -> None:
        """Check that every load.room_id refers to an existing room.

        ตรวจสอบว่า room_id ในโหลดทุกตัวมีอยู่ในรายการห้อง

        Args:
            request: DesignRequest to check.
            errors: Accumulated error list (appended in place).
        """
        room_ids = {room.room_id for room in request.rooms}
        for load in request.loads:
            if load.room_id not in room_ids:
                errors.append(
                    f"Load '{load.load_id}' references room_id='{load.room_id}' "
                    f"which does not exist in the rooms list. "
                    f"Available rooms: {sorted(room_ids) if room_ids else '(none)'}."
                )

    @staticmethod
    def _validate_total_load(
        request: DesignRequest,
        warnings: List[str],
    ) -> None:
        """Check that total residential load does not exceed maximum.

        ตรวจสอบว่าโหลดรวมไม่เกินค่าสูงสุดที่กำหนด

        The limit applies loosely as a sanity check — exceeding it triggers
        a warning, not an error, because non-residential buildings may
        legitimately exceed 30 kW.

        Args:
            request: DesignRequest to check.
            warnings: Accumulated warning list (appended in place).
        """
        total_watts = sum(load.power_watts * load.qty for load in request.loads)
        total_kw = total_watts / 1000.0

        if total_kw > InputSanitizer.MAX_RESIDENTIAL_LOAD_KW:
            warnings.append(
                f"Total load {total_kw:.2f} kW exceeds recommended maximum "
                f"of {InputSanitizer.MAX_RESIDENTIAL_LOAD_KW:.1f} kW for "
                f"residential installations (วสท. 2564). "
                f"Verify building type is commercial/industrial or "
                f"reduce connected load."
            )

    @staticmethod
    def _validate_rooms_per_floor(
        request: DesignRequest,
        warnings: List[str],
    ) -> None:
        """Check that no floor has an excessive number of rooms.

        ตรวจสอบว่าไม่มีชั้นไหนมีห้องเกินจำนวนสูงสุดที่กำหนด

        Args:
            request: DesignRequest to check.
            warnings: Accumulated warning list (appended in place).
        """
        floor_counts: Counter[int] = Counter()
        for room in request.rooms:
            floor_counts[room.floor] += 1

        for floor, count in floor_counts.items():
            if count > InputSanitizer.MAX_ROOMS_PER_FLOOR:
                warnings.append(
                    f"Floor {floor} has {count} rooms, which exceeds the "
                    f"recommended maximum of {InputSanitizer.MAX_ROOMS_PER_FLOOR} "
                    f"rooms per floor. Consider splitting into multiple "
                    f"floors or distribution boards."
                )

    @staticmethod
    def _validate_ac_per_room(
        request: DesignRequest,
        warnings: List[str],
    ) -> None:
        """Check that no room has more than the recommended number of AC units.

        ตรวจสอบว่าไม่มีห้องไหนมีเครื่องปรับอากาศเกินจำนวนสูงสุดที่แนะนำ

        Args:
            request: DesignRequest to check.
            warnings: Accumulated warning list (appended in place).
        """
        room_ac_count: Counter[str] = Counter()
        for load in request.loads:
            if load.load_type == LoadType.HVAC:
                room_ac_count[load.room_id] += load.qty

        for room_id, count in room_ac_count.items():
            if count > InputSanitizer.MAX_AC_PER_ROOM:
                # Find room name for better messaging
                room_name = next(
                    (r.name for r in request.rooms if r.room_id == room_id),
                    room_id,
                )
                warnings.append(
                    f"Room '{room_name}' ({room_id}) has {count} HVAC/AC "
                    f"unit(s), exceeding the recommended maximum of "
                    f"{InputSanitizer.MAX_AC_PER_ROOM} per room. "
                    f"Verify load configuration."
                )

    @staticmethod
    def _validate_panel_feeds(
        request: DesignRequest,
        errors: List[str],
        warnings: List[str],
    ) -> None:
        """Check that every load_id referenced in panel.feeds exists.

        ตรวจสอบว่า load_id ที่อ้างถึงใน panel.feeds มีอยู่จริง

        Args:
            request: DesignRequest to check.
            errors: Accumulated error list (appended in place).
            warnings: Accumulated warning list (appended in place).
        """
        load_ids = {load.load_id for load in request.loads}
        panel_ids = {panel.id for panel in request.panels}

        for panel in request.panels:
            for feed_id in panel.feeds:
                if feed_id not in load_ids:
                    errors.append(
                        f"Panel '{panel.id}' references feed load_id='{feed_id}' "
                        f"which does not exist in the loads list."
                    )

        # Check for orphaned loads (no panel feeds them)
        fed_loads = set()
        for panel in request.panels:
            fed_loads.update(panel.feeds)

        orphaned = load_ids - fed_loads
        if orphaned:
            warnings.append(
                f"The following load(s) are not fed by any panel: "
                f"{', '.join(sorted(orphaned))}. They will not be "
                f"included in circuit grouping."
            )

        # Check panels reference themselves (circular)
        for panel in request.panels:
            if panel.id in panel.feeds:
                warnings.append(
                    f"Panel '{panel.id}' references itself in its feeds list — "
                    f"this is likely a configuration error."
                )

        # Suggest adding panels if none exist but loads are present
        if request.loads and not request.panels:
            warnings.append(
                "No panels defined in the request. Circuit grouping and "
                "breaker selection will be limited. Consider defining "
                "at least one panel."
            )
