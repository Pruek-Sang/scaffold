"""Real Python imports from projected Docker COPY layouts, not container proof."""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[4]
MODULE = Path("src/shared/utils/site_dimensions.py")


def project_python_sources(dockerfile: Path, destination: Path) -> None:
    # These images have literal local COPY inputs. External build-stage inputs
    # are dependencies installed in the interpreter, not application sources.
    production = dockerfile.read_text(encoding="utf-8").rsplit("FROM ", 1)[1]
    for line in production.splitlines():
        if not line.startswith("COPY ") or "--from=" in line:
            continue
        expression = line.removeprefix("COPY ")
        parts = json.loads(expression) if expression.startswith("[") else shlex.split(expression)
        assert len(parts) == 2, (dockerfile, line)
        source_text, target_text = parts
        source = ROOT / source_text
        target = (destination / target_text).resolve()
        assert target.is_relative_to(destination.resolve())
        if source.is_dir():
            for path in source.rglob("*.py"):
                output = target / path.relative_to(source)
                output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, output)
        elif source.suffix == ".py":
            output = target / source.name if target_text.endswith(("/", ".")) else target
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, output)


def invoke(root: Path) -> subprocess.CompletedProcess[str]:
    script = """
import json, pathlib, sys
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from src.shared import residential_defaults
from src.shared.utils import site_dimensions as actual, thai_provinces
assert len(thai_provinces.PROVINCE_REGION) == 77
assert pathlib.Path(residential_defaults.__file__).resolve().is_relative_to(root)
assert residential_defaults.RESIDENTIAL_PROGRAM and residential_defaults.PRELIMINARY_PUMP_HEAD_M > 0
assert pathlib.Path(actual.__file__).resolve().is_relative_to(root)
assert actual.rectangular_area_conflict(12., 16., 48.) is None
conflict = actual.rectangular_area_conflict(12., 16., 50.)
assert conflict['rectangular_area_sqm'] == 192.
assert conflict['declared_area_sqm'] == 200.
assert conflict['difference_sqm'] == -8.
overflow = actual.rectangular_area_conflict(10., 20., 1e308)
assert overflow['area_sqw'] == 1e308
json.dumps(overflow, allow_nan=False)
print(json.dumps({'valid_sqw': 48, 'area_difference_sqm': -8, 'finite_overflow': True}))
"""
    return subprocess.run([sys.executable, "-I", "-c", script, str(root)], cwd=root,
                          text=True, capture_output=True, check=False, timeout=30)


@pytest.mark.parametrize("image", ["backend", "rag"])
def test_real_site_rule_imports_from_declared_runtime_layout(tmp_path: Path, image: str):
    dockerfile = ROOT / "Docker" / f"Dockerfile.{image}"
    project_python_sources(dockerfile, tmp_path)
    result = invoke(tmp_path)
    assert result.returncode == 0, f"SITE_RUNTIME_COPY_MISSING {image}\n{result.stdout}\n{result.stderr}"
    assert json.loads(result.stdout) == {"valid_sqw": 48, "area_difference_sqm": -8, "finite_overflow": True}
    actual_module = tmp_path / MODULE
    assert actual_module.read_bytes() == (ROOT / MODULE).read_bytes()
    # Remove only the copied real dependency; the interpreter must not fall
    # back to the checkout and manufacture a green packaging result.
    actual_module.unlink()
    missing = invoke(tmp_path)
    assert missing.returncode != 0 and "ImportError" in missing.stderr, missing
