"""Preliminary house references. No geometry or billable quantities are inferred here."""

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, PositiveFloat, model_validator

REGISTRY = Path(__file__).resolve().parents[1] / "assets/archetypes/catalog_v1.json"


class Rectangle(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, strict=True)
    width: PositiveFloat
    depth: PositiveFloat

    @property
    def area(self) -> float:
        return self.width * self.depth

    def contains(self, other: "Rectangle") -> bool:
        return self.width >= other.width and self.depth >= other.depth


class ReferenceDefaults(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, strict=True, extra="allow")
    source_status: Literal["preliminary_archetype_default"]
    min_lot_m: Rectangle
    footprint_including_carport_m: Rectangle
    carport_clear_m: Rectangle
    target_usable_area_m2: PositiveFloat
    parking_count: Literal[1, 2]
    floor_profile: Literal[
        "single", "courtyard", "loft", "split_wings", "double_height", "two_storey"
    ]

    @model_validator(mode="after")
    def check_envelopes(self) -> "ReferenceDefaults":
        box = self.footprint_including_carport_m
        if not self.min_lot_m.contains(box) or not box.contains(self.carport_clear_m):
            raise ValueError("lot, footprint and carport dimensions are inconsistent")
        if self.carport_clear_m.width < (3 if self.parking_count == 1 else 5.5) or (
            self.carport_clear_m.depth < 5.5
        ):
            raise ValueError("parking program exceeds the catalog clear bay")
        return self

    @property
    def levels(self) -> int:
        return 1 if self.floor_profile in ("single", "courtyard") else 2

    def screen_area(self) -> dict[str, float | str]:
        # Deliberately generous ceiling. The actual floor polygons (including
        # loft edges, courtyard, stairs, voids and terraces) must come from 2D.
        gross = self.footprint_including_carport_m.area * self.levels
        upper_bound = gross - self.carport_clear_m.area
        if self.target_usable_area_m2 > gross:
            status = "EXCEEDS_GROSS_ENVELOPE"
        elif self.target_usable_area_m2 > upper_bound:
            status = "EXCEEDS_NONPARKING_ENVELOPE"
        else:
            status = "NEEDS_PLAN"
        return {
            "gross_ceiling_m2": round(gross, 4),
            "nonparking_ceiling_m2": round(upper_bound, 4),
            "status": status,
        }


def pilot_interior_review(row: dict[str, Any]) -> dict[str, Any] | None:
    """Screen the catalogue target only. Never substitute this ceiling for a floor polygon."""
    key = row["archetype_id"]
    if row["version"] != "1.0.1" or key not in {"SC-1F-MUJI", "SC-2F-HIP"}:
        return None
    defaults = ReferenceDefaults.model_validate(row["inferred_engineering_defaults"])
    bay = defaults.carport_clear_m.area
    # The ground bay is already excluded. HIP assumes an open terrace of
    # the same size one level above, pending the measured 2D boundaries.
    terrace = bay if key == "SC-2F-HIP" else 0.0
    ceiling = round(float(row["area_review"]["nonparking_ceiling_m2"]) - terrace, 4)
    target = defaults.target_usable_area_m2
    return {
        "archetype_id": key,
        "basis": "CATALOG_INTERIOR_BEFORE_WALLS",
        "catalog_target_m2": target,
        "carport_m2": round(bay, 4),
        "assumed_open_terrace_m2": round(terrace, 4),
        "interior_ceiling_m2": ceiling,
        "minimum_shortfall_m2": round(max(0.0, target - ceiling), 4),
        "requires_plan_measurement": True,
    }


def load_reference_catalog(path: Path = REGISTRY) -> dict[str, dict[str, Any]]:
    """Index only pictured references. Reject stale derived values before use."""
    data = json.loads(path.read_bytes())
    pending = {slot["archetype_id"] for slot in data["optional_unrendered_slots"]}
    index: dict[str, dict[str, Any]] = {}
    for row in data["archetypes"]:
        key = row["archetype_id"]
        if (
            row["version"] != data["catalog_version"]
            or key in index
            or key in pending
            or row["visual_reference_status"] != "CONCEPT_REFERENCE_ONLY"
        ):
            raise ValueError(f"invalid or duplicate reference {key}")
        raw = row["inferred_engineering_defaults"]
        defaults = ReferenceDefaults.model_validate(raw)
        levels = defaults.levels
        if row["storeys"] != levels or not key.startswith(f"SC-{levels}F-"):
            raise ValueError(f"inconsistent floor profile {key}")
        if raw["min_lot_m"]["area_sqw"] != round(defaults.min_lot_m.area / 4, 4):
            raise ValueError(f"inconsistent lot area {key}")
        if row["area_review"] != defaults.screen_area():
            raise ValueError(f"stale area review {key}")
        index[key] = row
    return index
