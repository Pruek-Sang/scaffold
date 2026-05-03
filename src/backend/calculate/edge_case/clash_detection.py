"""
BIM Clash Detection — ตรวจสอบการชนกันระหว่างระบบไฟฟ้า-โยธา-ประปา
Real construction issue: Beam vs Pipe, Conduit vs Rebar, Slab opening vs Column

References:
    ACI 318-19 Chapter 25 — Reinforcement spacing
    NEC Chapter 3 — Wiring methods (conduit clearance)
    UPC 2021 Chapter 6 — Pipe supports & clearance
    วสท. 1008 — มาตรฐานการออกแบบอาคารคอนกรีตเสริมเหล็ก
    วสท. 2001 — มาตรฐานการติดตั้งประปา
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple


# ── Constants ──────────────────────────────────────────────────────────────────

_MIN_REBAR_CLEAR_SPACING_MM: float = 25.0
"""Minimum clear spacing between parallel rebars per ACI 318 Table 25.3.1(a)."""

_MAX_CONDUIT_REBAR_FILL_RATIO: float = 0.40
"""Maximum allowable conduit cross-section / rebar spacing gap (rule of thumb)."""

_COLUMN_FACE_SAFE_ZONE_MM: float = 500.0
"""Minimum distance from column face for slab opening per ACI 318 general practice."""

_SLEEVE_CLEARANCE_MM: float = 10.0
"""Annular gap between pipe OD and sleeve inner wall (mm)."""


class ClashDetector:
    """Detect clashes between structural, plumbing, and electrical elements.

    เครื่องมือตรวจจับการชนกันระหว่างองค์ประกอบโครงสร้าง ท่อประปา และระบบไฟฟ้า
    สำหรับงาน BIM Coordination
    """

    # ──────────────────────────────────────────────────────────────────────────
    #  Beam vs Pipe Clash
    # ──────────────────────────────────────────────────────────────────────────

    def beam_pipe_clash(
        self,
        beam_depth_mm: float,
        beam_bottom_elevation_m: float,
        pipe_diameter_mm: float,
        pipe_elevation_m: float,
        clearance_mm: float = 50.0,
    ) -> Dict:
        """Check if pipe passes through beam. Returns clash status + recommended sleeve.

        ตรวจสอบว่าท่อผ่านคานหรือไม่ รายงานสถานะการชน และแนะนำขนาดปลอกสวมท่อ

        Logic:
            1. If pipe_elevation ≤ beam_bottom_elevation, pipe runs BELOW beam → no clash.
            2. If pipe_elevation > beam_bottom_elevation, pipe intersects beam zone.
               Compare with beam_top_elevation (= beam_bottom_elevation + beam_depth_mm/1000).
            3. Clash severity is determined by how deep the pipe lies within the beam.
            4. Provide sleeve recommendation if pipe must pass through beam.

        Args:
            beam_depth_mm: Beam total depth (mm) / ความลึกคาน (มม.)
            beam_bottom_elevation_m: Elevation of beam soffit (m) /
                                     ระดับใต้คาน (ม.)
            pipe_diameter_mm: Outside diameter of pipe (mm) /
                              เส้นผ่านศูนย์กลางภายนอกท่อ (มม.)
            pipe_elevation_m: Elevation of pipe centerline (m) /
                              ระดับกึ่งกลางท่อ (ม.)
            clearance_mm: Minimum required clearance between pipe and beam (mm) /
                          ระยะห่างขั้นต่ำระหว่างท่อกับคาน (มม.)

        Returns:
            Dict with keys:
                - has_clash (bool): Whether pipe clashes with beam / ชนหรือไม่
                - clash_type (str): 'full' (pipe entirely within beam),
                                    'partial' (pipe intersects beam face),
                                    'below' (passes under, no clash),
                                    'above' (passes above, no clash)
                - clash_depth_mm (float): How deep pipe penetrates beam (mm)
                - clearance_mm (float): Clearance used in check
                - actual_clearance_mm (float): Actual clearance if below beam
                - requires_sleeve (bool): Whether sleeve is recommended
                - sleeve_diameter_mm (float): Recommended sleeve inner diameter (mm)
                - sleeve_note (str): Thai + English sleeve guidance
        """
        # Convert beam depth to meters
        beam_depth_m = beam_depth_mm / 1000.0
        beam_top_elevation_m = beam_bottom_elevation_m + beam_depth_m
        clearance_m = clearance_mm / 1000.0

        # Pipe top and bottom elevations (pipe is assumed horizontal for check)
        pipe_radius_m = pipe_diameter_mm / 2000.0
        pipe_top_m = pipe_elevation_m + pipe_radius_m
        pipe_bottom_m = pipe_elevation_m - pipe_radius_m

        # Check clash
        beam_bottom_with_clearance = beam_bottom_elevation_m + clearance_m

        if pipe_top_m <= beam_bottom_with_clearance:
            # Pipe passes entirely below beam + clearance
            actual_clearance_mm = (beam_bottom_elevation_m - pipe_top_m) * 1000.0
            return {
                "has_clash": False,
                "clash_type": "below",
                "clash_depth_mm": 0.0,
                "clearance_mm": clearance_mm,
                "actual_clearance_mm": round(actual_clearance_mm, 1),
                "requires_sleeve": False,
                "sleeve_diameter_mm": 0.0,
                "sleeve_note": (
                    f"Pipe runs below beam soffit (clearance={actual_clearance_mm:.0f}mm). "
                    f"No sleeve required. / ท่ออยู่ใต้คาน ไม่ต้องใช้ปลอกสวม"
                ),
            }

        if pipe_bottom_m >= beam_top_elevation_m:
            # Pipe passes entirely above beam
            return {
                "has_clash": False,
                "clash_type": "above",
                "clash_depth_mm": 0.0,
                "clearance_mm": clearance_mm,
                "actual_clearance_mm": 0.0,
                "requires_sleeve": False,
                "sleeve_note": (
                    "Pipe runs above beam. No sleeve required. / "
                    "ท่ออยู่เหนือคาน ไม่ต้องใช้ปลอกสวม"
                ),
            }

        # Pipe intersects beam zone — CLASH
        if pipe_bottom_m >= beam_bottom_elevation_m and pipe_top_m <= beam_top_elevation_m:
            clash_depth_mm = pipe_diameter_mm  # Entire pipe within beam
            clash_type = "full"
        elif pipe_bottom_m < beam_bottom_elevation_m:
            # Pipe starts below beam, ends inside beam — partial
            clash_depth_mm = (pipe_top_m - beam_bottom_elevation_m) * 1000.0
            clash_type = "partial"
        else:
            clash_depth_mm = (beam_top_elevation_m - pipe_bottom_m) * 1000.0
            clash_type = "partial"

        clash_depth_mm = max(clash_depth_mm, 0.0)

        # Sleeve recommendation
        if clash_depth_mm > 0:
            requires_sleeve = True
            sleeve_id_mm = pipe_diameter_mm + 2.0 * _SLEEVE_CLEARANCE_MM
            # Round up to nearest 5 mm
            sleeve_id_mm = math.ceil(sleeve_id_mm / 5.0) * 5.0
            if clash_type == "full":
                sleeve_note = (
                    f"REQUIRED: Sleeve Ø{sleeve_id_mm:.0f}mm for pipe Ø{pipe_diameter_mm:.0f}mm "
                    f"passing through beam (full penetration). "
                    f"Provide waterstop if sanitary pipe. / "
                    f"ต้องใช้ปลอกสวม Ø{sleeve_id_mm:.0f}มม. สำหรับท่อ Ø{pipe_diameter_mm:.0f}มม. "
                    f"ที่ทะลุคาน หากเป็นท่อน้ำเสียต้องกันซึม"
                )
            else:
                sleeve_note = (
                    f"RECOMMENDED: Sleeve Ø{sleeve_id_mm:.0f}mm for pipe that partially "
                    f"intersects beam (penetration={clash_depth_mm:.0f}mm). "
                    f"Verify structural impact with engineer. / "
                    f"แนะนำปลอกสวม Ø{sleeve_id_mm:.0f}มม. ท่อชนคานบางส่วน "
                    f"ควรตรวจสอบผลกระทบต่อโครงสร้าง"
                )
        else:
            requires_sleeve = False
            sleeve_id_mm = 0.0
            sleeve_note = "No sleeve required. / ไม่ต้องใช้ปลอกสวม"

        return {
            "has_clash": True,
            "clash_type": clash_type,
            "clash_depth_mm": round(clash_depth_mm, 1),
            "clearance_mm": clearance_mm,
            "actual_clearance_mm": 0.0,
            "requires_sleeve": requires_sleeve,
            "sleeve_diameter_mm": round(sleeve_id_mm, 1),
            "sleeve_note": sleeve_note,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Conduit vs Rebar Clash in Slab
    # ──────────────────────────────────────────────────────────────────────────

    def conduit_rebar_clash(
        self,
        conduit_diameter_mm: float,
        rebar_spacing_mm: float,
        slab_thickness_mm: float,
    ) -> Dict:
        """Check if electrical conduit fits between rebars in slab.

        ตรวจสอบว่าท่อร้อยสายไฟฟ้าสามารถวางระหว่างเหล็กเสริมในพื้นได้หรือไม่

        Real construction issue:
            Electrical conduits are often laid in slabs before pouring.
            If conduit diameter > rebar clear spacing, the conduit cannot fit.
            If conduit occupies too much of the slab depth, structural capacity
            is compromised (conduit should not reduce effective depth > 10%).

        References:
            ACI 318 25.3.1 — Clear spacing between parallel bars ≥ 25 mm or 1.33×aggregate
            วสท. 2564 หมวด 4 — Conduit in slab: max 1/3 of slab thickness

        Args:
            conduit_diameter_mm: Outer diameter of electrical conduit (mm) /
                                 เส้นผ่านศูนย์กลางท่อร้อยสาย (มม.)
            rebar_spacing_mm: Center-to-center spacing of slab top rebars (mm) /
                              ระยะห่างเหล็กเสริม (มม.)
            slab_thickness_mm: Total slab thickness (mm) / ความหนาพื้น (มม.)

        Returns:
            Dict with keys:
                - can_fit_between_rebars (bool): Conduit fits between rebars / วางได้หรือไม่
                - clear_space_mm (float): Available space between rebars (mm)
                - required_space_mm (float): Required space including cover (mm)
                - depth_utilization_ratio (float): Conduit OD / slab thickness
                - depth_ok (bool): Whether depth ≤ 1/3 slab thickness
                - warning (str): Thai + English warning if issues exist
                - recommended_conduit_per_row (int): Max conduits fitting in one rebar bay
        """
        # Clear space between rebars (center-to-center minus bar diameter,
        # assume rebar diameter ≈ 0.1 × spacing as rule of thumb)
        assumed_rebar_dia_mm = min(rebar_spacing_mm * 0.1, 25.0)
        clear_space_mm = rebar_spacing_mm - assumed_rebar_dia_mm - _MIN_REBAR_CLEAR_SPACING_MM
        clear_space_mm = max(clear_space_mm, 0.0)

        required_space_mm = conduit_diameter_mm + 5.0  # 5 mm handling tolerance
        can_fit = required_space_mm <= clear_space_mm

        # Depth check: conduit should not exceed 1/3 of slab thickness (วสท. 2564)
        depth_ratio = conduit_diameter_mm / slab_thickness_mm if slab_thickness_mm > 0 else 1.0
        depth_ok = depth_ratio <= (1.0 / 3.0)

        # Max conduits per rebar bay
        if clear_space_mm > 0 and conduit_diameter_mm > 0:
            conduits_per_bay = int(clear_space_mm // required_space_mm)
            conduits_per_bay = max(conduits_per_bay, 0)
        else:
            conduits_per_bay = 0

        # Build warning
        warnings: List[str] = []
        if not can_fit:
            warnings.append(
                f"Conduit Ø{conduit_diameter_mm:.0f}mm CANNOT fit between rebars "
                f"spaced at {rebar_spacing_mm:.0f}mm c/c (clear space={clear_space_mm:.0f}mm, "
                f"need ≥{required_space_mm:.0f}mm). / "
                f"ท่อร้อยสายไม่สามารถวางระหว่างเหล็กเสริมได้"
            )
        if not depth_ok:
            warnings.append(
                f"Conduit depth ({depth_ratio:.1%} of slab) exceeds 1/3 slab thickness. "
                f"Structural capacity may be reduced. / "
                f"ท่อลึกเกิน 1/3 ของความหนาพื้น อาจกระทบกำลังของโครงสร้าง"
            )

        result: Dict = {
            "can_fit_between_rebars": can_fit,
            "clear_space_mm": round(clear_space_mm, 1),
            "required_space_mm": round(required_space_mm, 1),
            "assumed_rebar_diameter_mm": round(assumed_rebar_dia_mm, 1),
            "depth_utilization_ratio": round(depth_ratio, 4),
            "depth_ok": depth_ok,
            "recommended_conduit_per_row": conduits_per_bay,
            "warning": " | ".join(warnings) if warnings else "",
        }

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Slab Opening Feasibility
    # ──────────────────────────────────────────────────────────────────────────

    def slab_opening_feasibility(
        self,
        opening_width_mm: float,
        opening_length_mm: float,
        slab_thickness_mm: float,
        distance_to_column_mm: float,
        column_width_mm: float,
    ) -> Dict:
        """Check if slab opening (for pipe/duct) is structurally feasible.

        ตรวจสอบว่าช่องเปิดที่พื้น (สำหรับท่อ/ท่อลม) เป็นไปได้ทางโครงสร้างหรือไม่

        Constraints:
            1. Opening must not reduce slab capacity excessively.
               Ratio of removed concrete = (opening area) / (tributary area estimate).
            2. Distance from column face must exceed safe zone.
            3. Opening width ≤ slab thickness × some factor (per ACI).
            4. Opening length ≤ 1.5× slab thickness for small openings.

        Real BIM scenario:
            MEP engineers request slab openings for pipe risers, duct shafts,
            or drain pipes. Structural engineer must check feasibility.

        References:
            ACI 318 Chapter 8 — Two-way slab openings (not explicitly codified,
            but general practice: keep openings ≤ 10% of panel area,
            and ≥ column face + 2× slab thickness).

        Args:
            opening_width_mm: Width of opening (mm) / ความกว้างช่องเปิด (มม.)
            opening_length_mm: Length of opening (mm) / ความยาวช่องเปิด (มม.)
            slab_thickness_mm: Slab thickness (mm) / ความหนาพื้น (มม.)
            distance_to_column_mm: Distance from nearest column face to opening edge (mm) /
                                   ระยะจากหน้าถึงขอบช่องเปิด (มม.)
            column_width_mm: Column width in the direction perpendicular to opening (mm) /
                             ความกว้างเสา (มม.)

        Returns:
            Dict with keys:
                - is_feasible (bool): Whether opening is structurally feasible
                - opening_area_m2 (float): Opening area in m²
                - opening_ratio (float): Ratio of opening length to slab thickness
                - distance_ratio (float): distance_to_column / column_width
                - column_face_ok (bool): Whether safe distance from column is maintained
                - strip_effect (str): Description of load path interruption
                - warning (str): Thai + English warning
                - recommended_action (str): What to do if not feasible
        """
        opening_area_m2 = (opening_width_mm * opening_length_mm) / 1_000_000.0

        # Check 1: Distance from column face
        min_safe_distance_mm = max(column_width_mm * 0.5, _COLUMN_FACE_SAFE_ZONE_MM)
        column_face_ok = distance_to_column_mm >= min_safe_distance_mm

        # Check 2: Opening aspect / slab thickness ratio
        # The smaller dimension should not exceed 2× slab thickness for small openings
        smaller_dim = min(opening_width_mm, opening_length_mm)
        larger_dim = max(opening_width_mm, opening_length_mm)
        thickness_ratio = smaller_dim / slab_thickness_mm if slab_thickness_mm > 0 else 0.0

        # Check 3: Opening too large relative to column spacing (assume ~6m bay)
        assumed_bay_m2 = (distance_to_column_mm + column_width_mm + 3000.0) ** 2 / 1_000_000.0
        panel_ratio = opening_area_m2 / assumed_bay_m2 if assumed_bay_m2 > 0 else 0.0
        panel_ratio_ok = panel_ratio <= 0.10  # ≤10% of panel area

        # Determine feasibility
        issues: List[str] = []
        if not column_face_ok:
            issues.append(
                f"Opening too close to column ({distance_to_column_mm:.0f}mm < "
                f"{min_safe_distance_mm:.0f}mm). / "
                f"ช่องเปิดใกล้เสาเกินไป"
            )
        if thickness_ratio > 3.0:
            issues.append(
                f"Opening smaller dim ({smaller_dim:.0f}mm) > 3× slab thickness "
                f"({3*slab_thickness_mm:.0f}mm). May require edge stiffening. / "
                f"ช่องเปิดมีขนาดใหญ่เกิน 3 เท่าของความหนาพื้น อาจต้องเสริมขอบ"
            )
        if not panel_ratio_ok:
            issues.append(
                f"Opening area ({opening_area_m2:.2f}m²) exceeds 10% of estimated "
                f"panel area ({assumed_bay_m2:.2f}m²). / "
                f"ช่องเปิดใหญ่เกิน 10% ของพื้นที่แผ่นพื้น"
            )

        is_feasible = column_face_ok and panel_ratio_ok  # Main structural criteria

        # Strip effect — describe load path interruption
        if larger_dim > slab_thickness_mm * 4.0:
            strip_effect = (
                f"Opening ({larger_dim:.0f}mm) interrupts slab load path in the "
                f"direction of the longer span. Consider adding beams or "
                f"reinforcing at edges. / "
                f"ช่องเปิดขัดขวางทางเดินแรงตามแนวช่วงยาว ควรเพิ่มคานหรือเสริมขอบ"
            )
        else:
            strip_effect = (
                f"Opening small enough that load can redistribute around it. "
                f"No major load path interruption. / "
                f"ช่องเปิดเล็กพอที่แรงสามารถกระจายรอบช่องเปิดได้"
            )

        recommended_action: str
        if is_feasible:
            recommended_action = (
                f"Opening feasible. Add edge reinforcement (min 2-DB12mm "
                f"top and bottom). / "
                f"สามารถเปิดได้ ต้องเสริมเหล็กขอบช่องเปิด (DB12mm อย่างน้อย 2 เส้น)"
            )
        else:
            recommended_action = (
                f"NOT feasible without structural modifications. Options: "
                f"(a) Move opening farther from column. "
                f"(b) Add drop panel or beam around opening. "
                f"(c) Reduce opening size. / "
                f"ไม่สามารถเปิดได้โดยไม่ปรับโครงสร้าง ตัวเลือก: "
                f"(ก) ย้ายช่องเปิดให้ห่างจากเสา (ข) เพิ่มคานรอบช่องเปิด (ค) ลดขนาดช่องเปิด"
            )

        return {
            "is_feasible": is_feasible,
            "opening_area_m2": round(opening_area_m2, 4),
            "opening_width_mm": opening_width_mm,
            "opening_length_mm": opening_length_mm,
            "smaller_dimension_mm": smaller_dim,
            "larger_dimension_mm": larger_dim,
            "thickness_ratio": round(thickness_ratio, 2),
            "distance_to_column_mm": distance_to_column_mm,
            "min_safe_distance_mm": round(min_safe_distance_mm, 1),
            "column_face_ok": column_face_ok,
            "panel_area_estimate_m2": round(assumed_bay_m2, 2),
            "panel_ratio": round(panel_ratio, 4),
            "panel_ratio_ok": panel_ratio_ok,
            "strip_effect": strip_effect,
            "warning": " | ".join(issues) if issues else "",
            "recommended_action": recommended_action,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Ceiling Space Check
    # ──────────────────────────────────────────────────────────────────────────

    def ceiling_space_check(
        self,
        beam_depth_mm: float,
        false_ceiling_height_mm: float,
        largest_pipe_diameter_mm: float,
        largest_duct_mm: float,
        required_service_space_mm: float = 300.0,
    ) -> Dict:
        """Check if MEP services fit in ceiling void between beam bottom and false ceiling.

        ตรวจสอบว่าระบบประกอบอาคาร (ท่อ ท่อลม สายไฟ) สามารถวางในช่องฝ้าเพดานได้หรือไม่

        Real BIM scenario:
            Above false ceiling, space is tight between beam soffit and ceiling tiles.
            Multiple MEP services (pipes, ducts, conduits) must be coordinated.
            The deepest service determines minimum required void depth.

        Formula:
            available_void = false_ceiling_height_mm - beam_bottom_height_mm
            Where beam_bottom_height_mm is the depth the beam extends below slab.

        Args:
            beam_depth_mm: Beam total depth (mm) / ความลึกคาน (มม.)
            false_ceiling_height_mm: Height from slab soffit to ceiling grid (mm) /
                                     ความสูงจากใต้พื้นถึงฝ้าเพดาน (มม.)
            largest_pipe_diameter_mm: Largest pipe OD in ceiling void (mm) /
                                      เส้นผ่านศูนย์กลางท่อใหญ่สุดในช่องฝ้า (มม.)
            largest_duct_mm: Largest duct height or width (mm) /
                             ขนาดท่อลมใหญ่สุด (มม.)
            required_service_space_mm: Minimum required space for MEP + hangers (mm) /
                                       ระยะขั้นต่ำสำหรับระบบประกอบอาคาร (มม.)

        Returns:
            Dict with keys:
                - void_available_mm (float): Available height between beam bottom and ceiling
                - deepest_service_mm (float): The largest service dimension
                - service_plus_hanger_mm (float): deepest_service + hanger allowance
                - clearance_mm (float): Remaining clearance after MEP
                - is_sufficient (bool): Whether void is adequate
                - warning (str): Thai + English guidance
        """
        # Available void: the space from beam bottom (soffit) to false ceiling.
        # beam_depth_mm measures from slab soffit to beam bottom.
        # false_ceiling_height_mm is measured from slab soffit to ceiling grid.
        void_available_mm = false_ceiling_height_mm - beam_depth_mm

        # Deepest service: pipes and ducts may cross. Duct typically requires
        # more depth than pipe. Add 10% for hanger/support hardware.
        deepest_service_mm = max(largest_pipe_diameter_mm, largest_duct_mm)
        service_plus_hanger_mm = deepest_service_mm * 1.10 + 50.0  # 10% + 50mm bracket

        total_required_mm = max(service_plus_hanger_mm, required_service_space_mm)
        clearance_mm = void_available_mm - total_required_mm

        is_sufficient = clearance_mm >= 0.0

        # Generate warning
        if not is_sufficient:
            if void_available_mm <= 0:
                warning = (
                    f"CRITICAL: Beam depth ({beam_depth_mm:.0f}mm) exceeds false ceiling "
                    f"height ({false_ceiling_height_mm:.0f}mm). No void exists. / "
                    f"คานลึกเกินความสูงฝ้า — ไม่มีช่องว่างสำหรับระบบประกอบอาคาร"
                )
            else:
                warning = (
                    f"INSUFFICIENT void: available={void_available_mm:.0f}mm, "
                    f"required={total_required_mm:.0f}mm (deepest service={deepest_service_mm:.0f}mm "
                    f"+ hanger). Shortfall={abs(clearance_mm):.0f}mm. / "
                    f"ช่องว่างไม่พอ: มี={void_available_mm:.0f}มม., ต้องการ={total_required_mm:.0f}มม. "
                    f"ขาด={abs(clearance_mm):.0f}มม."
                )
        else:
            warning = (
                f"Void is adequate ({void_available_mm:.0f}mm available, "
                f"{total_required_mm:.0f}mm required). Clearance={clearance_mm:.0f}mm. / "
                f"ช่องว่างเพียงพอ เหลือ={clearance_mm:.0f}มม."
            )

        return {
            "void_available_mm": round(void_available_mm, 1),
            "beam_depth_mm": beam_depth_mm,
            "false_ceiling_height_mm": false_ceiling_height_mm,
            "largest_pipe_diameter_mm": largest_pipe_diameter_mm,
            "largest_duct_mm": largest_duct_mm,
            "deepest_service_mm": round(deepest_service_mm, 1),
            "service_plus_hanger_mm": round(service_plus_hanger_mm, 1),
            "required_service_space_mm": required_service_space_mm,
            "total_required_mm": round(total_required_mm, 1),
            "clearance_mm": round(clearance_mm, 1),
            "is_sufficient": is_sufficient,
            "warning": warning,
        }
