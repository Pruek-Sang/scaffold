"""Independent preliminary room/profile quantities, not complete slab/building GFA."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
import json
import math

from shapely.geometry import Polygon
from shapely.ops import unary_union


# Independent acceptance transcription: SITE_LAYOUT_BOUNDS_20261019 profile
# table, not an import of the production selector's dimension constants.
_COMPACT = {"living_room": ("3.2", "4.0"), "kitchen": ("2.7", "3.0"),
    "dining_room": ("2.7", "3.2"), "utility": ("1.5", "2.0"),
    "bedroom": ("3.0", "3.5"), "bathroom": ("1.8", "2.2"),
    "hallway": ("1.2", "4.0"), "parking": ("3.0", "5.5")}
_PROFILES = {"residential_compact_v1": _COMPACT,
    "residential_compact_narrow_v1": {**_COMPACT, "living_room": ("2.8", "4.0"), "bedroom": ("2.8", "3.5")}}


def minimum_approved_room_rectangles(definitions):
    """An optimistic fixed-orientation relaxation, never a new generated model."""
    rows = []
    for room in definitions:
        width, length = (Decimal(str(room[key])) for key in ("width_m", "length_m"))
        if room["dimension_source"] == "standard_preliminary":
            dimensions = [profile[room["room_type"]] for profile in _PROFILES.values()]
            width = min(width, *(Decimal(pair[0]) for pair in dimensions))
            length = min(length, *(Decimal(pair[1]) for pair in dimensions))
        rows.append({"room_code": room["room_code"], "width_m": width, "length_m": length})
    return rows


def room_strip_infeasibility(rectangles, width_m, depth_m):
    """Return an exact slice-capacity certificate; None does NOT prove a fit."""
    width, depth = Decimal(str(width_m)), Decimal(str(depth_m))
    assert width > 0 and depth > 0 and 0 < len(rectangles) <= 16
    sizes = [(Decimal(str(row["width_m"])), Decimal(str(row["length_m"]))) for row in rectangles]
    assert all(w.is_finite() and h.is_finite() and w > 0 and h > 0 for w, h in sizes)
    # Enumerating every width-feasible subset makes the bound independent of
    # the placement solver, contacts, obstacles, and any chosen room ordering.
    feasible = [mask for mask in range(1, 1 << len(sizes))
                if sum(w for i, (w, _) in enumerate(sizes) if mask & (1 << i)) <= width]
    for threshold in sorted({Decimal(0), *(w for w, _ in sizes)}):
        for small in range(5):
            for large in range(max(1, small), 5):
                weights = [large if w >= threshold else small for w, _ in sizes]
                capacity = max((sum(weight for i, weight in enumerate(weights) if mask & (1 << i))
                                for mask in feasible), default=0)
                demand = sum(weight * h for weight, (_, h) in zip(weights, sizes, strict=True))
                if demand > capacity * depth:
                    return {"scope": "NECESSARY_FIXED_ORIENTATION_STRIP_BOUND_NOT_LAYOUT",
                            "width_m": str(width), "depth_m": str(depth),
                            "weights": dict(zip((row["room_code"] for row in rectangles), weights, strict=True)),
                            "slice_capacity": capacity, "demand_weighted_m": str(demand),
                            "available_weighted_m": str(capacity * depth)}
    return None


def verify_disclosed_room_profile(architecture, disclosures):
    declaration, separator, reason = disclosures["program.room_profile"].partition(":")
    profile = declaration.removeprefix("Selected ")
    valid = declaration.startswith("Selected ") and bool(separator) and "infeasible" in reason
    assert valid, (
        "ROOM_PROFILE_DISCLOSURE",
        {"profile": profile if profile in (*_PROFILES, "residential_preliminary") else "unknown",
         "selected": declaration.startswith("Selected "), "separator": bool(separator),
         "cp_sat": "CP-SAT" in reason, "infeasible": "infeasible" in reason,
         "rooms": len(architecture.get("rooms", []))},
    )
    assert profile in _PROFILES, ("ROOM_PROFILE_UNAPPROVED", profile)
    dimensions = _PROFILES[profile]
    floor_numbers = {str(row["id"]): row["floor_number"] for row in architecture["floors"]}
    design = json.loads(disclosures["program.hallway_design"]) if "program.hallway_design" in disclosures else None
    halls = {}
    if design is not None:
        assert design["profile_id"] == profile and design["source_spec_id"] == architecture["spec_id"]
        assert design["rule"] == "SCAFFOLD-PRELIMINARY-HALLWAY-EXTENSION/1"
        halls = {(row["floor_number"], row["room_code"]): row for row in design["rooms"]}
        assert len(halls) == len(design["rooms"])
    used_halls = set()
    for room in architecture["rooms"]:
        kind = room["room_type"]
        assert kind in dimensions, ("ROOM_PROFILE_UNKNOWN_TYPE", kind)
        expected = tuple(Decimal(value) for value in dimensions[kind])
        rule = f"{profile}.{kind}"
        key = (floor_numbers[str(room["floor_id"])], room["room_code"])
        if key in halls:
            hall = halls[key]
            assert kind == "hallway" and Decimal(str(hall["initial_length_m"])) == expected[1]
            assert Decimal(str(hall["width_m"])) == expected[0] and Decimal(str(hall["length_m"])) >= expected[1]
            expected = (expected[0], Decimal(str(hall["length_m"])))
            rule = design["rule"]
            used_halls.add(key)
        observed = (Decimal(str(room["width_m"])), Decimal(str(room["length_m"])))
        assert observed == expected, ("ROOM_PROFILE_SOURCE_DIMENSIONS", room["id"], observed, expected)
        if kind != "parking":
            text = disclosures[f"program.rooms.{room['room_code']}.dimensions"]
            assert rule in text and "engineer review" in text and (
                f"{float(observed[0])}m x {float(observed[1])}m" in text), (
                    "ROOM_PROFILE_DIMENSION_DISCLOSURE", room["id"], text, rule, observed)
    assert used_halls == set(halls), "ROOM_PROFILE_UNUSED_HALLWAY_DESIGN"
    return profile


def read_room_source_quantities(architecture):
    """Measure every rectangular program source and same-floor union independently."""
    floors = {str(row["id"]): row["floor_number"] for row in architecture["floors"]}
    rooms = architecture["rooms"]
    identities = [str(row["id"]) for row in rooms]
    assert rooms and len(set(identities)) == len(identities), "ROOM_QUANTITY_SOURCE_INVENTORY"
    boundaries = defaultdict(list)
    for row in architecture["boundaries"]:
        assert str(row["room_id"]) in identities, "ROOM_QUANTITY_ORPHAN_BOUNDARY"
        boundaries[str(row["room_id"])].append(row)
    areas = {}
    shapes = defaultdict(list)
    totals = defaultdict(Decimal)
    for room in rooms:
        identity, floor = str(room["id"]), str(room["floor_id"])
        assert floor in floors, ("ROOM_QUANTITY_SOURCE_FLOOR", identity, floor)
        vertices = sorted(boundaries[identity], key=lambda row: row["vertex_order"])
        assert len(vertices) >= 3 and len({row["vertex_order"] for row in vertices}) == len(vertices), (
            "ROOM_QUANTITY_SOURCE_RING", identity)
        assert all(str(row["floor_id"]) == floor and not row.get("is_arc_midpoint") for row in vertices), (
            "ROOM_QUANTITY_BOUNDARY_FLOOR_OR_ARC", identity)
        points = [(float(row["x_m"]), float(row["y_m"])) for row in vertices]
        assert all(math.isfinite(value) for point in points for value in point), "ROOM_QUANTITY_NONFINITE_SOURCE"
        polygon = Polygon(points)
        assert polygon.is_valid and polygon.area > 0, ("ROOM_QUANTITY_INVALID_POLYGON", identity)
        width, length, area = (Decimal(str(room[key])) for key in ("width_m", "length_m", "area_sqm"))
        assert all(value.is_finite() and value > 0 for value in (width, length, area)), "ROOM_QUANTITY_INVALID_DIMENSIONS"
        measured_area = width * length
        persisted_area = measured_area.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        assert area == persisted_area, ("ROOM_QUANTITY_SOURCE_AREA", identity, width, length, area)
        assert math.isclose(polygon.area, float(measured_area), rel_tol=0., abs_tol=1e-8), (
            "ROOM_QUANTITY_POLYGON_AREA", identity, polygon.area, str(measured_area))
        dimensions = sorted((polygon.bounds[2] - polygon.bounds[0], polygon.bounds[3] - polygon.bounds[1]))
        assert all(math.isclose(a, b, rel_tol=0., abs_tol=1e-8)
                   for a, b in zip(dimensions, sorted((float(width), float(length))), strict=True)), (
                       "ROOM_QUANTITY_POLYGON_DIMENSIONS", identity)
        areas[identity] = str(measured_area)
        shapes[floor].append(polygon)
        totals[floor] += measured_area
    assert set(shapes) == set(floors), "ROOM_QUANTITY_EMPTY_SOURCE_FLOOR"
    for floor, polygons in shapes.items():
        assert abs(sum(row.area for row in polygons) - unary_union(polygons).area) <= 1e-8, (
            "ROOM_QUANTITY_SOURCE_OVERLAP", floor)
    ground = min(floors, key=lambda identity: floors[identity])
    return {"scope": "SOURCE_ROOM_INVENTORY_NOT_COMPLETE_SLAB_OR_REGULATORY_GFA",
            "room_areas_m2": areas, "floor_room_areas_m2": {key: str(value) for key, value in totals.items()},
            "ground_room_area_m2": str(totals[ground]), "room_inventory_area_m2": str(sum(totals.values()))}
