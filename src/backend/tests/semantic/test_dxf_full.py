"""
Wave 4 Semantic Test — Full DXF Semantic Validation
======================================================
Engineer time-saving level DXF tests that parse generated FLR-PLAN-DXF exports
and assert structural, geometric, and metadata correctness.

Key assertions:
  - DXF version >= AC1024, $INSUNITS == 4 (mm), SCAFFOLD appid registered
  - All required AIA/ISO convention layers present
  - Room polylines closed, room text labels present, dimensions and north arrow
  - Door and window entities on correct layers, door/window blocks exist
  - SCAFFOLD XDATA on >= 5 entities with UUID in XDATA
  - Raw DXF bytes contain SCAFFOLD-RUN audit tag
"""

from __future__ import annotations

import re
from typing import Any

import ezdxf
import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = [pytest.mark.asyncio, pytest.mark.current]

# ── Conditional skip when ezdxf is not installed ──────────────────────────

REQUIRED_LAYERS: set[str] = {
    "A-WALL",
    "A-DOOR",
    "A-WIND",
    "A-DIMS",
    "A-GRID",
    "X-NORT",
    "X-TBLK",
}

EXPECTED_ROOM_LABELS = {"LIVING", "KITCHEN", "BEDROOM", "BATHROOM"}

AUDIT_TAG_PATTERN = re.compile(
    r"^SCAFFOLD-RUN:"
    r"(?P<project>[^:]+):"
    r"v(?P<spec_version>[0-9]+):"
    r"run-(?P<design_run_id>[0-9a-fA-F-]{36})"
    r"(?::exp-(?P<export_id>[0-9a-fA-F-]{36}))?$",
    re.MULTILINE,
)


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
        pytest.fail(f"DXF generation failed: {resp.text[:500]}")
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


# ── Test Classes ──────────────────────────────────────────────────────────


class TestDXFFundamentals:
    """Validate DXF version, units, and application registration."""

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

    async def test_parses(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF must parse without error via ezdxf."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        # If we get here without exception, parsing succeeded
        assert doc is not None, "DXF parsing returned None"

    async def test_version_ac1024_or_higher(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF $ACADVER must be >= AC1024 (AutoCAD 2010+)."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        acadver = doc.header.get("$ACADVER", None)
        assert acadver is not None, "$ACADVER header missing"
        # Extract numeric part: AC1024 -> 1024
        numeric_part = "".join(ch for ch in str(acadver) if ch.isdigit())
        version_num = int(numeric_part) if numeric_part else 0
        assert version_num >= 1024, (
            f"Expected DXF version >= AC1024, got {acadver} (numeric {version_num})"
        )

    async def test_insunits_millimeters(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF $INSUNITS must be 4 (millimeters)."""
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


class TestDXFLayers:
    """Validate that all required AIA/ISO convention layers exist."""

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

    async def test_all_required_layers_present(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DXF must contain all required convention layers."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        dxf_layers = {layer.dxf.name for layer in doc.layers}

        missing = REQUIRED_LAYERS - dxf_layers
        assert not missing, (
            f"Required DXF layers missing: {missing}. "
            f"Found layers: {sorted(dxf_layers)}"
        )

    async def test_no_unknown_layers(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """All entity layers must be in the expected set or explicitly allowed."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)

        known_layers: set[str] = {
            "0",
            "DEFPOINTS",
            "Defpoints",  # ezdxf auto-creates this variant
            "A-WALL",
            "A-WALL-HATCH",
            "A-DOOR",
            "A-WIND",
            "A-ROOM",
            "A-DIMS",
            "A-FIXT",
            "A-ANNO",
            "A-GRID",
            "A-ELEV",
            "A-CEIL",
            "A-ROOF",
            "E-LIGHT",
            "E-POWER",
            "E-CIRC",
            "E-PANEL",
            "E-TEXT",
            "E-DIMS",
            "S-PIPE",
            "S-FIXT",
            "S-RISER",
            "S-VENT",
            "S-TEXT",
            "C-GRID",
            "C-COL",
            "C-FOOT",
            "C-BEAM",
            "C-REBAR",
            "C-DIMS",
            "C-TEXT",
            "C-SITE",
            "C-ROAD",
            "C-SETBACK",
            "X-TBLK",
            "X-NORT",
            "X-SCBAR",
            "X-VPORT",
        }

        dxf_layers = {layer.dxf.name for layer in doc.layers}
        extra = dxf_layers - known_layers
        assert not extra, (
            f"Unexpected extra layers: {extra}"
        )


class TestDXFGeometry:
    """Validate room geometry, labels, dimensions, and north arrow."""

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

    async def test_room_polylines_are_closed(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Room polylines on A-ROOM-AREA must be closed with >= 4 vertices."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        room_polylines = list(msp.query('LWPOLYLINE[layer=="A-ROOM"]'))
        assert len(room_polylines) >= 1, (
            "Expected at least 1 LWPOLYLINE on A-ROOM"
        )

        for ent in room_polylines:
            assert ent.closed, "A-ROOM polyline must be closed"
            assert len(ent) >= 4, (
                f"A-ROOM polyline has {len(ent)} points, expected >= 4"
            )

    async def test_room_text_labels_present(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """At least 2 room labels must match expected room types."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        text_entities = list(msp.query('TEXT[layer=="A-ROOM"]'))
        text_entities += list(msp.query('MTEXT[layer=="A-ROOM"]'))
        assert len(text_entities) >= 1, (
            "Expected at least 1 TEXT/MTEXT entity on A-ROOM"
        )

        found_labels = set()
        for ent in text_entities:
            raw = ent.dxf.text if hasattr(ent.dxf, "text") else str(ent.get_text())
            found_labels.add(raw.strip().upper())

        matched = {
            expected
            for expected in EXPECTED_ROOM_LABELS
            if any(
                label == expected or label.startswith(f"{expected} ")
                for label in found_labels
            )
        }
        assert len(matched) >= 2, (
            f"Expected at least 2 of {EXPECTED_ROOM_LABELS} in room text labels, "
            f"found {matched} in {found_labels}"
        )

    async def test_dimensions_present(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """At least 4 DIMENSION entities must exist on A-DIMS layer."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        dims = list(msp.query('DIMENSION[layer=="A-DIMS"]'))
        assert len(dims) >= 4, (
            f"Expected at least 4 DIMENSION entities on A-DIMS, found {len(dims)}"
        )

    async def test_north_arrow_present(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """North arrow must be present via TEXT on A-NORTH or INSERT NORTH_ARROW."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        north_text = list(msp.query('TEXT[layer=="X-NORT"]'))
        north_inserts = list(msp.query('INSERT[layer=="X-NORT"]'))

        if north_text:
            found = any(
                "N" in (t.dxf.text or "").upper() for t in north_text
            )
            assert found, "TEXT on X-NORT does not contain 'N' for north"
        elif north_inserts:
            # Check for block named NORTH_ARROW
            block_names = {ins.dxf.name.upper() for ins in north_inserts}
            assert "NORTH_ARROW" in block_names or any(
                "NORTH" in name for name in block_names
            ), (
                f"No INSERT with NORTH in block name on X-NORT: {block_names}"
            )
        else:
            pytest.fail(
                "No TEXT or INSERT entities found on X-NORT layer"
            )


class TestDXFOpeningsAndBlocks:
    """Validate doors, windows, and block definitions."""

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

    async def test_door_entities_on_a_door(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """At least 3 door entities must exist on A-DOOR layer.

        Doors may be INSERT (block references), LWPOLYLINE, or LINE.
        """
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        door_entities = list(
            msp.query('*[layer=="A-DOOR"]')
        )
        assert len(door_entities) >= 3, (
            f"Expected at least 3 entities on A-DOOR, found {len(door_entities)}"
        )

    async def test_window_entities_on_a_window(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """At least 2 window entities must exist on A-WINDOW layer."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        window_entities = list(
            msp.query('*[layer=="A-WIND"]')
        )
        assert len(window_entities) >= 2, (
            f"Expected at least 2 entities on A-WIND, found {len(window_entities)}"
        )

    async def test_block_library_has_door_and_window(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Block definitions must include door and window blocks."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)

        block_names = {b.name.upper() for b in doc.blocks}

        has_door_block = any("DOOR" in name for name in block_names)
        has_window_block = any("WINDOW" in name for name in block_names)

        assert has_door_block, (
            f"No door block found in block definitions. "
            f"Blocks: {sorted(block_names)}"
        )
        assert has_window_block, (
            f"No window block found in block definitions. "
            f"Blocks: {sorted(block_names)}"
        )


class TestDXFXDATA:
    """Validate SCAFFOLD XDATA presence on entities."""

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

    async def test_xdata_on_multiple_entities(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """At least 5 entities must carry SCAFFOLD XDATA."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        # Query all modelspace entities that have XDATA
        scaffold_xdata_count = 0
        for entity in msp:
            try:
                xdata = entity.get_xdata("SCAFFOLD")
                if xdata:
                    scaffold_xdata_count += 1
            except ezdxf.DXFValueError:
                # AppID not registered for this entity — no XDATA
                pass
            except Exception:
                pass

        assert scaffold_xdata_count >= 5, (
            f"Expected at least 5 entities with SCAFFOLD XDATA, "
            f"found {scaffold_xdata_count}"
        )

    async def test_uuid_in_xdata(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """At least one SCAFFOLD XDATA value must contain a UUID."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        doc = _load_dxf(content)
        msp = doc.modelspace()

        uuid_re = re.compile(
            r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
        )

        for entity in msp:
            try:
                xdata = entity.get_xdata("SCAFFOLD")
                for tag in xdata:
                    value = str(tag.value)
                    if uuid_re.search(value):
                        return  # Found a UUID — test passes
            except (ezdxf.DXFValueError, Exception):
                continue

        pytest.fail("No UUID found in any SCAFFOLD XDATA value")


class TestDXFAuditTag:
    """Validate SCAFFOLD-RUN audit tag in raw DXF bytes."""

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

    async def test_audit_tag_in_raw_bytes(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Raw DXF bytes must contain a SCAFFOLD-RUN pattern."""
        content = await _download_dxf_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        if content.startswith(b"PK\x03\x04"):
            import zipfile
            import io
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                dxf_names = [name for name in zf.namelist() if name.endswith(".dxf")]
                if dxf_names:
                    content = zf.read(dxf_names[0])
        text = content.decode("utf-8", errors="replace")

        match = AUDIT_TAG_PATTERN.search(text)
        assert match is not None, (
            "SCAFFOLD-RUN audit tag not found in raw DXF bytes"
        )

        # The audit tag must reference the expected design run
        run_id_in_tag = match.group("design_run_id")
        assert run_id_in_tag == str(design_run["design_run_id"]), (
            f"Audit tag design_run_id mismatch: {run_id_in_tag} "
            f"!= {design_run['design_run_id']}"
        )
