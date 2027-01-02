"""Immutable design source time and identity for one internal export render."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator
from uuid import UUID


@dataclass(frozen=True)
class ArtifactRender:
    source_time: datetime
    export_id: UUID


# No document of this program is released for construction. Every PDF page and every workbook sheet says so.
CONSTRUCTION_NOTICE = "PRELIMINARY / NOT FOR CONSTRUCTION"
current_artifact_render: ContextVar[ArtifactRender | None] = ContextVar("current_artifact_render", default=None)


def source_time_in_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def design_run_source_time(created_at: datetime | None, finished_at: datetime | None) -> datetime | None:
    """Use the recorded finish or the recorded creation for an older inconsistent Run."""
    created = source_time_in_utc(created_at) if created_at is not None else None
    finished = source_time_in_utc(finished_at) if finished_at is not None else None
    if finished is not None and (created is None or finished >= created):
        return finished
    return created


@contextmanager
def artifact_render_scope(source_time: datetime | None, export_id: UUID) -> Iterator[None]:
    render = ArtifactRender(source_time_in_utc(source_time), export_id) if source_time is not None else None
    token = current_artifact_render.set(render)
    try:
        yield
    finally:
        current_artifact_render.reset(token)


def render_source_time() -> datetime:
    context = current_artifact_render.get()
    return context.source_time if context is not None else datetime.now(timezone.utc)


def render_source_date_label() -> str:
    return "Design source" if current_artifact_render.get() is not None else "Generated"
