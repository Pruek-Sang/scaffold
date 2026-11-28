"""Bounded opt-in receiver design loop using an injected physical FEM worker.

This orchestrates actual geometry, all-body stiffness, global frame actions
and elastic body stress. It does not select material grades or issue ratings;
full assembly search acceptance retains its independent engineering gates.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from copy import deepcopy
from typing import Any

from app.services.calculators.roof_body_stress_screen import (
    next_shell_option,
    stress_receipt,
)
from app.services.calculators.roof_framing_draft import (
    KEY,
    calculate_draft_gravity_reactions,
    propose_roof_framing,
)
from app.services.calculators.roof_framing_search import (
    ASSEMBLY_SCHEMA,
    MAX_CANDIDATES,
    _assembly_screen,
    validate_search_declaration,
)
from app.services.calculators.roof_multiport_qualification import CATALOG
from app.services.calculators.roof_multiport_reanalysis import digest
from app.services.calculators.roof_receiver_geometry import resize_receiver_shells
from app.services.calculators.roof_shell_matrix_producer import (
    prepare_full_receiver_profile,
)


def fail(message: str) -> None:
    raise ValueError("ROOF_RECEIVER_DESIGN_LOOP: "+message)


def evaluate_body_iteration(raw: dict[str, Any], report: dict[str, Any],
                            rows: list[dict[str, Any]], declaration: dict[str, Any],
                            *, producer_ref: str, trial_limit_mpa: float,
                            catalog_mm: list[float]) -> dict[str, Any]:
    """Finish one actual solved iteration; report independent rejection reasons."""
    if report.get("source_sha256")!=digest(raw):
        fail("frame report does not belong to current physical input")
    physical=report["multiport_reanalysis"]
    receipt=stress_receipt(raw,physical,rows,producer_ref=producer_ref)
    plan=next_shell_option(raw,physical,receipt,trial_limit_mpa=trial_limit_mpa,catalog_mm=catalog_mm)
    return {"frame_source_sha256":digest(raw),"stress_receipt":receipt,
            "resize_plan":plan,"assembly_screen":_assembly_screen({raw["roof_plane_id"]:report},declaration),
            "capacity_approval":False}


def run_receiver_body_search(snapshot: dict[str, Any], declaration: dict[str, Any],
                             worker_factory: Callable[[], Any], *, producer_ref: str,
                             trial_limit_mpa: float, catalog_mm: list[float],
                             max_rounds: int = 3, mesh_size_mm: float = 40.) -> dict[str, Any]:
    """Repeat real rebuild/solve/recover/resize until trial pass or bounded stop.

    One complete unrated roof and explicit material/section/load seed only.
    A worker context must support both matrix production and same-mesh stress
    recovery. Each new round rebuilds the entire inventory and recomputes all
    simultaneous frame combinations. No stale load envelopes or local results.
    """
    d=validate_search_declaration(declaration)
    if (d["schema"]!=ASSEMBLY_SCHEMA or len(d["candidate_profiles"])!=1
            or {"shell_resize_options","corner_relief_options_mm"}&d.keys()
            or type(max_rounds) is not int or not 1<=max_rounds<=MAX_CANDIDATES
            or type(mesh_size_mm) not in (int,float) or not 5.<=mesh_size_mm<=80.
            or type(trial_limit_mpa) not in (int,float) or not math.isfinite(trial_limit_mpa)
            or not 0.<trial_limit_mpa<=1000.
            or not isinstance(catalog_mm,list) or not catalog_mm
            or any(type(v) not in (int,float) or not math.isfinite(v) or not 6.<=v<=30. for v in catalog_mm)
            or len(set(catalog_mm))!=len(catalog_mm)
            or not isinstance(producer_ref,str) or not producer_ref.strip()):
        fail("one bounded unrated seed, explicit trial basis and worker provenance required")
    profile=deepcopy(d["candidate_profiles"][0])
    gravity=profile["gravity_analysis"]
    if (len(gravity.get("all_receiver_hubs_by_roof",{}))!=1
            or gravity.get(CATALOG) not in (None,[])):
        fail("one actual roof and no issued rating selection required")
    gravity[CATALOG]=[]
    history=[]
    for i in range(1,max_rounds+1):
        with worker_factory() as worker:
            candidate=prepare_full_receiver_profile(snapshot,profile,worker,mesh_size_mm=mesh_size_mm)
            proposal=propose_roof_framing(snapshot,candidate)
            roof,=proposal["ancillary_geometry"]["roof_planes"]
            raw=roof["properties"]["frame_analysis"]
            reports=calculate_draft_gravity_reactions(proposal,proposal[KEY])
            report=reports[roof["id"]]
            physical=report["multiport_reanalysis"]
            rows=[worker.recover_stresses(nid,physical["joint_actions"][nid],raw["load_combinations"],
                                          raw["joint_self_weight"]["case"])
                  for nid in sorted(raw["all_receiver_hubs"]["by_node"])]
            evaluated=evaluate_body_iteration(raw,report,rows,d,producer_ref=producer_ref,
                                               trial_limit_mpa=trial_limit_mpa,catalog_mm=catalog_mm)
        plan=evaluated["resize_plan"]
        history.append({"round":i,"profile_id":candidate["profile_id"],
                        "frame_source_sha256":evaluated["frame_source_sha256"],
                        "stress_receipt_sha256":digest(evaluated["stress_receipt"]),
                        "resize_plan":plan,"assembly_status":evaluated["assembly_screen"]["status"],
                        "assembly_reasons":evaluated["assembly_screen"]["reasons"]})
        if plan["status"]!="resize_required" or i==max_rounds:
            status=plan["status"] if plan["status"]!="resize_required" else "round_limit_reached"
            return {"schema":"scaffold.roof_receiver_body_design_loop/1","status":status,
                    "history":history,"profile":candidate,"report":report,"evaluation":evaluated,
                    "capacity_approval":False}
        profile=resize_receiver_shells(candidate,plan["sizes_by_roof"])
        profile["profile_id"]+="--BODY-R"+str(i+1)
        profile["gravity_analysis"][CATALOG]=[]
    raise RuntimeError("unreachable bounded design loop")
