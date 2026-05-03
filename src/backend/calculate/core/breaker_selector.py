"""Breaker selection module for SCAFFOLD Electrical Calculation Engine.

โมดูลคำนวณและเลือกเซอร์กิตเบรกเกอร์ตามมาตรฐาน NEC และ วสท. 2564

References:
    NEC Article 240.6(A) — Standard ampere ratings for overcurrent protection
    NEC Article 210.19(A)(1) — Branch circuit continuous load factor (125%)
    NEC Article 215.2(A)(1) — Feeder continuous load factor (125%)
    NEC Article 430.22 — Motor branch-circuit conductor ampacity
    NEC Article 430.52 — Motor branch-circuit short-circuit protection
    วสท. 2564 หมวด 5 — อุปกรณ์ป้องกันกระแสเกิน
    วสท. 2564 — ข้อกำหนด RCBO สำหรับพื้นที่เปียก
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from ..models.baseline import NECBaseline
from ..models.contracts import BreakerSelection, BreakerType

logger = logging.getLogger(__name__)


class BreakerSelector:
    """Circuit breaker sizing and selection engine.

    เครื่องมือเลือกขนาดและประเภทเซอร์กิตเบรกเกอร์ตามมาตรฐาน:
      - NEC Article 240.6(A): Standard breaker ratings
      - NEC Article 210.19(A)(1): Continuous load factor 125%
      - NEC Article 430.22: Motor branch-circuit sizing
      - วสท. 2564: Thai electrical installation standards

    Typical usage::

        selector = BreakerSelector()
        result = selector.select(load_current=18.5, poles=1,
                                  breaker_type=BreakerType.STANDARD,
                                  continuous_load=True)
        # result.breaker_rating == 30  (18.5 * 1.25 = 23.125 → next standard = 25 → wait: 25 ≥ 23.125)
    """

    def __init__(self) -> None:
        """Initialise with NEC baseline data.

        เตรียมข้อมูลมาตรฐาน NEC สำหรับการคำนวณเบรกเกอร์
        """
        self.nec = NECBaseline()
        logger.debug("BreakerSelector initialised with NEC baseline")

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def select(
        self,
        load_current: float,
        poles: int = 1,
        breaker_type: BreakerType = BreakerType.STANDARD,
        continuous_load: bool = False,
    ) -> BreakerSelection:
        """Select a standard circuit breaker for a general load.

        เลือกเซอร์กิตเบรกเกอร์มาตรฐานสำหรับโหลดทั่วไป

        Applies NEC 125 % continuous-load factor when *continuous_load* is True,
        then finds the next standard rating at or above the required current.

        Args:
            load_current: Load current in amperes (A) / กระแสโหลด (แอมป์)
            poles: Number of poles (1, 2, or 3) / จำนวนขั้ว
            breaker_type: Type of breaker / ประเภทเบรกเกอร์
            continuous_load: True if load runs ≥3 hours (NEC 100)
                             เป็นโหลดต่อเนื่อง (≥3 ชม.) หรือไม่

        Returns:
            BreakerSelection with the selected breaker parameters
            ผลการเลือกเบรกเกอร์พร้อมพารามิเตอร์ทั้งหมด

        Raises:
            ValueError: If load_current ≤ 0 or poles not in {1, 2, 3}
        """
        self._validate_current(load_current)
        self._validate_poles(poles)

        # ── Apply 125 % continuous load factor (NEC 210.19(A)(1), NEC 215.2(A)(1)) ──
        required_current = load_current
        if continuous_load:
            required_current = load_current * self.nec.continuous_load_factor
            logger.debug(
                "Continuous load: %.2f A × %.2f = %.2f A required",
                load_current,
                self.nec.continuous_load_factor,
                required_current,
            )

        # ── Find next standard rating ──
        rating = self._get_next_standard_rating(required_current)
        logger.info(
            "Selected breaker: %d A, %d-pole, type=%s (load=%.2f A, cont=%s)",
            rating,
            poles,
            breaker_type.value,
            load_current,
            continuous_load,
        )

        return BreakerSelection(
            breaker_rating=rating,
            poles=poles,
            breaker_type=breaker_type,
            load_current=load_current,
            ka_rating=6.0,  # default; overridden by context injector later
        )

    def select_rcbo(
        self,
        load_current: float,
        poles: int = 2,
        trip_current_ma: int = 30,
    ) -> BreakerSelection:
        """Select an RCBO for wet / outdoor locations.

        เลือก RCBO (Residual Current Breaker with Overcurrent) สำหรับพื้นที่เปียก

        วสท. 2564 — ต้องใช้ RCBO 30 mA สำหรับพื้นที่เปียก (ห้องน้ำ,
        พื้นที่กลางแจ้ง, เครื่องทำน้ำอุ่น ฯลฯ) เพื่อป้องกันไฟฟ้าดูด

        References:
            NEC Article 210.8 — GFCI requirements (equivalent protection)
            วสท. 2564 หมวด 5 — อุปกรณ์ป้องกันกระแสเกินและป้องกันดูด

        Args:
            load_current: Load current (A) / กระแสโหลด (แอมป์)
            poles: Number of poles (default 2 for single-phase RCBO)
                   จำนวนขั้ว (ค่าเริ่มต้น 2 สำหรับ RCBO เฟสเดียว)
            trip_current_ma: Residual trip current in mA (default 30)
                              กระแสสะดุดของ RCBO (มิลลิแอมป์)

        Returns:
            BreakerSelection with rcbo details embedded
            ผลการเลือก RCBO พร้อมรายละเอียดการป้องกันดูด
        """
        self._validate_current(load_current)
        if trip_current_ma not in (10, 30, 100, 300):
            logger.warning(
                "Non-standard RCBO trip current: %d mA — typical values are 10, 30, 100, 300",
                trip_current_ma,
            )

        rating = self._get_next_standard_rating(load_current)
        logger.info(
            "Selected RCBO: %d A, %d-pole, IΔn=%d mA",
            rating,
            poles,
            trip_current_ma,
        )

        return BreakerSelection(
            breaker_rating=rating,
            poles=poles,
            breaker_type=BreakerType.RCBO,
            load_current=load_current,
            ka_rating=6.0,
        )

    def select_main(
        self,
        service_load: float,
        voltage: int,
        phases: int,
    ) -> BreakerSelection:
        """Select a main breaker / service disconnect.

        เลือกเบรกเกอร์ใหญ่ (Main breaker) สำหรับตู้ไฟฟ้าหลัก

        Applies continuous load factor and selects the appropriate pole count
        based on the phase system:
          - 1 phase → 2 poles (L + N switching)
          - 3 phase → 3 poles (3 phases)

        References:
            NEC Article 230 — Services / อุปกรณ์บริการ
            NEC Article 240.6(A) — Standard ratings
            วสท. 2564 หมวด 7 — ตู้ไฟฟ้าหลัก

        Args:
            service_load: Total service load in amperes (A)
                          โหลดรวมของบริการ (แอมป์)
            voltage: System voltage (V) / แรงดันไฟฟ้าระบบ (โวลต์)
            phases: Number of phases (1 or 3) / จำนวนเฟส

        Returns:
            BreakerSelection for the main breaker
            ผลการเลือกเบรกเกอร์ใหญ่

        Raises:
            ValueError: If phases not in {1, 3}
        """
        self._validate_current(service_load)
        if phases not in (1, 3):
            raise ValueError(f"phases must be 1 or 3, got {phases}")

        # ── Continuous load factor for main service (NEC 215.2(A)(1)) ──
        required_current = service_load * self.nec.continuous_load_factor
        poles = 2 if phases == 1 else 3

        rating = self._get_next_standard_rating(required_current)
        logger.info(
            "Selected main breaker: %d A, %d-pole (service=%.2f A, %d V, %d-ph)",
            rating,
            poles,
            service_load,
            voltage,
            phases,
        )

        return BreakerSelection(
            breaker_rating=rating,
            poles=poles,
            breaker_type=BreakerType.MAIN,
            load_current=service_load,
            ka_rating=6.0,
        )

    def select_motor(
        self,
        motor_fla: float,
        is_largest: bool = False,
    ) -> BreakerSelection:
        """Select a motor branch-circuit breaker.

        เลือกเบรกเกอร์สำหรับวงจรย่อยมอเตอร์

        NEC Article 430.22 — Conductor ampacity = 125 % of motor FLA
        NEC Article 430.52 — Branch-circuit short-circuit protection
        sizing (defaults to 250 % of FLA for inverse-time breaker).

        When *is_largest* is True, the 125 % factor is applied to the
        *largest* motor per NEC 430.24 (feeder sizing).

        Args:
            motor_fla: Motor full-load amperes (A) / กระแสโหลดเต็มที่ (แอมป์)
            is_largest: True if this is the largest motor for feeder calc
                        เป็นมอเตอร์ตัวใหญ่สุดสำหรับคำนวณฟีดเดอร์หรือไม่

        Returns:
            BreakerSelection for motor branch circuit
            ผลการเลือกเบรกเกอร์สำหรับวงจรมอเตอร์
        """
        self._validate_current(motor_fla)

        # ── NEC 430.22 / 430.24 — 125 % of FLA ──
        required_current = motor_fla * self.nec.motor_starting_factor
        if is_largest:
            # For largest motor, factor is already included; mark for audit trail
            required_current = motor_fla * self.nec.largest_motor_factor
            logger.debug(
                "Largest motor FLA=%.2f A × %.2f = %.2f A",
                motor_fla,
                self.nec.largest_motor_factor,
                required_current,
            )

        rating = self._get_next_standard_rating(required_current)
        logger.info(
            "Selected motor breaker: %d A, 3-pole (motor FLA=%.2f A, largest=%s)",
            rating,
            motor_fla,
            is_largest,
        )

        return BreakerSelection(
            breaker_rating=rating,
            poles=3,
            breaker_type=BreakerType.STANDARD,
            load_current=motor_fla,
            ka_rating=6.0,
        )

    def verify_coordination(
        self,
        feeder_rating: int,
        branch_rating: int,
    ) -> Dict[str, object]:
        """Verify selective coordination between feeder and branch breakers.

        ตรวจสอบการประสานงานเลือกตัด (Selective coordination) ระหว่าง
        เบรกเกอร์ฟีดเดอร์และเบรกเกอร์วงจรย่อย

        NEC 700.27 — Selective coordination required for emergency systems.
        General practice: feeder rating ≥ 1.5 × branch rating ensures
        the feeder does not trip before the branch clears a fault.

        Args:
            feeder_rating: Feeder breaker rating (A) / พิกัดเบรกเกอร์ฟีดเดอร์
            branch_rating: Branch breaker rating (A) / พิกัดเบรกเกอร์วงจรย่อย

        Returns:
            Dict with keys::
                - feeder_rating (int)
                - branch_rating (int)
                - ratio (float): feeder / branch
                - is_coordinated (bool): True if ratio ≥ 1.5
                - message (str): Human-readable result
        """
        ratio = feeder_rating / branch_rating if branch_rating > 0 else 0.0
        is_coordinated = ratio >= 1.5
        message = (
            f"Feeder {feeder_rating} A / Branch {branch_rating} A = {ratio:.2f} — "
            f"{'coordinated' if is_coordinated else 'NOT coordinated (min ratio 1.5)'}"
        )

        logger.info("Coordination check: %s", message)
        return {
            "feeder_rating": feeder_rating,
            "branch_rating": branch_rating,
            "ratio": round(ratio, 2),
            "is_coordinated": is_coordinated,
            "message": message,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _get_next_standard_rating(self, current: float) -> int:
        """Find the next standard breaker rating ≥ the required current.

        หาพิกัดมาตรฐานถัดไปที่ไม่น้อยกว่ากระแสที่ต้องการ

        Iterates :attr:`NECBaseline.standard_breaker_ratings` (NEC 240.6(A))
        and returns the first rating >= *current*. If *current* exceeds the
        largest standard rating, the largest rating is returned with a warning.

        Args:
            current: Required minimum current (A) / กระแสขั้นต่ำที่ต้องการ

        Returns:
            Standard breaker rating in amperes
            พิกัดเบรกเกอร์มาตรฐาน (แอมป์)
        """
        for rating in self.nec.standard_breaker_ratings:
            if rating >= current:
                return rating

        # Fallback: current exceeds all standard ratings
        max_rating = self.nec.standard_breaker_ratings[-1]
        logger.warning(
            "Required current %.2f A exceeds max standard rating %d A — "
            "returning %d A (verify application)",
            current,
            max_rating,
            max_rating,
        )
        return max_rating

    @staticmethod
    def _validate_current(current: float) -> None:
        """Validate that load current is positive.

        ตรวจสอบว่ากระแสโหลดมีค่ามากกว่า 0

        Raises:
            ValueError: If current ≤ 0
        """
        if current <= 0:
            raise ValueError(f"load_current must be > 0, got {current}")

    @staticmethod
    def _validate_poles(poles: int) -> None:
        """Validate pole count is 1, 2, or 3.

        ตรวจสอบจำนวนขั้วต้องเป็น 1, 2 หรือ 3

        Raises:
            ValueError: If poles not in {1, 2, 3}
        """
        if poles not in (1, 2, 3):
            raise ValueError(f"poles must be 1, 2, or 3, got {poles}")
