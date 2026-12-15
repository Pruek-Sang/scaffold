"""Validate RF01 ROUND identities and reasons. Do not rewrite or suppress pytest results."""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

BASELINE = Path(__file__).with_name("round_baseline.json")


def signature(message: str) -> str:
    # Pytest can colour assertion diffs even when stdout is redirected.
    # Its JUnit serializer writes ESC as "#x1B". Strip SGR only for hashing.
    message = re.sub(r"(?:\x1b|#x1B)\[[0-9;]*m", "", message)
    # The same test run produces different row UUIDs and Python object addresses.
    stable = re.sub(
        r"[a-fA-F\d]{8}(?:-[a-fA-F\d]{4}){3}-[a-fA-F\d]{12}|0x[0-9a-fA-F]+",
        "<id>",
        message,
    )
    return hashlib.sha256(" ".join(stable.split()).encode()).hexdigest()


def check_round(paths: list[Path], baseline: Path = BASELINE) -> dict[str, list[str]]:
    expected = json.loads(baseline.read_text(encoding="utf8"))
    if not expected:
        raise ValueError("Missing ROUND baseline")
    seen: set[str] = set()
    known: list[str] = []
    failures: list[str] = []
    resolved: list[str] = []
    for path in paths:
        for case in ET.parse(path).iter("testcase"):
            module = case.attrib["classname"].replace(".", "/")
            node = f"{module}.py::{case.attrib['name']}"
            if node in seen:
                failures.append(f"duplicate: {node}")
            seen.add(node)
            if case.find("skipped") is not None or case.find("error") is not None:
                failures.append(f"skipped or errored: {node}")
                continue
            previous = expected.get(node)
            messages = case.findall("failure")
            if not messages:
                if previous:
                    resolved.append(node)
            elif (
                previous
                and len(messages) == 1
                and (signature(messages[0].get("message", "")) == previous["signature"])
            ):
                known.append(node)
            else:
                failures.append(f"new or changed failure: {node}")
    failures.extend(f"missing: {node}" for node in sorted(set(expected) - seen))
    return {"regressions": failures, "known_failures": known, "resolved": resolved}
