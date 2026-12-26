"""Read each part of an exported IFC on its own: type, name, storey and place. Compare it with the 3D scene.

A count can agree while a part is gone and only its name is left, or while two parts stand in each other's place.
The reader follows the placements and shapes of the file. It never uses the ID function of the writer.
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable
from typing import Any

import numpy as np

from tests.unit.bim_lapin.ifc4_geometry_auditor import _split_top_level_args, decode_step_unicode, parse_ifc4_step

Entities = dict[int, tuple[str, str]]
Part = tuple[str, str, float, tuple[float | None, ...]]
TOLERANCE_M = 0.002
SANITARY = {"water_closet": "TOILETPAN", "kitchen_sink": "SINK", "lavatory": "WASHHANDBASIN", "shower": "SHOWER"}
# Every part of these kinds in the file has to come from the scene.
KINDS = frozenset({
    "IFCWALL.STANDARD", "IFCOPENINGELEMENT.OPENING", "IFCDOOR.DOOR", "IFCWINDOW.WINDOW", "IFCSLAB.FLOOR",
    "IFCCOLUMN.COLUMN", "IFCBEAM.BEAM", "IFCBEAM.LINTEL", "IFCMEMBER.POST", "IFCMEMBER.CHORD", "IFCFOOTING.PAD_FOOTING",
    "IFCFOOTING.PILE_CAP", "IFCWASTETERMINAL.NOTDEFINED", *(f"IFCSANITARYTERMINAL.{k}" for k in SANITARY.values())})


def _ref(token: str) -> int | None:
    return int(token[1:]) if token.startswith("#") else None


def _numbers(token: str) -> list[float]:
    return [float(v) for v in token.strip("()").split(",")]


class _Reader:
    def __init__(self, entities: Entities) -> None:
        self.entities = entities
        self.args = {key: _split_top_level_args(args) for key, (_, args) in entities.items()}

    def frame(self, key: int | None) -> np.ndarray:
        """The 4 x 4 matrix of one IfcAxis2Placement3D."""
        matrix = np.eye(4)
        if key is None:
            return matrix
        origin, axis, side = self.args[key]
        matrix[:3, 3] = _numbers(self.args[int(origin[1:])][0])
        z = np.array(_numbers(self.args[int(axis[1:])][0])) if axis != "$" else np.array([0.0, 0.0, 1.0])
        x = np.array(_numbers(self.args[int(side[1:])][0])) if side != "$" else np.array([1.0, 0.0, 0.0])
        x = x - z * (x @ z)
        x /= np.linalg.norm(x)
        matrix[:3, 0], matrix[:3, 1], matrix[:3, 2] = x, np.cross(z, x), z
        return matrix

    def place(self, key: int | None) -> np.ndarray:
        if key is None:
            return np.eye(4)
        parent, own = self.args[key]
        return self.place(_ref(parent)) @ self.frame(_ref(own))

    def points(self, key: int) -> list[list[float]]:
        """Corner points of one shape, solid, profile or curve."""
        kind, args = self.entities[key][0], self.args[key]
        if kind == "IFCCARTESIANPOINT":
            return [(_numbers(args[0]) + [0.0])[:3]]
        if kind == "IFCRECTANGLEPROFILEDEF":
            x, y = float(args[3]) / 2, float(args[4]) / 2
            return [[-x, -y, 0.0], [x, -y, 0.0], [x, y, 0.0], [-x, y, 0.0]]
        if kind in {"IFCCIRCLEPROFILEDEF", "IFCCIRCLEHOLLOWPROFILEDEF"}:
            r = float(args[3])
            return [[-r, -r, 0.0], [r, r, 0.0], [-r, r, 0.0], [r, -r, 0.0]]
        if kind == "IFCEXTRUDEDAREASOLID":
            profile = np.array([[*p, 1.0] for p in self.points(int(args[0][1:]))])
            lift = np.array([*_numbers(self.args[int(args[2][1:])][0]), 0.0]) * float(args[3])
            both = np.vstack([profile, profile + lift]) @ self.frame(_ref(args[1])).T
            return [list(p[:3]) for p in both]
        inner = {"IFCPRODUCTDEFINITIONSHAPE": 2, "IFCSHAPEREPRESENTATION": 3, "IFCGEOMETRICCURVESET": 0, "IFCGEOMETRICSET": 0,
                 "IFCPOLYLINE": 0, "IFCARBITRARYCLOSEDPROFILEDEF": 2, "IFCARBITRARYPROFILEDEFWITHVOIDS": 2}[kind]
        return [p for ref in re.findall(r"#(\d+)", args[inner]) for p in self.points(int(ref))]


def _box(points: Iterable[Iterable[float]], *, sized: bool = True) -> tuple[float | None, ...]:
    """Middle in plan, level of the underside and the top, and the plan size."""
    rows = np.array(list(points), dtype=float)
    low, high = rows.min(axis=0), rows.max(axis=0)
    middle = (low + high) / 2
    size = high - low
    return (float(middle[0]), float(middle[1]), float(low[2]), float(high[2]),
            *((float(size[0]), float(size[1])) if sized else (None, None)))


def read_parts(ifc: str) -> list[Part]:
    """Kind, name, storey level and box of each part that belongs to ``KINDS``."""
    entities = parse_ifc4_step(ifc)
    reader = _Reader(entities)
    level: dict[int, float] = {}
    host: dict[int, int] = {}
    sets: dict[int, int] = {}
    for kind, args in entities.values():
        if kind == "IFCRELCONTAINEDINSPATIALSTRUCTURE":
            *_, parts, storey = _split_top_level_args(args)
            for ref in re.findall(r"#(\d+)", parts):
                assert int(ref) not in level, f"#{ref} stands in two storeys"
                level[int(ref)] = float(reader.args[int(storey[1:])][9])
        elif kind == "IFCRELVOIDSELEMENT":
            wall, void = _split_top_level_args(args)[-2:]
            host[int(void[1:])] = int(wall[1:])
        elif kind == "IFCRELDEFINESBYPROPERTIES":
            owners, values = _split_top_level_args(args)[-2:]
            sets.update({int(ref): int(values[1:]) for ref in re.findall(r"#(\d+)", owners)
                         if entities[int(ref)][0] == "IFCWASTETERMINAL"})
    found: list[Part] = []
    for key, (kind, _) in entities.items():
        args = reader.args[key]
        role = next((a.strip(".") for a in reversed(args) if re.fullmatch(r"\.[A-Z_]+\.", a)), "")
        if kind in {"IFCDOOR", "IFCWINDOW"}:
            role = kind[3:]
        if f"{kind}.{role}" not in KINDS or len(args) < 8:
            continue
        name = decode_step_unicode(args[2].strip("'")).replace("''", "'")
        place, shape = _ref(args[5]), _ref(args[6])
        # The place of a drain is written as two lengths as well.
        known: dict[str, str] = {}
        for ref in re.findall(r"#(\d+)", reader.args[sets[key]][4]) if key in sets else ():
            label, _, value, *_ = reader.args[int(ref)]
            known[label.strip("'")] = value
        place_xy = [float(known[k].split("(")[1].rstrip(")")) if k in known else None for k in ("PlanX", "PlanY")]
        if shape is None:
            found.append((f"{kind}.{role}", name, level.get(host.get(key, key), math.nan), (*place_xy, *(None,) * 4)))
            continue
        points = np.array([[*p, 1.0] for p in reader.points(shape)]) @ reader.place(place).T
        box = _box(points[:, :3], sized=kind not in {"IFCDOOR", "IFCWINDOW"})
        if any(p is not None and q is not None and abs(p - q) > TOLERANCE_M for p, q in zip(place_xy, box[:2], strict=True)):
            name = f"{name} (its written place is {place_xy})"
        found.append((f"{kind}.{role}", name, level.get(host.get(key, key), math.nan), box))
    return found


def _bar(start: list[float], end: list[float], width: float, low: float, high: float) -> list[list[float]]:
    length = math.dist(start, end)
    nx, ny = -(end[1] - start[1]) / length * width / 2, (end[0] - start[0]) / length * width / 2
    return [[x + s * nx, y + s * ny, z] for x, y in (start, end) for s in (-1, 1) for z in (low, high)]


def _block(x: float, y: float, width: float, depth: float, low: float, high: float) -> list[list[float]]:
    return [[x + i * width / 2, y + j * depth / 2, z] for i in (-1, 1) for j in (-1, 1) for z in (low, high)]


def scene_parts(scene: dict[str, Any]) -> list[Part]:
    """The same list from the scene, with no help from the file."""
    level = {str(s["id"]): float(s["elevation_m"]) for s in scene["storeys"]}
    ground, top = float(scene["storeys"][0]["elevation_m"]), float(scene["storeys"][-1]["elevation_m"])
    rows: list[Part] = []

    def add(kind: str, name: str, floor: Any, points: Iterable[Iterable[float]], base: float = ground, *,
            sized: bool = True) -> None:
        rows.append((kind, name, level.get(str(floor), base), _box(points, sized=sized)))

    for w in scene["walls"]:
        z = level[str(w["floor_id"])]
        add("IFCWALL.STANDARD", w["wall_type_code"], w["floor_id"],
            _bar(w["start_m"], w["end_m"], w["thickness_m"], z, z + w["height_m"]))
    walls = {w["id"] for w in scene["walls"]}
    for o in scene["openings"]:
        z = level[str(o["floor_id"])] + float(o["sill_m"])
        turn, half = math.radians(float(o["angle_deg"])), float(o["width_m"]) / 2
        (x, y), dx, dy = o["center_m"], math.cos(turn) * half, math.sin(turn) * half
        body = _bar([x - dx, y - dy], [x + dx, y + dy], float(o["wall_thickness_m"]) + 0.04, z, z + float(o["height_m"]))
        if o.get("host_wall_id") in walls:
            add("IFCOPENINGELEMENT.OPENING", o["code"], o["floor_id"], body)
        if o["opening_type"] in {"door", "window"}:
            kind = str(o["opening_type"]).upper()
            # A square window also has a sill trim that hangs below its opening.
            trim = 0.025 if kind == "WINDOW" and o["opening_subtype"] != "fixed_circular_infill" else 0.0
            add(f"IFC{kind}.{kind}", o["code"], o["floor_id"], [*body, [x, y, z - trim]], sized=False)
    for s in scene["slabs"]:
        z = level[str(s["floor_id"])]
        add("IFCSLAB.FLOOR", s["name"], s["floor_id"],
            [[x, y, h] for x, y in s["exterior_m"] for h in (z - float(s["thickness_m"]), z)])
    for name, kind, base in (("columns", "IFCCOLUMN.COLUMN", ground), ("pedestals", "IFCMEMBER.POST", ground),
                             ("king_posts", "IFCMEMBER.POST", top)):
        for c in scene.get(name) or []:
            add(kind, c["label"], c["floor_id"], _block(c["x_m"], c["y_m"], c["width_m"], c["depth_m"], c["z_bottom_m"],
                                                        c["z_bottom_m"] + c["height_m"]), base)
    for name, kind, base in (("beams", "IFCBEAM.BEAM", ground), ("roof_tie_beams", "IFCMEMBER.CHORD", top)):
        for q in scene.get(name) or []:
            add(kind, q["code"], q["floor_id"],
                _bar(q["start_m"], q["end_m"], q["width_m"], q["top_z_m"] - q["depth_m"], q["top_z_m"]), base)
    for p in scene.get("lintels") or []:
        add("IFCMEMBER.POST" if p["kind"] == "lintel_post" else "IFCBEAM.LINTEL", f"{p['code']} {p['number']}",
            p["floor_id"], _bar(p["start_m"], p["end_m"], p["width_m"], p["z_bottom_m"], p["z_bottom_m"] + p["height_m"]))
    for f in scene["foundations"]:
        kind = "PILE_CAP" if f["foundation_type"] == "pile_cap" else "PAD_FOOTING"
        add(f"IFCFOOTING.{kind}", f["code"], None,
            _block(*f["center_m"], f["width_m"], f["length_m"], f["top_z_m"] - f["depth_m"], f["top_z_m"]))
    for d in (scene.get("sanitary") or {}).get("fixtures") or []:
        kind = "IFCWASTETERMINAL.NOTDEFINED" if d["kind"] == "floor_drain" else f"IFCSANITARYTERMINAL.{SANITARY[d['kind']]}"
        z = level[str(d["floor_id"])]
        if d["profile"] is None:
            rows.append((kind, d["id"], z, (float(d["x_m"]), float(d["y_m"]), *(None,) * 4)))
            continue
        turn = math.radians(d["profile"]["rotation_deg"])
        dx, dy = (math.cos(turn) * d["profile"]["width_mm"] / 2000, math.sin(turn) * d["profile"]["width_mm"] / 2000)
        add(kind, d["id"], d["floor_id"], _bar([d["x_m"] - dx, d["y_m"] - dy], [d["x_m"] + dx, d["y_m"] + dy],
                                               d["profile"]["depth_mm"] / 1000, z, z))
    return rows


def _same(a: Part, b: Part) -> bool:
    return a[:2] == b[:2] and abs(a[2] - b[2]) < TOLERANCE_M and all(
        p is q if p is None or q is None else abs(p - q) < TOLERANCE_M for p, q in zip(a[3], b[3], strict=True))


def part_faults(scene: dict[str, Any], ifc: str) -> list[str]:
    """Each part of the scene that the file lacks or holds elsewhere, and each part that only the file holds."""
    left = read_parts(ifc)
    faults = []
    for part in scene_parts(scene):
        match = next((i for i, other in enumerate(left) if _same(part, other)), None)
        if match is None:
            faults.append(f"not in the file: {part}")
        else:
            left.pop(match)
    return faults + [f"only in the file: {part}" for part in left]


def broken_files(ifc: str) -> dict[str, str]:
    """The same file with one part wrong each time, in ways that leave every count and every name as it was."""
    rows = {m[1]: m[0] for m in re.finditer(r"^#(\d+) ?=.*;$", ifc, re.MULTILINE)}
    files = {}

    def tokens(key: str) -> tuple[str, list[str]]:
        head, args = rows[key][:-2].split("(", 1)
        return head, _split_top_level_args(args)

    def rebuild(head: str, args: list[str]) -> str:
        return f"{head}({','.join(args)});"

    for cls, role in (("IFCWALL", ".STANDARD."), ("IFCWINDOW", None), ("IFCBEAM", ".LINTEL.")):
        keys = [k for k, row in rows.items() if re.match(rf"#\d+ ?= ?{cls}\(", row) and (role is None or role in row)]
        if not keys:
            continue
        head, args = tokens(keys[0])
        files[f"{cls} without a body"] = ifc.replace(rows[keys[0]], rebuild(head, [*args[:6], "$", *args[7:]]))
        for other in keys[1:]:
            other_head, other_args = tokens(other)
            if other_args[2] != args[2]:
                files[f"two {cls} exchanged"] = ifc.replace(
                    rows[keys[0]], rebuild(head, [*args[:5], *other_args[5:7], *args[7:]])).replace(
                    rows[other], rebuild(other_head, [*other_args[:5], *args[5:7], *other_args[7:]]))
                break
    drains = [k for k, row in rows.items() if re.match(r"#\d+ ?= ?IFCWASTETERMINAL\(", row)]
    owners = {m[1]: k for k, row in rows.items() if (m := re.search(r"IFCRELDEFINESBYPROPERTIES\(.*\(#(\d+)\),#\d+\);", row))}
    if drains:
        row = rows[drains[0]]
        files["a drain of another type"] = ifc.replace(row, row.replace("IFCWASTETERMINAL", "IFCBUILDINGELEMENTPROXY", 1))
    if len(drains) > 1:
        first, second = (rows[owners[key]] for key in drains[:2])
        one, two = (re.search(r"#(\d+)\);$", row)[1] for row in (first, second))
        files["two drains with each other's data"] = ifc.replace(first, first.replace(f"#{one});", f"#{two});")).replace(
            second, second.replace(f"#{two});", f"#{one});"))
        (head, args), (other_head, other_args) = (tokens(key) for key in drains[:2])
        if "$" not in (args[6], other_args[6]):
            files["two drains exchanged"] = ifc.replace(
                rows[drains[0]], rebuild(head, [*args[:5], *other_args[5:7], *args[7:]])).replace(
                rows[drains[1]], rebuild(other_head, [*other_args[:5], *args[5:7], *other_args[7:]]))
    return files
