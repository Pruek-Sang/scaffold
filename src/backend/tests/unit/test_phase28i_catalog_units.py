"""Commercial units cannot be inferred from a Thai prefix or a product category."""
import json

import pytest

from src.database.scripts import parse_price_catalog_v2 as parser


@pytest.mark.parametrize(("raw", "expected"), [
    ("มว้ น", "ม้วน"), ("ม้วน", "ม้วน"), ("เมตร", "m"), ("ม.", "m"),
    ("ตนั", "ตัน"), ("ตัน", "ตัน"), ("100 ก้อน/ถุง", "100 ก้อน/ถุง"),
    ("100 ก้อน/", "100 ก้อน/"), ("มัด", "ea"), ("มัดพิเศษ", "มัดพิเศษ"),
])
def test_unit_is_not_a_prefix_match(raw, expected):
    assert parser._map_unit(raw) == expected


def test_seed_round_trip_and_unverified_price_units():
    rows = parser.parse_price_document()
    seed = json.loads(parser.OUTPUT_PATH.read_text(encoding="utf-8"))
    assert seed["items"] == rows
    items = {row["code"]: row for row in rows}
    assert len(items) == len(rows) == seed["total_items"]
    assert not any(row["unit"] == "m" and row["unit_th"] in {"ม้วน", "มว้ น"} for row in rows)
    assert not any(row["unit"] == "ตนั" for row in rows)
    bag = items["0205010101300000"]
    assert bag["unit"] == bag["unit_th"] == "100 ก้อน/ถุง"
    assert bag["source_meta"]["source_text"]["units_per_package"] == 100
    assert bag["source_meta"]["status"] == "unverified"
    for code, unit in [("0401010101500000", "ตัน"), ("0401030100400000", "ม้วน")]:
        row = items[code]
        assert row["unit"] == unit
        assert row["source_meta"]["source_text"]["raw_unit_th"] == unit
    for code in ["1301010102400000", "1303010100200000", "1501010101100000", "1505010200600000"]:
        row = items[code]
        assert row["kind"] == "construction_material"
        assert row["source_meta"]["source_text"]["classification_review_required"] is True


def test_unit_reconciliation_does_not_copy_a_different_price():
    table = {"code": "0401010101500000", "kind": "steel_material", "unit_th": "ตนั",
             "unit_price": 100, "name_th": "steel"}
    raw = dict(table, unit_th="ตัน", unit_price=125)
    assert parser._reconcile_boq_material_text(table, raw) == table
