"""CAD Quality oracle for DXF ZIP packages.

Batch B/C/D parser side of the five-column evidence gate:
contract -> generator output -> parser -> positive proof -> negative proof.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
import zipfile
from io import BytesIO
from typing import Any

APPID_SCAFFOLD = "SCAFFOLD"
SOURCE_STATUS_VALUES = {"verified", "preliminary", "needs_data"}


def _extract_dim_id_from_xdata(entity: Any) -> str | None:
    try:
        xdata = entity.get_xdata(APPID_SCAFFOLD)
    except Exception:
        return None

    for tag in xdata:
        value = getattr(tag, "value", None)
        if isinstance(value, str) and value.startswith("dim_id="):
            return value.split("=", 1)[1]
    return None


def _read_dxf_dimension_measurements(
    dxf_bytes: bytes,
    floor_label: Any,
) -> tuple[dict[str, float], list[str]]:
    try:
        import ezdxf
    except ImportError:
        return {}, ["ezdxf is required to parse DXF DIMENSION entities"]

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
        tmp.write(dxf_bytes)
        tmp_path = tmp.name

    try:
        doc = ezdxf.readfile(tmp_path)
    except Exception as exc:
        return {}, [f"Floor {floor_label}: DXF parse failed: {exc}"]
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    errors: list[str] = []
    measurements: dict[str, float] = {}
    for index, entity in enumerate(doc.modelspace().query("DIMENSION"), start=1):
        dim_id = _extract_dim_id_from_xdata(entity)
        if not dim_id:
            errors.append(f"Floor {floor_label}: DIMENSION #{index} missing SCAFFOLD dim_id XDATA")
            continue
        try:
            measurement = entity.get_measurement()
        except Exception as exc:
            errors.append(f"Floor {floor_label}: DIMENSION {dim_id} measurement failed: {exc}")
            continue
        if measurement is None:
            errors.append(f"Floor {floor_label}: DIMENSION {dim_id} has no measurement")
            continue
        measurements[dim_id] = float(measurement)
    return measurements, errors


def verify_dxf_zip_quality(zip_bytes: bytes) -> dict[str, Any]:
    """Verify a DXF ZIP package against the Phase 24 CAD quality contract."""
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    try:
        zf = zipfile.ZipFile(BytesIO(zip_bytes))
    except zipfile.BadZipFile:
        return {"verdict": "FAIL", "checks": [], "errors": ["Not a valid ZIP file"]}

    names = zf.namelist()

    if "manifest.json" not in names:
        zf.close()
        return {"verdict": "FAIL", "checks": [], "errors": ["manifest.json missing from ZIP"]}

    manifest = json.loads(zf.read("manifest.json"))

    schema = manifest.get("schema", "")
    if not schema.startswith("scaffold.dxf.manifest/"):
        errors.append(f"Invalid manifest schema: {schema}")
    elif schema == "scaffold.dxf.manifest/1":
        errors.append("Manifest schema v1 - missing proofs/proof_hashes (requires v2)")
    checks.append({
        "check": "manifest_schema",
        "value": schema,
        "pass": schema >= "scaffold.dxf.manifest/2",
    })

    building_id = manifest.get("building_id", "")
    design_run_id = manifest.get("design_run_id", "")
    building_ok = building_id != design_run_id and building_id != ""
    checks.append({
        "check": "building_id_neq_design_run_id",
        "pass": building_ok,
        "building_id": building_id,
    })
    if not building_ok:
        errors.append(f"building_id must differ from design_run_id - both are '{building_id}'")

    for floor in manifest.get("floors", []):
        status = floor.get("source_status", "")
        if status == "verified":
            errors.append(
                f"Floor {floor.get('floor_number')}: source_status='verified' "
                "forbidden without full live proof chain"
            )
            checks.append({
                "check": "source_status_not_verified",
                "floor": floor.get("floor_number"),
                "pass": False,
            })

    for floor in manifest.get("floors", []):
        fn = floor.get("floor_number", "?")
        proofs = floor.get("proofs", {})
        proof_hashes = floor.get("proof_hashes", {})
        dxf_path = floor.get("dxf_file", "")
        dxf_measurements: dict[str, float] = {}

        if not dxf_path:
            errors.append(f"Floor {fn}: dxf_file path missing from manifest")
            checks.append({"check": "dxf_file_path", "floor": fn, "pass": False})
        elif dxf_path not in names:
            errors.append(f"Floor {fn}: DXF file '{dxf_path}' not in ZIP")
            checks.append({"check": "dxf_file_exists", "floor": fn, "pass": False})
        else:
            checks.append({"check": "dxf_file_exists", "floor": fn, "pass": True})
            dxf_bytes = zf.read(dxf_path)
            expected_dxf_sha = floor.get("sha256", "")
            if expected_dxf_sha:
                actual_dxf_sha = hashlib.sha256(dxf_bytes).hexdigest()
                dxf_hash_ok = actual_dxf_sha == expected_dxf_sha
                checks.append({"check": "dxf_hash", "floor": fn, "pass": dxf_hash_ok})
                if not dxf_hash_ok:
                    errors.append(f"Floor {fn}: DXF hash mismatch")

            dxf_measurements, dxf_errors = _read_dxf_dimension_measurements(dxf_bytes, fn)
            errors.extend(dxf_errors)
            checks.append({
                "check": "dxf_dim_id_xdata",
                "floor": fn,
                "dim_count": len(dxf_measurements),
                "pass": bool(dxf_measurements) and not dxf_errors,
            })

        if not proofs:
            errors.append(f"Floor {fn}: missing proofs object")
            checks.append({"check": "proofs_present", "floor": fn, "pass": False})
            continue

        checks.append({"check": "proofs_present", "floor": fn, "pass": True})

        ds_map_path = proofs.get("dim_source_map", "")
        if not ds_map_path:
            errors.append(f"Floor {fn}: dim_source_map path missing from proofs")
            checks.append({"check": "dim_source_map_path", "floor": fn, "pass": False})
            continue

        if ds_map_path not in names:
            errors.append(f"Floor {fn}: dim_source_map file '{ds_map_path}' not in ZIP")
            checks.append({"check": "dim_source_map_exists", "floor": fn, "pass": False})
            continue

        checks.append({"check": "dim_source_map_exists", "floor": fn, "pass": True})

        ds_map_bytes = zf.read(ds_map_path)
        actual_sha = hashlib.sha256(ds_map_bytes).hexdigest()
        expected_sha = proof_hashes.get("dim_source_map", "")
        hash_ok = actual_sha == expected_sha
        checks.append({"check": "dim_source_map_hash", "floor": fn, "pass": hash_ok})
        if not hash_ok:
            errors.append(
                f"Floor {fn}: dim_source_map hash mismatch - "
                f"expected {expected_sha[:16]}... got {actual_sha[:16]}..."
            )

        try:
            ds_map = json.loads(ds_map_bytes)
        except json.JSONDecodeError:
            errors.append(f"Floor {fn}: dim_source_map is not valid JSON")
            checks.append({"check": "dim_source_map_valid_json", "floor": fn, "pass": False})
            continue

        dim_entries = ds_map.get("entries", [])
        dim_ids_in_map: set[str] = set()
        checks.append({
            "check": "dim_source_map_entries",
            "floor": fn,
            "dim_count": len(dim_entries),
            "pass": len(dim_entries) >= 2,
        })
        if len(dim_entries) < 2:
            errors.append(f"Floor {fn}: dim_source_map has {len(dim_entries)} entries - need >= 2")

        for entry_index, entry in enumerate(dim_entries, start=1):
            dim_id = entry.get("dim_id")
            if not isinstance(dim_id, str) or not dim_id:
                errors.append(f"Floor {fn}: dim_source_map entry #{entry_index} missing dim_id")
                continue
            dim_ids_in_map.add(dim_id)

            value_m = entry.get("value_m")
            if not isinstance(value_m, (int, float)) or value_m <= 0:
                errors.append(f"Floor {fn}: {dim_id} has invalid value_m={value_m!r}")

            expected_mm = entry.get("expected_mm")
            if expected_mm is None and isinstance(value_m, (int, float)):
                expected_mm = float(value_m) * 1000.0
            if not isinstance(expected_mm, (int, float)):
                errors.append(f"Floor {fn}: {dim_id} missing numeric expected_mm")
                continue
            tolerance_mm = float(entry.get("tolerance_mm", 1.0))

            source_status = entry.get("source_status")
            if source_status not in SOURCE_STATUS_VALUES:
                errors.append(f"Floor {fn}: {dim_id} has invalid source_status={source_status!r}")

            if dim_id not in dxf_measurements:
                errors.append(f"Floor {fn}: dim_source_map id {dim_id} missing from DXF DIMENSION XDATA")
                continue

            actual_mm = dxf_measurements[dim_id]
            if not math.isclose(actual_mm, float(expected_mm), abs_tol=tolerance_mm):
                errors.append(
                    f"Floor {fn}: {dim_id} measurement mismatch "
                    f"expected {float(expected_mm):.3f}mm got {actual_mm:.3f}mm "
                    f"(tol {tolerance_mm:.3f}mm)"
                )

        extra_dxf_ids = set(dxf_measurements) - dim_ids_in_map
        if extra_dxf_ids:
            errors.append(f"Floor {fn}: DXF DIMENSION ids missing from dim_source_map: {sorted(extra_dxf_ids)}")

    for floor in manifest.get("floors", []):
        fn = floor.get("floor_number", "?")
        ssd = floor.get("source_status_by_discipline")
        if ssd is None:
            errors.append(f"Floor {fn}: source_status_by_discipline missing")
            checks.append({"check": "source_status_by_discipline", "floor": fn, "pass": False})
        else:
            checks.append({"check": "source_status_by_discipline", "floor": fn, "pass": True})

    zf.close()
    verdict = "PASS" if not errors else "FAIL"
    return {"verdict": verdict, "checks": checks, "errors": errors}
