"""Fail-closed production comparison contracts. No network requests."""
from datetime import UTC, datetime, timedelta
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4
import xml.etree.ElementTree as ET
import zipfile

import pytest
import yaml

import parity
from export_batch import issued_exports
from parity_api import LiveProject, ParityError, _pilot


def test_production_comparison_is_manual_private_and_bound():
    config = yaml.safe_load(Path(__file__).parents[3].joinpath(".github/workflows/parity.yml").read_text(encoding="utf8"))
    assert set(config[True]) == {"workflow_dispatch"}
    assert config["permissions"] == {"actions": "read", "contents": "read"}
    assert "refs/heads/main" in config["jobs"]["verify"]["if"]
    job = config["jobs"]["production"]
    assert job["strategy"]["max-parallel"] == 2
    assert job["needs"] == "verify" and job["environment"] == "production"
    assert job["env"]["RELEASE_MODE"] == "live"
    assert tuple(r["case"] for r in job["strategy"]["matrix"]["include"]) == parity.PARTS
    actions = str(job["steps"])
    assert "upload-artifact" not in actions and "publish.sh" not in actions
    assert "--if-generation-match=0" in actions


@pytest.mark.parametrize("name", parity.PARTS)
def test_parity_rejects_local_or_branch_execution(name, monkeypatch):
    family, hand = name.split("-")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/worker/claude/invalid")
    with pytest.raises(ParityError, match="invalid_context"):
        with LiveProject(family, hand):
            pytest.fail("Worker must never access production")
    payload = _pilot(family == "hip", hand == "right")
    assert payload["pilot_layout"]["mirror_x"] == (hand == "right")
    assert payload["pilot_layout"]["frame_study"] == "fixed-frame-1217-v1"
    assert payload["pilot_layout"]["footprint_depth_m"] == (11.0 if family == "hip" else 10.5)


def test_bad_document_is_rejected():
    with pytest.raises(ValueError):
        parity.doc_signature("PUMP-CALC", b"<html>not a PDF</html>")


def test_equal_triangle_counts_do_not_hide_moved_faces_or_material_changes():
    a, b = list(range(9)), list(range(1, 10))
    reference = parity.triangles({"glass": a+b})
    assert reference == parity.triangles({"glass": b+a})
    assert reference != parity.triangles({"glass": a+a})
    assert reference != parity.triangles({"frame": a+b})
    with pytest.raises(ValueError):
        parity.triangles({"glass": a[:-1]})

@pytest.mark.parametrize("error,code", [
    ("Reference price rows changed since the source run", "price_reference_changed"),
    ("private detail", "incomplete_run"),
])
def test_failed_layout_commit_exposes_only_local_codes(monkeypatch, error, code):
    project = LiveProject("muji", "left")
    project._base = "/projects/test"
    replies = iter([{"status": "FEASIBLE", "draft_id": "draft", "source_fingerprint": "fingerprint"},
                    {"source_spec_id": "source", "run_status": "not_created", "run_error": error}])
    monkeypatch.setattr(project, "_post", lambda *args, **kwargs: next(replies))
    with pytest.raises(ParityError) as caught:
        project._swap("source", "run")
    assert caught.value.stage == "layout_commit" and caught.value.reason == code
    assert error not in str(caught.value)


@pytest.mark.parametrize("reuse", [False, True])
def test_complete_revision_downloads_all_files_with_at_most_one_generation(monkeypatch, reuse):
    project = LiveProject("hip", "left")
    run, batch = str(uuid4()), str(uuid4())
    project._runs.add(run)
    root = f"/design-runs/{run}/exports"
    rows = [dict(document_code=f"D-{i}", file_size_bytes=3, file_format="pdf",
                 batch_id=batch, id=str(uuid4())) for i in range(31)]
    calls = []
    replies = {root: rows if reuse else [], root + "?batch_id=" + batch: rows,
               root + "/batches/" + batch: dict(batch_id=batch, status="completed", failed_codes=[])}

    def post(path, status):
        calls.append(path)
        assert path == root and status == 202
        return dict(design_run_id=run, batch_id=batch, document_count=31, status="processing")

    def request(method, path, timeout):
        assert method == "GET"
        calls.append(path)
        return SimpleNamespace(content=b"pdf")

    monkeypatch.setattr(project, "get", replies.__getitem__)
    monkeypatch.setattr(project, "_post", post)
    monkeypatch.setattr(project, "_request", request)
    records = project.prepare_documents(run, [r["document_code"] for r in rows])
    assert all(project.download(code, row, "pdf") == b"pdf" for code, row in records.items())
    assert calls == ([] if reuse else [root]) + [f"/exports/{r['id']}/download" for r in rows]


@pytest.mark.asyncio
async def test_failed_export_names_the_run_and_affected_document_without_retry():
    run, batch = str(uuid4()), str(uuid4())

    async def get(path):
        if "/batches/" in path:
            return dict(batch_id=batch, status="processing", failed_codes=["FLR-PLAN-DXF", "private detail"])
        return [dict(batch_id=batch)]

    with pytest.raises(ValueError) as problem:
        await issued_exports(run, ["FLR-PLAN-DXF", "A-11"], get=get, start=pytest.fail, pause=pytest.fail)
    message = str(problem.value)
    assert run in message and batch in message and "FLR-PLAN-DXF" in message
    assert "private detail" not in message and "A-11" not in message


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["partial", "duplicate", "other", "failed", "expired", "timeout", "mixed", "size"])
async def test_bad_issued_batch_never_falls_back_to_regeneration(fault):
    run, batch = str(uuid4()), str(uuid4())
    row = dict(document_code="A", file_size_bytes=3, file_format="pdf", batch_id=batch, id=str(uuid4()))
    second = {**row, "id": str(uuid4()), "document_code": "B"}
    state = dict(status="completed", failed_codes=[], batch_id=batch)
    rows = [row, second]
    if fault == "partial":
        rows.pop()
    if fault == "duplicate":
        second["id"] = row["id"]
    if fault == "other":
        state["batch_id"] = str(uuid4())
    if fault == "mixed":
        second["batch_id"] = str(uuid4())
    if fault == "size":
        second["file_size_bytes"] = 0
    if fault in ("failed", "expired", "timeout"):
        state["status"] = "processing" if fault == "timeout" else fault

    async def get(path):
        return state if "/batches/" in path else rows

    async def pause(delay):
        assert 0 < delay <= 12

    with pytest.raises(TimeoutError if fault == "timeout" else ValueError):
        await issued_exports(run, ["A", "B"], get=get, start=pytest.fail, pause=pause)


def test_test_jobs_cannot_use_hosted_database_or_implicitly_run_live():
    workflows = Path(__file__).parents[3] / ".github/workflows"
    nightly = yaml.safe_load((workflows / "ci-nightly.yml").read_text(encoding="utf8"))
    for name in ("isolated-regression", "nlp-comprehensive"):
        job = nightly["jobs"][name]
        assert job["services"]["postgres"]["env"]["POSTGRES_DB"] == "scaffold_ci"
        assert "secrets." not in str(job) and "continue-on-error" not in str(job)
    for name, job in (("parity", "verify"), ("scaffold", "verify-source"),
                      ("nightly-rag-eval", "golden-eval"), ("live-smoke-fast", None)):
        config = yaml.safe_load((workflows / f"{name}.yml").read_text(encoding="utf8"))
        assert config[True]["workflow_dispatch"]["inputs"]["confirm_production"]["default"] is False
        guard = str(config["jobs"][job or next(iter(config["jobs"]))]["steps"])
        assert "inputs.confirm_production" in guard and 'test "$CONFIRM_PRODUCTION" = true' in guard


def _live_audit(monkeypatch):
    path = Path(__file__).parents[3] / "src/deploy/cloudbuild/run_live_27_audit.py"
    spec = importlib.util.spec_from_file_location("live_audit_under_test", path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def _issue(audit, *, status="completed", failed=(), drop=(), foreign=()):
    """Drive the audit against recorded answers of the document API."""
    root, batch, posts, now = "/api/v1/design-runs/run/exports", str(uuid4()), [], [0.0]
    states = iter(["processing", status])

    def request(method, path, *, token, timeout):
        posts.append((method, path))
        if path == f"{root}/A2":
            return 200, json.dumps({"id": "single", "metadata": {"gaps": ["GAP"]}}).encode(), {}
        return 202, json.dumps({"batch_id": batch}).encode(), {}

    def probe(name, path, token):
        if name == "batch_status":
            assert path == f"{root}/batches/{batch}"
            state = next(states, status)
            return 200, json.dumps({"status": state, "failed_codes": [] if state == "processing" else list(failed)}).encode()
        if name == "list_exports" and "batch_id" in path:
            assert path == f"{root}?batch_id={batch}"
            # CAD takes 200 of the seconds and the index follows it, as in the real batch.
            done = {"FLR-PLAN-DXF": "2026-01-01T00:04:00+00:00", "A-00": "2026-01-01T00:04:10+00:00"}
            rows = [{"id": str(uuid4()), "document_code": code, "file_size_bytes": 1,
                     "exported_at": done.get(code, "2026-01-01T00:00:40+00:00"),
                     "batch_id": "other" if code in foreign else batch}
                    for code in (*audit.EXPECTED_CODES, "FLR-PLAN-DXF") if code not in (*drop, *failed)]
            return 200, json.dumps(rows).encode()
        return 200, b"[]"

    def pause(seconds):
        now[0] += seconds

    issued = audit.issue_documents(SimpleNamespace(request=request), root, lambda: "token", probe, 30.0,
                                   clock=lambda: now[0], pause=pause)
    return issued, posts, root


def test_live_audit_issues_one_batch_instead_of_a_request_per_document(monkeypatch):
    audit = _live_audit(monkeypatch)
    issued, posts, root = _issue(audit)
    # Every single-document request reloads the whole frozen Run from the database.
    assert posts == [("POST", f"{root}/A2"), ("POST", root)]
    assert set(issued.by_code) == set(audit.EXPECTED_CODES)
    assert not issued.failures and issued.a2_gaps == ["GAP"] and issued.seen_at is not None
    assert set(issued.record_only) == {"FLR-PLAN-DXF"} and issued.record_only_seconds() == 200
    issued, _, _ = _issue(audit, status="failed", failed=("FLR-PLAN-DXF",))
    assert audit.cad_delivery("https://example.invalid", issued.record_only, "token") == "FAIL: not generated"
    # Without a CAD timestamp nothing is taken off the measured time.
    assert issued.record_only_seconds() == 0
    assert not issued.failures and set(issued.by_code) == set(audit.EXPECTED_CODES)


@pytest.mark.parametrize("answer", [
    {"status": "failed", "failed": ("SLD",)}, {"status": "failed"}, {"status": "expired"},
    {"status": "cancelled"}, {"status": "processing"}, {"foreign": ("SLD",)},
])
def test_live_audit_rejects_an_unfinished_or_foreign_batch(monkeypatch, answer):
    issued, _, _ = _issue(_live_audit(monkeypatch), **answer)
    assert issued.failures


def test_live_audit_does_not_hide_a_missing_document(monkeypatch):
    audit = _live_audit(monkeypatch)
    issued, _, _ = _issue(audit, drop=("SLD",))
    assert set(audit.EXPECTED_CODES) - set(issued.by_code) == {"SLD"}


@pytest.mark.parametrize("status,members,expected", [
    (200, {"A-ARCH.dxf": "ink"}, "PASS: 1 drawings"), (200, {"manifest.json": "{}"}, "FAIL: package"),
    (200, None, "FAIL: BadZipFile"), (500, None, "FAIL: download HTTP 500"),
])
def test_cad_failure_is_shown_without_its_response_or_a_verdict(monkeypatch, tmp_path, status, members, expected):
    from cad_result import lines

    audit, content = _live_audit(monkeypatch), io.BytesIO(b"private body")
    if members is not None:
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as package:
            for name, text in members.items():
                package.writestr(name, text)
    monkeypatch.setattr(audit.HttpClient, "request", lambda *a, **k: (status, content.getvalue(), {}))
    result = audit.cad_delivery("https://example.invalid", {"FLR-PLAN-DXF": {"id": "one"}}, "token")
    assert result.startswith(expected) and "private" not in result
    report = tmp_path / "audit.json"
    assert "no audit report" in lines(report)[0]
    report.write_text(json.dumps({"scenarios": {"house": {"cad_delivery": result}, "stopped": {}}}), encoding="utf8")
    shown = lines(report)
    assert result in shown[0] and ("❌" in shown[0]) == (not result.startswith("PASS"))
    assert "❌" in shown[1] and "not checked" in shown[1]


def _smoke_site(fault=None):
    """The answers of a small site to one short release check."""
    files, calls = {}, []
    ok = {"POST /api/v1/projects": (201, {"id": "p"}), "POST /api/v1/brief/projects/p/turns": (
              201, {"spec_generated": True, "spec_id": "s"}),
          "POST /api/v1/projects/p/design-runs": (201, {"id": "r", "status": "completed"}),
          "DELETE /api/v1/projects/p": (204, {}), "GET /api/v1/projects/p/packages/contractor.zip": (
              409, {"detail": "contractor_pack_locked"})}

    def request(method, path, *, json_body=None, token=None, timeout=180):
        calls.append((method, path))
        route, exports = f"{method} {path}", "/api/v1/design-runs/r/exports"
        status, body = ok.get(route, (404, {}))
        if path == "/api/v1/auth/login":
            seeded = json_body["email"].startswith("e2e-live")
            if fault == "login" and seeded:
                status = 500
            else:
                status, body = 200, {"access_token": "h.e30.s" if seeded else "other", "expires_in": 900}
        elif token == "invalid.jwt.token":
            status = 401
        elif method == "POST" and path.startswith(exports):
            code = path.removeprefix(exports + "/").partition("?")[0]
            files[code] = f"file-{code}"
            status, body = (202, {"batch_id": "b"}) if "?" in path else (200, {})
            if fault == "generate" and code == "A2":
                status, body = 500, {}
        elif path == exports + "/batches/b":
            status, body = 200, {"status": "failed" if fault == "background" else "completed"}
        elif path == exports:
            status, body = 200, [{"id": key, "document_code": code} for code, key in files.items()
                                 if not (fault == "lost" and code == "LOAD-SCHEDULE")]
        elif path.endswith("/download"):
            return (404 if fault == "storage" else 200), b"content", {}
        return status, json.dumps(body).encode(), {}

    return request, calls


@pytest.mark.parametrize("fault, red", [
    (None, set()), ("login", {"auth_register_and_login"}), ("generate", {"file_A2"}),
    ("background", {"file_BIM-MODEL"}), ("lost", {"file_LOAD-SCHEDULE"}),
    ("storage", {"file_A2", "file_LOAD-SCHEDULE", "file_BIM-MODEL"}),
])
def test_short_release_check_finds_a_broken_site(monkeypatch, tmp_path, fault, red):
    import live_result

    audit = _live_audit(monkeypatch)
    request, calls = _smoke_site(fault)
    monkeypatch.setattr(audit.HttpClient, "request", lambda self, *a, **k: request(*a, **k))
    monkeypatch.setattr(audit, "_jwt_subject", lambda _token: "u")
    monkeypatch.setattr(audit, "check_document", lambda code, content, *_: (content == b"content", code))
    monkeypatch.setattr(audit.time, "sleep", lambda _s: None)
    monkeypatch.setenv("SMOKE_SEED_PASSWORD", "x")
    monkeypatch.setenv("SMOKE_ISOLATION_PASSWORD", "y")
    out = tmp_path / "l2"
    monkeypatch.setattr(sys, "argv", ["audit", "--base-url", "http://site", "--out-dir", str(out), "--mode", "smoke"])
    code = audit.main()
    cases = list(ET.parse(out / "live_27_audit.xml").iter("testcase"))
    assert {c.get("name") for c in cases if c.find("failure") is not None} == red
    assert code == int(bool(red))
    (out / live_result.TRACKS["L2"][0]).write_bytes((out / "live_27_audit.xml").read_bytes())
    (out / "onprod_L2.exit").write_text(str(code))
    passed = live_result.passed("L2", tmp_path)
    assert passed == (0 if red else live_result.MINIMUM["L2"])
    # Any broken check returns the previous version, as the full check did.
    counts = {**live_result.MINIMUM, "L2": passed}
    assert live_result.decide("deploy", True, True, counts) == (not red, bool(red))
    made = {path for method, path in calls if method == "POST" and "/exports" in path}
    assert len(made) == (0 if fault == "login" else len(audit.SMOKE_CODES))
    if fault != "login":
        assert ("DELETE", "/api/v1/projects/p") in calls


@pytest.mark.parametrize("cad, slow", [(101, False), (146, False), (190, True), (None, True)])
def test_a_drawing_too_slow_for_the_gateway_stops_ci(cad, slow):
    import web_limits

    release = (Path(__file__).parents[3] / "src/deploy/cloudbuild/release.py").read_text(encoding="utf8")
    assert f'"--timeout={web_limits.GATEWAY_TIMEOUT}s"' in release
    start = datetime(2026, 12, 29, tzinfo=UTC)
    issued = {"BOQ-ARCH": {"exported_at": start.isoformat()}, "SLD": {"exported_at": (start + timedelta(seconds=4)).isoformat()}}
    if cad:
        issued["FLR-PLAN-DXF"] = {"exported_at": (start + timedelta(seconds=4 + cad)).isoformat()}
        issued["A6"] = {"exported_at": (start + timedelta(seconds=9 + cad)).isoformat()}
    seconds = web_limits.document_seconds(issued)
    assert seconds.get("FLR-PLAN-DXF") == cad and seconds["SLD"] == 4 and "BOQ-ARCH" not in seconds
    found = web_limits.slow_findings(seconds, web_limits.REFERENCE_SECONDS)
    assert bool(found) == slow and all("FLR-PLAN-DXF" in line for line in found)


@pytest.mark.parametrize("cad, slowdown, slow", [
    # Pull request 280: one commit, two machines.
    (186, 1.8, False), (125, 1.25, False),
    # The code takes twice as long. A slow machine does not hide it, and a fast one shows it earlier.
    (2 * 186, 1.8, True), (2 * 101, 1.0, True), (2 * 98, 0.97, True),
    # Measured with a package drawn twice (run 52657957344), and a normal one on a slow machine.
    (342, 1.62, True), (176, 1.64, False),
    # No machine explains more than this.
    (460, 9.0, True),
], ids=["slow-machine", "other-machine", "slow-machine-slow-code", "reference-slow-code", "fast-machine-slow-code",
        "measured-twice", "measured-once", "cap"])
def test_a_slow_machine_is_not_slow_code(cad, slowdown, slow):
    import web_limits

    found = web_limits.slow_findings({"FLR-PLAN-DXF": cad}, slowdown * web_limits.REFERENCE_SECONDS)
    assert bool(found) == slow, found
    # Whatever the machine, the check never accepts what the gateway would cut.
    assert web_limits.DOCUMENT_LIMIT * web_limits.MAX_SLOWDOWN < web_limits.GATEWAY_TIMEOUT


def test_the_speed_of_the_machine_does_not_depend_on_the_product():
    import ast

    import web_limits

    tree = ast.parse(web_limits.SPEED.read_text(encoding="utf8"))
    names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert names <= sys.stdlib_module_names and not any(isinstance(node, ast.ImportFrom) for node in ast.walk(tree))
