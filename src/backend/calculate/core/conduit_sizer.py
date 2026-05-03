"""Conduit sizing module for SCAFFOLD Electrical Calculation Engine.

โมดูลคำนวณขนาดท่อร้อยสายไฟฟ้าตามมาตรฐาน NEC และ วสท. 2564

References:
    NEC Chapter 9, Table 1 — Maximum fill percentages for conductors
    NEC Chapter 9, Table 4 — Conduit dimensions and internal areas
    NEC Chapter 9, Table 5 — Dimensions of insulated conductors
    วสท. 2564 หมวด 4 — การเลือกขนาดท่อร้อยสายไฟฟ้า
"""

from __future__ import annotations

import logging
import math
from typing import Dict, List, Optional

from ..models.baseline import ConduitBaseline

logger = logging.getLogger(__name__)


class ConduitSizer:
    """Conduit sizing engine — determines the smallest compliant conduit.

    เครื่องมือคำนวณขนาดท่อร้อยสายที่เหมาะสมตามมาตรฐาน:
      - NEC Chapter 9, Table 1: Fill percentages based on conductor count
      - NEC Chapter 9, Table 4: Conduit internal dimensions
      - NEC Chapter 9, Table 5: Conductor cross-sectional areas
      - วสท. 2564 หมวด 4: ข้อกำหนดท่อร้อยสายไทย

    Typical usage::

        sizer = ConduitSizer()
        result = sizer.size(wire_sizes=["12", "12", "12"],
                            wire_counts=[3, 1, 1])
        # result["fill_percentage"] ≈ 27.3 (under 40 % → compliant)

        circuit_result = sizer.size_for_circuit(
            phase_wire="12", num_phases=2,
            neutral_wire="12", ground_wire="12",
        )
    """

    def __init__(self) -> None:
        """Initialise with conduit baseline data (NEC Chapter 9).

        เตรียมข้อมูลขนาดท่อและพื้นที่หน้าตัดสายสำหรับการคำนวณ
        """
        self.baseline = ConduitBaseline()
        logger.debug("ConduitSizer initialised with baseline data (%d conduit sizes)",
                      len(self.baseline.conduit_sizes))

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def size(
        self,
        wire_sizes: List[str],
        wire_counts: List[int],
    ) -> Dict[str, object]:
        """Determine the smallest compliant conduit for the given wires.

        คำนวณหาท่อร้อยสายที่เล็กที่สุดที่สามารถบรรจุสายไฟฟ้าตามที่กำหนด
        โดยไม่เกินเปอร์เซ็นต์การบรรจุสูงสุดตาม NEC Chapter 9, Table 1

        The function:
          1. Computes total cross-sectional area of all conductors.
          2. Determines max fill percentage based on total conductor count.
          3. Iterates conduit sizes (smallest → largest) to find the first
             where: wire_area ≤ conduit_internal_area × fill_percent.

        Args:
            wire_sizes: Wire size designations (AWG / kcmil),
                        e.g. ``["12", "10", "8"]``
                        ขนาดสายไฟฟ้าแต่ละชนิด (AWG / kcmil)
            wire_counts: Number of conductors for each entry in *wire_sizes*,
                         must be the same length as *wire_sizes*
                         จำนวนเส้นของสายแต่ละขนาดใน *wire_sizes*

        Returns:
            Dict with keys::

                - conduit_size (str): Selected trade size (e.g. ``"3/4"``)
                - fill_percentage (float): Actual fill percentage (0–100)
                - max_fill_percentage (float): Code maximum fill percentage
                - is_compliant (bool): True if fill ≤ max fill
                - wire_details (List[Dict]): Per-size breakdown
                - internal_area_sqin (float): Conduit internal area (in²)
                - total_wire_area_sqin (float): Sum of all wire areas (in²)

            ถ้าท่อมาตรฐานทั้งหมดไม่พอ → conduit_size = ``"oversized"``,
            is_compliant = False

        Raises:
            ValueError: If *wire_sizes* and *wire_counts* differ in length,
                        or any wire size is unknown, or any count ≤ 0
        """
        # ── Validate inputs ──────────────────────────────────────────────────
        if len(wire_sizes) != len(wire_counts):
            raise ValueError(
                f"wire_sizes ({len(wire_sizes)}) and wire_counts ({len(wire_counts)}) "
                f"must have the same length"
            )

        self._validate_wire_sizes(wire_sizes)
        for i, c in enumerate(wire_counts):
            if c <= 0:
                raise ValueError(
                    f"wire_counts[{i}] must be > 0, got {c}"
                )

        total_conductors = sum(wire_counts)
        fill_percent = self._get_fill_percent(total_conductors)

        # ── Compute total wire area ──────────────────────────────────────────
        wire_details: List[Dict[str, object]] = []
        total_wire_area = 0.0

        for size, count in zip(wire_sizes, wire_counts):
            area_per = self.baseline.wire_areas[size]
            total = area_per * count
            total_wire_area += total
            wire_details.append({
                "wire_size": size,
                "count": count,
                "area_per_conductor_sqin": area_per,
                "total_area_sqin": total,
            })

        logger.debug(
            "Total wire area: %.4f in², conductors=%d, fill_limit=%.0f%%",
            total_wire_area,
            total_conductors,
            fill_percent * 100,
        )

        # ── Find smallest compliant conduit ──────────────────────────────────
        result = self._select_conduit(total_wire_area, fill_percent)

        if result is None:
            # No standard conduit fits
            max_area = total_wire_area / fill_percent
            logger.warning(
                "No standard conduit fits — total wire area %.4f in² "
                "requires internal area ≥ %.4f in² at %.0f%% fill",
                total_wire_area,
                max_area,
                fill_percent * 100,
            )
            return {
                "conduit_size": "oversized",
                "fill_percentage": 100.0,
                "max_fill_percentage": round(fill_percent * 100, 1),
                "is_compliant": False,
                "wire_details": wire_details,
                "internal_area_sqin": 0.0,
                "total_wire_area_sqin": round(total_wire_area, 4),
            }

        actual_fill = (total_wire_area / result["internal_area_sqin"]) * 100
        is_compliant = actual_fill <= (fill_percent * 100)

        logger.info(
            "Selected conduit %s — fill=%.1f%% (max=%.0f%%, compliant=%s)",
            result["conduit_size"],
            actual_fill,
            fill_percent * 100,
            is_compliant,
        )

        return {
            "conduit_size": result["conduit_size"],
            "fill_percentage": round(actual_fill, 1),
            "max_fill_percentage": round(fill_percent * 100, 1),
            "is_compliant": is_compliant,
            "wire_details": wire_details,
            "internal_area_sqin": round(result["internal_area_sqin"], 4),
            "total_wire_area_sqin": round(total_wire_area, 4),
        }

    def size_for_circuit(
        self,
        phase_wire: str,
        num_phases: int,
        neutral_wire: Optional[str] = None,
        ground_wire: Optional[str] = None,
    ) -> Dict[str, object]:
        """Convenience sizing for a standard circuit (phases + neutral + ground).

        คำนวณขนาดท่อร้อยสายสำหรับวงจรมาตรฐานที่มีสายเฟส สายนิวทรัล
        และสายดิน ตามข้อกำหนด NEC / วสท. 2564

        Builds the *wire_sizes* and *wire_counts* lists automatically and
        delegates to :meth:`size`.

        Args:
            phase_wire: Phase conductor size (e.g. ``"12"``)
                        ขนาดสายเฟส
            num_phases: Number of phase conductors (2 for single-phase,
                        3 for three-phase)
                        จำนวนสายเฟส (2 สำหรับเฟสเดียว, 3 สำหรับสามเฟส)
            neutral_wire: Neutral conductor size (same as phase if omitted)
                          ขนาดสายนิวทรัล (ถ้าไม่ระบุใช้ขนาดเดียวกับสายเฟส)
            ground_wire: Equipment grounding conductor size
                         ขนาดสายดิน (ถ้ามี)

        Returns:
            Same dict structure as :meth:`size`
        """
        # ── Build wire lists ─────────────────────────────────────────────────
        wire_sizes: List[str] = []
        wire_counts: List[int] = []

        # Phase conductors
        wire_sizes.append(phase_wire)
        wire_counts.append(num_phases)

        # Neutral (same as phase by default or explicitly specified)
        neutral = neutral_wire if neutral_wire is not None else phase_wire
        wire_sizes.append(neutral)
        wire_counts.append(1)

        # Ground (optional)
        if ground_wire is not None:
            wire_sizes.append(ground_wire)
            wire_counts.append(1)

        logger.debug(
            "Circuit sizing: phase=%s×%d, neutral=%s, ground=%s",
            phase_wire,
            num_phases,
            neutral,
            ground_wire or "none",
        )
        return self.size(wire_sizes, wire_counts)

    def verify_fill(
        self,
        conduit_size: str,
        wire_sizes: List[str],
        wire_counts: List[int],
    ) -> Dict[str, object]:
        """Check whether a specific conduit size is adequate for the given wires.

        ตรวจสอบว่าท่อร้อยสายขนาดที่กำหนดสามารถบรรจุสายไฟฟ้าตามที่ระบุได้หรือไม่

        Useful for verifying an existing or proposed conduit size before
        committing to a design.

        Args:
            conduit_size: Conduit trade size to check (e.g. ``"3/4"``, ``"1"``)
                          ขนาดท่อที่ต้องการตรวจสอบ
            wire_sizes: Wire size designations / ขนาดสายไฟฟ้า
            wire_counts: Number of conductors per wire size / จำนวนเส้น

        Returns:
            Dict with keys::

                - adequate (bool): True if fill ≤ code maximum
                - fill_percentage (float): Actual fill %
                - max_fill_percentage (float): Code max fill %
                - margin (float): max_fill - actual_fill (positive = safe)
                - conduit_internal_area_sqin (float): Conduit internal area (in²)
                - total_wire_area_sqin (float): Sum of wire areas (in²)

        Raises:
            ValueError: If *conduit_size* is not a known trade size
        """
        if conduit_size not in self.baseline.conduit_sizes:
            raise ValueError(
                f"Unknown conduit size '{conduit_size}'. "
                f"Known sizes: {list(self.baseline.conduit_sizes.keys())}"
            )

        # Validate wire sizes early
        self._validate_wire_sizes(wire_sizes)

        total_conductors = sum(wire_counts)
        total_wire_area = sum(
            self.baseline.wire_areas[size] * count
            for size, count in zip(wire_sizes, wire_counts)
        )

        conduit_id = self.baseline.conduit_sizes[conduit_size]
        internal_area = math.pi * (conduit_id / 2) ** 2

        fill_percent = self._get_fill_percent(total_conductors)
        max_allowed_area = internal_area * fill_percent
        actual_fill_pct = (total_wire_area / internal_area) * 100
        max_fill_pct = fill_percent * 100

        adequate = total_wire_area <= max_allowed_area
        margin = max_fill_pct - actual_fill_pct

        logger.info(
            "Verify fill %s: fill=%.1f%% (max=%.0f%%) → %s",
            conduit_size,
            actual_fill_pct,
            max_fill_pct,
            "ADEQUATE" if adequate else "OVERSIZED",
        )

        return {
            "adequate": adequate,
            "fill_percentage": round(actual_fill_pct, 1),
            "max_fill_percentage": round(max_fill_pct, 1),
            "margin": round(margin, 1),
            "conduit_internal_area_sqin": round(internal_area, 4),
            "total_wire_area_sqin": round(total_wire_area, 4),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _get_fill_percent(self, num_conductors: int) -> float:
        """Get the maximum conduit fill percentage for the conductor count.

        ค่าเปอร์เซ็นต์การบรรจุสูงสุดตามจำนวนตัวนำไฟฟ้า (NEC Chapter 9, Table 1)

        Fill limits per NEC Chapter 9, Table 1:
            - 1 conductor     → 53 % of internal area
            - 2 conductors    → 31 % of internal area
            - 3+ conductors   → 40 % of internal area

        Args:
            num_conductors: Total number of conductors in the conduit
                            จำนวนตัวนำไฟฟ้าทั้งหมดในท่อ

        Returns:
            Maximum fill ratio (0.0–1.0)
            อัตราส่วนการบรรจุสูงสุด (0.0–1.0)
        """
        if num_conductors < 1:
            return 0.0

        if num_conductors == 1:
            return self.baseline.max_fill_percentage[1]   # 0.53
        if num_conductors == 2:
            return self.baseline.max_fill_percentage[2]   # 0.31

        # 3 or more conductors → 40 %
        return self.baseline.max_fill_percentage[3]

    def _select_conduit(
        self,
        wire_area: float,
        fill_percent: float,
    ) -> Optional[Dict[str, object]]:
        """Find the smallest conduit that can accommodate the given wire area.

        เลือกท่อร้อยสายที่เล็กที่สุดที่สามารถบรรจุพื้นที่หน้าตัดสายตามที่กำหนด
        โดยไม่เกินเปอร์เซ็นต์การบรรจุสูงสุด

        Iterates conduit sizes from smallest to largest. Returns the first
        conduit where::

            wire_area ≤ π × (inner_diameter / 2)² × fill_percent

        Conduit sizes are iterated in the order defined by
        :attr:`ConduitBaseline.conduit_sizes` (1/2" → 6").

        Args:
            wire_area: Total cross-sectional area of all conductors (in²)
                       พื้นที่หน้าตัดรวมของตัวนำทั้งหมด (ตารางนิ้ว)
            fill_percent: Maximum allowed fill ratio (0.0–1.0)
                          อัตราส่วนการบรรจุสูงสุดที่ยอมให้ได้

        Returns:
            Dict with ``conduit_size`` (str) and ``internal_area_sqin`` (float),
            or ``None`` if no standard conduit fits
        """
        required_internal_area = wire_area / fill_percent

        for size, inner_diameter in self.baseline.conduit_sizes.items():
            internal_area = math.pi * (inner_diameter / 2.0) ** 2
            if internal_area >= required_internal_area:
                logger.debug(
                    "Conduit %s (ID=%.3f in, area=%.4f in²) fits wire_area=%.4f in² "
                    "(needs ≥ %.4f in² at %.0f%% fill)",
                    size,
                    inner_diameter,
                    internal_area,
                    wire_area,
                    required_internal_area,
                    fill_percent * 100,
                )
                return {
                    "conduit_size": size,
                    "internal_area_sqin": internal_area,
                }

        return None

    def _validate_wire_sizes(self, wire_sizes: List[str]) -> None:
        """Check that every wire size exists in the baseline data.

        ตรวจสอบว่าขนาดสายไฟฟ้าทุกขนาดมีข้อมูลใน baseline

        Raises:
            ValueError: If any wire size is unknown
        """
        known = set(self.baseline.wire_areas.keys())
        for size in wire_sizes:
            if size not in known:
                raise ValueError(
                    f"Unknown wire size '{size}'. "
                    f"Known sizes: {sorted(known, key=_awg_sort_key)}"
                )


# ──────────────────────────────────────────────────────────────────────────────
#  Module-level helpers
# ──────────────────────────────────────────────────────────────────────────────


def _awg_sort_key(size: str) -> tuple:
    """Sort key for AWG / kcmil wire sizes.

    คีย์สำหรับเรียงลำดับขนาดสาย AWG / kcmil

    Smaller AWG numbers → larger wire, but we sort by electrical size:
      - AWG sizes (14, 12, 10, 8, ... 1, 1/0, 2/0, ...) are ordered
        by their actual cross-sectional area (small gauge = big number
        for AWG).
      - kcmil sizes (250, 300, ...) are numeric and larger than any AWG.

    Returns a tuple suitable for ``sorted(..., key=_awg_sort_key)``.
    """
    if "/" in size:
        # e.g. "1/0", "2/0", "3/0", "4/0"
        parts = size.split("/")
        return (1, int(parts[0]))
    try:
        awg = int(size)
        # AWG: smaller number = larger wire → negate for ascending sort
        # Also, AWG numbers 1–14 are smaller than kcmil (≥ 250).
        # We partition: AWG → group 0, kcmil → group 2
        if awg < 250:
            return (0, -awg)
        # kcmil (250, 300, ...)
        return (2, awg)
    except ValueError:
        return (3, 0)  # fallback
