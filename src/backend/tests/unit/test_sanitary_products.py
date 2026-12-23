"""Checked sanitary products: sources, a repeatable import and a choice that stays inside a new Run."""
from copy import deepcopy
import json
from uuid import UUID

from fastapi import HTTPException
import pytest

from app.schemas.brief import CardEdits
from app.services.brief_configuration import configure_turn, freeze_configuration
from app.services.sanitary_products import (
    CHOICE_FIELDS, catalogue_rows, choices, freeze_products, import_plan, price_notes, product_envelope, selected_codes,
)
from src.ai.nlp.conversation_state import create_initial_state
from src.ai.rag.brief_contract import map_brief_text
from tests.unit.test_sanitary_wall_layout import HOUSES, RULE, _clear, _designed, _rooms, _sanitary

ALTERNATIVE = {"water_closet": "SAN-PRODUCT-C13440", "lavatory": "SAN-PRODUCT-TF-0947-WT-0",
               "floor_drain": "SAN-PRODUCT-CT640Z2P-HM"}


def _stored():
    return json.loads(json.dumps(catalogue_rows()))


def test_each_value_names_a_page_or_says_that_it_is_assumed():
    for row in catalogue_rows():
        data = row["data"]
        assert not row["code"].startswith("SAN-FIXTURE") and row["kind"] == "sanitary_product"
        for cell in data["values"].values():
            assert (cell["status"] == "PUBLISHED") == (cell["source"] in data["sources"])
        assert all(s["url"].startswith("https://") for s in data["sources"].values())
        price = data["reference_price"]
        assert price is None or price["status"] == "REFERENCE_ONLY_NOT_APPROVED" and price["read_from_copy_of"]
        assert data["gaps"], "No product has a complete installation record yet"


def test_grate_section_and_shower_point_keep_their_own_sources_and_limits():
    drain = freeze_products({"floor_drain": ALTERNATIVE["floor_drain"]}, [])["floor_drain"]
    data = drain["data"]
    values = data["values"]
    assert [values[k]["value"] for k in ("width_mm", "depth_mm", "body_below_grate_mm")] == [102, 102, 51]
    drawing = data["sources"][values["body_below_grate_mm"]["source"]]
    assert drawing["url"].endswith("#page=142") and drain["model"] in drawing["title"]
    assert data["reference_price"]["source"] == "hp-143842"
    assert not any("flow" in name for name in values)
    kit = next(row for row in catalogue_rows() if row["model"] == "FFASB212-7T1500BT0")["data"]
    assert kit["selectable"] is False and kit["reference_price"] is None
    assert kit["values"]["flow_at_1_bar_l_min"]["value"] == 6.54
    assert kit["values"]["recommended_pressure_bar"]["value"] == [1, 5]
    assert any("curve" in gap for gap in kit["gaps"])


def test_a_second_import_changes_nothing():
    assert [len(rows) for rows in import_plan([]).values()] == [len(catalogue_rows()), 0, 0, 0]
    plan = import_plan(_stored())
    assert not plan["add"] and not plan["change"] and not plan["conflict"]
    assert len(plan["same"]) == len(catalogue_rows())


def test_the_plan_names_changes_and_stops_at_foreign_rows():
    rows = _stored()
    rows[0]["name"] = "old name"
    rows[1]["data"]["values"]["width_mm"]["value"] = 1
    rows[2]["kind"] = "fixture"
    plan = import_plan(rows)
    assert [(r["code"], r["changed_fields"]) for r in plan["change"]] == [(rows[0]["code"], ["name"])]
    assert {r["code"] for r in plan["conflict"]} == {rows[1]["code"], rows[2]["code"]}


@pytest.mark.asyncio
async def test_a_conflict_writes_no_row():
    from src.database.seeds.seed_sanitary_products import apply_plan

    class Session:
        async def execute(self, *args):
            raise AssertionError("A conflict may not reach the database")

    rows = _stored()[:1]
    rows[0]["kind"] = "fixture"
    with pytest.raises(ValueError, match="import stopped"):
        await apply_plan(Session(), import_plan(rows))


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_isolated_catalogue_import_guards(test_session, monkeypatch):
    from unittest.mock import AsyncMock

    from sqlalchemy import text

    from src.database.seeds.seed_sanitary_products import add_missing_agy_products, read_plan

    monkeypatch.delenv("SCAFFOLD_AGY_BOOTSTRAP", raising=False)
    with pytest.raises(RuntimeError, match="isolated AGY"):
        await add_missing_agy_products(test_session)
    monkeypatch.setenv("SCAFFOLD_AGY_BOOTSTRAP", "true")
    with pytest.raises(RuntimeError, match="isolated AGY"):
        await add_missing_agy_products(test_session)
    async with test_session.begin_nested() as tx:
        monkeypatch.setattr(test_session, "scalar", AsyncMock(return_value="scaffold_agy_test"))
        expected = len((await read_plan(test_session))["add"])
        assert await add_missing_agy_products(test_session) == expected
        assert await add_missing_agy_products(test_session) == 0
        await test_session.execute(text("UPDATE bim.catalog_entries SET name='changed' WHERE code=:code"),
                                   {"code": catalogue_rows()[0]["code"]})
        with pytest.raises(ValueError, match="manual review"):
            await add_missing_agy_products(test_session)
        await tx.rollback()


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_import_preview_and_replay_in_rollback_transaction(test_session):
    from sqlalchemy import text

    from src.database.seeds.seed_sanitary_products import apply_plan, read_plan

    async with test_session.begin_nested() as tx:
        before = await read_plan(test_session)
        assert before == await read_plan(test_session)
        assert not before["conflict"]
        assert len(before["add"]) + len(before["same"]) == len(catalogue_rows())
        assert await apply_plan(test_session, before) == len(before["add"])
        unchanged = await read_plan(test_session)
        assert len(unchanged["same"]) == len(catalogue_rows())
        assert await apply_plan(test_session, unchanged) == 0
        await test_session.execute(text("UPDATE bim.catalog_entries SET is_active=false WHERE code=:code"),
                                   {"code": catalogue_rows()[0]["code"]})
        with pytest.raises(ValueError, match="plan changed"):
            await apply_plan(test_session, unchanged)
        assert len((await read_plan(test_session))["conflict"]) == 1
        await tx.rollback()
    assert await read_plan(test_session) == before


def test_a_model_cannot_move_to_another_category():
    with pytest.raises(ValueError, match="NEEDS_CATALOG_SOURCE"):
        freeze_products({"lavatory": ALTERNATIVE["water_closet"]}, [])


def test_the_form_gets_only_codes_and_labels():
    for kind in CHOICE_FIELDS:
        assert choices(kind) and all(len(label) < 90 and "http" not in label for _, label in choices(kind))


def test_the_choice_travels_from_the_card_to_the_spec():
    path = CHOICE_FIELDS["water_closet"]
    state, text = create_initial_state(UUID(int=1)), map_brief_text("บ้านสองชั้น")
    configure_turn(state, text, CardEdits(fields={path: "SAN-PRODUCT-C13440"}))
    state.merge_turn(text)
    spec = {"program": {}}
    freeze_configuration(spec, state.configuration)
    assert selected_codes(spec["brief_configuration"]) == {"water_closet": "SAN-PRODUCT-C13440"}
    with pytest.raises(HTTPException) as error:
        configure_turn(state, map_brief_text(""), CardEdits(fields={path: "SAN-FIXTURE-WATER_CLOSET"}), preview=True)
    assert error.value.status_code == 422
    assert selected_codes(None) == selected_codes({}) == {}


def test_a_run_takes_only_the_checked_row():
    rows = _stored()
    frozen = freeze_products(ALTERNATIVE, rows)
    assert {p["origin"] for p in frozen.values()} == {"bim.catalog_entries"}
    assert {p["origin"] for p in freeze_products(ALTERNATIVE, []).values()} == {"bundled_file"}
    assert len(price_notes(frozen)) == 3
    assert price_notes(freeze_products({"water_closet": "SAN-PRODUCT-2531SC-WT-0"}, rows)) == []
    for damage in ({"is_active": False}, {"kind": "fixture"}, {"data": {}}):
        changed = [{**r, **damage} if r["code"] == "SAN-PRODUCT-C13440" else r for r in rows]
        with pytest.raises(ValueError, match="differs from the checked"):
            freeze_products(ALTERNATIVE, changed)


def _choose(source):
    for kind, product in freeze_products(ALTERNATIVE, []).items():
        source["fixture_reservations"][kind] = product_envelope(kind, product)


@pytest.mark.parametrize("house", HOUSES)
def test_other_models_change_the_layout_and_keep_the_clearances(house):
    before = _sanitary(house)
    after = _sanitary(house, RULE, _choose)
    assert _sanitary(house) == before
    for room in _rooms(house, after).values():
        if "water_closet" not in room:
            continue
        toilet, basin, drain = (room[k] for k in ("water_closet", "lavatory", "floor_drain"))
        _, _, _, wall = _clear(house, toilet["room_id"])
        assert toilet["source_ref"]["layout_check"]["meets_targets"]
        x0, y0, x1, y1 = toilet["source_ref"]["layout_body_m"]
        assert (round(x1 - x0, 3), round(y1 - y0, 3), y1) == (0.375, 0.78, pytest.approx(wall))
        # HomePro publishes the outlet of this toilet. Its inlet is unknown, so no maker's reference is claimed.
        assert toilet["source_ref"]["layout_ports"]["drain"][1] == pytest.approx(wall - 0.305)
        assert "connection_reference" not in toilet["presentation"]
        x0, y0, x1, y1 = basin["source_ref"]["layout_body_m"]
        assert (round(x1 - x0, 3), round(y1 - y0, 3)) == (0.495, 0.43)
        x0, y0, x1, y1 = drain["source_ref"]["layout_body_m"]
        assert (round(x1 - x0, 3), round(y1 - y0, 3)) == (0.102, 0.102)
        assert round((y0 + y1) / 2, 4) == drain["y_m"]


@pytest.mark.parametrize("house", HOUSES)
def test_pipes_still_reach_the_other_models(house, monkeypatch):
    import tests.unit.test_sanitary_wall_layout as layout

    chosen = _sanitary(house, RULE, _choose)
    monkeypatch.setattr(layout, "_sanitary", lambda *args, **kwargs: deepcopy(chosen))
    _, _, model = _designed(house, RULE, monkeypatch)
    assert "clear of the modelled structure" in model.source_notes[-1], model.source_notes[-1]
