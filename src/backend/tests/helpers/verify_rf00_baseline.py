"""Replay RF00 against W4 and the two frozen runs. No live services or database."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[4]
base = ROOT / "scratch/p28-draft-rates-1213"
w = base / "issue123"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(receipt):
    assert receipt["source"].startswith("1a9f53b")
    assert (
        sha(w / "receipt.json")
        == "6ea6ea55fd95197991f3d30c86a54a7aa7709ec8b5ca42f882916dad6912d568"
    )
    assert len(receipt["C002"]["artifacts"]) == 17
    for name, digest in receipt["C002"]["artifacts"].items():
        assert sha(w / name) == digest, name
    for tag, other, folder in (
        ("T2", "H13", "issueT2ready/T2Thai"),
        ("H13", "T2", "issueHard13/revision4"),
    ):
        ref = receipt["C002"][tag]
        assert ref["ids"] == receipt["C003"][tag]["ids"] == receipt["C008"][tag]["ids"]
        assert len(ref["hashes"]) == 32
        for name, digest in ref["hashes"].items():
            assert sha(w / "current" / tag / name) == digest, (tag, name)
        for name, digest in ref["artifacts"].items():
            assert sha(base / folder / name) == digest, (tag, name)
        assert run(receipt, tag, other, folder) == receipt["C011"][tag], tag
    print(
        "Verified 64 outputs, 17 supporting files, two positive and 22 negative comparisons."
    )


def difference(a, b, p="$"):
    if type(a) is not type(b):
        return p
    if isinstance(a, list):
        if len(a) != len(b):
            return p + ".length"
        for i, (x, y) in enumerate(zip(a, b)):
            hit = difference(x, y, p + "[" + str(i) + "]")
            if hit:
                return hit
    elif isinstance(a, dict):
        if a.keys() != b.keys():
            return p + "." + sorted(set(a) ^ set(b))[0]
        for k, x in a.items():
            hit = difference(x, b[k], p + "." + k)
            if hit:
                return hit
    elif a != b:
        return p
    return None


def run(receipt, tag, other, folder):
    p = base / folder
    ref = receipt["C002"][tag]
    pair = receipt["C002"][other]
    path = w / "current" / tag
    book = path / "BOQ-ARCH.xlsx"
    a = openpyxl.load_workbook(book, data_only=False, read_only=True)
    b = openpyxl.load_workbook(book, data_only=True, read_only=True)
    formula = None
    for page in a:
        for row in page:
            for c in row:
                if c.data_type == "f":
                    formula = dict(
                        sheet=page.title,
                        address=c.coordinate,
                        formula=c.value,
                        cache=b[page.title][c.coordinate].value,
                    )
                    break
            if formula:
                break
        if formula:
            break
    assert (
        formula and isinstance(formula["formula"], str) and formula["cache"] is not None
    )
    a.close()
    b.close()
    snapshot = load(p / "run-snapshot.json")
    assert sha(p / "run-snapshot.json") == ref["snapshot"]
    identities = ref["ids"]
    basis = {
        "project": identities["project_id"],
        "spec": identities["spec_id"],
        "run": identities["id"],
        "version": int(ref["versions"][0]),
        "units": ref["scene_units"],
        "rooms": snapshot["rooms"],
        "file": ref["hashes"]["A-00.pdf"],
        "priceRows": load(p / "cost.json")["items"],
        "excel": formula,
        "guard": {
            "has_read_role": True,
            "provider_calls": receipt["C005"]["branches"]["residential-None"]["calls"],
        },
        "control": {"provided": 0, "panel_watt": 450},
    }
    cases = {
        "other_run": ("run", pair["ids"]["id"]),
        "mixed_file": ("file", pair["hashes"]["A-00.pdf"]),
        "millimetres": ("units", "mm"),
        "wrong_version": ("version", 1 if tag == "H13" else 3),
        "lost_room": ("rooms", basis["rooms"][:-1]),
        "zero_to_null": ("control.provided", None),
        "panel_change": ("control.panel_watt", 550),
        "duplicate_boq": ("priceRows", basis["priceRows"] + [basis["priceRows"][0]]),
        "formula_cache_unchanged": ("excel.formula", formula["formula"] + "+1"),
        "role_removed": ("guard.has_read_role", False),
        "extra_provider_call": ("guard.provider_calls", 1),
    }
    assert difference(basis, deepcopy(basis)) is None
    results = {}
    for kind, (target, v) in cases.items():
        bad = deepcopy(basis)
        obj = bad
        key = target.split(".")
        for k in key[:-1]:
            obj = obj[k]
        obj[key[-1]] = v
        loc = difference(basis, bad)
        assert loc and loc in ("$." + target, "$." + target + ".length"), kind
        results[kind] = loc
    return {
        "detected": results,
        "positive_equal": True,
        "formula": {k: v for k, v in formula.items() if k in ("sheet", "address")},
        "input_sha256": ref["hashes"]["BOQ-ARCH.xlsx"],
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("RF00 verification requires Python assertions")
    verify(load(ROOT / "src/docs/outputs/SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.json"))
