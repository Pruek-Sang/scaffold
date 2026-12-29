"""The site pipes, the network and the air conditioning in CAD: same parts, same lengths, readable sheets."""
from __future__ import annotations

import io
import math
from types import SimpleNamespace
from zipfile import ZipFile

import ezdxf
import pytest

from app.services import split_ac_layout as mech
from app.services.bim_lapin import render_ifc4_step
from app.services.electrical_choices import surge_protection
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator
from app.services.generators.system_drawings import build_system_drawings
from tests.helpers.cad_system_readback import check_surge_device, read_drawing
from tests.helpers.report_rcp_cad import markers
from tests.unit.test_communication_layout import RUN, SPEC, _layout, _scene
from tests.unit.test_sanitary_site_parts import SOIL, _works
from tests.unit.test_split_ac_layout import _site, _units


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks use no database."""


def _build(geometry: dict, calculations: dict) -> dict:
    generator = DXFGenerator()
    source = SimpleNamespace(
        project_id="P", spec_id=SPEC, design_run_id=RUN, export_id="E", project_name="Test", project_code="T-1",
        spec_json={"architecture_geometry": geometry}, calc_results=calculations, dxf_composition=None, house_manifest={})
    drawings = build_system_drawings(
        source, audit_tag="audit", orientation="north", assembler_factory=CompositeAssembler,
        draw_paper_space=generator._draw_paper_space, draw_north=generator._draw_north_arrow)
    assert all(drawing.record["bytes"] == len(drawing.content) for drawing in drawings)
    return {drawing.file_name: drawing for drawing in drawings}


@pytest.mark.parametrize("choice", [{}, SOIL], ids=["public", "pits"])
@pytest.mark.parametrize("hand", ["drawn", "mirrored"])
def test_the_site_drawing_measures_like_the_quantities(hand, choice):
    (rows, house, *_), works = _works(hand, **choice)
    walls = [{"id": f"w{i}", "floor_id": "F1", "start_x_m": w["start_m"][0], "start_y_m": w["start_m"][1],
              "end_x_m": w["end_m"][0], "end_y_m": w["end_m"][1]} for i, w in enumerate(house["walls"])]
    geometry = {"floors": [{"id": "F1", "floor_number": 1, "level_z_m": 0.5}], "walls": walls,
                "ancillary_geometry": {"site_boundary_vertices": rows}}
    register = {"model_hash": "m", "site_works": {**works, "model_hash": "m"}}
    drawing, = _build(geometry, {"sanitary": {"route_measurements": register}}).values()
    assert drawing.file_name == "P-SITE.dxf"
    items, lines = read_drawing(drawing.file_name, drawing.content)
    assert lines == {p["id"]: pytest.approx(p["length_m"], abs=0.002) for p in works["pipes"]}
    assert items == {n["id"]: pytest.approx((n["x_m"], n["y_m"], n["level_m"]), abs=0.001) for n in works["nodes"]}
    assert {"SW-05", "SV-01"} <= lines.keys() and {"BP-01", "BP-02", "CO-01"} <= items.keys()
    # A Run that froze no parts keeps the package that it was issued with.
    earlier = {"model_hash": "m", "site_works": {k: v for k, v in register["site_works"].items() if k != "parts"}}
    assert _build(geometry, {"sanitary": {"route_measurements": earlier}}) == {}


@pytest.mark.parametrize("layout", [None, {"rack": None, "points": [], "missing": "no space"}])
def test_the_panel_keeps_its_surge_device_without_a_network_rack(layout):
    from app.services.electrical_choices import surge_protection
    from app.services.generators.system_drawings import _network_plans

    geometry, _, _ = _layout(False)
    panel = {"type": "distribution_panel", "label": "DB", "floor_id": "f1", "room_id": "Living",
             "x_m": 1.0, "y_m": 2.0, "mounting_height_m": 1.5}
    electrical = {"surge_protection": surge_protection({"phase_count": 1}), "coordination_devices": [panel],
                  "communication_layout": layout}
    source = SimpleNamespace(design_run_id=RUN, calc_results={"electrical": electrical})
    plan, = _network_plans(source, geometry, {})
    assert plan.file_name == "E-NETWORK-F1.dxf"
    assert [item["id"] for item in plan.items] == ["SPD"]
    assert not plan.lines and len(plan.tables) == 1 and plan.riser is None
    assert "model=A9L40501" in plan.items[0]["own"]
    electrical.pop("surge_protection")
    assert _network_plans(source, geometry, {}) == []


@pytest.mark.parametrize("mirror", [False, True])
def test_the_network_and_the_cooling_are_drawn_once_on_their_plans(mirror):
    geometry, _devices, layout = _layout(mirror)
    units = mech.place_outdoor_units(geometry, _units(mirror), _site(), mirrored=mirror)
    calculations = {"electrical": {"communication_layout": layout}, "hvac": {"split_layout": {"units": units}}}
    drawings = _build(geometry, calculations)
    assert list(drawings) == ["E-NETWORK-F1.dxf", "E-NETWORK-F2.dxf", "M-COOLING.dxf"]
    read = {name: read_drawing(name, drawing.content) for name, drawing in drawings.items()}
    for number, floor in ((1, "f1"), (2, "f2")):
        items, lines = read[f"E-NETWORK-F{number}.dxf"]
        points = [p for p in layout["points"] if p["floor_id"] == floor]
        assert items.keys() == {p["mark"] for p in points} | ({"RK-01"} if number == 1 else set())
        expected = {f"{p['mark']}:CD": p["length_m"] for p in points if p["path"]}
        expected |= {f"{p['mark']}:DROP": p["drop"]["length_m"] for p in points if p.get("drop")}
        assert lines == {key: pytest.approx(length, abs=0.002) for key, length in expected.items()}
        # The upper sheet marks where the conduits come up from the rack below.
        space = ezdxf.read(io.StringIO(drawings[f"E-NETWORK-F{number}.dxf"].content.decode("utf8"))).modelspace()
        rings = [e for e in space.query("CIRCLE") if "SYSTEM_RISER" in markers(e)]
        assert len(rings) == number - 1
        assert all(math.dist((e.dxf.center.x, e.dxf.center.y), (layout["rack"]["x_m"] * 1000, layout["rack"]["y_m"] * 1000))
                   < 1 for e in rings)
        assert sum(str(e.dxf.text) == "จาก RK-01 ชั้น 1" for e in space.query("TEXT")) == number - 1
    items, lines = read["M-COOLING.dxf"]
    assert items == {u["mark"]: pytest.approx((u["x_m"], u["y_m"], u["z_m"]), abs=0.001) for u in units}
    assert lines == {f"{u['mark']}:{code}": pytest.approx(u[system]["length_m"], abs=0.002)
                     for u in units for system, code in (("refrigerant", "RF"), ("condensate", "CD"))}
    # Cooling alone is an earlier Run.
    assert _build(geometry, {"hvac": {"split_layout": {"units": units}}}) == {}


@pytest.mark.parametrize("floor, phases", [("f1", 1), ("f2", 3)])
def test_the_surge_device_is_on_the_main_panel_in_cad_and_in_the_ifc(floor, phases):
    geometry, _devices, layout = _layout()
    panel = {"id": "panel", "type": "distribution_panel", "label": "LP-1", "floor_id": floor, "circuit_id": None,
             "room_id": "Living" if floor == "f1" else "Hall", "x_m": 0.2, "y_m": 1.5 if floor == "f1" else 5.0,
             "mounting": "wall", "mounting_height_m": 1.5, "source_status": "derived_preliminary", "host_wall_id": None,
             "inward_normal_xy": [1.0, 0.0], "controlled_device_ids": []}
    electrical = {"communication_layout": layout, "coordination_devices": [panel],
                  "surge_protection": surge_protection({"phase_count": phases})}
    package = io.BytesIO()
    with ZipFile(package, "w") as archive:
        for name, drawing in _build(geometry, {"electrical": electrical}).items():
            read_drawing(name, drawing.content)
            archive.writestr(name, drawing.content)
    floors = {f["id"]: (f["floor_number"], f["level_z_m"]) for f in geometry["floors"]}
    scene = _scene(geometry, layout, electrical_devices=[panel], surge=electrical["surge_protection"])
    ifc = render_ifc4_step(scene)
    assert check_surge_device(package.getvalue(), ifc, electrical, floors).endswith("on LP-1")
    panel["x_m"] += 0.01
    with pytest.raises(AssertionError):
        check_surge_device(package.getvalue(), ifc, electrical, floors)
    # A Run without the device keeps its panel as it was.
    assert "Pset_ScaffoldSurgeProtection" not in render_ifc4_step(_scene(geometry, layout, electrical_devices=[panel]))
