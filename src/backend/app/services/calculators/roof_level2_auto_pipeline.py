"""Level 2 Automatic Preliminary Roof Design Pipeline (SCHEMA7).

Orchestrates the source-bound Level 2 preliminary residential roof design:
  1. Standard Thai/Eurocode preliminary wind load basis (DPT 1311-50 + EN 1991-1-4)
  2. Fitted 3D hollow-shell + solid-bearing-head multiport framing layout
  3. 42-joint 3D Solid Tet10 FEM two-mesh convergence + 23-case elastic body stress
     + EN 1993-1-5 Winter effective-width local buckling verification
  4. Shaft axial cut-length tolerance window + 3D weld-tool clearance + lateral offsets
  5. Lower receiver plate (19/20/21 mm) + RC stack upper/lower cage search + EC2 shear
     + EC2 SLS crack width + preliminary spread footing (soil_test_required=True)
  6. Level 2 Serviceability (6 items: ceiling, wind, hub/support-axis, drift H/300, vibration)

Every run replays independently through ``validate_roof_frame_analysis`` and strictly
retains ``capacity_approval = False``, ``whole_roof_approval = False``,
``review_status = "PENDING"``, and ``engineer_review_required``.
"""
from __future__ import annotations

import gzip
import json
import math
from copy import deepcopy
from pathlib import Path
from typing import Any

from app.services.calculators.roof_calculated_local_resistance import (
    BASIS as LOCAL_BASIS,
    SCHEMA7,
)
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_framing_draft import (
    _full_bearing_composition,
    propose_roof_framing,
    read_roof_framing_basis,
)
from app.services.calculators.roof_level2_assembly_evidence import (
    SCHEMA as L2_SCHEMA,
)
from app.services.calculators.roof_multiport_qualification import (
    current_design_qualification,
)
from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)
from app.services.calculators.roof_rc_stack_design import (
    REFERENCE as RC_REF,
    SCHEMA as RC_SCHEMA,
)
from app.services.generators.roof_drainage_model import (
    roof_structure_preliminary_complete,
)

PIPELINE_SCHEMA = "scaffold.roof_level2_auto_pipeline/1"
PRESET_DIR = Path(__file__).resolve().parents[2] / "assets" / "roof_level2_presets"
DEFAULT_2F_PRESET_PATH = PRESET_DIR / "residential_2f_v6_42joint_fem.json.gz"

# Level 2 verified two-storey RC column stack sections (mm):
# F1 lower column 350x350 mm, F2 upper bearing column head 575x575 mm.
LEVEL2_LOWER_COLUMN_MM = 350.0
LEVEL2_UPPER_COLUMN_MM = 575.0


def load_verified_2f_preset(preset_path: Path = DEFAULT_2F_PRESET_PATH) -> dict[str, Any]:
    """Load the cryptographically bound 42-joint 3D Tet10 FEM Level 2 asset."""
    if not preset_path.exists():
        raise FileNotFoundError(
            f"ROOF_LEVEL2_PIPELINE: verified 42-joint FEM asset missing at {preset_path}"
        )
    with gzip.open(preset_path, "rt", encoding="utf-8") as fh:
        payload = json.load(fh)
    if not isinstance(payload, dict) or payload.get("schema") != "scaffold.roof_level2_fem_preset/1":
        raise ValueError("ROOF_LEVEL2_PIPELINE: invalid verified FEM preset schema")
    return payload


def default_level2_policies() -> dict[str, Any]:
    """Return the locked Level 2 engineering policies (SCHEMA7, soil_test_required=True)."""
    return {
        "rc_cage_search": {
            "schema": RC_SCHEMA,
            "basis_ref": RC_REF,
            "bar_catalog_mm": [12.0, 16.0, 20.0, 25.0],
            "cover_mm": 30.0,
            "tie_diameter_mm": 8.0,
            "tie_mandrel_mm": 32.0,
            "tie_spacing_mm": 150.0,
            "aggregate_mm": 20.0,
        },
        "shaft_fit_policy": {
            "plate_separation_tolerance_mm": 1.5,
            "cut_tolerance_mm": 0.5,
            "max_tilt_rad": 0.005,
            "axial_centring_tolerance_mm": 0.5,
            "root_gap_per_end_mm": [0.5, 4.0],
            "tool_lead_mm": 35.0,
            "tool_body_length_mm": 30.0,
            "approach_angle_rad": math.pi / 4.0,
            "tool_radius_mm": 10.0,
            "minimum_radial_clearance_mm": 1.0,
        },
        "preliminary_foundation_policy": {
            "q_allowable_kpa": 80.0,
            "soil_test_required": True,
            "footing_thickness_mm": 400.0,
            "concrete_fck_mpa": 25.0,
            "reinforcement_fyk_mpa": 400.0,
            "cover_mm": 75.0,
            "gamma_c": 1.5,
            "gamma_s": 1.15,
            "crack_width_limit_mm": 0.30,
            "basis_ref": (
                "WST 1008-38 6.1 / EN 1992-1-1 6.4 preliminary spread footing; "
                "soil boring test required"
            ),
        },
        "mesh_convergence_tolerances": {
            "energy_tolerance": 0.12,
            "gravity_tolerance": 0.10,
        },
        "body_stress_limits_mpa": {
            "hollow_trial_limit_mpa": 355.0,
            "solid_head_trial_limit_mpa": 265.0,
        },
    }


def build_level2_preliminary_roof_profile(
    snapshot: dict[str, Any],
    *,
    preset_path: Path = DEFAULT_2F_PRESET_PATH,
) -> dict[str, Any]:
    """Build a SCHEMA7 Level 2 preliminary roof profile bound to exact snapshot hashes.

    Raises ValueError if the snapshot's physical geometry/loads do not match the
    verified 42-joint 3D Tet10 FEM asset (preventing stale FEM reuse).
    """
    preset = load_verified_2f_preset(preset_path)
    policies = default_level2_policies()
    profile = deepcopy(preset["profile"])
    g = profile["gravity_analysis"]
    rid, = g["multiport_joint_stiffness_by_roof"]

    planes = snapshot.get("ancillary_geometry", {}).get("roof_planes", [])
    if len(planes) != 1 or str(planes[0].get("id")) != rid:
        raise ValueError(
            "ROOF_LEVEL2_PIPELINE: snapshot roof plane does not match verified 42-joint FEM asset"
        )

    # Ensure SCHEMA7 + RC lower-cage auto-search policies are explicitly declared.
    g["coupled_plate_contacts"]["support_stack"]["rc_section_screen"]["cage_search"] = deepcopy(
        policies["rc_cage_search"]
    )
    g["calculated_local_interface_resistance"]["schema"] = SCHEMA7
    g["calculated_local_interface_resistance"]["basis_ref"] = LOCAL_BASIS

    # Compute exact physical_source_sha256 for this snapshot and verify it matches
    # the pre-solved 42-joint 3D Solid Tet10 FEM asset (zero stale reuse!).
    probe_profile = deepcopy(profile)
    probe_profile["gravity_analysis"].pop("multiport_joint_stiffness_by_roof")
    probe_profile["gravity_analysis"].pop("multiport_qualification_catalog")
    probe_profile["gravity_analysis"].pop("level2_assembly_evidence_by_roof", None)
    probe_proposed = propose_roof_framing(snapshot, probe_profile)
    probe_raw = probe_proposed["ancillary_geometry"]["roof_planes"][0]["properties"]["frame_analysis"]
    actual_phys_sha = physical_source_digest(probe_raw)

    expected_phys_sha = preset["physical_source_sha256"]
    if actual_phys_sha != expected_phys_sha:
        raise ValueError(
            "ROOF_LEVEL2_PIPELINE: snapshot physical geometry or load basis differs from "
            "verified 42-joint 3D Tet10 FEM asset; fresh 3D FEM condensation required"
        )

    g["multiport_joint_stiffness_by_roof"][rid]["physical_source_sha256"] = actual_phys_sha
    fine_matrices = deepcopy(preset["fine_matrices"])
    fine_matrices["physical_source_sha256"] = actual_phys_sha

    # Compute exact un-augmented base frame digest for audit binding.
    base_profile = deepcopy(profile)
    base_profile["gravity_analysis"].pop("level2_assembly_evidence_by_roof", None)
    base_proposed = propose_roof_framing(snapshot, base_profile)
    raw_base = base_proposed["ancillary_geometry"]["roof_planes"][0]["properties"]["frame_analysis"]
    base_frame_sha = digest(raw_base)

    body_receipt = deepcopy(preset["body_stress_receipt"])
    body_receipt["frame_source_sha256"] = base_frame_sha
    body_receipt["physical_source_sha256"] = actual_phys_sha
    body_receipt["physical_actions_sha256"] = preset["physical_actions_sha256"]

    lower_plate_review = deepcopy(preset["lower_plate_review"])
    lower_plate_review["frame_source_sha256"] = base_frame_sha
    lower_plate_review["physical_actions_sha256"] = preset["physical_actions_sha256"]
    if "physical_load_binding" in preset:
        body_receipt["physical_load_binding"] = deepcopy(preset["physical_load_binding"])
        lower_plate_review["physical_load_binding"] = deepcopy(preset["physical_load_binding"])

    g["level2_assembly_evidence_by_roof"] = {
        rid: {
            "schema": L2_SCHEMA,
            "basis_ref": (
                "Level 2 automatic preliminary roof design (SCHEMA7): DPT 1311-50 + EN 1991-1-4 "
                "wind basis, 42-joint 40mm/32mm Tet10 FEM convergence & 23-case stress, "
                "19/20/21mm lower plates, axial cut/35mm weld tool sweep, RC stack cages+shear+crack+footing"
            ),
            "mesh_convergence": {
                "fine_matrices": fine_matrices,
                **policies["mesh_convergence_tolerances"],
            },
            "body_stress": {
                "receipt": body_receipt,
                **policies["body_stress_limits_mpa"],
            },
            "shaft_fit_policy": deepcopy(policies["shaft_fit_policy"]),
            "preliminary_foundation_policy": deepcopy(policies["preliminary_foundation_policy"]),
            "lower_plate_review": lower_plate_review,
        }
    }
    return dict(profile)


def run_level2_preliminary_roof_design(
    snapshot: dict[str, Any],
    composition_floors: list[dict[str, Any]],
    *,
    preset_path: Path = DEFAULT_2F_PRESET_PATH,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run full Level 2 SCHEMA7 framing proposal + independent 50/50 & SLS replay.

    Returns ``(proposed_snapshot, verified_frame_report)``.
    """
    profile = build_level2_preliminary_roof_profile(snapshot, preset_path=preset_path)
    proposed = propose_roof_framing(snapshot, profile)
    if read_roof_framing_basis(proposed) is None:
        raise ValueError("ROOF_LEVEL2_PIPELINE: framing basis missing from proposed snapshot")
    plane_raw, = proposed["ancillary_geometry"]["roof_planes"]
    base_comp = _full_bearing_composition(proposed)
    composition = {
        **base_comp,
        "floors": deepcopy(composition_floors),
        "roof": {"planes": proposed["ancillary_geometry"]["roof_planes"]},
    }
    plane = {
        **plane_raw,
        "vertices": [p[:2] for p in plane_raw["properties"]["solved_geometry"]["boundary_mm"]],
    }
    report = validate_roof_frame_analysis(plane, composition)
    if report is None:
        raise ValueError("ROOF_LEVEL2_PIPELINE: frame analysis returned None")
    design = current_design_qualification(report["multiport_qualification"])
    if (
        design is None
        or design.get("all_items_pass") is not True
        or design.get("load_basis_status") != "PASS"
        or design.get("load_basis_kind") == "synthetic_qa"
        or design.get("capacity_approval") is not False
        or design.get("review_status") != "PENDING"
        or not roof_structure_preliminary_complete(report)
    ):
        raise ValueError(
            "ROOF_LEVEL2_PIPELINE: independent verification did not achieve Level 2 50/50 + SLS closure"
        )
    plane_raw["properties"]["frame_analysis_report"] = report
    return proposed, report
