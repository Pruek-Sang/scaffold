"""PostgreSQL projection guards for the document routes and package gates."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.security.project_access import ProjectAccessError, require_export_access
from app.services import engineer_signoff
from app.services.exports import ExportNotFoundError, ExportService
from app.services.package_bundles import _load_export_index, _load_export_map

pytestmark = pytest.mark.asyncio


def _statement(db, index=0):
    query = db.execute.await_args_list[index].args[0]
    return query.compile(dialect=postgresql.dialect())


def _sql(db, index=0):
    return " ".join(str(_statement(db, index)).split())


def _entity(value):
    result = MagicMock()
    result.unique.return_value.scalars.return_value.first.return_value = value
    return result


@pytest.mark.parametrize("owner", [True, False])
async def test_download_authorization_never_transfers_blob_or_run_payload(owner):
    user = SimpleNamespace(id=uuid4())
    project = SimpleNamespace(id=uuid4(), owner_id=user.id if owner else uuid4(), members=[])
    export = SimpleNamespace(id=uuid4(), design_run=SimpleNamespace(project_id=project.id))
    db = AsyncMock()
    db.execute.side_effect = [_entity(export), _entity(project)]

    authorize = require_export_access()
    if owner:
        assert await authorize(export.id, db, user) is export
    else:
        with pytest.raises(ProjectAccessError) as exc:
            await authorize(export.id, db, user)
        assert exc.value.status_code == 404

    assert db.execute.await_count == 2
    sql = _sql(db)
    assert "project_id" in sql and "status !=" in sql
    for field in ("exports.content", "exports.metadata", "input_snapshot", "result_summary"):
        assert field not in sql


@pytest.mark.parametrize("size", [101, 102])
async def test_download_fetches_one_body_and_rejects_size_mismatch(size):
    db = AsyncMock()
    row = SimpleNamespace(
        content=b"x" * 101, format="pdf", file_size_bytes=size, document_code="A2",
    )
    db.execute.return_value = MagicMock()
    db.execute.return_value.first.return_value = row
    if size == 101:
        assert await ExportService().download(db, uuid4()) == (row.content, "A2.pdf", "application/pdf")
    else:
        with pytest.raises(ExportNotFoundError):
            await ExportService().download(db, uuid4())
    assert db.execute.await_count == 1
    projection = _sql(db).partition(" FROM ")[0]
    assert projection.count("bim.exports.content") == 1
    assert "bim.exports.metadata ->>" in projection
    assert "bim.exports.metadata," not in projection


async def test_status_poll_does_not_transfer_generator_trace():
    db = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.all.return_value = []
    assert await ExportService().list_exports(db, uuid4(), batch_id=uuid4()) == []
    projection = _sql(db).partition(" FROM ")[0]
    assert "jsonb_build_object" in projection
    assert "bim.exports.metadata," not in projection
    assert "octet_length(bim.exports.content)" in projection
    assert "bim.exports.content," not in projection
    params = _statement(db).params.values()
    assert {"document_code", "document_name", "batch_id"}.issubset(params)


async def test_document_index_filters_in_postgres_and_preserves_legacy_paths():
    db = AsyncMock()
    batch = uuid4()
    file = SimpleNamespace(id=uuid4(), file_path="exports/a-12.pdf", code=None)
    db.execute.return_value = [file]
    issued = await _load_export_index(db, uuid4(), batch_id=batch)
    assert issued["A-12"].id == file.id
    assert db.execute.await_count == 1
    projection, _, filters = _sql(db).partition(" FROM ")
    assert "bim.exports.content" not in projection
    assert "bim.exports.metadata," not in projection
    assert "octet_length(bim.exports.content) >" in filters
    assert "file_size_bytes IS NULL" in filters
    assert "file_size_bytes = octet_length(bim.exports.content)" in filters
    assert "ORDER BY bim.exports.exported_at DESC" in filters
    assert str(batch) in _statement(db).params.values()


async def test_package_only_reads_requested_winner_skipping_old_and_unrelated_bodies():
    db = AsyncMock()
    rows = [
        SimpleNamespace(id=uuid4(), file_path=f"exports/{code}.pdf", code=code)
        for code in ("A2", "SLD", "A2")
    ]
    chosen = SimpleNamespace(
        id=rows[0].id, export_metadata={"document_code": "A2"}, file_path=rows[0].file_path,
        content=b"x" * 101, file_size_bytes=None,
    )
    bodies = MagicMock()
    bodies.scalars.return_value = [chosen]
    db.execute.side_effect = [rows, bodies, rows]
    run_id = uuid4()
    assert await _load_export_map(db, run_id, codes={"A2"}) == {"A2": chosen}
    assert db.execute.await_count == 2
    assert "bim.exports.content" not in _sql(db).partition(" FROM ")[0]
    assert "bim.exports.id IN" in _sql(db, 1)
    assert [chosen.id] in _statement(db, 1).params.values()
    assert run_id in _statement(db, 1).params.values()
    assert await _load_export_map(db, run_id, codes={"A7"}) == {}
    assert db.execute.await_count == 3

async def test_engineer_review_reads_the_issued_codes_once_without_file_bodies(monkeypatch):
    project, spec = SimpleNamespace(id=uuid4(), name="House"), SimpleNamespace(id=uuid4(), version=1, spec_json={})
    run = SimpleNamespace(id=uuid4(), status="completed", project_id=project.id, spec_id=spec.id)
    for name, result in {
        "_get_project_and_latest_spec": (project, spec), "_get_latest_run_for_spec": run,
        "_get_signoffs_for_spec": {}, "_validation_blockers": [],
    }.items():
        monkeypatch.setattr(engineer_signoff, name, AsyncMock(return_value=result))
    required = engineer_signoff.DISCIPLINE_REQUIRED_EXPORTS
    every_code = {code for codes in required.values() for code in codes}
    db = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = sorted(every_code - {"SLD", "BOQ-CONC"})

    review = await engineer_signoff.get_engineer_review(db, project.id)
    assert {row["discipline"]: (row["status"], row["missing_export_codes"]) for row in review["discipline_status"]} == {
        "architecture": ("ready", []), "electrical": ("incomplete", ["SLD"]),
        "sanitary": ("ready", []), "civil": ("incomplete", ["BOQ-CONC"]),
    }
    assert db.execute.await_count == 1
    projection, _, filters = _sql(db).partition(" FROM ")
    assert "bim.exports.content" not in projection and "bim.exports.metadata," not in projection
    assert filters.count("bim.exports.content") == 1
    assert "octet_length(bim.exports.content) >" in filters
    params = list(_statement(db).params.values())
    assert run.id in params and sorted(every_code) in params

    # Without a run nothing is issued, and the database is not asked.
    monkeypatch.setattr(engineer_signoff, "_get_latest_run_for_spec", AsyncMock(return_value=None))
    review = await engineer_signoff.get_engineer_review(db, project.id)
    assert {row["discipline"]: tuple(row["missing_export_codes"]) for row in review["discipline_status"]} == required
    assert db.execute.await_count == 1


async def test_audit_pack_lists_exports_without_file_bodies():
    db = AsyncMock()
    issued = datetime(2026, 12, 28, tzinfo=timezone.utc)
    db.execute.return_value = MagicMock()
    db.execute.return_value.all.return_value = [
        SimpleNamespace(code="A2", format="pdf", file_size_bytes=101, exported_at=issued),
        SimpleNamespace(code=None, format="zip", file_size_bytes=None, exported_at=None),
    ]
    assert await engineer_signoff._export_list(db, uuid4()) == [
        {"code": "A2", "format": "pdf", "size": 101, "time": issued.isoformat()},
        {"code": "", "format": "zip", "size": 0, "time": ""},
    ]
    sql = _sql(db)
    assert "bim.exports.content" not in sql and "bim.exports.metadata," not in sql
    assert "ORDER BY bim.exports.exported_at DESC" in sql


async def test_r2_verified_download_and_package_never_transfer_neon_bytea(monkeypatch):
    import hashlib
    import json

    from app.services import export_store

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://app:pw@host/scaffold_agy_test")
    monkeypatch.setenv(
        "SCAFFOLD_AGY_DOCS_R2",
        json.dumps({
            "account_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
            "bucket": "scaffold-agy-docs",
            "access_key_id": "docs-ak",
            "secret_access_key": "docs-sk",
        }),
    )
    project_id, run_id, export_id = uuid4(), uuid4(), uuid4()
    body = b"R" * 200
    ref = export_store.DocumentRef(
        project_id=str(project_id),
        design_run_id=str(run_id),
        export_id=str(export_id),
        spec_version=1,
        document_code="A2",
        file_format="pdf",
        size_bytes=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
    )
    storage_meta = ref.to_metadata(backend="r2")
    monkeypatch.setattr(export_store, "read_document", lambda requested: body if requested == ref else None)

    db = AsyncMock()
    meta_res = MagicMock()
    meta_res.first.return_value = SimpleNamespace(
        project_id=project_id,
        design_run_id=run_id,
        format="pdf",
        file_size_bytes=len(body),
        document_code="A2",
        storage=storage_meta,
    )
    db.execute.return_value = meta_res
    assert await ExportService().download(db, export_id) == (body, "A2.pdf", "application/pdf")
    assert db.execute.await_count == 1
    assert "bim.exports.content" not in _sql(db)

    # Package loader also skips bim.exports.content for verified R2 winners.
    pkg_db = AsyncMock()
    index_rows = [SimpleNamespace(id=export_id, file_path="exports/A2.pdf", code="A2", storage=storage_meta)]
    export_row = SimpleNamespace(
        id=export_id,
        project_id=project_id,
        design_run_id=run_id,
        format="pdf",
        file_path="exports/A2.pdf",
        file_size_bytes=len(body),
        export_metadata={"document_code": "A2", "_storage": storage_meta},
        content=None,
    )
    meta_scalars = MagicMock()
    meta_scalars.scalars.return_value = [export_row]
    pkg_db.execute.side_effect = [index_rows, meta_scalars]
    loaded = await _load_export_map(pkg_db, run_id, codes={"A2"})
    assert loaded["A2"].content == body
    assert "bim.exports.content" not in _sql(pkg_db, 1).partition(" FROM ")[0]
