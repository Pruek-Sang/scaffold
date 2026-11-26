"""Source profiles preserve actual floors/voids and never migrate saved runs."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import importlib
import importlib.util
import json
from pathlib import Path
import uuid

import pytest
from shapely import union_all
from shapely.geometry import LineString, Polygon, box

from app.services.architecture_snapshot import build_architecture_geometry_snapshot, load_architecture_geometry_snapshot


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
EXPECTED = "7a676f078ed115277affd6f4994dda1d80f5139e174bae2a2e654915ef044d43"


def actual():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == EXPECTED
    return json.loads(raw)["architecture_geometry"]


def api():
    name = "app.services.calculators.floor_plate_source"
    assert importlib.util.find_spec(name) is not None, "FLOOR_PLATE_SOURCE_ENGINE_MISSING"
    return importlib.import_module(name)


def independent_region(source, floor):
    room_ids = {r["id"] for r in source["rooms"] if r["floor_id"] == floor["id"]}
    polygons = []
    for identity in room_ids:
        points = sorted((r for r in source["boundaries"] if r["room_id"] == identity), key=lambda r:r["vertex_order"])
        polygons.append(Polygon([(r["x_m"], r["y_m"]) for r in points]))
    for wall in source["walls"]:
        if wall["floor_id"] == floor["id"]:
            polygons.append(LineString([(wall["start_x_m"], wall["start_y_m"]),
                                        (wall["end_x_m"], wall["end_y_m"])])
                            .buffer(wall["thickness_m"]/2, cap_style=2))
    openings = []
    for shaft in source["ancillary_geometry"]["stair_shafts"]:
        geometry = shaft["properties"]["stair_geometry"]
        for landing in geometry["landings"]:
            if abs(landing["level_mm"]/1000-floor["level_z_m"]) < 1e-9:
                polygons.append(Polygon([(v[0]/1000, v[1]/1000) for v in landing["vertices_mm"]]))
        if floor["floor_number"] == shaft["top_floor_number"]:
            openings.append(Polygon([(v[0]/1000, v[1]/1000) for v in geometry["upper_void_vertices_mm"]]))
    return union_all(polygons).difference(union_all(openings))


def supplied(source):
    profiles = api().derive_floor_plate_sources(source)
    by_id = {p["floor_id"]: p for p in profiles}
    for floor in source["floors"]:
        floor["floor_plate_source"] = by_id[floor["id"]]
    return source


def test_support_consumer_gets_only_verified_net_floor_regions():
    source = supplied(actual())
    net = {}
    assert api().validate_floor_plate_sources(source, net_regions=net)
    assert net.keys() == {floor["id"] for floor in source["floors"]}
    for floor in source["floors"]:
        assert net[floor["id"]].symmetric_difference(independent_region(source, floor)).area < 1e-9
    source["floors"][-1]["floor_plate_source"]["net_area_m2"] += 1
    rejected = {}
    with pytest.raises(api().FloorPlateSourceError, match="differs from frozen source"):
        api().validate_floor_plate_sources(source, net_regions=rejected)
    assert not rejected


def test_recorded_two_storey_floor_does_not_fully_cover_ground_column_sections():
    source = supplied(actual())
    net = {}
    api().validate_floor_plate_sources(source, net_regions=net)
    lower, upper = sorted(source["floors"], key=lambda floor: floor["floor_number"])
    upper_region = net[upper["id"]]
    outside = {}
    for column in source["ancillary_geometry"]["columns"]:
        assert column["floor_id"] == lower["id"]
        x, y = column["x_m"], column["y_m"]
        w, d = column["section_width_m"] / 2, column["section_depth_m"] / 2
        footprint = box(x - w, y - d, x + w, y + d)
        assert not upper_region.covers(footprint)
        outside[column["column_label"]] = footprint.difference(upper_region).area
    assert outside == pytest.approx({"C-A1": .015, "C-A2": .04, "C-B1": .04, "C-B2": .04})


def test_transfer_candidates_use_disjoint_covered_runs_and_full_footprint():
    from app.services.calculators.roof_support_candidates import transfer_seat_candidates

    floor = box(0, 0, 10, 4).difference(box(4, 0, 6, 4))
    axis = LineString([(-1, 2), (11, 2)])
    assert transfer_seat_candidates(floor, axis, width_m=1, depth_m=1) == [(2, 2), (8, 2)]
    assert transfer_seat_candidates(floor, axis, width_m=1, depth_m=5) == []
    assert transfer_seat_candidates(floor, LineString([(4, -1), (6, -1)]), width_m=1, depth_m=1) == []
    assert transfer_seat_candidates(
        floor, axis, width_m=1, depth_m=1, openings=(box(1.9, 2.4, 2.1, 2.8),),
    ) == [(8, 2)]


def test_transfer_screen_preserves_column_ids_and_excludes_wrong_storey():
    from app.services.calculators.roof_support_candidates import screen_storey_transfer_seats

    source = supplied(actual())
    lower, upper = sorted(source["floors"], key=lambda floor: floor["floor_number"])
    columns = source["ancillary_geometry"]["columns"]
    labels = {column["id"]: column["column_label"] for column in columns}
    result = screen_storey_transfer_seats(source, upper["id"], width_m=.2, depth_m=.2)
    assert {frozenset(labels[i] for i in pair) for pair in result} == {
        frozenset({"C-A2", "C-B1"}),
    }
    assert all(len(points) == 1 for points in result.values())
    without_door = deepcopy(source)
    without_door["openings"] = [
        row for row in without_door["openings"] if row["id"] != "70dc8c65-7daf-4723-b469-c24b87475b80"
    ]
    restored = screen_storey_transfer_seats(without_door, upper["id"], width_m=.2, depth_m=.2)
    assert {frozenset(labels[i] for i in pair) for pair in restored.keys() - result.keys()} == {
        frozenset({"C-A1", "C-B2"}),
    }
    perturbed = deepcopy(source)
    perturbed["ancillary_geometry"]["columns"].append({**columns[0], "id": "other-storey", "floor_id": upper["id"]})
    assert screen_storey_transfer_seats(perturbed, upper["id"], width_m=.2, depth_m=.2) == result
    with pytest.raises(ValueError, match="preceding storey"):
        screen_storey_transfer_seats(source, lower["id"], width_m=.2, depth_m=.2)


def test_recorded_transfer_candidates_report_vertical_gap_without_changing_source():
    from app.services.calculators.roof_support_candidates import transfer_seat_datums

    source = supplied(actual())
    before = deepcopy(source)
    upper = max(source["floors"], key=lambda floor: floor["floor_number"])
    rows = transfer_seat_datums(source, upper["id"], width_m=.2, depth_m=.2)
    assert len(rows) == 1
    for row in rows:
        assert row.slab_soffit_m == pytest.approx(2.85)
        assert row.span_axis_covered is False
        assert row.column_head_levels_m == pytest.approx((2.8, 2.8))
        assert row.head_to_soffit_m == pytest.approx((.05, .05))
    assert source == before


def test_flush_transfer_section_reports_both_signed_end_clearances():
    from app.services.calculators.roof_support_candidates import TransferSeatDatum

    datum = TransferSeatDatum(("A", "B"), (1., 2.), 2.85, (2.80, 2.79), True)
    assert datum.flush_section_end_clearances_m(depth_m=.05) == pytest.approx((0., .01))
    assert datum.flush_section_end_clearances_m(depth_m=.30) == pytest.approx((-.25, -.24))
    for invalid in (0., -1., float("nan"), True):
        with pytest.raises(ValueError, match="section depth"):
            datum.flush_section_end_clearances_m(depth_m=invalid)


def test_actual_profiles_match_independent_regions_and_keep_original_bytes():
    source = actual()
    before = deepcopy(source)
    profiles = api().derive_floor_plate_sources(source)
    assert source == before
    assert [p["floor_id"] for p in profiles] == [f["id"] for f in sorted(source["floors"], key=lambda f:f["floor_number"])]
    for profile, floor in zip(profiles, sorted(source["floors"], key=lambda f:f["floor_number"]), strict=True):
        expected = independent_region(source, floor)
        actual_geometry = union_all([Polygon(r["exterior_m"], r["holes_m"]) for r in profile["regions"]])
        assert actual_geometry.symmetric_difference(expected).area < 1e-10
        assert profile["net_area_m2"] == pytest.approx(expected.area, abs=1e-10)
        assert profile["schema"] == "scaffold.floor_plate/1"
        assert profile["units"] == "m"
        assert profile["source_status"] == "derived_preliminary"
        assert profile["review_status"] == "needs_engineer_review"
        for key in ("project_id", "spec_id", "design_run_id"):
            assert profile[key] == source[key]
        assert profile["source_room_ids"] == sorted(r["id"] for r in source["rooms"] if r["floor_id"] == floor["id"])
        assert len(profile["source_geometry_sha256"]) == 64
        body = {k:v for k,v in profile.items() if k != "profile_sha256"}
        assert profile["profile_sha256"] == sha256(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    assert sha256(FIXTURE.read_bytes()).hexdigest() == EXPECTED


def test_collection_order_cannot_change_profile_geometry_hash_or_inventory():
    source = actual()
    expected = api().derive_floor_plate_sources(source)
    for field in ("floors", "rooms", "walls", "boundaries"):
        source[field].reverse()
    source["ancillary_geometry"]["stair_shafts"].reverse()
    assert api().derive_floor_plate_sources(source) == expected


def test_legacy_snapshot_is_not_silently_migrated_on_validation():
    source = actual()
    before = deepcopy(source)
    assert api().validate_floor_plate_sources(source) is None
    assert source == before


def test_supplied_profiles_are_validated_without_aliasing_source():
    source = supplied(actual())
    before = deepcopy(source)
    result = api().validate_floor_plate_sources(source)
    assert result == [f["floor_plate_source"] for f in sorted(source["floors"], key=lambda f:f["floor_number"])]
    result[0]["regions"].clear()
    assert source == before


@pytest.mark.parametrize("mutation", ("partial", "area", "region", "hash", "foreign_floor", "approval", "source_shift"))
def test_claimed_source_profiles_cannot_be_changed_even_with_recomputed_hash(mutation):
    source = supplied(actual())
    profile = source["floors"][0]["floor_plate_source"]
    if mutation == "partial":
        del source["floors"][1]["floor_plate_source"]
    elif mutation == "area":
        profile["net_area_m2"] += 1
    elif mutation == "region":
        profile["regions"][0]["exterior_m"][0][0] += .1
    elif mutation == "hash":
        profile["source_geometry_sha256"] = "0"*64
    elif mutation == "foreign_floor":
        profile["floor_id"] = source["floors"][1]["id"]
    elif mutation == "approval":
        profile["review_status"] = "approved"
    else:
        source["walls"][0]["end_x_m"] += .1
    profile["profile_sha256"] = sha256(json.dumps({k:v for k,v in profile.items() if k!="profile_sha256"},
        sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    before = deepcopy(source)
    with pytest.raises(ValueError, match="FLOOR_PLATE_SOURCE"):
        api().validate_floor_plate_sources(source)
    assert source == before


@pytest.mark.parametrize("mutation", ("missing_vertex", "duplicate_owner", "foreign_spec", "boolean_thickness", "nan_coordinate", "missing_stair_geometry"))
def test_invalid_actual_source_is_rejected_not_repaired_or_filled(mutation):
    source = actual()
    if mutation == "missing_vertex":
        source["boundaries"].pop(1)
    elif mutation == "duplicate_owner":
        source["walls"].append(deepcopy(source["walls"][0]))
    elif mutation == "foreign_spec":
        source["rooms"][0]["source_spec_id"] = source["project_id"]
    elif mutation == "boolean_thickness":
        source["walls"][0]["thickness_m"] = True
    elif mutation == "nan_coordinate":
        source["boundaries"][0]["x_m"] = float("nan")
    else:
        del source["ancillary_geometry"]["stair_shafts"][0]["properties"]["stair_geometry"]
    expected = {"missing_vertex": "vertex order", "duplicate_owner": "duplicate id",
                "foreign_spec": "lineage", "boolean_thickness": "wall.thickness_m",
                "nan_coordinate": "boundary.x_m", "missing_stair_geometry": "actual surfaces missing"}[mutation]
    with pytest.raises(ValueError, match=f"FLOOR_PLATE_SOURCE.*{expected}"):
        api().derive_floor_plate_sources(source)


def move_room(source, identity, dx, dy):
    for row in source["boundaries"]:
        if row["room_id"] == identity:
            row["x_m"] += dx
            row["y_m"] += dy
    for row in source["walls"]:
        if row["room_id"] == identity:
            for end in ("start", "end"):
                row[f"{end}_x_m"] += dx
                row[f"{end}_y_m"] += dy


def test_actual_room_pose_variation_preserves_disconnected_regions():
    source = actual()
    room = next(r for r in source["rooms"] if r["name"] == "Parking")
    before = deepcopy(room)
    move_room(source, room["id"], 30, 0)
    profile, = [p for p in api().derive_floor_plate_sources(source) if p["floor_id"] == room["floor_id"]]
    assert len(profile["regions"]) >= 2, "Disconnected geometry must not be enclosed by a bounding rectangle"
    floor = next(f for f in source["floors"] if f["id"] == room["floor_id"])
    geometry = union_all([Polygon(r["exterior_m"], r["holes_m"]) for r in profile["regions"]])
    assert geometry.symmetric_difference(independent_region(source, floor)).area < 1e-10
    assert room == before


def test_actual_room_pose_variation_preserves_upper_void_as_interior_ring():
    # Metamorphic geometry coverage only,not a proposed live room arrangement.
    source = actual()
    shaft, = source["ancillary_geometry"]["stair_shafts"]
    void = Polygon([(v[0]/1000, v[1]/1000) for v in shaft["properties"]["stair_geometry"]["upper_void_vertices_mm"]])
    floor = next(f for f in source["floors"] if f["floor_number"] == shaft["top_floor_number"])
    rooms = [r for r in source["rooms"] if r["floor_id"] == floor["id"] and r["room_type"] == "bedroom"][:2]
    assert len(rooms) == 2 and rooms[0]["width_m"] == rooms[1]["width_m"]
    for index, room in enumerate(rooms):
        rows = [r for r in source["boundaries"] if r["room_id"] == room["id"]]
        x, y = min(r["x_m"] for r in rows), min(r["y_m"] for r in rows)
        new_x = void.centroid.x-room["width_m"]/2
        new_y = void.centroid.y-room["length_m"]+index*room["length_m"]
        move_room(source, room["id"], new_x-x, new_y-y)
    profile, = [p for p in api().derive_floor_plate_sources(source) if p["floor_id"] == floor["id"]]
    assert sum(len(r["holes_m"]) for r in profile["regions"]) >= 1
    geometry = union_all([Polygon(r["exterior_m"], r["holes_m"]) for r in profile["regions"]])
    assert geometry.intersection(void).area < 1e-10
    assert geometry.symmetric_difference(independent_region(source, floor)).area < 1e-10


def restore(source):
    return load_architecture_geometry_snapshot({"architecture_geometry": source},
        project_id=uuid.UUID(source["project_id"]), spec_id=uuid.UUID(source["spec_id"]),
        design_run_id=uuid.UUID(source["design_run_id"]))


def test_new_snapshot_explicit_policy_freezes_and_restores_profiles_without_changing_old_source():
    source = actual()
    before = deepcopy(source)
    loaded = restore(source)
    new_run = uuid.uuid4()
    captured = build_architecture_geometry_snapshot(project_id=uuid.UUID(source["project_id"]),
        spec_id=uuid.UUID(source["spec_id"]), design_run_id=new_run, rooms=loaded.rooms,
        boundaries=loaded.boundaries, walls=loaded.walls, openings=loaded.openings,
        lineage_by_room={uuid.UUID(key): value for key, value in source["lineage_by_room"].items()},
        ancillary_geometry=loaded.ancillary_geometry,
        floor_plate_policy="SCAFFOLD-NEW-RUN-PRELIMINARY-FLOOR/1")
    expected = api().validate_floor_plate_sources(captured)
    hydrated = restore(captured)
    assert [f.floor_plate_source for f in hydrated.floors] == expected
    hydrated.floors[0].floor_plate_source["regions"].clear()
    assert captured["floors"][0]["floor_plate_source"]["regions"]
    assert source == before
    assert all(not hasattr(f, "floor_plate_source") for f in loaded.floors)


def test_snapshot_reader_rejects_rehashed_profile_not_backed_by_original_geometry():
    source = supplied(actual())
    profile = source["floors"][0]["floor_plate_source"]
    profile["net_area_m2"] += 1
    profile["profile_sha256"] = sha256(json.dumps({k:v for k,v in profile.items() if k!="profile_sha256"},
        sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    with pytest.raises(ValueError, match="FLOOR_PLATE_SOURCE"):
        restore(source)


def test_actual_stair_cannot_claim_another_floor_as_its_lower_source_owner():
    source = actual()
    shaft, = source["ancillary_geometry"]["stair_shafts"]
    upper, = [floor for floor in source["floors"] if floor["floor_number"] == shaft["top_floor_number"]]
    assert shaft["floor_id"] != upper["id"]
    shaft["floor_id"] = upper["id"]
    before = deepcopy(source)
    with pytest.raises(ValueError, match="FLOOR_PLATE_SOURCE.*stair lower floor owner"):
        api().derive_floor_plate_sources(source)
    assert source == before


async def calculate_actual_with_authorized_source(thicknesses=None):
    from app.schemas.runtime_house_spec import RuntimeHouseSpec
    from app.services.calculators.orchestrator import calculate_house

    runtime = json.loads(FIXTURE.read_bytes())
    if thicknesses is not None:
        for floor, thickness in zip(sorted(runtime["architecture_geometry"]["floors"],
                                           key=lambda row: row["floor_number"]), thicknesses, strict=True):
            floor["slab_thickness_m"] = thickness
    runtime["architecture_geometry"] = supplied(runtime["architecture_geometry"])
    before = deepcopy(runtime)
    payload = RuntimeHouseSpec.model_validate(runtime).to_calculator_payload()
    payload["architecture_geometry"] = deepcopy(runtime["architecture_geometry"])
    payload["openings"] = deepcopy(runtime["architecture_geometry"]["openings"])
    for discipline in ("electrical", "sanitary"):
        key = f"{discipline}_spatial_source"
        payload[key] = deepcopy(runtime["mep_design_basis"][key])
    result = (await calculate_house(payload)).to_dict()
    assert result["errors"] == [], "Actual calculator input must execute before checking floor values"
    assert runtime == before
    return runtime, result


@pytest.mark.asyncio
async def test_authorized_floor_concrete_quantity_uses_net_regions_not_room_only_area():
    from app.services.calculators.quantity_evidence import resolve_quantity_evidence

    runtime, result = await calculate_actual_with_authorized_source()
    source = runtime["architecture_geometry"]
    expected_volume = sum(independent_region(source, floor).area * floor["slab_thickness_m"]
                          for floor in source["floors"])
    boq = resolve_quantity_evidence(result, runtime)
    slab, = [item for item in boq["items"] if item["quantity_evidence_id"] == "boq.concrete.floor_slab"]
    assert slab["unit"] == "m3"
    assert slab["quantity"] == pytest.approx(round(expected_volume, 3), abs=1e-9), "FLOOR_SLAB_VOLUME_SOURCE_MISMATCH"
    entry, = [entry for entry in boq["quantity_evidence_manifest"]["entries"]
              if entry["evidence_id"] == "boq.concrete.floor_slab"]
    assert entry["formula_id"] == "scaffold.boq.concrete-volume/2"
    assert entry["inputs"]["trace_allocation_rule"] == "floor-volume-proportional-room-source-area/1"
    assert set(slab["quantity_trace"]) == {room["id"] for room in source["rooms"]}
    assert sum(slab["quantity_trace"].values()) == pytest.approx(slab["quantity"], abs=1e-9)
    assert entry["inputs"]["architecture_geometry"] == source


@pytest.mark.asyncio
@pytest.mark.parametrize("thicknesses", [None, (0.1, 0.125)])
async def test_authorized_floor_self_weight_combinations_and_footing_use_the_same_net_volume(thicknesses):
    from app.services.calculators.structural_document import resolve_structural_document_source, verify_structural_evidence_manifest

    runtime, result = await calculate_actual_with_authorized_source(thicknesses)
    source = runtime["architecture_geometry"]
    civil = result["civil"]
    profile = civil["calculation_profile"]
    volume = sum(independent_region(source, floor).area * floor["slab_thickness_m"]
                 for floor in source["floors"])
    room_area = sum(room["area_m2"] for room in civil["room_loads"]) * civil["inventory_multiplier"]
    additional = (civil["water_tank_load"].get("design_kn", 0) + civil["solar_roof_load"].get("total_dead_kn", 0)
                  + civil["hvac_roof_load_kn"])
    expected_dead = (volume * profile["reinforced_concrete_unit_weight_kn_m3"]
                     + room_area * sum(profile["superimposed_dead_load_kn_m2"].values()) + additional)
    assert civil["total_dead_load_kn"] == pytest.approx(round(expected_dead, 2), abs=1e-9), "FLOOR_SLAB_SELF_WEIGHT_SOURCE_MISMATCH"
    dead_only = profile["load_combinations"]["strength_dead_only"]
    dead_live = profile["load_combinations"]["strength_dead_live"]
    expected_live = sum(room["area_m2"] * profile["live_load_kn_m2"].get(
        room["room_type"], profile["live_load_kn_m2"]["default"])
        for room in civil["room_loads"]) * civil["inventory_multiplier"]
    expected_factored = dead_live["dead_factor"] * expected_dead + dead_live["live_factor"] * expected_live
    assert civil["load_combinations"] == {
        "strength_dead_only_kn": pytest.approx(round(dead_only["dead_factor"] * expected_dead + dead_only["live_factor"] * expected_live, 3), abs=1e-9),
        "strength_dead_live_kn": pytest.approx(round(expected_factored, 3), abs=1e-9)}
    expected_column_load = expected_factored / civil["column_basis"]["column_count"]
    assert civil["column_basis"]["load_per_column_kn"] == pytest.approx(round(expected_column_load, 3), abs=1e-9)
    assert civil["footing"]["required_area_m2"] == pytest.approx(
        round(expected_column_load / civil["footing"]["soil_bearing_kpa"], 3), abs=1e-9)
    if thicknesses is not None:
        assert civil["floor_slab_self_weight_correction_kn"] < 0, "Slab replacement must support negative deltas"
    before = deepcopy(runtime)
    frozen = resolve_structural_document_source(civil, runtime)
    manifest = frozen["calculation_evidence_manifest"]
    assert verify_structural_evidence_manifest(manifest) == []
    assert manifest["entries"][0]["formula_id"] == "scaffold.structural.preliminary-gravity-loads/2"
    assert manifest["entries"][0]["inputs"]["architecture_geometry"] == source
    assert runtime == before


@pytest.mark.asyncio
@pytest.mark.parametrize("discipline", ["boq", "structural"])
async def test_floor_calculation_verifiers_reject_rehashed_profile_area_lies(discipline):
    from app.services.calculators.evidence_contract import finalize_evidence_manifest
    from app.services.calculators.quantity_evidence import resolve_quantity_evidence, verify_quantity_evidence_manifest
    from app.services.calculators.structural_document import resolve_structural_document_source, verify_structural_evidence_manifest

    runtime, result = await calculate_actual_with_authorized_source()
    if discipline == "boq":
        manifest = resolve_quantity_evidence(result, runtime)["quantity_evidence_manifest"]
        verifier = verify_quantity_evidence_manifest
        entry, = [row for row in manifest["entries"] if row["evidence_id"] == "boq.concrete.floor_slab"]
    else:
        manifest = resolve_structural_document_source(result["civil"], runtime)["calculation_evidence_manifest"]
        verifier = verify_structural_evidence_manifest
        entry, = manifest["entries"]
    assert verifier(manifest) == []
    profile = entry["inputs"]["architecture_geometry"]["floors"][0]["floor_plate_source"]
    profile["net_area_m2"] += 1
    profile["profile_sha256"] = sha256(json.dumps({k:v for k,v in profile.items() if k!="profile_sha256"},
        sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    rehashed = finalize_evidence_manifest(manifest, schema=manifest["schema"])
    errors = verifier(rehashed)
    assert any("FLOOR_PLATE_SOURCE" in error and "differs from frozen source" in error for error in errors), errors


def actual_architecture_composition(source, *, run_id=None, omit_floor=None):
    from app.models.bim_core import Project
    from app.models.run_results import DesignRun
    from app.services.exports import _map_dxf_composition

    restored = restore(source)
    run = DesignRun(id=run_id or uuid.UUID(source["design_run_id"]),
        project_id=uuid.UUID(source["project_id"]), spec_id=uuid.UUID(source["spec_id"]),
        input_snapshot={"architecture_geometry": deepcopy(source)})
    project = Project(id=run.project_id)
    rooms = [{"id": room.id, "name": room.name, "room_type": room.room_type,
        "floor_id": room.floor_id, "floor_number": room.floor.floor_number,
        "source_spec_id": room.source_spec_id, "floor_source_spec_id": room.floor.source_spec_id,
        "_floor_level_z_m": room.floor.level_z_m, "_floor_slab_thickness_m": room.floor.slab_thickness_m,
        "width_m": room.width_m, "length_m": room.length_m, "area_m2": room.area_sqm,
        "source_status": room.status}
        for room in restored.rooms if room.floor.floor_number != omit_floor]
    geometry = {**restored.ancillary_geometry, "room_boundary_vertices": restored.boundaries,
        "wall_segments": restored.walls, "openings": restored.openings}
    return _map_dxf_composition(run, project, rooms, geometry)


@pytest.mark.parametrize("disconnected", [False, True])
def test_actual_floor_export_keeps_full_source_regions_units_and_deep_copy(disconnected):
    from app.services.generators.base import DXFFloorInput
    from app.services.generators.drawing_set_model import _canonical_composition_payload, drawing_set_semantic_hash

    source = actual()
    if disconnected:
        parking, = [room for room in source["rooms"] if room["name"] == "Parking"]
        move_room(source, parking["id"], 30, 0)
    supplied(source)
    before = deepcopy(source)
    composition = actual_architecture_composition(source)
    canonical = _canonical_composition_payload(composition)
    without_profiles = deepcopy(canonical)
    for floor in without_profiles["floors"]:
        floor.pop("floor_plate_source", None)
    assert drawing_set_semantic_hash(schema="scaffold.drawing_set_model/1", source_status=composition.source_status,
        composition=canonical) != drawing_set_semantic_hash(schema="scaffold.drawing_set_model/1",
        source_status=composition.source_status, composition=without_profiles), "Supplied floor sources must affect model proof"
    assert len(composition.floors) == len(source["floors"])
    for floor in composition.floors:
        row, = [row for row in source["floors"] if row["id"] == str(floor.floor_id)]
        expected = row["floor_plate_source"]
        assert getattr(floor, "floor_plate_source", None) == expected, "FLOOR_PLATE_EXPORT_SOURCE_MISSING"
        serialized, = [row for row in canonical["floors"] if row["floor_id"] == str(floor.floor_id)]
        assert serialized["floor_plate_source"] == expected
        if len(expected["regions"]) == 1 and not expected["regions"][0]["holes_m"]:
            assert floor.footprint == [(x*1000, y*1000) for x,y in expected["regions"][0]["exterior_m"]]
        else:
            assert floor.footprint == [], "A disconnected/holed profile must not become a single-ring hull"
        loaded = DXFFloorInput.from_dict(asdict(floor))
        assert loaded.floor_plate_source == expected
        loaded.floor_plate_source["regions"].clear()
        assert floor.floor_plate_source == expected
    assert source == before


def test_old_export_canonical_payload_does_not_gain_a_missing_profile_field():
    from app.services.generators.drawing_set_model import _canonical_composition_payload

    source = actual()
    before = deepcopy(source)
    composition = actual_architecture_composition(source)
    assert all(floor.footprint == [] for floor in composition.floors)
    canonical = _canonical_composition_payload(composition)
    assert all("floor_plate_source" not in floor for floor in canonical["floors"])
    assert source == before


def test_export_profiles_must_belong_to_the_selected_run_not_only_the_same_spec():
    source = supplied(actual())
    with pytest.raises(ValueError, match="FLOOR_PLATE_SOURCE.*design_run_id"):
        actual_architecture_composition(source, run_id=uuid.uuid4())


def test_export_cannot_silently_omit_a_floor_with_a_frozen_profile():
    source = supplied(actual())
    with pytest.raises(ValueError, match="FLOOR_PLATE_SOURCE.*floor inventory"):
        actual_architecture_composition(source, omit_floor=2)


def test_equivalent_floor_geometry_in_a_new_run_has_the_same_semantic_drawing_hash():
    from app.services.generators.drawing_set_model import _canonical_composition_payload, drawing_set_semantic_hash

    first = actual()
    second = deepcopy(first)
    second["design_run_id"] = str(uuid.uuid4())
    supplied(first)
    supplied(second)
    assert [floor["floor_plate_source"]["regions"] for floor in first["floors"]] == [
        floor["floor_plate_source"]["regions"] for floor in second["floors"]]
    assert first["floors"][0]["floor_plate_source"]["profile_sha256"] != second["floors"][0]["floor_plate_source"]["profile_sha256"]
    left = _canonical_composition_payload(actual_architecture_composition(first))
    right = _canonical_composition_payload(actual_architecture_composition(second))
    assert drawing_set_semantic_hash(schema="scaffold.drawing_set_model/1", source_status="preliminary", composition=left) == (
        drawing_set_semantic_hash(schema="scaffold.drawing_set_model/1", source_status="preliminary", composition=right)), (
        "FLOOR_PLATE_SEMANTIC_HASH_CONTAINS_RUN_CONTEXT")


def test_declared_transfer_requires_full_footprint_and_actual_head_contact():
    from app.services.calculators.roof_support_candidates import validate_declared_roof_transfer

    snapshot = supplied(actual())
    ground, upper = sorted(snapshot["floors"], key=lambda floor: floor["floor_number"])
    preceding = snapshot["ancillary_geometry"]["columns"]
    by_label = {column["column_label"]: column for column in preceding}
    declaration = {
        "lower_column_ids": [by_label[label]["id"] for label in ("C-A2", "C-B1")],
        "width_m": 0.3, "depth_m": 0.2, "basis_ref": "Analytic geometry control",
    }
    column = {
        **preceding[0], "floor_id": upper["id"], "section_width_m": 0.2, "section_depth_m": 0.2,
        "properties": {"roof_transfer_support": declaration},
    }
    with pytest.raises(ValueError, match="full span"):
        validate_declared_roof_transfer(snapshot, column)

    regions = {}
    api().validate_floor_plate_sources(snapshot, net_regions=regions)
    center = regions[upper["id"]].buffer(-1).representative_point()
    column.update(x_m=center.x, y_m=center.y)
    ends = [next(row for row in preceding if row["id"] == identity) for identity in declaration["lower_column_ids"]]
    for offset, end in zip((-0.5, 0.5), ends, strict=True):
        end.update(x_m=center.x + offset, y_m=center.y,
                   height_m=upper["z_top_m"] - upper["slab_thickness_m"] - declaration["depth_m"] - ground["level_z_m"])
    before = deepcopy(snapshot)
    evidence = validate_declared_roof_transfer(snapshot, column)
    assert evidence["lower_column_ids"] == declaration["lower_column_ids"]
    assert evidence["floor_profile_sha256"] == upper["floor_plate_source"]["profile_sha256"]
    assert evidence["lower_column_heads_m"] == [
        [end["x_m"], end["y_m"], evidence["beam_underside_m"]] for end in ends
    ]
    assert evidence["lower_contact_areas_m2"] == pytest.approx([
        end["section_width_m"] / 2 * min(end["section_depth_m"], declaration["width_m"]) for end in ends
    ])
    assert snapshot == before
    ends[0]["x_m"] -= 0.01
    shifted = validate_declared_roof_transfer(snapshot, column)
    assert shifted["lower_column_heads_m"][0][0] != evidence["lower_column_heads_m"][0][0]
    preceding.append(dict(ends[0]))
    try:
        with pytest.raises(ValueError, match="identify one preceding-storey column"):
            validate_declared_roof_transfer(snapshot, column)
    finally:
        preceding.pop()
    inconsistent = deepcopy(snapshot)
    inconsistent["floors"][1]["z_top_m"] += 0.05
    for row in inconsistent["ancillary_geometry"]["columns"]:
        if row["id"] in declaration["lower_column_ids"]:
            row["height_m"] += 0.05
    supplied(inconsistent)
    with pytest.raises(ValueError, match="upper column base datum"):
        validate_declared_roof_transfer(inconsistent, column)
    ends[0]["height_m"] -= 0.01
    with pytest.raises(ValueError, match="does not contact both"):
        validate_declared_roof_transfer(snapshot, column)


def test_transfer_aperture_screen_only_keeps_openings_that_overlap_beam_levels():
    from app.services.calculators.roof_support_candidates import _storey_openings

    source = {
        "walls": [{"id": "wall", "floor_id": "lower", "start_x_m": 0, "start_y_m": 0,
                   "end_x_m": 10, "end_y_m": 0, "thickness_m": 0.15}],
        "openings": [
            {"floor_id": "lower", "wall_segment_id": "wall", "position_along_wall_m": 1,
             "width_m": 1, "sill_height_m": 0, "height_m": 2.5},
            {"floor_id": "lower", "wall_segment_id": "wall", "position_along_wall_m": 4,
             "width_m": 1, "sill_height_m": 1.7, "height_m": 1},
        ],
    }
    crossing, = _storey_openings(source, "lower", local_levels_m=(2.5, 2.8))
    assert crossing.bounds == pytest.approx((4, -0.075, 5, 0.075))
