"""Floor power symbols must keep their placement and circuit provenance distinct."""
from __future__ import annotations

import io

import ezdxf
import pytest

from app.services.generators import cad_quality as qa
from app.services.generators.dxf_generator import CompositeAssembler, ElectricalContributor


def _panel():
    return {
        "id": "panel-test", "device_type": "distribution_panel", "floor_number": 1,
        "label": "LP-1", "x_mm": 6610.0, "y_mm": 9165.0, "room_id": "room",
        "source_status": "derived_preliminary", "host_wall_segment_id": "wall-a",
        "properties": {"host_wall_segment_id": "wall-a", "wall_inward_normal_xy": [-1.0, 0.0]},
        "source_ref": {"source_table": "bim.electrical_device_placements", "source_id": "panel-test"},
    }


def _readback(source=None):
    # The assembler registers the reusable symbols that a delivered plan places.
    drawing = CompositeAssembler().doc
    ElectricalContributor().contribute(
        drawing.modelspace(), [source or _panel()], 0, 0, "fixture-run", 1, drawing_set_hash="a" * 64,
    )
    stream = io.StringIO()
    drawing.write(stream)
    stream.seek(0)
    return list(ezdxf.read(stream).modelspace())


def _issues(entities, source):
    manifest = {"audit_tag": "fixture-run", "drawing_set": {"model_hash": "a" * 64}}
    return qa._floor_power_errors(entities, [source], 1, manifest)


def test_panel_uses_drawing_set_not_a_fabricated_circuit():
    entities = _readback()
    assert {e.dxftype() for e in entities} == {"LINE", "INSERT", "TEXT"}
    assert _issues(entities, _panel()) == []
    assert all(not qa._extract_xdata_value(e, "circuit_id") for e in entities)


@pytest.mark.parametrize("change", [
    "rotated", "block_name", "no_source", "wall_normal", "wrong_wall", "orphan", "no_hash", "wrong_hash", "moved", "removed", "duplicate",
    "wrong_text", "wrong_run", "forged_symbol", "wrong_source", "missing_link", "moved_tick",
])
def test_panel_rejects_broken_links_and_geometry(change):
    entities = _readback()
    line, block, text = entities
    source = _panel()

    def alter(e, key, value):
        tags = [(tag.code, tag.value) for tag in e.get_xdata(qa.APPID_SCAFFOLD)]
        assert any(str(v).startswith(key) for _, v in tags)
        e.set_xdata(qa.APPID_SCAFFOLD, [(c, value if str(v).startswith(key) else v) for c, v in tags])

    if change == "rotated":
        block.dxf.rotation += 180
    elif change == "block_name":
        block.dxf.name = "UNKNOWN"
    elif change == "no_source":
        source["source_ref"] = {}
    elif change == "wall_normal":
        alter(text, "wall_inward_normal_xy=", "wall_inward_normal_xy=1,0")
    elif change == "wrong_wall":
        alter(line, "host_wall_segment_id=", "host_wall_segment_id=bad")
    elif change == "orphan":
        alter(line, "linked_device_id=", "linked_device_id=bad")
    elif change == "no_hash":
        alter(block, "source_model_hash=", "source_model_hash=")
    elif change == "wrong_hash":
        alter(text, "source_model_hash=", "source_model_hash=" + "b" * 64)
    elif change == "moved":
        block.dxf.insert = (6625, 9165)
    elif change == "removed":
        entities.remove(line)
    elif change == "duplicate":
        entities.append(text)
    elif change == "wrong_text":
        text.dxf.text = "LP-2"
    elif change == "wrong_run":
        alter(line, "fixture-run", "another-run")
    elif change == "forged_symbol":
        alter(block, "type=", "type=receptacle")
    elif change == "wrong_source":
        source["id"] = "other"
    elif change == "missing_link":
        alter(line, "linked_device_id=", "linked_device_id=")
    elif change == "moved_tick":
        line.dxf.start = (0, 0)
    assert _issues(entities, source)


@pytest.mark.parametrize("change", ["none", "delete_all", "no_circuit", "no_hash", "no_tick", "missing_proof"])
def test_wall_outlet_still_needs_circuit_and_physical_evidence(change):
    source = {
        **_panel(), "device_type": "receptacle", "id": "outlet", "label": "R-1",
        "circuit_id": "C-04", "phase": "L1", "breaker_a": 16, "wire_size_mm2": 2.5,
        "conductor_count": 3, "ground_wire_mm2": 2.5, "load_va": 180,
        "source_ref": {"source_table": "test", "source_id": "outlet", "source_model_hash": "b" * 64},
    }
    entities = _readback(source)
    if change == "delete_all":
        entities.clear()
    elif change in {"no_circuit", "no_hash"}:
        field = "circuit_id" if change == "no_circuit" else "source_model_hash"
        block = entities[1]
        block.set_xdata(qa.APPID_SCAFFOLD, [
            (t.code, t.value) for t in block.get_xdata(qa.APPID_SCAFFOLD)
            if not str(t.value).startswith(field + "=")
        ])
    elif change == "no_tick":
        entities.pop(0)
    elif change == "missing_proof":
        source = {}
    assert bool(_issues(entities, source)) == (change != "none")
