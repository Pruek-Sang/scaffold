"""Objective Phase 28 scorecards for editable auxiliary DXF sheets.

The score is derived from semantic XDATA, source lineage, and paper-space
contracts in the delivered DXF. It deliberately excludes cross-artifact,
native AutoCAD, and deployed-live points; those remain separate hard gates.
"""

from __future__ import annotations

from io import StringIO
import hashlib
import json
import math
from typing import Any, Callable

import ezdxf
from ezdxf import bbox
from ezdxf.entities import Viewport
from ezdxf.math import BoundingBox2d

from app.services.generators.source_gap_evidence import FASCIA_PRICE, SourceGapReview
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    CANONICAL_LAYER_BY_NAME,
)
from app.services.generators.electrical_model_proof import check_electrical_topology_proof
from app.services.generators.roof_drainage_model import (
    effective_roof_gap_codes,
    fitted_structure_gap_codes,
    HYDRAULICS_SOURCE_PATH,
    OUTLET_CAPACITY_MARKER,
    PLAN_SCOPE,
    RoofDrainageHydraulics,
    RoofDrainageLayout,
    RoofFlowPath,
    RoofOutlet,
    outlet_capacity_note_lines,
    roof_structure_preliminary_complete,
    validate_roof_drainage_hydraulics,
    validate_roof_drainage_layout,
)
from app.services.generators.roof_sheet_review import review_text, roof_sheet_review
from app.services.generators.roof_structure_model import (
    ROOF_MEMBER_AXIS,
    SOURCE_PATH as ROOF_STRUCTURE_SOURCE_PATH,
    RoofStructureLayout,
    validate_roof_structure_layout,
)
from app.services.generators.roof_bearing_model import validate_roof_bearings

SEMANTIC_CATEGORY_WEIGHTS = {
    "source_traceability": 25,
    "engineering_completeness": 25,
    "drafting_semantic_presence": 20,
}
SEMANTIC_WEIGHT = sum(SEMANTIC_CATEGORY_WEIGHTS.values())
# One-release compatibility aliases.  They must not be interpreted as a final
# engineer-readiness verdict; only the Phase 28I final aggregator can emit PASS.
LOCAL_CATEGORY_WEIGHTS = SEMANTIC_CATEGORY_WEIGHTS
LOCAL_WEIGHT = SEMANTIC_WEIGHT
MINIMUM_SCORE = 80.0
MINIMUM_CATEGORY_PERCENT = 80.0

_RESOLVED_SHEET_SOURCE_STATUSES = frozenset({
    "verified", "engineer_verified", "preliminary", "derived_preliminary",
    "profile_default", "calculated", "user_provided", "explicit_design_input",
})
_RESOLVED_ENTITY_SOURCE_STATUSES = _RESOLVED_SHEET_SOURCE_STATUSES | frozenset({
    "brief_derived", "calculated_from_room_boundaries", "calculated_from_device_placements",
    "calculated_from_roof_boundary", "derived_from_roof_drainage", "calculated_from_site_boundary",
})

_LINEAGE_PREFIXES = (
    "room_id=",
    "device_id=",
    "switch_id=",
    "controlled_device_id=",
    "circuit_id=",
    "route_id=",
    "persisted_route_id=",
    "roof_plane_id=",
    "feature_id=",
    "road_id=",
    "section_id=",
    "floor_id=",
    "wall_id=",
    "opening_id=",
    "footing_id=",
    "source_id=",
    "source_table=",
)

_ENGINEERING_MARKERS: dict[str, tuple[tuple[str, frozenset[str]], ...]] = {
    "reflected_ceiling_plan": (
        ("room_ceiling_geometry", frozenset({"RCP_ROOM"})),
        ("source_lighting", frozenset({"RCP_LIGHT"})),
        ("switch_control_relation", frozenset({"RCP_SWITCH", "RCP_CONTROL"})),
        ("source_dimensions", frozenset({"RCP_DIMENSION"})),
        (
            "legend_material_schedule",
            frozenset({"RCP_LEGEND", "RCP_MATERIAL_SCHEDULE"}),
        ),
    ),
    "sanitary_riser_diagram": (
        ("floor_levels", frozenset({"SAN_RISER_LEVEL"})),
        ("source_risers", frozenset({"SANITARY_RISER"})),
        ("route_identity", frozenset({"SANITARY_RISER"})),
        ("diameter_annotation", frozenset({"SANITARY_RISER"})),
        ("coordination_note", frozenset({"SAN_RISER_NOTE"})),
    ),
    "roof_plan": (
        ("source_roof_planes", frozenset({"ROOF_PLANE"})),
        ("ridge_and_hip_geometry", frozenset({"ROOF_RIDGE", "ROOF_HIP"})),
        ("pitch_direction", frozenset({"ROOF_SLOPE"})),
        ("area_and_dimensions", frozenset({"ROOF_AREA", "ROOF_DIMENSION"})),
        (
            "drainage_system",
            frozenset({"ROOF_GUTTER", "ROOF_DOWNSPOUT", "ROOF_DRAIN_FLOW"}),
        ),
    ),
    "site_plan": (
        ("lot_and_orientation", frozenset({"SITE_BOUNDARY", "SITE_NORTH"})),
        ("road_and_setbacks", frozenset({"ROAD_FRONTAGE", "SITE_SETBACK"})),
        ("building_footprint", frozenset({"SITE_BUILDING_ROOM"})),
        ("utility_and_access", frozenset({"SITE_UTILITY", "SITE_ACCESS"})),
        ("drainage_and_dimensions", frozenset({"SITE_DRAINAGE", "SITE_DIMENSION"})),
    ),
    "building_section": (
        ("ground_and_levels", frozenset({"SECTION_GROUND", "SECTION_LEVEL"})),
        ("slabs_and_walls", frozenset({"SECTION_SLAB", "SECTION_WALL"})),
        ("source_openings", frozenset({"SECTION_OPENING"})),
        ("source_foundations", frozenset({"SECTION_FOOTING"})),
        ("roof_and_identity", frozenset({"SECTION_ROOF_PROFILE", "SECTION_TITLE"})),
    ),
    "building_elevation": (
        ("ground_and_levels", frozenset({"ELEVATION_GROUND", "ELEVATION_LEVEL"})),
        ("source_walls", frozenset({"ELEVATION_WALL"})),
        ("source_openings", frozenset({"ELEVATION_OPENING"})),
        ("roof_profile", frozenset({"ELEVATION_ROOF_PROFILE"})),
        ("view_identity", frozenset({"ELEVATION_TITLE"})),
    ),
    "electrical_single_line_diagram": (
        (
            "service_chain",
            frozenset({"E_SLD_UTILITY_SUPPLY", "E_SLD_FUSE", "E_SLD_ENERGY_METER"}),
        ),
        (
            "metering_and_main_protection",
            frozenset({"E_SLD_CURRENT_TRANSFORMER", "E_SLD_MAIN_BREAKER"}),
        ),
        (
            "panel_and_branch_distribution",
            frozenset({"E_SLD_PANEL_BUS", "E_SLD_BRANCH_BREAKER"}),
        ),
        (
            "neutral_ground_and_earth",
            frozenset({"E_SLD_NEUTRAL_BUS", "E_SLD_GROUND_BUS", "E_SLD_EARTH"}),
        ),
        (
            "connected_load_branches",
            frozenset({"E_SLD_CONNECTION", "E_SLD_LOAD_TERMINAL"}),
        ),
    ),
}

_DRAFTING_MARKERS: dict[str, frozenset[str]] = {
    "reflected_ceiling_plan": frozenset({"RCP_DIMENSION"}),
    "sanitary_riser_diagram": frozenset({"SAN_RISER_LEVEL"}),
    "roof_plan": frozenset({"ROOF_DIMENSION"}),
    "site_plan": frozenset({"SITE_DIMENSION"}),
    "building_section": frozenset({"SECTION_LEVEL"}),
    "building_elevation": frozenset({"ELEVATION_LEVEL"}),
    "electrical_single_line_diagram": frozenset({"E_SLD_CONNECTION"}),
}

_ANNOTATION_MARKERS: dict[str, frozenset[str]] = {
    "reflected_ceiling_plan": frozenset({"RCP_LEGEND", "RCP_NOTE"}),
    "sanitary_riser_diagram": frozenset({"SAN_RISER_NOTE"}),
    "roof_plan": frozenset({"ROOF_AREA", "ROOF_SLOPE"}),
    "site_plan": frozenset({"SITE_NORTH", "SITE_NOTE"}),
    "building_section": frozenset({"SECTION_TITLE"}),
    "building_elevation": frozenset({"ELEVATION_TITLE"}),
    "electrical_single_line_diagram": frozenset({"E_SLD_LABEL", "E_SLD_NOTE"}),
}


def _xdata_values(entity: Any) -> tuple[str, ...]:
    try:
        return tuple(
            str(tag.value)
            for tag in entity.get_xdata(APPID_SCAFFOLD)
            if isinstance(getattr(tag, "value", None), str)
        )
    except Exception:
        return ()


def _marker(values: tuple[str, ...]) -> str | None:
    for value in values:
        if "=" not in value and value != APPID_SCAFFOLD:
            return value
    return None


def _criterion(
    name: str,
    category: str,
    weight: int,
    passed: bool,
    evidence: object,
) -> dict[str, object]:
    return {
        "name": name,
        "category": category,
        "weight": weight,
        "earned": weight if passed else 0,
        "pass": passed,
        "evidence": evidence,
    }


def _earned_points(criterion: dict[str, object]) -> int:
    value = criterion.get("earned")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _score_sheet(
    document: ezdxf.document.Drawing,
    summary: dict[str, Any],
    electrical_topology: dict[str, Any] | None = None,
    roof_source: dict[str, dict[str, Any]] | None = None,
    *,
    diagnostics: bool = True,
) -> dict[str, Any]:
    layout_name = str(summary.get("layout_name") or "")
    model_kind = str(summary.get("model_kind") or "")
    entities = []
    entity_values: list[tuple[str, ...]] = []
    for entity in document.modelspace():
        values = _xdata_values(entity)
        if f"sheet_layout={layout_name}" in values:
            entities.append(entity)
            entity_values.append(values)

    markers = {
        marker for values in entity_values if (marker := _marker(values)) is not None
    }
    marker_counts = {
        marker: sum(_marker(values) == marker for values in entity_values)
        for marker in sorted(markers)
    }
    source_refs = [
        str(value).strip()
        for value in summary.get("source_refs", [])
        if str(value).strip()
    ]
    expected_entity_count = int(summary.get("entity_count") or 0)
    lineage_entity_count = sum(
        any(value.startswith(_LINEAGE_PREFIXES) for value in values)
        for values in entity_values
    )
    missing_data_markers = sorted(marker for marker in markers
        if marker.endswith(("NEEDS_DATA", "_GAP", "_NEEDS_ENGINEER_INPUT")))
    # A marker can be present on a preliminary entity. Report the specific
    # cause and the editable object even when its source_status is resolved.
    source_gaps = [
        {"handle": str(entity.dxf.handle), "marker": _marker(values),
         "gap_code": value.partition("=")[2]}
        for entity, values in zip(entities, entity_values, strict=True)
        if _marker(values) in missing_data_markers
        for value in values if value.startswith("gap_code=")
    ]
    raw_status = summary.get("source_status")
    source_status = raw_status.strip().casefold() if isinstance(raw_status, str) else ""
    source_status_resolved = source_status in _RESOLVED_SHEET_SOURCE_STATUSES
    unresolved_entities = [
        {"handle": str(entity.dxf.handle), "marker": _marker(values),
         "source_status": value.split("=", 1)[1]}
        for entity, values in zip(entities, entity_values)
        for value in values if value.startswith("source_status=")
        and value.split("=", 1)[1].strip().casefold() not in _RESOLVED_ENTITY_SOURCE_STATUSES
    ]

    criteria: list[dict[str, object]] = [
        _criterion(
            "manifest_source_refs",
            "source_traceability",
            5,
            bool(source_refs),
            source_refs,
        ),
        _criterion(
            "manifest_entity_count_matches",
            "source_traceability",
            5,
            expected_entity_count > 0 and expected_entity_count == len(entities),
            {"expected": expected_entity_count, "actual": len(entities)},
        ),
        _criterion(
            "semantic_xdata_on_sheet_entities",
            "source_traceability",
            5,
            bool(entities)
            and len(entity_values) == len(entities)
            and all(entity_values),
            {"semantic_entities": len(entity_values), "sheet_entities": len(entities)},
        ),
        _criterion(
            "source_entity_identifiers",
            "source_traceability",
            5,
            lineage_entity_count > 0,
            {"lineage_entity_count": lineage_entity_count},
        ),
        _criterion(
            "no_unresolved_source_markers",
            "source_traceability",
            5,
            source_status_resolved and not missing_data_markers and not unresolved_entities,
            {
                "source_status": summary.get("source_status"),
                "missing_data_markers": missing_data_markers,
                **({"source_gaps": source_gaps} if diagnostics else {}),
                "unresolved_entities": unresolved_entities,
            },
        ),
    ]

    engineering_contract = _ENGINEERING_MARKERS.get(model_kind, ())
    electrical_failures: list[str] = []
    if model_kind == "electrical_single_line_diagram":
        engineering_contract, electrical_failures = _electrical_sheet_contract(
            entities, electrical_topology,
        )
    roof_failures: list[str] = []
    roof_evidence: dict[str, Any] = {}
    if model_kind == "roof_plan":
        roof_failures, roof_evidence = _check_roof_edge_inventory(document, entities, roof_source, layout_name)
    draft_reviews = []
    if roof_source is not None and model_kind in {"roof_plan", "building_elevation", "building_section"}:
        section = model_kind == "building_section"
        view_source = roof_source
        if model_kind != "roof_plan":
            # The frozen cut and facade decide which planes a sheet must show. What the sheet
            # still contains cannot decide it, or a plane lost with its notes would go unnoticed.
            profile_failures, shown = _check_roof_profiles(entities, roof_source, layout_name, section=section)
            roof_failures.extend(profile_failures)
            if section:
                view_source = {pid: roof_source[pid] for pid in shown}
                roof_failures.extend(f"roof_section_source_binding:{pid}" for pid in shown if pid not in source_refs)
        if view_source:
            roof_failures.extend(_check_frozen_roof_disclosures(
                document, entities, view_source, layout_name, roof_plan=model_kind == "roof_plan", section=section))
            draft_reviews = [row["_draft_review"] for row in view_source.values() if row.get("_draft_review")]
    for name, required_markers in engineering_contract:
        marker_pass = required_markers <= markers
        evidence: dict[str, Any] = {"required_markers": sorted(required_markers),
                                    "present_markers": sorted(required_markers & markers)}
        if model_kind == "roof_plan" and name == "ridge_and_hip_geometry":
            marker_pass = not roof_failures
            evidence = roof_evidence
        if model_kind == "sanitary_riser_diagram" and name == "diameter_annotation":
            marker_pass = marker_pass and any(
                any(value.startswith("diameter_mm=") for value in values)
                for values in entity_values
                if _marker(values) == "SANITARY_RISER"
            )
        if model_kind == "sanitary_riser_diagram" and name == "route_identity":
            marker_pass = marker_pass and any(
                any(value.startswith("route_id=") for value in values)
                for values in entity_values
                if _marker(values) == "SANITARY_RISER"
            )
        criteria.append(
            _criterion(
                name,
                "engineering_completeness",
                5,
                marker_pass,
                evidence,
            )
        )

    try:
        paper_layout = document.layout(layout_name)
    except Exception:
        paper_layout = None
    title_blocks = (
        list(paper_layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]'))
        if paper_layout is not None
        else []
    )
    title_attribute_count = (
        len({str(attribute.dxf.tag) for attribute in title_blocks[0].attribs})
        if len(title_blocks) == 1
        else 0
    )
    viewports = (
        list(paper_layout.query('VIEWPORT[layer=="X-VPORT"]'))
        if paper_layout is not None
        else []
    )
    noncanonical_layers = sorted(
        {
            str(entity.dxf.get("layer", ""))
            for entity in entities
            if str(entity.dxf.get("layer", "")) not in CANONICAL_LAYER_BY_NAME
        }
    )
    dimension_markers = _DRAFTING_MARKERS.get(model_kind, frozenset())
    annotation_markers = _ANNOTATION_MARKERS.get(model_kind, frozenset())
    criteria.extend(
        [
            _criterion(
                "paper_space_title_block",
                "drafting_semantic_presence",
                5,
                len(title_blocks) == 1 and title_attribute_count >= 10,
                {"count": len(title_blocks), "attribute_count": title_attribute_count},
            ),
            _criterion(
                "paper_space_viewport",
                "drafting_semantic_presence",
                5,
                len(viewports) == 1 and int(viewports[0].dxf.status) > 0,
                {"count": len(viewports)},
            ),
            _criterion(
                "dimensions_or_levels",
                "drafting_semantic_presence",
                4,
                bool(dimension_markers & markers),
                {
                    "accepted_markers": sorted(dimension_markers),
                    "present_markers": sorted(dimension_markers & markers),
                },
            ),
            _criterion(
                "sheet_annotations",
                "drafting_semantic_presence",
                3,
                bool(annotation_markers & markers),
                {
                    "accepted_markers": sorted(annotation_markers),
                    "present_markers": sorted(annotation_markers & markers),
                },
            ),
            _criterion(
                "canonical_entity_layers",
                "drafting_semantic_presence",
                3,
                not noncanonical_layers,
                {"noncanonical_layers": noncanonical_layers},
            ),
        ]
    )

    category_scores: dict[str, dict[str, float | bool]] = {}
    for category, category_weight in SEMANTIC_CATEGORY_WEIGHTS.items():
        earned = sum(
            _earned_points(item)
            for item in criteria
            if item["category"] == category
        )
        percent = round((earned / category_weight) * 100.0, 2)
        category_scores[category] = {
            "earned": earned,
            "weight": category_weight,
            "percent": percent,
            "pass": percent >= MINIMUM_CATEGORY_PERCENT,
        }

    earned_total = sum(_earned_points(item) for item in criteria)
    normalized_score = round((earned_total / SEMANTIC_WEIGHT) * 100.0, 2)
    hard_failures = [*electrical_failures, *roof_failures]
    # Source gaps are not drafting deductions: unrelated points cannot resolve
    # them, even when the manifest claims a different status than the DXF.
    if not source_status_resolved:
        hard_failures.append(f"unresolved_source_status:{source_status or '<missing>'}")
    if missing_data_markers:
        hard_failures.append("unresolved_source_markers")
    if unresolved_entities:
        hard_failures.append("unresolved_entity_source_status")
    # Other marker groups contain source-dependent parts (e.g. openings on a
    # blank facade or hip lines on a mono roof). Their inventory is checked by
    # the discipline truth gate; do not invent parts to satisfy marker presence.
    required_geometry = {
        "building_elevation": {"roof_profile"},
        "site_plan": {"building_footprint", "utility_and_access"},
    }.get(model_kind, set())
    hard_failures.extend(
        f"missing_required_geometry:{item['name']}" for item in criteria
        if item["name"] in required_geometry and not item["pass"]
    )
    if not engineering_contract:
        hard_failures.append(f"unsupported_model_kind:{model_kind or '<empty>'}")
    local_pass = (
        normalized_score >= MINIMUM_SCORE
        and all(bool(value["pass"]) for value in category_scores.values())
        and not hard_failures
    )
    return {
        "layout_name": layout_name,
        "sheet_number": summary.get("sheet_number"),
        "drawing_title": summary.get("drawing_title"),
        "model_kind": model_kind,
        "source_status": summary.get("source_status"),
        "semantic_presence_score": normalized_score,
        "semantic_presence_verdict": "PASS" if local_pass else "FAIL",
        **({"source_gap_codes": sorted({item["gap_code"] for item in source_gaps})} if diagnostics else {}),
        # Compatibility fields retained for one release.  They are aliases for
        # semantic presence, not drafting quality or final engineer readiness.
        "score": normalized_score,
        "earned_local_points": earned_total,
        "available_local_points": SEMANTIC_WEIGHT,
        "category_scores": category_scores,
        "criteria": criteria,
        "marker_counts": marker_counts,
        **({"roof_draft_reviews": draft_reviews} if draft_reviews else {}),
        "hard_failures": hard_failures,
        "local_verdict": "PASS" if local_pass else "FAIL",
    }


def _electrical_sheet_contract(
    entities: list[Any],
    topology: dict[str, Any] | None,
) -> tuple[tuple[tuple[str, frozenset[str]], ...], list[str]]:
    """Condition service symbols on validated source intent, never on output presence."""
    base = _ENGINEERING_MARKERS["electrical_single_line_diagram"]
    if topology is None:
        return base, ["electrical_topology_proof_unavailable"]
    service = topology.get("service_equipment")
    if not isinstance(service, dict):
        return base, ["electrical_service_contract_missing"]
    optional = {
        "metering_type": ("direct", "ct"),
        "incoming_fuse_required": (False, True),
        "phase_indicator_required": (False, True),
    }
    failures: list[str] = []
    for name, choices in optional.items():
        entry = service.get(name)
        ref = entry.get("source_ref") if isinstance(entry, dict) else None
        value = entry.get("value") if isinstance(entry, dict) else None
        valid_type = isinstance(value, str) if name == "metering_type" else type(value) is bool
        if (not isinstance(entry, dict) or not valid_type or value not in choices or not isinstance(ref, dict)
                or not ref.get("source_path") or not entry.get("source_status")):
            failures.append(f"electrical_service_intent_unresolved:{name}")
    if failures:
        return base, failures

    # The frozen source may remain incomplete even if exported status tags are
    # changed to verified. Resolve fields from the hash-checked topology proof.
    for group, names in (
        ("service_equipment", ("metering_type", "incoming_fuse_required",
                               "phase_indicator_required", "main_breaker_type", "main_breaker_poles")),
        ("panel_basis", ("bus_rating_a", "usable_ways", "module_capacity", "main_ic_ka",
                         "upstream_panel", "panel_location", "panel_mounting")),
    ):
        fields = topology.get(group)
        for name in names:
            entry = fields.get(name) if isinstance(fields, dict) else None
            status = entry.get("source_status") if isinstance(entry, dict) else None
            if (not isinstance(entry, dict) or entry.get("value") is None
                    or not isinstance(status, str) or status not in _RESOLVED_SHEET_SOURCE_STATUSES):
                failures.append(f"electrical_source_unresolved:{group}.{name}")
    panel_layout = topology.get("panel_layout")
    if (not isinstance(panel_layout, dict)
            or not isinstance(panel_layout.get("source_status"), str)
            or panel_layout.get("source_status") not in _RESOLVED_SHEET_SOURCE_STATUSES
            or not panel_layout.get("ways") or panel_layout.get("unplaced_circuit_ids")):
        failures.append("electrical_source_unresolved:panel_layout")

    required_service = {"E_SLD_UTILITY_SUPPLY", "E_SLD_ENERGY_METER"}
    required_protection = {"E_SLD_MAIN_BREAKER"}
    inventory = {
        str(row.get("device_id") or ""): str(row.get("semantic_type") or "")
        for row in topology["devices"] if isinstance(row, dict)
    }
    for name, expected_value, device_id, semantic_type, marker, marker_group in (
        ("metering_type", "ct", "CT", "current_transformer", "E_SLD_CURRENT_TRANSFORMER", required_protection),
        ("incoming_fuse_required", True, "INCOMING-FUSE", "fuse", "E_SLD_FUSE", required_service),
        ("phase_indicator_required", True, "PHASE-INDICATOR", "phase_indicator", "E_SLD_PHASE_INDICATOR", required_protection),
    ):
        required = service[name]["value"] == expected_value
        if required:
            marker_group.add(marker)
        if (required and inventory.get(device_id) != semantic_type) or (not required and device_id in inventory):
            failures.append(f"electrical_service_inventory_conflict:{name}")

    actual: dict[str, str] = {}
    duplicates = False
    source_hash_matches = True
    for entity in entities:
        if entity.dxftype() != "INSERT":
            continue
        values = dict(value.split("=", 1) for value in _xdata_values(entity) if "=" in value)
        observed_device_id = values.get("topology_device_id")
        if not observed_device_id:
            continue
        duplicates = duplicates or observed_device_id in actual
        actual[observed_device_id] = values.get("semantic_type", "")
        source_hash_matches = source_hash_matches and values.get("source_model_hash") == topology["model_hash"]
    if actual != inventory or duplicates:
        failures.append("electrical_device_inventory_mismatch")
    if not source_hash_matches:
        failures.append("electrical_device_source_hash_mismatch")
    return (
        (("service_chain", frozenset(required_service)),
         ("metering_and_main_protection", frozenset(required_protection)), *base[2:]),
        failures,
    )


_ROOF_EDGE_FIELDS = {"ROOF_RIDGE": "ridges", "ROOF_HIP": "hips",
                     "ROOF_EAVE": "eaves", "ROOF_VERGE": "verges"}


def _read_roof_edge_source(
    manifest: dict[str, Any], bundle: dict[str, bytes],
) -> tuple[dict[str, dict[str, Any]] | None, list[str]]:
    """Bind applicability to frozen source, never to a renderer's missing marker."""
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash
    from app.services.generators.geometry_loader import validate_frozen_roof_geometry

    try:
        registry = manifest["drawing_set"]
        path = registry["proofs"]["model"]
        body = bundle[path]
        if hashlib.sha256(body).hexdigest() != registry["proof_hashes"]["model"]:
            raise ValueError("model byte hash mismatch")
        model = json.loads(body)
        digest = drawing_set_semantic_hash(schema=model["schema"],
            source_status=model["source_status"], composition=model["composition"])
        if model["schema"] != "scaffold.drawing_set_model/1" or not digest == model["model_hash"] == registry["model_hash"]:
            raise ValueError("model semantic binding mismatch")
        if model["lineage"] != {key: str(manifest[key]) for key in ("project_id", "spec_id", "design_run_id", "export_id")}:
            raise ValueError("model lineage mismatch")
        from app.services.generators.roof_member_search_proof import check_member_search_bundle

        member_search = check_member_search_bundle(manifest, bundle, model["composition"])
        planes = model["composition"]["roof"]["planes"]
        if not isinstance(planes, list) or not planes:
            raise ValueError("no source roof planes")
        source = {}
        for plane in planes:
            identity = str(plane["id"])
            if not identity or identity in source:
                raise ValueError("missing/duplicate roof plane identity")
            props = plane["properties"]
            solved = validate_frozen_roof_geometry(props["solved_geometry"], plane["vertices"])
            gaps = props.get("gaps", [])
            if not isinstance(gaps, list) or any(not isinstance(code, str) or not code.strip() for code in gaps):
                raise ValueError(f"{identity}: invalid frozen roof gap codes")
            for field in _ROOF_EDGE_FIELDS.values():
                edges = solved[field]
                if not isinstance(edges, list):
                    raise ValueError(f"{identity}: invalid {field}")
                for edge in edges:
                    if (not isinstance(edge, list) or len(edge) != 2
                            or any(not isinstance(point, list) or len(point) != 3
                                   or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                          or not math.isfinite(v) for v in point) for point in edge)):
                        raise ValueError(f"{identity}: invalid {field} coordinates")
            layout = validate_roof_drainage_layout(plane)
            structure = validate_roof_structure_layout(plane)
            from app.services.calculators.roof_member_calculations import validate_roof_member_calculations
            from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

            member_report = validate_roof_member_calculations(plane,model["composition"])
            if member_report is not None and props.get("member_calculation_report") != member_report:
                raise ValueError(f"ROOF_MEMBER_CALC:{identity}: missing source-bound saved member report")
            # Search proof already reran the qualified solver and matched every
            # selected frame source/result and delivered support. Retain its
            # source ordering for historical v1 models serialized in a ZIP.
            frame_report = (validate_roof_frame_analysis(plane, model["composition"]) if member_search is None
                            else props.get("frame_analysis_report"))
            if frame_report is not None and props.get("frame_analysis_report") != frame_report:
                raise ValueError(f"ROOF_FRAME_ANALYSIS:{identity}: missing source-bound saved frame report")
            hydraulics = validate_roof_drainage_hydraulics(plane, layout)
            source[identity] = {**solved, "gaps": effective_roof_gap_codes((*solved["gaps"], *gaps), hydraulics, frame_report),
                                "_draft_review": roof_sheet_review(plane, hydraulics, structure),
                                "_drainage_layout": layout,
                                "_hydraulics": hydraulics,
                                "_structure_layout": structure,
                                "_frame_report": frame_report,
                                "_elevation_gaps": effective_roof_gap_codes(
                                    fitted_structure_gap_codes(plane, gaps), hydraulics, frame_report),
                                "_views": {key: model["composition"].get(key) for key in ("section_lines", "floors")},
                                "_structure_bearings": validate_roof_bearings(plane, structure, model["composition"])}
        return source, []
    except (KeyError, TypeError, ValueError, UnicodeError) as error:
        return None, [f"CAD_ROOF_SOURCE: {error}"]


def _roof_profiles(plane: dict[str, Any], layout: str, *, section: bool) -> list[tuple[tuple[float, float], ...]]:
    """Project one frozen roof onto its cut or facade. No segment means that the view misses the plane."""
    from app.services.generators.architectural_plan_geometry import elevation_facades
    from app.services.generators.base import DXFFloorInput
    from app.services.generators.dxf_section_elevation_views import _roof_face_cuts
    from app.services.generators.roof_material_presentation import roof_elevation_projection

    views = plane["_views"]
    edges: list[tuple[tuple[float, float], tuple[float, float]]]
    if section:
        cut, = [row for row in views["section_lines"] if f"SECTION-{row['section_id']}" == layout]
        start, end = ((float(cut[f"{key}_x_mm"]), float(cut[f"{key}_y_mm"])) for key in ("start", "end"))
        length = math.dist(start, end)
        unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
        edges = [span for face in plane["faces"] for span in _roof_face_cuts(face, start, unit, length)]
    else:
        facade, = [row for row in elevation_facades([DXFFloorInput.from_dict(floor) for floor in views["floors"]])
                   if f"ELEV-{row.direction}" == layout]
        edges, _ = roof_elevation_projection(plane, facade.direction, facade.project)
    unique = {tuple(sorted(tuple(round(value, 6) for value in point) for point in edge)): edge
              for edge in edges if math.dist(*edge) > 1e-7}
    return [tuple(sorted(edge)) for edge in unique.values()]


def _check_roof_profiles(
    entities: list[Any], source: dict[str, dict[str, Any]], layout: str, *, section: bool,
) -> tuple[list[str], list[str]]:
    """Match every drawn roof line to its own plane, measured from the sheet datum."""
    view = "SECTION" if section else "ELEVATION"
    drawn: dict[str, list[tuple[Any, dict[str, str]]]] = {}
    datums: list[Any] = []
    for entity in entities:
        tags = _xdata_values(entity)
        if _marker(tags) == f"{view}_GROUND" and entity.dxftype() == "LINE":
            datums.append(entity.dxf.start)
        elif _marker(tags) == f"{view}_ROOF_PROFILE":
            pairs = [value.split("=", 1) for value in tags if "=" in value]
            attributes = dict(pairs)
            if len(attributes) != len(pairs):
                attributes = {}
            drawn.setdefault(attributes.get("roof_plane_id", "<missing>"), []).append((entity, attributes))
    try:
        expected = {pid: _roof_profiles(plane, layout, section=section) for pid, plane in source.items()}
    except (KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError, IndexError) as error:
        return [f"roof_profile_source:{layout}: {error}"], sorted(source)
    shown = [pid for pid, edges in expected.items() if edges]
    failures = [f"roof_profile_foreign:{pid}" for pid in sorted(drawn.keys() - set(shown))]
    if shown and len(datums) != 1:
        return [*failures, f"roof_profile_datum:{layout}"], shown
    for pid in shown:
        remaining = list(expected[pid])
        matched = True
        for entity, attributes in drawn.get(pid, []):
            points: list[tuple[float, float]] = []
            if (entity.dxftype() == "LWPOLYLINE" and not entity.dxf.get("invisible", 0)
                    and not entity.has_arc and not entity.closed):
                points = [(float(x) - datums[0].x, float(y) - datums[0].y) for x, y in entity.get_points("xy")]
            hit = next((edge for edge in remaining if len(points) == 2 and any(
                all(math.dist(a, b) <= 1.0 for a, b in zip(points, order, strict=True))
                for order in (edge, edge[::-1]))), None)
            if hit is None or attributes.get("geometry_sha256") != source[pid]["geometry_sha256"]:
                matched = False
            else:
                remaining.remove(hit)
        if remaining or not matched:
            failures.append(f"roof_profile_mismatch:{pid}")
    return failures, shown


_ROOF_PLAN_DISCLOSURES = {
    "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT": ("ROOF_DRAINAGE_NEEDS_DATA", "ROOF DRAINAGE: NEEDS ENGINEER INPUT"),
    "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT": ("ROOF_STRUCTURE_NEEDS_DATA", "ROOF STRUCTURE: NEEDS ENGINEER INPUT"),
}


def _check_frozen_roof_disclosures(
    document: ezdxf.document.Drawing, entities: list[Any], source: dict[str, dict[str, Any]],
    layout: str, *, roof_plan: bool, section: bool = False,
) -> list[str]:
    """A missing warning is not evidence that a frozen gap was resolved."""
    viewports = ([] if layout not in document.layout_names() else
        [v for v in document.layout(layout).query("VIEWPORT")
         if isinstance(v, Viewport) and int(v.dxf.id) > 1 and int(v.dxf.status) > 0])
    frozen = {name.casefold() for v in viewports for name in v.frozen_layers}
    notes: dict[tuple[str, str], list[tuple[Any, dict[str, str]]]] = {}
    marker_codes = {marker: code for code, (marker, _) in _ROOF_PLAN_DISCLOSURES.items()}
    view_marker = "SECTION_ROOF_SOURCE_GAP" if section else "ELEVATION_ROOF_SOURCE_GAP"
    for entity in entities:
        tags = _xdata_values(entity)
        marker = _marker(tags)
        pairs = [value.split("=", 1) for value in tags if "=" in value]
        attributes = dict(pairs)
        if len(attributes) != len(pairs):
            continue
        code = (marker_codes.get(marker or "") if roof_plan else
                attributes.get("gap_code") if marker == view_marker else None)
        owner = attributes.get("roof_plane_id")
        if owner is not None and code is not None:
            notes.setdefault((owner, code), []).append((entity, attributes))

    failures = []
    for identity, plane in source.items():
        expected = ([(code, _ROOF_PLAN_DISCLOSURES[code][1]) for code in plane["gaps"]
                     if code in _ROOF_PLAN_DISCLOSURES] if roof_plan else
                    [(code, code.replace("_", " ")) for code in plane["_elevation_gaps"]])
        review = plane.get("_draft_review")
        for code, fallback in expected:
            text = review_text(review, code, fallback)
            supplied = notes.get((identity, code), [])
            if len(supplied) == 1:
                entity, attrs = supplied[0]
                layer = document.layers.get(entity.dxf.layer) if entity.dxf.layer in document.layers else None
                if (entity.dxftype() == "TEXT" and str(entity.dxf.text) == text
                        and attrs.get("geometry_sha256") == plane["geometry_sha256"]
                        and (not review or (attrs.get("draft_sha256") == review["draft_sha256"]
                                            and attrs.get("gap_code") == code
                                            and (roof_plan or attrs.get("source_status") == "needs_engineer_input")))
                        and not entity.dxf.get("invisible", 0)
                        and layer is not None and layer.dxf.plot and not layer.is_off() and not layer.is_frozen()
                        and str(entity.dxf.layer).casefold() not in frozen):
                    continue
            failures.append(f"roof_source_gap_disclosure:{identity}:{code}")
    return failures


def _check_roof_drainage_inventory(
    entities: list[Any], layout: RoofDrainageLayout, offset: tuple[float, float],
    visible: Callable[[Any], bool], properties: Callable[[Any], dict[str, str]],
) -> tuple[list[str], dict[str, Any]]:
    """Compare every delivered editable path/circle to its bound source item."""
    failures: list[str] = []
    counts = {}
    dx, dy = offset
    for marker, collection in (("ROOF_GUTTER", layout.gutters),
                               ("ROOF_DOWNSPOUT", layout.outlets),
                               ("ROOF_DRAIN_FLOW", layout.flow_paths)):
        expected = {item.id: item for item in collection}
        rows = [row for row in entities if _marker(_xdata_values(row)) == marker]
        counts[marker] = {"expected": len(expected), "actual": len(rows)}
        remaining = dict(expected)
        for entity in rows:
            attributes = properties(entity)
            identity = attributes.get("drainage_item_id", "<missing>")
            item = remaining.pop(identity, None)
            prefix = f"roof_drainage:{layout.roof_plane_id}:{marker}:{identity}"
            if (item is None or not visible(entity)
                    or attributes.get("layout_sha256") != layout.layout_sha256
                    or attributes.get("geometry_sha256") != layout.roof_geometry_sha256
                    or attributes.get("source_status") != layout.source_status
                    or attributes.get("source_path") != layout.source_path
                    or attributes.get("layout_scope") != PLAN_SCOPE):
                failures.append(prefix+":binding_or_visibility")
                continue
            if isinstance(item, RoofOutlet):
                valid = marker == "ROOF_DOWNSPOUT" and entity.dxftype() == "CIRCLE"
                if valid:
                    valid = (math.isclose(entity.dxf.center.x-dx, item.position_mm[0], rel_tol=0., abs_tol=1e-6)
                        and math.isclose(entity.dxf.center.y-dy, item.position_mm[1], rel_tol=0., abs_tol=1e-6)
                        and math.isclose(entity.dxf.center.z, 0., rel_tol=0., abs_tol=1e-6)
                        and math.isclose(entity.dxf.radius, item.diameter_mm/2, rel_tol=0., abs_tol=1e-6)
                        and attributes.get("gutter_id") == item.gutter_id
                        and attributes.get("diameter_mm") == f"{item.diameter_mm:g}")
            else:
                valid = entity.dxftype() == "LWPOLYLINE" and not entity.closed
                if valid:
                    points = list(entity.get_points("xy"))
                    valid = (not entity.has_arc and entity.dxf.get("const_width", 0.) == 0.
                        and all(p[2] == p[3] == 0. for p in entity.get_points("xyseb"))
                        and entity.dxf.get("elevation", 0.) == 0.
                        and len(points) == len(item.points_mm)
                        and all(math.isclose(a[0]-dx, b[0], rel_tol=0., abs_tol=1e-6)
                            and math.isclose(a[1]-dy, b[1], rel_tol=0., abs_tol=1e-6)
                            for a, b in zip(points, item.points_mm)))
                if isinstance(item, RoofFlowPath):
                    valid = (valid and attributes.get("roof_face_id") == item.roof_face_id
                        and attributes.get("gutter_id") == item.gutter_id
                        and attributes.get("outlet_id") == item.outlet_id)
            if not valid or tuple(entity.dxf.get("extrusion", (0., 0., 1.))) != (0., 0., 1.):
                failures.append(prefix+":geometry")
        failures.extend(f"roof_drainage:{layout.roof_plane_id}:{marker}:{key}:missing" for key in remaining)
    return failures, {"scope": PLAN_SCOPE, "layout_sha256": layout.layout_sha256, "counts": counts}


def _check_roof_member_inventory(
    rows: list[Any], layout: RoofStructureLayout, dx: float, dy: float,
    visible: Callable[[Any], bool], properties: Callable[[Any], dict[str, str]],
    viewport: Any,
) -> list[str]:
    failures: list[str] = []
    expected = {member.id: (index, member) for index, member in enumerate(layout.members)}
    for row in rows:
        attributes = properties(row)
        identity = attributes.get("roof_member_id", "<missing>")
        prefix = f"roof_member_axis:{layout.roof_plane_id}:{identity}"
        source = expected.pop(identity, None)
        if source is None or row.dxftype() != "LINE" or not visible(row):
            failures.append(prefix+":inventory_or_visibility")
            continue
        index, member = source
        if (row.dxf.linetype.upper() != "DASHED" or row.dxf.lineweight != 13
                or attributes.get("geometry_sha256") != layout.roof_geometry_sha256
                or attributes.get("structure_layout_sha256") != layout.layout_sha256
                or attributes.get("source_path") != f"{ROOF_STRUCTURE_SOURCE_PATH}.members[{index}]"
                or attributes.get("source_status") != (
                    "derived_preliminary" if member.evidence_ref.startswith("draft_design:") else "explicit_design_input"
                )
                or attributes.get("width_mm") != f"{member.width_mm:.17g}"
                or attributes.get("depth_mm") != f"{member.depth_mm:.17g}"):
            failures.append(prefix+":binding")
        elif not all(math.isclose(observed, target, abs_tol=1e-6, rel_tol=0.)
                     for point, axis in ((row.dxf.start, member.start_mm), (row.dxf.end, member.end_mm))
                     for observed, target in zip(point, (axis[0]+dx, axis[1]+dy, 0.), strict=True)):
            failures.append(prefix+":geometry")
        else:
            width, height = viewport.dxf.width, viewport.dxf.height
            center = viewport.dxf.center
            paper = BoundingBox2d(((center.x-width/2, center.y-height/2),
                                   (center.x+width/2, center.y+height/2)))
            if (min(width, height, viewport.dxf.view_height) <= 0
                    or not all(paper.inside(point) for point in viewport.get_transformation_matrix()
                               .transform_vertices((row.dxf.start, row.dxf.end)))):
                failures.append(prefix+":outside_viewport")
    failures.extend(f"roof_member_axis:{layout.roof_plane_id}:{identity}:missing" for identity in expected)
    return failures


def _check_roof_edge_inventory(
    document: Any, entities: list[Any], source: dict[str, dict[str, Any]] | None,
    layout_name: str,
) -> tuple[list[str], dict[str, Any]]:
    if source is None:
        return ["roof_geometry_source_unavailable"], {"source_bound": False}
    failures = []
    evidence: dict[str, Any] = {"source_bound": True, "planes": {}}
    if layout_name not in document.layouts:
        return ["roof_plot_viewport_missing"], evidence
    viewports = [v for v in document.layout(layout_name).query("VIEWPORT")
                 if int(v.dxf.id) > 1 and int(v.dxf.status) > 0]
    if len(viewports) != 1:
        return ["roof_plot_viewport_missing"], evidence
    viewport = viewports[0]
    frozen_layers = {str(name).casefold() for name in viewport.frozen_layers}

    def properties(entity: Any) -> dict[str, str]:
        values = [v.split("=", 1) for v in _xdata_values(entity) if "=" in v]
        if len({v[0] for v in values}) != len(values):
            return {}
        return dict(values)

    def visible(entity: Any) -> bool:
        layer = document.layers.get(entity.dxf.layer)
        return not (entity.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen()
                    or not layer.dxf.plot or str(entity.dxf.layer).casefold() in frozen_layers)

    def same(left: Any, right: Any) -> bool:
        return all(math.isclose(float(a), float(b), rel_tol=0., abs_tol=1e-6)
                   for a, b in zip(left, right, strict=True))

    for identity, solved in source.items():
        owned = [e for e in entities if properties(e).get("roof_plane_id") == identity]
        boundaries = [e for e in owned if _marker(_xdata_values(e)) == "ROOF_PLANE"]
        offsets = []
        if len(boundaries) == 1 and boundaries[0].dxftype() == "LWPOLYLINE" and boundaries[0].closed and visible(boundaries[0]):
            boundary = boundaries[0]
            assessment = solved.get("_frame_report") or {}
            expected_frame = (assessment["source_sha256"] if
                              roof_structure_preliminary_complete(assessment) else None)
            if properties(boundary).get("assessed_frame_sha256") != expected_frame:
                failures.append(f"roof_structure_assessment_binding:{identity}")
            actual = list(boundary.get_points("xy"))
            expected = [(p[0], p[1]) for p in solved["boundary_mm"]]
            if len(actual) == len(expected) and properties(boundary).get("geometry_sha256") == solved["geometry_sha256"]:
                # Register translation only; neither rotation nor scale is fitted.
                for ring in (expected, list(reversed(expected))):
                    for start in range(len(ring)):
                        ordered = ring[start:]+ring[:start]
                        dx, dy = actual[0][0]-ordered[0][0], actual[0][1]-ordered[0][1]
                        if all(same(a, (b[0]+dx, b[1]+dy)) for a, b in zip(actual, ordered, strict=True)):
                            offsets.append((dx, dy))
        if not offsets:
            failures.append(f"roof_source_boundary_mismatch:{identity}")
            continue
        dx, dy = offsets[0]
        counts = {}
        for marker, field in _ROOF_EDGE_FIELDS.items():
            rows = [e for e in owned if _marker(_xdata_values(e)) == marker]
            remaining = [((p[0][0], p[0][1]), (p[1][0], p[1][1])) for p in solved[field]]
            counts[marker] = {"expected": len(remaining), "actual": len(rows)}
            for entity in rows:
                if (entity.dxftype() != "LINE" or not visible(entity)
                        or properties(entity).get("geometry_sha256") != solved["geometry_sha256"]):
                    failures.append(f"roof_source_edge_binding:{identity}:{marker}")
                    continue
                a = (entity.dxf.start.x-dx, entity.dxf.start.y-dy)
                b = (entity.dxf.end.x-dx, entity.dxf.end.y-dy)
                match = next((i for i, (u, v) in enumerate(remaining)
                              if same(a, u) and same(b, v) or same(a, v) and same(b, u)), None)
                if match is None:
                    failures.append(f"roof_source_edge_mismatch:{identity}:{marker}")
                else:
                    remaining.pop(match)
            if remaining:
                failures.append(f"roof_source_edge_missing:{identity}:{marker}")
        evidence["planes"][identity] = counts
        drainage = solved.get("_drainage_layout")
        if isinstance(drainage, RoofDrainageLayout):
            drainage_failures, drainage_evidence = _check_roof_drainage_inventory(
                owned, drainage, (dx, dy), visible, properties)
            failures.extend(drainage_failures)
            evidence["planes"][identity]["drainage"] = drainage_evidence
        from app.services.calculators.roof_connection_welds import CONNECTION_NOTE_MARKER, connection_note_lines

        expected_connections = connection_note_lines(solved.get("_frame_report"))
        connection_notes = [e for e in owned if _marker(_xdata_values(e)) == CONNECTION_NOTE_MARKER]
        if expected_connections:
            prefix = f"roof_connection_note:{identity}"
            if len(connection_notes) != 1:
                failures.append(prefix+":count")
            else:
                note = connection_notes[0]
                attributes = properties(note)
                if (note.dxftype() != "MTEXT" or not visible(note)
                        or attributes.get("source_path") != "properties.frame_analysis_report"
                        or attributes.get("frame_source_sha256") != solved["_frame_report"]["source_sha256"]
                        or attributes.get("geometry_sha256") != solved["geometry_sha256"]):
                    failures.append(prefix+":binding_or_visibility")
                elif tuple(note.plain_text(split=True)) != expected_connections:
                    failures.append(prefix+":printed_values")
                else:
                    width, height = viewport.dxf.width, viewport.dxf.height
                    extents = bbox.extents([note])
                    center = viewport.dxf.center
                    paper_bounds = BoundingBox2d(((center.x-width/2, center.y-height/2),
                                                  (center.x+width/2, center.y+height/2)))
                    if (min(width, height, viewport.dxf.view_height) <= 0 or not extents.has_data
                            or note.dxf.char_height*height/viewport.dxf.view_height < 2.999
                            or not all(paper_bounds.inside(point) for point in
                                viewport.get_transformation_matrix().transform_vertices(
                                    BoundingBox2d((extents.extmin, extents.extmax)).rect_vertices()))):
                        failures.append(prefix+":paper_bounds_or_text_height")
        elif connection_notes:
            failures.append(f"roof_connection_note:{identity}:no_source")
        hydraulic_notes = [e for e in owned if _marker(_xdata_values(e)) == OUTLET_CAPACITY_MARKER]
        hydraulics = solved.get("_hydraulics")
        if isinstance(hydraulics, RoofDrainageHydraulics):
            if len(hydraulic_notes) != 1:
                failures.append(f"roof_hydraulic_note:{identity}:count")
            else:
                note = hydraulic_notes[0]
                attributes = properties(note)
                if (note.dxftype() != "MTEXT" or not visible(note)
                        or attributes.get("geometry_sha256") != hydraulics.roof_geometry_sha256
                        or attributes.get("layout_sha256") != hydraulics.layout_sha256
                        or attributes.get("source_path") != HYDRAULICS_SOURCE_PATH):
                    failures.append(f"roof_hydraulic_note:{identity}:binding_or_visibility")
                elif tuple(note.plain_text(split=True)) != outlet_capacity_note_lines(hydraulics):
                    failures.append(f"roof_hydraulic_note:{identity}:printed_values")
                else:
                    width, height = viewport.dxf.width, viewport.dxf.height
                    view_height = viewport.dxf.view_height
                    extents = bbox.extents([note])
                    center = viewport.dxf.center
                    paper_bounds = BoundingBox2d(((center.x-width/2, center.y-height/2),
                                                  (center.x+width/2, center.y+height/2)))
                    if (min(width, height, view_height) <= 0 or not extents.has_data
                            or note.dxf.char_height * height / view_height < 2.999
                            or not all(paper_bounds.inside(point) for point in
                                viewport.get_transformation_matrix().transform_vertices(
                                    BoundingBox2d((extents.extmin, extents.extmax)).rect_vertices()))):
                        failures.append(f"roof_hydraulic_note:{identity}:paper_bounds_or_text_height")
            evidence["planes"][identity]["outlet_checks"] = {
                item.outlet_id: "sufficient" if item.meets_design_flow else "shortfall"
                for item in hydraulics.outlets
            }
            if hydraulics.conveyance is not None:
                evidence["planes"][identity]["conveyance_checks"] = {
                    group: {item.id: "sufficient" if item.meets_design_flow else "shortfall" for item in rows}
                    for group, rows in (("gutters", hydraulics.conveyance.gutters), ("runs", hydraulics.conveyance.runs))
                }
                rated_receivers = {
                    item.receiver_ref: {
                        "terminal_run_ids": list(item.terminal_run_ids),
                        "design_flow_lpm": item.design_flow_lpm,
                        "capacity_lpm": item.capacity_lpm,
                        "capacity_ref": item.capacity_ref,
                        "status": "sufficient" if item.meets_design_flow else "shortfall",
                    }
                    for item in hydraulics.conveyance.receivers if item.capacity_lpm is not None
                }
                if rated_receivers:
                    evidence["planes"][identity]["conveyance_checks"]["receivers"] = rated_receivers
                if hydraulics.conveyance.gutter_grades:
                    evidence["planes"][identity]["conveyance_checks"]["gutter_grades"] = {
                        item.gutter_id: {
                            "outlet_id": item.outlet_id,
                            "high_z_mm": item.high_z_mm,
                            "outlet_z_mm": item.outlet_z_mm,
                            "plan_length_mm": item.plan_length_mm,
                            "slope": item.slope,
                            "minimum_slope": item.minimum_slope,
                            "basis_ref": item.basis_ref,
                        }
                        for item in hydraulics.conveyance.gutter_grades
                    }
                if hydraulics.conveyance.vertical_drops:
                    evidence["planes"][identity]["conveyance_checks"]["vertical_drops"] = {
                        item.outlet_id: {
                            "run_id": item.run_id, "position_mm": list(item.position_mm),
                            "top_z_mm": item.top_z_mm, "bottom_z_mm": item.bottom_z_mm,
                            "basis_ref": item.basis_ref,
                        }
                        for item in hydraulics.conveyance.vertical_drops
                    }
                if hydraulics.conveyance.run_paths_mm:
                    evidence["planes"][identity]["conveyance_checks"]["run_paths_mm"] = {
                        run_id: [list(point) for point in points]
                        for run_id, points in hydraulics.conveyance.run_paths_mm
                    }
                if hydraulics.conveyance.run_slope_checks:
                    evidence["planes"][identity]["conveyance_checks"]["run_slope_checks"] = {
                        check.run_id: {
                            "minimum_slope": check.minimum_slope,
                            "lowest_segment_slope": check.lowest_segment_slope,
                            "basis_ref": check.basis_ref,
                        }
                        for check in hydraulics.conveyance.run_slope_checks
                    }
        elif hydraulic_notes:
            failures.append(f"roof_hydraulic_note:{identity}:no_source")
        member_axes = [e for e in owned if _marker(_xdata_values(e)) == ROOF_MEMBER_AXIS]
        structure = solved.get("_structure_layout")
        if isinstance(structure, RoofStructureLayout):
            failures.extend(_check_roof_member_inventory(member_axes, structure, dx, dy, visible, properties, viewport))
            evidence["planes"][identity]["member_axes"] = {
                "expected": len(structure.members), "actual": len(member_axes),
                "layout_sha256": structure.layout_sha256,
            }
        elif member_axes:
            failures.append(f"roof_member_axis:{identity}:no_source")
    foreign = [e.dxf.handle for e in entities
               if (_marker(_xdata_values(e)) in {*_ROOF_EDGE_FIELDS, "ROOF_PLANE", OUTLET_CAPACITY_MARKER, ROOF_MEMBER_AXIS}
                   or (_marker(_xdata_values(e)) in {"ROOF_GUTTER", "ROOF_DOWNSPOUT", "ROOF_DRAIN_FLOW"}
                       and "layout_sha256" in properties(e)))
               and properties(e).get("roof_plane_id") not in source]
    if foreign:
        failures.append(f"roof_source_foreign_geometry:{foreign}")
    evidence["errors"] = failures
    return failures, evidence


def build_auxiliary_sheet_scorecards(
    manifest: dict[str, Any],
    bundle: dict[str, bytes],
) -> dict[str, Any]:
    """Recompute scorecards solely from manifest entries and delivered DXFs."""

    # Replay a version 2 archive with its original contract. New exports
    # have no registry until the proof has been written. Keep strict equality
    # checks on both versions, including every version 3 diagnostic field.
    registry = manifest.get("sheet_scorecards")
    legacy = isinstance(registry, dict) and registry.get("schema") == "scaffold.drawing_sheet_scorecards/2"
    scorecards: list[dict[str, Any]] = []
    topology, _proof_checks, errors = check_electrical_topology_proof(manifest, bundle)
    roof_source = None
    if any(isinstance(summary, dict) and summary.get("model_kind") == "roof_plan"
           for floor in manifest.get("floors", []) if isinstance(floor, dict)
           for summary in floor.get("auxiliary_sheets", [])):
        roof_source, roof_errors = _read_roof_edge_source(manifest, bundle)
        errors.extend(roof_errors)
    for floor in manifest.get("floors", []):
        if not isinstance(floor, dict):
            continue
        dxf_path = str(floor.get("dxf_file") or "")
        if dxf_path not in bundle:
            errors.append(f"DXF file missing for scorecard: {dxf_path or '<empty>'}")
            continue
        try:
            document = ezdxf.read(StringIO(bundle[dxf_path].decode("utf-8")))
        except Exception as exc:
            errors.append(f"DXF parse failed for scorecard {dxf_path}: {exc}")
            continue
        for summary in floor.get("auxiliary_sheets", []):
            if isinstance(summary, dict):
                score = _score_sheet(document, summary, topology, roof_source, diagnostics=not legacy)
                score["dxf_file"] = dxf_path
                scorecards.append(score)

    failed = [
        str(scorecard["layout_name"])
        for scorecard in scorecards
        if scorecard["local_verdict"] != "PASS"
    ]
    if failed:
        errors.append(
            "Auxiliary sheets below local Phase 28 contract: " + ", ".join(failed)
        )
    local_verdict = "FAIL" if errors else ("PASS" if scorecards else "NOT_APPLICABLE")
    return {
        "schema": "scaffold.drawing_sheet_scorecards/2" if legacy else "scaffold.drawing_sheet_scorecards/3",
        "contract": {
            "minimum_score": MINIMUM_SCORE,
            "minimum_category_percent": MINIMUM_CATEGORY_PERCENT,
            "score_meaning": "semantic_presence_only",
            "semantic_categories": SEMANTIC_CATEGORY_WEIGHTS,
            "semantic_weight": SEMANTIC_WEIGHT,
            # Compatibility aliases for consumers of schema /1.
            "local_categories": SEMANTIC_CATEGORY_WEIGHTS,
            "local_weight": SEMANTIC_WEIGHT,
            "external_hard_gates": [
                "truth_gate_100_percent",
                "rendered_drafting_rubric_each_sheet_and_category_80",
                "native_autocad",
                "human_gui_editability",
                "deployed_live",
            ],
        },
        "sheet_count": len(scorecards),
        "scorecards": scorecards,
        "failure_details": [
            {"layout_name": row["layout_name"], "dxf_file": row["dxf_file"],
             "source_status": row["source_status"], "hard_failures": row["hard_failures"],
             **({} if legacy else {
                 "source_gap_codes": row["source_gap_codes"],
                 "semantic_presence_score": row["semantic_presence_score"], "required_score": MINIMUM_SCORE,
                 "failed_categories": {name: {"percent": item["percent"], "minimum": MINIMUM_CATEGORY_PERCENT}
                                       for name, item in row["category_scores"].items() if not item["pass"]},
             }),
             "failed_criteria": [criterion for criterion in row["criteria"] if not criterion["pass"]]}
            for row in scorecards if row["local_verdict"] != "PASS"
        ],
        "errors": errors,
        "semantic_presence_verdict": local_verdict,
        "local_verdict": local_verdict,
        "final_verdict": "FAIL" if errors else "NEEDS_EVIDENCE",
        "unverified_final_gates": (
            []
            if errors
            else [
                "truth_gate_100_percent",
                "rendered_drafting_rubric_each_sheet_and_category_80",
                "native_autocad",
                "human_gui_editability",
                "deployed_live",
            ]
        ),
    }


def semantic_failure_reasons(
    scorecards: dict[str, Any], *, gap_review: SourceGapReview | None = None, design_run_id: str | None = None,
) -> list[str]:
    """Keep the summary, then identify the evidence behind each failed sheet."""
    reasons = list(scorecards.get("errors", []))
    if scorecards.get("schema") != "scaffold.drawing_sheet_scorecards/3":
        return reasons
    # Frozen drawings must retain their disclosures even after a later BOQ reconciliation.
    fascia = None
    if (gap_review and design_run_id and gap_review.run_id == design_run_id
            and FASCIA_PRICE not in gap_review.withheld):
        fascia = gap_review.get(FASCIA_PRICE)
    for row in scorecards["failure_details"]:
        issues = [f"score={row['semantic_presence_score']} (minimum {row['required_score']})"]
        if row["failed_criteria"]:
            issues.append("criteria=" + ", ".join(item["name"] for item in row["failed_criteria"]))
        for name, category in sorted(row["failed_categories"].items()):
            issues.append(f"{name}={category['percent']}% (minimum {category['minimum']}%)")
        if row["hard_failures"]:
            issues.append("hard failures=" + ", ".join(row["hard_failures"]))
        if row["source_gap_codes"]:
            issues.append("source gaps=" + ", ".join(row["source_gap_codes"]))
            if fascia and FASCIA_PRICE in row["source_gap_codes"]:
                issues.append(
                    "Fascia BOQ matched for this Run (PROVISIONAL, see proofs/engineering_gaps.json). "
                    "The drawing warning remains. " + fascia.remaining
                )
        reasons.append(f"{row['dxf_file']} [{row['layout_name']}]: " + " | ".join(issues))
    return reasons
