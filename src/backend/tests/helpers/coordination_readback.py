"""Read the saved STEP graph, independently of the scene and IFC writers."""
import math
import re
from collections import Counter
from itertools import pairwise

import pytest


def check_axes(text, viewer, electrical, works, legs):
    layers = viewer["layers"]
    conduits, site = layers["conduits"], layers["site_routes"]
    assert Counter(p["id"] for p in site) == Counter(p["id"] for p in works["pipes"])
    assert Counter(p["id"] for p in layers["site_nodes"]) == Counter(n["id"] for n in works["nodes"])
    by_id = {p["id"]: p for p in site}
    for p in works["pipes"]:
        assert all(by_id[p["id"]][k] == p[k] for k in ("points", "from", "to", "system", "length_m"))
        assert by_id[p["id"]]["dn_mm"] == p["diameter_mm"]
    by_leg = {r["id"]: r for r in conduits}
    assert len(legs) == len(conduits) == len(by_leg)
    for row in legs:
        route = by_leg[f"{row[0]}:{row[1]}"]
        assert (route["from"], route["to"], route["conductors"], route["dn_mm"]) == (row[2], row[3], row[10], row[9])
        assert route["length_m"] == pytest.approx(row[6], abs=.0001)
    for circuit in electrical["circuits"]:
        expected = Counter(tuple(sorted((tuple(seg["from"]), tuple(seg["to"]))))
                           for seg in circuit["branch_route"]["segments"])
        actual = Counter(tuple(sorted(tuple(round(v*10000) for v in p) for p in pair))
                         for leg in conduits if leg["circuit_id"] == circuit["circuit_id"]
                         for pair in pairwise(leg["points"]))
        assert actual == expected, circuit["circuit_id"]
    check_step(text, viewer)


def check_step(text, viewer):
    layers = viewer["layers"]
    items = {key: row for key, row in (line.split("=", 1) for line in text.splitlines() if line.startswith("#"))}
    def refs(line):
        return re.findall(r"#\d+", line)
    def point(key):
        return tuple(map(float, items[key].split("((")[1].split("))")[0].split(",")))
    def origin(key):
        return point(refs(items[refs(items[key])[-1]])[0])
    def placement(line):
        local, shape = refs(line)[-2:]
        storey = refs(items[local])[0]
        return tuple(a+b for a, b in zip(origin(storey), origin(local), strict=True)), shape
    floors = {r["id"]: r["elevation_m"] for r in viewer["storeys"]}
    properties = {}
    for line in items.values():
        if line.startswith("IFCRELDEFINESBYPROPERTIES("):
            element, pset = refs(line)[-2:]
            if "'ScaffoldRoute'" in items[pset]:
                assert element not in properties
                properties[element] = [items[k] for k in refs(items[pset])[1:]]
    axis_entities = {}
    anchors = {}
    for entity, line in items.items():
        if line.startswith("IFCANNOTATION("):
            anchors[line.split("'")[3]] = line
        if not line.startswith(("IFCPIPESEGMENT(", "IFCCABLECARRIERSEGMENT(", "IFCCABLESEGMENT(")):
            continue
        if "Preliminary centreline only." in line:
            key = line.split("'")[3]
            assert key not in axis_entities
            axis_entities[key] = (entity, line)
    cooling = layers.get("cooling_routes", [])
    data = layers.get("communication_routes", [])
    assert len(axis_entities) == len(layers["conduits"]) + len(layers["site_routes"]) + len(cooling) + len(data)
    lengths = {"site_routes": "SitePipeLength", "conduits": "ConduitLength", "cooling_routes": "CoolingPipeLength",
               "communication_routes": "ConduitLength"}
    for layer, length_key in lengths.items():
        kind = "IFCCABLECARRIERSEGMENT" if layer in {"conduits", "communication_routes"} else "IFCPIPESEGMENT"
        for r in layers.get(layer, []):
            overhead = r["id"].endswith(":DROP")  # The line of the internet provider, not a conduit.
            entity, line = axis_entities[r["id"]]
            props = properties[entity]
            for key, value in (("CableLength" if overhead else length_key, r["length_m"]), ("NominalDiameter", r["dn_mm"] / 1000)):
                matches = [p for p in props if p.startswith(f"IFCPROPERTYSINGLEVALUE('{key}',")]
                assert len(matches) == 1, (r["id"], key)
                assert float(matches[0].split("IFCLENGTHMEASURE(")[1].split(")")[0]) == pytest.approx(value, abs=1e-6)
            assert any("'ClashReady',$,IFCBOOLEAN(.F.)" in p for p in props)
            assert line.startswith(("IFCCABLESEGMENT" if overhead else kind)+"(")
            zero, shape = placement(line)
            assert zero == pytest.approx((0, 0, floors[r["floor_id"]]), abs=.0001)
            rep = items[refs(items[shape])[-1]]
            assert "'Axis','Curve3D'" in rep
            path = items[refs(rep)[-1]]
            assert path.startswith("IFCPOLYLINE")
            points = [tuple(a+b for a, b in zip(point(k), zero, strict=True)) for k in refs(path)]
            for actual, expected in zip(points, r["points"], strict=True):
                assert math.dist(actual, expected) < .0002, r["id"]
    units = {line.split("'")[3]: line for line in items.values() if line.startswith("IFCCONDENSER(")}
    assert units.keys() == {unit["id"] for unit in layers.get("cooling_units", [])}
    for unit in layers.get("cooling_units", []):
        (_x, _y, base), shape = placement(units[unit["id"]])
        assert base == pytest.approx(unit["z_m"], abs=.0002)
        solid = items[refs(items[refs(items[shape])[-1]])[-1]]
        assert solid.startswith("IFCEXTRUDEDAREASOLID(") and solid.endswith(f",{unit['height_m']:.4f});"), unit["id"]
    spots = {line.split("'")[3]: line for line in items.values() if line.startswith(
        ("IFCOUTLET(", "IFCCOMMUNICATIONSAPPLIANCE(", "IFCAUDIOVISUALAPPLIANCE(", "IFCJUNCTIONBOX(")) and ".POWEROUTLET." not in line}
    assert spots.keys() == {point["id"] for point in layers.get("communication_points", [])}
    for point in layers.get("communication_points", []):
        xyz, _ = placement(spots[point["id"]])
        assert xyz == pytest.approx((point["x_m"], point["y_m"], point["z_m"]), abs=.0002)
    for node in layers["site_nodes"]:
        xyz, _ = placement(anchors[node["id"]])
        assert xyz == pytest.approx((node["x_m"], node["y_m"], node["level_m"]), abs=.0002)
