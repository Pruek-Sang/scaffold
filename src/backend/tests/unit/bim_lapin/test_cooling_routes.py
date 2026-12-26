"""Outdoor units and their pipes in the 3D scene and in the IFC file."""
from __future__ import annotations

import copy

import pytest

from app.services.bim_lapin import compile_bim_3d_scene, render_ifc4_step
from app.services.bim_lapin.scene_compiler import coordination_layers
from tests.unit.bim_lapin.test_sanitary_ifc import RUN, SPEC, sources

LAYOUT = {"units": [
    {"id": "CDU-r1", "mark": "CU-01", "room_id": "r1", "floor_id": "f1", "model": "RKM09",
     "status": "derived_preliminary", "x_m": 5.0, "y_m": 2.0, "z_m": 0.1, "size_mm": [675, 284, 550],
     "footprint": [[4.86, 1.66], [5.14, 1.66], [5.14, 2.34], [4.86, 2.34]],
     "refrigerant": {"points": [[2, 3, 2.4], [5, 3, 2.4], [5, 3, .25], [5, 2, .25]], "length_m": 6.15,
                     "liquid_mm": 6.35, "gas_mm": 9.52},
     "condensate": {"points": [[2, 3, 2.28], [5, 3, 2.25], [5, 3, .1]], "length_m": 5.15, "nominal_mm": 20}},
    {"id": "CDU-r2", "room_id": "r2", "floor_id": "f1", "model": "X", "status": "needs_data", "reason": "ไม่มีขนาด"},
]}


def _scene(layout):
    spec = sources()[0]
    spec["architecture_geometry"]["boundaries"] = [
        {"room_id": "r1", "vertex_order": index, "x_m": x, "y_m": y}
        for index, (x, y) in enumerate([(0, 0), (4, 0), (4, 4), (0, 4)])]
    return compile_bim_3d_scene(design_run_id=RUN, spec_id=SPEC, project_name="Test", project_code="P",
                                input_snapshot=spec, cooling=layout)


def test_placed_units_reach_the_viewer_and_the_ifc_and_a_gap_is_not_drawn():
    scene = _scene(LAYOUT)
    layers = coordination_layers(scene)
    unit, = layers["cooling_units"]
    assert (unit["id"], unit["z_m"], unit["height_m"]) == ("CU-01", .1, .55)
    assert {r["id"]: (r["dn_mm"], r["length_m"], r["floor_id"]) for r in layers["cooling_routes"]} == {
        "CU-01:RF": (9.52, 6.15, "f1"), "CU-01:CD": (20, 5.15, "f1")}
    text = render_ifc4_step(scene)
    assert text.count("=IFCCONDENSER(") == 1 and text.count("=IFCPIPESEGMENT(") == 2
    assert "'CoolingPipeLength',$,IFCLENGTHMEASURE(6.150000)" in text


def test_a_run_without_outdoor_units_keeps_its_model():
    for layout in (None, {"units": []}, {"units": LAYOUT["units"][1:]}):
        layers = coordination_layers(_scene(layout))
        assert "cooling_units" not in layers and "cooling_routes" not in layers


@pytest.mark.parametrize("change, message", [
    (lambda unit: unit.update(room_id="another house"), "CU-01 does not belong to this house"),
    (lambda unit: unit["refrigerant"].update(length_m=9), "Invalid refrigerant pipe of CU-01"),
    (lambda unit: unit["condensate"].update(points=[[2, 3, 2.28]]), "Invalid condensate pipe of CU-01"),
])
def test_a_unit_that_does_not_fit_the_run_is_refused(change, message):
    layout = copy.deepcopy(LAYOUT)
    change(layout["units"][0])
    with pytest.raises(ValueError, match=message):
        _scene(layout)
