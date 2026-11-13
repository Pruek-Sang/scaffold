"""Actual generated DXFs prove background/model roles and scale corruption."""
import asyncio
from copy import deepcopy
import io
import json
from pathlib import Path
import runpy
import zipfile

import ezdxf
from ezdxf.lldxf.const import VSF_TURN_VIEWPORT_OFF
import pytest


ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def actual_probe(tmp_path_factory: pytest.TempPathFactory):
    owner = runpy.run_path(str(ROOT / "scratch/cad_quality_current_state_audit.py"))
    generated = asyncio.run(owner["generate_probe_package"]())
    assert generated["file_format"] == "zip"
    content = generated["content"]
    (tmp_path_factory.mktemp("actual-scale-source") / "package.zip").write_bytes(content)
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        members = {name: archive.read(name) for name in archive.namelist() if name.endswith(".dxf")}
    probe = {"generation": generated, "manifest": manifest, "dxf_files": [
        owner["analyze_dxf_bytes"](body, name, set()) for name, body in members.items()]}
    return owner, probe, members


def scale_row(owner, probe):
    return next(row for row in owner["make_matrix"](probe) if row["Requirement"] == "Scale viewport == label")


def test_actual_generated_viewport_roles_and_floor_scales_are_read(actual_probe) -> None:
    owner, probe, members = actual_probe
    assert len(probe["manifest"]["floors"]) == 2
    for floor in probe["manifest"]["floors"]:
        name = floor["dxf_file"]
        document = ezdxf.read(io.StringIO(members[name].decode("utf-8")))
        parsed = next(row for row in probe["dxf_files"] if row["label"] == name)
        raw = {(paper.name, entity.dxf.handle): (int(entity.dxf.id), int(entity.dxf.status), int(entity.dxf.flags))
               for paper in document.layouts if paper.name != "Model" for entity in paper.query("VIEWPORT")}
        assert {(row["layout"], row["handle"]): (row["id"], row["status"], row["flags"])
                for row in parsed["viewports"]} == raw
        assert len(raw) == (2 if floor["floor_number"] == 2 else 10)
    row = scale_row(owner, probe)
    assert row["Status"] == "LOCAL_ONLY", row


def mutate_source(actual_probe, layout_name: str, mutation: str):
    owner, original, members = actual_probe
    probe = deepcopy(original)
    name = probe["manifest"]["floors"][0]["dxf_file"]
    document = ezdxf.read(io.StringIO(members[name].decode("utf-8")))
    paper = document.layout(layout_name)
    model = next(row for row in paper.query("VIEWPORT") if int(row.dxf.id) > 1 and int(row.dxf.status) > 0)
    if mutation == "wrong_scale":
        model.dxf.view_height *= 1.02
    elif mutation == "small_scale_drift":
        model.dxf.view_height *= 1.001
    elif mutation in {"wrong_tag", "missing_tag"}:
        tags = list(model.get_xdata("SCAFFOLD"))
        model.set_xdata("SCAFFOLD", [(tag.code, "scale=1:999") if str(tag.value).startswith("scale=") else tag
                                    for tag in tags if mutation == "wrong_tag" or not str(tag.value).startswith("scale=")])
    elif mutation in {"second_correct", "second_wrong"}:
        extra = paper.add_viewport(center=model.dxf.center, size=(model.dxf.width, model.dxf.height),
            view_center_point=model.dxf.view_center_point,
            view_height=model.dxf.view_height * (1 if mutation == "second_correct" else 2))
        extra.set_xdata("SCAFFOLD", list(model.get_xdata("SCAFFOLD")))
        assert int(extra.dxf.id) > 1 and int(extra.dxf.status) > 0
    elif mutation == "inactive":
        model.dxf.status = 0
    elif mutation == "off_flag":
        model.set_flag_state(VSF_TURN_VIEWPORT_OFF, True)
    elif mutation.startswith("scale_label_"):
        title = next(row for row in paper.query("INSERT") if row.dxf.name == "SCAFFOLD-TITLEBLOCK")
        label = next(row for row in title.attribs if row.dxf.tag == "SCALE")
        if mutation == "scale_label_wrong":
            label.dxf.text = "1:999"
        elif mutation == "scale_label_hidden":
            label.dxf.invisible = 1
        elif mutation == "scale_label_attribute_hidden":
            label.is_invisible = True
        elif mutation == "scale_label_missing":
            title.delete_attrib("SCALE")
        elif mutation == "scale_label_duplicate":
            title.add_attrib("SCALE", "1:999", insert=label.dxf.insert)
        else:
            raise AssertionError(f"Unknown scale-label mutation: {mutation}")
    elif mutation == "missing_model":
        paper.delete_entity(model)
    elif mutation == "missing_layout":
        document.layouts.delete(layout_name)
    elif mutation == "extra_layout":
        extra_paper = document.layouts.new(layout_name + "-UNDECLARED")
        extra_paper.page_setup(size=(420., 297.))
        extra = extra_paper.add_viewport(center=model.dxf.center, size=(model.dxf.width, model.dxf.height),
            view_center_point=model.dxf.view_center_point, view_height=model.dxf.view_height)
        extra.set_xdata("SCAFFOLD", list(model.get_xdata("SCAFFOLD")))
    elif mutation == "invalid_id":
        model.dxf.id = 0
    elif mutation in {"zero", "negative", "nan", "inf"}:
        model.dxf.set("view_height", {"zero": 0., "negative": -1., "nan": float("nan"), "inf": float("inf")}[mutation])
    elif mutation == "background_tagged_like_model":
        background = next(row for row in paper.query("VIEWPORT") if int(row.dxf.id) == 1)
        background.dxf.view_height = model.dxf.view_height
        background.set_xdata("SCAFFOLD", list(model.get_xdata("SCAFFOLD")))
    else:
        raise AssertionError(f"Unknown controlled mutation: {mutation}")
    stream = io.StringIO()
    document.write(stream)
    replacement = owner["analyze_dxf_bytes"](stream.getvalue().encode("utf-8"), name, set())
    probe["dxf_files"] = [replacement if row["label"] == name else row for row in probe["dxf_files"]]
    return owner, probe, name


@pytest.mark.parametrize("layout_name", ["Layout1", "ELEV-SOUTH"])
@pytest.mark.parametrize("mutation,diagnostic", [
    ("wrong_scale", "SCALE_RATIO"), ("wrong_tag", "SCALE_TAG"), ("missing_tag", "SCALE_TAG"),
    ("second_correct", "ACTIVE_COUNT"), ("second_wrong", "ACTIVE_COUNT"),
    ("inactive", "ACTIVE_COUNT"), ("off_flag", "ACTIVE_COUNT"),
    ("missing_model", "ACTIVE_COUNT"), ("invalid_id", "VIEWPORT_ROLE"),
    ("missing_layout", "LAYOUT_SET"), ("extra_layout", "LAYOUT_SET"),
    ("zero", "SCALE_FINITE_POSITIVE"), ("negative", "SCALE_FINITE_POSITIVE"),
    ("nan", "SCALE_FINITE_POSITIVE"), ("inf", "SCALE_FINITE_POSITIVE"),
    ("scale_label_wrong", "SCALE_LABEL"), ("scale_label_hidden", "SCALE_LABEL"),
    ("scale_label_missing", "SCALE_LABEL"), ("scale_label_duplicate", "SCALE_LABEL"),
    ("scale_label_attribute_hidden", "SCALE_LABEL"),
])
def test_actual_viewport_corruption_fails_with_exact_source_diagnostic(actual_probe, layout_name, mutation, diagnostic) -> None:
    owner, probe, name = mutate_source(actual_probe, layout_name, mutation)
    row = scale_row(owner, probe)
    assert row["Status"] == "FAIL_CONTRACT", row
    assert diagnostic in row["Parser test exists"], row
    assert name in row["Parser test exists"] and layout_name in row["Parser test exists"], row


@pytest.mark.parametrize("layout_name", ["Layout1", "ELEV-SOUTH"])
def test_background_role_not_desired_tag_controls_model_selection(actual_probe, layout_name) -> None:
    owner, probe, _ = mutate_source(actual_probe, layout_name, "background_tagged_like_model")
    assert scale_row(owner, probe)["Status"] == "LOCAL_ONLY"


@pytest.mark.parametrize("layout_name", ["Layout1", "ELEV-SOUTH"])
def test_sub_half_percent_physical_scale_drift_is_not_exact(actual_probe, layout_name) -> None:
    owner, probe, name = mutate_source(actual_probe, layout_name, "small_scale_drift")
    row = scale_row(owner, probe)
    assert row["Status"] == "FAIL_CONTRACT", row
    assert f"SCALE_RATIO:{name}/{layout_name}" in row["Parser test exists"], row
    assert "handle=" in row["Parser test exists"], row
