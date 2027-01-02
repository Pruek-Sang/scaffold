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
from datetime import datetime, timezone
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

    def extruded_profile_solid(self, part: dict[str, Any], base_z: float, style_key: str) -> int:
        ox, oy, oz = part["origin_m"]
        rux, ruy = part["run_dir_xy"]
        pts_2d = [self.pt2(float(p[0]), float(p[1])) for p in part["profile_sz_m"]]
        pts_2d.append(pts_2d[0])
        poly_id = self.add(f"IFCPOLYLINE(({','.join(f'#{i}' for i in pts_2d)}))")
        prof_id = self.add(f"IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#{poly_id})")
        # Local +X=(rux,ruy,0), +Z=(ruy,-rux,0) -> +Y = Z x X = (0,0,+1) UP!
        p0 = self.pt3(float(ox), float(oy), float(oz) - base_z)
        z_d = self.dir3(float(ruy), -float(rux), 0.0)
        x_d = self.dir3(float(rux), float(ruy), 0.0)
        ax = self.add(f"IFCAXIS2PLACEMENT3D(#{p0},#{z_d},#{x_d})")
        ext_dir = self.dir3(0.0, 0.0, 1.0)
        solid = self.add(
            f"IFCEXTRUDEDAREASOLID(#{prof_id},#{ax},#{ext_dir},{float(part['width_m']):.6f})"
        )
        self.style_item(solid, style_key)
        return solid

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
        bottom_m: float = 0.,
        style_key: str | None = None,
    ) -> int:
        prof = self.add(f"IFCCIRCLEPROFILEDEF(.AREA.,$,$,{max(0.01, radius_m):.4f})")
        p0 = self.pt3(0.0, 0.0, bottom_m)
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
        extrude_dir: tuple[float, float, float] = (0.0, 0.0, 1.0),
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
        d_mag = math.hypot(*extrude_dir)
        e_dir = (extrude_dir[0] / d_mag, extrude_dir[1] / d_mag, extrude_dir[2] / d_mag) if d_mag > 1e-9 else (0.0, 0.0, 1.0)
        z_up = self.dir3(*e_dir)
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
        extrude_dir: tuple[float, float, float] = (0.0, 0.0, 1.0),
        style_key: str | None = None,
    ) -> int:
        solid = self.extruded_polygon_solid(
            exterior_xy, height_z, holes_xy=holes_xy, origin=origin, extrude_dir=extrude_dir, style_key=style_key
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
        # Crisp exterior window sill trim (บัวขอบหน้าต่างล่าง)
        solids.append(
            self.extruded_rect_solid(width_m + 0.06, 0.14, 0.032, origin=(0.0, 0.0, -0.025), style_key="soffit")
        )
        return self.multi_solid_shape(context_id, solids)

    def round_window_shape(
        self, context_id: int, diameter_m: float, frame_m: float, wall_thickness_m: float,
    ) -> int:
        """Build a round light, its ring frame and the four opaque corners of a square opening."""
        radius = diameter_m / 2
        if not 0 < frame_m < radius:
            raise ValueError("Invalid circular infill dimensions")

        def through_wall(profile: int, depth: float, style_key: str) -> int:
            origin, normal, right = self.pt3(0.0, -depth / 2, radius), self.dir3(0.0, 1.0, 0.0), self.dir3(1.0, 0.0, 0.0)
            axis = self.add(f"IFCAXIS2PLACEMENT3D(#{origin},#{normal},#{right})")
            solid = self.add(f"IFCEXTRUDEDAREASOLID(#{profile},#{axis},#{self.dir3(0.0, 0.0, 1.0)},{depth:.4f})")
            self.style_item(solid, style_key)
            return solid

        solids = [
            through_wall(self.add(f"IFCCIRCLEPROFILEDEF(.AREA.,$,$,{radius - frame_m:.4f})"), 0.015, "glass"),
            through_wall(self.add(f"IFCCIRCLEHOLLOWPROFILEDEF(.AREA.,$,$,{radius:.4f},{frame_m:.4f})"), 0.10, "frame"),
        ]
        for sx, sz in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            arc = [(sx * radius * math.cos(step * math.pi / 32), sz * radius * math.sin(step * math.pi / 32))
                   for step in range(16, -1, -1)]
            points = [self.pt2(x, z) for x, z in [(sx * radius, sz * radius), *arc]]
            curve = self.add("IFCPOLYLINE((" + ",".join(f"#{i}" for i in [*points, points[0]]) + "))")
            solids.append(through_wall(
                self.add(f"IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#{curve})"), wall_thickness_m, "wall_ext"))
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


def _write_sanitary(
    b: _StepBuilder, data: dict[str, Any], owner: int, geom_ctx: int,
    placements: dict[str, int], elevations: dict[str, float], elements: dict[str, list[int]],
) -> None:
    """2D footprints at the storey datum are projections only. DN is not outside diameter."""
    if not data:
        return
    plan = b.add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('FootPrint','Model',*,*,*,*,#{geom_ctx},$,.PLAN_VIEW.,$)")

    def projection(points: list[tuple[float, float]], closed: bool = False) -> int:
        vertices = [b.pt2(x, y) for x, y in points]
        if closed:
            vertices.append(vertices[0])
        line = b.add("IFCPOLYLINE((" + ",".join(f"#{v}" for v in vertices) + "))")
        curves = b.add(f"IFCGEOMETRICCURVESET((#{line}))")
        return b.add(f"IFCSHAPEREPRESENTATION(#{plan},'FootPrint','GeometricCurveSet',(#{curves}))")

    def emit(
        source: dict[str, Any], cls: str, predefined: str, description: str,
        rep: int | None, fields: dict[str, Any], lengths: dict[str, float],
    ) -> None:
        sid = source["floor_id"]
        key = "sanitary:" + cls + ":" + source["id"]
        placement, shape = "$", "$"
        if rep is not None:
            placement = f"#{b.placement((0., 0., 0.), rel_to=placements[sid])}"
            shape = f"#{b.add(f'IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))')}"
        tag = _step_str(source["id"])
        entity = b.add(
            f"{cls}('{b.guid(key)}',#{owner},{tag},{_step_str(description)},$,{placement},{shape},{tag},.{predefined}.)"
        )
        elements[sid].append(entity)
        trace = {"SourceId": source["id"], "SourceModelHash": data["model_hash"],
                 "SourceStatus": source["status"], "FloorId": sid, **fields}
        props = [
            b.add(f"IFCPROPERTYSINGLEVALUE('{label}',$,IFCTEXT({_step_str(str(value))}),$)")
            for label, value in trace.items() if value is not None
        ]
        props.extend(
            b.add(f"IFCPROPERTYSINGLEVALUE('{label}',$,IFCLENGTHMEASURE({value:.6f}),$)")
            for label, value in lengths.items()
        )
        props.append(b.add("IFCPROPERTYSINGLEVALUE('ClashReady',$,IFCBOOLEAN(.F.),$)"))
        members = ",".join(f"#{prop}" for prop in props)
        pset = b.add(f"IFCPROPERTYSET('{b.guid(key + ':props')}',#{owner},'ScaffoldSanitaryCoordination',$,({members}))")
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(key + ':rel')}',#{owner},$,$,(#{entity}),#{pset})")

    kinds = {"water_closet": "TOILETPAN", "kitchen_sink": "SINK",
             "lavatory": "WASHHANDBASIN", "shower": "SHOWER"}
    for item in data["fixtures"]:
        typ = item["kind"]
        # A floor drain does not establish whether the trap is integral or separate.
        cls = "IFCWASTETERMINAL" if typ == "floor_drain" else "IFCSANITARYTERMINAL"
        if typ not in kinds and typ != "floor_drain":
            raise ValueError(f"Unsupported sanitary fixture type {typ}")
        x, y = item["x_m"], item["y_m"]
        profile = item["profile"]
        rep = None
        lengths = {"PlanX": x, "PlanY": y}
        if profile is not None:
            u, v = profile["width_mm"] / 2000, profile["depth_mm"] / 2000
            angle = math.radians(profile["rotation_deg"])
            cos, sin = math.cos(angle), math.sin(angle)
            corners = [(x + a*cos - d*sin, y + a*sin + d*cos)
                       for a, d in ((-u, -v), (u, -v), (u, v), (-u, v))]
            rep = projection(corners, True)
            lengths.update(EnvelopeWidth=2*u, EnvelopeDepth=2*v)
        emit(item, cls, kinds.get(typ, "NOTDEFINED"), "Plan anchor only. Host, outlet and mounting level pending.",
             rep, {"FixtureType": typ, "RoomId": item["room_id"], "GeometryEvidence": "plan_envelope" if profile else "xy_only",
                   "ProfileId": profile["profile_id"] if profile else None}, lengths)

    for pipe in data["pipes"]:
        pts = pipe["points"]
        rep = None
        evidence = "path_unavailable"
        if pts and pipe["basis"] == "source_xyz_centerline":
            height = elevations[pipe["floor_id"]]
            ids = [b.pt3(x, y, z - height) for x, y, z in pts]
            axis = b.add("IFCPOLYLINE((" + ",".join(f"#{i}" for i in ids) + "))")
            rep = b.add(f"IFCSHAPEREPRESENTATION(#{geom_ctx},'Axis','Curve3D',(#{axis}))")
            evidence = "source_xyz_centerline"
        elif pts:
            rep = projection([(x, y) for x, y, _ in pts])
            evidence = "plan_projection_only"
        measure = "PlanLength" if pipe["basis"] == "plan_projection_only" else "CentrelineLength"
        emit(pipe, "IFCPIPESEGMENT", "NOTDEFINED", f"{evidence}. No physical envelope or clearance approval.",
             rep, {"System": pipe["system"], "Material": pipe["material"], "SourceSlopeLabel": pipe["slope"],
                   "FixtureId": pipe["fixture_id"], "PersistedId": pipe["source_id"], "PrintedMark": pipe.get("mark"),
                   "LengthBasis": pipe["basis"], "MissingZCount": pipe["missing_z"], "GeometryEvidence": evidence},
             {"NominalDiameter": pipe["dn_mm"] / 1000, measure: pipe["length_m"]})


def _write_coordination_routes(
    b: _StepBuilder, scene: dict[str, Any], owner: int, context: int,
    placements: dict[str, int], levels: dict[str, float], elements: dict[str, list[int]],
) -> None:
    """Only measured axes, labelled anchors and outdoor units of catalogue size. No invented pipe walls or fittings."""
    def emit(row: dict[str, Any], kind: str) -> None:
        uid, sid = row["id"], row["floor_id"]
        key = f"coordination:{kind}:{uid}"
        tag = _step_str(uid)
        fields = {"SourceId": uid, "FloorId": sid, "DesignRunId": scene["lineage"]["design_run_id"],
                  "SourceStatus": "PRELIMINARY", "RouteKind": kind}
        spec_id = scene["lineage"].get("spec_id")
        if spec_id:
            fields["SpecId"] = str(spec_id)
        lengths: dict[str, float] = {}
        if kind == "cooling":
            fields.update(System=row["system"], OutdoorUnit=row["unit_id"])
        elif kind == "communication":
            fields.update(System=row["system"], PointId=row["point_id"],
                          Cables=f"{row['cables']} x Cat6" if row["cables"] else "Fibre of the provider")
        elif kind != "conduit":
            fields.update(SourceModelHash=scene["sanitary"]["model_hash"], System=row["system"],
                          SiteStatus=scene["site_status"])
        if kind == "anchor":
            # A coordination point, not a product or an additional priced terminal.
            name = _step_str(row["name"])
            origin = (row["x_m"], row["y_m"], row["level_m"] - levels[sid])
            point = b.pt3(0., 0., 0.)
            geometry = b.add(f"IFCGEOMETRICSET((#{point}))")
            rep = b.add(f"IFCSHAPEREPRESENTATION(#{context},'Reference','GeometricSet',(#{geometry}))")
            fields["AnchorKind"] = row["kind"]
            fields["AnchorRole"] = "REFERENCE_ONLY"
            if row.get("level_out_m") is not None:
                lengths["OutletElevationWCS"] = row["level_out_m"]
            if row.get("segment_id"):
                fields["ConnectedSegmentId"] = row["segment_id"]
            cls, tail = "IFCANNOTATION", ""
        else:
            origin = (0., 0., 0.)
            ids = [b.pt3(x, y, z - levels[sid]) for x, y, z in row["points"]]
            geometry = b.add("IFCPOLYLINE((" + ",".join(f"#{i}" for i in ids) + "))")
            rep = b.add(f"IFCSHAPEREPRESENTATION(#{context},'Axis','Curve3D',(#{geometry}))")
            name = _step_str("Preliminary centreline only. Nominal size, not a clearance envelope.")
            fields.update(FromId=row["from"], ToId=row["to"], GeometryEvidence=row["basis"])
            # CentrelineLength is the indoor sanitary register used by the existing takeoff.
            lengths["NominalDiameter"] = row["dn_mm"] / 1000
            overhead = row["basis"] == "provider_line_from_lot_boundary"
            lengths["CableLength" if overhead else {
                "conduit": "ConduitLength", "cooling": "CoolingPipeLength",
                "communication": "ConduitLength"}.get(kind, "SitePipeLength")] = row["length_m"]
            if "liquid_mm" in row:
                lengths["LiquidLineDiameter"] = row["liquid_mm"] / 1000
            if kind == "conduit":
                fields.update(CircuitId=row["circuit_id"], System=row["layer"], Conductors=str(row["conductors"]),
                              ConductorBasis="PEAK_ON_LEG")
                if "shared" in row:
                    fields["SharedLeg"] = "YES" if row["shared"] else "NO"
                cls, tail = "IFCCABLECARRIERSEGMENT", f",{tag},.CONDUITSEGMENT."
            elif kind == "communication":
                cls, tail = (("IFCCABLESEGMENT", f",{tag},.CABLESEGMENT.") if overhead
                             else ("IFCCABLECARRIERSEGMENT", f",{tag},.CONDUITSEGMENT."))
            else:
                cls, tail = "IFCPIPESEGMENT", f",{tag},.NOTDEFINED."
                if row.get("material"):
                    fields["Material"] = row["material"]
        placement = b.placement(origin, rel_to=placements[sid])
        shape = b.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")
        entity = b.add(f"{cls}('{b.guid(key)}',#{owner},{tag},{name},$,#{placement},#{shape}{tail})")
        elements[sid].append(entity)
        props = [b.add(f"IFCPROPERTYSINGLEVALUE('{k}',$,IFCTEXT({_step_str(v)}),$)") for k, v in fields.items()]
        props.extend(b.add(f"IFCPROPERTYSINGLEVALUE('{k}',$,IFCLENGTHMEASURE({v:.6f}),$)") for k, v in lengths.items())
        props.append(b.add("IFCPROPERTYSINGLEVALUE('ClashReady',$,IFCBOOLEAN(.F.),$)"))
        refs = ",".join(f"#{p}" for p in props)
        pset = b.add(f"IFCPROPERTYSET('{b.guid(key + ':props')}',#{owner},'ScaffoldRoute',$,({refs}))")
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(key + ':rel')}',#{owner},$,$,(#{entity}),#{pset})")

    for name, kind in (("electrical_routes", "conduit"), ("site_routes", "site"), ("site_nodes", "anchor"),
                       ("cooling_routes", "cooling"), ("communication_routes", "communication")):
        for row in scene.get(name, []):
            emit(row, kind)
    for unit in scene.get("cooling_units", []):
        sid, key = unit["floor_id"], f"cooling:{unit['id']}"
        placement = b.placement((0., 0., unit["z_m"] - levels[sid]), rel_to=placements[sid])
        body = b.extruded_polygon_shape(context, unit["footprint_m"], unit["height_m"])
        entity = b.add(
            f"IFCCONDENSER('{b.guid(key)}',#{owner},{_step_str(unit['id'])},"
            f"{_step_str('Outdoor unit of a split air conditioner. Catalogue size, preliminary place.')},"
            f"{_step_str(unit['model'])},#{placement},#{body},{_step_str(unit['id'])},.AIRCOOLED.)")
        elements[sid].append(entity)
        details = {"SourceId": unit["id"], "RoomId": unit["room_id"], "EquipmentModel": unit["model"],
                   "DesignRunId": unit["design_run_id"], "SourceStatus": unit["status"]}
        props = [b.add(f"IFCPROPERTYSINGLEVALUE('{k}',$,IFCTEXT({_step_str(v)}),$)") for k, v in details.items()]
        refs = ",".join(f"#{p}" for p in props)
        pset = b.add(f"IFCPROPERTYSET('{b.guid(key + ':props')}',#{owner},'ScaffoldCooling',$,({refs}))")
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(key + ':rel')}',#{owner},$,$,(#{entity}),#{pset})")
    # A place to coordinate, without a body, because no product is selected.
    products = {"data_tv": ("IFCOUTLET", "DATAOUTLET"), "wifi": ("IFCCOMMUNICATIONSAPPLIANCE", "NETWORKAPPLIANCE"),
                "cctv": ("IFCAUDIOVISUALAPPLIANCE", "CAMERA"), "rack": ("IFCCOMMUNICATIONSAPPLIANCE", "NOTDEFINED"),
                "entry": ("IFCJUNCTIONBOX", "DATA")}
    for spot in scene.get("communication_points", []):
        sid, key = spot["floor_id"], f"communication:{spot['id']}"
        cls, kind = products[spot["kind"]]
        placement = b.placement((spot["x_m"], spot["y_m"], spot["z_m"] - levels[sid]), rel_to=placements[sid])
        point = b.pt3(0., 0., 0.)
        geometry = b.add(f"IFCGEOMETRICSET((#{point}))")
        rep = b.add(f"IFCSHAPEREPRESENTATION(#{context},'Reference','GeometricSet',(#{geometry}))")
        shape = b.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")
        tag = _step_str(spot["id"])
        entity = b.add(
            f"{cls}('{b.guid(key)}',#{owner},{tag},{_step_str('Preliminary place. No product is selected.')},"
            f"$,#{placement},#{shape},{tag},.{kind}.)")
        elements[sid].append(entity)
        details = {"SourceId": spot["id"], "RoomId": spot["room_id"], "PointKind": spot["kind"],
                   "DesignRunId": spot["design_run_id"], "SourceStatus": spot["status"]}
        props = [b.add(f"IFCPROPERTYSINGLEVALUE('{k}',$,IFCTEXT({_step_str(v)}),$)") for k, v in details.items()]
        refs = ",".join(f"#{p}" for p in props)
        pset = b.add(f"IFCPROPERTYSET('{b.guid(key + ':props')}',#{owner},'ScaffoldCommunication',$,({refs}))")
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(key + ':rel')}',#{owner},$,$,(#{entity}),#{pset})")


def _validate_ceiling_hosts(scene: dict[str, Any]) -> None:
    """Reject broken bindings before assigning local placements to measured boards."""
    floors = {row["id"] for row in scene.get("storeys", [])}
    rooms = {row["room_id"]: row["floor_id"] for row in scene.get("spaces", []) if "room_id" in row}
    beams = {row["id"] for key in ("beams", "ceiling_roof_beams") for row in scene.get(key) or []}
    seen: set[str] = set()
    owners: dict[str, tuple[str, str]] = {}
    for part in scene.get("ceilings") or []:
        if "room_id" not in part and "finish_id" not in part:
            continue  # Older unmeasured coverings have no room-linked property set.
        key = part["id"]
        room, floor = part.get("room_id"), part.get("floor_id")
        finish = part.get("finish_id", key)
        if not room or floor not in floors or rooms.get(room) != floor:
            raise ValueError(f"Ceiling part {key} has no matching room {room} on storey {floor}")
        if key in seen or owners.setdefault(finish, (room, floor)) != (room, floor):
            raise ValueError(f"Ceiling part {key} has a duplicate ID or conflicting finish {finish}")
        seen.add(key)
        if part.get("part") in ("drop", "return") and part.get("beam_id") not in beams:
            raise ValueError(f"Ceiling part {key} has no supporting beam {part.get('beam_id')}")


def ifc_source_utc(source_time: datetime | None) -> datetime | None:
    """Normalize the immutable run timestamp. Standalone scenes may have no run clock."""
    if source_time is None:
        return None
    if source_time.tzinfo is None:
        return source_time.replace(tzinfo=timezone.utc)
    return source_time.astimezone(timezone.utc)


def _sloped_profile(
    surface: list[list[float]], normal: list[float],
) -> tuple[list[list[float]], tuple[float, float, float], tuple[float, float, float]]:
    """Outline of a sloped face in its own plane, with the two axes of that plane."""
    origin = surface[0]
    nx, ny, nz = (float(value) for value in normal)
    edge = [surface[1][i] - origin[i] for i in range(3)]
    length = math.hypot(*edge)
    ex, ey, ez = (value / length for value in edge)
    x_axis = (ex, ey, ez)
    y_axis = (ny * ez - nz * ey, nz * ex - nx * ez, nx * ey - ny * ex)
    profile = [[sum((point[i] - origin[i]) * axis[i] for i in range(3)) for axis in (x_axis, y_axis)] for point in surface]
    return profile, x_axis, y_axis


def render_ifc4_step(scene: dict[str, Any], *, source_time: datetime | None = None) -> str:
    """Serialize a compiled 3D scene graph into deterministic IFC4 STEP text."""
    _validate_ceiling_hosts(scene)
    lineage = scene["lineage"]
    run_id = str(lineage["design_run_id"])
    run_uuid = uuid.UUID(run_id)
    b = _StepBuilder(run_uuid)
    stamp = ifc_source_utc(source_time)
    file_time = stamp.isoformat(timespec="seconds") if stamp is not None else ""
    created = int(stamp.timestamp()) if stamp is not None else 0

    # ── OwnerHistory, Units (SI meters), Geometric Context ────────────────
    person = b.add("IFCPERSON($,'SCAFFOLD','Engine',$,$,$,$,$)")
    org = b.add("IFCORGANIZATION($,'SCAFFOLD BIM Platform',$,$,$)")
    p_org = b.add(f"IFCPERSONANDORGANIZATION(#{person},#{org},$)")
    app = b.add(f"IFCAPPLICATION(#{org},'2.1','SCAFFOLD-Lapin-Bridge','SCAFFOLD')")
    owner = b.add(f"IFCOWNERHISTORY(#{p_org},#{app},$,.NOCHANGE.,$,$,$,{created})")

    len_unit = b.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    area_unit = b.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    vol_unit = b.add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    unit_assign = b.add(f"IFCUNITASSIGNMENT((#{len_unit},#{area_unit},#{vol_unit}))")

    wcs_origin = b.pt3(0.0, 0.0, 0.0)
    wcs_ax = b.add(f"IFCAXIS2PLACEMENT3D(#{wcs_origin},$,$)")
    geom_ctx = b.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#{wcs_ax},$)")

    # ── Architectural & Structural Surface Style Palette (P3-02 Residential Warm Palette) ──
    b.register_style("wall", "Wall Plaster Warm Cream", (0.94, 0.93, 0.90), 0.0)
    b.register_style("wall_ext", "Exterior Plaster Warm Ivory", (0.94, 0.93, 0.90), 0.0)
    b.register_style("wall_int", "Interior Plaster Off-White", (0.96, 0.95, 0.93), 0.0)
    b.register_style("col_plastered", "Plastered Column Ivory", (0.91, 0.90, 0.87), 0.0)
    b.register_style("slab_interior", "Interior Floor Finish Warm", (0.86, 0.83, 0.78), 0.0)
    b.register_style("slab_carport", "Carport Concrete Paver", (0.68, 0.70, 0.72), 0.0)
    b.register_style("trim_band", "Architectural Trim Band", (0.80, 0.78, 0.74), 0.0)
    b.register_style("parapet_cap", "Parapet Metal Coping", (0.22, 0.25, 0.29), 0.0)
    b.register_style("concrete", "Reinforced Concrete Grey", (0.62, 0.64, 0.66), 0.0)
    b.register_style("roof", "Roof Slate Dark", (0.26, 0.29, 0.34), 0.0)
    b.register_style("frame", "Joinery Frame Anthracite", (0.18, 0.20, 0.23), 0.0)
    b.register_style("door_leaf", "Door Leaf Teak", (0.58, 0.40, 0.25), 0.0)
    b.register_style("glass", "Window Glazing Clear Blue", (0.58, 0.78, 0.92), 0.65)
    b.register_style("stair", "Stair RC Waist Plaster", (0.86, 0.84, 0.80), 0.0)
    b.register_style("stair_wood", "Stair Tread Warm Oak", (0.62, 0.44, 0.28), 0.0)
    b.register_style("ceiling", "Ceiling Gypsum White", (0.96, 0.96, 0.95), 0.0)
    b.register_style("soffit", "Eave Soffit Warm Trim", (0.86, 0.82, 0.75), 0.0)
    b.register_style("furn_wood", "Furniture Warm Oak", (0.64, 0.46, 0.30), 0.0)
    b.register_style("furn_fabric", "Furniture Fabric Taupe", (0.48, 0.52, 0.56), 0.0)
    b.register_style("furn_bedding", "Furniture Bedding Ivory", (0.92, 0.90, 0.86), 0.0)
    b.register_style("furn_ceramic", "Sanitary Ceramic White", (0.95, 0.96, 0.97), 0.0)
    b.register_style("furn_counter", "Countertop Stone Warm", (0.78, 0.76, 0.72), 0.0)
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
        w_style = "wall_ext" if w.get("is_exterior") else "wall_int"
        w_shape = b.extruded_rect_shape(geom_ctx, w["length_m"], w["thickness_m"], w["height_m"], style_key=w_style)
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
        number = _step_str(op["number"]) if op.get("number") else "$"
        if kind == "window":
            panels = int(op.get("panel_count", 2))
            subtype = str(op.get("opening_subtype") or "")
            if subtype == "fixed_circular_infill":
                panels = 1
                fill_shape = b.round_window_shape(
                    geom_ctx, float(op["width_m"]), frame_m, float(op["wall_thickness_m"]))
            else:
                fill_shape = b.window_shape(geom_ctx, float(op["width_m"]), float(op["height_m"]), frame_m, panels)
            part_enum = _window_partition_enum(panels)
            el_ent = b.add(
                f"IFCWINDOW('{b.guid('win:' + op['id'])}',#{owner},{_step_str(op['code'])},"
                f"$,{_step_str(subtype) if subtype else '$'},#{fill_pl},#{fill_shape},{number},{float(op['height_m']):.4f},{float(op['width_m']):.4f},.WINDOW.,.{part_enum}.,$)"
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
                f"$,$,#{fill_pl},#{fill_shape},{number},{float(op['height_m']):.4f},{float(op['width_m']):.4f},.DOOR.,.{op_enum}.,$)"
            )
        b.add(f"IFCRELFILLSELEMENT('{b.guid('relfill:' + op['id'])}',#{owner},$,$,#{void_ent},#{el_ent})")
        storey_elements[sid].append(el_ent)

    # ── Floor Slabs (with Upper-Storey Stairwell Voids) ───────────────────
    for sl in scene["slabs"]:
        sid = sl["floor_id"] if sl["floor_id"] in storey_pl_by_id else ground_sid
        sl_pl = b.placement((0.0, 0.0, -float(sl["thickness_m"])), rel_to=storey_pl_by_id[sid])
        sl_shape = b.extruded_polygon_shape(
            geom_ctx, sl["exterior_m"], float(sl["thickness_m"]), sl.get("holes_m"),
            style_key=str(sl.get("style_key") or "slab_interior"),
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
        c_shape = b.extruded_rect_shape(geom_ctx, col["width_m"], col["depth_m"], col["height_m"], style_key="col_plastered")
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

    # Lintels, sill beams and stiffener posts of A-24. They stand inside the wall, as the columns do.
    for part in scene.get("lintels") or []:
        sid = part["floor_id"] if part["floor_id"] in storey_pl_by_id else ground_sid
        (sx, sy), (ex, ey) = part["start_m"], part["end_m"]
        l_pl = b.placement(((sx + ex) / 2.0, (sy + ey) / 2.0, part["z_bottom_m"] - storey_elev_by_id[sid]),
                           rel_to=storey_pl_by_id[sid],
                           x_dir=((ex - sx) / part["length_m"], (ey - sy) / part["length_m"], 0.0))
        l_shape = b.extruded_rect_shape(geom_ctx, part["length_m"], part["width_m"], part["height_m"], style_key="concrete")
        part_class, role = ("IFCMEMBER", "POST") if part["kind"] == "lintel_post" else ("IFCBEAM", "LINTEL")
        l_ent = b.add(
            f"{part_class}('{b.guid(part['id'])}',#{owner},{_step_str(part['code'] + ' ' + part['number'])},"
            f"{_step_str('PRELIMINARY / ' + part['kind'])},$,#{l_pl},#{l_shape},{_step_str(part['number'])},.{role}.)"
        )
        storey_elements[sid].append(l_ent)
        refs = ",".join(f"#{b.add(f'IFCPROPERTYSINGLEVALUE({_step_str(name)},$,IFCLABEL({_step_str(str(value))}),$)')}"
                        for name, value in (("Opening", part["number"]), ("Bars", part["bars"] or "-"),
                                            ("Links", part["links"] or "-"), ("Review", ", ".join(part["checks"]) or "-")))
        l_set = b.add(f"IFCPROPERTYSET('{b.guid('pset:' + part['id'])}',#{owner},'SCAFFOLD_Lintel',$,({refs}))")
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid('pset-rel:' + part['id'])}',#{owner},$,$,(#{l_ent}),#{l_set})")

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
        if pile_enum == "DRIVEN":
            # The square solid only locates the pile. No flange/web dimensions
            # are available for a physical section or a concrete takeoff.
            assumed_type = pl.get("assumed_pile_type")
            labels = {
                "PileType": assumed_type or "UNSPECIFIED",
                "TypeStatus": "ASSUMED" if assumed_type else "UNCONFIRMED",
                "GeometryRole": "ENVELOPE_ONLY",
                "SectionStatus": "HOLD",
            }
            props = [
                b.add(f"IFCPROPERTYSINGLEVALUE('{key}',$,IFCLABEL({_step_str(value)}),$)")
                for key, value in labels.items()
            ]
            props.extend(
                b.add(f"IFCPROPERTYSINGLEVALUE('{key}',$,IFCLENGTHMEASURE({float(pl['diameter_m']):.6f}),$)")
                for key in ("EnvelopeWidth", "EnvelopeDepth")
            )
            refs = ",".join(f"#{prop}" for prop in props)
            key = "pile-envelope:" + pl["id"]
            ps = b.add(
                f"IFCPROPERTYSET('{b.guid(key)}',#{owner},'SCAFFOLD_PileEnvelope',"
                f"'Outer envelope only. Verify section with engineer and manufacturer.',({refs}))"
            )
            b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(key + ':rel')}',#{owner},$,$,(#{p_ent}),#{ps})")

    # ── Roof assemblies and their individual covering plates ──
    roof_plates_by_group: dict[tuple[str, str, str, str], list[int]] = {}
    for rp in scene["roof_planes"]:
        roof_sid = str(rp.get("floor_id") or top_sid)
        if roof_sid not in storey_pl_by_id:
            raise ValueError(f"Roof {rp['id']} has an unknown source storey")
        roof_floor_z = storey_elev_by_id[roof_sid]
        surface = rp.get("vertices_wcs_m")
        extrude_dir = (0.0, 0.0, 1.0)
        extrude_depth = float(rp["thickness_m"])
        if surface:
            profile, x_axis, y_axis = _sloped_profile(surface, rp["normal"])
            origin, (nx, ny, nz) = surface[0], (float(value) for value in rp["normal"])
            rp_pl = b.placement(
                (origin[0], origin[1], origin[2] - roof_floor_z),
                rel_to=storey_pl_by_id[roof_sid],
                x_dir=x_axis,
                z_dir=(nx, ny, nz),
            )
            # Extrude vertically in WCS (+Z projected into local roof plane) so adjacent hip/gable faces
            # miter cleanly edge-to-edge along ridges & hips with plumb vertical eaves (zero corner notches).
            if nz > 0.15:
                extrude_dir = (x_axis[2], y_axis[2], nz)
                extrude_depth = float(rp["thickness_m"]) / nz
        else:
            rp_pl = b.placement((0.0, 0.0, float(rp["eave_z_m"]) - roof_floor_z), rel_to=storey_pl_by_id[roof_sid])
            profile = rp["polygon_m"]
        rp_shape = b.extruded_polygon_shape(
            geom_ctx, profile, extrude_depth, extrude_dir=extrude_dir, style_key="roof"
        )
        rfam = str(rp.get("roof_family") or "gable").lower()
        r_enum = {"gable": "GABLE_ROOF", "hip": "HIP_ROOF", "mono_pitch": "SHED_ROOF", "flat": "FLAT_ROOF"}.get(
            rfam, "GABLE_ROOF"
        )
        # A pitched covering panel is a plate. A floor-slab authoring conversion
        # flattens the native body in consumers that only support horizontal slabs.
        plate = b.add(
            f"IFCPLATE('{b.guid('roof-slab:' + rp['id'])}',#{owner},{_step_str(rp['name'])},"
            f"$,$,#{rp_pl},#{rp_shape},$,.SHEET.)"
        )
        source_id = str(rp.get("plane_id") or rp["id"])
        plane_label = str(rp.get("plane_label") or "R1")
        group_key = (source_id, plane_label, r_enum, roof_sid)
        roof_plates_by_group.setdefault(group_key, []).append(plate)

    for (source_id, plane_label, r_enum, roof_sid), child_plates in sorted(roof_plates_by_group.items()):
        roof_parent_pl = b.placement((0.0, 0.0, 0.0), rel_to=storey_pl_by_id[roof_sid])
        roof_parent = b.add(
            f"IFCROOF('{b.guid('roof-parent:' + source_id)}',#{owner},{_step_str('Roof ' + plane_label)},"
            f"$,$,#{roof_parent_pl},$,$,.{r_enum}.)"
        )
        storey_elements[roof_sid].append(roof_parent)
        refs = ",".join(f"#{cid}" for cid in child_plates)
        b.add(
            f"IFCRELAGGREGATES('{b.guid('roof-agg:' + source_id)}',#{owner},$,$,#{roof_parent},({refs}))"
        )

    for part in scene.get("roof_details") or []:
        sid = part["floor_id"]
        px, py, pz = part["origin_m"]
        origin = (px, py, pz - storey_elev_by_id[sid])
        if part["kind"] == "rain_pipe":
            dx, dy, dz = part["direction"]
            horizontal = math.hypot(dx, dy)
            normal = (-dy / horizontal, dx / horizontal, 0.) if horizontal else (1., 0., 0.)
            pl = b.placement(origin, rel_to=storey_pl_by_id[sid], x_dir=normal, z_dir=(dx, dy, dz))
            shape = b.extruded_circle_shape(geom_ctx, part["radius_m"], part["length_m"], style_key="frame")
            cls, typ = "IFCPIPESEGMENT", "RIGIDSEGMENT"
        else:
            ux, uy = part["direction_xy"]
            pl = b.placement(origin, rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.), z_dir=(uy, -ux, 0.))
            shape = b.extruded_polygon_shape(geom_ctx, part["profile_sz_m"], part["width_m"], style_key="frame")
            cls, typ = {"roof_member": ("IFCMEMBER", "NOTDEFINED"), "roof_support": ("IFCMEMBER", "NOTDEFINED"),
                        "rain_gutter": ("IFCPIPESEGMENT", "GUTTER"),
                        "rain_pit": ("IFCDISTRIBUTIONCHAMBERELEMENT", "INSPECTIONCHAMBER")}[part["kind"]]
        desc = "Preliminary envelope / " + part["kind"] + " / " + part.get("section", "outfall unverified")
        element = b.add(
            f"{cls}('{b.guid('roof-detail:' + part['id'])}',#{owner},{_step_str(part['id'])},"
            f"{_step_str(desc)},$,#{pl},#{shape},$,.{typ}.)"
        )
        storey_elements[sid].append(element)

    for fas in scene.get("roof_fascia") or []:
        sid = fas["floor_id"] if fas["floor_id"] in storey_pl_by_id else top_sid
        st_elev = storey_elev_by_id[sid]
        sx, sy = fas["start_m"]
        ex, ey = fas["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / fas["length_m"], (ey - sy) / fas["length_m"]
        f_pl = b.placement(
            (mx, my, float(fas["z_bottom_m"]) - st_elev),
            rel_to=storey_pl_by_id[sid],
            x_dir=(ux, uy, 0.0),
        )
        f_shape = b.extruded_rect_shape(
            geom_ctx, float(fas["length_m"]) + 0.03, float(fas["thickness_m"]), float(fas["height_m"]), style_key="frame"
        )
        f_ent = b.add(
            f"IFCMEMBER('{b.guid('fascia:' + fas['id'])}',#{owner},{_step_str(fas['name'])},"
            f"$,$,#{f_pl},#{f_shape},$,.PLATE.)"
        )
        storey_elements[sid].append(f_ent)

    for sof in scene.get("roof_soffit") or []:
        sid = sof["floor_id"] if sof["floor_id"] in storey_pl_by_id else top_sid
        st_elev = storey_elev_by_id[sid]
        surface = sof.get("vertices_wcs_m")
        if surface:
            profile, x_axis, y_axis = _sloped_profile(surface, sof["normal"])
            nx, ny, nz = (float(value) for value in sof["normal"])
            s_pl = b.placement((surface[0][0], surface[0][1], surface[0][2] - st_elev), rel_to=storey_pl_by_id[sid],
                               x_dir=x_axis, z_dir=(nx, ny, nz))
            s_shape = b.extruded_polygon_shape(
                geom_ctx, profile, float(sof["thickness_m"]), extrude_dir=(x_axis[2], y_axis[2], nz), style_key="soffit"
            )
        else:
            s_pl = b.placement((0.0, 0.0, float(sof["z_bottom_m"]) - st_elev), rel_to=storey_pl_by_id[sid])
            s_shape = b.extruded_polygon_shape(
                geom_ctx, sof["exterior_m"], float(sof["thickness_m"]), sof.get("holes_m"), style_key="soffit"
            )
        note = _step_str(sof["description"]) if sof.get("description") else "$"
        s_ent = b.add(
            f"IFCCOVERING('{b.guid('soffit:' + sof['id'])}',#{owner},{_step_str(sof['name'])},"
            f"{note},$,#{s_pl},#{s_shape},$,.CEILING.)"
        )
        storey_elements[sid].append(s_ent)

    for pw in scene.get("parapet_walls") or []:
        sid = pw["floor_id"] if pw["floor_id"] in storey_pl_by_id else top_sid
        st_elev = storey_elev_by_id[sid]
        sx, sy = pw["start_m"]
        ex, ey = pw["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / pw["length_m"], (ey - sy) / pw["length_m"]
        pw_pl = b.placement(
            (mx, my, float(pw["z_bottom_m"]) - st_elev),
            rel_to=storey_pl_by_id[sid],
            x_dir=(ux, uy, 0.0),
        )
        pw_shape = b.extruded_rect_shape(
            geom_ctx, float(pw["length_m"]) + float(pw["thickness_m"]), float(pw["thickness_m"]),
            float(pw["height_m"]), style_key=str(pw.get("style_key") or "wall_ext"),
        )
        pw_ent = b.add(
            f"IFCWALL('{b.guid('parapet:' + pw['id'])}',#{owner},{_step_str(pw['name'])},"
            f"$,$,#{pw_pl},#{pw_shape},$,.PARAPET.)"
        )
        storey_elements[sid].append(pw_ent)
        # Anthracite coping cap atop parapet
        cap_w = float(pw.get("coping_width_m", 0.20))
        cap_h = float(pw.get("coping_height_m", 0.045))
        cap_z = float(pw["z_bottom_m"]) + float(pw["height_m"]) + 0.002 - st_elev
        cap_pl = b.placement((mx, my, cap_z), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, 0.0))
        cap_shape = b.extruded_rect_shape(
            geom_ctx, float(pw.get("coping_length_m", float(pw["length_m"]) + cap_w)),
            cap_w, cap_h, style_key=str(pw.get("coping_style_key") or "parapet_cap"),
        )
        cap_ent = b.add(
            f"IFCMEMBER('{b.guid('parapet-cap:' + pw['id'])}',#{owner},{_step_str(pw['name'] + ' Coping')},"
            f"$,$,#{cap_pl},#{cap_shape},$,.PLATE.)"
        )
        storey_elements[sid].append(cap_ent)

    for tb in scene.get("storey_trim_bands") or []:
        sid = tb["floor_id"] if tb["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = storey_elev_by_id[sid]
        sx, sy = tb["start_m"]
        ex, ey = tb["end_m"]
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        ux, uy = (ex - sx) / tb["length_m"], (ey - sy) / tb["length_m"]
        tb_pl = b.placement(
            (mx, my, float(tb["z_bottom_m"]) - st_elev),
            rel_to=storey_pl_by_id[sid],
            x_dir=(ux, uy, 0.0),
        )
        tb_shape = b.extruded_rect_shape(
            geom_ctx, float(tb["length_m"]), float(tb["thickness_m"]), float(tb["height_m"]),
            style_key=str(tb.get("style_key") or "trim_band"),
        )
        tb_ent = b.add(
            f"IFCCOVERING('{b.guid('trim:' + tb['id'])}',#{owner},{_step_str(tb['name'])},"
            f"$,$,#{tb_pl},#{tb_shape},$,.MOLDING.)"
        )
        storey_elements[sid].append(tb_ent)

    for pr in scene.get("entry_porch") or []:
        sid = pr["floor_id"] if pr["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = storey_elev_by_id[sid]
        rad = math.radians(float(pr["angle_deg"]))
        ux, uy = math.cos(rad), math.sin(rad)
        cx, cy = pr["center_m"]
        pr_pl = b.placement(
            (cx, cy, float(pr["z_bottom_m"]) - st_elev),
            rel_to=storey_pl_by_id[sid],
            x_dir=(ux, uy, 0.0),
        )
        pr_shape = b.extruded_rect_shape(
            geom_ctx, float(pr["width_m"]), float(pr["depth_m"]), float(pr["height_m"]), style_key=pr.get("style_key", "concrete")
        )
        pr_ent = b.add(
            f"IFCMEMBER('{b.guid('porch:' + pr['id'])}',#{owner},{_step_str(pr['name'])},"
            f"$,$,#{pr_pl},#{pr_shape},$,.PLATE.)"
        )
        storey_elements[sid].append(pr_ent)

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
        sid = str(rd.get("floor_id") or top_sid)
        mz = (p0[2] + p1[2]) / 2.0 - float(rd["depth_m"]) * 0.45 - storey_elev_by_id[sid]
        rd_pl = b.placement((mx, my, mz), rel_to=storey_pl_by_id[sid], x_dir=(ux, uy, uz), z_dir=z_axis)
        rd_shape = b.extruded_rect_shape(
            geom_ctx, rlen, float(rd["width_m"]), float(rd["depth_m"]), style_key="roof"
        )
        rd_ent = b.add(
            f"IFCMEMBER('{b.guid('ridge:' + rd['id'])}',#{owner},{_step_str(rd['name'])},"
            f"$,$,#{rd_pl},#{rd_shape},$,.RAFTER.)"
        )
        storey_elements[sid].append(rd_ent)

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
            waist = flt.get("waist")
            waists = flt.get("waist_segments", [waist] if waist else [])
            tread_caps = flt.get("tread_caps") or []
            flight_solids: list[int] = []
            for part in waists:
                flight_solids.append(b.extruded_profile_solid(part, st_elev, "stair"))
            if flight_solids:
                for cap in tread_caps:
                    flight_solids.append(
                        b.extruded_polygon_solid(
                            cap["polygon_m"],
                            float(cap["thickness_m"]),
                            origin=(0.0, 0.0, float(cap["z_bottom_m"]) - st_elev),
                            style_key="stair_wood",
                        )
                    )
            else:
                flight_solids = [
                    b.extruded_polygon_solid(
                        step["polygon_m"],
                        float(step["thickness_m"]),
                        origin=(0.0, 0.0, float(step["z_bottom_m"]) - st_elev),
                        style_key="stair",
                    )
                    for step in steps
                ]
            flt_pl = b.placement((0.0, 0.0, 0.0), rel_to=stair_pl)
            flt_shape = b.multi_solid_shape(geom_ctx, flight_solids)
            n_treads = len(steps)
            n_risers = int(flt.get("riser_count", n_treads + 1))
            rise = f"{float(flt['rise_m']):.8f}" if "rise_m" in flt else "$"
            going = f"{float(flt['going_m']):.8f}" if "going_m" in flt else "$"
            flt_ent = b.add(
                f"IFCSTAIRFLIGHT('{b.guid('flight:' + flt['id'])}',#{owner},{_step_str(flt['name'])},"
                f"$,$,#{flt_pl},#{flt_shape},$,{n_risers},{n_treads},{rise},{going},.STRAIGHT.)"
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
            from app.services.bim_lapin.stair_guard import guard_members

            posts, bars = guard_members(rl)
            post_solids: list[int] = []
            for post in posts:
                px, py, pz = post["origin_m"]
                post_solids.append(b.extruded_rect_solid(
                    post["width_m"], post["width_m"], post["height_m"],
                    origin=(px, py, pz - st_elev), style_key="frame",
                ))
            post_solids.extend(b.extruded_profile_solid(bar, st_elev, "frame") for bar in bars)
            rl_pl = b.placement((0.0, 0.0, 0.0), rel_to=stair_pl)
            rl_shape = b.multi_solid_shape(geom_ctx, post_solids)
            rl_ent = b.add(
                f"IFCRAILING('{b.guid('rail:' + rl['id'])}',#{owner},'Stair Handrail',"
                f"$,$,#{rl_pl},#{rl_shape},{_step_str(rl['id'])},.GUARDRAIL.)"
            )
            stair_parts.append(rl_ent)

        if stair_parts:
            part_list = "(" + ",".join(f"#{i}" for i in stair_parts) + ")"
            b.add(
                f"IFCRELAGGREGATES('{b.guid('agg-stair:' + st_obj['id'])}',#{owner},$,$,#{stair_ent},{part_list})"
            )
        storey_elements[sid].append(stair_ent)

    # ── Guards at open floor edges, low windows and terraces ─────────────
    for guard in scene.get("guards") or []:
        sid = guard["floor_id"] if guard["floor_id"] in storey_pl_by_id else ground_sid
        solids = [b.extruded_profile_solid(part, storey_elev_by_id[sid], part["style"]) for part in guard["parts"]]
        gd_pl = b.placement((0.0, 0.0, 0.0), rel_to=storey_pl_by_id[sid])
        gd_shape = b.multi_solid_shape(geom_ctx, solids)
        storey_elements[sid].append(b.add(
            f"IFCRAILING('{b.guid(guard['id'])}',#{owner},{_step_str(guard['code'])},"
            f"{_step_str(guard['post']['section'] + ' ENGINEER_VERIFY')},$,#{gd_pl},#{gd_shape},{_step_str(guard['id'])},.GUARDRAIL.)"
        ))

    # ── Ceiling Coverings (IfcCovering .CEILING.) ────────────────────────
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
        if "room_id" in cl:
            properties = [
                b.add(f"IFCPROPERTYSINGLEVALUE('{key}',$,IFCTEXT({_step_str(value)}),$)")
                for key, value in (
                    ("FinishId", cl.get("finish_id", cl["id"])), ("RoomId", cl["room_id"]),
                    ("MaterialRef", cl["material_ref"]), ("FloorId", sid), ("PartId", cl["id"]),
                    ("BoardPart", cl.get("part", "main")), ("BeamId", cl.get("beam_id") or ""),
                )
            ]
            properties.append(b.add(f"IFCPROPERTYSINGLEVALUE('NetArea',$,IFCAREAMEASURE({cl['area_m2']:.6f}),$)"))
            references = ",".join(f"#{key}" for key in properties)
            pset = b.add(
                f"IFCPROPERTYSET('{b.guid('pset-ceil:' + cl['id'])}',#{owner},'SCAFFOLD_CeilingFinish',$,({references}))"
            )
            b.add(
                f"IFCRELDEFINESBYPROPERTIES('{b.guid('rel-ceil:' + cl['id'])}',#{owner},$,$,(#{cl_ent}),#{pset})"
            )
        storey_elements[sid].append(cl_ent)

    # ── Room Volumes (IfcSpace with Thai/English Labels & Area Pset) ──────
    for ins in scene.get("insulation") or []:
        sid = ins["floor_id"]
        thickness = float(ins["thickness_m"])
        ins_pl = b.placement(
            (0.0, 0.0, float(ins["z_top_m"]) - thickness - storey_elev_by_id[sid]),
            rel_to=storey_pl_by_id[sid],
        )
        ins_shape = b.extruded_polygon_shape(
            geom_ctx, ins["exterior_m"], thickness, ins.get("holes_m"), style_key="ceiling"
        )
        ins_ent = b.add(
            f"IFCCOVERING('{b.guid('ins:' + ins['id'])}',#{owner},{_step_str(ins['name'])},"
            f"$,$,#{ins_pl},#{ins_shape},$,.INSULATION.)"
        )
        properties = [
            b.add(f"IFCPROPERTYSINGLEVALUE('{key}',$,IFCTEXT({_step_str(value)}),$)")
            for key, value in (("SourceId", ins["id"]), ("RoomId", ins["room_id"]), ("MaterialRef", ins["material_ref"]))
        ]
        properties.append(b.add(f"IFCPROPERTYSINGLEVALUE('NetArea',$,IFCAREAMEASURE({ins['area_m2']:.6f}),$)"))
        refs = ",".join(f"#{prop}" for prop in properties)
        pset = b.add(f"IFCPROPERTYSET('{b.guid('pset-ins:' + ins['id'])}',#{owner},'SCAFFOLD_Insulation',$,({refs}))")
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid('rel-ins:' + ins['id'])}',#{owner},$,$,(#{ins_ent}),#{pset})")
        storey_elements[sid].append(ins_ent)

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

    # ── Canonical Architectural Furniture & Presentation Fixtures (Non-BOQ) ──
    for item in scene.get("furniture") or []:
        sid = item["floor_id"] if item["floor_id"] in storey_pl_by_id else ground_sid
        st_elev = storey_elev_by_id[sid]
        cx = float(item["x_m"]) + float(item["width_m"]) / 2.0
        cy = float(item["y_m"]) + float(item["depth_m"]) / 2.0
        f_pl = b.placement(
            (cx, cy, float(item["z_bottom_m"]) - st_elev),
            rel_to=storey_pl_by_id[sid],
        )
        if item.get("shape") == "circle":
            rad = max(0.02, min(float(item["width_m"]), float(item["depth_m"])) / 2.0)
            f_shape = b.extruded_circle_shape(geom_ctx, rad, float(item["height_m"]), style_key=item.get("style_key"))
        else:
            f_shape = b.extruded_rect_shape(
                geom_ctx, float(item["width_m"]), float(item["depth_m"]), float(item["height_m"]),
                style_key=item.get("style_key"),
            )
        note = "Presentation furniture; excluded from BOQ takeoff"
        if item.get("fixture_id"):
            note = f"Body of fixture {item['fixture_id']}, {item['shape_status']}; excluded from BOQ takeoff"
        f_ent = b.add(
            f"IFCFURNISHINGELEMENT('{b.guid('furn:' + item['id'])}',#{owner},{_step_str(item['name'])},"
            f"{_step_str(note)},$,#{f_pl},#{f_shape},$)"
        )
        storey_elements[sid].append(f_ent)

    equipment_classes = {
        "receptacle": ("IFCOUTLET", "POWEROUTLET"),
        "air_conditioner": ("IFCUNITARYEQUIPMENT", "AIRCONDITIONINGUNIT"),
        "pump": ("IFCPUMP", "NOTDEFINED"),
        "light": ("IFCLIGHTFIXTURE", "NOTDEFINED"),
        "switch": ("IFCSWITCHINGDEVICE", "NOTDEFINED"),
        "distribution_panel": ("IFCELECTRICDISTRIBUTIONBOARD", "DISTRIBUTIONBOARD"),
        "water_heater": ("IFCELECTRICAPPLIANCE", "USERDEFINED"),
        "ev_charger": ("IFCELECTRICAPPLIANCE", "USERDEFINED"),
        "motor": ("IFCELECTRICMOTOR", "NOTDEFINED"),
        "ventilation_fan": ("IFCFAN", "PROPELLORAXIAL"),
    }
    light_solids = None
    for item in scene.get("electrical_devices", []):
        if item["type"] not in equipment_classes:
            raise ValueError(f"IFC electrical equipment {item['id']} has unsupported type {item['type']!r}.")
        cls, predefined = equipment_classes[item["type"]]
        object_type = {
            "water_heater": "Electric water heater",
            "ev_charger": "Electric vehicle charging equipment",
        }.get(item["type"])
        sid = item["floor_id"]
        key = f"electrical:{item['id']}"
        height = item["mounting_height_m"]
        light_ref = item.get("mounting_height_source") or {}
        light_body = light_ref.get("clearance_body")
        equipment_anchor = light_ref.get("basis") == "scaffold.equipment_anchor/1"
        if equipment_anchor and (
                height is None or light_ref.get("height_m") != height
                or light_ref.get("run_id") != str(scene["lineage"]["design_run_id"])
                or light_ref.get("floor_id") != sid or light_ref.get("room_id") != item.get("room_id")
                or light_ref.get("model") != item.get("equipment_model")
                or light_ref.get("circuit_id") != item.get("circuit_id")
                or light_ref.get("installation_verified") is not False):
            raise ValueError(f"Equipment anchor mismatch {key}")
        if light_ref.get("basis") == "scaffold.light_coordination/1":
            if (height is None or sid != light_ref.get("floor_id") or sid not in storey_elev_by_id
                    or not math.isclose(storey_elev_by_id[sid], light_ref["floor_z_m"], abs_tol=1e-6)):
                raise ValueError(f"Light floor mismatch {key}")
            if light_ref.get("category") == "ceilings":
                from shapely.geometry import Point, Polygon

                # A beam can cut one ceiling into numbered parts. Their order comes from the geometry library,
                # so the part is found by position and only its number may differ from the saved one.
                matches = [c for c in scene["ceilings"]
                           if c["id"].split(":")[0] == light_ref["element_id"].split(":")[0]
                           and c["floor_id"] == sid and c["room_id"] == item["room_id"]
                           and c.get("finish_id", c["id"]) == light_ref["finish_id"]
                           and c.get("part") != "return" and Polygon(c["exterior_m"], c["holes_m"]).covers(
                               Point(item["x_m"], item["y_m"]))]
                if len(matches) != 1 or not math.isclose(
                    matches[0]["z_top_m"] - matches[0]["thickness_m"],
                    storey_elev_by_id[sid] + height, abs_tol=1e-6,
                ):
                    raise ValueError(f"Light finish mismatch {key}")
                light_ref = {**light_ref, "element_id": matches[0]["id"]}
        if light_body is not None:
            from app.services.bim_lapin.pipe_axis_review import _structural_prisms
            from app.services.calculators.clearance_geometry import _surface_light_obstacle

            vehicle = scene.get("vehicle_clearance") or {}
            if vehicle.get("luminaire_envelope") != light_body:
                raise ValueError(f"Light envelope mismatch {key}")
            if light_solids is None:
                light_solids = _structural_prisms(scene)
            obstacle = _surface_light_obstacle(item, light_body, light_solids, storey_elev_by_id[sid],
                                               str(scene["lineage"]["design_run_id"]))
            if obstacle not in vehicle["luminaire_bodies"]:
                raise ValueError(f"Light clearance mismatch {key}")
        normal = item.get("inward_normal_xy")
        placement_ref = "$"
        marker_ref = "$"
        if height is not None:
            direction = (float(normal[0]), float(normal[1]), 0.0) if normal is not None else None
            location = b.placement((float(item["x_m"]), float(item["y_m"]), float(height)),
                                   rel_to=storey_pl_by_id[sid], x_dir=direction)
            placement_ref = f"#{location}"
            if light_body is not None:
                depth_m = light_body["depth_mm"] / 1000
                marker_ref = f"#{b.extruded_circle_shape(geom_ctx, light_body['diameter_mm'] / 2000, depth_m, bottom_m=-depth_m)}"
            else:
                # Small locator glyph only. Its dimensions do not describe the specified product.
                anchor = b.pt3(0, 0, 0)
                tip = b.pt3(0.05, 0, 0)
                axis = b.add(f"IFCPOLYLINE((#{anchor},#{tip}))")
                glyph = b.add(f"IFCGEOMETRICCURVESET((#{axis}))")
                representation = b.add(f"IFCSHAPEREPRESENTATION(#{geom_ctx},'Annotation','GeometricCurveSet',(#{glyph}))")
                marker_ref = f"#{b.add(f'IFCPRODUCTDEFINITIONSHAPE($,$,(#{representation}))')}"
        description = (
            "Provisional dimensional envelope for clearance" if light_body is not None else
            "Source coordination anchor; equipment extent pending"
            if height is not None else "Plan coordinate only; mounting height pending"
        )
        entity = b.add(
            f"{cls}('{b.guid(key)}',#{owner},{_step_str(item['label'] or item['id'])},"
            f"{_step_str(description)},{_step_str(object_type) if object_type else '$'},"
            f"{placement_ref},{marker_ref},{_step_str(item['id'])},.{predefined}.)"
        )
        storey_elements[sid].append(entity)
        device_properties = {
            "PlacementId": item["id"], "DeviceType": item["type"], "FloorId": sid, "RoomId": item.get("room_id"),
            "CircuitId": item.get("circuit_id"), "HostWallId": item.get("host_wall_id"),
            "SourceStatus": item["source_status"], "Mounting": item["mounting"],
            "PlacementEvidence": ("provisional_clearance_body" if light_body is not None else
                                  "xyz_source_anchor" if height is not None else "xy_source_height_pending"),
            "LightHostId": light_ref.get("element_id"), "LightFinishId": light_ref.get("finish_id"),
            "EnvelopeReference": (light_body or {}).get("order_code"),
            "EquipmentModel": item.get("equipment_model"),
            **({"AnchorBasis": light_ref["anchor"], "AnchorStatus": "PROVISIONAL",
                "AnchorSource": light_ref["source"], "AnchorAssumption": item["provision_reason"]}
               if equipment_anchor else {}),
            "ControlledPlacementIds": ",".join(item.get("controlled_device_ids") or ()),
        }
        prop_ids = [
            b.add(f"IFCPROPERTYSINGLEVALUE({_step_str(name)},$,IFCTEXT({_step_str(value)}),$)")
            for name, value in device_properties.items() if value
        ]
        lengths = {"PlanX": item["x_m"], "PlanY": item["y_m"], "MountingHeight": height}
        for name, value in lengths.items():
            if value is not None:
                prop_ids.append(b.add(f"IFCPROPERTYSINGLEVALUE('{name}',$,IFCLENGTHMEASURE({float(value):.4f}),$)"))
        if normal is not None:
            for name, value in zip(("InwardX", "InwardY"), normal, strict=True):
                prop_ids.append(b.add(f"IFCPROPERTYSINGLEVALUE('{name}',$,IFCREAL({float(value):.6f}),$)"))
        prop_list = ",".join(f"#{prop_id}" for prop_id in prop_ids)
        prop_set = b.add(f"IFCPROPERTYSET('{b.guid(key + ':props')}',#{owner},'Pset_ScaffoldElectricalCoordination',$,({prop_list}))")
        b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(key + ':rel')}',#{owner},$,$,(#{entity}),#{prop_set})")
        surge = scene.get("surge_protection")
        if surge and item["type"] == "distribution_panel":
            # The device sits inside this panel, so it is a property of the panel and not a second body.
            place = surge["place"]
            texts = {"Model": surge["model"], "Name": surge["name"], "DeviceType": surge["type"],
                     "BreakerModel": surge["breaker"]["model"], "BreakerName": surge["breaker"]["name"],
                     "Modules": f"row {place['row']}, {place['first_module']}-{place['last_module']}" if place else "NO_FREE_PLACE",
                     "SourceStatus": surge["status"]}
            reals = {"NominalCurrentKiloampere": surge["in_ka"], "MaximumCurrentKiloampere": surge["imax_ka"],
                     "ContinuousVoltage": surge["uc_v"], "ProtectionLevelKilovolt": surge["up_kv"],
                     "BreakerAmpere": surge["breaker"]["amps"]}
            ids = [b.add(f"IFCPROPERTYSINGLEVALUE('{name}',$,IFCTEXT({_step_str(value)}),$)") for name, value in texts.items()]
            ids += [b.add(f"IFCPROPERTYSINGLEVALUE('{name}',$,IFCREAL({float(value):.3f}),$)") for name, value in reals.items()]
            surge_set = b.add(f"IFCPROPERTYSET('{b.guid(key + ':surge')}',#{owner},'Pset_ScaffoldSurgeProtection',$,"
                              f"({','.join(f'#{i}' for i in ids)}))")
            b.add(f"IFCRELDEFINESBYPROPERTIES('{b.guid(key + ':surge-rel')}',#{owner},$,$,(#{entity}),#{surge_set})")

    _write_sanitary(b, scene.get("sanitary", {}), owner, geom_ctx,
                    storey_pl_by_id, storey_elev_by_id, storey_elements)

    _write_coordination_routes(b, scene, owner, geom_ctx, storey_pl_by_id, storey_elev_by_id, storey_elements)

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

    from app.services.generators.artifact_render import CONSTRUCTION_NOTICE

    header = "\n".join(
        [
            "ISO-10303-21;",
            "HEADER;",
            "FILE_DESCRIPTION(('ViewDefinition [CoordinationView_V2.0]',"
            f"{_step_str(CONSTRUCTION_NOTICE)}),'2;1');",
            f"FILE_NAME({_step_str(lineage['project_code'] + '.ifc')},{_step_str(file_time)},('SCAFFOLD'),('SCAFFOLD'),'PurePython-IFC4-Bridge','SCAFFOLD','');",
            "FILE_SCHEMA(('IFC4'));",
            "ENDSEC;",
            "DATA;",
        ]
    )
    footer = "\nENDSEC;\nEND-ISO-10303-21;\n"
    return header + "\n" + "\n".join(b.lines) + footer
