"""Summarize JUnit XML / cad_shards JSON receipts for Cloud Build CI and GitHub.

Anti-cheat (fail-closed) rules:
- Fails if no reports match or zero tests executed.
- Fails if any test fails or errors.
- Fails if skipped count exceeds --max-skipped (default: 0).
- Fails if total executed tests is below --min-tests (when specified).

Optional GitHub integration (uses GITHUB_TOKEN env var when set):
- Updates GitHub Commit Status with exact passed/failed/skipped counts and live
  Cloud Build log URL.
- Creates or updates a single sticky PR comment when --pr-number is supplied.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree


@dataclass(frozen=True)
class SuiteSummary:
    name: str
    tests: int
    failures: int
    errors: int
    skipped: int
    time_sec: float
    failed_cases: tuple[str, ...]
    skipped_cases: tuple[str, ...]

    @property
    def passed(self) -> int:
        return max(0, self.tests - self.failures - self.errors - self.skipped)


def parse_junit_file(path: Path) -> SuiteSummary:
    tree = ElementTree.parse(path)
    root = tree.getroot()
    if root.tag == "testsuite":
        suites = [root]
    elif root.tag == "testsuites":
        suites = list(root.findall("testsuite"))
    else:
        raise ValueError(f"Unsupported JUnit root tag '{root.tag}' in {path}")

    tests = 0
    failures = 0
    errors = 0
    skipped = 0
    time_sec = 0.0
    failed_cases: list[str] = []
    skipped_cases: list[str] = []

    for suite in suites:
        tests += int(suite.attrib.get("tests", 0))
        failures += int(suite.attrib.get("failures", 0))
        errors += int(suite.attrib.get("errors", 0))
        skipped += int(suite.attrib.get("skipped", 0))
        time_sec += float(suite.attrib.get("time", 0.0) or 0.0)
        for case in suite.findall("testcase"):
            classname = case.attrib.get("classname", "")
            name = case.attrib.get("name", "")
            label = f"{classname}::{name}" if classname else name
            failure_el = case.find("failure")
            error_el = case.find("error")
            skipped_el = case.find("skipped")
            if failure_el is not None:
                msg = (failure_el.attrib.get("message") or "").strip().splitlines()
                suffix = f" — {msg[0][:140]}" if msg else ""
                failed_cases.append(f"[FAIL] {label}{suffix}")
            elif error_el is not None:
                msg = (error_el.attrib.get("message") or "").strip().splitlines()
                suffix = f" — {msg[0][:140]}" if msg else ""
                failed_cases.append(f"[ERROR] {label}{suffix}")
            elif skipped_el is not None:
                msg = (skipped_el.attrib.get("message") or "").strip().splitlines()
                suffix = f" — {msg[0][:140]}" if msg else ""
                skipped_cases.append(f"[SKIP] {label}{suffix}")

    return SuiteSummary(
        name=path.stem,
        tests=tests,
        failures=failures,
        errors=errors,
        skipped=skipped,
        time_sec=time_sec,
        failed_cases=tuple(failed_cases),
        skipped_cases=tuple(skipped_cases),
    )


def parse_receipt_file(path: Path) -> SuiteSummary:
    data = json.loads(path.read_text(encoding="utf-8"))
    outcomes = data.get("outcomes") or data.get("counts") or {}
    passed = int(outcomes.get("passed", 0))
    failures = int(outcomes.get("failed", 0))
    errors = int(outcomes.get("error", 0) or outcomes.get("errors", 0))
    skipped = int(outcomes.get("skipped", 0))
    xfailed = int(outcomes.get("xfailed", 0))
    tests = int(data.get("executed_count", passed + failures + errors + skipped + xfailed))
    time_sec = float(data.get("duration_seconds", 0.0) or 0.0)
    suite_name = str(data.get("suite") or path.stem)
    group = data.get("group")
    if group is not None:
        suite_name = f"{suite_name}-g{group}"
    return SuiteSummary(
        name=suite_name,
        tests=tests,
        failures=failures,
        errors=errors,
        skipped=skipped,
        time_sec=time_sec,
        failed_cases=(),
        skipped_cases=(),
    )


def collect_summaries(junit_globs: list[str], receipt_globs: list[str]) -> list[SuiteSummary]:
    summaries: list[SuiteSummary] = []
    seen_paths: set[Path] = set()
    for pattern in junit_globs:
        for match in sorted(glob.glob(pattern, recursive=True)):
            p = Path(match).resolve()
            if p.is_file() and p not in seen_paths:
                seen_paths.add(p)
                summaries.append(parse_junit_file(p))
    for pattern in receipt_globs:
        for match in sorted(glob.glob(pattern, recursive=True)):
            p = Path(match).resolve()
            if p.is_file() and p not in seen_paths:
                seen_paths.add(p)
                summaries.append(parse_receipt_file(p))
    return summaries


def evaluate_verdict(
    summaries: list[SuiteSummary],
    *,
    max_skipped: int = 0,
    min_tests: int = 1,
) -> tuple[bool, list[str], dict[str, int | float]]:
    totals = {
        "tests": sum(s.tests for s in summaries),
        "passed": sum(s.passed for s in summaries),
        "failures": sum(s.failures for s in summaries),
        "errors": sum(s.errors for s in summaries),
        "skipped": sum(s.skipped for s in summaries),
        "time_sec": round(sum(s.time_sec for s in summaries), 2),
    }
    reasons: list[str] = []
    if not summaries:
        reasons.append("No test reports were found (fail-closed anti-cheat gate).")
    if totals["tests"] < min_tests:
        reasons.append(f"Executed {totals['tests']} tests, below minimum required {min_tests}.")
    if totals["failures"] > 0:
        reasons.append(f"{totals['failures']} test(s) failed.")
    if totals["errors"] > 0:
        reasons.append(f"{totals['errors']} test(s) errored.")
    if totals["skipped"] > max_skipped:
        reasons.append(f"{totals['skipped']} test(s) skipped (max allowed: {max_skipped}).")
    return (len(reasons) == 0), reasons, totals


def format_markdown_report(
    *,
    context: str,
    commit_sha: str,
    build_url: str,
    passed_gate: bool,
    reasons: list[str],
    summaries: list[SuiteSummary],
    totals: dict[str, int | float],
) -> str:
    icon = "✅ PASS" if passed_gate else "❌ FAIL"
    marker = f"<!-- scaffold-cloudbuild-report:{context} -->"
    lines = [
        marker,
        f"### {icon} — Cloud Build `{context}`",
        "",
        f"- **Commit:** `{commit_sha[:12] if commit_sha else 'local'}`",
    ]
    if build_url:
        lines.append(f"- **Live Log:** [View Cloud Build Run]({build_url})")
    lines.extend(
        [
            (
                f"- **Totals:** **{totals['passed']}/{totals['tests']} passed** · "
                f"`{totals['failures']}` failed · `{totals['errors']}` errors · "
                f"`{totals['skipped']}` skipped · `{totals['time_sec']}s`"
            ),
            "",
            "| Suite | Passed | Failed | Errors | Skipped | Total | Time (s) |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for s in summaries:
        lines.append(
            f"| `{s.name}` | {s.passed} | {s.failures} | {s.errors} | "
            f"{s.skipped} | {s.tests} | {s.time_sec:.2f} |"
        )
    if not summaries:
        lines.append("| *(none)* | 0 | 0 | 0 | 0 | 0 | 0.00 |")

    if reasons:
        lines.extend(["", "**Gate Verdict Reasons:**"])
        for reason in reasons:
            lines.append(f"- {reason}")

    all_failed = [case for s in summaries for case in s.failed_cases][:25]
    if all_failed:
        lines.extend(["", "**Failed / Errored Cases (up to 25):**"])
        for item in all_failed:
            lines.append(f"- `{item}`")

    all_skipped = [case for s in summaries for case in s.skipped_cases][:25]
    if all_skipped:
        lines.extend(["", "**Skipped Cases (up to 25):**"])
        for item in all_skipped:
            lines.append(f"- `{item}`")

    return "\n".join(lines) + "\n"


def _github_request(method: str, url: str, token: str, payload: dict | None = None) -> dict | list:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "scaffold-cloudbuild-reporter",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def post_commit_status(
    *,
    repo: str,
    commit_sha: str,
    token: str,
    context: str,
    state: str,
    description: str,
    target_url: str,
) -> None:
    payload: dict[str, str] = {
        "state": state,
        "context": context,
        "description": description[:140],
    }
    if target_url:
        payload["target_url"] = target_url
    _github_request("POST", f"https://api.github.com/repos/{repo}/statuses/{commit_sha}", token, payload)


def upsert_pr_comment(
    *,
    repo: str,
    pr_number: int,
    token: str,
    context: str,
    body: str,
) -> None:
    marker = f"<!-- scaffold-cloudbuild-report:{context} -->"
    comments_url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments?per_page=100"
    comments = _github_request("GET", comments_url, token)
    existing_id = None
    if isinstance(comments, list):
        for comment in comments:
            if isinstance(comment, dict) and marker in str(comment.get("body", "")):
                existing_id = comment.get("id")
                break
    if existing_id is not None:
        _github_request(
            "PATCH",
            f"https://api.github.com/repos/{repo}/issues/comments/{existing_id}",
            token,
            {"body": body},
        )
    else:
        _github_request(
            "POST",
            f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments",
            token,
            {"body": body},
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Anti-cheat JUnit/receipt summarizer for Cloud Build.")
    parser.add_argument("--junit-glob", action="append", default=[], help="Glob pattern for JUnit XML files.")
    parser.add_argument("--receipt-glob", action="append", default=[], help="Glob pattern for cad_shards JSON receipts.")
    parser.add_argument("--context", default="cloud-build/ci", help="GitHub status context name.")
    parser.add_argument("--state-only", choices=["pending", "error", "failure", "success"], default=None,
                        help="Post a status-only heartbeat (e.g. 'pending' at build start) without reading JUnit.")
    parser.add_argument("--description", default="", help="Custom status description for --state-only.")
    parser.add_argument("--max-skipped", type=int, default=0, help="Maximum allowed skipped tests (default: 0).")
    parser.add_argument("--min-tests", type=int, default=1, help="Minimum executed tests required (default: 1).")
    parser.add_argument("--github-repo", default=os.environ.get("GITHUB_REPO", ""), help="owner/repo for GitHub API.")
    parser.add_argument("--commit-sha", default=os.environ.get("COMMIT_SHA", ""), help="Git commit SHA.")
    parser.add_argument("--pr-number", default=os.environ.get("PR_NUMBER", ""), help="Pull request number (optional).")
    parser.add_argument("--build-url", default=os.environ.get("CLOUD_BUILD_URL", ""), help="Direct Cloud Build console URL.")
    parser.add_argument("--output-markdown", type=Path, default=None, help="Optional path to write Markdown summary.")
    args = parser.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN", "").strip()

    if args.state_only:
        desc = args.description or f"Cloud Build {args.context}: {args.state_only}"
        print(f"[cloudbuild-reporter] {args.context} -> {args.state_only}: {desc}")
        if token and args.github_repo and args.commit_sha:
            try:
                post_commit_status(
                    repo=args.github_repo,
                    commit_sha=args.commit_sha,
                    token=token,
                    context=args.context,
                    state=args.state_only,
                    description=desc,
                    target_url=args.build_url,
                )
                print(f"[cloudbuild-reporter] Posted GitHub commit status ({args.state_only}).")
            except urllib.error.URLError as exc:
                print(f"[cloudbuild-reporter] Warning: failed to post GitHub status: {exc}", file=sys.stderr)
        return 0

    summaries = collect_summaries(args.junit_glob, args.receipt_glob)
    passed_gate, reasons, totals = evaluate_verdict(
        summaries,
        max_skipped=args.max_skipped,
        min_tests=args.min_tests,
    )
    markdown = format_markdown_report(
        context=args.context,
        commit_sha=args.commit_sha,
        build_url=args.build_url,
        passed_gate=passed_gate,
        reasons=reasons,
        summaries=summaries,
        totals=totals,
    )
    print(markdown)
    if args.output_markdown:
        args.output_markdown.parent.mkdir(parents=True, exist_ok=True)
        args.output_markdown.write_text(markdown, encoding="utf-8")

    if token and args.github_repo and args.commit_sha:
        state = "success" if passed_gate else "failure"
        desc = (
            f"{totals['passed']}/{totals['tests']} passed, "
            f"{totals['failures']} failed, {totals['errors']} err, "
            f"{totals['skipped']} skipped ({totals['time_sec']}s)"
        )
        try:
            post_commit_status(
                repo=args.github_repo,
                commit_sha=args.commit_sha,
                token=token,
                context=args.context,
                state=state,
                description=desc,
                target_url=args.build_url,
            )
            if args.pr_number and str(args.pr_number).isdigit():
                upsert_pr_comment(
                    repo=args.github_repo,
                    pr_number=int(args.pr_number),
                    token=token,
                    context=args.context,
                    body=markdown,
                )
            print(f"[cloudbuild-reporter] Synced {state} report to GitHub ({args.github_repo}).")
        except urllib.error.URLError as exc:
            print(f"[cloudbuild-reporter] Warning: failed to report to GitHub: {exc}", file=sys.stderr)

    return 0 if passed_gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
