"""Offline regression controls for the RF00 boundary. No production credentials."""
from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import brief
from app.services import package_bundles as bundles
from app.services.rag.client import RagClientError
from src.ai.nlp.gemini_extractor import GeminiExtractor
from src.ai.nlp.pipeline import NlpPipeline


@pytest.mark.parametrize("case", ["ok", "malformed", "quota", "timeout", "unavailable"])
async def test_provider_one_attempt(case: str) -> None:
    extractor = GeminiExtractor(api_key="offline-fixture")
    model = Mock()
    if case == "ok":
        model.generate_content.return_value.text = '{"plot_width": 12, "plot_depth": null}'
    elif case == "malformed":
        model.generate_content.return_value.text = "{"
    else:
        model.generate_content.side_effect = {
            "quota": RuntimeError("quota"),
            "timeout": TimeoutError(),
            "unavailable": OSError("503"),
        }[case]
    with patch.object(extractor, "_client", SimpleNamespace(models=model)):
        result = await extractor.extract("synthetic site", ["plot_width"])
    assert result == ({"plot_width": 12} if case == "ok" else {})
    assert extractor.TIMEOUT_SECONDS == 10
    model.generate_content.assert_called_once()
    args = model.generate_content.call_args.kwargs
    assert args["model"] == "gemini-2.0-flash-lite"
    assert "synthetic site" in args["contents"]


@pytest.mark.parametrize("injected", [None, "offline-fixture"])
async def test_unavailable_key_or_sdk_falls_back(
    injected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delitem(sys.modules, "google.genai", raising=False)
    monkeypatch.setitem(sys.modules, "google", None)
    extractor = GeminiExtractor(api_key=injected)
    with patch.object(extractor, "_call_gemini", new_callable=AsyncMock) as provider:
        assert await extractor.extract("synthetic") == {}
        provider.assert_not_awaited()


@pytest.mark.parametrize(("text", "tier", "calls"), [
    ("office building", None, 1),
    ("office building", "tier1", 0),
    ("office building", "tier2", 0),
    ("บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว.", None, 0),
])
async def test_tier_boundary(text: str, tier: str | None, calls: int) -> None:
    pipeline = NlpPipeline(enable_gemini=True)
    spy = AsyncMock(return_value={})
    with patch.object(pipeline, "_get_gemini_extractor", return_value=SimpleNamespace(extract=spy)):
        await pipeline.process(text, explicit_tier=tier)
    assert spy.await_count == calls


@pytest.mark.parametrize("status", [403, 429])
async def test_rejected_before_message_or_provider(status: int) -> None:
    user, project = Mock(id=uuid4()), Mock(id=uuid4())
    payload = Mock(input=SimpleNamespace(type="text", explicit_tier=None, content="synthetic"))
    db = AsyncMock()
    decision = SimpleNamespace(allowed=False, status_code=status, block_reason="denied")
    with (
        patch.object(brief, "AIGovernanceService") as service,
        patch.object(brief, "_get_pipeline") as get_pipeline,
        patch.object(brief, "_search_rag_for_brief", new_callable=AsyncMock) as search,
    ):
        evaluate = AsyncMock(return_value=decision)
        service.return_value.evaluate_request = evaluate
        with pytest.raises(HTTPException) as exc:
            await brief.create_brief_turn(Mock(), payload, project, db, user)
        assert exc.value.status_code == status
        evaluate.assert_awaited_once()
        assert evaluate.await_args is not None
        assert evaluate.await_args.kwargs["prompt_tokens"] == 2
        assert evaluate.await_args.kwargs["project_id"] == project.id
        get_pipeline.assert_not_called()
        search.assert_not_awaited()
        db.add.assert_not_called()
        db.flush.assert_not_awaited()


async def test_rag_503_does_not_retry_locally() -> None:
    gateway = Mock(search=AsyncMock(side_effect=RagClientError(503, "offline")))
    with (
        patch.object(brief, "_get_rag_client_for_brief", return_value=gateway),
        patch.object(brief, "RagService") as local,
    ):
        with pytest.raises(HTTPException) as exc:
            await brief._search_rag_for_brief("example", uuid4(), Mock(), AsyncMock(), "synthetic")
        assert exc.value.status_code == 503
        gateway.search.assert_awaited_once()
        assert gateway.search.await_args.kwargs["embedding_mode"] == "none"
        assert gateway.search.await_args.kwargs["top_k"] == 5
        assert gateway.search.await_args.kwargs["user_jwt"] == "synthetic"
        local.assert_not_called()


async def test_owner_cannot_fetch_engineer_zip_without_permission() -> None:
    db = AsyncMock()
    with pytest.raises(bundles.PackageBundleError) as exc:
        await bundles.build_project_package(db, uuid4(), "engineer", {"Project Owner"})
    assert exc.value.status_code == 403
    db.execute.assert_not_awaited()


@pytest.mark.parametrize("audience", ["owner", "preview"])
async def test_empty_zip_is_not_delivered(audience: str) -> None:
    project_id, run_id = uuid4(), uuid4()
    with (
        patch.object(bundles, "_get_project_or_error", return_value=Mock(id=project_id)),
        patch.object(bundles, "_get_latest_design_run_or_error", return_value=Mock(id=run_id)),
        patch.object(bundles, "_load_export_map", return_value={}) as read_exports,
    ):
        with pytest.raises(bundles.PackageBundleError) as exc:
            await bundles.build_project_package(AsyncMock(), project_id, audience, {"Project Owner"})
        assert exc.value.status_code == 409
        assert read_exports.call_args.args[1] == run_id


@pytest.mark.parametrize(("found", "draft", "audience", "refusal"), [
    (None, None, "preview", (404, "run_not_found")),
    ("failed", None, "preview", (409, "run_not_completed")),
    ("completed", "held", "owner", (409, "draft_not_promoted")),
    ("completed", "held", "preview", None),
    ("completed", "promoted", "owner", None),
    ("completed", None, "owner", None),
])
async def test_zip_uses_the_requested_run_and_never_issues_a_draft(
    found: str | None, draft: str | None, audience: str, refusal: tuple[int, str] | None,
) -> None:
    run = None if found is None else SimpleNamespace(id=uuid4(), spec_id=uuid4(), status=found)
    rows = Mock()
    rows.scalars.return_value.first.return_value = run
    db = Mock(execute=AsyncMock(return_value=rows), scalar=AsyncMock(return_value=draft))
    project_id, run_id = uuid4(), uuid4()
    with (
        patch.object(bundles, "_get_project_or_error", return_value=Mock(id=project_id)),
        patch.object(bundles, "_get_latest_design_run_or_error") as latest,
        patch.object(bundles, "_load_export_map", return_value={}) as read_exports,
    ):
        with pytest.raises(bundles.PackageBundleError) as exc:
            await bundles.build_project_package(db, project_id, audience, {"Project Owner"}, run_id)
    latest.assert_not_called()
    assert {project_id, run_id} <= set(db.execute.await_args.args[0].compile().params.values())
    if refusal:
        assert (exc.value.status_code, exc.value.code) == refusal
        read_exports.assert_not_called()
    else:
        assert exc.value.code in {"preview_empty", "package_incomplete"}
        assert run is not None and read_exports.call_args.args[1] == run.id


async def test_owner_zip_rejects_one_missing_document() -> None:
    required = bundles.PACKAGE_DOCUMENT_CODES["owner"]
    assert len(required) > 1
    content = b"x" * (bundles.MIN_PACKAGE_EXPORT_CONTENT_BYTES + 1)
    available = {
        code: SimpleNamespace(content=content, file_size_bytes=len(content))
        for code in required[:-1]
    }
    with (
        patch.object(bundles, "_get_project_or_error", return_value=Mock(id=uuid4())),
        patch.object(bundles, "_get_latest_design_run_or_error", return_value=Mock(id=uuid4())),
        patch.object(bundles, "_load_export_map", return_value=available),
    ):
        with pytest.raises(bundles.PackageBundleError) as exc:
            await bundles.build_project_package(AsyncMock(), uuid4(), "owner", {"Project Owner"})
    assert exc.value.status_code == 409
    assert exc.value.code == "package_incomplete"
    assert exc.value.missing_codes == [required[-1]]


async def test_local_brief_retrieval_keeps_project_and_user() -> None:
    project_id, user_id = uuid4(), uuid4()
    with (
        patch.object(brief, "_get_rag_client_for_brief", return_value=None),
        patch.object(brief, "RagService") as local,
    ):
        search = AsyncMock(return_value=Mock(hits=[]))
        local.return_value.search = search
        await brief._search_rag_for_brief("example", project_id, Mock(id=user_id), AsyncMock())
        search.assert_awaited_once()
        assert search.await_args is not None
        assert search.await_args.kwargs["project_id"] == project_id
        assert search.await_args.kwargs["user_id"] == user_id
        assert search.await_args.kwargs["embedding_mode"] == "none"
