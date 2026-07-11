"""Document Semantic Expectations Map and Validators.

Contains the canonical DOCUMENT_SEMANTIC_EXPECTATIONS map and helper functions
to validate that downloaded artifacts contain discipline-specific content.
"""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pypdf
import openpyxl
import ezdxf

# Re-use STANDARD_LAYERS from format_validators to keep things consistent
from tests.helpers.format_validators import STANDARD_LAYERS

# Document semantic expectations map keyed by doc_code
DOCUMENT_SEMANTIC_EXPECTATIONS: dict[str, dict[str, Any]] = {
    "FLR-PLAN-DXF": {
        "format": "dxf",
        "required_layers": ["A-WALL", "A-ROOM"],
        "required_units": ["m"],
        "required_texts": ["floor", "room"],
    },
    "FLR-PLAN-PDF": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["floor", "bedroom", "room"],
        "required_units": ["m", "1:"],
    },
    "SLD": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["breaker", "mcb", "mccb", "panel", "load", "wire", "ground", "earth"],
        "required_units": ["VA", "kW"],
    },
    "LOAD-SCHEDULE": {
        "format": "xlsx",
        "required_headers": ["circuit", "load", "current", "wire", "breaker", "rating"],
        "required_units": ["VA", "mm²"],
    },
    "BOQ-ARCH": {
        "format": "xlsx",
        "required_headers": ["description", "quantity", "unit", "price", "total"],
        "required_units": ["THB"],
    },
    "BOQ-ELEC": {
        "format": "xlsx",
        "required_headers": ["item", "unit", "amount"],
        "required_units": ["Baht"],
    },
    "BOQ-SAN": {
        "format": "xlsx",
        "required_headers": ["item", "unit", "amount"],
        "required_units": ["Baht"],
    },
    "BOQ-CONC": {
        "format": "xlsx",
        "required_headers": ["item", "unit", "amount"],
        "required_units": ["Baht"],
    },
    "BOQ-DW": {
        "format": "xlsx",
        "required_headers": ["item", "unit", "amount"],
        "required_units": ["Baht"],
    },
    "FIXTURE-SCHEDULE": {
        "format": "xlsx",
        "required_headers": ["fixture", "type", "location"],
        "required_units": [],
    },
    "REBAR-SCHEDULE": {
        "format": "xlsx",
        "required_headers": ["bar", "size", "weight", "length"],
        "required_units": ["kg", "mm"],
    },
    "STR-CALC": {
        "format": "pdf",
        "expected_paper_size": "A4",
        "expected_orientation": "portrait",
        "required_texts": ["load", "combination", "structural", "calculation", "tbc", "2562"],
        "required_units": ["kg", "m"],
    },
    "PUMP-CALC": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["pump", "tank", "flow", "head", "capacity", "water", "lpm", "gpm", "wsfu"],
        "required_units": ["m", "L", "m\u00b3"],
    },
    "PIPE-LAYOUT": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": [
            "pipe", "soil", "vent", "drain", "sanitary", "waste", "water",
            "riser", "slope",
        ],
        "required_units": ["mm", "m"],
    },
    "C3": {
        "format": "pdf",
        "expected_paper_size": "A4",
        "expected_orientation": "portrait",
        "required_texts": [
            "load combinations", "U1", "U2", "U3", "U4", "U5", "U6",
            "dead", "live", "wind", "seismic", "ASCE", "TIS",
        ],
        "required_units": ["kN", "m"],
    },
    "AUTOLISP": {
        "format": "lsp",
        "required_texts": ["defun", "setq", "command", "entmake", "vl-cmdf", "A-WALL", "A-DOOR", "A-ROOM"],
    },
    "A6": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["section", "FFL", "foundation", "ground line"],
        "required_units": ["m", "mm"],
    },
    "A7": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["roof", "slope", "ridge", "eave", "metal"],
        "required_units": ["m", "%"],
    },
    "C4": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["footing", "F1", "grid", "bearing", "soil"],
        "required_units": ["m", "mm"],
    },
    "X3": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["site", "lot", "setback", "boundary", "north"],
        "required_units": ["m"],
    },
    "X2": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["validation", "rule", "outcome", "pass", "fail", "warning", "tis", "aci", "asce", "iec"],
        "required_units": [],
    },
    "OWNER-SUMMARY": {
        "format": "pdf",
        "expected_paper_size": "A4",
        "expected_orientation": "portrait",
        "required_texts": ["floor", "bedroom", "lot", "budget"],
        "required_units": ["m", "m\u00b2"],
    },
    "A2": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["elevation", "wall"],
        "required_units": ["m"],
    },
    "E3": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["fixture", "ceiling", "room", "light"],
        "required_units": ["m"],
    },
    "E4": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": ["outlet", "receptacle", "room", "circuit", "GFCI"],
        "required_units": ["m", "mm"],
    },
}


def validate_document_semantics(content: bytes, doc_code: str) -> None:
    """Validate that the document has the required discipline-specific content."""
    expectations = DOCUMENT_SEMANTIC_EXPECTATIONS.get(doc_code)
    if not expectations:
        # If no explicit semantic expectations, skip semantic check
        return

    fmt = expectations["format"]

    if fmt == "pdf":
        reader = pypdf.PdfReader(io.BytesIO(content))
        full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
        full_text_lower = full_text.lower()

        # Check required texts
        for text in expectations.get("required_texts", []):
            assert text.lower() in full_text_lower, (
                f"{doc_code} PDF missing required text term '{text}'"
            )

        # Check required units
        for unit in expectations.get("required_units", []):
            assert unit in full_text, (
                f"{doc_code} PDF missing required unit label '{unit}'"
            )

    elif fmt == "xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
        visible_sheets = [s for s in wb.worksheets if s.sheet_state not in ("hidden", "veryHidden")]
        assert len(visible_sheets) >= 1, f"{doc_code} XLSX has no visible sheets"

        # Check required headers and units on visible sheets
        required_headers = expectations.get("required_headers", [])
        required_units = expectations.get("required_units", [])

        for ws in visible_sheets:
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue

            # Concatenate all text in the sheet for search
            all_text_lower = ""
            for r in rows:
                all_text_lower += " ".join(str(c or "").lower() for c in r) + " "

            # Check headers
            missing_headers = [h for h in required_headers if h.lower() not in all_text_lower]
            assert not missing_headers, (
                f"Worksheet '{ws.title}' in {doc_code} missing required header terms: {missing_headers}"
            )

            # Check units
            all_text = " ".join(str(c) for r in rows for c in r if c is not None)
            missing_units = [u for u in required_units if u not in all_text]
            assert not missing_units, (
                f"Worksheet '{ws.title}' in {doc_code} missing required units: {missing_units}"
            )

    elif fmt == "dxf":
        # Handle DXF files
        # Multi-floor Mode 1 returns ZIP (PK header); unwrap and validate DXFs inside
        if content[:4] == b"PK\x03\x04":
            zf = zipfile.ZipFile(io.BytesIO(content))
            dxf_names = sorted(n for n in zf.namelist() if n.endswith(".dxf"))
            assert dxf_names, f"{doc_code} ZIP must contain at least one .dxf file"

            for dxf_name in dxf_names:
                dxf_bytes = zf.read(dxf_name)
                _validate_single_dxf(dxf_bytes, doc_code, expectations)
            zf.close()
        else:
            _validate_single_dxf(content, doc_code, expectations)

    elif fmt == "lsp":
        text = content.decode("utf-8", errors="replace")
        assert "(" in text, f"{doc_code} AutoLISP file missing opening parenthesis '('"
        assert ")" in text, f"{doc_code} AutoLISP file missing closing parenthesis ')'"

        # Check required texts
        for text_term in expectations.get("required_texts", []):
            assert text_term in text, (
                f"{doc_code} AutoLISP file missing required term '{text_term}'"
            )


def _validate_single_dxf(dxf_bytes: bytes, doc_code: str, expectations: dict[str, Any]) -> None:
    """Validate a single raw DXF file."""
    text_stream = io.StringIO(dxf_bytes.decode("utf-8", errors="replace"))
    doc = ezdxf.read(text_stream)

    msp = doc.modelspace()
    found_layers = set()
    found_text = []

    for entity in msp:
        layer = entity.dxf.layer
        found_layers.add(layer)
        assert layer in STANDARD_LAYERS, (
            f"Entity {entity.dxftype()} in {doc_code} is on unregistered layer '{layer}'"
        )
        if entity.dxftype() in ("TEXT", "MTEXT"):
            txt_val = entity.dxf.text if entity.dxftype() == "TEXT" else entity.text
            if txt_val:
                found_text.append(txt_val)

    # Check required layers
    missing_layers = [layer for layer in expectations.get("required_layers", []) if layer not in found_layers]
    assert not missing_layers, (
        f"{doc_code} DXF missing required layers: {missing_layers}"
    )

    # Check required units/texts in DXF texts
    joined_text = " ".join(found_text)
    missing_units = [u for u in expectations.get("required_units", []) if u not in joined_text]
    assert not missing_units, (
        f"{doc_code} DXF missing required unit labels: {missing_units}"
    )

    joined_text_lower = joined_text.lower()
    for text_term in expectations.get("required_texts", []):
        assert text_term.lower() in joined_text_lower, (
            f"{doc_code} DXF missing required text term '{text_term}'"
        )
