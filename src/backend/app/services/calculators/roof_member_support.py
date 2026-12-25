"""Bind the bearing reactions of the drawn roof members to the real Civil V2 column stacks."""

from __future__ import annotations

import math
from typing import Any

from app.services.calculators.roof_draft_design import (
    KEY,
    ROOF_ACTION_CASES,
    RoofTransferError,
    _plane_columns,
    draft_load_transfer,
    read_draft_design,
    source_columns,
)

SAME_COLUMN_MM = 1.0


def _plane_transfers(geometry: dict[str, Any], gravity: dict[str, float] | None) -> list[tuple[str, dict[str, Any]]]:
    """Replay every roof plane. A roof without a complete member path raises RoofTransferError."""
    planes = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    if not planes:
        raise RoofTransferError("No roof plane is stored")
    if "hip_frame_sha256" in geometry:
        from app.services.calculators import hip_roof_frame

        frame = hip_roof_frame.verify(geometry)
        if gravity is not None and gravity != frame["basis"]["gravity_defaults_kn_m2"]:
            raise ValueError("HIP frame gravity differs from the roof load policy")
        transfer = frame.get("load_transfer")
        if transfer is None:
            raise RoofTransferError(frame.get("load_transfer_gap") or "This HIP frame predates the load transfer")
        return [(str(frame["roof_id"]), transfer)]
    basis = geometry.get(KEY)
    if not basis:
        raise RoofTransferError("The roof has no framing draft")
    if basis.get("unresolved"):
        raise RoofTransferError("At least one roof plane has no framing draft")
    columns = source_columns(geometry)
    result = []
    for plane in sorted(planes, key=lambda row: str(row["id"])):
        design = read_draft_design(plane)
        if design is None:
            raise RoofTransferError("At least one roof plane has no framing draft")
        if design["columns"] != _plane_columns(plane["properties"]["solved_geometry"], columns):
            raise ValueError("The roof framing draft stands on other columns")
        replay = draft_load_transfer(plane, gravity)
        if replay is None:
            raise RoofTransferError("At least one roof plane has no framing draft")
        result.append((str(plane["id"]), replay))
    return result


def roof_member_supports(geometry: dict[str, Any], gravity: dict[str, float] | None) -> dict[str, Any]:
    """Return each bearing with its column stack and the total unfactored roof actions."""
    ancillary = geometry.get("ancillary_geometry") or {}
    floors = {str(row["id"]): int(row["floor_number"]) for row in geometry.get("floors") or []}
    source_floor = {str(row["id"]): floors.get(str(row.get("floor_id"))) for row in ancillary.get("columns") or []}
    uppers = [row for row in ancillary.get("columns_v2") or []
              if not (row.get("properties") or {}).get("terrace_curb_stub")]
    by_id = {str(row["id"]): row for row in uppers}
    supports: list[dict[str, Any]] = []
    totals: dict[str, list[float]] = {case: [] for case in ROOF_ACTION_CASES}
    for plane_id, transfer in _plane_transfers(geometry, gravity):
        for case in ROOF_ACTION_CASES:
            totals[case].append(float(transfer["surface_applied_kn"][case]))
        for row in transfer["column_reactions"]:
            identity = str(row["column_id"])
            column = by_id.get(identity)
            if column is None:
                # Draft roofs stand on the source columns. The civil stack must be the same physical column.
                near = [item for item in uppers if item["floor_number"] == source_floor.get(identity)
                        and math.hypot(float(item["x_m"]) * 1000 - row["x_mm"],
                                       float(item["y_m"]) * 1000 - row["y_mm"]) <= SAME_COLUMN_MM]
                if len(near) != 1:
                    raise RoofTransferError(f"Roof bearing {identity} has no column in the civil frame")
                column = near[0]
            supports.append({
                "roof_plane_id": plane_id, "column_id": identity, "stack_id": str(column["stack_id"]),
                "source_carrier_ids": list(row["source_carrier_ids"]), "actions_kn": dict(row["actions_kn"]),
            })
    # Weight of the designed ring beams, tie beams and gable masonry. Older Runs have no such register.
    from app.services.calculators.roof_structure import KEY as STRUCTURE, structure_supports

    for row in structure_supports(ancillary[STRUCTURE]) if ancillary.get(STRUCTURE) else []:
        if row["column_id"] not in by_id:
            raise ValueError("The roof structure belongs to other columns")
        supports.append({**row, "stack_id": str(by_id[row["column_id"]]["stack_id"])})
        for case in ROOF_ACTION_CASES:
            totals[case].append(row["actions_kn"][case])
    return {"supports": supports, "applied_kn": {case: math.fsum(values) for case, values in totals.items()}}


def verify_roof_member_supports(framing: dict[str, Any], geometry: dict[str, Any]) -> None:
    """Replay the roof from its geometry and compare every stored bearing, not only the total."""
    allocation = framing.get("roof_distribution") or {}
    if "supports" not in allocation:
        return
    expected = roof_member_supports(geometry, allocation["gravity_policy_kn_m2"])
    stored = {(row["roof_plane_id"], row["column_id"]): row for row in allocation["supports"]}
    current = {(row["roof_plane_id"], row["column_id"]): row for row in expected["supports"]}
    if stored.keys() != current.keys() or len(stored) != len(allocation["supports"]):
        raise ValueError("The roof bearings belong to another frame")
    for key, row in current.items():
        if (stored[key]["stack_id"] != row["stack_id"]
                or stored[key]["source_carrier_ids"] != row["source_carrier_ids"]
                or any(not math.isclose(stored[key]["actions_kn"][case], row["actions_kn"][case], rel_tol=0, abs_tol=1e-6)
                       for case in ROOF_ACTION_CASES)):
            raise ValueError(f"The roof reaction at column {key[1]} differs from its members")
