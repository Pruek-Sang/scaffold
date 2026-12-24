"""Compare the surface of every branch conduit with concrete beams and water pipes, leg by leg.

The review only reads frozen axes. It reports a meeting and never moves a route or permits a hole in a
beam. Conduit sizes are nominal because no conduit product is selected. A pipe without a dimension
series also uses its nominal size and says so. A body without a level is counted as not checked.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from itertools import pairwise
from typing import Any

from shapely.geometry import LineString

from app.services.calculators.branch_route import RISER_ID, SCALE
from app.services.electrical_route_review import route_legs, routed_circuits

XYZ = tuple[float, float, float]
TOUCH_M = 1e-6


def pipe_outside_mm(spec: dict[str, Any], material: Any, dn: float) -> tuple[float, bool]:
    """Outside size from the pipe series of this Run, or the nominal size when there is none."""
    from app.services.calculators.pipe_dimensions import PROFILE, pipe_size

    if spec.get("pipe_dimension_profile") == PROFILE:
        try:
            return pipe_size(material, dn).outside_mm, True
        except ValueError:
            pass
    return float(dn), False


def water_axes(input_data: Any) -> dict[str, Any]:
    """Measured pipe axes of this Run, in the building and on the site, with the source of each size."""
    from app.services.bim_lapin.sanitary_coordination import sanitary_coordination
    from app.services.sanitary_site_works import drafted_site_works

    calc = (input_data.calc_results or {}).get("sanitary")
    register = (calc or {}).get("route_measurements")
    if not register:
        return {"pipes": [], "unchecked": [], "available": False}
    spec = input_data.spec_json
    geometry = spec["architecture_geometry"]
    ledger = (getattr(input_data, "house_ledger", None) or {}).get("sanitary") or {}
    model = sanitary_coordination(
        geometry, str(input_data.design_run_id), str(geometry.get("spec_id") or input_data.spec_id),
        calc, ledger.get("pipe_routes"))
    pipes, unchecked = [], sorted(model["schematic_ids"])
    for row in model["pipes"]:
        if row["basis"] != "source_xyz_centerline":
            unchecked.append(row["id"])
            continue
        size, measured = pipe_outside_mm(spec, row["material"], row["dn_mm"])
        pipes.append({"id": row["id"], "system": row["system"], "outside_mm": size, "outside_known": measured,
                      "points": [tuple(p) for p in row["points"]], "site": False})
    for row in (drafted_site_works(register) or {}).get("pipes", []):
        size, measured = pipe_outside_mm(spec, row["material"], row["diameter_mm"])
        pipes.append({"id": row["id"], "system": row["system"], "outside_mm": size, "outside_known": measured,
                      "points": [tuple(p) for p in row["points"]], "site": True})
    return {"pipes": pipes, "unchecked": unchecked, "available": True}


def _apart(a: XYZ, b: XYZ, low: Iterable[float], high: Iterable[float], need: float) -> bool:
    """A quick box test. Only pairs closer than the two radii need the exact distance."""
    return any(max(p, q) + need < lo or min(p, q) - need > hi for p, q, lo, hi in zip(a, b, low, high, strict=True))


def _beams(geometry: dict[str, Any]) -> list[tuple[dict[str, Any], Any, XYZ, XYZ]]:
    from app.services.bim_lapin.pipe_axis_review import _Prism

    rows = []
    for beam in (geometry.get("ancillary_geometry") or {}).get("beams_v2") or []:
        axis = LineString([(beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"])])
        top = float(beam["top_z_m"])
        body = _Prism("beams", str(beam["id"]), axis.buffer(beam["width_m"] / 2, cap_style="flat"),
                      top - float(beam["depth_m"]), top)
        x0, y0, x1, y1 = body.footprint.bounds
        rows.append((beam, body, (x0, y0, body.bottom), (x1, y1, body.top)))
    return rows


def conduit_meets(electrical: dict[str, Any], geometry: dict[str, Any], water: dict[str, Any]) -> list[dict[str, Any]]:
    """One row for each conduit leg and body whose surfaces touch or overlap, at the closest point."""
    from app.services.bim_lapin.axis_distances import prism_distance, segment_distance
    from app.services.bim_lapin.pipe_axis_review import _intersection

    beams = _beams(geometry)
    pipe_legs = []
    for pipe in water["pipes"]:
        for c, d in pairwise(pipe["points"]):
            low = (min(c[0], d[0]), min(c[1], d[1]), min(c[2], d[2]))
            pipe_legs.append((pipe, c, d, low, (max(c[0], d[0]), max(c[1], d[1]), max(c[2], d[2]))))
    found: dict[tuple[str, str, str], dict[str, Any]] = {}

    def keep(leg: dict[str, Any], kind: str, other: str, a: XYZ, b: XYZ, clear: float, p: XYZ, q: XYZ,
             **facts: Any) -> None:
        if clear > TOUCH_M:
            return
        key = (leg["id"], kind, other)
        row = found.setdefault(key, {
            "leg_id": leg["id"], "circuit_id": leg["circuit_id"], "kind": kind, "other_id": other,
            "clearance_mm": math.inf, "upright": False, "level": False, **facts})
        row["upright"] = row["upright"] or a[:2] == b[:2]
        row["level"] = row["level"] or a[2] == b[2]
        if clear * 1000 < row["clearance_mm"]:
            row.update(clearance_mm=round(clear * 1000, 1), xyz_m=p, other_xyz_m=q)

    for circuit in routed_circuits(electrical):
        radius = float(circuit["conduit_size_mm"]) / 2000
        for leg in route_legs(circuit, electrical):
            leg = {**leg, "id": f"{leg['circuit_id']}:{leg['number']}"}
            points = [(p[0] / SCALE, p[1] / SCALE, p[2] / SCALE) for p in leg["path"]]
            for a, b in pairwise(points):
                for beam, body, low, high in beams:
                    if _apart(a, b, low, high, radius):
                        continue
                    gap, p, q = prism_distance(a, b, body, _intersection(a, b, body))
                    keep(leg, "beam", str(beam["id"]), a, b, gap - radius, p, q,
                         name=str(beam.get("beam_code") or beam["id"]), floor_number=int(beam["floor_number"]),
                         bottom_m=body.bottom, top_m=body.top, axis_inside=False)
                    if gap <= TOUCH_M:
                        found[leg["id"], "beam", str(beam["id"])]["axis_inside"] = True
                for pipe, c, d, low, high in pipe_legs:
                    need = radius + pipe["outside_mm"] / 2000
                    if _apart(a, b, low, high, need):
                        continue
                    gap, p, q = segment_distance(a, b, c, d)
                    keep(leg, "pipe", pipe["id"], a, b, gap - need, p, q, name=pipe["id"], system=pipe["system"],
                         outside_mm=pipe["outside_mm"], outside_known=pipe["outside_known"], site=pipe["site"])
    return sorted(found.values(), key=lambda r: (r["kind"], r.get("floor_number", 0), r["name"], r["other_id"], r["leg_id"]))


def meet_summary(meets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row for each beam or pipe, with its circuits and the closest place."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in meets:
        groups[row["kind"], row["other_id"]].append(row)
    return [{**min(rows, key=lambda r: r["clearance_mm"]),
             "circuits": sorted({r["circuit_id"] for r in rows}), "legs": sorted({r["leg_id"] for r in rows}),
             "upright": any(r["upright"] for r in rows), "level": any(r["level"] for r in rows)}
            for rows in groups.values()]


def floor_openings(electrical: dict[str, Any], geometry: dict[str, Any]) -> list[dict[str, Any]]:
    """Every storey slab that the riser goes through. The opening itself has no source yet."""
    rows = []
    for floor in sorted(geometry["floors"], key=lambda f: f["floor_number"]):
        level = float(floor["level_z_m"])
        through = [c for c in routed_circuits(electrical) if (riser := c["branch_route"]["riser"])
                   and riser["from_z"] / SCALE < level < riser["to_z"] / SCALE]
        if through:
            x, y = (v / SCALE for v in through[0]["branch_route"]["panel"][:2])
            sizes: dict[float, int] = defaultdict(int)
            for circuit in through:
                sizes[float(circuit["conduit_size_mm"])] += 1
            rows.append({"id": RISER_ID, "floor_number": floor["floor_number"], "level_m": level, "x_m": x, "y_m": y,
                         "thickness_m": floor.get("slab_thickness_m"), "circuits": [c["circuit_id"] for c in through],
                         "conduits": [(size, sizes[size]) for size in sorted(sizes)]})
    return rows


def meet_limits(water: dict[str, Any]) -> list[str]:
    """What this comparison cannot say."""
    rows = ["ท่อร้อยสายใช้ขนาดเรียกแทนขนาดนอก รอเลือกยี่ห้อ ยังไม่เผื่อข้อต่อ แคลมป์ และฉนวนท่อน้ำ",
            "ค่าติดลบคือระยะที่ผิวซ้อนกันน้อยที่สุด ศูนย์คือผิวแตะกัน ทั้งสองกรณีต้องแก้",
            "ไม่มีชื่อในตารางหมายถึงไม่พบจากแกนและขนาดที่มี ไม่ใช่การรับรองว่าปลอดการชน",
            "ห้ามเจาะคานเพื่อให้ผ่าน ต้องเลื่อนแนวหรือรอวิศวกรโครงสร้าง"]
    if not water["available"]:
        rows.append("ยังไม่ได้เทียบท่อน้ำ เพราะ Run นี้ไม่มีทะเบียนแนวท่อน้ำ")
    if water["unchecked"]:
        rows.append(f"ท่อน้ำที่ไม่มีระดับครบ {len(water['unchecked'])} เส้น ยังไม่ได้เทียบ")
    nominal = sum(1 for p in water["pipes"] if not p["outside_known"])
    if nominal:
        rows.append(f"ท่อน้ำ {nominal} เส้นใช้ขนาดเรียก เพราะไม่มีขนาดนอกของวัสดุนั้น")
    return rows
