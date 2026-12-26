"""Keep plan labels apart when a CAD program draws them with another font."""
from __future__ import annotations

from ezdxf import bbox
from ezdxf.document import Drawing
from ezdxf.entities import MText, Text, get_font_name
from ezdxf.enums import TextEntityAlignment
from ezdxf.fonts import fonts
from ezdxf.math import BoundingBox, Vec3

from app.services.generators.drawing_conventions import APPID_SCAFFOLD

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
            if (align not in _LEFT_OF_ANCHOR or not str(text.dxf.text).strip()
                    or not any(tag.endswith("_CALLOUT") for tag in _tags(text))):
                continue
            font = fonts.make_font(get_font_name(text), float(text.dxf.height), float(text.dxf.get("width", 1.0)))
            width = font.text_width(text.dxf.text)
            along = Vec3.from_deg_angle(float(text.dxf.get("rotation", 0.0)))
            start = Vec3(anchor) - along * (width * _LEFT_OF_ANCHOR[align])
            text.set_placement(start, start + along * width, TextEntityAlignment.FIT)
        for label in layout.query("MTEXT"):
            # The lines are already broken to fit the room.
            if isinstance(label, MText) and any(tag.startswith("room_label_field=") for tag in _tags(label)):
                label.dxf.width = 0.0
