"""Real retained routing source: exact masks, bounded work and unchanged CAD."""
import cProfile
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

import pytest
import pytest_asyncio
from ezdxf import bbox
from ezdxf.lldxf.tagger import ascii_tags_loader
from ezdxf.lldxf.tags import group_tags
from ezdxf.lldxf.tagwriter import TagCollector, TagWriter
import ezdxf
from shapely.affinity import rotate
from shapely.geometry import box

from app.services.generators import orthogonal_annotation_route as routing
from app.services.generators.base import GeneratorInput
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.cad_export_metadata import serialize_cad_document
from app.services.generators.drawing_set_model import build_drawing_set_model, drawing_set_semantic_hash
from app.services.generators.dxf_generator import DXFGenerator
from tests.helpers.archived_foundation_defects import assert_archived_foundation_defects
from tests.helpers.historical_architecture_raw import (
    assert_architecture_raw_migration, assert_retained_raw_records,
)
from tests.helpers.historical_electrical_raw import assert_electrical_raw_migration
from tests.helpers.historical_floor_raw import assert_floor_raw_migration, assert_legacy_auxiliary_translation
from tests.helpers.report_rcp_cad import data


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_e201_actual_budget_source_20261107.zip"

REVISED_DISCIPLINE_FIXTURE = FIXTURE.with_name("phase28i_e201_revised_discipline_dxf_reference_20261201.zip")
REVISED_DISCIPLINES = {"A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf", "S-STRUCTURAL-PRELIM.dxf"}


@pytest.fixture(scope="module")
def retained_discipline_records(captured_source):
    record, members, _domains = captured_source
    sealed = REVISED_DISCIPLINE_FIXTURE.read_bytes()
    assert sha256(sealed).hexdigest() == "7884c7883e8603b7e480393a2914b872ef1b03ec7250d81c60422b524bcb89c0"
    with ZipFile(io.BytesIO(sealed)) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        assert set(archive.namelist()) == {"provenance.json", *REVISED_DISCIPLINES}
        assert set(provenance["members_sha256"]) == REVISED_DISCIPLINES
        assert provenance["schema"] == "scaffold.phase28i.revised_retained_dxf_reference/1"
        assert provenance["scope"] == "LOCAL_REPLAY_OF_RETAINED_API_SOURCE"
        assert provenance["source_fixture_sha256"] == sha256(FIXTURE.read_bytes()).hexdigest()
        assert provenance["source_input_sha256"] == sha256(members["source-input.json"]).hexdigest()
        assert provenance["source_export_id"] == record["reference_export_id"]
        drawings = {name: archive.read(name) for name in REVISED_DISCIPLINES}
    assert {name: sha256(body).hexdigest() for name, body in drawings.items()} == provenance["members_sha256"]
    return {name: _content_with_unordered_class_metadata(body) for name, body in drawings.items()}


@pytest.fixture(scope="module")
def captured_source():
    original = FIXTURE.read_bytes()
    assert sha256(original).hexdigest() == "e5d282f573a4357212f26cc9b213741380f223d7fa2134433e581681f9c7a88f"
    with ZipFile(io.BytesIO(original)) as archive:
        record = json.loads(archive.read("provenance.json"))
        assert set(archive.namelist()) == {*record["members_sha256"], "provenance.json"}
        members = {name: archive.read(name) for name in record["members_sha256"]}
    assert {name: sha256(body).hexdigest() for name, body in members.items()} == record["members_sha256"]
    assert record["scope"] == "REAL_LOCAL_API_SOURCE_AFTER_EXCEPTION_AND_SUCCESSFUL_ENGINE_REPLAY_NOT_CLOUD"
    capture = json.loads(members["failure-context.json"])
    domain = json.loads(members["preferred-hint-domain.json"])
    assert capture["source_sha256"] == domain["source_sha256"] == sha256(members["source-input.json"]).hexdigest()
    assert domain["capture_sha256"] == sha256(members["failure-context.json"]).hexdigest()
    assert "E-201:" in capture["error"] and "search_inconclusive=True" in capture["error"]
    assert domain["requests"] == 45 and domain["independently_clear_hints"] == 3195
    domains = tuple(tuple(tuple(tuple(point) for point in route) for route in group)
                    for group in domain["preferred_hint_domains"])
    assert len(domains) == 45 and sum(map(len, domains)) == 3195
    assert routing.AnnotationSearchBudget().max_expansions == 3_800_000
    assert routing.AnnotationSearchBudget().timeout_seconds == 64.
    return record, members, domains


@pytest.fixture(scope="module")
def actual_hint_work(captured_source):
    _, members, _ = captured_source
    capture = json.loads(members["failure-context.json"])
    frame = next(row for row in capture["frames"] if row["function"] == "route_orthogonal_annotations")
    simple_code = routing._route_is_simple.__code__
    clear_code = routing._FixedInkIndex.clear.__code__
    sorts = Counter()
    counters = Counter()

    def observe(current, event, value):
        parent = current.f_back
        if event == "call" and current.f_code is simple_code and parent.f_code.co_name == "clear_hint":
            counters["simple_checks"] += 1
        elif event == "return" and current.f_code is clear_code and parent.f_code.co_name == "clear_hint":
            counters["ink_clear"] += value is True
        elif (event == "c_call" and value is sorted
              and current.f_code.co_name.endswith("axis_interval_index")
              and current.f_code.co_filename == routing._axis_interval_index.__code__.co_filename):
            sorts[tuple(current.f_locals["intervals"])] += 1

    assert sys.getprofile() is None, "Do not replace an existing diagnostic observer"
    budget = routing.AnnotationSearchBudget()
    output = []
    sys.setprofile(observe)
    try:
        for row in frame["requests"]:
            circles = tuple(routing.CircularAnnotationObstacle(tuple(c["center"]), c["radius"], c["clearance_mm"])
                            for c in row["circular_obstacles"])
            source = row["source_outline"]
            outline = routing.CircularAnnotationSource(tuple(source["center"]), source["radius"]) if source else None
            for raw_anchor in row["anchors"]:
                anchor = tuple(raw_anchor)
                for raw_start, raw_landing in ((row["landing_start"], row["landing"]), *row["alternative_landings"]):
                    start, landing = tuple(raw_start), tuple(raw_landing)
                    hints = routing.horizontal_landing_route_hints(anchor, start, landing,
                        bounds=tuple(frame["options"]["bounds"]), obstacles=tuple(map(tuple, row["obstacles"])),
                        circular_obstacles=circles, clearance_mm=frame["options"]["clearance_mm"],
                        search_budget=budget, source_id=row["source_id"], source_outline=outline)
                    output.append((row["source_id"], anchor, start, landing, hints))
    finally:
        sys.setprofile(None)
    assert len(frame["requests"]) == 45 and len(output) == 111
    assert sum(len(row[-1]) for row in output) == 319
    assert sha256(json.dumps(output, separators=(",", ":")).encode()).hexdigest() == (
        "c7891cca7565387e9b5b53bc5dff7c9bd2c97f08aa611413286bd21f00716572")
    assert budget.max_expansions == 3_800_000 and budget.timeout_seconds == 64. and budget.expansions == 0
    report = {**counters, "interval_sorts": sum(sorts.values()), "distinct_interval_inputs": len(sorts)}
    print(json.dumps(report))
    return report


def test_actual_blocked_hint_ink_is_pruned_before_expensive_path_shape(actual_hint_work):
    assert actual_hint_work["simple_checks"] <= actual_hint_work["ink_clear"], (
        "ACTUAL_HINT_SHAPE_WORK_BEFORE_EXACT_FIXED_INK_PRUNING", actual_hint_work)


def test_actual_identical_closed_interval_unions_are_not_repeatedly_sorted(actual_hint_work):
    assert actual_hint_work["interval_sorts"] <= actual_hint_work["distinct_interval_inputs"], (
        "ACTUAL_HINT_DUPLICATE_IMMUTABLE_INTERVAL_SORTING", actual_hint_work)


def test_actual_single_axis_source_legs_do_not_expand_a_visibility_grid(captured_source):
    _, members, domains = captured_source
    capture = json.loads(members["failure-context.json"])
    frame = next(row for row in capture["frames"] if row["function"] == "route_orthogonal_annotations")
    measurements = []
    for row, paths in zip(frame["requests"], domains, strict=True):
        if not paths:
            continue
        start, landing = paths[0][:2]
        assert start in tuple(map(tuple, row["anchors"])) and start != landing
        assert start[0] == landing[0] or start[1] == landing[1]
        circles = tuple(routing.CircularAnnotationObstacle(tuple(c["center"]), c["radius"], c["clearance_mm"])
                        for c in row["circular_obstacles"])
        outline = row["source_outline"]
        source = routing.CircularAnnotationSource(tuple(outline["center"]), outline["radius"]) if outline else None
        budget = routing.AnnotationSearchBudget()
        result = routing.route_orthogonal_annotation((start,), landing,
            bounds=tuple(frame["options"]["bounds"]), obstacles=tuple(map(tuple, row["obstacles"])),
            circular_obstacles=circles, source_outline=source,
            clearance_mm=frame["options"]["clearance_mm"], search_budget=budget, source_id=row["source_id"])
        assert result == (start, landing), ("ACTUAL_STRAIGHT_SOURCE_LEG_GEOMETRY_CHANGED", row["source_id"], result)
        measurements.append((row["source_id"], budget.expansions))
    assert len(measurements) == 39
    assert all(count == 0 for _, count in measurements), (
        "ACTUAL_UNBLOCKED_SINGLE_AXIS_LEG_UNNECESSARY_VISIBILITY_EXPANSIONS", measurements)


@pytest.mark.parametrize("ink", ["rectangle", "circle", "parallel_leader"])
def test_single_axis_shortcut_cannot_ignore_blocking_ink(ink):
    from shapely.geometry import LineString, Point, box

    obstacles = ((4., -1., 6., 1.),) if ink == "rectangle" else ()
    circles = (routing.CircularAnnotationObstacle((5., 0.), 1., .5),) if ink == "circle" else ()
    parallel = ((3., 0., 7., 0.),) if ink == "parallel_leader" else ()
    budget = routing.AnnotationSearchBudget()
    path = routing.route_orthogonal_annotation(((0., 0.),), (10., 0.),
        bounds=(-5., -5., 15., 10.), obstacles=obstacles, circular_obstacles=circles,
        parallel_obstacles=parallel, parallel_clearance_mm=.5, search_budget=budget)
    assert path is not None and path != ((0., 0.), (10., 0.))
    assert path[0] == (0., 0.) and path[-1] == (10., 0.) and budget.expansions > 0
    line = LineString(path)
    assert line.is_simple
    assert all(a != b and (a[0] == b[0] or a[1] == b[1]) for a, b in zip(path, path[1:]))
    if ink == "rectangle":
        assert not line.intersects(box(3., -2., 7., 2.))
    elif ink == "circle":
        assert line.distance(Point(5., 0.)) > 1.5
    else:
        for a, b in zip(path, path[1:]):
            if a[1] == b[1] and min(max(a[0], b[0]), 7.) > max(min(a[0], b[0]), 3.):
                assert abs(a[1]) >= .5


def test_actual_hint_conflict_masks_do_not_repeat_identical_owned_ink(captured_source):
    record, _members, domains = captured_source
    profiler = cProfile.Profile()
    profiler.enable()
    conflicts = routing._candidate_route_conflicts(domains, 1., allow_leader_crossings=True,
                                                  leader_trunk_tolerance_mm=.5)
    profiler.disable()
    matrix = json.dumps(sorted((*key, value) for key, value in conflicts.items()), separators=(",", ":")).encode()
    assert len(conflicts) == record["mask_keys"] == 140580
    assert sum(bool(value) for value in conflicts.values()) == record["nonzero_masks"] == 8354
    assert sha256(matrix).hexdigest() == record["conflict_masks_sha256"]
    for (owner, option, other), bits in conflicts.items():
        assert bits >= 0 and bits.bit_length() <= len(domains[other])
        while bits:
            bit = bits & -bits
            assert conflicts[other, bit.bit_length()-1, owner] & (1 << option)
            bits ^= bit
    calls = sum(row.callcount for row in profiler.getstats() if row.code == routing._shared_leader_trunk.__code__)
    assert calls <= record["unique_owned_pair_bound"], (
        "E201_DUPLICATE_OWNED_INK_WORK", calls, record["unique_owned_pair_bound"],
        "actual preferred-hint subdomain only; all original option bits must remain identical")


def test_actual_static_path_does_not_sort_float_endpoints_on_every_revisit(captured_source):
    _record, members, _domains = captured_source
    capture = json.loads(members["failure-context.json"])
    frame = next(f for f in capture["frames"] if f["function"] == "route_orthogonal_annotations")
    row = frame["requests"][30]
    assert row["source_id"] == "b2834154-d7c5-5df3-bb34-14544fad6a0c"
    circles = tuple(sorted((routing.CircularAnnotationObstacle(tuple(c["center"]), c["radius"], c["clearance_mm"])
                            for c in row["circular_obstacles"]),
                           key=lambda c: (c.center, c.radius, c.clearance(1.))))
    outline = row["source_outline"]
    outline = routing.CircularAnnotationSource(tuple(outline["center"]), outline["radius"]) if outline else None
    budget = routing.AnnotationSearchBudget()
    profiler = cProfile.Profile()
    profiler.enable()
    try:
        route = routing.route_orthogonal_annotation(
            tuple(tuple(p) for p in row["anchors"]), tuple(row["landing_start"]),
            bounds=tuple(frame["options"]["bounds"]),
            obstacles=tuple(sorted({tuple(b) for b in row["obstacles"]})),
            clearance_mm=frame["options"]["clearance_mm"], circular_obstacles=circles,
            source_outline=outline, landing_exit=tuple(row["landing"]),
            goal_directed_ties=True, search_budget=budget, source_id=row["source_id"],
        )
    finally:
        profiler.disable()
    assert budget.expansions == 17732
    assert route == ((300.63635714285715, 215.69371428571426),
                     (301.7863571428571, 215.69371428571426),
                     (301.7863571428571, 187.5927142857143),
                     (408.1493571428571, 187.5927142857143),
                     (408.1493571428571, 185.21642857142842))
    assert routing._source_route_clear(route, outline)
    assert routing._route_is_clear(route, row["obstacles"], frame["options"]["clearance_mm"], circles)
    stats = profiler.getstats()
    evaluations = sum(s.callcount for s in stats if not isinstance(s.code, str)
                      and s.code.co_qualname == "route_orthogonal_annotation.<locals>.clear_edge")
    sorts = sum(s.callcount for s in stats if s.code == "<built-in method builtins.sorted>")
    assert evaluations == 29230
    assert sorts <= 2*evaluations + 2000, (
        "E201_REPEATED_STATIC_EDGE_KEY_WORK", sorts, evaluations,
        "Allow two endpoint-axis sorts per geometry evaluation plus static indexing; "
        "do not re-sort floating-point endpoints on every A* revisit")


def _segments(route):
    return [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
            for a, b in zip(route, route[1:]) if math.dist(a, b) > .01]


def _class_keys(body):
    return [(next(tag.value for tag in group if tag.code == 1),
             next(tag.value for tag in group if tag.code == 2))
            for group in group_tags(ascii_tags_loader(io.StringIO(body.decode("utf-8-sig"))))
            if group[0].value == "CLASS"]


def _class_records(body):
    return tuple(sorted(tuple((tag.code, tag.value) for tag in group)
                        for group in group_tags(ascii_tags_loader(io.StringIO(body.decode("utf-8-sig"))))
                        if group[0].value == "CLASS"))


def _content_with_unordered_class_metadata(body):
    groups = []
    records = []
    name = header = None
    for group in group_tags(ascii_tags_loader(io.StringIO(body.decode("utf-8-sig")))):
        if group[0].value == "SECTION":
            assert name is None
            name = group[1].value
        if name == "HEADER":
            adjusted = []
            for tag in group:
                if tag.code == 9:
                    header = tag.value
                adjusted.append((tag.code, "CONTENT_DERIVED_GUID" if tag.code == 2
                                 and header in {"$FINGERPRINTGUID", "$VERSIONGUID"} else tag.value))
            groups.append(tuple(adjusted))
        elif name == "CLASSES" and group[0].value == "CLASS":
            records.append(tuple((tag.code, tag.value) for tag in group))
        else:
            if name == "CLASSES" and group[0].value == "ENDSEC":
                groups.extend(sorted(records))
                records = []
            groups.append(tuple((tag.code, tag.value) for tag in group))
        if group[0].value == "ENDSEC":
            name = None
    assert name is None and not records and groups
    return tuple(groups)


def _corrected_historical_foundation_content(body, source):
    """Allow only the independently proved corner-origin repair, not arbitrary S changes."""
    document = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
    footings = asdict(source.dxf_composition)["footings"]["footings"]
    assert len(footings) == 4
    assert {(f["width_mm"], f["length_mm"]) for f in footings} == {(1200.,1200.)}
    owned = []
    for entity in document.modelspace():
        tags = [str(t.value) for t in entity.get_xdata("SCAFFOLD")] if entity.has_xdata("SCAFFOLD") else []
        if "cad_sheet_id=S-101" in tags:
            owned.append(entity)
    assert len(owned) == 10
    assert {e.dxftype() for e in owned} == {"TEXT", "LWPOLYLINE"}
    for entity in owned:
        entity.translate(600.,600.,0.)
    # Verify physical source geometry before allowing the deterministic view translation.
    for f in footings:
        matches = [e for e in owned if any(str(t.value) == f"footing_id={f['id']}"
                   for t in e.get_xdata("SCAFFOLD"))]
        outline, = [e for e in matches if e.dxftype() == "LWPOLYLINE"]
        label, = [e for e in matches if e.dxftype() == "TEXT"]
        x,y,w,length = (f[k] for k in ("x_mm", "y_mm", "width_mm", "length_mm"))
        assert outline.closed and not outline.has_arc
        assert [tuple(p) for p in outline.get_points("xy")] == [(x,y),(x+w,y),(x+w,y+length),(x,y+length)]
        assert tuple(label.dxf.insert)[:2] == (x+w/2,y+length/2)
    viewport, = [e for e in document.layout("S-101").query("VIEWPORT") if e.dxf.id > 1]
    center = viewport.dxf.view_center_point
    assert math.isfinite(center.x) and math.isfinite(center.y)
    moved = {entity.dxf.handle for entity in owned}
    groups = []
    adjusted_handles = set()
    # Do not load/save expected bytes: ezdxf reparents ATTRIBs on readback.
    # Preserve every raw owner/handle/header and alter only these proved coordinates.
    for group in _content_with_unordered_class_metadata(body):
        handle = next((value for code, value in group if code == 5), None)
        axes = ({10,20,11,21} if handle in moved else
                {12,22} if handle == viewport.dxf.handle else set())
        if axes:
            adjusted_handles.add(handle)
        groups.append(tuple((code, str(float(value)+600.) if code in axes else value)
                            for code, value in group))
    assert adjusted_handles == moved | {viewport.dxf.handle}
    return tuple(groups)


@pytest.mark.parametrize("member", ("dxf/floor-1.dxf", "A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf", "S-STRUCTURAL-PRELIM.dxf"))
def test_actual_class_registration_order_cannot_change_serialized_cad(captured_source, member):
    record, members, _domains = captured_source
    raw = json.loads(members["source-input.json"])
    raw["export_id"] = record["reference_export_id"]
    source = GeneratorInput.from_dict(raw)
    before = asdict(source)
    with ZipFile(io.BytesIO(members["before-package.zip"])) as archive:
        original = archive.read(member)
    first = ezdxf.read(io.StringIO(original.decode("utf-8-sig")))
    second = ezdxf.read(io.StringIO(original.decode("utf-8-sig")))
    second.classes.classes = dict(reversed(tuple(second.classes.classes.items())))
    left = serialize_cad_document(first, source)
    right = serialize_cad_document(second, source)
    assert asdict(source) == before
    assert left == right, f"CAD_CLASS_REGISTRATION_ORDER_NONDETERMINISTIC: {member}"
    assert _class_keys(left) == sorted(_class_keys(left))
    assert _class_records(left) == _class_records(original)


def _independent_conflict(left, right, crossings, tolerance):
    for a in _segments(left):
        for b in _segments(right):
            if crossings:
                if (a[1] == a[3] and b[1] == b[3] and abs(a[1]-b[1]) < tolerance-1e-9
                        and min(a[2], b[2])-max(a[0], b[0]) > min(tolerance, .01)):
                    return True
                if (a[0] == a[2] and b[0] == b[2] and abs(a[0]-b[0]) < tolerance-1e-9
                        and min(a[3], b[3])-max(a[1], b[1]) > min(tolerance, .01)):
                    return True
            else:
                def clear(x, y):
                    return x[2] < y[0]-1. or x[0] > y[2]+1. or x[3] < y[1]-1. or x[1] > y[3]+1.
                if not clear(a, b) or not clear(b, a):
                    return True
    return False


def _historical_sld_with_measured_disclosure_band(body):
    from ezdxf import bbox
    from ezdxf.tools.text_size import mtext_size
    from app.services.generators.cad_font_profile import canonical_cad_font

    canonical_cad_font(1.)
    document = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
    def data(entity):
        return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                    if tag.code == 1000 and "=" in str(tag.value)) if entity.has_xdata("SCAFFOLD") else {}
    entities = [entity for entity in document.modelspace() if data(entity).get("cad_sheet_id") == "E-601"]
    note, = [entity for entity in entities if entity.dxftype() == "MTEXT"
             and any(tag.value == "E_SLD_NOTE" for tag in entity.get_xdata("SCAFFOLD"))]
    viewport, = [entity for entity in document.layout("E-601").query("VIEWPORT") if entity.dxf.id > 1]
    scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    assert scale > 0 and note.dxf.attachment_point == 1
    drawing = bbox.extents([entity for entity in entities if entity is not note], fast=True)
    target_y = float(drawing.extmax.y) + 3.0 * scale + float(mtext_size(note).total_height)
    note.set_location((float(note.dxf.insert.x), target_y), attachment_point=1)
    fitted = bbox.extents(entities, fast=True)
    center_y = (float(fitted.extmin.y) + float(fitted.extmax.y)) / 2
    replacements = {note.dxf.handle: (20, target_y), viewport.dxf.handle: (22, center_y)}
    changed = set()
    result = []
    # Only the approved header Y and its recentered viewport Y may differ.
    for group in _content_with_unordered_class_metadata(body):
        handle = next((value for code, value in group if code == 5), None)
        replacement = replacements.get(handle)
        if replacement is not None:
            changed.add(handle)
            group = tuple((code, str(replacement[1]) if code == replacement[0] else value)
                          for code, value in group)
        result.append(group)
    assert changed == set(replacements)
    return tuple(result)


@pytest.mark.parametrize("crossings", (False, True))
@pytest.mark.parametrize("tolerance", (.01, .5))
@pytest.mark.parametrize("transform", ("original", "reverse", "quarter_turn"))
def test_actual_owned_options_keep_every_bit_against_independent_geometry(captured_source, crossings, tolerance, transform):
    _record, _members, full = captured_source
    groups = [group[:2] for group in full if len(group) >= 2][:6]
    assert len(groups) == 6
    groups = tuple(tuple(route[::-1] if transform == "reverse" else
                         tuple((-y, x) for x, y in route) if transform == "quarter_turn" else route
                         for route in (*group, group[0])) for group in groups)
    expected = {(owner, option, other): sum(1 << index for index, peer in enumerate(peers)
                if _independent_conflict(route, peer, crossings, tolerance))
                for owner, group in enumerate(groups) for option, route in enumerate(group)
                for other, peers in enumerate(groups) if owner != other}
    actual = routing._candidate_route_conflicts(groups, 1., allow_leader_crossings=crossings,
                                               leader_trunk_tolerance_mm=tolerance)
    assert actual == expected


@pytest_asyncio.fixture(scope="module")
async def actual_raw_replay(captured_source):
    record, members, _domains = captured_source
    raw = json.loads(members["source-input.json"])
    raw["export_id"] = record["reference_export_id"]
    source = GeneratorInput.from_dict(raw)
    before = asdict(source)
    result = await DXFGenerator().generate(source)
    assert asdict(source) == before
    return source, result.content


def _expected_current_drawing_proof(archived, source):
    composition = archived["composition"]
    assert "electrical_snapshot_provenance" not in composition
    provenance = {
        "schema": "scaffold.drawing_electrical_snapshot/1",
        "design_basis_hash": source.mep_design_basis["design_basis_hash"],
        "design_run_id": str(source.design_run_id),
        "device_count": sum("lineage" in device["properties"] for device in composition["devices"]),
    }
    assert provenance["device_count"] > 0
    hash_basis = {"schema": archived["schema"], "source_status": archived["source_status"]}
    assert archived["model_hash"] == drawing_set_semantic_hash(**hash_basis, composition=composition)
    bound_composition = {**composition, "electrical_snapshot_provenance": provenance}
    return {**archived, "composition": bound_composition,
            "model_hash": drawing_set_semantic_hash(**hash_basis, composition=bound_composition)}


@pytest.mark.asyncio
async def test_actual_failed_source_replay_preserves_reference_cad_and_numeric_proofs(
    captured_source, actual_raw_replay, retained_discipline_records, tmp_path,
):
    record, members, _domains = captured_source
    raw = json.loads(members["source-input.json"])
    with ZipFile(io.BytesIO(members["before-package.zip"])) as previous:
        manifest = json.loads(previous.read("manifest.json"))
        assert all(raw[key] == manifest[key] for key in ("project_id", "spec_id", "design_run_id"))
        assert record["reference_export_binding"] == "captured_successful_local_replay_identity_not_new_api_export"
        assert manifest["export_id"] == record["reference_export_id"]
        raw["export_id"] = manifest["export_id"]
        source = GeneratorInput.from_dict(raw)
        original = asdict(source)
        model_path = manifest["drawing_set"]["proofs"]["model"]
        expected_model = _expected_current_drawing_proof(json.loads(previous.read(model_path)), source)
        assert build_drawing_set_model(source).to_payload() == expected_model
        before_truth = verify_cad_package_truth(members["before-package.zip"])
        historical_failures = assert_archived_foundation_defects(members["before-package.zip"], before_truth)
        failed = {row["check"]: row for row in before_truth["checks"] if not row["pass"]}
        frontage = "A-ARCH.dxf:site_frontage_compass"
        assert failed[frontage]["evidence"]["issues"] == ["road 0-1: frontage/FRONT differ 180.000000 deg"]
        assert set(failed) == historical_failures | {frontage}, before_truth["errors"]
        assert len(before_truth["errors"]) == len(historical_failures) + 1 == 9
        actual_source, content = actual_raw_replay
        assert asdict(actual_source) == original
        assert asdict(source) == original
        (tmp_path / "actual-frozen-source-after.zip").write_bytes(content)
        truth = verify_cad_package_truth(content)
        assert truth["verdict"] == "PASS" and truth["truth_score"] == 100. and truth["errors"] == []
        with ZipFile(io.BytesIO(content)) as current:
            expected_cad = {floor["dxf_file"] for floor in manifest["floors"]} | {
                row["file_name"] for row in manifest["cad_package_contract"]["discipline_files"]}
            assert expected_cad == {name for name in current.namelist() if name.endswith(".dxf")}
            assert expected_cad == {name for name in previous.namelist() if name.endswith(".dxf")}
            for name in sorted(expected_cad):
                actual_content = _content_with_unordered_class_metadata(current.read(name))
                expected_content = (retained_discipline_records[name] if name in REVISED_DISCIPLINES else
                                    _historical_reference_content(name, previous.read(name), source))
                if name == "A-ARCH.dxf":
                    assert_architecture_raw_migration(expected_content, actual_content,
                        previous.read(name), current.read(name), source)
                elif name == "E-ELECTRICAL.dxf":
                    assert_electrical_raw_migration(expected_content, actual_content,
                        previous.read(name), current.read(name), source)
                elif name.startswith("dxf/floor-"):
                    assert_floor_raw_migration(expected_content, actual_content,
                        previous.read(name), current.read(name), source)
                else:
                    assert_retained_raw_records(expected_content, actual_content, error_prefix=name)
                assert _class_keys(current.read(name)) == sorted(_class_keys(current.read(name)))
            assert json.loads(current.read(model_path)) == expected_model
            for name in ("proofs/calculation_truth_audit.json", "proofs/standards_report.json"):
                assert current.read(name) == previous.read(name), f"ACTUAL_ROUTING_SOURCE_REGRESSION: {name}"
        repeated = await DXFGenerator().generate(source)
        assert asdict(source) == original
        with ZipFile(io.BytesIO(content)) as first, ZipFile(io.BytesIO(repeated.content)) as second:
            for name in (*sorted(expected_cad), model_path, "proofs/calculation_truth_audit.json", "proofs/standards_report.json"):
                assert first.read(name) == second.read(name), f"ACTUAL_ROUTING_FRESH_BYTE_NONDETERMINISM: {name}"


def _architecture_raw_case(captured_source, actual_raw_replay, retained_discipline_records):
    _record, members, _domains = captured_source
    source, content = actual_raw_replay
    with ZipFile(io.BytesIO(members["before-package.zip"])) as previous, ZipFile(io.BytesIO(content)) as current:
        old, new = previous.read("A-ARCH.dxf"), current.read("A-ARCH.dxf")
    return source, old, new, retained_discipline_records["A-ARCH.dxf"]


def _floor_raw_case(captured_source, actual_raw_replay):
    _record, members, _domains = captured_source
    source, content = actual_raw_replay
    with ZipFile(io.BytesIO(members["before-package.zip"])) as previous, ZipFile(io.BytesIO(content)) as current:
        old, new = previous.read("dxf/floor-1.dxf"), current.read("dxf/floor-1.dxf")
    return source, old, new, _historical_reference_content("dxf/floor-1.dxf", old, source)


@pytest.mark.parametrize("layout,offset_mm,entities,tags", [("RCP-F1", 150_000., 128, 4181),
                                                           ("ROOF-PLAN", 225_000., 43, 1017)])
def test_actual_legacy_auxiliary_bay_move_preserves_source_ink(captured_source, actual_raw_replay,
                                                              layout, offset_mm, entities, tags):
    _source, old, new, _expected = _floor_raw_case(captured_source, actual_raw_replay)
    previous, current = [ezdxf.read(io.StringIO(body.decode("utf-8-sig"))) for body in (old, new)]
    assert assert_legacy_auxiliary_translation(previous, current, layout, offset_mm) == (entities, tags)
    line = next(entity for entity in current.modelspace().query("LINE")
                if entity.has_xdata("SCAFFOLD")
                and f"sheet_layout={layout}" in {row.value for row in entity.get_xdata("SCAFFOLD")})
    line.translate(1, 0, 0)
    with pytest.raises(AssertionError, match="LEGACY_AUXILIARY_GEOMETRY_OR_SOURCE_TAG"):
        assert_legacy_auxiliary_translation(previous, current, layout, offset_mm)


def _foreign_auxiliary_ink(document):
    tagged_ink = []
    for entity in document.modelspace():
        layout = data(entity).get("sheet_layout")
        if layout:
            bounds = bbox.extents([entity], fast=False)
            assert bounds.has_data, ("LEGACY_AUXILIARY_UNMEASURABLE_INK", layout, entity.dxf.handle)
            tagged_ink.append((layout, box(bounds.extmin.x, bounds.extmin.y, bounds.extmax.x, bounds.extmax.y)))

    foreign = {}
    for layout in sorted({name for name, _shape in tagged_ink}):
        viewport, = [row for row in document.layout(layout).query("VIEWPORT") if row.dxf.id > 1]
        center = viewport.dxf.view_center_point
        half_height = viewport.dxf.view_height / 2
        half_width = half_height * viewport.dxf.width / viewport.dxf.height
        window = rotate(box(center.x - half_width, center.y - half_height,
                            center.x + half_width, center.y + half_height),
                        -viewport.dxf.view_twist_angle, origin=(0, 0))
        foreign[layout] = Counter(owner for owner, ink in tagged_ink if owner != layout and window.intersects(ink))
    return foreign


def test_actual_legacy_auxiliary_viewports_exclude_foreign_ink(captured_source, actual_raw_replay):
    _source, old, new, _expected = _floor_raw_case(captured_source, actual_raw_replay)
    previous, current = [ezdxf.read(io.StringIO(body.decode("utf-8-sig"))) for body in (old, new)]
    before, after = _foreign_auxiliary_ink(previous), _foreign_auxiliary_ink(current)
    assert before.keys() == after.keys()
    assert before["SITE-PLAN"]["ROOF-PLAN"] and before["SECTION-A-A"]["SECTION-B-B"]
    assert before["ELEV-SOUTH"]["ELEV-NORTH"]
    assert not {layout: peer for layout, peer in after.items() if peer}, "LEGACY_AUXILIARY_FOREIGN_INK"


def test_actual_floor_raw_migration_checks_every_record(captured_source, actual_raw_replay, tmp_path):
    source, old, new, expected = _floor_raw_case(captured_source, actual_raw_replay)
    before = asdict(source)
    result = assert_floor_raw_migration(expected, _content_with_unordered_class_metadata(new), old, new, source)
    assert result == {"raw_records_compared": 2139, "added_source_notes": 36, "added_styles": 1,
        "removed_nts_scale_bar_records": 6, "bijective_handles": 2102, "source_sld_model_records": 114,
        "source_roof_views": 6, "recreated_paper_records": 18, "checked_numeric_tags": 1245}
    (tmp_path / "floor-raw-migration.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    assert asdict(source) == before


@pytest.mark.parametrize("mutation,error", [
    ("house_line", "HISTORICAL_FLOOR_RAW_TAG_CHANGED"),
    ("roof_vertex", "R16-ROOF_VIEW_GEOMETRY"),
    ("dimension", "HISTORICAL_FLOOR_RAW_TAG_CHANGED"),
    ("missing_note", "HISTORICAL_A_SOURCE_NOTE_INVENTORY"),
    ("note_text", "HISTORICAL_A_SOURCE_NOTE_TEXT"),
    ("font_style", "HISTORICAL_FLOOR_NEW_STYLE"),
    ("owner", "HISTORICAL_FLOOR_RAW_TAG_CHANGED"),
    ("port", "STANDALONE_SLD_TOPOLOGY_OR_PORTS"),
    ("caption", "STANDALONE_SLD_CAPTION_SOURCE"),
    ("symbol_size", "STANDALONE_SLD_SYMBOL_PHYSICAL_SIZE"),
    ("printed_scale", "STANDALONE_SLD_TITLEBLOCK_SCALE"),
    ("paper_media", "HISTORICAL_FLOOR_RAW_TAG_CHANGED"),
    ("roof_view_scale", "HISTORICAL_A_VIEWPORT_SCALE"),
    ("section_caption_position", "HISTORICAL_FLOOR_SECTION_CAPTION_RAIL"),
    ("projected_footing_source", "HISTORICAL_FLOOR_RAW_TAG_CHANGED"),
    ("handseed", "HISTORICAL_FLOOR_RAW_TAG_CHANGED"),
    ("removed_house_line", "HISTORICAL_FLOOR_RAW_RECORD_INVENTORY"),
    ("class_flags", "HISTORICAL_FLOOR_RAW_TAG_CHANGED"),
])
def test_floor_migration_rejects_actual_raw_corruptions(captured_source, actual_raw_replay, mutation, error):
    from tests.helpers.report_rcp_cad import data, markers
    source, old, new, expected = _floor_raw_case(captured_source, actual_raw_replay)
    before = asdict(source)
    result = assert_floor_raw_migration(expected, _content_with_unordered_class_metadata(new), old, new, source)
    assert result["raw_records_compared"] == 2139 and result["source_sld_model_records"] == 114
    document = ezdxf.read(io.StringIO(new.decode("utf-8-sig")))
    groups = [tuple((tag.code, tag.value) for tag in group)
              for group in group_tags(ascii_tags_loader(io.StringIO(new.decode("utf-8-sig"))))]
    def index_of(entity):
        return next(index for index, group in enumerate(groups) if (5, entity.dxf.handle) in group)
    def change(entity, code, replacement):
        index = index_of(entity)
        at = next(at for at, (candidate, _value) in enumerate(groups[index]) if candidate == code)
        record = list(groups[index])
        record[at] = code, str(replacement)
        groups[index] = tuple(record)
    house = next(entity for entity in document.modelspace() if entity.dxftype() == "LINE" and entity.dxf.layer == "A-WALL")
    if mutation == "house_line":
        change(house, 10, house.dxf.start.x + 1.)
    elif mutation == "roof_vertex":
        entity = next(entity for entity in document.modelspace() if "ELEVATION_ROOF_PROFILE" in markers(entity))
        change(entity, 20, entity.get_points("xy")[0][1] + 1.)
    elif mutation == "dimension":
        entity = next(iter(document.modelspace().query("DIMENSION")))
        change(entity, 13, entity.dxf.defpoint2.x + 1.)
    elif mutation in {"missing_note", "note_text"}:
        entity = next(entity for entity in document.modelspace() if "ELEVATION_ROOF_SOURCE_GAP" in markers(entity))
        if mutation == "missing_note":
            del groups[index_of(entity)]
        else:
            change(entity, 1, "WRONG SOURCE NOTE")
    elif mutation == "font_style":
        change(document.styles.get("SCAFFOLD-SLD-SANS"), 3, "WRONG-FONT.ttf")
    elif mutation == "owner":
        index = next(index for index, group in enumerate(groups) if group[0] == (0, "ATTRIB"))
        groups[index] = tuple((code, document.styles.get("Standard").dxf.handle if code == 330 else value)
                              for code, value in groups[index])
    elif mutation == "port":
        entity = next(entity for entity in document.modelspace() if data(entity).get("connection_id"))
        change(entity, 10, entity.get_points("xy")[0][0] + 1.)
    elif mutation == "caption":
        entity = next(entity for entity in document.modelspace() if "E_SLD_LABEL" in markers(entity))
        index = index_of(entity)
        groups[index] = _replace_raw_mtext(groups[index], entity.text + " WRONG")
    elif mutation == "symbol_size":
        entity = next(entity for entity in document.modelspace() if data(entity).get("topology_device_id") and entity.dxftype() == "INSERT")
        change(entity, 41, entity.dxf.xscale * 1.01)
    elif mutation == "printed_scale":
        title, = list(document.layout("E-SLD").query("INSERT"))
        change(title.get_attrib("SCALE"), 1, "1:150")
    elif mutation == "paper_media":
        change(document.layout("E-SLD").dxf_layout, 4, "ISO_full_bleed_A3_(420.00_x_297.00_MM)")
    elif mutation == "roof_view_scale":
        viewport, = [entity for entity in document.layout("SECTION-A-A").query("VIEWPORT") if entity.dxf.id > 1]
        change(viewport, 45, viewport.dxf.view_height * 1.01)
    elif mutation == "section_caption_position":
        caption = next(entity for entity in document.modelspace() if "SECTION_NOTE" in markers(entity))
        change(caption, 20, caption.dxf.insert.y + 10.)
        change(caption, 21, caption.dxf.align_point.y + 10.)
    elif mutation == "projected_footing_source":
        footing = next(entity for entity in document.modelspace() if "SECTION_FOOTING" in markers(entity))
        index = index_of(footing)
        alternate = next(str(row["id"]) for row in source.dxf_composition.footings.footings
                         if str(row["id"]) != data(footing)["footing_id"])
        groups[index] = tuple((code, f"footing_id={alternate}" if code == 1000 and value.startswith("footing_id=") else value)
                              for code, value in groups[index])
    elif mutation == "handseed":
        header = list(groups[0])
        at = header.index((9, "$HANDSEED")) + 1
        assert header[at][0] == 5
        header[at] = 5, format(int(header[at][1], 16) + 1, "X")
        groups[0] = tuple(header)
    elif mutation == "removed_house_line":
        del groups[index_of(house)]
    else:
        index = next(index for index, group in enumerate(groups) if group[0] == (0, "CLASS"))
        groups[index] = tuple((code, str(int(value) + 1) if code == 90 else value) for code, value in groups[index])
    damaged = _serialize_raw_groups(groups)
    with pytest.raises(AssertionError, match=error):
        assert_floor_raw_migration(expected, _content_with_unordered_class_metadata(damaged), old, damaged, source)
    assert asdict(source) == before


def _serialize_raw_groups(groups):
    stream = io.StringIO()
    writer = TagWriter(stream, dxfversion="AC1024")
    for group in groups:
        for code, value in group:
            writer.write_tag2(code, value)
    content = stream.getvalue().encode("utf-8")
    assert tuple(tuple((tag.code, tag.value) for tag in group)
                 for group in group_tags(ascii_tags_loader(io.StringIO(content.decode())))) == tuple(groups)
    return content


def _replace_raw_mtext(record, text):
    chunks = [(3, text[index:index + 250]) for index in range(0, len(text), 250)]
    assert chunks
    chunks[-1] = 1, chunks[-1][1]
    result, written = [], False
    for code, value in record:
        if code in {1, 3}:
            if not written:
                result.extend(chunks)
                written = True
        else:
            result.append((code, value))
    assert written
    return tuple(result)


@pytest.fixture(scope="module")
def actual_standalone_sld(captured_source):
    from uuid import UUID
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.electrical_models import build_electrical_models
    from tests.helpers.report_rcp_cad import data
    record, members, _domains = captured_source
    raw = json.loads(members["source-input.json"])
    raw["export_id"] = record["reference_export_id"]
    source = GeneratorInput.from_dict(raw)
    before = asdict(source)
    topology, _panel = build_electrical_models(source)
    assembler = CompositeAssembler()
    summaries = DXFGenerator()._draw_auxiliary_views(
        assembler, source, source.dxf_composition.floors, "LOCAL_ACTUAL_STANDALONE_SLD_COMPONENT_NOT_FULL_EXPORT",
        UUID(str(source.design_run_id)), UUID(str(source.export_id)), "north",
        start_offset_x=1000., include_roof=False, include_site=False,
        include_sanitary=False, include_electrical=True, include_sections=False,
        include_elevations=False, electrical_topology=topology)
    assert asdict(source) == before
    assert {row["layout_name"] for row in summaries} == {"E-SLD", "RCP-F1"}
    other_before = tuple(tuple(TagCollector.dxftags(entity)) for entity in assembler.msp
                         if data(entity).get("sheet_layout") != "E-SLD")
    assert other_before
    DXFGenerator()._finalize_auxiliary_sld(
        assembler, source, summaries, "LOCAL_ACTUAL_STANDALONE_SLD_COMPONENT_NOT_FULL_EXPORT",
        UUID(str(source.design_run_id)), UUID(str(source.export_id)))
    assert asdict(source) == before
    assert other_before == tuple(tuple(TagCollector.dxftags(entity)) for entity in assembler.msp
                                 if data(entity).get("sheet_layout") != "E-SLD"), "STANDALONE_SLD_CHANGED_OTHER_SOURCE_VIEW"
    content = assembler.write_buffer(input_data=source)
    return (ezdxf.read(io.StringIO(content.decode("utf-8-sig"))), topology,
            next(row for row in summaries if row["layout_name"] == "E-SLD"))


@pytest.mark.parametrize("requirement", ("summary", "captions", "schematic_scale"))
def test_actual_standalone_sld_uses_final_paper_contract(actual_standalone_sld, requirement):
    from collections import Counter
    from ezdxf import bbox
    from tests.helpers.report_rcp_cad import data, markers
    from tests.helpers.report_sld_pdf import verify_sld_summary_cad
    document, topology, summary = actual_standalone_sld
    layout = document.layout("E-SLD")
    viewport, = [entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1]
    scale = viewport.dxf.view_height / viewport.dxf.height
    entities = [entity for entity in document.modelspace() if data(entity).get("sheet_layout") == "E-SLD"]
    if requirement == "summary":
        rows = verify_sld_summary_cad(document, topology, entities, scale=scale, viewport=viewport)
        assert len(rows) == len(topology.summary_note_messages) == 9
        note, = [entity for entity in entities if "E_SLD_NOTE" in markers(entity)]
        measured = bbox.extents([note], fast=False)
        body = bbox.extents([entity for entity in entities if entity is not note], fast=False)
        assert measured.extmin.y >= body.extmax.y + 3. * scale - 1e-7, "STANDALONE_SLD_SUMMARY_BODY_CLEARANCE"
    elif requirement == "captions":
        labels = [entity for entity in entities if "E_SLD_LABEL" in markers(entity)]
        assert Counter(data(entity)["topology_device_id"] for entity in labels) == Counter(
            {device.device_id: 1 for device in topology.devices})
        for label in labels:
            assert label.dxf.char_height / scale >= 2.5 - 1e-9, (
                "STANDALONE_SLD_CAPTION_TINY", data(label)["topology_device_id"], label.dxf.char_height / scale)
    else:
        assert summary.get("display_scale") == "NTS", "STANDALONE_SLD_FALSE_PHYSICAL_SCALE"
        assert summary["drawing_scale"] == f"1:{scale:g}", "STANDALONE_SLD_INTERNAL_TRANSFORM_MISMATCH"
        title, = list(layout.query("INSERT"))
        assert title.get_attrib_text("SCALE") == "NTS", "STANDALONE_SLD_TITLEBLOCK_SCALE"
        assert not [entity for entity in layout if "SCALE_BAR" in markers(entity)], "STANDALONE_SLD_METRIC_SCALE_BAR"


def test_actual_standalone_sld_source_ports_and_ink_readback(actual_standalone_sld):
    from tests.helpers.report_standalone_sld import verify_standalone_sld
    document, topology, summary = actual_standalone_sld
    result = verify_standalone_sld(document, topology, summary)
    assert result == {"symbols": 38, "captions": 38, "connections": 37,
        "source_summary_fields": 9, "paper_mm": (594., 420.), "display_scale": "NTS",
        "model_per_paper_mm": 150., "minimum_caption_mm": 2.5, "summary_clearance_mm": 3.}


@pytest.mark.parametrize("layer_name", ("E-TEXT", "E-PANEL", "X-TBLK"))
@pytest.mark.parametrize("background,foreground", (("#ffffff", "#000000"), ("#000000", "#ffffff")))
def test_actual_sld_ink_has_adaptive_contrast_on_light_and_dark(actual_standalone_sld, layer_name, background, foreground):
    from ezdxf.addons.drawing.properties import RenderContext
    document, _topology, _summary = actual_standalone_sld
    layer = document.layers.get(layer_name)
    assert layer.dxf.color == 7 and not layer.dxf.hasattr("true_color"), (
        "SLD_ADAPTIVE_CONTRAST_LAYER", layer_name, layer.dxf.color)
    layout = document.layout("E-SLD") if layer_name == "X-TBLK" else document.modelspace()
    entities = [entity for entity in layout if entity.dxf.layer == layer_name]
    assert entities
    context = RenderContext(document)
    context.set_current_layout(layout)
    context.current_layout_properties.set_colors(background, foreground)
    for entity in entities:
        assert not entity.dxf.hasattr("true_color"), ("SLD_CONTRAST_TRUECOLOR_OVERRIDE", entity.dxf.handle)
        assert context.resolve_color(entity)[:7].casefold() == foreground, (
            "SLD_CONTRAST_RESOLVED_INK", entity.dxf.handle, background, context.resolve_color(entity))


@pytest.mark.parametrize("mutation,error", [
    ("caption", "STANDALONE_SLD_CAPTION_TINY"),
    ("branch_load", "STANDALONE_SLD_CAPTION_SOURCE"),
    ("summary_ink", "STANDALONE_SLD_SUMMARY_BODY_CLEARANCE"),
    ("viewport_ratio", "STANDALONE_SLD_INTERNAL_TRANSFORM_MISMATCH"),
    ("port", "STANDALONE_SLD_TOPOLOGY_OR_PORTS"),
    ("paper_scale", "STANDALONE_SLD_TITLEBLOCK_SCALE"),
    ("symbol_size", "STANDALONE_SLD_SYMBOL_PHYSICAL_SIZE"),
    ("foreign_view", "STANDALONE_SLD_FOREIGN_VIEW_INK"),
])
def test_standalone_sld_reader_rejects_real_mutations(actual_standalone_sld, mutation, error):
    from tests.helpers.report_rcp_cad import data, markers
    from tests.helpers.report_standalone_sld import verify_standalone_sld
    original, topology, summary = actual_standalone_sld
    assert verify_standalone_sld(original, topology, summary)["source_summary_fields"] == 9
    stream = io.StringIO()
    original.write(stream)
    document = ezdxf.read(io.StringIO(stream.getvalue()))
    entities = [entity for entity in document.modelspace() if data(entity).get("sheet_layout") == "E-SLD"]
    if mutation == "caption":
        next(entity for entity in entities if "E_SLD_LABEL" in markers(entity)).dxf.char_height /= 2
    elif mutation == "branch_load":
        entity = next(entity for entity in entities if "E_SLD_LABEL" in markers(entity)
                      and data(entity).get("semantic_type") == "load_terminal")
        device = next(device for device in topology.devices if device.device_id == data(entity)["topology_device_id"])
        token = f"{device.attributes['load_va']}VA"
        assert entity.text.count(token) == 1
        entity.text = entity.text.replace(token, f"{float(device.attributes['load_va']) + 1.}VA")
    elif mutation == "summary_ink":
        entity = next(entity for entity in entities if "E_SLD_NOTE" in markers(entity))
        entity.translate(0., -150., 0.)
    elif mutation == "viewport_ratio":
        viewport, = [entity for entity in document.layout("E-SLD").query("VIEWPORT") if entity.dxf.id > 1]
        viewport.dxf.view_height *= 1.01
    elif mutation == "port":
        entity = next(entity for entity in entities if data(entity).get("connection_id"))
        points = [tuple(point) for point in entity.get_points("xy")]
        points[0] = points[0][0] + 1., points[0][1]
        entity.set_points(points)
    elif mutation == "paper_scale":
        title, = list(document.layout("E-SLD").query("INSERT"))
        title.get_attrib("SCALE").dxf.text = "1:150"
    elif mutation == "foreign_view":
        entity = next(entity for entity in document.modelspace()
                      if data(entity).get("sheet_layout") == "RCP-F1" and entity.dxftype() == "LINE")
        viewport, = [entity for entity in document.layout("E-SLD").query("VIEWPORT") if entity.dxf.id > 1]
        center = viewport.dxf.view_center_point
        entity.translate(center.x - entity.dxf.start.x, center.y - entity.dxf.start.y, 0.)
    else:
        next(entity for entity in entities if entity.dxftype() == "INSERT").dxf.xscale *= 1.01
    with pytest.raises(AssertionError, match=error):
        verify_standalone_sld(document, topology, summary)


@pytest.mark.parametrize("mutation,expected_check", [
    ("none", None), ("internal_ratio", "auxiliary_sheet_scale_and_fit"),
    ("printed_ratio", "auxiliary_sheet_title_block"), ("false_display", "auxiliary_sheet_title_block"),
])
def test_actual_standalone_auxiliary_gate_keeps_numeric_and_display_contracts(actual_standalone_sld, mutation, expected_check):
    from app.services.generators.cad_quality import _check_floor_dxf_contract
    from tests.helpers.report_rcp_cad import data
    original, topology, summary = actual_standalone_sld
    stream = io.StringIO()
    original.write(stream)
    document = ezdxf.read(io.StringIO(stream.getvalue()))
    actual_summary = dict(summary)
    title, = list(document.layout("E-SLD").query("INSERT"))
    lineage = {key: data(title)[key] for key in ("design_run_id", "export_id")}
    if mutation == "internal_ratio":
        actual_summary["drawing_scale"] = "1:100"
    elif mutation == "printed_ratio":
        title.get_attrib("SCALE").dxf.text = "1:150"
    elif mutation == "false_display":
        actual_summary["display_scale"] = "1:100"
        title.get_attrib("SCALE").dxf.text = "1:100"
    stream = io.StringIO()
    document.write(stream)
    checks, _component_errors = _check_floor_dxf_contract(stream.getvalue().encode("utf-8"),
        {"floor_number": 1, "drawing_scale": "1:100", "auxiliary_sheets": [actual_summary]}, 1,
        electrical_topology=topology.to_payload(), lineage=lineage)
    auxiliary = {row["check"]: row for row in checks if row.get("layout") == "E-SLD"}
    assert set(auxiliary) == {"auxiliary_sheet_entity_lineage", "auxiliary_sheet_title_block",
        "auxiliary_sheet_viewport", "auxiliary_sheet_scale_and_fit"}
    assert {key for key, row in auxiliary.items() if not row["pass"]} == (
        set() if expected_check is None else {expected_check})


def _electrical_raw_case(captured_source, actual_raw_replay, retained_discipline_records):
    _record, members, _domains = captured_source
    source, content = actual_raw_replay
    with ZipFile(io.BytesIO(members["before-package.zip"])) as previous, ZipFile(io.BytesIO(content)) as current:
        old, new = previous.read("E-ELECTRICAL.dxf"), current.read("E-ELECTRICAL.dxf")
    return source, old, new, retained_discipline_records["E-ELECTRICAL.dxf"]


def test_actual_electrical_raw_migration_checks_complete_record_inventory(
    captured_source, actual_raw_replay, retained_discipline_records, tmp_path,
):
    source, old, new, expected = _electrical_raw_case(captured_source, actual_raw_replay, retained_discipline_records)
    before = asdict(source)
    evidence = assert_electrical_raw_migration(expected, _content_with_unordered_class_metadata(new), old, new, source)
    assert evidence == {"raw_records_compared": 5637, "source_symbols": 38, "source_connections": 37,
        "source_circuits": 12, "labels": 38, "connection_vertices": 114,
        "summary_fields": 9, "paper_mm": (594., 420.), "schematic": "NTS"}
    (tmp_path / "electrical-raw-migration.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    assert asdict(source) == before


@pytest.mark.parametrize("mutation,error", [
    ("symbol_scale", "HISTORICAL_E_SYMBOL_PHYSICAL_SIZE"),
    ("connection_endpoint", "HISTORICAL_E_CONNECTION_GEOMETRY"),
    ("label_text", "HISTORICAL_E_LABEL_SOURCE_TEXT"),
    ("label_position", "HISTORICAL_E_LABEL_ANCHOR"),
    ("label_height", "HISTORICAL_E_LABEL_PHYSICAL_SIZE"),
    ("missing_label", "HISTORICAL_E_SOURCE_LABEL_INVENTORY"),
    ("missing_summary", "HISTORICAL_E_SUMMARY_NOTE_INVENTORY"),
    ("summary_load", "HISTORICAL_E_SUMMARY_SOURCE_FIELDS"),
    ("summary_grounding", "HISTORICAL_E_SUMMARY_SOURCE_FIELDS"),
    ("paper_width", "HISTORICAL_E_A2_PAPER"),
    ("paper_media", "HISTORICAL_E_A2_MEDIA"),
    ("viewport_ratio", "HISTORICAL_E_NTS_PRESENTATION_RATIO"),
    ("viewport_clip", "HISTORICAL_E_VIEWPORT_CLIPS_INK"),
    ("owner", "HISTORICAL_E_RAW_TAG_CHANGED"),
    ("panel_load", "HISTORICAL_E_RAW_TAG_CHANGED"),
    ("unaffected_plan", "HISTORICAL_E_RAW_TAG_CHANGED"),
    ("symbol_definition", "HISTORICAL_E_RAW_TAG_CHANGED"),
    ("model_hash", "HISTORICAL_E_SOURCE_MODEL_HASH"),
    ("layer_color", "HISTORICAL_E_RAW_TAG_CHANGED"),
])
def test_electrical_migration_rejects_real_raw_corruption(
    captured_source, actual_raw_replay, retained_discipline_records, mutation, error,
):
    from app.services.generators.electrical_models import build_electrical_models
    from tests.helpers.report_rcp_cad import data, markers
    from tests.helpers.report_sld_pdf import expected_sld_summary_notes
    source, old, new, expected = _electrical_raw_case(captured_source, actual_raw_replay, retained_discipline_records)
    before = asdict(source)
    baseline = assert_electrical_raw_migration(expected, _content_with_unordered_class_metadata(new), old, new, source)
    assert baseline["raw_records_compared"] == len(expected) and baseline["source_circuits"] == 12
    document = ezdxf.read(io.StringIO(new.decode("utf-8-sig")))
    entities = [entity for entity in document.modelspace() if data(entity).get("cad_sheet_id") == "E-601"]
    groups = [tuple((tag.code, tag.value) for tag in group)
              for group in group_tags(ascii_tags_loader(io.StringIO(new.decode("utf-8-sig"))))]
    def index_of(entity):
        return next(index for index, group in enumerate(groups) if (5, entity.dxf.handle) in group)
    def change(entity, code, replacement):
        index = index_of(entity)
        position = next(at for at, (tag, _value) in enumerate(groups[index]) if tag == code)
        row = list(groups[index])
        row[position] = code, str(replacement)
        groups[index] = tuple(row)
    symbol = next(entity for entity in entities if entity.dxftype() == "INSERT")
    label = next(entity for entity in entities if "E_SLD_LABEL" in markers(entity))
    note = next(entity for entity in entities if "E_SLD_NOTE" in markers(entity))
    viewport, = [entity for entity in document.layout("E-601").query("VIEWPORT") if entity.dxf.id > 1]
    if mutation == "symbol_scale":
        change(symbol, 41, symbol.dxf.xscale + .1)
    elif mutation == "connection_endpoint":
        connection = next(entity for entity in entities if data(entity).get("connection_id"))
        change(connection, 10, connection.get_points("xy")[0][0] + 1.)
    elif mutation == "label_text":
        index = index_of(label)
        groups[index] = _replace_raw_mtext(groups[index], label.text + " WRONG")
    elif mutation == "label_position":
        change(label, 10, label.dxf.insert.x + 1.)
    elif mutation == "label_height":
        change(label, 40, label.dxf.char_height + 1.)
    elif mutation in {"missing_label", "missing_summary"}:
        del groups[index_of(label if mutation == "missing_label" else note)]
    elif mutation in {"summary_load", "summary_grounding"}:
        topology, _panel = build_electrical_models(source)
        summary = expected_sld_summary_notes(topology)
        original = summary["connected_load_va" if mutation == "summary_load" else "grounding.system"]
        replacement = f"Connected: {topology.connected_load_va + 1:g} VA" if mutation == "summary_load" else "System: WRONG"
        assert note.text.count(original) == 1
        index = index_of(note)
        groups[index] = _replace_raw_mtext(groups[index], note.text.replace(original, replacement))
    elif mutation == "paper_width":
        change(document.layout("E-601").dxf_layout, 44, 595.)
    elif mutation == "paper_media":
        change(document.layout("E-601").dxf_layout, 4, "ISO_full_bleed_A3_(420.00_x_297.00_MM)")
    elif mutation == "viewport_ratio":
        change(viewport, 45, viewport.dxf.view_height * 1.01)
    elif mutation == "viewport_clip":
        change(viewport, 12, viewport.dxf.view_center_point.x + 2. * viewport.dxf.view_height)
    elif mutation == "owner":
        index = next(index for index, group in enumerate(groups) if group[0] == (0, "ATTRIB"))
        style = next(entity for entity in document.styles)
        groups[index] = tuple((code, style.dxf.handle if code == 330 else value) for code, value in groups[index])
    elif mutation == "panel_load":
        cell = next(entity for entity in document.modelspace() if entity.dxftype() == "MTEXT"
                    and data(entity).get("cad_sheet_id") == "E-602" and data(entity).get("schedule_field") == "main_load_va")
        prefix, delimiter, number = cell.text.rpartition(";")
        assert delimiter and math.isfinite(float(number))
        index = index_of(cell)
        groups[index] = _replace_raw_mtext(groups[index], prefix + delimiter + str(float(number) + 1.))
    elif mutation == "unaffected_plan":
        entity = next(entity for entity in document.modelspace() if entity.dxftype() == "LWPOLYLINE"
                      and data(entity).get("cad_sheet_id") == "E-201")
        change(entity, 10, entity.get_points("xy")[0][0] + 1.)
    elif mutation == "symbol_definition":
        entity = next(entity for block in document.blocks if block.name.startswith("SCAFFOLD-E-")
                      for entity in block if entity.dxftype() == "LINE")
        change(entity, 10, entity.dxf.start.x + 1.)
    elif mutation == "layer_color":
        change(document.layers.get("E-TEXT"), 62, 3)
    else:
        index = index_of(symbol)
        assert sum(code == 1000 and value.startswith("source_model_hash=") for code, value in groups[index]) == 1
        groups[index] = tuple((code, "source_model_hash=" + "0" * 64 if code == 1000 and value.startswith("source_model_hash=") else value)
                              for code, value in groups[index])
    damaged = _serialize_raw_groups(groups)
    with pytest.raises(AssertionError, match=error):
        assert_electrical_raw_migration(expected, _content_with_unordered_class_metadata(damaged), old, damaged, source)
    assert asdict(source) == before


def test_actual_architecture_raw_migration_checks_complete_record_inventory(
    captured_source, actual_raw_replay, retained_discipline_records, tmp_path,
):
    source, old, new, expected = _architecture_raw_case(captured_source, actual_raw_replay, retained_discipline_records)
    before = asdict(source)
    evidence = assert_architecture_raw_migration(expected, _content_with_unordered_class_metadata(new),
        old, new, source)
    assert evidence == {"raw_records_compared": 2301, "raw_tags_compared": 47526,
        "source_dimensions": 26, "added_source_notes": 36, "source_roof_views": 6}
    (tmp_path / "architecture-raw-migration.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    assert asdict(source) == before


@pytest.mark.parametrize("mutation,error", [
    ("wall_vertex", "HISTORICAL_A_GEOMETRY_CHANGED"),
    ("roof_vertex", "R16-ROOF_VIEW_GEOMETRY"),
    ("hatch_vertex", "HISTORICAL_A_GEOMETRY_CHANGED"),
    ("hatch_pattern", "HISTORICAL_A_GEOMETRY_CHANGED"),
    ("dimension_definition", "HISTORICAL_A_GEOMETRY_CHANGED"),
    ("unused_dimension_vertex", "HISTORICAL_A_GEOMETRY_CHANGED"),
    ("attribute_owner", "HISTORICAL_A_RAW_TAG_CHANGED"),
    ("missing_source_note", "HISTORICAL_A_SOURCE_NOTE_INVENTORY"),
    ("source_note_text", "HISTORICAL_A_SOURCE_NOTE_TEXT"),
    ("source_note_height", "HISTORICAL_A_SOURCE_NOTE_FONT"),
    ("viewport_scale", "HISTORICAL_A_VIEWPORT_SCALE"),
    ("level_label", "HISTORICAL_A_RAW_TAG_CHANGED"),
    ("class_flags", "HISTORICAL_A_RAW_TAG_CHANGED"),
])
def test_architecture_migration_rejects_real_raw_corruption(
    captured_source, actual_raw_replay, retained_discipline_records, mutation, error,
):
    source, old, new, expected = _architecture_raw_case(captured_source, actual_raw_replay, retained_discipline_records)
    before = asdict(source)
    baseline = assert_architecture_raw_migration(expected, _content_with_unordered_class_metadata(new), old, new, source)
    assert baseline["raw_records_compared"] == len(expected) and baseline["source_dimensions"] == 26
    groups = [tuple((tag.code, tag.value) for tag in group)
              for group in group_tags(ascii_tags_loader(io.StringIO(new.decode("utf-8-sig"))))]
    def find(kind, marker=None):
        return next(index for index, group in enumerate(groups) if group[0] == (0, kind)
                    and (marker is None or (1000, marker) in group))
    numeric = True
    occurrence = 0
    delta = 1.
    if mutation == "wall_vertex":
        index, code = find("LWPOLYLINE", "ELEVATION_WALL"), 10
    elif mutation == "roof_vertex":
        index, code = find("LWPOLYLINE", "ELEVATION_ROOF_PROFILE"), 20
    elif mutation in {"hatch_vertex", "hatch_pattern"}:
        index = (find("HATCH", "SECTION_WALL_POCHE") if mutation == "hatch_vertex" else
                 next(index for index, group in enumerate(groups) if group[0] == (0, "HATCH")
                      and any(tag == 44 for tag, _ in group)
                      and any(tag == 1000 and value.startswith(("sheet_layout=ELEV-", "sheet_layout=SECTION-"))
                              for tag, value in group)))
        code, occurrence = (10, 1) if mutation == "hatch_vertex" else (44, 0)
    elif mutation == "dimension_definition":
        index, code = find("DIMENSION", "ELEVATION_DIMENSION"), 13
    elif mutation == "unused_dimension_vertex":
        references = {value for group in groups if group[0] in {(0, "INSERT"), (0, "DIMENSION")}
                      for tag, value in group if tag == 2}
        block = None
        for index, group in enumerate(groups):
            if group[0] == (0, "BLOCK"):
                block = next(value for tag, value in group if tag == 2)
            if block and block.startswith("*D") and block not in references and group[0] == (0, "LINE"):
                break
        else:
            raise AssertionError("ACTUAL_UNREFERENCED_DIMENSION_LINE_MISSING")
        code = 10
    elif mutation == "attribute_owner":
        index, code, numeric = find("ATTRIB"), 330, False
        replacement = next(value for tag, value in groups[find("STYLE")] if tag == 5)
    elif mutation in {"missing_source_note", "source_note_text", "source_note_height"}:
        index = find("TEXT", "ELEVATION_ROOF_SOURCE_GAP")
        if mutation == "missing_source_note":
            del groups[index]
        elif mutation == "source_note_text":
            code, numeric, replacement = 1, False, "MISSING SOURCE NOTE"
        else:
            code, delta = 40, -1.
    elif mutation == "viewport_scale":
        document = ezdxf.read(io.StringIO(new.decode("utf-8-sig")))
        viewport, = [entity for entity in document.layout("A-401").query("VIEWPORT") if entity.dxf.id > 1]
        index = next(index for index, group in enumerate(groups) if (5, viewport.dxf.handle) in group)
        code, delta = 45, -.01 * viewport.dxf.view_height
    elif mutation == "level_label":
        index, code, numeric, replacement = find("TEXT", "ELEVATION_LEVEL_LABEL"), 1, False, "WRONG FFL +99.000 m"
    else:
        index, code = find("CLASS"), 90
    if mutation != "missing_source_note":
        positions = [at for at, (tag, _value) in enumerate(groups[index]) if tag == code]
        assert len(positions) > occurrence, ("ACTUAL_MUTATION_FIELD_MISSING", mutation, index, code)
        target = positions[occurrence]
        row = list(groups[index])
        row[target] = code, (str(int(row[target][1]) + 1) if code == 90 else
                             str(float(row[target][1]) + delta)) if numeric else replacement
        groups[index] = tuple(row)
    damaged = _serialize_raw_groups(groups)
    with pytest.raises(AssertionError, match=error):
        assert_architecture_raw_migration(expected, _content_with_unordered_class_metadata(damaged), old, damaged, source)
    assert asdict(source) == before


def _historical_reference_content(name, body, source):
    if name == "S-STRUCTURAL-PRELIM.dxf":
        groups = _corrected_historical_foundation_content(body, source)
    elif name == "E-ELECTRICAL.dxf":
        groups = _historical_sld_with_measured_disclosure_band(body)
    else:
        groups = _content_with_unordered_class_metadata(body)
    return _historical_insert_child_owners(_historical_adaptive_layer_colors(groups))


def _historical_adaptive_layer_colors(groups):
    """Migrate only user-approved semantic layer colors in historical expected tags."""
    result = []
    old_colors = {"E-TEXT": 2, "E-PANEL": 2, "X-TBLK": 6}
    for group in groups:
        if group[0] == (0, "LAYER"):
            name = next(value for code, value in group if code == 2)
            base = next((base for base in old_colors if name == base or name.startswith(base + "-")), None)
            if base:
                color, = [value for code, value in group if code == 62]
                assert int(color) in {old_colors[base], 7}, ("HISTORICAL_UNEXPECTED_LAYER_COLOR", name, color)
                group = tuple((code, "7" if code == 62 else value) for code, value in group)
        result.append(group)
    return tuple(result)


def _historical_insert_child_owners(groups):
    """Migrate the proven old layout alias in expected bytes,never current output."""
    result = []
    parent = None
    for group in groups:
        kind = group[0][1]
        if kind == "ATTRIB":
            assert parent is not None, "HISTORICAL_ATTRIB_WITHOUT_INSERT"
            owners = [value for code, value in group if code == 330]
            assert len(owners) == 1 and owners[0] in parent, (
                "HISTORICAL_ATTRIB_UNRECOGNIZED_OWNER", owners, parent)
            group = tuple((code, parent[0] if code == 330 else value) for code, value in group)
        elif kind == "SEQEND" and parent is not None:
            owners = [value for code, value in group if code == 330]
            assert len(owners) == 1 and owners[0] in parent, "HISTORICAL_SEQEND_UNRECOGNIZED_OWNER"
            parent = None
        else:
            assert parent is None, "HISTORICAL_ATTRIB_SEQUENCE_NOT_CLOSED"
            if kind == "INSERT" and (66, "1") in group:
                handle, = [value for code, value in group if code == 5]
                owner, = [value for code, value in group if code == 330]
                parent = handle, owner
        result.append(group)
    assert parent is None, "HISTORICAL_ATTRIB_SEQUENCE_NOT_CLOSED"
    return tuple(result)


@pytest.mark.parametrize("member,count", [
    ("A-ARCH.dxf", 88), ("E-ELECTRICAL.dxf", 231), ("P-SANITARY.dxf", 88),
    ("S-STRUCTURAL-PRELIM.dxf", 22), ("dxf/floor-1.dxf", 121),
])
def test_historical_expected_raw_attributes_keep_exact_insert_parent(captured_source, member, count):
    record, members, _domains = captured_source
    raw = json.loads(members["source-input.json"])
    raw["export_id"] = record["reference_export_id"]
    source = GeneratorInput.from_dict(raw)
    with ZipFile(io.BytesIO(members["before-package.zip"])) as archive:
        body = archive.read(member)
    original = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
    parents = {child.dxf.handle: entity.dxf.handle for entity in original.entitydb.values()
               if entity.is_alive and entity.dxftype() == "INSERT" for child in entity.attribs}
    assert len(parents) == count
    expected = _historical_reference_content(member, body, source)
    observed = {}
    for group in expected:
        if group[0] != (0, "ATTRIB"):
            continue
        child, = [value for code, value in group if code == 5]
        owner, = [value for code, value in group if code == 330]
        assert child not in observed
        observed[child] = owner
    assert observed == parents, ("HISTORICAL_EXPECTED_ATTRIB_OWNER", member, observed, parents)


def test_historical_owner_migration_preserves_every_other_raw_tag(captured_source):
    _record, members, _domains = captured_source
    with ZipFile(io.BytesIO(members["before-package.zip"])) as archive:
        for name in sorted(path for path in archive.namelist() if path.endswith(".dxf")):
            original = _content_with_unordered_class_metadata(archive.read(name))
            migrated = _historical_insert_child_owners(original)
            assert len(original) == len(migrated)
            for before, after in zip(original, migrated, strict=True):
                assert len(before) == len(after)
                if before[0] != (0, "ATTRIB"):
                    assert before == after, ("HISTORICAL_NON_ATTRIB_CHANGED", name)
                    continue
                assert [(code, value) for code, value in before if code != 330] == [
                    (code, value) for code, value in after if code != 330]


@pytest.mark.parametrize("mutation", ["foreign_owner", "missing_seqend"])
def test_historical_owner_migration_rejects_unproved_raw_alias(captured_source, mutation):
    _record, members, _domains = captured_source
    with ZipFile(io.BytesIO(members["before-package.zip"])) as archive:
        groups = list(_content_with_unordered_class_metadata(archive.read("P-SANITARY.dxf")))
    if mutation == "foreign_owner":
        style = next(value for group in groups if group[0] == (0, "STYLE")
                     for code, value in group if code == 5)
        index = next(index for index, group in enumerate(groups) if group[0] == (0, "ATTRIB"))
        groups[index] = tuple((code, style if code == 330 else value) for code, value in groups[index])
        message = "HISTORICAL_ATTRIB_UNRECOGNIZED_OWNER"
    else:
        del groups[next(index for index, group in enumerate(groups) if group[0] == (0, "SEQEND"))]
        message = "HISTORICAL_ATTRIB_SEQUENCE_NOT_CLOSED"
    with pytest.raises(AssertionError, match=message):
        _historical_insert_child_owners(groups)
