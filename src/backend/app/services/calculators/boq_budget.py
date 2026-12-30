"""Non-payable estimates from the Run's measurements and versioned rate tables."""
from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.core.money import sum_thb
from app.services.calculators.estimate_reference import preliminary_price_data
from app.services.calculators.pipe_dimensions import SIZES
from app.services.calculators.public_price_reference import (
    breaker_price_snapshot, equipment_price_snapshot, fan_price_snapshot, floor_price_snapshot,
    masonry_price_snapshot, panel_price_snapshot, public_rates, septic_price_snapshot,
    site_parts_price_snapshot, unbilled_price_snapshot, wet_door_price_snapshot,
)
from app.services.generators.estimate_scope import additional_vat

# DIT published construction estimating rules, sanitary systems §3.1–3.3.
_PIPE_RULE = "https://www.dit.go.th/media/hyfhlegx/20261021142541_2449.pdf#page=101"
_CENT = Decimal("0.01")


def _money(value: Decimal) -> float:
    return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))


def _lighting_links(run: str, electrical: dict[str, Any]) -> dict[str, str]:
    """Bind each provisional point rate to the optics used for this zone, never to a product quote."""
    report = electrical.get("lighting_review") or {}
    if report.get("run_id") != run:
        raise ValueError(f"Lighting report belongs to a different run: {run}")
    profiles = {p["code"]: p for p in report["profiles"]}
    devices = [d for d in electrical["coordination_devices"] if d["type"] == "light"]
    lamps = {d["id"]: d for d in devices}
    if len(profiles) != len(report["profiles"]) or len(devices) != len(lamps):
        raise ValueError(f"Duplicate light or profile in {run}")
    links: dict[str, str] = {}
    for zone in report["zones"]:
        code = zone["reference_code"]
        if profiles.get(code, {}).get("power_w") != 12:
            raise ValueError(f"No 12 W light allowance for {run}/{code}")
        for key in zone["device_ids"]:
            lamp = lamps.get(key) or {}
            source = lamp.get("mounting_height_source") or {}
            if (key in links or not lamp or lamp["floor_id"] != zone["floor_id"]
                    or (lamp.get("room_id") or source.get("landing_id")) != zone["zone_id"]
                    or lamp["circuit_id"] not in zone["circuit_ids"]):
                raise ValueError(f"Lighting budget source mismatch {run}/{key}")
            links[key] = code
    for row in report.get("entry_lights") or []:
        lamp = lamps.get(row["device_id"]) or {}
        if row["device_id"] in links or row["power_w"] != 12 or lamp.get("circuit_id") != row["circuit_id"]:
            raise ValueError(f"Lighting budget source mismatch {run}/{row['device_id']}")
        links[row["device_id"]] = "โคมผนังภายนอกที่ทางเข้า รอเลือกรุ่นและค่า IP"
    if lamps.keys() != links.keys():
        raise ValueError(f"Missing light budget sources {run}/{sorted(lamps.keys() - links.keys())}")
    return links


def _masonry_allowance(
    spec: dict[str, Any], row: dict[str, Any], region: str, factors: tuple[Decimal, Decimal] | None = None,
) -> dict[str, Any] | None:
    """Convert the net solid once. Plaster and paint are measured separately.

    The source is a central rate. Another region needs its own material and labour factors.
    """
    price = spec["masonry_price_reference"]
    if price != masonry_price_snapshot():
        raise ValueError("Invalid masonry price reference")
    floor = row["ref"].removeprefix("wall_volume.")
    walls = [w for w in spec["architecture_geometry"]["walls"] if w["floor_id"] == floor]
    if ((region != "central_bkk" and factors is None) or (spec.get("wall_type") or {}).get("value") != "brick_plaster"
            or not walls or row["unit"] != "m3" or row.get("source_ids") != sorted(w["id"] for w in walls)
            or any(w.get("is_structural") is not False or w.get("thickness_m") != price["thickness_mm"] / 1000
                   or w.get("wall_type_code") not in (None, price["code"], "stairwell_exterior_enclosure")
                   for w in walls)):
        return None
    depth = Decimal(price["thickness_mm"]) / 1000
    mf, lf = factors or (Decimal(1), Decimal(1))
    return dict(code=price["code"], source=price["source"], url=price["url"], origin="bundled",
                version=price["version"], vat_basis=price["vat_basis"], source_sha256=price["source_sha256"],
                material=mf * Decimal(price["material"]) / depth, labor=lf * Decimal(price["labor"]) / depth)


def _unbilled_rate(
    spec: dict[str, Any], book: dict[str, Any], row: dict[str, Any],
    regional: Callable[[str], dict[str, Any]], factors: tuple[Decimal, Decimal],
) -> tuple[dict[str, Any], str]:
    """The rate of one measured quantity outside the bill, with what it covers."""
    ref = row["ref"]
    shared = dict(version=book["version"], origin="bundled", vat_basis=book["vat_basis"])
    if ref == "unbilled.gable_wall" and "masonry_price_reference" in spec:
        price = spec["masonry_price_reference"]
        if price != masonry_price_snapshot():
            raise ValueError("Invalid masonry price reference")
        return dict(code=price["code"], source=price["source"], url=price["url"], version=price["version"],
                    origin="bundled", vat_basis=price["vat_basis"], material=factors[0] * Decimal(price["material"]),
                    labor=factors[1] * Decimal(price["labor"])), "เทียบอิฐมอญเต็มแผ่น 150 มม. ไม่รวมฉาบและทาสี"
    if ref in book["regional"]:
        return regional(book["regional"][ref]), {
            "unbilled.gable_wall": "เทียบผนังมวลเบา 150 มม. ไม่รวมฉาบและทาสี",
            "unbilled.lintel": "เฉพาะคอนกรีต ไม่รวมแบบหล่อ เหล็กเสริมแยกแถว",
            "unbilled.short_column": "เฉพาะคอนกรีต ไม่รวมแบบหล่อและเหล็กเสริม",
            "unbilled.porch": "เฉพาะคอนกรีต ไม่รวมแบบหล่อ เหล็กเสริม และผิว",
        }.get(ref, "คิดตามปริมาณสุทธิจากแบบ")
    if ref in book["site_pipes"]:
        basis = "ความยาวแนวแกน ไม่รวมข้อต่อและงานขุด"
        return regional(book["site_pipes"][ref][2]), basis + (
            " เทียบ PVC 1 นิ้ว รอเลือกวัสดุ" if ref == "unbilled.site_incoming" else "")
    if ref == "unbilled.pile":
        pile = book["pile"]
        count = Decimal(str(row["quantity"]))
        driving = min(max(Decimal(pile["driving_min"]), Decimal(pile["driving_each"]) * count), Decimal(pile["driving_max"]))
        return dict(shared, code=pile["code"], source=pile["source"], url=pile["url"], note=pile["note"],
                    material=Decimal(pile["material"]), labor=driving / count), pile["note"]
    item = book["rates"][ref]
    return dict(shared, code=item["code"], source=item["source"], url=item["url"], note=item["note"],
                material=Decimal(item["material"]), labor=Decimal(item["labor"])), item["note"]


def _wet_doors(spec: dict[str, Any], measured: list[dict[str, Any]]) -> set[str]:
    """Bill rows whose every door is an unselected bathroom door of exactly the size that the shop price covers."""
    if "wet_door_price_reference" not in spec:
        return set()
    price = spec["wet_door_price_reference"]
    if price != wet_door_price_snapshot():
        raise ValueError("Invalid wet door price reference")
    from app.services.calculators.estimate_reference import standard_wet_door

    openings = {o["id"]: o for o in (spec.get("architecture_geometry") or {}).get("openings") or [] if o.get("id")}
    size = price["width_mm"] / 1000, price["height_mm"] / 1000
    found = set()
    for row in measured:
        ids = row.get("quantity_source_ids") or []
        if (str(row.get("catalog_code") or "").startswith("REQUIREMENT-WET-DOOR-") and row.get("unit") == "each"
                and ids and len(set(ids)) == len(ids) == row.get("quantity")
                and all(key in openings and standard_wet_door(openings[key], spec, size) for key in ids)):
            found.add(row["quantity_evidence_id"])
    return found


def _panel_rates(
    spec: dict[str, Any], measured: list[dict[str, Any]], electrical: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """The comparable panel for a measured panel of the same phase count and main rating with room for every pole.

    A drawn DIN rail enclosure takes the comparable of the same number of modules. Any other panel is priced by way.
    """
    if "panel_price_reference" not in spec:
        return {}
    book = spec["panel_price_reference"]
    if book not in (panel_price_snapshot(), panel_price_snapshot(1)):
        raise ValueError("Invalid panel price reference")
    circuits = electrical.get("circuits") or []
    modules = (electrical.get("panel_basis") or {}).get("module_capacity")
    found = {}
    for row in measured:
        code = row.get("catalog_code")
        price = book.get("din_rates", {}).get(code)
        if price is None or price["modules"] != modules:
            price = book["rates"].get(code)
        if (price is None or row.get("kind") != "distribution_panel" or row.get("unit") != "set"
                or row.get("quantity") != 1
                or row.get("required_rating") != {key: price[key] for key in ("phase_count", "main_breaker_a")}
                or not circuits or any(type(c.get("poles")) is not int or c["poles"] < 1 for c in circuits)
                or sum(c["poles"] for c in circuits) > price["ways"]):
            continue
        found[row["quantity_evidence_id"]] = dict(
            code=code, source=price["source"], url=price["url"], version=book["version"],
            origin="bundled", vat_basis=book["vat_basis"], note=price.get("note", book["note"]),
            material=Decimal(str(price["material"])), labor=Decimal(price["labor"]))
    return found


def _breaker_rates(spec: dict[str, Any], measured: list[dict[str, Any]], labor: Decimal) -> dict[str, dict[str, Any]]:
    """The shop price of a DIN rail RCBO of exactly the measured rating. Another rating has no price here."""
    if "breaker_price_reference" not in spec:
        return {}
    book = spec["breaker_price_reference"]
    if book != breaker_price_snapshot():
        raise ValueError("Invalid breaker price reference")
    # A stored Run carries 6.0 for 6 A. Compare numbers, so that 6.3 A never takes the price of a neighbour.
    rates: dict[Any, dict[str, Any]] = {float(amps): price for amps, price in book["rates"].items()}
    found = {}
    for row in measured:
        protection = row.get("required_protection")
        if row.get("kind") != "branch_breaker" or row.get("unit") != "each" or not isinstance(protection, dict):
            continue
        price = rates.get(protection.get("rating_a"))
        if price is None or protection != {**book["protection"], "rating_a": protection["rating_a"]}:
            continue
        found[row["quantity_evidence_id"]] = dict(
            code=book["code"], source=price["source"], url=price["url"], version=book["version"], origin="bundled",
            vat_basis=book["vat_basis"], note=book["note"], material=Decimal(str(price["material"])), labor=labor)
    return found


def _fan_rates(
    spec: dict[str, Any], measured: list[dict[str, Any]], circuits: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """The shop price of the fan model that both the bill row and its circuit name."""
    if "fan_price_reference" not in spec:
        return {}
    price = spec["fan_price_reference"]
    if price != fan_price_snapshot():
        raise ValueError("Invalid fan price reference")
    drawn = {f"electrical.circuits[{c.get('circuit_id')}].quantity": c for c in circuits
             if c.get("load_type") == "ventilation_fan"}
    rating = {key: price[key] for key in ("power_w", "model")}
    return {
        row["quantity_evidence_id"]: dict(
            code=price["code"], source=price["source"], url=price["url"], version=price["version"],
            origin="bundled", vat_basis=price["vat_basis"], note=price["note"],
            material=Decimal(price["material"]), labor=Decimal(price["labor"]))
        for row in measured
        if row.get("kind") == "ventilation_fan" and row.get("unit") == "each"
        and row.get("required_rating") == rating
        and len(refs := row.get("quantity_source_refs") or []) == 1
        and (circuit := drawn.get(refs[0].get("source_field"))) is not None
        and row.get("quantity") == circuit.get("quantity") and circuit.get("unit_power_w") == price["power_w"]
    }


def _equipment_lines(
    spec: dict[str, Any], calc: dict[str, Any], valves: list[dict[str, Any]], traps: list[str],
) -> tuple[list[tuple[dict[str, Any], dict[str, Any], str]], list[str]]:
    """Site valves, grease traps, heater installation and air conditioning extras of this Run, and the ones without a price."""
    if "equipment_price_reference" not in spec:
        return [], []
    book = spec["equipment_price_reference"]
    current = book == equipment_price_snapshot()
    if not current and book not in [equipment_price_snapshot(edition) for edition in (1, 2, 3, 4)]:
        raise ValueError("Invalid equipment price reference")
    lines: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    gaps: list[str] = []
    site_book = spec.get("site_parts_price_reference") or {}
    listed = {**book["valves"], **site_book.get("valves", {})}

    def price(code: str, item: dict[str, Any], material: Decimal, labor: Decimal) -> dict[str, Any]:
        # A price with its own tax basis has its own note, because the note of the book states another basis.
        if current and code.startswith("COMM-"):
            note = item["note"] + " · สมมติรวม VAT รอใบเสนอราคา"
        else:
            note = item["note"] if "vat_basis" in item else " · ".join(
                part for part in (book["note"], item.get("note")) if part)
        version = site_book["version"] if current and code in site_book.get("valves", {}) else book["version"]
        return dict(code=code, source=item["source"], url=item["url"], version=version, origin="bundled",
                    vat_basis=item.get("vat_basis", book["vat_basis"]), note=note, material=material, labor=labor)

    for valve in valves:
        key, item = f"site_valve.{valve['mark']}", listed.get(valve["mark"])
        if valve["tank_allowance"]:
            continue
        if item is None or item["dn_mm"] != valve["dn_mm"]:
            gaps.append(key)
            continue
        material = Decimal(item["material"])
        lines.append((dict(ref=key, name=f"{valve['kind']} {valve['mark']} DN{valve['dn_mm']}", quantity=1, unit="each"),
                      price(valve["mark"], item, material, material * Decimal("0.30")), f"หนึ่งตัวบนท่อ {valve['pipe']}"))
    trap = book["grease_trap"]
    lines += [(dict(ref=f"grease_trap.{mark}", name=f"ถังดักไขมันใต้ซิงก์ {mark} {trap['litres']} ลิตร", quantity=1, unit="each"),
               price("GREASE-TRAP", trap, Decimal(trap["material"]), Decimal(trap["labor"])), "หนึ่งถังต่อซิงก์ครัว")
              for mark in traps]
    heater = book["heater_install"]
    for circuit in (calc.get("electrical") or {}).get("circuits") or []:
        if circuit.get("load_type") != "water_heater":
            continue
        key = f"heater_install.{circuit['circuit_id']}"
        if circuit.get("unit_power_w") != heater["power_w"]:
            gaps.append(key)
            continue
        lines.append((dict(ref=key, name=f"ติดตั้งเครื่องทำน้ำอุ่น วงจร {circuit['circuit_id']}",
                           quantity=circuit["quantity"], unit="each"),
                      price("HEATER-INSTALL", heater, Decimal(heater["amount"]), Decimal(0)),
                      "ค่าบริการติดตั้งต่อเครื่อง แยกจากราคาเครื่อง"))
    cooling, hvac = book["cooling"], calc.get("hvac") or {}
    sizes = {str(r["room_id"]): (r.get("ac_size") or {}).get("recommended_btu") for r in hvac.get("ac_rooms") or []}
    for unit in (hvac.get("split_layout") or {}).get("units") or []:
        rate = cooling["pipe_per_m"].get(f"{sizes.get(str(unit['room_id'])) or 0:g}")
        if unit["status"] != "derived_preliminary" or rate is None:
            gaps.append(f"cooling.{unit['id']}")
            continue
        length = Decimal(str(unit["refrigerant"]["length_m"]))
        extra = length - Decimal(str(cooling["included_pipe_m"]))
        lines.append((dict(ref=f"cooling.base.{unit['id']}", name=f"ชุดขารองคอยล์ร้อน {unit['mark']}", quantity=1,
                           unit="set"),
                      price("AC-BASE", cooling, Decimal(cooling["base"]), Decimal(0)), "หนึ่งชุดต่อคอยล์ร้อน"))
        if extra > 0:
            lines.append((dict(ref=f"cooling.pipe.{unit['id']}", name=f"ท่อน้ำยาแอร์ส่วนเกิน {unit['mark']}",
                               quantity=float(extra), unit="m"),
                          price("AC-PIPE", cooling, Decimal(rate), Decimal(0)),
                          f"แนวท่อ {length:.2f} ม. หัก {cooling['included_pipe_m']:g} ม. ที่รวมในชุดติดตั้ง"))
    surge = (calc.get("electrical") or {}).get("surge_protection")
    if surge and "surge" in book:
        for key, name, item in (("spd", "อุปกรณ์กันไฟกระชาก", surge), ("breaker", "เบรกเกอร์ของ SPD", surge["breaker"])):
            rate = book["surge"].get(item["model"])
            if rate is None:
                gaps.append(f"surge.{key}")
                continue
            lines.append((dict(ref=f"surge.{key}", name=f"{name} {item['name']}", quantity=1, unit="each"),
                          price(item["model"], rate, Decimal(rate["amount"]), Decimal(0)),
                          "หนึ่งชุดที่ตู้เมนตาม SLD"))
        if surge["place"] is None:
            gaps.append("surge.enclosure")
    layout = (calc.get("electrical") or {}).get("communication_layout")
    if layout and "communication" in book:
        rates, points = book["communication"], layout["points"]
        if not layout["rack"] or any(point["length_m"] is None for point in points):
            return lines, [*gaps, "communication"]
        if current and layout.get("gaps"):
            gaps.append("communication")
        totals = layout["quantities"]
        # The entry carries the provider's fibre. Keep its conduit, but do not charge Cat6 work.
        # Preserve the issued quantity and allocation when reading edition 4.
        wired = [point for point in points if point["cables"] > 0] if current else points
        eligible = not current or len(wired) >= 3
        if wired and not eligible:
            gaps.append("communication.work.minimum_three_points")
        extra = sum((max(Decimal(0), Decimal(str(point["length_m"])) - rates["work"]["included_m"]) for point in wired),
                    Decimal(0))
        cable, conduit, work = rates["cable"], rates["conduit"], rates["work"]
        plan = "จำนวนจากผังสื่อสารใน E4"
        for key, name, quantity, unit, amount, basis in (
            ("rack", "ตู้พักสายสื่อสาร 6U", 1, "each", Decimal(rates["rack"]["amount"]), plan),
            ("outlet", "เต้ารับอินเทอร์เน็ต/ทีวี Cat6 2 ช่อง", totals["points"]["data_tv"], "each",
             Decimal(rates["outlet"]["amount"]), plan),
            ("cable", "สาย Cat6 UTP", totals["cable_with_spare_m"], "m",
             (Decimal(cable["box_amount"]) / cable["box_m"]).quantize(Decimal("0.01")), "ความยาวแนวร่างรวมเผื่อ 10%"),
            ("conduit", "ท่อร้อยสายสื่อสาร uPVC 1/2 นิ้ว", totals["conduit_m"], "m",
             (Decimal(conduit["length_amount"]) / Decimal(str(conduit["length_m"]))).quantize(Decimal("0.01")),
             "ความยาวแนวร่าง หนึ่งท่อต่อจุด"),
            ("work", "ค่าเดินสายสื่อสารร้อยท่อ", len(wired) if eligible else 0, "each", Decimal(work["amount"]),
             ("เฉพาะจุด Cat6 ขั้นต่ำ 3 จุด " if current else "ต่อจุด ") + f"ระยะไม่เกิน {work['included_m']} ม."),
            ("work_extra", "ค่าเดินสายสื่อสารส่วนเกินระยะ", float(extra) if eligible else 0, "m",
             Decimal(work["extra_per_m"]),
             f"เฉพาะส่วนที่เกิน {work['included_m']} ม. ต่อจุด"),
        ):
            if quantity:
                rate = rates["work" if key == "work_extra" else key]
                labor_only = current and key in {"work", "work_extra"}
                material, labor = (Decimal(0), amount) if labor_only else (amount, Decimal(0))
                lines.append((dict(ref=f"communication.{key}", name=name, quantity=quantity, unit=unit),
                              price("COMM-" + key.upper().replace("_", "-"), rate, material, labor), basis))
    return lines, gaps


def _floor_rates(spec: dict[str, Any], measured: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The rate of a selected floor material. A room without a selection or with another material stays open."""
    if "floor_price_reference" not in spec:
        return {}
    book = spec["floor_price_reference"]
    if book != floor_price_snapshot():
        raise ValueError("Invalid floor price reference")
    return {
        row["quantity_evidence_id"]: dict(
            code=row["catalog_code"], source=price["source"], url=price["url"], version=book["version"],
            origin="bundled", vat_basis=book["vat_basis"], note=book["note"],
            material=Decimal(price["material"]), labor=Decimal(price["labor"]))
        for row in measured
        if row.get("kind") == "floor_finish" and row.get("unit") == "m2"
        and (price := book["rates"].get(row.get("catalog_code"))) is not None
    }


def build_budget(data: Any, review: dict[str, Any]) -> dict[str, Any]:
    """Extend only work outside the project book. Never turn an allowance into a selected product."""
    if review["conflicts"] or review["unmatched_ids"]:
        raise ValueError("Reconcile measured quantities before estimating allowances")
    spec = data.spec_json
    regional = spec.get("preliminary_price_book") or spec.get("budget_price_book") or preliminary_price_data()
    if regional != preliminary_price_data():
        raise ValueError("Budget edition differs from its regional table")
    origin = spec.get("preliminary_price_origin") or spec.get("budget_price_origin") or "bundled"
    region = ((spec.get("preliminary_basis") or {}).get("region") or {}).get("region_code", "central_bkk")
    mf, lf = (Decimal(str(f)) for f in regional["factors"][region])
    public = spec["public_price_reference"]
    local = public_rates(public)
    septic_sizes = {1000: "C2013", 1600: "C2015"}
    supplement = spec.get("septic_price_reference", {})
    if "septic_price_reference" in spec:
        if supplement != septic_price_snapshot():
            raise ValueError("Invalid septic price reference")
        septic_sizes.update({item["litres"]: code for code, item in supplement["rates"].items()})
    rain_sizes: dict[str, float] = {}
    if "rain_pipe_price_version" in spec:
        from app.services.calculators.roof_draft_drainage import draft_pipe_sizes

        if spec["rain_pipe_price_version"] != 1:
            raise ValueError("Unknown rain pipe price version")
        ancillary = (spec.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
        for roof in ancillary.get("roof_planes") or []:
            for run_id, diameter in draft_pipe_sizes(roof["properties"]).items():
                ref = f"rain.{roof['id']}.{run_id}"
                if ref in rain_sizes:
                    raise ValueError(f"Duplicate rain pipe rate source {ref}")
                rain_sizes[ref] = diameter
    unbilled = spec.get("unbilled_price_reference")
    if spec.get("site_parts_price_reference") not in (None, site_parts_price_snapshot()):
        raise ValueError("Invalid site parts price reference")
    if unbilled is not None and unbilled not in (unbilled_price_snapshot(), unbilled_price_snapshot(1)):
        raise ValueError("Invalid unbilled price reference")
    amounts: list[dict[str, Any]] = []
    covered: list[dict[str, Any]] = []
    unmatched: list[str] = []
    seen = {r["ref"] for r in review["prices"]}
    measured = (data.calc_results.get("boq") or {}).get("items") or []
    kinds = {r.get("kind") for r in measured}
    wet_doors = _wet_doors(spec, measured)
    sourced = _panel_rates(spec, measured, data.calc_results.get("electrical") or {})
    sourced.update(_floor_rates(spec, measured))
    sourced.update(_fan_rates(spec, measured, (data.calc_results.get("electrical") or {}).get("circuits") or []))
    breakers = _breaker_rates(spec, measured, Decimal(str(regional["rates"]["ELEC-RCBO-DIN"]["labor_thb"])) * lf)
    sanitary = data.calc_results.get("sanitary") or {}
    routes = {r["segment_id"]: r for r in (sanitary.get("route_measurements") or {}).get("rows", [])}
    allowance = {"pipe_fitting": Decimal(0), "pipe_support": Decimal(0)}
    register = sanitary.get("route_measurements") or {}
    parts = register.get("accessories", [])
    if parts:
        from app.services.calculators.pipe_accessories import EDITIONS

        if (register.get("accessory_edition") not in EDITIONS or len({p["id"] for p in parts}) != len(parts)
                or any(p["ref"] not in allowance or not p["pipe_ids"] or not set(p["pipe_ids"]) <= routes.keys()
                       or p["material_thb"] <= 0 for p in parts)):
            raise ValueError("Invalid pipe accessory register")
    roof_area = Decimal(0)
    if spec.get("equipment_edition"):
        for priced in review["prices"]:
            if priced["ref"].startswith("finish.roof.") and priced["unit"] == "m2":
                roof_area += Decimal(str(priced["quantity"]))

    def rate(code: str) -> dict[str, Any]:
        if code in supplement.get("rates", {}):
            extra = supplement["rates"][code]
            return dict(code=code, source=supplement["source"], url=supplement["url"],
                        version=supplement["version"], origin="bundled", vat_basis=supplement["vat_basis"],
                        material=Decimal(extra["material"]), labor=Decimal(extra["labor"]), note=supplement["note"])
        if code in local:
            item = local[code]
            vat = {"รวม VAT": "VAT_INCLUDED", "แยก VAT": "VAT_EXCLUDED"}.get(item["vat"], "ASSUMED_EXCLUDED")
            return dict(code=code, source=item["source"], url=item["url"], version=public["version"],
                        origin=public["origin"], vat_basis=vat, material=Decimal(str(item["material"])),
                        labor=Decimal(str(item["labor"])), note=item["note"])
        item = regional["rates"][code]
        return dict(code=code, source=item["source"], version=regional["version"], origin=origin,
                    vat_basis="VAT_EXCLUDED", material=Decimal(str(item["material_thb"])) * mf,
                    labor=Decimal(str(item["labor_thb"])) * lf)

    def pipe_rate(code: str) -> dict[str, Any]:
        item = rate(code)
        item["material"] *= Decimal("1.10")
        item["rule"] = _PIPE_RULE
        return item

    def record(row: dict[str, Any], group: str, price: dict[str, Any], basis: str) -> None:
        key = row["ref"]
        if not key or key in seen:
            raise ValueError(f"Missing or duplicate budget identity: {key}")
        seen.add(key)
        qty = Decimal(str(row["quantity"]))
        material, labor = price["material"], price["labor"]
        labor_only = (group == "equipment" and price.get("version") == "th-equipment-20261229-v5"
                      and key in {"communication.work", "communication.work_extra"})
        invalid_rate = (material != 0 or labor <= 0) if labor_only else (material <= 0 or labor < 0)
        if not qty.is_finite() or qty <= 0 or invalid_rate:
            raise ValueError(f"Invalid budget quantity or rate: {key}")
        amounts.append({
            **{k: v for k, v in price.items() if k not in ("material", "labor")},
            "ref": key, "name": row["name"], "group": group, "basis": basis, "status": "PROVISIONAL",
            "quantity": float(qty), "unit": row["unit"], "material_thb": float(material), "labor_thb": float(labor),
            "unit_price_thb": float(material + labor), "total_price_thb": _money(qty * (material + labor)),
        })

    # These comparisons were matched against the source circuit, member or finish by estimate_review.
    alternatives = (review.get("public_comparison") or {}).get("matches") or {}
    for row in review["pending"]:
        key = row["ref"]
        if key.startswith("boq.electrical.pump.") and spec.get("pump_curve_edition"):
            from app.services.calculators.pump_duty import validate_duty

            basis = sanitary["pump_basis"]
            duty = validate_duty(basis.get("duty"), basis["calculation_peak_flow_lpm"], basis["head_m"])
            source, = (r for r in measured if r["quantity_evidence_id"] == key)
            circuits = data.calc_results["electrical"]["circuits"]
            branch, = (c for c in circuits if c["load_type"] == "pump")
            if (duty["edition"] != spec["pump_curve_edition"] or row["unit"] != "each"
                    or row["quantity"] != 1 or source["kind"] != "pump" or branch["quantity"] != 1
                    or source.get("required_rating") != {"power_w": duty["input_w"]}
                    or branch["power_w"] != duty["input_w"] or branch["current_a"] != duty["current_a"]):
                raise ValueError(f"Inconsistent pump quantity or rating for {key}")
            record(row, "measured", dict(
                code=duty["code"], source="Sahawat · DAB", url=duty["price_url"], version=duty["edition"],
                origin="bundled", vat_basis=duty["vat_basis"], material=Decimal(str(duty["material_thb"])),
                labor=Decimal(0),
            ), "ราคาเครื่องตามกราฟ Q-H ไม่รวมค่าติดตั้ง สมมติราคาแยก VAT")
            continue
        if key in wet_doors:
            door = spec["wet_door_price_reference"]
            if row["unit"] != "each":
                raise ValueError(f"Inconsistent door unit for {key}")
            record(row, "measured", dict(
                code=door["code"], source=door["source"], url=door["url"], version=door["version"], origin="bundled",
                vat_basis=door["vat_basis"], material=Decimal(door["material"]), labor=Decimal(door["labor"]),
            ), door["note"])
            continue
        if key in sourced:
            record(row, "measured", sourced[key], sourced[key]["note"])
            continue
        choice = row.get("regional_reference") or (review.get("supplemental_references") or {}).get(key) or {}
        code = choice.get("code")
        if key in breakers and code == breakers[key]["code"]:
            record(row, "measured", breakers[key], f"{choice.get('note', '')} · {breakers[key]['note']}")
            continue
        if "breaker_price_reference" in spec and code == spec["breaker_price_reference"]["code"]:
            # This Run froze shop prices by rating. A breaker outside them stays open instead of taking the regional rate.
            unmatched.append(key)
            continue
        if isinstance(code, str) and code in regional["rates"]:
            source_unit = regional["rates"][code]["unit"]
            if row["unit"] != {"ea": "each", "set": "each"}.get(source_unit, source_unit):
                unmatched.append(key)
                continue
            basis = choice.get("note", "")
            if source_unit == "set":
                basis += " · ประมาณ 1 ชุดต่อรายการ"
            if code == "ARCH-ROOF-MS40":
                roof_area += Decimal(str(row["quantity"]))
        elif len(alternatives.get(key, [])) == 1 and alternatives[key][0] in {"C2066", "C2067", "RMUTT-PU"}:
            code = str(alternatives[key][0])
            if row["unit"] != ("m" if code == "RMUTT-PU" else "each"):
                unmatched.append(key)
                continue
            basis = local[code]["note"]
        else:
            unmatched.append(key)
            continue
        record(row, "measured", rate(code), basis)

    # Contact areas come from the same ordered member collection used by _formwork_members.
    civil = (data.calc_results.get("civil") or {}).get("civil_v2") or {}
    members = (civil.get("rebar_takeoff") or {}).get("concrete_rows") or []
    formwork = {f"{m['member_id']}:{i}": m["category"] for i, m in enumerate(members, 1)}
    overhead = []
    for row in review["scope"]:
        key, unit, qty = row["ref"], row["unit"], row["quantity"]
        if row["status"] in {"EXCLUDED", "NOT_APPLICABLE", "INCLUDED"}:
            continue
        if key.startswith("unbilled."):
            if unbilled is None:
                raise ValueError(f"No rate book for {key}")
            record(row, "unbilled", *_unbilled_rate(spec, unbilled, row, rate, (mf, lf)))
            continue
        if key in allowance or key == "roof_waste":
            overhead.append(row)
            continue
        if key == "roof_net" and roof_area:
            covered.append(dict(ref=key, basis="พื้นที่มุงแยกรายผืนแล้ว"))
            continue
        if formwork.get(key) == "grade_beam" and "boq.civil_v2.formwork.grade_beam" in seen:
            covered.append(dict(ref=key, basis="boq.civil_v2.formwork.grade_beam"))
            continue
        if qty == 0 and (formwork.get(key) == "slab_on_ground" or key.startswith("soffit.")):
            covered.append(dict(ref=key, basis="ไม่มีพื้นที่สุทธิ"))
            continue
        if not qty:
            unmatched.append(key)
            continue
        if key in formwork and unit == "m2":
            record(row, "formwork", rate("STR-FORMWORK"), "พื้นที่สัมผัสแบบรายชิ้น")
        elif key.startswith("wall_volume.") and unit == "m3":
            if "masonry_price_reference" in spec:
                comparable = _masonry_allowance(spec, row, region, (mf, lf) if unbilled else None)
                if comparable is None:
                    unmatched.append(key)
                else:
                    record(row, "wall", comparable, "เทียบอิฐมอญเต็มแผ่น ปริมาตรสุทธิ ÷ 0.15 ม. แยกฉาบสี ก่อน Factor F"
                           + ("" if region == "central_bkk" else " · คูณตัวคูณราคาของภาค"))
                continue
            # Historical budgets retain the original AAC comparison.
            wall = rate("ARCH-WALL-AAC-100")
            for field in ("material", "labor"):
                wall[field] /= Decimal("0.10")
            record(row, "wall", wall, "เทียบผนังมวลเบาหนา 100 มม. ต่อ ลบ.ม. แยกงานฉาบสี")
        elif key.startswith("frame.") and unit == "kg":
            record(row, "roof", rate("STR-ROOF-C100"), "เทียบโครงเหล็กต่อน้ำหนักสุทธิ")
        elif key.startswith("fascia.") and unit == "m":
            record(row, "roof", rate("ARCH-FASCIA-8"), "ความยาวเชิงชาย")
        elif key.startswith("soffit.") and unit == "m2":
            record(row, "roof", rate("ARCH-SOFFIT-V3"), "พื้นที่ฉายชายคา")
        elif key.startswith("rain.") and unit == "m" and "rain_pipe_price_version" in spec:
            if key.split(".")[-1].startswith("G-"):
                record(row, "drainage", rate("B1111"), "เทียบราง 5 นิ้ว รวมขอรัดราง")
                continue
            dn = rain_sizes.get(key)
            rain_series = SIZES.get(("PVC", dn)) if dn is not None else None
            if not rain_series:
                unmatched.append(key)
                continue
            record(row, "drainage", pipe_rate(rain_series.price_code),
                   f"ท่อฝน PVC DN{dn:g} เผื่อวัสดุ 10% ไม่รวมข้อต่อและตัวยึด")
        elif key.startswith("rain.") and unit == "m" and key.split(".")[-1].startswith(("G-", "RW-")):
            record(row, "drainage", rate("B1111" if key.split(".")[-1].startswith("G-") else "B1113"),
                   "เทียบราง 5 นิ้วหรือท่อฝน 3 นิ้ว")
        elif key in routes and unit == "m":
            segment = routes[key]
            material = segment["material"]
            series = SIZES.get((material, segment["diameter_mm"]))
            if not series:
                unmatched.append(key)
                continue
            pipe = pipe_rate(series.price_code)
            if not spec.get("pipe_dimension_profile") and not parts:
                # Historical runs without a physical register retain the original estimate.
                value = Decimal(str(qty)) * pipe["material"]
                allowance["pipe_fitting"] += value * Decimal("0.50" if material == "PPR" else "0.40")
                allowance["pipe_support"] += value * Decimal("0.10")
            record(row, "pipe", pipe, "คิดตามระยะวัด เผื่อวัสดุท่อ 10% ในราคาต่อเมตร")
        else:
            unmatched.append(key)

    for row in overhead:
        key = row["ref"]
        if key == "roof_waste" and roof_area:
            sheet = rate("ARCH-ROOF-MS40")
            pct = regional["rates"][sheet["code"]]["waste_pct"]
            sheet["labor"] = Decimal(0)
            record(dict(row, quantity=roof_area * Decimal(str(pct)) / 100, unit="m2"),
                   "allowance", sheet, f"เฉพาะค่าวัสดุเผื่อซ้อนและเศษ {pct}% ของพื้นที่มุง")
        elif parts and key in allowance and key not in kinds:
            units = [p for p in parts if p["ref"] == key]
            if not units:
                unmatched.append(key)
                continue
            cost = sum(Decimal(str(p["material_thb"])) for p in units) / Decimal(len(units))
            fitting = key == "pipe_fitting"
            price = dict(code=key, material=cost, labor=cost * Decimal("0.30"),
                         source="SCG 2568 · DR / PP-R" if fitting else "SET · Adjustable Band Hanger",
                         url=units[0]["price_url"], version=register["accessory_edition"], origin="derived",
                         vat_basis="VAT_INCLUDED" if fitting else "ASSUMED_EXCLUDED")
            record(dict(row, quantity=len(units), unit="each"), "pipe", price,
                   "เฉลี่ยต่อจุดตามแผ่นจุดติดตั้งอุปกรณ์ท่อ · แรงประมาณ 30% ฐานภาษีเดียวกับวัสดุ")
        elif allowance.get(key) and key not in kinds:
            cost = allowance[key]
            price = dict(code=key, material=cost, labor=cost * Decimal("0.30"), source="ประมาณการระบบสุขาภิบาล ข้อ 3",
                         url=_PIPE_RULE, version="2569", origin="derived", vat_basis="ASSUMED_EXCLUDED")
            rule = "ข้อต่อ PPR 50% และ PVC ระบายน้ำ 40%" if key == "pipe_fitting" else "อุปกรณ์รองรับท่อ 10%"
            record(dict(row, quantity=1, unit="lot"), "allowance", price, rule + " ของค่าวัสดุท่อ บวกแรง 30%")
        else:
            unmatched.append(key)

    equipment = {"light": ("ELEC-LED-12W", "โคมไฟ"), "switch": ("D2001", "สวิตช์"),
                 "receptacle": ("D2009", "เต้ารับ")}
    electrical = data.calc_results.get("electrical") or {}
    devices = electrical.get("coordination_devices") or []
    optics = (_lighting_links(str(data.design_run_id), electrical)
              if spec.get("luminaire_budget_version") == 1 else {})
    for device in devices:
        kind = device["type"]
        if kind not in equipment or kind in kinds:
            continue
        code, label = equipment[kind]
        price = rate(code)
        basis = "หนึ่งจุดตามทะเบียนอุปกรณ์ คิดค่าอุปกรณ์พร้อมติดตั้ง"
        if kind == "light" and optics:
            model = optics[device["id"]]
            price.update(optical_reference=model, rate_scope="POINT_ALLOWANCE")
            basis = f"อ้างอิงแสง {model} · เผื่อโคม 12 W และค่าแรงต่อจุด ยังไม่มีราคาเฉพาะรุ่น"
        record(dict(ref=f"device.{device['id']}", name=f"{label} {device.get('label', '')}", quantity=1, unit="each"),
               "device", price, basis)
    for kind, title, options in (("tank", "ถังเก็บน้ำ", {1000: "C2039", 1500: "C2040"}),
                                  ("septic", "ถังบำบัด", septic_sizes)):
        if kind in kinds or f"{kind}_tank" in kinds or (kind == "tank" and "water_tank" in kinds):
            continue
        tank = sanitary.get(kind) or {}
        for index, capacity in enumerate(tank.get("tank_unit_sizes_l") or [], 1):
            key = f"{kind}.{index}"
            if capacity <= 0:
                unmatched.append(key)
                continue
            size = min((size for size in options if size >= capacity), default=max(options))
            unit_rate = rate(options[size])
            if size < capacity:
                for field in ("material", "labor"):
                    unit_rate[field] *= Decimal(str(capacity)) / size
            basis = f"เทียบถัง {size} ลิตร" + (" ปรับตามความจุ" if size < capacity else "")
            if kind == "septic" and supplement:
                if size == capacity:
                    basis = f"ตรงความจุ {size} ลิตร"
                elif size > capacity:
                    basis += " ขนาดใหญ่กว่าที่ออกแบบ"
                basis += " · " + supplement["note"]
            record(dict(ref=key, name=f"{title} {capacity:g} ลิตร", quantity=1, unit="each"),
                   "tank", unit_rate, basis)
            if kind == "tank" and "valve" not in kinds:
                record(dict(ref=f"valves.{index}", name="วาล์วเข้าและออกถัง", quantity=2, unit="each"),
                       "allowance", rate("CMU-V"), "เผื่อวาล์วทางเข้าและออกอย่างละตัวต่อถัง"
                       + (" ตรงกับ V-02 และ V-03 ในแบบ" if index == 1 and (register.get("site_works") or {}).get("valves") else ""))

    from app.services.generators.pipe_line_sheet import valve_rows
    from app.services.sanitary_site_works import drafted_site_works

    works = drafted_site_works(register)
    traps = [node["id"] for node in (works or {}).get("nodes", []) if node["kind"] == "grease_trap"]
    lines, gaps = _equipment_lines(spec, data.calc_results, valve_rows(works), traps)
    for row, price, basis in lines:
        record(row, "equipment", price, basis)
    if parts_book := spec.get("site_parts_price_reference"):
        from app.services.sanitary_site_parts import part_lines

        priced_parts, open_parts = part_lines(works, parts_book)
        gaps += open_parts
        for ref, name, quantity, unit, code, basis in priced_parts:
            listed_rate = parts_book["rates"][code]
            if listed_rate.get("pipe_code"):
                unit_rate = pipe_rate(listed_rate["pipe_code"])
            else:
                material = Decimal(listed_rate["material"])
                unit_rate = dict(code=code, source=listed_rate["source"], url=listed_rate["url"], origin="bundled",
                                 version=parts_book["version"], vat_basis=parts_book["vat_basis"], note=parts_book["note"],
                                 material=material, labor=material * Decimal("0.30"))
            record(dict(ref=ref, name=name, quantity=quantity, unit=unit), "equipment", unit_rate, basis)

    subtotal = sum_thb(row["total_price_thb"] for row in amounts)
    included = sum_thb(row["total_price_thb"] for row in amounts if row["vat_basis"] == "VAT_INCLUDED")
    # Round tax once on the combined taxable base, then remove VAT already posted to the project.
    vat = sum_thb((additional_vat(sum_thb((review.get("subtotal_thb", 0), subtotal)),
                                 sum_thb((review.get("included_thb", 0), included))),
                   -review.get("vat_thb", 0)))
    budget: dict[str, Any] = {
        "version": "pilot-budget/1", "status": "INCOMPLETE" if unmatched else "PROVISIONAL",
        "payable": False, "run": str(data.design_run_id), "region": region,
        "regional_sha256": regional["sha256"], "public_sha256": public["sha256"],
        "items": amounts, "covered": covered, "unmatched": unmatched,
        **({"pipe_accessories": parts} if parts else {}),
        **({"equipment_gaps": gaps} if gaps else {}),
        "project_subtotal_thb": review.get("subtotal_thb"), "project_total_thb": review["priced_total_thb"],
        "subtotal_thb": subtotal, "vat_included_base_thb": included, "vat_thb": vat,
        "budget_total_thb": sum_thb((review["priced_total_thb"], subtotal, vat)),
    }
    # A measured quantity awaiting a rate is still a decision we can trace. Other
    # gaps (e.g. missing sizing data) cannot be reconciled from the register.
    traceable = spec.get("measured_gap_trace_version") == 1 and set(unmatched) <= {
        row["ref"] for row in review["pending"]
    }
    if spec.get("equipment_edition") and (not unmatched or traceable):
        budget["scope_resolution"] = resolve_scope(review, budget)
    return budget


def resolve_scope(review: dict[str, Any], budget: dict[str, Any]) -> list[dict[str, Any]]:
    """Reconcile provisional coverage without changing the project price register."""
    run = budget["run"]
    scheduled = {r["ref"]: r for r in budget["items"]}
    covered = {r["ref"]: r["basis"] for r in budget["covered"]}
    primary = {r["ref"]: r for r in review["prices"]}
    missing = set(budget.get("unmatched", []))
    lines = [*review["pending"], *review["scope"]]
    if (len({r["ref"] for r in lines}) != len(lines) or len(scheduled) != len(budget["items"])
            or len(missing) != len(budget.get("unmatched", []))
            or missing & (scheduled.keys() | covered.keys() | primary.keys())
            or len(covered) != len(budget["covered"]) or len(primary) != len(review["prices"])
            or scheduled.keys() & covered.keys() or primary.keys() & (scheduled.keys() | covered.keys())):
        raise ValueError(f"{run}: duplicate BOQ coverage")
    pending = {r["ref"] for r in review["pending"]}
    if pending != {k for k, v in scheduled.items() if v["group"] == "measured"} | missing:
        raise ValueError(f"{run}: measured budget reference mismatch")
    required = {r["ref"] for r in lines if r["status"] in {"REVIEW", "UNMEASURED", "UNPRICED"}}
    actual = {k for k, v in scheduled.items() if v["group"] not in {"device", "tank", "equipment"}
              and not k.startswith("valves.")} | covered.keys() | missing
    if required != actual:
        raise ValueError(f"{run}: unmatched budget scope {sorted(required ^ actual)}")
    grade = "boq.civil_v2.formwork.grade_beam"
    grouped = [r for r in lines if covered.get(r["ref"]) == grade]
    if grouped:
        area = sum(Decimal(str(r["quantity"])) for r in grouped)
        # A matching project rate supersedes the reference. The member areas must
        # reconcile to the one surviving row whichever book supplied its price.
        parent = primary.get(grade) or scheduled.get(grade)
        if (not parent or parent["unit"] != "m2" or any(r["unit"] != "m2" for r in grouped)
                or abs(area - Decimal(str(parent["quantity"]))) > Decimal(".0005")):
            raise ValueError(f"{run}: inconsistent grade beam formwork area")
    roofs = [r for r in scheduled.values() if r["group"] == "measured" and r["code"] == "ARCH-ROOF-MS40"]
    roofs.extend(r for k, r in primary.items() if k.startswith("finish.roof.") and r["unit"] == "m2")
    rows = []
    for row in sorted(lines, key=lambda r: r["ref"]):
        key = row["ref"]
        qty, unit = row["quantity"], row["unit"]
        if key in scheduled:
            quote = scheduled[key]
            if key == "roof_waste" and qty is None and roofs:
                qty, unit = quote["quantity"], quote["unit"]
            if (qty != quote["quantity"] or unit != quote["unit"] or quote["total_price_thb"] <= 0
                    or not quote["source"] or not quote["version"] or not quote["vat_basis"]):
                raise ValueError(f"{run}/{key}: budget measurement or rate differs")
            status, basis = quote["status"], quote["code"]
        elif key in missing:
            if (row["status"] != "UNPRICED" or row.get("amount") is not None or not row.get("reason")
                    or not unit or not qty or not Decimal(str(qty)).is_finite() or qty <= 0):
                raise ValueError(f"{run}/{key}: invalid unpriced measurement")
            status, basis = "UNPRICED", row["reason"]
        elif key in covered:
            status, basis = "INCLUDED", covered[key]
            if key == "roof_net":
                # Each separately billed surface is rounded to 0.001 square metres.
                if (not roofs or unit != "m2" or any(r["unit"] != unit for r in roofs)
                        or abs(sum(r["quantity"] for r in roofs) - qty) > .0005 * len(roofs) + 1e-9):
                    raise ValueError(f"{run}/{key}: roof coverage differs from billed planes")
                basis = ", ".join(sorted(r["ref"] for r in roofs))
            elif qty == 0 and key.startswith("soffit."):
                status = "ZERO_AREA"
            elif basis != grade:
                raise ValueError(f"{run}/{key}: unsupported aggregate")
        elif row["status"] in {"EXCLUDED", "NOT_APPLICABLE", "INCLUDED"} and row.get("reason"):
            status, basis = row["status"], row["reason"]
        else:
            raise ValueError(f"{run}/{key}: no budget decision")
        rows.append({"ref": key, "name": row["name"], "quantity": qty, "unit": unit,
                     "project_state": row["status"], "budget_state": status, "basis": basis})
    return rows
