"""Per-operation reuse of an independently solved, unrated physical roof.

This is not a cache of engineering evidence. Only exact current source
geometry and support context are reusable inside one export operation.
The saved result, if present, must still agree with the recomputation.
Issued documents and legacy calculations always use their normal replay.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Hashable
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from typing import Any
from uuid import UUID

_CACHE: ContextVar[dict[Hashable, dict[str, Any]] | None] = ContextVar("roof_unrated_replay_scope", default=None)
REPORT = "frame_analysis_report"
MAX_ROOFS = 4


@contextmanager
def roof_replay_scope():
    """Fresh independent operation; nested scopes do not inherit results."""
    cache = {}
    token = _CACHE.set(cache)
    try:
        yield
    finally:
        cache.clear()
        _CACHE.reset(token)


def _freeze(value):
    """Typed JSON tree; do not alias e.g. bool/int or tuple/list."""
    if type(value) is dict:
        if any(type(k) is not str for k in value):
            raise TypeError("non-string source key")
        return ("dict", tuple((k, _freeze(v)) for k, v in sorted(value.items())))
    if type(value) in (list, tuple):
        return (type(value).__name__, tuple(_freeze(v) for v in value))
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("nonfinite source")
        return ("float", value.hex())
    if type(value) in (str, int, bool) or value is None:
        return (type(value).__name__, value)
    raise TypeError("non-JSON source")


def _supports(composition):
    """Exactly the support fields consumed by bearing and stack validators.

    The validators resolve column/floor identities by str, and check the
    geometry and inventory independently. Keep the strict column floor-id
    type because the bearing validator additionally requires a text label.
    No inferred defaults, no rounded coordinates or omitted support rows.
    """
    def rows(key, fields):
        source = composition[key]
        if type(source) is not list:
            raise TypeError("support inventory must be list")
        out = []
        for row in source:
            if type(row) is not dict:
                raise TypeError("support row must be dict")
            out.append({k: row[k] for k in fields})
        return out
    floors = rows("floors", ("floor_id", "level_z_mm"))
    cols = rows("columns", ("id", "floor_id", "x_mm", "y_mm",
                            "width_mm", "depth_mm", "height_mm"))
    for row, key in [(r, "floor_id") for r in floors] + [(r, "id") for r in cols]:
        if isinstance(row[key], UUID):
            row[key] = str(row[key])
        if type(row[key]) is not str:
            raise TypeError("text or UUID support identity required")
    if (len({r["floor_id"] for r in floors}) != len(floors)
            or len({r["id"] for r in cols}) != len(cols)):
        raise ValueError("ambiguous support inventory")
    return {"floors": sorted(floors, key=lambda r: r["floor_id"]),
            "columns": sorted(cols, key=lambda r: r["id"])}


def _key(plane, composition):
    try:
        props = plane["properties"]
        raw = props["frame_analysis"]
        if (type(raw) is not dict or raw.get("multiport_qualification_catalog") != []
                or "multiport_joint_stiffness" not in raw or "joint_assessment" in raw
                or any({"vertical_contact_rating", "contact_envelope", "contact_stiffness"} & set(s)
                       for s in raw["supports"])):
            return None
        # Different historical report schemas can change solver recovery.
        if REPORT in props:
            saved = props[REPORT]
            if type(saved) is not dict or saved.get("schema") != "scaffold.roof_frame_analysis_report/5":
                return None
        owner = {**plane, "properties": {k:v for k,v in props.items() if k != REPORT}}
        return _freeze((owner, _supports(composition)))
    except (KeyError, TypeError, ValueError, AttributeError):
        # The canonical validator owns error reporting for malformed input.
        return None


def replay_current(
    plane: dict[str, Any],
    composition: dict[str, Any],
    solve: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any] | None],
) -> dict[str, Any] | None:
    cache = _CACHE.get()
    if cache is None:
        return solve(plane, composition)
    key = _key(plane, composition)
    if key is None:
        return solve(plane, composition)
    if key not in cache:
        result = solve(plane, composition)
        if len(cache) < MAX_ROOFS and result is not None:
            cache[key] = deepcopy(result)
        return result
    result = cache[key]
    props = plane["properties"]
    if REPORT in props and props[REPORT] != result:
        raise ValueError("ROOF_FRAME_ANALYSIS: saved analysis differs from actual source recomputation")
    return deepcopy(result)
