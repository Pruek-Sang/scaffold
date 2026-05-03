"""Sanitary / Plumbing Engineering Calculation Modules for SCAFFOLD BIM Engine.

Modules
-------
water_supply   — Water Supply System Design (ASPE / UPC / มอก.17)
drainage       — Drainage System Design (UPC / มอก.336)
septic         — Septic Tank & Soakaway Design (Thai Building Code / มอก.136)
pump           — Water Pump Selection
rainwater      — Storm Water Drainage (Rational Method / Thai Met Dept.)
hot_water      — Hot Water System Design

References
----------
ASPE Plumbing Design Handbook
UPC 2021 — Uniform Plumbing Code
IPC 2021 — International Plumbing Code
มอก. 17 — ท่อ PVC สำหรับน้ำดื่ม
มอก. 136 — ปูนซีเมนต์สำหรับงานบ่อบำบัดน้ำเสีย
มอก. 336 — ท่อ PVC สำหรับงานระบายน้ำ
วสท. 2001 — มาตรฐานการติดตั้งประปาสำหรับประเทศไทย
"""

from __future__ import annotations

from .water_supply import WaterSupply
from .drainage import DrainageDesign
from .septic import SepticSystem
from .pump import PumpSizing
from .rainwater import RainwaterDrainage
from .hot_water import HotWaterSystem
from .water_tank import WaterTank
from .backflow import BackflowPrevention

__all__ = [
    "WaterSupply",
    "DrainageDesign",
    "SepticSystem",
    "PumpSizing",
    "RainwaterDrainage",
    "HotWaterSystem",
    "WaterTank",
    "BackflowPrevention",
]
