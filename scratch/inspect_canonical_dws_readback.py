"""Compare an actual AutoCAD DWS DXFOUT with its standards seed."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import ezdxf


def compare(seed_path: Path, native_path: Path) -> dict[str, object]:
    seed, native = ezdxf.readfile(seed_path), ezdxf.readfile(native_path)
    errors: list[str] = []
    checks = 0

    def equal(owner: str, field: str, expected: object, actual: object) -> None:
        nonlocal checks
        checks += 1
        if isinstance(expected, (float, int)) and isinstance(actual, (float, int)):
            matches = math.isfinite(float(actual)) and math.isclose(
                float(expected), float(actual), rel_tol=0, abs_tol=1e-10
            )
        else:
            matches = expected == actual
        if not matches:
            errors.append(f"{owner}.{field}: expected={expected!r}, actual={actual!r}")

    for name in ("styles", "layers", "dimstyles"):
        expected_table, actual_table = getattr(seed, name), getattr(native, name)
        equal(name, "inventory", sorted(item.dxf.name for item in expected_table),
              sorted(item.dxf.name for item in actual_table))
        for expected in expected_table:
            key = expected.dxf.name
            if key not in actual_table:
                continue
            actual = actual_table.get(key)
            owner = f"{name}/{key}"
            if name == "styles":
                equal(owner, "extended_font", expected.get_extended_font_data(),
                      actual.get_extended_font_data())
                # Native TrueType styles can store family/flags with an empty
                # group 3. A nonempty filename must still identify the same file.
                if actual.dxf.font:
                    equal(owner, "font_file", expected.dxf.font, actual.dxf.font)
                for field in ("width", "oblique", "generation_flags", "height", "bigfont"):
                    equal(owner, field, getattr(expected.dxf, field), getattr(actual.dxf, field))
            elif name == "layers":
                for field in ("color", "lineweight", "flags", "plot"):
                    equal(owner, field, getattr(expected.dxf, field), getattr(actual.dxf, field))
                equal(owner, "linetype", expected.dxf.linetype.casefold(), actual.dxf.linetype.casefold())
            else:
                for field, value in expected.dxf.all_existing_dxf_attribs().items():
                    if field not in {"handle", "owner", "name"}:
                        equal(owner, field, value, getattr(actual.dxf, field))
    for field in ("$INSUNITS", "$MEASUREMENT"):
        equal("header", field, seed.header[field], native.header[field])
    return {"schema": "scaffold.native_dws_registry_readback/1",
            "scope": "LOCAL_NATIVE_REGISTRY_NOT_USAGE_PLOT_OR_RELEASE_PROOF",
            "seed_sha256": hashlib.sha256(seed_path.read_bytes()).hexdigest(),
            "native_dxfout_sha256": hashlib.sha256(native_path.read_bytes()).hexdigest(),
            "checked_fields": checks, "errors": errors,
            "verdict": "FAIL" if errors else "PASS"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--native-dxfout", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Preserve earlier evidence; choose a fresh output")
    result = compare(args.seed, args.native_dxfout)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
