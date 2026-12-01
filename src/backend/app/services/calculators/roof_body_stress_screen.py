"""Source-bound elastic receiver stress screening and deterministic shell sizing.

A sampled/mesh-discrete elastic von Mises peak is not ultimate joint resistance.
Only explicit nominal trial limits are accepted. Independent material,
stability, weld, fabrication, load basis and mesh convergence remain required.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, NoReturn

from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_BODY_STRESS_SCREEN: "+message)


def _check_response_binding(raw: dict[str, Any], physical: dict[str, Any]) -> None:
    matrix = raw.get("multiport_joint_stiffness")
    if (not isinstance(matrix, dict)
            or matrix.get("physical_source_sha256") != physical_source_digest(raw)
            or physical.get("source_sha256") != digest(matrix)):
        fail("physical response must match exact current matrix and geometry")


def stress_receipt(raw: dict[str, Any], physical: dict[str, Any], rows: list[dict[str, Any]],
                   *, producer_ref: str) -> dict[str, Any]:
    """Bind offline stress recovery to exact solved source and port responses."""
    if not isinstance(producer_ref, str) or not producer_ref.strip():
        fail("explicit independent worker provenance required")
    _check_response_binding(raw, physical)
    return {"schema":"scaffold.roof_receiver_elastic_stress_receipt/1",
            "frame_source_sha256":digest(raw),
            "physical_source_sha256":physical_source_digest(raw),
            "physical_response_sha256":digest(physical),
            "producer_ref":producer_ref,"rows":deepcopy(rows),"capacity_approval":False}


def screen_body_stresses(raw: dict[str, Any], physical: dict[str, Any], receipt: dict[str, Any],
                         *, trial_limit_mpa: float) -> dict[str, Any]:
    """Evaluate complete actual node/case inventory, never issue a rating."""
    if (type(trial_limit_mpa) not in (int,float) or not math.isfinite(trial_limit_mpa)
            or not 0.<trial_limit_mpa<=1000.):
        fail("explicit bounded nominal stress limit required")
    _check_response_binding(raw, physical)
    if (receipt.get("schema")!="scaffold.roof_receiver_elastic_stress_receipt/1"
            or receipt.get("frame_source_sha256")!=digest(raw)
            or receipt.get("physical_source_sha256")!=physical_source_digest(raw)
            or receipt.get("physical_response_sha256")!=digest(physical)
            or receipt.get("capacity_approval") is not False
            or not isinstance(receipt.get("producer_ref"),str)
            or not receipt["producer_ref"].strip()):
        fail("exact current source, response and diagnostic receipt required")
    nodes = set(raw["all_receiver_hubs"]["by_node"])
    cases = set(raw["load_combinations"])
    if nodes!=set(physical["joint_actions"]) or not nodes or not cases:
        fail("actual joint or combination inventory differs")
    if any(set(v)!=cases for v in physical["joint_actions"].values()):
        fail("actual simultaneous response cases differ")
    data=receipt.get("rows")
    if not isinstance(data,list) or any(not isinstance(r,dict) for r in data):
        fail("explicit stress row inventory required")
    by_node={r.get("node_id"):r for r in data}
    if len(by_node)!=len(data) or not set(by_node)<=nodes:
        fail("duplicate or unknown body stress row")
    items={}
    for nid in sorted(nodes):
        r=by_node.get(nid,{})
        names=r.get("cases")
        stresses=r.get("peak_vm_mpa")
        mesh=r.get("mesh_size_mm")
        quality=r.get("minimum_sicn")
        valid=(isinstance(names,list) and all(isinstance(v,str) for v in names)
               and len(names)==len(cases) and set(names)==cases
               and isinstance(stresses,list) and len(stresses)==len(names)
               and all(type(v) in (int,float) and math.isfinite(v) and v>=0. for v in stresses)
               and type(mesh) in (int,float) and 5.<=mesh<=80.
               and type(quality) in (int,float) and 1e-5<quality<=1.)
        if not valid:
            items[nid]={"status":"INCOMPLETE","maximum_utilization":None}
            continue
        peak=max(stresses)
        items[nid]={"status":"PASS" if peak<=trial_limit_mpa else "FAIL",
                    "peak_vm_mpa":peak,"maximum_utilization":peak/trial_limit_mpa,
                    "governing_case":names[stresses.index(peak)],"mesh_size_mm":mesh}
    counts={name.lower():sum(r["status"]==name for r in items.values())
            for name in ("PASS","FAIL","INCOMPLETE")}
    return {"schema":"scaffold.roof_receiver_elastic_stress_screen/1",
            "scope":"discrete_elastic_body_stress_nominal_trial_only",
            "physical_source_sha256":physical_source_digest(raw),
            "physical_response_sha256":digest(physical),
            "trial_limit_mpa":trial_limit_mpa,"required":len(nodes),
            "counts":counts,"items":items,
            "all_within_trial_limit":counts["pass"]==len(nodes),
            "capacity_approval":False}


def next_shell_option(raw: dict[str, Any], physical: dict[str, Any], receipt: dict[str, Any],
                      *, trial_limit_mpa: float, catalog_mm: list[float]) -> dict[str, Any]:
    """Find the next larger thickness for every failing nonbearing shell.

    The result is a proposal for another real FEM/frame solve, not a pass.
    No reduction of passing sections; missing, solid or exhausted items block
    the automatic step and are reported rather than silently ignored.
    """
    if (not isinstance(catalog_mm,list) or not catalog_mm
            or any(type(v) not in (int,float) or not math.isfinite(v) or not 6.<=v<=30.
                   for v in catalog_mm) or len(set(catalog_mm))!=len(catalog_mm)):
        fail("explicit distinct bounded thickness catalog required")
    screen=screen_body_stresses(raw,physical,receipt,trial_limit_mpa=trial_limit_mpa)
    choices=sorted(catalog_mm)
    sizes={}
    blocked={}
    for nid,row in screen["items"].items():
        if row["status"]=="PASS":
            continue
        if row["status"]=="INCOMPLETE":
            blocked[nid]="missing_complete_stress_evidence"
            continue
        if nid+":SHAFT" in physical["ports_by_node"][nid]:
            blocked[nid]="solid_bearing_head_requires_separate_design"
            continue
        current=raw["all_receiver_hubs"]["by_node"][nid]["wall_thickness_mm"]
        next_size=next((t for t in choices if t>current),None)
        if next_size is None:
            blocked[nid]="thickness_catalog_exhausted"
        else:
            sizes[nid]=next_size
    if len(sizes)>16:
        blocked["family"]="bounded_resize_inventory_exceeded"
    status="blocked" if blocked else "within_trial" if not sizes else "resize_required"
    return {"status":status,"screen":screen,"blocked":blocked,
            "sizes_by_roof":{raw["roof_plane_id"]:sizes} if sizes and not blocked else {},
            "capacity_approval":False}
