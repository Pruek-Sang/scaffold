"""Independent pinned veraPDF gate for final generated/downloaded bytes."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree


VERAPDF_VERSION = "1.30.4"
PDFA_PROFILE = "PDF/A-2b validation profile"


def validate_pdfa_file(path: Path, part: int = 2) -> dict[str, object]:
    """Part 3 is for a document that carries a data file. Every other document stays part 2."""
    profile = PDFA_PROFILE.replace("2b", f"{part}b")
    content = path.read_bytes()
    digest = sha256(content).hexdigest()
    assert content.startswith(b"%PDF-"), f"PDFA_INVALID_MAGIC:{path.name}:{digest}"
    configured = os.environ.get("SCAFFOLD_VERAPDF", "")
    assert configured, "PDFA_VALIDATOR_MISSING:set SCAFFOLD_VERAPDF; never skip compliance"
    tool = Path(configured).resolve()
    assert tool.is_file(), f"PDFA_VALIDATOR_MISSING:{tool}"
    env = dict(os.environ)
    env["JAVA_OPTS"] = env.get("JAVA_OPTS", "") + " -Duser.language=en -Duser.country=US"
    result = subprocess.run(
        [str(tool), "--format", "xml", "--flavour", f"{part}b", str(path.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="strict", env=env,
        timeout=180, check=False,
    )
    report_path = path.with_suffix(".verapdf.xml")
    report_path.write_text(result.stdout, encoding="utf-8")
    path.with_suffix(".verapdf.stderr.log").write_text(result.stderr, encoding="utf-8")
    report = ElementTree.fromstring(result.stdout)
    core, = report.findall("./buildInformation/releaseDetails[@id='core']")
    assert core.attrib["version"] == VERAPDF_VERSION, ("PDFA_VALIDATOR_VERSION", core.attrib)
    summary, = report.findall("./batchSummary")
    assert all(summary.attrib[key] == expected for key, expected in (
        ("totalJobs", "1"), ("failedToParse", "0"), ("encrypted", "0"),
        ("outOfMemory", "0"), ("veraExceptions", "0"))), ("PDFA_INVALID_BATCH", summary.attrib)
    job, = report.findall("./jobs/job")
    item, = job.findall("item")
    assert int(item.attrib["size"]) == len(content) and Path(item.findtext("name", "")).resolve() == path.resolve(), (
        "PDFA_WRONG_ARTIFACT", item.attrib, item.findtext("name"), str(path.resolve()))
    validation, = job.findall("validationReport")
    assert validation.attrib["profileName"] == profile, ("PDFA_WRONG_PROFILE", validation.attrib)
    details, = validation.findall("details")
    rules = [{"clause": rule.attrib["clause"], "test": rule.attrib["testNumber"],
              "failed_checks": rule.attrib["failedChecks"],
              "first_object": rule.findtext("./check/context"),
              "cause": rule.findtext("./check/errorMessage")}
             for rule in details.findall("rule[@status='failed']")]
    info = {"file": path.name, "sha256": digest, "validator": VERAPDF_VERSION,
            "profile": profile, "exit_code": result.returncode,
            "failed_rules": rules, "report": str(report_path)}
    assert result.returncode == 0 and validation.attrib["isCompliant"] == "true" and (
        details.attrib["failedRules"] == "0" and details.attrib["failedChecks"] == "0"
    ), "PDFA_NONCOMPLIANT:" + json.dumps(info)
    totals, = summary.findall("validationReports")
    assert totals.attrib == {"compliant": "1", "nonCompliant": "0", "failedJobs": "0"}, (
        "PDFA_INCOMPLETE_VALIDATION", totals.attrib)
    assert path.read_bytes() == content, "PDFA_VALIDATOR_CHANGED_INPUT"
    return info


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = validate_pdfa_file(args.pdf)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))
