"""Read the conduit routes frozen in a Run leg by leg, from LP-1 through each box to every device.

Nothing here moves a route or adds a quantity. A leg runs between two named points: the panel, the
riser, a junction box or a device. Lengths and conductor counts come from the frozen segments, so the
sum of the legs of a circuit is its conduit length in the takeoff.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.services.calculators.branch_route import RISER_ID, SCALE

METHOD = "ceiling_run_one_riser"
KINDS = {"lighting": "แสงสว่าง", "receptacle": "เต้ารับ", "air_conditioner": "เครื่องปรับอากาศ",
         "water_heater": "เครื่องทำน้ำร้อน", "pump": "ปั๊มน้ำ", "motor": "มอเตอร์", "ev_charger": "ที่ชาร์จรถ",
         "ventilation_fan": "พัดลมระบายอากาศ"}
Node = tuple[int, int, int]


def routed_circuits(electrical: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Circuits drawn with the ceiling run and the single riser. Earlier Runs return nothing."""
    return [c for c in (electrical or {}).get("circuits") or []
            if (c.get("branch_route") or {}).get("method") == METHOD]


def box_ids(circuit: dict[str, Any]) -> dict[Node, str]:
    number = circuit["circuit_id"].removeprefix("C-")
    return {tuple(p): f"JB-{number}-{i}" for i, p in enumerate(circuit["branch_route"]["boxes"], start=1)}


def _names(circuit: dict[str, Any], electrical: dict[str, Any]) -> dict[Node, str]:
    route = circuit["branch_route"]
    panel = electrical["service_panel_placement"]
    labels = {d["id"]: d.get("label") or d["id"] for d in electrical["coordination_devices"]}
    names: dict[Node, str] = {}
    riser = route["riser"]
    if riser:
        x, y = route["panel"][:2]
        names[x, y, riser["from_z"]] = f"{RISER_ID} ล่าง"
        names[x, y, riser["to_z"]] = f"{RISER_ID} บน"
    for node, box in box_ids(circuit).items():
        names[node] = f"{names[node]} / {box}" if node in names else box
    for uid, spot in sorted(route["terminals"].items(), key=lambda row: labels[row[0]]):
        node = tuple(spot)
        names[node] = f"{names[node]} + {labels[uid]}" if node in names else labels[uid]
    names[tuple(route["panel"])] = str(panel["panel_id"])
    return names


def route_legs(circuit: dict[str, Any], electrical: dict[str, Any]) -> list[dict[str, Any]]:
    """Follow the conduit from the panel outward. Plain bends stay inside a leg."""
    route = circuit["branch_route"]
    names = _names(circuit, electrical)
    if len(route["segment_loads"]) != len(route["segments"]):
        raise ValueError(f"{circuit['circuit_id']}: incomplete shared conduit record")
    ends: dict[Node, list[int]] = defaultdict(list)
    for index, row in enumerate(route["segments"]):
        ends[tuple(row["from"])].append(index)
        ends[tuple(row["to"])].append(index)
    for node, touching in ends.items():
        if node not in names and len(touching) != 2:
            raise ValueError(f"{circuit['circuit_id']}: unnamed conduit end {node}")
    used: set[int] = set()
    legs: list[dict[str, Any]] = []
    waiting: list[Node] = [tuple(route["panel"])]
    seen = set(waiting)
    while waiting:
        origin = waiting.pop(0)
        for first in sorted(ends[origin]):
            if first in used:
                continue
            path, index, chain = [origin], first, []
            while True:
                used.add(index)
                chain.append(index)
                row = route["segments"][index]
                a, b = tuple(row["from"]), tuple(row["to"])
                path.append(b if path[-1] == a else a)
                if path[-1] in names:
                    break
                index, = [i for i in ends[path[-1]] if i != index]
            rows = [route["segments"][i] for i in chain]
            flat = sum(abs(b - a) for r in rows for a, b in zip(r["from"][:2], r["to"][:2]))
            rise = sum(abs(r["to"][2] - r["from"][2]) for r in rows)
            loads = max(route["segment_loads"][i] for i in chain)
            legs.append({
                "circuit_id": circuit["circuit_id"], "number": len(legs) + 1, "from": names[origin],
                "to": names[path[-1]], "path": path, "level_m": flat / SCALE, "vertical_m": rise / SCALE,
                "length_m": (flat + rise) / SCALE,
                "low_m": min(p[2] for p in path) / SCALE, "high_m": max(p[2] for p in path) / SCALE,
                "conductors": max(sum(r["bundles"].values()) for r in rows), "loads": loads, "shared": loads > 1,
            })
            if path[-1] not in seen:
                seen.add(path[-1])
                waiting.append(path[-1])
    if len(used) != len(route["segments"]):
        raise ValueError(f"{circuit['circuit_id']}: a conduit does not connect to the panel")
    return legs


def conduit_axes(electrical: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Axis of every leg in metres for the coordination views."""
    return [{"id": f"{leg['circuit_id']}:{leg['number']}", "circuit_id": leg["circuit_id"],
             "layer": "lighting" if circuit["type"] == "lighting" else "power", "from": leg["from"], "to": leg["to"],
             "dn_mm": circuit["conduit_size_mm"], "length_m": leg["length_m"],
             "conductors": leg["conductors"], "shared": leg["shared"],
             "points": [[v / SCALE for v in p] for p in leg["path"]]}
            for circuit in routed_circuits(electrical) for leg in route_legs(circuit, electrical or {})]


def route_holds(circuits: list[dict[str, Any]], electrical: dict[str, Any]) -> list[str]:
    """Decisions the preliminary route leaves open."""
    holds = [
        "ระดับแนวท่อเหนือฝ้าเป็นค่าร่าง สูงกว่าโคมสูงสุดของชั้นอย่างน้อย 100 มม. ต้องประสานช่องฝ้าจริง",
        "ตำแหน่งแขวน ยึด และช่องซ่อมกล่องพักสายรอแบบหน้างาน",
        "แนวลอดใต้คานและหลบท่อน้ำ เผื่อท่อ 32 มม. กับช่องว่าง 8 มม. รอรุ่นท่อจริง ห้ามเจาะคานเอง"
        if electrical.get("branch_obstacles") else
        "จุดที่แนวพบคานต้องเลื่อนแนวหรือให้วิศวกรโครงสร้างกำหนดปลอก ห้ามเจาะเอง",
        "จำนวนกล่องยังไม่อยู่ในราคา BOQ-ELEC",
    ]
    if any(c["branch_route"]["riser"] for c in circuits):
        holds.append(f"ช่องขึ้นชั้น {RISER_ID} เหนือตู้ต้องตรวจผนังชั้นบน เหล็กพื้น และวัสดุกันไฟลาม")
    if any(c["type"] == "pump" for c in circuits):
        holds.append("วงจรปั๊มช่วงนอกผนังวัดตามแนวร่าง รอแนวฝังหรือท่อกันน้ำจริง")
    waiting = sorted((electrical.get("unresolved_terminals") or {}).keys())
    if waiting:
        holds.append("ยังไม่มีแนวของวงจร " + ", ".join(waiting) + " เพราะไม่มีระดับอุปกรณ์")
    return holds
