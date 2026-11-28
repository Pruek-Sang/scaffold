"""Explicit external line-load routing at the fitted-member cut intervals.

The declared transfer assigns the load on an omitted end interval to its
actual joint, without removing any external load from the system. Its
equivalent wrench is exact for a linear distributed load. The receiving
attachment, hub stiffness and resistance are separate design obligations.
"""
from __future__ import annotations

import math
from typing import Any

SCHEMA = "scaffold.roof_cut_end_load_transfer/1"
FIELD = "cut_end_load_transfer"


def validate_cut_end_load_transfer(source: Any) -> None:
    if (not isinstance(source, dict) or set(source) != {"schema", "basis_ref"}
            or source["schema"] != SCHEMA):
        raise ValueError("ROOF_FRAME_ANALYSIS:cut_end_load_transfer: explicit transfer declaration required")
    ref = source["basis_ref"]
    if (not isinstance(ref, str) or not ref or ref != ref.strip()
            or len(ref.encode()) > 512 or any(ord(c) < 32 for c in ref)):
        raise ValueError("ROOF_FRAME_ANALYSIS:cut_end_load_transfer: explicit transfer basis required")


def split_line_load(member: Any, cuts: dict[str, Any], direction: str,
                    first: float, last: float) -> tuple[Any, ...]:
    """Return physical-body load and two end wrenches about their axis nodes.

    All lengths used in the integration are metres, and the returned
    wrenches are global kN and kNm. A zero-length gap has exactly zero load.
    This does not replace the analytical-axis elastic element by a hub.
    """
    import numpy as np

    from app.services.calculators.roof_section_fit import member_cut_offsets

    start_cut, end_cut = member_cut_offsets(member, cuts)
    length = math.dist(member.start_mm, member.end_mm)/1000.
    delta = (np.asarray(member.end_mm)-np.asarray(member.start_mm))/1000.
    unit = np.eye(3)[("FX", "FY", "FZ").index(direction)]
    a, b = start_cut/1000., length-end_cut/1000.

    def rate(x: float) -> float:
        # Interpolation without subtracting two potentially large signed rates.
        t = x/length
        return (1-t)*first+t*last

    def interval(left: float, right: float, origin: float) -> Any:
        width = right-left
        q0, q1 = rate(left), rate(right)
        force = width*(q0/2+q1/2)*unit
        # Integral of (x-origin) q(x) dx, followed by vector transport.
        moment_arm = width*((left-origin)*(q0/2+q1/2)+width*(q0/6+q1/3))
        moment = np.cross(delta/length, unit)*moment_arm
        return np.r_[force, moment]

    start = interval(0., a, 0.)
    end = interval(b, length, length)
    body = interval(a, b, 0.)
    actual = start+body+np.r_[end[:3], end[3:]+np.cross(delta, end[:3])]
    expected = np.r_[unit*length*(first/2+last/2),
                     np.cross(delta,unit)*length*(first/6+last/3)]
    # Each per-load split must conserve the complete line resultant; use
    # component scales that retain accuracy also for sign-changing loads.
    scale = 1.+np.abs(start)+np.abs(body)+np.abs(end)
    scale[3:] += np.abs(np.cross(delta,end[:3]))
    if (not np.all(np.isfinite(actual)) or not np.all(np.isfinite(expected))
            or not np.all(np.isfinite(scale))
            or np.any(np.abs(actual-expected) > 1e-10*scale)):
        raise ValueError("ROOF_FRAME_ANALYSIS:cut_end_load_transfer: force/moment partition does not balance")
    return a, b, rate(a), rate(b), start, end
