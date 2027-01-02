"""Real HTTP document and 3D readback for CircleCI.

Exercises the actual built 1 GiB Production Gateway over TCP HTTP against
isolated PostgreSQL 16 (Alembic + 3 reference seeds) with zero mocks:
  Register -> Login -> Create Project -> Brief -> New Run -> Generate selected documents
  -> Download and verify PDF/A, spreadsheets, 2D sheets and IFC -> Delete Project.

Collects ALL real failures across both North (50 sq.w.) and East (60 sq.w.)
houses without aborting early, emits JUnit XML + JSON evidence, and exits
non-zero if any real red check failed.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

EXPECTED_CODES: tuple[str, ...] = (
    "A-00",
    "A-11",
    "A-12",
    "A-24",
    "A2",
    "A3",
    "A4",
    "A6",
    "A7",
    "ASSUMPTION-REGISTER",
    "BIM-MODEL",
    "BOQ-ARCH",
    "BOQ-CONC",
    "BOQ-DW",
    "BOQ-ELEC",
    "BOQ-SAN",
    "C3",
    "C4",
    "E3",
    "E4",
    "FIXTURE-SCHEDULE",
    "FLR-PLAN-PDF",
    "LOAD-SCHEDULE",
    "OWNER-SUMMARY",
    "PIPE-LAYOUT",
    "PUMP-CALC",
    "REBAR-SCHEDULE",
    "SLD",
    "STR-CALC",
    "X2",
    "X3",
)

RECORD_ONLY_CODES = {"FLR-PLAN-DXF"}

# After a release the live site makes one file of each format. GitHub checks every document.
SMOKE_CODES = ("A2", "LOAD-SCHEDULE", "BIM-MODEL")

PDF_CODES = {
    "A-00",
    "A-11",
    "A-12",
    "A-24",
    "A2",
    "A6",
    "A7",
    "ASSUMPTION-REGISTER",
    "C3",
    "C4",
    "E3",
    "E4",
    "FLR-PLAN-PDF",
    "OWNER-SUMMARY",
    "PIPE-LAYOUT",
    "PUMP-CALC",
    "SLD",
    "STR-CALC",
    "X2",
    "X3",
}
# This file carries its values as JSON. Only PDF/A-3 allows such an attachment.
PDFA3_CODES = {"ASSUMPTION-REGISTER"}
XLSX_CODES = {
    "A3",
    "A4",
    "BOQ-ARCH",
    "BOQ-CONC",
    "BOQ-DW",
    "BOQ-ELEC",
    "BOQ-SAN",
    "FIXTURE-SCHEDULE",
    "LOAD-SCHEDULE",
    "REBAR-SCHEDULE",
}

SCENARIOS: tuple[tuple[str, str], ...] = (
    (
        "north_50sqw",
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north budget 2.5 million THB 4 people parking 1 car architecture "
        "electrical sanitary structural BOQ gable roof solar-ready",
    ),
    (
        "east_60sqw",
        "two floor house 3 bedrooms 2 bathrooms land 60 sq.wah width 12 m depth 20 m "
        "facing east budget 2.5 million THB 4 people parking 1 car architecture "
        "electrical sanitary structural BOQ gable roof solar-ready",
    ),
)


@dataclass
class CheckResult:
    classname: str
    name: str
    passed: bool
    duration_sec: float
    message: str = ""


class HttpClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.http_5xx: list[str] = []

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        token: str | None = None,
        timeout: int = 180,
    ) -> tuple[int, bytes, dict[str, str]]:
        url = f"{self.base_url}{path}"
        headers = {"Accept": "application/json"}
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read(), dict(resp.headers.items())
        except urllib.error.HTTPError as exc:
            body = exc.read()
            if exc.code >= 500:
                self.http_5xx.append(f"{method} {path} -> HTTP {exc.code}: {body[:200]!r}")
            return exc.code, body, dict(exc.headers.items())


def check_pdf_bytes(code: str, data: bytes, tmp_dir: Path, verapdf_bin: str | None) -> tuple[bool, str]:
    import pymupdf

    if not data.startswith(b"%PDF"):
        return False, f"{code}: invalid PDF header"
    doc = pymupdf.open(stream=data, filetype="pdf")
    page_count = doc.page_count
    if page_count < 1:
        doc.close()
        return False, f"{code}: 0 pages"
    total_chars = 0
    tofu_pages: list[int] = []
    internal_id_pages: list[int] = []
    for idx in range(page_count):
        txt = doc[idx].get_text("text")
        total_chars += len(txt.strip())
        if "\ufffd" in txt or "\u25a1" in txt:
            tofu_pages.append(idx + 1)
        if code in {"STR-CALC", "OWNER-SUMMARY", "PUMP-CALC", "X2"} and re.search(
            r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", txt, re.I,
        ):
            internal_id_pages.append(idx + 1)
    doc.close()
    if total_chars == 0:
        return False, f"{code}: extracted 0 text chars across {page_count} page(s)"
    if tofu_pages:
        return False, f"{code}: tofu/replacement glyph detected on page(s) {tofu_pages}"
    if internal_id_pages:
        return False, f"{code}: visible internal IDs on page(s) {internal_id_pages}"
    if not verapdf_bin:
        return False, f"{code}: no veraPDF evidence"
    flavour = "3b" if code in PDFA3_CODES else "2b"
    pdf_file = tmp_dir / "files" / f"{code}.pdf"
    if not pdf_file.is_file():
        pdf_file.parent.mkdir(exist_ok=True)
        pdf_file.write_bytes(data)
    proc = subprocess.run(
        [verapdf_bin, "--flavour", flavour, "--format", "mrr", str(pdf_file.resolve())],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    (tmp_dir / f"{code}.verapdf.xml").write_text(proc.stdout, encoding="utf-8")
    if proc.returncode != 0 or 'isCompliant="true"' not in proc.stdout:
        return False, f"{code}: veraPDF PDF/A-{flavour} failed (rc={proc.returncode})"
    return True, f"pages={page_count}, chars={total_chars}, pdfa=2b"


PRICE_PENDING = "รอราคา"


def _honest_pending(sheet: Any, cell: Any, values: Any) -> bool:
    """Accept the pending label from a line without any rate, or from a link to a pending cell."""
    if values[sheet.title][cell.coordinate].value != PRICE_PENDING:
        return False
    if link := re.fullmatch(r"='([^']+)'!([A-Z]+[0-9]+)", cell.value):
        return bool(values[link[1]][link[2]].value == PRICE_PENDING)
    if f'"{PRICE_PENDING}"' not in cell.value:
        return False
    item = sheet.title == "แบบ ปร.4" and type(sheet.cell(cell.row, 1).value) is int
    return not item or all(sheet.cell(cell.row, col).value is None for col in (5, 7))


def check_xlsx_bytes(code: str, data: bytes) -> tuple[bool, str]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=False)
    wb_val = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    if not wb.sheetnames:
        return False, f"{code}: workbook has 0 sheets"
    total_rows = sum(wb[name].max_row for name in wb.sheetnames)
    if total_rows < 2:
        return False, f"{code}: workbook has only {total_rows} row(s)"

    forms: tuple[str, ...] = (
        ("แบบ ปร.4", "แบบ ปร.5", "ปร.5 รวมทั้งบ้าน") if code == "BOQ-ARCH" else ("แบบ ปร.4", "แบบ ปร.5")
    )
    if code.startswith("BOQ-"):
        if wb.active.title != forms[0] or not set(forms) <= set(wb.sheetnames):
            return False, f"{code}: missing Thai estimate sheets or incorrect active sheet"
        expected = next((row[1] for row in wb_val["metadata"].values if row[0] == "boq_truth_independent_total_thb"), None)
        for name, col in zip(forms[:2], (8, 4), strict=True):
            totals = [row[col] for row in wb_val[name].values if row[1] == "รวมค่างานต้นทุนทั้งสิ้น (Total Direct Cost)"]
            # A workbook without one known price has no total yet, and must not print zero baht.
            if expected is None or totals != [PRICE_PENDING if expected == 0 else expected]:
                return False, f"{code}: {name} direct cost differs from frozen line totals"
    elif code in {"A3", "A4", "FIXTURE-SCHEDULE", "REBAR-SCHEDULE"}:
        forms = (wb.active.title,)
    else:
        forms = ()
    for name in forms:
        if wb[name].sheet_state != "visible":
            return False, f"{code}: {name} must be visible"
        for row in wb[name].iter_rows():
            for cell in row:
                if (cell.data_type == "f" and not isinstance(wb_val[name][cell.coordinate].value, (int, float))
                        and not (code.startswith("BOQ-") and _honest_pending(wb[name], cell, wb_val))):
                    return False, f"{code}: {name}!{cell.coordinate} is missing a numeric formula cache"
                if isinstance(cell.value, str) and re.search(
                    r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", cell.value, re.I,
                ):
                    return False, f"{code}: internal ID visible in {name}!{cell.coordinate}"

    if code == "BOQ-ELEC":
        section_headers: list[str] = []
        for ws in wb_val.worksheets:
            for row in ws.iter_rows(values_only=True):
                first = str(row[0] or "").strip() if row else ""
                if first.startswith("---") and first.endswith("---"):
                    section_headers.append(first)
        dups = [h for h in set(section_headers) if section_headers.count(h) > 1]
        if dups:
            return False, f"BOQ-ELEC duplicate section headers: {dups}"
    return True, f"sheets={len(wb.sheetnames)}, rows={total_rows}"


def verify_market_boq_total(files: dict[str, bytes]) -> str:
    """Read the issued five workbooks and owner's PDF at exact currency precision."""
    from decimal import Decimal

    import openpyxl
    import pymupdf

    total = Decimal(0)
    unpriced_count = 0
    raw_unpriced_count = 0
    scope_pending_count: int | None = None
    for code in ("BOQ-ARCH", "BOQ-CONC", "BOQ-DW", "BOQ-ELEC", "BOQ-SAN"):
        book = openpyxl.load_workbook(io.BytesIO(files[code]), data_only=True, read_only=True)
        try:
            direct, = (
                row[1] for row in book["metadata"].values if row[0] == "boq_truth_independent_total_thb"
            )
            total += Decimal(str(direct))
            raw_unpriced_count += sum(
                type(row[0]) is int and row[8] == "UNPRICED" for row in book[code].values
            )
            if "แบบ ปร.4" in book.sheetnames:
                unpriced_count += sum(
                    type(row[0]) is int and row[4] is None and row[6] is None
                    for row in book["แบบ ปร.4"].values
                )
            else:
                unpriced_count += sum(
                    type(row[0]) is int and row[8] == "UNPRICED" for row in book[code].values
                )
            if code == "BOQ-ARCH":
                house_total, = (
                    row[4] for row in book["ปร.5 รวมทั้งบ้าน"].values if row[1] == "รวมค่างานต้นทุนทั้งสิ้น (Total Direct Cost)"
                )
                if "ขอบเขตงาน" in book.sheetnames:
                    scope_pending_count = sum(
                        1 for row in book["ขอบเขตงาน"].values if row and len(row) > 1 and row[1] == "รอราคา"
                    )
        finally:
            book.close()
    if unpriced_count < raw_unpriced_count:
        raise ValueError(
            f"แบบ ปร.4 unpriced count ({unpriced_count}) is less than hidden BOQ sheet UNPRICED rows ({raw_unpriced_count})"
        )
    if scope_pending_count is not None and scope_pending_count != unpriced_count:
        raise ValueError(
            f"BOQ-ARCH ขอบเขตงาน pending count ({scope_pending_count}) differs from แบบ ปร.4 unpriced rows ({unpriced_count})"
        )
    with pymupdf.open(stream=files["OWNER-SUMMARY"], filetype="pdf") as pdf:
        printed = " ".join(" ".join(page.get_text().split()) for page in pdf)
    priced_label = "Priced BOQ Subtotal"
    grand_label = "Grand Total"
    expected_label, other_label = (priced_label, grand_label) if unpriced_count else (grand_label, priced_label)
    if expected_label not in printed or other_label in printed:
        raise ValueError(f"Owner Summary must declare {expected_label} for {unpriced_count} unpriced BOQ rows")
    if unpriced_count:
        disclosures = re.findall(r"ยอดนี้ยังไม่รวม\s+(\d+)\s+รายการที่รอราคา", printed)
        if disclosures != [str(unpriced_count)]:
            raise ValueError(
                f"Owner Summary excludes {disclosures or 'no declared'} unpriced rows; workbooks show {unpriced_count}"
            )
    amounts = [
        Decimal(amount.replace(",", "")) for amount in re.findall(
            rf"{re.escape(expected_label)}\s+([0-9,]+\.\d{{2}})(?![\d.])", printed,
        )
    ]
    if (len(amounts) != printed.count(expected_label) or any(amount != total for amount in amounts)
            or Decimal(str(house_total)) != total):
        raise ValueError(
            f"Owner Summary amounts {amounts} and whole-house workbook {house_total} "
            f"must equal the five workbook direct costs {total}"
        )
    return (
        f"5 workbooks, whole-house summary and Owner Summary agree at {total:,.2f} THB "
        f"with {unpriced_count} unpriced BOQ rows"
    )


def verify_document_pairs(files: dict[str, bytes], snapshot: dict[str, Any]) -> dict[str, str]:
    """Read independent cross-document checks from the actual batch bytes."""
    import pymupdf


    def pdf_text(code: str) -> str:
        with pymupdf.open(stream=files[code], filetype="pdf") as document:
            return "\n".join(page.get_text() for page in document)

    def check_sheets(code: str, count: int) -> int:
        with pymupdf.open(stream=files[code], filetype="pdf") as pages:
            if not count or len(pages) != count:
                raise ValueError(f"{code} expected {count} sheets, found {len(pages)}")
            for page in pages:
                if not page.get_drawings() or not re.search(r"SCALE\s+1:\d+", page.get_text(), re.I):
                    raise ValueError(f"{code} page {page.number + 1} lacks drawing or scale")
                if code == "A2":
                    # Each line view links to its material sheet four pages later and vice versa.
                    paired = (page.number + count // 2) % count + 1
                    if f"A2({paired}/{count})" not in "".join(page.get_text().split()):
                        raise ValueError(f"A2 page {page.number + 1} lacks reference to sheet {paired}")
                if code == "E4" and not re.search(r"R-C-[^\s/]+", page.get_text()):
                    raise ValueError(f"Missing E4 receptacle labels on floor {page.number + 1}")
            return len(pages)

    floors = len(snapshot["architecture_geometry"]["floors"])
    check_sheets("FLR-PLAN-PDF", floors)
    check_sheets("A2", 8)
    check_sheets("A6", 2)
    check_sheets("E4", floors)
    c3, structural = pdf_text("C3"), pdf_text("STR-CALC")
    basis = snapshot["residential_roof_design_inputs"]
    for label, symbol, value in (
        ("Ordinary Roof Live", "Lr", basis["gravity_defaults_kn_m2"]["ordinary_roof_live"]),
        ("Reference wind pressure", "W", basis["wind_reference"]["value_kn_m2"]),
    ):
        printed = re.search(rf"{re.escape(label)}\n([\d.]+) kN/m2", structural)
        if (f"{label}\n{symbol}\n{value:.2f}\nkN/m2" not in c3
                or printed is None or round(float(printed[1]), 3) != round(float(value), 3)):
            raise ValueError(f"C3 and STR-CALC are inconsistent with the frozen {label}")

    electrical = snapshot["mep_design_basis"]["effective_rules"]["electrical"]
    system, target = electrical["grounding_system"], electrical["earth_resistance_ohm"]
    sld, x2 = pdf_text("SLD"), pdf_text("X2")
    if (f"System: {system}" not in sld or f"Target: <= {target:g} ohm" not in sld
            or not re.search(rf"{re.escape(system)} / modeled [\d.]+ ohm / design target ≤ {target:g} ohm", x2)):
        raise ValueError("SLD and X2 are inconsistent with the frozen earthing basis")
    return {
        "sections_and_elevations": "2 sections, 4 paired line and material elevations with scale and vector ink",
        "plans_and_outlets": f"{floors} levels with plans and E4 labels",
        "C3_vs_STR_CALC": "gravity and wind reference agree",
        "SLD_vs_X2": f"{system}; earth target {target:g} ohm",
    }


def _unpriced_boq_source_ids(
    content: bytes, expected_ids: set[str], *, doc_code: str, snapshot: dict[str, Any], section: str | None = None,
    v2_quantity: float | None = None,
) -> set[str]:
    from collections import Counter
    from decimal import Decimal, ROUND_HALF_UP

    from openpyxl import load_workbook

    register = {row["quantity_evidence_id"]: row for row in snapshot.get("preliminary_boq_parameter_register", [])}
    book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        payload = next(
            row[1] for row in book["metadata"].values if row[0] == "boq_truth_payload_json"
        )
        rows = json.loads(payload)
        visible = Counter((*row[1:9], row[10]) for row in book[doc_code].values if row and type(row[0]) is int)
        support_rows = None
        if section in {"footing_concrete", "column_concrete"} and v2_quantity is None:
            support_rows = Counter(tuple(row[1:9]) for row in book[doc_code].values if row[1] == section)
        price_traces: set[str] = set()
        for row in rows:
            if section is not None and row["section"] != section:
                continue
            identities = row.get("quantity_source_ids", [])
            if not identities:
                continue
            evidence_id = row["quantity_evidence_id"]
            parameter = register.get(evidence_id)
            if parameter is None or identities != parameter.get("source_ids"):
                raise ValueError(f"{evidence_id}: BOQ source IDs differ from the frozen Run")
            rate = parameter["unit_price_thb"]
            status = parameter["price_status"]
            if (rate <= 0 or row["quantity"] <= 0 or status not in {"PROVISIONAL", "VERIFIED"}
                    or parameter["unit"] != row["unit"] or rate != row["unit_price_thb"]
                    or parameter.get("section", row["section"]) != row["section"]
                    or status != row["price_source_status"]
                    or round(parameter["quantity"], 3) != round(row["quantity"], 3)):
                raise ValueError(f"{evidence_id}: BOQ quantity, unit or price differs from the frozen Run")
            amount = (Decimal(str(row["quantity"])) * Decimal(str(rate))).quantize(Decimal(".01"), ROUND_HALF_UP)
            key = (row["description"], row["discipline"], row["section"], row["quantity"],
                   row["unit"], rate, float(amount), status, row["quantity_trace"])
            if row["total_price_thb"] != float(amount) or visible[key] != 1:
                raise ValueError(f"{evidence_id}: BOQ priced line or amount is missing, duplicated or different")
            if v2_quantity is not None and (set(identities) != expected_ids or row["quantity"] != v2_quantity):
                raise ValueError(f"{evidence_id}: BOQ line differs from the Civil V2 member takeoff")
            if support_rows is not None:
                solid = parameter["solid_takeoff"]
                support_key = (section, solid["bottom_z_m"], solid["top_z_m"], solid["gross_m3"],
                               solid["deduction_m3"], row["quantity"], status, identities[0])
                if (len(identities) != 1 or support_rows[support_key] != 1 or solid["deduction_m3"] < 0
                        or solid["top_z_m"] <= solid["bottom_z_m"]
                        or abs(solid["gross_m3"] - solid["deduction_m3"] - row["quantity"]) > .000501):
                    raise ValueError(f"{evidence_id}: support volume reconciliation differs from the frozen Run")
            price_traces.update(identities)
    finally:
        book.close()
    return expected_ids - price_traces


def _login_with_retry(
    client: HttpClient,
    email: str,
    password: str,
    *,
    max_attempts: int = 4,
) -> tuple[int, bytes, dict[str, str]]:
    last: tuple[int, bytes, dict[str, str]] = (0, b"", {})
    for attempt in range(max_attempts):
        status, body, headers = client.request(
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": password},
        )
        last = (status, body, headers)
        if status == 429 and attempt < max_attempts - 1:
            retry_after = next(
                (v for k, v in headers.items() if k.lower() == "retry-after"), "65"
            )
            delay = max(5, min(90, int(float(retry_after))))
            print(f"  [RateLimit] Login 429 for {email}, retrying in {delay}s...", flush=True)
            time.sleep(delay)
            continue
        return last
    return last


def run_rbac_security_controls(
    client: HttpClient,
    project_id: str,
    owner_token: str,
    checks: list[CheckResult],
    report: dict[str, Any],
    *,
    other: tuple[str, str] | None = None,
    owner_package: bool = True,
) -> None:
    """Access checks with a second account, which is the seeded one unless another is given."""
    cls = "live27.onprod_rbac"

    def record(name: str, passed: bool, elapsed: float, message: str = "") -> None:
        checks.append(CheckResult(cls, name, passed, elapsed, message))
        if not passed:
            report["reds"].append({"check": f"{cls}::{name}", "message": message})

    # 1. Invalid token must be rejected with 401
    t0 = time.monotonic()
    rc_bad, _, _ = client.request(
        "GET", f"/api/v1/projects/{project_id}", token="invalid.jwt.token", timeout=15
    )
    record("rbac_invalid_token_401", rc_bad == 401, time.monotonic() - t0, f"HTTP {rc_bad}")

    # 2. Nonexistent project must return 404
    t0 = time.monotonic()
    rc_missing, _, _ = client.request(
        "GET",
        "/api/v1/projects/00000000-0000-4000-8000-000000000000",
        token=owner_token,
        timeout=15,
    )
    record("rbac_nonexistent_project_404", rc_missing == 404, time.monotonic() - t0, f"HTTP {rc_missing}")

    # 3. Cross-account isolation using seeded e2e-isolation account
    t0 = time.monotonic()
    iso_email, iso_password = other or (
        os.environ.get("SMOKE_ISOLATION_EMAIL", "e2e-isolation@scaffold-ci.example.com"),
        os.environ["SMOKE_ISOLATION_PASSWORD"],
    )
    rc_iso_login, body_iso, _ = _login_with_retry(client, iso_email, iso_password)
    if rc_iso_login == 200:
        iso_token = json.loads(body_iso)["access_token"]
        rc_iso_get, _, _ = client.request(
            "GET", f"/api/v1/projects/{project_id}", token=iso_token, timeout=15
        )
        record(
            "rbac_cross_account_isolation",
            rc_iso_get in (403, 404),
            time.monotonic() - t0,
            f"isolation GET HTTP {rc_iso_get}",
        )
    else:
        record(
            "rbac_cross_account_isolation",
            False,
            time.monotonic() - t0,
            f"isolation login failed HTTP {rc_iso_login}",
        )

    # 4. Owner ZIP package downloads and contains valid manifest.json
    if owner_package:
        t0 = time.monotonic()
        # Use the same bounded read timeout as individual document downloads.
        # A timeout still fails this check. Continue to test the contractor lock.
        own_ok = False
        try:
            rc_own_zip, own_zip_bytes, _ = client.request(
                "GET", f"/api/v1/projects/{project_id}/packages/owner.zip", token=owner_token, timeout=180
            )
            own_msg = f"HTTP {rc_own_zip}, bytes={len(own_zip_bytes)}"
        except (TimeoutError, urllib.error.URLError) as exc:
            rc_own_zip, own_zip_bytes = 0, b""
            own_msg = f"Owner ZIP download failed ({type(exc).__name__})"
        if rc_own_zip == 200 and len(own_zip_bytes) > 200:
            try:
                with zipfile.ZipFile(io.BytesIO(own_zip_bytes), "r") as zf:
                    names = set(zf.namelist())
                    own_ok = zf.testzip() is None and "manifest.json" in names
                    own_msg = f"entries={len(names)}, has_manifest={'manifest.json' in names}"
            except zipfile.BadZipFile as exc:
                own_msg = f"BadZipFile: {exc}"
        record("rbac_owner_zip_200", own_ok, time.monotonic() - t0, own_msg)

    # 5. Contractor ZIP package MUST be locked (HTTP 409) before engineer sign-off
    t0 = time.monotonic()
    rc_con_zip, con_zip_bytes, _ = client.request(
        "GET",
        f"/api/v1/projects/{project_id}/packages/contractor.zip",
        token=owner_token,
        timeout=30,
    )
    con_text = con_zip_bytes.decode("utf-8", errors="replace")[:240]
    con_ok = rc_con_zip == 409 and "contractor_pack_locked" in con_text
    record(
        "rbac_contractor_zip_locked_409",
        con_ok,
        time.monotonic() - t0,
        f"HTTP {rc_con_zip}: {con_text}",
    )


def _jwt_subject(token: str) -> str:
    payload_b64 = token.split(".")[1]
    padded = payload_b64 + "=" * (-len(payload_b64) % 4)
    return str(json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))["sub"])


@dataclass
class IssuedDocuments:
    by_code: dict[str, dict[str, Any]]
    a2_gaps: list[str]
    failures: list[str]
    seen_at: float | None = None
    record_only: dict[str, dict[str, Any]] = field(default_factory=dict)

    def record_only_seconds(self) -> float:
        """Time the batch spent on files outside the time limit, from its own timestamps."""
        audited = [datetime.fromisoformat(row["exported_at"]) for row in self.by_code.values()]
        total = 0.0
        for row in self.record_only.values():
            done = datetime.fromisoformat(row["exported_at"])
            earlier = [moment for moment in audited if moment <= done]
            total += (done - max(earlier)).total_seconds() if earlier else 0.0
        return total


def check_document(code: str, content: bytes, folder: Path, verapdf_bin: str | None) -> tuple[bool, str]:
    if code in PDF_CODES:
        return check_pdf_bytes(code, content, folder, verapdf_bin)
    if code in XLSX_CODES:
        return check_xlsx_bytes(code, content)
    if code == "BIM-MODEL":
        ok = (content.startswith(b"ISO-10303-21;") and b"FILE_SCHEMA(('IFC4'));" in content
              and content.rstrip().endswith(b"END-ISO-10303-21;"))
        return ok, f"IFC4 STEP format valid={ok}, SHA-256={hashlib.sha256(content).hexdigest()}"
    return False, f"unclassified doc code {code}"


def quick_document(
    client: HttpClient,
    endpoint: str,
    code: str,
    folder: Path,
    current_token: Callable[[], str],
    verapdf_bin: str | None,
    *,
    background: bool = False,
    clock: Callable[[], float] = time.monotonic,
    pause: Callable[[float], None] = time.sleep,
) -> tuple[bool, str]:
    """Make one document, find it in the list, download it and open it."""
    route = f"{endpoint}/{code}" + ("?wait=false" if background else "")
    status, body, _ = client.request("POST", route, token=current_token(), timeout=180)
    if status == 202:
        batch, limit = json.loads(body)["batch_id"], clock() + 240
        state = "processing"
        while state == "processing" and clock() < limit:
            pause(2)
            status, body, _ = client.request("GET", f"{endpoint}/batches/{batch}", token=current_token(), timeout=30)
            if status != 200:
                return False, f"{code}: batch HTTP {status}"
            state = json.loads(body)["status"]
        if state != "completed":
            return False, f"{code}: batch {state}"
    elif status != 200:
        return False, f"{code}: generate HTTP {status}"
    status, body, _ = client.request("GET", endpoint, token=current_token(), timeout=30)
    if status != 200:
        return False, f"{code}: list HTTP {status}"
    rows = [row for row in json.loads(body) if row["document_code"] == code]
    if len(rows) != 1:
        return False, f"{code}: {len(rows)} files listed"
    status, content, _ = client.request(
        "GET", f"/api/v1/exports/{rows[0]['id']}/download", token=current_token(), timeout=180)
    if status != 200 or not content:
        return False, f"{code}: download HTTP {status}, bytes={len(content)}"
    return check_document(code, content, folder, verapdf_bin)


def cad_delivery(base_url: str, items: dict[str, dict[str, Any]], token: str) -> str:
    """Download the issued CAD package. The text is public, so it never carries a response body."""
    item = items.get("FLR-PLAN-DXF")
    if item is None:
        return "FAIL: not generated"
    try:
        # A separate client keeps a CAD failure out of the 5xx gate, which decides a rollback.
        status, content, _ = HttpClient(base_url).request(
            "GET", f"/api/v1/exports/{item['id']}/download", token=token, timeout=180,
        )
        if status != 200:
            return f"FAIL: download HTTP {status}"
        with zipfile.ZipFile(io.BytesIO(content)) as package:
            drawings = [row for row in package.infolist() if row.filename.lower().endswith(".dxf") and row.file_size]
            copies = sum(row.filename.lower().endswith(".dwg") for row in package.infolist())
            if package.testzip() is not None or not drawings:
                return "FAIL: package holds no readable drawing"
    except Exception as exc:
        return f"FAIL: {type(exc).__name__}"
    return f"PASS: {len(drawings)} drawings, {copies} DWG copies, {len(content)} bytes"


def issue_documents(
    client: HttpClient,
    endpoint: str,
    current_token: Callable[[], str],
    probe: Callable[[str, str, str | None], tuple[int, bytes]],
    observe_until: float,
    *,
    clock: Callable[[], float] = time.monotonic,
    pause: Callable[[float], None] = time.sleep,
) -> IssuedDocuments:
    """Issue one batch for this Run and return only that batch's files."""
    issued = IssuedDocuments({}, [], [])

    # Only the single endpoint reports source gaps. Issue A2 first so the batch holds the latest files.
    with ThreadPoolExecutor(max_workers=3) as pool:
        token = current_token()
        single = pool.submit(client.request, "POST", f"{endpoint}/A2", token=token, timeout=180)
        while True:
            probes = [pool.submit(probe, "list_exports", endpoint, token), pool.submit(probe, "health", "/health", None)]
            for running in probes:
                running.result()
            if single.done():
                break
            pause(0.25)
    status, body, _ = single.result()
    if status != 200:
        issued.failures.append(f"A2: HTTP {status}")
    else:
        issued.a2_gaps = json.loads(body)["metadata"]["gaps"]

    status, body, _ = client.request("POST", endpoint, token=current_token(), timeout=180)
    if status != 202:
        issued.failures.append(f"batch: HTTP {status}")
        return issued
    batch_id = json.loads(body)["batch_id"]
    state: dict[str, Any] = {"status": "processing", "failed_codes": []}
    while state["status"] == "processing" and clock() < observe_until:
        pause(1)
        probe("health", "/health", None)
        status, body = probe("batch_status", f"{endpoint}/batches/{batch_id}", current_token())
        if status == 200:
            state = json.loads(body)

    # CAD is a delivered file. Its failure is reported on its own and does not decide a rollback.
    failed = [code for code in state["failed_codes"] if code not in RECORD_ONLY_CODES]
    only_record_only_failed = state["status"] == "failed" and state["failed_codes"] and not failed
    if state["status"] != "completed" and not only_record_only_failed:
        issued.failures.append(f"batch {state['status']}, failed={failed}")

    status, body = probe("list_exports", f"{endpoint}?batch_id={batch_id}", current_token())
    if status != 200:
        issued.failures.append(f"list: HTTP {status}")
        return issued
    issued.seen_at = clock()
    for item in json.loads(body):
        code = item["document_code"]
        if code in RECORD_ONLY_CODES and item.get("batch_id") == batch_id:
            issued.record_only[code] = item
            continue
        if item.get("batch_id") != batch_id or not item.get("id") or code in issued.by_code:
            issued.failures.append(f"{code}: invalid identity")
            continue
        issued.by_code[code] = item
    return issued


def run_scenario(
    client: HttpClient,
    scenario_name: str,
    brief_text: str,
    out_dir: Path,
    verapdf_bin: str | None,
    checks: list[CheckResult],
    report: dict[str, Any],
    *,
    use_seed_account: bool = False,
    run_rbac: bool = False,
    smoke: bool = False,
) -> tuple[list[CheckResult], dict[str, Any]]:
    cls = f"live27.{scenario_name}"
    scenario_dir = out_dir / scenario_name
    scenario_dir.mkdir(parents=True, exist_ok=True)

    def record(name: str, passed: bool, elapsed: float, message: str = "") -> None:
        checks.append(CheckResult(cls, name, passed, elapsed, message))
        if not passed:
            report["reds"].append({"check": f"{cls}::{name}", "message": message})

    # 1. Authenticate (seeded E2E account on Production; ephemeral register in isolated PG16)
    t0 = time.monotonic()
    if use_seed_account:
        email = os.environ.get("SMOKE_SEED_EMAIL", "e2e-live@scaffold-ci.example.com")
        password = os.environ["SMOKE_SEED_PASSWORD"]
        rc_login, body_login, _ = _login_with_retry(client, email, password)
        if rc_login != 200:
            record("auth_register_and_login", False, time.monotonic() - t0, f"seed login HTTP {rc_login}: {body_login[:240]!r}")
            return checks, report
        auth = json.loads(body_login)
        token = auth["access_token"]
        user_id = _jwt_subject(token)
    else:
        stamp = f"{int(time.time())}-{os.getpid()}-{scenario_name}"
        email = f"cb-{stamp}@scaffold-live.io"
        password = secrets.token_urlsafe(20) + "Aa!9"
        rc_reg, body_reg, _ = client.request(
            "POST",
            "/api/v1/auth/register",
            json_body={"email": email, "password": password, "display_name": f"CB Live {scenario_name}"},
        )
        if rc_reg != 201:
            record("auth_register_and_login", False, time.monotonic() - t0, f"register HTTP {rc_reg}: {body_reg[:240]!r}")
            return checks, report
        user_id = json.loads(body_reg)["id"]

        rc_login, body_login, _ = _login_with_retry(client, email, password)
        if rc_login != 200:
            record("auth_register_and_login", False, time.monotonic() - t0, f"login HTTP {rc_login}: {body_login[:240]!r}")
            return checks, report
        auth = json.loads(body_login)
        token = auth["access_token"]
    renew_at = time.monotonic() + max(1, auth["expires_in"] - 60)
    report["auth_renewals"] = 0

    def current_token() -> str:
        nonlocal token, renew_at
        if time.monotonic() < renew_at:
            return token
        status, content, _ = _login_with_retry(client, email, password)
        if status != 200:
            raise RuntimeError(f"Audit account token renewal failed with HTTP {status}")
        payload = json.loads(content)
        token = payload["access_token"]
        renew_at = time.monotonic() + max(1, payload["expires_in"] - 60)
        report["auth_renewals"] += 1
        return token

    record("auth_register_and_login", True, time.monotonic() - t0, f"user={user_id}")

    # 2. Create project
    t0 = time.monotonic()
    rc_proj, body_proj, _ = client.request(
        "POST",
        "/api/v1/projects",
        token=current_token(),
        json_body={
            "owner_id": user_id,
            "code": f"CB-{scenario_name[:4].upper()}-{int(time.time()) % 100000}",
            "name": f"CloudBuild Live {scenario_name}",
        },
    )
    if rc_proj != 201:
        record("create_project", False, time.monotonic() - t0, f"HTTP {rc_proj}: {body_proj[:240]!r}")
        return checks, report
    project_id = json.loads(body_proj)["id"]
    report["project_id"] = project_id
    record("create_project", True, time.monotonic() - t0, f"project_id={project_id}")

    try:
        # 3. Brief turns -> spec_id
        t0 = time.monotonic()
        rc_b1, body_b1, _ = client.request(
            "POST",
            f"/api/v1/brief/projects/{project_id}/turns",
            token=current_token(),
            json_body={"input": {"type": "text", "content": brief_text}},
        )
        if rc_b1 != 201:
            record("brief_to_spec", False, time.monotonic() - t0, f"turn1 HTTP {rc_b1}: {body_b1[:240]!r}")
            return checks, report
        brief = json.loads(body_b1)
        if not brief.get("spec_generated"):
            rc_b2, body_b2, _ = client.request(
                "POST",
                f"/api/v1/brief/projects/{project_id}/turns",
                token=current_token(),
                json_body={"input": {"type": "text", "content": "yes"}},
            )
            if rc_b2 != 201:
                record("brief_to_spec", False, time.monotonic() - t0, f"confirm HTTP {rc_b2}: {body_b2[:240]!r}")
                return checks, report
            brief = json.loads(body_b2)
        spec_id = brief.get("spec_id")
        if not brief.get("spec_generated") or not spec_id:
            record("brief_to_spec", False, time.monotonic() - t0, f"spec not generated: {brief}")
            return checks, report
        report["spec_id"] = spec_id
        record("brief_to_spec", True, time.monotonic() - t0, f"spec_id={spec_id}")

        # 4. New Run
        t0 = time.monotonic()
        rc_run, body_run, _ = client.request(
            "POST",
            f"/api/v1/projects/{project_id}/design-runs",
            token=current_token(),
            json_body={"spec_id": spec_id},
            timeout=240,
        )
        if rc_run != 201:
            record("execute_design_run", False, time.monotonic() - t0, f"HTTP {rc_run}: {body_run[:300]!r}")
            return checks, report
        run_obj = json.loads(body_run)
        run_id = run_obj["id"]
        report["design_run_id"] = run_id
        record("execute_design_run", run_obj.get("status") == "completed", time.monotonic() - t0, f"run_id={run_id}")

        endpoint = f"/api/v1/design-runs/{run_id}/exports"
        if smoke:
            for code in SMOKE_CODES:
                t0 = time.monotonic()
                try:
                    # The last file also proves that work continues after the response.
                    ok, msg = quick_document(client, endpoint, code, scenario_dir, current_token, verapdf_bin,
                                             background=code == SMOKE_CODES[-1])
                except Exception as exc:
                    ok, msg = False, f"{code}: {type(exc).__name__}"
                record(f"file_{code}", ok, time.monotonic() - t0, msg)
            run_rbac_security_controls(client, project_id, current_token(), checks, report, owner_package=False)
            record("gateway_zero_5xx", not client.http_5xx, 0.0, f"5xx_count={len(client.http_5xx)}")
            return checks, report

        # One batch reads the frozen Run once. A request per document would reload it each time.
        t0 = time.monotonic()
        deadline = time.monotonic() + 360
        # The batch also renders CAD, which the limit never covered and which can take minutes.
        # Keep receipts for a late batch. Audited documents after the deadline are still RED.
        observation_deadline = deadline + 540
        samples: dict[str, list[float]] = {"health": [], "list_exports": [], "batch_status": []}
        probe_errors: list[str] = []

        probe_timeout_s = 15 if use_seed_account else 5
        max_allowed_s = 15.0 if use_seed_account else 5.0
        p95_allowed_s = 5.0 if use_seed_account else 2.0

        def timed_probe(name: str, path: str, auth_token: str | None) -> tuple[int, bytes]:
            start = time.monotonic()
            try:
                status, data, _ = client.request("GET", path, token=auth_token, timeout=probe_timeout_s)
            except (TimeoutError, urllib.error.URLError) as exc:
                probe_errors.append(f"{name}: {type(exc).__name__}: {exc}")
                return 0, b""
            finally:
                samples[name].append(time.monotonic() - start)
            if status != 200:
                probe_errors.append(f"{name}: HTTP {status}")
            return status, data

        issued = issue_documents(client, endpoint, current_token, timed_probe, observation_deadline)
        exports_by_code, a2_gaps, failures = issued.by_code, issued.a2_gaps, issued.failures
        requested = {code: item["id"] for code, item in exports_by_code.items()}
        report["requested_exports"] = requested
        exact_inventory = not failures and set(requested) == set(EXPECTED_CODES)
        inventory_seen_at = issued.seen_at
        report["cad_delivery"] = cad_delivery(client.base_url, issued.record_only, current_token())
        print(f"    [CAD] {report['cad_delivery']}", flush=True)
        record("issued_document_ids", exact_inventory, time.monotonic() - t0,
               f"{len(requested)}/{len(EXPECTED_CODES)} issued, failures={failures}")
        report["responsiveness"] = {
            name: {"seconds": values, "max_seconds": max(values, default=0),
                   "p95_seconds": sorted(values)[(95 * len(values) + 99) // 100 - 1] if values else None}
            for name, values in samples.items()
        }
        responsive = not probe_errors and all(
            values["seconds"] and values["max_seconds"] <= max_allowed_s and values["p95_seconds"] <= p95_allowed_s
            for values in report["responsiveness"].values()
        )
        record("gateway_responsive_during_document_exports", responsive, time.monotonic() - t0,
               f"{probe_errors[:5]} max and p95 in responsiveness receipt")

        missing_codes = [c for c in EXPECTED_CODES if c not in exports_by_code]
        failed_codes = [
            f"{c}(size={exports_by_code[c].get('file_size_bytes')})"
            for c in EXPECTED_CODES
            if c in exports_by_code and int(exports_by_code[c].get("file_size_bytes") or 0) <= 0
        ]
        cad_seconds = issued.record_only_seconds()
        report["cad_seconds"] = cad_seconds
        within_deadline = inventory_seen_at is not None and inventory_seen_at - cad_seconds <= deadline
        gen_ok = exact_inventory and within_deadline and not failed_codes
        record(
            "generate_documents",
            gen_ok,
            time.monotonic() - t0,
            f"completed={len(EXPECTED_CODES) - len(missing_codes) - len(failed_codes)}/{len(EXPECTED_CODES)}"
            + (f" missing={missing_codes}" if missing_codes else "")
            + (f" failed={failed_codes}" if failed_codes else "")
            + (f" extra={sorted(set(exports_by_code) - set(EXPECTED_CODES))}" if exports_by_code else "")
            + ("; complete inventory not observed within 360s" if not within_deadline else "")
            + f"; CAD {cad_seconds:.1f}s outside the limit",
        )

        # 6. Download & Deep Audit every single file
        downloaded_bytes: dict[str, bytes] = {}
        export_ids: set[str] = set()
        for code in EXPECTED_CODES:
            t_file = time.monotonic()
            item = exports_by_code.get(code)
            if not item or int(item.get("file_size_bytes") or 0) <= 0:
                record(f"file_{code}", False, time.monotonic() - t_file, f"{code} not completed")
                continue
            exp_id = str(item["id"])
            if exp_id in export_ids:
                record(f"file_{code}", False, time.monotonic() - t_file, f"duplicate export_id {exp_id}")
                continue
            export_ids.add(exp_id)

            rc_dl, content, _ = client.request(
                "GET", f"/api/v1/exports/{exp_id}/download", token=current_token(), timeout=180,
            )
            if rc_dl != 200 or not content:
                record(f"file_{code}", False, time.monotonic() - t_file, f"download HTTP {rc_dl}, bytes={len(content)}")
                continue
            file_sha = hashlib.sha256(content).hexdigest()
            downloaded_bytes[code] = content
            suffix = "pdf" if code in PDF_CODES else "xlsx" if code in XLSX_CODES else (
                {"BIM-MODEL": "ifc"}[code]
            )
            files_dir = scenario_dir / "files"
            files_dir.mkdir(exist_ok=True)
            path = files_dir / f"{code}.{suffix}"
            path.write_bytes(content)
            report["files"][code] = {
                "export_id": exp_id, "bytes": len(content), "sha256": file_sha,
                "file": path.relative_to(scenario_dir).as_posix(),
            }

            try:
                ok, msg = check_document(code, content, scenario_dir, verapdf_bin)
            except Exception as exc:
                ok, msg = False, f"{code} audit exception: {exc}"
            report["files"][code]["verdict"] = "PASS" if ok else "FAIL"
            report["files"][code]["detail"] = msg
            record(f"file_{code}", ok, time.monotonic() - t_file, msg)

        blocking = [gap for gap in a2_gaps if gap.startswith((
            "STOREY_JUNCTION_UNRESOLVED", "FLOOR_SLAB_SOURCE_MISSING", "FLOOR_SLAB_OUTLINE_MISSING",
            "OPENING_HOST_MISSING", "FACADE_COVERAGE_INCOMPLETE",
        ))]
        record("A2_source_consistency", "A2" in downloaded_bytes and not blocking, 0.0,
               f"source gaps={a2_gaps}")

        # 8. BOQ Item #10 Source Completeness Gate (anti-cheat: honestly flags missing real-house sources!)
        t0 = time.monotonic()
        snapshot = run_obj.get("input_snapshot") or {}
        started_pairs = time.monotonic()
        try:
            report["document_pairs"] = verify_document_pairs(downloaded_bytes, snapshot)
        except (AssertionError, KeyError, ValueError) as exc:
            record("document_pair_readback", False, time.monotonic() - started_pairs, str(exc))
        else:
            record("document_pair_readback", True, time.monotonic() - started_pairs,
                   json.dumps(report["document_pairs"], ensure_ascii=False))
        geo = snapshot.get("architecture_geometry") or {}
        walls = geo.get("walls") or []
        grade_beams = (geo.get("ancillary_geometry") or {}).get("grade_beams") or []
        walls_with_type = sum(1 for w in walls if w.get("wall_type_code"))
        ceilings = (snapshot.get("architecture") or {}).get("ceiling_finishes") or []
        boq_gaps: list[str] = []
        if len(grade_beams) == 0:
            boq_gaps.append("grade_beams=0")
        if not walls or walls_with_type != len(walls):
            boq_gaps.append(f"wall_type_assignments={walls_with_type}/{len(walls)}")
        room_ids = {str(room["id"]) for room in geo.get("rooms") or []}
        ceiling_rooms = {str(finish["room_id"]) for finish in ceilings if finish.get("room_id")}
        if not room_ids or ceiling_rooms != room_ids or len(ceiling_rooms) != len(ceilings):
            boq_gaps.append(f"ceiling_finishes={len(ceiling_rooms & room_ids)}/{len(room_ids)}")
        ancillary = geo.get("ancillary_geometry") or {}
        expected_arch = {str(row["id"]) for row in walls}
        expected_arch.update(str(row["finish_id"]) for row in ceilings if row.get("finish_id"))
        expected_civil = {
            str(row["id"]) for kind in ("footings", "columns", "grade_beams") for row in ancillary.get(kind, [])
        }
        priced_sources: list[tuple[str, set[str], str | None, str]] = [
            ("BOQ-ARCH", expected_arch, None, "BOQ-ARCH"),
        ]
        v2_quantities: dict[str, float] = {}
        civil: dict[str, Any] = {}
        calc_status, calc_body, _ = client.request("GET", f"/api/v1/design-runs/{run_id}/calc-results", token=current_token())
        if calc_status == 200:
            civil = next((row["output_data"] for row in json.loads(calc_body) if row["discipline"] == "civil"), {})
        else:
            boq_gaps.append(f"calculation source HTTP {calc_status}")
        v2 = (civil.get("civil_v2") or {}).get("rebar_takeoff")
        if v2 is not None:
            from math import fsum

            for category, v2_section, field in (
                ("footing", "footing_concrete", "net_volume_m3"),
                ("column", "column_concrete", "net_volume_m3"),
                ("grade_beam", "grade_beam_concrete", "net_volume_m3"),
                ("grade_beam", "grade_beam_formwork", "formwork_m2"),
                ("floor_beam", "beam_concrete", "net_volume_m3"),
            ):
                members = [
                    (f"{row['member_id']}:{index}", row[field])
                    for index, row in enumerate(v2["concrete_rows"], 1) if row["category"] == category
                ]
                priced_sources.append(("BOQ-CONC", {key for key, _ in members}, v2_section, v2_section))
                v2_quantities[v2_section] = round(fsum(quantity for _, quantity in members), 4)
        else:
            priced_sources.append(("BOQ-CONC", expected_civil, None, "BOQ-CONC"))
        if v2 is None and grade_beams and geo.get("grade_beam_design"):
            expected_beams = {str(row["id"]) for row in grade_beams}
            priced_sources.extend([
                ("BOQ-CONC", expected_beams, "grade_beam_concrete", "grade_beam_concrete"),
                ("BOQ-CONC", expected_beams, "grade_beam_formwork", "grade_beam_formwork"),
                ("BOQ-CONC", {str(row["id"]) for row in ancillary["footings"]}, "footing_concrete", "footing_concrete"),
                ("BOQ-CONC", {str(row["id"]) for row in ancillary["columns"]}, "column_concrete", "column_concrete"),
            ])
        expected_heads = {str(row["wall_id"]) for row in (geo.get("wall_head_assemblies") or {}).get("assemblies", [])}
        if expected_heads:
            priced_sources.append(("BOQ-ARCH", expected_heads, "wall_head_joint", "wall_head_joints"))
        for code, expected_ids, section, label in priced_sources:
            if code not in downloaded_bytes or not expected_ids:
                boq_gaps.append(f"{label}: missing priced source inventory")
                continue
            try:
                unpriced = _unpriced_boq_source_ids(
                    downloaded_bytes[code], expected_ids, doc_code=code, snapshot=snapshot, section=section,
                    v2_quantity=v2_quantities.get(label),
                )
            except (KeyError, ValueError, StopIteration, TypeError) as exc:
                boq_gaps.append(f"{label}: price trace audit failed ({type(exc).__name__})")
                continue
            if unpriced:
                report.setdefault("boq_unpriced_source_ids", {})[label] = sorted(unpriced)
                boq_gaps.append(f"{label}: unpriced_sources={len(unpriced)}")
        record(
            "boq_item10_source_completeness",
            len(boq_gaps) == 0,
            time.monotonic() - t0,
            "BOQ #10 source gaps: " + ", ".join(boq_gaps) if boq_gaps else "complete",
        )
        report["boq_item10_sources"] = {
            "walls": len(walls),
            "walls_with_type": walls_with_type,
            "grade_beams": len(grade_beams),
            "ceiling_finishes": len(ceilings),
            "gaps": boq_gaps,
        }
        try:
            market_total = verify_market_boq_total(downloaded_bytes)
        except (KeyError, ValueError, TypeError) as exc:
            record("market_boq_total_reconciliation", False, 0.0, str(exc))
        else:
            record("market_boq_total_reconciliation", True, 0.0, market_total)
        bearing = geo.get("grade_beam_bearing_screen") or {}
        pads = bearing.get("rows") or []
        allowable = bearing.get("assumed_allowable_bearing_kpa")
        prelim_region = (snapshot.get("preliminary_basis") or {}).get("region") or {}
        civil_spec = snapshot.get("civil") or {}
        expected_allowable = float(
            civil_spec.get("regional_bearing_kpa")
            or prelim_region.get("default_soil_bearing_kpa")
            or 80.0
        )
        coordination = (snapshot.get("derived_foundation_assumption") or {}).get("grade_beam_coordination_findings") or []
        record(
            "preliminary_footing_bearing",
            not coordination and allowable == expected_allowable and len(pads) == 4 and all(
                row["average_service_pressure_kpa"] <= expected_allowable and row["exceeds_assumed_bearing"] is False
                for row in pads
            ),
            0.0,
            f"assumed allowable={allowable} kPa (expected={expected_allowable} kPa); average pressures="
            + ", ".join(f"{row['average_service_pressure_kpa']:.3f}" for row in pads)
            + f"; coordination findings={len(coordination)}",
        )

        # 8b. Additive One-Way Lapin 3D Bridge Gate (IFC4 + Parametric Intent)
        t0 = time.monotonic()
        try:
            rc_lapin, lapin_bytes, lapin_headers = client.request(
                "GET", f"/api/v1/design-runs/{run_id}/bim/lapin-package.zip", token=current_token(), timeout=30,
            )
            lapin_content_type = next(
                (value for key, value in lapin_headers.items() if key.lower() == "content-type"), "",
            )
            lapin_ok = (
                rc_lapin == 200
                and lapin_content_type.partition(";")[0].strip() == "application/zip"
                and len(lapin_bytes) > 500
            )
            lapin_detail = f"HTTP {rc_lapin}, {len(lapin_bytes)} bytes"
            if lapin_ok:
                (files_dir / "LAPIN-3D.zip").write_bytes(lapin_bytes)
                with zipfile.ZipFile(io.BytesIO(lapin_bytes), "r") as zf:
                    names = set(zf.namelist())
                    ifc_bytes = zf.read("BIM-MODEL.ifc")
                    ifc_txt = ifc_bytes.decode("utf-8")
                    intent_obj = json.loads(zf.read("LAPIN-INTENT.json").decode("utf-8"))
                    counts = intent_obj.get("counts") or {}
                    lineage = intent_obj["lineage"]
                    intent_hash = intent_obj.pop("intent_sha256")
                    canonical_intent = json.dumps(
                        intent_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                    ).encode("utf-8")
                    expected_elements = {
                        "columns": ("IFCCOLUMN", "columns_v2"),
                        "beams": ("IFCBEAM", "beams_v2"),
                        "foundations": ("IFCFOOTING", "foundations_v2"),
                    }
                    lapin_ok = (
                        names == {"BIM-MODEL.ifc", "LAPIN-INTENT.json", "README-LAPIN.md"}
                        and len(zf.namelist()) == len(names)
                        and zf.testzip() is None
                        and ifc_bytes == downloaded_bytes.get("BIM-MODEL")
                        and ifc_txt.startswith("ISO-10303-21;")
                        and ifc_txt.endswith("END-ISO-10303-21;\n")
                        and "FILE_SCHEMA(('IFC4'));" in ifc_txt
                        and intent_obj.get("schema") == "scaffold.lapin_intent/1"
                        and lineage["design_run_id"] == run_id
                        and lineage["spec_id"] == spec_id
                        and lineage["civil_method_version"] == snapshot["civil_method_version"]
                        and f"IFCTEXT('{run_id}')" in ifc_txt
                        and f"IFCTEXT('{spec_id}')" in ifc_txt
                        and intent_hash == hashlib.sha256(canonical_intent).hexdigest()
                        and all(
                            counts[name] == len(ancillary[snapshot_key]) > 0
                            and len(re.findall(rf"^#\d+={ifc_type}\((?!.*\.LINTEL\.\);$)", ifc_txt, re.MULTILINE)) == counts[name]
                            for name, (ifc_type, snapshot_key) in expected_elements.items()
                        )
                    )
                    lapin_detail = (
                        f"IFC4={len(ifc_txt)} chars, cols={counts.get('columns')}, "
                        f"beams={counts.get('beams')}, fnds={counts.get('foundations')}"
                    )
            record("lapin_3d_bridge_package", lapin_ok, time.monotonic() - t0, lapin_detail)
        except Exception as exc:
            record("lapin_3d_bridge_package", False, time.monotonic() - t0, f"{type(exc).__name__}: {exc}")

        # 8c. On-Production RBAC & Security Controls (401/404/isolation/owner.zip/contractor 409)
        if run_rbac:
            other = None
            if not use_seed_account:
                other = (f"other-{email}", secrets.token_urlsafe(20) + "Aa!9")
                client.request("POST", "/api/v1/auth/register", json_body={
                    "email": other[0], "password": other[1], "display_name": "CB Live other"})
            run_rbac_security_controls(client, project_id, current_token(), checks, report, other=other)

        # 9. Gateway HTTP 5xx / OOM Gate
        record(
            "gateway_zero_5xx_under_1GiB",
            len(client.http_5xx) == 0,
            0.0,
            f"5xx_count={len(client.http_5xx)} {client.http_5xx[:3]}" if client.http_5xx else "0 HTTP 5xx",
        )
    finally:
        # 10. Cleanup owned test project (DELETE 204 -> GET 404)
        t0 = time.monotonic()
        try:
            rc_del, _, _ = client.request("DELETE", f"/api/v1/projects/{project_id}", token=current_token(), timeout=15)
            rc_get, _, _ = client.request("GET", f"/api/v1/projects/{project_id}", token=current_token(), timeout=15)
            record("cleanup_owned_project", rc_del == 204 and rc_get == 404,
                   time.monotonic() - t0, f"DELETE={rc_del}, readback GET={rc_get}")
        except (TimeoutError, urllib.error.URLError) as exc:
            record("cleanup_owned_project", False, time.monotonic() - t0, f"{type(exc).__name__}: {exc}")

    return checks, report


def write_junit(checks: list[CheckResult], output_xml: Path) -> None:
    failures = sum(1 for c in checks if not c.passed)
    total_time = sum(c.duration_sec for c in checks)
    suite = ElementTree.Element(
        "testsuite",
        name="live-27-end-to-end-audit",
        tests=str(len(checks)),
        failures=str(failures),
        errors="0",
        skipped="0",
        time=f"{total_time:.2f}",
    )
    for c in checks:
        tc = ElementTree.SubElement(
            suite,
            "testcase",
            classname=c.classname,
            name=c.name,
            time=f"{c.duration_sec:.2f}",
        )
        if not c.passed:
            fail = ElementTree.SubElement(tc, "failure", message=c.message[:300])
            fail.text = c.message
    output_xml.parent.mkdir(parents=True, exist_ok=True)
    ElementTree.ElementTree(suite).write(output_xml, encoding="utf-8", xml_declaration=True)


def smoke_catalog() -> None:
    """Run inside the isolated production image using the live audit's inventory."""
    from main import app
    from app.api.exports import AVAILABLE_DOCUMENTS
    from app.services.exports import DOCUMENT_GENERATORS

    expected = set(EXPECTED_CODES)
    advertised = [doc["code"] for doc in AVAILABLE_DOCUMENTS]
    if not callable(app) or len(expected) != len(EXPECTED_CODES):
        raise AssertionError("Invalid ASGI app or duplicate audit codes")
    for label, codes in (("API", advertised), ("generators", list(DOCUMENT_GENERATORS))):
        codes = [code for code in codes if code not in RECORD_ONLY_CODES]
        if len(codes) != len(expected) or set(codes) != expected:
            raise AssertionError(
                f"{label}: {len(codes)} entries, expected {len(expected)}, "
                f"missing={sorted(expected - set(codes))}, extra={sorted(set(codes) - expected)}"
            )
    for code, factory in DOCUMENT_GENERATORS.items():
        if code not in expected:
            continue
        generator = factory()
        if generator.document_code() != code or not callable(generator.generate):
            raise AssertionError(f"Invalid generator for {code}")
    print(f"[OK] Gateway ASGI loaded, API and generators match all {len(expected)} audit codes")


def main() -> int:
    if sys.argv[1:] == ["--smoke-catalog"]:
        smoke_catalog()
        return 0
    parser = argparse.ArgumentParser(description="Live end-to-end audit of the current export catalog.")
    parser.add_argument("--base-url", required=True, help="Live gateway HTTP URL (e.g. http://gateway:8080)")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for JSON + JUnit XML")
    parser.add_argument("--verapdf", default=os.environ.get("SCAFFOLD_VERAPDF", ""), help="Path to veraPDF CLI")
    parser.add_argument(
        "--mode",
        choices=("ephemeral", "production", "smoke"),
        default="ephemeral",
        help="ephemeral: 2 houses on isolated PG16; production: 1 scoped 31-doc house + RBAC on live Cloud Run; "
             "smoke: 1 house, one file of each format + access checks after a release",
    )
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    verapdf_bin = args.verapdf.strip() or None
    is_prod = args.mode != "ephemeral"
    selected_scenarios = SCENARIOS[:1] if is_prod else SCENARIOS

    all_checks: list[CheckResult] = []
    full_report: dict[str, Any] = {
        "base_url": args.base_url,
        "mode": args.mode,
        "scenarios": {},
        "all_reds": [],
    }

    for scenario_name, brief_text in selected_scenarios:
        print(f"\n================ LIVE EXPORT SCENARIO ({args.mode}): {scenario_name} ================", flush=True)
        checks: list[CheckResult] = []
        rep: dict[str, Any] = {"scenario": scenario_name, "files": {}, "reds": []}
        started = time.monotonic()
        try:
            run_scenario(
                HttpClient(args.base_url),
                scenario_name,
                brief_text,
                args.out_dir,
                verapdf_bin,
                checks,
                rep,
                use_seed_account=is_prod,
                run_rbac=scenario_name == SCENARIOS[0][0],
                smoke=args.mode == "smoke",
            )
        except Exception as exc:
            failure = CheckResult(
                f"live27.{scenario_name}", "scenario_execution", False, time.monotonic() - started,
                f"{type(exc).__name__}: {exc}",
            )
            checks.append(failure)
            rep["reds"].append({"check": f"{failure.classname}::{failure.name}", "message": failure.message})
        all_checks.extend(checks)
        full_report["scenarios"][scenario_name] = rep
        full_report["all_reds"].extend(rep["reds"])
        passed_n = sum(1 for c in checks if c.passed)
        print(
            f">>> [{scenario_name}] {passed_n}/{len(checks)} passed, {len(rep['reds'])} red(s)",
            flush=True,
        )
        for red in rep["reds"]:
            print(f"    [RED] {red['check']}: {red['message']}", flush=True)
        write_junit(checks, args.out_dir / scenario_name / "checks.xml")
        (args.out_dir / scenario_name / "receipt.json").write_text(
            json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        write_junit(all_checks, args.out_dir / "live_27_audit.xml")

    (args.out_dir / "live_27_audit.json").write_text(
        json.dumps(full_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    total_passed = sum(1 for c in all_checks if c.passed)
    total_failed = len(all_checks) - total_passed
    print(f"\n=== LIVE EXPORT TOTAL: {total_passed}/{len(all_checks)} passed, {total_failed} RED ===", flush=True)
    return 0 if total_failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
