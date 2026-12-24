"""Negative controls for BIM receipts: totals can agree even when identity does not."""
from types import SimpleNamespace

import pytest

from tests.helpers.bim_quantity_readback import _book, _fixture_groups, _site_index, _unique


def test_crossed_ids_at_equal_length_or_duplicate_items_fail():
    routes = [
        {"id": "SD-02", "from": "IC-01", "to": "IC-02", "dn_mm": 100, "length_m": 4.0},
        {"id": "SD-03", "from": "IC-02", "to": "IC-03", "dn_mm": 100, "length_m": 4.0},
    ]
    rows = [(r["id"], "น้ำทิ้ง", r["from"], r["to"], "PVC", 100, 4.0) for r in routes]
    assert _site_index(rows, routes) == {"SD-02": 1, "SD-03": 2}
    with pytest.raises(AssertionError):
        _site_index([("SD-03", *rows[0][1:]), ("SD-02", *rows[1][1:])], routes)
    with pytest.raises(AssertionError):
        _site_index([*rows, rows[-1]], routes)
    with pytest.raises(AssertionError):
        _unique([("C-01:1", 5), ("C-01:1", 6)])


def test_fixture_price_is_grouped_once():
    rows = [(1, "Sanitary fixture: shower", "sanitary", "fixtures", 2, "each", 1, 2, "PROVISIONAL", "", "A: 1; B: 1")]
    fixtures = [{"kind": "shower", "room_id": room} for room in ("A", "B")]
    assert _fixture_groups(rows, fixtures)["shower"]["row"] == 1
    with pytest.raises(AssertionError):
        _fixture_groups(rows, [fixtures[0], fixtures[0]])
    with pytest.raises(AssertionError):
        _fixture_groups(rows + rows, fixtures)
    with pytest.raises(AssertionError):
        _fixture_groups(rows, fixtures[:1])


@pytest.mark.parametrize("field", ["design_run_id", "spec_id"])
def test_rejects_schedule_from_another_run_or_spec(field):
    lineage = {"design_run_id": "A", "spec_id": "B"}
    book = {"metadata": SimpleNamespace(values=lineage.items())}
    assert _book(book, lineage) == lineage
    with pytest.raises(AssertionError):
        _book(book, {**lineage, field: "other"})
