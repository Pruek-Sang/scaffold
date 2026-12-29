"""Central quota reservation, capacity estimation, and low-quota deferral policy.

Designed for Neon Free + Cloudflare R2 Standard operation without burning real
quota or claiming zero cost when live billing counters are stale or unknown.

Core invariants:
  - Storage quotas (Neon DB storage, R2 account-wide storage) are continuous
    and NEVER reset at monthly cycle boundaries.
  - Monthly quotas (Neon egress, Neon compute CU-sec, R2 Class A/B ops) reset
    at `cycle_reset_at` while preserving in-flight reservations safely.
  - Unknown or stale counters NEVER assume infinite capacity; risky web actions
    defer cleanly while offline inspection and CI stay available.
  - Single central reservation counts both reported usage and pending in-flight
    reservations, deduplicating identical requests from concurrent teams.
  - When only one cycle remains, live-web blocked queues take priority over
    background/non-urgent batch work.
  - When Neon is unavailable, auth is NEVER bypassed to serve R2 directly.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Literal

NEON_FREE_EGRESS_BYTES = 5 * 1024 * 1024 * 1024
NEON_FREE_STORAGE_BYTES = 1 * 1024 * 1024 * 1024
NEON_FREE_COMPUTE_CU_SECONDS = 100 * 3600
R2_FREE_STORAGE_BYTES = 10 * 1024 * 1024 * 1024
R2_FREE_CLASS_A_OPS = 1_000_000
R2_FREE_CLASS_B_OPS = 10_000_000


class QuotaPriority(str, Enum):
    BLOCKED_WEB_QUEUE = "blocked_web_queue"
    STANDARD_WEB = "standard_web"
    BACKGROUND_BATCH = "background_batch"


@dataclass(frozen=True)
class ResourceCounter:
    """One metered resource with explicit limit, freshness, and reset semantics."""

    name: str
    used: int | None
    limit: int
    unit: str
    resets_monthly: bool
    observed_at: datetime | None = None
    max_staleness_seconds: int = 3600
    baseline_reserve: int = 0
    lag_buffer: int = 0

    def status(self, now: datetime) -> Literal["fresh", "stale", "unknown"]:
        if self.used is None or self.observed_at is None:
            return "unknown"
        if (now - self.observed_at).total_seconds() > self.max_staleness_seconds:
            return "stale"
        return "fresh"

    def available(self, *, pending: int = 0) -> int | None:
        if self.used is None:
            return None
        remaining = self.limit - self.used - pending - self.baseline_reserve - self.lag_buffer
        return max(0, remaining)


@dataclass(frozen=True)
class WorkEstimate:
    """Estimated resource footprint of one workflow action (e.g. one house run + export)."""

    neon_egress_bytes: int = 0
    neon_storage_bytes: int = 0
    neon_compute_cu_seconds: int = 0
    r2_storage_bytes: int = 0
    r2_class_a_ops: int = 0
    r2_class_b_ops: int = 0

    def amount_for(self, resource_name: str) -> int:
        return int(getattr(self, resource_name, 0))


@dataclass(frozen=True)
class QuotaReservation:
    reservation_id: str
    request_key: str
    priority: QuotaPriority
    estimate: WorkEstimate
    created_at: datetime


@dataclass(frozen=True)
class QuotaDecision:
    allowed: bool
    deduplicated: bool = False
    reservation: QuotaReservation | None = None
    reason: str = "ok"
    recommended_route: Literal["live_web", "ci", "offline_existing", "defer"] = "live_web"
    limiting_resource: str | None = None
    estimated_cycles_remaining: int | None = None
    next_check_at: datetime | None = None
    allow_r2_auth_bypass: bool = False


@dataclass
class QuotaGuard:
    """Thread/async-safe central quota coordinator with simulated-cap test support."""

    counters: dict[str, ResourceCounter]
    cycle_reset_at: datetime
    neon_healthy: bool = True
    check_interval_seconds: int = 900
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    _pending: dict[str, QuotaReservation] = field(default_factory=dict, init=False, repr=False)
    _by_request_key: dict[str, str] = field(default_factory=dict, init=False, repr=False)
    _seq: int = field(default=0, init=False, repr=False)

    def pending_for(self, resource_name: str) -> int:
        return sum(res.estimate.amount_for(resource_name) for res in self._pending.values())

    def estimated_cycles_remaining(
        self,
        unit_cost: WorkEstimate,
        *,
        now: datetime | None = None,
    ) -> tuple[int | None, str | None]:
        """Compute bottleneck cycles remaining across all fresh resources.

        Returns `(None, resource_name)` when any required counter is unknown or stale.
        """
        current = now or datetime.now(timezone.utc)
        min_cycles: int | None = None
        bottleneck: str | None = None
        for name, counter in self.counters.items():
            cost = unit_cost.amount_for(name)
            if cost <= 0:
                continue
            if counter.status(current) != "fresh":
                return None, name
            avail = counter.available(pending=self.pending_for(name))
            if avail is None:
                return None, name
            cycles = avail // cost
            if min_cycles is None or cycles < min_cycles:
                min_cycles = cycles
                bottleneck = name
        return min_cycles, bottleneck

    def advance_cycle(self, *, now: datetime, next_reset_at: datetime) -> None:
        """Reset only monthly-resetting counters on a new billing cycle.

        Continuous storage counters (`resets_monthly=False`) are NEVER zeroed.
        """
        if now < self.cycle_reset_at:
            return
        updated: dict[str, ResourceCounter] = {}
        for name, counter in self.counters.items():
            if counter.resets_monthly and counter.used is not None:
                updated[name] = ResourceCounter(
                    name=counter.name,
                    used=0,
                    limit=counter.limit,
                    unit=counter.unit,
                    resets_monthly=True,
                    observed_at=now,
                    max_staleness_seconds=counter.max_staleness_seconds,
                    baseline_reserve=counter.baseline_reserve,
                    lag_buffer=counter.lag_buffer,
                )
            else:
                updated[name] = counter
        self.counters = updated
        self.cycle_reset_at = next_reset_at

    async def reserve(
        self,
        *,
        request_key: str,
        estimate: WorkEstimate,
        priority: QuotaPriority = QuotaPriority.STANDARD_WEB,
        unit_cycle_cost: WorkEstimate | None = None,
        now: datetime | None = None,
    ) -> QuotaDecision:
        """Atomically reserve quota for one action, or return a safe deferral plan."""
        current = now or datetime.now(timezone.utc)
        async with self._lock:
            if not self.neon_healthy:
                return QuotaDecision(
                    allowed=False,
                    reason="Neon database unavailable; never bypass authorization to read R2 directly",
                    recommended_route="offline_existing",
                    limiting_resource="neon_availability",
                    next_check_at=current + timedelta(seconds=self.check_interval_seconds),
                    allow_r2_auth_bypass=False,
                )

            existing_id = self._by_request_key.get(request_key)
            if existing_id is not None and existing_id in self._pending:
                return QuotaDecision(
                    allowed=True,
                    deduplicated=True,
                    reservation=self._pending[existing_id],
                    reason="Reusing active reservation for identical request",
                    recommended_route="live_web",
                )

            for name, counter in self.counters.items():
                needed = estimate.amount_for(name)
                if needed <= 0:
                    continue
                state = counter.status(current)
                if state != "fresh":
                    return QuotaDecision(
                        allowed=False,
                        reason=f"Counter '{name}' is {state}; pausing risky live-web action until refreshed",
                        recommended_route="ci",
                        limiting_resource=name,
                        estimated_cycles_remaining=None,
                        next_check_at=current + timedelta(seconds=self.check_interval_seconds),
                    )
                avail = counter.available(pending=self.pending_for(name))
                if avail is None or avail < needed:
                    return QuotaDecision(
                        allowed=False,
                        reason=f"Insufficient '{name}' headroom ({avail} < {needed} {counter.unit})",
                        recommended_route="ci" if counter.resets_monthly else "offline_existing",
                        limiting_resource=name,
                        estimated_cycles_remaining=0,
                        next_check_at=self.cycle_reset_at if counter.resets_monthly else (
                            current + timedelta(seconds=self.check_interval_seconds)
                        ),
                    )

            cycle_probe = unit_cycle_cost or estimate
            cycles_left, bottleneck = self.estimated_cycles_remaining(cycle_probe, now=current)
            if (
                cycles_left is not None
                and cycles_left <= 1
                and priority != QuotaPriority.BLOCKED_WEB_QUEUE
            ):
                return QuotaDecision(
                    allowed=False,
                    reason="Only 1 cycle remains; reserving remaining live-web headroom for blocked queues",
                    recommended_route="ci",
                    limiting_resource=bottleneck,
                    estimated_cycles_remaining=cycles_left,
                    next_check_at=current + timedelta(seconds=self.check_interval_seconds),
                )

            self._seq += 1
            res_id = f"qres-{self._seq}"
            reservation = QuotaReservation(
                reservation_id=res_id,
                request_key=request_key,
                priority=priority,
                estimate=estimate,
                created_at=current,
            )
            self._pending[res_id] = reservation
            self._by_request_key[request_key] = res_id
            return QuotaDecision(
                allowed=True,
                deduplicated=False,
                reservation=reservation,
                reason="reserved",
                recommended_route="live_web",
                limiting_resource=bottleneck,
                estimated_cycles_remaining=cycles_left,
            )

    async def complete(
        self,
        reservation_id: str,
        *,
        actual: WorkEstimate | None = None,
        failed: bool = False,
        now: datetime | None = None,
    ) -> None:
        """Release reservation on completion or failure, recording actual usage when provided."""
        current = now or datetime.now(timezone.utc)
        async with self._lock:
            res = self._pending.pop(reservation_id, None)
            if res is None:
                return
            if self._by_request_key.get(res.request_key) == reservation_id:
                self._by_request_key.pop(res.request_key, None)
            applied = actual if actual is not None else (WorkEstimate() if failed else res.estimate)
            updated: dict[str, ResourceCounter] = {}
            for name, counter in self.counters.items():
                delta = applied.amount_for(name)
                if delta > 0 and counter.used is not None:
                    updated[name] = ResourceCounter(
                        name=counter.name,
                        used=counter.used + delta,
                        limit=counter.limit,
                        unit=counter.unit,
                        resets_monthly=counter.resets_monthly,
                        observed_at=current,
                        max_staleness_seconds=counter.max_staleness_seconds,
                        baseline_reserve=counter.baseline_reserve,
                        lag_buffer=counter.lag_buffer,
                    )
                else:
                    updated[name] = counter
            self.counters = updated
