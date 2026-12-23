"""Real sanitary products: one checked file, the catalogue rows made from it and the choice of a new Run.

A product is not a price line. The BOQ keeps its category codes (SAN-FIXTURE-*) and its approved price book. A
product carries only a dated reference price. Every size names its source page, or says that it is assumed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

SCHEMA = "scaffold.sanitary_products/1"
ENTRY_KIND = "sanitary_product"
FILE = Path(__file__).resolve().parents[1] / "assets/sanitary/products_v1.json"
# Brief fields that choose a product, by fixture kind. Kinds without a checked product have no field.
CHOICE_FIELDS = {
    "water_closet": "catalog.water_closet_model",
    "lavatory": "catalog.lavatory_model",
    "floor_drain": "catalog.floor_drain_model",
}
# The owner may ask a new Run for a hot-water study. It compares arrangements and selects none.
HOT_WATER_FIELD = "catalog.hot_water_study"
HOT_WATER_CHOICES = [("compare", "เปรียบเทียบทุกแบบ"), ("point_of_use", "เครื่องทำน้ำอุ่นเฉพาะฝักบัว"),
                     ("multipoint", "เครื่องทำน้ำร้อนแยกห้อง ใช้ก๊อกผสม"), ("central", "ถังน้ำร้อนรวม ใช้ก๊อกผสม")]
_ROW_FIELDS = ("kind", "name", "manufacturer", "model", "unit", "discipline", "is_active")


def digest(data: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


@lru_cache(maxsize=1)
def _book() -> dict[str, Any]:
    book: dict[str, Any] = json.loads(FILE.read_text(encoding="utf-8"))
    if book.get("schema") != SCHEMA:
        raise ValueError("Unknown sanitary product file")
    codes = [p["code"] for p in book["products"]]
    if len(set(codes)) != len(codes) or any(code.startswith("SAN-FIXTURE") for code in codes):
        raise ValueError("Sanitary product codes repeat or use a price category code")
    for product in book["products"]:
        for name, cell in product["values"].items():
            # Each published value needs a page. An assumed value needs to say so.
            known = cell["source"] in book["sources"]
            if known != (cell["status"] == "PUBLISHED") or (not known and cell["status"] != "ASSUMED"):
                raise ValueError(f"{product['code']} {name} has no valid source")
        if product["reference_price"] and product["reference_price"]["source"] not in book["sources"]:
            raise ValueError(f"{product['code']} price has no source")
    return book


def catalogue_rows() -> list[dict[str, Any]]:
    """Rows for bim.catalog_entries. Each row is self-contained, with only the sources that it uses."""
    book = _book()
    rows = []
    for product in book["products"]:
        used = {c["source"] for c in product["values"].values()} | {(product["reference_price"] or {}).get("source")}
        data = {
            "schema": SCHEMA, "edition": book["edition"], "category": product["category"], "selectable": product["selectable"],
            "values": deepcopy(product["values"]), "conflicts": list(product["conflicts"]), "gaps": list(product["gaps"]),
            "reference_price": deepcopy(product["reference_price"]),
            "sources": {key: deepcopy(book["sources"][key]) for key in sorted(k for k in used if k)},
        }
        rows.append({
            "code": product["code"], "kind": ENTRY_KIND, "name": product["name"], "manufacturer": product["manufacturer"],
            "model": product["model"], "unit": "each", "discipline": "sanitary", "is_active": True,
            "data": {**data, "sha256": digest(data)},
        })
    return rows


def import_plan(existing: Iterable[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Compare the file with the stored rows. Never plan over a row that this file did not write or that was edited."""
    stored = {row["code"]: row for row in existing}
    plan: dict[str, list[dict[str, Any]]] = {"add": [], "change": [], "conflict": [], "same": []}
    for row in catalogue_rows():
        old = stored.get(row["code"])
        if old is None:
            plan["add"].append(row)
            continue
        data = dict(old["data"] or {})
        claimed = data.pop("sha256", None)
        if old["kind"] != ENTRY_KIND or data.get("schema") != SCHEMA:
            plan["conflict"].append({"code": row["code"], "reason": "the code belongs to another kind of row"})
        elif old.get("is_active") is False:
            plan["conflict"].append({"code": row["code"], "reason": "the stored row was disabled"})
        elif claimed != digest(data):
            plan["conflict"].append({"code": row["code"], "reason": "the stored values were edited by hand"})
        elif claimed == row["data"]["sha256"] and all(old.get(k) == row[k] for k in _ROW_FIELDS):
            plan["same"].append({"code": row["code"]})
        else:
            fields = [k for k in _ROW_FIELDS if old.get(k) != row[k]] + sorted(
                k for k in row["data"] if k != "sha256" and data.get(k) != row["data"][k])
            plan["change"].append({**row, "changed_fields": fields})
    return plan


def product_row(code: str) -> dict[str, Any] | None:
    return next((row for row in catalogue_rows() if row["code"] == code), None)


def choices(kind: str) -> list[tuple[str, str]]:
    """Code and short label only. The form loads the rest of a product when it is chosen."""
    result = []
    for product in _book()["products"]:
        if product["category"] == kind and product["selectable"]:
            size = "×".join(f"{product['values'][k]['value']:g}" for k in ("width_mm", "depth_mm", "height_mm")
                            if k in product["values"])
            result.append((product["code"], f"{product['manufacturer']} {product['model']} · {size} มม."))
    return result


def selected_codes(configuration: Mapping[str, Any] | None) -> dict[str, str]:
    """Product codes that the owner chose in the Brief of this Spec."""
    fields = (configuration or {}).get("fields") or {}
    chosen = {kind: (fields.get(path) or {}).get("value") for kind, path in CHOICE_FIELDS.items()}
    result = {kind: code for kind, code in chosen.items() if code is not None}
    for kind, code in result.items():
        if code not in {option for option, _ in choices(kind)}:
            raise ValueError(f"NEEDS_CATALOG_SOURCE: {code} is not a checked product for {kind}")
    return result


def hot_water_choice(configuration: Mapping[str, Any] | None) -> str | None:
    value = (((configuration or {}).get("fields") or {}).get(HOT_WATER_FIELD) or {}).get("value")
    if value is not None and value not in {option for option, _ in HOT_WATER_CHOICES}:
        raise ValueError(f"Unknown hot-water study {value}")
    return value


def freeze_products(chosen: Mapping[str, str], stored: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Copy each chosen product into the Run. A stored row must be the checked edition."""
    from app.services.sanitary_fixture_profile import FIXTURE_REFERENCES

    rows = {row["code"]: row for row in stored}
    frozen = {}
    for kind, code in chosen.items():
        checked = product_row(code)
        if checked is None or checked["data"]["category"] != kind:
            raise ValueError(f"NEEDS_CATALOG_SOURCE: {code} is not in the checked product file")
        found = rows.get(code)
        if found is not None and (found["kind"] != ENTRY_KIND or found.get("is_active") is False
                                  or (found["data"] or {}) != checked["data"]):
            raise ValueError(f"NEEDS_CATALOG_SOURCE: the catalogue row {code} differs from the checked product file")
        priced = (FIXTURE_REFERENCES.get(kind) or {}).get("model")
        frozen[kind] = {
            "code": code, "manufacturer": checked["manufacturer"], "model": checked["model"], "data": checked["data"],
            "origin": "bim.catalog_entries" if found is not None else "bundled_file",
            "status": "OWNER_SELECTED_NOT_APPROVED_FOR_PURCHASE",
            # The approved price book prices the category, with its own reference model.
            "boq_price_is_for_this_model": priced == checked["model"],
        }
    return frozen


def product_envelope(kind: str, product: Mapping[str, Any]) -> dict[str, Any]:
    """Plan reservation for a chosen product. It adds no connection point that the maker did not publish."""
    from app.services.sanitary_fixture_profile import PRELIMINARY_ENVELOPES

    values = product["data"]["values"]
    body = {"model": product["model"], "code": product["code"], "drawing": next(iter(product["data"]["sources"].values()))["url"]}
    for key in ("width_mm", "depth_mm", "height_mm", "rear_mm", "soil_from_finished_wall_mm"):
        if key in values:
            body[key] = values[key]["value"]
    body.setdefault("rear_mm", 0)
    width, depth = PRELIMINARY_ENVELOPES[kind]
    return {"profile_id": f"SCAFFOLD-SAN-RESERVATION/2/{product['model']}",
            "width_mm": max(width, float(body["width_mm"])),
            "depth_mm": max(depth, float(body["depth_mm"]) + float(body["rear_mm"])),
            "product": body, "status": "derived_preliminary"}


def price_notes(products: Mapping[str, Mapping[str, Any]]) -> list[str]:
    return [f"ราคาใน BOQ ของ {kind} เป็นราคาอ้างอิงหมวด ไม่ใช่ราคาของรุ่น {row['model']} ที่เลือก"
            for kind, row in sorted(products.items()) if not row["boq_price_is_for_this_model"]]
