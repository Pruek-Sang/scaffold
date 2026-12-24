"""Read-only P02 and S09 review of measured axes. All dimensions in m unless suffixed mm.

No inferred product class, design change or permission to drill. Opening checks
use the submitted clear diameter as a screening case, never as an approved bore.
"""
from __future__ import annotations

import math
from collections import defaultdict
from itertools import pairwise
from typing import Any

from shapely.geometry import LineString, Point, box

from app.services.bim_lapin.axis_distances import XYZ
from app.services.bim_lapin.pipe_axis_review import _Prism, _structural_prisms
from app.services.bim_lapin.pipe_route_review import body_distance
from app.services.calculators.branch_route import SCALE
from app.services.calculators.pipe_dimensions import SIZES
from app.services.electrical_clearance_review import floor_openings
from app.services.electrical_route_review import routed_circuits
from app.services.generators.pipe_quantities import wall_crossings

Row = dict[str, Any]

# Alternatives only. TIS 17-2561 table 2 (pipe_dimensions.PVC) supersedes
# STD-PIPE-01's thickness column. Do not infer a drainage product approval
# from the dimensions of a pressure pipe. PP-R follows STD-PIPE-02.
CASES = {
    ("PVC", 50): (("5", 1.8), ("8.5", 2.9), ("13.5", 4.3)),
    ("PVC", 100): (("5", 3.2), ("8.5", 5.2), ("13.5", 8.1)),
    ("PPR", 20): (("PN10", 1.9), ("PN20", 3.4)),
    ("PPR", 32): (("PN10", 2.9), ("PN20", 5.4)),
}


def alternatives(legs: list[Row]) -> list[Row]:
    """Show each line at its lowest straight non-vertical leg, independent of flow direction."""
    lowest: dict[str, Row] = {}
    for leg in legs:
        if leg["under"][0] is None:
            continue
        key = leg["id"]
        if key not in lowest or min(leg["under"]) < min(lowest[key]["under"]):
            lowest[key] = leg
    return [{"mark": row["mark"], "leg": row["leg"], "material": row["material"], "dn": row["dn"],
             "od": row["od"], "series": series, "wall": wall, "bore": row["od"] - 2 * wall,
             "under": min(row["under"]), "invert": min(row["under"]) + wall / 1000}
            for row in lowest.values() for series, wall in CASES.get((row["material"], row["dn"]), ())]


def _inputs(spec: Row, code: str) -> dict[str, Row]:
    return {r["target"]["mark"]: {k: v["value"] for k, v in r["values"].items()}
            for r in (spec.get("professional_inputs") or {}).get("records") or []
            if r["code"] == code and r.get("values")}


def pipe_profile(material: str | None, dn: int, given: Row) -> Row:
    """Use the Run's physical series. Historical PVC DN50 denotes the 2 inch purchase."""
    size = SIZES.get((material or "", dn))
    od = size.outside_mm if size else None
    wall = given.get("wall_mm")
    notes = []
    product = str(given.get("material") or "")
    if od is None:
        notes.append("รอวัสดุและ OD")
    if given.get("dn_mm", dn) != dn:
        notes.append("DN ไม่ตรง")
    if product and (not material or not product.upper().startswith(material.upper())):
        notes.append("ตรวจวัสดุกับแบบ")
    if wall is None or od is None or not 0 < 2 * wall < od:
        notes.append("รอความหนาที่ใช้ได้")
    return {"od": od, "wall": None if notes else wall, "product": product,
            "note": " / ".join(notes), "requested": given}


def _drive_cover(a: XYZ, b: XYZ, radius: float, site: Row | None) -> tuple[str, float | None]:
    """Clip the axis to each X3 lane. Surface and axis are linear within the clipped leg."""
    if not site or not site.get("drives"):
        return "รอขอบเขตทางรถ", None
    line = LineString([a[:2], b[:2]])
    covers: list[float] = []
    edge = False
    for lane in site["drives"]:
        x0, x1 = (x / 1000 for x in lane["x_mm"])
        y0, y1 = (y / 1000 for y in lane["y_mm"])
        if y1 <= y0 or x1 <= x0 or site.get("ground_level_mm") is None or lane.get("rise_mm") is None:
            return "รอขอบเขตและระดับทางรถ", None
        area = box(x0, y0, x1, y1)
        clipped = line.intersection(area)
        if clipped.is_empty:
            edge |= line.distance(area) <= radius
            continue
        for xy in clipped.coords:
            t = line.project(Point(xy), normalized=True)
            surface = (site["ground_level_mm"] + lane["rise_mm"] * (xy[1] - y0) / (y1 - y0)) / 1000
            covers.append(surface - (a[2] + t * (b[2] - a[2])) - radius)
    if covers:
        return "ตัดทางรถ · รอแบบป้องกัน", min(covers)
    return ("ชิดขอบทางรถ" if edge else "นอกแนว X3"), None


def leg_levels(a: XYZ, b: XYZ, profile: Row, ground: float | None, site: Row | None) -> Row:
    run = math.dist(a[:2], b[:2])
    slope = 100 * (a[2] - b[2]) / run if run else None
    od, wall = profile["od"], profile["wall"]
    road = "–"
    cover: float | None = None
    under: tuple[float | None, float | None] = (None, None)
    invert: tuple[float | None, float | None] = (None, None)
    soil: float | None = None
    if run:
        if od is not None:
            radius = od / 2000
            under = (a[2] - radius, b[2] - radius)
            if wall is not None:
                invert = (a[2] - radius + wall / 1000, b[2] - radius + wall / 1000)
            if ground is not None:
                soil = ground - max(a[2], b[2]) - radius
        if ground is not None:
            road, cover = _drive_cover(a, b, (od or 0) / 2000, site)
            if not od:
                cover = None
                road = ("แกนนอก X3 · รอ OD ตรวจขอบ" if road == "นอกแนว X3" else road + " · รอ OD")
    return {"slope": slope, "under": under, "invert": invert, "soil": soil, "road": road, "cover": cover}


def pipe_rows(pipes: list[Row], spec: Row, register: Row, site: Row | None) -> list[Row]:
    from app.services.mep_materializer import _slope_percent

    requested = _inputs(spec, "P02")
    support: dict[tuple[str, int], list[Row]] = defaultdict(list)
    for part in register.get("accessories") or []:
        if part["ref"] == "pipe_support":
            support[part["pipe_ids"][0], part["legs"][0]].append(part)
    ground = ((register.get("site_works") or {}).get("assumptions") or {}).get("ground_datum_m")
    rows = []
    for pipe in pipes:
        key, mark = pipe["id"], pipe["mark"]
        given = requested.get(key, requested.get(mark, {}))
        profile = pipe_profile(pipe["material"], pipe["diameter_mm"], given)
        target = _slope_percent(pipe.get("slope"))
        for leg, (a, b) in enumerate(pairwise(pipe["points"])):
            buried = pipe["site"] and (pipe["system"] == "drain" or (ground is not None and min(a[2], b[2]) < ground))
            values = leg_levels(a, b, profile, ground if buried else None, site)
            notes = [profile["note"]]
            if buried and values["slope"] is not None:
                if any(v is not None and v < 0 for v in (values["soil"], values["cover"])):
                    notes.append("หลังท่อสูงกว่าผิวร่าง")
                if (site and site.get("ground_level_mm") is not None and ground is not None
                        and abs(ground * 1000 - site["ground_level_mm"]) > 1):
                    notes.append("ตรวจระดับดินต่างจาก X3")
            actual = values["slope"]
            if actual is not None and pipe["system"] in ("soil", "waste", "drain"):
                if actual <= 0:
                    notes.append("ตรวจทิศทาง/ความลาด")
                # Compare elevations with a 1 mm allowance for rounded endpoints.
                for required in (target, given.get("slope_percent")):
                    if required is not None and abs(actual - required) * math.dist(a[:2], b[:2]) > 0.100001:
                        notes.append("ลาดต่างจากค่าระบุ")
                        break
            if values["soil"] is not None and "cover_mm" in given and values["soil"] * 1000 < given["cover_mm"]:
                notes.append("คลุมน้อยกว่าค่าระบุ")
            parts = support[key, leg]
            rows.append({**values, **profile, "id": key, "mark": mark, "system": pipe["system"],
                         "material": pipe["material"], "dn": pipe["diameter_mm"], "leg": leg + 1,
                         "start": a, "end": b, "target": target, "supports": len(parts) if parts else None,
                         "spacing": min((p["spacing_limit_m"] * 1000 for p in parts), default=None),
                         "note": " / ".join(n for n in notes if n)})
    return rows

def _body_hits(points: list[XYZ], radius: float, bodies: list[_Prism]) -> list[tuple[_Prism, XYZ]]:
    """Keep one witness per uninterrupted run through a solid, including OD-only contacts."""
    found: list[tuple[_Prism, XYZ]] = []
    for body in bodies:
        inside = False
        for a, b in pairwise(points):
            if (min(a[2], b[2]) > body.top + radius or max(a[2], b[2]) < body.bottom - radius):
                inside = False
                continue
            path = Point(a[:2]) if a[:2] == b[:2] else LineString([a[:2], b[:2]])
            if path.distance(body.footprint) > radius:
                inside = False
                continue
            gap, p, _ = body_distance(a, b, body)
            if gap <= radius + 1e-9 and not inside:
                found.append((body, p))
            # At a slab rim the XY and Z gaps can each be less than the radius
            # yet the elbow clears the solid, so the next leg is a new hit.
            dz = max(body.bottom - b[2], b[2] - body.top, 0.)
            inside = math.hypot(body.footprint.distance(Point(b[:2])), dz) <= radius + 1e-9
    return found


def opening_rows(pipes: list[Row], spec: Row, electrical: Row, scene: Row, hits: list[Row]) -> list[Row]:
    """Wall witnesses, actual slab volumes and service risers. A candidate is never a drilling order."""
    geometry = spec["architecture_geometry"]
    levels = {f["floor_number"]: float(f["level_z_m"]) for f in geometry["floors"]}
    requests = _inputs(spec, "S09")
    bodies = [b for b in _structural_prisms(scene) if b.category != "ceilings"]
    axes: dict[str, list[XYZ]] = {p["id"]: p["points"] for p in pipes if p["site"]}
    sizes: dict[str, float | None] = {}
    marks: dict[str, str] = {}
    for pipe in pipes:
        size = SIZES.get((pipe["material"], pipe["diameter_mm"]))
        sizes[pipe["id"]] = size.outside_mm if size else None
        marks[pipe["id"]] = pipe["mark"]
    for circuit in routed_circuits(electrical):
        for i, segment in enumerate(circuit["branch_route"]["segments"], 1):
            key = f"{circuit['circuit_id']}/{i}"
            axes[key] = [(p[0] / SCALE, p[1] / SCALE, p[2] / SCALE) for p in (segment["from"], segment["to"])]
            marks[key] = key
            sizes[key] = None  # Conduit nominal sizes are not product ODs.
    rows: list[Row] = []

    def add(code: str, mark: str, xyz: XYZ, host: str, kind: str, od: float | None,
            level: int | None = None, detail: str = "") -> None:
        if level is None and levels:
            level = min(levels, key=lambda k: abs(levels[k] - xyz[2]))
        ffl = levels.get(level) if level is not None else None
        given = requests.get(code, {})
        opening = given.get("opening_mm")
        gap = (opening - od) / 2 if opening is not None and od else None
        mismatch = any(k in given and abs(given[k] - v) > 0.001 for k, v in zip(
            ("x_m", "y_m", "z_m"), xyz, strict=True))
        notes = ["ห้ามเจาะ"]
        if kind.startswith("เขตห้ามเจาะ"):
            notes.append("ส่งโครงสร้าง")
        if mismatch:
            notes.append("XYZ ต่างจากข้อมูลช่อง")
        if gap is not None and gap <= 0:
            notes.append("ขนาดไม่พอ")
        if not given.get("fire_seal"):
            notes.append("รอกันไฟ/กันน้ำ")
        if not given.get("trim_bars"):
            notes.append("รอเหล็กรอบช่อง")
        rows.append({"code": code, "mark": mark, "xyz": xyz, "host": host, "kind": kind, "od": od,
                     "floor": level, "offset": xyz[2] - ffl if ffl is not None else None,
                     "opening": opening, "gap": gap, "given": given, "detail": detail,
                     "note": " / ".join(notes)})

    extra_hits = wall_crossings(geometry, axes) if axes else []
    for hit in [*hits, *extra_hits]:
        key = hit["pipe"]
        xyz = (hit["x"], hit["y"], hit["z"])
        host = " / ".join(hit["walls"])
        code = f"{marks[key]}@{host}:" + ",".join(f"{v:.6f}" for v in xyz)
        add(code, marks[key], xyz, host, hit["kind"], sizes[key], hit["level"])
    for pipe in pipes:
        od = sizes[pipe["id"]]
        for body, xyz in _body_hits(pipe["points"], (od or 0) / 2000, bodies):
            mark = pipe["mark"]
            code = f"{mark}@{body.identity}:" + ",".join(f"{v:.6f}" for v in xyz)
            kind = "ตรวจพื้น" if body.category == "slabs" else "เขตห้ามเจาะ " + body.category
            add(code, mark, xyz, body.identity, kind, od)
    slots = floor_openings(electrical, geometry)
    for slot in slots:
        level = slot["floor_number"]
        x, y, z = slot["x_m"], slot["y_m"], slot["level_m"]
        key = slot["id"] if len(slots) == 1 else f"{slot['id']}@F{level}"
        coords = (x, y, z - (slot["thickness_m"] or 0) / 2)
        sizes_text = ", ".join(f"{n}×DN{d:g}" for d, n in slot["conduits"])
        add(key, slot["id"], coords, f"F{level}", "ช่องไฟฟ้า", None, level,
            sizes_text + " · รอ OD และระยะจัดกลุ่ม · " + ", ".join(slot["circuits"]))
    return rows
