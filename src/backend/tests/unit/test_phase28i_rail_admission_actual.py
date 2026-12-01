"""Actual failed rail allocation; no mocked text/anchors or route verdict."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest
from shapely.geometry import box

from app.services.generators.sanitary_annotation_layout import (
    SanitaryPaperCallout, layout_sanitary_paper_callouts,
)


@pytest.mark.parametrize("reverse", [False, True])
def test_actual_e201z01_allocation_preserves_every_callout_and_measured_ink(reverse):
    body = (Path(__file__).parents[1] / "fixtures/phase28i_e201z01_rail_admission_20261026.json").read_bytes()
    assert sha256(body).hexdigest() == "0679fac83d557121f8f55a0de12faaa61db36bb2f721c2a7911755463e6f53fa"
    record = json.loads(body)["calls"][-1]
    assert record["context"] == {"sheet_id": "E-201-Z01", "model_kind": "power_plan", "scale": "1:50"}
    arguments = deepcopy(record["arguments"])
    arguments["callouts"] = tuple(SanitaryPaperCallout(**{**row, "anchor": tuple(row["anchor"])})
                                  for row in arguments["callouts"])
    if reverse:
        arguments["callouts"] = arguments["callouts"][::-1]
    before = deepcopy(arguments)
    placed = layout_sanitary_paper_callouts(**arguments)
    assert len(placed) == 25
    assert {p.callout for p in placed} == set(arguments["callouts"])
    assert arguments == before
    envelopes = []
    for p in placed:
        width = arguments["measured_label_widths_mm"][p.callout.source_id]
        lower, upper = arguments["measured_label_vertical_bounds_mm"][p.callout.source_id]
        x, y = p.primary_position
        x0 = x-width if p.text_alignment == "right" else x-width/2 if p.text_alignment == "center" else x
        rectangle = box(x0, y+lower, x0+width, y+upper)
        assert all(rectangle.intersection(other).area < 1e-8 for other in envelopes)
        assert all(rectangle.intersection(box(*fixed)).area < 1e-8 for fixed in arguments["fixed_text_bounds_mm"])
        envelopes.append(rectangle)
    assert layout_sanitary_paper_callouts(**arguments) == placed
