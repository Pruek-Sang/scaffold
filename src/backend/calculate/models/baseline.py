"""Baseline electrical design parameters.

Industry-standard constants referencing:
  - NEC (National Electrical Code) NFPA 70
  - IEC 60364-5-52 (Low-voltage electrical installations)
  - วสท. 2564 (Electrical Installation Standards, Thailand)
  - EIT (Engineering Institute of Thailand) guidelines

All numeric constants match ACA_Mozart's baseline values exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class NECBaseline:
    """NEC / วสท. 2564 baseline requirements and constants.

    มาตรฐานการออกแบบระบบไฟฟ้า — ค่าคงที่พื้นฐานตาม NEC และ วสท. 2564

    References:
        NEC Article 210.19(A)(1) — Voltage drop (Feeder 2%, Branch 3%, Total 5%)
        NEC Article 215.2(A)(1) — Feeder minimum ampacity
        NEC Article 220.44 — Receptacle demand factors
        NEC Article 220.42 — Lighting demand factors
        NEC Article 240.6(A) — Standard breaker ratings
        NEC Table 310.16 — Conductor ampacities
        วสท. 2564 หมวด 2 — แรงดันตกและขนาดสายไฟฟ้า
    """

    # ── Voltage drop limits (percentage) ──────────────────────────────
    voltage_drop_feeder: float = 0.02   # 2% — วงจรป้อน (Feeder)
    voltage_drop_branch: float = 0.03   # 3% — วงจรย่อย (Branch circuit)
    voltage_drop_total: float = 0.05    # 5% — รวมทั้งหมด (Total)

    # ── Temperature ratings (Celsius) ────────────────────────────────
    conductor_temp_ratings: Dict[str, int] = field(
        default_factory=lambda: {"60C": 60, "75C": 75, "90C": 90}
    )

    # ── Continuous load factor (NEC 210.19(A)(1), NEC 215.2(A)(1)) ──
    continuous_load_factor: float = 1.25

    # ── Motor load factors (NEC 430.22) ──────────────────────────────
    motor_starting_factor: float = 1.25
    largest_motor_factor: float = 1.25

    # ── Demand factors for receptacles (NEC 220.44) ──────────────────
    receptacle_demand_factors: Dict[str, float] = field(
        default_factory=lambda: {"first_10kVA": 1.0, "remainder": 0.5}
    )

    # ── Lighting demand factors (NEC 220.42) ─────────────────────────
    lighting_demand_factors: Dict[str, float] = field(
        default_factory=lambda: {
            "dwelling_first_3000VA": 1.0,
            "dwelling_3001_to_120000VA": 0.35,
            "dwelling_over_120000VA": 0.25,
        }
    )

    # ── Standard circuit breaker ratings (Amperes) — NEC 240.6(A) ───
    standard_breaker_ratings: List[int] = field(
        default_factory=lambda: [
            15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100,
            110, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450,
            500, 600, 700, 800, 1000, 1200, 1600, 2000, 2500, 3000,
        ]
    )

    # ── Minimum circuit ampacities for specific loads ────────────────
    minimum_ampacities: Dict[str, int] = field(
        default_factory=lambda: {
            "receptacle_15A": 15,
            "receptacle_20A": 20,
            "small_appliance": 20,
            "laundry": 20,
            "bathroom": 20,
        }
    )


@dataclass(frozen=True)
class WireBaseline:
    """Wire sizing baseline data — NEC Table 310.16 (75°C column).

    ข้อมูลพื้นฐานสำหรับการคำนวณขนาดสายไฟฟ้า
    - ทองแดง (Copper) / อะลูมิเนียม (Aluminum)
    - ค่าความต้านทานที่ 75°C (Ω/1000ft)

    References:
        NEC Table 310.16 — Allowable ampacities of insulated conductors
        NEC Chapter 9, Table 8 — Conductor properties
        IEC 60228 — Classification of conductors
    """

    # ── Copper conductor ampacities at 75°C (NEC Table 310.16) ──────
    copper_ampacity_75C: Dict[str, int] = field(
        default_factory=lambda: {
            "14": 20,
            "12": 25,
            "10": 35,
            "8": 50,
            "6": 65,
            "4": 85,
            "3": 100,
            "2": 115,
            "1": 130,
            "1/0": 150,
            "2/0": 175,
            "3/0": 200,
            "4/0": 230,
            "250": 255,
            "300": 285,
            "350": 310,
            "400": 335,
            "500": 380,
            "600": 420,
            "700": 460,
            "750": 475,
            "800": 490,
            "900": 520,
            "1000": 545,
        }
    )

    # ── Aluminum conductor ampacities at 75°C ────────────────────────
    aluminum_ampacity_75C: Dict[str, int] = field(
        default_factory=lambda: {
            "12": 20,
            "10": 30,
            "8": 40,
            "6": 50,
            "4": 65,
            "3": 75,
            "2": 90,
            "1": 100,
            "1/0": 120,
            "2/0": 135,
            "3/0": 155,
            "4/0": 180,
            "250": 205,
            "300": 230,
            "350": 250,
            "400": 270,
            "500": 310,
            "600": 340,
            "700": 375,
            "750": 385,
            "800": 395,
            "900": 425,
            "1000": 445,
        }
    )

    # ── Copper conductor resistance (Ω/1000ft at 75°C) ──────────────
    # NEC Chapter 9, Table 8 — DC resistance at 75°C
    copper_resistance: Dict[str, float] = field(
        default_factory=lambda: {
            "14": 3.07,
            "12": 1.93,
            "10": 1.21,
            "8": 0.764,
            "6": 0.491,
            "4": 0.308,
            "3": 0.245,
            "2": 0.194,
            "1": 0.154,
            "1/0": 0.122,
            "2/0": 0.0967,
            "3/0": 0.0766,
            "4/0": 0.0608,
            "250": 0.0515,
            "300": 0.0429,
            "350": 0.0367,
            "400": 0.0321,
            "500": 0.0258,
            "600": 0.0214,
            "750": 0.0171,
            "1000": 0.0129,
        }
    )


@dataclass(frozen=True)
class ConduitBaseline:
    """Conduit sizing baseline data — NEC Chapter 9, Tables 1, 4.

    ข้อมูลพื้นฐานสำหรับการคำนวณขนาดท่อร้อยสายไฟฟ้า
    - เปอร์เซ็นต์การบรรจุสูงสุด (Maximum fill percentage)
    - ขนาดท่อมาตรฐานและเส้นผ่านศูนย์กลางภายใน
    - พื้นที่หน้าตัดของสายไฟฟ้า

    References:
        NEC Chapter 9, Table 1 — Maximum fill percentages
        NEC Chapter 9, Table 4 — Conduit dimensions
        วสท. 2564 หมวด 4 — การเลือกขนาดท่อร้อยสาย
    """

    # ── Maximum fill percentages (NEC Chapter 9, Table 1) ───────────
    # key = number of conductors, value = max fill ratio
    max_fill_percentage: Dict[int, float] = field(
        default_factory=lambda: {
            1: 0.53,  # 1 conductor
            2: 0.31,  # 2 conductors
            3: 0.40,  # 3 or more conductors
        }
    )

    # ── Conduit trade sizes and internal diameters (inches) ─────────
    conduit_sizes: Dict[str, float] = field(
        default_factory=lambda: {
            "1/2": 0.622,
            "3/4": 0.824,
            "1": 1.049,
            "1-1/4": 1.380,
            "1-1/2": 1.610,
            "2": 2.067,
            "2-1/2": 2.469,
            "3": 3.068,
            "3-1/2": 3.548,
            "4": 4.026,
            "5": 5.047,
            "6": 6.065,
        }
    )

    # ── Wire cross-sectional areas (square inches) ──────────────────
    wire_areas: Dict[str, float] = field(
        default_factory=lambda: {
            "14": 0.0097,
            "12": 0.0133,
            "10": 0.0211,
            "8": 0.0366,
            "6": 0.0507,
            "4": 0.0824,
            "3": 0.0973,
            "2": 0.1158,
            "1": 0.1562,
            "1/0": 0.1855,
            "2/0": 0.2223,
            "3/0": 0.2679,
            "4/0": 0.3237,
            "250": 0.3904,
            "300": 0.4536,
            "350": 0.5166,
            "400": 0.5796,
            "500": 0.7073,
            "600": 0.8676,
            "750": 1.0496,
            "1000": 1.3478,
        }
    )


class DeratingFactors:
    """Derating factors for conductor ampacity correction.

    ปัจจัยการลดทอน (Derating Factors) สำหรับการปรับปรุงพิกัดกระแสของสายไฟฟ้า
    อ้างอิงตามมาตรฐานสากล:
      - DF001: การจัดกลุ่มสายไฟฟ้า (Grouping) — IEC 60364-5-52
      - DF002: อุณหภูมิแวดล้อม (Ambient Temp) — NEC Table 310.15(B)(2)(a)
      - DF003: สภาพความต้านทานความร้อนของดิน (Soil Resistivity) — IEC 60287
      - DF004: ฉนวนกันความร้อน (Thermal Insulation) — IEC 60364-5-52

    References:
        IEC 60364-5-52 — Selection and erection of electrical wiring systems
        NEC Table 310.15(B)(2)(a) — Ambient temperature correction factors
        IEC 60287 — Electric cables: calculation of current rating
        วสท. 2564 ภาคผนวก — ตารางตัวคูณลดทอน
    """

    # DF001: Conductor Grouping (IEC 60364-5-52 / EIT)
    _CONDUCTOR_GROUPING: Dict[Tuple[int, int], float] = {
        (1, 3): 1.0,     # 1-3 conductors
        (4, 6): 0.8,     # 4-6 conductors
        (7, 9): 0.7,     # 7-9 conductors
        (10, 20): 0.5,   # 10-20 conductors
        (21, 30): 0.4,   # 21-30 conductors
    }

    # DF002: Ambient temperature correction factors (NEC Table 310.15(B)(2)(a))
    _TEMP_TABLE_60C: Dict[int, float] = {
        30: 1.0,
        35: 0.91,
        40: 0.82,
        45: 0.71,
        50: 0.58,
    }
    _TEMP_TABLE_75C: Dict[int, float] = {
        30: 1.0,
        35: 0.94,
        40: 0.88,
        45: 0.82,
        50: 0.75,
    }
    _TEMP_TABLE_90C: Dict[int, float] = {
        30: 1.0,
        35: 0.96,
        40: 0.91,
        45: 0.87,
        50: 0.82,
    }

    # DF003: Soil thermal resistivity (IEC 60287 / IEC 60364-5-52)
    _SOIL_RESISTIVITY: Dict[float, float] = {
        1.0: 1.0,   # Good soil
        1.5: 0.9,
        2.0: 0.8,
        2.5: 0.7,   # Poor soil
    }

    # DF004: Thermal insulation derating (IEC 60364-5-52)
    _THERMAL_INSULATION: Dict[int, float] = {
        0: 1.0,     # No insulation
        50: 0.85,   # 50 mm insulation
        100: 0.75,  # 100 mm insulation
        200: 0.6,   # 200 mm insulation
    }

    @staticmethod
    def get_grouping_factor(num_conductors: int) -> float:
        """Get conductor grouping derating factor (DF001).

        ปัจจัยลดทอนจากการจัดกลุ่มสายไฟฟ้า — IEC 60364-5-52

        Args:
            num_conductors: Number of current-carrying conductors
                            จำนวนตัวนำไฟฟ้าที่นำกระแสรวมกัน

        Returns:
            Derating factor (0.4 to 1.0)
            ค่าปัจจัยลดทอน (0.4 ถึง 1.0)
        """
        for (min_c, max_c), factor in DeratingFactors._CONDUCTOR_GROUPING.items():
            if min_c <= num_conductors <= max_c:
                return factor
        return 0.4  # >30 conductors — most conservative

    @staticmethod
    def get_temperature_factor(
        ambient_temp_c: float,
        conductor_temp_rating: int = 75,
    ) -> float:
        """Get ambient temperature correction factor (DF002).

        ปัจจัยลดทอนจากอุณหภูมิแวดล้อม — NEC Table 310.15(B)(2)(a)

        Args:
            ambient_temp_c: Ambient temperature in Celsius (°C)
                            อุณหภูมิแวดล้อม (องศาเซลเซียส)
            conductor_temp_rating: Conductor temperature rating (60, 75, or 90°C)
                                   พิกัดอุณหภูมิตัวนำไฟฟ้า (°C)

        Returns:
            Temperature correction factor
            ค่าปัจจัยลดทอนจากอุณหภูมิ
        """
        if conductor_temp_rating == 60:
            temp_table = DeratingFactors._TEMP_TABLE_60C
        elif conductor_temp_rating == 90:
            temp_table = DeratingFactors._TEMP_TABLE_90C
        else:
            temp_table = DeratingFactors._TEMP_TABLE_75C  # default

        temps = sorted(temp_table.keys())

        if ambient_temp_c <= temps[0]:
            return 1.0
        if ambient_temp_c > temps[-1]:
            return temp_table[temps[-1]]

        for temp in temps:
            if ambient_temp_c <= temp:
                return temp_table[temp]

        return temp_table[temps[-1]]

    @staticmethod
    def get_soil_factor(soil_resistivity_km_per_w: float) -> float:
        """Get soil thermal resistivity derating factor (DF003).

        ปัจจัยลดทอนจากสภาพความต้านทานความร้อนของดิน — IEC 60287 / IEC 60364-5-52

        Args:
            soil_resistivity_km_per_w: Soil thermal resistivity (K·m/W)
                                       ค่าความต้านทานความร้อนของดิน (K·m/W)

        Returns:
            Soil derating factor
            ค่าปัจจัยลดทอนจากสภาพดิน
        """
        resistivities = sorted(DeratingFactors._SOIL_RESISTIVITY.keys())

        if soil_resistivity_km_per_w <= resistivities[0]:
            return 1.0
        if soil_resistivity_km_per_w >= resistivities[-1]:
            return DeratingFactors._SOIL_RESISTIVITY[resistivities[-1]]

        for resistivity in resistivities:
            if soil_resistivity_km_per_w <= resistivity:
                return DeratingFactors._SOIL_RESISTIVITY[resistivity]

        return DeratingFactors._SOIL_RESISTIVITY[resistivities[-1]]

    @staticmethod
    def get_insulation_factor(insulation_thickness_mm: float) -> float:
        """Get thermal insulation derating factor (DF004).

        ปัจจัยลดทอนจากฉนวนกันความร้อน — IEC 60364-5-52

        Args:
            insulation_thickness_mm: Thermal insulation thickness (mm)
                                     ความหนาของฉนวนกันความร้อน (มม.)

        Returns:
            Insulation derating factor
            ค่าปัจจัยลดทอนจากฉนวนกันความร้อน
        """
        thicknesses = sorted(DeratingFactors._THERMAL_INSULATION.keys())

        if insulation_thickness_mm <= 0:
            return 1.0
        if insulation_thickness_mm >= thicknesses[-1]:
            return DeratingFactors._THERMAL_INSULATION[thicknesses[-1]]

        for thickness in thicknesses:
            if insulation_thickness_mm <= thickness:
                return DeratingFactors._THERMAL_INSULATION[thickness]

        return DeratingFactors._THERMAL_INSULATION[thicknesses[-1]]

    @staticmethod
    def calculate_total_derating(
        ambient_temp_c: float = 30.0,
        num_conductors: int = 3,
        conductor_temp_rating: int = 75,
        soil_resistivity: float = 0.0,
        insulation_thickness_mm: float = 0.0,
    ) -> Tuple[float, dict]:
        """Calculate total derating factor from all applicable factors.

        คำนวณปัจจัยลดทอนรวมจากทุกปัจจัยที่เกี่ยวข้อง

        The total derating is the product of individual factors:
            total = temp_factor × grouping_factor × soil_factor × insulation_factor

        Args:
            ambient_temp_c: Ambient temperature (°C) / อุณหภูมิแวดล้อม
            num_conductors: Number of conductors / จำนวนตัวนำไฟฟ้า
            conductor_temp_rating: Conductor temp rating (°C) / พิกัดอุณหภูมิตัวนำ
            soil_resistivity: Soil thermal resistivity (K·m/W, 0 if not buried)
                              ความต้านทานความร้อนของดิน (0 ถ้าไม่ได้ฝังดิน)
            insulation_thickness_mm: Thermal insulation thickness (mm, 0 if none)
                                     ความหนาฉนวนกันความร้อน (0 ถ้าไม่มี)

        Returns:
            Tuple of (total_factor, factor_breakdown)
            (ค่าปัจจัยรวม, รายละเอียดแต่ละปัจจัย)
        """
        temp_factor = DeratingFactors.get_temperature_factor(
            ambient_temp_c, conductor_temp_rating
        )
        grouping_factor = DeratingFactors.get_grouping_factor(num_conductors)
        soil_factor = (
            DeratingFactors.get_soil_factor(soil_resistivity)
            if soil_resistivity > 0
            else 1.0
        )
        insulation_factor = DeratingFactors.get_insulation_factor(insulation_thickness_mm)

        total = temp_factor * grouping_factor * soil_factor * insulation_factor

        breakdown = {
            "temperature": temp_factor,
            "grouping": grouping_factor,
            "soil": soil_factor,
            "insulation": insulation_factor,
            "total": total,
        }

        return total, breakdown
