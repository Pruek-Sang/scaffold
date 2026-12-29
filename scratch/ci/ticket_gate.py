"""Check GitHub Actions Full receipts for closing commits, including commits before a docs-only tip."""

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
LEGACY_CLOSURES = {
    "1e223cd6355609ac5ff27378e27e692f83715397",
    "ce97c35f3fde84e18f206aa17e5c5668c3a3d291",
}
CIRCLE_CLOSURE = "d178d74b4c48d91b2efd27300153bcbaf9035ee9"
REPO = "Pruek-Sang/scaffold"
WORKFLOW = ".github/workflows/scaffold.yml"
SYNC = "codex/phase28-engineer-ready-cad"
RECEIPTS = "scratch/ci/receipts"
# Initial V1 coverage per suite. A large unrelated suite cannot hide a missing one.
LEGACY_MINIMUM = {"fast": 268, "full": 2224, "vitest": 242, "smoke": 16, "round": 65}
# First reviewed document/2D/3D inventory. Freeze floors independently of later timing edits.
MINIMUM = {"fast": 306, "full": 2021, "vitest": 201, "smoke": 16, "round": 45}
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
        raise RuntimeError("Import Full evidence on main")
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
        ".github",
    )
    if any(path and included(path) for path in [*dirty, *new.split("\0")]):
        raise RuntimeError("Commit the source and request a GitHub Actions Full run before closing")
    return fingerprint("HEAD")


def validate(proof: dict, ticket: int, source: str, *, legacy: bool = False) -> None:
    if proof.get("ticket") != ticket:
        raise RuntimeError(f"Wrong receipt for #{ticket}")
    validate_counts(proof, source, legacy=legacy)


def validate_counts(proof: dict, source: str, *, legacy: bool = False) -> None:
    counts = proof.get("counts", {})
    if (
        proof.get("source_sha256") != source
        or any(counts.get(k, 0) < n for k, n in (LEGACY_MINIMUM if legacy else MINIMUM).items())
        or counts.get("regressions") != 0
        or counts.get("round_failures", 0) != 0
    ):
        raise RuntimeError("Missing, incomplete or stale Full receipt")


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
            source = fingerprint(commit)
            validate(proof, ticket, source, legacy=commit in LEGACY_CLOSURES)
            if commit not in LEGACY_CLOSURES:
                expected = "circleci" if commit == CIRCLE_CLOSURE else "github-actions"
                if proof.get("provider") != expected:
                    raise RuntimeError("Only historical CircleCI evidence or a new GitHub Actions Full receipt is valid")
                revision = proof["revision"]
                if not re.fullmatch(r"[0-9a-f]{40}", revision):
                    raise ValueError("Invalid Full revision")
                git("merge-base", "--is-ancestor", revision, commit)
                if fingerprint(revision) != source:
                    raise ValueError("Full and closing commit differ")
                validate_hosted(proof, revision, source)


def check_reports(directory: Path) -> dict[str, int]:
    counts = {}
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
        counts[name] = len(cases)
        print(f"{name} passed: {len(cases)}")
    return counts


def valid_groups(groups, tiers, counts):
    from full_matrix import PARTS

    return (
        isinstance(groups, list) and len(groups) == PARTS
        and all(isinstance(g, dict) and set(g) == set(tiers)
                and all(type(n) is int and n > 0 for n in g.values()) for g in groups)
        and all(sum(g[t] for g in groups) == counts.get(t) for t in tiers)
    )


def validate_hosted(proof: dict, sha: str, source: str) -> None:
    import full_matrix

    sizes = proof.get("groups", [])
    counts = proof.get("counts", {})
    if (
        not (
            (proof.get("provider") == "circleci"
             and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", proof.get("workflow", "")))
            or (proof.get("provider") == "github-actions"
                and proof.get("repository") == REPO and proof.get("path") == WORKFLOW
                and re.fullmatch(r"[1-9][0-9]*", proof.get("workflow", ""))
                and re.fullmatch(r"[1-9][0-9]*", proof.get("attempt", "")))
        )
        or proof.get("revision") != sha
        or proof.get("source_sha256") != source
        or not re.fullmatch(r"[0-9a-f]{64}", proof.get("inventory", ""))
        or not isinstance(sizes, list) or len(sizes) != full_matrix.PARTS
        or not valid_groups(sizes, ("full", "round"), counts)
        or not valid_groups(proof.get("fast_groups"), ("fast",), counts)
        or counts.get("round_failures") != 0
    ):
        raise ValueError("Invalid hosted Full receipt")
    validate_counts(proof, source)


def emit_full(directory: Path, counts: dict[str, int], record: dict) -> None:
    import full_matrix
    import os

    if (os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("GITHUB_WORKFLOW_REF") != f"{REPO}/{WORKFLOW}@refs/heads/main"):
        raise ValueError("Only main can issue Full receipts")
    stamp = full_matrix.identity()
    sha, source = stamp["sha"], stamp["source_sha256"]
    totals = {t: sum(g[t] for g in record["groups"]) for t in ("full", "round")}
    proof = {
        **record, "provider": "github-actions", "repository": REPO,
        "path": WORKFLOW, "attempt": stamp["attempt"], "revision": sha, "workflow": stamp["workflow"],
        "source_sha256": source,
        "counts": {**counts, **totals, "regressions": 0, "round_failures": 0},
    }
    validate_hosted(proof, sha, source)
    (directory / "full-receipt.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf8")
    print("GitHub Actions Full receipt", json.dumps(proof))


def verify_remote_receipt(proof: dict, revision: str) -> None:
    """Match the exact main dispatch, attempt, jobs and unmodified uploaded artifact."""
    from io import BytesIO
    from zipfile import ZipFile

    if proof.get("provider") != "github-actions":
        raise RuntimeError("New receipts require GitHub Actions")
    run_id, attempt = proof["workflow"], proof["attempt"]
    if any(not re.fullmatch(r"[1-9][0-9]*", x) for x in (run_id, attempt)):
        raise RuntimeError("Invalid workflow run or attempt")
    api = f"repos/{REPO}/actions"

    def fetch(path: str) -> bytes:
        return subprocess.check_output(["gh", "api", f"{api}/{path}"])

    base = f"runs/{run_id}"
    run = json.loads(fetch(base))
    if (run.get("head_sha") != revision or run.get("head_branch") != "main"
            or run.get("head_repository", {}).get("full_name") != REPO
            or run.get("path") != WORKFLOW or run.get("event") != "workflow_dispatch"
            or str(run.get("run_attempt")) != attempt or run.get("conclusion") != "success"):
        raise RuntimeError("Not a completed successful main dispatch for this checkout")
    jobs = json.loads(fetch(f"{base}/attempts/{attempt}/jobs?per_page=100"))
    required = {
        "verify-source", "backend-lint-and-fast-tests", "frontend-verify-and-build",
        "gateway-docker-and-ephemeral-audit", "master-red-ledger", "viewer-evidence", "room-swap-journey", "web-documents",
        "web-limits (hip right)", "web-limits (muji right)", "web-limits (hip left)",
        *(f"{tier}-regression ({index})" for tier in ("fast", "full") for index in range(4)),
    }
    successful = {job["name"] for job in jobs["jobs"] if job["conclusion"] == "success"}
    if len(jobs["jobs"]) != jobs["total_count"] or not required <= successful:
        raise RuntimeError("Missing required GitHub jobs on this attempt")
    artifacts = json.loads(fetch(f"{base}/artifacts?name=full-receipt-{attempt}"))
    matches = [a for a in artifacts["artifacts"] if a["name"] == f"full-receipt-{attempt}" and not a["expired"]]
    if len(matches) != 1:
        raise RuntimeError("Expected one current main receipt artifact")
    with ZipFile(BytesIO(fetch(f"artifacts/{int(matches[0]['id'])}/zip"))) as archive:
        if archive.namelist() != ["full-receipt.json"] or json.loads(archive.read("full-receipt.json")) != proof:
            raise RuntimeError("Receipt differs from the uploaded evidence")


def import_full(path: Path, ticket: int) -> None:
    """Bind the main workflow artifact to the tested checkout before closeout."""
    source = local_source()
    revision = git("rev-parse", "HEAD")
    proof = json.loads(path.read_text(encoding="utf8"))
    validate_hosted(proof, revision, source)
    verify_remote_receipt(proof, revision)
    if git("rev-parse", "HEAD") != revision or local_source() != source:
        raise RuntimeError("Checkout changed during receipt verification")
    target = ROOT / RECEIPTS / f"{ticket}.json"
    target.write_text(json.dumps({**proof, "ticket": ticket}, indent=2) + "\n", encoding="utf8")
    print(f"Include {target.relative_to(ROOT)} in the closing commit")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "push", "reports", "import-full"))
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--ticket", type=int)
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.action == "reports":
        directory = ROOT / "_cb_live_report"
        import full_matrix

        record = full_matrix.merge(directory, args.full)
        counts = check_reports(directory)
        if args.full:
            emit_full(directory, counts, record)
        return
    if args.action == "import-full":
        if not args.ticket or args.ticket < 1 or not args.file:
            parser.error("import-full needs --ticket and --file")
        import_full(args.file, args.ticket)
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
