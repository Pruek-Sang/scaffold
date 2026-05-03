"""Reinforced Concrete Beam Design per ACI 318-19.

การออกแบบคานคอนกรีตเสริมเหล็ก ตามมาตรฐาน ACI 318-19 และ วสท. 1008

References:
    ACI 318-19 Chapter 9 — Flexure
    ACI 318-19 Chapter 22 — Shear
    ACI 318-19 Chapter 24 — Deflection
    วสท. 1008 — มาตรฐานการออกแบบอาคารคอนกรีตเสริมเหล็ก
"""

from __future__ import annotations

import math
from typing import Dict


class BeamDesign:
    """Reinforced Concrete Beam Design per ACI 318-19.

    คำนวณกำลังรับแรงดัด แรงเฉือน และการแอ่นตัวของคานคอนกรีตเสริมเหล็ก
    """

    PHI_FLEXURE: float = 0.9
    """φ = 0.9 for tension-controlled flexure (ACI 21.2.1)"""

    PHI_SHEAR: float = 0.75
    """φ = 0.75 for shear (ACI 21.2.1)"""

    LAMBDA: float = 1.0
    """λ = 1.0 for normal weight concrete (ACI 19.2.1.1)"""

    def __init__(self, f_c: float = 24.0, fy: float = 400.0) -> None:
        """Initialize beam design with material properties.

        กำหนดกำลังวัสดุสำหรับการออกแบบคาน

        Args:
            f_c: Concrete compressive strength / กำลังอัดคอนกรีต (MPa)
                 Typical Thai values: 18, 21, 24, 28, 32, 35 MPa
            fy: Steel yield strength / กำลังครากเหล็กเสริม (MPa)
                 SD30=300, SD40=400, SD50=500 MPa
        """
        self.f_c = f_c
        self.fy = fy

    # ──────────────────────────────────────────────────────────────────────────
    #  Flexural Design
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_beta1(self) -> float:
        """Calculate β1 per ACI 22.2.2.4.3.

        คำนวณค่า β1 สำหรับการออกแบบกำลังรับแรงดัด

        Returns:
            β1 = 0.85 for f'c ≤ 28 MPa
            β1 = 0.85 - 0.05×(f'c - 28)/7 ≥ 0.65 for f'c > 28 MPa
        """
        if self.f_c <= 28.0:
            return 0.85
        beta1 = 0.85 - 0.05 * (self.f_c - 28.0) / 7.0
        return max(beta1, 0.65)

    def _rho_min(self) -> float:
        """Calculate minimum reinforcement ratio per ACI 9.6.1.2.

        ρ_min = max(0.25×√f'c/fy, 1.4/fy)

        Returns:
            Minimum reinforcement ratio
        """
        return max(0.25 * math.sqrt(self.f_c) / self.fy, 1.4 / self.fy)

    def _rho_max(self) -> float:
        """Calculate maximum reinforcement ratio (tension-controlled) per ACI 9.3.3.1.

        ρ_max = 0.85×β1×f'c/fy × (0.003/(0.003 + 0.005))

        Returns:
            Maximum reinforcement ratio for tension-controlled section
        """
        beta1 = self.calculate_beta1()
        return 0.85 * beta1 * self.f_c / self.fy * (0.003 / (0.003 + 0.005))

    def calculate_steel_area(
        self,
        Mu: float,
        b: float,
        d: float,
    ) -> Dict[str, float]:
        """Calculate required steel area As for a given design moment.

        คำนวณพื้นที่เหล็กเสริมที่ต้องการ สำหรับค่าโมเมนต์ Mu ที่กำหนด

        Formula:
            Mn = As × fy × (d - a/2)
            a = As × fy / (0.85 × f'c × b)
            φMn ≥ Mu  where φ = 0.9

        The equation is solved iteratively:  Mu = φ × As × fy × (d - a/2)
        Substitute a:  Mu = φ × As × fy × (d - As×fy/(1.7×f'c×b))

        This is quadratic in As:
            Mu = φ × fy × [As×d - As²×fy/(1.7×f'c×b)]
            0 = φ×fy×As×d - φ×fy²×As²/(1.7×f'c×b) - Mu
            0 = -φ×fy²/(1.7×f'c×b) × As² + φ×fy×d × As - Mu

        Args:
            Mu: Design moment / โมเมนต์ดัด (kN·m)
            b:  Beam width / ความกว้างคาน (mm)
            d:  Effective depth / ระยะประสิทธิผล (mm)

        Returns:
            Dictionary with:
                - As_req:    Required steel area (mm²) / พื้นที่เหล็กที่ต้องการ
                - As_min:    Minimum steel area (mm²) / พื้นที่เหล็กขั้นต่ำ
                - As_max:    Maximum steel area (mm²) / พื้นที่เหล็กสูงสุด
                - rho:       Reinforcement ratio / อัตราส่วนเหล็กเสริม
                - a:         Depth of equivalent stress block (mm) / ความลึกบล็อกเค้น
                - phi_Mn:    Design moment capacity (kN·m) / กำลังรับโมเมนต์ออกแบบ
                - is_adequate: Whether As_req meets code limits / ผ่านเกณฑ์หรือไม่
        """
        # Convert Mu from kN·m to N·mm for internal calculation
        Mu_Nmm = Mu * 1e6

        phi = self.PHI_FLEXURE
        fy = self.fy
        fc = self.f_c

        # Compute ρ_min and ρ_max
        rho_min = self._rho_min()
        rho_max = self._rho_max()

        # Solve quadratic: A×As² + B×As + C = 0
        # A = -φ×fy²/(1.7×fc×b)
        # B = φ×fy×d
        # C = -Mu_Nmm
        A_coeff = -phi * fy * fy / (1.7 * fc * b)
        B_coeff = phi * fy * d
        C_coeff = -Mu_Nmm

        discriminant = B_coeff * B_coeff - 4.0 * A_coeff * C_coeff

        # If discriminant is negative, section is over-reinforced; use max rho
        if discriminant < 0:
            rho = rho_max
            As_req = rho * b * d
        else:
            As_req = (-B_coeff + math.sqrt(discriminant)) / (2.0 * A_coeff)
            if As_req < 0:
                As_req = rho_min * b * d
            rho = As_req / (b * d)

        # Apply minimum and maximum limits
        As_min = rho_min * b * d
        As_max = rho_max * b * d

        if As_req < As_min:
            As_req = As_min
            rho = As_req / (b * d)

        if As_req > As_max:
            As_req = As_max
            rho = As_req / (b * d)

        # Compute depth of equivalent stress block a
        a = As_req * fy / (0.85 * fc * b)

        # Compute design moment capacity
        phi_Mn_Nmm = phi * As_req * fy * (d - a / 2.0)
        phi_Mn = phi_Mn_Nmm / 1e6  # Convert back to kN·m

        # Shear capacity bottom-line check
        is_adequate: bool = (
            As_req >= As_min - 1e-6 and As_req <= As_max + 1e-6 and phi_Mn >= Mu - 1e-6
        )

        return {
            "As_req": round(As_req, 2),
            "As_min": round(As_min, 2),
            "As_max": round(As_max, 2),
            "rho": round(rho, 6),
            "rho_min": round(rho_min, 6),
            "rho_max": round(rho_max, 6),
            "a": round(a, 2),
            "phi_Mn": round(phi_Mn, 3),
            "is_adequate": is_adequate,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Shear Design
    # ──────────────────────────────────────────────────────────────────────────

    def check_shear(
        self,
        Vu: float,
        bw: float,
        d: float,
        Av: float = 0.0,
        s: float = 200.0,
        fyt: float | None = None,
    ) -> Dict[str, object]:
        """Check shear capacity and design stirrups per ACI 22.5.

        ตรวจสอบกำลังรับแรงเฉือนและออกแบบเหล็กปลอกตาม ACI 22.5

        Formula:
            Vc = 0.17 × λ × √f'c × bw × d  (N)
            Vs_req = Vu/φ - Vc   (when Vu > φVc/2)
            s = Av × fyt × d / Vs_req

        References:
            ACI 22.5.5.1 — Vc for non-prestressed members
            ACI 22.5.8.5 — Stirrup spacing limits
            ACI 9.6.3.4 — Minimum shear reinforcement

        Args:
            Vu: Factored shear force / แรงเฉือนที่ใช้ในการออกแบบ (kN)
            bw: Beam web width / ความกว้างหน้าตัด (mm)
            d:  Effective depth / ระยะประสิทธิผล (mm)
            Av: Area of shear reinforcement (2 legs) / พื้นที่เหล็กปลอก 2 ขา (mm²)
                Default 0 means auto-design stirrups
            s:  Stirrup spacing / ระยะห่างเหล็กปลอก (mm) — used when Av > 0
            fyt: Stirrup yield strength / กำลังครากเหล็กปลอก (MPa)
                 Defaults to same as main reinforcement fy

        Returns:
            Dictionary with:
                - phi_Vc:       Concrete shear capacity (kN) / กำลังเฉือนของคอนกรีต
                - phi_Vs:       Steel shear capacity (kN) / กำลังเฉือนของเหล็กปลอก
                - phi_Vn:       Total nominal shear capacity (kN) / กำลังเฉือนรวม
                - Vc:           Nominal concrete shear (kN)
                - Vs:           Nominal stirrup shear (kN)
                - status:       'ok', 'stirrups_required', or 'section_fail'
                - stirrup_req:  Recommended stirrup design summary (dict)
                - s_required:   Required stirrup spacing (mm) / ระยะห่างที่ต้องการ
                - s_max:        Maximum allowed spacing (mm) / ระยะห่างสูงสุด
        """
        # Convert Vu from kN to N
        Vu_N = Vu * 1e3
        phi = self.PHI_SHEAR
        lam = self.LAMBDA
        fy = self.f_c
        fyt_val = fyt if fyt is not None else self.fy

        # Nominal concrete shear capacity (N)
        Vc_N = 0.17 * lam * math.sqrt(fy) * bw * d
        Vc_kN = Vc_N / 1e3
        phi_Vc_kN = phi * Vc_kN

        # Maximum shear per ACI 22.5.1.2: Vs ≤ 0.66×√f'c×bw×d
        Vs_max_N = 0.66 * math.sqrt(fy) * bw * d
        Vs_max_kN = Vs_max_N / 1e3

        # Check if stirrups are required per ACI 9.6.3.1
        # Stirrups required if Vu > φVc/2
        stirrups_required: bool = Vu_N > (phi * Vc_N / 2.0)

        # Minimum shear reinforcement area per ACI 9.6.3.4
        # Av_min = max(0.062×√f'c×bw×s/fyt, 0.35×bw×s/fyt)
        s_max_stirrups: float = 600.0  # ACI 22.5.8.5.3: max spacing d/2 ≤ 600 mm
        if d / 2.0 < s_max_stirrups:
            s_max_stirrups = d / 2.0

        Av_min_per_mm = max(
            0.062 * math.sqrt(fy) * bw / fyt_val,
            0.35 * bw / fyt_val,
        )

        if stirrups_required:
            Vs_req_N = Vu_N / phi - Vc_N  # Required stirrup shear (N)

            if Vs_req_N > Vs_max_N:
                # Section too small — increase beam size
                return {
                    "phi_Vc": round(phi_Vc_kN, 3),
                    "phi_Vs": 0.0,
                    "phi_Vn": round(phi_Vc_kN, 3),
                    "Vc": round(Vc_kN, 3),
                    "Vs": 0.0,
                    "status": "section_fail",
                    "stirrup_req": {
                        "required": True,
                        "Av_mm2": 0.0,
                        "s_mm": 0.0,
                        "detail": (
                            "Shear demand exceeds Vs_max (0.66√f'c×bw×d). "
                            "Increase beam section. / "
                            "แรงเฉือนที่ต้องการเกิน Vs_max ต้องเพิ่มหน้าตัดคาน"
                        ),
                    },
                    "s_required": 0.0,
                    "s_max": round(s_max_stirrups, 1),
                    "Vs_max": round(Vs_max_kN, 3),
                }

            if Av > 0:
                # User-provided stirrups: compute capacity from Av, s
                Vs_provided_N = Av * fyt_val * d / s
                phi_Vs_kN = phi * Vs_provided_N / 1e3

                # Check minimum Av
                Av_min_req = Av_min_per_mm * s
                stirrup_ok: bool = Av >= Av_min_req and Vs_provided_N >= Vs_req_N
                s_required = s
                detail = (
                    f"Stirrup φ{s}mm @ {s}mm OK"
                    if stirrup_ok
                    else f"Stirrup insufficient — need Av≥{Av_min_req:.1f} mm² or smaller spacing"
                )
            else:
                # Auto-design stirrups
                Vs_design_N = max(Vs_req_N, 0.0)

                # Try 2-leg RB6 (Av=56.5 mm²), RB9 (Av=127.2 mm²), RB12 (Av=226.2 mm²)
                stirrup_options = [
                    ("RB6@2legs", 56.5),
                    ("RB9@2legs", 127.2),
                    ("RB12@2legs", 226.2),
                ]

                best_Av: float = 0.0
                best_s: float = 0.0
                best_label: str = ""

                for label, av in stirrup_options:
                    s_calc = av * fyt_val * d / Vs_design_N
                    s_calc = min(s_calc, s_max_stirrups)

                    # Check minimum Av at this spacing
                    av_min_at_s = Av_min_per_mm * s_calc
                    if av < av_min_at_s:
                        # Spacing governed by minimum Av
                        s_calc = av / Av_min_per_mm
                        s_calc = min(s_calc, s_max_stirrups)

                    if s_calc >= 50.0 and s_calc <= s_max_stirrups:
                        # Use 10 mm rounding
                        s_rounded = round(s_calc / 10.0) * 10.0
                        if s_rounded > s_max_stirrups:
                            s_rounded = s_max_stirrups
                        if s_rounded >= 50.0 and (best_s == 0 or s_rounded > best_s):
                            # Larger spacing = more economical
                            best_Av = av
                            best_s = s_rounded
                            best_label = label

                if best_Av > 0 and best_s > 0:
                    stirrup_ok = True
                    Av = best_Av
                    s_required = best_s
                    detail = f"Use {best_label} @ {best_s:.0f} mm"
                else:
                    stirrup_ok = False
                    s_required = s_max_stirrups
                    detail = (
                        "Cannot satisfy shear with standard stirrups — "
                        "increase section or use larger stirrup size. / "
                        "ไม่สามารถออกแบบเหล็กปลอกตามมาตรฐาน ต้องเพิ่มหน้าตัด"
                    )

            Vs_N = Av * fyt_val * d / s_required
            phi_Vs_kN = phi * Vs_N / 1e3
        else:
            # No stirrups required by shear — use minimum
            stirrup_ok = True
            s_required = s_max_stirrups
            Av = 0.0
            Vs_N = 0.0
            phi_Vs_kN = 0.0
            detail = (
                f"No shear stirrups required (Vu ≤ φVc/2). "
                f"Provide minimum Av={Av_min_per_mm * s_max_stirrups:.1f} mm² "
                f"at s_max={s_max_stirrups:.0f} mm. / "
                f"ไม่ต้องใช้เหล็กปลอกจากแรงเฉือน ให้เหล็กปลอกขั้นต่ำ"
            )

        # Total nominal capacity
        Vn_kN = Vc_kN + Vs_N / 1e3
        phi_Vn_kN = phi * Vn_kN

        # Status logic
        if phi_Vn_kN < Vu:
            status = "section_fail"
        elif stirrups_required:
            status = "stirrups_required"
        else:
            status = "ok"

        return {
            "phi_Vc": round(phi_Vc_kN, 3),
            "phi_Vs": round(phi_Vs_kN, 3),
            "phi_Vn": round(phi_Vn_kN, 3),
            "Vc": round(Vc_kN, 3),
            "Vs": round(Vs_N / 1e3, 3),
            "status": status,
            "stirrup_req": {
                "required": stirrups_required,
                "Av_mm2": round(Av, 2),
                "s_mm": round(s_required, 1),
                "detail": detail,
            },
            "s_required": round(s_required, 1),
            "s_max": round(s_max_stirrups, 1),
            "Vs_max_kN": round(Vs_max_kN, 3),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Deflection
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_deflection(
        self,
        w: float,
        L: float,
        b: float,
        h: float,
        As: float,
        d: float,
        As_comp: float = 0.0,
        d_comp: float = 0.0,
        t_days: float = 1825.0,
    ) -> Dict[str, float]:
        """Calculate immediate and long-term beam deflection.

        คำนวณการแอ่นตัวระยะสั้นและระยะยาวของคาน

        Formulas (ACI 24.2):
            Ig = b×h³/12  (gross moment of inertia, mm⁴)
            fr = 0.62×λ×√f'c  (modulus of rupture, MPa)
            Mcr = fr×Ig/yt  (cracking moment, N·mm)  yt = h/2
            Icr = b×(kd)³/3 + n×As×(d-kd)²  (cracked moment of inertia)
            n = Es/Ec  (modular ratio)
            kd = [-n×ρ + √((n×ρ)² + 2×n×ρ)] × d
            Ie = (Mcr/Ma)³×Ig + [1-(Mcr/Ma)³]×Icr ≤ Ig
            Δ_immediate = 5×w×L⁴/(384×Ec×Ie)  (simply supported, uniform load)
            λ_Δ = ξ/(1+50×ρ')  where ξ=2.0 (5+ years), ρ'=As_comp/(b×d)
            Δ_long = Δ_immediate × (1 + λ_Δ)

        Args:
            w:    Uniformly distributed load / น้ำหนักบรรทุกแผ่ (kN/m)
            L:    Beam span / ความยาวช่วงคาน (mm)
            b:    Beam width / ความกว้างคาน (mm)
            h:    Beam total depth / ความลึกรวมคาน (mm)
            As:   Tension steel area / พื้นที่เหล็กเสริมรับแรงดึง (mm²)
            d:    Effective depth to tension steel / ระยะประสิทธิผลถึงเหล็กดึง (mm)
            As_comp: Compression steel area / พื้นที่เหล็กเสริมรับแรงอัด (mm²)
            d_comp: Effective depth to compression steel / ระยะถึงเหล็กอัด (mm)
            t_days: Time in days for long-term factor / เวลาสำหรับปัจจัยระยะยาว
                    Default 1825 (5 years — ξ=2.0)

        Returns:
            Dictionary with computed deflection values in mm:
                - Ig:            Gross moment of inertia (mm⁴)
                - Icr:           Cracked moment of inertia (mm⁴)
                - Ie:            Effective moment of inertia (mm⁴)
                - fr:            Modulus of rupture (MPa)
                - Mcr:           Cracking moment (kN·m)
                - Ec:            Concrete elastic modulus (MPa)
                - delta_immediate: Immediate deflection (mm)
                - delta_long_term:  Long-term deflection (mm)
                - lambda_delta:  Time-dependent factor λ_Δ
                - is_cracked:    Whether Mcr < applied moment
        """
        # Convert w from kN/m to N/mm
        w_Nmm = w / 1e3  # kN/m → N/mm

        # Concrete elastic modulus (ACI 19.2.2.1)
        Ec = 4700.0 * math.sqrt(self.f_c)  # MPa

        # Steel elastic modulus
        Es = 200000.0  # MPa

        # Modular ratio
        n = Es / Ec

        # Gross moment of inertia
        Ig = b * h ** 3 / 12.0  # mm⁴

        # Distance from neutral axis to extreme tension fiber
        yt = h / 2.0  # mm

        # Modulus of rupture (ACI 19.2.3.1)
        fr = 0.62 * self.LAMBDA * math.sqrt(self.f_c)  # MPa

        # Cracking moment
        Mcr_Nmm = fr * Ig / yt  # N·mm
        Mcr = Mcr_Nmm / 1e6  # kN·m

        # Applied moment for uniformly loaded simply supported beam
        Ma = w * L * L / (8.0 * 1e6)  # kN·m (w in kN/m, L in mm → kN·mm → kN·m)

        # Reinforcement ratio
        rho = As / (b * d)

        # Cracked moment of inertia (rectangular section, tension steel only)
        kd = (-n * rho + math.sqrt((n * rho) ** 2 + 2.0 * n * rho)) * d  # mm
        Icr = b * (kd ** 3) / 3.0 + n * As * (d - kd) ** 2  # mm⁴

        # Effective moment of inertia (ACI 24.2.3.5)
        if Ma > Mcr and Mcr > 0:
            ratio = Mcr / Ma
            if ratio > 1.0:
                ratio = 1.0
            Ie = (ratio ** 3) * Ig + (1.0 - ratio ** 3) * Icr
            is_cracked = True
        else:
            Ie = Ig
            is_cracked = False

        Ie = min(Ie, Ig)  # Cannot exceed Ig

        # Immediate deflection (simply supported, uniform load)
        # Δ = 5×w×L⁴/(384×Ec×Ie)
        delta_imm = 5.0 * w_Nmm * L ** 4 / (384.0 * Ec * Ie)  # mm

        # Long-term deflection factor
        rho_comp = As_comp / (b * d) if b * d > 0 else 0.0
        # ξ from ACI Table 24.2.5.2
        if t_days >= 1825:
            xi = 2.0
        elif t_days >= 365:
            xi = 1.4
        elif t_days >= 90:
            xi = 1.2
        elif t_days >= 30:
            xi = 1.0
        else:
            xi = 0.5
        lambda_delta = xi / (1.0 + 50.0 * rho_comp)
        delta_long = delta_imm * (1.0 + lambda_delta)

        return {
            "Ig": round(Ig, 1),
            "Icr": round(Icr, 1),
            "Ie": round(Ie, 1),
            "fr": round(fr, 3),
            "Mcr": round(Mcr, 3),
            "Ma": round(Ma, 3),
            "Ec": round(Ec, 1),
            "n": round(n, 2),
            "kd": round(kd, 2),
            "delta_immediate": round(delta_imm, 2),
            "delta_long_term": round(delta_long, 2),
            "lambda_delta": round(lambda_delta, 3),
            "is_cracked": is_cracked,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Minimum Thickness
    # ──────────────────────────────────────────────────────────────────────────

    def minimum_thickness(self, L: float, support_type: str = "simply_supported") -> float:
        """Minimum beam depth per ACI Table 9.3.1.1.

        ความลึกคานน้อยที่สุดตาม ACI Table 9.3.1.1

        Args:
            L: Beam span / ความยาวช่วงคาน (mm)
            support_type: Support condition / ลักษณะการรองรับ
                - 'simply_supported' / 'simple': L/16
                - 'one_end_continuous':           L/18.5
                - 'both_ends_continuous':          L/21
                - 'cantilever':                    L/8

        Returns:
            Minimum beam total depth h_min (mm)
        """
        ratios: Dict[str, float] = {
            "simply_supported": 16.0,
            "simple": 16.0,
            "one_end_continuous": 18.5,
            "both_ends_continuous": 21.0,
            "cantilever": 8.0,
        }
        ratio = ratios.get(support_type, 16.0)
        return round(L / ratio, 1)
