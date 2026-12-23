"""Independent readback of frozen column segments, drawing positions and the steel priced by grade."""
import io
import json
import math
import re
import uuid
from collections import Counter, defaultdict
from decimal import Decimal
from zipfile import ZipFile

import ezdxf
import pytest
from openpyxl import load_workbook

from tests.helpers.cad_plan_source_readback import tags


def _unique(rows, key):
    result = {}
    for row in rows:
        identity = row[key]
        assert identity and identity not in result, ("missing or repeated", key, identity)
        result[identity] = row
    return result


def _lineage(record, expected):
    for key in ("design_run_id", "spec_id"):
        assert record[key] == expected[key], (key, record[key], expected[key])


def _drawing_columns(content, lineage):
    with ZipFile(io.BytesIO(content)) as package:
        model = json.loads(package.read("proofs/drawing_set_model.json"))
        _lineage(model["lineage"], lineage)
        plan = ezdxf.read(io.StringIO(package.read("S-STRUCTURAL-PRELIM.dxf").decode("utf-8-sig")))
    frame = model["composition"]["structural_v2"]
    columns = _unique(frame["columns"], "column_id")
    seen = set()
    for entity in plan.modelspace():
        data = tags(entity)
        if "STRUCTURAL_COLUMN_SOURCE" not in data:
            continue
        key = data["column_id"]
        assert key not in seen, key
        seen.add(key)
        row = columns[key]
        sheet = f"S-{100 + row['floor_number']:03d}"
        assert (data["cad_sheet_id"], data["grid_ref"]) == (sheet, row["grid_ref"]), key
        assert entity.dxftype() == "LWPOLYLINE" and entity.closed and not entity.has_arc, key
        points = sorted(entity.get_points("xy"))
        expected = sorted((row["x_mm"] + sx * row["section_width_mm"] / 2,
                           row["y_mm"] + sy * row["section_depth_mm"] / 2)
                          for sx in (-1, 1) for sy in (-1, 1))
        for point, corner in zip(points, expected, strict=True):
            assert math.dist(point, corner) < .1, (key, point, corner)
        row.update(sheet=sheet, handle=entity.dxf.handle)
    assert seen == columns.keys(), seen ^ columns.keys()
    return columns, model["model_hash"]


def _ifc_columns(content, lineage):
    text = content.decode("utf8")
    for field, key in (("DesignRunId", "design_run_id"), ("SpecId", "spec_id"),
                       ("CivilMethodVersion", "civil_method_version")):
        assert f"'{field}',$,IFCTEXT('{lineage[key]}')" in text, field
    items = dict(line.split("=", 1) for line in text.splitlines() if line.startswith("#"))

    def refs(line):
        return re.findall(r"#\d+", line)

    def origin(placement):
        axis = items[refs(items[placement])[-1]]
        point = items[refs(axis)[0]]
        return tuple(map(float, point.split("((")[1].split("))")[0].split(",")))

    result = {}
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    for line in items.values():
        if not line.startswith("IFCCOLUMN("):
            continue
        guid, name, grid = line.split("'")[1::2]
        assert name not in result, name
        local, shape = refs(line)[-2:]
        storey = refs(items[local])[0]
        xyz = [a + b for a, b in zip(origin(storey), origin(local), strict=True)]
        representation = items[refs(items[shape])[-1]]
        solid = items[refs(representation)[-1]]
        profile = items[refs(solid)[0]]
        assert solid.startswith("IFCEXTRUDEDAREASOLID(") and profile.startswith("IFCRECTANGLEPROFILEDEF(")
        width, depth = map(float, profile.rstrip(");").split(",")[-2:])
        height = float(solid.rstrip(");").split(",")[-1])
        # Decode the actual IFC GUID independently of the writer's compression function.
        identity = sum(alphabet.index(char) << (6 * i) for i, char in enumerate(reversed(guid)))
        result[name] = dict(guid=guid, identity=identity, grid=grid, xyz=xyz, dimensions=(width, depth, height))
    return result


def _stock(schedule, boq, takeoff):
    """Each bar mark counts once. Reconcile all members in a BOQ line, including non-column stock."""
    rows = _unique(takeoff["rebar_rows"], "no")
    printed = _unique((r for r in schedule if type(r[0]) is int), 0)
    assert rows.keys() == printed.keys()
    totals = defaultdict(Decimal)
    marks = defaultdict(list)
    for no, bar in rows.items():
        row = printed[no]
        assert row[1:7] == tuple(bar[k] for k in ("element", "size_mm", "length_m", "qty", "weight_kg", "grade")), no
        ref = f"boq.civil_v2.rebar.{row[6]}.{row[2]}"
        totals[ref] += Decimal(str(row[5]))
        if bar["category"] == "column":
            assert row[1].startswith(bar["member_id"] + " Column "), no
            assert round(row[4] * row[3] * (row[2] ** 2 / 162), 2) == row[5], no
            marks[bar["member_id"]].append(dict(mark=no, qty=row[4], diameter_mm=row[2], length_m=row[3],
                                                weight_kg=row[5], grade=row[6], boq_ref=ref))
    priced = _unique((r for r in boq if str(r[10]).startswith("boq.civil_v2.rebar.")), 10)
    assert totals.keys() == priced.keys(), totals.keys() ^ priced.keys()
    for ref, weight in totals.items():
        row = priced[ref]
        assert row[5] == "kg" and Decimal(str(row[4])) == weight, (ref, row[4], weight)
    assert sum(totals.values()) == Decimal(str(takeoff["summary"]["total_rebar_kg"]))
    return marks, {k: dict(item=r[0], net_kg=r[4], price_status=r[8]) for k, r in priced.items()}


def _check_member(column, cad, product, run_id):
    key, label = column["id"], column["column_label"]
    grid = column["properties"]["grid_ref"]
    assert (cad["column_id"], cad["label"], cad["floor_number"], cad["grid_ref"]) == (
        key, label, column["floor_number"], grid), key
    assert product["grid"] == grid and product["identity"] == uuid.uuid5(uuid.UUID(run_id), f"col:{key}").int, key
    for field in ("x", "y", "section_width", "section_depth"):
        assert cad[field + "_mm"] == pytest.approx(column[field + "_m"] * 1000, abs=.1), (key, field)
    xyz = [column[k] for k in ("x_m", "y_m", "z_bottom_m")]
    dimensions = [column[k] for k in ("section_width_m", "section_depth_m", "height_m")]
    assert product["xyz"] == pytest.approx(xyz, abs=.0001), key
    assert product["dimensions"] == pytest.approx(dimensions, abs=.0001), key


def check_column_chain(files, viewer, geometry, civil, run_id, case, directory):
    """Join by source ID and BBS mark, not row order. Keep each member's share separate from BOQ totals."""
    lineage = viewer["lineage"]
    assert lineage["design_run_id"] == run_id and lineage["civil_method_version"] == civil["method_version"]
    input_model = geometry["ancillary_geometry"]
    columns = _unique(input_model["columns_v2"], "id")
    by_label = _unique(columns.values(), "column_label")
    visible = Counter((item["id"], item["floor_id"]) for ranges in viewer["element_ranges"].values()
                      for item in ranges if item["category"] == "column" and item["count"] > 0)
    assert visible == Counter((key, row["floor_id"]) for key, row in columns.items())
    drawing, model_hash = _drawing_columns(files["FLR-PLAN-DXF"], lineage)
    assert drawing.keys() == columns.keys()
    products = _ifc_columns(files["BIM-MODEL"], lineage)
    books = {}
    for code in ("REBAR-SCHEDULE", "BOQ-CONC"):
        book = load_workbook(io.BytesIO(files[code]), data_only=True)
        _lineage(dict(book["metadata"].values), lineage)
        books[code] = book[code].values
    marks, groups = _stock(books["REBAR-SCHEDULE"], books["BOQ-CONC"], civil["rebar_takeoff"])
    assert marks.keys() == by_label.keys() == products.keys() and marks
    links = []
    for label, column in by_label.items():
        key, floor = column["id"], column["floor_number"]
        cad, product = drawing[key], products[label]
        _check_member(column, cad, product, run_id)
        xy = product["xyz"][:2]
        supports = [f["footing_code"] for f in input_model["foundations_v2"]
                    if any(math.dist(xy, p) < .0001 for p in
                           (f.get("column_coords_m") or [[f["center_x_m"], f["center_y_m"]]]))]
        assert len(supports) == 1, (label, supports)
        stock = sorted(marks[label], key=lambda r: r["mark"])
        assert len(stock) == 2, label
        links.append(dict(member_id=label, column_id=key, stack_id=column["stack_id"], floor=floor, grid=cad["grid_ref"],
                          footing=supports[0], xyz_m=product["xyz"], dimensions_m=product["dimensions"],
                          ifc_guid=product["guid"], dxf_sheet=cad["sheet"], dxf_handle=cad["handle"], bars=stock))
    if directory:
        report = dict(case=case, run=run_id, spec=lineage["spec_id"], civil_method=civil["method_version"],
                      drawing_model_hash=model_hash, assembly="sum scheduled net kg by grade and diameter, no waste",
                      members=links, boq=groups)
        (directory / f"column-chain-{case}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
    return f"{len(links)} columns, {sum(map(len, marks.values()))} bar marks, {len(groups)} net steel groups"
