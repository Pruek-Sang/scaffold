"""Report-house real contributor baseline; not a complete/native CAD package."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import ezdxf
import pytest

from tests.helpers.report_architectural_cad import (
    kitchen_counter_door_collisions, recorded_architecture_composition,
    render_architectural_probe, verify_dimension_source_endpoints,
)


@pytest.fixture
def recorded_composition():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return recorded_architecture_composition(json.loads(raw))


def test_r16_a201_actual_counter_does_not_block_actual_door_sweep(recorded_composition, tmp_path: Path):
    floor = next(row for row in recorded_composition.floors if row.floor_number == 1)
    document, _proof = render_architectural_probe(floor, tmp_path)
    collisions = kitchen_counter_door_collisions(document, floor)
    (tmp_path / "counter-door-collisions.json").write_text(json.dumps(collisions, indent=2), encoding="utf-8")
    assert collisions == [], f"R16-A201-4: emitted kitchen counter intersects actual source-backed door sweep: {collisions}"


@pytest.mark.parametrize("floor_number", [1, 2])
def test_r16_a201_a202_actual_dimension_measurements_and_blocks_match_source(
    recorded_composition, tmp_path: Path, floor_number: int,
):
    floor = next(row for row in recorded_composition.floors if row.floor_number == floor_number)
    document, proof = render_architectural_probe(floor, tmp_path)
    rows = verify_dimension_source_endpoints(document, floor, proof)
    (tmp_path / "independent-dimension-readback.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


@pytest.mark.parametrize("corruption,reason", [
    ("glyph", "R16-DIMENSION_DISPLAY"), ("endpoint", "R16-DIMENSION_ENDPOINT"),
    ("override", "R16-DIMENSION_OVERRIDE"), ("missing", "R16-DIMENSION_COUNT"),
])
def test_report_dimension_oracle_rejects_corrupted_real_output(
    recorded_composition, tmp_path: Path, corruption: str, reason: str,
):
    floor = next(row for row in recorded_composition.floors if row.floor_number == 2)
    real, proof = render_architectural_probe(floor, tmp_path)
    stream = io.StringIO()
    real.write(stream)
    altered = ezdxf.read(io.StringIO(stream.getvalue()))
    dimension = next(iter(altered.modelspace().query("DIMENSION")))
    # Isolated corruption of actual output checks the reader, never the producer.
    # These copies are not exported, saved as real evidence or used by the app.
    if corruption == "glyph":
        glyph = next(row for row in altered.blocks.get(dimension.dxf.geometry) if row.dxftype() == "MTEXT")
        glyph.dxf.text = str(float(dimension.get_measurement()) + 100)
    elif corruption == "endpoint":
        point = dimension.dxf.defpoint2
        dimension.dxf.defpoint2 = (point.x + 10, point.y, point.z)
    elif corruption == "override":
        dimension.dxf.text = str(float(dimension.get_measurement()) + 100)
    else:
        altered.modelspace().delete_entity(dimension)
    with pytest.raises(AssertionError, match=reason):
        verify_dimension_source_endpoints(altered, floor, proof)
