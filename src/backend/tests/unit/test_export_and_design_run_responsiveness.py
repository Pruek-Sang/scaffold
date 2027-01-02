"""Unit tests for export cancellation on archived projects and event-loop responsiveness."""

from __future__ import annotations

import asyncio
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.dialects import postgresql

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
        # The counts that the run recorded. An older run has none.
        self.recorded: Any = SimpleNamespace(calc_count=None, priced_count=None, mep_counts=None)
        self.statements: list[Any] = []

    async def execute(self, stmt: Any) -> Any:
        self.statements.append(stmt)
        return SimpleNamespace(one_or_none=lambda: self.recorded)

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


async def _check_lost_rows_are_refused(monkeypatch: pytest.MonkeyPatch, rendered: list[str]) -> None:
    """Refuse lost rows or a vanished run. Keep legacy runs without recorded counts readable."""
    run_id = uuid.uuid4()
    tables = {
        "electrical_circuits": "electrical_circuits", "electrical_devices": "electrical_device_placements",
        "sanitary_fixtures": "plumbing_fixture_placements", "sanitary_segments": "plumbing_segments",
    }
    counts = {**dict.fromkeys(tables, 2), "electrical_placement_issues": 7}
    calc: list[Any] = []
    priced: list[Any] = []
    geometry: dict[str, list[Any]] = {}

    async def load(_self: ExportService, _db: Any, _run_id: uuid.UUID) -> tuple[Any, ...]:
        return (SimpleNamespace(id=run_id, project_id=uuid.uuid4()), None, [], calc, priced, geometry, 1)

    monkeypatch.setattr(ExportService, "_load_generation_data", load)

    def session(calc_count: Any, priced_count: Any, mep_counts: Any) -> _FakeBackgroundExportSession:
        # An archived project ends an accepted batch before its first document.
        db = _FakeBackgroundExportSession(statuses=["archived"])
        db.recorded = SimpleNamespace(calc_count=calc_count, priced_count=priced_count, mep_counts=mep_counts)
        return db

    async def batch(db: Any) -> Any:
        return await ExportService().generate_all(db, run_id, release_read_transaction=True)

    async def single(db: Any) -> Any:
        return await ExportService().generate_one(db, run_id, "BOQ-ARCH")

    def restore() -> None:
        calc[:] = [object()] * 9
        priced[:] = [object()] * 3
        geometry.update({table: [object()] * 2 for table in tables.values()})

    rendered.clear()
    restore()
    complete = session(9, 3, counts)
    assert await batch(complete) == []
    assert complete.scalar_calls == 1
    statement = complete.statements[0].compile(dialect=postgresql.dialect())
    query = str(statement)
    # The same run is checked even while its draft is being reviewed.
    assert "result_summary" in query and "layout_drafts" not in query and "input_snapshot" not in query
    keys = set(statement.params.values())
    assert {"calc_result_count", "boq_priced_row_count", "mep_materialized"} <= keys
    assert "boq_item_count" not in keys

    for label, rows in (
        ("calculation results 8/9", calc), ("priced BOQ rows 2/3", priced),
        ("electrical circuits 1/2", geometry["electrical_circuits"]),
        ("electrical devices 1/2", geometry["electrical_device_placements"]),
        ("sanitary fixtures 1/2", geometry["plumbing_fixture_placements"]),
        ("sanitary segments 1/2", geometry["plumbing_segments"]),
    ):
        rows.pop()
        refused = rf"RUN_SOURCE_ROWS_LOST.*\({label}\).*Use the files already issued"
        for issue in (batch, single):
            db = session(9, 3, counts)
            with pytest.raises(ValueError, match=refused):
                await issue(db)
            assert (db.scalar_calls, db.commits, db.added) == (0, 0, [])
        rows.append(object())

    # A missing run must never be treated as a legacy summary with unknown counts.
    for issue in (batch, single):
        db = session(9, 3, counts)
        db.recorded = None
        with pytest.raises(ValueError, match=rf"DesignRun {run_id} not found"):
            await issue(db)
        assert (db.scalar_calls, db.commits, db.added) == (0, 0, [])

    # Nothing is left of these runs, but no usable count proves a loss.
    calc.clear()
    priced.clear()
    geometry.clear()
    for calc_count, priced_count, mep_counts in (
        (None, None, None), (None, None, {}), ("9", "3", {"electrical_devices": "2"}),
        (True, True, []), (0, 0, dict.fromkeys(tables, 0)),
    ):
        assert await batch(session(calc_count, priced_count, mep_counts)) == []
    # More rows than recorded is not a loss.
    restore()
    assert await batch(session(8, 2, dict.fromkeys(tables, 1))) == []
    assert rendered == []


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
        return (SimpleNamespace(id=run_id, project_id=project_id), None, [], [], [], {}, 1)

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

    await _check_lost_rows_are_refused(monkeypatch, rendered_codes)


@pytest.mark.asyncio
async def test_calculate_house_offloads_sync_calculators_from_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synchronous discipline calculators must not starve concurrent event-loop tasks."""

    def _slow_arch(_spec: dict[str, Any]) -> dict[str, Any]:
        # Long enough for a busy two CPU runner: a free loop ticks about 30 times, a blocked one once or twice.
        time.sleep(0.5)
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


class _ExpiringExport:
    """Export row double that forbids column reads once expired by rollback/commit."""

    _COLUMN_ATTRS = frozenset(
        {"id", "project_id", "design_run_id", "format", "file_path", "file_size_bytes", "content", "export_metadata"}
    )

    def __init__(self, **kwargs: Any) -> None:
        object.__setattr__(self, "_expired", False)
        for k, v in kwargs.items():
            object.__setattr__(self, k, v)

    def _expire(self) -> None:
        object.__setattr__(self, "_expired", True)

    def __getattribute__(self, name: str) -> Any:
        if name in _ExpiringExport._COLUMN_ATTRS and object.__getattribute__(self, "_expired"):
            raise RuntimeError(f"MissingGreenlet: accessed expired Export.{name} after rollback/commit")
        return object.__getattribute__(self, name)


class _ExpiringBackgroundExportSession(_FakeBackgroundExportSession):
    """Session double that expires added ORM rows on rollback/commit like real AsyncSession."""

    def _expire_added_rows(self) -> None:
        for obj in self.added:
            if isinstance(obj, _ExpiringExport):
                obj._expire()

    async def rollback(self) -> None:
        await super().rollback()
        self._expire_added_rows()

    async def commit(self) -> None:
        await super().commit()
        self._expire_added_rows()


@pytest.mark.asyncio
async def test_background_generate_all_renders_a00_and_returns_after_rollback_expires_orm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-RED-01 regression: A-00 and return summary must not read expired ORM Export rows."""
    service = ExportService()
    project_id = uuid.uuid4()
    run_id = uuid.uuid4()
    batch_id = uuid.uuid4()

    async def _fake_load(_self: ExportService, _db: Any, _run_id: uuid.UUID) -> tuple[Any, ...]:
        return (SimpleNamespace(id=run_id, project_id=project_id), None, [], [], [], {}, 1)

    def _fake_build_input(*_args: Any) -> Any:
        return SimpleNamespace(drawing_index_files=())

    observed_a00_index: list[tuple[str, str]] = []
    rendered_codes: list[str] = []

    def _fake_render(source: Any, doc_code: str, _export_id: uuid.UUID) -> tuple[Any, bytes, dict[str, Any]]:
        rendered_codes.append(doc_code)
        if doc_code == "A-00":
            observed_a00_index.extend(source.drawing_index_files)
        fmt = "xlsx" if doc_code.startswith("BOQ-") else "pdf"
        return (
            SimpleNamespace(file_format=fmt, document_name=f"Doc {doc_code}"),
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

    monkeypatch.setattr(exports_module, "Export", _ExpiringExport)
    monkeypatch.setattr(
        exports_module,
        "DOCUMENT_GENERATORS",
        {"OWNER-SUMMARY": object(), "BOQ-ARCH": object(), "A-00": object()},
    )
    monkeypatch.setattr(ExportService, "_load_generation_data", _fake_load)
    monkeypatch.setattr(exports_module, "_build_generator_input", _fake_build_input)
    monkeypatch.setattr(exports_module, "_render_export", _fake_render)
    monkeypatch.setattr(ExportService, "_finish_batch", _fake_finish)

    db = _ExpiringBackgroundExportSession(statuses=["active", "active", "active"])

    result = await service.generate_all(
        db,  # type: ignore[arg-type]
        run_id,
        batch_id=batch_id,
        release_read_transaction=True,
    )

    assert rendered_codes == ["OWNER-SUMMARY", "BOQ-ARCH", "A-00"]
    assert observed_a00_index == [
        ("OWNER-SUMMARY", "OWNER-SUMMARY.pdf"),
        ("BOQ-ARCH", "BOQ-ARCH.xlsx"),
        ("A-00", "A-00.pdf"),
    ]
    assert finish_calls == [("completed", [])]
    assert [row["document_code"] for row in result] == ["OWNER-SUMMARY", "BOQ-ARCH", "A-00"]
    assert all(row["status"] == "ok" for row in result)
    # Prove the test double really raises if any expired ORM column is touched post-rollback.
    with pytest.raises(RuntimeError, match="MissingGreenlet"):
        _ = db.added[0].export_metadata


@pytest.mark.asyncio
async def test_single_export_ends_its_transaction_before_the_long_render(monkeypatch: pytest.MonkeyPatch) -> None:
    """The database closes a transaction that stays idle for five minutes. A drawing can take longer."""
    run_id, project_id = uuid.uuid4(), uuid.uuid4()
    run = _ExpiringExport(id=run_id, project_id=project_id)
    db = _ExpiringBackgroundExportSession(statuses=["active"])
    commits_at_render: list[int] = []

    async def load(_self: ExportService, _db: Any, _run_id: uuid.UUID) -> tuple[Any, ...]:
        db.added.append(run)  # Expires with the session, like the loaded run.
        return (run, None, [], [], [], {}, 1)

    def render(_source: Any, doc_code: str, _export_id: uuid.UUID) -> tuple[Any, bytes, dict[str, Any]]:
        commits_at_render.append(db.commits)
        return SimpleNamespace(file_format="zip", document_name=doc_code), b"PK" + b"0" * 200, {}

    async def refresh(row: Any, attribute_names: list[str]) -> None:
        assert attribute_names == ["exported_at", "project_id", "design_run_id"]
        row.exported_at = None

    monkeypatch.setattr(ExportService, "_load_generation_data", load)
    monkeypatch.setattr(exports_module, "_build_generator_input", lambda *_args: SimpleNamespace())
    monkeypatch.setattr(exports_module, "_render_export", render)
    monkeypatch.setattr(db, "refresh", refresh, raising=False)

    result = await ExportService().generate_one(db, run_id, "FLR-PLAN-DXF")  # type: ignore[arg-type]

    assert commits_at_render == [1]
    assert db.commits == 2
    assert (result["project_id"], result["design_run_id"]) == (str(project_id), str(run_id))


def test_room_label_conflict_count_matches_the_single_segment_rule() -> None:
    import random

    from app.services.generators import discipline_dxf_package as package

    pick = random.Random(7)
    points = [(pick.randrange(0, 60) * 25.0, pick.randrange(0, 60) * 25.0) for _ in range(600)]
    segments = list(zip(points[::2], points[1::2], strict=True))
    boxes = package._segment_boxes(segments)
    counts = set()
    for _ in range(400):
        # The 25 mm lattice makes many boxes touch the clearance line exactly.
        left, bottom = pick.randrange(0, 60) * 25.0, pick.randrange(0, 60) * 25.0
        bounds = (left, bottom, left + pick.randrange(1, 20) * 25.0, bottom + pick.randrange(1, 9) * 25.0)
        clearance = pick.choice((0.0, 25.0, 100.0))
        expected = sum(package._segment_bbox_intersects(s, bounds, clearance=clearance) for s in segments)
        assert package._count_segment_conflicts(boxes, bounds, clearance=clearance) == expected
        counts.add(expected)
    assert len(counts) > 20
    assert package._count_segment_conflicts(package._segment_boxes([]), (0.0, 0.0, 1.0, 1.0), clearance=5.0) == 0
