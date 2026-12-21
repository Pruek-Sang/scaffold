"""Preliminary roof envelopes and rainwater runs shared by the viewer and IFC."""
from __future__ import annotations

import math
from itertools import pairwise
from typing import Any

from app.services.calculators.roof_draft_design import KEY, read_draft_design
from app.services.calculators.roof_draft_drainage import GUTTER_WIDTH, INVERT_BELOW_LIP, PIT_DEPTH, PIT_SIZE
from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage


def roof_details(geometry: dict[str, Any], *, rain_profile: str | None = None) -> list[dict[str, Any]]:
    """Convert mm to WCS metres once. Profiles are envelopes, not fabricated steel shapes."""
    if KEY not in geometry and "hip_drainage_rule" not in geometry:
        return []
    without_verified_eave_drainage(geometry)
    parts: list[dict[str, Any]] = []
    top = max(geometry["floors"], key=lambda floor: float(floor["level_z_m"]))
    for plane in geometry["ancillary_geometry"]["roof_planes"]:
        props = plane["properties"]
        plane_id = str(plane["id"])

        def add(code: str, kind: str, **dimensions: Any) -> None:
            parts.append({"id": f"{plane_id}:{code}", "source_id": code, "plane_id": plane_id,
                          "floor_id": str(plane.get("floor_id") or top["id"]), "kind": kind, **dimensions})

        design = read_draft_design(plane)
        for member in (design or {}).get("members", []):
            x, y = member["start_mm"]
            ux, uy = member["direction_xy"]
            width = member["thickness_mm"]
            add(member["id"], "roof_member", section=member["section"], role=member["role"],
                origin_m=[(x - uy * width / 2) / 1000, (y + ux * width / 2) / 1000, 0.0],
                direction_xy=[ux, uy], width_m=width / 1000,
                profile_sz_m=[[s / 1000, z / 1000] for s, z in member["profile_sz_mm"]],
                axis_m=[[p / 1000 for p in pt] for pt in member["axis_mm"]])
        layout = props["drainage_layout"]
        network = props["drainage_hydraulics"]["conveyance"]
        grades = {r["id"]: r["endpoint_z_mm"] for r in network["gutter_grades"]}
        for gutter in layout["gutters"]:
            a, c = gutter["points_mm"]
            z0, z1 = grades[gutter["id"]]
            length = math.dist(a, c)
            ux, uy = ((q - p) / length for p, q in zip(a, c, strict=True))
            # Show the declared waterway envelope, without assuming a sheet gauge.
            add(gutter["id"], "rain_gutter",
                origin_m=[(a[0] - uy * GUTTER_WIDTH / 2) / 1000, (a[1] + ux * GUTTER_WIDTH / 2) / 1000, 0.0],
                direction_xy=[ux, uy], width_m=GUTTER_WIDTH / 1000,
                profile_sz_m=[[0, z0 / 1000], [length / 1000, z1 / 1000],
                              [length / 1000, (z1 + INVERT_BELOW_LIP) / 1000], [0, (z0 + INVERT_BELOW_LIP) / 1000]])
        paths = {r["id"]: r["points_mm"] for r in network["run_paths"]}
        runs = {r["id"]: r for r in network["runs"]}
        sizes = {}
        if rain_profile is not None:
            from app.services.calculators.pipe_dimensions import PROFILE, pipe_size
            from app.services.calculators.roof_draft_drainage import draft_pipe_sizes

            sizes = draft_pipe_sizes(props)
            if rain_profile != PROFILE or not sizes or sizes.keys() != paths.keys():
                raise ValueError(f"Missing rain pipe dimensions for {plane_id}")
        diameters = {r["id"]: r["diameter_mm"] for r in layout["outlets"]}
        for link in network["outlet_links"]:
            diameter = diameters[link["outlet_id"]]
            run = link["run_id"]
            while run:
                # The hydraulic bore remains unchanged. A frozen product series supplies the physical body.
                physical: dict[str, Any] = {}
                outside = diameter
                if rain_profile is not None:
                    size = pipe_size("PVC", sizes[run])
                    outside = size.outside_mm
                    physical = {"dn_mm": sizes[run], "outer_diameter_mm": outside,
                                "dimension_source": size.source, "price_code": size.price_code}
                for i, (start, end) in enumerate(pairwise(paths[run])):
                    vector = [q - p for p, q in zip(start, end, strict=True)]
                    length = math.dist(start, end)
                    add(f"{run}:{i}", "rain_pipe", run_id=run, origin_m=[v / 1000 for v in start],
                        direction=[v / length for v in vector], length_m=length / 1000, radius_m=outside / 2000, **physical)
                run = runs[run].get("next_run_id")
        for pit in network["receiver_points"]:
            x, y, z = pit["point_mm"]
            add(pit["id"], "rain_pit", origin_m=[(x - PIT_SIZE / 2) / 1000, (y + PIT_SIZE / 2) / 1000, 0.0],
                direction_xy=[1.0, 0.0], width_m=PIT_SIZE / 1000,
                profile_sz_m=[[s / 1000, h / 1000] for s, h in
                              ((0, z - PIT_DEPTH), (PIT_SIZE, z - PIT_DEPTH), (PIT_SIZE, z), (0, z))])
    if len({part["id"] for part in parts}) != len(parts):
        raise ValueError("Duplicate roof component")
    return parts
