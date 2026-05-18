from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT = ROOT / "src" / "docs" / "governance" / "wave_2_3_contract.json"


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def iter_source_files(*relative_roots: str, suffixes: tuple[str, ...] = (".py", ".ts", ".tsx", ".json")) -> Iterable[Path]:
    for relative_root in relative_roots:
        root = ROOT / relative_root
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.is_file() and path.suffix.lower() in suffixes:
                yield path


def joined_text(paths: Iterable[Path]) -> str:
    return "\n".join(read_text(path) for path in paths)


def has_all(text: str, needles: Iterable[str]) -> bool:
    return all(needle in text for needle in needles)


def has_any(text: str, needles: Iterable[str]) -> bool:
    return any(needle in text for needle in needles)


def status_if(condition: bool, name: str, ok: str, pending: str) -> Check:
    return Check(name=name, status="PASS" if condition else "PENDING", detail=ok if condition else pending)


def run_git_diff_names() -> list[str]:
    result = subprocess.run(
        ["git", "diff", "--name-only"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        return []
    return [line.strip().replace("\\", "/") for line in result.stdout.splitlines() if line.strip()]


def check_contract_file(contract_path: Path) -> tuple[dict, Check]:
    try:
        data = json.loads(read_text(contract_path))
    except json.JSONDecodeError as exc:
        return {}, Check("contract_json", "FAIL", f"invalid JSON: {exc}")
    if not data:
        return {}, Check("contract_json", "FAIL", f"contract not found: {contract_path}")
    return data, Check("contract_json", "PASS", f"loaded {contract_path.relative_to(ROOT)}")


def build_checks(contract: dict, check_protected_diff: bool) -> list[Check]:
    checks: list[Check] = []

    api_exports = read_text(ROOT / "src" / "backend" / "app" / "api" / "exports.py")
    service_exports = read_text(ROOT / "src" / "backend" / "app" / "services" / "exports.py")
    api_signoffs = read_text(ROOT / "src" / "backend" / "app" / "api" / "sign_offs.py")
    schema_signoffs = read_text(ROOT / "src" / "backend" / "app" / "schemas" / "sign_off.py")
    backend_text = joined_text(iter_source_files("src/backend/app", suffixes=(".py",)))
    frontend_text = joined_text(iter_source_files("src/frontend/src", suffixes=(".ts", ".tsx")))

    endpoint_needles = ["packages", "audience", "application/zip", "Content-Disposition"]
    checks.append(
        status_if(
            has_all(api_exports, endpoint_needles),
            "package_endpoint",
            "package zip endpoint exposes audience, zip media type, and attachment header",
            "package endpoint contract is not fully visible in src/backend/app/api/exports.py",
        )
    )

    zip_needles = ["ZipFile", "bim.exports", "content"]
    checks.append(
        status_if(
            has_all(service_exports, zip_needles) or has_all(backend_text, zip_needles),
            "package_zip_source",
            "zip assembly reads persisted export content",
            "zip assembly from bim.exports.content is not fully visible",
        )
    )

    for audience, spec in contract.get("packages", {}).items():
        required_codes = spec.get("required_codes", [])
        count = spec.get("count")
        checks.append(
            status_if(
                len(required_codes) == count,
                f"{audience}_package_count_contract",
                f"{audience} package contract locks {count} document codes",
                f"{audience} package contract count mismatch",
            )
        )
        checks.append(
            status_if(
                has_all(backend_text, required_codes),
                f"{audience}_package_codes_implemented",
                f"{audience} package codes are referenced in backend implementation",
                f"{audience} package codes are not all referenced in backend implementation",
            )
        )

    signoff_needles = ["engineer/review", "engineer/signoff", "revoke-signoff"]
    checks.append(
        status_if(
            has_all(api_signoffs, signoff_needles) or has_all(backend_text, signoff_needles),
            "signoff_endpoint_contract",
            "engineer review, signoff, and revoke endpoints are present",
            "engineer review/signoff/revoke endpoints are not fully present",
        )
    )

    discipline_needles = contract.get("signoff", {}).get("disciplines", [])
    checks.append(
        status_if(
            has_all(api_signoffs + schema_signoffs + backend_text, discipline_needles),
            "signoff_disciplines",
            "canonical signoff disciplines are implemented",
            "canonical architecture/electrical/sanitary/civil discipline set is not fully visible",
        )
    )

    body_needles = contract.get("signoff", {}).get("required_body_fields", [])
    checks.append(
        status_if(
            has_all(api_signoffs + schema_signoffs, body_needles),
            "signoff_required_fields",
            "license number, comment, and discipline list are required by API/schema",
            "signoff request fields are not fully visible in API/schema",
        )
    )

    guard_needles = ["blocker", "latest", "stale", "audit"]
    checks.append(
        status_if(
            has_all(backend_text.lower(), guard_needles),
            "signoff_guards_and_audit",
            "blocker/latest/stale/audit guard terms are present in backend code",
            "signoff guard/audit behavior is not fully visible",
        )
    )

    audit_needles = ["AUDIT-PACK", "validation", "signoff", "pdf"]
    checks.append(
        status_if(
            has_all(backend_text, audit_needles),
            "audit_pack_generator",
            "audit pack PDF code path is visible",
            "audit pack PDF code path is not fully visible",
        )
    )

    schedule = contract.get("schedule_ui", {})
    route_needles = ["schedule"]
    column_needles = schedule.get("required_columns", [])
    checks.append(
        status_if(
            has_all(frontend_text.lower(), route_needles + column_needles),
            "schedule_ui_contract",
            "schedule route/table contract is visible in frontend",
            "schedule route/table contract is not fully visible in frontend",
        )
    )

    package_json = read_text(ROOT / "src" / "frontend" / "package.json")
    forbidden_deps = schedule.get("forbidden_frontend_dependencies", [])
    found_forbidden = [dep for dep in forbidden_deps if dep in package_json]
    checks.append(
        Check(
            "frontend_dependency_guard",
            "WARN" if found_forbidden else "PASS",
            "forbidden frontend package deps found: " + ", ".join(found_forbidden)
            if found_forbidden
            else "no forbidden zip/PDF frontend dependencies found",
        )
    )

    if check_protected_diff:
        changed = set(run_git_diff_names())
        protected = {path.replace("\\", "/") for path in contract.get("protected_paths", [])}
        touched = sorted(changed.intersection(protected))
        checks.append(
            Check(
                "protected_wave1_diff",
                "FAIL" if touched else "PASS",
                "protected Wave 1 files changed: " + ", ".join(touched)
                if touched
                else "protected Wave 1 files are not in git diff",
            )
        )

    return checks


def print_checks(checks: list[Check]) -> None:
    counts: dict[str, int] = {}
    for check in checks:
        counts[check.status] = counts.get(check.status, 0) + 1
        print(f"[{check.status}] {check.name}: {check.detail}")
    summary = ", ".join(f"{status.lower()}={count}" for status, count in sorted(counts.items()))
    print(f"Summary: {summary}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Review Wave 2/3 implementation against the locked contract.")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on FAIL or PENDING.")
    parser.add_argument("--check-protected-diff", action="store_true", help="Fail if protected Wave 1 paths are in git diff.")
    args = parser.parse_args()

    contract, contract_check = check_contract_file(args.contract)
    checks = [contract_check]
    if contract:
        checks.extend(build_checks(contract, args.check_protected_diff))

    print_checks(checks)

    if any(check.status == "FAIL" for check in checks):
        return 1
    if args.strict and any(check.status == "PENDING" for check in checks):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
