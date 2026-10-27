"""Freeze the actual semantic API failure and distinct real DB source replay."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "scratch/phase28i-semantic-rcp-source-red-v2-20261027/test_real_semantic_api_rcp_exp0"
TARGET = ROOT / "src/backend/tests/fixtures/phase28i_semantic_rcp_stair_source_20261027.zip"


def main() -> None:
    if TARGET.exists():
        raise ValueError("Preserve the frozen actual semantic source")
    names = ("source-input.json", "scope.json", "actual-api-response.json", "catalog-exception.json", "engine-traceback.txt")
    members = {name: (CAPTURE / name).read_bytes() for name in names}
    scope = json.loads(members["scope.json"])
    if scope["scope"] != "ACTUAL_ISOLATED_DB_API_AND_DISTINCT_ENGINE_REPLAY_NOT_CLOUD" or scope["api_status"] != 400:
        raise ValueError("Capture is not the actual failed semantic API source")
    members["provenance.json"] = json.dumps({
        "scope": scope["scope"], "capture": CAPTURE.relative_to(ROOT).as_posix(),
        "sha256": {name: sha256(body).hexdigest() for name, body in members.items()},
    }, indent=2).encode()
    with zipfile.ZipFile(TARGET, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    print(json.dumps({"path": TARGET.relative_to(ROOT).as_posix(), "bytes": TARGET.stat().st_size,
                      "sha256": sha256(TARGET.read_bytes()).hexdigest(), "scope": scope["scope"]}))


if __name__ == "__main__":
    main()
