"""Unit tests for the One-Way SCAFFOLD -> Lapin 3D BIM Bridge (`services/bim_lapin/`)."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from pathlib import Path

from app.services.bim_lapin import (
    build_lapin_intent_payload,
    build_lapin_package_zip,
    compile_bim_3d_scene,
    render_ifc4_step,
)
from app.services.calculators.civil_v2 import run_civil_v2_pipeline


def test_lapin_3d_ifc4_and_intent_determinism_and_coordinate_parity() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    v2 = run_civil_v2_pipeline(
        spec={"civil": {"parking_slab_mode": "slab_on_ground", "soil_bearing_kpa": 80.0}},
        architecture_geometry=geom,
        water_tank_volume_l=1000.0,
    )
    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"],
        project_name="East V2 Test House",
        project_code="EAST-V2",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": v2["updated_geometry"], "civil_method_version": v2["civil_v2"]["method_version"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )

    # Coordinate parity < 0.1 mm between Civil V2 framing and 3D scene
    assert len(scene["storeys"]) == 2
    assert len(scene["columns"]) == v2["civil_v2"]["framing"]["column_count_total"]
    assert len(scene["beams"]) == v2["civil_v2"]["framing"]["beam_count"]
    assert len(scene["foundations"]) == len(v2["civil_v2"]["foundations"])
    for c_v2, c_3d in zip(v2["updated_geometry"]["ancillary_geometry"]["columns_v2"], scene["columns"], strict=True):
        assert abs(c_v2["x_m"] - c_3d["x_m"]) < 1e-4
        assert abs(c_v2["y_m"] - c_3d["y_m"]) < 1e-4

    # Pure-Python IFC4 STEP determinism & required entities
    ifc_a = render_ifc4_step(scene)
    ifc_b = render_ifc4_step(scene)
    assert ifc_a == ifc_b
    assert ifc_a.startswith("ISO-10303-21;")
    assert "FILE_SCHEMA(('IFC4'));" in ifc_a
    for token in ("IFCPROJECT(", "IFCSITE(", "IFCBUILDING(", "IFCBUILDINGSTOREY(", "IFCWALL(", "IFCSLAB(", "IFCCOLUMN(", "IFCBEAM(", "IFCFOOTING(", "IFCROOF(", "Pset_ScaffoldLineage"):
        assert token in ifc_a

    # Parametric Intent JSON & ZIP bundle
    intent = build_lapin_intent_payload(scene)
    assert intent["schema"] == "scaffold.lapin_intent/1"
    assert intent["direction"] == "one_way_scaffold_to_lapin"
    assert intent["counts"]["columns"] == len(scene["columns"])
    assert intent["counts"]["commands_total"] > 20

    zip_bytes = build_lapin_package_zip(scene)
    assert zip_bytes == build_lapin_package_zip(scene)
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        assert set(zf.namelist()) == {"BIM-MODEL.ifc", "LAPIN-INTENT.json", "README-LAPIN.md"}
        assert zf.read("BIM-MODEL.ifc").decode("utf-8") == ifc_a
        parsed_intent = json.loads(zf.read("LAPIN-INTENT.json").decode("utf-8"))
        assert parsed_intent["intent_sha256"] == intent["intent_sha256"]


def test_lapin_3d_pile_cap_emits_ifcpile_on_soft_soil() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    v2 = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 35.0, "pile_capacity_kn": 200.0}},
        architecture_geometry=geom,
    )
    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"],
        project_name="Bangkok Soft Clay House",
        project_code="BKK-PILE",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": v2["updated_geometry"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    assert len(scene["piles"]) > 0
    ifc = render_ifc4_step(scene)
    assert "IFCPILE(" in ifc
    assert ".PILE_CAP." in ifc


def test_lapin_3d_real_east_snapshot_if_present() -> None:
    snap_path = Path(
        "scratch/acceptance-runs/phase28i-level2-repair-20261202/market-browser-a5c05c7/east_60sqw/design-run-input-snapshot.json"
    )
    is_local_east = snap_path.exists()
    if is_local_east:
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
    else:
        fixture = Path(__file__).parents[2] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
        snap = json.loads(fixture.read_text(encoding="utf-8"))
    v2 = run_civil_v2_pipeline(spec=snap, architecture_geometry=snap["architecture_geometry"], water_tank_volume_l=1000.0)
    scene = compile_bim_3d_scene(
        design_run_id=snap["architecture_geometry"]["design_run_id"],
        project_name="East 60sqw",
        project_code="EAST-60",
        spec_id=snap["architecture_geometry"]["spec_id"],
        input_snapshot={**snap, "architecture_geometry": v2["updated_geometry"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    ifc = render_ifc4_step(scene)
    assert len(scene["walls"]) >= (20 if is_local_east else 4)
    assert len(scene["openings"]) >= (5 if is_local_east else 1)
    assert "IFCOPENINGELEMENT(" in ifc
    assert "IFCRELVOIDSELEMENT(" in ifc
    assert "IFCARBITRARYPROFILEDEFWITHVOIDS(" in ifc or "IFCARBITRARYCLOSEDPROFILEDEF(" in ifc
    if is_local_east:
        assert scene["roof_planes"] and all(face.get("vertices_wcs_m") for face in scene["roof_planes"])
        assert len({round(point[2], 3) for face in scene["roof_planes"] for point in face["vertices_wcs_m"]}) > 1
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    project_guid = next(line.split("'")[1] for line in ifc.splitlines() if "=IFCPROJECT(" in line)
    run_uuid = uuid.UUID(snap["architecture_geometry"]["design_run_id"])
    assert len(project_guid) == 22
    assert int("".join(f"{alphabet.index(digit):06b}" for digit in project_guid), 2) == uuid.uuid5(
        run_uuid, "project"
    ).int
