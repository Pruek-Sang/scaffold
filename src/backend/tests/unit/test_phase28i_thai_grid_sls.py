"""Grid SLS topology and independent polynomial controls."""
from copy import deepcopy

import pytest
from numpy.polynomial import Polynomial

from app.services.calculators.roof_thai_grid_sls import (
    _peak_difference,
    grid_paths,
)


def grid(rotated=False):
    xs = [0., 500., 4500., 8475.]
    ys = [0., 1500., 3000., 4500., 6000.]
    joints, by_member, rows = {}, {}, []
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            z = 6000. + (1500. - abs(y-3000.))*.5
            joints[f"N{i}_{j}"] = {"point_mm": [y, x, z] if rotated else [x, y, z]}
    def add(role, a, b):
        mid = f"M{len(rows)}"
        rows.append({"id": mid, "role": role})
        by_member[mid] = {"start": a+":"+mid, "end": b+":"+mid}
    for i in range(len(xs)):
        for j in range(len(ys)-1):
            add("rafter", f"N{i}_{j}", f"N{i}_{j+1}")
        add("tie", f"N{i}_1", f"N{i}_3")
    for j in range(len(ys)):
        for i in range(len(xs)-1):
            add("eave_beam" if j in (1, 3) else "purlin", f"N{i}_{j}", f"N{i+1}_{j}")
    bearings = {f"B{i}_{j}": {"node_id": f"N{i}_{j}"} for i in (1, 2) for j in (1, 3)}
    return joints, bearings, by_member, {"members": rows}


@pytest.mark.parametrize("rotated", [False, True])
def test_grid_actual_spans_and_all_members(rotated):
    joints, bearings, members, layout = grid(rotated)
    paths = grid_paths(joints, bearings, members, layout)
    mids = [m for path in paths for m in path["member_ids"]]
    assert sorted(mids) == sorted(members)
    primary = [p for p in paths if p["role"] == "eave_beam"]
    assert len(primary) == 6
    assert {p["interval_mm"][1]-p["interval_mm"][0] for p in primary} == {500., 4000., 3975.}
    rafters = [p for p in paths if p["role"] == "rafter"]
    assert len(rafters) == 12
    assert all(p["interval_mm"][1]-p["interval_mm"][0] == 3000.
               for p in rafters if p["kind"] == "supported")
    assert all(p["supports"][0]["ports"] == [p["supports"][0]["node"]+":SHAFT"] for p in primary)
    assert all(p["axis"] == int(rotated) for p in primary)


@pytest.mark.parametrize("defect", ["missing_edge", "wrong_role", "missing_bearing", "warped", "extra"])
def test_bad_topology_cannot_pass(defect):
    joints, bearings, members, layout = deepcopy(grid())
    if defect == "missing_edge":
        members.pop(layout["members"].pop()["id"])
    elif defect == "wrong_role":
        layout["members"][0]["role"] = "purlin"
    elif defect == "missing_bearing":
        bearings.pop(next(iter(bearings)))
    elif defect == "warped":
        joints["N0_2"]["point_mm"][2] += 10.
    else:
        layout["members"].append({"id": "extra", "role": "tie"})
        members["extra"] = {"start": "N0_0:extra", "end": "N3_4:extra"}
    with pytest.raises(ValueError, match="grid"):
        grid_paths(joints, bearings, members, layout)


def test_exact_polynomial_extremum_and_support_settlement():
    # Independent shape 16*t^2*(1-t)^2: peak 1 mm at midspan;
    # arbitrary unequal support settlements must cancel.
    t = Polynomial([0., 1.])
    p = 16*t*t*(1-t)*(1-t) + 3. + 7.*t
    assert _peak_difference(p, 3., 10.) == pytest.approx(1.)
    assert _peak_difference(p, 3., 3.) == pytest.approx(7.)

def test_port_transport_includes_actual_rotation_and_independent_live_increment():
    from types import SimpleNamespace

    from app.services.calculators.roof_thai_grid_sls import _port_axis_vertical

    node = SimpleNamespace(X=0., Y=0., Z=0.,
                           **{k: {"G": 0., "D": 0.} for k in ("DX", "DY", "DZ", "RX", "RY", "RZ")})
    node.DZ = {"G": .010, "D": .004}
    node.RX = {"G": .002, "D": .001}
    model = SimpleNamespace(nodes={"p": node})
    # Rigid small rotation about X adds +2 mm at Y=1 m.
    assert _port_axis_vertical(model, "p", [0., 1000., 0.], "G", "D", "dead_plus_live") == pytest.approx(12.)
    assert _port_axis_vertical(model, "p", [0., 1000., 0.], "G", "D", "live") == pytest.approx(7.)


def test_grid_field_recovery_separates_load_cases_and_actual_spans():
    from types import SimpleNamespace

    import numpy as np

    from app.services.calculators.roof_thai_grid_sls import assess_grid_paths
    from app.services.calculators.roof_thai_sls import BASIS, V3

    joints, bearings, members, layout = grid()
    nodes, elements = {}, {}

    def node_at(point):
        return SimpleNamespace(X=point[0]/1000., Y=point[1]/1000., Z=point[2]/1000.,
                               **{k: {"G": 0., "D": 0.} for k in ("DX", "DY", "DZ", "RX", "RY", "RZ")})

    class Beam:
        def __init__(self, a, b):
            self.DistLoads = []
            self.PtLoads = []
            self.i_node = a
            self.j_node = b

        def L(self):
            a, b = self.i_node, self.j_node
            return np.linalg.norm([b.X-a.X, b.Y-a.Y, b.Z-a.Z])

        def T(self):
            # Unit-control artificial global-Z field; not a structural solve.
            return np.eye(12)

        def deflection(self, direction, x, case):
            assert direction == "dz"
            t = x/self.L()
            return (.001 if case == "G" else .0004)*16.*t*t*(1.-t)**2

    for mid, ends in members.items():
        for name in ends.values():
            nodes[name] = node_at(joints[name.split(":")[0]]["point_mm"])
        part = Beam(nodes[ends["start"]], nodes[ends["end"]])
        elements[mid] = SimpleNamespace(sub_members={"body": part})
    for row in bearings.values():
        nid = row["node_id"]
        nodes[nid+":SHAFT"] = node_at(joints[nid]["point_mm"])
    request = {"schema": V3, "basis_ref": BASIS, "ceiling": "plastered",
               "total_case": "G", "dead_case": "D"}
    report = assess_grid_paths(request, joints, bearings, elements, members,
                               SimpleNamespace(nodes=nodes), layout)
    assert sorted(report["covered_member_ids"]) == sorted(members)
    for row in report["checks"]:
        assert row["demand_mm"] == pytest.approx(1. if row["effect"] == "dead_plus_live" else .6)
        assert row["limit_mm"] == pytest.approx(row["projected_span_mm"]*
            (2. if row["kind"] == "cantilever" else 1.)/(240. if row["effect"] == "dead_plus_live" else 360.))
    assert not report["capacity_approval"] and "actual_wind" in report["unverified"]
    # W here denotes a second solved state, not a scaled force field.
    for node in nodes.values():
        for k in ("DX", "DY", "DZ", "RX", "RY", "RZ"):
            getattr(node,k)["W"] = 0.
    wind = assess_grid_paths(request, joints, bearings, elements, members,
                             SimpleNamespace(nodes=nodes), layout,
                             wind_increments={"pairs":{"W":"G"},"unmatched":[],
                                              "basis_kind":"synthetic_qa"})["wind_increment_screen"]
    assert wind["within_declared_limits"]
    assert len(wind["checks"])==len(report["checks"])//2
    assert all(r["demand_mm"]==pytest.approx(.6) and r["wind_case"]=="W"
               and r["baseline_case"]=="G" for r in wind["checks"])

