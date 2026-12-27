"""Draft values that follow the province of the site: region, rain, reference wind, seismic range and meter load.

Bangkok stays the reference location when the Brief names no province, and every earlier value stays the least one
used. These are published regional or provincial values. None of them is a survey, and an engineer confirms each.
"""

from __future__ import annotations

import math
from typing import Any

from app.services.calculators.roof_site_wind import OPEN_LAND, site_wind
from src.shared.utils.thai_provinces import PROVINCE_REGION


def named_province(site: Any) -> str | None:
    """The province that the Brief names, or None for the reference location and for an unknown name."""
    record = site_wind(site)
    return str(record["province"]) if record["status"] == "PROVINCE_SUPPLIED" else None


def province_region(province: Any) -> str | None:
    """Region code of a province name. An unknown name has no region."""
    name = named_province({"province": province})
    return PROVINCE_REGION[name] if name else None


# Rain of 15 minutes and a 10 year return period in mm/h, averaged over each region. A station can exceed it.
RAIN_10Y_15MIN = {"north": 146.1, "northeast": 119.7, "central_bkk": 145.9, "east": 187.2, "west": 136.1, "south": 156.4}
RAIN_SOURCE_URL = "https://pdfs.semanticscholar.org/3dfc/01d3734853fcc5bfcc4eb6e7f35003a58031.pdf"
DRAFT_RAIN_MM_H = 150.0
# Only a region above the usual draft value changes it. The drainage replay accepts exactly these pairs.
REGIONAL_RAIN = {
    region: (value, f"Draft {value:g} mm/h, 10 year 15 minute mean of the {region} region (JWCC 13(2) 2022, table 6); "
                    "replace with the local rainfall station record")
    for region, value in RAIN_10Y_15MIN.items() if value > DRAFT_RAIN_MM_H
}


def design_rain(site: Any) -> tuple[float, str] | None:
    """Design rain and its source where the region needs more than the usual draft value."""
    name = named_province(site)
    return REGIONAL_RAIN.get(PROVINCE_REGION[name]) if name else None


# Ministerial Reg. B.E. 2566 (structures) clause 17, table 2: open or coastal land, up to 10 m high.
OPEN_LAND_WIND_KPA = 1.0


def reference_wind_kpa(site: Any, base_kpa: float = 0.60) -> float:
    """Reference pressure of walls and the main structure, raised by the velocity pressure of the province over Bangkok's.

    An unknown province takes the highest design speed, as the roof does. Open or coastal land starts from its own value.
    """
    record, bangkok = site_wind(site), site_wind(None)
    if record.get("wind_exposure") == OPEN_LAND:
        base_kpa = max(base_kpa, OPEN_LAND_WIND_KPA)
    ratio = (record["v50_m_s"] * record["typhoon_factor"] / (bangkok["v50_m_s"] * bangkok["typhoon_factor"])) ** 2
    return max(base_kpa, math.ceil(base_kpa * ratio * 100 - 1e-9) / 100)


# Without a soil report: Ministerial Reg. B.E. 2566 (foundations) clause 7, clay of medium stiffness or medium dense sand.
NO_REPORT_BEARING_KPA = 50.0


def draft_bearing_kpa(region: dict[str, Any], spread_kpa: float, pile: bool) -> float:
    """Draft bearing of a region without a soil report. The price book holds higher values for some regions."""
    return min(float(region["default_soil_bearing_kpa"] if pile else spread_kpa), NO_REPORT_BEARING_KPA)


def no_report_pile_kn(perimeter_m: float, length_m: float) -> float:
    """Safe load of a pile in clay without a soil report, clause 8 of the same regulation. Shaft friction only.

    5 kPa down to 10 m, then 5 + 1.6 y kPa for the y metres between 10 and 15 m, then 13 kPa. Lengths are below ground.
    """
    y = min(max(length_m - 10.0, 0.0), 5.0)
    return perimeter_m * (5.0 * min(length_m, 10.0) + 5.0 * y + 0.8 * y * y + 13.0 * max(length_m - 15.0, 0.0))


SEISMIC_SOURCE = "มยผ. 1301/1302-61 ตารางที่ 1.4-1"
# Largest Ss and largest S1 in g over the listed districts of each province. The two can come from different districts.
SEISMIC_MAX: dict[str, tuple[float, float]] = {
    "กระบี่": (0.267, 0.129), "กาญจนบุรี": (0.862, 0.316), "กาฬสินธุ์": (0.070, 0.033), "กำแพงเพชร": (0.496, 0.149),
    "ขอนแก่น": (0.110, 0.038), "จันทบุรี": (0.049, 0.033), "ฉะเชิงเทรา": (0.089, 0.042), "ชลบุรี": (0.153, 0.056),
    "ชัยนาท": (0.385, 0.119), "ชัยภูมิ": (0.104, 0.038), "ชุมพร": (0.286, 0.093), "เชียงราย": (1.022, 0.329),
    "เชียงใหม่": (1.080, 0.317), "ตรัง": (0.216, 0.097), "ตราด": (0.038, 0.029), "ตาก": (0.733, 0.185),
    "นครปฐม": (0.279, 0.101), "นครพนม": (0.336, 0.072), "นครราชสีมา": (0.048, 0.036), "นครศรีธรรมราช": (0.211, 0.088),
    "นครสวรรค์": (0.518, 0.155), "นราธิวาส": (0.063, 0.062), "น่าน": (0.927, 0.236), "บึงกาฬ": (0.330, 0.075),
    "บุรีรัมย์": (0.041, 0.028), "ประจวบคีรีขันธ์": (0.290, 0.087), "ปราจีนบุรี": (0.061, 0.038), "ปัตตานี": (0.065, 0.066),
    "พระนครศรีอยุธยา": (0.160, 0.073), "พะเยา": (0.797, 0.156), "พังงา": (0.323, 0.125), "พัทลุง": (0.078, 0.085),
    "พิจิตร": (0.192, 0.070), "พิษณุโลก": (0.418, 0.104), "เพชรบุรี": (0.290, 0.111), "เพชรบูรณ์": (0.221, 0.054),
    "แพร่": (1.086, 0.275), "ภูเก็ต": (0.313, 0.130), "มหาสารคาม": (0.053, 0.030), "มุกดาหาร": (0.062, 0.030),
    "แม่ฮ่องสอน": (1.059, 0.270), "ยโสธร": (0.043, 0.026), "ยะลา": (0.078, 0.076), "ร้อยเอ็ด": (0.046, 0.027),
    "ระนอง": (0.355, 0.112), "ระยอง": (0.118, 0.045), "ราชบุรี": (0.498, 0.179), "ลพบุรี": (0.107, 0.060),
    "ลำปาง": (0.935, 0.264), "ลำพูน": (0.915, 0.245), "เลย": (0.390, 0.087), "ศรีสะเกษ": (0.036, 0.024),
    "สกลนคร": (0.176, 0.048), "สงขลา": (0.079, 0.084), "สตูล": (0.092, 0.096), "สระแก้ว": (0.043, 0.031),
    "สระบุรี": (0.101, 0.057), "สิงห์บุรี": (0.127, 0.065), "สุโขทัย": (0.621, 0.154), "สุพรรณบุรี": (0.494, 0.146),
    "สุราษฎร์ธานี": (0.310, 0.098), "สุรินทร์": (0.037, 0.025), "หนองคาย": (0.218, 0.053), "หนองบัวลำภู": (0.198, 0.050),
    "อ่างทอง": (0.151, 0.071), "อำนาจเจริญ": (0.043, 0.025), "อุดรธานี": (0.254, 0.057), "อุตรดิตถ์": (0.684, 0.167),
    "อุทัยธานี": (0.379, 0.123), "อุบลราชธานี": (0.039, 0.024),
}
# Every district of these provinces is in the Bangkok basin, which has its own spectra and no Ss or S1.
BASIN_PROVINCES = frozenset("กรุงเทพมหานคร นครนายก นนทบุรี ปทุมธานี สมุทรปราการ สมุทรสงคราม สมุทรสาคร".split())
# These have districts in the basin as well as districts in the table.
PART_BASIN_PROVINCES = frozenset("ฉะเชิงเทรา ชลบุรี นครปฐม ปราจีนบุรี พระนครศรีอยุธยา เพชรบุรี ราชบุรี".split())
# Table 1.4-5: 5% damped static spectrum in g of the ten basin zones, and the zones that touch each province (fig. 1.4-5).
BASIN_PERIODS_S = (0.01, 0.2, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0)
BASIN_SPECTRA: dict[int, tuple[float, ...]] = {
    1: (0.360, 0.360, 0.360, 0.181, 0.085, 0.041, 0.034, 0.024, 0.022),
    2: (0.352, 0.352, 0.352, 0.193, 0.151, 0.084, 0.047, 0.030, 0.024),
    3: (0.262, 0.262, 0.262, 0.265, 0.166, 0.085, 0.052, 0.035, 0.026),
    4: (0.287, 0.287, 0.287, 0.207, 0.163, 0.078, 0.032, 0.023, 0.020),
    5: (0.191, 0.191, 0.191, 0.199, 0.168, 0.094, 0.053, 0.037, 0.028),
    6: (0.272, 0.272, 0.272, 0.154, 0.150, 0.077, 0.042, 0.031, 0.026),
    7: (0.246, 0.246, 0.246, 0.181, 0.132, 0.084, 0.051, 0.036, 0.030),
    8: (0.162, 0.162, 0.162, 0.075, 0.041, 0.025, 0.015, 0.010, 0.008),
    9: (0.214, 0.214, 0.214, 0.156, 0.107, 0.048, 0.022, 0.014, 0.011),
    10: (0.179, 0.179, 0.179, 0.049, 0.035, 0.023, 0.014, 0.010, 0.008),
}
BASIN_ZONES: dict[str, tuple[int, ...]] = {
    "กรุงเทพมหานคร": (5,), "สมุทรปราการ": (5,), "นนทบุรี": (4,), "ปทุมธานี": (7,), "สมุทรสาคร": (3,), "สมุทรสงคราม": (3,),
    "นครนายก": (8, 9), "ปราจีนบุรี": (9,), "ฉะเชิงเทรา": (9,), "ชลบุรี": (10,), "พระนครศรีอยุธยา": (6,), "นครปฐม": (2,),
    "ราชบุรี": (1, 2), "เพชรบุรี": (1,),
}
# Site class D, which the standard assumes without soil data. Tables 1.4-2 and 1.4-3, linear between the columns.
_FA = ((0.25, 1.6), (0.5, 1.4), (0.75, 1.2), (1.0, 1.1), (1.25, 1.0))
_FV = ((0.1, 2.4), (0.2, 2.0), (0.3, 1.8), (0.4, 1.6), (0.5, 1.5))


def _factor(table: tuple[tuple[float, float], ...], value: float) -> float:
    if value <= table[0][0]:
        return table[0][1]
    for (a, first), (b, last) in zip(table, table[1:]):
        if value <= b:
            return first + (last - first) * (value - a) / (b - a)
    return table[-1][1]


EXEMPT_HOUSE_STOREYS = 2
SEISMIC_APPLIED, SEISMIC_EXEMPT = "PRELIMINARY_PROVINCE_BASIS", "EXEMPT_LOW_RISE_HOUSE"


def _short_period_category(sds: float) -> str:
    """Table 1.6-1, which alone governs the short period of a low house (clause 1.6)."""
    return "กขคง"[sum(sds >= limit for limit in (0.167, 0.33, 0.50))]


def site_seismic(site: Any, storeys: int = EXEMPT_HOUSE_STOREYS) -> dict[str, Any] | None:
    """Upper seismic values of the named province and whether the frame of a house has to be designed for them.

    Clause 1.1.2.3 exempts a detached house of up to two storeys where Ss is below 0.4 or the design category is ก, ข
    or ค. Without the district the largest value of the province decides, which can only ask for more.
    """
    name = named_province(site)
    if name is None:
        return None
    record: dict[str, Any] = {
        "schema": "scaffold.site_seismic_reference/1", "province": name, "source": SEISMIC_SOURCE,
        "storeys": storeys, "basin": "ALL" if name in BASIN_PROVINCES else "PART" if name in PART_BASIN_PROVINCES else "NONE",
    }
    ss = 0.0
    if name in SEISMIC_MAX:
        ss, s1 = SEISMIC_MAX[name]
        record.update(ss_max_g=ss, s1_max_g=s1, soil_class="D", soil_class_basis="ASSUMED",
                      sds_max_g=round(_factor(_FA, ss) * ss * 2 / 3, 3), sd1_max_g=round(_factor(_FV, s1) * s1 * 2 / 3, 3))
    if name in BASIN_ZONES:
        zones = BASIN_ZONES[name]
        # The highest zone at every period, because the Brief does not say the district.
        worst = [max(values) for values in zip(*(BASIN_SPECTRA[zone] for zone in zones), strict=True)]
        record.update(basin_zones=list(zones), basin_spectrum=[list(p) for p in zip(BASIN_PERIODS_S, worst, strict=True)])
        record["sds_max_g"] = max(record.get("sds_max_g", 0.0), worst[1])
        record["sd1_max_g"] = max(record.get("sd1_max_g", 0.0), worst[3])
        if name in BASIN_PROVINCES:
            record["source"] = "มยผ. 1301/1302-61 ตารางที่ 1.4-5"
    category = _short_period_category(record["sds_max_g"])
    exempt = storeys <= EXEMPT_HOUSE_STOREYS and (category != "ง" or (0 < ss < 0.4 and record["basin"] == "NONE"))
    required = not exempt and category != "ก"
    return {**record, "design_category": category, "low_seismic_house_exemption": exempt,
            "exemption_clause": "มยผ. 1301/1302-61 ข้อ 1.1.2.3(1)", "applied_to_frame": required,
            "status": SEISMIC_APPLIED if required else SEISMIC_EXEMPT if exempt else "CATEGORY_A_NOT_REQUIRED"}


# Largest load in A of a direct meter. MEA: seminar on the EIT standard, 2022, table 3-4. PEA: service form, undated.
# Both are references until the utility confirms them for the site.
METER_LOAD_A = {"15(45)": (("กฟน.", 30.0), ("กฟภ.", 36.0)), "30(100)": (("กฟน.", 75.0), ("กฟภ.", 80.0))}
# The lower of both utilities, so the meter fits in every province.
SMALL_METER_LOAD_A = min(limit for _, limit in METER_LOAD_A["15(45)"])


def meter_load_excess(meter_label: str, load_a: float) -> list[tuple[str, float]]:
    """Utilities whose reference load for this meter is below the calculated load."""
    limits = next((rows for size, rows in METER_LOAD_A.items() if size in meter_label), ())
    return [(utility, limit) for utility, limit in limits if load_a > limit]
