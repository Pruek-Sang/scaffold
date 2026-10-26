"""Receipt protocol tests, not simulated CAD or Cloud acceptance."""
from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

import pytest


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
