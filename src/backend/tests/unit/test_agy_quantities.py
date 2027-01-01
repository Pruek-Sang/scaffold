"""BIM124 AGY review: quantities already priced versus frozen geometry."""
from decimal import Decimal

import pytest

from app.services.calculators.boq_budget import _auto_comparable_pending, build_budget
from app.services.calculators.estimate_reference import preliminary_price_data
from app.services.calculators.public_price_reference import bundled_snapshot, unbilled_price_snapshot
from app.services.generators.unbilled_work import unbilled_work
from app.services.price_review import verify_budget
from tests.unit.test_phase28i_estimate_review import sample


def _data():
    data = sample()
    data.dxf_composition = None
    data.spec_json.update(
        architecture_geometry={"floors": [], "walls": [], "openings": [], "ancillary_geometry": {}},
        public_price_reference=bundled_snapshot(),
        preliminary_price_book=preliminary_price_data(),
        preliminary_price_origin="bundled",
        unbilled_price_reference=unbilled_price_snapshot(3),
        comparable_pricing_version=1,
    )
    data.calc_results["civil"] = {"civil_v2": {"foundations": [
        {"footing_code": f"PC{i}", "pile_count": qty, "pile_safe_load_kn": 196.1}
        for i, qty in enumerate((6, 6, 5, 5, 5, 5, 5, 5, 5), 1)
    ]}}
    data.calc_results["boq"]["items"] = data.calc_results["boq"]["items"][:1]
    return data


def _receipt(data, qty, total):
    line = {**data.boq_items[0], "quantity_evidence_id": "str.p.1", "discipline": "civil",
            "unit": "pile", "kind": "pile", "quantity": qty, "unit_price_thb": total / qty if qty else None,
            "total_price_thb": total}
    data.boq_items.append(line)


def _budget(data):
    scope = unbilled_work(data)
    review = dict(conflicts=[], unmatched_ids=[], priced_total_thb=sum(float(
        row.get("total_price_thb") or 0) for row in data.boq_items), prices=[
            {"ref": row["quantity_evidence_id"], "unit": row["unit"], "quantity": row["quantity"],
             "amount": row.get("total_price_thb")} for row in data.boq_items], pending=[], scope=scope)
    result = build_budget(data, review)
    verify_budget(data, review, result)
    return {row["ref"]: row for row in result["items"]}, result["pricing_summary"]


@pytest.mark.parametrize("state", ["no_receipt", "zero_quantity", "unpriced", "raw_only"])
def test_measured_piles_are_not_a_receipt(state):
    data = _data()
    if state == "raw_only":
        data.calc_results["boq"]["items"].append(dict(quantity_evidence_id="str.p.1", quantity=47, unit="pile"))
    elif state == "zero_quantity":
        _receipt(data, 0, 0)
    elif state == "unpriced":
        _receipt(data, 47, 0)
    items, _ = _budget(data)
    assert items["unbilled.pile"]["quantity"] == 47
    assert items["unbilled.pile"]["total_price_thb"] == 287770


@pytest.mark.parametrize("paid", [1, 10, 30, 45, 47])
def test_driving_charged_once_when_project_only_covers_some_piles(paid):
    data = _data()
    paid_total = 4410 * paid + min(80500, max(28800, paid * 1920))
    _receipt(data, paid, paid_total)
    data.calc_results["boq"]["items"].append(dict(quantity_evidence_id="str.p.1", quantity=paid, unit="pile"))
    items, summary = _budget(data)
    extra = items.get("unbilled.pile", {})
    assert extra.get("quantity", 0) + paid == 47
    assert extra.get("total_price_thb", 0) + paid_total == 287770
    assert summary["pile_reconciliation"]["project_billed_count"] == paid


def test_excess_project_piles_are_flagged():
    data = _data()
    _receipt(data, 48, 48 * 4410 + 80500)
    _, summary = _budget(data)
    assert summary["pile_reconciliation"]["excess_count"] == 1
    assert not summary["pile_reconciliation"]["double_count_prevented"]


@pytest.mark.parametrize("box_count", [0, 1, 2])
def test_boxes_follow_route_not_lights(box_count):
    data = _data()
    points = [[0, 2500, 3400], [0, 4000, 3400]][:box_count]
    data.calc_results["electrical"] = {
        "coordination_devices": [{"type": "light", "id": f"L{i}"} for i in range(4)],
        "circuits": [{"circuit_id": "C-14", "branch_route": {
            "method": "ceiling_run_one_riser", "boxes": points}}],
    }
    boxes = [r for r in unbilled_work(data) if r["ref"] == "unbilled.junction_box"]
    assert sum(box["quantity"] for box in boxes) == box_count
    if boxes:
        assert boxes[0]["source_ids"] == [f"JB-14-{i + 1}" for i in range(box_count)]


@pytest.mark.parametrize("section,catalog,expected", [
    ("wiring", "ELEC-CABLE-THW-2.5MM2", "ELEC-THW-25"),
    ("wiring", "ELEC-CABLE-THW-4MM2", "ELEC-THW-40"),
    ("wiring", "ELEC-CABLE-THW-10MM2", "ELEC-THW-10"),
    ("conduit", "ELEC-CONDUIT-PVC-20MM", "ELEC-CONDUIT-PVC-20MM"),
])
def test_wire_and_conduit_rates_are_distinct(section, catalog, expected):
    result, basis = _auto_comparable_pending(
        {"unit": "m"}, {"section": section, "catalog_code": catalog}, {},
        lambda code: {"code": code}, {})
    assert result["code"] == expected
    if section == "conduit":
        assert result["material"] == Decimal("15.41")
        assert result["url"].endswith("/1067057")


def test_heater_and_installation_charged_once():
    from app.services.calculators.public_price_reference import equipment_price_snapshot

    data = _data()
    data.spec_json["equipment_price_reference"] = equipment_price_snapshot(5)
    data.calc_results["electrical"] = {"circuits": [
        {"circuit_id": "C-10", "load_type": "water_heater", "unit_power_w": 3500, "quantity": 1},
    ]}
    data.calc_results["boq"]["items"].append(
        dict(quantity_evidence_id="heater", kind="water_heater", section="connected_equipment",
             quantity=1, unit="each", quantity_source_refs=[
                 {"source_field": "electrical.circuits[C-10].quantity"}]))
    review = dict(conflicts=[], unmatched_ids=[], priced_total_thb=100, prices=[{"ref": "a"}],
                  pending=[dict(ref="heater", name="Water heater", quantity=1, unit="each",
                                status="UNPRICED")], scope=unbilled_work(data))
    budget = build_budget(data, review)
    lines = {r["ref"]: r["total_price_thb"] for r in budget["items"]}
    assert lines["heater"] == 2390
    assert lines["heater_install.C-10"] == 1140


@pytest.mark.parametrize("kind,section,unit", [
    ("door", "doors", "m2"), ("floor_finish", "floor_finish", "each"),
    ("rebar", "rebar_deformed", "m"), ("pump", "connected_equipment", "kg"),
    ("wall_type", "masonry", "m3"), ("conduit", "conduit", "each"),
])
def test_comparison_never_applies_a_rate_in_an_incompatible_unit(kind, section, unit):
    result = _auto_comparable_pending(
        {"unit": unit}, {"section": section, "kind": kind}, {},
        lambda code: {"code": code}, {})
    assert result is None


@pytest.mark.parametrize("edition, included, vat", [(2, 0, 571.43), (3, 8163.23, 0)])
def test_terrace_tax_is_included_only_for_new_runs(edition, included, vat):
    data = _data()
    if edition == 2:
        data.spec_json.pop("comparable_pricing_version")
    data.spec_json["unbilled_price_reference"] = unbilled_price_snapshot(edition)
    scope = [dict(ref="unbilled.terrace_seal", name="Terrace", quantity=36.443, unit="m2", status="REVIEW")]
    review = dict(conflicts=[], unmatched_ids=[], priced_total_thb=0, prices=[], pending=[], scope=scope)
    budget = build_budget(data, review)
    assert budget["subtotal_thb"] == 8163.23
    assert budget["vat_included_base_thb"] == included
    assert budget["vat_thb"] == vat
    verify_budget(data, review, budget)


def test_mixed_pipe_price_uses_each_diameter_and_length():
    from app.services.calculators.boq_budget import _unbilled_rate

    def rate(code):
        mat, labor = {"CMU-H": (80, 20), "CMU-1": (120, 40)}[code]
        return dict(code=code, source="test", origin="bundled", version="one", vat_basis="VAT_EXCLUDED",
                    material=Decimal(mat), labor=Decimal(labor))

    pipes = [dict(id="SW-03", material="PPR", diameter_mm=20, length_m=4),
             dict(id="SW-04", material="PPR", diameter_mm=32, length_m=6)]
    for parts in (pipes, pipes[::-1]):
        price, _ = _unbilled_rate(
            {}, unbilled_price_snapshot(3), {"ref": "unbilled.site_supply", "quantity": 10},
            rate, (Decimal(1), Decimal(1)), site_pipes={"site_supply": parts})
        assert price["material"] * 10 == 4 * 80 + 6 * 120
        assert price["labor"] * 10 == 4 * 20 + 6 * 40


def _storm(data, side=0.3, material="PVC"):
    data.calc_results["sanitary"] = {"route_measurements": {"model_hash": "h", "site_works": {
        "schema": "scaffold.sanitary_site_works/1", "model_hash": "h", "status": "DRAFTED",
        "pipes": [{"id": "RD-01", "system": "storm", "from": "RI-01", "to": "RC-01", "material": material,
                   "diameter_mm": 100, "length_m": 8.5, "points": [[0, 0, -0.35], [8.5, 0, -0.35]]}],
        "nodes": [{"id": "RI-01", "kind": "rain_inlet", "system": "storm"},
                  {"id": "RC-01", "kind": "storm_chamber", "system": "storm", "side_m": side}]}}}
    return data


def test_rain_chamber_takes_the_rate_of_its_own_size():
    items, _ = _budget(_storm(_data()))
    assert items["unbilled.site_storm_chamber"]["code"] == "C1095"
    assert items["unbilled.site_storm_chamber"]["total_price_thb"] == 132 + 40
    assert items["unbilled.site_storm"]["quantity"] == 8.5


@pytest.mark.parametrize(("change", "ref"), [
    ({"side": 0.6}, "unbilled.site_storm_chamber"), ({"material": "HDPE"}, "unbilled.site_storm")])
def test_rain_drain_of_another_size_or_material_stays_without_a_price(change, ref):
    data = _storm(_data(), **change)
    row, = [r for r in unbilled_work(data) if r["ref"] == ref]
    assert row["status"] == "EXCLUDED" and "ยังไม่รวมในงบ" in row["reason"]
    assert ref not in _budget(data)[0]


@pytest.mark.parametrize("edition", [1, 2], ids=["ed1", "ed2"])
def test_rain_drain_waits_for_a_price_in_an_older_rate_book(edition):
    data = _storm(_data())
    works = data.calc_results["sanitary"]["route_measurements"]["site_works"]
    works["pipes"].append({"id": "SD-01", "system": "drain", "from": "RI-01", "to": "RC-01", "material": "PVC",
                           "diameter_mm": 100, "length_m": 4.0, "points": [[0, 0, -0.35], [4, 0, -0.4]]})
    data.spec_json["unbilled_price_reference"] = unbilled_price_snapshot(edition)
    rows = {r["ref"]: r for r in unbilled_work(data)}
    for ref, quantity in (("unbilled.site_storm", 8.5), ("unbilled.site_storm_chamber", 1)):
        assert (rows[ref]["quantity"], rows[ref]["status"], rows[ref]["amount"]) == (quantity, "EXCLUDED", None)
        assert "ยังไม่รวมในงบ" in rows[ref]["reason"]
    assert rows["unbilled.site_drain"]["status"] == "UNPRICED"
    items, _ = _budget(data)
    assert items["unbilled.site_drain"]["total_price_thb"] > 0 and not [ref for ref in items if "storm" in ref]
    # A Run that was saved before the rain lines existed keeps its list.
    works["pipes"] = works["pipes"][1:]
    works["nodes"] = [{**node, "kind": "cleanout", "system": "drain"} for node in works["nodes"]]
    assert not [r for r in unbilled_work(data) if "storm" in r["ref"]]


def test_another_surge_device_never_lends_its_price():
    from app.services.calculators.boq_budget import _equipment_lines
    from app.services.calculators.public_price_reference import equipment_price_snapshot

    spec = {"equipment_price_reference": equipment_price_snapshot(), "comparable_pricing_version": 1}
    surge = {"model": "unlisted-spd", "name": "SPD", "place": 1,
             "breaker": {"model": "unlisted-breaker", "name": "MCB"}}
    lines, gaps = _equipment_lines(spec, {"electrical": {"surge_protection": surge}}, [], [])
    assert {"surge.spd", "surge.breaker"} <= set(gaps)
    assert not [row for row, *_ in lines if row["ref"].startswith("surge.")]


@pytest.mark.parametrize("source", [
    {"section": "fixtures", "unit": "each"}, {"kind": "window", "section": "windows", "unit": "each"},
    {"kind": "window", "section": "windows", "unit": "each", "quantity_source_ids": ["w-1"]}])
def test_a_piece_without_its_own_size_or_rate_is_not_estimated(source):
    row = {"ref": "x", "name": "x", "unit": "each", "quantity": 1}

    def rate(_code):
        return {"material": Decimal(100), "labor": Decimal(10)}

    assert _auto_comparable_pending(row, source, {}, rate, {}) is None


def test_junction_box_names_a_product_of_the_conduit_material():
    box = unbilled_price_snapshot(3)["accessories"]["unbilled.junction_box"]
    assert (box["material"], box["labor"]) == (39, 12)
    assert "PVC" in box["source"] and box["url"].endswith("/1108812")


def _pits(data, *names):
    points = [{"id": f"RAIN-PIT-R1-{name}", "point_mm": [0, 0, -100]} for name in names]
    plane = {"properties": {"drainage_hydraulics": {"conveyance": {"receiver_points": points}}}}
    ancillary = data.spec_json["architecture_geometry"].setdefault("ancillary_geometry", {})
    ancillary["roof_planes"] = [*(ancillary.get("roof_planes") or []), plane]
    return data


def test_each_roof_pit_is_listed_once_apart_from_the_chamber_and_waits_for_a_price():
    data = _pits(_storm(_data()), "F1", "F2", "F3")
    rows = {r["ref"]: r for r in unbilled_work(data)}
    pit = rows["unbilled.rain_inlet"]
    assert (pit["quantity"], pit["unit"], pit["status"]) == (3, "each", "EXCLUDED")
    assert pit["source_ids"] == ["RAIN-PIT-R1-F1", "RAIN-PIT-R1-F2", "RAIN-PIT-R1-F3"]
    assert "ยังไม่รวมในงบ" in pit["reason"] and rows["unbilled.site_storm_chamber"]["quantity"] == 1
    assert "unbilled.rain_inlet" not in _budget(data)[0]


def test_a_lot_without_a_rain_line_keeps_its_pits_and_an_older_run_keeps_its_list():
    data = _pits(_data(), "F1")
    assert [r["quantity"] for r in unbilled_work(data) if r["ref"] == "unbilled.rain_inlet"] == [1]
    data.spec_json["unbilled_price_reference"] = unbilled_price_snapshot(2)
    assert not [r for r in unbilled_work(data) if r["ref"] == "unbilled.rain_inlet"]


def test_pits_with_a_project_price_are_not_listed_as_open():
    data = _pits(_data(), "F1", "F2")
    data.boq_items = [{"quantity_evidence_id": "pit", "kind": "rain_inlet", "unit": "each", "quantity": 2,
                       "unit_price_thb": 500, "total_price_thb": 1000}]
    row, = [r for r in unbilled_work(data) if r["ref"] == "unbilled.rain_inlet"]
    assert row["status"] == "INCLUDED" and row["quantity"] == 2
