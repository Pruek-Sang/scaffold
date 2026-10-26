"""Source solar intent/quantity arithmetic and actual PDF limitation disclosure."""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING
import re
import unicodedata
from typing import Any

import pymupdf

from tests.helpers.report_sld_pdf import MM_PER_POINT, embedded_cap_ratios, spans, verify_sld_values


SOLAR_KINDS = {"pv_module", "solar_inverter", "solar_protection", "solar_mounting"}


def normalized(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKC", text).casefold())


def solar_warnings(solar: dict[str, Any]) -> list[dict[str, str]]:
    result = [{"source_path": f"solar.warnings[{index}]", "message": message}
              for index, message in enumerate(solar.get("warnings", []))]
    for key, flag in (("string_voc", "within_limit"), ("mppt", "within_range")):
        check = solar.get(key, {})
        if check.get(flag) is False:
            assert isinstance(check.get("warning"), str) and check["warning"], ("R16-SOLAR_SOURCE_WARNING", key)
            result.append({"source_path": f"solar.{key}.warning", "message": check["warning"]})
    assert all(isinstance(row["message"], str) and row["message"].strip() for row in result)
    return result


def solar_source_controls(document, topology, source) -> dict[str, Any]:
    solar = source.calc_results["solar"]
    intent = solar["intent"]
    assert intent in {"none", "ready", "installed"}
    assert solar["installed"] is (intent == "installed") and topology.solar["intent"] == intent
    values = verify_sld_values(document, topology, source.calc_results["electrical"])
    raw_boq = [row for row in source.calc_results["boq"]["items"] if row["kind"] in SOLAR_KINDS]
    devices = [row for row in topology.devices if row.device_id.startswith("PV-")]
    ids = {row.device_id for row in devices}
    assert len(ids) == len(devices), "R16-SOLAR_DUPLICATE_DEVICE"
    if intent == "none":
        assert solar["skipped"] is True and raw_boq == [] and ids == set()
        for page in document:
            text = normalized(page.get_text())
            assert "pvready" not in text and re.search(r"pvarray\d", text) is None, "R16-SOLAR_NONE_VISIBLE_BRANCH"
        return {"intent": intent, "installed": False, "pv_device_ids": [], "raw_solar_boq": [], "sld_values": values}
    circuits = {row["circuit_id"]: row for row in source.calc_results["electrical"]["circuits"]}
    energy = Decimal(0)
    target_ids = []
    for row in solar["target_loads"]:
        assert row["type"] == "air_conditioner" and row["source_ref"] == "electrical.circuits"
        circuit = circuits[row["circuit_id"]]
        assert circuit["type"] == "air_conditioner" and row["power_w"] == circuit["power_w"]
        daily = Decimal(str(circuit["power_w"])) * Decimal(str(row["hours_per_day"])) / Decimal(1000)
        assert abs(Decimal(str(row["daily_kwh"])) - daily) <= Decimal("0.00005")
        energy += daily
        target_ids.append(row["circuit_id"])
    assert len(target_ids) == len(set(target_ids)) > 0
    selected = set(source.spec_json.get("solar", {}).get("target_load_ids", []))
    expected_targets = {identity for identity, row in circuits.items() if row["type"] == "air_conditioner"
                        and (not selected or selected.intersection({identity, str(row.get("load_id", "")), str(row.get("name", ""))}))}
    assert set(target_ids) == expected_targets, "R16-SOLAR_SOURCE_TARGET_COMPLETENESS"
    assert abs(Decimal(str(solar["target_daily_kwh"])) - energy) <= Decimal("0.00005")
    required = energy / (Decimal(str(solar["peak_sun_hours"])) * Decimal(str(solar["derate"])))
    assert abs(Decimal(str(solar["pv_kw"])) - required) <= Decimal("0.005")
    panels = int((required * 1000 / Decimal(str(solar["panel_watt"]))).to_integral_value(rounding=ROUND_CEILING))
    assert panels == solar["panel_count"]
    area = solar["roof_area"]
    assert abs(Decimal(str(area["required_m2"])) - Decimal(str(area["panel_area_m2"]))
               - Decimal(str(area["spacing_m2"]))) <= Decimal("0.005")
    if intent == "ready":
        assert ids == {"PV-FUTURE"} and devices[0].semantic_type == "future_connection" and raw_boq == []
        edges = [row for row in topology.connections if row.from_device_id == "PV-FUTURE"]
        assert len(edges) == 1 and edges[0].line_style == "dashed" and edges[0].to_device_id == "PANEL-BUS"
    else:
        assert ids == {"PV-ARRAY", "PV-DC-ISOLATOR", "PV-INVERTER", "PV-AC-ISOLATOR", "PV-AC-PROTECTION"}
        assert {row["kind"] for row in raw_boq} == SOLAR_KINDS and len(raw_boq) == 4
        module = next(row for row in raw_boq if row["kind"] == "pv_module")
        assert module["quantity"] == panels
        for row in raw_boq:
            assert row["system"] == "solar_installed"
            if row["kind"] != "pv_module":
                assert row["quantity"] == 1
    for page in document:
        if "SCAFFOLD - SINGLE LINE DIAGRAM" in page.get_text():
            text = normalized(page.get_text())
            array = next(row for row in devices if row.device_id in {"PV-FUTURE", "PV-ARRAY"})
            assert normalized(array.label) in text, ("R16-SOLAR_VISIBLE_SOURCE_LABEL", array.label)
    return {"intent": intent, "installed": solar["installed"], "target_circuit_ids": target_ids,
            "energy_kwh": str(energy), "pv_required_kw": str(required), "panel_count": panels,
            "pv_device_ids": sorted(ids), "raw_solar_boq": raw_boq, "sld_values": values}


def solar_warning_visibility(document, solar: dict[str, Any]) -> list[dict[str, Any]]:
    raw_text, eligible_text = [], []
    for page in document:
        raw_text.append(page.get_text())
        ratios = {normalized(name): ratio for name, ratio in embedded_cap_ratios(document, page).items()}
        eligible = []
        for span in spans(page):
            if span.get("color") == 0xFFFFFF or span.get("alpha", 255) <= 0:
                continue
            font = normalized(span["font"].split("+")[-1])
            cap_mm = span["size"] * ratios.get(font, 0) * MM_PER_POINT
            if cap_mm + 1e-7 >= 2.5 and page.rect.contains(pymupdf.Rect(span["bbox"])):
                eligible.append(span["text"])
        eligible_text.append(" ".join(eligible))
    actual = normalized(" ".join(raw_text))
    readable = normalized(" ".join(eligible_text))
    return [{**row, "present_in_page_text": normalized(row["message"]) in actual,
             "readable_inside_page": normalized(row["message"]) in readable,
             "scope": "ACTUAL_PAGE_TEXT_FONT_METRIC_NOT_METADATA_OR_NATIVE_PIXEL_PROOF"}
            for row in solar_warnings(solar)]
