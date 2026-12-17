"""Negative controls for offline regression checks. No network or test DB required."""

import json
import xml.etree.ElementTree as ET

import pytest
import yaml

import regression
import ticket_gate
from round_guard import BASELINE, check_round, signature


def test_checked_in_test_inventory():
    suites = json.loads(regression.SUITES.read_text(encoding="utf8"))
    names = [p for group in suites.values() for p in group]
    assert len(names) == len(set(names))
    assert all((regression.ROOT / path).is_file() for path in names)
    assert all(
        any(path.endswith(name) for path in suites["fast"])
        for name in (
            "test_brief_configuration.py",
            "test_rbac.py",
            "test_boq.py",
            "test_parity.py",
            "test_viewer_scene.py",
            "test_archetype_catalog.py",
            "test_civil_v2_boq_parity.py",
        )
    )
    assert {
        "src/backend/tests/services/test_phase27_electrical_models.py",
        "src/backend/tests/unit/test_phase27g_mep_contract.py",
        "src/backend/tests/unit/test_phase28h_solar_boq_contract.py",
        "src/backend/tests/unit/bim_lapin/test_pipe_axis_review.py",
        "src/backend/tests/unit/test_phase28i_coordination_closeout.py",
        "src/backend/tests/unit/test_phase28i_drawing_repeat_provenance.py",
    } <= set(suites["full"])
    records = json.loads(BASELINE.read_text(encoding="utf8"))
    assert len(records) >= 66
    known = [entry for entry in records.values() if entry is not None]
    assert not known, "ROUND must be clean before ticket closeout"


@pytest.mark.parametrize(
    "kind",
    ["same", "swapped", "missing", "skip", "changed", "error", "duplicate", "fixed"],
)
def test_round_changes_are_visible(tmp_path, kind):
    old = tmp_path / "expected.json"
    old.write_text(
        json.dumps(
            {
                "t.py::a": {"signature": signature("bad 0x12a")},
                "t.py::b": None,
            }
        ),
        encoding="utf8",
    )
    xml = ET.Element("testsuite")
    a = ET.SubElement(xml, "testcase", classname="t", name="a")
    if kind not in ("fixed", "swapped"):
        ET.SubElement(
            a, "failure", message="wrong" if kind == "changed" else "bad 0x33d"
        )
    if kind != "missing":
        b = ET.SubElement(xml, "testcase", classname="t", name="b")
        if kind == "swapped":
            ET.SubElement(b, "failure", message="bad 0x123")
        if kind in ("skip", "error"):
            ET.SubElement(b, "skipped" if kind == "skip" else "error")
        if kind == "duplicate":
            ET.SubElement(xml, "testcase", classname="t", name="b")
    report = tmp_path / "actual.xml"
    ET.ElementTree(xml).write(report)
    result = check_round([report], old)
    assert bool(result["regressions"]) == (kind not in ("same", "fixed"))
    assert bool(result["resolved"]) == (kind in ("fixed", "swapped"))
    if kind == "same":
        assert result["known_failures"] == ["t.py::a"]


@pytest.mark.parametrize("escape", ["#x1B", "\x1b"])
def test_round_signature_ignores_only_terminal_colours(escape):
    def coloured(label):
        return f"missing {escape}[33m{label}{escape}[39;49;00m"

    assert signature(coloured("solar_inverter")) == signature("missing solar_inverter")
    assert signature(coloured("pv_module")) != signature("missing solar_inverter")
    assert signature(f"missing {escape}[2Ksolar_inverter") != signature("missing solar_inverter")


def test_worker_rejects_external_database(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://example.invalid/scaffold_ci"
    )
    with pytest.raises(RuntimeError, match="loopback"):
        regression.offline_worker("fast", tmp_path / "never.xml")


@pytest.mark.parametrize("args", [["fast"], ["full", "--backend-only"]])
def test_partial_runs_cannot_create_ticket_receipt(monkeypatch, args):
    monkeypatch.setattr("sys.argv", ["regression.py", *args, "--ticket", "130"])
    with pytest.raises(SystemExit) as exc:
        regression.main()
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "phrase",
    [
        "Closes #130",
        "FIXES: Pruek-Sang/scaffold#130",
        "resolved https://github.com/Pruek-Sang/scaffold/issues/130",
    ],
)
def test_docs_tip_cannot_hide_earlier_closure(phrase, monkeypatch):
    counts = dict(fast=268, full=2224, round=65, vitest=242, smoke=16, regressions=0, round_failures=0)
    proof = dict(ticket=130, source_sha256="expected", counts=counts)

    def fake_git(*args):
        if args[0] == "log":
            return "docs\0update handoff\0code\0" + phrase + "\0"
        if args[0] == "show":
            assert args[1] == "code:scratch/ci/receipts/130.json"
            return json.dumps(proof)
        assert args[0] == "merge-base"
        return ""

    monkeypatch.setattr(ticket_gate, "git", fake_git)
    monkeypatch.setattr(
        ticket_gate, "fingerprint", lambda sha: "expected" if sha == "code" else "docs"
    )
    with pytest.raises(RuntimeError, match="CircleCI"):
        ticket_gate.verify("docs")
    monkeypatch.setattr(ticket_gate, "LEGACY_CLOSURES", {"code"})
    ticket_gate.verify("docs")
    for key, value in (("regressions", 1), ("round_failures", 1), ("round", 64), ("smoke", 0)):
        previous = counts[key]
        counts[key] = value
        with pytest.raises(RuntimeError):
            ticket_gate.verify("docs")
        counts[key] = previous
    proof["source_sha256"] = "stale"
    with pytest.raises(RuntimeError):
        ticket_gate.verify("docs")


def test_every_push_keeps_isolated_gates_and_no_production_default():
    raw = (regression.ROOT / ".circleci/config.yml").read_text(encoding="utf8")
    assert "doc_only.skip" not in raw and "HEAD~1" not in raw
    cfg = yaml.safe_load(raw)
    assert not any(param["default"] for param in cfg["parameters"].values())
    for job_name, commands in (
        (
            "backend-lint-and-fast-tests",
            [
                "ticket_gate.py check",
                "test_full_matrix.py",
                "pipeline.parameters.force_full_run",
            ],
        ),
        ("fast-regression", ["full_matrix.py fast"]),
        ("full-regression", ["full_matrix.py full", "install_verapdf.py"]),
        (
            "frontend-verify-and-build",
            ["vitest run", "frontend-smoke.spec.ts", "--retries=0"],
        ),
    ):
        job = cfg["jobs"][job_name]
        commands_text = "\n".join(
            s["run"]["command"]
            for s in job["steps"]
            if isinstance(s, dict) and "run" in s
        )
        assert "step halt" not in commands_text
        assert all(c in commands_text for c in commands)


def test_report_upload_preserves_failure_and_removes_payload(tmp_path):
    path = tmp_path / "junit.xml"
    tree = ET.ElementTree(
        ET.fromstring(
            '<testsuite tests="1" failures="1"><testcase name="a"><failure message="private info">'
            "private info</failure><system-out>private info</system-out></testcase></testsuite>"
        )
    )
    regression.publish_summary(path, tree)
    assert "private info" not in path.read_text(encoding="utf8")
    assert len(list(ET.parse(path).iter("failure"))) == 1


def test_receipt_covers_program_data_but_permits_handoff_notes():
    assert ticket_gate.included(
        "src/backend/app/assets/boq/thai-preliminary-2026-q2.json"
    )
    assert ticket_gate.included(
        "src/docs/outputs/SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md"
    )
    assert ticket_gate.included("src/frontend/src/App.tsx")
    assert not ticket_gate.included(".planning/STATE.md")
    assert not ticket_gate.included("scratch/ci/receipts/130.json")


def test_missing_smoke_cannot_hide_behind_a_large_vitest_run(tmp_path):
    for count, filename in [
        (270, "regression-fast.xml"),
        (500, "01b-frontend-vitest.xml"),
        (15, "01d-frontend-smoke.xml"),
    ]:
        (tmp_path / filename).write_text(
            "<testsuite>" + "<testcase/>" * count + "</testsuite>"
        )
    with pytest.raises(RuntimeError, match="smoke"):
        ticket_gate.check_reports(tmp_path)


def test_progress_cannot_report_partial_tests_as_completed(tmp_path):
    from types import SimpleNamespace

    observer = regression.SuiteProgress(tmp_path / "suite.xml")
    observer.pytest_collection_finish(SimpleNamespace(items=[1, 2]))
    observer.pytest_runtest_logreport(SimpleNamespace(when="call"))
    assert not observer.path.exists()
    observer.pytest_runtest_logreport(SimpleNamespace(when="teardown"))
    assert observer.path.read_text() == "1/2"
    observer.pytest_runtest_logreport(SimpleNamespace(when="teardown"))
    assert observer.path.read_text() == "2/2"


@pytest.mark.parametrize("result", [0, 1])
def test_migration_worker_status_is_required(monkeypatch, tmp_path, result):
    import subprocess

    class Job:
        returncode = result

        def wait(self, timeout):
            return self.returncode

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: Job())
    if result:
        with pytest.raises(subprocess.CalledProcessError):
            regression.run_suite("migrate", tmp_path)
    else:
        assert regression.run_suite("migrate", tmp_path) == 0


def test_report_locations_exclude_messages_and_external_files(tmp_path):
    from types import SimpleNamespace as NS

    observer = regression.SuiteProgress(tmp_path / "sample.xml")
    module = regression.ROOT / regression.HIP_MODULE
    observer.total = 4
    observer.pytest_runtest_logstart("private input", (str(module), 25, "private"))
    assert observer.path.with_suffix(".active").read_text() == f"1/4 {regression.HIP_MODULE}:26"
    failure = NS(type=AssertionError, value="private input <Response [409 Conflict]>", traceback=[
        NS(path=tmp_path / "private.py", lineno=10), NS(path=module, lineno=32),
    ])
    observer.pytest_exception_interact(None, NS(excinfo=failure), NS(failed=True, when="call"))
    assert observer.path.with_suffix(".locations").read_text().strip() == (
        f"call AssertionError {regression.HIP_MODULE}:33 HTTP-409"
    )


def test_hip_scope_is_ordinary_only():
    suites = json.loads(regression.SUITES.read_text(encoding="utf8"))
    assert regression.HIP_MODULE in suites["full"]
    assert regression.HIP_MODULE not in suites["fast"]
    assert len(regression.HIP_CASES) == 4
    config = (regression.ROOT / ".circleci/config.yml").read_text(encoding="utf8")
    assert config.count("regression.py hip") == 1
    verify, run = config.split("python -u scratch/ci/regression.py hip")
    scope = verify.rsplit("extra=()", 1)[1].strip()
    assert [line.strip() for line in scope.splitlines() if not line.strip().startswith("#")] == ["else"]
    assert run.strip().startswith("|| rc=1")


def test_export_diagnostics_identify_permutations_without_reporting_values():
    a, b = {"item_id": "private A"}, {"item_id": "private B"}
    info = {
        "document_code": "FLR-PLAN-DXF", "source_before": {"boq_items": [a, b]},
        "source_after": {"boq_items": [b, a], "private": "private C"},
    }
    assert regression.export_failure_fields(info) == ["FLR-PLAN-DXF", "boq_items", "boq-permutation"]
    info.update(document_code="private D", source_after={"boq_items": [a, a]})
    assert regression.export_failure_fields(info) == ["boq_items"]


def test_export_scenarios_have_a_single_round_owner_and_an_opt_in_replay():
    suites = json.loads(regression.SUITES.read_text(encoding="utf8"))
    baseline = json.loads(regression.SUITES.with_name("round_baseline.json").read_text(encoding="utf8"))
    module = regression.ROUND_MODULE
    assert [t for t, files in suites.items() if module in files] == ["round"]
    assert len(set(regression.EXPORT_SCENARIOS)) == 2
    for name in regression.EXPORT_SCENARIOS:
        assert baseline[module.removeprefix("src/backend/") + "::" + name] is None
    config = (regression.ROOT / ".circleci/config.yml").read_text(encoding="utf8")
    assert config.count("regression.py export-replay") == 1
    ordinary = config.split("regression.py hip || rc=1")[1].split("cd src/backend")[0]
    assert 'if [ "$CIRCLE_BRANCH" = "main" ] && [[ "$(git log -1 --format=%s)" == "ci: replay ROUND exports "* ]]; then' in ordinary
    assert "regression.py export-replay || rc=1" in ordinary


def test_cad_diagnostics_only_report_fixed_markers():
    from types import SimpleNamespace

    response = SimpleNamespace(
        status_code=400, text="CAD_TEXT_LAYOUT_OVERFLOW private geometry phase=path_expansion",
    )
    assert regression.export_failure_fields({"generated": response, "document_code": "FLR-PLAN-DXF"}) == [
        "FLR-PLAN-DXF", "CAD_TEXT_LAYOUT_OVERFLOW", "phase=path_expansion",
    ]


def test_cad_probe_dual_ownership_and_isolation(tmp_path, monkeypatch):
    import threading

    paired = threading.Barrier(2, timeout=10)
    ran = {}
    suites = json.loads(regression.SUITES.read_text(encoding="utf8"))

    def db(port, password, database):
        monkeypatch.setenv("DATABASE_URL", database)

    def observe(action, output, *, env):
        tier, module, names = regression.FOCUSED[action]
        assert module in suites[tier] and output == tmp_path
        ran[action] = (env["DATABASE_URL"], env["TMPDIR"], env["XDG_CACHE_HOME"], names)
        paired.wait()
        if action == "cad-companion":
            raise RuntimeError("probe failure")

    monkeypatch.setattr(regression, "local_database", db)
    monkeypatch.setattr(regression, "run_suite", observe)
    with pytest.raises(RuntimeError, match="probe failure"):
        regression.concurrent_cad_probe(tmp_path)
    primary, other = ran["cad-export"], ran["cad-companion"]
    assert primary[0] == "scaffold_ci" and other[0] == "scaffold_test"
    assert primary[1] != other[1] and primary[2] != other[2]
    assert primary[3] == (regression.EXPORT_SCENARIOS[1],)
    assert len(set(other[3])) == 2


def test_handled_service_failure_records_site_without_payload(monkeypatch):
    import logging

    observer = regression.DesignErrorSites()
    monkeypatch.setattr(regression, "source_location", lambda path, line: "src/backend/app/service.py:42")
    try:
        raise ValueError("private input")
    except ValueError as error:
        event = logging.LogRecord(
            "scaffold.services.design_runs", logging.ERROR, __file__, 1,
            "DesignRun %s failed: %s", ("private project", error), None,
        )
        observer.emit(event)
    assert observer.sites == ["ValueError src/backend/app/service.py:42"]
