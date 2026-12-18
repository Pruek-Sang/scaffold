"""Unit tests for CP2 (#139) bounded auto room re-layout, HouseModelProposal, and sales RBAC."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.security.project_access import (
    AccessPolicy,
    _check_project_access,
    is_sales_member,
)
from app.services.bounded_relayout import (
    LayoutChangeRequest,
    default_company_layout_policy,
    solve_bounded_relayout,
    validate_house_model_proposal,
)


def test_muji_bounded_relayout_1_2_3_bedrooms_and_4br_infeasible() -> None:
    policy = default_company_layout_policy("SC-1F-MUJI", mirror_x=False)

    # 1 BR draft keeps BED-01, PARK-01, HALL-01, wet core locked
    r1 = solve_bounded_relayout(
        policy, LayoutChangeRequest(target_bedrooms=1, target_bathrooms=2, target_parking_count=1)
    )
    assert r1["status"] == "FEASIBLE"
    assert r1["area_summary"]["bedroom_count"] == 1
    assert r1["pricing_status"] == "DRAFT_UNPRICED_REQUIRES_DESIGN_RUN"
    assert r1["envelope_m"] == [10.5, 10.5]
    assert "BED-01" in r1["locked_room_codes"]

    # 2 BR matches exact fixed-frame-1217-v1 baseline with zero changed rooms
    r2 = solve_bounded_relayout(
        policy, LayoutChangeRequest(target_bedrooms=2, target_bathrooms=2, target_parking_count=1)
    )
    assert r2["status"] == "FEASIBLE"
    assert r2["changed_room_codes"] == []
    assert r2["area_summary"]["preview_interior_net_m2"] == pytest.approx(63.21)

    # 3 BR inside locked 10.50x10.50 frame meets Thai >=8.0 m2 & >=2.50 m clear width
    r3 = solve_bounded_relayout(
        policy, LayoutChangeRequest(target_bedrooms=3, target_bathrooms=2, target_parking_count=1)
    )
    assert r3["status"] == "FEASIBLE"
    assert r3["area_summary"]["bedroom_count"] == 3
    assert set(r3["added_room_codes"]) == {"BED-03", "LINK-01"}
    rooms3 = {r["room_code"]: r for r in r3["floors"][0]["rooms"]}
    assert rooms3["BED-03"]["net_area_m2"] >= 8.0
    assert min(rooms3["BED-03"]["width_m"], rooms3["BED-03"]["length_m"]) - 0.15 >= 2.50 - 1e-6
    assert rooms3["LINK-01"]["width_m"] - 0.15 >= 0.90 - 1e-6
    for locked_code in ("PARK-01", "BED-01", "HALL-01", "KIT-01", "UTL-01", "BATH-01", "BATH-02"):
        assert rooms3[locked_code]["locked"] is True
        assert rooms3[locked_code]["changed"] is False

    # 4 BR proves infeasible cleanly and preserves baseline without mutating frame
    r4 = solve_bounded_relayout(
        policy, LayoutChangeRequest(target_bedrooms=4, target_bathrooms=2, target_parking_count=1)
    )
    assert r4["status"] == "INFEASIBLE"
    assert r4["baseline_preserved"] is True
    assert r4["area_summary"]["bedroom_count"] == 2
    assert r4["infeasibility_reasons"]
    assert len(r4["escalation_options"]) >= 1


def test_hip_4br_baseline_and_5br_honest_infeasible() -> None:
    policy = default_company_layout_policy("SC-2F-HIP", mirror_x=False)

    # 4 BR baseline passes with honest warning on pre-existing tight BED-02 (6.98 m2)
    r4 = solve_bounded_relayout(
        policy, LayoutChangeRequest(target_bedrooms=4, target_bathrooms=3, target_parking_count=2)
    )
    assert r4["status"] == "FEASIBLE"
    assert r4["area_summary"]["bedroom_count"] == 4
    assert any("BED-02" in w for w in r4["warnings"])
    assert not r4["constraint_checks"]["thai_min_bedroom_8m2_2_5m"]
    assert r4["constraint_checks"]["independent_circulation"] is None

    # 5 BR inside locked 10.50x11.00 envelope (with locked TERR-02) is honestly proven INFEASIBLE by CP-SAT
    r5 = solve_bounded_relayout(
        policy, LayoutChangeRequest(target_bedrooms=5, target_bathrooms=3, target_parking_count=2)
    )
    assert r5["status"] == "INFEASIBLE"
    assert r5["baseline_preserved"] is True
    assert r5["area_summary"]["bedroom_count"] == 4
    assert any("CP-SAT infeasible" in msg for msg in r5["infeasibility_reasons"])
    assert any(opt["option_id"] == "hip_enclose_terrace_partial" for opt in r5["escalation_options"])


def test_relayout_rejects_locked_deletion_move_zone_type_and_step() -> None:
    policy = default_company_layout_policy("SC-1F-MUJI")
    request = LayoutChangeRequest(target_bedrooms=3)
    for code in ("DIN-01", "LIV-01", "MISSING"):
        rejected = solve_bounded_relayout(policy, request, extra_locked_room_codes=frozenset({code}))
        assert rejected["outcome"] == "POLICY_REJECTED"
        assert rejected["baseline_preserved"] and not rejected["changed_room_codes"]
        assert any(code in message for message in rejected["infeasibility_reasons"])
    for changes in ({"x_max_m": 5.0}, {"allowed_room_types": ["bedroom"]}, {"step_m": .4}):
        zone = policy.editable_zones[0].model_copy(update=changes)
        rejected = solve_bounded_relayout(policy.model_copy(update={"editable_zones": [zone]}), request)
        assert rejected["outcome"] == "POLICY_REJECTED"
        assert rejected["baseline_preserved"]


def test_relayout_does_not_accept_displaced_solver_result_or_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import bounded_relayout as module

    def displaced(rooms, **_kwargs):
        return [(rm.x + 0.2, rm.y) for rm in rooms]

    def unproven(*_args, **_kwargs):
        raise ValueError("unproven within finite search budget")

    for solve, expected in ((displaced, "POST_SOLVE_MISMATCH"), (unproven, "SOLVER_UNPROVEN")):
        monkeypatch.setattr(module, "place_fixed_rooms", solve)
        result = solve_bounded_relayout(default_company_layout_policy("SC-1F-MUJI"), LayoutChangeRequest(target_bedrooms=3))
        assert result["outcome"] == expected and result["status"] == "UNPROVEN"
        assert result["baseline_preserved"] and result["constraint_checks"]["locked_elements_preserved"] is None


def test_bounded_relayout_mirror_twice_roundtrip_and_fingerprints() -> None:
    pol_left = default_company_layout_policy("SC-1F-MUJI", mirror_x=False)
    pol_right = default_company_layout_policy("SC-1F-MUJI", mirror_x=True)
    req = LayoutChangeRequest(target_bedrooms=3, target_bathrooms=2, target_parking_count=1)

    left = solve_bounded_relayout(pol_left, req)
    right = solve_bounded_relayout(pol_right, req)
    back_to_left = solve_bounded_relayout(pol_left, req)

    assert left["status"] == right["status"] == back_to_left["status"] == "FEASIBLE"
    assert left["floors"] == back_to_left["floors"]
    assert left["source_fingerprint"] == back_to_left["source_fingerprint"]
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


def _approved_muji(bedrooms: int, mirror: bool) -> dict:
    preview = solve_bounded_relayout(
        default_company_layout_policy("SC-1F-MUJI", mirror_x=mirror),
        LayoutChangeRequest(target_bedrooms=bedrooms),
    )
    assert preview["status"] == "FEASIBLE"
    return {
        "schema": "scaffold.approved_layout/1", "archetype_id": "SC-1F-MUJI", "mirror_x": mirror,
        "frame_study": "fixed-frame-1217-v1", "bedroom_count": bedrooms, "bathroom_count": 2,
        "parking_count": 1, "floors": preview["floors"],
    }


def _select_muji(bedrooms: int, mirror: bool, approved: dict | None):
    from app.schemas.brief import PilotLayoutRequest
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.pilot_layout import approved_layout, pilot_selection

    pilot = PilotLayoutRequest(
        archetype_id="SC-1F-MUJI", catalog_version="1.0.1", area_policy="measured_preliminary",
        mirror_x=mirror, footprint_width_m=10.5, footprint_depth_m=10.5, frame_study="fixed-frame-1217-v1",
    )
    program = build_residential_room_program(
        floor_count=1, bedroom_count=bedrooms, bathroom_count=2, car_count=1,
    )
    return pilot_selection(
        pilot, program, (12.0, 15.0), (16.0, 22.0), 0.15, (1, bedrooms, 2, 1), None,
        approved=approved_layout({"brief_configuration": {"approved_layout": approved}}, pilot),
    )


@pytest.mark.parametrize("mirror", [False, True])
def test_approved_muji_rooms_replace_only_the_public_bay(mirror: bool) -> None:
    from copy import deepcopy

    from app.services.site_spec_fields import SiteInputError

    catalog = _select_muji(2, mirror, None)
    assert _select_muji(2, mirror, _approved_muji(2, mirror)) == catalog

    approved = _approved_muji(3, mirror)
    selected = _select_muji(3, mirror, approved)
    program = {row["room_code"]: row for row in selected.program[0]}
    assert {"BED-03", "LINK-01"} <= program.keys() and "DIN-01" not in program
    placed = [(r.x, r.y, r.width, r.length) for r in selected.layouts[0].rooms]
    expected = [(r["x_m"], r["y_m"], r["width_m"], r["length_m"]) for r in approved["floors"][0]["rooms"]]
    assert placed == [pytest.approx(row) for row in expected]

    with pytest.raises(SiteInputError, match="counts"):
        _select_muji(3, mirror, None)
    for code, change, reason in (
        ("BED-01", {"width_m": 3.0}, "locked"),
        ("LINK-01", {"width_m": 1.5}, "overlap"),
        ("BED-03", {"room_type": "study"}, "program"),
        ("BED-03", {"x_m": -1.0}, "invalid"),
    ):
        altered = deepcopy(approved)
        next(r for r in altered["floors"][0]["rooms"] if r["room_code"] == code).update(change)
        with pytest.raises(SiteInputError, match=reason):
            _select_muji(3, mirror, altered)
    with pytest.raises(SiteInputError, match="different pilot"):
        _select_muji(3, mirror, {**approved, "mirror_x": not mirror})


def test_three_bedroom_partition_clears_every_carport_window() -> None:
    from dataclasses import replace

    from app.services.calculators.opening_layout import derive_preliminary_openings
    from app.services.pilot_layout import _muji_parking_windows
    from app.services.site_spec_fields import SiteInputError

    base = _select_muji(2, False, None).layouts[0].rooms
    sample = next(o for o in derive_preliminary_openings(base) if o.opening_type == "window")
    rooms = _select_muji(3, False, _approved_muji(3, False)).layouts[0].rooms
    bedroom = next(r for r in rooms if r.name == "Bedroom 3")
    assert bedroom.y == 3.64
    assert (bedroom.width - 0.15) * (bedroom.length - 0.15) == pytest.approx(8.025)
    names = {r.room_id: r.name for r in rooms}
    windows = _muji_parking_windows(rooms, [], {}, sample)
    assert [names[w.room_id] for w in windows] == ["Living & Dining", "Bedroom 3", "Bedroom 3"]

    # The former Y=3.50 line must still fail the 0.20 m return.
    former = [
        replace(r, length=2.90) if r.room_type == "living_room"
        else replace(r, y=3.50, length=3.50) if r.name == "Bedroom 3" else r
        for r in rooms
    ]
    with pytest.raises(SiteInputError, match="parking wall"):
        _muji_parking_windows(former, [], {}, sample)
