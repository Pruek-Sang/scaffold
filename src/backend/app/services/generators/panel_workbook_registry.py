"""Lossless panel registry transport across Excel's per-cell text limit."""

from __future__ import annotations

import hashlib
import json
from typing import Any

CHUNK_SCHEMA = "scaffold.panel_registry_chunks/1"
CHUNK_SIZE = 30000
MAX_CHUNKS = 512


def write_panel_registry(sheet: Any, row: int, registry: dict[str, Any]) -> None:
    encoded = json.dumps(registry, sort_keys=True, ensure_ascii=True)
    sheet.cell(row, 1, "panel_presentation")
    if len(encoded) <= CHUNK_SIZE:
        sheet.cell(row, 2, encoded)
        return
    chunks = [encoded[index:index + CHUNK_SIZE] for index in range(0, len(encoded), CHUNK_SIZE)]
    if len(chunks) > MAX_CHUNKS:
        raise ValueError("Panel registry exceeds bounded workbook transport capacity")
    sheet.cell(row, 2, json.dumps({
        "schema": CHUNK_SCHEMA, "parts": len(chunks), "characters": len(encoded),
        "sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
    }, sort_keys=True))
    for column, chunk in enumerate(chunks, start=3):
        cell = sheet.cell(row, column, chunk)
        cell.data_type = "s"


def read_panel_registry(workbook: Any) -> dict[str, Any]:
    sheet = workbook["metadata"]
    rows = [row for row in sheet.iter_rows() if row[0].value == "panel_presentation"]
    if len(rows) != 1:
        raise ValueError("Panel registry key missing or duplicated")
    row = rows[0]
    descriptor = json.loads(row[1].value)
    if not isinstance(descriptor, dict):
        raise ValueError("Panel registry must be an object")
    extras = [cell.value for cell in row[2:]]
    if descriptor.get("schema") != CHUNK_SCHEMA:
        if any(value is not None for value in extras):
            raise ValueError("Unexpected inline panel registry chunks")
        return descriptor
    count = descriptor.get("parts")
    if type(count) is not int or not 1 <= count <= MAX_CHUNKS:
        raise ValueError("Invalid panel registry chunk count")
    chunks = extras[:count]
    if len(chunks) != count or any(
        not isinstance(chunk, str) or not 0 < len(chunk) <= CHUNK_SIZE for chunk in chunks
    ) or any(value is not None for value in extras[count:]):
        raise ValueError("Panel registry chunks missing, invalid or extra")
    encoded = "".join(chunks)
    if len(encoded) != descriptor.get("characters") or (
        hashlib.sha256(encoded.encode("utf-8")).hexdigest() != descriptor.get("sha256")
    ):
        raise ValueError("Panel registry chunk length/hash differs")
    registry = json.loads(encoded)
    if not isinstance(registry, dict) or "pages" not in registry:
        raise ValueError("Panel registry payload invalid")
    return registry
