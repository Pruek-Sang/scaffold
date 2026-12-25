"""Decide which declared source gaps this Run has already answered.

A gap code is written when its geometry is frozen. Later steps may supply the missing link, such as a
reconciled quantity or a drafted assembly. This module closes a code only after recomputing that link
from the same Run. Missing evidence keeps the original warning. Contradictory evidence also keeps it and
says which item differs. Frozen snapshots and the notes drawn on each sheet are never changed here.

Closing a drafting gap is not a purchase quantity, a project price or an engineering approval.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

FASCIA_PRICE = "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW"
FASCIA_FIXING = "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT"
FOOTPRINT = "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT"
SOFFIT = "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT"
ROUTE_TAKEOFF = "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP"
STAIR_DETAIL = "ARCH_STAIR_DETAIL_SOURCE_GAP"
STAIR_COORDINATION = "stair_coordination_source_gap"

# The register keeps three decimals of a metre. Allow that rounding and nothing more.
ROUND_M = 0.0005 + 1e-6
JOIN_MM = 1.0
_SYSTEMS = {
    "soil": {"soil", "drain", "drainage"},
    "drain": {"drain", "drainage", "waste"},
    "supply": {"supply", "supply_cold", "cold_water"},
    "vent": {"vent"},
}
# A stack vent may join drainage. Water supply never joins either system.
_JOINS = {"drainage": {"drainage"}, "vent": {"vent", "drainage"}, "supply_cold": {"supply_cold"}}
# The end of a branch that belongs at its fixture: drains start there and water arrives there.
_PORT_ENDS = {"drainage": 0, "supply_cold": -1}
Point3 = tuple[float, float, float]


class EvidenceMismatch(ValueError):
    """Evidence exists but does not agree. The message names the difference."""


@dataclass(frozen=True)
class ResolvedGap:
    code: str
    file_name: str
    source_path: str
    basis: str
    evidence: Mapping[str, Any]
    assumptions: tuple[Mapping[str, Any], ...] = ()
    remaining: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "code": self.code, "file_name": self.file_name, "source_path": self.source_path,
            "status": "RESOLVED_PRELIMINARY", "basis": self.basis, "evidence": dict(self.evidence),
            "assumptions": [dict(row) for row in self.assumptions], "remaining": self.remaining,
        }


@dataclass(frozen=True)
class SourceGapReview:
    run_id: str
    resolved: tuple[ResolvedGap, ...] = ()
    # The code stays open with a sentence that no longer repeats an answered part.
    narrowed: Mapping[str, str] = field(default_factory=dict)
    withheld: Mapping[str, str] = field(default_factory=dict)
    # Market products for boards that are still open. They answer nothing by themselves.
    products: tuple[Mapping[str, Any], ...] = ()
    # Published rain at the region of this Run against each drafted route.
    rain: tuple[Mapping[str, Any], ...] = ()

    @property
    def codes(self) -> frozenset[str]:
        return frozenset(row.code for row in self.resolved)

    def get(self, code: str) -> ResolvedGap | None:
        return next((row for row in self.resolved if row.code == code), None)

    def to_payload(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id, "resolved": [row.to_payload() for row in self.resolved],
            "narrowed": dict(sorted(self.narrowed.items())), "withheld": dict(sorted(self.withheld.items())),
            **({"products": [dict(row) for row in self.products]} if self.products else {}),
            **({"rain": [dict(row) for row in self.rain]} if self.rain else {}),
        }


def _map(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _rows(value: Any) -> list[Mapping[str, Any]]:
    return [row for row in value if isinstance(row, Mapping)] if isinstance(value, (list, tuple)) else []


def _index(rows: Sequence[Mapping[str, Any]], key: str, label: str) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        identity = str(row.get(key) or "")
        if not identity or identity in result:
            raise EvidenceMismatch(f"{label}: missing or duplicate identity {identity or '-'}")
        result[identity] = row
    return result


def _budget(data: Any) -> Mapping[str, Any] | None:
    """Return the frozen allowance of this Run. A budget of another Run is a contradiction."""
    spec = _map(getattr(data, "spec_json", None))
    budget = _map(spec.get("boq_budget"))
    if not budget or spec.get("engineer_overrides"):
        return None
    if str(budget.get("run")) != str(data.design_run_id):
        raise EvidenceMismatch(f"budget belongs to run {budget.get('run')}")
    return budget


def _finite(value: object) -> float | None:
    """Return a finite number. A bool, text, missing, NaN or infinite value is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _provisional_price(row: Mapping[str, Any], unit: str) -> None:
    price = _finite(row.get("unit_price_thb"))
    if (row.get("status") != "PROVISIONAL" or row.get("unit") != unit or not row.get("source")
            or not row.get("code") or price is None or price <= 0):
        raise EvidenceMismatch(f"{row.get('ref')}: no usable provisional rate")


# ---------------------------------------------------------------- fascia


def _fascia_price(data: Any, composition: Mapping[str, Any]) -> ResolvedGap | None:
    from app.services.generators.pdf_design_system import fascia_budget_note

    budget = _budget(data)
    if budget is None:
        return None
    planes = _rows(_map(composition.get("roof")).get("planes"))
    if not any(_map(_map(p.get("properties")).get("edge_trim")) for p in planes):
        return None
    note = fascia_budget_note(data, FASCIA_PRICE)
    if note is None:
        raise EvidenceMismatch("fascia length, rate or roof identity does not reconcile with the BOQ")
    geometry = _map(data.spec_json["architecture_geometry"])
    priced = {str(p["id"]): p["properties"]["edge_trim"]["checksum"]
              for p in _rows(_map(geometry.get("ancillary_geometry")).get("roof_planes"))}
    drawn = {str(p.get("id")): _map(_map(p.get("properties")).get("edge_trim")).get("checksum") for p in planes}
    if drawn != priced:
        raise EvidenceMismatch("drawn roof edges differ from the roof edges in the BOQ")
    rows = sorted((r for r in _rows(budget.get("items")) if str(r.get("ref")).startswith("fascia.")),
                  key=lambda r: str(r["ref"]))
    first = rows[0]
    return ResolvedGap(
        FASCIA_PRICE, "A-ARCH.dxf", "drawing_set.composition.roof.planes[*].properties.edge_trim",
        "Every roof edge length equals its BOQ row and carries one catalogue rate.",
        {"rows": [{key: row[key] for key in ("ref", "code", "quantity", "unit", "unit_price_thb")} for row in rows],
         "length_m": round(math.fsum(row["quantity"] for row in rows), 6)},
        ({"name": "fascia_unit_rate", "status": "PROVISIONAL", "value": first["unit_price_thb"], "unit": "THB/m",
          "source": f"{first['code']} / {first['source']} / {first.get('version', '')}",
          "reason": "Reference rate. The owner has not selected a product or accepted a quotation.",
          "brief_path": None},),
        "Product selection and a project quotation. The reference rate is not payable.",
    )


# ---------------------------------------------------------------- sanitary routes


def _vertices(route: Mapping[str, Any]) -> list[Point3]:
    points: list[Point3] = []
    for vertex in _rows(route.get("vertices")):
        x, y, z = _finite(vertex.get("x_mm")), _finite(vertex.get("y_mm")), _finite(vertex.get("z_mm"))
        if x is None or y is None or z is None:
            raise EvidenceMismatch(f"{route.get('source_route_id')}: a vertex has no XYZ level")
        points.append((x, y, z))
    if len(points) < 2:
        raise EvidenceMismatch(f"{route.get('source_route_id')}: fewer than two vertices")
    return points


def _distance(p: Point3, a: Point3, b: Point3) -> float:
    axis = [b[i] - a[i] for i in range(3)]
    size = math.fsum(v * v for v in axis)
    t = 0.0 if size == 0 else min(1.0, max(0.0, math.fsum((p[i] - a[i]) * axis[i] for i in range(3)) / size))
    return math.dist(p, [a[i] + t * axis[i] for i in range(3)])


def _meets(distance_mm: float) -> bool:
    """Both sides are millimetres. The extra millionth only absorbs the change from metres."""
    return distance_mm <= JOIN_MM + 1e-6


def _declared_ports(register: Mapping[str, Any]) -> dict[tuple[str, str], tuple[Any, Point3 | None]]:
    """Read the connection points of this Run by fixture and system. A missing level stays missing."""
    ports: dict[tuple[str, str], tuple[Any, Point3 | None]] = {}
    for row in _rows(register.get("fixture_ports")):
        key = (str(row.get("fixture_id") or ""), str(row.get("system") or ""))
        if not all(key) or key in ports:
            raise EvidenceMismatch(f"fixture ports: missing or duplicate identity {' '.join(key).strip() or '-'}")
        x, y, z = _finite(row.get("x_m")), _finite(row.get("y_m")), _finite(row.get("z_m"))
        ports[key] = (row.get("floor_number"),
                      None if x is None or y is None or z is None else (x * 1000.0, y * 1000.0, z * 1000.0))
    return ports


def _check_endpoints(
    axes: Mapping[str, list[Point3]], routes: Mapping[str, Mapping[str, Any]],
    fixtures: Sequence[Mapping[str, Any]], register: Mapping[str, Any],
) -> dict[str, int]:
    """Each end must meet the port of its own fixture, a pipe it may join, or a declared terminal.

    Every loose end is collected before the check fails, in the order of the pipe IDs.
    """
    known = {str(f.get("fixture_id") or f.get("id")) for f in fixtures}
    ports = _declared_ports(register)
    terminals = {}
    for key, system in (("designed_terminal", "drainage"), ("designed_vent", "vent")):
        node = _map(register.get(key))
        if node:
            terminals[system] = (float(node["x_m"]) * 1000.0, float(node["y_m"]) * 1000.0)
    counts = {"fixture": 0, "pipe": 0, "terminal": 0}
    loose: list[str] = []
    served: set[tuple[str, str]] = set()

    def at(point: Iterable[float]) -> str:
        return "(" + ", ".join(f"{value:.1f}" for value in point) + ")"

    for key in sorted(axes):
        points, route = axes[key], routes[key]
        system, floor = str(route["route_type"]), route.get("floor_number")
        owner = str(route.get("fixture_id") or "")
        ends = {0: points[0], -1: points[-1]}
        # A vent branch leaves the drain of its fixture, so only drains and water have a port of their own.
        if owner and system in _PORT_ENDS:
            port_floor, spot = ports.get((owner, system), (None, None))
            index = _PORT_ENDS[system]
            if spot is not None and _meets(math.dist(ends[-1 - index], spot)):
                index = -1 - index  # A supplied route may be listed from the other end.
            point = ends.pop(index)
            served.add((owner, system))
            if spot is not None and owner in known and port_floor == floor and _meets(math.dist(point, spot)):
                counts["fixture"] += 1
            else:
                expected = "has no recorded XYZ"
                if spot is not None:
                    away = at(p - q for p, q in zip(point, spot, strict=True))
                    expected = f"on floor {port_floor} at {at(spot)} mm, off by {away} mm"
                loose.append(f"{key}: the {'start' if index == 0 else 'end'} meets no port of its fixture "
                             f"[floor {floor}, {system}, at {at(point)} mm; port {owner} {expected}]")
        for index, point in ends.items():
            if any(other != key and routes[other]["route_type"] in _JOINS.get(system, {system})
                   and any(_meets(_distance(point, a, b)) for a, b in zip(line, line[1:], strict=False))
                   for other, line in axes.items()):
                counts["pipe"] += 1
            # The sanitary model already checked this offset against its roof vent node.
            elif index == -1 and (key == "VENT-ROOF-OFFSET"
                                  or system in terminals and _meets(math.dist(terminals[system], point[:2]))):
                counts["terminal"] += 1
            else:
                loose.append(f"{key}: the {'start' if index == 0 else 'end'} meets no pipe or terminal "
                             f"[floor {floor}, {system}, at {at(point)} mm]")
    loose.extend(f"{owner}: no {system} pipe reaches this port" for owner, system in sorted(ports.keys() - served))
    if loose:
        raise EvidenceMismatch(f"{len(loose)} loose pipe end{'s' if len(loose) > 1 else ''}. " + "; ".join(loose))
    return counts


def _route_takeoff(data: Any, composition: Mapping[str, Any]) -> ResolvedGap | None:
    from app.services.calculators.pipe_dimensions import SIZES

    drawn = _rows(composition.get("routes"))
    register = _map(_map(_map(getattr(data, "calc_results", None)).get("sanitary")).get("route_measurements"))
    budget = _budget(data)
    if not drawn or budget is None or not register.get("rows"):
        return None
    routes = _index(drawn, "source_route_id", "CAD")
    measured = _index(_rows(register["rows"]), "segment_id", "register")
    if routes.keys() != measured.keys():
        differ = sorted(routes.keys() ^ measured.keys())
        raise EvidenceMismatch(f"CAD and register differ on {len(differ)} pipes, first {', '.join(differ[:3])}")
    priced = _index([r for r in _rows(budget.get("items")) if r.get("group") == "pipe"], "ref", "BOQ")
    axes: dict[str, list[Point3]] = {}
    total = 0.0
    allowances = set()
    for key in sorted(routes):
        route, row, item = routes[key], measured[key], priced.get(key)
        source = _map(_map(route.get("source_ref")).get("persisted_source_ref"))
        if not register.get("model_hash") or source.get("source_model_hash") != register["model_hash"]:
            raise EvidenceMismatch(f"{key}: CAD axis belongs to another sanitary model")
        if row.get("length_basis") != "source_xyz_centerline" or row.get("missing_z") != 0:
            raise EvidenceMismatch(f"{key}: register has no complete XYZ length")
        if item is None:
            raise EvidenceMismatch(f"{key}: no BOQ row")
        _provisional_price(item, "m")
        points = axes[key] = _vertices(route)
        length = math.fsum(math.dist(a, b) for a, b in zip(points, points[1:], strict=False)) / 1000.0
        if abs(length - float(row["length_m"])) > ROUND_M:
            raise EvidenceMismatch(f"{key}: CAD {length:.4f} m, register {row['length_m']} m")
        if item.get("quantity") != row["length_m"]:
            raise EvidenceMismatch(f"{key}: register {row['length_m']} m, BOQ {item.get('quantity')} m")
        if route.get("route_type") not in _SYSTEMS.get(str(row.get("system")), set()):
            raise EvidenceMismatch(f"{key}: system {route.get('route_type')} differs from {row.get('system')}")
        if route.get("material") != row.get("material") or route.get("diameter_mm") != row.get("diameter_mm"):
            raise EvidenceMismatch(f"{key}: size or material differs between CAD and register")
        series = SIZES.get((row["material"], row["diameter_mm"]))
        if series is None or series.price_code != item["code"]:
            raise EvidenceMismatch(f"{key}: BOQ rate {item['code']} is for another pipe")
        total += float(row["length_m"])
        allowances.add(item.get("rule"))
    joints = _check_endpoints(axes, routes, _rows(composition.get("fixtures")), register)
    if len(allowances) != 1 or not next(iter(allowances)):
        raise EvidenceMismatch("pipe rows use different material allowance rules")
    return ResolvedGap(
        ROUTE_TAKEOFF, "P-SANITARY.dxf", "drawing_set.composition.routes[*].vertices",
        "Every CAD axis has two identified ends and the same XYZ length, size and material as its BOQ row.",
        {"route_count": len(routes), "length_m": round(total, 3), "endpoints": joints,
         "register_model_hash": register["model_hash"]},
        ({"name": "pipe_material_allowance", "status": "ASSUMED", "value": 10, "unit": "%",
          "source": str(next(iter(allowances))),
          "reason": "Cutting allowance inside the pipe rate. Fittings and supports are separate rows.",
          "brief_path": None},),
        "Pipe class, installed levels on site and a project quotation. Axis length is not an order length.",
    )


def _fixture_installation(run: str, composition: Mapping[str, Any]) -> list[ResolvedGap]:
    """Close a code only when every fixture of the Run has its own complete product record."""
    from app.services.generators.sanitary_installation_evidence import CODES, installation_points, pending

    points = installation_points(composition, run)
    if not points:
        return []
    evidence = {"fixtures": [{"fixture_id": p.fixture_id, "display_id": p.display_id, "room_id": p.room_id,
                              "floor_number": p.floor_number, "model": p.model} for p in points]}
    return [ResolvedGap(
        code, "P-SANITARY.dxf", "drawing_set.composition.fixtures[*].installation_evidence",
        "Each fixture has a selected product and a page-exact drawing that agree with the wall, pipes and room.",
        evidence, (), "Engineer approval, slab openings, fixings, pipe sizes and site measurement.",
    ) for code in CODES if not pending(points, code)]


# ---------------------------------------------------------------- drafted roof and stair


def _drafted_roof(composition: Mapping[str, Any]) -> dict[str, str]:
    """Keep review items open even when a preliminary assembly has been drawn."""
    from app.services.calculators.roof_draft_design import read_draft_design

    planes = _rows(_map(composition.get("roof")).get("planes"))
    designs = {str(p.get("id")): read_draft_design(dict(p)) for p in planes}
    declared = {code: [str(p["id"]) for p in planes if code in (
        set(_map(p.get("properties")).get("gaps") or ())
        | set(_map(_map(p.get("properties")).get("edge_trim")).get("gaps") or ()))]
        for code in (SOFFIT, FOOTPRINT, FASCIA_FIXING)}

    def answered(code: str, topic: str) -> list[dict[str, Any]]:
        found = [designs[key] for key in declared[code]]
        return [d for d in found if d] if found and all(d and topic in d["drafted"] for d in found) else []

    narrowed: dict[str, str] = {}
    if answered(SOFFIT, "soffit"):
        narrowed[SOFFIT] = (
            "DRAFT soffit board, frame and underside are shown. Verify the product, fixings and installation.")
    if answered(FOOTPRINT, "footprint"):
        narrowed[FOOTPRINT] = (
            "DRAFT roof envelope follows the model columns. Verify the surveyed boundary, corners and overhang.")
    if rows := answered(FASCIA_FIXING, "fascia"):
        part = rows[0]["fascia"]
        narrowed[FASCIA_FIXING] = (
            f"Fascia board {part['code']} {part['height_mm']:g} x {part['board_mm']:g} mm is drafted (PROVISIONAL); "
            "fixings and wind uplift need engineer input.")
    return narrowed


def eave_products(data: Any, composition: Mapping[str, Any]) -> tuple[Mapping[str, Any], ...]:
    """List one market product for each eave board that this Run draws and prices."""
    from app.services.calculators.eave_product_reference import eave_product

    budget = _budget(data)
    trims = [_map(_map(p.get("properties")).get("edge_trim"))
             for p in _rows(_map(composition.get("roof")).get("planes"))]
    if budget is None or not trims or not all(trims):
        return ()
    codes = {part: {str(row.get("code")) for row in _rows(budget.get("items"))
                    if str(row.get("ref")).startswith(part + ".") and row.get("status") == "PROVISIONAL"}
             for part in ("fascia", "soffit")}
    heights = {_finite(trim.get("fascia_drop_mm")) for trim in trims}
    found = []
    for part, rows in codes.items():
        if len(rows) != 1 or part == "fascia" and len(heights) != 1:
            continue
        height = next(iter(heights))
        size = {"height": height} if part == "fascia" and height is not None else {}
        product = eave_product(next(iter(rows)), size)
        if product and product["part"] == part:
            found.append(product)
    return tuple(found)


def roof_rain(data: Any, composition: Mapping[str, Any]) -> tuple[Mapping[str, Any], ...]:
    """Test the drafted gutters and pipes with published rain when the Run names a region that has it."""
    from app.services.calculators.rainfall_reference import RAIN_REFERENCES, rain_check
    from app.services.calculators.roof_site_wind import site_wind
    from app.services.generators.roof_drainage_model import (
        validate_roof_drainage_hydraulics, validate_roof_drainage_layout,
    )

    spec = _map(getattr(data, "spec_json", None))
    region = str(_map(_map(spec.get("preliminary_basis")).get("region")).get("region_code") or "")
    site = site_wind(spec.get("site"))
    if site["status"] != "ASSUMED_REFERENCE_LOCATION" and site["province"] != RAIN_REFERENCES.get(region, {}).get("place"):
        return ()  # The Brief names a province that this formula does not describe.
    found = []
    for plane in _rows(_map(composition.get("roof")).get("planes")):
        if "drainage_hydraulics" not in _map(plane.get("properties")):
            continue
        source = dict(plane)
        report = validate_roof_drainage_hydraulics(source, validate_roof_drainage_layout(source))
        check = rain_check(report, region) if report is not None else None
        if check is not None:
            found.append({**check, "roof": str(plane.get("label") or "")})
    return tuple(found)


def _stair_headroom(data: Any, composition: Mapping[str, Any]) -> dict[str, str]:
    from app.services.hip_preliminary import read_stair_clearance

    shafts = _rows(composition.get("stair_shafts"))
    if len(shafts) != 1 or not data.spec_json.get("hip_stair_clearance"):
        return {}
    review = read_stair_clearance(data.spec_json, data.design_run_id)
    geometry = _map(_map(shafts[0].get("properties")).get("stair_geometry"))
    if (review is None or review["status"] != "PASS" or review["gaps"] or review["shaft_id"] != str(shafts[0].get("id"))
            or review.get("geometry_sha256") != geometry.get("geometry_sha256")):
        return {}
    tail = (f"Frame headroom is {math.floor(review['lowest']['clear_mm'])} mm against "
            f"{_map(geometry.get('headroom')).get('minimum_mm', 1900.0):g} mm; services and guard are excluded.")
    return {
        STAIR_DETAIL: "Stair access, proposed slab opening/quantities and guard/finish require coordination. " + tail,
        STAIR_COORDINATION: "Stair access, section and guard/finish still require coordination. " + tail,
    }


def review_source_gaps(data: Any, drawing_set_payload: Mapping[str, Any]) -> SourceGapReview:
    """Recheck the evidence of one Run. Invalid drawing sources never close anything."""
    run = str(data.design_run_id)
    lineage = _map(drawing_set_payload.get("lineage"))
    if str(lineage.get("design_run_id")) != run:
        raise ValueError(f"Drawing set belongs to run {lineage.get('design_run_id')}, expected {run}")
    if _map(drawing_set_payload.get("validation")).get("errors"):
        return SourceGapReview(run)
    composition = _map(drawing_set_payload.get("composition"))
    resolved: list[ResolvedGap] = []
    withheld: dict[str, str] = {}
    for code, check in ((FASCIA_PRICE, _fascia_price), (ROUTE_TAKEOFF, _route_takeoff)):
        try:
            found = check(data, composition)
        except EvidenceMismatch as exc:
            withheld[code] = str(exc)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            withheld[code] = f"unreadable evidence: {type(exc).__name__}"
        else:
            if found is not None:
                resolved.append(found)
    resolved.extend(_fixture_installation(run, composition))
    # The package contract already rejects a stored roof draft that differs from its source.
    narrowed = _drafted_roof(composition)
    labels = {FASCIA_PRICE: "Fascia takeoff and BOQ rate do not reconcile",
              ROUTE_TAKEOFF: "Pipe axes, route register and BOQ do not reconcile; NTS is not takeoff"}
    narrowed.update({code: f"{labels[code]}. {reason[:160]}." for code, reason in withheld.items()})
    try:
        narrowed.update(_stair_headroom(data, composition))
    except (KeyError, TypeError, ValueError) as exc:
        withheld[STAIR_DETAIL] = f"stair clearance was not reproduced: {type(exc).__name__}"
    try:
        products = eave_products(data, composition)
    except EvidenceMismatch:
        products = ()  # The price check above already reports a budget of another Run.
    return SourceGapReview(run, tuple(sorted(resolved, key=lambda r: r.code)), narrowed, withheld, products,
                           roof_rain(data, composition))
