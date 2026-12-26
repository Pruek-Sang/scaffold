"""What a rule may ask about a planned house, answered from the catalog and the frozen plan.

A rule asks for a trait, such as a reviewed template, a fixed frame or a second storey. It never asks for a house
name, so a new catalog house gets the same rules. Only the appearance of a house is chosen by its catalog ID.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

FIXED_FRAME = "fixed-frame-1217-v1"


@lru_cache(maxsize=1)
def _templates() -> frozenset[str]:
    from app.services.archetype_catalog import load_reference_catalog_v2

    return frozenset(key for key, row in load_reference_catalog_v2().items()
                     if row["capabilities"]["pilot_layout_supported"])


def has_template(pilot: Any) -> bool:
    """The plan comes from a reviewed layout template of the catalog."""
    return isinstance(pilot, Mapping) and pilot.get("archetype_id") in _templates()


def has_fixed_frame(pilot: Any) -> bool:
    return has_template(pilot) and pilot.get("frame_study") == FIXED_FRAME


def is_multi_storey(geometry: Mapping[str, Any]) -> bool:
    return len({int(floor["floor_number"]) for floor in geometry.get("floors") or ()}) > 1


@dataclass(frozen=True)
class HouseStyle:
    """Name and visual details of a house. They carry no quantity and no structural meaning."""
    entry: Literal["canopy", "recessed", "portico"] = "canopy"
    carport_parapet: bool = False
    fascia_height_m: float = 0.20
    fascia_drop_m: float = 0.12
    soffit_drop_m: float = 0.10
    # The owner named these houses on 26 December 2026. Other houses show only their project name.
    name_th: str = ""


STYLES = {
    "SC-1F-MUJI": HouseStyle("recessed", True, 0.14, 0.08, 0.075, "บ้านเรียบง่าย"),
    "SC-2F-HIP": HouseStyle("portico", name_th="บ้านร่มเย็น"),
}


def house_style(archetype_id: object) -> HouseStyle:
    return STYLES.get(str(archetype_id), HouseStyle())
