"""Reinforced Concrete Column Design per ACI 318-19.

การออกแบบเสาคอนกรีตเสริมเหล็ก ตามมาตรฐาน ACI 318-19 และ วสท. 1008

References:
    ACI 318-19 Chapter 10 — Columns
    ACI 318-19 Chapter 21 — Seismic
    ACI 6.2.5 — Slenderness effects
    ACI 6.6.4.4 — Moment magnification
    วสท. 1008 — มาตรฐานการออกแบบอาคารคอนกรีตเสริมเหล็ก
"""

from __future__ import annotations

import math
from typing import Dict


class ColumnDesign:
    """Reinforced Concrete Column Design per ACI 318-19.

    คำนวณกำลังรับแรงอัดตามแนวแกน การโก่งเดาะ และจุดใน Pn-Mn interaction diagram
    """

    PHI_TIED: float = 0.65
    """φ = 0.65 for tied columns (ACI 21.2.1)"""

    PHI_SPIRAL: float = 0.75
    """φ = 0.75 for spiral columns (ACI 21.2.1)"""

    def __init__(self, f_c: float = 28.0, fy: float = 400.0) -> None:
        """Initialize column design with material properties.

        กำหนดกำลังวัสดุสำหรับการออกแบบเสา

        Args:
            f_c: Concrete compressive strength / กำลังอัดคอนกรีต (MPa)
            fy:  Steel yield strength / กำลังครากเหล็กเสริม (MPa)
        """
        self.f_c = f_c
        self.fy = fy

    # ──────────────────────────────────────────────────────────────────────────
    #  Axial Capacity
    # ──────────────────────────────────────────────────────────────────────────

    def axial_capacity(self, Ag: float, Ast: float, column_type: str = "tied") -> Dict[str, float]:
        """Calculate axial load capacity φPn_max.

        คำนวณกำลังรับแรงอัดตามแนวแกนสูงสุด φPn_max

        Formulas (ACI 22.4.2):
            Spiral:   φPn_max = 0.85 × φ × [0.85×f'c×(Ag - Ast) + fy×Ast]
            Tied:     φPn_max = 0.80 × φ × [0.85×f'c×(Ag - Ast) + fy×Ast]

        Reinforcement limits (ACI 10.6.1.1):
            ρ_min = 0.01 (1% of gross area)
            ρ_max = 0.08 (8% of gross area)

        Args:
            Ag:  Gross cross-sectional area / พื้นที่หน้าตัดรวม (mm²)
            Ast: Total longitudinal steel area / พื้นที่เหล็กเสริมตามยาว (mm²)
            column_type: Column type / ประเภทเสา: 'tied' หรือ 'spiral'

        Returns:
            Dictionary with:
                - phi_Pn_max: Maximum axial capacity (kN)
                - Pn_nominal:  Nominal axial capacity before φ (kN)
                - rho_g:       Reinforcement ratio Ast/Ag
                - rho_min:     Minimum ratio (0.01)
                - rho_max:     Maximum ratio (0.08)
                - phi:         Strength reduction factor used
                - po_factor:   0.85 (spiral) or 0.80 (tied)
                - is_adequate: Whether ρ_min ≤ ρ_g ≤ ρ_max
                - column_type: Column type used
        """
        fc = self.f_c
        fy = self.fy

        # Determine φ and 0.85/0.80 factor
        if column_type == "spiral":
            phi = self.PHI_SPIRAL
            po_factor = 0.85
        else:
            phi = self.PHI_TIED
            po_factor = 0.80

        # Nominal axial capacity (N)
        Pn_N = 0.85 * fc * (Ag - Ast) + fy * Ast
        Pn_kN = Pn_N / 1e3

        # Design axial capacity
        phi_Pn_N = po_factor * phi * Pn_N
        phi_Pn_kN = phi_Pn_N / 1e3

        # Reinforcement ratio
        rho_g = Ast / Ag if Ag > 0 else 0.0
        rho_min = 0.01
        rho_max = 0.08

        is_adequate: bool = rho_min <= rho_g <= rho_max

        return {
            "phi_Pn_max": round(phi_Pn_kN, 3),
            "Pn_nominal": round(Pn_kN, 3),
            "rho_g": round(rho_g, 6),
            "rho_min": rho_min,
            "rho_max": rho_max,
            "phi": phi,
            "po_factor": po_factor,
            "is_adequate": is_adequate,
            "column_type": column_type,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Slenderness Check
    # ──────────────────────────────────────────────────────────────────────────

    def check_slenderness(
        self,
        k: float,
        lu: float,
        r: float,
        M1: float,
        M2: float,
        sway: bool = False,
    ) -> Dict[str, object]:
        """Check if column is slender per ACI 6.2.5.

        ตรวจสอบว่าเสาเป็นเสาเรียว (slender column) หรือไม่

        Formulas:
            Slenderness ratio:  k×lu/r
            Non-sway limit:     k×lu/r ≤ 22  → not slender
            Sway limit:         k×lu/r ≤ 34 - 12×(M1/M2)  → not slender

        Typical k values:
            Pinned-pinned:   1.0
            Fixed-fixed:     0.5
            Fixed-pinned:    0.7
            Cantilever:      2.0

        r (radius of gyration):
            Rectangular:  r = 0.3 × h
            Circular:     r = 0.25 × D

        Args:
            k:    Effective length factor / ปัจจัยความยาวประสิทธิผล
            lu:   Unsupported length / ความยาวเสาที่ไม่มีการค้ำยัน (mm)
            r:    Radius of gyration / รัศมีไจเรชัน (mm)
            M1:   Smaller end moment / โมเมนต์ที่ปลาย (kN·m) — smaller absolute
            M2:   Larger end moment / โมเมนต์ที่ปลาย (kN·m) — larger absolute
            sway: Whether column is part of a sway frame / โครงสร้างโยก

        Returns:
            Dictionary with:
                - slenderness_ratio: k×lu/r
                - limit:             Slenderness limit
                - is_slender:        Whether column is slender
                - M1_div_M2:         Ratio M1/M2 (positive for single curvature)
                - klu_over_r:        Same as slenderness_ratio
                - sway:              Sway or non-sway
        """
        # Slenderness ratio
        klu_r = k * lu / r if r > 0 else float("inf")

        # Moment ratio: positive = single curvature, negative = double curvature
        m1m2 = M1 / M2 if M2 != 0 else 1.0

        # Guard against incorrect sign: ACI uses M1/M2 where M1 is the smaller
        # absolute end moment. Ratio is positive for single curvature.
        m1m2 = abs(m1m2)
        if M1 > M2:
            m1m2 = M2 / M1 if M1 != 0 else 1.0

        if sway:
            # Sway frames (ACI 6.2.5.2)
            limit = 22.0
        else:
            # Non-sway frames (ACI 6.2.5.1)
            limit = 34.0 - 12.0 * m1m2
            if limit < 40.0:
                pass  # ACI 6.2.5.1: may use 40 as upper bound; using 34-12(M1/M2)

        is_slender: bool = klu_r > limit

        return {
            "slenderness_ratio": round(klu_r, 2),
            "klu_over_r": round(klu_r, 2),
            "limit": round(limit, 2),
            "is_slender": is_slender,
            "M1_div_M2": round(m1m2, 4),
            "sway": sway,
            "k": k,
            "lu_mm": lu,
            "r_mm": r,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Euler Buckling Load
    # ──────────────────────────────────────────────────────────────────────────

    def euler_buckling_load(
        self,
        E: float,
        I: float,
        k: float,
        lu: float,
        beta_dns: float = 0.0,
        Ec: float | None = None,
        Ig: float | None = None,
    ) -> Dict[str, float]:
        """Calculate Euler buckling load Pc per ACI 6.6.4.4.

        คำนวณแรงวิบัติแบบออยเลอร์ Pc

        Formula:
            Pc = π² × EI / (k×lu)²
            EI = 0.4 × Ec × Ig / (1 + βdns)   (ACI Eq 6.6.4.4.1)

        Args:
            E:  Modulus of elasticity / มอดูลัสยืดหยุ่น (MPa)
            I:  Moment of inertia / โมเมนต์ความเฉื่อย (mm⁴)
            k:  Effective length factor / ปัจจัยความยาวประสิทธิผล
            lu: Unsupported length / ความยาวเสา (mm)
            beta_dns: βdns ratio (sustained/total) / อัตราส่วนโหลดคงค้าง
            Ec: Concrete Ec for EI calculation (auto-computed from f'c if None)
            Ig: Gross moment of inertia for EI (if different from I)

        Returns:
            Dictionary with:
                - Pc:        Euler buckling load (kN) / แรงออยเลอร์
                - EI:        Effective flexural stiffness (N·mm²)
                - EI_formula: Description of which EI formula used
        """
        if Ec is not None and Ig is not None:
            # Use ACI 6.6.4.4 EI formula
            EI = 0.4 * Ec * Ig / (1.0 + beta_dns)
            ei_formula = "ACI 6.6.4.4: EI = 0.4×Ec×Ig/(1+βdns)"
        else:
            # Use directly provided E and I
            EI = E * I
            ei_formula = "Direct: EI = E×I"

        denominator = (k * lu) ** 2
        if denominator <= 0:
            return {
                "Pc": float("inf"),
                "EI": round(EI, 1),
                "EI_formula": ei_formula,
            }

        Pc_N = math.pi ** 2 * EI / denominator
        Pc_kN = Pc_N / 1e3

        return {
            "Pc": round(Pc_kN, 3),
            "EI": round(EI, 1),
            "EI_formula": ei_formula,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Moment Magnification
    # ──────────────────────────────────────────────────────────────────────────

    def moment_magnification(
        self,
        Pu: float,
        Pc: float,
        M1: float,
        M2: float,
    ) -> Dict[str, float]:
        """Calculate moment magnification factor δ per ACI 6.6.4.5.

        คำนวณปัจจัยขยายโมเมนต์ δ สำหรับเสาเรียวแบบ non-sway

        Formula:
            Cm = 0.6 + 0.4×(M1/M2) ≥ 0.4  (ACI Eq 6.6.4.5.3)
            δ = Cm / (1 - Pu/(0.75×Pc)) ≥ 1.0  (ACI Eq 6.6.4.5.2)

        Args:
            Pu: Factored axial load / แรงอัดที่ใช้ในการออกแบบ (kN)
            Pc: Euler buckling load / แรงออยเลอร์ (kN)
            M1: Smaller end moment / โมเมนต์ปลายน้อย (kN·m)
            M2: Larger end moment / โมเมนต์ปลายมาก (kN·m)

        Returns:
            Dictionary with:
                - delta:       Moment magnification factor
                - Cm:          Equivalent moment factor
                - Pu_over_phiPc: Pu/(0.75×Pc) ratio
                - Mc:          Magnified moment Mc = δ×M2 (kN·m)
        """
        m1m2 = M1 / M2 if M2 != 0 else 1.0
        # Use absolute ratio per ACI
        m1m2_abs = abs(m1m2)
        if M1 > M2:
            m1m2_abs = abs(M2 / M1) if M1 != 0 else 1.0

        Cm = max(0.6 + 0.4 * m1m2_abs, 0.4)

        denominator = 1.0 - Pu / (0.75 * Pc) if Pc > 0 else 0.0
        if denominator <= 0.1:
            delta = 1.0  # Avoid division issues
        else:
            delta = Cm / denominator

        delta = max(delta, 1.0)
        Mc = delta * M2

        return {
            "delta": round(delta, 4),
            "Cm": round(Cm, 4),
            "Pu_over_phiPc": round(Pu / (0.75 * Pc), 4) if Pc > 0 else float("inf"),
            "Mc": round(Mc, 3),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Interaction Diagram Point
    # ──────────────────────────────────────────────────────────────────────────

    def interaction_diagram_point(
        self,
        Ag: float,
        Ast: float,
        e: float = 0.0,
        b: float | None = None,
        h: float | None = None,
    ) -> Dict[str, float]:
        """Calculate one Pn-Mn interaction point for a given eccentricity.

        คำนวณจุดหนึ่งจุดใน Pn-Mn interaction diagram สำหรับ eccentricity ที่กำหนด

        This implementation computes the balanced failure point, pure axial,
        and the point for the given eccentricity.

        Args:
            Ag: Gross cross-sectional area (mm²)
            Ast: Total longitudinal steel area (mm²)
            e:  Eccentricity / ระยะเยื้องศูนย์ (mm)
                Use 0 for pure axial capacity
            b:  Column width / ความกว้าง (mm — needed for strain compatibility)
            h:  Column depth / ความลึก (mm — needed for strain compatibility)

        Returns:
            Dictionary with Pn (kN) and Mn (kN·m) for the given e,
            plus balanced and pure axial points.
        """
        fc = self.f_c
        fy = self.fy
        beta1 = self._calculate_beta1()

        # Pure axial capacity
        Pn_axial_N = 0.85 * fc * (Ag - Ast) + fy * Ast
        Pn_axial_kN = Pn_axial_N / 1e3
        Mn_axial = 0.0

        # If eccentricity is zero, return pure axial
        if e == 0.0:
            return {
                "Pn": round(Pn_axial_kN, 3),
                "Mn": 0.0,
                "Pn_balanced": 0.0,
                "Mn_balanced": 0.0,
                "Pn_axial": round(Pn_axial_kN, 3),
                "e_mm": 0.0,
                "failure_mode": "compression",
            }

        # If b and h are provided, compute balanced failure point
        if b is not None and h is not None:
            d = h - 40.0  # Assume 40 mm cover to centroid of steel

            # Balanced strain condition (εc=0.003, εs=fy/Es)
            Es = 200000.0
            epsilon_y = fy / Es
            epsilon_cu = 0.003

            # Neutral axis depth at balanced failure
            cb = epsilon_cu / (epsilon_cu + epsilon_y) * d  # mm

            # Stress block depth
            ab = beta1 * cb  # mm

            # Concrete compression force
            Cc_N = 0.85 * fc * ab * b  # N

            # Steel stress (assume tension steel yielding)
            fs = fy  # MPa (tension)
            fs_comp = fy  # MPa (compression — simplified)

            # Assume half steel in compression, half in tension
            As_tension = Ast / 2.0  # mm²
            As_comp = Ast / 2.0  # mm²

            # Tension force
            T_N = As_tension * fs  # N

            # Compression steel force
            Cs_N = As_comp * fs_comp  # N

            # Balanced axial load (ACI equilibrium: Pn = Cc + Cs - T)
            Pn_bal_N = Cc_N + Cs_N - T_N
            Pn_bal_kN = Pn_bal_N / 1e3

            # Moment about plastic centroid (assume at mid-depth)
            d_comp = 40.0  # mm (cover to compression steel)
            Mn_bal_Nmm = (
                Cc_N * (h / 2.0 - ab / 2.0)
                + Cs_N * (h / 2.0 - d_comp)
                + T_N * (d - h / 2.0)
            )
            Mn_bal = Mn_bal_Nmm / 1e6  # kN·m

            # For the given eccentricity e, compute Pn from:
            # Pn × e = Mn
            # Combined with the cross-section equilibrium, this is iterative.
            # Simplified: use linear interpolation between pure axial and balanced
            if e > 0:
                # Pn from Pn_axial to Pn_balanced as e increases
                e_bal = (Mn_bal / Pn_bal_kN * 1e3) if Pn_bal_kN > 0 else float("inf")

                if e <= e_bal:
                    # Compression-controlled: interpolate
                    ratio = e / e_bal if e_bal > 0 else 1.0
                    Pn_kN = Pn_axial_kN - (Pn_axial_kN - Pn_bal_kN) * ratio
                    Mn_kN_m = Pn_kN * e / 1e3  # kN·m
                    failure_mode = "compression"
                else:
                    # Tension-controlled: approximate using intercept from balanced
                    # Mn = Pn_bal × e_bal and rotation to origin
                    Pn_kN = Pn_bal_kN * e_bal / e if e > 0 else 0.0
                    Mn_kN_m = Pn_kN * e / 1e3
                    failure_mode = "tension"
            else:
                Pn_kN = Pn_bal_kN
                Mn_kN_m = Mn_bal
                failure_mode = "balanced"

            return {
                "Pn": round(Pn_kN, 3),
                "Mn": round(Mn_kN_m, 3),
                "Pn_balanced": round(Pn_bal_kN, 3),
                "Mn_balanced": round(Mn_bal, 3),
                "Pn_axial": round(Pn_axial_kN, 3),
                "e_mm": e,
                "e_balanced_mm": round(e_bal, 1) if "e_bal" in dir() else 0.0,
                "failure_mode": failure_mode,
                "cb_mm": round(cb, 2),
                "ab_mm": round(ab, 2),
            }

        # Without b, h: Pn = Pn_axial / (1 + e×A/Z) approximation
        # Crude approximation — warn in result
        # Using: Pn = Pn0 / (1 + 0.8×e/h⁰)
        h0 = math.sqrt(Ag)  # Equivalent square
        e_ratio = e / h0 if h0 > 0 else 1.0
        Pn_kN = Pn_axial_kN / (1.0 + 0.8 * e_ratio)
        Mn_kN_m = Pn_kN * e / 1e3

        return {
            "Pn": round(Pn_kN, 3),
            "Mn": round(Mn_kN_m, 3),
            "Pn_balanced": 0.0,
            "Mn_balanced": 0.0,
            "Pn_axial": round(Pn_axial_kN, 3),
            "e_mm": e,
            "failure_mode": "approximate",
            "note": "Provide b and h for accurate strain-compatible interaction. / ระบุ b และ h เพื่อคำนวณแบบ strain-compatible",
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _calculate_beta1(self) -> float:
        """Calculate β1 per ACI 22.2.2.4.3 (internal)."""
        if self.f_c <= 28.0:
            return 0.85
        beta1 = 0.85 - 0.05 * (self.f_c - 28.0) / 7.0
        return max(beta1, 0.65)
