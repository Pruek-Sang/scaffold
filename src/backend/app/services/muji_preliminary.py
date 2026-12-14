"""MUJI opt-in draft references. Keep measured engineering values and payable prices separate."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.services.archetype_catalog import load_reference_catalog
from app.services.calculators.opening_layout import (
    DerivedOpening,
    OpeningSectionAssemblyProfile,
    apply_opening_assembly_selections,
)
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
                "plan_rule": "muji_eave_midpoint_v1",
                "draft_diameter_mm": 100,
                "review": "NEEDS_ENGINEER_INPUT",
            },
        },
        "joinery": {
            "review_section_profiles": {
                kind: OpeningSectionAssemblyProfile(
                    profile_id=f"MUJI-{kind.upper()}-SECTION-PRELIM-v1",
                    opening_type=kind,
                    frame_depth_mm=100.0,
                    sash_depth_mm=60.0,
                    infill_depth_mm=6.0 if kind == "window" else 35.0,
                    center_offset_mm=10.0,
                    source_status="derived_preliminary",
                    source_rule=f"{REFERENCE}#3",
                ).as_dict()
                for kind in ("door", "window")
            },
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


def apply_draft_sections(
    openings: list[DerivedOpening], selections: dict[str, Any], draft: dict[str, Any]
) -> list[DerivedOpening]:
    """Use only the selected MUJI draft. A face-only override also wins."""
    profiles = draft["joinery"].get("review_section_profiles", {})
    result = []
    for opening in openings:
        kind = opening.opening_type
        if (
            kind in selections
            or kind not in profiles
            or opening.opening_subtype
            not in ("sliding", "single_swing", "entry_single_swing")
            or opening.section_assembly_profile is not None
            or opening.assembly_profile is None
        ):
            result.append(opening)
            continue
        profile = profiles[kind]
        if profile.get("source_status") != "derived_preliminary":
            raise ValueError("MUJI review sections must remain preliminary")
        result.extend(
            apply_opening_assembly_selections(
                [opening],
                {
                    kind: {
                        "face": opening.assembly_profile.as_dict(),
                        "section": profile,
                    }
                },
            )
        )
    return result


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
        depth = (opening.get("properties") or {}).get("section_assembly_profile")
        result[opening["id"]] = {
            **values,
            "room_id": opening["room_id"],
            "source_status": "derived_preliminary",
            "section_review": "NEEDS_EVIDENCE"
            if not depth
            else (
                "PRELIMINARY"
                if depth["source_status"] == "derived_preliminary"
                else depth["source_status"]
            ),
            **({"section_checksum": depth["checksum"]} if depth else {}),
        }
    return result


def with_draft_gutters(
    snapshot: dict[str, Any], draft: dict[str, Any]
) -> dict[str, Any]:
    """Route each rectangular MUJI face to its low eave for plan review only."""
    from shapely.geometry import LineString, Polygon

    from app.services.calculators.roof_drainage_draft import (
        KEY as DRAINAGE_KEY,
        freeze_eave_drainage,
    )

    rain = draft["roof"]["rainwater"]
    if DRAINAGE_KEY in snapshot or "plan_rule" not in rain:
        return snapshot
    roofs = snapshot["ancillary_geometry"]["roof_planes"]
    if any(
        roof.get("source") != "ai"
        or roof.get("status") != "preliminary"
        or roof.get("design_run_id") is not None
        or {"drainage_layout", "drainage_hydraulics"}.intersection(roof["properties"])
        for roof in roofs
    ):
        return snapshot
    if (
        rain["plan_rule"] != "muji_eave_midpoint_v1"
        or rain["draft_diameter_mm"] != 100
        or len(roofs) != 2
        or {r["plane_label"] for r in roofs} != {"R1", "R2-CARPORT"}
    ):
        raise ValueError("Invalid MUJI draft drainage basis")
    declarations: dict[str, Any] = {}
    for roof in roofs:
        geometry = roof["properties"]["solved_geometry"]
        family, count = (
            ("gable", 2) if roof["plane_label"] == "R1" else ("mono_pitch", 1)
        )
        if geometry["roof_family"] != family or len(geometry["faces"]) != count:
            raise ValueError("Unexpected MUJI roof topology")
        edges = [LineString([v[:2] for v in edge]) for edge in geometry["eaves"]]
        outlets = {}
        for face in geometry["faces"]:
            area = Polygon([v[:2] for v in face["vertices_mm"]])
            eaves = [edge for edge in edges if area.boundary.buffer(1e-6).covers(edge)]
            if len(eaves) != 1:
                raise ValueError("MUJI drainage needs one low eave per face")
            midpoint = eaves[0].interpolate(0.5, normalized=True)
            outlets[face["id"]] = [[midpoint.x, midpoint.y], rain["draft_diameter_mm"]]
        declarations[roof["id"]] = outlets
    # This preserves the roof hash and checks the boundary, eave and flow geometry.
    # No rainfall, capacity, ground route or verified discharge is inferred.
    return freeze_eave_drainage(snapshot, declarations)
