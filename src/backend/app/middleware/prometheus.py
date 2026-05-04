"""Prometheus metrics setup — login attempts, refresh events, rate limit hits.

Uses prometheus-fastapi-instrumentator with default latency histograms and
application-specific counters.

Call setup_metrics(app) from main.py after creating the FastAPI app.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator

logger = logging.getLogger("scaffold.middleware.prometheus")

# ---------------------------------------------------------------------------
# Custom application-level counters
# ---------------------------------------------------------------------------

login_attempts_total = Counter(
    "scaffold_login_attempts_total",
    "Total login attempts (success + failure)",
    labelnames=["status"],
)

refresh_events_total = Counter(
    "scaffold_refresh_events_total",
    "Total refresh token rotation events",
    labelnames=["status"],
)

rate_limit_hits = Counter(
    "scaffold_rate_limit_hits_total",
    "Total rate limit violations",
    labelnames=["route"],
)


def setup_metrics(app: FastAPI) -> Instrumentator:
    """Configure and install the Prometheus instrumentator on the app.

    Uses default latency buckets from prometheus-fastapi-instrumentator.
    Custom latency histograms are not passed via .add() — the default
    Instrumentator already provides request duration histograms.

    Returns the Instrumentator instance for further customization.
    """
    instrumentator = Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        should_respect_env_var=True,
        env_var_name="PROMETHEUS_ENABLED",
    )

    instrumentator.instrument(app).expose(app)

    logger.info("Prometheus instrumentation installed")
    return instrumentator
