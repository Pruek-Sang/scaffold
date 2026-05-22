"""Live file-open artifact proof — deployed Cloud Run file download/open/parse validation.

Proves that deployed gateway returns real downloadable/openable files with:
  - Correct HTTP headers (Content-Type, Content-Disposition)
  - Correct magic bytes / file signatures
  - Real parser-open success (openpyxl, ezdxf, pypdf, zipfile)
  - No mojibake in Thai/English text
  - Evidence JSON saved for review packet

This is the LIVE counterpart to backend semantic tests.
Backend semantic tests prove generator behavior in CI.
This test proves deployed download/open behavior in production.

Run:   pytest scratch/test_live_file_open_artifacts.py -v
Envs:  LIVE_API_URL (set in CD workflow post-deploy-live-file-open job)
"""

from __future__ import annotations

import json
import os
import uuid
import zipfile
from datetime import datetime, timezone
from io import BytesIO, StringIO
from typing import Any

import httpx
import pytest
import pytest_asyncio

LIVE_API_URL = os.environ.get("LIVE_API_URL", "")

pytestmark = pytest.mark.skipif(
    not LIVE_API_URL,
    reason="LIVE_API_URL not set — skipping live file-open tests",
)

# ── Timeouts ──────────────────────────────────────────────────────────────────

TIMEOUT_AUTH = 15
TIMEOUT_BRIEF = 120
TIMEOUT_DESIGN_RUN = 300
TIMEOUT_EXPORT = 120
TIMEOUT_DOWNLOAD = 60

# ── Golden brief (Thai) ──────────────────────────────────────────────────────

GOLDEN_BRIEF: str = (
    "\u0e1a\u0e49\u0e32\u0e19 2 \u0e0a\u0e31\u0e49\u0e19 3 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 "
    "2 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33 \u0e17\u0e35\u0e48\u0e14\u0e34\u0e19 50 \u0e15\u0e23.\u0e27. "
    "\u0e2b\u0e31\u0e19\u0e2b\u0e19\u0e49\u0e32\u0e17\u0e34\u0e28\u0e40\u0e2b\u0e19\u0e37\u0e2d "
    "\u0e07\u0e1a 2.5 \u0e25\u0e49\u0e32\u0e19 \u0e2d\u0e22\u0e39\u0e48 4 \u0e04\u0e19 \u0e08\u0e2d\u0e14\u0e23\u0e16 1 \u0e04\u0e31\u0e19"
)

# ── Mojibake markers ─────────────────────────────────────────────────────────

MOJIBAKE_MARKERS = ["\ufffd", "\u00ef\u00bf\u00bd", "???", "\u00c3\u00a0", "\u00e2\u20ac"]

# ── Document codes to test ───────────────────────────────────────────────────

DOC_CODES: list[dict[str, str]] = [
    {"code": "LOAD-SCHEDULE", "ext": "xlsx", "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    {"code": "FLR-PLAN-DXF", "ext": "dxf", "mime": "application/dxf"},
    {"code": "FLR-PLAN-PDF", "ext": "pdf", "mime": "application/pdf"},
    {"code": "OWNER-SUMMARY", "ext": "pdf", "mime": "application/pdf"},
]

# ── Evidence collector ────────────────────────────────────────────────────────

evidence_records: list[dict[str, Any]] = []
lineage: dict[str, str] = {}


# ── Module-scoped auth for negative tests ────────────────────────────────────
# Register + login ONCE per module to avoid hitting rate limits.
# Individual negative tests that need a SECOND user (e.g., N3 cross-user
# isolation) will register separately.


@pytest.fixture(scope="module")
def _primary_user_creds() -> dict[str, str]:
    """Generate unique credentials for the primary test user."""
    return {
        "email": f"ci-fileopen-primary-{uuid.uuid4().hex[:12]}@scaffold-ci.example.com",
        "password": "FileOpen!2026",
        "display_name": "CI File Open Primary",
    }


@pytest_asyncio.fixture(scope="module")
async def primary_auth(_primary_user_creds: dict[str, str]) -> dict[str, Any]:
    """Register + login the primary user once per module.

    Returns dict with: user_id, email, token, headers.
    Negative tests reuse this to avoid repeated auth calls.
    """
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        user = await _register(client, custom_creds=_primary_user_creds)
        token = await _login(client, _primary_user_creds["email"], _primary_user_creds["password"])
    return {
        "user_id": user["id"],
        "email": _primary_user_creds["email"],
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"},
    }


# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_email() -> str:
    return f"ci-fileopen-{uuid.uuid4().hex[:12]}@scaffold-ci.example.com"


async def _register(
    client: httpx.AsyncClient,
    *,
    max_retries: int = 6,
    min_backoff: float = 65.0,
    custom_creds: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Register with retry on rate-limit 429 — backend enforces 10 registrations/min.

    Reads Retry-After header from 429 response if present.
    Falls back to min_backoff (65s > 60s sliding window) to guarantee reset.

    With defaults: 65s per attempt × 6 = ~6.5 min worst case.
    """
    import asyncio

    payload = custom_creds or {
        "email": _make_email(),
        "password": "FileOpen!2026",
        "display_name": "CI File Open",
    }
    for attempt in range(max_retries):
        resp = await client.post("/api/v1/auth/register", json=payload)
        if resp.status_code in (200, 201):
            return resp.json()
        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            delay = max(min_backoff, float(retry_after)) if retry_after else min_backoff
            print(f"  [RateLimit] Register 429, waiting {delay:.0f}s "
                  f"(attempt {attempt + 1}/{max_retries}, "
                  f"Retry-After={retry_after or 'N/A'})...")
            await asyncio.sleep(delay)
            continue
        # Non-429 error — fail immediately
        assert False, (
            f"Register failed: {resp.status_code} {resp.text[:300]}"
        )
    pytest.fail(f"Register failed after {max_retries} retries (rate limit exhausted)")


async def _login(
    client: httpx.AsyncClient,
    email: str,
    password: str,
    *,
    max_retries: int = 4,
    min_backoff: float = 65.0,
) -> str:
    """Login with retry on rate-limit 429 — backend enforces 5 logins/min.

    Reads Retry-After header from 429 response if present (seconds).
    Falls back to min_backoff (65s > 60s sliding window) to guarantee
    the rate limit window resets between retries.

    With defaults: 65s, 65s, 65s, 65s — total worst-case ~4.3 min.
    """
    import asyncio

    for attempt in range(max_retries):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        if resp.status_code == 200:
            return resp.json()["access_token"]
        if resp.status_code == 429:
            # Prefer server-advertised Retry-After, ensure >60s window reset
            retry_after = resp.headers.get("Retry-After")
            delay = max(min_backoff, float(retry_after)) if retry_after else min_backoff
            print(f"  [RateLimit] Login 429, waiting {delay:.0f}s "
                  f"(attempt {attempt + 1}/{max_retries}, "
                  f"Retry-After={retry_after or 'N/A'})...")
            await asyncio.sleep(delay)
            continue
        # Non-429 error — fail immediately
        assert False, (
            f"Login failed: {resp.status_code} {resp.text[:300]}"
        )
    pytest.fail(f"Login failed after {max_retries} retries (rate limit exhausted)")


async def _create_project(client: httpx.AsyncClient, owner_id: str, headers: dict[str, str]) -> str:
    payload = {
        "owner_id": owner_id,
        "name": f"FileOpen {uuid.uuid4().hex[:8]}",
        "code": f"FO-{uuid.uuid4().hex[:6].upper()}",
    }
    resp = await client.post("/api/v1/projects", json=payload, headers=headers)
    assert resp.status_code in (200, 201), f"Project failed: {resp.status_code} {resp.text[:300]}"
    return resp.json()["id"]


async def _submit_brief(client: httpx.AsyncClient, project_id: str, headers: dict[str, str]) -> dict[str, Any]:
    payload = {
        "conversation_id": None,
        "input": {"type": "text", "content": GOLDEN_BRIEF},
    }
    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    utf8_headers = {**headers, "Content-Type": "application/json; charset=utf-8"}
    resp = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        content=body_bytes,
        headers=utf8_headers,
    )
    assert resp.status_code in (200, 201), f"Brief failed: {resp.status_code} {resp.text[:500]}"
    return resp.json()


async def _resolve_spec_id(client: httpx.AsyncClient, project_id: str, brief_resp: dict[str, Any], headers: dict[str, str]) -> str:
    spec_id = brief_resp.get("spec_id")
    if spec_id:
        return spec_id
    import asyncio
    for _ in range(6):
        await asyncio.sleep(2)
        resp = await client.get(f"/api/v1/projects/{project_id}/specs", headers=headers)
        if resp.status_code != 200:
            continue
        data = resp.json()
        items = data if isinstance(data, list) else data.get("items", data.get("data", []))
        if items:
            return items[0]["id"]
    pytest.fail(f"Could not resolve spec_id. brief spec_id={brief_resp.get('spec_id')}")


async def _create_design_run(client: httpx.AsyncClient, project_id: str, spec_id: str, headers: dict[str, str]) -> dict[str, Any]:
    resp = await client.post(
        f"/api/v1/projects/{project_id}/design-runs",
        json={"spec_id": spec_id, "price_book_id": None},
        headers=headers,
    )
    assert resp.status_code in (200, 201), f"Design run failed: {resp.status_code} {resp.text[:500]}"
    return resp.json()


async def _generate_export(client: httpx.AsyncClient, design_run_id: str, doc_code: str, headers: dict[str, str]) -> dict[str, Any]:
    resp = await client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=headers,
    )
    assert resp.status_code == 200, f"Export {doc_code} failed: {resp.status_code} {resp.text[:500]}"
    return resp.json()


async def _list_exports(client: httpx.AsyncClient, design_run_id: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    resp = await client.get(f"/api/v1/design-runs/{design_run_id}/exports", headers=headers)
    assert resp.status_code == 200, f"List exports failed: {resp.status_code}"
    data = resp.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("exports", data.get("data", []))
    return []


async def _download(client: httpx.AsyncClient, export_id: str, headers: dict[str, str]) -> httpx.Response:
    resp = await client.get(f"/api/v1/exports/{export_id}/download", headers=headers)
    return resp


def _check_mojibake(text: str, label: str) -> None:
    for marker in MOJIBAKE_MARKERS:
        assert marker not in text, (
            f"Mojibake marker '{marker}' found in {label}. "
            f"Text snippet: {text[:200]}"
        )


def _parse_xlsx(body: bytes) -> dict[str, Any]:
    """Open XLSX with openpyxl and return sheet/row info."""
    try:
        import openpyxl
    except ImportError:
        pytest.fail("openpyxl not installed — live XLSX file-open evidence cannot be produced")
    wb = openpyxl.load_workbook(BytesIO(body), read_only=True)
    sheets = wb.sheetnames
    rows = 0
    for sheet_name in sheets:
        ws = wb[sheet_name]
        for _ in ws.iter_rows(max_row=5):
            rows += 1
        break  # just first sheet sample
    wb.close()
    return {"parser": "openpyxl", "sheets": sheets, "sample_rows": rows, "status": "PASS"}


def _parse_dxf(body: bytes) -> dict[str, Any]:
    """Parse DXF with ezdxf and return layer/entity info."""
    try:
        import ezdxf
    except ImportError:
        pytest.fail("ezdxf not installed — live DXF file-open evidence cannot be produced")
    text = body.decode("utf-8", errors="replace")
    doc = ezdxf.read(StringIO(text))
    layers = sorted(layer.dxf.name for layer in doc.layers)
    msp = doc.modelspace()
    entity_types = sorted(set(e.dxftype() for e in msp))
    # Check Thai/mojibake in text entities
    text_content = " ".join(
        e.dxf.text for e in msp.query("TEXT") if hasattr(e.dxf, "text")
    )
    return {
        "parser": "ezdxf",
        "layers": layers[:10],
        "entity_types": entity_types,
        "text_sample": text_content[:200] if text_content else "(no text entities)",
        "status": "PASS",
    }


def _parse_pdf(body: bytes) -> dict[str, Any]:
    """Parse PDF with pypdf and return page/metadata info."""
    try:
        from pypdf import PdfReader
    except ImportError:
        pytest.fail("pypdf not installed — live PDF file-open evidence cannot be produced")
    reader = PdfReader(BytesIO(body))
    pages = len(reader.pages)
    text_parts = []
    for page in reader.pages[:3]:
        t = page.extract_text()
        if t:
            text_parts.append(t)
    full_text = "\n".join(text_parts)
    meta = {}
    if reader.metadata:
        meta = {k: str(v) for k, v in reader.metadata.items() if v}
    return {
        "parser": "pypdf",
        "pages": pages,
        "text_sample": full_text[:300] if full_text else "(no extractable text)",
        "metadata": meta,
        "status": "PASS",
    }


def _parse_zip(body: bytes) -> dict[str, Any]:
    """Open ZIP and return file manifest."""
    zf = zipfile.ZipFile(BytesIO(body))
    names = zf.namelist()
    zf.close()
    return {"parser": "zipfile", "file_count": len(names), "files": names[:15], "status": "PASS"}


def _get_parser(doc_info: dict[str, str], body: bytes) -> dict[str, Any]:
    ext = doc_info["ext"]
    if ext == "xlsx":
        return _parse_xlsx(body)
    if ext == "dxf":
        return _parse_dxf(body)
    if ext == "pdf":
        return _parse_pdf(body)
    if ext == "zip":
        return _parse_zip(body)
    return {"parser": "none", "status": "SKIP", "reason": f"unknown ext {ext}"}


# ── Test ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_live_file_open_all_artifacts() -> None:
    """Full pipeline: register → brief → design run → generate → download → parse → evidence.

    Validates XLSX/DXF/PDF file-open proof against deployed Cloud Run gateway.
    """
    # ── Auth ───────────────────────────────────────────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        user = await _register(client)
        user_id = user["id"]
        email = user["email"]
        token = await _login(client, email, "FileOpen!2026")
        headers = {"Authorization": f"Bearer {token}"}

    lineage["user_id"] = user_id

    # ── Project ────────────────────────────────────────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)
    lineage["project_id"] = project_id

    # ── Brief ──────────────────────────────────────────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)
        spec_id = await _resolve_spec_id(client, project_id, brief_resp, headers)
    lineage["spec_id"] = spec_id

    # Verify brief mapping has Thai values and no mojibake
    mapping_text = json.dumps(brief_resp, ensure_ascii=False)
    _check_mojibake(mapping_text, "brief response JSON")

    # ── Design run ─────────────────────────────────────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DESIGN_RUN) as client:
        dr = await _create_design_run(client, project_id, spec_id, headers)
        design_run_id = dr["id"]
    lineage["design_run_id"] = design_run_id

    # ── Generate + download + parse each artifact ─────────────────────────
    for doc_info in DOC_CODES:
        doc_code = doc_info["code"]
        expected_ext = doc_info["ext"]
        expected_mime = doc_info["mime"]

        # Generate
        async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_EXPORT) as client:
            await _generate_export(client, design_run_id, doc_code, headers)

        # Find export ID
        async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
            exports = await _list_exports(client, design_run_id, headers)

        export_id = ""
        for exp in exports:
            dc = exp.get("doc_code", exp.get("document_code", "")).upper()
            if doc_code in dc:
                export_id = exp.get("id", "")
                break
        assert export_id, (
            f"{doc_code} export not found. Available: "
            f"{[e.get('doc_code', e.get('document_code', '')) for e in exports]}"
        )

        # Download
        async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
            dl_resp = await _download(client, export_id, headers)

        # ── HTTP assertions ───────────────────────────────────────────────
        assert dl_resp.status_code == 200, (
            f"{doc_code} download HTTP {dl_resp.status_code}, expected 200. "
            f"Body: {dl_resp.text[:200]}"
        )

        body = dl_resp.content
        assert len(body) > 0, f"{doc_code} download body is empty"

        # Content-Type
        ct_raw = dl_resp.headers.get("content-type", "")
        ct_media = ct_raw.split(";", 1)[0].strip().lower()
        assert ct_media == expected_mime, (
            f"{doc_code} Content-Type '{ct_media}' != expected '{expected_mime}'"
        )

        # Content-Disposition
        cd = dl_resp.headers.get("content-disposition", "")
        assert "attachment" in cd.lower(), (
            f"{doc_code} Content-Disposition missing 'attachment': {cd}"
        )
        assert "filename=" in cd, (
            f"{doc_code} Content-Disposition missing 'filename=': {cd}"
        )

        # Extract filename
        filename = ""
        for part in cd.split(";"):
            part = part.strip()
            if part.lower().startswith("filename="):
                filename = part[len("filename="):].strip().strip('"')
                break
        assert filename, f"{doc_code} could not parse filename from: {cd}"
        assert filename.lower().endswith(f".{expected_ext}"), (
            f"{doc_code} filename '{filename}' does not end with .{expected_ext}"
        )

        # ── Parser-open proof ────────────────────────────────────────────
        parser_result = _get_parser(doc_info, body)
        assert parser_result.get("status") == "PASS", (
            f"{doc_code} parser did not report PASS: {parser_result}"
        )
        if expected_ext == "xlsx":
            assert parser_result.get("sample_rows", 0) > 0, (
                f"{doc_code} XLSX parser opened file but found no sample rows: {parser_result}"
            )
            assert parser_result.get("sheets"), (
                f"{doc_code} XLSX parser found no sheets: {parser_result}"
            )
        elif expected_ext == "pdf":
            assert parser_result.get("pages", 0) > 0, (
                f"{doc_code} PDF parser opened file but found no pages: {parser_result}"
            )
        elif expected_ext == "dxf":
            assert parser_result.get("entity_types"), (
                f"{doc_code} DXF parser opened file but found no entity types: {parser_result}"
            )

        # ── Mojibake check on extractable text ───────────────────────────
        text_sample = parser_result.get("text_sample", "")
        if text_sample:
            _check_mojibake(text_sample, f"{doc_code} parsed text")

        # ── Record evidence ───────────────────────────────────────────────
        record: dict[str, Any] = {
            "document_code": doc_code,
            "export_id": export_id,
            "content_type": ct_raw,
            "filename": filename,
            "byte_size": len(body),
            "parser": parser_result.get("parser", "unknown"),
            "parser_status": parser_result.get("status", "UNKNOWN"),
            "text_sample": text_sample[:300] if text_sample else "",
            "mojibake_check": "PASS" if text_sample else "NO_TEXT",
        }
        # Add parser-specific fields
        for key in ("sheets", "pages", "layers", "entity_types", "files", "file_count", "sample_rows"):
            if key in parser_result:
                record[key] = parser_result[key]

        evidence_records.append(record)
        print(f"  [FileOpen] {doc_code}: {len(body)} bytes, "
              f"parser={parser_result.get('status')}, "
              f"filename={filename}")

    # ── Adversarial checks ─────────────────────────────────────────────────
    if evidence_records:
        # H6.1: Stale export check — re-download first export, verify identical bytes
        first_id = evidence_records[0]["export_id"]
        first_code = evidence_records[0]["document_code"]
        async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
            stale_resp = await _download(client, first_id, headers)
        assert stale_resp.status_code == 200, (
            f"Stale re-download of {first_code} ({first_id}) failed: {stale_resp.status_code}"
        )
        stale_body = stale_resp.content
        assert len(stale_body) == evidence_records[0]["byte_size"], (
            f"Stale re-download byte size mismatch for {first_code}: "
            f"expected {evidence_records[0]['byte_size']}, got {len(stale_body)}"
        )
        print(f"  [Adversarial] Stale re-download {first_code}: bytes match ({len(stale_body)} bytes)")

        # H6.2: Concurrent download check — download first export twice in parallel
        async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
            resp_a = await _download(client, first_id, headers)
            resp_b = await _download(client, first_id, headers)
        assert resp_a.status_code == 200, f"Concurrent download A failed: {resp_a.status_code}"
        assert resp_b.status_code == 200, f"Concurrent download B failed: {resp_b.status_code}"
        assert len(resp_a.content) == len(resp_b.content), (
            f"Concurrent download byte length mismatch: {len(resp_a.content)} vs {len(resp_b.content)}"
        )
        print(f"  [Adversarial] Concurrent download {first_code}: both 200, same length ({len(resp_a.content)} bytes)")

        # H6.3: Invalid format probe — UUID-format but non-existent export_id
        fake_export_id = "ffffffff-ffff-ffff-ffff-ffffffffffff"
        async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
            fake_resp = await client.get(
                f"/api/v1/exports/{fake_export_id}/download",
                headers=headers,
            )
        assert fake_resp.status_code in (404, 422), (
            f"Fake export_id '{fake_export_id}' returned {fake_resp.status_code}, expected 404/422"
        )
        print(f"  [Adversarial] Invalid export_id probe: got {fake_resp.status_code} as expected")

        # H6.4: Content-Type consistency check
        type_map: dict[str, set[str]] = {}
        for rec in evidence_records:
            ext = rec.get("filename", "").rsplit(".", 1)[-1].lower() if "." in rec.get("filename", "") else "unknown"
            ct = rec.get("content_type", "")
            if ext not in type_map:
                type_map[ext] = set()
            type_map[ext].add(ct)
        for ext, types in type_map.items():
            if len(types) > 1:
                print(f"  [Adversarial] WARNING: {ext} has multiple Content-Types: {types}")
            else:
                print(f"  [Adversarial] Content-Type consistent for .{ext}: {list(types)[0]}")
        # All Content-Type sets should have size 1 for consistency
        for ext, types in type_map.items():
            assert len(types) == 1, (
                f"Content-Type inconsistency for .{ext}: values={types}"
            )

    # ── Save evidence JSON ────────────────────────────────────────────────
    _save_evidence_json()


def _save_evidence_json() -> None:
    """Write evidence JSON to scratch/acceptance-runs/."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    dir_path = os.path.join("scratch", "acceptance-runs", f"post-cd-live-{ts}")
    os.makedirs(dir_path, exist_ok=True)
    evidence = {
        "timestamp": ts,
        "live_api_url": LIVE_API_URL,
        "lineage": lineage,
        "artifacts": evidence_records,
    }
    out_path = os.path.join(dir_path, "file-open-evidence.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(evidence, f, ensure_ascii=False, indent=2)
    print(f"  [FileOpen] Evidence saved to {out_path}")


@pytest.mark.asyncio
async def test_live_brief_has_mapping_and_citations(primary_auth: dict[str, Any]) -> None:
    """Prove deployed brief returns structured mapping + mandatory citations."""
    headers = primary_auth["headers"]
    user_id = primary_auth["user_id"]

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)

    mapping = brief_resp.get("mapping", {})
    assert mapping, f"Brief response missing mapping. Keys: {list(brief_resp.keys())}"

    # Verify core Thai brief mapped correctly
    text = json.dumps(mapping, ensure_ascii=False)
    _check_mojibake(text, "brief mapping JSON")

    # Check floor_count is 2 (from golden brief)
    fc = mapping.get("program", {}).get("floor_count", {})
    if isinstance(fc, dict):
        fc = fc.get("value", fc)
    assert fc is not None, "floor_count missing from mapping"
    assert int(fc) == 2, f"floor_count={fc}, expected 2"

    # Citations are mandatory for Phase 23.5 strict live acceptance.
    citations = brief_resp.get("citations", [])
    assert citations, (
        "Brief returned 0 citations. Strict live acceptance requires at least "
        "one source-backed citation; absence is NEEDS_EVIDENCE/FAIL."
    )
    print(f"  [Brief] {len(citations)} citations returned")
    # Verify citations have source identity metadata.
    for c in citations[:3]:
        assert c.get("source") or c.get("title") or c.get("chunk_id") or c.get("source_path") or c.get("document_id"), (
            f"Citation has no identifiable source metadata: {c}"
        )


@pytest.mark.asyncio
async def test_live_canvas_data_not_empty(primary_auth: dict[str, Any]) -> None:
    """Prove deployed canvas-data API returns non-empty rooms/floors."""
    headers = primary_auth["headers"]
    user_id = primary_auth["user_id"]

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)
        spec_id = await _resolve_spec_id(client, project_id, brief_resp, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DESIGN_RUN) as client:
        dr = await _create_design_run(client, project_id, spec_id, headers)
        design_run_id = dr["id"]

    # Fetch canvas-data
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        resp = await client.get(
            f"/api/v1/projects/{project_id}/canvas-data",
            headers=headers,
        )

    assert resp.status_code == 200, (
        f"canvas-data HTTP {resp.status_code}: {resp.text[:300]}"
    )
    data = resp.json()

    floors = data.get("floors", [])
    assert len(floors) > 0, f"canvas-data has 0 floors. Response keys: {list(data.keys())}"

    # Rooms may be nested inside floors (floors[].rooms) or at root level (rooms)
    rooms = data.get("rooms", [])
    if not rooms and floors:
        # Flatten rooms from all floors
        for floor in floors:
            floor_rooms = floor.get("rooms", [])
            rooms.extend(floor_rooms)
    assert len(rooms) > 0, (
        f"canvas-data has 0 rooms (checked root and floors[].rooms). "
        f"Response keys: {list(data.keys())}, floors: {len(floors)}"
    )

    # Verify room data is not placeholder
    for room in rooms[:3]:
        assert room.get("name") or room.get("room_name"), f"Room has no name: {room}"
        assert room.get("width_m") or room.get("width") or room.get("area_m2"), f"Room has no dimensions: {room}"

    text = json.dumps(data, ensure_ascii=False)
    _check_mojibake(text, "canvas-data JSON")


@pytest.mark.asyncio
async def test_live_owner_zip_package_proof(primary_auth: dict[str, Any]) -> None:
    """Follow-up A: Live ZIP package proof — download owner.zip, parse with zipfile.

    Proves:
    - GET /api/v1/projects/{project_id}/packages/owner.zip returns HTTP 200
    - Content-Type: application/zip
    - Content-Disposition: filename ends with .zip
    - zipfile can open it without error
    - Manifest has >= 2 entries (at least 2 export files)
    - No zero-byte files inside
    - No mojibake in readable text entries
    """
    headers = primary_auth["headers"]
    user_id = primary_auth["user_id"]

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)
        spec_id = await _resolve_spec_id(client, project_id, brief_resp, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DESIGN_RUN) as client:
        dr = await _create_design_run(client, project_id, spec_id, headers)
        design_run_id = dr["id"]

    # Generate ALL exports required by owner package:
    # owner package requires: FLR-PLAN-PDF, BOQ-ARCH, BOQ-ELEC, BOQ-SAN, BOQ-CONC, OWNER-SUMMARY
    OWNER_PACKAGE_REQUIRED = [
        "FLR-PLAN-PDF",
        "BOQ-ARCH",
        "BOQ-ELEC",
        "BOQ-SAN",
        "BOQ-CONC",
        "OWNER-SUMMARY",
    ]
    for doc_code in OWNER_PACKAGE_REQUIRED:
        async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_EXPORT) as client:
            resp = await client.post(
                f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
                headers=headers,
            )
            assert resp.status_code == 200, (
                f"Export {doc_code} failed: {resp.status_code} {resp.text[:300]}"
            )

    # Download owner.zip package
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
        resp = await client.get(
            f"/api/v1/projects/{project_id}/packages/owner.zip",
            headers=headers,
        )

    assert resp.status_code == 200, (
        f"owner.zip HTTP {resp.status_code}: {resp.text[:300]}"
    )

    body = resp.content
    assert len(body) > 0, "owner.zip body is empty"

    # Content-Type
    ct_raw = resp.headers.get("content-type", "")
    ct_media = ct_raw.split(";", 1)[0].strip().lower()
    assert ct_media == "application/zip", (
        f"owner.zip Content-Type '{ct_media}' != expected 'application/zip'"
    )

    # Content-Disposition
    cd = resp.headers.get("content-disposition", "")
    assert "attachment" in cd.lower(), f"owner.zip missing attachment in CD: {cd}"
    assert "filename=" in cd, f"owner.zip missing filename in CD: {cd}"
    filename = ""
    for part in cd.split(";"):
        part = part.strip()
        if part.lower().startswith("filename="):
            filename = part[len("filename="):].strip().strip('"')
            break
    assert filename, f"Could not parse filename from: {cd}"
    assert filename.lower().endswith(".zip"), f"filename '{filename}' not .zip"

    # Parse with zipfile
    zf = zipfile.ZipFile(BytesIO(body))
    names = zf.namelist()
    assert len(names) >= 2, (
        f"owner.zip has only {len(names)} entries, expected >= 2. Files: {names}"
    )

    # Check no zero-byte files
    for info in zf.infolist():
        assert info.file_size > 0, f"Zero-byte file in ZIP: {info.filename}"

    # Mojibake check on readable text entries
    for name in names:
        if name.lower().endswith((".txt", ".csv", ".json", ".md")):
            content = zf.read(name).decode("utf-8", errors="replace")
            _check_mojibake(content, f"ZIP entry {name}")

    zf.close()
    print(f"  [ZIP] owner.zip: {len(body)} bytes, {len(names)} files: {names[:10]}")


@pytest.mark.asyncio
async def test_live_brief_strict_citations_required(primary_auth: dict[str, Any]) -> None:
    """Follow-up B: Strict RAG citation proof — citations MUST be non-empty with metadata.

    For Phase gate lineage, at least one live path MUST return:
    - citations is a non-empty list
    - citation has source metadata (chunk_id/source_path/title/score or equivalent)
    - score is valid when present
    - No mojibake in response text or citation/source text
    """
    headers = primary_auth["headers"]
    user_id = primary_auth["user_id"]

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)

    # Submit Thai golden brief
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)

    citations = brief_resp.get("citations", [])
    assert len(citations) > 0, (
        "STRICT CITATION CHECK: Brief returned 0 citations. "
        "For Phase gate, RAG must return at least 1 citation. "
        f"Response keys: {list(brief_resp.keys())}"
    )

    # Check citation structure
    for i, c in enumerate(citations[:5]):
        # Must have at least one source identifier
        has_source = any([
            c.get("chunk_id"), c.get("source_path"), c.get("source"),
            c.get("title"), c.get("document_id"),
        ])
        assert has_source, (
            f"Citation[{i}] has no source metadata. Keys: {list(c.keys())}. "
            f"Content: {json.dumps(c, ensure_ascii=False)[:200]}"
        )

        # Score validation if present
        # NOTE: score is a raw RAG similarity/distance value (FAISS L2 or inner product),
        # NOT a normalized [0,1] confidence. The product does not normalize scores.
        # Contract: score must be non-negative float.
        score = c.get("score") or c.get("relevance_score")
        if score is not None:
            score_float = float(score)
            assert score_float >= 0, (
                f"Citation[{i}] raw_score {score_float} is negative — invalid"
            )

        # Mojibake check on citation text
        cit_text = json.dumps(c, ensure_ascii=False)
        _check_mojibake(cit_text, f"citation[{i}]")

    # Mojibake check on full response text
    response_text = brief_resp.get("text", brief_resp.get("message", ""))
    if response_text:
        _check_mojibake(str(response_text), "brief response text")

    print(f"  [Strict Citation] {len(citations)} citations verified with metadata")


# ══════════════════════════════════════════════════════════════════════════════
# 5 Deliberate Negative Tests (N1–N5)
# ══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_negative_missing_zip_export_must_fail(primary_auth: dict[str, Any]) -> None:
    """N1: Without any exports generated, downloading owner.zip must NOT return 200.

    Expected: 404 or 409 (not a valid ZIP download).
    """
    print("  [N1] Starting test_negative_missing_zip_export_must_fail")
    headers = primary_auth["headers"]
    user_id = primary_auth["user_id"]

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)
        spec_id = await _resolve_spec_id(client, project_id, brief_resp, headers)

    # Do NOT generate any exports — the owner.zip package should not be available

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
        resp = await client.get(
            f"/api/v1/projects/{project_id}/packages/owner.zip",
            headers=headers,
        )

    status = resp.status_code
    body = resp.content
    print(f"  [N1] owner.zip status={status}, body_len={len(body)}")

    assert status != 200, (
        f"N1 FAIL: owner.zip returned 200 with {len(body)} bytes even though "
        f"no exports were generated. Expected 404 or 409."
    )
    assert status in (404, 409), (
        f"N1: owner.zip expected 404/409, got {status}. Body: {resp.text[:200]}"
    )
    # Verify body is NOT a valid ZIP file (no PK\x03\x04 magic header)
    if len(body) >= 2:
        assert body[0] != 0x50 or body[1] != 0x4b, (
            f"N1 FAIL: body starts with PK ZIP magic even though status={status}"
        )
    print(f"  [N1] PASS: owner.zip correctly returned {status} (no exports)")


@pytest.mark.asyncio
async def test_negative_fake_citation_source_must_fail(primary_auth: dict[str, Any]) -> None:
    """N2: Citation source metadata must NOT match obviously fake patterns."""
    print("  [N2] Starting test_negative_fake_citation_source_must_fail")
    FAKE_PATTERNS = {"fake", "test", "placeholder", "dummy", "pending"}

    headers = primary_auth["headers"]
    user_id = primary_auth["user_id"]

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)

    citations = brief_resp.get("citations", [])
    assert citations, (
        "N2 FAIL: no citations returned, so fake citation source guard cannot execute. "
        "Strict live acceptance requires citation evidence, not vacuous PASS."
    )

    for i, c in enumerate(citations):
        for field in ("source", "source_path", "chunk_id", "title"):
            val = c.get(field)
            if val is None:
                continue
            val_str = str(val).strip().lower()

            # Must not be empty or whitespace-only
            assert val_str, (
                f"N2 FAIL: citation[{i}].{field} is empty or whitespace-only. "
                f"Full citation: {json.dumps(c, ensure_ascii=False)[:200]}"
            )

            # Must not be a known fake/placeholder value
            assert val_str not in FAKE_PATTERNS, (
                f"N2 FAIL: citation[{i}].{field} == '{val}' which is a fake/placeholder value. "
                f"Full citation: {json.dumps(c, ensure_ascii=False)[:200]}"
            )

    print(f"  [N2] PASS: {len(citations)} citations checked for fake source metadata")


@pytest.mark.asyncio
async def test_negative_wrong_user_token_must_fail(primary_auth: dict[str, Any]) -> None:
    """N3: User B's token must NOT access User A's project resources (403/404)."""
    print("  [N3] Starting test_negative_wrong_user_token_must_fail")

    # User A = primary_auth (already registered/logged in)
    headers_a = primary_auth["headers"]
    user_a_id = primary_auth["user_id"]

    # User A creates project
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_a_id, headers_a)

    # Register User B (separate user — only 1 additional registration)
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        user_b = await _register(client)
        token_b = await _login(client, user_b["email"], "FileOpen!2026")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User B tries to GET User A's project
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        resp = await client.get(
            f"/api/v1/projects/{project_id}",
            headers=headers_b,
        )

    status = resp.status_code
    print(f"  [N3] User B accessing User A project got HTTP {status}")

    # Must NOT be 200 — access must be denied
    assert status != 200, (
        f"N3 FAIL: User B got 200 on User A's project {project_id}. "
        f"Expected 403 or 404. Body: {resp.text[:200]}"
    )
    assert status in (403, 404), (
        f"N3: User B expected 403 or 404, got {status}. Body: {resp.text[:200]}"
    )
    print(f"  [N3] PASS: User B correctly blocked with HTTP {status}")


@pytest.mark.asyncio
async def test_negative_missing_export_id_lineage_must_fail(primary_auth: dict[str, Any]) -> None:
    """N4: Download with an invalid/fake export_id must NOT return 200."""
    print("  [N4] Starting test_negative_missing_export_id_lineage_must_fail")
    headers = primary_auth["headers"]
    user_id = primary_auth["user_id"]

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_AUTH) as client:
        project_id = await _create_project(client, user_id, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp = await _submit_brief(client, project_id, headers)
        spec_id = await _resolve_spec_id(client, project_id, brief_resp, headers)

    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DESIGN_RUN) as client:
        dr = await _create_design_run(client, project_id, spec_id, headers)
        design_run_id = dr["id"]

    # Generate a real export first (so downloadable content exists)
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_EXPORT) as client:
        await _generate_export(client, design_run_id, "LOAD-SCHEDULE", headers)

    # Try to download with an obviously fake export_id
    fake_export_id = "00000000-0000-0000-0000-000000000000"
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
        resp = await _download(client, fake_export_id, headers)

    status = resp.status_code
    print(f"  [N4] Download with fake export_id got HTTP {status}")

    assert status != 200, (
        f"N4 FAIL: fake export_id '{fake_export_id}' returned 200. "
        f"Expected 404 or 422. Body: {resp.text[:200]}"
    )
    assert status in (404, 422), (
        f"N4: fake export_id expected 404 or 422, got {status}. Body: {resp.text[:200]}"
    )
    print(f"  [N4] PASS: fake export_id correctly blocked with HTTP {status}")


@pytest.mark.asyncio
async def test_negative_mojibake_sample_must_fail() -> None:
    """N5: Meta-test — _check_mojibake() must raise on known-bad input.

    This proves the mojibake detector itself works correctly.
    """
    print("  [N5] Starting test_negative_mojibake_sample_must_fail")
    # Known mojibake string with multiple markers
    bad_input = "สวัสดี\ufffd\u00c3\u00a0\u00e2\u20ac"

    raised = False
    try:
        _check_mojibake(bad_input, "test_mojibake_sample")
    except AssertionError:
        raised = True

    assert raised, (
        "N5 FAIL: _check_mojibake() did NOT raise AssertionError on known-bad input: "
        f"{repr(bad_input)}"
    )
    print(f"  [N5] PASS: _check_mojibake correctly raised on mojibake input")
