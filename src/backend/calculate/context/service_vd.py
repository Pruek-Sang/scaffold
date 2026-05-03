"""Service Entrance Voltage Drop injector.

ตัวตรวจสอบและคำนวณแรงดันตกในวงจรบริการ (หม้อแปลง → MDB)

This injector calculates voltage drop from the utility transformer to the
Main Distribution Board (MDB) and ensures compliance with วสท. 2564:
  - Service entrance VD ≤ 2%
  - Total VD (service + worst branch) ≤ 5%

References:
    NEC Article 210.19(A)(1) — Voltage drop: Feeder ≤ 2%, Branch ≤ 3%, Total ≤ 5%
    NEC Article 215.2(A)(1) — Feeders
    NEC Article 230 — Services
    IEC 60364-5-52 — Voltage drop in electrical installations
    วสท. 2564 หมวด 2.4 — แรงดันตก
        - หม้อแปลง → ตู้ไฟฟ้าหลัก: ไม่เกิน 2%
        - รวมทั้งหมด (service + farthest branch): ไม่เกิน 5%
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, Optional

from ..core.voltage_drop import VoltageDropCalculator
from ..models.contracts import (
    ConductorMaterial,
    DesignRequest,
    DesignResult,
    VoltageType,
)

logger = logging.getLogger(__name__)

# ── Physical constants ─────────────────────────────────────────────────────────

_SQRT3 = math.sqrt(3.0)
_METERS_TO_FEET = 3.28084


# ──────────────────────────────────────────────────────────────────────────────
#  ServiceVDInjector
# ──────────────────────────────────────────────────────────────────────────────


class ServiceVDInjector:
    """Service Entrance Voltage Drop calculator.

    เครื่องคำนวณแรงดันตกในวงจรบริการ (หม้อแปลง → MDB)

    วสท. 2564 ข้อกำหนด:
        - แรงดันตกในวงจรบริการ ≤ 2% (หม้อแปลง → MDB)
        - แรงดันตกรวม (service + farthest branch) ≤ 5%

    This injector:
      1. Detects if service VD calculation is needed (long distance > 50 m,
         commercial/industrial site).
      2. Calculates service VD using line-to-line or line-to-neutral formula.
      3. Warns if VD > 2% and suggests larger service wire.
      4. Calculates total VD = service VD + worst branch VD and warns if > 5%.
    """

    SERVICE_VD_LIMIT_PERCENT = 2.0
    """Maximum service entrance voltage drop: 2% per วสท. 2564."""

    LONG_SERVICE_THRESHOLD_M = 50.0
    """Distance (meters) above which service VD should ALWAYS be calculated."""

    def __init__(self) -> None:
        self._vd_calc = VoltageDropCalculator()

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def should_inject(self, request: DesignRequest) -> bool:
        """Determine whether service VD injection is warranted.

        ตรวจสอบว่าควรคำนวณแรงดันตกในวงจรบริการหรือไม่

        Returns ``True`` when ANY of these conditions apply:
          - ``SiteContext.distance_to_transformer > 50 m``
          - ``building_type`` is commercial, factory, or office
          - ``SiteContext`` explicitly requests service VD calculation

        Args:
            request: The design request to inspect.

        Returns:
            True if service VD should be calculated.
        """
        # ── Check distance ──────────────────────────────────────────────
        if request.site_context is not None:
            dist = request.site_context.distance_to_transformer
            if dist is not None and dist > self.LONG_SERVICE_THRESHOLD_M:
                logger.debug(
                    "Service VD triggered: distance_to_transformer=%.1f m > %.0f m",
                    dist,
                    self.LONG_SERVICE_THRESHOLD_M,
                )
                return True

        # ── Check building type ─────────────────────────────────────────
        if request.building_type is not None:
            bt = request.building_type.lower()
            commercial_keywords = (
                "พาณิชย์",
                "commercial",
                "โรงงาน",
                "factory",
                "office",
                "สำนักงาน",
                "อาคาร",
                "building",
            )
            if any(kw in bt for kw in commercial_keywords):
                logger.debug(
                    "Service VD triggered: building_type='%s' (commercial/industrial)",
                    request.building_type,
                )
                return True

        # ── Check if user explicitly requested in metadata ──────────────
        if request.metadata is not None:
            if request.metadata.get("calculate_service_vd", False):
                logger.debug("Service VD triggered: explicitly requested in metadata")
                return True

        logger.debug(
            "Service VD skipped: distance=%.1f m, building_type=%s",
            request.site_context.distance_to_transformer if request.site_context else 0.0,
            request.building_type,
        )
        return False

    def inject(self, request: DesignRequest, result: DesignResult) -> DesignResult:
        """Calculate service entrance VD and attach results.

        คำนวณแรงดันตกในวงจรบริการและแนบผลลัพธ์

        Steps:
          1. Determine service distance and current.
          2. Calculate service voltage drop (3-phase or single-phase).
          3. Check compliance against 2% limit; warn if exceeded.
          4. Compute total VD = service VD + worst branch VD; warn if > 5%.
          5. Store all results in ``result.metadata['service_vd']``.

        Args:
            request: The design request (used for site context and load data).
            result: The DesignResult to modify in place.

        Returns:
            The same DesignResult instance (modified in place).
        """
        # ── Step 1: Determine parameters ────────────────────────────────
        service_distance_m = self._resolve_service_distance(request)
        service_current_a = self._resolve_service_current(request, result)
        phase_type = self._resolve_phase_type(request)
        voltage_v = self._resolve_service_voltage(request)
        wire_size = self._resolve_service_wire_size(request, result)

        # ── Step 2: Calculate service VD ────────────────────────────────
        service_result = self.calculate_service_vd(
            service_current_a=service_current_a,
            distance_m=service_distance_m,
            voltage_v=voltage_v,
            wire_size=wire_size,
            phase_type=phase_type,
        )

        # ── Step 3: Check compliance ────────────────────────────────────
        if not service_result["is_compliant"]:
            warning = (
                f"Service entrance VD = {service_result['vd_percent']:.2f}% "
                f"(limit: {self.SERVICE_VD_LIMIT_PERCENT:.0f}% per วสท. 2564). "
                f"{service_result['recommendation']}"
            )
            if warning not in result.warnings:
                result.warnings.append(warning)
            logger.warning(warning)

        # ── Step 4: Total VD check ──────────────────────────────────────
        worst_branch_vd = self._find_worst_branch_vd(result)
        total_vd_percent = service_result["vd_percent"] + worst_branch_vd
        total_compliant = total_vd_percent <= 5.0

        if not total_compliant:
            total_warning = (
                f"Total voltage drop (service {service_result['vd_percent']:.2f}% + "
                f"worst branch {worst_branch_vd:.2f}%) = {total_vd_percent:.2f}%. "
                f"Exceeds 5% limit per วสท. 2564. "
                f"Recommend increasing service wire size or reducing branch distance."
            )
            if total_warning not in result.warnings:
                result.warnings.append(total_warning)
            logger.warning(total_warning)

        # ── Step 5: Store results ───────────────────────────────────────
        meta: Dict[str, Any] = {
            "service_distance_m": round(service_distance_m, 1),
            "service_current_a": round(service_current_a, 2),
            "service_voltage_v": voltage_v,
            "phase_type": phase_type,
            "wire_size": wire_size,
            **service_result,
            "worst_branch_vd_percent": round(worst_branch_vd, 2),
            "total_vd_percent": round(total_vd_percent, 2),
            "total_compliant": total_compliant,
        }

        if result.metadata is None:
            result.metadata = {}
        result.metadata["service_vd"] = meta

        logger.info(
            "Service VD: dist=%.1f m, I=%.1f A, %s, %s → "
            "vd=%.2f%% (%s), total=%.2f%% (%s)",
            service_distance_m,
            service_current_a,
            wire_size,
            phase_type,
            service_result["vd_percent"],
            "OK" if service_result["is_compliant"] else "WARN",
            total_vd_percent,
            "OK" if total_compliant else "WARN",
        )

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Calculation Methods
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_service_vd(
        self,
        service_current_a: float,
        distance_m: float,
        voltage_v: float,
        wire_size: str = "50",
        phase_type: str = "single",
        material: ConductorMaterial = ConductorMaterial.COPPER,
        power_factor: float = 0.85,
    ) -> Dict[str, Any]:
        """Calculate service entrance voltage drop.

        คำนวณแรงดันตกในวงจรบริการ

        Formulas:
            Single-phase:
                VD = 2 × L_ft × I × Z_eff / 1000
                VD% = VD / V_L-N × 100

            Three-phase:
                VD = √3 × L_ft × I × Z_eff / 1000
                VD% = VD / V_L-L × 100

        References:
            NEC Chapter 9, Table 8 — Conductor resistance at 75°C
            NEC Chapter 9, Table 9 — AC resistance and reactance
            วสท. 2564 หมวด 2.4 — แรงดันตกวงจรบริการ ≤ 2%

        Args:
            service_current_a: Total service current (amperes)
                               กระแสบริการรวม (แอมป์)
            distance_m: One-way distance from transformer to MDB (meters)
                        ระยะทางจากหม้อแปลงถึง MDB (เมตร)
            voltage_v: System voltage (line-to-line for 3-phase,
                       line-to-neutral for single-phase)
                       แรงดันระบบ
            wire_size: Service entrance conductor size AWG/kcmil
                       ขนาดสายบริการ (default "50" = 50 mm² ≈ 1/0 AWG)
            phase_type: "single" or "three" / เฟสเดียวหรือสามเฟส
            material: Conductor material / วัสดุตัวนำ
            power_factor: Power factor / ตัวประกอบกำลัง

        Returns:
            Dictionary with:
                - "vd_volts" (float): Voltage drop in volts
                - "vd_percent" (float): Voltage drop as percentage of system voltage
                - "is_compliant" (bool): True if vd_percent ≤ 2%
                - "recommendation" (str): Suggestion if not compliant
                - "wire_size" (str): Wire size used
                - "phase_type" (str): Phase type used
                - "distance_m" (float): Distance used
                - "current_a" (float): Current used
                - "voltage_v" (float): Voltage used
        """
        try:
            vd_volts, vd_percent = self._vd_calc.calculate_vd(
                current=service_current_a,
                distance_m=distance_m,
                wire_size=wire_size,
                voltage=voltage_v,
                power_factor=power_factor,
                material=material,
                phase_type=phase_type,
                conductor_temp_c=75.0,
            )
        except ValueError as exc:
            logger.error("Service VD calculation failed: %s", exc)
            return {
                "vd_volts": 0.0,
                "vd_percent": 999.0,
                "is_compliant": False,
                "recommendation": (
                    f"Calculation error: {exc}. "
                    f"Verify wire size '{wire_size}' is valid."
                ),
                "wire_size": wire_size,
                "phase_type": phase_type,
                "distance_m": distance_m,
                "current_a": service_current_a,
                "voltage_v": voltage_v,
            }

        is_compliant = vd_percent <= self.SERVICE_VD_LIMIT_PERCENT

        if is_compliant:
            recommendation = (
                f"Service VD = {vd_percent:.2f}% ≤ {self.SERVICE_VD_LIMIT_PERCENT:.0f}% "
                f"(วสท. 2564). Wire size {wire_size} is adequate."
            )
        else:
            # Suggest upsizing — determine next larger wire
            suggested_size = self._suggest_larger_wire(wire_size, material)
            recommendation = (
                f"Service VD = {vd_percent:.2f}% exceeds "
                f"{self.SERVICE_VD_LIMIT_PERCENT:.0f}% limit (วสท. 2564). "
                f"Consider upsizing service conductor from {wire_size} "
                f"to {suggested_size} or larger. "
                f"Alternatively, reduce service distance or increase voltage."
            )

        logger.debug(
            "Service VD: dist=%.1f m, I=%.1f A, V=%.0f V, %s, %s → "
            "VD=%.4f V (%.2f%%) %s",
            distance_m,
            service_current_a,
            voltage_v,
            wire_size,
            phase_type,
            vd_volts,
            vd_percent,
            "compliant" if is_compliant else "NON-COMPLIANT",
        )

        return {
            "vd_volts": round(vd_volts, 4),
            "vd_percent": round(vd_percent, 2),
            "is_compliant": is_compliant,
            "recommendation": recommendation,
            "wire_size": wire_size,
            "phase_type": phase_type,
            "distance_m": round(distance_m, 1),
            "current_a": round(service_current_a, 2),
            "voltage_v": voltage_v,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _resolve_service_distance(request: DesignRequest) -> float:
        """Determine service entrance distance.

        หาระยะทางของวงจรบริการ

        Priority:
          1. ``SiteContext.distance_to_transformer``
          2. ``request.metadata['service_distance_m']``
          3. Default lookup by building_type
          4. Fallback: 30 m (conservative minimum)

        Args:
            request: The design request.

        Returns:
            Service distance in meters.
        """
        # Priority 1: SiteContext
        if request.site_context is not None:
            dist = request.site_context.distance_to_transformer
            if dist is not None and dist > 0:
                return float(dist)

        # Priority 2: Metadata
        if request.metadata is not None:
            meta_dist = request.metadata.get("service_distance_m")
            if meta_dist is not None and isinstance(meta_dist, (int, float)) and meta_dist > 0:
                return float(meta_dist)

        # Priority 3: Building type defaults
        default_distances: Dict[str, float] = {
            "บ้านเดี่ยว": 20.0,
            "บ้านเดี่ยว_1ชั้น": 20.0,
            "บ้านเดี่ยว_2ชั้น": 25.0,
            "ทาวน์เฮ้าส์": 15.0,
            "townhouse": 15.0,
            "คอนโด": 30.0,
            "condo": 30.0,
            "อาคารพาณิชย์": 35.0,
            "commercial": 40.0,
            "โรงงาน": 50.0,
            "factory": 50.0,
            "office": 30.0,
            "สำนักงาน": 30.0,
        }

        if request.building_type is not None:
            bt = request.building_type.lower()
            # Try exact match first
            for key, dist in default_distances.items():
                if key.lower() in bt or bt in key.lower():
                    logger.debug(
                        "Service distance from building_type '%s': %.0f m",
                        request.building_type,
                        dist,
                    )
                    return dist

        # Fallback
        logger.debug("Service distance defaulting to 30 m (no context)")
        return 30.0

    @staticmethod
    def _resolve_service_current(request: DesignRequest, result: DesignResult) -> float:
        """Determine the total service current.

        หากระแสบริการรวม

        Priority:
          1. Main breaker load current from breaker_selections
          2. ``utility_service_size`` from DesignRequest
          3. Sum of all load currents from grouped circuits
          4. Fallback: 100 A

        Args:
            request: The design request.
            result: The DesignResult (used for breaker data).

        Returns:
            Service current in amperes.
        """
        # Priority 1: Main breaker load current
        for key, breaker in result.breaker_selections.items():
            if "main" in key.lower() or "mdb" in key.lower():
                if breaker.load_current > 0:
                    return breaker.load_current

        # Check all MAIN type breakers
        for breaker in result.breaker_selections.values():
            if breaker.breaker_type.value == "main" and breaker.load_current > 0:
                return breaker.load_current

        # Priority 2: Utility service size
        if request.utility_service_size > 0:
            return float(request.utility_service_size)

        # Priority 3: Sum from circuit groups (rough estimate)
        total_current = 0.0
        for group in result.grouped_circuits:
            total_current += group.total_current

        if total_current > 0:
            # Apply diversity factor for main service (typical 0.7–0.8)
            return round(total_current * 0.75, 1)

        # Fallback
        logger.debug("Service current defaulting to 100 A (no data)")
        return 100.0

    @staticmethod
    def _resolve_service_wire_size(request: DesignRequest, result: DesignResult) -> str:
        """Determine the service entrance wire size.

        หาขนาดสายบริการ

        Priority:
          1. ``result.metadata['service_wire_size']``
          2. From a main breaker wire sizing entry
          3. Default based on utility_service_size

        Args:
            request: The design request.
            result: The DesignResult.

        Returns:
            Wire size string (AWG/kcmil).
        """
        # Priority 1: Metadata
        if result.metadata is not None:
            ws = result.metadata.get("service_wire_size")
            if ws is not None and isinstance(ws, str):
                return ws

        # Priority 2: From wire_sizing for main breaker
        for key in result.wire_sizing:
            if "main" in key.lower() or "service" in key.lower():
                return result.wire_sizing[key].wire_size

        # Priority 3: Default by service size
        # Rough: 100 A → 1/0 AWG, 200 A → 3/0, etc.
        service_a = request.utility_service_size
        if service_a <= 60:
            return "6"
        elif service_a <= 100:
            return "1/0"
        elif service_a <= 150:
            return "2/0"
        elif service_a <= 200:
            return "3/0"
        elif service_a <= 300:
            return "350"
        elif service_a <= 400:
            return "500"
        else:
            return "500"  # Conservative default for large services

    @staticmethod
    def _resolve_phase_type(request: DesignRequest) -> str:
        """Determine whether the service is single-phase or three-phase.

        ตรวจสอบว่าระบบบริการเป็นเฟสเดียวหรือสามเฟส

        Args:
            request: The design request.

        Returns:
            "three" for 3-phase, "single" for single-phase.
        """
        if request.service_voltage in (
            VoltageType.THREE_PHASE_400V,
            VoltageType.THREE_PHASE_208V,
            VoltageType.THREE_PHASE_480V,
        ):
            return "three"
        return "single"

    @staticmethod
    def _resolve_service_voltage(request: DesignRequest) -> float:
        """Determine the nominal service voltage for VD calculation.

        หาแรงดันไฟฟ้าบริการที่ใช้คำนวณแรงดันตก

        For single-phase: uses line-to-neutral voltage (230 V for 400V system).
        For three-phase: uses line-to-line voltage (380 V for 400V system).

        Args:
            request: The design request.

        Returns:
            Voltage in volts.
        """
        voltage_map: Dict[VoltageType, float] = {
            VoltageType.SINGLE_PHASE_230V: 230.0,
            VoltageType.SINGLE_PHASE_120V: 120.0,
            VoltageType.SINGLE_PHASE_240V: 240.0,
            VoltageType.THREE_PHASE_400V: 380.0,  # L-L
            VoltageType.THREE_PHASE_208V: 208.0,
            VoltageType.THREE_PHASE_480V: 480.0,
        }
        return voltage_map.get(request.service_voltage, 230.0)

    @staticmethod
    def _find_worst_branch_vd(result: DesignResult) -> float:
        """Find the highest branch circuit voltage drop percentage.

        หาค่าแรงดันตกสูงสุดในวงจรย่อย

        Args:
            result: The DesignResult containing wire_sizing entries.

        Returns:
            Worst branch VD percentage (0.0 if no branches).
        """
        worst = 0.0
        for key, wire in result.wire_sizing.items():
            # Skip entries that are explicitly service / main
            if any(
                kw in key.lower()
                for kw in ("service", "main", "feeder")
            ):
                continue

            vd_pct = wire.voltage_drop_percent
            if vd_pct > worst:
                worst = vd_pct

        return worst

    @staticmethod
    def _suggest_larger_wire(
        current_size: str,
        material: ConductorMaterial,
    ) -> str:
        """Suggest a larger service wire size.

        แนะนำขนาดสายบริการที่ใหญ่ขึ้น

        Uses the ordered AWG list from the wire_sizer module.

        Args:
            current_size: Current wire size (AWG/kcmil).
            material: Conductor material (for ampacity table validation).

        Returns:
            Suggested larger wire size, or current_size if already largest.
        """
        from ..models.baseline import WireBaseline

        baseline = WireBaseline()
        amp_table = (
            baseline.copper_ampacity_75C
            if material == ConductorMaterial.COPPER
            else baseline.aluminum_ampacity_75C
        )

        # AWG sizes ordered largest → smallest
        awg_sizes = [
            "1000", "900", "800", "750", "700", "600", "500",
            "400", "350", "300", "250",
            "4/0", "3/0", "2/0", "1/0",
            "1", "2", "3", "4", "6", "8", "10", "12", "14",
        ]

        try:
            idx = awg_sizes.index(current_size)
        except ValueError:
            # Size not in list, just return it
            return current_size

        # Walk to larger sizes (lower index)
        for i in range(idx - 1, -1, -1):
            candidate = awg_sizes[i]
            if candidate in amp_table:
                return candidate

        return current_size  # Already at largest
