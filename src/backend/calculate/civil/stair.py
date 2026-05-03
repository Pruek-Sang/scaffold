"""Stair Design per ACI 318-19 and Thai Building Code.

การออกแบบบันไดคอนกรีตเสริมเหล็ก ตามมาตรฐาน ACI 318-19 และข้อกำหนดของกรมโยธาธิการ

References:
    ACI 318-19 Chapter 9 — Flexure (one-way slab)
    ACI 318-19 Table 9.3.1.1 — Minimum thickness
    Thai Building Code / กฎกระทรวง — Riser ≤ 180 mm, Tread ≥ 250 mm (residential)
    2R + T = 600-640 mm (comfort formula)
"""

from __future__ import annotations

import math
from typing import Dict


class StairDesign:
    """Stair Design per ACI 318-19 and Thai Building Code.

    ออกแบบบันไดคอนกรีตเสริมเหล็ก — ถือเป็นแผ่นพื้นเอียง (inclined one-way slab)

    Covers dimension compliance, structural design, and handrail requirements.
    """

    PHI_FLEXURE: float = 0.9
    """φ = 0.9 for flexure (ACI 21.2.1)"""

    def __init__(self, f_c: float = 24.0, fy: float = 400.0) -> None:
        """Initialize stair design with material properties.

        กำหนดกำลังวัสดุสำหรับการออกแบบบันได

        Args:
            f_c: Concrete compressive strength / กำลังอัดคอนกรีต (MPa)
                 Typical Thai values: 21, 24, 28, 32 MPa
            fy: Steel yield strength / กำลังครากเหล็กเสริม (MPa)
                SD30=300, SD40=400, SD50=500 MPa
        """
        self.f_c = f_c
        self.fy = fy

    # ──────────────────────────────────────────────────────────────────────────
    #  Dimension Compliance
    # ──────────────────────────────────────────────────────────────────────────

    def check_dimensions(
        self,
        riser_mm: float,
        tread_mm: float,
        floor_height_m: float,
    ) -> Dict[str, object]:
        """Check stair dimensions per Thai Building Code.

        ตรวจสอบขนาดบันไดตามข้อกำหนดของกฎกระทรวง (Thai Building Code)

        Rules:
            - Riser height R ≤ 180 mm
            - Tread depth T ≥ 250 mm (residential)
            - Comfort formula: 2R + T = 600-640 mm
            - Number of risers = ceil(floor_height / riser)
            - Number of treads = n_risers - 1

        Args:
            riser_mm:     Riser height / ความสูงลูกตั้ง (mm)
                           Recommended: 150-175 mm
            tread_mm:     Tread depth / ความลึกลูกนอน (mm)
                           Recommended: 250-300 mm
            floor_height_m: Vertical distance between finished floor levels /
                            ความสูงระหว่างชั้น (m)

        Returns:
            Dictionary with:
                - riser_mm:        Riser height input (mm)
                - tread_mm:        Tread depth input (mm)
                - n_risers:        Number of risers / จำนวนลูกตั้ง
                - n_treads:        Number of treads / จำนวนลูกนอน
                - going_m:         Total horizontal distance / ระยะราบรวม (m)
                - twoR_plus_T:     2R + T value
                - riser_ok:        Whether riser ≤ 180 mm
                - tread_ok:        Whether tread ≥ 250 mm
                - comfort_ok:      Whether 600 ≤ 2R+T ≤ 640
                - pitch_deg:       Stair pitch angle / มุมเอียงบันได (degrees)
                - all_compliant:   Whether all checks pass
                - summary:         Compliance summary / สรุปการตรวจสอบ
        """
        # Number of risers (floor height / riser, round up)
        floor_height_mm = floor_height_m * 1000.0
        n_risers = math.ceil(floor_height_mm / riser_mm)

        # Adjust riser to divide evenly
        actual_riser_mm = floor_height_mm / n_risers

        # Number of treads = one less than risers
        n_treads = n_risers - 1

        # Total horizontal distance (going)
        going_mm = n_treads * tread_mm
        going_m = going_mm / 1000.0

        # Comfort formula
        twoR_plus_T = 2.0 * actual_riser_mm + tread_mm

        # Pitch angle
        pitch_deg = math.degrees(math.atan2(actual_riser_mm, tread_mm)) if tread_mm > 0 else 0.0

        # Compliance checks
        riser_ok: bool = actual_riser_mm <= 180.0
        tread_ok: bool = tread_mm >= 250.0
        comfort_ok: bool = 600.0 <= twoR_plus_T <= 640.0

        all_compliant: bool = riser_ok and tread_ok and comfort_ok

        # Recommendation
        if all_compliant:
            summary = (
                f"All dimensions compliant: R={actual_riser_mm:.1f} mm, "
                f"T={tread_mm:.1f} mm, 2R+T={twoR_plus_T:.1f} mm. / "
                f"ขนาดผ่านเกณฑ์ทั้งหมด"
            )
        else:
            issues = []
            if not riser_ok:
                issues.append(f"riser {actual_riser_mm:.1f} > 180 mm")
            if not tread_ok:
                issues.append(f"tread {tread_mm:.1f} < 250 mm")
            if not comfort_ok:
                issues.append(f"2R+T={twoR_plus_T:.1f} outside 600-640")
            summary = (
                f"Non-compliant: {', '.join(issues)}. / "
                f"ไม่ผ่านเกณฑ์: {', '.join(issues)}"
            )

        return {
            "riser_mm": round(actual_riser_mm, 1),
            "tread_mm": tread_mm,
            "n_risers": n_risers,
            "n_treads": n_treads,
            "going_m": round(going_m, 3),
            "going_mm": round(going_mm, 1),
            "twoR_plus_T": round(twoR_plus_T, 1),
            "riser_ok": riser_ok,
            "tread_ok": tread_ok,
            "comfort_ok": comfort_ok,
            "pitch_deg": round(pitch_deg, 1),
            "all_compliant": all_compliant,
            "summary": summary,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Going (Horizontal Distance)
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_going(self, n_treads: int, tread_mm: float) -> float:
        """Total horizontal distance (going) of the stair flight.

        ระยะราบรวมของบันได (going)

        Formula:
            Going = n_treads × tread_mm

        Args:
            n_treads: Number of treads / จำนวนลูกนอน
            tread_mm: Tread depth / ความลึกลูกนอน (mm)

        Returns:
            Total going in millimeters
        """
        return round(n_treads * tread_mm, 1)

    # ──────────────────────────────────────────────────────────────────────────
    #  Minimum Thickness
    # ──────────────────────────────────────────────────────────────────────────

    def minimum_thickness(
        self,
        L_mm: float,
        support_type: str = "simply_supported",
    ) -> float:
        """Minimum slab thickness for one-way stair (inclined slab).

        ความหนาขั้นต่ำของแผ่นพื้นบันไดเอียง ตาม ACI Table 9.3.1.1

        Applied to the inclined length of the stair. Thickness is measured
        perpendicular to the slope.

        Ratios (ACI Table 9.3.1.1 for one-way slabs):
            - Simply supported:              L/20
            - One end continuous:            L/24
            - Both ends continuous:          L/28
            - Cantilever:                    L/10

        Args:
            L_mm: Inclined span length / ความยาวช่วงเอียง (mm)
                  L_inclined = going / cos(pitch_angle)
            support_type: Support condition / ลักษณะการรองรับ
                - 'simply_supported' / 'simple': L/20
                - 'one_end_continuous':           L/24
                - 'both_ends_continuous':          L/28
                - 'cantilever':                    L/10

        Returns:
            Minimum slab thickness h_min (mm)
        """
        ratios: Dict[str, float] = {
            "simply_supported": 20.0,
            "simple": 20.0,
            "one_end_continuous": 24.0,
            "both_ends_continuous": 28.0,
            "cantilever": 10.0,
        }
        ratio = ratios.get(support_type, 20.0)
        return round(L_mm / ratio, 1)

    # ──────────────────────────────────────────────────────────────────────────
    #  Design Moment
    # ──────────────────────────────────────────────────────────────────────────

    def design_moment(
        self,
        wu_kN_m2: float,
        L_m: float,
        support_type: str = "simply",
    ) -> Dict[str, object]:
        """Calculate design moment for inclined stair slab.

        คำนวณโมเมนต์ดัดออกแบบสำหรับแผ่นพื้นบันไดเอียง

        Treats the stair as a one-way slab (width = 1 m strip).
        Self-weight is projected on the horizontal plane: w_projected = w_slope × L_inclined / L_horizontal

        Coefficients:
            Simply supported:      Mu = wu × L² / 8
            One end continuous:    Mu = wu × L² / 10  (positive)
                                   Mu = wu × L² / 10  (negative at support)
            Both ends continuous:  Mu = wu × L² / 12  (positive)
                                   Mu = wu × L² / 10  (negative at interior support)
            Cantilever:            Mu = wu × L² / 2

        Args:
            wu_kN_m2: Factored load per m² (projected horizontal area) /
                      น้ำหนักบรรทุกออกแบบต่อตร.ม. (kN/m²)
            L_m:      Horizontal span (going) / ระยะช่วงราบ (m)
            support_type: Support condition / ลักษณะการรองรับ
                - 'simply':    Simply supported / แบบปลายอิสระ
                - 'one_end':   One end continuous / ด้านเดียวต่อเนื่อง
                - 'both_ends': Both ends continuous / สองด้านต่อเนื่อง
                - 'cantilever': Cantilever / แบบยื่น

        Returns:
            Dictionary with:
                - Mu_pos:  Positive (midspan) moment (kN·m/m)
                - Mu_neg:  Negative (support) moment (kN·m/m)
                - wu:      Factored load (kN/m²)
                - L_m:     Span (m)
                - coefficient: Moment coefficient used
                - support_type: Support condition
        """
        L2 = L_m * L_m  # L²

        if support_type.startswith("cantilever"):
            Mu_pos = 0.0
            Mu_neg = wu_kN_m2 * L2 / 2.0
            coeff = 2.0
        elif support_type.startswith("both"):
            Mu_pos = wu_kN_m2 * L2 / 12.0
            Mu_neg = wu_kN_m2 * L2 / 10.0
            coeff = 0.0  # Multiple coefficients
        elif support_type.startswith("one"):
            Mu_pos = wu_kN_m2 * L2 / 10.0
            Mu_neg = wu_kN_m2 * L2 / 10.0
            coeff = 10.0
        else:
            # Simply supported
            Mu_pos = wu_kN_m2 * L2 / 8.0
            Mu_neg = 0.0
            coeff = 8.0

        return {
            "Mu_pos_kNm": round(Mu_pos, 3),
            "Mu_neg_kNm": round(Mu_neg, 3),
            "wu_kN_m2": round(wu_kN_m2, 4),
            "L_m": L_m,
            "coeff_description": (
                f"Simply supported (L²/8)" if support_type == "simply"
                else f"One end continuous (L²/10)" if support_type.startswith("one")
                else f"Both ends continuous (L²/12 pos, L²/10 neg)" if support_type.startswith("both")
                else f"Cantilever (L²/2)"
            ),
            "support_type": support_type,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Landing Design
    # ──────────────────────────────────────────────────────────────────────────

    def landing_design(
        self,
        landing_width_mm: float,
        landing_length_mm: float,
    ) -> Dict[str, object]:
        """Check landing minimum dimensions.

        ตรวจสอบขนาดชานพักบันไดขั้นต่ำ

        Requirements:
            - Landing width ≥ stair width (provided by caller via landing_width_mm)
            - Landing length ≥ stair width (same dimension for turn / 180°)
            - Minimum landing length ≈ 900 mm (Thai practice / typical)

        Args:
            landing_width_mm:  Landing width (perpendicular to flight) /
                               ความกว้างชานพัก (มม.)
            landing_length_mm: Landing length (parallel to flight, direction of travel) /
                               ความยาวชานพัก (มม.)

        Returns:
            Dictionary with:
                - landing_width_mm:  Given width
                - landing_length_mm: Given length
                - width_ok:          Whether width ≥ 900 mm (minimum safe width)
                - length_ok:         Whether length ≥ 900 mm (minimum landing depth)
                - all_compliant:     Whether both checks pass
                - summary:           Recommendation / ข้อแนะนำ
        """
        min_dim = 900.0  # mm — per Thai practice

        width_ok: bool = landing_width_mm >= min_dim - 1e-6
        length_ok: bool = landing_length_mm >= min_dim - 1e-6
        all_compliant: bool = width_ok and length_ok

        return {
            "landing_width_mm": landing_width_mm,
            "landing_length_mm": landing_length_mm,
            "min_required_mm": min_dim,
            "width_ok": width_ok,
            "length_ok": length_ok,
            "all_compliant": all_compliant,
            "summary": (
                f"Landing {landing_width_mm:.0f}×{landing_length_mm:.0f} mm — "
                f"{'COMPLIANT' if all_compliant else 'INADEQUATE'}. / "
                f"ชานพัก {'ผ่านเกณฑ์' if all_compliant else 'ไม่ผ่าน'}"
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Handrail Requirements
    # ──────────────────────────────────────────────────────────────────────────

    def handrail_requirements(
        self,
        stair_width_mm: float,
        n_flights: int = 1,
    ) -> Dict[str, object]:
        """Determine handrail requirements per Thai Building Code.

        ข้อกำหนดราวบันไดตามกฎกระทรวง (Thai Building Code)

        Rules:
            - Stair width ≤ 1100 mm: Handrail on one side (typically right side ascending)
            - Stair width > 1100 mm: Handrails on both sides
            - Handrail height: 900 mm (measured vertically from nosing)
            - If n_flights > 1, intermediate handrail at mid-width for wide stairs

        Args:
            stair_width_mm: Clear width of stair flight / ความกว้างบันได (มม.)
            n_flights:      Number of flights in the stair / จำนวนช่วงบันได
                            Default 1 (single flight)

        Returns:
            Dictionary with:
                - handrail_sides:    Number of sides requiring handrails (1 or 2)
                - handrail_height_mm: Required handrail height (900 mm)
                - intermediate_required: Whether intermediate handrail is needed
                - stair_width_mm:    Given stair width
                - n_flights:         Number of flights
                - summary:           Recommendation / ข้อแนะนำ
        """
        handrail_height_mm = 900.0

        if stair_width_mm > 1100.0:
            handrail_sides = 2
            intermediate_required: bool = stair_width_mm > 2200.0
        else:
            handrail_sides = 1
            intermediate_required = False

        return {
            "handrail_sides": handrail_sides,
            "handrail_height_mm": handrail_height_mm,
            "intermediate_required": intermediate_required,
            "stair_width_mm": stair_width_mm,
            "n_flights": n_flights,
            "summary": (
                f"Handrail on {handrail_sides} side(s) at {handrail_height_mm:.0f} mm height. "
                + (
                    f"Intermediate handrail required for width {stair_width_mm:.0f} mm > 2200 mm. / "
                    f"ต้องมีราวบันไดตรงกลาง"
                    if intermediate_required
                    else ""
                )
                + (
                    f"/ ราวบันได {handrail_sides} ด้าน สูง {handrail_height_mm:.0f} มม."
                )
            ),
        }
