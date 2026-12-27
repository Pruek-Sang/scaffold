#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$PWD"
mkdir -p "$REPO_ROOT/_cb_live_report"
rc=0

echo "=== [1/4] Ruff (backend + ai + cloudbuild) ==="
ruff check src/backend/app/ src/ai/ src/deploy/cloudbuild/ || rc=1

echo "=== [2/4] Mypy (backend app) ==="
(cd src/backend && mypy app/ --ignore-missing-imports) || rc=1

echo "=== [3/4] XFail Budget Guard ==="
python -c "
import pathlib, re, yaml
actual = sum(len(re.findall(r'@pytest\.mark\.xfail', p.read_text(encoding='utf-8', errors='ignore')))
             for p in pathlib.Path('src/backend/tests').rglob('*.py'))
data = yaml.safe_load(pathlib.Path('xfail_budget.yml').read_text(encoding='utf-8'))
budget = int(data['budgets'][data['current_phase']]['max_xfail'])
print(f'XFail markers: {actual} / budget {budget}')
raise SystemExit(0 if actual <= budget else 1)
" || rc=1

python scratch/ci/ticket_gate.py check
echo "=== [4/4] Lean High-Signal Contract & Release Suite ==="
# On Full these unit contracts already run under the same conftest.
# Standalone SLD exercises a separate --noconftest contract below.
if [[ "$FULL" != true ]]; then
  # The frozen pump regression reads the generated PDF/A on Fast as well as Full.
  python scratch/ci/install_verapdf.py --directory "$HOME/.cache/verapdf"
  export SCAFFOLD_VERAPDF="$HOME/.cache/verapdf/installed/verapdf"
fi
extra=(
  tests/services/test_phase28i_pump_supply_source.py::test_legacy_frozen_pump_does_not_backfill_main_from_unbound_spec
  tests/services/test_phase28_mep_dxf_mapper.py::test_one_light_inventory_reaches_real_pdf_and_schedule_geometry
  tests/services/test_runtime_spec.py::test_brief_soil_units_and_explicit_value_survive_an_unrelated_revision
  tests/services/test_phase28_architectural_dxf_views.py::test_elevation_pdf_paints_roofs_and_walls_in_depth_order
  # Read the issued workbooks and ZIP packages back on Fast. The main-only Full matrix owns both files too.
  tests/semantic/test_xlsx_content.py
  tests/semantic/test_zip_manifest.py
  # Read printed sheets, placements and schedules in both Fast and Full.
  tests/semantic/test_geometry_document_content.py
  tests/semantic/test_pdf_architecture.py
  tests/semantic/test_pdf_civil.py
  tests/semantic/test_pdf_cross.py
  tests/semantic/test_pdf_electrical.py
  tests/semantic/test_pdf_sanitary.py
  tests/semantic/test_phase28_electrical_placements.py
  tests/semantic/test_xlsx_load_schedule.py
  tests/semantic/test_xlsx_schedules.py
  tests/semantic/test_document_controls.py
  tests/semantic/test_document_text.py
  tests/semantic/test_document_generators.py
  tests/semantic/test_document_pdfs.py
  tests/semantic/test_document_quality.py
  tests/unit/test_list_exports_metadata_query.py
  tests/unit/test_export_and_design_run_responsiveness.py
  tests/unit/test_brief_conversation_concurrency.py
  tests/unit/civil/test_civil_v2_benchmarks.py
  tests/unit/civil/test_lateral_analysis.py
  tests/unit/civil/test_rc_detailing_and_supports.py
  tests/unit/test_roof_site_wind.py
  tests/unit/test_structural_basis_register.py
  tests/unit/bim_lapin/test_bim_lapin_bridge.py
  tests/unit/bim_lapin/test_pilot_pipe_study.py
  # Exercise the new BIM124 unit cases on Fast before they enter the main-only Full matrix.
  # Cover both MUJI hands, including the persisted columns and footings after mirroring.
  tests/services/test_brief_materialization.py::test_sc_muji_pilot
  tests/services/test_pump_calc_site_head.py
  tests/unit/test_section_foundations.py
  tests/unit/civil/test_framing_register.py
  tests/unit/civil/test_rc_detailing_and_supports.py
  tests/unit/test_roof_support_register.py
  tests/unit/test_roof_site_wind.py
  tests/unit/test_roof_joints_and_ceiling_zones.py
  tests/unit/test_open_area_details.py
  tests/unit/test_stair_details.py
  tests/unit/test_opening_details.py
  tests/unit/test_elevation_materials.py
  tests/unit/test_floor_plan_setting_out.py
  tests/unit/test_floor_notes_fit.py
  tests/unit/test_floor_plan_references.py
  tests/unit/test_walk_clearance.py
  tests/unit/test_design_checks.py
  tests/unit/test_professional_inputs.py
  tests/unit/test_site_setting_out.py
  tests/unit/test_furniture_fit.py
  tests/unit/test_cover_sheet_content.py
  tests/unit/test_structural_basis_register.py
  tests/unit/test_pipe_line_sheet.py
  tests/unit/test_short_audit_ref.py
  tests/unit/test_conduit_detour.py
  tests/generators/test_door_window_schedule_generator.py
  tests/unit/test_section_dimensions.py
  tests/unit/test_section_cut_model.py
  tests/unit/test_sld_supply_sheet.py
  tests/unit/test_wall_outlet_review.py
  tests/unit/bim_lapin/test_bim_quantity_readback.py
  tests/unit/civil/test_column_readback.py
  tests/unit/test_wet_room_details.py
  tests/unit/test_sanitary_site_works.py
  tests/unit/test_fixture_connection_sheet.py
  tests/unit/test_wet_room_sheet.py
  tests/unit/test_thai_pdf_font.py
  tests/unit/test_outlet_plan_names.py
  tests/unit/test_electrical_route_sheet.py
  tests/unit/test_phase28i_site_frontage.py
  tests/unit/test_phase28h_solar_boq_contract.py::test_boq_renderer_reports_quantity_trace_scope_from_frozen_run
  tests/unit/test_phase28i_estimate_review.py
  tests/services/test_phase28i_pump_calc_soil_slope_row.py
  tests/unit/test_phase27g_mep_contract.py::test_sld_paginates_large_panels_without_dropping_circuits
  tests/unit/test_phase27g_mep_contract.py::test_generated_mep_drawings_pass_objective_raster_oracles
  tests/services/test_pdf_archival.py::test_captured_sld_identifier_uses_readable_measured_columns
  tests/services/test_phase27_electrical_models.py::test_load_classes_follow_circuit_type_across_panel_workbook_and_sld
  tests/unit/test_phase28i_inclined_pipe_clearance.py
  tests/unit/test_rag_brief_contract.py
  tests/unit/test_phase28i_positive_brief_contract.py
  tests/unit/test_phase14_price_and_opening_consistency.py
  tests/unit/test_phase28i_coordination_closeout.py
  tests/unit/test_phase28i_site_validation_workflow.py::test_explicit_setback_wins_over_inferred_alias
)
if [[ "$FULL" == true ]]; then
  extra=()
  # Full shards have separate PostgreSQL services. Migrate this one before
  # pytest seeds admin.roles, without repeating HIP or cloning another DB.
  python -u scratch/ci/regression.py backend-db
else
  # Catch the four HIP API failures early on ordinary pushes only.
  # Full owns these exact parameter IDs on all Full/Live/CD runs.
  python -u scratch/ci/regression.py hip || rc=1
  (cd src/backend && PYTHONPATH="$REPO_ROOT" python -B ../../scratch/ci/inventory_check.py) || rc=1
fi
cd src/backend
PYTHONPATH="$REPO_ROOT" pytest -c pytest.ini -o addopts= \
  ../../scratch/ci/test_regression.py \
  ../../scratch/ci/test_full_matrix.py \
  ../../scratch/ci/test_github.py \
  ../../scratch/ci/github/test_parity.py \
  tests/db/test_seed_e2e_test_accounts.py \
  tests/foundation/test_fixture_loader.py \
  tests/foundation/test_lineage_helper.py \
  "${extra[@]}" \
  ../deploy/test/test_cloudbuild_reporter.py \
  ../deploy/test/test_gcs_evidence_fallback.py \
  ../deploy/test/test_cloud_run_release.py \
  ../deploy/test/test_cloudbuild_cd_contract.py \
  tests/db/test_ci_test_data_maintenance.py \
  tests/calculators/test_wall_surface_takeoff.py \
  tests/calculators/test_room_ventilation.py \
  tests/unit/test_exhaust_fans.py \
  tests/unit/test_split_ac_layout.py \
  tests/unit/test_mechanical_sheet.py \
  tests/unit/bim_lapin/test_cooling_routes.py \
  tests/test_opening_layout.py \
  tests/unit/test_pdf_run_reference.py \
  tests/unit/test_wave_2_3_contract_helpers.py::test_preview_accepts_partial_draft_but_never_an_empty_or_release_package \
  tests/unit/test_wave_2_3_contract_helpers.py::test_owner_package_names_the_documents_it_does_not_hold_yet \
  tests/unit/test_legacy_ceiling_section.py \
  tests/unit/test_floor_index_fit.py \
  tests/unit/test_a12_cutaway_projection.py \
  tests/unit/test_a12b_label_visibility.py \
  tests/unit/test_canvas_cased_opening_circulation.py \
  tests/encoding/test_document_encoding.py \
  tests/encoding/test_english_first.py \
  tests/encoding/test_thai_encoding.py \
  tests/governance/test_production_safety.py \
  tests/rag/test_citation_relevance.py \
  tests/rag/test_corpus_boundary.py \
  tests/rag/test_embedding_mode.py \
  tests/rag/test_rag_corpus_integrity.py \
  tests/review_packet/test_review_packet_service.py \
  tests/unit/civil/test_civil_v2_documents_readback.py \
  tests/unit/test_phase28i_ceiling_finish_source.py \
  --deselect=tests/unit/test_phase28i_ceiling_finish_source.py::test_supplied_plain_finish_is_drawn_with_its_real_material_height_and_lineage \
  --deselect=tests/unit/test_phase28i_ceiling_finish_source.py::test_primary_rcp_material_rows_are_actual_readable_paper_ink_inside_the_declared_band \
  --deselect=tests/unit/test_phase28i_ceiling_finish_source.py::test_explicit_grid_has_exact_source_spacing_and_is_clipped_to_its_room \
  --deselect=tests/unit/test_phase28i_ceiling_finish_source.py::test_mixed_floor_finish_gap_is_not_removed_for_the_unresolved_floor \
  --deselect=tests/unit/test_phase28i_ceiling_finish_source.py::test_absent_finish_retains_real_gap_instead_of_inventing_a_unit_fixture_material \
  --deselect=tests/unit/test_phase28i_ceiling_finish_source.py::test_device_inventory_without_room_source_cannot_resolve_the_finish_gap \
  --deselect=tests/unit/test_phase28i_ceiling_finish_source.py::test_serialized_finish_schedule_truth_rejects_printed_mutations \
  tests/unit/test_phase28i_elevation_pdf_contours.py \
  tests/unit/test_floor_plan_pdf_scale_bar.py \
  tests/unit/test_floor_plan_pdf_annotations.py \
  tests/generators/test_wave_d_dim_traceability.py::TestD3PdfTrace \
  tests/unit/test_pdf_ingetrazo_layout_quality.py \
  tests/unit/test_phase28i_site_runtime_packaging.py \
  tests/unit/test_preliminary_wall_catalog.py \
  tests/unit/test_w1_03_stair_clearance_and_brief_notices.py \
  tests/unit/test_phase1_coherence_gate.py \
  tests/unit/test_w1_06_pdf_layout_polish.py \
  tests/unit/test_isolated_database.py \
  tests/middleware/test_refresh_clients.py \
  tests/unit/test_neon_read_budget.py \
  tests/unit/test_neon_export_budget.py \
  tests/unit/test_hot_water_study.py \
  tests/test_child_resource_access.py \
  tests/unit/test_lighting_rcp_source_parity.py \
  --junitxml="$REPO_ROOT/_cb_live_report/01-backend-fast.xml" \
  -v --tb=short || rc=1

PYTHONPATH="$REPO_ROOT" pytest -c pytest.ini -o addopts= --noconftest \
  tests/semantic/test_v1_1_catalog_guard.py \
  tests/unit/test_sld_reference_layout.py \
  tests/services/test_phase28i_report_sld_pdf.py \
  --deselect=tests/services/test_phase28i_report_sld_pdf.py::test_actual_sld_contract_reserves_readable_summary_paper \
  --deselect=tests/services/test_phase28i_report_sld_pdf.py::test_rendered_sld_a2_uses_declared_nts_with_a_fitted_viewport \
  --deselect=tests/services/test_phase28i_report_sld_pdf.py::test_sld_a2_paper_approval_rejects_other_scopes \
  --deselect=tests/services/test_phase28i_report_sld_pdf.py::test_actual_sld_cad_includes_source_grounding_and_real_power \
  --deselect=tests/services/test_phase28i_report_sld_pdf.py::test_summary_cad_reader_rejects_altered_real_note_ink \
  --deselect=tests/services/test_phase28i_report_sld_pdf.py::test_sld_limitation_header_has_its_own_measured_paper_band \
  --deselect=tests/services/test_phase28i_report_sld_pdf.py::test_actual_sld_wire_checks_use_glyphs_not_blank_columns \
  tests/services/test_phase28i_report_solar_sld.py \
  tests/test_generators.py::TestStructuralCalcGenerator::test_generates_valid_pdf \
  tests/test_generators.py::TestSLDGenerator \
  --junitxml="$REPO_ROOT/_cb_live_report/01c-backend-catalog-sld.xml" \
  -v --tb=short || rc=1

printf '%s\n' "$rc" > "$REPO_ROOT/_cb_live_report/stage1.exit"
exit "$rc"
