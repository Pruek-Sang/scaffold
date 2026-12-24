"""Find words that cover each other, or leave the page, in a generated PDF.

The box of a word follows the direction of its text and holds the body of the letters, without the room above
and below them. A second copy of the same word on the same place is one word drawn twice, not a conflict.
"""
from __future__ import annotations

from typing import Any

from shapely.geometry import Polygon, box
from shapely.strtree import STRtree

COVERED = 0.12  # Part of the smaller word. Neighbouring words of a tight Thai line stay below it.


def _words(page: Any) -> list[tuple[str, Polygon]]:
    found = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", ()):
            dx, dy = line["dir"]
            for span in line["spans"]:
                size, word = span["size"], []
                for char in [*span["chars"], {"c": " "}]:
                    if not char["c"].isspace():
                        word.append(char)
                        continue
                    if any(c["c"].isalnum() for c in word):
                        (x, y), end, last = word[0]["origin"], word[-1]["origin"], word[-1]["bbox"]
                        advance = last[2] - last[0] if abs(dx) > 0.5 else last[3] - last[1]
                        length = (end[0] - x) * dx + (end[1] - y) * dy + advance
                        corners = ((0.05 * size, 0.02 * size), (length - 0.05 * size, 0.02 * size),
                                   (length - 0.05 * size, 0.62 * size), (0.05 * size, 0.62 * size))
                        shape = Polygon([(x + dx * a + dy * h, y + dy * a - dx * h) for a, h in corners])
                        if shape.is_valid and shape.area > 0:
                            found.append(("".join(c["c"] for c in word), shape))
                    word = []
    return found


def covered_words(document: Any) -> list[tuple[Any, ...]]:
    """(page, word, word) for each covered pair and (page, word, "off the page") for each word that leaves it."""
    faults: list[tuple[Any, ...]] = []
    for number, page in enumerate(document, start=1):
        words = _words(page)
        if not words:
            continue
        sheet, tree = box(*page.rect).buffer(0.5), STRtree([shape for _, shape in words])
        for index, (word, shape) in enumerate(words):
            if not sheet.covers(shape):
                faults.append((number, word, "off the page"))
            for other in sorted(int(k) for k in tree.query(shape) if k > index):
                text, second = words[other]
                part = shape.intersection(second).area / min(shape.area, second.area)
                if part > COVERED and not (word == text and part > 0.9):
                    faults.append((number, word, text))
    return faults
