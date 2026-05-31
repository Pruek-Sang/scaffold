"""
Events package — in-process async event bus.

Provides the EventBus singleton for fire-and-forget event emission
within the current process. No Redis or external dependencies required.
"""

from __future__ import annotations

from app.services.events.event_bus import (
    ASSUMPTION_CHANGED,
    OBJECT_CREATED,
    OBJECT_DELETED,
    OBJECT_UPDATED,
    SPEC_CREATED,
    SPEC_FINALIZED,
    SPEC_REVISED,
    SPEC_UPDATED,
    EventBus,
)

__all__ = [
    "EventBus",
    "SPEC_CREATED",
    "SPEC_UPDATED",
    "SPEC_FINALIZED",
    "SPEC_REVISED",
    "ASSUMPTION_CHANGED",
    "OBJECT_CREATED",
    "OBJECT_UPDATED",
    "OBJECT_DELETED",
]
