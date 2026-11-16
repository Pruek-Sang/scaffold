"""Same explicit roof source must survive every actual document consumer."""
from copy import deepcopy
import json
import uuid
import io

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, NumberObject

from app.services.generators.base import GeneratorInput
from app.services.generators.geometry_loader import load_geometry
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from app.services.generators.roof_drainage_model import validate_roof_drainage_layout
from tests.helpers.report_roof_drainage import explicit_plan_layout, pdf_source_payload, verify_pdf_drainage
from tests.unit.test_phase28i_roof_source_eligibility import actual as actual


@pytest.fixture
def plane(actual):
    manifest,bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    source = deepcopy(model["composition"]["roof"]["planes"][0])
    source["properties"]["drainage_layout"] = explicit_plan_layout(source)
    return source


def test_pdf_source_adapter_preserves_explicit_layout_and_own_identity(plane):
    payload = pdf_source_payload(plane)
    before = deepcopy(payload)
    first = load_geometry(payload).roof_planes[0]
    assert getattr(first,"drainage_layout",None) == plane["properties"]["drainage_layout"], "ROOF_PDF_ADAPTER_DROPS_LAYOUT"
    assert first.roof_plane_id == str(plane["id"]), "ROOF_PDF_ADAPTER_DROPS_ID"
    first.drainage_layout["outlets"][0]["diameter_mm"] += 10
    assert payload == before
    assert load_geometry(payload).roof_planes[0].drainage_layout == plane["properties"]["drainage_layout"]


@pytest.mark.asyncio
async def test_actual_pdf_vectors_use_same_explicit_mm_drainage_source(plane,tmp_path):
    geometry = load_geometry(pdf_source_payload(plane))
    before = deepcopy(geometry)
    result = await RoofPlanGenerator().generate(GeneratorInput(
        project_id=uuid.uuid4(), design_run_id=uuid.uuid4(), spec_version=1,
        project_code="DECLARED-ROOF-PLAN", project_name="Explicit source plan;not hydraulic design",
        geometry_data=geometry))
    (tmp_path/"explicit-source-roof.pdf").write_bytes(result.content)
    readback = verify_pdf_drainage(result.content,plane)
    assert readback["outlets"] == len(plane["properties"]["drainage_layout"]["outlets"])
    assert geometry == before


def test_contradictory_legacy_outlets_cannot_silently_choose_a_document_source(plane):
    plane["downspout_positions"] = [{"x_mm":999999.,"y_mm":999999.}]
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE.*legacy"):
        validate_roof_drainage_layout(plane)


@pytest.mark.parametrize("mutation",["schema","id","hash","point","null_layout"])
def test_pdf_loader_rejects_invalid_explicit_source_instead_of_drawing_legacy(plane,mutation):
    payload = pdf_source_payload(plane)
    props = payload["roof_planes"][0]["properties"]
    layout = props["drainage_layout"]
    if mutation=="null_layout":
        props["drainage_layout"]=None
    elif mutation=="schema":
        layout["schema"]="unknown"
    elif mutation=="id":
        layout["roof_plane_id"]="foreign"
    elif mutation=="hash":
        layout["roof_geometry_sha256"]="0"*64
    else:
        layout["flow_paths"][0]["points_mm"][0][0]=float("nan")
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE"):
        load_geometry(payload)


@pytest.mark.parametrize("units",["mm","m"])
def test_matching_nonempty_legacy_outlets_must_have_exact_same_inventory(plane,units):
    positions = [row["position_mm"] for row in plane["properties"]["drainage_layout"]["outlets"]]
    if units=="mm":
        plane["downspout_positions"]=[{"x_mm":x,"y_mm":y} for x,y in positions]
    else:
        plane["properties"]["downspout_positions"]=[{"x_m":x/1000,"y_m":y/1000} for x,y in positions]
    before = deepcopy(plane)
    assert validate_roof_drainage_layout(plane).outlets
    assert plane==before
    inventory = plane["downspout_positions"] if units=="mm" else plane["properties"]["downspout_positions"]
    inventory.append(deepcopy(inventory[0]))
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE.*legacy"):
        validate_roof_drainage_layout(plane)


def test_pdf_loader_does_not_silently_coerce_bad_legacy_coordinates(plane):
    payload = pdf_source_payload(plane)
    layout = payload["roof_planes"][0]["properties"]["drainage_layout"]
    # A coercible string would match after safe_float,but is not the supplied numeric source.
    payload["roof_planes"][0]["properties"]["downspout_positions"] = [
        {"x_m":str(row["position_mm"][0]/1000),"y_m":row["position_mm"][1]/1000}
        for row in layout["outlets"]]
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE.*legacy"):
        load_geometry(payload)


@pytest.mark.asyncio
@pytest.mark.parametrize("corruption",["removed","white"])
async def test_saved_pdf_reader_rejects_one_physically_removed_outlet(plane,tmp_path,corruption):
    result = await RoofPlanGenerator().generate(GeneratorInput(project_id=uuid.uuid4(),
        design_run_id=uuid.uuid4(),spec_version=1,project_code="DECLARED-NEGATIVE",project_name="Negative vector control",
        geometry_data=load_geometry(pdf_source_payload(plane))))
    assert verify_pdf_drainage(result.content,plane)["outlets"]>0
    reader=PdfReader(io.BytesIO(result.content))
    writer=PdfWriter(clone_from=reader)
    page=writer.pages[0]
    stream=ContentStream(page.get_contents(),writer)
    begin=None
    curves=0
    removed=False
    for index,(_operands,operator) in enumerate(stream.operations):
        if operator==b"n":
            begin=index
            curves=0
        elif operator==b"c":
            curves+=1
        elif operator==b"S" and begin is not None and curves==4:
            if corruption=="removed":
                del stream.operations[begin:index+1]
            else:
                stream.operations[index+1:index+1]=[([],b"Q")]
                stream.operations[begin:begin]=[([],b"q"),([NumberObject(1)]*3,b"RG")]
            removed=True
            break
    assert removed,"NEGATIVE_MUST_REMOVE_AN_ACTUAL_CIRCLE_PATH"
    page.replace_contents(stream)
    target=io.BytesIO()
    writer.write(target)
    raw=target.getvalue()
    (tmp_path/f"outlet-{corruption}.pdf").write_bytes(raw)
    expected="OUTLETS" if corruption=="removed" else "VISIBLE"
    with pytest.raises(AssertionError,match="ROOF_PDF_DRAINAGE_"+expected):
        verify_pdf_drainage(raw,plane)
