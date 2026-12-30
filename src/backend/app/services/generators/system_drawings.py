"""Site pipes, network conduits and air conditioning of one Run as CAD drawings.

Every line keeps the levels of the frozen record, so its length in CAD is the length in the quantities.
Codes are those of the PDF, the 3D view and the IFC. A Run without these records gets no drawing.
"""
from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from ezdxf.enums import TextEntityAlignment
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_font_profile import canonical_cad_font
from app.services.generators.cad_package_contract import cad_paper_size_mm
from app.services.generators.communication_sheet import KIND_TH
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD, CAD_VIEWPORT_FIT_PADDING, PLAN_DRAWING_SCALES, SHEET_MARGIN_MM, TITLE_BLOCK_HEIGHT_MM, xdata_strings,
)
from app.services.generators.dxf_instance_attributes import add_properties, place_symbol
from app.services.generators.lighting_rcp_generator import _short_room_caption
from app.services.split_ac_layout import _host, _polygon, _wall_axis

Row = dict[str, Any]
Box = tuple[float, float, float, float]

ATTRS = {"ITEM_ID": "item_id", "TAG": "item_id", "TYPE": "item_type", "NAME": "name", "ROOM": "room_id",
         "LEVEL_M": "level_m", "STATUS": "source_status"}
PIPE_LAYERS = {"supply": "P-PIPE-CW", "drain": "P-PIPE-SAN", "vent": "P-PIPE-VNT",
               # Rain shares the drain layer of the office standard. Its codes and tables keep it apart.
               "storm": "P-PIPE-SAN"}
SQUARE = {"grease_trap", "water_meter", "rack"}
TEXT_MM, ROW_MM, PAD_MM, SYMBOL_MM = 2.5, 4.6, 14.0, 1.6
NORTH_M = 2.8  # The strip beside the plan for the north arrow, in metres of the house.
# A larger sheet is used before the plan becomes too small to read.
SHEETS = [("A3", s) for s in PLAN_DRAWING_SCALES if s <= 150] + [
    ("A2", s) for s in PLAN_DRAWING_SCALES if s <= 200] + [(p, s) for p in ("A1", "A0") for s in PLAN_DRAWING_SCALES]


@dataclass
class Table:
    title: str
    headers: tuple[str, ...]
    rows: list[tuple[str, ...]]


@dataclass
class Plan:
    """One plan. Coordinates are metres in the frame of the house."""

    file_name: str
    sheet_number: str
    title_th: str
    title_en: str
    floor: Mapping[str, Any]
    text_layer: str
    symbol_layer: str
    lot: bool
    room_names: bool
    items: list[Row] = field(default_factory=list)
    lines: list[Row] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    riser: tuple[float, float, str] | None = None


@dataclass(frozen=True)
class SystemDrawing:
    file_name: str
    content: bytes
    record: dict[str, Any]


def _text(value: Any) -> str:
    return "–" if value is None or value == "" else str(value)


def _level(value: float | None) -> str:
    return "–" if value is None else f"{float(value):+.3f}"


def _lot(geometry: Mapping[str, Any]) -> list[tuple[float, float]]:
    rows = (geometry.get("ancillary_geometry") or {}).get("site_boundary_vertices") or []
    return [(float(r["x_m"]), float(r["y_m"])) for r in sorted(rows, key=lambda r: r["vertex_order"])]


def _site_plan(input_data: GeneratorInput, ground: Mapping[str, Any]) -> Plan | None:
    from app.services.sanitary_site_works import drafted_site_works

    register = (input_data.calc_results.get("sanitary") or {}).get("route_measurements") or {}
    works = drafted_site_works(register)
    if not works or not works.get("parts"):
        return None
    title = "ผังน้ำดี น้ำทิ้ง น้ำฝน และท่ออากาศนอกบ้าน" if works.get("storm") else "ผังน้ำดี น้ำทิ้ง และท่ออากาศนอกบ้าน"
    plan = Plan("P-SITE.dxf", "P-501", title, "SITE WATER AND DRAINAGE", ground,
                "P-ANNO", "P-FIXT", lot=True, room_names=False)
    plan.items = [{"id": n["id"], "kind": n["kind"], "name": n["name"], "x": n["x_m"], "y": n["y_m"], "z": n["level_m"],
                   "size": n.get("diameter_m") or n.get("side_m"), "square": bool(n.get("side_m")) or n["kind"] in SQUARE}
                  for n in works["nodes"]]
    plan.lines = [{"id": p["id"], "from": p["from"], "to": p["to"], "system": p["system"], "size": p["diameter_mm"],
                   "length_m": p["length_m"], "points": p["points"], "layer": PIPE_LAYERS[p["system"]], "label": p["id"]}
                  for p in works["pipes"]]
    plan.tables = [
        Table("แนวท่อนอกบ้าน", ("รหัส", "จาก > ถึง", "วัสดุ", "DN", "ยาว (ม.)", "ลาด"),
              [(p["id"], f"{p['from']} > {p['to']}", _text(p.get("material")), str(p["diameter_mm"]),
                f"{p['length_m']:.3f}", _text(p.get("slope"))) for p in works["pipes"]]),
        Table("จุดต่อและอุปกรณ์ ระดับแกนท่อ (ม.)", ("รหัส", "ตำแหน่ง", "เข้า", "ออก"),
              [(n["id"], n["name"], _level(n["level_m"]), _level(n.get("level_out_m"))) for n in works["nodes"]])]
    return plan


def _scene(input_data: GeneratorInput, geometry: Mapping[str, Any]) -> Row:
    """The part of the 3D scene that its binders read. They check that each row belongs to this Run."""
    return {"lineage": {"design_run_id": str(input_data.design_run_id)},
            "storeys": [{"id": f["id"], "elevation_m": float(f["level_z_m"])} for f in geometry["floors"]],
            "spaces": [{"room_id": r["id"], "floor_id": r["floor_id"]} for r in geometry["rooms"]]}


def _network_plans(input_data: GeneratorInput, geometry: Mapping[str, Any], names: Mapping[str, str]) -> list[Plan]:
    from app.services.bim_lapin.communication_routes import bind_communication

    electrical = input_data.calc_results.get("electrical") or {}
    layout, surge = electrical.get("communication_layout"), electrical.get("surge_protection") or {}
    # The surge device sits inside the main panel, so its sign is on the panel.
    panels = [d for d in electrical.get("coordination_devices") or [] if d["type"] == "distribution_panel"] if surge else []
    rack = (layout or {}).get("rack")
    if not panels and not rack:
        return []
    scene = _scene(input_data, geometry)
    bind_communication(scene, layout)
    plans: list[Plan] = []
    floors = sorted(geometry["floors"], key=lambda f: int(f["floor_number"]))
    for floor in floors:
        points = [p for p in scene.get("communication_points", []) if p["floor_id"] == floor["id"]]
        guarded = [p for p in panels if p["floor_id"] == floor["id"]]
        if not points and not guarded:
            continue
        number = int(floor["floor_number"])
        routes = [r for r in scene.get("communication_routes", []) if r["floor_id"] == floor["id"]]
        plan = Plan(f"E-NETWORK-F{number}.dxf", f"E-3{number:02d}", f"ผังเดินสายสื่อสาร ชั้น {number}",
                    f"COMMUNICATION PLAN L{number}", floor, "E-TEXT", "E-POWER", lot=floor is floors[0], room_names=True)
        if routes and rack and floor["id"] != rack["floor_id"]:
            source, = (f["floor_number"] for f in floors if f["id"] == rack["floor_id"])
            plan.riser = float(rack["x_m"]), float(rack["y_m"]), f"จาก {rack['mark']} ชั้น {source}"
        plan.items = [{"id": p["id"], "kind": p["kind"], "name": KIND_TH[p["kind"]], "x": p["x_m"], "y": p["y_m"],
                       "z": p["z_m"], "room_id": p["room_id"], "square": p["kind"] in SQUARE} for p in points]
        plan.lines = [{"id": r["id"], "from": r["from"], "to": r["to"], "system": r["system"], "size": r["dn_mm"],
                       "length_m": r["length_m"], "points": r["points"], "layer": "E-CIRC"} for r in routes]
        level = float(floor["level_z_m"])
        plan.tables = [
            Table("จุดสื่อสาร", ("รหัส", "ชนิด", "ห้อง", "สูงจากพื้น (ม.)"),
                  [(p["id"], KIND_TH[p["kind"]], names[p["room_id"]], f"{p['z_m'] - level:.2f}") for p in points]),
            Table("แนวท่อและสาย", ("รหัส", "จาก > ถึง", "ท่อ (มม.)", "สาย", "ยาว (ม.)"),
                  [(r["id"], f"{'แนวเขตด้านถนน' if r['from'] == 'ROAD' else r['from']} > {r['to']}",
                    "–" if r["id"].endswith(":DROP") else str(r["dn_mm"]), _text(r["cables"] or None),
                    f"{r['length_m']:.3f}") for r in routes])]
        plan.tables = [table for table in plan.tables if table.rows]
        for panel in guarded:
            cb, place = surge["breaker"], surge["place"]
            plan.items.append({"id": "SPD", "kind": "surge", "name": surge["name"], "marker": "SURGE_PROTECTION",
                               "x": panel["x_m"], "y": panel["y_m"], "z": level + float(panel["mounting_height_m"] or 0),
                               "room_id": panel["room_id"], "square": True,
                               "own": (f"panel={panel['label']}", f"model={surge['model']}", f"breaker={cb['model']}")})
            plan.tables.append(Table(f"กันไฟกระชากในตู้ {panel['label']}", ("รหัส", "อุปกรณ์", "เบรกเกอร์", "ช่องในตู้"), [
                ("SPD", surge["name"], cb["name"], "ยังไม่มีช่องติดกัน" if place is None else
                 f"แถว {place['row']} โมดูล {place['first_module']}-{place['last_module']}")]))
        plans.append(plan)
    return plans


def _cooling_plan(input_data: GeneratorInput, geometry: Mapping[str, Any], ground: Mapping[str, Any],
                  names: Mapping[str, str]) -> Plan | None:
    from app.services.bim_lapin.cooling_routes import bind_cooling

    layout = (input_data.calc_results.get("hvac") or {}).get("split_layout")
    if not layout:
        return None
    scene = _scene(input_data, geometry)
    bind_cooling(scene, layout)
    if not scene.get("cooling_units"):
        return None
    units, routes = scene["cooling_units"], scene["cooling_routes"]
    level = {f["id"]: int(f["floor_number"]) for f in geometry["floors"]}
    plan = Plan("M-COOLING.dxf", "M-101", "ผังเครื่องปรับอากาศและท่อน้ำยา", "AIR CONDITIONING PIPES", ground,
                "P-ANNO", "P-FIXT", lot=False, room_names=False)
    plan.items = [{"id": u["id"], "kind": "outdoor_unit", "name": u["model"], "x": u["x_m"], "y": u["y_m"], "z": u["z_m"],
                   "room_id": u["room_id"], "outline": u["footprint_m"]} for u in units]
    # The layers of the office standard have no refrigerant layer. The system is in the properties of the line.
    plan.lines = [{"id": r["id"], "from": r["from"], "to": r["to"], "system": r["system"], "size": r["dn_mm"],
                   "length_m": r["length_m"], "points": r["points"], "layer": "S-PIPE",
                   "indoor": r["from"] if r["system"] == "refrigerant" else None} for r in routes]
    plan.tables = [
        Table("เครื่องนอกบ้าน", ("รหัส", "รุ่น", "ห้องที่ใช้"), [(u["id"], u["model"], names[u["room_id"]]) for u in units]),
        Table("ท่อน้ำยาและน้ำทิ้งแอร์", ("รหัส", "จาก > ถึง", "ขนาด (มม.)", "ชั้น", "ยาว (ม.)"),
              [(r["id"], f"{r['from']} > {r['to']}",
                f"{r['liquid_mm']:g}/{r['dn_mm']:g}" if "liquid_mm" in r else f"{r['dn_mm']:g}",
                str(level[r["floor_id"]]), f"{r['length_m']:.3f}") for r in routes])]
    return plan


def system_plans(input_data: GeneratorInput) -> list[Plan]:
    """The plans of a Run that froze these records. An earlier Run keeps the package it was issued with."""
    geometry = (input_data.spec_json or {}).get("architecture_geometry") or {}
    if not geometry.get("floors") or not geometry.get("walls"):
        return []
    ground = min(geometry["floors"], key=lambda f: int(f["floor_number"]))
    names = {r["id"]: _short_room_caption(str(r["name"])) for r in geometry.get("rooms") or []}
    site = _site_plan(input_data, ground)
    network = _network_plans(input_data, geometry, names)
    if not site and not network:
        return []
    cooling = _cooling_plan(input_data, geometry, ground, names)
    return [*([site] if site else []), *network, *([cooling] if cooling else [])]


def _rings(shape: BaseGeometry) -> Iterable[list[tuple[float, float]]]:
    for part in getattr(shape, "geoms", [shape]):
        if isinstance(part, Polygon) and not part.is_empty:
            for ring in (part.exterior, *part.interiors):
                yield [(x * 1000, y * 1000) for x, y, *_ in ring.coords[:-1]]


def _walls(geometry: Mapping[str, Any], floor_id: str) -> tuple[BaseGeometry, list[tuple[str, LineString]]]:
    """Wall outlines of a storey with the openings cut out, and the line of each opening."""
    walls = {str(w["id"]): w for w in geometry["walls"] if w["floor_id"] == floor_id}
    bodies: list[BaseGeometry] = []
    cuts: list[BaseGeometry] = []
    openings: list[tuple[str, LineString]] = []
    for wall in walls.values():
        a, (ux, uy), length = _wall_axis(wall)
        half = float(wall.get("thickness_m") or 0.1) / 2
        bodies.append(LineString([a, (a[0] + ux * length, a[1] + uy * length)]).buffer(half, cap_style="square"))
    for opening in geometry.get("openings") or []:
        host = walls.get(_host(opening))
        if host is None:
            continue
        a, (ux, uy), _length = _wall_axis(host)
        low = float(opening["position_along_wall_m"])
        high = low + float(opening["width_m"])
        line = LineString([(a[0] + ux * low, a[1] + uy * low), (a[0] + ux * high, a[1] + uy * high)])
        cuts.append(line.buffer(float(host.get("thickness_m") or 0.1) / 2 + 0.01, cap_style="flat"))
        openings.append(("A-WIND" if opening.get("opening_type") == "window" else "A-DOOR", line))
    return unary_union(bodies).difference(unary_union(cuts)), openings


class _Labels:
    """Put each code beside its part, clear of codes, symbols, pipes and walls, with a leader when it is far."""

    def __init__(self, space: Any, font: Any, scale: int, area: Box, ink: BaseGeometry, layer: str) -> None:
        self.space, self.font, self.scale, self.area = space, font, scale, box(*area)
        self.ink, self.layer = ink, layer
        self.taken: list[BaseGeometry] = []
        self.leaders: list[BaseGeometry] = []

    def hold(self, x: float, y: float, half: float) -> None:
        self.taken.append(box(x - half, y - half, x + half, y + half))

    def put(self, text: str, x: float, y: float, half: float, tag: str, *, room: Polygon | None = None) -> None:
        """A name of a ``room`` stays inside that room, near its middle, and never gets a leader."""
        height = TEXT_MM * self.scale
        wide, high = self.font.text_width(text) * height * 1.04, height * 1.5
        spots: list[tuple[float, float, float]] = []
        if room is not None:
            x0, y0, x1, y1 = room.bounds
            grid = [(x0 + (x1 - x0) * i / 24, y0 + (y1 - y0) * j / 24, 0.0) for i in range(25) for j in range(25)]
            spots = [(x, y, 0.0), *sorted((s for s in grid if room.covers(Point(s[:2]))), key=lambda s: math.dist(s[:2], (x, y)))]
        else:
            for gap in (1.0, 3.5, 7.0, 11.0, 16.0, 22.0, 29.0, 37.0):
                for step in range(16):
                    angle = math.radians(45 + 22.5 * step)
                    reach = half + gap * self.scale
                    spots.append((x + math.cos(angle) * (reach + wide / 2), y + math.sin(angle) * (reach + high / 2), gap))
        # The middle of a short pipe can lie inside a symbol, so its leader has to cross that symbol.
        others = [other for other in self.taken if not other.covers(Point(x, y))]
        for level in range(3):
            for cx, cy, gap in spots:
                body = box(cx - wide / 2, cy - high / 2, cx + wide / 2, cy + high / 2)
                if not self.area.covers(body) or any(body.intersects(other) for other in self.taken):
                    continue
                far = gap > 3.5
                angle = math.atan2(cy - y, cx - x)
                start = x + math.cos(angle) * half * 1.45, y + math.sin(angle) * half * 1.45
                near = body.exterior.interpolate(body.exterior.project(Point(start)))
                leader = LineString([start, (near.x, near.y)])
                if level < 2 and (body.intersects(self.ink) or any(body.intersects(line) for line in self.leaders)):
                    continue
                if level < 1 and far and any(leader.intersects(other) for other in others):
                    continue
                self.taken.append(body)
                note = self.space.add_text(text, dxfattribs={"layer": self.layer, "height": height, "style": "Standard"})
                note.set_placement((cx, cy), align=TextEntityAlignment.MIDDLE_CENTER)
                note.set_xdata(APPID_SCAFFOLD, xdata_strings("SYSTEM_LABEL", tag))
                if far:
                    self.leaders.append(leader)
                    line = self.space.add_line(start, (near.x, near.y), dxfattribs={"layer": self.layer})
                    line.set_xdata(APPID_SCAFFOLD, xdata_strings("SYSTEM_LEADER", tag))
                return
        if room is None:
            raise ValueError(f"No readable place for {text} on the system drawing")


def _symbol(item: Row, scale: int) -> tuple[list[tuple[Any, ...]], float]:
    """True size when the record has one. Other parts get a small sign of a fixed printed size."""
    x, y = item["x"] * 1000, item["y"] * 1000
    if outline := item.get("outline"):
        ring = [(px * 1000, py * 1000) for px, py in outline]
        return [("loop", ring)], max(max(abs(px - x), abs(py - y)) for px, py in ring)
    half = float(item["size"]) * 500 if item.get("size") else SYMBOL_MM * scale
    kind = item["kind"]
    if kind == "surge":
        return [("loop", [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]),
                ("line", (x + half / 3, y + half * 0.8), (x - half / 3, y)), ("line", (x - half / 3, y), (x + half / 3, y)),
                ("line", (x + half / 3, y), (x - half / 3, y - half * 0.8))], half
    if item.get("square"):
        return [("loop", [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)])], half
    if kind == "entry":
        return [("loop", [(x, y + half), (x + half, y), (x, y - half), (x - half, y)])], half
    if kind == "data_tv":
        return [("loop", [(x - half, y - half), (x + half, y - half), (x, y + half)])], half
    if kind == "cctv":
        return [("loop", [(x - half, y), (x + half, y + half), (x + half, y - half)])], half
    shapes: list[tuple[Any, ...]] = [("circle", (x, y), half)]
    if kind == "wifi":
        shapes.append(("circle", (x, y), half / 3))
    if kind == "pump":
        shapes.append(("loop", [(x - half / 2, y - half / 2), (x + half / 2, y - half / 2), (x, y + half / 2)]))
    return shapes, half


@dataclass(frozen=True)
class _Sheet:
    paper: str
    scale: int
    widths: list[list[float]]
    # Table, first row, end row, column start and top, all in paper millimetres.
    blocks: list[tuple[int, int, int, float, float]]
    size: tuple[float, float]


def _arrange(plan: Plan, plan_m: tuple[float, float], font: Any, heading: Sequence[str]) -> _Sheet:
    """Choose the first sheet and scale that hold the plan and every row of its tables."""
    widths = [[max(font.text_width(cell) for cell in cells) * TEXT_MM * 1.08 + 3.0
               for cells in zip(table.headers, *table.rows, strict=True)] for table in plan.tables]
    titles = [font.text_width(table.title) * TEXT_MM * 1.08 + 3.0 for table in plan.tables]
    head = max(font.text_width(line) for line in heading) * TEXT_MM * 1.08
    for paper, scale in SHEETS:
        page_w, page_h = cad_paper_size_mm({"paper_format": paper})
        room_w = (page_w - 2 * SHEET_MARGIN_MM) / CAD_VIEWPORT_FIT_PADDING
        room_h = (page_h - TITLE_BLOCK_HEIGHT_MM - 3 * SHEET_MARGIN_MM) / CAD_VIEWPORT_FIT_PADDING
        plan_w, plan_h = (1000 * side / scale + 2 * PAD_MM for side in plan_m)
        if plan_h > room_h or plan_w > room_w:
            continue
        x, y, wide = plan_w + 1000 * NORTH_M / scale, len(heading) * ROW_MM + 3.0, head
        low = y
        blocks: list[tuple[int, int, int, float, float]] = []
        for index, table in enumerate(plan.tables):
            first = 0
            while first < len(table.rows):
                fits = int((room_h - y - 2.4 * ROW_MM) / ROW_MM)
                if fits < min(len(table.rows) - first, 3):
                    x, y, wide = x + wide + 6.0, 0.0, 0.0
                    fits = int((room_h - 2.4 * ROW_MM) / ROW_MM)
                end = min(len(table.rows), first + fits)
                blocks.append((index, first, end, x, y))
                y += (end - first + 2.4) * ROW_MM + 4.0
                low, wide = max(low, y), max(wide, sum(widths[index]), titles[index])
                first = end
        if x + wide <= room_w:
            return _Sheet(paper, scale, widths, blocks, (x + wide, max(plan_h, min(low, room_h))))
    raise ValueError(f"{plan.file_name} does not fit a supported sheet")


def _draw_table(space: Any, table: Table, widths: Sequence[float], rows: Sequence[tuple[str, ...]], at: Any,
                x: float, y: float, scale: int, layer: str) -> None:
    height = TEXT_MM * scale

    def write(value: str, left: float, top: float) -> None:
        note = space.add_text(value, dxfattribs={"layer": layer, "height": height, "style": "Standard"})
        note.set_placement(at(left, top + 3.3), align=TextEntityAlignment.LEFT)
        note.set_xdata(APPID_SCAFFOLD, xdata_strings("SYSTEM_TABLE"))

    def rule(top: float) -> None:
        space.add_line(at(x, top), at(x + sum(widths), top), dxfattribs={"layer": layer})

    write(table.title, x, y)
    y += 1.3 * ROW_MM
    rule(y)
    for index, row in enumerate((table.headers, *rows)):
        left = x + 1.0
        for cell, width in zip(row, widths, strict=True):
            write(cell, left, y)
            left += width
        y += ROW_MM
        if index in (0, len(rows)):
            rule(y)


def _draw(plan: Plan, input_data: GeneratorInput, geometry: Mapping[str, Any], audit_tag: str, assembler: Any,
          draw_paper_space: Callable[..., None], draw_north: Callable[..., None], orientation: str) -> SystemDrawing:
    space, font = assembler.msp, canonical_cad_font(1.0)
    walls, openings = _walls(geometry, plan.floor["id"])
    lot = _lot(geometry) if plan.lot else []
    spots = [*lot, *((i["x"], i["y"]) for i in plan.items), *((p[0], p[1]) for r in plan.lines for p in r["points"])]
    for item in plan.items:
        half = float(item.get("size") or 0) / 2
        spots += [(item["x"] - half, item["y"] - half), (item["x"] + half, item["y"] + half), *(item.get("outline") or [])]
    spots += [(walls.bounds[0], walls.bounds[1]), (walls.bounds[2], walls.bounds[3])]
    x0, x1 = min(p[0] for p in spots), max(p[0] for p in spots)
    y0, y1 = min(p[1] for p in spots), max(p[1] for p in spots)
    heading = (plan.title_th, plan.title_en, "PRELIMINARY / NOT FOR CONSTRUCTION", "ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง",
               "เส้นมีระดับจริงในแกน Z หน่วยมิลลิเมตร")
    sheet = _arrange(plan, (x1 - x0, y1 - y0), font, heading)
    scale = sheet.scale
    left, top = x0 * 1000 - PAD_MM * scale, y1 * 1000 + PAD_MM * scale

    def at(px: float, py: float) -> tuple[float, float]:
        return left + px * scale, top - py * scale

    for ring in _rings(walls):
        space.add_lwpolyline(ring, close=True, dxfattribs={"layer": "A-WALL"})
    for layer, line in openings:
        space.add_line(*((x * 1000, y * 1000) for x, y in line.coords), dxfattribs={"layer": layer})
    if lot:
        space.add_lwpolyline([(x * 1000, y * 1000) for x, y in lot], close=True, dxfattribs={"layer": "C-SITE"})

    ink: list[BaseGeometry] = [LineString([*ring, ring[0]]) for ring in _rings(walls)]
    ink += [LineString([(x * 1000, y * 1000) for x, y in line.coords]) for _layer, line in openings]
    if lot:
        ink.append(LineString([(x * 1000, y * 1000) for x, y in [*lot, lot[0]]]))
    for row in plan.lines:
        points = [tuple(1000 * float(value) for value in point) for point in row["points"]]
        axis = space.add_polyline3d(points, dxfattribs={"layer": row["layer"]})
        axis.set_xdata(APPID_SCAFFOLD, xdata_strings(
            "SYSTEM_LINE", f"item_id={row['id']}", f"system={row['system']}", f"from={row['from']}", f"to={row['to']}",
            f"size_mm={row['size']:g}", f"length_m={row['length_m']:.3f}", "source_status=derived_preliminary", audit_tag))
        ink += [LineString([a[:2], b[:2]]) for a, b in pairwise(points) if math.dist(a[:2], b[:2]) > 1]
    labels = _Labels(space, font, scale, (left, y0 * 1000 - PAD_MM * scale, x1 * 1000 + PAD_MM * scale, top),
                     unary_union(ink), plan.text_layer)
    drawn = []
    for item in plan.items:
        shapes, half = _symbol(item, scale)
        x, y = item["x"] * 1000, item["y"] * 1000
        xdata = xdata_strings(item.get("marker", "SYSTEM_ITEM"), f"item_id={item['id']}", f"item_type={item['kind']}", f"name={item['name']}",
                              f"room_id={item.get('room_id') or ''}", f"level_m={item['z']:.3f}",
                              *item.get("own", ()), "source_status=derived_preliminary", audit_tag)
        mark = place_symbol(space, f"SC_SYS_{item['kind'].upper()}", shapes, (x, y), layer=plan.symbol_layer,
                            xdata=xdata, sized=True)
        mark.dxf.insert = (x, y, item["z"] * 1000)
        add_properties(mark, ATTRS, xdata, 2 * half, 2 * half)
        labels.hold(x, y, half)
        drawn.append((item, x, y, half))
    if plan.riser:
        # Where the conduits come up from the rack of another storey. The rack itself is on its own sheet.
        x, y, half = plan.riser[0] * 1000, plan.riser[1] * 1000, SYMBOL_MM * scale
        circle = space.add_circle((x, y), half, dxfattribs={"layer": plan.symbol_layer})
        arrow = space.add_lwpolyline([(x - half / 2, y), (x, y + half * 0.6), (x + half / 2, y), (x, y + half * 0.6),
                                      (x, y - half * 0.6)], dxfattribs={"layer": plan.symbol_layer})
        for part in (circle, arrow):
            part.set_xdata(APPID_SCAFFOLD, xdata_strings("SYSTEM_RISER", audit_tag))
        labels.hold(x, y, half)
        labels.put(plan.riser[2], x, y, half, "system_riser=true")
    for item, x, y, half in drawn:
        labels.put(item["id"], x, y, half, f"label_for={item['id']}")
    for row in plan.lines:
        if row.get("label"):
            a, b = max(pairwise(row["points"]), key=lambda ends: math.dist(ends[0][:2], ends[1][:2]))
            labels.put(row["label"], (a[0] + b[0]) * 500, (a[1] + b[1]) * 500, 0.0, f"label_for={row['id']}")
        if row.get("indoor"):
            x, y = (1000 * float(value) for value in row["points"][0][:2])
            labels.put(row["indoor"], x, y, 0.0, f"label_for={row['id']}")
    if plan.room_names:
        for room in geometry["rooms"]:
            if room["floor_id"] == plan.floor["id"]:
                shape = Polygon([(x * 1000, y * 1000) for x, y in _polygon(geometry, room["id"]).exterior.coords])
                spot = shape.representative_point()
                labels.put(_short_room_caption(str(room["name"])), spot.x, spot.y, 0.0, f"room_name={room['id']}", room=shape)

    draw_north(space, (x1 - x0) * 1000 + PAD_MM * scale, (y1 - y0) * 1000, x0 * 1000, y0 * 1000, orientation, audit_tag,
               site_boundary=input_data.dxf_composition.site_boundary if input_data.dxf_composition else None)
    column = (x1 - x0) * 1000 / scale + 2 * PAD_MM + 1000 * NORTH_M / scale
    for index, words in enumerate(heading):
        note = space.add_text(words, dxfattribs={"layer": plan.text_layer, "height": TEXT_MM * scale, "style": "Standard"})
        note.set_placement(at(column, index * ROW_MM + 3.3), align=TextEntityAlignment.LEFT)
    for index, first, end, x, y in sheet.blocks:
        table = plan.tables[index]
        _draw_table(space, table, sheet.widths[index], table.rows[first:end], at, x, y, scale, plan.text_layer)

    number = int(plan.floor["floor_number"])
    right, bottom = at(*sheet.size)
    draw_paper_space(
        assembler.doc, input_data, audit_tag, 1, input_data.design_run_id, input_data.export_id, (left, bottom, right, top),
        scale, number, sheet_number=plan.sheet_number, drawing_title=plan.title_en, source_status="derived_preliminary",
        viewport_policy={"paper_format": sheet.paper, "display_scale": f"1:{scale}"})
    assembler.add_anchor((0.0, 0.0), audit_tag, number, str(input_data.project_id), str(input_data.spec_id),
                         str(input_data.design_run_id), str(input_data.export_id))
    content = assembler.write_buffer(input_data=input_data)
    return SystemDrawing(plan.file_name, content, {
        "file_name": plan.file_name, "sheet_number": plan.sheet_number, "title": plan.title_en,
        "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content), "paper_format": sheet.paper,
        "drawing_scale": f"1:{scale}", "source_status": "derived_preliminary",
        "items": [item["id"] for item in plan.items if "marker" not in item],
        "devices": [item["id"] for item in plan.items if "marker" in item],
        "lines": {row["id"]: row["length_m"] for row in plan.lines}})


def build_system_drawings(
    input_data: GeneratorInput, *, audit_tag: str, orientation: str, assembler_factory: Callable[[], Any],
    draw_paper_space: Callable[..., None], draw_north: Callable[..., None],
) -> list[SystemDrawing]:
    geometry = (input_data.spec_json or {}).get("architecture_geometry") or {}
    return [_draw(plan, input_data, geometry, audit_tag, assembler_factory(), draw_paper_space, draw_north, orientation)
            for plan in system_plans(input_data)]
