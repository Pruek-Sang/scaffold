"""One product record may answer only its own fixture, at its own point, in its own Run."""
from copy import deepcopy
from dataclasses import replace
import io
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import ezdxf
import pytest

from app.services.generators.base import DXFFixtureInput
from app.services.generators.cad_package_contract import (
    build_cad_package_contract, with_sanitary_fixture_source_gaps,
)
from app.services.generators.cad_truth_gate import _verify_sheet_contracts
from app.services.generators.sanitary_installation_evidence import (
    CLEARANCE, CODES, HOST, OUTLET, SCHEMA, gap_fixtures, installation_points, missing_th,
)
from app.services.generators.source_gap_evidence import review_source_gaps
from app.services.generators.warning_register import build_warning_register, register_html

RUN = "run-1"
ARCHIVE = Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_api_one_floor_20261106.zip"


def document(model):
    return {"title": f"{model} installation drawing", "model": model, "sha256": "a" * 64, "page": 2}


def record(fixture, *, run=RUN, wall="north", at, model, size, rear, outlets, clear, mounting="floor"):
    return {
        "schema": SCHEMA, "design_run_id": run, "fixture_id": fixture["fixture_id"],
        "fixture_type": fixture["fixture_type"], "room_id": fixture["room_id"], "floor_number": fixture["floor_number"],
        "product": {"status": "SELECTED", "selected_by": "customer", "selection_ref": "selection sheet 1",
                    "manufacturer": "UNIT MAKER", "model": model, "width_mm": size[0], "depth_mm": size[1],
                    "rear_mm": rear, "document": document(model)},
        "host": {"mounting": mounting, "wall_segment_id": wall, "wall_finish_mm": 25.0, "floor_finish_mm": 0.0,
                 "source_ref": "engineer setting-out sheet 1"},
        "setting_out": {"x_mm": at[0], "y_mm": at[1]},
        "outlets": {"document": document(model), "points": [
            {"service": s, "across_mm": x, "front_mm": y, "above_floor_mm": z} for s, x, y, z in outlets]},
        "clearance": {"document": document(model), "front_mm": clear[0], "left_mm": clear[1], "right_mm": clear[2]},
    }


def house():
    """A 3 x 3 m unit room. The north wall face is y=2925 and its finish is 25 mm. Not a project source."""
    corners = {"south": (0, 0, 3000, 0), "east": (3000, 0, 3000, 3000), "north": (3000, 3000, 0, 3000), "west": (0, 3000, 0, 0)}
    walls = [{"id": key, "start_x_mm": float(a), "start_y_mm": float(b), "end_x_mm": float(c), "end_y_mm": float(d),
              "thickness_mm": 150.0} for key, (a, b, c, d) in corners.items()]
    room = {"id": "bath", "name": "Bathroom 1", "boundary_vertices": [[0, 0], [3000, 0], [3000, 3000], [0, 3000]]}
    door = {"id": "d1", "opening_type": "door", "opening_subtype": "single_swing", "host_wall_segment_id": "south",
            "room_id": "bath", "connects_to_room_id": "hall", "position_along_wall_mm": 300.0, "width_mm": 800.0,
            "swing_side": "left", "swing_direction": "inward"}
    wc = {"fixture_id": "wc-1", "fixture_type": "water_closet", "x_mm": 2200.0, "y_mm": 2500.0, "drain_size_mm": 100.0,
          "source_ref": {"display_id": "L01-WC-01"},
          "supply_size_mm": 15.0, "presentation": {"width_mm": 500.0, "depth_mm": 760.0, "rotation_deg": 0.0}}
    lav = {"fixture_id": "lav-1", "fixture_type": "lavatory", "x_mm": 900.0, "y_mm": 2675.0, "drain_size_mm": 40.0,
           "source_ref": {"display_id": "L01-LAV-01"},
           "supply_size_mm": 15.0, "presentation": {"width_mm": 600.0, "depth_mm": 450.0, "rotation_deg": 0.0}}
    for row in (wc, lav):
        row.update(room_id="bath", floor_number=1)
    wc["installation_evidence"] = record(
        wc, at=(2200.0, 2900.0), model="WC-9", size=(374.0, 740.0), rear=20.0, clear=(600.0, 100.0, 100.0),
        outlets=[("drainage", 0.0, 305.0, 0.0), ("supply_cold", -180.0, 0.0, 180.0)])
    lav["installation_evidence"] = record(
        lav, at=(900.0, 2900.0), model="LAV-9", size=(500.0, 450.0), rear=0.0, clear=(500.0, 50.0, 50.0), mounting="wall",
        outlets=[("drainage", 0.0, 0.0, 530.0), ("supply_cold", 100.0, 0.0, 550.0)])
    ends = {("wc-1", "drainage"): (2200.0, 2595.0, 0.0), ("wc-1", "supply_cold"): (2020.0, 2900.0, 180.0),
            ("lav-1", "drainage"): (900.0, 2900.0, 530.0), ("lav-1", "supply_cold"): (1000.0, 2900.0, 550.0)}
    routes = [{"route_id": f"{f}-{s}", "route_type": s, "fixture_id": f, "vertices": [
        {"x_mm": x, "y_mm": y, "z_mm": z}, {"x_mm": 100.0, "y_mm": 100.0, "z_mm": -500.0}]} for (f, s), (x, y, z) in ends.items()]
    return {"fixtures": [wc, lav], "routes": routes, "columns": [], "floors": [{
        "floor_id": "f1", "floor_number": 1, "level_z_mm": 0.0, "rooms": [room], "wall_segments": walls, "openings": [door]}]}


def lacking(composition, run=RUN):
    return {point.fixture_id: {code: point.missing(code) for code in CODES} for point in installation_points(composition, run)}


ALL = lambda *items: dict.fromkeys(CODES, items)  # noqa: E731


def test_complete_records_answer_every_code():
    source = house()
    before = deepcopy(source)
    assert lacking(source) == {"wc-1": ALL(), "lav-1": ALL()}
    assert source == before
    payload = {"lineage": {"design_run_id": RUN}, "validation": {"errors": []}, "composition": source}
    review = review_source_gaps(SimpleNamespace(design_run_id=RUN, spec_json={}), payload)
    closed = [row for row in review.resolved if row.code in CODES]
    assert {row.code for row in closed} == set(CODES)
    assert all("Engineer approval" in row.remaining for row in closed)


def test_one_missing_record_keeps_the_code_and_names_only_that_fixture():
    source = house()
    del source["fixtures"][1]["installation_evidence"]
    points = installation_points(source, RUN)
    for code, item in ((HOST, "host"), (OUTLET, "outlet_drawing"), (CLEARANCE, "clearance_drawing")):
        assert gap_fixtures(points, code) == [{
            "fixture_id": "lav-1", "display_id": "L01-LAV-01", "fixture_type": "lavatory", "room_id": "bath",
            "room_name": "Bathroom 1", "floor_number": 1, "model": None, "missing": ["product", item]}]
    review = review_source_gaps(SimpleNamespace(design_run_id=RUN, spec_json={}), {
        "lineage": {"design_run_id": RUN}, "composition": source})
    assert not review.codes.intersection(CODES)


@pytest.mark.parametrize(("path", "value", "reason"), (
    (("design_run_id",), "run-2", "wrong_run"), (("fixture_id",), "wc-2", "wrong_fixture"),
    (("room_id",), "other-bath", "wrong_room"), (("floor_number",), 2, "wrong_floor"),
    (("fixture_type",), "lavatory", "wrong_type"), (("product", "document", "model"), "WC-10", "wrong_model"),
    (("product", "status"), "CANDIDATE_ONLY", "product"), (("product", "selected_by"), "system", "product"),
    (("product", "document", "sha256"), "", "unreadable"), (("schema",), "other/1", "unreadable"),
))
def test_foreign_or_unselected_evidence_answers_nothing(path, value, reason):
    source = house()
    target = source["fixtures"][0]["installation_evidence"]
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assert lacking(source) == {"wc-1": ALL(reason), "lav-1": ALL()}


def test_records_of_two_rooms_cannot_be_swapped():
    source = house()
    other = {**source["floors"][0]["rooms"][0], "id": "bath-2", "name": "Bathroom 2"}
    source["floors"][0]["rooms"].append(other)
    second = deepcopy(source["fixtures"][0])
    second.update(fixture_id="wc-2", room_id="bath-2")
    second["installation_evidence"].update(fixture_id="wc-2", room_id="bath-2")
    source["fixtures"].append(second)
    first, last = source["fixtures"][0]["installation_evidence"], second["installation_evidence"]
    first["room_id"], last["room_id"] = last["room_id"], first["room_id"]
    result = lacking(source)
    assert result["wc-1"] == result["wc-2"] == ALL("wrong_room")
    assert result["lav-1"] == ALL()


@pytest.mark.parametrize(("section", "reason"), (("outlets", OUTLET), ("clearance", CLEARANCE)))
def test_each_drawing_must_be_for_the_selected_model(section, reason):
    source = house()
    source["fixtures"][0]["installation_evidence"][section]["document"]["model"] = "WC-10"
    assert lacking(source)["wc-1"] == {**ALL(), reason: ("wrong_model",)}


def test_a_pipe_end_away_from_the_product_outlet_stays_open():
    source = house()
    source["routes"][0]["vertices"][0]["y_mm"] -= 95.0
    assert lacking(source)["wc-1"] == {**ALL(), OUTLET: ("pipe_off:drainage 95 mm",)}
    for vertex in source["routes"][0]["vertices"]:
        vertex["z_mm"] = None
    assert lacking(source)["wc-1"][OUTLET] == ("pipe_level:drainage",)
    source["routes"][0]["fixture_id"] = "lav-1"
    assert lacking(source)["wc-1"][OUTLET] == ("pipe:drainage",)
    source["fixtures"][0]["installation_evidence"]["outlets"]["points"].pop()
    assert lacking(source)["wc-1"][OUTLET] == ("outlet:supply_cold", "pipe:drainage")


def test_the_symbol_centre_is_not_an_outlet():
    source = house()
    for route in source["routes"][:2]:
        route["vertices"][0].update(x_mm=2200.0, y_mm=2500.0)
    assert lacking(source)["wc-1"][OUTLET] == ("pipe_off:drainage 95 mm", "pipe_off:supply_cold 439 mm")


@pytest.mark.parametrize(("change", "reason"), (
    (lambda s: s["fixtures"][0]["installation_evidence"]["clearance"].update(front_mm=2200.0), "clear_wall"),
    (lambda s: s["floors"][0]["openings"][0].update(position_along_wall_mm=1700.0, width_mm=1000.0)
     or s["fixtures"][0]["installation_evidence"]["clearance"].update(front_mm=1300.0), "clear_door"),
    (lambda s: s["floors"][0]["openings"][0].update(swing_side=None), "door_swing"),
    (lambda s: s["columns"].append({"floor_id": "f1", "x_mm": 2200.0, "y_mm": 1700.0, "width_mm": 200.0, "depth_mm": 200.0}),
     "clear_column"),
    (lambda s: s["fixtures"][0]["installation_evidence"]["clearance"].update(left_mm=1000.0), "clear_fixture:L01-LAV-01"),
))
def test_an_installation_clash_keeps_only_the_clearance_open(change, reason):
    source = house()
    change(source)
    assert lacking(source)["wc-1"] == {**ALL(), CLEARANCE: (reason,)}


def test_an_unsettled_position_cannot_support_its_measurements():
    source = house()
    source["fixtures"][0]["installation_evidence"]["host"]["wall_segment_id"] = "west"
    assert lacking(source)["wc-1"] == {HOST: ("host_wall",), OUTLET: ("host",), CLEARANCE: ("host",)}
    source = house()
    source["fixtures"][0]["installation_evidence"]["product"]["width_mm"] = 640.0
    assert lacking(source)["wc-1"][HOST] == ("drawn_footprint",)


@pytest.mark.parametrize("broken", (True, [], "x", {"schema": SCHEMA}, 7))
def test_malformed_evidence_never_closes_or_raises(broken):
    source = house()
    source["fixtures"][0]["installation_evidence"] = broken
    result = lacking(source)["wc-1"]
    assert all(result[code] for code in CODES)


def test_the_record_survives_the_drawing_transport():
    fixture = {"id": "00000000-0000-0000-0000-000000000001", "fixture_type": "lavatory", "x_mm": 1.0, "y_mm": 2.0}
    assert DXFFixtureInput.from_dict(fixture).installation_evidence is None
    assert DXFFixtureInput.from_dict({**fixture, "installation_evidence": {"a": 1}}).installation_evidence == {"a": 1}


@pytest.fixture(scope="module")
def archive():
    """A frozen package whose floor drain really ends at its symbol. No product was selected for it."""
    raw = ARCHIVE.read_bytes()
    with ZipFile(io.BytesIO(raw)) as source:
        manifest = json.loads(source.read("manifest.json"))
        model = json.loads(source.read("proofs/drawing_set_model.json"))
        old = json.loads(source.read("proofs/cad_package_contract.json"))
        sheet = source.read("P-SANITARY.dxf").decode("utf-8-sig")
    return manifest, model, old, sheet


def with_drain_record(model, run):
    """Add a UNIT record to the first floor drain. It tests the rule and is not a product choice."""
    changed = deepcopy(model)
    drain = next(row for row in changed["composition"]["fixtures"] if row["fixture_type"] == "floor_drain")
    drain["installation_evidence"] = record(
        drain, run=run, at=(drain["x_mm"], drain["y_mm"] + 50.0), model="FD-9", size=(100.0, 100.0), rear=0.0,
        outlets=[("drainage", 0.0, 50.0, 0.0)], clear=(0.0, 0.0, 0.0))
    level = next(row for row in changed["composition"]["floors"] if row["floor_number"] == drain["floor_number"])["level_z_mm"]
    for route in changed["composition"]["routes"]:
        if route["route_type"] == "drainage" and route.get("fixture_id") == drain["fixture_id"]:
            for vertex in route["vertices"]:
                vertex["z_mm"] = level  # This old archive has no pipe levels.
    return changed, str(drain["fixture_id"])


def contract_of(manifest, model, old):
    frame = old["coordinate_system"]
    return build_cad_package_contract(
        model, orientation=frame["orientation"], orientation_source_status=frame["source_status"],
        lineage_override={key: manifest[key] for key in ("project_id", "spec_id", "design_run_id", "export_id")})


def test_the_package_names_only_the_fixtures_that_lack_evidence(archive):
    manifest, model, old, _sheet = archive
    changed, drain = with_drain_record(model, manifest["design_run_id"])
    count = len(model["composition"]["fixtures"])
    plain, partial = contract_of(manifest, model, old), contract_of(manifest, changed, old)
    for package, open_count in ((plain, count), (partial, count - 1)):
        sanitary, = [file for file in package.files if file.discipline == "sanitary"]
        rows = [gap for gap in sanitary.gaps if gap.code in CODES]
        assert {gap.code for gap in rows} == set(CODES)
        assert all(len(gap.fixtures) == open_count for gap in rows)
        assert all(("Open at" in gap.message) is (package is partial) for gap in rows)
        assert all(sheet.source_status == "needs_engineer_input" for sheet in sanitary.sheets)
    assert all(drain not in {point.fixture_id for point in gap.fixtures}
               for file in partial.files for gap in file.gaps)


def test_a_closed_fixture_never_upgrades_a_status(archive):
    manifest, model, old, _sheet = archive
    changed, drain = with_drain_record(model, manifest["design_run_id"])
    base = contract_of(manifest, model, old)
    bare = replace(base, files=tuple(replace(
        file, gaps=tuple(gap for gap in file.gaps if gap.code not in CODES),
        sheets=tuple(replace(sheet, gap_codes=tuple(code for code in sheet.gap_codes if code not in CODES))
                     for sheet in file.sheets)) for file in base.files))
    only = {**changed["composition"],
            "fixtures": [row for row in changed["composition"]["fixtures"] if row["fixture_id"] == drain]}
    result = with_sanitary_fixture_source_gaps(bare, only)
    sanitary, = [file for file in result.files if file.discipline == "sanitary"]
    assert not {gap.code for gap in sanitary.gaps}.intersection(CODES)
    assert not any(set(sheet.gap_codes).intersection(CODES) for sheet in sanitary.sheets)
    assert sanitary.final_status == "NEEDS_ENGINEER_INPUT"
    assert all(sheet.source_status == "needs_engineer_input" for sheet in sanitary.sheets)


@pytest.mark.parametrize("mutation", ("none", "drops_an_open_fixture", "keeps_a_closed_fixture", "changes_a_reason",
                                      "hides_the_list", "evidence_of_another_run"))
def test_the_saved_package_reader_recomputes_each_fixture(archive, mutation):
    manifest, model, old, sheet_text = archive
    changed, drain = with_drain_record(model, manifest["design_run_id"])
    payload = contract_of(manifest, changed, old).to_payload()
    sanitary, = [file for file in payload["files"] if file["discipline"] == "sanitary"]
    row = next(gap for gap in sanitary["gaps"] if gap["code"] == OUTLET)
    if mutation == "drops_an_open_fixture":
        row["fixtures"].pop()
    elif mutation == "keeps_a_closed_fixture":
        row["fixtures"].append({**row["fixtures"][0], "fixture_id": drain})
    elif mutation == "changes_a_reason":
        row["fixtures"][0]["missing"] = ["outlet_drawing"]
    elif mutation == "hides_the_list":
        del row["fixtures"]
    elif mutation == "evidence_of_another_run":
        changed, _ = with_drain_record(model, "another-run")
    checks, errors = [], []
    summary, = [file for file in manifest["cad_package_contract"]["discipline_files"]
                if file["file_name"] == "P-SANITARY.dxf"]
    _verify_sheet_contracts(
        document=ezdxf.read(io.StringIO(sheet_text)), file_name="P-SANITARY.dxf", discipline="sanitary",
        contract=sanitary, sheet_summaries=summary["sheets"],
        lineage={key: str(manifest[key]) for key in ("project_id", "spec_id", "design_run_id", "export_id")},
        drawing_model_hash=payload["drawing_model_hash"], composition=changed["composition"], checks=checks, errors=errors)
    results = [check for check in checks if check["check"].endswith(":fixture_installation_disclosure")]
    assert results and all(check["pass"] is (mutation == "none") for check in results)


def test_the_register_shows_each_point_and_asks_one_question():
    source = house()
    del source["fixtures"][1]["installation_evidence"]
    points = installation_points(source, RUN)
    ledger = {"run_id": RUN, "gaps": [{"code": code, "discipline": "sanitary", "severity": "blocking", "message": "open",
                                       "file_name": "P-SANITARY.dxf", "fixtures": gap_fixtures(points, code)} for code in CODES]}
    register = build_warning_register(run_id=RUN, engineering_gaps=ledger, spec_json={})
    asked = [row for row in register["questions"] if row["id"] == "sanitary_products"]
    assert len(asked) == 1 and asked[0]["codes"] == sorted(CODES)
    page = register_html(register).decode()
    assert "L01-LAV-01 · Bathroom 1 · ชั้น 1" in page and missing_th("product") in page and "L01-WC-01" not in page
    for gap in ledger["gaps"]:
        gap["fixtures"][0]["missing"] = ["pipe_off:drainage 95 mm"]
    settled = build_warning_register(run_id=RUN, engineering_gaps=ledger, spec_json={})
    assert not [row for row in settled["questions"] if row["id"] == "sanitary_products"]
