"""Run the isolated RF regression suites. No deployed host or account is required."""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import runpy
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote, urlsplit

from round_guard import check_round, signature
from ticket_gate import MINIMUM

ROOT = Path(__file__).resolve().parents[2]
SUITES = Path(__file__).with_name("regression_suites.json")


def local_database(
    port: int, password_file: Path | None, database: str = "scaffold_ci"
) -> None:
    # Build the URL here. Never inherit DATABASE_URL, a pooler, or production credentials.
    import psycopg2

    password = (
        password_file.read_text(encoding="utf-8-sig").strip() if password_file else ""
    )
    if database not in ("scaffold_test", "scaffold_ci"):
        raise ValueError("Only local regression databases are allowed")
    if not 1 <= port <= 65535:
        raise ValueError("Invalid PostgreSQL test port")
    for name in list(os.environ):
        if name.startswith(("PG", "LIVE_", "NEON_", "SUPABASE_")):
            del os.environ[name]
    conn = psycopg2.connect(
        host="127.0.0.1",
        port=port,
        dbname=database,
        user="postgres",
        password=password,
        gssencmode="disable",
        connect_timeout=5,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), inet_server_port()")
            if cur.fetchone() != (database, port):
                raise RuntimeError("Unexpected test database or port")
    finally:
        conn.close()
    user = "postgres" + (":" + quote(password, safe="") if password else "")
    os.environ.update(
        DATABASE_URL=f"postgresql+asyncpg://{user}@127.0.0.1:{port}/{database}",
        DATABASE_SSL="false",
        SCAFFOLD_ALLOW_PROD_LIVE_TESTS="0",
        SCAFFOLD_SKIP_DB_SEED="0",
        PYTHON_DOTENV_DISABLED="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join(
            str(ROOT / p) for p in (".", "src/backend", "src", "src/ai")
        ),
    )


HIP_MODULE = "src/backend/tests/api/test_hip_pilot.py"
ROUND_MODULE = "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py"
EXPORT_SCENARIOS = (
    "test_phase28i_complete_source_brief_variation[one-floor-wet-core]",
    "test_phase28h_api_db_roundtrip_a_to_g",
)
CAD_MODULE = "src/backend/tests/services/test_phase28_mep_dxf_mapper.py"
FOCUSED = {
    "export-replay": ("round", ROUND_MODULE, EXPORT_SCENARIOS),
    "cad-export": ("round", ROUND_MODULE, (EXPORT_SCENARIOS[1],)),
    "cad-companion": ("full", CAD_MODULE, (
        "test_discipline_truth_gate_reads_delivered_bytes_and_rejects_tampering",
        "test_phase28_house_variation_matrix_is_source_driven",
    )),
}
HIP_CASES = {
    f"tests.api.test_hip_pilot::test_hip_pair[{hand}-{plan}]"
    for hand in ("False", "True")
    for plan in ("catalog", "lower_bound")
}


def source_location(path: str, lineno: int) -> str | None:
    """Report only repository Python source locations, never exception payloads."""
    try:
        file = Path(path)
        if not file.is_absolute() and file.parts[:1] in (("tests",), ("app",)):
            file = ROOT / "src/backend" / file
        name = file.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return None
    if re.fullmatch(r"src/(?:backend/(?:tests|app)|database)/[\w./-]+\.py", name):
        return f"{name}:{lineno + 1}"
    return None


class DesignErrorSites(logging.Handler):
    """Capture only in-tree locations before handled API errors become HTTP responses."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.sites: list[str] = []

    def emit(self, record):
        # Never format record.msg or write its arguments, paths outside the
        # checkout, request bodies, locals, or exception messages to artifacts.
        if not isinstance(record.args, tuple) or not record.args:
            return
        error = record.args[-1]
        seen: set[int] = set()
        while isinstance(error, Exception) and id(error) not in seen and len(seen) < 4:
            seen.add(id(error))
            kind = type(error).__name__
            if not re.fullmatch(r"[A-Za-z_]{1,60}(?:Error|Exception|Failure)", kind):
                kind = "Exception"
            frames = []
            for frame, line in traceback.walk_tb(error.__traceback__):
                site = source_location(frame.f_code.co_filename, line - 1)
                if site:
                    frames.append(site)
            if frames:
                self.sites.append(" ".join([kind, *frames[-5:]]))
                if kind == "SiteInputError" and frames[-1].startswith(
                    "src/backend/app/services/pilot_area_ledger.py:"
                ):
                    details = getattr(error, "detail", {}).get("values", {})
                    field = details.get("takeoff_field", "")
                    reason = details.get("mismatch", "")
                    if (isinstance(field, str) and re.fullmatch(r"[a-z0-9_.\[\]]{1,96}", field)
                            and reason in ("missing", "extra", "length", "numeric", "precision", "value")):
                        self.sites.append(f"takeoff {field} {reason}")
            error = error.__cause__ or error.__context__


def export_failure_fields(context: dict) -> list[str]:
    """Keep only static section and document names. Never expose run data."""
    fields = []
    code = context.get("document_code")
    if code in ("FLR-PLAN-DXF", "BOQ-ELEC", "SLD", "PIPE-LAYOUT", "LOAD-SCHEDULE"):
        fields.append(code)
        response = context.get("generated")
        if getattr(response, "status_code", None) == 400:
            for marker in ("CAD_TEXT_LAYOUT_OVERFLOW", "search_inconclusive=True",
                           "sheet search budget exhausted", "phase=path_expansion"):
                if marker in response.text:
                    fields.append(marker)
    before, after = context.get("source_before"), context.get("source_after")
    if isinstance(before, dict) and isinstance(after, dict):
        for section in (
            "boq_items", "calc_results", "spec_json", "rooms", "dxf_composition",
            "geometry_data", "house_ledger", "house_manifest", "document_contracts",
        ):
            if before.get(section) != after.get(section):
                fields.append(section)
        a, b = before.get("boq_items"), after.get("boq_items")
        if isinstance(a, list) and isinstance(b, list) and a != b:
            def rows(items):
                return sorted(json.dumps(row, sort_keys=True, default=str) for row in items)
            if rows(a) == rows(b):
                fields.append("boq-permutation")
    return fields


class SuiteProgress:
    """Expose progress counts without forwarding worker output or credentials."""

    def __init__(self, report: Path):
        self.path = report.with_suffix(".progress")
        self.completed = 0
        self.total = 0
        self.last = 0.0
        self.design_errors = DesignErrorSites()
        self._log_state = {}
        self._monitor = None
        self._route_code = None

    def _observe_route(self, code, offset, result):
        frame = sys._getframe(1)
        if frame.f_code is not code:
            return
        budget = frame.f_locals.get("search_budget")
        if budget is None:
            return
        elapsed = time.monotonic() - budget._started
        if elapsed >= 1:
            with self.path.with_suffix(".routing").open("a", encoding="ascii") as log:
                print(f"{elapsed:.3f} seconds {int(budget.expansions)} expansions", file=log)

    def _export_error(self, code, offset, error):
        if code.co_name != "generate_single_export" or not isinstance(error, ValueError):
            return
        if not code.co_filename.replace("\\", "/").endswith("/app/api/exports.py"):
            return
        sites = [source_location(f.f_code.co_filename, n - 1)
                 for f, n in traceback.walk_tb(error.__traceback__)]
        self.design_errors.sites.append(" ".join(["export", *[s for s in sites if s][-6:]]))
        if type(error).__name__ == "AnnotationSheetBudgetExceeded":
            self.design_errors.sites.append("sheet-search-limit")

    def pytest_runtest_call(self, item):
        if self.path.stem in ("regression-export-replay", "regression-cad-export") and item.name in EXPORT_SCENARIOS:
            # Python 3.12 observer only. Do not wrap the API, generator, or clock.
            tool = next((i for i in (3, 4) if sys.monitoring.get_tool(i) is None), None)
            if tool is not None:
                sys.monitoring.use_tool_id(tool, "scaffold-export-sites")
                self._monitor = tool
                event = sys.monitoring.events.EXCEPTION_HANDLED
                sys.monitoring.register_callback(tool, event, self._export_error)
                sys.monitoring.set_events(tool, event)
                if self.path.stem == "regression-cad-export":
                    from app.services.generators.orthogonal_annotation_route import route_orthogonal_annotations

                    self._route_code = route_orthogonal_annotations.__code__
                    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, self._observe_route)
                    sys.monitoring.set_local_events(tool, self._route_code, sys.monitoring.events.PY_RETURN)
        # Module setup may run Alembic fileConfig. Attach only after setup and
        # restore both loggers before the next test. No product hooks or mocks.
        if self.path.stem != "regression-hip":
            return
        for name in ("scaffold.services.design_runs", "scaffold.calculators.orchestrator"):
            logger = logging.getLogger(name)
            self._log_state[logger] = (logger.disabled, logger.propagate, logger.level)
            logger.disabled = False
            logger.propagate = False
            logger.setLevel(logging.ERROR)
            logger.addHandler(self.design_errors)

    def pytest_runtest_teardown(self, item):
        if self._monitor is not None:
            if self._route_code is not None:
                sys.monitoring.set_local_events(self._monitor, self._route_code, 0)
                sys.monitoring.register_callback(self._monitor, sys.monitoring.events.PY_RETURN, None)
                self._route_code = None
            sys.monitoring.set_events(self._monitor, 0)
            sys.monitoring.register_callback(self._monitor, sys.monitoring.events.EXCEPTION_HANDLED, None)
            sys.monitoring.free_tool_id(self._monitor)
            self._monitor = None
        for logger, (disabled, propagate, level) in self._log_state.items():
            logger.removeHandler(self.design_errors)
            logger.disabled = disabled
            logger.propagate = propagate
            logger.setLevel(level)
        self._log_state.clear()

    def pytest_collection_finish(self, session):
        self.total = len(session.items)

    def pytest_runtest_logstart(self, nodeid, location):
        self.design_errors.sites.clear()
        # A single CAD call may run longer than the progress interval.
        site = source_location(location[0], location[1]) if isinstance(location[1], int) else None
        if site:
            self.path.with_suffix(".active").write_text(
                f"{self.completed + 1}/{self.total} {site}", encoding="utf8"
            )

    def pytest_exception_interact(self, node, call, report):
        if not report.failed or call.excinfo is None:
            return
        locations = []
        for frame in call.excinfo.traceback:
            site = source_location(str(frame.path), frame.lineno)
            if site:
                locations.append(site)
                if site.startswith(ROUND_MODULE + ":"):
                    fields = export_failure_fields(frame.frame.f_locals)
                    if fields:
                        self.design_errors.sites.append("fields " + " ".join(fields))
        kind = call.excinfo.type.__name__
        if not re.fullmatch(r"[A-Za-z_]{1,60}(?:Error|Exception|Failure)", kind):
            kind = "Exception"
        # Restrict HTTP diagnostics to the numeric status, never bodies or URLs.
        if kind == "AssertionError":
            match = re.search(r"Response \[([1-5][0-9]{2})\b", str(call.excinfo.value)[:20000])
            if match:
                locations.append(f"HTTP-{match[1]}")
        with self.path.with_suffix(".locations").open("a", encoding="utf8") as trace:
            print(report.when, kind, *locations[-6:], file=trace, flush=True)
            for site in dict.fromkeys(self.design_errors.sites[-5:]):
                print("service", site, file=trace, flush=True)

    def pytest_runtest_logreport(self, report):
        if report.when == "teardown":
            self.completed += 1
            now = time.monotonic()
            if now - self.last >= 30 or self.completed == self.total:
                self.path.write_text(f"{self.completed}/{self.total}", encoding="ascii")
                self.last = now


def offline_worker(action: str, report: Path, part: int | None = None) -> int:
    # All Python tests use loopback or in-process mocks. Disable per-developer dotenv settings.
    import pydantic_settings

    db = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (
        db.scheme != "postgresql+asyncpg"
        or db.hostname != "127.0.0.1"
        or db.path not in ("/scaffold_ci", "/scaffold_test")
        or db.query
    ):
        raise RuntimeError("Regression workers require a loopback scaffold_ci DB")

    def offline(event: str, args: tuple) -> None:
        if event in ("socket.connect", "socket.getaddrinfo"):
            host = args[1][0] if event == "socket.connect" else args[0]
            if host not in ("127.0.0.1", "localhost", "::1", "", None):
                raise PermissionError(
                    "Regression test attempted a non-local connection"
                )

    sys.addaudithook(offline)
    original = pydantic_settings.BaseSettings.__init__

    def clean(self, *args, **kwargs):
        kwargs["_env_file"] = None
        return original(self, *args, **kwargs)

    patch.object(pydantic_settings.BaseSettings, "__init__", clean).start()
    if action == "migrate":
        from alembic import command
        from alembic.config import Config

        directory = ROOT / "src/database/migrations"
        cfg = Config(str(directory / "alembic.ini"))
        cfg.set_main_option("script_location", str(directory))
        command.upgrade(cfg, "head")
        # Alembic installs the price book, but a fresh PG service has no active
        # StandardProfile. Use the same idempotent seed as the isolated export audit.
        runpy.run_path(
            str(directory.parent / "seeds/seed_standard_profiles.py"),
            run_name="__main__",
        )
        return 0

    import pytest

    suites = json.loads(SUITES.read_text(encoding="utf8"))
    if action == "hip":
        if HIP_MODULE not in suites["full"] or HIP_MODULE in suites["fast"]:
            raise ValueError("HIP scope requires a single Full owner")
        files = [HIP_MODULE]
    elif action in FOCUSED:
        tier, module, names = FOCUSED[action]
        if module not in suites[tier] or part is not None:
            raise ValueError("Expected unsplit cases from the registered suite")
        files = [module]
    else:
        files = suites[action]
    plugins = [SuiteProgress(report)]
    if part is not None:
        from full_matrix import Execution

        class Partition(Execution):
            @pytest.hookimpl(trylast=True)
            def pytest_collection_modifyitems(self, config, items):
                self.partition(config, items)

        plugins.append(Partition(report.parent / f"{action}.json", action, part))
    if not files or not all((ROOT / f).is_file() for f in files):
        raise RuntimeError("Empty suite or missing regression tests")
    return int(
        pytest.main(
            [
                "-c",
                "src/backend/pytest.ini",
                "-o",
                "addopts=",
                "-p",
                "no:cacheprovider",
                "-q",
                "--tb=short",
                "--color=no",
                "--disable-warnings",
                "-m",
                "not live and not post_test",
                f"--junitxml={report}",
                *([f"{module}::{case}" for case in names] if action in FOCUSED else files),
                *(["-k", "test_hip_pair"] if action == "hip" else []),
            ],
            plugins=plugins,
        )
    )


def publish_summary(report: Path, tree: ET.ElementTree[ET.Element]) -> None:
    # CI keeps real failure counts and identities. Never upload stack traces, captured
    # payloads or environment properties from the DB suites.
    for element in tree.iter():
        for child in list(element):
            if child.tag in ("properties", "system-out", "system-err"):
                element.remove(child)
            elif child.tag in ("error", "failure", "skipped"):
                reason = signature(child.get("message", ""))
                child.clear()
                child.set("message", f"CircleCI failure signature {reason}")
    tree.write(report, encoding="utf-8", xml_declaration=True)


def run_suite(
    action: str, out: Path, *, part: int | None = None, env: dict[str, str] | None = None
) -> int:
    report = out / f"regression-{action}.xml"
    report.unlink(missing_ok=True)
    if action == "round":
        (out / "round-verdict.json").unlink(missing_ok=True)
    cmd = [
        sys.executable,
        "-B",
        str(Path(__file__).resolve()),
        "_worker",
        action,
        str(report),
    ]
    if part is not None:
        cmd.append(str(part))
    # Do not publish the environment, DB URL, test payloads or rendered tracebacks.
    print(f"Running {action} on isolated PostgreSQL", flush=True)
    progress = report.with_suffix(".progress")
    active = report.with_suffix(".active")
    locations = report.with_suffix(".locations")
    routing = report.with_suffix(".routing")
    for marker in (progress, active, locations, routing):
        marker.unlink(missing_ok=True)
    last = ""
    with subprocess.Popen(
        cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as process:
        while True:
            try:
                process.wait(timeout=120)
                break
            except subprocess.TimeoutExpired:
                if active.is_file():
                    position = active.read_text(encoding="utf8")
                    if re.fullmatch(r"\d+/\d+ src/[\w./-]+\.py:\d+", position):
                        print(f"{action}: running {position}", flush=True)
                if not progress.is_file():
                    continue
                counts = progress.read_text(encoding="ascii")
                parts = counts.split("/")
                if len(parts) == 2 and all(part.isdigit() for part in parts) and counts != last:
                    print(f"{action}: {counts} completed, verdict pending", flush=True)
                    last = counts
    if action == "migrate":
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, cmd)
        return 0
    if not report.is_file():
        raise RuntimeError(
            f"{action}: no JUnit report (pytest exit {process.returncode})"
        )
    tree = ET.parse(report)
    verdict = check_round([report]) if action == "round" and part is None else None
    if os.environ.get("CIRCLECI") == "true":
        publish_summary(report, tree)
    cases = list(tree.iter("testcase"))
    if locations.is_file():
        for line in locations.read_text(encoding="utf8").splitlines()[:16]:
            print("  failure location:", line)
    if routing.is_file():
        for line in routing.read_text(encoding="ascii").splitlines()[:24]:
            if re.fullmatch(r"\d+\.\d{3} seconds \d+ expansions", line):
                print("  CAD joint routing:", line)
    if action == "hip" or action in FOCUSED:
        actual = [c.attrib["classname"] + "::" + c.attrib["name"] for c in cases]
        expected = HIP_CASES
        if action in FOCUSED:
            _, module, names = FOCUSED[action]
            classname = module.removeprefix("src/backend/").removesuffix(".py").replace("/", ".")
            expected = {classname + "::" + name for name in names}
        if len(actual) != len(expected) or set(actual) != expected:
            raise RuntimeError(f"Missing or repeated {action} case")
    elif not cases or (part is None and len(cases) < MINIMUM[action]):
        raise RuntimeError(
            f"{action}: got {len(cases)} tests, expected at least {MINIMUM[action]}"
        )
    bad = [
        c
        for c in cases
        if any(c.find(k) is not None for k in ("error", "skipped", "failure"))
    ]
    print(f"{action}: {len(cases) - len(bad)}/{len(cases)} passed", flush=True)
    for case in bad:
        print("  ", case.get("classname"), case.get("name"))
    if verdict is not None:
        (out / "round-verdict.json").write_text(
            json.dumps(verdict, indent=2), encoding="utf8"
        )
        for key, values in verdict.items():
            print(key, len(values))
        if verdict["regressions"] or process.returncode != int(bool(bad)):
            raise RuntimeError("New ROUND regression or incomplete execution")
        if verdict["known_failures"]:
            raise RuntimeError("ROUND still has known failures. No Full receipt can be issued.")
        if verdict["resolved"]:
            raise RuntimeError(
                "Retire resolved failure signatures (set to null) and verify again"
            )
    elif bad or process.returncode:
        raise RuntimeError(f"{action} failed (pytest exit {process.returncode})")

    return len(cases)


def main() -> None:
    argparse.ArgumentParser(description=__doc__).error(
        "Use CircleCI fast-regression or full-regression. Import the hosted receipt for closure."
    )


def concurrent_cad_probe(output: Path) -> None:
    """Reproduce overlapping CAD workloads on the two isolated databases."""
    from concurrent.futures import ThreadPoolExecutor

    jobs = []
    for action, database in (("cad-export", "scaffold_ci"), ("cad-companion", "scaffold_test")):
        local_database(5432, None, database)
        tmp = tempfile.mkdtemp(prefix=action + "-")
        jobs.append((action, dict(os.environ, TMPDIR=tmp, XDG_CACHE_HOME=f"{tmp}/cache")))
    with ThreadPoolExecutor(max_workers=2) as pool:
        workers = [pool.submit(run_suite, action, output, env=env) for action, env in jobs]
        for worker in workers:
            worker.result()


if __name__ == "__main__":
    if (sys.argv[1:] == ["export-replay"] and os.environ.get("CIRCLECI") == "true"
            and os.environ.get("CIRCLE_BRANCH") == "main"):
        from full_matrix import identity

        # The ordinary main HIP check has already migrated scaffold_ci, cloned
        # it, and exercised the clone. Use the untouched original for ROUND.
        stamp = identity()
        from ticket_gate import git
        if git("log", "-1", "--format=%s").startswith("ci: replay ROUND exports under CAD load "):
            concurrent_cad_probe(ROOT / "_cb_live_report")
        else:
            local_database(5432, None)
            run_suite("export-replay", ROOT / "_cb_live_report")
        if stamp != identity():
            raise RuntimeError("Source changed during export replay")
        sys.exit(0)
    if sys.argv[1:] == ["hip"] and os.environ.get("CIRCLECI") == "true":
        from full_matrix import full_environments, identity

        stamp = identity()
        output = ROOT / "_cb_live_report"
        local_database(5432, None)
        run_suite("migrate", output)
        # Exercise the secondary database on a normal main push before Full.
        isolated = full_environments()["round"] if os.environ.get("CIRCLE_BRANCH") == "main" else None
        run_suite("hip", output, env=isolated)
        if stamp != identity():
            raise RuntimeError("Source changed during HIP check")
        sys.exit(0)
    if sys.argv[1:2] == ["_worker"]:
        if os.environ.get("CIRCLECI") != "true":
            main()
        part = int(sys.argv[4]) if len(sys.argv) == 5 else None
        sys.exit(offline_worker(sys.argv[2], Path(sys.argv[3]), part))
    main()
