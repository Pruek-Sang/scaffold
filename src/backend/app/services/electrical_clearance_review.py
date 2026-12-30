"""Compare the surface of every branch conduit with floor beams, roof beams and water pipes, leg by leg.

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
PLATE_FACE_MM = 15.0  # A wall plate stands this close to its wall. A plan mark stands farther out.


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
    """The floor beams, and the ring beams and steel tie beams under the roof. `roof` tells them apart."""
    from app.services.bim_lapin.pipe_axis_review import _Prism
    from app.services.calculators.roof_beam_boxes import roof_beam_bodies

    rows = []
    floor = (geometry.get("ancillary_geometry") or {}).get("beams_v2") or []
    for beam in (*floor, *({**b, "roof": True} for b in roof_beam_bodies(geometry))):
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
                         roof=bool(beam.get("roof")), bottom_m=body.bottom, top_m=body.top, axis_inside=False)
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


def meet_counts(meets: list[dict[str, Any]]) -> dict[str, int]:
    """How many beams and pipes the conduits of a Run touch, for the file details of E4 and any other document."""
    met = {(row["kind"], bool(row.get("roof")), row["other_id"]) for row in meets}
    return {"conduit_floor_beam_meets": sum(kind == "beam" and not roof for kind, roof, _ in met),
            "conduit_roof_beam_meets": sum(kind == "beam" and roof for kind, roof, _ in met),
            "conduit_pipe_meets": sum(kind == "pipe" for kind, _, _ in met)}


def wall_beside(at: tuple[float, float], room_id: str, geometry: dict[str, Any]) -> dict[str, Any] | None:
    """The nearest wall of the same storey, the rooms it stands between and the distance to its face.

    Zero means the axis is inside the wall. It names a place to look at and does not allow cutting that wall.
    """
    rooms = {str(room["id"]): room for room in geometry.get("rooms") or []}
    floor = (rooms.get(room_id) or {}).get("floor_id")
    walls = [wall for wall in geometry.get("walls") or [] if floor is None or wall.get("floor_id") == floor]
    near: list[tuple[float, dict[str, Any]]] = []
    for wall in walls:
        (x0, y0), (x1, y1) = ((float(wall[f"{k}_x_m"]), float(wall[f"{k}_y_m"])) for k in ("start", "end"))
        dx, dy = x1 - x0, y1 - y0
        if not (dx or dy):
            continue
        t = min(1., max(0., ((at[0] - x0) * dx + (at[1] - y0) * dy) / (dx * dx + dy * dy)))
        off = math.dist(at, (x0 + t * dx, y0 + t * dy)) - float(wall.get("thickness_m") or 0) / 2
        near.append((round(max(0., off) * 1000, 1), wall))
    if not near:
        return None
    gap = min(row[0] for row in near)
    sides = {str(rooms[str(wall["room_id"])]["name"]) for off, wall in near
             if off == gap and str(wall.get("room_id")) in rooms}
    return {"rooms": sorted(sides), "gap_mm": gap}


def conduits_below_ceiling(electrical: dict[str, Any], geometry: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Level pieces that would be seen in a room under its finished ceiling. None when the Run froze no ceiling.

    The router leaves such a piece only where a pipe, a beam or the device itself closes every covered way. A wall
    recess or a surface conduit is a decision for site coordination, so the row asks for it and proposes nothing.
    """
    from app.services.calculators.conduit_detour import RADIUS, TICKS_PER_MM, read_rooms, shown

    ceilings = (electrical.get("branch_obstacles") or {}).get("ceilings")
    if ceilings is None:
        return None
    zones = list(zip(ceilings, read_rooms(electrical["branch_obstacles"]), strict=True))
    names = {str(room["id"]): str(room["name"]) for room in geometry.get("rooms") or []}
    rows = []
    for circuit in routed_circuits(electrical):
        for leg in route_legs(circuit, electrical):
            for a, b in pairwise(leg["path"]):
                met = [ceiling for ceiling, zone in zones if shown(a, b, zone)]
                if not met:
                    continue
                middle = [(p + q) / 2 for p, q in zip(a, b, strict=True)]
                # The room of the piece itself, before a neighbour that only touches its envelope.
                home = min(met, key=lambda r: (not all(r["box"][i] <= middle[i] <= r["box"][i + 3] for i in (0, 1)),
                                               -r["box"][5]))
                under = home["box"][5] - home["board_mm"] * TICKS_PER_MM - (a[2] - RADIUS)
                rows.append({
                    "leg_id": f"{leg['circuit_id']}:{leg['number']}", "circuit_id": leg["circuit_id"],
                    "from": leg["from"], "to": leg["to"],
                    "wall": wall_beside((middle[0] / SCALE, middle[1] / SCALE), str(home["room_id"]), geometry),
                    "room_id": home["room_id"], "room": names.get(str(home["room_id"]), str(home["room_id"])),
                    "xyz_m": (middle[0] / SCALE, middle[1] / SCALE, a[2] / SCALE),
                    "length_mm": round(math.dist(a, b) / TICKS_PER_MM, 1),
                    "below_ceiling_mm": round(under / TICKS_PER_MM, 1)})
    return sorted(rows, key=lambda r: (r["circuit_id"], r["xyz_m"]))


def conduits_in_open_air(electrical: dict[str, Any], geometry: dict[str, Any]) -> list[dict[str, Any]]:
    """Level pieces over an outdoor room where neither a storey nor an eave covers them."""
    from app.services.calculators.conduit_detour import TICKS_PER_MM
    from app.services.calculators.terrace_deck import open_to_sky

    rows = []
    for room in open_to_sky(geometry):
        for circuit in routed_circuits(electrical):
            level = [LineString([[v / TICKS_PER_MM for v in p[:2]] for p in (a, b)])
                     for leg in route_legs(circuit, electrical) for a, b in pairwise(leg["path"])
                     if a[2] == b[2] and a[2] / TICKS_PER_MM > room["level_mm"]]
            length = math.fsum(line.intersection(room["bare"]).length for line in level)
            if length > 10:
                rows.append({"circuit_id": circuit["circuit_id"], "room_id": room["room_id"], "length_mm": round(length, 1)})
    return rows


def open_air_note(electrical: dict[str, Any], geometry: dict[str, Any]) -> list[str]:
    rows = conduits_in_open_air(electrical, geometry)
    if not rows:
        return []
    circuits = ", ".join(dict.fromkeys(row["circuit_id"] for row in rows))
    return [f"วงจร {circuits} มีท่อแนวราบผ่านเหนือพื้นที่เปิดโล่งไม่มีหลังคา "
            f"รวม {math.fsum(row['length_mm'] for row in rows) / 1000:.2f} ม. ต้องย้ายแนวก่อนใช้"]


def plan_anchors(electrical: dict[str, Any], geometry: dict[str, Any]) -> list[tuple[str, float, int]]:
    """Wall devices whose conduit ends at the plan mark in front of the wall: type, distance to the face, count.

    The mark keeps the plan readable. It is neither a box in the wall nor proof that the wall may be cut.
    """
    walls = {str(wall["id"]): wall for wall in geometry.get("walls") or [] if wall.get("id")}
    count: dict[tuple[str, float], int] = defaultdict(int)
    for device in electrical.get("coordination_devices") or []:
        wall = walls.get(str(device.get("host_wall_id")))
        if wall is None or device["type"] not in {"receptacle", "switch"}:
            continue
        (x0, y0), (x1, y1) = ((float(wall[f"{k}_x_m"]), float(wall[f"{k}_y_m"])) for k in ("start", "end"))
        across = abs((x1 - x0) * (float(device["y_m"]) - y0) - (y1 - y0) * (float(device["x_m"]) - x0))
        gap = (across / math.dist((x0, y0), (x1, y1)) - float(wall["thickness_m"]) / 2) * 1000
        if gap > PLATE_FACE_MM:
            count[device["type"], round(gap)] += 1
    return [(kind, gap, n) for (kind, gap), n in sorted(count.items())]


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
