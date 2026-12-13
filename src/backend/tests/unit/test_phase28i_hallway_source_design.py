"""Real preliminary programs and CP-SAT, not a mocked placement engine."""
from copy import deepcopy
import json
import uuid

import pytest
from shapely.geometry import box

from app.services.brief_materialization import _plan_brief_stairs, _stair_reservations
from app.services.calculators.bounded_room_layout import BoundedLayoutInfeasible
from app.services.calculators.opening_layout import derive_preliminary_openings, evaluate_derived_circulation
from app.services.calculators.residential_site_program import select_site_room_program
from app.services.calculators.room_program import build_residential_room_program
from app.services.calculators.hallway_design_source import restore_hallway_design
from app.services.calculators.residential_site_program import HALLWAY_EXTENSION_RULE


def test_hallway_design_domain_matches_actual_room_schema():
    from app.models.bim_core import Room
    from app.services.calculators.room_program import ROOM_DIMENSION_DECIMAL_PLACES

    assert Room.__table__.c.width_m.type.scale == ROOM_DIMENSION_DECIMAL_PLACES
    assert Room.__table__.c.length_m.type.scale == ROOM_DIMENSION_DECIMAL_PLACES


def select_changed_program(*, allow_extension, overrides=None, allow_compact=True):
    program = build_residential_room_program(floor_count=2, bedroom_count=4,
        bathroom_count=3, car_count=1, dimension_overrides=overrides)
    stairs = _plan_brief_stairs({}, 2, 3.)
    before = deepcopy((program, stairs))
    result = select_site_room_program(program, bounds=(13.18, 19.345), variant="wet_core_left",
        reservations={n: _stair_reservations(stairs, n) for n in (1, 2)}, stair_plans=stairs,
        movable_stairs=True, allow_stair_reversal=True, allow_compact=allow_compact,
        allow_hallway_extension=allow_extension)
    assert (program, stairs) == before, "HALLWAY_DESIGN_MUTATED_CALLER_SOURCE"
    return result


def test_longer_hallway_is_real_bounded_disclosed_source_and_deterministic():
    selected = select_changed_program(allow_extension=True)
    assert selected == select_changed_program(allow_extension=True)
    hallway, = [row for floor in selected.program for row in floor if row["room_type"] == "hallway"]
    assert hallway["width_m"] == 1.2 and 4. < hallway["length_m"] <= 19.345
    assert "HALL-02" in selected.reason and "4m" in selected.reason
    assert f"{hallway['length_m']:g}m" in selected.reason and "preliminary" in selected.reason
    assert "SCAFFOLD-PRELIMINARY-HALLWAY-EXTENSION/1" in hallway["dimension_rule"]
    assert hallway["length_m"]*100 == pytest.approx(round(hallway["length_m"]*100), abs=1e-9)
    for layout, definitions in zip(selected.layouts, selected.program, strict=True):
        assert len(layout.rooms) == len(definitions)
        by_name = {row["name"]: row for row in definitions}
        polygons = []
        for room in layout.rooms:
            definition = by_name[room.name]
            assert (room.width, room.length, room.area_m2) == (
                definition["width_m"], definition["length_m"], definition["width_m"]*definition["length_m"])
            polygon = box(room.x, room.y, room.x+room.width, room.y+room.length)
            assert box(0, 0, 13.18, 19.345).covers(polygon)
            for other in polygons:
                assert polygon.intersection(other).area < 1e-8, "HALLWAY_OR_ROOM_OVERLAP"
            for shaft in layout.reservations:
                assert polygon.intersection(box(shaft.x, shaft.y, shaft.x+shaft.width,
                    shaft.y+shaft.length)).area < 1e-8, "HALLWAY_DESIGN_OVERLAPS_ACTUAL_STAIR"
            polygons.append(polygon)
        assert evaluate_derived_circulation(layout.rooms, derive_preliminary_openings(layout.rooms)).status == "complete"


def test_no_hallway_permission_keeps_original_infeasibility_visible():
    with pytest.raises(BoundedLayoutInfeasible, match="all finite preliminary profiles infeasible"):
        select_changed_program(allow_extension=False)


def test_explicit_hallway_length_is_not_extended_to_hide_failure():
    with pytest.raises(BoundedLayoutInfeasible, match="all finite preliminary profiles infeasible"):
        select_changed_program(allow_extension=True, overrides={"hallway": (1.2, 4.)})


def test_no_profile_change_permission_also_blocks_hallway_design():
    with pytest.raises(BoundedLayoutInfeasible, match="protected source blocks"):
        select_changed_program(allow_extension=True, allow_compact=False)


@pytest.fixture(scope="module")
def actual_hallway_record():
    selection = select_changed_program(allow_extension=True)
    spec_id = uuid.uuid4()
    return selection, spec_id, {"rule": HALLWAY_EXTENSION_RULE, "source_spec_id": str(spec_id),
        "profile_id": selection.profile_id, "rooms": list(selection.hallway_design)}


def test_structured_record_replays_exact_dimensions_without_mutating_source(actual_hallway_record):
    selection, spec_id, data = actual_hallway_record
    source = build_residential_room_program(floor_count=2, bedroom_count=4, bathroom_count=3, car_count=1)
    before = deepcopy((source, data))
    restored = restore_hallway_design(source, json.dumps(data), spec_id=spec_id, profile_id=selection.profile_id)
    assert restored == selection.program
    assert (source, data) == before


def test_revision_record_changes_only_verified_owner(actual_hallway_record):
    from app.services.calculators.hallway_design_source import rebind_hallway_design

    selection, source_id, record = actual_hallway_record
    original = deepcopy(record)
    target_id = uuid.uuid4()
    text = rebind_hallway_design(json.dumps(record), source_spec_id=source_id,
        target_spec_id=target_id, profile_id=selection.profile_id)
    assert json.loads(text) == {**record, "source_spec_id": str(target_id)}
    programme = build_residential_room_program(floor_count=2, bedroom_count=4, bathroom_count=3, car_count=1)
    assert restore_hallway_design(programme, text, spec_id=target_id, profile_id=selection.profile_id) == selection.program
    assert record == original
    with pytest.raises(ValueError, match="invalid recorded preliminary hallway design"):
        rebind_hallway_design(json.dumps(record), source_spec_id=uuid.uuid4(),
            target_spec_id=target_id, profile_id=selection.profile_id)
    corrupt = json.loads(text)
    corrupt["rooms"][0]["length_m"] += .0001
    with pytest.raises(ValueError, match="invalid recorded preliminary hallway design"):
        restore_hallway_design(programme, json.dumps(corrupt), spec_id=target_id, profile_id=selection.profile_id)


@pytest.mark.parametrize("edits,expected", [
    ({"electrical.phases": 3}, True),
    ({"engineering.pump_head_m": 24., "site.north_direction": 0.}, True),
    ({"site.front_orientation": "west"}, False),
    ({"engineering.wall_exterior_mm": 200.}, False),
    ({"solar.intent": "installed", "ev.enabled": True}, True),
    ({"program.layout_variant": "area_rows"}, True),
    ({"program.bedroom_count": 5}, False),
    ({"program.room_dimensions.hallway": [1.2, 4.]}, False),
    ({"site.plot_depth_m": 30.}, False),
    ({"engineering.floor_to_floor_m": 3.1}, False),
    ({"stair.rotation_deg": 90}, False),
    ({"roof.type": "gable"}, False),
])
def test_revision_source_carry_requires_unchanged_geometry_intent(edits, expected):
    from app.services.spec_service import _same_room_geometry_intent, deep_merge

    source = {"program": {"bedroom_count": 4, "bathroom_count": 3,
        "room_dimensions": {"hallway": [1.2, 5.66]}, "layout_variant": "wet_core_left"},
        "site": {"plot_width_m": 10., "plot_depth_m": 20.}, "engineering": {"floor_to_floor_m": 3.}}
    original = deepcopy(source)
    revision = deep_merge(source, edits)
    revised_original = deepcopy(revision)
    assert _same_room_geometry_intent(source, revision) is expected
    assert source == original and revision == revised_original


@pytest.mark.parametrize("corruption", ["foreign_spec", "profile", "rule", "room", "duplicate",
    "floor_bool", "nan_length", "bool_width", "precision", "schema_precision", "shrunk_length", "width", "explicit"])
def test_record_corruption_never_rewrites_the_program(actual_hallway_record, corruption):
    selection, spec_id, original = actual_hallway_record
    data = deepcopy(original)
    entry, = data["rooms"]
    source = build_residential_room_program(floor_count=2, bedroom_count=4, bathroom_count=3, car_count=1)
    if corruption == "foreign_spec":
        data["source_spec_id"] = str(uuid.uuid4())
    elif corruption == "profile":
        data["profile_id"] = "residential_preliminary"
    elif corruption == "rule":
        data["rule"] = "unknown"
    elif corruption == "room":
        entry["room_code"] = "BED-01"
    elif corruption == "duplicate":
        data["rooms"].append(deepcopy(entry))
    elif corruption == "floor_bool":
        entry["floor_number"] = True
    elif corruption == "nan_length":
        entry["length_m"] = float("nan")
    elif corruption == "bool_width":
        entry["width_m"] = True
    elif corruption == "precision":
        entry["length_m"] += .00001
    elif corruption == "schema_precision":
        entry["length_m"] += .0001
    elif corruption == "shrunk_length":
        entry["length_m"] = 3.9
    elif corruption == "width":
        entry["width_m"] = 1.19
    else:
        hallway, = [row for floor in source for row in floor if row["room_type"] == "hallway"]
        hallway["dimension_source"] = "brief"
    before = deepcopy(source)
    with pytest.raises(ValueError, match="invalid recorded preliminary hallway design"):
        restore_hallway_design(source, json.dumps(data), spec_id=spec_id, profile_id=selection.profile_id)
    assert source == before and original == actual_hallway_record[2]


def test_hallway_carry_distinguishes_parser_confidence_from_a_changed_source():
    from app.services.spec_service import _same_room_geometry_intent

    leaf = {"value": 20, "source": "user", "confidence": 0.8}
    original = {"program": {}, "site": {"plot_width_m": leaf}}
    incoming = deepcopy(original)
    incoming["site"]["plot_width_m"]["confidence"] = 0.86
    assert _same_room_geometry_intent(original, incoming)
    incoming["site"]["plot_width_m"]["source"] = "system_default"
    assert not _same_room_geometry_intent(original, incoming)
    assert leaf["confidence"] == 0.8 and leaf["source"] == "user"
