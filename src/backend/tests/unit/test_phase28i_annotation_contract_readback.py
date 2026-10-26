"""Actual failed-test drawing witnesses and anti-waiver geometry mutations."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf
from ezdxf import bbox
import pytest

from app.services.generators import cad_rendered_drafting_gate as gate
from tests.helpers.annotation_contract_readback import (
    ANNOTATION_ROLES, assert_actual_annotation_crossing_contract,
    inspect_actual_annotation_crossings,
)


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_annotation_crossing_witnesses_20261026.zip"
CASES = ("house-matrix", "live-b-rcp", "sld-test-rcp")


def _actual(case):
    body = FIXTURE.read_bytes()
    assert sha256(body).hexdigest() == "0c3dc6de5aa96012877d28839e05189d38619f9ebebeb092fa7bda59b0f0093e"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        assert provenance["scope"] == "BYTE_EXACT_CALCULATED_UNIT_DXF_NOT_API_NATIVE_OR_ENGINEERING_ACCEPTANCE"
        row, = [row for row in provenance["records"] if row["name"] == case]
        data = archive.read(row["member"])
    assert sha256(data).hexdigest() == row["member_sha256"]
    return ezdxf.read(io.StringIO(data.decode("utf-8"))), deepcopy(row["sheet"]), row["expected_crossing_pairs"]


@pytest.mark.parametrize("case", CASES)
def test_actual_failed_sheet_witnesses_only_have_authorized_distinct_point_crossings(case):
    doc, sheet, expected = _actual(case)
    metrics = gate._model_metrics(doc, sheet)
    report = assert_actual_annotation_crossing_contract(doc, sheet, metrics)
    assert report["allowed"] and len(report["crossings"]) == expected
    assert report["path_count"] > expected
    assert all(row["left"] != row["right"] and row["points_model_mm"] for row in report["crossings"])
    assert all(set(row[key]) <= ANNOTATION_ROLES for row in report["crossings"] for key in ("left_roles", "right_roles"))


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("mutation,code", (
    ("policy", "ANNOTATION_CROSSING_NOT_AUTHORIZED"),
    ("sld_kind", "ANNOTATION_CROSSING_NOT_AUTHORIZED"),
    ("shared_trunk", "ANNOTATION_SHARED_TRUNK"),
    ("self", "ANNOTATION_SELF_INTERSECTION"),
    ("near_parallel", "parallel_leader_ink_violation_count"),
    ("text", "leader_text_clearance_violation_count"),
    ("forged_approval", "ANNOTATION_APPROVAL_COUNT"),
))
def test_actual_annotation_policy_cannot_hide_corrupted_ink_or_wire_scope(case, mutation, code):
    doc, sheet, _expected = _actual(case)
    layout = doc.layout(sheet["sheet_id"])
    leaders = [entity for entity in layout.query("LWPOLYLINE")
               if ANNOTATION_ROLES.intersection(gate._xdata_values(entity))]
    assert len(leaders) >= 2
    if mutation == "policy":
        sheet["viewport_policy"]["allow_annotation_crossings"] = False
    elif mutation == "sld_kind":
        sheet["model_kind"] = "electrical_single_line_diagram"
    elif mutation in {"shared_trunk", "near_parallel"}:
        offset = .01 if mutation == "near_parallel" else 0.
        leaders[1].set_points([(x+offset, y+offset) for x, y in leaders[0].get_points("xy")], format="xy")
    elif mutation == "self":
        x, y = leaders[0].get_points("xy")[0]
        leaders[0].set_points(((x, y), (x+6, y), (x+6, y+6), (x+3, y+6), (x+3, y-3)), format="xy")
    elif mutation == "text":
        label = next(entity for entity in layout.query("TEXT MTEXT")
                     if ANNOTATION_ROLES.intersection(gate._xdata_values(entity)))
        extent = bbox.extents([label], fast=False)
        assert extent.has_data
        x, y = (extent.extmin.x+extent.extmax.x)/2, (extent.extmin.y+extent.extmax.y)/2
        start, end = leaders[0].get_points("xy")[0], leaders[0].get_points("xy")[-1]
        leaders[0].set_points((start, (x, start[1]), (x, y), (end[0], y), end), format="xy")
    stream = io.StringIO()
    doc.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    metrics = gate._model_metrics(reopened, sheet)
    if mutation == "forged_approval":
        metrics["approved_leader_crossing_count"] += 1
    report = inspect_actual_annotation_crossings(reopened, sheet, metrics)
    assert any(code in error for error in report["errors"]), (mutation, report)
    with pytest.raises(AssertionError, match=code):
        assert_actual_annotation_crossing_contract(reopened, sheet, metrics)
