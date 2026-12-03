"""Document Semantic Expectations Map and Validators.

Contains the canonical DOCUMENT_SEMANTIC_EXPECTATIONS map and helper functions
to validate that downloaded artifacts contain discipline-specific content.
"""

from __future__ import annotations

import io
import json
import math
import re
import zipfile
from typing import Any

import pypdf
import openpyxl
import ezdxf
from app.services.generators.panel_workbook_registry import read_panel_registry

# Re-use the registry-backed predicate from format_validators to keep things
# consistent with the format gate, including the only allowed floor qualifier.
from tests.helpers.format_validators import (
    canonical_cad_layer,
    is_registered_cad_layer,
)


CAD_DISCIPLINE_EXPECTATIONS = {
    "A-ARCH.dxf": {
        "required_layers": ["A-WALL", "A-ROOM"],
        "required_texts": ["NOT FOR CONSTRUCTION"],
    },
    "E-ELECTRICAL.dxf": {
        "required_layers": ["E-PANEL", "E-CIRC"],
        "required_texts": ["NOT FOR CONSTRUCTION"],
    },
    "P-SANITARY.dxf": {
        "required_layers": ["P-ANNO", "P-FIXT"],
        "required_texts": ["NOT FOR CONSTRUCTION"],
    },
    "S-STRUCTURAL-PRELIM.dxf": {
        "required_layers": ["S-ANNO"],
        "required_texts": ["NOT FOR CONSTRUCTION"],
    },
}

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
        "required_sheet_header_rows": {
            "LOAD-SCHEDULE": {
                "presentation": True,
            },
            "PER-ROOM-LOAD": {
                "row": 3,
                "alternatives": [[
                    "Circuit ID", "Floor", "Rooms", "Description", "Connected VA",
                    "Demand Factor", "Demand VA", "Phase", "Current A",
                    "Breaker Rating A", "Wire Size (mm²)", "Conduit Size (mm)",
                    "A Demand VA", "B Demand VA", "C Demand VA",
                    "Load Classification",
                ], [
                    "Circuit ID", "Floor", "Rooms", "Description", "Connected VA",
                    "Demand Factor", "Demand VA", "Phase", "Current A",
                    "Breaker Rating A", "Wire Size (mm²)", "Conduit Size (mm)",
                    "L1 Demand VA", "Load Classification",
                ]],
            },
            "DEMAND-CALC": {
                "row": 3,
                "alternatives": [[
                    "Load Classification", "Connected VA", "Demand Factor", "Demand VA",
                    "Source",
                ]],
            },
            "VD-DETAIL": {
                "row": 3,
                "alternatives": [[
                    "Circuit ID", "Description", "Route Length m", "Current A",
                    "Power Factor", "Wire mm2", "Base Ampacity A",
                    "Derating Factor", "Effective Ampacity A", "Ampacity Status",
                    "Conductor Temp C", "Reactance ohm/km", "VD %", "Limit %",
                    "Status", "Formula Profile",
                ]],
            },
            "COMPLIANCE": {
                "row": 3,
                "alternatives": [["Rule", "Result", "Measured", "Limit / Basis", "Evidence"]],
            },
        },
        "required_sheet_units": {
            "LOAD-SCHEDULE": ["VA"],
            "PER-ROOM-LOAD": ["VA", "mm\u00b2", "mm"],
            "DEMAND-CALC": ["VA"],
            "VD-DETAIL": ["m", "A", "mm2", "ohm/km", "%"],
            "COMPLIANCE": [],
        },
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
        "expected_paper_size": "A4",
        "expected_orientation": "portrait",
        "required_texts": ["pump", "tank", "flow", "head", "required storage", "water", "lpm", "gpm", "wsfu"],
        "required_units": ["m", "L", "m\u00b3"],
    },
    "PIPE-LAYOUT": {
        "format": "pdf",
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_texts": [
            "pipe", "soil", "vent", "drain", "sanitary", "waste", "water",
            "riser", "route schedule",
        ],
        "required_units": ["mm", "m"],
    },
    "C3": {
        "format": "pdf",
        "expected_paper_size": "A4",
        "expected_orientation": "portrait",
        "required_texts": [
            "load combinations", "U1", "U2", "U3", "U4", "U5", "U6",
            "dead", "live", "wind", "seismic", "กฎกระทรวง พ.ศ. 2566",
        ],
        "required_units": ["kN", "m"],
    },
    "AUTOLISP": {
        "format": "lsp",
        "required_texts": [
            "defun", "setq", "command", "entmake", "vl-cmdf",
            "A-WALL", "A-DOOR", "A-ROOM", "A-DIMS",
            "Canonical drawing: FLR-PLAN-DXF", "Design Run ID:",
            "Geometry Sources:", "Units: millimeters",
            "SCAFFOLD-DRAW", "SCAFFOLD-LABEL", "SCAFFOLD-DIM",
        ],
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
        "required_texts": ["roof", "slope", "eave"],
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
        "expected_paper_size": "A4",
        "expected_orientation": "portrait",
        "required_texts": ["validation", "rule", "outcome", "pass", "fail", "warning", "tis", "aci", "iec", "กฎกระทรวง พ.ศ. 2566"],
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

        if doc_code == "A7" and "PLAN AREA" in full_text:
            slopes = re.findall(r"\bSLOPE\s+(\d+(?:\.\d+)?)\s+DEG\s*\((\d+(?:\.\d+)?)%\)", full_text)
            assert slopes, "A7 canonical roof lacks a numeric slope and gradient"
            for angle, percent in slopes:
                assert math.isclose(float(percent), 100 * math.tan(math.radians(float(angle))), abs_tol=0.051)
            assert re.search(r"\b(?:RIDGE|HIGH) EL\s+[+-]?\d+\.\d+\s*m\b", full_text), (
                "A7 canonical roof lacks its crest or high-level elevation"
            )
            assert re.search(r"\bMATERIAL\s+[A-Z]", full_text), "A7 canonical roof lacks identified material"
        elif doc_code == "A7":
            assert re.search(r"\bSlope\s+\d+\s*°\s*\(\d+%\)", full_text, re.IGNORECASE), (
                "A7 roof lacks a numeric slope and gradient"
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

        required_sheet_header_rows = expectations.get("required_sheet_header_rows")
        required_sheet_units = expectations.get("required_sheet_units", {})
        if required_sheet_header_rows:
            missing_sheets = sorted(
                set(required_sheet_header_rows) - {ws.title for ws in visible_sheets}
            )
            assert not missing_sheets, (
                f"{doc_code} XLSX missing required visible sheets: {missing_sheets}"
            )

        for ws in visible_sheets:
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue

            # Concatenate all text in the sheet for search
            all_text_lower = ""
            for r in rows:
                all_text_lower += " ".join(str(c or "").lower() for c in r) + " "

            if required_sheet_header_rows and ws.title in required_sheet_header_rows:
                header_contract = required_sheet_header_rows[ws.title]
                if header_contract.get("presentation"):
                    validate_panel_presentation_structure(wb)
                    continue
                header_row = int(header_contract["row"])
                actual_headers = [
                    " ".join(str(value or "").split()).casefold()
                    for value in next(
                        ws.iter_rows(
                            min_row=header_row,
                            max_row=header_row,
                            values_only=True,
                        )
                    )
                ]
                alternatives = [
                    [" ".join(str(value).split()).casefold() for value in alternative]
                    for alternative in header_contract["alternatives"]
                ]
                assert any(
                    actual_headers[: len(expected_headers)] == expected_headers
                    for expected_headers in alternatives
                ), (
                    f"Worksheet '{ws.title}' in {doc_code} has invalid header row "
                    f"{header_row}: {actual_headers}"
                )
            else:
                required_headers = expectations.get("required_headers", [])
                missing_headers = [h for h in required_headers if h.lower() not in all_text_lower]
                assert not missing_headers, (
                    f"Worksheet '{ws.title}' in {doc_code} missing required header terms: "
                    f"{missing_headers}"
                )

            required_units = (
                required_sheet_units.get(ws.title, [])
                if required_sheet_header_rows
                else expectations.get("required_units", [])
            )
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
                file_expectations = CAD_DISCIPLINE_EXPECTATIONS.get(
                    dxf_name, expectations
                )
                _validate_single_dxf(dxf_bytes, doc_code, file_expectations)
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


def panel_workbook_cells(workbook: Any, field: str, circuit_id: str = "") -> list[Any]:
    """Actual cell values located by semantic IDs, not fixed legacy coordinates."""
    registry = read_panel_registry(workbook)
    return [workbook[page["sheet_name"]][record["address"]].value
            for page in registry["pages"] for record in page["cells"]
            if record["field"] == field and record["circuit_id"] == circuit_id]


def validate_panel_presentation_structure(workbook: Any) -> None:
    metadata = {row[0]: row[1] for row in workbook["metadata"].iter_rows(max_col=2, values_only=True) if row[0]}
    assert metadata.get("panel_presentation"), "LOAD-SCHEDULE panel presentation registry missing"
    registry = read_panel_registry(workbook)
    assert registry["source_model_hash"] == metadata["panel_schedule_model_hash"], "Panel model hash differs"
    expected_ids = json.loads(metadata["circuit_ids"])
    source_layout = json.loads(metadata.get("panel_layout", "{}"))
    logical_register = int(metadata["phase_count"]) == 3 and set(source_layout.get("circuit_slots", {})) != set(expected_ids)
    assert expected_ids and len(set(expected_ids)) == len(expected_ids), "Panel must contain unique actual circuits"
    assert registry["pages"] and registry["pages"][0]["sheet_name"] == "LOAD-SCHEDULE" and registry["pages"][0]["kind"] == "main", "Panel main page missing"
    actual_ids = []
    for page in registry["pages"]:
        assert page["sheet_name"] in workbook.sheetnames, "Panel detail page missing"
        sheet = workbook[page["sheet_name"]]
        assert sheet.sheet_state == "visible", "Panel detail page hidden"
        assert str(sheet.page_setup.paperSize) == str(sheet.PAPERSIZE_A3), "Panel sheet must be A3"
        assert sheet.page_setup.scale == 100 and not sheet.sheet_properties.pageSetUpPr.fitToPage, "Panel print must not shrink"
        headers = [" ".join(str(sheet[record["address"]].value or "").split()) for record in page["cells"]
                   if record["field"] == "column_header"]
        if page["kind"] == "main":
            expected = (["CKT", "DESCRIPTION", "POLES", "AT A", "TYPE", "IC kA", "CONDUCTORS + PE", "TYPE", "SIZE", "TYPE", "VA"]
                        if int(metadata["phase_count"]) == 1 else
                        ["CKT", "DESCRIPTION", "POLES", "AT A", "TYPE", "IC kA", "CONDUCTORS + PE", "WAYS", "A VA", "B VA", "C VA"]
                        if logical_register else
                        ["DESCRIPTION", "BKR A", "P", "SLOT", "ODD", "EVEN", "ODD", "EVEN", "ODD", "EVEN", "SLOT", "P", "BKR A", "DESCRIPTION"])
            assert headers == expected, "Panel invalid header row"
        for record in page["cells"]:
            if record["field"] == "protective_detail":
                text = " ".join(str(sheet[record["address"]].value or "").split())
                assert text.startswith(record["circuit_id"] + " - "), "Panel detail identity differs"
                assert "mm²" in text and "conduit" in text, "Panel missing required units or cable detail"
                actual_ids.append(record["circuit_id"])
    assert sorted(actual_ids) == sorted(expected_ids), "Panel actual detail circuit inventory differs"
    if int(metadata["phase_count"]) == 1 or logical_register:
        main_ids = [record["circuit_id"] for page in registry["pages"] if page["kind"] == "main"
                    for record in page["cells"] if record["field"] == "main_circuit_id"
                    and workbook[page["sheet_name"]][record["address"]].value == record["circuit_id"]]
        assert sorted(main_ids) == sorted(expected_ids), "Panel main circuit inventory missing despite details/totals"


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
        assert is_registered_cad_layer(layer), (
            f"Entity {entity.dxftype()} in {doc_code} is on unregistered layer '{layer}'"
        )
        found_layers.add(canonical_cad_layer(layer))
        if entity.dxftype() in ("TEXT", "MTEXT"):
            txt_val = (
                entity.dxf.text
                if entity.dxftype() == "TEXT"
                else getattr(entity, "text", "")
            )
            if txt_val:
                found_text.append(txt_val)

    # Printed safety notes may live in Paper Space, but required geometry must
    # still be backed by Model Space entities, not empty layer table entries.
    for layout in doc.layouts:
        if layout.name == "Model":
            continue
        for entity in layout:
            if entity.dxftype() in ("TEXT", "MTEXT"):
                found_text.append(entity.dxf.text if entity.dxftype() == "TEXT" else entity.text)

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
