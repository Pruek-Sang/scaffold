"""Run the isolated RF regression suites. No deployed host or account is required."""

from __future__ import annotations

import argparse
import json
import os
import runpy
import shutil
import socket
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote, urlsplit

from round_guard import check_round, signature
from ticket_gate import MINIMUM, local_source, write_receipt

ROOT = Path(__file__).resolve().parents[2]
SUITES = Path(__file__).with_name("regression_suites.json")
FRONT = ROOT / "src/frontend"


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


class SuiteProgress:
    """Expose progress counts without forwarding worker output or credentials."""

    def __init__(self, report: Path):
        self.path = report.with_suffix(".progress")
        self.completed = 0
        self.total = 0
        self.last = 0.0

    def pytest_collection_finish(self, session):
        self.total = len(session.items)

    def pytest_runtest_logreport(self, report):
        if report.when == "teardown":
            self.completed += 1
            now = time.monotonic()
            if now - self.last >= 30 or self.completed == self.total:
                self.path.write_text(f"{self.completed}/{self.total}", encoding="ascii")
                self.last = now


def offline_worker(action: str, report: Path) -> int:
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

    files = json.loads(SUITES.read_text(encoding="utf8"))[action]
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
                *files,
            ],
            plugins=[SuiteProgress(report)],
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
                child.set("message", f"Local reproduction required. Signature {reason}")
    tree.write(report, encoding="utf8", xml_declaration=True)


def run_suite(action: str, out: Path) -> int:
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
    # Do not publish the environment, DB URL, test payloads or rendered tracebacks.
    print(f"Running {action} on isolated PostgreSQL", flush=True)
    progress = report.with_suffix(".progress")
    progress.unlink(missing_ok=True)
    last = ""
    with subprocess.Popen(
        cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as process:
        while True:
            try:
                process.wait(timeout=120)
                break
            except subprocess.TimeoutExpired:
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
    verdict = check_round([report]) if action == "round" else None
    if os.environ.get("CIRCLECI") == "true":
        publish_summary(report, tree)
    cases = list(tree.iter("testcase"))
    if len(cases) < MINIMUM[action]:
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


def frontend(out: Path) -> dict[str, int]:
    """Keep the Vite lifecycle local, including on Windows without process-tree cleanup."""
    out = out.resolve()
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node unavailable")
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("LIVE_", "PLAYWRIGHT_BASE_URL"))
    }
    env.update(CI="true", SCAFFOLD_LIVE_E2E="0", SCAFFOLD_VISUAL_LIVE_GATE="0")
    vitest = out / "vitest.xml"
    smoke = out / "smoke.xml"
    vitest.unlink(missing_ok=True)
    smoke.unlink(missing_ok=True)
    subprocess.run(
        [
            node,
            "node_modules/vitest/vitest.mjs",
            "run",
            "--no-file-parallelism",
            "--reporter=junit",
            f"--outputFile={vitest}",
        ],
        cwd=FRONT,
        env=env,
        check=True,
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen(
        [
            node,
            "node_modules/vite/bin/vite.js",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--strictPort",
            "--mode",
            "e2e",
        ],
        cwd=FRONT,
        env=env,
    )
    try:
        env.update(
            PLAYWRIGHT_BASE_URL=f"http://127.0.0.1:{port}",
            PLAYWRIGHT_JUNIT_OUTPUT_FILE=str(smoke),
        )
        for _ in range(240):
            if server.poll() is not None:
                raise RuntimeError("Vite failed to start")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("Vite unavailable")
        subprocess.run(
            [
                node,
                "node_modules/@playwright/test/cli.js",
                "test",
                "e2e/frontend-smoke.spec.ts",
                "--project=chromium",
                "--workers=2",
                "--retries=0",
                "--reporter=junit",
            ],
            cwd=FRONT,
            env=env,
            check=True,
        )
    finally:
        server.terminate()
        server.wait(timeout=15)
    results = {}
    for report in (vitest, smoke):
        cases = list(ET.parse(report).iter("testcase"))
        if not cases or any(
            c.find(k) is not None
            for c in cases
            for k in ("failure", "error", "skipped")
        ):
            raise RuntimeError(f"Incomplete or failed {report.stem} tests")
        results[report.stem] = len(cases)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tier", choices=["fast", "full"])
    parser.add_argument("--port", type=int, default=55826)
    parser.add_argument("--password-file", type=Path)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "scratch/ci-regression-local"
    )
    parser.add_argument(
        "--backend-only",
        action="store_true",
        help="CI runs frontend separately. No ticket receipt.",
    )
    parser.add_argument(
        "--ticket", type=int, help="Write proof only after a complete local Full run"
    )
    args = parser.parse_args()
    if args.ticket is not None and (
        args.ticket < 1 or args.backend_only or args.tier != "full"
    ):
        parser.error(
            "--ticket needs a positive issue number and full including frontend"
        )
    source = local_source() if args.ticket is not None else ""
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    results = {} if args.backend_only else frontend(out)
    local_database(args.port, args.password_file)
    run_suite("migrate", out)
    results["fast"] = run_suite("fast", out)
    if args.tier == "full":
        results["full"] = run_suite("full", out)
        results["round"] = run_suite("round", out)
        if args.ticket is not None:
            write_receipt(args.ticket, source, {**results, "regressions": 0, "round_failures": 0})


if __name__ == "__main__":
    if sys.argv[1:2] == ["_worker"]:
        sys.exit(offline_worker(sys.argv[2], Path(sys.argv[3])))
    main()
