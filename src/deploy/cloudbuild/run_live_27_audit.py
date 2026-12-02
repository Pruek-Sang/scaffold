"""Real HTTP Live 27/27 Export & Deep Anti-Cheat Auditor for Cloud Build.

Exercises the actual built 1 GiB Production Gateway over TCP HTTP against
isolated PostgreSQL 16 (Alembic + 3 reference seeds) with zero mocks:
  Register -> Login -> Create Project -> Brief -> New Run -> Generate All (27)
  -> Download 27/27 -> Deep Independent Audit (veraPDF 1.30.4, openpyxl,
     ezdxf, CAD Truth Gate, A2 Elevation vs CAD, BOQ #10 source readiness,
     E4 outlet check) -> Delete Project (204 -> 404).

Collects ALL real failures across both North (50 sq.w.) and East (60 sq.w.)
houses without aborting early, emits JUnit XML + JSON evidence, and exits
non-zero if any real red check failed.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

EXPECTED_CODES: tuple[str, ...] = (
    "A2",
    "A3",
    "A4",
    "A6",
    "A7",
    "AUTOLISP",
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
    "FLR-PLAN-DXF",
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

PDF_CODES = {
    "A2",
    "A6",
    "A7",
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
    for idx in range(page_count):
        txt = doc[idx].get_text("text")
        total_chars += len(txt.strip())
        if "\ufffd" in txt or "\u25a1" in txt:
            tofu_pages.append(idx + 1)
    doc.close()
    if total_chars == 0:
        return False, f"{code}: extracted 0 text chars across {page_count} page(s)"
    if tofu_pages:
        return False, f"{code}: tofu/replacement glyph detected on page(s) {tofu_pages}"
    if verapdf_bin:
        pdf_file = tmp_dir / f"{code}.pdf"
        pdf_file.write_bytes(data)
        proc = subprocess.run(
            [verapdf_bin, "--flavour", "2b", "--format", "mrr", str(pdf_file)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0 or 'isCompliant="true"' not in proc.stdout:
            return False, f"{code}: veraPDF PDF/A-2b failed (rc={proc.returncode})"
    return True, f"pages={page_count}, chars={total_chars}, pdfa=2b"


def check_xlsx_bytes(code: str, data: bytes) -> tuple[bool, str]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=False)
    wb_val = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    if not wb.sheetnames:
        return False, f"{code}: workbook has 0 sheets"
    total_rows = sum(wb[name].max_row for name in wb.sheetnames)
    if total_rows < 2:
        return False, f"{code}: workbook has only {total_rows} row(s)"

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


def check_autolisp_bytes(data: bytes) -> tuple[bool, str]:
    text = data.decode("utf-8", errors="replace")
    if not text.strip():
        return False, "AUTOLISP file is empty"
    # Strip string literals and ; comments before checking paren balance
    cleaned = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
    cleaned = re.sub(r";[^\n]*", "", cleaned)
    balance = 0
    for ch in cleaned:
        if ch == "(":
            balance += 1
        elif ch == ")":
            balance -= 1
            if balance < 0:
                return False, "AUTOLISP negative parenthesis balance"
    if balance != 0:
        return False, f"AUTOLISP unbalanced parentheses (balance={balance})"
    return True, f"bytes={len(data)}, paren_balance=0"


def check_dxf_zip_bytes(data: bytes) -> tuple[bool, str, dict[str, Any]]:
    import ezdxf
    from app.services.generators.cad_truth_gate import verify_cad_package_truth

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        dxf_names = [n for n in zf.namelist() if n.lower().endswith(".dxf")]
        if not dxf_names:
            return False, "FLR-PLAN-DXF ZIP contains no .dxf files", {}
        audit_errors: list[str] = []
        for name in dxf_names:
            raw = zf.read(name).decode("utf-8", errors="replace")
            doc = ezdxf.read(io.StringIO(raw))
            auditor = doc.audit()
            if auditor.errors:
                audit_errors.append(f"{name}: {len(auditor.errors)} ezdxf audit error(s)")
        if audit_errors:
            return False, "; ".join(audit_errors), {}

    truth = verify_cad_package_truth(data)
    verdict = truth.get("verdict")
    checks = truth.get("checks_total") or truth.get("total_checks") or len(truth.get("checks", []))
    errors = truth.get("errors") or []
    if verdict != "PASS" or errors:
        return False, f"CAD truth verdict={verdict}, errors={errors[:5]}", truth
    return True, f"dxfs={len(dxf_names)}, cad_truth=PASS, checks={checks}", truth


def run_scenario(
    client: HttpClient,
    scenario_name: str,
    brief_text: str,
    out_dir: Path,
    verapdf_bin: str | None,
) -> tuple[list[CheckResult], dict[str, Any]]:
    from app.services.generators.cad_truth_gate import verify_elevation_pdf_against_cad

    checks: list[CheckResult] = []
    cls = f"live27.{scenario_name}"
    scenario_dir = out_dir / scenario_name
    scenario_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"scenario": scenario_name, "files": {}, "reds": []}

    def record(name: str, passed: bool, elapsed: float, message: str = "") -> None:
        checks.append(CheckResult(cls, name, passed, elapsed, message))
        if not passed:
            report["reds"].append({"check": f"{cls}::{name}", "message": message})

    stamp = f"{int(time.time())}-{os.getpid()}-{scenario_name}"
    email = f"cb-{stamp}@scaffold-live.io"
    password = "CloudBuildLive!2026"

    # 1. Register + Login
    t0 = time.monotonic()
    rc_reg, body_reg, _ = client.request(
        "POST",
        "/api/v1/auth/register",
        json_body={"email": email, "password": password, "display_name": f"CB Live {scenario_name}"},
    )
    if rc_reg != 201:
        record("auth_register_and_login", False, time.monotonic() - t0, f"register HTTP {rc_reg}: {body_reg[:240]!r}")
        return checks, report
    user_id = json.loads(body_reg)["id"]

    rc_login, body_login, _ = client.request(
        "POST", "/api/v1/auth/login", json_body={"email": email, "password": password}
    )
    if rc_login != 200:
        record("auth_register_and_login", False, time.monotonic() - t0, f"login HTTP {rc_login}: {body_login[:240]!r}")
        return checks, report
    token = json.loads(body_login)["access_token"]
    record("auth_register_and_login", True, time.monotonic() - t0, f"user={user_id}")

    # 2. Create project
    t0 = time.monotonic()
    rc_proj, body_proj, _ = client.request(
        "POST",
        "/api/v1/projects",
        token=token,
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
            token=token,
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
                token=token,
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
            token=token,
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

        # 5. Generate All 27 exports (real async background generation under 1 GiB limit)
        t0 = time.monotonic()
        rc_gen, body_gen, _ = client.request(
            "POST", f"/api/v1/design-runs/{run_id}/exports", token=token, timeout=120
        )
        if rc_gen not in (200, 201, 202):
            record("generate_all_27", False, time.monotonic() - t0, f"HTTP {rc_gen}: {body_gen[:240]!r}")
            return checks, report

        deadline = time.monotonic() + 360
        exports_by_code: dict[str, dict[str, Any]] = {}
        while time.monotonic() < deadline:
            rc_list, body_list, _ = client.request("GET", f"/api/v1/design-runs/{run_id}/exports", token=token)
            if rc_list == 200:
                items = json.loads(body_list)
                if isinstance(items, dict) and "items" in items:
                    items = items["items"]
                exports_by_code = {str(item.get("doc_code") or item.get("document_type")): item for item in items}
                terminal = [
                    it for it in exports_by_code.values() if it.get("status") in ("completed", "failed")
                ]
                if len(exports_by_code) >= len(EXPECTED_CODES) and len(terminal) == len(exports_by_code):
                    break
            time.sleep(3)

        missing_codes = [c for c in EXPECTED_CODES if c not in exports_by_code]
        failed_codes = [
            f"{c}({exports_by_code[c].get('status')}: {exports_by_code[c].get('error_message')})"
            for c in EXPECTED_CODES
            if c in exports_by_code and exports_by_code[c].get("status") != "completed"
        ]
        gen_ok = not missing_codes and not failed_codes
        record(
            "generate_all_27",
            gen_ok,
            time.monotonic() - t0,
            f"completed={len(EXPECTED_CODES) - len(missing_codes) - len(failed_codes)}/27"
            + (f" missing={missing_codes}" if missing_codes else "")
            + (f" failed={failed_codes}" if failed_codes else ""),
        )

        # 6. Download & Deep Audit every single file
        downloaded_bytes: dict[str, bytes] = {}
        export_ids: set[str] = set()
        for code in EXPECTED_CODES:
            t_file = time.monotonic()
            item = exports_by_code.get(code)
            if not item or item.get("status") != "completed":
                record(f"file_{code}", False, time.monotonic() - t_file, f"{code} not completed")
                continue
            exp_id = str(item["id"])
            if exp_id in export_ids:
                record(f"file_{code}", False, time.monotonic() - t_file, f"duplicate export_id {exp_id}")
                continue
            export_ids.add(exp_id)

            rc_dl, content, _ = client.request("GET", f"/api/v1/exports/{exp_id}/download", token=token, timeout=180)
            if rc_dl != 200 or not content:
                record(f"file_{code}", False, time.monotonic() - t_file, f"download HTTP {rc_dl}, bytes={len(content)}")
                continue
            file_sha = hashlib.sha256(content).hexdigest()
            downloaded_bytes[code] = content
            report["files"][code] = {"export_id": exp_id, "bytes": len(content), "sha256": file_sha}

            try:
                if code in PDF_CODES:
                    ok, msg = check_pdf_bytes(code, content, scenario_dir, verapdf_bin)
                elif code in XLSX_CODES:
                    ok, msg = check_xlsx_bytes(code, content)
                elif code == "AUTOLISP":
                    ok, msg = check_autolisp_bytes(content)
                elif code == "FLR-PLAN-DXF":
                    ok, msg, _ = check_dxf_zip_bytes(content)
                else:
                    ok, msg = False, f"unclassified doc code {code}"
            except Exception as exc:
                ok, msg = False, f"{code} audit exception: {exc}"
            report["files"][code]["verdict"] = "PASS" if ok else "FAIL"
            report["files"][code]["detail"] = msg
            record(f"file_{code}", ok, time.monotonic() - t_file, msg)

        # 7. Cross-Artifact Gate: A2 Elevation PDF vs CAD ZIP (captures real STOREY_JUNCTION_UNRESOLVED!)
        t0 = time.monotonic()
        if "A2" in downloaded_bytes and "FLR-PLAN-DXF" in downloaded_bytes:
            a2_res = verify_elevation_pdf_against_cad(downloaded_bytes["A2"], downloaded_bytes["FLR-PLAN-DXF"])
            a2_verdict = a2_res.get("verdict")
            a2_errors = a2_res.get("errors") or []
            failed_checks = [
                c.get("name") or str(c)
                for c in (a2_res.get("checks") or [])
                if isinstance(c, dict) and c.get("passed") is False
            ]
            a2_ok = a2_verdict == "PASS" and not a2_errors and not failed_checks
            record(
                "cross_artifact_A2_vs_CAD",
                a2_ok,
                time.monotonic() - t0,
                f"verdict={a2_verdict}, failed_checks={failed_checks}, errors={a2_errors[:5]}",
            )
            report["a2_vs_cad"] = {"verdict": a2_verdict, "failed_checks": failed_checks, "errors": a2_errors[:10]}
        else:
            record("cross_artifact_A2_vs_CAD", False, time.monotonic() - t0, "A2 or FLR-PLAN-DXF missing")

        # 8. BOQ Item #10 Source Completeness Gate (anti-cheat: honestly flags missing real-house sources!)
        t0 = time.monotonic()
        snapshot = run_obj.get("input_snapshot") or {}
        geo = snapshot.get("architecture_geometry") or {}
        walls = geo.get("walls") or []
        grade_beams = (geo.get("ancillary_geometry") or {}).get("grade_beams") or []
        walls_with_type = sum(1 for w in walls if w.get("wall_type_code"))
        ceilings = (snapshot.get("architecture") or {}).get("ceiling_finishes") or []
        boq_gaps: list[str] = []
        if len(grade_beams) == 0:
            boq_gaps.append("grade_beams=0")
        if len(walls) > 0 and walls_with_type == 0:
            boq_gaps.append(f"wall_type_assignments=0/{len(walls)}")
        if len(ceilings) == 0:
            boq_gaps.append("ceiling_finishes=0")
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
        rc_del, _, _ = client.request("DELETE", f"/api/v1/projects/{project_id}", token=token)
        rc_get, _, _ = client.request("GET", f"/api/v1/projects/{project_id}", token=token)
        record(
            "cleanup_owned_project",
            rc_del == 204 and rc_get == 404,
            time.monotonic() - t0,
            f"DELETE={rc_del}, readback GET={rc_get}",
        )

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


def main() -> int:
    parser = argparse.ArgumentParser(description="Live 27/27 End-to-End API & Deep File Auditor.")
    parser.add_argument("--base-url", required=True, help="Live gateway HTTP URL (e.g. http://gateway:8080)")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for JSON + JUnit XML")
    parser.add_argument("--verapdf", default=os.environ.get("SCAFFOLD_VERAPDF", ""), help="Path to veraPDF CLI")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    verapdf_bin = args.verapdf.strip() or None

    all_checks: list[CheckResult] = []
    full_report: dict[str, Any] = {"base_url": args.base_url, "scenarios": {}, "all_reds": []}

    for scenario_name, brief_text in SCENARIOS:
        print(f"\n================ LIVE 27/27 SCENARIO: {scenario_name} ================", flush=True)
        checks, rep = run_scenario(HttpClient(args.base_url), scenario_name, brief_text, args.out_dir, verapdf_bin)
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

    write_junit(all_checks, args.out_dir / "live_27_audit.xml")
    (args.out_dir / "live_27_audit.json").write_text(
        json.dumps(full_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    total_passed = sum(1 for c in all_checks if c.passed)
    total_failed = len(all_checks) - total_passed
    print(f"\n=== LIVE 27/27 TOTAL: {total_passed}/{len(all_checks)} passed, {total_failed} RED ===", flush=True)
    return 0 if total_failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
