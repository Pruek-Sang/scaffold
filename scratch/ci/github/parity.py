"""Read back fixed pilot layouts from an explicitly selected, already deployed release."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from parity_api import LiveProject, ParityError

BASE = "b768876f687fa7fbfe7a5db0c7f6f308adae5337"
FINGERPRINT = "b12b912e49c75a6925a85598c1bb23b805356cef6f45ac500cdb7559b0f68363"
ENV = os.environ
PARTS = ("hip-left", "hip-right", "muji-right", "muji-left")


def require(value, name):
    if not value:
        raise ValueError(name)


def reason(exc):
    return exc.reason if isinstance(exc, ParityError) else type(exc).__name__


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf8")


def identity():
    current = {}
    for service in ("scaffold-gateway", "scaffold-web-portal", "scaffold-rag"):
        traffic = json.loads(subprocess.check_output([
            "gcloud", "run", "services", "describe", service, "--project", ENV["GCP_PROJECT_ID"],
            "--region", "asia-southeast1", "--format=json(status.traffic)"
        ], timeout=60))
        rows = [r for r in traffic["status"]["traffic"] if r.get("percent")]
        expected = service + "-gh-" + ENV["EXPECTED_BUILD"]
        require(len(rows) == 1 and rows[0]["revisionName"] == expected and rows[0]["percent"] == 100, "traffic")
        current[service] = expected
    return current


def rows(records, fields):
    return sorted([[r.get(k) for k in fields.split()] for r in records], key=lambda x: json.dumps(x, sort_keys=True))


def triangles(surfaces):
    require(surfaces and all(v and len(v) % 9 == 0 for v in surfaces.values()), "triangle buffer")
    return {material: Counter(tuple(v[i:i+9]) for i in range(0, len(v), 9))
            for material, v in surfaces.items()}


def compare_view(record, folder):
    case = record["case"]
    reference = Path("_reference_viewer")
    before = read(reference / (case + ".json"))
    after = read(folder / (case + ".json"))
    require(before["source"] == BASE and before["workflow"] == "50887852382" and before["attempt"] == "1"
            and before["hand"] == case and before["run"] == record["reference_run"], "viewer reference")
    require(all(after[k] == record[k] for k in ("project", "run", "spec")) and after["hand"] == case, "viewer run")
    checks = record["comparisons"]
    checks["camera"] = before["cameras"] == after["cameras"]
    checks["shots"] = after["shots"].keys() == before["shots"].keys()
    checks["picks"] = sorted(Counter(p["wall"] for p in before["picks"]).values()) == sorted(
        Counter(p["wall"] for p in after["picks"]).values())
    changed = record["changed_png"] = []
    for name, digest in before["shots"].items():
        filename = f"{case}-{name}.png"
        src = (reference / filename).read_bytes()
        require(sha256(src).hexdigest() == digest, "reference image")
        if name not in after["shots"]:
            continue
        dst = (folder / filename).read_bytes()
        require(sha256(dst).hexdigest() == after["shots"][name], "live image")
        checks["size_" + name] = src[16:24] == dst[16:24]
        if src != dst:
            changed.append(name)


def geometry(data):
    canvas, scene = data["canvas"], data["scene"]
    result = {"parking": scene["parking_side"]}
    for floor in canvas["floors"]:
        level = str(floor["floor_number"])
        result["rooms_" + level] = rows(floor["rooms"], "room_code name x y width length area_m2 room_type")
        result["walls_" + level] = rows(floor["wall_segments"],
            "start_x start_y end_x end_y thickness_m height_m wall_type_code is_exterior is_structural")
        walls = {wall["wall_segment_id"]: wall for wall in floor["wall_segments"]}
        openings = [dict(walls[op["wall_segment_id"]], **op) for op in floor["openings"]]
        result["openings_" + level] = rows(openings,
            "start_x start_y end_x end_y opening_type opening_subtype width_m height_m sill_height_m "
            "position_along_wall_m swing_direction swing_side")
    layers = scene["layers"]
    for k in ("power", "lighting"):
        result[k] = rows(layers[k], "type circuit_id x_m y_m z_m mounting_height_m equipment_model")
    result["pipes"] = rows(layers["xyz"], "system dn_mm outer_diameter_mm length_m material slope points")
    result["pipe_pairs"] = {k: scene["pipe_route_review"][k] for k in ("pipe_pairs", "leg_pairs", "clashes")}
    result["mesh"] = triangles(scene["surfaces"])
    return result


def compare(row, baseline, out, report):
    case = row["case"]
    reference = read(baseline / f"viewer-{case}.json")
    require(reference["source"] == BASE and reference["case"] == case, "reference")
    run = row["run"]
    require(row["canvas"]["run_id"] == row["scene"]["lineage"]["design_run_id"] == run, "lineage")
    review = row["boq"]["review"]
    snap = row["design"]["input_snapshot"]
    budget = snap["boq_budget"]
    report["inputs"] = {
        "panel_profile": (snap.get("preliminary_basis") or {}).get("panel_profile"),
        "auto_panel": snap.get("auto_panel"),
        "price_origin": snap.get("preliminary_price_origin"),
        "reference_rows": len(snap.get("preliminary_price_rows") or {}),
        "budget_origin": snap.get("budget_price_origin"),
        "standard_profile": row["design"].get("standard_profile_id"),
        "project_book": row["design"]["price_book_id"],
    }
    electrical = row["calculations"]["electrical"]
    save(out / f"viewer-{case}.json", {k: row[k] for k in ("project", "spec", "run", "canvas", "scene", "promotion")})
    save(out / f"budget-{case}.json", budget)
    save(out / f"illuminance-{case}.json", electrical["lighting_review"])
    save(out / f"scope-{case}.json", {k: review[k] for k in ("prices", "pending", "scope", "priced_total_thb", "subtotal_thb")})
    actual = geometry(row)
    expected = geometry(reference)
    checks = report["comparisons"]
    for k in actual.keys() | expected.keys():
        checks[k] = k in actual and k in expected and actual[k] == expected[k]
    specs = read(baseline / f"scope-{case}.json")
    money = read(baseline / f"budget-{case}.json")
    require(money["run"] == specs["run"] == reference["canvas"]["run_id"], "baseline run")
    report["reference_run"] = money["run"]
    for key in ("region", "status", "payable", "vat_thb", "subtotal_thb", "budget_total_thb",
                "project_total_thb", "project_subtotal_thb", "vat_included_base_thb"):
        checks[key] = budget[key] == money[key]
    checks["frozen_estimate"] = budget == row["boq"]["provisional_estimate"] == review["boq_budget"] and budget["run"] == run
    item_fields = "code name quantity unit status group unit_price_thb total_price_thb vat_basis"
    checks["budget_items"] = rows(budget["items"], item_fields) == rows(money["items"], item_fields)
    checks["price_scope"] = rows(review["scope"], "name status quantity unit amount") == rows(specs["scope"], "name status quantity unit amount")
    checks["pricing"] = (not review["conflicts"] and not review["unmatched_ids"]
                         and len(review["prices"]) == len(specs["prices"])
                         and review["priced_total_thb"] == specs["priced_total_thb"])
    fields = ("longest_m", "conduit_m", "wire_m", "peak_conductors")
    measured = {c["circuit_id"]: {k: c["branch_route"][k] for k in fields} for c in electrical["circuits"]}
    save(out / f"branches-{case}.json", measured)
    checks["branch_lengths"] = measured == read(baseline / f"branches-{case}.json")
    lighting = read(baseline / f"illuminance-{case}.json")
    zones = "status room_type area_m2 mean_lux target_lux floor_number minimum_sample_lux"
    checks["illumination"] = rows(electrical["lighting_review"]["zones"], zones) == rows(lighting["zones"], zones)
    if case.startswith("hip"):
        stairs = snap["hip_stair_clearance"]
        save(out / f"headroom-{case}.json", stairs)
        headroom = read(baseline / f"headroom-{case}.json")
        checks["stairs"] = all(stairs[k] == headroom[k] for k in ("status", "measured_mm", "minimum_mm", "gaps", "limits"))
    if "swap" in case or "back" in case:
        checks["promotion"] = all(row["promotion"][k] == reference["promotion"][k] for k in ("status", "gate_status"))
    report["budget_thb"] = budget["budget_total_thb"]


def doc_signature(code, data):
    if data.startswith(b"%PDF"):
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            text = [" ".join(p.get_text().split()) for p in pdf]
            require(all(text), "empty page")
            result = [len(text)]
            if code == "PUMP-CALC":
                for label in ("Waste branch", "Soil stack"):
                    result.append(re.search(r"1:[0-9.]+", text[1].split(label, 1)[1]).group())
            if code == "OWNER-SUMMARY":
                result.append(re.findall(r"[0-9,]+\.\d{2}", text[2]))
            if code == "A6":
                result.append([re.findall(r"(?:Stair headroom [0-9.]+|[0-9.]+ UNRATED)", t) for t in text])
            return result
    if data.startswith(b"PK"):
        from openpyxl import load_workbook
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            return [(s.title, s.max_row, s.max_column) for s in book]
        finally:
            book.close()
    if code == "BIM-MODEL":
        require(b"ISO-10303-21;" in data and b"END-ISO-10303-21;" in data, "IFC")
        return dict(Counter(re.findall(r"=\s*(IFC[A-Z0-9_]+)\(", data.decode("utf8"))))
    require(code == "AUTOLISP" and len(data) > 100, "unexpected document")
    return True


def documents(client, row, baseline, out, result):
    case = row["case"]
    prefix = f"document-{case}-"
    paths = sorted((p for p in baseline.glob(prefix + "*") if p.suffix in (".pdf", ".xlsx", ".ifc", ".lsp")),
                   key=lambda p: (p.stem.endswith("-A-00"), p.name))
    require(len(paths) == 31, "baseline documents")
    rows = client.prepare_documents(row["run"], [ref.stem.removeprefix(prefix) for ref in paths])
    for ref in paths:
        code = ref.stem.removeprefix(prefix)
        detail = result["documents"][code] = {"match": False}
        try:
            data = client.download(code, rows[code], ref.suffix[1:])
            (out / ref.name).write_bytes(data)
            detail.update(sha256=sha256(data).hexdigest(), size=len(data))
            actual = doc_signature(code, data)
            expected = doc_signature(code, ref.read_bytes())
            detail.update(actual=actual, expected=expected, match=actual == expected)
        except ParityError:
            raise
        except Exception as exc:
            detail["error"] = reason(exc)
            detail["stage"] = client.stage


def main():
    require(ENV.get("GITHUB_WORKFLOW_REF") == "Pruek-Sang/scaffold/.github/workflows/parity.yml@refs/heads/main"
            and ENV.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and ENV.get("GITHUB_JOB") == "production"
            and ENV.get("RUNNER_ENVIRONMENT") == "github-hosted" and ENV["RELEASE_MODE"] == "live", "host")
    part, case = int(ENV["PARITY_PART"]), ENV["PARITY_CASE"]
    require(part in range(4) and PARTS[part] == case, "case")
    family, hand = case.split("-")
    out = Path(ENV["RUNNER_TEMP"]) / "comparison"
    out.mkdir()
    report = dict(case=case, workflow=ENV["GITHUB_RUN_ID"], attempt=ENV["GITHUB_RUN_ATTEMPT"],
                  release=ENV["EXPECTED_BUILD"], revision=ENV["EXPECTED_REVISION"], baseline=50887852382,
                  status="INCOMPLETE", stage="verify", cases=[], errors=[])
    path = out / "report.json"
    save(path, report)
    client = LiveProject(family, hand)
    baseline = Path("_baseline/matrix/fast") / str(part)
    browser = []
    try:
        proof = read(Path("_cb_live_report/full-receipt.json"))
        ident = read(baseline / "identity.json")
        require(ident["sha"] == proof["revision"] == BASE and ident["source_sha256"] == proof["source_sha256"] == FINGERPRINT
                and ident["index"] == part and ident["mode"] == "fast" and str(ident["workflow"]) == str(proof["workflow"]) == "50887852382"
                and str(ident["attempt"]) == str(proof["attempt"]) == "1", "baseline binding")
        report["traffic"] = identity()
        report["stage"] = "create"
        time.sleep(part * 8)
        with client:
            try:
                for row in client.versions():
                    name = row["case"]
                    record = {k: row[k] for k in ("case", "project", "run", "spec")}
                    browser.append({**record, "scene": row["scene"], "canvas": row["canvas"]})
                    record.update(comparisons={}, documents={}, promotion=(row["promotion"] or {}).get("status"))
                    report["cases"].append(record)
                    for label, operation in (("artifacts", lambda: compare(row, baseline, out, record)),
                                             ("documents", lambda: documents(client, row, baseline, out, record))):
                        report["stage"] = label
                        save(path, report)
                        try:
                            operation()
                        except ParityError:
                            raise
                        except Exception as exc:
                            report["errors"].append([label, reason(exc)])
                    report["stage"] = "advance"
                    save(path, report)
            except Exception as exc:
                report["errors"].append([client.stage, reason(exc)])
                if isinstance(exc, ParityError):
                    raise
            if browser:
                report["stage"] = "browser"
                save(path, report)
                with tempfile.TemporaryDirectory() as folder:
                    source = Path(folder) / "cases.json"
                    save(source, browser)
                    environment = {k: v for k, v in ENV.items() if k.startswith("GITHUB_") or k in (
                        "PATH", "HOME", "NODE_PATH", "RUNNER_ENVIRONMENT", "LIVE_FRONTEND_URL", "SMOKE_SEED_PASSWORD")}
                    result = subprocess.run(["node", "scratch/ci/github/parity_browser.cjs", str(source), str(out / "viewer")],
                                            timeout=1000, env=environment)
                    report["browser_exit"] = result.returncode
                for record in report["cases"]:
                    try:
                        compare_view(record, out / "viewer")
                    except Exception as exc:
                        report["errors"].append([record["case"] + "_viewer", reason(exc)])
        report["stage"] = "verify traffic"
        require(identity() == report["traffic"], "release changed")
        expected = [family + suffix + "-" + hand for suffix in ("", "swap", "back")]
        require([r["case"] for r in browser] == expected and len({r["run"] for r in browser}) == 3, "history")
        require(not report["errors"] and report["browser_exit"] == 0 and client.archived, "incomplete")
        for record in report["cases"]:
            view = read(out / "viewer" / (record["case"] + ".json"))
            require(view["status"] == "PASS" and view["run"] == record["run"]
                    and len(view["shots"]) == (18 if family == "hip" else 17), "viewer")
            require(record["comparisons"] and all(record["comparisons"].values()), "values")
            require(len(record["documents"]) == 31 and all(d["match"] for d in record["documents"].values()), "documents")
        report.update(stage="complete", status="CHECKED")
    except Exception as exc:
        report["errors"].append([client.stage if isinstance(exc, ParityError) else report["stage"], reason(exc)])
    finally:
        report["archived"] = client.archived
        save(path, report)
        with open(ENV["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as stream:
            print(case, len(report["cases"]), "of 3 revisions", report["status"], "archived", client.archived, file=stream)
    return int(report["status"] != "CHECKED")


if __name__ == "__main__":
    raise SystemExit(main())
