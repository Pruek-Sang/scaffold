"""Lighting load auto-fill calculator based on room area and type.

คำนวณและเติมโหลดแสงสว่างอัตโนมัติตามพื้นที่และประเภทของห้อง
อ้างอิงตามมาตรฐาน วสท. 2564 และ NEC 220.42

References:
    NEC Article 220.42 — Lighting demand factors
    วสท. 2564 หมวด 3.2 — การคำนวณโหลดวงจรย่อย
    วสท. 2564 — มาตรฐานความสว่างสำหรับอาคารที่พักอาศัย (lux)
"""

from __future__ import annotations

import logging
from typing import Dict, List

from ..models.contracts import LoadSpec, LoadType, RoomSpec, VoltageType

logger = logging.getLogger(__name__)

# ── LED fixture power ratings (watts) by room type ─────────────────────────────
# กำลังไฟของหลอด LED ตามประเภทห้อง (วัตต์)
_LED_POWER: Dict[str, int] = {
    "bedroom": 10,
    "living": 20,
    "kitchen": 20,
    "bathroom": 10,
    "storage": 10,
    "exterior": 10,
    "balcony": 10,
    "garage": 20,
}

# ── Default power when room type is unrecognised ──────────────────────────────
_DEFAULT_LED_POWER: int = 10

# ── Maximum fixtures per room by type (sanity cap) ────────────────────────────
_MAX_FIXTURES: Dict[str, int] = {
    "bedroom": 6,
    "living": 8,
    "kitchen": 6,
    "bathroom": 4,
    "storage": 4,
    "exterior": 4,
    "balcony": 4,
    "garage": 6,
}
_DEFAULT_MAX_FIXTURES: int = 6


class LightingCalculator:
    """Auto-fill lighting loads based on room area and type (วสท. lux standards).

    เครื่องมือคำนวณและเติมโหลดแสงสว่างอัตโนมัติตามขนาดพื้นที่
    และประเภทของห้อง ตามมาตรฐาน วสท. 2564

    Typical usage::

        calc = LightingCalculator()
        lights = calc.auto_fill(rooms)
        # lights is a list of LoadSpec for each room's lighting
    """

    # ── Area per fixture (ตร.ม. ต่อ 1 หลอด) ────────────────────────────────
    AREA_PER_FIXTURE: Dict[str, float] = {
        "bedroom": 10.0,
        "living": 12.0,
        "kitchen": 6.0,
        "bathroom": 5.0,
        "storage": 15.0,
        "exterior": 20.0,
        "balcony": 10.0,
        "garage": 12.0,
    }

    # ── Fallback area per fixture for unknown room types ────────────────────
    _DEFAULT_AREA_PER_FIXTURE: float = 12.0

    def __init__(self) -> None:
        """Initialise the lighting calculator.

        เตรียมค่าคงที่สำหรับคำนวณโหลดแสงสว่าง
        """
        logger.debug("LightingCalculator initialised")

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def auto_fill(self, rooms: List[RoomSpec]) -> List[LoadSpec]:
        """Generate lighting LoadSpec items for each room.

        สร้างโหลดแสงสว่าง (LoadSpec) สำหรับแต่ละห้องโดยอัตโนมัติ

        Calculation logic:
        - Number of LED fixtures = room_area / AREA_PER_FIXTURE[room_type],
          rounded up.
        - Bathroom always gets at least 1 fixture.
        - Kitchen/living room → LED 20W, others → LED 10W.
        - Fixture count is capped at _MAX_FIXTURES per room type.

        Args:
            rooms: List of RoomSpec objects defining each space.
                   รายการห้องในโครงการ

        Returns:
            List of LoadSpec objects representing lighting loads.
            รายการโหลดแสงสว่างสำหรับแต่ละห้อง
        """
        loads: List[LoadSpec] = []
        room_type = type(rooms[0]) if rooms else None  # for type check only

        for room in rooms:
            fixture_count = self._calculate_fixture_count(room)
            led_power = _LED_POWER.get(room.room_type, _DEFAULT_LED_POWER)

            load = LoadSpec(
                load_id=f"L-light-{room.room_id}",
                room_id=room.room_id,
                qty=fixture_count,
                power_watts=float(led_power),
                load_type=LoadType.LIGHTING,
                voltage=VoltageType.SINGLE_PHASE_230V,
                is_continuous=False,
                power_factor=0.9,
                floor=room.floor,
                branch_distance_m=None,
            )
            loads.append(load)

            logger.debug(
                "Lighting auto-fill: room=%s (%s), area=%.1f m², "
                "fixtures=%d, %d W each → total=%.0f W",
                room.room_id,
                room.room_type,
                room.area_sqm,
                fixture_count,
                led_power,
                fixture_count * led_power,
            )

        logger.info(
            "LightingCalculator.auto_fill: generated %d lighting loads for %d rooms",
            len(loads),
            len(rooms),
        )
        return loads

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _calculate_fixture_count(self, room: RoomSpec) -> int:
        """Determine the number of LED fixtures for a given room.

        หาจำนวนหลอด LED สำหรับห้องที่กำหนด

        Formula:
            count = ceil(area / area_per_fixture)
            clamped to [1, _MAX_FIXTURES[room_type]].

        Special cases:
            - Bathroom: always at least 1 fixture.
            - Unknown room types: use _DEFAULT_AREA_PER_FIXTURE.

        Args:
            room: Room specification / ข้อกำหนดห้อง

        Returns:
            Number of LED fixtures (int)
            จำนวนหลอด LED
        """
        area_per = self.AREA_PER_FIXTURE.get(
            room.room_type, self._DEFAULT_AREA_PER_FIXTURE
        )

        if area_per <= 0:
            area_per = self._DEFAULT_AREA_PER_FIXTURE

        count = int(room.area_sqm / area_per)
        if room.area_sqm % area_per > 0:
            count += 1  # ceiling division

        # ── Minimum: bathroom always has at least 1 fixture ────────────────
        if room.room_type == "bathroom" and count < 1:
            count = 1

        # ── Sanity cap ─────────────────────────────────────────────────────
        max_fixtures = _MAX_FIXTURES.get(room.room_type, _DEFAULT_MAX_FIXTURES)
        if count > max_fixtures:
            logger.debug(
                "Room %s (%s): clipped fixture count from %d to %d (max=%d)",
                room.room_id,
                room.room_type,
                count,
                max_fixtures,
                max_fixtures,
            )
            count = max_fixtures

        if count < 1:
            count = 1

        return count
