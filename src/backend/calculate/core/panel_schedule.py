"""Main Panel Schedule Generator — การสร้างตารางโหลดตู้ไฟฟ้าหลัก.

Creates a complete electrical panel load schedule for MDB (Main Distribution Board).
Used by: ServiceIntegrator, CoordinationChecker, Electrical Room Design.

References:
    NEC Article 220 — Branch-circuit, Feeder, and Service Load Calculations
    NEC Article 210.19(A)(1) — Continuous load factor 125%
    NEC Article 215.2(A)(1) — Feeder continuous load factor 125%
    NEC Table 220.42 — Lighting load demand factors
    NEC Table 220.54 — Appliance demand factors
    วสท. 2564 หมวด 6 — การคำนวณโหลดวงจรย่อยและฟีดเดอร์
"""

from __future__ import annotations

import math
import logging
from typing import Any, Dict, List, Tuple

logger = logging.getLogger(__name__)

# Standard wire sizes by current rating (Thai/AS/NZS 3000 approximation)
_STANDARD_WIRE_SIZES: Dict[int, str] = {
    0: "1.5mm²",
    10: "1.5mm²",
    16: "2.5mm²",
    20: "2.5mm²",
    25: "4.0mm²",
    32: "6.0mm²",
    40: "10mm²",
    50: "10mm²",
    63: "16mm²",
    80: "25mm²",
    100: "35mm²",
    125: "50mm²",
    160: "70mm²",
    200: "95mm²",
    250: "120mm²",
}


def _wire_size_for_breaker(breaker_A: int) -> str:
    """Map breaker rating to a typical Thai-standard wire size.

    Args:
        breaker_A: Breaker rating in amperes

    Returns:
        Recommended minimum wire size string (e.g. ``"2.5mm²"``)
    """
    best = "120mm²"  # fallback for large ratings
    for rating, size in sorted(_STANDARD_WIRE_SIZES.items()):
        if breaker_A >= rating:
            best = size
        else:
            break
    return best


class PanelSchedule:
    """Generate main panel schedule with circuit list, load summary, and phasing.

    ตารางโหลดของตู้ไฟฟ้าหลัก (MDB) — รวมวงจรย่อย,
    คำนวณโหลดรวม, ตรวจสอบ Demand Factor, และประเมินความจุสำรอง.

    Typical usage::

        ps = PanelSchedule(panel_rating_A=100, phases=3)
        ps.add_circuit("Lighting FL1", load_kW=1.5, breaker_A=16, phase='L1')
        ps.add_circuit("Socket SG1", load_kW=2.0, breaker_A=20, phase='L2')
        ps.add_circuit("AC Unit 1", load_kW=3.5, breaker_A=20, phase='L3')
        schedule = ps.generate_schedule()
    """

    VOLTAGE_1PH: int = 230
    """Single-phase nominal voltage (V) — 230 V (Thailand / IEC)."""

    VOLTAGE_3PH: int = 400
    """Three-phase nominal voltage (V) — 400 V (Thailand / IEC)."""

    # ──────────────────────────────────────────────────────────────────────────
    #  Construction
    # ──────────────────────────────────────────────────────────────────────────

    def __init__(self, panel_rating_A: int = 100, phases: int = 1) -> None:
        """Initialise an empty panel schedule.

        Args:
            panel_rating_A: Main breaker / panel rating in amperes (default 100)
            phases: Number of phases — 1 or 3 (default 1)

        Raises:
            ValueError: If *panel_rating_A* ≤ 0 or *phases* not in {1, 3}
        """
        if panel_rating_A <= 0:
            raise ValueError(f"panel_rating_A must be > 0, got {panel_rating_A}")
        if phases not in (1, 3):
            raise ValueError(f"phases must be 1 or 3, got {phases}")

        self.panel_rating_A: int = panel_rating_A
        self.phases: int = phases
        self._circuits: List[Dict[str, Any]] = []

        logger.debug(
            "PanelSchedule initialised: rating=%d A, %d-phase",
            panel_rating_A,
            phases,
        )

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def add_circuit(
        self,
        circuit_name: str,
        load_kW: float,
        breaker_A: int,
        phase: str = "L1",
        wire_size: str = "",
        load_type: str = "general",
    ) -> None:
        """Add a branch circuit to the panel schedule.

        เพิ่มวงจรย่อยในตารางโหลดของตู้ไฟฟ้า

        Args:
            circuit_name: Identifying name /  ชื่อวงจร (e.g. ``"Lighting FL1"``)
            load_kW: Connected load in kilowatts / โหลดต่อพ่วง (kW)
            breaker_A: Breaker rating in amperes / พิกัดเบรกเกอร์ (A)
            phase: Phase identifier / เฟส: ``'L1'``, ``'L2'``, or ``'L3'``
                   (only ``'L1'`` is valid for single-phase panels)
            wire_size: Conductor size (e.g. ``"2.5mm²"``).  Auto-selected
                       if left blank / ขนาดสาย (เว้นว่างให้เลือกอัตโนมัติ)
            load_type: Load category / ประเภทโหลด: ``'general'``, ``'lighting'``,
                       ``'socket'``, ``'ac'``, ``'water_heater'``, ``'motor'``

        Raises:
            ValueError: If *load_kW* ≤ 0, or *phase* is invalid for the
                        panel phase configuration
        """
        if load_kW <= 0:
            raise ValueError(f"load_kW must be > 0, got {load_kW}")
        if breaker_A <= 0:
            raise ValueError(f"breaker_A must be > 0, got {breaker_A}")

        valid_phases = {"L1"} if self.phases == 1 else {"L1", "L2", "L3"}
        if phase not in valid_phases:
            raise ValueError(
                f"Invalid phase '{phase}' for {self.phases}-phase panel. "
                f"Valid: {valid_phases}"
            )

        resolved_wire = wire_size if wire_size else _wire_size_for_breaker(breaker_A)

        circuit: Dict[str, Any] = {
            "name": circuit_name,
            "load_kW": round(load_kW, 3),
            "breaker_A": breaker_A,
            "phase": phase,
            "wire_size": resolved_wire,
            "load_type": load_type,
        }
        self._circuits.append(circuit)

        logger.debug("Added circuit: %s (%.3f kW, %d A, phase=%s)", circuit_name, load_kW, breaker_A, phase)

    def calculate_total_load(self) -> Dict[str, Any]:
        """Sum all circuits and compute per-phase currents.

        รวมโหลดทั้งหมดและคำนวณกระแสไฟฟ้าต่อเฟส

        Single-phase: ``I = total_kW × 1000 / V_1ph``
        Three-phase:  ``I_per_phase = phase_kW × 1000 / V_1ph``
        (balanced loading assumed for the per-phase calculation).

        Returns:
            Dict with keys::

                - total_kW (float): Sum of all circuit loads (kW)
                - current_per_phase (dict): Round-robin sum per phase (A)
                - demand_factor (float): Applied demand factor
                - demand_kW (float): Total after demand factor (kW)
                - demand_A (float): Demand current after factor (A)
        """
        total_kW = sum(c["load_kW"] for c in self._circuits)

        # Round-robin per-phase sums
        phase_loads: Dict[str, float] = {"L1": 0.0, "L2": 0.0, "L3": 0.0}
        for c in self._circuits:
            phase_loads[c["phase"]] = phase_loads.get(c["phase"], 0.0) + c["load_kW"]

        # Demand factor based on total load
        demand_factor = self.calculate_demand_factor(total_kW)
        demand_kW = total_kW * demand_factor

        if self.phases == 1:
            current_A = (demand_kW * 1000.0) / self.VOLTAGE_1PH
            current_per_phase: Dict[str, float] = {"L1": round(current_A, 2)}
        else:
            # Use the max phase load for demand current
            max_phase_kW = max(phase_loads.values()) if any(phase_loads.values()) else 0.0
            # Three-phase current: I = P / (√3 × V × PF) but here we use per-phase
            # approximation: I_per_phase ≈ (phase_kW × 1000) / V_1ph
            current_per_phase = {}
            for ph, kw in phase_loads.items():
                current_per_phase[ph] = round((kw * 1000.0) / self.VOLTAGE_1PH, 2) if kw > 0 else 0.0
            current_A = max(current_per_phase.values()) if current_per_phase else 0.0
            # Also compute 3-phase balanced demand current
            current_A = max(
                current_A,
                (demand_kW * 1000.0) / (math.sqrt(3) * self.VOLTAGE_3PH) if demand_kW > 0 else 0.0,
            )

        return {
            "total_kW": round(total_kW, 3),
            "current_per_phase": current_per_phase,
            "demand_factor": round(demand_factor, 4),
            "demand_kW": round(demand_kW, 3),
            "demand_A": round(current_A, 2),
        }

    def calculate_demand_factor(
        self,
        total_kW: float,
        building_type: str = "residential",
    ) -> float:
        """Determine NEC demand factor based on total connected load.

        คำนวณ Demand Factor ตามมาตรฐาน NEC และ วสท.

        Residential (ที่อยู่อาศัย):
            - total ≤ 10 kW: 0.80
            - 10 < total ≤ 20 kW: 0.70
            - total > 20 kW: 0.60
        Commercial (พาณิชยกรรม):
            - total ≤ 10 kW: 0.90
            - 10 < total ≤ 30 kW: 0.80
            - total > 30 kW: 0.70
        Industrial (อุตสาหกรรม):
            - total ≤ 50 kW: 0.85
            - total > 50 kW: 0.75

        Args:
            total_kW: Total connected load in kilowatts
            building_type: ``'residential'``, ``'commercial'``, or ``'industrial'``

        Returns:
            Demand factor between 0.0 and 1.0
        """
        if total_kW <= 0:
            return 1.0

        bands: Dict[str, List[Tuple[float, float, float]]] = {
            "residential": [(0.0, 10.0, 0.80), (10.0, 20.0, 0.70), (20.0, float("inf"), 0.60)],
            "commercial": [(0.0, 10.0, 0.90), (10.0, 30.0, 0.80), (30.0, float("inf"), 0.70)],
            "industrial": [(0.0, 50.0, 0.85), (50.0, float("inf"), 0.75)],
        }

        type_bands = bands.get(building_type, bands["residential"])
        for lower, upper, factor in type_bands:
            if lower < total_kW <= upper:
                return factor
        return 0.60  # fallback

    def main_breaker_check(self) -> Dict[str, Any]:
        """Verify adequacy of the main breaker rating.

        ตรวจสอบว่าพิกัดเบรกเกอร์ใหญ่เพียงพอหรือไม่

        NEC 210.19(A)(1) — Continuous load ≤ 80 % of breaker rating.
        Rule applied: ``demand_A ≤ 0.8 × panel_rating_A``

        Returns:
            Dict with keys::

                - panel_rating_A (int)
                - demand_A (float): Demand current after factor (A)
                - allowable_continuous_A (float): 80 % of panel rating
                - is_adequate (bool): True if demand ≤ allowable continuous
                - load_percent (float): Demand / rating × 100
                - message (str): Human-readable check result
        """
        load_result = self.calculate_total_load()
        demand_A = load_result["demand_A"]
        allowable = 0.80 * self.panel_rating_A
        load_pct = (demand_A / self.panel_rating_A * 100.0) if self.panel_rating_A > 0 else 0.0
        is_adequate = demand_A <= allowable

        if is_adequate:
            msg = (
                f"Main breaker {self.panel_rating_A} A is adequate — "
                f"demand {demand_A:.1f} A ≤ {allowable:.1f} A (80% rule)"
            )
        else:
            msg = (
                f"Main breaker {self.panel_rating_A} A is UNDERSIZED — "
                f"demand {demand_A:.1f} A exceeds {allowable:.1f} A (80% rule). "
                f"Consider upgrading to ≥ {math.ceil(demand_A / 0.8 / 10) * 10} A."
            )

        logger.info("Main breaker check: %s", msg)

        return {
            "panel_rating_A": self.panel_rating_A,
            "demand_A": round(demand_A, 2),
            "allowable_continuous_A": round(allowable, 2),
            "is_adequate": is_adequate,
            "load_percent": round(load_pct, 1),
            "message": msg,
        }

    def spare_capacity(self) -> Dict[str, Any]:
        """Calculate spare capacity of the panel.

        คำนวณความจุสำรองของตู้ไฟฟ้า

        ``spare_A = panel_rating_A - demand_A``
        ``spare_percent = spare_A / panel_rating_A × 100``

        Returns:
            Dict with keys::

                - panel_rating_A (int)
                - demand_A (float): Demand current (A)
                - spare_A (float): Available spare capacity (A)
                - spare_percent (float): Spare as percentage of rating
                - recommendation (str): Suggestion based on spare %
        """
        load_result = self.calculate_total_load()
        demand_A = load_result["demand_A"]
        spare_A = self.panel_rating_A - demand_A
        spare_pct = (spare_A / self.panel_rating_A * 100.0) if self.panel_rating_A > 0 else 0.0

        if spare_pct >= 30:
            recommendation = "Spare capacity adequate (≥ 30%) — sufficient for future expansion"
        elif spare_pct >= 15:
            recommendation = "Spare capacity moderate (15-30%) — plan for future upgrades"
        elif spare_pct >= 0:
            recommendation = "Spare capacity low (< 15%) — consider larger panel for future loads"
        else:
            recommendation = (
                f"Panel OVERLOADED by {abs(spare_A):.1f} A — "
                f"immediate upgrade required"
            )

        logger.info("Spare capacity: %.1f A (%.1f%%) — %s", spare_A, spare_pct, recommendation)

        return {
            "panel_rating_A": self.panel_rating_A,
            "demand_A": round(demand_A, 2),
            "spare_A": round(spare_A, 2),
            "spare_percent": round(spare_pct, 1),
            "recommendation": recommendation,
        }

    def generate_schedule(self, building_type: str = "residential") -> Dict[str, Any]:
        """Generate a complete panel schedule as a dictionary.

        สร้างตารางโหลดของตู้ไฟฟ้าแบบสมบูรณ์

        Args:
            building_type: Passed to :meth:`calculate_demand_factor` —
                           ``'residential'``, ``'commercial'``, or ``'industrial'``

        Returns:
            Dict with keys::

                - circuits (list[dict]): Each circuit with name, load_kW,
                  breaker_A, phase, wire_size, load_type
                - summary (dict): Total kW, demand kW, number of phases,
                  number of circuits, per-phase loads
                - main_breaker (dict): Rating, demand %, spare capacity
                - recommendations (list[str]): Actionable suggestions
        """
        load_result = self.calculate_total_load()
        # Recompute demand factor using building_type
        total_kW = sum(c["load_kW"] for c in self._circuits)
        df = self.calculate_demand_factor(total_kW, building_type)
        demand_kW = total_kW * df
        demand_A = load_result["demand_A"]

        breaker_info = self.main_breaker_check()
        spare_info = self.spare_capacity()

        # Per-phase load summary
        phase_loads: Dict[str, float] = {"L1": 0.0, "L2": 0.0, "L3": 0.0}
        for c in self._circuits:
            phase_loads[c["phase"]] = phase_loads.get(c["phase"], 0.0) + c["load_kW"]
        phase_summary = {ph: round(kw, 3) for ph, kw in phase_loads.items() if kw > 0}

        # Build recommendations list
        recommendations: List[str] = []
        if not breaker_info["is_adequate"]:
            recommendations.append(breaker_info["message"])
        if spare_info["spare_percent"] < 15:
            recommendations.append(spare_info["recommendation"])

        # Check phase balance (3-phase only)
        if self.phases == 3 and len(phase_summary) == 3:
            phase_values = list(phase_summary.values())
            max_ph = max(phase_values)
            min_ph = min(phase_values)
            imbalance_pct = ((max_ph - min_ph) / max_ph * 100.0) if max_ph > 0 else 0.0
            if imbalance_pct > 20:
                recommendations.append(
                    f"Phase imbalance detected: {imbalance_pct:.0f}% difference between phases. "
                    "Consider redistributing circuits for balance."
                )

        if not recommendations:
            recommendations.append("Panel schedule is within acceptable limits.")

        schedule = {
            "circuits": list(self._circuits),
            "summary": {
                "total_kW": round(total_kW, 3),
                "demand_kW": round(demand_kW, 3),
                "demand_A": round(demand_A, 2),
                "demand_factor": round(df, 4),
                "phases": self.phases,
                "circuit_count": len(self._circuits),
                "phase_loads_kW": phase_summary,
            },
            "main_breaker": {
                "rating_A": self.panel_rating_A,
                "demand_A": round(demand_A, 2),
                "load_percent": breaker_info["load_percent"],
                "spare_A": round(spare_info["spare_A"], 2),
                "spare_percent": spare_info["spare_percent"],
                "is_adequate": breaker_info["is_adequate"],
            },
            "recommendations": recommendations,
        }

        logger.info(
            "Panel schedule generated: %d circuits, %.2f kW total, %.2f kW demand",
            len(self._circuits),
            total_kW,
            demand_kW,
        )
        return schedule

    def export_to_spreadsheet_format(self) -> List[Dict[str, Any]]:
        """Export circuits in a spreadsheet-friendly row format.

        ส่งออกข้อมูลวงจรในรูปแบบที่นำเข้า spreadsheet ได้

        Each row is a flat dict with columns suitable for CSV / Excel::

            - No. (int): Circuit number (1-based)
            - Name (str)
            - Load kW (float)
            - Breaker A (int)
            - Phase (str)
            - Wire Size (str)
            - Load Type (str)

        Returns:
            List of dicts, one per circuit, plus one summary footer row
            with keys suitable for spreadsheet import
        """
        rows: List[Dict[str, Any]] = []
        for idx, c in enumerate(self._circuits, start=1):
            rows.append(
                {
                    "No.": idx,
                    "Name": c["name"],
                    "Load kW": c["load_kW"],
                    "Breaker A": c["breaker_A"],
                    "Phase": c["phase"],
                    "Wire Size": c["wire_size"],
                    "Load Type": c["load_type"],
                }
            )

        total_kW = sum(c["load_kW"] for c in self._circuits)
        demand = self.calculate_total_load()
        rows.append(
            {
                "No.": "",
                "Name": "TOTAL",
                "Load kW": round(total_kW, 3),
                "Breaker A": self.panel_rating_A,
                "Phase": f"{self.phases}-phase",
                "Wire Size": "",
                "Load Type": f"Demand: {demand['demand_kW']:.2f} kW @ {demand['demand_A']:.1f} A",
            }
        )

        return rows
