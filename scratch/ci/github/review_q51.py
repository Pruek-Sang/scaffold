"""Run test files that Fast and Full do not select, one group at a time. Evidence only, no closure."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from regression import ROOT, local_database, publish_summary, run_suite

# Static lists. No branch name or commit message becomes a test command.
GROUPS = {
    "enclosed": (
        "tests/services/test_brief_materialization.py",
        "tests/api/test_hip_pilot.py",
    ),
    "controls": (
        "tests/services/test_phase28i_rcp_leader_overlap.py",
        "tests/unit/test_phase28i_protected_layout_constraints.py",
        "tests/geometry/test_db_to_dataclass_mapping.py",
        "tests/unit/test_outlet_plan_names.py",
        "tests/unit/test_phase3_4_bim_and_sheets.py",
    ),
    "panel-reader": (
        "tests/services/test_phase28i_report_panel_source.py::test_actual_panel_workbook_is_readable_by_installed_frontend_consumer",
    ),
    "a-g": (
        "tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28h_api_db_roundtrip_a_to_g",
    ),
    "layout-and-shaft": (
        "tests/integration/test_phase28i_compact_room_profile.py",
        "tests/integration/test_phase28i_site_validation.py",
        "tests/services/test_phase28i_stair_sketch_materialization.py",
        "tests/unit/test_phase28i_hallway_source_design.py",
    ),
    "layout-read": (
        "tests/integration/test_phase28i_compact_room_profile.py::test_original_brief_discloses_room_profile_and_recalculates[compact-fixed-parking]",
        "tests/integration/test_phase28i_site_validation.py::test_actual_initial_draft_hallway_is_disclosed_and_replayed[electrical-only]",
    ),
    "shaft": (
        "tests/services/test_phase28i_stair_sketch_materialization.py",
    ),
    "snapshot": (
        "tests/unit/test_spec_revise.py",
        "tests/unit/test_phase28i_same_spec_semantics.py",
    ),
    "doc-contracts": (
        "tests/semantic/test_phase_23_6_contracts.py",
        "tests/semantic/test_xlsx_content.py",
    ),
    "replay": (
        "tests/integration/test_phase28i_compact_room_profile.py",
        "tests/integration/test_phase28i_site_validation.py::test_actual_initial_draft_hallway_is_disclosed_and_replayed",
    ),
    "owner-docs": (
        "tests/encoding/test_document_encoding.py",
        "tests/encoding/test_english_first.py",
        "tests/encoding/test_thai_encoding.py",
        "tests/foundation/test_fixture_loader.py",
        "tests/foundation/test_legacy_path_guard.py",
        "tests/foundation/test_lineage_helper.py",
        "tests/rag/test_citation_relevance.py",
        "tests/rag/test_corpus_boundary.py",
        "tests/rag/test_embedding_mode.py",
        "tests/rag/test_rag_corpus_integrity.py",
        "tests/review_packet/test_review_packet_service.py",
        "tests/semantic/test_future_document_quality.py",
        "tests/semantic/test_generator_content_depth.py",
        "tests/semantic/test_geometry_document_content.py",
        "tests/semantic/test_mojibake_guard.py",
        "tests/semantic/test_negative_controls.py",
        "tests/semantic/test_pdf_architecture.py",
        "tests/semantic/test_pdf_civil.py",
        "tests/semantic/test_pdf_content.py",
        "tests/semantic/test_pdf_cross.py",
        "tests/semantic/test_pdf_electrical.py",
        "tests/semantic/test_pdf_sanitary.py",
        "tests/semantic/test_phase28_electrical_placements.py",
        "tests/semantic/test_xlsx_load_schedule.py",
        "tests/semantic/test_xlsx_schedules.py",
        "tests/unit/test_outlet_plan_names.py",
    ),
    "room-diagnostics": (
        "tests/geometry/test_db_to_dataclass_mapping.py",
        "tests/integration/test_phase28i_compact_room_profile.py",
        "tests/integration/test_phase28i_site_validation.py::test_actual_initial_draft_hallway_is_disclosed_and_replayed",
    ),
    "live-contract": (
        "tests/golden/test_live_acceptance_test_contracts.py",
    ),
    "legacy-018": (
        "tests/live/test_wave1d_smoke.py",
    ),
    "e4": (
        "tests/unit/test_outlet_plan_names.py",
        "tests/semantic/test_future_document_quality.py::test_e4_subtitles_count_ink_and_disclose_missing_room_geometry",
    ),
    "sheets": (
        "tests/unit/test_phase3_4_bim_and_sheets.py",
    ),
    "fresh-1d": ("tests/live/test_wave1d_smoke.py",),
    "isolated-23": ("tests/live/test_wave_2_3_live.py",),
    "migration": (
        "tests/db/test_bim_core_chat.py",
        "tests/db/test_discipline_runtime.py",
        "tests/db/test_drawing_export_files.py",
        "tests/db/test_wave_0_migration.py",
    ),
    "lineage": (
        "tests/foundation/test_lineage_helper.py",
        "tests/semantic/test_negative_controls.py",
        "tests/test_export_service.py",
    ),
    "remaining-c": (
        "tests/calculators/test_phase28i_stair_lighting_geometry.py",
        "tests/db/test_rag_pgvector.py",
        "tests/generators/test_phase28i_edge_tolerance_replay.py",
        "tests/generators/test_phase28i_faceted_relief.py",
        "tests/generators/test_phase28i_link_stability_landing.py",
        "tests/generators/test_phase28i_member_support_resize.py",
        "tests/generators/test_phase28i_raised_shaft.py",
        "tests/generators/test_phase28i_receiver_inset.py",
        "tests/generators/test_phase28i_solid_bearing_hub_refit.py",
        "tests/generators/test_phase28i_splitting_reinforcement.py",
        "tests/integration/test_phase28i_stair_source_component.py",
        "tests/services/test_phase27_wave0_contracts.py",
        "tests/unit/test_phase28i_contact_embedment_resize.py",
        "tests/unit/test_phase28i_contact_mesh_refinement.py",
        "tests/unit/test_phase28i_design_first_delivery.py",
        "tests/unit/test_phase28i_integrated_design_qualification.py",
        "tests/unit/test_phase28i_lateral_link_fit.py",
        "tests/unit/test_phase28i_level2_assembly_rating.py",
        "tests/unit/test_phase28i_link_wind_design.py",
        "tests/unit/test_phase28i_mesh_wind_profile.py",
        "tests/unit/test_phase28i_numeric_linetype.py",
        "tests/unit/test_phase28i_physical_qualification.py",
        "tests/unit/test_phase28i_portable_load_review.py",
        "tests/unit/test_phase28i_preliminary_wind_load_basis.py",
        "tests/unit/test_phase28i_project_wind_replacement.py",
        "tests/unit/test_phase28i_rail_admission_actual.py",
        "tests/unit/test_phase28i_reference_pressure.py",
        "tests/unit/test_phase28i_roof_frame_replay_scope.py",
        "tests/unit/test_phase28i_roof_framing_search.py",
        "tests/unit/test_phase28i_shared_load_basis.py",
        "tests/unit/test_phase28i_shell_matrix_producer.py",
        "tests/unit/test_phase28i_shell_matrix_resize.py",
        "tests/unit/test_phase28i_stair_connected_layout.py",
        "tests/unit/test_phase3_4_bim_and_sheets.py",
        "tests/unit/test_rag_runtime_role.py",
    ),
    "contract": (
        "tests/golden/test_live_acceptance_test_contracts.py",
        "tests/golden/test_phase28i_report_browser_gate_contract.py",
        "tests/governance/test_future_governance_contracts.py",
    ),
    "database": (
        "tests/api/test_assumptions.py",
        "tests/api/test_catalog.py",
        "tests/api/test_conversations.py",
        "tests/api/test_elements.py",
        "tests/api/test_filtering.py",
        "tests/api/test_floors.py",
        "tests/api/test_rooms.py",
        "tests/api/test_sorting.py",
        "tests/api/test_specs.py",
        "tests/db/test_bim_core_chat.py",
        "tests/db/test_design_brief_catalog.py",
        "tests/db/test_design_run_spec_cascade.py",
        "tests/db/test_discipline_runtime.py",
        "tests/db/test_drawing_export_files.py",
        "tests/db/test_floor_elevation_fields.py",
        "tests/db/test_phase28_structural_profile_migration.py",
        "tests/db/test_run_results_boq.py",
        "tests/db/test_wave_0_migration.py",
        "tests/db/test_wave_1_catalog_price.py",
        "tests/live/test_wave1d_smoke.py",
    ),
    "generators": (
        "tests/calculators/test_phase28i_public_circulation_evidence.py",
        "tests/calculators/test_phase28i_report_source_regressions.py",
        "tests/exports/test_a6_a7_c4_x3_future.py",
        "tests/generators/test_drawing_convention.py",
        "tests/generators/test_phase28i_bearing_contact_weight.py",
        "tests/generators/test_phase28i_civil_link_resistance.py",
        "tests/generators/test_phase28i_contact_stiffness.py",
        "tests/generators/test_phase28i_lapin_rc_replay.py",
        "tests/generators/test_phase28i_roof_cut_load_transfer.py",
        "tests/generators/test_phase28i_roof_flexible_plate_contact.py",
        "tests/generators/test_phase28i_roof_normal_pressure_transfer.py",
        "tests/generators/test_phase28i_roof_pressure_zones.py",
        "tests/generators/test_phase28i_roof_role_sections_delivery.py",
    ),
    "integration": (
        "tests/geometry/test_construction_grade_guards.py",
        "tests/geometry/test_db_to_dataclass_mapping.py",
        "tests/integration/test_api_smoke.py",
        "tests/integration/test_brief_ab.py",
        "tests/integration/test_phase28i_ac_conditioning_source.py",
        "tests/integration/test_phase28i_compact_room_profile.py",
        "tests/integration/test_phase28i_drawing_repeat_source.py",
        "tests/integration/test_phase28i_electrical_spatial_ownership.py",
        "tests/integration/test_phase28i_recorded_prompt_public_access.py",
        "tests/integration/test_phase28i_site_frontage.py",
        "tests/integration/test_phase28i_site_layout_bounds.py",
        "tests/integration/test_phase28i_site_validation.py",
        "tests/integration/test_phase28i_source_footprint.py",
        "tests/integration/test_phase28i_stair_hosted_access.py",
        "tests/integration/test_session_flow.py",
        "tests/test_export_service.py",
        "tests/test_geometry_selection.py",
        "tests/test_layout_engine.py",
        "tests/test_room_program.py",
    ),
    "documents": (
        "tests/semantic/test_phase_23_6_contracts.py",
        "tests/semantic/test_phase28i_rcp_export_coverage.py",
        "tests/semantic/test_xlsx_content.py",
        "tests/semantic/test_zip_manifest.py",
        "tests/services/test_phase28i_archive_integrity.py",
        "tests/services/test_phase28i_onefloor_routing_pipeline.py",
        "tests/services/test_phase28i_panel_long_identity.py",
        "tests/services/test_phase28i_power_static_feedback.py",
        "tests/services/test_phase28i_public_layout_power_crop.py",
        "tests/services/test_phase28i_rcp_curve_geometry.py",
        "tests/services/test_phase28i_rcp_leader_overlap.py",
        "tests/services/test_phase28i_report_architectural_source.py",
        "tests/services/test_phase28i_report_orientation.py",
        "tests/services/test_phase28i_report_panel_source.py",
        "tests/services/test_phase28i_report_parking_access.py",
        "tests/services/test_phase28i_report_pump_roles.py",
        "tests/services/test_phase28i_report_rcp_convention.py",
        "tests/services/test_phase28i_report_rcp_source.py",
        "tests/services/test_phase28i_report_roof_host.py",
        "tests/services/test_phase28i_report_roof_source.py",
        "tests/services/test_phase28i_report_roof_views.py",
        "tests/services/test_phase28i_report_sanitary_source.py",
        "tests/services/test_phase28i_report_stair_approach.py",
        "tests/services/test_phase28i_stair_direction_crop.py",
        "tests/services/test_phase28i_stair_sketch_materialization.py",
    ),
    "unit-1": (
        "tests/unit/test_bug_fixes_phase25.py",
        "tests/unit/test_db_url_normalization.py",
        "tests/unit/test_phase27g_migration_contract.py",
        "tests/unit/test_phase28i_api_font_consumer.py",
        "tests/unit/test_phase28i_canonical_callout_pitch.py",
        "tests/unit/test_phase28i_declared_trace_sources.py",
        "tests/unit/test_phase28i_edge_interval.py",
        "tests/unit/test_phase28i_elevation_pdf_dimension_ink.py",
        "tests/unit/test_phase28i_floor_plate_facade_datum.py",
        "tests/unit/test_phase28i_grid_edge_keys.py",
        "tests/unit/test_phase28i_lineage_north_fit.py",
        "tests/unit/test_phase28i_multiport_source.py",
        "tests/unit/test_phase28i_parallel_leader_constraints.py",
        "tests/unit/test_phase28i_power_dimension_ownership.py",
        "tests/unit/test_phase28i_rcp_c5.py",
        "tests/unit/test_phase28i_rcp_stair_coverage.py",
        "tests/unit/test_phase28i_roof_frame_analysis.py",
        "tests/unit/test_phase28i_roof_member_calculations.py",
        "tests/unit/test_phase28i_roof_storey_surfaces.py",
        "tests/unit/test_phase28i_sanitary_crop_label_ownership.py",
        "tests/unit/test_phase28i_scale_audit_viewports.py",
        "tests/unit/test_phase28i_site_equipment_fallback.py",
        "tests/unit/test_phase28i_source_footprint.py",
        "tests/unit/test_phase28i_split_serviceability.py",
        "tests/unit/test_phase28i_stair_sketch_layout.py",
        "tests/unit/test_phase28i_truth_schedule_finite_source.py",
        "tests/unit/test_phase28i_wet_dimension_context.py",
        "tests/unit/test_phase28i_wet_room_dimension_ownership.py",
        "tests/unit/test_source_status.py",
    ),
    "unit-2": (
        "tests/unit/test_conversation_state.py",
        "tests/unit/test_export_geometry_payload.py",
        "tests/unit/test_phase28i_annotation_contract_readback.py",
        "tests/unit/test_phase28i_arch_source_dimension.py",
        "tests/unit/test_phase28i_civil_resistance_kernels.py",
        "tests/unit/test_phase28i_dimension_graphics_readback.py",
        "tests/unit/test_phase28i_electrical_spatial_basis.py",
        "tests/unit/test_phase28i_elevation_pdf_scope.py",
        "tests/unit/test_phase28i_floor_plate_projection.py",
        "tests/unit/test_phase28i_invalid_viewport_scale.py",
        "tests/unit/test_phase28i_measurement_ink.py",
        "tests/unit/test_phase28i_north_cross_space.py",
        "tests/unit/test_phase28i_pdf_paper_contract.py",
        "tests/unit/test_phase28i_power_dimension_producer.py",
        "tests/unit/test_phase28i_rcp_full_floor_truth.py",
        "tests/unit/test_phase28i_receiver_design_loop.py",
        "tests/unit/test_phase28i_roof_individual_restraints.py",
        "tests/unit/test_phase28i_roof_rhs_joint_resistance.py",
        "tests/unit/test_phase28i_room_source_quantities.py",
        "tests/unit/test_phase28i_sanitary_installation_disclosure.py",
        "tests/unit/test_phase28i_section_gap_paper_height.py",
        "tests/unit/test_phase28i_sld_ci_coverage.py",
        "tests/unit/test_phase28i_source_numeric_protocols.py",
        "tests/unit/test_phase28i_split_sls_policy.py",
        "tests/unit/test_phase28i_stair_visual_frame.py",
        "tests/unit/test_phase28i_wall_datum_source.py",
        "tests/unit/test_phase28i_wet_dimension_crop.py",
        "tests/unit/test_phase28i_wet_room_paper_capacity.py",
        "tests/unit/test_spec_revise.py",
    ),
    "unit-3": (
        "tests/unit/test_cors_contract.py",
        "tests/unit/test_nlp_e2e.py",
        "tests/unit/test_phase28i_annotation_ink_work.py",
        "tests/unit/test_phase28i_bounded_room_layout.py",
        "tests/unit/test_phase28i_current_audit_evidence.py",
        "tests/unit/test_phase28i_discipline_type_contract.py",
        "tests/unit/test_phase28i_elevation_dimension_integration.py",
        "tests/unit/test_phase28i_facade_visibility.py",
        "tests/unit/test_phase28i_freeze_owner_inventory.py",
        "tests/unit/test_phase28i_lapin_rc_reference.py",
        "tests/unit/test_phase28i_model_contract_source_bounds.py",
        "tests/unit/test_phase28i_panel_oracle_register.py",
        "tests/unit/test_phase28i_power_dimension_clipping.py",
        "tests/unit/test_phase28i_power_lighting_partition.py",
        "tests/unit/test_phase28i_rcp_overview_capacity.py",
        "tests/unit/test_phase28i_rendered_gate_source_controls.py",
        "tests/unit/test_phase28i_roof_material_visibility.py",
        "tests/unit/test_phase28i_roof_role_sections.py",
        "tests/unit/test_phase28i_same_spec_semantics.py",
        "tests/unit/test_phase28i_sanitary_leader_landing.py",
        "tests/unit/test_phase28i_setback_source_numbers.py",
        "tests/unit/test_phase28i_solar_roof_vocabulary.py",
        "tests/unit/test_phase28i_source_outline_routing.py",
        "tests/unit/test_phase28i_stair_access_source.py",
        "tests/unit/test_phase28i_straight_vehicle_access.py",
        "tests/unit/test_phase28i_wet_crop_metadata.py",
        "tests/unit/test_phase28i_wet_final_ink_capacity.py",
        "tests/unit/test_rag_auth_config.py",
    ),
    "access": (
        "tests/test_child_resource_access.py",
        "tests/governance/test_pdpa_smoke.py",
        "tests/governance/test_production_safety.py",
        "tests/middleware/test_rate_limit_storage.py",
        "tests/api/test_totp.py",
        "tests/api/test_project_surface.py",
        "tests/live/test_ops_security_runtime.py",
        "tests/api/test_error_codes.py",
    ),
    "selected-c": (
        "tests/calculators/test_architecture.py",
        "tests/geometry/test_geometry_models_metadata.py",
        "tests/test_canvas_schema.py",
        "tests/unit/test_error_payload_encoding.py",
        "tests/unit/test_event_bus.py",
        "tests/unit/test_export_spec_version.py",
        "tests/unit/test_assumption_lifecycle.py",
        "tests/unit/test_phase28i_catalog_units.py",
        "tests/unit/test_phase28i_compact_room_profile.py",
        "tests/unit/test_phase28i_hallway_source_design.py",
        "tests/unit/test_phase28i_optional_export_manifest.py",
        "tests/unit/test_phase28i_protected_layout_constraints.py",
        "tests/unit/test_phase28i_public_room_packing.py",
        "tests/unit/test_phase28i_stair_surface_type_contract.py",
        "tests/unit/test_phase28i_preliminary_gravity_basis.py",
        "tests/unit/test_phase28i_rc_wind_path.py",
        "tests/unit/test_phase28i_roof_wind_enclosure_model.py",
        "tests/unit/test_phase28i_roof_wind_geometry_domain.py",
        "tests/unit/test_phase28i_thai_grid_sls.py",
        "tests/unit/test_phase28i_thai_sls.py",
        "tests/unit/test_phase28i_thai_strength_combinations.py",
        "tests/unit/test_phase28i_body_stress_screen.py",
        "tests/unit/test_phase28i_calculated_link_rating.py",
        "tests/unit/test_phase28i_independent_local_shaft.py",
        "tests/unit/test_phase28i_narrow_raised_solid_heads.py",
        "tests/unit/test_phase28i_roof_bearing_link_mechanics.py",
        "tests/unit/test_phase28i_roof_embedded_anchor_contact.py",
        "tests/unit/test_phase28i_roof_embedded_anchor_fit.py",
        "tests/unit/test_phase28i_roof_embedded_plate_fem.py",
        "tests/unit/test_phase28i_roof_screw_candidate.py",
        "tests/unit/test_phase28i_calculated_local_resistance.py",
        "tests/unit/test_phase28i_roof_elastic_stability.py",
        "tests/unit/test_phase28i_roof_material_catalog.py",
    ),
    "current": (
        "tests/encoding/test_document_encoding.py",
        "tests/encoding/test_english_first.py",
        "tests/encoding/test_thai_encoding.py",
        "tests/foundation/test_fixture_loader.py",
        "tests/foundation/test_legacy_path_guard.py",
        "tests/foundation/test_lineage_helper.py",
        "tests/rag/test_citation_relevance.py",
        "tests/rag/test_corpus_boundary.py",
        "tests/rag/test_embedding_mode.py",
        "tests/rag/test_rag_corpus_integrity.py",
        "tests/review_packet/test_review_packet_service.py",
        "tests/semantic/test_future_document_quality.py",
        "tests/semantic/test_generator_content_depth.py",
        "tests/semantic/test_geometry_document_content.py",
        "tests/semantic/test_mojibake_guard.py",
        "tests/semantic/test_negative_controls.py",
        "tests/semantic/test_pdf_architecture.py",
        "tests/semantic/test_pdf_civil.py",
        "tests/semantic/test_pdf_content.py",
        "tests/semantic/test_pdf_cross.py",
        "tests/semantic/test_pdf_electrical.py",
        "tests/semantic/test_pdf_sanitary.py",
        "tests/semantic/test_phase28_electrical_placements.py",
        "tests/semantic/test_xlsx_load_schedule.py",
        "tests/semantic/test_xlsx_schedules.py",
    ),
}
WITH_MESSAGES = frozenset({"controls", "layout-and-shaft", "shaft", "layout-read", "doc-contracts", "snapshot", "replay", "room-diagnostics", "live-contract", "e4", "sheets", "current", "selected-c"})


def outcome(case: ET.Element) -> ET.Element | None:
    for tag in ("failure", "error", "skipped"):
        found = case.find(tag)
        if found is not None:
            return found
    return None


def short_message(found: ET.Element) -> str:
    text = re.sub(r"(?:\x1b|#x1B)\[[0-9;]*m", "", found.get("message") or "")
    text = re.sub(r"eyJ[\w-]+(?:\.[\w-]+)+|(?<=://)[^/\s@]+@", "<removed>", text)
    return " ".join(text.split())[:1500]


def legacy_018(out: Path) -> None:
    import asyncio
    from sqlalchemy import text
    from alembic import command
    from alembic.config import Config
    from urllib.parse import urlsplit

    db = urlsplit(os.environ["DATABASE_URL"])
    if db.hostname != "127.0.0.1" or db.path != "/scaffold_ci" or db.port != 5432:
        raise RuntimeError("Wave 1D requires an isolated runner DB")

    def offline(event, args):
        if event in ("socket.connect", "socket.getaddrinfo"):
            host = args[1][0] if event == "socket.connect" else args[0]
            if host not in ("127.0.0.1", "localhost", "::1", "", None):
                raise PermissionError("Nonlocal address")

    sys.addaudithook(offline)
    sys.path[:0] = [str(ROOT / "src/backend"), str(ROOT)]
    directory = ROOT / "src/database/migrations"
    cfg = Config(str(directory / "alembic.ini"))
    cfg.set_main_option("script_location", str(directory))
    command.upgrade(cfg, "018_fix_voltage_230v")

    async def ingest():
        from app.core.database import _get_session_factory
        from app.services.rag import RagService

        factory = _get_session_factory()
        async with factory() as session:
            result = await RagService(session).ingest(
                knowledge_root=str(ROOT / "src/RAG Knowledge"), embedding_mode="none"
            )
            version = await session.scalar(text("select version_num from alembic_version"))
            sources = await session.scalar(text("select count(*) from bim.rag_sources"))
            chunks, vectors = (await session.execute(text(
                "select count(*), count(embedding) from bim.rag_chunks"
            ))).one()
            assert version == "018_fix_voltage_230v"
            assert sources == result.source_count >= 15
            assert chunks == result.chunk_count >= sources
            assert vectors == result.embedded_chunk_count == 0
            assert not any("/qa/" in path for path in result.source_paths)
            (out / "sources.json").write_text(json.dumps(dict(
                version=version, sources=sources, chunks=chunks, vectors=vectors,
                documents=result.source_paths,
            ), ensure_ascii=False, indent=2), encoding="utf8")

    asyncio.run(ingest())


def main() -> None:
    env = os.environ
    if (env.get("GITHUB_REF") != "refs/heads/worker/codex/bim124-q51-followup-20261226"
            or env.get("GITHUB_EVENT_NAME") != "push"
            or env.get("GITHUB_ACTIONS") != "true" or env.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or env.get("GITHUB_REPOSITORY") != "Pruek-Sang/scaffold"):
        raise RuntimeError("Access checks require a hosted SCAFFOLD runner")
    group = sys.argv[1]
    files = GROUPS[group]
    out = ROOT / "_access_report"
    out.mkdir()
    # Pins every database URL to the local service container, including the file marked live.
    local_database(5432, None)
    missing, bad, total = [], 0, 0
    if group in {"legacy-018", "fresh-1d"}:
        env["RUN_WAVE1D"] = "1"
    if group == "isolated-23":
        env["RUN_LIVE_WAVE23"] = "1"
    messages: list[dict[str, str | None]] = []
    with TemporaryDirectory() as tmp:
        if group == "legacy-018":
            legacy_018(out)
        else:
            run_suite("migrate", Path(tmp))
        for name in files:
            xml = Path(tmp) / (Path(name).stem + ".xml")
            # One process for each file, so one broken import cannot hide the other files.
            extra: list[str] = []
            if group == "owner-docs" and name.endswith("test_future_document_quality.py"):
                # Keep the document and frozen PV replay cases. Optional CAD exports
                # are out of scope per the December 17 owner decision.
                extra = ["-k", "not (test_dxf or test_actual_titleblock_raw_owner_roundtrip or "
                         "test_actual_wet_final_frame or test_actual_final_crop_truth or "
                         "test_actual_plan_source_reader or test_zip_manifest_hashes_match_archive_entries)"]
            result = subprocess.run(
                [sys.executable, "-B", "-m", "pytest", f"--rootdir={ROOT}", "-c", "pytest.ini",
                 "-o", "addopts=", "-p", "no:cacheprovider", f"--junitxml={xml}", *extra, name],
                cwd=ROOT / "src/backend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if not xml.is_file():
                missing.append(name)
                print(f"NO REPORT {name}, pytest exit {result.returncode}")
                continue
            tree = ET.parse(xml)
            cases = list(tree.iter("testcase"))
            skipped = [c for c in cases if c.find("skipped") is not None]
            failed = [c for c in cases if outcome(c) is not None and c not in skipped]
            # Read the details first: publish_summary replaces them with fingerprints.
            details = {c: (re.findall(r"(?m)^((?:tests|app)/[a-zA-Z0-9_/]+\.py:\d+):", found.text or ""),
                           short_message(found))
                       for c in cases if (found := outcome(c)) is not None}
            publish_summary(out / xml.name, tree)
            total += len(cases)
            bad += len(failed)
            if not cases or (result.returncode and not failed):
                missing.append(name)
            print(f"{name}: {len(cases) - len(failed) - len(skipped)} passed, {len(failed)} failed, "
                  f"{len(skipped)} skipped, pytest exit {result.returncode}")
            for case in failed + skipped:
                # Other groups print names and source lines only, never exception text.
                lines, message = details[case]
                kind = "SKIPPED" if case in skipped else "FAILED"
                print("  ", kind, case.get("classname"), case.get("name"), lines[-3:])
                if group not in WITH_MESSAGES:
                    messages.append({"file": name, "case": case.get("name"), "kind": kind,
                                     "where": " ".join(lines[-3:]), "message": None})
                if group in WITH_MESSAGES:
                    messages.append({"file": name, "case": case.get("name"), "kind": kind, "message": message, "where": " ".join(lines[-3:])})
    if messages:
        (out / "messages.json").write_text(
            json.dumps(messages, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    (out / "scope.json").write_text(json.dumps({
        "revision": env["GITHUB_SHA"], "run": env["GITHUB_RUN_ID"], "attempt": env["GITHUB_RUN_ATTEMPT"],
        "group": group, "files": files, "no_report": missing, "cases": total, "failed": bad, "closure": False,
    }, indent=2) + "\n", encoding="utf8")
    if missing or bad:
        raise RuntimeError(f"{bad} of {total} cases failed, {len(missing)} files incomplete")


if __name__ == "__main__":
    main()
