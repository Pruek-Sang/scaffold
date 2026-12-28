"""Independent source/curve reader for serialized RCP sheet namespaces."""

from collections import Counter
import hashlib
import json
import math

from ezdxf.addons.drawing.properties import RenderContext
from ezdxf.path import make_path
from shapely.geometry import LineString, Point, Polygon

from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.cad_symbols import symbol_parts


def verify_rcp_sheet_controls(document, sheet, floor, devices, rotation_deg, stair_sources=()):
    identity = sheet["sheet_id"]
    entities = [entity for entity in document.modelspace() if data(entity).get("cad_sheet_id") == identity]
    room_ids = {str(room["id"]) for room in floor.rooms}
    if sheet.get("viewport_crop_mode") == "source_rcp_room":
        room_ids = {sheet["viewport_crop_source_id"]}
    stair_polygons = {}
    if not sheet.get("viewport_crop_mode"):
        for device in devices:
            if device.floor_number != floor.floor_number or not device.properties.get("stair_shaft_id"):
                continue
            shafts = [row for row in stair_sources if str(row["id"]) == device.properties["stair_shaft_id"]]
            assert len(shafts) == 1 and device.room_id is None, ("RCP_EXPORT_STAIR_OWNER", str(device.id))
            geometry = shafts[0]["properties"]["stair_geometry"]
            encoded = json.dumps({key: value for key, value in geometry.items() if key != "geometry_sha256"},
                                 sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            assert hashlib.sha256(encoded).hexdigest() == geometry["geometry_sha256"] == device.properties["stair_geometry_sha256"]
            landing = [row for row in geometry["landings"] if row["id"] == device.properties["landing_id"]
                       and row["role"] == "floor_access"]
            assert len(landing) == 1 and abs(landing[0]["level_mm"] - floor.level_z_mm) < .001
            polygon = Polygon([point[:2] for point in landing[0]["vertices_mm"]])
            assert polygon.is_valid and polygon.contains(Point(device.x_mm, device.y_mm))
            stair_polygons[str(device.id)] = polygon
    sources = {str(row.id): row for row in devices if row.floor_number == floor.floor_number
               and (str(row.room_id) in room_ids or str(row.id) in stair_polygons) and (row.device_type in {
                   "light", "light_fixture", "lighting_fixture"} or "switch" in row.device_type)}
    assert sources, ("RCP_EXPORT_EMPTY_SOURCE", identity)
    circles = [entity for entity in symbol_parts(entities) if entity.dxftype() == "CIRCLE"
               and {"RCP_LIGHT", "RCP_SWITCH"}.intersection(markers(entity))]
    assert Counter(data(entity)["device_id"] for entity in circles) == Counter({key: 1 for key in sources}), (
        "RCP_EXPORT_SYMBOL_INVENTORY", identity)
    angle = math.radians(rotation_deg)

    def rotated(point):
        x, y = point
        return (x*math.cos(angle)+y*math.sin(angle), -x*math.sin(angle)+y*math.cos(angle))

    first = circles[0]
    source = sources[data(first)["device_id"]]
    anchor = rotated((source.x_mm, source.y_mm))
    offset = first.dxf.center.x-anchor[0], first.dxf.center.y-anchor[1]

    def projected(point):
        x, y = rotated(point)
        return x+offset[0], y+offset[1]

    for entity in circles:
        source = sources[data(entity)["device_id"]]
        assert math.dist(tuple(entity.dxf.center)[:2], projected((source.x_mm, source.y_mm))) < 1e-6, (
            "RCP_EXPORT_SYMBOL_COORDINATES", identity, str(source.id))
        radius = 100. if "switch" in source.device_type else 120.
        assert abs(entity.dxf.radius-radius) < 1e-6, ("RCP_EXPORT_SYMBOL_RADIUS", identity, str(source.id))
    rooms = {str(row["id"]): row for row in floor.rooms if str(row["id"]) in room_ids}
    boundaries = [entity for entity in entities if entity.dxftype() == "LWPOLYLINE"
                  and "RCP_ROOM" in markers(entity)]
    assert Counter(data(entity)["room_id"] for entity in boundaries) == Counter({key: 1 for key in rooms}), (
        "RCP_EXPORT_ROOM_INVENTORY", identity)
    polygons = {}
    for boundary in boundaries:
        room_id = data(boundary)["room_id"]
        wanted = [projected(point) for point in rooms[room_id]["boundary_vertices"]]
        actual = [tuple(point) for point in boundary.get_points("xy")]
        assert boundary.closed and len(actual) == len(wanted) and all(
            math.dist(a, b) < 1e-6 for a, b in zip(actual, wanted, strict=True)), (
                "RCP_EXPORT_ROOM_COORDINATES", identity, room_id)
        polygons[room_id] = Polygon(wanted)
    expected = {}
    remote = {}
    all_sources = {str(row.id): row for row in devices}
    for switch_id, switch in sources.items():
        if "switch" not in switch.device_type:
            continue
        targets = switch.properties.get("controlled_device_ids",
            switch.properties.get("controls", switch.properties.get("controlled_devices")))
        assert isinstance(targets, list) and len(targets) == len(set(targets)), ("RCP_EXPORT_SOURCE_RELATION", switch_id)
        for target in targets:
            light = all_sources[str(target)]
            if switch.properties.get("stair_shaft_id"):
                assert light.device_type == "light" and light.room_id is None
                assert switch.properties["switch_topology"] == "two_location"
                assert light.circuit_id == switch.circuit_id
                assert all(light.properties[key] == switch.properties[key]
                           for key in ("stair_shaft_id", "control_group_id", "stair_geometry_sha256"))
                if light.floor_number != floor.floor_number:
                    remote[switch_id, str(target)] = switch, light
                    continue
                assert str(target) in stair_polygons
            else:
                assert str(target) in sources
                assert str(light.room_id) == str(switch.room_id), ("RCP_EXPORT_SOURCE_ROOM", switch_id, target)
            expected[switch_id, str(target)] = switch, light
    controls = [entity for entity in entities if "RCP_CONTROL" in markers(entity)]
    pairs = [(data(entity)["switch_id"], data(entity)["controlled_device_id"]) for entity in controls]
    assert Counter(pairs) == Counter({key: 1 for key in expected}), ("RCP_EXPORT_CONTROL_INVENTORY", identity)
    context = RenderContext(document)
    records = []
    for entity, pair in zip(controls, pairs, strict=True):
        switch, light = expected[pair]
        points = [tuple(point)[:2] for point in make_path(entity).flattening(.01)]
        assert math.dist(points[0], projected((switch.x_mm, switch.y_mm))) < 1e-6 and math.dist(
            points[-1], projected((light.x_mm, light.y_mm))) < 1e-6, ("RCP_EXPORT_CONTROL_ANCHOR", identity, pair)
        a, b = points[0], points[-1]
        dx, dy = b[0]-a[0], b[1]-a[1]
        chord = math.hypot(dx, dy)
        assert chord > 0, ("RCP_EXPORT_DEGENERATE", identity, pair)
        departure = max(abs(dx*(y-a[1])-dy*(x-a[0]))/chord for x, y in points)
        assert departure > .1, ("RCP_EXPORT_STRAIGHT_CONTROL", identity, pair, departure)
        pattern = list(context.resolve_all(entity).linetype_pattern)
        assert len(pattern) >= 2 and all(math.isfinite(value) and value > 0 for value in pattern), (
            "RCP_EXPORT_CONTINUOUS_CONTROL", identity, pair, pattern)
        room_id = str(switch.room_id)
        ink = LineString(points)
        polygon = (Polygon([projected(point) for point in stair_polygons[pair[0]].exterior.coords])
                   if pair[0] in stair_polygons else polygons[room_id])
        assert ink.is_simple and polygon.buffer(1.).covers(ink), ("RCP_EXPORT_SOURCE_REGION_ESCAPE", identity, pair)
        for symbol in circles:
            if data(symbol)["device_id"] not in pair:
                assert ink.distance(Point(tuple(symbol.dxf.center)[:2])) >= symbol.dxf.radius+25.-1e-6, (
                    "RCP_EXPORT_UNPAIRED_SYMBOL", identity, pair, data(symbol)["device_id"])
        meta = data(entity)
        assert meta["room_id"] == room_id and meta["circuit_id"] == str(switch.circuit_id or light.circuit_id), (
            "RCP_EXPORT_SOURCE_METADATA", identity, pair)
        assert meta["control_relation"] == "symbolic_not_physical_cable", ("RCP_EXPORT_SYMBOLIC_RELATION", identity, pair)
        records.append({"switch_id": pair[0], "light_id": pair[1], "room_id": room_id,
                        "handle": entity.dxf.handle, "departure_mm": departure, "pattern_mm": pattern})
    continuations = [entity for entity in document.layout(identity).query("TEXT MTEXT")
                     if "RCP_CONTROL_CONTINUATION" in markers(entity)]
    actual_remote = [(data(entity)["switch_id"], data(entity)["controlled_device_id"]) for entity in continuations]
    assert Counter(actual_remote) == Counter({key: 1 for key in remote}), ("RCP_EXPORT_REMOTE_INVENTORY", identity)
    for entity, pair in zip(continuations, actual_remote, strict=True):
        switch, light = remote[pair]
        text = entity.plain_text() if entity.dxftype() == "MTEXT" else entity.dxf.text
        assert text == f"{switch.label} TO {light.label} / E-1{light.floor_number:02d}"
        assert float(entity.dxf.char_height if entity.dxftype() == "MTEXT" else entity.dxf.height) >= 2.5
        assert not entity.dxf.get("invisible", 0)
    return {"sheet_id": identity, "room_ids": sorted(room_ids), "device_ids": sorted(sources),
            "controls": records, "remote_controls": actual_remote}
