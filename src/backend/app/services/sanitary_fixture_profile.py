"""Shared sanitary footprint profiles; not manufacturer or installation approval."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

PROFILE_ID = "SCAFFOLD-SAN-PRELIM-FOOTPRINT/1"
RECIPE_ID = "SCAFFOLD-SAN-CONTOUR/1"
# Retain the old envelopes as declared preliminary selections, not product sizes.
PRELIMINARY_ENVELOPES = {
    "water_closet": (500.0, 700.0), "lavatory": (600.0, 450.0),
    "kitchen_sink": (600.0, 450.0), "shower": (900.0, 900.0),
    "floor_drain": (200.0, 200.0),
}
ALIASES = {"toilet": "water_closet", "wc": "water_closet", "basin": "lavatory",
           "sink": "kitchen_sink", "shower_tray": "shower", "fd": "floor_drain"}


# Product body and rear allowance from the dimensioned drawings. These are
# minimum plan reservations, not fixture origins or verified connection points.
FIXTURE_REFERENCES: dict[str, dict[str, Any]] = {
    "water_closet": {
        "model": "2531SC-WT-0", "width_mm": 374, "depth_mm": 740, "rear_mm": 20,
        "supply_above_floor_mm": 180, "supply_lateral_mm": 180, "soil_from_finished_wall_mm": 305,
        "price_source": "https://www.homepro.co.th/p/1098571?lang=th",
        "drawing": ("https://prod-rebuild-assets.americanstandard-apac.com/th/"
                    "American-Standard_Total-Bathroom-Collections_Catalogue_Vol.8_2023.pdf#page=62"),
    },
    "lavatory": {
        "model": "L710CDX2", "width_mm": 500, "depth_mm": 450, "rear_mm": 0,
        "price_source": "https://www.homepro.co.th/p/1172128",
        "drawing": "https://www.majestic-home.com/images/catalog_images/l710cdx2.pdf#page=1",
    },
}


def fixture_reservation(kind: str, price: Mapping[str, Any]) -> dict[str, Any] | None:
    reference = FIXTURE_REFERENCES.get(kind)
    sku = price.get("catalog_presentation") or {}
    if (not reference or sku.get("code") != f"SAN-FIXTURE-{kind.upper()}"
            or (price.get("source_meta") or {}).get("source_url") != reference["price_source"]
            or sku.get("model") not in (None, "", reference["model"])):
        return None
    width, depth = PRELIMINARY_ENVELOPES[kind]
    version = 3 if "supply_above_floor_mm" in reference else 2
    return {"profile_id": f"SCAFFOLD-SAN-RESERVATION/{version}/{reference['model']}",
            **({"connection_reference": dict(reference)} if version == 3 else {}),
            "width_mm": max(width, float(reference["width_mm"])),
            "depth_mm": max(depth, float(reference["depth_mm"]) + float(reference["rear_mm"])),
            "product": dict(reference), "status": "derived_preliminary"}


def canonical_fixture_type(value: str) -> str:
    key = value.strip().lower().replace("-", "_")
    return ALIASES.get(key, key)


def resolve_fixture_presentation(fixture_type: str, source: Mapping[str, Any]) -> dict[str, Any]:
    """Resolve dimensions before rendering. Explicit partial/invalid input fails."""
    kind = canonical_fixture_type(fixture_type)
    if kind not in PRELIMINARY_ENVELOPES:
        raise ValueError(f"Unsupported sanitary contour: {fixture_type}")
    properties = source.get("properties") or {}
    supplied = source.get("presentation")
    if supplied is None and isinstance(properties, Mapping):
        supplied = properties.get("presentation")
    if supplied is not None and not isinstance(supplied, Mapping):
        raise ValueError("Fixture presentation must be a structured mapping")
    values = supplied if isinstance(supplied, Mapping) else source
    width, depth = values.get("width_mm"), values.get("depth_mm")
    if width is None and depth is None:
        width, depth = PRELIMINARY_ENVELOPES[kind]
        status, profile = "derived_preliminary", PROFILE_ID
    else:
        if width is None or depth is None:
            raise ValueError("Fixture footprint requires both width_mm and depth_mm")
        status = str(values.get("status") or "explicit_design_input")
        profile = str(values.get("profile_id") or "explicit_fixture_dimensions")
    if any(isinstance(value, bool) or not math.isfinite(float(value)) or float(value) <= 0
           for value in (width, depth)):
        raise ValueError("Fixture footprint dimensions must be finite and positive")
    # Orientation is a design input, not evidence that the fixture is wall-hosted.
    rotation = values.get("rotation_deg", source.get("rotation_deg", 0.0))
    if isinstance(rotation, bool) or not math.isfinite(float(rotation)):
        raise ValueError("Fixture rotation must be finite")
    bowl_count = values.get("bowl_count", 1)
    if isinstance(bowl_count, bool) or bowl_count != 1:
        raise ValueError("Only the single-bowl fixture profile is currently supported")
    connection = values.get("connection_reference")
    if profile.startswith("SCAFFOLD-SAN-RESERVATION/3/") or "connection_reference" in values:
        expected = FIXTURE_REFERENCES.get(kind)
        if (not expected or "supply_above_floor_mm" not in expected or connection != expected
                or profile != f"SCAFFOLD-SAN-RESERVATION/3/{expected['model']}"):
            raise ValueError(f"Invalid fixture connection reference for {kind}/{profile}")
    return {"width_mm": float(width), "depth_mm": float(depth), "rotation_deg": float(rotation),
            **({"connection_reference": dict(connection)} if connection else {}),
            "profile_id": profile, "status": status, "recipe_id": RECIPE_ID,
            "bowl_count": 1, "host_status": "needs_engineer_input",
            "port_status": "source_anchor_only; physical_outlet_needs_engineer_input"}
