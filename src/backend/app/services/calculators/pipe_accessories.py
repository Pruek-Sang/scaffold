"""Preliminary, point-based accessory quantities for complete physical pipe axes.

Count outlets of a shared vertex together. Price standard fittings by reference
size. These positions are design quantities, not a fixing or installation detail.
"""
import math
from collections import defaultdict
from itertools import pairwise
from typing import Any

from .pipe_dimensions import pipe_size

EDITION = "SCG-2025-05-01+SET-2020/1"
# Horizontal drains meet through a 45 degree wye and bend. Earlier Runs priced the same joint as a sanitary tee.
WYE_EDITION = "SCG-2025-05-01+SET-2020/2-wye"
EDITIONS = (EDITION, WYE_EDITION)
# SCG drainage DR-B p.17: wye by branch size, with the 45 degree elbow of the branch from p.16. THB incl. VAT.
WYES = {(50, 50): 41.30 + 11.90, (100, 50): 168.00 + 11.90, (100, 100): 193.50 + 84.60}
SCG = "https://npi-pipe.com/file_pdf/library_19/778LP-SCG%20PIPE-1-MAY-2025_small.pdf"
SET = "https://storage.keepital.com/public/company/th/s/a/saeree-system-part-ltd/catalogue/product/galvanize-stainless-steel-adjustable-split-ring-hanger/SET%20Catalogue%2020200922%20.pdf#page=13"
SPACING = "https://www.uaemepengineers.com/wp-content/uploads/2025/07/ICC-IPC-2024-2024-International-Plumbing-Code-IPC.pdf#page=36"

# SCG drainage DR-B pp.16-18 and PP-R pp.64-65, THB per piece incl. VAT.
# SET adjustable band p.12 is a price proxy per support only (VAT assumed excluded).
# Keys are the exact route series in pipe_dimensions.
#                 90       45       tee      coupling    support
RATES = {
    ("PPR", 20): (16.05, 13.91, 20.33, 11.77, 17),
    ("PPR", 32): (35.31, 39.59, 47.08, 21.40, 19),
    ("PVC", 50): (13.90, 11.90, 40.60, 9.00, 23),
    ("PVC", 100): (84.60, 84.60, 210.00, 39.20, 38),
}


def takeoff(pipes: list[dict[str, Any]], floor_z_m: float, edition: str = EDITION) -> list[dict[str, Any]]:
    """Index real vertices once and schedule support centres on above-ground legs."""
    if len({p["id"] for p in pipes}) != len(pipes) or not math.isfinite(floor_z_m):
        raise ValueError("Ambiguous pipe register or floor level")
    if edition not in EDITIONS:
        raise ValueError(f"Unknown pipe accessory edition {edition}")
    gravity = {p["id"] for p in pipes if edition == WYE_EDITION and p["system"] in {"soil", "drain", "waste"}}
    nodes: dict[tuple, list] = defaultdict(list)
    seen: set[tuple] = set()
    parts: list[dict[str, Any]] = []
    for pipe in sorted(pipes, key=lambda p: p["id"]):
        key = pipe["id"]
        material, dn = pipe["material"], pipe["dn_mm"]
        pipe_size(material, dn)
        points = pipe["points"]
        if len(points) < 2 or any(len(p) != 3 or not all(
            type(v) in (int, float) and math.isfinite(v) for v in p) for p in points
        ):
            raise ValueError(f"Missing axis XYZ for {key}")
        for leg, (a, b) in enumerate(pairwise(points)):
            start, end = [tuple(round(v, 6) for v in point) for point in (a, b)]
            edge = tuple(sorted((start, end)))
            if edge in seen or start == end:
                raise ValueError(f"Repeated or empty pipe span {key}/{leg}")
            seen.add(edge)
            nodes[(material, start)].append((key, leg, dn, end))
            nodes[(material, end)].append((key, leg, dn, start))
            if max(a[2], b[2]) <= floor_z_m:
                continue  # No suspended hardware for buried runs.
            lo, hi = 0., 1.
            if min(a[2], b[2]) < floor_z_m:
                cut = (floor_z_m - a[2]) / (b[2] - a[2])
                if a[2] < floor_z_m:
                    lo = cut
                else:
                    hi = cut
            vertical = a[:2] == b[:2]
            # IPC 2024 table 308.5. Round down metric spacing. Use half
            # vertical spacing for small lines to include intermediate guides.
            spacing = (1.5 if dn <= 50 else 3.) if vertical else (0.8 if material == "PPR" else 1.2)
            count = math.ceil(math.dist(a, b) * (hi - lo) / spacing)
            for i in range(count):
                fraction = lo + (hi - lo) * (i + .5) / count
                parts.append({
                    "id": f"support:{key}:{leg}:{i}", "ref": "pipe_support",
                    "kind": "vertical_guide" if vertical else "hanger",
                    "pipe_ids": [key], "legs": [leg], "material": material, "sizes_mm": [dn],
                    "xyz_m": [round(x + (y - x) * fraction, 6) for x, y in zip(a, b, strict=True)],
                    "spacing_limit_m": spacing, "spacing_source": SPACING,
                    "material_thb": RATES[material, dn][4], "price_url": SET,
                })

    for (material, point), arms in sorted(nodes.items()):
        if len(arms) < 2:
            continue
        sizes = sorted((arm[2] for arm in arms), reverse=True)
        dn, small = sizes[0], sizes[-1]
        elbow, bend, tee, coupling, _ = RATES[material, dn]
        mixed = dn != small
        if len(arms) == 2:
            u, v = [[x - y for x, y in zip(arm[3], point, strict=True)] for arm in arms]
            cosine = math.fsum(x * y for x, y in zip(u, v, strict=True)) / (math.hypot(*u) * math.hypot(*v))
            if cosine >= 1 - 1e-9:
                raise ValueError(f"Overlapping pipe legs at {point}")
            if cosine <= -1 + 1e-8:
                if not mixed and arms[0][0] == arms[1][0]:
                    continue
                kind = "reducer" if mixed else "coupling"
                amount = (21.40 if material == "PPR" else 48.60) if mixed else coupling
            else:
                kind, amount = "elbow", bend if cosine < -.38 else elbow
                if mixed and material == "PVC":
                    amount += 48.60  # socket reducer in addition to bend
        else:
            kind = "tee" if len(arms) == 3 else "branch_assembly"
            amount = (50.29 if material == "PPR" else 180.) if mixed else tee
            amount *= len(arms) - 2
            if (len(arms) == 3 and (dn, small) in WYES and all(arm[0] in gravity for arm in arms)
                    and all(math.dist(arm[3][:2], point[:2]) > abs(arm[3][2] - point[2]) for arm in arms)):
                kind, amount = "wye", WYES[dn, small]
        parts.append({
            "id": f"fitting:{material}:{point[0]}:{point[1]}:{point[2]}", "ref": "pipe_fitting",
            "kind": kind, "pipe_ids": sorted({arm[0] for arm in arms}), "legs": [a[1] for a in arms],
            "material": material, "sizes_mm": sizes, "xyz_m": list(point),
            "material_thb": round(amount, 2), "price_url": SCG + ("#page=67" if material == "PPR" else "#page=19"),
        })
    return parts


def check_supports(pipes: list[dict[str, Any]], parts: list[dict[str, Any]], floor_z_m: float) -> dict[str, Any]:
    """Measure actual gaps along the above-grade part of each 3D leg, including both ends."""
    if len({p["id"] for p in parts}) != len(parts):
        raise ValueError("Duplicate pipe accessory")
    supports: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for part in parts:
        if part["ref"] == "pipe_support":
            key, = part["pipe_ids"]
            index, = part["legs"]
            supports[key, index].append(part)
    spans = []
    for pipe in sorted(pipes, key=lambda row: row["id"]):
        for index, (a, b) in enumerate(pairwise(pipe["points"])):
            if max(a[2], b[2]) <= floor_z_m:
                continue
            key = pipe["id"]
            group = supports.pop((key, index), [])
            if not group:
                raise ValueError(f"{key}/{index}: missing support")
            length = math.dist(a, b)
            direction = [(end - start) / length for start, end in zip(a, b, strict=True)]
            low, high = 0., length
            if min(a[2], b[2]) < floor_z_m:
                cut = (floor_z_m - a[2]) / direction[2]
                if direction[2] > 0:
                    low = cut
                else:
                    high = cut
            stations = []
            limit = group[0]["spacing_limit_m"]
            for row in group:
                point = row["xyz_m"]
                pos = math.fsum((v - start) * u for v, start, u in zip(point, a, direction, strict=True))
                axis = [start + pos * u for start, u in zip(a, direction, strict=True)]
                if (not low - 1e-6 <= pos <= high + 1e-6 or math.dist(axis, point) > 1e-6
                        or row["spacing_limit_m"] != limit or not row["spacing_source"]):
                    raise ValueError(f"{key}/{index}/{row['id']}: support off axis or inconsistent basis")
                stations.append(pos)
            stations.sort()
            gaps = [y - x for x, y in pairwise(stations)]
            # Half the span at each end is the rule used by the takeoff above.
            used = max(2 * (stations[0] - low), 2 * (high - stations[-1]), *gaps)
            if any(gap <= 0 for gap in gaps) or used > limit + .000002:
                raise ValueError(f"{key}/{index}: support spacing {used:g} exceeds {limit:g} m or repeats")
            spans.append({"id": key, "leg": index, "count": len(group), "limit_m": limit,
                          "effective_spacing_m": round(used, 6)})
    if supports:
        raise ValueError(f"Unsupported pipe or buried leg {sorted(supports)}")
    return {"legs": spans, "support_count": sum(r["count"] for r in spans), "basis": "axis_positions_only"}
