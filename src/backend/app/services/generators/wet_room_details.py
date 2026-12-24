"""Read optional surveyed bathroom details from the frozen sanitary register.

route_measurements.wet_room_details[room_id] is a drawing input, not an approval.
Bind it to this Run, pipe model and floor. slab_drop_mm is relative to the
storey datum. layers are listed bottom up at the door. grate_z_m is absolute.
A service record belongs to one fixture and uses WCS metres for XY and boxes.
An absent dimension stays unknown, including on legacy Runs.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Point, Polygon, box

from app.services.calculators.sanitary_wall_layout import RULE


def number(value: Any) -> float | None:
    if type(value) in (int, float) and math.isfinite(value):
        return float(value)
    return None


def detail_for(register: dict[str, Any], run: str, room_id: str, floor: int) -> dict[str, Any]:
    records = register.get("wet_room_details")
    if not isinstance(records, dict) or room_id not in records:
        return {}
    record = records[room_id]
    if (not isinstance(record, dict) or record.get("design_run_id") != run
            or record.get("room_id") != room_id or record.get("floor_number") != floor
            or not register.get("model_hash") or record.get("model_hash") != register["model_hash"]
            or not isinstance(record.get("source_ref"), str) or not record["source_ref"].strip()):
        return {"unbound": True}
    return record


def service_for(detail: dict[str, Any], fixture_id: str) -> dict[str, Any]:
    records = detail.get("services")
    item = records.get(fixture_id) if isinstance(records, dict) else None
    return item if isinstance(item, dict) else {}


def floor_section(datum: float, detail: dict[str, Any]) -> dict[str, Any]:
    """Do not promote the storey or a drain stub level to the finished surface."""
    drop = number(detail.get("slab_drop_mm"))
    if drop is not None and drop < 0:
        drop = None
    layers = detail.get("layers")
    if not isinstance(layers, list) or not layers or not all(
        isinstance(r, dict) and isinstance(r.get("material"), str) and r["material"].strip()
        and (v := number(r.get("thickness_mm"))) is not None and v >= 0 for r in layers
    ):
        layers = []
    concrete = datum - drop / 1000 if drop is not None else None
    finish = concrete + math.fsum(r["thickness_mm"] for r in layers) / 1000 if concrete is not None and layers else None
    return {"drop_mm": drop, "concrete_m": concrete, "finish_m": finish, "layers": layers}


def floor_notes(room: dict[str, Any]) -> list[str]:
    source = room["detail"]
    section = floor_section(room["level_m"], source)
    drop, finished = section["drop_mm"], section["finish_m"]
    layers = section["layers"]
    concrete = "รอค่าลดพื้นโครงสร้าง" if drop is None else f"ลดพื้น {drop:g} มม. หลังพื้น คสล. {section['concrete_m']:+.3f}"
    surface = "รอระดับผิวสำเร็จ" if finished is None else f"ผิวสำเร็จหน้าประตู {finished:+.3f}"
    build = " + ".join(f"{r['material']} {r['thickness_mm']:g}" for r in layers) or "รอวัสดุและความหนา"
    if not any(r.get("kind") == "waterproofing" and r["thickness_mm"] > 0 for r in layers):
        build += " · รอระบบกันซึม"
    notes = [f"ระดับชั้น {room['level_m']:+.3f} ม. · {concrete} · {surface}",
             f"ชั้นวัสดุที่ประตู ล่างขึ้นบน (มม.) {build} · ทวนรอยต่อขอบผนังและตะแกรง"]
    if source.get("unbound"):
        notes.insert(0, "HOLD รายละเอียดพื้นไม่ตรงรุ่น ห้อง ชั้น หรือขาดแหล่งอ้างอิง")
    if finished is not None and abs(finished - room["level_m"]) > .0005:
        notes.append("HOLD ผิวสำเร็จต่างจากระดับอ้างอิงพอร์ต ต้องทวนระดับติดตั้งทุกจุด")
    return notes


def drain_fall(room: dict[str, Any], drain: dict[str, Any], door_xy: tuple[float, float]) -> str:
    detail = room["detail"]
    threshold = floor_section(room["level_m"], detail)["finish_m"]
    grate = number(detail.get("grate_z_m")) if detail.get("drain_fixture_id") == drain["fixture_id"] else None
    length = math.dist(door_xy, (drain["x_m"], drain["y_m"]))
    prefix = f"กลางประตูถึงตะแกรง {length:.3f} ม."
    if grate is None or threshold is None or length < .001:
        missing = []
        if threshold is None:
            missing.append("ผิวหน้าประตู")
        if grate is None:
            missing.append("ผิวตะแกรง")
        if length < .001:
            missing.append("ระยะแนวลาด")
        return prefix + " · HOLD ความลาดพื้น รอ " + ", ".join(missing)
    fall = threshold - grate
    status = "HOLD พื้นไม่ลาดเข้าตะแกรง" if fall <= 0 else "ทวนแนวระบายน้ำจริง"
    return f"{prefix} · ผิวตะแกรง {grate:+.3f} ม. · ลาดเฉลี่ย {100 * fall / length:+.2f}% · {status}"


def _bounds(raw: Any) -> bool:
    return bool(isinstance(raw, list) and len(raw) == 4 and all(number(v) is not None for v in raw)
                and raw[0] < raw[2] and raw[1] < raw[3])


def service_notes(room: dict[str, Any]) -> list[str]:
    """Test actual access boxes, or screen only the standard front space in plan."""
    doors = [o for o in room["openings"] if o["kind"] == "door"]
    swings = [Polygon(o["sweep_m"]) for o in doors if o["sweep_m"]]
    known = bool(doors) and len(swings) == len(doors)
    clear = box(*room["clear_m"])
    lines = []
    for fixture in room["fixtures"]:
        record = service_for(room["detail"], fixture["fixture_id"])
        bounds = record.get("access_box_m")
        label = fixture["tag"]
        access_box = bounds if isinstance(bounds, list) and _bounds(bounds) else None
        if access_box is not None:
            area = box(*access_box)
            label += " เขตซ่อม"
        elif fixture["kind"] in ("water_closet", "lavatory"):
            x0, y0, x1, y1 = fixture["body_m"]
            reach = float(RULE["front_clear_mm"]) / 1000
            area = box(*{"A": (x0, y0 - reach, x1, y0), "B": (x0 - reach, y0, x0, y1),
                         "C": (x0, y1, x1, y1 + reach), "D": (x1, y0, x1 + reach, y1)}[fixture["side"]])
            label += f" สมมติพื้นที่หน้า {reach * 1000:g} มม. รอเขตซ่อม"
        else:
            area = box(*fixture["body_m"])
            label += " ขอบในผัง รอเขตซ่อม"
        gap = min((area.distance(sweep) for sweep in swings), default=math.inf)
        if gap <= .0005:
            label += " · ทับหรือแตะวงเปิดประตู"
        elif known:
            label += f" · ห่างวงเปิดประตู {gap * 1000:.0f} มม."
        else:
            label += " · รอวงเปิดประตู"
        # The solver applies door_gap_mm to the WC and basin bodies only.
        # Use that draft distance as a comparison, never as a clearance
        # verdict for a symbolic drain or shower. A service box measures a
        # different area and cannot establish the distance to the drawn edge.
        if swings and fixture["kind"] in ("shower", "floor_drain"):
            edge_gap = gap
            if access_box is not None:
                body = box(*fixture["body_m"])
                edge_gap = min(body.distance(sweep) for sweep in swings)
                if edge_gap <= .0005:
                    label += " · HOLD ขอบในผังทับหรือแตะวงเปิดประตู"
            if known and fixture.get("shape_status") == "ASSUMED_BOX":
                reference = float(RULE["door_gap_mm"])
                if .0005 < edge_gap < reference / 1000:
                    if access_box is not None:
                        label += f" · ขอบในผังห่างวงเปิด {edge_gap * 1000:.0f} มม."
                    label += f" · HOLD ทวนกรอบสมมติใกล้วงเปิด (เทียบระยะร่างโถ/อ่าง {reference:g} มม.)"
        if not clear.buffer(.001).covers(area):
            label += " · ล้ำผนัง"
        for key, name in (("trap_xy_m", "ดักกลิ่น"), ("cleanout_xy_m", "จุดล้าง")):
            xy = record.get(key)
            if not isinstance(xy, list) or len(xy) != 2 or not all(number(v) is not None for v in xy):
                label += " · รอ" + name
                continue
            point = Point(*xy)
            label += f" · {name} ({xy[0]:.3f},{xy[1]:.3f})"
            if not clear.covers(point):
                label += " นอกห้อง"
            if any(sweep.covers(point) for sweep in swings):
                label += " ทับวงเปิด"
        lines.append(label)
    return lines
