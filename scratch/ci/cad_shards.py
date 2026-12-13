"""Execute real CAD tests with pytest-split; fail closed on incomplete receipts."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from importlib.metadata import distributions
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, TextIO

import pytest


ROOT = Path(__file__).resolve().parents[2]
UNIT = "src/backend/tests/unit/"
SMOKE = tuple(UNIT + name for name in (
    "test_phase28i_wet_dimension_crop.py", "test_phase28i_wet_crop_metadata.py",
    "test_phase28i_lineage_north_fit.py"))
SUITES = {
    "unit": ("src/backend/tests/unit/",),
    "integration": ("src/backend/tests/integration/",),
    "semantic": (
        "src/backend/tests/services/test_phase28i_archive_integrity.py",
        "src/backend/tests/services/test_phase28i_pump_supply_source.py",
        "src/backend/tests/services/test_phase28i_report_pump_roles.py",
        "src/backend/tests/services/test_phase28_calculation_evidence.py",
        "src/backend/tests/services/test_pdf_archival.py",
        "src/backend/tests/generators", "src/backend/tests/semantic",
        "src/backend/tests/services/test_phase27_electrical_models.py",
        "src/backend/tests/services/test_sanitary_annotation_layout.py",
        "src/backend/tests/services/test_phase28i_cad_truth_contracts.py",
        "src/backend/tests/unit/test_electrical_placement_model.py",
        *("src/backend/tests/services/test_phase28_mep_dxf_mapper.py::" + name for name in (
            "test_power_room_dimension_keeps_native_device_source_clear",
            "test_power_overview_and_enlarged_labels_keep_actual_identity_and_geometry",
            "test_power_paper_labels_use_all_four_reserved_sides_with_individual_landings",
            "test_power_paper_leader_clears_actual_round_device_corner",
            "test_power_horizontal_landing_reaches_a_real_wide_name_glyph",
            "test_dense_power_horizontal_landings_clear_neighboring_measured_glyphs",
            "test_power_overview_uses_own_circle_edge_when_centre_has_no_clear_exit",
            "test_viewport_fit_reserves_actual_a3_information_band",
            "test_sanitary_overview_reserves_real_title_and_warning_ink_before_scale",
            "test_power_footer_legend_uses_reserved_band_not_information_height",
            "test_dedicated_pump_projection_consumes_calculated_quantity_once",
            "test_dedicated_pump_projection_rejects_snapshot_quantity_mismatch",
            "test_dedicated_pump_fallback_has_unique_ids_for_every_counted_instance",
            "test_dedicated_pump_quantity_rejects_invalid_calculation_count",
            "test_repeated_projection_reference_preserves_external_source_without_nesting",
            "test_sanitary_projection_preserves_unrelated_architectural_furniture",
        )),
    ),
    "cad": (
        "src/backend/tests/unit/test_phase14_price_and_opening_consistency.py",
        "src/backend/tests/unit/test_phase28i_coordination_closeout.py",
        "src/backend/tests/unit/test_w1_03_stair_clearance_and_brief_notices.py",
        "src/backend/tests/unit/test_phase1_coherence_gate.py",
        "src/backend/tests/unit/test_phase28i_site_validation_workflow.py::test_explicit_setback_wins_over_inferred_alias",
        "src/backend/tests/unit/test_w1_06_pdf_layout_polish.py",
        "src/backend/tests/services/test_phase28i_archive_integrity.py",
        "src/backend/tests/semantic/test_future_document_quality.py::test_xlsx_exports_preserve_formulas_units_and_totals",
        "src/backend/tests/semantic/test_future_document_quality.py::test_actual_boq_reader_rejects_single_cell_corruption",
        "src/backend/tests/semantic/test_future_document_quality.py::test_zip_manifest_hashes_match_archive_entries",
        "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_exports_round_trip_without_geometry_loss",
        "src/backend/tests/semantic/test_future_document_quality.py::test_actual_titleblock_raw_owner_roundtrip",
        "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_round_trip_rejects_changed_actual_records",
        "src/backend/tests/semantic/test_v1_1_catalog_guard.py::test_current_dxf_roundtrip_requirement_is_executable",
        "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_floor_plan_uses_two_face_wall_lines_from_wall_graph",
        "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_exterior_wall_loop_is_closed_from_canonical_wall_model",
        "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_door_and_window_blocks_carry_object_xdata",
        "src/backend/tests/semantic/test_future_document_quality.py::test_actual_plan_source_reader_rejects_changed_ink",
        "src/backend/tests/semantic/test_future_document_quality.py::test_actual_wet_final_frame_preserves_newly_visible_source_context",
        "src/backend/tests/semantic/test_future_document_quality.py::test_actual_final_crop_truth_rejects_newly_visible_wall_loss",
        "src/backend/tests/semantic/test_v1_1_catalog_guard.py::test_current_wall_opening_requirements_are_executable",
        "src/backend/tests/services/test_phase28i_pump_supply_source.py",
        "src/backend/tests/services/test_phase28i_report_pump_roles.py",
        "src/backend/tests/services/test_phase28_calculation_evidence.py",
        "src/backend/tests/services/test_pdf_archival.py",
        "src/backend/tests/semantic/test_future_document_quality.py::test_pdf_exports_validate_against_pdfa_profile",
        "scratch/test_phase28i_roof_runtime_replay.py",
        "src/backend/tests/services/test_sanitary_annotation_layout.py",
        "src/backend/tests/services/test_phase28i_power_static_feedback.py",
        "src/backend/tests/services/test_phase28_architectural_dxf_views.py",
        "src/backend/tests/services/test_phase28_drawing_set_model.py",
        "src/backend/tests/services/test_phase28i_onefloor_routing_pipeline.py",
        "src/backend/tests/services/test_phase27_electrical_models.py",
        "src/backend/tests/services/test_phase28i_rcp_curve_geometry.py",
        "src/backend/tests/services/test_phase28i_rcp_leader_overlap.py",
        "src/backend/tests/services/test_phase28i_stair_direction_crop.py",
        "src/backend/tests/services/test_phase28i_public_layout_power_crop.py",
        "src/backend/tests/services/test_phase28i_report_sanitary_source.py",
        "src/backend/tests/services/test_phase28i_report_rcp_source.py",
        "src/backend/tests/services/test_phase28i_report_orientation.py",
        "src/backend/tests/unit/test_phase28i_frontage_frame.py",
        "src/backend/tests/unit/test_floor_plan_pdf_scale_bar.py",
        "src/backend/tests/unit/test_phase28i_room_source_quantities.py",
        "src/backend/tests/unit/test_phase28i_positive_brief_contract.py",
        "src/backend/tests/unit/test_phase28i_same_spec_semantics.py",
        "src/backend/tests/unit/test_phase28i_rcp_overview_capacity.py",
        "src/backend/tests/unit/test_phase28i_drawing_repeat_provenance.py",
        "src/backend/tests/services/test_phase28i_report_sld_pdf.py",
        "src/backend/tests/services/test_phase28i_report_roof_views.py",
        "src/backend/tests/services/test_phase28i_report_roof_source.py",
        "src/backend/tests/services/test_phase28i_report_roof_host.py",
        "src/backend/tests/services/test_phase28i_report_parking_access.py",
        "src/backend/tests/services/test_phase28i_report_solar_sld.py",
        "src/backend/tests/test_generators.py::TestSLDGenerator",
        "src/backend/tests/services/test_phase27_sanitary_route_model.py",
        "src/backend/tests/services/test_phase28_mep_dxf_mapper.py",
        "src/backend/tests/services/test_phase28i_cad_truth_contracts.py",
        "src/backend/tests/test_layout_engine.py",
        "src/backend/tests/test_opening_layout.py",
        "src/backend/tests/test_room_program.py",
        "src/backend/tests/calculators/test_phase28i_public_circulation_evidence.py",
        "src/backend/tests/calculators/test_phase28i_report_source_regressions.py",
        "src/backend/tests/calculators/test_architecture.py",
        "src/backend/tests/calculators/test_phase28i_site_equipment_source.py",
        "src/backend/tests/calculators/test_phase28i_stair_lighting_geometry.py",
        "src/backend/tests/calculators/test_phase28i_stair_inventory_source.py",
        "src/backend/tests/test_architecture_snapshot.py::test_stair_source_survives_snapshot_restore_and_export_without_aliasing",
        "src/backend/tests/unit/test_spec_revise.py::TestReviseSpec",
        *(UNIT + name for name in (
            "test_phase28i_fixed_paper_ink.py", "test_phase28i_rail_admission_actual.py",
            "test_phase28i_actual_routing_work.py",
            "test_phase28i_grid_edge_keys.py",
            "test_phase28i_column_source_transport.py",
            "test_phase28i_stair_surface_type_contract.py",
            "test_phase28i_arch_source_dimension.py",
            "test_phase28i_bounded_room_layout.py", "test_phase28i_compact_room_profile.py",
            "test_phase28i_public_room_packing.py", "test_phase28i_source_footprint.py",
            "test_phase28i_stair_access_source.py", "test_phase28i_stair_connected_layout.py",
            "test_phase28i_hallway_source_design.py", "test_phase28i_protected_layout_constraints.py",
            "test_phase28i_wet_dimension_context.py", "test_phase28i_native_owners.py",
            "test_phase28i_wet_room_paper_capacity.py",
            "test_phase28i_native_crop_axis.py", "test_phase28i_numeric_linetype.py",
            "test_phase28i_rcp_stair_coverage.py", "test_phase28i_rcp_full_floor_truth.py",
            "test_phase28i_rcp_full_floor_native.py",
            "test_phase28i_api_overhead_crop_native.py",
            "test_phase28i_native_rcp_ci.py", "test_phase28i_rcp_native_text.py",
            "test_phase28i_cad_font_profile.py",
            "test_phase28i_cad_font_readback.py",
            "test_phase28i_api_font_consumer.py",
            "test_phase28i_scale_audit_viewports.py",
            "test_phase28i_current_audit_evidence.py",
            "test_phase28i_solar_roof_vocabulary.py",
            "test_phase28i_stair_visible_domain.py",
            "test_phase28i_power_dimension_clipping.py",
            "test_phase28i_power_dimension_producer.py",
            "test_phase28i_power_dimension_ownership.py",
            "test_phase28i_north_cross_space.py",
            "test_phase28i_cold_native_font.py",
            "test_phase28i_roof_source_eligibility.py",
            "test_phase28i_roof_drainage_delivery.py",
            "test_phase28i_roof_member_calculations.py",
            "test_phase28i_roof_frame_analysis.py",
            "test_phase28i_roof_framing_draft.py",
            "test_phase28i_roof_framing_search.py",
            "test_phase28i_section_gap_paper_height.py",
            "test_phase28i_roof_storey_surfaces.py",
            "test_phase28i_roof_material_visibility.py",
            "test_phase28i_dimension_graphics_readback.py",
            "test_phase28i_facade_visibility.py",
            "test_phase28i_unframed_stair_passage.py",
            "test_phase28i_dxf_repeat_metadata.py",
            "test_phase28i_floor_plate_source.py",
            "test_phase28i_wall_datum_source.py",
            "test_phase28i_floor_plate_projection.py",
            "test_phase28i_floor_plate_facade_datum.py",
            "test_phase28i_sanitary_installation_disclosure.py",
            "test_phase28i_sanitary_spatial_basis.py",
            "test_phase28i_wet_shared_opening_context.py",
            "test_phase28i_wet_final_ink_capacity.py",
            "test_phase28i_floor_plate_stair_support.py",
            "test_phase28i_elevation_dimensions.py",
            "test_phase28i_elevation_dimension_integration.py",
            "test_phase28i_elevation_pdf_scope.py",
            "test_phase28i_elevation_pdf_dimension_ink.py",
            "test_phase28i_cad_font_adoption.py",
            "test_phase28i_canonical_native_font.py",
            "test_phase28i_canonical_callout_pitch.py",
            "test_phase28i_native_dws_registry.py",
            "test_phase28i_annotation_ink_work.py",
            "test_phase28i_parallel_leader_constraints.py",
            "test_phase28i_sanitary_actual_joint_selection.py",
            "test_phase28i_sanitary_leader_landing.py",
            "test_phase28i_source_outline_routing.py",
            "test_phase28i_ceiling_finish_source.py",
            "test_phase28i_power_lighting_partition.py",
            "test_phase28i_truth_schedule_finite_source.py",
            "test_phase28i_discipline_type_contract.py",
            "test_phase28i_model_contract_source_bounds.py",
            "test_phase28i_invalid_viewport_scale.py",
            "test_phase28i_rendered_gate_source_controls.py",
            "test_phase28i_measurement_ink.py",
            "test_phase28i_sanitary_vertex_precision.py",
            "test_phase27g_mep_contract.py", "test_phase28h_solar_boq_contract.py",
            "test_phase28i_panel_oracle_register.py",
            "test_phase28i_source_numeric_protocols.py", "test_phase28i_stair_sketch_layout.py",
            "test_phase28i_sld_ci_coverage.py",
            "test_phase28i_direct_source_geometry.py", "test_lighting_rcp_source_parity.py",
            "test_pdf_ingetrazo_layout_quality.py",
            "test_phase28i_site_frontage.py",
            "test_phase28i_rcp_c5.py",
            "test_phase28i_sanitary_crop_label_ownership.py",
            "test_phase28i_wet_room_dimension_ownership.py",
            "test_phase28i_native_overhead.py", "test_phase28i_stair_visual_frame.py",
            "test_phase28i_site_equipment_fallback.py",
            "test_phase28i_annotation_contract_readback.py")), *SMOKE),
    "api": ("src/backend/tests/integration/test_phase28h_design_run_roundtrip.py"
            "::test_phase28i_report_actual_complete_power_export",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py"
            "::test_phase28i_report_actual_roof_floor_identity_transport",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py"
            "::test_phase28i_report_actual_panel_download_and_cad_component",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py"
            "::test_phase28i_report_actual_sld_pdf_readability_and_ports",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py"
            "::test_phase28i_report_actual_solar_sld_limits",
            "src/backend/tests/services/test_brief_materialization.py::TestBriefMaterialization",
            "src/backend/tests/integration/test_phase28i_stair_hosted_access.py",
            "src/backend/tests/integration/test_phase28i_recorded_prompt_public_access.py",
            "src/backend/tests/integration/test_phase28i_floor_plate_new_run.py",
            "src/backend/tests/integration/test_phase28i_roof_drainage_delivery.py",
            "src/backend/tests/integration/test_phase28i_roof_framing_delivery.py",
            "src/backend/tests/integration/test_phase28i_drawing_repeat_source.py",
            "src/backend/tests/services/test_phase28i_stair_sketch_materialization.py",
            "src/backend/tests/semantic/test_phase28i_rcp_export_coverage.py",),
    "smoke": SMOKE,
}
GROUPS = {"cad": 8, "api": 4, "smoke": 8, "unit": 8, "semantic": 8, "integration": 8}
SOURCE_PATHS = (
    "src/backend", "src/ai", "src/shared", "src/database", "src/frontend",
    "src/deploy", "Docker", ".github", ".gitattributes", "AGENTS.md", "pyproject.toml",
    "docker-compose.yml", "scratch/ci", "scratch/build_cad_rendered_drafting_evidence.py",
    "scratch/inspect_current_cad_native.py", "scratch/diagnose_phase28i_cold_native_font.py",
    "scratch/test_live_file_open_artifacts.py",
    "scratch/freeze_phase28i_test_sources.py", "scratch/post_test_oracles",
    "scratch/cad_quality_current_state_audit.py", "scratch/run_native_autocad_gate.ps1",
    "scratch/verify_live_sld_cad_parity.py",
    "scratch/test_phase28i_native_wet_media.ps1", "scratch/NativeCadPublisher.cs",
    "scratch/test_phase28i_native_full_floor_rcp_media.ps1",
    "scratch/inspect_canonical_dws_readback.py", "scratch/inspect_canonical_dws_usage.py",
    "scratch/diagnose_phase28i_roof_snapshot.py",
    "scratch/test_phase28i_roof_runtime_replay.py",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError("SHARD_" + message)


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def source_state() -> tuple[str, bool]:
    raw = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard",
                                   "-z", "--", *SOURCE_PATHS], cwd=ROOT)
    names = sorted(set(raw.decode().split("\0")) - {""})
    files = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
             if (ROOT / name).is_file() else "DELETED" for name in names}
    # Include our harness even when a developer has ignored scratch locally.
    for path in (ROOT / "scratch/ci").glob("*"):
        if path.is_file() and path.suffix in {".py", ".json", ".txt"}:
            files[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    dirty = subprocess.check_output(["git", "status", "--porcelain=v1", "--untracked-files=all",
                                     "--", *SOURCE_PATHS], cwd=ROOT)
    return digest(files), not bool(dirty.strip())


class ExecutionObserver:
    def __init__(self, progress: TextIO) -> None:
        self.progress = progress
        self.inventory: list[str] = []
        self.assigned: list[str] = []
        self.events: list[dict[str, Any]] = []
        self.collection_errors: list[str] = []

    def record_progress(self, event: dict[str, Any]) -> None:
        self.progress.write(json.dumps(event, separators=(",", ":")) + "\n")

    @pytest.hookimpl(hookwrapper=True, tryfirst=True)
    def pytest_collection_modifyitems(self, items):
        self.inventory = [item.nodeid for item in items]
        yield
        self.assigned = [item.nodeid for item in items]
        self.record_progress({"type": "assigned", "inventory_count": len(self.inventory), "assigned": self.assigned})

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append(str(report.longrepr))
            self.record_progress({"type": "collection_error", "nodeid": report.nodeid})

    def pytest_runtest_logstart(self, nodeid, location):
        self.record_progress({"type": "test_start", "nodeid": nodeid})

    def pytest_runtest_logreport(self, report):
        event = {"nodeid": report.nodeid, "when": report.when,
                 "outcome": report.outcome, "wasxfail": hasattr(report, "wasxfail"),
                 "duration": report.duration}
        self.events.append(event)
        self.record_progress({"type": "test_phase", **event})


def audit_reports(records: list[dict[str, Any]], *, suite: str,
                  expected_revision: str, run_id: str, attempt: str,
                  mode: str) -> dict[str, object]:
    require(suite in GROUPS and mode in {"ci", "local"}, "INVALID_AUDIT_ARGUMENTS")
    require(bool(re.fullmatch(r"[0-9a-f]{40}", expected_revision)), "INVALID_REVISION")
    require(bool(run_id) and bool(attempt), "MISSING_RUN_IDENTITY")
    count = GROUPS[suite]
    require(len(records) == count, f"MISSING_OR_EXTRA_GROUPS suite={suite}")
    require(all(type(row.get("group")) is int for row in records), "INVALID_GROUP")
    require(sorted(row["group"] for row in records) == list(range(1, count + 1)),
            "MISSING_DUPLICATE_OR_OUT_OF_RANGE_GROUP")
    baseline = records[0]
    inventory = baseline.get("inventory")
    require(isinstance(inventory, list) and bool(inventory) and
            all(isinstance(node, str) and node for node in inventory), "EMPTY_OR_INVALID_INVENTORY")
    require(len(inventory) == len(set(inventory)), "DUPLICATE_INVENTORY")
    for key in ("source_before", "dependencies"):
        require(isinstance(baseline.get(key), str) and
                bool(re.fullmatch(r"[0-9a-f]{64}", baseline[key])), "INVALID_FINGERPRINT")
    union: list[str] = []
    for row in records:
        group = row["group"]
        prefix = f"suite={suite} group={group} "
        for key, expected in (
            ("schema", "scaffold.cad-shard/1"), ("suite", suite), ("groups", count),
            ("revision", expected_revision), ("run_id", run_id), ("attempt", attempt),
            ("mode", mode), ("inventory", inventory),
            ("source_before", baseline["source_before"]),
            ("source_after", baseline["source_before"]),
            ("dependencies", baseline["dependencies"]),
        ):
            require(row.get(key) == expected, prefix + f"MISMATCH field={key}")
        require(row.get("collect_only") is False, prefix + "COLLECTION_IS_NOT_EXECUTION")
        require(row.get("collection_errors") == [], prefix + "COLLECTION_ERROR")
        require(type(row.get("exit_code")) is int and row["exit_code"] == 0,
                prefix + "NONZERO_OR_INVALID_EXIT")
        if mode == "ci":
            require(row.get("clean_before") is True and row.get("clean_after") is True,
                    prefix + "DIRTY_SOURCE")
        assigned = row.get("assigned")
        require(isinstance(assigned, list) and bool(assigned) and
                all(isinstance(node, str) and node in inventory for node in assigned),
                prefix + "EMPTY_OR_UNKNOWN_ASSIGNMENT")
        require(len(assigned) == len(set(assigned)), prefix + "DUPLICATE_ASSIGNMENT")
        events = row.get("events")
        require(isinstance(events, list), prefix + "MISSING_EXECUTION")
        actual = Counter()
        for event in events:
            require(isinstance(event, dict) and event.get("nodeid") in assigned and
                    event.get("when") in {"setup", "call", "teardown"}, prefix + "UNASSIGNED_EVENT")
            require(event.get("outcome") == "passed" and event.get("wasxfail") is False,
                    prefix + f"FAILED_SKIPPED_OR_XFAIL node={event['nodeid']} phase={event['when']}")
            actual[(event["nodeid"], event["when"])] += 1
        expected_events = Counter((node, phase) for node in assigned
                                  for phase in ("setup", "call", "teardown"))
        require(actual == expected_events, prefix + "MISSING_OR_DUPLICATE_EXECUTION_PHASE")
        union.extend(assigned)
    require(Counter(union) == Counter(inventory), "ASSIGNED_UNION_NOT_EXACT_COLLECTED_INVENTORY")
    return {"suite": suite, "groups": count, "collected": len(inventory), "executed": len(union)}


def execution_identity(revision: str, *, local: bool) -> tuple[str, str]:
    if local:
        return "local", "1"
    build_id = os.environ.get("SCAFFOLD_CLOUD_BUILD_ID")
    if build_id is not None:
        require(os.environ.get("GITHUB_ACTIONS") != "true", "AMBIGUOUS_HOSTED_CONTEXT")
        require(bool(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", build_id)),
                "HOSTED_BUILD_IDENTITY_REQUIRED")
        require(revision == os.environ.get("SCAFFOLD_CLOUD_BUILD_COMMIT"), "CHECKOUT_SHA_MISMATCH")
        return build_id, "1"
    require(os.environ.get("GITHUB_ACTIONS") == "true", "HOSTED_CONTEXT_REQUIRED")
    require(revision == os.environ.get("GITHUB_SHA"), "CHECKOUT_SHA_MISMATCH")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "")
    require(bool(run_id and attempt), "HOSTED_RUN_IDENTITY_REQUIRED")
    return run_id, attempt


def run(args: argparse.Namespace) -> int:
    require(not os.environ.get("PYTEST_ADDOPTS"), "ENVIRONMENT_TEST_FILTER_FORBIDDEN")
    require(args.suite != "smoke" or args.local, "SMOKE_IS_LOCAL_ONLY")
    require(1 <= args.group <= GROUPS[args.suite], "INVALID_GROUP")
    os.chdir(ROOT)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    run_id, attempt = execution_identity(revision, local=args.local)
    source_before, clean_before = source_state()
    require(args.local or clean_before, "DIRTY_SOURCE_BEFORE_EXECUTION")
    output = args.output.resolve()
    progress_path = output.with_suffix(".progress.jsonl")
    require(not output.exists() and not progress_path.exists(), "RECEIPT_OVERWRITE_FORBIDDEN")
    output.parent.mkdir(parents=True, exist_ok=True)
    command = ["-c", "src/backend/pytest.ini", "-o", "addopts=", "-k", "", "-m", "",
               "--maxfail=0", "-q", "--tb=short", "--splits", str(GROUPS[args.suite]),
               "--group", str(args.group), "--splitting-algorithm", "least_duration",
               "--durations-path", str(ROOT / "scratch/ci/cad_durations.json"),
               "--junitxml", str(output.with_suffix(".xml")),
               "--basetemp", str(output.parent / f"{args.suite}-{args.group}-temp"),
               *SUITES[args.suite]]
    if args.coverage:
        command.extend(["--cov=app", f"--cov-report=xml:coverage/backend-unit-{args.group}.xml", "--cov-report=term"])
    if args.collect_only:
        command.append("--collect-only")
    dependency_inventory = sorted((dist.metadata["Name"].lower(), dist.version)
                                  for dist in distributions() if dist.metadata["Name"])
    dependencies = digest(dependency_inventory)
    # Progress is line-buffered so a killed runner still leaves the last
    # started test. Only the final receipt can satisfy the suite audit.
    with progress_path.open("x", encoding="utf-8", buffering=1) as progress:
        observer = ExecutionObserver(progress)
        observer.record_progress({"type": "shard_start", "suite": args.suite, "group": args.group,
                                  "revision": revision, "run_id": run_id, "attempt": attempt})
        code = int(pytest.main(command, plugins=[observer]))
        observer.record_progress({"type": "pytest_exit", "exit_code": code})
    source_after, clean_after = source_state()
    record = {
        "schema": "scaffold.cad-shard/1", "suite": args.suite,
        "group": args.group, "groups": GROUPS[args.suite], "revision": revision,
        "run_id": run_id, "attempt": attempt,
        "mode": "local" if args.local else "ci", "source_before": source_before,
        "source_after": source_after, "dependencies": dependencies,
        "dependency_inventory": dependency_inventory,
        "clean_before": clean_before, "clean_after": clean_after,
        "inventory": observer.inventory, "assigned": observer.assigned,
        "events": observer.events, "collection_errors": observer.collection_errors,
        "exit_code": code, "collect_only": args.collect_only,
    }
    output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    require(source_before == source_after, "SOURCE_CHANGED_DURING_EXECUTION")
    require(args.local or clean_after, "DIRTY_SOURCE_AFTER_EXECUTION")
    # Preserve pytest exit codes. Successful collection still cannot pass aggregation.
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    execute = sub.add_parser("run")
    execute.add_argument("--suite", choices=SUITES, required=True)
    execute.add_argument("--group", type=int, required=True)
    execute.add_argument("--output", type=Path, required=True)
    execute.add_argument("--local", action="store_true")
    execute.add_argument("--collect-only", action="store_true")
    execute.add_argument("--coverage", action="store_true")
    aggregate = sub.add_parser("audit")
    aggregate.add_argument("--directory", type=Path, required=True)
    aggregate.add_argument("--output", type=Path, required=True)
    aggregate.add_argument("--local-smoke", action="store_true")
    aggregate.add_argument("--suites", nargs="+", choices=SUITES)
    args = parser.parse_args()
    if args.command == "run":
        return run(args)
    records = [json.loads(path.read_text(encoding="utf-8"))
               for path in sorted(args.directory.rglob("*.json"))]
    mode = "local" if args.local_smoke else "ci"
    require(not args.local_smoke or args.suites is None, "SMOKE_SUITE_OVERRIDE_FORBIDDEN")
    suites = ("smoke",) if args.local_smoke else tuple(args.suites or ("cad", "api"))
    require(len(suites) == len(set(suites)) and (args.local_smoke or "smoke" not in suites), "INVALID_AUDIT_SUITES")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    run_id, attempt = execution_identity(revision, local=args.local_smoke)
    require(all(isinstance(row, dict) and row.get("suite") in suites for row in records),
            "UNEXPECTED_RECEIPT")
    results = [audit_reports([row for row in records if row["suite"] == suite], suite=suite,
                            expected_revision=revision,
                            run_id=run_id, attempt=attempt, mode=mode)
               for suite in suites]
    require(len({(row["source_before"], row["dependencies"]) for row in records}) == 1,
            "CROSS_SUITE_SOURCE_OR_DEPENDENCY_MISMATCH")
    if not args.local_smoke:
        expected_source, clean = source_state()
        require(clean and records[0]["source_before"] == expected_source,
                "AGGREGATOR_CHECKOUT_DIFFERS_FROM_TESTED_SOURCE")
    output = args.output.resolve()
    require(not output.exists(), "AUDIT_OVERWRITE_FORBIDDEN")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"scope": "LOCAL_ONLY" if args.local_smoke else "HOSTED_TESTS_NOT_DEPLOYED_LIVE",
                                 "revision": revision, "results": results}, indent=2) + "\n",
                      encoding="utf-8")
    print(json.dumps(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
