"""Pure-Python Deterministic IFC4 (ISO-10303-21 STEP) Writer.

Zero native C++ dependencies (no `ifcopenshell` image bloat). Emits valid IFC4
spatial hierarchy and extruded 3D solids (`IfcSite`, `IfcGrid`, `IfcWall`,
`IfcOpeningElement`, `IfcDoor`, `IfcWindow`, `IfcSlab`, `IfcColumn`, `IfcBeam`,
`IfcFooting`, `IfcPile`, `IfcRoof`, `IfcStair`, `IfcStairFlight`, `IfcRailing`,
`IfcCovering`, `IfcSpace`) with `IfcSurfaceStyle` material colors, translucent
glazing, ISO-10303-21 `\\X2\\...\\X0\\` Thai Unicode support, and deterministic
22-character IFC-GUIDs (`uuid5`).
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
    """Encode a Python string into ISO-10303-21 STEP string literal with \\X2\\ UTF-16BE escapes."""
    out: list[str] = []
    non_ascii_buf: list[str] = []

    def _flush_non_ascii() -> None:
        if non_ascii_buf:
            hex_str = "".join(non_ascii_buf).encode("utf-16-be").hex().upper()
            out.append(f"\\X2\\{hex_str}\\X0\\")
            non_ascii_buf.clear()

    for ch in str(text):
        code = ord(ch)
        if 32 <= code < 127:
            _flush_non_ascii()
            if ch == "'":
                out.append("''")
            elif ch == "\\":
                out.append("\\\\")
            else:
                out.append(ch)
        elif code >= 127:
            non_ascii_buf.append(ch)
        else:
            _flush_non_ascii()
            out.append(" ")
    _flush_non_ascii()
    return "'" + "".join(out) + "'"


def _door_operation_enum(subtype: str, swing_side: str) -> str:
    st = subtype.lower()
    sd = swing_side.lower()
    if "slid" in st:
        return "SLIDING_TO_RIGHT" if sd == "right" else "SLIDING_TO_LEFT"
    if "double" in st:
        return "DOUBLE_DOOR_SINGLE_SWING"
    if sd == "right":
        return "SINGLE_SWING_RIGHT"
    return "SINGLE_SWING_LEFT"


def _window_partition_enum(panel_count: int) -> str:
    if panel_count >= 3:
        return "TRIPLE_PANEL_VERTICAL"
    if panel_count == 2:
        return "DOUBLE_PANEL_VERTICAL"
    return "SINGLE_PANEL"


class _StepBuilder:
    def __init__(self, run_uuid: uuid.UUID) -> None:
        self.run_uuid = run_uuid
        self.lines: list[str] = []
        self._seq = 0
        self._styles: dict[str, int] = {}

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

    def register_style(self, key: str, name: str, rgb: tuple[float, float, float], transparency: float = 0.0) -> int:
        col = self.add(f"IFCCOLOURRGB($,{rgb[0]:.3f},{rgb[1]:.3f},{rgb[2]:.3f})")
        rend = self.add(f"IFCSURFACESTYLERENDERING(#{col},{transparency:.3f},$,$,$,$,$,$,.NOTDEFINED.)")
        style = self.add(f"IFCSURFACESTYLE({_step_str(name)},.BOTH.,(#{rend}))")
        self._styles[key] = style
        return style

    def style_item(self, geom_item_id: int, style_key: str | None) -> None:
        if style_key and style_key in self._styles:
            self.add(f"IFCSTYLEDITEM(#{geom_item_id},(#{self._styles[style_key]}),$)")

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

    def extruded_rect_solid(
        self,
        width_x: float,
        depth_y: float,
        height_z: float,
        *,
        origin: tuple[float, float, float] = (0.0, 0.0, 0.0),
        style_key: str | None = None,
    ) -> int:
        prof = self.add(f"IFCRECTANGLEPROFILEDEF(.AREA.,$,$,{max(0.005, width_x):.4f},{max(0.005, depth_y):.4f})")
        p0 = self.pt3(*origin)
        ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p0},$,$)")
        z_up = self.dir3(0.0, 0.0, 1.0)
        solid = self.add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax},#{z_up},{max(0.005, height_z):.4f})")
        self.style_item(solid, style_key)
        return solid

    def extruded_rect_shape(
        self,
        context_id: int,
        width_x: float,
        depth_y: float,
        height_z: float,
        *,
        style_key: str | None = None,
    ) -> int:
        solid = self.extruded_rect_solid(width_x, depth_y, height_z, style_key=style_key)
        rep = self.add(f"IFCSHAPEREPRESENTATION(#{context_id},'Body','SweptSolid',(#{solid}))")
        return self.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")

    def extruded_circle_shape(
        self,
        context_id: int,
        radius_m: float,
        height_z: float,
        *,
        style_key: str | None = None,
    ) -> int:
        prof = self.add(f"IFCCIRCLEPROFILEDEF(.AREA.,$,$,{max(0.01, radius_m):.4f})")
        p0 = self.pt3(0.0, 0.0, 0.0)
        ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p0},$,$)")
        z_up = self.dir3(0.0, 0.0, 1.0)
        solid = self.add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax},#{z_up},{max(0.01, height_z):.4f})")
        self.style_item(solid, style_key)
        rep = self.add(f"IFCSHAPEREPRESENTATION(#{context_id},'Body','SweptSolid',(#{solid}))")
        return self.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")

    def extruded_polygon_solid(
        self,
        exterior_xy: list[list[float]],
        height_z: float,
        *,
        holes_xy: list[list[list[float]]] | None = None,
        origin: tuple[float, float, float] = (0.0, 0.0, 0.0),
        style_key: str | None = None,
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

        p0 = self.pt3(*origin)
        ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p0},$,$)")
        z_up = self.dir3(0.0, 0.0, 1.0)
        solid = self.add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax},#{z_up},{max(0.005, height_z):.4f})")
        self.style_item(solid, style_key)
        return solid

    def extruded_polygon_shape(
        self,
        context_id: int,
        exterior_xy: list[list[float]],
        height_z: float,
        holes_xy: list[list[list[float]]] | None = None,
        *,
        origin: tuple[float, float, float] = (0.0, 0.0, 0.0),
        style_key: str | None = None,
    ) -> int:
        solid = self.extruded_polygon_solid(
            exterior_xy, height_z, holes_xy=holes_xy, origin=origin, style_key=style_key
        )
        rep = self.add(f"IFCSHAPEREPRESENTATION(#{context_id},'Body','SweptSolid',(#{solid}))")
        return self.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")

    def multi_solid_shape(self, context_id: int, solids: list[int]) -> int:
        items = ",".join(f"#{s}" for s in solids)
        rep = self.add(f"IFCSHAPEREPRESENTATION(#{context_id},'Body','SweptSolid',({items}))")
        return self.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")

    def window_shape(
        self,
        context_id: int,
        width_m: float,
        height_m: float,
        frame_m: float,
        panel_count: int,
    ) -> int:
        """Build 4-sided window frame + optional central mullion + translucent glass pane."""
        f = min(frame_m, width_m * 0.20, height_m * 0.20)
        depth_frame = 0.075
        solids: list[int] = [
            # Bottom sill bar
            self.extruded_rect_solid(width_m, depth_frame, f, origin=(0.0, 0.0, 0.0), style_key="frame"),
            # Top head bar
            self.extruded_rect_solid(width_m, depth_frame, f, origin=(0.0, 0.0, height_m - f), style_key="frame"),
            # Left jamb
            self.extruded_rect_solid(
                f, depth_frame, max(0.05, height_m - 2 * f), origin=(-width_m / 2.0 + f / 2.0, 0.0, f), style_key="frame"
            ),
            # Right jamb
            self.extruded_rect_solid(
                f, depth_frame, max(0.05, height_m - 2 * f), origin=(width_m / 2.0 - f / 2.0, 0.0, f), style_key="frame"
            ),
        ]
        inner_w = max(0.05, width_m - 2 * f)
        inner_h = max(0.05, height_m - 2 * f)
        if panel_count >= 2 and inner_w > 0.35:
            mullion_w = min(0.04, f)
            solids.append(
                self.extruded_rect_solid(mullion_w, 0.055, inner_h, origin=(0.0, 0.0, f), style_key="frame")
            )
        # Translucent glass glazing pane
        solids.append(self.extruded_rect_solid(inner_w, 0.012, inner_h, origin=(0.0, 0.0, f), style_key="glass"))
        return self.multi_solid_shape(context_id, solids)

    def door_shape(
        self,
        context_id: int,
        width_m: float,
        height_m: float,
        frame_m: float,
        glazed: bool = False,
    ) -> int:
        """Build 3-sided door jamb/head frame + recessed door leaf."""
        f = min(frame_m, width_m * 0.18, height_m * 0.10)
        depth_frame = 0.095
        inner_w = max(0.05, width_m - 2 * f)
        inner_h = max(0.05, height_m - f)
        solids: list[int] = [
            # Top head frame
            self.extruded_rect_solid(width_m, depth_frame, f, origin=(0.0, 0.0, height_m - f), style_key="frame"),
            # Left jamb
            self.extruded_rect_solid(
                f, depth_frame, inner_h, origin=(-width_m / 2.0 + f / 2.0, 0.0, 0.0), style_key="frame"
            ),
            # Right jamb
            self.extruded_rect_solid(
                f, depth_frame, inner_h, origin=(width_m / 2.0 - f / 2.0, 0.0, 0.0), style_key="frame"
            ),
            # Door leaf
            self.extruded_rect_solid(
                inner_w, 0.042, inner_h, origin=(0.0, 0.0, 0.0), style_key="glass" if glazed else "door_leaf"
            ),
        ]
        return self.multi_solid_shape(context_id, solids)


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
    app = b.add(f"IFCAPPLICATION(#{org},'2.1','SCAFFOLD-Lapin-Bridge','SCAFFOLD')")
    owner = b.add(f"IFCOWNERHISTORY(#{p_org},#{app},$,.NOCHANGE.,$,$,$,0)")

    len_unit = b.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    area_unit = b.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    vol_unit = b.add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    unit_assign = b.add(f"IFCUNITASSIGNMENT((#{len_unit},#{area_unit},#{vol_unit}))")

    wcs_origin = b.pt3(0.0, 0.0, 0.0)
    wcs_ax = b.add(f"IFCAXIS2PLACEMENT3D(#{wcs_origin},$,$)")
    geom_ctx = b.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#{wcs_ax},$)")

    # ── Architectural & Structural Surface Style Palette ──────────────────
    b.register_style("wall", "Wall Plaster Warm Cream", (0.93, 0.91, 0.87), 0.0)
    b.register_style("concrete", "Reinforced Concrete Grey", (0.62, 0.64, 0.66), 0.0)
    b.register_style("roof", "Roof Slate Dark", (0.26, 0.29, 0.34), 0.0)
    b.register_style("frame", "Joinery Frame Anthracite", (0.18, 0.20, 0.23), 0.0)
    b.register_style("door_leaf", "Door Leaf Teak", (0.58, 0.40, 0.25), 0.0)
    b.register_style("glass", "Window Glazing Clear Blue", (0.58, 0.78, 0.92), 0.65)
    b.register_style("stair", "Stair Concrete Wood", (0.76, 0.72, 0.66), 0.0)
    b.register_style("ceiling", "Ceiling Gypsum White", (0.96, 0.96, 0.95), 0.0)
    b.register_style("site", "Site Lawn Ground", (0.56, 0.68, 0.48), 0.0)
    b.register_style("space", "Room Space Volume", (0.55, 0.75, 0.95), 0.92)

    # ── Spatial Hierarchy: Project -> Site (with Ground Pad) -> Building -> Storeys ──
    proj = b.add(
        f"IFCPROJECT('{b.guid('project')}',#{owner},{_step_str(lineage['project_name'])},"
        f"{_step_str(lineage['project_code'])},$,$,$,(#{geom_ctx}),#{unit_assign})"
    )
    site_pl = b.placement((0.0, 0.0, 0.0))
    site_pad = scene.get("site_pad")
    site_shape_ref = "$"
    if isinstance(site_pad, dict) and len(site_pad.get("polygon_m") or []) >= 3:
        pad_z_bot = float(site_pad["z_top_m"]) - float(site_pad["thickness_m"])
        site_shape = b.extruded_polygon_shape(
            geom_ctx,
            site_pad["polygon_m"],
            float(site_pad["thickness_m"]),
            origin=(0.0, 0.0, pad_z_bot),
            style_key="site",
        )
        site_shape_ref = f"#{site_shape}"
    site = b.add(
        f"IFCSITE('{b.guid('site')}',#{owner},'Site',$,$,#{site_pl},{site_shape_ref},$,.ELEMENT.,$,$,$,$,$)"
    )
    bldg_pl = b.placement((0.0, 0.0, 0.0), rel_to=site_pl)
    bldg = b.add(
        f"IFCBUILDING('{b.guid('building')}',#{owner},{_step_str(lineage['project_name'])},$,$,#{bldg_pl},$,$,.ELEMENT.,$,$,$)"
    )

    b.add(f"IFCRELAGGREGATES('{b.guid('agg-proj-site')}',#{owner},$,$,#{proj},(#{site}))")
    b.add(f"IFCRELAGGREGATES('{b.guid('agg-site-bldg')}',#{owner},$,$,#{site},(#{bldg}))")

    if summary := scene.get("civil_takeoff_summary"):
        mass_unit = b.add("IFCSIUNIT(*,.MASSUNIT.,.KILO.,.GRAM.)")
        volume = b.add(f"IFCQUANTITYVOLUME('NetConcreteVolume',$,#{vol_unit},{summary['total_net_concrete_m3']:.4f},$)")
        mass = b.add(f"IFCQUANTITYWEIGHT('ReinforcementMass',$,#{mass_unit},{summary['total_rebar_kg']:.2f},$)")
        area = b.add(f"IFCQUANTITYAREA('FormworkArea',$,#{area_unit},{summary['total_formwork_m2']:.4f},$)")
        quantity_set = b.add(
            f"IFCELEMENTQUANTITY('{b.guid('civil-v2-building-takeoff')}',#{owner},'SCAFFOLD_CivilV2Takeoff',"
            f"'Preliminary frozen Civil Level 2 totals','scaffold.civil_v2_rebar_takeoff/1',(#{volume},#{mass},#{area}))"
        )
        b.add(
            f"IFCRELDEFINESBYPROPERTIES('{b.guid('civil-v2-building-takeoff-rel')}',"
            f"#{owner},$,$,(#{bldg}),#{quantity_set})"
        )

    storey_entity_by_id: dict[str, int] = {}
    storey_pl_by_id: dict[str, int] = {}
    storey_elev_by_id: dict[str, float] = {}
    storey_elements: dict[str, list[int]] = {}
    storey_spaces: dict[str, list[int]] = {}
    storey_ids_list: list[int] = []

    for st in scene["storeys"]:
        sid = str(st["id"])
        elev = float(st["elevation_m"])
        st_pl = b.placement((0.0, 0.0, elev), rel_to=bldg_pl)
        st_ent = b.add(
            f"IFCBUILDINGSTOREY('{b.guid('storey:' + sid)}',#{owner},{_step_str(st['name'])},"
            f"$,$,#{st_pl},$,$,.ELEMENT.,{elev:.4f})"
        )
        storey_entity_by_id[sid] = st_ent
        storey_pl_by_id[sid] = st_pl
        storey_elev_by_id[sid] = elev
        storey_elements[sid] = []
        storey_spaces[sid] = []
        storey_ids_list.append(st_ent)

    b.add(
        f"IFCRELAGGREGATES('{b.guid('agg-bldg-storeys')}',#{owner},$,$,#{bldg},"
        f"({','.join(f'#{i}' for i in storey_ids_list)}))"
    )
    ground_sid = str(scene["storeys"][0]["id"])
    top_sid = str(scene["storeys"][-1]["id"])
    top_elev = storey_elev_by_id[top_sid]

    # ── Structural Grid (IfcGrid + IfcGridAxis) ───────────────────────────
    grids = scene.get("grids") or []
    x_grids = [g for g in grids if str(g.get("axis_direction", "X")).upper() == "X"]
    y_grids = [g for g in grids if str(g.get("axis_direction", "Y")).upper() == "Y"]
    if x_grids and y_grids:
        xs_pos = [float(g["position_m"]) for g in x_grids]
        ys_pos = [float(g["position_m"]) for g in y_grids]
        x_lo, x_hi = min(xs_pos) - 1.2, max(xs_pos) + 1.2
        y_lo, y_hi = min(ys_pos) - 1.2, max(ys_pos) + 1.2
        u_axes: list[int] = []
        v_axes: list[int] = []
        axis_curves: list[int] = []
        for gx in x_grids:
            xp = float(gx["position_m"])
            p0 = b.pt2(xp, y_lo)
            p1 = b.pt2(xp, y_hi)
            crv = b.add(f"IFCPOLYLINE((#{p0},#{p1}))")
            axis_curves.append(crv)
            u_axes.append(b.add(f"IFCGRIDAXIS({_step_str(gx['axis_label'])},#{crv},.T.)"))
        for gy in y_grids:
            yp = float(gy["position_m"])
            p0 = b.pt2(x_lo, yp)
            p1 = b.pt2(x_hi, yp)
            crv = b.add(f"IFCPOLYLINE((#{p0},#{p1}))")
            axis_curves.append(crv)
            v_axes.append(b.add(f"IFCGRIDAXIS({_step_str(gy['axis_label'])},#{crv},.T.)"))
        grid_pl = b.placement((0.0, 0.0, 0.0), rel_to=storey_pl_by_id[ground_sid])
        u_str = "(" + ",".join(f"#{i}" for i in u_axes) + ")"
        v_str = "(" + ",".join(f"#{i}" for i in v_axes) + ")"
        # The plan representation references the original axis curves so IFC viewers can draw the grid.
        curves = ",".join(f"#{curve}" for curve in axis_curves)
        curve_set = b.add(f"IFCGEOMETRICCURVESET(({curves}))")
        plan_context = b.add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('FootPrint','Model',*,*,*,*,#{geom_ctx},$,.PLAN_VIEW.,$)")
        footprint = b.add(f"IFCSHAPEREPRESENTATION(#{plan_context},'FootPrint','GeometricCurveSet',(#{curve_set}))")
        grid_shape = b.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{footprint}))")
        grid_ent = b.add(
            f"IFCGRID('{b.guid('structural-grid')}',#{owner},'Structural Grid',$,$,#{grid_pl},#{grid_shape},"
            f"{u_str},{v_str},$,.RECTANGULAR.)"
        )
        storey_elements[ground_sid].append(grid_ent)

    # ── Walls (Canonical Non-Overlapping Walls) ───────────────────────────
    wall_entity_by_id: dict[str, int] = {}
    wall_pl_by_id: dict[str, int] = {}
    for w in scene["walls"]:
        sid = w["floor_id"] if w["floor_id"] in storey_pl_by_id else ground_sid
        sx, sy = w["start_m"]
        ex, ey = w["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / w["length_m"], (ey - sy) / w["length_m"]
        w_pl = b.placement((mx, my, 0.0), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))
        w_shape = b.extruded_rect_shape(geom_ctx, w["length_m"], w["thickness_m"], w["height_m"], style_key="wall")
        w_ent = b.add(
            f"IFCWALL('{b.guid('wall:' + w['id'])}',#{owner},{_step_str(w['wall_type_code'])},"
            f"$,$,#{w_pl},#{w_shape},{_step_str(w['id'][:12])},.STANDARD.)"
        )
        wall_entity_by_id[w["id"]] = w_ent
        wall_pl_by_id[w["id"]] = w_pl
        storey_elements[sid].append(w_ent)

    # ── Doors, Windows & Open Passages (Host-Wall-Relative IfcOpeningElement) ──
    for op in scene["openings"]:
        sid = op["floor_id"] if op["floor_id"] in storey_pl_by_id else ground_sid
        host_wid = str(op.get("host_wall_id") or "")
        host_ent = wall_entity_by_id.get(host_wid)
        host_pl = wall_pl_by_id.get(host_wid)

        if host_pl is not None:
            local_x = float(op.get("local_x_on_wall_m", 0.0))
            op_pl = b.placement((local_x, 0.0, float(op["sill_m"])), rel_to=host_pl)
        else:
            rad = math.radians(float(op["angle_deg"]))
            ux, uy = math.cos(rad), math.sin(rad)
            cx, cy = op["center_m"]
            op_pl = b.placement((cx, cy, float(op["sill_m"])), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))

        # Void depth penetrates 20 mm past both wall faces for robust CSG boolean subtraction
        void_depth = float(op["wall_thickness_m"]) + 0.04
        op_shape = b.extruded_rect_shape(geom_ctx, float(op["width_m"]), void_depth, float(op["height_m"]))
        void_ent = b.add(
            f"IFCOPENINGELEMENT('{b.guid('void:' + op['id'])}',#{owner},{_step_str(op['code'])},"
            f"$,$,#{op_pl},#{op_shape},$,.OPENING.)"
        )
        if host_ent is not None:
            b.add(f"IFCRELVOIDSELEMENT('{b.guid('relvoid:' + op['id'])}',#{owner},$,$,#{host_ent},#{void_ent})")

        # Open passages (vehicle_open_front, stair_passage, archway) stay void-only!
        kind = str(op["opening_type"]).lower()
        if kind == "opening":
            continue

        fill_pl = b.placement((0.0, 0.0, 0.0), rel_to=op_pl)
        frame_m = float(op.get("frame_face_m", 0.045 if kind == "window" else 0.05))
        if kind == "window":
            panels = int(op.get("panel_count", 2))
            fill_shape = b.window_shape(geom_ctx, float(op["width_m"]), float(op["height_m"]), frame_m, panels)
            part_enum = _window_partition_enum(panels)
            el_ent = b.add(
                f"IFCWINDOW('{b.guid('win:' + op['id'])}',#{owner},{_step_str(op['code'])},"
                f"$,$,#{fill_pl},#{fill_shape},$,{float(op['height_m']):.4f},{float(op['width_m']):.4f},.WINDOW.,.{part_enum}.,$)"
            )
        else:
            fill_shape = b.door_shape(
                geom_ctx,
                float(op["width_m"]),
                float(op["height_m"]),
                frame_m,
                glazed=bool(op.get("glazed", False)),
            )
            op_enum = _door_operation_enum(str(op.get("opening_subtype") or ""), str(op.get("swing_side") or ""))
            el_ent = b.add(
                f"IFCDOOR('{b.guid('door:' + op['id'])}',#{owner},{_step_str(op['code'])},"
                f"$,$,#{fill_pl},#{fill_shape},$,{float(op['height_m']):.4f},{float(op['width_m']):.4f},.DOOR.,.{op_enum}.,$)"
            )
        b.add(f"IFCRELFILLSELEMENT('{b.guid('relfill:' + op['id'])}',#{owner},$,$,#{void_ent},#{el_ent})")
        storey_elements[sid].append(el_ent)

    # ── Floor Slabs (with Upper-Storey Stairwell Voids) ───────────────────
    for sl in scene["slabs"]:
        sid = sl["floor_id"] if sl["floor_id"] in storey_pl_by_id else ground_sid
        sl_pl = b.placement((0.0, 0.0, -float(sl["thickness_m"])), rel_to=storey_pl_by_id[sid])
        sl_shape = b.extruded_polygon_shape(
            geom_ctx, sl["exterior_m"], float(sl["thickness_m"]), sl.get("holes_m"), style_key="concrete"
        )
        sl_ent = b.add(
            f"IFCSLAB('{b.guid('slab:' + sl['id'])}',#{owner},{_step_str(sl['name'])},"
            f"$,$,#{sl_pl},#{sl_shape},$,.FLOOR.)"
        )
        storey_elements[sid].append(sl_ent)

    # ── Multi-Storey Columns, Pedestals (PED-*), and King Posts (KP-*) ────
    for col in scene["columns"]:
        sid = col["floor_id"] if col["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = storey_elev_by_id[sid]
        c_pl = b.placement((col["x_m"], col["y_m"], col["z_bottom_m"] - st_elev), rel_to=storey_pl_by_id[sid])
        c_shape = b.extruded_rect_shape(geom_ctx, col["width_m"], col["depth_m"], col["height_m"], style_key="concrete")
        c_ent = b.add(
            f"IFCCOLUMN('{b.guid('col:' + col['id'])}',#{owner},{_step_str(col['label'])},"
            f"$,$,#{c_pl},#{c_shape},{_step_str(col['grid_ref'])},.COLUMN.)"
        )
        storey_elements[sid].append(c_ent)

    for ped in scene.get("pedestals") or []:
        sid = ped["floor_id"] if ped["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = storey_elev_by_id[sid]
        p_pl = b.placement((ped["x_m"], ped["y_m"], ped["z_bottom_m"] - st_elev), rel_to=storey_pl_by_id[sid])
        p_shape = b.extruded_rect_shape(geom_ctx, ped["width_m"], ped["depth_m"], ped["height_m"], style_key="concrete")
        p_ent = b.add(
            f"IFCMEMBER('{b.guid('ped:' + ped['id'])}',#{owner},{_step_str(ped['label'])},"
            f"$,$,#{p_pl},#{p_shape},{_step_str(ped['footing_code'])},.POST.)"
        )
        storey_elements[sid].append(p_ent)

    for kp in scene.get("king_posts") or []:
        sid = kp["floor_id"] if kp["floor_id"] in storey_pl_by_id else top_sid
        st_elev = storey_elev_by_id[sid]
        k_pl = b.placement((kp["x_m"], kp["y_m"], kp["z_bottom_m"] - st_elev), rel_to=storey_pl_by_id[sid])
        k_shape = b.extruded_rect_shape(geom_ctx, kp["width_m"], kp["depth_m"], kp["height_m"], style_key="concrete")
        k_ent = b.add(
            f"IFCMEMBER('{b.guid('kp:' + kp['id'])}',#{owner},{_step_str(kp['label'])},"
            f"$,$,#{k_pl},#{k_shape},{_step_str(kp['label'])},.POST.)"
        )
        storey_elements[sid].append(k_ent)

    # ── Primary Beams (Civil V2 exact parity) + Roof Tie Beams (IFCMEMBER .CHORD.) ──
    for bm in scene["beams"]:
        sid = bm["floor_id"] if bm["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = storey_elev_by_id[sid]
        sx, sy = bm["start_m"]
        ex, ey = bm["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / bm["length_m"], (ey - sy) / bm["length_m"]
        local_z_bot = float(bm["top_z_m"]) - float(bm["depth_m"]) - st_elev
        b_pl = b.placement((mx, my, local_z_bot), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))
        b_shape = b.extruded_rect_shape(geom_ctx, bm["length_m"], bm["width_m"], bm["depth_m"], style_key="concrete")
        b_ent = b.add(
            f"IFCBEAM('{b.guid('beam:' + bm['id'])}',#{owner},{_step_str(bm['code'])},"
            f"$,$,#{b_pl},#{b_shape},$,.BEAM.)"
        )
        storey_elements[sid].append(b_ent)

    for rb in scene.get("roof_tie_beams") or []:
        sid = rb["floor_id"] if rb["floor_id"] in storey_pl_by_id else top_sid
        st_elev = storey_elev_by_id[sid]
        sx, sy = rb["start_m"]
        ex, ey = rb["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / rb["length_m"], (ey - sy) / rb["length_m"]
        local_z_bot = float(rb["top_z_m"]) - float(rb["depth_m"]) - st_elev
        rb_pl = b.placement((mx, my, local_z_bot), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))
        rb_shape = b.extruded_rect_shape(geom_ctx, rb["length_m"], rb["width_m"], rb["depth_m"], style_key="concrete")
        rb_ent = b.add(
            f"IFCMEMBER('{b.guid('beam:' + rb['id'])}',#{owner},{_step_str(rb['code'])},"
            f"$,$,#{rb_pl},#{rb_shape},$,.CHORD.)"
        )
        storey_elements[sid].append(rb_ent)

    # ── Foundations & Piles (Driven Square vs Bored Circular) ─────────────
    ground_elev = storey_elev_by_id[ground_sid]
    force_unit = b.add("IFCSIUNIT(*,.FORCEUNIT.,.KILO.,.NEWTON.)") if any(
        pad.get("actions_kn") for pad in scene["foundations"]
    ) else None
    for fnd in scene["foundations"]:
        cx, cy = fnd["center_m"]
        local_z_bot = float(fnd["top_z_m"]) - float(fnd["depth_m"]) - ground_elev
        f_pl = b.placement((cx, cy, local_z_bot), rel_to=storey_pl_by_id[ground_sid])
        f_shape = b.extruded_rect_shape(
            geom_ctx, fnd["width_m"], fnd["length_m"], fnd["depth_m"], style_key="concrete"
        )
        f_enum = "PILE_CAP" if fnd["foundation_type"] == "pile_cap" else "PAD_FOOTING"
        f_ent = b.add(
            f"IFCFOOTING('{b.guid('fnd:' + fnd['code'])}',#{owner},{_step_str(fnd['code'])},"
            f"$,$,#{f_pl},#{f_shape},$,.{f_enum}.)"
        )
        storey_elements[ground_sid].append(f_ent)
        if actions := fnd.get("actions_kn"):
            props = [
                b.add(f"IFCPROPERTYSINGLEVALUE('{label}',$,IFCFORCEMEASURE({actions[key]:.3f}),#{force_unit})")
                for key, label in (("service_p_kn", "GravityServiceForce"), ("factored_pu_kn", "GravityFactoredForce"))
                if key in actions
            ]
            refs = ",".join(f"#{prop}" for prop in props)
            action_key = f"foundation-actions:{fnd['code']}"
            ps = b.add(
                f"IFCPROPERTYSET('{b.guid(action_key)}',#{owner},'SCAFFOLD_FoundationActions',"
                f"'Preliminary gravity actions from frozen Civil Level 2',({refs}))"
            )
            b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(action_key + ':rel')}',#{owner},$,$,(#{f_ent}),#{ps})")

    for pl in scene["piles"]:
        p_pl = b.placement(
            (pl["x_m"], pl["y_m"], float(pl["top_z_m"]) - float(pl["length_m"]) - ground_elev),
            rel_to=storey_pl_by_id[ground_sid],
        )
        if str(pl.get("shape") or "square") == "circular":
            p_shape = b.extruded_circle_shape(geom_ctx, float(pl["diameter_m"]) / 2.0, float(pl["length_m"]), style_key="concrete")
            pile_enum = "BORED"
        else:
            p_shape = b.extruded_rect_shape(
                geom_ctx, float(pl["diameter_m"]), float(pl["diameter_m"]), float(pl["length_m"]), style_key="concrete"
            )
            pile_enum = "DRIVEN"
        description = (
            "'Illustrative pile length; verify against geotechnical design'"
            if pl.get("length_requires_geotechnical_input") else "$"
        )
        p_ent = b.add(
            f"IFCPILE('{b.guid('pile:' + pl['id'])}',#{owner},{_step_str(pl['id'])},"
            f"{description},$,#{p_pl},#{p_shape},$,.{pile_enum}.,$)"
        )
        storey_elements[ground_sid].append(p_ent)

    # ── Roof Planes, Ridge/Hip Cap Beams, and Gable/Mono-Pitch Closure Walls ──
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
        rp_shape = b.extruded_polygon_shape(geom_ctx, profile, float(rp["thickness_m"]), style_key="roof")
        rfam = str(rp.get("roof_family") or "gable").lower()
        r_enum = {"gable": "GABLE_ROOF", "hip": "HIP_ROOF", "mono_pitch": "SHED_ROOF", "flat": "FLAT_ROOF"}.get(
            rfam, "GABLE_ROOF"
        )
        rp_ent = b.add(
            f"IFCROOF('{b.guid('roof:' + rp['id'])}',#{owner},{_step_str(rp['name'])},"
            f"$,$,#{rp_pl},#{rp_shape},$,.{r_enum}.)"
        )
        storey_elements[top_sid].append(rp_ent)

    for rd in scene.get("roof_ridges") or []:
        p0, p1 = rd["start_m"], rd["end_m"]
        dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        rlen = math.hypot(dx, dy, dz)
        if rlen <= 0.05:
            continue
        ux, uy, uz = dx / rlen, dy / rlen, dz / rlen
        # Build right-handed frame with local X along ridge/hip and local Z nearly upward
        # Side vector = up x u
        sx_v, sy_v, sz_v = -uy, ux, 0.0
        s_mag = math.hypot(sx_v, sy_v, sz_v)
        if s_mag < 1e-6:
            z_axis = (0.0, 0.0, 1.0)
        else:
            sx_v, sy_v, sz_v = sx_v / s_mag, sy_v / s_mag, sz_v / s_mag
            # z_axis = u x s (points upward)
            z_axis = (
                uy * sz_v - uz * sy_v,
                uz * sx_v - ux * sz_v,
                ux * sy_v - uy * sx_v,
            )
        mx = (p0[0] + p1[0]) / 2.0
        my = (p0[1] + p1[1]) / 2.0
        mz = (p0[2] + p1[2]) / 2.0 - float(rd["depth_m"]) * 0.45 - top_elev
        rd_pl = b.placement((mx, my, mz), rel_to=storey_pl_by_id[top_sid], x_dir=(ux, uy, uz), z_dir=z_axis)
        rd_shape = b.extruded_rect_shape(
            geom_ctx, rlen, float(rd["width_m"]), float(rd["depth_m"]), style_key="roof"
        )
        rd_ent = b.add(
            f"IFCMEMBER('{b.guid('ridge:' + rd['id'])}',#{owner},{_step_str(rd['name'])},"
            f"$,$,#{rd_pl},#{rd_shape},$,.RAFTER.)"
        )
        storey_elements[top_sid].append(rd_ent)

    for gw in scene.get("gable_walls") or []:
        sid = gw["floor_id"] if gw["floor_id"] in storey_pl_by_id else top_sid
        st_elev = storey_elev_by_id[sid]
        sx, sy = gw["start_m"]
        ex, ey = gw["end_m"]
        ux, uy = (ex - sx) / gw["length_m"], (ey - sy) / gw["length_m"]
        t = float(gw["thickness_m"])
        # Right-handed frame: local +X=(ux,uy,0), local +Z=(uy,-ux,0) => local +Y = Z x X = (0,0,+1) UP!
        gw_pl = b.placement(
            (sx - uy * (t / 2.0), sy + ux * (t / 2.0), float(gw["z_bottom_m"]) - st_elev),
            rel_to=storey_pl_by_id[sid],
            x_dir=(ux, uy, 0.0),
            z_dir=(uy, -ux, 0.0),
        )
        gw_shape = b.extruded_polygon_shape(geom_ctx, gw["profile_sz_m"], t, style_key="wall")
        gw_ent = b.add(
            f"IFCWALL('{b.guid('gable:' + gw['id'])}',#{owner},{_step_str(gw['name'])},"
            f"$,$,#{gw_pl},#{gw_shape},$,.POLYGONAL.)"
        )
        storey_elements[sid].append(gw_ent)

    # ── 3D Staircases (IfcStair -> IfcStairFlight + IfcSlab .LANDING. + IfcRailing) ──
    for st_obj in scene.get("stairs") or []:
        sid = st_obj["floor_id"] if st_obj["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = storey_elev_by_id[sid]
        stair_pl = b.placement((0.0, 0.0, 0.0), rel_to=storey_pl_by_id[sid])
        stair_enum = "HALF_TURN_STAIR" if len(st_obj.get("flights") or []) >= 2 else "STRAIGHT_RUN_STAIR"
        stair_ent = b.add(
            f"IFCSTAIR('{b.guid('stair:' + st_obj['id'])}',#{owner},{_step_str(st_obj['name'])},"
            f"$,$,#{stair_pl},$,$,.{stair_enum}.)"
        )
        stair_parts: list[int] = []

        for flt in st_obj.get("flights") or []:
            steps = flt.get("steps") or []
            if not steps:
                continue
            step_solids = [
                b.extruded_polygon_solid(
                    step["polygon_m"],
                    float(step["thickness_m"]),
                    origin=(0.0, 0.0, float(step["z_bottom_m"]) - st_elev),
                    style_key="stair",
                )
                for step in steps
            ]
            flt_pl = b.placement((0.0, 0.0, 0.0), rel_to=stair_pl)
            flt_shape = b.multi_solid_shape(geom_ctx, step_solids)
            n_treads = len(steps)
            flt_ent = b.add(
                f"IFCSTAIRFLIGHT('{b.guid('flight:' + flt['id'])}',#{owner},{_step_str(flt['name'])},"
                f"$,$,#{flt_pl},#{flt_shape},$,{n_treads + 1},{n_treads},0.1765,0.2600,.STRAIGHT.)"
            )
            stair_parts.append(flt_ent)

        for ld in st_obj.get("landings") or []:
            ld_pl = b.placement((0.0, 0.0, float(ld["z_top_m"]) - float(ld["thickness_m"]) - st_elev), rel_to=stair_pl)
            ld_shape = b.extruded_polygon_shape(geom_ctx, ld["polygon_m"], float(ld["thickness_m"]), style_key="stair")
            ld_ent = b.add(
                f"IFCSLAB('{b.guid('landing:' + ld['id'])}',#{owner},{_step_str(ld['name'])},"
                f"$,$,#{ld_pl},#{ld_shape},$,.LANDING.)"
            )
            stair_parts.append(ld_ent)

        for rl in st_obj.get("railings") or []:
            pts = rl.get("points_m") or []
            if len(pts) < 2:
                continue
            rail_h = float(rl.get("height_m", 0.90))
            post_solids: list[int] = []
            # Vertical posts at start, midpoints, and end of handrail centerline
            step_stride = max(1, len(pts) // 4)
            post_indices = sorted(set(list(range(0, len(pts), step_stride)) + [len(pts) - 1]))
            for pi in post_indices:
                px, py, pz = pts[pi]
                post_solids.append(
                    b.extruded_rect_solid(
                        0.04, 0.04, rail_h, origin=(px, py, pz - rail_h - st_elev), style_key="frame"
                    )
                )
            # Stepped/sloped top rail segments connecting consecutive rail points
            for p_a, p_b in zip(pts, pts[1:], strict=False):
                mx, my = (p_a[0] + p_b[0]) / 2.0, (p_a[1] + p_b[1]) / 2.0
                seg_dx, seg_dy = abs(p_b[0] - p_a[0]), abs(p_b[1] - p_a[1])
                z_lo = min(p_a[2], p_b[2]) - 0.04 - st_elev
                z_hi = max(p_a[2], p_b[2]) + 0.02 - st_elev
                post_solids.append(
                    b.extruded_rect_solid(
                        max(0.05, seg_dx + 0.04),
                        max(0.05, seg_dy + 0.04),
                        max(0.05, z_hi - z_lo),
                        origin=(mx, my, z_lo),
                        style_key="frame",
                    )
                )
            rl_pl = b.placement((0.0, 0.0, 0.0), rel_to=stair_pl)
            rl_shape = b.multi_solid_shape(geom_ctx, post_solids)
            rl_ent = b.add(
                f"IFCRAILING('{b.guid('rail:' + rl['id'])}',#{owner},'Stair Handrail',"
                f"$,$,#{rl_pl},#{rl_shape},$,.GUARDRAIL.)"
            )
            stair_parts.append(rl_ent)

        if stair_parts:
            part_list = "(" + ",".join(f"#{i}" for i in stair_parts) + ")"
            b.add(
                f"IFCRELAGGREGATES('{b.guid('agg-stair:' + st_obj['id'])}',#{owner},$,$,#{stair_ent},{part_list})"
            )
        storey_elements[sid].append(stair_ent)

    # ── Top-Storey Ceiling Coverings (IfcCovering .CEILING.) ──────────────
    for cl in scene.get("ceilings") or []:
        sid = cl["floor_id"] if cl["floor_id"] in storey_pl_by_id else top_sid
        st_elev = storey_elev_by_id[sid]
        cl_pl = b.placement(
            (0.0, 0.0, float(cl["z_top_m"]) - float(cl["thickness_m"]) - st_elev),
            rel_to=storey_pl_by_id[sid],
        )
        cl_shape = b.extruded_polygon_shape(
            geom_ctx, cl["exterior_m"], float(cl["thickness_m"]), cl.get("holes_m"), style_key="ceiling"
        )
        cl_ent = b.add(
            f"IFCCOVERING('{b.guid('ceil:' + cl['id'])}',#{owner},{_step_str(cl['name'])},"
            f"$,$,#{cl_pl},#{cl_shape},$,.CEILING.)"
        )
        storey_elements[sid].append(cl_ent)

    # ── Room Volumes (IfcSpace with Thai/English Labels & Area Pset) ──────
    for sp in scene.get("spaces") or []:
        sid = sp["floor_id"] if sp["floor_id"] in storey_pl_by_id else ground_sid
        sp_pl = b.placement((0.0, 0.0, 0.0), rel_to=storey_pl_by_id[sid])
        sp_shape = b.extruded_polygon_shape(geom_ctx, sp["polygon_m"], float(sp["height_m"]), style_key="space")
        sp_ent = b.add(
            f"IFCSPACE('{b.guid('space:' + sp['id'])}',#{owner},{_step_str(sp['code'])},"
            f"{_step_str(sp['room_type'])},$,#{sp_pl},#{sp_shape},{_step_str(sp['name'])},.ELEMENT.,.INTERNAL.,0.0)"
        )
        p_area = b.add(f"IFCPROPERTYSINGLEVALUE('GrossFloorArea',$,IFCAREAMEASURE({float(sp['area_sqm']):.3f}),$)")
        p_rtype = b.add(f"IFCPROPERTYSINGLEVALUE('RoomType',$,IFCTEXT({_step_str(sp['room_type'])}),$)")
        sp_pset = b.add(
            f"IFCPROPERTYSET('{b.guid('pset-space:' + sp['id'])}',#{owner},'Pset_ScaffoldSpace',$,(#{p_area},#{p_rtype}))"
        )
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid('rel-space:' + sp['id'])}',#{owner},$,$,(#{sp_ent}),#{sp_pset})")
        storey_spaces[sid].append(sp_ent)

    # ── Spatial Containment per Storey + Space Aggregation + Lineage Pset ──
    for sid, elems in storey_elements.items():
        if elems:
            el_list = "(" + ",".join(f"#{i}" for i in elems) + ")"
            b.add(
                f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{b.guid('contain:' + sid)}',#{owner},$,$,{el_list},#{storey_entity_by_id[sid]})"
            )
    for sid, sps in storey_spaces.items():
        if sps:
            sp_list = "(" + ",".join(f"#{i}" for i in sps) + ")"
            b.add(
                f"IFCRELAGGREGATES('{b.guid('agg-spaces:' + sid)}',#{owner},$,$,#{storey_entity_by_id[sid]},{sp_list})"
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
