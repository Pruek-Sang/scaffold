"""Actual pump outputs and independent main/branch nominal-role readback."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re
import uuid

import pymupdf

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import calculate_house
from app.services.generators.base import GeneratorInput
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.pump_calculation_model import build_pump_calculation_model


def input_nominal(section, role: str) -> float:
    key = f"pipe_size_{role}"
    value = section.get("water_supply", {}).get(key, section.get(f"water_supply.{key}"))
    while isinstance(value, dict) and "value" in value:
        value = value["value"]
    assert isinstance(value, (int, float)) and math.isfinite(value) and value > 0, ("R16-PUMP_SOURCE_ROLE", role, value)
    return float(value)


async def recompute_pump_input(main_mm: int | None, branch_mm: int | None) -> GeneratorInput:
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    record = json.loads(raw)
    snapshot = record["runtime_snapshot"]
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["openings"] = deepcopy(snapshot["architecture_geometry"]["openings"])
    if main_mm is not None:
        assert branch_mm is not None
        spec["sanitary"]["water_supply"] = {"pipe_size_main": main_mm, "pipe_size_branch": branch_mm}
    before = deepcopy(spec)
    execution = await calculate_house(spec)
    assert execution.errors == [] and all(value == "ok" for value in execution.discipline_results.values()), execution.errors
    assert spec == before
    identity = record["provenance"]
    return GeneratorInput(
        project_id=uuid.UUID(identity["project_id"]), spec_id=uuid.UUID(identity["spec_id"]),
        design_run_id=uuid.uuid5(uuid.UUID(identity["design_run_id"]), f"local-pump-input-{main_mm}-{branch_mm}"),
        project_name="Recomputed recorded pump input - NOT A PERSISTED RUN", project_code="LOCAL-PUMP-INPUT",
        spec_version=1, calc_results=execution.to_dict(), rooms=record["room_payload"], spec_json=spec,
    )


def pump_numeric_cell(page, label: str) -> dict:
    lefts = [rect.x0 for heading in ("Input / Result", "Parameter", "System") for rect in page.search_for(heading)]
    labels = [rect for rect in page.search_for(label) if any(abs(rect.x0-x) < .1 for x in lefts)]
    if page.rect.width < 600:
        label_parts = [rect for rect in page.search_for(label) if rect.x1 < page.rect.width * .42]
        assert label_parts and len(label_parts) <= 2, ("R16-PUMP_CELL_LABEL", label, label_parts)
        labels = [pymupdf.Rect(label_parts[0])]
        for part in label_parts[1:]:
            labels[0].include_rect(part)
        assert labels[0].height < 30, ("R16-PUMP_CELL_AMBIGUOUS", label, labels[0])
    assert len(labels) == 1, ("R16-PUMP_CELL_LABEL", label, [tuple(rect) for rect in labels])
    anchor = labels[0]
    numbers = sorted((word for word in page.get_text("words")
        if word[0] > anchor.x1 and anchor.y0 - (7 if page.rect.width < 600 else 0) <= (word[1]+word[3])/2 <= anchor.y1
        and re.fullmatch(r"-?\d[\d,]*(?:\.\d+)?", word[4])), key=lambda word: word[0])
    assert numbers, ("R16-PUMP_CELL_NUMBER", label)
    word = numbers[0]
    assert page.rect.contains(pymupdf.Rect(word[:4]))
    return {"label": label, "value": str(Decimal(word[4].replace(",", ""))), "bounds_pt": list(word[:4]),
            "label_bounds_pt": list(anchor), "scope": "ACTUAL_VISIBLE_TEXT_CELL_NOT_NATIVE_PIXEL_APPROVAL"}


def verify_pump_arithmetic(document, model, source) -> dict:
    sanitary = source.calc_results["sanitary"]
    fixtures = sanitary["fixtures"]
    assert len({row["fixture_id"] for row in fixtures}) == len(fixtures)
    quantities = [row.get("quantity", 1) for row in fixtures]
    assert all(isinstance(value, int) and value > 0 for value in quantities)
    assert sum(quantity*row["wsfu"] for quantity, row in zip(quantities, fixtures, strict=True)) == model.total_wsfu
    assert sum(quantity*row["dfu"] for quantity, row in zip(quantities, fixtures, strict=True)) == model.total_dfu
    assert sum(quantities) == model.fixture_count
    wsfu = sanitary["wsfu"]
    exact_lpm = Decimal(str(wsfu["peak_flow_gpm"])) * Decimal("3.785411784")
    q = exact_lpm / Decimal(60000)
    assert abs(exact_lpm - Decimal(str(wsfu["calculation_peak_flow_lpm"]))) < Decimal("1e-10")
    assert abs(q - Decimal(str(model.pump_flow_m3_s))) < Decimal("1e-12")
    power = Decimal(str(model.fluid_density_kg_m3))*Decimal(str(model.gravity_m_s2))*q*Decimal(str(model.pump_head_m))/Decimal(str(model.pump_efficiency))
    assert abs(power - Decimal(str(model.pump_power_w))) <= Decimal("0.05")
    demand = model.occupants*model.demand_l_per_person_day + model.special_demand_l
    assert demand == model.daily_demand_l
    assert abs(model.tank_required_l-demand*model.tank_reserve_days*model.tank_safety_factor) < .005
    assert sum(model.tank_unit_sizes_l) == model.tank_installed_l >= model.tank_required_l
    a4 = document[0].rect.width < 600
    assert len(document) >= 2 if a4 else len(document) == 2
    for page in document:
        assert abs(page.rect.width*25.4/72-(210 if a4 else 420)) < .01
        assert abs(page.rect.height*25.4/72-297) < .01
        if a4:
            assert "REF: " in page.get_text() and "(Prelim)" in page.get_text()
        else:
            assert str(source.design_run_id) in page.get_text()
    if a4:
        assert str(source.design_run_id) in (document.metadata.get("subject") or "")
    quantities = [(0, "Occupants", model.occupants, .00005),
                  (0, "Total daily demand", demand, .00005),
                  (1, "(Peak flow)" if a4 else "Peak flow (display)", model.peak_flow_lpm, .00005),
                  (1, "Calculation flow" if a4 else "Peak flow (calculation)", float(exact_lpm), 5e-7 if a4 else 5e-9),
                  (1, "Flow Q" if a4 else "Calculation flow", float(q), 5e-9 if a4 else 5e-11),
                  (1, "Total head", model.pump_head_m, .00005),
                  (1, "Input power" if a4 else "Calculated input power", model.pump_power_w, .00005),
                  (1, "Supply branch", sanitary["route_constraints"]["supply_diameter_mm"], .00005)]
    main = sanitary["route_constraints"].get("main_supply_diameter_mm")
    assert model.pipe_sizes_mm["supply"] == main
    assert model.pipe_sizes_mm["branch_supply"] == sanitary["route_constraints"]["supply_diameter_mm"]
    if main is not None:
        quantities.append((1, "Main supply", main, .00005))
    else:
        page = document[1]
        headings = page.search_for("System")
        notes_headers = page.search_for("Calculation Notes")
        table_top = min((heading.y1 for heading in headings), default=0.0)
        table_bottom = min((heading.y0 for heading in notes_headers), default=page.rect.height)
        labels = [rect for rect in page.search_for("Main supply")
                  if (table_top <= rect.y0 and rect.y1 <= table_bottom and rect.x1 < page.rect.width * .42 if a4 else
                      any(abs(rect.x0 - heading.x0) < .1 for heading in headings))]
        assert len(labels) == 1, "PUMP_LEGACY_MAIN_ROW_INVENTORY"
        label = labels[0]
        pending = [rect for rect in page.search_for("NEEDS INPUT") if rect.x0 > label.x1
                   and label.y0 <= (rect.y0 + rect.y1) / 2 <= label.y1]
        assert len(pending) == 1 and page.rect.contains(pending[0]), "PUMP_LEGACY_MAIN_MUST_SHOW_MISSING_IN_OWN_CELL"
        assert model.engineer_review_required and any("MAIN SUPPLY NOMINAL SIZE NEEDS INPUT" in note for note in model.source_notes)
    riser = sanitary["route_constraints"].get("riser_supply_diameter_mm")
    assert model.pipe_sizes_mm["riser_supply"] == riser
    if riser is not None:
        quantities.append((1, "Supply riser", riser, .00005))
    cells = []
    for page_index, label, expected, tolerance in quantities:
        cell = pump_numeric_cell(document[page_index], label)
        assert abs(float(cell["value"])-expected) <= tolerance, ("R16-PUMP_PDF_SOURCE_PARITY", cell, expected)
        cells.append({"page": page_index+1, **cell})
    return {"fixture_count": model.fixture_count, "wsfu": model.total_wsfu, "dfu": model.total_dfu,
            "exact_flow_lpm": str(exact_lpm), "flow_m3_s": str(q), "power_w": str(power), "cells": cells,
            "scope": "NUMERIC_PARITY_NOT_ID_PRESSURE_PUMP_SELECTION_OR_SAFETY"}


def pump_role_readback(document, model, source) -> dict:
    main = input_nominal(source.spec_json["sanitary"], "main")
    branch = input_nominal(source.spec_json["sanitary"], "branch")
    constraints = source.calc_results["sanitary"]["route_constraints"]
    cell = pump_numeric_cell(document[1], "Main supply")
    fixture_branches = [row["supply_diameter_mm"] for row in source.calc_results["sanitary"]["fixtures"]
                        if row["fixture_type"] != "floor_drain"]
    assert fixture_branches and all(value == branch for value in fixture_branches)
    assert constraints["supply_diameter_mm"] == branch
    boundaries = {
        "source_main": {"expected_nominal_mm": main, "actual_nominal_mm": constraints.get("main_supply_diameter_mm")},
        "model_main": {"expected_nominal_mm": main, "actual_nominal_mm": model.pipe_sizes_mm["supply"]},
        "printed_main": {"expected_nominal_mm": main, "actual_nominal_mm": float(cell["value"])},
    }
    for row in boundaries.values():
        row["retained"] = row["actual_nominal_mm"] == row["expected_nominal_mm"]
    return {"main_input_nominal_mm": main, "branch_input_nominal_mm": branch, "boundaries": boundaries,
            "fixture_branch_nominals_mm": fixture_branches, "main_pdf_cell": cell,
            "unproven": ["actual internal diameter/catalog class", "velocity criterion", "available pressure",
                         "elevation/friction/fittings/residual head", "pump curve/efficiency selection", "authority"]}


async def render_actual_pump(source: GeneratorInput, directory: Path, *, pdf_bytes: bytes | None = None):
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    model = build_pump_calculation_model(source)
    if pdf_bytes is None:
        pdf_bytes = (await PumpCalcGenerator().generate(source)).content
    assert original == json.dumps(asdict(source), sort_keys=True, default=str)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "source-input.json").write_text(original, encoding="utf-8")
    (directory / "pump-model.json").write_text(json.dumps(model.to_payload(), indent=2), encoding="utf-8")
    (directory / "PUMP-CALC.pdf").write_bytes(pdf_bytes)
    return pymupdf.open(directory / "PUMP-CALC.pdf"), model
