"""Actual RCP control convention, separate from target identity and real cables."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.generators.base import DXFDeviceInput, DXFFloorInput
from tests.helpers.report_rcp_cad import rcp_control_convention, render_actual_rcp
from tests.helpers.report_sanitary_cad import retained_sanitary_input


@pytest.fixture
def actual_inputs():
    payload = retained_sanitary_input()["model"]["composition"]
    return ([DXFFloorInput.from_dict(row) for row in payload["floors"]],
            [DXFDeviceInput.from_dict(row) for row in payload["devices"]])


@pytest.mark.parametrize("floor_number", [1, 2])
@pytest.mark.parametrize("criterion", ["curved", "dashed"])
def test_actual_rcp_control_links_use_report_convention(actual_inputs, tmp_path: Path,
                                                       floor_number: int, criterion: str):
    floors, devices = actual_inputs
    floor = next(row for row in floors if row.floor_number == floor_number)
    document = render_actual_rcp(floor, devices, tmp_path)
    rows = rcp_control_convention(document, floor, devices)
    (tmp_path / "control-convention-readback.json").write_text(
        json.dumps({"criterion": criterion, "floor_number": floor_number, "controls": rows}, indent=2),
        encoding="utf-8")
    errors = [row for row in rows if not row[criterion]]
    assert errors == [], f"R16-E101102-2: actual schematic control links must be {criterion}: {errors}"


@pytest.mark.parametrize("override", ["entity", "layer"])
def test_control_pattern_reader_measures_effective_dxf_style(actual_inputs, tmp_path: Path, override: str):
    floors, devices = actual_inputs
    floor = next(row for row in floors if row.floor_number == 1)
    document = render_actual_rcp(floor, devices, tmp_path)
    before = rcp_control_convention(document, floor, devices)
    target = before[0]["entity_handle"]
    entity = document.entitydb[target]
    if override == "entity":
        entity.dxf.linetype = "CONTINUOUS"
    else:
        entity.dxf.linetype = "BYLAYER"
        document.layers.get(entity.dxf.layer).dxf.linetype = "CONTINUOUS"
    solid = next(row for row in rcp_control_convention(document, floor, devices)
                 if row["entity_handle"] == target)
    assert solid["dashed"] is False and solid["resolved_pattern_model_units"] == []
    if override == "entity":
        entity.dxf.linetype = "DASHED"
    else:
        entity.dxf.linetype = "BYLAYER"
        document.layers.get(entity.dxf.layer).dxf.linetype = "DASHED"
    measured = rcp_control_convention(document, floor, devices)
    row = next(item for item in measured if item["entity_handle"] == target)
    assert row["dashed"] and len(row["resolved_pattern_model_units"]) >= 2
    assert row["maximum_chord_departure_model_mm"] == before[0]["maximum_chord_departure_model_mm"]
    assert row["curved"] == before[0]["curved"]
    assert [(item["switch_id"], item["light_id"], item["start_mm"], item["end_mm"])
            for item in measured] == [(item["switch_id"], item["light_id"], item["start_mm"], item["end_mm"])
                                     for item in before]
