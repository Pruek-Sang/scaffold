"""
Unit tests for EventBus subscribe/emit/clear.

Tests the pure-logic methods of :class:`app.services.events.event_bus.EventBus`:
  - subscribe
  - emit
  - clear
  - unsubscribe_all

No database access is required for these tests.
"""

from __future__ import annotations

import logging
from typing import Any

import pytest

from app.services.events.event_bus import EventBus, EventHandler

pytestmark = pytest.mark.asyncio

# Test event types
TEST_EVENT_ALPHA = "test.alpha"
TEST_EVENT_BETA = "test.beta"


# ── Fixtures ─────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _reset_event_bus() -> None:
    """Clear all subscribers before and after every test."""
    EventBus.clear()
    yield
    EventBus.clear()


# ── Subscribe + Emit ─────────────────────────────────────────────────


class TestSubscribeAndEmit:
    """subscribe registers callables; emit invokes them with payload."""

    async def test_subscribe_and_emit_calls_handler(self) -> None:
        """Handler receives the payload dict."""
        received: list[dict[str, Any]] = []

        async def handler(payload: dict[str, Any]) -> None:
            received.append(payload)

        EventBus.subscribe(TEST_EVENT_ALPHA, handler)
        await EventBus.emit(TEST_EVENT_ALPHA, {"key": "value"})

        assert len(received) == 1
        assert received[0] == {"key": "value"}

    async def test_multiple_handlers_for_same_event(self) -> None:
        """All handlers registered for the same event type are called."""
        results: list[int] = []

        async def handler_a(_: dict[str, Any]) -> None:
            results.append(1)

        async def handler_b(_: dict[str, Any]) -> None:
            results.append(2)

        EventBus.subscribe(TEST_EVENT_ALPHA, handler_a)
        EventBus.subscribe(TEST_EVENT_ALPHA, handler_b)
        await EventBus.emit(TEST_EVENT_ALPHA, {})

        assert sorted(results) == [1, 2]

    async def test_emit_separate_events(self) -> None:
        """Handlers for different event types are isolated."""
        alpha_received: list[str] = []
        beta_received: list[str] = []

        async def alpha_handler(payload: dict[str, Any]) -> None:
            alpha_received.append(payload.get("type", ""))

        async def beta_handler(payload: dict[str, Any]) -> None:
            beta_received.append(payload.get("type", ""))

        EventBus.subscribe(TEST_EVENT_ALPHA, alpha_handler)
        EventBus.subscribe(TEST_EVENT_BETA, beta_handler)

        await EventBus.emit(TEST_EVENT_ALPHA, {"type": "alpha"})
        await EventBus.emit(TEST_EVENT_BETA, {"type": "beta"})

        assert alpha_received == ["alpha"]
        assert beta_received == ["beta"]


# ── Emit with no subscribers ─────────────────────────────────────────


class TestEmitNoSubscribers:
    """emit with no subscribers is a no-op (no error)."""

    async def test_emit_with_no_subscribers(self) -> None:
        """No subscribers for event type — should not raise."""
        await EventBus.emit(TEST_EVENT_ALPHA, {"key": "val"})

    async def test_emit_unknown_event_type(self) -> None:
        """Unknown event type with no subscribers — should not raise."""
        await EventBus.emit("nonexistent.event", {})


# ── Handler exception isolation ──────────────────────────────────────


class TestHandlerExceptionIsolation:
    """A failing handler must not prevent other handlers from running."""

    async def test_handler_exception_does_not_propagate(self) -> None:
        """emit does not raise when a handler raises."""
        async def failing_handler(_: dict[str, Any]) -> None:
            raise RuntimeError("Handler failure")

        EventBus.subscribe(TEST_EVENT_ALPHA, failing_handler)
        # Should not raise
        await EventBus.emit(TEST_EVENT_ALPHA, {})

    async def test_other_handlers_run_after_failure(self) -> None:
        """Other handlers still run after one handler fails."""
        results: list[str] = []

        async def failing_handler(_: dict[str, Any]) -> None:
            raise RuntimeError("I fail")

        async def working_handler(_: dict[str, Any]) -> None:
            results.append("ok")

        EventBus.subscribe(TEST_EVENT_ALPHA, failing_handler)
        EventBus.subscribe(TEST_EVENT_ALPHA, working_handler)

        await EventBus.emit(TEST_EVENT_ALPHA, {})

        assert results == ["ok"]


# ── Clear ────────────────────────────────────────────────────────────


class TestClear:
    """clear removes all subscribers across all event types."""

    async def test_clear_removes_all_subscribers(self) -> None:
        """After clear, no handlers are called."""
        called = False

        async def handler(_: dict[str, Any]) -> None:
            nonlocal called
            called = True

        EventBus.subscribe(TEST_EVENT_ALPHA, handler)
        EventBus.clear()
        await EventBus.emit(TEST_EVENT_ALPHA, {})

        assert called is False


# ── Unsubscribe all for specific event type ──────────────────────────


class TestUnsubscribeAll:
    """unsubscribe_all removes handlers for a given event type."""

    async def test_unsubscribe_all_specific_event(self) -> None:
        """Handlers for a specific event type are removed."""
        alpha_called = False
        beta_called = False

        async def alpha_handler(_: dict[str, Any]) -> None:
            nonlocal alpha_called
            alpha_called = True

        async def beta_handler(_: dict[str, Any]) -> None:
            nonlocal beta_called
            beta_called = True

        EventBus.subscribe(TEST_EVENT_ALPHA, alpha_handler)
        EventBus.subscribe(TEST_EVENT_BETA, beta_handler)

        EventBus.unsubscribe_all(TEST_EVENT_ALPHA)

        await EventBus.emit(TEST_EVENT_ALPHA, {})
        await EventBus.emit(TEST_EVENT_BETA, {})

        assert alpha_called is False
        assert beta_called is True

    async def test_unsubscribe_all_none_clears_all(self) -> None:
        """unsubscribe_all(None) should clear all handlers (same as clear)."""
        called = False

        async def handler(_: dict[str, Any]) -> None:
            nonlocal called
            called = True

        EventBus.subscribe(TEST_EVENT_ALPHA, handler)
        EventBus.unsubscribe_all(None)
        await EventBus.emit(TEST_EVENT_ALPHA, {})

        assert called is False


# ── Non-callable handler ─────────────────────────────────────────────


class TestNonCallableHandler:
    """subscribe must raise TypeError when handler is not callable."""

    def test_non_callable_raises_type_error(self) -> None:
        """Passing a string instead of a callable raises TypeError."""
        with pytest.raises(TypeError, match="handler must be a callable"):
            EventBus.subscribe(TEST_EVENT_ALPHA, "not_a_function")  # type: ignore[arg-type]

    def test_none_raises_type_error(self) -> None:
        """Passing None instead of a callable raises TypeError."""
        with pytest.raises(TypeError, match="handler must be a callable"):
            EventBus.subscribe(TEST_EVENT_ALPHA, None)  # type: ignore[arg-type]
