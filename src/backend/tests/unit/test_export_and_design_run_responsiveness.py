"""Unit tests for export cancellation on archived projects and event-loop responsiveness."""

from __future__ import annotations

import asyncio
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.services import exports as exports_module
from app.services.calculators import orchestrator as orchestrator_module
from app.services.exports import ExportService


class _FakeBackgroundExportSession:
    """Minimal async session double for ExportService.generate_all cancellation tests."""

    def __init__(self, statuses: list[str | None]) -> None:
        self._statuses = list(statuses)
        self.scalar_calls = 0
        self.rollbacks = 0
        self.commits = 0
        self.added: list[Any] = []
        self.finished_statuses: list[str] = []

    async def scalar(self, stmt: Any) -> Any:
        compiled = str(stmt)
        if "UPDATE" in compiled.upper() or "export_batches" in compiled:
            self.finished_statuses.append(compiled)
            return uuid.uuid4()
        idx = min(self.scalar_calls, len(self._statuses) - 1)
        self.scalar_calls += 1
        return self._statuses[idx]

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def commit(self) -> None:
        self.commits += 1

    def add(self, obj: Any) -> None:
        self.added.append(obj)


@pytest.mark.asyncio
async def test_background_generate_all_stops_when_project_archived(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Background export batches must stop before heavy CAD when the project is archived."""
    service = ExportService()
    project_id = uuid.uuid4()
    run_id = uuid.uuid4()
    batch_id = uuid.uuid4()

    async def _fake_load(_self: ExportService, _db: Any, _run_id: uuid.UUID) -> tuple[Any, ...]:
        return (SimpleNamespace(id=run_id, project_id=project_id),)

    def _fake_build_input(*_args: Any) -> Any:
        return SimpleNamespace(drawing_index_files=())

    rendered_codes: list[str] = []

    def _fake_render(_source: Any, doc_code: str, _export_id: uuid.UUID) -> tuple[Any, bytes, dict[str, Any]]:
        rendered_codes.append(doc_code)
        return (
            SimpleNamespace(file_format="pdf", document_name=f"Doc {doc_code}"),
            b"%PDF-1.4\n" + b"0" * 200,
            {"document_code": doc_code, "document_name": f"Doc {doc_code}"},
        )

    finish_calls: list[tuple[str, list[str]]] = []

    async def _fake_finish(
        _self: ExportService,
        _db: Any,
        _run_id: uuid.UUID,
        _batch_id: uuid.UUID,
        *,
        status: str,
        failed_codes: list[str],
    ) -> bool:
        finish_calls.append((status, list(failed_codes)))
        return True

    monkeypatch.setattr(ExportService, "_load_generation_data", _fake_load)
    monkeypatch.setattr(exports_module, "_build_generator_input", _fake_build_input)
    monkeypatch.setattr(exports_module, "_render_export", _fake_render)
    monkeypatch.setattr(ExportService, "_finish_batch", _fake_finish)

    # First two docs see active project; before the 3rd doc project is archived.
    db = _FakeBackgroundExportSession(statuses=["active", "active", "archived"])

    result = await service.generate_all(
        db,  # type: ignore[arg-type]
        run_id,
        batch_id=batch_id,
        release_read_transaction=True,
    )

    assert len(rendered_codes) == 2
    assert "FLR-PLAN-DXF" not in rendered_codes
    assert len(db.added) == 2
    assert len(result) == 2
    assert finish_calls == [("cancelled", [])]
    # Initial rollback after load + 3 per-iteration read-tx rollbacks
    assert db.rollbacks == 4
    # 2 per-file commits + 1 final cancelled commit
    assert db.commits == 3


@pytest.mark.asyncio
async def test_calculate_house_offloads_sync_calculators_from_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synchronous discipline calculators must not starve concurrent event-loop tasks."""

    def _slow_arch(_spec: dict[str, Any]) -> dict[str, Any]:
        time.sleep(0.16)
        return {"total_gfa_m2": 120.0, "warnings": []}

    def _ok_stub(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {"warnings": []}

    def _failing_hvac(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("hvac probe error")

    monkeypatch.setattr(orchestrator_module, "_calc_architecture", _slow_arch)
    monkeypatch.setattr(orchestrator_module, "_calc_sanitary", _ok_stub)
    monkeypatch.setattr(orchestrator_module, "_calc_hvac", _failing_hvac)
    monkeypatch.setattr(orchestrator_module, "_calc_earthing", _ok_stub)
    monkeypatch.setattr(orchestrator_module, "_calc_electrical", _ok_stub)
    monkeypatch.setattr(orchestrator_module, "_calc_solar", _ok_stub)
    monkeypatch.setattr(orchestrator_module, "_calc_rcd", _ok_stub)
    monkeypatch.setattr(orchestrator_module, "_calc_civil", _ok_stub)
    monkeypatch.setattr(orchestrator_module, "_calc_boq", _ok_stub)

    ticks = 0
    done = False

    async def _ticker() -> None:
        nonlocal ticks
        while not done:
            ticks += 1
            await asyncio.sleep(0.015)

    ticker_task = asyncio.create_task(_ticker())
    try:
        calc = await orchestrator_module.calculate_house({"rooms": [], "floors": 1})
    finally:
        done = True
        await ticker_task

    assert ticks >= 4, f"Event loop was blocked during calculate_house (ticks={ticks})"
    assert calc.discipline_results["architecture"] == "ok"
    assert calc.discipline_results["hvac"] == "error"
    assert calc.discipline_count == 8
