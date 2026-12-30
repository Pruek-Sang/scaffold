"""Tests for BIM124 Companion >=2-Page Assumption/Price PDF, REF29 E3 alignment, and Project Overrides."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import io
import json
from uuid import uuid4

import pymupdf
from pypdf import PdfReader
import pytest

from app.services.calculators.estimate_reference import (
    preliminary_basis,
    preliminary_price_data,
    regional_snapshot,
)
from app.services.calculators.project_override_plan import preview_project_overrides
from app.services.calculators.public_price_reference import (
    bundled_snapshot,
    ceiling_price_snapshot,
    equipment_price_snapshot,
    floor_price_snapshot,
    unbilled_price_snapshot,
)
from app.services.exports import COMPANION_DOCUMENT_GENERATORS, DOCUMENT_GENERATORS
from app.services.generators.assumption_register_generator import (
    EMBEDDED_JSON_FILENAME,
    AssumptionRegisterGenerator,
)
from app.services.generators.base import GeneratorInput
from app.services.generators.ceiling_zone_sheets import zone_notes
from app.services.generators.lighting_rcp_generator import _room_ceiling_tag
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator
from tests.unit.test_phase28i_estimate_review import sample


def _make_v3_run():
    raw = sample()
    dry_room = "00000000-0000-0000-0000-000000000101"
    wet_room = "00000000-0000-0000-0000-000000000102"
    data = GeneratorInput(
        project_id=uuid4(),
        project_name="โครงการบ้านทดสอบ V3",
        project_code="PRJ-V3-001",
        design_run_id=raw.design_run_id,
        spec_version=3,
        spec_id=uuid4(),
        export_id=uuid4(),
        rooms=[
            {"id": dry_room, "name": "Living Room", "type": "living", "area_m2": 28.0},
            {"id": wet_room, "name": "Bathroom 1", "type": "bathroom", "area_m2": 6.5},
        ],
        calc_results=raw.calc_results,
        boq_items=raw.boq_items,
        spec_json=raw.spec_json,
        dxf_composition=None,
    )
    data.spec_json.update(
        architecture_geometry={
            "floors": [
                {
                    "id": "00000000-0000-0000-0000-000000000001",
                    "floor_number": 1,
                    "level_z_m": 0.0,
                    "slab_thickness_m": 0.15,
                }
            ],
            "walls": [],
            "openings": [],
            "rooms": [
                {"id": dry_room, "room_type": "living"},
                {"id": wet_room, "room_type": "bathroom"},
            ],
            "ancillary_geometry": {},
        },
        public_price_reference=bundled_snapshot(),
        preliminary_basis=preliminary_basis("central_bkk", "thai_standard_plugon"),
        preliminary_price_book=preliminary_price_data(),
        regional_cost_reference=regional_snapshot(),
        preliminary_price_origin="bundled",
        floor_price_reference=floor_price_snapshot(),
        unbilled_work_version=1,
        unbilled_price_reference=unbilled_price_snapshot(3),
        ceiling_price_reference=ceiling_price_snapshot(),
        equipment_price_reference=equipment_price_snapshot(5),
        comparable_pricing_version=1,
        preliminary_ceiling_parameter_register=[
            {"room_id": dry_room, "catalog_source": {"environment": "interior_dry", "code": "ARCH-CEIL-GYP9"}},
            {
                "room_id": wet_room,
                "catalog_source": {"environment": "interior_humid", "code": "ARCH-CEIL-GYP9", "board": "MoistBloc"},
            },
        ],
    )
    data.calc_results["architecture"] = {
        "gfa_m2": 34.5,
        "floor_count": 1,
        "rooms": data.rooms,
    }
    data.calc_results["civil"] = {
        "civil_v2": {
            "profile": {"soil": {"allowable_bearing_kpa": 50.0, "basis": "Bangkok soft clay", "source_status": "profile_assumed"}},
            "foundations": [
                {"footing_code": f"PC{i}", "pile_count": qty, "pile_safe_load_kn": 97.5}
                for i, qty in enumerate((6, 6, 5, 5, 5, 5, 5, 5, 5), 1)
            ],
        }
    }
    data.calc_results["boq"]["items"] = data.calc_results["boq"]["items"][:2]
    data.calc_results["boq"]["items"][1].update(kind="branch_breaker", section="branch_protection")
    data.calc_results["sanitary"] = {"route_measurements": {"rows": []}}
    from app.services.generators.estimate_review import estimate_review
    from app.services.calculators.boq_budget import build_budget

    rev = estimate_review(data, include_supplement=True)
    # Remove synthetic UNMEASURED rows lacking vertices in minimal unit fixture
    rev["scope"] = [r for r in rev["scope"] if r.get("quantity") is not None]
    data.spec_json["boq_budget"] = build_budget(data, rev)
    return data, dry_room, wet_room


@pytest.mark.asyncio
async def test_assumption_register_pdf_has_two_plus_pages_and_embedded_json():
    data, _, _ = _make_v3_run()
    gen = AssumptionRegisterGenerator()
    result = await gen.generate(data)

    assert result.document_code == "ASSUMPTION-REGISTER"
    assert result.file_format == "pdf"
    assert result.metadata["page_count"] >= 2

    reader = PdfReader(io.BytesIO(result.content))
    assert len(reader.pages) >= 2
    assert EMBEDDED_JSON_FILENAME in reader.attachments
    embedded_blobs = reader.attachments[EMBEDDED_JSON_FILENAME]
    assert len(embedded_blobs) == 1
    raw_json = embedded_blobs[0]
    assert sha256(raw_json).hexdigest() == result.metadata["embedded_json_sha256"]

    parsed = json.loads(raw_json.decode("utf-8"))
    assert parsed["schema"] == "scaffold.assumption_register/1"
    assert parsed["status_lock"] == "PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD"
    assert parsed["budget_overview"]["unmatched_count"] == 0
    assert parsed["budget_overview"]["pile_reconciliation"]["foundations_pile_count"] == 47
    assert parsed["budget_overview"]["pile_reconciliation"]["unbilled_priced_count"] == 47
    assert parsed["budget_overview"]["pile_reconciliation"]["unbilled_total_thb"] == 287770.0
    assert any(r["id"] == "unbilled.pile" and "source_field" in r for r in parsed["price_register"])

    with pymupdf.open(stream=result.content, filetype="pdf") as doc:
        page1_text = doc[0].get_text()
        page2_text = " ".join(doc[i].get_text() for i in range(1, len(doc)))
        page2_norm = page2_text.replace("\u2011", "-")
        assert "เอกสารประกอบค่าสมมติ" in page1_text
        assert "47 ต้น" in page1_text
        assert "PARAM-SITE-GROUND-DATUM" in page2_norm
        assert "unbilled.pile" in page2_norm


@pytest.mark.asyncio
async def test_owner_summary_v3_has_full_budget_and_zero_waiting_phrases():
    data, _, _ = _make_v3_run()
    res = await OwnerSummaryGenerator().generate(data)
    assert res.metadata["estimated_cost_thb"] > 287770.0

    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        all_text = "\n".join(p.get_text() for p in doc)
        assert "ASSUMPTION-REGISTER" in all_text
        assert "งบประมาณทั้งหลังรวมภาษี" in all_text
        assert "รอราคา" not in all_text
        assert "รอยืนยัน" not in all_text


def test_ref29_e3_room_tags_and_zone_notes_align_with_boq():
    data, dry_room, wet_room = _make_v3_run()
    tags = {"ARCH-CEIL-GYP9": "CF1", "CLG-FIBRECEMENT-VENTED-4": "CF2"}

    assert _room_ceiling_tag(dry_room, "ARCH-CEIL-GYP9", tags, data.spec_json) == "CF1"
    assert _room_ceiling_tag(wet_room, "ARCH-CEIL-GYP9", tags, data.spec_json) == "CF1-M"
    # Legacy Run without comparable_pricing_version preserves original tag
    legacy_spec = {k: v for k, v in data.spec_json.items() if k not in ("comparable_pricing_version", "ceiling_price_reference")}
    assert _room_ceiling_tag(wet_room, "ARCH-CEIL-GYP9", tags, legacy_spec) == "CF1"

    floors = [{
        "floor_number": 1,
        "zones": [
            {"name": "Living", "kind": "dry", "tag": "CF1", "height_mm": 2700, "bill_m2": 28.0, "clear_m2": 26.5, "lamps": []},
            {"name": "Bath", "kind": "humid", "tag": "CF1-M", "height_mm": 2600, "bill_m2": 6.5, "clear_m2": 5.9, "lamps": []},
        ],
    }]
    notes_v3 = zone_notes(floors, floors[0], split_priced=True)
    assert not any("ใช้รหัสราคาเดียวกัน" in n for n in notes_v3)
    assert any("แยกรหัสและอัตราฝ้าส่วนแห้ง (CF1) กับฝ้าทนชื้น (CF1-M)" in n for n in notes_v3)


def test_project_override_preview_validates_units_and_keeps_source_immutable():
    data, _, _ = _make_v3_run()
    snapshot_before = deepcopy((data.spec_json, data.boq_items, data.calc_results))

    # 1. Price-only override keeps geometry_unchanged=True
    diff = preview_project_overrides(
        data,
        price_overrides=[
            {
                "ref": "unbilled.pile",
                "unit": "pile",
                "unit_price_thb": 6500.0,
                "effective_date": "2026-12-30",
                "vat_basis": "VAT_EXCLUDED",
                "source": "ใบเสนอราคาเข็มตอกโครงการ",
            }
        ],
    )
    assert diff["source_run_immutable"] is True
    assert diff["geometry_unchanged"] is True
    assert diff["requires_layout_recalculation"] is False
    assert diff["after_budget_total_thb"] != diff["before_budget_total_thb"]
    assert (data.spec_json, data.boq_items, data.calc_results) == snapshot_before

    # 2. Incompatible unit fails closed
    with pytest.raises(ValueError, match="PRICE_OVERRIDE_UNIT_MISMATCH"):
        preview_project_overrides(
            data,
            price_overrides=[
                {
                    "ref": "unbilled.pile",
                    "unit": "m2",
                    "unit_price_thb": 500.0,
                    "effective_date": "2026-12-30",
                    "vat_basis": "VAT_EXCLUDED",
                }
            ],
        )

    # 3. Land override flags layout/level/quantity recalculation
    land_diff = preview_project_overrides(
        data,
        land_overrides={"area_sqw": 85.0, "ground_level_m": -0.35},
    )
    assert land_diff["geometry_unchanged"] is False
    assert land_diff["requires_layout_recalculation"] is True
    assert "X3" in land_diff["sheets_to_reissue"]
    assert "FLR-PLAN-PDF" in land_diff["sheets_to_reissue"]


def test_companion_generator_preserves_31_canonical_batch_codes():
    assert len(DOCUMENT_GENERATORS) == 31
    assert "ASSUMPTION-REGISTER" in COMPANION_DOCUMENT_GENERATORS
