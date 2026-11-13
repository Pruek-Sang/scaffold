"""Receipt protocol tests, not simulated CAD or Cloud acceptance."""
from __future__ import annotations

import copy
import ast
import importlib.util
from pathlib import Path

import pytest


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


def test_actual_stair_hosted_passage_runs_in_api_lane():
    entry = "src/backend/tests/integration/test_phase28i_stair_hosted_access.py"
    assert entry in load_runner().SUITES["api"], "CAD_API_CI_MISSING_REAL_HOSTED_STAIR_PASSAGE"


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
