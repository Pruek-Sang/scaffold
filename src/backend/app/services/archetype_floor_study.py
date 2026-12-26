"""Read-only fixed-frame studies. Never create a spec, a pilot or billable quantities."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from types import SimpleNamespace
from typing import Any

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from app.services.pilot_area_ledger import EPS, measure_pilot_floor
from app.services.pilot_layout import reject


@dataclass(frozen=True)
class Frame:
    width_mm: int
    depth_mm: int
    # Code, use, left, front, right and back axes in mm from the front-left axes.
    spans: tuple[tuple[str, str, int, int, int, int], ...]
    # Host, wall (1 front, then CCW), start and width in mm, subtype and far room.
    cuts: tuple[tuple[str, int, int, int, str, str | None], ...]
    wall_mm: int = 150


# The original 128 m² target is retained as catalog history only. A 150 mm
# shell at the wall axes matches the preliminary brief materializer. Positive
# y points away from the road. The west wing is set behind the double bay.
SINGLE_HIP = Frame(
    width_mm=11500,
    depth_mm=10500,
    spans=(
        ("PARK-01", "parking", 0, 0, 5650, 5650),
        ("TERR-01", "terrace", 5650, 0, 8450, 1350),
        ("LIV-01", "living_room", 5650, 1350, 8450, 5650),
        ("BED-03", "bedroom", 8450, 0, 11350, 3400),
        ("DIN-01", "dining_room", 8450, 3400, 11350, 5650),
        ("UTL-01", "utility", 0, 5650, 1650, 6900),
        ("HALL-01", "hallway", 1650, 5650, 9350, 6900),
        ("BED-01", "bedroom", 0, 6900, 3250, 10350),
        ("BED-02", "bedroom", 3250, 6900, 6250, 10350),
        ("BATH-01", "bathroom", 6250, 6900, 7800, 10350),
        ("BATH-02", "bathroom", 7800, 6900, 9350, 10350),
        ("KIT-01", "kitchen", 9350, 5650, 11350, 10350),
    ),
    cuts=(
        ("PARK-01", 1, 75, 5500, "vehicle_open_front", None),
        ("PARK-01", 2, 2450, 900, "single_swing", "LIV-01"),
        ("TERR-01", 1, 150, 2500, "cased_opening", None),
        ("TERR-01", 3, 400, 2000, "sliding", "LIV-01"),
        ("LIV-01", 2, 850, 900, "single_swing", "BED-03"),
        ("LIV-01", 2, 2250, 1800, "cased_opening", "DIN-01"),
        ("LIV-01", 3, 500, 1400, "cased_opening", "HALL-01"),
        ("DIN-01", 3, 400, 900, "single_swing", "KIT-01"),
        ("UTL-01", 2, 200, 850, "cased_opening", "HALL-01"),
        ("BED-01", 1, 1950, 900, "single_swing", "HALL-01"),
        ("BED-02", 1, 400, 900, "single_swing", "HALL-01"),
        ("BATH-01", 1, 375, 800, "single_swing", "HALL-01"),
        ("BATH-02", 1, 375, 800, "single_swing", "HALL-01"),
        ("BED-01", 3, 700, 1800, "window", None),
        ("BED-02", 3, 600, 1800, "window", None),
        ("BED-03", 1, 550, 1800, "window", None),
        ("BED-03", 2, 1100, 1200, "window", None),
        ("BATH-01", 3, 475, 600, "high_window", None),
        ("BATH-02", 3, 475, 600, "high_window", None),
        ("DIN-01", 2, 375, 1500, "window", None),
        ("KIT-01", 2, 1700, 1500, "window", None),
        ("UTL-01", 4, 225, 800, "window", None),
    ),
)
FRAMES = {("SC-1F-HIP", "1.0.1"): SINGLE_HIP}


@lru_cache(maxsize=8)
def _measured_side(frame: Frame, mirror: bool) -> dict[str, Any]:
    """Feed both hands through the same wall and circulation ledger as persisted floors."""
    rooms: list[SimpleNamespace] = []
    vertices: list[SimpleNamespace] = []
    walls: list[SimpleNamespace] = []
    openings: list[SimpleNamespace] = []
    wall_m = frame.wall_mm / 1000
    width, depth = frame.width_mm / 1000, frame.depth_mm / 1000

    def vertex(x: int, y: int) -> tuple[float, float]:
        # Reflect the entire directed axis including its start. Host distances
        # therefore stay signed in the original direction, even on the right.
        xx = frame.width_mm - frame.wall_mm - x if mirror else x
        return ((xx + frame.wall_mm / 2) / 1000, (y + frame.wall_mm / 2) / 1000)

    for code, kind, left, front, right, back in frame.spans:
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

    for index, (host, order, start, span, subtype, other) in enumerate(frame.cuts):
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

    # A local zero datum is enough for a plan-only study. Do not publish the
    # placeholder levels or any structural quantities as project information.
    takeoff = measure_pilot_floor(
        SimpleNamespace(id="study", floor_number=1, level_z_m=0, z_top_m=0, slab_thickness_m=0.1),
        rooms, vertices, walls, openings,
    )
    polygons = [Polygon(r["axis_polygon_m"]) for r in takeoff["rooms"]]
    shell = box(wall_m / 2, wall_m / 2, width - wall_m / 2, depth - wall_m / 2)
    if (shell.symmetric_difference(unary_union(polygons)).area > EPS
            or abs(takeoff["gross_m2"] - width * depth) > EPS):
        raise reject("Study polygons do not cover the fixed frame.")
    kinds = {r.id: r.room_type for r in rooms}
    for row in takeoff["rooms"]:
        row["type"] = kinds[row["code"]]
    return {
        "rooms": takeoff["rooms"],
        "openings": [{"axis_m": cut["axis_m"], "subtype": cut["subtype"]} for cut in takeoff["cuts"]],
        "gross_m2": takeoff["gross_m2"],
        "areas_m2": takeoff["areas_m2"],
        "circulation": takeoff["circulation"],
    }


def frame_study(reference: dict[str, Any], site: dict[str, Any]) -> dict[str, Any] | None:
    """Only called with the server-resolved catalog record and current Brief inputs."""
    frame = FRAMES.get((reference["archetype_id"], reference["catalog_version"]))
    if frame is None:
        return None
    cfg = reference["suggestions"]
    width, depth = frame.width_mm / 1000, frame.depth_mm / 1000
    expected = cfg["footprint_including_carport_m"]
    bay = cfg["carport_clear_m"]
    uses = [span[1] for span in frame.spans]
    if ((width, depth) != (expected["width"], expected["depth"])
            or not cfg["allow_mirror_x"] or cfg["floor_profile"] != "single"
            or cfg["bedrooms"] != uses.count("bedroom") or cfg["bathrooms"] != uses.count("bathroom")
            or cfg["parking_count"] != 2):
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
    if sides["left"]["areas_m2"] != sides["right"]["areas_m2"]:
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
        "width_m": width, "depth_m": depth, "wall_mm": frame.wall_mm,
        "required_width_m": required_width, "required_depth_m": required_depth, "lot": lot,
        "sides": sides,
    }
