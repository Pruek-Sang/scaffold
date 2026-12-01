"""Batch B / Wave 2-3 tests: source-linked dimensions + cad_quality oracle.

5-column evidence gate per item:
  Contract says  /  Product code emits  /  Parser reads  /
  Positive test proves  /  Negative test catches
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import zipfile

import asyncio
from pathlib import Path
from typing import Any, Callable

import ezdxf
import pytest

from app.services.calculators.opening_layout import OpeningAssemblyProfile, OpeningSectionAssemblyProfile
from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_rectangular_roof
from app.services.generators.base import (
    DXFColumnInput,
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFixtureInput,
    DXFFloorInput,
    DXFRoofInput,
    GeneratorInput,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.floor_plan_pdf_generator import (
    FloorPlanPDFGenerator,
)
from tests.helpers.declared_trace_sources import (
    declared_placement_hash, declared_room_walls, declared_trace_id, real_trace_export,
)
from tests.helpers.report_roof_drainage import declare_batch_b_rated_drainage, explicit_plan_layout


# ── Helpers ────────────────────────────────────────────────────────────────────

def _make_input(source_status: str = "preliminary") -> GeneratorInput:
    """Small declared UNIT source; not a persisted engineering/live project."""
    floor_one_light_id = declared_trace_id("batch-b", "light:1")
    floor_two_light_id = declared_trace_id("batch-b", "light:2")
    first_room_id = str(declared_trace_id("batch-b", "room:1:bathroom"))
    upper_room_id = str(declared_trace_id("batch-b", "room:2:master"))
    data = GeneratorInput(
        project_id=declared_trace_id("batch-b", "project"),
        spec_id=declared_trace_id("batch-b", "spec"),
        design_run_id=declared_trace_id("batch-b", "run"),
        project_code="TEST-BATCH-B",
        project_name="Batch B Test House",
        spec_version=2,
        export_id=declared_trace_id("batch-b", "export"),
        dxf_composition=DXFCompositionInput(
            building_id=declared_trace_id("batch-b", "building"),
            profile="simple_house",
            floor_count=2,
            source_status=source_status,
            stair_shaft=None,
            riser_zones=[],
            floors=[
                DXFFloorInput(
                    floor_id=declared_trace_id("batch-b", "floor:1"),
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {"id": first_room_id, "name": "Bathroom", "room_type": "bathroom",
                         "x": 0, "y": 0, "width_m": 4.0, "length_m": 5.0},
                        {"id": str(declared_trace_id("batch-b", "room:1:bedroom")),
                         "name": "Bedroom", "room_type": "bedroom", "x": 5.0, "y": 0, "width_m": 3.5, "length_m": 4.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
                DXFFloorInput(
                    floor_id=declared_trace_id("batch-b", "floor:2"),
                    floor_number=2,
                    level_z_mm=3000.0,
                    footprint=[],
                    rooms=[
                        {"id": upper_room_id, "name": "Master", "room_type": "bedroom",
                         "x": 0, "y": 0, "width_m": 5.0, "length_m": 6.0},
                    ],
                    wall_segments=[],
                    openings=[],
                ),
            ],
            devices=[
                DXFDeviceInput(
                    id=floor_one_light_id,
                    device_type="ceiling_light",
                    mounting="ceiling",
                    x_mm=2000.0,
                    y_mm=2500.0,
                    floor_number=1,
                    label="LT-F1-01",
                    circuit_id="LGT-F1-01",
                    phase="A",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": str(floor_one_light_id),
                    },
                ),
                DXFDeviceInput(
                    id=declared_trace_id("batch-b", "switch:1"),
                    device_type="switch_1way",
                    mounting="wall",
                    x_mm=300.0,
                    y_mm=0.0,
                    floor_number=1,
                    label="SW-F1-01",
                    circuit_id="LGT-F1-01",
                    phase="A",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    mounting_height_mm=1200.0,
                    host_wall_segment_id="F1-WALL-ENTRY",
                    properties={"controlled_device_ids": [str(floor_one_light_id)]},
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": "SW-F1-01",
                    },
                ),
                DXFDeviceInput(
                    id=floor_two_light_id,
                    device_type="ceiling_light",
                    mounting="ceiling",
                    x_mm=2500.0,
                    y_mm=3000.0,
                    floor_number=2,
                    label="LT-F2-01",
                    circuit_id="LGT-F2-01",
                    phase="B",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": str(floor_two_light_id),
                    },
                ),
                DXFDeviceInput(
                    id=declared_trace_id("batch-b", "switch:2"),
                    device_type="switch_1way",
                    mounting="wall",
                    x_mm=300.0,
                    y_mm=0.0,
                    floor_number=2,
                    label="SW-F2-01",
                    circuit_id="LGT-F2-01",
                    phase="B",
                    breaker_a=10.0,
                    wire_size_mm2=1.5,
                    conductor_count=3,
                    ground_wire_mm2=1.5,
                    load_va=100.0,
                    mounting_height_mm=1200.0,
                    host_wall_segment_id="F2-WALL-ENTRY",
                    properties={"controlled_device_ids": [str(floor_two_light_id)]},
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.electrical_device_placements",
                        "source_id": "SW-F2-01",
                    },
                ),
            ],
            fixtures=[
                DXFFixtureInput(
                    id=declared_trace_id("batch-b", "fixture:wc"),
                    fixture_type="toilet",
                    x_mm=1200.0,
                    y_mm=1200.0,
                    floor_number=1,
                    room_id=first_room_id,
                    drain_size_mm=100.0,
                    source_status="preliminary",
                    source_ref={
                        "source_table": "bim.plumbing_fixture_placements",
                        "source_id": str(declared_trace_id("batch-b", "fixture:wc")),
                        "display_id": "L01-WC-01",
                    },
                )
            ],
            routes=[],
        ),
    )
    composition = data.dxf_composition
    assert composition is not None
    roof_id = str(declared_trace_id("batch-b", "roof"))
    solved_roof = solve_rectangular_roof(
        footprint_mm=[(-75., -75.), (8575., -75.), (8575., 6075.), (-75., 6075.)],
        roof_type="gable_roof", slope_deg=30., eave_elevation_mm=6000., overhang_mm=0.,
    )
    composition.roof = DXFRoofInput(planes=[{
        "id": roof_id, "label": "DECLARED UNIT ROOF", "roof_type_code": "gable_roof",
        "slope_deg": 30., "slope_direction_deg": 90., "overhang_mm": 0.,
        "material": "concrete_tile", "eave_elevation_mm": solved_roof["eave_elevation_mm"],
        "ridge_elevation_mm": solved_roof["ridge_elevation_mm"],
        "vertices": [point[:2] for point in solved_roof["boundary_mm"]],
        "properties": {"solved_geometry": solved_roof, "gaps": solved_roof["gaps"]},
        "source_status": "preliminary",
        "source_ref": {"source_table": "declared_unit_roof", "source_id": roof_id},
    }])
    for floor in composition.floors:
        floor.wall_segments = [wall for room in floor.rooms
                               for wall in declared_room_walls("batch-b", room, height_mm=3000.)]
        # These independent UNIT room volumes have no shared walls.
        for wall in floor.wall_segments:
            wall["is_exterior"] = True
        for room in floor.rooms:
            room["ceiling_finish"] = {
                "schema": "scaffold.ceiling_finish/1",
                "finish_id": str(declared_trace_id("batch-b", f"finish:{room['id']}")),
                "room_id": room["id"], "floor_id": str(floor.floor_id),
                "height_above_floor_mm": 2700., "material_ref": "DECLARED-UNIT-GYPSUM",
                "pattern": {"kind": "plain"}, "source_status": "explicit_design_input",
                "source_ref": {"source_id": str(data.spec_id), "source_path": "architecture.ceiling_finishes"},
            }
        room_id = first_room_id if floor.floor_number == 1 else upper_room_id
        host = next(wall for wall in floor.wall_segments if wall["room_id"] == room_id)
        for device in composition.devices:
            if device.floor_number == floor.floor_number:
                device.room_id = room_id
                device.source_ref["source_id"] = str(device.id)
                if device.mounting == "wall":
                    device.host_wall_segment_id = host["id"]
    from copy import deepcopy

    data.spec_json["architecture"] = {"ceiling_finishes": deepcopy([
        room["ceiling_finish"] for floor in composition.floors for room in floor.rooms])}
    source_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = source_hash
    return data


def _generate_zip(input_data: GeneratorInput) -> bytes:
    """Generate DXF ZIP and return bytes."""
    return real_trace_export(input_data)


def _make_auxiliary_input() -> GeneratorInput:
    """Declare coherent facade and roof plan inputs, not roof engineering."""
    source = _make_input()
    composition = source.dxf_composition
    assert composition is not None and composition.roof is not None
    lower, upper = composition.floors
    lower.footprint = [(0., 0.), (8500., 0.), (8500., 4000.), (5000., 4000.), (5000., 5000.), (0., 5000.)]
    lower.slab_thickness_mm = 120.
    upper.footprint = [(0., 0.), (5000., 0.), (5000., 6000.), (0., 6000.)]
    upper.slab_thickness_mm = 150.
    for wall in lower.wall_segments:
        wall["height_mm"] = 2850.
    for floor in (lower, upper):
        for room in floor.rooms:
            x, y = room["x"] * 1000., room["y"] * 1000.
            width, length = room["width_m"] * 1000., room["length_m"] * 1000.
            room["boundary_vertices"] = [(x, y), (x+width, y), (x+width, y+length), (x, y+length)]
    face = OpeningAssemblyProfile(
        "DECLARED-UNIT-WINDOW-FACE", "window", 40., 25., 50., 2, True,
        source_status="explicit_design_input",
    ).as_dict()
    depth = OpeningSectionAssemblyProfile(
        "DECLARED-UNIT-WINDOW-DEPTH", "window", 100., 60., 4., 0.,
        "explicit_design_input", "declared-batch-b-unit",
    ).as_dict()
    upper.openings = [{
        "id": str(declared_trace_id("batch-b", f"window:{wall['id']}")),
        "floor_id": str(upper.floor_id), "room_id": wall["room_id"], "host_wall_segment_id": wall["id"],
        "opening_type": "window", "opening_subtype": "sliding", "source_status": "explicit_design_input",
        "position_along_wall_mm": 1450., "width_mm": 600., "height_mm": 900., "sill_height_mm": 1050.,
        "properties": {"assembly_profile": face.copy(), "section_assembly_profile": depth.copy()},
    } for wall in upper.wall_segments]
    plane = composition.roof.planes[0]
    props = plane["properties"]
    props["edge_trim"] = build_roof_edge_trim(
        props["solved_geometry"], fascia_drop_mm=220., source_status="explicit_design_input",
    )
    props["drainage_layout"] = explicit_plan_layout(plane)
    source_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = source_hash
    return source


def _make_supported_batch_b_input(assembly_trial: dict[str, Any] | None = None, *,
                                  contact_link_trial: bool = False,
                                  weld_source: dict[str, Any] | None = None,
                                  relative_deflection_diagnostic: bool = False,
                                  assembly_search: bool = False) -> GeneratorInput:
    """Build the analytical two-storey fixture through the new-run framing proposal."""
    from app.services.calculators.roof_framing_draft import propose_roof_framing, read_roof_framing_basis

    source = _make_auxiliary_input()
    composition = source.dxf_composition
    assert composition is not None and composition.roof is not None
    lower, upper = composition.floors
    plane, = composition.roof.planes
    columns = []
    for floor in (lower, upper):
        height = upper.level_z_mm - lower.level_z_mm if floor is lower else 2700.
        for index, (x, y) in enumerate(((500., 1500.), (4500., 1500.), (500., 4500.), (4500., 4500.)), 1):
            identity = declared_trace_id("batch-b", f"support:{floor.floor_number}:{index}")
            composition.columns.append(DXFColumnInput(
                identity, floor.floor_id, f"C{index}", x, y, 200., 200., height,
                "explicit_design_input", {"source_table": "declared_unit_columns", "source_id": str(identity)},
            ))
            columns.append({"id": str(identity), "floor_id": str(floor.floor_id), "x_m": x/1000, "y_m": y/1000,
                            "section_width_m": .2, "section_depth_m": .2, "height_m": height/1000})
    snapshot = {
        "project_id": str(source.project_id), "spec_id": str(source.spec_id), "design_run_id": str(source.design_run_id),
        "floors": [{"id": str(f.floor_id), "level_z_m": f.level_z_mm/1000} for f in (lower, upper)],
        "ancillary_geometry": {"columns": columns, "roof_planes": [
            {**plane, "floor_id": str(upper.floor_id), "source": "ai", "status": "preliminary"}]},
    }
    # The 4 and 5 mm rows lack a reduced weak-axis moment in the combined-action table.
    section_ref = ("Steel for Life Blue Book EC3 HFRHS UK v18, 200x100x6.3; "
                   "https://www.steelforlifebluebook.co.uk/hfrhs/ec3-ukna/section-properties-dimensions-properties")
    # Blue Book y-y is the major axis; the solver's local depth is +y, so its major inertia is Iz.
    area_m2 = 35.8e-4
    torsion_m4 = 1480e-8
    profile = {"schema": "scaffold.roof_framing_draft_input/1", "profile_id": "BATCH-B-ANALYTICAL",
               "profile_version": "1", "basis_ref": "Batch B analytical two-storey frame",
               "bearing_geometry": "horizontal_eave_bottom_overlap",
               "station_layout": "subdivide_between_anchors",
               "max_frame_spacing_mm": 3000., "max_purlin_spacing_mm": 1800., "roof_clearance_mm": 50.,
               "seed_section": {"kind": "rectangular_hollow_catalog", "width_mm": 100., "depth_mm": 200.,
                                "material": "S355", "basis_ref": section_ref,
                                "profile_id": "HFRHS-200x100x6.3", "area_m2": area_m2,
                                "iy_m4": 613e-8, "iz_m4": 1830e-8, "j_m4": torsion_m4}}
    profile["gravity_analysis"] = {
        "basis_ref": "Analytical Batch B gravity case", "material_basis_ref": "SCI P362 4.1.2.6; HFRHS v18 mass 28.1 kg/m",
        "restraint_basis_ref": "Fixed analytical supports", "section_basis_ref": section_ref,
        "elastic_modulus_mpa": 210000., "poisson_ratio": .3, "unit_weight_kn_m3": 28.1 * 9.80665 / 1000 / area_m2,
        "torsion_m4": torsion_m4, "projected_dead_kn_m2": .5, "projected_live_kn_m2": 1.,
        "rhs_shear_basis": {
            "profile_id": "HFRHS-200x100x6.3", "material": "S355", "yield_mpa": 355., "gamma_m0": 1.,
            "wt_cm3": 208., "basis_ref": section_ref + "; Blue Book bending tables 8.2.2 UK NA",
        },
        "rhs_member_stability_basis": {
            "profile_id": "HFRHS-200x100x6.3", "material": "S355",
            "basis_ref": "SCI P362 App D Class 1/2 RHS factor upper bounds with AD552 errata; Blue Book S355 UK v18",
            "restraint_basis_ref": "Analytical 12 m effective and lateral lengths; all source members shorter",
            "section_class": 2, "non_torsional_rhs": True, "cm_y": 1., "cm_z": 1.,
            "lateral_unrestrained_length_m": 12., "lateral_table_length_m": 12.,
            "local_y_buckling_moment_knm": 49.7, "local_z_buckling_moment_knm": 77.7,
        },
        "section_bending_rating": {
            "profile_id": "HFRHS-200x100x6.3", "material": "S355",
            "basis_ref": "Steel for Life HFRHS S355 UK v18 https://www.steelforlifebluebook.co.uk/hfrhs/ec3-ukna/bending-s355",
            "local_y_knm": 49.7, "local_z_knm": 80.9,
            "linear_interaction_basis_ref": "EC3 6.2.1(7), Eq 6.2; conditional cross-section screen excluding shear/torsion",
            "reduced_moment_row": {
                "basis_ref": "Steel for Life HFRHS S355 UK v18 https://www.steelforlifebluebook.co.uk/hfrhs/ec3-ukna/axial-force-bending-s355",
                "plastic_axial_resistance_kn": 1270., "axial_ratio_limit": .1,
                "local_y_knm": 49.7, "local_z_knm": 80.9,
            },
        },
        "axial_compression_rating": {
            "profile_id": "HFRHS-200x100x6.3", "material": "S355",
            "basis_ref": "Steel for Life HFRHS S355 UK v18 https://www.steelforlifebluebook.co.uk/hfrhs/ec3-ukna/compression-s355",
            "restraint_basis_ref": "Analytical fixture assumes 12 m effective length about both axes",
            "axes": {"local_y": {"buckling_length_m": 12., "table_length_m": 12., "resistance_kn": 83.6},
                     "local_z": {"buckling_length_m": 12., "table_length_m": 12., "resistance_kn": 238.}},
            "torsional_resistance_kn": 1270.,
        },
        "restraints": dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True),
        "additional_vertical_pressures": {
            "UPLIFT": {"upward_kn_m2": 1., "basis_ref": "Analytical uniform upward pressure case"},
            "EQUIPMENT": {"upward_kn_m2": -.25, "basis_ref": "Analytical uniformly distributed equipment"},
        },
        "combinations": {
            "G": {"SELF_WEIGHT": 1., "COVERING_DEAD": 1., "ROOF_LIVE": 1., "EQUIPMENT": 1.},
            "UP": {"SELF_WEIGHT": 1., "UPLIFT": 1.},
        },
        "vertical_contact_ratings_by_column": {
            c["id"]: {"compression_kn": 100., "uplift_kn": 50., "basis_ref": "Analytical seat " + c["id"]}
            for c in columns if c["floor_id"] == str(upper.floor_id)
        },
    }
    # Synthetic body-envelope source only. These cut lengths do not assert
    # connector geometry, rated seating, restraint or connection capacity.
    fit_path = Path(__file__).resolve().parents[1] / "fixtures" / "phase28i_batch_b_square_cut_screen.json"
    fit_source = json.loads(fit_path.read_text(encoding="utf-8"))
    assert fit_source["roof_plane_id"] == plane["id"]
    from app.services.calculators.roof_section_fit import FITTED_FACE_SCHEMA

    profile["gravity_analysis"]["section_fit_by_roof"] = {
        plane["id"]: {**fit_source["body_envelope_source"], "schema": FITTED_FACE_SCHEMA},
    }
    if assembly_trial is not None:
        from copy import deepcopy

        assert assembly_trial["roof_plane_id"] == plane["id"]
        profile["bearing_geometry"] = "fitted_assembly_plate_overlap"
        gravity = profile["gravity_analysis"]
        gravity["section_fit_by_roof"] = {plane["id"]: deepcopy(assembly_trial["section_fit"])}
        gravity["assembly_seats_by_roof"] = {plane["id"]: deepcopy(assembly_trial["seats_by_column"])}
        gravity["physical_member_self_weight_by_roof"] = {plane["id"]: {
            "schema": "scaffold.roof_physical_member_self_weight/1", "case": "SELF_WEIGHT",
        }}
        if "receiving_plate_weight_source" in assembly_trial:
            gravity["joint_self_weight_by_roof"] = {
                plane["id"]: deepcopy(assembly_trial["receiving_plate_weight_source"]),
            }
        gravity["combinations"]["STR_GRAVITY"] = {
            "SELF_WEIGHT": 1.35, "COVERING_DEAD": 1.35, "EQUIPMENT": 1.35, "ROOF_LIVE": 1.5,
        }
        if contact_link_trial:
            gravity["restraint_basis_ref"] = "Trial pinned at the actual head contact datum; not qualified"
            gravity["restraints"] = dict(DX=True, DY=True, DZ=True, RX=False, RY=False, RZ=False)
            gravity["bearing_links_by_roof"] = {plane["id"]: {
                identity: {"schema": "scaffold.roof_vertical_bearing_link/1", "component_id": identity+":TRIAL-STEM",
                           "basis_ref": "Trial finite steel stem to actual contact; pin at head datum only, not qualified",
                           "diameter_mm": 100., "E_mpa": 210000., "nu": .3, "density_kn_m3": 77., "case": "SELF_WEIGHT"}
                for identity in assembly_trial["seats_by_column"]}}
            if "bearing_link_trial" in assembly_trial:
                link_trial = assembly_trial["bearing_link_trial"]
                gravity["restraint_basis_ref"] = link_trial["restraint_basis_ref"]
                if "restraints_by_column" in link_trial:
                    gravity.pop("restraints")
                    gravity["bearing_restraints_by_roof"] = {
                        plane["id"]: deepcopy(link_trial["restraints_by_column"]),
                    }
                else:
                    gravity["restraints"] = deepcopy(link_trial["restraints"])
                gravity["bearing_links_by_roof"] = {
                    plane["id"]: deepcopy(link_trial["links_by_column"]),
                }
    elif contact_link_trial:
        raise ValueError("contact link trial requires the actual assembly geometry")
    if relative_deflection_diagnostic:
        profile["gravity_analysis"]["relative_deflection_diagnostics"] = {
            "schema": "scaffold.roof_relative_deflection_diagnostics/1",
            "basis_ref": "Cut-body chord sensitivity; not selected serviceability limits",
        }
    if weld_source is not None:
        from copy import deepcopy

        assert contact_link_trial and assembly_trial is not None
        assert weld_source["source_receiving_trial_sha256"] == assembly_trial["source_trial_sha256"]
        profile["gravity_analysis"]["connection_end_details"] = deepcopy(weld_source["details"])
    if assembly_search:
        from app.services.calculators.roof_framing_draft import select_framing_declaration
        from tests.helpers.roof_member_search import member_search_declaration

        declaration = {
            "schema": "scaffold.roof_framing_search_input/2",
            "profile_id": "BATCH-B-ASSEMBLY-SEARCH", "profile_version": "1",
            "basis_ref": "Actual net-shell trial; no issued assembly rating",
            "candidate_profiles": [profile],
            "strength_combinations": ["STR_GRAVITY", "UP"],
            "serviceability_combinations": ["G", "UP"],
            "serviceability": member_search_declaration()["serviceability"],
        }
        profile = select_framing_declaration(
            {"framing_profile_id": declaration["profile_id"]},
            {"structural": {"roof_framing_profiles": {declaration["profile_id"]: declaration}}},
        )
    frozen = propose_roof_framing(snapshot, profile)
    assert read_roof_framing_basis(frozen) is not None
    framed, = frozen["ancillary_geometry"]["roof_planes"]
    plane["properties"] = framed["properties"]
    declare_batch_b_rated_drainage(plane)
    model_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = model_hash
    return source


def _make_level2_batch_b_input() -> GeneratorInput:
    """Build the Level 2 automatic preliminary Batch B fixture via SCHEMA7 pipeline."""
    from app.services.calculators.roof_framing_draft import propose_roof_framing, read_roof_framing_basis
    from app.services.calculators.roof_level2_auto_pipeline import (
        LEVEL2_LOWER_COLUMN_MM,
        LEVEL2_UPPER_COLUMN_MM,
        build_level2_preliminary_roof_profile,
    )

    source = _make_auxiliary_input()
    composition = source.dxf_composition
    assert composition is not None and composition.roof is not None
    lower, upper = composition.floors
    plane, = composition.roof.planes
    columns = []
    for floor in (lower, upper):
        is_lower = floor is lower
        height = upper.level_z_mm - lower.level_z_mm if is_lower else 2700.0
        sec_mm = LEVEL2_LOWER_COLUMN_MM if is_lower else LEVEL2_UPPER_COLUMN_MM
        for index, (x, y) in enumerate(((500., 1500.), (4500., 1500.), (500., 4500.), (4500., 4500.)), 1):
            identity = declared_trace_id("batch-b", f"support:{floor.floor_number}:{index}")
            composition.columns.append(DXFColumnInput(
                identity, floor.floor_id, f"C{index}", x, y, sec_mm, sec_mm, height,
                "explicit_design_input", {"source_table": "declared_unit_columns", "source_id": str(identity)},
            ))
            columns.append({
                "id": str(identity),
                "floor_id": str(floor.floor_id),
                "x_m": x / 1000.0,
                "y_m": y / 1000.0,
                "section_width_m": sec_mm / 1000.0,
                "section_depth_m": sec_mm / 1000.0,
                "height_m": height / 1000.0,
            })
    snapshot = {
        "project_id": str(source.project_id),
        "spec_id": str(source.spec_id),
        "design_run_id": str(source.design_run_id),
        "floors": [{"id": str(f.floor_id), "level_z_m": f.level_z_mm / 1000.0} for f in (lower, upper)],
        "ancillary_geometry": {
            "columns": columns,
            "roof_planes": [{**plane, "floor_id": str(upper.floor_id), "source": "ai", "status": "preliminary"}],
        },
    }
    profile = build_level2_preliminary_roof_profile(snapshot)
    proposed = propose_roof_framing(snapshot, profile)
    assert read_roof_framing_basis(proposed) is not None
    framed, = proposed["ancillary_geometry"]["roof_planes"]
    plane["properties"] = framed["properties"]
    declare_batch_b_rated_drainage(plane)
    model_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = model_hash
    return source


@pytest.fixture(scope="module")
def level2_batch_b_delivery(tmp_path_factory: pytest.TempPathFactory) -> tuple[GeneratorInput, bytes]:
    """Export once so the paired and unpaired gates inspect the same CAD bytes."""
    from app.services.calculators import roof_level2_assembly_evidence as assembly

    check_binding = assembly._receipt_response_mismatch

    def record_mismatch(raw: dict[str, Any], physical: dict[str, Any], receipt: dict[str, Any]) -> str | None:
        reason = check_binding(raw, physical, receipt)
        if reason is not None:
            captured = {
                "reason": reason,
                "physical_source_sha256": assembly.physical_source_digest(raw),
                "physical": physical,
                "binding": receipt.get("physical_load_binding"),
            }
            path = tmp_path_factory.mktemp("batch-b-receipt-binding") / "observed-physical-response.json.gz"
            path.write_bytes(gzip.compress(json.dumps(captured, sort_keys=True).encode("utf-8"), mtime=0))
        return reason

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(assembly, "_receipt_response_mismatch", record_mismatch)
        source = _make_level2_batch_b_input()
        return source, _generate_zip(source)


def _load_manifest(zip_bytes: bytes) -> dict:
    """Extract and parse manifest.json from ZIP."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        return json.loads(zf.read("manifest.json"))


def _mutate_first_floor_dxf(
    zip_bytes: bytes,
    mutator: Callable[[Any], None],
) -> bytes:
    """Rewrite one DXF inside a package while preserving manifest hash integrity."""
    import ezdxf

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as source:
        files = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(files["manifest.json"])
    floor = manifest["floors"][0]
    dxf_path = floor["dxf_file"]
    document = ezdxf.read(io.StringIO(files[dxf_path].decode("utf-8")))
    mutator(document)
    output = io.StringIO()
    document.write(output)
    dxf_bytes = output.getvalue().encode("utf-8")
    files[dxf_path] = dxf_bytes
    floor["sha256"] = hashlib.sha256(dxf_bytes).hexdigest()
    files["manifest.json"] = json.dumps(
        manifest,
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")

    package = io.BytesIO()
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as target:
        for name, payload in files.items():
            target.writestr(name, payload)
    return package.getvalue()


# ── Positive tests ─────────────────────────────────────────────────────────────


def _auxiliary_failure_summary(result: dict[str, Any]) -> dict[str, Any]:
    for check in result.get("checks", []):
        if check["check"] == "drawing_sheet_scorecard_local_contract":
            return {
                sheet["layout_name"]: {
                    "hard_failures": sheet["hard_failures"],
                    "missing_sources": next((
                        criterion["evidence"]["missing_data_markers"]
                        for criterion in sheet["failed_criteria"]
                        if criterion["name"] == "no_unresolved_source_markers"
                    ), []),
                }
                for sheet in check["failed_sheet_details"]
            }
    return {}


class TestBatchBPositive:
    """Positive tests — prove product emits correct data."""

    def test_manifest_schema_v3(self) -> None:
        """Current manifest includes all v2 proofs plus final payload inventory."""
        from tests.helpers.cad_archive_readback import assert_complete_inventory

        zip_bytes = _generate_zip(_make_input())
        manifest = _load_manifest(zip_bytes)
        assert manifest["schema"] == "scaffold.dxf.manifest/3", (
            f"Expected schema v3, got {manifest['schema']}"
        )
        assert_complete_inventory(zip_bytes)

    def test_building_id_differs_from_design_run_id(self) -> None:
        """building_id MUST differ from design_run_id."""
        inp = _make_input()
        zip_bytes = _generate_zip(inp)
        manifest = _load_manifest(zip_bytes)
        assert manifest["building_id"] != manifest["design_run_id"], (
            f"building_id must differ from design_run_id — both are {manifest['building_id']}"
        )

    def test_source_status_is_preliminary_not_verified(self) -> None:
        """source_status must be 'preliminary' (not 'verified') without full proof chain."""
        zip_bytes = _generate_zip(_make_input(source_status="preliminary"))
        manifest = _load_manifest(zip_bytes)
        for floor in manifest["floors"]:
            assert floor["source_status"] != "verified", (
                f"Floor {floor['floor_number']}: source_status should not be 'verified' without dim_id+DIMSTYLE+proofs"
            )

    def test_dim_source_map_exists_per_floor(self) -> None:
        """Each floor must have a dim_source_map_floor-N.json in proofs/."""
        zip_bytes = _generate_zip(_make_input())
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = zf.namelist()
            manifest = json.loads(zf.read("manifest.json"))
            for floor in manifest["floors"]:
                path = floor["proofs"]["dim_source_map"]
                assert path in names, f"Missing {path} in ZIP. Files: {names}"

    def test_dim_source_map_has_entries(self) -> None:
        """dim_source_map must have >= 2 entries per floor (room width + length)."""
        zip_bytes = _generate_zip(_make_input())
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            data = json.loads(zf.read("proofs/dim_source_map_floor-1.json"))
            entries = data["entries"]
            assert len(entries) >= 4, (
                f"Expected >= 4 dim entries (2 rooms × 2 dims), got {len(entries)}"
            )
            # Each entry must have dim_id
            for entry in entries:
                assert "dim_id" in entry, f"Entry missing dim_id: {entry}"
                assert "expected_mm" in entry, f"Entry missing expected_mm: {entry}"
                assert "tolerance_mm" in entry, f"Entry missing tolerance_mm: {entry}"
                assert entry.get("source_status") in {"preliminary", "needs_data"}, (
                    f"Entry has dishonest source_status: {entry}"
                )

    def test_proof_hash_matches(self) -> None:
        """proof_hashes.dim_source_map must match SHA-256 of the actual file."""
        zip_bytes = _generate_zip(_make_input())
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            manifest = json.loads(zf.read("manifest.json"))
            for floor in manifest["floors"]:
                ds_path = floor["proofs"]["dim_source_map"]
                expected_hash = floor["proof_hashes"]["dim_source_map"]
                actual_hash = hashlib.sha256(zf.read(ds_path)).hexdigest()
                assert actual_hash == expected_hash, (
                    f"Floor {floor['floor_number']}: hash mismatch"
                )

    def test_source_status_by_discipline_present(self) -> None:
        """Each floor manifest must include source_status_by_discipline."""
        zip_bytes = _generate_zip(_make_input())
        manifest = _load_manifest(zip_bytes)
        for floor in manifest["floors"]:
            ssd = floor.get("source_status_by_discipline")
            assert ssd is not None, (
                f"Floor {floor['floor_number']}: missing source_status_by_discipline"
            )
            assert "architecture" in ssd, "Must include architecture discipline"

    def test_supported_batch_b_uses_physical_eave_seats(self) -> None:
        """The positive fixture must bind all four bearings to actual horizontal members."""
        from app.services.generators.roof_bearing_model import HORIZONTAL_SEAT_SCHEMA

        input_data = _make_supported_batch_b_input()
        composition = input_data.dxf_composition
        assert composition is not None and composition.roof is not None
        plane, = composition.roof.planes
        props = plane["properties"]
        bearings = props["structure_bearings"]
        assert bearings["schema"] == HORIZONTAL_SEAT_SCHEMA
        members = {row["id"]: row for row in props["structure_layout"]["members"]}
        columns = {str(row.id) for row in composition.columns
                   if str(row.floor_id) == str(composition.floors[-1].floor_id)}
        assert len(columns) == 4
        assert {row["column_id"] for row in bearings["bearings"]} == columns
        assert len(bearings["bearings"]) == len(columns)
        for row in bearings["bearings"]:
            assert members[row["member_id"]]["role"] == "eave_beam"
            assert row["seat_footprint"]["gross_overlap_mm2"] == pytest.approx(20_000.0)

        from app.services.calculators.roof_section_fit import SCHEMA, section_fit_report
        from app.services.generators.roof_structure_model import validate_roof_structure_layout

        layout = validate_roof_structure_layout(plane)
        assert layout is not None
        endpoints = {member.id: {member.start_mm, member.end_mm} for member in layout.members}
        fit = section_fit_report(layout.members, {
            "schema": SCHEMA, "basis_ref": "Batch B uncut analytical envelope regression",
            "cuts": {member_id: {"start_mm": 0.0, "end_mm": 0.0} for member_id in endpoints},
        })
        declared_fit = section_fit_report(layout.members, props["frame_analysis"]["section_fit"])
        assert declared_fit["passes"] and not declared_fit["overlap_pairs"]
        assert any(value for cuts in props["frame_analysis"]["section_fit"]["cuts"].values()
                   for value in cuts.values()), "must exercise nontrivial cuts"
        assert len(endpoints) == 77
        assert fit["overlap_pairs"]
        assert not fit["passes"]  # This does not establish assembly or connection fit.
        for pair in fit["overlap_pairs"]:
            left, right = pair["member_ids"]
            assert endpoints[left] & endpoints[right], pair

    def test_cad_quality_oracle_passes(self, level2_batch_b_delivery: tuple[GeneratorInput, bytes]) -> None:
        """CAD quality oracle must return PASS for valid output."""
        input_data, zip_bytes = level2_batch_b_delivery
        pdf = asyncio.run(FloorPlanPDFGenerator().generate(input_data))
        result = verify_dxf_zip_quality(
            zip_bytes,
            floor_plan_pdf_bytes=pdf.content,
        )
        assert result["verdict"] == "PASS", (
            f"Oracle FAIL: {result['errors']}; {_auxiliary_failure_summary(result)}"
        )

    def test_cad_quality_oracle_requires_paired_pdf(
        self, level2_batch_b_delivery: tuple[GeneratorInput, bytes],
    ) -> None:
        """A locally valid DXF stays NEEDS_EVIDENCE without its paired PDF."""
        _, zip_bytes = level2_batch_b_delivery
        result = verify_dxf_zip_quality(zip_bytes)
        assert result["local_verdict"] == "PASS", _auxiliary_failure_summary(result)
        assert result["verdict"] == "NEEDS_EVIDENCE"

    def test_elevation_source_components_project_at_declared_dimensions(self) -> None:
        from tests.helpers.report_rcp_cad import data, markers

        source = _make_auxiliary_input()
        package = _generate_zip(source)
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            scorecards = json.loads(archive.read(manifest["sheet_scorecards"]["proof"]))["scorecards"]
            roof_card, = [row for row in scorecards if row["layout_name"] == "ROOF-PLAN"]
            document = ezdxf.read(io.StringIO(archive.read("dxf/floor-1.dxf").decode("utf-8-sig")))
            roof_member, = [row["dxf_file"] for row in manifest["floors"] if any(
                sheet["layout_name"] == "ROOF-PLAN" for sheet in row["auxiliary_sheets"])]
            roof_document = ezdxf.read(io.StringIO(archive.read(roof_member).decode("utf-8-sig")))
        drainage, = [criterion for criterion in roof_card["criteria"] if criterion["name"] == "drainage_system"]
        assert drainage["pass"], drainage
        all_markers = {marker for row in roof_document.modelspace()
                       if data(row).get("sheet_layout") == "ROOF-PLAN" for marker in markers(row)}
        assert {"ROOF_GUTTER", "ROOF_DOWNSPOUT", "ROOF_DRAIN_FLOW",
                "ROOF_STRUCTURE_NEEDS_DATA", "ROOF_DRAINAGE_NEEDS_DATA"} <= all_markers
        assert roof_card["semantic_presence_verdict"] == "FAIL", "Plan geometry is not hydraulic/structural evidence"
        verdict = verify_dxf_zip_quality(package)
        assert verdict["local_verdict"] == "FAIL"
        failures = _auxiliary_failure_summary(verdict)
        assert set(failures["ROOF-PLAN"]["missing_sources"]) == {
            "ROOF_DRAINAGE_NEEDS_DATA", "ROOF_STRUCTURE_NEEDS_DATA",
        }
        for direction in ("SOUTH", "NORTH", "WEST", "EAST"):
            assert failures[f"ELEV-{direction}"]["missing_sources"] == ["ELEVATION_ROOF_SOURCE_GAP"]
            drawing = [row for row in document.modelspace() if data(row).get("sheet_layout") == f"ELEV-{direction}"]
            slabs = {data(row)["floor_number"]: row for row in drawing if "ELEVATION_SLAB" in markers(row)}
            assert set(slabs) == {"1", "2"}, f"{direction}: missing explicit floor slab ink"
            ffl = {data(row)["floor_id"]: row.dxf.start.y for row in drawing if "ELEVATION_LEVEL" in markers(row)}
            for number, thickness, width in (("1", 120., 8500.), ("2", 150., 5000.)):
                row = slabs[number]
                assert row.dxftype() == "LWPOLYLINE" and row.closed
                points = list(row.get_points("xy"))
                xs, ys = zip(*points, strict=True)
                top = ffl[data(row)["floor_id"]]
                assert max(ys) == pytest.approx(top)
                assert min(ys) == pytest.approx(top-thickness)
                expected_span = width if direction in {"SOUTH", "NORTH"} else (5000. if number == "1" else 6000.)
                assert max(xs)-min(xs) == pytest.approx(expected_span)
            assert not any("ELEVATION_STOREY_GAP" in markers(row) for row in drawing)
            fascia = [row for row in drawing if "ELEVATION_FASCIA" in markers(row)]
            assert fascia, f"{direction}: no supplied fascia ink"
            for row in fascia:
                assert row.dxftype() == "LWPOLYLINE" and row.closed
                a, b, c, d = list(row.get_points("xy"))
                assert (a[1]-d[1], b[1]-c[1]) == pytest.approx((220., 220.))
            openings = [row for row in drawing if "ELEVATION_OPENING" in markers(row)]
            assert len(openings) == 1, f"{direction}: expected exactly one supplied opening"
            for opening in openings:
                assert opening.dxftype() == "LWPOLYLINE" and opening.closed
                xs, ys = zip(*opening.get_points("xy"), strict=True)
                assert (max(xs)-min(xs), max(ys)-min(ys)) == pytest.approx((600., 900.))
                assert min(ys) == pytest.approx(ffl[data(opening)["floor_id"]]+1050.)
            assert any("ELEVATION_FRAME_INNER" in markers(row) for row in drawing)
            # Separate the resolved facade components from unresolved engineering.
            assert any("ELEVATION_ROOF_SOURCE_GAP" in markers(row) for row in drawing)
            assert not any({"ELEVATION_FASCIA_GAP", "ELEVATION_DETAIL_GAP"} & markers(row) for row in drawing)

    def test_declared_architecture_elevation_pdf_pairs_with_cad(self, tmp_path: Path) -> None:
        from app.services.generators.cad_truth_gate import verify_elevation_pdf_against_cad
        from app.services.generators.elevation_generator import ElevationGenerator

        source = _make_auxiliary_input()
        composition = source.dxf_composition
        assert composition is not None
        # Architecture-only pairing on identical facade inputs. The complete
        # multidisciplinary fixture still has separate, strict quality gates.
        composition.devices = []
        composition.fixtures = []
        package = _generate_zip(source)
        pdf = asyncio.run(ElevationGenerator().generate(source))
        parity = verify_elevation_pdf_against_cad(pdf.content, package)
        (tmp_path / "batch-b-elevation-parity.json").write_text(json.dumps(parity, indent=2), encoding="utf-8")
        assert parity["verdict"] == "PASS", parity["errors"]
        (tmp_path / "batch-b-architecture.zip").write_bytes(package)
        (tmp_path / "batch-b-elevation.pdf").write_bytes(pdf.content)


# ── Negative tests ─────────────────────────────────────────────────────────────


class TestBatchBNegative:
    """Negative tests — prove parser catches contract violations."""

    @pytest.mark.parametrize(("missing", "marker", "faces"), [
        ("slab", "ELEVATION_STOREY_GAP", {"SOUTH", "NORTH", "WEST", "EAST"}),
        ("fascia", "ELEVATION_FASCIA_GAP", {"SOUTH", "NORTH", "WEST", "EAST"}),
        ("frame", "ELEVATION_DETAIL_GAP", {"SOUTH", "NORTH", "WEST", "EAST"}),
        ("junction", "ELEVATION_STOREY_GAP", {"SOUTH", "WEST"}),
    ])
    def test_elevation_keeps_unresolved_component_visible(self, missing: str, marker: str, faces: set[str]) -> None:
        from app.services.generators.dxf_section_elevation_views import draw_elevation_views
        from app.services.generators.drawing_conventions import APPID_SCAFFOLD
        from tests.helpers.report_rcp_cad import data, markers

        source = _make_auxiliary_input()
        composition = source.dxf_composition
        assert composition is not None and composition.roof is not None
        upper = composition.floors[1]
        if missing == "slab":
            upper.slab_thickness_mm = None
        elif missing == "fascia":
            del composition.roof.planes[0]["properties"]["edge_trim"]
        elif missing == "frame":
            for opening in upper.openings:
                del opening["properties"]["assembly_profile"]
        else:
            # Incorrect lower wall / upper slab underside junction.
            upper.slab_thickness_mm = 100.
        doc = ezdxf.new()
        doc.appids.new(APPID_SCAFFOLD)
        draw_elevation_views(doc.modelspace(), composition.floors, composition.roof,
                             offset_x=0., offset_y=0., audit_tag="batch-b-missing-source")
        notices = [row for row in doc.modelspace() if marker in markers(row)]
        emitted = {data(row)["direction"] for row in notices}
        assert faces <= emitted
        assert all(row.dxftype() == "TEXT" and row.dxf.text.strip() and row.dxf.height > 0 for row in notices)
        if missing in {"slab", "junction"}:
            expected_gap = ("FLOOR_SLAB_SOURCE_MISSING:L2" if missing == "slab"
                            else "STOREY_JUNCTION_UNRESOLVED:L1-L2")
            assert all(data(row)["gap_code"] == expected_gap for row in notices)

    def test_oracle_rejects_missing_roof_profile_source(self) -> None:
        source = _make_input()
        assert source.dxf_composition is not None
        source.dxf_composition.roof = None
        raw = _generate_zip(source)
        result = verify_dxf_zip_quality(raw)
        assert result["verdict"] == "FAIL"
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            cards = json.loads(archive.read(manifest["sheet_scorecards"]["proof"]))
        elevations = [row for row in cards["scorecards"] if row["model_kind"] == "building_elevation"]
        assert len(elevations) == 4
        assert all("missing_required_geometry:roof_profile" in row["hard_failures"] for row in elevations)

    def test_oracle_rejects_missing_exterior_dimension_source(self) -> None:
        source = _make_input()
        assert source.dxf_composition is not None
        for floor in source.dxf_composition.floors:
            for wall in floor.wall_segments:
                wall.pop("is_exterior")
        source_hash = declared_placement_hash(source.dxf_composition)
        for device in source.dxf_composition.devices:
            device.source_ref["source_model_hash"] = source_hash
        result = verify_dxf_zip_quality(_generate_zip(source))
        assert result["verdict"] == "FAIL"
        assert any("CAD_DIMENSION_GRAPHICS: A-ARCH.dxf/A-401" in error for error in result["errors"])

    def test_oracle_catches_missing_proofs(self) -> None:
        """Oracle must FAIL if proofs/ is missing."""
        # Create a minimal ZIP without proofs
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "b-123",
                "design_run_id": "dr-456",
                "floors": [{"floor_number": 1, "source_status": "preliminary", "proofs": {}}],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL", "Oracle should FAIL on missing proofs"

    def test_oracle_catches_building_id_equals_design_run_id(self) -> None:
        """Oracle must FAIL if building_id == design_run_id."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "same-id",
                "design_run_id": "same-id",
                "floors": [],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"
        assert any("building_id" in e for e in result["errors"])

    def test_oracle_catches_verified_without_proofs(self) -> None:
        """Oracle must FAIL if source_status='verified' without full proof chain."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "b-1",
                "design_run_id": "dr-2",
                "floors": [{
                    "floor_number": 1,
                    "source_status": "verified",
                    "proofs": {"dim_source_map": "proofs/dim_source_map_floor-1.json"},
                    "proof_hashes": {"dim_source_map": "fake"},
                }],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"
        assert any("verified" in e for e in result["errors"])

    def test_oracle_catches_schema_v1(self) -> None:
        """Oracle must FAIL if manifest uses schema v1 (no proofs support)."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {
                "schema": "scaffold.dxf.manifest/1",
                "building_id": "b-1",
                "design_run_id": "dr-2",
                "floors": [],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"

    def test_oracle_catches_hash_mismatch(self) -> None:
        """Oracle must FAIL if proof_hashes doesn't match actual file hash."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            ds_map = json.dumps({"entries": [{"dim_id": "r1-w"}]}).encode()
            zf.writestr("proofs/dim_source_map_floor-1.json", ds_map)
            manifest = {
                "schema": "scaffold.dxf.manifest/2",
                "building_id": "b-1",
                "design_run_id": "dr-2",
                "floors": [{
                    "floor_number": 1,
                    "source_status": "preliminary",
                    "source_status_by_discipline": {"architecture": "preliminary"},
                    "proofs": {"dim_source_map": "proofs/dim_source_map_floor-1.json"},
                    "proof_hashes": {"dim_source_map": "wrong_hash"},
                }],
            }
            zf.writestr("manifest.json", json.dumps(manifest))
        result = verify_dxf_zip_quality(buf.getvalue())
        assert result["verdict"] == "FAIL"
        assert any("hash mismatch" in e for e in result["errors"])

    def test_oracle_catches_scale_bar_with_wrong_geometry(self) -> None:
        """A scale label cannot conceal a paper-space bar with the wrong width."""
        def stretch_scale_bar(document: Any) -> None:
            layout = document.layouts.get("Layout1")
            segments = [
                entity
                for entity in layout
                if entity.dxftype() == "LWPOLYLINE"
                and str(entity.dxf.layer) == "X-SCBAR"
            ]
            segment = max(
                segments,
                key=lambda entity: max(
                    float(point[0]) for point in entity.get_points("xy")
                ),
            )
            points = list(segment.get_points("xyseb"))
            right = max(float(point[0]) for point in points)
            segment.set_points(
                [
                    (
                        float(point[0]) + 10.0
                        if float(point[0]) == right
                        else float(point[0]),
                        *point[1:],
                    )
                    for point in points
                ],
                format="xyseb",
            )

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            stretch_scale_bar,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("scale bar" in error for error in result["errors"])

    def test_oracle_catches_title_block_text_below_contract_height(self) -> None:
        """Title-block lineage remains readable at the locked 2.5 mm minimum."""
        def shrink_title_text(document: Any) -> None:
            layout = document.layouts.get("Layout1")
            title = next(
                entity
                for entity in layout
                if entity.dxftype() == "INSERT"
                and str(entity.dxf.name) == "SCAFFOLD-TITLEBLOCK"
            )
            title.attribs[0].dxf.height = 2.0

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            shrink_title_text,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("title block" in error for error in result["errors"])

    def test_oracle_catches_sanitary_route_without_pipe_type(self) -> None:
        """A colored line on S-PIPE is not a sanitary route without semantics."""
        def relabel_plain_line(document: Any) -> None:
            line = next(
                entity
                for entity in document.modelspace()
                if entity.dxftype() == "LINE"
            )
            line.dxf.layer = "S-PIPE"

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            relabel_plain_line,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("pipe_type" in error for error in result["errors"])

    def test_oracle_catches_sanitary_fixture_without_source_lineage(self) -> None:
        """An editable fixture symbol cannot pass after its DB source is removed."""

        def remove_fixture_source(document: Any) -> None:
            fixture = next(
                entity
                for entity in document.modelspace()
                if str(entity.dxf.layer) == "S-FIXT"
            )
            fixture.set_xdata(
                "SCAFFOLD",
                [
                    tag
                    for tag in fixture.get_xdata("SCAFFOLD")
                    if getattr(tag, "value", None)
                    != "source_table=bim.plumbing_fixture_placements"
                ],
            )

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            remove_fixture_source,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("fixture source XDATA" in error for error in result["errors"])

    def test_oracle_catches_auxiliary_entity_without_sheet_lineage(self) -> None:
        """Named CAD sheets cannot pass when an entity loses its sheet binding."""

        def remove_rcp_sheet_binding(document: Any) -> None:
            for entity in document.modelspace():
                try:
                    xdata = list(entity.get_xdata("SCAFFOLD"))
                except Exception:
                    continue
                if not any(
                    getattr(tag, "value", None) == "sheet_layout=RCP-F1"
                    for tag in xdata
                ):
                    continue
                entity.set_xdata(
                    "SCAFFOLD",
                    [
                        tag
                        for tag in xdata
                        if getattr(tag, "value", None) != "sheet_layout=RCP-F1"
                    ],
                )
                return
            raise AssertionError("generated RCP-F1 entity not found")

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            remove_rcp_sheet_binding,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("entity lineage" in error for error in result["errors"])

    def test_oracle_catches_auxiliary_title_block_mismatch(self) -> None:
        """A named sheet cannot pass with a title block from another drawing."""

        def tamper_rcp_title(document: Any) -> None:
            layout = document.layouts.get("RCP-F1")
            title = next(
                entity
                for entity in layout
                if entity.dxftype() == "INSERT"
                and str(entity.dxf.name) == "SCAFFOLD-TITLEBLOCK"
            )
            drawing_title = next(
                attribute
                for attribute in title.attribs
                if str(attribute.dxf.tag) == "DRAWING_TITLE"
            )
            drawing_title.dxf.text = "TAMPERED SHEET"

        tampered = _mutate_first_floor_dxf(
            _generate_zip(_make_input()),
            tamper_rcp_title,
        )
        result = verify_dxf_zip_quality(tampered)
        assert result["verdict"] == "FAIL"
        assert any("RCP-F1 title block" in error for error in result["errors"])


def test_batch_b_recessed_assembly_seats_replay_actual_heads_without_approving_connections():
    from copy import deepcopy

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
    from app.services.generators.roof_bearing_model import horizontal_seat_footprint, validate_roof_bearings
    from app.services.generators.roof_structure_model import validate_roof_structure_layout

    trial_path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_batch_b_recessed_seat_trial.json"
    trial = json.loads(trial_path.read_bytes())
    data = _make_supported_batch_b_input(trial)
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    props = plane["properties"]
    structure = validate_roof_structure_layout(plane)
    assert structure is not None
    context = frame_context(composition)
    bearings = validate_roof_bearings(plane, structure, context)
    assert len(bearings) == 4
    eave_ids = {m["id"] for m in props["structure_layout"]["members"] if m["role"] == "eave_beam"}
    members = {m.id: m for m in structure.members}
    columns = {str(c.id): c for c in composition.columns}
    for bearing in bearings:
        column = columns[bearing.column_id]
        assert bearing.seat_footprint is not None
        footprint = bearing.seat_footprint
        assert footprint["method"] == "fitted_assembly_plate_overlap"
        assert footprint["gross_overlap_mm2"] == pytest.approx(22500.)
        assert footprint["column_head_mm2"] == pytest.approx(40000.)
        assert footprint["centroid_mm"] == pytest.approx([column.x_mm, column.y_mm, 5700.])
        member = members[bearing.member_id]
        node = next(point for point in (member.start_mm, member.end_mm)
                    if point[:2] == (column.x_mm, column.y_mm))
        assert horizontal_seat_footprint(structure.members, eave_ids, node,
            (column.x_mm, column.y_mm, column.width_mm, column.depth_mm, 5700.),
            props["frame_analysis"]["section_fit"]["cuts"]) is None
    report = validate_roof_frame_analysis(plane, context)
    assert report is not None and not report["capacity_approval"]
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert len(report["physical_member_self_weight"]["members"]) == 77
    assert all(row["seat_footprint"]["gross_overlap_mm2"] == pytest.approx(22500.)
               for row in report["bearing_contact_demands"].values())
    if "receiving_plate_weight_source" in trial:
        assert report["joint_self_weight"]["total_weight_kn"] == pytest.approx(4.3792740185)
    assert report["physical_member_self_weight"]["total_weight_kn"] < report["physical_member_self_weight"]["analytical_axis_weight_kn"]
    for balance in report["equilibrium"].values():
        assert balance["residual_force_kn"] == pytest.approx([0., 0., 0.], abs=1e-7)
        assert balance["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-7)

    for defect in ("missing_face", "wrong_cut_face", "outside_head", "pocket"):
        broken = deepcopy(plane)
        source = broken["properties"]["structure_bearings"]["bearings"][0]["assembly_seat"]
        if defect == "missing_face":
            source["receiving_faces"].pop()
        elif defect == "wrong_cut_face":
            source["receiving_faces"][0]["corners_mm"][0][0] += 1.
        elif defect == "outside_head":
            for corner in source["plate_bottom_corners_mm"]:
                corner[0] += 50.
        else:
            source["recess_width_mm"] = 199.
        with pytest.raises(ValueError, match="ROOF_BEARING_SOURCE"):
            validate_roof_bearings(broken, structure, context)

    zip_bytes = _generate_zip(data)
    result = verify_dxf_zip_quality(zip_bytes)
    assert result["local_verdict"] == "FAIL", "unrated assembly cannot clear the original engineering gap"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_contact_offset_link_reanalyses_the_actual_head():
    from copy import deepcopy
    import math

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_batch_b_recessed_seat_trial.json"
    trial = json.loads(path.read_bytes())
    data = _make_supported_batch_b_input(trial)
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    original = deepcopy(plane)
    frame = plane["properties"]["frame_analysis"]
    context = frame_context(composition)
    previous = validate_roof_frame_analysis(plane, context)
    assert previous is not None
    for support in frame["supports"]:
        support["bearing_link"] = {
            "schema": "scaffold.roof_vertical_bearing_link/1",
            "component_id": support["bearing_id"] + ":TRIAL-STEM",
            "basis_ref": "Trial finite steel stem to actual contact; pin at head datum only, not qualified",
            "diameter_mm": 100., "E_mpa": 210000., "nu": .3,
            "density_kn_m3": 77., "case": "SELF_WEIGHT",
        }
        support["restraints"] = dict(DX=True, DY=True, DZ=True, RX=False, RY=False, RZ=False)
    before = deepcopy(plane)
    report = validate_roof_frame_analysis(plane, context)
    assert report is not None and plane == before
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert not report["capacity_approval"]
    assert len(report["bearing_links"]) == 4
    assert len(report["nodes"]) == 42 and len(report["members"]) == 77
    expected = math.pi * .05**2 * .1 * 77.
    for bearing_id, link in report["bearing_links"].items():
        assert link["weight_kn"] == pytest.approx(expected)
        assert link["length_mm"] == pytest.approx(100.)
        assert link["contact_mm"][2] == pytest.approx(5700.)
        assert link["axis_point_mm"][2] == pytest.approx(5800.)
        assert link["section"]["area_m2"] == pytest.approx(math.pi * .05**2)
        assert link["section"]["iy_m4"] == pytest.approx(math.pi * .1**4 / 64.)
        assert link["section"]["j_m4"] == pytest.approx(math.pi * .1**4 / 32.)
        for case, action in report["bearing_contact_demands"][bearing_id]["combinations"].items():
            assert action["moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-7)
            top = link["axis_actions"][case]
            factor = frame["load_combinations"][case].get("SELF_WEIGHT", 0.)
            assert top[:3] == pytest.approx([-action["force_kn"][0], -action["force_kn"][1],
                                             -action["force_kn"][2]-factor*expected], abs=1e-7)
            assert top[3:] == pytest.approx([-.1*action["force_kn"][1],
                                              .1*action["force_kn"][0], 0.], abs=1e-7)
    for case, balance in report["equilibrium"].items():
        factor = frame["load_combinations"][case].get("SELF_WEIGHT", 0.)
        assert balance["applied_force_kn"][2] == pytest.approx(
            previous["equilibrium"][case]["applied_force_kn"][2]-4*expected*factor)
        assert balance["residual_force_kn"] == pytest.approx([0.,0.,0.], abs=1e-7)
        assert balance["residual_moment_knm"] == pytest.approx([0.,0.,0.], abs=1e-7)
    plane["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(plane, context) == report
    plane["properties"].pop("frame_analysis_report")
    frame["supports"][0]["bearing_link"]["diameter_mm"] = 151.
    with pytest.raises(ValueError, match="bearing_link.*plate"):
        validate_roof_frame_analysis(plane, context)
    assert validate_roof_frame_analysis(original, context) == previous
    # The same physical model must be obtainable through the real new-run
    # proposal/replay, not just by modifying a calculation input in place.
    import hashlib

    weld_path = path.with_name("phase28i_batch_b_contact_link_weld_trial.json")
    weld_source = json.loads(weld_path.read_bytes())
    assert weld_source["assembly_trial_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    fresh = _make_supported_batch_b_input(trial, contact_link_trial=True, weld_source=weld_source)
    fresh_composition = fresh.dxf_composition
    assert fresh_composition is not None and fresh_composition.roof is not None
    fresh_plane, = fresh_composition.roof.planes
    fresh_report = validate_roof_frame_analysis(fresh_plane, frame_context(fresh_composition))
    assert fresh_report is not None and not fresh_report["fitted_joints"]["preliminary_source_complete"]
    for bearing_id, action in report["bearing_contact_demands"].items():
        assert fresh_report["bearing_contact_demands"][bearing_id]["combinations"] == action["combinations"]
    assert fresh_report["equilibrium"] == report["equilibrium"]
    ends = [end["connection_end_check"]["fillet_weld_report"]
            for rows in fresh_report["member_on_joint_global_actions"].values() for end in rows]
    assert len(ends) == 154
    assert all(check["passes"] for end in ends for check in end["combinations"].values())
    assert max(end["combinations"]["STR_GRAVITY"]["utilization"] for end in ends) == pytest.approx(.987853440534)
    assert all(row["status"] == "within_declared_envelope" for row in fresh_report["connection_end_coverage"])
    assert len(fresh_report["fitted_joints"]["unverified_bearing_links"]) == 4
    # A passing component weld screen must never qualify an unverified pin,
    # anchor, receiving plate or whole assembly in the delivered CAD.
    result = verify_dxf_zip_quality(_generate_zip(fresh))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_thick_receivers_clear_the_actual_recess_and_preserve_unrated_gates():
    from copy import deepcopy

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
    from app.services.generators.roof_bearing_model import validate_roof_bearings
    from app.services.generators.roof_structure_model import validate_roof_structure_layout

    root = Path(__file__).resolve().parents[1] / "fixtures"
    legacy = json.loads((root / "phase28i_batch_b_recessed_seat_trial.json").read_bytes())
    unsafe = deepcopy(legacy)
    for seat in unsafe["seats_by_column"].values():
        seat.update(schema="scaffold.roof_fitted_assembly_seat/2",
                    receiving_plate_thickness_mm=12., minimum_recess_land_mm=1.)
    # The old surface-only fit is not valid for full receiving plate thickness.
    with pytest.raises(ValueError, match="receiving plate thickness enters"):
        _make_supported_batch_b_input(unsafe, contact_link_trial=True)

    trial = json.loads((root / "phase28i_batch_b_net_hub_trial.json").read_bytes())
    data = _make_supported_batch_b_input(
        trial, contact_link_trial=True, weld_source=trial["weld_source"],
        relative_deflection_diagnostic=True,
    )
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    context = frame_context(composition)
    structure = validate_roof_structure_layout(plane)
    assert structure is not None
    bearings = validate_roof_bearings(plane, structure, context)
    assert len(bearings) == 4
    for bearing in bearings:
        footprint = bearing.seat_footprint
        assert footprint is not None
        assert footprint["receiving_plate_thickness_mm"] == 12.
        assert footprint["minimum_recess_land_mm"] == 1.
        assert footprint["gross_overlap_mm2"] == pytest.approx(22500.)
    report = validate_roof_frame_analysis(plane, context)
    assert report is not None and not report["capacity_approval"]
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert report["joint_self_weight"]["total_weight_kn"] == pytest.approx(12.43046860634962)
    assert not report["section_fit_check"]["overlap_pairs"]
    assert len(report["members"]) == 77 and len(report["fitted_joints"]["nodes"]) == 42
    assert len(report["bearing_links"]) == 4
    assert all(link["section"]["diameter_mm"] == 50.
               and all(link["restraints_at_contact"].values())
               for link in report["bearing_links"].values())
    ends = [(node_id, end["member_id"], end["connection_end_check"]["fillet_weld_report"])
            for node_id, rows in report["member_on_joint_global_actions"].items() for end in rows]
    assert len(ends) == 154
    failures = [(node, member, case) for node, member, weld in ends
                for case, row in weld["combinations"].items() if not row["passes"]]
    assert set(failures) == {
        ("N0023", "19e9b8de-48da-5a58-ab4b-716082555aa2", "STR_GRAVITY"),
        ("N0025", "02008b9c-c9fc-5645-bac8-3c7ee2f744c6", "STR_GRAVITY"),
    }
    peak = max(row["utilization"] for _, _, weld in ends for row in weld["combinations"].values())
    assert peak == pytest.approx(1.0205873945035504, rel=1.e-7)
    assert all(max(map(abs, row["residual_force_kn"] + row["residual_moment_knm"])) < 1.e-6
               for row in report["equilibrium"].values())
    for bad_value in (0., -1., True, 24.):
        mutated = deepcopy(plane)
        seat = mutated["properties"]["structure_bearings"]["bearings"][0]["assembly_seat"]
        seat["receiving_plate_thickness_mm"] = bad_value
        with pytest.raises(ValueError, match="ROOF_BEARING_SOURCE"):
            validate_roof_bearings(mutated, structure, context)
    # A net mass and thickness-aware fit must not erase unresolved weld or
    # whole-assembly capacity gaps from the real drawing package.
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_assembly_selection_cannot_promote_an_unqualified_physical_candidate():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_batch_b_net_hub_trial.json"
    trial = json.loads(path.read_bytes())
    with pytest.raises(ValueError, match="candidate_search.exhausted") as failure:
        _make_supported_batch_b_input(
            trial, contact_link_trial=True, weld_source=trial["weld_source"],
            relative_deflection_diagnostic=True, assembly_search=True,
        )
    outcome, = json.loads(str(failure.value).split("candidate_search.exhausted: ", 1)[1])
    assert outcome["status"] == "rejected"
    assert {"assembly_rating_source_missing", "assembly_contact_source_missing",
            "assembly_checks_incomplete_or_outside_bounds",
            "declared_connection_component_shortfall"} <= set(outcome["reasons"])
    assert outcome["weight_breakdown_kn"]["joint_components"] == pytest.approx(12.43046860634962)
    assert outcome["weight_breakdown_kn"]["bearing_links"] == pytest.approx(.06047565858160353)
    assert outcome["self_weight_kn"] == pytest.approx(sum(outcome["weight_breakdown_kn"].values()))


def test_batch_b_directional_fillets_close_actual_component_shortfalls_without_assembly_waiver():
    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

    root = Path(__file__).resolve().parents[1] / "fixtures"
    trial = json.loads((root / "phase28i_batch_b_net_hub_trial.json").read_bytes())
    for detail in trial["weld_source"]["details"]:
        detail["fillet_weld_group"].update(
            schema="scaffold.roof_connection_fillet_welds/2",
            geometry="external_right_angle_equal_leg",
            directional_basis_ref="EN 1993-1-8:2005 4.5.3.2 Eq 4.1; nominal trial",
        )
    data = _make_supported_batch_b_input(
        trial, contact_link_trial=True, weld_source=trial["weld_source"],
        relative_deflection_diagnostic=True,
    )
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    report = validate_roof_frame_analysis(plane, frame_context(composition))
    assert report is not None and not report["capacity_approval"]
    joints = report["fitted_joints"]
    assert not joints["preliminary_source_complete"]
    assert len(joints["unrated_nodes"]) == 42
    assert len(joints["unrated_bearings"]) == len(joints["unverified_bearing_links"]) == 4
    ends = [(node_id, end["member_id"], end["connection_end_check"]["fillet_weld_report"])
            for node_id, rows in report["member_on_joint_global_actions"].items() for end in rows]
    cases = [(node, member, case, result) for node, member, weld in ends
             for case, result in weld["combinations"].items()]
    assert len(ends) == 154 and len(cases) == 462
    assert all(row["passes"] for _, _, _, row in cases)
    assert max(row["utilization"] for _, _, _, row in cases) == pytest.approx(.816729960824047, rel=1.e-7)
    assert max(row["simplified_utilization"] for _, _, _, row in cases) == pytest.approx(1.0205873945035504, rel=1.e-7)
    assert all(max(map(abs, row["residual_force_kn"] + row["residual_moment_knm"])) < 1.e-6
               for row in report["equilibrium"].values())
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_flush_embedded_head_source_uses_top_interface_not_plate_bottom(tmp_path, monkeypatch):
    from copy import deepcopy
    import hashlib
    import math

    import numpy as np
    from app.services.calculators import roof_fitted_joints
    from app.services.calculators.roof_frame_analysis import _digest, validate_roof_frame_analysis
    from app.services.generators.roof_bearing_model import validate_roof_bearings
    from app.services.generators.roof_structure_model import validate_roof_structure_layout

    root = Path(__file__).resolve().parents[1] / "fixtures"
    trial = json.loads((root / "phase28i_batch_b_net_hub_trial.json").read_bytes())
    # New preliminary support family, same actual columns and roof axes.
    # Embedded plate belongs to the concrete support, not the roof node
    # self-weight inventory. No manufacturer capacity is asserted.
    joints = {j["node_id"]: j for j in trial["receiving_plate_weight_source"]["joints"]}
    for cid, seat in trial["seats_by_column"].items():
        top = deepcopy(seat["plate_bottom_corners_mm"])
        seat.update(
            schema="scaffold.roof_fitted_assembly_seat/3",
            plate_top_corners_mm=top,
            plate_bottom_corners_mm=[[x, y, z-25.] for x, y, z in top],
            embedded_plate_thickness_mm=25.,
            embedded_plate_basis_ref="Nominal flush cast-in support detail; no anchor or stiffness approval",
        )
        node = seat["plate_id"].split(":")[0]
        joint = joints[node]
        removed, = [c for c in joint["components"] if c["id"].endswith(":seat-net-annulus")]
        joint["components"].remove(removed)
        trial["bearing_link_trial"]["links_by_column"][cid]["basis_ref"] = (
            "Physical solid stem to flush steel top; ideal fixed head, not verified")
    for detail in trial["weld_source"]["details"]:
        detail["fillet_weld_group"].update(
            schema="scaffold.roof_connection_fillet_welds/2",
            geometry="external_right_angle_equal_leg",
            directional_basis_ref="EN 1993-1-8:2005 4.5.3.2 Eq 4.1; nominal trial",
        )
    data = _make_supported_batch_b_input(
        trial, contact_link_trial=True, weld_source=trial["weld_source"],
        relative_deflection_diagnostic=True,
    )
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    props = plane["properties"]
    context = roof_fitted_joints.frame_context(composition)
    structure = validate_roof_structure_layout(plane)
    assert structure is not None
    bearings = validate_roof_bearings(plane, structure, context)
    assert len(bearings) == 4
    report = validate_roof_frame_analysis(plane, context)
    assert report is not None and not report["capacity_approval"]
    assert len(report["members"]) == 77 and len(report["nodes"]) == 42
    assert len(report["fitted_joints"]["unrated_nodes"]) == 42
    assert len(report["fitted_joints"]["unrated_bearings"]) == 4
    assert len(report["fitted_joints"]["unverified_bearing_links"]) == 4
    assert not report["fitted_joints"]["preliminary_source_complete"]
    for bearing in bearings:
        footprint = bearing.seat_footprint
        assert footprint is not None
        embed = footprint["embedded_plate"]
        assert embed["thickness_mm"] == 25.
        assert embed["volume_mm3"] == pytest.approx(562500.)
        assert footprint["column_head_mm2"] == pytest.approx(40000.)
        assert embed["column_geometry_mm"] == {
            "head_centroid": [*embed["top_centroid_mm"][:2],5700.],
            "width": 200., "depth": 200., "height": 2700.,
        }
        assert embed["top_centroid_mm"][2] == pytest.approx(5700.)
        assert embed["bottom_centroid_mm"][2] == pytest.approx(5675.)
        assert footprint["centroid_mm"] == embed["top_centroid_mm"]
        assert footprint["gross_overlap_mm2"] == pytest.approx(22500.)
        link = report["bearing_links"][bearing.id]
        assert link["length_mm"] == pytest.approx(100.)
        assert link["weight_kn"] == pytest.approx(math.pi*.025**2*.1*77.)
        demand = report["bearing_contact_demands"][bearing.id]
        assert demand["contact_mm"] == embed["top_centroid_mm"]
        underside = demand["embedded_plate_bottom_demand"]
        assert underside["datum_mm"] == embed["bottom_centroid_mm"]
        assert underside["scope"] == "roof_load_wrench_transport_only_excludes_support_self_weight"
        for case, row in demand["combinations"].items():
            other = underside["combinations"][case]
            assert other["force_kn"] == row["force_kn"]
            assert other["moment_knm"] == pytest.approx(
                np.array(row["moment_knm"])+np.cross([0.,0.,.025], row["force_kn"]))
    assert all(max(map(abs, row["residual_force_kn"]+row["residual_moment_knm"])) < 1.e-6
               for row in report["equilibrium"].values())
    props["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(plane, context) == report
    props.pop("frame_analysis_report")
    for defect in ("above_head", "bad_depth", "shift_bottom"):
        mutated = deepcopy(plane)
        seat = mutated["properties"]["structure_bearings"]["bearings"][0]["assembly_seat"]
        if defect == "above_head":
            for pt in seat["plate_top_corners_mm"]:
                pt[2] += 25.
        elif defect == "bad_depth":
            seat["embedded_plate_thickness_mm"] = 2701.
        else:
            for pt in seat["plate_bottom_corners_mm"]:
                pt[0] += 1.
        with pytest.raises(ValueError, match="ROOF_BEARING_SOURCE"):
            validate_roof_bearings(mutated, structure, context)

    # Head contact qualification cannot reuse an envelope at the wrong datum.
    support = props["frame_analysis"]["supports"][0]
    binding = report["bearing_nodes"][support["bearing_id"]]
    footprint = report["bearing_contact_demands"][support["bearing_id"]]["seat_footprint"]
    limits = dict.fromkeys(("fx_kn","fy_kn","fz_kn","mx_knm","my_knm","mz_knm"), 100.)
    envelope = {
        "schema": "scaffold.roof_bearing_contact_envelope/1", "column_id": binding["column_id"],
        "detail_ref": "Synthetic test only", "basis_ref": "Synthetic test only",
        "positive_limits": {**limits, "fz_kn": 50.}, "negative_limits": limits,
    }
    support["contact_envelope"] = envelope
    with pytest.raises(ValueError, match="embedded.*contact envelope"):
        validate_roof_frame_analysis(plane, context)
    # Test-only document proves binding and replay, not actual capacities.
    document = b"Synthetic fixture for source-binding regression; NOT engineering evidence."
    digest = hashlib.sha256(document).hexdigest()
    archive = tmp_path / "ratings"
    (archive / "documents").mkdir(parents=True)
    (archive / "documents" / digest).write_bytes(document)
    monkeypatch.setattr(roof_fitted_joints, "RATING_SCHEDULES", archive)
    application = report["bearing_contact_demands"][support["bearing_id"]]["embedded_contact_application_sha256"]
    envelope.update(schema="scaffold.roof_bearing_contact_envelope/2",
                    geometry_source_sha256=footprint["geometry_source_sha256"], application_sha256=application,
                    action_datum="embedded_plate_top", source_document_sha256=digest)
    check = validate_roof_frame_analysis(plane, context)
    assert check is not None and not check["fitted_joints"]["preliminary_source_complete"]
    assert check["bearing_contact_demands"][support["bearing_id"]]["contact_envelope_check"]["action_datum"] == "embedded_plate_top"
    envelope["geometry_source_sha256"] = "0"*64
    with pytest.raises(ValueError, match="embedded.*geometry"):
        validate_roof_frame_analysis(plane, context)
    envelope["geometry_source_sha256"] = footprint["geometry_source_sha256"]
    envelope["application_sha256"] = "0"*64
    with pytest.raises(ValueError, match="embedded.*geometry"):
        validate_roof_frame_analysis(plane, context)
    envelope["application_sha256"] = application
    support["restraints"]["RX"] = False
    with pytest.raises(ValueError, match="embedded.*geometry"):
        validate_roof_frame_analysis(plane, context)
    support["restraints"]["RX"] = True
    (archive / "documents" / digest).unlink()
    with pytest.raises(ValueError, match="engineering document unavailable"):
        validate_roof_frame_analysis(plane, context)
    support.pop("contact_envelope")
    bad_context = deepcopy(context)
    changed_column, = [c for c in bad_context["columns"] if str(c["id"]) == binding["column_id"]]
    changed_column.update(width_mm=210., depth_mm=40000./210.)
    with pytest.raises(ValueError, match="frozen geometry"):
        validate_roof_bearings(plane, structure, bad_context)
    bad = deepcopy(plane)
    weight_joint, = [j for j in bad["properties"]["frame_analysis"]["joint_self_weight"]["joints"]
                     if j["node_id"] == binding["node_id"]]
    weight_joint["components"].append({
        "id": footprint["plate_id"], "volume_mm3": 562500., "density_kn_m3": 77.,
        "material_basis_ref": "Synthetic double-count negative", "centroid_mm": footprint["centroid_mm"],
    })
    with pytest.raises(ValueError, match="embedded support plate weight"):
        validate_roof_frame_analysis(bad, context)
    # Missing finite link and stale bearing inventory must be rejected,
    # instead of interpreting the embedded head as a direct fixed axis.
    bad = deepcopy(plane)
    bad["properties"]["frame_analysis"]["supports"][0].pop("bearing_link")
    with pytest.raises(ValueError, match="embedded.*finite link"):
        validate_roof_frame_analysis(bad, context)
    bad = deepcopy(plane)
    bad["properties"]["structure_bearings"]["bearings"][0]["assembly_seat"]["embedded_plate_basis_ref"] += " changed"
    with pytest.raises(ValueError, match="frozen geometry"):
        validate_roof_frame_analysis(bad, context)
    assert props["frame_analysis"]["bearing_source_sha256"] == _digest(props["structure_bearings"])
    assert validate_roof_frame_analysis(plane, context) == report
    # Real downloaded drawing verifier must remain fail closed.
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_proposed_anchor_layout_replays_actual_four_heads():
    from copy import deepcopy

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
    from app.services.generators.roof_bearing_model import validate_roof_bearings
    from app.services.generators.roof_structure_model import validate_roof_structure_layout
    from tests.helpers.roof_embedded_anchor_fit import proposed_flush_trial

    trial, selection = proposed_flush_trial()
    assert selection["evaluated_count"] == 6 and not selection["capacity_approval"]
    data = _make_supported_batch_b_input(
        trial, contact_link_trial=True, weld_source=trial["weld_source"],
        relative_deflection_diagnostic=True,
    )
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    context = frame_context(composition)
    structure = validate_roof_structure_layout(plane)
    assert structure is not None
    bearings = validate_roof_bearings(plane, structure, context)
    assert len(bearings) == 4
    report = validate_roof_frame_analysis(plane, context)
    assert report is not None and not report["capacity_approval"]
    assert len(report["nodes"]) == 42 and len(report["members"]) == 77
    assert len(report["bearing_links"]) == 4
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert len(report["fitted_joints"]["unrated_nodes"]) == 42
    assert len(report["fitted_joints"]["unrated_bearings"]) == 4
    assert len(report["fitted_joints"]["unverified_bearing_links"]) == 4
    for bearing in bearings:
        fit = bearing.seat_footprint["embedded_plate"]["anchor_fit"]
        assert fit == selection["checks"][2]
        assert fit["minimum_axis_spacing_mm"] == 50.
        assert fit["minimum_axis_edge_mm"] == 57.
        assert fit["minimum_longitudinal_bar_clearance_mm"] > 2.
        assert report["bearing_links"][bearing.id]["length_mm"] == pytest.approx(100.)
        assert report["bearing_contact_demands"][bearing.id]["seat_footprint"] == bearing.seat_footprint
    assert all(max(map(abs, row["residual_force_kn"]+row["residual_moment_knm"])) < 1.e-6
               for row in report["equilibrium"].values())
    props = plane["properties"]
    props["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(plane, context) == report
    props.pop("frame_analysis_report")
    bad = deepcopy(plane)
    seat = bad["properties"]["structure_bearings"]["bearings"][0]["assembly_seat"]
    seat["anchor_fit"]["stud_grid_mm"] = [90.,90.]
    with pytest.raises(ValueError, match="embedded anchor geometry shortfall"):
        validate_roof_bearings(bad, structure, context)
    bad = deepcopy(plane)
    seat = bad["properties"]["structure_bearings"]["bearings"][0]["assembly_seat"]
    seat["anchor_fit"]["tolerances_mm"]["plate_placement"] += 1.
    with pytest.raises(ValueError, match="embedded anchor geometry shortfall|frozen geometry"):
        validate_roof_bearings(bad, structure, context)
    # Actual delivered CAD must remain fail closed without resistance evidence.
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_concrete_contact_recomputed_from_actual_frame():
    from copy import deepcopy

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
    from tests.helpers.roof_embedded_anchor_fit import proposed_flush_trial
    from tests.helpers.roof_embedded_anchor_fit import proposed_anchor_calculation_basis as trial_basis

    trial, _ = proposed_flush_trial()
    for seat in trial["seats_by_column"].values():
        seat["anchor_calculation"] = trial_basis()
    data = _make_supported_batch_b_input(
        trial, contact_link_trial=True, weld_source=trial["weld_source"],
        relative_deflection_diagnostic=True,
    )
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    context = frame_context(composition)
    report = validate_roof_frame_analysis(plane, context)
    assert report is not None and not report["capacity_approval"]
    assert len(report["nodes"]) == 42 and len(report["members"]) == 77
    assert len(report["bearing_contact_demands"]) == 4
    assert len(report["fitted_joints"]["unrated_bearings"]) == 4
    assert len(report["fitted_joints"]["unrated_nodes"]) == 42
    assert len(report["fitted_joints"]["unverified_bearing_links"]) == 4
    for contact in report["bearing_contact_demands"].values():
        proof = contact["anchor_contact_calculation"]
        assert proof["basis"]["hef_nominal_mm"] == 101.
        assert proof["basis"]["hef_bounds_mm"] == [95.,106.]
        assert proof["status"] == "incomplete"
        assert not proof["preliminary_source_complete"]
        assert not proof["basis"]["edge_formula_geometry_domain"]
        assert set(proof["cases"]) == set(contact["combinations"])
        for case, row in proof["cases"].items():
            base = contact["embedded_plate_bottom_demand"]["combinations"][case]
            assert sum(row["anchor_tensions_kn"])-row["concrete_compression_kn"] == pytest.approx(base["force_kn"][2], abs=1e-8)
            assert max(map(abs,row["equilibrium_residual_scaled"])) <= 1e-6
        assert "contact_envelope_check" not in contact
    plane["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(plane,context) == report
    bad=deepcopy(plane)
    bad["properties"]["frame_analysis_report"]["bearing_contact_demands"][next(iter(report["bearing_contact_demands"]))]["anchor_contact_calculation"]["status"]="within_limits"
    with pytest.raises(ValueError,match="saved analysis differs"):
        validate_roof_frame_analysis(bad,context)
    # A component calculation must not promote a downloaded CAD package.
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_edge_domain_candidate_does_not_waive_contact_shortfall():
    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
    from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial

    trial, _ = proposed_edge_trial(20.)
    data = _make_supported_batch_b_input(
        trial, contact_link_trial=True, weld_source=trial["weld_source"],
        relative_deflection_diagnostic=True,
    )
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    context = frame_context(composition)
    report = validate_roof_frame_analysis(plane, context)
    assert report is not None and not report["capacity_approval"]
    assert len(report["nodes"]) == 42 and len(report["members"]) == 77
    assert len(report["bearing_contact_demands"]) == 4
    assert len(report["fitted_joints"]["unrated_bearings"]) == 4
    assert len(report["fitted_joints"]["unrated_nodes"]) == 42
    assert len(report["fitted_joints"]["unverified_bearing_links"]) == 4
    for row in report["bearing_contact_demands"].values():
        proof = row["anchor_contact_calculation"]
        assert proof["schema"]=="scaffold.roof_embedded_anchor_contact_calculation/2"
        assert proof["basis"]["edge_formula_geometry_domain"]
        assert proof["basis"]["maximum_plate_thickness_geometry"]["plate_mm"] == [150.,150.,21.]
        assert proof["status"] == "incomplete" and not proof["preliminary_source_complete"]
        assert row["embedded_plate_bottom_demand"]["datum_mm"][2]==5680.
        assert set(proof["cases"]) == set(row["combinations"])
        for result in proof["cases"].values():
            assert set(result["edge_failure_checks"]) == {"x-","x+","y-","y+"}
            assert result["known_concrete_interaction"] is not None
            assert max(map(abs,result["equilibrium_residual_scaled"])) <= 1e-6
        assert "contact_envelope_check" not in row
    assert any(
        c["known_concrete_interaction"]["shear_ratio"]>1.
        for row in report["bearing_contact_demands"].values()
        for c in row["anchor_contact_calculation"]["cases"].values()
    )
    plane["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(plane,context) == report
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)


def test_batch_b_shear_flexible_links_replay_actual_interfaces_without_waiving_ratings():
    from copy import deepcopy

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
    from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial

    trial,_=proposed_edge_trial(20.)
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link["schema"]="scaffold.roof_vertical_bearing_link/2"
        link["basis_ref"]="Linear shear-flexible circular shaft; parent interfaces not qualified"
    data=_make_supported_batch_b_input(trial,contact_link_trial=True,
        weld_source=trial["weld_source"],relative_deflection_diagnostic=True)
    composition=data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane,=composition.roof.planes
    context=frame_context(composition)
    report=validate_roof_frame_analysis(plane,context)
    assert report is not None and not report["capacity_approval"]
    assert len(report["nodes"])==42 and len(report["members"])==77
    assert len(report["bearing_links"])==4
    for link in report["bearing_links"].values():
        assert link["length_mm"]==pytest.approx(100.)
        flex=link["end_flexibility"]
        assert flex["diameter_mm"]==50.
        assert flex["area_m2"]==pytest.approx(link["section"]["area_m2"])
        assert flex["inertia_m4"]==pytest.approx(link["section"]["iy_m4"])
        assert flex["shear_coefficient"]==pytest.approx(7.8/8.8)
        assert link["weight_kn"]==pytest.approx(flex["area_m2"]*.1*77.)
        assert set(link["end_flexibility_checks"])==set(link["axis_actions"])
        for row in link["end_flexibility_checks"].values():
            assert max(map(abs,row["residual"]))<1e-10
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert len(report["fitted_joints"]["unrated_nodes"])==42
    assert len(report["fitted_joints"]["unrated_bearings"])==4
    assert len(report["fitted_joints"]["unverified_bearing_links"])==4
    props=plane["properties"]
    props["frame_analysis_report"]=report
    assert validate_roof_frame_analysis(plane,context)==report
    bad=deepcopy(plane)
    next(iter(bad["properties"]["frame_analysis_report"]["bearing_links"].values()))["end_flexibility"]["shear_coefficient"]=1.
    with pytest.raises(ValueError,match="saved analysis differs"):
        validate_roof_frame_analysis(bad,context)
    result=verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"]=="FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)

def test_batch_b_individual_bearing_restraint_sources_replay_without_promoting_hardware():
    from copy import deepcopy

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
    from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial

    trial, _ = proposed_edge_trial(20.)
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link["schema"] = "scaffold.roof_vertical_bearing_link/2"
        link["basis_ref"] = "Ideal trial shaft only; no physical sliding hardware qualification"
    by_column = {}
    for cid, seat in trial["seats_by_column"].items():
        points = seat["plate_top_corners_mm"]
        x = sum(p[0] for p in points)/len(points)
        y = sum(p[1] for p in points)/len(points)
        flags = dict.fromkeys(("DX","DY","DZ","RX","RY","RZ"), False)
        flags["DZ"] = True
        mode = "free"
        if (x,y) == (500.,1500.):
            flags.update(DX=True,DY=True)
            mode = "fixed"
        elif (x,y) == (4500.,1500.):
            flags["DY"] = True
            mode = "guided X"
        by_column[cid] = {
            "basis_ref": "Ideal uplift-retaining "+mode+" bearing trial; not a selected product",
            "restraints": flags,
        }
    assert len(by_column) == 4
    trial["bearing_link_trial"]["restraints_by_column"] = by_column
    trial["bearing_link_trial"]["restraint_basis_ref"] = "Ideal kinematic trial; no friction or product qualification"
    data = _make_supported_batch_b_input(
        trial, contact_link_trial=True, weld_source=trial["weld_source"],
        relative_deflection_diagnostic=True,
    )
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    context = frame_context(composition)
    report = validate_roof_frame_analysis(plane,context)
    assert report is not None and not report["capacity_approval"]
    assert len(report["nodes"]) == 42 and len(report["members"]) == 77
    frame = plane["properties"]["frame_analysis"]
    for support in frame["supports"]:
        bid = support["bearing_id"]
        declaration = by_column[report["bearing_nodes"][bid]["column_id"]]
        assert support["restraint_basis_ref"] == declaration["basis_ref"]
        assert support["restraints"] == declaration["restraints"]
        link = report["bearing_links"][bid]
        assert link["restraint_basis_ref"] == declaration["basis_ref"]
        assert link["restraints_at_contact"] == declaration["restraints"]
        for contact in report["bearing_contact_demands"][bid]["combinations"].values():
            assert max(map(abs,contact["force_kn"][:2])) < 1e-7
    joints = report["fitted_joints"]
    assert len(joints["unrated_nodes"]) == 42
    assert len(joints["unrated_bearings"]) == 4
    assert len(joints["unverified_bearing_links"]) == 4
    assert not joints["preliminary_source_complete"]
    assert max(c["known_concrete_interaction"]["interaction_1_5"]
               for row in report["bearing_contact_demands"].values()
               for c in row["anchor_contact_calculation"]["cases"].values()) < 1.
    plane["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(plane,context) == report
    changed = deepcopy(plane)
    changed["properties"]["frame_analysis"]["supports"][0]["restraint_basis_ref"] += " changed"
    with pytest.raises(ValueError,match="saved analysis differs"):
        validate_roof_frame_analysis(changed,context)
    incomplete = deepcopy(trial)
    incomplete["bearing_link_trial"]["restraints_by_column"].pop(next(iter(by_column)))
    with pytest.raises(ValueError,match="restraints.*match every actual bearing"):
        _make_supported_batch_b_input(incomplete,contact_link_trial=True,weld_source=incomplete["weld_source"])
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)
