"""Wire sizing engine — ampacity-based and voltage-drop-based sizing.

เครื่องมือเลือกขนาดสายไฟฟ้า — ทั้งตามพิกัดกระแสและแรงดันตก
อ้างอิงตาม NEC Table 310.16, NEC 250.122, และ วสท. 2564

References:
    NEC Table 310.16 — Allowable ampacities of insulated conductors (75°C column)
    NEC Table 250.122 — Minimum size equipment grounding conductors
    NEC Article 210.19(A)(1) — Branch circuit ampacity & voltage drop
    NEC Article 215.2(A)(1) — Feeder ampacity & voltage drop
    วสท. 2564 หมวด 2 — การเลือกขนาดสายไฟฟ้า
        - วงจรย่อย (Branch circuit): ขั้นต่ำ 2.5 mm² สำหรับวงจรไฟฟ้ากำลัง
        - วงจรแสงสว่าง (Lighting circuit): ขั้นต่ำ 1.5 mm²
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

from ..models.baseline import WireBaseline
from ..models.contracts import (
    ConductorMaterial,
    WireSizingResult,
)
from .voltage_drop import VoltageDropCalculator

logger = logging.getLogger(__name__)

# ── AWG sizes in descending order (largest → smallest wire gauge) ────────────
# Ordered list for upsizing logic (index 0 = largest)
_AWG_SIZES: List[str] = [
    "1000",
    "900",
    "800",
    "750",
    "700",
    "600",
    "500",
    "400",
    "350",
    "300",
    "250",
    "4/0",
    "3/0",
    "2/0",
    "1/0",
    "1",
    "2",
    "3",
    "4",
    "6",
    "8",
    "10",
    "12",
    "14",
]

# ── Ground wire sizing table: NEC Table 250.122 ──────────────────────────────
# breaker_rating → minimum ground wire size (AWG/kcmil)
# ตารางขนาดสายดินตามพิกัดเบรกเกอร์ — NEC 250.122
_GROUND_WIRE_TABLE: Dict[int, str] = {
    15: "14",
    20: "12",
    30: "10",
    40: "10",
    60: "10",
    100: "8",
    200: "6",
    300: "4",
    400: "3",
    500: "2",
    600: "1",
    800: "1/0",
    1000: "2/0",
    1200: "3/0",
    1600: "4/0",
    2000: "250",
    2500: "350",
    3000: "400",
    4000: "500",
    5000: "700",
    6000: "800",
}

# ── AWG → approximate mm² cross-section ─────────────────────────────────────
# สำหรับตรวจสอบขนาดขั้นต่ำตาม วสท. 2564 เท่านั้น
_AWG_TO_MM2: Dict[str, float] = {
    "14": 2.08,
    "12": 3.31,
    "10": 5.26,
    "8": 8.37,
    "6": 13.3,
    "4": 21.2,
    "3": 26.7,
    "2": 33.6,
    "1": 42.4,
    "1/0": 53.5,
    "2/0": 67.4,
    "3/0": 85.0,
    "4/0": 107.2,
    "250": 127.0,
    "300": 152.0,
    "350": 177.0,
    "400": 203.0,
    "500": 253.0,
    "600": 304.0,
    "700": 355.0,
    "750": 380.0,
    "800": 405.0,
    "900": 456.0,
    "1000": 507.0,
}

# ── Load types that require minimum 2.5 mm² per วสท. 2564 ────────────────────
_LOAD_TYPES_REQUIRING_2_5MM2: Tuple[str, ...] = (
    "hvac",
    "receptacle",
    "motor",
    "appliance",
    "water_heater",
    "ev_charger",
    "pump",
)


class WireSizer:
    """Wire sizing engine.

    เครื่องมือเลือกขนาดสายไฟฟ้า —
      - ตามพิกัดกระแส (Ampacity-based sizing — NEC Table 310.16)
      - ตามแรงดันตก (Voltage-drop-based sizing — NEC 210.19(A)(1))
      - ขนาดขั้นต่ำตาม วสท. 2564
      - สายดินตาม NEC 250.122
    """

    def __init__(self) -> None:
        self._wire_baseline = WireBaseline()
        self._vd_calc = VoltageDropCalculator()

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def size_by_ampacity(
        self,
        current: float,
        material: ConductorMaterial = ConductorMaterial.COPPER,
    ) -> WireSizingResult:
        """Find the smallest wire size meeting the required ampacity.

        เลือกขนาดสายไฟฟ้าที่เล็กล่าสุดที่รองรับกระแสที่ต้องการ
        ตาม NEC Table 310.16 (75°C column)

        Args:
            current: Required ampacity (amperes) / กระแสที่ต้องการ (แอมป์)
            material: Conductor material / วัสดุตัวนำ

        Returns:
            WireSizingResult with wire_size set by ampacity
            ผลการเลือกขนาดสายตามพิกัดกระแส

        Raises:
            ValueError: If current exceeds the largest available wire ampacity /
                       ถ้ากระแสเกินพิกัดของสายที่ใหญ่ที่สุด
        """
        if material == ConductorMaterial.COPPER:
            amp_table = self._wire_baseline.copper_ampacity_75C
        else:
            amp_table = self._wire_baseline.aluminum_ampacity_75C

        # Sort by wire size index (smallest → largest for lookup)
        sizes_in_order = _find_sizes_ascending(amp_table)

        selected_wire: Optional[str] = None
        selected_ampacity: int = 0

        for size in sizes_in_order:
            if amp_table[size] >= current:
                selected_wire = size
                selected_ampacity = amp_table[size]
                break

        if selected_wire is None:
            max_size = sizes_in_order[-1] if sizes_in_order else "unknown"
            raise ValueError(
                f"Required current {current:.1f} A exceeds maximum available "
                f"ampacity for {material.value}. Largest size: {max_size} "
                f"at {amp_table.get(max_size, '?')} A"
            )

        logger.debug(
            "Size by ampacity: I_req=%.1f A, %s → wire=%s (%d A @ 75°C)",
            current,
            material.value,
            selected_wire,
            selected_ampacity,
        )

        return WireSizingResult(
            wire_size=selected_wire,
            ampacity=selected_ampacity,
            derated_ampacity=None,
            voltage_drop=0.0,
            voltage_drop_percent=0.0,
            material=material,
            sized_for="ampacity",
        )

    def size_with_vd(
        self,
        current: float,
        distance_m: float,
        voltage: float,
        max_vd_percent: float = 3.0,
        material: ConductorMaterial = ConductorMaterial.COPPER,
        ambient_temp_c: float = 30.0,
        num_conductors: int = 3,
        power_factor: float = 0.85,
        load_type: Optional[str] = None,
        breaker_rating: Optional[int] = None,
    ) -> WireSizingResult:
        """Size wire considering both ampacity derating and voltage drop.

        เลือกขนาดสายไฟฟ้าโดยพิจารณาทั้งการลดทอนพิกัดและแรงดันตก

        Algorithm:
            1. Calculate total derating from ambient temp + grouping
            2. required_ampacity = current / total_derating
            3. Size by ampacity first (size_by_ampacity)
            4. Check voltage drop on selected wire
            5. If VD > max_vd_percent, upsize iteratively
            6. Apply minimum size enforcement (วสท. 2564)
            7. Return WireSizingResult with full metadata

        Args:
            current: Load current (amperes) / กระแสโหลด (แอมป์)
            distance_m: One-way conductor length (meters) /
                        ความยาวสายทางเดียว (เมตร)
            voltage: System nominal voltage (volts) / แรงดันระบบ (โวลต์)
            max_vd_percent: Maximum permissible voltage drop (%) /
                            แรงดันตกสูงสุดที่ยอมให้ (%)
                            Default 3% per วสท. 2564 for branch circuits
            material: Conductor material / วัสดุตัวนำ
            ambient_temp_c: Ambient temperature (°C) / อุณหภูมิแวดล้อม (°C)
            num_conductors: Number of current-carrying conductors /
                            จำนวนตัวนำที่นำกระแส
            power_factor: Load power factor / ตัวประกอบกำลัง
            load_type: Load type string for min size enforcement /
                       ประเภทโหลดสำหรับตรวจสอบขนาดขั้นต่ำ
            breaker_rating: Breaker rating for ground wire sizing (optional) /
                            พิกัดเบรกเกอร์สำหรับเลือกสายดิน (ถ้ามี)

        Returns:
            WireSizingResult with sizing justification
            ผลการเลือกขนาดสายพร้อมเหตุผล

        Raises:
            ValueError: If sizing fails (current too high, distance too long)
        """
        # ── Phase type detection ────────────────────────────────────────
        phase_type = "three" if voltage > 300 else "single"

        # ── Step 1: Derating ────────────────────────────────────────────
        from ..models.baseline import DeratingFactors

        total_derating, _breakdown = DeratingFactors.calculate_total_derating(
            ambient_temp_c=ambient_temp_c,
            num_conductors=num_conductors,
            conductor_temp_rating=75,
        )

        required_ampacity = current / total_derating if total_derating > 0 else current
        logger.debug(
            "VD sizing: I=%.1f A, derating=%.3f → required_ampacity=%.1f A",
            current,
            total_derating,
            required_ampacity,
        )

        # ── Step 2: Size by ampacity ────────────────────────────────────
        ampacity_result = self.size_by_ampacity(required_ampacity, material)
        selected_size = ampacity_result.wire_size

        # ── Step 3 + 4: Check voltage drop, upsize if needed ────────────
        phase_type_vd = "three" if phase_type == "three" else "single"

        vd_volts, vd_percent = self._vd_calc.calculate_vd(
            current=current,
            distance_m=distance_m,
            wire_size=selected_size,
            voltage=voltage,
            power_factor=power_factor,
            material=material,
            phase_type=phase_type_vd,
        )

        iterations = 0
        while vd_percent > max_vd_percent and iterations < len(_AWG_SIZES):
            # Upsize: find next larger wire
            upsize_result = self._upsize_wire(selected_size, material)
            if upsize_result is None:
                logger.warning(
                    "Cannot upsize further: already at largest wire size %s "
                    "but VD=%.2f%% > max=%.1f%%",
                    selected_size,
                    vd_percent,
                    max_vd_percent,
                )
                break

            selected_size = upsize_result
            vd_volts, vd_percent = self._vd_calc.calculate_vd(
                current=current,
                distance_m=distance_m,
                wire_size=selected_size,
                voltage=voltage,
                power_factor=power_factor,
                material=material,
                phase_type=phase_type_vd,
            )
            iterations += 1

        # ── Determine sizing justification ──────────────────────────────
        if iterations > 0:
            sized_for = "voltage_drop"
            logger.debug(
                "Upsized %d steps for VD compliance: final=%s, VD=%.2f%%",
                iterations,
                selected_size,
                vd_percent,
            )
        else:
            sized_for = "ampacity"

        # ── Step 6: Minimum size enforcement (วสท. 2564) ────────────────
        if load_type is not None:
            selected_size = self.enforce_minimum_size(load_type, selected_size)
            if sized_for != "voltage_drop":
                # Check if min size enforcement changed the wire
                if selected_size != ampacity_result.wire_size:
                    sized_for = "min_code"
                    # Recalculate VD with new size
                    vd_volts, vd_percent = self._vd_calc.calculate_vd(
                        current=current,
                        distance_m=distance_m,
                        wire_size=selected_size,
                        voltage=voltage,
                        power_factor=power_factor,
                        material=material,
                        phase_type=phase_type_vd,
                    )

        # ── Get final ampacity ──────────────────────────────────────────
        if material == ConductorMaterial.COPPER:
            final_ampacity = self._wire_baseline.copper_ampacity_75C.get(
                selected_size, 0
            )
        else:
            final_ampacity = self._wire_baseline.aluminum_ampacity_75C.get(
                selected_size, 0
            )

        derated_ampacity = final_ampacity * total_derating if final_ampacity > 0 else 0.0

        logger.info(
            "Wire sized: load_I=%.1f A, dist=%.1f m, V=%.0f V, %s → %s "
            "(amp=%d A, derated=%.1f A, VD=%.2f%%, reason=%s)",
            current,
            distance_m,
            voltage,
            material.value,
            selected_size,
            final_ampacity,
            derated_ampacity,
            vd_percent,
            sized_for,
        )

        return WireSizingResult(
            wire_size=selected_size,
            ampacity=final_ampacity,
            derated_ampacity=round(derated_ampacity, 2),
            voltage_drop=round(vd_volts, 4),
            voltage_drop_percent=round(vd_percent, 2),
            material=material,
            sized_for=sized_for,
        )

    def size_ground_wire(self, breaker_rating: int) -> str:
        """Select minimum ground wire size per NEC Table 250.122.

        เลือกขนาดสายดินขั้นต่ำตาม NEC 250.122

        Args:
            breaker_rating: Overcurrent device rating (amperes) /
                            พิกัดอุปกรณ์ป้องกันกระแสเกิน (แอมป์)

        Returns:
            Minimum ground wire size (AWG/kcmil)
            ขนาดสายดินขั้นต่ำ

        Raises:
            ValueError: If breaker_rating exceeds table limits
        """
        # Find the nearest standard breaker rating ≤ requested
        sorted_ratings = sorted(_GROUND_WIRE_TABLE.keys())

        if breaker_rating <= 0:
            raise ValueError(
                f"Breaker rating must be positive, got {breaker_rating}"
            )

        selected_rating = sorted_ratings[0]
        for rating in sorted_ratings:
            if breaker_rating <= rating:
                selected_rating = rating
                break
        else:
            # If breaker exceeds all table entries, use largest
            selected_rating = sorted_ratings[-1]

        ground_size = _GROUND_WIRE_TABLE[selected_rating]

        logger.debug(
            "Ground wire: breaker=%d A → %s AWG/kcmil (per NEC 250.122)",
            breaker_rating,
            ground_size,
        )
        return ground_size

    def enforce_minimum_size(self, load_type: str, current_size: str) -> str:
        """Enforce minimum wire size per วสท. 2564.

        บังคับใช้ขนาดสายไฟฟ้าขั้นต่ำตาม วสท. 2564

        Rules (วสท. 2564):
            - วงจรไฟฟ้ากำลัง (HVAC, RECEPTACLE, MOTOR, APPLIANCE):
              ขั้นต่ำ 2.5 mm² → 12 AWG (3.31 mm²)
            - วงจรแสงสว่าง (LIGHTING): ขั้นต่ำ 1.5 mm² → 14 AWG (2.08 mm²)
            - อื่นๆ: ใช้ขนาดตามที่คำนวณ

        Args:
            load_type: Load type string (e.g., "hvac", "lighting", "receptacle")
                       ประเภทโหลด
            current_size: Current selected wire size (AWG/kcmil)
                          ขนาดสายที่เลือกอยู่

        Returns:
            Enforced wire size — may be upgraded if current_size is too small
            ขนาดสายไฟฟ้าที่ผ่านการตรวจสอบขั้นต่ำ
        """
        normalized = load_type.lower()

        if normalized in _LOAD_TYPES_REQUIRING_2_5MM2:
            min_mm2 = 2.5
        elif normalized == "lighting":
            min_mm2 = 1.5
        else:
            # No minimum enforcement for other types
            return current_size

        current_mm2 = _AWG_TO_MM2.get(current_size, 999.0)

        if current_mm2 >= min_mm2:
            return current_size

        # Need to upgrade
        upgraded = self._upsize_to_min_mm2(current_size, min_mm2)
        logger.debug(
            "Min size enforcement (%s): %s (%.2f mm²) → %s "
            "(min required=%.1f mm² per วสท. 2564)",
            load_type,
            current_size,
            current_mm2,
            upgraded,
            min_mm2,
        )
        return upgraded

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _upsize_wire(
        self,
        current_size: str,
        material: ConductorMaterial,
    ) -> Optional[str]:
        """Find the next larger wire size.

        หาขนาดสายที่ใหญ่ขึ้นถัดไป

        Args:
            current_size: Current wire size / ขนาดสายปัจจุบัน
            material: Conductor material (for ampacity table validation) /
                      วัสดุตัวนำ (สำหรับตรวจสอบตารางพิกัด)

        Returns:
            Next larger wire size string, or None if already at largest
            ขนาดสายที่ใหญ่ขึ้นถัดไป, หรือ None ถ้าใหญ่ที่สุดแล้ว
        """
        if material == ConductorMaterial.COPPER:
            amp_table = self._wire_baseline.copper_ampacity_75C
        else:
            amp_table = self._wire_baseline.aluminum_ampacity_75C

        try:
            idx = _AWG_SIZES.index(current_size)
        except ValueError:
            # Current size not in list — try to find any larger size
            # that exists in the ampacity table
            logger.warning(
                "Wire size %s not in ordering list, using direct lookup",
                current_size,
            )
            return self._find_next_larger_direct(current_size, amp_table)

        # Walk backwards (smaller index = larger wire)
        for i in range(idx - 1, -1, -1):
            candidate = _AWG_SIZES[i]
            if candidate in amp_table:
                return candidate

        return None

    def _find_next_larger_direct(
        self,
        current_size: str,
        amp_table: Dict[str, int],
    ) -> Optional[str]:
        """Fallback: find next larger wire by direct ampacity comparison.

        วิธีสำรอง: หาขนาดที่ใหญ่ขึ้นโดยเปรียบเทียบพิกัดกระแสโดยตรง
        """
        current_amp = amp_table.get(current_size, 0)
        larger: Optional[str] = None
        larger_amp = current_amp

        for size, amp in amp_table.items():
            if amp > current_amp and (larger is None or amp < larger_amp):
                larger = size
                larger_amp = amp

        return larger

    def _upsize_to_min_mm2(self, current_size: str, min_mm2: float) -> str:
        """Upsize wire until cross-section meets minimum mm² requirement.

        เพิ่มขนาดสายจนกระทั่งพื้นที่หน้าตัดถึงค่าขั้นต่ำที่กำหนด
        """
        if current_size not in _AWG_SIZES:
            return current_size  # Cannot enforce on unlisted sizes

        idx = _AWG_SIZES.index(current_size)

        # Walk to larger sizes (lower index)
        for i in range(idx, -1, -1):
            candidate = _AWG_SIZES[i]
            candidate_mm2 = _AWG_TO_MM2.get(candidate, 0.0)
            if candidate_mm2 >= min_mm2:
                return candidate

        # Fallback: return current
        return current_size


# ── Utility ───────────────────────────────────────────────────────────────────


def _find_sizes_ascending(amp_table: Dict[str, int]) -> List[str]:
    """Return wire sizes from an ampacity table sorted from smallest to largest.

    เรียงขนาดสายไฟฟ้าจากเล็กไปใหญ่ตาม _AWG_SIZES ลำดับ
    """
    ordered = [s for s in reversed(_AWG_SIZES) if s in amp_table]
    return ordered if ordered else sorted(amp_table.keys(), key=lambda k: amp_table[k])
