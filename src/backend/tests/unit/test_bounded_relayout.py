"""Unit tests for CP2 (#139) bounded auto room re-layout, HouseModelProposal, and sales RBAC."""

from __future__ import annotations

import re
import uuid
from copy import deepcopy
from itertools import pairwise
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from shapely.geometry import LineString, box
from shapely.ops import linemerge

from app.security.project_access import (
    AccessPolicy,
    _check_project_access,
    is_sales_member,
)
from app.services.bounded_relayout import (
    LayoutChangeRequest,
    SourceLayoutMismatch,
    default_company_layout_policy,
    solve_bounded_relayout,
    validate_house_model_proposal,
)


# Door and window cuts by template position: room, connected room, subtype.
CUTS = {
    "SC-1F-MUJI": {1: [
        ("PARK-01", None, "vehicle_open_front"),
        ("LIV-01", None, "entry_single_swing"),
        ("LIV-01", None, "sliding"),
        ("LIV-01", "DIN-01", "cased_opening"),
        ("LIV-01", "PARK-01", "single_swing"),
        ("LIV-01", "BED-01", "single_swing"),
        ("LIV-01", "PARK-01", "fixed"),
        ("DIN-01", "PARK-01", "fixed"),
        ("DIN-01", "PARK-01", "fixed"),
        ("DIN-01", "HALL-01", "single_swing"),
        ("BED-01", None, "fixed_circular_infill"),
        ("BED-02", None, "sliding"),
        *((code, "HALL-01", "single_swing") for code in ("BED-02", "KIT-01", "UTL-01", "BATH-01", "BATH-02")),
    ]},
    "SC-2F-HIP": {1: [
        ("PARK-01", None, "vehicle_open_front"),
        ("PARK-01", None, "carport_open_side"),
        ("PARK-01", "LIV-01", "single_swing"),
        ("ENTRY-01", None, "entry_single_swing"),
        ("ENTRY-01", "LIV-01", "single_swing"),
        ("LIV-01", None, "stair_passage"),
        ("LIV-01", None, "sliding"),
        ("LIV-01", None, "sliding"),
        ("LIV-01", "DIN-01", "cased_opening"),
        ("LIV-01", "BED-01", "single_swing"),
        ("DIN-01", "KIT-01", "single_swing"),
        ("UTL-01", "KIT-01", "single_swing"),
        ("BATH-01", "UTL-01", "single_swing"),
        *((code, None, "sliding") for code in ("DIN-01", "BED-01", "KIT-01", "UTL-01", "BATH-01")),
    ], 2: [
        ("FOYER-02", None, "stair_passage"),
        ("TERR-02", None, "terrace_open_side"),
        ("TERR-02", None, "terrace_open_side"),
        ("FOYER-02", "LAND-02", "cased_opening"),
        ("LAND-02", "LINK-02", "cased_opening"),
        ("LINK-02", "HALL-02", "cased_opening"),
        ("HALL-02", "WET-HALL-02", "cased_opening"),
        ("LAND-02", "TERR-02", "single_swing"),
        ("LINK-02", "BED-02", "single_swing"),
        ("LINK-02", "BED-04", "single_swing"),
        ("HALL-02", "BED-03", "single_swing"),
        ("WET-HALL-02", "BATH-02", "single_swing"),
        ("WET-HALL-02", "BATH-03", "single_swing"),
        *((code, None, "sliding") for code in ("BED-02", "BED-03", "BED-04")),
    ]},
}
SWAPS = {"SC-1F-MUJI": ("LIV-01", "DIN-01"), "SC-2F-HIP": ("BED-02", "BED-03")}


def _cut_axis(rooms: dict, room: str, other: str | None) -> list[list[float]]:
    """Centre a 0.4 m opening on the longest wall the two rooms share, or on the open side."""
    edge = rooms[room].boundary
    if other is not None:
        edge = edge.intersection(rooms[other].boundary)
    else:
        for code, polygon in rooms.items():
            if code != room:
                edge = edge.difference(polygon.boundary)
    edge = linemerge(edge) if edge.geom_type == "MultiLineString" else edge
    legs = [LineString(leg) for part in getattr(edge, "geoms", [edge]) if part.length
            for leg in pairwise(part.coords)]
    leg = max(legs, key=lambda line: line.length)
    middle = leg.length / 2
    return [list(leg.interpolate(middle + step).coords[0]) for step in (-0.2, 0.2)]


def _ledger(preview: dict) -> dict:
    """Build the measured ledger a calculated run would hold for these rooms."""
    key = preview["archetype_id"]
    floors = []
    for floor in preview["floors"]:
        occupant = {r["slot_code"]: r["room_code"] for r in floor["rooms"]}
        # A calculated run rounds its axes, so neighbours share exact wall lines.
        polygons = {r["room_code"]: box(*(round(value, 4) for value in (
            r["x_m"], r["y_m"], r["x_m"] + r["width_m"], r["y_m"] + r["length_m"]))) for r in floor["rooms"]}
        row = {
            "floor_number": floor["floor_number"],
            "ffl_m": 0.2,
            "rooms": [{"code": r["room_code"], "room_id": r["room_id"], "axis_polygon_m": [
                list(point) for point in polygons[r["room_code"]].exterior.coords[:-1]]} for r in floor["rooms"]],
            "cuts": [{"opening_id": f"o{floor['floor_number']}-{index}", "wall_id": "w", "subtype": subtype,
                      "axis_m": _cut_axis(polygons, occupant[room], occupant.get(other)), "width_m": 0.4,
                      "sill_local_m": 0.0, "sill_wcs_m": 0.2, "head_wcs_m": 2.2,
                      "room": occupant[room], "connects_to": occupant.get(other)}
                     for index, (room, other, subtype) in enumerate(CUTS[key][floor["floor_number"]])],
        }
        if key == "SC-2F-HIP":
            row["stair"] = {"shaft_id": "s", "reservation_polygon_m": [[0, 0], [2.4, 0], [2.4, 4.1], [0, 4.1]]}
        floors.append(row)
    return {"archetype_id": key, "floors": floors}


def _swap(key: str, mirror: bool, pair: tuple[str, str] | None, source: dict | None = None, **kwargs) -> dict:
    policy = kwargs.pop("policy", None) or default_company_layout_policy(key, mirror_x=mirror)
    source = source or solve_bounded_relayout(policy, LayoutChangeRequest())
    return solve_bounded_relayout(
        policy, LayoutChangeRequest(swap=pair, source_run_id="run"), source_ledger=_ledger(source), **kwargs)


def _spans(preview: dict) -> dict[str, tuple[float, ...]]:
    return {r["room_code"]: tuple(r[k] for k in ("x_m", "y_m", "width_m", "length_m"))
            for f in preview["floors"] for r in f["rooms"]}


@pytest.mark.parametrize("mirror", [False, True])
@pytest.mark.parametrize(("key", "pair"), [
    ("SC-1F-MUJI", ("LIV-01", "DIN-01")),
    ("SC-2F-HIP", ("LIV-01", "DIN-01")),
    ("SC-2F-HIP", ("BED-02", "BED-03")),
    ("SC-2F-HIP", ("BED-02", "BED-04")),
    ("SC-2F-HIP", ("BED-03", "BED-04")),
])
def test_room_swap_exchanges_two_spans_and_swaps_back(key: str, pair: tuple[str, str], mirror: bool) -> None:
    first, second = pair
    source = _swap(key, mirror, None)
    swapped = _swap(key, mirror, (first, second), source)
    assert swapped["status"] == "FEASIBLE", swapped["infeasibility_reasons"]
    assert swapped["changed_room_codes"] == sorted((first, second))
    assert swapped["added_room_codes"] == swapped["removed_room_codes"] == []
    assert swapped["constraint_checks"]["independent_circulation"] is True
    before, after = _spans(source), _spans(swapped)
    assert after == {**before, first: before[second], second: before[first]}
    assert swapped["area_summary"]["delta_interior_net_m2"] == 0
    # MUJI: the dining room takes the front door and the living room loses its outside window.
    # HIP: the living room position has no outside window, so the dining room loses its own.
    notes = " ".join(swapped["warnings"])
    assert not re.search("[a-z]{3}", notes), notes
    assert ("ประตูหน้าบ้านเปิดเข้าห้องนี้" in notes, "ไม่มีหน้าต่างออกสู่ภายนอก" in notes) == (
        key == "SC-1F-MUJI", "LIV-01" in pair)

    back = _swap(key, mirror, (second, first), swapped)
    assert back["status"] == "FEASIBLE", back["infeasibility_reasons"]
    assert _spans(back) == before
    assert all(r["slot_code"] == r["room_code"] for f in back["floors"] for r in f["rooms"])


@pytest.mark.parametrize(("key", "pair", "reason"), [
    pytest.param("SC-1F-MUJI", ("DIN-01", "BED-02"), "ไม่ผ่านห้องส่วนตัว", id="muji-no-public-way"),
    pytest.param("SC-1F-MUJI", ("LIV-01", "BED-02"), "ประตูหน้าบ้าน", id="muji-entry-into-bedroom"),
    pytest.param("SC-1F-MUJI", ("KIT-01", "DIN-01"), "ห้องนี้ล็อกไว้", id="muji-locked"),
    pytest.param("SC-1F-MUJI", ("LIV-01", "LIV-01"), "ห้องที่ต่างกันสองห้อง", id="muji-same-room"),
    pytest.param("SC-1F-MUJI", ("LIV-01", "BED-09"), "ไม่พบรหัสห้อง BED-09", id="muji-unknown"),
    pytest.param("SC-2F-HIP", ("BED-02", "BATH-03"), "ห้องนี้ล็อกไว้", id="hip-locked"),
    pytest.param("SC-2F-HIP", ("BED-01", "BED-02"), "อยู่คนละชั้น", id="hip-other-floor"),
])
def test_invalid_swap_gives_a_reason_and_keeps_the_source(key: str, pair: tuple[str, str], reason: str) -> None:
    for mirror in (False, True):
        source = _swap(key, mirror, None)
        rejected = _swap(key, mirror, pair, source)
        assert rejected["status"] == "INFEASIBLE" and rejected["baseline_preserved"]
        assert any(reason in text for text in rejected["infeasibility_reasons"]), rejected["infeasibility_reasons"]
        # The reviewer reads these lines in the Studio. Only room codes stay in Latin letters.
        assert not re.search("[a-z]{3}", " ".join(rejected["infeasibility_reasons"])), rejected["infeasibility_reasons"]
        assert _spans(rejected) == _spans(source) and not rejected["changed_room_codes"]
        assert "escalation_options" not in rejected


def test_hip_floor_two_keeps_bedroom_and_landing_sizes() -> None:
    from app.services.pilot_layout import canonical_hip_spans

    _, upper = canonical_hip_spans(10.35, 10.85, 5.8, 5.8, (2.52, 4.24))
    clear = {row[0]: (round(row[5] - row[3] - 0.15, 4), round(row[6] - row[4] - 0.15, 4)) for row in upper}
    for code in ("BED-02", "BED-03", "BED-04"):
        assert min(clear[code]) >= 2.50 and clear[code][0] * clear[code][1] >= 8.0, (code, clear[code])
    for row in upper:
        if row[2] == "hallway":
            assert min(clear[row[0]]) >= 1.00, (row[0], clear[row[0]])


@pytest.mark.parametrize("change", [
    {"axis_m": [[0.5, 0.5], [0.9, 0.5]]},
    {"width_m": 0.9},
    {"sill_local_m": 0.4},
    {"head_wcs_m": 0.1},
    {"subtype": "sliding"},
    {"opening_id": "o1-1"},
    {"wall_id": ""},
])
@pytest.mark.parametrize("key", ["SC-1F-MUJI", "SC-2F-HIP"])
def test_source_openings_are_checked_one_by_one(key: str, change: dict) -> None:
    policy = default_company_layout_policy(key)
    ledger = _ledger(_swap(key, False, None))
    request = LayoutChangeRequest(source_run_id="run")
    assert solve_bounded_relayout(policy, request, source_ledger=ledger)["status"] == "FEASIBLE"
    altered = deepcopy(ledger)
    altered["floors"][0]["cuts"][0].update(change)
    with pytest.raises(SourceLayoutMismatch, match="locked openings"):
        solve_bounded_relayout(policy, request, source_ledger=altered)


def test_room_counts_stay_locked_and_swap_needs_a_source_run() -> None:
    for key, own in (("SC-1F-MUJI", 2), ("SC-2F-HIP", 4)):
        policy = default_company_layout_policy(key)
        same = solve_bounded_relayout(policy, LayoutChangeRequest(target_bedrooms=own))
        assert same["status"] == "FEASIBLE" and same["changed_room_codes"] == []
        for other in (own - 1, own + 1):
            result = solve_bounded_relayout(policy, LayoutChangeRequest(target_bedrooms=other))
            assert result["outcome"] == "POLICY_REJECTED" and result["baseline_preserved"]
            assert result["area_summary"]["bedroom_count"] == own
            assert "escalation_options" not in result
        with pytest.raises(SourceLayoutMismatch, match="calculated source run"):
            solve_bounded_relayout(policy, LayoutChangeRequest(swap=SWAPS[key]))


def test_relayout_rejects_locked_zone_and_type() -> None:
    policy = default_company_layout_policy("SC-1F-MUJI")
    pair = SWAPS["SC-1F-MUJI"]
    for code in ("DIN-01", "LIV-01", "MISSING"):
        rejected = _swap("SC-1F-MUJI", False, pair, extra_locked_room_codes=frozenset({code}))
        assert rejected["outcome"] == "POLICY_REJECTED"
        assert rejected["baseline_preserved"] and not rejected["changed_room_codes"]
        assert any(code in message for message in rejected["infeasibility_reasons"])
    for changes in ({"x_max_m": 5.0}, {"allowed_room_types": ["bedroom"]}):
        zone = policy.editable_zones[0].model_copy(update=changes)
        rejected = _swap("SC-1F-MUJI", False, pair, policy=policy.model_copy(update={"editable_zones": [zone]}))
        assert rejected["outcome"] == "POLICY_REJECTED"
        assert rejected["baseline_preserved"]


def test_relayout_does_not_accept_displaced_solver_result_or_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import bounded_relayout as module

    def displaced(rooms, **_kwargs):
        return [(rm.x + 0.2, rm.y) for rm in rooms]

    def unproven(*_args, **_kwargs):
        raise ValueError("unproven within finite search budget")

    source = _swap("SC-1F-MUJI", False, None)
    for solve, expected in ((displaced, "POST_SOLVE_MISMATCH"), (unproven, "SOLVER_UNPROVEN")):
        monkeypatch.setattr(module, "place_fixed_rooms", solve)
        result = _swap("SC-1F-MUJI", False, SWAPS["SC-1F-MUJI"], source)
        assert result["outcome"] == expected and result["status"] == "UNPROVEN"
        assert result["baseline_preserved"] and result["constraint_checks"]["locked_elements_preserved"] is None


def test_bounded_relayout_mirror_twice_roundtrip_and_fingerprints() -> None:
    pair = SWAPS["SC-1F-MUJI"]
    left, right, again = (_swap("SC-1F-MUJI", mirror, pair) for mirror in (False, True, False))

    assert left["status"] == right["status"] == again["status"] == "FEASIBLE"
    assert left["floors"] == again["floors"]
    assert left["source_fingerprint"] == again["source_fingerprint"]
    assert left["source_fingerprint"] != right["source_fingerprint"]
    assert left["area_summary"] == right["area_summary"]

    l_rooms = {r["room_code"]: r for r in left["floors"][0]["rooms"]}
    r_rooms = {r["room_code"]: r for r in right["floors"][0]["rooms"]}
    assert set(l_rooms) == set(r_rooms)
    for code in l_rooms:
        assert l_rooms[code]["room_id"] == r_rooms[code]["room_id"]
        assert l_rooms[code]["width_m"] == pytest.approx(r_rooms[code]["width_m"])
        assert l_rooms[code]["length_m"] == pytest.approx(r_rooms[code]["length_m"])
        assert l_rooms[code]["x_m"] + l_rooms[code]["width_m"] + r_rooms[code]["x_m"] == pytest.approx(10.35)


def test_house_model_proposal_validation_complete_incomplete_wrong_unit_and_conflict() -> None:
    valid_raw = {
        "schema": "scaffold.house_model_proposal/1",
        "units": "m",
        "coordinate_system": "WCS_Z_UP",
        "storeys": 1,
        "envelope_width_m": 10.5,
        "envelope_depth_m": 10.5,
        "roof_family": "gable",
        "source_images": ["/archetypes/v2/SC-1F-MUJI_cover.png"],
        "rooms": [
            {
                "id": "rm-1", "floor_number": 1, "room_code": "LIV-01", "room_type": "living_room",
                "x_m": 3.3, "y_m": 0.6, "width_m": 3.75, "length_m": 3.2,
                "source_image_ref": "00_catalog_cover", "confidence": 0.85, "certainty": "inferred",
            }
        ],
        "walls": [
            {
                "id": "w-1", "floor_number": 1, "start_m": [3.3, 0.6], "end_m": [7.05, 0.6],
                "thickness_m": 0.15, "height_m": 2.95, "is_exterior": True,
            }
        ],
        "openings": [
            {
                "id": "op-1", "host_wall_id": "w-1", "opening_type": "door",
                "width_m": 0.9, "height_m": 2.1, "sill_height_m": 0.0,
            }
        ],
    }
    ok = validate_house_model_proposal(valid_raw, confirmed_envelope_m=(10.5, 10.5))
    assert ok["status"] == "VALID_PRELIMINARY_PROPOSAL"
    assert ok["engineering_approved"] is False
    assert ok["overwrites_confirmed"] is False
    assert ok["inferred_room_codes"] == ["LIV-01"]

    # Incomplete draft (missing rooms, walls, source_images)
    incomplete = validate_house_model_proposal({
        "schema": "scaffold.house_model_proposal/1",
        "units": "m",
        "coordinate_system": "WCS_Z_UP",
        "storeys": 1,
        "envelope_width_m": 10.5,
        "envelope_depth_m": 10.5,
    })
    assert incomplete["status"] == "INCOMPLETE_DRAFT"
    assert set(incomplete["missing_fields"]) == {"rooms", "walls", "source_images"}

    # Wrong unit ("mm") rejected strictly
    with pytest.raises(ValidationError):
        validate_house_model_proposal({**valid_raw, "units": "mm"})

    # Conflicting envelope + orphan opening never overwrite confirmed values
    conflict = validate_house_model_proposal(
        {
            **valid_raw,
            "envelope_width_m": 12.0,
            "openings": [{**valid_raw["openings"][0], "host_wall_id": "missing-wall"}],
        },
        confirmed_envelope_m=(10.5, 10.5),
    )
    assert conflict["status"] == "CONFLICT_RETAIN_CONFIRMED"
    assert conflict["overwrites_confirmed"] is False
    assert len(conflict["conflicts"]) == 2


def test_project_access_sales_member_rbac_unit() -> None:
    owner_id = uuid.uuid4()
    editor_id = uuid.uuid4()
    sales_id = uuid.uuid4()
    outsider_id = uuid.uuid4()

    project = SimpleNamespace(
        owner_id=owner_id,
        members=[
            SimpleNamespace(user_id=editor_id, role="editor"),
            SimpleNamespace(user_id=sales_id, role="sales"),
        ],
    )
    owner = SimpleNamespace(id=owner_id)
    editor = SimpleNamespace(id=editor_id)
    sales = SimpleNamespace(id=sales_id)
    outsider = SimpleNamespace(id=outsider_id)

    assert _check_project_access(project, owner, AccessPolicy.READ) is True
    assert _check_project_access(project, owner, AccessPolicy.WRITE) is True
    assert _check_project_access(project, owner, AccessPolicy.OWNER_ONLY) is True
    assert is_sales_member(project, owner) is False

    # Existing non-sales member preserves READ & WRITE backward compatibility
    assert _check_project_access(project, editor, AccessPolicy.READ) is True
    assert _check_project_access(project, editor, AccessPolicy.WRITE) is True
    assert _check_project_access(project, editor, AccessPolicy.OWNER_ONLY) is False
    assert is_sales_member(project, editor) is False

    # Sales member can READ (and call layout-preview) but is DENIED WRITE (403)
    assert _check_project_access(project, sales, AccessPolicy.READ) is True
    assert _check_project_access(project, sales, AccessPolicy.WRITE) is False
    assert _check_project_access(project, sales, AccessPolicy.OWNER_ONLY) is False
    assert is_sales_member(project, sales) is True

    # Outsider has no access (404)
    assert _check_project_access(project, outsider, AccessPolicy.READ) is False
    assert _check_project_access(project, outsider, AccessPolicy.WRITE) is False


def _select_muji(mirror: bool, approved: dict | None):
    from app.schemas.brief import PilotLayoutRequest
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.pilot_layout import approved_layout, pilot_selection

    pilot = PilotLayoutRequest(
        archetype_id="SC-1F-MUJI", catalog_version="1.0.1", area_policy="measured_preliminary",
        mirror_x=mirror, footprint_width_m=10.5, footprint_depth_m=10.5, frame_study="fixed-frame-1217-v1",
    )
    program = build_residential_room_program(
        floor_count=1, bedroom_count=2, bathroom_count=2, car_count=1,
    )
    spec = {"brief_configuration": {"approved_layout": approved}}
    return pilot, spec, pilot_selection(
        pilot, program, (12.0, 15.0), (16.0, 22.0), 0.15, (1, 2, 2, 1), None,
        approved=approved_layout(spec, pilot),
    )


@pytest.mark.parametrize("mirror", [False, True])
def test_approved_swap_keeps_every_wall_and_opening(mirror: bool) -> None:
    from app.services.calculators.opening_layout import derive_preliminary_openings
    from app.services.pilot_layout import slot_layouts
    from app.services.site_spec_fields import SiteInputError

    first, second = SWAPS["SC-1F-MUJI"]
    approved = {
        "schema": "scaffold.approved_layout/1", "archetype_id": "SC-1F-MUJI", "mirror_x": mirror,
        "frame_study": "fixed-frame-1217-v1", "floors": _swap("SC-1F-MUJI", mirror, (first, second))["floors"],
    }
    catalog = _select_muji(mirror, None)[2]
    pilot, spec, selected = _select_muji(mirror, approved)
    rooms, moved = catalog.layouts[0].rooms, selected.layouts[0].rooms
    floor_id = rooms[0].floor_id
    codes = {uuid.uuid5(floor_id, code): code for code in _spans(approved)}

    def spans(rows):
        return {codes[r.room_id]: (r.x, r.y, r.width, r.length) for r in rows}

    before = spans(rooms)
    assert spans(moved) == {**before, first: before[second], second: before[first]}

    def physical(rows):
        at = {r.room_id: (r.x, r.y) for r in rows}
        return sorted(
            [str(v) for v in (at[o.room_id], at.get(o.connects_to_room_id), o.wall_order, o.opening_type,
                              o.opening_subtype, o.width_m, o.height_m, o.sill_height_m, o.position_along_wall_m)]
            for o in derive_preliminary_openings(rows))

    assert physical(slot_layouts(spec, pilot, 1, moved, codes)) == physical(rooms)

    for code, change in (
        ("BED-01", {"width_m": 3.0}),
        (first, {"slot_code": first}),
        (second, {"room_type": "study"}),
        (second, {"room_code": "BED-03"}),
    ):
        altered = deepcopy(approved)
        next(r for r in altered["floors"][0]["rooms"] if r["room_code"] == code).update(change)
        with pytest.raises(SiteInputError, match="missing or invalid"):
            _select_muji(mirror, altered)
    short = deepcopy(approved)
    short["floors"][0]["rooms"].pop()
    with pytest.raises(SiteInputError, match="existing rooms only"):
        _select_muji(mirror, short)
    with pytest.raises(SiteInputError, match="different pilot"):
        _select_muji(mirror, {**approved, "mirror_x": not mirror})
