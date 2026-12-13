"""Actual solar intent and calculation-warning disclosure, not PV safety approval."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from app.services.generators.pdf_fonts import THAI_FONT_CANDIDATES
from tests.helpers.report_panel_cad import recompute_panel_input
from tests.helpers.report_sld_pdf import render_actual_sld
from tests.helpers.report_solar_sld import solar_source_controls, solar_warning_visibility, solar_warnings


def _remove_warning_ink(document, solar) -> None:
    """Prepare a negative COPY; product output now legitimately has warnings."""
    warnings = solar_warnings(solar)
    for page in document:
        for row in warnings:
            for rectangle in page.search_for(row["message"]):
                page.add_redact_annot(rectangle, fill=(1, 1, 1))
        page.apply_redactions()
    assert all(not row["present_in_page_text"]
               for row in solar_warning_visibility(document, solar))


@pytest.mark.parametrize(("phase_count", "intent"), [(1, "ready"), (3, "installed")])
async def test_automatic_strings_use_every_panel_and_keep_roof_area_warning(
    tmp_path: Path, phase_count: int, intent: str
) -> None:
    # Exercise three strings independently of the default eight-hour usage.
    source = await recompute_panel_input(
        phase_count, solar_intent=intent, panels_per_string=None, ac_hours_per_day=13.5,
    )
    solar = source.calc_results["solar"]
    assert solar["target_daily_kwh"] == 48.6 and solar["pv_kw"] == 12.15
    strings = solar["string_panel_counts"]
    assert len(strings) == solar["string_count"]
    assert sum(strings) == solar["panel_count"] == 23
    assert strings == [8, 8, 7]
    assert solar["string_voc"]["within_limit"] and solar["mppt"]["within_range"]

    document, topology = await render_actual_sld(source, tmp_path)
    try:
        solar_source_controls(document, topology, source)
        warnings = solar_warning_visibility(document, solar)
        assert [row["source_path"] for row in warnings] == ["solar.warnings[0]"]
        assert "Roof area required" in warnings[0]["message"]
        assert warnings[0]["present_in_page_text"] and warnings[0]["readable_inside_page"]
    finally:
        document.close()


@pytest.mark.parametrize(("phases", "intent", "series", "expected"), [
    (1, "ready", None, [7, 7]),
    (3, "installed", None, [7, 7]),
    (3, "installed", 11, [11, 3]),
])
async def test_default_solar_demand_follows_recomputed_circuits(
    phases: int, intent: str, series: int | None, expected: list[int], tmp_path: Path,
) -> None:
    source = await recompute_panel_input(phases, solar_intent=intent, panels_per_string=series)
    solar = source.calc_results["solar"]
    loads = solar["target_loads"]
    assert [(load["power_w"], load["hours_per_day"]) for load in loads] == [(1200, 8)] * 3
    assert solar["target_daily_kwh"] == 28.8 and solar["pv_kw"] == 7.2
    assert solar["panel_watt"] == 550 and solar["panel_count"] == sum(expected) == 14
    assert solar["string_panel_counts"] == expected and solar["string_count"] == len(expected)
    assert solar["string_voc"]["within_limit"] and solar["mppt"]["within_range"]
    document, topology = await render_actual_sld(source, tmp_path)
    with document:
        solar_source_controls(document, topology, source)
        warnings = solar_warning_visibility(document, solar)
        assert len(warnings) == 1 and "Roof area required" in warnings[0]["message"]
        assert warnings[0]["present_in_page_text"] and warnings[0]["readable_inside_page"]


async def test_explicit_short_final_string_reports_mppt_minimum() -> None:
    source = await recompute_panel_input(
        3, solar_intent="installed", panels_per_string=11, ac_hours_per_day=13.5,
    )
    solar = source.calc_results["solar"]
    assert solar["target_daily_kwh"] == 48.6 and solar["panel_count"] == 23
    assert solar["string_panel_counts"] == [11, 11, 1]
    assert solar["string_voc"]["within_limit"]
    assert not solar["mppt"]["within_range"]
    assert "below MPPT min" in solar["mppt"]["warning"]


@pytest.mark.parametrize("intent", ["none", "ready", "installed"])
@pytest.mark.parametrize("audit", ["source_intent_quantities", "warning_disclosure"])
async def test_actual_solar_sld_source_and_limitations(tmp_path: Path, intent: str, audit: str):
    source = await recompute_panel_input(3, solar_intent=intent)
    document, topology = await render_actual_sld(source, tmp_path)
    try:
        controls = solar_source_controls(document, topology, source)
        warnings = solar_warning_visibility(document, source.calc_results["solar"])
        (tmp_path / "solar-readback.json").write_text(json.dumps({
            "audit": audit, "intent": intent, "controls": controls, "warnings": warnings}, indent=2), encoding="utf-8")
        if audit == "warning_disclosure":
            missing = [row for row in warnings if not row["present_in_page_text"] or not row["readable_inside_page"]]
            assert missing == [], f"R16-E601-2: actual SLD hides source solar limitations: {missing}"
    finally:
        document.close()


async def test_solar_warning_reader_does_not_accept_pdf_metadata_instead_of_visible_ink(tmp_path: Path):
    source = await recompute_panel_input(3, solar_intent="ready")
    document, _topology = await render_actual_sld(source, tmp_path)
    with document, pymupdf.open(stream=document.tobytes(), filetype="pdf") as altered:
        _remove_warning_ink(altered, source.calc_results["solar"])
        before = solar_warning_visibility(altered, source.calc_results["solar"])
        altered.set_metadata({**altered.metadata, "subject": " ".join(row["message"] for row in solar_warnings(source.calc_results["solar"]))})
        assert solar_warning_visibility(altered, source.calc_results["solar"]) == before


async def test_solar_intent_reader_rejects_missing_actual_future_label(tmp_path: Path):
    source = await recompute_panel_input(3, solar_intent="ready")
    document, topology = await render_actual_sld(source, tmp_path)
    with document, pymupdf.open(stream=document.tobytes(), filetype="pdf") as altered:
        hits = altered[0].search_for("PV READY:")
        assert len(hits) == 1
        altered[0].add_redact_annot(hits[0], fill=(1, 1, 1))
        altered[0].apply_redactions()
        with pytest.raises(AssertionError, match="R16-SOLAR_VISIBLE_SOURCE_LABEL"):
            solar_source_controls(altered, topology, source)


@pytest.mark.parametrize("size,color,readable", [(12., (0, 0, 0), True), (4.8, (0, 0, 0), False), (12., (1, 1, 1), False)])
async def test_solar_warning_reader_visible_small_and_white_controls(tmp_path: Path, size, color, readable):
    """Altered real-output copies exercise the reader, never product acceptance."""
    source = await recompute_panel_input(3, solar_intent="ready")
    document, _topology = await render_actual_sld(source, tmp_path)
    with document, pymupdf.open(stream=document.tobytes(), filetype="pdf") as altered:
        _remove_warning_ink(altered, source.calc_results["solar"])
        actual_font = next(path for path in THAI_FONT_CANDIDATES if path.is_file())
        page = altered.new_page(width=document[0].rect.width, height=document[0].rect.height)
        page.insert_font(fontname="SolarReaderControl", fontfile=str(actual_font))
        warnings = solar_warnings(source.calc_results["solar"])
        assert len(warnings) == 3
        for index, row in enumerate(warnings):
            page.insert_text((40, 50 + index*32), row["message"], fontname="SolarReaderControl", fontsize=size, color=color)
        altered.save(tmp_path / "reader-control-not-product.pdf")
        result = solar_warning_visibility(altered, source.calc_results["solar"])
        assert all(row["present_in_page_text"] for row in result)
        assert all(row["readable_inside_page"] is readable for row in result), result
