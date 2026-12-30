"""Open the issued workbooks in a real spreadsheet program, recalculate them and fill a price in.

1. Every formula of every workbook must give the value that the file already shows.
2. A price typed into a copy of BOQ-ELEC must reach the totals to the satang, for material, labour or both.
3. Clearing it must show "รอราคา" on the line and take exactly its amount out of the totals. A missing price is
   never zero. The issued line may be open or may already hold the comparable rate of a complete estimate.

The typed prices are test data. The issued files are only read.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import openpyxl

PENDING = "รอราคา"
LINES, SUMMARY = "แบบ ปร.4", "แบบ ปร.5"
CASES = {"material": (100, None), "labour": (None, 10), "both": (100, 10)}


def recalculate(sources: list[Path], target: Path) -> str:
    """Convert copies that hold no stored results, so each number comes from the spreadsheet program."""
    target.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="boq-profile-") as profile:
        command = ["soffice", "--headless", f"-env:UserInstallation={Path(profile).as_uri()}"]
        subprocess.run([*command, "--convert-to", "xlsx", "--outdir", str(target), *map(str, sources)],
                       check=True, capture_output=True, text=True, timeout=600)
        version = subprocess.run([*command, "--version"], check=True, capture_output=True, text=True, timeout=60)
    missing = [path.name for path in sources if not (target / path.name).is_file()]
    if missing:
        raise SystemExit(f"No recalculated copy of {missing}")
    return version.stdout.strip()


def same(shown, value) -> bool:
    if isinstance(shown, (int, float)) and isinstance(value, (int, float)):
        return abs(shown - value) <= max(0.005, abs(shown) * 1e-9)
    return (shown or None) == (value or None)


def differences(issued: Path, recalculated: Path) -> tuple[int, list[str]]:
    formulas = openpyxl.load_workbook(issued)
    shown = openpyxl.load_workbook(issued, data_only=True)
    values = openpyxl.load_workbook(recalculated, data_only=True)
    count, problems = 0, []
    for sheet in formulas:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type != "f":
                    continue
                count += 1
                before = shown[sheet.title][cell.coordinate].value
                after = values[sheet.title][cell.coordinate].value
                if before is None or not same(before, after):
                    problems.append(f"{issued.name} {sheet.title}!{cell.coordinate}: shows {before!r}, gives {after!r}")
    return count, problems


def editable_breaker(path: Path) -> dict[str, str]:
    """Find a breaker without a project price by its text and follow the references. Row numbers change with the house."""
    book = openpyxl.load_workbook(path)
    lines, summary = book[LINES], book[SUMMARY]
    rows = [row for row in range(1, lines.max_row + 1)
            if "RCBO" in str(lines.cell(row, 2).value) and "ISNUMBER" in str(lines.cell(row, 6).value)
            and ((lines.cell(row, 5).value is None and lines.cell(row, 7).value is None)
                 or isinstance(lines.cell(row, 11).value, (int, float)))]
    if not rows:
        raise SystemExit(f"{path.name}: no open or estimated breaker to fill in")
    row = next((row for row in rows if "C-05" in lines.cell(row, 2).value), rows[0])
    total = next(row_ for row_ in range(row, lines.max_row + 1) if str(lines.cell(row_, 2).value).startswith("รวม "))
    found = {"row": str(row), "name": lines.cell(row, 2).value, "quantity": lines.cell(row, 3).value, "group": f"I{total}"}
    for cells in summary.iter_rows():
        for cell in cells:
            if cell.value == f"='{LINES}'!I{total}":
                found["link"] = cell.coordinate
    labels = {str(summary.cell(r, 2).value): r for r in range(1, summary.max_row + 1)}
    for key, text in {"factor": "ตัวคูณค่าก่อสร้าง", "vat": "อัตราภาษีมูลค่าเพิ่ม",
                      "grand": "รวมเฉพาะรายการที่มีราคา", "change": "ส่วนต่างจากยอดออกเอกสาร"}.items():
        found[key] = f"E{next(r for label, r in labels.items() if label.startswith(text))}"
    # Without VAT-inclusive rows the summary has no such line.
    found["direct"] = f"E{next(r for label, r in labels.items() if label.startswith('รวมค่างานต้นทุน'))}"
    if row := next((r for label, r in labels.items() if label.startswith("ยอดที่รวมภาษีแล้ว")), None):
        found["included"] = f"E{row}"
    return found


def read(path: Path, at: dict[str, str]) -> dict[str, object]:
    book = openpyxl.load_workbook(path, data_only=True)
    lines, summary = book[LINES], book[SUMMARY]
    return {"line": lines[f"I{at['row']}"].value, "group": lines[at["group"]].value, "link": summary[at["link"]].value,
            "grand": summary[at["grand"]].value, "change": summary[at["change"]].value,
            "direct": summary[at["direct"]].value,
            "included": summary[at["included"]].value if "included" in at else 0}


def fill(source: Path, target: Path, at: dict[str, str], prices: tuple[int | None, int | None]) -> Path:
    book = openpyxl.load_workbook(source)
    book[LINES][f"E{at['row']}"].value, book[LINES][f"G{at['row']}"].value = prices
    target.parent.mkdir(parents=True, exist_ok=True)
    book.save(target)
    return target


def satang(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), ROUND_HALF_UP)


def main(folder: Path, out: Path) -> None:
    issued = sorted(folder.glob("*.xlsx"))
    electrical = folder / "BOQ-ELEC.xlsx"
    if electrical not in issued:
        raise SystemExit(f"{folder} has no BOQ-ELEC.xlsx")
    hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in issued}
    at = editable_breaker(electrical)
    copies = out / "copies"
    copies.mkdir(parents=True)
    sources = []
    for path in issued:
        openpyxl.load_workbook(path).save(copies / path.name)
        sources.append(copies / path.name)
    sources += [fill(electrical, copies / f"BOQ-ELEC-{name}.xlsx", at, prices) for name, prices in CASES.items()]
    version = recalculate(sources, out / "recalculated")

    problems, formulas = [], {}
    for path in issued:
        formulas[path.name], found = differences(path, out / "recalculated" / path.name)
        problems += found

    setup = openpyxl.load_workbook(electrical, data_only=True)[SUMMARY]
    factor, vat = Decimal(str(setup[at["factor"]].value)), Decimal(str(setup[at["vat"]].value))
    before = read(electrical, at)
    results = {"issued": before}
    issued_line = Decimal(0) if before["line"] == PENDING else Decimal(str(before["line"]))
    if before["group"] != before["link"] or before["line"] != PENDING and issued_line <= 0:
        problems.append(f"The breaker group reads {before}")

    def expected(line: Decimal | None) -> dict[str, object]:
        """Every total after the breaker line changes. Nothing but that line may move."""
        step = (line or Decimal(0)) - issued_line
        direct = Decimal(str(before["direct"])) + step
        after = satang(direct * factor)
        grand = satang(after + satang((after - satang(Decimal(str(before["included"])) * factor)) * vat))
        known = before["group"] != PENDING
        group = Decimal(str(before["group"])) + step if known else line
        shown = PENDING if group is None else float(group)
        return {"line": PENDING if line is None else float(line), "group": shown, "link": shown,
                "grand": float(grand), "change": float(grand - Decimal(str(before["grand"]))),
                "direct": float(direct), "included": before["included"]}

    for name, prices in CASES.items():
        got = results[name] = read(out / "recalculated" / f"BOQ-ELEC-{name}.xlsx", at)
        cost = satang(sum(satang(Decimal(price) * Decimal(str(at["quantity"]))) for price in prices if price is not None))
        problems += [f"{name} {key}: expected {value}, got {got[key]!r}" for key, value in expected(cost).items()
                     if not same(value, got[key])]

    # Clear the copy that the spreadsheet program saved, as a person would after typing a trial price.
    cleared = fill(out / "recalculated/BOQ-ELEC-both.xlsx", copies / "BOQ-ELEC-cleared.xlsx", at, (None, None))
    recalculate([cleared], out / "cleared")
    results["cleared"] = read(out / "cleared" / cleared.name, at)
    problems += [f"cleared {key}: expected {value!r}, got {results['cleared'][key]!r}" for key, value in expected(None).items()
                 if not same(value, results["cleared"][key])]
    problems += [f"{path.name} was changed by the test" for path in issued
                 if hashlib.sha256(path.read_bytes()).hexdigest() != hashes[path.name]]

    report = {"program": re.sub(r"\s+", " ", version), "sha256": hashes, "formulas": formulas, "breaker": at,
              "results": results, "problems": problems, "status": "PRELIMINARY / NOT FOR CONSTRUCTION"}
    (out / "boq-recalc.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("program", "formulas", "breaker", "results")}, ensure_ascii=False))
    if problems:
        raise SystemExit("\n".join(problems[:40]))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
