import pytest

from src.ai.rag.brief_contract import detect_input_mode, map_brief_text
from src.ai.rag.corpus import build_knowledge_chunks
from src.ai.rag.golden_eval import load_golden_cases


@pytest.mark.parametrize("brief", ["ถนนกว้าง 6.5 เมตร ที่ดินกว้าง 10 เมตร",
                                    "road width: 6.5 m, plot width 10 m"])
def test_road_width_is_stored_separately_from_lot_width(brief: str) -> None:
    result = map_brief_text(brief)
    assert result.mapping["site"]["road_width_m"] == 6.5
    assert result.mapping["site"]["plot_width_m"] == 10
    assert result.source_status["site.road_width_m"] == "verified"


def test_route_number_and_ambiguous_width_are_not_frontage_measurements() -> None:
    for brief in ("road 304, plot width 10 m", "road width 6 m or road width 10 m"):
        result = map_brief_text(brief)
        assert "road_width_m" not in result.mapping["site"]
        assert result.source_status["site.road_width_m"] == "needs_data"


def test_brief_contract_maps_known_house_request() -> None:
    result = map_brief_text(
        "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. "
        "หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน "
        "อยากได้โมเดิร์นไทยโปร่ง ๆ มีผู้สูงอายุ"
    )

    assert result.mode == "brief"
    assert result.mapping["program"]["floor_count"] == 2
    assert result.mapping["program"]["bedroom_count"] == 3
    assert result.mapping["program"]["bathroom_count"] == 2
    assert result.mapping["program"]["budget_million_thb"] == 2.5
    assert result.mapping["site"]["land_area_sqw"] == 50
    assert result.mapping["site"]["front_orientation"] == "north"
    assert result.mapping["catalog"]["style_profile"] == "tropical_modern_thai"
    assert result.mapping["catalog"]["accessibility_profile"] == "elder_friendly"
    site = result.mapping["site"]
    assert site["plot_width_m"] is None and site["plot_depth_m"] is None
    assert site["lot_dimension_status"] == "assumed_from_area"
    assert site["lot_width"] * site["lot_depth"] == pytest.approx(200.0, abs=0.1)
    assert result.source_status["site.lot_width"] == "preliminary"
    assert result.source_status["site.lot_depth"] == "preliminary"
    assert result.source_status["site.plot_width_m"] == "needs_data"
    assert result.source_status["site.plot_depth_m"] == "needs_data"
    assert result.confidence["overall"] > 0.5


def test_mode_detection_respects_structured_input() -> None:
    assert detect_input_mode("{}", input_type="json") == "structured"
    assert detect_input_mode("short owner brief") == "brief"
    assert detect_input_mode("text", explicit_tier="detailed") == "detailed"


@pytest.mark.parametrize(
    ("choice", "expected"),
    [
        ("ติดแอร์เฉพาะห้องนอน", ["bedroom"]),
        ("ติดแอร์ห้องนอนและห้องรับแขก", ["bedroom", "living_room"]),
    ],
)
def test_explicit_ac_choice_uses_only_its_selected_room_types(
    choice: str, expected: list[str],
) -> None:
    brief = f"บ้าน 2 ชั้น 3 ห้องนอน มีห้องรับแขก ห้องกินข้าว และครัวไทย\r\n{choice}\r\nจอดรถ 1 คัน"
    assert map_brief_text(brief).mapping["program"]["ac_target_rooms"] == expected


def test_canonical_english_brief_maps_floor_roof_structure_and_site_proof() -> None:
    result = map_brief_text(
        "two-story detached house, 3 bedrooms, 2 bathrooms, facing north, "
        "50 square wah lot, 2.5 million THB budget, solar-ready roof, "
        "4 occupants, 1 parking space"
    )

    program = result.mapping["program"]
    site = result.mapping["site"]
    roof = result.mapping["roof"]
    structure = result.mapping["structure"]

    assert program["floor_count"] == 2
    assert program["bedroom_count"] == 3
    assert program["bathroom_count"] == 2
    assert program["occupant_count"] == 4
    assert program["parking_count"] == 1
    assert site["front_orientation"] == "north"
    assert site["lot_area"] == 50
    assert site["area_sqwah"] == 50
    assert site["lot_width"] > 0
    assert site["lot_depth"] > 0
    assert site["site_boundary_vertices"]
    assert roof["roof_type"] == "gable_roof"
    assert roof["roof_slope"] == 25.0
    assert roof["roof_material"] == "metal_sheet_solar_ready"
    assert structure["wall_layers"]
    assert structure["wall_thickness"] == 200.0
    assert structure["floor_thickness"] == 150.0


def test_solar_ready_brief_maps_structured_energy_inputs() -> None:
    result = map_brief_text(
        "one-story house, solar-ready on-grid, AC 8 hours/day, "
        "EV 14 kWh/day, peak sun hours 5, derate 80%, "
        "550 W panels, usable solar roof area 40 m2"
    )

    assert result.mapping["solar"] == {
        "intent": "ready",
        "system_type": "on_grid",
        "ac_hours_per_day": 8.0,
        "ev_kwh_per_day": 14.0,
        "peak_sun_hours": 5.0,
        "derate": 0.8,
        "panel_watt": 550.0,
        "roof_area_m2": 40.0,
    }


def test_explicit_no_solar_and_off_grid_are_not_conflated() -> None:
    no_solar = map_brief_text("บ้าน 1 ชั้น ไม่ติด solar")
    off_grid = map_brief_text("บ้าน 1 ชั้น ติด solar แบบ off-grid")

    assert no_solar.mapping["solar"] == {
        "intent": "none",
        "system_type": "on_grid",
    }
    assert off_grid.mapping["solar"]["intent"] == "installed"
    assert off_grid.mapping["solar"]["system_type"] == "off_grid"


def test_rag_corpus_excludes_eval_and_handoff_artifacts() -> None:
    documents, chunks = build_knowledge_chunks()

    assert documents
    assert chunks
    assert all("/qa/" not in document.source_path for document in documents)
    assert all("Handoff" not in document.source_path for document in documents)
    assert any(document.source_path.endswith("04_formula_reference_cards.md") for document in documents)
    assert any("formula" in chunk.content.lower() for chunk in chunks)


def test_golden_cases_load_from_qa_without_ingesting_as_corpus() -> None:
    cases = load_golden_cases()

    assert len(cases) >= 5
    assert cases[0].id
    assert cases[0].intent
    assert cases[0].input


def test_natural_thai_brief_keeps_customer_numbers_separate_from_defaults() -> None:
    result = map_brief_text("บ้าน 2 ชั้น 4 ห้องนอน 3 ห้องน้ำ อยู่ 6 คน งบ 6.8 ล้านบาท ที่ดิน 120 ตารางวา กว้าง 20 เมตร ลึก 24 เมตร หน้าบ้านหันทางทิศตะวันออก ถนนกว้าง 8 เมตร ทิศเหนือ 0 องศา\nจอดรถ 2 คันนอกตัวบ้านฝั่งขวา เว้นทางรถเข้าฝั่งขวา บันไดฝั่งซ้าย ครัวไทยแยกปิด ถังบำบัดด้านหลัง\nหลังคาปั้นหยา 30 องศา เมทัลชีท พื้นถึงพื้น 3.20 เมตร ฝ้าสูง 2.70 เมตร ผนังนอก 200 มม. ผนังใน 100 มม.\nระบบไฟ 3 เฟส ติดแอร์ห้องนอนและห้องรับแขก เปิดแอร์วันละ 7 ชั่วโมง ไม่ชาร์จรถไฟฟ้า\nติดตั้งโซลาร์ออนกริด แดดเต็มที่ 4.2 ชั่วโมงต่อวัน แผงละ 575 วัตต์ ประสิทธิผลระบบ 82% พื้นที่หลังคาสำหรับโซลาร์ 52 ตารางเมตร\nเฮดปั๊มน้ำ 24 เมตร ขอแบบสถาปัตย์ โครงสร้าง ไฟฟ้า ประปา และ BOQ")
    values = result.mapping
    assert result.unresolved == ["engineer_default_confirmation"]
    assert values["solar"] == {
        "intent": "installed", "system_type": "on_grid",
        "ac_hours_per_day": 7.0, "ev_kwh_per_day": 0.0, "peak_sun_hours": 4.2,
        "panel_watt": 575, "derate": 0.82, "roof_area_m2": 52,
    }
    assert values["program"]["electrical_phases"] == 3
    assert values["program"]["public_zone_partition_mode"] == "open_living_dining_closed_kitchen"
    assert values["site"]["north_direction"] == 0
    assert values["site"]["land_area_sqw"] == 120
    for field, expected in (
        ("ceiling_height_m", 2.70), ("wall_exterior_mm", 200),
        ("wall_interior_mm", 100), ("pump_head_m", 24), ("floor_to_floor_m", 3.2),
    ):
        assert values["engineering"][field] == expected


def test_no_invented_solar_area_or_load_from_land_and_unrelated_units() -> None:
    assert map_brief_text("ไม่ติดตั้งโซลาร์").mapping["solar"]["intent"] == "none"
    res = map_brief_text("ติดโซลาร์ บ้าน 90 ตารางเมตร มีแอร์ 4 เครื่อง ปั๊ม 300 วัตต์")
    assert res.mapping["solar"] == {"intent": "installed", "system_type": "on_grid"}
    assert map_brief_text("solar derate 1%").mapping["solar"]["derate"] == 0.01


def test_invalid_solar_values_are_followups_instead_of_defaults() -> None:
    result = map_brief_text("โซลาร์ เปิดแอร์วันละ 25 ชั่วโมง แผงละ 0 วัตต์ แดดเต็มที่ 0 ชั่วโมง")
    assert {"solar_input_panel_watt", "solar_input_ac_hours_per_day",
            "solar_input_peak_sun_hours"} <= set(result.unresolved)
    assert any("แผงโซลาร์" in x for x in result.follow_up_questions)


def test_switch_brief_panel_and_ev_across_turns_and_revisions() -> None:
    from uuid import uuid4

    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.nlp.spec_compiler import SpecCompiler

    compiler = SpecCompiler([])
    state = create_initial_state(uuid4())
    state.merge_turn(map_brief_text("บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ\nไฟฟ้า 1 เฟส ตู้ปลั๊กออน\nติดตั้งที่ชาร์จรถไฟฟ้า"))
    first = compiler.compile(state.merged_mapping, state.confidence)
    assert first["program"]["panel_profile"]["value"] == "thai_standard_plugon"
    assert first["program"]["has_ev"]["value"] is True
    state.merge_turn(map_brief_text("ไฟฟ้า 1 เฟส ตู้ DIN-Rail\nไม่ติดที่ชาร์จรถไฟฟ้า\nติดตั้งโซลาร์"))
    second = compiler.compile(state.merged_mapping, state.confidence, previous_spec=first)
    assert second["program"]["panel_profile"]["value"] == "full_rcbo_din_rail"
    assert second["program"]["has_ev"]["value"] is False
    assert state.merged_mapping["solar"]["intent"] == "installed"
    revised = compiler.compile({"program": {"bedroom_count": 4}}, {}, previous_spec=second)
    assert revised["program"]["panel_profile"] == second["program"]["panel_profile"]
    assert revised["program"]["has_ev"]["value"] is False
    state.merge_turn(map_brief_text("ไฟฟ้า 3 เฟส\nไม่ติดโซลาร์"))
    third = compiler.compile(state.merged_mapping, state.confidence, previous_spec=second)
    assert third["program"]["electrical_phases"]["value"] == 3
    assert "panel_profile" not in third["program"]
    assert state.merged_mapping["solar"]["intent"] == "none"
    assert "has_ev" not in map_brief_text("จอดรถไฟฟ้า 1 คัน").mapping["program"]
    assert "has_ev" not in map_brief_text("ติดตั้งที่ชาร์จรถไฟฟ้า\nไม่ติดที่ชาร์จรถไฟฟ้า").mapping["program"]


@pytest.mark.parametrize("shape", ["หลังคาทรงจั่ว", "หลังคาปั้นหยา", "หลังคาเพิงหมาแหงน"])
@pytest.mark.parametrize(("answer", "intent"), [
    ("ไม่ติดโซลาร์", "none"), ("เตรียมรองรับโซลาร์", "ready"), ("ติดตั้งโซลาร์", "installed"),
])
def test_solar_choice_matches_roof(shape: str, answer: str, intent: str) -> None:
    mapping = map_brief_text(f"{shape} {answer}").mapping
    assert mapping["solar"]["intent"] == intent
    assert mapping["roof"]["solar_ready"] is (intent != "none")
    expected = "metal_sheet" if intent == "none" else "metal_sheet_solar_ready"
    assert mapping["roof"]["material"] == mapping["roof"]["roof_material"] == expected


@pytest.mark.parametrize("cover", ["", "เมทัลชีท", "กระเบื้องคอนกรีต"])
def test_revise_solar_without_replacing_roof(cover: str) -> None:
    from uuid import uuid4

    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.nlp.spec_compiler import SpecCompiler

    state = create_initial_state(uuid4())
    compiler = SpecCompiler([])
    state.merge_turn(map_brief_text(f"บ้าน 1 ชั้น หลังคาจั่ว {cover} ติดตั้งโซลาร์ 550 W panels"))
    spec = compiler.compile(state.merged_mapping, state.confidence)
    for answer, ready in [("ไม่ติดโซลาร์", False), ("เตรียมรองรับโซลาร์", True)]:
        state.merge_turn(map_brief_text(answer))
        expected = "metal_sheet_solar_ready" if ready else "metal_sheet"
        if cover == "กระเบื้องคอนกรีต":
            expected = "concrete_tile"
        roof = state.merged_mapping["roof"]
        assert roof["solar_ready"] is ready
        assert roof["material"] == roof["roof_material"] == expected
        spec = compiler.compile(state.merged_mapping, state.confidence, previous_spec=spec)
        assert spec["roof"]["solar_ready"]["value"] is ready
        assert spec["roof"]["material"]["value"] == spec["roof"]["roof_material"]["value"] == expected
        assert "panel_watt" not in state.merged_mapping["solar"]


def test_shared_lot_units_do_not_borrow_road_or_invent_dimensions() -> None:
    from src.ai.rag.brief_contract import calculated_lot_area

    site = map_brief_text("ที่ดิน กว้าง 12 ลึก 20 เมตร ถนนหน้าบ้านกว้าง 8 เมตร").mapping["site"]
    assert (site["plot_width_m"], site["plot_depth_m"], site["road_width_m"]) == (12, 20, 8)
    assert calculated_lot_area(site) == 60
    assert "site_area_consistency" in map_brief_text("ที่ดิน 50 ตร.ว. กว้าง 12 ลึก 20 เมตร").unresolved
    for text in ("ที่ดิน 60 ตร.ว. ถนนกว้าง 8 เมตร", "ห้องกว้าง 12 ลึก 20 เมตร",
                 "ถนนกว้าง 12 ลึก 20 เมตร", "ที่ดินรูปตัวแอล กว้าง 12 ลึก 20 เมตร"):
        candidate = map_brief_text(text).mapping["site"]
        assert calculated_lot_area(candidate) is None
        assert candidate["plot_width_m"] is None


def test_rear_north_is_not_a_parking_level_or_province() -> None:
    for text in ("จอดรถ 2 คันใต้ชั้น 2", "สร้างที่ภาคเหนือ", "โรงรถใต้ห้องนอน"):
        assert map_brief_text(text).mapping["site"]["front_orientation"] is None
    site = map_brief_text("หน้าบ้านหันทิศใต้ ทิศเหนืออยู่หลังบ้าน").mapping["site"]
    assert (site["front_orientation"], site["north_direction"]) == ("south", 0)
    assert "direction_conflict" in map_brief_text("หน้าบ้านหันทิศเหนือ ทิศเหนืออยู่หลังบ้าน").unresolved
    assert "direction_conflict" in map_brief_text("หน้าบ้านหันทิศเหนือ หน้าบ้านหันทิศใต้").unresolved


@pytest.mark.parametrize("scope", ["ห้องนอนทุกห้อง", "ทุกห้องนอน", "เฉพาะห้องนอนทุกห้อง"])
def test_bedrooms_only_is_not_whole_house(scope: str) -> None:
    text = "บ้านมีห้องนั่งเล่น ห้องกินข้าว 3 ห้องนอน ติดแอร์" + scope
    assert map_brief_text(text).mapping["program"]["ac_target_rooms"] == ["bedroom"]


@pytest.mark.parametrize(("text", "expected"), [
    ("มีจุดชาร์จ EV", True), ("ไม่ติด EV", False), ("มีรถ EV", None), ("มี EV", None),
    ("จอดรถ 0 คัน", None), ("ติดตั้งที่ชาร์จรถไฟฟ้า", True), ("ไม่มีจุดชาร์จ EV", False),
])
def test_ev_is_explicit_or_absent(text: str, expected: bool | None) -> None:
    assert map_brief_text(text).mapping["program"].get("has_ev") is expected
    assert "ev_conflict" in map_brief_text("มีจุดชาร์จ EV ไม่ติด EV").unresolved


@pytest.mark.parametrize("watt", [450, 550, 575])
def test_solar_rating_must_be_per_panel(watt: int) -> None:
    from src.ai.nlp.spec_compiler import SpecCompiler

    explicit = map_brief_text(f"ติดโซลาร์ {watt} W ต่อแผง")
    spec = SpecCompiler([]).compile(explicit.mapping, explicit.confidence)
    assert spec["solar"]["panel_watt"]["value"] == watt
    assert spec["solar"]["panel_watt"]["source"] == "user"
    ambiguous = map_brief_text(f"ติดโซลาร์ {watt}W")
    assert "panel_watt" not in ambiguous.mapping["solar"]
    assert "solar_input_watt_basis" in ambiguous.unresolved
    total = map_brief_text("ติดโซลาร์กำลังรวม 5500 W จำนวน 10 แผง").mapping["solar"]
    assert "panel_watt" not in total
    assert (total["requested_total_watt"], total["requested_panel_count"]) == (5500, 10)
