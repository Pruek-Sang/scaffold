"""RCP controls and numerical glyph clearance from exact real retained input."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.generators.base import DXFDeviceInput, DXFFloorInput
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from tests.helpers.report_rcp_cad import data, markers, rcp_dimension_clearance, render_actual_rcp, verify_rcp_control_source
from tests.helpers.report_sanitary_cad import retained_sanitary_input


@pytest.fixture
def actual_inputs():
    payload = retained_sanitary_input()["model"]["composition"]
    return ([DXFFloorInput.from_dict(row) for row in payload["floors"]],
            [DXFDeviceInput.from_dict(row) for row in payload["devices"]])


@pytest.mark.parametrize("floor_number", [1, 2])
def test_actual_rcp_controls_retain_exact_source_targets_and_anchors(actual_inputs, tmp_path: Path, floor_number: int):
    floors, devices = actual_inputs
    floor = next(row for row in floors if row.floor_number == floor_number)
    document = render_actual_rcp(floor, devices, tmp_path)
    edges = verify_rcp_control_source(document, floor, devices)
    assert all(row["switch_room_id"] == row["light_room_id"] for row in edges), (
        "This retained default-room-control source is distinct from future sourced cross-floor exceptions", edges)
    (tmp_path / "control-source-readback.json").write_text(json.dumps(edges, indent=2), encoding="utf-8")


@pytest.mark.parametrize("floor_number", [1, 2])
def test_actual_rcp_dimensions_keep_numbers_clear_of_their_own_lines(actual_inputs, tmp_path: Path, floor_number: int):
    floors, devices = actual_inputs
    floor = next(row for row in floors if row.floor_number == floor_number)
    document = render_actual_rcp(floor, devices, tmp_path)
    result = rcp_dimension_clearance(document, floor)
    (tmp_path / "dimension-ink-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    assert result["collisions"] == [], f"R16-E101102-2: actual RCP numerical glyph bounds crossed by dimension ink: {result}"


@pytest.mark.parametrize("corruption,reason", [("moved_anchor", "R16-RCP_CONTROL_ANCHOR"),
    ("missing", "R16-RCP_CONTROL_INVENTORY"), ("duplicate", "R16-RCP_CONTROL_INVENTORY"),
    ("retargeted", "R16-RCP_CONTROL_INVENTORY")])
def test_rcp_control_reader_rejects_corrupted_real_output(actual_inputs, tmp_path: Path, corruption: str, reason: str):
    floors, devices = actual_inputs
    floor = next(row for row in floors if row.floor_number == 1)
    document = render_actual_rcp(floor, devices, tmp_path)
    entity = next(row for row in document.modelspace() if "RCP_CONTROL" in markers(row))
    verify_rcp_control_source(document, floor, devices)
    if corruption == "moved_anchor":
        entity.translate(25., 0., 0.)
    elif corruption == "missing":
        document.modelspace().delete_entity(entity)
    elif corruption == "duplicate":
        document.modelspace().add_entity(entity.copy())
    else:
        target = data(entity)["controlled_device_id"]
        other = next(row for row in devices if row.device_type == "light" and row.floor_number == 1
                     and str(row.id) != target)
        values = [(tag.code, f"controlled_device_id={other.id}" if str(tag.value).startswith("controlled_device_id=")
                   else tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)]
        entity.set_xdata(APPID_SCAFFOLD, values)
    with pytest.raises(AssertionError, match=reason):
        verify_rcp_control_source(document, floor, devices)
