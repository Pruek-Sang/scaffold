"""P02 and S09 design of one Run: pipe class, buried strength, drain capacity, slab openings and wall sleeves.

It reads the frozen axes and the slab design of the same Run. Nothing here moves a pipe, prices work or
allows drilling. Assumed soil, wheel and products stay marked until the engineer and the site confirm them.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Point

from app.services.calculators.pipe_design import DISCHARGE, choose_class, drain_flow, relief_slab
from app.services.calculators.slab_openings import (
    CONDUIT_OD,
    GAP,
    conduit_slot,
    design_slab_openings,
    frame_footprints,
    place_slot,
    slabs_of,
    sleeve,
)
from app.services.electrical_clearance_review import floor_openings

Row = dict[str, Any]
WET = {"bathroom", "toilet", "wc", "kitchen", "laundry", "utility"}


def _units(fixtures: list[Row]) -> tuple[float, float]:
    """Sum and largest discharge unit. An unknown fixture counts by the size of its drain."""
    values = [DISCHARGE.get(f["type"], 2.0 if f["dn"] >= 80 else 0.8) for f in fixtures]
    return math.fsum(values), max(values, default=0.0)


def pipe_design_rows(legs: list[Row], fixtures: list[Row], owners: dict[str, str | None]) -> list[Row]:
    """One row per buried or sloped drain leg. ``owners`` maps a branch to its fixture; a shared pipe takes them all."""
    by_id = {f["id"]: f for f in fixtures}
    rows = []
    for leg in legs:
        run = math.dist(leg["start"][:2], leg["end"][:2])
        buried = leg["road"] != "–"
        gravity = leg["system"] in ("drain", "soil", "waste", "storm")
        if not run or not (buried or gravity) or leg["material"] not in (None, "PVC"):
            continue
        # Incoming water has no material in the frozen works, so PVC 13.5 is proposed for it.
        choice = choose_class(leg["dn"], pressure=not gravity, cover=0.0 if buried else None, wheel=False)
        if choice is None:
            continue
        row: Row = {"id": leg["id"], "mark": leg["mark"], "leg": leg["leg"], "dn": leg["dn"], "length_m": round(run, 3),
                    "proposed": leg["material"] is None, "buried": buried, "wheel": False, "cover_m": None, "slab": None}
        notes = []
        if buried:
            wheel = leg["road"].startswith("ตัดทางรถ")
            radius = choice["od_mm"] / 2000
            known = [v for v in (leg["cover"] if wheel else None, leg["soil"]) if v is not None]
            if not known and leg["ground"] is not None:
                known = [leg["ground"] - max(leg["start"][2], leg["end"][2]) - radius]
            if known:
                row.update(wheel=wheel, cover_m=round(min(known), 4))
                choice = choose_class(leg["dn"], pressure=not gravity, cover=min(known), wheel=wheel) or choice
                if choice["slab"]:
                    row["slab"] = relief_slab(run, choice["od_mm"])
                    notes.append("ล้อรถใกล้หลังท่อ ใช้แผ่นพื้นคร่อมท่อ")
                elif not (choice["check"] or {})["passed"]:
                    notes.append("ท่อยุบเกินเกณฑ์")
                if leg["road"].startswith("รอขอบเขต"):
                    notes.append("รอแนวทางรถ คิดเฉพาะดินและคนเดิน")
                if min(known) <= 0:
                    notes.append("ไม่มีดินคลุม ต้องลดระดับ")
                if not wheel and leg["road"].startswith("ชิดขอบ"):
                    notes.append("ชิดขอบทางรถ กันล้อขึ้นแนวท่อ")
            else:
                notes.append("รอระดับดินหรือแนวทางรถ")
        row.update({k: choice[k] for k in ("class", "od_mm", "wall_mm", "bore_mm")}, check=choice["check"],
                   others={k: v["deflection_percent"] for k, v in choice["checks"].items()})
        low = min(leg["start"][2], leg["end"][2]) - choice["od_mm"] / 2000
        row.update(outside_m=round(low, 4), invert_m=round(low + choice["wall_mm"] / 1000, 4))
        if gravity:
            owner = by_id.get(str(owners.get(leg["id"])))
            total, largest = _units([owner] if owner else fixtures)
            row["flow"] = drain_flow(choice["bore_mm"], leg["slope"] or 0.0, total, largest) if largest else None
            if row["flow"] is None:
                notes.append("รอรายการสุขภัณฑ์")
            elif not row["flow"]["passed"]:
                notes.append("ความจุหรือความเร็วล้างท่อไม่พอ")
        failed = any(n.startswith(("ท่อยุบ", "ไม่มีดิน", "ความจุ")) for n in notes)
        row.update(status="FAILED" if failed else "NEEDS_DATA" if any(n.startswith("รอ") for n in notes)
                   else "PRELIMINARY_CALCULATED", note=" / ".join(notes))
        rows.append(row)
    return rows


def grid_place(geometry: Row, x_m: float, y_m: float) -> str:
    """Distance to the nearest column line of each direction, in mm."""
    grids = (geometry.get("ancillary_geometry") or {}).get("structural_grids_v2") or []
    parts = []
    for axis, value in (("X", x_m), ("Y", y_m)):
        lines = [g for g in grids if g["axis_direction"] == axis]
        if lines:
            near = min(lines, key=lambda g: abs(float(g["position_m"]) - value))
            parts.append(f"{near['axis_label']} {1000 * (value - float(near['position_m'])):+.0f}")
    return " · ".join(parts)


def _room_at(geometry: Row, floor: int, x_m: float, y_m: float) -> Row | None:
    from app.services.calculators.civil_v2.framing_load_path import panel_polygon

    levels = {str(f["id"]): int(f["floor_number"]) for f in geometry["floors"]}
    here = Point(x_m, y_m)
    rooms: list[Row] = geometry.get("rooms") or []
    for room in rooms:
        shape = panel_polygon({"room_id": str(room["id"])}, geometry["boundaries"])
        if levels.get(str(room["floor_id"])) == floor and shape is not None and shape.buffer(0.08).covers(here):
            return room
    return None


def slab_opening_rows(slots: list[Row], electrical: Row, geometry: Row, civil: Row) -> list[Row]:
    """Design of every opening in a slab, from the S09 review points of the pipes and the electrical riser."""
    material = (civil.get("profile") or {}).get("materials")
    if not material:
        return []
    beams, columns = frame_footprints(geometry)
    holes: list[Row] = [{"code": r["code"], "mark": r["mark"], "floor": r["floor"], "x_m": r["xyz"][0], "y_m": r["xyz"][1],
                         "z_m": r["xyz"][2], "od_mm": r["od"]} for r in slots if r["kind"] == "ตรวจพื้น"]
    for riser in floor_openings(electrical, geometry):
        floor, slot = riser["floor_number"], conduit_slot(riser["conduits"])
        place = place_slot(riser["x_m"], riser["y_m"], slot, [b for b in [*beams, *columns] if b["floor"] == floor]) if slot else {
            "x_m": riser["x_m"], "y_m": riser["y_m"]}
        holes.append({"code": riser["id"], "mark": riser["id"], "floor": floor, "z_m": riser["level_m"], **place})
    rows = design_slab_openings(holes, slabs_of(civil, geometry), beams, columns, material)
    lowest = min(int(f["floor_number"]) for f in geometry["floors"])
    for row in rows:
        room = _room_at(geometry, row["floor"], row["x_m"], row["y_m"])
        wet = room is not None and str(room.get("room_type")) in WET
        seal = ["กันซึมพร้อมแผ่นกันปลวก"] if row["floor"] == lowest else ["ปลอกกันไฟรอบท่อพลาสติกใต้พื้น" if row.get("od_mm") else "วัสดุอุดกันไฟเต็มช่อง"]
        if wet:
            seal.append("ปลอกสูงเลยผิวพื้น 50 มม. และต่อชั้นกันซึม")
        row.update(room=(room or {}).get("name"), seal=" · ".join(seal), grid=grid_place(geometry, row["x_m"], row["y_m"]))
        if row.get("moved_mm"):
            row["note"] = " / ".join(n for n in (row["note"], f"เลื่อนช่องพ้นคาน {row['moved_mm']:g} มม.") if n)
    return rows


def wall_sleeve_rows(slots: list[Row], geometry: Row, electrical: Row) -> list[Row]:
    """Sleeve and seal where a pipe or a conduit crosses a wall. A pipe that runs inside a wall is checked for depth."""
    walls = {str(w["id"]): w for w in geometry.get("walls") or []}
    conduits = {c["circuit_id"]: CONDUIT_OD.get(int(c["conduit_size_mm"])) for c in electrical.get("circuits") or []
                if c.get("conduit_size_mm")}
    rows = []
    for item in slots:
        if item["kind"] not in ("wall", "along"):
            continue
        hosts = [walls[key] for key in item["host"].split(" / ") if key in walls]
        if not hosts:
            continue
        od, thick = item["od"] or conduits.get(item["mark"].split("/")[0]), 1000 * max(float(w["thickness_m"]) for w in hosts)
        outside = any(w.get("is_exterior") for w in hosts)
        row: Row = {"code": item["code"], "mark": item["mark"], "floor": item["floor"], "xyz": item["xyz"], "od_mm": od,
                    "wall_mm": thick, "kind": item["kind"], "grid": grid_place(geometry, *item["xyz"][:2])}
        if od is None:
            row.update(opening="", seal="", status="NEEDS_DATA", note="รอ OD")
        elif item["kind"] == "along":
            deep = od > thick / 3
            row.update(opening="", seal="", status="PRELIMINARY_CALCULATED", note=(
                "ลึกเกิน 1/3 ผนัง ใช้กล่องช่องท่อนอกผนัง" if deep else "ฝังร่องผนังได้ ฉาบทับอย่างน้อย 15 มม."))
        else:
            tube = sleeve(od)
            small = od <= max(CONDUIT_OD.values())
            row.update(opening=f"เจาะ {10 * math.ceil((od + 2 * GAP) / 10)} มม." if small or tube is None
                       else f"ปลอก DN{tube['dn']} OD{tube['od_mm']:g}",
                       seal="ลาดออกนอก อุดยาแนวกันน้ำสองด้าน" if outside else "อุดปูนไม่หดตัว",
                       status="PRELIMINARY_CALCULATED", note="ผนังก่อ ไม่ตัดเสาเอ็นหรือทับหลัง")
        rows.append(row)
    return rows


def with_ground(legs: list[Row], register: Row) -> list[Row]:
    """The register keeps the draft ground level once. Each leg needs it for its own cover."""
    ground = ((register.get("site_works") or {}).get("assumptions") or {}).get("ground_datum_m")
    return [{**leg, "ground": ground} for leg in legs]


