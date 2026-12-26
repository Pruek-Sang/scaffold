"""Independent spatial/identity checks for real report stair-light inventories.

This checks the preliminary drawing contract, not illuminance or electrical
installation certification. Inputs must be actual produced/persisted devices.
"""
from __future__ import annotations

import math
from typing import Any


def stair_floor_coverage(
    architecture: dict[str, Any], devices: list[dict[str, Any]], floor_number: int,
) -> list[dict[str, Any]]:
    room_floors = {row["id"]: row["floor_id"] for row in architecture["rooms"]}
    floors = {row["id"]: int(row["floor_number"]) for row in architecture["floors"]}
    assert len(floors) == len(architecture["floors"])
    assert len({str(row["id"]) for row in devices}) == len(devices)
    for row in devices:
        assert row["device_type"] in {"light", "switch", "receptacle", "air_conditioner",
                                      "water_heater", "pump", "motor", "ev_charger", "ventilation_fan", "distribution_panel"}
        if row["device_type"] == "distribution_panel":
            panel = row["properties"]
            assert panel["schema"] == "scaffold.service_panel_placement/1" and panel["panel_id"]
            assert panel["room_id"] == row["room_id"] and panel["floor_number"] == floors[row["floor_id"]]
            assert all(math.isclose(float(panel[key]), float(row[key]), abs_tol=1e-6) for key in ("x_m", "y_m"))
        assert row["floor_id"] in floors
        assert all(math.isfinite(float(row[key])) for key in ("x_m", "y_m"))
        if row.get("room_id") is not None:
            assert row["floor_id"] == room_floors[row["room_id"]]

    shafts = [row for row in architecture["ancillary_geometry"]["stair_shafts"]
              if int(row["bottom_floor_number"]) <= floor_number <= int(row["top_floor_number"])]
    assert len(shafts) > 0, f"Report source has no stair serving floor{floor_number}"
    result = []
    for shaft in shafts:
        geometry = shaft["properties"]["stair_geometry"]
        assert geometry["schema"] == "scaffold.stair_surface_source/1" and geometry["units"] == "mm"
        reservation = geometry["reservation_mm"]
        x0, y0 = float(reservation["x"]) / 1000, float(reservation["y"]) / 1000
        x1, y1 = x0 + float(reservation["width"]) / 1000, y0 + float(reservation["length"]) / 1000
        assert x0 < x1 and y0 < y1
        floor_devices = [row for row in devices if floors[row["floor_id"]] == floor_number]
        lights = [row for row in floor_devices if row["device_type"] == "light"
                  and x0 <= float(row["x_m"]) <= x1 and y0 <= float(row["y_m"]) <= y1]
        light_ids = {str(row["id"]) for row in lights}
        controlled_ids = {str(target) for row in floor_devices if row["device_type"] == "switch"
                          for target in row["properties"].get("controlled_device_ids", [])}
        # No proximity-only credit: controls must refer to the actual light IDs.
        result.append({"shaft_id": shaft["id"], "floor_number": floor_number,
                       "source_bounds_m": [x0, y0, x1, y1],
                       "light_ids": sorted(light_ids),
                       "controlled_stair_light_ids": sorted(light_ids & controlled_ids),
                       "floor_light_count": sum(row["device_type"] == "light" for row in floor_devices),
                       "floor_switch_count": sum(row["device_type"] == "switch" for row in floor_devices)})
    return result
