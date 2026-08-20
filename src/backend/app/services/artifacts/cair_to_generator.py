"""CAIR -> GeneratorInput Translator
======================================
Converts a CanonicalArtifactIR into a GeneratorInput object that all
generators understand. Also provides a ``cair_from_dict`` helper to
hydrate a frozen CAIR dataclass from a parsed JSON dict.

Mapping rules
-------------
- ``project_id``        <- deterministic_uuid("project.{cair.brief_hash}")
- ``project_name``      <- cair.report_ir.metadata.project_name or "SCAFFOLD Project"
- ``project_code``      <- cair.report_ir.metadata.document_number or "SCAFFOLD-001"
- ``spec_id``           <- deterministic_uuid(f"spec.{cair.brief_hash}.v1")
- ``design_run_id``     <- deterministic_uuid(f"run.{cair.seed}")
- ``spec_version``      <- 1
- ``rooms``             <- converted from cair.spatial_ir.floors[].rooms[]
- ``calc_results``      <- built from load_ir, engineering_ir, component_ir
- ``boq_items``         <- converted from cair.boq_ir.items
- ``has_solar``         <- true if any component has discipline="solar" or object_type contains "solar"
- ``has_ev``            <- true if any component has object_type="ev_charger"
- ``spec_json``         <- built from CAIR metadata + engineering_ir + tolerance_policy
"""
from __future__ import annotations

import math
import uuid
from copy import deepcopy
from typing import Any

from app.services.artifacts.cair_schema import (
    BoqIR,
    BoqItem,
    CanonicalArtifactIR,
    ComponentIR,
    Component,
    CoordinateSystem,
    EngineeringIR,
    Floor,
    LoadIR,
    LoadSummary,
    LoadAuditTrail,
    Opening,
    Point3D,
    ReportIR,
    ReportMetadata,
    ReportSection,
    ComplianceNote,
    SignOffData,
    RevisionChain,
    Room,
    SpatialIR,
    TolerancePolicy,
    Wall,
)
from app.services.artifacts.deterministic import deterministic_uuid
from app.services.calculators.sanitary import resolve_sanitary_profiles
from app.services.generators.base import GeneratorInput
from app.services.mep_design_basis import (
    MEP_EFFECTIVE_DEFAULTS,
    sanitary_slope_for_diameter,
)

# ---------------------------------------------------------------------------
# CAIR hydrator -- convert a nested dict back into frozen dataclasses
# ---------------------------------------------------------------------------


def _point3d_from_dict(data: dict[str, Any]) -> Point3D:
    return Point3D(x=float(data["x"]), y=float(data["y"]), z=float(data["z"]))


def _opening_from_dict(data: dict[str, Any]) -> Opening:
    return Opening(
        opening_id=str(data["opening_id"]),
        opening_type=str(data["opening_type"]),
        width_mm=float(data["width_mm"]),
        height_mm=float(data["height_mm"]),
        sill_height_mm=float(data["sill_height_mm"]),
        wall_ref=str(data["wall_ref"]),
        position_ratio=float(data["position_ratio"]),
    )


def _wall_from_dict(data: dict[str, Any]) -> Wall:
    openings = tuple(_opening_from_dict(o) for o in data.get("openings", ()))
    return Wall(
        wall_id=str(data["wall_id"]),
        start=_point3d_from_dict(data["start"]),
        end=_point3d_from_dict(data["end"]),
        thickness_mm=float(data["thickness_mm"]),
        wall_type=str(data["wall_type"]),
        openings=openings,
    )


def _room_from_dict(data: dict[str, Any]) -> Room:
    walls = tuple(_wall_from_dict(w) for w in data.get("walls", ()))
    return Room(
        room_id=str(data["room_id"]),
        room_code=str(data.get("room_code", data.get("room_id", ""))),
        room_type=str(data["room_type"]),
        floor_number=int(data["floor_number"]),
        area_sqm=float(data["area_sqm"]),
        walls=walls,
    )


def _floor_from_dict(data: dict[str, Any]) -> Floor:
    rooms = tuple(_room_from_dict(r) for r in data.get("rooms", ()))
    return Floor(
        floor_id=str(data["floor_id"]),
        floor_number=int(data["floor_number"]),
        name=str(data.get("name", "")),
        elevation_mm=float(data.get("elevation_mm", 0.0)),
        rooms=rooms,
    )


def _spatial_ir_from_dict(data: dict[str, Any]) -> SpatialIR:
    floors = tuple(_floor_from_dict(f) for f in data.get("floors", ()))
    return SpatialIR(floors=floors)


def _component_from_dict(data: dict[str, Any]) -> Component:
    return Component(
        component_id=str(data["component_id"]),
        object_type=str(data["object_type"]),
        room_id=str(data["room_id"]),
        source=str(data.get("source", "default")),
        confidence=str(data.get("confidence", "medium")),
        discipline=str(data.get("discipline", "")),
        quantity=int(data.get("quantity", 1)),
        description=str(data.get("description", "")),
        catalog_item_id=data.get("catalog_item_id"),
        unit_price_thb=float(data.get("unit_price_thb", 0.0)),
        installation_method=str(data.get("installation_method", "")),
        notes=str(data.get("notes", "")),
    )


def _component_ir_from_dict(data: dict[str, Any]) -> ComponentIR:
    components = tuple(_component_from_dict(c) for c in data.get("components", ()))
    return ComponentIR(components=components)


def _load_summary_from_dict(data: dict[str, Any]) -> LoadSummary | None:
    if not data:
        return None
    return LoadSummary(
        total_connected_w=float(data.get("total_connected_w", 0)),
        total_demand_w=float(data.get("total_demand_w", 0)),
        total_apparent_va=float(data.get("total_apparent_va", 0)),
        total_ac_btu=float(data.get("total_ac_btu", 0)),
        lighting_load_w=float(data.get("lighting_load_w", 0)),
        power_load_w=float(data.get("power_load_w", 0)),
        hvac_load_w=float(data.get("hvac_load_w", 0)),
        special_load_w=float(data.get("special_load_w", 0)),
    )


def _load_audit_trail_from_dict(data: dict[str, Any]) -> LoadAuditTrail | None:
    if not data:
        return None
    return LoadAuditTrail(
        generated_by=str(data.get("generated_by", "")),
        calculation_method=str(data.get("calculation_method", "")),
        assumptions=tuple(data.get("assumptions", ())),
        warnings=tuple(data.get("warnings", ())),
    )


def _load_ir_from_dict(data: dict[str, Any]) -> LoadIR:
    from app.services.artifacts.cair_schema import Load, Circuit

    loads = tuple(
        Load(
            load_id=str(ld["load_id"]),
            load_type=str(ld["load_type"]),
            room_id=str(ld["room_id"]),
            component_id=str(ld["component_id"]),
            nominal_w=float(ld["nominal_w"]),
            quantity=int(ld.get("quantity", 1)),
            demand_factor=float(ld.get("demand_factor", 1.0)),
            load_category=str(ld.get("load_category", "general")),
        )
        for ld in data.get("loads", ())
    )
    circuits = tuple(
        Circuit(
            circuit_id=str(c["circuit_id"]),
            circuit_number=int(c["circuit_number"]),
            circuit_type=str(c["circuit_type"]),
            voltage_v=float(c.get("voltage_v", 220.0)),
            phases=int(c.get("phases", 1)),
            connected_load_ids=tuple(c.get("connected_load_ids", ())),
            total_demand_w=float(c.get("total_demand_w", 0.0)),
        )
        for c in data.get("circuits", ())
    )
    return LoadIR(
        loads=loads,
        circuits=circuits,
        summary=_load_summary_from_dict(data.get("summary", {})),
        audit_trail=_load_audit_trail_from_dict(data.get("audit_trail", {})),
    )


def _boq_item_from_dict(data: dict[str, Any]) -> BoqItem:
    return BoqItem(
        item_id=str(data["item_id"]),
        section=str(data.get("section", "")),
        description_th=str(data.get("description_th", "")),
        description_en=str(data.get("description_en", "")),
        unit=str(data.get("unit", "ea")),
        quantity=float(data["quantity"]),
        unit_price_thb=float(data["unit_price_thb"]),
        total_price_thb=float(data["total_price_thb"]),
        discipline=str(data.get("discipline", "")),
        notes=str(data.get("notes", "")),
    )


def _boq_ir_from_dict(data: dict[str, Any]) -> BoqIR:
    items = tuple(_boq_item_from_dict(it) for it in data.get("items", ()))
    section_totals = tuple(
        (str(st[0]), float(st[1])) for st in data.get("section_totals", ())
    )
    return BoqIR(
        items=items,
        section_totals=section_totals,
        grand_total_thb=float(data.get("grand_total_thb", 0.0)),
        currency_code=str(data.get("currency_code", "THB")),
    )


_CAIR_BOQ_DISCIPLINE_ALIASES: dict[str, str] = {
    "arch": "architecture",
    "architecture": "architecture",
    "elec": "electrical",
    "electrical": "electrical",
    "plumb": "sanitary",
    "plumbing": "sanitary",
    "sanitary": "sanitary",
    "civil": "civil",
    "structural": "structural",
    "door_window": "door_window",
}
_DOOR_WINDOW_TERMS = ("door", "window", "ประตู", "หน้าต่าง")


def _normalized_cair_boq_discipline(item: BoqItem) -> str:
    """Map legacy CAIR discipline aliases into the current BOQ contract.

    CAIR v1.1 grouped doors and windows under ``arch`` and classified roof
    finishes as structural.  The current document contract owns those rows in
    BOQ-DW and BOQ-ARCH respectively.  This compatibility boundary uses the
    persisted item descriptions; it never creates a new quantity or price.
    """

    discipline = _CAIR_BOQ_DISCIPLINE_ALIASES.get(
        item.discipline.strip().lower(),
        item.discipline.strip().lower(),
    )
    description = f"{item.description_en} {item.description_th}".lower()
    if discipline == "architecture" and any(
        term in description for term in _DOOR_WINDOW_TERMS
    ):
        return "door_window"
    if discipline == "structural" and item.section.strip().lower() == "finishing":
        return "architecture"
    return discipline


def _cair_catalog_price_snapshot(
    cair: CanonicalArtifactIR,
    item: BoqItem,
) -> dict[str, Any]:
    """Preserve immutable CAIR catalog lineage for strict BOQ validation."""

    catalog_hash = cair.catalog_snapshot_hash.strip().lower()
    is_sha256 = len(catalog_hash) == 64 and all(
        character in "0123456789abcdef" for character in catalog_hash
    )
    if not is_sha256:
        return {}
    return {
        "price_source_status": "VERIFIED",
        "unit_price": item.unit_price_thb,
        "currency": cair.currency_code,
        "catalog_snapshot_hash": catalog_hash,
        "source_meta": {
            "status": "VERIFIED",
            "source_type": "cair_catalog_snapshot",
            "captured_date": cair.generated_at,
            "catalog_snapshot_hash": catalog_hash,
        },
    }


def _report_metadata_from_dict(data: dict[str, Any]) -> ReportMetadata | None:
    if not data:
        return None
    return ReportMetadata(
        project_name=str(data.get("project_name", "")),
        document_number=str(data.get("document_number", "")),
        revision=str(data.get("revision", "A")),
        prepared_by=str(data.get("prepared_by", "")),
        reviewed_by=str(data.get("reviewed_by", "")),
        date_issued=str(data.get("date_issued", "")),
    )


def _report_section_from_dict(data: dict[str, Any]) -> ReportSection:
    return ReportSection(
        section_id=str(data["section_id"]),
        title_th=str(data.get("title_th", "")),
        title_en=str(data.get("title_en", "")),
        content_markdown=str(data.get("content_markdown", "")),
        sort_order=int(data.get("sort_order", 0)),
    )


def _compliance_note_from_dict(data: dict[str, Any]) -> ComplianceNote:
    return ComplianceNote(
        regulation_ref=str(data["regulation_ref"]),
        status=str(data["status"]),
        detail=str(data.get("detail", "")),
    )


def _sign_off_data_from_dict(data: dict[str, Any]) -> SignOffData | None:
    if not data:
        return None
    return SignOffData(
        engineer_name=str(data.get("engineer_name", "")),
        engineer_license=str(data.get("engineer_license", "")),
        signed_at=data.get("signed_at"),
    )


def _report_ir_from_dict(data: dict[str, Any]) -> ReportIR:
    sections = tuple(_report_section_from_dict(s) for s in data.get("sections", ()))
    compliance_notes = tuple(
        _compliance_note_from_dict(cn) for cn in data.get("compliance_notes", ())
    )
    return ReportIR(
        sections=sections,
        compliance_notes=compliance_notes,
        sign_off_data=_sign_off_data_from_dict(data.get("sign_off_data", {})),
        metadata=_report_metadata_from_dict(data.get("metadata", {})),
    )


def _revision_chain_from_dict(data: dict[str, Any]) -> RevisionChain:
    return RevisionChain(
        parent_ir_id=data.get("parent_ir_id"),
        revision_index=int(data.get("revision_index", 0)),
        derivation_diff=tuple(data.get("derivation_diff", ())),
    )


def _tolerance_policy_from_dict(data: dict[str, Any]) -> TolerancePolicy:
    return TolerancePolicy(
        geometry_mm=float(data.get("geometry_mm", 1.0)),
        currency_thb=float(data.get("currency_thb", 0.01)),
        area_sqm=float(data.get("area_sqm", 0.01)),
        rounding_policy=str(data.get("rounding_policy", "bankers")),
    )


def _coordinate_system_from_dict(data: dict[str, Any]) -> CoordinateSystem:
    return CoordinateSystem(
        origin_type=str(data.get("origin_type", "building")),
        axis_convention=str(data.get("axis_convention", "right_hand_z_up")),
        units=str(data.get("units", "mm")),
    )


def cair_from_dict(data: dict[str, Any]) -> CanonicalArtifactIR:
    """Hydrate a frozen ``CanonicalArtifactIR`` from a parsed JSON dict.

    Parameters
    ----------
    data : dict[str, Any]
        A dict that mirrors the CAIR schema (e.g. from ``json.loads``).

    Returns
    -------
    CanonicalArtifactIR
        Fully populated frozen dataclass tree.
    """
    return CanonicalArtifactIR(
        ir_version=str(data.get("ir_version", "1.1")),
        generator_version=str(data.get("generator_version", "")),
        seed=int(data.get("seed", 0)),
        generated_at=str(data.get("generated_at", "")),
        brief_hash=str(data.get("brief_hash", "")),
        brief_text=str(data.get("brief_text", "")),
        brief_language=str(data.get("brief_language", "th")),
        coordinate_system=_coordinate_system_from_dict(
            data.get("coordinate_system", {})
        ),
        revision_chain=_revision_chain_from_dict(data.get("revision_chain", {})),
        unresolved_fields=tuple(data.get("unresolved_fields", ())),
        must_ask_questions=tuple(data.get("must_ask_questions", ())),
        tolerance_policy=_tolerance_policy_from_dict(
            data.get("tolerance_policy", {})
        ),
        catalog_snapshot_hash=str(data.get("catalog_snapshot_hash", "")),
        currency_code=str(data.get("currency_code", "THB")),
        spatial_ir=_spatial_ir_from_dict(data.get("spatial_ir", {})),
        component_ir=_component_ir_from_dict(data.get("component_ir", {})),
        load_ir=_load_ir_from_dict(data.get("load_ir", {})),
        boq_ir=_boq_ir_from_dict(data.get("boq_ir", {})),
        report_ir=_report_ir_from_dict(data.get("report_ir", {})),
        engineering_ir=_engineering_ir_from_dict(data.get("engineering_ir", {})),
    )


def _engineering_ir_from_dict(data: dict[str, Any]) -> EngineeringIR:
    return EngineeringIR(
        floor_to_floor_m=float(data.get("floor_to_floor_m", 3.0)),
        ceiling_height_m=float(data.get("ceiling_height_m", 2.7)),
        wall_exterior_mm=int(data.get("wall_exterior_mm", 200)),
        wall_interior_mm=int(data.get("wall_interior_mm", 100)),
        slab_thickness_mm=int(data.get("slab_thickness_mm", 150)),
        beam_size_mm=str(data.get("beam_size_mm", "200x400")),
        column_size_mm=str(data.get("column_size_mm", "200x200")),
        foundation_type=str(data.get("foundation_type", "strip_footing")),
        roof_type=str(data.get("roof_type", "gable_roof")),
        roof_pitch_deg=float(data.get("roof_pitch_deg", 30.0)),
        concrete_grade=str(data.get("concrete_grade", "fc24")),
        steel_grade=str(data.get("steel_grade", "SD40")),
        seismic_zone=int(data.get("seismic_zone", 1)),
        wind_zone=int(data.get("wind_zone", 2)),
        soil_bearing_capacity_kpa=float(data.get("soil_bearing_capacity_kpa", 120.0)),
        design_life_years=int(data.get("design_life_years", 50)),
        building_height_m=float(data.get("building_height_m", 6.0)),
        building_area_sqm=float(data.get("building_area_sqm", 0.0)),
        total_livable_area_sqm=float(data.get("total_livable_area_sqm", 0.0)),
        notes=str(data.get("notes", "")),
    )


# ---------------------------------------------------------------------------
# CAIR -> GeneratorInput translator
# ---------------------------------------------------------------------------


def _derive_room_dimensions(room: Room) -> tuple[float, float, float]:
    """Derive width_m, length_m, and height_mm from room data.

    If the room has wall data, compute bounding extents from wall points.
    Otherwise fall back to sqrt(area) for an approximate square layout.

    Returns
    -------
    tuple[float, float, float]
        (width_m, length_m, height_mm)
    """
    if room.walls:
        xs = [w.start.x for w in room.walls] + [w.end.x for w in room.walls]
        ys = [w.start.y for w in room.walls] + [w.end.y for w in room.walls]
        dx = max(xs) - min(xs) if xs else 0.0
        dy = max(ys) - min(ys) if ys else 0.0
        if dx > 0 and dy > 0:
            width_m = dx / 1000.0
            length_m = dy / 1000.0
        elif dx > 0:
            width_m = dx / 1000.0
            length_m = room.area_sqm / width_m if width_m > 0 else math.sqrt(room.area_sqm)
        elif dy > 0:
            length_m = dy / 1000.0
            width_m = room.area_sqm / length_m if length_m > 0 else math.sqrt(room.area_sqm)
        else:
            approx = math.sqrt(room.area_sqm)
            width_m = approx
            length_m = approx
    else:
        approx = math.sqrt(room.area_sqm)
        width_m = approx
        length_m = approx

    # Height from wall start.z - since walls have z = floor elevation, we use a default room height
    height_mm = 2700.0  # default ceiling height in mm
    return width_m, length_m, height_mm


# ---------------------------------------------------------------------------
# Wire / breaker helpers
# ---------------------------------------------------------------------------

# Wire cross-section selection by current (Thai standard, approximate)
_WIRE_MM2_TABLE: list[tuple[float, float]] = [
    (15.0, 2.5),
    (20.0, 4.0),
    (30.0, 6.0),
    (50.0, 10.0),
    (70.0, 16.0),
    (100.0, 25.0),
]

# Standard MCB ratings in amperes (Thai market)
_STANDARD_MCB_A: list[float] = [10, 15, 16, 20, 25, 32, 40, 50, 63]


def _wire_mm2_for_current(current_a: float) -> float:
    """Look up the minimum wire cross-section for a given current."""
    for threshold, mm2 in _WIRE_MM2_TABLE:
        if current_a <= threshold:
            return mm2
    return 35.0  # >100A


def _standard_breaker_a(current_a: float) -> float:
    """Round up to the next standard MCB rating."""
    for rating in _STANDARD_MCB_A:
        if current_a <= rating:
            return rating
    return 63.0  # max standard


def _circuit_display_id(circuit_number: int) -> str:
    """Human-readable circuit tag for drawings while source UUID stays in source_ref."""
    return f"C-{int(circuit_number):02d}"


def _circuit_description(
    circuit_type: str,
    connected_load_ids: list[str],
    loads_by_id: dict[str, Any],
) -> str:
    """Build a concise panel/SLD label from connected load source rows."""
    type_key = circuit_type.lower().strip()
    source_loads = [loads_by_id[load_id] for load_id in connected_load_ids if load_id in loads_by_id]
    load_types = {
        str(getattr(load, "load_type", "")).replace("_", " ").strip().title()
        for load in source_loads
        if str(getattr(load, "load_type", "")).strip()
    }
    if type_key == "lighting":
        return "Lighting circuits"
    if type_key == "power":
        return "Receptacle outlets"
    if type_key == "ac":
        return "Air-conditioning"
    if type_key == "special":
        if load_types:
            return " / ".join(sorted(load_types)[:3])
        return "Dedicated equipment"
    if load_types:
        return " / ".join(sorted(load_types)[:3])
    return f"{circuit_type.title()} circuit"


def _cair_structural_calculation(
    rooms: list[dict[str, Any]],
    *,
    floor_count: int,
    engineering: EngineeringIR,
) -> dict[str, Any]:
    """Run CAIR room/engineering inputs through the civil calculator authority."""

    # The adapter intentionally delegates formulas to the same calculator used
    # by DesignRun. CAIR has no tank/HVAC/solar structural-load basis, so those
    # supplemental loads remain absent instead of being invented here.
    from app.services.calculators.orchestrator import (
        HouseCalculationResult,
        _calc_civil,
    )

    pass_one = HouseCalculationResult()
    pass_one.sanitary = {}
    pass_one.solar = {"skipped": True}
    pass_one.hvac = {}
    slab_thickness_mm = float(engineering.slab_thickness_mm)
    runtime_spec = {
        "floors": max(floor_count, 1),
        "rooms": deepcopy(rooms),
        "has_water_tank": False,
        "has_solar": False,
        "civil": {
            "slab_thickness_m": slab_thickness_mm / 1000.0,
            "soil_bearing_kpa": float(engineering.soil_bearing_capacity_kpa),
        },
    }
    result: dict[str, Any] = _calc_civil(runtime_spec, pass_one)
    result.update(
        {
            "concrete_grade": engineering.concrete_grade,
            "steel_grade": engineering.steel_grade,
            "slab_thickness_mm": engineering.slab_thickness_mm,
            "beam_size_mm": engineering.beam_size_mm,
            "column_size_mm": engineering.column_size_mm,
        }
    )
    return result


def cair_to_generator_input(cair: CanonicalArtifactIR) -> GeneratorInput:
    """Convert a ``CanonicalArtifactIR`` into a ``GeneratorInput``.

    Parameters
    ----------
    cair : CanonicalArtifactIR
        The canonical intermediate representation to translate.

    Returns
    -------
    GeneratorInput
        Populated input ready for any generator.
    """
    # -- Deterministic IDs --------------------------------------------------
    project_id_str = deterministic_uuid(f"project.{cair.brief_hash}")
    project_id = uuid.UUID(project_id_str)
    spec_id_str = deterministic_uuid(f"spec.{cair.brief_hash}.v1")
    spec_id = uuid.UUID(spec_id_str)
    design_run_id_str = deterministic_uuid(f"run.{cair.seed}")
    design_run_id = uuid.UUID(design_run_id_str)
    export_id = uuid.UUID(
        deterministic_uuid(f"export.{cair.brief_hash}.{cair.seed}.FLR-PLAN-DXF")
    )

    # -- Project metadata ---------------------------------------------------
    if cair.report_ir.metadata is not None:
        project_name = cair.report_ir.metadata.project_name or "SCAFFOLD Project"
        project_code = cair.report_ir.metadata.document_number or "SCAFFOLD-001"
    else:
        project_name = "SCAFFOLD Project"
        project_code = "SCAFFOLD-001"

    # -- Rooms (flat list where each entry is a room tagged with floor info) -
    rooms: list[dict[str, Any]] = []
    for floor in cair.spatial_ir.floors:
        floor_name = floor.name or f"Floor {floor.floor_number}"
        for room in floor.rooms:
            width_m, length_m, height_mm = _derive_room_dimensions(room)
            room_dict: dict[str, Any] = {
                "id": room.room_id,
                "name": room.room_type,
                "width_m": round(width_m, 3),
                "length_m": round(length_m, 3),
                "height_mm": height_mm,
                "area_m2": room.area_sqm,
                "type": room.room_type,
                "room_type": room.room_type,
                "room_id": room.room_id,
                "room_code": room.room_code,
                "area_sqm": room.area_sqm,
                "floor_number": floor.floor_number,
                "floor_id": floor.floor_id,
                "floor_name": floor_name,
                "source_ref": {
                    "source_table": "cair.spatial_ir.rooms",
                    "source_id": str(room.room_id),
                    "source_field": "program/dimensions",
                    "source_status": "derived_preliminary",
                },
            }
            rooms.append(room_dict)

    # -- calc_results -------------------------------------------------------
    # architecture.rooms list (used by DXF / FloorPlanPDF / StructuralCalc)
    arch_rooms: list[dict[str, Any]] = [
        {
            "name": r["name"],
            "type": r["type"],
            "room_type": r["room_type"],
            "width_m": r["width_m"],
            "length_m": r["length_m"],
            "height_mm": r["height_mm"],
            "area_m2": r["area_m2"],
            "floor_number": r["floor_number"],
            "floor_id": r["floor_id"],
        }
        for r in rooms
    ]

    total_area = sum(r.area_sqm for fl in cair.spatial_ir.floors for r in fl.rooms)

    # Electrical loads
    elec_loads: list[dict[str, Any]] = []
    load_connected_w_by_id: dict[str, float] = {}
    load_demand_w_by_id: dict[str, float] = {}
    loads_by_id = {ld.load_id: ld for ld in cair.load_ir.loads}
    for ld in cair.load_ir.loads:
        connected_w = float(ld.nominal_w) * int(ld.quantity)
        demand_w = connected_w * float(ld.demand_factor)
        load_connected_w_by_id[ld.load_id] = connected_w
        load_demand_w_by_id[ld.load_id] = demand_w
        elec_loads.append({
            "load_id": ld.load_id,
            "load_type": ld.load_type,
            "room_id": ld.room_id,
            "component_id": ld.component_id,
            "nominal_w": ld.nominal_w,
            "quantity": ld.quantity,
            "demand_factor": ld.demand_factor,
            "load_category": ld.load_category,
            "connected_w": round(connected_w, 2),
            "demand_w": round(demand_w, 2),
        })

    elec_circuits: list[dict[str, Any]] = []
    for ckt in cair.load_ir.circuits:
        connected_load_ids = list(ckt.connected_load_ids)
        derived_connected_w = sum(
            load_connected_w_by_id.get(load_id, 0.0)
            for load_id in connected_load_ids
        )
        derived_demand_w = sum(
            load_demand_w_by_id.get(load_id, 0.0)
            for load_id in connected_load_ids
        )
        circuit_demand_w = (
            float(ckt.total_demand_w)
            if float(ckt.total_demand_w) > 0
            else derived_demand_w
        )
        circuit_connected_w = (
            derived_connected_w
            if derived_connected_w > 0
            else circuit_demand_w
        )
        current_a = circuit_demand_w / ckt.voltage_v if ckt.voltage_v > 0 else 0.0
        mcb_a = _standard_breaker_a(current_a)
        circuit_display_id = _circuit_display_id(ckt.circuit_number)
        circuit_description = _circuit_description(ckt.circuit_type, connected_load_ids, loads_by_id)
        elec_circuits.append({
            "circuit_id": circuit_display_id,
            "circuit_number": ckt.circuit_number,
            "circuit_type": ckt.circuit_type,
            "voltage_v": ckt.voltage_v,
            "phases": ckt.phases,
            "connected_load_ids": connected_load_ids,
            "connected_load_va": round(circuit_connected_w, 2),
            "load_va": round(circuit_connected_w, 2),
            "total_demand_w": round(circuit_demand_w, 2),
            # Generator-expected fields for SLD / ScheduleGenerator LOAD-SCHEDULE
            "name": circuit_description,
            "description": circuit_description,
            "type": ckt.circuit_type,
            "power_w": round(circuit_demand_w, 2),
            "current_a": round(current_a, 2),
            "wire_mm2": _wire_mm2_for_current(current_a),
            "mcb_a": mcb_a,
            "utilization_pct": round((current_a / mcb_a * 100), 1) if mcb_a > 0 else 0.0,
            "source_ref": {
                "source_status": "verified" if circuit_connected_w > 0 else "needs_source",
                "cair_circuit_id": ckt.circuit_id,
                "load_ids": connected_load_ids,
            },
        })

    # Load summary
    if cair.load_ir.summary is not None:
        total_demand_w = cair.load_ir.summary.total_demand_w
        elec_summary = {
            "total_connected_w": cair.load_ir.summary.total_connected_w,
            "total_demand_w": total_demand_w,
            "total_apparent_va": cair.load_ir.summary.total_apparent_va,
            "total_ac_btu": cair.load_ir.summary.total_ac_btu,
            "lighting_load_w": cair.load_ir.summary.lighting_load_w,
            "power_load_w": cair.load_ir.summary.power_load_w,
            "hvac_load_w": cair.load_ir.summary.hvac_load_w,
            "special_load_w": cair.load_ir.summary.special_load_w,
        }
    else:
        total_demand_w = 0.0
        elec_summary = {}

    # Top-level electrical derived fields (used by SLD and ScheduleGenerator)
    main_current_a = total_demand_w / 220.0  # single-phase assumption
    main_breaker_a = _standard_breaker_a(main_current_a * 1.25)

    # Sanitary fixtures and equipment. CAIR component rows are inventory
    # sources, not a license to invent demand, storage, or pump calculations.
    components_by_discipline = cair.component_ir.by_discipline
    plumb_components = components_by_discipline.get("plumb", [])
    sanitary_profiles = resolve_sanitary_profiles(None)
    wsfu_table = sanitary_profiles["wsfu_fixture_units"]
    dfu_table = sanitary_profiles["dfu_fixture_units"]
    sanitary_rules = deepcopy(MEP_EFFECTIVE_DEFAULTS["sanitary"])
    room_type_by_id = {
        room.room_id: room.room_type.lower()
        for floor in cair.spatial_ir.floors
        for room in floor.rooms
    }
    room_floor_by_id = {
        room.room_id: floor.floor_number
        for floor in cair.spatial_ir.floors
        for room in floor.rooms
    }
    sanitary_fixtures: list[dict[str, Any]] = []
    sanitary_equipment: list[dict[str, Any]] = []

    def _canonical_fixture_type(object_type: str, room_id: str) -> str | None:
        raw = object_type.strip().lower()
        aliases = {
            "water_closet": "water_closet",
            "toilet": "water_closet",
            "wash_basin": "lavatory",
            "lavatory": "lavatory",
            "shower": "shower",
            "bathtub": "bathtub",
            "kitchen_sink": "kitchen_sink",
            "floor_drain": "floor_drain",
            "washing_machine": "washing_machine",
            "dishwasher": "dishwasher",
            "hose_bibb": "hose_bibb",
        }
        if raw == "sink":
            room_type = room_type_by_id.get(room_id, "")
            return "kitchen_sink" if "kitchen" in room_type else "lavatory"
        return aliases.get(raw)

    for comp in plumb_components:
        fixture_type = _canonical_fixture_type(comp.object_type, comp.room_id)
        source_status = (
            "user_provided"
            if comp.source.lower() in {"user", "user_provided", "verified"}
            else "derived_preliminary"
        )
        source_ref = {
            "source_table": "cair.component_ir",
            "source_id": comp.component_id,
            "source_field": "object_type,room_id,quantity",
            "source_status": source_status,
            "component_source": comp.source,
            "catalog_item_id": comp.catalog_item_id,
        }
        if fixture_type is not None:
            if comp.quantity <= 0:
                raise ValueError(
                    f"CAIR sanitary fixture {comp.component_id} has "
                    f"non-positive quantity {comp.quantity}"
                )
            for instance in range(comp.quantity):
                fixture_id = (
                    comp.component_id
                    if comp.quantity == 1
                    else f"{comp.component_id}-{instance + 1:02d}"
                )
                drain_diameter_mm = int(
                    sanitary_rules[
                        "soil_diameter_mm"
                        if fixture_type == "water_closet"
                        else "waste_diameter_mm"
                    ]
                )
                sanitary_fixtures.append(
                    {
                        "fixture_id": fixture_id,
                        "fixture_type": fixture_type,
                        "object_type": comp.object_type,
                        "room_id": comp.room_id,
                        "floor_number": int(room_floor_by_id.get(comp.room_id, 1)),
                        "quantity": 1,
                        "description": comp.description,
                        "wsfu": wsfu_table[fixture_type],
                        "dfu": dfu_table[fixture_type],
                        "drain_diameter_mm": drain_diameter_mm,
                        "supply_diameter_mm": (
                            0
                            if fixture_type == "floor_drain"
                            else int(sanitary_rules["supply_diameter_mm"])
                        ),
                        "vent_diameter_mm": int(
                            sanitary_rules["vent_diameter_mm"]
                        ),
                        "slope_label": sanitary_slope_for_diameter(
                            sanitary_rules,
                            drain_diameter_mm,
                        ),
                        "source_ref": source_ref,
                    }
                )
            continue
        sanitary_equipment.append({
            "component_id": comp.component_id,
            "object_type": comp.object_type,
            "room_id": comp.room_id,
            "quantity": comp.quantity,
            "description": comp.description,
            "catalog_item_id": comp.catalog_item_id,
            "source_ref": source_ref,
        })

    # An explicit CAIR pump row proves equipment inventory only. Pump sizing
    # still needs occupants, head, efficiency, and a demand profile.
    pump_required = any(
        comp.object_type == "water_pump"
        for comp in plumb_components
    )

    fixture_count = len(sanitary_fixtures)
    dfu_total = sum(float(row["dfu"]) for row in sanitary_fixtures)
    wsfu_total = sum(float(row["wsfu"]) for row in sanitary_fixtures)

    # Civil engineering
    eng = cair.engineering_ir
    floor_count = max(len(cair.spatial_ir.floors), 1)
    civil_calculation = _cair_structural_calculation(
        rooms,
        floor_count=floor_count,
        engineering=eng,
    )

    # Solar / EV detection
    has_solar = False
    has_ev = False
    for comp in cair.component_ir.components:
        if comp.discipline == "solar" or "solar" in comp.object_type.lower():
            has_solar = True
        if comp.object_type == "ev_charger":
            has_ev = True

    # Solar data
    solar_data: dict[str, Any] = {}
    if has_solar:
        solar_components = [
            c for c in cair.component_ir.components
            if c.discipline == "solar" or "solar" in c.object_type.lower()
        ]
        panel_count = sum(c.quantity for c in solar_components if "panel" in c.object_type.lower())
        pv_kw = panel_count * 0.4  # approximate 400W per panel
        solar_data = {
            "panel_count": panel_count,
            "pv_kw": round(pv_kw, 2),
        }

    calc_results: dict[str, Any] = {
        "architecture": {
            "rooms": arch_rooms,
            "total_area_sqm": total_area,
            "floors": [
                {
                    "floor_id": f.floor_id,
                    "floor_number": f.floor_number,
                    "name": f.name,
                    "elevation_mm": f.elevation_mm,
                }
                for f in cair.spatial_ir.floors
            ],
        },
        "electrical": {
            "loads": elec_loads,
            "circuits": elec_circuits,
            "summary": elec_summary,
            "has_solar": has_solar,
            "has_ev": has_ev,
            "main_breaker_a": main_breaker_a,
            "main_current_a": round(main_current_a, 2),
            "total_demand_w": total_demand_w,
            "spare_capacity_pct": round((1.0 - main_current_a / main_breaker_a) * 100, 1) if main_breaker_a > 0 else 0.0,
        },
        "sanitary": {
            "fixtures": sanitary_fixtures,
            "equipment": sanitary_equipment,
            "pump_required": pump_required,
            "fixture_count": fixture_count,
            "dfu_total": round(dfu_total, 2),
            "wsfu": {
                "total_wsfu": round(wsfu_total, 2),
                "fixture_count": fixture_count,
                "fixture_profile_id": sanitary_profiles[
                    "wsfu_fixture_resolved_id"
                ],
                "demand_profile_id": sanitary_profiles[
                    "wsfu_demand_resolved_id"
                ],
                "fixture_profile_checksum": sanitary_profiles[
                    "wsfu_fixture_checksum"
                ],
            },
            "route_constraints": {
                **sanitary_rules,
                "soil_slope_label": sanitary_slope_for_diameter(
                    sanitary_rules,
                    int(sanitary_rules["soil_diameter_mm"]),
                ),
                "source_status": "profile_default",
            },
            "source_status": "derived_preliminary",
            "calculation_readiness": {
                "pipe_layout": "ready_preliminary",
                "fixture_schedule": "ready_preliminary",
                "pump_calc": "needs_data",
                "missing_fields": [
                    "occupants",
                    "demand_l_per_person_day",
                    "pump_head_m",
                    "pump_efficiency",
                ],
            },
        },
        "civil": civil_calculation,
        "solar": solar_data,
    }

    # -- BOQ items ----------------------------------------------------------
    boq_items: list[dict[str, Any]] = []
    for item in cair.boq_ir.items:
        quantity_evidence_id = f"cair-boq:{cair.brief_hash}:{item.item_id}"
        boq_items.append({
            "item_id": item.item_id,
            "discipline": _normalized_cair_boq_discipline(item),
            "section": item.section,
            "description": item.description_en,
            "description_th": item.description_th,
            "quantity": item.quantity,
            "unit": item.unit,
            "unit_price_thb": item.unit_price_thb,
            "total_price_thb": item.total_price_thb,
            "notes": item.notes,
            "source_table": "cair.boq_ir.items",
            "source_id": item.item_id,
            "quantity_evidence_id": quantity_evidence_id,
            "quantity_source_status": "verified",
            "price_snapshot": _cair_catalog_price_snapshot(cair, item),
        })

    # -- spec_json ----------------------------------------------------------
    spec_json: dict[str, Any] = {
        "ir_version": cair.ir_version,
        "generator_version": cair.generator_version,
        "seed": cair.seed,
        "generated_at": cair.generated_at,
        "brief_hash": cair.brief_hash,
        "brief_language": cair.brief_language,
        "currency_code": cair.currency_code,
        "catalog_snapshot_hash": cair.catalog_snapshot_hash,
        "tolerance_policy": {
            "geometry_mm": cair.tolerance_policy.geometry_mm,
            "currency_thb": cair.tolerance_policy.currency_thb,
            "area_sqm": cair.tolerance_policy.area_sqm,
            "rounding_policy": cair.tolerance_policy.rounding_policy,
        },
        "engineering": {
            "floor_to_floor_m": eng.floor_to_floor_m,
            "ceiling_height_m": eng.ceiling_height_m,
            "wall_exterior_mm": eng.wall_exterior_mm,
            "wall_interior_mm": eng.wall_interior_mm,
            "concrete_grade": eng.concrete_grade,
            "steel_grade": eng.steel_grade,
            "seismic_zone": eng.seismic_zone,
            "wind_zone": eng.wind_zone,
            "soil_bearing_capacity_kpa": eng.soil_bearing_capacity_kpa,
            "design_life_years": eng.design_life_years,
        },
        "roof": {
            "type": eng.roof_type,
            "slope": eng.roof_pitch_deg,
        },
        "floors": floor_count,
        "rooms": deepcopy(rooms),
        "has_water_tank": False,
        "civil": {
            "slab_thickness_m": float(eng.slab_thickness_mm) / 1000.0,
            "soil_bearing_kpa": float(eng.soil_bearing_capacity_kpa),
        },
        "lod_level": 100,  # default preliminary LOD
    }

    house_ledger = {
        "schema_version": "scaffold.house_source_ledger/1",
        "architecture": {"rooms": rooms},
        "sanitary": calc_results["sanitary"],
    }

    return GeneratorInput(
        project_id=project_id,
        project_name=project_name,
        project_code=project_code,
        design_run_id=design_run_id,
        spec_version=1,
        spec_id=spec_id,
        export_id=export_id,
        rooms=rooms,
        calc_results=calc_results,
        boq_items=boq_items,
        has_solar=has_solar,
        has_ev=has_ev,
        spec_json=spec_json,
        house_ledger=house_ledger,
    )
