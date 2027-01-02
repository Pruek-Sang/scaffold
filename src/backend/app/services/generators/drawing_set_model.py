"""Canonical renderer-neutral handoff for architectural and MEP drawings.

The existing ``DXFCompositionInput`` remains the geometry transport used by
Canvas/PDF/DXF.  This module adds the missing contract boundary: canonical
serialization, semantic hashing, source mapping, and fail-closed validation
before any renderer is allowed to create bytes.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields, is_dataclass
from decimal import Decimal
from typing import Any, Iterable, Sequence

from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
    required_generator_lineage,
)
from app.services.generators.stair_presentation import StairSurfaceError, validate_stair_surfaces
from app.services.generators.roof_drainage_model import (
    validate_roof_drainage_hydraulics,
    validate_roof_drainage_layout,
)
from app.services.generators.roof_structure_model import (
    SOURCE_PATH as ROOF_STRUCTURE_SOURCE_PATH,
    validate_roof_structure_layout,
)
from app.services.generators.roof_bearing_model import (
    KEY as ROOF_BEARING_KEY,
    SOURCE_PATH as ROOF_BEARING_SOURCE_PATH,
    validate_roof_bearings,
)
from app.services.calculators.floor_plate_source import (
    FloorPlateSourceError, read_floor_plate_region_mm, validate_floor_plate_sources,
)
from shapely.geometry import Polygon as ShapePolygon


SCHEMA = "scaffold.drawing_set_model/1"
VALIDATION_SCHEMA = "scaffold.drawing_set_validation/1"
SOURCE_MAP_SCHEMA = "scaffold.drawing_set_source_map/1"
STRUCTURAL_V2_SOURCE_COLLECTIONS = (
    ("footings", "civil_v2_footing", "id"),
    ("columns", "civil_v2_ground_column", "column_id"),
    ("beams", "civil_v2_beam", "beam_id"),
    ("ring_beams", "roof_ring_beam", "beam_id"),
)


class DrawingSetModelError(ValueError):
    """Raised when source drawing geometry is unsafe to render."""


@dataclass(frozen=True)
class DrawingSetIssue:
    code: str
    severity: str
    source_path: str
    message: str
    entity_id: str | None = None


@dataclass(frozen=True)
class DrawingSetValidationReport:
    schema: str
    status: str
    errors: tuple[DrawingSetIssue, ...]
    warnings: tuple[DrawingSetIssue, ...]
    counts: dict[str, int]

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "status": self.status,
            "errors": [asdict(issue) for issue in self.errors],
            "warnings": [asdict(issue) for issue in self.warnings],
            "counts": dict(self.counts),
        }


@dataclass(frozen=True)
class DrawingSetModel:
    schema: str
    lineage: dict[str, str]
    source_status: str
    composition: dict[str, Any]
    source_map: dict[str, Any]
    validation: DrawingSetValidationReport
    model_hash: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "lineage": dict(self.lineage),
            "source_status": self.source_status,
            "composition": self.composition,
            "source_map": self.source_map,
            "validation": self.validation.to_payload(),
            "model_hash": self.model_hash,
        }


def build_drawing_set_model(
    input_data: GeneratorInput,
    *,
    floors_override: Sequence[DXFFloorInput] | None = None,
) -> DrawingSetModel:
    """Build and validate the one-run drawing handoff consumed by renderers.

    ``floors_override`` exists only for the legacy deterministic room-layout
    compatibility path.  It is labelled ``derived_preliminary`` and cannot be
    upgraded to verified source evidence.
    """

    lineage = required_generator_lineage(input_data)
    # Export lineage is proof metadata, not semantic drawing input: include it
    # when this model is emitted for an export while keeping direct validation
    # callers backward compatible.
    if input_data.export_id is not None:
        lineage["export_id"] = str(input_data.export_id)
    composition = input_data.dxf_composition
    using_legacy_fallback = composition is None
    if composition is None:
        if not floors_override:
            raise DrawingSetModelError(
                "DrawingSetModel requires DXF composition or deterministic source floors"
            )
        composition = DXFCompositionInput(
            building_id=input_data.project_id,
            profile="legacy_deterministic_layout",
            floor_count=len(floors_override),
            stair_shaft=None,
            riser_zones=[],
            source_status="derived_preliminary",
            floors=list(floors_override),
        )

    electrical_provenance = _electrical_snapshot_provenance(input_data, composition)
    issues, counts = _validate_composition(input_data, composition)
    _validate_floor_plate_snapshot(input_data, composition, issues)
    if using_legacy_fallback:
        issues.append(
            DrawingSetIssue(
                code="legacy_deterministic_layout",
                severity="warning",
                source_path="GeneratorInput.rooms",
                message=(
                    "Drawing geometry was deterministically derived from room inputs; "
                    "persisted atomic geometry is required for verified status."
                ),
            )
        )

    errors = tuple(issue for issue in issues if issue.severity == "error")
    warnings = tuple(issue for issue in issues if issue.severity == "warning")
    report = DrawingSetValidationReport(
        schema=VALIDATION_SCHEMA,
        status=("FAIL" if errors else "PASS_WITH_WARNINGS" if warnings else "PASS"),
        errors=errors,
        warnings=warnings,
        counts=counts,
    )
    if errors:
        summary = "; ".join(
            (
                f"{issue.code} at {issue.source_path}: {issue.message}"
                + (f" [entity_id={issue.entity_id}]" if issue.entity_id else "")
            )
            for issue in errors[:8]
        )
        raise DrawingSetModelError(f"DrawingSetModel validation failed: {summary}")

    composition_payload = _canonical_composition_payload(composition)
    structural_v2 = _structural_v2_source(input_data)
    if structural_v2 is not None:
        composition_payload["structural_v2"] = structural_v2
    if electrical_provenance is not None:
        composition_payload["electrical_snapshot_provenance"] = electrical_provenance
        if any(_has_placement_links(row) for row in composition_payload["devices"]):
            composition_payload["placement_identity_schema"] = _PLACEMENT_IDENTITY_SCHEMA
    source_status = _composition_source_status(composition)
    source_map = _build_source_map(composition_payload, lineage)
    model_hash = drawing_set_semantic_hash(
        schema=SCHEMA,
        source_status=source_status,
        composition=composition_payload,
    )
    return DrawingSetModel(
        schema=SCHEMA,
        lineage=lineage,
        source_status=source_status,
        composition=composition_payload,
        source_map=source_map,
        validation=report,
        model_hash=model_hash,
    )


def _roof_ring_sources(ancillary: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Use the same designed, millimetre-based members as the section cuts."""
    rows = []
    seen: set[str] = set()
    for ring in (ancillary.get("roof_structure_v2") or {}).get("ring_beams") or ():
        code = str(ring.get("code") or "").strip()
        # ring.beam_id, when present, refers to the floor beam below the ring.
        if not code or code in seen:
            raise ValueError("Missing or duplicate roof ring beam code")
        seen.add(code)
        x1, y1 = map(float, ring["start_mm"])
        x2, y2 = map(float, ring["end_mm"])
        width, depth = (float(ring["design"][key]) for key in ("width_mm", "depth_mm"))
        top = float(ring["top_mm"])
        if (not all(math.isfinite(v) for v in (x1, y1, x2, y2, width, depth, top))
                or width <= 0 or depth <= 0 or (x1, y1) == (x2, y2)):
            raise ValueError(f"Invalid roof ring beam geometry for {code}")
        rows.append({
            "beam_id": f"roof_structure_v2:{code}", "code": code,
            "start_x_mm": x1, "start_y_mm": y1, "end_x_mm": x2, "end_y_mm": y2,
            "width_mm": width, "depth_mm": depth, "top_z_mm": top,
        })
    return rows


def _pile_centres(row: Mapping[str, Any]) -> dict[str, Any]:
    """Carry only recorded pile positions, using C4's cap-relative coordinate frame."""
    offsets = row.get("pile_coordinates_local_m")
    if not offsets:
        return {}
    code = row["footing_code"]
    size = row.get("pile_diameter_mm")
    if (row.get("foundation_type") != "pile_cap" or row.get("pile_count") != len(offsets)
            or isinstance(size, bool) or not isinstance(size, (float, int)) or not math.isfinite(size) or size <= 0):
        raise ValueError(f"Inconsistent pile register for {code}")
    width, length = float(row["width_m"]), float(row["length_m"])
    cx, cy = float(row["x_m"]) + width / 2, float(row["y_m"]) + length / 2
    centres = []
    seen: set[tuple[float, float]] = set()
    for index, (dx, dy) in enumerate(offsets, 1):
        if (not all(isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v) for v in (dx, dy))
                or (dx, dy) in seen or abs(dx) + size / 2000 > width / 2 + 1e-9
                or abs(dy) + size / 2000 > length / 2 + 1e-9):
            raise ValueError(f"Invalid pile offset for {code}-{index}")
        seen.add((dx, dy))
        centres.append({"id": f"{code}-{index}", "x_mm": (cx + dx) * 1000, "y_mm": (cy + dy) * 1000})
    return {"pile_size_mm": size, "pile_centres": centres}


def _structural_v2_source(input_data: GeneratorInput) -> dict[str, Any] | None:
    """Project frozen Civil V2 framing into the drawing model's millimetre basis."""
    from app.services.calculators.civil_v2.rebar_takeoff import rc_detail_pages

    geometry = input_data.spec_json.get("architecture_geometry") or {}
    ancillary = geometry.get("ancillary_geometry") or {}
    if not ancillary.get("foundations_v2") or not ancillary.get("columns_v2"):
        return None
    columns = ancillary["columns_v2"]
    ground = min(int(row["floor_number"]) for row in columns)

    def convert(row: Mapping[str, Any], keys: Sequence[str]) -> dict[str, float]:
        return {f"{key}_mm": 1000.0 * float(row[f"{key}_m"]) for key in keys}

    civil = ((input_data.calc_results or {}).get("civil") or {}).get("civil_v2") or {}
    pages = rc_detail_pages(civil)
    if pages:
        issued = {(r["id"], r["beam_code"], r["floor_number"]) for r in ancillary.get("beams_v2", ())}
        designs = {(r["beam_id"], r["beam_code"], r["floor_number"]) for r in civil["beam_designs"]}
        if issued != designs:
            raise ValueError("Beam detail and frozen framing identity mismatch")
    rings = _roof_ring_sources(ancillary)
    return {
        **({"ring_beams": rings} if rings else {}),
        **({"rc_details": pages} if pages else {}),
        "coordinate_basis": "frozen_architecture_model",
        "ground_floor": ground,
        "footings": [
            {
                "id": str(row["footing_code"]),
                "long_axis": row.get("long_axis"),
                "foundation_type": str(row.get("foundation_type") or "isolated"),
                **convert(row, ("x", "y", "width", "length", "depth", "center_x", "center_y")),
                **_pile_centres(row),
                **(convert(row, ("top_z",)) if row.get("top_z_m") is not None else {}),
            }
            for row in ancillary["foundations_v2"]
        ],
        "columns": [
            {
                "column_id": str(row["id"]),
                "floor_number": int(row["floor_number"]),
                "label": str(row.get("column_label") or ""),
                "grid_ref": str(row.get("properties", {}).get("grid_ref") or ""),
                **convert(row, ("x", "y", "section_width", "section_depth")),
            }
            for row in columns
        ],
        "beams": [
            {
                "beam_id": str(row["id"]),
                "code": str(row["beam_code"]),
                "floor_number": int(row["floor_number"]),
                **convert(row, ("start_x", "start_y", "end_x", "end_y", "width")),
                **convert(row, [key for key in ("depth", "top_z") if row.get(f"{key}_m") is not None]),
            }
            for row in ancillary.get("beams_v2", ())
        ],
        "grids": [
            {"axis": str(row["axis_direction"]), "label": str(row["axis_label"]), **convert(row, ("position",))}
            for row in ancillary.get("structural_grids_v2", ())
        ],
    }


_PLACEMENT_IDENTITY_SCHEMA = "scaffold.drawing_placement_links/1"


def _has_placement_links(device: Mapping[str, Any]) -> bool:
    props = device.get("properties") or {}
    return ("door_clear_control_paths" in props
            or props.get("schema") == "scaffold.service_panel_placement/1")


def _bind_placement_links(raw: Mapping[str, Any], semantic: dict[str, Any]) -> None:
    """Validate run-scoped references, then key the physical copy by equipment identity."""
    if raw["placement_identity_schema"] != _PLACEMENT_IDENTITY_SCHEMA:
        raise DrawingSetModelError("Unknown placement identity schema")
    run = uuid.UUID(raw["electrical_snapshot_provenance"]["design_run_id"])
    lights: dict[str, str] = {}
    for row in raw["devices"]:
        if row.get("device_type") != "light" or not row.get("room_id"):
            continue
        props = row.get("properties") or {}
        circuit, room = row.get("circuit_id"), row["room_id"]
        index = props.get("device_index")
        key = f"{circuit}:{room}:light:{index}"
        if row.get("id") == str(uuid.uuid5(uuid.NAMESPACE_URL, f"scaffold:{run}:{key}")):
            if row["id"] in lights:
                raise DrawingSetModelError("Duplicate controlled light ID")
            lights[row["id"]] = key
    for original, copy in zip(raw["devices"], semantic["devices"], strict=True):
        if not _has_placement_links(original):
            continue
        props = original["properties"]
        if props.get("schema") == "scaffold.service_panel_placement/1":
            panel = props.get("panel_id")
            source = original.get("source_ref") or {}
            expected = str(uuid.uuid5(run, f"service-panel:{panel}"))
            if (not panel or original.get("device_type") != "distribution_panel"
                    or original.get("label") != panel or original.get("id") != expected
                    or source.get("source_table") != "bim.electrical_device_placements"
                    or source.get("source_id") != expected):
                raise DrawingSetModelError("Invalid service panel run binding")
            copy["id"] = f"service-panel:{panel}"
        if "door_clear_control_paths" in props:
            ids, keys = props.get("controlled_device_ids"), props.get("controlled_device_keys")
            paths = props["door_clear_control_paths"]
            if (original.get("device_type") != "switch" or not isinstance(paths, dict)
                    or not isinstance(ids, list) or not isinstance(keys, list) or not ids
                    or not all(isinstance(item, str) and item in lights for item in ids)
                    or len(set(ids)) != len(ids) or keys != [lights[item] for item in ids]
                    or not set(paths).issubset(ids)):
                raise DrawingSetModelError("Invalid light control path binding")
            copy["properties"]["door_clear_control_paths"] = {
                lights[target]: vertices for target, vertices in paths.items()
            }


def drawing_set_semantic_hash(
    *,
    schema: Any,
    source_status: Any,
    composition: Any,
) -> str:
    """Hash drawing meaning while keeping run lineage independently auditable."""

    bound_electrical = _validate_electrical_snapshot_binding(composition)
    semantic_composition = _drawing_semantic_value(composition)
    if isinstance(semantic_composition, dict):
        if "placement_identity_schema" in semantic_composition:
            if not bound_electrical:
                raise DrawingSetModelError("Placement links require an electrical snapshot")
            _bind_placement_links(composition, semantic_composition)
        civil = semantic_composition.get("structural_v2")
        if isinstance(civil, dict):
            for key, identity in (("columns", "column_id"), ("beams", "beam_id")):
                for row in civil[key]:
                    row.pop(identity, None)
        if bound_electrical:
            # Raw model/proof bytes retain the validated snapshot binding;
            # only the physical semantic copy omits its run-bound digest.
            semantic_composition.pop("electrical_snapshot_provenance")
            for device in semantic_composition["devices"]:
                lineage = device.get("properties", {}).get("lineage")
                if lineage is not None:
                    lineage.pop("design_basis_hash")
        if semantic_composition.get("columns") == []:
            semantic_composition.pop("columns")
        roof = semantic_composition.get("roof")
        planes = roof.get("planes") if isinstance(roof, dict) else None
        if isinstance(planes, list):
            for plane in planes:
                if isinstance(plane, dict) and plane.get("floor_id") is None:
                    # Unknown legacy ownership has no new physical meaning.
                    # Keep explicit null in the model, not in its semantic hash.
                    plane.pop("floor_id", None)
        floors = semantic_composition.get("floors")
        if isinstance(floors, list):
            for floor in floors:
                if isinstance(floor, dict) and floor.get("floor_plate_source") is None:
                    floor.pop("floor_plate_source", None)
                elif isinstance(floor, dict) and isinstance(floor.get("floor_plate_source"), dict):
                    profile = floor["floor_plate_source"]
                    if profile.get("schema") == "scaffold.floor_plate/1":
                        # Published proofs retain these run-bound provenance
                        # digests;physical meaning is hashed from the body below.
                        profile.pop("profile_sha256", None)
                        profile.pop("source_geometry_sha256", None)
    semantic_payload = {
        "schema": schema,
        "source_status": source_status,
        "composition": semantic_composition,
    }
    return hashlib.sha256(
        json.dumps(
            semantic_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _electrical_snapshot_provenance(
    source: GeneratorInput, composition: DXFCompositionInput,
) -> dict[str, Any] | None:
    """Only validated, run-bound floor/electrical sources may opt in."""
    if (not any(floor.floor_plate_source is not None for floor in composition.floors)
            or not any("lineage" in device.properties for device in composition.devices)
            or not _has_calculation_authority(source, "electrical")):
        return None
    from app.services.mep_design_basis import hash_mep_design_basis
    from app.services.calculators.electrical_document import verify_electrical_evidence_manifest

    basis = source.mep_design_basis
    digest = basis.get("design_basis_hash")
    if digest != hash_mep_design_basis(basis):
        raise DrawingSetModelError("electrical_snapshot_provenance: own basis hash mismatch")
    electrical = source.calc_results["electrical"]
    manifest = electrical["calculation_evidence_manifest"]
    if manifest.get("design_basis_hash") != digest or verify_electrical_evidence_manifest(manifest):
        raise DrawingSetModelError("electrical_snapshot_provenance: calculator evidence binding mismatch")
    spatial = basis.get("electrical_spatial_source")
    floors = spatial.get("floors") if isinstance(spatial, dict) else None
    expected = {str(floor.floor_id): floor.floor_plate_source for floor in composition.floors}
    if (not isinstance(floors, list) or len(floors) != len(expected)
            or {str(row.get("id")): row.get("floor_plate_source") for row in floors if isinstance(row, dict)} != expected):
        raise DrawingSetModelError("electrical_snapshot_provenance: frozen floor proof binding mismatch")
    return {"schema": "scaffold.drawing_electrical_snapshot/1", "design_basis_hash": digest,
            "design_run_id": str(source.design_run_id),
            "device_count": sum("lineage" in device.properties for device in composition.devices)}


def _validate_electrical_snapshot_binding(composition: Any) -> bool:
    """Keep marker-free archives unchanged; reject damaged new bindings."""
    if not isinstance(composition, Mapping) or "electrical_snapshot_provenance" not in composition:
        return False
    proof = composition["electrical_snapshot_provenance"]
    if (not isinstance(proof, Mapping)
            or set(proof) != {"schema", "design_basis_hash", "design_run_id", "device_count"}
            or proof["schema"] != "scaffold.drawing_electrical_snapshot/1"
            or not _sha256_text(proof["design_basis_hash"])
            or not isinstance(proof["design_run_id"], str)
            or type(proof["device_count"]) is not int or proof["device_count"] <= 0):
        raise DrawingSetModelError("electrical_snapshot_provenance: invalid binding schema")
    try:
        if str(uuid.UUID(proof["design_run_id"])) != proof["design_run_id"]:
            raise ValueError("Noncanonical run ID")
    except ValueError as error:
        raise DrawingSetModelError("electrical_snapshot_provenance: invalid run ID") from error
    floors, devices = composition.get("floors"), composition.get("devices")
    if not isinstance(floors, list) or not isinstance(devices, list) or not floors:
        raise DrawingSetModelError("electrical_snapshot_provenance: missing source inventory")
    if any(not isinstance(floor, Mapping) or not isinstance(floor.get("floor_plate_source"), Mapping)
           or floor["floor_plate_source"].get("design_run_id") != proof["design_run_id"] for floor in floors):
        raise DrawingSetModelError("electrical_snapshot_provenance: foreign floor run")
    count = 0
    for device in devices:
        properties = device.get("properties") if isinstance(device, Mapping) else None
        if not isinstance(properties, Mapping) or "lineage" not in properties:
            continue
        lineage = properties["lineage"]
        if (not isinstance(lineage, Mapping)
                or set(lineage) != {"design_basis_hash", "source_model_hash", "requires_engineer_signoff", "engineer_signoff_status"}
                or lineage["design_basis_hash"] != proof["design_basis_hash"]
                or not _sha256_text(lineage["source_model_hash"])
                or properties.get("source_model_hash") != lineage["source_model_hash"]
                or type(lineage["requires_engineer_signoff"]) is not bool
                or not isinstance(lineage["engineer_signoff_status"], str) or not lineage["engineer_signoff_status"].strip()):
            raise DrawingSetModelError(f"electrical_snapshot_provenance: invalid device lineage {device.get('id')}")
        count += 1
    if count != proof["device_count"]:
        raise DrawingSetModelError("electrical_snapshot_provenance: device inventory mismatch")
    return True


def _sha256_text(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(character in "0123456789abcdef" for character in value)


_RUN_SCOPED_DRAWING_KEYS = {
    "audit_tag",
    "created_at",
    "design_run_id",
    "export_id",
    "generated_at",
    "source_geometry_design_run_id",
    "updated_at",
}
_RUN_SCOPED_SOURCE_REF_KEYS = {
    *_RUN_SCOPED_DRAWING_KEYS,
    "source_id",
    "source_ids",
}


def _drawing_semantic_value(
    value: Any,
    *,
    inside_source_ref: bool = False,
) -> Any:
    """Canonicalize hash material without deleting audit data from the model."""

    if isinstance(value, dict):
        has_semantic_entity_id = any(
            value.get(key)
            for key in ("circuit_id", "topology_device_id", "fixture_id")
        )
        has_semantic_route_id = bool(value.get("source_route_id"))
        has_semantic_control_keys = bool(value.get("controlled_device_keys"))
        result: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            if key in _RUN_SCOPED_DRAWING_KEYS:
                continue
            if inside_source_ref and key in _RUN_SCOPED_SOURCE_REF_KEYS:
                continue
            if key == "id" and has_semantic_entity_id:
                continue
            if key == "plumbing_fixture_id" and value.get("fixture_id"):
                continue
            if key == "route_id" and has_semantic_route_id:
                continue
            if key == "controlled_device_ids" and has_semantic_control_keys:
                continue
            result[key] = _drawing_semantic_value(
                item,
                inside_source_ref=(
                    inside_source_ref
                    or key in {"source_ref", "calculation_source_ref"}
                ),
            )
        return result
    if isinstance(value, (list, tuple)):
        return [
            _drawing_semantic_value(item, inside_source_ref=inside_source_ref)
            for item in value
        ]
    return value


def _validate_composition(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
) -> tuple[list[DrawingSetIssue], dict[str, int]]:
    issues: list[DrawingSetIssue] = []
    floors = sorted(composition.floors, key=lambda floor: floor.floor_number)
    counts = {
        "floors": len(floors),
        "rooms": sum(len(floor.rooms) for floor in floors),
        "walls": sum(len(floor.wall_segments) for floor in floors),
        "openings": sum(len(floor.openings) for floor in floors),
        "devices": len(composition.devices),
        "fixtures": len(composition.fixtures),
        "routes": len(composition.routes),
        "roof_planes": len(composition.roof.planes) if composition.roof else 0,
        "footings": len(composition.footings.footings) if composition.footings else 0,
        "section_lines": len(composition.section_lines),
        "stair_shafts": len(composition.stair_sources),
    }
    if composition.floor_count != len(floors):
        issues.append(
            _error(
                "floor_count_mismatch",
                "dxf_composition.floor_count",
                f"declares {composition.floor_count} floors but carries {len(floors)}",
            )
        )
    if not floors:
        issues.append(
            _error(
                "missing_floors",
                "dxf_composition.floors",
                "at least one source floor is required",
            )
        )
        return issues, counts

    floor_numbers = [floor.floor_number for floor in floors]
    if floor_numbers != list(range(1, len(floors) + 1)):
        issues.append(
            _error(
                "non_contiguous_floors",
                "dxf_composition.floors",
                f"floor numbers must be contiguous from 1; got {floor_numbers}",
            )
        )
    if len({str(floor.floor_id) for floor in floors}) != len(floors):
        issues.append(
            _error(
                "duplicate_floor_id",
                "dxf_composition.floors",
                "floor IDs must be unique",
            )
        )

    all_room_ids: set[str] = set()
    all_wall_ids: set[str] = set()
    floor_room_ids: dict[int, set[str]] = {}
    floor_room_boundaries: dict[int, dict[str, list[tuple[float, float]]]] = {}
    floor_wall_ids: dict[int, set[str]] = {}
    for floor_index, floor in enumerate(floors):
        floor_path = f"dxf_composition.floors[{floor_index}]"
        room_ids, wall_ids = _validate_floor(floor, floor_path, issues)
        duplicate_rooms = all_room_ids & room_ids
        duplicate_walls = all_wall_ids & wall_ids
        if duplicate_rooms:
            issues.append(
                _error(
                    "duplicate_room_id",
                    f"{floor_path}.rooms",
                    f"room IDs must be globally unique: {sorted(duplicate_rooms)}",
                )
            )
        if duplicate_walls:
            issues.append(
                _error(
                    "duplicate_wall_id",
                    f"{floor_path}.wall_segments",
                    f"wall IDs must be globally unique: {sorted(duplicate_walls)}",
                )
            )
        all_room_ids.update(room_ids)
        all_wall_ids.update(wall_ids)
        floor_room_ids[floor.floor_number] = room_ids
        room_boundaries: dict[str, list[tuple[float, float]]] = {}
        for room in floor.rooms:
            room_id = _text(_value(room, "id"))
            if not room_id:
                continue
            try:
                boundary = _room_points(room)
            except DrawingSetModelError:
                continue
            if abs(_polygon_area(boundary)) > 1.0:
                room_boundaries[room_id] = boundary
        floor_room_boundaries[floor.floor_number] = room_boundaries
        floor_wall_ids[floor.floor_number] = wall_ids

    valid_floor_numbers = set(floor_numbers)
    _validate_devices(composition, valid_floor_numbers, issues)
    fixture_ids = _validate_fixtures(
        composition,
        valid_floor_numbers,
        floor_room_ids,
        floor_room_boundaries,
        issues,
    )
    _validate_routes(
        composition,
        valid_floor_numbers,
        fixture_ids,
        issues,
    )
    _validate_mep_parity(input_data, composition, issues, counts)
    _validate_site_roof_and_footings(composition, all_wall_ids, issues)
    _validate_section_lines(composition, issues)
    _validate_stair_shafts(input_data, composition, issues)
    from app.services.generators.ceiling_finish_model import validate_ceiling_finishes

    validate_ceiling_finishes(composition.floors, spec_id=input_data.spec_id, spec_json=input_data.spec_json)
    return issues, counts


def _stair_sort_key(row: dict[str, Any]) -> tuple[float, float, str, float, float, str]:
    # Validation accepts numeric transport strings; sort by value without changing source bytes.
    return (float(row["bottom_floor_number"]), float(row["top_floor_number"]), _text(row["shaft_label"]),
            float(row["x_mm"]), float(row["y_mm"]), _text(row["id"]))


def _validate_floor_plate_snapshot(
    input_data: GeneratorInput, composition: DXFCompositionInput, issues: list[DrawingSetIssue],
) -> None:
    claimed = [floor for floor in composition.floors if floor.floor_plate_source is not None]
    if not claimed:
        return
    path = "dxf_composition.floors[*].floor_plate_source"
    architecture = input_data.spec_json.get("architecture_geometry")
    if not isinstance(architecture, dict):
        issues.append(_error("floor_plate_snapshot_missing", path, "Claimed floor plates require their frozen architecture snapshot"))
        return
    try:
        expected = validate_floor_plate_sources(architecture)
    except FloorPlateSourceError as error:
        issues.append(_error("floor_plate_snapshot_mismatch", path, str(error)))
        return
    if expected is None:
        issues.append(_error("floor_plate_snapshot_missing", path, "Frozen architecture does not claim floor profiles"))
        return
    for key, value in (("project_id", input_data.project_id), ("spec_id", input_data.spec_id),
                       ("design_run_id", input_data.design_run_id)):
        if architecture.get(key) != str(value):
            issues.append(_error("floor_plate_snapshot_mismatch", path, f"Frozen floor {key} differs from drawing lineage"))
            return
    expected_by_id = {str(row["floor_id"]): row for row in expected}
    if {str(floor.floor_id) for floor in composition.floors} != set(expected_by_id):
        issues.append(_error("floor_plate_snapshot_mismatch", path, "Drawing floor inventory differs from frozen snapshot"))
        return
    original_floors = {str(row["id"]): row for row in architecture["floors"]}
    for floor in composition.floors:
        owner = original_floors[str(floor.floor_id)]
        if (floor.floor_plate_source != expected_by_id[str(floor.floor_id)]
                or floor.floor_number != owner["floor_number"]
                or isinstance(floor.level_z_mm, bool) or not math.isclose(floor.level_z_mm, float(owner["level_z_m"])*1000, rel_tol=0, abs_tol=1e-6)
                or isinstance(floor.slab_thickness_mm, bool) or floor.slab_thickness_mm is None
                or not math.isclose(floor.slab_thickness_mm, float(owner["slab_thickness_m"])*1000, rel_tol=0, abs_tol=1e-6)):
            issues.append(_error("floor_plate_snapshot_mismatch", path,
                "Drawing profile/level/thickness differs from frozen source", str(floor.floor_id)))


def _validate_stair_shafts(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
    issues: list[DrawingSetIssue],
) -> None:
    stairs = composition.stair_sources
    if composition.stair_shafts and composition.stair_shaft is not None:
        if _jsonable(composition.stair_shaft) not in [_jsonable(row) for row in stairs]:
            issues.append(_error("stair_legacy_mismatch", "dxf_composition.stair_shaft",
                                 "legacy stair must match one complete plural source, not a different design"))
    floors = {floor.floor_number: floor for floor in composition.floors}
    seen: set[str] = set()
    for index, row in enumerate(stairs):
        path = f"dxf_composition.stair_shafts[{index}]"
        if not isinstance(row, dict):
            issues.append(_error("invalid_stair_source", path, "stair source must be a mapping"))
            continue
        stair_id = _text(row.get("id"))
        if not stair_id or stair_id in seen:
            issues.append(_error("duplicate_stair_id" if stair_id else "missing_stair_id",
                                 path, "stair requires a unique source ID", stair_id))
        seen.add(stair_id)
        if not _text(row.get("shaft_label")):
            issues.append(_error("missing_stair_label", path, "source shaft label is required", stair_id))
        ref = _source_ref(row)
        if ref.get("source_table") != "bim.stair_shafts" or _text(ref.get("source_id")) != stair_id:
            issues.append(_error("stair_source_identity_mismatch", path,
                                 "stair must reference its actual bim.stair_shafts row", stair_id))
        if ref.get("source_spec_id") is not None and str(ref["source_spec_id"]) != str(input_data.spec_id):
            issues.append(_error("stair_source_spec_mismatch", path,
                                 "stair references a different selected spec", stair_id))
        raw_dimensions = [row.get(key) for key in ("x_mm", "y_mm", "width_mm", "length_mm")]
        dimensions = [_optional_number(value) for value in raw_dimensions]
        if (any(isinstance(value, bool) for value in raw_dimensions)
                or any(value is None for value in dimensions)
                or any(value is not None and value <= 0 for value in dimensions[2:])):
            issues.append(_error("invalid_stair_geometry", path,
                                 "x/y must be finite mm; width/length must be finite positive mm", stair_id))
            continue
        raw_levels = [row.get(key) for key in ("bottom_floor_number", "top_floor_number")]
        levels = [_optional_number(value) for value in raw_levels]
        if (any(isinstance(value, bool) for value in raw_levels)
                or any(value is None or not value.is_integer() for value in levels)):
            issues.append(_error("invalid_stair_floor_range", path,
                                 "bottom/top floor numbers must be integral source floors", stair_id))
            continue
        bottom_value, top_value = levels
        assert bottom_value is not None and top_value is not None
        bottom, top = int(bottom_value), int(top_value)
        if top <= bottom or any(number not in floors for number in range(bottom, top + 1)):
            issues.append(_error("invalid_stair_floor_range", path,
                                 "stair must connect existing contiguous floors from bottom to top", stair_id))
            continue
        if _text(row.get("floor_id")) != str(floors[bottom].floor_id):
            issues.append(_error("stair_floor_identity_mismatch", path,
                                 "floor_id must be the actual bottom-floor ID", stair_id))
        x, y, width, length = dimensions
        assert x is not None and y is not None and width is not None and length is not None
        corners = [(x, y), (x + width, y), (x + width, y + length), (x, y + length)]
        for number in range(bottom, top + 1):
            footprint = _points(floors[number].footprint)
            if floors[number].floor_plate_source is None and footprint and not _stair_footprint_fits(corners, footprint):
                issues.append(_error("stair_outside_floor_footprint", path,
                                     f"shaft footprint extends outside served floor {number}", stair_id))
        try:
            surface_source = validate_stair_surfaces(
                row, bottom_level_mm=floors[bottom].level_z_mm,
                top_level_mm=floors[top].level_z_mm,
            )
        except StairSurfaceError as exc:
            issues.append(_error("invalid_stair_surface_source", f"{path}.properties.stair_geometry",
                                 str(exc), stair_id))
            continue
        for number in range(bottom, top+1):
            if floors[number].floor_plate_source is not None:
                _validate_floor_plate_stair_support(input_data, floors[number], stair_id,
                    surface_source, top, path, issues)
        # Valid surfaces still do not prove access, slab cuts, or headroom.
        issues.append(DrawingSetIssue(
            code="stair_coordination_source_gap" if surface_source else "stair_flight_source_gap",
            severity="warning", source_path=f"{path}.properties",
            message=("Stair surfaces and slab landing/opening support are validated; access, section, guard/finish and headroom still require coordination."
                     if surface_source and all(floors[number].floor_plate_source is not None for number in range(bottom, top+1)) else
                     "Stair surfaces are validated; access, slab void, section, guard/finish and headroom remain unresolved."
                     if surface_source else
                     "Shaft source is preserved; flights, landings, treads and headroom are not yet validated or rendered."),
            entity_id=stair_id,
        ))


def _validate_floor_plate_stair_support(
    input_data: GeneratorInput, floor: DXFFloorInput, stair_id: str,
    surfaces: Mapping[str, Any] | None, top: int, path: str, issues: list[DrawingSetIssue],
) -> None:
    """Physical slab support excludes the stair well;it is not a building envelope."""
    profile = floor.floor_plate_source
    assert profile is not None
    for field, expected in (("project_id", input_data.project_id), ("spec_id", input_data.spec_id),
                            ("design_run_id", input_data.design_run_id)):
        if profile.get(field) != str(expected):
            issues.append(_error("floor_plate_stair_lineage_mismatch", path,
                f"Floor {floor.floor_number} plate {field} differs from drawing source", stair_id))
            return
    try:
        region = read_floor_plate_region_mm(profile, floor_id=str(floor.floor_id), floor_number=floor.floor_number)
    except FloorPlateSourceError as error:
        issues.append(_error("floor_plate_stair_source_invalid", path, str(error), stair_id))
        return
    if surfaces is None:
        issues.append(_error("floor_plate_stair_surface_missing", path,
            "Claimed slab support requires actual stair surfaces", stair_id))
        return
    raw_refs = profile.get("source_stair_refs")
    refs = [ref for ref in raw_refs if isinstance(ref, dict) and ref.get("shaft_id") == stair_id] if isinstance(raw_refs, list) else []
    landings = [landing for landing in surfaces["landings"]
                if abs(float(landing["level_mm"])-floor.level_z_mm) <= 1e-6]
    landing_ids = [landing["id"] for landing in landings]
    claimed_landings = refs[0].get("landing_ids") if len(refs) == 1 else None
    if (len(refs) != 1 or refs[0].get("geometry_sha256") != surfaces["geometry_sha256"]
            or refs[0].get("upper_void_applied") is not (floor.floor_number == top)
            or not isinstance(claimed_landings, list) or not all(isinstance(value, str) for value in claimed_landings)
            or sorted(claimed_landings) != sorted(landing_ids)):
        issues.append(_error("floor_plate_stair_reference_mismatch", path,
            f"Floor {floor.floor_number} slab support differs from source stair/landing inventory", stair_id))
        return
    if not landings or any(ShapePolygon([point[:2] for point in landing["vertices_mm"]]).difference(region).area > 1e-6
                           for landing in landings):
        issues.append(_error("floor_plate_stair_landing_unsupported", path,
            f"Floor {floor.floor_number} plate does not support its actual access landing", stair_id))
    if floor.floor_number == top and region.intersection(ShapePolygon(
            [point[:2] for point in surfaces["upper_void_vertices_mm"]])).area > 1e-6:
        issues.append(_error("floor_plate_stair_void_filled", path,
            f"Floor {floor.floor_number} plate fills its sourced upper stair opening", stair_id))


def _stair_footprint_fits(
    corners: list[tuple[float, float]], footprint: list[tuple[float, float]],
) -> bool:
    if any(not _point_in_polygon_or_boundary(point, footprint) for point in corners):
        return False
    min_x, min_y = corners[0]
    max_x, max_y = corners[2]
    # All four corners can fit while a concave facade notch cuts the shaft.
    if any(min_x < x < max_x and min_y < y < max_y for x, y in footprint):
        return False

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    for a, b in zip(corners, [*corners[1:], corners[0]], strict=True):
        for c, d in zip(footprint, [*footprint[1:], footprint[0]], strict=True):
            if cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0:
                return False
    return True


def _validate_floor(
    floor: DXFFloorInput,
    floor_path: str,
    issues: list[DrawingSetIssue],
) -> tuple[set[str], set[str]]:
    if not floor.rooms:
        issues.append(
            _error(
                "floor_has_no_rooms",
                f"{floor_path}.rooms",
                "a floor plan requires at least one room",
            )
        )
    footprint = _points(floor.footprint)
    if footprint and (len(footprint) < 3 or abs(_polygon_area(footprint)) <= 1.0):
        issues.append(
            _error(
                "invalid_floor_footprint",
                f"{floor_path}.footprint",
                "footprint must contain a non-degenerate polygon",
            )
        )

    room_ids: set[str] = set()
    for room_index, room in enumerate(floor.rooms):
        room_path = f"{floor_path}.rooms[{room_index}]"
        room_id = _text(_value(room, "id"))
        room_status = _entity_source_status(room, "preliminary")
        if not room_id:
            issues.append(
                _source_issue(
                    "missing_room_id",
                    room_path,
                    "room requires a stable global ID for cross-artifact tracing",
                    room_status,
                )
            )
        elif room_id in room_ids:
            issues.append(
                _error("duplicate_room_id", room_path, "room ID is duplicated", room_id)
            )
        else:
            room_ids.add(room_id)
        if not _text(_value(room, "name")):
            issues.append(
                _error("missing_room_name", room_path, "room name is required", room_id)
            )
        try:
            boundary = _room_points(room)
        except DrawingSetModelError as exc:
            issues.append(_error("invalid_room_geometry", room_path, str(exc), room_id))
            continue
        if abs(_polygon_area(boundary)) <= 1.0:
            issues.append(
                _error(
                    "degenerate_room_boundary",
                    room_path,
                    "room boundary has zero area",
                    room_id,
                )
            )
            continue
        if footprint and any(
            not _point_in_polygon_or_boundary(point, footprint) for point in boundary
        ):
            issues.append(
                _error(
                    "room_outside_floor_footprint",
                    room_path,
                    "room boundary extends outside the floor footprint",
                    room_id,
                )
            )
        stated_area = _optional_number(
            _value(room, "area_m2", _value(room, "area_sqm"))
        )
        actual_area_m2 = abs(_polygon_area(boundary)) / 1_000_000.0
        if stated_area is not None and stated_area > 0:
            tolerance = max(0.1, stated_area * 0.02)
            if not math.isclose(stated_area, actual_area_m2, abs_tol=tolerance):
                issues.append(
                    _source_issue(
                        "room_area_mismatch",
                        room_path,
                        (
                            f"stated area {stated_area:g} m2 does not reconcile with "
                            f"boundary area {actual_area_m2:.3f} m2"
                        ),
                        room_status,
                        room_id,
                    )
                )

    wall_ids: set[str] = set()
    wall_lengths: dict[str, float | None] = {}
    for wall_index, wall in enumerate(floor.wall_segments):
        wall_path = f"{floor_path}.wall_segments[{wall_index}]"
        wall_id = _text(_value(wall, "id"))
        wall_status = _entity_source_status(wall, "preliminary")
        if not wall_id:
            issues.append(
                _source_issue(
                    "missing_wall_id",
                    wall_path,
                    "wall requires a stable global ID",
                    wall_status,
                )
            )
            continue
        if wall_id in wall_ids:
            issues.append(_error("duplicate_wall_id", wall_path, "wall ID is duplicated", wall_id))
        wall_ids.add(wall_id)
        start_x = _optional_number(_value(wall, "start_x_mm"))
        start_y = _optional_number(_value(wall, "start_y_mm"))
        end_x = _optional_number(_value(wall, "end_x_mm"))
        end_y = _optional_number(_value(wall, "end_y_mm"))
        if start_x is None or start_y is None or end_x is None or end_y is None:
            wall_lengths[wall_id] = None
            issues.append(
                _source_issue(
                    "missing_wall_geometry",
                    wall_path,
                    "wall endpoints are required for opening and intersection validation",
                    wall_status,
                    wall_id,
                )
            )
            continue
        wall_length = math.hypot(end_x - start_x, end_y - start_y)
        wall_lengths[wall_id] = wall_length
        if wall_length <= 1.0:
            issues.append(_error("degenerate_wall", wall_path, "wall length must be positive", wall_id))
        thickness = _optional_number(_value(wall, "thickness_mm"))
        height = _optional_number(_value(wall, "height_mm"))
        if thickness is not None and thickness <= 0:
            issues.append(_error("invalid_wall_thickness", wall_path, "wall thickness must be positive", wall_id))
        if height is not None and height <= 0:
            issues.append(_error("invalid_wall_height", wall_path, "wall height must be positive", wall_id))

    opening_ids: set[str] = set()
    for opening_index, opening in enumerate(floor.openings):
        opening_path = f"{floor_path}.openings[{opening_index}]"
        opening_id = _text(_value(opening, "id"))
        opening_status = _entity_source_status(opening, "preliminary")
        if not opening_id:
            issues.append(
                _source_issue(
                    "missing_opening_id",
                    opening_path,
                    "opening requires a stable global ID",
                    opening_status,
                )
            )
        elif opening_id in opening_ids:
            issues.append(_error("duplicate_opening_id", opening_path, "opening ID is duplicated", opening_id))
        else:
            opening_ids.add(opening_id)
        host_id = _text(
            _value(
                opening,
                "host_wall_segment_id",
                _value(opening, "wall_segment_id"),
            )
        )
        if not host_id or host_id not in wall_ids:
            issues.append(
                _error(
                    "opening_without_host_wall",
                    opening_path,
                    "opening must reference a wall on the same floor",
                    opening_id,
                )
            )
            continue
        width = _optional_number(_value(opening, "width_mm"))
        position = _optional_number(_value(opening, "position_along_wall_mm"))
        if width is None or width <= 0:
            issues.append(_error("invalid_opening_width", opening_path, "opening width must be positive", opening_id))
            continue
        if position is None or position < 0:
            issues.append(_error("invalid_opening_position", opening_path, "opening position must be non-negative", opening_id))
            continue
        host_length = wall_lengths.get(host_id)
        if host_length is None:
            issues.append(
                _source_issue(
                    "opening_fit_unverifiable",
                    opening_path,
                    "host wall geometry is missing, so opening fit cannot be verified",
                    opening_status,
                    opening_id,
                )
            )
        elif position + width > host_length + 1.0:
            issues.append(
                _error(
                    "opening_exceeds_host_wall",
                    opening_path,
                    f"opening ends at {position + width:g} mm on a {host_length:g} mm wall",
                    opening_id,
                )
            )
    return room_ids, wall_ids


def _validate_devices(
    composition: DXFCompositionInput,
    floor_numbers: set[int],
    issues: list[DrawingSetIssue],
) -> None:
    seen: set[str] = set()
    for index, device in enumerate(composition.devices):
        path = f"dxf_composition.devices[{index}]"
        entity_id = str(device.id)
        if entity_id in seen:
            issues.append(_error("duplicate_device_id", path, "device ID is duplicated", entity_id))
        seen.add(entity_id)
        if not _finite(device.x_mm, device.y_mm):
            issues.append(_error("invalid_device_coordinate", path, "device coordinates must be finite", entity_id))
        if device.floor_number is not None and device.floor_number not in floor_numbers:
            issues.append(_error("device_floor_missing", path, "device references a missing floor", entity_id))


def _validate_fixtures(
    composition: DXFCompositionInput,
    floor_numbers: set[int],
    room_ids_by_floor: dict[int, set[str]],
    room_boundaries_by_floor: dict[
        int, dict[str, list[tuple[float, float]]]
    ],
    issues: list[DrawingSetIssue],
) -> set[str]:
    persisted_ids: set[str] = set()
    fixture_ids: set[str] = set()
    for index, fixture in enumerate(composition.fixtures):
        path = f"dxf_composition.fixtures[{index}]"
        entity_id = str(fixture.id)
        semantic_id = str(fixture.fixture_id or entity_id)
        if entity_id in persisted_ids:
            issues.append(_error("duplicate_fixture_id", path, "fixture ID is duplicated", entity_id))
        persisted_ids.add(entity_id)
        if semantic_id in fixture_ids:
            issues.append(
                _error(
                    "duplicate_fixture_semantic_id",
                    path,
                    "fixture semantic ID is duplicated",
                    semantic_id,
                )
            )
        fixture_ids.add(semantic_id)
        if not _finite(fixture.x_mm, fixture.y_mm):
            issues.append(_error("invalid_fixture_coordinate", path, "fixture coordinates must be finite", entity_id))
        if fixture.floor_number is not None and fixture.floor_number not in floor_numbers:
            issues.append(_error("fixture_floor_missing", path, "fixture references a missing floor", entity_id))
        status = _status_class(fixture.source_status)
        floor_rooms = room_ids_by_floor.get(fixture.floor_number or -1, set())
        if not fixture.room_id or fixture.room_id not in floor_rooms:
            issues.append(
                _source_issue(
                    "orphan_fixture",
                    path,
                    "fixture must reference a room on its floor",
                    status,
                    entity_id,
                )
            )
            continue
        room_boundary = room_boundaries_by_floor.get(
            fixture.floor_number or -1, {}
        ).get(fixture.room_id)
        if room_boundary is not None and not _point_in_polygon_or_boundary(
            (float(fixture.x_mm), float(fixture.y_mm)), room_boundary
        ):
            issues.append(
                _error(
                    "fixture_outside_room",
                    path,
                    "fixture coordinate must lie inside its referenced room boundary",
                    entity_id,
                )
            )
    return fixture_ids


def _validate_mep_parity(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
    issues: list[DrawingSetIssue],
    counts: dict[str, int],
) -> None:
    electrical_rows = _discipline_rows(input_data, "electrical", "circuits")
    if electrical_rows and _has_calculation_authority(input_data, "electrical"):
        from app.services.generators.electrical_models import build_electrical_models

        try:
            topology, _schedule = build_electrical_models(input_data)
        except ValueError as exc:
            issues.append(
                _error(
                    "electrical_model_invalid",
                    "GeneratorInput.calc_results.electrical",
                    str(exc),
                )
            )
        else:
            topology_payload = topology.to_payload()
            topology_hash = str(topology_payload["model_hash"])
            # Independently compare calculated counts with physical instances.
            # Circuit-ID set parity alone admits one pump cloned into every
            # served room, even when the calculation and BOQ count only one.
            primary_types = {"pump": "pump", "motor": "motor", "heater": "water_heater",
                             "water_heater": "water_heater", "ac": "air_conditioner",
                             "air_conditioner": "air_conditioner", "ev": "ev_charger",
                             "ev_charger": "ev_charger", "ventilation_fan": "ventilation_fan"}
            for index, raw in enumerate(electrical_rows, 1):
                kind = primary_types.get(str(raw.get("load_type") or raw.get("type") or "").lower())
                if kind is None:
                    continue
                reference = raw.get("source_ref")
                reference = reference if isinstance(reference, dict) else {}
                quantity = raw.get("quantity", reference.get("quantity"))
                if quantity is None:
                    continue
                circuit_id = str(raw.get("circuit_id") or f"C-{index:02d}")
                try:
                    numeric = float(quantity)
                except (ValueError, TypeError):
                    numeric = math.nan
                if isinstance(quantity, bool) or not math.isfinite(numeric) or numeric < 1 or not numeric.is_integer():
                    issues.append(_error("electrical_dedicated_quantity_invalid",
                                         f"calc_results.electrical.circuits[{index - 1}].quantity",
                                         f"{circuit_id} requires a positive whole equipment count"))
                    continue
                expected = int(numeric)
                source_quantity = reference.get("quantity", expected)
                try:
                    source_numeric = float(source_quantity)
                except (ValueError, TypeError):
                    source_numeric = math.nan
                if isinstance(source_quantity, bool) or not math.isfinite(source_numeric) or source_numeric != numeric:
                    issues.append(_error("electrical_quantity_source_conflict",
                                         f"calc_results.electrical.circuits[{index - 1}].source_ref.quantity",
                                         f"{circuit_id} calculation quantity disagrees with its source reference"))
                actual = sum(str(device.circuit_id) == circuit_id and device.device_type == kind
                             for device in composition.devices)
                if actual != expected:
                    issues.append(_error("electrical_dedicated_quantity_mismatch", "dxf_composition.devices",
                                         f"{circuit_id} {kind} expected={expected} actual={actual}"))
            expected_ids = {circuit.circuit_id for circuit in topology.circuits}
            actual_ids = {
                str(device.circuit_id)
                for device in composition.devices
                if device.circuit_id
            }
            counts["expected_electrical_circuits"] = len(expected_ids)
            counts["mapped_electrical_circuits"] = len(actual_ids)
            _validate_exact_semantic_ids(
                expected_ids,
                actual_ids,
                code="electrical_circuit_parity",
                source_path="dxf_composition.devices",
                label="electrical circuit",
                issues=issues,
            )
            expected_topology_devices = {
                device.device_id: device.semantic_type
                for device in topology.devices
                if device.device_id.startswith("PV-")
            }
            actual_topology_devices = {
                str(device.topology_device_id): str(device.semantic_type or "")
                for device in composition.devices
                if device.topology_device_id
            }
            counts["expected_electrical_topology_devices"] = len(
                expected_topology_devices
            )
            counts["mapped_electrical_topology_devices"] = len(
                actual_topology_devices
            )
            _validate_exact_semantic_ids(
                set(expected_topology_devices),
                set(actual_topology_devices),
                code="electrical_topology_device_parity",
                source_path="dxf_composition.devices",
                label="electrical topology device",
                issues=issues,
            )
            for topology_device_id in sorted(
                set(expected_topology_devices) & set(actual_topology_devices)
            ):
                if (
                    actual_topology_devices[topology_device_id]
                    != expected_topology_devices[topology_device_id]
                ):
                    issues.append(
                        _error(
                            "electrical_topology_semantic_mismatch",
                            "dxf_composition.devices",
                            "topology semantic type differs from the shared model",
                            topology_device_id,
                        )
                    )
            expected_panel = (input_data.calc_results.get("electrical") or {}).get("service_panel_placement")
            service_panels = [device for device in composition.devices if device.device_type == "distribution_panel"]
            panel_count = int(isinstance(expected_panel, dict))
            if len(service_panels) != panel_count:
                issues.append(_error(
                    "electrical_service_panel_count_mismatch", "dxf_composition.devices",
                    f"saved service panels={panel_count}, drawn={len(service_panels)}",
                ))
            for index, device in enumerate(composition.devices):
                path = f"dxf_composition.devices[{index}]"
                if device.device_type == "distribution_panel":
                    if (not isinstance(expected_panel, dict)
                            or expected_panel.get("schema") != "scaffold.service_panel_placement/1"
                            or device.circuit_id is not None or device.topology_device_id is not None
                            or device.floor_number != 1 or device.label != topology.panel_id
                            or device.room_id != expected_panel.get("room_id")
                            or not device.host_wall_segment_id
                            or device.host_wall_segment_id != expected_panel.get("host_wall_segment_id")):
                        issues.append(_error("electrical_service_panel_source_mismatch", path,
                                             "service panel differs from saved ground-floor owner", str(device.id)))
                    continue
                if device.topology_device_id:
                    if device.circuit_id:
                        issues.append(
                            _error(
                                "electrical_topology_device_has_circuit",
                                path,
                                "non-circuit topology devices must not invent circuit IDs",
                                device.topology_device_id,
                            )
                        )
                    if not device.semantic_type:
                        issues.append(
                            _error(
                                "electrical_topology_semantic_missing",
                                path,
                                "topology devices require a renderer-neutral semantic type",
                                device.topology_device_id,
                            )
                        )
                    if (
                        str(device.source_ref.get("source_model_hash") or "")
                        != topology_hash
                    ):
                        issues.append(
                            _error(
                                "electrical_model_hash_mismatch",
                                path,
                                "topology device does not reference the current model hash",
                                device.topology_device_id,
                            )
                        )
                    continue
                if not device.circuit_id:
                    issues.append(
                        _error(
                            "electrical_device_missing_circuit",
                            path,
                            "calculation-backed DXF devices require circuit_id",
                            str(device.id),
                        )
                    )
                    continue
                missing_fields = [
                    field_name
                    for field_name, value in (
                        ("phase", device.phase),
                        ("breaker_a", device.breaker_a),
                        ("wire_size_mm2", device.wire_size_mm2),
                        ("conductor_count", device.conductor_count),
                        ("ground_wire_mm2", device.ground_wire_mm2),
                        ("load_va", device.load_va),
                    )
                    if value in (None, "")
                ]
                if missing_fields:
                    issues.append(
                        _error(
                            "electrical_device_metadata_missing",
                            path,
                            f"missing {','.join(missing_fields)}",
                            device.circuit_id,
                        )
                    )
                if str(device.source_ref.get("source_model_hash") or "") != topology_hash:
                    issues.append(
                        _error(
                            "electrical_model_hash_mismatch",
                            path,
                            "device does not reference the current topology model hash",
                            device.circuit_id,
                        )
                    )

    sanitary_rows = _discipline_rows(input_data, "sanitary", "fixtures")
    if sanitary_rows and _has_calculation_authority(input_data, "sanitary"):
        from app.services.generators.sanitary_route_model import (
            build_sanitary_route_model,
        )

        try:
            route_model = build_sanitary_route_model(input_data)
        except ValueError as exc:
            issues.append(
                _error(
                    "sanitary_model_invalid",
                    "GeneratorInput.calc_results.sanitary",
                    str(exc),
                )
            )
        else:
            route_payload = route_model.to_payload()
            route_model_hash = str(route_payload["model_hash"])
            expected_fixture_ids = {
                fixture.fixture_id for fixture in route_model.fixtures
            }
            actual_fixture_ids = {
                str(fixture.fixture_id or fixture.id)
                for fixture in composition.fixtures
            }
            expected_route_ids = {
                segment.segment_id for segment in route_model.segments
            }
            actual_route_ids = {
                str(route.source_route_id or route.route_id)
                for route in composition.routes
            }
            counts["expected_sanitary_fixtures"] = len(expected_fixture_ids)
            counts["mapped_sanitary_fixtures"] = len(actual_fixture_ids)
            counts["expected_sanitary_routes"] = len(expected_route_ids)
            counts["mapped_sanitary_routes"] = len(actual_route_ids)
            _validate_exact_semantic_ids(
                expected_fixture_ids,
                actual_fixture_ids,
                code="sanitary_fixture_parity",
                source_path="dxf_composition.fixtures",
                label="sanitary fixture",
                issues=issues,
            )
            _validate_exact_semantic_ids(
                expected_route_ids,
                actual_route_ids,
                code="sanitary_route_parity",
                source_path="dxf_composition.routes",
                label="sanitary route",
                issues=issues,
            )
            routes_by_id = {str(route.source_route_id or route.route_id): route
                            for route in composition.routes}
            for segment in route_model.segments:
                route = routes_by_id.get(segment.segment_id)
                if route is None:
                    continue
                expected_vertices = []
                for index, (x, y) in enumerate(segment.points):
                    elevation = segment.elevations_m[index] if segment.elevations_m else None
                    expected_vertices.append((x*1000., y*1000., elevation*1000. if elevation is not None else None))
                mismatches = []
                if len(route.vertices) != len(expected_vertices):
                    mismatches.append(f"vertex count {len(route.vertices)} != {len(expected_vertices)}")
                for index, (vertex, xyz) in enumerate(zip(route.vertices, expected_vertices, strict=False)):
                    if not isinstance(vertex, dict):
                        mismatches.append(f"vertex[{index}] malformed")
                        continue
                    for axis, wanted in zip(("x_mm", "y_mm", "z_mm"), xyz, strict=True):
                        actual_coordinate = vertex.get(axis)
                        if wanted is None:
                            if actual_coordinate is not None:
                                mismatches.append(f"vertex[{index}].{axis}: source missing, got {actual_coordinate!r}")
                            continue
                        actual_number = _optional_number(actual_coordinate)
                        if actual_number is None:
                            mismatches.append(f"vertex[{index}].{axis}: expected {wanted:g}, got {actual_coordinate!r}")
                            continue
                        if (isinstance(actual_coordinate, bool) or not math.isfinite(actual_number)
                                or not math.isclose(actual_number, wanted, rel_tol=0., abs_tol=1e-6)):
                            mismatches.append(f"vertex[{index}].{axis}: expected {wanted:g}, got {actual_coordinate!r}")
                if mismatches:
                    issues.append(_error(
                        "sanitary_route_coordinate_parity", "dxf_composition.routes",
                        "ordered X/Y/Z vertices differ from sanitary source; " + "; ".join(mismatches),
                        segment.segment_id,
                    ))
            for collection_name, entities in (
                ("fixtures", composition.fixtures),
                ("routes", composition.routes),
            ):
                for index, entity in enumerate(entities):
                    source_ref = _source_ref(entity)
                    if str(source_ref.get("source_model_hash") or "") != route_model_hash:
                        issues.append(
                            _error(
                                "sanitary_model_hash_mismatch",
                                f"dxf_composition.{collection_name}[{index}]",
                                "entity does not reference the current route model hash",
                                _text(
                                    _value(entity, "fixture_id")
                                    or _value(entity, "source_route_id")
                                    or _value(entity, "id")
                                    or _value(entity, "route_id")
                                ),
                            )
                        )


def _validate_exact_semantic_ids(
    expected: set[str],
    actual: set[str],
    *,
    code: str,
    source_path: str,
    label: str,
    issues: list[DrawingSetIssue],
) -> None:
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        issues.append(
            _error(
                code,
                source_path,
                f"{label} IDs differ; missing={missing}, extra={extra}",
            )
        )


def _discipline_rows(
    input_data: GeneratorInput,
    discipline: str,
    key: str,
) -> list[Any]:
    for source in (input_data.calc_results, input_data.house_ledger):
        raw_discipline = source.get(discipline) if isinstance(source, dict) else None
        rows = raw_discipline.get(key) if isinstance(raw_discipline, dict) else None
        if isinstance(rows, list) and rows:
            return rows
    return []


def _has_calculation_authority(
    input_data: GeneratorInput,
    discipline: str,
) -> bool:
    """Require the frozen design basis and signed calculator manifest together.

    Raw calculation-shaped dictionaries are still accepted by legacy/direct
    render callers, but they are not allowed to activate cross-artifact parity.
    Production design runs attach both fields before export materialization.
    """

    basis = (
        input_data.mep_design_basis
        if isinstance(input_data.mep_design_basis, dict)
        else {}
    )
    if not _text(basis.get("design_basis_hash")):
        return False
    source = (
        input_data.calc_results.get(discipline)
        if isinstance(input_data.calc_results, dict)
        else None
    )
    manifest = (
        source.get("calculation_evidence_manifest")
        if isinstance(source, dict)
        else None
    )
    return isinstance(manifest, dict) and bool(manifest)


def _validate_routes(
    composition: DXFCompositionInput,
    floor_numbers: set[int],
    fixture_ids: set[str],
    issues: list[DrawingSetIssue],
) -> None:
    route_ids: set[str] = set()
    for index, route in enumerate(composition.routes):
        path = f"dxf_composition.routes[{index}]"
        entity_id = str(route.route_id)
        semantic_id = route.source_route_id or entity_id
        if semantic_id in route_ids:
            issues.append(_error("duplicate_route_id", path, "route semantic ID is duplicated", semantic_id))
        route_ids.add(semantic_id)
        if route.diameter_mm <= 0 or not math.isfinite(route.diameter_mm):
            issues.append(_error("invalid_route_diameter", path, "route diameter must be positive", semantic_id))
        points = _route_points(route.vertices)
        if len(points) < 2:
            issues.append(_error("route_too_short", path, "route requires at least two vertices", semantic_id))
        elif any(
            math.isclose(start[0], end[0], abs_tol=1e-9)
            and math.isclose(start[1], end[1], abs_tol=1e-9)
            and not _route_has_vertical_span(route.vertices, index)
            for index, (start, end) in enumerate(zip(points, points[1:], strict=False))
        ):
            issues.append(_error("zero_length_route_segment", path, "route contains a zero-length segment", semantic_id))
        if route.floor_number is not None and route.floor_number not in floor_numbers:
            issues.append(_error("route_floor_missing", path, "route references a missing floor", semantic_id))
        if route.fixture_id and route.fixture_id not in fixture_ids:
            issues.append(
                _source_issue(
                    "route_fixture_missing",
                    path,
                    "route fixture reference is not present in the drawing handoff",
                    route.source_status,
                    semantic_id,
                )
            )


def _validate_site_roof_and_footings(
    composition: DXFCompositionInput,
    wall_ids: set[str],
    issues: list[DrawingSetIssue],
) -> None:
    column_ids: set[str] = set()
    column_bounds: dict[str, tuple[float, float, float, float]] = {}
    floor_ids = {str(f.floor_id) for f in composition.floors}
    for index, column in enumerate(composition.columns):
        path = f"dxf_composition.columns[{index}]"
        identity = str(column.id)
        if identity in column_ids:
            issues.append(_error("duplicate_column_id", path, "column ID is duplicated", identity))
        column_ids.add(identity)
        if str(column.floor_id) not in floor_ids:
            issues.append(_error("column_floor_missing", f"{path}.floor_id", "column references a missing floor", identity))
        values: dict[str, float] = {}
        for name in ("x_mm", "y_mm", "width_mm", "depth_mm", "height_mm"):
            raw = getattr(column, name)
            value = None if isinstance(raw, bool) else _optional_number(raw)
            dimension = name not in {"x_mm", "y_mm"}
            if value is None or dimension and value <= 0:
                code = "invalid_column_dimension" if dimension else "invalid_column_coordinate"
                issues.append(_error(code, f"{path}.{name}", "column requires finite coordinates and positive dimensions", identity))
            else:
                values[name] = value
        if len(values) == 5:
            x, y = values["x_mm"], values["y_mm"]
            half_width, half_depth = values["width_mm"]/2, values["depth_mm"]/2
            column_bounds[identity] = (x-half_width, y-half_depth, x+half_width, y+half_depth)
    if composition.site_boundary is not None:
        points = _points(composition.site_boundary.vertices)
        if len(points) < 3 or abs(_polygon_area(points)) <= 1.0:
            issues.append(
                _error(
                    "invalid_site_boundary",
                    "dxf_composition.site_boundary.vertices",
                    "site boundary must contain a non-degenerate polygon",
                )
            )
    if composition.roof is not None:
        for index, plane in enumerate(composition.roof.planes):
            path = f"dxf_composition.roof.planes[{index}]"
            floor_id = _value(plane, "floor_id")
            if floor_id is not None and str(floor_id) not in floor_ids:
                issues.append(_error("roof_floor_missing", path+".floor_id",
                    "roof references a floor outside this drawing composition", _text(_value(plane, "id"))))
            points = _points(_value(plane, "vertices", []))
            if len(points) < 3 or abs(_polygon_area(points)) <= 1.0:
                issues.append(_error("invalid_roof_plane", path, "roof plane requires a non-degenerate boundary", _text(_value(plane, "id"))))
            slope = _optional_number(_value(plane, "slope_deg"))
            if slope is None or slope <= 0 or slope >= 90:
                issues.append(_error("invalid_roof_slope", path, "roof slope must be between 0 and 90 degrees", _text(_value(plane, "id"))))
            try:
                drainage = validate_roof_drainage_layout(plane)
            except ValueError as exc:
                issues.append(_error("invalid_roof_drainage_source", path+".properties.drainage_layout",
                    str(exc), _text(_value(plane, "id"))))
            else:
                try:
                    validate_roof_drainage_hydraulics(plane, drainage)
                except ValueError as exc:
                    issues.append(_error("invalid_roof_hydraulic_source", path+".properties.drainage_hydraulics",
                        str(exc), _text(_value(plane, "id"))))
            try:
                structure = validate_roof_structure_layout(plane)
            except ValueError as exc:
                issues.append(_error("invalid_roof_member_source", path+"."+ROOF_STRUCTURE_SOURCE_PATH,
                    str(exc), _text(_value(plane, "id"))))
            else:
                props = plane.get("properties")
                if isinstance(props, dict) and ("frame_analysis" in props or "frame_analysis_report" in props):
                    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

                    try:
                        from app.services.calculators.roof_fitted_joints import frame_context

                        context=frame_context(composition)
                        if "roof" not in context:
                            context={"columns":_jsonable(composition.columns),"floors":context["floors"]}
                        validate_roof_frame_analysis(plane,context)
                    except ValueError as exc:
                        issues.append(_error("invalid_roof_frame_analysis_source",
                            path+".properties.frame_analysis", str(exc), _text(_value(plane, "id"))))
                if isinstance(props,dict) and ("member_calculations" in props or "member_calculation_report" in props):
                    from app.services.calculators.roof_member_calculations import validate_roof_member_calculations

                    try:
                        validate_roof_member_calculations(plane, {
                            "columns": _jsonable(composition.columns),
                            "floors": [{"floor_id":str(floor.floor_id),"level_z_mm":floor.level_z_mm}
                                       for floor in composition.floors],
                        })
                    except ValueError as exc:
                        issues.append(_error("invalid_roof_member_calculation_source",
                            path+".properties.member_calculations",str(exc),_text(_value(plane,"id"))))
                if isinstance(props, dict) and ROOF_BEARING_KEY in props:
                    try:
                        validate_roof_bearings(plane, structure, {
                            "columns": _jsonable(composition.columns),
                            "floors": [{"floor_id": str(floor.floor_id), "level_z_mm": floor.level_z_mm}
                                       for floor in composition.floors],
                        })
                    except ValueError as exc:
                        issues.append(_error("invalid_roof_bearing_source", path+"."+ROOF_BEARING_SOURCE_PATH,
                            str(exc), _text(_value(plane, "id"))))
    if composition.footings is not None:
        for index, footing in enumerate(composition.footings.footings):
            path = f"dxf_composition.footings[{index}]"
            entity_id = _text(_value(footing, "id"))
            for key in ("width_mm", "length_mm", "depth_mm"):
                value = _optional_number(_value(footing, key))
                if value is None or value <= 0:
                    issues.append(_error("invalid_footing_dimension", f"{path}.{key}", "footing dimension must be positive", entity_id))
            wall_id = _text(_value(footing, "wall_segment_id"))
            column_id = _text(_value(footing, "column_id"))
            if not wall_id and not column_id:
                issues.append(_error("orphan_footing", path, "footing requires a wall or column source reference", entity_id))
            elif wall_id and wall_id not in wall_ids:
                issues.append(_error("footing_wall_missing", path, "footing references a missing wall", entity_id))
            if column_id and composition.columns:
                if column_id not in column_ids:
                    issues.append(_error("footing_column_missing", f"{path}.column_id", "footing references a missing column", entity_id))
                elif column_id in column_bounds:
                    names = ("x_mm", "y_mm", "width_mm", "length_mm")
                    numbers = [_optional_number(_value(footing, name)) for name in names]
                    if any(value is None or isinstance(_value(footing, name), bool)
                           for name, value in zip(names, numbers, strict=True)):
                        issues.append(_error("invalid_footing_coordinate", path, "footing requires finite source plan geometry", entity_id))
                    else:
                        x, y, width, length = (float(value) for value in numbers if value is not None)
                        left, bottom, right, top = column_bounds[column_id]
                        # Footing XY is the source corner; column XY is its center.
                        # This proves plan containment only,not bearing capacity/Z.
                        if not (x-1e-6 <= left <= right <= x+width+1e-6
                                and y-1e-6 <= bottom <= top <= y+length+1e-6):
                            issues.append(_error("footing_column_not_contained", path,
                                "source column section is not contained by the footing plan", entity_id))
            elif column_id:
                issues.append(
                    DrawingSetIssue(
                        code="column_intersection_needs_source_geometry",
                        severity="warning",
                        source_path=path,
                        entity_id=entity_id,
                        message=(
                            "column ID is traceable, but column coordinates are not present "
                            "in DXFCompositionInput for spatial intersection proof"
                        ),
                    )
                )


def _validate_section_lines(
    composition: DXFCompositionInput,
    issues: list[DrawingSetIssue],
) -> None:
    section_ids: set[str] = set()
    for index, section in enumerate(composition.section_lines):
        path = f"dxf_composition.section_lines[{index}]"
        section_id = _text(section.section_id)
        if not section_id:
            issues.append(
                _error(
                    "missing_section_id",
                    f"{path}.section_id",
                    "section line requires a stable semantic ID",
                )
            )
        elif section_id in section_ids:
            issues.append(
                _error(
                    "duplicate_section_id",
                    f"{path}.section_id",
                    "section IDs must be unique",
                    section_id,
                )
            )
        section_ids.add(section_id)
        coordinates = (
            section.start_x_mm,
            section.start_y_mm,
            section.end_x_mm,
            section.end_y_mm,
        )
        if not _finite(*coordinates):
            issues.append(
                _error(
                    "invalid_section_coordinate",
                    path,
                    "section line coordinates must be finite",
                    section_id,
                )
            )
            continue
        if math.hypot(
            section.end_x_mm - section.start_x_mm,
            section.end_y_mm - section.start_y_mm,
        ) <= 1.0:
            issues.append(
                _error(
                    "zero_length_section",
                    path,
                    "section cut line must have measurable length",
                    section_id,
                )
            )


def _canonical_composition_payload(composition: DXFCompositionInput) -> dict[str, Any]:
    raw_payload = _jsonable(composition)
    if not isinstance(raw_payload, dict):
        raise DrawingSetModelError("DXF composition did not serialize to a mapping")
    payload: dict[str, Any] = raw_payload
    if payload.get("columns"):
        payload["columns"] = sorted(payload["columns"], key=_entity_sort_key)
    else:
        # Absence is legacy unknown source,not a new physical/model hash value.
        payload.pop("columns", None)
    payload["floors"] = sorted(payload.get("floors", []), key=lambda row: int(row["floor_number"]))
    for floor in payload["floors"]:
        floor["rooms"] = sorted(floor.get("rooms", []), key=_entity_sort_key)
        floor["wall_segments"] = sorted(floor.get("wall_segments", []), key=_entity_sort_key)
        floor["openings"] = sorted(floor.get("openings", []), key=_entity_sort_key)
    payload["devices"] = sorted(
        payload.get("devices", []),
        key=_device_semantic_sort_key,
    )
    payload["fixtures"] = sorted(
        payload.get("fixtures", []),
        key=lambda row: (
            int(row.get("floor_number") or 0),
            str(row.get("fixture_id") or row.get("id") or ""),
        ),
    )
    for fixture in payload["fixtures"]:
        # A fixture without a product record keeps the hash it had before this field existed.
        if fixture.get("installation_evidence") is None:
            fixture.pop("installation_evidence", None)
    payload["routes"] = sorted(
        payload.get("routes", []),
        key=lambda row: str(row.get("source_route_id") or row.get("route_id") or ""),
    )
    payload["section_lines"] = sorted(
        payload.get("section_lines", []),
        key=lambda row: str(row.get("section_id") or ""),
    )
    stairs = sorted(_jsonable(composition.stair_sources), key=_stair_sort_key)
    if stairs:
        payload["stair_shafts"] = stairs
        payload["stair_shaft"] = stairs[0]
    else:
        # Empty additive transport must not invalidate existing frozen model hashes.
        payload.pop("stair_shafts", None)
    if isinstance(payload.get("roof"), dict):
        payload["roof"]["planes"] = sorted(payload["roof"].get("planes", []), key=_entity_sort_key)
        from app.services.calculators.roof_member_calculations import validate_roof_member_calculations
        from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

        for plane in payload["roof"]["planes"]:
            report = validate_roof_member_calculations(plane,payload)
            if report is not None:
                plane["properties"]["member_calculation_report"] = report
            frame_report = validate_roof_frame_analysis(plane, payload)
            if frame_report is not None:
                plane["properties"]["frame_analysis_report"] = frame_report
    if isinstance(payload.get("footings"), dict):
        payload["footings"]["footings"] = sorted(payload["footings"].get("footings", []), key=_entity_sort_key)
    return payload


def _device_semantic_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    """Order repeated circuit placements without depending on DB identity."""

    source_ref = row.get("source_ref")
    if not isinstance(source_ref, dict):
        source_ref = {}
    return (
        int(row.get("floor_number") or 0),
        str(row.get("circuit_id") or row.get("topology_device_id") or ""),
        str(row.get("room_id") or source_ref.get("room_id") or ""),
        str(row.get("semantic_type") or row.get("device_type") or ""),
        float(row.get("x_mm") or 0.0),
        float(row.get("y_mm") or 0.0),
        float(row.get("z_mm") or 0.0),
        str(row.get("label") or ""),
    )


def _build_source_map(
    composition: dict[str, Any],
    lineage: dict[str, str],
) -> dict[str, Any]:
    """Bind paths to the serialized model, never to its pre-sort input order."""
    entries: list[dict[str, Any]] = []
    source_status = composition["source_status"]
    for floor_index, floor in enumerate(composition["floors"]):
        floor_path = f"dxf_composition.floors[{floor_index}]"
        entries.append(_source_entry("floor", str(floor["floor_id"]), floor_path, source_status, {}))
        for collection_name, entity_type, collection in (
            ("rooms", "room", floor["rooms"]),
            ("wall_segments", "wall", floor["wall_segments"]),
            ("openings", "opening", floor["openings"]),
        ):
            for index, entity in enumerate(collection):
                path = f"{floor_path}.{collection_name}[{index}]"
                entity_id = _text(_value(entity, "id")) or f"floor-{floor['floor_number']}-{entity_type}-{index + 1}"
                entries.append(
                    _source_entry(
                        entity_type,
                        entity_id,
                        path,
                        _entity_source_status(entity, source_status),
                        _source_ref(entity),
                    )
                )
    source_collections: tuple[tuple[str, str, Sequence[Any], str], ...] = (
        ("devices", "electrical_device", composition.get("devices", []), "id"),
        ("fixtures", "sanitary_fixture", composition.get("fixtures", []), "fixture_id"),
        ("routes", "sanitary_route", composition.get("routes", []), "source_route_id"),
        ("stair_shafts", "stair_shaft", composition.get("stair_shafts", []), "id"),
        ("columns", "structural_column", composition.get("columns", []), "id"),
    )
    for collection_name, entity_type, source_collection, id_key in source_collections:
        for index, entity in enumerate(source_collection):
            entity_id = _text(_value(entity, id_key)) or _text(_value(entity, "route_id")) or f"{entity_type}-{index + 1}"
            entries.append(
                _source_entry(
                    entity_type,
                    entity_id,
                    f"dxf_composition.{collection_name}[{index}]",
                    _entity_source_status(entity, source_status),
                    _source_ref(entity),
                )
            )
    civil_v2 = composition.get("structural_v2")
    if isinstance(civil_v2, dict):
        for collection_name, entity_type, id_key in STRUCTURAL_V2_SOURCE_COLLECTIONS:
            if collection_name == "ring_beams" and collection_name not in civil_v2:
                continue
            for index, entity in enumerate(civil_v2[collection_name]):
                path = f"dxf_composition.structural_v2.{collection_name}[{index}]"
                entries.append(_source_entry(
                    entity_type, str(entity[id_key]), path, "preliminary",
                    {"coordinate_basis": civil_v2["coordinate_basis"]},
                ))
    for index, section in enumerate(composition.get("section_lines", [])):
        entries.append(
            _source_entry(
                "section_line",
                section["section_id"],
                f"dxf_composition.section_lines[{index}]",
                section["source_status"],
                section["source_ref"],
            )
        )
    roof = composition.get("roof") or {}
    for plane_index, plane in enumerate(roof.get("planes", [])):
        structure = validate_roof_structure_layout(plane)
        bearings = validate_roof_bearings(plane, structure, composition)
        if structure is not None:
            for index, member in enumerate(structure.members):
                path = f"dxf_composition.roof.planes[{plane_index}].{ROOF_STRUCTURE_SOURCE_PATH}.members[{index}]"
                entries.append(_source_entry("roof_member", structure.roof_plane_id+":"+member.id,
                    path, "explicit_design_input", {
                        "source_id": structure.roof_plane_id, "source_item_id": member.id, "source_path": path,
                        "roof_geometry_sha256": structure.roof_geometry_sha256,
                        "structure_layout_sha256": structure.layout_sha256, "evidence_ref": member.evidence_ref,
                    }))
            for index, bearing in enumerate(bearings):
                path = f"dxf_composition.roof.planes[{plane_index}].{ROOF_BEARING_SOURCE_PATH}.bearings[{index}]"
                entries.append(_source_entry("roof_bearing", structure.roof_plane_id+":"+bearing.id,
                    path, "explicit_design_input", {
                        "source_id": structure.roof_plane_id, "source_item_id": bearing.id, "source_path": path,
                        "structure_layout_sha256": structure.layout_sha256, "member_id": bearing.member_id,
                        "column_id": bearing.column_id, "contact_mm": list(bearing.contact_mm),
                        "evidence_ref": bearing.evidence_ref,
                    }))
        drainage = validate_roof_drainage_layout(plane)
        if drainage is None:
            continue
        raw = plane["properties"]["drainage_layout"]
        for kind, key in (("gutter", "gutters"), ("outlet", "outlets"), ("flow_path", "flow_paths")):
            for index, item in enumerate(raw[key]):
                path = f"dxf_composition.roof.planes[{plane_index}].properties.drainage_layout.{key}[{index}]"
                entries.append(_source_entry("roof_drainage_"+kind,
                    drainage.roof_plane_id+":"+item["id"], path, drainage.source_status,
                    {"source_id": drainage.roof_plane_id, "source_item_id": item["id"],
                     "source_path": path, "roof_geometry_sha256": drainage.roof_geometry_sha256}))
    return {
        "schema": SOURCE_MAP_SCHEMA,
        "lineage": dict(lineage),
        "entry_count": len(entries),
        "entries": sorted(entries, key=lambda row: (row["entity_type"], row["entity_id"])),
    }


def _source_entry(
    entity_type: str,
    entity_id: str,
    source_path: str,
    source_status: str,
    source_ref: dict[str, Any],
) -> dict[str, Any]:
    return {
        "entity_type": entity_type,
        "entity_id": entity_id,
        "source_path": source_path,
        "source_status": _status_class(source_status),
        "source_ref": _jsonable(source_ref),
    }


def _composition_source_status(composition: DXFCompositionInput) -> str:
    statuses = [composition.source_status]
    if composition.stair_sources:
        # Footprint handoff alone is not a verified stair/vertical-circulation design.
        statuses.append("needs_data")
    for floor in composition.floors:
        statuses.extend(_entity_source_status(row, composition.source_status) for row in floor.rooms)
        statuses.extend(_entity_source_status(row, composition.source_status) for row in floor.wall_segments)
        statuses.extend(_entity_source_status(row, composition.source_status) for row in floor.openings)
    statuses.extend(device.source_status for device in composition.devices)
    statuses.extend(fixture.source_status for fixture in composition.fixtures)
    statuses.extend(route.source_status for route in composition.routes)
    statuses.extend(section.source_status for section in composition.section_lines)
    statuses.extend(column.source_status for column in composition.columns)
    if composition.site_boundary is not None:
        statuses.append(composition.site_boundary.source_status)
    classes = {_status_class(status) for status in statuses}
    if "needs_data" in classes:
        return "needs_data"
    if "preliminary" in classes:
        return "derived_preliminary"
    return "verified"


def _entity_source_status(entity: Any, fallback: str) -> str:
    direct = _value(entity, "source_status", _value(entity, "status"))
    ref = _source_ref(entity)
    return _text(direct or ref.get("source_status") or fallback) or "needs_data"


def _source_ref(entity: Any) -> dict[str, Any]:
    value = _value(entity, "source_ref", {})
    return dict(value) if isinstance(value, dict) else {}


def _source_issue(
    code: str,
    source_path: str,
    message: str,
    source_status: str,
    entity_id: str | None = None,
) -> DrawingSetIssue:
    return DrawingSetIssue(
        code=code,
        severity="error" if _status_class(source_status) == "verified" else "warning",
        source_path=source_path,
        entity_id=entity_id,
        message=message,
    )


def _error(
    code: str,
    source_path: str,
    message: str,
    entity_id: str | None = None,
) -> DrawingSetIssue:
    return DrawingSetIssue(
        code=code,
        severity="error",
        source_path=source_path,
        entity_id=entity_id,
        message=message,
    )


def _status_class(raw: str | None) -> str:
    value = str(raw or "needs_data").strip().lower()
    if value in {"verified", "engineer_verified"}:
        return "verified"
    if value in {
        "calculated",
        "derived_preliminary",
        "preliminary",
        "profile_default",
        "user_provided",
    }:
        return "preliminary"
    return "needs_data"


def _room_points(room: Any) -> list[tuple[float, float]]:
    raw = _value(room, "boundary_vertices", []) or []
    points = _points(raw)
    if len(points) >= 3:
        return points
    x_m = _optional_number(_value(room, "x", 0.0))
    y_m = _optional_number(_value(room, "y", 0.0))
    width_m = _optional_number(_value(room, "width_m", _value(room, "width")))
    length_m = _optional_number(_value(room, "length_m", _value(room, "length")))
    if x_m is None or y_m is None or width_m is None or length_m is None:
        raise DrawingSetModelError("room has no persisted boundary or dimensions")
    if width_m <= 0 or length_m <= 0:
        raise DrawingSetModelError("room dimensions must be positive")
    x_mm = x_m * 1000.0
    y_mm = y_m * 1000.0
    return [
        (x_mm, y_mm),
        (x_mm + width_m * 1000.0, y_mm),
        (x_mm + width_m * 1000.0, y_mm + length_m * 1000.0),
        (x_mm, y_mm + length_m * 1000.0),
    ]


def _points(raw: Iterable[Any]) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for value in raw:
        if isinstance(value, dict):
            x = value.get("x_mm", value.get("x"))
            y = value.get("y_mm", value.get("y"))
        else:
            try:
                x, y = value[0], value[1]
            except (IndexError, TypeError):
                continue
        x_number = _optional_number(x)
        y_number = _optional_number(y)
        if x_number is not None and y_number is not None:
            points.append((x_number, y_number))
    return points


def _route_points(raw: Iterable[Any]) -> list[tuple[float, float]]:
    return _points(raw)


def _route_has_vertical_span(vertices: Sequence[dict[str, Any]], index: int) -> bool:
    try:
        first, second = vertices[index]["z_mm"], vertices[index+1]["z_mm"]
        start, end = float(first), float(second)
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        return False
    return (not isinstance(first, bool) and not isinstance(second, bool)
            and math.isfinite(start) and math.isfinite(end)
            and not math.isclose(start, end, rel_tol=0., abs_tol=1e-9))


def _polygon_area(points: Sequence[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    return 0.5 * sum(
        x1 * y2 - x2 * y1
        for (x1, y1), (x2, y2) in zip(points, [*points[1:], points[0]], strict=True)
    )


def _point_in_polygon_or_boundary(
    point: tuple[float, float],
    polygon: Sequence[tuple[float, float]],
) -> bool:
    x, y = point
    inside = False
    for start, end in zip(polygon, [*polygon[1:], polygon[0]], strict=True):
        x1, y1 = start
        x2, y2 = end
        cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
        if abs(cross) <= 1e-6 and min(x1, x2) - 1e-6 <= x <= max(x1, x2) + 1e-6 and min(y1, y2) - 1e-6 <= y <= max(y1, y2) + 1e-6:
            return True
        intersects = (y1 > y) != (y2 > y) and x < (
            (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1
        )
        if intersects:
            inside = not inside
    return inside


def _value(item: Any, key: str, default: Any = None) -> Any:
    return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _optional_number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _finite(*values: Any) -> bool:
    return all(_optional_number(value) is not None for value in values)


def _entity_sort_key(row: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(row.get("id") or row.get("route_id") or ""),
        str(row.get("name") or row.get("label") or ""),
        str(row.get("segment_order") or row.get("floor_number") or ""),
    )


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if is_dataclass(value) and not isinstance(value, type):
        # An absent optional floor source must not rewrite legacy model proofs.
        return {field.name: _jsonable(getattr(value, field.name)) for field in fields(value)
                if not (isinstance(value, DXFFloorInput) and field.name == "floor_plate_source"
                        and value.floor_plate_source is None)}
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


__all__ = [
    "STRUCTURAL_V2_SOURCE_COLLECTIONS",
    "DrawingSetIssue",
    "DrawingSetModel",
    "DrawingSetModelError",
    "DrawingSetValidationReport",
    "build_drawing_set_model",
]
