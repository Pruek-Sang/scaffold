"""Run every CAD CI partition locally, with bounded subprocess concurrency."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import sys

from cad_shards import GROUPS, ROOT, audit_reports


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "scratch") or output.exists():
        raise ValueError("Require a fresh owned scratch evidence directory")
    output.mkdir(parents=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()

    def run(group: int) -> tuple[int, int]:
        command = [sys.executable, str(ROOT / "scratch/ci/cad_shards.py"), "run",
                   "--suite", "cad", "--group", str(group), "--local",
                   "--output", str(output / f"cad-{group}.json")]
        with (output / f"cad-{group}.log").open("w", encoding="utf-8") as log:
            completed = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        return group, completed.returncode

    completed_groups = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(run, group) for group in range(1, GROUPS["cad"] + 1)]
        for future in as_completed(futures):
            group, code = future.result()
            completed_groups.append({"group": group, "exit_code": code})
            print(json.dumps({"scope": "LOCAL_NOT_HOSTED_OR_DEPLOYED", "group": group,
                              "exit_code": code}), flush=True)
    result = {"scope": "LOCAL_NOT_HOSTED_OR_DEPLOYED", "revision": revision,
              "workers": args.workers, "groups": sorted(completed_groups, key=lambda row: row["group"])}
    (output / "completion.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if any(row["exit_code"] != 0 for row in completed_groups):
        print("LOCAL_CAD_SHARDS_FAILED: inspect all preserved per-group logs and JUnit", flush=True)
        return 1
    records = [json.loads((output / f"cad-{group}.json").read_text(encoding="utf-8"))
               for group in range(1, GROUPS["cad"] + 1)]
    audit = audit_reports(records, suite="cad", expected_revision=revision,
                          run_id=os.environ.get("GITHUB_RUN_ID", "local"),
                          attempt=os.environ.get("GITHUB_RUN_ATTEMPT", "1"), mode="local")
    (output / "coverage-audit.json").write_text(json.dumps({"scope": result["scope"], **audit}, indent=2),
                                               encoding="utf-8")
    print(json.dumps(audit), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
