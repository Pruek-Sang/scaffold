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
    for row in rows:
        proof = row["source_meta"]["source_text"]
        assert proof["raw_unit_th"] == row["unit_th"]
        assert row["unit_th"] not in parser.TABLE_UNIT_TEXT
        assert proof["code_line"] > 0
        assert row["source_meta"]["status"] == "unverified"
    for code, price in [("1901020103100000", 18600), ("1901020103200000", 21000),
                        ("1901020103400000", 34800), ("2006060500700000", 214.02),
                        ("2006060500800000", 266.36)]:
        assert items[code]["unit_th"] == "ชุด"
        assert items[code]["unit_price"] == price
    assert "PANASONIC" in items["2006060408200000"]["name_th"]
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


def test_display_matches_only_the_exact_catalog_record_and_preserves_stored_values():
    from app.schemas.catalog import CatalogEntryRead

    rows = json.loads(parser.OUTPUT_PATH.read_text(encoding="utf-8"))["items"]
    for item in rows:
        name = item["source_meta"]["source_text"]["table_name_th"]
        row = CatalogEntryRead.model_construct(name=name, **{
            key: item[key] for key in ("code", "kind", "unit", "discipline")
        })
        assert (row.display_name, row.display_unit) == (item["name_th"], item["unit_th"])
        assert (row.name, row.unit) == (name, item["unit"])
        row.unit = "custom"
        assert (row.display_name, row.display_unit) == (name, "custom")
        row.unit = item["unit"]
        row.name = "Local product"
        assert row.display_name == row.name


def test_unit_reconciliation_does_not_copy_a_different_price():
    table = {"code": "0401010101500000", "kind": "steel_material", "unit_th": "ตนั",
             "unit_price": 100, "name_th": "steel"}
    raw = dict(table, unit_th="ตัน", unit_price=125)
    assert parser._reconcile_boq_material_text(table, raw) == table

def test_material_groups_are_display_only_for_all_76_reconciled_source_rows():
    from collections import Counter
    from app.schemas.catalog import CatalogEntryRead

    counts = Counter()
    for item in json.loads(parser.OUTPUT_PATH.read_text(encoding="utf-8"))["items"]:
        proof = item["source_meta"]["source_text"]
        row = CatalogEntryRead.model_construct(name=proof["table_name_th"], **{
            k: item[k] for k in ("code", "unit", "kind", "discipline")
        })
        if not proof.get("classification_review_required"):
            assert row.display_group is None
            continue
        counts[row.display_group] += 1
        assert row.kind == "construction_material" and item["source_meta"]["status"] == "unverified"
        assert row.display_unit == proof["raw_unit_th"]
        assert row.display_name == item["name_th"]
        row.unit = "different-unit"
        assert row.display_group is None
        row.unit = item["unit"]
        row.name = "ปูนซีเมนต์ตัวอย่าง"
        assert row.display_group is None
    assert counts == {
        "วัสดุขัดผิว": 8, "ปูนซีเมนต์": 9, "ปูนซีเมนต์ผสม": 6, "ปูนก่อสำเร็จรูป": 2,
        "ยางมะตอย": 10, "น้ำยาประสานท่อพีวีซี": 4, "ปูนกาวซีเมนต์": 7, "ยาแนว": 2,
        "สารกันซึมผสมคอนกรีต": 7, "ซิลิโคนยาแนว": 13, "ปูนฉาบสำเร็จรูป": 8,
    }
