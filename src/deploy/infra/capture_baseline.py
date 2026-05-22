#!/usr/bin/env python3
"""
capture_baseline.py — Cloud Run baseline capture + traffic normalization.

Called from the CD pipeline rollback-baseline step. Reads full service
JSON from stdin, outputs baseline revision to stdout, and optionally
normalizes spec.traffic if it references a non-Ready revision.

Usage (from CD pipeline):
  gcloud run services describe SERVICE --region=REGION --project=PROJECT \
    --format=json --quiet | python3 capture_baseline.py \
      [--normalize-if-needed] [--baseline BASELINE]

When --normalize-if-needed is set, the script will:
  1. Check spec.traffic for any revision != BASELINE with >0%
  2. If found, check its Ready condition (by type 'Ready')
  3. If not Ready=True, call gcloud update-traffic to normalize to BASELINE
  4. Verify BASELINE itself is Ready=True before returning

Output: baseline revision name to stdout, or empty if none found.
Exits non-zero if baseline is non-Ready.
"""
import json
import subprocess
import sys


def main() -> None:
    args = sys.argv[1:]
    normalize_if_needed = "--normalize-if-needed" in args
    baseline_arg = None
    for a in args:
        if a.startswith("--baseline="):
            baseline_arg = a.split("=", 1)[1]

    data = json.load(sys.stdin)
    status_traffic = data.get("status", {}).get("traffic", [])
    spec_traffic = data.get("spec", {}).get("traffic", [])

    # Determine baseline: highest-percent revision in status.traffic
    baseline = baseline_arg or ""
    if not baseline:
        best_rev = ""
        best_pct = 0
        for entry in status_traffic:
            pct = entry.get("percent", 0)
            rev = entry.get("revisionName", "")
            if rev and pct > best_pct:
                best_pct = pct
                best_rev = rev
        baseline = best_rev

    if not baseline:
        print("", end="")
        return

    # Verify baseline itself is Ready=True before it can be used as a rollback
    # or normalization target. Never update traffic toward an unready baseline.
    baseline_ready = _get_revision_ready(baseline)
    if baseline_ready != "True":
        print(
            f"FAIL: Baseline {baseline} has Ready={baseline_ready}",
            file=sys.stderr,
        )
        sys.exit(1)

    # Normalize spec.traffic if requested
    if normalize_if_needed:
        normalized = False
        for entry in spec_traffic:
            rev = entry.get("revisionName", "")
            pct = entry.get("percent", 0)
            if rev and pct > 0 and rev != baseline:
                # Check the referenced revision's Ready condition
                ready = _get_revision_ready(rev)
                if ready != "True":
                    print(
                        f"Normalizing {rev} (Ready={ready}) -> {baseline}",
                        file=sys.stderr,
                    )
                    _update_traffic(baseline)
                    normalized = True
                    break
        if normalized:
            print(f"Normalized traffic to {baseline}=100", file=sys.stderr)

    print(baseline, end="")


def _get_revision_ready(revision: str) -> str:
    """Return the Ready condition status for a revision."""
    # We need service name, region, project — these are retrieved from
    # previous CLI calls. For the Python helper, we read them from env.
    region = _get_env("GCP_REGION", "asia-southeast1")
    project = _get_env("GCP_PROJECT_ID", "gen-lang-client-0658701327")
    try:
        result = subprocess.run(
            [
                "gcloud",
                "run",
                "revisions",
                "describe",
                revision,
                "--region",
                region,
                "--project",
                project,
                "--format",
                "json",
                "--quiet",
            ],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        print(f"FAIL: could not execute gcloud for revision {revision}: {exc}", file=sys.stderr)
        return ""
    if result.returncode != 0:
        return ""
    data = json.loads(result.stdout)
    for condition in data.get("status", {}).get("conditions", []):
        if condition.get("type") == "Ready":
            return condition.get("status", "")
    return ""


def _update_traffic(baseline: str) -> None:
    """Normalize service traffic to 100% on baseline."""
    service = _get_env("SCAFFOLD_SERVICE", "")
    if not service:
        print("FAIL: SCAFFOLD_SERVICE env not set for normalization", file=sys.stderr)
        sys.exit(1)
    region = _get_env("GCP_REGION", "asia-southeast1")
    project = _get_env("GCP_PROJECT_ID", "gen-lang-client-0658701327")
    subprocess.run(
        [
            "gcloud",
            "run",
            "services",
            "update-traffic",
            service,
            "--region",
            region,
            "--project",
            project,
            f"--to-revisions={baseline}=100",
            "--quiet",
        ],
        check=True,
    )


def _get_env(name: str, default: str = "") -> str:
    import os
    return os.environ.get(name, default)


if __name__ == "__main__":
    main()
