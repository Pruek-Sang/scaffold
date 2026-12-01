"""RCP controls and numerical glyph clearance from exact real retained input."""
from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import pytest

from app.services.generators.base import DXFCompositionInput, DXFDeviceInput, DXFFloorInput
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from tests.helpers.report_rcp_cad import data, markers, rcp_dimension_clearance, render_actual_rcp, verify_rcp_control_source
from tests.helpers.report_sanitary_cad import retained_sanitary_input


@pytest.fixture(scope="module")
def actual_stair_inputs():
    path = Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    composition = DXFCompositionInput.from_dict(json.loads(raw)["dxf_composition"])
    assert len(composition.floors) == 2 and len(composition.devices) == 80
    assert len(composition.stair_sources) == 1
    assert sum(bool(row.properties.get("stair_shaft_id")) for row in composition.devices) == 4
    return composition


@pytest.mark.parametrize("floor_number", [1, 2])
def test_actual_stair_rcp_component_preserves_local_and_crossfloor_controls(actual_stair_inputs, tmp_path, floor_number):
    composition = actual_stair_inputs
    floor = next(row for row in composition.floors if row.floor_number == floor_number)
    document = render_actual_rcp(floor, composition.devices, tmp_path, stair_sources=composition.stair_sources)
    edges = verify_rcp_control_source(document, floor, composition.devices)
    lights = {str(row.id): row for row in composition.devices if row.device_type == "light"}
    switches = [row for row in composition.devices if row.device_type == "switch" and row.floor_number == floor_number]
    local = {(str(switch.id), str(target)) for switch in switches for target in switch.properties["controlled_device_ids"]
             if lights[str(target)].floor_number == floor_number}
    remote = {(str(switch.id), str(target)) for switch in switches for target in switch.properties["controlled_device_ids"]
              if lights[str(target)].floor_number != floor_number}
    assert {(row["switch_id"], row["light_id"]) for row in edges} == local
    stair_switches = {str(row.id) for row in switches if row.properties.get("stair_shaft_id")}
    assert len(stair_switches) == len(remote) == 1
    assert sum(switch in stair_switches for switch, _ in local) == 1
    notes = [row for row in document.modelspace() if "RCP_CONTROL_CONTINUATION" in markers(row)]
    assert {(data(row)["switch_id"], data(row)["controlled_device_id"]) for row in notes} == remote


@pytest.mark.parametrize("corruption", ["missing_local", "missing_continuation", "retargeted_continuation"])
def test_actual_stair_rcp_reader_rejects_missing_or_retargeted_controls(actual_stair_inputs, tmp_path, corruption):
    composition = actual_stair_inputs
    floor = composition.floors[0]
    document = render_actual_rcp(floor, composition.devices, tmp_path, stair_sources=composition.stair_sources)
    verify_rcp_control_source(document, floor, composition.devices)
    stair_switches = {str(row.id) for row in composition.devices if row.device_type == "switch"
                      and row.properties.get("stair_shaft_id")}
    marker = "RCP_CONTROL" if corruption == "missing_local" else "RCP_CONTROL_CONTINUATION"
    entity = next(row for row in document.modelspace() if marker in markers(row)
                  and data(row)["switch_id"] in stair_switches)
    if corruption == "retargeted_continuation":
        wrong = next(str(row.id) for row in composition.devices if row.device_type == "light" and row.room_id is not None)
        entity.set_xdata(APPID_SCAFFOLD, [(tag.code, f"controlled_device_id={wrong}"
            if str(tag.value).startswith("controlled_device_id=") else tag.value)
            for tag in entity.get_xdata(APPID_SCAFFOLD)])
    else:
        document.modelspace().delete_entity(entity)
    with pytest.raises(AssertionError, match="R16-RCP_(CONTROL|CONTINUATION)_INVENTORY"):
        verify_rcp_control_source(document, floor, composition.devices)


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
