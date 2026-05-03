"""Backflow Prevention — การป้องกันน้ำไหลย้อนกลับ.

UPC Chapter 6, AWWA M14, ASSE standards.
Required for: irrigation systems, fire sprinkler connections,
boiler feed, chemical injection, submerged inlets.

References:
    UPC 2021 Chapter 6 — Backflow Prevention
    AWWA M14 — Recommended Practice for Backflow Prevention
    ASSE Series 1000 — Backflow Prevention Standards
    วสท. 2001 — มาตรฐานการติดตั้งประปาสำหรับประเทศไทย
    วิศวกรรมสถานแห่งประเทศไทย (วสท.) — ข้อกำหนดการป้องกันน้ำไหลย้อน
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
#  Internal data — hazard classification per application
# ──────────────────────────────────────────────────────────────────────────────

_APPLICATION_HAZARD_MAP: Dict[str, str] = {
    # Low hazard
    "residential": "low",
    "residential_kitchen": "low",
    "drinking_fountain": "low",
    "garden_hose": "low",
    # Moderate hazard
    "commercial_kitchen": "moderate",
    "irrigation": "moderate",
    "swimming_pool": "moderate",
    "laundry": "moderate",
    "commercial_restroom": "moderate",
    "cooling_tower": "moderate",
    # High hazard
    "hospital": "high",
    "laboratory": "high",
    "chemical_injection": "high",
    "boiler_feed": "high",
    "fire_sprinkler": "high",
    "industrial_processing": "high",
    "sewage_treatment": "high",
    "autopsy_morgue": "high",
}

_DEVICE_HIERARCHY: Dict[str, Dict[str, Any]] = {
    "air_gap": {
        "protection": "maximum",
        "pressure_loss_kPa": 0,
        "cost": "low",
        "suitable_hazards": ("low", "moderate", "high"),
        "description": "Air Gap (ช่องว่างอากาศ) — ต้องมีระยะ ≥ 2 × เส้นผ่านศูนย์กลางท่อ",
    },
    "rpz": {
        "protection": "high",
        "pressure_loss_kPa": 35,
        "cost": "high",
        "suitable_hazards": ("moderate", "high"),
        "description": "Reduced Pressure Zone (RPZ) — ใช้วาล์วกันไหลย้อนชนิด RPZ",
    },
    "dcva": {
        "protection": "moderate",
        "pressure_loss_kPa": 20,
        "cost": "medium",
        "suitable_hazards": ("low", "moderate"),
        "description": "Double Check Valve Assembly (DCVA) — ใช้วาล์วกันไหลย้อนชนิด DCVA",
    },
    "pvb": {
        "protection": "moderate",
        "pressure_loss_kPa": 15,
        "cost": "low",
        "suitable_hazards": ("low", "moderate"),
        "description": "Pressure Vacuum Breaker (PVB) — ใช้วาล์วกันไหลย้อนชนิด PVB",
    },
    "avb": {
        "protection": "low",
        "pressure_loss_kPa": 10,
        "cost": "low",
        "suitable_hazards": ("low",),
        "description": "Atmospheric Vacuum Breaker (AVB) — ใช้วาล์วกันไหลย้อนชนิด AVB",
    },
}


class BackflowPrevention:
    """Backflow prevention device selection per hazard level.

    การเลือกอุปกรณ์ป้องกันน้ำไหลย้อนกลับตามระดับอันตราย

    Classifies applications into low / moderate / high hazard per UPC
    and recommends the appropriate backflow prevention device with
    installation notes, pressure loss impact, and testing schedule.

    Typical usage::

        bfp = BackflowPrevention()
        hazard = bfp.classify_hazard("irrigation")
        device = bfp.select_device(hazard["hazard_level"], pipe_diameter_mm=25)
        install = bfp.check_installation(device["device_type"])
        pressure = bfp.pressure_loss_impact(device["device_type"],
                                            upstream_pressure_kPa=400,
                                            min_required_pressure_kPa=200)
        testing = bfp.annual_testing_requirements(device["device_type"])
    """

    # Hazard classification constants
    HAZARD_LOW: str = "low"
    """Low hazard — residential, no health risk."""

    HAZARD_MODERATE: str = "moderate"
    """Moderate hazard — aesthetic / non-health contamination."""

    HAZARD_HIGH: str = "high"
    """High hazard — health hazard (toxic, chemical, biological)."""

    # Device registry
    DEVICES: Dict[str, Dict[str, Any]] = _DEVICE_HIERARCHY

    # ──────────────────────────────────────────────────────────────────────────
    #  Construction
    # ──────────────────────────────────────────────────────────────────────────

    def __init__(self) -> None:
        """Initialise the backflow prevention module.

        เตรียมข้อมูลอ้างอิงสำหรับการเลือกอุปกรณ์ป้องกันน้ำไหลย้อน
        """
        logger.debug("BackflowPrevention initialised with %d device types", len(self.DEVICES))

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def classify_hazard(self, application: str) -> Dict[str, Any]:
        """Classify an application into low / moderate / high hazard.

        จำแนกระดับอันตรายของแหล่งน้ำตามประเภทการใช้งาน

        Args:
            application: Application type — one of: ``'residential'``,
                ``'commercial_kitchen'``, ``'hospital'``, ``'irrigation'``,
                ``'fire_sprinkler'``, ``'boiler'``, ``'chemical'``,
                ``'swimming_pool'``, ``'laboratory'``, ``'laundry'``,
                ``'cooling_tower'``, ``'industrial_processing'``, ``'sewage_treatment'``

        Returns:
            Dict with keys::

                - application (str): Original input
                - hazard_level (str): ``'low'``, ``'moderate'``, or ``'high'``
                - hazard_description (str): Human-readable hazard description (EN)
                - hazard_description_th (str): คำอธิบายระดับอันตราย (TH)
                - suitable_devices (list[str]): Device types that can handle this hazard
        """
        hazard = _APPLICATION_HAZARD_MAP.get(application, "low")

        descriptions_en = {
            "low": "Low hazard — no health risk (aesthetic / nuisance contamination only)",
            "moderate": "Moderate hazard — aesthetic or non-health hazard",
            "high": "High hazard — health hazard (toxic, chemical, biological, or radioactive)",
        }
        descriptions_th = {
            "low": "อันตรายต่ำ — ไม่มีความเสี่ยงต่อสุขภาพ (การปนเปื้อนด้านความสวยงามเท่านั้น)",
            "moderate": "อันตรายปานกลาง — ความเสี่ยงด้านความสวยงาม ไม่กระทบสุขภาพ",
            "high": "อันตรายสูง — ความเสี่ยงต่อสุขภาพ (สารพิษ, เคมี, ชีวภาพ, หรือกัมมันตรังสี)",
        }

        # Find suitable device types for this hazard level
        suitable = [
            dt
            for dt, info in self.DEVICES.items()
            if hazard in info["suitable_hazards"]
        ]

        logger.info("Classified '%s' as hazard=%s", application, hazard)

        return {
            "application": application,
            "hazard_level": hazard,
            "hazard_description": descriptions_en.get(hazard, "Unknown"),
            "hazard_description_th": descriptions_th.get(hazard, "ไม่ทราบ"),
            "suitable_devices": suitable,
        }

    def select_device(
        self,
        hazard_level: str,
        pipe_diameter_mm: float = 25.0,
        continuous_pressure: bool = True,
    ) -> Dict[str, Any]:
        """Select the most appropriate backflow prevention device.

        เลือกอุปกรณ์ป้องกันน้ำไหลย้อนกลับที่เหมาะสม

        Selection logic:
            - ``'high'`` hazard → RPZ (or air gap if space permits)
            - ``'moderate'`` hazard → DCVA or PVB
            - ``'low'`` hazard → AVB or PVB
            - Air gap always acceptable but requires space (≥ 2 × pipe diameter)
            - ``continuous_pressure=False`` → PVB/AVB may be acceptable for high hazard
              (non-continuous / testable scenarios only)

        Args:
            hazard_level: ``'low'``, ``'moderate'``, or ``'high'``
            pipe_diameter_mm: Pipe diameter in mm (default 25.0)
            continuous_pressure: Is the system under continuous pressure?
                True = RPZ/DCVA required for high hazard;
                False = PVB may suffice for non-continuous applications

        Returns:
            Dict with keys::

                - hazard_level (str)
                - device_type (str): Selected device code (e.g. ``'rpz'``)
                - device_name (str): Full device name in English
                - device_name_th (str): ชื่ออุปกรณ์ภาษาไทย
                - protection_level (str): ``'maximum'``, ``'high'``, ``'moderate'``, ``'low'``
                - pressure_loss_kPa (float): Pressure loss in kPa
                - cost_category (str): ``'low'``, ``'medium'``, ``'high'``
                - description (str): Device description
                - air_gap_required_mm (float): Air gap distance if air_gap (mm)
                - alternatives (list[str]): Alternative devices if applicable
        """
        valid_hazards = ("low", "moderate", "high")
        if hazard_level not in valid_hazards:
            raise ValueError(f"hazard_level must be one of {valid_hazards}, got '{hazard_level}'")
        if pipe_diameter_mm <= 0:
            raise ValueError(f"pipe_diameter_mm must be > 0, got {pipe_diameter_mm}")

        # Selection logic
        selected_device: str
        alternatives: List[str] = []

        if hazard_level == "high":
            if continuous_pressure:
                selected_device = "rpz"
                alternatives = ["air_gap"]
            else:
                selected_device = "rpz"
                alternatives = ["pvb", "air_gap"]
        elif hazard_level == "moderate":
            selected_device = "dcva"
            alternatives = ["pvb"]
        else:  # low
            selected_device = "avb"
            alternatives = ["pvb"]

        device_info = self.DEVICES[selected_device]
        air_gap_mm = 2.0 * pipe_diameter_mm if selected_device == "air_gap" else 0.0

        names_en = {
            "air_gap": "Air Gap",
            "rpz": "Reduced Pressure Zone (RPZ) Backflow Preventer",
            "dcva": "Double Check Valve Assembly (DCVA)",
            "pvb": "Pressure Vacuum Breaker (PVB)",
            "avb": "Atmospheric Vacuum Breaker (AVB)",
        }
        names_th = {
            "air_gap": "ช่องว่างอากาศ (Air Gap)",
            "rpz": "วาล์วกันไหลย้อนชนิด RPZ (Reduced Pressure Zone)",
            "dcva": "วาล์วกันไหลย้อนชนิด DCVA (Double Check Valve Assembly)",
            "pvb": "วาล์วกันไหลย้อนชนิด PVB (Pressure Vacuum Breaker)",
            "avb": "วาล์วกันไหลย้อนชนิด AVB (Atmospheric Vacuum Breaker)",
        }

        logger.info(
            "Selected device '%s' for hazard=%s, pipe=%.1fmm, cont_press=%s",
            selected_device,
            hazard_level,
            pipe_diameter_mm,
            continuous_pressure,
        )

        return {
            "hazard_level": hazard_level,
            "device_type": selected_device,
            "device_name": names_en.get(selected_device, selected_device),
            "device_name_th": names_th.get(selected_device, selected_device),
            "protection_level": device_info["protection"],
            "pressure_loss_kPa": device_info["pressure_loss_kPa"],
            "cost_category": device_info["cost"],
            "description": device_info["description"],
            "air_gap_required_mm": round(air_gap_mm, 1),
            "alternatives": alternatives,
        }

    def check_installation(self, device_type: str, location: str = "indoor") -> Dict[str, Any]:
        """Check installation requirements for the selected device.

        ตรวจสอบข้อกำหนดการติดตั้งอุปกรณ์ป้องกันน้ำไหลย้อน

        Args:
            device_type: Device code from :meth:`select_device`
            location: ``'indoor'`` or ``'outdoor'`` (default ``'indoor'``)

        Returns:
            Dict with keys::

                - device_type (str)
                - location (str)
                - requirements (list[str]): Installation requirements
                - warnings (list[str]): Installation warnings / cautions
                - is_allowed (bool): Whether device is allowed at this location
        """
        requirements: List[str] = []
        warnings: List[str] = []

        if device_type == "air_gap":
            requirements = [
                "ต้องมีระยะ Air Gap ≥ 2 × เส้นผ่านศูนย์กลางท่อ (Minimum 2× pipe diameter)",
                "ต้องมองเห็นช่องว่างอากาศได้ (Visible air gap required)",
                "ไม่ต้องใช้วาล์วเพิ่ม (No additional valves required)",
            ]
            warnings = [
                "ไม่เหมาะสำหรับระบบที่มีแรงดันต่อเนื่อง (Not for continuous pressure systems)",
            ]

        elif device_type == "rpz":
            requirements = [
                "ติดตั้งเหนือพื้น — ต้องมีการระบายน้ำ (Install above floor with drain)",
                "ต้องมีพื้นที่สำหรับทดสอบและซ่อมบำรุง (Test port access required)",
                "ต้องมีวาล์วปิด-เปิดทั้งด้านเข้าและออก (Isolation valves required upstream and downstream)",
                "ควรติดตั้งในที่อุณหภูมิไม่ต่ำกว่า 4°C (Freeze protection required for outdoor)",
            ]
            if location == "outdoor":
                requirements.append("ต้องมีฉนวนกันความเย็นและเครื่องทำความร้อน (Heat trace + insulation for freeze protection)")
            warnings = [
                "RPZ มีแรงดันตกคร่อมสูงสุด ≈ 35 kPa (Highest pressure loss of all devices)",
                "ต้องมีท่อระบายน้ำ (Relief valve discharge pipe required)",
                "ควรทดสอบปีละครั้ง (Must be tested annually by certified tester)",
            ]

        elif device_type == "dcva":
            requirements = [
                "ติดตั้งในแนวนอน (Install horizontally)",
                "ต้องมีวาล์วปิด-เปิด (Isolation valves required)",
                "ต้องมีจุดทดสอบ (Test cocks required)",
            ]
            warnings = [
                "DCVA ไม่สามารถป้องกันการไหลย้อนกลับเนื่องจากแรงดันย้อนสูงมาก (Not suitable for high back-pressure)",
                "ต้องทดสอบปีละครั้ง (Annual testing required)",
            ]

        elif device_type == "pvb":
            requirements = [
                "ติดตั้งสูงกว่าจุดใช้น้ำทั้งหมด ≥ 300 mm (Install ≥ 300 mm above highest outlet)",
                "ติดตั้งในแนวตั้ง (Install vertically)",
                "ต้องไม่มีวาล์วปิดด้านปลายน้ำ (No shut-off valve downstream)",
            ]
            warnings = [
                "PVB ใช้งานได้เฉพาะระบบที่ไม่มีแรงดันต่อเนื่อง (For non-continuous pressure only)",
                "ต้องทดสอบปีละครั้ง (Annual testing required)",
            ]
            if location == "outdoor":
                warnings.append("ต้องป้องกันการแช่แข็งในฤดูหนาว (Freeze protection required for outdoor)")

        elif device_type == "avb":
            requirements = [
                "ติดตั้งสูงกว่าจุดใช้น้ำทั้งหมด ≥ 150 mm (Install ≥ 150 mm above highest outlet)",
                "ไม่มีวาล์วปิดด้านปลายน้ำ (No shut-off valve downstream)",
                "ใช้งานได้เฉพาะระบบที่ไม่ต่อเนื่อง (Non-continuous pressure only)",
            ]
            warnings = [
                "AVB ไม่สามารถรับแรงดันต่อเนื่อง (Cannot withstand continuous pressure)",
                "AVB ใช้กับ hazardous level ต่ำเท่านั้น (Low hazard only)",
            ]

        else:
            requirements = ["โปรดตรวจสอบข้อกำหนดเฉพาะของผู้ผลิต (Refer to manufacturer's installation manual)"]
            warnings = ["อุปกรณ์ไม่เป็นที่รู้จัก (Unknown device type)"]

        # For indoor, all devices are fine; for outdoor, most need freeze protection
        is_allowed = True
        if device_type in ("rpz", "pvb", "avb") and location == "outdoor":
            pass  # Allowed with precautions (warnings added above)

        logger.info("Installation check for '%s' at '%s': %d requirements, %d warnings", device_type, location, len(requirements), len(warnings))

        return {
            "device_type": device_type,
            "location": location,
            "requirements": requirements,
            "warnings": warnings,
            "is_allowed": is_allowed,
        }

    def pressure_loss_impact(
        self,
        device_type: str,
        upstream_pressure_kPa: float,
        min_required_pressure_kPa: float,
    ) -> Dict[str, Any]:
        """Evaluate whether the device's pressure loss is acceptable.

        ตรวจสอบผลกระทบของแรงดันตกคร่อมอุปกรณ์

        If ``upstream_pressure - device_loss < min_required + 50 kPa margin``,
        a booster pump or alternative device is recommended.

        Args:
            device_type: Device code from :meth:`select_device`
            upstream_pressure_kPa: Upstream / mains pressure (kPa)
            min_required_pressure_kPa: Minimum pressure required downstream (kPa)

        Returns:
            Dict with keys::

                - upstream_pressure_kPa (float)
                - device_pressure_loss_kPa (float): Loss of selected device
                - pressure_after_device_kPa (float): Net downstream pressure (kPa)
                - min_required_pressure_kPa (float)
                - margin_kPa (float): Available margin above minimum
                - is_sufficient (bool): True if margin ≥ 50 kPa
                - recommendation (str): Action recommendation
                - suggested_alternative_device (str or None): If not sufficient
        """
        if upstream_pressure_kPa <= 0:
            raise ValueError("upstream_pressure_kPa ต้องมากกว่า 0")
        if min_required_pressure_kPa <= 0:
            raise ValueError("min_required_pressure_kPa ต้องมากกว่า 0")

        device_loss = self.DEVICES.get(device_type, {}).get("pressure_loss_kPa", 0)
        pressure_after = upstream_pressure_kPa - device_loss
        margin = pressure_after - min_required_pressure_kPa

        is_sufficient = margin >= 50.0

        if is_sufficient:
            rec = (
                f"แรงดันเพียงพอ — หลังหัก {device_loss} kPa จากอุปกรณ์แล้ว "
                f"ยังมีแรงดัน {pressure_after:.0f} kPa (เผื่อ {margin:.0f} kPa ≥ 50 kPa)"
            )
        else:
            rec = (
                f"แรงดันไม่เพียงพอ — หลังหัก {device_loss} kPa "
                f"คงเหลือ {pressure_after:.0f} kPa (ต้องการ {min_required_pressure_kPa:.0f} kPa, "
                f"เผื่อ {margin:.0f} kPa < 50 kPa) — "
                f"แนะนำติดตั้งปั๊มเพิ่มแรงดัน หรือเปลี่ยนอุปกรณ์เป็นชนิดที่มีแรงดันตกคร่อมน้อยลง"
            )

        # Suggest alternative device with lower pressure loss
        alternative = None
        if not is_sufficient:
            for alt_type, alt_info in sorted(
                self.DEVICES.items(),
                key=lambda x: x[1]["pressure_loss_kPa"],
            ):
                if alt_type != device_type and alt_info["pressure_loss_kPa"] < device_loss:
                    alternative = alt_type
                    break

        return {
            "upstream_pressure_kPa": upstream_pressure_kPa,
            "device_pressure_loss_kPa": device_loss,
            "pressure_after_device_kPa": round(pressure_after, 2),
            "min_required_pressure_kPa": min_required_pressure_kPa,
            "margin_kPa": round(margin, 2),
            "is_sufficient": is_sufficient,
            "recommendation": rec,
            "suggested_alternative_device": alternative,
        }

    def annual_testing_requirements(self, device_type: str) -> Dict[str, Any]:
        """Return testing frequency and procedure for the device.

        ความถี่ในการทดสอบอุปกรณ์ป้องกันน้ำไหลย้อน

        Per ASSE / UPC:
            - RPZ:  ทดสอบทุกปี (annual) — มาตรฐาน ASSE 1013
            - DCVA: ทดสอบทุกปี (annual) — มาตรฐาน ASSE 1015
            - PVB:  ทดสอบทุกปี (annual) — มาตรฐาน ASSE 1020
            - AVB:  ทดสอบทุก 3 ปี (every 3 years) — มาตรฐาน ASSE 1001
            - Air gap: ไม่ต้องทดสอบ (no testing required) — inspection only

        Args:
            device_type: Device code from :meth:`select_device`

        Returns:
            Dict with keys::

                - device_type (str)
                - testing_frequency (str): Interval description
                - testing_standard (str): Applicable ASSE / code standard
                - requires_certified_tester (bool)
                - notes (list[str]): Additional testing notes
        """
        testing_data = {
            "rpz": {
                "frequency": "ทุกปี (Annually)",
                "standard": "ASSE 1013 — Reduced Pressure Zone Backflow Preventer",
                "certified": True,
                "notes": [
                    "ทดสอบความดัน Relief Valve (Relief valve opening test)",
                    "ทดสอบ Check Valve #1 และ #2 (Check valve tightness test)",
                    "บันทึกผลการทดสอบและติดป้าย (Record results and affix test tag)",
                ],
            },
            "dcva": {
                "frequency": "ทุกปี (Annually)",
                "standard": "ASSE 1015 — Double Check Valve Assembly",
                "certified": True,
                "notes": [
                    "ทดสอบความแน่นของ Check Valve ทั้งสองตัว (Tightness test for both check valves)",
                    "บันทึกผลการทดสอบ (Record test results)",
                ],
            },
            "pvb": {
                "frequency": "ทุกปี (Annually)",
                "standard": "ASSE 1020 — Pressure Vacuum Breaker",
                "certified": True,
                "notes": [
                    "ทดสอบการเปิด-ปิดของวาล์ว (Air inlet valve opening test)",
                    "ทดสอบ Check Valve (Check valve test)",
                ],
            },
            "avb": {
                "frequency": "ทุก 3 ปี (Every 3 years)",
                "standard": "ASSE 1001 — Atmospheric Vacuum Breaker",
                "certified": False,
                "notes": [
                    "ตรวจสอบสภาพทั่วไป — ไม่มีรอยรั่ว ซ่อมแซม หรือดัดแปลง (Visual inspection only)",
                    "เปลี่ยนใหม่ทุก 5 ปี หรือตามคำแนะนำผู้ผลิต (Replace every 5 years per manufacturer)",
                ],
            },
            "air_gap": {
                "frequency": "ไม่ต้องทดสอบ — ตรวจสอบด้วยสายตา (No testing — visual inspection)",
                "standard": "UPC 603 — Air Gap",
                "certified": False,
                "notes": [
                    "ตรวจสอบระยะ Air Gap ว่ายังคง ≥ 2 × เส้นผ่านศูนย์กลางท่อ (Verify air gap distance)",
                    "ตรวจสอบว่าช่องว่างไม่มีสิ่งกีดขวาง (Ensure no obstruction in air gap)",
                ],
            },
        }

        data = testing_data.get(device_type, {
            "frequency": "ไม่ทราบ (Unknown)",
            "standard": "โปรดดูคู่มือผู้ผลิต (Refer to manufacturer manual)",
            "certified": False,
            "notes": ["ไม่พบข้อมูลการทดสอบสำหรับอุปกรณ์นี้ (No testing data for this device)"],
        })

        return {
            "device_type": device_type,
            "testing_frequency": data["frequency"],
            "testing_standard": data["standard"],
            "requires_certified_tester": data["certified"],
            "notes": list(data["notes"]),
        }
