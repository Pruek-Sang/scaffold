"""Keep ProjectSpec identity independent from document/schema versions."""

from __future__ import annotations

from typing import Any


def verified_spec_version(snapshot: dict[str, Any], bound_version: object) -> int:
    """Permit a missing legacy pin only with a proven project/spec binding."""
    if type(bound_version) is not int or bound_version < 1:
        raise ValueError("ProjectSpec version cannot be verified")
    pin = snapshot.get("version", bound_version)
    if type(pin) is not int or pin != bound_version:
        raise ValueError("Snapshot version conflicts with bound ProjectSpec")
    return bound_version
