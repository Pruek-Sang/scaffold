"""Civil V2 foundation plans must plot recorded pile centres at full model scale."""
from io import StringIO
from types import SimpleNamespace

import ezdxf
import pytest

from app.services.generators.cad_package_contract import _structural_contract
from app.services.generators.cad_truth_gate import _verify_structural_footings
from app.services.generators.discipline_dxf_package import _draw_structural_v2
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.drawing_set_model import _structural_v2_source


def _source(**override):
    cap = dict(footing_code="PC1", foundation_type="pile_cap", x_m=1.35, y_m=2.4,
               width_m=1.45, length_m=1.35, depth_m=.6, center_x_m=2.075, center_y_m=3.075,
               pile_count=3, pile_diameter_mm=220,
               pile_coordinates_local_m=[[-.375, -.2165], [.375, -.2165], [0., .433]])
    column = dict(floor_number=1, id="C-A1", x_m=2.075, y_m=3.075, section_width_m=.2,
                  section_depth_m=.2, column_label="C-A1", properties={"grid_ref": "A-1"})
    anc = {"foundations_v2": [{**cap, **override}], "columns_v2": [column]}
    data = SimpleNamespace(spec_json={"architecture_geometry": {"ancillary_geometry": anc}}, calc_results={})
    return _structural_v2_source(data)


@pytest.mark.parametrize("mutation", ["move", "erase", "duplicate", "hide", "wrong_cap"])
def test_pile_mark_readback_and_truth_gate(mutation):
    model = _source()
    composition = {"structural_v2": model}
    contract = _structural_contract(composition, {"warnings": []})
    doc = ezdxf.new("R2018")
    doc.appids.new(APPID_SCAFFOLD)
    sheet = next(s for s in contract.sheets if s.sheet_id == "S-101")
    _draw_structural_v2(doc, doc.modelspace(), sheet=sheet, source=model)
    stream = StringIO()
    doc.write(stream)
    stream.seek(0)
    actual = ezdxf.read(stream)
    space = actual.modelspace()
    legend = [t for t in space.query("TEXT") if "PILE CENTRE" in t.dxf.text]
    assert len(legend) == 1 and legend[0].dxf.height == 200.
    assert [t.dxf.height for t in space.query("TEXT") if t.dxf.text == "PC1"] == [165.]
    strokes = list(space.query('LINE[layer=="S-FOOT"]'))
    assert len(strokes) == 6
    centres = {"PC1-1": (1700., 2858.5), "PC1-2": (2450., 2858.5), "PC1-3": (2075., 3508.)}
    for stroke in strokes:
        tags = [t.value for t in stroke.get_xdata(APPID_SCAFFOLD)]
        assert "STRUCTURAL_PILE_CENTRE" in tags and "footing_id=PC1" in tags
        key = next(t.split("=")[1] for t in tags if t.startswith("pile_id="))
        point = stroke.dxf.start.lerp(stroke.dxf.end)
        assert (point.x, point.y) == pytest.approx(centres[key])
        assert stroke.dxf.linetype == "CONTINUOUS"

    def issues():
        problems = []
        _verify_structural_footings(document=actual, file_name=contract.file_name, composition=composition,
                                    building_rotation_deg=0., tolerance_mm=.01, checks=[], errors=problems)
        return problems

    assert not issues()
    if mutation == "move":
        strokes[0].translate(1., 0., 0.)
    elif mutation == "erase":
        space.delete_entity(strokes[0])
    elif mutation == "duplicate":
        space.add_entity(strokes[0].copy())
    elif mutation == "hide":
        strokes[0].dxf.invisible = 1
    else:
        attrs = strokes[0].get_xdata(APPID_SCAFFOLD)
        strokes[0].set_xdata(APPID_SCAFFOLD, [(t.code, "footing_id=PC2" if t.value == "footing_id=PC1" else t.value)
                                              for t in attrs])
    assert any("pile centre marks" in err for err in issues())


def test_pile_mark_never_guesses_or_duplicates_offsets():
    legacy = _source(pile_coordinates_local_m=None, pile_count=None)
    assert "pile_centres" not in legacy["footings"][0]
    for override in ({"pile_coordinates_local_m": [[0., 0.]] * 3}, {"pile_count": 2},
                     {"pile_diameter_mm": 0}, {"pile_coordinates_local_m": [[0., 0.], [.3, .4], [2., 0.]]}):
        with pytest.raises(ValueError, match="pile"):
            _source(**override)
