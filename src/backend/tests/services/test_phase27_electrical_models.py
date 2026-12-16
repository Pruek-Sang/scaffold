"""Phase 27F electrical source-model tests."""

from __future__ import annotations

import uuid
import json
import io
import runpy
import re
from pathlib import Path
from copy import deepcopy
from hashlib import sha256
from dataclasses import replace

import pytest
import openpyxl
import ezdxf

from app.services.generators.base import GeneratorInput
from app.services.cross_artifact_trace import build_electrical_artifact_trace
from app.services.generators.electrical_models import (
    ElectricalModelError,
    build_electrical_models,
)
from app.services.generators.sld_generator import SLDGenerator
from app.services.generators.electrical_model_proof import check_electrical_topology_proof, check_panel_schedule_proof
from app.services.generators.schedule_generator import ScheduleGenerator, _conduit_type
from app.services.generators.panel_workbook_registry import read_panel_registry, write_panel_registry
from app.services.generators.electrical_panel_presentation import build_panel_presentation
from app.services.generators.electrical_model_proof import check_rendered_panel_source
from app.services.generators.electrical_model_proof import check_workbook_panel_source
from tests.helpers.document_semantic_expectations import panel_workbook_cells
from app.services.generators.discipline_dxf_package import _draw_panel_page
from app.services.generators.cad_package_contract import CadSheetContract
from app.services.generators.cad_rendered_drafting_gate import _text_exceeds_declared_zone


@pytest.mark.parametrize("tamper", ["missing", "extra", "reordered", "hash", "count", "duplicate"])
def test_panel_registry_large_transport_rejects_corruption(tamper: str) -> None:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "metadata"
    payload = {"pages": [{"name": "large registry", "labels": "a" * 32000 + "b" * 32000}]}
    write_panel_registry(sheet, 1, payload)
    body = io.BytesIO()
    book.save(body)
    reopened = openpyxl.load_workbook(io.BytesIO(body.getvalue()))
    assert read_panel_registry(reopened) == payload
    sheet = reopened["metadata"]
    descriptor = json.loads(sheet["B1"].value)
    count = descriptor["parts"]
    if tamper == "missing":
        sheet["C1"] = None
    elif tamper == "extra":
        sheet.cell(1, count + 3, "unregistered bytes")
    elif tamper == "reordered":
        sheet["C1"].value, sheet["D1"].value = sheet["D1"].value, sheet["C1"].value
    elif tamper == "hash":
        descriptor["sha256"] = "0" * 64
        sheet["B1"] = json.dumps(descriptor)
    elif tamper == "count":
        descriptor["parts"] = True
        sheet["B1"] = json.dumps(descriptor)
    else:
        sheet.append(["panel_presentation", sheet["B1"].value])
    changed = io.BytesIO()
    reopened.save(changed)
    with pytest.raises(ValueError, match="registry"):
        read_panel_registry(openpyxl.load_workbook(io.BytesIO(changed.getvalue())))


@pytest.mark.parametrize("chunked", (False, True))
@pytest.mark.parametrize("tamper", (None, "descriptor_only", "empty_pages", "missing_sheet",
                                    "missing_cells", "hidden_sheet", "extra_sheet"))
def test_native_excel_registry_requires_complete_real_page_coverage(tmp_path: Path, chunked: bool, tamper: str | None) -> None:
    read = runpy.run_path(str(Path(__file__).resolve().parents[4] / "scratch/read_native_panel_registry.py"))[
        "load_native_panel_registry"]
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "LOAD-SCHEDULE"
    sheet["A1"] = 42
    metadata = book.create_sheet("metadata")
    payload = {"adapter_profile": "TEST_ONLY", "pages": [{"sheet_id": "E-602", "sheet_name": sheet.title,
        "kind": "main", "cells": [{"address": "A1", "field": "load_va"}]}]}
    if chunked:
        payload["transport_padding"] = "x" * 64000
    if tamper == "empty_pages":
        payload["pages"] = []
    elif tamper == "missing_sheet":
        payload["pages"][0]["sheet_name"] = "absent"
    elif tamper == "missing_cells":
        payload["pages"][0]["cells"] = []
    elif tamper == "hidden_sheet":
        sheet.sheet_state = "hidden"
    elif tamper == "extra_sheet":
        book.create_sheet("E-602-D01")
    write_panel_registry(metadata, 1, payload)
    if tamper == "descriptor_only":
        metadata["B1"] = json.dumps({"schema": "scaffold.panel_registry_chunks/1", "parts": 1,
                                   "characters": 10, "sha256": "0" * 64})
        metadata["C1"] = None
    path = tmp_path / "native-registry.xlsx"
    book.save(path)
    if tamper is None:
        assert read(path) == payload
    else:
        with pytest.raises(ValueError, match="COVERAGE|registry"):
            read(path)


@pytest.mark.asyncio
@pytest.mark.parametrize("tamper", [
    "source_hash", "cached_hash", "source_model", "cached_value",
    "cached_formula", "cached_format", "cached_extra", "cached_hidden",
])
async def test_native_excel_workbook_binding_rejects_wrong_source_or_cache(tmp_path: Path, tamper: str) -> None:
    source = _input_with_electrical([
        {"name": "Kitchen outlets", "type": "outlet", "power_w": 2400, "wire_mm2": 2.5, "mcb_a": 16},
    ])
    source.spec_id = uuid.uuid4()
    _, panel = build_electrical_models(source)
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    original = tmp_path / "input"
    printed = tmp_path / "excel-print"
    original.mkdir()
    printed.mkdir()
    (original / "source.xlsx").write_bytes(result.content)
    cached = printed / "cached.xlsx"
    cached.write_bytes(result.content)
    row = {"source": "source.xlsx", "source_sha256": sha256(result.content).hexdigest(),
           "cached": "cached.xlsx", "cached_sha256": sha256(result.content).hexdigest()}
    script = Path(__file__).resolve().parents[4] / "scratch/inspect_panel_excel_physical_grid.py"
    validate = runpy.run_path(str(script))["validate_workbook_binding"]
    payload = panel.to_payload()
    validate(tmp_path, printed, row, payload)
    if tamper in {"source_hash", "cached_hash"}:
        row[f"{tamper.removesuffix('_hash')}_sha256"] = "0" * 64
    elif tamper == "source_model":
        payload["model_hash"] = "0" * 64
    else:
        book = openpyxl.load_workbook(cached)
        main = result.metadata["panel_presentation"]["pages"][0]
        field = "connected_load_va" if tamper == "cached_formula" else "main_load_va"
        record = next(item for item in main["cells"] if item["field"] == field)
        cell = book[main["sheet_name"]][record["address"]]
        if tamper == "cached_value":
            cell.value += 1
        elif tamper == "cached_formula":
            cell.value = "=SUM('PER-ROOM-LOAD'!F4:F4)"
        elif tamper == "cached_format":
            cell.number_format = "0.000"
        elif tamper == "cached_hidden":
            book["COMPLIANCE"].sheet_state = "hidden"
        else:
            sheet = book[main["sheet_name"]]
            sheet.cell(sheet.max_row + 1, 1, "Unexpected customer content")
        book.save(cached)
        book.close()
        row["cached_sha256"] = sha256(cached.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="CAD_NATIVE_WORKBOOK_BINDING"):
        validate(tmp_path, printed, row, payload)


def _input_with_electrical(circuits: list[dict], service_type: str = "1ph-220v") -> GeneratorInput:
    return GeneratorInput(
        project_id=uuid.uuid4(),
        project_name="Phase 27 Electrical House",
        project_code="P27-ELEC",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        calc_results={
            "electrical": {
                "service_type": service_type,
                "panel_id": "LP-1",
                "main_breaker_a": 63,
                "total_demand_w": sum(float(c["power_w"]) for c in circuits) * 0.8,
                "demand_factor": 0.8,
                "circuits": circuits,
            }
        },
        spec_json={"lod_level": 200},
    )


@pytest.mark.parametrize("protection", ["RCBO 30mA", "RCCB 30mA"])
def test_integrated_protection_has_no_second_series_device(protection: str) -> None:
    integral = protection == "RCBO 30mA"
    kind = "RCBO" if integral else "MCB"
    source = _input_with_electrical([{
        "name": "Kitchen outlets", "type": "outlet", "power_w": 1200, "wire_mm2": 2.5,
        "breaker_a": 16, "breaker_type": kind, "requires_rcd": True, "rcd_type": protection,
    }])
    topology, panel = build_electrical_models(source)
    assert panel.circuits[0].breaker_type == kind
    devices = {device.device_id: device for device in topology.devices}
    assert devices["BREAKER-C-01"].attributes["breaker_type"] == kind
    assert ("RCD-C-01" in devices) is not integral
    edges = {(edge.from_device_id, edge.to_device_id) for edge in topology.connections}
    if integral:
        assert ("BREAKER-C-01", "LOAD-C-01") in edges
    else:
        assert {("BREAKER-C-01", "RCD-C-01"), ("RCD-C-01", "LOAD-C-01")} <= edges


def test_conflicting_declared_branch_protection_rejected_and_legacy_topology_preserved() -> None:
    row = {
        "name": "Kitchen", "type": "outlet", "power_w": 1200, "wire_mm2": 2.5,
        "breaker_a": 16, "requires_rcd": True, "rcd_type": "RCBO 30mA",
    }
    legacy, _ = build_electrical_models(_input_with_electrical([row]))
    assert "RCD-C-01" in {device.device_id for device in legacy.devices}
    with pytest.raises(ElectricalModelError, match="conflicting branch protection"):
        build_electrical_models(_input_with_electrical([{**row, "breaker_type": "MCB"}]))


def test_builds_shared_topology_and_panel_schedule_from_calculated_circuits() -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "current_a": 2.73, "wire_mm2": 1.5, "mcb_a": 10},
        {"name": "Kitchen outlets", "type": "outlet", "power_w": 2400, "current_a": 10.91, "wire_mm2": 2.5, "mcb_a": 16},
    ])

    topology, schedule = build_electrical_models(gen_input)

    assert topology.circuits[0].circuit_id == "C-01"
    assert topology.circuits[0].conductor_count == 3
    assert topology.circuits[0].ground_wire_mm2 == 1.5
    assert topology.circuits[0].wire_label == "2x1.5 mm² + G 1.5 mm²"
    assert topology.circuits[1].description == "Kitchen outlets"
    assert schedule.circuits == topology.circuits
    assert schedule.connected_load_va == 3000
    assert schedule.demand_load_va == 2400
    assert schedule.load_classification["Lighting"] == 600
    assert schedule.load_classification["Receptacle"] == 2400


@pytest.mark.asyncio
@pytest.mark.parametrize("phases, columns", [(1, 14), (3, 16)])
async def test_per_room_load_print_reserves_thai_class_width(phases: int, columns: int) -> None:
    from tests.helpers.report_panel_cad import recompute_panel_input

    source = await recompute_panel_input(phases)
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content), data_only=True)
    sheet = book["PER-ROOM-LOAD"]
    assert sheet.max_column == columns and sheet.page_setup.scale == 100
    assert str(sheet.page_setup.paperSize) == sheet.PAPERSIZE_A3
    assert "A/C\nเครื่องปรับอากาศ" in [row[-1] for row in sheet.values]
    # In this native Excel profile a character spans six points on paper.
    widths = [sheet.column_dimensions[openpyxl.utils.get_column_letter(col)].width * 6 * 25.4 / 72
              for col in range(1, columns + 1)]
    assert 39.5 <= widths[-1] <= 40.5
    assert sum(widths) == pytest.approx(398, abs=0.25)
    assert all(row[-1].alignment.wrap_text and not row[-1].alignment.shrink_to_fit
               for row in sheet.iter_rows(min_row=4) if row[-1].value)


@pytest.mark.asyncio
async def test_load_classes_follow_circuit_type_across_panel_workbook_and_sld() -> None:
    import pymupdf

    cases = [
        ("pump", "Backup pump", "Motor/Pump", "มอเตอร์และปั๊ม"),
        ("ev_charger", "EV power", "EV", "ที่ชาร์จรถไฟฟ้า"),
        ("water_heater", "Hot water outlet", "Water Heater", "เครื่องทำน้ำอุ่น"),
        ("receptacle", "Lighting socket", "Receptacle", "เต้ารับ"),
        ("general", "Storage level 2", "Appliance", "โหลดอื่น ๆ"),
        ("general", "Stair access", "Appliance", "โหลดอื่น ๆ"),
    ]
    source = _input_with_electrical([
        {"type": kind, "name": name, "power_w": 100 * i, "wire_mm2": 2.5, "mcb_a": 16}
        for i, (kind, name, _, _) in enumerate(cases, 1)
    ])
    source.spec_id = uuid.uuid4()
    _, panel = build_electrical_models(source)
    assert panel.load_classification == {"Motor/Pump": 100, "EV": 200, "Water Heater": 300,
                                         "Receptacle": 400, "Appliance": 1100}
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content), data_only=True)
    rows = list(book["PER-ROOM-LOAD"].values)[3:3 + len(cases)]
    totals = {r[0]: (r[1], r[3]) for r in list(book["DEMAND-CALC"].values)[3:] if r[0]}
    assert totals["TOTAL"] == (2100, 1680)
    pdf = await SLDGenerator().generate(source)
    with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
        diagram = " ".join(document[0].get_text().split())
    for row, (_, name, key, thai) in zip(rows, cases, strict=True):
        assert row[3] == name and row[-1] == f"{key}\n{thai}"
        assert totals[row[-1]] == (panel.load_classification[key], panel.demand_load_classification[key])
        assert thai in diagram


def test_three_phase_model_has_abc_phase_columns() -> None:
    gen_input = _input_with_electrical(
        [
            {"name": "Main AC", "type": "air_conditioner", "phase": "3ph", "power_w": 9000, "wire_mm2": 4, "mcb_a": 20},
            {"name": "Lighting", "type": "lighting", "power_w": 900, "wire_mm2": 1.5, "mcb_a": 10},
            {"name": "Receptacle", "type": "outlet", "power_w": 1800, "wire_mm2": 2.5, "mcb_a": 16},
        ],
        service_type="3ph-400/230v",
    )

    topology, schedule = build_electrical_models(gen_input)

    assert topology.phase_count == 3
    assert schedule.phase_totals_va["A"] > 0
    assert schedule.phase_totals_va["B"] > 0
    assert schedule.phase_totals_va["C"] > 0
    assert topology.circuits[0].phase == "ABC"
    assert topology.circuits[0].phase_columns == {"A": 3000.0, "B": 3000.0, "C": 3000.0}
    assert topology.circuits[0].conductor_count == 5
    assert topology.circuits[0].ground_wire_mm2 == 4.0
    assert topology.circuits[0].wire_label == "4x4 mm² + G 4 mm²"


def _panel_input() -> GeneratorInput:
    return _input_with_electrical([
        {"name": "Three-phase appliance", "phase": "3ph", "type": "air_conditioner",
         "power_w": 9000, "wire_mm2": 4, "mcb_a": 20},
        {"name": "Lighting", "phase": "A", "type": "lighting",
         "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ], service_type="3ph-400/230v")


def _explicit_panel_basis() -> dict:
    return {
        "bus_rating_a": 100, "usable_ways": 6, "module_capacity": 8,
        "main_ic_ka": 15, "upstream_panel": "UTILITY", "panel_location": "Utility room",
        "panel_mounting": "Surface mounted",
        "field_sources": {name: {"source_status": "explicit_design_input", "source_id": "PANEL-INPUT-1"}
                          for name in ("bus_rating_a", "usable_ways", "module_capacity", "main_ic_ka",
                                       "upstream_panel", "panel_location", "panel_mounting")},
        "way_layout": {
            "layout_kind": "odd_even_per_pole",
            "profile_id": "TEST-PANEL-6-WAYS/1", "source_status": "explicit_design_input",
            "source_id": "PANEL-INPUT-1",
            "ways": [
                {"slot": 1, "row": 1, "side": "odd", "phase": "A"},
                {"slot": 2, "row": 1, "side": "even", "phase": "A"},
                {"slot": 3, "row": 2, "side": "odd", "phase": "B"},
                {"slot": 4, "row": 2, "side": "even", "phase": "B"},
                {"slot": 5, "row": 3, "side": "odd", "phase": "C"},
                {"slot": 6, "row": 3, "side": "even", "phase": "C"},
            ],
            # Circuit 1 is not way 1. Its three poles occupy the even side.
            "circuit_slots": {"C-01": [2, 4, 6], "C-02": [1]},
        },
    }


@pytest.mark.parametrize("phase_count", [1, 3])
def test_panel_presentation_is_source_driven_readable_and_does_not_invent_positions(phase_count: int) -> None:
    source = _input_with_electrical([
        {"name": "Kitchen outlets", "type": "outlet", "power_w": 2400, "wire_mm2": 2.5,
         "mcb_a": 16, "conduit_size_mm": 25, "conduit_type": "EMT"},
    ], service_type="1ph-220v" if phase_count == 1 else "3ph-400/230v")
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    before = deepcopy(payload)
    result = build_panel_presentation(payload, "Test house")
    assert payload == before
    assert result.source_model_hash == payload["model_hash"]
    assert result.pages[0].sheet_id == "E-602"
    assert any(page.sheet_id == "E-602-D01" for page in result.pages)
    for page in result.pages:
        for cell in page.cells:
            assert cell.text_height >= 2.5
            assert 11 <= cell.x < cell.x + cell.width <= 409.01
            assert 79 <= cell.top - cell.height < cell.top <= 286
    main = result.pages[0]
    text = "\n".join(line for cell in main.cells for line in cell.lines)
    assert "NEEDS ENGINEER INPUT" in text
    assert "SPARE" not in text and "SPACE" not in text
    if phase_count == 3:
        assert "PHYSICAL WAY MAP" in text
    else:
        assert any(cell.field == "main_conduit_size_mm" and cell.lines == ("25 mm",) for cell in main.cells)
        assert any(cell.field == "main_load_va" and cell.lines == ("2400",) for cell in main.cells)
    assert any(cell.circuit_id == "C-01" and "2400 VA" in " ".join(cell.lines)
               for page in result.pages for cell in page.cells if cell.field == "protective_detail")


def test_panel_three_phase_face_uses_explicit_slots_not_circuit_id_parity() -> None:
    source = _panel_input()
    source.calc_results["electrical"]["panel_basis"] = _explicit_panel_basis()
    _, panel = build_electrical_models(source)
    pages = build_panel_presentation(panel.to_payload(), "Test house").pages
    main = pages[0]
    by_field = {(cell.circuit_id, cell.field): cell for cell in main.cells if cell.circuit_id}
    assert by_field["C-02", "main_slot_0"].x == 11
    assert by_field["C-01", "main_slot_13"].x == 309
    assert any(cell.circuit_id == "C-01" and cell.field == "main_slot_12" and cell.lines == ("20",)
               for cell in main.cells)
    # Each phase pole is visible, and the breaker rating occurs only once.
    owned = [cell for cell in main.cells if cell.circuit_id == "C-01"]
    assert sum(cell.lines == ("3000",) for cell in owned) == 3
    assert sum(cell.field == "main_slot_12" and cell.lines == ("20",) for cell in owned) == 1


def test_three_phase_unknown_ways_keeps_all_loads_in_main_register() -> None:
    _, panel = build_electrical_models(_panel_input())
    payload = panel.to_payload()
    before = deepcopy(payload)
    mains = [page for page in build_panel_presentation(payload, "Test house").pages if page.kind == "main"]
    cells = [cell for page in mains for cell in page.cells]
    assert [cell.circuit_id for cell in cells if cell.field == "main_circuit_id"] == ["C-01", "C-02"]
    for circuit in payload["circuits"]:
        owned = {cell.field: cell for cell in cells if cell.circuit_id == circuit["circuit_id"]}
        assert owned["main_description"].lines == (circuit["description"],)
        assert owned["main_way_assignment"].lines == ("NEEDS INPUT",)
        for phase in ("A", "B", "C"):
            value = owned["main_phase_" + phase]
            assert float(value.lines[0]) == circuit["phase_columns"][phase]
            assert value.alignment == "center" and value.numeric
    assert payload == before


@pytest.mark.parametrize("phase_count", [1, 3])
def test_panel_summary_follows_actual_body_without_unexplained_void(phase_count: int) -> None:
    source = _input_with_electrical([
        {"name": "Kitchen outlets", "type": "outlet", "power_w": 2400, "wire_mm2": 2.5, "mcb_a": 16},
    ], service_type="1ph-220v" if phase_count == 1 else "3ph-400/230v")
    _, panel = build_electrical_models(source)
    main = build_panel_presentation(panel.to_payload(), "Test house").pages[0]
    body = [cell for cell in main.cells if cell.circuit_id and cell.field.startswith("main_")]
    assert body, "E-602 cannot have a populated model and an empty circuit body"
    body_bottom = min(cell.top - cell.height for cell in body)
    summary = [cell for cell in main.cells if cell.field.startswith(("phase_", "classification_")) or cell.field == "feeder"]
    assert 0 <= body_bottom - max(cell.top for cell in summary) <= 2.01


@pytest.mark.parametrize("tamper", ["blank_body", "delete_circuit", "wrong_phase"])
def test_unknown_way_panel_oracle_rejects_actual_main_body_mutations(tamper: str) -> None:
    _, panel = build_electrical_models(_panel_input())
    payload = panel.to_payload()
    document = _render_panel_document(payload)
    assert check_rendered_panel_source(document, payload) == []
    changed = 0
    for entity in list(document.modelspace().query("MTEXT")):
        tags = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000 and "=" in tag.value)
        field, cid = tags.get("schedule_field", ""), tags.get("circuit_id", "")
        if not cid or not field.startswith("main_"):
            continue
        if tamper == "blank_body" or tamper == "delete_circuit" and cid == "C-01":
            document.modelspace().delete_entity(entity)
            changed += 1
        elif tamper == "wrong_phase" and cid == "C-01" and field == "main_phase_A":
            entity.text = "9999"
            changed += 1
    assert changed, "Mutation must change visible main-table entities, not detail/metadata"
    errors = check_rendered_panel_source(document, payload)
    assert any("C-01/main_" in error for error in errors), errors


def test_partial_three_phase_way_map_does_not_omit_unassigned_circuits() -> None:
    source = _panel_input()
    basis = _explicit_panel_basis()
    del basis["way_layout"]["circuit_slots"]["C-02"]
    source.calc_results["electrical"]["panel_basis"] = basis
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    mains = [page for page in build_panel_presentation(payload, "Test house").pages if page.kind == "main"]
    cells = {(cell.circuit_id, cell.field): cell for page in mains for cell in page.cells if cell.circuit_id}
    assert cells["C-01", "main_way_assignment"].lines == ("2, 4, 6",)
    assert cells["C-02", "main_way_assignment"].lines == ("NEEDS INPUT",)
    assert check_rendered_panel_source(_render_panel_document(payload), payload) == []


def test_unknown_way_dense_register_paginates_all_loads_with_continuation() -> None:
    source = _input_with_electrical([
        {"name": f"Kitchen convenience receptacles number {index} with maintenance access",
         "type": "outlet", "power_w": 100, "wire_mm2": 2.5, "mcb_a": 16}
        for index in range(35)
    ], service_type="3ph-400/230v")
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    mains = [page for page in build_panel_presentation(payload, "Test house").pages if page.kind == "main"]
    assert len(mains) > 1
    assert [cell.circuit_id for page in mains for cell in page.cells if cell.field == "main_circuit_id"] == [c.circuit_id for c in panel.circuits]
    assert all(any(cell.field == "continuation_note" for cell in page.cells) for page in mains[:-1])
    assert not any(cell.field == "connected_load_va" for page in mains[:-1] for cell in page.cells)
    assert check_rendered_panel_source(_render_panel_document(payload), payload) == []


def test_three_phase_register_balances_final_page_instead_of_orphaning_one_load() -> None:
    source = _input_with_electrical([
        {"name": f"Receptacles {index}", "type": "outlet", "power_w": 100, "wire_mm2": 2.5, "mcb_a": 16}
        for index in range(21)
    ], service_type="3ph-400/230v")
    _, panel = build_electrical_models(source)
    mains = [page for page in build_panel_presentation(panel.to_payload(), "Test house").pages if page.kind == "main"]
    assert len(mains) == 2
    counts = [sum(cell.field == "main_circuit_id" for cell in page.cells) for page in mains]
    assert sum(counts) == 21 and min(counts) >= 5, counts


def test_panel_oracle_detects_actual_summary_void_even_with_matching_tags() -> None:
    _, panel = build_electrical_models(_panel_input())
    payload = panel.to_payload()
    document = _render_panel_document(payload)
    assert check_rendered_panel_source(document, payload) == []
    for entity in document.modelspace():
        if not entity.has_xdata("SCAFFOLD"):
            continue
        tags = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000 and "=" in tag.value)
        field = tags.get("schedule_field", "")
        if tags.get("cad_sheet_id") == "E-602" and field.startswith(("phase_", "classification_", "demand_classification_")):
            entity.translate(0, -2000, 0)
    assert any("CAD_PANEL_BODY_GAP: E-602" in error for error in check_rendered_panel_source(document, payload))


@pytest.mark.asyncio
@pytest.mark.parametrize("tamper", ["delete_row", "wrong_phase", "off_center"])
async def test_unknown_way_workbook_main_register_rejects_visible_mutations(tamper: str) -> None:
    source = _panel_input()
    source.spec_id = uuid.uuid4()
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    assert check_workbook_panel_source(book, payload) == []
    changed = 0
    for page in result.metadata["panel_presentation"]["pages"]:
        if page["kind"] != "main":
            continue
        for record in page["cells"]:
            if record["circuit_id"] != "C-01" or not record["field"].startswith("main_"):
                continue
            target = book[page["sheet_name"]][record["address"]]
            if tamper == "delete_row":
                target.value = None
                changed += 1
            elif record["field"] == "main_phase_A":
                if tamper == "wrong_phase":
                    target.value = 9999
                else:
                    target.alignment = openpyxl.styles.Alignment(horizontal="left", vertical="center")
                changed += 1
    assert changed
    assert check_workbook_panel_source(book, payload)


def test_panel_pagination_preserves_every_long_named_circuit_without_shrinking() -> None:
    source = _input_with_electrical([
        {"name": f"Kitchen convenience receptacles number {i} with maintenance access",
         "type": "outlet", "power_w": 100, "wire_mm2": 2.5, "mcb_a": 16}
        for i in range(35)
    ])
    _, panel = build_electrical_models(source)
    result = build_panel_presentation(panel.to_payload(), "Test house")
    mains = [page for page in result.pages if page.kind == "main"]
    assert len(mains) > 1
    ids = [cell.circuit_id for page in mains for cell in page.cells if cell.field == "main_circuit_id"]
    assert ids == [circuit.circuit_id for circuit in panel.circuits]
    assert all(cell.text_height >= 2.5 for page in result.pages for cell in page.cells)


def _render_panel_document(payload: dict) -> ezdxf.document.Drawing:
    presentation = build_panel_presentation(payload, "Test house")
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    for page in presentation.pages:
        sheet = CadSheetContract(page.sheet_id, page.sheet_id, page.title,
                                 "panel_load_schedule" if page.kind == "main" else "panel_protective_detail",
                                 None, (), "needs_engineer_input", "NTS")
        _draw_panel_page(document, document.modelspace(), sheet, presentation, page)
    return document


@pytest.mark.parametrize("phase_count", [1, 3])
def test_panel_numeric_entities_are_centred_in_actual_logical_grid(phase_count: int) -> None:
    source = _panel_input() if phase_count == 3 else _input_with_electrical([
        {"name": "Kitchen convenience receptacles beside the northern staircase",
         "type": "outlet", "power_w": 2400.12, "wire_mm2": 2.5, "mcb_a": 16},
    ])
    if phase_count == 3:
        source.calc_results["electrical"]["panel_basis"] = _explicit_panel_basis()
    before = deepcopy(source.calc_results)
    _, panel = build_electrical_models(source)
    document = _render_panel_document(panel.to_payload())
    tested = 0
    for entity in document.modelspace().query("MTEXT"):
        data = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                    if tag.code == 1000 and "=" in tag.value)
        field = data["schedule_field"]
        numeric = field in {"main_poles", "main_breaker_a", "main_ic_ka", "main_conduit_size_mm", "main_load_va"}
        numeric |= field.startswith("main_slot_") and field not in {"main_slot_0", "main_slot_13"}
        numeric |= field.startswith("phase_") and not field.endswith("_label")
        if not numeric or not entity.plain_text().strip():
            continue
        matching = []
        for border in document.modelspace().query("LWPOLYLINE"):
            tags = dict(tag.value.split("=", 1) for tag in border.get_xdata("SCAFFOLD")
                        if tag.code == 1000 and "=" in tag.value)
            if (tags.get("cad_sheet_id"), tags.get("schedule_field"), tags.get("circuit_id", "")) != (
                    data["cad_sheet_id"], field, data.get("circuit_id", "")):
                continue
            points = list(border.get_points("xy"))
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            if min(ys) <= entity.dxf.insert.y <= max(ys):
                matching.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2))
        assert len(matching) == 1, (field, matching)
        assert entity.dxf.attachment_point == 5, field
        assert "\\pxqc;" in entity.text, field
        assert abs(entity.dxf.insert.x - matching[0][0]) <= 50, field
        assert abs(entity.dxf.insert.y - matching[0][1]) <= 50, field
        assert entity.plain_text().count("\n") == 0, field
        tested += 1
    assert tested >= 5
    assert source.calc_results == before


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_panel_workbook_numeric_cells_and_support_are_centred(phase_count: int) -> None:
    source = _panel_input() if phase_count == 3 else _input_with_electrical([
        {"name": "Kitchen convenience receptacles beside the northern staircase",
         "type": "outlet", "power_w": 2400.12, "wire_mm2": 2.5, "mcb_a": 16},
    ])
    if phase_count == 3:
        source.calc_results["electrical"]["panel_basis"] = _explicit_panel_basis()
    source.spec_id = uuid.uuid4()
    before = deepcopy(source.calc_results)
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    tested = 0
    for page in result.metadata["panel_presentation"]["pages"]:
        for record in page["cells"]:
            cell = book[page["sheet_name"]][record["address"]]
            field = record["field"]
            numeric = field in {"main_poles", "main_breaker_a", "main_ic_ka", "main_conduit_size_mm", "main_load_va",
                                "connected_load_va", "demand_load_va", "main_current_a", "main_breaker_a"}
            numeric |= field.startswith("main_slot_") and field not in {"main_slot_0", "main_slot_13"}
            numeric |= field.startswith("phase_") and not field.endswith("_label")
            if numeric and cell.value is not None and str(cell.value).strip():
                assert cell.alignment.horizontal == "center", field
                assert cell.alignment.vertical == "center", field
                assert not cell.alignment.wrap_text, field
                if isinstance(cell.value, (int, float)):
                    display = f"{cell.value:.2f}".rstrip("0").rstrip(".")
                    decimals = len(display.partition(".")[2])
                    expected = "0" + ("." + "0" * decimals if decimals else "")
                    if field == "main_conduit_size_mm":
                        expected += '" mm"'
                    elif not record["circuit_id"] and field in {"main_current_a", "main_breaker_a"}:
                        expected += '" A"'
                    assert cell.number_format == expected + "_ ", (field, cell.value, cell.number_format)
                else:
                    assert "," not in cell.number_format, (field, cell.number_format)
                tested += 1
    for row in book["PER-ROOM-LOAD"].iter_rows(min_row=4):
        for cell in row:
            if isinstance(cell.value, (int, float)) or cell.data_type == "f":
                assert cell.alignment.horizontal == cell.alignment.vertical == "center", cell.coordinate
    assert tested >= 5
    assert source.calc_results == before


@pytest.mark.parametrize("tamper", ["load", "breaker", "wire", "detail_removed", "basis", "phase"])
def test_panel_visible_source_oracle_rejects_edited_entities(tamper: str) -> None:
    source = _input_with_electrical([
        {"name": "Kitchen outlets", "type": "outlet", "power_w": 2400, "wire_mm2": 2.5, "mcb_a": 16},
    ])
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    document = _render_panel_document(payload)
    assert check_rendered_panel_source(document, payload) == []
    entities = {}
    for entity in document.modelspace().query("MTEXT"):
        data = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000 and "=" in tag.value)
        entities[data["schedule_field"]] = entity
    if tamper == "load":
        entities["main_load_va"].text = "9999"
    elif tamper == "breaker":
        entities["main_breaker_a"].text = "99"
    elif tamper == "wire":
        entities["main_wire_label"].text = "2x10 mm2"
    elif tamper == "detail_removed":
        document.modelspace().delete_entity(entities["protective_detail"])
    elif tamper == "basis":
        entities["header_bus_rating_a"].text = "100 A [engineer_verified]"
    else:
        entities["protective_detail"].text = entities["protective_detail"].text.replace(
            f"Phase {payload['circuits'][0]['phase']}", "Phase WRONG")
    assert check_rendered_panel_source(document, payload)


@pytest.mark.parametrize("tamper", ["left", "top", "attachment", "paragraph", "merged_top", "grid_removed", "downgrade_recipe"])
def test_panel_alignment_oracle_rejects_geometry_not_just_zone_tags(tamper: str) -> None:
    source = _panel_input()
    source.calc_results["electrical"]["panel_basis"] = _explicit_panel_basis()
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    document = _render_panel_document(payload)
    assert check_rendered_panel_source(document, payload) == []
    field = "main_slot_12" if tamper == "merged_top" else "main_slot_5"
    target = None
    for entity in document.modelspace().query("MTEXT"):
        tags = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                    if tag.code == 1000 and "=" in tag.value)
        if tags.get("schedule_field") == field and tags.get("circuit_id") == "C-01":
            target = entity
            break
    assert target is not None
    original_tags = tuple(target.get_xdata("SCAFFOLD"))
    if tamper == "downgrade_recipe":
        for entity in document.modelspace():
            if entity.has_xdata("SCAFFOLD"):
                entity.set_xdata("SCAFFOLD", [(tag.code, str(tag.value).replace("SCAFFOLD-PANEL-A3/2", "SCAFFOLD-PANEL-A3/1"))
                                             for tag in entity.get_xdata("SCAFFOLD")])
        target.dxf.insert = target.dxf.insert + (-100, 0, 0)
    elif tamper == "left":
        target.dxf.insert = target.dxf.insert + (-100, 0, 0)
    elif tamper in {"top", "merged_top"}:
        target.dxf.insert = target.dxf.insert + (0, 150, 0)
    elif tamper == "attachment":
        target.dxf.attachment_point = 1
    elif tamper == "paragraph":
        target.text = target.text.replace(r"\pxqc;", r"\pxql;")
    else:
        for entity in list(document.modelspace().query("LWPOLYLINE")):
            tags = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                        if tag.code == 1000 and "=" in tag.value)
            if tags.get("schedule_field") == field and tags.get("circuit_id") == "C-01":
                document.modelspace().delete_entity(entity)
                break
    if tamper != "downgrade_recipe":
        assert tuple(target.get_xdata("SCAFFOLD")) == original_tags
    code = "CAD_CELL_GRID_INVALID" if tamper == "grid_removed" else "CAD_CELL_ALIGNMENT"
    assert any(code in error and field in error and "C-01" in error
               for error in check_rendered_panel_source(document, payload))


def test_panel_actual_mtext_measurement_detects_the_native_row_overflow_regression() -> None:
    _, panel = build_electrical_models(_panel_input())
    document = _render_panel_document(panel.to_payload())
    for entity in document.modelspace().query("MTEXT"):
        data = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000 and "=" in tag.value)
        assert not _text_exceeds_declared_zone(entity, data)
        if data["schedule_field"] == "protective_detail":
            # Reproduce the first native probe's too-short row without calling
            # the presentation builder to decide whether the entity fits.
            data["text_zone_height_mm"] = "2175"
            assert _text_exceeds_declared_zone(entity, data)


def test_panel_visible_source_oracle_checks_three_phase_physical_poles() -> None:
    source = _panel_input()
    source.calc_results["electrical"]["panel_basis"] = _explicit_panel_basis()
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    document = _render_panel_document(payload)
    assert check_rendered_panel_source(document, payload) == []
    for entity in document.modelspace().query("MTEXT"):
        data = dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000 and "=" in tag.value)
        if data.get("circuit_id") == "C-01" and data.get("schedule_field") == "main_slot_5":
            entity.text = "9000"
            break
    else:
        pytest.fail("Three-phase source cell was not drawn")
    assert check_rendered_panel_source(document, payload)


def test_large_three_phase_panel_paginates_without_splitting_device_groups() -> None:
    source = _input_with_electrical([
        {"name": f"Three phase appliance {index}", "phase": "3ph", "type": "air_conditioner",
         "power_w": 9000, "wire_mm2": 4, "mcb_a": 20} for index in range(8)
    ], service_type="3ph-400/230v")
    source.calc_results["electrical"]["main_breaker_a"] = 100
    basis = _explicit_panel_basis()
    basis["usable_ways"], basis["module_capacity"] = 48, 72
    basis["way_layout"]["ways"] = [
        {"slot": slot, "row": (slot + 1) // 2, "side": "odd" if slot % 2 else "even",
         "phase": ("A", "B", "C")[((slot + 1) // 2 - 1) % 3]} for slot in range(1, 49)
    ]
    basis["way_layout"]["circuit_slots"] = {f"C-{index + 1:02d}": [index * 6 + 2, index * 6 + 4, index * 6 + 6]
                                              for index in range(8)}
    source.calc_results["electrical"]["panel_basis"] = basis
    _, panel = build_electrical_models(source)
    payload = panel.to_payload()
    mains = [page for page in build_panel_presentation(payload, "Test house").pages if page.kind == "main"]
    assert len(mains) > 1
    for circuit in panel.circuits:
        owners = [page.sheet_id for page in mains if any(cell.circuit_id == circuit.circuit_id for cell in page.cells)]
        assert len(owners) == 1
    assert check_rendered_panel_source(_render_panel_document(payload), payload) == []


def test_panel_basis_does_not_invent_bus_capacity_or_verified_positions() -> None:
    topology, panel = build_electrical_models(_panel_input())
    assert panel.panel_basis == topology.panel_basis
    for name in ("bus_rating_a", "usable_ways", "module_capacity"):
        assert panel.panel_basis[name]["value"] is None
        assert panel.panel_basis[name]["source_status"] == "needs_data"
    assert panel.panel_layout["circuit_slots"] == {}
    assert panel.panel_layout["unplaced_circuit_ids"] == ["C-01", "C-02"]
    assert panel.panel_layout["source_status"] == "needs_data"
    payload = panel.to_payload()
    content = json.dumps(payload).encode()
    manifest = {"panel_schedule": {"proof": "panel.json", "sha256": sha256(content).hexdigest(),
                                   "model_hash": payload["model_hash"], "circuit_count": len(panel.circuits)}}
    accepted, checks, errors = check_panel_schedule_proof(manifest, {"panel.json": content}, topology.to_payload())
    assert accepted == payload and not errors and all(check["pass"] for check in checks)
    for mutation in ("bytes", "rehashed_bus", "count", "missing_registry", "json_list"):
        changed_manifest, changed_payload = deepcopy(manifest), deepcopy(payload)
        changed_content = content
        if mutation == "bytes":
            changed_content += b" "
        elif mutation == "rehashed_bus":
            changed_payload["panel_basis"]["bus_rating_a"]["value"] = 999
            hash_fields = {key: value for key, value in changed_payload.items() if key not in {"model_hash", "counts"}}
            changed_payload["model_hash"] = sha256(json.dumps(hash_fields, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
            changed_content = json.dumps(changed_payload).encode()
            changed_manifest["panel_schedule"].update(sha256=sha256(changed_content).hexdigest(), model_hash=changed_payload["model_hash"])
        elif mutation == "count":
            changed_manifest["panel_schedule"]["circuit_count"] = 123
        elif mutation == "missing_registry":
            changed_manifest.pop("panel_schedule")
        else:
            changed_content = b"[]"
            changed_manifest["panel_schedule"]["sha256"] = sha256(changed_content).hexdigest()
        accepted, checks, errors = check_panel_schedule_proof(changed_manifest, {"panel.json": changed_content}, topology.to_payload())
        assert accepted is None and errors and any(not check["pass"] for check in checks), mutation


def test_panel_basis_resolves_fields_individually_and_keeps_explicit_null() -> None:
    source = _panel_input()
    source.mep_design_basis = {"electrical": {"panel_basis": _explicit_panel_basis()}}
    source.calc_results["electrical"]["panel_basis"] = {"bus_rating_a": None}
    topology, panel = build_electrical_models(source)
    assert panel.panel_basis["bus_rating_a"]["value"] is None
    assert panel.panel_basis["usable_ways"]["value"] == 6
    assert panel.panel_basis["main_ic_ka"]["value"] == panel.main_ic_ka == 15
    assert panel.panel_location == "Utility room"
    assert panel.panel_layout["circuit_slots"] == {"C-01": [2, 4, 6], "C-02": [1]}
    assert panel.panel_layout["unplaced_circuit_ids"] == []
    assert panel.panel_layout == topology.panel_layout
    assert panel.panel_basis["bus_rating_a"]["source_ref"]["source_path"] == "calc_results.electrical.panel_basis.bus_rating_a"
    assert panel.panel_basis["usable_ways"]["source_ref"]["source_id"] == "PANEL-INPUT-1"


@pytest.mark.parametrize("mutation", ["duplicate", "wrong_phase", "unknown_circuit", "split_side", "missing_pole", "nan_bus", "unsupported_layout"])
def test_panel_basis_rejects_invalid_source_way_map(mutation: str) -> None:
    source = _panel_input()
    basis = _explicit_panel_basis()
    layout = basis["way_layout"]
    if mutation == "duplicate":
        layout["circuit_slots"]["C-02"] = [2]
    elif mutation == "wrong_phase":
        layout["circuit_slots"]["C-02"] = [3]
    elif mutation == "unknown_circuit":
        layout["circuit_slots"]["C-99"] = [1]
    elif mutation == "split_side":
        layout["circuit_slots"]["C-01"] = [2, 3, 6]
    elif mutation == "missing_pole":
        layout["circuit_slots"]["C-01"] = [2, 4]
    elif mutation == "nan_bus":
        basis["bus_rating_a"] = float("nan")
    else:
        layout["layout_kind"] = "unknown_factory_board"
    source.calc_results["electrical"]["panel_basis"] = basis
    with pytest.raises(ElectricalModelError, match="Panel"):
        build_electrical_models(source)


@pytest.mark.parametrize("phase_count,poles", [(1, 2), (3, 4)])
def test_panel_neutral_pole_occupies_a_way_without_adding_phase_load(phase_count: int, poles: int) -> None:
    source = _panel_input() if phase_count == 3 else _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    source.calc_results["electrical"]["circuits"][0]["poles"] = poles
    _, before = build_electrical_models(source)
    assert before.circuits[0].poles == poles
    basis = _explicit_panel_basis()
    if phase_count == 3:
        basis["usable_ways"] = 8
        basis["way_layout"]["ways"].extend([
            {"slot": 7, "row": 4, "side": "odd", "phase": "N"},
            {"slot": 8, "row": 4, "side": "even", "phase": "N"},
        ])
        basis["way_layout"]["circuit_slots"]["C-01"] = [2, 4, 6, 8]
    else:
        basis["usable_ways"] = 4
        basis["way_layout"]["ways"] = [
            {"slot": 1, "row": 1, "side": "odd", "phase": "L1"},
            {"slot": 2, "row": 1, "side": "even", "phase": "L1"},
            {"slot": 3, "row": 2, "side": "odd", "phase": "N"},
            {"slot": 4, "row": 2, "side": "even", "phase": "N"},
        ]
        basis["way_layout"]["circuit_slots"] = {"C-01": [1, 3]}
    source.calc_results["electrical"]["panel_basis"] = basis
    _, after = build_electrical_models(source)
    assert after.circuits[0].poles == poles
    assert before.phase_totals_va == after.phase_totals_va
    assert before.phase_demand_totals_va == after.phase_demand_totals_va
    assert sum(after.circuits[0].phase_columns.values()) == after.circuits[0].load_va
    assert "N" not in after.phase_totals_va
    assert after.panel_layout["unplaced_circuit_ids"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_panel_workbook_does_not_print_unsourced_bus_main_or_spares(phase_count: int) -> None:
    source = _panel_input() if phase_count == 3 else _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    source.spec_id = uuid.uuid4()
    if phase_count == 1:
        source.calc_results["electrical"]["circuits"][0].update({"conduit_size_mm": 25, "conduit_type": "EMT"})
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    workbook = openpyxl.load_workbook(io.BytesIO(result.content))
    sheet = workbook["LOAD-SCHEDULE"]
    assert str(sheet.page_setup.paperSize) == str(sheet.PAPERSIZE_A3)
    values = [cell.value for row in sheet.iter_rows() for cell in row if cell.value is not None]
    assert "SPARE" not in values
    header = " ".join(str(cell.value or "") for row in sheet.iter_rows() for cell in row)
    assert "MCCB" not in header
    assert "10 CKT" not in header and "12 CKT" not in header
    assert " ".join(panel_workbook_cells(workbook, "header_bus_rating_a")[0].split()) == "รอวิศวกรระบุ"
    assert "รอวิศวกรระบุ" in " ".join(panel_workbook_cells(workbook, "header_capacity")[0].split())
    _, model = build_electrical_models(source)
    assert check_workbook_panel_source(workbook, model.to_payload()) == []
    if phase_count == 1:
        assert panel_workbook_cells(workbook, "main_conduit_size_mm", "C-01") == [25]
        assert panel_workbook_cells(workbook, "main_conduit_type", "C-01") == ["EMT"]
        assert _conduit_type("16 mm PVC") == "PVC"
        assert _conduit_type("20 RSC") == "RSC"
        assert _conduit_type("20 mm") == "NEEDS_DATA"
        assert _conduit_type("") == "NEEDS_DATA"
    compliance = workbook["COMPLIANCE"]
    source_checks = {row[0]: row[1] for row in compliance.iter_rows(min_row=4, values_only=True)}
    assert source_checks["Panel basis and physical way mapping"] == "ข้อมูลไม่ครบ"
    assert workbook["metadata"].sheet_state == "hidden"
    raw = {row[0]: row[1] for row in workbook["metadata"].values}
    assert json.loads(raw["load_check_results"])[0]["result"] == "NEEDS_DATA"
    assert json.loads(raw["panel_basis"])["bus_rating_a"]["value"] is None
    balance = json.loads(raw["load_check_results"])[-1]
    assert balance["rule"] == "Three-phase demand balance"
    if phase_count == 1:
        assert balance["result"] == "N/A"
        assert balance["measured"] is None
        assert [compliance[k].value for k in ("B9", "C9", "D9")] == ["ไม่เกี่ยวข้อง", "—", "—"]
    else:
        totals = list(model.phase_demand_totals_va.values())
        mean = sum(totals) / 3
        expected = (max(totals) - min(totals)) * 100 / mean if mean else 0.0
        assert compliance["C9"].value == pytest.approx(expected)
        assert compliance["D9"].value == "<= 15%"
        assert compliance["B9"].value == balance["result"] == ("PASS" if expected <= 15.0 else "FAIL")
    assert "พิกัดบัส" in compliance["E4"].value
    assert "ผังช่อง" in compliance["E4"].value
    for page in workbook:
        if page.sheet_state != "visible":
            continue
        for row in page.values:
            for value in row:
                if isinstance(value, str):
                    assert not any(key in value for key in (
                        "NEEDS", "NEED INPUT", "profile_default", "needs_data", "derived_preliminary",
                        "bus_rating_a", "physical_way_map", "main_breaker_poles", "schneider-eig-",
                        "SCAFFOLD-PANEL-", "TRACE: metadata",
                    )), (page.title, value)
    assert "รอวิศวกรระบุ" in header
    assert "ห้ามใช้ก่อสร้าง" in header
    for circuit in model.circuits:
        trace = json.loads(raw[f"voltage_drop_source:{circuit.circuit_id}"])
        assert trace["formula"] == circuit.voltage_drop_formula_profile
        assert trace["ampacity"] == circuit.wire_ampacity_status
    assert compliance["E9"].value == " · ".join(
        f"{phase} {va} VA" for phase, va in model.phase_demand_totals_va.items()
    )
    bus = next(cell for row in sheet for cell in row if cell.value == "รอวิศวกรระบุ")
    bus.value = "ยืนยันแล้ว"
    assert any("bus_rating_a" in err for err in check_workbook_panel_source(workbook, model.to_payload()))
    assert result.metadata["panel_layout"]["unplaced_circuit_ids"] == result.metadata["circuit_ids"]


@pytest.mark.asyncio
async def test_panel_workbook_header_uses_independent_bus_rating_and_main_device() -> None:
    source = _panel_input()
    source.spec_id = uuid.uuid4()
    source.calc_results["electrical"]["panel_basis"] = _explicit_panel_basis()
    source.calc_results["electrical"]["service_equipment"] = {
        "main_breaker_type": "MCB", "main_breaker_poles": 3,
        "field_sources": {name: {"source_status": "explicit_design_input"}
                          for name in ("main_breaker_type", "main_breaker_poles")},
    }
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    workbook = openpyxl.load_workbook(io.BytesIO(result.content))
    sheet = workbook["LOAD-SCHEDULE"]
    header = " ".join(str(cell.value or "") for row in sheet.iter_rows() for cell in row)
    assert "100 A" in header and "MCB / 3P / 63 A" in header
    capacity = " ".join(panel_workbook_cells(workbook, "header_capacity")[0].split())
    assert "6 ways [ตามแบบ] / 8 modules [ตามแบบ]" in capacity
    _, model = build_electrical_models(source)
    assert check_workbook_panel_source(workbook, model.to_payload()) == []
    assert "MCCB" not in header
    assert result.metadata["panel_basis"]["bus_rating_a"]["value"] == 100
    checks = {
        row[0]: row[1] for row in workbook["COMPLIANCE"].iter_rows(min_row=4, values_only=True)
    }
    assert checks["Panel basis and physical way mapping"] == "PASS"
    for field, value in (("bus_rating_a", 10), ("module_capacity", 1)):
        incompatible = deepcopy(source)
        incompatible.calc_results["electrical"]["panel_basis"][field] = value
        bad = await ScheduleGenerator("LOAD-SCHEDULE").generate(incompatible)
        bad_book = openpyxl.load_workbook(io.BytesIO(bad.content))
        bad_checks = {
            row[0]: row[1] for row in bad_book["COMPLIANCE"].iter_rows(min_row=4, values_only=True)
        }
        assert bad_checks["Panel basis and physical way mapping"] == "FAIL", field


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_workbook_and_cad_share_source_pages_with_full_details(phase_count: int) -> None:
    source = _panel_input() if phase_count == 3 else _input_with_electrical([
        {"name": "Kitchen receptacles beside the entrance", "type": "outlet", "power_w": 2400.1234,
         "wire_mm2": 2.5, "mcb_a": 16, "conduit_size_mm": 25, "conduit_type": "EMT"},
    ])
    source.spec_id = uuid.uuid4()
    if phase_count == 3:
        source.calc_results["electrical"]["panel_basis"] = _explicit_panel_basis()
    _, model = build_electrical_models(source)
    payload = model.to_payload()
    expected = build_panel_presentation(payload, source.project_name)
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    index = result.metadata["panel_presentation"]
    assert index["source_model_hash"] == payload["model_hash"]
    assert [page["sheet_id"] for page in index["pages"]] == [page.sheet_id for page in expected.pages]
    assert check_workbook_panel_source(book, payload) == []
    for page, source_page in zip(index["pages"], expected.pages, strict=True):
        sheet = book[page["sheet_name"]]
        assert book._fonts[0].name == "Courier New"
        assert book._fonts[0].sz == 10
        # Read the serialized tracks independently of the writer's quantizer.
        physical_width_mm = sum(dimension.width * 6 for dimension in sheet.column_dimensions.values()) * 25.4 / 72
        assert abs(physical_width_mm - 398) <= 0.25
        assert sheet.page_margins.left == pytest.approx(11 / 25.4)
        assert sheet.page_margins.right == pytest.approx(10.75 / 25.4)
        assert sheet.page_setup.scale == 100
        assert not sheet.sheet_properties.pageSetUpPr.fitToPage
        assert all(not sheet[record["address"]].alignment.shrink_to_fit for record in page["cells"])
        assert all(sheet[record["address"]].font.sz >= 10 for record in page["cells"])
        merged_ranges = {str(area) for area in sheet.merged_cells.ranges}

        def column_mm(column: int) -> float:
            return sheet.column_dimensions[openpyxl.utils.get_column_letter(column)].width * 6 * 25.4 / 72

        def row_mm(row: int) -> float:
            return sheet.row_dimensions[row].height / 1.2 * 25.4 / 72

        for record, cell in zip(page["cells"], source_page.cells, strict=True):
            assert sheet[record["address"]].font.name == "Arial"
            assert record["range"] in merged_ranges
            left, top, right, bottom = openpyxl.utils.cell.range_boundaries(record["range"])
            # Full logical borders, not the text's former one-mm inset box.
            x = 11 + sum(column_mm(column) for column in range(1, left))
            y = 11 + sum(row_mm(row) for row in range(1, top))
            width = sum(column_mm(column) for column in range(left, right + 1))
            height = sum(row_mm(row) for row in range(top, bottom + 1))
            assert (x, y, width, height) == pytest.approx(
                (cell.x, 297 - cell.top, cell.width, cell.height), abs=0.25
            ), (page["sheet_id"], record["field"], record["range"])
    # Unrounded source remains in the calculation sheet, not reconstructed from display text.
    assert book["PER-ROOM-LOAD"]["E4"].value == payload["circuits"][0]["load_va"]
    # The deployed file-open consumer must read the current cell layout, not
    # the former fixed row-7/column schedule, including continuation pages.
    oracle_path = Path(__file__).resolve().parents[4] / "scratch/post_test_oracles/__init__.py"
    live_oracle = runpy.run_path(str(oracle_path))
    read = live_oracle["_load_schedule_snapshot"]
    check_details = live_oracle["_logical_detail_errors"]
    visible = read(result.content)
    assert visible["main_row_ids"] == sorted(circuit["circuit_id"] for circuit in payload["circuits"])
    assert visible["logical_panel_source_errors"] == []
    assert check_details(visible) == []
    assert live_oracle["_logical_formula_errors"](visible) == []
    edited_formula = deepcopy(visible)
    edited_formula["logical_panel_summary_formulas"][0]["formula"] = "=SUM('PER-ROOM-LOAD'!F4:F4)"
    assert live_oracle["_logical_formula_errors"](edited_formula)
    assert visible["main_connected_by_id"] == pytest.approx(
        {circuit["circuit_id"]: circuit["load_va"] for circuit in payload["circuits"]}, abs=0.01,
    )
    # Rehashed, plausible detail edits must disagree with the actual calculation
    # cells even though the schema and device labels remain valid.
    detail_page = next(page for page in index["pages"] if page["kind"] == "detail")
    detail_record = next(record for record in detail_page["cells"] if record["field"] == "protective_detail")
    for field, pattern in (("current_a", r"current [0-9.]+ A"),
                           ("connected_va", r"Connected [0-9.]+ VA"),
                           ("demand_va", r"demand [0-9.]+ VA"),
                           ("wire_mm2", r"Wire [0-9]+x[0-9.]+"),
                           ("conduit_mm", r"conduit [0-9.]+ mm")):
        edited = openpyxl.load_workbook(io.BytesIO(result.content))
        target = edited[detail_page["sheet_name"]][detail_record["address"]]
        target.value = re.sub(pattern, lambda match: re.sub(r"[0-9.]+", "999", match[0]),
                              target.value, count=1)
        changed_detail = io.BytesIO()
        edited.save(changed_detail)
        edited.close()
        errors = check_details(read(changed_detail.getvalue()))
        assert any(field in error for error in errors), (field, errors)
    for page in index["pages"]:
        label = next((record for record in page["cells"]
                      if record["field"] in {"main_circuit_id", "main_slot_0", "main_slot_13"}
                      and record["circuit_id"]), None)
        if label:
            book[page["sheet_name"]][label["address"]] = "Wrong device C-99"
            break
    changed = io.BytesIO()
    book.save(changed)
    assert read(changed.getvalue())["logical_panel_source_errors"]


@pytest.mark.asyncio
@pytest.mark.parametrize("tamper", ["wrong_wire", "wrong_breaker", "wrong_formula_column", "wrong_bus", "drop_detail", "hide_detail", "shrink_print", "unindexed_content", "wrong_classification", "numeric_left", "numeric_top", "numeric_wrap", "support_left", "numeric_grouped", "numeric_precision", "numeric_unit", "numeric_padding_missing", "numeric_padding_excess", "adapter_downgrade", "metric_font"])
async def test_workbook_panel_oracle_rejects_actual_cell_and_print_tampering(tamper: str) -> None:
    source = _input_with_electrical([
        {"name": "Kitchen outlets", "type": "outlet", "power_w": 2400, "wire_mm2": 2.5, "mcb_a": 16},
    ])
    source.spec_id = uuid.uuid4()
    _, model = build_electrical_models(source)
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    index = result.metadata["panel_presentation"]
    main = index["pages"][0]
    detail = next(page for page in index["pages"] if page["kind"] == "detail")
    if tamper in {"drop_detail", "hide_detail"}:
        if tamper == "drop_detail":
            del book[detail["sheet_name"]]
        else:
            book[detail["sheet_name"]].sheet_state = "hidden"
    elif tamper == "shrink_print":
        book[main["sheet_name"]].page_setup.scale = 50
    elif tamper == "metric_font":
        book._fonts[0] = openpyxl.styles.Font(name="Arial", size=10)
    elif tamper == "unindexed_content":
        book[main["sheet_name"]].cell(book[main["sheet_name"]].max_row + 1, 1, "Fake circuit 999")
    elif tamper == "adapter_downgrade":
        for row in book["metadata"]:
            if row[0].value == "panel_presentation":
                changed = json.loads(row[1].value)
                changed["adapter_profile"] = "XLSX-ARIAL10-CALC26-A3/1"
                row[1].value = json.dumps(changed)
                break
    elif tamper in {"numeric_grouped", "numeric_precision", "numeric_unit", "numeric_padding_missing", "numeric_padding_excess"}:
        record = next(record for record in main["cells"] if record["field"] == "main_load_va")
        book[main["sheet_name"]][record["address"]].number_format = {
            "numeric_grouped": "#,##0_ ", "numeric_precision": "0.00_ ", "numeric_unit": '0" A"_ ',
            "numeric_padding_missing": "0", "numeric_padding_excess": "0_ _ ",
        }[tamper]
    elif tamper in {"numeric_left", "numeric_top", "numeric_wrap", "support_left"}:
        record = next(record for record in main["cells"] if record["field"] == "main_load_va")
        cell = book["PER-ROOM-LOAD"]["G4"] if tamper == "support_left" else book[main["sheet_name"]][record["address"]]
        cell.alignment = openpyxl.styles.Alignment(
            horizontal="left" if tamper in {"numeric_left", "support_left"} else "center",
            vertical="top" if tamper == "numeric_top" else "center", wrap_text=tamper == "numeric_wrap",
        )
    else:
        field = {"wrong_wire": "main_wire_label", "wrong_breaker": "main_breaker_a",
                 "wrong_formula_column": "connected_load_va", "wrong_bus": "header_bus_rating_a",
                 "wrong_classification": "classification_Receptacle"}[tamper]
        record = next(record for record in main["cells"] if record["field"] == field)
        cell = book[main["sheet_name"]][record["address"]]
        cell.value = {"wrong_wire": "2x1 mm² + G 1 mm²", "wrong_breaker": 6,
                      "wrong_formula_column": "=SUM('PER-ROOM-LOAD'!F4:F4)", "wrong_bus": "100 A",
                      "wrong_classification": "Receptacle: 9999 VA"}[tamper]
    errors = check_workbook_panel_source(book, model.to_payload())
    assert errors, tamper
    if tamper in {"numeric_grouped", "numeric_precision", "numeric_unit", "numeric_padding_missing", "numeric_padding_excess"}:
        assert any("CAD_NUMERIC_DISPLAY" in error and "main_load_va" in error for error in errors), errors
    if tamper == "metric_font":
        assert any("CAD_PRINT_METRIC" in error for error in errors), errors


@pytest.mark.asyncio
async def test_workbook_panel_phase_footer_tamper_is_not_hidden_by_correct_grand_total() -> None:
    source = _panel_input()
    source.spec_id = uuid.uuid4()
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    main = result.metadata["panel_presentation"]["pages"][0]
    record = next(record for record in main["cells"] if record["field"] == "phase_totals_va_A")
    book[main["sheet_name"]][record["address"]] = "99999"
    _, model = build_electrical_models(source)
    assert any("phase_totals_va_A" in error for error in check_workbook_panel_source(book, model.to_payload()))


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_support_schedule_prints_only_source_phases_and_human_rooms(phase_count: int) -> None:
    room_id = str(uuid.uuid4())
    source = _input_with_electrical([
        {"name": "Bedroom lighting", "type": "lighting", "power_w": 300,
         "wire_mm2": 1.5, "mcb_a": 10, "phase": "B", "room_ids": [room_id]},
    ], service_type="3ph-400v" if phase_count == 3 else "1ph-230v")
    source.spec_id = uuid.uuid4()
    source.rooms = [{"id": room_id, "name": "Bedroom beside the north staircase"}]
    _, model = build_electrical_models(source)
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    sheet = book["PER-ROOM-LOAD"]
    headers = [cell.value for cell in sheet[3]]
    cached = openpyxl.load_workbook(io.BytesIO(result.content), data_only=True)
    for page in book:
        for row in page:
            for cell in row:
                if cell.data_type == "f":
                    assert isinstance(cached[page.title][cell.coordinate].value, (float, int))
    assert cached["DEMAND-CALC"]["B6"].value == sheet["E4"].value
    assert cached["DEMAND-CALC"]["D6"].value == sheet["G4"].value
    assert cached["DEMAND-CALC"]["C4"].value == pytest.approx(sheet["G4"].value / sheet["E4"].value)
    assert sheet["C4"].value == source.rooms[0]["name"]
    assert room_id not in " ".join(str(cell.value) for row in sheet for cell in row)
    phases = ["L1"] if phase_count == 1 else ["A", "B", "C"]
    assert [h for h in headers if h and h.endswith(" Demand VA")] == [f"{p} Demand VA" for p in phases]
    allocations = {p: sheet.cell(4, headers.index(f"{p} Demand VA") + 1).value for p in phases}
    assert allocations == ({"L1": 240} if phase_count == 1 else {"A": 0, "B": 240, "C": 0})
    assert sum(allocations.values()) == sheet["G4"].value
    # These atomic words were split in real Excel PDFs, despite wrap=True.
    for heading, minimum_mm in (("Connected VA", 28), ("Load Classification", 31)):
        column = headers.index(heading) + 1
        width = sheet.column_dimensions[openpyxl.utils.get_column_letter(column)].width * 6 * 25.4 / 72
        assert width >= minimum_mm - 0.25, (heading, width)
    for name in ("PER-ROOM-LOAD", "DEMAND-CALC", "VD-DETAIL", "COMPLIANCE"):
        printed = book[name]
        assert f"{phase_count}-PHASE" in printed["A1"].value
        assert printed.page_setup.scale == 100
        assert str(printed.page_setup.paperSize) == str(printed.PAPERSIZE_A3)
        assert not printed.sheet_properties.pageSetUpPr.fitToPage
        assert all(cell.font.sz >= 12 for row in printed for cell in row if cell.value is not None)
        assert printed.row_dimensions[4].height >= 24
    assert check_workbook_panel_source(book, model.to_payload()) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("tamper", ["phase_header", "phase_value", "font", "fit", "duplicate_template"])
async def test_panel_oracle_rejects_unreadable_or_wrong_phase_support(tamper: str) -> None:
    source = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 300, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    source.spec_id = uuid.uuid4()
    _, model = build_electrical_models(source)
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    sheet = book["PER-ROOM-LOAD"]
    if tamper == "phase_header":
        sheet["M3"] = "A Demand VA"
    elif tamper == "phase_value":
        sheet["M4"] = 0
    elif tamper == "font":
        sheet["G4"].font = openpyxl.styles.Font(name="Arial", size=5)
    elif tamper == "fit":
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
    else:
        book.copy_worksheet(book["LOAD-SCHEDULE"]).title = "OTHER-PHASE"
    assert check_workbook_panel_source(book, model.to_payload()), tamper


def test_refuses_sld_and_load_schedule_without_circuit_source() -> None:
    gen_input = _input_with_electrical([])

    with pytest.raises(ElectricalModelError, match="require electrical circuits"):
        build_electrical_models(gen_input)


def test_calculator_circuit_evidence_is_not_overwritten_by_normalized_ledger() -> None:
    gen_input = _input_with_electrical(
        [
            {
                "circuit_id": "C-01",
                "name": "Kitchen outlets",
                "type": "outlet",
                "power_w": 2280,
                "connected_load_va": 2400,
                "current_a": 10.43,
                "wire_mm2": 4.0,
                "mcb_a": 20,
                "conduit_size_mm": 25,
                "voltage_drop_pct": 1.234,
                "voltage_drop_limit_pct": 3.0,
                "voltage_drop_formula_profile": "IEC-60364-5-52@project/1",
                "power_factor": 0.95,
                "conductor_temperature_c": 35.0,
                "reactance_ohm_per_km": 0.08,
                "source_status": "calculated",
                "source_ref": {
                    "source_table": "bim.calc_results",
                    "formula_id": "electrical.branch-circuit/1",
                },
            }
        ]
    )
    gen_input.calc_results["electrical"]["total_demand_va"] = 1920
    gen_input.house_ledger = {
        "electrical": {
            "panel_id": "LP-1",
            "circuits": [
                {
                    "circuit_id": "C-01",
                    "load_va": 2400,
                    "wire": 2.5,
                    "conduit_size_mm": 20,
                    "source_ref": {
                        "source_id": "C-01",
                        "source_field": "electrical.circuits",
                    },
                }
            ],
        }
    }

    topology, schedule = build_electrical_models(gen_input)

    circuit = topology.circuits[0]
    assert circuit.wire_size_mm2 == 4.0
    assert circuit.conduit_size_mm == 25.0
    assert circuit.voltage_drop_pct == 1.234
    assert circuit.voltage_drop_formula_profile == "IEC-60364-5-52@project/1"
    assert circuit.source_ref["formula_id"] == "electrical.branch-circuit/1"
    assert circuit.source_ref["source_id"] == "C-01"
    assert schedule.circuits == topology.circuits


def test_refuses_source_main_current_that_conflicts_with_phase_demand() -> None:
    gen_input = _input_with_electrical(
        [
            {
                "name": "Main AC",
                "type": "air_conditioner",
                "phase": "3ph",
                "power_w": 9000,
                "wire_mm2": 4,
                "mcb_a": 20,
            }
        ],
        service_type="3ph-400/230v",
    )
    gen_input.calc_results["electrical"]["main_current_a"] = 99.0

    with pytest.raises(ElectricalModelError, match="does not reconcile"):
        build_electrical_models(gen_input)


def test_refuses_calculated_ground_conductor_that_conflicts_with_profile() -> None:
    gen_input = _input_with_electrical(
        [
            {
                "name": "Main AC",
                "type": "air_conditioner",
                "phase": "3ph",
                "power_w": 9000,
                "wire_mm2": 4,
                "ground_wire_mm2": 2.5,
                "mcb_a": 20,
                "source_status": "calculated",
            }
        ],
        service_type="3ph-400/230v",
    )

    with pytest.raises(ElectricalModelError, match="ground conductor does not reconcile"):
        build_electrical_models(gen_input)


def test_residential_service_does_not_invent_optional_sld_equipment() -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    before = deepcopy(gen_input.calc_results)

    topology, schedule = build_electrical_models(gen_input)
    by_id = {device.device_id: device for device in topology.devices}

    assert {"CT", "INCOMING-FUSE", "PHASE-INDICATOR"}.isdisjoint(by_id)
    assert by_id["MAIN-BREAKER"].label == "MAIN BREAKER 63 A (TYPE NEEDS ENGINEER INPUT)"
    assert by_id["MAIN-BREAKER"].source_status == "needs_data"
    assert "poles" not in by_id["MAIN-BREAKER"].attributes
    assert all(device.source_status != "engineer_verified" for device in topology.devices)
    assert topology.source_status == schedule.source_status == "needs_data"
    assert any("service_equipment.main_breaker_type" in note for note in topology.source_notes)
    assert gen_input.calc_results == before
    assert topology.connected_load_va == schedule.connected_load_va == 600
    assert topology.demand_load_va == schedule.demand_load_va == 480
    assert [(edge.from_device_id, edge.to_device_id) for edge in topology.connections
            if edge.connection_id.startswith("EDGE-INCOMING-")] == [
        ("UTILITY", "METER"), ("METER", "MAIN-BREAKER"), ("MAIN-BREAKER", "PANEL-BUS"),
    ]
    positions, scales = SLDGenerator()._topology_layout(topology, (0, 0, 800, 600))
    assert positions.keys() == scales.keys() == by_id.keys()


@pytest.mark.parametrize("service_type,poles", [("1ph-220v", 2), ("3ph-400/230v", 4)])
def test_service_equipment_comes_from_frozen_profile_not_phase_count(
    service_type: str, poles: int,
) -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ], service_type=service_type)
    equipment = {
        "profile_id": "test-authority-service/1",
        "metering_type": "ct",
        "incoming_fuse_required": True,
        "phase_indicator_required": True,
        "main_breaker_type": "MCB",
        "main_breaker_poles": poles,
    }
    gen_input.mep_design_basis = {"effective_rules": {"electrical": {"service_equipment": equipment}}}
    frozen_before = deepcopy(gen_input.mep_design_basis)

    topology, _ = build_electrical_models(gen_input)
    by_id = {device.device_id: device for device in topology.devices}

    assert {"CT", "INCOMING-FUSE", "PHASE-INDICATOR"} <= by_id.keys()
    assert by_id["MAIN-BREAKER"].label == "MCB 63 A"
    assert by_id["MAIN-BREAKER"].attributes["poles"] == poles
    assert by_id["MAIN-BREAKER"].attributes["breaker_type"] == "MCB"
    for device_id in ("CT", "INCOMING-FUSE", "PHASE-INDICATOR", "MAIN-BREAKER"):
        assert by_id[device_id].source_status == "profile_default"
        assert by_id[device_id].source_ref["profile_id"] == "test-authority-service/1"
    incoming = [(edge.from_device_id, edge.to_device_id) for edge in topology.connections
                if edge.connection_id.startswith("EDGE-INCOMING-")]
    assert incoming == [("UTILITY", "INCOMING-FUSE"), ("INCOMING-FUSE", "METER"),
                        ("METER", "CT"), ("CT", "MAIN-BREAKER"), ("MAIN-BREAKER", "PANEL-BUS")]
    assert gen_input.mep_design_basis == frozen_before
    positions, scales = SLDGenerator()._topology_layout(topology, (0, 0, 800, 600))
    assert positions.keys() == scales.keys() == by_id.keys()


def test_explicit_equipment_absence_overrides_profile_and_preserves_field_source() -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    gen_input.mep_design_basis = {"effective_rules": {"electrical": {"service_equipment": {
        "profile_id": "ct-profile/1", "metering_type": "ct", "incoming_fuse_required": True,
        "phase_indicator_required": True, "main_breaker_type": "MCCB", "main_breaker_poles": 2,
    }}}}
    gen_input.calc_results["electrical"]["service_equipment"] = {
        "metering_type": "direct", "incoming_fuse_required": False, "phase_indicator_required": False,
        "main_breaker_type": "MCB", "main_breaker_poles": 2,
        "field_sources": {"main_breaker_type": {
            "source_status": "explicit_design_input", "source_id": "engineer-selection-1",
        }},
    }

    topology, _ = build_electrical_models(gen_input)
    by_id = {device.device_id: device for device in topology.devices}

    assert {"CT", "INCOMING-FUSE", "PHASE-INDICATOR"}.isdisjoint(by_id)
    assert by_id["MAIN-BREAKER"].label == "MCB 63 A"
    assert by_id["MAIN-BREAKER"].source_ref["field_sources"]["main_breaker_type"]["source_id"] == "engineer-selection-1"
    assert by_id["MAIN-BREAKER"].source_status != "engineer_verified"


@pytest.mark.parametrize("field,value", [
    ("metering_type", "hybrid"), ("incoming_fuse_required", "false"),
    ("phase_indicator_required", 1), ("main_breaker_type", "FUSE"),
    ("main_breaker_poles", True), ("main_breaker_poles", 3),
])
def test_invalid_service_equipment_fails_before_sld_export(field: str, value: object) -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    gen_input.calc_results["electrical"]["service_equipment"] = {field: value}

    with pytest.raises(ElectricalModelError, match=field):
        build_electrical_models(gen_input)


def test_service_contract_is_shared_and_does_not_claim_an_absent_frozen_basis() -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    topology, schedule = build_electrical_models(gen_input)

    contract = topology.to_payload()["service_equipment"]
    assert schedule.to_payload()["service_equipment"] == contract
    assert contract["metering_type"]["value"] == "direct"
    assert contract["metering_type"]["source_ref"]["source_path"] == (
        "MEP_EFFECTIVE_DEFAULTS.electrical.service_equipment.metering_type"
    )
    assert not any("defaults are frozen" in note for note in topology.source_notes)
    trace = build_electrical_artifact_trace(topology, schedule)
    assert trace["service_equipment"] == contract
    reversed_schedule = replace(
        schedule, service_equipment=dict(reversed(list(schedule.service_equipment.items())))
    )
    assert build_electrical_artifact_trace(topology, reversed_schedule) == trace
    wrong_contract = deepcopy(schedule.service_equipment)
    wrong_contract["metering_type"]["value"] = "ct"
    with pytest.raises(ValueError, match="service_equipment"):
        build_electrical_artifact_trace(
            topology, replace(schedule, service_equipment=wrong_contract)
        )


def test_partial_service_inputs_resolve_fieldwise_with_their_actual_source_paths() -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    gen_input.calc_results["electrical"]["service_equipment"] = {
        "incoming_fuse_required": False,
    }
    gen_input.house_ledger = {"electrical": {"service_equipment": {
        "incoming_fuse_required": True, "phase_indicator_required": True,
    }}}
    gen_input.mep_design_basis = {
        "electrical": {"service_equipment": {
            "metering_type": "direct", "main_breaker_type": "MCB",
            "field_sources": {"main_breaker_type": {
                "source_status": "explicit_design_input", "source_id": "engineer-selection",
            }},
        }},
        "effective_rules": {"electrical": {"service_equipment": {
            "profile_id": "source-priority/1", "metering_type": "ct",
            "main_breaker_type": "MCCB", "main_breaker_poles": 2,
        }}},
    }
    before = deepcopy((gen_input.calc_results, gen_input.house_ledger, gen_input.mep_design_basis))

    topology, schedule = build_electrical_models(gen_input)
    contract = topology.to_payload()["service_equipment"]
    assert schedule.to_payload()["service_equipment"] == contract
    expected_paths = {
        "incoming_fuse_required": "calc_results.electrical.service_equipment.",
        "phase_indicator_required": "house_ledger.electrical.service_equipment.",
        "metering_type": "mep_design_basis.electrical.service_equipment.",
        "main_breaker_type": "mep_design_basis.electrical.service_equipment.",
        "main_breaker_poles": "mep_design_basis.effective_rules.electrical.service_equipment.",
    }
    for name, prefix in expected_paths.items():
        assert contract[name]["source_ref"]["source_path"] == prefix + name
    assert contract["incoming_fuse_required"]["value"] is False
    assert contract["main_breaker_type"]["source_status"] == "explicit_design_input"
    by_id = {device.device_id: device for device in topology.devices}
    assert {"CT", "INCOMING-FUSE"}.isdisjoint(by_id)
    assert "PHASE-INDICATOR" in by_id
    assert by_id["MAIN-BREAKER"].attributes["breaker_type"] == "MCB"
    assert before == (gen_input.calc_results, gen_input.house_ledger, gen_input.mep_design_basis)


def test_unknown_optional_service_intent_is_not_hidden_by_known_main_protection() -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    gen_input.mep_design_basis = {"effective_rules": {"electrical": {"service_equipment": {
        "profile_id": "incomplete-service/1", "metering_type": None,
        "incoming_fuse_required": False, "phase_indicator_required": False,
        "main_breaker_type": "MCB", "main_breaker_poles": 2,
    }}}}
    topology, schedule = build_electrical_models(gen_input)

    assert topology.source_status == schedule.source_status == "needs_data"
    assert topology.to_payload()["service_equipment"]["metering_type"]["source_status"] == "needs_data"
    assert any("service_equipment.metering_type" in note for note in topology.source_notes)


@pytest.mark.parametrize("tamper", ["bytes_hash", "model_hash", "count", "missing_proof"])
def test_invalid_topology_proof_never_returns_an_usable_source_payload(tamper: str) -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "wire_mm2": 1.5, "mcb_a": 10},
    ])
    topology, _ = build_electrical_models(gen_input)
    payload = topology.to_payload()
    proof = json.dumps(payload).encode("utf-8")
    registry = {
        "proof": "proofs/electrical_topology_model.json", "sha256": sha256(proof).hexdigest(),
        "model_hash": payload["model_hash"], "device_count": len(topology.devices),
        "connection_count": len(topology.connections),
    }
    bundle = {registry["proof"]: proof}
    loaded, checks, errors = check_electrical_topology_proof({"electrical_topology": registry}, bundle)
    assert loaded == payload and not errors and all(check["pass"] for check in checks)
    if tamper == "bytes_hash":
        registry["sha256"] = "0" * 64
    elif tamper == "model_hash":
        registry["model_hash"] = "0" * 64
    elif tamper == "count":
        registry["device_count"] = "not-a-count"
    else:
        bundle.clear()
    loaded, checks, errors = check_electrical_topology_proof({"electrical_topology": registry}, bundle)
    assert loaded is None and errors and any(not check["pass"] for check in checks)


def _numeric_pdf_metrology_fixture(mutation: str = 'valid') -> tuple[bytes, bytes]:
    """Cheap synthetic PDF mechanics fixture, NOT a live/AutoCAD acceptance run."""
    from pathlib import Path
    import reportlab
    import pymupdf

    doc = ezdxf.new('R2010')
    doc.appids.new('SCAFFOLD')
    layout = doc.layouts.new('E-602')
    doc.layouts.delete('Layout1')
    layout.add_viewport(center=(210, 148.5), size=(420, 297), view_center_point=(0, 0),
                        view_height=29700, status=2)
    block = doc.blocks.new('TEST-TITLE-FRAME')
    block.add_lwpolyline([(230, 10), (410, 10), (410, 65), (230, 65)], close=True,
                        dxfattribs={'layer': 'X-TBLK'})
    layout.add_blockref('TEST-TITLE-FRAME', (0, 0))
    tags = [(1000, 'cad_sheet_id=E-602'), (1000, 'schedule_field=main_slot_1'),
            (1000, 'circuit_id=C-01')]
    def model(x: float, y: float) -> tuple[float, float]:
        return ((x - 210) * 100, (y - 148.5) * 100)
    border = doc.modelspace().add_lwpolyline([model(20, 240), model(60, 240),
                                            model(60, 260), model(20, 260)], close=True)
    border.set_xdata('SCAFFOLD', tags)
    text = doc.modelspace().add_mtext(r'\pxqc;3000', dxfattribs={
        'insert': model(40, 250), 'width': 3800, 'char_height': 250, 'attachment_point': 5})
    text.set_xdata('SCAFFOLD', tags)
    stream = io.StringIO()
    doc.write(stream)
    point = 72 / 25.4
    pdf = pymupdf.open()
    page = pdf.new_page(width=420 * point, height=297 * point)
    title_layer = pdf.add_ocg('X-TBLK')
    # Separate title landmark allows printer translation, never table scaling.
    def paper_rect(x: float, y: float, width: float, height: float) -> pymupdf.Rect:
        return pymupdf.Rect((x - 5) * point, (297 - y - height - .15) * point,
                            (x + width - 5) * point, (297 - y - .15) * point)
    title_scale = 1.05 if mutation == 'title_scale' else 1
    page.draw_rect(paper_rect(230, 10, 180 * title_scale, 55), color=(0, 0, 0), oc=title_layer)
    if mutation != 'grid_missing':
        grid_shift = 2 if mutation == 'grid_shift' else 0
        page.draw_rect(paper_rect(20 + grid_shift, 240, 40, 20),
                       color=(1, 1, 1) if mutation == 'hidden_grid' else (0, 0, 0))
    font_path = Path(reportlab.__file__).parent / 'fonts/Vera.ttf'
    page.insert_font(fontname='NumericMetrologyFixture', fontfile=str(font_path))
    dx = 1.5 if mutation == 'glyph_left' else 0
    dy = 1.5 if mutation == 'glyph_top' else 0
    value = '9000' if mutation == 'wrong_value' else '3000'
    if mutation != 'text_missing':
        font_size = 5 if mutation == 'tiny_text' else 10
        width = pymupdf.Font(fontfile=str(font_path)).text_length(value, fontsize=font_size)
        page.insert_text(((40 + dx - 5) * point - width / 2,
                          (297 - 250 - dy - .15) * point + 3.5), value,
                         fontname='helv' if mutation == 'font_missing' else 'NumericMetrologyFixture',
                         fontsize=font_size, color=(1, 1, 1) if mutation == 'white_text' else (0, 0, 0))
    body = pdf.tobytes()
    pdf.close()
    return stream.getvalue().encode(), body


@pytest.mark.parametrize('mutation', ['valid', 'glyph_left', 'glyph_top', 'wrong_value',
                                     'grid_missing', 'grid_shift', 'text_missing', 'title_scale',
                                     'font_missing', 'white_text', 'tiny_text', 'hidden_grid'])
def test_native_panel_glyph_metrology_reads_actual_pdf_ink(mutation: str) -> None:
    from app.services.generators.electrical_panel_native_proof import build_native_panel_numeric_report

    dxf, pdf = _numeric_pdf_metrology_fixture(mutation)
    result = build_native_panel_numeric_report(dxf, pdf, ['E-602'])
    assert result['source_dxf_sha256'] == sha256(dxf).hexdigest()
    assert result['native_pdf_sha256'] == sha256(pdf).hexdigest()
    if mutation == 'valid':
        assert result['verdict'] == 'PASS', result['errors']
        assert len(result['sheets'][0]['checks']) == 1
    else:
        assert result['verdict'] == 'FAIL' and result['errors']
        assert any('E-602' in error for error in result['errors'])
        if mutation in {'glyph_left', 'glyph_top'}:
            assert any('CAD_CELL_ALIGNMENT' in error and 'C-01/main_slot_1' in error
                       for error in result['errors'])


def _panel_with_module_schedule() -> GeneratorInput:
    source = _panel_input()
    source.spec_id = uuid.uuid4()
    electrical = source.calc_results["electrical"]
    electrical["service_equipment"] = {
        "main_breaker_type": "MCB", "main_breaker_poles": 3,
        "field_sources": {name: {"source_status": "explicit_design_input"}
                          for name in ("main_breaker_type", "main_breaker_poles")},
    }
    basis = _explicit_panel_basis()
    electrical["panel_basis"] = basis
    basis["way_layout"]["module_schedule"] = {
        "profile_id": "TEST-PANEL-6-WAYS/1", "source_id": "UNIT-WIDTHS/1",
        "source_status": "explicit_design_input", "reserve_modules": 1,
        "devices": {
            "MAIN-BREAKER": {"model": "UNIT-M63", "modules": 3, "breaker_type": "MCB",
                             "poles": 3, "breaker_a": 63, "ic_ka": 15},
            "BREAKER-C-01": {"model": "UNIT-B20", "modules": 3, "breaker_type": "MCB",
                             "poles": 3, "breaker_a": 20, "ic_ka": 6},
            "BREAKER-C-02": {"model": "UNIT-B10", "modules": 1, "breaker_type": "MCB",
                             "poles": 1, "breaker_a": 10, "ic_ka": 6},
        },
    }
    return source


@pytest.mark.asyncio
@pytest.mark.parametrize("case,expected,required", [
    ("exact", "PASS", 8), ("wide", "FAIL", 9), ("extra_reserve", "FAIL", 9),
    ("no_main", "ข้อมูลไม่ครบ", None), ("no_branch", "ข้อมูลไม่ครบ", None),
    ("preliminary", "ข้อมูลไม่ครบ", None), ("absent", "ข้อมูลไม่ครบ", None),
])
async def test_sourced_panel_widths_in_actual_load_schedule(case: str, expected: str, required: int | None) -> None:
    source = _panel_with_module_schedule()
    layout = source.calc_results["electrical"]["panel_basis"]["way_layout"]
    table = layout["module_schedule"]
    if case == "wide":
        table["devices"]["BREAKER-C-02"].update(model="UNIT-B10-WIDE", modules=2)
    elif case == "extra_reserve":
        table["reserve_modules"] = 2
    elif case == "no_main":
        del table["devices"]["MAIN-BREAKER"]
    elif case == "no_branch":
        del table["devices"]["BREAKER-C-01"]
    elif case == "preliminary":
        table["source_status"] = "derived_preliminary"
    elif case == "absent":
        del layout["module_schedule"]
    result = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    assert result.metadata["panel_layout"].get("required_modules") == required
    book = openpyxl.load_workbook(io.BytesIO(result.content))
    checks = {row[0]: row for row in book["COMPLIANCE"].iter_rows(min_row=4, values_only=True)}
    assert checks["Panel basis and physical way mapping"][1] == "PASS"
    assert checks["พื้นที่ติดตั้งอุปกรณ์"][1:3] == (expected, required or 8)


@pytest.mark.parametrize("field,value", [
    ("modules", True), ("modules", 0), ("modules", -1), ("modules", 1.5), ("model", " "),
    ("poles", 1), ("breaker_a", 32), ("breaker_type", "RCBO"), ("ic_ka", 10),
    ("profile_id", "OTHER"), ("source_id", ""), ("reserve_modules", False), ("unknown", None),
    ("inconsistent", None),
])
def test_panel_widths_reject_stale_or_invalid_device_evidence(field: str, value: object) -> None:
    source = _panel_with_module_schedule()
    table = source.calc_results["electrical"]["panel_basis"]["way_layout"]["module_schedule"]
    if field == "unknown":
        table["devices"]["BREAKER-C-99"] = table["devices"]["BREAKER-C-01"]
    elif field == "inconsistent":
        table["devices"]["BREAKER-C-02"]["model"] = "UNIT-B20"
    elif field in ("profile_id", "source_id", "reserve_modules"):
        table[field] = value
    else:
        table["devices"]["BREAKER-C-01"][field] = value
    with pytest.raises(ElectricalModelError, match="module_schedule"):
        build_electrical_models(source)


def test_module_schedule_is_frozen_and_changes_both_shared_model_hashes() -> None:
    source = _panel_with_module_schedule()
    topology, panel = build_electrical_models(source)
    assert topology.panel_layout == panel.panel_layout
    schedule = source.calc_results["electrical"]["panel_basis"]["way_layout"]["module_schedule"]
    schedule["devices"]["BREAKER-C-02"]["model"] = "UNIT-B10-REV2"
    assert panel.panel_layout["module_schedule"]["devices"]["BREAKER-C-02"]["model"] == "UNIT-B10"
    topology2, panel2 = build_electrical_models(source)
    assert topology2.to_payload()["model_hash"] != topology.to_payload()["model_hash"]
    assert panel2.to_payload()["model_hash"] != panel.to_payload()["model_hash"]


@pytest.mark.asyncio
@pytest.mark.parametrize("ways,modules,result", [(1, 24, "FAIL"), (6, 8, "ข้อมูลไม่ครบ")])
async def test_way_limit_and_mounting_width_are_independent(ways: int, modules: int, result: str) -> None:
    source = _panel_input()
    source.spec_id = uuid.uuid4()
    basis = _explicit_panel_basis()
    del basis["way_layout"]
    basis.update(usable_ways=ways, module_capacity=modules)
    source.calc_results["electrical"]["panel_basis"] = basis
    output = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(output.content))
    rows = {row[0]: row for row in book["COMPLIANCE"].iter_rows(min_row=4, values_only=True)}
    assert rows["Panel basis and physical way mapping"][1] == result
    assert rows["พื้นที่ติดตั้งอุปกรณ์"][1] == "ข้อมูลไม่ครบ"
    assert rows["พื้นที่ติดตั้งอุปกรณ์"][2] == modules
    assert "ความกว้าง" in rows["พื้นที่ติดตั้งอุปกรณ์"][4]
    assert output.metadata["panel_layout"]["circuit_slots"] == {}
