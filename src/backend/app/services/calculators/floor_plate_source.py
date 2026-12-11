"""Explicit preliminary floor regions from frozen geometry,never renderer infill."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from hashlib import sha256
import json
import math
from uuid import UUID
from typing import TypedDict

from shapely import normalize, union_all
from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import LineString, MultiPolygon, Polygon, box

from app.services.calculators.stair_geometry import ENCLOSED_STOREYS_RULE
from app.services.stair_surface_source import validate_stair_surfaces


FLOOR_PLATE_SCHEMA = "scaffold.floor_plate/1"
FLOOR_PLATE_RULE = "SCAFFOLD-NEW-RUN-PRELIMINARY-FLOOR/1"


class FloorPlateSourceError(ValueError):
    """Invalid source must not become a guessed structural floor."""


def _require(condition: bool, path: str) -> None:
    if not condition:
        raise FloorPlateSourceError(f"FLOOR_PLATE_SOURCE: {path}")


def _object(value: object, path: str) -> Mapping[str, object]:
    _require(isinstance(value, dict), path)
    assert isinstance(value, dict)
    return value


def _rows(value: object, path: str) -> list[Mapping[str, object]]:
    _require(isinstance(value, list), path)
    assert isinstance(value, list)
    return [_object(row, f"{path}[{i}]") for i, row in enumerate(value)]


def _number(value: object, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise FloorPlateSourceError(f"FLOOR_PLATE_SOURCE: {path} needs finite numeric source")
    return float(value)


def _id(row: Mapping[str, object], field: str) -> str:
    value = row.get(field)
    _require(isinstance(value, str) and bool(value), field)
    assert isinstance(value, str)
    try:
        UUID(value)
    except ValueError as error:
        raise FloorPlateSourceError(f"FLOOR_PLATE_SOURCE: invalid {field}") from error
    return value


def _hash(value: object) -> str:
    try:
        return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    except (ValueError, TypeError) as error:
        raise FloorPlateSourceError("FLOOR_PLATE_SOURCE: non-JSON/nonfinite basis") from error


def _unique(rows: list[Mapping[str, object]], path: str) -> dict[str, Mapping[str, object]]:
    result: dict[str, Mapping[str, object]] = {}
    for row in rows:
        identity = _id(row, "id")
        _require(identity not in result, f"{path} duplicate id {identity}")
        result[identity] = row
    return result


def derive_floor_plate_sources(
    snapshot: Mapping[str, object], *, gross_regions: dict[str, Polygon | MultiPolygon] | None = None,
    net_regions: dict[str, Polygon | MultiPolygon] | None = None,
) -> list[dict[str, object]]:
    """Build a proposal explicitly at new-run capture;do not call on export read."""
    lineage = {key: _id(snapshot, key) for key in ("project_id", "spec_id", "design_run_id")}
    floors = _unique(_rows(snapshot.get("floors"), "floors"), "floors")
    _require(bool(floors), "floors missing")
    rooms = _unique(_rows(snapshot.get("rooms"), "rooms"), "rooms")
    boundaries = _unique(_rows(snapshot.get("boundaries"), "boundaries"), "boundaries")
    walls = _unique(_rows(snapshot.get("walls"), "walls"), "walls")
    ancillary = _object(snapshot.get("ancillary_geometry"), "ancillary_geometry")
    shafts = _unique(_rows(ancillary.get("stair_shafts", []), "stair_shafts"), "stair_shafts")
    numbered: dict[int, Mapping[str, object]] = {}
    for floor in floors.values():
        number = _number(floor.get("floor_number"), "floor_number")
        _require(number.is_integer() and number >= 1 and int(number) not in numbered, "ambiguous floor number")
        numbered[int(number)] = floor
        _require(floor.get("project_id") == lineage["project_id"]
                 and floor.get("source_spec_id") == lineage["spec_id"], "floor project/spec lineage")
        _require(_number(floor.get("slab_thickness_m"), "slab_thickness_m") > 0, "nonpositive slab thickness")
        _number(floor.get("level_z_m"), "level_z_m")
    for collection, rows in (("rooms", rooms), ("boundaries", boundaries), ("walls", walls)):
        for row in rows.values():
            _require(row.get("floor_id") in floors and row.get("project_id") == lineage["project_id"]
                     and row.get("source_spec_id") == lineage["spec_id"], f"{collection} floor/project/spec lineage")
            if collection != "rooms":
                room_id = _id(row, "room_id")
                _require(room_id in rooms and rooms[room_id]["floor_id"] == row["floor_id"], f"{collection} room owner")

    surfaces: dict[str, Mapping[str, object]] = {}
    for identity, shaft in shafts.items():
        _require(shaft.get("project_id") == lineage["project_id"]
                 and shaft.get("source_spec_id") == lineage["spec_id"]
                 and shaft.get("floor_id") in floors, "stair project/spec/floor lineage")
        bottom = _number(shaft.get("bottom_floor_number"), "stair.bottom_floor_number")
        top = _number(shaft.get("top_floor_number"), "stair.top_floor_number")
        _require(bottom.is_integer() and top.is_integer() and int(bottom) in numbered and int(top) in numbered,
                 "stair served floors")
        _require(shaft["floor_id"] == numbered[int(bottom)]["id"], "stair lower floor owner")
        transported = {**shaft, **{f"{key}_mm": _number(shaft.get(f"{key}_m"), f"stair.{key}_m")*1000
                                  for key in ("x", "y", "width", "length")}}
        try:
            geometry = validate_stair_surfaces(transported,
                bottom_level_mm=_number(numbered[int(bottom)]["level_z_m"], "stair.bottom_level")*1000,
                top_level_mm=_number(numbered[int(top)]["level_z_m"], "stair.top_level")*1000)
        except ValueError as error:
            raise FloorPlateSourceError(f"FLOOR_PLATE_SOURCE: stair {identity}: {error}") from error
        _require(geometry is not None, f"stair {identity} actual surfaces missing")
        assert geometry is not None
        surfaces[identity] = geometry

    result: list[dict[str, object]] = []
    for number, floor in sorted(numbered.items()):
        identity = _id(floor, "id")
        floor_rooms = {k:v for k,v in rooms.items() if v["floor_id"] == identity}
        floor_boundaries = {k:v for k,v in boundaries.items() if v["floor_id"] == identity}
        floor_walls = {k:v for k,v in walls.items() if v["floor_id"] == identity}
        _require(bool(floor_rooms) and bool(floor_walls), f"floor {identity} room/wall inventory missing")
        polygons: list[Polygon] = []
        for room_id, room in sorted(floor_rooms.items()):
            vertices = [r for r in floor_boundaries.values() if r["room_id"] == room_id]
            orders = [_number(r.get("vertex_order"), "boundary.vertex_order") for r in vertices]
            _require(len(vertices) >= 3 and all(v.is_integer() for v in orders)
                     and min(orders) >= 0
                     and sorted(orders) == list(range(int(min(orders)), int(min(orders))+len(vertices))),
                     f"room {room_id} vertex order")
            _require(not any(r.get("is_arc_midpoint") for r in vertices), "curved boundary needs explicit supported source")
            vertices.sort(key=lambda r: _number(r["vertex_order"], "boundary.vertex_order"))
            polygon = Polygon([(_number(r.get("x_m"), "boundary.x_m"), _number(r.get("y_m"), "boundary.y_m"))
                               for r in vertices])
            _require(polygon.is_valid and polygon.area > 0, f"room {room_id} invalid polygon")
            area = _number(room.get("area_sqm"), "room.area_sqm")
            _require(area > 0 and abs(area-polygon.area) <= .011, f"room {room_id} area/boundary mismatch")
            polygons.append(polygon)
        for wall in floor_walls.values():
            line = LineString([(_number(wall.get(f"{end}_x_m"), f"wall.{end}_x_m"),
                                _number(wall.get(f"{end}_y_m"), f"wall.{end}_y_m")) for end in ("start", "end")])
            thickness = _number(wall.get("thickness_m"), "wall.thickness_m")
            _require(line.length > 0 and thickness > 0, "wall length/thickness")
            polygons.append(line.buffer(thickness/2, cap_style=2))
        holes: list[Polygon] = []
        source_stairs = []
        for shaft_id, geometry in sorted(surfaces.items()):
            shaft = shafts[shaft_id]
            if not int(_number(shaft["bottom_floor_number"], "stair.bottom_floor_number")) <= number <= int(
                    _number(shaft["top_floor_number"], "stair.top_floor_number")):
                continue
            landing_ids = []
            for landing in _rows(geometry.get("landings"), "stair.landings"):
                if abs(_number(landing.get("level_mm"), "landing.level_mm")/1000-
                       _number(floor["level_z_m"], "floor.level_z_m")) <= 1e-9:
                    points = landing.get("vertices_mm")
                    assert isinstance(points, list)
                    polygons.append(Polygon([(p[0]/1000, p[1]/1000) for p in points]))
                    landing_ids.append(landing["id"])
            props = _object(shaft.get("properties", {}), "stair.properties")
            provenance = _object(props.get("input_provenance", {}), "stair.input_provenance")
            if provenance.get("placement_rule") == ENCLOSED_STOREYS_RULE:
                rectangle = _object(geometry.get("reservation_mm"), "stair.reservation")
                x = _number(rectangle.get("x"), "stair.x") / 1000
                y = _number(rectangle.get("y"), "stair.y") / 1000
                width = _number(rectangle.get("width"), "stair.width") / 1000
                length = _number(rectangle.get("length"), "stair.length") / 1000
                shaft_region = box(x, y, x + width, y + length)
                _require(union_all(polygons).buffer(0.00001).covers(shaft_region.boundary),
                    "enclosed stair reservation must be bounded by source architecture")
                polygons.append(shaft_region)
            upper = number == int(_number(shaft["top_floor_number"], "stair.top_floor_number"))
            if upper:
                points = geometry.get("upper_void_vertices_mm")
                assert isinstance(points, list)
                holes.append(Polygon([(p[0]/1000, p[1]/1000) for p in points]))
            source_stairs.append({"shaft_id": shaft_id, "geometry_sha256": geometry["geometry_sha256"],
                                  "landing_ids": landing_ids, "upper_void_applied": upper})
        try:
            gross = union_all(polygons)
            region = normalize(gross.difference(union_all(holes)))
        except GEOSException as error:
            raise FloorPlateSourceError(f"FLOOR_PLATE_SOURCE: topology {identity}: {error}") from error
        _require(isinstance(region, (Polygon, MultiPolygon)) and region.is_valid and not region.is_empty,
                 f"floor {identity} invalid net region")
        assert isinstance(region, (Polygon, MultiPolygon))
        if net_regions is not None:
            net_regions[identity] = region
        if gross_regions is not None:
            _require(isinstance(gross, (Polygon, MultiPolygon)) and gross.is_valid,
                     f"floor {identity} invalid gross plan region")
            assert isinstance(gross, (Polygon, MultiPolygon))
            gross_regions[identity] = gross
        parts = [region] if isinstance(region, Polygon) else list(region.geoms)
        parts.sort(key=lambda p: tuple(p.exterior.coords))
        regions = [{"exterior_m": [[float(x), float(y)] for x,y in p.exterior.coords[:-1]],
                    "holes_m": sorted([[[float(x), float(y)] for x,y in ring.coords[:-1]] for ring in p.interiors])}
                   for p in parts]
        basis = {"lineage": lineage, "floor": {k:v for k,v in floor.items() if k != "floor_plate_source"},
                 "rooms": [r for _,r in sorted(floor_rooms.items())],
                 "boundaries": [r for _,r in sorted(floor_boundaries.items())],
                 "walls": [r for _,r in sorted(floor_walls.items())],
                 "stairs": [shafts[_id(r, "shaft_id")] for r in source_stairs]}
        profile: dict[str, object] = {"schema": FLOOR_PLATE_SCHEMA, "source_rule": FLOOR_PLATE_RULE,
            "units": "m", **lineage, "floor_id": identity, "floor_number": number,
            "regions": regions, "net_area_m2": region.area,
            "source_room_ids": sorted(floor_rooms), "source_boundary_ids": sorted(floor_boundaries),
            "source_wall_ids": sorted(floor_walls), "source_stair_refs": source_stairs,
            "source_geometry_sha256": _hash(basis), "source_status": "derived_preliminary",
            "review_status": "needs_engineer_review", "assumptions": [
                "Source room polygons plus wall strips and level-matched landings; no implicit infill.",
                "Only sourced upper-floor stair voids removed; no shaft rectangle subtraction.",
                "Proposed slab footprint; structural review required."]}
        profile["profile_sha256"] = _hash(profile)
        result.append(profile)
    return result


def validate_floor_plate_sources(
    snapshot: Mapping[str, object], *, gross_regions: dict[str, Polygon | MultiPolygon] | None = None,
    net_regions: dict[str, Polygon | MultiPolygon] | None = None,
) -> list[dict[str, object]] | None:
    """Verify supplied profiles against source;absence never triggers derivation."""
    floors = _rows(snapshot.get("floors"), "floors")
    if not any("floor_plate_source" in floor for floor in floors):
        return None
    pending_gross: dict[str, Polygon | MultiPolygon] = {}
    pending_net: dict[str, Polygon | MultiPolygon] = {}
    expected = derive_floor_plate_sources(
        snapshot, gross_regions=pending_gross if gross_regions is not None else None,
        net_regions=pending_net if net_regions is not None else None,
    )
    supplied = {_id(floor, "id"): floor.get("floor_plate_source") for floor in floors}
    for profile in expected:
        identity = str(profile["floor_id"])
        _require(supplied.get(identity) == profile, f"floor {identity} profile differs from frozen source")
    if gross_regions is not None:
        gross_regions.update(pending_gross)
    if net_regions is not None:
        net_regions.update(pending_net)
    return deepcopy(expected)


class FloorSlabBasis(TypedDict):
    floor_id: str
    floor_number: int
    net_area_m2: float
    slab_thickness_m: float
    profile_sha256: str


def floor_slab_basis(snapshot: Mapping[str, object]) -> list[FloorSlabBasis] | None:
    """Use only supplied,fully validated profiles;legacy callers stay unchanged."""
    profiles = validate_floor_plate_sources(snapshot)
    if profiles is None:
        return None
    floors = _unique(_rows(snapshot.get("floors"), "floors"), "floors")
    result: list[FloorSlabBasis] = []
    for profile in profiles:
        identity = _id(profile, "floor_id")
        result.append({"floor_id": identity,
            "floor_number": int(_number(profile["floor_number"], "floor_number")),
            "net_area_m2": _number(profile["net_area_m2"], "net_area_m2"),
            "slab_thickness_m": _number(floors[identity]["slab_thickness_m"], "slab_thickness_m"),
            "profile_sha256": str(profile["profile_sha256"])})
    return result


def read_floor_plate_region_mm(
    profile: Mapping[str, object], *, floor_id: str, floor_number: int,
) -> Polygon | MultiPolygon:
    """Read supplied topology only;never infer a missing structural outline."""
    _require(profile.get("schema") == FLOOR_PLATE_SCHEMA and profile.get("source_rule") == FLOOR_PLATE_RULE,
             "unsupported floor profile schema/rule")
    _require(profile.get("units") == "m", "floor profile units must be m")
    _require(_id(profile, "floor_id") == floor_id
             and _number(profile.get("floor_number"), "floor_number") == floor_number,
             "floor profile owner differs from drawing floor")
    _require(profile.get("source_status") == "derived_preliminary"
             and profile.get("review_status") == "needs_engineer_review", "floor profile review status")
    _require(profile.get("profile_sha256") == _hash({key:value for key,value in profile.items()
                                                   if key != "profile_sha256"}), "floor profile hash")

    def ring(value: object) -> list[tuple[float, float]]:
        _require(isinstance(value, list) and len(value) >= 3, "floor profile ring")
        assert isinstance(value, list)
        result = []
        for point in value:
            _require(isinstance(point, list) and len(point) == 2, "floor profile point")
            result.append((_number(point[0], "profile.x_m"), _number(point[1], "profile.y_m")))
        return result

    polygons = []
    for region in _rows(profile.get("regions"), "profile.regions"):
        holes = region.get("holes_m")
        _require(isinstance(holes, list), "floor profile holes")
        assert isinstance(holes, list)
        polygon = Polygon(ring(region.get("exterior_m")), [ring(hole) for hole in holes])
        _require(polygon.is_valid and polygon.area > 0, "floor profile invalid polygon")
        polygons.append(polygon)
    _require(bool(polygons), "floor profile regions missing")
    geometry = union_all(polygons)
    _require(isinstance(geometry, (Polygon, MultiPolygon)) and geometry.is_valid and not geometry.is_empty,
             "floor profile invalid net region")
    _require(math.isclose(sum(polygon.area for polygon in polygons), geometry.area, rel_tol=0, abs_tol=1e-9),
             "floor profile overlapping components")
    _require(math.isclose(_number(profile.get("net_area_m2"), "net_area_m2"), geometry.area,
                         rel_tol=0, abs_tol=1e-9), "floor profile net area differs from rings")
    converted = scale(geometry, xfact=1000, yfact=1000, origin=(0, 0))
    assert isinstance(converted, (Polygon, MultiPolygon))
    return converted
