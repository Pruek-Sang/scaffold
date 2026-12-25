"""Building sections must show the foundations of the structural plan and schedule."""
from __future__ import annotations

import copy
import uuid
from dataclasses import asdict
from typing import Any

import ezdxf
import pymupdf
import pytest

from app.services.calculators.foundation_source import foundation_top_level_m
from app.services.generators.base import DXFFloorInput, DXFFootingInput, DXFSectionLineInput
from app.services.generators.cad_truth_gate import _verify_section_foundations
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_section_elevation_views import draw_section_views
from app.services.generators.section_foundations import (
    NO_FOUNDATION_NOTE,
    fit_footing_labels,
    section_foundation_sources,
    section_foundations,
)

# Grid positions, pad sizes and section marks of the two reviewed houses, in metres and millimetres.
HOUSES: dict[str, dict[str, Any]] = {
    "HIP": {
        "floors": [(1, 0.0), (2, 3200.0)],
        "pads": {"F1": (2.075, 3.075, 1.65, .40), "F2": (2.075, 8.875, 2.35, .45), "F3": (2.075, 13.925, 2.10, .50),
                 "F4": (7.875, 3.075, 2.00, .40), "F5": (7.875, 8.875, 3.20, .45), "F6": (7.875, 13.925, 2.75, .50),
                 "F7": (12.425, 3.075, 1.95, .50), "F8": (12.425, 8.875, 2.70, .50), "F9": (12.425, 13.925, 1.75, .45)},
        "A-A": ((1075.0, 8500.0), (13425.0, 8500.0), "looking_north"),
        "B-B": ((8535.0, 2075.0), (8535.0, 14925.0), "looking_west"),
        "top": -650.0,
        "expected": {"A-A": ("cut", {"F2": (-175.0, 2175.0), "F5": (5200.0, 8400.0), "F8": (10000.0, 12700.0)}),
                     "B-B": ("cut", {"F4": (0.0, 2000.0), "F5": (5200.0, 8400.0), "F6": (10475.0, 13225.0)})},
    },
    "MUJI": {
        "floors": [(1, 500.0)],
        "pads": {"F1": (2.075, 3.075, 1.00, .40), "F2": (2.075, 8.875, 1.00, .40), "F3": (5.375, 3.075, 1.45, .40),
                 "F4": (5.375, 8.875, 1.70, .40), "F5": (5.375, 13.425, 1.15, .40), "F6": (8.825, 8.875, 1.75, .40),
                 "F7": (8.825, 13.425, 1.60, .40), "F8": (12.425, 3.075, 1.65, .40), "F9": (12.425, 8.875, 1.85, .40),
                 "F10": (12.425, 13.425, 1.20, .40)},
        "A-A": ((1975.0, 8250.0), (13025.0, 8250.0), "looking_north"),
        "B-B": ((7250.0, 2475.0), (7250.0, 14025.0), "looking_west"),
        "top": -150.0,
        "expected": {"A-A": ("cut", {"F4": (2550.0, 4250.0), "F6": (5975.0, 7725.0), "F9": (9525.0, 11375.0)}),
                     "B-B": ("projected", {"F3": (-125.0, 1325.0), "F4": (5550.0, 7250.0), "F5": (10375.0, 11525.0)})},
    },
}


def house(name: str) -> tuple[list[DXFFloorInput], dict[str, list[dict[str, Any]]], list[DXFSectionLineInput]]:
    data = HOUSES[name]
    floors = [DXFFloorInput(uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}-{number}"), number, level,
                            [], [], [], [], slab_thickness_mm=150.0) for number, level in data["floors"]]
    foundations, columns = [], []
    for code, (x, y, size, depth) in data["pads"].items():
        foundations.append({"footing_code": code, "foundation_type": "isolated", "x_m": x - size / 2,
                            "y_m": y - size / 2, "center_x_m": x, "center_y_m": y,
                            "width_m": size, "length_m": size, "depth_m": depth})
        columns.append({"id": f"C-{code}", "floor_number": 1, "x_m": x, "y_m": y,
                        "section_width_m": .2, "section_depth_m": .2})
    lines = [DXFSectionLineInput(section, *data[section][0], *data[section][1], data[section][2], "calculated")
             for section in ("A-A", "B-B")]
    return floors, {"foundations": foundations, "columns": columns}, lines


def drawing(
    floors: list[DXFFloorInput], source: dict[str, list[dict[str, Any]]] | None,
    lines: list[DXFSectionLineInput], footings: DXFFootingInput | None = None,
) -> Any:
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    for layer in ("A-ELEV", "A-ANNO", "A-WALL", "A-WIND", "C-FOOT"):
        document.layers.new(layer)
    draw_section_views(document.modelspace(), floors, None, footings, lines, offset_x=2000, offset_y=1000,
                       audit_tag="unit-foundations", foundation_sources=source)
    return document


def composition(
    floors: list[DXFFloorInput], source: dict[str, list[dict[str, Any]]], lines: list[DXFSectionLineInput],
) -> dict[str, Any]:
    return {
        "floors": [asdict(floor) for floor in floors], "section_lines": [asdict(line) for line in lines],
        "structural_v2": {"footings": [{
            "id": row["footing_code"],
            **{f"{key}_mm": row[f"{key}_m"] * 1000 for key in ("x", "y", "width", "length", "depth")},
        } for row in source["foundations"]]},
    }


def verify(document: Any, payload: dict[str, Any]) -> list[str]:
    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    _verify_section_foundations(document=document, file_name="A-ARCH.dxf", composition=payload,
                                tolerance_mm=.5, checks=checks, errors=errors)
    assert len(checks) == len(payload["section_lines"])
    return errors


def tags(entity: Any) -> list[str]:
    return [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)] if entity.has_xdata(APPID_SCAFFOLD) else []


def marked(document: Any, marker: str, *required: str) -> list[Any]:
    return [entity for entity in document.modelspace() if {marker, *required} <= set(tags(entity))]


@pytest.mark.parametrize("section", ["A-A", "B-B"])
@pytest.mark.parametrize("name", ["HIP", "MUJI"])
def test_section_uses_the_codes_sizes_and_positions_of_the_structural_plan(name: str, section: str) -> None:
    floors, source, _ = house(name)
    start, end, direction = HOUSES[name][section]
    status, expected = HOUSES[name]["expected"][section]
    rows = section_foundations(source, floors, start, end, direction)
    assert {row.code: (row.bounds[0], row.bounds[2]) for row in rows} == {
        code: pytest.approx(span, abs=.01) for code, span in expected.items()}
    for row in rows:
        depth = HOUSES[name]["pads"][row.code][3] * 1000
        assert row.projection == status and row.level_assumed
        assert (row.bounds[1], row.bounds[3]) == pytest.approx((HOUSES[name]["top"] - depth, HOUSES[name]["top"]))
        (pedestal,) = row.supports
        assert pedestal.kind == "pedestal"
        assert pedestal.bounds[1::2] == pytest.approx((HOUSES[name]["top"], floors[0].level_z_mm - 150.0))
        # The code must stay clear of the grid axis through the column.
        assert pedestal.bounds[2] < row.label_station() or row.label_station() < pedestal.bounds[0]


@pytest.mark.parametrize("name", ["HIP", "MUJI"])
def test_drawn_section_passes_the_independent_foundation_check(name: str) -> None:
    floors, source, lines = house(name)
    document = drawing(floors, source, lines)
    assert verify(document, composition(floors, source, lines)) == []
    for line in lines:
        status, expected = HOUSES[name]["expected"][line.section_id]
        owned = f"section_id={line.section_id}"
        assert {entity.dxf.text for entity in marked(document, "SECTION_FOOTING_LABEL", owned)} == set(expected)
        outlines = marked(document, "SECTION_FOOTING", owned)
        assert {entity.dxf.linetype for entity in outlines} == {"CONTINUOUS" if status == "cut" else "BYLAYER"}
        notes = [entity.dxf.text for entity in marked(document, "SECTION_NOTE", owned)]
        assert any("assumed" in note and "soil" in note for note in notes)
        assert ("FOUNDATION IN PROJECTION" in notes) is (status == "projected")


def test_section_check_rejects_missing_swapped_duplicate_moved_resized_and_hidden_footings() -> None:
    floors, source, lines = house("HIP")
    payload = composition(floors, source, lines)

    def pad(document: Any, code: str, section: str = "A-A") -> Any:
        (entity,) = marked(document, "SECTION_FOOTING", f"footing_id={code}", f"section_id={section}")
        return entity

    def swap(document: Any) -> None:
        for old, new in (("F2", "F5"), ("F5", "F2")):
            entity = [row for row in marked(document, "SECTION_FOOTING", "section_id=A-A")
                      if f"width_mm={HOUSES['HIP']['pads'][old][2] * 1000:g}" in tags(row)][0]
            entity.set_xdata(APPID_SCAFFOLD, [
                (1000, f"footing_id={new}" if tag.startswith("footing_id=") else tag) for tag in tags(entity)])

    def resize(document: Any) -> None:
        entity = pad(document, "F5")
        points = list(entity.get_points("xy"))
        entity.set_points([(x + (100 if index in (1, 2) else 0), y) for index, (x, y) in enumerate(points)],
                          format="xy")

    def relabel(document: Any) -> None:
        (label,) = marked(document, "SECTION_FOOTING_LABEL", "footing_id=F8", "section_id=A-A")
        label.dxf.text = "F1"

    changes = {
        "cut footings differ": lambda document: document.modelspace().delete_entity(pad(document, "F5")),
        "size, position or level differs": swap,
        "drawn more than once": lambda document: document.modelspace().add_entity(pad(document, "F5").copy()),
        "F2: size, position": lambda document: pad(document, "F2").translate(0, -100, 0),
        "F5: size, position": resize,
        "F8: outline is hidden": lambda document: pad(document, "F8").dxf.set("invisible", 1),
        "F8: footing label": relabel,
    }
    for message, change in changes.items():
        document = drawing(floors, source, lines)
        assert verify(document, payload) == []
        change(document)
        assert any(message in error for error in verify(document, payload)), message


def other_hand(name: str, section: str) -> tuple[list[DXFFloorInput], dict[str, list[dict[str, Any]]], list[DXFSectionLineInput]]:
    """Mirror one house on a 14.5 m wide lot. The section keeps its south to north line."""
    floors, source, lines = house(name)
    for row in source["foundations"]:
        row.update(x_m=14.5 - row["x_m"] - row["width_m"], center_x_m=14.5 - row["center_x_m"])
    for row in source["columns"]:
        row["x_m"] = 14.5 - row["x_m"]
    (line,) = [row for row in lines if row.section_id == section]
    line.start_x_mm, line.end_x_mm = 14500.0 - line.start_x_mm, 14500.0 - line.end_x_mm
    return floors, source, [line]


def test_missed_cut_shows_the_row_ahead_on_either_hand() -> None:
    floors, source, _ = house("MUJI")
    (start, end, _), left = HOUSES["MUJI"]["B-B"], {"F3", "F4", "F5"}
    assert {row.code for row in section_foundations(source, floors, start, end, "looking_west")} == left
    # Without a cardinal title the line decides: south on the left faces west.
    assert {row.code for row in section_foundations(source, floors, start, end, "typical")} == left
    assert {row.code for row in section_foundations(source, floors, start, end, "looking_east")} == {"F6", "F7"}
    floors, source, lines = other_hand("MUJI", "B-B")
    document = drawing(floors, source, lines)
    assert {entity.dxf.text for entity in marked(document, "SECTION_FOOTING_LABEL")} == {"F6", "F7"}
    assert verify(document, composition(floors, source, lines)) == []


def test_projected_row_check_rejects_a_lost_footing_a_lost_row_and_the_row_behind() -> None:
    floors, source, lines = house("MUJI")
    lines = lines[1:]
    payload = composition(floors, source, lines)

    def drop(document: Any, *codes: str) -> None:
        for code in codes:
            for entity in [row for row in document.modelspace() if f"footing_id={code}" in tags(row)
                           and "SECTION_NOTE" not in tags(row)]:
                document.modelspace().delete_entity(entity)

    good = drawing(floors, source, lines)
    assert verify(good, payload) == []
    for codes in (("F4",), ("F3", "F4", "F5")):
        document = drawing(floors, source, lines)
        # The outline goes with its label, so their numbers still agree.
        drop(document, *codes)
        assert any("projected footings differ" in error for error in verify(document, payload)), codes
    turned = [DXFSectionLineInput("B-B", *HOUSES["MUJI"]["B-B"][0], *HOUSES["MUJI"]["B-B"][1], "looking_east", "calculated")]
    assert any("expected ['F3', 'F4', 'F5'], drawn ['F6', 'F7']" in error
               for error in verify(drawing(floors, source, turned), payload))


def test_view_with_every_footing_behind_it_shows_none_and_says_so() -> None:
    floors, source, lines = house("MUJI")
    lines = lines[1:]
    source["foundations"] = [row for row in source["foundations"] if row["center_x_m"] > 7.25]
    payload = composition(floors, source, lines)
    assert section_foundations(source, floors, *HOUSES["MUJI"]["B-B"]) == []
    document = drawing(floors, source, lines)
    assert marked(document, "SECTION_FOOTING") == []
    (note,) = marked(document, "SECTION_NOTE", "projection_status=none")
    assert note.dxf.text == NO_FOUNDATION_NOTE
    assert verify(document, payload) == []
    document.modelspace().delete_entity(note)
    assert any("No foundation cut" in error for error in verify(document, payload))
    # The earlier fallback drew the row behind the viewer.
    turned = [DXFSectionLineInput("B-B", *HOUSES["MUJI"]["B-B"][0], *HOUSES["MUJI"]["B-B"][1], "looking_east", "calculated")]
    assert any("projected footings differ: expected []" in error
               for error in verify(drawing(floors, source, turned), payload))


def test_hip_cut_at_its_current_place_meets_the_same_footings() -> None:
    # New runs cut HIP at Y 9.150. Earlier runs keep Y 8.500, which the other tests use.
    floors, source, _ = house("HIP")
    expected = HOUSES["HIP"]["expected"]["A-A"][1]
    lines = [DXFSectionLineInput("A-A", 1075.0, 9150.0, 13425.0, 9150.0, "looking_north", "calculated")]
    rows = section_foundations(source, floors, (1075.0, 9150.0), (13425.0, 9150.0), "looking_north")
    assert {row.code: (row.bounds[0], row.bounds[2]) for row in rows} == {
        code: pytest.approx(span, abs=.01) for code, span in expected.items()}
    # The cut passes 275 mm north of the columns, clear of their pedestals.
    assert {(row.projection, *(item.projection for item in row.supports)) for row in rows} == {("cut", "projected")}
    assert verify(drawing(floors, source, lines), composition(floors, source, lines)) == []


def test_earlier_equal_pads_cannot_replace_civil_v2_foundations() -> None:
    floors, source, lines = house("HIP")
    equal_pads = DXFFootingInput(footings=[{
        "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, code)), "x_mm": x * 1000 - 889.5, "y_mm": y * 1000 - 889.5,
        "width_mm": 1779.0, "length_mm": 1779.0, "depth_mm": 300.0,
    } for code, (x, y, _, _) in HOUSES["HIP"]["pads"].items()])
    payload = composition(floors, source, lines)
    # The reported fault: the section shows one equal pad size for every column.
    old = drawing(floors, None, lines, equal_pads)
    assert marked(old, "SECTION_FOOTING")
    assert any("not in the structural plan" in error for error in verify(old, payload))
    # With Civil V2 the same input keeps only the authoritative rows.
    new = drawing(floors, source, lines, equal_pads)
    assert verify(new, payload) == []
    # A run without Civil V2 is not judged against data that it never had.
    checks: list[dict[str, Any]] = []
    _verify_section_foundations(document=old, file_name="A-ARCH.dxf", composition={**payload, "structural_v2": None},
                                tolerance_mm=.5, checks=checks, errors=[])
    assert checks == []


def test_pile_caps_show_piles_without_stating_a_length() -> None:
    floors, source, lines = house("HIP")
    for row in source["foundations"]:
        row.update(foundation_type="pile_cap", pile_count=4, pile_diameter_mm=220.0,
                   pile_coordinates_local_m=[[-.4, -.4], [.4, -.4], [-.4, .4], [.4, .4]])
    document = drawing(floors, source, lines)
    assert verify(document, composition(floors, source, lines)) == []
    # Two of the four piles share each station, so each cap shows two.
    piles = marked(document, "SECTION_PILE", "section_id=A-A")
    assert len(piles) == 6
    assert all("length_status=requires_geotechnical_input" in tags(pile) for pile in piles)
    # Section y=8500 is 375 mm south of the column line, through the near piles.
    assert all("projection_status=cut" in tags(pile) for pile in piles)
    notes = [entity.dxf.text for entity in marked(document, "SECTION_NOTE", "section_id=A-A")]
    assert "Pile length not shown / soil report required" in notes
    del source["foundations"][1]["pile_diameter_mm"]
    with pytest.raises(ValueError, match="F2.pile_diameter_mm"):
        section_foundations(source, floors, *HOUSES["HIP"]["A-A"])


def test_combined_footing_is_one_pad_with_two_columns() -> None:
    floors, source, _ = house("HIP")
    pads = {row["footing_code"]: row for row in source["foundations"]}
    pads["F5"].update(footing_code="CF-F2-F5", foundation_type="combined", x_m=.9, width_m=8.6)
    source["foundations"].remove(pads["F2"])
    rows = section_foundations(source, floors, *HOUSES["HIP"]["A-A"])
    combined = next(row for row in rows if row.code == "CF-F2-F5")
    assert [item.kind for item in combined.supports] == ["pedestal", "pedestal"]
    assert combined.bounds[2] - combined.bounds[0] == pytest.approx(8600.0)
    assert combined.supports[0].bounds[2] < combined.label_station() < combined.supports[1].bounds[0]


def test_code_of_a_narrow_cap_stands_beside_it() -> None:
    """A two-pile cap 0.70 m wide is too narrow for its code. The text must not cross the outline."""
    floors, source, lines = house("HIP")
    pad = next(row for row in source["foundations"] if row["footing_code"] == "F5")
    pad.update(footing_code="PC5", width_m=.70, x_m=pad["center_x_m"] - .35)
    cap = next(row for row in section_foundations(source, floors, *HOUSES["HIP"]["A-A"]) if row.code == "PC5")
    left, low, right, top = cap.bounds
    text = 108.0 * len(cap.code)
    assert cap.label_station(text) - text / 2 > right
    # A foundation close to the right side moves the code to the left side, and the other way round.
    assert cap.label_station(text, ((right + 100, low, right + 900, top),)) + text / 2 < left
    assert cap.label_station(text, ((left - 900, low, left - 100, top),)) - text / 2 > right
    document = drawing(floors, source, lines)
    label, = marked(document, "SECTION_FOOTING_LABEL", "footing_id=PC5", "section_id=A-A")
    outline, = marked(document, "SECTION_FOOTING", "footing_id=PC5", "section_id=A-A")
    xs = [point[0] for point in outline.get_points("xy")]
    middle = label.dxf.align_point.x
    assert middle - text / 2 > max(xs) or middle + text / 2 < min(xs)


@pytest.mark.parametrize("scale", [50, 75, 100])
@pytest.mark.parametrize("name", ["HIP", "MUJI"])
def test_printed_foundation_code_stays_clear_of_the_outline(name: str, scale: int) -> None:
    """The PDF keeps a minimum text size, so the code takes more of the pad on a small scale."""
    floors, source, lines = house(name)
    narrow = source["foundations"][0]
    narrow.update(footing_code="PC1", width_m=.70, length_m=.70,
                  x_m=narrow["center_x_m"] - .35, y_m=narrow["center_y_m"] - .35)
    document = drawing(floors, source, lines)
    size = 3.70 * scale
    for section in ("A-A", "B-B"):
        entities = [row for row in document.modelspace() if f"section_id={section}" in tags(row)]
        fit_footing_labels(entities, lambda text: (.55 * len(text) * size, .73 * size))
        labels = marked(document, "SECTION_FOOTING_LABEL", f"section_id={section}")
        assert labels
        for label in labels:
            outline, = marked(document, "SECTION_FOOTING", f"footing_id={label.dxf.text}", f"section_id={section}")
            xs, ys = zip(*outline.get_points("xy"))
            middle, base = label.dxf.align_point.x, label.dxf.align_point.y
            half = .55 * len(label.dxf.text) * size / 2
            inside = min(xs) < middle - half and middle + half < max(xs)
            assert inside or middle - half > max(xs) or middle + half < min(xs)
            assert min(ys) < base and base + .73 * size < max(ys)


@pytest.mark.parametrize("change", ["duplicate", "missing_code", "nan_width", "zero_depth"])
def test_invalid_foundation_source_stops_the_section(change: str) -> None:
    floors, source, _ = house("MUJI")
    row = source["foundations"][3]
    row.update({"duplicate": {"footing_code": "F6"}, "missing_code": {"footing_code": " "},
                "nan_width": {"width_m": float("nan")}, "zero_depth": {"depth_m": 0.0}}[change])
    with pytest.raises(ValueError, match="SECTION_FOUNDATION_SOURCE"):
        section_foundations(source, floors, *HOUSES["MUJI"]["A-A"])


def test_supplied_top_level_replaces_the_disclosed_assumption_everywhere() -> None:
    assert foundation_top_level_m({}, ground_elevation_m=.5, slab_thickness_m=.15) == (pytest.approx(-.15), True)
    assert foundation_top_level_m({"top_z_m": -1.2}, ground_elevation_m=.5, slab_thickness_m=.15) == (-1.2, False)
    with pytest.raises(ValueError, match="top_z_m"):
        foundation_top_level_m({"top_z_m": float("inf")}, ground_elevation_m=0, slab_thickness_m=.15)

    floors, source, lines = house("MUJI")
    for row in source["foundations"]:
        row["top_z_m"] = -1.2
    payload = composition(floors, source, lines)
    document = drawing(floors, source, lines)
    assert verify(document, payload) != []  # The model row must carry the supplied level too.
    for row in payload["structural_v2"]["footings"]:
        row["top_z_mm"] = -1200.0
    assert verify(document, payload) == []
    assert not any("assumed" in entity.dxf.text for entity in marked(document, "SECTION_NOTE"))


def test_calculated_run_reaches_section_model_scene_and_foundation_plan() -> None:
    from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
    from app.services.generators.drawing_set_model import _structural_v2_source
    from tests.unit.civil.test_civil_v2_documents_readback import _make_v2_input

    source, civil = _make_v2_input()
    before = copy.deepcopy(source.spec_json)
    foundations = section_foundation_sources(source.spec_json)
    assert foundations is not None and source.spec_json == before
    codes = [row["footing_code"] for row in civil["foundations"]]
    assert [row["footing_code"] for row in foundations["foundations"]] == codes
    assert section_foundation_sources({"architecture_geometry": {"ancillary_geometry": {}}}) is None

    model = _structural_v2_source(source)
    assert model is not None
    assert {row["id"]: row["depth_mm"] for row in model["footings"]} == {
        row["footing_code"]: pytest.approx(row["depth_m"] * 1000) for row in civil["foundations"]}
    assert {row["id"]: row["top_z_mm"] for row in model["footings"]} == {
        row["footing_code"]: pytest.approx(row["top_z_m"] * 1000) for row in civil["foundations"]}
    assert {row["top_level_status"] for row in civil["foundations"]} == {"ASSUMED"}

    geometry = source.spec_json["architecture_geometry"]
    floors = [DXFFloorInput(uuid.UUID(row["id"]), row["floor_number"], float(row["level_z_m"]) * 1000,
                            [], [], [], [], slab_thickness_mm=float(row.get("slab_thickness_m") or .15) * 1000)
              for row in geometry["floors"]]
    first = foundations["foundations"][0]
    y = (first["y_m"] + first["length_m"] / 2) * 1000
    rows = section_foundations(foundations, floors, (0.0, y), (12000.0, y), "looking_north")
    assert rows and first["footing_code"] in {row.code for row in rows}
    scene = compile_bim_3d_scene(
        design_run_id=geometry["design_run_id"], project_name="Section test", project_code="SECTION",
        spec_id=geometry["spec_id"], input_snapshot={"architecture_geometry": geometry},
        civil_calc={"civil_v2": civil},
    )
    solids = {row["code"]: row for row in scene["foundations"]}
    assert set(solids) == set(codes)
    for row in rows:
        assert solids[row.code]["top_z_m"] == pytest.approx(row.bounds[3] / 1000)
        assert solids[row.code]["depth_m"] == pytest.approx(row.depth_mm / 1000)


@pytest.mark.asyncio
async def test_c4_overview_names_every_footing_code() -> None:
    from app.services.generators.foundation_plan_generator import FoundationPlanGenerator
    from tests.unit.civil.test_civil_v2_documents_readback import _make_v2_input

    source, civil = _make_v2_input()
    # Give every pad its own depth. MUJI and HIP also have more sizes than the old five rows.
    for index, row in enumerate(civil["foundations"]):
        row["depth_m"] = .40 + index * .01
    assert len(civil["foundations"]) > 5
    result = await FoundationPlanGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        text = document[0].get_text()
    panel = " ".join(text.split("FOUNDATION SCHEDULE", 1)[1].split()).replace(",", " ").split()
    # A size either has its own row or its code is listed as continued on C-02.
    assert {row["footing_code"] for row in civil["foundations"]} <= set(panel)
