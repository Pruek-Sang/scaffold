"""Independent readback of frozen column segments, grid positions and the steel priced by grade."""
import io
import json
import math
import re
import uuid
from collections import Counter, defaultdict
from decimal import Decimal

import pytest
from openpyxl import load_workbook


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


def _grid_axes(model, framing):
    axes = {}
    for direction in ("X", "Y"):
        rows = (r for r in model["structural_grids_v2"] if r["axis_direction"] == direction)
        by_label = _unique(rows, "axis_label")
        axes[direction] = {label: row["position_m"] for label, row in by_label.items()}
        assert sorted(axes[direction].values()) == pytest.approx(sorted(framing[direction.lower() + "_axes_m"]), abs=.0001)
    return axes


def check_c4_plan_columns(page, model):
    """Recover the PDF transform from the printed scale and actual grid strokes."""
    scale = re.search(r"\b1:(\d+)\b", page.get_text())
    assert scale, "C4 missing plan scale"
    points_per_m = 1000 * 72 / (25.4 * int(scale[1]))
    paths = page.get_drawings()
    grid = [p["rect"] for p in paths if p["items"][0][0] == "l"
            and p["color"] == pytest.approx((0.25, 0.48, 0.35), abs=0.001)]
    axes = model["structural_grids_v2"]
    origins = []
    for direction, sign, strokes in (
        ("X", 1, [r.x0 for r in grid if r.width < 0.01]),
        ("Y", -1, [r.y0 for r in grid if r.height < 0.01]),
    ):
        values = sorted(sign * g["position_m"] * points_per_m for g in axes if g["axis_direction"] == direction)
        assert values and len(strokes) == len(values), (direction, strokes, values)
        offset = min(strokes) - values[0]
        assert sorted(strokes) == pytest.approx([offset + v for v in values], abs=0.01)
        origins.append(offset)

    columns = [c for c in model["columns_v2"] if c["floor_number"] == 1]
    marks = [p["rect"] for p in paths if p["items"][0][0] == "re" and p["width"] == 0.5
             and p["fill"] == pytest.approx((30 / 255, 41 / 255, 59 / 255), abs=0.001)]
    assert columns and len(marks) == len(columns), (len(marks), len(columns))
    for column in columns:
        x = origins[0] + column["x_m"] * points_per_m
        y = origins[1] - column["y_m"] * points_per_m
        matches = [r for r in marks if math.hypot((r.x0 + r.x1) / 2 - x, (r.y0 + r.y1) / 2 - y) < 0.01]
        assert len(matches) == 1, (column["column_label"], x, y, matches)
        mark = matches[0]
        expected = [column[k] * points_per_m for k in ("section_width_m", "section_depth_m")]
        assert [mark.width, mark.height] == pytest.approx(expected, abs=0.01), column["column_label"]
        marks.remove(mark)
    return len(columns)


def _ifc_supports(content, lineage):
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

    columns, footings, pedestals = {}, {}, {}
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    for line in items.values():
        if line.startswith("IFCCOLUMN("):
            result = columns
            guid, name, grid = line.split("'")[1::2]
        elif line.startswith("IFCFOOTING("):
            result, grid = footings, None
            guid, name = line.split("'")[1::2]
        elif line.startswith("IFCMEMBER(") and line.endswith(".POST.);") and ",'PED-" in line:
            # King posts are also IFCMEMBER.POST. A pedestal has its support code as Tag.
            result = pedestals
            guid, name, grid = line.split("'")[1::2]
        else:
            continue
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
    return columns, footings, pedestals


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
            role, designation = row[1].removeprefix(bar["member_id"] + " Column ").split()
            assert role in ("Main", "Tie") and designation == f"({'DB' if role == 'Main' else 'RB'}{row[2]})", no
            marks[bar["member_id"]].append(dict(mark=no, role=role, qty=row[4], diameter_mm=row[2], length_m=row[3],
                                                weight_kg=row[5], grade=row[6], boq_ref=ref))
    priced = _unique((r for r in boq if str(r[10]).startswith("boq.civil_v2.rebar.")), 10)
    assert totals.keys() == priced.keys(), totals.keys() ^ priced.keys()
    for ref, weight in totals.items():
        row = priced[ref]
        assert row[5] == "kg" and Decimal(str(row[4])) == weight, (ref, row[4], weight)
    assert sum(totals.values()) == Decimal(str(takeoff["summary"]["total_rebar_kg"]))
    return marks, {k: dict(item=r[0], net_kg=r[4], price_status=r[8]) for k, r in priced.items()}


def _check_member(column, axes, storey, product, run_id):
    key = column["id"]
    grid = column["properties"]["grid_ref"]
    x_label, y_label = grid.split("-")
    assert (storey["id"], storey["floor_number"]) == (column["floor_id"], column["floor_number"]), key
    grid_xyz = (axes["X"][x_label], axes["Y"][y_label], storey["elevation_m"])
    assert product["grid"] == grid and product["identity"] == uuid.uuid5(uuid.UUID(run_id), f"col:{key}").int, key
    xyz = [column[k] for k in ("x_m", "y_m", "z_bottom_m")]
    assert grid_xyz == pytest.approx(xyz, abs=.0001), key
    dimensions = [column[k] for k in ("section_width_m", "section_depth_m", "height_m")]
    assert product["xyz"] == pytest.approx(xyz, abs=.0001), key
    assert product["dimensions"] == pytest.approx(dimensions, abs=.0001), key


def splice_m(diameter, materials):
    """Class B tension splice of ACI 318-19 Table 25.4.2.3 and 25.5.2.1, in 10 mm steps, at least 300 mm."""
    factor = 2.1 if diameter <= 19 else 1.7
    length = 1.3 * materials["fy_main_mpa"] / (factor * math.sqrt(materials["fc_mpa"])) * diameter
    return max(300, 10 * math.ceil(length / 10 - 1e-9)) / 1000


def hooked_bars_mm(model, beam_designs):
    """Smallest beam bar that hooks in each column, found from the plan: a beam end with no beam on its other side."""
    columns = model["columns_v2"]
    ground = min(c["floor_number"] for c in columns)
    found = defaultdict(list)
    ends = [(b["floor_number"], b["axis"], (b[f"{end}_x_m"], b[f"{end}_y_m"]), b["id"])
            for b in model["beams_v2"] for end in ("start", "end")]
    size = {d["beam_id"]: d["main_bar_diameter_mm"] for d in beam_designs}
    for column in columns:
        spot = column["x_m"], column["y_m"]
        # The joint of a beam belongs to the storey below its floor.
        for floor in {column["floor_number"] + 1} | ({ground} if column["floor_number"] == ground else set()):
            for axis in "XY":
                here = {key for number, way, end, key in ends
                        if (number, way) == (floor, axis) and math.dist(end, spot) <= .02}
                if len(here) == 1:
                    found[column["id"]].append(size[here.pop()])
    for ring in (model.get("roof_structure_v2") or {}).get("ring_beams") or ():
        for key in ring["column_ids"]:
            found[key].append(ring["design"]["bar_mm"])
    return {key: min(sizes) for key, sizes in found.items()}


def _cuts(stock, dimensions, materials, design, place, hooked_mm=None):
    """Replay the scheduled column lengths. `place` is "through", "top", "below_stub" or "stub"."""
    width, depth, height = dimensions
    by_role = _unique(stock, "role")
    assert by_role.keys() == {"Main", "Tie"}
    main, tie = by_role["Main"], by_role["Tie"]
    assert (main["qty"], main["diameter_mm"], main["grade"]) == (
        design["bar_count"], design["bar_diameter_mm"], materials["main_rebar_grade"])
    assert design["passed"] and (design["width_mm"] / 1000, design["depth_mm"] / 1000) == pytest.approx((width, depth))
    ratio = design["bar_count"] * math.pi * design["bar_diameter_mm"] ** 2 / 4 / (design["width_mm"] * design["depth_mm"])
    assert .01 <= ratio <= .04
    # ACI 318-19 25.4.3.3: ties at most eight diameters apart confine a hook, in 5 mm steps. Other columns keep 150 mm.
    pitch = min(150, 5 * (8 * int(hooked_mm) // 5)) if hooked_mm else 150
    assert design["tie_spacing_mm"] == pitch, (tie["mark"], design["tie_spacing_mm"], pitch)
    assert (tie["qty"], tie["diameter_mm"], tie["grade"]) == (
        max(6, math.ceil(height * 1000 / pitch - 1e-9) + 1), 9, materials["tie_rebar_grade"])
    perimeter = 2 * ((width - .08) + (depth - .08))
    lap = splice_m(main["diameter_mm"], materials) if place in ("through", "stub") else 0
    cover = .04 if place != "through" else 0  # A bar without a column above stops one cover below the head.
    assert main["length_m"] == pytest.approx(height + lap - cover, abs=.0006), main["mark"]
    assert tie["length_m"] == round(perimeter + .15, 3), tie["mark"]
    return dict(main_mark=main["mark"], height_m=height, main_cut_m=main["length_m"],
                lap_m=lap, tie_mark=tie["mark"], tie_perimeter_m=round(perimeter, 4),
                tie_allowance_m=.15, tie_cut_m=tie["length_m"], embedment_m=None,
                status="PRELIMINARY", basis="ACI 318-19 class B splice. The engineer confirms the splice position.")


def _stack_receipts(links, reactions, foundations, pads, pedestals, ground, run_id):
    """Match a support by label AND position. Record the unresolved depth below the slab separately."""
    from app.services.calculators.foundation_source import FOOTING_TOP_BELOW_SLAB_M

    namespace = uuid.UUID(run_id)
    by_stack = defaultdict(list)
    for member in links:
        by_stack[member["stack_id"]].append(member)
    loads = _unique(reactions, "stack_id")
    assert loads.keys() == by_stack.keys()
    assert {m["footing"] for m in links} == foundations.keys() == pads.keys()
    underside = ground["elevation_m"] - ground["slab_thickness_m"]
    receipts = []
    matched_posts = set()
    for stack, rows in by_stack.items():
        rows.sort(key=lambda m: m["floor"])
        first, reaction = rows[0], loads[stack]
        code, grid, label = first["footing"], first["grid"], first["member_id"]
        assert stack == str(uuid.uuid5(namespace, f"v2-stack:{label}")), label
        assert (reaction["floor1_column_id"], reaction["column_label"], reaction["grid_ref"]) == (
            first["column_id"], label, grid), stack
        xy = first["xyz_m"][:2]
        assert xy == pytest.approx([reaction["x_m"], reaction["y_m"]], abs=.0001), label
        pad, product = foundations[code], pads[code]
        center = [pad["center_x_m"], pad["center_y_m"]]
        owners = pad.get("member_column_labels") or [pad["column_label"]]
        coords = pad.get("column_coords_m") or [center]
        assert len(owners) == len(coords) and owners.count(label) == 1, (code, label)
        assert coords[owners.index(label)] == pytest.approx(xy, abs=.0001), (code, label)
        assert product["identity"] == uuid.uuid5(namespace, f"fnd:{code}").int, code
        assumed = pad.get("top_z_m") is None or pad.get("top_level_status") == "ASSUMED"
        top = underside - FOOTING_TOP_BELOW_SLAB_M if pad.get("top_z_m") is None else pad["top_z_m"]
        assert product["xyz"] == pytest.approx([*center, top - pad["depth_m"]], abs=.0001), code
        assert product["dimensions"] == pytest.approx(
            [pad["width_m"], pad["length_m"], pad["depth_m"]], abs=.0001), code
        # The IFC post reaches the base of the column, while the C4 register
        # measures only the clear distance to the underside of the ground slab.
        rise = first["xyz_m"][2] - top
        post = None
        if rise > .01:
            name = f"PED-{grid}"
            matched_posts.add(name)
            post = pedestals[name]
            assert post["grid"] == code, name  # IFC Tag is the footing code on a post.
            assert post["identity"] == uuid.uuid5(namespace, "ped:ped-" + first["column_id"]).int, name
            assert post["xyz"] == pytest.approx([*xy, top], abs=.0001), name
            assert post["dimensions"][2] == pytest.approx(rise, abs=.0001), name
        previous = ground["elevation_m"]
        for number, member in enumerate(rows, 1):
            assert (member["floor"], member["grid"], member["footing"]) == (number, grid, code), stack
            assert member["column_id"] == str(uuid.uuid5(namespace, f"v2-col:{label}:F{number}")), stack
            assert member["xyz_m"] == pytest.approx([*xy, previous], abs=.0001), member["member_id"]
            previous = member["xyz_m"][2] + member["dimensions_m"][2]
        receipts.append(dict(stack_id=stack, grid=grid, footing=code, footing_ifc_guid=product["guid"],
                             footing_top_m=round(top, 4), footing_top_assumed=assumed,
                             slab_underside_m=round(underside, 4), gap_below_slab_m=round(underside - top, 4),
                             pedestal_ifc_height_m=post["dimensions"][2] if post else None,
                             pedestal_ifc_guid=post["guid"] if post else None,
                             pedestal_detail="PRELIMINARY" if pad.get("pedestals") else "HOLD", members=[r["member_id"] for r in rows],
                             top_m=round(previous, 4)))
    assert matched_posts == pedestals.keys()
    return receipts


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

    framing = civil["framing"]
    assert len(columns) == framing["column_count_total"]
    assert sum(c["floor_number"] == 1 for c in columns.values()) == framing["column_count_floor1"]
    storeys = _unique(viewer["storeys"], "id")
    axes = _grid_axes(input_model, framing)
    products, pads, pedestals = _ifc_supports(files["BIM-MODEL"], lineage)
    books = {}
    for code in ("REBAR-SCHEDULE", "BOQ-CONC"):
        book = load_workbook(io.BytesIO(files[code]), data_only=True)
        _lineage(dict(book["metadata"].values), lineage)
        books[code] = book[code].values
    marks, groups = _stock(books["REBAR-SCHEDULE"], books["BOQ-CONC"], civil["rebar_takeoff"])
    assert marks.keys() == by_label.keys() == products.keys() and marks
    links = []
    hooked = (hooked_bars_mm(input_model, civil["beam_designs"])
              if civil["profile"]["framing_policy"].get("edge_hook_rule") else {})
    designs = _unique(civil["column_designs"], "column_label")
    assert designs.keys() == by_label.keys()
    upper = {(c["stack_id"], c["floor_number"]): c for c in columns.values()}

    def stub(row):
        return bool(row and row["properties"].get("terrace_curb_stub"))

    for label, column in by_label.items():
        above = upper.get((column["stack_id"], column["floor_number"] + 1))
        place = "stub" if stub(column) else "below_stub" if stub(above) else "through" if above else "top"
        key, floor = column["id"], column["floor_number"]
        product = products[label]
        _check_member(column, axes, storeys[column["floor_id"]], product, run_id)
        xy = product["xyz"][:2]
        supports = [f["footing_code"] for f in input_model["foundations_v2"]
                    if any(math.dist(xy, p) < .0001 for p in
                           (f.get("column_coords_m") or [[f["center_x_m"], f["center_y_m"]]]))]
        assert len(supports) == 1, (label, supports)
        stock = sorted(marks[label], key=lambda r: r["mark"])
        assert len(stock) == 2, label
        links.append(dict(member_id=label, column_id=key, stack_id=column["stack_id"], floor=floor, grid=product["grid"],
                          footing=supports[0], xyz_m=product["xyz"], dimensions_m=product["dimensions"],
                          ifc_guid=product["guid"], bars=stock,
                          cuts=_cuts(stock, product["dimensions"], civil["profile"]["materials"], designs[label], place, hooked.get(key))))
    foundations = _unique(input_model["foundations_v2"], "footing_code")
    assert foundations == _unique(civil["foundations"], "footing_code")
    ground, = [s for s in storeys.values() if s["floor_number"] == 1]
    stacks = _stack_receipts(links, framing["column_reactions"], foundations, pads, pedestals, ground, run_id)
    if directory:
        report = dict(case=case, run=run_id, spec=lineage["spec_id"], civil_method=civil["method_version"],
                      civil_bundle_hash=civil["bundle_hash"], assembly="sum scheduled net kg by grade and diameter, no waste",
                      members=links, stacks=stacks, boq=groups)
        (directory / f"column-chain-{case}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
    return f"{len(stacks)} stacks, {len(links)} columns, {sum(map(len, marks.values()))} bar marks, {len(groups)} net steel groups"
