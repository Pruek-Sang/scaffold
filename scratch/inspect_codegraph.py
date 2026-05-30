"""Non-destructive codegraph inspector.

Copies .codegraph/codegraph.db (+ -wal/-shm) to a temp dir and inspects the
schema so we can run caller/callee traces for the brief-mode bug fix. NEVER
opens the original DB (avoids any chance of writing to it).

Run: py -3 scratch/inspect_codegraph.py
"""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
from pathlib import Path

SRC = Path(r"D:\Linux_Work\SCAFFOLD\.codegraph")
DB = "codegraph.db"


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="cg_inspect_"))
    for suffix in ("", "-wal", "-shm"):
        src = SRC / f"{DB}{suffix}"
        if src.exists():
            shutil.copy2(src, tmp / f"{DB}{suffix}")
    con = sqlite3.connect(tmp / DB)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    print("=== TABLES / VIEWS ===")
    rows = cur.execute(
        "SELECT name, type FROM sqlite_master WHERE type IN ('table','view') ORDER BY name"
    ).fetchall()
    for r in rows:
        print(f"  [{r['type']}] {r['name']}")

    print("\n=== SCHEMA (CREATE statements) ===")
    for r in cur.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall():
        print(f"\n--- {r['name']} ---")
        print(r["sql"])

    print("\n=== ROW COUNTS ===")
    for r in rows:
        if r["type"] == "table":
            try:
                n = cur.execute(f"SELECT COUNT(*) AS n FROM \"{r['name']}\"").fetchone()["n"]
                print(f"  {r['name']}: {n}")
            except sqlite3.Error as exc:  # noqa: PERF203
                print(f"  {r['name']}: <error {exc}>")

    con.close()
    print(f"\n(temp copy at {tmp})")
    print(str(tmp))


if __name__ == "__main__":
    main()
