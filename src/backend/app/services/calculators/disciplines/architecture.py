"""Architecture quantities and floor lineage."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from .inputs import _room_area, _room_floor


def _calc_architecture(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate all architecture quantities."""
    from app.services.calculators.architecture import (
        circulation_area,
        room_area,
    )

    rooms = spec.get("rooms", [])
    total_nua = 0.0
    room_results: list[dict[str, Any]] = []

    floor_lineage_flags = [
        isinstance(room, dict) and ("floor_number" in room or "floor_level" in room)
        for room in rooms
    ]
    if any(floor_lineage_flags) and not all(floor_lineage_flags):
        raise ValueError("Architecture rooms have mixed floor lineage.")
    has_floor_lineage = all(floor_lineage_flags) and bool(floor_lineage_flags)
    for index, room in enumerate(rooms, start=1):
        w = room.get("width", 0.0)
        length = room.get("length", 0.0)
        area = _room_area(room)
        if area is None:
            area = room_area(w, length)
        total_nua += area
        room_results.append(
            {
                "name": room.get("name", "unknown"),
                "width_m": w,
                "length_m": length,
                "area_m2": round(area, 2),
                "type": room.get("room_type") or room.get("type") or "unknown",
                "room_id": str(room.get("id") or f"room-{index:03d}"),
                "floor_number": _room_floor(room),
                "source_status": str(room.get("source_status") or "calculated"),
            }
        )

    floors = spec.get("floors", 1)
    # Persisted rooms enumerate all floors. Legacy callers may still provide a
    # single-floor template without floor lineage and expect multiplication.
    inventory_scope = "all_floors" if has_floor_lineage else "per_floor_template"
    gfa = total_nua if has_floor_lineage else total_nua * floors
    circ = circulation_area(total_nua)

    from app.services.calculators.wall_datum_source import read_wall_datum_basis

    geometry = spec.get("architecture_geometry")
    wall_basis = read_wall_datum_basis(geometry) if isinstance(geometry, dict) else None
    from app.services.calculators.roof_storey_surface_source import read_storey_roof_surface_basis

    roof_basis = read_storey_roof_surface_basis(geometry) if isinstance(geometry, dict) else None
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions,
        calculate_draft_transfer_demands,
        projected_roof_tributaries,
        read_roof_framing_basis,
    )

    framing_basis = read_roof_framing_basis(geometry) if isinstance(geometry, dict) else None
    gravity_demands = (calculate_draft_gravity_reactions(geometry, framing_basis)
                       if isinstance(geometry, dict) and framing_basis is not None else {})
    transfer_demands = (calculate_draft_transfer_demands(geometry, framing_basis, gravity_demands)
                        if isinstance(geometry, dict) and framing_basis is not None else {})
    from app.services.calculators.roof_drainage_draft import read_eave_hydraulic_evidence

    hydraulic_evidence = read_eave_hydraulic_evidence(geometry) if isinstance(geometry, dict) else None
    from app.services.calculators.roof_design_first import build_design_first_report
    from app.services.calculators.roof_parameter_register import KEY, build_roof_parameter_register

    draft_review = (build_design_first_report(geometry,framing_basis,gravity_demands)
                    if framing_basis is not None else None)
    residential_inputs=spec.get("residential_roof_design_inputs")
    roof_parameters = build_roof_parameter_register(residential_inputs, geometry, draft_review)

    return {
        "rooms": room_results,
        "total_nua_m2": round(total_nua, 2),
        "gfa_m2": round(gfa, 2),
        "circulation_m2": round(circ, 2),
        "usable_m2": round(total_nua - circ, 2),
        "floor_count": floors,
        "room_inventory_scope": inventory_scope,
        **({"wall_datum_basis": wall_basis} if wall_basis is not None else {}),
        **({"roof_storey_surface_basis": roof_basis} if roof_basis is not None else {}),
        **({
            "roof_framing_draft_basis": framing_basis,
            "roof_projected_tributaries": projected_roof_tributaries(geometry, framing_basis),
        } if isinstance(geometry, dict) and framing_basis is not None else {}),
        **({"roof_gravity_analysis": gravity_demands} if gravity_demands else {}),
        **({"roof_design_first_report":draft_review} if draft_review is not None else {}),
        **({"residential_roof_design_inputs":deepcopy(residential_inputs)} if residential_inputs is not None else {}),
        **({KEY: roof_parameters} if roof_parameters is not None else {}),
        **({"roof_transfer_demands": transfer_demands} if transfer_demands else {}),
        **({"roof_hydraulic_evidence": hydraulic_evidence} if hydraulic_evidence is not None else {}),
        "warnings": [row["statement"] for row in framing_basis["roofs"]] if framing_basis is not None else [],
    }
