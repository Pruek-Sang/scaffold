"""Optional combined inventory including the DXF archive."""

from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.semantic.test_document_generators import _auth_headers, _download_export

pytestmark = [pytest.mark.asyncio, pytest.mark.current, pytest.mark.golden_full]


# ── Cross-generator: Registered codes generate non-empty content ──────────────


class TestAllGeneratorsProduceContent:
    """Every registered generator must produce non-empty output."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _auth_headers(test_engine, test_user)

    async def test_all_twenty_codes_generate(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """All DOCUMENT_GENERATORS codes must produce > 100 byte output."""
        from app.services.exports import DOCUMENT_GENERATORS

        expected_codes = {
            "A-00", "A-11", "A-12", "A-24", "A2", "A3", "A4", "A6", "A7",
            "BIM-MODEL", "BOQ-ARCH", "BOQ-CONC", "BOQ-DW", "BOQ-ELEC", "BOQ-SAN",
            "C3", "C4", "E3", "E4", "FIXTURE-SCHEDULE", "FLR-PLAN-DXF", "FLR-PLAN-PDF",
            "LOAD-SCHEDULE", "OWNER-SUMMARY", "PIPE-LAYOUT", "PUMP-CALC", "REBAR-SCHEDULE",
            "SLD", "STR-CALC", "X2", "X3", "ASSUMPTION-REGISTER",
        }
        assert set(DOCUMENT_GENERATORS) == expected_codes

        for doc_code in sorted(expected_codes):
            data = await _download_export(
                async_client, str(design_run["design_run_id"]), doc_code, auth_headers
            )
            assert len(data) > 100, (
                f"{doc_code} output too small: {len(data)} bytes (expected > 100)"
            )
