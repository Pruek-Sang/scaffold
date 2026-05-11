from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rag import RagChunk, RagRetrievalLog, RagSource
from app.services.rag import RagService

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("auto_apply_migrations"),
]


async def test_rag_pgvector_tables_exist(test_session: AsyncSession, auto_apply_migrations: None) -> None:
    result = await test_session.execute(
        text(
            """
            SELECT
              to_regclass('bim.rag_sources') IS NOT NULL AS sources_exists,
              to_regclass('bim.rag_chunks') IS NOT NULL AS chunks_exists,
              to_regclass('bim.rag_retrieval_log') IS NOT NULL AS log_exists,
              EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') AS vector_exists
            """
        )
    )
    row = result.mappings().one()

    assert row["sources_exists"] is True
    assert row["chunks_exists"] is True
    assert row["log_exists"] is True
    assert row["vector_exists"] is True


async def test_rag_ingest_and_keyword_retrieval(test_session: AsyncSession, auto_apply_migrations: None) -> None:
    service = RagService(test_session)
    result = await service.ingest(embedding_mode="none")

    assert result.source_count >= 15
    assert result.chunk_count >= result.source_count
    assert "src/RAG Knowledge/qa/golden_test_cases.yaml" not in result.source_paths

    source_count = (await test_session.execute(select(func.count(RagSource.id)))).scalar_one()
    chunk_count = (await test_session.execute(select(func.count(RagChunk.id)))).scalar_one()
    assert source_count >= result.source_count
    assert chunk_count >= result.chunk_count

    retrieval = await service.search(
        "ผู้สูงอายุ ห้องน้ำ stair risk assumption",
        top_k=5,
        intent="brief_mapping",
        embedding_mode="none",
    )

    assert retrieval.mode == "keyword"
    assert retrieval.hits
    assert any(hit.source_path.startswith("src/RAG Knowledge/") for hit in retrieval.hits)

    log_count = (await test_session.execute(select(func.count(RagRetrievalLog.id)))).scalar_one()
    assert log_count >= 1


async def test_rag_status_and_golden_eval_are_lightweight(
    test_session: AsyncSession,
    auto_apply_migrations: None,
) -> None:
    service = RagService(test_session)
    await service.ingest(embedding_mode="none")

    status = await service.status()
    assert status.source_count >= 15
    assert status.chunk_count >= status.source_count
    assert status.embedded_chunk_count >= 0

    eval_result = await service.run_golden_eval(max_cases=2, embedding_mode="none")
    assert eval_result.case_count == 2
    assert eval_result.passed_count + eval_result.failed_count == 2
    assert all(case.id for case in eval_result.cases)
