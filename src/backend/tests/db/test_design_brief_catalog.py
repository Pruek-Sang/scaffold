"""
Design brief catalog integration tests.

These tests verify that the controlled brief taxonomy is seeded into the real
PostgreSQL database and that brief mapping audit runs can be persisted.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession


PROJECT_ROOT = Path(__file__).resolve().parents[4]
SEEDS_DIR = PROJECT_ROOT / "src" / "database" / "seeds"
sys.path.insert(0, str(SEEDS_DIR))

from seed_design_brief_catalog import (  # noqa: E402
    DESIGN_BRIEF_CATALOG_ENTRIES,
    seed_design_brief_catalog,
)


pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        not os.environ.get("DATABASE_URL"),
        reason="DATABASE_URL is required for live design brief catalog tests.",
    ),
]


def _bind_values(prefix: str, values: list[str]) -> tuple[str, dict[str, str]]:
    placeholders: list[str] = []
    params: dict[str, str] = {}
    for index, value in enumerate(values):
        key = f"{prefix}_{index}"
        placeholders.append(f":{key}")
        params[key] = value
    return ", ".join(placeholders), params


async def test_design_brief_catalog_seed_has_real_rows(
    auto_apply_migrations: None,
    test_engine: AsyncEngine,
) -> None:
    async with AsyncSession(test_engine) as session:
        counts = await seed_design_brief_catalog(session)

    expected_codes = [entry["code"] for entry in DESIGN_BRIEF_CATALOG_ENTRIES]
    code_placeholders, code_params = _bind_values("code", expected_codes)

    async with AsyncSession(test_engine) as session:
        rows = (
            await session.execute(
                text(
                    f"""
                    SELECT code, kind, name, description, data
                    FROM bim.catalog_entries
                    WHERE code IN ({code_placeholders})
                      AND discipline = 'brief'
                      AND is_active = true
                    """
                ),
                code_params,
            )
        ).mappings().all()

        assert counts["total"] == len(DESIGN_BRIEF_CATALOG_ENTRIES)
        assert len(rows) == len(DESIGN_BRIEF_CATALOG_ENTRIES)

        rows_by_code: dict[str, Any] = {row["code"]: row for row in rows}
        style = rows_by_code["PROFILE_STYLE_TROPICAL_MODERN_THAI"]
        assert style["kind"] == "style_profile"
        assert style["data"]["label_th"] == "โมเดิร์นไทยเขตร้อน"
        assert "wide_eaves" in style["data"]["design_bias"]["roof"]
        assert style["data"]["rag_role"] == "explain_only"

        room_template = rows_by_code["TEMPLATE_ROOM_FAMILY_HOUSE_BASE"]
        assert room_template["kind"] == "room_program_template"
        assert room_template["data"]["parameters"]["floor_count"]["allowed"] == [1, 2, 3]
        assert "plot_width" in room_template["data"]["unresolved_required"]

        handoff = rows_by_code["INTENT_OUTPUT_CONTRACTOR_HANDOFF_PACK"]
        assert handoff["kind"] == "output_intent"
        assert handoff["data"]["requires_validation"] is True
        assert handoff["data"]["requires_engineer_review"] is True

        kind_placeholders, kind_params = _bind_values(
            "kind",
            sorted({entry["kind"] for entry in DESIGN_BRIEF_CATALOG_ENTRIES}),
        )
        kind_counts = (
            await session.execute(
                text(
                    f"""
                    SELECT kind, COUNT(*) AS row_count
                    FROM bim.catalog_entries
                    WHERE code IN ({code_placeholders})
                      AND kind IN ({kind_placeholders})
                      AND discipline = 'brief'
                      AND is_active = true
                    GROUP BY kind
                    """
                ),
                {**code_params, **kind_params},
            )
        ).mappings().all()

    actual_by_kind = {row["kind"]: row["row_count"] for row in kind_counts}
    expected_by_kind: dict[str, int] = {}
    for entry in DESIGN_BRIEF_CATALOG_ENTRIES:
        expected_by_kind[entry["kind"]] = expected_by_kind.get(entry["kind"], 0) + 1
    assert actual_by_kind == expected_by_kind


async def test_brief_mapping_runs_table_round_trips_real_data(
    auto_apply_migrations: None,
    test_engine: AsyncEngine,
) -> None:
    suffix = uuid.uuid4().hex[:10]
    mapping_payload = {
        "style_profile": {
            "value": "PROFILE_STYLE_TROPICAL_MODERN_THAI",
            "confidence": 0.88,
        },
        "lifestyle_profile": {
            "value": "PROFILE_LIFE_FAMILY_WITH_ELDERLY",
            "confidence": 0.91,
        },
    }
    unresolved_payload = [
        "plot_width",
        "plot_depth",
        "road_orientation",
        "parking_count",
    ]
    confidence_payload = {
        "overall": 0.86,
        "requires_confirmation": True,
    }

    async with AsyncSession(test_engine) as session:
        try:
            owner_id = (
                await session.execute(
                    text(
                        """
                        INSERT INTO admin.users (email, password_hash, display_name)
                        VALUES (:email, 'test-hash', 'Brief Mapping Test Owner')
                        RETURNING id
                        """
                    ),
                    {"email": f"brief-map-{suffix}@scaffold-test.dev"},
                )
            ).scalar_one()
            project_id = (
                await session.execute(
                    text(
                        """
                        INSERT INTO bim.projects (owner_id, code, name)
                        VALUES (:owner_id, :code, 'Brief Mapping Test Project')
                        RETURNING id
                        """
                    ),
                    {"owner_id": owner_id, "code": f"BRIEF-MAP-{suffix}"},
                )
            ).scalar_one()
            run_id = (
                await session.execute(
                    text(
                        """
                        INSERT INTO bim.brief_mapping_runs
                            (project_id, mapping_json, unresolved_json,
                             confidence_json, status, created_by)
                        VALUES
                            (:project_id, CAST(:mapping_json AS jsonb),
                             CAST(:unresolved_json AS jsonb),
                             CAST(:confidence_json AS jsonb), 'draft', :created_by)
                        RETURNING id
                        """
                    ),
                    {
                        "project_id": project_id,
                        "mapping_json": json.dumps(mapping_payload),
                        "unresolved_json": json.dumps(unresolved_payload),
                        "confidence_json": json.dumps(confidence_payload),
                        "created_by": owner_id,
                    },
                )
            ).scalar_one()

            row = (
                await session.execute(
                    text(
                        """
                        SELECT project_id, mapping_json, unresolved_json,
                               confidence_json, status, created_by
                        FROM bim.brief_mapping_runs
                        WHERE id = :run_id
                        """
                    ),
                    {"run_id": run_id},
                )
            ).mappings().one()

            assert row["project_id"] == project_id
            assert row["mapping_json"] == mapping_payload
            assert row["unresolved_json"] == unresolved_payload
            assert row["confidence_json"] == confidence_payload
            assert row["status"] == "draft"
            assert row["created_by"] == owner_id
        finally:
            await session.rollback()
