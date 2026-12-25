"""Draft a plan from frozen faces and explicitly selected outlet geometry."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from shapely.geometry import LineString, Polygon

from app.services.generators.geometry_loader import validate_frozen_roof_geometry
from app.services.generators.roof_drainage_model import (
    HYDRAULICS_SCHEMA,
    SCHEMA,
    roof_hydraulic_evidence,
    validate_roof_drainage_hydraulics,
    validate_roof_drainage_layout,
)

KEY = "roof_drainage_draft_basis"
DRAFT_SCHEMA = "scaffold.roof_eave_drainage_draft/1"


def _draft_inputs(value: Any) -> tuple[Any, dict[str, Any] | None]:
    if not isinstance(value, dict):
        raise ValueError("Expected roof drainage declaration")
    if "schema" not in value:
        return value, None
    if value.get("schema") != DRAFT_SCHEMA or set(value) != {"schema", "outlets", "hydraulics"}:
        raise ValueError("Invalid roof drainage draft schema or fields")
    hydraulics = value["hydraulics"]
    if not isinstance(hydraulics, dict) or not hydraulics.keys() <= {
        "rainfall_intensity_mm_h", "runoff_coeff", "basis_ref", "outlet_capacities", "conveyance",
    }:
        raise ValueError("Invalid roof drainage hydraulic draft fields")
    return value["outlets"], hydraulics


def propose_eave_drainage(
    plane: dict[str, Any], outlets: Mapping[str, tuple[Any, ...]],
) -> dict[str, Any]:
    """Derive draft gutters and flow lines from outlet XY, diameter and optional gutter offset in mm."""
    properties = plane["properties"]
    if "drainage_layout" in properties or "drainage_hydraulics" in properties:
        raise ValueError("Existing roof drainage source cannot be replaced")
    solved = validate_frozen_roof_geometry(properties["solved_geometry"], plane["vertices"])
    faces = solved["faces"]
    if set(outlets) != {str(face["id"]) for face in faces}:
        raise ValueError("One selected outlet per roof face is required")
    identity = str(plane["id"])
    draft: dict[str, Any] = {
        "schema": SCHEMA, "units": "mm", "roof_plane_id": identity,
        "roof_geometry_sha256": solved["geometry_sha256"], "source_status": "derived_preliminary",
        "source_ref": {"source_id": identity, "source_path": "properties.drainage_layout"},
        "gutters": [], "outlets": [], "flow_paths": [],
    }
    for face in faces:
        face_id = str(face["id"])
        shape = Polygon([point[:2] for point in face["vertices_mm"]])
        edges = [[point[:2] for point in edge] for edge in solved["eaves"]
                 if shape.boundary.buffer(1e-6).covers(LineString([point[:2] for point in edge]))]
        if len(edges) != 1:
            raise ValueError(f"Face {face_id} needs exactly one source eave for this draft method")
        outlet, diameter, *rest = outlets[face_id]
        gutter_id, outlet_id = f"G-{face_id}", f"DP-{face_id}"
        if len(rest) == 2:
            from app.services.calculators.roof_draft_drainage import GUTTER_OFFSET, HIP_RULE, hip_span

            if rest != [GUTTER_OFFSET, HIP_RULE]:
                raise ValueError("Unknown hip gutter end treatment")
            start, end, _ = hip_span(solved, face)
            edges = [[start[:2], end[:2]]]
            rest.pop()
        if len(rest) > 1 or (rest and (type(rest[0]) not in (int, float) or rest[0] <= 0)):
            raise ValueError("Expected one positive eave offset in mm")
        offset = rest[0] if rest else 0
        line = [[value + offset * fall for value, fall in zip(point, face["fall_direction_xy"], strict=True)]
                for point in edges[0]] if offset else edges[0]
        draft["gutters"].append({"id": gutter_id, "points_mm": line,
                                 **({"eave_offset_mm": offset} if offset else {})})
        draft["outlets"].append({"id": outlet_id, "gutter_id": gutter_id,
                                 "position_mm": list(outlet), "diameter_mm": diameter})
        centre = shape.centroid
        draft["flow_paths"].append({"id": f"FLOW-{face_id}", "roof_face_id": face_id,
                                    "gutter_id": gutter_id, "outlet_id": outlet_id,
                                    "points_mm": [[centre.x, centre.y], list(outlet)]})
    validate_roof_drainage_layout({**plane, "properties": {**properties, "drainage_layout": draft}})
    return deepcopy(draft)


def _ordered_boundary(ancillary: dict[str, Any], identity: str) -> list[dict[str, Any]]:
    return sorted(
        (row for row in ancillary["roof_plane_boundary_vertices"] if row["roof_plane_id"] == identity),
        key=lambda row: row["vertex_order"],
    )


def _with_plan_vertices(roof: dict[str, Any], boundary: list[dict[str, Any]]) -> dict[str, Any]:
    return {**roof, "vertices": [[row["x_m"] * 1000, row["y_m"] * 1000] for row in boundary]}


def freeze_eave_drainage(snapshot: dict[str, Any], declaration: dict[str, Any]) -> dict[str, Any]:
    """Bind selected outlets to the actual editable roof IDs and frozen boundary rows."""
    if KEY in snapshot or not isinstance(declaration, dict) or not declaration:
        raise ValueError("NEEDS_ENGINEER_INPUT: invalid or already frozen roof drainage draft")
    result = deepcopy(snapshot)
    ancillary = result["ancillary_geometry"]
    roofs = {row["id"]: row for row in ancillary["roof_planes"]}
    if declaration.keys() - roofs.keys():
        raise ValueError("NEEDS_ENGINEER_INPUT: drainage refers to an unknown roof plane")
    for identity, selection in declaration.items():
        roof = roofs[identity]
        if (roof.get("design_run_id") is not None or roof.get("source") != "ai"
                or roof.get("status") != "preliminary"):
            raise ValueError("NEEDS_ENGINEER_INPUT: protected roof drainage source")
        boundary = _ordered_boundary(ancillary, identity)
        plane = _with_plan_vertices(roof, boundary)
        try:
            validate_frozen_roof_geometry(
                roof["properties"]["solved_geometry"],
                [[row[axis]*1000 for axis in ("x_m", "y_m", "z_m")] for row in boundary],
            )
            outlets, hydraulics = _draft_inputs(selection)
            roof["properties"]["drainage_layout"] = propose_eave_drainage(plane, outlets)
            if hydraulics is not None:
                layout = validate_roof_drainage_layout(plane)
                if layout is None:
                    raise ValueError("Draft layout was not validated")
                roof["properties"]["drainage_hydraulics"] = {
                    **deepcopy(hydraulics), "schema": HYDRAULICS_SCHEMA, "roof_plane_id": identity,
                    "roof_geometry_sha256": layout.roof_geometry_sha256, "layout_sha256": layout.layout_sha256,
                }
                validate_roof_drainage_hydraulics(plane, layout)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"NEEDS_ENGINEER_INPUT: roof drainage draft {identity}: {exc}") from exc
    result[KEY] = deepcopy(declaration)
    return result


def without_verified_eave_drainage(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Verify and remove only this later derivation for upstream source replay."""
    from app.services.calculators.roof_draft_design import without_verified_draft_design

    if "hip_frame_sha256" in snapshot:
        from app.services.calculators import hip_roof_frame

        hip_roof_frame.verify(snapshot)
        snapshot = deepcopy(snapshot)
        del snapshot["hip_frame_sha256"]
        snapshot.pop(hip_roof_frame.WIND_KEY, None)
        del snapshot["ancillary_geometry"]["roof_planes"][0]["properties"]["structure_layout"]
    snapshot = without_verified_draft_design(snapshot)
    from app.services.calculators.roof_draft_drainage import HIP_RULE, is_hip_declaration

    declarations = snapshot.get(KEY)
    hip_outlets = isinstance(declarations, dict) and any(
        isinstance(row, (list, tuple)) and len(row) == 4 and row[-1] == HIP_RULE
        for data in declarations.values() if isinstance(data, dict) and isinstance(data.get("outlets"), dict)
        for row in data["outlets"].values()
    )
    if "hip_drainage_rule" in snapshot or hip_outlets:

        roof, = snapshot["ancillary_geometry"]["roof_planes"]
        if (snapshot.get("hip_drainage_rule") != HIP_RULE
                or not isinstance(declarations, dict)
                or declarations.keys() != {roof["id"]} or not is_hip_declaration(roof, declarations[roof["id"]])):
            raise ValueError("HIP gutter design differs from source faces or falls")
        snapshot = {key: value for key, value in snapshot.items() if key != "hip_drainage_rule"}
    if KEY not in snapshot:
        return snapshot
    source = deepcopy(snapshot)
    declaration = source.pop(KEY)
    if not isinstance(declaration, dict):
        raise ValueError("Invalid frozen roof drainage declaration")
    for roof in source["ancillary_geometry"]["roof_planes"]:
        if roof["id"] in declaration:
            roof["properties"].pop("drainage_layout", None)
            _, hydraulics = _draft_inputs(declaration[roof["id"]])
            if hydraulics is not None:
                roof["properties"].pop("drainage_hydraulics", None)
    if freeze_eave_drainage(source, declaration) != snapshot:
        raise ValueError("Frozen roof drainage layout differs from its source")
    return source

def read_eave_hydraulic_evidence(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    """Recompute hydraulic evidence for the frozen eave drainage declaration."""
    if KEY not in snapshot:
        return None
    without_verified_eave_drainage(snapshot)
    evidence = {}
    ancillary = snapshot["ancillary_geometry"]
    for roof in ancillary["roof_planes"]:
        identity = roof["id"]
        if identity not in snapshot[KEY]:
            continue
        plane = _with_plan_vertices(roof, _ordered_boundary(ancillary, identity))
        layout = validate_roof_drainage_layout(plane)
        report = validate_roof_drainage_hydraulics(plane, layout)
        evidence[identity] = (
            {**roof_hydraulic_evidence(report),
             "roof_geometry_sha256": report.roof_geometry_sha256,
             "layout_sha256": report.layout_sha256}
            if report is not None else
            {"scope": "declared_connected_hydraulics", "missing": {"hydraulics": [identity]},
             "shortfalls": {}, "passes": False}
        )
    return evidence
