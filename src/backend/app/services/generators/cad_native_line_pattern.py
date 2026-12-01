"""Source-resolved simple dash metrology; never fit model geometry to native ink."""

from dataclasses import dataclass
import math
from typing import Sequence

from ezdxf.document import Drawing
from ezdxf.entities import DXFGraphic


Point = tuple[float, float]
Segment = tuple[Point, Point]


@dataclass(frozen=True)
class NativeDashMatch:
    passed: bool
    start: Point | None
    end: Point | None
    measured_length_mm: float | None
    endpoint_error_mm: float | None
    intervals_mm: tuple[tuple[float, float], ...]
    error_codes: tuple[str, ...]
    expected_intervals_mm: tuple[tuple[float, float], ...] = ()


def resolve_simple_paper_dash_pattern(
    document: Drawing, entity: DXFGraphic, denominator: float,
) -> tuple[float, float] | None:
    name = str(entity.dxf.get("linetype", "BYLAYER")).upper()
    if name == "BYLAYER":
        name = str(document.layers.get(entity.dxf.layer).dxf.linetype).upper()
    if name == "CONTINUOUS":
        return None
    if name == "BYBLOCK" or name not in document.linetypes:
        raise ValueError(f"unresolved native source linetype:{name}")
    tags = document.linetypes.get(name).pattern_tags.tags
    signed = [float(tag.value) for tag in tags if tag.code == 49]
    if (len(signed) != 2 or not signed[0] > 0 or not signed[1] < 0
            or any(tag.code == 74 and tag.value != 0 or tag.code == 72 and tag.value != 65 for tag in tags)
            or entity.dxftype() == "LWPOLYLINE" and int(entity.dxf.flags) & 128):
        raise ValueError(f"unsupported native source pattern:{name}:{signed}")
    paper_scale = int(document.header.get("$PSLTSCALE", 1))
    if paper_scale not in {0, 1} or not math.isfinite(denominator) or denominator <= 0:
        raise ValueError("invalid native source pattern viewport scale")
    factors = (float(document.header.get("$LTSCALE", 1.)), float(entity.dxf.get("ltscale", 1.)))
    if not all(math.isfinite(value) and value > 0 for value in (*signed[:1], -signed[1], *factors)):
        raise ValueError("invalid native source dash/gap scale")
    factor = math.prod(factors) / (denominator if paper_scale == 0 else 1.)
    return signed[0] * factor, -signed[1] * factor


def _aligned_source_intervals(
    full_length: float, offset: float, length: float, pattern: tuple[float, float],
    tolerance: float, max_count: int,
) -> tuple[tuple[float, float], ...] | None:
    """Generate only visible source intervals, bounded by available native strokes."""
    dash, gap = pattern
    period = dash+gap
    ratio = (full_length+1e-9)/period
    if not math.isfinite(ratio):
        return None
    cycles = math.floor(ratio)
    if cycles == 0:
        candidates = [(0., full_length)]
    else:
        terminal = (full_length-cycles*period+dash)/2
        candidates = [(0., terminal), (full_length-terminal, full_length)]
        base = terminal+gap
        low = max(0, math.floor((offset+tolerance-base-dash)/period)+1)
        high = min(cycles-2, math.ceil((offset+length-tolerance-base)/period)-1)
        # More required intervals than observed strokes cannot form valid ink.
        # Reject before expanding arbitrarily fine or very long source patterns.
        if high-low+1 > max_count:
            return None
        candidates.extend((base+i*period, base+i*period+dash) for i in range(low, high+1))
    clipped = sorted((max(lo-offset, 0.), min(hi-offset, length)) for lo, hi in candidates
                     if min(hi-offset, length)-max(lo-offset, 0.) > tolerance)
    return tuple(clipped) if len(clipped) <= max_count else None


def match_native_dash_projection(
    start: Point, end: Point, observed: Sequence[Segment],
    pattern: tuple[float, float], tolerance_mm: float, *, source_extent: Segment | None = None,
) -> NativeDashMatch:
    """Check native strokes, gaps and fixed-source envelope without filling gaps."""
    length = math.dist(start, end)
    if (not math.isfinite(length) or length <= 0
            or not math.isfinite(tolerance_mm) or tolerance_mm <= 0
            or not all(math.isfinite(value) and value > 0 for value in pattern)):
        raise ValueError("Invalid native dash measurement inputs")
    direction = ((end[0]-start[0])/length, (end[1]-start[1])/length)
    source_start, source_end = source_extent or (start, end)
    full_length = math.dist(source_start, source_end)
    offset = sum(direction[i]*(start[i]-source_start[i]) for i in range(2))
    if not math.isfinite(full_length) or full_length <= 0 or not math.isfinite(offset):
        raise ValueError("Invalid unclipped native source extent")
    dash, gap = pattern
    # A-alignment centers the fixed source pattern and lengthens terminal dashes.
    # Cycle count/terminal lengths come from source, never observed native ink.
    expected = _aligned_source_intervals(full_length, offset, length, pattern, tolerance_mm, len(observed))
    intervals: list[tuple[float, float, Point, Point]] = []
    errors = []
    for a, b in observed:
        if not all(math.isfinite(value) for point in (a, b) for value in point):
            raise ValueError("Nonfinite native dash coordinates")
        perpendicular = [abs(direction[0]*(p[1]-start[1])-direction[1]*(p[0]-start[0])) for p in (a, b)]
        if max(perpendicular) > tolerance_mm:
            continue
        lo, hi = (sum(direction[i]*(point[i]-start[i]) for i in range(2)) for point in (a, b))
        if lo > hi:
            lo, hi, a, b = hi, lo, b, a
        if min(hi, length)-max(lo, 0.) <= tolerance_mm:
            continue
        intervals.append((lo, hi, a, b))
        if lo < -tolerance_mm or hi > length+tolerance_mm:
            errors.append("DASH_EXTENT_MISMATCH")
    intervals.sort(key=lambda row: (row[0], row[1]))
    if not intervals:
        return NativeDashMatch(False, None, None, None, None, (), ("DASH_INK_MISSING",), expected or ())
    first, last = intervals[0][2], intervals[-1][3]
    measured_length = math.dist(first, last)
    # A viewport may clip the editable line inside a source gap. Its geometric
    # boundary is not an ink endpoint; compare against source-resolved ink only.
    ink_start = tuple(start[i] + direction[i] * expected[0][0] for i in range(2)) if expected else start
    ink_end = tuple(start[i] + direction[i] * expected[-1][1] for i in range(2)) if expected else end
    endpoint_error = max(math.dist(ink_start, first), math.dist(ink_end, last))
    if endpoint_error > tolerance_mm or abs(measured_length-math.dist(ink_start, ink_end)) > tolerance_mm:
        errors.append("DASH_ENDPOINT_MISMATCH")
    if expected is None or len(intervals) != len(expected):
        errors.append("DASH_FRAGMENT_INVENTORY")
    for index, (lo, hi, _, _) in enumerate(intervals):
        if expected is not None and index < len(expected):
            elo, ehi = expected[index]
            if max(abs(lo-elo), abs(hi-ehi)) > tolerance_mm:
                errors.append("DASH_PATTERN_POSITION_MISMATCH")
            if abs((hi-lo)-(ehi-elo)) > tolerance_mm:
                errors.append("DASH_LENGTH_MISMATCH")
        if index:
            actual_gap = lo-intervals[index-1][1]
            if actual_gap < -tolerance_mm:
                errors.append("DASH_DUPLICATE_OVERLAP")
            if abs(actual_gap-gap) > tolerance_mm:
                errors.append("DASH_GAP_MISMATCH")
    return NativeDashMatch(not errors, first, last, measured_length, endpoint_error,
                           tuple((lo, hi) for lo, hi, _, _ in intervals), tuple(sorted(set(errors))), expected or ())
