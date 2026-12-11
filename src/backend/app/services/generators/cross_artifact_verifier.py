"""Cross-artifact consistency verifier for SCAFFOLD export pipeline.

Wave C + D: verifies BOQ XLSX ↔ Owner Summary PDF,
DXF dimensions ↔ dim_source_map, and 4-way drift detection.
"""

from __future__ import annotations

import io
import json
import math
import os
import re
import tempfile
import zipfile
from typing import Any

from pypdf.errors import PyPdfError

from app.services.generators.artifact_render import render_source_time
from app.services.generators.dim_label_map_emit import verify_pdf_overall_dimensions


def _floor_plan_pdf_names(bundle: dict[str, bytes]) -> list[str]:
    return sorted(
        name for name in bundle
        if name.lower().endswith(".pdf")
        and (
            "floor-plan" in name.lower().replace("_", "-")
            or "flr-plan" in name.lower().replace("_", "-")
        )
    )


# ---------------------------------------------------------------------------
# BOQ XLSX extraction (openpyxl)
# ---------------------------------------------------------------------------


def extract_boq_xlsx_rows(
    xlsx_bytes: bytes,
) -> list[dict[str, Any]]:
    """Extract normalized BOQ rows from a BOQ XLSX workbook.

    Returns a list of dicts with keys: description, discipline, quantity,
    unit, unit_price, amount, trace (all numeric amounts as float where
    applicable).  The ``trace`` key contains the raw Trace column string.
    """
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    # The estimate opens on ปร.4. The named ledger keeps the legacy trace columns.
    ledger_name = next((name for name in wb.sheetnames if name.startswith("BOQ-")), None)
    ws = wb[ledger_name] if ledger_name else wb.active
    if ws is None:
        raise ValueError("Workbook has no active sheet")

    rows: list[dict[str, Any]] = []
    found_header = False
    has_trace = False
    # First pass: detect if Trace column header is present
    for row_cells in ws.iter_rows(min_row=1, max_row=3, values_only=False):
        values = [str(c.value or "").strip() for c in row_cells]
        if any(v.lower() == "trace" for v in values):
            has_trace = True
            break

    for row_cells in ws.iter_rows(min_row=1, max_row=ws.max_row or 0, values_only=False):
        values = [c.value for c in row_cells]
        if not values or all(v is None for v in values):
            continue
        # Detect header row: contains "Quantity" and either "Description" or "Item Description"
        text_vals = [str(v or "").strip() for v in values]
        has_qty = any("Quantity" in t for t in text_vals)
        has_desc = any(
            t == "Description" or "Item Description" in t or "Description" in t
            for t in text_vals
        )
        if has_qty and has_desc:
            found_header = True
            continue
        if not found_header:
            continue
        # Skip section-break rows and grand-total rows
        first_str = str(values[0] or "").strip()
        if first_str.startswith("---") or first_str.startswith("Grand Total"):
            continue
        # Need at least description + quantity + unit + amount columns
        # Column layout: No., Description, Discipline, Section, Qty, Unit, Unit Price, Amount [, Trace]
        description = str(values[1] or "").strip() if len(values) > 1 else ""
        if not description:
            continue
        # Extract discipline from column index 2 (3rd column)
        discipline = str(values[2] or "").strip().lower() if len(values) > 2 else ""
        try:
            quantity = float(values[4]) if len(values) > 4 and values[4] is not None else 0.0
        except (TypeError, ValueError):
            quantity = 0.0
        unit = str(values[5] or "").strip() if len(values) > 5 else ""
        try:
            unit_price = float(values[6]) if len(values) > 6 and values[6] is not None else 0.0
        except (TypeError, ValueError):
            unit_price = 0.0
        try:
            amount = float(values[7]) if len(values) > 7 and values[7] is not None else 0.0
        except (TypeError, ValueError):
            amount = 0.0
        trace_raw = str(values[8] or "").strip() if len(values) > 8 and has_trace else ""
        row_dict: dict[str, Any] = {
            "description": description,
            "discipline": discipline,
            "quantity": quantity,
            "unit": unit,
            "unit_price": unit_price,
            "amount": amount,
        }
        if trace_raw:
            row_dict["trace"] = trace_raw
        rows.append(row_dict)

    wb.close()
    return rows


def _parse_trace_column(trace_raw: str) -> dict[str, float]:
    """Parse a BOQ XLSX Trace column into ``{dim_id: quantity}``.

    The Trace column contains ``dim_id: value`` pairs separated by ``; ``::

        room-1-width: 6.00; room-1-length: 5.00

    Returns an empty dict if nothing parseable is found.
    """
    result: dict[str, float] = {}
    if not trace_raw:
        return result
    for segment in trace_raw.split(";"):
        segment = segment.strip()
        if ":" not in segment:
            continue
        parts = segment.split(":", 1)
        key = parts[0].strip()
        try:
            val = float(parts[1].strip().replace(",", ""))
        except (ValueError, TypeError):
            continue
        if key and val > 0:
            result[key] = val
    return result


def extract_xlsx_quantities_by_dim_id(
    xlsx_rows: list[dict[str, Any]],
) -> dict[str, float]:
    """Extract ``dim_id → quantity`` from BOQ XLSX Trace columns.

    Iterates all rows, parses the ``trace`` key (if present) via
    :func:`_parse_trace_column`, and merges results into a single dict.
    If duplicate dim_ids are found, the *sum* of all quantities is used.
    """
    merged: dict[str, float] = {}
    for row in xlsx_rows:
        trace_raw = row.get("trace", "")
        if not trace_raw:
            continue
        parsed = _parse_trace_column(trace_raw)
        for dim_id, qty in parsed.items():
            merged[dim_id] = merged.get(dim_id, 0.0) + qty
    return merged


# ---------------------------------------------------------------------------
# BOQ PDF text extraction (pypdf)
# ---------------------------------------------------------------------------

_BOQ_TABLE_HEADERS = [
    "item description", "description", "quantity", "unit",
    "unit price", "amount", "total",
]


def extract_boq_pdf_text(pdf_bytes: bytes) -> list[dict[str, Any]]:
    """Extract BOQ row text from an Owner Summary PDF.

    Uses naive text-based heuristics: looks for table-like rows after
    a "Cost Breakdown" or "BOQ" section heading.

    Returns a list of dicts with keys: description, quantity, unit, amount.
    """
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    all_text = ""
    for page in reader.pages:
        page_text = page.extract_text() or ""
        all_text += page_text + "\n"

    lines = all_text.split("\n")
    # Find the start of the BOQ / Cost Breakdown section.
    # Prefer "Cost Breakdown" (section heading) over "boq" (which can appear
    # in labels like "BOQ Items: 5") or "bill of quantities".
    boq_start = -1
    for idx, line in enumerate(lines):
        lower = line.strip().lower()
        if "cost breakdown" in lower:
            boq_start = idx
            break
    if boq_start < 0:
        for idx, line in enumerate(lines):
            lower = line.strip().lower()
            if "bill of quantities" in lower:
                boq_start = idx
                break
    if boq_start < 0:
        for idx, line in enumerate(lines):
            lower = line.strip().lower()
            # Only match "boq" as a standalone section heading, not inside
            # phrases like "BOQ Items" or at start of a metrics label
            stripped = line.strip()
            if lower == "boq" or lower.startswith("boq\n") or lower == "bill of quantities":
                boq_start = idx
                break

    rows: list[dict[str, Any]] = []
    if boq_start < 0:
        return rows  # No BOQ section found

    # The current Owner Summary prints a discipline, its share, and one cash value.
    # PDF text extraction may place the cash cell on a separate line.
    amount_pattern = r"[\d,]+\.\d{2}"
    summary_pattern = re.compile(
        rf"^(?P<label>.+\s+\(\d+(?:\.\d+)?%\))(?:\s+(?P<amount>{amount_pattern}))?$"
    )
    pending_label = None
    for line in lines[boq_start + 1:]:
        cell = line.strip()
        if "grand total" in cell.casefold() or "room schedule" in cell.casefold():
            break
        if not cell:
            continue
        match = summary_pattern.fullmatch(cell)
        if match:
            pending_label = match["label"]
            printed_amount = match["amount"]
        else:
            printed_amount = cell if re.fullmatch(amount_pattern, cell) else None
        if pending_label and printed_amount is not None:
            rows.append({"description": pending_label, "quantity": 0.0, "unit": "",
                         "amount": float(printed_amount.replace(",", ""))})
        if not match or printed_amount is not None:
            pending_label = None
    if rows:
        return rows

    # Collect all candidate lines from the Cost Breakdown section onward.
    # The PDF text extraction may spread table cells across separate lines
    # (e.g. "Civil" on line N, "126,000.00" on line N+1), so we merge
    # adjacent non-numeric + numeric lines into 2-part summary rows.
    boq_content_lines: list[str] = []
    # Add the matched line content (split by embedded newlines)
    boq_content_lines.extend(lines[boq_start].split("\n"))
    # Add subsequent lines
    boq_content_lines.extend(lines[boq_start + 1:])

    # Merge consecutive single-token lines into summary pairs:
    # e.g. ["Civil", "126,000.00", "Architecture", "26,100.00"]
    # becomes ["Civil 126,000.00", "Architecture 26,100.00"]
    merged: list[str] = []
    i = 0
    while i < len(boq_content_lines):
        stripped = boq_content_lines[i].strip()
        if not stripped:
            i += 1
            continue
        # Skip header / grand total lines (they don't merge)
        lower = stripped.lower()
        if any(h in lower for h in _BOQ_TABLE_HEADERS):
            i += 1
            continue
        if stripped.startswith("Grand Total"):
            i += 1
            continue
        if "total" in lower and "thb" in lower:
            i += 1
            continue

        parts = stripped.split()
        if len(parts) < 2 and _safe_float(stripped) is not None and i + 1 < len(boq_content_lines):
            # This line is a lone number. Look back to see if previous line was a label.
            if merged:
                last = merged[-1]
                last_parts = last.split()
                if len(last_parts) < 2 and _safe_float(last_parts[-1]) is None:
                    # Merge: previous label + this number
                    merged[-1] = last + " " + stripped
                    i += 1
                    continue
            # If next line is a label, merge: this number + next label
            next_stripped = boq_content_lines[i + 1].strip()
            next_lower = next_stripped.lower()
            next_is_data = (
                next_stripped
                and not any(h in next_lower for h in _BOQ_TABLE_HEADERS)
                and not next_stripped.startswith("Grand Total")
                and not ("total" in next_lower and "thb" in next_lower)
            )
            if next_is_data and _safe_float(next_stripped) is None:
                merged.append(stripped + " " + next_stripped)
                i += 2
                continue

        merged.append(stripped)
        i += 1

    for line in merged:
        stripped = line.strip()
        if not stripped:
            continue
        # Skip header / non-data rows (re-check after merge)
        lower = stripped.lower()
        if any(h in lower for h in _BOQ_TABLE_HEADERS):
            continue
        if stripped.startswith("Grand Total"):
            continue
        if "total" in lower and "thb" in lower:
            continue
        # Try to parse: look for a number near end (amount)
        parts = stripped.split()
        if len(parts) < 2:
            continue
        # Two formats:
        # 1) Itemized BOQ: "description ... qty unit amount" (>= 4 parts)
        # 2) Summary: "Discipline Total" (2 parts, e.g. "Civil 126,000.00")
        amount_candidate = _safe_float(parts[-1])
        if amount_candidate is None:
            continue
        if len(parts) >= 4:
            # Itemized: last=amount, second-last=unit, third-last=qty
            unit_candidate = parts[-2]
            qty_candidate = _safe_float(parts[-3])
            if qty_candidate is not None:
                description = " ".join(parts[:-3])
                rows.append({
                    "description": description,
                    "quantity": qty_candidate,
                    "unit": unit_candidate if not _safe_float(unit_candidate) else "",
                    "amount": amount_candidate,
                })
        else:
            # Summary format: "Discipline Total"
            description = " ".join(parts[:-1])
            rows.append({
                "description": description,
                "quantity": 0.0,
                "unit": "",
                "amount": amount_candidate,
            })

    return rows


def _safe_float(value: str) -> float | None:
    """Try to parse a float from string, stripping currency symbols."""
    cleaned = value.replace(",", "").replace("THB", "").replace("Baht", "").strip()
    try:
        return float(cleaned)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------


def normalize_boq_row(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize a BOQ row dict: lower-case description, float quantities."""
    return {
        "description": str(row.get("description", "")).strip().lower(),
        "quantity": float(row.get("quantity", 0.0)),
        "unit": str(row.get("unit", "")).strip().lower(),
        "amount": float(row.get("amount", 0.0)),
    }


def compare_boq_rows(
    xlsx_rows: list[dict[str, Any]],
    pdf_rows: list[dict[str, Any]],
    tolerance: float = 0.005,
) -> list[dict[str, Any]]:
    """Compare XLSX BOQ rows against PDF BOQ rows.

    Returns a list of drift entries, one per row index where a mismatch
    exceeds tolerance. Empty list = all match.
    """
    normal_xlsx = [normalize_boq_row(r) for r in xlsx_rows]
    normal_pdf = [normalize_boq_row(r) for r in pdf_rows]

    drifts: list[dict[str, Any]] = []
    max_len = max(len(normal_xlsx), len(normal_pdf))

    for idx in range(max_len):
        if idx >= len(normal_xlsx):
            drifts.append({
                "row": idx, "reason": "missing_in_xlsx",
                "pdf_desc": normal_pdf[idx]["description"],
            })
            continue
        if idx >= len(normal_pdf):
            drifts.append({
                "row": idx, "reason": "missing_in_pdf",
                "xlsx_desc": normal_xlsx[idx]["description"],
            })
            continue

        xr = normal_xlsx[idx]
        pr = normal_pdf[idx]

        desc_match = xr["description"] == pr["description"]
        qty_match = (
            xr["quantity"] == 0.0 and pr["quantity"] == 0.0
        ) or math.isclose(xr["quantity"], pr["quantity"], rel_tol=tolerance)
        amount_match = (
            xr["amount"] == 0.0 and pr["amount"] == 0.0
        ) or math.isclose(xr["amount"], pr["amount"], rel_tol=tolerance)

        if not (desc_match and qty_match and amount_match):
            drifts.append({
                "row": idx,
                "reason": "mismatch",
                "xlsx": xr,
                "pdf": pr,
                "desc_match": desc_match,
                "qty_match": qty_match,
                "amount_match": amount_match,
            })

    return drifts


# ---------------------------------------------------------------------------
# DXF dim_source_map helpers
# ---------------------------------------------------------------------------


def extract_dxf_measurements(dxf_bytes: bytes) -> dict[str, float]:
    """Extract dim_id → measurement(mm) from DXF DIMENSION XDATA."""
    import ezdxf

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
        tmp.write(dxf_bytes)
        tmp_path = tmp.name
    try:
        doc = ezdxf.readfile(tmp_path)
    except Exception:
        return {}
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    measurements: dict[str, float] = {}
    for entity in doc.modelspace().query("DIMENSION"):
        dim_id = _extract_dim_id(entity)
        if dim_id and hasattr(entity, "get_measurement"):
            try:
                measurements[dim_id] = float(entity.get_measurement())  # type: ignore[union-attr]
            except Exception:
                pass
    return measurements


def _extract_dim_id(entity: Any) -> str | None:
    """Extract dim_id from SCAFFOLD XDATA on a DXF entity."""
    try:
        xdata = entity.get_xdata("SCAFFOLD")
    except Exception:
        return None
    if not xdata:
        return None
    for tag in xdata:
        value = getattr(tag, "value", None)
        if isinstance(value, str) and value.startswith("dim_id="):
            return value.split("=", 1)[1]
    return None


def _auxiliary_dimension_ids(dxf_bytes: bytes, declared_layouts: set[str]) -> set[str]:
    """Scope PDF labels by actual native view owners,not dimension ID spelling."""
    import ezdxf

    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    owners: dict[str, str] = {}
    for entity in document.modelspace().query("DIMENSION"):
        identity = _extract_dim_id(entity)
        if not identity:
            raise ValueError(f"DIMENSION {entity.dxf.handle}: missing dim_id")
        layouts = [str(tag.value).split("=", 1)[1] for tag in entity.get_xdata("SCAFFOLD")
                   if tag.code == 1000 and str(tag.value).startswith("sheet_layout=")]
        if len(layouts) > 1:
            raise ValueError(f"{identity}: ambiguous source view owner {layouts}")
        owner = layouts[0] if layouts else "Layout1"
        if owner not in document.layouts or (owner != "Layout1" and owner not in declared_layouts):
            raise ValueError(f"{identity}: unresolved source view owner {owner}")
        if identity in owners:
            raise ValueError(f"{identity}: duplicate native source dimension")
        owners[identity] = owner
    return {identity for identity, owner in owners.items() if owner != "Layout1"}


# ---------------------------------------------------------------------------
# BOQ discipline-level comparison
# ---------------------------------------------------------------------------

_DISCIPLINE_KEYWORDS: dict[str, list[str]] = {
    "architecture": ["plaster", "tile", "floor", "wall", "paint", "ceiling", "architecture"],
    "civil": ["concrete", "steel", "rebar", "foundation", "civil", "structural"],
    "electrical": ["cable", "wiring", "switch", "outlet", "electrical", "light"],
    "sanitary": ["pipe", "plumbing", "sanitary", "drain", "water"],
    "door/window": ["door", "window", "frame"],
}

_KNOWN_DISCIPLINES = frozenset(_DISCIPLINE_KEYWORDS.keys())


def _classify_discipline_by_description(description: str) -> str:
    """Map a BOQ item description to a discipline based on keyword matching."""
    lower = description.lower()
    for disc, keywords in _DISCIPLINE_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return disc
    return "unknown"


def _aggregate_xlsx_by_discipline(
    xlsx_rows: list[dict[str, Any]],
) -> dict[str, float]:
    """Aggregate XLSX BOQ rows by discipline, returning discipline → total amount.

    Uses the actual `discipline` field extracted from the XLSX column.
    Falls back to keyword matching only if discipline field is empty.
    """
    totals: dict[str, float] = {}
    for r in xlsx_rows:
        amt = float(r.get("amount", 0.0))
        disc = str(r.get("discipline", "")).strip().lower()
        if not disc or disc not in _KNOWN_DISCIPLINES:
            desc = r.get("description", "")
            disc = _classify_discipline_by_description(desc)
        totals[disc] = totals.get(disc, 0.0) + amt
    return totals


def _aggregate_pdf_by_discipline(
    pdf_rows: list[dict[str, Any]],
) -> dict[str, float]:
    """Aggregate PDF Owner Summary rows by discipline.

    The Owner Summary PDF uses discipline-level rows like:
      Discipline        Total (THB)
      Architecture      59,525.00
      Civil             126,000.00
      Grand Total       211,475.00

    Each row's description is matched against known discipline names.
    """
    totals: dict[str, float] = {}
    for r in pdf_rows:
        desc = r.get("description", "").strip()
        amt = float(r.get("amount", 0.0))
        if amt <= 0:
            continue
        lower = desc.lower()
        for disc in _KNOWN_DISCIPLINES:
            if disc in lower:
                totals[disc] = totals.get(disc, 0.0) + amt
                break
    return totals


def compare_boq_by_discipline(
    xlsx_rows: list[dict[str, Any]],
    pdf_rows: list[dict[str, Any]],
    tolerance: float = 0.005,
) -> list[dict[str, Any]]:
    """Compare XLSX BOQ amounts against PDF by discipline aggregation.

    Aggregates XLSX itemized rows by discipline (using description keywords),
    then compares each discipline subtotal against the matching PDF summary
    row amount (within tolerance). Also compares grand totals.

    Returns:
        List of drift entries, one per discipline where mismatch exceeds tolerance.
        Empty list = all match.
    """
    xlsx_by_disc = _aggregate_xlsx_by_discipline(xlsx_rows)
    pdf_by_disc = _aggregate_pdf_by_discipline(pdf_rows)

    xlsx_grand = sum(xlsx_by_disc.values())
    pdf_grand = sum(pdf_by_disc.values())

    drifts: list[dict[str, Any]] = []

    # Compare discipline subtotals
    all_disciplines = sorted(set(list(xlsx_by_disc.keys()) + list(pdf_by_disc.keys())))
    for disc in all_disciplines:
        xlsx_amt = xlsx_by_disc.get(disc, 0.0)
        pdf_amt = pdf_by_disc.get(disc, 0.0)
        if xlsx_amt == 0.0 and pdf_amt == 0.0:
            continue
        match = (
            (xlsx_amt == 0.0 and pdf_amt == 0.0)
            or math.isclose(xlsx_amt, pdf_amt, rel_tol=tolerance)
        )
        if not match:
            drifts.append({
                "discipline": disc,
                "reason": "discipline_mismatch",
                "xlsx_amount": xlsx_amt,
                "pdf_amount": pdf_amt,
                "diff": xlsx_amt - pdf_amt,
            })

    # Compare grand totals
    if xlsx_grand > 0 and pdf_grand > 0:
        grand_match = math.isclose(xlsx_grand, pdf_grand, rel_tol=tolerance)
        if not grand_match:
            drifts.append({
                "discipline": "__grand_total__",
                "reason": "grand_total_mismatch",
                "xlsx_amount": xlsx_grand,
                "pdf_amount": pdf_grand,
                "diff": xlsx_grand - pdf_grand,
            })

    return drifts


# ---------------------------------------------------------------------------
# 4-way drift detection
# ---------------------------------------------------------------------------


def verify_four_way_drift(
    source_map: dict[str, Any],
    dxf_measurements: dict[str, float],
    pdf_labels: dict[str, float],
    xlsx_quantities: dict[str, float] | None = None,
    tolerance: float = 0.005,
    tolerance_mm: float = 1.0,
) -> dict[str, Any]:
    """Detect dimension drift across all artifacts.

    Args:
        source_map: dim_source_map dict with "entries" list.
        dxf_measurements: dim_id → measurement mm from DXF.
        pdf_labels: dim_id → label value mm from PDF dimension labels.
        xlsx_quantities: dim_id → quantity from XLSX (optional).
        tolerance: relative tolerance for numeric comparison.
        tolerance_mm: absolute mm tolerance for DXF measurements.

    Returns:
        Dict with "verdict" (PASS/FAIL), "drifts" list, and metadata.
    """
    entries = source_map.get("entries", [])
    drifts: list[dict[str, Any]] = []

    for entry in entries:
        dim_id = entry.get("dim_id", "")
        expected_mm = float(entry.get("expected_mm", 0))

        # DXF check
        dxf_mm = dxf_measurements.get(dim_id)
        if dxf_mm is not None and not math.isclose(dxf_mm, expected_mm, abs_tol=tolerance_mm):
            drifts.append({
                "dim_id": dim_id,
                "pair": "source_map_vs_dxf",
                "expected_mm": expected_mm,
                "dxf_mm": dxf_mm,
                "diff_mm": dxf_mm - expected_mm,
            })

        # PDF label check
        pdf_mm = pdf_labels.get(dim_id)
        if pdf_mm is not None and not math.isclose(pdf_mm, expected_mm, abs_tol=tolerance_mm):
            drifts.append({
                "dim_id": dim_id,
                "pair": "source_map_vs_pdf",
                "expected_mm": expected_mm,
                "pdf_mm": pdf_mm,
                "diff_mm": pdf_mm - expected_mm,
            })

        # XLSX check (if applicable)
        if xlsx_quantities is not None and dim_id in xlsx_quantities:
            xlsx_val = xlsx_quantities[dim_id]
            source_val = float(entry.get("value_m", 0))
            if source_val > 0 and not math.isclose(xlsx_val, source_val, rel_tol=tolerance):
                drifts.append({
                    "dim_id": dim_id,
                    "pair": "source_map_vs_xlsx",
                    "source_value_m": source_val,
                    "xlsx_value_m": xlsx_val,
                    "diff_m": xlsx_val - source_val,
                })

    verdict = "PASS" if not drifts else "FAIL"
    return {
        "verdict": verdict,
        "drifts": drifts,
        "drift_count": len(drifts),
        "checked_entries": len(entries),
        "timestamp": render_source_time().isoformat(),
    }


# ---------------------------------------------------------------------------
# Full cross-artifact verifier
# ---------------------------------------------------------------------------

_ALLOWED_SOURCE_STATUSES = {"verified", "preliminary", "needs_data"}


def cross_artifact_verify(
    artifact_bundle_or_bytes: bytes | dict[str, Any],
    skip_verdict_proof_check: bool = False,
) -> dict[str, Any]:
    """Run full cross-artifact verification on a ZIP bundle or bundle dict.

    Args:
        artifact_bundle_or_bytes: Either a ZIP bytes object (as produced by DXFGenerator)
            or a pre-parsed dict of {name: bytes}.
        skip_verdict_proof_check: If True, skip the self-referential check for
            cross_artifact_verdict.json in the bundle. Used during verdict building
            (chicken-egg problem: the verdict file doesn't exist yet).

    Returns:
        Verdict dict with "verdict", "checks", and "errors".
    """
    if isinstance(artifact_bundle_or_bytes, dict):
        bundle = artifact_bundle_or_bytes
    else:
        bundle = _unpack_zip(artifact_bundle_or_bytes)

    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []
    floor_plan_pdf_names = _floor_plan_pdf_names(bundle)

    # Load manifest
    manifest_raw = bundle.get("manifest.json")
    if not manifest_raw:
        return {"verdict": "FAIL", "checks": [], "errors": ["manifest.json missing"]}

    manifest = json.loads(manifest_raw)

    # Collect per-floor data for 4-way drift (CRITICAL 4)
    all_source_maps: dict[str, dict[str, Any]] = {}
    all_dxf_measurements: dict[str, dict[str, float]] = {}
    all_pdf_labels: dict[str, dict[str, float]] = {}

    for floor_index, floor_entry in enumerate(manifest.get("floors", [])):
        fn = str(floor_entry.get("floor_number", "?"))
        proofs = floor_entry.get("proofs", {})

        # 1. dim_source_map validation
        ds_map_path = proofs.get("dim_source_map", "")
        if not ds_map_path or ds_map_path not in bundle:
            errors.append(f"Floor {fn}: dim_source_map missing from bundle")
            continue

        ds_map = json.loads(bundle[ds_map_path])
        all_source_maps[fn] = ds_map

        ds_entries = ds_map.get("entries", [])

        # Schema validation
        if ds_map.get("schema") != "scaffold.dim_source_map/1":
            errors.append(f"Floor {fn}: dim_source_map schema mismatch")

        # WARNING 5: deeper schema validation
        seen_dim_ids: set[str] = set()
        for ei, entry in enumerate(ds_entries, start=1):
            dim_id = entry.get("dim_id", "")
            if not dim_id:
                errors.append(f"Floor {fn}: entry #{ei} missing dim_id")
                continue

            # dim_id uniqueness
            if dim_id in seen_dim_ids:
                errors.append(
                    f"Floor {fn}: duplicate dim_id '{dim_id}' in entry #{ei}"
                )
            seen_dim_ids.add(dim_id)

            # value_m must be numeric > 0
            value_m = entry.get("value_m")
            if not isinstance(value_m, (int, float)):
                errors.append(
                    f"Floor {fn}: dim_id '{dim_id}' entry #{ei}: "
                    f"value_m must be numeric, got {type(value_m).__name__}"
                )
            elif value_m <= 0:
                errors.append(
                    f"Floor {fn}: dim_id '{dim_id}' entry #{ei}: "
                    f"value_m must be > 0, got {value_m}"
                )

            # expected_mm must be numeric
            expected_mm_val = entry.get("expected_mm")
            if not isinstance(expected_mm_val, (int, float)):
                errors.append(
                    f"Floor {fn}: dim_id '{dim_id}' entry #{ei}: "
                    f"expected_mm must be numeric, got {type(expected_mm_val).__name__}"
                )

            # tolerance_mm must be numeric >= 0
            tolerance_mm = entry.get("tolerance_mm")
            if tolerance_mm is not None:
                if not isinstance(tolerance_mm, (int, float)):
                    errors.append(
                        f"Floor {fn}: dim_id '{dim_id}' entry #{ei}: "
                        f"tolerance_mm must be numeric, got {type(tolerance_mm).__name__}"
                    )
                elif tolerance_mm < 0:
                    errors.append(
                        f"Floor {fn}: dim_id '{dim_id}' entry #{ei}: "
                        f"tolerance_mm must be >= 0, got {tolerance_mm}"
                    )

            # source_status must be in allowed set
            source_status = entry.get("source_status")
            if source_status is not None and source_status not in _ALLOWED_SOURCE_STATUSES:
                errors.append(
                    f"Floor {fn}: dim_id '{dim_id}' entry #{ei}: "
                    f"invalid source_status '{source_status}', "
                    f"must be one of {sorted(_ALLOWED_SOURCE_STATUSES)}"
                )

        checks.append({
            "check": "dim_source_map_schema",
            "floor": fn,
            "entry_count": len(ds_entries),
            "pass": not errors or all(
                f"Floor {fn}" not in e for e in errors[-5:]
            ),
        })

        # 2. DXF dimension check (CRITICAL 2)
        dxf_path = floor_entry.get("dxf_file", "")
        dxf_measurements: dict[str, float] = {}

        # CRITICAL 1: Missing or empty dxf_file must be treated as failure
        if not dxf_path:
            errors.append(
                f"Floor {fn}: dxf_file path is missing or empty in manifest — "
                f"DXF dimension check cannot proceed"
            )
        elif dxf_path and dxf_path in bundle:
            dxf_measurements = extract_dxf_measurements(bundle[dxf_path])
            all_dxf_measurements[fn] = dxf_measurements
            dxf_dim_ids = set(dxf_measurements.keys())
            map_dim_ids = {e["dim_id"] for e in ds_entries if e.get("dim_id")}

            missing_in_dxf = map_dim_ids - dxf_dim_ids
            if missing_in_dxf:
                errors.append(
                    f"Floor {fn}: dim_ids missing from DXF: {sorted(missing_in_dxf)}"
                )

            # CRITICAL 2: Check if DXF has fewer dim_ids than source_map entries
            if map_dim_ids and len(dxf_dim_ids) < len(map_dim_ids):
                errors.append(
                    f"Floor {fn}: DXF has {len(dxf_dim_ids)} dim_ids but "
                    f"source_map has {len(map_dim_ids)} entries"
                )

            # Measurement tolerance check
            for entry in ds_entries:
                dim_id = entry.get("dim_id", "")
                if dim_id not in dxf_measurements:
                    continue
                expected_mm = float(entry.get("expected_mm", 0))
                actual_mm = dxf_measurements[dim_id]
                tol = float(entry.get("tolerance_mm", 1.0))
                if not math.isclose(actual_mm, expected_mm, abs_tol=tol):
                    errors.append(
                        f"Floor {fn}: {dim_id} DXF measurement {actual_mm:.3f} != "
                        f"expected {expected_mm:.3f} (tol {tol:.3f})"
                    )

            checks.append({
                "check": "dxf_dim_agreement",
                "floor": fn,
                "dxf_dim_count": len(dxf_measurements),
                "pass": bool(dxf_measurements),
            })
        elif dxf_path and dxf_path not in bundle:
            # CRITICAL 2: manifest references dxf_file but it's not in bundle
            errors.append(
                f"Floor {fn}: DXF file '{dxf_path}' referenced in manifest "
                f"but not found in bundle"
            )

        # 3. dim_label_map check (D3) — CRITICAL 3: verify PDF labels vs source map
        dim_label_path = proofs.get("dim_label_map", "")
        pdf_labels: dict[str, float] = {}
        dim_label_errors = 0

        # CRITICAL 3: dim_source_map exists but dim_label_map proof missing
        if ds_map_path and ds_map_path in bundle and not dim_label_path:
            errors.append(
                f"Floor {fn}: dim_source_map exists but dim_label_map proof "
                f"is missing — D3 proof is required"
            )
        elif dim_label_path and dim_label_path not in bundle:
            errors.append(
                f"Floor {fn}: dim_label_map path '{dim_label_path}' declared "
                f"in proofs but not found in bundle"
            )

        if dim_label_path and dim_label_path in bundle:
            from app.services.generators.dim_label_map_emit import (
                extract_pdf_dimension_labels,
                parse_dim_label_map,
            )

            dim_label_map_data = json.loads(bundle[dim_label_path])
            label_entries = dim_label_map_data.get("entries", [])
            parsed_label_map = parse_dim_label_map(bundle[dim_label_path])
            auxiliary_dim_ids: set[str] = set()
            declared_layouts = {row["layout_name"] for row in floor_entry.get("auxiliary_sheets", [])}
            if floor_plan_pdf_names and declared_layouts and dxf_path in bundle:
                import ezdxf
                try:
                    auxiliary_dim_ids = _auxiliary_dimension_ids(bundle[dxf_path], declared_layouts)
                except (ezdxf.DXFError, ValueError, TypeError, UnicodeError) as exc:
                    errors.append(f"Floor {fn}: PDF dimension view ownership failed: {exc}")
                    dim_label_errors += 1
            plan_label_map = {identity: row for identity, row in parsed_label_map.items()
                              if identity not in auxiliary_dim_ids}
            if auxiliary_dim_ids:
                warnings.append(f"Floor {fn}: {len(auxiliary_dim_ids)} auxiliary dimension PDF labels "
                                "are NOT VERIFIED by a floor-plan PDF;matching view PDFs required")
            checks.append({"check": "dimension_pdf_view_scope", "floor": fn,
                           "plan_dim_ids": sorted(plan_label_map), "auxiliary_dim_ids": sorted(auxiliary_dim_ids),
                           "auxiliary_pdf_verified": False, "pass": dim_label_errors == 0})
            checks.append({
                "check": "dim_label_map_present",
                "floor": fn,
                "entry_count": len(label_entries),
                "pass": True,
            })

            # Step 1: Try to extract REAL PDF dimension labels from any floor
            # plan PDFs in the bundle (e.g., from a bundled floor plan document
            # like FLR-PLAN-DXF or A1 series PDF). If real labels exist, they
            # take priority over dim_label_map values for the source_map check.
            real_pdf_labels: dict[str, float] = {}
            pdf_files_found: list[str] = []
            for bundle_name in floor_plan_pdf_names:
                bundle_data = bundle[bundle_name]
                pdf_files_found.append(bundle_name)
                try:
                    pdf_labels_from_content = extract_pdf_dimension_labels(
                        bundle_data, plan_label_map, page_index=floor_index,
                    )
                    real_pdf_labels.update(pdf_labels_from_content)
                except (PyPdfError, ValueError, TypeError, IndexError, OSError) as exc:
                    errors.append(f"Floor {fn}: {bundle_name}: PDF dimension extraction failed: {type(exc).__name__}: {exc}")
                    dim_label_errors += 1

            # CRITICAL 4: If floor-plan PDF files exist but extraction returned 0
            # labels, report an error and do NOT fall back to dim_label_map.
            # Only use dim_label_map as fallback when NO applicable floor-plan
            # PDF exists at all.
            pdf_labels_from_real: bool = bool(real_pdf_labels)
            dim_ids_with_pdf_not_found: set[str] = set()
            use_dim_label_map_fallback: bool = True
            if pdf_files_found and not pdf_labels_from_real:
                errors.append(
                    f"Floor {fn}: PDF files found ({len(pdf_files_found)}) "
                    f"but dimension labels could not be extracted — "
                    f"dim_label_map fallback DISABLED"
                )
                use_dim_label_map_fallback = False
                dim_label_errors += 1
            elif pdf_files_found and pdf_labels_from_real:
                # CRITICAL 2: Track dim_ids that have dim_label_map entries but
                # the real PDF did NOT yield a label.  These must be flagged as
                # errors — we cannot silently fall back to dim_label_map for them.
                expected_dim_ids = set(plan_label_map)
                dim_ids_with_pdf_not_found = expected_dim_ids - set(real_pdf_labels.keys())
                dim_label_errors += len(dim_ids_with_pdf_not_found)
                for missing_did in sorted(dim_ids_with_pdf_not_found):
                    errors.append(
                        f"Floor {fn}: dim_id '{missing_did}' has dim_label_map "
                        f"entry but no matching label was found in the floor-plan "
                        f"PDF — cannot verify PDF label value"
                    )
            elif not pdf_files_found and dim_label_path and dim_label_path in bundle:
                # CRITICAL 4: dim_label_map exists (D3 proof is expected) but
                # no floor-plan PDF found — cannot verify real PDF labels.
                # Mark as WARNING (not error) because dim_label_map values
                # are still checked against source_map.
                warnings.append(
                    f"Floor {fn}: dim_label_map found but no floor-plan PDF "
                    f"in bundle — dimension label check is NOT VERIFIED "
                    f"(no real PDF labels to verify against)"
                )

            # Build dim_id → label value map from dim_label_map (fallback)
            # Real PDF labels override dim_label_map values when available.
            # IMPORTANT: When real PDF existed for a dim_id but the label was
            # NOT found, we do NOT use dim_label_map fallback for that dim_id
            # (it has already been reported as an error above).
            # ALSO: When PDF files were found but extraction yielded 0 labels,
            # we skip the fallback entirely (use_dim_label_map_fallback=False).
            if use_dim_label_map_fallback:
                for le in label_entries:
                    dim_id = le.get("dim_id", "")
                    if pdf_files_found and dim_id in auxiliary_dim_ids:
                        continue
                    if dim_id in dim_ids_with_pdf_not_found:
                        # Skip fallback — PDF existed but label not found,
                        # already reported as error above.
                        continue
                    label_text = le.get("label_text", "")
                    try:
                        pdf_labels[dim_id] = float(label_text)
                    except (ValueError, TypeError):
                        pass

            # Override with real PDF content if we found any
            if pdf_labels_from_real:
                pdf_labels.update(real_pdf_labels)

            all_pdf_labels[fn] = pdf_labels

            # Check PDF label values against source_map expected_mm
            # Track mismatches to set pass=False when errors exist (WARNING 4)
            for entry in ds_entries:
                dim_id = entry.get("dim_id", "")
                if dim_id not in pdf_labels:
                    continue
                expected_mm = float(entry.get("expected_mm", 0))
                pdf_value = pdf_labels[dim_id]
                tol = float(entry.get("tolerance_mm", 1.0))
                if not math.isclose(pdf_value, expected_mm, abs_tol=tol):
                    errors.append(
                        f"Floor {fn}: {dim_id} PDF label {pdf_value:.3f}mm != "
                        f"source_map expected {expected_mm:.3f}mm "
                        f"(tol {tol:.3f})"
                    )
                    dim_label_errors += 1

            checks.append({
                "check": "dim_label_vs_source_map",
                "floor": fn,
                "label_count": len(pdf_labels),
                "pass": dim_label_errors == 0,
            })

        # 4. source_status check (D4/D5)
        source_status = floor_entry.get("source_status", "")
        if source_status == "verified":
            errors.append(
                f"Floor {fn}: source_status='verified' without full proof chain"
            )

    # CRITICAL 1: skip self-referential cross_artifact_verdict proof check
    # when building the verdict (chicken-egg problem).
    if not skip_verdict_proof_check:
        has_verdict = any(
            "cross_artifact_verdict" in name for name in bundle
        )
        checks.append({
            "check": "cross_artifact_verdict_proof",
            "present": has_verdict,
            "pass": has_verdict,
        })
        if not has_verdict:
            errors.append("cross_artifact_verdict.json missing from bundle proofs")

    # CRITICAL 2: BOQ XLSX ↔ PDF comparison
    # Collect ALL BOQ XLSX files from bundle (WARNING 3: multi-BOQ support)
    boq_xlsx_names = _find_all_boq_xlsx_in_bundle(bundle)
    boq_pdf_name = _find_boq_pdf_in_bundle(bundle)
    if boq_xlsx_names and boq_pdf_name is not None:
        try:
            # Aggregate rows from ALL BOQ XLSX files
            all_xlsx_rows: list[dict[str, Any]] = []
            xlsx_extraction_errors: list[str] = []
            for xlsx_name in boq_xlsx_names:
                try:
                    rows = extract_boq_xlsx_rows(bundle[xlsx_name])
                    if rows:
                        all_xlsx_rows.extend(rows)
                    else:
                        xlsx_extraction_errors.append(
                            f"BOQ XLSX '{xlsx_name}' found but 0 rows extracted"
                        )
                except Exception as exc:
                    xlsx_extraction_errors.append(
                        f"BOQ XLSX '{xlsx_name}' extraction failed: {exc}"
                    )

            pdf_rows = extract_boq_pdf_text(bundle[boq_pdf_name])

            # Report extraction errors
            for err in xlsx_extraction_errors:
                errors.append(err)
            if not pdf_rows:
                errors.append(
                    f"BOQ PDF '{boq_pdf_name}' found but 0 rows extracted"
                )

            if all_xlsx_rows and pdf_rows:
                # Use discipline-level aggregation comparison
                # (Owner Summary PDF has discipline totals)
                boq_drifts = compare_boq_by_discipline(
                    all_xlsx_rows, pdf_rows, tolerance=0.005,
                )
                if boq_drifts:
                    for d in boq_drifts[:10]:
                        errors.append(
                            f"BOQ drift ({d.get('discipline', '?')}): "
                            f"{d.get('reason', 'mismatch')} "
                            f"XLSX={d.get('xlsx_amount', 0):.2f} "
                            f"PDF={d.get('pdf_amount', 0):.2f} "
                            f"diff={d.get('diff', 0):.2f}"
                        )
                checks.append({
                    "check": "boq_xlsx_vs_pdf",
                    "xlsx_row_count": len(all_xlsx_rows),
                    "xlsx_file_count": len(boq_xlsx_names),
                    "pdf_row_count": len(pdf_rows),
                    "xlsx_disciplines": len(_aggregate_xlsx_by_discipline(all_xlsx_rows)),
                    "pdf_disciplines": len(_aggregate_pdf_by_discipline(pdf_rows)),
                    "drift_count": len(boq_drifts),
                    "pass": len(boq_drifts) == 0 and all_xlsx_rows and pdf_rows,
                })
            else:
                # Either XLSX or PDF had 0 rows — mark as FAIL
                checks.append({
                    "check": "boq_xlsx_vs_pdf",
                    "xlsx_row_count": len(all_xlsx_rows),
                    "xlsx_file_count": len(boq_xlsx_names),
                    "pdf_row_count": len(pdf_rows),
                    "drift_count": 0,
                    "pass": False,
                })
        except Exception as exc:
            errors.append(f"BOQ cross-artifact comparison failed: {exc}")

    # CRITICAL 1: 4-way drift detection across all floors
    # Build xlsx_quantities from BOQ Trace columns
    xlsx_quantities: dict[str, float] = {}
    for xlsx_name in boq_xlsx_names:
        try:
            xlsx_rows = extract_boq_xlsx_rows(bundle[xlsx_name])
            xlsx_quantities.update(extract_xlsx_quantities_by_dim_id(xlsx_rows))
        except Exception:
            pass
    has_xlsx_trace_data = bool(xlsx_quantities)

    for fn in sorted(all_source_maps.keys()):
        source_map = all_source_maps.get(fn, {})
        dxf_meas = all_dxf_measurements.get(fn, {})
        pdf_lbls = all_pdf_labels.get(fn, {})
        if not source_map.get("entries"):
            continue

        drift_result = verify_four_way_drift(
            source_map=source_map,
            dxf_measurements=dxf_meas,
            pdf_labels=pdf_lbls,
            xlsx_quantities=xlsx_quantities if has_xlsx_trace_data else None,
            tolerance=0.005,
            tolerance_mm=1.0,
        )
        if drift_result["drift_count"] > 0:
            for d in drift_result["drifts"][:10]:
                errors.append(
                    f"Floor {fn} 4-way drift: {d['dim_id']} {d['pair']} "
                    f"diff={d.get('diff_mm', d.get('diff_m', '?'))}"
                )
        checks.append({
            "check": "four_way_drift",
            "floor": fn,
            "drift_count": drift_result["drift_count"],
            "checked_entries": drift_result["checked_entries"],
            "pass": drift_result["verdict"] == "PASS",
        })

    # WARNING 3: BOQ trace enforcement
    # When BOQ XLSX files exist but none have a Trace column with usable
    # dim_id→quantity data, add an error (not just a warning) because
    # 4-way drift without XLSX trace is incomplete.
    if boq_xlsx_names and not has_xlsx_trace_data:
        errors.append(
            "BOQ XLSX files present but no Trace column data found — "
            "dim_id→quantity trace is REQUIRED for complete 4-way drift "
            "detection (source↔XLSX leg cannot be verified)"
        )

    # WARNING 6: Final verdict must also scan checks for any pass=False entries.
    for c in checks:
        if c.get("pass") is False:
            ck_name = c.get("check", "?")
            errors.append(f"Check '{ck_name}' failed (pass=False)")

    if floor_plan_pdf_names:
        if len(floor_plan_pdf_names) != 1:
            errors.append(
                "Paired floor-plan PDF is ambiguous: expected one document "
                f"but found {floor_plan_pdf_names}"
            )
        elif len(all_source_maps) == len(manifest.get("floors", [])):
            run_id = manifest.get("design_run_id")
            if not isinstance(run_id, str) or not run_id:
                errors.append("Paired floor-plan PDF requires a CAD design run identity")
            floor_numbers = [
                str(floor["floor_number"]) for floor in manifest["floors"]
            ]
            model_bytes = bundle.get("proofs/drawing_set_model.json")
            if model_bytes is None:
                errors.append("Paired floor-plan PDF requires drawing_set_model.json")
            else:
                try:
                    model = json.loads(model_bytes)
                    floor_models = {
                        str(floor["floor_number"]): floor
                        for floor in model["composition"]["floors"]
                    }
                    errors.extend(
                        verify_pdf_overall_dimensions(
                            bundle[floor_plan_pdf_names[0]], all_source_maps,
                            floor_numbers, floor_models,
                            expected_design_run_id=run_id if isinstance(run_id, str) else None,
                        )
                    )
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    errors.append(f"Paired floor-plan drawing model is invalid: {exc}")
        checks.append(
            {
                "check": "floor_plan_pdf_evidence",
                "file_count": len(floor_plan_pdf_names),
                "pass": not errors,
            }
        )
    else:
        warnings.append(
            "No floor-plan PDF is present in this DXF package; "
            "DXF-to-PDF dimension agreement remains unverified"
        )
        checks.append(
            {
                "check": "floor_plan_pdf_evidence",
                "file_count": 0,
                "status": "NEEDS_EVIDENCE",
                "pass": None,
            }
        )

    verdict = (
        "FAIL"
        if errors
        else "PASS"
        if floor_plan_pdf_names
        else "NEEDS_EVIDENCE"
    )
    return {
        "verdict": verdict,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
        "timestamp": render_source_time().isoformat(),
        "floor_count": len(manifest.get("floors", [])),
    }


def _find_all_boq_xlsx_in_bundle(bundle: dict[str, bytes]) -> list[str]:
    """Find ALL BOQ XLSX files in the bundle by name pattern.

    Returns a list of matching names sorted alphabetically for deterministic
    behavior. Supports multi-BOQ bundles (BOQ-ARCH, BOQ-ELEC, BOQ-SAN, etc.).
    """
    names = sorted(
        name for name in bundle
        if name.endswith(".xlsx") and "boq" in name.lower()
    )
    return names


def _find_boq_pdf_in_bundle(bundle: dict[str, bytes]) -> str | None:
    """Find an Owner Summary PDF in the bundle by name pattern."""
    for name in bundle:
        if name.endswith(".pdf") and ("owner" in name.lower() or "summary" in name.lower()):
            return name
    return None


def _unpack_zip(zip_bytes: bytes) -> dict[str, bytes]:
    """Unpack a ZIP into {name: bytes} dict."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        return {name: zf.read(name) for name in zf.namelist()}


# ---------------------------------------------------------------------------
# Build cross_artifact_verdict.json content
# ---------------------------------------------------------------------------


def build_cross_artifact_verdict(
    manifest: dict[str, Any],
    bundle: dict[str, bytes],
) -> dict[str, Any]:
    """Build the cross_artifact_verdict.json content for a ZIP bundle.

    Uses skip_verdict_proof_check=True to avoid the chicken-egg problem:
    the verdict file doesn't exist in the bundle yet when building it.

    Returns a dict suitable for serialization as cross_artifact_verdict.json.
    """
    result = cross_artifact_verify(bundle, skip_verdict_proof_check=True)
    result["schema"] = "scaffold.cross_artifact_verdict/1"
    result["manifest_floor_count"] = manifest.get("floor_count", 0)
    return result
