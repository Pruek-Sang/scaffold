"""Independent readback for room finish plans and elevations in the A-11 attachment."""
import io

import pymupdf
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.finish_detail_sheets import draw_finish_sheets, finish_register


def _geometry():
    g = {"rooms": [], "boundaries": [], "walls": [], "openings": [], "floors": [{"floor_number": 1, "id": "f"}]}
    for k, y in enumerate((0, 3)):
        room = {"id": str(k), "floor_id": "f", "room_type": "kitchen", "room_code": f"K-{k}"}
        g["rooms"].append(room)
        ring = [(0, y), (4, y), (4, y + 3), (0, y + 3)]
        for i, (x0, y0) in enumerate(ring):
            x1, y1 = ring[(i + 1) % 4]
            g["boundaries"].insert(0, {"room_id": room["id"], "vertex_order": i, "x_m": x0, "y_m": y0})
            g["walls"].insert(0, {"room_id": room["id"], "id": f"{k}-{i}", "height_m": 3.2, "thickness_m": .15,
                                  "segment_order": i, "start_x_m": x0, "start_y_m": y0, "end_x_m": x1, "end_y_m": y1})
    g["openings"] = [
        {"id": "door", "wall_segment_id": "0-2", "position_along_wall_m": .4, "width_m": .9,
         "height_m": 2.1, "connects_to_room_id": "1"},
        {"id": "port", "wall_segment_id": "1-1", "position_along_wall_m": .8, "width_m": 1.2,
         "sill_height_m": .9, "height_m": 1.2, "opening_subtype": "fixed_circular_infill"},
    ]
    return g


def test_no_grid_from_use_code_or_unrecognised_material():
    for choices in ({}, {"FL2": "FL2"}, {"FL2": "FLOOR-OTHER"}):
        rows = finish_register(_geometry(), {"architecture": {"floor_material_by_use": choices}}, [])
        assert len(rows) == 2 and all(row["module"] is None and row["use"] == "FL2" for row in rows)
    assert not finish_register({}, {}, [])


def test_material_grid_and_two_sides_of_the_same_opening_are_bound_to_a11_pages():
    spec = {"architecture": {"floor_material_by_use": {"FL2": "FLOOR-PORCELAIN-12X24-R10"}}}
    rows = finish_register(_geometry(), spec, [{"id": "door", "number": "D101"}, {"id": "port", "number": "W110"}])
    assert rows[0]["module"] == (304.8, 609.6)
    assert rows[0]["faces"][2]["cuts"][0]["x"] == 400
    assert rows[1]["faces"][0]["cuts"][0]["x"] == 2700
    assert rows[1]["faces"][1]["cuts"][0]["circular"]
    buf = io.BytesIO()
    size = landscape(A3)
    c = Canvas(buf, pagesize=size)
    c.drawString(20, 20, "Existing sheet")
    pages = draw_finish_sheets(c, size, "ref", rows, project_name="Test", project_code="T", first_page=2)
    c.save()
    assert [p["page"] for p in pages] == [2, 3, 4]
    with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as doc:
        assert len(doc) == 4
        assert "FLOOR-PORCELAIN-12X24-R10" in doc[1].get_text()
        for p in (doc[2], doc[3]):
            assert "D101" in p.get_text() and "Engineering HOLD" in p.get_text()
        assert "W110" in doc[3].get_text()
        assert any(sum(item[0] == "c" for item in path["items"]) == 4 for path in doc[3].get_drawings())
