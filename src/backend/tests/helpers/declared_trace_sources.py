"""Declared UNIT inputs and real process-local exports, never DB/live proof."""
from __future__ import annotations

import asyncio
from dataclasses import asdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import uuid

from app.services.generators.base import DXFCompositionInput, GeneratorInput
from app.services.generators.dxf_generator import DXFGenerator


def declared_trace_id(case: str, element: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"scaffold:declared-unit-trace:{case}:{element}")


def declared_placement_hash(composition: DXFCompositionInput) -> str:
    devices = []
    for device in composition.devices:
        row = asdict(device)
        row["source_ref"].pop("source_model_hash", None)
        devices.append(row)
    payload = {"schema": "scaffold.unit.declared_trace_source/1",
        "floors": [{"floor_id": str(f.floor_id), "floor_number": f.floor_number,
                    "rooms": f.rooms, "wall_segments": f.wall_segments} for f in composition.floors],
        "devices": devices}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def declared_room_walls(case: str, room: dict, *, height_mm: float) -> list[dict]:
    x0, y0 = room["x"]*1000., room["y"]*1000.
    x1, y1 = x0+room["width_m"]*1000., y0+room["length_m"]*1000.
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    return [{"id": str(declared_trace_id(case, f"{room['id']}:wall:{index}")),
             "room_id": room["id"], "start_x_mm": a[0], "start_y_mm": a[1],
             "end_x_mm": b[0], "end_y_mm": b[1], "thickness_mm": 150.,
             "height_mm": height_mm, "source_status": "preliminary"}
            for index, (a, b) in enumerate(zip(corners, (*corners[1:], corners[0])))]


def _encoded(source: GeneratorInput) -> str:
    return json.dumps(asdict(source), sort_keys=True, separators=(",", ":"), default=str)


def _producer_stamp() -> str:
    root = Path(__file__).resolve().parents[2] / "app"
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _produce(encoded: str) -> bytes:
    source = GeneratorInput.from_dict(json.loads(encoded))
    assert _encoded(source) == encoded, "Declared input roundtrip changed source"
    result = asyncio.run(DXFGenerator().generate(source))
    assert _encoded(source) == encoded, "Real generator mutated declared input"
    return bytes(result.content)


@lru_cache(maxsize=8)
def _cached_real_export(encoded: str, _source_code_stamp: str) -> bytes:
    return _produce(encoded)


def real_trace_export(source: GeneratorInput, *, fresh: bool = False) -> bytes:
    """Cache only real immutable bytes; source/code changes cannot hit old data."""
    encoded = _encoded(source)
    before = _producer_stamp()
    content = _produce(encoded) if fresh else _cached_real_export(encoded, before)
    assert _encoded(source) == encoded, "Real export fixture source mutated during execution"
    assert _producer_stamp() == before, "Real export producer code changed during execution"
    return content
