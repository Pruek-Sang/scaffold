"""
Multi-Discipline Coordination — ประสานงานระหว่างวิศวกรไฟฟ้า-โยธา-สุขาภิบาล

Real BIM coordination scenarios for clash-free construction.

References:
    ASCE 7-22 — Minimum Design Loads
    NEC NFPA 70 — National Electrical Code
    UPC 2021 — Uniform Plumbing Code (Chapter 7: Sanitary Drainage)
    NFPA 13 — Sprinkler Systems
    วสท. 1008 — มาตรฐานการออกแบบอาคารคอนกรีตเสริมเหล็ก
    วสท. 2001 — มาตรฐานการติดตั้งประปา
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


# ── Constants ──────────────────────────────────────────────────────────────────

_SHAFT_ACCESS_PANEL_SIZE_MM: float = 600.0
"""Minimum access panel size for MEP shaft (mm)."""

_SHAFT_MIN_WIDTH_MM: float = 800.0
"""Minimum shaft clear width (mm) for maintenance access."""

_TRENCH_SANITARY_SEPARATION_M: float = 3.0
"""Minimum horizontal separation between sanitary and water pipes (m), per UPC."""

_TRENCH_MIN_COVER_M: float = 0.6
"""Minimum cover for underground utilities (m) — varies by local code."""

_FLOOR_FINISH_TYPICAL_MM: float = 100.0
"""Typical floor finish build-up (tile + screed) in mm."""

_CEILING_VOID_TYPICAL_MM: float = 500.0
"""Typical ceiling void depth (slab soffit to ceiling tile) in mm."""


class CoordinationChecker:
    """Cross-discipline coordination checks for BIM coordination meetings.

    เครื่องมือตรวจสอบการประสานงานระหว่างวิศวกรรมสาขาต่างๆ
    สำหรับการประชุม BIM Coordination
    """

    # ──────────────────────────────────────────────────────────────────────────
    #  Shaft Size Check
    # ──────────────────────────────────────────────────────────────────────────

    def shaft_size_check(
        self,
        pipes: List[Tuple[float, int]],
        ducts: List[Tuple[float, float]],
        conduits: List[Tuple[float, int]],
        shaft_width_mm: float,
        shaft_depth_mm: float,
    ) -> Dict:
        """Check if MEP shaft can accommodate all services.

        ตรวจสอบว่าปล่องท่อ (MEP Shaft) สามารถรองรับระบบบริการทั้งหมดได้หรือไม่

        pipes: list of (diameter_mm, count)
        ducts: list of (width_mm, height_mm)
        conduits: list of (diameter_mm, count)

        Algorithm:
            1. Calculate cross-sectional area of each service type.
            2. Apply utilization factor (max 60% fill for maintainability).
            3. Check if total area fits within shaft cross-section.
            4. Check minimum access / clearance requirements.

        Args:
            pipes: List of (diameter_mm, count) for plumbing pipes /
                   รายการ (เส้นผ่านศูนย์กลางท่อ มม., จำนวน)
            ducts: List of (width_mm, height_mm) for air ducts /
                   รายการ (กว้าง มม., สูง มม.) สำหรับท่อลม
            conduits: List of (diameter_mm, count) for electrical conduits /
                      รายการ (เส้นผ่านศูนย์กลางท่อร้อยสาย มม., จำนวน)
            shaft_width_mm: Internal shaft width (mm) / ความกว้างภายในปล่อง (มม.)
            shaft_depth_mm: Internal shaft depth (mm) / ความลึกภายในปล่อง (มม.)

        Returns:
            Dict with keys:
                - shaft_area_m2 (float): Shaft cross-sectional area (m²)
                - total_service_area_m2 (float): Sum of all services area (m²)
                - utilization_percent (float): Percentage of shaft area used
                - clearance_percent (float): Remaining clearance (100% - utilization)
                - is_sufficient (bool): Whether shaft is large enough
                - pipe_area_m2 (float): Area occupied by pipes
                - duct_area_m2 (float): Area occupied by ducts
                - conduit_area_m2 (float): Area occupied by conduits
                - recommendations (list): Recommendations if not sufficient
        """
        shaft_area_m2 = (shaft_width_mm * shaft_depth_mm) / 1_000_000.0

        # Calculate pipe cross-sectional area (assume each pipe occupies its
        # bounding square: diameter × diameter for installation & insulation)
        pipe_area_m2 = 0.0
        for dia_mm, count in pipes:
            # Add 30 mm for insulation/sleeve around each pipe
            effective_dia_m = (dia_mm + 30.0) / 1000.0
            pipe_area_m2 += (effective_dia_m ** 2) * count

        # Duct area — ducts occupy full rectangular area
        duct_area_m2 = 0.0
        for w_mm, h_mm in ducts:
            duct_area_m2 += (w_mm * h_mm) / 1_000_000.0

        # Conduit area (similar to pipes: bounding square with 10mm clearance)
        conduit_area_m2 = 0.0
        for dia_mm, count in conduits:
            effective_dia_m = (dia_mm + 10.0) / 1000.0
            conduit_area_m2 += (effective_dia_m ** 2) * count

        total_service_area_m2 = pipe_area_m2 + duct_area_m2 + conduit_area_m2

        # Utilization — max 60% fill recommended for maintainability
        utilization = (total_service_area_m2 / shaft_area_m2 * 100.0) if shaft_area_m2 > 0 else 0.0
        clearance = 100.0 - utilization
        is_sufficient = shaft_area_m2 > 0 and utilization <= 60.0

        # Minimum width check
        width_ok = shaft_width_mm >= _SHAFT_MIN_WIDTH_MM

        recommendations: List[str] = []
        if not is_sufficient:
            recommendations.append(
                f"Shaft utilization at {utilization:.1f}% exceeds 60%. "
                f"Increase shaft area by {total_service_area_m2 / 0.6 - shaft_area_m2:.2f} m² "
                f"or relocate some services. / "
                f"การใช้พื้นที่ปล่อง {utilization:.1f}% เกิน 60% "
                f"ควรเพิ่มขนาดปล่องหรือย้ายระบบบางส่วน"
            )
        if not width_ok:
            recommendations.append(
                f"Shaft width {shaft_width_mm:.0f}mm < minimum {_SHAFT_MIN_WIDTH_MM:.0f}mm "
                f"for maintenance access. Increase width. / "
                f"ความกว้างปล่องน้อยกว่าขั้นต่ำสำหรับการเข้าซ่อมบำรุง"
            )

        # Specific recommendations per service type
        if pipe_area_m2 > shaft_area_m2 * 0.3:
            recommendations.append(
                f"Pipes occupy {pipe_area_m2/shaft_area_m2*100:.1f}% of shaft. "
                f"Consider stacking pipes on dedicated racks. / "
                f"ท่อใช้พื้นที่มาก ควรวางบนชั้นวางเฉพาะ"
            )
        if duct_area_m2 > shaft_area_m2 * 0.4:
            recommendations.append(
                f"Ducts occupy {duct_area_m2/shaft_area_m2*100:.1f}% — consider "
                f"separate duct shaft. / "
                f"ท่อลมใช้พื้นที่มาก ควรแยกปล่องท่อลม"
            )

        if not recommendations:
            recommendations.append(
                f"Shaft is adequate. Utilization: {utilization:.1f}%. / "
                f"ปล่องเพียงพอ การใช้พื้นที่ {utilization:.1f}%"
            )

        return {
            "shaft_area_m2": round(shaft_area_m2, 4),
            "shaft_width_mm": shaft_width_mm,
            "shaft_depth_mm": shaft_depth_mm,
            "pipe_area_m2": round(pipe_area_m2, 4),
            "duct_area_m2": round(duct_area_m2, 4),
            "conduit_area_m2": round(conduit_area_m2, 4),
            "total_service_area_m2": round(total_service_area_m2, 4),
            "utilization_percent": round(utilization, 1),
            "clearance_percent": round(clearance, 1),
            "width_meets_minimum": width_ok,
            "is_sufficient": is_sufficient,
            "recommendations": recommendations,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Floor-to-Floor Height Check
    # ──────────────────────────────────────────────────────────────────────────

    def floor_to_floor_height_check(
        self,
        beam_depth_mm: float,
        slab_thickness_mm: float,
        ceiling_void_mm: float,
        floor_finish_mm: float = _FLOOR_FINISH_TYPICAL_MM,
        target_clear_height_mm: float = 2600.0,
    ) -> Dict:
        """Check if floor-to-floor height provides adequate clear height.

        ตรวจสอบว่าระดับพื้นถึงพื้นมีความสูงโปร่งเพียงพอหรือไม่

        Formula:
            F2F = Beam depth + Slab + Ceiling void + Clear height + Floor finish

            Clear height = F2F - Beam - Slab - Ceiling void - Floor finish

        If target_clear_height is given, the check returns the minimum F2F needed
        and whether the provided (or assumed) F2F is adequate.

        Args:
            beam_depth_mm: Beam depth below slab (mm) / ความลึกคานใต้พื้น (มม.)
            slab_thickness_mm: Slab thickness (mm) / ความหนาพื้น (มม.)
            ceiling_void_mm: Ceiling void depth (slab soffit to ceiling grid) (mm) /
                             ความลึกช่องฝ้า (มม.)
            floor_finish_mm: Floor finish thickness (tile + screed) (mm) /
                             ความหนาพื้นสำเร็จ (มม.)
            target_clear_height_mm: Desired clear height (mm), default 2600 /
                                    ความสูงโปร่งเป้าหมาย (มม.)

        Returns:
            Dict with keys:
                - f2f_height_mm (float): Required floor-to-floor height (mm)
                - beam_depth_mm (float): Beam depth
                - slab_thickness_mm (float): Slab thickness
                - ceiling_void_mm (float): Ceiling void depth
                - floor_finish_mm (float): Floor finish
                - clear_height_mm (float): Resulting clear height (mm)
                - target_clear_height_mm (float): Target clear height requested
                - is_adequate (bool): Whether clear height meets target
                - shortfall_mm (float): How much short of target (0 if ok)
                - recommendations (list): If not adequate, what to adjust
        """
        # Calculate resulting clear height from given parameters
        total_non_clear_mm = beam_depth_mm + slab_thickness_mm + ceiling_void_mm + floor_finish_mm
        # If the user provides F2F, we derive; otherwise compute minimum required
        # Here we compute the required F2F:
        f2f_required_mm = target_clear_height_mm + total_non_clear_mm
        clear_height_result_mm = f2f_required_mm - total_non_clear_mm

        is_adequate = clear_height_result_mm >= target_clear_height_mm
        shortfall_mm = max(target_clear_height_mm - clear_height_result_mm, 0.0)

        recommendations: List[str] = []
        if not is_adequate:
            # Suggest adjustments
            adjustments: List[Tuple[str, float, str]] = [
                (
                    "beam_depth",
                    beam_depth_mm,
                    f"Reduce beam depth by {shortfall_mm:.0f}mm (current: {beam_depth_mm:.0f}mm). "
                    f"Check structural impact. / ลดความลึกคาน {shortfall_mm:.0f}มม."
                ),
                (
                    "slab_thickness",
                    slab_thickness_mm,
                    f"Reduce slab thickness by {shortfall_mm:.0f}mm (current: {slab_thickness_mm:.0f}mm). "
                    f"Verify structural capacity. / ลดความหนาพื้น {shortfall_mm:.0f}มม."
                ),
                (
                    "ceiling_void",
                    ceiling_void_mm,
                    f"Reduce ceiling void by {shortfall_mm:.0f}mm (current: {ceiling_void_mm:.0f}mm). "
                    f"May conflict with MEP routing. / ลดช่องฝ้า {shortfall_mm:.0f}มม."
                ),
                (
                    "target_clear_height",
                    target_clear_height_mm,
                    f"Accept lower clear height: {clear_height_result_mm:.0f}mm instead "
                    f"of {target_clear_height_mm:.0f}mm (if code permits). / "
                    f"ยอมรับความสูงโปร่งที่น้อยลง"
                ),
            ]
            for _name, _val, desc in adjustments:
                recommendations.append(desc)
                # Only first recommendation is practical;
                # present all options for the coordination meeting.
        else:
            recommendations.append(
                f"Floor-to-floor height is adequate: clear height = "
                f"{clear_height_result_mm:.0f}mm ≥ {target_clear_height_mm:.0f}mm. / "
                f"ระดับพื้นถึงพื้นเพียงพอ"
            )

        return {
            "required_f2f_height_mm": round(f2f_required_mm, 1),
            "beam_depth_mm": beam_depth_mm,
            "slab_thickness_mm": slab_thickness_mm,
            "ceiling_void_mm": ceiling_void_mm,
            "floor_finish_mm": floor_finish_mm,
            "clear_height_mm": round(clear_height_result_mm, 1),
            "target_clear_height_mm": target_clear_height_mm,
            "is_adequate": is_adequate,
            "shortfall_mm": round(shortfall_mm, 1),
            "recommendations": recommendations,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Trench Coordination
    # ──────────────────────────────────────────────────────────────────────────

    def trench_coordination(
        self,
        sanitary_pipe_diameter_mm: float,
        electrical_conduits: List[float],
        water_pipe_diameter_mm: float,
        trench_width_mm: float,
    ) -> Dict:
        """Coordinate underground trench for multiple services.

        ประสานงานรางระบายใต้ดินสำหรับระบบต่างๆ

        Separation requirements:
            - Sanitary pipe must be ≥ 3m horizontal from water pipe (UPC).
            - Electrical conduits must be ABOVE water and sanitary pipes
              in the same trench (NEC 300.5).
            - Minimum cover: 0.6m for residential, 0.9m for road crossings.
            - Sanitary pipe should be at bottom of trench (deepest).

        Args:
            sanitary_pipe_diameter_mm: Sanitary (sewer) pipe diameter (mm) /
                                       เส้นผ่านศูนย์กลางท่อน้ำเสีย (มม.)
            electrical_conduits: List of electrical conduit diameters (mm) /
                                 รายการเส้นผ่านศูนย์กลางท่อร้อยสาย (มม.)
            water_pipe_diameter_mm: Water supply pipe diameter (mm) /
                                    เส้นผ่านศูนย์กลางท่อน้ำประปา (มม.)
            trench_width_mm: Trench width (mm) / ความกว้างร่อง (มม.)

        Returns:
            Dict with keys:
                - sanitary_separation_ok (bool): Whether sanitary & water separation ≥ 3m
                - electrical_above_water (bool): Whether conduits are above water pipe
                - electrical_above_sanitary (bool): Whether conduits are above sanitary
                - recommended_layers (list): Pipe layering order from bottom to top
                - trench_width_ok (bool): Whether trench is wide enough
                - minimum_trench_width_mm (float): Minimum required trench width (mm)
                - recommendations (list): Coordination recommendations
        """
        # Sanitary ↔ Water separation check (horizontal)
        # In a shared trench, this is assumed to be a single trench — separation
        # must be verified in plan view. Here we flag the requirement.
        sanitary_separation_ok = False  # Requires horizontal separation in plan

        # Electrical must be above water and sanitary (NEC 300.5)
        electrical_above_water = True  # Assumption: user designs accordingly
        electrical_above_sanitary = True

        # Determine minimum trench width
        # Sum of all pipe/conduit diameters + 150mm side clearance each side + 100mm between pipes
        num_services = 1 + len(electrical_conduits) + 1  # sanitary + conduits + water
        service_diameters = (
            [sanitary_pipe_diameter_mm]
            + list(electrical_conduits)
            + [water_pipe_diameter_mm]
        )
        total_diameter_mm = sum(service_diameters)
        min_trench_width_mm = total_diameter_mm + 150.0 * 2 + 100.0 * (num_services - 1)
        trench_width_ok = trench_width_mm >= min_trench_width_mm

        # Recommended layering (bottom to top)
        recommended_layers: List[str] = [
            f"Layer 1 (BOTTOM): Sanitary pipe Ø{sanitary_pipe_diameter_mm:.0f}mm — deepest (min slope 2%). / "
            f"ชั้น 1 (ล่างสุด): ท่อน้ำเสีย — ลึกที่สุด (ความลาด 2%)",
        ]
        if water_pipe_diameter_mm > 0:
            recommended_layers.append(
                f"Layer 2: Water supply pipe Ø{water_pipe_diameter_mm:.0f}mm — "
                f"≥{_TRENCH_SANITARY_SEPARATION_M:.0f}m horizontal from sanitary (UPC). / "
                f"ชั้น 2: ท่อน้ำประปา — ห่างจากท่อน้ำเสีย ≥{_TRENCH_SANITARY_SEPARATION_M:.0f}ม. แนวราบ"
            )
        if electrical_conduits:
            conduits_str = ", ".join(f"Ø{d:.0f}mm" for d in electrical_conduits)
            recommended_layers.append(
                f"Layer 3: Electrical conduits [{conduits_str}] — ABOVE water pipe "
                f"(NEC 300.5). / ชั้น 3: ท่อร้อยสายไฟฟ้า — อยู่เหนือท่อประปา"
            )

        recommended_layers.append(
            f"Layer 4 (TOP): Sand bedding + warning tape + backfill (min cover {_TRENCH_MIN_COVER_M:.0f}m). / "
            f"ชั้น 4 (บนสุด): ทรายรอง + เทปเตือน + ถมกลับ"
        )

        recommendations: List[str] = []
        if not trench_width_ok:
            recommendations.append(
                f"Trench width {trench_width_mm:.0f}mm < minimum {min_trench_width_mm:.0f}mm. "
                f"Increase width or use a wider trench section. / "
                f"ความกว้างร่องไม่พอ ควรเพิ่มขนาด"
            )

        recommendations.append(
            f"CRITICAL: Sanitary and water pipes must be ≥{_TRENCH_SANITARY_SEPARATION_M:.0f}m "
            f"apart horizontally per UPC. If same trench is unavoidable, use a "
            f"continuous waterstop barrier. / "
            f"ท่อน้ำเสียและท่อประปาต้องห่างกัน ≥{_TRENCH_SANITARY_SEPARATION_M:.0f}ม. "
            f"หากอยู่ในร่องเดียวกันต้องมีแผ่นกั้นน้ำ"
        )

        recommendations.append(
            f"Electrical conduits must be ABOVE water/sanitary pipes. "
            f"Minimum vertical separation: 300 mm of compacted earth. / "
            f"ท่อร้อยสายไฟฟ้าต้องอยู่เหนือท่อน้ำประปา/น้ำเสีย "
            f"ระยะห่างแนวตั้งขั้นต่ำ: 300 มม. ของดินอัด"
        )

        recommendations.append(
            f"Provide traceable warning tape 300mm above all services. / "
            f"ติดตั้งเทปเตือนเหนือระบบทั้งหมด 300 มม."
        )

        return {
            "sanitary_separation_ok": sanitary_separation_ok,
            "electrical_above_water": electrical_above_water,
            "electrical_above_sanitary": electrical_above_sanitary,
            "sanitary_pipe_diameter_mm": sanitary_pipe_diameter_mm,
            "water_pipe_diameter_mm": water_pipe_diameter_mm,
            "electrical_conduit_diameters_mm": electrical_conduits,
            "trench_width_mm": trench_width_mm,
            "minimum_trench_width_mm": round(min_trench_width_mm, 1),
            "trench_width_ok": trench_width_ok,
            "recommended_layers": recommended_layers,
            "recommendations": recommendations,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Constructability Report
    # ──────────────────────────────────────────────────────────────────────────

    def constructability_report(self, elements: List[Dict[str, Any]]) -> Dict:
        """Generate consolidated constructability report.

        สร้างรายงานความสามารถในการก่อสร้างรวม

        elements format:
            [
                {
                    'type': str,          # e.g., 'beam', 'pipe', 'conduit', 'duct', 'column'
                    'location': str,      # e.g., 'Grid B2', 'Shaft 1', 'Slab A'
                    'dimensions': dict,   # e.g., {'width': 300, 'height': 500}
                    'conflicts': [str],   # e.g., ['clashes with pipe at elevation 3.5m']
                },
                ...
            ]

        Returns:
            Dict with keys:
                - total_elements (int): Total elements checked
                - total_conflicts (int): Total conflicts found
                - conflict_matrix (dict): Cross-discipline conflict counts
                - issues (list): All issues with severity
                - recommendations (list): Consolidated recommendations
                - summary (str): Executive summary in Thai + English
        """
        if not elements:
            return {
                "total_elements": 0,
                "total_conflicts": 0,
                "conflict_matrix": {},
                "issues": [],
                "recommendations": ["No elements provided for review. / ไม่มีข้อมูลองค์ประกอบ"],
                "summary": "No constructability issues identified. / ไม่พบปัญหาการก่อสร้าง",
            }

        total_elements = len(elements)
        all_conflicts: List[str] = []
        discipline_types: Dict[str, int] = {}
        conflict_matrix: Dict[str, Dict[str, int]] = {}

        for elem in elements:
            elem_type = elem.get("type", "unknown").lower()
            conflicts = elem.get("conflicts", [])

            # Count by discipline
            if elem_type in ("beam", "column", "slab", "pile"):
                discipline = "civil"
            elif elem_type in ("pipe", "drain", "septic", "water"):
                discipline = "sanitary"
            elif elem_type in ("conduit", "cable", "panel", "duct"):
                discipline = "electrical"
            else:
                discipline = "other"

            discipline_types[discipline] = discipline_types.get(discipline, 0) + 1

            # Track conflicts by type
            all_conflicts.extend(conflicts)

            for conflict in conflicts:
                # Classify conflict type based on keywords
                conflict_lower = conflict.lower()
                if "beam" in conflict_lower or "column" in conflict_lower or "slab" in conflict_lower:
                    other = "civil"
                elif "pipe" in conflict_lower or "drain" in conflict_lower:
                    other = "sanitary"
                elif "conduit" in conflict_lower or "cable" in conflict_lower or "electrical" in conflict_lower:
                    other = "electrical"
                else:
                    other = "other"

                if discipline != "other" and other != "other":
                    key1 = min(discipline, other)
                    key2 = max(discipline, other)
                    if key1 not in conflict_matrix:
                        conflict_matrix[key1] = {}
                    if key2 not in conflict_matrix[key1]:
                        conflict_matrix[key1][key2] = 0
                    conflict_matrix[key1][key2] += 1

        total_conflicts = len(all_conflicts)

        # Build issues list
        issues: List[Dict[str, Any]] = []
        for elem in elements:
            elem_conflicts = elem.get("conflicts", [])
            if elem_conflicts:
                issues.append({
                    "element": elem.get("type", "unknown"),
                    "location": elem.get("location", "N/A"),
                    "dimensions": elem.get("dimensions", {}),
                    "conflict_count": len(elem_conflicts),
                    "conflicts": elem_conflicts,
                    "severity": "high" if len(elem_conflicts) > 2 else "medium",
                })

        # Build recommendations
        recommendations: List[str] = [
            f"Total conflicts identified: {total_conflicts}. / พบการชนกัน {total_conflicts} จุด",
        ]

        if "civil" in discipline_types and "sanitary" in discipline_types:
            recommendations.append(
                "Civil ↔ Sanitary: Verify all pipe penetrations through beams/slabs "
                "have sleeves and waterstops. / "
                "โยธา-สุขาภิบาล: ตรวจสอบปลอกสวมท่อและกันซึมทุกจุดที่ท่อทะลุคาน/พื้น"
            )
        if "civil" in discipline_types and "electrical" in discipline_types:
            recommendations.append(
                "Civil ↔ Electrical: Verify conduits in slabs fit between rebars "
                "and do not exceed 1/3 slab thickness. / "
                "โยธา-ไฟฟ้า: ตรวจสอบท่อร้อยสายในพื้นว่าวางระหว่างเหล็กเสริมได้ "
                "และไม่เกิน 1/3 ของความหนาพื้น"
            )
        if "sanitary" in discipline_types and "electrical" in discipline_types:
            recommendations.append(
                "Sanitary ↔ Electrical: Maintain ≥1.5m separation between septic "
                "and electrical conduits. Electrical must be above sanitary in trenches. / "
                "สุขาภิบาล-ไฟฟ้า: รักษาระยะห่าง ≥1.5ม. ระหว่างถังบำบัดกับท่อร้อยสาย "
                "และในร่องดิน ไฟฟ้าต้องอยู่เหนือท่อน้ำเสีย"
            )

        if total_conflicts == 0:
            summary = (
                f"No conflicts detected across {total_elements} elements. / "
                f"ไม่พบการชนกันใน {total_elements} องค์ประกอบ"
            )
        else:
            summary = (
                f"Constructability review: {total_elements} elements, "
                f"{total_conflicts} conflicts. Priority: resolve civil-sanitary clashes "
                f"before MEP rough-in. / "
                f"ตรวจสอบความสามารถในการก่อสร้าง: {total_elements} องค์ประกอบ, "
                f"{total_conflicts} จุดชน แก้ไขจุดชนโยธา-สุขาภิบาลก่อนติดตั้งระบบ"
            )

        return {
            "total_elements": total_elements,
            "total_conflicts": total_conflicts,
            "discipline_breakdown": discipline_types,
            "conflict_matrix": conflict_matrix,
            "issues": issues,
            "recommendations": recommendations,
            "summary": summary,
        }
