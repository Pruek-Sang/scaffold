"""Read Civil V2 BOQ quantities and costs across the issued document set."""

from __future__ import annotations

import io
from copy import deepcopy

import openpyxl
import pymupdf
import pytest

from app.core.money import THAI_BOQ_DEFAULT_VAT_RATE, line_total_thb, sum_thb
from app.services.calculators.quantity_evidence import (
    CIVIL_V2_QUANTITY_PREFIX,
    QuantityEvidenceError,
    resolve_quantity_evidence,
    verify_quantity_evidence_manifest,
)
from app.services.generators.base import GeneratorInput
from app.services.generators.boq_generator import BOQGenerator
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator
from app.services.generators.thai_boq_forms import DIRECT_COST, HOUSE, PR4
from tests.unit.civil.test_civil_v2_documents_readback import _make_v2_input


def _attach_v2_boq() -> GeneratorInput:
    source, _ = _make_v2_input()
    source.calc_results["architecture"] = {
        "rooms": [{"id": "living", "name": "Living Room", "area_m2": 25, "floor_number": 1}],
        "floor_count": 2,
    }
    source.calc_results["boq"] = resolve_quantity_evidence(source.calc_results, source.spec_json)
    unpriced = []
    for item in source.calc_results["boq"]["items"]:
        if item["unit"] == "kg":
            unpriced.append({
                "quantity_evidence_id": item["quantity_evidence_id"], "quantity": item["quantity"],
                "unit": item["unit"], "section": item["section"], "catalog_code": item["catalog_code"],
                "source_ids": item["quantity_source_ids"], "price_status": "UNPRICED",
                "finding": "Matching reinforcement rate is missing from the frozen price book.",
            })
            continue
        rate = {"m3": 3029.00, "m2": 529.00}[item["unit"]] if item["discipline"] == "civil" else 450.00
        amount = line_total_thb(item["quantity"], rate)
        source.boq_items.append({
            **item, "unit_price_thb": rate, "total_price_thb": amount,
            "price_snapshot": {
                "price_source_status": "VERIFIED", "unit_price": rate,
                "quantity_source_ids": item.get("quantity_source_ids", ["living"]),
                "catalog_resolution": {"code_hint": item["catalog_code"]},
            },
        })
    source.spec_json["preliminary_boq_parameter_register"] = unpriced
    return source


@pytest.mark.asyncio
async def test_civil_v2_boq_readback_matches_canonical_and_preserves_unpriced_rebar() -> None:
    source = _attach_v2_boq()
    summary = source.calc_results["civil"]["civil_v2"]["rebar_takeoff"]["summary"]
    concrete = await BOQGenerator("BOQ-CONC").generate(source)
    workbook = openpyxl.load_workbook(io.BytesIO(concrete.content), data_only=True)
    try:
        rows = [row for row in workbook["BOQ-CONC"].values if type(row[0]) is int]
        assert round(sum(row[4] for row in rows if row[5] == "m3"), 4) == summary["total_net_concrete_m3"]
        assert round(sum(row[4] for row in rows if row[5] == "kg"), 2) == summary["total_rebar_kg"]
        formwork, = [row for row in rows if row[3] == "grade_beam_formwork"]
        assert formwork[4:7] == (summary["formwork_by_category_m2"]["grade_beam"], "m2", 529.00)
        assert formwork[7] == line_total_thb(formwork[4], 529.00)
        assert sum(row[3] == "concrete" for row in rows) <= 2
        assert {row[3] for row in rows if row[5] == "kg"} == {"rebar_deformed", "rebar_round"}
        assert all(row[6] is None and row[7] == 0 and row[8] == "UNPRICED" for row in rows if row[5] == "kg")
        thai_rows = [row for row in workbook[PR4].values if type(row[0]) is int]
        assert round(sum(row[2] for row in thai_rows if row[3] == "กก."), 2) == summary["total_rebar_kg"]
        assert all(cell.data_type != "e" for sheet in workbook for row in sheet for cell in row)
    finally:
        workbook.close()

    architecture = await BOQGenerator("BOQ-ARCH").generate(source)
    workbook = openpyxl.load_workbook(io.BytesIO(architecture.content), data_only=True)
    try:
        expected_direct = sum_thb(row["total_price_thb"] for row in source.boq_items)
        expected_full = sum_thb((expected_direct, line_total_thb(expected_direct, THAI_BOQ_DEFAULT_VAT_RATE)))
        house = {row[1]: row[4] for row in workbook[HOUSE].values}
        assert house[DIRECT_COST] == expected_direct
        assert house["รวมค่าก่อสร้างประมาณการทั้งสิ้น"] == expected_full
    finally:
        workbook.close()
    owner = await OwnerSummaryGenerator().generate(source)
    with pymupdf.open(stream=owner.content, filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text().split()) for page in pdf)
    assert f"Priced BOQ Subtotal {expected_direct:,.2f}" in text
    assert f"Priced Subtotal Incl. VAT {expected_full:,.2f}" in text
    assert "Unpriced Items" in text
    assert "Grand Total" not in text and "Total Including VAT" not in text
    assert "measured structural BOQ lines pending source-backed unit rates" in text


def test_civil_v2_manifest_checks_member_quantities_and_v1_retains_legacy_slab() -> None:
    source = _attach_v2_boq()
    manifest = source.calc_results["boq"]["quantity_evidence_manifest"]
    assert not verify_quantity_evidence_manifest(manifest)
    edited = deepcopy(manifest)
    entry = next(row for row in edited["entries"] if row["evidence_id"].startswith(CIVIL_V2_QUANTITY_PREFIX))
    entry["outputs"]["quantity"] += 0.001
    assert f"{entry['evidence_id']} quantity does not reconcile" in verify_quantity_evidence_manifest(edited)

    legacy = deepcopy(source.calc_results)
    legacy.pop("boq")
    legacy["civil"].pop("civil_v2")
    result = resolve_quantity_evidence(legacy, source.spec_json)
    assert [item["quantity_evidence_id"] for item in result["items"] if item["discipline"] == "civil"] == [
        "boq.concrete.floor_slab",
    ]


@pytest.mark.asyncio
async def test_missing_or_changed_run_price_decision_cannot_export_a_false_parity() -> None:
    source = _attach_v2_boq()
    source.boq_items[1]["quantity"] += 0.01
    with pytest.raises(QuantityEvidenceError, match="differs from Civil V2 takeoff"):
        await BOQGenerator("BOQ-CONC").generate(source)
