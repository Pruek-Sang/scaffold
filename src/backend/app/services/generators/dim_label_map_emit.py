"""dim_label_map emission for SCAFFOLD DXF generation.

Generates a dim_label_map.json alongside dim_source_map during DXF
generation, mapping dim_id → label text and unit for PDF traceability.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from typing import Any


def build_dim_label_map(
    dim_source_entries: list[dict[str, Any]],
) -> tuple[bytes, str]:
    """Build dim_label_map.json bytes and its sha256 from dim_source_map entries.

    Each entry maps:
      dim_id → {"label_text": "<value_in_mm>", "unit": "mm"}

    Returns:
        Tuple of (json_bytes, sha256_hex).
    """
    entries: list[dict[str, Any]] = []
    for src_entry in dim_source_entries:
        dim_id = src_entry.get("dim_id", "")
        expected_mm = src_entry.get("expected_mm", 0.0)
        entries.append({
            "dim_id": dim_id,
            "label_text": f"{float(expected_mm):.0f}",
            "unit": "mm",
        })

    data: dict[str, Any] = {
        "schema": "scaffold.dim_label_map/1",
        "entry_count": len(entries),
        "entries": entries,
    }
    json_bytes = json.dumps(data, indent=2).encode("utf-8")
    sha256_hex = hashlib.sha256(json_bytes).hexdigest()
    return json_bytes, sha256_hex


def parse_dim_label_map(json_bytes: bytes) -> dict[str, dict[str, Any]]:
    """Parse dim_label_map.json and return {dim_id → entry} dict.

    Args:
        json_bytes: Raw bytes of dim_label_map.json.

    Returns:
        Dict mapping dim_id → {"label_text": str, "unit": str}.
    """
    data = json.loads(json_bytes)
    entries = data.get("entries", [])
    return {
        e["dim_id"]: {"label_text": e.get("label_text", ""), "unit": e.get("unit", "")}
        for e in entries
        if "dim_id" in e
    }


def extract_pdf_dimension_labels(
    pdf_bytes: bytes,
    dim_label_map: dict[str, dict[str, Any]],
) -> dict[str, float]:
    """Extract PDF dimension label values matching entries in dim_label_map.

    Scans PDF text for label_text values from dim_label_map and returns
    a dict of dim_id → parsed numeric value (in mm).

    Uses word-boundary-anchored matching to reduce false positives — the
    label must appear as a standalone number (e.g. `` 5000 `` is not a
    substring of ``15000  ``).  It also checks for ``{label_text} mm``
    (label followed by `` mm``) as a strong anchor.

    Args:
        pdf_bytes: Raw PDF bytes.
        dim_label_map: {dim_id: {"label_text": str, "unit": str}} from
            :func:`parse_dim_label_map`.

    Returns:
        Dict of dim_id → float value in mm.
    """
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    all_text = ""
    for page in reader.pages:
        all_text += (page.extract_text() or "") + "\n"

    result: dict[str, float] = {}
    for dim_id, entry in dim_label_map.items():
        label = entry.get("label_text", "")
        if not label:
            continue
        # WARNING 5: Use word-boundary anchored search to avoid substring
        # false positives (e.g. "5000" matching inside "15000").
        # Pattern: match label as a standalone number, optionally followed
        # by "mm" with optional whitespace.
        raw_text = " " + all_text.replace("\n", " ") + " "
        label_stripped = label.strip()
        # Primary: match label_text followed by "mm" (strong anchor)
        pattern_mm = re.compile(
            r"(?<!\d)" + re.escape(label_stripped) + r"(?!\d)\s*mm",
            re.IGNORECASE,
        )
        # Fallback: match label_text as standalone number (word boundary)
        pattern_standalone = re.compile(
            r"(?<!\d)" + re.escape(label_stripped) + r"(?!\d)",
        )
        if pattern_mm.search(raw_text):
            try:
                result[dim_id] = float(label_stripped.replace(",", ""))
            except (ValueError, TypeError):
                pass
        elif pattern_standalone.search(raw_text):
            # Weaker match — accept but note potential false positive
            try:
                result[dim_id] = float(label_stripped.replace(",", ""))
            except (ValueError, TypeError):
                pass
    return result
