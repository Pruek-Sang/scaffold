"""NLP Pipeline E2E smoke tests — no database required.

Run:  py -3 -m pytest src/backend/tests/live/test_nlp_e2e.py -v
"""

from __future__ import annotations

import sys
import os

import pytest

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


@pytest.fixture(autouse=True)
def seed_roles():
    """Override global conftest seed_roles (needs real DB)."""
    return None


class TestNLPPipelineE2E:
    """Test NLP pipeline end-to-end without backend server or database."""

    @pytest.mark.asyncio
    async def test_full_brief_extraction(self):
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        result = await pipeline.process(
            "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. "
            "หน้ากว้าง 12 ม. ลึก 16 ม. ถนนอยู่ทิศเหนือ อยู่ 4 คน "
            "งบ 2.5 ล้าน มีผู้สูงอายุ 1 คน จอดรถ 1 คัน"
        )
        m = result.mapping
        assert m["program"]["floor_count"] == 2
        assert m["program"]["bedroom_count"] == 3
        assert m["program"]["bathroom_count"] == 2
        assert m["site"]["land_area_sqw"] == 50.0
        assert m["program"]["budget_million_thb"] == 2.5
        assert m["program"]["occupant_count"] == 4

    @pytest.mark.asyncio
    async def test_engineering_extraction(self):
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        result = await pipeline.process(
            "บ้าน 2 ชั้น\nfloor-to-floor = 3.0m\nฝ้า: 2.7m\nผนังนอก: 200mm\n"
            "ถังน้ำ: 1000L\nseptic: 1500L\npump: 25m head\n"
            "soil bearing: 8 t/m²",
            explicit_tier="tier1",
        )
        eng = result.mapping.get("engineering", {})
        assert eng.get("floor_to_floor_m") == 3.0
        assert eng.get("ceiling_height_m") == 2.7
        assert eng.get("wall_exterior_mm") == 200.0
        assert eng.get("water_tank_l") == 1000.0
        assert eng.get("septic_l") == 1500.0
        assert eng.get("pump_head_m") == 25.0

    @pytest.mark.asyncio
    async def test_no_budget_false_positive(self):
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        result = await pipeline.process(
            "ชั้น 1 ถึงชั้น 2: floor-to-floor = 3.0m\nฝ้า: 2.7m\nผนังนอก: 200mm",
            explicit_tier="tier1",
        )
        assert result.mapping["program"].get("budget_million_thb") is None

    @pytest.mark.asyncio
    async def test_sq_wah_variants(self):
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        for text, expected in [
            ("ที่ดิน 80 sq.wah", 80.0),
            ("ที่ดิน 60 ตรวา", 60.0),
            ("ที่ดิน 50 วา", 50.0),
            ("ที่ดิน 100 sqw", 100.0),
        ]:
            result = await pipeline.process(f"บ้าน {text}", explicit_tier="tier1")
            assert result.mapping["site"].get("land_area_sqw") == expected, (
                f"Failed for '{text}': got {result.mapping['site'].get('land_area_sqw')}"
            )

    @pytest.mark.asyncio
    async def test_setback_calculated(self):
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        result = await pipeline.process(
            "บ้าน 2 ชั้น ที่ดิน 50 ตร.ว.", explicit_tier="tier1"
        )
        site = result.mapping["site"]
        assert site.get("setback_front_m") is not None
        assert site.get("setback_side_m") is not None
        assert site.get("setback_rear_m") is not None
        # Setbacks are dicts with {"value": N, "status": "...", "rule": "..."}
        front = site["setback_front_m"]["value"] if isinstance(site["setback_front_m"], dict) else site["setback_front_m"]
        side = site["setback_side_m"]["value"] if isinstance(site["setback_side_m"], dict) else site["setback_side_m"]
        rear = site["setback_rear_m"]["value"] if isinstance(site["setback_rear_m"], dict) else site["setback_rear_m"]
        assert front >= 2.0
        assert side >= 2.0
        assert rear >= 2.0

    @pytest.mark.asyncio
    async def test_correction_flow(self):
        import uuid
        from src.ai.nlp.conversation_state import ConversationState

        state = ConversationState(
            conversation_id=None,
            project_id=uuid.uuid4(),
            merged_mapping={
                "program": {"floor_count": 2, "bedroom_count": 3, "occupant_count": 4, "budget_million_thb": 2.5, "parking_count": 1, "bathroom_count": 2},
                "site": {"land_area_sqw": 50.0, "front_orientation": "north", "plot_width_m": 10.0, "plot_depth_m": 20.0},
                "engineering": {},
                "catalog": {"style_profile": "tropical_modern_thai"},
                "defaults": {},
                "source": {},
            }
        )
        # is_ready defaults False; recalculate after direct construction
        state.is_ready = state._check_ready()
        assert state.is_ready is True

        # Propose correction: change land area from 50 -> 60
        prompt = state.propose_correction(
            {"site": {"land_area_sqw": 60.0}}, "ที่ดิน 60 ตร.ว."
        )
        assert prompt is not None
        assert "60" in prompt
        assert state.pending_correction is not None

        # Confirm
        response = state.apply_correction("ใช่")
        assert "เรียบร้อย" in response
        assert state.merged_mapping["site"]["land_area_sqw"] == 60.0
        assert state.merged_mapping["site"]["plot_width_m"] == 10.0
        assert state.merged_mapping["site"]["plot_depth_m"] == 20.0
        assert state.is_ready is False
        assert "site_area_consistency" in state.unresolved
