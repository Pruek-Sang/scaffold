"""Tell a push about a test that no list knows, before main Full finds it an hour later.

Files: each backend test module belongs to a suite, a CI script or the reviewed `unlisted_tests.json`.
Cases: Fast collects the Full and ROUND modules without running them and compares the reviewed identities.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UNLISTED = HERE / "unlisted_tests.json"
MODULE = re.compile(r"tests/[\w/]+\.py")


def modules(root: Path = ROOT) -> set[str]:
    base = root / "src/backend"
    return {path.relative_to(base).as_posix() for path in (base / "tests").rglob("test_*.py")}


def named_by_ci(root: Path = ROOT) -> set[str]:
    """Modules that a suite or a runner script names."""
    from q51 import registered_files

    files = [root / "scratch/ci/regression_suites.json", root / "scratch/ci/regression.py",
             root / ".github/workflows/scaffold.yml", *(root / "scratch/ci/github").glob("*.sh"),
             root / "scratch/ci/github/worker.py"]
    registered = {name for path in files for line in path.read_text(encoding="utf8").splitlines()
                  if not line.lstrip().startswith("#") for name in MODULE.findall(line)}
    q51 = registered_files(root)
    if overlap := registered & q51:
        raise ValueError(f"Review duplicate Q51 registrations: {sorted(overlap)}")
    return registered | q51


def file_problems(present: set[str], named: set[str], unlisted: list[str]) -> list[str]:
    known = set(unlisted)
    problems = [f"{name} runs in no CI list. Add it to regression_suites.json and to backend.sh for Fast"
                for name in sorted(present - named - known)]
    problems += [f"{name} is in unlisted_tests.json but no longer exists" for name in sorted(known - present)]
    problems += [f"{name} runs in CI now. Remove it from unlisted_tests.json" for name in sorted(known & named)]
    return problems


def misplaced_cases(suites: dict, tiers: dict) -> list[str]:
    """Reviewed cases that no executor of their tier collects. The ledger on main would stop on them."""
    problems = []
    for tier, history in tiers.items():
        own = {name.removeprefix("src/backend/") for name in suites.get(tier, [])}
        for name in sorted({case.split("::")[0] for case in history.get("additions", [])} - own):
            problems.append(f"{tier}: {name} has reviewed cases but is not in this suite")
    return problems


def case_problem(tier: str, nodes: list[str], history: dict) -> str | None:
    from full_matrix import verify_inventory

    try:
        verify_inventory(tier, nodes, history)
    except ValueError as error:
        added = set(history.get("additions", []))
        lost = sorted(added - set(nodes))
        extra = len([n for n in nodes if n not in added]) - history["count"]
        # A reviewed module with a new case is the usual cause, so name the modules that take additions.
        return (f"{tier}: {error}. {max(extra, 0)} collected cases have no reviewed ID in regression_timings.json"
                + (f". Reviewed but not collected: {', '.join(lost)}" if lost else ""))
    return None


def collected(files: list[str]) -> list[str]:
    import pytest

    class Names:
        nodes: list[str] = []

        def pytest_collection_finish(self, session):
            self.nodes = [item.nodeid for item in session.items]

    names = Names()
    code = pytest.main(["-c", str(ROOT / "src/backend/pytest.ini"), "-o", "addopts=", "--collect-only", "-qq",
                        *(str(ROOT / name) for name in files)], plugins=[names])
    if code or not names.nodes:
        raise SystemExit(f"Collection failed with exit {code}")
    return names.nodes


def main() -> int:
    from full_matrix import TIERS, active_nodes

    problems = file_problems(modules(), named_by_ci(), json.loads(UNLISTED.read_text(encoding="utf8")))
    suites = json.loads((HERE / "regression_suites.json").read_text(encoding="utf8"))
    timings = json.loads((HERE / "regression_timings.json").read_text(encoding="utf8"))["tiers"]
    scope = json.loads((HERE / "document_scope.json").read_text(encoding="utf8"))
    problems += misplaced_cases(suites, timings)
    nodes = collected([name for tier in TIERS["full"] for name in suites[tier]])
    for tier in TIERS["full"]:
        own = {name.removeprefix("src/backend/") for name in suites[tier]}
        problem = case_problem(tier, active_nodes([n for n in nodes if n.split("::")[0] in own], scope), timings[tier])
        problems += [problem] if problem else []
    print("\n".join(problems) or "Every backend test module and Full case is registered")
    return bool(problems)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    sys.exit(main())
