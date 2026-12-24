"""The SLD check pages repeat the frozen routes and panel model and name every missing value."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any

import pymupdf
import pytest

from app.services.calculators.branch_route import ceiling_run_levels, measure_branch
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.sld_generator import SLDGenerator
from app.services.generators.sld_supply_sheet import (
    FIX,
    KEEP,
    TITLE,
    WAIT,
    drop_problems,
    install_rows,
    protection_problems,
    supply_rows,
)
from tests.unit.test_sld_reference_layout import _project

PANEL = {"panel_id": "DB-GARDEN", "floor_id": "a", "x_m": 0.0, "y_m": 0.0, "mounting_height_m": 1.5}
FLOORS = [{"id": "a", "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.15}]


def _device(uid: str, kind: str, circuit: str, x: float, y: float, z: float, **extra: Any) -> dict[str, Any]:
    return {"id": uid, "label": uid, "type": kind, "circuit_id": circuit, "floor_id": "a", "x_m": x, "y_m": y,
            "mounting_height_m": z, **extra}


def _routed(count: int = 3) -> Any:
    source = _project(1, count)
    electrical = source.calc_results["electrical"]
    devices = []
    for index, circuit in enumerate(electrical["circuits"], start=1):
        cid = circuit["circuit_id"]
        if circuit["type"] == "lighting":
            circuit["quantity"] = 2
            lamps = [_device(f"L-{index}-{n}", "light", cid, 2 + n, index, 2.6) for n in (1, 2)]
            devices += [_device(f"SW-{index}", "switch", cid, 1, index, 1.2, controlled_device_ids=[d["id"] for d in lamps]),
                        *lamps]
        else:
            circuit.update(type="receptacle", quantity=1)
            devices.append(_device(f"R-{index}", "receptacle", cid, 3, index, 0.3))
    runs = ceiling_run_levels(devices, PANEL, FLOORS)
    for circuit in electrical["circuits"]:
        circuit["branch_route"] = measure_branch(
            {**circuit, "conductor_count": 3}, PANEL, [d for d in devices if d["circuit_id"] == circuit["circuit_id"]],
            {"a": 0.0}, runs)
        circuit.update(conductor_count=3, conduit_fill_pct=21.5, effective_ampacity_a=20, voltage_drop_pct=0.4,
                       route_length_m=round(circuit["branch_route"]["longest_m"], 2))
    electrical.update(service_panel_placement=PANEL, coordination_devices=devices, branch_run_levels=runs)
    source.spec_json["architecture_geometry"] = {"floors": FLOORS}
    return source


def test_peak_conductors_never_replace_the_circuit_count() -> None:
    source = _routed()
    electrical = source.calc_results["electrical"]
    topology, _ = build_electrical_models(source)
    rows = {row[0]: row for row in install_rows(electrical, source.spec_json["architecture_geometry"], topology)}
    peak = electrical["circuits"][1]["branch_route"]["peak_conductors"]
    assert peak > 3 and rows["C-02"][4:6] == ["3", str(peak)]
    assert rows["C-01"][4:6] == ["3", "3"]
    assert "SW-2" in rows["C-02"][6] and rows["C-02"][9] == "+2.700"
    assert rows["C-02"][10] == "ชั้น 1: 1.20 2.60" and rows["C-01"][12] == "–"


def test_supply_rows_wait_for_the_feeder_and_reject_a_wrong_order() -> None:
    source = _routed()
    topology, _ = build_electrical_models(source)
    rows = {row[0]: row for row in supply_rows(source.calc_results["electrical"], topology)}
    assert rows["สายป้อนมิเตอร์ถึงเมน"][2] == WAIT and rows["บัสกับเมน"][2] == WAIT
    assert protection_problems(topology) == ([], [])
    first, *others = topology.circuits
    small = replace(topology, circuits=[replace(first, effective_ampacity_a=first.breaker_a - 1), *others])
    assert protection_problems(small)[0] == [first.circuit_id]
    unknown = replace(topology, circuits=[replace(first, effective_ampacity_a=None), *others])
    assert protection_problems(unknown) == ([], [first.circuit_id])
    over = replace(topology, main_current_a=topology.main_breaker_a + 1)
    assert {r[0]: r for r in supply_rows(source.calc_results["electrical"], over)}["เมนกับโหลด"][2] == FIX


@pytest.mark.parametrize(("changes", "over", "waiting", "largest", "every"), [
    ([{}, {}, {}], [], [], KEEP, KEEP),
    # C-02 has a smaller drop than C-01, but its own limit is lower.
    ([{"voltage_drop_pct": 2.5}, {"voltage_drop_pct": 1.2, "voltage_drop_limit_pct": 1.0}, {}], ["C-02"], [], KEEP, FIX),
    ([{"voltage_drop_pct": 2.5}, {"voltage_drop_pct": None}, {}], [], ["C-02"], KEEP, WAIT),
    ([{"voltage_drop_pct": 2.5, "route_length_m": None}, {}, {}], [], ["C-01"], WAIT, WAIT),
    ([{"voltage_drop_pct": 3.5}, {"voltage_drop_pct": None}, {}], ["C-01"], ["C-02"], FIX, FIX),
    ([{"voltage_drop_pct": None}] * 3, [], ["C-01", "C-02", "C-03"], WAIT, WAIT),
])
def test_the_largest_voltage_drop_does_not_pass_the_other_circuits(
    changes: list[dict[str, Any]], over: list[str], waiting: list[str], largest: str, every: str,
) -> None:
    source = _routed()
    topology, _ = build_electrical_models(source)
    topology = replace(topology, circuits=[replace(c, **change) for c, change in zip(topology.circuits, changes, strict=True)])
    assert drop_problems(topology) == (over, waiting)
    rows = {row[0]: row for row in supply_rows(source.calc_results["electrical"], topology)}
    top, all_rows = rows["แรงดันตกสูงสุด"], rows["แรงดันตกเทียบเกณฑ์ ทุกวงจร"]
    assert (top[2], all_rows[2]) == (largest, every)
    assert all(cid in all_rows[1] for cid in over + waiting)
    assert ("ไม่มีระยะแนว" in top[1]) == (changes[0].get("route_length_m", 1) is None)


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [3, 21])
async def test_pages_are_counted_and_stay_inside_the_paper(count: int) -> None:
    source = _routed(count)
    before = deepcopy(source.calc_results)
    result = await SLDGenerator().generate(source)
    assert source.calc_results == before
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        assert len(pdf) == result.metadata["sheet_count"]
        pages = [page for page in pdf if TITLE in page.get_text()]
        assert len(pages) == result.metadata["supply_check_sheet_count"] >= 1
        text = " ".join(" ".join(page.get_text().split()) for page in pages)
        assert all(circuit["circuit_id"] in text for circuit in source.calc_results["electrical"]["circuits"])
        for page in pages:
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    assert all(page.rect.contains(pymupdf.Rect(span["bbox"])) for span in line["spans"])


@pytest.mark.asyncio
async def test_an_earlier_run_keeps_its_sheets() -> None:
    result = await SLDGenerator().generate(_project(1, 3))
    assert result.metadata["supply_check_sheet_count"] == 0
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        assert not any(TITLE in page.get_text() for page in pdf)
