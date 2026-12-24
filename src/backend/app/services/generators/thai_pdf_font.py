"""Place Thai tone marks above the vowel in PDF text.

ReportLab draws one glyph for each character and does not read the positioning tables of the font. A tone mark then
lands on the upper vowel, so "ที่" reads as "ที". Sarabun carries raised, narrow and joined forms of the marks at the
right height. This font picks them while it writes the page. The text behind the page keeps the typed characters,
so search, copy and text checks do not change.
"""
from __future__ import annotations

import re
from typing import Any

from fontTools.ttLib import TTFont as FontFile
from reportlab.pdfbase.ttfonts import TTFont

UPPER_VOWELS = "\u0e31\u0e34\u0e35\u0e36\u0e37\u0e47\u0e4d"
TONES = "\u0e48\u0e49\u0e4a\u0e4b\u0e4c"
LOWER_VOWELS = "\u0e38\u0e39\u0e3a"
TALL_CONSONANTS = "\u0e1b\u0e1d\u0e1f"
SARA_AM, SARA_AA = "\u0e33", "\u0e32"
_FIRST_PRIVATE_CODE = 0xE000


class ThaiTTFont(TTFont):
    """A TrueType font that writes the prepared Thai mark forms, when the font file has all of them."""

    def __init__(self, name: str, filename: str, **options: Any) -> None:
        super().__init__(name, filename, **options)
        self._forms: dict[str, str] = {}
        self._typed: dict[int, int] = {}
        names = {f"{mark}.narrow": mark for mark in UPPER_VOWELS + TONES}
        names |= {f"{tone}.small": tone for tone in TONES}
        # A tone before sara am carries the circle of sara am. The rest of that vowel is a plain sara aa.
        names |= {f"\u0e4d{tone}{end}": tone for tone in TONES[:4] for end in ("", ".narrow")}
        with FontFile(filename, lazy=True) as source:
            order = set(source.getGlyphOrder())
            glyphs = {key: "".join(f"{ord(c):04X}" for c in key.partition(".")[0]) for key in names}
            glyphs = {key: f"uni{code}{key[key.index('.'):] if '.' in key else ''}" for key, code in glyphs.items()}
            if not set(glyphs.values()) <= order or ord(SARA_AA) not in self.face.charToGlyph:
                return
            ids = {key: source.getGlyphID(glyph) for key, glyph in glyphs.items()}
        ids["am"], names["am"] = self.face.charToGlyph[ord(SARA_AA)], SARA_AM
        code = _FIRST_PRIVATE_CODE
        for key, glyph_id in ids.items():
            while code in self.face.charToGlyph:
                code += 1
            self.face.charToGlyph[code] = glyph_id
            self.face.charWidths[code] = self.face.charWidths[ord(names[key])]
            self._forms[key], self._typed[code] = chr(code), ord(names[key])

    def shape(self, text: str) -> str:
        """Swap each mark for the form that fits the letters before and after it. The length stays the same."""
        if not self._forms or not any(mark in text for mark in UPPER_VOWELS + TONES):
            return text
        shaped = []
        tall = upper = joined = False
        for char, following in zip(text, [*text[1:], ""], strict=True):
            form = ""
            if char in UPPER_VOWELS:
                form, upper = f"{char}.narrow" if tall else "", True
            elif char in TONES:
                if following == SARA_AM and not upper:
                    form, joined = f"\u0e4d{char}{'.narrow' if tall else ''}", True
                elif upper:
                    form = f"{char}.small"
                elif tall:
                    form = f"{char}.narrow"
            elif char == SARA_AM and joined:
                form = "am"
            if char not in UPPER_VOWELS + TONES + LOWER_VOWELS:
                tall, upper, joined = char in TALL_CONSONANTS, False, False
            shaped.append(self._forms.get(form, char))
        return "".join(shaped)

    def splitString(self, text: str | bytes, doc: Any, encoding: str = "utf-8") -> Any:
        return super().splitString(self.shape(text.decode(encoding) if isinstance(text, bytes) else text), doc, encoding)

    def addObjects(self, doc: Any) -> None:
        """Write the font, then give each prepared form the character that was typed."""
        before = set(doc.idToObject)
        super().addObjects(doc)
        for key in set(doc.idToObject) - before:
            if str(key).startswith("toUnicodeCMap:"):
                stream = doc.idToObject[key]
                stream.content = re.sub(
                    r"<([0-9A-F]{4})>", lambda m: f"<{self._typed.get(int(m[1], 16), int(m[1], 16)):04X}>", stream.content)
