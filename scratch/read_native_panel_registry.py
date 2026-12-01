"""Read full workbook registry and reject empty native panel coverage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/backend"))
from app.services.generators.panel_workbook_registry import read_panel_registry


def load_native_panel_registry(path: Path) -> dict:
    book = load_workbook(path, read_only=True)
    try:
        registry = read_panel_registry(book)
        pages = registry.get("pages")
        if (not isinstance(pages, list) or not pages
                or not isinstance(registry.get("adapter_profile"), str)
                or not registry["adapter_profile"]):
            raise ValueError("XLSX_NATIVE_COVERAGE: complete panel registry/pages/profile required")
        names = []
        identities = []
        for page in pages:
            if not isinstance(page, dict):
                raise ValueError("XLSX_NATIVE_COVERAGE: invalid panel page")
            name, identity = page.get("sheet_name"), page.get("sheet_id")
            if (not isinstance(name, str) or name not in book.sheetnames
                    or book[name].sheet_state != "visible"
                    or not isinstance(identity, str) or not identity.startswith("E-602")
                    or page.get("kind") not in {"main", "detail"}
                    or not isinstance(page.get("cells"), list) or not page["cells"]):
                raise ValueError("XLSX_NATIVE_COVERAGE: visible panel page/cells missing")
            for cell in page["cells"]:
                if not isinstance(cell, dict) or any(not isinstance(cell.get(key), str)
                                                    or not cell[key] for key in ("address", "field")):
                    raise ValueError("XLSX_NATIVE_COVERAGE: cell address/field missing")
                book[name][cell["address"]]
            names.append(name)
            identities.append(identity)
        actual = {name for name in book.sheetnames if name == "LOAD-SCHEDULE" or name.startswith("E-602")}
        if (len(set(names)) != len(names) or len(set(identities)) != len(identities)
                or "E-602" not in identities or set(names) != actual):
            raise ValueError("XLSX_NATIVE_COVERAGE: declared/actual panel sheet inventory differs")
        return registry
    finally:
        book.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(load_native_panel_registry(args.workbook)))


if __name__ == "__main__":
    main()
