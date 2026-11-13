"""Real retained routing source: exact masks, bounded work and unchanged CAD."""
import cProfile
from dataclasses import asdict
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import pytest
from ezdxf.lldxf.tagger import ascii_tags_loader
from ezdxf.lldxf.tags import group_tags
import ezdxf

from app.services.generators import orthogonal_annotation_route as routing
from app.services.generators.base import GeneratorInput
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.cad_export_metadata import serialize_cad_document
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.dxf_generator import DXFGenerator
from tests.helpers.archived_foundation_defects import assert_archived_foundation_defects


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_e201_actual_budget_source_20261107.zip"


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


@pytest.mark.asyncio
async def test_actual_failed_source_replay_preserves_reference_cad_and_numeric_proofs(captured_source, tmp_path):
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
        assert build_drawing_set_model(source).to_payload() == json.loads(previous.read(model_path))
        before_truth = verify_cad_package_truth(members["before-package.zip"])
        historical_failures = assert_archived_foundation_defects(members["before-package.zip"], before_truth)
        assert {r["check"] for r in before_truth["checks"] if not r["pass"]} == historical_failures, before_truth["errors"]
        assert len(before_truth["errors"]) == len(historical_failures) == 8
        result = await DXFGenerator().generate(source)
        assert asdict(source) == original
        (tmp_path / "actual-frozen-source-after.zip").write_bytes(result.content)
        truth = verify_cad_package_truth(result.content)
        assert truth["verdict"] == "PASS" and truth["truth_score"] == 100. and truth["errors"] == []
        with ZipFile(io.BytesIO(result.content)) as current:
            expected_cad = {floor["dxf_file"] for floor in manifest["floors"]} | {
                row["file_name"] for row in manifest["cad_package_contract"]["discipline_files"]}
            assert expected_cad == {name for name in current.namelist() if name.endswith(".dxf")}
            assert expected_cad == {name for name in previous.namelist() if name.endswith(".dxf")}
            for name in sorted(expected_cad):
                expected_content = _content_with_unordered_class_metadata(previous.read(name))
                if name == "S-STRUCTURAL-PRELIM.dxf":
                    expected_content = _corrected_historical_foundation_content(previous.read(name), source)
                elif name == "E-ELECTRICAL.dxf":
                    expected_content = _historical_sld_with_measured_disclosure_band(previous.read(name))
                assert _content_with_unordered_class_metadata(current.read(name)) == expected_content, name
                assert _class_keys(current.read(name)) == sorted(_class_keys(current.read(name)))
            for name in (model_path, "proofs/calculation_truth_audit.json", "proofs/standards_report.json"):
                assert current.read(name) == previous.read(name), f"ACTUAL_ROUTING_SOURCE_REGRESSION: {name}"
        repeated = await DXFGenerator().generate(source)
        assert asdict(source) == original
        with ZipFile(io.BytesIO(result.content)) as first, ZipFile(io.BytesIO(repeated.content)) as second:
            for name in (*sorted(expected_cad), model_path, "proofs/calculation_truth_audit.json", "proofs/standards_report.json"):
                assert first.read(name) == second.read(name), f"ACTUAL_ROUTING_FRESH_BYTE_NONDETERMINISM: {name}"
