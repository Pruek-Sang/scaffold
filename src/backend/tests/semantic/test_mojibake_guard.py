"""Optional DXF text readback."""

from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.semantic.test_document_text import _download_export_content, _has_mojibake

pytestmark = [pytest.mark.asyncio, pytest.mark.current]


class TestDXFValidUTF8:
    """Verify DXF exports decode cleanly as strict UTF-8."""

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

    async def test_dxf_valid_utf8(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FLR-PLAN-DXF bytes must decode as strict UTF-8.

        For multi-floor Mode 1 output (ZIP), each contained DXF must be valid UTF-8.
        For single-floor legacy output (raw DXF), the bytes themselves must be valid UTF-8.
        """
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-DXF",
            headers=auth_headers,
        )

        import zipfile
        from io import BytesIO

        # If content is a ZIP (Mode 1 multi-floor), unwrap and check each DXF
        if content[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(BytesIO(content)) as zf:
                dxf_names = [n for n in zf.namelist() if n.endswith(".dxf")]
                assert dxf_names, "ZIP contains no DXF files"
                for dxf_name in dxf_names:
                    dxf_bytes = zf.read(dxf_name)
                    try:
                        dxf_bytes.decode("utf-8", errors="strict")
                    except UnicodeDecodeError as exc:
                        pytest.fail(
                            f"{dxf_name} in ZIP contains non-UTF-8 bytes: {exc}"
                        )
                    text = dxf_bytes.decode("utf-8", errors="replace")
                    has_moji, matched = _has_mojibake(text)
                    assert not has_moji, (
                        f"Mojibake in {dxf_name}:\n"
                        + "\n".join(matched)
                        + f"\n\nSample:\n{text[:2000]}"
                    )
        else:
            # Legacy single-floor DXF
            try:
                content.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                pytest.fail(
                    f"FLR-PLAN-DXF contains non-UTF-8 bytes: {exc}"
                )

            # Also check for mojibake in the decoded text
            text = content.decode("utf-8", errors="replace")
            has_moji, matched = _has_mojibake(text)

            assert not has_moji, (
                "Mojibake detected in FLR-PLAN-DXF:\n"
                + "\n".join(matched)
                + f"\n\nSample:\n{text[:2000]}"
            )
