"""Find every page or sheet of an issued file that does not say it is not for construction."""

import io
from zipfile import ZipFile

NOTICE = "NOT FOR CONSTRUCTION"


def places_without_notice(content: bytes) -> list[str]:
    if content.startswith(b"%PDF"):
        import pymupdf

        with pymupdf.open(stream=content, filetype="pdf") as document:
            assert len(document)
            return [f"page {number}" for number, page in enumerate(document, 1)
                    if NOTICE not in " ".join(page.get_text().split())]
    if content.startswith(b"ISO-10303-21"):
        return [] if NOTICE.encode() in content.split(b"ENDSEC;", 1)[0] else ["header"]
    assert content.startswith(b"PK"), content[:20]
    with ZipFile(io.BytesIO(content)) as package:
        names = package.namelist()
        if "xl/workbook.xml" not in names:
            drawings = [name for name in names if name.lower().endswith(".dxf")]
            assert drawings, names
            return [name for name in drawings if NOTICE.encode() not in package.read(name)]
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(content))
    # The footer is what a printed or exported page of the sheet shows.
    return [sheet.title for sheet in book.worksheets if NOTICE not in str(sheet.oddFooter.center.text)
            or sheet.HeaderFooter.differentFirst or sheet.HeaderFooter.differentOddEven]
