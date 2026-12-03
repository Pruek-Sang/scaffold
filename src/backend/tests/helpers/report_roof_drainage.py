"""Declared owned roof inputs and independent saved PDF vector readback."""
from copy import deepcopy
import hashlib
import json
import math
import re

from app.services.generators.roof_drainage_model import validate_roof_drainage_layout

import fitz
from shapely.geometry import LineString, Point, Polygon


def explicit_plan_layout(plane):
    """Test input on real source faces;diameters are NOT hydraulic sizing."""
    solved = plane["properties"]["solved_geometry"]
    layout = {"schema": "scaffold.roof_drainage_layout/1", "units": "mm",
        "roof_plane_id": str(plane["id"]), "roof_geometry_sha256": solved["geometry_sha256"],
        "source_status": "explicit_design_input",
        "source_ref": {"source_id": str(plane["id"]), "source_path": "properties.drainage_layout"},
        "gutters": [], "outlets": [], "flow_paths": []}
    for index, face in enumerate(solved["faces"]):
        shape = Polygon([point[:2] for point in face["vertices_mm"]])
        edges = [edge for edge in solved["eaves"] if shape.boundary.buffer(1e-6).covers(
            LineString([point[:2] for point in edge]))]
        assert len(edges) == 1, "DECLARED_INPUT_REQUIRES_ONE_REAL_EAVE_PER_FACE"
        start, end = [list(point[:2]) for point in edges[0]]
        identity = str(face["id"])
        gutter, outlet = "G-"+identity, "DP-"+identity
        layout["gutters"].append({"id": gutter, "points_mm": [start, end]})
        layout["outlets"].append({"id": outlet, "gutter_id": gutter,
            "position_mm": end, "diameter_mm": 90.+20*index})
        layout["flow_paths"].append({"id": "FLOW-"+identity, "roof_face_id": identity,
            "gutter_id": gutter, "outlet_id": outlet,
            "points_mm": [[shape.centroid.x, shape.centroid.y],
                          [(a+b)/2 for a,b in zip(start,end,strict=True)], end]})
    return layout


def declare_notched_split_drainage(plane):
    """Explicit test declarations for the 33 m2 U-notch, not default design data."""
    solved = plane["properties"]["solved_geometry"]
    roof_id = str(plane["id"])
    layout = {
        "schema": "scaffold.roof_drainage_layout/2", "units": "mm",
        "roof_plane_id": roof_id, "roof_geometry_sha256": solved["geometry_sha256"],
        "source_status": "explicit_design_input",
        "source_ref": {"source_id": roof_id, "source_path": "properties.drainage_layout"},
        "gutters": [], "outlets": [], "flow_paths": [],
    }
    for edge_x, inside_x, side in ((2500., 3500., "W"), (8000., 7200., "E")):
        host, = [face for face in solved["faces"] if Polygon(
            [point[:2] for point in face["vertices_mm"]]).contains(Point(inside_x, 4250.))]
        # Lower strip is 2.75 x 1.50 m. The rest includes a 2.75 x 1.50 m
        # strip and a 1.50 x 5.50 m side wing.
        mid, notch_x = 5250., 4000. if side == "W" else 6500.
        for suffix, y0, y1, y_at, ring in (
            ("LOW", 3500., 5000., 4250., [
                [edge_x, 3500.], [mid, 3500.], [mid, 5000.], [edge_x, 5000.],
            ]),
            ("UP", 5000., 12000., 9400., [
                [edge_x, 5000.], [mid, 5000.], [mid, 6500.],
                [notch_x, 6500.], [notch_x, 12000.], [edge_x, 12000.],
            ]),
        ):
            key = f"{side}-{suffix}"
            gutter, outlet = f"G-{key}", f"DP-{key}"
            layout["gutters"].append({"id": gutter, "points_mm": [[edge_x, y0], [edge_x, y1]]})
            layout["outlets"].append({"id": outlet, "gutter_id": gutter,
                                      "position_mm": [edge_x, y_at], "diameter_mm": 90.})
            layout["flow_paths"].append({"id": f"FLOW-{key}", "roof_face_id": host["id"],
                "gutter_id": gutter, "outlet_id": outlet, "catchment_mm": ring,
                "points_mm": [[inside_x, y_at], [edge_x, y_at]]})
    digest = hashlib.sha256(json.dumps(
        layout, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    hydraulic = {
        "schema": "scaffold.roof_drainage_hydraulics/1", "roof_plane_id": roof_id,
        "roof_geometry_sha256": solved["geometry_sha256"], "layout_sha256": digest,
        "rainfall_intensity_mm_h": 60, "runoff_coeff": .8,
        "basis_ref": "DECLARED TEST RAINFALL BASIS",
        "outlet_capacities": [
            {"outlet_id": outlet["id"], "capacity_lpm": 20., "capacity_ref": "DECLARED TEST OUTLET RATING"}
            for outlet in layout["outlets"]
        ],
    }
    plane["properties"].update(drainage_layout=layout, drainage_hydraulics=hydraulic)
    return layout, hydraulic


def analytic_fascia_fixings(layout, trim):
    """Build known test brackets on straight eaves for the saved-output checks."""
    import math

    from shapely.geometry import LineString

    declarations = []
    for gutter in layout["gutters"]:
        start, end = gutter["points_mm"]
        axis = LineString([start, end])
        fascia, = [face for face in trim["faces"] if face["edge_kind"] == "eaves"
                   and LineString([point[:2] for point in face["vertices_mm"][:2]]).buffer(1e-6).covers(axis)]
        face_start, face_end = fascia["vertices_mm"][:2]
        assert face_start[2] == face_end[2]
        segments = math.ceil((axis.length - 200.) / 500.)
        positions = [
            list(axis.interpolate(100. + i * (axis.length - 200.) / segments).coords[0])
            + [face_start[2] - trim["fascia_drop_mm"] / 2]
            for i in range(segments + 1)
        ]
        declarations.append({
            "id": gutter["id"], "fascia_id": fascia["id"],
            "bracket_ref": "ANALYTIC-ONLY", "basis_ref": "Analytical fixing envelope",
            "maximum_spacing_mm": 500., "maximum_end_mm": 150., "points_mm": positions,
        })
    return declarations


def analytic_overflow(layout, conveyance):
    """Declare independent outlet paths for a straight pair of test eaves."""
    import math

    routes, receivers = [], []
    for index, (gutter, grade) in enumerate(zip(layout["gutters"], conveyance["gutter_grades"], strict=True), 1):
        a, b = gutter["points_mm"]
        middle = [(a[axis] + b[axis]) / 2 for axis in (0, 1)]
        crest = sum(grade["endpoint_z_mm"]) / 2 + 30
        length = math.dist(a, b)
        receiver_point = [middle[0] + 900 * (b[1] - a[1]) / length,
                          middle[1] - 900 * (b[0] - a[0]) / length, 0.]
        receiver_id = f"OVERFLOW-RECEIVER-{index}"
        routes.append({"gutter_id": gutter["id"], "receiver_id": receiver_id,
                       "points_mm": [middle + [crest], receiver_point[:]],
                       "maximum_water_z_mm": crest + 40, "required_head_mm": 25.,
                       "capacity_lpm": 1000., "rating_ref": "Analytical overflow"})
        receivers.append({"id": receiver_id, "point_mm": receiver_point,
                          "capacity_lpm": 1000., "basis_ref": "Independent analytical receiver"})
    return routes, receivers


def pdf_source_payload(plane):
    """Mirror persisted source units without going through the product mapper."""
    solved = plane["properties"]["solved_geometry"]
    return {"roof_planes": [{"id": str(plane["id"]), "plane_label": plane["label"],
        "material": plane["material"], "roof_type_code": plane["roof_type_code"],
        "properties": deepcopy(plane["properties"])}],
        "roof_plane_boundary_vertices": [{"roof_plane_id": str(plane["id"]), "vertex_order": index,
            "x_m": point[0]/1000, "y_m": point[1]/1000, "z_m": point[2]/1000}
            for index,point in enumerate(solved["boundary_mm"])]}


def verify_pdf_drainage(raw, plane):
    """Inspect plotted vectors,not tags or the production drainage reader."""
    layout = plane["properties"]["drainage_layout"]
    boundary = plane["properties"]["solved_geometry"]["boundary_mm"]
    mm = 72/25.4
    low = [min(point[axis] for point in boundary) for axis in (0,1)]
    high = [max(point[axis] for point in boundary) for axis in (0,1)]
    with fitz.open(stream=raw, filetype="pdf") as document:
        page = document[0]
        text = "\n".join(p.get_text() for p in document)
        plot_text = page.get_text()
        assert "ROOF PLAN" in plot_text, "ROOF_PDF_DRAINAGE_WRONG_PLOT_PAGE"
        scales = set(re.findall(r"SCALE 1:(\d+)", plot_text))
        assert len(scales) == 1, ("ROOF_PDF_DRAINAGE_SCALE", scales)
        scale = int(scales.pop())
        assert scale in (50,75,100,150,200)
        size = [(high[axis]-low[axis])/scale*mm for axis in (0,1)]
        paths = page.get_drawings()
        def source_outline(path):
            rect = path["rect"]
            if (abs((path["width"] or 0)-.35*mm) >= .002
                    or abs(rect.width-size[0]) >= .03 or abs(rect.height-size[1]) >= .03):
                return False
            items = path["items"]
            if len(items) == 1 and items[0][0] == "re":
                corners = [rect.tl, rect.tr, rect.br, rect.bl]
                segments = list(zip(corners, corners[1:]+corners[:1], strict=True))
            elif items and all(item[0] == "l" for item in items):
                segments = [(item[1], item[2]) for item in items]
                if path["closePath"] and abs(segments[-1][1]-segments[0][0]) > .02:
                    segments.append((segments[-1][1],segments[0][0]))
            else:
                return False
            corners = [fitz.Point(rect.x0+(x-low[0])/scale*mm,rect.y1-(y-low[1])/scale*mm)
                       for x,y,*_ in boundary]
            if len(segments) != len(corners):
                return False
            for a,b in zip(corners,corners[1:]+corners[:1],strict=True):
                hits = [i for i,(c,d) in enumerate(segments)
                        if min(max(abs(a-c),abs(b-d)),max(abs(a-d),abs(b-c))) < .02]
                if len(hits) != 1:
                    return False
                segments.pop(hits[0])
            return True
        outlines = [path for path in paths if source_outline(path)]
        assert len(outlines) == 1, ("ROOF_PDF_DRAINAGE_SOURCE_OUTLINE", outlines)
        box = outlines[0]["rect"]
        def visible(path):
            color=path["color"]
            return color is not None and max(color)<=.15 and path.get("stroke_opacity",0)>=.99
        def project(point):
            return fitz.Point(box.x0+(point[0]-low[0])/scale*mm,
                              box.y1-(point[1]-low[1])/scale*mm)
        used = set()
        for key in ("gutters", "flow_paths"):
            for source in layout[key]:
                expected = [(project(a),project(b)) for a,b in zip(source["points_mm"],source["points_mm"][1:])]
                matches = []
                for index,path in enumerate(paths):
                    lines = [(item[1],item[2]) for item in path["items"] if item[0] == "l"]
                    if len(lines) == len(expected) and all(
                        abs(a-c) < .02 and abs(b-d) < .02 for (a,b),(c,d) in zip(lines,expected,strict=True)):
                        matches.append(index)
                # Roof eaves may coincide with a gutter,but not at its source lineweight.
                weight = (.25 if key == "gutters" else .13)*mm
                matches = [i for i in matches if abs((paths[i]["width"] or 0)-weight) < .002]
                assert len(matches) == 1 and matches[0] not in used, ("ROOF_PDF_DRAINAGE_PATH", key, source["id"], matches)
                assert visible(paths[matches[0]]), ("ROOF_PDF_DRAINAGE_VISIBLE", key, source["id"])
                used.add(matches[0])
        circles = [path for path in paths if sum(item[0] == "c" for item in path["items"]) == 4
                   and abs((path["width"] or 0) - .25 * mm) < .002]
        assert len(circles) == len(layout["outlets"]), ("ROOF_PDF_DRAINAGE_OUTLETS", len(circles), len(layout["outlets"]))
        for source in layout["outlets"]:
            point = project(source["position_mm"])
            diameter = source["diameter_mm"]/scale*mm
            matches = [path for path in circles if abs(path["rect"].width-diameter) < .02 and
                       abs(path["rect"].height-diameter) < .02 and abs(path["rect"].tl+
                       (path["rect"].br-path["rect"].tl)*.5-point) < .02]
            assert len(matches) == 1 and page.rect.contains(matches[0]["rect"]), ("ROOF_PDF_DRAINAGE_DIAMETER",source)
            assert visible(matches[0]), ("ROOF_PDF_DRAINAGE_VISIBLE",source["id"])
            assert f"{source['diameter_mm']:g} mm" in text, ("ROOF_PDF_DRAINAGE_DIAMETER_TEXT",source)
        assert "ROOF DRAINAGE NEEDS ENGINEER INPUT" in text and "ROOF STRUCTURE NEEDS ENGINEER INPUT" in text
        assert all(page.rect.contains(path["rect"]) for path in paths)
        assert all(math.isfinite(value) for path in paths for value in path["rect"])
        return {"scale": scale, "gutters": len(layout["gutters"]), "flow_paths": len(layout["flow_paths"]),
            "outlets": len(circles), "source_roof_plane_id": str(plane["id"]), "page_count": len(document),
            "scope": "PLOTTED_PLAN_GEOMETRY_NOT_HYDRAULIC_NATIVE_OR_CLOUD_APPROVAL"}


def _declare_hydraulic_source(plane):
    layout = validate_roof_drainage_layout(plane)
    source = {
        "schema": "scaffold.roof_drainage_hydraulics/1",
        "roof_plane_id": layout.roof_plane_id,
        "roof_geometry_sha256": layout.roof_geometry_sha256,
        "layout_sha256": layout.layout_sha256,
        "rainfall_intensity_mm_h": 120,
        "runoff_coeff": 0.75,
        "basis_ref": "unit-test declared rainfall basis",
        "outlet_capacities": [
            {"outlet_id": outlet.id, "capacity_lpm": capacity,
             "capacity_ref": f"unit-test declared rating {outlet.id}"}
            for outlet, capacity in zip(layout.outlets, [500, 0.5], strict=True)
        ],
    }
    plane["properties"]["drainage_hydraulics"] = source
    return source


def _declared_conveyance(plane):
    layout = plane["properties"]["drainage_layout"]
    first, second = layout["outlets"]
    return {
        "gutter_ratings": [{"id": row["id"], "capacity_lpm": 100, "capacity_ref": "UNIT GUTTER SCHEDULE"}
                           for row in layout["gutters"]],
        "runs": [
            {"id": "DROP-1", "capacity_lpm": 100, "capacity_ref": "UNIT RUN SCHEDULE", "next_run_id": "COMMON"},
            {"id": "DROP-2", "capacity_lpm": 100, "capacity_ref": "UNIT RUN SCHEDULE", "next_run_id": "COMMON"},
            {"id": "COMMON", "capacity_lpm": 50, "capacity_ref": "UNIT OUTLET SCHEDULE",
             "receiver_ref": "UNIT RECEIVER ST-1"},
        ],
        "outlet_links": [{"outlet_id": first["id"], "run_id": "DROP-1"},
                         {"outlet_id": second["id"], "run_id": "DROP-2"}],
    }


def _add_physical_run_paths(source, layout):
    source["runs"].pop()
    source["run_paths"] = []
    target = [4000., 4000., 0.]
    source["receiver_points"] = [{"id": "UNIT RECEIVER ST-1", "point_mm": target}]
    for index, (run, outlet) in enumerate(zip(source["runs"][:], layout["outlets"], strict=True)):
        continuation = f"OUT-{index}"
        run["next_run_id"] = continuation
        source["runs"].append({"id": continuation, "receiver_ref": "UNIT RECEIVER ST-1",
                               "capacity_lpm": 50., "capacity_ref": "Analytic rating"})
        x, y = outlet["position_mm"]
        source["run_paths"].extend([
            {"id": run["id"], "points_mm": [[x, y, 5800.], [x, y, 200.]]},
            {"id": continuation, "points_mm": [[x, y, 200.], target[:]]},
        ])

def declare_batch_b_rated_drainage(plane):
    """Analytical two-eave fixture with explicit source ratings and downstream levels."""
    hydraulic = _declare_hydraulic_source(plane)
    network = _declared_conveyance(plane)
    hydraulic["conveyance"] = network
    layout = plane["properties"]["drainage_layout"]
    network["gutter_grades"] = [
        {"id": gutter["id"], "outlet_id": outlet["id"], "endpoint_z_mm": [5880., 5800.],
         "minimum_slope": .003, "basis_ref": "Batch B analytical gutter levels"}
        for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
    ]
    network["vertical_drops"] = [
        {**link, "bottom_z_mm": 200., "basis_ref": "Batch B analytical drop termination"}
        for link in network["outlet_links"]
    ]
    _add_physical_run_paths(network, layout)
    network["receiver_ratings"] = [{"id": "UNIT RECEIVER ST-1", "capacity_lpm": 1000.,
                                    "capacity_ref": "Batch B analytical receiving capacity"}]
    for path in network["run_paths"]:
        if path["id"].startswith("OUT-"):
            path.update(minimum_slope=.001, minimum_slope_basis_ref="Batch B analytical minimum fall")
    for rating in (*network["runs"], *network["gutter_ratings"], *hydraulic["outlet_capacities"]):
        rating["capacity_lpm"] = 1000.
