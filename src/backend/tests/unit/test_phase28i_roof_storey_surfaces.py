"""Declared variations of recorded API geometry; not construction approval."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.services.calculators.roof_storey_surface_source import (
    KEY, propose_storey_roof_surfaces, read_storey_roof_surface_basis,
)
from tests.unit.test_phase28i_wall_datum_source import profiles


@pytest.fixture
def source():
    path = Path(__file__).parents[1]/"fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == "7a676f078ed115277affd6f4994dda1d80f5139e174bae2a2e654915ef044d43"
    snapshot = profiles(json.loads(raw)["architecture_geometry"])
    snapshot["ancillary_geometry"]["roof_planes"][0]["floor_id"] = snapshot["floors"][-1]["id"]
    declaration = {"schema": "scaffold.roof_storey_surfaces_input/1", "levels": [
        {"floor_number": 1, "type": "mono_pitch", "slope_deg": 10., "slope_direction_deg": 90.,
         "overhang_mm": 0., "eave_elevation_mm": 3000.},
        {"floor_number": 2, "type": "gable_roof", "slope_deg": 25., "slope_direction_deg": 90.,
         "overhang_mm": 0., "eave_elevation_mm": 5800.},
    ]}
    return snapshot, declaration


def test_roof_surfaces_recompute_repeat_and_preserve_old_source(source):
    snapshot, declaration = source
    before = deepcopy(snapshot)
    result = propose_storey_roof_surfaces(snapshot, declaration)
    assert snapshot == before and propose_storey_roof_surfaces(snapshot, declaration) == result
    assert read_storey_roof_surface_basis(result) == result[KEY]
    assert read_storey_roof_surface_basis(snapshot) is None
    planes = result["ancillary_geometry"]["roof_planes"]
    assert {row["floor_id"] for row in planes} == {floor["id"] for floor in snapshot["floors"]}
    assert result[KEY]["surface_area_m2"] > result[KEY]["plan_area_m2"] > 0


@pytest.mark.parametrize(("change","error"), [
    ("protected","protected"), ("bound","geometry-bound"), ("missing","every storey"),
    ("duplicate","duplicate"), ("site","outside parcel"), ("datum","wall heads"),
    ("clash","lower high level"), ("bool","finite explicit"),
])
def test_roof_surfaces_refuse_unsupported_source(source, change, error):
    snapshot, declaration = source
    roof = snapshot["ancillary_geometry"]["roof_planes"][0]
    if change == "protected":
        roof["source"] = "engineer"
    elif change == "bound":
        roof["properties"]["drainage_layout"] = {}
    elif change == "missing":
        declaration["levels"].pop()
    elif change == "duplicate":
        declaration["levels"].append(deepcopy(declaration["levels"][0]))
    elif change == "site":
        declaration["levels"][1]["overhang_mm"] = 9000.
    elif change == "datum":
        declaration["levels"][1]["eave_elevation_mm"] += 10.
    elif change == "clash":
        declaration["levels"][0]["eave_elevation_mm"] = 5900.
    else:
        declaration["levels"][0]["slope_deg"] = True
    with pytest.raises(ValueError, match=f"ROOF_STOREY_SOURCE.*{error}"):
        propose_storey_roof_surfaces(snapshot, declaration)


@pytest.mark.parametrize("change", ["hash", "surface", "vertex", "floor", "inventory"])
def test_frozen_storey_surface_reader_rejects_source_corruption(source, change):
    snapshot, declaration = source
    result = propose_storey_roof_surfaces(snapshot, declaration)
    if change == "hash":
        result[KEY]["basis_sha256"] = "0"*64
    elif change == "surface":
        result["ancillary_geometry"]["roof_planes"][0]["properties"]["solved_geometry"]["plan_area_m2"] += 1.
    elif change == "vertex":
        result["ancillary_geometry"]["roof_plane_boundary_vertices"][0]["x_m"] += .01
    elif change == "floor":
        result["ancillary_geometry"]["roof_planes"][0]["floor_id"] = snapshot["floors"][0]["id"]
    else:
        result["ancillary_geometry"]["roof_planes"].pop()
    with pytest.raises(ValueError, match="ROOF_STOREY_SOURCE.*differ"):
        read_storey_roof_surface_basis(result)


def test_warning_rail_refits_final_scale_without_retaining_provisional_enlargement():
    import ezdxf
    from ezdxf import bbox
    from app.services.generators.dxf_section_elevation_views import fit_elevation_gap_notes

    doc = ezdxf.new()
    doc.appids.new("SCAFFOLD")
    msp = doc.modelspace()
    ground = msp.add_line((0.,0.), (10000.,0.))
    notes = []
    for index in range(20):
        entity = msp.add_text(f"ROOF {index} NEEDS ENGINEER INPUT", dxfattribs={"height":150.})
        entity.set_xdata("SCAFFOLD", [(1000,"ELEVATION_ROOF_SOURCE_GAP")])
        notes.append(entity)
    fit_elevation_gap_notes(list(msp),500.)
    assert all(entity.dxf.height == 1250. for entity in notes)
    fit_elevation_gap_notes(list(msp),100.)
    assert all(entity.dxf.height == 250. for entity in notes)
    boxes = [bbox.extents([entity],fast=False) for entity in notes]
    assert max(box.extmax.y for box in boxes) < 0.
    assert max(box.extmax.y for box in boxes)-min(box.extmin.y for box in boxes) < 10000.
    assert tuple(ground.dxf.start) == (0.,0.,0.) and tuple(ground.dxf.end) == (10000.,0.,0.)
