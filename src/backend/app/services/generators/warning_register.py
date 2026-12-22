"""One readable register for the warnings of one design run.

The caller supplies the Run, its calculation results, the drawing set report, the CAD gap ledger and the
documents listed in the real package manifest. Every raw message, severity and source stays in the output.
Documents are linked only through selectors written by the caller. Names never imply a document or a page.

The register is a copy. It does not remove a note, a scale, a status or an engineering value from a drawing.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, is_dataclass
from typing import Any
from urllib.parse import quote

from app.services.generators.gap_ownership import OWNER_TH, brief_questions, gap_owner
from app.services.generators.sanitary_installation_evidence import missing_th

SCHEMA = "scaffold.warning_register/1"
STATUS = "PRELIMINARY / NOT FOR CONSTRUCTION"
NO_DATA = "ไม่มีข้อมูล"
# Most severe first. A stated level is never lowered.
SEVERITIES = ("FAIL", "ERROR", "BLOCKING", "WARNING", "UNSPECIFIED", "INFO")
_SEVERITY_TH = {"FAIL": "ไม่ผ่าน", "ERROR": "ผิดพลาด", "BLOCKING": "ค้างก่อนออกแบบสมบูรณ์", "WARNING": "คำเตือน",
                "UNSPECIFIED": "ไม่ระบุระดับ", "INFO": "ข้อมูล"}
_ALIASES = {"FAILED": "FAIL", "NON_COMPLIANT": "FAIL", "CRITICAL": "FAIL", "WARN": "WARNING", "INFORMATION": "INFO"}
_CATEGORY_TH = {"architecture": "สถาปัตยกรรม", "structural": "โครงสร้าง", "civil": "โครงสร้าง", "electrical": "ไฟฟ้า",
                "rcd_compliance": "ไฟฟ้า", "sanitary": "สุขาภิบาล", "boq": "ปริมาณและราคา", "drawing_set": "ชุดแบบ"}
_SELECTORS = frozenset({"code", "entity_id", "source_path", "category", "origin", "raw", "file_name"})
_COLUMNS = ("รหัส", "ความรุนแรง", "หมวด", "คำอธิบาย", "ข้อความดิบ", "ต้นทางข้อมูล", "รหัสชิ้นส่วน",
            "เอกสารและหน้า", "ลิงก์กลับ")
_WIDTHS = (13, 8, 8, 17, 20, 12, 8, 7, 7)


class WarningRegisterError(ValueError):
    """The inputs mix runs or contain a selector that this register cannot apply."""


def _plain(value: Any) -> Any:
    """Copy any input into deterministic JSON values without changing the caller's object."""
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    if isinstance(value, Mapping):
        return {str(key): _plain(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((_plain(item) for item in value), key=_canonical)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    return str(value)


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _same_run(expected: str, supplied: Any, label: str) -> None:
    if supplied is not None and str(supplied) != expected:
        raise WarningRegisterError(f"{label} belongs to run {supplied}, expected {expected}")


def _severity(row: Mapping[str, Any], floor: str) -> tuple[str, list[str]]:
    """Read every level the source states and keep the most severe one."""
    stated = [str(row[key]).strip() for key in ("severity", "outcome", "status") if row.get(key) not in (None, "")]
    levels = [_ALIASES.get(text.upper(), text.upper()) for text in stated]
    known = [level for level in levels if level in SEVERITIES]
    if floor != "UNSPECIFIED" or not known:
        known.append(floor)
    return min(known, key=SEVERITIES.index), stated


def _describe(code: str | None, text: str) -> str:
    """Return a Thai explanation, or an empty string when there is no translation."""
    from app.services.generators.pdf_design_system import humanize_warning

    _, reason = gap_owner(code or "")
    if reason:
        return reason
    for candidate in (code, text):
        translated = humanize_warning(candidate) if candidate else ""
        if translated and translated != candidate and any("\u0e00" <= char <= "\u0e7f" for char in translated):
            return translated
    return text if any("\u0e00" <= char <= "\u0e7f" for char in text) else ""


def _nested(value: Any, path: str) -> Iterable[tuple[str, str, Any]]:
    """Find each `warnings` and `errors` list at any depth. Report its exact position."""
    if isinstance(value, Mapping):
        for key in sorted(value, key=str):
            child = value[key]
            here = f"{path}.{key}"
            if key in ("warnings", "errors") and isinstance(child, (list, tuple)):
                for index, item in enumerate(child):
                    yield str(key), f"{here}[{index}]", item
            else:
                yield from _nested(child, here)
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            yield from _nested(child, f"{path}[{index}]")


def _entry(origin: str, category: str, raw: Any, path: str, *, floor: str = "UNSPECIFIED",
           file_name: str | None = None) -> dict[str, Any]:
    raw = _plain(raw)
    row = raw if isinstance(raw, dict) else {}
    text = str(row.get("message") or row.get("rule") or _canonical(raw)) if row else str(raw)
    severity, stated = _severity(row, floor)
    code = row.get("code")
    entity = row.get("entity_id")
    return {
        "code": str(code) if code not in (None, "") else None, "severity": severity, "severity_stated": stated,
        "category": category, "description": "", "raw": raw, "text": text,
        "entity_id": str(entity) if entity not in (None, "") else None, "origin": origin, "file_name": file_name,
        "sources": [{"location": path, "source_path": str(row.get("source_path") or "") or None}],
    }


def _calculations(results: Mapping[str, Any]) -> Iterable[dict[str, Any]]:
    for discipline in sorted(results, key=str):
        checked = isinstance(results[discipline], Mapping) and isinstance(results[discipline].get("circuit_checks"), list)
        for kind, path, item in _nested(results[discipline], f"calc_results.{discipline}"):
            floor = "ERROR" if kind == "errors" else "UNSPECIFIED"
            if discipline == "rcd_compliance" and checked and isinstance(item, str):
                # The validation report already reads these plain strings with the same rule.
                floor = "FAIL" if item.startswith("RCD violation (") else "WARNING"
            yield _entry("calculation", str(discipline), item, path, floor=floor)


def _drawing_set(report: Any) -> Iterable[dict[str, Any]]:
    payload = report.to_payload() if hasattr(report, "to_payload") else report
    for kind, floor in (("errors", "ERROR"), ("warnings", "WARNING")):
        for index, item in enumerate(payload.get(kind) or ()):
            yield _entry("drawing_set_validation", "drawing_set", item, f"drawing_set.validation.{kind}[{index}]", floor=floor)


def _gaps(ledger: Mapping[str, Any]) -> Iterable[dict[str, Any]]:
    for index, item in enumerate(ledger.get("gaps") or ()):
        floor = "BLOCKING" if item.get("severity") == "blocking" else "WARNING"
        entry = _entry("engineering_gaps", str(item.get("discipline") or "drawing_set"), item,
                       f"engineering_gaps.gaps[{index}]", floor=floor, file_name=item.get("file_name"))
        for key in ("roof_planes", "fixtures"):
            if item.get(key):
                entry[key] = _plain(item[key])
        yield entry


def _merge(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join only identical records. Translations never decide whether two warnings are the same."""
    merged: dict[str, dict[str, Any]] = {}
    for entry in entries:
        identity = _canonical([entry[key] for key in (
            "origin", "category", "severity", "code", "raw", "entity_id", "file_name")])
        if identity in merged:
            merged[identity]["sources"].extend(entry["sources"])
        else:
            merged[identity] = entry
    return list(merged.values())


def relative_link(file: Any, page: Any = None, file_format: str | None = None) -> str:
    """Return an escaped link inside the package. Reject every path that could leave it."""
    if not isinstance(file, str) or not file or file != file.strip():
        raise ValueError("ไม่มีชื่อไฟล์สัมพัทธ์")
    if any(ord(char) < 32 or ord(char) == 127 for char in file) or "\\" in file or ":" in file:
        raise ValueError("ชื่อไฟล์มีอักขระที่ไม่อนุญาต")
    if file.startswith("/") or any(part in ("", ".", "..") for part in file.split("/")):
        raise ValueError("ไฟล์อยู่นอกชุดเอกสาร")
    link = "./" + quote(file, safe="/")
    is_pdf = str(file_format or "").lower() == "pdf" and file.lower().endswith(".pdf")
    if is_pdf and type(page) is int and page >= 1:
        link += f"#page={page}"
    return link


def _documents(rows: Sequence[Mapping[str, Any]], run_id: str) -> list[dict[str, Any]]:
    result = []
    for index, source in enumerate(rows):
        row = _plain(source)
        if row.get("run_id") is None:
            raise WarningRegisterError(f"Document {index} has no run")
        _same_run(run_id, row["run_id"], f"Document {index}")
        selectors = row.get("covers") or []
        for selector in selectors:
            if not isinstance(selector, dict) or not selector or selector.keys() - _SELECTORS:
                raise WarningRegisterError(f"Document {index} has an unsupported selector")
        try:
            link, problem = relative_link(row.get("file"), row.get("page"), row.get("format")), None
        except ValueError as exc:
            link, problem = None, str(exc)
        result.append({
            **{key: row.get(key) for key in ("code", "name", "format", "file", "sheet", "page")},
            "link": link, "link_problem": problem, "covers": selectors,
        })
    return result


def _matches(entry: Mapping[str, Any], selector: Mapping[str, Any]) -> bool:
    for key, wanted in selector.items():
        actual = [row["source_path"] for row in entry["sources"]] if key == "source_path" else [entry[key]]
        if wanted is None or wanted not in actual:
            return False
    return True


def build_warning_register(
    *, run_id: Any, calc_results: Mapping[str, Any] | None = None, validation: Any = None,
    engineering_gaps: Mapping[str, Any] | None = None, documents: Sequence[Mapping[str, Any]] = (),
    spec_json: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Collect the warnings of one Run in a stable order. Equal inputs always give equal output."""
    run = str(run_id or "").strip()
    if not run:
        raise WarningRegisterError("A run identity is required")
    results = calc_results or {}
    _same_run(run, results.get("design_run_id"), "Calculation results")
    entries = list(_calculations({k: v for k, v in results.items() if k != "design_run_id"}))
    if validation is not None:
        if isinstance(validation, Mapping):
            _same_run(run, validation.get("run_id"), "Drawing set report")
        entries.extend(_drawing_set(validation))
    review: Mapping[str, Any] = {}
    if engineering_gaps is not None:
        review = engineering_gaps.get("evidence_review") or {}
        _same_run(run, engineering_gaps.get("run_id"), "Gap ledger")
        _same_run(run, review.get("run_id"), "Gap evidence")
        entries.extend(_gaps(engineering_gaps))
    files = _documents(documents, run)
    rows = []
    for entry in _merge(entries):
        entry["sources"].sort(key=_canonical)
        entry["description"] = _describe(entry["code"], entry["text"])
        entry["owners"] = list(gap_owner(entry["code"] or "")[0])
        linked = [{k: v for k, v in row.items() if k != "covers"} for row in files
                  if any(_matches(entry, selector) for selector in row["covers"])]
        entry["documents"] = sorted(linked, key=_canonical)
        entry["document_status"] = "LINKED" if linked else "NEEDS_SOURCE"
        entry["id"] = hashlib.sha256(_canonical([run, *(entry[key] for key in (
            "origin", "category", "severity", "code", "raw", "entity_id", "file_name"))]).encode()).hexdigest()[:16]
        rows.append(entry)
    rows.sort(key=lambda row: (SEVERITIES.index(row["severity"]), row["category"], row["code"] or "~", row["text"], row["id"]))
    # A fixture row asks the customer only while a product is still to be selected.
    codes = {row["code"] for row in rows if row["origin"] == "engineering_gaps" and (
        "fixtures" not in row or any("product" in point["missing"] for point in row["fixtures"]))}
    return {
        "schema": SCHEMA, "run_id": run, "status": STATUS,
        "counts": {
            "total": len(rows), "records": sum(len(row["sources"]) for row in rows),
            "by_severity": {level: sum(row["severity"] == level for row in rows) for level in SEVERITIES},
            "without_document": sum(row["document_status"] == "NEEDS_SOURCE" for row in rows),
            "resolved_preliminary": len(review.get("resolved") or ()),
        },
        "warnings": rows, "resolved": _plain(review.get("resolved") or []),
        "withheld": _plain(review.get("withheld") or {}),
        "questions": brief_questions(codes, spec_json) if spec_json is not None else [],
    }


def register_json(register: Mapping[str, Any]) -> bytes:
    return (json.dumps(register, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def _text(value: Any) -> str:
    return html.escape(str(value), quote=True) if value not in (None, "", []) else NO_DATA


def _row(row: Mapping[str, Any]) -> str:
    # The entity column already shows each fixture. The JSON register keeps the complete record.
    shown = {k: v for k, v in row["raw"].items() if k != "fixtures"} if isinstance(row["raw"], dict) else row["raw"]
    raw = shown if isinstance(shown, str) else json.dumps(shown, ensure_ascii=False, sort_keys=True)
    sources = "<br>".join(_text(" · ".join(filter(None, (s["location"], s["source_path"])))) for s in row["sources"])
    entities = [_text(row["entity_id"])] if row["entity_id"] else []
    for plane in row.get("roof_planes") or ():
        entities.append(" · ".join(_text(value) for value in (plane.get("label"), plane.get("roof_plane_id")) if value))
    for point in row.get("fixtures") or ():
        floor = f"ชั้น {point['floor_number']}" if point.get("floor_number") is not None else None
        model = f"รุ่น {point['model']}" if point.get("model") else None
        lacking = "ขาด " + ", ".join(map(missing_th, point["missing"]))
        entities.append(" · ".join(_text(value) for value in (
            point["display_id"], point.get("room_name"), floor, model, lacking) if value))
    places, links = [], []
    for doc in row["documents"]:
        page = f"หน้า {doc['page']}" if type(doc["page"]) is int else f"หน้า {NO_DATA}"
        label = " · ".join(str(v) for v in (doc["code"], doc["name"], doc["sheet"]) if v)
        places.append(_text(f"{label} · {page}" if label else page))
        links.append(f'<a href="{html.escape(doc["link"], quote=True)}">{_text(doc["file"])}</a>'
                     if doc["link"] else f"ไม่มีลิงก์ ({_text(doc['link_problem'])})")
    cells = (
        _text(row["code"]), _text(_SEVERITY_TH[row["severity"]] + (f" ({', '.join(row['severity_stated'])})"
                                                                 if row["severity_stated"] else "")),
        _text(_CATEGORY_TH.get(row["category"], row["category"])), _text(row["description"] or "ยังไม่มีคำแปล"),
        _text(raw), sources, "<br>".join(entities) or NO_DATA, "<br>".join(places) or NO_DATA, "<br>".join(links) or "ไม่มีลิงก์",
    )
    return f'<tr class="{row["severity"].lower()}">' + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"


def _table(headings: Sequence[str], rows: Iterable[str], widths: Sequence[int] = ()) -> str:
    head = "".join(f'<th scope="col">{html.escape(text)}</th>' for text in headings)
    columns = "".join(f'<col style="width:{width}%">' for width in widths)
    return (f'<div class="wide"><table><colgroup>{columns}</colgroup><thead><tr>{head}</tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table></div>")


def register_html(register: Mapping[str, Any]) -> bytes:
    """Render static Thai tables. The page has no script, remote file or network request."""
    counts = register["counts"]
    summary = " · ".join(f"{_SEVERITY_TH[level]} {counts['by_severity'][level]}" for level in SEVERITIES)
    parts = [
        "<h1>ทะเบียนคำเตือน</h1>", f"<p><strong>{html.escape(register['status'])}</strong></p>",
        f"<p>Run {_text(register['run_id'])}</p>",
        f"<p>คำเตือน {counts['total']} รายการ จาก {counts['records']} ตำแหน่ง · {summary} · "
        f"ยังไม่มีแหล่งเชื่อมเอกสาร {counts['without_document']}</p>",
        _table(_COLUMNS, map(_row, register["warnings"]), _WIDTHS) if register["warnings"] else "<p>ไม่พบคำเตือนในข้อมูลที่ส่งเข้ามา</p>",
    ]
    if register["resolved"]:
        parts.append("<h2>มีหลักฐานเบื้องต้นแล้ว</h2><p>ไม่ใช่การรับรองแบบ ปริมาณสั่งซื้อ หรือราคาโครงการ</p>")
        parts.append(_table(("รหัส", "หลักฐาน", "ค่าที่ใช้ไปก่อน", "ยังเหลือ"), (
            "<tr>" + "".join(f"<td>{cell}</td>" for cell in (
                _text(row["code"]), _text(row["basis"]),
                "<br>".join(_text(f"{a['status']} · {a['name']} = {a['value']} {a['unit']} · {a['source']} · {a['reason']}")
                            for a in row["assumptions"]) or NO_DATA, _text(row["remaining"]))) + "</tr>"
            for row in register["resolved"])))
    if register["questions"]:
        parts.append("<h2>คำถามที่ยังรอลูกค้า</h2>")
        parts.append(_table(("คำถาม", "ค่าที่ใช้ไปก่อน", "ที่มาและเหตุผล", "ช่องใน Brief", "รหัสที่เกี่ยวข้อง"), (
            "<tr>" + "".join(f"<td>{cell}</td>" for cell in (
                _text(row["question"]),
                _text(f"{row['assumption']['status']} · {row['assumption']['value']} {row['assumption']['unit']}".strip()
                      if row["assumption"]["value"] is not None else "ไม่มีค่าตั้งต้น"),
                _text(" · ".join(filter(None, (row["assumption"]["source"], row["assumption"]["reason"])))),
                _text(row["brief_path"] or "ยังไม่มีช่องรับข้อมูล"), _text(", ".join(row["codes"])))) + "</tr>"
            for row in register["questions"])))
    owners = sorted({owner for row in register["warnings"] if row["origin"] == "engineering_gaps" for owner in row["owners"]})
    if owners:
        parts.append("<h2>ผู้ให้ข้อมูลต่อ</h2><ul>" + "".join(
            f"<li>{html.escape(OWNER_TH[owner])}: " + ", ".join(sorted({
                _text(row["code"]) for row in register["warnings"]
                if row["origin"] == "engineering_gaps" and owner in row["owners"]})) + "</li>" for owner in owners) + "</ul>")
    style = ("body{font-family:Sarabun,'Noto Sans Thai',sans-serif;margin:24px;color:#1b2430;background:#fff}"
             ".wide{overflow-x:auto;margin-bottom:24px}"
             "table{border-collapse:collapse;table-layout:fixed;width:100%;min-width:1500px;font-size:14px}"
             "th,td{border:1px solid #b9c2cc;padding:6px 8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}"
             "th{background:#e9eef3;position:sticky;top:0}.fail td:nth-child(2),.error td:nth-child(2){font-weight:700;color:#a11}")
    return (
        '<!doctype html><html lang="th"><head><meta charset="utf-8">'
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; "
        "base-uri 'none'; form-action 'none'\">"
        f"<title>ทะเบียนคำเตือน</title><style>{style}</style></head><body>{''.join(parts)}</body></html>\n"
    ).encode()
