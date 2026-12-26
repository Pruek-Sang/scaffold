"""Room ventilation from one frozen design, independent of the cooling load calculation."""

from copy import deepcopy

import pytest

from app.services.calculators.room_ventilation import review_ventilation


def _snapshot(*rooms, archetype="SC-1F-MUJI", mirror=False, run="run-1"):
    pilot = {"archetype_id": archetype, "frame_study": "fixed-frame-1217-v1", "mirror_x": mirror}
    floor = {"id": "f1", "floor_number": 1}
    geometry = {
        "design_run_id": run, "spec_id": "spec-1", "pilot_layout": pilot, "floors": [floor],
        "rooms": [], "walls": [], "openings": [],
    }
    ledger_floor = {"floor_id": "f1", "floor_number": 1, "rooms": []}
    finishes = []
    for index, (rid, code, kind, net) in enumerate(rooms):
        geometry["rooms"].append({
            "id": rid, "room_code": code, "room_type": kind, "floor_id": "f1",
            "name": code, "area_sqm": net + 0.5,
        })
        x = index * 4
        geometry["walls"].append({
            "id": f"wall-{rid}", "floor_id": "f1", "room_id": rid, "is_exterior": True,
            "start_x_m": x + 4 if mirror else x, "end_x_m": x if mirror else x + 4,
            "start_y_m": 0, "end_y_m": 0, "adjacent_wall_segment_id": None,
        })
        ledger_floor["rooms"].append({
            "room_id": rid, "code": code, "net_m2": net,
            "category": {"parking": "carport", "terrace": "terrace"}.get(kind, "interior"),
        })
        finishes.append({
            "room_id": rid, "floor_id": "f1", "height_above_floor_mm": 2500, "finish_id": f"c-{rid}",
        })
    return {
        "architecture_geometry": geometry,
        "architecture": {"ceiling_finishes": finishes},
        "brief_configuration": {
            "pilot_layout": dict(pilot),
            "pilot_area_ledger": {
                "source_spec_id": "spec-1", "archetype_id": archetype, "floors": [ledger_floor],
            },
        },
    }


def _opening(snapshot, rid, *, subtype="sliding", area=None, width=1.2, height=1.0):
    openings = snapshot["architecture_geometry"]["openings"]
    properties = {} if area is None else {
        "ventilation_free_area_m2": area, "ventilation_source": "Window schedule W01, net opening",
    }
    openings.append({
        "id": f"op-{len(openings)}", "floor_id": "f1", "room_id": rid,
        "wall_segment_id": f"wall-{rid}", "position_along_wall_m": 0.2 + len(openings) * 1.5,
        "opening_type": "opening" if subtype == "stair_passage" else "window",
        "opening_subtype": subtype, "width_m": width, "height_m": height,
        "connects_to_room_id": None, "properties": properties,
    })


def _rows(snapshot, *ac_rooms):
    run = snapshot["architecture_geometry"]["design_run_id"]
    hvac = {"ac_rooms": [{"room_id": rid} for rid in ac_rooms]}
    result = review_ventilation(snapshot, hvac, run_id=run, spec_id="spec-1")
    assert result["run_id"] == run
    rows = {row["room_id"]: row for row in result["rooms"]}
    assert len(rows) == len(result["rooms"])
    return rows


def test_legacy_snapshot_without_pilot_layout_needs_no_room_ledger():
    assert review_ventilation({"architecture_geometry": {}}, {"ac_rooms": []},
                              run_id="earlier-run", spec_id="older-spec") is None


def test_legacy_frame_is_not_reinterpreted():
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    for section in ("architecture_geometry", "brief_configuration"):
        snapshot[section]["pilot_layout"]["frame_study"] = "facade-1217-v1"
    assert review_ventilation(snapshot, {"ac_rooms": []}, run_id="run-1", spec_id="spec-1") is None


def test_verified_openings_reach_the_threshold_using_net_floor_area():
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    _opening(snapshot, "wc", area=0.15)
    _opening(snapshot, "wc", area=0.25)
    original = deepcopy(snapshot)
    wc = _rows(snapshot)["wc"]
    assert snapshot == original
    assert (wc["room_code"], wc["floor_id"], wc["net_m2"]) == ("BATH-01", "f1", 4)
    assert wc["required_open_m2"] == pytest.approx(0.4)
    assert wc["known_open_m2"] == pytest.approx(0.4)
    assert (wc["natural_status"], wc["status"]) == ("SUFFICIENT", "NATURAL")


def test_unknown_sliding_panel_gives_an_upper_bound_only():
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    _opening(snapshot, "wc", width=1, height=0.6)
    wc = _rows(snapshot)["wc"]
    assert wc["known_open_m2"] == 0
    assert wc["upper_open_m2"] == pytest.approx(0.6)
    assert (wc["natural_status"], wc["status"]) == ("UNKNOWN", "HOLD")
    assert wc["min_flow_m3_h"] is None and wc["if_mechanical_m3_h"] == 20


@pytest.mark.parametrize("source", [None, "  "])
def test_free_area_without_a_source_cannot_prove_sufficiency(source):
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    _opening(snapshot, "wc", area=0.6)
    snapshot["architecture_geometry"]["openings"][0]["properties"]["ventilation_source"] = source
    wc = _rows(snapshot)["wc"]
    assert wc["known_open_m2"] == 0
    assert (wc["natural_status"], wc["status"]) == ("UNKNOWN", "HOLD")


def test_even_full_aperture_cannot_satisfy_the_kitchen():
    snapshot = _snapshot(("kit", "KIT-01", "kitchen", 8))
    _opening(snapshot, "kit", width=1, height=0.6)
    kit = _rows(snapshot)["kit"]
    assert (kit["natural_status"], kit["status"]) == ("INSUFFICIENT", "MECHANICAL")
    assert kit["min_flow_m3_h"] == pytest.approx(8 * 2.5 * 12)


@pytest.mark.parametrize("subtype", ["fixed", "fixed_circular_infill", "stair_passage", "internal"])
def test_non_ventilating_openings_do_not_reduce_bathroom_exhaust(subtype):
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4), ("hall", "HALL-01", "hallway", 6))
    if subtype == "internal":
        snapshot["architecture_geometry"]["walls"][0]["is_exterior"] = False
        _opening(snapshot, "wc", area=0.5)
        snapshot["architecture_geometry"]["openings"][0]["connects_to_room_id"] = "hall"
    else:
        _opening(snapshot, "wc", subtype=subtype)
    wc = _rows(snapshot)["wc"]
    assert wc["known_open_m2"] == wc["upper_open_m2"] == 0
    assert (wc["natural_status"], wc["status"]) == ("INSUFFICIENT", "MECHANICAL")
    assert wc["min_flow_m3_h"] == pytest.approx(4 * 2.5 * 2)


@pytest.mark.parametrize("kind,code,rate", [("bathroom", "BATH-01", 10), ("kitchen", "KIT-01", 30)])
def test_conditioned_room_retains_outdoor_air_requirement_with_openable_window(kind, code, rate):
    snapshot = _snapshot(("r", code, kind, 4))
    _opening(snapshot, "r", area=0.5)
    row = _rows(snapshot, "r")["r"]
    assert row["natural_status"] == "SUFFICIENT"
    assert row["status"] == "CONDITIONED"
    assert row["min_flow_m3_h"] == pytest.approx(4 * rate)


def test_missing_ceiling_height_does_not_invent_an_air_volume():
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    snapshot["architecture"]["ceiling_finishes"] = []
    wc = _rows(snapshot)["wc"]
    assert wc["status"] == "HOLD"
    assert wc["min_flow_m3_h"] is None


@pytest.mark.parametrize("conditioned", [False, True])
def test_bedroom_without_applicable_mechanical_rate_stays_on_hold(conditioned):
    snapshot = _snapshot(("bed", "BED-01", "bedroom", 10))
    hvac = {"ac_rooms": [{"room_id": "bed"}] if conditioned else []}
    result = review_ventilation(snapshot, hvac, run_id="run-1", spec_id="spec-1")
    assert result["conditioned_room_ids"] == (["bed"] if conditioned else [])
    assert result["hold_room_ids"] == ["bed"]
    row, = result["rooms"]
    assert row["status"] == "HOLD"
    assert row["min_flow_m3_h"] is None


@pytest.mark.parametrize("mirror", [False, True])
def test_swapped_rooms_follow_current_opening_host_and_exclude_outdoor_spaces(mirror):
    rooms = [
        ("living", "LIV-01", "living_room", 10), ("dining", "DIN-01", "dining_room", 10),
        ("park", "PARK-01", "parking", 16),
    ]
    for version, exposed in enumerate(("living", "dining", "living"), 1):
        snapshot = _snapshot(*rooms, mirror=mirror, run=f"run-{version}")
        _opening(snapshot, exposed, width=2.4, area=1.1)
        snapshot["brief_configuration"]["pilot_area_ledger"]["floors"][0]["rooms"].reverse()
        rows = _rows(snapshot)
        assert set(rows) == {"living", "dining"}
        assert rows[exposed]["natural_status"] == "SUFFICIENT"
        other = "living" if exposed == "dining" else "dining"
        assert rows[other]["known_open_m2"] == 0
        assert rows[other]["natural_status"] == "INSUFFICIENT"


def test_hip_uses_each_rooms_own_ceiling_finish():
    snapshot = _snapshot(
        ("kit", "KIT-01", "kitchen", 8), ("wc", "BATH-02", "bathroom", 4),
        ("terr", "TERR-02", "terrace", 12), archetype="SC-2F-HIP",
    )
    geometry = snapshot["architecture_geometry"]
    geometry["floors"].append({"id": "f2", "floor_number": 2})
    floors = snapshot["brief_configuration"]["pilot_area_ledger"]["floors"]
    floors.append({"floor_id": "f2", "floor_number": 2, "rooms": floors[0]["rooms"][1:]})
    floors[0]["rooms"] = floors[0]["rooms"][:1]
    finishes = snapshot["architecture"]["ceiling_finishes"]
    for records in (geometry["rooms"], geometry["walls"], finishes):
        for record in records[1:]:
            record["floor_id"] = "f2"
    finishes[0]["height_above_floor_mm"] = 2700
    finishes.reverse()
    rows = _rows(snapshot)
    assert set(rows) == {"kit", "wc"}
    assert rows["wc"]["floor_id"] == "f2"
    assert rows["kit"]["min_flow_m3_h"] == pytest.approx(8 * 2.7 * 12)
    assert rows["wc"]["min_flow_m3_h"] == pytest.approx(4 * 2.5 * 2)


def test_stale_run_or_ledger_cannot_supply_a_room():
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    with pytest.raises(ValueError, match="VENTILATION_SOURCE_MISMATCH"):
        review_ventilation(snapshot, {"ac_rooms": []}, run_id="another", spec_id="spec-1")
    snapshot["brief_configuration"]["pilot_area_ledger"]["source_spec_id"] = "other-spec"
    with pytest.raises(ValueError, match="VENTILATION_SOURCE_MISMATCH"):
        _rows(snapshot)


def test_opening_evidence_cannot_be_counted_twice():
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    _opening(snapshot, "wc", area=0.3)
    openings = snapshot["architecture_geometry"]["openings"]
    openings.append(deepcopy(openings[0]))
    with pytest.raises(ValueError, match="VENTILATION_OPENING_ID"):
        _rows(snapshot)


@pytest.mark.parametrize("issue", ["missing_wall", "partial_wall", "oversized", "nonfinite", "cross_floor"])
def test_unresolved_cut_cannot_prove_natural_or_trigger_purchase(issue):
    snapshot = _snapshot(("wc", "BATH-01", "bathroom", 4))
    _opening(snapshot, "wc", area=0.5)
    geometry = snapshot["architecture_geometry"]
    op = geometry["openings"][0]
    if issue == "missing_wall":
        geometry["walls"].clear()
    elif issue == "partial_wall":
        geometry["walls"][0]["is_exterior"] = False
    elif issue == "cross_floor":
        op["floor_id"] = "upstairs"
    else:
        op["properties"]["ventilation_free_area_m2"] = 1.5 if issue == "oversized" else "NaN"
    wc = _rows(snapshot)["wc"]
    assert wc["known_open_m2"] == 0 and wc["status"] == "HOLD"
    assert wc["min_flow_m3_h"] is None


def test_fan_candidates_exclude_holds_storage_and_conditioned_rooms():
    snapshot = _snapshot(
        ("kit", "KIT-01", "kitchen", 4.00001), ("wc", "BATH-01", "bathroom", 4),
        ("bed", "BED-01", "bedroom", 11), ("store", "ST-01", "storage", 2),
    )
    review = review_ventilation(snapshot, {"ac_rooms": [{"room_id": "wc"}]}, run_id="run-1", spec_id="spec-1")
    assert review["mechanical_room_ids"] == ["kit"]
    assert review["conditioned_room_ids"] == ["wc"]
    assert review["hold_room_ids"] == ["bed"]
    assert review["rooms"][0]["min_flow_m3_h"] == 120.01
    assert review["rooms"][-1]["status"] == "EXEMPT"


@pytest.mark.parametrize("window_m, reason", [(2.4, "REVIEW_JOINED_ROOMS"), (1.2, "NO_OUTSIDE_OPENING")])
def test_room_joined_by_an_open_passage_shows_the_windows_of_the_group_and_stays_on_hold(window_m, reason):
    snapshot = _snapshot(("liv", "LIV-01", "living_room", 12), ("din", "DIN-01", "dining_room", 10),
                         ("hall", "HALL-01", "hallway", 4))
    _opening(snapshot, "liv", width=window_m)
    alone = _rows(snapshot)
    assert {rid: alone[rid]["reason"] for rid in ("din", "hall")} == dict.fromkeys(("din", "hall"), "NO_OUTSIDE_OPENING")
    _opening(snapshot, "din", subtype="cased_opening", width=1.6, height=2.2)
    snapshot["architecture_geometry"]["openings"][-1].update(opening_type="opening", connects_to_room_id="liv")
    rows = _rows(snapshot)
    assert {r["status"] for r in rows.values()} == {"HOLD"}
    assert rows["din"]["reason"] == reason and rows["hall"]["reason"] == "NO_OUTSIDE_OPENING"
    assert rows["din"]["joined"] == {
        "room_codes": ["DIN-01", "LIV-01"], "required_open_m2": 2.2, "upper_open_m2": window_m}
    assert "joined" not in rows["liv"] and rows["liv"] == alone["liv"]
