"""Walk one pilot house through V1, V2 and V3 on a server with the limits of the test web."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import httpx

from parity_api import LiveProject, ParityError

API = "http://127.0.0.1:8000"
CONTAINER = "web-limits-gateway"
SPEED = Path(__file__).with_name("machine_speed.py")
FRAME = re.compile(r"^\s+(\S+) \((?:.*/)?((?:app|ezdxf|pymupdf|matplotlib|shapely|reportlab)[^)]*:\d+)\)")


class LocalProject(LiveProject):
    """The same requests as the live check, on a disposable database with a throwaway account."""

    def __enter__(self):
        self._check(os.getenv("GITHUB_ACTIONS") == "true", "invalid_context")
        self._login = {"email": f"limits-{uuid4()}@scaffold-ci.example.com", "password": f"{uuid4()}!aA9"}
        self._client = httpx.Client(base_url=API, trust_env=False, follow_redirects=False)
        response = self._client.post("/api/v1/auth/register", json={**self._login, "display_name": "Web limits"})
        self._check(response.status_code == 201, f"register_{response.status_code}")
        self._owner = self.get("/me")["id"]
        created = self._post("/projects", {"owner_id": self._owner, "code": self._code, "name": self._name},
                             status=201, timeout=60)
        self.project, self._base = created["id"], f"/projects/{created['id']}"
        return self

    def __exit__(self, *_):
        self._close()

    def authorize(self):
        if time.monotonic() >= self._expires:
            auth = self._json(self._request("POST", "/auth/login", login=True, body=self._login))
            self._token, self._expires = auth["access_token"], time.monotonic() + max(1, auth["expires_in"] - 90)
        return self._token


class Watch(threading.Thread):
    """Sample the server's memory. Keep code locations and numbers only."""

    def __init__(self, stacks):
        super().__init__(daemon=True)
        self.stacks, self.done, self.samples = stacks, threading.Event(), []

    def run(self):
        start = time.monotonic()
        while not self.done.wait(1.5):
            state = subprocess.run(
                ["docker", "inspect", CONTAINER, "--format", "{{.State.Pid}} {{.RestartCount}}"],
                capture_output=True, text=True, check=False).stdout.split()
            try:
                status = Path(f"/proc/{state[0]}/status").read_text()
                memory = int(re.search(r"VmRSS:\s+(\d+)", status)[1]) // 1024
            except (OSError, IndexError, TypeError):
                memory = None
            row = {"s": round(time.monotonic() - start, 1), "mib": memory, "restarts": state[1:] and int(state[1])}
            if self.stacks and memory:
                dump = subprocess.run(["sudo", self.stacks, "dump", "--nonblocking", "--pid", state[0]],
                                      capture_output=True, encoding="utf-8", errors="replace", check=False).stdout
                block = next((b for b in dump.split("\nThread ") if "export-render" in b[:200]), "")
                found = [FRAME.match(line) for line in block.splitlines()]
                row["at"] = [f"{m[1]} {m[2]}" for m in found if m][:14]
            self.samples.append(row)

    def report(self):
        """The highest sample of each generator and every sample just before a restart."""
        peaks, before = {}, []
        for index, row in enumerate(self.samples):
            owner = next((f for f in reversed(row.get("at", [])) if "/generators/" in f), "outside a generator")
            if row["mib"] and row["mib"] > peaks.get(owner, {"mib": 0})["mib"]:
                peaks[owner] = row
            if index and row["restarts"] != self.samples[index - 1]["restarts"]:
                before.append(self.samples[max(0, index - 12):index + 1])
        return {"restarts": self.samples[-1]["restarts"] if self.samples else None,
                "peak_mib": max((r["mib"] or 0 for r in self.samples), default=0),
                "peaks": sorted(peaks.values(), key=lambda r: -r["mib"])[:12], "before_restart": before}


# One HIP drawing package took 101 s here and up to 367 s on Cloud Run with the same two processors
# (29 Dec 2026). The gateway cuts a request at 900 s. Stop below that, for a site in use.
CLOUD_RUN_FACTOR = 3.6
GATEWAY_TIMEOUT = 900
DOCUMENT_LIMIT = 0.72 * GATEWAY_TIMEOUT / CLOUD_RUN_FACTOR
# GitHub lends machines of different speed: the same code took 98 to 186 s for that package. So the
# limit holds for the machine of the 101 s, where the fixed work of machine_speed.py takes this long.
# In Actions run 52657957344 a HIP package took 22 to 27 times the fixed work on five machines, and 52 to
# 55 times when it was drawn twice. The limit is 45 times.
REFERENCE_SECONDS = 4.0
# A slower machine than any seen so far explains nothing. Then the limit stops growing.
MAX_SLOWDOWN = 2.5


def machine_seconds():
    """Time the fixed work with the processors of the gateway, while it makes no document."""
    done = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "python", "-"], input=SPEED.read_text(encoding="utf8"),
        capture_output=True, text=True, check=True, timeout=120)
    return float(done.stdout)


def document_seconds(issued):
    """The time of each document, from the save times of one batch. The first has no start."""
    rows = sorted((datetime.fromisoformat(row["exported_at"]), code) for code, row in issued.items())
    return {code: round((done - before).total_seconds(), 1) for (before, _), (done, code) in zip(rows, rows[1:])}


def slow_findings(seconds, machine):
    """Compare each document with the limit for a machine that needs ``machine`` seconds for the fixed work."""
    slowdown = machine / REFERENCE_SECONDS
    limit = DOCUMENT_LIMIT * min(slowdown, MAX_SLOWDOWN)
    found = [f"{code} took {value:.0f} s, limit {limit:.0f} s on a machine at {slowdown:.2f} of the reference time"
             for code, value in seconds.items() if value > limit]
    return found if "FLR-PLAN-DXF" in seconds else [*found, "FLR-PLAN-DXF was not timed"]


def foundation_findings(folder):
    """What the issued documents say about the foundations. The web uses soft soil and piles."""
    import pymupdf

    text = {}
    for code in ("STR-CALC", "C4", "X2"):
        with pymupdf.open(folder / f"{code}.pdf") as document:
            text[code] = " ".join(" ".join(page.get_text().split()) for page in document)
    found = [f"{code} has no pile cap" for code in ("STR-CALC", "C4") if "piles (u=" not in text[code]]
    found += [f"{code} marks a pile cap" for code in ("STR-CALC", "C4") if re.search(r"piles \(u=[\d.]+\) CHECK", text[code])]
    found += [f"{code} pile use {use}" for code in ("STR-CALC", "C4")
              for use in re.findall(r"piles \(u=([\d.]+)\)", text[code]) if float(use) > 1]
    if "(Foundation Design) PASS" not in text["X2"]:
        found.append("X2 foundation check did not pass")
    return found


def printed_labels(page):
    """Join wrapped lines in a label, never unrelated dimensions on a drawing."""
    for block in page.get_text("dict", flags=0)["blocks"]:
        last = None
        label = ""
        for line in block.get("lines", ()):
            box = line["bbox"]
            horizontal = line["dir"] == (1.0, 0.0)
            if last and horizontal and box[1] > last[1] and (
                abs(box[0] - last[0]) < 2 or abs(box[2] - last[2]) < 2
                or abs(box[0] + box[2] - last[0] - last[2]) < 4
            ):
                label += "".join(span["text"] for span in line["spans"])
            else:
                if label:
                    yield label
                label = "".join(span["text"] for span in line["spans"])
            last = box if horizontal else None
        if label:
            yield label


def reader_findings(folder):
    """Inspect issued pages and visible cells, keeping exact source keys available for audit."""
    import openpyxl
    import pymupdf

    opaque = re.compile(r"(?i)(?<![a-f0-9])(?:[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}|[a-f0-9]{32,})(?![a-f0-9])")
    broken = re.compile(r"\ufffd|\u25a1|à¸|à¹|â€|\?{3,}|#{4,}")
    technical = re.compile(r"^(?:support:|fitting:|PRELIMINARY_CALCULATED$)|\b(?:th-|obec-)[a-z0-9-]+-v\d+\b")
    issues = []
    pages = cells = 0
    for path in sorted(folder.glob("*.pdf")):
        with pymupdf.open(path) as pdf:
            for page in pdf:
                pages += 1
                text = page.get_text()
                location = f"{path.stem} p{page.number + 1}"
                if opaque.search(text) or any(opaque.search(label) for label in printed_labels(page)):
                    issues.append(location + " long id")
                if broken.search(text) or any(
                    glyph == 0 and code >= 0 and not chr(code).isspace()
                    for span in page.get_texttrace() for code, glyph, *_ in span["chars"]
                ):
                    issues.append(location + " missing or invalid glyph")
    for path in sorted(folder.glob("*.xlsx")):
        book = openpyxl.load_workbook(path, data_only=True)
        try:
            if book["metadata"].sheet_state == "visible":
                issues.append(path.stem + " visible metadata")
            if path.stem == "BOQ-SAN":
                source = {r[0]: r[1] for r in book["metadata"].values if r[0]}
                points = {}
                for title in ("S09 จุดตรวจช่อง", "S09 ออกแบบพื้น", "S09 ปลอกผนัง"):
                    if title not in book.sheetnames:
                        continue
                    for cell, route in book[title].iter_rows(min_row=4, max_col=2):
                        if cell.value == route.value == "ER-1":  # Existing electrical riser mark.
                            continue
                        key = source.get(f"source:{title}!{cell.coordinate}", "")
                        if not (key.startswith(str(route.value) + "@") and re.fullmatch(r"S09-\d{3,}", str(cell.value))
                                and points.setdefault(cell.value, key) == key):
                            issues.append(f"{title}!{cell.coordinate} source mismatch")
                if not points or len(set(points.values())) != len(points):
                    issues.append("S09 reference inventory")
            for sheet in book:
                if sheet.sheet_state != "visible":
                    continue
                hidden = {col for dim in sheet.column_dimensions.values() if dim.hidden
                          for col in range(dim.min, dim.max + 1)}
                for row in sheet:
                    for cell in row:
                        if cell.column in hidden or not isinstance(cell.value, str):
                            continue
                        if cell.row in sheet.row_dimensions and sheet.row_dimensions[cell.row].hidden:
                            continue
                        cells += 1
                        if (opaque.search(cell.value) or broken.search(cell.value) or technical.search(cell.value)
                                or cell.data_type == "e"):
                            issues.append(f"{path.stem} {sheet.title}!{cell.coordinate}")
        finally:
            book.close()
    return {"pages": pages, "text_cells": cells, "issues": issues}


def panel_findings(folder):
    """The main panel needs its own floor space, clear of every door that swings."""
    import zipfile

    with zipfile.ZipFile(folder / "FLR-PLAN-DXF.zip") as archive:
        pending, panels = [json.loads(archive.read("proofs/drawing_set_model.json"))], []
        while pending:
            row = pending.pop()
            if isinstance(row, dict):
                panels += [row] if isinstance(row.get("placement_review"), dict) else []
                pending.extend(row.values())
            elif isinstance(row, list):
                pending.extend(row)
    if not panels:
        return ["No reviewed panel in the drawing set"]
    return sorted({f"{panel.get('panel_id')} {panel['placement_review']['status']} "
                   f"{panel['placement_review'].get('obstacles')}" for panel in panels
                   if panel["placement_review"]["status"] != "plan_screened"})


def dwg_findings(folder):
    """Each DXF needs a DWG copy that the server reopened with the same content."""
    import zipfile

    with zipfile.ZipFile(folder / "FLR-PLAN-DXF.zip") as archive:
        names = archive.namelist()
        drawings = {Path(name).stem for name in names if name.lower().endswith(".dxf")}
        copies = {Path(name).stem for name in names if name.startswith("native/") and name.endswith(".dwg")}
        trace = json.loads(archive.read("native/trace.json")) if "native/trace.json" in names else []
    return sorted([f"{row['file']} {row.get('reason')}" for row in trace if row["status"] != "REOPENED"]
                  + [f"{name} has no DWG copy" for name in drawings - copies])


def optional_findings(house, run):
    """The page adds optional work to a finished run. Read its workbook as a customer receives it."""
    from openpyxl import load_workbook

    house.stage = "optional_work"
    context = house.get(f"/design-runs/{run}/boq?include_review=true")["review"]["optional_scope"]
    draft = {key: context[key] for key in ("project_id", "spec_id", "run_id", "edition")}
    draft["rows"] = [{"code": "FENCE", "decision": "SKIP"}, {"code": "GATE"}]
    review = house._post(f"/design-runs/{run}/boq/optional", draft)
    data = house._request("POST", f"/design-runs/{run}/boq/optional?workbook=true", body=draft, timeout=180).content
    states = {row["code"]: row["status"] for row in review["rows"]}
    found = [] if states.get("FENCE") == "SKIP" and states.get("GATE") == "PENDING" else ["wrong decisions"]
    if review["combined_total_thb"] != review["base_total_thb"]:
        found.append("skipped work changed the total")
    book = load_workbook(io.BytesIO(data))
    if run not in str(book.worksheets[0]["A1"].value) or "งานเพิ่ม" not in book.sheetnames:
        found.append("workbook does not name its run and work")
    return found


def main(family, hand, out):
    watch = Watch(os.getenv("PY_SPY"))
    watch.start()
    result = {"case": f"{family}-{hand}", "versions": []}
    Path(out).mkdir(parents=True, exist_ok=True)
    try:
        with LocalProject(family, hand) as house:
            codes = ("FLR-PLAN-DXF", "FLR-PLAN-PDF", "A-12", "A-00")
            for row in house.versions():
                started, promotion = time.monotonic(), row["promotion"] or {}
                before = machine_seconds()
                issued = house.prepare_documents(row["run"], codes)
                times, machine = document_seconds(issued), [before, machine_seconds()]
                result["versions"].append({
                    "case": row["case"], "documents": len(issued), "seconds": round(time.monotonic() - started),
                    "cad_seconds": times.get("FLR-PLAN-DXF"), "machine_seconds": machine,
                    "slow": slow_findings(times, sum(machine) / 2),
                    "promotion": promotion.get("status"), "gate_status": promotion.get("gate_status"),
                    "open": {g["code"]: g["problems"] for g in promotion.get("gates", []) if g["status"] != "PASS"}})
                # These use the web's soil, panel and price tables, which the other CI houses do not.
                folder = Path(out) / row["case"]
                folder.mkdir()
                for code, record in issued.items():
                    extension = record["file_format"]
                    (folder / f"{code}.{extension}").write_bytes(house.download(code, record, extension))
                result["versions"][-1].update(foundations=foundation_findings(folder),
                                               panel=panel_findings(folder), dwg=dwg_findings(folder),
                                               reading=reader_findings(folder),
                                               optional=optional_findings(house, row["run"]))
    except ParityError as exc:
        result["stopped"] = str(exc)
    except Exception as exc:  # Only the type is safe on a public log.
        result["stopped"] = type(exc).__name__
    watch.done.set()
    watch.join(20)
    result["memory"] = watch.report()
    (Path(out) / "samples.json").write_text(json.dumps(watch.samples), encoding="utf8")
    (Path(out) / "result.json").write_text(json.dumps(result, indent=1), encoding="utf8")
    print(json.dumps(result, indent=1))
    promoted = [v["promotion"] for v in result["versions"]] == [None, "promoted", "promoted"]
    checks = ("foundations", "panel", "dwg", "optional", "slow")
    sound = all(all(v.get(name) == [] for name in checks) and v["reading"]["pages"] > 0
                and v["reading"]["text_cells"] > 0 and not v["reading"]["issues"] for v in result["versions"])
    return 0 if promoted and sound and "stopped" not in result and result["memory"]["restarts"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:4]))
