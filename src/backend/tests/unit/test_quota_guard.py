"""Unit tests for central quota guard & low-quota automation (Part 7).

Tests simulated low caps, last-cycle concurrency race, stale/unknown counters,
failed job reservation release, duplicate request deduplication, blocked-queue
priority, non-resetting storage vs monthly cycle resets, and Neon-down auth lock.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services.quota_guard import (
    QuotaGuard,
    QuotaPriority,
    ResourceCounter,
    WorkEstimate,
)

NOW = datetime(2026, 12, 29, 0, 0, tzinfo=timezone.utc)
RESET = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)
NEXT_RESET = datetime(2027, 2, 1, 0, 0, tzinfo=timezone.utc)


def _guard(
    *,
    egress_used: int | None = 0,
    egress_limit: int = 1000,
    storage_used: int | None = 100,
    storage_limit: int = 1000,
    r2_storage_used: int | None = 200,
    r2_storage_limit: int = 10_000,
    observed_at: datetime | None = NOW,
    neon_healthy: bool = True,
) -> QuotaGuard:
    return QuotaGuard(
        counters={
            "neon_egress_bytes": ResourceCounter(
                name="neon_egress_bytes",
                used=egress_used,
                limit=egress_limit,
                unit="bytes",
                resets_monthly=True,
                observed_at=observed_at,
                baseline_reserve=100,
                lag_buffer=50,
            ),
            "neon_storage_bytes": ResourceCounter(
                name="neon_storage_bytes",
                used=storage_used,
                limit=storage_limit,
                unit="bytes",
                resets_monthly=False,
                observed_at=observed_at,
            ),
            "r2_storage_bytes": ResourceCounter(
                name="r2_storage_bytes",
                used=r2_storage_used,
                limit=r2_storage_limit,
                unit="bytes",
                resets_monthly=False,
                observed_at=observed_at,
            ),
        },
        cycle_reset_at=RESET,
        neon_healthy=neon_healthy,
    )


@pytest.mark.asyncio
async def test_last_cycle_concurrency_race_allows_only_one_team() -> None:
    # Available headroom = 1000 - 450 - 100(baseline) - 50(lag) = 400 bytes -> 1 cycle of 300 bytes.
    guard = _guard(egress_used=450, egress_limit=1000)
    cost = WorkEstimate(neon_egress_bytes=300)

    decisions = await asyncio.gather(
        guard.reserve(request_key="team-a:muji", estimate=cost, priority=QuotaPriority.BLOCKED_WEB_QUEUE, now=NOW),
        guard.reserve(request_key="team-b:hip", estimate=cost, priority=QuotaPriority.BLOCKED_WEB_QUEUE, now=NOW),
    )
    allowed = [d for d in decisions if d.allowed]
    deferred = [d for d in decisions if not d.allowed]
    assert len(allowed) == 1 and len(deferred) == 1
    assert deferred[0].limiting_resource == "neon_egress_bytes"
    assert deferred[0].recommended_route == "ci"
    assert deferred[0].next_check_at == RESET


@pytest.mark.asyncio
async def test_single_remaining_cycle_is_reserved_for_blocked_web_queue() -> None:
    guard = _guard(egress_used=450, egress_limit=1000)  # 400 bytes available = 1 cycle of 300
    cost = WorkEstimate(neon_egress_bytes=300)

    bg = await guard.reserve(request_key="batch-1", estimate=cost, priority=QuotaPriority.BACKGROUND_BATCH, now=NOW)
    assert bg.allowed is False
    assert bg.estimated_cycles_remaining == 1
    assert bg.recommended_route == "ci"

    urgent = await guard.reserve(request_key="blocked-q26", estimate=cost, priority=QuotaPriority.BLOCKED_WEB_QUEUE, now=NOW)
    assert urgent.allowed is True and urgent.reservation is not None


@pytest.mark.asyncio
async def test_duplicate_request_reuses_single_reservation_without_double_counting() -> None:
    guard = _guard(egress_used=0, egress_limit=1000)
    cost = WorkEstimate(neon_egress_bytes=300)

    first = await guard.reserve(request_key="run:muji-left-v1", estimate=cost, now=NOW)
    second = await guard.reserve(request_key="run:muji-left-v1", estimate=cost, now=NOW)
    assert first.allowed and not first.deduplicated
    assert second.allowed and second.deduplicated
    assert second.reservation == first.reservation
    assert guard.pending_for("neon_egress_bytes") == 300


@pytest.mark.asyncio
async def test_stale_and_unknown_counters_pause_risky_actions() -> None:
    stale_guard = _guard(observed_at=NOW - timedelta(hours=3))
    stale_decision = await stale_guard.reserve(
        request_key="stale-1", estimate=WorkEstimate(neon_egress_bytes=100), now=NOW,
    )
    assert stale_decision.allowed is False
    assert stale_decision.estimated_cycles_remaining is None
    assert "stale" in stale_decision.reason

    unknown_guard = _guard(egress_used=None)
    unknown_decision = await unknown_guard.reserve(
        request_key="unknown-1", estimate=WorkEstimate(neon_egress_bytes=100), now=NOW,
    )
    assert unknown_decision.allowed is False
    assert unknown_decision.estimated_cycles_remaining is None
    assert "unknown" in unknown_decision.reason


@pytest.mark.asyncio
async def test_failed_job_releases_reservation_and_records_only_actual_usage() -> None:
    guard = _guard(egress_used=450, egress_limit=1000)
    cost = WorkEstimate(neon_egress_bytes=300)

    first = await guard.reserve(request_key="attempt-1", estimate=cost, priority=QuotaPriority.BLOCKED_WEB_QUEUE, now=NOW)
    assert first.allowed and first.reservation is not None
    await guard.complete(first.reservation.reservation_id, actual=WorkEstimate(neon_egress_bytes=40), failed=True, now=NOW)

    assert guard.pending_for("neon_egress_bytes") == 0
    assert guard.counters["neon_egress_bytes"].used == 490
    retry = await guard.reserve(request_key="attempt-2", estimate=cost, priority=QuotaPriority.BLOCKED_WEB_QUEUE, now=NOW)
    assert retry.allowed is True


@pytest.mark.asyncio
async def test_cycle_reset_zeros_monthly_egress_but_never_resets_continuous_storage() -> None:
    guard = _guard(egress_used=850, egress_limit=1000, storage_used=600, r2_storage_used=4000)
    blocked = await guard.reserve(
        request_key="pre-reset", estimate=WorkEstimate(neon_egress_bytes=200), priority=QuotaPriority.BLOCKED_WEB_QUEUE, now=NOW,
    )
    assert blocked.allowed is False

    guard.advance_cycle(now=RESET, next_reset_at=NEXT_RESET)
    assert guard.counters["neon_egress_bytes"].used == 0
    # Continuous storage MUST NOT reset on billing boundary, and requires a fresh observation after time advances.
    assert guard.counters["neon_storage_bytes"].used == 600
    assert guard.counters["r2_storage_bytes"].used == 4000
    for key in ("neon_storage_bytes", "r2_storage_bytes"):
        c = guard.counters[key]
        guard.counters[key] = ResourceCounter(
            name=c.name, used=c.used, limit=c.limit, unit=c.unit,
            resets_monthly=c.resets_monthly, observed_at=RESET,
        )

    after = await guard.reserve(
        request_key="post-reset",
        estimate=WorkEstimate(neon_egress_bytes=200, neon_storage_bytes=100, r2_storage_bytes=500),
        priority=QuotaPriority.BLOCKED_WEB_QUEUE,
        now=RESET,
    )
    assert after.allowed is True


@pytest.mark.asyncio
async def test_neon_unavailable_never_bypasses_auth_for_r2() -> None:
    guard = _guard(neon_healthy=False)
    decision = await guard.reserve(
        request_key="download-r2-doc",
        estimate=WorkEstimate(r2_class_b_ops=1),
        priority=QuotaPriority.BLOCKED_WEB_QUEUE,
        now=NOW,
    )
    assert decision.allowed is False
    assert decision.allow_r2_auth_bypass is False
    assert decision.recommended_route == "offline_existing"
