"""Derating injector — adjusts loads based on environmental factors BEFORE wire sizing.

ตัวปรับลดทอนโหลดตามปัจจัยแวดล้อม ก่อนการคำนวณขนาดสายไฟฟ้า

This injector applies:
  - Temperature derating based on installation area (ambient temp proxy)
  - Conduit grouping derating based on number of conduits grouped together

These factors multiply into a combined derating coefficient that is applied
to each load's *power_watts* (or equivalently its current) before the wire
sizer and breaker selector run.

References:
    NEC Table 310.15(B)(1) — Ambient temperature correction factors
    NEC Table 310.15(B)(3)(a) — Adjustment factors for more than 3 current-carrying conductors
    NEC Article 310.15(C)(1) — Raceways and cables exposed to sunlight on rooftops
    IEC 60364-5-52 — Current-carrying capacity in installation conditions
    วสท. 2564 หมวด 2.3 — การลดทอนพิกัดกระแสของสายไฟฟ้า
"""

from __future__ import annotations

import logging
from typing import Dict, List

from ..models.contracts import LoadSpec

logger = logging.getLogger(__name__)


class DeratingInjector:
    """Adjusts loads based on environmental factors BEFORE wire sizing.

    ปรับค่าโหลดตามปัจจัยแวดล้อม ก่อนการคำนวณขนาดสายไฟฟ้า

    Temperature factors approximate the ambient temperature correction per
    NEC Table 310.15(B)(1) mapped to installation zone categories.
    Grouping factors approximate NEC Table 310.15(B)(3)(a) for number of
    current-carrying conductors in a raceway or cable.

    Typical pipeline position: BEFORE wire sizing / breaker selection.
    """

    # ── Temperature factors by installation area ──────────────────────────────
    # ค่าลดทอนอุณหภูมิตามลักษณะพื้นที่ติดตั้ง
    #   "indoor"      → 30 °C ambient, factor = 1.00  (no correction needed)
    #   "high_temp"   → 50 °C ambient, factor = 0.80  (e.g. rooftop, boiler room)
    #   "outdoor"     → 40 °C ambient, factor = 0.90
    #   "underground" → 25 °C ambient, factor = 0.70  (lower amb. but soil thermal
    #                                                   resistivity may dominate)
    TEMP_FACTORS: Dict[str, float] = {
        "indoor": 1.0,
        "high_temp": 0.8,
        "outdoor": 0.9,
        "underground": 0.7,
    }

    # ── Conduit grouping factors ──────────────────────────────────────────────
    # ค่าลดทอนการร้อยสายร่วมกัน (Grouping factor)
    #   "1"    → 1 conduit                                  → 1.00
    #   "2-3"  → 2–3 conduits grouped                       → 0.85
    #   "4-6"  → 4–6 conduits grouped                       → 0.75
    GROUPING_FACTORS: Dict[str, float] = {
        "1": 1.0,
        "2-3": 0.85,
        "4-6": 0.75,
    }

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def inject(self, loads: List[LoadSpec], site_context: dict) -> List[LoadSpec]:
        """Apply derating factors to all loads.

        ปรับลดทอนกำลังโหลดตามปัจจัยอุณหภูมิและการร้อยสายร่วมกัน

        Args:
            loads: List of LoadSpec objects to derate / รายการโหลดที่จะลดทอน
            site_context: Dictionary containing at least:
                - "installation_area" (str): one of TEMP_FACTORS keys
                - "conduit_grouping" (int): number of grouped conduits

        Returns:
            Same list of LoadSpec objects, modified IN PLACE with derated
            power_watts.
            รายการโหลดเดียวกันที่ถูกแก้ไข IN PLACE

        Raises:
            ValueError: If combined derating factor is zero (would erase all load).
        """
        temp_factor = self._resolve_temperature_factor(site_context)
        grouping_factor = self._resolve_grouping_factor(site_context)
        combined = temp_factor * grouping_factor

        if combined <= 0.0:
            raise ValueError(
                f"Combined derating factor is {combined:.3f} — cannot be zero or "
                f"negative. temp_factor={temp_factor}, grouping_factor={grouping_factor}"
            )

        logger.info(
            "Derating factors: temp=%.3f, grouping=%.3f, combined=%.3f — "
            "applying to %d load(s)",
            temp_factor,
            grouping_factor,
            combined,
            len(loads),
        )

        modified_count = 0
        for load in loads:
            original_power = load.power_watts
            derated_power = original_power * combined
            # Round to 2 decimal places to avoid floating-point noise
            load.power_watts = round(derated_power, 2)

            logger.debug(
                "Derated load %s: %.2f W → %.2f W (factor=%.3f)",
                load.load_id,
                original_power,
                load.power_watts,
                combined,
            )
            modified_count += 1

        logger.info("Derated %d/%d loads", modified_count, len(loads))
        return loads

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _resolve_temperature_factor(self, site_context: dict) -> float:
        """Determine temperature derating factor from site context.

        หาค่าลดทอนอุณหภูมิจากบริบทของสถานที่ติดตั้ง

        Args:
            site_context: Site context dictionary.

        Returns:
            Temperature derating factor (1.0 = no derating).
        """
        area: str | None = site_context.get("installation_area")
        if area is None:
            logger.debug("No installation_area in context — assuming indoor (factor=1.0)")
            return 1.0

        factor = self.TEMP_FACTORS.get(area)
        if factor is None:
            logger.warning(
                "Unknown installation_area '%s' — valid values: %s. "
                "Defaulting to 1.0 (no temp derating).",
                area,
                list(self.TEMP_FACTORS.keys()),
            )
            return 1.0

        return factor

    def _resolve_grouping_factor(self, site_context: dict) -> float:
        """Determine conduit grouping derating factor from site context.

        หาค่าลดทอนการร้อยสายร่วมกันจากบริบทของสถานที่ติดตั้ง

        Uses the *conduit_grouping* integer to select a factor bucket:
          - 0 or None → 1 conduit (factor = 1.0)
          - 1         → "1"
          - 2–3       → "2-3"
          - 4–6       → "4-6"
          - ≥ 7       → clamped to "4-6" with a warning

        Args:
            site_context: Site context dictionary.

        Returns:
            Grouping derating factor (1.0 = no derating).
        """
        group_count: int | None = site_context.get("conduit_grouping")

        if group_count is None or group_count <= 0:
            logger.debug(
                "No conduit_grouping in context or zero — assuming 1 conduit (factor=1.0)"
            )
            return 1.0

        if group_count == 1:
            bucket = "1"
        elif group_count <= 3:
            bucket = "2-3"
        elif group_count <= 6:
            bucket = "4-6"
        else:
            logger.warning(
                "conduit_grouping=%d exceeds table max (6) — clamping to '4-6' factor",
                group_count,
            )
            bucket = "4-6"

        factor = self.GROUPING_FACTORS[bucket]
        logger.debug(
            "Grouping: %d conduit(s) → bucket '%s' → factor=%.2f",
            group_count,
            bucket,
            factor,
        )
        return factor
