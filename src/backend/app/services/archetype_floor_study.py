"""Read-only fixed-frame studies. Never create a spec, a pilot or billable quantities."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from app.services.archetype_stair_study import LEVEL_MM, study_stair
from app.services.pilot_area_ledger import EPS, measure_pilot_floor
from app.services.pilot_layout import reject


class StudyFloor(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    # Code, use, left, front, right and back axes in mm from the front-left axes.
    spans: tuple[tuple[str, str, int, int, int, int], ...]
    # Host, wall (1 front, then CCW), start and width in mm, subtype and far room.
    cuts: tuple[tuple[str, Literal[1, 2, 3, 4], int, int,
                      Literal["single_swing", "sliding", "cased_opening", "vehicle_open_front",
                              "window", "high_window"], str | None], ...]


class Frame(StudyFloor):
    archetype_id: str
    catalog_version: str
    width_mm: int
    depth_mm: int
    parking_count: Literal[1, 2]
    primary_hand: Literal["left", "right"] = "left"
    wall_mm: Literal[150] = 150
    profile: Literal["single", "courtyard", "two_storey", "split_wings", "loft", "double_height"] = "single"
    # Ground-only wing or canopy on wall axes, distinct from an enclosed tall space.
    omitted_upper_mm: tuple[int, int, int, int] | None = None
    upper: StudyFloor | None = None
    stair_front_mm: int | None = None


@lru_cache(maxsize=1)
def _frames() -> dict[tuple[str, str], Frame]:
    """Match on a versioned data key. The gallery and pilot capabilities stay immutable."""
    path = Path(__file__).resolve().parents[1] / "assets/archetypes/floor_studies.json"
    rows = TypeAdapter(list[Frame]).validate_json(path.read_bytes())
    index = {(row.archetype_id, row.catalog_version): row for row in rows}
    if len(index) != len(rows):
        raise reject("Duplicate floor study.")
    return index


def _measure_floor(
    frame: Frame, floor: StudyFloor, floor_number: int, mirror: bool,
) -> dict[str, Any]:
    """Feed both hands through the same wall and circulation ledger as persisted floors."""
    rooms: list[SimpleNamespace] = []
    vertices: list[SimpleNamespace] = []
    walls: list[SimpleNamespace] = []
    openings: list[SimpleNamespace] = []
    wall_m = frame.wall_mm / 1000
    width = frame.width_mm / 1000

    def vertex(x: int, y: int) -> tuple[float, float]:
        # Reflect the entire directed axis including its start. Host distances
        # therefore stay signed in the original direction, even on the right.
        xx = frame.width_mm - frame.wall_mm - x if mirror else x
        return ((xx + frame.wall_mm / 2) / 1000, (y + frame.wall_mm / 2) / 1000)

    for code, kind, left, front, right, back in floor.spans:
        if left >= right or front >= back:
            raise reject("Invalid study room dimensions.", room=code)
        corners = [
            vertex(left, front), vertex(right, front),
            vertex(right, back), vertex(left, back),
        ]
        rooms.append(SimpleNamespace(id=code, room_code=code, room_type=kind))
        for i, (x, y) in enumerate(corners):
            xx, yy = corners[(i + 1) % 4]
            vertices.append(SimpleNamespace(room_id=code, vertex_order=i + 1, x_m=x, y_m=y))
            walls.append(SimpleNamespace(
                id=f"{code}/{i+1}", room_id=code, start_x_m=x, start_y_m=y,
                end_x_m=xx, end_y_m=yy, thickness_m=wall_m, height_m=2.8,
            ))

    for index, (host, order, start, span, subtype, other) in enumerate(floor.cuts):
        window = subtype in {"window", "high_window"}
        kind = "opening" if subtype in {"vehicle_open_front", "cased_opening"} else "door"
        sill, height = (1.6, 0.5) if subtype == "high_window" else (0.9, 1.2)
        openings.append(SimpleNamespace(
            id=f"{host}/{order}/{index}", room_id=host, wall_segment_id=f"{host}/{order}",
            opening_type="window" if window else kind, opening_subtype=subtype,
            position_along_wall_m=start / 1000, width_m=span / 1000,
            height_m=height if window else 2.1, sill_height_m=sill if window else 0.0,
            connects_to_room_id=other,
        ))

    shaft = None
    stair_info: dict[str, Any] = {}
    if frame.stair_front_mm is not None:
        shaft, stair_info = study_stair(
            archetype_id=frame.archetype_id, width_mm=frame.width_mm, wall_mm=frame.wall_mm,
            front_mm=frame.stair_front_mm, mirror=mirror, floor_number=floor_number,
            rooms=rooms, walls=walls, openings=openings,
        )
    # Use a local datum only. No coordination or structural approval follows.
    level = (floor_number - 1) * LEVEL_MM / 1000
    takeoff = measure_pilot_floor(
        SimpleNamespace(id="study", floor_number=floor_number, level_z_m=level, z_top_m=level, slab_thickness_m=0.1),
        rooms, vertices, walls, openings, stair=shaft, study_parking_count=frame.parking_count,
    )
    polygons = [Polygon(r["axis_polygon_m"]) for r in takeoff["rooms"]]
    if shaft:
        polygons.append(Polygon(takeoff["stair"]["reservation_polygon_m"]))
        stair_info.update(takeoff["stair"])
    shell = box(*vertex(0, 0), *vertex(frame.width_mm - frame.wall_mm, frame.depth_mm - frame.wall_mm))
    if floor_number == 2 and frame.omitted_upper_mm is not None:
        left, front, right, back = frame.omitted_upper_mm
        excluded = box(*vertex(left, front), *vertex(right, back))
        if left >= right or front >= back or not shell.covers(excluded):
            raise reject("Ground-only wing exceeds the fixed frame.")
        shell = shell.difference(excluded)
    outline = shell.buffer(wall_m / 2, join_style=2)
    if (shell.geom_type != "Polygon" or shell.interiors
            or shell.symmetric_difference(unary_union(polygons)).area > EPS
            or abs(takeoff["gross_m2"] - outline.area) > EPS):
        raise reject("Study polygons do not cover the fixed frame.")
    from app.services.bounded_relayout import (
        HABITABLE_MIN_TYPES,
        THAI_MIN_BEDROOM_CLEAR_WIDTH_M,
        THAI_MIN_BEDROOM_NET_AREA_M2,
        THAI_MIN_CORRIDOR_CLEAR_WIDTH_M,
    )

    kinds = {r.id: r.room_type for r in rooms}
    windowed = {
        op.room_id for op in openings
        if op.opening_type == "window" and op.connects_to_room_id is None
    }
    for row in takeoff["rooms"]:
        kind = row["type"] = kinds[row["code"]]
        x0, y0, x1, y1 = Polygon(row["clear_polygon_m"]).bounds
        clear_width = min(x1 - x0, y1 - y0)
        if kind in HABITABLE_MIN_TYPES and (
            clear_width < THAI_MIN_BEDROOM_CLEAR_WIDTH_M - EPS
            or row["net_m2"] < THAI_MIN_BEDROOM_NET_AREA_M2 - EPS
        ):
            raise reject("Insufficient clear room dimensions.", room=row["code"])
        if kind == "hallway" and clear_width < THAI_MIN_CORRIDOR_CLEAR_WIDTH_M - EPS:
            raise reject("Insufficient clear corridor width.", room=row["code"])
        if kind == "bedroom" and row["code"] not in windowed:
            raise reject("Bedroom missing an exterior window.", room=row["code"])
    if floor_number == 1 and not any(op.opening_subtype == "vehicle_open_front"
               and op.wall_segment_id == f"{op.room_id}/1" and kinds[op.room_id] == "parking"
               and op.connects_to_room_id is None for op in openings):
        raise reject("Missing direct road-facing parking opening.")
    if floor_number == 1 and frame.profile == "courtyard":
        # The open-to-sky zone must interrupt the front facade between two wings.
        court, = [r for r in takeoff["rooms"] if r["category"] == "courtyard"]
        x0, y0, x1, _ = Polygon(court["clear_polygon_m"]).bounds
        if (abs(y0 - wall_m) > EPS or x0 <= wall_m or x1 >= width - wall_m
                or not any(op.room_id == court["code"] and op.opening_subtype == "cased_opening"
                           and op.wall_segment_id == f"{op.room_id}/1"
                           and op.connects_to_room_id is None
                           and abs(op.position_along_wall_m - wall_m / 2) < EPS
                           and abs(op.width_m - (x1 - x0)) < EPS for op in openings)):
            raise reject("Courtyard needs a continuous opening between the two wings.")
    return {
        "rooms": takeoff["rooms"],
        "openings": [{"axis_m": cut["axis_m"], "subtype": cut["subtype"]} for cut in takeoff["cuts"]],
        "outline_m": [[round(x, 6), round(y, 6)] for x, y in outline.exterior.coords],
        "gross_m2": takeoff["gross_m2"],
        "areas_m2": takeoff["areas_m2"],
        "circulation": takeoff["circulation"],
        **({"stair": stair_info} if shaft else {}),
    }


@lru_cache(maxsize=20)
def _measured_side(frame: Frame, mirror: bool) -> dict[str, Any]:
    ground = _measure_floor(frame, frame, 1, mirror)
    net = ground["areas_m2"]["interior"]
    if frame.upper is not None:
        upper = _measure_floor(frame, frame.upper, 2, mirror)
        if (upper["areas_m2"]["void"] <= 0 or upper["areas_m2"]["stairs"] <= 0
                or upper["stair"]["reservation_polygon_m"] != ground["stair"]["reservation_polygon_m"]):
            raise reject("The stair or slab opening does not match the two floors.")
        if frame.profile in ("loft", "double_height"):
            voids = [r for r in upper["rooms"] if r["category"] == "void"]
            living = [Polygon(r["clear_polygon_m"]) for r in ground["rooms"]
                      if r["type"] in ("living_room", "foyer")]
            if (len(voids) != 1
                    or not any(Polygon(voids[0]["clear_polygon_m"]).difference(room).area <= EPS
                               for room in living)):
                raise reject("The high space must open over the living room or entry.")
        if frame.profile == "split_wings":
            bay, = [r for r in ground["rooms"] if r["category"] == "carport"]
            wing = Polygon(upper["outline_m"])
            if (upper["gross_m2"] >= ground["gross_m2"]
                    or not wing.covers(Polygon(bay["clear_polygon_m"]))):
                raise reject("The two-storey wing must sit above the carport.")
        ground["upper"] = upper
        net += upper["areas_m2"]["interior"]
    ground["interior_total_m2"] = round(net, 8)
    return ground


def frame_study(reference: dict[str, Any], site: dict[str, Any]) -> dict[str, Any] | None:
    """Only called with the server-resolved catalog record and current Brief inputs."""
    frame = _frames().get((reference["archetype_id"], reference["catalog_version"]))
    if frame is None:
        return None
    cfg = reference["suggestions"]
    width, depth = frame.width_mm / 1000, frame.depth_mm / 1000
    expected = cfg["footprint_including_carport_m"]
    bay = cfg["carport_clear_m"]
    has_upper = frame.profile not in ("single", "courtyard")
    if (frame.omitted_upper_mm is not None) != (frame.profile in ("split_wings", "loft")):
        raise reject("Ground-only wing and floor profile disagree.")
    if has_upper != (frame.upper is not None) or has_upper != (frame.stair_front_mm is not None):
        raise reject("A second storey must include a solved stair and both floors.")
    uses = [span[1] for span in frame.spans]
    if frame.upper:
        uses.extend(span[1] for span in frame.upper.spans)
    if ((width, depth) != (expected["width"], expected["depth"])
            or not cfg["allow_mirror_x"] or cfg["floor_profile"] != frame.profile
            or cfg["bedrooms"] != uses.count("bedroom") or cfg["bathrooms"] != uses.count("bathroom")
            or cfg["parking_count"] != frame.parking_count or uses.count("parking") != 1
            or (frame.profile == "courtyard") != bool(cfg.get("intentional_courtyard_notch"))
            or uses.count("courtyard") != int(frame.profile == "courtyard")
            or uses.count("void") != int(frame.profile in ("loft", "double_height"))):
        raise reject("Study no longer matches the selected housing program.")
    sides = {"left": _measured_side(frame, False), "right": _measured_side(frame, True)}
    for side in sides.values():
        parking, = [row for row in side["rooms"] if row["type"] == "parking"]
        x0, y0, x1, y1 = Polygon(parking["clear_polygon_m"]).bounds
        front, = [op for op in side["openings"] if op["subtype"] == "vehicle_open_front"]
        if (abs(x1 - x0 - bay["width"]) > EPS or abs(y1 - y0 - bay["depth"]) > EPS
                or abs(parking["net_m2"] - bay["width"] * bay["depth"]) > EPS
                or abs(front["axis_m"][0][0] - front["axis_m"][1][0]) < bay["width"] - EPS):
            raise reject("Study parking is narrower than the requested vehicle envelope.")
    if (sides["left"]["areas_m2"] != sides["right"]["areas_m2"]
            or has_upper and sides["left"]["upper"]["areas_m2"] != sides["right"]["upper"]["areas_m2"]):
        raise reject("Study takeoff differs across mirrored plans.")

    # Use the same preliminary setbacks as the current Brief. An absent plot or
    # a non-rectangular site cannot be approved from its bounding box.
    side_m = site["setback_side_m"]["value"]
    required_width = round(max(cfg["min_lot_m"]["width"], width + 2 * side_m), 4)
    required_depth = round(max(cfg["min_lot_m"]["depth"],
                               depth + site["setback_front_m"]["value"] + site["setback_rear_m"]["value"]), 4)
    w, d = site.get("plot_width_m"), site.get("plot_depth_m")
    lot = "NEEDS_REVIEW"
    if (w and d and site.get("explicit_lot_rectangle") is True
            and site.get("lot_dimension_status") != "assumed_from_area"):
        lot = "TOO_SMALL" if w < required_width or d < required_depth else "CHECKED_RECTANGLE"
    return {
        "archetype_id": reference["archetype_id"],
        "catalog_version": reference["catalog_version"],
        "status": "PRELIMINARY_HOLD",
        "profile": frame.profile, "parking_count": frame.parking_count,
        "primary_hand": frame.primary_hand,
        "width_m": width, "depth_m": depth, "wall_mm": frame.wall_mm,
        "required_width_m": required_width, "required_depth_m": required_depth, "lot": lot,
        "sides": sides,
    }
