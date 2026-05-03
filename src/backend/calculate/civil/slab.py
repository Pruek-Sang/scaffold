"""Reinforced Concrete Slab Design per ACI 318.

การออกแบบแผ่นพื้นคอนกรีตเสริมเหล็ก ตามมาตรฐาน ACI 318 และ วสท. 1008

References:
    ACI 318-19 Chapter 7 — One-way slabs
    ACI 318-19 Chapter 8 — Two-way slabs (Direct Design Method)
    ACI Table 7.3.1.1 — Minimum thickness for one-way slabs
    ACI 8.3.1.1 — Minimum thickness for two-way slabs
    ACI 8.10 — Direct Design Method
    วสท. 1008 — มาตรฐานการออกแบบอาคารคอนกรีตเสริมเหล็ก
"""

from __future__ import annotations

import math
from typing import Dict


class SlabDesign:
    """Reinforced Concrete Slab Design per ACI 318.

    คำนวณความหนา โมเมนต์ และการออกแบบแผ่นพื้นทางเดียวและสองทาง
    """

    # ──────────────────────────────────────────────────────────────────────────
    #  Minimum Thickness
    # ──────────────────────────────────────────────────────────────────────────

    def minimum_thickness(self, Ln: float, slab_type: str = "one_way_simply") -> float:
        """Minimum slab thickness per ACI Table 7.3.1.1 (one-way) or 8.3.1.1 (two-way).

        ความหนาแผ่นพื้นน้อยที่สุด

        One-way slab (ACI Table 7.3.1.1):
            - simply_supported:  L/20  (one_way_simply)
            - one_end_continuous: L/24 (one_way_one_cont)
            - both_ends_continuous: L/28 (one_way_both_cont)
            - cantilever:        L/10 (one_way_cantilever)

        Two-way slab (ACI 8.3.1.1) — without drop panels, fy=400 MPa:
            h_min = Ln × (0.8 + fy/1400) / (36 + 9×β)
            ≥ 100 mm for slabs without drop panels
            ≥ 125 mm for slabs with drop panels

        Args:
            Ln:  Clear span / ความยาวช่วงเสรี (mm)
            slab_type: Slab type / ประเภทพื้น:
                - 'one_way_simply'
                - 'one_way_one_cont'
                - 'one_way_both_cont'
                - 'one_way_cantilever'
                - 'two_way' (requires fy to be set, assumes no drop panel)

        Returns:
            Minimum slab thickness h_min (mm)
        """
        one_way_ratios: Dict[str, float] = {
            "one_way_simply": 20.0,
            "one_way_one_cont": 24.0,
            "one_way_both_cont": 28.0,
            "one_way_cantilever": 10.0,
        }

        if slab_type in one_way_ratios:
            ratio = one_way_ratios[slab_type]
            return round(Ln / ratio, 1)

        if slab_type == "two_way":
            # ACI 8.3.1.1: simplified (assumes β=1.0, fy=400)
            fy = 400.0  # Default
            beta = 1.0  # Aspect ratio (long/clear span)
            numerator = Ln * (0.8 + fy / 1400.0)
            denominator = 36.0 + 9.0 * beta
            h_min = numerator / denominator
            h_min = max(h_min, 100.0)  # Minimum 100 mm without drop panels
            return round(h_min, 1)

        # Default fallback
        return round(Ln / 20.0, 1)

    # ──────────────────────────────────────────────────────────────────────────
    #  One-Way Slab Moments
    # ──────────────────────────────────────────────────────────────────────────

    def one_way_moment(self, wu: float, L: float, span_type: str = "end") -> float:
        """Compute design moment for one-way slab (simplified coefficients).

        คำนวณโมเมนต์ออกแบบสำหรับพื้นทางเดียว

        Moment coefficients (simplified ACI, uniform load):
            - end_positive:     +wu×L²/14   (end span)
            - end_negative_ext: -wu×L²/24   (exterior support)
            - end_negative_int: -wu×L²/10   (first interior support)
            - interior_positive: +wu×L²/16  (interior span)
            - interior_negative: -wu×L²/12  (interior supports)
            - cantilever:       -wu×L²/2

        Args:
            wu: Factored uniform load / น้ำหนักบรรทุกแผ่ที่ใช้ในการออกแบบ (kN/m²)
            L:  Span length / ความยาวช่วง (m)
            span_type: Coefficient type / ประเภทสัมประสิทธิ์:
                'end_positive', 'end_negative_ext', 'end_negative_int',
                'interior_positive', 'interior_negative', 'cantilever'

        Returns:
            Design moment Mu (kN·m/m width)
        """
        coefficients: Dict[str, float] = {
            "end_positive": 14.0,
            "end_negative_ext": -24.0,
            "end_negative_int": -10.0,
            "interior_positive": 16.0,
            "interior_negative": -12.0,
            "cantilever": -2.0,
        }

        coeff = coefficients.get(span_type, 14.0)

        # Mu = wu × L² / coeff  (absolute value, sign from coeff)
        if coeff < 0:
            Mu = -wu * L * L / abs(coeff)
        else:
            Mu = wu * L * L / coeff

        return round(Mu, 3)

    # ──────────────────────────────────────────────────────────────────────────
    #  Two-Way Slab (Direct Design Method)
    # ──────────────────────────────────────────────────────────────────────────

    def two_way_static_moment(self, wu: float, L2: float, Ln: float) -> float:
        """Total static moment Mo for two-way slab per ACI 8.10.

        โมเมนต์สถิตรวม Mo สำหรับพื้นสองทาง ตาม ACI 8.10

        Formula:
            Mo = wu × L2 × Ln² / 8

        Where:
            wu = factored load per unit area (kN/m²)
            L2 = panel width (m) — transverse span
            Ln = clear span (m) — face-to-face of supports

        Args:
            wu: Factored uniform load / น้ำหนักบรรทุกแผ่ (kN/m²)
            L2: Panel width (transverse direction) / ความกว้างแผ่นพื้น (m)
            Ln: Clear span (longer direction) / ช่วงเสรี (m)

        Returns:
            Total static moment Mo (kN·m)
        """
        Mo = wu * L2 * Ln * Ln / 8.0
        return round(Mo, 3)

    def two_way_moment_distribution(
        self,
        Mo: float,
        L1: float,
        L2: float,
        panel_type: str = "interior",
    ) -> Dict[str, float]:
        """Distribute total static moment Mo to column and middle strips per ACI 8.10.

        แจกแจงโมเมนต์สถิตรวม Mo ไปยังแถบเสาและแถบกลาง

        Distribution per ACI 8.10.5 & 8.10.6:

        Negative moments — Interior panel:
            Column strip: 75% of Mo
            Middle strip: 25% of Mo

        Negative moments — Exterior panel:
            Varies by beam stiffness; simplified defaults:
            Column strip: 75% of Mo
            Middle strip: 25% of Mo

        Positive moments:
            Column strip: 60% of Mo
            Middle strip: 40% of Mo

        Args:
            Mo: Total static moment / โมเมนต์สถิตรวม (kN·m)
            L1: Long span length / ความยาวช่วงยาว (m)
            L2: Transverse span length / ความยาวช่วงสั้น (m)
            panel_type: Panel location / ตำแหน่งแผ่นพื้น: 'interior' or 'exterior'

        Returns:
            Dictionary with:
                - Mo:              Total static moment (kN·m)
                - neg_col_strip:   Negative moment — column strip (kN·m)
                - neg_mid_strip:   Negative moment — middle strip (kN·m)
                - pos_col_strip:   Positive moment — column strip (kN·m)
                - pos_mid_strip:   Positive moment — middle strip (kN·m)
                - alpha_m:         Aspect ratio L2/L1 (for reference)
        """
        alpha_m = L2 / L1 if L1 > 0 else 1.0

        # Negative moment distribution (ACI 8.10.5)
        neg_col_strip = Mo * 0.75
        neg_mid_strip = Mo * 0.25

        # Positive moment distribution (ACI 8.10.6)
        pos_col_strip = Mo * 0.60
        pos_mid_strip = Mo * 0.40

        return {
            "Mo": round(Mo, 3),
            "neg_col_strip": round(neg_col_strip, 3),
            "neg_mid_strip": round(neg_mid_strip, 3),
            "pos_col_strip": round(pos_col_strip, 3),
            "pos_mid_strip": round(pos_mid_strip, 3),
            "alpha_m": round(alpha_m, 4),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Punching Shear
    # ──────────────────────────────────────────────────────────────────────────

    def punching_shear(
        self,
        Vu: float,
        b0: float,
        d: float,
        fc: float | None = None,
    ) -> Dict[str, float]:
        """Check punching shear capacity at slab-column connection per ACI 22.6.

        ตรวจสอบกำลังรับแรงเฉือนทะลุของแผ่นพื้นที่จุดต่อเสา-พื้น

        Formula:
            Vc = min(Vc1, Vc2, Vc3) × λ × √f'c × b0 × d
            Vc1 = 0.17 × (1 + 2/βc)                     [ACI Eq 22.6.5.2a]
            Vc2 = 0.083 × (αs×d/b0 + 2)                 [ACI Eq 22.6.5.2b]
            Vc3 = 0.33                                  [ACI Eq 22.6.5.2c]

        where:
            βc = ratio of long to short side of column
            αs = 40 (interior), 30 (edge), 20 (corner)
            b0 = perimeter of critical section (mm)
            d  = average effective depth (mm)
            λ  = 1.0 for normal weight concrete

        Args:
            Vu: Factored shear force / แรงเฉือนที่ใช้ในการออกแบบ (kN)
            b0: Critical perimeter / เส้นรอบรูปวิกฤต (mm)
            d:  Average effective depth / ความลึกประสิทธิผลเฉลี่ย (mm)
            fc: Concrete compressive strength (default: use self.f_c from init)

        Returns:
            Dictionary with:
                - phi_Vc:    Punching shear capacity (kN) / กำลังเฉือนทะลุ
                - Vc1, Vc2, Vc3: Individual Vc terms (kN)
                - beta_c:    Column aspect ratio
                - status:    'ok' or 'fail'
                - vu_percent: Utilization ratio
        """
        fc_val = fc if fc is not None else 24.0
        phi = 0.75  # ACI 21.2.1 for shear
        lam = 1.0

        # Assume βc=1.0 and αs=40 (interior column) unless specified
        beta_c = 1.0
        alpha_s = 40.0

        sqrt_fc = math.sqrt(fc_val)

        # ACI Eq 22.6.5.2a
        vc1 = 0.17 * (1.0 + 2.0 / beta_c) * lam * sqrt_fc

        # ACI Eq 22.6.5.2b
        vc2 = 0.083 * (alpha_s * d / b0 + 2.0) * lam * sqrt_fc

        # ACI Eq 22.6.5.2c
        vc3 = 0.33 * lam * sqrt_fc

        vc = min(vc1, vc2, vc3)

        # Shear capacity (N → kN)
        Vc_N = vc * b0 * d
        Vc_kN = Vc_N / 1e3
        phi_Vc_kN = phi * Vc_kN

        # Utilization
        if phi_Vc_kN > 0:
            vu_percent = Vu / phi_Vc_kN * 100.0
        else:
            vu_percent = float("inf")

        status = "ok" if phi_Vc_kN >= Vu else "fail"

        return {
            "phi_Vc": round(phi_Vc_kN, 3),
            "Vc1": round(vc1 * b0 * d / 1e3, 3),
            "Vc2": round(vc2 * b0 * d / 1e3, 3),
            "Vc3": round(vc3 * b0 * d / 1e3, 3),
            "Vc": round(vc, 4),
            "beta_c": beta_c,
            "alpha_s": alpha_s,
            "status": status,
            "vu_percent": round(vu_percent, 1),
            "phi": phi,
        }
