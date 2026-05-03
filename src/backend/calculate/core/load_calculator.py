"""Load current and panel load calculation engine.

คำนวณกระแสโหลดไฟฟ้าและโหลดรวมของตู้จ่ายไฟฟ้า
อ้างอิงตามมาตรฐาน NEC และ วสท. 2564

References:
    NEC Article 210.19(A)(1) — Branch circuit ampacity
    NEC Article 215.2(A)(1) — Feeder minimum ampacity
    NEC Article 220.42 — Lighting demand factors
    NEC Article 220.44 — Receptacle demand factors
    วสท. 2564 หมวด 3 — การคำนวณโหลดวงจรย่อยและวงจรป้อน
"""

from __future__ import annotations

import logging
import math
from typing import Dict, List, Optional

from ..models.baseline import NECBaseline
from ..models.contracts import (
    ConductorMaterial,
    LoadSpec,
    LoadType,
    PanelSpec,
    VoltageType,
)

logger = logging.getLogger(__name__)

# ── Voltage lookup table ──────────────────────────────────────────────────────
# แรงดันไฟฟ้ามาตรฐานสำหรับแต่ละประเภท (Volts RMS)
_VOLTAGE_MAP: Dict[VoltageType, float] = {
    VoltageType.SINGLE_PHASE_230V: 230.0,
    VoltageType.THREE_PHASE_400V: 400.0,
    VoltageType.SINGLE_PHASE_120V: 120.0,
    VoltageType.SINGLE_PHASE_240V: 240.0,
    VoltageType.THREE_PHASE_208V: 208.0,
    VoltageType.THREE_PHASE_480V: 480.0,
}

# ── Voltage type → phase count ────────────────────────────────────────────────
_PHASE_COUNT: Dict[VoltageType, int] = {
    VoltageType.SINGLE_PHASE_230V: 1,
    VoltageType.THREE_PHASE_400V: 3,
    VoltageType.SINGLE_PHASE_120V: 1,
    VoltageType.SINGLE_PHASE_240V: 1,
    VoltageType.THREE_PHASE_208V: 3,
    VoltageType.THREE_PHASE_480V: 3,
}

_SQRT3 = math.sqrt(3.0)


class LoadCalculator:
    """Load current and panel load calculator.

    เครื่องคำนวณกระแสโหลดและโหลดรวมของตู้จ่ายไฟฟ้า
    """

    def __init__(self) -> None:
        self._baseline = NECBaseline()

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_load_current(self, load: LoadSpec) -> float:
        """Calculate the load current for a given LoadSpec.

        คำนวณกระแสโหลด (แอมป์) จาก LoadSpec

        Formula:
            Single phase:  I = P × qty / (V × PF)
            Three phase:   I = P × qty / (√3 × V × PF)

        If load.is_continuous is True, the result is multiplied by 1.25
        per NEC 210.19(A)(1) / NEC 215.2(A)(1).

        References:
            NEC Article 210.19(A)(1) — Branch circuit continuous load 125%
            NEC Article 215.2(A)(1) — Feeder continuous load 125%
            วสท. 2564 หมวด 3.2 — การคำนวณกระแสโหลดวงจรย่อย

        Args:
            load: Load specification / ข้อกำหนดโหลดไฟฟ้า

        Returns:
            Load current in amperes / กระแสโหลด (แอมป์)

        Raises:
            ValueError: If voltage type is not supported / ถ้าประเภทแรงดันไม่รองรับ
        """
        voltage = _VOLTAGE_MAP.get(load.voltage)
        if voltage is None:
            raise ValueError(
                f"Unsupported voltage type: {load.voltage}. "
                f"Supported: {list(_VOLTAGE_MAP.keys())}"
            )

        total_power = load.power_watts * load.qty  # กำลังรวม (วัตต์)
        pf = load.power_factor if load.power_factor > 0 else 1.0
        phase_count = _PHASE_COUNT.get(load.voltage, 1)

        if phase_count == 3:
            current = total_power / (_SQRT3 * voltage * pf)
        else:
            current = total_power / (voltage * pf)

        # Continuous load factor (NEC 210.19(A)(1))
        if load.is_continuous:
            current *= self._baseline.continuous_load_factor
            logger.debug(
                "Load %s: continuous — applied 1.25x factor, I=%.2f A",
                load.load_id,
                current,
            )

        logger.debug(
            "Load %s: P=%.0f W, V=%.0f, PF=%.2f, %d-phase → I=%.2f A",
            load.load_id,
            total_power,
            voltage,
            pf,
            phase_count,
            current,
        )
        return current

    def calculate_panel_load(
        self,
        panel: PanelSpec,
        loads: List[LoadSpec],
    ) -> dict:
        """Calculate total panel load with NEC demand factors.

        คำนวณโหลดรวมของตู้ไฟฟ้าพร้อมใช้ปัจจัยความต้องการ (Demand Factor)
        ตามมาตรฐาน NEC และ วสท. 2564

        NEC demand factor rules applied:
        - Lighting (NEC 220.42):
            First 3000 VA → 100%, Remainder up to 120000 VA → 35%,
            Over 120000 VA → 25%
        - Receptacles (NEC 220.44):
            First 10 kVA → 100%, Remainder → 50%
        - Other loads (HVAC, motor, appliance, etc.): 100%

        References:
            NEC Article 220.42 — Lighting demand factors
            NEC Article 220.44 — Receptacle demand factors
            วสท. 2564 หมวด 3.3 — ปัจจัยความต้องการโหลด

        Args:
            panel: Panel specification / ข้อกำหนดตู้ไฟฟ้า
            loads: List of LoadSpec objects fed by this panel /
                   รายการโหลดที่ป้อนจากตู้นี้

        Returns:
            Dictionary with keys:
                - total_va: Total connected load (VA) / โหลดเชื่อมต่อรวม
                - total_current: Total demand current (A) / กระแสความต้องการรวม
                - demand_va: Total demand load after factors (VA) / โหลดหลังใช้ DF
                - load_breakdown: Per-load detail dict / รายละเอียดแต่ละโหลด
        """
        # Filter loads that belong to this panel
        panel_loads = [
            load for load in loads if load.load_id in panel.feeds
        ]

        if not panel_loads:
            logger.warning("Panel %s has no loads assigned", panel.id)
            return {
                "total_va": 0.0,
                "total_current": 0.0,
                "demand_va": 0.0,
                "load_breakdown": {},
            }

        # Phase count for current calculation
        phase_count = _PHASE_COUNT.get(panel.voltage, 1)
        voltage = _VOLTAGE_MAP.get(panel.voltage, 230.0)

        # Categorise loads
        lighting_loads: List[LoadSpec] = []
        receptacle_loads: List[LoadSpec] = []
        other_loads: List[LoadSpec] = []

        for load in panel_loads:
            if load.load_type == LoadType.LIGHTING:
                lighting_loads.append(load)
            elif load.load_type == LoadType.RECEPTACLE:
                receptacle_loads.append(load)
            else:
                other_loads.append(load)

        # ── Calculate VA per load ──────────────────────────────────────
        def _load_va(l: LoadSpec) -> float:
            return l.power_watts * l.qty / (l.power_factor if l.power_factor > 0 else 1.0)

        # ── Lighting demand (NEC 220.42) ────────────────────────────────
        total_lighting_va = sum(_load_va(l) for l in lighting_loads)
        lighting_demand = self._apply_lighting_demand(total_lighting_va)

        # ── Receptacle demand (NEC 220.44) ──────────────────────────────
        total_receptacle_va = sum(_load_va(l) for l in receptacle_loads)
        receptacle_demand = self._apply_receptacle_demand(total_receptacle_va)

        # ── Other loads — 100% demand ───────────────────────────────────
        other_va = sum(_load_va(l) for l in other_loads)

        demand_va = lighting_demand + receptacle_demand + other_va
        total_va = total_lighting_va + total_receptacle_va + other_va

        # ── Total demand current ────────────────────────────────────────
        if phase_count == 3:
            total_current = demand_va / (_SQRT3 * voltage)
        else:
            total_current = demand_va / voltage

        # ── Build load breakdown ────────────────────────────────────────
        load_breakdown: Dict[str, dict] = {}
        for load in panel_loads:
            load_breakdown[load.load_id] = {
                "power_watts": load.power_watts,
                "qty": load.qty,
                "load_type": load.load_type.value,
                "va": _load_va(load),
                "is_continuous": load.is_continuous,
            }

        result = {
            "total_va": round(total_va, 2),
            "demand_va": round(demand_va, 2),
            "total_current": round(total_current, 2),
            "lighting_va": round(total_lighting_va, 2),
            "lighting_demand_va": round(lighting_demand, 2),
            "receptacle_va": round(total_receptacle_va, 2),
            "receptacle_demand_va": round(receptacle_demand, 2),
            "other_va": round(other_va, 2),
            "load_breakdown": load_breakdown,
        }

        logger.debug(
            "Panel %s: total_va=%.0f, demand_va=%.0f, total_current=%.1f A",
            panel.id,
            total_va,
            demand_va,
            total_current,
        )
        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _apply_lighting_demand(total_va: float) -> float:
        """Apply NEC 220.42 lighting demand factors.

        ปรับโหลดแสงสว่างด้วยปัจจัยความต้องการตาม NEC 220.42:
            - first 3000 VA @ 100%
            - next 3001–120000 VA @ 35%
            - over 120000 VA @ 25%

        Returns:
            Demand VA after lighting demand factors
        """
        factors = NECBaseline().lighting_demand_factors  # type: ignore[arg-type]
        first_cap = 3000.0
        second_cap = 120000.0

        if total_va <= first_cap:
            return total_va * factors["dwelling_first_3000VA"]

        demand = first_cap * factors["dwelling_first_3000VA"]
        remaining = total_va - first_cap

        if remaining <= second_cap:
            demand += remaining * factors["dwelling_3001_to_120000VA"]
        else:
            demand += second_cap * factors["dwelling_3001_to_120000VA"]
            demand += (remaining - second_cap) * factors["dwelling_over_120000VA"]

        return round(demand, 2)

    @staticmethod
    def _apply_receptacle_demand(total_va: float) -> float:
        """Apply NEC 220.44 receptacle demand factors.

        ปรับโหลดเต้ารับด้วยปัจจัยความต้องการตาม NEC 220.44:
            - first 10 kVA @ 100%
            - remainder @ 50%

        Returns:
            Demand VA after receptacle demand factors
        """
        factors = NECBaseline().receptacle_demand_factors  # type: ignore[arg-type]
        first_cap = 10000.0

        if total_va <= first_cap:
            return total_va * factors["first_10kVA"]

        demand = first_cap * factors["first_10kVA"]
        demand += (total_va - first_cap) * factors["remainder"]
        return round(demand, 2)
