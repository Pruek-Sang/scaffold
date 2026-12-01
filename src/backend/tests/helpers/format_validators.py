"""Format-level structural validation helpers for PDF, DXF, XLSX, and ZIP exports."""

from __future__ import annotations

from io import BytesIO
import re
import zipfile

import pypdf
import openpyxl
import ezdxf
from openpyxl.formula import Tokenizer

from app.services.generators.drawing_conventions import (
    CANONICAL_LAYER_BY_NAME,
    LEGACY_LAYER_NAMES,
)

PDF_PAPERS_MM = {"A0": (841., 1189.), "A1": (594., 841.), "A2": (420., 594.),
                 "A3": (297., 420.), "A4": (210., 297.)}
PDF_PAGE_TOLERANCE_PT = 1.0

# Standard CAD layers allowed across disciplines. The generator registry is the
# single source of truth. Floor scope and controlled semantic view roles are
# the only qualifiers accepted here. Arbitrary layout/room/component suffixes
# remain rejected.
STANDARD_LAYERS = frozenset(
    {
        "0",
        "DEFPOINTS",
        "Defpoints",
        *CANONICAL_LAYER_BY_NAME,
        *LEGACY_LAYER_NAMES,
    }
)
_FLOOR_SCOPED_LAYER = re.compile(
    r"^(?P<base>[A-Z0-9-]+)-F(?P<floor>[1-9][0-9]*)"
    r"(?:-(?:RCP(?:FULLDETAIL|DETAIL(?:0[1-9]|[1-9][0-9]+))?"
    r"|PWR(?:ZONE(?:0[1-9]|[1-9][0-9]+))?|ZONE(?:0*[1-9][0-9]*)?|DTL(?:0*[1-9][0-9]*)?))?$"
)
_VIEW_SCOPED_LAYER = re.compile(
    r"^(?P<base>[A-Z0-9-]+)-(?:SITE|ROOF)$"
)


def is_registered_cad_layer(layer: object) -> bool:
    normalized = str(layer)
    if normalized in STANDARD_LAYERS:
        return True
    match = _FLOOR_SCOPED_LAYER.fullmatch(normalized)
    if match and match.group("base") in CANONICAL_LAYER_BY_NAME:
        return True
    match = _VIEW_SCOPED_LAYER.fullmatch(normalized)
    return bool(match and match.group("base") in CANONICAL_LAYER_BY_NAME)


def canonical_cad_layer(layer: object) -> str:
    """Return the registered base behind a controlled floor/view qualifier."""
    normalized = str(layer)
    for pattern in (_FLOOR_SCOPED_LAYER, _VIEW_SCOPED_LAYER):
        match = pattern.fullmatch(normalized)
        if match:
            return str(match.group("base"))
    return normalized


def validate_pdf_format(
    content: bytes,
    expected_paper_size: str = "A3",
    check_font: str | None = "Sarabun",
) -> None:
    """Assert PDF meets structural, layout, page-size, and font requirements."""
    paper = expected_paper_size.upper()
    if paper not in PDF_PAPERS_MM:
        raise ValueError(f"Unsupported PDF paper size: {expected_paper_size}")
    short, long = (length * 72 / 25.4 for length in PDF_PAPERS_MM[paper])
    assert content.startswith(b"%PDF-"), "File is not a valid PDF document"
    
    reader = pypdf.PdfReader(BytesIO(content))
    assert len(reader.pages) >= 1, "PDF has no pages"

    for idx, page in enumerate(reader.pages):
        mediabox = page.mediabox
        width = float(mediabox.width)
        height = float(mediabox.height)
        observed = sorted((width, height))
        assert all(abs(actual - expected) <= PDF_PAGE_TOLERANCE_PT
                   for actual, expected in zip(observed, (short, long), strict=True)), (
            f"Page {idx + 1} size {width}x{height} pt does not match {paper} paper dimensions"
        )

        # 2. Font Embedding Check
        if check_font:
            page_text = page.extract_text()
            # Only check fonts if there is actual text content on the page
            if page_text and any(c.isalnum() for c in page_text):
                # Inspect font dictionary under /Resources -> /Font
                resources = page.get("/Resources", {})
                if isinstance(resources, dict):
                    fonts_dict = resources.get("/Font", {})
                    if fonts_dict:
                        font_names = []
                        for font_ref in fonts_dict.values():
                            font_obj = font_ref.get_object()
                            if font_obj and isinstance(font_obj, dict):
                                base_font = font_obj.get("/BaseFont", "")
                                font_names.append(str(base_font))

                        # Ensure the target font (e.g. Sarabun) is loaded if there are fonts
                        has_target_font = any(check_font.lower() in name.lower() for name in font_names)
                        # ReportLab font registration prefixes subset names with a tag like ABCDEF+Sarabun
                        if font_names:
                            assert has_target_font, (
                                f"Page {idx + 1} does not embed required font '{check_font}'. "
                                f"Fonts found: {font_names}. "
                                f"Helvetica fallback is NOT acceptable for Thai content — install Sarabun TTF."
                            )


def validate_xlsx_format(content: bytes) -> None:
    """Assert XLSX workbook format, styled headers, hidden metadata, and formulas."""
    wb = openpyxl.load_workbook(BytesIO(content))
    
    # 1. Hidden Metadata Sheet Check
    metadata_name = "_metadata" if "_metadata" in wb.sheetnames else "metadata"
    assert metadata_name in wb.sheetnames, "Excel workbook is missing required hidden metadata sheet"
    meta_sheet = wb[metadata_name]
    assert meta_sheet.sheet_state in ("hidden", "veryHidden"), (
        f"The '{metadata_name}' sheet must be hidden, got state: {meta_sheet.sheet_state}"
    )

    # Verify metadata keys are present
    meta_keys = [meta_sheet.cell(row=r, column=1).value for r in range(1, 15)]
    assert any(k in meta_keys for k in ("project_id", "design_run_id", "spec_id")), (
        "Excel metadata sheet does not contain expected lineage keys"
    )

    presentation_sheets: set[str] = set()
    if "LOAD-SCHEDULE" in wb.sheetnames and any(
        row[0] == "panel_presentation" for row in meta_sheet.iter_rows(max_col=2, values_only=True)
    ):
        from app.services.generators.panel_workbook_registry import read_panel_registry
        from tests.helpers.document_semantic_expectations import validate_panel_presentation_structure

        # The registered sheets are source-driven print views. Validate their
        # circuit inventory and paper contracts directly. Numeric formulas on
        # supporting sheets remain subject to the format and electrical oracles.
        validate_panel_presentation_structure(wb)
        presentation_sheets = {page["sheet_name"] for page in read_panel_registry(wb)["pages"]}

    # 2. Formatting & Styles in Visible Sheets
    visible_sheets = [s for s in wb.worksheets if s.sheet_state not in ("hidden", "veryHidden")]
    assert len(visible_sheets) >= 1, "Excel workbook has no visible data sheets"

    for sheet in visible_sheets:
        # Check header row (row 1)
        for col in range(1, min(sheet.max_column + 1, 10)):
            cell = sheet.cell(row=1, column=col)
            if cell.value:
                # Assert header cells are bold
                assert cell.font and cell.font.bold, (
                    f"Header cell {cell.coordinate} in sheet '{sheet.title}' must be formatted as BOLD"
                )
                # Assert header cells have fill pattern
                assert cell.fill and cell.fill.fill_type not in (None, "none"), (
                    f"Header cell {cell.coordinate} in sheet '{sheet.title}' must have a background fill"
                )

        # 3. Check for Excel formulas (e.g. cells starting with '=')
        has_formula = False
        for row in range(1, sheet.max_row + 1):
            for col in range(1, sheet.max_column + 1):
                val = sheet.cell(row=row, column=col).value
                if isinstance(val, str) and val.startswith("="):
                    has_formula = True
                    # Parse Excel syntax rather than rejecting valid cross-sheet
                    # references such as ='PER-ROOM-LOAD'!G7.
                    try:
                        tokens = Tokenizer(val).items
                    except Exception as exc:  # pragma: no cover - defensive parser boundary
                        raise AssertionError(
                            f"Cell {sheet.cell(row=row, column=col).coordinate} has invalid formula syntax: {val}"
                        ) from exc
                    assert tokens, (
                        f"Cell {sheet.cell(row=row, column=col).coordinate} has empty formula tokens: {val}"
                    )
        
        # Verify that summary sheets (like BOQ or Load Schedule) actually contain calculations
        title = sheet.title.lower()
        if ("boq" in title or "schedule" in title) and sheet.title not in presentation_sheets:
            assert has_formula, f"Calculated sheet '{sheet.title}' does not contain any formulas"


def validate_dxf_format(content: bytes) -> None:
    """Assert DXF CAD drawing properties, header variables, and layer safety."""
    # DXF is a text-based format; ezdxf.read() expects text, not raw bytes
    import io
    text_stream = io.StringIO(content.decode("utf-8", errors="replace"))
    doc = ezdxf.read(text_stream)
    
    # 1. Header units check: $INSUNITS must be 4 (millimeters)
    insunits = doc.header.get("$INSUNITS")
    assert insunits == 4, f"DXF $INSUNITS header variable must be 4 (millimeters), got {insunits}"

    # 2. AutoCAD Version check: R2010 (AC1024) or later
    dxf_ver = doc.dxfversion
    assert dxf_ver >= "AC1024", f"DXF version must be R2010 (AC1024) or later, got {dxf_ver}"

    # 3. Layer Safety check: no unknown/unregistered layers
    msp = doc.modelspace()
    for entity in msp:
        layer = entity.dxf.layer
        assert is_registered_cad_layer(layer), (
            f"Entity {entity.dxftype()} is on unregistered layer '{layer}'. "
            "Allowed layers are canonical layers with an optional F<n> "
            "floor scope only."
        )

    # 4. Dimension checks
    dimensions = [e for e in msp if e.dxftype() == "DIMENSION"]
    for dim in dimensions:
        # Assert dimensions are valid entities
        assert dim.is_alive, "Found dead DIMENSION entity"


def validate_zip_package(content: bytes, required_files: list[str], forbidden_files: list[str] | None = None) -> None:
    """Assert ZIP archive integrity, file presence, and audience isolation policy."""
    with zipfile.ZipFile(BytesIO(content)) as zf:
        # Check integrity
        bad_file = zf.testzip()
        assert bad_file is None, f"ZIP file integrity check failed at file: {bad_file}"

        namelist = zf.namelist()
        
        # Check required files
        for req in required_files:
            assert req in namelist, f"ZIP archive is missing required file: {req}"

        # Check forbidden files (isolation enforcement)
        if forbidden_files:
            for forb in forbidden_files:
                assert forb not in namelist, f"ZIP archive contains forbidden file (isolation breach): {forb}"
