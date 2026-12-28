"""Unit tests for private R2 document storage (Part 6).

Validates isolation from 3D scene bucket, staged rollout modes (`read_only`,
`dual`, `r2_primary`), group gating, verified SHA-256 round-trip, NULL-content
safety, outage behavior, and public metadata sanitization without cloud calls.
"""

from __future__ import annotations

import hashlib
import io
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.schemas.project_surface import ExportRead
from app.services import export_store
from app.services.exports import ExportNotFoundError, ExportService

ACCOUNT = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
DOCS_BUCKET = "scaffold-agy-docs"
AGY_DB = "postgresql+asyncpg://app:pw@host/scaffold_agy_test"


def _docs_secret(bucket: str = DOCS_BUCKET) -> str:
    return json.dumps({
        "account_id": ACCOUNT,
        "bucket": bucket,
        "access_key_id": "docs-ak",
        "secret_access_key": "docs-sk",
    })


class _FakeR2:
    def __init__(self, *, fail_put: bool = False, fail_get: bool = False, tamper: bool = False) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, dict[str, str]]] = {}
        self.fail_put = fail_put
        self.fail_get = fail_get
        self.tamper = tamper

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, Metadata: dict[str, str], **kwargs):
        if self.fail_put:
            raise RuntimeError("simulated R2 write outage")
        self.objects[(Bucket, Key)] = (Body, dict(Metadata))
        return {}

    def head_object(self, *, Bucket: str, Key: str):
        body, meta = self.objects[(Bucket, Key)]
        return {"ContentLength": len(body), "Metadata": dict(meta)}

    def get_object(self, *, Bucket: str, Key: str):
        if self.fail_get:
            raise RuntimeError("simulated R2 read outage")
        if (Bucket, Key) not in self.objects:
            err = RuntimeError("missing")
            err.response = {"Error": {"Code": "NoSuchKey"}}  # type: ignore[attr-defined]
            raise err
        body, meta = self.objects[(Bucket, Key)]
        if self.tamper:
            body = b"X" + body[1:]
        return {
            "Body": io.BytesIO(body),
            "ContentLength": len(body),
            "Metadata": dict(meta),
        }


def test_configured_requires_agy_db_and_forbids_3d_bucket(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", AGY_DB)
    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2", _docs_secret("scaffold-agy-3d"))
    assert export_store.configured() is False

    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2", _docs_secret(DOCS_BUCKET))
    assert export_store.configured() is True

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://app:pw@host/scaffold_prod")
    assert export_store.configured() is False


@pytest.mark.parametrize("raw,reason", [
    (json.dumps({"endpoint": "https://x.r2.cloudflarestorage.com", "bucket": DOCS_BUCKET,
                 "access_key_id": "docs-ak", "secret_access_key": "docs-sk"}), "missing account_id"),
    ("docs-ak:docs-sk", "not valid JSON"),
    ('["docs-ak", "docs-sk"]', "must be a JSON object"),
])
def test_a_malformed_secret_is_reported_without_its_values(monkeypatch, caplog, raw, reason) -> None:
    monkeypatch.setenv("DATABASE_URL", AGY_DB)
    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2", raw)
    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2_MODE", "dual")
    with caplog.at_level("ERROR", logger=export_store.log.name):
        assert export_store.configured() is False
    assert reason in caplog.text
    assert "docs-ak" not in caplog.text and "docs-sk" not in caplog.text
    assert export_store.should_write_r2("OWNER-SUMMARY", "pdf") is None


def test_modes_and_group_rollout_allow_pausing_writes_while_keeping_reads(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", AGY_DB)
    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2", _docs_secret())
    monkeypatch.delenv("SCAFFOLD_AGY_DOCS_R2_MODE", raising=False)
    assert export_store.write_mode() == "read_only"
    assert export_store.should_write_r2("FLR-PLAN-DXF", "zip") is None

    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2_MODE", "dual")
    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2_GROUPS", "cad,BIM-MODEL")
    assert export_store.should_write_r2("FLR-PLAN-DXF", "zip") == "dual"
    assert export_store.should_write_r2("BIM-MODEL", "ifc") == "dual"
    assert export_store.should_write_r2("BOQ-ARCH", "xlsx") is None

    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2_MODE", "read_only")
    assert export_store.configured() is True
    assert export_store.should_write_r2("FLR-PLAN-DXF", "zip") is None


def test_document_ref_rejects_unverified_or_cross_run_metadata() -> None:
    project_id, run_id, other_run, export_id = uuid4(), uuid4(), uuid4(), uuid4()
    body = b"P" * 256
    digest = hashlib.sha256(body).hexdigest()
    ref = export_store.DocumentRef(
        project_id=str(project_id),
        design_run_id=str(run_id),
        export_id=str(export_id),
        spec_version=2,
        document_code="OWNER-SUMMARY",
        file_format="pdf",
        size_bytes=len(body),
        sha256=digest,
    )
    meta = ref.to_metadata(backend="r2", state="verified")
    # Public safety: no bucket, account, or URL stored in metadata.
    raw = json.dumps(meta)
    assert DOCS_BUCKET not in raw and ACCOUNT not in raw and "r2.cloudflarestorage" not in raw

    assert export_store.DocumentRef.from_storage_metadata(
        meta,
        expected_export_id=export_id,
        expected_design_run_id=run_id,
        expected_project_id=project_id,
        expected_format="pdf",
        expected_size_bytes=len(body),
    ) == ref

    # Reject NULL/unverified state, wrong run, wrong size.
    assert export_store.DocumentRef.from_storage_metadata(
        {**meta, "state": "pending"},
        expected_export_id=export_id,
        expected_design_run_id=run_id,
        expected_project_id=project_id,
    ) is None
    assert export_store.DocumentRef.from_storage_metadata(
        meta,
        expected_export_id=export_id,
        expected_design_run_id=other_run,
        expected_project_id=project_id,
    ) is None
    assert export_store.DocumentRef.from_storage_metadata(
        meta,
        expected_export_id=export_id,
        expected_design_run_id=run_id,
        expected_project_id=project_id,
        expected_size_bytes=len(body) + 1,
    ) is None


def test_export_read_strips_internal_storage_fields() -> None:
    read = ExportRead.model_validate({
        "id": uuid4(),
        "project_id": uuid4(),
        "design_run_id": uuid4(),
        "format": "pdf",
        "file_path": "exports/r/A-00.pdf",
        "file_size_bytes": 256,
        "export_metadata": {
            "document_code": "A-00",
            "_storage": {"backend": "r2", "state": "verified"},
            "r2_bucket": DOCS_BUCKET,
            "storage_url": "https://private.example/secret",
        },
        "exported_at": datetime.now(timezone.utc),
    })
    dumped = read.model_dump(by_alias=True)
    assert dumped["metadata"] == {"document_code": "A-00"}


def test_write_and_read_roundtrip_and_tamper_rejection(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", AGY_DB)
    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2", _docs_secret())
    fake = _FakeR2()
    monkeypatch.setattr(export_store, "_client_and_bucket", lambda: (fake, DOCS_BUCKET))

    project_id, run_id, export_id = uuid4(), uuid4(), uuid4()
    body = b"%PDF-1.7 " + b"0" * 200
    meta = export_store.write_document(
        project_id=project_id,
        design_run_id=run_id,
        export_id=export_id,
        spec_version=1,
        document_code="A-00",
        file_format="pdf",
        content=body,
        content_type="application/pdf",
        backend="r2",
    )
    assert meta is not None and meta["state"] == "verified"

    ref = export_store.DocumentRef.from_storage_metadata(
        meta,
        expected_export_id=export_id,
        expected_design_run_id=run_id,
        expected_project_id=project_id,
        expected_format="pdf",
        expected_size_bytes=len(body),
    )
    assert ref is not None
    assert export_store.read_document(ref) == body

    # Tampered object bytes must never be served.
    fake.tamper = True
    assert export_store.read_document(ref) is None


@pytest.mark.asyncio
async def test_download_r2_outage_falls_back_only_on_verified_dual_copy(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", AGY_DB)
    monkeypatch.setenv("SCAFFOLD_AGY_DOCS_R2", _docs_secret())
    fake = _FakeR2(fail_get=True)
    monkeypatch.setattr(export_store, "_client_and_bucket", lambda: (fake, DOCS_BUCKET))

    project_id, run_id, export_id = uuid4(), uuid4(), uuid4()
    body = b"D" * 200
    ref = export_store.DocumentRef(
        project_id=str(project_id),
        design_run_id=str(run_id),
        export_id=str(export_id),
        spec_version=1,
        document_code="BOQ-ARCH",
        file_format="xlsx",
        size_bytes=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
    )

    # Single-copy R2 outage raises ExportStorageUnavailableError (HTTP 503).
    db_r2 = AsyncMock()
    meta_res = MagicMock()
    meta_res.first.return_value = SimpleNamespace(
        project_id=project_id,
        design_run_id=run_id,
        format="xlsx",
        file_size_bytes=len(body),
        document_code="BOQ-ARCH",
        storage=ref.to_metadata(backend="r2"),
    )
    db_r2.execute.return_value = meta_res
    with pytest.raises(export_store.ExportStorageUnavailableError):
        await ExportService().download(db_r2, export_id)

    # Dual copy outage succeeds ONLY when DB copy matches SHA-256.
    db_dual = AsyncMock()
    meta_dual = MagicMock()
    meta_dual.first.return_value = SimpleNamespace(
        project_id=project_id,
        design_run_id=run_id,
        format="xlsx",
        file_size_bytes=len(body),
        document_code="BOQ-ARCH",
        storage=ref.to_metadata(backend="dual"),
    )
    db_dual.execute.return_value = meta_dual
    db_dual.scalar.return_value = body
    got_bytes, got_name, _ = await ExportService().download(db_dual, export_id)
    assert got_bytes == body and got_name == "BOQ-ARCH.xlsx"

    # Dual copy with mismatched DB bytes must be rejected.
    db_dual.scalar.return_value = b"Z" * 200
    with pytest.raises(export_store.ExportStorageUnavailableError):
        await ExportService().download(db_dual, export_id)


@pytest.mark.asyncio
async def test_list_exports_ignores_null_content_without_verified_storage() -> None:
    run_id, project_id = uuid4(), uuid4()
    valid_id, corrupt_id = uuid4(), uuid4()
    valid_digest = "a" * 64
    db = AsyncMock()
    rows = MagicMock()
    rows.all.return_value = [
        SimpleNamespace(
            id=corrupt_id,
            project_id=project_id,
            format="pdf",
            file_size_bytes=200,
            export_metadata={"document_code": "A2", "document_name": "Elevations"},
            exported_at=datetime.now(timezone.utc),
            content_length=None,
        ),
        SimpleNamespace(
            id=valid_id,
            project_id=project_id,
            format="pdf",
            file_size_bytes=200,
            export_metadata={
                "document_code": "A-00",
                "document_name": "Cover",
                "_storage": {
                    "schema": export_store.STORAGE_SCHEMA,
                    "backend": "r2",
                    "state": "verified",
                    "project_id": str(project_id),
                    "design_run_id": str(run_id),
                    "export_id": str(valid_id),
                    "spec_version": 1,
                    "document_code": "A-00",
                    "format": "pdf",
                    "size_bytes": 200,
                    "sha256": valid_digest,
                    "key_version": 1,
                },
            },
            exported_at=datetime.now(timezone.utc),
            content_length=None,
        ),
    ]
    db.execute.return_value = rows

    listed = await ExportService().list_exports(db, run_id)
    assert [item["id"] for item in listed] == [str(valid_id)]
    assert listed[0]["file_size_bytes"] == 200

    # NULL content with unverified _storage must also be refused on download.
    db_dl = AsyncMock()
    bad_row = MagicMock()
    bad_row.first.return_value = SimpleNamespace(
        content=None, format="pdf", file_size_bytes=200, document_code="A2",
    )
    db_dl.execute.return_value = bad_row
    with pytest.raises(ExportNotFoundError):
        await ExportService().download(db_dl, corrupt_id)
