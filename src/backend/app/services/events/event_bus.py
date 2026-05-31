"""
In-process async event bus using callback pattern.

Provides a simple observer/pubsub mechanism for intra-process event
dispatch. No Redis or external message broker required — events are
fire-and-forget within the current process boundary.

Subscribers register via subscribe(event_type, handler). Emitters
call await emit(event_type, payload). All handlers run sequentially;
exceptions are logged but do not propagate to the emitter.

Usage:

    from app.services.events import EventBus, SPEC_CREATED

    async def on_spec_created(payload: dict) -> None:
        logger.info("Spec created: %s", payload["spec_id"])

    EventBus.subscribe(SPEC_CREATED, on_spec_created)

    # Elsewhere:
    await EventBus.emit(SPEC_CREATED, {"spec_id": str(spec.id)})
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Coroutine

logger = logging.getLogger("scaffold.events")

EventHandler = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]

# ── Event type constants ────────────────────────────────────────────────

SPEC_CREATED = "spec.created"
"""Emitted when a new project spec version is created."""

SPEC_UPDATED = "spec.updated"
"""Emitted when an existing project spec is modified."""

SPEC_FINALIZED = "spec.finalized"
"""Emitted when a project spec is marked as finalized (immutable)."""

SPEC_REVISED = "spec.revised"
"""Emitted when a spec is revised via inline LOD 200-300 field edit."""

ASSUMPTION_CHANGED = "assumption.changed"
"""Emitted when an assumption's value or status changes."""

OBJECT_CREATED = "object.created"
"""Emitted when a discipline object (room, element, etc.) is created."""

OBJECT_UPDATED = "object.updated"
"""Emitted when a discipline object is modified."""

OBJECT_DELETED = "object.deleted"
"""Emitted when a discipline object is deleted."""


class EventBus:
    """Simple in-process async event bus.

    Subscribers register with subscribe(event_type, handler).
    Emitters call await emit(event_type, payload).

    Handlers are invoked fire-and-forget: exceptions are logged but
    do not propagate to the emitter.
    """

    _subscribers: dict[str, list[EventHandler]] = {}

    @classmethod
    def subscribe(cls, event_type: str, handler: EventHandler) -> None:
        """Register a handler for an event type.

        Args:
            event_type: The event type to subscribe to (e.g. ``"spec.created"``).
            handler: An async callable accepting a single dict payload arg.

        Raises:
            TypeError: If handler is not a callable.
        """
        if not callable(handler):
            raise TypeError("handler must be a callable")
        cls._subscribers.setdefault(event_type, []).append(handler)
        logger.debug("EventBus: subscribed %s to %s", handler.__name__, event_type)

    @classmethod
    async def emit(cls, event_type: str, payload: dict[str, Any]) -> None:
        """Emit an event to all registered handlers.

        All handlers run sequentially. For parallel execution, wrap
        calls in ``asyncio.gather()`` at the call site.

        Args:
            event_type: The event type to emit.
            payload: A dictionary payload passed to each handler.
        """
        handlers = cls._subscribers.get(event_type, [])
        if not handlers:
            logger.debug("EventBus: no handlers for %s", event_type)
            return

        logger.debug(
            "EventBus: emitting %s to %d handler(s)",
            event_type,
            len(handlers),
        )
        for handler in handlers:
            try:
                await handler(payload)
            except Exception:
                logger.exception(
                    "EventBus: handler %s failed for %s",
                    handler.__name__,
                    event_type,
                )

    @classmethod
    def clear(cls) -> None:
        """Remove all subscribers. Intended for use in tests."""
        cls._subscribers.clear()
        logger.debug("EventBus: all subscribers cleared")

    @classmethod
    def unsubscribe_all(cls, event_type: str | None = None) -> None:
        """Remove all subscribers for an optional event type.

        Args:
            event_type: If provided, only clear handlers for this type.
                        If None, clear all handlers (same as :meth:`clear`).
        """
        if event_type is not None:
            cls._subscribers.pop(event_type, None)
            logger.debug("EventBus: cleared subscribers for %s", event_type)
        else:
            cls.clear()
