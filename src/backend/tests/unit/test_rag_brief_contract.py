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
