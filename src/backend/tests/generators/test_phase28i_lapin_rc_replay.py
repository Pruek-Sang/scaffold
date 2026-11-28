"""Reference RC section screen must consume the actual coupled column replay."""
import math
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_framing_search import _assembly_screen
from tests.generators.test_phase28i_raised_shaft import fitted as inset_fixture
from tests.generators.test_phase28i_raised_shaft import raised_trial as raised_fixture
from tests.helpers.roof_member_search import member_search_declaration

fitted=inset_fixture
raised_trial=raised_fixture


def test_actual_column_cage_reference_is_replayed_and_incomplete(raised_trial):
    source,profile,_,_,base=raised_trial
    candidate=deepcopy(profile)
    g=candidate["gravity_analysis"]
    g["coupled_plate_contacts"]["support_stack"]["rc_section_screen"]={
        "schema":"scaffold.lapin_rc_upper_midsection_screen/1",
        "basis_ref":"Conditional C25/30 and B400 comparison; not design approval",
        "alpha_cc":.85,"gamma_c":1.5,"gamma_s":1.15}
    proposal=draft.propose_roof_framing(source,candidate)
    report,=draft.calculate_draft_gravity_reactions(proposal,proposal[draft.KEY]).values()
    assert "rc_section_screen" not in base
    assert report["equilibrium"]==base["equilibrium"]
    screen=report["rc_section_screen"]
    assert len(screen["columns"])==4
    assert len(screen["lower_columns_without_cages"])==4
    assert not screen["capacity_approval"] and not report["capacity_approval"]
    for cid,col in screen["columns"].items():
        bid=col["bearing_id"]
        name=report["bearing_nodes"][bid]["support_node_id"]
        assert col["bar_area_mm2"]==pytest.approx(math.pi*col["bar_diameter_mm"]**2)
        assert set(col["combinations"])==set(report["equilibrium"])
        for case,row in col["combinations"].items():
            raw=report["coupled_plate_contacts"]["cases"][case]["column_stack_replay"][name]["columns"][0]
            assert raw["column_id"]==cid
            end=np.array(raw["end_forces_on_member_kn_knm"])
            mid=raw["midsection_actions"]
            assert row["compression_positive_kn"]==mid["compression_positive_kn"]
            assert min(-end[0,2],end[1,2])-1e-8 <= row["compression_positive_kn"] <= max(-end[0,2],end[1,2])+1e-8
            np.testing.assert_allclose(row["moments_abs_knm"],abs((end[0,3:5]-end[1,3:5])/2),atol=1e-9)
    decl=member_search_declaration()
    decl.update(strength_combinations=["STR_GRAVITY","UP"],serviceability_combinations=[c for c in report["equilibrium"] if c!="STR_GRAVITY"])
    rejected=_assembly_screen({"R":report},decl)
    assert "assembly_rc_lower_column_cage_missing" in rejected["reasons"]
    assert "assembly_flexible_contact_qualification_missing" in rejected["reasons"]
    plane,=proposal["ancillary_geometry"]["roof_planes"]
    plane={**plane,"vertices":[p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]}
    plane["properties"]["frame_analysis_report"]=report
    context=draft._full_bearing_composition(proposal)
    assert validate_roof_frame_analysis(plane,context)==report
    tampered=deepcopy(plane)
    next(iter(tampered["properties"]["frame_analysis_report"]["rc_section_screen"]["columns"].values()))["bar_area_mm2"] *= 2.
    with pytest.raises(ValueError,match="saved analysis differs"):
        validate_roof_frame_analysis(tampered,context)