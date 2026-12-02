"""Unit tests verifying ExportService.list_exports avoids fetching raw BYTEA payloads."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.dialects import postgresql

from app.services.exports import ExportService


class _CapturingResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _CapturingSession:
    def __init__(self, rows: list[Any]) -> None:
        self.rows = rows
        self.statements: list[Any] = []

    async def execute(self, stmt: Any) -> _CapturingResult:
        self.statements.append(stmt)
        return _CapturingResult(self.rows)


@pytest.mark.asyncio
async def test_list_exports_projects_octet_length_without_raw_content_and_enforces_integrity() -> None:
    run_id = uuid.uuid4()
    batch_id = uuid.uuid4()
    now = datetime(2026, 12, 3, 5, 0, tzinfo=timezone.utc)

    valid_id = uuid.uuid4()
    missing_id = uuid.uuid4()
    tiny_id = uuid.uuid4()
    mismatch_id = uuid.uuid4()

    session = _CapturingSession(
        rows=[
            SimpleNamespace(
                id=valid_id,
                format="pdf",
                file_size_bytes=26636,
                export_metadata={
                    "document_code": "A2",
                    "document_name": "Building Elevations PDF",
                    "batch_id": str(batch_id),
                },
                exported_at=now,
                content_length=26636,
            ),
            SimpleNamespace(
                id=missing_id,
                format="pdf",
                file_size_bytes=2048,
                export_metadata={"document_code": "A6", "batch_id": str(batch_id)},
                exported_at=now,
                content_length=None,
            ),
            SimpleNamespace(
                id=tiny_id,
                format="pdf",
                file_size_bytes=64,
                export_metadata={"document_code": "A7", "batch_id": str(batch_id)},
                exported_at=now,
                content_length=64,
            ),
            SimpleNamespace(
                id=mismatch_id,
                format="xlsx",
                file_size_bytes=9999,
                export_metadata={"document_code": "BOQ-ARCH", "batch_id": str(batch_id)},
                exported_at=now,
                content_length=256,
            ),
        ]
    )

    listed = await ExportService().list_exports(session, run_id, batch_id=batch_id)  # type: ignore[arg-type]

    assert len(session.statements) == 1
    compiled = str(
        session.statements[0].compile(dialect=postgresql.dialect())
    )
    select_clause = compiled.split(" FROM ", 1)[0]
    assert "octet_length(bim.exports.content) AS content_length" in select_clause
    assert "bim.exports.content," not in select_clause
    assert "bim.exports.metadata ->>" in compiled
    assert "ORDER BY bim.exports.exported_at" in compiled

    assert listed == [
        {
            "id": str(valid_id),
            "document_code": "A2",
            "document_name": "Building Elevations PDF",
            "file_format": "pdf",
            "file_size_bytes": 26636,
            "batch_id": str(batch_id),
            "exported_at": now.isoformat(),
        }
    ]
