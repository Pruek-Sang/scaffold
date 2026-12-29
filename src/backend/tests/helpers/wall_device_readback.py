"""Find water pipes that stand in front of a wall device or a window, from the published layers alone."""
from __future__ import annotations

import math
from itertools import pairwise
from typing import Any

from app.services.exhaust_fans import FAN, WALL_OFFSET_M

# Draft clearances, not a quoted standard. Half the 120 mm plate that the vehicle check reserves and 40 mm for a hand.
PLATE = 0.06 + 0.04
FAN_HALF = FAN["size_mm"]["width"] / 2000 + 0.04, FAN["size_mm"]["height"] / 2000 + 0.04
# The 310 mm body of the unit and 40 mm for a hand, so that it slides straight out for service. This project chose
# the value. The maker of the unit publishes no front clearance that was found.
FAN_REACH = FAN["size_mm"]["depth"] / 1000 + 0.04
WALL_HALF = 0.075
# The pipe router keeps its own drops this far from the wall axis of a window.
WINDOW_REACH = 0.45
# Half width, half height, and the free depth in front of the wall face, in metres.
FRONT = {"switch": (PLATE, PLATE, 0.30), "receptacle": (PLATE, PLATE, 0.30), "ventilation_fan": (*FAN_HALF, FAN_REACH)}


Body = tuple[str, list[float], list[float]]


def _bodies(layers: dict[str, Any]) -> list[Body]:
    bodies = []
    for pipe in layers["xyz"]:
        if pipe["missing_z"]:
            continue
        radius = (pipe.get("outer_diameter_mm") or pipe["dn_mm"]) / 2000
        bodies += [(pipe["mark"], [min(p, q) - radius for p, q in zip(a, b, strict=True)],
                    [max(p, q) + radius for p, q in zip(a, b, strict=True)]) for a, b in pairwise(pipe["points"])]
    return bodies


def _inside(body: Body, low: tuple[float, ...], high: tuple[float, ...]) -> bool:
    return all(body[1][i] < high[i] - 1e-6 and body[2][i] > low[i] + 1e-6 for i in range(3))


def pipes_over_windows(layers: dict[str, Any], openings: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """The window id and pipe mark of every pipe body that passes a window on either side of its wall."""
    found = set()
    for window in openings:
        if window["opening_type"] != "window":
            continue
        angle = math.radians(window["angle_deg"])
        half = window["width_m"] / 2
        reach = [abs(math.cos(angle)) * half + abs(math.sin(angle)) * WINDOW_REACH,
                 abs(math.sin(angle)) * half + abs(math.cos(angle)) * WINDOW_REACH]
        low = *(c - r for c, r in zip(window["center_m"], reach, strict=True)), window["z_bottom_m"]
        high = *(c + r for c, r in zip(window["center_m"], reach, strict=True)), window["z_bottom_m"] + window["height_m"]
        found |= {(str(window["id"]), body[0]) for body in _bodies(layers) if _inside(body, low, high)}
    return sorted(found)


def pipes_over_wall_devices(layers: dict[str, Any], levels: dict[str, float]) -> list[tuple[str, str]]:
    """The device and pipe marks of every pipe body inside the free space of a switch, an outlet or a fan."""
    devices = {d["id"]: d for d in [*layers["power"], *layers["lighting"]] if d["type"] in FRONT}
    bodies = _bodies(layers)
    found = set()
    for device in devices.values():
        half, tall, deep = FRONT[device["type"]]
        nx, ny = (float(v) for v in device["inward_normal_xy"])
        z = levels[device["floor_id"]] + device["mounting_height_m"]
        # The published point stands off the wall axis. The space starts at that axis.
        corners = [(device["x_m"] + nx * along - ny * side, device["y_m"] + ny * along + nx * side)
                   for along in (-WALL_OFFSET_M, WALL_HALF + deep - WALL_OFFSET_M) for side in (-half, half)]
        low = min(p[0] for p in corners), min(p[1] for p in corners), z - tall
        high = max(p[0] for p in corners), max(p[1] for p in corners), z + tall
        found |= {(device["label"], body[0]) for body in bodies if _inside(body, low, high)}
    return sorted(found)
