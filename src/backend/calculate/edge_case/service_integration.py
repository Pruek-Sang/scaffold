"""
Service Integration — การรวมระบบบริการอาคาร
Real BIM scenario: Electrical panel room + pump room + septic proximity

References:
    NEC NFPA 70 Article 110 — Electrical installations clearance
    วสท. 2564 หมวด 5 — อุปกรณ์ป้องกัน, หมวด 7 — ห้องไฟฟ้า
    MEA/PEA — การไฟฟ้านครหลวง/การไฟฟ้าส่วนภูมิภาค — ข้อกำหนดห้องหม้อแปลง
    UPC 2021 — Plumbing fixture clearance
    วสท. 2001 — มาตรฐานระบบประปา
    Thai Building Code — Septic tank setback requirements
    มอก. 136 — Septic tank standards
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from ..core.breaker_selector import BreakerSelector
from ..core.wire_sizer import WireSizer
from ..models.contracts import BreakerType, ConductorMaterial


# ── Constants ──────────────────────────────────────────────────────────────────

# Electrical room minimum clearances (per NEC 110.26 / วสท. 2564)
_ELECTRICAL_ROOM_CLEARANCE_MM: float = 900.0
"""Working space in front of panel — minimum 900 mm (NEC 110.26)."""

_ELECTRICAL_ROOM_CEILING_HEIGHT_MM: float = 2000.0
"""Minimum ceiling height for non-dwelling electrical rooms — 2000 mm (NEC 110.26)."""

_VENTILATION_REQUIRED_PER_KVA: float = 0.1
"""Minimum ventilation area in m² per kVA of panel capacity."""

_PANEL_DEPTH_DEFAULT_MM: float = 250.0
"""Typical panel/switchboard depth (mm)."""

# Pump room requirements
_PUMP_ROOM_WORKING_CLEARANCE_MM: float = 1000.0
"""Minimum working clearance around pumps (mm)."""

_PIPE_ROUTING_ALLOWANCE_MM: float = 300.0
"""Additional space for pipe routing around pump (mm)."""

_PUMP_ROOM_DRAINAGE_SLOPE: float = 0.02
"""Minimum floor slope (2%) for drainage in pump room."""

# Septic setback distances (Thai Building Code)
_SEPTIC_SETBACK_FROM_BUILDING_M: Tuple[float, float] = (2.0, 5.0)
"""Setback from building: minimum 2m, recommended 5m."""

_SEPTIC_SETBACK_FROM_WATER_SOURCE_M: float = 30.0
"""Minimum setback from water source (well, borehole) — 30m."""

_SEPTIC_SETBACK_FROM_PROPERTY_M: float = 2.0
"""Minimum setback from property line — 2m."""

_SEPTIC_SETBACK_FROM_ELECTRICAL_M: float = 1.5
"""Minimum distance from septic tank to electrical conduits/cables — 1.5m."""

# MAX sprinkler spacing (NFPA 13 light hazard)
_MAX_SPRINKLER_SPACING_MM: float = 4600.0

# Water supply electrical load demand factor
_PUMP_DEMAND_FACTOR: float = 0.8
"""Demand factor for multiple pumps (per NEC 220)."""


class ServiceIntegrator:
    """Integrate electrical, plumbing, and structural requirements for service areas.

    เครื่องมือรวมข้อกำหนดระบบไฟฟ้า ประปา และโครงสร้าง สำหรับพื้นที่บริการอาคาร
    ใช้ในการออกแบบห้องไฟฟ้า ห้องปั๊ม และตรวจสอบระยะถอยร่นถังบำบัดน้ำเสีย
    """

    # ──────────────────────────────────────────────────────────────────────────
    #  Electrical Room Requirements
    # ──────────────────────────────────────────────────────────────────────────

    def electrical_room_requirements(
        self,
        panel_rating_kVA: float,
        is_main: bool = True,
    ) -> Dict:
        """Calculate minimum room size, ventilation, and structural requirements.

        คำนวณขนาดห้องไฟฟ้าขั้นต่ำ การระบายอากาศ และข้อกำหนดโครงสร้าง
        ตามมาตรฐาน MEA/PEA และ NEC 110.26

        Args:
            panel_rating_kVA: Total panel capacity (kVA) / พิกัดรวมตู้ไฟฟ้า (kVA)
            is_main: True if this is the main switchboard room /
                     เป็นห้องไฟฟ้าหลักหรือไม่

        Returns:
            Dict with keys:
                - room_width_m (float): Recommended minimum room width (m)
                - room_length_m (float): Recommended minimum room length (m)
                - room_area_m2 (float): Minimum room area (m²)
                - ceiling_height_mm (float): Minimum ceiling height (mm)
                - working_space_front_mm (float): Clearance in front of panel (mm)
                - working_space_rear_mm (float): Clearance behind panel (mm, if applicable)
                - ventilation_area_m2 (float): Required ventilation opening (m²)
                - floor_load_capacity_kPa (float): Recommended floor load rating (kPa)
                - door_width_mm (float): Minimum door width for equipment access (mm)
                - fire_rating_hr (float): Required fire resistance rating (hours)
                - requirements (list): List of all requirements in Thai + English
        """
        # Room dimensions based on panel rating
        # Minimum width: panel depth + front clearance + rear access (if main)
        panel_depth_m = _PANEL_DEPTH_DEFAULT_MM / 1000.0
        front_clearance_m = _ELECTRICAL_ROOM_CLEARANCE_MM / 1000.0

        if is_main:
            rear_clearance_m = 0.6  # 600 mm rear access for main switchboard
            extra_side_space_m = 0.5  # 500 mm each side for cable entry
        else:
            rear_clearance_m = 0.0
            extra_side_space_m = 0.3

        # Room width: accommodate panel width + side clearances + door swing
        # Panel width estimate: ~600 mm per 100 kVA, minimum 600 mm
        estimated_panel_width_m = max(panel_depth_m, panel_rating_kVA * 6.0 / 1000.0)
        room_width_m = estimated_panel_width_m + extra_side_space_m * 2 + front_clearance_m

        # Room length: panel depth + working space front + rear
        room_length_m = panel_depth_m + front_clearance_m + rear_clearance_m + 0.3
        room_area_m2 = room_width_m * room_length_m

        # Minimum room area (MEA/PEA)
        min_area_m2 = 4.0 if is_main else 2.0
        room_area_m2 = max(room_area_m2, min_area_m2)

        # Ceiling height
        ceiling_height_mm = max(_ELECTRICAL_ROOM_CEILING_HEIGHT_MM, 2400.0)

        # Ventilation — NEC / วสท. 2564 requires natural or mechanical ventilation
        ventilation_area_m2 = max(panel_rating_kVA * _VENTILATION_REQUIRED_PER_KVA, 0.1)

        # Floor load — electrical rooms typically require 5-7.5 kPa
        floor_load_capacity_kPa = 5.0 + (panel_rating_kVA * 0.01)
        floor_load_capacity_kPa = min(floor_load_capacity_kPa, 10.0)

        # Door width for equipment access
        if is_main:
            door_width_mm = max(1000.0, estimated_panel_width_m * 1000.0 * 0.8)
        else:
            door_width_mm = 900.0  # Standard door for sub-panels

        # Fire rating
        fire_rating_hr = 2.0 if is_main else 1.0

        # Compile requirements list
        requirements: List[str] = [
            f"Minimum room area {room_area_m2:.1f} m² ({room_width_m:.1f}m × {room_length_m:.1f}m). / "
            f"พื้นที่ห้องขั้นต่ำ {room_area_m2:.1f} ตร.ม.",
            f"Working space in front of panel: {front_clearance_m*1000:.0f} mm per NEC 110.26. / "
            f"พื้นที่ทำงานหน้าตู้: {front_clearance_m*1000:.0f} มม.",
            f"Ceiling height: ≥{ceiling_height_mm:.0f} mm. / ความสูงฝ้า: ≥{ceiling_height_mm:.0f} มม.",
            f"Ventilation: min {ventilation_area_m2:.2f} m² opening (natural or mechanical). / "
            f"ช่องระบายอากาศ: อย่างน้อย {ventilation_area_m2:.2f} ตร.ม.",
            f"Floor load rating: min {floor_load_capacity_kPa:.1f} kPa. / "
            f"กำลังรับน้ำหนักพื้น: อย่างน้อย {floor_load_capacity_kPa:.1f} kPa",
            f"Door width: min {door_width_mm:.0f} mm. / ความกว้างประตู: อย่างน้อย {door_width_mm:.0f} มม.",
            f"Fire resistance: {fire_rating_hr:.0f}-hour rated construction. / "
            f"โครงสร้างทนไฟ: {fire_rating_hr:.0f} ชั่วโมง",
            f"Dedicated electrical room — NO water/sanitary pipes passing through. / "
            f"ห้ามวางท่อประปาหรือท่อน้ำเสียผ่านห้องไฟฟ้า",
        ]

        if is_main:
            requirements.append(
                f"Transformer clearance: min 300 mm from walls. / "
                f"ระยะห่างหม้อแปลงจากผนัง: อย่างน้อย 300 มม."
            )

        return {
            "room_width_m": round(room_width_m, 2),
            "room_length_m": round(room_length_m, 2),
            "room_area_m2": round(room_area_m2, 2),
            "ceiling_height_mm": ceiling_height_mm,
            "working_space_front_mm": _ELECTRICAL_ROOM_CLEARANCE_MM,
            "working_space_rear_mm": round(rear_clearance_m * 1000.0, 1),
            "ventilation_area_m2": round(ventilation_area_m2, 3),
            "floor_load_capacity_kPa": round(floor_load_capacity_kPa, 2),
            "door_width_mm": round(door_width_mm, 1),
            "fire_rating_hr": fire_rating_hr,
            "panel_rating_kVA": panel_rating_kVA,
            "is_main": is_main,
            "requirements": requirements,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Pump Room Layout
    # ──────────────────────────────────────────────────────────────────────────

    def pump_room_layout(
        self,
        pumps: List[Dict[str, Any]],
        pipe_diameters_mm: List[float],
    ) -> Dict:
        """Calculate minimum pump room dimensions based on equipment footprint.

        คำนวณขนาดห้องปั๊มขั้นต่ำตามพื้นที่อุปกรณ์

        Includes:
            - Working clearance around each pump (1m minimum)
            - Pipe routing space
            - Drainage slope (2%)
            - Access pathway

        Args:
            pumps: List of pump dicts with keys:
                   {'name': str, 'length_mm': float, 'width_mm': float}
                   (footprint dimensions)
            pipe_diameters_mm: List of pipe diameters in this room (mm) /
                               รายการเส้นผ่านศูนย์กลางท่อในห้อง (มม.)

        Returns:
            Dict with keys:
                - room_width_m (float): Recommended minimum room width (m)
                - room_length_m (float): Recommended minimum room length (m)
                - room_area_m2 (float): Minimum room area (m²)
                - pump_footprint_m2 (float): Sum of pump footprints (m²)
                - circulation_area_m2 (float): Working clearance area (m²)
                - pipe_routing_area_m2 (float): Space for pipe routing (m²)
                - ceiling_height_mm (float): Recommended ceiling height (mm)
                - floor_slope (float): Drainage slope (mm/m)
                - sump_pit_required (bool): Whether sump pit is needed
                - requirements (list): Detailed requirements list
        """
        if not pumps:
            return {
                "room_width_m": 2.0,
                "room_length_m": 2.0,
                "room_area_m2": 4.0,
                "pump_footprint_m2": 0.0,
                "circulation_area_m2": 0.0,
                "pipe_routing_area_m2": 0.0,
                "ceiling_height_mm": 2400.0,
                "floor_slope": _PUMP_ROOM_DRAINAGE_SLOPE,
                "sump_pit_required": False,
                "requirements": [
                    "Minimum 4 m² for pump room. / พื้นที่ห้องปั๊มขั้นต่ำ 4 ตร.ม."
                ],
            }

        # Calculate pump footprints
        total_pump_footprint_m2 = 0.0
        max_pump_length_m = 0.0
        max_pump_width_m = 0.0
        num_pumps = len(pumps)

        for p in pumps:
            len_m = p.get("length_mm", 500.0) / 1000.0
            wid_m = p.get("width_mm", 400.0) / 1000.0
            total_pump_footprint_m2 += len_m * wid_m
            max_pump_length_m = max(max_pump_length_m, len_m)
            max_pump_width_m = max(max_pump_width_m, wid_m)

        # Circulation area: each pump needs 1m clearance on 3 sides
        circulation_per_pump_m2 = _PUMP_ROOM_WORKING_CLEARANCE_MM / 1000.0 * (
            max_pump_length_m + max_pump_width_m
        )
        total_circulation_m2 = circulation_per_pump_m2 * num_pumps

        # Pipe routing: large pipes need more space
        if pipe_diameters_mm:
            max_pipe_dia_m = max(pipe_diameters_mm) / 1000.0
            pipe_routing_m2 = max_pipe_dia_m * num_pumps * 2.0 + 0.5
        else:
            pipe_routing_m2 = 1.0

        # Room dimensions: arrange pumps in a row
        # Width = max pump length + 2 × clearance + pipe routing
        room_width_m = max_pump_length_m + 2 * (_PUMP_ROOM_WORKING_CLEARANCE_MM / 1000.0) + 0.5
        room_length_m = (max_pump_width_m + (_PUMP_ROOM_WORKING_CLEARANCE_MM / 1000.0)) * num_pumps + 0.5
        room_area_m2 = room_width_m * room_length_m

        # Minimum room area
        min_area_m2 = 4.0
        room_area_m2 = max(room_area_m2, min_area_m2)

        # Recalculate width/length to meet minimum
        if room_area_m2 == min_area_m2 and num_pumps == 1:
            room_width_m = 2.0
            room_length_m = 2.0
        elif room_width_m * room_length_m < min_area_m2:
            factor = math.sqrt(min_area_m2 / (room_width_m * room_length_m))
            room_width_m *= factor
            room_length_m *= factor

        # Sump pit needed if pumps are below drain level
        sump_pit_required = num_pumps > 1 or max_pipe_dia_m > 0.1 if pipe_diameters_mm else True

        requirements: List[str] = [
            f"Room area: {room_area_m2:.1f} m² ({room_width_m:.1f}m × {room_length_m:.1f}m). / "
            f"พื้นที่ห้อง: {room_area_m2:.1f} ตร.ม.",
            f"Working clearance: ≥{_PUMP_ROOM_WORKING_CLEARANCE_MM:.0f} mm around each pump. / "
            f"พื้นที่ทำงานรอบปั๊ม: ≥{_PUMP_ROOM_WORKING_CLEARANCE_MM:.0f} มม.",
            f"Floor slope: {_PUMP_ROOM_DRAINAGE_SLOPE*100:.0f}% (≥2%) for drainage. / "
            f"ความลาดเอียงพื้น: {_PUMP_ROOM_DRAINAGE_SLOPE*100:.0f}% เพื่อการระบายน้ำ",
            f"Ceiling height: ≥2400 mm (for pump maintenance). / "
            f"ความสูงฝ้า: ≥2400 มม. (เพื่อการซ่อมบำรุง)",
            f"{'Sump pit required for drainage. / ต้องมีบ่อพักน้ำ' if sump_pit_required else 'Floor drain direct to sewer. / ระบายน้ำลงท่อโดยตรง'}",
            f"Provide vibration isolation pads under all pumps. / "
            f"ติดตั้งแผ่นกันสะเทือนใต้ปั๊มทุกตัว",
        ]

        return {
            "room_width_m": round(room_width_m, 2),
            "room_length_m": round(room_length_m, 2),
            "room_area_m2": round(room_area_m2, 2),
            "pump_footprint_m2": round(total_pump_footprint_m2, 3),
            "circulation_area_m2": round(total_circulation_m2, 3),
            "pipe_routing_area_m2": round(pipe_routing_m2, 3),
            "ceiling_height_mm": 2400,
            "floor_slope": _PUMP_ROOM_DRAINAGE_SLOPE,
            "sump_pit_required": sump_pit_required,
            "num_pumps": num_pumps,
            "requirements": requirements,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Septic Tank Setback
    # ──────────────────────────────────────────────────────────────────────────

    def septic_tank_setback(self, tank_volume_L: float) -> Dict:
        """Calculate minimum setback distances for septic tank per Thai Building Code.

        คำนวณระยะถอยร่นขั้นต่ำของถังบำบัดน้ำเสียตามกฎหมายอาคารไทย

        Setback rules:
            - From building:    2-5m (2m minimum, 5m recommended)
            - From water source: 30m minimum (well, borehole)
            - From property line: 2m minimum
            - From electrical conduits/cables: 1.5m minimum
            - From trees:        3m minimum (root protection)

        Args:
            tank_volume_L: Septic tank volume (L) / ปริมาตรถังบำบัด (ลิตร)

        Returns:
            Dict with keys:
                - from_building_m (tuple): (minimum, recommended) meters
                - from_water_source_m (float): Minimum from well/borehole (m)
                - from_property_line_m (float): Minimum from property boundary (m)
                - from_electrical_conduit_m (float): Minimum from electrical (m)
                - from_trees_m (float): Minimum from trees (m)
                - clearance_status (str): 'meets_code' or 'check_local'
                - notes (list): Installation notes in Thai + English
        """
        # Determine setback based on tank size
        # Larger tanks need larger setbacks
        if tank_volume_L > 5000:
            building_setback_multiplier = 1.5
            tank_note = (
                f"Large tank ({tank_volume_L:.0f}L): increase setbacks by 50%. / "
                f"ถังใหญ่: เพิ่มระยะถอยร่น 50%"
            )
        elif tank_volume_L > 2000:
            building_setback_multiplier = 1.2
            tank_note = (
                f"Medium tank ({tank_volume_L:.0f}L): standard setbacks apply. / "
                f"ถังขนาดกลาง: ใช้ระยะมาตรฐาน"
            )
        else:
            building_setback_multiplier = 1.0
            tank_note = (
                f"Small tank ({tank_volume_L:.0f}L): minimum setbacks apply. / "
                f"ถังขนาดเล็ก: ใช้ระยะขั้นต่ำ"
            )

        from_building_min = _SEPTIC_SETBACK_FROM_BUILDING_M[0] * building_setback_multiplier
        from_building_rec = _SEPTIC_SETBACK_FROM_BUILDING_M[1] * building_setback_multiplier

        # Determine clearance status
        clearance_status: str
        if building_setback_multiplier > 1.2:
            clearance_status = (
                f"Large tank — verify with local building department for "
                f"additional requirements. / "
                f"ถังขนาดใหญ่ — ตรวจสอบกับสำนักงานท้องถิ่น"
            )
        else:
            clearance_status = (
                f"Standard setbacks meet Thai Building Code. / "
                f"ระยะถอยร่นมาตรฐานตามกฎหมายอาคาร"
            )

        notes: List[str] = [
            f"From building: min {from_building_min:.1f}m, recommended {from_building_rec:.1f}m. / "
            f"จากตัวอาคาร: อย่างน้อย {from_building_min:.1f}ม. แนะนำ {from_building_rec:.1f}ม.",
            f"From water source (well/borehole): ≥{_SEPTIC_SETBACK_FROM_WATER_SOURCE_M:.0f}m. / "
            f"จากแหล่งน้ำ (บ่อน้ำ): ≥{_SEPTIC_SETBACK_FROM_WATER_SOURCE_M:.0f}ม.",
            f"From property line: ≥{_SEPTIC_SETBACK_FROM_PROPERTY_M:.0f}m. / "
            f"จากแนวที่ดิน: ≥{_SEPTIC_SETBACK_FROM_PROPERTY_M:.0f}ม.",
            f"From electrical conduits/cables: ≥{_SEPTIC_SETBACK_FROM_ELECTRICAL_M:.0f}m. / "
            f"จากท่อร้อยสายไฟฟ้า: ≥{_SEPTIC_SETBACK_FROM_ELECTRICAL_M:.0f}ม.",
            f"From trees: ≥3.0m (root protection). / จากต้นไม้: ≥3.0ม. (ป้องกันราก)",
            f"Vent pipe must extend ≥2.0m above ground and away from openings. / "
            f"ท่อระบายอากาศต้องสูงจากพื้น ≥2.0ม. และห่างจากช่องเปิด",
            tank_note,
        ]

        return {
            "from_building_min_m": round(from_building_min, 2),
            "from_building_recommended_m": round(from_building_rec, 2),
            "from_water_source_m": _SEPTIC_SETBACK_FROM_WATER_SOURCE_M,
            "from_property_line_m": _SEPTIC_SETBACK_FROM_PROPERTY_M,
            "from_electrical_conduit_m": _SEPTIC_SETBACK_FROM_ELECTRICAL_M,
            "from_trees_m": 3.0,
            "clearance_status": clearance_status,
            "notes": notes,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Water Supply Electrical Load
    # ──────────────────────────────────────────────────────────────────────────

    def water_supply_electrical_load(
        self,
        pump_power_kW: float,
        heater_power_kW: float = 0.0,
        controls_power_kW: float = 0.5,
    ) -> Dict:
        """Calculate total electrical load for water supply system.

        คำนวณโหลดไฟฟ้ารวมของระบบประปา

        Pump + heater + controls. Apply demand factor 0.8 for multiple pumps.
        Returns total_kW, recommended_breaker_A, recommended_wire_size.

        Uses core wire_sizer and breaker_selector for recommendations.

        Args:
            pump_power_kW: Pump motor power (kW) / กำลังปั๊ม (kW)
            heater_power_kW: Water heater power (kW), default 0 / กำลังเครื่องทำน้ำอุ่น (kW)
            controls_power_kW: Controls & instrumentation power (kW), default 0.5 /
                               กำลังระบบควบคุม (kW)

        Returns:
            Dict with keys:
                - pump_load_kW (float): Pump electrical load
                - heater_load_kW (float): Heater electrical load
                - controls_load_kW (float): Controls electrical load
                - total_connected_load_kW (float): Sum before demand factor
                - demand_load_kW (float): After applying demand factor
                - recommended_breaker_A (int): Recommended breaker rating (A)
                - recommended_wire_size (str): Recommended wire size (AWG)
                - breaker_type (str): Type of breaker recommended
                - demand_factor_applied (float): The demand factor used
                - notes (list): Notes about installation
        """
        total_connected_kW = pump_power_kW + heater_power_kW + controls_power_kW

        # Demand factor: 0.8 for multiple pumps or standalone
        demand_factor = _PUMP_DEMAND_FACTOR if pump_power_kW > 0 else 1.0
        demand_load_kW = total_connected_kW * demand_factor

        # Determine voltage and phase for water supply equipment
        # Typical: large pumps 3-phase 400V, small pumps 1-phase 230V
        if pump_power_kW > 3.0:
            voltage_v = 400.0
            phase = 3
        else:
            voltage_v = 230.0
            phase = 1

        # Calculate current
        if phase == 3:
            current_A = demand_load_kW * 1000.0 / (math.sqrt(3.0) * voltage_v * 0.85)
        else:
            current_A = demand_load_kW * 1000.0 / (voltage_v * 0.85)

        # Select breaker using BreakerSelector
        breaker_sel = BreakerSelector()
        breaker_result = breaker_sel.select(
            load_current=current_A,
            poles=3 if phase == 3 else 2,
            breaker_type=BreakerType.STANDARD,
            continuous_load=False,
        )
        breaker_rating = breaker_result.breaker_rating

        # Select wire using WireSizer
        wire_sizer = WireSizer()
        try:
            wire_result = wire_sizer.size_with_vd(
                current=current_A,
                distance_m=30.0,  # Typical distance from panel to pump
                voltage=voltage_v,
                max_vd_percent=3.0,
                material=ConductorMaterial.COPPER,
                load_type="pump",
                breaker_rating=breaker_rating,
            )
            wire_size = wire_result.wire_size
        except Exception:
            wire_size = "10 AWG (default)"

        notes: List[str] = [
            f"Voltage: {voltage_v:.0f}V, {phase}-phase. / แรงดัน: {voltage_v:.0f}V {phase} เฟส",
            f"Demand factor: {demand_factor:.1f} applied to pump load. / "
            f"ใช้ Demand factor {demand_factor:.1f}",
            f"Install separate circuit for pump and heater per NEC 422. / "
            f"ติดตั้งวงจรแยกสำหรับปั๊มและเครื่องทำน้ำอุ่น",
        ]
        if heater_power_kW > 0:
            notes.append(
                f"Water heater >{heater_power_kW:.1f}kW: verify circuit rating. / "
                f"เครื่องทำน้ำอุ่น >{heater_power_kW:.1f}kW: ตรวจสอบพิกัดวงจร"
            )

        return {
            "pump_load_kW": round(pump_power_kW, 3),
            "heater_load_kW": round(heater_power_kW, 3),
            "controls_load_kW": round(controls_power_kW, 3),
            "total_connected_load_kW": round(total_connected_kW, 3),
            "demand_load_kW": round(demand_load_kW, 3),
            "demand_factor_applied": demand_factor,
            "voltage_V": voltage_v,
            "phase": phase,
            "calculated_current_A": round(current_A, 2),
            "recommended_breaker_A": breaker_rating,
            "recommended_wire_size": wire_size,
            "breaker_type": "Standard MCB" if phase == 1 else "Standard MCCB",
            "notes": notes,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Fire Suppression Clearance (Sprinkler vs Beam)
    # ──────────────────────────────────────────────────────────────────────────

    def fire_suppression_clearance(
        self,
        sprinkler_head_spacing_mm: float = 3600.0,
        beam_spacing_mm: float = 4000.0,
        ceiling_height_mm: float = 2800.0,
    ) -> Dict:
        """Check if sprinkler layout conflicts with structural beams.

        ตรวจสอบว่าระบบหัวฉีดน้ำดับเพลิงชนกับคานโครงสร้างหรือไม่

        NFPA 13 requirements:
            - Max sprinkler spacing: 4.6m for light hazard (standard spray)
            - Deflector-to-ceiling: 25-300 mm
            - Beam shadowing: sprinkler must be within 600 mm horizontally from beam
              if beam depth ≥ 300 mm (per NFPA 13 8.5.6.2)
            - At beams, sprinkler deflector must be at or below beam bottom

        Args:
            sprinkler_head_spacing_mm: Sprinkler head spacing along branch line (mm) /
                                       ระยะห่างหัวฉีด (มม.)
            beam_spacing_mm: Beam spacing (center-to-center) (mm) /
                             ระยะห่างคาน (มม.)
            ceiling_height_mm: Ceiling height from floor (mm) /
                               ความสูงเพดาน (มม.)

        Returns:
            Dict with keys:
                - sprinkler_spacing_mm (float): Input spacing (mm)
                - beam_spacing_mm (float): Input beam spacing (mm)
                - max_allowed_spacing_mm (float): Max allowed sprinkler spacing (mm)
                - spacing_ok (bool): Whether sprinkler spacing ≤ max allowed
                - heads_per_bay (int): Number of sprinkler heads per beam bay
                - beam_shadow_risk (str): 'low', 'medium', or 'high'
                - deflector_position_note (str): Recommended deflector position relative to beam
                - warning (str): Thai + English guidance
        """
        max_allowed_spacing_mm = _MAX_SPRINKLER_SPACING_MM
        spacing_ok = sprinkler_head_spacing_mm <= max_allowed_spacing_mm

        # Number of sprinkler heads per beam bay
        if beam_spacing_mm > 0 and sprinkler_head_spacing_mm > 0:
            heads_per_bay = round(beam_spacing_mm / sprinkler_head_spacing_mm)
            heads_per_bay = max(heads_per_bay, 1)
        else:
            heads_per_bay = 1

        # Beam shadow risk assessment (NFPA 13 8.5.6)
        # If beam spacing < sprinkler spacing, beam may shadow heads
        if beam_spacing_mm < sprinkler_head_spacing_mm:
            beam_shadow_risk = "high"
            shadow_note = (
                f"Beam spacing ({beam_spacing_mm:.0f}mm) < sprinkler spacing "
                f"({sprinkler_head_spacing_mm:.0f}mm). Beam shadowing likely. "
                f"Consider intermediate level sprinklers or deflector at beam bottom. / "
                f"ระยะห่างคานน้อยกว่าระยะหัวฉีด เสี่ยงต่อการบังของคาน"
            )
        elif beam_spacing_mm < sprinkler_head_spacing_mm * 1.5:
            beam_shadow_risk = "medium"
            shadow_note = (
                f"Beam spacing is relatively close. Verify deflector position. / "
                f"ระยะห่างคานค่อนข้างน้อย ตรวจสอบตำแหน่ง deflector"
            )
        else:
            beam_shadow_risk = "low"
            shadow_note = (
                f"Adequate beam spacing — low shadow risk. / "
                f"ระยะห่างคานเพียงพอ ความเสี่ยงการบังน้อย"
            )

        warnings: List[str] = []
        if not spacing_ok:
            warnings.append(
                f"Sprinkler spacing ({sprinkler_head_spacing_mm:.0f}mm) exceeds "
                f"NFPA 13 max ({max_allowed_spacing_mm:.0f}mm). Reduce spacing. / "
                f"ระยะหัวฉีดเกินข้อกำหนด NFPA 13"
            )

        # Deflector position note
        if beam_spacing_mm > 3000:
            deflector_note = (
                f"Deflector position: 25-300 mm below ceiling, "
                f"or at beam bottom if beam depth > 300mm. / "
                f"ตำแหน่ง deflector: 25-300 มม.ใต้ฝ้า หรือระดับใต้คานถ้าคานลึก >300มม."
            )
        else:
            deflector_note = (
                f"Deflector position: at beam bottom (beam depth likely governs). "
                f"Verify NFPA 13 8.5.6.2 for beam shadowing. / "
                f"ตำแหน่ง deflector: ระดับใต้คาน"
            )

        return {
            "sprinkler_head_spacing_mm": sprinkler_head_spacing_mm,
            "max_allowed_spacing_mm": max_allowed_spacing_mm,
            "spacing_ok": spacing_ok,
            "beam_spacing_mm": beam_spacing_mm,
            "heads_per_bay": heads_per_bay,
            "beam_shadow_risk": beam_shadow_risk,
            "beam_shadow_note": shadow_note,
            "deflector_position_note": deflector_note,
            "ceiling_height_mm": ceiling_height_mm,
            "warning": " | ".join(warnings) if warnings else "",
        }
