"""Objective Phase 28 scorecards for editable auxiliary DXF sheets.

The score is derived from semantic XDATA, source lineage, and paper-space
contracts in the delivered DXF. It deliberately excludes cross-artifact,
native AutoCAD, and deployed-live points; those remain separate hard gates.
"""

from __future__ import annotations

from io import StringIO
from typing import Any

import ezdxf

from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    CANONICAL_LAYER_BY_NAME,
)
from app.services.generators.electrical_model_proof import check_electrical_topology_proof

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
    for name, required_markers in engineering_contract:
        marker_pass = required_markers <= markers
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
                {
                    "required_markers": sorted(required_markers),
                    "present_markers": sorted(required_markers & markers),
                },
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
    hard_failures = list(electrical_failures)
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
        # Compatibility fields retained for one release.  They are aliases for
        # semantic presence, not drafting quality or final engineer readiness.
        "score": normalized_score,
        "earned_local_points": earned_total,
        "available_local_points": SEMANTIC_WEIGHT,
        "category_scores": category_scores,
        "criteria": criteria,
        "marker_counts": marker_counts,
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
        if (not valid_type or value not in choices or not isinstance(ref, dict)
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
    for name, expected_value, device_id, semantic_type, marker, group in (
        ("metering_type", "ct", "CT", "current_transformer", "E_SLD_CURRENT_TRANSFORMER", required_protection),
        ("incoming_fuse_required", True, "INCOMING-FUSE", "fuse", "E_SLD_FUSE", required_service),
        ("phase_indicator_required", True, "PHASE-INDICATOR", "phase_indicator", "E_SLD_PHASE_INDICATOR", required_protection),
    ):
        required = service[name]["value"] == expected_value
        if required:
            group.add(marker)
        if (required and inventory.get(device_id) != semantic_type) or (not required and device_id in inventory):
            failures.append(f"electrical_service_inventory_conflict:{name}")

    actual: dict[str, str] = {}
    duplicates = False
    source_hash_matches = True
    for entity in entities:
        if entity.dxftype() != "INSERT":
            continue
        values = dict(value.split("=", 1) for value in _xdata_values(entity) if "=" in value)
        device_id = values.get("topology_device_id")
        if not device_id:
            continue
        duplicates = duplicates or device_id in actual
        actual[device_id] = values.get("semantic_type", "")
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


def build_auxiliary_sheet_scorecards(
    manifest: dict[str, Any],
    bundle: dict[str, bytes],
) -> dict[str, Any]:
    """Recompute scorecards solely from manifest entries and delivered DXFs."""

    scorecards: list[dict[str, Any]] = []
    topology, _proof_checks, errors = check_electrical_topology_proof(manifest, bundle)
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
                score = _score_sheet(document, summary, topology)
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
        "schema": "scaffold.drawing_sheet_scorecards/2",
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
