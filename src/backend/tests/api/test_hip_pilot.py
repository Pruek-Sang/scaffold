"""RF04 opt-in HIP checks against real geometry, runs and canvas readback."""

from uuid import UUID

import pytest

REFERENCE = {"archetype_id": "SC-2F-HIP", "catalog_version": "1.0.1"}


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
@pytest.mark.parametrize("minimum", [False, True], ids=["catalog", "lower_bound"])
@pytest.mark.parametrize("mirror", [False, True])
async def test_hip_pair(
    mirror, minimum, async_client, auth_headers_fixture, project_factory, test_session, pytestconfig
):
    from app.models.bim_core import ProjectSpec
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles
    from tests.integration.test_phase28h_design_run_roundtrip import _run_design

    project = await project_factory(name="HIP two storey pilot")
    root = f"/api/v1/brief/projects/{project['id']}"
    text = (
        "2 floor house 4 bedrooms 3 bathrooms land 88 sq.wah width 16 m "
        "depth 22 m facing south north aligns with front budget 5 million "
        "6 people parking 2 cars architecture electrical sanitary structural BOQ"
    )
    payload = {
        "input": {"content": text},
        "configuration": {"fields": {"program.parking_count": 2}},
        "reference": REFERENCE,
        "pilot_layout": {
            **REFERENCE,
            "area_policy": "measured_preliminary",
            "mirror_x": mirror,
        },
        "preliminary": True,
    }
    if minimum:
        payload["pilot_layout"].update(footprint_width_m=10.40, footprint_depth_m=10.90)
    response = await async_client.post(
        root + "/turns", headers=auth_headers_fixture, json=payload
    )
    assert response.status_code == 201, response.text[:1600]
    data = response.json()
    assert data["spec_generated"], data["unresolved"]
    config = (await test_session.get(ProjectSpec, UUID(data["spec_id"]))).spec_json[
        "brief_configuration"
    ]
    assert "muji_preliminary" not in config
    ledger = config["pilot_area_ledger"]
    assert ledger["catalog_target_m2"] == 192
    assert config["reference"]["interior_review"]["interior_ceiling_m2"] == 170.5
    assert 0 < ledger["net_interior_m2"] < 170.5
    assert ledger["shortfall_m2"] == pytest.approx(192 - ledger["net_interior_m2"])
    lower, upper = ledger["floors"]
    for floor in (lower, upper):
        assert floor["circulation"] == "complete"
        assert floor["areas_m2"]["stairs"] > 0
        assert sum(floor["areas_m2"].values()) == pytest.approx(floor["gross_m2"])
        assert any(c["subtype"] == "stair_passage" for c in floor["cuts"])
    assert lower["areas_m2"]["carport"] == upper["areas_m2"]["terrace"] >= 30.25
    assert upper["areas_m2"]["void"] > 0 == lower["areas_m2"]["void"]
    await seed_standard_profiles(test_session)
    run, results, boq = await _run_design(
        async_client, auth_headers_fixture, project["id"], data["spec_id"]
    )
    snapshot = run["input_snapshot"]
    if not minimum:
        panel = results["electrical"]["service_panel_placement"]
        assert panel["room_name"] == "Entry Hall"
        # The wall opposite the stair keeps the working space free of the front door and the
        # living room door, whichever side they are hinged. It must mirror about x=7.25.
        assert panel["x_m"] == pytest.approx(14.5 - 12.26 if mirror else 12.26)
        assert panel["y_m"] == pytest.approx(4.4827)
        assert panel["wall_inward_normal_xy"] == pytest.approx([1 if mirror else -1, 0])
        from shapely.geometry import Polygon, box

        from app.services.calculators.estimate_reference import THREE_PHASE_PANEL, preliminary_basis
        from app.services.electrical_placement_model import review_panel_space

        space = panel["placement_review"]
        assert space["status"] == "plan_screened" and not space["obstacles"]
        assert space["door_hinge_basis"] == "any_position_in_wall"
        cabinet, working = Polygon(space["cabinet_xy_m"]), Polygon(space["working_xy_m"])
        assert working.area == pytest.approx(0.75 * 1.00)
        (stair,) = snapshot["architecture_geometry"]["ancillary_geometry"]["stair_shafts"]
        flight = box(stair["x_m"], stair["y_m"], stair["x_m"] + stair["width_m"], stair["y_m"] + stair["length_m"])
        assert flight.distance(cabinet) > 1 and flight.distance(working) > 0.5
        assert panel["mounting_height_m"] == pytest.approx((space["bottom_z_m"] + space["top_z_m"]) / 2) == 1.5
        # The former place beside the stair stood inside the swing of the front door.
        side = 14.5 - 10.395 if mirror else 10.395
        (beside_stair,) = [
            w for w in snapshot["architecture_geometry"]["walls"] if str(w["room_id"]) == panel["room_id"]
            and w["start_x_m"] == pytest.approx(side) and w["end_x_m"] == pytest.approx(side)]
        former = {**panel, "host_wall_segment_id": str(beside_stair["id"]),
                  "position_along_wall_m": abs(3.595 - beside_stair["start_y_m"]),
                  "wall_inward_normal_xy": [-1 if mirror else 1, 0]}
        assert review_panel_space(
            former, snapshot["architecture_geometry"], preliminary_basis("central_bkk", THREE_PHASE_PANEL),
        )["obstacles"] == ["door_swing"]
        geometry = snapshot["architecture_geometry"]
        (entry,) = [
            o for o in geometry["openings"] if o["opening_subtype"] == "entry_single_swing"
        ]
        assert panel["host_wall_segment_id"] != entry["wall_segment_id"]
        # Taken from the reference enclosure, still to be confirmed with the real panel.
        assert panel["mounting_height_status"] == "derived_preliminary"
    assert snapshot["brief_configuration"]["pilot_area_ledger"] == ledger
    assert "muji_plan_review" not in snapshot
    from tests.helpers.pilot_openings import assert_pilot_entries

    assert_pilot_entries(snapshot["architecture_geometry"])
    response = await async_client.get(
        f"/api/v1/projects/{project['id']}/canvas-data",
        params={"run_id": run["id"]},
        headers=auth_headers_fixture,
    )
    assert response.status_code == 200, response.text[:500]
    canvas = response.json()
    hand = "mirror_x" if mirror else "original"
    assert len(canvas["floors"]) == 2
    assert all(f["layout_variant"] == f"SC-2F-HIP:{hand}" for f in canvas["floors"])
    assert {
        r["room_id"]: r["net_area_m2"] for f in canvas["floors"] for r in f["rooms"]
    } == {r["room_id"]: r["net_m2"] for f in ledger["floors"] for r in f["rooms"]}

    from copy import deepcopy
    from app.services.pilot_area_ledger import verify_hip_plan
    from app.services.site_spec_fields import SiteInputError

    frozen = snapshot["architecture_geometry"]
    review = snapshot["hip_plan_review"]
    assert review == verify_hip_plan(frozen, ledger)
    reordered = {**frozen, "walls": frozen["walls"][::-1]}
    assert review == verify_hip_plan(reordered, ledger)
    bad_ledger = deepcopy(ledger)
    bad_ledger["floors"][0]["rooms"][0]["clear_polygon_m"][0][0] += 1e-9
    with pytest.raises(SiteInputError, match="takeoff") as detected:
        verify_hip_plan(frozen, bad_ledger)
    assert detected.value.detail["values"] == {
        "takeoff_field": "floors[0].rooms[0].clear_polygon_m[0][0]",
        "mismatch": "precision",
    }
    ground, top = (fl["stair"] for fl in canvas["floors"])
    assert ground["shaft_id"] == top["shaft_id"] == review["shaft_id"]
    assert ground["rising"] and not top["rising"]
    assert ground["path_m"] == top["path_m"][::-1]
    assert not ground["void_m"] and len(top["void_m"]) == 6
    shaft = frozen["ancillary_geometry"]["stair_shafts"][0]
    geometry = shaft["properties"]["stair_geometry"]
    expected_treads = [
        [[x / 1000, y / 1000] for x, y, _z in tread["vertices_mm"]]
        for flight in geometry["flights"]
        for tread in flight["treads"]
    ]
    assert ground["treads_m"] == top["treads_m"] == expected_treads
    assert review["vehicle_head_to_beam_m"] == pytest.approx(0.05)
    # The frameless stair passage ends at the beam that carries the top landing.
    beam, = (b for b in frozen["ancillary_geometry"]["beams_v2"] if b["beam_code"] == "B2-S1")
    assert 2.10 <= review["stair_passage_clear_m"] <= beam["top_z_m"] - beam["depth_m"] < 3.0
    assert review["net_interior_m2"] == ledger["net_interior_m2"]
    expected = (59.6707, 58.1632) if minimum else (61.6757, 60.1532)
    assert review["net_interior_m2"] == pytest.approx(sum(expected))
    assert lower["stair"]["access"] == ["LIV-01"]
    assert upper["stair"]["access"] == ["FOYER-02"]
    assert lower["areas_m2"]["interior"] == pytest.approx(expected[0])
    assert upper["areas_m2"]["interior"] == pytest.approx(expected[1])
    from app.services.calculators.site_equipment import site_equipment_locations

    basis = snapshot["mep_design_basis"]
    src = basis["electrical_spatial_source"]
    assert src["pilot_layout"] == frozen["pilot_layout"]
    placement = site_equipment_locations(
        src,
        {
            "profile_id": "residential-rear-service-anchor/1",
            "anchor_offset_m": 0.4,
            "service_room_types": ["utility", "utility_room", "kitchen"],
        },
        quantity=1,
    )[0]
    xs = [c["x_m"] for c in frozen["ancillary_geometry"]["columns"]]
    assert placement["x_m"] == pytest.approx(
        max(xs) - 2.3125 if mirror else min(xs) + 2.3125
    )
    assert placement["physical_clearance_status"] == "needs_data"
    assert upper["ffl_m"] == 3.0
    assert len([r for r in lower["rooms"] if r["code"].startswith("BED-")]) == 1
    assert len([r for r in upper["rooms"] if r["code"].startswith("BED-")]) == 3
    assert [
        sum(r["code"].startswith("BATH-") for r in fl["rooms"]) for fl in (lower, upper)
    ] == [1, 2]
    assert len(lower["cuts"]) + len(upper["cuts"]) == 36
    edges = [c for c in upper["cuts"] if c["subtype"] == "terrace_open_side"]
    assert len(edges) == 2
    assert all(
        c["room"] == "TERR-02" and c["sill_wcs_m"] == pytest.approx(4.10) for c in edges
    )
    hall = next(r["room_id"] for r in upper["rooms"] if r["code"] == "WET-HALL-02")
    leaves = [
        o
        for o in frozen["openings"]
        if o["room_id"] == hall and o["opening_type"] == "door"
    ]
    assert len(leaves) == 2 and all(o["swing_direction"] == "outward" for o in leaves)
    glass = [o for o in frozen["openings"] if o["properties"].get("stairwell_window")]
    assert len(glass) == 2 and all(o["sill_height_m"] == 1.1 and o["width_m"] == 1.8 for o in glass)
    # The upper head stays below the roof ring beam, and the lower head below the 450 mm floor beam of a 3.0 m storey.
    assert {o["floor_id"]: o["height_m"] for o in glass} == {lower["floor_id"]: 1.45, upper["floor_id"]: 1.2}
    ancillary = frozen["ancillary_geometry"]
    assert [p["roof_type_code"] for p in ancillary["roof_planes"]] == ["hip_roof"]
    assert {x["section_id"] for x in ancillary["section_lines"]} == {"A-A", "B-B", "C-C"}
    cuts = {x["section_id"]: x for x in ancillary["section_lines"]}
    assert cuts["B-B"]["properties"]["stair_shaft_id"] == review["shaft_id"]
    assert {key: cut["view_direction"] for key, cut in cuts.items()} == {
        "A-A": "looking_north", "B-B": "looking_west", "C-C": "looking_west"}
    # The third cut goes through the parking bay, and neither generic cut follows a wall lengthwise.
    bay = next(room for room in lower["rooms"] if room["code"] == "PARK-01")
    bay_x = [point["x_m"] for point in frozen["boundaries"] if point["room_id"] == bay["room_id"]]
    assert min(bay_x) < float(cuts["C-C"]["start_x_m"]) < max(bay_x)
    for cut in (cuts["A-A"], cuts["C-C"]):
        along = 0 if cut["start_y_m"] == cut["end_y_m"] else 1
        across = float(cut["start_y_m" if along == 0 else "start_x_m"])
        for wall in frozen["walls"]:
            ends = [(float(wall[f"{end}_x_m"]), float(wall[f"{end}_y_m"])) for end in ("start", "end")]
            if ends[0][1 - along] == ends[1][1 - along]:
                assert abs(across - ends[0][1 - along]) > float(wall["thickness_m"]) / 2, (cut["section_id"], wall["id"])
    assert any(
        c["room"] == "LAND-02" and c["connects_to"] == "LINK-02" for c in upper["cuts"]
    )
    with pytest.raises(SiteInputError, match="takeoff"):
        verify_hip_plan(frozen, {**ledger, "net_interior_m2": 192})
    bad = deepcopy(frozen)
    for beam in bad["ancillary_geometry"]["beams_v2"]:
        if beam["floor_number"] == 2:
            beam["depth_m"] += 0.2
    with pytest.raises(SiteInputError, match="Beam intrudes"):
        verify_hip_plan(bad, ledger)
    if not minimum:
        from tests.helpers.rf05_readback import pilot_evidence, read_pilot_coordination

        coordination = await read_pilot_coordination(test_session, run, pytestconfig)
        pilot_evidence(pytestconfig, run, results, boq, mirror, coordination=coordination)


def test_hip_stretch_and_reflection():
    from app.schemas.brief import PilotLayoutRequest
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.pilot_layout import pilot_selection, reflect_span
    from app.services.site_spec_fields import SiteInputError

    program = build_residential_room_program(
        floor_count=2, bedroom_count=4, bathroom_count=3, car_count=2
    )

    def plan(width, depth, mirror=False, bounds=(11, 12), parking=None):
        request = PilotLayoutRequest(
            **REFERENCE,
            area_policy="measured_preliminary",
            mirror_x=mirror,
            footprint_width_m=width,
            footprint_depth_m=depth,
        )
        return pilot_selection(
            request,
            program,
            bounds,
            (16.0, 22.0),
            0.15,
            (2, 4, 3, 2),
            parking,
            (2.52, 4.24),
        )

    for width, depth in ((10.40, 10.90), (10.50, 11.0)):
        left, right = plan(width, depth), plan(width, depth, True)
        assert len(left.layouts) == len(right.layouts) == 2
        for a, b in zip(left.layouts, right.layouts, strict=True):
            assert a.total_width == pytest.approx(width - 0.15)
            assert a.total_length == pytest.approx(depth - 0.15)
            for u, v in zip(a.rooms, b.rooms, strict=True):
                assert (u.name, u.y, u.length, u.width) == (
                    v.name,
                    v.y,
                    v.length,
                    v.width,
                )
                assert reflect_span(a.total_width, v.x, v.x + v.width) == (
                    u.x,
                    round(u.x + u.width, 4),
                )
        assert left.stair_origin_m[0] + right.stair_origin_m[0] + 2.52 == pytest.approx(
            width - 0.15
        )

    for width, depth in ((10.39, 10.90), (10.50, 10.89), (10.51, 11), (10.50, 11.01)):
        with pytest.raises(SiteInputError):
            plan(width, depth)
    with pytest.raises(SiteInputError):
        plan(10.50, 11, parking="right")
    with pytest.raises(SiteInputError):
        plan(10.50, 11, bounds=(10.30, 11))
