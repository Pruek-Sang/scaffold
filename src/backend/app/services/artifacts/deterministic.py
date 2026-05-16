"""
Deterministic Generation Utilities for SCAFFOLD Artifacts
==========================================================
All ID generation, timestamping, and hashing functions are
deterministic — given the same seed and input, they always
produce the same output. This is critical for golden test
reproducibility.

Namespace
---------
``NAMESPACE_SCAFFOLD`` — a fixed UUID namespace derived from the
"scaffold.invalid" domain. Every deterministic UUID is a UUID v5
under this namespace.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

# ── Fixed namespace for all SCAFFOLD deterministic UUIDs ─────────────────
NAMESPACE_SCAFFOLD = uuid.UUID("12345678-1234-5678-1234-567812345678")

# ── Base timestamp for deterministic generation ──────────────────────────
_BASE_TIMESTAMP = datetime(2026, 1, 1, tzinfo=timezone.utc)


def deterministic_uuid(
    name: str,
    namespace: Optional[uuid.UUID] = None,
) -> str:
    """Generate a deterministic UUID v5 from *name*.

    Parameters
    ----------
    name : str
        Input string used to derive the UUID (e.g. "wall.floor1.living_room.01").
    namespace : uuid.UUID, optional
        UUID namespace. Defaults to ``NAMESPACE_SCAFFOLD``.

    Returns
    -------
    str
        A UUID v5 hex string (e.g. ``"550e8400-e29b-41d4-a716-446655440000"``).

    Examples
    --------
    >>> deterministic_uuid("floor.1")
    'a1b2c3d4-...'  # stable across calls
    """
    ns = namespace or NAMESPACE_SCAFFOLD
    return str(uuid.uuid5(ns, name))


def deterministic_timestamp(seed: int) -> str:
    """Generate a deterministic ISO 8601 UTC timestamp from *seed*.

    The timestamp is computed as ``2026-01-01T00:00:00+00:00 + seed seconds``.

    Parameters
    ----------
    seed : int
        Integer offset in seconds from the base date.

    Returns
    -------
    str
        ISO 8601 formatted UTC timestamp, e.g.
        ``"2026-01-01T00:01:40+00:00"`` for seed=100.

    Examples
    --------
    >>> deterministic_timestamp(0)
    '2026-01-01T00:00:00+00:00'
    >>> deterministic_timestamp(86400)
    '2026-01-02T00:00:00+00:00'
    """
    dt = _BASE_TIMESTAMP + timedelta(seconds=seed)
    return dt.isoformat()


def compute_brief_hash(brief_text: str) -> str:
    """SHA-256 hash of canonical normalized brief text.

    Normalisation: strip leading/trailing whitespace, lower-case.

    Parameters
    ----------
    brief_text : str
        Raw input brief text.

    Returns
    -------
    str
        Lower-case hex digest (64 chars).

    Examples
    --------
    >>> compute_brief_hash("Hello")
    '185f8db32271fe25f561a6fc938b2e264306ec304eda518007d1764826381969'
    """
    normalized = brief_text.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def compute_ir_hash(cair_json: str) -> str:
    """SHA-256 hash of serialised CAIR JSON for round-trip verification.

    Parameters
    ----------
    cair_json : str
        JSON-serialised ``CanonicalArtifactIR``.

    Returns
    -------
    str
        Lower-case hex digest (64 chars).

    Examples
    --------
    >>> compute_ir_hash('{"ir_version": "1.1"}')
    'f3f8b8f9...'
    """
    return hashlib.sha256(cair_json.encode("utf-8")).hexdigest()
