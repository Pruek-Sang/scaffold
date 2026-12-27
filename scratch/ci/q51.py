"""Execute the reviewed backend inventory on isolated GitHub-hosted Linux jobs."""
from __future__ import annotations

import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
# Sorted LF-delimited paths in unlisted_tests.json on #256, including a final LF.
PATH_DIGEST = "4dd8874df6f6f9876d3f06329d3cdb94394bae6d492e911fa447d8efb2ea11de"
FUTURE_PDPA = {"test_user_data_export_endpoint_exists", "test_user_erasure_endpoint_exists"}
WAVE_ZERO = "tests/db/test_wave_0_migration.py"


def inventory(root: Path = ROOT) -> list[dict]:
    """The same closed inventory drives Fast's file check and the matrix."""
    directory = root / "scratch/ci"
    data = json.loads((directory / "q51_inventory.json").read_text(encoding="utf8"))
    rows = data["rows"]
    if Counter(row["decision"] for row in rows) != Counter(data["counts"]):
        raise ValueError("Q51 disposition totals do not match reviewed files")
    names = {row["file"] for row in rows}
    digest = hashlib.sha256(("\n".join(sorted(names)) + "\n").encode()).hexdigest()
    if len(names) != len(rows) or digest != PATH_DIGEST:
        raise ValueError("Q51 requires each of the original 284 files exactly once")
    unlisted = json.loads((directory / "unlisted_tests.json").read_text(encoding="utf8"))
    if len(set(unlisted)) != len(unlisted):
        raise ValueError("Duplicate path in unlisted_tests.json")
    for row in rows:
        name = row["file"]
        decision = row["decision"]
        if decision not in {"ci", "duplicate", "external", "retire"} or not row["reason"] or not row["evidence"]:
            raise ValueError(f"Unreviewed Q51 entry {name}")
        if not (root / "src/backend" / name).is_file() or (name in unlisted) != (decision != "ci"):
            raise ValueError(f"Q51 file or unlisted inventory mismatch for {name}")
        if decision == "ci":
            if not re.fullmatch(r"[a-z][a-z0-9-]+", row["group"]):
                raise ValueError(f"Invalid Q51 group for {name}")
        elif "group" in row or "optional_dxf" in row:
            raise ValueError(f"Non-CI entry has an executor for {name}")
    return rows


def registered_files(root: Path) -> set[str]:
    """Fast must flag a removed matrix or a broken link to its runner."""
    import yaml

    workflow = root / ".github/workflows/scaffold.yml"
    config = yaml.load(workflow.read_text(encoding="utf8"), Loader=yaml.BaseLoader)
    events = config["on"]
    jobs = config["jobs"]
    plan = jobs["q51-inventory"]
    if ("push" not in events or "main" not in events["pull_request"]["branches"]
            or "refs/heads/main" not in plan["if"] or "pull_request" not in plan["if"]):
        raise ValueError("Missing Q51 main or pull request trigger")
    matrix = jobs["q51-backend"]["strategy"]["matrix"]
    if ("needs.q51-inventory.outputs.groups" not in matrix["group"]
            or "steps.inventory.outputs.groups" not in plan["outputs"]["groups"]):
        raise ValueError("Q51 job matrix must use the reviewed inventory")
    for job, argument in (("q51-inventory", "matrix"), ("q51-backend", '"$Q51_GROUP"')):
        if not any(f"scratch/ci/q51.py {argument}" in step.get("run", "")
                   for step in jobs[job]["steps"]):
            raise ValueError(f"Missing Q51 runner in {job}")
    return {row["file"] for row in inventory(root) if row["decision"] == "ci"}


def selectors(row: dict) -> list[str]:
    """Keep mixed modules in scope. Only named optional drawing readbacks are retired."""
    name = row["file"]
    if "optional_dxf" not in row:
        return [name]
    source = (ROOT / "src/backend" / name).read_text(encoding="utf-8-sig")
    module = ast.parse(source)
    if any(isinstance(node, ast.ClassDef) and node.name.startswith("Test") for node in module.body):
        raise ValueError(f"Review new test classes in {name}")
    cases = [node.name for node in module.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name.startswith("test_")]
    retired = set(row["optional_dxf"])
    if not retired < set(cases) or len(cases) != len(set(cases)):
        raise ValueError(f"Stale drawing policy or duplicate case in {name}")
    return [f"{name}::{case}" for case in cases if case not in retired]


def run_file(row: dict, directory: Path, out: Path) -> dict:
    from regression import publish_summary

    name = row["file"]
    xml = directory / (name.replace("/", "_") + ".xml")
    args = selectors(row)
    env = os.environ.copy()
    if name == "tests/services/test_phase28i_report_stair_approach.py":
        env["Q51_STAIR_REPORT"] = str(out / "stair-contact.json")
    result = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", f"--rootdir={ROOT}", "-c", "pytest.ini",
         "-o", "addopts=", "-p", "no:cacheprovider", f"--junitxml={xml}", *args],
        cwd=ROOT / "src/backend", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if not xml.is_file():
        raise RuntimeError(f"{name} emitted no report (pytest exit {result.returncode})")
    tree = ET.parse(xml)
    cases = list(tree.iter("testcase"))
    failed = [c for c in cases if c.find("failure") is not None or c.find("error") is not None]
    skipped = [c for c in cases if c.find("skipped") is not None]
    for case in failed + skipped:
        locations = re.findall(r"(?m)^((?:tests|app)/[a-zA-Z0-9_/]+\.py:\d+):", case[0].text or "")
        print(name, case.get("name"), case[0].tag, locations[-3:])
    publish_summary(out / xml.name, tree)
    unexpected = [c for c in skipped if name != "tests/governance/test_pdpa_smoke.py"
                  or c.get("name") not in FUTURE_PDPA]
    passed = len(cases) - len(failed) - len(skipped)
    ok = not result.returncode and not failed and not unexpected and passed > 0
    return dict(file=name, passed=passed, failed=len(failed), skipped=len(skipped),
                optional_dxf=row.get("optional_dxf", []), exit=result.returncode, ok=ok)


def isolate_base_downgrade() -> None:
    """Give Wave 0 a private copy before any test changes the migrated service DB."""
    import psycopg2

    conn = psycopg2.connect(host="127.0.0.1", port=5432, dbname="postgres", user="postgres",
                            gssencmode="disable", connect_timeout=5)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            # Fail on an existing database. The job's disposable PG service owns both.
            cur.execute("CREATE DATABASE scaffold_test TEMPLATE scaffold_ci")
    finally:
        conn.close()


def main(group: str) -> None:
    rows = [r for r in inventory() if r["decision"] == "ci"]
    if group == "matrix":
        for row in rows:
            selectors(row)
        print("groups=" + json.dumps(sorted({r["group"] for r in rows})))
        return
    env = os.environ
    selected = [r for r in rows if r["group"] == group]
    if (env.get("GITHUB_ACTIONS") != "true" or env.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or env.get("GITHUB_EVENT_NAME") not in {"push", "pull_request"}
            or env.get("GITHUB_REPOSITORY") != "Pruek-Sang/scaffold" or not selected):
        raise RuntimeError("Q51 requires a registered group on a hosted SCAFFOLD push or PR")
    from regression import local_database, run_suite

    out = ROOT / "_q51_report"
    out.mkdir()
    results = []
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if revision != env["SOURCE_SHA"]:
        raise RuntimeError("Q51 checkout differs from the event source")
    local_database(5432, None)
    with TemporaryDirectory() as tmp:
        run_suite("migrate", Path(tmp))
        if any(row["file"] == WAVE_ZERO for row in selected):
            isolate_base_downgrade()
        for row in selected:
            # Downgrade to base drops admin.roles. Subsequent pytest sessions seed it
            # before their own Alembic fixtures can run, including the Wave 1 suite.
            if row["file"] == WAVE_ZERO:
                local_database(5432, None, "scaffold_test")
            if row["file"] == "tests/live/test_wave_2_3_live.py":
                # This module uses the in-process AsyncClient against the pinned local database.
                env["RUN_LIVE_WAVE23"] = "1"
            try:
                result = run_file(row, Path(tmp), out)
            except (RuntimeError, ValueError, ET.ParseError) as exc:
                print(row["file"], type(exc).__name__, "missing or invalid evidence", flush=True)
                result = dict(file=row["file"], ok=False, error=type(exc).__name__)
            finally:
                env.pop("RUN_LIVE_WAVE23", None)
                if row["file"] == WAVE_ZERO:
                    local_database(5432, None)
                    run_suite("migrate", Path(tmp))
            results.append(result)
            print(result, flush=True)
    report = dict(revision=revision, run=env["GITHUB_RUN_ID"], attempt=env["GITHUB_RUN_ATTEMPT"],
                  group=group, results=results, live=False, closure=False)
    (out / "scope.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as stream:
        print(f"### Q51 · {group} · isolated PostgreSQL · {revision}\n", file=stream)
        print("| File | Passed | Failed | Skipped | Status |\n|---|---:|---:|---:|---|", file=stream)
        for row in results:
            print(f"| {row['file']} | {row.get('passed', '-')} | {row.get('failed', '-')} "
                  f"| {row.get('skipped', '-')} | {'OK' if row['ok'] else 'FAIL'} |", file=stream)
    if not all(row["ok"] for row in results):
        raise RuntimeError("Unsuccessful Q51 modules. See summary and sanitized JUnit reports.")


if __name__ == "__main__":
    main(sys.argv[1])
