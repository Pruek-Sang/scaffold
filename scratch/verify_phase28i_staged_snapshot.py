"""Prove an explicit staged snapshot includes unchanged evidence bytes."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    rows = manifest["selected"]
    staged = set(subprocess.check_output(["git", "diff", "--cached", "--name-only", "-z"], cwd=ROOT)
                 .decode().split("\0")) - {""}
    if staged != {row["path"] for row in rows}:
        raise ValueError("Staged inventory differs from explicitly reviewed candidate")
    body = subprocess.check_output(["git", "cat-file", "--batch"], cwd=ROOT,
        input="".join(f":{row['path']}\n" for row in rows).encode())
    offset = 0
    normalized = []
    exact = []
    for row in rows:
        end = body.index(b"\n", offset)
        header = body[offset:end].split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"Missing staged blob: {row['path']}")
        size = int(header[2])
        blob = body[end + 1:end + 1 + size]
        offset = end + 1 + size + 1
        raw = (ROOT / row["path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != row["sha256"] or len(raw) != row["bytes"]:
            raise ValueError(f"Working source changed after review: {row['path']}")
        strict = row["path"].startswith("src/backend/tests/fixtures/") or "/upstream/" in row["path"]
        if blob == raw:
            exact.append(row["path"])
        elif not strict and blob.replace(b"\r\n", b"\n") == raw.replace(b"\r\n", b"\n"):
            normalized.append(row["path"])
        else:
            raise ValueError(f"Staged bytes differ beyond allowed source line endings: {row['path']}")
    if offset != len(body):
        raise ValueError("Unconsumed staged object stream")
    print(json.dumps({"scope": "STAGED_SOURCE_COHERENCE_NOT_RUNTIME_ACCEPTANCE",
                      "staged_files": len(rows), "byte_exact": len(exact),
                      "source_line_endings_only": normalized,
                      "strict_fixture_and_upstream_bytes_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
