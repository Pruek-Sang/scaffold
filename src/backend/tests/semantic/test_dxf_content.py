"""
Wave 4 Semantic Test — DXF Content Validation
================================================
Tests that generated DXF exports have the expected layers and geometry.

Key assertions:
  - FLR-PLAN-DXF has expected convention layers
  - Text annotations contain room names
  - Units are millimeters ($INSUNITS = 4)
  - XDATA appid "SCAFFOLD" is registered
  - Room area polylines exist on A-ROOM-AREA layer
"""

from __future__ import annotations

from io import StringIO
from typing import Any

import ezdxf
import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.helpers.cad_symbols import symbol_parts

pytestmark = [pytest.mark.asyncio, pytest.mark.current, pytest.mark.golden_full]

EXPECTED_DXF_LAYERS: set[str] = {
    "A-WALL",
    "A-DOOR",
    "A-WIND",
    "A-ROOM",
    "A-DIMS",
    "A-GRID",
    "X-NORT",
    "X-TBLK",
    "X-SCBAR",
}
LEGACY_LAYER_NAMES: set[str] = {"A-ROOM-TEXT", "X-GRID", "X-NORTH", "A-WINDOW",
                                 "A-ROOM-NAME", "A-ROOM-AREA", "A-ANNO-NOTE",
                                 "A-NORTH", "A-TITLE", "X-SCAL-BAR", "A-OPENING",
                                 "A-GRID-IDEN", "A-TEXT"}


async def _download_dxf_export(
    async_client: AsyncClient,
    design_run_id: str,
    headers: dict[str, str],
) -> bytes:
    """Generate and download the FLR-PLAN-DXF export."""
    doc_code = "FLR-PLAN-DXF"
    resp = await async_client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=headers,
    )
    if resp.status_code == 400:
        pytest.fail(
            f"DXF generation failed: {resp.text[:500]}"
        )
    assert resp.status_code in (200, 201), (
        f"Expected 200/201 for FLR-PLAN-DXF, "
        f"got {resp.status_code}: {resp.text[:300]}"
    )
    body = resp.json()
    export_id = body["id"]

    download_resp = await async_client.get(
        f"/api/v1/exports/{export_id}/download",
        headers=headers,
    )
    assert download_resp.status_code == 200, (
        f"DXF download failed: {download_resp.status_code}"
    )
    return download_resp.content


def _load_dxf(dxf_bytes: bytes) -> Any:
    """Load DXF from bytes and return the Drawing document."""
    import zipfile
    import io
    if dxf_bytes.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(io.BytesIO(dxf_bytes)) as zf:
            dxf_names = [name for name in zf.namelist() if name.endswith(".dxf")]
            if dxf_names:
                dxf_bytes = zf.read(dxf_names[0])
    content_str = dxf_bytes.decode("utf-8", errors="replace")
    return ezdxf.read(io.StringIO(content_str))


class TestFloorPlanDXF:
    """Validate FLR-PLAN-DXF layer structure and content."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        from app.auth.jwt import create_access_token

        token = create_access_token(
            user_id=str(test_user["id"]),
            role_names=["Project Owner"],
        )
        return {"Authorization": f"Bearer {token}"}

    async def test_expected_layers_exist(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FLR-PLAN-DXF must contain all expected layers."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        dxf_layers = {layer.dxf.name for layer in doc.layers}

        for expected in EXPECTED_DXF_LAYERS:
            assert expected in dxf_layers, (
                f"Expected DXF layer '{expected}' not found. "
                f"Found layers: {sorted(dxf_layers)}"
            )

    async def test_units_are_millimeters(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF $INSUNITS header must be 4 (millimeters)."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        insunits = doc.header.get("$INSUNITS", None)
        assert insunits == 4, (
            f"Expected $INSUNITS = 4 (millimeters), got {insunits}"
        )

    async def test_scaffold_appid_registered(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF must have registered the SCAFFOLD appid for XDATA."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        appid_names = {appid.dxf.name for appid in doc.appids}
        assert "SCAFFOLD" in appid_names, (
            f"Expected 'SCAFFOLD' appid in DXF, found: {sorted(appid_names)}"
        )

    async def test_room_entities_on_room_area_layer(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF must have closed room area polygons on A-ROOM-AREA."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        msp = doc.modelspace()

        room_entities = list(msp.query('LWPOLYLINE[layer=="A-ROOM"]'))
        assert len(room_entities) >= 1, (
            "Expected at least 1 LWPOLYLINE on A-ROOM layer"
        )

        # Each room should have a closed polyline with 4 points
        for ent in room_entities:
            assert ent.closed, "A-ROOM polyline must be closed"
            assert len(ent) >= 4, (
                f"A-ROOM polyline has {len(ent)} points, expected >= 4"
            )

    async def test_room_text_annotations_exist(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF must have TEXT entities on A-ROOM layer with room labels."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        msp = doc.modelspace()

        text_entities = list(msp.query('TEXT[layer=="A-ROOM"]'))
        assert len(text_entities) >= 1, (
            "Expected at least 1 TEXT entity on A-ROOM layer"
        )

        # Text should contain room-related labels
        all_text = " ".join(t.dxf.text.lower() for t in text_entities)
        room_terms = ["m\u00b2", "room", "bedroom", "living", "bathroom", "kitchen", "parking"]
        assert any(rt in all_text for rt in room_terms), (
            f"Room TEXT annotations do not contain expected terms. "
            f"Text: {all_text[:500]}"
        )

    async def test_north_arrow_exists(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF must have LINE entities on A-NORTH layer."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        msp = doc.modelspace()

        north_lines = [part for part in symbol_parts(msp.query('INSERT[layer=="X-NORT"]')) if part.dxftype() == "LINE"]
        assert len(north_lines) >= 2, (
            f"Expected at least 2 LINEs on X-NORT layer, "
            f"found {len(north_lines)}"
        )

    async def test_title_block_scale_bar_and_audit_xdata_exist(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF must include paper-space title block, scale bar, and audit XDATA."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        paper = doc.layout("Layout1")
        title_entities = [
            entity
            for entity in paper
            if getattr(entity.dxf, "layer", "") == "X-TBLK"
        ]
        scale_bar_entities = [
            entity
            for entity in paper
            if getattr(entity.dxf, "layer", "") == "X-SCBAR"
        ]
        assert title_entities, "Expected X-TBLK title block entities in paper space"
        assert scale_bar_entities, "Expected X-SCBAR entities in paper space"

        def _xdata_text(entity: Any) -> str:
            try:
                return " ".join(str(tag.value) for tag in entity.get_xdata("SCAFFOLD"))
            except Exception:
                return ""

        assert any(":exp-" in _xdata_text(entity) for entity in title_entities), (
            "Expected export_id lineage in title-block SCAFFOLD XDATA"
        )

    async def test_legacy_layers_are_not_used(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF entities must not use legacy non-convention layers."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        doc = _load_dxf(content)
        entity_layers = {
            entity.dxf.layer
            for layout in (doc.modelspace(), doc.layout("Layout1"))
            for entity in layout
            if entity.dxftype() != "VIEWPORT"
        }
        assert not entity_layers.intersection(LEGACY_LAYER_NAMES), (
            f"Legacy DXF layers still used: {entity_layers.intersection(LEGACY_LAYER_NAMES)}"
        )

    async def test_dxf_has_minimum_size(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF file must have a minimum reasonable size."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )

        # Minimum: header + layers + at least 1 room = ~2KB
        assert len(content) >= 2000, (
            f"FLR-PLAN-DXF too small ({len(content)} bytes) — "
            f"likely generation failed"
        )
