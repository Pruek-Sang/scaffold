"""Comprehensive 10-Scenario Unit & 3D Invariant Tests for SCAFFOLD -> Lapin 3D BIM Bridge.

Covers all architectural, structural, foundation, roof, stair, Unicode, and legacy edge cases:
  1. Real `east_60sqw` 2-storey gable L-shape house (carport open front, U-turn stair, isolated pads)
  2. Real `north_50sqw` 2-storey gable north-frontage house
  3. Committed CI fixture `phase28i_floor_plate_actual_new_run_20261106.json`
  4. 1-storey bungalow with 4-face Hip Roof (`hip_roof`), 0 stairs, 0 gable walls
  5. 2-storey Bangkok soft-clay house with Pile Caps + Driven (square) & Bored (circular) `IfcPile`
  6. 2-storey tight-lot house with Combined Footing (`foundation_type="combined"`, 2 pedestals -> 1 footing)
  7. 3-storey house with stacked F1->F2 & F2->F3 stairs, multi-floor slab void cuts, and Mono-Pitch roof
  8. Flat-roof modern house + Thai Unicode project/room names (`\\X2\\...\\X0\\` ISO-10303-21 check)
  9. Stress test: 45-deg angled walls, overlapping multi-height/thickness walls, duplicate/clamped/orphan openings
 10. Legacy V1 snapshot fallback (no `columns_v2`/`beams_v2`/`solved_geometry`/`stair_geometry`, `offset_along_wall_m`)
"""

from __future__ import annotations

import copy
import io
import json
import re
import uuid
import zipfile
from pathlib import Path
from typing import Any

import pytest

from app.services.bim_lapin import (
    build_lapin_intent_payload,
    build_lapin_package_zip,
    compile_bim_3d_scene,
    render_ifc4_step,
)
from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.roof_geometry import solve_rectangular_roof
from tests.unit.bim_lapin.ifc4_geometry_auditor import (
    audit_scene_3d_invariants,
    decode_step_unicode,
    parse_ifc4_step,
)


def _load_committed_fixture() -> dict[str, Any]:
    fixture = Path(__file__).parents[2] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_same_label_roof_planes_have_distinct_assemblies_on_their_source_storeys() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geometry = _synthetic_two_storey_house()
    scene = compile_bim_3d_scene(
        design_run_id=geometry["design_run_id"], project_name="Roof test",
        project_code="ROOF", spec_id=geometry["spec_id"],
        input_snapshot={"architecture_geometry": geometry},
    )
    primary = scene["roof_planes"][0]
    scene["roof_planes"] = [
        {**primary, "id": "primary:F1", "plane_id": "primary", "plane_label": "R1",
         "floor_id": scene["storeys"][1]["id"], "roof_family": "hip"},
        {**primary, "id": "carport:F1", "plane_id": "carport", "plane_label": "R1",
         "floor_id": scene["storeys"][0]["id"], "roof_family": "mono_pitch"},
    ]

    entities = parse_ifc4_step(render_ifc4_step(scene))
    parents = {ident: args for ident, (kind, args) in entities.items() if kind == "IFCROOF"}
    plates = {ident for ident, (kind, _) in entities.items() if kind == "IFCPLATE"}
    assert len(parents) == len(plates) == 2
    assert len({args.split(",", 1)[0] for args in parents.values()}) == 2
    aggregates = [args for kind, args in entities.values() if kind == "IFCRELAGGREGATES"
                  and any(args.endswith(f",#{parent},(#{plate})") for parent in parents for plate in plates)]
    assert len(aggregates) == 2
    assert len({args.split(",", 1)[0] for args in aggregates}) == 2
    placements = {}
    for kind, args in entities.values():
        if kind == "IFCRELCONTAINEDINSPATIALSTRUCTURE":
            children, storey = args.rsplit(",", 1)
            for ref in re.findall(r"#(\d+)", children.split("(", 1)[1]):
                if int(ref) in parents:
                    placements[int(ref)] = storey
    assert set(placements) == set(parents)
    assert len(set(placements.values())) == 2


def test_lapin_ceiling_finish_geometry_uses_room_surfaces_on_both_storeys() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    chosen = [geom["rooms"][0], geom["rooms"][-1]]
    declared = [
        {
            "schema": "scaffold.ceiling_finish/1",
            "finish_id": str(uuid.uuid5(uuid.UUID(room["id"]), "ceiling")),
            "room_id": room["id"],
            "floor_id": room["floor_id"],
            "height_above_floor_mm": 2450,
            "material_ref": "ceiling_finish_test_type",
            "source_status": "preliminary",
            "source_ref": {"source_id": geom["spec_id"], "source_path": f"architecture.ceiling_finishes[{index}]"},
            "pattern": {"kind": "plain"},
            "voids_mm": [[[2500, 3500], [3000, 3500], [3000, 4000], [2500, 4000]]] if index == 0 else [],
        }
        for index, room in enumerate(chosen)
    ]
    # The board of a recorded system is modelled at its own thickness. A replaced material keeps the drawing value.
    register = [{"finish_id": row["finish_id"], "catalog_code": code, "catalog_source": {"board_thickness_mm": 12}}
                for row, code in zip(declared, ("ceiling_finish_test_type", "replaced"), strict=True)]
    snapshot = {"architecture_geometry": geom, "architecture": {"ceiling_finishes": declared},
                "preliminary_ceiling_parameter_register": register}
    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"], project_name="House", project_code="HOUSE",
        spec_id=geom["spec_id"], input_snapshot=snapshot,
    )
    assert [row["floor_number"] for row in scene["ceilings"]] == [1, 2]
    assert [row["area_m2"] for row in scene["ceilings"]] == pytest.approx([
        chosen[0]["area_sqm"] - 0.25, chosen[1]["area_sqm"],
    ])
    assert [row["thickness_m"] for row in scene["ceilings"]] == [0.012, 0.02]
    for row, storey, source in zip(scene["ceilings"], scene["storeys"], declared, strict=True):
        assert row["z_top_m"] - row["thickness_m"] == pytest.approx(storey["elevation_m"] + 2.45)
        assert row["id"] == source["finish_id"]
    intent = build_lapin_intent_payload(scene)
    assert [cmd["params"]["room_id"] for cmd in intent["commands"] if cmd["op"] == "create_ceiling"] == [
        room["id"] for room in chosen
    ]
    ifc = render_ifc4_step(scene)
    assert ifc.count("IFCCOVERING(") == 2
    assert ifc.count("'SCAFFOLD_CeilingFinish'") == 2
    assert all(room["id"] in ifc for room in chosen)
    assert all("ceiling_finish" not in room for room in geom["rooms"])
    # A beam cuts a ceiling into numbered parts. A light keeps its board when a later library numbers them differently.
    board, upper = scene["ceilings"][1], scene["storeys"][1]
    (x0, y0), (x1, y1) = (min(map(tuple, board["exterior_m"])), max(map(tuple, board["exterior_m"])))
    middle = (x0 + x1) / 2
    halves = [{**board, "id": key, "finish_id": board["id"], "part": "main",
               "exterior_m": [[a, y0], [c, y0], [c, y1], [a, y1]]}
              for key, a, c in ((board["id"], x0, middle), (f"{board['id']}:1", middle, x1))]
    light = {"id": "L-1", "label": "L-1", "type": "light", "mounting": "ceiling", "circuit_id": "C-01",
             "floor_id": board["floor_id"], "room_id": board["room_id"], "source_status": "derived_preliminary",
             "x_m": (middle + x1) / 2, "y_m": (y0 + y1) / 2, "mounting_height_m": 2.45}
    source = {"basis": "scaffold.light_coordination/1", "category": "ceilings", "floor_id": board["floor_id"],
              "floor_z_m": upper["elevation_m"], "finish_id": board["id"], "element_id": board["id"]}

    def with_light(ref=(), **changed):
        return render_ifc4_step({**scene, "ceilings": [scene["ceilings"][0], *halves], "electrical_devices": [
            {**light, "mounting_height_source": {**source, **dict(ref)}, **changed}]})

    assert f"'LightHostId',$,IFCTEXT('{board['id']}:1')" in with_light()
    assert f"'LightHostId',$,IFCTEXT('{board['id']}')" in with_light(x_m=(x0 + middle) / 2)
    for ref, changed in (({}, {"mounting_height_m": 2.4}), ({}, {"x_m": x1 + 1}), ({"element_id": "other"}, {})):
        with pytest.raises(ValueError, match="Light finish mismatch"):
            with_light(ref, **changed)


# ── Preserved Original Baseline Contracts ─────────────────────────────────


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

    # Strict 1:1 coordinate parity < 0.1 mm between Civil V2 framing and 3D scene
    assert len(scene["storeys"]) == 2
    assert len(scene["columns"]) == v2["civil_v2"]["framing"]["column_count_total"]
    assert len(scene["beams"]) == v2["civil_v2"]["framing"]["beam_count"]
    assert len(scene["foundations"]) == len(v2["civil_v2"]["foundations"])
    assert len(scene["pedestals"]) == len(scene["foundations"])
    assert len(scene["roof_tie_beams"]) > 0
    assert len(scene["ceilings"]) > 0
    assert len(scene["spaces"]) == len(geom["rooms"])
    assert scene["site_pad"] is not None

    for c_v2, c_3d in zip(v2["updated_geometry"]["ancillary_geometry"]["columns_v2"], scene["columns"], strict=True):
        assert abs(c_v2["x_m"] - c_3d["x_m"]) < 1e-4
        assert abs(c_v2["y_m"] - c_3d["y_m"]) < 1e-4

    # Pure-Python IFC4 STEP determinism & required entities
    ifc_a = render_ifc4_step(scene)
    ifc_b = render_ifc4_step(scene)
    assert ifc_a == ifc_b
    for token in (
        "IFCPROJECT(",
        "IFCSITE(",
        "IFCBUILDING(",
        "IFCBUILDINGSTOREY(",
        "IFCGRID(",
        "IFCWALL(",
        "IFCSLAB(",
        "IFCCOLUMN(",
        "IFCBEAM(",
        "IFCFOOTING(",
        "IFCROOF(",
        "IFCCOVERING(",
        "IFCSPACE(",
        "IFCFURNISHINGELEMENT(",
        "IFCSURFACESTYLE(",
        "Pset_ScaffoldLineage",
    ):
        assert token in ifc_a
    assert len(scene["furniture"]) > 0
    assert all(item["room_id"] for item in scene["furniture"])
    audit_scene_3d_invariants(scene, ifc_a)

    entities = parse_ifc4_step(ifc_a)
    takeoff = v2["civil_v2"]["rebar_takeoff"]["summary"]
    (building,) = [ident for ident, (kind, _) in entities.items() if kind == "IFCBUILDING"]
    (takeoff_set, takeoff_args), = [
        (ident, args) for ident, (kind, args) in entities.items()
        if kind == "IFCELEMENTQUANTITY" and "'SCAFFOLD_CivilV2Takeoff'" in args
    ]
    relations = {tuple(args.rsplit(",", 2)[-2:])
                 for kind, args in entities.values() if kind == "IFCRELDEFINESBYPROPERTIES"}
    assert (f"(#{building})", f"#{takeoff_set}") in relations
    quantity_refs = re.search(r"\(#[0-9]+,#[0-9]+,#[0-9]+\)$", takeoff_args)
    assert quantity_refs
    volume, weight, formwork = [entities[int(ref)] for ref in re.findall(r"#(\d+)", quantity_refs[0])]
    assert volume[0] == "IFCQUANTITYVOLUME" and f",{takeoff['total_net_concrete_m3']:.4f},$" in volume[1]
    assert weight[0] == "IFCQUANTITYWEIGHT" and f",{takeoff['total_rebar_kg']:.2f},$" in weight[1]
    assert formwork[0] == "IFCQUANTITYAREA" and f",{takeoff['total_formwork_m2']:.4f},$" in formwork[1]

    for pad in v2["civil_v2"]["foundations"]:
        code = pad["footing_code"]
        (footing,) = [
            ident for ident, (kind, args) in entities.items()
            if kind == "IFCFOOTING" and f",'{code}'," in args
        ]
        (attached_set,) = [int(right[1:]) for left, right in relations if left == f"(#{footing})"]
        kind, args = entities[attached_set]
        assert kind == "IFCPROPERTYSET" and "'SCAFFOLD_FoundationActions'" in args
        (service, factored) = [entities[int(ref)] for ref in re.findall(r"#(\d+)", args)[-2:]]
        assert service[0] == factored[0] == "IFCPROPERTYSINGLEVALUE"
        assert f"'GravityServiceForce',$,IFCFORCEMEASURE({pad['service_p_kn']:.3f})" in service[1]
        assert f"'GravityFactoredForce',$,IFCFORCEMEASURE({pad['factored_pu_kn']:.3f})" in factored[1]

    # Parametric Intent JSON & ZIP bundle
    intent = build_lapin_intent_payload(scene)
    assert intent["schema"] == "scaffold.lapin_intent/1"
    assert intent["direction"] == "one_way_scaffold_to_lapin"
    assert intent["counts"]["columns"] == len(scene["columns"])
    assert intent["counts"]["pedestals"] == len(scene["pedestals"])
    assert intent["counts"]["commands_total"] > 20

    from datetime import datetime, timedelta, timezone

    source_time = datetime(2026, 12, 23, 1, 53, 34, tzinfo=timezone(timedelta(hours=7)))
    frozen = render_ifc4_step(scene, source_time=source_time)
    assert "'2026-12-22T18:53:34+00:00'" in frozen
    assert f".NOCHANGE.,$,$,$,{int(source_time.timestamp())})" in frozen
    assert frozen == render_ifc4_step(scene, source_time=datetime(2026, 12, 22, 18, 53, 34))
    assert frozen != render_ifc4_step(scene, source_time=source_time + timedelta(seconds=1))
    with zipfile.ZipFile(io.BytesIO(build_lapin_package_zip(scene, source_time=source_time))) as timed:
        assert timed.read("BIM-MODEL.ifc") == frozen.encode()
        assert all(member.date_time == (2026, 12, 22, 18, 53, 34) for member in timed.infolist())

    zip_bytes = build_lapin_package_zip(scene)
    assert zip_bytes == build_lapin_package_zip(scene)
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        assert set(zf.namelist()) == {"BIM-MODEL.ifc", "LAPIN-INTENT.json", "README-LAPIN.md"}
        assert zf.read("BIM-MODEL.ifc").decode("utf-8") == ifc_a
        parsed_intent = json.loads(zf.read("LAPIN-INTENT.json").decode("utf-8"))
        assert parsed_intent["intent_sha256"] == intent["intent_sha256"]

    mismatched = copy.deepcopy(v2["updated_geometry"])
    mismatched["ancillary_geometry"]["foundations_v2"][0]["service_p_kn"] += 1
    with pytest.raises(ValueError, match="inconsistent service_p_kn"):
        compile_bim_3d_scene(
            design_run_id=geom["design_run_id"],
            project_name="East V2 Test House",
            project_code="EAST-V2",
            spec_id=geom["spec_id"],
            input_snapshot={"architecture_geometry": mismatched},
            civil_calc={"civil_v2": v2["civil_v2"]},
        )


def test_lapin_3d_pile_cap_emits_ifcpile_on_soft_soil() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    v2 = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 35.0, "pile_capacity_kn": 200.0}},
        architecture_geometry=geom,
    )
    # Mark half of pile caps as bored circular piles to verify both driven & bored shapes
    fnds_v2 = v2["updated_geometry"]["ancillary_geometry"]["foundations_v2"]
    fnds_v2[0]["pile_length_m"] = 8.75
    for idx, fnd in enumerate(fnds_v2):
        if idx % 2 == 0:
            fnd["pile_type"] = "bored_circular"
    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"],
        project_name="Bangkok Soft Clay House",
        project_code="BKK-PILE",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": v2["updated_geometry"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    assert len(scene["piles"]) > 0
    assert any(p["shape"] == "circular" for p in scene["piles"])
    assert any(p["shape"] == "square" for p in scene["piles"])
    sourced = [p for p in scene["piles"] if p["cap_code"] == fnds_v2[0]["footing_code"]]
    assert sourced and all(p["length_m"] == 8.75 and not p.get("length_requires_geotechnical_input") for p in sourced)
    assert any(p["length_m"] == 6 and p.get("length_requires_geotechnical_input") for p in scene["piles"])
    ifc = render_ifc4_step(scene)
    assert "IFCPILE(" in ifc
    assert "IFCCIRCLEPROFILEDEF(" in ifc
    assert ".PILE_CAP." in ifc
    assert ".BORED." in ifc
    assert ".DRIVEN." in ifc
    assert "Illustrative pile length" in ifc
    driven = [p for p in scene["piles"] if p["shape"] == "square"]
    assert all(p["assumed_pile_type"] == "I-22" for p in driven)
    assert not any("assumed_pile_type" in p for p in scene["piles"] if p["shape"] == "circular")
    entities = parse_ifc4_step(ifc)
    attached = {}
    for kind, args in entities.values():
        if kind != "IFCRELDEFINESBYPROPERTIES":
            continue
        element, pset = map(int, re.findall(r"#(\d+)", args)[-2:])
        if entities[element][0] != "IFCPILE":
            continue
        assert "SCAFFOLD_PileEnvelope" in entities[pset][1]
        match = re.search(r"'(pile-[^']+)'", entities[element][1])
        assert match is not None, entities[element]
        name = match[1]
        assert name not in attached
        attached[name] = {
            entities[int(ref)][1] for ref in re.findall(r"#(\d+)", entities[pset][1])[1:]
        }
    assert set(attached) == {p["id"] for p in driven}
    assert all(props == {
        "'PileType',$,IFCLABEL('I-22'),$",
        "'TypeStatus',$,IFCLABEL('ASSUMED'),$",
        "'GeometryRole',$,IFCLABEL('ENVELOPE_ONLY'),$",
        "'SectionStatus',$,IFCLABEL('HOLD'),$",
        "'EnvelopeWidth',$,IFCLENGTHMEASURE(0.220000),$",
        "'EnvelopeDepth',$,IFCLENGTHMEASURE(0.220000),$",
    } for props in attached.values())
    assert render_ifc4_step(scene) == ifc
    audit_scene_3d_invariants(scene, ifc)

    # Neither an unregistered size nor the legacy geometry fallback defines a pile type.
    for row in v2["civil_v2"]["foundations"]:
        row["pile_diameter_mm"] = 250
    for idx, row in enumerate(fnds_v2):
        if idx % 2:
            row["pile_diameter_mm"] = 250
    fnds_v2[1].pop("pile_diameter_mm")
    unknown = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"], project_name="Unknown pile section", project_code="BKK-PILE",
        spec_id=geom["spec_id"], input_snapshot={"architecture_geometry": v2["updated_geometry"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    unknown_ifc = render_ifc4_step(unknown)
    assert "'PileType',$,IFCLABEL('I-22')" not in unknown_ifc
    assert unknown_ifc.count("'TypeStatus',$,IFCLABEL('UNCONFIRMED')") == len(driven)
    assert unknown_ifc.count("'SectionStatus',$,IFCLABEL('HOLD')") == len(driven)


def test_lapin_3d_real_east_snapshot_if_present() -> None:
    repo_root = Path(__file__).parents[5]
    snap_path = repo_root / "scratch/acceptance-runs/phase28i-level2-repair-20261202/market-browser-a5c05c7/east_60sqw/design-run-input-snapshot.json"
    is_local_east = snap_path.exists()
    snap = json.loads(snap_path.read_text(encoding="utf-8")) if is_local_east else _load_committed_fixture()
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
    stats = audit_scene_3d_invariants(scene, ifc)
    assert len(scene["walls"]) >= (20 if is_local_east else 4)
    assert len(scene["openings"]) >= (5 if is_local_east else 1)
    assert "IFCOPENINGELEMENT(" in ifc
    assert "IFCRELVOIDSELEMENT(" in ifc
    if is_local_east:
        # Overlapping interior walls deduplicated cleanly (< raw 44)
        assert len(scene["walls"]) < len(snap["architecture_geometry"]["walls"])
        # Open passages (vehicle_open_front + stair_passage) must NOT become solid doors
        open_passages = [o for o in scene["openings"] if o["opening_type"] == "opening"]
        assert len(open_passages) >= 3
        # Full gable + overhang-eave knee closure, king posts, zero floating pedestals, 3D stair flights & landing
        assert stats["gable_walls"] >= 2
        assert stats["king_posts"] >= 4
        assert stats["pedestals"] == len(v2["civil_v2"]["foundations"]) >= 6
        assert stats["stairs"] == 1
        assert "IFCSTAIR(" in ifc
        assert "IFCSTAIRFLIGHT(" in ifc
        assert ".LANDING." in ifc
        assert "IFCRAILING(" in ifc
        assert scene["roof_planes"] and all(face.get("vertices_wcs_m") for face in scene["roof_planes"])
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    project_guid = next(line.split("'")[1] for line in ifc.splitlines() if "=IFCPROJECT(" in line)
    run_uuid = uuid.UUID(snap["architecture_geometry"]["design_run_id"])
    assert len(project_guid) == 22
    assert int("".join(f"{alphabet.index(digit):06b}" for digit in project_guid), 2) == uuid.uuid5(
        run_uuid, "project"
    ).int


# ── Expanded 10-Scenario Comprehensive Edge-Case Matrix ───────────────────


def test_scenario_02_real_north_50sqw_and_scenario_03_committed_fixture() -> None:
    # Scenario 03: Committed CI fixture (always present in CI & local)
    ci_snap = _load_committed_fixture()
    v2_ci = run_civil_v2_pipeline(spec=ci_snap, architecture_geometry=ci_snap["architecture_geometry"])
    sc_ci = compile_bim_3d_scene(
        design_run_id=ci_snap["architecture_geometry"]["design_run_id"],
        project_name="CI Committed Fixture",
        project_code="CI-FIX",
        spec_id=ci_snap["architecture_geometry"]["spec_id"],
        input_snapshot={**ci_snap, "architecture_geometry": v2_ci["updated_geometry"]},
        civil_calc={"civil_v2": v2_ci["civil_v2"]},
    )
    audit_scene_3d_invariants(sc_ci, render_ifc4_step(sc_ci))

    # Scenario 02: Real north_50sqw (uses local snapshot when available, else rotated fixture)
    repo_root = Path(__file__).parents[5]
    north_path = repo_root / "scratch/acceptance-runs/phase28i-level2-repair-20261202/market-browser-a5c05c7/north_50sqw/design-run-input-snapshot.json"
    north_snap = json.loads(north_path.read_text(encoding="utf-8")) if north_path.exists() else copy.deepcopy(ci_snap)
    v2_n = run_civil_v2_pipeline(spec=north_snap, architecture_geometry=north_snap["architecture_geometry"])
    sc_n = compile_bim_3d_scene(
        design_run_id=north_snap["architecture_geometry"]["design_run_id"],
        project_name="North 50sqw",
        project_code="NORTH-50",
        spec_id=north_snap["architecture_geometry"]["spec_id"],
        input_snapshot={**north_snap, "architecture_geometry": v2_n["updated_geometry"]},
        civil_calc={"civil_v2": v2_n["civil_v2"]},
    )
    ifc_n = render_ifc4_step(sc_n)
    audit_scene_3d_invariants(sc_n, ifc_n)


def test_scenario_04_one_storey_hip_roof_bungalow() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    f1_id = geom["floors"][0]["id"]
    geom["floors"] = [geom["floors"][0]]
    geom["rooms"] = [r for r in geom["rooms"] if r["floor_id"] == f1_id]
    geom["boundaries"] = [b for b in geom["boundaries"] if b["floor_id"] == f1_id]
    geom["walls"] = [w for w in geom["walls"] if w["floor_id"] == f1_id]

    hip_solved = solve_rectangular_roof(
        footprint_mm=[(2000.0, 3000.0), (9700.0, 3000.0), (9700.0, 17500.0), (2000.0, 17500.0)],
        roof_type="hip_roof",
        slope_deg=25.0,
        eave_elevation_mm=2850.0,
        overhang_mm=600.0,
    )
    geom.setdefault("ancillary_geometry", {})["roof_planes"] = [
        {"id": "hip-r1", "slope_deg": 25.0, "eave_elevation_m": 2.85, "properties": {"solved_geometry": hip_solved}}
    ]

    v2 = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 90.0}}, architecture_geometry=geom)
    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"],
        project_name="One Storey Hip Bungalow",
        project_code="HIP-1F",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": v2["updated_geometry"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    ifc = render_ifc4_step(scene)
    stats = audit_scene_3d_invariants(scene, ifc)
    assert len(scene["storeys"]) == 1
    assert len(scene["roof_planes"]) == 4  # 4 hip faces
    assert stats["gable_walls"] == 0  # Hip roof has zero gable triangles
    assert len(scene["roof_ridges"]) == 5  # 1 ridge + 4 hip rafters
    assert stats["stairs"] == 0
    assert ".HIP_ROOF." in ifc


def test_scenario_06_tight_lot_combined_footing_two_columns_one_footing() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    v2 = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 80.0}}, architecture_geometry=geom)
    upd = copy.deepcopy(v2["updated_geometry"])
    # Merge first two adjacent footings along Grid A into one combined footing
    fnds = upd["ancillary_geometry"]["foundations_v2"]
    f0, f1 = fnds[0], fnds[1]
    cx = (f0["center_x_m"] + f1["center_x_m"]) / 2.0
    cy = (f0["center_y_m"] + f1["center_y_m"]) / 2.0
    combined = {
        **f0,
        "id": "fnd-comb-1",
        "footing_code": "CF1",
        "foundation_type": "combined",
        "center_x_m": cx,
        "center_y_m": cy,
        "width_m": abs(f1["center_x_m"] - f0["center_x_m"]) + 1.4,
        "length_m": abs(f1["center_y_m"] - f0["center_y_m"]) + 1.4,
        "depth_m": 0.45,
    }
    upd["ancillary_geometry"]["foundations_v2"] = [combined] + fnds[2:]

    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"],
        project_name="Tight Lot Combined Footing",
        project_code="COMB-FND",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": upd},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    ifc = render_ifc4_step(scene)
    audit_scene_3d_invariants(scene, ifc)
    cf1_peds = [p for p in scene["pedestals"] if p["footing_code"] == "CF1"]
    assert len(cf1_peds) >= 2  # Both columns share combined footing CF1 cleanly


def test_calculated_combined_footings_keep_both_pedestals_seated_in_ifc() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _combined_footing_scenario

    rectangular_axes = set()
    square_axes = set()
    for axis, roof in (("X", None), ("Y", None), ("X", 1250.0)):
        geom, result = _combined_footing_scenario(axis)
        if roof is not None:
            # Retain a rectangular X benchmark alongside the equal-sided case.
            result = run_civil_v2_pipeline(
                spec={"civil": {"soil_bearing_kpa": 60.0, "foundation_mode": "combined"}},
                architecture_geometry=geom, roof_total_dead_kn=roof,
            )
        scene = compile_bim_3d_scene(
            design_run_id=geom["design_run_id"],
            project_name=f"Combined Footing {axis}",
            project_code=f"CF-{axis}",
            spec_id=geom["spec_id"],
            input_snapshot={"architecture_geometry": result["updated_geometry"]},
            civil_calc={"civil_v2": result["civil_v2"]},
        )
        ifc = render_ifc4_step(scene)
        audit_scene_3d_invariants(scene, ifc)
        combined = [footing for footing in scene["foundations"] if footing["foundation_type"] == "combined"]
        assert combined
        designs = {row["footing_code"]: row for row in result["civil_v2"]["foundations"]
                   if row["foundation_type"] == "combined"}
        assert {row["code"] for row in combined} == designs.keys()
        for footing in combined:
            source = designs[footing["code"]]
            assert footing["long_axis"] == source["long_axis"] == axis
            assert footing["column_coords_m"] == source["column_coords_m"]
            (x1, y1), (x2, y2) = footing["column_coords_m"]
            expected = (source["column_spacing_m"], 0) if axis == "X" else (0, source["column_spacing_m"])
            assert (x2 - x1, y2 - y1) == pytest.approx(expected, abs=5e-5)
            dims = (source["design_length_m"], source["design_width_m"])
            assert (footing["width_m"], footing["length_m"]) == (dims if axis == "X" else dims[::-1])
            if dims[0] == dims[1]:
                square_axes.add(axis)
            else:
                rectangular_axes.add(axis)
                assert (footing["width_m"] > footing["length_m"]) == (axis == "X")
            peds = [row for row in scene["pedestals"] if row["footing_code"] == footing["code"]]
            assert {(row["x_m"], row["y_m"]) for row in peds} == {
                tuple(coords) for coords in footing["column_coords_m"]
            }
            assert len(peds) == 2 and all(row["z_bottom_m"] == footing["top_z_m"] for row in peds)
        bad = copy.deepcopy(result["updated_geometry"])
        pad = next(row for row in bad["ancillary_geometry"]["foundations_v2"]
                   if row["foundation_type"] == "combined")
        pad["long_axis"] = "Y" if axis == "X" else "X"
        with pytest.raises(ValueError, match="Combined footing axis"):
            compile_bim_3d_scene(
                design_run_id=geom["design_run_id"], project_name="Wrong axis", project_code="CF",
                spec_id=geom["spec_id"], input_snapshot={"architecture_geometry": bad},
                civil_calc={"civil_v2": result["civil_v2"]},
            )
    assert rectangular_axes == {"X", "Y"}
    assert "X" in square_axes


def test_scenario_07_three_storey_mono_pitch_and_stacked_stairs() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    f1_id, f2_id = geom["floors"][0]["id"], geom["floors"][1]["id"]
    f3_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-f3"))
    geom["floors"].append(
        {"id": f3_id, "floor_number": 3, "name": "Floor 3", "level_z_m": 6.0, "slab_thickness_m": 0.15}
    )
    # Clone Floor 2 rooms/walls/boundaries onto Floor 3
    for rm in [r for r in geom["rooms"] if r["floor_id"] == f2_id]:
        new_rid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"f3-rm:{rm['id']}"))
        geom["rooms"].append({**rm, "id": new_rid, "floor_id": f3_id, "room_code": f"F3-{rm['room_code']}"})
        for b in [x for x in geom["boundaries"] if x["room_id"] == rm["id"]]:
            geom["boundaries"].append({**b, "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"f3-b:{b['id']}")), "room_id": new_rid, "floor_id": f3_id})
    for w in [x for x in geom["walls"] if x["floor_id"] == f2_id]:
        geom["walls"].append({**w, "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"f3-w:{w['id']}")), "floor_id": f3_id})

    # Add stacked stairs F1->F2 and F2->F3 inside the slab so upper-slab void subtraction is tested on BOTH F2 & F3
    mono_solved = solve_rectangular_roof(
        footprint_mm=[(2000.0, 3000.0), (9700.0, 3000.0), (9700.0, 17500.0), (2000.0, 17500.0)],
        roof_type="mono_pitch",
        slope_deg=12.0,
        eave_elevation_mm=8800.0,
        overhang_mm=500.0,
        slope_direction_deg=0.0,
    )
    geom["ancillary_geometry"] = {
        "stair_shafts": [
            {"id": "st-f1-f2", "floor_id": f1_id, "x_m": 4.5, "y_m": 8.6, "width_m": 1.6, "length_m": 3.4},
            {"id": "st-f2-f3", "floor_id": f2_id, "x_m": 4.5, "y_m": 8.6, "width_m": 1.6, "length_m": 3.4},
        ],
        "roof_planes": [
            {"id": "mono-r1", "slope_deg": 12.0, "eave_elevation_m": 8.8, "properties": {"solved_geometry": mono_solved}}
        ],
    }

    v2 = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 100.0}}, architecture_geometry=geom)
    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"],
        project_name="Three Storey Mono-Pitch Villa",
        project_code="MONO-3F",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": v2["updated_geometry"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    ifc = render_ifc4_step(scene)
    stats = audit_scene_3d_invariants(scene, ifc)
    assert len(scene["storeys"]) == 3
    assert stats["stairs"] == 2
    assert stats["gable_walls"] == 3  # 2 sloped side triangles + 1 high-side rectangle
    assert stats["king_posts"] > 0
    # Verify Floor 2 & Floor 3 slabs both received stairwell void holes!
    f2_slabs = [s for s in scene["slabs"] if s["floor_number"] == 2]
    f3_slabs = [s for s in scene["slabs"] if s["floor_number"] == 3]
    assert any(len(s["holes_m"]) >= 1 for s in f2_slabs)
    assert any(len(s["holes_m"]) >= 1 for s in f3_slabs)
    assert ".SHED_ROOF." in ifc


def test_scenario_08_flat_roof_modern_and_thai_unicode_step() -> None:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    geom["rooms"][0]["name"] = "โรงจอดรถหน้าบ้าน"
    geom["rooms"][1]["name"] = "ห้องนั่งเล่น"
    geom["floors"][0]["name"] = "ชั้น 1"
    geom["floors"][1]["name"] = "ชั้น 2"

    v2 = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 80.0}}, architecture_geometry=geom)
    scene = compile_bim_3d_scene(
        design_run_id=geom["design_run_id"],
        project_name="บ้านพักอาศัย 2 ชั้น ลาดพร้าว",
        project_code="TH-FLAT-08",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": v2["updated_geometry"]},
        civil_calc={"civil_v2": v2["civil_v2"]},
    )
    ifc = render_ifc4_step(scene)
    audit_scene_3d_invariants(scene, ifc)
    assert ".FLAT_ROOF." in ifc
    assert "\\X2\\" in ifc
    assert "????" not in ifc
    decoded = decode_step_unicode(ifc)
    assert "บ้านพักอาศัย 2 ชั้น ลาดพร้าว" in decoded
    assert "ห้องนั่งเล่น" in decoded
    assert "ชั้น 1" in decoded


def test_scenario_09_stress_diagonal_45deg_multi_height_and_opening_edge_cases() -> None:
    run_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "stress-run-09"))
    f1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "stress-f1"))
    geom: dict[str, Any] = {
        "project_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "stress-proj")),
        "spec_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "stress-spec")),
        "design_run_id": run_id,
        "floors": [{"id": f1_id, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.0, "slab_thickness_m": 0.15}],
        "rooms": [],
        "boundaries": [],
        "walls": [
            # Two partially overlapping horizontal walls with different heights (2.80 vs 2.85) & thicknesses (0.10 vs 0.15)
            {"id": "w-h1", "floor_id": f1_id, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 6.0, "end_y_m": 0.0, "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True},
            {"id": "w-h2", "floor_id": f1_id, "start_x_m": 4.0, "start_y_m": 0.0, "end_x_m": 2.0, "end_y_m": 0.0, "thickness_m": 0.10, "height_m": 2.80, "is_exterior": False},
            # Perpendicular T-junction interior wall
            {"id": "w-v1", "floor_id": f1_id, "start_x_m": 3.0, "start_y_m": 0.0, "end_x_m": 3.0, "end_y_m": 4.0, "thickness_m": 0.10, "height_m": 2.80, "is_exterior": False},
            # Two overlapping 45-degree diagonal bay walls
            {"id": "w-d1", "floor_id": f1_id, "start_x_m": 6.0, "start_y_m": 0.0, "end_x_m": 9.0, "end_y_m": 3.0, "thickness_m": 0.15, "height_m": 2.80, "is_exterior": True},
            {"id": "w-d2", "floor_id": f1_id, "start_x_m": 8.0, "start_y_m": 2.0, "end_x_m": 7.0, "end_y_m": 1.0, "thickness_m": 0.15, "height_m": 2.80, "is_exterior": False},
            # Zero-length degenerate wall (must be ignored safely)
            {"id": "w-zero", "floor_id": f1_id, "start_x_m": 1.0, "start_y_m": 1.0, "end_x_m": 1.0, "end_y_m": 1.0, "thickness_m": 0.15, "height_m": 2.80},
        ],
        "openings": [
            # Duplicate mirrored door on both overlapping segments w-h1 and w-h2 (must deduplicate to 1!)
            {"id": "op-d1", "wall_segment_id": "w-h1", "floor_id": f1_id, "opening_type": "door", "opening_subtype": "single_swing", "swing_side": "right", "width_m": 0.9, "height_m": 2.0, "sill_height_m": 0.0, "position_along_wall_m": 2.55},
            {"id": "op-d2-dup", "wall_segment_id": "w-h2", "floor_id": f1_id, "opening_type": "door", "opening_subtype": "single_swing", "swing_side": "left", "width_m": 0.9, "height_m": 2.0, "sill_height_m": 0.0, "position_along_wall_m": 0.55},
            # Tall opening clamped below wall top + open garage front (MUST stay void-only!)
            {"id": "op-garage", "wall_segment_id": "w-h1", "floor_id": f1_id, "opening_type": "opening", "opening_subtype": "vehicle_open_front", "width_m": 2.0, "height_m": 2.95, "sill_height_m": 0.0, "position_along_wall_m": 0.0},
            # Window on 45-degree diagonal wall
            {"id": "op-diag-w", "wall_segment_id": "w-d1", "floor_id": f1_id, "opening_type": "window", "width_m": 1.2, "height_m": 1.2, "sill_height_m": 0.9, "position_along_wall_m": 1.5},
            # Orphan opening without valid wall_segment_id near w-v1 (must snap to w-v1!)
            {"id": "op-orphan", "wall_segment_id": "missing-wall-id", "floor_id": f1_id, "opening_type": "door", "width_m": 0.8, "height_m": 2.0, "sill_height_m": 0.0, "x_m": 3.02, "y_m": 2.0},
        ],
        "ancillary_geometry": {},
    }
    scene = compile_bim_3d_scene(
        design_run_id=run_id,
        project_name="Stress Diagonal & Edge Cases",
        project_code="STRESS-09",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": geom},
    )
    ifc = render_ifc4_step(scene)
    audit_scene_3d_invariants(scene, ifc)
    # 5 raw openings -> 1 duplicate removed => 4 unique openings (2 doors, 1 window, 1 open garage void)
    assert len(scene["openings"]) == 4
    assert sum(1 for o in scene["openings"] if o["opening_type"] == "opening") == 1
    assert any(o["id"] == "op-orphan" and o["host_wall_id"] is not None for o in scene["openings"])
    assert ".SINGLE_SWING_RIGHT." in ifc


def test_scenario_10_legacy_v1_snapshot_fallback() -> None:
    run_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "legacy-v1-run-10"))
    f1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "legacy-v1-f1"))
    geom: dict[str, Any] = {
        "project_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "legacy-proj")),
        "spec_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "legacy-spec")),
        "design_run_id": run_id,
        "floors": [{"id": f1_id, "floor_number": 1, "name": "Floor 1", "level_z_m": 0.0}],
        "walls": [
            {"id": "lw1", "floor_id": f1_id, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 6.0, "end_y_m": 0.0, "thickness_m": 0.15, "height_m": 2.8, "is_exterior": True},
            {"id": "lw2", "floor_id": f1_id, "start_x_m": 6.0, "start_y_m": 0.0, "end_x_m": 6.0, "end_y_m": 5.0, "thickness_m": 0.15, "height_m": 2.8, "is_exterior": True},
            {"id": "lw3", "floor_id": f1_id, "start_x_m": 6.0, "start_y_m": 5.0, "end_x_m": 0.0, "end_y_m": 5.0, "thickness_m": 0.15, "height_m": 2.8, "is_exterior": True},
            {"id": "lw4", "floor_id": f1_id, "start_x_m": 0.0, "start_y_m": 5.0, "end_x_m": 0.0, "end_y_m": 0.0, "thickness_m": 0.15, "height_m": 2.8, "is_exterior": True},
        ],
        "openings": [
            # Legacy key `offset_along_wall_m` (no `position_along_wall_m`)
            {"id": "lop1", "wall_segment_id": "lw1", "floor_id": f1_id, "opening_type": "door", "width_m": 0.9, "height_m": 2.0, "offset_along_wall_m": 3.0},
        ],
        "ancillary_geometry": {
            "columns": [
                {"id": "lc1", "floor_id": f1_id, "column_label": "C1", "x_m": 0.0, "y_m": 0.0},
                {"id": "lc2", "floor_id": f1_id, "column_label": "C2", "x_m": 6.0, "y_m": 0.0},
                {"id": "lc3", "floor_id": f1_id, "column_label": "C3", "x_m": 6.0, "y_m": 5.0},
                {"id": "lc4", "floor_id": f1_id, "column_label": "C4", "x_m": 0.0, "y_m": 5.0},
            ],
            "footings": [
                {"id": "lf1", "footing_type_code": "F1", "center_x_m": 0.0, "center_y_m": 0.0, "width_m": 1.0, "length_m": 1.0},
                {"id": "lf2", "footing_type_code": "F2", "center_x_m": 6.0, "center_y_m": 0.0, "width_m": 1.0, "length_m": 1.0},
                {"id": "lf3", "footing_type_code": "F3", "center_x_m": 6.0, "center_y_m": 5.0, "width_m": 1.0, "length_m": 1.0},
                {"id": "lf4", "footing_type_code": "F4", "center_x_m": 0.0, "center_y_m": 5.0, "width_m": 1.0, "length_m": 1.0},
            ],
            "grade_beams": [
                {"id": "lgb1", "floor_id": f1_id, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 6.0, "end_y_m": 0.0},
                {"id": "lgb2", "floor_id": f1_id, "start_x_m": 6.0, "start_y_m": 0.0, "end_x_m": 6.0, "end_y_m": 5.0},
            ],
        },
    }
    scene = compile_bim_3d_scene(
        design_run_id=run_id,
        project_name="Legacy V1 Snapshot",
        project_code="LEG-V1",
        spec_id=geom["spec_id"],
        input_snapshot={"architecture_geometry": geom},
    )
    ifc = render_ifc4_step(scene)
    audit_scene_3d_invariants(scene, ifc)
    assert abs(scene["openings"][0]["center_m"][0] - 3.0) < 0.01
    assert len(scene["pedestals"]) == 4
