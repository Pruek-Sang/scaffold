"""Source-preserving numeric site aliases shared by runtime and spec revisions."""
from __future__ import annotations

from collections.abc import Mapping
import math
from typing import Any, SupportsFloat, SupportsIndex

from typing_extensions import Buffer

from app.schemas.runtime_house_spec import FieldSource


SITE_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "land_area_sqw": ("area_sqw", "lot_area", "area_sqwah", "land_area_sqw"),
    "front_setback_m": ("front_setback_m", "setback_front", "setback_front_m"),
    "back_setback_m": ("back_setback_m", "setback_rear", "setback_rear_m"),
    "side_setback_m": ("side_setback_m", "setback_side", "setback_side_m"),
    "plot_width_m": ("plot_width_m", "lot_width"),
    "plot_depth_m": ("plot_depth_m", "lot_depth"),
}
_PROVENANCE_KEYS = ("source", "confidence", "source_ref", "standard_ref")
_POSITIVE_FIELDS = frozenset({"land_area_sqw", "plot_width_m", "plot_depth_m"})


class SiteInputError(ValueError):
    """Source inconsistency that must be clarified, never silently resized."""

    def __init__(self, message: str, *, field_path: str, values: dict[str, Any]) -> None:
        super().__init__(f"NEEDS_CLARIFICATION: {message}")
        self.detail = {"code": "NEEDS_CLARIFICATION", "message": message,
                       "field_path": field_path, "values": values}


def resolve_site_numeric_leaf(
    spec_json: Mapping[str, Any], field: str,
) -> tuple[str, dict[str, Any]] | None:
    """Return the selected alias and normalized leaf, never mutate the spec.

    Explicit values displace assumptions, not conflicting explicit values.
    Outer provenance owns nested rule/value wrappers; inner metadata only fills
    missing keys. Rule text alone is not promoted to verified standards evidence.
    """
    site = spec_json.get("site", {})
    if not isinstance(site, Mapping):
        raise ValueError("NEEDS_CLARIFICATION: site must be an object")
    candidates: list[tuple[str, dict[str, Any]]] = []
    for alias in SITE_FIELD_ALIASES[field]:
        value = site.get(alias)
        wrapped = isinstance(value, Mapping)
        metadata: dict[str, Any] = {}
        while isinstance(value, Mapping) and "value" in value:
            for key in _PROVENANCE_KEYS:
                if key in value and key not in metadata:
                    metadata[key] = value[key]
            value = value["value"]
        if value is None:
            continue
        try:
            if not isinstance(value, (str, Buffer, SupportsFloat, SupportsIndex)):
                raise TypeError("unsupported numeric source")
            number = float(value)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"NEEDS_CLARIFICATION: {field} at site.{alias} is not numeric") from error
        if (isinstance(value, bool) or not math.isfinite(number) or number < 0
                or field in _POSITIVE_FIELDS and number == 0):
            raise ValueError(f"NEEDS_CLARIFICATION: invalid {field} at site.{alias}: {value}")
        source = FieldSource(metadata.get("source", "user"))
        metadata.setdefault("confidence", .95 if wrapped else 1.0)
        candidates.append((alias, {**metadata, "source": source.value, "value": number}))
    if not candidates:
        return None
    explicit = [row for row in candidates if row[1]["source"] in {"user", "engineer"}]
    selected = explicit or candidates
    if any(row[1]["value"] != selected[0][1]["value"] for row in selected[1:]):
        values = ", ".join(f"site.{alias}={leaf['value']}" for alias, leaf in selected)
        raise ValueError(f"NEEDS_CLARIFICATION: conflicting site aliases for {field}: {values}")
    # Equal explicit values may improve attribution, never change the number.
    return min(selected, key=lambda row: row[1]["source"] != "engineer")
