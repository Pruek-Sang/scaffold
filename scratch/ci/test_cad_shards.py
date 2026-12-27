"""Receipt protocol tests, not simulated CAD or Cloud acceptance."""
from __future__ import annotations

import copy
import ast
import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

import pytest
import yaml


def test_whole_automatic_roof_framing_source_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/unit/test_phase28i_roof_framing_draft.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_AUTOMATIC_ROOF_FRAMING_SOURCE")
    assert "src/backend/tests/integration/test_phase28i_roof_framing_delivery.py" in SUITES["api"], (
        "API_LANE_MISSING_AUTOMATIC_ROOF_FRAMING_SOURCE")
    assert "src/backend/tests/unit/test_phase28i_section_gap_paper_height.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_ACTUAL_SECTION_NOTE_PAPER_UNITS")


def test_whole_actual_stair_rcp_source_reader_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/services/test_phase28i_report_rcp_source.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_WHOLE_ACTUAL_STAIR_RCP_SOURCE_READER")


def test_whole_actual_orientation_source_reader_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/services/test_phase28i_report_orientation.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_WHOLE_ACTUAL_ORIENTATION_SOURCE_READER")


def test_whole_source_frontage_frame_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/unit/test_phase28i_frontage_frame.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_SOURCE_FRONTAGE_FRAME")


def test_whole_actual_pdf_scale_bar_reader_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/unit/test_floor_plan_pdf_scale_bar.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_ACTUAL_PDF_SCALE_BAR")


def test_whole_room_source_quantity_reader_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/unit/test_phase28i_room_source_quantities.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_ROOM_SOURCE_QUANTITY_READER")


def test_positive_brief_input_contract_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/unit/test_phase28i_positive_brief_contract.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_POSITIVE_BRIEF_INPUT_CONTRACT")


def test_actual_same_spec_semantic_reader_is_in_cad_lane():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/unit/test_phase28i_same_spec_semantics.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_ACTUAL_SAME_SPEC_SEMANTICS")


def test_whole_actual_drawing_repeat_provenance_is_in_cad_and_api_lanes():
    from scratch.ci.cad_shards import SUITES

    assert "src/backend/tests/unit/test_phase28i_drawing_repeat_provenance.py" in SUITES["cad"], (
        "CAD_LANE_MISSING_ACTUAL_DRAWING_REPEAT_PROVENANCE")
    assert "src/backend/tests/integration/test_phase28i_drawing_repeat_source.py" in SUITES["api"], (
        "CAD_API_LANE_MISSING_ACTUAL_DRAWING_REPEAT_SOURCE")


@pytest.mark.parametrize("job_name,suite,minimum_minutes", [
    ("test-backend", "unit", [45] * 8),
    ("document-semantic-gate", "semantic", [45] + [30] * 7),
    ("integration", "integration", [30] * 8),
])
def test_actual_hosted_python_gates_allow_the_complete_measured_inventory(job_name, suite, minimum_minutes):
    root = Path(__file__).resolve().parents[2]
    workflow = yaml.safe_load((root / ".github/workflows/ci-required.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"][job_name]
    timeout = job["timeout-minutes"]
    if type(timeout) is int:
        allowances = [timeout] * len(minimum_minutes)
    else:
        match = re.fullmatch(r"\$\{\{\s*matrix\.group == (\d+) && (\d+) \|\| (\d+)\s*\}\}", str(timeout))
        assert match, ("HOSTED_FULL_INVENTORY_DEADLINE_UNVERIFIED", job_name, timeout)
        group, selected, other = map(int, match.groups())
        allowances = [selected if index == group else other for index in range(1, len(minimum_minutes) + 1)]
    assert all(allowance >= minimum for allowance, minimum in zip(allowances, minimum_minutes, strict=True)), (
        "HOSTED_FULL_INVENTORY_DEADLINE_TOO_SHORT", job_name, allowances, minimum_minutes)
    assert job["strategy"]["matrix"]["group"] == list(range(1, 9))
    assert job["strategy"]["max-parallel"] == 8 and job["strategy"]["fail-fast"] is False
    command, = [step["run"] for step in job["steps"]
                if "scratch/ci/cad_shards.py run" in str(step.get("run", ""))]
    assert f"--suite {suite} --group ${{{{ matrix.group }}}}" in command


def test_required_python_shards_use_one_same_run_validator_artifact():
    root = Path(__file__).resolve().parents[2]
    workflow = yaml.safe_load((root / ".github/workflows/ci-required.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    preparation = jobs["prepare-verapdf"]
    upload, = [step["with"] for step in preparation["steps"] if step.get("uses") == "actions/upload-artifact@v4"]
    assert upload["name"] == "verapdf-installer-${{ github.run_id }}"
    assert upload["path"].endswith("/installer.zip") and upload["if-no-files-found"] == "error"
    assert any("scratch/ci/install_verapdf.py --download-to" in step.get("run", "")
               for step in preparation["steps"])
    assert "prepare-verapdf" in jobs["ci-pass"]["needs"]
    for name in ("test-backend", "integration", "document-semantic-gate"):
        assert "prepare-verapdf" in jobs[name]["needs"]
        setup, = [step["with"] for step in jobs[name]["steps"]
                  if step.get("uses") == "./.github/actions/setup-verapdf"]
        assert setup["installer-artifact"] == upload["name"]


def test_whole_integration_tree_and_receipt_audit_are_required_without_artifact_dumping():
    root = Path(__file__).resolve().parents[2]
    workflow = yaml.safe_load((root / ".github/workflows/ci-required.yml").read_text(encoding="utf-8"))
    runner = load_runner()
    assert runner.SUITES.get("integration") == ("src/backend/tests/integration/",), "CI_INTEGRATION_WHOLE_TREE_MISSING"
    assert runner.GROUPS["integration"] == 8
    assert "integration-suite-audit" in workflow["jobs"]["ci-pass"]["needs"], "CI_INTEGRATION_AUDITOR_NOT_REQUIRED"
    audit_job = workflow["jobs"]["integration-suite-audit"]
    assert "always()" in audit_job["if"] and "integration" in audit_job["needs"]
    assert any("--suites integration" in str(step.get("run", "")) for step in audit_job["steps"])
    upload, = [step["with"] for step in workflow["jobs"]["integration"]["steps"]
               if str(step.get("uses", "")).startswith("actions/upload-artifact@")]
    assert upload["retention-days"] == 7 and upload["if-no-files-found"] == "error"
    paths = upload["path"].splitlines()
    assert len(paths) == 3 and all("${{ matrix.group }}" in value for value in paths)
    assert all(value.endswith((".json", ".xml", ".progress.jsonl")) and "**" not in value for value in paths)
    command, = [step["run"] for step in workflow["jobs"]["integration"]["steps"]
                if "scratch/ci/cad_shards.py run" in str(step.get("run", ""))]
    arguments = shlex.split(command.replace("${{ matrix.group }}", "4"))
    output = (root / arguments[arguments.index("--output")+1]).resolve()
    uploaded = [(root / value.replace("${{ matrix.group }}", "4")).resolve() for value in paths]
    assert uploaded == [output, output.with_suffix(".xml"), output.with_suffix(".progress.jsonl")], (
        "CI_INTEGRATION_RECEIPT_UPLOAD_PATH_DIFFERS_FROM_ROOT_RELATIVE_RUNNER", output, uploaded)


def test_execution_progress_keeps_last_started_test_after_abrupt_exit(tmp_path):
    root = Path(__file__).resolve().parents[2]
    case = tmp_path / "test_interrupted_shard.py"
    case.write_text("import os\ndef test_passes():\n    assert True\n\n"
                    "def test_interrupted():\n    os._exit(17)\n", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    progress = tmp_path / "execution.progress.jsonl"
    final = tmp_path / "execution.json"
    driver = """
from pathlib import Path
import sys
import pytest
from scratch.ci.cad_shards import ExecutionObserver

with Path(sys.argv[2]).open('x', encoding='utf-8', buffering=1) as progress:
    config = Path(sys.argv[1]).with_name('pytest.ini')
    result = pytest.main(['-c', str(config), '-q', sys.argv[1]], plugins=[ExecutionObserver(progress)])
Path(sys.argv[3]).write_text(str(result), encoding='utf-8')
"""
    result = subprocess.run([sys.executable, "-c", driver, str(case), str(progress), str(final)],
                            cwd=root, capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 17, (result.stdout, result.stderr)
    assert not final.exists()
    events = [json.loads(line) for line in progress.read_text(encoding="utf-8").splitlines()]
    assert [row["when"] for row in events if row["type"] == "test_phase"
            and row["nodeid"].endswith("::test_passes")] == ["setup", "call", "teardown"]
    assert [row["when"] for row in events if row["type"] == "test_phase"
            and row["nodeid"].endswith("::test_interrupted")] == ["setup"]
    assert events[-2]["type"] == "test_start" and events[-2]["nodeid"].endswith("::test_interrupted")


@pytest.mark.parametrize("lane", ["cad", "semantic"])
def test_complete_archive_and_boq_contracts_are_selected(lane):
    configured = set(load_runner().SUITES[lane])
    assert "src/backend/tests/services/test_phase28i_archive_integrity.py" in configured, "ARCHIVE_INTEGRITY_CI_INVENTORY_MISSING"
    if lane == "cad":
        assert {
            "src/backend/tests/semantic/test_document_quality.py::test_xlsx_exports_preserve_formulas_units_and_totals",
            "src/backend/tests/semantic/test_document_quality.py::test_actual_boq_reader_rejects_single_cell_corruption",
            "src/backend/tests/semantic/test_future_document_quality.py::test_zip_manifest_hashes_match_archive_entries",
        } <= configured, "BOQ_ZIP_CURRENT_CONTRACT_CI_INVENTORY_MISSING"


@pytest.mark.parametrize("lane", ["cad", "semantic"])
def test_whole_pump_nominal_source_and_evidence_regressions_are_not_omitted(lane):
    assert {
        "src/backend/tests/services/test_phase28i_pump_supply_source.py",
        "src/backend/tests/services/test_phase28i_report_pump_roles.py",
        "src/backend/tests/services/test_phase28_calculation_evidence.py",
    } <= set(load_runner().SUITES[lane]), "PUMP_SOURCE_ROLE_EVIDENCE_CI_INVENTORY_MISSING"


@pytest.mark.parametrize("core", (
    "orthogonal_annotation_route", "cad_truth_gate", "stair_section_proof", "discipline_dxf_package",
    "sanitary_annotation_layout",
    "app.services.stair_surface_source",
    "architectural_plan_geometry",
    "dxf_section_elevation_views",
    "dxf_architectural_views",
    "drawing_set_model", "cad_package_contract",
    "cad_rendered_drafting_gate",
    "mep_dxf_mapper", "sanitary_route_model",
    "app.services.mep_materializer", "app.services.cross_artifact_trace",
    "app.services.calculators.site_equipment", "app.services.calculators.stair_geometry",
    "ceiling_finish_model", "site_footprint", "stair_presentation", "stair_plan_proof", "roof_material_presentation",
    "app.services.calculators.sanitary_placement", "app.services.calculators.stair_access",
    "app.services.calculators.residential_site_program", "app.services.calculators.hallway_design_source",
    "app.services.site_spec_fields",
    "electrical_model_proof", "electrical_panel_native_proof", "sanitary_schedule_native_proof",
    "drawing_sheet_scorecard", "electrical_panel_workbook",
    "lighting_rcp_generator", "elevation_generator",
    "app.services.calculators.layout_engine",
    "app.services.calculators.bounded_room_layout", "app.services.calculators.stair_room_layout",
))
def test_every_direct_cad_core_test_module_runs_in_cad_lane(core, direct_test_modules):
    runner = load_runner()
    route = core if "." in core else "app.services.generators." + core
    configured = set(runner.SUITES["cad"]) | set(runner.SUITES["api"])
    dependent = set()
    missing = set()
    for name, tree in direct_test_modules:
        observed, absent = direct_core_selector_coverage(tree, route, name, configured)
        if observed:
            dependent.add(name)
        missing.update(absent)
    assert dependent, f"Expected direct {core} regression modules"
    assert not missing, (
        f"CAD_CI_MISSING_DIRECT_CORE_TEST_MODULES:{core}", sorted(missing)
    )


@pytest.fixture(scope="module")
def direct_test_modules():
    root = Path(__file__).resolve().parents[2]
    return tuple((path.relative_to(root).as_posix(), ast.parse(path.read_text(encoding="utf-8-sig")))
                 for folder in ("src/backend/tests/unit", "src/backend/tests/services",
                                "src/backend/tests/calculators", "src/backend/tests")
                 for path in sorted((root / folder).glob("test_*.py")))


def direct_core_selector_coverage(tree, route, name, configured):
    base, leaf = route.rsplit(".", 1)
    observed, missing = False, set()
    for owner in tree.body:
        if not any(isinstance(node, ast.ImportFrom) and (
            node.module == route or node.module == base and any(alias.name == leaf for alias in node.names)
        ) for node in ast.walk(owner)):
            continue
        observed = True
        entry = name
        if isinstance(owner, ast.ClassDef) or (
            isinstance(owner, (ast.FunctionDef, ast.AsyncFunctionDef)) and owner.name.startswith("test_")
        ):
            entry += "::" + owner.name
        if name not in configured and entry not in configured:
            missing.add(entry)
    return observed, missing


@pytest.mark.parametrize("class_name,accepted", [
    ("TestBriefMaterialization", True), ("TestStairMaterializationContract", False),
])
def test_actual_real_db_import_requires_its_own_configured_class(class_name, accepted):
    root = Path(__file__).resolve().parents[2]
    name = "src/backend/tests/services/test_brief_materialization.py"
    tree = ast.parse((root / name).read_text(encoding="utf-8-sig"))
    observed, missing = direct_core_selector_coverage(
        tree, "app.services.calculators.layout_engine", name, {name + "::" + class_name})
    assert observed
    assert missing == (set() if accepted else {name + "::TestBriefMaterialization"})


def test_protected_source_real_db_class_runs_in_api_lane():
    entry = "src/backend/tests/services/test_brief_materialization.py::TestBriefMaterialization"
    assert entry in load_runner().SUITES["api"], "CAD_API_CI_MISSING_REAL_DB_PROTECTED_SOURCE_CLASS"


@pytest.mark.parametrize("module", ["test_phase28i_report_roof_views.py", "test_phase28i_report_roof_source.py",
                                    "test_phase28i_report_roof_host.py"])
def test_actual_roof_source_note_geometry_and_ink_controls_run_in_cad_lane(module):
    assert "src/backend/tests/services/" + module in load_runner().SUITES["cad"], (
        "CAD_CI_MISSING_ACTUAL_ROOF_SOURCE_GAP_AND_GEOMETRY_CONTROLS")


def test_real_roof_host_fk_snapshot_and_export_variations_run_in_api_lane():
    entry = ("src/backend/tests/integration/test_phase28h_design_run_roundtrip.py"
             "::test_phase28i_report_actual_roof_floor_identity_transport")
    assert entry in load_runner().SUITES["api"], "CAD_API_CI_MISSING_REAL_ROOF_HOST_FK_TRANSPORT"


def test_wall_datum_source_controls_run_in_cad_and_real_api_lanes():
    suites = load_runner().SUITES
    assert "src/backend/tests/unit/test_phase28i_wall_datum_source.py" in suites["cad"], (
        "CAD_CI_MISSING_NEW_RUN_WALL_DATUM_SOURCE_CONTROLS")
    assert "src/backend/tests/integration/test_phase28i_floor_plate_new_run.py" in suites["api"], (
        "CAD_API_CI_MISSING_NEW_RUN_WALL_DATUM_CAPTURE_AND_DOWNLOAD")


def test_shared_roof_drainage_pdf_cad_consumers_have_whole_ci_modules():
    suites=load_runner().SUITES
    for lane in ("cad","api"):
        folder="unit" if lane=="cad" else "integration"
        assert f"src/backend/tests/{folder}/test_phase28i_roof_drainage_delivery.py" in suites[lane], (
            "CAD_CI_MISSING_SHARED_ROOF_DRAINAGE_DELIVERY",lane)


@pytest.mark.parametrize("module", [
    "test_phase28i_roof_member_calculations.py",
    "test_phase28i_roof_storey_surfaces.py",
    "test_phase28i_roof_frame_analysis.py",
    "test_phase28i_roof_framing_search.py",
])
def test_roof_member_and_storey_source_controls_have_whole_cad_ci_modules(module):
    assert "src/backend/tests/unit/" + module in load_runner().SUITES["cad"], (
        "CAD_CI_MISSING_ROOF_MEMBER_OR_STOREY_SOURCE_CONTROLS", module)


def test_actual_stair_hosted_passage_runs_in_api_lane():
    entry = "src/backend/tests/integration/test_phase28i_stair_hosted_access.py"
    assert entry in load_runner().SUITES["api"], "CAD_API_CI_MISSING_REAL_HOSTED_STAIR_PASSAGE"


@pytest.mark.parametrize("entry", [
    "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_exports_round_trip_without_geometry_loss",
    "src/backend/tests/semantic/test_future_document_quality.py::test_actual_titleblock_raw_owner_roundtrip",
    "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_round_trip_rejects_changed_actual_records",
    "src/backend/tests/semantic/test_v1_1_catalog_guard.py::test_current_dxf_roundtrip_requirement_is_executable",
])
def test_actual_roundtrip_and_corruption_controls_run_in_cad_lane(entry):
    assert entry in load_runner().SUITES["cad"], f"CAD_CI_MISSING_ACTUAL_ROUNDTRIP:{entry}"


@pytest.mark.parametrize("entry", [
    "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_floor_plan_uses_two_face_wall_lines_from_wall_graph",
    "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_exterior_wall_loop_is_closed_from_canonical_wall_model",
    "src/backend/tests/semantic/test_future_document_quality.py::test_dxf_door_and_window_blocks_carry_object_xdata",
    "src/backend/tests/semantic/test_future_document_quality.py::test_actual_plan_source_reader_rejects_changed_ink",
    "src/backend/tests/semantic/test_future_document_quality.py::test_actual_wet_final_frame_preserves_newly_visible_source_context",
    "src/backend/tests/semantic/test_future_document_quality.py::test_actual_final_crop_truth_rejects_newly_visible_wall_loss",
    "src/backend/tests/semantic/test_v1_1_catalog_guard.py::test_current_wall_opening_requirements_are_executable",
])
def test_actual_wall_opening_and_corruption_controls_run_in_cad_lane(entry):
    assert entry in load_runner().SUITES["cad"], f"CAD_CI_MISSING_ACTUAL_WALL_OPENING:{entry}"


def test_exact_recorded_prompt_current_api_replay_runs_in_api_lane():
    entry = "src/backend/tests/integration/test_phase28i_recorded_prompt_public_access.py"
    assert entry in load_runner().SUITES["api"], "CAD_API_CI_MISSING_EXACT_RECORDED_PROMPT_REPLAY"


@pytest.mark.parametrize("module", ["test_phase28i_scale_audit_viewports", "test_phase28i_current_audit_evidence"])
def test_full_current_audit_readback_and_scale_controls_run_in_cad_lane(module):
    entry = f"src/backend/tests/unit/{module}.py"
    assert entry in load_runner().SUITES["cad"], f"CAD_CI_MISSING_AUDIT_READBACK_MODULE:{entry}"


def load_runner():
    path = Path(__file__).with_name("cad_shards.py")
    assert path.is_file(), "RED: audited CAD shard runner has not been implemented"
    spec = importlib.util.spec_from_file_location("cad_shards", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def receipts():
    # Protocol messages only: these are never presented as executed CAD tests.
    inventory = [f"protocol::case_{index}" for index in range(16)]
    result = []
    for group in range(1, 9):
        assigned = inventory[group - 1::8]
        result.append({
            "schema": "scaffold.cad-shard/1", "suite": "cad", "group": group,
            "groups": 8, "revision": "a" * 40, "run_id": "123", "attempt": "1",
            "mode": "ci", "source_before": "b" * 64, "source_after": "b" * 64,
            "dependencies": "c" * 64, "clean_before": True, "clean_after": True,
            "inventory": inventory, "assigned": assigned, "collect_only": False,
            "collection_errors": [], "exit_code": 0,
            "events": [{"nodeid": node, "when": phase, "outcome": "passed",
                        "wasxfail": False}
                       for node in assigned for phase in ("setup", "call", "teardown")],
        })
    return result


def audit(runner, records):
    return runner.audit_reports(records, suite="cad", expected_revision="a" * 40,
                                run_id="123", attempt="1", mode="ci")


def test_complete_disjoint_execution_receipts(receipts):
    runner = load_runner()
    result = audit(runner, receipts)
    assert result == {"suite": "cad", "groups": 8, "collected": 16, "executed": 16}


@pytest.mark.parametrize("fault, expected_error", [
    (None, None),
    ("local", None),
    ("github", None),
    ("other_commit", "SHARD_CHECKOUT_SHA_MISMATCH"),
    ("missing_commit", "SHARD_CHECKOUT_SHA_MISMATCH"),
    ("invalid_build_id", "SHARD_HOSTED_BUILD_IDENTITY_REQUIRED"),
    ("mixed_providers", "SHARD_AMBIGUOUS_HOSTED_CONTEXT"),
    ("missing_provider", "SHARD_HOSTED_CONTEXT_REQUIRED"),
])
def test_hosted_shard_identity_is_bound_to_provider_and_exact_checkout(monkeypatch, fault, expected_error):
    runner = load_runner()
    revision = "a" * 40
    build_id = "e0b45a63-44be-4a52-bd01-726bb093d154"
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("SCAFFOLD_CLOUD_BUILD_ID", build_id)
    monkeypatch.setenv("SCAFFOLD_CLOUD_BUILD_COMMIT", revision)
    expected_identity = (build_id, "1")
    if fault == "local":
        expected_identity = ("local", "1")
    elif fault == "github":
        monkeypatch.delenv("SCAFFOLD_CLOUD_BUILD_ID")
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
        monkeypatch.setenv("GITHUB_SHA", revision)
        monkeypatch.setenv("GITHUB_RUN_ID", "123")
        monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
        expected_identity = ("123", "2")
    elif fault == "other_commit":
        monkeypatch.setenv("SCAFFOLD_CLOUD_BUILD_COMMIT", "b" * 40)
    elif fault == "missing_commit":
        monkeypatch.delenv("SCAFFOLD_CLOUD_BUILD_COMMIT")
    elif fault == "invalid_build_id":
        monkeypatch.setenv("SCAFFOLD_CLOUD_BUILD_ID", "")
    elif fault == "mixed_providers":
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
    elif fault == "missing_provider":
        monkeypatch.delenv("SCAFFOLD_CLOUD_BUILD_ID")
    if expected_error:
        with pytest.raises(ValueError, match=expected_error):
            runner.execution_identity(revision, local=False)
    else:
        assert runner.execution_identity(revision, local=fault == "local") == expected_identity


def test_native_font_cli_source_is_frozen_with_its_runtime_tests():
    runner = load_runner()
    assert "scratch/inspect_current_cad_native.py" in runner.SOURCE_PATHS
    assert "src/backend/tests/unit/test_phase28i_cold_native_font.py" in runner.SUITES["cad"]


def test_complete_phases_cannot_hide_a_dropped_inventory_node(receipts):
    runner = load_runner()
    omitted = receipts[0]["assigned"].pop()
    receipts[0]["events"] = [event for event in receipts[0]["events"]
                              if event["nodeid"] != omitted]
    with pytest.raises(ValueError, match="SHARD_ASSIGNED_UNION_NOT_EXACT"):
        audit(runner, receipts)


@pytest.mark.parametrize("fault", [
    "missing_shard", "duplicate_shard", "duplicate_assignment", "dropped_node",
    "different_inventory", "duplicate_inventory", "nonzero", "bool_exit",
    "skip", "xfail", "failed", "missing_call", "duplicate_event", "extra_event",
    "collect_only", "collection_error", "different_revision", "different_run",
    "different_attempt", "source_drift", "different_source", "different_dependencies",
    "dirty_before", "dirty_after", "local_receipt", "empty_assignment", "wrong_groups",
    "wrong_schema", "wrong_suite", "out_of_range_group", "empty_inventory",
])
def test_corrupt_or_incomplete_receipts_fail_closed(receipts, fault):
    runner = load_runner()
    records = copy.deepcopy(receipts)
    row = records[0]
    if fault == "missing_shard":
        records.pop()
    elif fault == "duplicate_shard":
        records[-1] = copy.deepcopy(row)
    elif fault == "duplicate_assignment":
        records[1]["assigned"].append(row["assigned"][0])
    elif fault == "dropped_node":
        row["assigned"].pop()
    elif fault == "different_inventory":
        row["inventory"] = row["inventory"][:-1]
    elif fault == "duplicate_inventory":
        row["inventory"].append(row["inventory"][0])
    elif fault == "nonzero":
        row["exit_code"] = 1
    elif fault == "bool_exit":
        row["exit_code"] = False
    elif fault in ("skip", "failed"):
        row["events"][1]["outcome"] = "skipped" if fault == "skip" else "failed"
    elif fault == "xfail":
        row["events"][1]["wasxfail"] = True
    elif fault == "missing_call":
        row["events"].pop(1)
    elif fault == "duplicate_event":
        row["events"].append(copy.deepcopy(row["events"][0]))
    elif fault == "extra_event":
        row["events"].append({"nodeid": "not-assigned", "when": "call",
                              "outcome": "passed", "wasxfail": False})
    elif fault == "collect_only":
        row["collect_only"] = True
    elif fault == "collection_error":
        row["collection_errors"] = ["real collection error"]
    elif fault == "different_revision":
        row["revision"] = "d" * 40
    elif fault == "different_run":
        row["run_id"] = "124"
    elif fault == "different_attempt":
        row["attempt"] = "2"
    elif fault == "source_drift":
        row["source_after"] = "d" * 64
    elif fault == "different_source":
        row["source_before"] = row["source_after"] = "d" * 64
    elif fault == "different_dependencies":
        row["dependencies"] = "d" * 64
    elif fault == "dirty_before":
        row["clean_before"] = False
    elif fault == "dirty_after":
        row["clean_after"] = False
    elif fault == "local_receipt":
        row["mode"] = "local"
    elif fault == "empty_assignment":
        row["assigned"] = []
    elif fault == "wrong_groups":
        row["groups"] = 7
    elif fault == "wrong_schema":
        row["schema"] = "other/1"
    elif fault == "wrong_suite":
        row["suite"] = "api"
    elif fault == "out_of_range_group":
        row["group"] = 9
    elif fault == "empty_inventory":
        row["inventory"] = []
    else:
        raise AssertionError(f"unhandled test mutation: {fault}")
    with pytest.raises(ValueError, match="SHARD_"):
        audit(runner, records)
