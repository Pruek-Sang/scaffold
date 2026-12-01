"""Actual calculated panel identities must fit without changing source values."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

import pytest

from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_panel_presentation import (
    ONE_PHASE_WIDTHS,
    THREE_PHASE_REGISTER_WIDTHS,
    _identity_column_widths,
    build_panel_presentation,
)
from tests.helpers.report_panel_cad import (
    panel_actual_cell_bounds,
    recompute_panel_input,
    render_actual_panel,
    verify_panel_values,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("identity", ["AC-OWNER-KITCHEN", "EQUIP-PRIMARY-AC-ROOM-003"])
async def test_actual_long_circuit_identity_fits_cad_and_workbook(
    tmp_path: Path, phase_count: int, identity: str,
) -> None:
    source = await recompute_panel_input(phase_count)
    circuit = next(row for row in source.calc_results["electrical"]["circuits"]
                   if row["type"] == "air_conditioner")
    original_values = {key: deepcopy(value) for key, value in circuit.items() if key != "circuit_id"}
    circuit["circuit_id"] = identity
    before = deepcopy(asdict(source))
    document, workbook, model = await render_actual_panel(source, tmp_path)
    verify_panel_values(document, workbook, model, source.calc_results["electrical"])
    measurements = panel_actual_cell_bounds(document)
    assert all(row["fits"] and row["text_height_paper_mm"] >= 2.5 for row in measurements)
    identities = [row for row in measurements
                  if row["circuit_id"] == identity and row["field"] == "main_circuit_id"]
    assert len(identities) == 1 and identities[0]["text"] == identity
    assert {key: value for key, value in circuit.items() if key != "circuit_id"} == original_values
    assert asdict(source) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_short_circuit_identity_column_tracks_are_unchanged(phase_count: int) -> None:
    source = await recompute_panel_input(phase_count)
    _, panel = build_electrical_models(source)
    presentation = build_panel_presentation(panel.to_payload(), source.project_name)
    cells = [cell for page in presentation.pages for cell in page.cells if cell.field == "main_circuit_id"]
    assert len(cells) == len(panel.circuits)
    assert {cell.width for cell in cells} == {20.0}
    assert {cell.text_height for cell in cells} == {2.5}


@pytest.mark.parametrize("widths", [ONE_PHASE_WIDTHS, THREE_PHASE_REGISTER_WIDTHS])
def test_empty_identity_inventory_preserves_existing_tracks(widths: tuple[int, ...]) -> None:
    assert _identity_column_widths(widths, []) == widths
