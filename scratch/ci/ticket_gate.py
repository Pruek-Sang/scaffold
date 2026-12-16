"""Check local Full receipts for closing commits, including commits before a docs-only tip."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
START = "6cc7e9111c744f7a4f3a7ddb5225799ef332dc33"
SYNC = "codex/phase28-engineer-ready-cad"
RECEIPTS = "scratch/ci/receipts"
# Initial V1 coverage per suite. A large unrelated suite cannot hide a missing one.
MINIMUM = {"fast": 268, "full": 2224, "vitest": 242, "smoke": 16, "round": 65}
HANDOFF = {
    "AGENTS.md",
    ".planning/STATE.md",
    "scratch/p14-audit-1212/resume1212/CHECKPOINT.md",
    "src/docs/outputs/ACTIVE_RELAY_BOARD.md",
    "src/docs/outputs/ACTIVE_RELAY_BOARD.json",
    "src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md",
    "src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md",
}
CLOSING = re.compile(
    r"\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?)\s*:?\s+"
    r"(?:(?:Pruek-Sang/scaffold)?#|https://github\.com/Pruek-Sang/scaffold/issues/)(\d+)\b",
    re.IGNORECASE,
)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf8").rstrip("\n")


def included(path: str) -> bool:
    # May edit handoff notes after running Full. Keep specs, price data, tests and CI hashed.
    return path not in HANDOFF and not path.startswith(f"{RECEIPTS}/")


def fingerprint(tree: str) -> str:
    # Git object IDs handle Windows CRLF and Linux LF identically.
    entries = git("ls-tree", "-r", "-z", tree).split("\0")
    rows = [row for row in entries if row and included(row.split("\t", 1)[1])]
    if not rows:
        raise ValueError("Missing source tree")
    return hashlib.sha256("\0".join(rows).encode()).hexdigest()


def local_source() -> str:
    if git("branch", "--show-current") != "main":
        raise RuntimeError("Run Full from main")
    # Test committed code. Stage the receipt and handoff in the subsequent closing commit.
    dirty = git("diff", "--name-only", "-z", "HEAD").split("\0")
    new = git(
        "ls-files",
        "--others",
        "--exclude-standard",
        "-z",
        "--",
        "src",
        "scratch/ci",
        ".circleci",
    )
    if any(path and included(path) for path in [*dirty, *new.split("\0")]):
        raise RuntimeError("Commit source changes first, then run Full before closing")
    return fingerprint("HEAD")


def write_receipt(ticket: int, source: str, counts: dict[str, int]) -> None:
    if local_source() != source:
        raise RuntimeError("Sources changed during Full. Verify again.")
    proof = {"ticket": ticket, "source_sha256": source, "counts": counts}
    validate(proof, ticket, source)
    path = ROOT / RECEIPTS / f"{ticket}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf8")
    print(f"Include {path.relative_to(ROOT)} in the closing commit")


def validate(proof: dict, ticket: int, source: str) -> None:
    counts = proof.get("counts", {})
    if (
        proof.get("ticket") != ticket
        or proof.get("source_sha256") != source
        or any(counts.get(k, 0) < n for k, n in MINIMUM.items())
        or counts.get("regressions") != 0
        or counts.get("round_failures", 0) != 0
    ):
        raise RuntimeError(f"Missing, incomplete or stale Full receipt for #{ticket}")


def verify(head: str) -> None:
    # A history boundary avoids retesting old closures. A shallow checkout must not bypass this.
    git("merge-base", "--is-ancestor", START, head)
    history = git("log", "--format=%H%x00%B", "-z", f"{START}..{head}").split("\0")
    for commit, message in zip(history[::2], history[1::2]):
        for match in CLOSING.finditer(message):
            ticket = int(match[1])
            path = f"{RECEIPTS}/{ticket}.json"
            print(f"Checking #{ticket} at {commit[:12]} with {path}", flush=True)
            proof = json.loads(git("show", f"{commit}:{path}"))
            validate(proof, ticket, fingerprint(commit))


def check_reports(directory: Path) -> None:
    for name, filename in {
        "fast": "regression-fast.xml",
        "vitest": "01b-frontend-vitest.xml",
        "smoke": "01d-frontend-smoke.xml",
    }.items():
        cases = list(ET.parse(directory / filename).iter("testcase"))
        if len(cases) < MINIMUM[name] or any(
            c.find(k) is not None
            for c in cases
            for k in ("failure", "skipped", "error")
        ):
            raise RuntimeError(f"Incomplete or failed {name} suite")
        print(f"{name} passed: {len(cases)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "push", "reports"))
    args = parser.parse_args()
    if args.action == "reports":
        check_reports(ROOT / "_cb_live_report")
        return
    head = git("rev-parse", "HEAD")
    verify(head)
    print("Closing commit checks passed", flush=True)
    if args.action == "push":
        if git("branch", "--show-current") != "main" or git("rev-parse", SYNC) != head:
            raise RuntimeError("Sync the existing local branches first")
        # Send only the exact revision inspected above. No force update and no branch creation.
        for branch in ("main", SYNC):
            remote = git(
                "ls-remote", "--exit-code", "--heads", "origin", f"refs/heads/{branch}"
            )
            git("merge-base", "--is-ancestor", remote.split()[0], head)
        git(
            "push",
            "--atomic",
            "origin",
            f"{head}:refs/heads/main",
            f"{head}:refs/heads/{SYNC}",
        )


if __name__ == "__main__":
    main()
