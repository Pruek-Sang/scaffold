"""Pure-Python Deterministic IFC4 (ISO-10303-21 STEP) Writer.

Zero native C++ dependencies (no `ifcopenshell` image bloat). Emits valid IFC4
spatial hierarchy and extruded 3D solids (`IfcWall`, `IfcOpeningElement`, `IfcDoor`,
`IfcWindow`, `IfcSlab`, `IfcColumn`, `IfcBeam`, `IfcFooting`, `IfcPile`, `IfcRoof`)
plus `Pset_ScaffoldLineage` with deterministic IFC-GUIDs (`uuid5`).
"""

from __future__ import annotations

import math
import uuid
from typing import Any

_IFC_B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def _ifc_guid(namespace_uuid: uuid.UUID, key: str) -> str:
    """Convert a deterministic UUID5 into a standard 22-character IFC compressed GUID."""
    number = uuid.uuid5(namespace_uuid, key).int
    return "".join(_IFC_B64[(number >> shift) & 63] for shift in range(126, -1, -6))


def _step_str(text: str) -> str:
    safe = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in str(text))
    return "'" + safe.replace("'", "''") + "'"


class _StepBuilder:
    def __init__(self, run_uuid: uuid.UUID) -> None:
        self.run_uuid = run_uuid
        self.lines: list[str] = []
        self._seq = 0

    def add(self, entity: str) -> int:
        self._seq += 1
        self.lines.append(f"#{self._seq}={entity};")
        return self._seq

    def guid(self, key: str) -> str:
        return _ifc_guid(self.run_uuid, key)

    def pt3(self, x: float, y: float, z: float) -> int:
        return self.add(f"IFCCARTESIANPOINT(({x:.4f},{y:.4f},{z:.4f}))")

    def pt2(self, x: float, y: float) -> int:
        return self.add(f"IFCCARTESIANPOINT(({x:.4f},{y:.4f}))")

    def dir3(self, dx: float, dy: float, dz: float) -> int:
        return self.add(f"IFCDIRECTION(({dx:.6f},{dy:.6f},{dz:.6f}))")

    def placement(
        self,
        origin: tuple[float, float, float],
        *,
        rel_to: int | None = None,
        x_dir: tuple[float, float, float] | None = None,
        z_dir: tuple[float, float, float] = (0.0, 0.0, 1.0),
    ) -> int:
        p = self.pt3(*origin)
        if x_dir is not None:
            z_d = self.dir3(*z_dir)
            x_d = self.dir3(*x_dir)
            ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p},#{z_d},#{x_d})")
        else:
            ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p},$,$)")
        rel_str = f"#{rel_to}" if rel_to is not None else "$"
        return self.add(f"IFCLOCALPLACEMENT({rel_str},#{ax})")

    def extruded_rect_shape(
        self,
        context_id: int,
        width_x: float,
        depth_y: float,
        height_z: float,
    ) -> int:
        prof = self.add(f"IFCRECTANGLEPROFILEDEF(.AREA.,$,$,{width_x:.4f},{depth_y:.4f})")
        p0 = self.pt3(0.0, 0.0, 0.0)
        ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p0},$,$)")
        z_up = self.dir3(0.0, 0.0, 1.0)
        solid = self.add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax},#{z_up},{max(0.01, height_z):.4f})")
        rep = self.add(f"IFCSHAPEREPRESENTATION(#{context_id},'Body','SweptSolid',(#{solid}))")
        return self.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")

    def extruded_polygon_shape(
        self,
        context_id: int,
        exterior_xy: list[list[float]],
        height_z: float,
        holes_xy: list[list[list[float]]] | None = None,
    ) -> int:
        pts_ext = [self.pt2(p[0], p[1]) for p in exterior_xy]
        pts_ext.append(pts_ext[0])
        outer_curve = self.add("IFCPOLYLINE((" + ",".join(f"#{i}" for i in pts_ext) + "))")

        inner_curves: list[int] = []
        for hole in holes_xy or []:
            if len(hole) < 3:
                continue
            h_pts = [self.pt2(p[0], p[1]) for p in hole]
            h_pts.append(h_pts[0])
            inner_curves.append(self.add("IFCPOLYLINE((" + ",".join(f"#{i}" for i in h_pts) + "))"))

        if inner_curves:
            inner_list = "(" + ",".join(f"#{i}" for i in inner_curves) + ")"
            prof = self.add(f"IFCARBITRARYPROFILEDEFWITHVOIDS(.AREA.,$,#{outer_curve},{inner_list})")
        else:
            prof = self.add(f"IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#{outer_curve})")

        p0 = self.pt3(0.0, 0.0, 0.0)
        ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p0},$,$)")
        z_up = self.dir3(0.0, 0.0, 1.0)
        solid = self.add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax},#{z_up},{max(0.01, height_z):.4f})")
        rep = self.add(f"IFCSHAPEREPRESENTATION(#{context_id},'Body','SweptSolid',(#{solid}))")
        return self.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")


def render_ifc4_step(scene: dict[str, Any]) -> str:
    """Serialize a compiled 3D scene graph into deterministic IFC4 STEP text."""
    lineage = scene["lineage"]
    run_id = str(lineage["design_run_id"])
    run_uuid = uuid.UUID(run_id)
    b = _StepBuilder(run_uuid)

    # ── OwnerHistory, Units (SI meters), Geometric Context ────────────────
    person = b.add("IFCPERSON($,'SCAFFOLD','Engine',$,$,$,$,$)")
    org = b.add("IFCORGANIZATION($,'SCAFFOLD BIM Platform',$,$,$)")
    p_org = b.add(f"IFCPERSONANDORGANIZATION(#{person},#{org},$)")
    app = b.add(f"IFCAPPLICATION(#{org},'2.0','SCAFFOLD-Lapin-Bridge','SCAFFOLD')")
    owner = b.add(f"IFCOWNERHISTORY(#{p_org},#{app},$,.NOCHANGE.,$,$,$,0)")

    len_unit = b.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    area_unit = b.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    vol_unit = b.add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    unit_assign = b.add(f"IFCUNITASSIGNMENT((#{len_unit},#{area_unit},#{vol_unit}))")

    wcs_origin = b.pt3(0.0, 0.0, 0.0)
    wcs_ax = b.add(f"IFCAXIS2PLACEMENT3D(#{wcs_origin},$,$)")
    geom_ctx = b.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#{wcs_ax},$)")

    # ── Spatial Hierarchy: Project -> Site -> Building -> Storeys ─────────
    proj = b.add(
        f"IFCPROJECT('{b.guid('project')}',#{owner},{_step_str(lineage['project_name'])},"
        f"{_step_str(lineage['project_code'])},$,$,$,(#{geom_ctx}),#{unit_assign})"
    )
    site_pl = b.placement((0.0, 0.0, 0.0))
    site = b.add(f"IFCSITE('{b.guid('site')}',#{owner},'Site',$,$,#{site_pl},$,$,.ELEMENT.,$,$,$,$,$)")
    bldg_pl = b.placement((0.0, 0.0, 0.0), rel_to=site_pl)
    bldg = b.add(f"IFCBUILDING('{b.guid('building')}',#{owner},{_step_str(lineage['project_name'])},$,$,#{bldg_pl},$,$,.ELEMENT.,$,$,$)")

    b.add(f"IFCRELAGGREGATES('{b.guid('agg-proj-site')}',#{owner},$,$,#{proj},(#{site}))")
    b.add(f"IFCRELAGGREGATES('{b.guid('agg-site-bldg')}',#{owner},$,$,#{site},(#{bldg}))")

    storey_entity_by_id: dict[str, int] = {}
    storey_pl_by_id: dict[str, int] = {}
    storey_elements: dict[str, list[int]] = {}
    storey_ids_list: list[int] = []

    for st in scene["storeys"]:
        sid = str(st["id"])
        st_pl = b.placement((0.0, 0.0, float(st["elevation_m"])), rel_to=bldg_pl)
        st_ent = b.add(
            f"IFCBUILDINGSTOREY('{b.guid('storey:' + sid)}',#{owner},{_step_str(st['name'])},"
            f"$,$,#{st_pl},$,$,.ELEMENT.,{float(st['elevation_m']):.4f})"
        )
        storey_entity_by_id[sid] = st_ent
        storey_pl_by_id[sid] = st_pl
        storey_elements[sid] = []
        storey_ids_list.append(st_ent)

    b.add(
        f"IFCRELAGGREGATES('{b.guid('agg-bldg-storeys')}',#{owner},$,$,#{bldg},"
        f"({','.join(f'#{i}' for i in storey_ids_list)}))"
    )
    ground_sid = str(scene["storeys"][0]["id"])
    top_sid = str(scene["storeys"][-1]["id"])

    # ── Walls ─────────────────────────────────────────────────────────────
    wall_entity_by_id: dict[str, int] = {}
    for w in scene["walls"]:
        sid = w["floor_id"] if w["floor_id"] in storey_pl_by_id else ground_sid
        sx, sy = w["start_m"]
        ex, ey = w["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / w["length_m"], (ey - sy) / w["length_m"]
        w_pl = b.placement((mx, my, 0.0), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))
        w_shape = b.extruded_rect_shape(geom_ctx, w["length_m"], w["thickness_m"], w["height_m"])
        w_ent = b.add(
            f"IFCWALL('{b.guid('wall:' + w['id'])}',#{owner},{_step_str(w['wall_type_code'])},"
            f"$,$,#{w_pl},#{w_shape},{_step_str(w['id'][:12])},.STANDARD.)"
        )
        wall_entity_by_id[w["id"]] = w_ent
        storey_elements[sid].append(w_ent)

    # ── Doors & Windows (+ IfcOpeningElement voiding host wall) ───────────
    for op in scene["openings"]:
        sid = op["floor_id"] if op["floor_id"] in storey_pl_by_id else ground_sid
        rad = math.radians(float(op["angle_deg"]))
        ux, uy = math.cos(rad), math.sin(rad)
        cx, cy = op["center_m"]
        op_pl = b.placement((cx, cy, float(op["sill_m"])), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))
        op_shape = b.extruded_rect_shape(geom_ctx, op["width_m"], op["wall_thickness_m"] + 0.02, op["height_m"])
        void_ent = b.add(
            f"IFCOPENINGELEMENT('{b.guid('void:' + op['id'])}',#{owner},{_step_str(op['code'])},"
            f"$,$,#{op_pl},#{op_shape},$,.OPENING.)"
        )
        host_ent = wall_entity_by_id.get(str(op.get("host_wall_id") or ""))
        if host_ent is not None:
            b.add(f"IFCRELVOIDSELEMENT('{b.guid('relvoid:' + op['id'])}',#{owner},$,$,#{host_ent},#{void_ent})")

        fill_shape = b.extruded_rect_shape(geom_ctx, op["width_m"], 0.06, op["height_m"])
        if op["opening_type"] == "window":
            el_ent = b.add(
                f"IFCWINDOW('{b.guid('win:' + op['id'])}',#{owner},{_step_str(op['code'])},"
                f"$,$,#{op_pl},#{fill_shape},$,{op['height_m']:.4f},{op['width_m']:.4f},.WINDOW.,.SINGLE_PANEL.,$)"
            )
        else:
            el_ent = b.add(
                f"IFCDOOR('{b.guid('door:' + op['id'])}',#{owner},{_step_str(op['code'])},"
                f"$,$,#{op_pl},#{fill_shape},$,{op['height_m']:.4f},{op['width_m']:.4f},.DOOR.,.SINGLE_SWING_LEFT.,$)"
            )
        b.add(f"IFCRELFILLSELEMENT('{b.guid('relfill:' + op['id'])}',#{owner},$,$,#{void_ent},#{el_ent})")
        storey_elements[sid].append(el_ent)

    # ── Floor Slabs (with Floor 2 stair voids) ────────────────────────────
    for sl in scene["slabs"]:
        sid = sl["floor_id"] if sl["floor_id"] in storey_pl_by_id else ground_sid
        sl_pl = b.placement((0.0, 0.0, -float(sl["thickness_m"])), rel_to=storey_pl_by_id[sid])
        sl_shape = b.extruded_polygon_shape(geom_ctx, sl["exterior_m"], sl["thickness_m"], sl.get("holes_m"))
        sl_ent = b.add(
            f"IFCSLAB('{b.guid('slab:' + sl['id'])}',#{owner},{_step_str(sl['name'])},"
            f"$,$,#{sl_pl},#{sl_shape},$,.FLOOR.)"
        )
        storey_elements[sid].append(sl_ent)

    # ── Multi-Storey Columns ──────────────────────────────────────────────
    for col in scene["columns"]:
        sid = col["floor_id"] if col["floor_id"] in storey_pl_by_id else ground_sid
        storey_elevation = next(float(s["elevation_m"]) for s in scene["storeys"] if str(s["id"]) == sid)
        c_pl = b.placement(
            (col["x_m"], col["y_m"], col["z_bottom_m"] - storey_elevation),
            rel_to=storey_pl_by_id[sid],
        )
        c_shape = b.extruded_rect_shape(geom_ctx, col["width_m"], col["depth_m"], col["height_m"])
        c_ent = b.add(
            f"IFCCOLUMN('{b.guid('col:' + col['id'])}',#{owner},{_step_str(col['label'])},"
            f"$,$,#{c_pl},#{c_shape},{_step_str(col['grid_ref'])},.COLUMN.)"
        )
        storey_elements[sid].append(c_ent)

    # ── Beams (Grade Beams & Floor 2 Beams) ───────────────────────────────
    for bm in scene["beams"]:
        sid = bm["floor_id"] if bm["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = next((float(s["elevation_m"]) for s in scene["storeys"] if s["id"] == sid), 0.0)
        sx, sy = bm["start_m"]
        ex, ey = bm["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / bm["length_m"], (ey - sy) / bm["length_m"]
        local_z_bot = float(bm["top_z_m"]) - float(bm["depth_m"]) - st_elev
        b_pl = b.placement((mx, my, local_z_bot), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))
        b_shape = b.extruded_rect_shape(geom_ctx, bm["length_m"], bm["width_m"], bm["depth_m"])
        b_ent = b.add(
            f"IFCBEAM('{b.guid('beam:' + bm['id'])}',#{owner},{_step_str(bm['code'])},"
            f"$,$,#{b_pl},#{b_shape},$,.BEAM.)"
        )
        storey_elements[sid].append(b_ent)

    # ── Foundations & Piles ───────────────────────────────────────────────
    for fnd in scene["foundations"]:
        cx, cy = fnd["center_m"]
        local_z_bot = float(fnd["top_z_m"]) - float(fnd["depth_m"])
        f_pl = b.placement((cx, cy, local_z_bot), rel_to=storey_pl_by_id[ground_sid])
        f_shape = b.extruded_rect_shape(geom_ctx, fnd["width_m"], fnd["length_m"], fnd["depth_m"])
        f_enum = "PILE_CAP" if fnd["foundation_type"] == "pile_cap" else "PAD_FOOTING"
        f_ent = b.add(
            f"IFCFOOTING('{b.guid('fnd:' + fnd['code'])}',#{owner},{_step_str(fnd['code'])},"
            f"$,$,#{f_pl},#{f_shape},$,.{f_enum}.)"
        )
        storey_elements[ground_sid].append(f_ent)

    for pl in scene["piles"]:
        p_pl = b.placement((pl["x_m"], pl["y_m"], float(pl["top_z_m"]) - float(pl["length_m"])), rel_to=storey_pl_by_id[ground_sid])
        p_shape = b.extruded_rect_shape(geom_ctx, pl["diameter_m"], pl["diameter_m"], pl["length_m"])
        p_ent = b.add(
            f"IFCPILE('{b.guid('pile:' + pl['id'])}',#{owner},{_step_str(pl['id'])},"
            f"$,$,#{p_pl},#{p_shape},$,.DRIVEN.,$)"
        )
        storey_elements[ground_sid].append(p_ent)

    # ── Roof Planes ───────────────────────────────────────────────────────
    top_elev = float(scene["storeys"][-1]["elevation_m"])
    for rp in scene["roof_planes"]:
        surface = rp.get("vertices_wcs_m")
        if surface:
            origin = surface[0]
            normal = tuple(float(value) for value in rp["normal"])
            nx, ny, nz = normal
            edge = [surface[1][i] - origin[i] for i in range(3)]
            length = math.hypot(*edge)
            ex, ey, ez = (value / length for value in edge)
            x_axis = (ex, ey, ez)
            y_axis = (ny * ez - nz * ey, nz * ex - nx * ez, nx * ey - ny * ex)
            profile = [
                [sum((point[i] - origin[i]) * axis[i] for i in range(3)) for axis in (x_axis, y_axis)]
                for point in surface
            ]
            rp_pl = b.placement(
                (origin[0], origin[1], origin[2] - top_elev),
                rel_to=storey_pl_by_id[top_sid],
                x_dir=x_axis,
                z_dir=(nx, ny, nz),
            )
        else:
            rp_pl = b.placement((0.0, 0.0, float(rp["eave_z_m"]) - top_elev), rel_to=storey_pl_by_id[top_sid])
            profile = rp["polygon_m"]
        rp_shape = b.extruded_polygon_shape(geom_ctx, profile, rp["thickness_m"])
        rp_ent = b.add(
            f"IFCROOF('{b.guid('roof:' + rp['id'])}',#{owner},{_step_str(rp['name'])},"
            f"$,$,#{rp_pl},#{rp_shape},$,.GABLE_ROOF.)"
        )
        storey_elements[top_sid].append(rp_ent)

    # ── Spatial Containment per Storey + Pset_ScaffoldLineage ─────────────
    for sid, elems in storey_elements.items():
        if elems:
            el_list = "(" + ",".join(f"#{i}" for i in elems) + ")"
            b.add(
                f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{b.guid('contain:' + sid)}',#{owner},$,$,{el_list},#{storey_entity_by_id[sid]})"
            )

    p_run = b.add(f"IFCPROPERTYSINGLEVALUE('DesignRunId',$,IFCTEXT({_step_str(run_id)}),$)")
    p_spec = b.add(f"IFCPROPERTYSINGLEVALUE('SpecId',$,IFCTEXT({_step_str(lineage['spec_id'])}),$)")
    p_ver = b.add(f"IFCPROPERTYSINGLEVALUE('CivilMethodVersion',$,IFCTEXT({_step_str(lineage['civil_method_version'])}),$)")
    pset = b.add(
        f"IFCPROPERTYSET('{b.guid('pset-lineage')}',#{owner},'Pset_ScaffoldLineage',$,(#{p_run},#{p_spec},#{p_ver}))"
    )
    b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid('rel-pset-bldg')}',#{owner},$,$,(#{bldg}),#{pset})")

    header = "\n".join(
        [
            "ISO-10303-21;",
            "HEADER;",
            "FILE_DESCRIPTION(('ViewDefinition [CoordinationView_V2.0]'),'2;1');",
            f"FILE_NAME({_step_str(lineage['project_code'] + '.ifc')},'2026-12-03T00:00:00',('SCAFFOLD'),('SCAFFOLD'),'PurePython-IFC4-Bridge','SCAFFOLD','');",
            "FILE_SCHEMA(('IFC4'));",
            "ENDSEC;",
            "DATA;",
        ]
    )
    footer = "\nENDSEC;\nEND-ISO-10303-21;\n"
    return header + "\n" + "\n".join(b.lines) + footer
