"""Proposed Batch B geometry for tests/diagnostics only; no issued rating."""
from copy import deepcopy
from pathlib import Path
import json
import math

from app.services.calculators.roof_embedded_anchor_fit import propose_narrow_anchor_layout


def proposed_anchor_geometry(grid=66., head=21., diameter=10.):
    # ETA Annex A2 gives min nominal D10 head 19 mm, not a maximum.
    # Proposed 21 mm maximum envelope is a custom QA requirement,
    # not a claim about the manufactured size or a product guarantee.
    return {
        "schema": "scaffold.roof_embedded_anchor_fit/1",
        "detail_ref": "Proposed four-stud modified plate; head maximum envelope declared for QA; not an issued product",
        "basis_ref": "Peikko WELDA Group 09/2024 tables 1-5; ETA-16/0430 Annex C1",
        "stud_diameter_mm": diameter, "head_diameter_mm": head,
        "stud_grid_mm": [grid, grid], "total_depth_mm": 108.,
        "min_axis_edge_mm": 50., "min_axis_spacing_mm": 50.,
        "tolerances_mm": {"plate_dimension": 3., "stud_location": 5., "stud_straightness": 3.,
                          "total_depth": 5., "plate_placement": 2., "cage_placement": 2.},
        "cage": {"nominal_cover_mm": 28., "required_cover_mm": 25., "longitudinal_diameter_mm": 12.,
                 "tie_diameter_mm": 6., "tie_mandrel_diameter_mm": 24., "bar_top_depth_mm": 30.,
                 "bar_bottom_depth_mm": 2672., "tie_first_depth_mm": 45., "tie_spacing_mm": 100.,
                 "tie_count": 27,
                 "concrete_basis_ref": "Proposed cracked C25/30, no strength approval",
                 "reinforcement_basis_ref": "Proposed four corner bars and closed ties, no column design approval"},
        "minimum_metal_clearance_mm": 2.,
    }



def proposed_flush_trial():
    """Use real retained net-shell geometry, select the narrow anchor layout."""
    root = Path(__file__).resolve().parents[1] / "fixtures"
    trial = json.loads((root / "phase28i_batch_b_net_hub_trial.json").read_bytes())
    selection = propose_narrow_anchor_layout(
        proposed_anchor_geometry(), column_mm=(200.,200.,2700.),
        plate_mm=(150.,150.,25.), grid_candidates_mm=[60.,64.,66.,68.,70.,90.],
    )
    assert selection["status"]=="candidate_geometry_found"
    assert selection["selected"]["stud_grid_mm"]==[66.,66.]
    joints={j["node_id"]:j for j in trial["receiving_plate_weight_source"]["joints"]}
    # Two nominal 9 mm throat annular fillets, same 50 mm stem but now
    # physical 100 mm length from flush surface. The component ledger
    # applies gravity at the roof node as in the existing ideal-line
    # model; it is not a continuum weld/stiffness qualification.
    leg=math.sqrt(2)*9.
    volume=leg**2/2*2*math.pi*(25.+leg/3)
    for cid,seat in trial["seats_by_column"].items():
        top=deepcopy(seat["plate_bottom_corners_mm"])
        seat.update(schema="scaffold.roof_fitted_assembly_seat/3",
                    plate_top_corners_mm=top,
                    plate_bottom_corners_mm=[[x,y,z-25.] for x,y,z in top],
                    embedded_plate_thickness_mm=25.,
                    embedded_plate_basis_ref="Proposed modified flush cast-in plate; not issued product or qualified support",
                    anchor_fit=deepcopy(selection["selected"]))
        node=seat["plate_id"].split(":")[0]
        joint=joints[node]
        removed,=[c for c in joint["components"] if c["id"].endswith(":seat-net-annulus")]
        joint["components"].remove(removed)
        x,y,z=joint["point_mm"]
        for end,zz in (("upper",z-leg/3),("lower",z-100.+leg/3)):
            joint["components"].append({
                "id":f"{node}:proposed-stem-fillet-{end}", "volume_mm3":volume,
                "centroid_mm":[x,y,zz], "density_kn_m3":77.,
                "material_basis_ref":"Proposed annular equal-leg weld deposit; nominal mass only",
            })
        trial["bearing_link_trial"]["links_by_column"][cid]["basis_ref"]=(
            "Proposed physical 100 mm solid stem to flush plate top; ideal fixed datum not qualified")
    for detail in trial["weld_source"]["details"]:
        detail["fillet_weld_group"].update(
            schema="scaffold.roof_connection_fillet_welds/2",
            geometry="external_right_angle_equal_leg",
            directional_basis_ref="EN 1993-1-8:2005 4.5.3.2 Eq 4.1; nominal trial",
        )
    return trial,selection


def proposed_anchor_calculation_basis():
    return {
        "schema": "scaffold.roof_embedded_anchor_calculation/1",
        "basis_ref": "Conditional D10 headed stud comparison, cracked C25/30; no product assignment",
        "head_thickness_mm": 7.,
        "head_thickness_bounds_mm": [7.,8.],
        "plate_thickness_bounds_mm": [24.,26.],
        "concrete_fck_mpa": 25.,
        "concrete_E_mpa": 30000.,
        "anchor_E_mpa": 200000.,
        "reinforcement_fyk_mpa": 400.,
    }


def proposed_edge_trial(thickness_mm):
    """Test-only candidate. No qualification of plate stiffness or resistance."""
    trial,selection=proposed_flush_trial()
    for seat in trial["seats_by_column"].values():
        seat["embedded_plate_thickness_mm"]=thickness_mm
        seat["plate_bottom_corners_mm"]=[
            [x,y,z-thickness_mm] for x,y,z in seat["plate_top_corners_mm"]
        ]
        source=proposed_anchor_calculation_basis()
        source["schema"]="scaffold.roof_embedded_anchor_calculation/2"
        source["plate_thickness_bounds_mm"]=[thickness_mm-1.,thickness_mm+1.]
        seat["anchor_calculation"]=source
    return trial,selection
