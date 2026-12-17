"""Steel Beam Design per AISC 360-22.

การออกแบบคานเหล็กรูปพรรณ ตามมาตรฐาน AISC 360-22 และ วสท. 1007

References:
    AISC 360-22 Chapter F — Flexure
    AISC 360-22 Chapter G — Shear
    AISC 360-22 Chapter L — Serviceability (deflection)
    วสท. 1007 — มาตรฐานการออกแบบอาคารเหล็กรูปพรรณ
"""

from __future__ import annotations

import math
from typing import Dict


class SteelBeamDesign:
    """Steel Beam Design per AISC 360-22.

    คำนวณกำลังรับแรงดัด การโก่งเดาะด้านข้าง และการแอ่นตัวของคานเหล็ก
    """

    PHI: float = 0.9
    """φ = 0.9 for flexure (AISC 360-22, Section F)"""

    PHI_V: float = 1.0
    """φv = 1.0 for shear (AISC 360-22, Section G)"""

    def __init__(self, Fy: float = 250.0, E: float = 200000.0) -> None:
        """Initialize steel beam design with material properties.

        กำหนดกำลังวัสดุสำหรับการออกแบบคานเหล็ก

        Args:
            Fy: Steel yield strength / กำลังครากเหล็ก (MPa)
                SS400=250, SS490=345, SM520=420, SM570=450
            E:  Modulus of elasticity / มอดูลัสยืดหยุ่น (MPa)
                Default 200,000 MPa for steel
        """
        self.Fy = Fy
        self.E = E

    # ──────────────────────────────────────────────────────────────────────────
    #  Plastic / Yield Moment
    # ──────────────────────────────────────────────────────────────────────────

    def plastic_moment(self, Zx: float) -> float:
        """Calculate plastic moment capacity Mp.

        คำนวณกำลังรับโมเมนต์พลาสติก Mp

        Formula:
            Mp = Zx × Fy

        Args:
            Zx: Plastic section modulus / โมดูลัสหน้าตัดพลาสติก (mm³)

        Returns:
            Plastic moment Mp (kN·m)
        """
        Mp_Nmm = Zx * self.Fy  # N·mm
        Mp = Mp_Nmm / 1e6  # kN·m
        return round(Mp, 3)

    def yield_moment(self, Sx: float) -> float:
        """Calculate yield moment My.

        คำนวณโมเมนต์คราก My

        Formula:
            My = Sx × Fy

        Args:
            Sx: Elastic section modulus / โมดูลัสหน้าตัดยืดหยุ่น (mm³)

        Returns:
            Yield moment My (kN·m)
        """
        My_Nmm = Sx * self.Fy  # N·mm
        My = My_Nmm / 1e6  # kN·m
        return round(My, 3)

    # ──────────────────────────────────────────────────────────────────────────
    #  Flexural Capacity (including LTB)
    # ──────────────────────────────────────────────────────────────────────────

    def _lateral_torsional_buckling_params(
        self,
        ry: float,
        Sx: float,
        Zx: float,
    ) -> Dict[str, float]:
        """Compute Lp, Lr, Mp, Mr for LTB check.

        คำนวณค่า Lp, Lr, Mp, Mr สำหรับตรวจสอบ LTB

        AISC F2-5:   Lp = 1.76 × ry × √(E/Fy)
        AISC F2-6:   Mr = 0.7 × Fy × Sx  (using Mr = 0.7Fy×Sx)
        AISC F2-7:   Lr = 1.95×rts×E/(0.7×Fy)×√(J×c/(Sx×ho) + √((J×c/(Sx×ho))²+6.76×(0.7×Fy/E)²))

        Simplified Lr per AISC F2 for doubly symmetric I-shapes:
            Lr ≈ π × √(E/(0.7×Fy)) × √(J×c/(Sx×ho))  (approximate)
        """
        Fy = self.Fy
        E = self.E

        Mp_Nmm = Zx * Fy
        Mp = Mp_Nmm / 1e6  # kN·m

        Mr_Nmm = 0.7 * Fy * Sx
        Mr = Mr_Nmm / 1e6  # kN·m

        Lp = 1.76 * ry * math.sqrt(E / Fy)  # mm

        # Simplified Lr using conservative approximation per AISC F2
        # Lr ≈ 1.95×rts×E/(0.7×Fy) ... for doubly symmetric wide-flange
        # Using the more common approach: Lr based on I-shape approximation
        rts = math.sqrt(ry)  # Approximate; actual = sqrt(Iy×Cw)/Sx

        # Conservative Lr estimate using F2-7 with J and ho approximated from ry
        # For most practical WF sections, ho ≈ d - tf ≈ d
        # J ≈ (2×bf×tf³ + d×tw³)/3 (torsional constant)
        # Using a simplified: Lr ≈ π×ry×√(E/(0.7×Fy))
        Lr = math.pi * ry * math.sqrt(E / (0.7 * Fy))  # mm

        return {
            "Lp": round(Lp, 1),
            "Lr": round(Lr, 1),
            "Mp": round(Mp, 3),
            "Mr": round(Mr, 3),
        }

    def check_flexure(
        self,
        Mu: float,
        Zx: float,
        Sx: float,
        Lb: float,
        ry: float,
    ) -> Dict[str, object]:
        """Check flexural capacity including lateral-torsional buckling.

        ตรวจสอบกำลังรับแรงดัดรวมการโก่งเดาะด้านข้าง (LTB)

        Per AISC 360-22 Section F2 (doubly symmetric I-shape):
            Compact flange:  λ ≤ λpf
            Compact web:     λ ≤ λpw

            Lb ≤ Lp:  Mn = Mp (plastic)
            Lp < Lb ≤ Lr:  Mn = Cb × [Mp - (Mp - Mr) × (Lb - Lp)/(Lr - Lp)]
            Lb > Lr:  Mn = Cb × Fcr × Sx ≤ Mp
            Fcr = Cb × π²×E/(Lb/rts)²

        Args:
            Mu: Required flexural strength / โมเมนต์ดัดที่ต้องการ (kN·m)
            Zx: Plastic section modulus / โมดูลัสพลาสติก (mm³)
            Sx: Elastic section modulus / โมดูลัสยืดหยุ่น (mm³)
            Lb: Unbraced length / ความยาวช่วงไม่ค้ำยัน (mm)
            ry: Radius of gyration about y-axis / รัศมีไจเรชันแกนอ่อน (mm)

        Returns:
            Dictionary with:
                - phi_Mn:      Design flexural strength (kN·m)
                - Mn:          Nominal flexural strength (kN·m)
                - Mp:          Plastic moment (kN·m)
                - Mr:          Yield moment at LTB (kN·m)
                - Lp:          Limiting laterally unbraced length for plastic (mm)
                - Lr:          Limiting laterally unbraced length for inelastic LTB (mm)
                - Lb:          Actual unbraced length (mm)
                - zone:        'plastic', 'inelastic_LTB', 'elastic_LTB'
                - Cb:          Lateral-torsional buckling modification factor (assumed 1.0)
                - utilization: Mu / φMn (0.0-1.0)
                - is_adequate: Whether φMn ≥ Mu
        """
        Fy = self.Fy
        E = self.E
        phi = self.PHI

        # Plastic moment
        Mp_Nmm = Zx * Fy
        Mp = Mp_Nmm / 1e6  # kN·m

        # Yield moment at LTB (AISC F2-6)
        Mr_Nmm = 0.7 * Fy * Sx
        Mr = Mr_Nmm / 1e6  # kN·m

        # Lp (AISC F2-5)
        Lp = 1.76 * ry * math.sqrt(E / Fy)  # mm

        # Lr — conservative approximation (AISC F2-7)
        # Using the I-shape simplified: Lr ≈ π×ry×√(E/(0.7×Fy))
        Lr = math.pi * ry * math.sqrt(E / (0.7 * Fy))  # mm

        # Assume Cb = 1.0 (conservative for uniform moment)
        Cb = 1.0

        # Determine nominal flexural strength Mn based on LTB zone
        if Lb <= Lp:
            # Plastic / Compact zone
            Mn_Nmm = Mp_Nmm
            zone = "plastic"
        elif Lb <= Lr:
            # Inelastic LTB zone
            ratio = (Lb - Lp) / (Lr - Lp) if Lr > Lp else 1.0
            Mn_Nmm = Cb * (Mp_Nmm - (Mp_Nmm - Mr_Nmm) * ratio)
            zone = "inelastic_LTB"
        else:
            # Elastic LTB zone
            # Fcr = Cb × π² × E / (Lb/rts)²
            # Conservative: use Fcr = Cb × π² × E / (Lb/ry)²
            slenderness = Lb / ry if ry > 0 else float("inf")
            if slenderness > 0:
                Fcr = Cb * math.pi ** 2 * E / (slenderness ** 2)
            else:
                Fcr = Fy
            Fcr = min(Fcr, Fy)  # Cannot exceed yield
            Mn_Nmm = Fcr * Sx
            zone = "elastic_LTB"

        # Mn cannot exceed Mp (AISC F2-1)
        Mn_Nmm = min(Mn_Nmm, Mp_Nmm)
        Mn = Mn_Nmm / 1e6  # kN·m

        # Design strength
        phi_Mn = phi * Mn  # kN·m

        # Utilization
        utilization = Mu / phi_Mn if phi_Mn > 0 else float("inf")
        is_adequate: bool = phi_Mn >= Mu

        return {
            "phi_Mn": round(phi_Mn, 3),
            "Mn": round(Mn, 3),
            "Mp": round(Mp, 3),
            "Mr": round(Mr, 3),
            "Lp_mm": round(Lp, 1),
            "Lr_mm": round(Lr, 1),
            "Lb_mm": Lb,
            "zone": zone,
            "Cb": Cb,
            "utilization": round(utilization, 3),
            "is_adequate": is_adequate,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Shear Check
    # ──────────────────────────────────────────────────────────────────────────

    def check_shear(
        self,
        Vu: float,
        d: float,
        tw: float,
        h: float | None = None,
    ) -> Dict[str, object]:
        """Check nominal shear capacity per AISC G2.

        ตรวจสอบกำลังรับแรงเฉือนของคานเหล็กตาม AISC G2

        Formula:
            Aw = d × tw
            h/tw ratio determines Cv

            If h/tw ≤ 1.10×√(kv×E/Fy):  Cv = 1.0
            Elastic / inelastic shear buckling for slender webs.

            Vn = 0.6 × Fy × Aw × Cv

        Args:
            Vu: Factored shear force / แรงเฉือน (kN)
            d:  Beam depth / ความลึกคาน (mm)
            tw: Web thickness / ความหนาเอว (mm)
            h:  Clear web depth for h/tw (mm) — defaults to d

        Returns:
            Dictionary with shear check results
        """
        Aw = d * tw  # mm²
        h_clear = h if h is not None else d
        Fy = self.Fy
        E = self.E
        phi_v = self.PHI_V

        kv = 5.0  # For unstiffened webs (AISC G2.1(b))

        # h/tw limit
        limit = 1.10 * math.sqrt(kv * E / Fy)
        h_tw = h_clear / tw if tw > 0 else float("inf")

        if h_tw <= limit:
            Cv = 1.0
        else:
            # Elastic shear buckling (AISC G2-5)
            Cv = 1.10 * math.sqrt(kv * E / Fy) / h_tw

        Cv = min(Cv, 1.0)

        # Nominal shear strength (N)
        Vn_N = 0.6 * Fy * Aw * Cv  # N
        Vn_kN = Vn_N / 1e3  # kN

        phi_Vn_kN = phi_v * Vn_kN

        utilization = Vu / phi_Vn_kN if phi_Vn_kN > 0 else float("inf")
        is_adequate: bool = phi_Vn_kN >= Vu

        return {
            "phi_Vn": round(phi_Vn_kN, 3),
            "Vn": round(Vn_kN, 3),
            "Aw_mm2": round(Aw, 1),
            "h_tw": round(h_tw, 2),
            "h_tw_limit": round(limit, 2),
            "Cv": round(Cv, 4),
            "utilization": round(utilization, 3),
            "is_adequate": is_adequate,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Deflection
    # ──────────────────────────────────────────────────────────────────────────

    def check_deflection(
        self,
        w: float,
        L: float,
        Ix: float,
        limit_ratio: float = 360.0,
        P: float | None = None,
    ) -> Dict[str, float]:
        """Check beam deflection against serviceability limits.

        ตรวจสอบการแอ่นตัวของคานเหล็ก

        Formulas (simply supported):
            Uniform load: Δ = 5×w×L⁴/(384×E×I)
            Point load:   Δ = P×L³/(48×E×I)

        Allowable:
            Live load:     L/360 (typical floors)
            Total load:    L/240
            Roof (live):   L/240

        Args:
            w:  Uniformly distributed load / น้ำหนักบรรทุกแผ่ (kN/m)
            L:  Span length / ความยาวช่วง (mm)
            Ix: Moment of inertia about x-axis / โมเมนต์ความเฉื่อย (mm⁴)
            limit_ratio: L/limit for allowable deflection / ค่า L/ที่ยอมให้
                         360 for floors, 240 for roofs
            P:  Point load at midspan in kN. When provided, replaces w.
                Load inputs are nonnegative magnitudes in their stated units.

        Returns:
            Dictionary with:
                - delta:           Calculated deflection (mm)
                - delta_allowable: Allowable deflection (mm)
                - delta_over_L:    Deflection/span ratio
                - is_adequate:     Whether deflection ≤ allowable
                - limit_ratio:     L/limit used
        """
        E = self.E  # MPa = N/mm²

        for name, value in (("L", L), ("Ix", Ix), ("E", E), ("limit_ratio", limit_ratio)):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        load = w if P is None else P
        if type(load) not in (int, float) or not math.isfinite(load) or load < 0:
            raise ValueError("Deflection requires a finite nonnegative load magnitude")

        if P is not None:
            # Point load at midspan
            P_N = P * 1e3  # kN → N
            delta = P_N * L ** 3 / (48.0 * E * Ix)  # mm
            load_type = "point_load"
        else:
            # 1 kN/m = 1000 N / 1000 mm = 1 N/mm.
            delta = 5.0 * w * L ** 4 / (384.0 * E * Ix)  # mm
            load_type = "uniform_load"

        # Allowable deflection
        delta_allowable = L / limit_ratio  # mm

        # Deflection ratio
        delta_over_L = delta / L

        is_adequate: bool = delta <= delta_allowable

        return {
            "delta": round(delta, 2),
            "delta_allowable": round(delta_allowable, 2),
            "delta_over_L": round(delta_over_L, 8),
            "L_over_delta": round(L / delta, 1) if delta > 0 else float("inf"),
            "is_adequate": is_adequate,
            "limit_ratio": limit_ratio,
            "load_type": load_type,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Section Classification
    # ──────────────────────────────────────────────────────────────────────────

    def classify_section(
        self,
        bf: float,
        tf: float,
        d: float,
        tw: float,
    ) -> Dict[str, str]:
        """Classify I-section flange and web per AISC B4.

        จำแนกหน้าตัด I-beam ตาม AISC B4 (Compact / Non-compact / Slender)

        Flange compact limit:    λpf = 0.38×√(E/Fy)
        Flange non-compact limit: λrf = 1.00×√(E/Fy) (for WF shapes)
        Web compact limit:       λpw = 3.76×√(E/Fy)

        Args:
            bf: Flange width / ความกว้างปีก (mm)
            tf: Flange thickness / ความหนาปีก (mm)
            d:  Beam depth / ความลึกคาน (mm)
            tw: Web thickness / ความหนาเอว (mm)

        Returns:
            Dictionary with flange and web classification
        """
        Fy = self.Fy
        E = self.E

        # Flange: bf/(2×tf)
        lambda_f = bf / (2.0 * tf) if tf > 0 else float("inf")
        lambda_pf = 0.38 * math.sqrt(E / Fy)
        lambda_rf = 1.0 * math.sqrt(E / Fy)

        if lambda_f <= lambda_pf:
            flange_class = "compact"
        elif lambda_f <= lambda_rf:
            flange_class = "non_compact"
        else:
            flange_class = "slender"

        # Web: d/tw
        lambda_w = d / tw if tw > 0 else float("inf")
        lambda_pw = 3.76 * math.sqrt(E / Fy)

        if lambda_w <= lambda_pw:
            web_class = "compact"
        else:
            web_class = "non_compact"  # AISC doesn't define web slender limit for flexure

        # Overall classification
        if flange_class == "compact" and web_class == "compact":
            overall = "compact"
        elif flange_class == "slender" or web_class == "slender":
            overall = "slender"
        else:
            overall = "non_compact"

        return {
            "flange": flange_class,
            "web": web_class,
            "overall": overall,
            "lambda_f": round(lambda_f, 2),
            "lambda_pf": round(lambda_pf, 2),
            "lambda_rf": round(lambda_rf, 2),
            "lambda_w": round(lambda_w, 2),
            "lambda_pw": round(lambda_pw, 2),
        }
