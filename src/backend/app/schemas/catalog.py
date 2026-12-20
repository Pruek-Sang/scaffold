"""
Pydantic schemas for CatalogEntry CRUD.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field


def _material_group(code: str, name: str) -> str | None:
    """Display groups for reconciled commercial records. Never a catalog selector."""
    for series, prefix, group in (
        ("13", "กระดาษทราย", "วัสดุขัดผิว"),
        ("1501", "ปูนซีเมนต์", "ปูนซีเมนต์"),
        ("1502", "ปูนซีเมนต์ผสม", "ปูนซีเมนต์ผสม"),
        ("1504", "ปูนก่อผสมสำเร็จรูป", "ปูนก่อสำเร็จรูป"),
        ("1505", "ยางมะตอย", "ยางมะตอย"),
        ("1506", "น้ำยาประสานท่อพีวีซี", "น้ำยาประสานท่อพีวีซี"),
        ("1506", "ปูนกาวซีเมนต์", "ปูนกาวซีเมนต์"),
        ("1506", "ยาแนว", "ยาแนว"),
        ("1506", "น้ำยากันซึมผสมคอนกรีต", "สารกันซึมผสมคอนกรีต"),
        ("1506", "ซิลิโคน", "ซิลิโคนยาแนว"),
        ("1507", "ปูนฉาบผสมสำเร็จรูป", "ปูนฉาบสำเร็จรูป"),
    ):
        if code.startswith(series) and name.startswith(prefix):
            return group
    return None


@lru_cache(maxsize=1)
def _commercial_labels() -> dict[tuple[str, str, str, str, str], tuple[str, str, str | None]]:
    """Use only matched source text for display. Never resolve a rate from the label."""
    base = Path(__file__).resolve().parents[2]
    source = (base.parent if base.name == "backend" else base / "src") / "database/seeds/price_catalog_seed_v2.json"
    if not source.is_file():
        return {}
    result = {}
    for row in json.loads(source.read_text(encoding="utf-8"))["items"]:
        proof = row["source_meta"].get("source_text")
        if not proof or proof.get("raw_unit_th") != row["unit_th"]:
            continue
        group = None
        if proof.get("classification_review_required") is True and row["kind"] == "construction_material":
            group = _material_group(row["code"], row["name_th"])
        for name in (proof["table_name_th"], row["name_th"]):
            key = (row["code"], name, row["unit"], row["kind"], row["discipline"])
            result[key] = (row["name_th"], row["unit_th"], group)
    return result


class CatalogEntryCreate(BaseModel):
    """Payload for creating a catalog entry."""
    kind: str = Field(..., max_length=50)
    code: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    manufacturer: Optional[str] = Field(default=None, max_length=255)
    model: Optional[str] = Field(default=None, max_length=255)
    unit: str = Field(..., max_length=20)
    discipline: str = Field(..., max_length=50)
    data: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = Field(default=True)


class CatalogEntryUpdate(BaseModel):
    """Partial-update payload for a catalog entry."""
    name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    manufacturer: Optional[str] = Field(default=None, max_length=255)
    model: Optional[str] = Field(default=None, max_length=255)
    unit: Optional[str] = Field(default=None, max_length=20)
    discipline: Optional[str] = Field(default=None, max_length=50)
    data: Optional[dict[str, Any]] = None
    is_active: Optional[bool] = None


class CatalogEntryRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    code: str
    name: str
    description: Optional[str]
    manufacturer: Optional[str]
    model: Optional[str]
    unit: str
    discipline: str
    data: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    def _labels(self) -> tuple[str, str, str | None]:
        if not (len(self.code) == 16 and self.code.isdecimal()):
            return self.name, self.unit, None
        key = (self.code, self.name, self.unit, self.kind, self.discipline)
        return _commercial_labels().get(key, (self.name, self.unit, None))

    @computed_field
    def display_group(self) -> str | None:
        return self._labels()[2]

    @computed_field
    def display_name(self) -> str:
        return self._labels()[0]

    @computed_field
    def display_unit(self) -> str:
        return self._labels()[1]


class PreliminaryRateRead(BaseModel):
    code: str
    name: str
    unit: str
    display_unit: str
    source: str
    material_thb: float
    labor_thb: float
    total_thb: float
    addendum: bool


class PreliminaryCatalogRead(BaseModel):
    version: str
    status: str
    origin: str
    vat_basis: str
    region_code: str
    material_factor: float
    labor_factor: float
    items: list[PreliminaryRateRead]


class CatalogPriceRead(BaseModel):
    """A stored rate and its edition. A lookup never approves a purchase."""

    code: str
    name: str
    catalog_entry_id: uuid.UUID
    price_book_item_id: uuid.UUID
    price_book_id: uuid.UUID
    book_name: str
    version: str
    book_active: bool
    entry_active: bool
    effective_from: date
    effective_to: date | None
    unit: str
    unit_price_thb: float
    status: str
    vat_basis: str | None
    region: str | None
    source: str | None
    captured_date: str | None
