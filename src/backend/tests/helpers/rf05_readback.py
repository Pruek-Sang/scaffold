"""Independent readback of the synthetic RF05 projects. Contains no user inputs."""
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path

import pytest


def _hash(data):
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _check_structure(ancillary, cv):
    framing = cv["framing"]
    assert framing["equilibrium"]["balanced"]
    assert not cv["load_path_scope"]["beam_self_weight"]["unverified_span_estimate_ids"]
    gamma = cv["profile"]["materials"]["concrete_unit_weight_kn_m3"]
    designs = {row["beam_id"]: row for row in cv["beam_designs"]}
    assert len(designs) == len(cv["beam_designs"]) == len(ancillary["beams_v2"]) > 0
    columns = {c["id"]: c for c in ancillary["columns_v2"]}
    weights = {}
    reactions = defaultdict(float)
    for beam in ancillary["beams_v2"]:
        bid = beam["id"]
        design = designs[bid]
        assert design["passed"] and beam["self_weight_basis"] == "selected_section"
        assert design["depth_m"] == beam["depth_m"]
        assert design["width_m"] == beam["width_m"]
        weight = design["width_m"] * design["depth_m"] * beam["clear_length_m"] * gamma
        assert beam["self_weight_kn"] == pytest.approx(weight, abs=1e-7)
        assert bid not in weights
        weights[bid] = weight
        rows = design["bottom_bar_layers"]
        count = sum(layer["count"] for layer in rows)
        assert count == design["bottom_bar_count"]
        depth = sum(layer["count"] * layer["depth_from_top_mm"] for layer in rows) / count
        assert design["effective_depth_mm"] == round(depth, 1)
        service = weight + beam["wall_dead_kn"] + beam["tributary_slab_dead_kn"]
        assert beam["total_service_dead_kn"] == pytest.approx(service)
        # Statics again from the listed point loads. A stair beam may rest on another beam or on a post.
        length = beam["center_length_m"]
        points = beam.get("point_loads") or []
        assert all(0 <= p["at_m"] <= length + 1e-6 for p in points)
        far = service / 2 + sum(p["dead_kn"] * p["at_m"] for p in points) / length
        ends = (service + sum(p["dead_kn"] for p in points) - far, far)
        stacks = [stack for stack in beam["support_stack_ids"] if stack]
        assert len(set(stacks)) == len(stacks)
        assert len(stacks) == len(beam["support_column_ids"]) == len(beam["storey_column_ids"])
        for stack, base, storey in zip(stacks, beam["support_column_ids"], beam["storey_column_ids"], strict=True):
            assert columns[base]["stack_id"] == columns[storey]["stack_id"] == stack
            assert columns[base]["floor_number"] == 1
            assert columns[storey]["floor_number"] == beam["floor_number"]
        for index, stack in enumerate(beam["support_stack_ids"]):
            if stack:
                reactions[stack] += ends[index]
                continue
            support = beam["supports"][index]
            held = [p for b in ancillary["beams_v2"] if b["id"] == support["beam_id"] for p in b.get("point_loads") or []
                    if p["from"] == beam["beam_code"] or p["from"] == support.get("code")]
            # A post adds its own weight below the beam that it holds.
            assert any(p["dead_kn"] == pytest.approx(ends[index], abs=1e-6) or (
                support["kind"] == "post" and 0 < p["dead_kn"] - ends[index] < 5) for p in held), beam["beam_code"]
    for row in framing["column_reactions"]:
        assert row["components"]["dead_slab_beam_wall_kn"] == pytest.approx(reactions.pop(row["stack_id"], 0))
    assert not reactions
    supports = framing["support_transfer"]
    walls = supports["walls_by_floor"]
    assert walls
    for wall in walls.values():
        assert set(wall["section_conflict_ids"]) <= set(wall["review_wall_ids"])
        assert set(wall["unconfirmed_wall_ids"]) <= set(wall["review_wall_ids"])
        assert set(wall["review_wall_ids"]) <= wall["sections_by_wall_id"].keys()
        assert sum(r["load_kn"] for r in wall["strips"] if r["path"] == "beam_projection") == pytest.approx(
            wall["applied_kn"], abs=1e-6
        )
    return {
        "beam_weights_kn": weights, "self_weight_kn": round(sum(weights.values()), 6),
        "support_status": supports["status"], "equilibrium": framing["equilibrium"],
        "review_wall_ids": {n: v["review_wall_ids"] for n, v in walls.items()},
        "section_conflicts": {n: v["section_conflict_ids"] for n, v in walls.items()},
        "shared_wall_review": supports["shared_wall_review"],
        "footings": [{k: f.get(k) for k in ("footing_code", "grid_ref", "passed", "service_p_kn")}
                     for f in cv["foundations"]],
        "load_path_scope": cv["load_path_scope"], "soil": cv["profile"]["soil"],
        "quantities": cv["rebar_takeoff"]["summary"],
    }


def _prices(run, calculations, boq):
    from tests.integration.test_phase28h_design_run_roundtrip import _assert_boq_truth

    _assert_boq_truth(boq)
    summary = run["result_summary"]
    lines = calculations["boq"]["items"]
    measured = {r["quantity_evidence_id"]: r for r in lines}
    priced = {r["price_snapshot"]["quantity_evidence_id"]: r for r in boq["items"]}
    assert len(measured) == len(lines) == summary["boq_item_count"]
    assert len(priced) == len(boq["items"]) == summary["boq_priced_row_count"]
    assert priced.keys() <= measured.keys()
    assert len(measured.keys() - priced.keys()) == summary["boq_pending_rate_count"]
    register = []
    for key, row in measured.items():
        item = {k: row.get(k) for k in ("catalog_code", "quantity_evidence_id", "discipline", "quantity", "unit")}
        item["status"] = "UNPRICED"
        if key in priced:
            bound = priced[key]
            assert row["unit"] == bound["unit"] and row["quantity"] == pytest.approx(bound["quantity"])
            snap = bound["price_snapshot"]
            assert Decimal(str(snap["unit_price"])) == Decimal(str(bound["unit_price_thb"]))
            item.update(status=snap["source_meta"]["status"], price_book_item_id=snap["price_book_item_id"],
                        unit_thb=bound["unit_price_thb"], total_thb=bound["total_price_thb"],
                        vat_basis=snap["source_meta"].get("vat_basis"))
        register.append(item)
    ref = run["input_snapshot"]["estimate_reference_book"]
    return {"price_book_id": run["price_book_id"], "estimate_edition": ref["edition"],
            "estimate_sha256": ref["sha256"], "priced_subtotal_thb": boq["grand_total_thb"],
            "discipline_totals": boq["discipline_totals"], "pending_rates": len(measured) - len(priced),
            "rows": register}


async def record_viewer_input(client, headers, config, project, run, spec, case, canvas):
    """Preserve the actual API payloads for an opt-in browser replay of synthetic runs."""
    if os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("RF05_VIEWER_EVIDENCE") != "1":
        return
    response = await client.get(f"/api/v1/projects/{project}/design-runs/{run}/bim/scene.json", headers=headers)
    assert response.status_code == 200, response.text[:300]
    scene = response.json()
    assert scene["project_id"] == str(project) == canvas["project_id"]
    assert scene["lineage"]["design_run_id"] == run == canvas["run_id"]
    assert scene["lineage"]["spec_id"] == str(spec)
    response = await client.get(
        f"/api/v1/projects/{project}/design-runs/{run}/bim/scene.json?view=plan", headers=headers)
    assert response.status_code == 200, response.text[:300]
    plan = response.json()
    # The 2D plan reads the same run and the same systems as the 3D view.
    assert all(plan[key] == scene[key] for key in ("lineage", "project_id", "layers", "storeys", "foundations"))
    response = await client.get(f"/api/v1/projects/{project}/specs/{spec}/layout-promotion", headers=headers)
    assert response.status_code == 200, response.text[:300]
    path = Path(config.getoption("xmlpath")).resolve().parent / f"viewer-{case}.json"
    with path.open("x", encoding="utf8") as stream:
        json.dump({"source": os.environ["GITHUB_SHA"], "workflow": os.environ["GITHUB_RUN_ID"],
                   "attempt": os.environ["GITHUB_RUN_ATTEMPT"], "case": case, "canvas": canvas, "scene": scene, "plan": plan,
                   "promotion": response.json()}, stream, allow_nan=False)

    # Read the stored result back after both swaps, including the earlier Runs.
    # Keep this separate from the viewer fixture so that it is never replayed as geometry.
    response = await client.get(f"/api/v1/design-runs/{run}/calc-results", headers=headers)
    assert response.status_code == 200, response.text[:300]
    hvac, = (r["output_data"] for r in response.json() if r["discipline"] == "hvac")
    review = hvac["ventilation"]
    assert review["run_id"] == str(run) and review["spec_id"] == str(spec)
    inside = {r["room_id"]: r["room_type"] for f in canvas["floors"] for r in f["rooms"]
              if r["room_type"] not in {"parking", "terrace", "balcony", "courtyard", "void", "stair", "stairs"}}
    assert len(review["rooms"]) == len(inside)
    assert {r["room_id"]: r["room_type"] for r in review["rooms"]} == inside
    assert set(review["conditioned_room_ids"]) == {r["room_id"] for r in hvac["ac_rooms"]}
    for room in review["rooms"]:
        assert room["required_open_m2"] == pytest.approx(room["net_m2"] / 10)
        if room["status"] == "MECHANICAL":
            assert room["upper_open_m2"] < room["required_open_m2"]
            rate = {"bathroom": 2, "kitchen": 12}[room["room_type"]]
            expected = room["net_m2"] * room["height_mm"] / 1000 * rate
            assert expected - 1e-8 <= room["min_flow_m3_h"] < expected + .01000001
        elif room["status"] == "HOLD":
            assert room["min_flow_m3_h"] is None
    with (path.parent / f"ventilation-{case}.json").open("x", encoding="utf8") as stream:
        json.dump({"source": os.environ["GITHUB_SHA"], "workflow": os.environ["GITHUB_RUN_ID"],
                   "attempt": os.environ["GITHUB_RUN_ATTEMPT"], "case": case, "review": review},
                  stream, allow_nan=False)


def _pilot_views(config, scene, pilot):
    """Preserve matched camera parameters and PNGs from each independent database read."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return {}
    from app.services.bim_lapin.preview_renderer import render_scene_preview_png

    directory = Path(config.getoption("xmlpath")).resolve().parent
    family = pilot["archetype_id"]
    hip = family == "SC-2F-HIP"
    side = "right" if pilot["mirror_x"] else "left"
    kind = "fixed" if pilot.get("frame_study") else "catalog"
    views = {}
    for view, azimuth, elevation, cut in (
        ("front", -115 if pilot["mirror_x"] else -65, 15, None),
        ("cut", -90, 72, 4.2 if hip else 1.8),
    ):
        bounds = ((1., 2., -.4), (13.5, 15., cut if cut else (10. if hip else 6.)))
        camera = dict(azimuth_deg=azimuth, elevation_deg=elevation, cut_z_m=cut,
                      show_roof=cut is None, show_site=False, fit_bounds_m=bounds,
                      width=920, height=630, supersample=1)
        data = render_scene_preview_png(scene, **camera)
        assert data.startswith(b"\x89PNG\r\n\x1a\n")
        path = directory / f"rf05-{family}-{side}-{kind}-{view}.png"
        with path.open("xb") as out:
            out.write(data)
        views[view] = dict(camera=camera, file=path.name, sha256=hashlib.sha256(data).hexdigest())
    return views


def coplanar_band_conflicts(study, floor_id, band):
    """Return verified non-endpoint vent/supply conflicts on the coplanar floor band."""
    from app.services.bim_lapin.axis_distances import segment_distance

    assert band["stacked_fit"] is False
    assert band["reason"] == "no_two_lane_band" and band["free_band_m"] < 0.
    assert band["vent"] == band["supply"]
    band_z = float(band["vent"])
    axes = {ax["id"]: ax for ax in study["axes"]}
    assert len(axes) == len(study["axes"])
    band_axes = [
        ax for ax in study["axes"]
        if ax.get("floor_id") == floor_id and not ax.get("cross_storey")
        and ax["system"] in {"vent", "supply"}
    ]
    assert {ax["system"] for ax in band_axes} == {"vent", "supply"}
    for ax in band_axes:
        assert all(pt[2] == pytest.approx(band_z) for pt in ax["points"])
    matches = []
    for pair in study["pipe_pairs"]["nominal_candidates"]:
        ids = pair["pipe_ids"]
        legs = pair["legs"]
        witnesses = pair["witnesses_m"]
        assert len(ids) == len(legs) == len(witnesses) == 2
        ax0, ax1 = axes[ids[0]], axes[ids[1]]
        if (ax0.get("floor_id") != floor_id or ax1.get("floor_id") != floor_id
                or ax0.get("cross_storey") or ax1.get("cross_storey")):
            continue
        if {ax0["system"], ax1["system"]} != {"vent", "supply"}:
            continue
        if pair["shared_endpoint"]:
            continue
        assert pair["status"] == "REVIEW_CONNECTION_OR_CONFLICT"
        assert pair["nominal_radius_sum_m"] == pytest.approx((ax0["dn_mm"] + ax1["dn_mm"]) / 2000)
        w0 = (float(witnesses[0][0]), float(witnesses[0][1]), float(witnesses[0][2]))
        w1 = (float(witnesses[1][0]), float(witnesses[1][1]), float(witnesses[1][2]))
        assert pair["axis_gap_m"] == pytest.approx(math.dist(w0, w1))
        assert pair["axis_gap_m"] <= pair["nominal_radius_sum_m"] + 1e-9
        for ax, leg, witness in ((ax0, legs[0], w0), (ax1, legs[1], w1)):
            assert 0 <= leg < len(ax["points"]) - 1
            assert witness[2] == pytest.approx(band_z)
            a = (float(ax["points"][leg][0]), float(ax["points"][leg][1]), float(ax["points"][leg][2]))
            b = (float(ax["points"][leg + 1][0]), float(ax["points"][leg + 1][1]), float(ax["points"][leg + 1][2]))
            assert segment_distance(witness, witness, a, b)[0] <= 1e-9
        if pair["axis_gap_m"] <= 1e-9:
            shared_end = all(
                any(
                    math.dist(w0, (float(pt[0]), float(pt[1]), float(pt[2]))) <= 1e-9
                    for pt in (ax["points"][0], ax["points"][-1])
                )
                for ax in (ax0, ax1)
            )
            assert not shared_end
        matches.append(pair)
    return matches


def assert_coplanar_band_targets(study, floor_id, band, expected_targets, shared_endpoint_pairs=()):
    """Verify exact upper-floor vent/supply target conflicts regardless of pair order."""
    conflicts = coplanar_band_conflicts(study, floor_id, band)
    assert conflicts
    by_pair = {frozenset(pair["pipe_ids"]): pair for pair in conflicts}
    assert len(by_pair) == len(conflicts)
    axes = {ax["id"]: ax for ax in study["axes"]}
    for (first_id, first_system), (second_id, second_system), expected_legs, expected_xyz in expected_targets:
        assert {first_system, second_system} == {"vent", "supply"}
        key = frozenset((first_id, second_id))
        assert key in by_pair, f"Missing target coplanar conflict {sorted(key)} on floor {floor_id}"
        pair = by_pair[key]
        leg_by_id = dict(zip(pair["pipe_ids"], pair["legs"], strict=True))
        witness_by_id = dict(zip(pair["pipe_ids"], pair["witnesses_m"], strict=True))
        assert axes[first_id]["system"] == first_system
        assert axes[second_id]["system"] == second_system
        assert axes[first_id]["floor_id"] == floor_id and not axes[first_id].get("cross_storey")
        assert axes[second_id]["floor_id"] == floor_id and not axes[second_id].get("cross_storey")
        assert leg_by_id[first_id] == expected_legs[0]
        assert leg_by_id[second_id] == expected_legs[1]
        assert witness_by_id[first_id] == pytest.approx(expected_xyz)
        assert witness_by_id[second_id] == pytest.approx(expected_xyz)
    all_by_pair = {frozenset(pair["pipe_ids"]): pair for pair in study["pipe_pairs"]["nominal_candidates"]}
    for (first_id, first_system), (second_id, second_system) in shared_endpoint_pairs:
        assert {first_system, second_system} == {"vent", "supply"}
        assert axes[first_id]["system"] == first_system
        assert axes[second_id]["system"] == second_system
        assert axes[first_id]["floor_id"] == floor_id and not axes[first_id].get("cross_storey")
        assert axes[second_id]["floor_id"] == floor_id and not axes[second_id].get("cross_storey")
        key = frozenset((first_id, second_id))
        assert key not in by_pair
        assert key in all_by_pair and all_by_pair[key]["shared_endpoint"] is True
    return conflicts


async def read_pilot_coordination(session, run, config):
    """Compile the export scene from persisted rows and preserve each pending leg."""
    from uuid import UUID

    from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
    from app.services.exports import ExportService, _build_generator_input
    from app.services.generators.sanitary_route_model import build_sanitary_route_model

    source = _build_generator_input(*await ExportService()._load_generation_data(session, UUID(run["id"])))
    assert str(source.design_run_id) == run["id"]
    electrical = source.calc_results["electrical"]
    sanitary = source.calc_results["sanitary"]
    ledger = source.house_ledger["sanitary"]
    scene = compile_bim_3d_scene(
        design_run_id=run["id"], project_name=source.project_name, project_code=source.project_code,
        spec_id=str(source.spec_id), input_snapshot=source.spec_json, civil_calc=source.calc_results["civil"],
        sanitary_calc=sanitary, sanitary_routes=ledger["pipe_routes"],
        service_panel=electrical.get("service_panel_placement"),
        electrical_devices=electrical.get("coordination_devices"),
    )
    review = scene["pipe_axis_review"]
    assert review["run_id"] == run["id"]
    pipes = {p["id"]: p for p in scene["sanitary"]["pipes"]}
    designed = source.spec_json.get("sanitary_route_design_version")
    pilot = source.spec_json["brief_configuration"]["pilot_layout"]
    assert bool(designed) is (
        pilot["archetype_id"] in {"SC-1F-MUJI", "SC-2F-HIP"} and pilot.get("frame_study") == "fixed-frame-1217-v1")
    if designed and review["pending_z_projections"] and os.getenv("GITHUB_ACTIONS") == "true":
        directory = Path(config.getoption("xmlpath")).resolve().parent
        findings = (sanitary.get("route_measurements") or {}).get("design_findings", [])
        (directory / f"route-findings-{run['id']}.json").write_text(json.dumps(findings), encoding="utf8")
    assert pipes and bool(review["pending_z_projections"]) is not bool(designed)
    for item in review["pending_z_projections"]:
        pipe = pipes[item["pipe_id"]]
        assert item["missing_vertices"] and item["leg"] < len(pipe["points"]) - 1
        assert all(pipe["points"][i][2] is None for i in item["missing_vertices"])
    endpoints = {}
    if source.spec_json.get("pilot_wc_axis"):
        axis = source.spec_json["pilot_wc_axis"]
        replay = build_sanitary_route_model(source)
        soil, = (seg for seg in replay.segments if seg.system_class == "soil" and seg.is_interfloor_riser)
        assert soil.points[0] == soil.points[-1] == (axis["x_m"], axis["y_m"])
        risers = [s for s in replay.segments if s.is_interfloor_riser]
        assert len(risers) == 3 and {s.system_class for s in risers} == {"soil", "vent", "supply"}
        for seg in risers:
            assert seg.points[0] == seg.points[-1]
            endpoints[seg.system_class] = [seg.points[0], seg.points[-1]]
        assert endpoints["vent"][0] == (axis["x_m"], axis["vent"]["y_m"])
        # The preferred offset is one metre. It only shortens when the wet wall or a beam is in the way.
        assert axis["y_m"] < axis["vent"]["y_m"] <= round(axis["y_m"] + 1, 4)
        vent_line = pipes["VENT-MAIN-01"] if designed else pipes["VENT-01"]
        assert vent_line["points"][-1][:2] == endpoints["vent"][0]
        if designed:
            for seg in risers:
                axis = pipes[seg.segment_id]
                assert axis["basis"] == "source_xyz_centerline" and axis["cross_storey"]
                assert axis["length_m"] == pytest.approx(abs(seg.elevations_m[0] - seg.elevations_m[-1]), abs=.001)
                assert axis["length_m"] > 1
            assert pipes["SOIL-RISER-F01-F02"]["points"][0][2] > pipes["SOIL-RISER-F01-F02"]["points"][-1][2]
            assert pipes["VENT-10"]["basis"] == "source_xyz_centerline"
        assert not any(item["category"] == "beams" and item["pipe_id"] == "VENT-01"
                       for item in review["pending_z_projections"])
    fields = ("id", "points", "floor_id", "system", "dn_mm", "source_id")
    slab_fields = ("id", "floor_id", "exterior_m", "holes_m", "z_top_m", "thickness_m")
    study = scene.get("pipe_axis_study")
    if designed:
        from tests.helpers.pipe_truth import check_pipes

        # The trial study gave way to measured axes. Both reviews must agree that nothing overlaps.
        assert study is None and scene["sanitary"]["missing_z"] == 0
        facts, routes = check_pipes(scene), scene["pipe_route_review"]
        if (facts["overlaps"] or routes["clashes"]) and os.getenv("GITHUB_ACTIONS") == "true":
            folder = Path(config.getoption("xmlpath")).resolve().parent
            (folder / f"route-findings-{run['id']}.json").write_text(json.dumps({
                "sampled": facts["overlaps"], "measured": routes["clashes"]}), encoding="utf8")
        assert not facts["overlaps"], facts["overlaps"]
        assert not routes["clashes"], routes["clashes"]
        assert routes["pipe_pairs"] == {"expected": facts["pairs"], "tested": facts["pairs"]}
        assert routes["leg_pairs"] == {"expected": facts["leg_pairs"], "tested": facts["leg_pairs"]}
        assert routes["leg_solid_tests"]["tested"] == routes["leg_solid_tests"]["expected"] > 0
        assert routes["joints"]
        assert {row["category"] for row in review["hard_axis_intersections"]} <= {"slabs", "ceilings"}
        sleeves = routes["penetrations"]
        covered = {(s["pipe_id"], leg, s["category"], s["element_id"]) for s in sleeves for leg in s["legs"]}
        for hit in review["hard_axis_intersections"]:
            assert (hit["pipe_id"], hit["leg"], hit["category"], hit["element_id"]) in covered, hit
        assert len({(s["pipe_id"], s["category"], s["element_id"], *s["xyz_m"][:2]) for s in sleeves}) == len(sleeves)
        roof, = [row for row in sleeves if row["category"] == "roof_planes"]
        assert roof["pipe_id"] == ("VENT-ROOF-OFFSET" if len(scene["storeys"]) == 2 else "VENT-MAIN-01")
    elif pilot.get("frame_study") == "fixed-frame-1217-v1":
        assert study and study["run_id"] == run["id"]
        assert study["quantity_eligible"] is False and study["installation_status"] == "NEEDS_EVIDENCE"
        measured = study["review"]
        if measured["unresolved_axes"] or study["unresolved_risers"]:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                folder = Path(config.getoption("xmlpath")).resolve().parent
                reasons = {"floors": list(study["designs"].values()), "axes": measured["unresolved_axes"],
                           "risers": study["unresolved_risers"]}
                (folder / f"axis-review-{run['id']}.json").write_text(json.dumps(reasons), encoding="utf8")
        assert not measured["unresolved_axes"], measured["unresolved_axes"]
        assert not study["unresolved_risers"]
        if endpoints:
            upper_floor_id = scene["storeys"][-1]["id"]
            upper = study["designs"][upper_floor_id]["band"]
            axes = {ax["id"]: ax for ax in study["axes"]}
            band_z = upper["vent"]
            expected_systems = {
                "SUPPLY-06": "supply",
                "SUPPLY-07": "supply",
                "SUPPLY-08": "supply",
                "SUPPLY-10": "supply",
                "VENT-06": "vent",
                "VENT-07": "vent",
                "VENT-08": "vent",
                "VENT-10": "vent",
                "VENT-12": "vent",
                "VENT-ROOF-OFFSET": "vent",
            }
            for pid, expected_system in expected_systems.items():
                assert pipes[pid]["system"] == expected_system
                assert pipes[pid]["floor_id"] == upper_floor_id
                assert not pipes[pid].get("cross_storey")
                assert [(pt[0], pt[1]) for pt in axes[pid]["points"]] == [
                    (pt[0], pt[1]) for pt in pipes[pid]["points"]
                ]
            s7, v10 = axes["SUPPLY-07"]["points"], axes["VENT-10"]["points"]
            s10, v12 = axes["SUPPLY-10"]["points"], axes["VENT-12"]["points"]
            vroof = axes["VENT-ROOF-OFFSET"]["points"]
            assert s10[1][0] == pytest.approx(v12[1][0])
            y_lo = max(min(s10[1][1], s10[2][1]), min(v12[1][1], v12[2][1]))
            y_hi = min(max(s10[1][1], s10[2][1]), max(v12[1][1], v12[2][1]))
            assert y_hi > y_lo
            expected_targets = [
                (
                    ("SUPPLY-07", pipes["SUPPLY-07"]["system"]),
                    ("VENT-10", pipes["VENT-10"]["system"]),
                    (1, 2),
                    (s7[1][0], v10[2][1], band_z),
                ),
                (
                    ("SUPPLY-10", pipes["SUPPLY-10"]["system"]),
                    ("VENT-12", pipes["VENT-12"]["system"]),
                    (1, 1),
                    (s10[1][0], (y_lo + y_hi) / 2, band_z),
                ),
                (
                    ("SUPPLY-07", pipes["SUPPLY-07"]["system"]),
                    ("VENT-ROOF-OFFSET", pipes["VENT-ROOF-OFFSET"]["system"]),
                    (2, 1),
                    (vroof[1][0], s7[2][1], band_z),
                ),
            ]
            assert_coplanar_band_targets(
                study,
                upper_floor_id,
                upper,
                expected_targets,
                shared_endpoint_pairs=(
                    (("SUPPLY-06", pipes["SUPPLY-06"]["system"]), ("VENT-06", pipes["VENT-06"]["system"])),
                    (("SUPPLY-07", pipes["SUPPLY-07"]["system"]), ("VENT-07", pipes["VENT-07"]["system"])),
                    (("SUPPLY-08", pipes["SUPPLY-08"]["system"]), ("VENT-08", pipes["VENT-08"]["system"])),
                ),
            )
        assert measured["xyz_leg_solid_tests"] > 0
        assert study["source_xy_rows"] == study["matched_xy_rows"] == len(review["pending_z_projections"])
        assert study["source_xy_pairs"] == study["matched_xy_pairs"] > 0
        assert not study["pipe_pairs"]["missing_leg_pairs"]
        assert review["xyz_leg_solid_tests"] == 0
        assert all(pt[2] is None for p in pipes.values() for pt in p["points"])
        for ax in study["axes"]:
            assert set(ax["vertex_status"]) == {"inferred"}
            if ax["method"] == "junctions_only":
                assert len(ax["points"]) == 2 and ax["id"] in review["schematic_risers"]
                assert ax["points"][0][:2] == ax["points"][1][:2]
            if ax["method"] == "signed_grade":
                from itertools import pairwise

                rise, run_length = map(float, ax["slope"].split(":"))
                for a, b in pairwise(ax["points"]):
                    assert a[2] - b[2] == pytest.approx(math.dist(a[:2], b[:2]) * rise / run_length)
        assert len(measured["hard_axis_intersections"]) == sum(x["axis_contact"] for x in measured["distances"])
    else:
        assert study is None
    return {"review": review, "study": study, "routes": scene.get("pipe_route_review"), "riser_xy_m": endpoints, "storeys": scene["storeys"],
            "slabs": [{k: sl[k] for k in slab_fields} for sl in scene["slabs"]],
            "views": _pilot_views(config, scene, source.spec_json["brief_configuration"]["pilot_layout"]),
            "pipes": [{k: v[k] for k in fields} for _, v in sorted(pipes.items())]}


def pilot_evidence(config, run, calculations, boq, mirror, *, study=False, coordination=None):
    """Report synthetic runs alongside their existing JUnit shard, never as acceptance."""
    snapshot = run["input_snapshot"]
    geometry = snapshot["architecture_geometry"]
    brief = snapshot["brief_configuration"]
    ledger, pilot = brief["pilot_area_ledger"], brief["pilot_layout"]
    assert pilot["mirror_x"] is mirror
    assert bool(pilot.get("frame_study")) == study
    assert geometry["pilot_layout"] == pilot
    assert geometry["spec_id"] == ledger["source_spec_id"]
    floors = ledger["floors"]
    assert len(floors) == (2 if pilot["archetype_id"] == "SC-2F-HIP" else 1)
    assert sum(f["areas_m2"]["interior"] for f in floors) == pytest.approx(ledger["net_interior_m2"])
    hosts = {room["room_id"]: f["floor_number"] for f in floors for room in f["rooms"]}
    sanitary = calculations["sanitary"]
    for fixture in sanitary["fixtures"]:
        assert hosts[fixture["room_id"]] == fixture["floor_number"]
    electrical = calculations["electrical"]
    pump, = (c for c in electrical["circuits"] if c["load_type"] == "pump")
    if pilot.get("frame_study") == "fixed-frame-1217-v1":
        duty = sanitary["pump_basis"]["duty"]
        assert pump["power_w"] == duty["input_w"] and pump["power_w"] >= sanitary["pump_power_w"]
        assert duty["flow_lpm"] == sanitary["pump_basis"]["calculation_peak_flow_lpm"]
        assert duty["available_head_m"] >= duty["head_m"] == sanitary["pump_basis"]["head_m"]
    else:
        assert pump["power_w"] == sanitary["pump_power_w"]
    routes = sanitary["route_measurements"]
    if routes.get("design_findings") and os.getenv("GITHUB_ACTIONS") == "true" and config.getoption("xmlpath"):
        directory = Path(config.getoption("xmlpath")).resolve().parent
        (directory / f"route-findings-{run['id']}.json").write_text(json.dumps(routes["design_findings"]), encoding="utf8")
    risers = routes.get("soil_riser_review", {})
    if len(floors) == 2:
        soil, = risers.values()
        assert soil["status"] == "NEEDS_EVIDENCE"
        assert soil["net_overlap_m2"] == pytest.approx(3.7925)
        assert 0 <= soil["after_structural_projection_m2"] <= soil["net_overlap_m2"]
        if pilot.get("frame_study") == "fixed-frame-1217-v1":
            axis = snapshot["pilot_wc_axis"]
            assert axis["installation_status"] == "NEEDS_EVIDENCE"
            assert axis["source_spec_id"] == geometry["spec_id"]
            assert axis["outside_diameter_mm"] == 114 and axis["vent"]["outside_diameter_mm"] == 60
            assert axis["distance_to_structure_xy_m"] >= .067
            assert axis["x_m"] == (12.255 if mirror else 2.245)
            moved = axis.get("moved_for_footings")
            assert (moved["preferred_y_m"] if moved else axis["y_m"]) == 12.825
            pads = geometry["ancillary_geometry"]["foundations_v2"]
            near = {pad["footing_code"]: max(
                abs(axis[f"{k}_m"] - pad[f"center_{k}_m"]) - pad[size] / 2
                for k, size in (("x", "width_m"), ("y", "length_m"))) for pad in pads}
            assert min(near.values()) > .077, near
            if moved:
                assert moved["footing_codes"] and set(moved["footing_codes"]) <= near.keys()
                assert abs(axis["y_m"] - 12.825) <= 0.3
            code = {r["room_id"]: r["code"] for f in floors for r in f["rooms"]}
            assert [code[k] for k in axis["room_ids"]] == ["BATH-01", "BATH-02"]
            assert soil["offset_xy_m"] == 0
            assert axis["distance_to_structure_xy_m"] > 0
            riser_rows = [r for r in routes["rows"] if r["segment_id"].startswith("SOIL-RISER-")]
            assert len(riser_rows) == 1
            assert riser_rows[0]["length_basis"] == "source_xyz_centerline"
            assert riser_rows[0]["missing_z"] == 0 and riser_rows[0]["length_m"] > 0
            assert riser_rows[0]["grade_review"] == "vertical"
            details = calculations["civil"]["civil_v2"]["framing"]["support_transfer"]["shared_wall_review"]
            assert details and all(d["status"] == "NEEDS_EVIDENCE" for d in details)
            assert {d["height_difference_mm"] for d in details} == {50}
            assert {tuple(sorted(code[k] for k in d["room_ids"])) for d in details} == {
                ("ENTRY-01", "LIV-01"), ("LIV-01", "PARK-01"),
            }
            assert sum(d["end_m"] - d["start_m"] for d in details) == pytest.approx(2.03 + 1.56)
            assert sum(d["opening_union_m2"] for d in details) == pytest.approx(2 * .9 * 2)
            assert sum(d["disputed_volume_m3"] for d in details) == pytest.approx(3.59 * .05 * .15)
            assert all(d["gravity_adjustment_kn"] == 0 for d in details)
            assert all(d["slab_profile_sha256"] for d in details)
        else:
            assert "pilot_wc_axis" not in snapshot
    else:
        assert not risers
    report = {
        "scope": "PRELIMINARY_FRAME_COMPARISON_ONLY", "run": run["id"], "spec": geometry["spec_id"],
        "version": snapshot["version"], "pilot": pilot, "layout_sha256": _hash(ledger),
        "reference_sha256": brief["reference"]["image_sha256"], "source": os.getenv("GITHUB_SHA"),
        "workflow": os.getenv("GITHUB_RUN_ID"), "net_interior_m2": ledger["net_interior_m2"],
        "floors": [{key: f[key] for key in ("floor_number", "ffl_m", "areas_m2", "gross_m2", "rooms", "cuts")}
                   for f in floors],
        "civil": _check_structure(geometry["ancillary_geometry"], calculations["civil"]["civil_v2"]),
        "boq": _prices(run, calculations, boq), "pump_w": pump["power_w"],
        "panel_xy_m": {k: (electrical.get("service_panel_placement") or {}).get(k) for k in ("x_m", "y_m")},
        "circuit_routes": [
            {k: c.get(k) for k in ("circuit_id", "room_ids", "route_length_m", "route_source_status",
                                   "wire_mm2", "conductor_count", "conduit_size_mm", "voltage_drop_pct")}
            for c in electrical["circuits"]
        ],
        "main_a": electrical["main_breaker_a"], "main_current_a": electrical["main_current_a"],
        "solar_intent": calculations["solar"]["intent"], "riser": risers,
        "pilot_wc_axis": snapshot.get("pilot_wc_axis"),
        "coordination": coordination,
        "route_rows": [{k: row[k] for k in ("segment_id", "system", "axis_sha256", "length_basis",
                                             "length_m", "missing_z")} for row in routes["rows"]],
        "missing_z": sum(row["missing_z"] for row in routes["rows"] if row["length_basis"] != "schematic_riser"),
        "schematic_missing_z": sum(row["missing_z"] for row in routes["rows"]
                                   if row["length_basis"] == "schematic_riser"),
    }
    if os.environ.get("GITHUB_ACTIONS") == "true":
        directory = Path(config.getoption("xmlpath")).resolve().parent
        side = "right" if mirror else "left"
        kind = "option" if study else "catalog"
        if pilot.get("frame_study") == "fixed-frame-1217-v1":
            kind = "fixed"
        target = directory / f"rf05-{pilot['archetype_id']}-{side}-{kind}.json"
        with target.open("x", encoding="utf8") as stream:
            json.dump(report, stream, ensure_ascii=False, sort_keys=True, allow_nan=False)
