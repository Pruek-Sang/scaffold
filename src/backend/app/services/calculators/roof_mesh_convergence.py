"""Compare independently remeshed receiver port matrices on one physical source.

The generalized eigenvalues compare energy on the full deformational
subspace, including weak modes that a matrix norm alone may hide.
A two-grid comparison is a numerical sensitivity screen, not a certified
error estimator, material resistance, or independent solver validation.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.linalg import eigvalsh, null_space

from app.services.calculators.roof_multiport_reanalysis import (
    SCHEMA,
    digest,
    physical_source_digest,
    validate_port,
)
from app.services.calculators.roof_shell_matrix_producer import receiver_requests


def fail(message: str) -> None:
    raise ValueError("ROOF_MESH_CONVERGENCE: " + message)


def compare_receiver_matrices(
    request: dict[str, Any], coarse: dict[str, Any], fine: dict[str, Any],
    *, energy_tolerance: float, gravity_tolerance: float,
) -> dict[str, Any]:
    """Check both matrices on exact port geometry/mass and a common DOF basis."""
    for value in (energy_tolerance, gravity_tolerance):
        if type(value) not in (int, float) or not math.isfinite(value) or not 0. < value < 1.:
            fail("explicit finite relative tolerances between zero and one required")
    nid = request["node_id"]
    if (coarse.get("node_id") != nid or fine.get("node_id") != nid
            or not fine.get("mesh_size_mm", math.inf) < coarse.get("mesh_size_mm", 0.)):
        fail("same receiver and strictly smaller nominal mesh required")
    expected = {p["name"]: p["face_mm"] for p in request["ports"]}
    origin = request["point_mm"]
    weight = request["volume_mm3"] * request["density_kn_m3"] / 1e6
    a, ga, q = validate_port(coarse, expected, origin, weight, request["centroid_mm"])
    b, gb, _ = validate_port(fine, expected, origin, weight, request["centroid_mm"])
    order = [6*fine["port_names"].index(name)+i for name in coarse["port_names"] for i in range(6)]
    b = b[np.ix_(order, order)]
    gb = gb[order]
    z = null_space(q.T)
    ar, br = z.T@a@z, z.T@b@z
    ratios = eigvalsh((br+br.T)/2, (ar+ar.T)/2)
    if not np.isfinite(ratios).all() or ratios[0] <= 0.:
        fail("positive finite generalized energy ratios required")
    energy = float(np.max(np.abs(ratios-1.)))
    # Only the deformational gravity redistribution can change; equilibrium
    # has already been checked independently for both matrices.
    gravity = float(np.linalg.norm(z.T@(gb-ga))/weight)
    if not math.isfinite(gravity):
        fail("finite gravity redistribution required")
    return {"node_id": nid, "coarse_sha256": digest(coarse), "fine_sha256": digest(fine),
            "coarse_mesh_mm": coarse["mesh_size_mm"], "fine_mesh_mm": fine["mesh_size_mm"],
            "energy_ratio_min": float(ratios[0]), "energy_ratio_max": float(ratios[-1]),
            "max_relative_energy_change": energy, "relative_gravity_change": gravity,
            "within_declared_tolerances": energy <= energy_tolerance and gravity <= gravity_tolerance}


def compare_roof_matrices(
    roof: dict[str, Any], coarse: dict[str, Any], fine: dict[str, Any],
    *, energy_tolerance: float, gravity_tolerance: float,
) -> dict[str, Any]:
    """Return complete source-bound two-mesh sensitivity for one actual roof."""
    raw = roof["properties"]["frame_analysis"]
    basis = physical_source_digest(raw)
    for row in (coarse, fine):
        if row.get("schema") != SCHEMA or row.get("physical_source_sha256") != basis:
            fail("both mesh sets must belong to the actual physical source")
    requests = {r["node_id"]: r for r in receiver_requests(roof)}
    inventories = []
    for item in (coarse, fine):
        rows = item["rows"]
        by_id = {r["node_id"]: r for r in rows}
        if not by_id or len(by_id) != len(rows) or set(by_id) != set(requests):
            fail("complete unique actual receiver inventory required")
        inventories.append(by_id)
    a, b = inventories
    checks = {nid: compare_receiver_matrices(requests[nid], a[nid], b[nid],
                energy_tolerance=energy_tolerance, gravity_tolerance=gravity_tolerance)
              for nid in sorted(requests)}
    failed = sorted(nid for nid, row in checks.items() if not row["within_declared_tolerances"])
    return {"schema": "scaffold.roof_receiver_two_mesh_screen/1",
            "scope": "two_mesh_deformational_energy_and_gravity_sensitivity_only",
            "physical_source_sha256": basis, "coarse_matrix_sha256": digest(coarse),
            "fine_matrix_sha256": digest(fine), "energy_tolerance": energy_tolerance,
            "gravity_tolerance": gravity_tolerance, "checks": checks, "failed": failed,
            "required": len(checks), "within_tolerance": len(checks)-len(failed),
            "capacity_approval": False}
