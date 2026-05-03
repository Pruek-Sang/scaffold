"""Stress/Strain Calculations — Hooke's Law, Thermal, Creep, Shrinkage.

การคำนวณเค้นและเครียดในวัสดุ — กฎของฮุค เค้นความร้อน การคืบ และการหดตัว

References:
    ACI 318-19 Section 19.2.2 — Modulus of elasticity
    ACI 318-19 Section 19.2.3 — Modulus of rupture
    ACI 209R-92 — Prediction of Creep, Shrinkage, and Temperature Effects
    Timoshenko & Gere — Mechanics of Materials
"""

from __future__ import annotations

import math
from typing import Dict


class StressAnalysis:
    """Stress and strain calculations for construction materials.

    คำนวณเค้นและเครียดในคอนกรีตและเหล็ก
    รวมถึงเค้นความร้อน การคืบ และการหดตัว
    """

    # Thermal expansion coefficients (/°C)
    ALPHA_CONCRETE: float = 10e-6
    """Coefficient of thermal expansion for concrete / สัมประสิทธิ์การขยายตัวของคอนกรีต"""

    ALPHA_STEEL: float = 12e-6
    """Coefficient of thermal expansion for steel / สัมประสิทธิ์การขยายตัวของเหล็ก"""

    def __init__(self, Ec: float = 25000.0, Es: float = 200000.0) -> None:
        """Initialize stress analysis with material properties.

        กำหนดคุณสมบัติวัสดุสำหรับการคำนวณเค้นและเครียด

        Args:
            Ec: Concrete elastic modulus / มอดูลัสยืดหยุ่นคอนกรีต (MPa)
                Default 25000 MPa (~f'c=28 MPa via Ec=4700×√28)
            Es: Steel elastic modulus / มอดูลัสยืดหยุ่นเหล็ก (MPa)
                Default 200000 MPa
        """
        self.Ec = Ec
        self.Es = Es

    # ──────────────────────────────────────────────────────────────────────────
    #  Hooke's Law
    # ──────────────────────────────────────────────────────────────────────────

    def hookes_law(self, strain: float, material: str = "concrete") -> Dict[str, float]:
        """Calculate stress from strain using Hooke's Law: σ = E × ε.

        คำนวณเค้นจากเครียดด้วยกฎของฮุค

        Args:
            strain: Strain / ค่าความเครียด (mm/mm, dimensionless)
            material: Material type / ประเภทวัสดุ: 'concrete' or 'steel'

        Returns:
            Dictionary with:
                - stress:      Calculated stress (MPa)
                - strain:      Input strain (mm/mm)
                - E:           Elastic modulus used (MPa)
                - material:    Material type
        """
        if material == "steel":
            E = self.Es
        elif material == "concrete":
            E = self.Ec
        else:
            raise ValueError(
                f"Unknown material: '{material}'. Use 'concrete' or 'steel'. / "
                f"ไม่รู้จักวัสดุ: '{material}' ให้ใช้ 'concrete' หรือ 'steel'"
            )

        stress = E * strain  # MPa

        return {
            "stress": round(stress, 6),
            "strain": strain,
            "E": E,
            "material": material,
        }

    def strain_from_stress(self, stress: float, material: str = "concrete") -> Dict[str, float]:
        """Calculate strain from stress using Hooke's Law: ε = σ / E.

        คำนวณความเครียดจากเค้นด้วยกฎของฮุค

        Args:
            stress: Applied stress / ค่าเค้นที่施加 (MPa)
            material: Material type / ประเภทวัสดุ: 'concrete' or 'steel'

        Returns:
            Dictionary with:
                - strain:      Calculated strain (mm/mm)
                - stress:      Input stress (MPa)
                - E:           Elastic modulus used (MPa)
                - material:    Material type
        """
        if material == "steel":
            E = self.Es
        elif material == "concrete":
            E = self.Ec
        else:
            raise ValueError(
                f"Unknown material: '{material}'. Use 'concrete' or 'steel'. / "
                f"ไม่รู้จักวัสดุ: '{material}' ให้ใช้ 'concrete' หรือ 'steel'"
            )

        strain = stress / E if E > 0 else 0.0

        return {
            "strain": round(strain, 8),
            "stress": stress,
            "E": E,
            "material": material,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Thermal Stress
    # ──────────────────────────────────────────────────────────────────────────

    def thermal_stress(
        self,
        E: float,
        alpha: float,
        delta_T: float,
    ) -> Dict[str, float]:
        """Calculate thermal stress for a restrained member: σ = E × α × ΔT.

        คำนวณเค้นความร้อนสำหรับชิ้นส่วนที่ถูกยึดรั้ง

        Formula:
            σ_thermal = E × α × ΔT

        Typical α values:
            Concrete:  10×10⁻⁶ /°C
            Steel:     12×10⁻⁶ /°C

        Args:
            E:      Elastic modulus / มอดูลัสยืดหยุ่น (MPa)
            alpha:  Coefficient of thermal expansion / สัมประสิทธิ์การขยายตัว (/°C)
            delta_T: Temperature change / การเปลี่ยนแปลงอุณหภูมิ (°C)

        Returns:
            Dictionary with:
                - stress:      Thermal stress (MPa) / เค้นความร้อน
                - strain:      Thermal strain = α×ΔT (mm/mm)
                - E:           Elastic modulus (MPa)
                - alpha:       CTE (/°C)
                - delta_T:     Temperature change (°C)
        """
        thermal_strain = alpha * delta_T
        stress = E * thermal_strain

        return {
            "stress": round(stress, 4),
            "thermal_strain": round(thermal_strain, 8),
            "E": E,
            "alpha": alpha,
            "delta_T": delta_T,
        }

    def thermal_strain_only(self, alpha: float, delta_T: float) -> Dict[str, float]:
        """Calculate thermal strain only (unrestrained): ε = α × ΔT.

        คำนวณความเครียดจากความร้อน (ไม่ถูกยึดรั้ง)

        Args:
            alpha:  Coefficient of thermal expansion (/°C)
            delta_T: Temperature change (°C)

        Returns:
            Dictionary with thermal strain
        """
        strain = alpha * delta_T

        return {
            "thermal_strain": round(strain, 8),
            "alpha": alpha,
            "delta_T": delta_T,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Concrete Elastic Modulus
    # ──────────────────────────────────────────────────────────────────────────

    def concrete_elastic_modulus(self, f_c: float) -> Dict[str, float]:
        """Calculate concrete elastic modulus per ACI 19.2.2.1.

        คำนวณมอดูลัสยืดหยุ่นของคอนกรีตตาม ACI 19.2.2.1

        Formula:
            Ec = 4700 × √f'c  (MPa)

        where f'c is in MPa.

        Args:
            f_c: Concrete compressive strength / กำลังอัดคอนกรีต (MPa)
                 Typical Thai: 18, 21, 24, 28, 32, 35 MPa

        Returns:
            Dictionary with:
                - Ec:      Calculated elastic modulus (MPa)
                - f_c:     Concrete compressive strength (MPa)
                - sqrt_fc: √f'c for reference
                - formula: '4700×√f\'c (ACI 19.2.2.1)'
                - note:    Sensitivity note about normal-weight concrete
        """
        sqrt_fc = math.sqrt(f_c)
        Ec = 4700.0 * sqrt_fc  # MPa

        return {
            "Ec": round(Ec, 1),
            "f_c": f_c,
            "sqrt_fc": round(sqrt_fc, 4),
            "formula": "ACI 19.2.2.1: Ec = 4700×√f'c",
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Modulus of Rupture
    # ──────────────────────────────────────────────────────────────────────────

    def modulus_of_rupture(self, f_c: float, lam: float = 1.0) -> Dict[str, float]:
        """Calculate concrete modulus of rupture per ACI 19.2.3.1.

        คำนวณโมดูลัสการแตกของคอนกรีต (กำลังรับแรงดึงจากการดัด)

        Formula:
            fr = 0.62 × λ × √f'c  (MPa)

        where:
            λ = 1.0 for normal-weight concrete (ACI 19.2.1.1)
            λ = 0.85 for sand-lightweight concrete
            λ = 0.75 for all-lightweight concrete

        Args:
            f_c: Concrete compressive strength / กำลังอัดคอนกรีต (MPa)
            lam: Lightweight factor / ปัจจัยคอนกรีตมวลเบา
                 1.0 = normal weight, 0.85 = sand-LW, 0.75 = all-LW

        Returns:
            Dictionary with:
                - fr:      Modulus of rupture (MPa)
                - f_c:     Concrete compressive strength (MPa)
                - sqrt_fc: √f'c for reference
                - lam:     Lightweight factor used
                - formula: '0.62×λ×√f\'c (ACI 19.2.3.1)'
        """
        sqrt_fc = math.sqrt(f_c)
        fr = 0.62 * lam * sqrt_fc  # MPa

        return {
            "fr": round(fr, 4),
            "f_c": f_c,
            "sqrt_fc": round(sqrt_fc, 4),
            "lam": lam,
            "formula": "ACI 19.2.3.1: fr = 0.62×λ×√f'c",
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Modular Ratio
    # ──────────────────────────────────────────────────────────────────────────

    def modular_ratio(self, f_c: float | None = None) -> Dict[str, float]:
        """Calculate modular ratio n = Es/Ec.

        คำนวณอัตราส่วนโมดูลัส

        ACI 318 does not prescribe a single modular ratio.
        Common practice: n = Es/Ec, rounded to nearest integer.

        Args:
            f_c: Concrete compressive strength (MPa) — if provided,
                 Ec is computed per ACI 19.2.2.1.
                 If None, use self.Ec.

        Returns:
            Dictionary with n, Es, Ec
        """
        if f_c is not None:
            Ec = 4700.0 * math.sqrt(f_c)
        else:
            Ec = self.Ec

        n = self.Es / Ec if Ec > 0 else 0.0
        n_rounded = round(n)

        return {
            "n": round(n, 3),
            "n_rounded": n_rounded,
            "Es": self.Es,
            "Ec": round(Ec, 1),
            "f_c": f_c if f_c is not None else None,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Creep Strain
    # ──────────────────────────────────────────────────────────────────────────

    def creep_strain(
        self,
        elastic_strain: float,
        C_cr: float = 2.35,
        f_c: float | None = None,
    ) -> Dict[str, float]:
        """Calculate creep strain per ACI 209R.

        คำนวณความเครียดจากการคืบ (Creep Strain)

        Formula:
            ε_cr = C_cr × ε_elastic

        where:
            C_cr = creep coefficient
            C_cr ≈ 2.35 for typical Thai climate (high humidity, tropical)
            C_cr ≈ 1.5-2.0 for dry climate
            C_cr ≈ 3.0-4.0 for humid climate (Singapore, Malaysia)

        Args:
            elastic_strain: Elastic (instantaneous) strain / ความเครียดยืดหยุ่น
            C_cr:           Creep coefficient / สัมประสิทธิ์การคืบ
                            Default 2.35 (ACI 209R, typical for Thai climate)
            f_c:            Concrete strength for reference note only (MPa)

        Returns:
            Dictionary with:
                - creep_strain:      Creep strain (mm/mm)
                - total_strain:      Elastic + creep (mm/mm)
                - creep_coefficient: C_cr used
                - elastic_strain:    Input elastic strain
        """
        creep_eps = C_cr * elastic_strain
        total_eps = elastic_strain + creep_eps

        result: Dict[str, float] = {
            "creep_strain": round(creep_eps, 8),
            "total_strain": round(total_eps, 8),
            "creep_coefficient": C_cr,
            "elastic_strain": elastic_strain,
        }

        if f_c is not None:
            result["f_c"] = f_c

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Shrinkage Strain
    # ──────────────────────────────────────────────────────────────────────────

    def shrinkage_strain(
        self,
        t_days: float,
        eps_sh_u: float = 780e-6,
        f_c: float | None = None,
    ) -> Dict[str, float]:
        """Calculate shrinkage strain at time t per ACI 209R.

        คำนวณความเครียดจากการหดตัวตามเวลาตาม ACI 209R

        Formula:
            ε_sh(t) = t / (35 + t) × ε_sh_u

        where:
            t = time in days since moist curing
            ε_sh_u = ultimate shrinkage strain
            ε_sh_u ≈ 780×10⁻⁶ (moist cured, normal conditions)
            ε_sh_u ≈ 415×10⁻⁶ (steam cured)

        Typical values at key ages (moist cured, ε_sh_u=780e-6):
            7 days:    ε_sh ≈ 130×10⁻⁶
            28 days:   ε_sh ≈ 346×10⁻⁶
            90 days:   ε_sh ≈ 561×10⁻⁶
            365 days:  ε_sh ≈ 711×10⁻⁶
            1825 days: ε_sh ≈ 765×10⁻⁶

        Args:
            t_days:   Time since end of moist curing / เวลาหลังบ่ม (วัน)
            eps_sh_u: Ultimate shrinkage strain / ความเครียดหดตัวสูงสุด
                      Default 780×10⁻⁶ (ACI 209R, moist cured)
            f_c:      Concrete strength for reference only (MPa)

        Returns:
            Dictionary with:
                - shrinkage_strain:      ε_sh(t) (mm/mm)
                - shrinkage_strain_1e6:  ε_sh(t) × 10⁶ (microstrain)
                - eps_sh_u:              Ultimate shrinkage strain
                - t_days:                Time in days
                - maturity_percent:      % of ultimate reached
                - formula:               't/(35+t) × ε_sh_u (ACI 209R)'
        """
        if t_days < 0:
            t_days = 0.0

        maturity_ratio = t_days / (35.0 + t_days)
        shrinkage = maturity_ratio * eps_sh_u
        maturity_percent = maturity_ratio * 100.0

        result: Dict[str, float] = {
            "shrinkage_strain": round(shrinkage, 10),
            "shrinkage_strain_1e6": round(shrinkage * 1e6, 2),
            "eps_sh_u": eps_sh_u,
            "t_days": t_days,
            "maturity_percent": round(maturity_percent, 2),
        }
        result["formula"] = "ACI 209R: ε_sh(t) = t/(35+t) × ε_sh_u"

        if f_c is not None:
            result["f_c"] = f_c

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Composite Section Analysis
    # ──────────────────────────────────────────────────────────────────────────

    def transformed_section(
        self,
        b: float,
        h: float,
        As: float,
        d: float,
        As_comp: float = 0.0,
        d_comp: float = 0.0,
        f_c: float | None = None,
    ) -> Dict[str, float]:
        """Calculate transformed section properties using modular ratio.

        คำนวณคุณสมบัติหน้าตัดแปลงด้วยอัตราส่วนโมดูลัส

        Ref: Timoshenko — transformed area method for cracked RC sections.

        Args:
            b:       Beam width / ความกว้าง (mm)
            h:       Beam total depth / ความลึกรวม (mm)
            As:      Tension steel area / พื้นที่เหล็กรับแรงดึง (mm²)
            d:       Effective depth to tension steel / ระยะถึงเหล็กดึง (mm)
            As_comp: Compression steel area / พื้นที่เหล็กรับแรงอัด (mm²)
            d_comp:  Effective depth to compression steel / ระยะถึงเหล็กอัด (mm)
            f_c:     Concrete compressive strength — to compute n

        Returns:
            Dictionary with transformed section properties:
                - n:           Modular ratio
                - kd:          Neutral axis depth (mm)
                - Icr:         Cracked moment of inertia (mm⁴)
                - kd_from_top: Distance from top fiber to NA (mm)
        """
        if f_c is not None:
            Ec = 4700.0 * math.sqrt(f_c)
            n = self.Es / Ec
        else:
            n = self.Es / self.Ec

        # Transformed area of steel: n×As
        rho = As / (b * d)
        rho_comp = As_comp / (b * d)

        # Neutral axis depth for doubly reinforced section (elastic)
        # kd = [√(2×n×(ρ+ρ_comp×d_comp/d) + n²×(ρ+ρ_comp)²) - n×(ρ+ρ_comp)] × d
        term1 = n * (rho + rho_comp)
        term2 = 2.0 * n * (rho + rho_comp * d_comp / d)
        kd = (math.sqrt(term2 + term1 * term1) - term1) * d  # mm

        # Cracked moment of inertia (transformed)
        Icr = (
            b * kd ** 3 / 3.0
            + n * As * (d - kd) ** 2
            + n * As_comp * (kd - d_comp) ** 2
        )

        return {
            "n": round(n, 3),
            "kd": round(kd, 2),
            "kd_from_top": round(kd, 2),
            "Icr_mm4": round(Icr, 1),
            "rho": round(rho, 6),
            "rho_comp": round(rho_comp, 6),
        }
