"""Preliminary booster selection from tabulated head at the actual demand.

Manufacturer H at each 10 L/min station, starting at shutoff. P1 maximum and
rated current serve separate electrical checks. Prices cover the unit only.
"""

import math
from typing import Any, NamedTuple


class Booster(NamedTuple):
    code: str
    heads_m: tuple[float, ...]
    input_w: int
    current_a: float
    curve_url: str
    material_thb: int
    price_url: str


EDITION = "DAB-TH-2026-12-21/1"
BOOSTERS = (
    Booster("DAB-ESYBOX-MINI3", (55, 55, 55, 49, 39, 31, 23, 14, 4), 850, 4.8,
            "https://www.dabpumps.com/content/dam/dabpumps-dam/products/dab/eng_master/esybox_line/esybox_mini_3/documentation/mkt_documentation/technical_sheet/esybox_mini_3_range_dab_technical_sheet_en_50260015.pdf#page=5", 25500,
            "https://www.sahawat.com/product-page/dab-esybox-mini"),
    Booster("DAB-ESYBOX", (65, 63.5, 61.5, 59.5, 57, 53, 48, 41.5, 35, 27.5, 19, 10, 2), 1400, 10,
            "https://www.dabpumps.com/content/dam/dabpumps-dam/products/dab/eng_master/esybox_line/esybox/documentation/mkt_documentation/technical_sheet/esybox_dab_technical_sheet_en_50260013.pdf#page=5", 42950,
            "https://www.sahawat.com/product-page/dab-esybox"),
)


def match_duty(flow_lpm: float, head_m: float) -> dict[str, Any]:
    """First sufficient single-phase unit. Linear interpolation only within the published table."""
    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in (flow_lpm, head_m)):
        raise ValueError("Invalid pump duty point")
    for unit in BOOSTERS:
        if flow_lpm > 10 * (len(unit.heads_m) - 1):
            continue
        i = min(int(flow_lpm // 10), len(unit.heads_m) - 2)
        low, high = unit.heads_m[i:i + 2]
        available = low + (high - low) * ((flow_lpm - 10 * i) / 10)
        if available >= head_m:
            return {
                "edition": EDITION, "status": "PROVISIONAL", "code": unit.code,
                "flow_lpm": flow_lpm, "head_m": head_m, "available_head_m": available,
                "bracket_lpm_m": [[10 * i, low], [10 * (i + 1), high]], "curve_url": unit.curve_url,
                "input_w": unit.input_w, "current_a": unit.current_a, "phase_count": 1,
                "voltage_range_v": [220, 240], "frequency_hz": [50, 60],
                "price_url": unit.price_url, "material_thb": unit.material_thb, "vat_basis": "ASSUMED_EXCLUDED",
                "scope": "supply only, project installation and site losses not certified",
            }
    raise ValueError(f"No pump at duty {flow_lpm:g} L/min, {head_m:g} m in {EDITION}")


def validate_duty(saved: Any, flow_lpm: float, head_m: float) -> dict[str, Any]:
    expected = match_duty(flow_lpm, head_m)
    if saved != expected:
        raise ValueError("Pump duty, catalogue or price differs from frozen source")
    return expected


def supply_head_check(segments: Any, floor_z_m: float, basis: dict[str, Any]) -> dict[str, Any]:
    """Check the design head against the measured distribution tree at simultaneous peak.

    Preliminary equal fixture shares conserve total Q on every common leg.
    Source assumed at ground floor below the header. No municipal pressure credit.
    """
    from itertools import pairwise

    from .sanitary import hazen_williamns_head_loss, pump_total_head

    bore = {20: 16.2, 32: 26.2}  # PN10 SDR11
    supply = [s for s in segments if s.system_class == "supply"]
    parents: dict[tuple, tuple] = {}
    ends: dict[str, tuple] = {}
    for segment in supply:
        if segment.material != "PPR" or segment.diameter_mm not in bore:
            raise ValueError(f"Unknown distribution bore for {segment.segment_id}")
        path = [(*p, z) for p, z in zip(segment.points, segment.elevations_m, strict=True)]
        for leg, (a, b) in enumerate(pairwise(path)):
            if b in parents or a == b:
                raise ValueError(f"Ambiguous supply path at {segment.segment_id}/{leg}")
            parents[b] = (a, segment.segment_id, leg, segment.diameter_mm)
        if segment.fixture_id:
            if segment.fixture_id in ends:
                raise ValueError(f"Repeated fixture connection {segment.fixture_id}")
            ends[segment.fixture_id] = path[-1]
    if not ends:
        raise ValueError("No outlets in distribution")
    uses: dict[tuple, int] = {}
    paths: dict[str, list[tuple]] = {}
    roots = set()
    for fixture, point in ends.items():
        legs: list[tuple] = []
        while point in parents:
            if point in legs:
                raise ValueError(f"Cycle in supply at {fixture}/{point}")
            legs.append(point)
            uses[point] = uses.get(point, 0) + 1
            point = parents[point][0]
        roots.add(point)
        paths[fixture] = legs[::-1]
    if len(roots) != 1:
        raise ValueError(f"Disconnected supply network at {sorted(roots)}")
    root, = roots
    flow = basis["calculation_peak_flow_lpm"]
    inlet_length = max(0., root[2] - floor_z_m)
    inlet_loss = hazen_williamns_head_loss(flow, bore[32], inlet_length)
    losses = []
    for fixture, legs in paths.items():
        friction = inlet_loss
        for point in legs:
            start, _, _, dn = parents[point]
            friction += hazen_williamns_head_loss(flow * uses[point] / len(ends), bore[dn], math.dist(start, point))
        # Allowance for local losses is separate from measured straight-pipe friction.
        lift, residual, local = max(0., ends[fixture][2] - floor_z_m), 3., friction * .30
        losses.append({
            "fixture_id": fixture, "lift_m": lift, "residual_m": residual, "friction_m": friction,
            "local_loss_m": local, "required_m": pump_total_head(lift, friction + local, residual),
            "legs": [[parents[p][1], parents[p][2]] for p in legs],
        })
    critical = max(losses, key=lambda r: r["required_m"])
    return {
        **critical, "flow_lpm": flow, "design_m": basis["head_m"], "outlet_count": len(ends),
        "paths": losses, "assumed_inlet_length_m": inlet_length, "status": "PROVISIONAL",
        "bore_reference": "https://uhm-group.com/files/catalog/pdf/CAT_PPR_2020_Flip_No_Contact.pdf#page=6",
        "assumptions": "PPR PN10 SDR11, equal shares, C140, local losses 30%, residual 3 m, inlet OD32 at FFL",
        "meets_design_head": critical["required_m"] <= basis["head_m"],
    }
