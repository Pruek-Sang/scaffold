"""Keep plan labels apart when a CAD program draws them with another font."""
from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from ezdxf import bbox
from ezdxf.document import Drawing
from ezdxf.entities import MText, Text, get_font_name
from ezdxf.enums import TextEntityAlignment
from ezdxf.fonts import fonts
from ezdxf.math import BoundingBox, Vec3

from app.services.generators.drawing_conventions import APPID_SCAFFOLD, SCALE_BAR_MODEL_LENGTH_M, SCALE_BAR_SEGMENTS

# Share of the text width that lies left of the anchor.
_LEFT_OF_ANCHOR = {
    TextEntityAlignment.LEFT: 0.0,
    TextEntityAlignment.CENTER: 0.5,
    TextEntityAlignment.RIGHT: 1.0,
}


def _tags(entity: Text | MText) -> tuple[str, ...]:
    if not entity.has_xdata(APPID_SCAFFOLD):
        return ()
    return tuple(str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000)


def label_extents(label: Text | MText) -> BoundingBox:
    """Extents of a label as a CAD program draws it.

    MTEXT without a width never wraps. ezdxf guesses a narrow column for it instead, so its own box of a two-word
    room name is two lines high and only half as wide as the drawn text.
    """
    if not isinstance(label, MText) or float(label.dxf.get("width", 0.0)) > 1e-6:
        return bbox.extents((label,))
    font = fonts.make_font(get_font_name(label), float(label.dxf.char_height), 1.0)
    lines = str(label.plain_text()).split("\n")
    drawn = label.copy()
    drawn.doc = label.doc
    drawn.dxf.width = max(font.text_width(line) for line in lines) * 1.001
    return bbox.extents((drawn,)) if drawn.dxf.width > 0 else BoundingBox()


def scale_bar_ticks_aligned(segments: Sequence[Any], labels: Sequence[Any]) -> bool:
    """Compare each numeral's paper anchor with the actual segment boundaries."""
    edges = sorted([tuple(segment.get_points("xy")) for segment in segments],
                   key=lambda points: min((p[0] for p in points), default=math.inf))
    if len(edges) != SCALE_BAR_SEGMENTS or any(not points for points in edges):
        return False
    ticks = [min(p[0] for p in points) for points in edges] + [max(p[0] for p in edges[-1])]
    bottom = min(p[1] for points in edges for p in points)
    numerals = [label for label in labels
                if label.dxftype() == "TEXT" and str(label.dxf.text).strip().isdigit()]
    if len(numerals) != len(ticks):
        return False
    for i, x in enumerate(ticks):
        value = f"{i * SCALE_BAR_MODEL_LENGTH_M / SCALE_BAR_SEGMENTS:g}"
        digit = next((label for label in numerals if label.dxf.text == value), None)
        if digit is None:
            return False
        align, anchor, _ = digit.get_placement()
        if (align != TextEntityAlignment.CENTER or not math.isclose(anchor.x, x, abs_tol=1e-6)
                or not 0 < bottom - anchor.y <= 10.0):
            return False
    return True


def hold_label_widths(document: Drawing) -> None:
    """Fix the drawn width of callouts and stop room tags from wrapping again.

    Labels are placed by their width in the drawing font. A CAD program without
    that font draws wider letters: callouts then touch each other, and a room
    name breaks onto the ceiling height below it. Text, height and place stay.
    """
    for layout in document.layouts:
        for text in layout.query("TEXT"):
            if not isinstance(text, Text):
                continue
            align, anchor, _ = text.get_placement()
            tags = _tags(text)
            power_label = (text.dxf.layer.endswith("-PWR")
                           and ("DEVICE" in tags or "room_label_field=area" in tags))
            if (align not in _LEFT_OF_ANCHOR or not str(text.dxf.text).strip()
                    or not (power_label or any(tag.endswith("_CALLOUT") for tag in tags))):
                continue
            font = fonts.make_font(get_font_name(text), float(text.dxf.height), float(text.dxf.get("width", 1.0)))
            width = font.text_width(text.dxf.text)
            along = Vec3.from_deg_angle(float(text.dxf.get("rotation", 0.0)))
            start = Vec3(anchor) - along * (width * _LEFT_OF_ANCHOR[align])
            text.set_placement(start, start + along * width, TextEntityAlignment.FIT)
        for label in layout.query("MTEXT"):
            # The lines are already broken to fit the room.
            if not isinstance(label, MText):
                continue
            tags = _tags(label)
            if not any(tag.startswith("room_label_field=") for tag in tags):
                continue
            label.dxf.width = 0.0
            # CADCraft's fallback font extends past the reserved room and ceiling
            # text into adjacent leaders. Preserve the cap height and manual breaks.
            if ("RCP_ROOM" in tags and "-RCP" in label.dxf.layer
                    and label.text and r"\W" not in label.text):
                label.text = r"{\W0.82;" + label.text + "}"
