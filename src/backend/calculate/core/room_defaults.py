"""Room default outlet counts per room type.

ค่าเริ่มต้นจำนวนเต้ารับตามประเภทห้อง
อ้างอิงตามมาตรฐาน วสท. 2564 และ NEC 210.52

References:
    NEC Article 210.52 — Dwelling unit receptacle outlets
    วสท. 2564 หมวด 3.2 — วงจรย่อยสำหรับเต้ารับ
"""

from __future__ import annotations

import logging
from typing import Dict, List

from ..models.contracts import LoadSpec, LoadType, RoomSpec, VoltageType

logger = logging.getLogger(__name__)

# ── Default number of 16A socket outlets per room type ─────────────────────────
# จำนวนเต้ารับ 16A เริ่มต้นตามประเภทห้อง


class RoomDefaults:
    """Default outlet counts per room type (วสท. standard).

    ค่าเริ่มต้นจำนวนเต้ารับตามประเภทห้อง มาตรฐาน วสท. 2564

    Typical usage::

        rd = RoomDefaults()
        outlets = rd.auto_fill_outlets(rooms)
        # outlets is a list of LoadSpec for receptacles
    """

    # ── Default outlet count per room type ─────────────────────────────────
    # จำนวนเต้ารับเริ่มต้นตามประเภทห้อง
    OUTLET_COUNT: Dict[str, int] = {
        "bedroom": 2,
        "living": 4,
        "kitchen": 3,
        "bathroom": 1,
        "storage": 1,
        "exterior": 1,
        "balcony": 1,
        "garage": 2,
    }

    # ── Default power per outlet (watts) ─────────────────────────────────
    # NEC 220.44: each receptacle is counted at 180 VA for commercial,
    # but for residential we use standard 16 A × 230 V × PF per outlet.
    _RECEPTACLE_POWER_WATTS: float = 160.0  # 16 A × 230 V × 0.85 PF ≈ 160 W per outlet

    def __init__(self) -> None:
        """Initialise the room defaults calculator.

        เตรียมค่าคงที่สำหรับเติมเต้ารับตามประเภทห้อง
        """
        logger.debug("RoomDefaults initialised")

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def auto_fill_outlets(self, rooms: List[RoomSpec]) -> List[LoadSpec]:
        """Generate receptacle LoadSpec items for each room.

        สร้างโหลดเต้ารับ (LoadSpec) สำหรับแต่ละห้องโดยอัตโนมัติ

        For each room, this method creates ONE LoadSpec representing
        ALL receptacles in that room. The number of receptacles is
        determined by the OUTLET_COUNT for the room type.

        Args:
            rooms: List of RoomSpec objects defining each space.
                   รายการห้องในโครงการ

        Returns:
            List of LoadSpec objects (one per room) for receptacles.
            รายการโหลดเต้ารับสำหรับแต่ละห้อง
        """
        loads: List[LoadSpec] = []

        for room in rooms:
            outlet_count = self.OUTLET_COUNT.get(room.room_type, 1)
            power_per_outlet = self._RECEPTACLE_POWER_WATTS

            # Skip bathroom receptacles — they are handled by the
            # grouper as separate dedicated circuits. But we still
            # generate the LoadSpec for completeness; the grouper
            # will decide grouping.
            load = LoadSpec(
                load_id=f"L-outlet-{room.room_id}",
                room_id=room.room_id,
                qty=outlet_count,
                power_watts=power_per_outlet,
                load_type=LoadType.RECEPTACLE,
                voltage=VoltageType.SINGLE_PHASE_230V,
                is_continuous=False,
                power_factor=0.85,
                floor=room.floor,
                branch_distance_m=None,
            )
            loads.append(load)

            logger.debug(
                "Outlet auto-fill: room=%s (%s), outlets=%d, "
                "%.0f W each → total=%.0f W",
                room.room_id,
                room.room_type,
                outlet_count,
                power_per_outlet,
                outlet_count * power_per_outlet,
            )

        logger.info(
            "RoomDefaults.auto_fill_outlets: generated %d receptacle loads for %d rooms",
            len(loads),
            len(rooms),
        )
        return loads
