"""Actual failed reflow source must retain roomless power ink in detail crops."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from ezdxf import bbox
import pytest

from app.services.generators.cad_package_contract import _electrical_contract
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_generator import CompositeAssembler, ElectricalContributor


@pytest.mark.parametrize("rotation", [0., 90.])
def test_actual_roomless_stair_switch_has_full_power_detail_coverage(rotation):
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_public_layout_power_source_20261024.json").read_bytes()
    assert sha256(raw).hexdigest() == "3fc259f93734201c5638f85fa4f4a437221205097b244df4bcad258147bd6bdf"
    record = json.loads(raw)
    assert record["scope"] == "ACTUAL_API_POWER_CROP_INPUT_NOT_FULL_EXPORT"
    composition = record["composition"]
    before = deepcopy(composition)
    contract = _electrical_contract(composition, (1, 2), building_rotation_deg=rotation)
    assert contract is not None
    assembler = CompositeAssembler()
    ElectricalContributor().contribute(assembler.msp, composition["devices"], 0, 0, "ACTUAL-API-CROP", 2)
    crops = [row.viewport_crop_bounds_mm for row in contract.sheets
             if row.floor_number == 2 and row.viewport_crop_mode == "source_plan_zone"]
    assert crops and all(crop is not None for crop in crops)
    switches = {row["id"] for row in composition["devices"] if row["floor_number"] == 2
                and row["device_type"] == "switch" and row["properties"].get("stair_shaft_id")}
    assert len(switches) == 1
    covered = set()
    for symbol in assembler.msp.query("INSERT"):
        values = [str(tag.value) for tag in symbol.get_xdata(APPID_SCAFFOLD) if tag.code == 1000]
        identity = next((value.split("=", 1)[1] for value in values if value.startswith("device_id=")), None)
        if identity not in switches:
            continue
        ink = bbox.extents([symbol], fast=False)
        assert ink.has_data
        assert any(crop[0] <= ink.extmin.x and crop[1] <= ink.extmin.y
                   and ink.extmax.x <= crop[2] and ink.extmax.y <= crop[3] for crop in crops), (
                       "ROOM_ONLY_POWER_CROPS_OMIT_ACTUAL_STAIR_SWITCH", identity,
                       tuple(ink.extmin), tuple(ink.extmax), crops)
        covered.add(identity)
    assert covered == switches
    assert composition == before


def test_linked_power_overview_uses_declared_large_paper_at_exact_one_to_one_hundred():
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_hallway_power_contract_source_20261025.json").read_bytes()
    assert sha256(raw).hexdigest() == "3c976b36b8e1a28c364f138064dd496c234d4ca0f2db828a2df158d25f4bfdb7"
    record = json.loads(raw)
    assert record["source_sha256"] == "ebede12484309acfd17dba8001ff671bfee9054b2573db7ce3cf93951fe37bb1"
    composition = record["composition"]
    contract = _electrical_contract(composition, (1, 2))
    assert contract is not None
    overviews = [row for row in contract.sheets if row.sheet_id in {"E-201", "E-202"}]
    assert len(overviews) == 2
    for sheet in overviews:
        assert sheet.power_annotation_mode == "linked_overview"
        assert sheet.scale == "1:100" and sheet.viewport_policy.paper_format == "A2"
        assert sheet.viewport_policy.preferred_scale == 100 and sheet.viewport_policy.allowed_scales == (100,)
        assert sheet.power_detail_sheet_ids
    details = [row for row in contract.sheets if row.viewport_crop_mode == "source_plan_zone"
               and row.model_kind == "power_plan"]
    assert details and all(row.scale == "1:50" for row in details)
