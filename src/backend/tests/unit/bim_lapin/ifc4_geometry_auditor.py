"""Strict IFC4 STEP Referential Parser & 3D Geometric Invariant Auditor.

Verifies every compiled 3D scene and emitted IFC4 STEP text against hard
architectural, structural, and openBIM invariants:
  1. Zero dangling STEP `#id` references, zero duplicate entity IDs, zero duplicate 22-char GUIDs
  2. Valid ISO-10303-21 `\\X2\\...\\X0\\` Unicode decoding (zero `?` corruption for Thai strings)
  3. Valid `IFCLOCALPLACEMENT` parent chains:
       - No cycles
       - Every `IFCOPENINGELEMENT` in `IFCRELVOIDSELEMENT` is parented to its host `IFCWALL`
       - Every `IFCDOOR` / `IFCWINDOW` in `IFCRELFILLSELEMENT` is parented to its `IFCOPENINGELEMENT`
       - Every open passage (`opening_type == "opening"`) has 0 `IFCRELFILLSELEMENT`
  4. Zero coplanar overlapping wall segments on any storey (eliminates Z-fighting)
  5. 100% opening containment inside host wall horizontal & vertical bounds
  6. Zero floating Floor-1 columns above footings (pedestal continuity)
  7. Zero roof-poking king posts or gable walls
  8. Automatic upper-storey slab void clearance for staircases
"""

from __future__ import annotations

import math
import re
from typing import Any

from shapely.geometry import Polygon

from app.services.bim_lapin.scene_compiler import _canonical_line_basis, _roof_elevation_at_xy

_ENTITY_LINE_RE = re.compile(r"^#(\d+)=([A-Z0-9_]+)\((.*)\);$")
_REF_RE = re.compile(r"#(\d+)")
_X2_RE = re.compile(r"\\X2\\([0-9A-Fa-f]+)\\X0\\")
_GUID_RE = re.compile(r"^'([0-9A-Za-z_$]{22})'")


def decode_step_unicode(raw: str) -> str:
    """Decode ISO-10303-21 `\\X2\\<hex>\\X0\\` UTF-16BE sequences back to Python unicode."""
    return _X2_RE.sub(lambda m: bytes.fromhex(m.group(1)).decode("utf-16-be"), raw)


def parse_ifc4_step(ifc_text: str) -> dict[int, tuple[str, str]]:
    """Parse all `#id=ENTITY(args);` records and assert zero syntax/reference defects."""
    assert ifc_text.startswith("ISO-10303-21;"), "Missing STEP header"
    assert "FILE_SCHEMA(('IFC4'));" in ifc_text, "Missing IFC4 schema declaration"
    assert ifc_text.rstrip().endswith("END-ISO-10303-21;"), "Missing STEP footer"

    in_data = False
    entities: dict[int, tuple[str, str]] = {}
    for line in ifc_text.splitlines():
        stripped = line.strip()
        if stripped == "DATA;":
            in_data = True
            continue
        if stripped == "ENDSEC;":
            in_data = False
            continue
        if not in_data or not stripped:
            continue
        m = _ENTITY_LINE_RE.match(stripped)
        assert m is not None, f"Malformed STEP data line: {stripped}"
        eid = int(m.group(1))
        assert eid not in entities, f"Duplicate STEP entity id #{eid}"
        entities[eid] = (m.group(2), m.group(3))

    assert entities, "IFC4 DATA section has 0 entities"

    # Verify zero dangling `#id` references and valid `\X2\...\X0\` Unicode blocks
    guids_seen: set[str] = set()
    for eid, (etype, args) in entities.items():
        # Strip quoted strings before scanning `#id` refs
        no_strings = re.sub(r"'(?:''|[^'])*'", "''", args)
        for ref_str in _REF_RE.findall(no_strings):
            ref_id = int(ref_str)
            assert ref_id in entities, f"Dangling reference #{ref_id} inside #{eid}={etype}"
        # Validate every `\X2\...\X0\` hex escape decodes cleanly
        for m_x2 in _X2_RE.finditer(args):
            hex_payload = m_x2.group(1)
            assert len(hex_payload) % 4 == 0, f"Invalid UTF-16BE hex length in #{eid}={etype}: {hex_payload}"
            bytes.fromhex(hex_payload).decode("utf-16-be")
        # Check unique 22-char IFC-GUIDs on rooted entities. A property has a name there, and a name may have 22 letters.
        m_guid = None if etype == "IFCPROPERTYSINGLEVALUE" else _GUID_RE.match(args)
        if m_guid is not None:
            g = m_guid.group(1)
            assert g not in guids_seen, f"Duplicate IFC-GUID {g} on #{eid}={etype}"
            guids_seen.add(g)

    return entities


def _split_top_level_args(args: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    in_str = False
    i = 0
    while i < len(args):
        ch = args[i]
        if ch == "'":
            cur.append(ch)
            if in_str and i + 1 < len(args) and args[i + 1] == "'":
                cur.append("'")
                i += 2
                continue
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth += 1
                cur.append(ch)
            elif ch == ")":
                depth -= 1
                cur.append(ch)
            elif ch == "," and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        else:
            cur.append(ch)
        i += 1
    if cur:
        parts.append("".join(cur).strip())
    return parts


def audit_ifc4_placement_and_void_chains(entities: dict[int, tuple[str, str]]) -> None:
    """Assert acyclic IFCLOCALPLACEMENT chains and valid Wall <- Opening <- Door/Window parenting."""
    placement_parent: dict[int, int | None] = {}
    for eid, (etype, args) in entities.items():
        if etype == "IFCLOCALPLACEMENT":
            toks = _split_top_level_args(args)
            parent_tok = toks[0]
            placement_parent[eid] = int(parent_tok[1:]) if parent_tok.startswith("#") else None

    # Acyclic placement check
    for pl_id in placement_parent:
        visited: set[int] = set()
        cur: int | None = pl_id
        while cur is not None:
            assert cur not in visited, f"Cyclic IFCLOCALPLACEMENT detected at #{cur}"
            visited.add(cur)
            cur = placement_parent.get(cur)

    def _entity_placement_id(eid: int) -> int | None:
        _, args = entities[eid]
        toks = _split_top_level_args(args)
        # ObjectPlacement is attribute index 5 on all IfcProduct subtypes
        if len(toks) > 5 and toks[5].startswith("#"):
            return int(toks[5][1:])
        return None

    # Verify every IfcRelVoidsElement parents Opening -> Host Wall placement
    for eid, (etype, args) in entities.items():
        if etype == "IFCRELVOIDSELEMENT":
            toks = _split_top_level_args(args)
            wall_id = int(toks[4][1:])
            void_id = int(toks[5][1:])
            wall_pl = _entity_placement_id(wall_id)
            void_pl = _entity_placement_id(void_id)
            assert wall_pl is not None and void_pl is not None
            assert placement_parent.get(void_pl) == wall_pl, (
                f"Void #{void_id} placement #{void_pl} is not parented to host wall #{wall_id} placement #{wall_pl}"
            )
        elif etype == "IFCRELFILLSELEMENT":
            toks = _split_top_level_args(args)
            void_id = int(toks[4][1:])
            fill_id = int(toks[5][1:])
            void_pl = _entity_placement_id(void_id)
            fill_pl = _entity_placement_id(fill_id)
            assert void_pl is not None and fill_pl is not None
            assert placement_parent.get(fill_pl) == void_pl, (
                f"Fill #{fill_id} placement #{fill_pl} is not parented to void #{void_id} placement #{void_pl}"
            )


def audit_scene_3d_invariants(scene: dict[str, Any], ifc_text: str) -> dict[str, int]:
    """Run all 3D geometric, structural, and IFC4 STEP audits on a compiled scene + IFC4 output."""
    entities = parse_ifc4_step(ifc_text)
    audit_ifc4_placement_and_void_chains(entities)

    grids = [args for kind, args in entities.values() if kind == "IFCGRID"]
    for args in grids:
        grid = _split_top_level_args(args)
        shape_type, shape = entities[int(grid[6][1:])]
        assert shape_type == "IFCPRODUCTDEFINITIONSHAPE"
        shape_id, = _REF_RE.findall(shape)
        representation_type, representation = entities[int(shape_id)]
        assert representation_type == "IFCSHAPEREPRESENTATION"
        _, identifier, geometry_type, items = _split_top_level_args(representation)
        assert (identifier, geometry_type) == ("'FootPrint'", "'GeometricCurveSet'")
        curve_set_id, = _REF_RE.findall(items)
        curve_set_type, curve_set = entities[int(curve_set_id)]
        assert curve_set_type == "IFCGEOMETRICCURVESET"
        axes = [entities[int(ref)] for group in grid[7:9] for ref in _REF_RE.findall(group)]
        assert all(kind == "IFCGRIDAXIS" for kind, _ in axes)
        axis_curves = [_split_top_level_args(axis)[1][1:] for _, axis in axes]
        assert _REF_RE.findall(curve_set) == axis_curves
        assert len(axis_curves) == len(scene["grids"])

    # 1. Zero coplanar wall overlaps on any storey (eliminates Z-fighting)
    walls = scene["walls"]
    for i in range(len(walls)):
        wi = walls[i]
        ux_i, uy_i, nx_i, ny_i, ang_i, off_i = _canonical_line_basis(
            wi["start_m"][0], wi["start_m"][1], wi["end_m"][0], wi["end_m"][1]
        )
        si0 = min(ux_i * wi["start_m"][0] + uy_i * wi["start_m"][1], ux_i * wi["end_m"][0] + uy_i * wi["end_m"][1])
        si1 = max(ux_i * wi["start_m"][0] + uy_i * wi["start_m"][1], ux_i * wi["end_m"][0] + uy_i * wi["end_m"][1])
        for j in range(i + 1, len(walls)):
            wj = walls[j]
            if wi["floor_id"] != wj["floor_id"]:
                continue
            _, _, _, _, ang_j, _ = _canonical_line_basis(
                wj["start_m"][0], wj["start_m"][1], wj["end_m"][0], wj["end_m"][1]
            )
            ang_diff = min(abs(ang_i - ang_j), math.pi - abs(ang_i - ang_j))
            if ang_diff > 0.015:
                continue
            mx_j = (wj["start_m"][0] + wj["end_m"][0]) / 2.0
            my_j = (wj["start_m"][1] + wj["end_m"][1]) / 2.0
            if abs(nx_i * mx_j + ny_i * my_j - off_i) > 0.01:
                continue
            sj0 = min(ux_i * wj["start_m"][0] + uy_i * wj["start_m"][1], ux_i * wj["end_m"][0] + uy_i * wj["end_m"][1])
            sj1 = max(ux_i * wj["start_m"][0] + uy_i * wj["start_m"][1], ux_i * wj["end_m"][0] + uy_i * wj["end_m"][1])
            overlap = min(si1, sj1) - max(si0, sj0)
            assert overlap <= 0.005, (
                f"Coplanar wall overlap ({overlap:.4f} m) on floor {wi['floor_number']}: {wi['id']} vs {wj['id']}"
            )

    # 2. 100% Opening containment inside host wall bounds + void-only check for open passages
    wall_by_id = {w["id"]: w for w in walls}
    expected_fills = 0
    for op in scene["openings"]:
        if op["opening_type"] in ("door", "window"):
            expected_fills += 1
        host = wall_by_id.get(str(op.get("host_wall_id") or ""))
        if host is None:
            continue
        pos = float(op["position_along_wall_m"])
        width = float(op["width_m"])
        sill = float(op["sill_m"])
        height = float(op["height_m"])
        assert pos >= -0.002, f"Opening {op['id']} starts outside host wall: pos={pos}"
        assert pos + width <= host["length_m"] + 0.002, (
            f"Opening {op['id']} protrudes past host wall end: {pos + width:.4f} > {host['length_m']:.4f}"
        )
        assert sill >= 0.0 and sill + height <= host["height_m"] + 0.002, (
            f"Opening {op['id']} exceeds host wall height: {sill + height:.4f} > {host['height_m']:.4f}"
        )

    rel_fills_count = sum(1 for et, _ in entities.values() if et == "IFCRELFILLSELEMENT")
    assert rel_fills_count == expected_fills, (
        f"IFCRELFILLSELEMENT count ({rel_fills_count}) != door+window count ({expected_fills}); "
        "open passages must not receive solid door leaves!"
    )

    # Exact primary structural parity: IFCCOLUMN/IFCBEAM/IFCFOOTING match scene counts 1:1
    assert sum(1 for et, _ in entities.values() if et == "IFCCOLUMN") == len(scene["columns"])
    beams = [args.rsplit(",", 1)[-1] for et, args in entities.values() if et == "IFCBEAM"]
    lintels = [part for part in scene["lintels"] if part["kind"] != "lintel_post"]
    assert sorted(beams) == [".BEAM."] * len(scene["beams"]) + [".LINTEL."] * len(lintels)
    # Each lintel, sill beam and post keeps the code and opening number of A-24.
    for part in scene["lintels"]:
        kind = "IFCMEMBER" if part["kind"] == "lintel_post" else "IFCBEAM"
        named = f",'{part['code']} {part['number']}','PRELIMINARY / {part['kind']}',"
        wanted = sum(p["kind"] == part["kind"] and p["opening_id"] == part["opening_id"] for p in scene["lintels"])
        assert sum(et == kind and named in args for et, args in entities.values()) == wanted
    assert sum(1 for et, _ in entities.values() if et == "IFCFOOTING") == len(scene["foundations"])

    # 3. Pedestal continuity: every Floor-1 column above a footing has a flush pedestal
    foundations = scene["foundations"]
    pedestals = scene.get("pedestals") or []
    if foundations and scene["columns"]:
        min_fl = min(s["floor_number"] for s in scene["storeys"])
        f1_cols = [c for c in scene["columns"] if c["floor_number"] == min_fl]
        fnd_by_code = {f["code"]: f for f in foundations}
        ped_by_xy = {(round(p["x_m"], 3), round(p["y_m"], 3)): p for p in pedestals}
        for col in f1_cols:
            # Check if any footing covers this column
            has_fnd = any(
                abs(col["x_m"] - f["center_m"][0]) <= f["width_m"] / 2.0 + 0.08
                and abs(col["y_m"] - f["center_m"][1]) <= f["length_m"] / 2.0 + 0.08
                for f in foundations
            )
            if has_fnd:
                ped = ped_by_xy.get((round(col["x_m"], 3), round(col["y_m"], 3)))
                assert ped is not None, f"Missing pedestal for Floor-1 column {col['label']} at ({col['x_m']}, {col['y_m']})"
                fnd = fnd_by_code[ped["footing_code"]]
                assert abs(ped["z_bottom_m"] - fnd["top_z_m"]) < 0.002
                assert abs(ped["z_top_m"] - col["z_bottom_m"]) < 0.002

    # 4. King posts never poke above roof soffit
    for kp in scene.get("king_posts") or []:
        z_roof = _roof_elevation_at_xy(kp["x_m"], kp["y_m"], scene["roof_planes"])
        if z_roof is not None:
            assert kp["z_top_m"] <= z_roof + 0.002, f"King post {kp['label']} pokes through roof: {kp['z_top_m']} > {z_roof}"

    # 5. Gable walls stay flush below roof soffit
    for gw in scene.get("gable_walls") or []:
        sx, sy = gw["start_m"]
        ex, ey = gw["end_m"]
        ux, uy = (ex - sx) / gw["length_m"], (ey - sy) / gw["length_m"]
        for s_pt, z_rel in gw["profile_sz_m"]:
            if z_rel <= 0.01:
                continue
            wx, wy = sx + ux * s_pt, sy + uy * s_pt
            z_roof = _roof_elevation_at_xy(wx, wy, scene["roof_planes"])
            if z_roof is not None:
                assert gw["z_bottom_m"] + z_rel <= z_roof + 0.005, (
                    f"Gable wall {gw['id']} pokes above roof at ({wx:.2f},{wy:.2f})"
                )

    # 6. Upper-storey slabs do not seal over stair flight landings/treads
    slabs_by_floor: dict[int, list[Polygon]] = {}
    for sl in scene["slabs"]:
        poly = Polygon(sl["exterior_m"], sl.get("holes_m") or [])
        if poly.is_valid:
            slabs_by_floor.setdefault(sl["floor_number"], []).append(poly)
    for st_obj in scene.get("stairs") or []:
        upper_fl = st_obj["floor_number"] + 1
        upper_slabs = slabs_by_floor.get(upper_fl) or []
        if not upper_slabs:
            continue
        # Check highest treads near upper floor don't collide solidly with upper slab interior
        for flt in st_obj.get("flights") or []:
            steps = flt.get("steps") or []
            if not steps:
                continue
            top_step = steps[-1]
            step_poly = Polygon(top_step["polygon_m"])
            if not step_poly.is_valid:
                continue
            for up_sl in upper_slabs:
                inter_area = up_sl.intersection(step_poly).area
                assert inter_area <= 0.12, (
                    f"Upper floor F{upper_fl} slab overlaps stair {st_obj['id']} top step by {inter_area:.3f} m2"
                )

    return {
        "step_entities": len(entities),
        "walls": len(walls),
        "openings": len(scene["openings"]),
        "pedestals": len(pedestals),
        "king_posts": len(scene.get("king_posts") or []),
        "gable_walls": len(scene.get("gable_walls") or []),
        "stairs": len(scene.get("stairs") or []),
    }
