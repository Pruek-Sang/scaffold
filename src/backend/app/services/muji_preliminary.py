"""MUJI opt-in draft references. Keep measured engineering values and payable prices separate."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.services.archetype_catalog import load_reference_catalog
from app.services.calculators import din_panel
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


def draft_defaults(*, fixed_frame: bool = False) -> dict[str, Any]:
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
                "plan_rule": "muji_eave_end_v2" if fixed_frame else "muji_eave_midpoint_v1",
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
        "lp1_candidate": din_panel.PROFILE,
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
            not in ("sliding", "single_swing", "entry_single_swing", "fixed")
            or (opening.opening_subtype == "fixed"
                and draft.get("roof", {}).get("rainwater", {}).get("plan_rule") != "muji_eave_end_v2")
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
    snapshot: dict[str, Any], draft: dict[str, Any], site: Any = None
) -> dict[str, Any]:
    """Route each rectangular MUJI face to its low eave for plan review only."""
    from shapely.geometry import LineString, Polygon

    from app.services.calculators.province_basis import design_rain
    from app.services.calculators.roof_draft_design import (
        KEY as DESIGN_KEY,
        source_columns,
        with_draft_design,
    )
    from app.services.calculators.roof_draft_drainage import (
        RULE as DRAINAGE_RULE,
        declared_lip,
        declared_rain,
        eave_end_declaration,
        has_receiver_ratings,
        with_receiver_ratings,
    )
    from app.services.calculators.roof_drainage_draft import (
        KEY as DRAINAGE_KEY,
        freeze_eave_drainage,
        without_verified_eave_drainage,
    )

    rain = draft["roof"]["rainwater"]
    if "plan_rule" not in rain:
        return snapshot
    original = snapshot
    supplied = snapshot.get(DRAINAGE_KEY, {})
    if DRAINAGE_KEY in snapshot:
        # The spec's explicit drainage is frozen before MUJI defaults. Replay it before
        # combining site ratings with the independently rebuilt two-plane design.
        if rain["plan_rule"] != DRAINAGE_RULE:
            return snapshot
        if not isinstance(supplied, dict) or any(not isinstance(row, dict) for row in supplied.values()):
            raise ValueError("Invalid frozen roof drainage declaration")
        if not any(has_receiver_ratings(row) for row in supplied.values()) and (
            "rated_drainage_sha256" not in snapshot.get(DESIGN_KEY, {})
        ):
            return snapshot
        snapshot = without_verified_eave_drainage(original)
        if DESIGN_KEY in original:
            return original
    roofs = snapshot["ancillary_geometry"]["roof_planes"]
    if any(
        roof.get("source") != "ai"
        or roof.get("status") != "preliminary"
        or roof.get("design_run_id") is not None
        or {"drainage_layout", "drainage_hydraulics"}.intersection(roof["properties"])
        or (rain["plan_rule"] == DRAINAGE_RULE and
            {"structure_layout", "draft_design", "member_calculations", "frame_analysis", "structure_bearings"}
            .intersection(roof["properties"]))
        for roof in roofs
    ):
        return original
    if (
        rain["plan_rule"] not in ("muji_eave_midpoint_v1", DRAINAGE_RULE)
        or rain["draft_diameter_mm"] != 100
        or len(roofs) != 2
        or {r["plane_label"] for r in roofs} != {"R1", "R2-CARPORT"}
    ):
        raise ValueError("Invalid MUJI draft drainage basis")
    declarations: dict[str, Any] = {}
    centres = {
        roof["id"]: Polygon(
            [v[:2] for v in roof["properties"]["solved_geometry"]["boundary_mm"]]
        ).centroid
        for roof in roofs
    }
    for roof in roofs:
        geometry = roof["properties"]["solved_geometry"]
        family, count = (
            ("gable", 2) if roof["plane_label"] == "R1" else ("mono_pitch", 1)
        )
        if geometry["roof_family"] != family or len(geometry["faces"]) != count:
            raise ValueError("Unexpected MUJI roof topology")
        if rain["plan_rule"] == DRAINAGE_RULE:
            (other,) = [c for key, c in centres.items() if key != roof["id"]]
            declarations[roof["id"]] = eave_end_declaration(
                roof,
                (other.x, other.y),
                source_columns(snapshot),
                rain["draft_diameter_mm"],
                lip_mm=declared_lip(roof, supplied.get(roof["id"])),
                rain=declared_rain(supplied[roof["id"]]) if roof["id"] in supplied else design_rain(site),
            )
            if roof["id"] in supplied:
                declarations[roof["id"]] = with_receiver_ratings(
                    declarations[roof["id"]], supplied[roof["id"]]
                )
            continue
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
    # The first rule infers no rainfall, capacity or ground route. The second one states its assumptions.
    result = freeze_eave_drainage(snapshot, declarations)
    if rain["plan_rule"] == DRAINAGE_RULE:
        from app.services.calculators.roof_site_wind import site_wind

        return with_draft_design(result, [roof["id"] for roof in roofs], site_wind(site))
    return result


def review_carport_section(
    geometry: dict[str, Any], plan: dict[str, Any], draft: dict[str, Any]
) -> dict[str, Any]:
    """Measure the vehicle opening and both control surfaces, never infer a beam soffit."""
    import math

    from shapely.geometry import LineString, Point, Polygon, box

    from app.services.calculators.preliminary_ceiling_catalog import _roof_overhead
    from app.services.calculators.roof_geometry import minimum_roof_elevation_mm
    from app.services.pilot_layout import reject

    levels = draft["levels_m"]
    (floor,) = geometry["floors"]
    openings = [
        row
        for row in geometry["openings"]
        if row["id"] == plan["vehicle_front_id"]
        and row["opening_subtype"] == "vehicle_open_front"
    ]
    if (
        floor["id"] != plan["floor_id"]
        or len(openings) != 1
        or openings[0]["floor_id"] != floor["id"]
    ):
        raise reject("MUJI vehicle opening has no unique floor source.")
    opening = openings[0]
    target = levels["parking_target"]
    minimum = levels["min_parking_clearance"]
    sill = floor["level_z_m"] + opening["sill_height_m"]
    height = opening["height_m"]
    if (
        not all(math.isfinite(v) for v in (minimum, target, sill, height))
        or minimum <= 0
        or height < minimum
    ):
        raise reject(
            "MUJI vehicle opening is below its clearance target.",
            opening_id=opening["id"],
            height_m=height,
            required_m=minimum,
        )

    ancillary = geometry["ancillary_geometry"]
    planes = ancillary["roof_planes"]
    labels = {r["id"]: r["plane_label"] for r in planes}
    if (
        len(planes) != 2
        or set(labels.values()) != {"R1", "R2-CARPORT"}
        or any(
            r["floor_id"] != floor["id"] or r["source_spec_id"] != geometry["spec_id"]
            for r in planes
        )
    ):
        raise reject("MUJI requires both roofs on the measured floor and spec.")
    # Reuse the ceiling reader so every model, hash and ordered XYZ ring is checked.
    roofs = {
        labels[ref["source_id"]]: (cover, solved, ref)
        for cover, solved, ref in _roof_overhead(geometry)
    }
    if len(roofs) != 2:
        raise reject("MUJI roof surfaces are incomplete.")
    main, gable, _ = roofs["R1"]
    canopy, mono, _ = roofs["R2-CARPORT"]
    bay = box(*(n * 1000 for n in plan["checked_bay_bounds_m"]))
    # Extend the measured rectangle to the frontage, including the wall thickness.
    walls = [w for w in geometry["walls"] if w["id"] == opening["wall_segment_id"]]
    if len(walls) != 1 or abs(walls[0]["start_y_m"] - walls[0]["end_y_m"]) > 1e-7:
        raise reject("MUJI needs an unambiguous south-facing vehicle opening.")
    wall = walls[0]
    front = (wall["start_y_m"] - wall["thickness_m"] / 2) * 1000
    path = box(bay.bounds[0], front, bay.bounds[2], bay.bounds[3])
    clearances: dict[str, float] = {}
    for beam in ancillary.get("beams_v2", []):
        top_m, depth_m, width_m = beam["top_z_m"], beam["depth_m"], beam["width_m"]
        axis = LineString(
            [
                (beam["start_x_m"] * 1000, beam["start_y_m"] * 1000),
                (beam["end_x_m"] * 1000, beam["end_y_m"] * 1000),
            ]
        )
        if (
            beam["floor_id"] != floor["id"]
            or not axis.is_valid
            or not all(math.isfinite(v) for v in (top_m, depth_m, width_m))
            or min(depth_m, width_m) <= 0
        ):
            raise reject("MUJI beam is missing a valid floor or section.")
        if (
            top_m <= sill
            or axis.buffer(width_m * 500, cap_style="flat").intersection(path).area
            <= 1e-6
        ):
            continue
        clear = top_m - depth_m - sill
        if clear < minimum - 1e-7:
            raise reject(
                "MUJI beam clearance is below the vehicle target.",
                beam_id=beam["id"],
                clearance_m=round(clear, 6),
                required_m=minimum,
            )
        clearances[beam["id"]] = clear
    joint = main.intersection(canopy)
    if (
        gable["roof_family"] != "gable"
        or mono["roof_family"] != "mono_pitch"
        or not canopy.buffer(1e-6).covers(path)
        or joint.geom_type != "LineString"
        or joint.is_empty
        or joint.length <= 0
    ):
        raise reject("MUJI needs full bay coverage and a common gable/canopy edge.")
    low = minimum_roof_elevation_mm(mono, path)
    if low is None or low < (sill + minimum) * 1000 - 1e-6:
        raise reject("MUJI canopy cuts through the required vehicle opening height.")
    # Height differences are linear within each pair of faces. Include the ridge
    # crossing as well as the two ends of the common edge.
    offsets: list[float] = []
    for face in gable["faces"]:
        segment = Polygon([p[:2] for p in face["vertices_mm"]]).intersection(joint)
        if segment.is_empty:
            continue
        for xy in segment.coords:
            point = Point(xy)
            z1 = minimum_roof_elevation_mm(gable, point)
            z2 = minimum_roof_elevation_mm(mono, point)
            if z1 is None or z2 is None:
                raise reject("MUJI attachment is outside the frozen roof faces.")
            offsets.append(z2 - z1)
    if not offsets:
        raise reject("MUJI attachment has no measured elevation.")

    # These are the full source faces used by the roof framing solver. Civil V2
    # posts and grade beams use different datums and are not roof bearings.
    heads = []
    for column in sorted(ancillary["columns"], key=lambda c: c["id"]):
        if (
            column["floor_id"] != floor["id"]
            or column["id"] not in plan["column_ids"]
            or not math.isfinite(column["height_m"])
            or column["height_m"] <= 0
        ):
            raise reject("MUJI column head has no matching plan source.")
        x, y = column["x_m"] * 1000, column["y_m"] * 1000
        dx, dy = column["section_width_m"] * 500, column["section_depth_m"] * 500
        footprint = box(x - dx, y - dy, x + dx, y + dy)
        top = (floor["level_z_m"] + column["height_m"]) * 1000
        for label, (region, surface, _) in sorted(roofs.items()):
            if region.intersection(footprint).area <= 1e-6:
                continue
            z = minimum_roof_elevation_mm(surface, footprint)
            if z is None:
                raise reject("MUJI column face has no measured roof elevation.")
            heads.append(
                {
                    "column_id": column["id"],
                    "plane": label,
                    "head_wcs_mm": round(top, 3),
                    "roof_min_wcs_mm": round(z, 3),
                    "surface_minus_head_mm": round(z - top, 3),
                }
            )
    return {
        "status": "NEEDS_EVIDENCE",
        "opening_id": opening["id"],
        "floor_id": floor["id"],
        "sill_wcs_m": round(sill, 6),
        "head_wcs_m": round(sill + height, 6),
        "parking_target_wcs_m": target,
        "sill_above_target_mm": round((sill - target) * 1000, 3),
        "required_clearance_m": minimum,
        "overhead_beam_ids": sorted(clearances),
        "under_beam_clearance_m": round(min(clearances.values()), 6)
        if clearances
        else None,
        "roof_min_wcs_mm": round(low, 3),
        "joint_length_mm": round(joint.length, 3),
        "r2_above_r1_at_joint_mm": round(max(offsets), 3),
        "roofs": {label: ref for label, (_, _, ref) in roofs.items()},
        "head_checks": heads,
    }


def carport_warnings(carport: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    if carport["sill_above_target_mm"]:
        warnings.append(
            f"MUJI ระดับช่องรถ {carport['sill_wcs_m']:+.3f} ม. "
            f"ต่างจากพื้นจอดเป้าหมาย {carport['parking_target_wcs_m']:+.3f} ม. "
            f"อยู่ {carport['sill_above_target_mm']:+g} มม. รอตรวจระดับพื้นและระยะใต้คาน"
        )
    if carport["r2_above_r1_at_joint_mm"] > 0:
        warnings.append(
            f"MUJI แนวต่อหลังคาโรงรถ R2-CARPORT สูงกว่า R1 สูงสุด "
            f"{carport['r2_above_r1_at_joint_mm']:g} มม. รอตรวจรายละเอียดรอยต่อ"
        )
    for label in sorted(carport["roofs"]):
        overlap = [
            -row["surface_minus_head_mm"]
            for row in carport["head_checks"]
            if row["plane"] == label and row["surface_minus_head_mm"] < 0
        ]
        if overlap:
            warnings.append(
                f"MUJI {label} ผิวหัวเสาร่าง {len(overlap)} ตำแหน่งสูงเกินผิวหลังคา "
                f"สูงสุด {max(overlap):g} มม. รอตรวจระดับรับโครง"
            )
    return warnings
