"""Pile Foundation Design — Bored and Driven Piles.

การออกแบบฐานรากเสาเข็ม (เสาเข็มเจาะและเสาเข็มตอก)

References:
    ACI 318-19 Chapter 13 — Foundation Design
    Bowles, J.E. — Foundation Analysis and Design (5th Ed.)
    วสท. 1008 — มาตรฐานฐานราก
    Converse-Labarre — Pile group efficiency formula
    ACI 209R — Creep and shrinkage (for long-term settlement)
"""

from __future__ import annotations

import math
from typing import Dict


class PileDesign:
    """Pile Foundation Design (Bored/Driven Piles).

    คำนวณกำลังรับน้ำหนักของเสาเข็มเดี่ยวและกลุ่มเสาเข็ม
    รวมถึงการทรุดตัวแบบยืดหยุ่น
    """

    def __init__(
        self,
        factor_safety: float = 2.5,
        pile_type: str = "bored",
    ) -> None:
        """Initialize pile design.

        กำหนดค่าความปลอดภัยและประเภทเสาเข็ม

        Args:
            factor_safety:  Factor of safety / ค่าความปลอดภัย (FS)
                            Typical: 2.5 for bored, 3.0 for driven
            pile_type:       Pile type / ประเภทเสาเข็ม: 'bored' or 'driven'
        """
        self.factor_safety = factor_safety
        self.pile_type = pile_type

    # ──────────────────────────────────────────────────────────────────────────
    #  Bearing Capacity
    # ──────────────────────────────────────────────────────────────────────────

    def bearing_capacity(
        self,
        cu: float,
        D: float,
        L: float,
        Nc: float = 9.0,
        skin_friction: float = 0.0,
        As: float = 0.0,
        alpha: float = 0.5,
    ) -> Dict[str, float]:
        """Calculate allowable bearing capacity of a single pile.

        คำนวณกำลังรับน้ำหนักบรรทุกที่ยอมให้ของเสาเข็มเดี่ยว

        Formulas:
            End bearing:     Qb = Ab × Nc × cu
            Skin friction:   Qs = α × cu × As   (alpha method for clay)
            Ultimate:        Qu = Qb + Qs
            Allowable:       Qa = Qu / FS

        Simplified (bored pile in Bangkok clay, end bearing only):
            Qa = (Ab × Nc × cu) / FS

        Args:
            cu: Undrained shear strength / กำลังรับแรงเฉือนไม่ระบายน้ำ (kPa)
                From SPT N-value: cu ≈ N × 5-7 kPa (Bangkok clay)
            D:  Pile diameter / เส้นผ่านศูนย์กลางเสาเข็ม (mm)
            L:  Pile length / ความยาวเสาเข็ม (mm)
            Nc: Bearing capacity factor (default 9.0 for clay)
            skin_friction: Skin friction component (kN) if known
            As: Pile shaft surface area for skin friction / พื้นที่ผิวข้าง (mm²)
            alpha: Adhesion factor / ปัจจัยยึดเหนี่ยว (0.3-1.0 depending on clay)

        Returns:
            Dictionary with:
                - Qa:          Allowable bearing capacity (kN)
                - Qu:          Ultimate bearing capacity (kN)
                - Qb:          End bearing component (kN)
                - Qs:          Skin friction component (kN)
                - Ab:          Base area (mm²)
                - FS:          Factor of safety used
                - cu:          Undrained shear strength (kPa)
                - Nc:          Bearing capacity factor
        """
        # Base area (mm²)
        radius = D / 2.0
        Ab = math.pi * radius * radius  # mm²

        # Convert cu from kPa to N/mm² (MPa)
        cu_MPa = cu / 1000.0  # 1 kPa = 0.001 MPa = 0.001 N/mm²

        # End bearing capacity (N)
        Qb_N = Ab * Nc * cu_MPa  # N
        Qb_kN = Qb_N / 1e3  # kN

        # Skin friction
        if skin_friction > 0:
            Qs_kN = skin_friction
        elif As > 0 and cu > 0:
            # Alpha method: Qs = α × cu × As
            # As in mm², cu in kPa = 0.001 N/mm²
            Qs_N = alpha * cu_MPa * As  # N
            Qs_kN = Qs_N / 1e3  # kN
        else:
            # Simplified: skin friction as percentage of end bearing
            # For bored piles in clay, skin ≈ 20-40% of end bearing
            Qs_kN = 0.3 * Qb_kN

        # Ultimate capacity
        Qu_kN = Qb_kN + Qs_kN

        # Allowable capacity
        Qa_kN = Qu_kN / self.factor_safety

        return {
            "Qa": round(Qa_kN, 3),
            "Qu": round(Qu_kN, 3),
            "Qb": round(Qb_kN, 3),
            "Qs": round(Qs_kN, 3),
            "Ab": round(Ab, 1),
            "FS": self.factor_safety,
            "cu_kPa": cu,
            "Nc": Nc,
            "pile_type": self.pile_type,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Group Efficiency
    # ──────────────────────────────────────────────────────────────────────────

    def group_efficiency(self, d: float, s: float, m: int, n: int) -> Dict[str, float]:
        """Calculate pile group efficiency using Converse-Labarre formula.

        คำนวณประสิทธิภาพกลุ่มเสาเข็มด้วยสูตร Converse-Labarre

        Formula:
            η = 1 - θ/90 × [(n-1)×m + (m-1)×n] / (m×n)
            where θ = arctan(d/s) in degrees

        Args:
            d: Pile diameter / เส้นผ่านศูนย์กลางเสาเข็ม (mm)
            s: Center-to-center pile spacing / ระยะห่าง center-to-center (mm)
            m: Number of rows / จำนวนแถว
            n: Number of piles per row / จำนวนต้นต่อแถว

        Returns:
            Dictionary with:
                - eta:         Group efficiency (0.0-1.0)
                - theta_deg:   Arctan(d/s) in degrees
                - n_piles:     Total number of piles (m×n)
                - Qg_per_pile: Equivalent capacity per pile (as fraction of Qa)
                - note:        Practical spacing note
        """
        if s <= 0 or m <= 0 or n <= 0:
            return {
                "eta": 1.0,
                "theta_deg": 0.0,
                "n_piles": m * n,
                "Qg_per_pile": 1.0,
                "note": "Invalid dimensions — efficiency defaulted to 1.0 / ขนาดไม่ถูกต้อง",
            }

        # θ in radians, then convert to degrees
        theta_rad = math.atan(d / s)
        theta_deg = math.degrees(theta_rad)

        # Converse-Labarre formula
        term1 = (n - 1) * m
        term2 = (m - 1) * n
        denominator = m * n

        if denominator <= 0:
            eta = 1.0
        else:
            eta = 1.0 - (theta_deg / 90.0) * (term1 + term2) / denominator

        eta = max(eta, 0.0)  # Efficiency cannot be negative
        eta = min(eta, 1.0)  # Or exceed 1.0

        # Practical spacing guidance
        if s / d < 2.5:
            note = (
                "Spacing < 2.5D — group efficiency may be significantly reduced. "
                "Recommend s ≥ 3D for full group capacity. / "
                "ระยะห่าง < 2.5D ประสิทธิภาพกลุ่มจะลดลงมาก แนะนำ s ≥ 3D"
            )
        elif s / d > 6.0:
            note = (
                "Spacing > 6D — piles act independently, η≈1.0. / "
                "ระยะห่าง > 6D เสาเข็มทำงานอิสระ η≈1.0"
            )
        else:
            note = (
                f"Spacing = {s / d:.1f}D — within typical range (2.5D-6D). / "
                f"ระยะห่าง = {s / d:.1f}D อยู่ในช่วงปกติ"
            )

        return {
            "eta": round(eta, 4),
            "theta_deg": round(theta_deg, 2),
            "n_piles": m * n,
            "Qg_per_pile": round(eta, 4),
            "s_over_d": round(s / d, 2) if d > 0 else 0.0,
            "note": note,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Settlement
    # ──────────────────────────────────────────────────────────────────────────

    def settlement(
        self,
        q: float,
        B: float,
        Es: float,
        nu: float = 0.3,
        If: float = 0.82,
    ) -> Dict[str, float]:
        """Calculate immediate (elastic) settlement of a single pile.

        คำนวณการทรุดตัวแบบยืดหยุ่นทันทีของเสาเข็มเดี่ยว

        Formula:
            Si = q × B × (1 - ν²) × If / Es

        where:
            q  = applied load per unit area (kPa)
            B  = pile diameter or foundation width (mm)
            Es = modulus of elasticity of soil (MPa)
            ν  = Poisson's ratio (0.3-0.5 for clay)
            If = influence factor (0.82 for rigid circular footing)

        Typical Es values (Bangkok clay):
            Soft clay:    5-15 MPa
            Medium clay:  15-30 MPa
            Stiff clay:   30-50 MPa

        Args:
            q:  Applied load per unit area / น้ำหนักบรรทุกต่อพื้นที่ (kPa)
            B:  Pile diameter or foundation width / เส้นผ่านศูนย์กลาง (mm)
            Es: Soil modulus of elasticity / มอดูลัสยืดหยุ่นดิน (MPa)
            nu: Poisson's ratio / อัตราส่วนปัวซอง
            If: Influence factor / ปัจจัยอิทธิพล

        Returns:
            Dictionary with:
                - Si:          Immediate settlement (mm)
                - q_kPa:       Applied load per area
                - B_m:         Diameter in meters
                - Es_MPa:      Soil modulus
                - nu:          Poisson's ratio
                - If:          Influence factor
                - note:        Settlement classification
        """
        # Convert B from mm to m
        B_m = B / 1000.0

        # Convert Es from MPa to kPa (1 MPa = 1000 kPa)
        Es_kPa = Es * 1000.0

        if Es_kPa <= 0:
            return {
                "Si": float("inf"),
                "q_kPa": q,
                "B_m": B_m,
                "Es_MPa": Es,
                "nu": nu,
                "If": If,
                "note": "Es must be > 0 / ค่า Es ต้องมากกว่า 0",
            }

        # Immediate settlement (mm)
        Si = q * B_m * (1.0 - nu * nu) * If / Es_kPa * 1000.0  # Convert m to mm

        # Classification
        if Si <= 10.0:
            note = f"Settlement {Si:.1f} mm — acceptable for most structures. / ยอมรับได้"
        elif Si <= 25.0:
            note = f"Settlement {Si:.1f} mm — may be acceptable for mat foundations. / อาจยอมรับได้"
        elif Si <= 50.0:
            note = f"Settlement {Si:.1f} mm — high; consider larger pile or ground improvement. / สูง พิจารณาเพิ่มขนาดเสาเข็ม"
        else:
            note = f"Settlement {Si:.1f} mm — excessive; redesign required. / มากเกินไป ต้องออกแบบใหม่"

        return {
            "Si": round(Si, 2),
            "q_kPa": q,
            "B_m": round(B_m, 3),
            "Es_MPa": Es,
            "nu": nu,
            "If": If,
            "note": note,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Pile Group Capacity
    # ──────────────────────────────────────────────────────────────────────────

    def group_capacity(
        self,
        Qa_single: float,
        n_piles: int,
        d: float,
        s: float,
        m: int,
        n: int,
    ) -> Dict[str, float]:
        """Calculate total group capacity using efficiency.

        คำนวณกำลังรับน้ำหนักรวมของกลุ่มเสาเข็ม

        Formula:
            Qg = η × n_piles × Qa_single

        Args:
            Qa_single: Allowable capacity of single pile / กำลังเสาเข็มเดี่ยว (kN)
            n_piles:   Total number of piles / จำนวนเสาเข็มทั้งหมด
            d:         Pile diameter (mm)
            s:         Pile spacing (mm)
            m:         Number of rows
            n:         Number of piles per row

        Returns:
            Dictionary with group capacity details
        """
        efficiency = self.group_efficiency(d, s, m, n)
        eta = efficiency["eta"]

        Qg = eta * n_piles * Qa_single

        return {
            "Qg": round(Qg, 3),
            "Qa_single": Qa_single,
            "n_piles": n_piles,
            "eta": eta,
            "Qg_no_efficiency": round(n_piles * Qa_single, 3),
            "reduction": round((1.0 - eta) * 100.0, 1),
        }
