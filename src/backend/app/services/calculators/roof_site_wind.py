"""Roof wind pressures from the site province, DPT Standard 1311-50 (มยผ. 1311-50), simple method.

The location is an input. Without one the draft uses Bangkok, the reference location the owner chose. It is not a
surveyed site. Read from the published standard: speed groups in table ก-1 (pages 50-53), exposure and importance in
2.4.1 and table 2-2, internal pressure in 2.6.2 case 2, main members in figure ข.1 and secondary members in figures
ข.3 and ข.5. Curves were read from the printed figures, so an engineer confirms the zones and the coefficients.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
import math
from typing import Any

from app.services.calculators.roof_wind_design import dpt_reference_pressure
from src.shared.utils.thai_provinces import PROVINCE_ALIASES

SCHEMA = "scaffold.roof_site_wind/1"
REFERENCE_PROVINCE = "กรุงเทพมหานคร"
OPEN_LAND = "open_coastal"
SOURCE = "มยผ. 1311-50"
# Reference speed in m/s and typhoon factor.
GROUPS: dict[str, tuple[float, float]] = {
    "1": (25.0, 1.0), "2": (27.0, 1.0), "3": (29.0, 1.0), "4A": (25.0, 1.2), "4B": (25.0, 1.08)}
_PROVINCES = {
    "1": "กำแพงเพชร นครสวรรค์ พิจิตร พิษณุโลก เพชรบูรณ์ สุโขทัย อุตรดิตถ์ อุทัยธานี จันทบุรี ชลบุรี ตราด ระยอง "
         "กรุงเทพมหานคร กาญจนบุรี ฉะเชิงเทรา ชัยนาท นครนายก นครปฐม นนทบุรี ปราจีนบุรี ปทุมธานี ราชบุรี ลพบุรี สระบุรี "
         "สิงห์บุรี สุพรรณบุรี สมุทรปราการ สมุทรสงคราม สมุทรสาคร สระแก้ว พระนครศรีอยุธยา อ่างทอง กาฬสินธุ์ ขอนแก่น ชัยภูมิ "
         "นครราชสีมา บุรีรัมย์ มหาสารคาม ร้อยเอ็ด เลย ศรีสะเกษ สกลนคร สุรินทร์ หนองบัวลำภู อุดรธานี",
    "2": "ตาก น่าน แพร่ ลำปาง ลำพูน นครพนม มุกดาหาร ยโสธร หนองคาย อำนาจเจริญ อุบลราชธานี",
    "3": "เชียงใหม่ เชียงราย พะเยา แม่ฮ่องสอน",
    "4A": "ประจวบคีรีขันธ์ ชุมพร นราธิวาส ปัตตานี พัทลุง ยะลา สงขลา",
    "4B": "เพชรบุรี กระบี่ ตรัง นครศรีธรรมราช พังงา ภูเก็ต ระนอง สตูล สุราษฎร์ธานี",
}
PROVINCE_GROUP = {name: group for group, names in _PROVINCES.items() for name in names.split()}
# The table is older than this province, which was part of หนองคาย until 2011.
PROVINCE_GROUP["บึงกาฬ"] = PROVINCE_GROUP["หนองคาย"]
# Districts that the table lists apart from the rest of their province.
_DISTRICTS = {
    "ตาก": ("1", "อุ้งผาง"),
    "นครศรีธรรมราช": ("4A", "เมือง ขนอม สิชล ท่าศาลา พิปูน พรหมคีรี ลานสะกา ร่อนพิบูลย์ ปากพนัง เชียรใหญ่ หัวไทร ชะอวด"),
    "สุราษฎร์ธานี": ("4A", "เมือง ท่าชนะ ไชยา ท่าฉาง คีรีรัฐนิคม พุนพิน กาญจนดิษฐ์ ดอนสัก บ้านนาเดิม บ้านนาสาร เกาะสมุย เกาะพงัน"),
}

# Internal pressure coefficient times the internal gust factor of 2.0. A closed house, then an open carport.
CLOSED, OPEN = (0.45 * 2.0, 0.30 * 2.0), (0.7 * 2.0, 0.7 * 2.0)
# Figure ข.1, largest suction on any roof strip for wind along or across the ridge.
MAIN_SUCTION = 2.0
# The windward slope turns from suction to pressure between 20 and 30 degrees.
_MAIN_PRESSURE = ((0.0, -1.3), (20.0, -1.3), (30.0, 0.5), (45.0, 0.5), (90.0, 1.3))
Curve = tuple[tuple[float, float], ...]
# Area in m² and CpCg. The area axis is logarithmic. "o" is an overhang, with its underside already included.
_FLAT: dict[str, Curve] = {
    "r": ((1, 1.87), (10, 1.5)), "s": ((9.999, 2.5), (10, 2.0)), "c": ((1, 5.45), (10, 2.0)),
    "or": ((0.1, 3.2), (10, 3.0), (50, 2.0)), "os": ((0.1, 3.2), (10, 3.0), (50, 2.0)), "oc": ((1, 5.45), (10, 3.0)),
    "+": ((1, 0.5), (10, 0.33))}
_PITCHED: dict[str, Curve] = {
    "r": ((1.3, 2.5), (10, 2.0)), "s": ((1, 4.15), (10, 2.57)), "c": ((1, 5.0), (10, 4.0)),
    "or": ((1, 1.65),), "os": ((1, 4.15),), "oc": ((1, 7.0), (10, 4.67)), "+": ((1.3, 0.8), (10, 0.5))}
_STEEP: dict[str, Curve] = {
    "r": ((1.3, 1.8), (10, 1.5)), "s": ((1, 2.07), (10, 1.87)), "c": ((1, 2.07), (10, 1.87)),
    "or": ((1, 1.8),), "os": ((1, 3.82), (10, 3.3)), "oc": ((1, 3.82), (10, 3.3)), "+": ((1, 1.6), (10, 1.43))}
CELL_MM = 200.0
PROVINCE_CHOICES = [(name, name) for name in sorted(PROVINCE_GROUP, key=lambda name: (name != REFERENCE_PROVINCE, name))]


def _text(site: dict[str, Any], key: str) -> str:
    value = site.get(key)
    if isinstance(value, dict):
        value = value.get("value")
    return " ".join(value.split()) if isinstance(value, str) else ""


def site_wind(site: Any = None) -> dict[str, Any]:
    """Speed group of the house. An unknown province takes the highest design speed and says so."""
    site = site if isinstance(site, dict) else {}
    named, district = _text(site, "province"), _text(site, "district")
    province = named.removeprefix("จังหวัด").removeprefix("จ.").strip()
    province = PROVINCE_ALIASES.get(province.lower(), province)
    district = district.removeprefix("อำเภอ").removeprefix("อ.").strip()
    if not province:
        province, district, status = REFERENCE_PROVINCE, "", "ASSUMED_REFERENCE_LOCATION"
        note = "Reference location chosen by the owner, not a surveyed site"
    elif province in PROVINCE_GROUP:
        status, note = "PROVINCE_SUPPLIED", "Province from the brief, site not surveyed"
    else:
        status, note = "UNKNOWN_PROVINCE", "Province not in table ก-1, so the highest design speed is used"
    group = PROVINCE_GROUP.get(province) or max(GROUPS, key=lambda key: math.prod(GROUPS[key]))
    if province in _DISTRICTS:
        other, names = _DISTRICTS[province]
        # Without a district the stronger of the two groups applies.
        inside = any(district.startswith(name) for name in names.split())
        if inside or not district and math.prod(GROUPS[other]) > math.prod(GROUPS[group]):
            group = other
    speed, typhoon = GROUPS[group]
    # The roof always uses open terrain. Walls and the main structure read this key. Older records do not have it.
    exposure = {"wind_exposure": OPEN_LAND} if _text(site, "wind_exposure") == OPEN_LAND else {}
    return {
        "schema": SCHEMA, "province": province, "district": district or None, "status": status, "note": note,
        "group": group, "v50_m_s": speed, "typhoon_factor": typhoon, "terrain": "A",
        "terrain_basis": "Open terrain. Clause 2.4.1 requires it up to 25 m/s and it is the safe choice above that",
        "importance": "normal", "source": SOURCE, "engineer_hold": True, **exposure,
    }


def _up(value: float) -> float:
    """Round up to 0.01 kPa, so the printed pressure is the one used."""
    return math.ceil(value * 100 - 1e-9) / 100


def _read(curve: Curve, area: float) -> float:
    """Read one curve on its logarithmic area axis."""
    if area <= curve[0][0]:
        return curve[0][1]
    for (a, first), (b, last) in zip(curve, curve[1:]):
        if area <= b:
            return first + (last - first) * math.log(area / a) / math.log(b / a)
    return curve[-1][1]


def _away(x: float, y: float, line: tuple[float, float, float, float]) -> float:
    ax, ay, bx, by = line
    dx, dy = bx - ax, by - ay
    along = min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - ax - along * dx, y - ay - along * dy)


class RoofWind:
    """Pressures on one solved roof plane in kPa, given as (down, uplift)."""

    def __init__(self, site: dict[str, Any], solved: dict[str, Any], floor: tuple[float, float]) -> None:
        """``floor`` is the earlier house policy. The main members never take less than it."""
        self.site = site
        slope = float(solved["inputs"]["slope_deg"])
        heights = [float(p[2]) / 1000 for face in solved["faces"] for p in face["vertices_mm"]]
        self.height_m = max(6.0, (min(heights) + max(heights)) / 2)
        reference = dpt_reference_pressure(
            v50_m_s=site["v50_m_s"], typhoon_factor=site["typhoon_factor"], importance=site["importance"],
            limit_state="ULS", terrain=site["terrain"], z_m=self.height_m,
            building_height_m=max(self.height_m, max(heights)), upstream_fetch_m=0.0, topography_pressure_multiplier=1.0)
        self.q_kpa, self.ce = reference["q_kn_m2"], reference["exposure_factor"]
        self.pressure_kpa = reference["effective_q_kn_m2"]
        # A single low slope is the open carport beside the house. Its underside sees the wind as well.
        self.internal = OPEN if solved["roof_family"] == "mono_pitch" else CLOSED
        hip = solved["roof_family"] == "hip"
        self.curves = ([_FLAT] if slope <= 7 else [_PITCHED] if slope <= 27 else
                       [_STEEP] if slope <= 45 and not hip else [_PITCHED, _STEEP])
        ring = [(float(p[0]), float(p[1])) for p in solved["boundary_mm"]]
        if math.dist(ring[0], ring[-1]) < 1e-6:
            ring.pop()
        wall = solved["inputs"].get("footprint_mm") or []
        self.wall = ((min(p[0] for p in wall), min(p[1] for p in wall), max(p[0] for p in wall), max(p[1] for p in wall))
                     if len(wall) == 4 else None)
        self.outer = [(*a, *b) for a, b in zip(ring, ring[1:] + ring[:1])]
        level = {(round(float(p[0]), 1), round(float(p[1]), 1)): float(p[2])
                 for face in solved["faces"] for p in face["vertices_mm"]}
        shared: dict[tuple[tuple[float, float], ...], int] = {}
        for face in solved["faces"]:
            points = [(round(float(p[0]), 1), round(float(p[1]), 1)) for p in face["vertices_mm"]]
            for a, b in zip(points, points[1:] + points[:1]):
                if a != b:
                    key = tuple(sorted((a, b)))
                    shared[key] = shared.get(key, 0) + 1
        self.lines = [(*a, *b) for (a, b), count in shared.items() if count > 1]
        self.verges = [] if hip else [
            line for line in self.outer
            if abs(level.get((round(line[0], 1), round(line[1], 1)), 0) - level.get((round(line[2], 1), round(line[3], 1)), 0)) > 1
            or any(min(_away(x, y, line) for x, y in ((r[0], r[1]), (r[2], r[3]))) < 1 for r in self.lines)]
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        least = min(max(xs) - min(xs), max(ys) - min(ys)) / 1000
        self.zone_m = max(1.0, 0.04 * least, min(0.1 * least, 0.4 * min(heights)))
        ups = next(a[1] + (b[1] - a[1]) * (min(slope, 90) - a[0]) / (b[0] - a[0])
                   for a, b in zip(_MAIN_PRESSURE, _MAIN_PRESSURE[1:]) if slope <= b[0])
        self.main = (_up(max(floor[0], (max(0.0, ups) + self.internal[0]) * self.pressure_kpa)),
                     _up(max(floor[1], (MAIN_SUCTION + self.internal[1]) * self.pressure_kpa)))

    def zone(self, x: float, y: float) -> tuple[str, bool]:
        """Corner, strip or field, and whether the point overhangs the wall."""
        if self.wall is None:
            # Without a wall line the outer strip takes the larger of both values.
            outside = min(_away(x, y, line) for line in self.outer) < self.zone_m * 1000
        else:
            outside = not (self.wall[0] <= x <= self.wall[2] and self.wall[1] <= y <= self.wall[3])
        return self._name(x, y), outside

    def _name(self, x: float, y: float) -> str:
        width = self.zone_m * 1000
        near = [line for line in self.outer if _away(x, y, line) < width]
        ridge = any(_away(x, y, line) < width for line in self.lines)
        if len({abs(a[0] - a[2]) < abs(a[1] - a[3]) for a in near}) > 1:
            return "c"
        if ridge and any(line in self.verges for line in near):
            return "c"
        return "s" if near or ridge else "r"

    def _pair(self, zone: str, outside: bool, area: float) -> tuple[float, float]:
        down = max(_read(c["+"], area) for c in self.curves) + self.internal[0]
        up = max(_read(c[zone], area) for c in self.curves) + self.internal[1]
        if outside:
            over = max(_read(c["o" + zone], area) for c in self.curves)
            up = over if self.wall else max(up, over)
        return down * self.pressure_kpa, up * self.pressure_kpa

    def at(self, x: float, y: float) -> tuple[float, float]:
        """Pressure on a small area at one point."""
        return self._pair(*self.zone(x, y), 1.0)

    def corner(self) -> tuple[float, float]:
        """Sheets and purlins: the small area value of the strongest zone."""
        rows = [self._pair("c", outside, 1.0) for outside in (False, True)]
        return _up(max(r[0] for r in rows)), _up(max(r[1] for r in rows))

    def mean(self, cells: Iterable[tuple[float, float, float]]) -> tuple[float, float]:
        """Mean pressure over the cells (x, y, m²) of one member. Each zone takes its own tributary area."""
        rows = self.spread(cells)
        total = math.fsum(row[2] for row in rows)
        return (round(math.fsum(row[2] * row[3] for row in rows) / total, 4),
                round(math.fsum(row[2] * row[4] for row in rows) / total, 4))

    def spread(self, cells: Iterable[tuple[float, float, float]]) -> list[tuple[float, float, float, float, float]]:
        """The cells x, y, m² of one member with their pressures down and up."""
        rows = [(x, y, area, self.zone(x, y)) for x, y, area in cells if area > 0]
        areas: dict[tuple[str, bool], float] = {}
        for _, _, area, key in rows:
            areas[key] = areas.get(key, 0.0) + area
        if not areas:
            raise ValueError("ROOF_SITE_WIND: a member needs a tributary area")
        found = {key: self._pair(*key, area) for key, area in areas.items()}
        return [(x, y, area, *found[key]) for x, y, area, key in rows]

    def bending(self, cells: list[tuple[float, float, float]], along: Callable[[float, float], float],
                supports: tuple[float, float]) -> tuple[float, float]:
        """Uniform pressure with the same largest moment between two supports as the zones, and never less in shear.

        ``along`` gives the position of a cell on the member. Loads outside the supports act on a cantilever.
        """
        rows = [(along(x, y), area, down, up) for x, y, area, down, up in self.spread(cells)]
        a, b = sorted(supports)

        def peak(loads: list[tuple[float, float]]) -> float:
            right = math.fsum(p * (s - a) for s, p in loads) / (b - a)
            left = math.fsum(p for _, p in loads) - right
            return max(abs(left * max(0.0, m - a) + right * max(0.0, m - b) - math.fsum(p * (m - s) for s, p in loads if s < m))
                       for m in (a + (b - a) * i / 20 for i in range(21)))

        def merged(column: int) -> list[tuple[float, float]]:
            total: dict[float, float] = {}
            for row in rows:
                total[round(row[0], 3)] = total.get(round(row[0], 3), 0.0) + row[1] * (row[column] if column else 1.0)
            return sorted(total.items())

        unit = peak(merged(0))
        return round(peak(merged(2)) / unit, 4), round(peak(merged(3)) / unit, 4)

    def record(self) -> dict[str, Any]:
        down, up = self.corner()
        return {
            "site": dict(self.site), "q_kpa": round(self.q_kpa, 4), "exposure_factor": round(self.ce, 4),
            "reference_height_m": round(self.height_m, 3), "effective_q_kpa": round(self.pressure_kpa, 4),
            "zone_width_m": round(self.zone_m, 3), "internal_cpi_cgi": list(self.internal),
            "main_kpa": list(self.main), "purlin_kpa": [down, up],
            "source": f"{SOURCE} {self.site['province']} V50 {self.site['v50_m_s']:g} m/s, terrain {self.site['terrain']}",
        }


def tent_cells(stations: list[float], index: int, ends: tuple[float, float], span: tuple[float, float],
               xy: Any) -> list[tuple[float, float, float]]:
    """Cells that one of several parallel members carries by lever arm. The end members also carry the overhang."""
    own = stations[index]
    start = stations[index - 1] if index else ends[0]
    stop = stations[index + 1] if index + 1 < len(stations) else ends[1]
    across, along = max(1, math.ceil((stop - start) / CELL_MM)), max(1, math.ceil(abs(span[1] - span[0]) / CELL_MM))
    du, dv = (stop - start) / across, (span[1] - span[0]) / along
    cells = []
    for i in range(across):
        u = start + (i + 0.5) * du
        if u < own:
            share = (u - start) / (own - start) if index else 1 + (own - u) / (stations[1] - own)
        else:
            share = (stop - u) / (stop - own) if index + 1 < len(stations) else 1 + (u - own) / (own - stations[-2])
        for j in range(along):
            x, y = xy(u, span[0] + (j + 0.5) * dv)
            cells.append((x, y, share * du * abs(dv) / 1e6))
    return cells


def tributary_mm(cells: list[tuple[float, float, float]], span: tuple[float, float]) -> float:
    return math.fsum(c[2] for c in cells) * 1e6 / abs(span[1] - span[0])
