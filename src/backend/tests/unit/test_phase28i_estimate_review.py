"""Price sources, omissions and held quantities must remain distinct on a saved run."""
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest


def _formwork_review_data():
    data = sample()
    data.spec_json["formwork_scope_version"] = 1
    members = [
        ("footing", "F1", 1.2), ("column", "C-A1", 2.24), ("grade_beam", "GB-01", 1.75),
        ("floor_beam", "B1", 2.4), ("suspended_slab", "S2", 5.4), ("slab_on_ground", "P1", 0),
    ]
    data.calc_results["civil"] = {"civil_v2": {
        "foundations": [{"footing_code": "F1", "formwork_area_m2": 1.2}],
        "rebar_takeoff": {
            "concrete_rows": [
                {"category": kind, "member_id": code, "formwork_m2": area, "floor_number": 1}
                for kind, code, area in members
            ],
            "summary": {"formwork_by_category_m2": {kind: area for kind, _, area in members}},
        },
    }}
    ref = "boq.civil_v2.formwork.grade_beam"
    data.calc_results["boq"]["items"].append({
        "quantity_evidence_id": ref, "discipline": "civil", "section": "grade_beam_formwork",
        "quantity": 1.75, "quantity_source_ids": ["GB-01:3"], "unit": "m2",
    })
    data.boq_items.append({
        **data.boq_items[0], "discipline": "civil", "quantity_evidence_id": ref,
        "description": "แบบหล่อคานคอดิน", "section": "grade_beam_formwork",
        "quantity": 1.75, "unit": "m2", "total_price_thb": Decimal("87.50"),
        "price_snapshot": {**data.boq_items[0]["price_snapshot"], "quantity_source_ids": ["GB-01:3"]},
    })
    return data


def test_formwork_reviews_members_without_pricing_twice_or_rewriting_old_runs():
    from app.services.generators.estimate_review import estimate_review

    data = _formwork_review_data()
    review = estimate_review(data)
    rows = {r["ref"]: r for r in review["scope"] if r["name"].startswith("แบบหล่อ")}
    assert len(rows) == 6
    assert all(r["amount"] is None for r in rows.values())
    assert rows["GB-01:3"]["status"] == "INCLUDED"
    assert rows["P1:6"]["status"] == "NOT_APPLICABLE"
    assert rows["P1:6"]["quantity"] == 0
    for key, expected in (("F1:1", 1.2), ("C-A1:2", 2.24), ("B1:4", 2.4), ("S2:5", 5.4)):
        assert rows[key]["status"] == "REVIEW"
        assert rows[key]["quantity"] == expected and rows[key]["unit"] == "m2"
        assert key.split(":")[0] in rows[key]["name"]
    del data.spec_json["formwork_scope_version"]
    old = estimate_review(data)
    assert review["subtotal_thb"] == old["subtotal_thb"] == 187.50
    assert review["scope_open_count"] == old["scope_open_count"] + 3
    assert not any(r["ref"] == "GB-01:3" for r in old["scope"])


@pytest.mark.parametrize("bad", [None, True, -2, float("nan"), float("inf"), 0])
def test_formwork_does_not_treat_missing_or_invalid_measurements_as_zero(bad):
    from app.services.generators.estimate_review import estimate_review

    data = _formwork_review_data()
    data.calc_results["civil"]["civil_v2"]["rebar_takeoff"]["concrete_rows"][1]["formwork_m2"] = bad
    row = next(r for r in estimate_review(data)["scope"] if r["ref"] == "C-A1:2")
    assert row["quantity"] is None and row["status"] == "UNMEASURED"


@pytest.mark.parametrize("change", ["missing_price", "wrong_members", "duplicate", "different_total", "wrong_unit", "missing_group",
                                    "missing_register", "ground_positive"])
def test_formwork_requires_traceable_quantity_before_claiming_coverage(change):
    from app.services.generators.estimate_review import estimate_review

    data = _formwork_review_data()
    takeoff = data.calc_results["civil"]["civil_v2"]["rebar_takeoff"]
    target = "GB-01:3"
    if change == "missing_price":
        data.boq_items.pop()
    elif change == "wrong_members":
        data.boq_items[-1]["price_snapshot"]["quantity_source_ids"] = ["other:3"]
    elif change == "duplicate":
        takeoff["concrete_rows"].append(dict(takeoff["concrete_rows"][2]))
    elif change == "different_total":
        takeoff["summary"]["formwork_by_category_m2"]["grade_beam"] = 2
    elif change == "wrong_unit":
        data.boq_items[-1]["unit"] = "m"
    elif change == "missing_group":
        takeoff["concrete_rows"].pop(2)
        target = "formwork.grade_beam"
    elif change == "missing_register":
        takeoff.clear()
        target = "formwork"
    else:
        target = "P1:6"
        takeoff["concrete_rows"][-1]["formwork_m2"] = 3
    row = next(r for r in estimate_review(data)["scope"] if r["ref"] == target)
    assert row["status"] in ("UNMEASURED", "REVIEW")
    assert row["amount"] is None


def test_frozen_comparisons_stay_outside_priced_amounts():
    from app.services.calculators.estimate_reference import comparison_snapshot, reference_for

    book = comparison_snapshot()
    assert not {"RCBO", "PUMP250", "AC9", "D03", "ROOF"}.intersection(book["rates"])
    source = dict(kind="rebar", catalog_code="CIV-REBAR-SD40-DB12",
                  quantity_evidence_id="rebar.12", unit="kg")
    held = dict(quantity_evidence_id="rebar.12", unit="kg", quantity=1.5)
    match = reference_for(book, held, source)
    assert match["amount"] == 51.24 and match["status"] == "REFERENCE_ONLY"
    assert reference_for(None, held, source) is None
    assert reference_for(book, dict(held, unit="tonne"), source) is None
    assert reference_for(book, held, dict(source, catalog_code="CIV-REBAR-SD50-DB12")) is None
    assert reference_for(book, held, dict(source, quantity_evidence_id="x")) is None
    assert reference_for(book, {"section": "plaster_paint", "unit": "m2", "quantity": 2}, None)["amount"] == 396
    assert reference_for(book, {"section": "roof_covering", "unit": "m2", "quantity": 2}, None) is None
    assert reference_for(book, {"section": "plaster_paint", "unit": "each", "quantity": 1}, None) is None
    assert reference_for(book, {"section": "plaster_paint", "unit": "m2", "quantity": 0}, None) is None
    book["rates"]["DB12"][1] = "0"
    assert comparison_snapshot()["rates"]["DB12"][1] == "30.56"


def sample():
    return SimpleNamespace(
        design_run_id=uuid4(),
        spec_json={"preliminary_boq_parameter_register": [{
            "discipline": "electrical", "quantity_evidence_id": "rcbo1",
            "price_status": "UNPRICED", "description": "RCBO", "quantity": 1,
            "unit": "each", "finding": "รอยืนยันรุ่น", "kind": "branch_breaker",
        }]},
        calc_results={
            "boq": {"items": [
                {"quantity_evidence_id": "a", "quantity": 2, "unit": "m", "discipline": "electrical"},
                {"quantity_evidence_id": "rcbo1", "quantity": 1, "unit": "each", "discipline": "electrical"},
                {"quantity_evidence_id": "lost", "quantity": 1, "unit": "each", "discipline": "electrical"},
            ]},
            "sanitary": {"route_measurements": {"rows": [
                {"segment_id": "P-1", "length_m": 3.7, "missing_z": 2, "length_basis": "plan_projection_only"},
            ]}},
        },
        boq_items=[{
            "quantity_evidence_id": "a", "discipline": "electrical", "description": "สายไฟ",
            "unit": "m", "quantity": 2, "unit_price_thb": 50, "total_price_thb": Decimal("100.00"),
            "price_snapshot": {"price_book_id": "book1", "price_book_item_id": "rate1",
                               "price_source_status": "PROVISIONAL", "unit_price": 50,
                               "source_meta": {"supplier": "supplier", "captured_date": "2026-01-01",
                                               "region": "TH-BANGKOK", "vat_basis": "inc_vat_7"}},
        }],
    )


def test_unpriced_wall_joint_keeps_its_evidence_without_hiding_quantity_conflicts():
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    row = data.calc_results["boq"]["items"][-1]
    row.update(discipline="architecture", section="wall_head_joint", description="รอยต่อหัวผนัง", unit="m")
    held = dict(quantity_evidence_id="lost", section=row["section"], unit="m", quantity=1,
                price_status="UNPRICED", finding="รอราคา")
    data.spec_json["preliminary_boq_parameter_register"].append(held)
    review = estimate_review(data)
    assert not review["unmatched_ids"] and not review["conflicts"] and review["priced_total_thb"] == 100
    joint, = [r for r in review["pending"] if r["ref"] == "lost"]
    assert joint["amount"] is None and joint["discipline"] == "architecture"
    held["quantity"] = 2
    assert estimate_review(data)["conflicts"] == ["lost"]


def test_pending_and_unmeasured_are_not_free_or_double_counted():
    from app.services.generators.estimate_review import estimate_review

    review = estimate_review(sample())
    assert review["priced_count"] == review["pending_count"] == 1
    assert review["pending"][0]["amount"] is None
    assert review["vat_thb"] == 0
    assert review["priced_total_thb"] == 100
    assert review["source_count"] == 3
    assert review["unmatched_ids"] == ["lost"]
    assert review["status"] == "INCOMPLETE"
    assert any(row["ref"] == "P-1" and row["quantity"] is None for row in review["scope"])
    assert review["prices"][0]["status"] == "PROVISIONAL"


def test_edition_includes_frozen_evidence_but_not_row_order():
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    first = estimate_review(data)
    data.calc_results["boq"]["items"].reverse()
    assert estimate_review(data)["edition"] == first["edition"]
    data.boq_items[0]["price_snapshot"]["price_book_id"] = "book2"
    assert estimate_review(data)["edition"] != first["edition"]
    data.boq_items[0]["price_snapshot"]["source_meta"]["vat_basis"] = "VAT_EXCLUDED"
    assert estimate_review(data)["vat_thb"] == 7.0


@pytest.mark.parametrize("change", ["duplicate", "changed_qty", "overlap", "swapped_unit"])
def test_cannot_mark_contradictory_lines_as_reconciled(change):
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    if change == "duplicate":
        data.boq_items.append(dict(data.boq_items[0]))
    if change == "changed_qty":
        data.calc_results["boq"]["items"][0]["quantity"] = 3
    if change == "overlap":
        data.spec_json["preliminary_boq_parameter_register"][0]["quantity_evidence_id"] = "a"
    if change == "swapped_unit":
        data.calc_results["boq"]["items"][0]["unit"] = "roll"
    assert estimate_review(data)["conflicts"]
