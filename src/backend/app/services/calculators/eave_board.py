"""One flat eave board per roof plane, for the ceiling sheets, the bill review and the 3D model.

The board fills the space between the roof edge and the building outline, at the level that the roof design froze.
The model follows it only in a Run that carries the rule, so earlier Runs keep the boards they were issued with.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from shapely.geometry import Polygon

KEY = "eave_board_rule"
RULE = "roof_design/1"


def follows_design(snapshot: Mapping[str, Any]) -> bool:
    rule = snapshot.get(KEY)
    if rule not in (None, RULE):
        raise ValueError("Unknown eave board rule in this Run")
    return rule == RULE


def eave_board(properties: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Outline of the building, outline of the board and its underside. Lengths are in millimetres."""
    props = properties or {}
    solved, design = props.get("solved_geometry"), props.get("draft_design") or {}
    if not solved:
        return None
    inside = (design.get("footprint") or {}).get("corners_mm") or solved["inputs"].get("footprint_mm")
    if not inside:
        return None
    house = Polygon([p[:2] for p in inside])
    soffit = design.get("soffit") or {}
    level = soffit.get("underside_mm")
    if level is None and props.get("edge_trim"):
        level = solved["eave_elevation_mm"] - props["edge_trim"]["fascia_drop_mm"]
    return {"house": house, "ring": Polygon([p[:2] for p in solved["boundary_mm"]]).difference(house),
            "level_mm": level, "code": soffit.get("code")}
