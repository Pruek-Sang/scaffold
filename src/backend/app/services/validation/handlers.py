"""
Validation Event Handlers — Fire-and-Forget Auto-Validation
=============================================================
Subscribes to ``SPEC_UPDATED``, ``OBJECT_CREATED``, ``OBJECT_UPDATED``,
and ``OBJECT_DELETED`` events to automatically trigger diff validation
when spec data changes.

Each handler creates its own database session and engine instance to
avoid lifecycle coupling with the FastAPI request pipeline.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import get_engine
from app.models.run_results import DesignRun
from app.services.validation.engine import ValidationEngine

logger = logging.getLogger("scaffold.validation.handlers")

# ── Session factory (lazy, one per handler invocation) ────────────────────

def _get_session() -> AsyncSession:
    """Return a standalone AsyncSession (not tied to a request)."""
    factory = async_sessionmaker(
        bind=get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return factory()


# ── Helpers ────────────────────────────────────────────────────────────────

async def _get_or_create_design_run(
    session: AsyncSession,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
) -> DesignRun:
    """Get or create a pending design run.

    Queries for an existing pending run first. Falls back to any
    available StandardProfile (not just active), then raises if none found.
    """
    from app.models.run_results import DesignRun

    stmt = (
        select(DesignRun)
        .where(
            DesignRun.project_id == project_id,
            DesignRun.spec_id == spec_id,
            DesignRun.status == "pending",
        )
        .order_by(DesignRun.created_at.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    design_run = result.scalars().first()

    if design_run is not None:
        return design_run

    from app.models.catalog import StandardProfile

    # Try active profile first, then any profile
    profile_stmt = (
        select(StandardProfile)
        .where(StandardProfile.is_active.is_(True))
        .limit(1)
    )
    profile_result = await session.execute(profile_stmt)
    profile = profile_result.scalars().first()

    if profile is None:
        # Fallback: any standard profile
        any_stmt = select(StandardProfile).limit(1)
        any_result = await session.execute(any_stmt)
        profile = any_result.scalars().first()

    if profile is None:
        raise ValueError(
            "No standard profile found — seed data required to create a design run",
        )

    design_run = DesignRun(
        project_id=project_id,
        spec_id=spec_id,
        standard_profile_id=profile.id,
        status="pending",
        input_snapshot={},
    )
    session.add(design_run)
    await session.commit()
    await session.refresh(design_run)
    return design_run


async def _run_diff_validation(
    project_id: str,
    spec_id: str,
    changed_fields: set[str],
) -> None:
    """Fire-and-forget diff validation.

    Creates its own session and engine, performs the validation,
    and logs outcome. Errors are caught and logged — never propagated.
    """
    import uuid

    session = _get_session()
    try:
        pid = uuid.UUID(project_id)
        sid = uuid.UUID(spec_id)

        design_run = await _get_or_create_design_run(session, pid, sid)

        engine = ValidationEngine(session)
        results = await engine.run_diff_validation(
            project_id=pid,
            spec_id=sid,
            design_run_id=design_run.id,
            changed_fields=changed_fields,
        )

        logger.info(
            "Auto-validation complete: project=%s spec=%s fields=%s results=%d",
            project_id, spec_id, changed_fields, len(results),
        )
    except Exception:
        logger.exception(
            "Auto-validation failed: project=%s spec=%s fields=%s",
            project_id, spec_id, changed_fields,
        )
    finally:
        await session.close()


async def _run_full_validation(
    project_id: str,
    spec_id: str,
) -> None:
    """Fire-and-forget full validation.

    Creates its own session and engine, performs full validation
    against all active rules, and logs outcome.
    """
    import uuid

    session = _get_session()
    try:
        pid = uuid.UUID(project_id)
        sid = uuid.UUID(spec_id)

        design_run = await _get_or_create_design_run(session, pid, sid)

        engine = ValidationEngine(session)
        results = await engine.run_full_validation(
            project_id=pid,
            spec_id=sid,
            design_run_id=design_run.id,
        )

        logger.info(
            "Auto-validation complete: project=%s spec=%s full results=%d",
            project_id, spec_id, len(results),
        )
    except Exception:
        logger.exception(
            "Auto-validation failed: project=%s spec=%s full",
            project_id, spec_id,
        )
    finally:
        await session.close()


# ── Handlers ───────────────────────────────────────────────────────────────

async def handle_spec_updated(payload: dict[str, Any]) -> None:
    """Handle ``SPEC_UPDATED`` event — trigger diff or full validation.

    The ``SPEC_UPDATED`` payload carries ``spec_id``, ``project_id``,
    and optionally ``changed_fields``. If ``changed_fields`` is present
    and non-empty, runs diff validation against those fields. Otherwise
    falls back to full validation (all rules).
    """
    spec_id: str | None = payload.get("spec_id")
    project_id: str | None = payload.get("project_id")

    if not spec_id or not project_id:
        logger.warning("SPEC_UPDATED payload missing spec_id or project_id: %s", payload)
        return

    logger.debug(
        "SPEC_UPDATED handler: project=%s spec=%s", project_id, spec_id,
    )

    changed_fields = set(payload.get("changed_fields", []))

    import asyncio

    if changed_fields:
        asyncio.ensure_future(
            _run_diff_validation(project_id, spec_id, changed_fields),
        )
    else:
        asyncio.ensure_future(
            _run_full_validation(project_id, spec_id),
        )


async def handle_object_changed(payload: dict[str, Any]) -> None:
    """Handle ``OBJECT_CREATED`` / ``OBJECT_UPDATED`` / ``OBJECT_DELETED`` —
    trigger diff or full validation when discipline objects change.

    Expects payload with ``project_id``, ``spec_id``, and optional
    ``changed_fields``. If ``changed_fields`` is present and non-empty,
    runs diff validation against those fields. Otherwise falls back to
    full validation (all rules).
    """
    project_id: str | None = payload.get("project_id")
    spec_id: str | None = payload.get("spec_id")

    if not project_id or not spec_id:
        logger.debug(
            "OBJECT_CHANGED payload missing project_id or spec_id: %s", payload,
        )
        return

    changed_fields_raw: Any = payload.get("changed_fields", [])
    if isinstance(changed_fields_raw, list):
        changed_fields = set(str(f) for f in changed_fields_raw)
    else:
        changed_fields = set()

    logger.debug(
        "OBJECT_CHANGED handler: project=%s spec=%s fields=%s",
        project_id, spec_id, changed_fields,
    )

    import asyncio

    if changed_fields:
        asyncio.ensure_future(
            _run_diff_validation(project_id, spec_id, changed_fields),
        )
    else:
        asyncio.ensure_future(
            _run_full_validation(project_id, spec_id),
        )
