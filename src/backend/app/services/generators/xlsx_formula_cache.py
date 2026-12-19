"""Write deterministic cached formula values into OpenXML workbook parts."""

import io
import posixpath
import zipfile
from collections.abc import Mapping
from xml.etree import ElementTree

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def cache_formula_results(workbook: bytes, sheets: Mapping[str, Mapping[str, float | str]]) -> bytes:
    """Keep live formulas and cache the values needed by viewers without a calculator."""
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(workbook)) as archive:
        book = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
        parts = {
            sheet.attrib["name"]: targets[sheet.attrib[f"{_REL}id"]]
            for sheet in book.findall(f".//{_MAIN}sheet")
        }
        updated = {}
        for name, values in sheets.items():
            target = parts[name]
            path = target[1:] if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
            root = ElementTree.fromstring(archive.read(path))
            formulas = {
                cell.attrib["r"]: cell for cell in root.iter(f"{_MAIN}c")
                if cell.find(f"{_MAIN}f") is not None
            }
            if formulas.keys() != values.keys():
                raise ValueError(f"{name}: cached values must cover exactly the formula cells")
            for ref, value in values.items():
                cell = formulas[ref]
                cached = cell.find(f"{_MAIN}v")
                if cached is None:
                    cached = ElementTree.SubElement(cell, f"{_MAIN}v")
                if isinstance(value, str):
                    cell.set("t", "str")
                    cached.text = value
                else:
                    cached.text = format(value, ".15g")
            updated[path] = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
        with zipfile.ZipFile(output, "w") as rebuilt:
            for info in archive.infolist():
                body = updated[info.filename] if info.filename in updated else archive.read(info.filename)
                rebuilt.writestr(info, body)
    return output.getvalue()
