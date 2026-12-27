"""Necessary depicted-vehicle portal bound, not a selected vehicle/swept path."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, replace
import json
import math
import uuid

import networkx as nx
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.services.calculators.layout_engine import RoomLayout
from app.services.calculators.opening_layout import derive_preliminary_openings
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.cad_symbols import symbol_parts


def parking_access_readback(document, floor, *, frontage_y_mm=None):
    before = deepcopy(floor)
    rooms = {str(row["id"]): row for row in floor.rooms}
    walls = {str(row["id"]): row for row in floor.wall_segments}
    doors = {str(row["id"]): row for row in floor.openings if row["opening_type"] == "door"}
    assert len(doors) == sum(row["opening_type"] == "door" for row in floor.openings)
    graph = nx.Graph()
    graph.add_nodes_from(["EXTERIOR", *rooms])
    parts = list(symbol_parts(document.modelspace()))
    symbols = {data(row)["opening_id"]: row for row in document.modelspace()
               if row.dxftype() == "INSERT" and "OPENING" in markers(row)}
    arcs = [row for row in parts if row.dxftype() == "ARC" and "OPENING" in markers(row)]
    assert sorted(data(row)["opening_id"] for row in arcs) == sorted(doors), "R16-PARKING_DOOR_INVENTORY"
    door_rows = []
    for identity, door in doors.items():
        host = walls[str(door["host_wall_segment_id"])]
        start = (host["start_x_mm"], host["start_y_mm"])
        end = (host["end_x_mm"], host["end_y_mm"])
        length = math.dist(start, end)
        unit = tuple((end[i]-start[i])/length for i in range(2))
        offset, width = float(door["position_along_wall_mm"]), float(door["width_mm"])
        assert width > 0 and offset >= 0 and offset+width <= length+1e-6
        first = tuple(start[i]+unit[i]*offset for i in range(2))
        second = tuple(start[i]+unit[i]*(offset+width) for i in range(2))
        threshold = LineString([first, second])
        candidates = [row for row in parts if row.dxftype() == "LINE" and "OPENING" in markers(row)
                      and data(row).get("opening_id") == identity
                      and LineString([tuple(row.dxf.start)[:2], tuple(row.dxf.end)[:2]]).hausdorff_distance(threshold) < 1e-6]
        arc = next(row for row in arcs if data(row)["opening_id"] == identity)
        assert len(candidates) == 1 and abs(arc.dxf.radius-width) < 1e-6, "R16-PARKING_APERTURE_GEOMETRY"
        owner = str(door["room_id"])
        target = str(door["connects_to_room_id"]) if door.get("connects_to_room_id") else "EXTERIOR"
        assert owner in rooms and (target in rooms or target == "EXTERIOR" and host["is_exterior"])
        if not graph.has_edge(owner, target) or graph[owner][target]["width_mm"] < width:
            graph.add_edge(owner, target, width_mm=width, opening_id=identity)
        door_rows.append({"opening_id": identity, "owner": owner, "target": target,
                          "nominal_aperture_upper_bound_mm": width, "symbol_handle": symbols[identity].dxf.handle,
                          "opening_subtype": door["opening_subtype"]})
    vehicle_rows = []
    for opening in floor.openings:
        if opening["opening_type"] != "opening" or opening.get("opening_subtype") != "vehicle_open_front":
            continue
        identity, owner = str(opening["id"]), str(opening["room_id"])
        host = walls[str(opening["host_wall_segment_id"])]
        assert owner in rooms and rooms[owner]["room_type"] in {"parking", "garage"}, "R16-PARKING_VEHICLE_OWNER"
        assert host["is_exterior"] and opening.get("connects_to_room_id") is None, "R16-PARKING_VEHICLE_NOT_EXTERIOR"
        assert host["segment_order"] == 1, "R16-PARKING_VEHICLE_FRONT_WALL"
        start = (host["start_x_mm"], host["start_y_mm"])
        end = (host["end_x_mm"], host["end_y_mm"])
        length = math.dist(start, end)
        offset, width = float(opening["position_along_wall_mm"]), float(opening["width_mm"])
        assert width > 0 and offset >= 0 and offset+width <= length+1e-6, "R16-PARKING_VEHICLE_SOURCE_SPAN"
        if frontage_y_mm is not None:
            assert abs(start[1]-frontage_y_mm) < 1e-6 and abs(end[1]-frontage_y_mm) < 1e-6, "R16-PARKING_VEHICLE_SOURCE_FRONTAGE"
        unit = ((end[0]-start[0])/length, (end[1]-start[1])/length)
        normal = (-unit[1], unit[0])
        thickness = float(host["thickness_mm"])
        jambs = [row for row in parts if row.dxftype() == "LINE"
                 and "OPENING" in markers(row) and data(row).get("opening_id") == identity]
        assert len(jambs) == 2, "R16-PARKING_VEHICLE_JAMB_INVENTORY"
        assert not any(data(row).get("opening_id") == identity for row in arcs), "R16-PARKING_VEHICLE_FAKE_SWING"
        expected = []
        for station in (offset, offset+width):
            point = (start[0]+unit[0]*station, start[1]+unit[1]*station)
            expected.append(LineString([(point[0]-normal[0]*thickness/2, point[1]-normal[1]*thickness/2),
                                       (point[0]+normal[0]*thickness/2, point[1]+normal[1]*thickness/2)]))
        assert all(sum(LineString([tuple(row.dxf.start)[:2], tuple(row.dxf.end)[:2]]).hausdorff_distance(segment) < 1e-6
                       for row in jambs) == 1 for segment in expected), "R16-PARKING_VEHICLE_JAMB_GEOMETRY"
        if not graph.has_edge(owner, "EXTERIOR") or graph[owner]["EXTERIOR"]["width_mm"] < width:
            graph.add_edge(owner, "EXTERIOR", width_mm=width, opening_id=identity)
        vehicle_rows.append({"opening_id": identity, "room_id": owner, "host_wall_id": str(host["id"]),
            "source_frontage_y_mm": frontage_y_mm, "nominal_aperture_upper_bound_mm": width,
            "symbol_handle": symbols[identity].dxf.handle, "scope": "SOURCE_OPEN_BAY_NOT_FRAME_HEIGHT_OR_SWEPT_PATH"})
    # Missing straight boundary walls are valid open-front INPUT geometry, not
    # zero-width doors. Outside-room connections remain deliberately optimistic.
    barriers = unary_union([LineString([(row["start_x_mm"], row["start_y_mm"]),
                                       (row["end_x_mm"], row["end_y_mm"])]) for row in walls.values()])
    polygons = {identity: Polygon(row["boundary_vertices"]) for identity, row in rooms.items()}
    open_boundaries = []
    for identity, polygon in polygons.items():
        corners = list(polygon.exterior.coords)
        for first, second in zip(corners, corners[1:]):
            free = LineString([first, second]).difference(barriers)
            parts = list(free.geoms) if hasattr(free, "geoms") else [free]
            for part in parts:
                if part.geom_type != "LineString" or part.length <= 1e-6:
                    continue
                middle = part.interpolate(.5, normalized=True)
                neighbors = [key for key, shape in polygons.items() if key != identity and shape.boundary.distance(middle) < 1e-6]
                target = neighbors[0] if len(neighbors) == 1 else "EXTERIOR"
                if not graph.has_edge(identity, target) or graph[identity][target]["width_mm"] < part.length:
                    graph.add_edge(identity, target, width_mm=part.length)
                open_boundaries.append({"room_id": identity, "optimistic_target": target,
                    "nominal_aperture_upper_bound_mm": part.length, "endpoints_mm": [list(part.coords[0]), list(part.coords[-1])],
                    "scope": "SOURCE_UNWALLED_STRAIGHT_EDGE_OPTIMISTIC_OUTSIDE_ROOM_NOT_PROVEN_STREET_PATH"})
    parking = [row for row in floor.rooms if row["room_type"] in {"parking", "garage"}]
    assert parking
    tree = nx.maximum_spanning_tree(graph, weight="width_mm")
    vehicles = []
    for room in parking:
        identity = str(room["id"])
        bodies = [row for row in document.modelspace().query('INSERT[layer=="A-FIXT"]')
                  if "ARCH_DETAIL" in markers(row) and data(row).get("room_id") == identity]
        shapes = [row for row in symbol_parts(bodies) if row.dxftype() == "LWPOLYLINE" and row.closed]
        assert len(bodies) == len(shapes) == 1, "R16-PARKING_DEPICTED_BODY_INVENTORY"
        body_entity = shapes[0]
        body = Polygon(list(body_entity.get_points("xy")))
        boundary = Polygon(room["boundary_vertices"])
        assert body.is_valid and body.area > 0 and boundary.covers(body), "R16-PARKING_DEPICTED_BODY_GEOMETRY"
        assert data(body_entity).get("quantity_source") == "false"
        corners = list(body.minimum_rotated_rectangle.exterior.coords)
        lengths = [math.dist(first, second) for first, second in zip(corners, corners[1:])]
        assert len(lengths) == 4 and min(lengths) > 0
        lower_bound = min(lengths)
        path = nx.shortest_path(tree, "EXTERIOR", identity) if nx.has_path(tree, "EXTERIOR", identity) else []
        bottleneck = min((tree[first][second]["width_mm"] for first, second in zip(path, path[1:])), default=0.)
        vehicles.append({"room_id": identity, "room_name": room["name"], "body_handle": bodies[0].dxf.handle,
            "body_vertices_mm": [list(point) for point in body.exterior.coords], "body_min_caliper_mm": lower_bound,
            "optimistic_all_room_path": path, "nominal_bottleneck_upper_bound_mm": bottleneck,
            "necessary_depicted_vehicle_width": bool(bottleneck+1e-6 >= lower_bound),
            "profile_status": "PRESENTATION_ONLY_NOT_SELECTED_VEHICLE_OR_QUANTITY",
            "scope": "NECESSARY_PLANAR_WIDTH_ONLY_NOT_CLEAR_FRAME_HEIGHT_TURNING_STREET_OR_SWEPT_PATH"})
    assert floor == before
    return {"vehicles": vehicles, "door_source_ink": door_rows, "vehicle_portal_source_ink": vehicle_rows,
            "open_boundary_upper_bounds": open_boundaries,
            "assumption": "OPTIMISTIC_ALL_ROOMS_NOMINAL_APERTURES_UNWALLED_BOUNDARIES_NO_TURNING_PRIVATE_OR_STREET_FILTER"}


def _signature(openings, rooms):
    names = {room.room_id: room.name for room in rooms}
    assert len(set(names.values())) == len(rooms)
    rows = []
    for opening in openings:
        row = asdict(opening)
        row["room_id"] = names[opening.room_id]
        row["connects_to_room_id"] = names[opening.connects_to_room_id] if opening.connects_to_room_id else "EXTERIOR"
        rows.append(row)
    return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))


def entry_identity_readback(floor, mode: str):
    rooms = [RoomLayout(room_id=uuid.UUID(str(row["id"])), floor_id=floor.floor_id,
        name=row["name"], room_type=row["room_type"], x=row["x"], y=row["y"], width=row["width_m"],
        length=row["length_m"], area_m2=row["area_m2"]) for row in floor.rooms]
    if mode == "source_order":
        first, second = rooms, list(reversed(rooms))
    else:
        assert mode == "uuid_relabel"
        ordered = sorted(rooms, key=lambda row: row.name)
        first = [replace(room, room_id=uuid.UUID(int=index+1)) for index, room in enumerate(ordered)]
        second = [replace(room, room_id=uuid.UUID(int=len(ordered)-index)) for index, room in enumerate(ordered)]
    for old, new in zip(first, reversed(second) if mode == "source_order" else second, strict=True):
        assert {key: value for key, value in asdict(old).items() if key != "room_id"} == {
            key: value for key, value in asdict(new).items() if key != "room_id"}
    before = deepcopy((first, second))
    actual_first = _signature(derive_preliminary_openings(first), first)
    actual_second = _signature(derive_preliminary_openings(second), second)
    assert (first, second) == before
    entries_first = [row for row in actual_first if row["opening_subtype"] == "entry_single_swing"]
    entries_second = [row for row in actual_second if row["opening_subtype"] == "entry_single_swing"]
    assert len(entries_first) == len(entries_second) == 1
    return {"mode": mode, "first_inputs": [asdict(row) for row in first], "second_inputs": [asdict(row) for row in second],
            "first_entries": entries_first, "second_entries": entries_second,
            "entry_semantics_retained": entries_first == entries_second,
            "all_opening_semantics_retained": actual_first == actual_second,
            "scope": "ACTUAL_ENGINE_INPUT_ORDER_OR_UUID_ONLY_VARIATION_NOT_PERSISTED_API_OR_UI"}
