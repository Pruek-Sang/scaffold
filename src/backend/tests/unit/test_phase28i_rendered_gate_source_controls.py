"""Independent SLD and leader readback of saved actual export bytes."""
from hashlib import sha256
import io
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators import cad_rendered_drafting_gate as gate


@pytest.fixture(scope="module")
def electrical_bytes():
    path = Path(__file__).parents[1] / "fixtures/phase28i_rcp_full_floor_canonical_generated_20261028.zip"
    body = path.read_bytes()
    assert sha256(body).hexdigest() == "fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af"
    verify_cad_font_package(body)
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        return archive.read("E-ELECTRICAL.dxf")


def sld_readback(document):
    sheet = {"sheet_id": "E-601", "model_kind": "electrical_single_line_diagram", "scale": "NTS"}
    viewport = gate._active_viewport(document.layout("E-601"))
    entities = gate._visible_viewport_entities(document, viewport)
    return entities, gate._sld_geometry_metrics(document, entities, sheet), sheet


def test_actual_sld_has_complete_connected_readable_symbol_recipes(electrical_bytes):
    document = ezdxf.read(io.StringIO(electrical_bytes.decode()))
    _, metrics, _ = sld_readback(document)
    assert metrics == {
        "sld_symbol_count": 53, "sld_connection_count": 52,
        "sld_missing_label_count": 0, "sld_empty_symbol_definition_count": 0,
        "sld_invalid_symbol_recipe_count": 0, "sld_symbol_label_overlap_count": 0,
        "sld_wire_label_collision_count": 0, "sld_disconnected_connection_count": 0,
        "sld_tight_branch_spacing_count": 0,
    }


def test_actual_sld_reader_detects_endpoint_detachment_with_unchanged_source_tags(electrical_bytes):
    document = ezdxf.read(io.StringIO(electrical_bytes.decode()))
    entities, baseline, sheet = sld_readback(document)
    wire = next(row for row in entities if "E_SLD_CONNECTION" in gate._xdata_values(row))
    tags = list(wire.get_xdata("SCAFFOLD"))
    points = list(wire.get_points("xy"))
    points[0] = (points[0][0] + 10., points[0][1])
    wire.set_points(points, format="xy")
    metrics = gate._sld_geometry_metrics(document, entities, sheet)
    assert metrics["sld_disconnected_connection_count"] == baseline["sld_disconnected_connection_count"] + 1
    assert metrics["sld_symbol_count"] == 53 and metrics["sld_connection_count"] == 52
    assert list(wire.get_xdata("SCAFFOLD")) == tags


def test_actual_sld_reader_detects_erased_breaker_part_not_just_block_name(electrical_bytes):
    document = ezdxf.read(io.StringIO(electrical_bytes.decode()))
    entities, _, sheet = sld_readback(document)
    breaker = next(row for row in entities if row.dxftype() == "INSERT"
                   and gate._xdata_mapping(row).get("semantic_type") == "branch_breaker")
    affected = sum(row.dxftype() == "INSERT" and row.dxf.name == breaker.dxf.name
                   and gate._xdata_mapping(row).get("semantic_type") == "branch_breaker"
                   for row in entities)
    assert affected > 0
    block = document.blocks.get(breaker.dxf.name)
    block.delete_entity(next(iter(block.query("LINE"))))
    metrics = gate._sld_geometry_metrics(document, entities, sheet)
    assert metrics["sld_invalid_symbol_recipe_count"] == affected
    assert metrics["sld_symbol_count"] == 53 and metrics["sld_connection_count"] == 52
    assert metrics["sld_empty_symbol_definition_count"] == 0


@pytest.mark.parametrize("clearance,overlaps", ((None, 0), (0., 0), (100., 1)))
def test_actual_leader_copy_reports_near_own_landing_in_paper_units(electrical_bytes, clearance, overlaps):
    document = ezdxf.read(io.StringIO(electrical_bytes.decode()))
    leader = next(row for row in document.layout("E-201").query("LWPOLYLINE")
                  if "POWER_DEVICE_CALLOUT" in gate._xdata_values(row))
    identity = gate._xdata_mapping(leader)["device_id"]
    x, y = tuple(leader.get_points("xy"))[0]
    leader.set_points([(x+dx*100., y+dy*100.) for dx, dy in
                       ((0., 0.), (6., 0.), (6., 2.), (3., 2.), (3., .5), (5., .5))], format="xy")
    result = gate._callout_intersections([leader], own_landing_clearance_mm=clearance)
    examples = (f"{identity} self near landing (0.500 mm paper)",) if overlaps else ()
    assert result == (1, 0, (), overlaps, examples, 0, ())
