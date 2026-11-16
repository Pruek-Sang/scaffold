"""Declared owned roof inputs and independent saved PDF vector readback."""
from copy import deepcopy
import math
import re

import fitz
from shapely.geometry import LineString, Polygon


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
        scales = set(re.findall(r"SCALE 1:(\d+)", text))
        assert len(scales) == 1, ("ROOF_PDF_DRAINAGE_SCALE", scales)
        scale = int(scales.pop())
        assert scale in (50,75,100,150,200)
        size = [(high[axis]-low[axis])/scale*mm for axis in (0,1)]
        paths = page.get_drawings()
        outlines = [path for path in paths if (path["closePath"] or any(item[0] == "re" for item in path["items"])) and
            abs((path["width"] or 0)-.35*mm) < .002 and
            abs(path["rect"].width-size[0]) < .03 and abs(path["rect"].height-size[1]) < .03]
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
        circles = [path for path in paths if sum(item[0] == "c" for item in path["items"]) == 4]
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
