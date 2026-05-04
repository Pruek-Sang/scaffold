"""
Structured Error Codes Registry
================================

All API error codes follow the format ``E{status_code}{sequence_number}``.

Auth error codes are defined in ``app/auth/constants.py`` and duplicated
here for discoverability in OpenAPI documentation.

Codes:
    - E401000–E401006: Authentication failures (see app/auth/constants.py)
    - E403001: Insufficient permissions (see app/auth/constants.py)
    - E404001: Resource not found (generic)
    - E404002: Resource not found (specific entity)
    - E409001: Resource already exists
    - E422001: Request validation failed
    - E429001–E429002: Rate limit exceeded (see app/auth/constants.py)
    - E500001: Unexpected server error
"""

from enum import Enum


class ErrorCode(str, Enum):
    """Enumerated error codes for structured API error responses.

    Each member's *value* is the canonical code string; the *name* is
    a human-readable identifier for use in code.
    """

    # ── 404 – Not Found ──────────────────────────────────────────────
    RESOURCE_NOT_FOUND = "E404001"
    """Generic resource-not-found error."""
    ENTITY_NOT_FOUND = "E404002"
    """Specific entity reference could not be located."""

    # ── 409 – Conflict ───────────────────────────────────────────────
    RESOURCE_ALREADY_EXISTS = "E409001"
    """Attempt to create a duplicate resource."""

    # ── 422 – Validation Error ───────────────────────────────────────
    VALIDATION_FAILED = "E422001"
    """Request body or parameters failed Pydantic validation."""

    # ── 500 – Internal Server Error ──────────────────────────────────
    INTERNAL_SERVER_ERROR = "E500001"
    """Unexpected server-side failure."""
