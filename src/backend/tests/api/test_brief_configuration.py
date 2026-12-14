"""RF03 opt-in contract. Exercise the same catalog and compiler as a real Brief."""

from uuid import UUID

import pytest
from httpx import AsyncClient

from app.schemas.brief import HouseReference
from app.services.brief_configuration import freeze_configuration, resolve_reference

REFERENCE = {"archetype_id": "SC-1F-MUJI", "catalog_version": "1.0.1"}


def test_only_a_pictured_selection_adds_provenance() -> None:
    spec = {"program": {"parking_count": {"value": 0, "source": "user"}}}
    freeze_configuration(spec, {})
    assert "brief_configuration" not in spec
    reference = resolve_reference(HouseReference(**REFERENCE))
    freeze_configuration(spec, {"reference": reference})
    saved = spec["brief_configuration"]["reference"]
    assert saved["status"] == "CONCEPT_REFERENCE_ONLY"
    assert saved["overrides"]["parking_count"]["value"] == 0
    assert list(spec["program"]) == ["parking_count"]
    assert "overrides" not in reference


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_reference_contract(async_client: AsyncClient, auth_headers_fixture, project_factory, test_session):
    from app.models.bim_core import Message, ProjectSpec

    project = await project_factory(name="Gallery selection")
    url = f"/api/v1/brief/projects/{project['id']}/turns"
    text = ("2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m "
            "depth 20 m facing north north aligns with front budget 2.5 million "
            "4 people parking 0 cars architecture electrical sanitary structural BOQ")
    payload = {"input": {"content": text}, "preliminary": True}
    for bad in ({"catalog_version": "old"}, {"archetype_id": "SC-2F-COMPACT"}, {"storeys": 4}):
        response = await async_client.post(url, headers=auth_headers_fixture,
            json={**payload, "reference": {**REFERENCE, **bad}})
        assert response.status_code == 422
    response = await async_client.post(url, headers=auth_headers_fixture, json={**payload, "reference": REFERENCE})
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["spec_generated"], data["unresolved"]
    assert (await test_session.get(Message, UUID(data["user_message_id"]))).content == text
    spec = (await test_session.get(ProjectSpec, UUID(data["spec_id"]))).spec_json
    assert spec["brief_configuration"]["reference"]["archetype_id"] == "SC-1F-MUJI"
    assert spec["program"]["floor_count"]["value"] == 2


# Verbatim master brief inputs. These are owner targets, not model identifiers.
EXAMPLES = [
    "บ้านชั้นเดียว สไตล์มินิมอลมูจิ 3 ห้องนอน 2 ห้องน้ำ อยู่ 3 คน พื้นที่ใช้สอย 110 ตร.ม. งบ 2.0 ล้านบาท ที่ดิน 50 ตร.ว. กว้าง 10 ลึก 20 เมตร หน้าบ้านหันทิศเหนือ ทิศเหนือตรงหน้าบ้าน ถนนหน้าบ้านกว้าง 6 เมตร จอดรถ 1 คันฝั่งซ้าย ถังบำบัดฝั่งขวา หลังคาจั่ว 24 องศา เมทัลชีท ครัวไทยแยก ติดแอร์ห้องนอนทุกห้อง เผื่อโซลาร์ ไม่ติด EV สร้างที่ภาคกลาง",
    "บ้าน 2 ชั้น สไตล์คอนเทมโพรารีปั้นหยา 4 ห้องนอน 3 ห้องน้ำ อยู่ 4 คน พื้นที่ใช้สอย 188 ตร.ม. งบ 3.2 ล้านบาท ที่ดิน 60 ตร.ว. กว้าง 12 ลึก 20 เมตร หน้าบ้านหันทิศใต้ ทิศเหนืออยู่หลังบ้าน ถนนหน้าบ้านกว้าง 8 เมตร จอดรถ 2 คันฝั่งซ้ายในตัวบ้าน ถังบำบัดฝั่งขวา หลังคาปั้นหยา 25 องศา กระเบื้องคอนกรีต ครัวไทยแยก รองรับผู้สูงอายุ ไฟ 3 เฟส ติดแอร์ห้องนอนทุกห้อง ติดโซลาร์ 550W แอร์วันละ 8 ชม. มีจุดชาร์จ EV สร้างที่ภาคเหนือ",
    "บ้าน 2 ชั้น สไตล์โมเดิร์นทรอปิคอล 4 ห้องนอน 4 ห้องน้ำ อยู่ 5 คน พื้นที่ใช้สอย 228 ตร.ม. งบ 4.5 ล้านบาท ที่ดิน 80 ตร.ว. กว้าง 16 ลึก 20 เมตร หน้าบ้านหันทิศตะวันออก ถนนหน้าบ้านกว้าง 10 เมตร จอดรถ 2 คันฝั่งขวา ถังบำบัดฝั่งซ้าย หลังคาปั้นหยา 22 องศา กระเบื้องคอนกรีต ครัวไทยแยก พื้นถึงพื้น 3.2 เมตร ฝ้าสูง 2.8 เมตร ไฟ 3 เฟส ติดโซลาร์ 550W มีจุดชาร์จ EV สร้างที่กรุงเทพฯ",
]


@pytest.mark.parametrize("mode", ["text", "cards", "mixed"])
@pytest.mark.parametrize("index", range(3))
def test_examples_reconcile_without_choosing_a_house(mode: str, index: int) -> None:
    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn, refresh_configuration
    from src.ai.nlp.conversation_state import advance_turn, create_initial_state
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    expected: dict[str, object] = {
        "program.floor_count": [1, 2, 2][index],
        "program.bedroom_count": [3, 4, 4][index],
        "program.bathroom_count": [2, 3, 4][index],
        "program.occupant_count": [3, 4, 5][index],
        "program.parking_count": [1, 2, 2][index],
        "program.parking_side": ["left", "left", "right"][index],
        "program.target_house_area_m2": [110, 188, 228][index],
        "program.budget_million_thb": [2, 3.2, 4.5][index],
        "catalog.style_profile": ["warm_minimal", "contemporary_hip", "tropical_modern_thai"][index],
        "catalog.kitchen_profile": "thai_kitchen_separate",
        "site.land_area_sqw": [50, 60, 80][index],
        "site.plot_width_m": [10, 12, 16][index],
        "site.plot_depth_m": 20,
        "site.road_width_m": [6, 8, 10][index],
        "site.front_orientation": ["north", "south", "east"][index],
        "site.wastewater_tank_side": ["right", "right", "left"][index],
        "program.has_ev": index != 0,
        "solar.intent": "ready" if not index else "installed",
        "roof.slope": [24, 25, 22][index],
        "roof.type": "hip_roof" if index else "gable_roof",
    }
    if index != 2:
        expected["program.ac_target_rooms"] = ["bedroom"]
        expected["site.north_direction"] = 0
    if index == 1:
        expected["catalog.accessibility_profile"] = "elder_friendly"
        expected["program.parking_integration"] = "integrated"
    if index == 2:
        expected.update({"engineering.floor_to_floor_m": 3.2, "engineering.ceiling_height_m": 2.8})
    state = create_initial_state(UUID(int=3))
    text = "" if mode == "cards" else EXAMPLES[index]
    result = map_brief_text(text)
    if mode != "text":
        fields = expected if mode == "cards" else {"program.occupant_count": expected["program.occupant_count"]}
        configure_turn(state, result, CardEdits(fields=fields))
    advance_turn(state, result, text)
    if mode != "text":
        refresh_configuration(state)
    assert "parking_area_basis" in state.unresolved
    assert "reference" not in state.configuration
    spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    for path, value in expected.items():
        section, key = path.split(".")
        assert spec[section][key]["value"] == value, path


def test_card_confirmation_changes_one_field_and_keeps_zero_and_false() -> None:
    from fastapi import HTTPException

    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn
    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(UUID(int=1))
    state.merge_turn(map_brief_text("บ้าน 3 ห้องนอน งบ 3.2 ล้านบาท"))
    edits = CardEdits(fields={"program.bedroom_count": 4, "program.parking_count": 0, "program.has_ev": False})
    with pytest.raises(HTTPException) as clash:
        configure_turn(state, map_brief_text("5 ห้องนอน"), edits)
    assert clash.value.status_code == 409
    edits.resolved = ["program.bedroom_count"]
    configure_turn(state, map_brief_text("5 ห้องนอน"), edits, preview=True)
    program = state.merged_mapping["program"]
    assert program["bedroom_count"] == 4 and program["budget_million_thb"] == 3.2
    assert program["parking_count"] == 0 and program["has_ev"] is False
    for key, value in [("program.has_ev", 0), ("site.road_width_m", False), ("engineering.engineer_ack", True)]:
        with pytest.raises(HTTPException):
            configure_turn(state, map_brief_text(""), CardEdits(fields={key: value}))
