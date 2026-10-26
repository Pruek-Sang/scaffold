"""RED source/model/PDF main-versus-branch roles on actual pump calculations."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from tests.helpers.report_pump_roles import (
    pump_numeric_cell, pump_role_readback, recompute_pump_input, render_actual_pump, verify_pump_arithmetic,
)


@pytest.mark.parametrize("main_mm,branch_mm", [(None, None), (32, 20), (32, 25)], ids=["recorded", "main32-branch20", "main32-branch25"])
@pytest.mark.parametrize("audit", ["source_main", "model_main", "printed_main", "numeric_control"])
async def test_actual_pump_main_and_branch_nominal_roles(tmp_path: Path, main_mm, branch_mm, audit):
    source = await recompute_pump_input(main_mm, branch_mm)
    document, model = await render_actual_pump(source, tmp_path)
    with document:
        arithmetic = verify_pump_arithmetic(document, model, source)
        roles = pump_role_readback(document, model, source)
        (tmp_path / "pump-role-readback.json").write_text(json.dumps({
            "audit": audit, "arithmetic": arithmetic, "roles": roles}, indent=2), encoding="utf-8")
        if audit != "numeric_control":
            result = roles["boundaries"][audit]
            assert result["retained"], f"R16-PUMP-2: actual {audit} loses main/branch role: {result}"


@pytest.mark.parametrize("removed", ["label", "number"])
async def test_pump_cell_reader_rejects_deleted_actual_cell(tmp_path: Path, removed: str):
    source = await recompute_pump_input(None, None)
    document, _model = await render_actual_pump(source, tmp_path)
    with document, pymupdf.open(stream=document.tobytes(), filetype="pdf") as altered:
        before = pump_numeric_cell(altered[1], "Main supply")
        key = "label_bounds_pt" if removed == "label" else "bounds_pt"
        altered[1].add_redact_annot(pymupdf.Rect(before[key]), fill=(1, 1, 1))
        altered[1].apply_redactions()
        with pytest.raises(AssertionError, match="R16-PUMP_CELL_"):
            pump_numeric_cell(altered[1], "Main supply")
