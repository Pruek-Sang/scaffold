from src.ai.rag.brief_contract import detect_input_mode, map_brief_text
from src.ai.rag.corpus import build_knowledge_chunks
from src.ai.rag.golden_eval import load_golden_cases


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
    assert "plot_width" in result.unresolved
    assert "plot_depth" in result.unresolved
    assert result.confidence["overall"] > 0.5


def test_mode_detection_respects_structured_input() -> None:
    assert detect_input_mode("{}", input_type="json") == "structured"
    assert detect_input_mode("short owner brief") == "brief"
    assert detect_input_mode("text", explicit_tier="detailed") == "detailed"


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
