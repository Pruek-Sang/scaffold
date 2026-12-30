"""The air conditioning and ventilation plans name every unit and fan of the Run once on the plan and once in a table."""
from __future__ import annotations

import io
from collections import Counter
from types import SimpleNamespace

import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape, portrait
from reportlab.pdfgen import canvas

from app.services.generators.mechanical_sheet import draw_mechanical_page, mechanical_pages
from app.services.split_ac_layout import split_ac_layout
from tests.unit.test_split_ac_layout import _house, _site, _units


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks use no database."""


def _source(*, site: bool = True, mirror: bool = False) -> SimpleNamespace:
    geometry = _house(mirror)
    if site:
        geometry["ancillary_geometry"] = {"site_boundary_vertices": _site()}
    geometry["pilot_layout"] = {"mirror_x": mirror}
    units = _units(mirror)
    indoor = [SimpleNamespace(device_type="air_conditioner", room_id=u["room_id"], x_m=u["x_m"], y_m=u["y_m"],
                              properties={"mounting_height_m": u["height_m"]}) for u in units]
    rooms = [{"room_id": u["room_id"], "reference_equipment": {"outdoor": u["outdoor"]},
              "ac_size": {"recommended_btu": 9000}} for u in units]
    devices = [{"id": u["room_id"], "type": "air_conditioner", "floor_id": u["floor_id"], "room_id": u["room_id"],
                "circuit_id": f"C-{index}", "x_m": u["x_m"], "y_m": u["y_m"], "mounting_height_m": 2.3}
               for index, u in enumerate(units, start=17)]
    devices += [{"id": f"fan-{room}", "type": "ventilation_fan", "floor_id": floor, "room_id": room, "circuit_id": "C-22",
                 "x_m": 5.0, "y_m": 9.0, "mounting_height_m": 2.2} for room, floor in (("Bath 1", "f1"), ("Bath 2", "f2"))]
    fans = [{"room_id": room, "fan": "FV-20AL106", "required_m3h": 52.0, "provided_m3h": 436.8}
            for room in ("Bath 1", "Bath 2")]
    layout = split_ac_layout(geometry, indoor, rooms, None, run_id="run")
    return SimpleNamespace(
        project_name="Test", project_code="P", spec_json={"architecture_geometry": geometry},
        calc_results={"hvac": {"split_layout": layout, "ac_rooms": rooms, "exhaust_fans": fans},
                      "electrical": {"coordination_devices": devices}}, dxf_composition=None)


def _draw(source: SimpleNamespace, size: tuple[float, float]) -> list[str]:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    for page in mechanical_pages(source):
        assert draw_mechanical_page(c, size, source, page, audit_tag="tag", is_prelim=True, sheet_no="E-04 (1/1)") > 0
        c.showPage()
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        return [page.get_text() for page in pdf]


@pytest.mark.parametrize("size", [landscape(A3), portrait(A3)])
@pytest.mark.parametrize("mirror", [False, True])
def test_each_floor_names_its_units_and_fans_on_the_plan_and_in_the_tables(size, mirror):
    ground, upper = _draw(_source(mirror=mirror), size)
    assert "HVAC PLAN L1" in ground and "HVAC PLAN L2" in upper
    first, second = Counter(ground.split()), Counter(upper.split())
    # Both outdoor units stand on the ground, and each indoor unit is on its own floor.
    assert {key: first[key] for key in ("AC-01", "AC-02", "CU-01", "CU-02", "VF-01", "VF-02")} == {
        "AC-01": 2, "AC-02": 0, "CU-01": 2, "CU-02": 2, "VF-01": 2, "VF-02": 0}
    assert {key: second[key] for key in ("AC-01", "AC-02", "CU-01", "CU-02", "VF-01", "VF-02")} == {
        "AC-01": 0, "AC-02": 2, "CU-01": 0, "CU-02": 0, "VF-01": 0, "VF-02": 2}


def test_a_missing_lot_is_stated_and_a_run_without_systems_has_no_page():
    ground, _upper = _draw(_source(site=False), landscape(A3))
    assert "CU-01" not in ground and "VF-01" in ground
    assert "ยังไม่วางคอยล์ร้อน" in ground.replace("\n", "")
    bare = _source()
    bare.calc_results = {"hvac": {}, "electrical": {}}
    assert mechanical_pages(bare) == []
