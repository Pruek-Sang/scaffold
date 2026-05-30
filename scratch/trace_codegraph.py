"""Trace callers/callees of the brief-mode symbols we plan to change.

Regression-surface question: have we found EVERY caller of each function we will
modify? Static call edges live in `edges`; dynamic method calls (e.g.
`state.merge_turn(...)`) that the indexer could not resolve live in
`unresolved_refs`. We check BOTH.

Run: py -3 scratch/trace_codegraph.py
"""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
from pathlib import Path

SRC = Path(r"D:\Linux_Work\SCAFFOLD\.codegraph")
DB = "codegraph.db"

TARGETS = [
    "merge_turn",
    "apply_correction",
    "propose_correction",
    "_unresolved_fields",
    "_follow_up_questions",
    "map_brief_text",
    "_recalculate_unresolved",
    "_compute_source_status",
    "advance_turn",          # should NOT exist yet (new symbol)
    "_recalculate_after_correction",
]


def short(p: str) -> str:
    return p.replace("D:\\Linux_Work\\SCAFFOLD\\", "").replace("\\", "/")


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="cg_trace_"))
    for suffix in ("", "-wal", "-shm"):
        s = SRC / f"{DB}{suffix}"
        if s.exists():
            shutil.copy2(s, tmp / f"{DB}{suffix}")
    con = sqlite3.connect(tmp / DB)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    print("=== DISTINCT EDGE KINDS ===")
    for r in cur.execute("SELECT kind, COUNT(*) n FROM edges GROUP BY kind ORDER BY n DESC"):
        print(f"  {r['kind']}: {r['n']}")

    for name in TARGETS:
        print(f"\n{'='*70}\nSYMBOL: {name}\n{'='*70}")

        defs = cur.execute(
            "SELECT id, kind, qualified_name, file_path, start_line FROM nodes WHERE name = ? ORDER BY file_path",
            (name,),
        ).fetchall()
        print(f"-- definitions ({len(defs)}) --")
        for d in defs:
            print(f"   [{d['kind']}] {d['qualified_name']}  @ {short(d['file_path'])}:{d['start_line']}")

        # Resolved callers: edges whose TARGET is one of the def node ids
        if defs:
            ids = [d["id"] for d in defs]
            q = (
                "SELECT e.kind ek, e.line, n.name caller, n.qualified_name cq, n.file_path fp "
                "FROM edges e JOIN nodes n ON n.id = e.source "
                f"WHERE e.target IN ({','.join('?'*len(ids))}) ORDER BY n.file_path, e.line"
            )
            res = cur.execute(q, ids).fetchall()
            print(f"-- resolved callers via edges ({len(res)}) --")
            for r in res:
                print(f"   [{r['ek']}] {short(r['fp'])}:{r['line']}  in {r['cq']}")

        # Unresolved references by name (dynamic/method calls the indexer couldn't bind)
        ur = cur.execute(
            "SELECT reference_kind, file_path, line FROM unresolved_refs WHERE reference_name = ? ORDER BY file_path, line",
            (name,),
        ).fetchall()
        print(f"-- unresolved_refs by name ({len(ur)}) --")
        for r in ur:
            print(f"   [{r['reference_kind']}] {short(r['file_path'])}:{r['line']}")

    con.close()


if __name__ == "__main__":
    main()
