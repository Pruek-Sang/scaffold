"""MUJI opt-in draft references. Keep measured engineering values and payable prices separate."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.services.archetype_catalog import load_reference_catalog
from app.services.calculators.estimate_reference import (
    preliminary_basis,
    preliminary_price_data,
)

MUJI = "SC-1F-MUJI"
KEY = "muji_preliminary"
DEFAULT_PANEL = "thai_standard_plugon"
REFERENCE = "SCAFFOLD_RF04_MUJI_PRELIMINARY.md"
SCHEMA = "scaffold.muji_preliminary/1"


def draft_defaults() -> dict[str, Any]:
    row = load_reference_catalog()[MUJI]
    shape = row["inferred_engineering_defaults"]
    book = preliminary_price_data()
    rates = book["rates"]
    fascia = rates["ARCH-FASCIA-8"]
    codes = sorted(
        code
        for code in rates
        if code.startswith(("SAN-", "STR-"))
        or code
        in {
            "ARCH-ROOF-MS40",
            "ARCH-FASCIA-8",
            "ARCH-SOFFIT-V3",
            "ARCH-CEIL-GYP9",
            "ARCH-DOOR-D01",
            "ARCH-DOOR-D02",
            "ARCH-DOOR-D03",
            "ARCH-WIN-ALU",
        }
    )
    return {
        "schema": SCHEMA,
        "status": "PRELIMINARY",
        "construction_release": False,
        "source": REFERENCE,
        "price_source_sha256": book["sha256"],
        "payable": False,
        "archetype_id": MUJI,
        "catalog_version": row["version"],
        "site": {
            "front": "south",
            "road_width_m": 6.0,
            "road_level_m": -0.30,
            "datum": "WCS_FILLED_GROUND",
            "survey": "NEEDS_EVIDENCE",
        },
        "levels_m": {
            "ffl": 0.50,
            "ceiling": 3.30,
            "parking_target": 0.15,
            "min_parking_clearance": 2.60,
        },
        "roof": {
            "R1": {
                "pitch_deg": shape["roof_pitch_deg"],
                "eaves_m": shape["eaves_m"],
                "ridge": row["observed_visual_traits"]["ridge_orientation"],
                "code": "ARCH-ROOF-MS40",
            },
            "R2-CARPORT": {
                "clear_m": deepcopy(shape["carport_clear_m"]),
                "style": "flat_canopy",
            },
            "framing": {
                "code": "STR-ROOF-C100",
                "section_mm": [100, 50, 20],
                "thickness_range_mm": [2.3, 3.2],
                "review": "NEEDS_ENGINEER_INPUT",
            },
            "soffit": {"code": "ARCH-SOFFIT-V3", "board_mm": 4},
            "fascia": {
                "code": fascia["code"],
                "unit": fascia["unit"],
                "board_mm": 16,
                "material_thb": fascia["material_thb"],
                "labor_thb": fascia["labor_thb"],
                "total_thb": fascia["material_thb"] + fascia["labor_thb"],
                "gov_ref_thb": fascia["gov_ref_thb"],
            },
            "rainwater": {
                "material": "PVC",
                "diameter_range_mm": [75, 100],
                "outfall": "manhole",
                "review": "NEEDS_ENGINEER_INPUT",
            },
        },
        "joinery": {
            "entry": "ARCH-DOOR-D01",
            "internal": "ARCH-DOOR-D02",
            "wet": "ARCH-DOOR-D03",
            "window": {
                "code": "ARCH-WIN-ALU",
                "frame_depth_mm": 100,
                "aluminium_mm": 1.2,
                "glass_mm": 6,
            },
            "fixed_circular_infill": {
                "rough_opening_mm": [1200, 1200],
                "glass_mm": 6,
                "glazing": "clear_fixed",
                "frame": "oak_or_aluminium",
            },
        },
        "ceiling": {
            "code": "ARCH-CEIL-GYP9",
            "height_above_ffl_m": 2.8,
            "board_mm": 9,
            "wet_board": "MoistBloc",
            "parking_code": "ARCH-SOFFIT-V3",
        },
        "lp1_reference": preliminary_basis("central_bkk", DEFAULT_PANEL)["panel"],
        "sanitary": {
            "source": "SCAFFOLD_ARCHETYPE_3D_MEP_UI_MASTER_SPEC.md#4.4",
            "review": "REFERENCE_ONLY",
            "installed_elevations": "NEEDS_EVIDENCE",
            "supply": {
                "pvc_class": 13.5,
                "diameters_mm": [25, 20, 15],
                "buried_z_m": -0.35,
                "fixture_offsets_from_ffl_m": [0.6, 1.1, 2.0],
            },
            "soil": {
                "pvc_class": 8.5,
                "diameter_mm": 100,
                "slope": "1:100",
                "target_z_m": -0.3,
            },
            "waste": {
                "diameter_range_mm": [50, 75],
                "slope": "1:50",
                "manhole_levels_m": [-0.35, -0.55],
                "grease_trap_l": [15, 30],
            },
            "vent": {"diameter_mm": 50, "above_roof_m": 0.3},
        },
        "reference_codes": codes,
    }


def frozen_defaults(spec: dict[str, Any]) -> dict[str, Any] | None:
    """Previous specs, unselected reference cards and other pilots stay on their old path."""
    config = spec.get("brief_configuration")
    if not isinstance(config, dict):
        return None
    draft = config.get(KEY)
    pilot = config.get("pilot_layout")
    reference = config.get("reference")
    if not isinstance(draft, dict) or draft.get("schema") != SCHEMA:
        return None
    if not all(
        isinstance(item, dict)
        and item.get("archetype_id") == MUJI
        and item.get("catalog_version") == "1.0.1"
        for item in (pilot, reference, draft)
    ):
        return None
    if (
        draft.get("status") != "PRELIMINARY"
        or draft.get("construction_release") is not False
        or draft.get("payable") is not False
    ):
        raise ValueError("MUJI is available for preliminary review only")
    return draft


def ceiling_references(draft: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Project draft rates are not product catalogue rows."""
    interior = draft["ceiling"]
    soffit = draft["roof"]["soffit"]
    return {
        environment: {
            "environment": environment,
            "source_status": "PROVISIONAL",
            "source_url": REFERENCE,
            "source_section": "4. RCP-F1",
            "price_source_sha256": draft["price_source_sha256"],
            "board_thickness_mm": item["board_mm"],
            "code": item["code"],
            **(
                {"board": interior["wet_board"]}
                if environment == "interior_humid"
                else {}
            ),
        }
        for environment, item in (
            ("interior_dry", interior),
            ("interior_humid", interior),
            ("exterior_sheltered", soffit),
        )
    }


def opening_references(
    draft: dict[str, Any], geometry: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Bind by opening ID. Preserve aperture sizes and do not synthesise missing section depths."""
    refs = draft["joinery"]
    bathrooms = {
        room["id"] for room in geometry["rooms"] if room["room_type"] == "bathroom"
    }
    result = {}
    for opening in geometry["openings"]:
        rule = (opening.get("properties") or {}).get("source_rule")
        values: dict[str, Any] = {}
        if opening["opening_type"] == "window":
            values = deepcopy(refs["window"])
            if rule == f"{MUJI}/round-infill":
                values["fixed_circular_infill"] = deepcopy(
                    refs["fixed_circular_infill"]
                )
        elif opening["opening_type"] == "door":
            wet = (
                opening["room_id"] in bathrooms
                or opening.get("connects_to_room_id") in bathrooms
            )
            entry = rule == "brief_room_public_topology_entry_v2"
            code = refs["wet" if wet else "entry" if entry else "internal"]
            values = {"code": code, "nominal_mm": [900, 2100 if entry else 2000]}
        else:
            continue
        result[opening["id"]] = {
            **values,
            "room_id": opening["room_id"],
            "source_status": "derived_preliminary",
            "section_review": "NEEDS_EVIDENCE",
        }
    return result
