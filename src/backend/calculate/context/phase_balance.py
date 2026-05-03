"""Phase balance injector — 3-phase load balancing using LFD algorithm.

ตัวจัดสมดุลโหลด 3 เฟส ด้วยอัลกอริทึม Largest First Decreasing (LFD)

This injector distributes single-phase loads across the three phases (L1, L2, L3)
to minimise imbalance. It runs AFTER the DeratingInjector but BEFORE wire sizing
and breaker selection, because phase assignment affects per-phase current
calculations.

Algorithm — Largest First Decreasing (LFD):
  1. Filter single-phase loads (those whose voltage is single-phase).
  2. Sort descending by power_watts.
  3. Greedy-assign each load to the phase with the lowest cumulative total.
  4. Add phase_assignment field ("L1", "L2", or "L3") to each load.
  5. Check imbalance ratio: |max - min| / avg ≤ MAX_IMBALANCE_PERCENT.
  6. If imbalance exceeds threshold, log a warning.

References:
    NEC Article 220.61 — Feeder load balancing
    NEC Article 210.11(B) — Branch circuit load balancing
    วสท. 2564 หมวด 3.4 — การกระจายโหลดในระบบ 3 เฟส
    IEEE 241 — Recommended Practice for Electric Power Systems in Commercial Buildings
"""

from __future__ import annotations

import logging
from typing import Dict, List, Tuple

from ..models.contracts import LoadSpec, VoltageType

logger = logging.getLogger(__name__)

# ── Phase labels ──────────────────────────────────────────────────────────────
# ป้ายชื่อเฟส
_PHASES: Tuple[str, str, str] = ("L1", "L2", "L3")


class PhaseBalanceInjector:
    """3-Phase load balancing using Largest First Decreasing (LFD) algorithm.

    จัดสมดุลโหลด 3 เฟสด้วยอัลกอริทึม LFD

    Only operates on THREE_PHASE systems. Single-phase systems are left
    untouched (all loads assigned to a single phase).

    Each load gets a ``phase_assignment`` attribute stored in a way that
    does not conflict with the Pydantic model — we attach it via
    ``object.__setattr__`` using a new attribute name that the Pydantic
    model allows through its ``model_extra`` or simply set it as a
    plain object attribute.
    """

    # ── Maximum acceptable imbalance ──────────────────────────────────────────
    # ค่าความไม่สมดุลสูงสุดที่ยอมรับได้ (%)
    MAX_IMBALANCE_PERCENT: float = 15.0

    # ── Phase attribute name ─────────────────────────────────────────────────
    # ชื่อแอตทริบิวต์ที่ใช้เก็บเฟสบน LoadSpec
    PHASE_ATTR: str = "phase_assignment"

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def inject(
        self,
        loads: List[LoadSpec],
        voltage_type: VoltageType,
    ) -> List[LoadSpec]:
        """Balance single-phase loads across three phases.

        จัดสมดุลโหลดเฟสเดียวในระบบ 3 เฟส

        Args:
            loads: List of LoadSpec objects to balance (modified in place).
            voltage_type: System voltage type. Only three-phase systems
                         trigger balancing.

        Returns:
            Same list of LoadSpec objects with phase_assignment set on each.
            รายการโหลดเดียวกันที่ถูกกำหนดเฟสแล้ว

        Raises:
            ValueError: If loads is empty when balancing is required.
        """
        # ── Skip if not a three-phase system ──────────────────────────────
        if not self._is_three_phase(voltage_type):
            logger.info(
                "System voltage is %s — phase balancing skipped (3-phase only)",
                voltage_type.value,
            )
            # For single-phase, assign all to "L1"
            for load in loads:
                self._set_phase(load, "L1")
            return loads

        if not loads:
            logger.warning("Phase balance called with empty loads list — no action")
            return loads

        # ── Separate single-phase loads from 3-phase loads ────────────────
        single_phase_loads, three_phase_loads = self._partition_loads(loads)

        if not single_phase_loads:
            logger.info("No single-phase loads to balance — all loads are 3-phase")
            for load in loads:
                self._set_phase(load, "L1 L2 L3")
            return loads

        # ── Sort descending by power (LFD algorithm) ──────────────────────
        sorted_loads = sorted(
            single_phase_loads,
            key=lambda ld: ld.power_watts * ld.qty,
            reverse=True,
        )

        # ── Greedy assignment ─────────────────────────────────────────────
        phase_totals: Dict[str, float] = {"L1": 0.0, "L2": 0.0, "L3": 0.0}
        assignments: Dict[str, List[str]] = {"L1": [], "L2": [], "L3": []}

        for load in sorted_loads:
            load_power = load.power_watts * load.qty
            # Find phase with lowest cumulative total
            best_phase = min(phase_totals, key=phase_totals.get)  # type: ignore[arg-type]
            phase_totals[best_phase] += load_power
            assignments[best_phase].append(load.load_id)
            self._set_phase(load, best_phase)

        # ── Assign 3-phase loads to all three phases ──────────────────────
        for load in three_phase_loads:
            self._set_phase(load, "L1 L2 L3")
            load_power = load.power_watts * load.qty
            for phase in _PHASES:
                phase_totals[phase] += load_power / 3.0

        # ── Check imbalance ───────────────────────────────────────────────
        self._check_imbalance(phase_totals, assignments)

        logger.info(
            "Phase balancing complete: L1=%.1f VA, L2=%.1f VA, L3=%.1f VA — "
            "%d single-phase + %d three-phase load(s) assigned",
            phase_totals["L1"],
            phase_totals["L2"],
            phase_totals["L3"],
            len(sorted_loads),
            len(three_phase_loads),
        )

        return loads

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _is_three_phase(voltage_type: VoltageType) -> bool:
        """Check if the voltage type is three-phase.

        ตรวจสอบว่าเป็นระบบ 3 เฟสหรือไม่

        Args:
            voltage_type: Voltage type to test.

        Returns:
            True if the type represents a three-phase system.
        """
        return "3PH" in voltage_type.value

    @staticmethod
    def _partition_loads(
        loads: List[LoadSpec],
    ) -> Tuple[List[LoadSpec], List[LoadSpec]]:
        """Split loads into single-phase and three-phase groups.

        แยกโหลดเฟสเดียวและสามเฟส

        A load is considered single-phase if its voltage type is one of
        the single-phase variants.

        Args:
            loads: All loads.

        Returns:
            Tuple of (single_phase_loads, three_phase_loads).
        """
        single: List[LoadSpec] = []
        three: List[LoadSpec] = []

        for load in loads:
            if "1PH" in load.voltage.value:
                single.append(load)
            else:
                three.append(load)

        return single, three

    @staticmethod
    def _set_phase(load: LoadSpec, phase: str) -> None:
        """Attach phase assignment to a LoadSpec object.

        กำหนดเฟสให้กับโหลด

        Uses object.__setattr__ to bypass Pydantic's validation (since
        phase_assignment is not a declared field on LoadSpec). This is
        intentional — the attribute is a transient runtime annotation
        that the rest of the pipeline reads but does not serialise.

        Args:
            load: The LoadSpec to annotate.
            phase: Phase string ("L1", "L2", "L3", or "L1 L2 L3").
        """
        object.__setattr__(load, PhaseBalanceInjector.PHASE_ATTR, phase)

    def _check_imbalance(
        self,
        phase_totals: Dict[str, float],
        assignments: Dict[str, List[str]],
    ) -> None:
        """Check per-phase imbalance and log warning if exceeded.

        ตรวจสอบความไม่สมดุลระหว่างเฟสและบันทึกคำเตือน

        Imbalance formula:
            imbalance_ratio = (max_phase - min_phase) / average * 100

        Args:
            phase_totals: Cumulative power per phase.
            assignments: Load IDs assigned to each phase.
        """
        total = sum(phase_totals.values())
        if total == 0.0:
            logger.debug("Phase imbalance check skipped — zero total load")
            return

        avg = total / 3.0
        max_val = max(phase_totals.values())
        min_val = min(phase_totals.values())

        if avg == 0.0:
            imbalance_percent = 0.0
        else:
            imbalance_percent = (max_val - min_val) / avg * 100.0

        logger.debug(
            "Phase imbalance: max=%.1f, min=%.1f, avg=%.1f → %.2f%%",
            max_val,
            min_val,
            avg,
            imbalance_percent,
        )

        if imbalance_percent > self.MAX_IMBALANCE_PERCENT:
            logger.warning(
                "Phase imbalance %.2f%% exceeds maximum allowed %.1f%%. "
                "Phase totals: L1=%.1f, L2=%.1f, L3=%.1f. "
                "Consider redistributing high-power loads manually.",
                imbalance_percent,
                self.MAX_IMBALANCE_PERCENT,
                phase_totals["L1"],
                phase_totals["L2"],
                phase_totals["L3"],
            )

        # Log per-phase assignment for audit
        for phase in _PHASES:
            load_ids = assignments.get(phase, [])
            logger.debug("Phase %s: %.1f VA — %d load(s): %s", phase, phase_totals[phase], len(load_ids), load_ids)
