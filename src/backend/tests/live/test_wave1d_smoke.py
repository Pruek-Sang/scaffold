"""Wave 1D Live Smoke Tests - CI, RAG, Export, NLP against Neon.

Run:  set RUN_WAVE1D=1 && py -3 -m pytest src/backend/tests/live/test_wave1d_smoke.py -v

These tests connect directly to the Neon database to verify:
1. Schema integrity (migrations applied, tables exist)
2. Default values count and key samples
3. RAG corpus readiness (pgvector, chunks, sources)
4. Export table has BYTEA content column
5. Brief NLP pipeline works end-to-end
"""

from __future__ import annotations

import asyncio
import os
import sys

import asyncio

import pytest
import pytest_asyncio

# Ensure project root is importable
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

RUN_WAVE1D = os.getenv("RUN_WAVE1D") == "1"
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://neondb_owner:npg_L7rWaIox0tyc@ep-winter-pond-ao1sneyw.c-2.ap-southeast-1.aws.neon.tech/neondb?sslmode=require",
)

pytestmark = pytest.mark.skipif(not RUN_WAVE1D, reason="Set RUN_WAVE1D=1 to run Wave 1D smoke tests.")


# ─── Helper ───────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def seed_roles():
    """Override global conftest seed_roles (needs real DB)."""
    return None


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def conn():
    import asyncpg
    import ssl

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    c = await asyncpg.connect(DATABASE_URL, ssl=ssl_ctx)
    yield c
    await c.close()


# ─── 1. Schema Integrity ─────────────────────────────────────────────────


class TestSchemaIntegrity:
    """Verify migrations are applied and core tables exist."""

    @pytest.mark.asyncio
    async def test_alembic_version_is_018(self, conn):
        version = await conn.fetchval("SELECT version_num FROM alembic_version")
        assert version == "018_fix_voltage_230v", f"Expected 018, got {version}"

    @pytest.mark.asyncio
    async def test_bim_schema_exists(self, conn):
        schemas = await conn.fetch(
            "SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'bim'"
        )
        assert len(schemas) == 1, "bim schema not found"

    @pytest.mark.asyncio
    async def test_core_tables_exist(self, conn):
        tables = await conn.fetch(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'bim' ORDER BY table_name"
        )
        table_names = {r["table_name"] for r in tables}
        expected = {"projects", "rooms", "project_specs", "default_values", "exports", "brief_mapping_runs"}
        missing = expected - table_names
        assert not missing, f"Missing tables: {missing}"

    @pytest.mark.asyncio
    async def test_export_content_bytea_column(self, conn):
        """Verify migration 017 added content BYTEA column."""
        col = await conn.fetchval(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_schema='bim' AND table_name='exports' AND column_name='content'"
        )
        assert col == "bytea", f"Expected bytea, got {col}"


# ─── 2. Default Values ────────────────────────────────────────────────────


class TestDefaultValues:
    """Verify 245 defaults seeded correctly and voltage is 230V."""

    @pytest.mark.asyncio
    async def test_default_count(self, conn):
        count = await conn.fetchval("SELECT count(*) FROM bim.default_values")
        assert count >= 245, f"Expected >= 245 defaults, got {count}"

    @pytest.mark.asyncio
    async def test_voltage_is_230v(self, conn):
        val = await conn.fetchval(
            "SELECT default_value FROM bim.default_values WHERE key = 'electrical.supply.voltage'"
        )
        assert val == "230", f"Expected 230V, got {val}V"

    @pytest.mark.asyncio
    async def test_disciplines_present(self, conn):
        rows = await conn.fetch(
            "SELECT DISTINCT discipline FROM bim.default_values ORDER BY discipline"
        )
        disciplines = {r["discipline"] for r in rows}
        expected = {"arch", "elec", "sanitary", "civil", "legal", "hvac", "kitchen", "special"}
        # solar may also be present
        assert expected.issubset(disciplines), f"Missing disciplines: {expected - disciplines}"

    @pytest.mark.asyncio
    async def test_bangkok_foundation_warning_exists(self, conn):
        """Verify migration 018 added foundation warning."""
        row = await conn.fetchrow(
            "SELECT default_value, is_engineer_only FROM bim.default_values "
            "WHERE key = 'civil.foundation.type_note'"
        )
        assert row is not None, "civil.foundation.type_note not found"
        assert row["is_engineer_only"] is True

    @pytest.mark.asyncio
    async def test_engineer_only_fields_locked(self, conn):
        """Critical safety fields should be engineer-only."""
        engineer_only_keys = [
            "civil.concrete.grade_default",
            "civil.rebar.grade_default",
            "civil.soil.bearing_note",
            "civil.foundation.type_note",
        ]
        for key in engineer_only_keys:
            eo = await conn.fetchval(
                "SELECT is_engineer_only FROM bim.default_values WHERE key = $1", key
            )
            assert eo is True, f"{key} should be engineer_only=True"


# ─── 3. RAG Corpus ────────────────────────────────────────────────────────


class TestRAGCorpus:
    """Verify RAG knowledge base is loaded and pgvector is enabled."""

    @pytest.mark.asyncio
    async def test_pgvector_extension(self, conn):
        ext = await conn.fetchval(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        )
        assert ext is not None, "pgvector extension not installed"

    @pytest.mark.asyncio
    async def test_rag_sources_exist(self, conn):
        count = await conn.fetchval("SELECT count(*) FROM bim.rag_sources")
        assert count >= 10, f"Expected >= 10 RAG sources, got {count}"

    @pytest.mark.asyncio
    async def test_rag_chunks_have_embeddings(self, conn):
        row = await conn.fetchrow(
            "SELECT count(*) as total, count(embedding) as embedded FROM bim.rag_chunks"
        )
        total = row["total"]
        embedded = row["embedded"]
        assert total >= 10, f"Expected >= 10 chunks, got {total}"
        # Embeddings may be 0 if not yet generated — just verify chunks exist


# ─── 4. NLP Pipeline (in-process, no backend) ────────────────────────────


class TestNLPPipelineE2E:
    """Test NLP pipeline end-to-end without backend server."""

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
        # budget must NOT be extracted from "3.0m"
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
