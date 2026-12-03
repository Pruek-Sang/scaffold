"""Civil Level 2 Engineering Package (Thai Ministerial Reg. 2566 + ACI 318-19 + AISI S100).

# NOTE (Path Isolation / Zero Regression):
# Legacy V1 calculators stay untouched in `app.services.calculators.civil` (`civil.py`)
# so historical V1 DesignRun replays and 50+ legacy imports remain 100% intact.
# All Civil Level 2 engines live strictly inside this subpackage (`civil_v2/`) —
# isolated from Electrical (`wire_sizer`, `breaker_sizer`) and Sanitary (`sanitary.py`).
"""

from app.services.calculators.civil_v2.combined_footing import design_combined_footing_aci318
from app.services.calculators.civil_v2.cz_purlin_dsm import check_cz_purlin_dsm_and_ec3
from app.services.calculators.civil_v2.footing_aci318 import (
    check_two_way_punching_shear,
    design_isolated_footing_aci318,
    detect_overlapping_isolated_pads,
)
from app.services.calculators.civil_v2.framing_load_path import build_multi_storey_framing_and_load_path
from app.services.calculators.civil_v2.load_combinations import (
    build_load_combinations_v2,
    evaluate_member_combinations,
)
from app.services.calculators.civil_v2.pile_cap import design_pile_cap_aci318
from app.services.calculators.civil_v2.pipeline import run_civil_v2_pipeline
from app.services.calculators.civil_v2.profile_v2 import (
    CIVIL_METHOD_VERSION_V2,
    THAI_2566_LIVE_LOADS_KN_M2,
    resolve_civil_v2_profile,
    resolve_equipment_loads,
    resolve_room_occupancy_load,
)
from app.services.calculators.civil_v2.rc_slab_and_beam import design_rc_beam, design_rc_slab_panel
from app.services.calculators.civil_v2.rebar_takeoff import build_canonical_rebar_and_concrete_takeoff

__all__ = [
    "CIVIL_METHOD_VERSION_V2",
    "THAI_2566_LIVE_LOADS_KN_M2",
    "build_canonical_rebar_and_concrete_takeoff",
    "build_load_combinations_v2",
    "build_multi_storey_framing_and_load_path",
    "check_cz_purlin_dsm_and_ec3",
    "check_two_way_punching_shear",
    "design_combined_footing_aci318",
    "design_isolated_footing_aci318",
    "design_pile_cap_aci318",
    "design_rc_beam",
    "design_rc_slab_panel",
    "detect_overlapping_isolated_pads",
    "evaluate_member_combinations",
    "resolve_civil_v2_profile",
    "resolve_equipment_loads",
    "resolve_room_occupancy_load",
    "run_civil_v2_pipeline",
]
