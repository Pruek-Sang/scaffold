"""Plan and audit disjoint GitHub Actions regression groups with a database per executor."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from time import monotonic
import xml.etree.ElementTree as ET

from round_guard import BASELINE, check_round
from ticket_gate import fingerprint, git

PARTS = 4
TIERS = {"fast": ("fast",), "full": ("full", "round")}
TIMINGS = Path(__file__).with_name("regression_timings.json")
SUITES = Path(__file__).with_name("regression_suites.json")
ROOT = Path(__file__).resolve().parents[2]


def digest(names: list[str]) -> str:
    return sha256(json.dumps(sorted(names), ensure_ascii=True).encode()).hexdigest()


def case_name(node: str) -> str:
    """Keep parameters intact, including embedded dots, brackets and double colons."""
    address, sep, params = node.partition("[")
    module, *parts = address.split("::")
    classname = ".".join([module.removesuffix(".py").replace("/", "."), *parts[:-1]])
    return classname + "::" + parts[-1] + sep + params


def unit(tier: str, node: str) -> str:
    # Keep module fixtures together. The roundtrip tests use isolated projects
    # and idempotent migrations. Keep all parameters of each scenario together.
    # Semantic ZIP cases have function-scoped projects, users and design runs.
    # Keep the full audience parameter set together while distributing independent projects.
    # Each room swap case builds its own house and project for several minutes, so the
    # four cases are spread over the groups instead of filling one group's time limit.
    # Each layout promotion case owns a function-scoped project too. Keep
    # concurrent requests inside a case together, but schedule projects separately.
    if tier == "fast" and node.startswith("tests/api/test_layout_promotion.py::"):
        return node
    if node.startswith("tests/api/test_brief_configuration.py::test_room_swap_recalculates_the_house_and_swaps_back["):
        return node
    if tier == "round" or node.startswith((
        "tests/api/test_brief_configuration.py::", "tests/semantic/test_zip_packages.py::",
    )):
        return node.partition("[")[0]
    return node.split("::")[0]


def schedule(mode: str, collected: dict[str, list[str]]) -> dict[str, int]:
    """Longest processing time first. Each group sees the same unsplit collection."""
    timings = json.loads(TIMINGS.read_text(encoding="utf8"))["tiers"]
    weights = {}
    for tier in TIERS[mode]:
        # Full modules and ROUND functions compete for the same four slots.
        # Workers collect each tier in its own process to preserve fixture scope.
        seconds = timings[tier]["seconds"]
        keys = {unit(tier, n) for n in collected[tier]} if tier in collected else set(seconds)
        for key in keys:
            if key in weights:
                raise ValueError("Duplicate scheduling unit")
            weights[key] = seconds.get(key, 1.0)
    loads = [0.0] * PARTS
    owners = {}
    for key in sorted(weights, key=lambda k: (-weights[k], k)):
        index = loads.index(min(loads))
        loads[index] += weights[key]
        owners[key] = index
    return owners


def assignment(tier: str, nodes: list[str], index: int) -> list[str]:
    suites = json.loads(SUITES.read_text(encoding="utf8"))
    files = [f for paths in suites.values() for f in paths]
    expected = {f.removeprefix("src/backend/") for f in suites[tier]}
    if (len(set(files)) != len(files) or len(set(nodes)) != len(nodes)
            or {n.split("::")[0] for n in nodes} != expected):
        raise ValueError(f"Missing or duplicate module or node in {tier}")
    mode = "fast" if tier == "fast" else "full"
    owners = schedule(mode, {tier: nodes})
    return [n for n in nodes if owners[unit(tier, n)] == index]


def active_nodes(nodes: list[str], scope: dict) -> list[str]:
    """Retire only reviewed identities. A new case in a mixed module stays active."""
    retired = {f"{path}::{name}" for path, tests in scope["retired_tests"].items() for name in tests}
    modules = set(scope["retired_modules"])
    selected = []
    for node in nodes:
        address = node.partition("[")[0]
        if address.split("::")[0] in modules:
            raise ValueError("Archived interchange module was re-registered")
        if address not in retired:
            selected.append(node)
    return selected


class Execution:
    def __init__(self, path: Path, tier: str, index: int):
        self.path = path
        self.tier = tier
        self.index = index
        self.phases: dict[str, list[str]] = {}
        self.nodes: list[str] = []
        self.selected: list[str] = []
        self.failed = False

    def partition(self, config, items):
        scope = json.loads(SUITES.with_name("document_scope.json").read_text(encoding="utf8"))
        self.nodes = active_nodes([item.nodeid for item in items], scope)
        self.selected = assignment(self.tier, self.nodes, self.index)
        selected = set(self.selected)
        removed = [item for item in items if item.nodeid not in selected]
        items[:] = [item for item in items if item.nodeid in selected]
        if removed:
            config.hook.pytest_deselected(items=removed)

    def pytest_runtest_logreport(self, report):
        self.phases.setdefault(report.nodeid, []).append(report.when)
        if not report.passed or hasattr(report, "wasxfail"):
            self.failed = True

    def pytest_sessionfinish(self, session, exitstatus):
        if exitstatus or self.failed or not self.selected:
            return
        if (set(self.selected) != self.phases.keys()
                or any(p != ["setup", "call", "teardown"] for p in self.phases.values())):
            raise ValueError("Missing, repeated or incomplete execution")
        self.path.write_text(json.dumps({
            "collection": self.nodes, "phases": self.phases,
        }), encoding="utf8")


def identity() -> dict:
    sha = os.environ.get("GITHUB_SHA", "")
    workflow = os.environ.get("GITHUB_RUN_ID", "")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != "Pruek-Sang/scaffold"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or not re.fullmatch(r"[0-9a-f]{40}", sha)
            or not re.fullmatch(r"[1-9][0-9]*", workflow)
            or not re.fullmatch(r"[1-9][0-9]*", attempt)
            or git("rev-parse", "HEAD") != sha or git("diff", "--name-only", "HEAD")):
        raise ValueError("Unexpected GitHub workflow or tracked sources")
    return {"sha": sha, "workflow": workflow, "attempt": attempt, "source_sha256": fingerprint(sha)}


def full_environments() -> dict[str, dict[str, str]]:
    """Clone the migrated, seeded, idle DB before either pytest process starts."""
    import psycopg2
    import regression

    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("Only create the second test database on GitHub Actions main")
    conn = psycopg2.connect(
        host="127.0.0.1", port=5432, dbname="postgres", user="postgres",
        gssencmode="disable", connect_timeout=5,
    )
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            # Existing databases must fail closed. Never drop or reuse one.
            cur.execute("CREATE DATABASE scaffold_test TEMPLATE scaffold_ci")
    finally:
        conn.close()
    environments = {}
    for tier, database in (("round", "scaffold_test"), ("full", "scaffold_ci")):
        regression.local_database(5432, None, database)
        tmp = tempfile.mkdtemp(prefix=f"{tier}-")
        environments[tier] = dict(os.environ, TMPDIR=tmp, XDG_CACHE_HOME=f"{tmp}/cache")
    return environments


def parallel_full(directory: Path, index: int, environments: dict[str, dict[str, str]]) -> None:
    import regression

    for key in ("DATABASE_URL", "TMPDIR", "XDG_CACHE_HOME"):
        if not environments["full"].get(key) or not environments["round"].get(key):
            raise ValueError("Incomplete worker environment")
        if environments["full"][key] == environments["round"][key]:
            raise ValueError("Shared regression resource")
    # The wrappers wait on two independent Python processes. Both must finish
    # before the node can publish its identity, even when the other one fails.
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(regression.run_suite, tier, directory, part=index, env=environments[tier])
            for tier in TIERS["full"]
        ]
        for job in jobs:
            job.result()


def run_node(mode: str) -> None:
    import regression

    stamp = identity()
    index = int(os.environ["SCAFFOLD_NODE_INDEX"])
    if int(os.environ["SCAFFOLD_NODE_TOTAL"]) != PARTS or index not in range(PARTS):
        raise ValueError("Expected four isolated executors")
    if mode == "full" and os.environ["GITHUB_REF"] != "refs/heads/main":
        raise ValueError("Full requires main")
    directory = ROOT / "_cb_live_report" / "matrix" / mode / str(index)
    directory.mkdir(parents=True, exist_ok=False)
    start = monotonic()
    regression.local_database(5432, None)
    os.environ.pop("PYTEST_ADDOPTS", None)
    regression.run_suite("migrate", directory)
    if mode == "full":
        parallel_full(directory, index, full_environments())
    else:
        regression.run_suite("fast", directory, part=index)
    if identity() != stamp:
        raise ValueError("Source changed during execution")
    (directory / "identity.json").write_text(json.dumps({
        **stamp, "index": index, "mode": mode,
    }), encoding="utf8")
    print(f"{mode} node {index}: {monotonic() - start:.1f}s including DB preparation")


def junit(path: Path) -> list[str]:
    tree = ET.parse(path)
    cases = list(tree.iter("testcase"))
    if not cases or any(c.find(k) is not None for c in cases for k in ("failure", "error", "skipped")):
        raise ValueError(f"Missing or failed cases in {path.name}")
    return [c.attrib["classname"] + "::" + c.attrib["name"] for c in cases]


def verify_inventory(tier: str, nodes: list[str], original: dict) -> None:
    # Adding two cases must never mask a deleted parameter. Permit reviewed
    # additions by exact node ID and keep the entire frozen inventory digest.
    additions = original.get("additions", [])
    added = set(additions)
    if len(added) != len(additions) or not added.issubset(nodes):
        raise ValueError(f"{tier} reviewed additions are missing or duplicated")
    base = [case_name(node) for node in nodes if node not in added]
    if (len(nodes) != len(set(nodes)) or len(base) != original["count"]
            or digest(base) != original["inventory"]):
        raise ValueError(f"{tier} baseline changed without an inventory review")
    print(f"{tier} verified {len(base)} original cases and {len(added)} reviewed additions")


def audit(root: Path, stamp: dict, mode: str) -> dict:
    if {p.name for p in root.iterdir()} != {str(i) for i in range(PARTS)}:
        raise ValueError("Expected exactly four groups")
    history = json.loads(TIMINGS.read_text(encoding="utf8"))["tiers"]
    inventory = {}
    seen: set[str] = set()
    groups = []
    for index in range(PARTS):
        directory = root / str(index)
        data = json.loads((directory / "identity.json").read_text(encoding="utf8"))
        if data != {**stamp, "index": index, "mode": mode}:
            raise ValueError("Mixed or stale group identity")
        counts = {}
        for tier in TIERS[mode]:
            proof = json.loads((directory / f"{tier}.json").read_text(encoding="utf8"))
            nodes = proof["collection"]
            if inventory.setdefault(tier, sorted(nodes)) != sorted(nodes):
                raise ValueError("Executors disagree on unpartitioned inventory")
            selected = assignment(tier, nodes, index)
            if proof["phases"] != {n: ["setup", "call", "teardown"] for n in selected}:
                raise ValueError("Incorrect execution phases")
            actual = junit(directory / f"regression-{tier}.xml")
            if (Counter(actual) != Counter(map(case_name, selected))
                    or len(set(actual)) != len(actual) or seen.intersection(actual)):
                raise ValueError("Unexpected, repeated or missing JUnit identity")
            seen.update(actual)
            counts[tier] = len(actual)
        groups.append(counts)
    expected = [case_name(n) for nodes in inventory.values() for n in nodes]
    if Counter(expected) != Counter(list(seen)):
        raise ValueError("Partition did not cover the original inventory exactly once")
    for tier, nodes in inventory.items():
        verify_inventory(tier, nodes, history[tier])
    if mode == "full":
        paths = [root / str(i) / "regression-round.xml" for i in range(PARTS)]
        baseline = json.loads(BASELINE.read_text(encoding="utf8"))
        if set(inventory["round"]) != set(baseline) or any(check_round(paths).values()):
            raise ValueError("ROUND inventory or result mismatch")
    return {"groups": groups, "inventory": digest(expected)}


def merge(directory: Path, full: bool) -> dict | None:
    stamp = identity()
    if (directory / "source.sha").read_text().strip() != stamp["sha"]:
        raise ValueError("Workspace source mismatch")
    root = directory / "matrix"
    if {p.name for p in root.iterdir()} != ({"fast", "full"} if full else {"fast"}):
        raise ValueError("Unexpected regression tiers")
    regular = set(junit(directory / "01-backend-fast.xml"))
    fast = audit(root / "fast", stamp, "fast")
    print("Fast groups", fast["groups"])
    merged = ET.Element("testsuites")
    for path in sorted(root.glob("fast/*/regression-fast.xml")):
        merged.extend(ET.parse(path).getroot().findall("testsuite"))
    ET.ElementTree(merged).write(directory / "regression-fast.xml", encoding="utf8")
    names = set(junit(directory / "regression-fast.xml"))
    if full:
        record = audit(root / "full", stamp, "full")
        for path in root.glob("full/*/regression-*.xml"):
            names.update(junit(path))
    if regular.intersection(names):
        raise ValueError("A normal pytest contract ran twice")
    # A second solar SLD pass intentionally checks that no conftest is required.
    standalone = set(junit(directory / "01c-backend-catalog-sld.xml"))
    if any(not n.startswith("tests.services.test_phase28i_report_solar_sld::")
           for n in standalone.intersection(names | regular)):
        raise ValueError("Unregistered standalone overlap")
    if full:
        return {**record, "fast_groups": fast["groups"]}
    return None


if __name__ == "__main__":
    run_node(sys.argv[1])
