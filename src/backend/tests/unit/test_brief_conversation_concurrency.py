"""Unit tests for concurrent conversation allocation in Brief API (_get_or_create_conversation)."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.api.brief import _get_or_create_conversation


class _FakeScalarResult:
    def __init__(self, value: int) -> None:
        self._value = value

    def scalar_one(self) -> int:
        return self._value


class _FakeConcurrentSession:
    """Minimal AsyncSession stub that simulates uq_bim_conversations_project_number races."""

    def __init__(self, max_sequence: list[int], fail_flushes: int) -> None:
        self._max_sequence = list(max_sequence)
        self._fail_flushes = fail_flushes
        self.added: list[Any] = []
        self.flush_calls = 0
        self.savepoint_entries = 0
        self.savepoint_rollbacks = 0

    async def execute(self, _stmt: Any) -> _FakeScalarResult:
        value = self._max_sequence.pop(0) if len(self._max_sequence) > 1 else self._max_sequence[0]
        return _FakeScalarResult(value)

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    @asynccontextmanager
    async def begin_nested(self):
        self.savepoint_entries += 1
        try:
            yield
        except Exception:
            self.savepoint_rollbacks += 1
            raise

    async def flush(self) -> None:
        self.flush_calls += 1
        if self.flush_calls <= self._fail_flushes:
            orig = MagicMock()
            orig.__str__ = lambda _self: (
                'duplicate key value violates unique constraint "uq_bim_conversations_project_number"'
            )
            raise IntegrityError("INSERT INTO bim.conversations ...", {}, orig)


@pytest.mark.asyncio
async def test_get_or_create_conversation_retries_on_unique_violation() -> None:
    """A concurrent conversation_no race must retry cleanly via savepoint instead of returning 500."""
    project_id = uuid.uuid4()
    db = _FakeConcurrentSession(max_sequence=[1, 2], fail_flushes=1)

    conv = await _get_or_create_conversation(project_id, None, db)  # type: ignore[arg-type]

    assert conv.project_id == project_id
    assert conv.conversation_no == 3
    assert db.flush_calls == 2
    assert db.savepoint_entries == 2
    assert db.savepoint_rollbacks == 1


@pytest.mark.asyncio
async def test_get_or_create_conversation_returns_409_when_retries_exhausted() -> None:
    """Exhausted unique-constraint retries must raise HTTP 409 rather than unhandled 500."""
    project_id = uuid.uuid4()
    db = _FakeConcurrentSession(max_sequence=[1], fail_flushes=20)

    with pytest.raises(HTTPException) as exc_info:
        await _get_or_create_conversation(project_id, None, db)  # type: ignore[arg-type]

    assert exc_info.value.status_code == 409
    assert db.flush_calls == 8
    assert db.savepoint_rollbacks == 8
