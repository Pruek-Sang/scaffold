"""Milestone A generator readback tests: verify C3, C4, and REBAR-SCHEDULE consume Civil V2 directly."""

from __future__ import annotations

import io
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

import openpyxl
import pymupdf
import pypdf
import pytest
from reportlab.platypus import SimpleDocTemplate

from app.services.architecture_snapshot import load_architecture_geometry_snapshot
from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.civil_v2.profile_v2 import CIVIL_METHOD_VERSION_V2
from app.services.generators.base import GeneratorInput
from app.services.generators.foundation_plan_generator import FoundationPlanGenerator
from app.services.generators.load_combination_generator import LoadCombinationGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.structural_calc_generator import StructuralCalcGenerator


def _make_v2_input(details: dict[str, Any] | None = None) -> tuple[GeneratorInput, dict[str, Any]]:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    out = run_civil_v2_pipeline(
        spec={"civil": {"parking_slab_mode": "slab_on_ground", "soil_bearing_kpa": 80.0,
                        **({"reinforcement_details": details} if details is not None else {})}},
        architecture_geometry=geom,
        water_tank_volume_l=1000.0,
        solar_panel_count=8,
        roof_wind_pressure_kn_m2=0.60,
    )
    return _generator_input(out), out["civil_v2"]


def _generator_input(out: dict[str, Any]) -> GeneratorInput:
    geom = out["updated_geometry"]
    civil_v2 = out["civil_v2"]
    return GeneratorInput(
        project_id=uuid.UUID(geom["project_id"]),
        project_name="East V2 Test House",
        project_code="EAST-V2",
        spec_id=uuid.UUID(geom["spec_id"]),
        spec_version=1,
        design_run_id=uuid.UUID(geom["design_run_id"]),
        spec_json={
            "architecture_geometry": out["updated_geometry"],
            "residential_roof_design_inputs": {
                "profile_id": "TH_ROOF_V2",
                "gravity_defaults_kn_m2": {"ordinary_roof_live": 0.50},
                "wind_reference": {"value_kn_m2": 0.60, "status": "PRELIMINARY"},
            },
        },
        rooms=[],
        calc_results={
            "civil": {
                "slab_dead_load_kn_m2": 3.60,
                "live_load_kn_m2": 2.00,
                "seismic_design": {"status": "NEEDS_SITE_DATA"},
                "footing": {"required_area_m2": 4.0, "soil_bearing_kpa": 80.0},
                "civil_v2": civil_v2,
            }
        },
        boq_items=[],
    )


def _combined_footing_input(result: dict[str, Any]) -> GeneratorInput:
    """Use one geometry and one frozen V2 calculation for C4, STR-CALC and BOQ."""
    from app.services.calculators.disciplines.civil import _calc_civil
    from app.services.calculators.house_result import HouseCalculationResult

    source = _generator_input(result)
    geom = result["updated_geometry"]
    floors = {floor["id"]: floor["floor_number"] for floor in geom["floors"]}
    rooms = [
        {**room, "floor_number": floors[room["floor_id"]], "area_m2": room["area_sqm"], "type": room["room_type"]}
        for room in geom["rooms"]
    ]
    soil = result["civil_v2"]["profile"]["soil"]
    source.spec_json.update(
        rooms=rooms, floors=len(floors), has_water_tank=False,
        civil={"soil_bearing_kpa": soil["allowable_bearing_kpa"]},
    )
    source.rooms = rooms
    civil = _calc_civil(source.spec_json, HouseCalculationResult())
    civil["civil_v2"] = result["civil_v2"]
    source.calc_results["civil"] = civil
    return source


def test_civil_rebar_sections_match_frozen_quantities_and_geometry() -> None:
    import copy
    from app.services.calculators.civil_v2.rebar_takeoff import rc_detail_pages
    from app.services.calculators.civil_v2.rc_slab_and_beam import link_layout
    from app.services.generators.structural_detail_sheets import HEIGHT, WIDTH, detail_ink

    _, bundle = _make_v2_input()
    frozen = copy.deepcopy(bundle)
    pages = rc_detail_pages(bundle)
    assert bundle == frozen
    assert len({p["id"] for p in pages}) == len(pages)
    cards = [c for p in pages for c in p["cards"]]
    assert len(cards) == len(bundle["beam_designs"]) + len(bundle["slab_designs"])
    assert all(c["sets"] == (1 if c["ground"] else 2) for c in cards if "sets" in c)
    for page in pages:
        ink = detail_ink(page)
        for mark in ink:
            assert all(0 <= x <= WIDTH for x in mark.xy[::2])
            assert all(0 <= y <= HEIGHT for y in mark.xy[1::2])
        for c in page["cards"]:
            if not c["passed"] or page["kind"] != "beam":
                continue
            assert sum(m.role == "bar" for m in ink if m.member == c["code"]) == 3 * (c["top"] + c["bot"])
            assert max(c["zones"]) <= c["pitch"]
            assert len(c["stations"]) == c["link_count"]
            assert c["stations"][0] == 0 and c["stations"][-1] == 1
    row = {"clear_span_m": 4, "stirrup_pitch_mm": 150, "stirrup_zones_mm": [100, 150, 100]}
    stations, note = link_layout(row)
    assert note == "@100mm/@150mm/@100mm" and len(stations) == 35
    assert stations.count(.25) == stations.count(.75) == 1
    assert len(link_layout({"clear_span_m": 4, "stirrup_pitch_mm": 125})[0]) == 33
    with pytest.raises(ValueError):
        link_layout(dict(row, stirrup_zones_mm=[100, 175, 100]))


@pytest.mark.parametrize("bad", ["beam", "slab", "cover", "count", "pitch", "duplicate", "nan"])
def test_civil_rebar_detail_rejects_ambiguous_schedules(bad: str) -> None:
    from app.services.calculators.civil_v2.rebar_takeoff import rc_detail_pages

    _, b = _make_v2_input()
    beam = next(row for row in b["beam_designs"] if row["passed"])
    if bad == "beam":
        beam["bottom_bar_count"] += 1
    elif bad == "slab":
        next(r for r in b["rebar_takeoff"]["rebar_rows"] if r["category"] == "slab")["qty"] += 1
    elif bad == "cover":
        b["profile"]["covers_mm"]["slab"] = -1
    elif bad == "count":
        b["slab_designs"].pop()
    elif bad == "pitch":
        beam["stirrup_zones_mm"][0] = 9999
    elif bad == "duplicate":
        b["beam_designs"][1] = b["beam_designs"][0]
    elif bad == "nan":
        beam["clear_span_m"] = float("nan")
    with pytest.raises(ValueError):
        rc_detail_pages(b)


@pytest.mark.parametrize("cutoff", ["L/4", "L/3"])
@pytest.mark.asyncio
async def test_civil_detail_schedule_requires_bound_source(cutoff: str) -> None:
    from app.services.calculators.civil_v2.rebar_takeoff import rc_detail_pages
    from app.services.generators.structural_detail_sheets import detail_ink

    _, original = _make_v2_input()
    cards = [c for p in rc_detail_pages(original) for c in p["cards"] if c["passed"]]
    beam = next(c for c in cards if "span" in c)
    slab = next(c for c in cards if "sets" in c and not c["ground"])
    details: dict[str, Any] = {
        beam["code"]: dict(source_ref="test-beam", spans_mm=[beam["span"]], dia_mm=beam["dia"],
                           cut_mm=[round(beam["span"] / int(cutoff[-1])) + 300],
                           top_extra_per_end=2, cutoff=cutoff),
        slab["code"]: dict(source_ref="test-slab", spans_mm=[slab["x"], slab["y"]], dia_mm=slab["dia"],
                           cut_mm=[round(slab["x"]) + 60, round(slab["y"]) + 80], bend_per_end_mm=[30, 40]),
    }
    data, new = _make_v2_input(details)
    pages = rc_detail_pages(new)
    marks = [m for p in pages for m in detail_ink(p)]
    assert sum(m.role == "bar" and m.member == beam["code"] for m in marks) == 3 * (beam["top"] + beam["bot"]) + 4
    assert sum(m.role == "steel" and len(m.xy) == 8 and m.member == slab["code"] for m in marks) == 4
    doc = await FoundationPlanGenerator().generate(data)
    rendered = _extract_pdf_text(doc.content)
    for note in [f"+2T/END {cutoff}", "END BEND 30 EACH", "END BEND 40 EACH"]:
        assert note in rendered
    for target, field, value in [
        (beam, "source_ref", ""), (beam, "cutoff", "L/2"), (beam, "cut_mm", [1]),
        (beam, "top_extra_per_end", True), (beam, "spans_mm", [1]),
        (slab, "bend_per_end_mm", [30, 999]), (slab, "cut_mm", [0, 1]),
        (slab, "dia_mm", 1), (slab, "bend_per_end_mm", [10]),
    ]:
        code = target["code"]
        with pytest.raises(ValueError):
            _make_v2_input({code: {**details[code], field: value}})
    with pytest.raises(ValueError):
        _make_v2_input({"unknown": details[beam["code"]]})
    next(r for r in new["rebar_takeoff"]["rebar_rows"] if "Beam Top Extra" in r["element"])["qty"] += 1
    with pytest.raises(ValueError):
        rc_detail_pages(new)


def _extract_pdf_text(content: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_str_calc_distinguishes_frozen_v2_metadata_from_the_v1_comparison() -> None:
    data, v2 = _make_v2_input()
    civil = data.calc_results["civil"]
    civil.update(
        total_dead_load_kn=11.0, total_live_load_kn=12.0,
        column_basis={"column_count": 4, "load_per_column_kn": 4.5},
        load_combinations={"strength_dead_live_kn": 18.0},
    )
    civil["footing"].update(width_m=1.615, soil_test_required=True)
    report = StructuralCalcGenerator()
    old = report._load_metadata({**civil, "civil_v2": None})
    assert old["column_count"] == 4 and old["footing_size_m"] == 1.615
    main = report._load_metadata(civil)
    assert main["legacy_v1_comparison"] == old
    assert main["column_count"] == v2["framing"]["column_count_total"]
    assert main["column_count_floor1"] == v2["framing"]["column_count_floor1"]
    assert main["footing_count"] == len(v2["foundations"])
    assert main["total_dl_kn"] == v2["framing"]["equilibrium"]["applied_dead_kn"]
    assert main["total_ll_kn"] == v2["framing"]["equilibrium"]["applied_live_kn"]
    assert main["foundation_concrete_volume_m3"] == (
        v2["rebar_takeoff"]["summary"]["concrete_by_category_m3"]["footing"]
    )
    assert {"load_per_column_kn", "footing_size_m", "strength_dead_live_kn"}.isdisjoint(main)


def test_str_calc_replays_ground_load_without_hardcoded_rate_or_room_type() -> None:
    data, v2 = _make_v2_input()
    civil = data.calc_results["civil"]
    civil.update(room_loads=[], total_dead_load_kn=1, total_live_load_kn=2,
                 additional_dead_load_kn=0, floor_count=2,
                 load_combinations={"strength_dead_only_kn": 1, "strength_dead_live_kn": 2})
    report = StructuralCalcGenerator()
    v2["framing"]["slab_on_ground_totals_kn"] = {"live_kn": 17.125}
    story: list[Any] = []
    report._append_room_loads(story, report._build_styles(), civil)
    text = " ".join(x.getPlainText() for x in story if hasattr(x, "getPlainText"))
    assert "17.125 kN" in text and "2.942" not in text and "V1" in text


def test_str_calc_prints_frozen_member_sections_and_discloses_unknown_pile_length() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    result = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 25.0}},
        architecture_geometry=_synthetic_two_storey_house(),
    )
    sections = result["updated_geometry"]["ancillary_geometry"]
    foundations = result["civil_v2"]["foundations"]
    assert len(foundations) > 1 and all(
        row["foundation_type"] == "pile_cap" for row in foundations
    )
    foundations[0]["pile_length_m"] = 8.125
    buffer = io.BytesIO()
    report = StructuralCalcGenerator()
    story: list[Any] = []
    report._append_civil_v2_summary(
        story, report._build_styles(), result["civil_v2"], sections=sections
    )
    SimpleDocTemplate(buffer).build(story)
    text = _extract_pdf_text(buffer.getvalue())
    member_text = text.split("Frozen Civil V2 member sections", 1)[1]
    framing_text, pile_text = member_text.split("Pile cap schedule", 1)
    for collection, label, width, depth in (
        ("columns_v2", "column_label", "section_width_m", "section_depth_m"),
        ("beams_v2", "beam_code", "width_m", "depth_m"),
    ):
        for row in sections[collection]:
            assert re.search(rf"(?<![\w-]){re.escape(row[label])}(?![\w-])", framing_text)
            assert f"{row[width] * 1000:g} x {row[depth] * 1000:g}" in framing_text
    assert f"{foundations[0]['pile_diameter_mm']:g}" in pile_text
    assert "8.125" in pile_text
    assert "NEEDS EVIDENCE" in pile_text
    assert "6.000" not in pile_text


@pytest.mark.asyncio
@pytest.mark.parametrize("capacity", (196.1, 20.0))
async def test_a_failed_pile_cap_is_stated_in_every_document(capacity: float) -> None:
    """The same house with a usable pile and with a pile that no cap of the largest size can use."""
    from app.services.calculators.structural_document import foundation_failures
    from app.services.generators.unbilled_work import unbilled_work
    from app.services.generators.validation_report_generator import ValidationReportGenerator
    from app.services.structure_review import failed_members
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    result = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 50.0, "foundation_mode": "pile_cap", "pile_capacity_kn": capacity}},
        architecture_geometry=_synthetic_two_storey_house(),
    )
    source = _combined_footing_input(result)
    caps = result["civil_v2"]["foundations"]
    failed = set(foundation_failures(result["civil_v2"]))
    assert failed == {row["footing_code"] for row in caps if not row["passed"]}
    assert bool(failed) is (capacity == 20.0)
    assert {name for name in failed_members(result) if name.startswith("Foundation")} == {f"Foundation {c}" for c in failed}
    piles, = [row for row in unbilled_work(source) if row["ref"] == "unbilled.pile"]
    assert piles["quantity"] == sum(row["pile_count"] for row in caps) and piles["amount"] is None
    # A saved budget without a rate book keeps the rows it was issued with, so its workbooks still open.
    for issued, listed in (([{"ref": "unbilled.drive"}], False), ([{"ref": "unbilled.pile"}], True), ([], True)):
        source.spec_json["boq_budget"] = {"scope_resolution": issued}
        assert ("unbilled.pile" in {row["ref"] for row in unbilled_work(source)}) is listed, issued
    del source.spec_json["boq_budget"]
    for code, generator in (("STR-CALC", StructuralCalcGenerator()), ("C4", FoundationPlanGenerator()),
                            ("X2", ValidationReportGenerator())):
        text = " ".join(_extract_pdf_text((await generator.generate(source)).content).split())
        for row in caps:
            if code != "X2":
                flag = " CHECK" if row["footing_code"] in failed else ""
                assert f"{row['pile_count']} piles (u={row['pile_utilization']:.2f}){flag}" in text, (code, row)
        if code != "X2":
            assert (") CHECK" in text) is bool(failed), code
        for name in failed:
            assert f"{name} " in text and "Pile load" in text, (code, name)
        assert ("Pile load" in text) is bool(failed), code
        if code == "C4":
            assert ("ASSUMED" in text) is (capacity == 196.1)
        if code == "X2":
            assert f"(Foundation Design) {'FAIL' if failed else 'PASS'}" in text


@pytest.mark.asyncio
async def test_combined_footing_axes_and_reactions_are_printed_on_both_pdfs(pytestconfig) -> None:
    from tests.helpers.run_consistency import check_bearing_from_reactions
    from tests.unit.civil.test_civil_v2_benchmarks import _combined_footing_scenario
    from tests.unit.civil.test_civil_v2_boq_parity import read_combined_boq

    for axis, mode in (("X", "auto"), ("X", "combined"), ("Y", "combined")):
        _, result = _combined_footing_scenario(axis, mode)
        source = _combined_footing_input(result)
        for pad in result["civil_v2"]["foundations"]:
            check_bearing_from_reactions(result["civil_v2"], pad)
        c4 = await FoundationPlanGenerator().generate(source)
        with pymupdf.open(stream=c4.content, filetype="pdf") as document:
            assert all(str(source.design_run_id) not in page.get_text() for page in document)
            assert str(source.design_run_id) in (document.metadata or {}).get("subject", "")
            _assert_c4_footings_at_frozen_corners(document[0], result)
        report = await StructuralCalcGenerator().generate(source)
        assert report.metadata["source_model_hash"]
        for code, pdf in (("C4", c4.content), ("STR-CALC", report.content)):
            if os.getenv("GITHUB_ACTIONS") == "true" and pytestconfig.getoption("xmlpath"):
                directory = Path(pytestconfig.getoption("xmlpath")).resolve().parent
                (directory / f"footing-{axis}-{mode}-{code}.pdf").write_bytes(pdf)
            with pymupdf.open(stream=pdf, filetype="pdf") as document:
                pages = [page for page in document if "P_svc (kN)" in " ".join(page.get_text().split())]
                assert pages
                for footing in result["civil_v2"]["foundations"]:
                    demanded = [f"{footing[key]:.3f}" for key in ("service_p_kn", "factored_pu_kn")]
                    rows = []
                    for page in pages:
                        words = page.get_text("words")
                        for word in words:
                            if word[4] == footing["footing_code"]:
                                rows.append({cell[4] for cell in words if abs(cell[1] - word[1]) < 3.0})
                    bearing = footing["bearing"]
                    peak = bearing.get("q_max_unrounded_kpa", bearing["q_max_kpa"])
                    expected = f"{peak:.2f}/{bearing['allowable_kpa']:g}"
                    assert any({*demanded, expected}.issubset(row) for row in rows), (
                        code, axis, mode, footing["footing_code"], demanded, expected, rows,
                    )
                    if footing["foundation_type"] == "combined":
                        assert any(axis in row and set(demanded).issubset(row) for row in rows)
        workbook = await read_combined_boq(source, axis)
        if os.getenv("GITHUB_ACTIONS") == "true" and pytestconfig.getoption("xmlpath"):
            directory = Path(pytestconfig.getoption("xmlpath")).resolve().parent
            (directory / f"footing-{axis}-{mode}-BOQ-CONC.xlsx").write_bytes(workbook)


def _assert_c4_footings_at_frozen_corners(page: pymupdf.Page, result: dict[str, Any]) -> None:
    scale_text = re.search(r"(?:SCALE|มาตราส่วน)\s+1:(\d+)", page.get_text())
    assert scale_text is not None
    paper_pt_per_m = 1000.0 * 72.0 / (25.4 * int(scale_text[1]))
    drawings = page.get_drawings()
    grid_lines = [item for draw in drawings if draw.get("color") == pytest.approx((.25, .48, .35), abs=1e-5)
                  for item in draw["items"] if item[0] == "l"]
    x_axes = [a.x for _, a, b in grid_lines if a.x == b.x]
    y_axes = [a.y for _, a, b in grid_lines if a.y == b.y]
    framing = result["civil_v2"]["framing"]
    assert len(x_axes) == len(framing["x_axes_m"]) and len(y_axes) == len(framing["y_axes_m"])
    origin_x = min(x_axes) - min(framing["x_axes_m"]) * paper_pt_per_m
    origin_y = max(y_axes) + min(framing["y_axes_m"]) * paper_pt_per_m
    pads = [tuple(draw["rect"]) for draw in drawings if draw.get("width") == pytest.approx(.75)
            and draw.get("fill") == pytest.approx((226 / 255, 232 / 255, 240 / 255), abs=1e-5)
            and len(draw["items"]) == 1 and draw["items"][0][0] == "re"]
    foundations = result["civil_v2"]["foundations"]
    assert len(pads) == len(foundations)
    for footing in foundations:
        xmin = origin_x + footing["x_m"] * paper_pt_per_m
        ymax = origin_y - footing["y_m"] * paper_pt_per_m
        expected = (xmin, ymax - footing["length_m"] * paper_pt_per_m,
                    xmin + footing["width_m"] * paper_pt_per_m, ymax)
        assert any(rect == pytest.approx(expected, abs=0.1 * paper_pt_per_m / 1000.0) for rect in pads), footing["footing_code"]


@pytest.mark.asyncio
async def test_owner_summary_describes_the_empty_change_order_state() -> None:
    from app.services.generators.owner_summary_generator import OwnerSummaryGenerator

    source, _ = _make_v2_input()
    result = await OwnerSummaryGenerator().generate(source)
    text = _extract_pdf_text(result.content)

    assert "PROJECT CHANGE ORDERS" in text
    assert "No change" in text
    assert not any(line.strip() == "None" for line in text.splitlines())


def test_versioned_civil_extension_keeps_the_legacy_geometry_reader_intact() -> None:
    fixture = Path(__file__).parents[2] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
    snapshot = json.loads(fixture.read_bytes())
    geometry = snapshot["architecture_geometry"]
    ids = {key: uuid.UUID(geometry[key]) for key in ("project_id", "spec_id", "design_run_id")}
    original = load_architecture_geometry_snapshot(snapshot, **ids)
    assert original is not None
    ancillary = geometry["ancillary_geometry"]
    extension: dict[str, list[Any]] = {
        key: [] for key in ("structural_grids_v2", "columns_v2", "beams_v2", "foundations_v2")
    }
    ancillary.update(extension)
    with pytest.raises(ValueError, match="Civil V2 ancillary collections"):
        load_architecture_geometry_snapshot(snapshot, **ids)
    snapshot["civil_method_version"] = CIVIL_METHOD_VERSION_V2
    restored = load_architecture_geometry_snapshot(snapshot, **ids)
    assert restored == original
    del ancillary["foundations_v2"]
    with pytest.raises(ValueError, match="Civil V2 ancillary collections"):
        load_architecture_geometry_snapshot(snapshot, **ids)


@pytest.mark.asyncio
async def test_c3_c4_and_rebar_schedule_read_civil_v2_without_hardcoded_contradictions() -> None:
    gen_in, civil_v2 = _make_v2_input()

    # 1. C3 PDF: Thai Reg. 2566 1.4D + 1.7L & NEEDS SITE DATA (NOT hardcoded 0.60 kN/m² seismic!)
    c3_res = await LoadCombinationGenerator().generate(gen_in)
    c3_text = _extract_pdf_text(c3_res.content)
    assert "1.4D + 1.7L" in c3_text
    assert "0.9D + 1.6W(uplift)" in c3_text
    assert "Site data required" in c3_text
    assert "NEEDS_SITE_DATA" not in c3_text
    assert c3_res.metadata["seismic_status"] == "NEEDS_SITE_DATA"

    # 2. C4 PDF: Displays Civil V2 grouped footings & 80 kPa basis (NOT fake 120 kPa Stiff Clay!)
    c4_res = await FoundationPlanGenerator().generate(gen_in)
    c4_text = _extract_pdf_text(c4_res.content)
    assert "Civil V2" in c4_text
    assert "80 kPa" in c4_text
    assert "120 kPa" not in c4_text
    assert "F1" in c4_text
    assert c4_res.metadata["footing_count"] == len(civil_v2["foundations"])
    schedule_text = c4_text.split("Civil V2 Foundation Schedule", 1)[1]
    for footing in civil_v2["foundations"]:
        assert footing["footing_code"] in schedule_text.split()

    # Visual ink anti-cheat: C4 page 2 body text MUST be dark ink (never #ffffff white-on-white).
    pdf_doc = pymupdf.open(stream=c4_res.content, filetype="pdf")
    assert len(pdf_doc) >= 2
    p2_spans = [
        span
        for block in pdf_doc[1].get_text("dict").get("blocks", [])
        for line in block.get("lines", [])
        for span in line.get("spans", [])
    ]
    f1_spans = [s for s in p2_spans if s.get("text", "").strip() == "F1"]
    assert f1_spans, "Expected F1 row on C4 page 2"
    assert all(int(s["color"]) < 0x404040 for s in f1_spans), f"C4 page 2 F1 ink too light: {f1_spans}"
    title_spans = [s for s in p2_spans if "Civil V2 Foundation Schedule" in s.get("text", "")]
    assert title_spans and all(int(s["color"]) < 0x404040 for s in title_spans)

    # 3. REBAR-SCHEDULE.xlsx: Reads canonical V2 rebar rows (NOT hardcoded RB9 1.20m!)
    rebar_res = await ScheduleGenerator(schedule_type="REBAR-SCHEDULE").generate(gen_in)
    wb = openpyxl.load_workbook(io.BytesIO(rebar_res.content), data_only=True)
    ws = wb.active
    assert ws is not None
    elements = [str(ws.cell(r, 2).value or "") for r in range(1, ws.max_row + 1)]
    assert any("F1 Footing Bottom X" in el for el in elements)
    assert any("Column Main" in el for el in elements)
    assert any("Beam Main" in el for el in elements)
    assert not any("F1 Footing Main (RB9)" in el for el in elements)
    expected_row_count = len(civil_v2["rebar_takeoff"]["rebar_rows"])
    data_rows = [r for r in range(1, ws.max_row + 1) if isinstance(ws.cell(r, 1).value, int)]
    assert len(data_rows) == expected_row_count
    expected_rows = civil_v2["rebar_takeoff"]["rebar_rows"]
    for idx, item in zip(data_rows, expected_rows, strict=True):
        assert ws.cell(idx, 5).value == item["qty"]
        assert ws.cell(idx, 6).value == pytest.approx(item["weight_kg"])
        note = str(ws.cell(idx, 8).value or "")
        assert "two_way" not in note and "slab_on_ground" not in note
        if "@" in str(item["remark"]):
            assert note.partition("@")[2] == item["remark"].partition("@")[2]


def test_thai_boq_forms_room_locations_and_project_wide_guard() -> None:
    from app.services.generators.thai_boq_forms import _detail_name

    rooms = {
        "r-living": "ห้องนั่งเล่น (ชั้น 1)",
        "r-bath1": "ห้องน้ำ 1 (ชั้น 1)",
        "r-bath2": "ห้องน้ำ 2 (ชั้น 2)",
    }
    # Project-wide item must NOT attach rooms[0] (Living Room)
    name_pw, _ = _detail_name(
        {
            "section": "connected_equipment",
            "description": "Water pump",
            "quantity_trace": {"r-living": 1.0},
            "price_snapshot": {
                "trace_scope": "project_wide",
                "catalog_presentation": {"code": "ELEC-WATER-PUMP"},
            },
        },
        rooms,
    )
    assert "ห้องนั่งเล่น" not in name_pw

    # Multi-bathroom sanitary fixture must list actual bathrooms, never Living Room
    name_wc, _ = _detail_name(
        {
            "section": "fixtures",
            "description": "Sanitary fixture: water_closet",
            "quantity_trace": {"r-bath1": 1.0, "r-bath2": 1.0},
            "price_snapshot": {
                "catalog_presentation": {"code": "SAN-FIXTURE-WATER_CLOSET"},
            },
        },
        rooms,
    )
    assert "ห้องน้ำ 1 (ชั้น 1)" in name_wc
    assert "ห้องน้ำ 2 (ชั้น 2)" in name_wc
    assert "ห้องนั่งเล่น" not in name_wc


def test_brief_north_direction_reply_does_not_trigger_front_orientation_correction() -> None:
    from src.ai.nlp.conversation_state import create_initial_state

    state = create_initial_state(project_id=uuid.uuid4())
    state.merged_mapping["site"]["front_orientation"] = "east"
    state.unresolved = ["north_direction"]
    prompt = state.propose_correction(
        {"site": {"front_orientation": "north"}},
        "ทิศเหนือ",
    )
    assert prompt is None
    assert state.merged_mapping["site"]["front_orientation"] == "east"
    assert state.merged_mapping["site"]["north_direction"] == "north"


@pytest.mark.parametrize(
    ("text", "unresolved", "expected_north"),
    [
        ("ทิศเหนือไม่ตรงกับหน้าบ้าน", ["north_direction"], "north"),
        ("ไม่ตรงกับหน้าบ้าน", ["north_direction"], None),
        ("ทิศเหนือไม่ตรงกับหน้าบ้าน", [], None),
    ],
)
def test_brief_negated_front_alignment_is_not_a_front_correction(
    text: str, unresolved: list[str], expected_north: str | None
) -> None:
    from src.ai.nlp.conversation_state import create_initial_state

    state = create_initial_state(project_id=uuid.uuid4())
    state.merged_mapping["site"]["front_orientation"] = "east"
    state.unresolved = unresolved

    assert state.propose_correction({"site": {"front_orientation": "north"}}, text) is None
    assert state.pending_correction is None
    assert state.merged_mapping["site"]["front_orientation"] == "east"
    assert state.merged_mapping["site"].get("north_direction") == expected_north


def test_brief_positive_front_correction_survives_a_negated_alignment_clause() -> None:
    from src.ai.nlp.conversation_state import create_initial_state

    state = create_initial_state(project_id=uuid.uuid4())
    state.merged_mapping["site"]["front_orientation"] = "east"
    state.unresolved = ["north_direction"]

    prompt = state.propose_correction(
        {"site": {"front_orientation": "south"}},
        "ทิศเหนือไม่ตรงกับหน้าบ้าน แต่หน้าบ้านหันไปทางทิศใต้",
    )

    assert prompt is not None
    assert state.pending_correction is not None
    assert state.pending_correction["new_value"] == "south"
