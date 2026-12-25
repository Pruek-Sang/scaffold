"""Keep a claim alive while its worker lives, so a killed server frees the work within minutes."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from typing import Any

from app.core import database

logger = logging.getLogger("scaffold.worker_lease")

# Long enough for a busy renderer to miss several renewals in a row.
WORKER_LEASE = timedelta(minutes=3)
RENEW_SECONDS = 20.0


@asynccontextmanager
async def renewed(statement: Any) -> AsyncIterator[None]:
    """Run an UPDATE that extends one owned claim every few seconds until the block ends."""

    async def renew() -> None:
        while True:
            await asyncio.sleep(RENEW_SECONDS)
            try:
                async with database._get_session_factory()() as db:
                    await db.execute(statement.execution_options(synchronize_session=False))
                    await db.commit()
            except Exception as exc:  # The next renewal may still arrive before the claim ends.
                logger.warning("A claim was not renewed: %s", type(exc).__name__)

    task = asyncio.create_task(renew())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
