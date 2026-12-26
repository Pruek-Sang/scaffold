"""Actual panel adapters and independent raw-circuit/file readback checks."""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any
import uuid

import ezdxf
from ezdxf import bbox
import openpyxl

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import calculate_house
from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import (
    CadCoordinateContract, CadDisciplineFileContract, CadPackageContract, CadSheetContract, CadTruthManifest,
)
from app.services.generators.discipline_dxf_package import _render_discipline
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_model_proof import check_rendered_panel_source, check_workbook_panel_source
from app.services.generators.electrical_panel_presentation import build_panel_presentation
from app.services.generators.panel_workbook_registry import read_panel_registry
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.mep_geometry_enrichment import enrich_mep_calculations_with_geometry
from tests.helpers.report_rcp_cad import data


async def recompute_panel_input(
    phase_count: int, *, solar_intent: str | None = None, panels_per_string: int | None = 15,
    ac_hours_per_day: float | None = None,
) -> GeneratorInput:
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    record = json.loads(raw)
    snapshot = record["runtime_snapshot"]
    spec = deepcopy(RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload())
    spec["openings"] = deepcopy(snapshot["architecture_geometry"]["openings"])
    electrical = spec["electrical"]
    electrical.update(phases=phase_count, voltage=230., voltage_ll=400.)
    electrical["supply"] = {**electrical.get("supply", {}), "phases": phase_count, "voltage": 230., "line_voltage": 400.}
    if solar_intent is not None:
        assert solar_intent in {"none", "ready", "installed"}
        spec["solar_intent"] = solar_intent
        spec["has_solar"] = solar_intent == "installed"
        spec["solar"].update(intent=solar_intent, system_type="on_grid", roof_area_m2=30.)
        if panels_per_string is not None:
            spec["solar"]["panels_per_string"] = panels_per_string
        if ac_hours_per_day is not None:
            spec["solar"]["ac_hours_per_day"] = ac_hours_per_day
    before = deepcopy(spec)
    execution = await calculate_house(spec)
    assert execution.errors == [] and all(value == "ok" for value in execution.discipline_results.values()), execution.errors
    assert spec == before
    calculations = enrich_mep_calculations_with_geometry(
        execution.to_dict(), rooms=record["room_payload"], geom_data=record["geometry_input"])
    assert calculations["electrical"]["phase_count"] == phase_count
    provenance = record["provenance"]
    variation = f"local-recomputed-panel-{phase_count}P" + (f"-solar-{solar_intent}" if solar_intent is not None else "")
    if solar_intent is not None:
        if panels_per_string != 15:
            variation += f"-series-{panels_per_string}"
        if ac_hours_per_day is not None:
            variation += f"-ac-{ac_hours_per_day}h"
    return GeneratorInput(
        project_id=uuid.UUID(provenance["project_id"]),
        spec_id=uuid.UUID(provenance["spec_id"]),
        design_run_id=uuid.uuid5(uuid.UUID(provenance["design_run_id"]), variation),
        project_name=f"Recomputed input variation {phase_count}P - NOT A PERSISTED RUN",
        project_code="LOCAL-PANEL-INPUT-VARIATION", spec_version=1,
        calc_results=calculations, rooms=record["room_payload"], spec_json=spec,
    )


def assert_panel_workbook_headers(workbook: Any, model: dict[str, Any]) -> None:
    """Read every main-page header in order; professional abbreviations are exact."""
    errors = check_workbook_panel_source(workbook, model)
    assert errors == [], f"PANEL_WORKBOOK_SOURCE: {errors}"
    index = read_panel_registry(workbook)
    pages = [page for page in index["pages"] if page["kind"] == "main"]
    assert pages, "PANEL_MAIN_PAGE_MISSING"
    assert model["phase_count"] in {1, 3}
    if model["phase_count"] == 1:
        expected = ["CKT", "DESCRIPTION", "POLES", "AT A", "TYPE", "IC kA",
                    "CONDUCTORS + PE", "TYPE", "SIZE", "TYPE", "VA"]
    elif set(model["panel_layout"]["circuit_slots"]) != {row["circuit_id"] for row in model["circuits"]}:
        expected = ["CKT", "DESCRIPTION", "POLES", "AT A", "TYPE", "IC kA",
                    "CONDUCTORS + PE", "WAYS", "A VA", "B VA", "C VA"]
    else:
        assert model["phase_count"] == 3
        expected = ["DESCRIPTION", "BKR A", "P", "SLOT", "ODD", "EVEN", "ODD",
                    "EVEN", "ODD", "EVEN", "SLOT", "P", "BKR A", "DESCRIPTION"]
    for page in pages:
        sheet = workbook[page["sheet_name"]]
        actual = [" ".join(str(sheet[cell["address"]].value or "").split())
                  for cell in page["cells"] if cell["field"] == "column_header"]
        assert actual == expected, ("PANEL_COLUMN_SCHEMA", sheet.title, actual, expected)
        visible = " ".join(str(cell.value or "") for row in sheet for cell in row)
        assert model["voltage_label"] in visible, ("PANEL_VISIBLE_VOLTAGE", sheet.title)


async def render_actual_panel(source: GeneratorInput, directory: Path, *, workbook_bytes: bytes | None = None) -> tuple[Any, Any, dict[str, Any]]:
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    topology, panel = build_electrical_models(source)
    model = panel.to_payload()
    presentation = build_panel_presentation(model, source.project_name)
    sheets = tuple(CadSheetContract(
        page.sheet_id, page.sheet_id, page.title,
        "panel_load_schedule" if page.kind == "main" else "panel_protective_detail",
        None, (), "needs_engineer_input", "NTS", gap_codes=("PANEL_WAY_SOURCE_GAP",),
    ) for page in presentation.pages)
    # Only real panel pages are selected. This is not a complete CAD export or
    # a persisted CAD export ID borrowed from the separately downloaded workbook.
    lineage = {key: str(getattr(source, key)) for key in ("project_id", "spec_id", "design_run_id", "spec_version")}
    lineage["export_id"] = "LOCAL_PANEL_COMPONENT_NOT_PERSISTED_EXPORT"
    discipline = CadDisciplineFileContract("electrical", "E-PANEL-COMPONENT.dxf", sheets, (), (), "needs_engineer_input")
    coordinate = CadCoordinateContract("mm", "east", "north", (0., 0., 0.), "LOCAL_PANEL_BAYS", 0., "derived_preliminary")
    truth = CadTruthManifest("LOCAL_PANEL_ONLY", lineage, model["model_hash"], {}, {}, 1., .01, "needs_engineer_input")
    contract = CadPackageContract("LOCAL_PANEL_COMPONENT_NOT_FULL_PACKAGE", lineage, model["model_hash"],
        "needs_engineer_input", coordinate, (discipline,), (), truth, (), ())
    result = _render_discipline(
        discipline_contract=discipline, package_contract=contract, drawing_set_payload={},
        electrical_topology=topology.to_payload(), source_documents={}, input_data=source,
        audit_tag="LOCAL PANEL COMPONENT", assembler_factory=CompositeAssembler,
        draw_paper_space=DXFGenerator()._draw_paper_space, panel_presentation=presentation,
    )
    if workbook_bytes is None:
        workbook_bytes = (await ScheduleGenerator("LOAD-SCHEDULE").generate(source)).content
    assert json.dumps(asdict(source), sort_keys=True, default=str) == before
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "E-PANEL-COMPONENT.dxf").write_bytes(result.content)
    (directory / "LOAD-SCHEDULE.xlsx").write_bytes(workbook_bytes)
    (directory / "source-input.json").write_text(before, encoding="utf-8")
    (directory / "panel-model.json").write_text(json.dumps(model, indent=2), encoding="utf-8")
    return (ezdxf.readfile(directory / "E-PANEL-COMPONENT.dxf"),
            openpyxl.load_workbook(io.BytesIO(workbook_bytes)), model)


def verify_panel_values(document: Any, workbook: Any, model: dict[str, Any], electrical: dict[str, Any]) -> dict[str, Any]:
    raw = electrical["circuits"]
    by_id = {row["circuit_id"]: row for row in raw}
    assert len(by_id) == len(raw) > 0
    actual = {row["circuit_id"]: row for row in model["circuits"]}
    assert set(by_id) == set(actual) and len(actual) == len(model["circuits"]), "R16-PANEL_MODEL_INVENTORY"
    phase_count = int(electrical["phase_count"])
    assert model["phase_count"] == phase_count
    phases = ["L1"] if phase_count == 1 else ["A", "B", "C"]
    totals = {phase: Decimal(0) for phase in phases}
    demand = {phase: Decimal(0) for phase in phases}
    categories: dict[str, Decimal] = defaultdict(Decimal)
    demand_categories: dict[str, Decimal] = defaultdict(Decimal)
    classes = {"lighting": "Lighting", "receptacle": "Receptacle", "water_heater": "Water Heater",
               "air_conditioner": "A/C", "pump": "Motor/Pump", "ventilation_fan": "Motor/Pump"}
    for identity, source in by_id.items():
        circuit = actual[identity]
        for key in ("load_va", "demand_load_va", "current_a", "breaker_a", "poles", "phase", "ground_wire_mm2"):
            assert circuit[key] == source[key], ("R16-PANEL_RAW_VALUE", identity, key, source[key], circuit[key])
        assert circuit["wire_size_mm2"] == source["wire_mm2"]
        active = ["L1"] if phase_count == 1 else list("ABC") if str(source["phase"]).upper() in {"ABC", "3PH"} else [source["phase"]]
        assert set(active) <= set(phases)
        connected = Decimal(str(source["load_va"]))
        requested = Decimal(str(source["demand_load_va"]))
        for phase in phases:
            contribution = connected / len(active) if phase in active else Decimal(0)
            assert abs(Decimal(str(circuit["phase_columns"].get(phase, 0))) - contribution) <= Decimal("0.005")
            totals[phase] += contribution
            demand[phase] += requested / len(active) if phase in active else Decimal(0)
        category = classes[source["type"]]
        categories[category] += connected
        demand_categories[category] += requested
    connected_sum = sum(Decimal(str(row["load_va"])) for row in raw)
    demand_sum = sum(Decimal(str(row["demand_load_va"])) for row in raw)
    assert abs(connected_sum - Decimal(str(model["connected_load_va"]))) <= Decimal("0.005")
    assert abs(demand_sum - Decimal(str(model["demand_load_va"]))) <= Decimal("0.005")
    for key, expected in (("phase_totals_va", totals), ("phase_demand_totals_va", demand),
                          ("load_classification", categories), ("demand_load_classification", demand_categories)):
        assert set(model[key]) == set(expected), ("R16-PANEL_TOTAL_KEYS", key)
        for identity, value in expected.items():
            assert abs(Decimal(str(model[key][identity])) - value) <= Decimal("0.005"), ("R16-PANEL_TOTAL", key, identity)
    voltage = Decimal(str(electrical["voltage_ln"]))
    assert Decimal(str(model["voltage_ln"])) == voltage and voltage > 0
    for field, values in (("phase_currents_a", totals), ("phase_demand_currents_a", demand)):
        for phase, value in values.items():
            assert abs(Decimal(str(model[field][phase])) - value/voltage) <= Decimal("0.0051"), ("R16-PANEL_CURRENT", field, phase)
    assert abs(Decimal(str(model["main_current_a"])) - max(demand.values())/voltage) <= Decimal("0.0051")
    workbook_errors = check_workbook_panel_source(workbook, model)
    assert workbook_errors == [], f"R16-PANEL_XLSX_VISIBLE: {workbook_errors}"
    if document is None:
        return {"phase_count": phase_count, "circuits": len(raw),
                "connected_load_va": str(connected_sum), "demand_load_va": str(demand_sum),
                "workbook_pages": read_panel_registry(workbook)["pages"], "scope": "WORKBOOK_ONLY"}
    cad_errors = check_rendered_panel_source(document, model)
    assert cad_errors == [], f"R16-PANEL_CAD_VISIBLE: {cad_errors}"
    cells = [entity for entity in document.modelspace().query("MTEXT") if data(entity).get("schedule_field")]
    main = [entity for entity in cells if data(entity)["schedule_field"] == "main_circuit_id"]
    detail = [entity for entity in cells if data(entity)["schedule_field"] == "protective_detail"]
    expected_counts = Counter({identity: 1 for identity in by_id})
    assert Counter(data(row)["circuit_id"] for row in main) == expected_counts, "R16-PANEL_MAIN_VISIBLE_INVENTORY"
    assert Counter(data(row)["circuit_id"] for row in detail) == expected_counts, "R16-PANEL_DETAIL_VISIBLE_INVENTORY"
    main_fields = {data(row)["schedule_field"] for row in cells if data(row).get("circuit_id")}
    if phase_count == 1:
        assert "main_load_va" in main_fields and not any(name.startswith("main_phase_") for name in main_fields)
    else:
        assert {"main_phase_A", "main_phase_B", "main_phase_C"} <= main_fields and "main_load_va" not in main_fields
        assert any("PHYSICAL WAY MAP NEEDS ENGINEER INPUT" in row.plain_text() for row in cells)
    assert {data(row).get("panel_labels") for row in cells} == {"en/1"}
    return {"phase_count": phase_count, "circuits": len(raw), "connected_load_va": str(connected_sum),
            "demand_load_va": str(demand_sum), "phase_connected_va": {key: str(value) for key, value in totals.items()},
            "phase_demand_va": {key: str(value) for key, value in demand.items()},
            "categories_va": {key: str(value) for key, value in categories.items()},
            "main_circuits": [data(row)["circuit_id"] for row in main],
            "detail_circuits": [data(row)["circuit_id"] for row in detail],
            "layouts": document.layouts.names_in_taborder()[1:],
            "workbook_pages": [{key: page[key] for key in ("sheet_id", "sheet_name", "kind")} for page in read_panel_registry(workbook)["pages"]],
            "scope": "NUMERIC_PARITY_NOT_ENGINEERING_SAFETY_OR_NATIVE_EXCEL_RECALC"}


def panel_actual_cell_bounds(document: Any) -> list[dict[str, Any]]:
    borders = defaultdict(list)
    for border in document.modelspace().query("LWPOLYLINE"):
        tags = data(border)
        if not tags.get("schedule_field"):
            continue
        points = list(border.get_points("xy"))
        assert border.closed and len(points) == 4
        key = (tags["cad_sheet_id"], tags.get("circuit_id", ""), tags["schedule_field"])
        borders[key].append((min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)))
    results = []
    for entity in document.modelspace().query("MTEXT"):
        tags = data(entity)
        if not tags.get("schedule_field"):
            continue
        key = (tags["cad_sheet_id"], tags.get("circuit_id", ""), tags["schedule_field"])
        grid = [limits for limits in borders[key] if limits[0] <= entity.dxf.insert.x <= limits[2]
                and limits[1] <= entity.dxf.insert.y <= limits[3]]
        assert len(grid) == 1, ("R16-PANEL_GRID", key)
        measured = bbox.extents([entity], fast=False)
        assert measured.has_data
        limits = tuple(float(value) for value in (measured.extmin.x, measured.extmin.y, measured.extmax.x, measured.extmax.y))
        x0, y0, x1, y1 = grid[0]
        fits = bool(limits[0] >= x0-1e-6 and limits[1] >= y0-1e-6 and limits[2] <= x1+1e-6 and limits[3] <= y1+1e-6)
        results.append({"sheet_id": key[0], "circuit_id": key[1], "field": key[2], "handle": entity.dxf.handle,
                        "text": entity.plain_text(), "text_bounds_model_mm": limits, "grid_bounds_model_mm": grid[0],
                        "fits": fits, "text_height_paper_mm": float(entity.dxf.char_height)/100})
    assert results
    return results


def probe_frontend_xlsx_reader(path: Path) -> dict[str, Any]:
    """Execute the installed frontend reader on real bytes; no API/reader stub."""
    root = Path(__file__).resolve().parents[4]
    frontend = root / "src/frontend"
    node = shutil.which("node")
    assert node is not None and path.is_file()
    package = frontend / "node_modules/read-excel-file/package.json"
    dependency = json.loads(package.read_text(encoding="utf-8"))
    script = (
        "const read=require('read-excel-file/node'); "
        "read(process.argv[1]).then(rows=>console.log(JSON.stringify({rows:rows.length})))"
        ".catch(error=>{console.error(error.stack);process.exitCode=1});"
    )
    completed = subprocess.run([node, "-e", script, str(path.resolve())], cwd=frontend,
        capture_output=True, text=True, encoding="utf-8", check=False)
    log = path.parent / "node-xlsx-reader.log"
    log.write_text(completed.stdout+completed.stderr, encoding="utf-8")
    return {"scope": "ACTUAL_INSTALLED_NODE_READER_NOT_BROWSER_OR_CLOUD", "exit_code": completed.returncode,
            "dependency": dependency["name"], "version": dependency["version"],
            "package_sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
            "xlsx_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "log": str(log), "stdout": completed.stdout, "stderr": completed.stderr}
