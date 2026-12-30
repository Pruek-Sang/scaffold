"""Bathroom plan and wall elevations of PIPE-LAYOUT.

The views read the frozen fixtures, openings, ceilings and connection points of one Run. They do not move a
fixture, a pipe or a level. A value that the Run does not hold is named as missing and is not drawn.
"""
from __future__ import annotations

import math
from copy import deepcopy
from itertools import pairwise
from typing import Any

from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.clearance_geometry import PRELIMINARY_PLATE_MM
from app.services.calculators.pipe_dimensions import SIZES
from app.services.exhaust_fans import FAN
from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_table,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.house_locator import (
    LocatorTarget,
    build_house_locator_context,
    draw_chrome_house_locator,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.sanitary_route_model import SanitaryRouteModel, SanitarySegment
from app.services.generators.site_works_sheet import _Labels
from app.services.generators.wet_room_details import detail_for, drain_fall, floor_notes, number, service_notes
from app.services.sanitary_fixture_bodies import body_boxes, read_layout

TEXT = 10.5
SCALES = (20, 25, 30, 40, 50, 75, 100)
JOIN_M = 0.001
# Clockwise from the back wall. A person inside the room faces the wall that is drawn.
SIDES = ("A", "B", "C", "D")
WALL_NAMES = {"A": "ผนัง A (หลังสุขภัณฑ์)", "B": "ผนัง B", "C": "ผนัง C", "D": "ผนัง D"}
KINDS = {"water_closet": "โถสุขภัณฑ์", "lavatory": "อ่างล้างหน้า", "shower": "พื้นที่อาบน้ำ", "floor_drain": "ตะแกรงพื้น"}
SHAPES = {"PRODUCT_SIZE": "ตามผลิตภัณฑ์", "PRODUCT_SIZE_ASSUMED_LEVEL": "ตามรุ่น ระดับสมมติ", "ASSUMED_BOX": "สมมติ"}
SYSTEMS = {"supply_cold": "น้ำดี", "drainage": "น้ำทิ้ง"}
_PIPES = {"supply_cold": {"supply"}, "drainage": {"drain", "soil", "waste"}}
Rect = tuple[float, float, float, float]
# A new Run holds this record. The wall sheets of an earlier Run stay as they were issued.
WALL_VIEWS = "devices-pipes/2"  # Version 2 also states how far each pipe stands from the wall.
# Pipes that stand farther from the finished face are not part of the drawn wall.
WALL_REACH_M = 0.35
_PLATE = (PRELIMINARY_PLATE_MM["width_mm"] / MM_PER_M, PRELIMINARY_PLATE_MM["height_mm"] / MM_PER_M)
# Face width and height. A heater without a product size in the Run is drawn as a point.
WALL_DEVICES: dict[str, tuple[float, float] | None] = {
    "switch": _PLATE, "receptacle": _PLATE, "water_heater": None,
    "ventilation_fan": (FAN["size_mm"]["width"] / MM_PER_M, FAN["size_mm"]["height"] / MM_PER_M)}


def _on_wall(clear: Rect, side: str, x: float, y: float) -> tuple[float, float]:
    """Distance along the wall from the left hand of the viewer, and distance out from its finished face."""
    x0, y0, x1, y1 = clear
    return {"A": (x - x0, y1 - y), "B": (y1 - y, x1 - x), "C": (x1 - x, y - y0), "D": (y - y0, x - x0)}[side]


def _length(clear: Rect, side: str) -> float:
    return clear[2] - clear[0] if side in "AC" else clear[3] - clear[1]


def _wall_sides(clear: Rect, walls: list[dict[str, Any]], finish: float) -> dict[str, dict[str, Any]]:
    """Name the side of the room on which each wall of the storey stands."""
    found = {}
    for wall in walls:
        ends = [(float(wall[f"{k}_x_m"]), float(wall[f"{k}_y_m"])) for k in ("start", "end")]
        half = float(wall.get("thickness_m") or 0.15) / 2
        for side in SIDES:
            (t0, out0), (t1, out1) = (_on_wall(clear, side, *p) for p in ends)
            overlap = min(max(t0, t1), _length(clear, side)) - max(min(t0, t1), 0.0)
            if overlap > 0.05 and all(abs(out + half + finish) <= 0.03 for out in (out0, out1)):
                found[str(wall["id"])] = {"side": side, "wall": wall, "half_m": half}
    return found


def _openings(clear: Rect, openings: list[dict[str, Any]], hosts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    from app.services.electrical_placement_model import _room_door_sweeps

    rows: list[dict[str, Any]] = []
    for opening in openings:
        host = hosts.get(str(opening["wall_segment_id"]))
        if host is None:
            continue
        wall, side = host["wall"], host["side"]
        start = (float(wall["start_x_m"]), float(wall["start_y_m"]))
        end = (float(wall["end_x_m"]), float(wall["end_y_m"]))
        size = math.dist(start, end)
        near = float(opening["position_along_wall_m"])
        stations = [near, near + float(opening["width_m"])]
        t0, t1 = sorted(_on_wall(clear, side, *(start[i] + (end[i] - start[i]) * s / size for i in (0, 1)))[0]
                        for s in stations)
        if min(t1, _length(clear, side)) - max(t0, 0.0) <= 0.05:
            continue
        # Two rooms may hold the same door on twin walls.
        if any(r["side"] == side and abs(r["t0"] - t0) < 0.02 and abs(r["t1"] - t1) < 0.02 for r in rows):
            continue
        sill = float(opening.get("sill_height_m") or 0)
        sweep = None
        if opening["opening_type"] == "door":
            shapes = next(iter(_room_door_sweeps([wall], [opening]).values()), [])
            if shapes:
                sweep = [(x / MM_PER_M, y / MM_PER_M) for x, y in shapes[0].exterior.coords]
        rows.append({"id": str(opening["id"]), "kind": opening["opening_type"], "side": side, "t0": t0, "t1": t1,
                     "bottom_m": sill, "top_m": sill + float(opening["height_m"]), "sweep_m": sweep})
    return sorted(rows, key=lambda r: (r["side"], r["t0"], r["bottom_m"]))


def _ceilings(spec: dict[str, Any], geometry: dict[str, Any], spec_id: str) -> dict[str, Any]:
    """Return the ceiling finish of each room, when this Run holds one."""
    from app.services.generators.ceiling_finish_model import bind_spec_ceiling_finishes, read_ceiling_finish

    if not isinstance(spec.get("architecture"), dict) or "ceiling_finishes" not in spec["architecture"]:
        return {}
    floors: list[dict[str, Any]] = [{"floor_id": str(f["id"]), "rooms": [
        deepcopy(dict(r)) for r in geometry["rooms"] if str(r["floor_id"]) == str(f["id"])]} for f in geometry["floors"]]
    bind_spec_ceiling_finishes(floors, spec, spec_id=spec_id)
    return {str(room["id"]): finish for floor in floors for room in floor["rooms"]
            if (finish := read_ceiling_finish(room, floor["floor_id"], spec_id=spec_id)) is not None}


def _ceiling_line(finish: Any, clear: Rect, side: str) -> list[tuple[float, float, float]]:
    """Ceiling height along one wall as start, end and height in metres. Beam drops give more than one part."""
    from app.services.generators.ceiling_finish_model import finish_height_at

    size = _length(clear, side)
    stations = {0.0, size}
    for drop in finish.drops:
        for x, y in drop.outline_mm:
            t = _on_wall(clear, side, x / MM_PER_M, y / MM_PER_M)[0]
            if 0.0 < t < size:
                stations.add(round(t, 4))
    x0, y0, x1, y1 = clear
    inset = 0.01
    parts: list[tuple[float, float, float]] = []
    ordered = sorted(stations)
    for a, b in pairwise(ordered):
        t = (a + b) / 2
        x, y = {"A": (x0 + t, y1 - inset), "B": (x1 - inset, y1 - t),
                "C": (x1 - t, y0 + inset), "D": (x0 + inset, y0 + t)}[side]
        height = finish_height_at(finish, (x * MM_PER_M, y * MM_PER_M))[0] / MM_PER_M
        if parts and abs(parts[-1][2] - height) < 1e-6:
            parts[-1] = (parts[-1][0], b, height)
        else:
            parts.append((a, b, height))
    return parts


def _validate_port_register(
    layout: list[dict[str, Any]], ports: list[dict[str, Any]], run_id: str,
) -> None:
    """Keep both drawings on one fixture register. Never infer a port from its printed tag."""
    fixtures = {row["fixture_id"]: row for row in layout}
    if len(fixtures) != len(layout):
        raise ValueError("Repeated fixture in the frozen layout")
    seen: set[tuple[str, str]] = set()
    for port in ports:
        fixture_id, system = port["fixture_id"], port["system"]
        fixture = fixtures.get(fixture_id)
        if fixture is None or system not in _PIPES or (fixture_id, system) in seen:
            raise ValueError(f"Unresolved or repeated fixture port {fixture_id} {system}")
        seen.add((fixture_id, system))
        if (port.get("design_run_id", run_id) != run_id
                or port.get("floor_number", fixture["floor_number"]) != fixture["floor_number"]
                or port.get("tag") != fixture["tag"]):
            raise ValueError(f"Fixture port does not match its Run, floor or tag: {fixture_id} {system}")
        if any(number(port.get(field)) is None for field in ("x_m", "y_m")):
            raise ValueError(f"Invalid fixture port XY: {fixture_id} {system}")


def _port_end(
    port: dict[str, Any], segments: list[SanitarySegment],
) -> tuple[SanitarySegment | None, int, float | None, bool]:
    """Match a complete XYZ trace to one port. Never break a tie using display order."""
    z = number(port.get("z_m"))
    if z is None:
        return None, 0, None, False
    spot = (port["x_m"], port["y_m"], z)
    candidates: list[tuple[float, SanitarySegment, int]] = []
    for segment in segments:
        if segment.fixture_id != port["fixture_id"] or segment.system_class not in _PIPES[port["system"]]:
            continue
        levels = segment.elevations_m
        if (not levels or len(segment.points) < 2 or len(levels) != len(segment.points)
                or any(number(level) is None for level in levels)):
            continue
        for index in (0, -1):
            elevation = levels[index]
            if elevation is not None:
                distance = math.dist(spot, (*segment.points[index], elevation))
                candidates.append((distance, segment, index))
    if not candidates:
        return None, 0, None, False
    gap, pipe, end = min(candidates, key=lambda candidate: candidate[0])
    ambiguous = sum(distance <= JOIN_M for distance, _, _ in candidates) > 1
    return (None if ambiguous or gap > JOIN_M else pipe), end, gap, ambiguous


def _ports(room: dict[str, Any], register: dict[str, Any], model: SanitaryRouteModel) -> list[dict[str, Any]]:
    """Join each declared connection point to the end of its own pipe."""
    tags = {row["fixture_id"]: row for row in room["fixtures"]}
    rows = []
    for port in register.get("fixture_ports") or []:
        fixture = tags.get(port["fixture_id"])
        if fixture is None:
            continue
        spot = (port["x_m"], port["y_m"])
        pipe, _, gap, ambiguous = _port_end(port, model.segments)
        size = SIZES.get((pipe.material, pipe.diameter_mm)) if pipe else None
        hung = {side: _on_wall(room["clear_m"], side, spot[0], spot[1]) for side in SIDES}
        near = min(SIDES, key=lambda s: round(hung[s][1], 3))
        if fixture["kind"] in ("water_closet", "lavatory"):
            near = fixture["side"]
        rows.append({
            **port, "kind": fixture["kind"], "side": near, "along_m": hung[near][0], "out_m": hung[near][1],
            "left_m": hung["A"][0], "back_m": hung["A"][1],
            "pipe": pipe.display_id or pipe.segment_id if pipe else None,
            "diameter_mm": pipe.diameter_mm if pipe else None, "gap_m": gap,
            "joined": pipe is not None, "ambiguous": ambiguous,
            "outside_mm": size.outside_mm if size else None,
        })
    return rows


def _wall_devices(room: dict[str, Any], devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Put each wall device of the room on the wall that it faces, at its frozen position and height."""
    rows = []
    for device in devices:
        if str(device.get("room_id")) != room["room_id"] or device["type"] not in WALL_DEVICES:
            continue
        spots = {side: _on_wall(room["clear_m"], side, float(device["x_m"]), float(device["y_m"])) for side in SIDES}
        normal = device.get("inward_normal_xy")
        if normal:
            facing = {"A": (0, -1), "B": (-1, 0), "C": (0, 1), "D": (1, 0)}
            side = max(SIDES, key=lambda s: facing[s][0] * float(normal[0]) + facing[s][1] * float(normal[1]))
        else:
            side = min(SIDES, key=lambda s: round(spots[s][1], 3))
        height = number(device.get("mounting_height_m"))
        rows.append({"label": device["label"], "type": device["type"], "side": side, "along_m": spots[side][0],
                     "height_m": height, "size_m": WALL_DEVICES[device["type"]]})
    return sorted(rows, key=lambda r: r["label"])


def _clip(a: tuple[float, float], b: tuple[float, float], width: float, height: float) -> tuple[float, float, float, float] | None:
    """Part of a line that lies on the wall, or None."""
    low, high = 0.0, 1.0
    for start, end, limit in ((a[0], b[0], width), (a[1], b[1], height)):
        step = end - start
        if abs(step) < 1e-9:
            if not 0.0 <= start <= limit:
                return None
            continue
        near, far = sorted((-start / step, (limit - start) / step))
        low, high = max(low, near), min(high, far)
    if high <= low:
        return None
    return (a[0] + (b[0] - a[0]) * low, a[1] + (b[1] - a[1]) * low,
            a[0] + (b[0] - a[0]) * high, a[1] + (b[1] - a[1]) * high)


def _wall_pipes(
    room: dict[str, Any], model: SanitaryRouteModel, marks: dict[str, str],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Pipes on and in each wall between floor and ceiling, and the vertical pipes that stand free in the room."""
    clear, level = room["clear_m"], room["level_m"]
    rows: list[dict[str, Any]] = []
    free: set[str] = set()
    for segment in model.segments:
        levels = segment.elevations_m
        if len(levels) != len(segment.points) or any(z is None for z in levels):
            continue
        mark = marks[segment.segment_id]
        size = SIZES.get((segment.material, segment.diameter_mm))
        track = [(p[0], p[1], float(z) - level) for p, z in zip(segment.points, levels, strict=True) if z is not None]
        for a, b in pairwise(track):
            upright = math.dist(a[:2], b[:2]) < 0.002
            seen = False
            for side in SIDES:
                (t0, out0), (t1, out1) = (_on_wall(clear, side, *p[:2]) for p in (a, b))
                back = -(room["finish_m"] + room["wall_m"][side] / 2)
                if not (back < min(out0, out1) and max(out0, out1) <= WALL_REACH_M):
                    continue
                top = max(z for _, _, z in room["ceiling_m"][side]) if room["ceiling_m"] else room["top_m"]
                part = _clip((t0, a[2]), (t1, b[2]), _length(clear, side), top)
                if part is None or math.dist(part[:2], part[2:]) < 0.02:
                    continue
                seen = True
                rows.append({"mark": mark, "system": segment.system_class, "side": side, "line_m": part, "upright": upright,
                             "outside_m": (size.outside_mm if size else segment.diameter_mm) / MM_PER_M,
                             "hidden": max(out0, out1) <= 0.0, "out_m": tuple(sorted((out0, out1)))})
            inside = clear[0] < a[0] < clear[2] and clear[1] < a[1] < clear[3]
            top = max((z for line in room["ceiling_m"].values() for _, _, z in line), default=0.0) if room["ceiling_m"] else room["top_m"]
            if upright and inside and not seen and min(max(a[2], b[2]), top) - max(min(a[2], b[2]), 0.0) > 0.02:
                free.add(mark)
    return rows, sorted(free)


def _findings(room: dict[str, Any]) -> list[str]:
    """Name every body or connection that meets an opening, leaves the room or has no pipe."""
    found = []
    clear = room["clear_m"]
    for row in room["fixtures"]:
        x0, y0, x1, y1 = row["body_m"]
        if x0 < clear[0] - JOIN_M or y0 < clear[1] - JOIN_M or x1 > clear[2] + JOIN_M or y1 > clear[3] + JOIN_M:
            found.append(f"{row['tag']} ล้ำผิวผนังสำเร็จ")
        if row["kind"] not in ("water_closet", "lavatory"):
            continue
        for opening in room["openings"]:
            a, b = (_on_wall(clear, opening["side"], *p) for p in ((x0, y0), (x1, y1)))
            if min(a[1], b[1]) > 0.06:
                continue
            across = min(max(a[0], b[0]), opening["t1"]) - max(min(a[0], b[0]), opening["t0"])
            up = min(row["top_mm"] / MM_PER_M, opening["top_m"]) - max(row["bottom_mm"] / MM_PER_M, opening["bottom_m"])
            if across > 0.01 and up > 0.01:
                found.append(f"{row['tag']} บังช่องเปิดผนัง {opening['side']}")
    for port in room["ports"]:
        if number(port.get("above_floor_mm")) is None or number(port.get("z_m")) is None:
            found.append(f"{port['tag']} {SYSTEMS[port['system']]} ขาดระดับจุดต่อ")
            continue
        if abs(port["z_m"] - room["level_m"] - port["above_floor_mm"] / MM_PER_M) > JOIN_M:
            found.append(f"{port['tag']} {SYSTEMS[port['system']]} HOLD ระดับ Z ไม่ตรงกับความสูงจากระดับชั้น")
        if port.get("ambiguous"):
            found.append(f"{port['tag']} {SYSTEMS[port['system']]} HOLD พบหลายปลายท่อที่จุดต่อ")
        elif not port["joined"]:
            found.append(f"{port['tag']} {SYSTEMS[port['system']]} ไม่มีปลายท่อที่จุดต่อ")
        for opening in room["openings"]:
            if (opening["side"] == port["side"] and port["out_m"] <= 0.06
                    and opening["t0"] < port["along_m"] < opening["t1"]
                    and opening["bottom_m"] < port["above_floor_mm"] / MM_PER_M < opening["top_m"]):
                found.append(f"{port['tag']} {SYSTEMS[port['system']]} อยู่ในช่องเปิดผนัง {opening['side']}")
    found += [f"{device['label']} ขาดระดับติดตั้ง" for device in room.get("devices") or () if device["height_m"] is None]
    return found


def wet_room_views(input_data: GeneratorInput, model: SanitaryRouteModel) -> list[dict[str, Any]]:
    """Collect the drawn facts of every bathroom. A Run without frozen fixtures has none."""
    spec = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
    sanitary = (input_data.calc_results or {}).get("sanitary") or {}
    register = sanitary.get("route_measurements") or {}
    layout = read_layout(spec.get("sanitary_layout"), str(input_data.design_run_id), sanitary)
    geometry = spec.get("architecture_geometry")
    if not layout or not register.get("fixture_ports") or not isinstance(geometry, dict):
        return []
    _validate_port_register(layout, register["fixture_ports"], str(input_data.design_run_id))
    finished = {f["fixture_id"]: (f.get("source_ref") or {}).get("layout_room_m") for f in sanitary["fixtures"]}
    floors = {f["floor_number"]: f for f in geometry["floors"]}
    names = {room.room_id: room.room_name for room in model.rooms}
    from app.services.calculators.sanitary_wall_layout import RULE

    finish = float(RULE["wall_finish_mm"]) / MM_PER_M
    spec_id = str(geometry.get("spec_id") or getattr(input_data, "spec_id", None) or spec.get("spec_id")
                  or input_data.design_run_id)
    ceilings = _ceilings(spec, geometry, spec_id)
    views = []
    for room_id in dict.fromkeys(row["room_id"] for row in sorted(layout, key=lambda r: r["tag"])
                                 if row["kind"] == "water_closet"):
        rows = sorted((dict(r) for r in layout if r["room_id"] == room_id), key=lambda r: r["tag"])
        areas = {tuple(finished.get(r["fixture_id"]) or ()) for r in rows}
        if len(areas) != 1 or len(next(iter(areas))) != 4:
            raise ValueError(f"Fixtures of room {room_id} do not share one finished room outline")
        x0, y0, x1, y1 = next(iter(areas))
        clear = (float(x0), float(y0), float(x1), float(y1))
        floor = floors[rows[0]["floor_number"]]
        for row in rows:
            bx0, by0, bx1, by1 = row["body_m"]
            out = {s: min(_on_wall(clear, s, bx0, by0)[1], _on_wall(clear, s, bx1, by1)[1]) for s in SIDES}
            row["side"] = min(SIDES, key=lambda s: round(out[s], 3))
        walls = [w for w in geometry["walls"] if str(w["floor_id"]) == str(floor["id"])]
        hosts = _wall_sides(clear, walls, finish)
        room = {
            "room_id": room_id, "name": names.get(room_id) or room_id, "floor_number": floor["floor_number"],
            "level_m": float(floor["level_z_m"]), "clear_m": clear, "finish_m": finish, "fixtures": rows,
            "wall_m": {s: 2 * max((h["half_m"] for h in hosts.values() if h["side"] == s), default=0.0) for s in SIDES},
            "openings": _openings(clear, geometry["openings"], hosts),
            "ceiling_m": {s: _ceiling_line(ceilings[room_id], clear, s) for s in SIDES} if room_id in ceilings else None,
        }
        room["detail"] = detail_for(register, str(input_data.design_run_id), room_id, floor["floor_number"])
        room["ports"] = _ports(room, register, model)
        if register.get("wall_views") in ("devices-pipes/1", WALL_VIEWS):
            room["pipe_distances"] = register["wall_views"] == WALL_VIEWS
            room["top_m"] = max([*(o["top_m"] + 0.1 for o in room["openings"]), 2.0])
            room["devices"] = _wall_devices(
                room, ((input_data.calc_results or {}).get("electrical") or {}).get("coordination_devices") or [])
            # Without a ceiling finish the wall is drawn at least up to its highest device.
            room["top_m"] = max([room["top_m"], *(d["height_m"] + 0.2 for d in room["devices"] if d["height_m"] is not None)])
            room["pipes"], room["free_pipes"] = _wall_pipes(room, model, register["printed_marks"])
        room["findings"] = _findings(room)
        views.append(room)
    return views


# ---------------------------------------------------------------- drawing


def _chain(c: pdf_canvas.Canvas, y: float, stations: list[tuple[float, float]], *, vertical_x: float | None = None) -> None:
    """Draw one dimension chain from pairs of sheet position and real distance in metres."""
    font = get_pdf_font_name()
    c.saveState()
    if vertical_x is not None:
        # The chain is drawn along +X of the turned sheet.
        c.translate(vertical_x, 0)
        c.rotate(90)
        y = 0
    c.setStrokeColor(INK_SECONDARY)
    c.setFillColor(INK_PRIMARY)
    c.setLineWidth(0.5)
    c.setFont(font, 10.0)
    c.line(stations[0][0], y, stations[-1][0], y)
    for x, _ in stations:
        c.line(x - 2.5, y - 2.5, x + 2.5, y + 2.5)
    raised = False
    for (xa, a), (xb, b) in pairwise(stations):
        text = f"{abs(b - a) * MM_PER_M:.0f}"
        tight = c.stringWidth(text, font, 10.0) > xb - xa - 3
        raised = tight and not raised
        c.drawCentredString((xa + xb) / 2, y + (13 if raised else 3), text)
    c.restoreState()


def _stations(values: list[float], size: float) -> list[float]:
    """Sort the measured points and drop repeats closer than 5 mm."""
    kept = [0.0]
    for value in sorted(v for v in values if 0.005 < v < size - 0.005):
        if value - kept[-1] >= 0.005:
            kept.append(value)
    return [*kept, size]


def _levels(c: pdf_canvas.Canvas, x: float, base: float, unit: float, heights: set[float], *, left: bool) -> None:
    """Write heights above the finished floor beside one end of an elevation."""
    last = -math.inf
    c.saveState()
    c.setFont(get_pdf_font_name(), 10.0)
    c.setStrokeColor(INK_SECONDARY)
    c.setFillColor(INK_PRIMARY)
    c.setLineWidth(0.4)
    way = -1 if left else 1
    for height in sorted(round(h, 3) for h in heights):
        y = base + height * unit
        text_y = max(y - 3.5, last + 11.0)
        last = text_y
        c.line(x, y, x + way * 5, y)
        c.line(x + way * 5, y, x + way * 9, text_y + 3.5)
        text = f"{height * MM_PER_M:.0f}"
        if left:
            c.drawRightString(x - 10, text_y, text)
        else:
            c.drawString(x + 10, text_y, text)
    c.restoreState()


def _begin(
    c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, header: dict[str, str], is_prelim: bool,
    *, title_th: str, title_en: str, scale: str, sheet_number: int,
    locator_floor: int | None = None, locator_targets: list[LocatorTarget] | None = None,
) -> tuple[Rect, Any]:
    status, _, _ = humanize_status_label("preliminary" if is_prelim else "engineer_verified")
    sheet_no = f"SN-{sheet_number:02d}"
    area, _, typo = draw_go_eng_hybrid_sheet_chrome(
        c, w, h, project_name=input_data.project_name, project_code=input_data.project_code,
        drawing_title_th=title_th, drawing_title_en=title_en, scale_text=scale, sheet_no=sheet_no,
        sheet_tag="A3P" if h > w else "A3L", status_text=status, short_ref=short_audit_ref(header["audit_tag"]),
        show_side_panel=False, reserve_house_locator=True)
    loc_ctx = build_house_locator_context(input_data.spec_json, input_data.calc_results, input_data.dxf_composition)
    draw_chrome_house_locator(
        c, (w, h), loc_ctx, sheet_no=sheet_no,
        floor_number=locator_floor or 1,
        explicit_targets=locator_targets or (),
    )
    return area, typo


def _drawable(w: float, h: float) -> tuple[float, float]:
    """Free width and height inside the A3 frame in points, known before the frame is drawn."""
    width, height, _, _ = adaptive_sheet_viewport_mm("A3", "portrait" if h > w else "landscape", plan_width_ratio=1.0)
    return width * mm, height * mm


def _port_mark(sheet: Any, c: pdf_canvas.Canvas, port: dict[str, Any], x: float, y: float, unit: float) -> None:
    kind = "supply" if port["system"] == "supply_cold" else "soil" if port["kind"] == "water_closet" else "drain"
    c.saveState()
    c.setStrokeColor(INK_PRIMARY)
    c.setFillColor(sheet._system_color(kind))
    c.setLineWidth(0.5)
    c.circle(x, y, max(2.6, (port["diameter_mm"] or 0) / 2 / MM_PER_M * unit), fill=1, stroke=1)
    c.restoreState()


def _dash(c: pdf_canvas.Canvas, row: dict[str, Any]) -> None:
    if row["kind"] == "shower":
        c.setDash(4, 2)
    else:
        c.setDash()


def draw_wet_room_plan(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, room: dict[str, Any],
    header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> int:
    """Draw one bathroom with its finished faces, openings, bodies and connections, and list their values."""
    portrait = h > w
    x0, y0, x1, y1 = room["clear_m"]
    rim = room["finish_m"] + max(room["wall_m"].values())
    free_w, free_h = _drawable(w, h)
    space = (free_w, free_h * 0.52) if portrait else (free_w * 0.47, free_h)
    swing = [point for o in room["openings"] for point in o["sweep_m"] or ()]
    side = max([0.0, *(max(x0 - rim - px, px - x1 - rim) for px, _ in swing)])
    ahead = max([0.0, *(max(y0 - rim - py, py - y1 - rim) for _, py in swing)])
    wide, deep = x1 - x0 + 2 * (rim + side), y1 - y0 + 2 * (rim + ahead)
    scale = next((s for s in SCALES if wide * MM_PER_M * mm / s + 130 <= space[0]
                  and deep * MM_PER_M * mm / s + 156 <= space[1]), SCALES[-1])
    rm_poly = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    (x, y, width, height), typo = _begin(
        c, w, h, input_data, header, is_prelim, title_th="ผังขยายห้องน้ำและจุดต่อท่อ",
        title_en="BATHROOM PLAN AND CONNECTIONS", scale=f"1:{scale}", sheet_number=sheet_number,
        locator_floor=int(room["floor_number"]),
        locator_targets=[LocatorTarget(code=str(room["name"]), kind="polygon", floor_number=int(room["floor_number"]), points_m=rm_poly)])
    box = (x, y + height * 0.48, width, height * 0.52) if portrait else (x, y, width * 0.47, height)
    title = f"{room['name']} · L{room['floor_number']:02d} · ระดับชั้น {room['level_m']:+.3f}"
    sheet._draw_panel_frame(c, *box, title, scale)
    unit = MM_PER_M * mm / scale
    left = box[0] + (box[2] - (x1 - x0) * unit) / 2
    # The back wall carries two chains, the front wall one chain and the scale bar.
    low = box[1] + (box[3] - 34 - (y1 - y0) * unit) / 2

    def at(px: float, py: float) -> tuple[float, float]:
        return left + (px - x0) * unit, low + (py - y0) * unit

    labels = _Labels(c, (box[0] + 4, box[1] + 26, box[0] + box[2] - 4, box[1] + box[3] - 28))
    c.saveState()
    _plan_walls(c, room, at)
    for opening in room["openings"]:
        _plan_opening(c, room, opening, at)
    for row in room["fixtures"]:
        for part, (bx0, by0, bx1, by1), _, _ in body_boxes(row):
            c.setStrokeColor(INK_PRIMARY)
            c.setFillColor(white if row["kind"] != "shower" else HexColor("#EEF4FA"))
            c.setLineWidth(0.9)
            _dash(c, row)
            a, b = at(bx0, by0), at(bx1, by1)
            c.roundRect(*a, b[0] - a[0], b[1] - a[1], 6 if part == "bowl" or row["kind"] == "lavatory" else 0.5,
                        fill=1, stroke=1)
    c.setDash()
    for port in room["ports"]:
        px, py = at(port["x_m"], port["y_m"])
        _port_mark(sheet, c, port, px, py, unit)
        labels.hold(px, py, 5)
    _plan_dimensions(c, room, at, labels)
    for row in room["fixtures"]:
        bx0, by0, bx1, by1 = row["body_m"]
        labels.put(*at((bx0 + bx1) / 2, by0 + (by1 - by0) * 0.3), row["tag"], 1.0)
    for port in room["ports"]:
        if port["pipe"]:
            labels.put(*at(port["x_m"], port["y_m"]), port["pipe"])
    c.restoreState()
    sheet._draw_scale_bar(c, box[0] + 12, box[1] + 18, scale)
    sheet._draw_north_arrow(c, box[0] + box[2] - 20, box[1] + box[3] - 62, 14)

    if portrait:
        _tables(c, room, typo, x, box[1] - 6, width, y)
    else:
        _tables(c, room, typo, x + width * 0.49, y + height - 2, width * 0.51, y)
    return scale


def _plan_walls(c: pdf_canvas.Canvas, room: dict[str, Any], at: Any) -> None:
    x0, y0, x1, y1 = room["clear_m"]
    f, thick = room["finish_m"], room["wall_m"]
    inner = (x0 - f, y0 - f, x1 + f, y1 + f)
    outer = (inner[0] - thick["D"], inner[1] - thick["C"], inner[2] + thick["B"], inner[3] + thick["A"])
    for area, fill in ((outer, HexColor("#C9CED4")), (inner, white)):
        a, b = at(*area[:2]), at(*area[2:])
        c.setStrokeColor(INK_PRIMARY)
        c.setFillColor(fill)
        c.setLineWidth(1.1)
        c.rect(*a, b[0] - a[0], b[1] - a[1], fill=1, stroke=1)
    a, b = at(x0, y0), at(x1, y1)
    c.setLineWidth(0.4)
    c.rect(*a, b[0] - a[0], b[1] - a[1], fill=0, stroke=1)


def _from_wall(clear: Rect, side: str, t: float, out: float) -> tuple[float, float]:
    x0, y0, x1, y1 = clear
    return {"A": (x0 + t, y1 - out), "B": (x1 - out, y1 - t), "C": (x1 - t, y0 + out), "D": (x0 + out, y0 + t)}[side]


def _plan_opening(c: pdf_canvas.Canvas, room: dict[str, Any], opening: dict[str, Any], at: Any) -> None:
    side = opening["side"]
    back = -(room["finish_m"] + room["wall_m"][side])
    a = at(*_from_wall(room["clear_m"], side, opening["t0"], 0.0))
    b = at(*_from_wall(room["clear_m"], side, opening["t1"], back))
    c.setStrokeColor(INK_PRIMARY)
    c.setFillColor(white)
    c.setLineWidth(0.8)
    c.rect(min(a[0], b[0]), min(a[1], b[1]), abs(b[0] - a[0]), abs(b[1] - a[1]), fill=1, stroke=1)
    if opening["kind"] == "window":
        p, q = (at(*_from_wall(room["clear_m"], side, opening[k], back / 2)) for k in ("t0", "t1"))
        c.line(*p, *q)
    if opening["sweep_m"]:
        path = c.beginPath()
        path.moveTo(*at(*opening["sweep_m"][0]))
        for point in opening["sweep_m"][1:]:
            path.lineTo(*at(*point))
        c.setLineWidth(0.6)
        c.setDash(3, 2)
        c.drawPath(path, fill=0, stroke=1)
        c.setDash()


def _plan_dimensions(c: pdf_canvas.Canvas, room: dict[str, Any], at: Any, labels: _Labels) -> None:
    clear = room["clear_m"]
    x0, y0, x1, y1 = clear
    rim = room["finish_m"] + max(room["wall_m"].values())
    left, low = at(x0 - rim, y0 - rim)
    right, high = at(x1 + rim, y1 + rim)
    centres = [(r["body_m"][0] + r["body_m"][2]) / 2 - x0 for r in room["fixtures"]
               if r["kind"] in ("water_closet", "lavatory")]
    marks = {side: [v for o in room["openings"] if o["side"] == side for v in (o["t0"], o["t1"])] for side in SIDES}
    size_x, size_y = x1 - x0, y1 - y0
    # Back wall: fixture centres from the finished corner. Front wall and both sides: edges of the openings.
    _chain(c, high + 12, [(at(x0 + s, y0)[0], s) for s in _stations(centres, size_x)])
    if marks["A"]:
        _chain(c, high + 40, [(at(x0 + s, y0)[0], s) for s in _stations(marks["A"], size_x)])
    front = [size_x - v for v in marks["C"]]
    _chain(c, low - 28, [(at(x0 + s, y0)[0], s) for s in _stations(front, size_x)])
    _chain(c, 0, [(at(x0, y0 + s)[1], s) for s in _stations(marks["D"], size_y)], vertical_x=left - 8)
    _chain(c, 0, [(at(x0, y0 + s)[1], s) for s in _stations([size_y - v for v in marks["B"]], size_y)],
           vertical_x=right + 30)
    labels.taken += [(left, high + 9, right, high + (64 if marks["A"] else 36)), (left, low - 32, right, low - 2),
                     (left - 36, low, left - 4, high), (right + 4, low, right + 34, high)]
    c.saveState()
    c.setFont(get_pdf_font_name(bold=True), 11.0)
    c.setFillColor(ACCENT_NAVY)
    for side in SIDES:
        px, py = at(*_from_wall(clear, side, _length(clear, side) * 0.5, -(room["finish_m"] + room["wall_m"][side] / 2)))
        if any(o["side"] == side and o["t0"] < _length(clear, side) * 0.5 < o["t1"] for o in room["openings"]):
            px, py = at(*_from_wall(clear, side, 0.1, -(room["finish_m"] + room["wall_m"][side] / 2)))
        c.drawCentredString(px, py - 4, side)
        labels.hold(px, py, 5.5)
    c.restoreState()


def _tables(c: pdf_canvas.Canvas, room: dict[str, Any], typo: Any, x: float, top: float, width: float, low: float) -> None:
    def cell(value: float | None) -> str:
        return "–" if value is None else f"{value * MM_PER_M:.0f}"

    top = draw_go_eng_panel_table(
        c, x, top, width, section_title="จุดต่อท่อ (มม. จากระดับชั้นและผิวผนังสำเร็จ)",
        headers=("สุขภัณฑ์", "ระบบ", "ท่อ", "DN", "สูง", "จากซ้าย", "จากหลัง", "ที่มาระดับ"),
        rows=[(p["tag"], SYSTEMS[p["system"]], p["pipe"] or ("หลายจุด" if p.get("ambiguous") else "ไม่พบ"),
               p["diameter_mm"] or "–",
               f"{height:.0f}" if (height := number(p.get("above_floor_mm"))) is not None else "–",
               cell(p["left_m"]), cell(p["back_m"]),
               {"PRODUCT": "ผลิตภัณฑ์", "ASSUMED": "สมมติ"}.get(p.get("level_basis"), "รอที่มา"))
              for p in room["ports"]],
        col_ratios=(74, 48, 74, 34, 44, 56, 56, 66), right_align_cols={3, 4, 5, 6}, font_size=TEXT, typo=typo, min_y=low,
        require_complete=True)
    wide = width > 700
    half = (width - 10) * 0.56 if wide else width
    under = draw_go_eng_panel_table(
        c, x, top - 6, half, section_title="สุขภัณฑ์",
        headers=("รหัส", "รุ่น", "กว้าง×ลึก", "ล่าง–บน", "ที่มาขนาด"),
        rows=[(r["tag"], r["model"] or "–", f"{(r['body_m'][2] - r['body_m'][0]) * MM_PER_M:.0f}×"
               f"{(r['body_m'][3] - r['body_m'][1]) * MM_PER_M:.0f}", f"{r['bottom_mm']:.0f}–{r['top_mm']:.0f}",
               SHAPES[r["shape_status"]]) for r in room["fixtures"]],
        col_ratios=(62, 72, 56, 52, 72), font_size=TEXT, typo=typo, min_y=low, require_complete=True)
    side = draw_go_eng_panel_table(
        c, x + half + 10 if wide else x, top - 6 if wide else under - 6, width - half - 10 if wide else width,
        section_title="ช่องเปิด",
        headers=("ผนัง", "ชนิด", "กว้าง×สูง", "ขอบล่าง"),
        rows=[(o["side"], "ประตู" if o["kind"] == "door" else "หน้าต่าง",
               f"{(o['t1'] - o['t0']) * MM_PER_M:.0f}×{(o['top_m'] - o['bottom_m']) * MM_PER_M:.0f}",
               cell(o["bottom_m"])) for o in room["openings"]],
        col_ratios=(32, 52, 62, 46), right_align_cols={3}, font_size=TEXT, typo=typo, min_y=low, require_complete=True)
    y = min(under, side) - 14
    font = get_pdf_font_name()
    c.saveState()
    for index, note in enumerate((*room["findings"], *room_notes(room))):
        c.setFont(font, TEXT)
        c.setFillColor(HexColor("#B42318") if index < len(room["findings"]) else INK_PRIMARY)
        for line in simpleSplit(f"• {note}", font, TEXT, width):
            if y < low + 2:
                c.restoreState()
                raise ValueError(f"Bathroom notes of {room['name']} do not fit")
            c.drawString(x, y, line)
            y -= 12.5
    c.restoreState()


def _wet_area_notes(room: dict[str, Any]) -> list[str]:
    """Compare the actual drain position and door swing independently of fall evidence."""
    from shapely.geometry import Point, Polygon, box

    zones = [box(*r["body_m"]) for r in room["fixtures"] if r["kind"] == "shower"]
    if not zones:
        return []
    notes = []
    for row in room["fixtures"]:
        if row["kind"] == "floor_drain":
            gap = min(zone.distance(Point(row["x_m"], row["y_m"])) for zone in zones)
            place = "อยู่ในพื้นที่อาบน้ำ" if gap <= JOIN_M else f"อยู่นอกพื้นที่อาบน้ำ {gap * MM_PER_M:.0f} มม."
            notes.append(f"{row['tag']} {place} · ดูระดับและความลาดในแผ่นรูปผนัง")
    sweeps = [Polygon(o["sweep_m"]) for o in room["openings"] if o["sweep_m"]]
    if any(zone.intersection(sweep).area > 1e-4 for zone in zones for sweep in sweeps):
        notes.append("วงสวิงประตูทับพื้นที่อาบน้ำ ต้องทวนด้านเปิดหรือแนวกั้นน้ำ")
    return notes


def room_notes(room: dict[str, Any]) -> list[str]:
    """State the clearances that the layout measured and what the Run still lacks."""
    check: dict[str, Any] = next((r["check"] for r in room["fixtures"] if r["kind"] == "water_closet"), {})
    notes = []
    if "toilet_side_mm" in check:
        notes.append(
            f"ระยะว่าง มม.: ข้างโถ {check['toilet_side_mm']:.0f}, โถถึงอ่าง {check['toilet_to_basin_mm']:.0f}, "
            f"หน้าโถ {check['toilet_front_mm']:.0f}, หน้าอ่าง {check['basin_front_mm']:.0f} "
            + ("ผ่านเกณฑ์ร่าง" if check.get("meets_targets") else "ไม่ครบเกณฑ์ร่าง"))
    if check.get("wet_zone_review"):
        widths = check.get("dry_entry_widths_mm") or []
        shown = f"{min(widths):.0f}" if widths else "ไม่มี"
        notes.append(f"ทางเข้าส่วนแห้ง {shown} มม. เทียบเป้า {check['dry_entry_target_mm']:.0f} มม. ต้องตรวจส่วนเปียกและส่วนแห้ง")
    notes += _wet_area_notes(room)
    notes += [
        f"ผิวผนังสำเร็จหนา {room['finish_m'] * MM_PER_M:.0f} มม. เป็นค่าสมมติ จุดต่อใช้วางแนวเท่านั้น ห้ามใช้เจาะ",
        "เส้นประคือพื้นที่อาบน้ำ · HOLD ทวนฉากกั้น ราว กระจก ระยะซ่อมและตำแหน่งจุดล้างของท่อสาขา",
        *service_notes(room),
    ]
    if room["ceiling_m"] is None:
        notes.append("ไม่มีข้อมูลระดับฝ้าใน Run นี้")
    return notes


def section_notes(room: dict[str, Any]) -> list[str]:
    """Use the door centre as a check line, never as proof of a graded surface."""
    notes = floor_notes(room)
    doors = [o for o in room["openings"] if o["kind"] == "door"]
    drains = [row for row in room["fixtures"] if row["kind"] == "floor_drain"]
    if len(doors) == 1 and len(drains) == 1:
        door = doors[0]
        centre = _from_wall(room["clear_m"], door["side"], (door["t0"] + door["t1"]) / 2, 0.)
        notes.append(drain_fall(room, drains[0], centre))
    else:
        notes.append("HOLD ระบุคู่ประตูและตะแกรงเพื่อทวนความลาดพื้น")
    for port in room["ports"]:
        if port["kind"] != "lavatory" or port["system"] != "supply_cold":
            continue
        body = next(r["body_m"] for r in room["fixtures"] if r["fixture_id"] == port["fixture_id"])
        rear = min(_on_wall(room["clear_m"], port["side"], *p)[1] for p in (body[:2], body[2:]))
        gap = (rear - port["out_m"]) * MM_PER_M
        outside = number(port.get("outside_mm"))
        if outside is not None and outside > 0:
            # Projection only. A port has no fitting envelope or confirmed installation depth.
            edge = gap - outside / 2
            review = (f"OD {outside:g} มม. · ระยะผิวนอกถึงขอบหลังในผัง {edge:+.1f} มม. "
                      "(- ล้ำ) · HOLD ทวนแนวฝังและข้อต่อ")
        else:
            review = (f"แกนล้ำขอบหลังในผัง {abs(gap):.0f} มม. " if gap < -.5 else "") + "รอขนาดนอกและข้อต่อ"
        notes.append(f"{port['tag']} แกนน้ำดีห่างผิวผนัง {port['side']} {port['out_m'] * MM_PER_M:.0f} มม. "
                     f"· ขอบหลังอ่าง {rear * MM_PER_M:.0f} มม. · {review}")
    return notes


def pipe_distances(room: dict[str, Any]) -> dict[str, list[str]]:
    """Distance from the finished wall face to the axis of each pipe drawn on a wall, and the device behind it."""
    found: dict[str, list[str]] = {}
    for side in SIDES:
        rows = [p for p in room["pipes"] if p["side"] == side and not p["hidden"]]
        for mark in dict.fromkeys(p["mark"] for p in rows):
            outs = [out for p in rows if p["mark"] == mark for out in p["out_m"]]
            low, high = (f"{value * MM_PER_M:.0f}" for value in (max(min(outs), 0.0), max(outs)))
            behind = []
            for device in room["devices"]:
                if device["side"] != side or device["height_m"] is None:
                    continue
                wide, tall = device["size_m"] or (0.0, 0.0)
                for p in rows:
                    t0, z0, t1, z1 = p["line_m"]
                    half = p["outside_m"] / 2
                    if (p["mark"] == mark
                            and min(t0, t1) - half < device["along_m"] + wide / 2 and device["along_m"] - wide / 2 < max(t0, t1) + half
                            and min(z0, z1) - half < device["height_m"] + tall / 2 and device["height_m"] - tall / 2 < max(z0, z1) + half):
                        behind.append(device["label"])
                        break
            found.setdefault(side, []).append(
                f"{mark} {low if low == high else f'{low}-{high}'}" + (f" (อยู่หน้า {', '.join(behind)})" if behind else ""))
    return found


def _wall_notes(room: dict[str, Any]) -> list[str]:
    """Say how the devices and pipes of the walls are drawn."""
    if "devices" not in room:
        return []
    plate = f"{PRELIMINARY_PLATE_MM['width_mm']}×{PRELIMINARY_PLATE_MM['height_mm']}"
    fan = f"{FAN['size_mm']['width']}×{FAN['size_mm']['height']}"
    notes = [f"สวิตช์และเต้ารับ {plate} มม. ขนาดร่าง · พัดลม {fan} มม. ตามรุ่น · "
             "วงกลมกากบาทคือเครื่องทำน้ำอุ่น ยังไม่มีขนาดรุ่น",
             f"ท่อเขียนตามขนาดนอก แสดงเฉพาะท่อห่างผิวผนังไม่เกิน {WALL_REACH_M * MM_PER_M:.0f} มม. เส้นประคือท่อที่แกนอยู่ในผนังหรือที่ผิวผนัง"]
    if room["pipe_distances"] and (distances := pipe_distances(room)):
        notes.append("ระยะแกนท่อจากผิวผนังสำเร็จ (มม.) · " + " · ".join(
            f"ผนัง {side}: {', '.join(rows)}" for side, rows in distances.items()))
    if room["free_pipes"]:
        notes.append(f"ท่อตั้งที่ไม่ชิดผนัง ไม่อยู่ในรูป: {', '.join(room['free_pipes'])}")
    return notes


def draw_wet_room_elevations(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, room: dict[str, Any],
    header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> int:
    """Draw the four walls as seen from inside the room, all at one scale."""
    margin, above, under = 44.0, 34.0, 46.0
    top_m = max([max((p[2] for line in (room["ceiling_m"] or {}).values() for p in line), default=0.0),
                 *(o["top_m"] + 0.1 for o in room["openings"]), 2.0, room.get("top_m", 0.0)])
    sizes = {side: _length(room["clear_m"], side) for side in SIDES}
    room_w, room_h = _drawable(w, h)
    font = get_pdf_font_name()
    lines = [line for note in (*section_notes(room), *_wall_notes(room)) for line in simpleSplit(note, font, TEXT, room_w - 24)]
    # One line stays free for a code that finds no place beside its device or pipe.
    footer = (len(lines) + ("devices" in room)) * 13 + 16

    def fit(scale: int) -> tuple[tuple[str, ...], ...] | None:
        unit = MM_PER_M * mm / scale
        for rows in ((SIDES[:2], SIDES[2:]), (SIDES,)):
            if (all(sum(sizes[s] * unit + 2 * margin for s in row) <= room_w for row in rows)
                    and len(rows) * (top_m * unit + above + under) + 24 + footer <= room_h):
                return rows
        return None

    fitted = next(((s, found) for s in SCALES if (found := fit(s))), None)
    if not fitted:
        raise ValueError(f"Bathroom walls of {room['name']} do not fit with their level notes")
    scale, rows = fitted
    unit = MM_PER_M * mm / scale
    rx0, ry0, rx1, ry1 = room["clear_m"]
    rm_poly = ((rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1))
    (x, y, width, height), _ = _begin(
        c, w, h, input_data, header, is_prelim, title_th="รูปผนังภายในห้องน้ำ",
        title_en="BATHROOM WALL ELEVATIONS", scale=f"1:{scale}", sheet_number=sheet_number,
        locator_floor=int(room["floor_number"]),
        locator_targets=[LocatorTarget(code=f"{room['name']} (A-D)", kind="polygon", floor_number=int(room["floor_number"]), points_m=rm_poly)])
    sheet._draw_panel_frame(
        c, x, y, width, height,
        f"{room['name']} · L{room['floor_number']:02d} · มองจากในห้อง · ความสูงเป็น มม. จากระดับชั้น {room['level_m']:+.3f}", scale)
    c.saveState()
    c.setFont(font, TEXT)
    c.setFillColor(INK_PRIMARY)
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(.5)
    c.line(x + 10, y + footer, x + width - 10, y + footer)
    for i, line in enumerate(lines, 1):
        c.drawString(x + 10, y + footer - 3 - i * 13, line)
    c.restoreState()
    band = (height - 24 - footer) / len(rows)
    unplaced: list[str] = []
    for index, row in enumerate(rows):
        base = y + height - 24 - band * (index + 1) + under + max(0.0, (band - top_m * unit - above - under) / 2)
        gap = (width - sum(sizes[s] * unit for s in row)) / len(row)
        cursor = x
        for side in row:
            cell = (cursor + 3, base - under + 2, cursor + sizes[side] * unit + gap - 3, base + top_m * unit + above - 2)
            unplaced += _elevation(sheet, c, room, side, cursor + gap / 2, base, unit, top_m, cell)
            cursor += sizes[side] * unit + gap
    if unplaced:
        c.setFont(font, TEXT)
        c.setFillColor(INK_PRIMARY)
        c.drawString(x + 10, y + footer - 3 - (len(lines) + 1) * 13, f"รหัสที่ไม่มีที่ว่างในรูป: {', '.join(unplaced)}")
    return scale


def _put(labels: _Labels, soft: list[Rect], x: float, y: float, text: str, half: float = 4.0) -> None:
    """Place a code clear of the devices and pipes as well, and accept covering one only when nothing else is free."""
    held = labels.taken
    labels.taken = [*held, *soft]
    try:
        labels.put(x, y, text, half)
        held.append(labels.taken[-1])
    except ValueError:
        if not soft:
            raise
        labels.taken = held
        labels.put(x, y, text, half)
    finally:
        labels.taken = held


def _along(labels: _Labels, soft: list[Rect], x: float, low: float, high: float, half: float, text: str) -> bool:
    """Write a code upward beside a vertical pipe."""
    c, font = labels.c, get_pdf_font_name(bold=True)
    long = c.stringWidth(text, font, TEXT)
    start = high - long - 4
    while start >= low + 2:
        for left in (x + half + 1, x - half - 12):
            area = (left, start - 1, left + 11, start + long + 1)
            if (area[0] >= labels.bounds[0] and area[2] <= labels.bounds[2] and not any(
                    area[0] < q[2] and q[0] < area[2] and area[1] < q[3] and q[1] < area[3] for q in (*labels.taken, *soft))):
                labels.taken.append(area)
                c.saveState()
                c.setFillColor(INK_PRIMARY)
                c.setFont(font, TEXT)
                c.translate(left + 9, start)
                c.rotate(90)
                c.drawString(0, 0, text)
                c.restoreState()
                return True
        start -= 6
    return False


def _wall_items(
    sheet: Any, c: pdf_canvas.Canvas, room: dict[str, Any], side: str, left: float, base: float, unit: float,
) -> list[Rect]:
    """Draw the devices of one wall, then the pipes that stand in front of it, and return their outlines."""
    areas: list[Rect] = []
    c.saveState()
    for device in room["devices"]:
        if device["side"] != side or device["height_m"] is None:
            continue
        x, y = left + device["along_m"] * unit, base + device["height_m"] * unit
        c.setStrokeColor(ACCENT_NAVY)
        c.setFillColor(HexColor("#DCE8F5"))
        c.setLineWidth(0.9)
        if device["size_m"] is None:
            c.circle(x, y, 5, fill=1, stroke=1)
            c.line(x - 8, y, x + 8, y)
            c.line(x, y - 8, x, y + 8)
            areas.append((x - 8, y - 8, x + 8, y + 8))
            continue
        wide, tall = (value * unit for value in device["size_m"])
        c.rect(x - wide / 2, y - tall / 2, wide, tall, fill=1, stroke=1)
        if device["type"] == "ventilation_fan":
            c.circle(x, y, min(wide, tall) * 0.4, fill=0, stroke=1)
        elif device["type"] == "receptacle":
            for shift in (-0.18, 0.18):
                c.circle(x + shift * wide, y, 0.8, fill=1, stroke=1)
        else:
            c.line(x, y - tall * 0.25, x, y + tall * 0.25)
        areas.append((x - wide / 2, y - tall / 2, x + wide / 2, y + tall / 2))
    for pipe in room["pipes"]:
        if pipe["side"] != side:
            continue
        t0, z0, t1, z1 = pipe["line_m"]
        ends = (left + t0 * unit, base + z0 * unit, left + t1 * unit, base + z1 * unit)
        half = max(pipe["outside_m"] * unit, 1.6) / 2
        c.setStrokeColor(sheet._system_color(pipe["system"]))
        if pipe["hidden"]:
            c.setLineWidth(0.8)
            c.setDash(4, 2)
        else:
            c.setLineWidth(half * 2)
            c.setDash()
        c.line(*ends)
        areas.append((min(ends[0], ends[2]) - half, min(ends[1], ends[3]) - half,
                      max(ends[0], ends[2]) + half, max(ends[1], ends[3]) + half))
    c.restoreState()
    return areas


def _wall_codes(
    labels: _Labels, soft: list[Rect], bodies: list[Rect], room: dict[str, Any], side: str, left: float, base: float,
    unit: float, written: set[str],
) -> list[str]:
    """Write the code of every device and pipe of one wall. Return the codes that found no place."""
    missing = []
    for device in room["devices"]:
        if device["side"] != side or device["height_m"] is None:
            continue
        text = f"{device['label']} +{device['height_m'] * MM_PER_M:.0f}"
        try:
            _put(labels, soft, left + device["along_m"] * unit, base + device["height_m"] * unit, text,
                 (device["size_m"][1] if device["size_m"] else 0.1) * unit / 2)
        except ValueError:
            missing.append(text)
    right = left + _length(room["clear_m"], side) * unit
    edges = [(x - 1, base, x + 1, base + room["top_m"] * unit) for x in (left, right)]
    for mark in dict.fromkeys(p["mark"] for p in room["pipes"] if p["side"] == side):
        lines = sorted((p for p in room["pipes"] if p["side"] == side and p["mark"] == mark),
                       key=lambda p: (not p["upright"], -math.dist(p["line_m"][:2], p["line_m"][2:])))
        done = False
        for pipe in (p for p in lines if p["upright"]):
            x = left + pipe["line_m"][0] * unit
            low, high = sorted((base + pipe["line_m"][1] * unit, base + pipe["line_m"][3] * unit))
            half = max(pipe["outside_m"] * unit, 1.6) / 2
            done = done or any(_along(labels, [*soft, *area], x, low, high, half, mark)
                               for area in ([*bodies, *edges], edges))
        # A pipe with a connection on this wall already has its code there.
        if not done and mark not in written:
            t0, z0, t1, z1 = lines[0]["line_m"]
            try:
                _put(labels, soft, left + (t0 + t1) / 2 * unit, base + (z0 + z1) / 2 * unit, mark)
            except ValueError:
                missing.append(mark)
    return missing


def _elevation(
    sheet: Any, c: pdf_canvas.Canvas, room: dict[str, Any], side: str, left: float, base: float, unit: float,
    top_m: float, cell: Rect,
) -> list[str]:
    clear, size = room["clear_m"], _length(room["clear_m"], side)
    right = left + size * unit
    ceiling = (room["ceiling_m"] or {}).get(side)
    labels = _Labels(c, cell)
    # Keep raised dimension numerals clear of drain centres at finished floor.
    labels.taken.append((cell[0], base - 41, cell[2], base + 2))
    left_levels, right_levels = {0.0}, {0.0}
    stations: list[float] = []
    c.saveState()
    c.setStrokeColor(INK_PRIMARY)
    c.setFillColor(INK_PRIMARY)
    c.setLineWidth(1.6)
    c.line(left - 8, base, right + 8, base)
    c.setLineWidth(1.0)
    head = ceiling or [(0.0, size, top_m)]
    c.line(left, base, left, base + head[0][2] * unit)
    c.line(right, base, right, base + head[-1][2] * unit)
    if ceiling:
        path = c.beginPath()
        path.moveTo(left, base + ceiling[0][2] * unit)
        for t0, t1, z in ceiling:
            path.lineTo(left + t0 * unit, base + z * unit)
            path.lineTo(left + t1 * unit, base + z * unit)
        c.drawPath(path, fill=0, stroke=1)
        left_levels.add(ceiling[0][2])
        right_levels.add(ceiling[-1][2])

    for opening in (o for o in room["openings"] if o["side"] == side):
        a, b = left + opening["t0"] * unit, left + opening["t1"] * unit
        low, high = base + opening["bottom_m"] * unit, base + opening["top_m"] * unit
        c.setLineWidth(0.9)
        c.rect(a, low, b - a, high - low, fill=0, stroke=1)
        c.setLineWidth(0.4)
        if opening["kind"] == "window":
            c.line((a + b) / 2, low, (a + b) / 2, high)
        name = "ประตู" if opening["kind"] == "door" else "หน้าต่าง"
        text_y = low + (high - low) * 0.62
        c.setFont(get_pdf_font_name(), 10.0)
        c.setFillColor(white)
        c.rect((a + b) / 2 - 20, text_y - 3, 40, 12, fill=1, stroke=0)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString((a + b) / 2, text_y, name)
        labels.taken.append(((a + b) / 2 - 22, text_y - 4, (a + b) / 2 + 22, text_y + 11))
        left_levels |= {opening["bottom_m"], opening["top_m"]}
        stations += [opening["t0"], opening["t1"]]

    items: list[Rect] = []
    if "devices" in room:
        items = _wall_items(sheet, c, room, side, left, base, unit)
        half = c.stringWidth(WALL_NAMES[side], get_pdf_font_name(bold=True), 11.0) / 2 + 2
        middle, title_y = (left + right) / 2, base + top_m * unit + 14
        labels.taken.append((middle - half, title_y - 4, middle + half, title_y + 13))
    bodies: list[Rect] = []
    drawn = [row for row in room["fixtures"] if _shown(clear, side, row)]
    # Draw the farthest from the viewer first.
    drawn.sort(key=lambda r: min(_on_wall(clear, side, *p)[1] for p in (r["body_m"][:2], r["body_m"][2:])))
    tags = []
    for row in drawn:
        for _, (bx0, by0, bx1, by1), low_mm, high_mm in body_boxes(row):
            t0, t1 = sorted(_on_wall(clear, side, *p)[0] for p in ((bx0, by0), (bx1, by1)))
            c.setLineWidth(0.9)
            c.setFillColor(white)
            _dash(c, row)
            c.rect(left + t0 * unit, base + low_mm / MM_PER_M * unit, (t1 - t0) * unit,
                   (high_mm - low_mm) / MM_PER_M * unit, fill=0 if row["kind"] == "shower" else 1, stroke=1)
            if row["kind"] == "shower":
                stations += [t0, t1]
            else:
                bodies.append((left + t0 * unit, base + low_mm / MM_PER_M * unit,
                               left + t1 * unit, base + high_mm / MM_PER_M * unit))
                right_levels |= {low_mm / MM_PER_M, high_mm / MM_PER_M}
        c.setDash()
        t0, t1 = sorted(_on_wall(clear, side, *p)[0] for p in (row["body_m"][:2], row["body_m"][2:]))
        if row["side"] == side and row["kind"] != "shower":
            stations.append((t0 + t1) / 2)
        tags.append((left + (t0 + t1) / 2 * unit, base + (row["bottom_mm"] + row["top_mm"]) / 2 / MM_PER_M * unit, row["tag"]))
    ports = [p for p in room["ports"] if p["side"] == side and p["kind"] != "floor_drain"
             and not (p["kind"] == "shower" and p["system"] == "drainage")]
    spots = []
    for port in ports:
        if number(port.get("above_floor_mm")) is None or number(port.get("z_m")) is None:
            continue
        px, py = left + port["along_m"] * unit, base + port["above_floor_mm"] / MM_PER_M * unit
        _port_mark(sheet, c, port, px, py, unit)
        labels.hold(px, py, 5)
        spots.append((px, py, f"{port['pipe'] or port['tag']} {port['above_floor_mm']:+.0f}"))
        if port["kind"] == "shower":
            stations.append(port["along_m"])
    # Reserve both strings of level ticks before placing the fixture callouts.
    # Heights are staggered just as they are in _levels.
    for edge, direction, heights in ((left, -1, left_levels), (right, 1, right_levels)):
        last_y = -math.inf
        for height_m in sorted(round(h, 3) for h in heights):
            y = base + height_m * unit
            last_y = max(y - 3.5, last_y + 11.0)
            end = edge + direction * 39
            labels.taken.append((min(edge, end) - 2, y - 7, max(edge, end) + 2, last_y + 11))
    for px, py, text in spots:
        _put(labels, items, px, py, text)
    for px, py, text in tags:
        _put(labels, items, px, py, text, 1.0)
    missing = _wall_codes(labels, items, bodies, room, side, left, base, unit,
                          {p["pipe"] for p in ports if p["pipe"]}) if items else []
    _levels(c, left, base, unit, left_levels, left=True)
    _levels(c, right, base, unit, right_levels, left=False)
    _chain(c, base - 34, [(left + s * unit, s) for s in _stations(stations, size)])
    c.setFont(get_pdf_font_name(bold=True), 11.0)
    c.setFillColor(ACCENT_NAVY)
    c.drawCentredString((left + right) / 2, base + top_m * unit + 14, WALL_NAMES[side])
    c.restoreState()
    return missing


def _shown(clear: Rect, side: str, row: dict[str, Any]) -> bool:
    """Show a body on its own wall and in profile on the nearer side wall. A floor drain stays in the plan."""
    if row["kind"] == "floor_drain":
        return False
    ends = (row["body_m"][:2], row["body_m"][2:])
    out = {s: min(_on_wall(clear, s, *p)[1] for p in ends) for s in SIDES}
    if row["kind"] == "shower":
        return out[side] <= 0.06
    if side == row["side"]:
        return True
    beside = ("B", "D") if row["side"] in "AC" else ("A", "C")
    return side == min(beside, key=lambda s: round(out[s], 3))
