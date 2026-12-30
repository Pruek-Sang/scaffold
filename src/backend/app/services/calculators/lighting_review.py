"""Preliminary direct floor illuminance from the frozen fixture layout.

A beam angle is not an IES file. Keep the approximation and every shortfall
visible. Reference optics are not a procurement substitution or a sign-off.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator
import math
from typing import Any

from shapely.geometry import Polygon, box

# DOE Building America, Strategy Guideline: High Performance Residential Lighting,
# table 1, general horizontal targets only. One foot is exactly 0.3048 m.
GUIDE = ("https://www1.eere.energy.gov/buildings/publications/pdfs/building_america/"
         "strategy_guideline_high_perf_lighting.pdf#page=25")
TARGET_FC = {"bedroom": 5, "living_room": 10, "hallway": 3, "foyer": 3, "dining_room": 10,
             "parking": 5, "kitchen": 5, "bathroom": 10, "toilet": 10}
ANALOGUE = {"utility": "kitchen", "terrace": "foyer", "stair_landing": "hallway"}
# Signify LM-63-1995, Type C, one horizontal plane, multiplier 1 and TILT=NONE.
# Only 0..90 degrees from nadir can contribute to direct illuminance on the floor.
_DN065_CD = (416.547, 414.516, 408.652, 399.316, 386.428, 370.057, 350.485,
             328.551, 303.084, 276.177, 246.648, 215.818, 183.798, 149.916,
             114.924, 80.422, 48.541, 20.543, 3.963)


def _dn065_curve() -> dict[str, Any]:
    return {
        "source": "https://www.docs.signify.com/assets/IES/DN065C-G4-LED12-840-12W-6-D175-IES.ies",
        "sha256": "910dade7632a7a37ecf8de0bc121c0d9d15bd7f78cf8504e1b2cb42c64da19d3",
        "step_deg": 5, "candela": list(_DN065_CD),
    }


DRY: dict[str, Any] = {"code": "929003251632", "model": "Philips DN065C G4 LED12/840", "power_w": 12,
       "flux_lm": 1200, "beam_deg": 110, "ies": _dn065_curve(), "depth_mm": 27, "diameter_mm": 175,
       "source": "https://www.signify.com/en-gb/prof/indoor-luminaires/downlights/philips-ledinaire-slimdownlight/929003251632_EU/product"}
SEALED: dict[str, Any] = {"code": "911401735842", "model": "Philips WT045C LED12/NW PSU CFW L1065", "power_w": 12,
          "flux_lm": 960, "beam_deg": 120, "depth_mm": 76, "diameter_mm": 170,
          "spread_deg": [100, 120],
          "source": "https://www.signify.com/en-ph/prof/indoor-luminaires/wall-mounted/philips-essential-smartbright-bulkhead/911401735842_EU/product",
          "dimensions": "https://www.assets.lighting.philips.com/is/content/PhilipsLighting/fp911401735842-pss-global#page=2"}


FOCUSED: dict[str, Any] = {
    "code": "DR077154-06-IP65", "model": "CristalRecord Sofia IP65 4000K", "power_w": 12,
    "flux_lm": 1200, "beam_deg": 36, "depth_mm": 79, "diameter_mm": 82, "recess_mm": 79,
    "source": "https://www.cristalrecord.com/gb/module/producttopdf/view?id_product=24193#page=1",
}


def direct_lux(photometry: dict[str, Any], height_m: float, distance_xy_m: float) -> float:
    """Interpolate absolute candela when available, otherwise approximate from flux and half-power angle."""
    flux, beam = photometry["flux_lm"], photometry["beam_deg"]
    if (not all(type(v) in (int, float) and math.isfinite(v) for v in (flux, beam, height_m, distance_xy_m))
            or flux <= 0 or not 0 < beam < 180 or height_m <= 0 or distance_xy_m < 0):
        raise ValueError("Invalid luminaire photometry or distance")
    d = math.hypot(height_m, distance_xy_m)
    if "ies" in photometry or photometry.get("code") == "929003251632":
        if (photometry.get("code") != "929003251632" or photometry.get("power_w") != 12
                or (flux, beam) != (1200, 110) or photometry.get("ies") != _dn065_curve()):
            raise ValueError(f"Invalid IES profile {photometry.get('code')}")
        curve = photometry["ies"]
        position = math.degrees(math.atan2(distance_xy_m, height_m)) / curve["step_deg"]
        lower = min(int(position), len(curve["candela"]) - 2)
        start, end = curve["candela"][lower:lower + 2]
        intensity = start + (end - start) * (position - lower)
        return float(intensity * (height_m / d) / d**2)
    exponent = math.log(.5) / math.log(math.cos(math.radians(beam / 2)))
    axial_cd = flux * (exponent + 1) / (2 * math.pi)
    return float(axial_cd * (height_m / d) ** (exponent + 1) / d**2)


def direct_lux_xy(profile: dict[str, Any], height: float, dx: float, dy: float) -> float:
    """Beam approximation with the first declared spread along X and the second along Y."""
    radial = math.hypot(dx, dy)
    if "spread_deg" not in profile:
        return direct_lux(profile, height, radial)
    if (profile.get("code") != "911401735842" or profile["spread_deg"] != [100, 120]
            or profile.get("power_w") != 12 or profile.get("flux_lm") != 960 or "ies" in profile
            or not math.isfinite(height) or height <= 0 or not math.isfinite(radial)):
        raise ValueError(f"Invalid two-axis beam profile {profile.get('code')}")
    nx, ny = (math.log(.5) / math.log(math.cos(math.radians(a / 2))) for a in profile["spread_deg"])
    # n(phi) = nx cos²(phi) + ny sin²(phi). Integrating cos(theta)^n over the
    # lower hemisphere gives 2 pi / sqrt((nx + 1)(ny + 1)), preserving the 960 lm.
    n = nx if not radial else nx * (dx / radial)**2 + ny * (dy / radial)**2
    axial_cd = profile["flux_lm"] * math.sqrt((nx + 1) * (ny + 1)) / (2 * math.pi)
    distance = math.hypot(height, radial)
    return float(axial_cd * (height / distance)**(n + 1) / distance**2)


def _samples(shape: Polygon) -> Iterator[tuple[float, float, float]]:
    """Clip 0.5 m cells at walls and voids. Each sample carries its actual floor area."""
    x0, y0, x1, y1 = shape.bounds
    for i in range(math.ceil((x1 - x0) * 2)):
        for j in range(math.ceil((y1 - y0) * 2)):
            x, y = x0 + i / 2, y0 + j / 2
            cell = shape.intersection(box(x, y, x + .5, y + .5))
            if cell.area > 0:
                point = cell.centroid
                if not cell.covers(point):
                    point = cell.representative_point()
                yield point.x, point.y, cell.area


ENTRY_LIGHT = "scaffold.entry_light/1"


def review_lighting(geometry: dict[str, Any], electrical: dict[str, Any]) -> dict[str, Any]:
    """Use room boundaries and solved landing polygons, never a circuit's nominal floor."""
    zones = {}
    vertices: dict[str, list] = defaultdict(list)
    for vertex in geometry["boundaries"]:
        vertices[vertex["room_id"]].append(vertex)
    for room in geometry["rooms"]:
        key = room["id"]
        outline = sorted(vertices[key], key=lambda v: v["vertex_order"])
        zones[key] = (room["room_type"], room["floor_id"], Polygon([(p["x_m"], p["y_m"]) for p in outline]))
    floors = {floor["id"]: floor["level_z_m"] for floor in geometry["floors"]}
    floor_numbers = {floor["id"]: floor["floor_number"] for floor in geometry["floors"]}
    for shaft in (geometry.get("ancillary_geometry") or {}).get("stair_shafts") or []:
        stairs = (shaft.get("properties") or {}).get("stair_geometry") or {}
        for landing in stairs.get("landings", []):
            if landing["role"] != "floor_access":
                continue
            sid, = [i for i, z in floors.items() if abs(z * 1000 - landing["level_mm"]) < .01]
            corners = [(p[0] / 1000, p[1] / 1000) for p in landing["vertices_mm"]]
            if landing["id"] in zones:
                raise ValueError(f"Ambiguous landing {landing['id']}")
            zones[landing["id"]] = ("stair_landing", sid, Polygon(corners))

    circuits = {c["circuit_id"]: c for c in electrical["circuits"] if c["load_type"] == "lighting"}
    owners: dict[str, list] = defaultdict(list)
    entrance: list[dict[str, Any]] = []
    for d in electrical["coordination_devices"]:
        if d["type"] != "light":
            continue
        ref = d.get("mounting_height_source") or {}
        target = d.get("room_id") or ref.get("landing_id")
        if (not isinstance(target, str) or target not in zones
                or zones[target][1] != d["floor_id"] or d["floor_id"] != ref.get("floor_id")
                or d.get("circuit_id") not in circuits or not ref.get("element_id")):
            raise ValueError(f"Lighting source mismatch {geometry['design_run_id']}/{d['id']}")
        if ref.get("basis") == ENTRY_LIGHT:
            # It lights the step outside the door, not the floor of the room that owns it.
            entrance.append(d)
            continue
        owners[target].append(d)
    counts = Counter(d["circuit_id"] for rows in (*owners.values(), entrance) for d in rows)
    if counts != Counter({k: c["quantity"] for k, c in circuits.items()}):
        raise ValueError(f"Lighting inventory differs from branch counts for {geometry['design_run_id']}")
    results: list[dict[str, Any]] = []
    for zone, (kind, floor, shape) in sorted(zones.items()):
        lamps = sorted(owners[zone], key=lambda row: row["id"])
        if not lamps:
            continue
        if not shape.is_valid or shape.area <= 0:
            raise ValueError(f"Invalid lighting region {zone}")
        profile = SEALED if kind in {"parking", "bathroom", "toilet", "terrace", "utility"} else DRY
        reference = ANALOGUE.get(kind, kind)
        if reference not in TARGET_FC:
            raise ValueError(f"No horizontal lighting criterion for {kind}/{zone}")
        target_lux = TARGET_FC[reference] / .3048**2
        fixed = False
        for lamp in lamps:
            circuit = circuits[lamp["circuit_id"]]
            body = lamp["mounting_height_source"].get("clearance_body")
            if circuit["unit_power_w"] != profile["power_w"] or (body and body["order_code"] != profile["code"]):
                raise ValueError(f"Lighting profile mismatch for {lamp['id']}")
            fixed |= bool(body)
        grid = list(_samples(shape))
        trials = []
        # Respect the fixed parking envelope. The recessed reference emits at the finished surface.
        alternatives = [profile]
        if not fixed and electrical.get("branch_route_version") == 2 and all(
                d["mounting_height_source"].get("finish_id") for d in lamps):
            alternatives.append(FOCUSED)
        for candidate in alternatives:
            setback = (candidate["depth_mm"] - candidate.get("recess_mm", 0)) / 1000
            emitters = [(lamp["x_m"], lamp["y_m"], lamp["mounting_height_m"] - setback) for lamp in lamps]
            orientations = []
            for angle in ((0, 90) if "spread_deg" in candidate else (0,)):
                samples = [(sum(direct_lux_xy(candidate, h, x - u, y - v) if angle == 0
                                else direct_lux_xy(candidate, h, y - v, u - x)
                                for u, v, h in emitters), area) for x, y, area in grid]
                orientations.append({"rotation_deg": angle,
                                     "mean_lux": math.fsum(lux * area for lux, area in samples) / shape.area,
                                     "minimum_sample_lux": min(lux for lux, _ in samples)})
            # Compare whole layouts. Do not combine dark points from incompatible rotations.
            limiting = min(orientations, key=lambda r: r["mean_lux"])
            mean = limiting["mean_lux"]
            trials.append({"code": candidate["code"], "mean_lux": mean,
                           "minimum_sample_lux": limiting["minimum_sample_lux"],
                           **({"orientation_trials": orientations} if len(orientations) > 1 else {})})
            if mean >= target_lux:
                break
        # Keep every trial, including failed alternatives. Never reduce a target.
        best = max(range(len(trials)), key=lambda i: trials[i]["mean_lux"])
        profile = alternatives[best]
        mean = trials[best]["mean_lux"]
        selected_height = (profile["depth_mm"] - profile.get("recess_mm", 0)) / 1000
        results.append({
            "zone_id": zone, "floor_id": floor, "floor_number": floor_numbers[floor],
            "room_type": kind, "reference_type": reference,
            "device_ids": [lamp["id"] for lamp in lamps], "circuit_ids": sorted({d["circuit_id"] for d in lamps}),
            "reference_code": profile["code"], "trials": trials,
            "distribution": "IES" if "ies" in profile else "BEAM_APPROXIMATION",
            "emitter_heights_m": [d["mounting_height_m"] - selected_height for d in lamps],
            "area_m2": shape.area, "sample_count": len(samples), "target_lux": target_lux,
            "mean_lux": mean, "minimum_sample_lux": trials[best]["minimum_sample_lux"],
            "status": "BELOW_TARGET" if mean < target_lux else "MEETS_SCREENING_TARGET",
        })
    coverage: dict[str, dict[str, list[str]]] = {
        cid: {"ies": [], "beam_approximation": []} for cid in sorted(circuits)
    }
    for result in results:
        for device in owners[result["zone_id"]]:
            coverage[device["circuit_id"]][result["distribution"].lower()].append(device["id"])
    return {
        "run_id": str(geometry["design_run_id"]), "schema": "scaffold.direct_floor_illuminance/3",
        "distribution_by_circuit": coverage,
        **({"entry_lights": [{
            "device_id": d["id"], "circuit_id": d["circuit_id"], "floor_id": d["floor_id"],
            "power_w": circuits[d["circuit_id"]]["unit_power_w"], "status": "PRODUCT_AND_IP_NEED_ENGINEER_INPUT",
        } for d in entrance]} if entrance else {}),
        "status": "PROVISIONAL", "profiles": [DRY, SEALED, FOCUSED], "criteria_source": GUIDE,
        "method": "IES candela or cosine-power beam approximation, lower 0/90 degree mean for paired spreads, 0.5 m area-weighted floor grid",
        "distance_law": "https://cie.co.at/eilv/912", "zones": results,
        "limits": ["photometric_file_for_beam_approximations", "reflections", "maintenance", "shadows", "task_lighting", "stair_treads"],
        "unlit_zones": sorted(set(zones) - {row["zone_id"] for row in results}),
        "below_target": [row["zone_id"] for row in results if row["status"] == "BELOW_TARGET"],
    }
