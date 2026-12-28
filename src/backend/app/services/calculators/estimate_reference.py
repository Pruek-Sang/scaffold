"""Frozen Thai cost comparisons for new draft estimates. Never populate a payable rate."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from typing import Any
from uuid import UUID

from app.services.calculators import din_panel, hip_panel

_LEGACY = "TH-2026-12-12-v1"
_V2 = "TH-2026-12-13-v2"
EDITION = "TH-2026-12-13-v3"
_V3_DIGEST = "bb00cf6a097833d522c14a43af11acb963f2a39319f0ed44d16eb8b74a54e2ac"
_DRAFT_DIGEST = "2e4032ba89874419ed8b111bba86728b86744ad232d5a737008121589a0d8a5d"
_FILE = Path(__file__).resolve().parents[2] / "assets" / "boq" / "benchmark-th-v1.json"
_DIGEST = "3acdf38f7244a8801da8a22158fab063209bfdda69012a997d096f7b564c263d"
_STEEL = {
    "CIV-REBAR-SD40-DB12": "DB12",
    "CIV-REBAR-SD40-DB16": "DB16",
    "CIV-REBAR-SR24-RB9": "RB9",
}


_MORE_STEEL = {
    "CIV-REBAR-SD40-DB20": "DB20",
    "CIV-REBAR-SD40-DB25": "DB25",
}


@lru_cache(maxsize=2)
def _published_book(edition: str) -> dict[str, Any]:
    if edition == EDITION:
        delta = _FILE.with_name("benchmark-th-v3.json").read_bytes().replace(b"\r\n", b"\n")
        if sha256(delta).hexdigest() != _V3_DIGEST:
            raise ValueError("Unexpected extended comparison edition")
        extension = json.loads(delta)
        if (extension["status"], extension["currency"], extension["edition"], extension["extends"]) != (
            "REFERENCE_ONLY", "THB", EDITION, _V2,
        ):
            raise ValueError("Invalid extended comparison")
        result = deepcopy(_published_book(_V2))
        result.update(edition=EDITION, sha256=_V3_DIGEST, parent_sha256=_DRAFT_DIGEST)
        result["sources"].update(extension["sources"])
        result["rates"].update(extension["rates"])
        result["draft_choices"]["ROOF"]["source"] = extension["roof_source"]
        return result
    if edition != _V2:
        raise ValueError("Unknown comparison edition")
    raw = _FILE.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != _DIGEST:
        raise ValueError("Unexpected benchmark edition")
    doc = json.loads(raw)
    if (doc["status"], doc["currency"], doc["edition"]) != ("REFERENCE_ONLY", "THB", _LEGACY):
        raise ValueError("Invalid preliminary price reference")
    extra = _FILE.with_name("benchmark-th-v2.json").read_bytes().replace(b"\r\n", b"\n")
    if sha256(extra).hexdigest() != _DRAFT_DIGEST:
        raise ValueError("Unexpected draft comparison edition")
    choices = json.loads(extra)
    if (choices["status"], choices["currency"], choices["edition"]) != ("REFERENCE_ONLY", "THB", _V2):
        raise ValueError("Invalid draft comparison")
    return {
        "edition": _V2, "sha256": _DRAFT_DIGEST, "base_sha256": _DIGEST, "status": "REFERENCE_ONLY",
        "draft_choices": choices["draft_choices"],
        "rates": {key: doc["rates"][key] for key in (*_STEEL.values(), "WALL")},
        "sources": {key: doc["sources"][key] for key in ("S1", "S2")},
    }


def comparison_snapshot() -> dict[str, Any]:
    """Freeze comparisons at creation. A mutable run must not share the published reference."""
    return deepcopy(_published_book(EDITION))


def _valid_draft(book: dict[str, Any]) -> bool:
    return book.get("edition") in (_V2, EDITION) and book == _published_book(book["edition"])


def _choice(book: dict[str, Any], key: str, quantity: Decimal) -> dict[str, Any]:
    rate = book["draft_choices"][key]
    material = Decimal(rate["material"])
    labour = None if rate["labour"] is None else Decimal(rate["labour"])
    total = quantity * (material if labour is None else material + labour)
    return {
        **rate, "key": key, "edition": book["edition"], "status": "REFERENCE_ONLY",
        "quantity": float(quantity), "material": float(material),
        "labour": None if labour is None else float(labour),
        "amount": float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
    }


def _single_roof(spec: dict[str, Any]) -> dict[str, Any] | None:
    anc = (spec.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
    planes = anc.get("roof_planes") or []
    if len(planes) != 1 or not isinstance(planes[0], dict) or spec.get("engineer_overrides"):
        return None
    plane: dict[str, Any] = planes[0]
    if not plane.get("id") or plane.get("status") != "preliminary" or plane.get("catalog_ref"):
        return None
    return plane


def eave_comparisons(
    spec: dict[str, Any], verified: dict[str, Any], solved: dict[str, Any], kinds: set[Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Caller has replayed the solver and checked trim, IDs and binding for this roof."""
    from shapely.geometry import Polygon

    book = spec.get("estimate_reference_book")
    plane = _single_roof(spec)
    if (plane is None or not book or not _valid_draft(book)
            or verified["source_status"] not in ("profile_default", "derived_preliminary")
            or verified["fascia_drop_mm"] != 200 or solved["inputs"]["overhang_mm"] <= 0
            or plane.get("overhang_m") != solved["inputs"]["overhang_mm"] / 1000):
        return None, None
    length = verified["quantities"]["fascia_length_m"]
    fascia = None if "fascia" in kinds else _choice(book, "FASCIA", Decimal(str(length)))
    if "soffit" in kinds:
        return fascia, None
    roof = Polygon(solved["boundary_mm"])
    inside = Polygon(solved["inputs"]["footprint_mm"])
    if not roof.is_valid or not inside.is_valid or not roof.contains(inside):
        return fascia, None
    area = (Decimal(str(roof.area)) - Decimal(str(inside.area))) / 1_000_000
    if area <= 0:
        return fascia, None
    count = (area / Decimal("0.72")).to_integral_value(rounding=ROUND_CEILING)
    return fascia, {
        "ref": "soffit." + str(plane["id"]), "name": "ฝ้าชายคาแนวราบ (สมมติ)",
        "quantity": float(area), "unit": "m2", "amount": None, "status": "REVIEW",
        "reason": "พื้นที่ฉายหลังคาลบพื้นที่ตัวบ้าน สมมติปิดเต็มแนวราบ ต้องตรวจช่องเว้น ระดับ โครงและผังตัด",
        "comparison": _choice(book, "SOFFIT", count),
    }


def muji_cover_surfaces(geometry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Rebuild both sloping surfaces and reject ambiguous joins or missing quantity evidence."""
    from app.services.calculators.preliminary_ceiling_catalog import _roof_overhead
    from app.services.calculators.roof_geometry import (
        DECLARED_MONO_SOLVER_ID, SOLVER_ID, validate_roof_edge_trim,
    )

    try:
        anc = geometry["ancillary_geometry"]
        planes = anc["roof_planes"]
        if (not geometry.get("spec_id") or len(planes) != 2 or anc.get("roof_openings")
                or {p["plane_label"] for p in planes} != {"R1", "R2-CARPORT"}
                or len({p["floor_id"] for p in planes}) != 1 or not planes[0]["floor_id"]
                or any(not p["id"] or p["source_spec_id"] != geometry["spec_id"] for p in planes)):
            return {}
        regions = _roof_overhead(geometry)
        if len(regions) != 2 or regions[0][0].intersection(regions[1][0]).area > 1.0:
            return {}
        verified = {}
        for plane, (_, model, ref) in zip(planes, regions, strict=True):
            key = plane["id"]
            family = "gable" if plane["plane_label"] == "R1" else "mono_pitch"
            allowed = (SOLVER_ID,) if family == "gable" else (SOLVER_ID, DECLARED_MONO_SOLVER_ID)
            if (key in verified or ref["source_id"] != key or model["roof_family"] != family
                    or model["solver_id"] not in allowed):
                return {}
            # Edge trim rebuilds the full roof using its recorded solver and checks all faces.
            validate_roof_edge_trim(plane["properties"]["edge_trim"], model)
            verified[key] = model
        return verified
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        return {}


def _metal_sheet(held: dict[str, Any], spec: dict[str, Any]) -> bool:
    from app.services.calculators.roof_geometry import validate_roof_edge_trim

    plane = _single_roof(spec)
    if spec.get("muji_quantity_review_version") == 1:
        geometry = spec.get("architecture_geometry") or {}
        identity = held.get("source_id")
        if (not isinstance(identity, str) or spec.get("engineer_overrides")
                or identity not in muji_cover_surfaces(geometry)):
            return False
        plane = next(p for p in geometry["ancillary_geometry"]["roof_planes"] if p["id"] == identity)
        if not plane or plane.get("status") != "preliminary" or plane.get("catalog_ref"):
            return False
    if (not plane or plane["id"] != held.get("source_id")
            or plane.get("material") != "metal_sheet" or held.get("material_ref") != "metal_sheet"
            or held.get("unit") != "m2" or held.get("unpriced") is not True):
        return False
    try:
        props = plane["properties"]
        model = props["solved_geometry"]
        validate_roof_edge_trim(props["edge_trim"], model)
        return bool(held.get("geometry_sha256") == model["geometry_sha256"]
                    and held.get("net_geometric_area_m2") == model["surface_area_m2"]
                    and held.get("quantity") == round(model["surface_area_m2"], 3))
    except (ValueError, KeyError, TypeError, OverflowError):
        return False


def _wet_door(held: dict[str, Any], source: dict[str, Any], spec: dict[str, Any]) -> bool:
    ids = held.get("source_ids") or []
    if (not isinstance(ids, list) or not all(isinstance(key, str) and key for key in ids)
            or len(ids) != held["quantity"] or len(set(ids)) != len(ids) or source.get("quantity_source_ids") != ids
            or held.get("description") != source.get("description")
            or "UPVC/WPC รอยืนยันชนิด" not in str(source.get("description"))):
        return False
    openings = (spec.get("architecture_geometry") or {}).get("openings") or []
    matching = [o for o in openings if o.get("id") in ids]
    if Counter(o["id"] for o in matching) != Counter(ids):
        return False
    # Preserve historical host-side traces. Newly measured shared doors follow
    # the unique adjacent wet room without rewriting a frozen opening.
    hosts = Counter(o.get("room_id") for o in matching)
    from app.services.opening_register import wet_room_ids
    wet = wet_room_ids(spec.get("rooms") or [])
    mapped: Counter[str | None] = Counter()
    for door in matching:
        adjacent = wet.intersection((door.get("room_id"), door.get("connects_to_room_id")))
        mapped[next(iter(adjacent)) if len(adjacent) == 1 else door.get("room_id")] += 1
    if held.get("quantity_trace") not in (hosts, mapped):
        return False
    return all(standard_wet_door(door, spec) for door in matching)


def standard_wet_door(
    door: dict[str, Any], spec: dict[str, Any], size_m: tuple[float, float] = (0.9, 2.0),
) -> bool:
    profile = (door.get("properties") or {}).get("assembly_profile") or {}
    adjacent = (door.get("room_id"), door.get("connects_to_room_id"))
    return bool(
        door.get("status") == "preliminary" and not door.get("catalog_ref") and not door.get("material")
        and (door.get("opening_type"), door.get("opening_subtype")) == ("door", "single_swing")
        and (door.get("width_m"), door.get("height_m")) == size_m
        and profile.get("source_status") == "derived_preliminary"
        and profile.get("panel_count") == 1 and profile.get("glazed") is False
        and any(r.get("id") and r["id"] in adjacent and r.get("room_type") == "bathroom"
                for r in spec.get("rooms") or [])
    )


def _ac_matches(
    held: dict[str, Any], source: dict[str, Any], spec: dict[str, Any], calc: dict[str, Any], btu: int,
) -> bool:
    hvac = spec.get("hvac") or {}
    for field, value in (("ac.type_default", "split_unit"), ("ac.refrigerant_default", "R32"),
                         ("ac.duct_type", "none")):
        setting = hvac.get(field) or {}
        if setting.get("source") != "system_default" or setting.get("value") != value:
            return False
    trace = held.get("quantity_trace") or {}
    if (held.get("required_rating") != {"btu": btu} or source.get("required_rating") != {"btu": btu}
            or len(trace) != 1 or source.get("model") or held.get("model")):
        return False
    rooms = [r for r in (calc.get("hvac") or {}).get("ac_rooms") or []
             if r.get("room_id") and trace.get(r["room_id"]) == 1]
    return len(rooms) == 1 and (rooms[0].get("ac_size") or {}).get("recommended_btu") == btu


def draft_reference(
    book: dict[str, Any] | None, held: dict[str, Any], source: dict[str, Any] | None,
    spec: dict[str, Any], calc: dict[str, Any],
) -> dict[str, Any] | None:
    """Illustrative alternative for measured, unpriced drafts only. Never choose a design."""
    if not book or not _valid_draft(book) or spec.get("engineer_overrides"):
        return None
    if source is None:
        if (held.get("section") == "plaster_paint" and held.get("standard_wall_finish") is True
                and held.get("unit") == "m2" and held.get("unpriced") is True and held["quantity"] > 0):
            return _choice(book, "WALL_BKK", Decimal(str(held["quantity"])))
        if held.get("section") == "roof_covering" and _metal_sheet(held, spec) and held["quantity"] > 0:
            return _choice(book, "ROOF", Decimal(str(held["quantity"])))
        return None
    if (held.get("price_status") != "UNPRICED" or held.get("status") != "PRELIMINARY"
            or not held.get("quantity_evidence_id") or held.get("unit") != "each"
            or type(held.get("quantity")) not in (int, float) or not held["quantity"] > 0
            or any(held.get(k) != source.get(k) for k in (
                "quantity_evidence_id", "discipline", "kind", "section", "quantity", "unit", "quantity_trace"
            ))):
        return None
    fields = source.get("discipline"), source.get("section"), source.get("kind"), source.get("catalog_code")
    if fields == ("door_window", "doors", "door", "REQUIREMENT-WET-DOOR-D03") and _wet_door(held, source, spec):
        return _choice(book, "D03", Decimal(str(held["quantity"])))
    if fields == ("electrical", "connected_equipment", "air_conditioner", "ELEC-AC-UNIT"):
        if held["quantity"] == 1 and _ac_matches(held, source, spec, calc, 9000):
            return _choice(book, "AC9", Decimal(1))
    return None


def reference_for(
    book: dict[str, Any] | None, held: dict[str, Any], source: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Match exact rebar codes or preliminary plaster/paint work, never substitute equipment."""
    if not book or book.get("status") != "REFERENCE_ONLY":
        return None
    if book.get("edition") != _LEGACY and not _valid_draft(book):
        return None
    if book["edition"] != _LEGACY and "standard_wall_finish" in held:
        return None  # Only the source-checked draft path may compare actual wall measurements.
    if source is None and held.get("section") == "plaster_paint" and held.get("unit") == "m2":
        key = "WALL"
        expected_unit = "ตร.ม."
    elif source and source.get("kind") == "rebar" and held.get("unit") == source.get("unit") == "kg":
        code = str(source.get("catalog_code"))
        key = _STEEL.get(code, "")
        if code in _MORE_STEEL and book["edition"] == EDITION:
            key = _MORE_STEEL[code]
            if (source.get("quantity_evidence_id") != "boq.civil_v2.rebar.SD40." + key[2:]
                    or source.get("quantity") != held.get("quantity") or type(held.get("quantity")) not in (int, float)):
                return None
        if not key or str(source.get("quantity_evidence_id")) != str(held.get("quantity_evidence_id")):
            return None
        expected_unit = "กก."
    else:
        return None
    rate = book["rates"][key]
    source_key, material, labour, unit, limit = rate
    if unit != expected_unit or material is None or labour is None:
        return None
    quantity = Decimal(str(held["quantity"]))
    if not quantity.is_finite() or quantity <= 0:
        return None
    amount = (quantity * (Decimal(material) + Decimal(labour))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    origin = book["sources"][source_key]
    return {
        "edition": book["edition"], "status": "REFERENCE_ONLY", "source": origin["label"],
        "url": origin["url"], "key": key, "unit": unit, "material": float(material),
        "labour": float(labour), "amount": float(amount), "limit": limit,
    }


# Frozen reference from SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md §6.
_REGIONAL_HASH = "b4ad0530d0d73e4514cb15fea3dcdd8b5072335bca452a63360ac78568754c33"


@lru_cache(maxsize=1)
def _regional_document() -> dict[str, Any]:
    raw = _FILE.with_name("thai-preliminary-2026-q2.json").read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != _REGIONAL_HASH:
        raise ValueError("Regional reference differs from the frozen report")
    source = json.loads(raw)
    if not isinstance(source, dict):
        raise ValueError("Regional reference must be an object")
    if source["scope"] != "PRELIMINARY_DESIGN_ONLY_NOT_FOR_CONSTRUCTION":
        raise ValueError("Invalid regional reference scope")
    return source


# Addenda have their own identity. Never rewrite the 44-row Q2 report or old snapshots.
PRELIMINARY_BOOK_ID = UUID("6e60be98-307a-5d44-8b04-6612f72d7dc8")
PRELIMINARY_VERSION = "TH-2026-Q2+LP1C-WP405R2-v1"
THREE_PHASE_PANEL = "three_phase_load_center"


def _load_center() -> dict[str, Any]:
    # QO3-100EZ is a main-breaker enclosure. The selected protective device remains unverified.
    return {
        "brand": "Schneider Electric", "model": "QO3-100EZ24G/SN", "system": "3P 4W 400/230V 50Hz",
        "usable_ways": 24, "bus_rating_a": 100, "panel_layout": "three_phase_main_breaker_24_ways",
        "manufacturer_source": (
            "https://www.se.com/th/th/product/QO3-100EZ24G%252FSN/%E0%B8%95%E0%B9%82%E0%B8%AB%E0%B"
            "8%A5%E0%B8%94%E0%B9%80%E0%B8%8B%E0%B8%99%E0%B9%80%E0%B8%95%E0%B8%AD%E0%B8%A3%E0%B8%8A"
            "%E0%B8%99%E0%B8%94%E0%B9%80%E0%B8%A1%E0%B8%99%E0%B9%80%E0%B8%9A%E0%B8%A3%E0%B8%81%E0%"
            "B9%80%E0%B8%81%E0%B8%AD%E0%B8%A3-square-d-%E0%B8%A3%E0%B8%99-classic-100a-%E0%B8%95%E"
            "0%B8%94%E0%B8%95%E0%B8%87%E0%B9%81%E0%B8%9A%E0%B8%9A%E0%B8%A5%E0%B8%AD%E0%B8%A2-24-%E"
            "0%B8%A7%E0%B8%87%E0%B8%88%E0%B8%A3%E0%B8%A2%E0%B8%AD%E0%B8%A2/"
        ),
        "dimensions_mm": {"width": 381, "height": 605, "depth": 130},
        "source": "https://www.qualitech.co.th/wp-content/uploads/2023/09/retailer-price-list-schneider-2023_cp.pdf#page=37",
        "standard_ref": "EIT 2001-64 (draft clearance)", "edition": PRELIMINARY_VERSION,
        **{k: deepcopy(_regional_document()["lp1_panel_profiles"]["thai_standard_plugon"][k])
           for k in ("mounting_center_height_m", "max_main_height_m", "working_clearance_mm")},
    }


def preliminary_price_data() -> dict[str, Any]:
    """Authoritative seed and immutable replay contract for the non-payable price book."""
    factors, prices = _regional_rates()
    if len(factors) != 6 or len(prices) != 44:
        raise ValueError("Incomplete Q2 price reference")
    rates = deepcopy(prices)
    rates["SAN-PUMP-400"] = {
        "code": "SAN-PUMP-400", "unit": "set", "power_w": 400, "max_head_m": 24,
        "material_thb": 14006.30, "labor_thb": prices["SAN-PUMP-250"]["labor_thb"],
        "source": "Mitsubishi WP-405R2 · ราคาเสริมนอก Q2 ไม่รวม VAT · สมมติค่าแรงเท่า 250 W",
        "price_url": "https://intersupply1992.co.th/plumbing/pump/mitsubishi-m151-2169",
        "spec_url": "https://www.mitsubishi-kyw.co.th/sites/default/files/imported/2026-09/Catalog-HP-2026.pdf#page=6",
    }
    return {"id": str(PRELIMINARY_BOOK_ID), "version": PRELIMINARY_VERSION, "status": "PRELIMINARY",
            "sha256": _REGIONAL_HASH, "vat_basis": "VAT_EXCLUDED",
            "factors": {key: list(pair) for key, pair in factors.items()}, "rates": rates}


async def load_preliminary_book(
    db: Any, *, row_ids: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Read only the dedicated draft edition. Reject partial imports and silent rate/unit changes."""
    from sqlalchemy import text

    rows = (await db.execute(text("""
        SELECT b.version, b.is_active, e.code, e.unit, i.unit_price, i.currency, i.source_meta,
               e.id AS entry_id, i.id AS item_id, b.effective_from, b.effective_to, CURRENT_DATE AS priced_on
        FROM bim.price_books b LEFT JOIN bim.price_book_items i ON i.price_book_id=b.id
        LEFT JOIN bim.catalog_entries e ON e.id=i.catalog_entry_id WHERE b.id=:book_id
    """), {"book_id": PRELIMINARY_BOOK_ID})).mappings().all()
    if not rows:
        return None
    expected = preliminary_price_data()
    rates: dict[str, Any] = {}
    header = {key: val for key, val in expected.items() if key != "rates"}
    for row in rows:
        meta = row["source_meta"] or {}
        rate = meta.get("rate") or {}
        code = row["code"]
        if (row["is_active"] or row["version"] != PRELIMINARY_VERSION or row["currency"] != "THB"
                or code in rates or not rate or rate != expected["rates"].get(code)
                or row["unit"] != rate["unit"] or meta != {**header, "rate": rate}
                or row["unit_price"] != Decimal(str(rate["material_thb"])) + Decimal(str(rate["labor_thb"]))):
            raise ValueError(f"Invalid preliminary price book row: {code}")
        rates[code] = rate
    if rates.keys() != expected["rates"].keys():
        raise ValueError("Incomplete preliminary price book")
    if row_ids is not None:
        for row in rows:
            if row["effective_from"] <= row["priced_on"] and (
                    row["effective_to"] is None or row["effective_to"] >= row["priced_on"]):
                row_ids[row["code"]] = {
                    "catalog_entry_id": str(row["entry_id"]), "price_book_item_id": str(row["item_id"]),
                    "effective_from": row["effective_from"].isoformat(),
                    "effective_to": row["effective_to"].isoformat() if row["effective_to"] else None,
                }
    return {**header, "factors": meta["factors"], "rates": rates}


async def resolve_preliminary_book(
    db: Any, *, use_bundled: bool, row_ids: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Use the pinned regional file only when the separate DB book is absent.

    Invalid or incomplete database editions must fail validation. Never use
    this resolver for payable items or to verify a database import.
    """
    stored = await load_preliminary_book(db, row_ids=row_ids)
    if stored is not None:
        return stored, "database"
    if use_bundled:
        return preliminary_price_data(), "bundled"
    return None, "unavailable"


# Display text from the owner-supplied Q2 report, section 3. Matching uses codes and units.
_PRELIMINARY_LABELS = {
    "STR-CONC-240": ("คอนกรีตผสมเสร็จ 240 ksc (CPAC / TPI / อินทรี)", "ลบ.ม. (คิว)"),
    "STR-RB9-SR24": ("เหล็กเส้นกลม RB9 SR24 มอก. 20-2559 (4.99 กก./เส้น 10 ม.)", "กก."),
    "STR-DB12-SD40": ("เหล็กข้ออ้อย DB12 SD40 มอก. 24-2559 (8.88 กก./เส้น 10 ม.)", "กก."),
    "STR-DB16-SD40": ("เหล็กข้ออ้อย DB16 SD40 มอก. 24-2559 (15.78 กก./เส้น 10 ม.)", "กก."),
    "STR-DB20-SD40": ("เหล็กข้ออ้อย DB20 SD40 มอก. 24-2559 (24.66 กก./เส้น 10 ม.)", "กก."),
    "STR-DB25-SD40": ("เหล็กข้ออ้อย DB25 SD40 มอก. 24-2559 (38.53 กก./เส้น 10 ม.)", "กก."),
    "STR-FORMWORK": ("งานไม้แบบหล่อคอนกรีต (ไม้อัดดำ/ไม้ยาง + ค้ำยัน, หมุนเวียนใช้งาน)", "ตร.ม."),
    "STR-ROOF-C100": ("เหล็กรูปพรรณโครงหลังคา C100×50×20×2.3–3.2 มม. + ทาสีกันสนิม", "กก."),
    "ARCH-WALL-AAC-75": ("งานก่อผนัง อิฐมวลเบา Q-CON G2 หนา 7.5 ซม.", "ตร.ม."),
    "ARCH-WALL-AAC-100": ("งานก่อผนัง อิฐมวลเบา Q-CON G2 หนา 10 ซม.", "ตร.ม."),
    "ARCH-WALL-AAC-150": ("งานก่อผนัง อิฐมวลเบา Q-CON G2 หนา 15 ซม.", "ตร.ม."),
    "ARCH-PLAST-EXT": ("งานฉาบปูนเรียบ (เสือ/TPI) + ทาสี TOA 4Seasons ภายนอก (รองพื้น 1 + ทับหน้า 2)", "ตร.ม."),
    "ARCH-PLAST-INT": ("งานฉาบปูนเรียบ (เสือ/TPI) + ทาสี TOA 4Seasons ภายใน (รองพื้น 1 + ทับหน้า 2)", "ตร.ม."),
    "ARCH-ROOF-MS40": ("มุงหลังคา เมทัลชีท BlueScope/Aluzinc 0.40 มม. บุ PU โฟม 1\" (เฉพาะแผ่น+อุปกรณ์ยึด+ค่าแรงมุง ไม่รวมโครงเหล็ก)", "ตร.ม."),
    "ARCH-ROOF-CPAC": ("มุงหลังคา กระเบื้องคอนกรีต SCG ซีแพคโมเนีย (CPAC Monier) (10–11 แผ่น/ตร.ม., เฉพาะกระเบื้อง+ค่าแรงมุง ไม่รวมโครง)", "ตร.ม."),
    "ARCH-FASCIA-8": ("ไม้เชิงชาย SCG Smartwood 8\" (20 ซม.) หนา 16 มม. + ทาสีเก็บงาน", "ม."),
    "ARCH-SOFFIT-V3": ("ฝ้าชายคาระบายอากาศ SCG Smartboard ร่อง 3\" หนา 4 มม. + โครงคร่าว C-Line + ตาข่ายกันแมลง + สี", "ตร.ม."),
    "ARCH-CEIL-GYP9": ("ฝ้าเพดานฉาบเรียบ SCG ยิปซั่ม 9 มม. (ห้องทั่วไป / รุ่นกันชื้น MoistBloc ห้องน้ำ) + โครงคร่าว C-Line", "ตร.ม."),
    "ARCH-TILE-60": ("พื้นกระเบื้องแกรนิตโต้ 60×60 ซม. เกรดมาตรฐาน + ปูนกาว + ยาแนว", "ตร.ม."),
    "ARCH-DOOR-D01": ("ประตูหน้าบ้าน D01 (900×2,100 มม.) ไม้เนื้อแข็ง + วงกบ + มือจับ/กลอนสแตนเลส", "ชุด"),
    "ARCH-DOOR-D02": ("ประตูห้องนอน/ภายใน D02 (900×2,000 มม.) HDF + วงกบไม้สังเคราะห์ + ลูกบิด/บานพับ", "ชุด"),
    "ARCH-DOOR-D03": ("ประตูห้องน้ำ D03 (900×2,000 มม.) ไม้สังเคราะห์ WPC กันน้ำ 100% (ECO-DOOR/Leowood) + วงกบ WPC + ฮาร์ดแวร์ (Option: uPVC ~4,500 บ.)", "ชุด"),
    "ARCH-WIN-ALU": ("หน้าต่างอะลูมิเนียมอบดำ (หนา 1.2 มม.) + กระจกเขียวตัดแสง 6 มม. + มุ้งลวด (บานเลื่อน/บานกระทุ้ง)", "ตร.ม."),
    "ELEC-LP1-STD": ("ตู้ไฟ Schneider Square D Classic+ S9HCL114 (14 ช่อง, 100A Bus) + เมน RCBO 2P 50A/63A", "ชุด"),
    "ELEC-MCB-1P": ("เบรกเกอร์ลูกย่อย Schneider QOvs 1P (10A / 16A / 20A / 32A, 6kA–10kA)", "ตัว"),
    "ELEC-RCBO-QOVS": ("ลูกย่อยกันดูด Plug-on Schneider QOvs RCBO 1P+N (10A/16A/20A, 30mA, 6kA)", "ตัว"),
    "ELEC-RCBO-DIN": ("ลูกย่อยกันดูด DIN-Rail ABB DS201 / DSH201R (1P+N 6A/10A/16A 30mA 6kA)", "ตัว"),
    "ELEC-THW-25": ("สายไฟทองแดง THW 1×2.5 ตร.มม. (Yazaki / BCC, ม้วน 100 ม.)", "ม."),
    "ELEC-THW-40": ("สายไฟทองแดง THW 1×4 ตร.มม. (Yazaki / BCC, ม้วน 100 ม.)", "ม."),
    "ELEC-THW-10": ("สายเมน/กราวด์ THW 1×10 ตร.มม. (Yazaki / BCC)", "ม."),
    "ELEC-THW-16": ("สายเมน THW 1×16 ตร.มม. (Yazaki / BCC)", "ม."),
    "ELEC-LED-12W": ("โคมไฟดาวน์ไลท์ Philips LED Recessed 9W / 12W", "ดวง"),
    "HVAC-AC-09K": ("แอร์ Inverter 9,000 BTU · Daikin FTKQ09YV2S (9,200 BTU, 860 W, EER 10.70 / COP 3.13, SEER 19.12, เย็น 8/ร้อน 21 กก.) หรือ Mitsubishi MSY-KY09VF (9,212 BTU, 865 W, EER 10.65 / COP 3.12, SEER 18.15, เย็น 7.8/ร้อน 18.1 กก.)", "ชุด"),
    "HVAC-AC-12K": ("แอร์ Inverter 12,000 BTU · Daikin FTKQ12YV2S / Mitsubishi MSY-KY13VF (R32, เบอร์ 5)", "ชุด"),
    "HVAC-AC-18K": ("แอร์ Inverter 18,000 BTU · Daikin FTKQ18YV2S / Mitsubishi MSY-KY18VF (R32, เบอร์ 5)", "ชุด"),
    "SAN-PUMP-250": ("ปั๊มน้ำอัตโนมัติแรงดันคงที่ 250 W · Mitsubishi EP-255R2 หรือ Hitachi WM-P250XX2", "ชุด"),
    "SAN-PUMP-200": ("ปั๊มน้ำอัตโนมัติ 200 W · Mitsubishi EP-205R (เทียบ Hitachi WM-P200GX2 5,600–6,500 บ.)", "ชุด"),
    "SAN-TANK-1000": ("ถังเก็บน้ำบนดิน DOS 1,000 ลิตร (รุ่นประหยัด ICE / รุ่นแกรนิต Granito-Natura + ลูกลอย)", "ใบ"),
    "SAN-SEPT-1000": ("ถังบำบัดน้ำเสีย DOS HERO 1,000 ลิตร (สำหรับบ้าน 3–4 คน)", "ใบ"),
    "SAN-SEPT-1600": ("ถังบำบัดน้ำเสีย DOS HERO 1,600 ลิตร (สำหรับบ้าน 5–6 คน / บ้าน 2 ชั้น)", "ใบ"),
    "SAN-PVC-1": ("ท่อประปาน้ำดีแรงดัน PVC ฟ้า ท่อน้ำไทย 1\" Class 13.5 (ทางเลือก Class 8.5, ยาว 4 ม./เส้น)", "ม."),
    "SAN-PVC-2": ("ท่อน้ำทิ้ง PVC ฟ้า ท่อน้ำไทย 2\" Class 8.5 (ยาว 4 ม./เส้น)", "ม."),
    "SAN-PVC-4": ("ท่อโสโครก PVC ฟ้า ท่อน้ำไทย 4\" Class 8.5 (ยาว 4 ม./เส้น)", "ม."),
    "SAN-FIXT-SET": ("ชุดสุขภัณฑ์มาตรฐาน COTTO 1 ห้องน้ำ (ชักโครก 2 ชิ้น + อ่างล้างหน้า+ก๊อก + ฝักบัว+สายชำระ)", "ห้อง"),
    "SAN-PUMP-400": ("ปั๊มน้ำ Mitsubishi WP-405R2 400 W", "ชุด"),
}


def preliminary_catalog_items(
    book: dict[str, Any], region: str, code: str | None = None,
) -> list[dict[str, Any]]:
    """Apply each factor once. Preserve fractional satang until the unit total is rounded."""
    if book != preliminary_price_data() or region not in book["factors"]:
        raise ValueError("Invalid draft catalog or region")
    mf, lf = (Decimal(str(factor)) for factor in book["factors"][region])
    rows = []
    for key in [code] if code is not None else book["rates"]:
        rate = book["rates"][key]
        name, display_unit = _PRELIMINARY_LABELS[key]
        material = Decimal(str(rate["material_thb"])) * mf
        labor = Decimal(str(rate["labor_thb"])) * lf
        rows.append({
            "code": key, "name": name, "unit": rate["unit"], "display_unit": display_unit,
            "source": rate["source"], "material_thb": float(material), "labor_thb": float(labor),
            "total_thb": regional_cost_basis(key, 1, "", book)["totals"][region],
            "addendum": key not in _regional_rates()[1],
        })
    return rows


def preliminary_basis(region_code: str, panel_profile: str) -> dict[str, Any]:
    """Resolve only keys supplied by the client. Values and provenance stay server-side."""
    source = _regional_document()
    region = next((row for row in source["regional_profiles"] if row["region_code"] == region_code), None)
    panel = _load_center() if panel_profile == THREE_PHASE_PANEL else source["lp1_panel_profiles"].get(panel_profile)
    if panel_profile == din_panel.PROFILE:
        panel = din_panel.profile()
    if panel_profile == hip_panel.PROFILE:
        panel = hip_panel.envelope()["panel"]
    if not region or not panel:
        raise ValueError("Unknown preliminary design profile")
    return {
        **regional_snapshot(), "region": deepcopy(region), "panel_profile": panel_profile,
        "panel": deepcopy(panel),
        "spread_bearing_kpa": region.get("spread_footing_fallback_kpa") or region["default_soil_bearing_kpa"],
    }


def matches_saved_basis(selection: Any) -> bool:
    """Allow exact historical reports to reopen without offering the old label on new runs."""
    if not isinstance(selection, dict) or not isinstance(selection.get("region"), dict):
        return False
    region = selection["region"].get("region_code")
    profile = selection.get("panel_profile")
    if not isinstance(region, str) or not isinstance(profile, str):
        return False
    try:
        expected = preliminary_basis(region, profile)
    except ValueError:
        return False
    if expected == selection:
        return True
    if profile != THREE_PHASE_PANEL:
        return False
    expected["panel"].pop("manufacturer_source")
    expected["panel"]["panel_layout"] = "three_phase_main_lug_24_ways"
    return expected == selection


@lru_cache(maxsize=1)
def _regional_rates():
    source = _regional_document()
    factors = {p["region_code"]: (p["material_factor"], p["labor_factor"])
               for p in source["regional_profiles"]}
    prices = {r["code"]: r for r in source["midrange_unit_prices_bkk_2026q2_ex_vat"]}
    return factors, prices


def regional_snapshot() -> dict[str, str]:
    """Pin the cost scenario only for new runs, independently of payable prices."""
    _regional_rates()
    return {"sha256": _REGIONAL_HASH, "edition": "TH-2026-Q2", "status": "REFERENCE_ONLY"}


def regional_factors() -> dict[str, tuple[float, float]]:
    return dict(_regional_rates()[0])


def _electrical_alternative(held, source, spec, calc, *, public_pump=False):
    import re

    if (not source or held.get("discipline") != "electrical" or held.get("unit") != "each"
            or held.get("quantity") != 1 or held.get("status") != "PRELIMINARY"
            or held.get("price_status") != "UNPRICED" or not held.get("quantity_evidence_id")
            or held.get("model") or source.get("model") or any(
                held.get(k) != source.get(k) for k in (
                    "kind", "discipline", "section", "quantity", "unit", "quantity_evidence_id",
                    "quantity_source_refs", "quantity_trace", "required_protection", "required_rating",
                ))):
        return None
    refs = source.get("quantity_source_refs")
    if not isinstance(refs, list) or not refs:
        return None
    fields = []
    ids = set()
    for ref in refs:
        if not isinstance(ref, dict) or ref.get("source_table") != "bim.calc_results":
            return None
        match = re.fullmatch(r"electrical\.circuits\[(C-\d+)\]\.(\w+)", str(ref.get("source_field")))
        if not match:
            return None
        ids.add(match[1])
        fields.append(match[2])
    matches = [c for c in (calc.get("electrical") or {}).get("circuits", []) if c.get("circuit_id") in ids]
    if len(ids) != 1 or len(matches) != 1:
        return None
    c = matches[0]
    if c.get("model"):
        return None
    code = source.get("catalog_code")
    if (source.get("kind") == "air_conditioner" and source.get("section") == "connected_equipment"
            and code == "ELEC-AC-UNIT" and fields == ["quantity"] and c.get("type") == "air_conditioner"
            and type(c.get("quantity")) in (int, float) and c["quantity"] == 1):
        rating = source.get("required_rating")
        btu = rating.get("btu") if isinstance(rating, dict) else None
        if type(btu) not in (int, float) or btu not in (9000, 12000, 18000):
            return None
        room_ids = c.get("room_ids")
        if (not isinstance(room_ids, list) or len(room_ids) != 1 or not isinstance(room_ids[0], str)
                or not room_ids[0] or source.get("quantity_trace") != {room_ids[0]: 1}
                or not _ac_matches(held, source, spec, calc, btu)):
            return None
        rooms = [r for r in calc["hvac"]["ac_rooms"] if r.get("room_id") == room_ids[0]]
        watts = c.get("power_w")
        if (type(watts) not in (int, float) or not 0 < watts < float("inf")
                or (rooms[0].get("circuit_load") or {}).get("power_w") != watts
                or (rooms[0].get("power") or {}).get("power_w") != watts):
            return None
        return (f"HVAC-AC-{int(btu // 1000):02d}K",
                f"เทียบชุด {btu:,.0f} BTU รวมติดตั้งตามขอบเขตอ้างอิง")
    if (source.get("kind") == "pump" and source.get("section") == "connected_equipment"
            and code == "ELEC-WATER-PUMP" and fields == ["quantity"]
            and c.get("type") == "pump" and c.get("quantity") == 1
            and type(c.get("quantity")) in (int, float)):
        watts = c.get("power_w")
        sanitary = calc.get("sanitary") or {}
        head = (sanitary.get("pump_basis") or {}).get("head_m")
        if (type(watts) not in (int, float) or not 0 < watts <= 400
                or sanitary.get("pump_power_w") != watts or source.get("required_rating") != {"power_w": watts}):
            return None
        if public_pump:
            # Handbook delivery heights are not duty curves. Never pass these to regional_cost_basis.
            flow = sanitary["pump_basis"].get("calculation_peak_flow_lpm") if head is not None else None
            if (type(head) not in (int, float) or not 0 < head <= 24
                    or type(flow) not in (int, float) or not 0 < flow < float("inf")):
                return None
            return ("C2066" if watts <= 300 and head <= 22 else "C2067", "เทียบกำลัง รอตรวจกราฟน้ำ")
        if not spec.get("preliminary_price_book"):
            if watts == 208.7:
                return "SAN-PUMP-250", "แบบ 208.7 W เทียบ 250 W เท่านั้น ต้องทวนกราฟ H-Q และโหลด"
            return None
        if type(head) not in (int, float) or not 0 < head <= 24:
            return None
        for rating in (200, 250, 400):
            if watts <= rating and head <= (24 if rating == 400 else 20):
                if rating == 400 and spec.get("hip_pump_review_version") == 1:
                    # WP-405R2 publishes 54.21 L/min at 14 m. Its 24 m maximum is not a duty curve.
                    # https://www.mitsubishi-kyw.co.th/Product/For-Home/Water-Pump/Automatic/929.aspx?NodeID=929&ProductType=5
                    flow = sanitary["pump_basis"].get("calculation_peak_flow_lpm")
                    if head != 14 or type(flow) not in (int, float) or not 0 < flow <= 54.21:
                        return None
                    return "SAN-PUMP-400", "เทียบเฉพาะข้อมูล WP-405R2 ที่ 14 ม. 54.21 ลิตร/นาที รอตรวจกราฟและโหลด"
                return f"SAN-PUMP-{rating}", f"แบบ {watts:g} W เฮด {head:g} ม. ต้องทวนกราฟ H-Q และโหลด"
        return None
    if (source.get("kind") != "branch_breaker" or source.get("section") != "branch_protection"
            or sorted(fields) != ["breaker_a", "ic_ka", "rcd_type"]):
        return None
    amps = c.get("breaker_a")
    protection = source.get("required_protection")
    if (amps not in (6, 10, 16) or code != f"REQUIREMENT-{c['circuit_id']}-1P-{amps:g}A"
            or c.get("breaker_type", None if spec.get("preliminary_basis") else "RCBO") != "RCBO"
            or type(c.get("poles")) is not int
            or c.get("poles") != 1 or c.get("ic_ka") != 6 or c.get("rcd_type") != "RCBO 30mA"
            or c.get("requires_rcd") is not True or not isinstance(protection, dict)
            or type(protection.get("poles")) is not int or protection.get("requires_rcd") is not True
            or protection != {"type": "RCBO 30mA", "ic_ka": 6, "poles": 1,
                              "rating_a": amps, "requires_rcd": True}):
        return None
    basis = spec.get("preliminary_basis")
    if basis is not None:
        if not isinstance(basis, dict) or basis.get("sha256") != _REGIONAL_HASH:
            return None
        if basis.get("panel_profile") == hip_panel.PROFILE:
            return "ELEC-RCBO-DIN", "LP-1 DIN 72M ร่าง 1P+N เฉพาะลูกย่อย รอทวนรุ่นตู้และอุปกรณ์"
        if basis.get("panel_profile") == "thai_standard_plugon" or (
                # A Run from before the breaker prices left every branch of the load center open. It keeps that budget.
                basis.get("panel_profile") == THREE_PHASE_PANEL and "breaker_price_reference" in spec):
            # The plug-on family starts at 10 A. A 6 A branch in such a panel has no product to price.
            if amps not in (10, 16):
                return None
            return "ELEC-RCBO-QOVS", "ตู้ปลั๊กออน เทียบ 1 ขั้วกับ 1P+N รอตรวจรุ่นและขนาดช่อง"
        if basis.get("panel_profile") == din_panel.PROFILE:
            if basis.get("panel") != din_panel.profile():
                return None
            return "ELEC-RCBO-DIN", "LP-1 DIN 36M ร่าง 1P+N เฉพาะลูกย่อย รอทวนรุ่นตู้และอุปกรณ์"
        if basis.get("panel_profile") != "full_rcbo_din_rail":
            return None
    return "ELEC-RCBO-DIN", "Profile B เทียบ 1 ขั้วกับ 1P+N ต้องทวนตู้ก่อนเลือกใช้"


def _civil_reference_match(held, source):
    """Compare only the same Civil V2 members already verified against the frozen takeoff."""
    from app.services.calculators.preliminary_boq import GRADE_BEAM_FORMWORK_CODE
    from app.services.calculators.quantity_evidence import _CIVIL_V2_CONCRETE_SECTIONS

    members = source.get("quantity_source_ids")
    if (not isinstance(members, list) or not members or members != held.get("source_ids")
            or any(not isinstance(k, str) or not k.strip() for k in members) or len(set(members)) != len(members)
            or any(held.get(k) != source.get(k) for k in (
                "catalog_code", "discipline", "section", "kind", "unit", "quantity", "quantity_evidence_id"))
            or source.get("discipline") != "civil"):
        return False
    key = source.get("quantity_evidence_id")
    if key == "boq.civil_v2.formwork.grade_beam":
        return (source.get("kind") == "formwork" and source.get("catalog_code") == GRADE_BEAM_FORMWORK_CODE
                and source.get("section") == "grade_beam_formwork" and source.get("unit") == "m2")
    return (source.get("kind") == "concrete" and source.get("unit") == "m3"
            and source.get("catalog_code") == "CIV-STRUCTURAL-CONCRETE-240-CYLINDER"
            and any(key == f"boq.civil_v2.concrete.{category}" and source.get("section") == section
                    for category, (section, _) in _CIVIL_V2_CONCRETE_SECTIONS.items()))


def _muji_ceiling_reference(held, source, spec):
    if (not source or source.get("catalog_code") not in ("ARCH-CEIL-GYP9", "ARCH-SOFFIT-V3")
            or source.get("discipline") != "architecture" or source.get("section") != "ceiling_finish"
            or source.get("kind") != "ceiling_finish" or source.get("unit") != "m2"
            or any(held.get(k) != source.get(k) for k in (
                "quantity_evidence_id", "kind", "discipline", "section", "unit", "quantity"))
            or held.get("catalog_code", source["catalog_code"]) != source["catalog_code"]):
        return False
    ids = source.get("quantity_source_ids")
    if (not isinstance(ids, list) or len(ids) != 1 or not ids[0] or ids != held.get("source_ids")
            or source.get("quantity_evidence_id") != f"boq.ceiling.{ids[0]}"):
        return False
    finishes = (spec.get("architecture") or {}).get("ceiling_finishes") or []
    matches = [r for r in finishes if isinstance(r, dict) and r.get("finish_id") == ids[0]]
    return len(matches) == 1 and matches[0].get("material_ref") == source["catalog_code"]


def regional_reference(held, source, spec, calc, comparison):
    """Separate what-if costs. Reuse the current source checks before selecting a rate."""
    marker = spec.get("regional_cost_reference")
    if not marker or marker != regional_snapshot() or spec.get("engineer_overrides"):
        return None
    if "preliminary_basis" in spec and not matches_saved_basis(spec["preliminary_basis"]):
        return None
    quantity = held.get("quantity")
    if type(quantity) not in (int, float) or not Decimal(str(quantity)).is_finite() or quantity <= 0:
        return None
    if held.get("unpriced") is not True or held.get("unit_price_thb") is not None:
        return None
    key = (comparison or {}).get("key")
    book = spec.get("preliminary_price_book")
    bound = (book and source and source.get("quantity_evidence_id")
             and source["quantity_evidence_id"] == held.get("quantity_evidence_id")
             and source.get("quantity") == quantity and source.get("unit") == held.get("unit")
             and source.get("section") == held.get("section"))
    civil_bound = bound
    muji = spec.get("muji_quantity_review_version") == 1
    if muji or spec.get("hip_quantity_review_version") == 1:
        civil_bound = bool(source and _civil_reference_match(held, source))
    if (muji or spec.get("hip_ceiling_review_version") == 1) and source and source.get("kind") == "ceiling_finish":
        if not _muji_ceiling_reference(held, source, spec):
            return None
        code, note = source["catalog_code"], "รหัสฝ้าและพื้นที่สุทธิตรงกับรายการวัสดุรายห้อง รอยืนยันราคาโครงการ"
    elif (bound and source.get("catalog_code") in book["rates"]
            and not any(held.get(k) is not None and held[k] != source.get(k)
                        for k in ("catalog_code", "kind", "discipline"))
            and not any(item.get(k) for item in (held, source)
                        for k in ("required_rating", "required_protection", "model"))):
        code, note = source["catalog_code"], "ตรงรหัสและหน่วยในบัญชีร่าง"
    elif (civil_bound and source.get("kind") == "concrete"
          and source.get("catalog_code") == "CIV-STRUCTURAL-CONCRETE-240-CYLINDER"
          and source["quantity_evidence_id"].startswith("boq.civil_v2.concrete.")):
        code, note = "STR-CONC-240", "คอนกรีต 240 ksc ตามปริมาตรสุทธิ ไม่รวมปั๊ม"
    elif (civil_bound and source.get("kind") == "formwork"
          and source["quantity_evidence_id"] == "boq.civil_v2.formwork.grade_beam"):
        code, note = "STR-FORMWORK", "แบบหล่อคานคอดินตามพื้นที่วัด"
    elif (bound and source.get("section") == "ceiling_finish"
          and source.get("catalog_code") in ("CLG-KNAUF-CONCEALED-STD-9", "CLG-KNAUF-CONCEALED-MOIST-9")):
        code, note = "ARCH-CEIL-GYP9", "เทียบยิปซั่มฉาบเรียบ 9 มม. ต้องทวนรุ่นและโครงคร่าว"
    elif key == "WALL_BKK" and held.get("standard_wall_finish") is True:
        code = {"Exterior side": "ARCH-PLAST-EXT", "Room side": "ARCH-PLAST-INT"}.get(held.get("wall_face"))
        if not code:
            return None
        note = "ฉาบและทาสีตามพื้นที่สุทธิ"
    elif key in ("DB12", "DB16", "DB20", "DB25", "RB9"):
        grade = "SR24" if key == "RB9" else "SD40"
        if (not source or source.get("quantity_evidence_id") != f"boq.civil_v2.rebar.{grade}.{key[2:]}"
                or source.get("quantity") != quantity):
            return None
        code, note = f"STR-{key}-{grade}", "น้ำหนักสุทธิ ไม่บวกเศษ"
    elif key in ("ROOF", "D03"):
        if key == "ROOF" and (held.get("section") != "roof_covering" or not _metal_sheet(held, spec)):
            return None
        if key == "D03" and (not source or source.get("catalog_code") != "REQUIREMENT-WET-DOOR-D03"
                             or not _wet_door(held, source, spec)):
            return None
        code, note = {
            "ROOF": ("ARCH-ROOF-MS40", "แผ่น PU 0.40 มม. พร้อมมุง ไม่รวมโครง"),
            "D03": ("ARCH-DOOR-D03", "เทียบบาน WPC พร้อมวงกบและอุปกรณ์ 1 ชุดต่อบาน"),
        }[key]
    else:
        match = _electrical_alternative(held, source, spec, calc)
        if not match:
            return None
        code, note = match
    rate = (book["rates"] if book else _regional_rates()[1])[code]
    if held.get("unit") not in (rate["unit"], {"set": "each", "ea": "each"}.get(rate["unit"], rate["unit"])):
        return None
    return regional_cost_basis(code, quantity, note, book)


def regional_cost_basis(
    code: str, quantity: float, note: str, book: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Use the pinned unit rates and rounding for both the estimate and workbook cache."""
    if book is not None:
        if book != preliminary_price_data():
            raise ValueError("Draft prices differ from the frozen preliminary edition")
        factors, rates = book["factors"], book["rates"]
    else:
        factors, rates = _regional_rates()
    if (code not in rates or type(quantity) not in (int, float)
            or not Decimal(str(quantity)).is_finite() or quantity <= 0):
        raise ValueError("Regional price requires a known code and positive quantity")
    rate = rates[code]
    mat, labour = Decimal(str(rate["material_thb"])), Decimal(str(rate["labor_thb"]))
    totals = {}
    for region, (mf, lf) in factors.items():
        amount = Decimal(str(quantity)) * (mat * Decimal(str(mf)) + labour * Decimal(str(lf)))
        totals[region] = float(amount.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))
    return {"code": code, "status": "PRELIMINARY" if book else "REFERENCE_ONLY", "note": note, "source": rate["source"],
            "unit": rate["unit"], "material": float(mat), "labour": float(labour), "totals": totals}


def review_supplement(held, source, spec, calc, comparison):
    """Read-only comparisons for the review screen, outside the frozen workbook."""
    from app.services.calculators.preliminary_boq import WALL_HEAD_PRICE_CODE

    if (not source or spec.get("regional_cost_reference") != regional_snapshot()
            or spec.get("engineer_overrides") or held.get("unpriced") is not True
            or held.get("unit_price_thb") is not None or not held.get("quantity_evidence_id")
            or any(held.get(k) != source.get(k) for k in ("quantity_evidence_id", "quantity", "unit", "section"))):
        return None
    if source.get("catalog_code") != WALL_HEAD_PRICE_CODE:
        if "preliminary_price_book" in spec:
            return None
        # Use the explicitly marked regional edition only. Keep its original
        # selection and run all equipment, protection and source checks again.
        preview = dict(spec, preliminary_price_book=preliminary_price_data())
        ref = regional_reference(held, source, preview, calc, comparison)
        if ref:
            return {**ref, "status": "REFERENCE_ONLY", "edition": PRELIMINARY_VERSION}
        return None

    ids = source.get("quantity_source_ids")
    qty = held.get("quantity")
    if (held.get("catalog_code") != WALL_HEAD_PRICE_CODE or held.get("status") != "PRELIMINARY"
            or held.get("price_status") != "UNPRICED" or held.get("unit") != "m"
            or source.get("kind") != "wall_head_joint" or source.get("section") != "wall_head_joint"
            or source.get("discipline") != "architecture" or source.get("quantity_source_status") != "derived_preliminary"
            or not isinstance(ids, list) or len(ids) != 1 or not ids[0] or held.get("source_ids") != ids
            or held["quantity_evidence_id"] != f"boq.wall_head_joint.{ids[0]}"
            or type(qty) not in (float, int) or not Decimal(str(qty)).is_finite() or qty <= 0):
        return None

    # Pinned geometry_type_catalog_seed_v1.wall_head_joints preliminary_rate.
    # A local comparable has no regional factors or selected product.
    material, labour = Decimal("486.80"), Decimal("110.00")
    amount = (Decimal(str(qty)) * (material + labour)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    return {
        "code": WALL_HEAD_PRICE_CODE, "status": "REFERENCE_ONLY", "edition": "2024-09-19",
        "material": float(material), "labour": float(labour), "amount": float(amount), "unit": "m",
        "source": "ปร.4 กรมพัฒนาพลังงานทดแทนและอนุรักษ์พลังงาน ข้อ 3.3–3.4 · ปทุมธานี",
        "note": "เทียบยาแนวสองด้านก่อน Factor F ไม่ยืนยันผลิตภัณฑ์ร่อง 50 มม. ไม่รวมตัวยึดหรืองานกันไฟ",
    }
