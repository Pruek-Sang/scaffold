"""Source frontage must survive the actual package's local-to-WCS transform."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import uuid
from zipfile import ZipFile

import ezdxf
from ezdxf.math import Matrix44
import pytest
from shapely.geometry import LineString, Point, Polygon

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import build_cad_package_contract
from app.services.generators.drawing_set_model import build_drawing_set_model


@pytest.fixture
def actual_source():
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json").read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = GeneratorInput.from_dict(json.loads(raw))
    # Retained generator input predates export creation; this UNIT invocation
    # needs its own identity, not a fabricated engineering value or Cloud run.
    assert source.export_id is None
    source.export_id = uuid.uuid5(source.design_run_id, "unit-frontage-frame")
    # This historical two-storey ledger records riser endpoints, but predates
    # explicit stack zones. Bind the replay to those exact axes so that today's
    # wet-wall ranking cannot relocate outlets in this archived package.
    sanitary = source.house_ledger["sanitary"]
    routes = {row["route_id"]: row for row in sanitary["pipe_routes"]}
    assert not sanitary["riser_zones"]
    assert len(routes) == len(sanitary["pipe_routes"]) == 29
    assert {row["source_ref"]["source_model_hash"] for row in routes.values()} == {
        "1e36fa49f253d2a462db860017d46f75aa9dff23cd263e16797d4cde6ed26d6d"
    }
    riser = routes["SOIL-RISER-F01-F02"]
    assert (riser["start_floor_number"], riser["end_floor_number"]) == (1, 2)
    for floor, index in ((1, 0), (2, -1)):
        axis = riser["points"][index]
        if floor == 1:
            assert axis == pytest.approx(routes["STACK-OUT-01"]["points"][0])
        for system, dx, dy in (("SUPPLY", 3.0, .65), ("VENT", 0.0, 1.0)):
            point = routes[f"{system}-RISER-F01-F02"]["points"][index]
            assert (point["x_m"] - axis["x_m"], point["y_m"] - axis["y_m"]) == pytest.approx((dx, dy))
        sanitary["riser_zones"].append({
            "floor_number": floor, "zone_id": f"STACK-F{floor:02d}",
            "discipline": "sanitary", "source_ref": deepcopy(riser["source_ref"]), **axis,
        })
    # Only the in-memory unit replay receives an updated ledger digest.
    from app.services.house_source_ledger import _ledger_hash

    assert source.house_manifest["ledger_hash"] == source.house_ledger["ledger_hash"]
    source.house_manifest["ledger_hash"] = source.house_ledger["ledger_hash"] = _ledger_hash(source.house_ledger)
    from app.services.generators.mep_dxf_mapper import synchronize_dxf_composition_with_mep

    original = source.dxf_composition
    replay = synchronize_dxf_composition_with_mep(source)
    assert replay.site_boundary == original.site_boundary
    assert {r.route_id for r in replay.routes} == {r.route_id for r in original.routes}
    assert {(p.fixture_id, p.x_mm, p.y_mm) for p in replay.fixtures} == {
        (p.fixture_id, p.x_mm, p.y_mm) for p in original.fixtures
    }
    source.dxf_composition = replay
    return source


def test_frontage_replay_rejects_disconnected_supply(actual_source):
    from app.services.generators.drawing_set_model import DrawingSetModelError

    routes = actual_source.house_ledger["sanitary"]["pipe_routes"]
    branch = next(row for row in routes if row["route_id"] == "SUPPLY-01")
    branch["points"][-1]["x_m"] += 0.25
    with pytest.raises(DrawingSetModelError, match="fixture routes disconnected from system terminal"):
        build_drawing_set_model(actual_source)


@pytest.mark.parametrize("orientation,expected", [
    ("north", (0., 1.)), ("east", (1., 0.)), ("south", (0., -1.)), ("west", (-1., 0.)),
])
def test_actual_access_edge_faces_declared_compass_after_package_rotation(actual_source, orientation, expected):
    before = deepcopy(actual_source)
    site = actual_source.dxf_composition.site_boundary
    assert site is not None and len(site.access_points) == 1
    point = site.access_points[0]
    polygon = Polygon(site.vertices)
    edges = []
    for index, first in enumerate(site.vertices):
        second = site.vertices[(index + 1) % len(site.vertices)]
        if LineString([first, second]).distance(Point(point["x_mm"], point["y_mm"])) <= .01:
            edges.append((first, second))
    assert len(edges) == 1
    first, second = edges[0]
    dx, dy = second[0] - first[0], second[1] - first[1]
    length = math.hypot(dx, dy)
    outward = (-dy / length, dx / length)
    middle = ((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)
    if polygon.contains(Point(middle[0] + outward[0], middle[1] + outward[1])):
        outward = (-outward[0], -outward[1])
    contract = build_cad_package_contract(build_drawing_set_model(actual_source), orientation=orientation)
    angle = math.radians(-contract.coordinate_system.building_rotation_deg)
    world = (outward[0] * math.cos(angle) - outward[1] * math.sin(angle),
             outward[0] * math.sin(angle) + outward[1] * math.cos(angle))
    assert world == pytest.approx(expected, abs=1e-10), ("SOURCE_FRONTAGE_WCS_COMPASS_CONTRADICTION", world, expected)
    assert contract.coordinate_system.local_front_vector == pytest.approx(outward, abs=1e-10)
    assert contract.coordinate_system.orientation_basis == "source_access_frontage"
    assert actual_source == before


def test_conflicting_actual_access_frontages_cannot_silently_select_a_frame(actual_source):
    site = actual_source.dxf_composition.site_boundary
    assert site is not None
    # UNIT source mutation: a second sourced road/access has a different normal.
    a, b = site.vertices[1:3]
    site.road_frontages.append({"start_vertex_index": 1, "end_vertex_index": 2})
    site.access_points.append({"feature_id": "second-unit-frontage", "x_mm": (a[0] + b[0]) / 2,
                               "y_mm": (a[1] + b[1]) / 2})
    with pytest.raises(ValueError, match="ORIENTATION_FRONTAGE_AMBIGUOUS"):
        build_cad_package_contract(build_drawing_set_model(actual_source), orientation="north")


@pytest.mark.parametrize("edge_index,reverse", [(0, False), (1, True), (2, False), (3, True)])
def test_unit_source_frontage_selection_is_not_fixed_to_one_edge_or_winding(actual_source, edge_index, reverse):
    from app.services.generators.drawing_orientation import resolve_drawing_orientation

    site = actual_source.dxf_composition.site_boundary
    assert site is not None
    if reverse:
        site.vertices.reverse()
    a, b = site.vertices[edge_index], site.vertices[(edge_index + 1) % len(site.vertices)]
    site.road_frontages = [{"start_vertex_index": edge_index, "end_vertex_index": (edge_index + 1) % len(site.vertices)}]
    site.access_points = [{"feature_id": "unit-edge-selection", "x_mm": (a[0] + b[0]) / 2,
                           "y_mm": (a[1] + b[1]) / 2}]
    before = deepcopy(site)
    frame = resolve_drawing_orientation("east", site)
    first, second = site.vertices[edge_index], site.vertices[(edge_index + 1) % len(site.vertices)]
    dx, dy = second[0] - first[0], second[1] - first[1]
    nx, ny = -dy / math.hypot(dx, dy), dx / math.hypot(dx, dy)
    if Polygon(site.vertices).contains(Point((a[0] + b[0]) / 2 + nx, (a[1] + b[1]) / 2 + ny)):
        nx, ny = -nx, -ny
    angle = math.radians(-frame.building_rotation_deg)
    assert (nx * math.cos(angle) - ny * math.sin(angle), nx * math.sin(angle) + ny * math.cos(angle)) == pytest.approx((1., 0.), abs=1e-10)
    assert frame.frontage_edge == (edge_index, (edge_index + 1) % len(site.vertices))
    assert site == before


def test_no_frontage_keeps_explicit_legacy_basis_and_conflicting_roads_do_not(actual_source):
    from app.services.generators.drawing_orientation import resolve_drawing_orientation

    frame = resolve_drawing_orientation("east")
    assert (frame.building_rotation_deg, frame.north_arrow_deg, frame.local_front_vector, frame.basis) == (
        90., 180., (0., 1.), "legacy_positive_y")
    site = actual_source.dxf_composition.site_boundary
    assert site is not None
    site.access_points = []
    site.road_frontages = [{"start_vertex_index": 0, "end_vertex_index": 1}]
    single = resolve_drawing_orientation("north", site)
    assert single.basis == "source_single_frontage" and single.building_rotation_deg == 180.
    site.road_frontages.append({"start_vertex_index": 1, "end_vertex_index": 2})
    with pytest.raises(ValueError, match="ORIENTATION_FRONTAGE_AMBIGUOUS"):
        resolve_drawing_orientation("north", site)


@pytest.mark.parametrize("mutation", [None, "wrong_rotation", "missing_access", "missing_road", "wrong_compass"])
def test_independent_reader_measures_actual_wcs_road_not_contract_rotation(actual_source, tmp_path, mutation):
    from app.services.generators.cad_truth_gate import _verify_site_frontage_compass
    from tests.helpers.report_orientation_cad import render_actual_orientation
    from tests.helpers.report_rcp_cad import data, markers

    composition = actual_source.dxf_composition
    document = render_actual_orientation(composition, "north", tmp_path)
    contract = build_cad_package_contract(build_drawing_set_model(actual_source), orientation="north")
    angle = contract.coordinate_system.building_rotation_deg + (180 if mutation == "wrong_rotation" else 0)
    matrix = Matrix44.z_rotate(math.radians(-angle))
    for entity in document.modelspace():
        if data(entity).get("sheet_layout") == "SITE-PLAN":
            entity.transform(matrix)
    if mutation in {"missing_access", "missing_road"}:
        marker = "SITE_ACCESS" if mutation == "missing_access" else "ROAD_FRONTAGE"
        entity = next(row for row in document.modelspace() if marker in markers(row))
        document.modelspace().delete_entity(entity)
    coordinates = asdict(contract.coordinate_system)
    if mutation == "wrong_compass":
        coordinates["orientation"] = "east"
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    checks, errors = [], []
    _verify_site_frontage_compass(document=reopened, file_name="ACTUAL_COMPONENT_NOT_FULL_EXPORT.dxf",
        composition=asdict(composition), coordinate_contract=coordinates, checks=checks, errors=errors)
    assert len(checks) == 1 and checks[0]["check"].endswith(":site_frontage_compass")
    if mutation is None:
        assert checks[0]["pass"] and errors == []
        measurements = checks[0]["evidence"]["measurements"]
        assert len(measurements) == 1 and measurements[0]["angular_error_deg"] <= 1e-7
        assert measurements[0]["outward_wcs"] == pytest.approx((0., 1.), abs=1e-10)
    else:
        assert not checks[0]["pass"] and errors, (mutation, checks)


@pytest.mark.asyncio
async def test_actual_complete_package_preserves_source_and_physical_frontage(actual_source, tmp_path):
    from app.services.generators.cad_truth_gate import verify_cad_package_truth
    from app.services.generators.dxf_generator import DXFGenerator

    before = deepcopy(actual_source)
    model = build_drawing_set_model(actual_source)
    result = await DXFGenerator().generate(actual_source)
    assert actual_source == before
    (tmp_path / "actual-complete-frontage-package.zip").write_bytes(result.content)
    truth = verify_cad_package_truth(result.content)
    assert truth["verdict"] == "PASS" and truth["truth_score"] == 100. and truth["errors"] == [], truth["errors"]
    frontage, = [row for row in truth["checks"] if row["check"].endswith(":site_frontage_compass")]
    assert frontage["pass"] and frontage["evidence"]["measurements"][0]["angular_error_deg"] <= 1e-7
    with ZipFile(io.BytesIO(result.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model_path = manifest["drawing_set"]["proofs"]["model"]
        assert json.loads(archive.read(model_path)) == json.loads(json.dumps(model.to_payload(), default=str))
        files = [name for name in archive.namelist() if name.endswith(".dxf")]
        composition = actual_source.dxf_composition
        assert composition is not None
        expected_files = {f"dxf/floor-{floor.floor_number}.dxf" for floor in composition.floors} | {"A-ARCH.dxf"}
        if composition.devices or composition.circuits:
            expected_files.add("E-ELECTRICAL.dxf")
        if composition.fixtures or composition.routes:
            expected_files.add("P-SANITARY.dxf")
        if composition.footings is not None:
            expected_files.add("S-STRUCTURAL-PRELIM.dxf")
        assert set(files) == expected_files
        for name in files:
            document = ezdxf.read(io.StringIO(archive.read(name).decode()))
            assert document.dxfversion == "AC1024" and document.units == 4
            auditor = document.audit()
            assert auditor.errors == [] and auditor.fixes == [], name


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["A1", "A2", "X3"])
async def test_actual_archival_pdf_consumers_share_the_physical_frontage(actual_source, tmp_path, code):
    import pymupdf
    from app.services.generators.elevation_generator import ElevationGenerator
    from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
    from app.services.generators.site_plan_generator import SitePlanGenerator
    from tests.helpers.pdfa_validator import validate_pdfa_file
    from tests.helpers.report_orientation_cad import frontage_compass_readback, render_actual_orientation

    if code == "X3":
        from tests.semantic.test_future_document_quality import captured_pdf_source

        raw = (Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json").read_bytes()
        assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
        # X3 consumes typed GeometryData, unlike A1/A2's DXF handoff. Restore
        # captured DTOs with the existing full-value-asserting replay adapter.
        actual_source.geometry_data = captured_pdf_source(raw).geometry_data
    before = deepcopy(actual_source)
    source_document = render_actual_orientation(actual_source.dxf_composition, "north", tmp_path)
    record = frontage_compass_readback(source_document, actual_source.dxf_composition, "north")
    assert all(row["frontage_matches_front"] for row in record["frontages"])
    expected_vector = record["controls"]["north_vector_local"]
    generator = {"A1": FloorPlanPDFGenerator, "A2": ElevationGenerator, "X3": SitePlanGenerator}[code]()
    result = await generator.generate(actual_source)
    assert actual_source == before
    path = tmp_path / f"{code}-actual-frontage.pdf"
    path.write_bytes(result.content)
    validate_pdfa_file(path)
    with pymupdf.open(path) as pdf:
        placed = code == "X3" and result.metadata["setting_out"] is not None
        assert len(pdf) == {"A1": 2, "A2": 8, "X3": 1 + placed}[code]
        if code == "A1":
            from pypdf import PdfReader

            serialized_pages = PdfReader(io.BytesIO(result.content)).pages
            for page in pdf:
                scale = result.metadata["drawing_scales"][page.number]
                contents = serialized_pages[page.number].get_contents()
                assert contents is not None
                # The A1 strip is 4.5 mm high. Its five contiguous one-metre
                # segments must still measure five metres at the declared scale.
                bars = sorted(tuple(float(v) for v in args) for args, operation in contents.operations
                              if operation == b"re" and len(args) == 4 and abs(float(args[3]) - 4.5 * 72. / 25.4) < 1e-7)
                assert len(bars) == 5 and len({row[1] for row in bars}) == 1
                for index, (left, _, segment, _) in enumerate(bars):
                    assert segment * 25.4 / 72. * scale == pytest.approx(1000., abs=.002)
                    if index:
                        prior = bars[index - 1]
                        assert left == pytest.approx(prior[0] + prior[2], abs=1e-7)
                width = max(row[0] + row[2] for row in bars) - min(row[0] for row in bars)
                assert width * 25.4 / 72. * scale == pytest.approx(5000., abs=.002)
                assert f"SCALE 1:{scale}" in page.get_text()
        if code == "A2":
            titles = record["controls"]["titles"]
            line_views = result.metadata["pages"]
            materials = result.metadata["material_pages"]
            assert len(line_views) == len(materials) == 4
            assert [row["direction"] for row in materials] == [row["direction"] for row in line_views]
            for page, row in zip(pdf, [*line_views, *materials], strict=True):
                assert titles[row["direction"]] in page.get_text()
        else:
            unit = 72. / 25.4
            # The A1 side panel and X3 now use the same compact compass.
            diameter = 15. * unit
            stem_length = 11. * unit
            for page in pdf:
                paths = page.get_drawings()
                circles = [row["rect"] for row in paths if len(row["items"]) == 4
                           and all(item[0] == "c" for item in row["items"])
                           and abs(row["rect"].width - diameter) < .02 and abs(row["rect"].height - diameter) < .02]
                assert len(circles) == 1, (code, circles)
                circle = circles[0]
                center = ((circle.x0 + circle.x1) / 2, (circle.y0 + circle.y1) / 2)
                stems = [item for row in paths for item in row["items"] if item[0] == "l"
                         and math.dist(tuple(item[1]), center) < .02
                         and abs(math.dist(tuple(item[1]), tuple(item[2])) - stem_length) < .02]
                assert len(stems) == 1, (code, stems)
                stem = stems[0]
                length = math.dist(tuple(stem[1]), tuple(stem[2]))
                vector = ((stem[2].x - stem[1].x) / length, -(stem[2].y - stem[1].y) / length)
                assert vector == pytest.approx(expected_vector, abs=1e-6), (code, vector, expected_vector)
                wings = [item[2] - item[1] for row in paths for item in row["items"]
                         if item[0] == "l" and math.dist(item[1], stem[2]) < .02]
                assert len(wings) == 2
                dx, dy = vector[0], -vector[1]
                assert all(dx * wing.x + dy * wing.y < 0 for wing in wings)
                sides = sorted(dx * wing.y - dy * wing.x for wing in wings)
                assert sides == pytest.approx([-1.925 * unit, 1.925 * unit], abs=.02)
                assert any(word[4] == ("N" if code == "A1" else "North")
                           and math.dist(((word[0] + word[2]) / 2, (word[1] + word[3]) / 2), stem[2]) < 10 * unit
                           for word in page.get_text("words"))
        pdf[0].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5)).save(tmp_path / f"{code}-actual-frontage.png")
