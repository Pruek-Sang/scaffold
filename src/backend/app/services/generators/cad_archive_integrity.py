"""Final-byte payload inventory; the outer export hash binds the manifest itself."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any


MANIFEST_SCHEMA = "scaffold.dxf.manifest/3"
LEGACY_MANIFEST_SCHEMA = "scaffold.dxf.manifest/2"
INVENTORY_SCHEMA = "scaffold.archive_integrity/1"
MANIFEST_EXCLUSION = "Manifest self-hash is impossible; the outer export SHA-256 binds manifest bytes."


def archive_path_errors(names: Sequence[str]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for name in names:
        path = PurePosixPath(name)
        if (not name or path.is_absolute() or "\\" in name or ":" in name
                or any(part in {".", "..", ""} for part in name.split("/"))
                or any(ord(character) < 32 or ord(character) == 127 for character in name)
                or str(path) != name):
            errors.append(f"CAD_ARCHIVE_UNSAFE_PATH:{name!r}")
        if name.casefold() in seen:
            errors.append(f"CAD_ARCHIVE_DUPLICATE_MEMBER:{name}")
        seen.add(name.casefold())
    return errors


def build_archive_inventory(bundle: Mapping[str, bytes]) -> dict[str, Any]:
    errors = archive_path_errors(list(bundle))
    if errors or "manifest.json" not in bundle:
        raise ValueError("; ".join(errors or ["CAD_ARCHIVE_MANIFEST_MISSING"]))
    return {
        "schema": INVENTORY_SCHEMA,
        "algorithm": "sha256",
        "excluded": ["manifest.json"],
        "manifest_exclusion": MANIFEST_EXCLUSION,
        "files": [{"path": name, "sha256": sha256(body).hexdigest(), "bytes": len(body)}
                  for name, body in sorted(bundle.items()) if name != "manifest.json"],
    }


def check_archive_inventory(
    manifest: Mapping[str, Any], bundle: Mapping[str, bytes],
) -> tuple[list[dict[str, Any]], list[str], str]:
    schema = manifest.get("schema")
    if schema == LEGACY_MANIFEST_SCHEMA:
        return [], [], "LEGACY_PARTIAL_HASHES"
    if schema != MANIFEST_SCHEMA:
        return [], [], "UNSUPPORTED_MANIFEST"
    errors: list[str] = []
    inventory = manifest.get("archive_integrity")
    if not isinstance(inventory, dict):
        errors.append("CAD_ARCHIVE_INVENTORY_MISSING:manifest.json")
        rows: list[Any] = []
    else:
        for key, expected in (("schema", INVENTORY_SCHEMA), ("algorithm", "sha256"),
                              ("excluded", ["manifest.json"]), ("manifest_exclusion", MANIFEST_EXCLUSION)):
            if inventory.get(key) != expected:
                errors.append(f"CAD_ARCHIVE_INVENTORY_FIELD:{key}")
        value = inventory.get("files")
        if not isinstance(value, list):
            errors.append("CAD_ARCHIVE_INVENTORY_ROWS:files must be a list")
            rows = []
        else:
            rows = value
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            errors.append(f"CAD_ARCHIVE_INVENTORY_ROW:{index}")
            continue
        name = row["path"]
        errors.extend(archive_path_errors([name]))
        if name in seen:
            errors.append(f"CAD_ARCHIVE_DUPLICATE_INVENTORY:{name}")
        seen.add(name)
        if name == "manifest.json" or name not in bundle:
            errors.append(f"CAD_ARCHIVE_MISSING_PAYLOAD:{name}")
            continue
        body = bundle[name]
        if type(row.get("bytes")) is not int or row["bytes"] != len(body):
            errors.append(f"CAD_ARCHIVE_SIZE:{name}")
        if row.get("sha256") != sha256(body).hexdigest():
            errors.append(f"CAD_ARCHIVE_SHA256:{name}")
    for name in sorted(set(bundle) - {"manifest.json"} - seen):
        errors.append(f"CAD_ARCHIVE_UNLISTED_PAYLOAD:{name}")
    check = {"check": "archive_integrity", "pass": not errors,
             "payload_count": len(bundle) - 1, "errors": errors}
    return [check], errors, "FAIL" if errors else "COMPLETE_PAYLOAD_HASHES"
