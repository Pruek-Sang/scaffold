"""Inspect actual route and service SELECTs with the PostgreSQL dialect."""

from __future__ import annotations

from inspect import signature
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import raiseload

from app.api import canvas, design_runs, projects, specs
from app.models.run_results import DesignRun
from app.schemas.common import PaginationParams
from app.schemas.design_runs import CalcResultResponse, DesignRunResponse
from app.schemas.filters import ProjectFilterParams, ProjectSortParams
from app.schemas.spec import LayoutPromotionRead
from app.services import design_runs as service
from app.services import package_bundles as bundles

pytestmark = pytest.mark.asyncio


def _session(*responses: Any) -> Any:
    results = []
    for value in responses:
        result = MagicMock()
        result.unique.return_value = result
        result.scalars.return_value = result
        result.first.return_value = value
        result.scalar_one.return_value = value
        result.all.return_value = value
        results.append(result)
    return SimpleNamespace(execute=AsyncMock(side_effect=results))


def _sql(db: Any, index: int) -> str:
    statement = db.execute.await_args_list[index].args[0]
    return " ".join(str(statement.compile(dialect=postgresql.dialect())).split())


def _projection(db: Any, index: int) -> set[str]:
    columns = _sql(db, index).split(" FROM ", 1)[0].removeprefix("SELECT ")
    return {col.rsplit(".", 1)[-1] for col in columns.split(", ")}


async def test_results_skip_house_spec_per_discipline_and_still_require_membership() -> None:
    user = SimpleNamespace(id=uuid4())
    run = SimpleNamespace(id=uuid4(), project_id=uuid4())
    project = SimpleNamespace(owner_id=user.id, members=[])
    authorize = signature(design_runs.get_calc_results).parameters["run"].default.dependency
    db = _session(run, project, [])
    assert await authorize(design_run_id=run.id, db=db, current_user=user) is run
    assert await design_runs.get_calc_results(run=run, db=db, current_user=user) == []
    assert _projection(db, 0) == {"id", "project_id"}
    assert _projection(db, 2) == set(CalcResultResponse.model_fields)
    assert "WHERE bim.calc_results.design_run_id =" in _sql(db, 2)
    assert "ORDER BY bim.calc_results.discipline" in _sql(db, 2)
    outsider = SimpleNamespace(id=uuid4())
    denied = _session(run, project)
    with pytest.raises(HTTPException) as error:
        await authorize(design_run_id=run.id, db=denied, current_user=outsider)
    assert error.value.status_code == 404
    assert denied.execute.await_count == 2


async def test_layout_poll_keeps_all_gate_fields_without_geometry() -> None:
    db = _session(None)
    project = SimpleNamespace(id=uuid4())
    assert await specs.read_layout_promotion(uuid4(), BackgroundTasks(), project, db) is None
    assert _projection(db, 0) == {"id", *LayoutPromotionRead.model_fields}
    assert "bim.layout_drafts.spec_id =" in _sql(db, 0)
    assert "bim.layout_drafts.project_id =" in _sql(db, 0)


async def test_draft_list_never_reads_geometry_or_promoted_rows() -> None:
    db = SimpleNamespace(execute=AsyncMock(return_value=[]))
    assert await specs.list_layout_drafts(SimpleNamespace(id=uuid4()), db) == []
    sql = _sql(db, 0)
    assert "geometry" not in sql and "bim.layout_drafts.gates" not in sql
    assert "bim.layout_drafts.project_id =" in sql and "bim.layout_drafts.status !=" in sql


async def test_project_total_is_one_aggregate_with_the_same_visibility_and_filter() -> None:
    db = _session(17, [])
    result = await projects.list_projects(
        ProjectFilterParams(code="P-1"), ProjectSortParams(), PaginationParams(offset=20, limit=5),
        db=db, current_user=SimpleNamespace(id=uuid4()),
    )
    assert result.total == 17 and result.items == []
    count, page = _sql(db, 0), _sql(db, 1)
    assert count.startswith("SELECT count(bim.projects.id)")
    assert count.split(" WHERE ", 1)[1] == page.split(" WHERE ", 1)[1].split(" ORDER BY ", 1)[0]
    for predicate in ("projects.owner_id =", "project_members.user_id =", "projects.status !=", "projects.code ="):
        assert predicate in count
    assert " LIMIT " not in count and " LIMIT " in page


async def test_list_keeps_full_run_response_and_excludes_open_drafts() -> None:
    db = _session([], 0)
    assert await service.list_design_runs(db, uuid4()) == ([], 0)
    assert _projection(db, 0) == set(DesignRunResponse.model_fields)
    for index in (0, 1):
        assert "bim.design_runs.project_id =" in _sql(db, index)
        assert "bim.layout_drafts.status !=" in _sql(db, index)


async def test_execution_does_not_install_eager_child_loaders_on_refresh() -> None:
    db = _session(None)
    with pytest.raises(HTTPException) as error:
        await service.execute_design_run(db, uuid4())
    assert error.value.status_code == 404
    statement = db.execute.await_args.args[0]
    # SQLAlchemy rejects conflicting loader strategies at compile time.
    statement.options(
        raiseload(DesignRun.calc_results), raiseload(DesignRun.boq_items),
    ).compile(dialect=postgresql.dialect())


@pytest.mark.parametrize("explicit", [True, False])
async def test_canvas_reuses_scoped_spec_and_only_reads_room_array(monkeypatch, explicit: bool) -> None:
    project = SimpleNamespace(id=uuid4(), name="Canvas")
    spec = SimpleNamespace(id=uuid4(), version=7, spec_json={}, is_latest=not explicit)
    run = SimpleNamespace(id=uuid4(), spec_id=spec.id, status="completed", input_snapshot={})
    floor = SimpleNamespace(id=uuid4(), name="Ground", floor_number=1)
    geometry = SimpleNamespace(
        floors=[floor], rooms=[], boundaries=[], walls=[], openings=[], lineage_by_room={},
    )
    monkeypatch.setattr(canvas, "load_architecture_geometry_snapshot", lambda *args, **kwargs: geometry)
    db = _session(run, spec, []) if explicit else _session(spec, run, [])
    result = await canvas.get_canvas_data(run.id if explicit else None, project=project, db=db)
    assert result.spec_version == 7 and result.run_id == run.id
    assert result.is_latest is not explicit  # An older run says so, and the page then only reads it.
    assert [f.floor_id for f in result.floors] == [floor.id]
    assert db.execute.await_count == 3
    run_index = 0 if explicit else 1
    run_sql = _sql(db, run_index)
    run_projection = run_sql.split(" FROM ", 1)[0]
    assert "bim.design_runs.id" in run_projection
    assert "bim.design_runs.spec_id" in run_projection
    assert "bim.design_runs.status" in run_projection
    assert "jsonb_build_object(" in run_projection
    assert "bim.design_runs.input_snapshot," not in run_projection
    assert "result_summary" not in run_projection
    run_params = set(db.execute.await_args_list[run_index].args[0].compile(dialect=postgresql.dialect()).params.values())
    assert {
        "architecture_geometry", "civil_method_version", "hip_plan_review", "sanitary_layout", "brief_configuration",
    } <= run_params
    assert "bim.project_specs.project_id =" in _sql(db, 1 if explicit else 0)
    room_sql = _sql(db, 2)
    assert "input_data" not in room_sql
    assert "bim.calc_results.output_data" in room_sql and " LIMIT " in room_sql
    params = db.execute.await_args.args[0].compile(dialect=postgresql.dialect()).params
    assert {"rooms", "architecture", run.id} <= set(params.values())


@pytest.mark.parametrize("status", ["pending", "running"])
async def test_schedule_waits_without_reading_run_payload_or_old_exports(status: str) -> None:
    project = SimpleNamespace(id=uuid4(), name="HIP")
    spec = SimpleNamespace(id=uuid4())
    db = _session(spec, SimpleNamespace(status=status))
    with patch.object(bundles, "_get_project_or_error", return_value=project):
        schedule = await bundles.list_project_schedule(db, project.id)
    assert schedule == {
        "project_id": str(project.id), "project_name": "HIP",
        "design_run_id": None, "run_in_progress": True, "rows": [],
    }
    assert db.execute.await_count == 2
    assert "is_latest" in _sql(db, 0)
    assert "status" in _projection(db, 1)
    assert "input_snapshot" not in _projection(db, 1)
    query = db.execute.await_args_list[1].args[0]
    params = list(query.compile().params.values())
    assert project.id in params and spec.id in params and "completed" in params
    assert any(isinstance(p, (tuple, list)) and set(p) == {"pending", "running"} for p in params)
    # A run whose server died stays "running" for good. It must not hide the last finished run.
    assert "design_runs.created_at > now() -" in _sql(db, 1)
    assert bundles.RUN_IN_PROGRESS_LIMIT in params


async def test_package_lookup_still_accepts_only_completed_runs() -> None:
    db = _session(SimpleNamespace(id=uuid4()), None)
    assert await bundles._get_latest_design_run_or_none(db, uuid4()) is None
    assert "completed" in db.execute.await_args_list[1].args[0].compile().params.values()


async def test_boq_access_loads_one_snapshot_and_rejects_cross_run_reuse() -> None:
    from app.services.exports import ExportService

    user = SimpleNamespace(id=uuid4())
    run = SimpleNamespace(id=uuid4(), project_id=uuid4())
    db = _session(run, SimpleNamespace(owner_id=user.id, members=[]))
    authorize = signature(design_runs.get_boq).parameters["run"].default.dependency
    assert await authorize(design_run_id=run.id, db=db, current_user=user) is run
    assert "input_snapshot" in _projection(db, 0)
    assert "result_summary" not in _projection(db, 0)
    with pytest.raises(ValueError, match="Mismatched design run"):
        await ExportService()._load_generation_data(db, uuid4(), authorized_run=run)
    assert db.execute.await_count == 2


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
    rows = MagicMock()
    rows.scalars.return_value.first.return_value = run
    db = MagicMock(execute=AsyncMock(return_value=rows), scalar=AsyncMock(return_value=draft))
    project_id, run_id = uuid4(), uuid4()
    with (
        patch.object(bundles, "_get_project_or_error", return_value=MagicMock(id=project_id)),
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
