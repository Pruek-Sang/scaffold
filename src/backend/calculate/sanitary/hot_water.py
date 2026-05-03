"""Hot Water System Design — ระบบน้ำร้อน.

อ้างอิง
-------
ASPE Plumbing Design Handbook
Energy balance for instantaneous and storage-type water heaters
Circulation pump sizing for hot water return loops
"""

from __future__ import annotations

import math
from typing import Dict


# Water properties
RHO: float = 1000.0  # kg/m³
CP: float = 4.186  # kJ/kg·°C (specific heat capacity of water)


class HotWaterSystem:
    """Hot Water System Design — การออกแบบระบบน้ำร้อน.

    Covers storage tank sizing, instantaneous heater power calculation,
    and circulation pump flow rate for hot water return loops.
    """

    @staticmethod
    def storage_tank_volume(
        persons: int,
        demand_per_person: float = 40.0,
        storage_factor: float = 1.25,
    ) -> dict:
        """คำนวณปริมาตรถังเก็บน้ำร้อนแบบถังเก็บ (Storage Tank).

        ``V = N × demand_per_person × storage_factor``

        Parameters
        ----------
        persons : int
            จำนวนผู้ใช้ (Number of occupants)
        demand_per_person : float, optional
            ความต้องการน้ำร้อนต่อคนต่อวัน (L/person/day), default 40.0
            (residential typical 30-50 L/person/day)
        storage_factor : float, optional
            ตัวประกอบการเก็บ, default 1.25 (range 1.0-1.5)

        Returns
        -------
        dict
            ``{persons, demand_per_person, storage_factor, tank_volume_L,
               tank_volume_gal}``
        """
        if persons < 1:
            raise ValueError("persons ต้องมีค่าอย่างน้อย 1")
        if demand_per_person <= 0:
            raise ValueError("demand_per_person ต้องมากกว่า 0")
        if storage_factor <= 0:
            raise ValueError("storage_factor ต้องมากกว่า 0")

        tank_volume_L = float(persons) * demand_per_person * storage_factor
        tank_volume_gal = tank_volume_L / 3.785

        return {
            "persons": persons,
            "demand_per_person": demand_per_person,
            "storage_factor": storage_factor,
            "tank_volume_L": round(tank_volume_L, 1),
            "tank_volume_gal": round(tank_volume_gal, 1),
        }

    @staticmethod
    def instantaneous_heater_power(
        flow_Ls: float,
        delta_T: float = 40.0,
        efficiency: float = 0.95,
    ) -> dict:
        """คำนวณกำลังของเครื่องทำน้ำร้อนแบบไม่มีถังเก็บ (Instantaneous Heater).

        ``P = Q × ρ × Cp × ΔT / η`` (kW)

        Parameters
        ----------
        flow_Ls : float
            อัตราการไหลของน้ำ (L/s)
        delta_T : float, optional
            อุณหภูมิที่เพิ่มขึ้น (°C), default 40.0 (typical Thai: 25°C → 65°C)
        efficiency : float, optional
            ประสิทธิภาพเครื่อง, default 0.95 (electric), 0.80 (gas)

        Returns
        -------
        dict
            ``{flow_Ls, delta_T_C, efficiency, power_kW}``
        """
        if flow_Ls <= 0:
            raise ValueError("flow_Ls ต้องมากกว่า 0")
        if delta_T <= 0:
            raise ValueError("delta_T ต้องมากกว่า 0")
        if not (0 < efficiency <= 1):
            raise ValueError("efficiency ต้องอยู่ระหว่าง 0 ถึง 1")

        # Q in kg/s = flow_Ls × ρ/1000 (because ρ=1000 kg/m³, 1 L = 0.001 m³)
        mass_flow_kg_s = flow_Ls  # 1 L of water = 1 kg

        # P (kW) = mass_flow (kg/s) × Cp (kJ/kg·°C) × ΔT (°C) / η
        power_kW = mass_flow_kg_s * CP * delta_T / efficiency

        return {
            "flow_Ls": flow_Ls,
            "delta_T_C": delta_T,
            "efficiency": efficiency,
            "power_kW": round(power_kW, 2),
        }

    @staticmethod
    def circulation_flow(heat_loss_kW: float, delta_T_min: float = 5.0) -> dict:
        """คำนวณอัตราการไหลของปั๊มหมุนเวียนน้ำร้อน (Circulation Pump).

        ``Q_circ = heat_loss / (Cp × ΔT)``

        Parameters
        ----------
        heat_loss_kW : float
            การสูญเสียความร้อนของระบบ (kW)
        delta_T_min : float, optional
            อุณหภูมิลดลงที่ยอมรับได้ในวงจร (°C), default 5.0

        Returns
        -------
        dict
            ``{heat_loss_kW, delta_T_min_C, circulation_flow_Ls,
               circulation_flow_L_min}``
        """
        if heat_loss_kW <= 0:
            raise ValueError("heat_loss_kW ต้องมากกว่า 0")
        if delta_T_min <= 0:
            raise ValueError("delta_T_min ต้องมากกว่า 0")

        # Q_circ (kg/s) = heat_loss (kW) / (Cp (kJ/kg·°C) × ΔT (°C))
        # 1 kg/s ≈ 1 L/s
        circ_flow_Ls = heat_loss_kW / (CP * delta_T_min)
        circ_flow_L_min = circ_flow_Ls * 60.0

        return {
            "heat_loss_kW": heat_loss_kW,
            "delta_T_min_C": delta_T_min,
            "circulation_flow_Ls": round(circ_flow_Ls, 4),
            "circulation_flow_L_min": round(circ_flow_L_min, 3),
        }
