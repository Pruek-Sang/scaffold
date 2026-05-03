"""Central configuration for the SCAFFOLD Electrical Calculation Engine.

Aggregates all configurable constants into a single dataclass so that
the pipeline and individual modules can reference them from one source.
Values default to วสท. 2564 / NEC 2020 limits, appropriate for Thai
residential and commercial electrical design.

References:
    NEC NFPA 70 — National Electrical Code
    IEC 60364 — Low-voltage electrical installations
    วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict


@dataclass(frozen=True)
class CalculateConfig:
    """Central configuration for the calculation engine.

    รวมค่าคงที่กำหนดค่าทั้งหมดสำหรับการทำงานของ calculation engine
    """

    # ── Voltage drop limits (วสท. 2564 / NEC 210.19(A)(1)) ────────────────
    VD_LIMIT_BRANCH_PERCENT: float = 3.0
    """วงจรย่อย (Branch circuit) ไม่เกิน 3%"""
    VD_LIMIT_FEEDER_PERCENT: float = 2.0
    """วงจรป้อน (Feeder) ไม่เกิน 2%"""
    VD_LIMIT_TOTAL_PERCENT: float = 5.0
    """รวมทั้งหมด ไม่เกิน 5%"""

    # ── Default parameters ──────────────────────────────────────────────────
    DEFAULT_POWER_FACTOR: float = 0.85
    """ตัวประกอบกำลังเริ่มต้น"""
    DEFAULT_AMBIENT_TEMP_C: float = 30.0
    """อุณหภูมิแวดล้อมเริ่มต้น (°C)"""
    DEFAULT_CONDUCTOR_TEMP_RATING: int = 75
    """พิกัดอุณหภูมิตัวนำเริ่มต้น (°C) — 75°C"""

    # ── Thai standard voltages ──────────────────────────────────────────────
    VOLTAGE_1PH: int = 230
    """แรงดันเฟสเดียวมาตรฐานไทย (โวลต์)"""
    VOLTAGE_3PH: int = 400
    """แรงดันสามเฟสมาตรฐานไทย (โวลต์)"""

    # ── Continuous load factor (NEC 210.19(A)(1) / วสท. 2564) ────────────
    CONTINUOUS_LOAD_FACTOR: float = 1.25
    """โหลดต่อเนื่อง ≥ 3 ชม. ต้องคูณ 1.25"""

    # ── Safety minimums (วสท. 2564) ─────────────────────────────────────────
    MIN_WIRE_SIZE_MM2: float = 2.5
    """ขนาดสายไฟฟ้าขั้นต่ำ 2.5 mm² สำหรับวงจรไฟฟ้ากำลัง (12 AWG)"""

    # ── Residential limits ──────────────────────────────────────────────────
    MAX_RESIDENTIAL_LOAD_KW: float = 30.0
    """โหลดรวมสูงสุดสำหรับบ้านพักอาศัย (กิโลวัตต์)"""

    # ── Derating defaults ───────────────────────────────────────────────────
    DEFAULT_SOIL_RESISTIVITY: float = 0.0
    """ความต้านทานความร้อนของดินเริ่มต้น (0 = ไม่ได้ฝัง)"""
    DEFAULT_INSULATION_THICKNESS_MM: float = 0.0
    """ความหนาฉนวนกันความร้อนเริ่มต้น (0 = ไม่มี)"""
    DEFAULT_NUM_CONDUCTORS: int = 3
    """จำนวนตัวนำไฟฟ้าเริ่มต้นในท่อ"""

    # ── kA rating defaults ──────────────────────────────────────────────────
    DEFAULT_KA_RATING: float = 6.0
    """พิกัด kA เริ่มต้นสำหรับเบรกเกอร์ทั่วไป"""

    # ── EV charger defaults ─────────────────────────────────────────────────
    EV_DEFAULT_CAPACITY_KW: float = 7.0
    """ความจุที่ชาร์จ EV เริ่มต้น (kW) — Medium"""
    EV_DEFAULT_DISTANCE_M: float = 15.0
    """ระยะทางเริ่มต้นจากตู้ถึงที่ชาร์จ (เมตร)"""

    # ── Solar PV defaults ───────────────────────────────────────────────────
    SOLAR_DEFAULT_DISTANCE_M: float = 10.0
    """ระยะทางเริ่มต้นจากแผงถึงอินเวอร์เตอร์ (เมตร)"""
    SOLAR_DEFAULT_PANEL_VOLTAGE: float = 48.0
    """แรงดัน DC เริ่มต้นของแผง (โวลต์)"""
