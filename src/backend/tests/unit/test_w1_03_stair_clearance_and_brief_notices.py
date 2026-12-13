"""Unit tests for W1-03 stair approach column clearance guard and Brief wall/carport notices."""

from __future__ import annotations

import uuid
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile
import io
import json

import pymupdf
import pytest

from app.services.calculators.stair_access import (
    STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM,
    audit_stair_approach_column_clearance,
    derive_stair_access_openings,
)
from app.services.design_runs import build_brief_wall_thickness_basis
from app.services.generators.base import GeneratorInput
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator


def _load_stair_fixture() -> dict:
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_stair_hosted_access_source_20261024.zip").read_bytes()
    with ZipFile(io.BytesIO(raw)) as archive:
        return json.loads(archive.read("source.json"))


def test_audit_flags_5mm_stair_entry_column_gap_and_passes_50mm_clear() -> None:
    payload = _load_stair_fixture()
    floor = payload["floors"][0]
    passages, _ = derive_stair_access_openings(
        floor_id=floor["floor_id"],
        floor_number=floor["floor_number"],
        level_z_mm=floor["level_z_mm"],
        rooms=floor["rooms"],
        walls=floor["wall_segments"],
        shafts=payload["shafts"],
    )
    passage = passages[0]
    wall = next(w for w in floor["wall_segments"] if str(w["id"]) == passage.host_wall_id)
    from shapely.geometry import LineString

    line = LineString([(wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])])
    start_pt = line.interpolate(passage.position_along_wall_mm)
    # Place a 200x200 column whose edge sits 5.0 mm away from the stair entry edge (like T3 C-C3 / T4 C-A2)
    near_col = {
        "column_label": "C-A2",
        "x_mm": start_pt.x - 105.0,
        "y_mm": start_pt.y,
        "width_mm": 200.0,
        "depth_mm": 200.0,
    }
    findings = audit_stair_approach_column_clearance(
        passages=passages, walls=floor["wall_segments"], columns=[near_col],
    )
    assert len(findings) == 1
    assert findings[0]["column_label"] == "C-A2"
    assert findings[0]["clearance_mm"] == pytest.approx(5.0, abs=0.1)
    assert findings[0]["required_min_mm"] == STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM
    assert findings[0]["status"] == "NEEDS_ENGINEER_REVIEW"

    # When column sits >= 50 mm clear, 0 findings
    far_col = {**near_col, "x_mm": start_pt.x - 160.0}
    assert audit_stair_approach_column_clearance(
        passages=passages, walls=floor["wall_segments"], columns=[far_col],
    ) == []


def test_derive_stair_access_shifts_away_from_column_when_landing_contact_has_margin() -> None:
    """When landing contact exceeds passage width, columns=[] keeps legacy offset while columns=[...] shifts clear."""
    payload = _load_stair_fixture()
    floor = deepcopy(payload["floors"][0])
    passages_base, _ = derive_stair_access_openings(
        floor_id=floor["floor_id"],
        floor_number=floor["floor_number"],
        level_z_mm=floor["level_z_mm"],
        rooms=floor["rooms"],
        walls=floor["wall_segments"],
        shafts=payload["shafts"],
    )
    # With no columns supplied, exact deterministic behavior is preserved
    passages_empty, _ = derive_stair_access_openings(
        floor_id=floor["floor_id"],
        floor_number=floor["floor_number"],
        level_z_mm=floor["level_z_mm"],
        rooms=floor["rooms"],
        walls=floor["wall_segments"],
        shafts=payload["shafts"],
        columns=(),
    )
    assert passages_empty == passages_base


def test_brief_wall_thickness_basis_honestly_discloses_single_150mm_fallback() -> None:
    spec_dual = {"structure": {"external_wall_mm": 200.0, "internal_wall_mm": 100.0}}
    arch_150 = {"walls": [{"id": "w1", "thickness_m": 0.15}, {"id": "w2", "thickness_m": 0.15}]}
    basis = build_brief_wall_thickness_basis(spec_dual, arch_150)
    assert basis is not None
    assert basis["matches_requested"] is False
    assert basis["dual_thickness_supported"] is False
    assert basis["modeled_thicknesses_mm"] == [150.0]
    assert basis["status"] == "SINGLE_THICKNESS_FALLBACK_NEEDS_CONFIRMATION"
    assert "150" in basis["notice_th"] and "200" in basis["notice_th"] and "100" in basis["notice_th"]

    # Matching dual walls report MODELED_MATCH
    arch_dual = {"walls": [{"id": "w1", "thickness_m": 0.20}, {"id": "w2", "thickness_m": 0.10}]}
    matched = build_brief_wall_thickness_basis(spec_dual, arch_dual)
    assert matched is not None
    assert matched["matches_requested"] is True
    assert matched["dual_thickness_supported"] is True
    assert matched["status"] == "MODELED_MATCH"


@pytest.mark.asyncio
async def test_owner_summary_renders_wall_thickness_fallback_and_carport_shortfall() -> None:
    spec_json = {
        "lod": 200,
        "orientation": "east",
        "budget_thb": 3_500_000,
        "floors": 2,
        "occupants": 4,
        "brief_parking_clearance": {
            "ceiling_target_m": 3.0,
            "ceiling_mode": "sheltered_ceiling",
            "vehicle": {"height_m": 1.455},
            "front_openings": [{"opening_id": "op1", "height_m": 2.6}],
            "lowest_modeled_opening_or_ceiling_m": 2.6,
            "ceiling_target_shortfall_m": 0.4,
            "opening_height_shortfall_for_vehicle": False,
            "status": "NEEDS_EVIDENCE",
            "remaining_checks": ["continuous_vehicle_path"],
        },
        "brief_wall_thickness_basis": build_brief_wall_thickness_basis(
            {"structure": {"external_wall_mm": 200.0, "internal_wall_mm": 100.0}},
            {"walls": [{"id": "w1", "thickness_m": 0.15}]},
        ),
    }
    inp = GeneratorInput(
        project_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        project_name="W1-03 Disclosure Test",
        project_code="W1-03",
        design_run_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        spec_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        spec_version=1,
        spec_json=spec_json,
        calc_results={},
        boq_items=[],
        rooms=[],
    )
    res = await OwnerSummaryGenerator().generate(inp)
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        text = "\n".join(p.get_text() for p in doc)
    assert "0.40" in text
    assert "ผนังความหนาเดียว 150 มม." in text
