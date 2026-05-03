"""kA rating injector — enforces minimum interrupting capacity for main breakers.

ตัวปรับพิกัด kA ขั้นต่ำของเบรกเกอร์ใหญ่ตามระยะทางจากหม้อแปลง

This injector runs AFTER breaker selection to ensure the main breaker's
interrupting rating (kA) meets the minimum requirement based on the
distance from the utility transformer to the building.

Closer to the transformer → higher available fault current → higher kA required.

References:
    NEC Article 110.9 — Interrupting ratings
    NEC Article 110.10 — Circuit impedance and other characteristics
    IEC 60947-2 — Circuit-breakers (making and breaking capacity)
    วสท. 2564 หมวด 5.1 — พิกัดการตัดกระแสลัดวงจรของเบรกเกอร์
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from ..models.contracts import BreakerSelection, BreakerType, DesignResult

logger = logging.getLogger(__name__)


class KaRatingInjector:
    """Enforces minimum kA ratings for main breakers based on transformer distance.

    ปรับพิกัด kA ของเบรกเกอร์ใหญ่ตามระยะทางจากหม้อแปลง

    Minimum kA requirements (rule-of-thumb for LV installations):

        distance_to_transformer  |  Min kA
        -------------------------|---------
        < 50 m                   |   10 kA
        50 – 100 m               |    6 kA
        > 100 m                  |    6 kA

    These values are conservative estimates. For precise SCC (short-circuit
    current) calculations, the user should supply transformer impedance data.
    """

    # ── kA requirements by transformer distance ───────────────────────────────
    # ค่า kA ขั้นต่ำตามระยะทางจากหม้อแปลง (เมตร)
    KA_REQUIREMENTS: Dict[str, int] = {
        "less_than_50m": 10,
        "50_100m": 6,
        "more_than_100m": 6,
    }

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def inject(self, result: DesignResult, site_context: Dict[str, Any]) -> DesignResult:
        """Enforce minimum kA rating on all main breakers.

        บังคับพิกัด kA ขั้นต่ำบนเบรกเกอร์ใหญ่ทุกตัว

        Scans all entries in *result.breaker_selections*. For each entry whose
        breaker_type == MAIN:

          1. Compute minimum required kA from distance_to_transformer.
          2. If current ka_rating < required, upgrade ka_rating.
          3. Add a warning message to result.warnings.

        Args:
            result: The DesignResult to modify in place.
            site_context: Dictionary containing at least:
                - "distance_to_transformer" (float | None): distance in meters.

        Returns:
            The same DesignResult instance (modified in place).
        """
        distance = self._resolve_distance(site_context)
        required_ka = self._required_ka(distance)

        upgraded_count = 0
        for key, breaker in result.breaker_selections.items():
            if breaker.breaker_type != BreakerType.MAIN:
                continue

            current_ka = breaker.ka_rating or 0.0
            if current_ka < required_ka:
                breaker.ka_rating = float(required_ka)
                upgraded_count += 1

                msg = (
                    f"Main breaker '{key}' kA rating upgraded: "
                    f"{current_ka} kA → {required_ka} kA "
                    f"(distance to transformer = {distance:.1f} m, "
                    f"minimum required = {required_ka} kA)"
                )
                logger.warning(msg)
                result.warnings.append(msg)
            else:
                logger.debug(
                    "Main breaker '%s' kA rating OK: %.1f kA ≥ %d kA",
                    key,
                    current_ka,
                    required_ka,
                )

        if upgraded_count == 0:
            # Count how many MAIN breakers we checked
            main_count = sum(
                1 for b in result.breaker_selections.values()
                if b.breaker_type == BreakerType.MAIN
            )
            if main_count > 0:
                logger.info(
                    "All %d main breaker(s) already meet kA requirement (≥%d kA)",
                    main_count,
                    required_ka,
                )
            else:
                logger.info("No main breakers found in result — no kA enforcement needed")

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _resolve_distance(self, site_context: Dict[str, Any]) -> float:
        """Extract and validate distance_to_transformer from site context.

        ดึงค่าระยะทางจากหม้อแปลงจากบริบทสถานที่

        Args:
            site_context: Site context dictionary.

        Returns:
            Distance in meters. Defaults to 200.0 (conservative — farthest)
            if not provided.
        """
        distance = site_context.get("distance_to_transformer")

        if distance is None:
            logger.info(
                "distance_to_transformer not provided — assuming >100 m (6 kA minimum)"
            )
            return 200.0

        try:
            dist = float(distance)
        except (TypeError, ValueError):
            logger.warning(
                "Invalid distance_to_transformer=%r — assuming >100 m",
                distance,
            )
            return 200.0

        if dist < 0.0:
            logger.warning(
                "Negative distance_to_transformer=%.1f — clamping to 0",
                dist,
            )
            return 0.0

        return dist

    def _required_ka(self, distance_m: float) -> int:
        """Determine minimum kA rating based on transformer distance.

        หาพิกัด kA ขั้นต่ำตามระยะทางจากหม้อแปลง

        Args:
            distance_m: Distance in meters.

        Returns:
            Minimum interrupting rating in kA.
        """
        if distance_m < 50.0:
            return self.KA_REQUIREMENTS["less_than_50m"]  # 10 kA
        elif distance_m <= 100.0:
            return self.KA_REQUIREMENTS["50_100m"]  # 6 kA
        else:
            return self.KA_REQUIREMENTS["more_than_100m"]  # 6 kA
