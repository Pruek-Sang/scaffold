"""Actual API rail failure: declare enough paper before routing dense RCP labels."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import pytest

from app.services.generators.cad_package_contract import (
    _electrical_contract, usable_cad_viewport_size_mm,
)
from app.services.generators.cad_truth_gate import expected_sheet_paper_contract
from app.services.generators.electrical_symbol_registry import lighting_plan_device_kind


@pytest.fixture
def actual():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_rcp_overview_capacity_actual_20261117.zip").read_bytes()
    assert sha256(body).hexdigest() == "e13b6cf88dfca4ce57b5b6ff4f1a0dd9d34fbd65130c1d2fb152401fcca4e29b"
    with ZipFile(io.BytesIO(body)) as bundle:
        assert bundle.namelist() == ["actual-capacity.json"]
        raw = bundle.read("actual-capacity.json")
    assert sha256(raw).hexdigest() == "505e86ff18cc035283c483ea9ced9e9460662bd5e2fdc5ef16559d78a76b4d30"
    record = json.loads(raw)
    assert record["scope"] == "ACTUAL_API_COMPOSITION_AND_UNPATCHED_RAIL_FAILURE_NOT_CLOUD"
    return record


def overview(composition):
    contract = _electrical_contract(composition, tuple(row["floor_number"] for row in composition["floors"]))
    assert contract is not None
    return next(sheet for sheet in contract.sheets if sheet.sheet_id == "E-101")


@pytest.fixture
def actual_stair_landings():
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_power_direction_landings_actual_20261118.json").read_bytes()
    record = json.loads(raw)
    assert record["scope"] == "ACTUAL_API_STAIR_DIRECTION_LANDING_COMPONENT_NOT_COMPLETE_GENERATOR_INPUT"
    assert record["source_sha256"] == "fdf01182d60da5908f3607601107f419be8bd5757392a2dc551baecdefae2ce7"
    return record["composition"]


def test_direction_landing_transport_preserves_actual_source_bounds(actual_stair_landings):
    from app.services.generators.cad_package_contract import _power_direction_landing_bounds

    composition = actual_stair_landings
    before = deepcopy(composition)
    floors = sorted({row[key] for row in composition["stair_shafts"]
                     for key in ("bottom_floor_number", "top_floor_number")})
    checked = 0
    for floor in floors:
        stairs = [row for row in composition["stair_shafts"]
                  if floor in (row["bottom_floor_number"], row["top_floor_number"])]
        expected = []
        for stair in stairs:
            geometry = stair["properties"]["stair_geometry"]
            direction = "LANDING-TOP" if floor == stair["top_floor_number"] else "LANDING-BOTTOM"
            landing, = [row for row in geometry["landings"] if row["id"] == direction]
            xs, ys = [p[0] for p in landing["vertices_mm"]], [p[1] for p in landing["vertices_mm"]]
            expected.append((min(xs), min(ys), max(xs), max(ys)))
        assert _power_direction_landing_bounds(composition, floor) == tuple(expected)
        checked += len(expected)
    assert checked == 2
    assert composition == before


@pytest.mark.parametrize("corruption", ["missing_landing", "nonfinite", "boolean", "incomplete_vertex"])
def test_power_direction_context_rejects_malformed_actual_source(actual_stair_landings, corruption):
    from app.services.generators.cad_package_contract import _power_direction_landing_bounds

    composition = deepcopy(actual_stair_landings)
    stair = composition["stair_shafts"][0]
    landings = stair["properties"]["stair_geometry"]["landings"]
    if corruption == "missing_landing":
        landings.pop()
    elif corruption == "nonfinite":
        landings[0]["vertices_mm"][0][0] = float("nan")
    elif corruption == "boolean":
        landings[0]["vertices_mm"][0][0] = True
    else:
        landings[0]["vertices_mm"][0].pop()
    with pytest.raises(ValueError, match="POWER_ZONE_STAIR_CONTEXT"):
        _power_direction_landing_bounds(composition, stair["bottom_floor_number"])


def test_actual_dense_overview_has_capacity_for_every_captured_label(actual):
    before = deepcopy(actual)
    sheet = overview(actual["composition"])
    args = actual["arguments"]
    assert len(args["callouts"]) == 40
    assert sum(row["fixture_type"] == "room" for row in args["callouts"]) == 11
    envelopes = args["measured_label_vertical_bounds_mm"]
    required = sum(high-low for low, high in envelopes.values()) + 2.0*(len(envelopes)-2)
    assert required == pytest.approx(295.50428571428574, abs=1e-9)
    policy = sheet.viewport_policy
    available = 2*(usable_cad_viewport_size_mm(policy)[1]-2*policy.annotation_rail_gutter_mm)
    assert available >= required, f"RCP_OVERVIEW_LABEL_CAPACITY: required={required}, available={available}"
    assert policy.paper_format == "A2", "Use first sufficient standard paper, not arbitrary oversizing"
    assert (policy.preferred_scale, policy.allowed_scales, policy.allowed_twists_deg) == (50, (), (0,))
    assert sheet.rcp_annotation_mode == "linked_overview" and sheet.rcp_detail_sheet_ids
    assert actual == before, "Paper expansion must not mutate any source geometry or capture"


def declared_large_overview(actual):
    sheet = asdict(overview(actual["composition"]))
    sheet["viewport_policy"]["paper_format"] = "A2"
    sheet["viewport_policy"]["oversize_fallback"] = "rcp_linked_overview"
    return sheet


def test_reader_accepts_only_declared_standard_rcp_overview_paper(actual):
    assert expected_sheet_paper_contract(declared_large_overview(actual)) == (
        (594., 420.), "ISO_full_bleed_A2_(594.00_x_420.00_MM)"), "RCP_OVERVIEW_PAPER_SCOPE_UNRECOGNIZED"


@pytest.mark.parametrize("mutation", ["model", "mode", "floor", "crop", "source", "bounds", "links", "fallback", "preferred", "scales", "paper"])
def test_reader_does_not_grant_large_paper_to_unsupported_scope(actual, mutation):
    sheet = declared_large_overview(actual)
    if mutation == "model":
        sheet["model_kind"] = "panel_load_schedule"
    elif mutation == "mode":
        sheet["rcp_annotation_mode"] = "full_detail"
    elif mutation == "floor":
        sheet["floor_number"] = None
    elif mutation == "crop":
        sheet["viewport_crop_mode"] = "source_rcp_room"
    elif mutation == "source":
        sheet["viewport_crop_source_id"] = "foreign-room"
    elif mutation == "bounds":
        sheet["viewport_crop_bounds_mm"] = [0., 0., 1000., 1000.]
    elif mutation == "links":
        sheet["rcp_detail_sheet_ids"] = []
    elif mutation == "fallback":
        sheet["viewport_policy"]["oversize_fallback"] = "fail_closed"
    elif mutation == "preferred":
        sheet["viewport_policy"]["preferred_scale"] = 150
    elif mutation == "scales":
        sheet["viewport_policy"]["allowed_scales"] = [150]
    elif mutation == "paper":
        sheet["viewport_policy"]["paper_format"] = "A4"
    assert expected_sheet_paper_contract(sheet) is None, mutation


def test_actual_smaller_overview_retains_a3_without_losing_source(actual):
    from app.services.generators.base import GeneratorInput
    from app.services.generators.drawing_set_model import build_drawing_set_model

    path = Path(__file__).parents[1] / "fixtures/phase28i_semantic_rcp_stair_source_20261027.zip"
    with ZipFile(path) as bundle:
        source = GeneratorInput.from_dict(json.loads(bundle.read("source-input.json")))
    composition = build_drawing_set_model(source).to_payload()["composition"]
    devices = [row for row in composition["devices"] if row["floor_number"] == 1
               and lighting_plan_device_kind(row["device_type"]) is not None]
    assert len(devices) == 21
    assert overview(composition).viewport_policy.paper_format == "A3"


def test_shared_vertical_metrics_preserve_all_actual_captured_envelopes(actual):
    from app.services.generators.cad_font_profile import cad_callout_vertical_metrics, canonical_cad_font

    for row in actual["arguments"]["callouts"]:
        compact = row["fixture_type"] == "device"
        bounds, pitch = cad_callout_vertical_metrics(3.0 if compact else 3.5, compact=compact)
        assert bounds == pytest.approx(actual["arguments"]["measured_label_vertical_bounds_mm"][row["source_id"]], abs=1e-12)
        primary = canonical_cad_font(3.0 if compact else 3.5).measurements
        secondary = canonical_cad_font(2.5).measurements
        assert pitch == math.ceil((secondary.cap_height+primary.descender_height+.5)*100.)/100.+.01
