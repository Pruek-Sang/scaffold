"""Measure the site, network and cooling drawings of a CAD package, without the code that draws them."""
from __future__ import annotations

import io
import json
import math
import re
from collections import Counter
from itertools import combinations, pairwise
from typing import Any
from zipfile import ZipFile

import ezdxf
from ezdxf import bbox
from shapely.geometry import LineString, box

from app.services.generators.cad_font_profile import canonical_cad_font
from tests.helpers.report_rcp_cad import data, markers

SYSTEM_FILE = re.compile(r"(P-SITE|M-COOLING|E-NETWORK-F\d+)\.dxf")
Items = dict[str, tuple[float, float, float]]


def _box(entity: Any) -> tuple[float, float, float, float]:
    found = bbox.extents((entity,), fast=True)
    return found.extmin.x, found.extmin.y, found.extmax.x, found.extmax.y


def read_drawing(name: str, content: bytes) -> tuple[Items, dict[str, float]]:
    """Return the place of every part and the length of every line, both measured in metres."""
    document = ezdxf.read(io.StringIO(content.decode("utf8")))
    assert not document.audit().errors, name
    assert document.header["$INSUNITS"] == 4, name
    space = document.modelspace()
    items: Items = {}
    lines: dict[str, float] = {}
    labels: Counter[str] = Counter()
    for entity in space:
        kind, own = markers(entity), data(entity)
        if "SYSTEM_ITEM" in kind:
            values = {row.dxf.tag: row.dxf.text for row in entity.attribs}
            assert entity.dxftype() == "INSERT" and values["ITEM_ID"] == values["TAG"] == own["item_id"], (name, own)
            assert own["item_id"] not in items, (name, own["item_id"])
            items[own["item_id"]] = tuple(value / 1000 for value in entity.dxf.insert)
        elif "SYSTEM_LINE" in kind:
            points = [vertex.dxf.location for vertex in entity.vertices]
            assert own["item_id"] not in lines, (name, own["item_id"])
            lines[own["item_id"]] = math.fsum(a.distance(b) for a, b in pairwise(points)) / 1000
            assert abs(lines[own["item_id"]] - float(own["length_m"])) < 0.002, (name, own)
        elif "SYSTEM_LABEL" in kind:
            labels[str(entity.dxf.text)] += 1
    assert items, name
    assert not [key for key in items if labels[key] != 1], (name, "a part without one printed code")

    # No code covers another, and the sheet shows everything that was drawn.
    boxes = [(e.dxf.text, _box(e)) for e in space.query("TEXT") if "SYSTEM_LABEL" in markers(e)]
    for (one, a), (two, b) in combinations(boxes, 2):
        assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (name, one, two, "codes overlap")
    # A code beside its part stays readable: no pipe, wall, opening or boundary runs through it.
    paths = []
    for entity in space:
        if entity.dxftype() == "LWPOLYLINE":
            corners = [(point[0], point[1]) for point in entity.get_points()]
            paths.append([*corners, corners[0]] if entity.closed else corners)
        elif "SYSTEM_LINE" in markers(entity):
            paths.append([(vertex.dxf.location.x, vertex.dxf.location.y) for vertex in entity.vertices])
        elif entity.dxftype() == "LINE" and entity.dxf.layer in {"A-DOOR", "A-WIND"}:
            paths.append([(entity.dxf.start.x, entity.dxf.start.y), (entity.dxf.end.x, entity.dxf.end.y)])
    segments = [LineString([a, b]) for path in paths for a, b in pairwise(path) if math.dist(a, b) > 1]
    font = canonical_cad_font(1.0)
    for entity in space.query("TEXT"):
        if "label_for" in data(entity):
            middle, height = entity.dxf.align_point, float(entity.dxf.height)
            wide = font.text_width(entity.dxf.text) * height / 2
            body = box(middle.x - wide, middle.y - height / 2, middle.x + wide, middle.y + height / 2)
            assert not any(body.intersects(line) for line in segments), (name, entity.dxf.text, "a line runs through")
    view, = (v for v in document.layout("Layout1").query("VIEWPORT") if int(v.dxf.get("id", 0)) != 1)
    scale = view.dxf.view_height / view.dxf.height
    x, y = view.dxf.view_center_point.x, view.dxf.view_center_point.y
    half_w, half_h = view.dxf.width * scale / 2, view.dxf.view_height / 2
    drawn = bbox.extents(space, fast=True)
    assert x - half_w - 1 <= drawn.extmin.x and drawn.extmax.x <= x + half_w + 1, (name, "wider than the sheet")
    assert y - half_h - 1 <= drawn.extmin.y and drawn.extmax.y <= y + half_h + 1, (name, "higher than the sheet")
    assert all(e.dxf.height / scale >= 2.49 for e in space.query("TEXT") if e.dxf.layer != "X-NORT"), name
    return items, lines


def check_surge_device(content: bytes, ifc: str, electrical: dict[str, Any], floors: dict[str, tuple[int, float]]) -> str:
    """The frozen surge device is once in CAD on the main panel and once in the IFC as properties of that panel."""
    surge = electrical["surge_protection"]
    panel, = (d for d in electrical["coordination_devices"] if d["type"] == "distribution_panel")
    number, level = floors[panel["floor_id"]]
    found = []
    with ZipFile(io.BytesIO(content)) as package:
        for name in sorted(name for name in package.namelist() if SYSTEM_FILE.fullmatch(name)):
            space = ezdxf.read(io.StringIO(package.read(name).decode("utf8"))).modelspace()
            texts = [str(entity.dxf.text) for entity in space.query("TEXT")]
            for entity in space:
                if "SURGE_PROTECTION" in markers(entity):
                    found.append((name, entity.dxf.insert, data(entity), texts))
    (name, spot, own, texts), = found
    assert name == f"E-NETWORK-F{number}.dxf"
    place = panel["x_m"], panel["y_m"], level + float(panel["mounting_height_m"] or 0)
    assert math.dist(tuple(value / 1000 for value in spot), place) < 0.001, (tuple(spot), place)
    assert (own["model"], own["breaker"], own["panel"]) == (surge["model"], surge["breaker"]["model"], panel["label"])
    # Once beside the sign and once in the table, with the names of the single line diagram.
    assert texts.count("SPD") == 2 and {surge["name"], surge["breaker"]["name"]} <= set(texts)
    assert ifc.count("'Pset_ScaffoldSurgeProtection'") == 1, "The IFC panel has no surge device"
    assert f"IFCTEXT('{surge['model']}')" in ifc and f"IFCTEXT('{surge['breaker']['model']}')" in ifc
    return f"SPD {surge['model']} on {panel['label']}"


def electrical_space(content: bytes) -> Any:
    with ZipFile(io.BytesIO(content)) as package:
        return ezdxf.read(io.StringIO(package.read("E-ELECTRICAL.dxf").decode("utf8"))).modelspace()


def check_surge_diagram(space: Any, surge: dict[str, Any]) -> None:
    """The single line diagram draws the frozen device and its breaker once, joined to the panel bus."""
    own = [(entity, data(entity)) for entity in space if data(entity).get("sheet_layout") == "E-SLD"]
    signs = Counter(row["topology_device_id"] for entity, row in own if entity.dxftype() == "INSERT")
    assert signs["SPD"] == signs["SPD-BREAKER"] == signs["PANEL-BUS"] == 1, signs
    joints = Counter(row["connection_id"] for _entity, row in own if "connection_id" in row)
    assert joints["EDGE-SPD-BUS"] >= 1 and joints["EDGE-SPD"] >= 1, joints
    names = {row["topology_device_id"]: "".join(entity.plain_text().split()) for entity, row in own
             if entity.dxftype() == "MTEXT" and "topology_device_id" in row}
    assert "".join(surge["name"].split()) in names["SPD"], names["SPD"]
    assert "".join(surge["breaker"]["name"].split()) in names["SPD-BREAKER"], names["SPD-BREAKER"]
    # A phase line over the neutral bar, the earth bar or the earth sign would read as a joint with it.
    sizes = {row["topology_device_id"]: bbox.extents([entity]) for entity, row in own if entity.dxftype() == "INSERT"
             and row["topology_device_id"] in {"NEUTRAL-BUS", "GROUND-BUS", "EARTH"}}
    bars = {key: box(size.extmin.x, size.extmin.y, size.extmax.x, size.extmax.y) for key, size in sizes.items()}
    assert len(bars) == 3, sorted(bars)
    for entity, row in own:
        if row.get("from_device_id") == "PANEL-BUS" and row["to_device_id"] not in bars:
            path = LineString([point[:2] for point in entity.get_points()])
            crossed = [key for key, size in bars.items() if path.intersects(size)]
            assert not crossed, (row["connection_id"], crossed)


def check_cad_systems(content: bytes, layers: dict[str, Any], run_id: str) -> str:
    """Every part and line of the 3D view is in one drawing, at the same place and with the same length."""
    with ZipFile(io.BytesIO(content)) as package:
        names = sorted(name for name in package.namelist() if SYSTEM_FILE.fullmatch(name))
        read = {name: read_drawing(name, package.read(name)) for name in names}
        manifest = json.loads(package.read("manifest.json"))
        missing = json.loads(package.read("proofs/engineering_gaps.json"))["unsupported_capabilities"]
    assert manifest["design_run_id"] == run_id
    # The package must not deny a system that it draws.
    assert ("HVAC" in missing) is ("M-COOLING.dxf" not in names), missing
    assert sorted(row["file_name"] for row in manifest.get("system_drawings", [])) == names
    groups = (("P-SITE", "site_nodes", "site_routes"), ("E-NETWORK", "communication_points", "communication_routes"),
              ("M-COOLING", "cooling_units", "cooling_routes"))
    counts = []
    for prefix, nodes, routes in groups:
        own = [value for name, value in read.items() if name.startswith(prefix)]
        items: Items = {}
        lines: dict[str, float] = {}
        for found, axes in own:
            assert not items.keys() & found.keys() and not lines.keys() & axes.keys(), prefix
            items |= found
            lines |= axes
        expected = {row["id"]: (row["x_m"], row["y_m"], row["z_m"] if "z_m" in row else row["level_m"])
                    for row in layers.get(nodes) or []}
        assert items.keys() == expected.keys(), (prefix, sorted(items.keys() ^ expected.keys()))
        assert not [key for key in items if math.dist(items[key], expected[key]) > 0.001], prefix
        measured = {row["id"]: row["length_m"] for row in layers.get(routes) or []}
        assert lines.keys() == measured.keys(), (prefix, sorted(lines.keys() ^ measured.keys()))
        assert not [key for key in lines if abs(lines[key] - measured[key]) > 0.002], prefix
        counts.append(f"{prefix} {len(items)} parts {len(lines)} lines")
    return ", ".join(counts)
