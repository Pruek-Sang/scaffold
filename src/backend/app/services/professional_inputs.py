"""Values that only the owner, a surveyor or an engineer can give, with their unit, source and place.

The record belongs to one Spec version, so an older Run keeps the values it was made with. A recorded value is a
received value. It is never an approval, and it changes no load, beam, column, level or price by itself. Only the
wet-room group (P04) reaches a drawing today. The other groups say so in `used_by`.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

SCHEMA = "scaffold.professional_inputs/1"
SPEC_KEY = "professional_inputs"
FILE = Path(__file__).resolve().parents[1] / "assets/professional_inputs/groups_v1.json"
BASES = {"DESIGN": "ค่าออกแบบ", "MEASURED": "ค่าวัดจริง", "PRODUCT": "ค่าจากผู้ผลิต", "ASSUMPTION": "สมมติฐาน"}
SOURCE_FIELDS = ("document", "page", "revision", "issued_by", "issued_on")
MAX_RECORDS = 400
MAX_TEXT = 300


class InputError(ValueError):
    """One refused entry, with the place where the form shows the reason."""

    def __init__(self, message: str, path: str) -> None:
        super().__init__(message)
        self.detail = {"code": "PROFESSIONAL_INPUT_INVALID", "message": message, "field_path": path}


@lru_cache(maxsize=1)
def _groups() -> dict[str, dict[str, Any]]:
    book = json.loads(FILE.read_text(encoding="utf-8"))
    if book.get("schema") != SCHEMA:
        raise ValueError("Unknown professional input file")
    groups = {row["code"]: row for row in book["groups"]}
    if len(groups) != len(book["groups"]):
        raise ValueError("A professional input code repeats")
    return groups


def _text(value: Any, path: str, *, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        raise InputError(f"ข้อความต้องไม่เกิน {MAX_TEXT} ตัวอักษร", path)
    text: str = value.strip()
    if required and not text:
        raise InputError("ต้องกรอกช่องนี้", path)
    return text


def _value(field: Mapping[str, Any], raw: Any, path: str) -> dict[str, Any] | None:
    """Check one value against its own field. The unit is part of the answer, so a wrong unit is refused."""
    if not isinstance(raw, Mapping) or set(raw) - {"value", "unit"}:
        raise InputError("ค่าต้องมีเฉพาะ value และ unit", path)
    value, unit = raw.get("value"), raw.get("unit")
    if value is None or value == "":
        return None
    label = field["label"]
    if "unit" in field:
        if unit != field["unit"]:
            raise InputError(f"{label} ต้องใช้หน่วย {field['unit']}", path)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise InputError(f"{label} ต้องเป็นตัวเลข", path)
        if not field["low"] <= value <= field["high"]:
            raise InputError(f"{label} ต้องอยู่ระหว่าง {field['low']:g} ถึง {field['high']:g} {field['unit']}", path)
        return {"value": value, "unit": unit}
    if unit:
        raise InputError(f"{label} ไม่มีหน่วย", path)
    if "choices" in field and value not in field["choices"]:
        raise InputError(f"{label} ต้องเลือกจากรายการ", path)
    text = _text(value, path)
    return {"value": text} if text else None


def _target(group: Mapping[str, Any], raw: Any, path: str) -> dict[str, Any]:
    raw = raw if isinstance(raw, Mapping) else {}
    if group["scope"] == "project":
        return {}
    floor = raw.get("floor_number")
    if group["scope"] == "room":
        if type(floor) is not int or not 1 <= floor <= 20:
            raise InputError("ต้องเลือกห้องและชั้น", path + ".target")
        return {"floor_number": floor, "room_code": _text(raw.get("room_code"), path + ".target", required=True)}
    return {"mark": _text(raw.get("mark"), path + ".target", required=True)}


def checked(raw: Any) -> dict[str, Any]:
    """Return the normalized register, or refuse it. A value without a dated source is refused."""
    if not isinstance(raw, Mapping) or raw.get("schema", SCHEMA) != SCHEMA or not isinstance(raw.get("records"), list):
        raise InputError("รูปแบบข้อมูลไม่ถูกต้อง", SPEC_KEY)
    if len(raw["records"]) > MAX_RECORDS:
        raise InputError(f"บันทึกได้ไม่เกิน {MAX_RECORDS} รายการ", SPEC_KEY)
    records: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for index, row in enumerate(raw["records"]):
        path = f"{SPEC_KEY}.records.{index}"
        group = _groups().get(str(row.get("code"))) if isinstance(row, Mapping) else None
        if group is None:
            raise InputError("ไม่รู้จักรหัสข้อมูล", path + ".code")
        target = _target(group, row.get("target"), path)
        identity = (group["code"], *target.values())
        if identity in seen:
            raise InputError(f"{group['code']} ตำแหน่งนี้กรอกซ้ำ", path + ".target")
        seen.add(identity)
        skipped = _text(row.get("not_applicable"), path + ".not_applicable")
        fields = {f["key"]: f for f in group["fields"]}
        values = row.get("values") or {}
        if not isinstance(values, Mapping) or set(values) - fields.keys():
            raise InputError("มีช่องที่ไม่รู้จัก", path + ".values")
        kept = {key: found for key in fields if key in values
                and (found := _value(fields[key], values[key], f"{path}.values.{key}")) is not None}
        if bool(skipped) == bool(kept):
            raise InputError("กรอกค่าอย่างน้อยหนึ่งช่อง หรือระบุเหตุผลที่ไม่ใช้ อย่างใดอย่างหนึ่ง", path)
        given = row.get("source")
        source: Mapping[str, Any] = given if isinstance(given, Mapping) else {}
        entry = {name: _text(source.get(name), f"{path}.source.{name}", required=name in ("document", "issued_by", "issued_on"))
                 for name in SOURCE_FIELDS}
        try:
            date.fromisoformat(entry["issued_on"])
        except ValueError as error:
            raise InputError("วันที่ต้องเป็นปี ค.ศ.-เดือน-วัน", path + ".source.issued_on") from error
        entry["basis"] = str(source.get("basis"))
        if entry["basis"] not in BASES:
            raise InputError("ต้องเลือกที่มาของค่า", path + ".source.basis")
        if group["code"] == "P04":
            _check_layers(kept, path)
        records.append({"code": group["code"], "target": target, "source": entry,
                        **({"not_applicable": skipped} if skipped else {"values": kept})})
    return {"schema": SCHEMA, "records": records}


def _check_layers(values: Mapping[str, Mapping[str, Any]], path: str) -> None:
    """Layers stand on one another, so a gap or a layer without a thickness has no level."""
    ended = False
    for step in range(1, 5):
        named, thick = f"layer{step}_material" in values, f"layer{step}_mm" in values
        if named != thick:
            raise InputError(f"ชั้นที่ {step} ต้องมีทั้งวัสดุและความหนา", f"{path}.values.layer{step}_mm")
        if named and ended:
            raise InputError(f"ชั้นที่ {step} ต้องต่อจากชั้นก่อนหน้า", f"{path}.values.layer{step}_material")
        ended = ended or not named
    choice = values.get("waterproof_layer")
    if choice and f"layer{choice['value']}_mm" not in values:
        raise InputError("ชั้นกันซึมที่เลือกยังไม่มีวัสดุ", f"{path}.values.waterproof_layer")


def overview(register: Any) -> list[dict[str, Any]]:
    """Every group with its fields, what was received and what is still missing for each place."""
    records = register.get("records") or [] if isinstance(register, Mapping) else []
    result = []
    for group in _groups().values():
        own = []
        for row in records:
            if row["code"] != group["code"]:
                continue
            missing = [] if row.get("not_applicable") else [
                f["label"] for f in group["fields"] if f["key"] not in row["values"]]
            own.append({**row, "missing": missing})
        if not own:
            status = "MISSING"
        elif any(row["missing"] for row in own):
            status = "PARTIAL"
        elif all(row.get("not_applicable") for row in own):
            status = "NOT_APPLICABLE"
        else:
            status = "RECEIVED"
        result.append({**group, "status": status, "records": own})
    return result


def source_text(source: Mapping[str, str]) -> str:
    parts = [source["document"], f"หน้า {source['page']}" if source["page"] else "",
             f"ฉบับ {source['revision']}" if source["revision"] else "", source["issued_by"], source["issued_on"],
             BASES[source["basis"]]]
    return " · ".join(part for part in parts if part)


def wet_room_records(
    register: Any, rooms: Iterable[Any], fixtures: Sequence[Mapping[str, Any]], *, run_id: str, model_hash: str,
) -> dict[str, dict[str, Any]]:
    """Bind the P04 answers to the rooms and drains of one Run, in the form that the sheets read.

    A room is matched by its floor and code because each version has new room ids. The code moves with its room in
    a swap. A record for a room that this Run lacks is left out, so its values never reach another room.
    """
    if not isinstance(register, Mapping):
        return {}
    floors = {str(row["room_id"]): row["floor_number"] for row in fixtures}
    places = {(floors[str(room.id)], room.room_code): str(room.id) for room in rooms if str(room.id) in floors}
    found: dict[str, dict[str, Any]] = {}
    for row in register.get("records") or []:
        values = row.get("values")
        if row["code"] != "P04" or not values:
            continue
        floor = row["target"]["floor_number"]
        room_id = places.get((floor, row["target"]["room_code"]))
        if room_id is None:
            continue
        drains = [f["fixture_id"] for f in fixtures if str(f["room_id"]) == room_id and f["kind"] == "floor_drain"]
        sealed = (values.get("waterproof_layer") or {}).get("value")
        layers = [{"material": values[f"layer{step}_material"]["value"], "thickness_mm": values[f"layer{step}_mm"]["value"],
                   **({"kind": "waterproofing"} if sealed == str(step) else {})}
                  for step in range(1, 5) if f"layer{step}_mm" in values]
        record: dict[str, Any] = {
            "design_run_id": run_id, "room_id": room_id, "floor_number": floor, "model_hash": model_hash,
            "source_ref": source_text(row["source"]), "layers": layers,
        }
        if "slab_drop_mm" in values:
            record["slab_drop_mm"] = values["slab_drop_mm"]["value"]
        # Two drains need two levels. One answer cannot say which drain it belongs to.
        if "grate_level_m" in values and len(drains) == 1:
            record.update(drain_fixture_id=drains[0], grate_z_m=values["grate_level_m"]["value"])
        found[room_id] = record
    return found
