"""Shared NTS vector primitives for the C4 and structural DXF member sheets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.calculators.civil_v2.rc_slab_and_beam import bar_layer_counts


@dataclass(frozen=True)
class Ink:
    member: str
    role: str
    xy: tuple[float, ...]
    text: str = ""
    size: float = 2.9


WIDTH = 316.0
HEIGHT = 192.0


def detail_ink(page: dict[str, Any]) -> list[Ink]:
    """Top-left origin in nominal paper mm. The reinforcement symbols are NTS."""
    items: list[Ink] = []
    code = page["id"]

    def line(role: str, *points: float) -> None:
        items.append(Ink(code, role, points))

    def rect(role: str, x: float, y: float, w: float, h: float) -> None:
        line(role, x, y, x + w, y, x + w, y + h, x, y + h, x, y)

    def label(x: float, y: float, value: str, size: float = 2.9) -> None:
        items.append(Ink(code, "label", (x, y), value, size))

    def dot(x: float, y: float, radius: float) -> None:
        items.append(Ink(code, "bar", (x, y), size=radius))

    beam = page["kind"] == "beam"
    rect("outline", 0, 0, WIDTH, HEIGHT)
    label(4, 6, code + ("    BEAM ELEVATIONS   /   A - B - C" if beam else "    SLAB SECTIONS   /   X - Y"), 3.6)
    label(178, 6, "CIVIL V2     /     mm     /     NTS     /     PRELIMINARY ONLY", 3.1)
    for idx, row in enumerate(page["cards"]):
        code = row["code"]
        y = 10 + idx * 56
        line("outline", 0, y, WIDTH, y)
        label(4, y + 6, f"{code}    F{row['floor']}", 3.3)
        if not row["passed"]:
            label(94, y + 6, "DESIGN NOT PASSED   /   NO REBAR DETAIL   /   ENGINEER REVIEW")
            continue
        h, cover, dia = row["height"], row["cover"], row["dia"]
        detail = row["detail"]
        marks = row["marks"]
        label(258, y + 6, f"BBS   {marks[0]} / {marks[1]}")
        if beam:
            b, span = row["width"], row["span"]
            start, mid, end = row["zones"]
            label(50, y + 6, f"{b:g} x {h:g}    COVER {cover:g}    L = {span:g}")
            label(138, y + 6, f"MAIN CUT {row['cut']:g}    /    LINKS {row['link_count']}    /    CONTINUOUS")
            # L/4 and L/3 are reference stations, not invented special bars.
            label(4, y + 13, f"L/4 = {row['quarter']:.1f}    L/3 = {row['third']:.1f}    REF ONLY")
            rect("concrete", 6, y + 20, 127, 19)
            for x, name in ((6, "A"), (69.5, "B"), (133, "C")):
                line("cut", x, y + 17, x, y + 41)
                label(x - 1, y + 16.5, name, 2.6)
            for fraction in (0.25, 1 / 3, 2 / 3, 0.75):
                x = 6 + 127 * fraction
                line("cut", x, y + 16, x, y + 20)
            for fraction in row["stations"]:
                x = 8 + 123 * fraction
                line("link", x, y + 21, x, y + 38)
            for level in (23, 36):
                line("steel", 7, y + level, 132, y + level)
            label(5, y + 46, f"A   @{start}")
            label(54, y + 46, f"B   @{mid}")
            label(105, y + 46, f"C   @{end}")
            zones = "UNIFORM PITCH" if start == mid else "L/4 - L/2 - L/4"
            end_extra = 0
            extra_note = "NO EXTRA CUT IN BBS"
            if detail:
                end_extra = detail["top_extra_per_end"]
                cutoff = detail["cutoff"]
                width = 127 / int(cutoff[-1])
                line("steel", 6, y + 26, 6 + width, y + 26)
                line("steel", 133 - width, y + 26, 133, y + 26)
                extra_note = f"+{end_extra}T/END {cutoff}  CUT {detail['cut_mm'][0]}  BBS {marks[2]}"
            label(5, y + 53, f"RB{row['link']}   /   {zones}   /   {extra_note}")
            for position, name in enumerate(("A  START", "B  MID", "C  END")):
                x = 142 + position * 58
                line("outline", x, y + 9, x, y + 54)
                label(x + 4, y + 14, name, 3.1)
                rect("concrete", x + 4, y + 18, 18, 33)
                rect("link", x + 5.7, y + 20, 14.6, 29)
                top = row["top"] + (0 if position == 1 else end_extra)
                for count, direction, first in ((top, 1, 22.5), (row["bot"], -1, 46.5)):
                    for j, on_row in enumerate(bar_layer_counts(count)):
                        for offset in ((8.5, 17.5) if on_row == 2 else (13,)):
                            dot(x + offset, y + first + direction * j * 4.1, 1.25)
                label(x + 25, y + 24, f"T {top}-DB{dia}")
                label(x + 25, y + 35, f"RB{row['link']}@{row['zones'][position]}")
                label(x + 25, y + 46, f"B {row['bot']}-DB{dia}")
        else:
            ground = row["ground"]
            label(61, y + 6, f"{row['action'].replace('_', ' ').upper()}    H {h:g}    NOMINAL COVER {cover:g}")
            label(174, y + 6, "MID-DEPTH MESH" if ground else
                  f"TOP + BOTTOM  /  {'BAY ' + row['bay'] if 'bay' in row else 'VERIFY BBS'}")
            for j, axis in enumerate(("X", "Y")):
                x = 4 + 158 * j
                if j:
                    line("outline", x - 4, y + 9, x - 4, y + 54)
                bars = f"{'RB' if dia <= 9 else 'DB'}{dia}@{row['pitch']}"
                label(x, y + 14, f"{axis}   L = {row[axis.lower()]:g}    /    {bars}    /    BBS QTY {row['n'+axis.lower()]}")
                rect("concrete", x, y + 18, 146, 22)
                for level, side in (((29, 1),) if ground else ((22, 1), (36, -1))):
                    if detail:
                        leg_y = y + level + side * 5
                        line("steel", x + 3, leg_y, x + 3, y + level, x + 143, y + level, x + 143, leg_y)
                    else:
                        line("steel", x + 3, y + level, x + 143, y + level)
                    across = row["ny" if axis == "X" else "nx"] // row["sets"]
                    for k in range(across):
                        dot(x + 4 + k * 138 / (across - 1), y + level + side * 1.6, 0.8)
                bend = (f"END BEND {detail['bend_per_end_mm'][j]} EACH   /   CUT {detail['cut_mm'][j]}"
                        if detail else "END BEND   /   NOT SPECIFIED IN TAKEOFF")
                label(x, y + 47, bend)
                label(x, y + 53, "MESH BOTH WAYS" if ground else (
                    "BBS TOP + BOTTOM" if row["sets"] == 2 else "BBS HAS ONE SET PER AXIS   /   REVIEW LAYERS"))
    code = page["id"]
    line("outline", 0, 178, WIDTH, 178)
    extra = any(c.get("detail") for c in page["cards"])
    label(4, 184, "EXTRA BARS ONLY WHERE SCHEDULED. VERIFY ANCHORAGE." if beam and extra else
          "L/4 AND L/3 ARE REFERENCE STATIONS ONLY. VERIFY EXTRA BARS AND ANCHORAGE." if beam
          else "SYMBOLS ARE SCHEMATIC. VERIFY END BENDS, LAYERS AND CUT LENGTHS BEFORE USE.")
    label(4, 190, "NOT FOR FABRICATION OR CONSTRUCTION    /    STRUCTURAL ENGINEER REVIEW REQUIRED")
    return items
