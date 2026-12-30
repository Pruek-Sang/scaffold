"""Print each door and window number beside its own symbol, clear of the ink already on the sheet.

The number is the TAG property of the INSERT. Moving or turning the symbol in CAD takes the number with it.
"""
import math
from collections.abc import Iterable, Sequence
from typing import Any

from ezdxf import bbox, path
from ezdxf.enums import TextEntityAlignment
from shapely import STRtree
from shapely.geometry import LineString, box
from shapely.geometry.base import BaseGeometry

from app.services.generators.cad_label_width import label_extents
from app.services.generators.drawing_conventions import APPID_SCAFFOLD

HEIGHT_MM = 180.
GAP_MM = 45.
_TEXT = {"TEXT", "MTEXT", "ATTRIB"}


def _parts(entity: Any) -> Iterable[Any]:
    if entity.dxftype() in {"INSERT", "DIMENSION"}:
        for part in entity.virtual_entities():
            yield from _parts(part)
        for attribute in getattr(entity, "attribs", ()):
            if not attribute.is_invisible:
                yield attribute
    elif entity.dxftype() not in {"HATCH", "SOLID", "VIEWPORT"}:
        yield entity


def _ink(entity: Any) -> list[BaseGeometry]:
    result: list[BaseGeometry] = []
    for part in _parts(entity):
        if part.dxftype() in _TEXT:
            extents = label_extents(part)
            if extents.has_data:
                result.append(box(extents.extmin.x, extents.extmin.y, extents.extmax.x, extents.extmax.y))
            continue
        try:
            points = [(p.x, p.y) for p in path.make_path(part).flattening(20.)]
        except TypeError:
            continue
        if len(points) > 1:
            result.append(LineString(points))
    return result


def _spots(span: float, thickness: float, long: float, short: float) -> Iterable[tuple[float, float, bool]]:
    """Candidate centres along the opening, nearest first. The flag turns the text square to the wall."""
    for row in range(5):
        for turned in (False, True):
            across, along = (long, short) if turned else (short, long)
            offset = thickness / 2 + GAP_MM + across / 2 + row * (short + GAP_MM)
            for part in (.5, .3, .7, .1, .9):
                for side in (-1, 1):
                    yield part * span, side * offset, turned
            for beyond in (-along / 2 - GAP_MM, span + along / 2 + GAP_MM):
                for side in (-1, 1):
                    yield beyond, side * offset, turned


def print_opening_marks(
    entities: Sequence[Any], *, frame: tuple[float, float, float, float] | None = None,
    minimum_height_mm: float = HEIGHT_MM,
) -> None:
    """Show the mark of every numbered opening on one plan. A plan with no place left for one is refused."""
    openings: list[tuple[Any, dict[str, str]]] = []
    obstacles: list[BaseGeometry] = []
    text: list[BaseGeometry] = []
    for entity in entities:
        ink = _ink(entity)
        obstacles.extend(ink)
        text.extend(shape for shape in ink if shape.geom_type == "Polygon")
        if (entity.dxftype() == "INSERT" and entity.has_xdata(APPID_SCAFFOLD)
                and any(str(tag.value) == "OPENING" for tag in entity.get_xdata(APPID_SCAFFOLD))):
            values = {a.dxf.tag: a.dxf.text for a in entity.attribs}
            if values.get("TAG"):
                openings.append((entity, values))
    height = max(HEIGHT_MM, minimum_height_mm)
    clear, readable = STRtree(obstacles), STRtree(text)
    visible = box(*frame) if frame is not None else None
    placed: list[BaseGeometry] = []
    for entity, values in sorted(openings, key=lambda row: row[1]["TAG"]):
        tag = entity.get_attrib("TAG")
        span = float(values["SPAN_MM"])
        start = -span / 2
        if values.get("TYPE") == "door":
            start = -span if values.get("HINGE_ALONG_WALL") == "right" else 0.
        definition = bbox.extents(entity.block().query("LINE LWPOLYLINE"), fast=True)
        thickness = min(300., 2 * abs(definition.extmin.y)) if definition.has_data else 150.
        # Wide enough for a substitute font as well as the one shipped with the package.
        width = (len(values["TAG"]) * .95 + .1) * height
        heading = float(entity.dxf.rotation) % 180
        spots = list(_spots(span, thickness, width, height))
        # On a crowded plan a number may cross a thin line, never another text.
        for tree, (along, offset, turned) in [(tree, spot) for tree in (clear, readable) for spot in spots]:
            centre = entity.matrix44().transform((start + along, offset, 0.))
            # Read from the bottom or the right side of the sheet at any building bearing.
            # Keep vertical text at exactly +90 degrees, including after a quarter turn.
            angle = (heading + (90 if turned else 0)) % 180
            if angle > 90:
                angle -= 180
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            half = LineString([(centre.x - c * width / 2, centre.y - s * width / 2),
                               (centre.x + c * width / 2, centre.y + s * width / 2)])
            shape = half.buffer(height / 2 + GAP_MM, cap_style="flat")
            if visible is not None and not visible.covers(shape):
                continue
            if len(tree.query(shape, predicate="intersects")) or any(shape.intersects(other) for other in placed):
                continue
            tag.is_invisible = False
            tag.dxf.height = height
            tag.dxf.rotation = angle
            tag.dxf.layer = entity.dxf.layer
            # CADCraft reopens ATTRIB with baseline alignment. Offset in the
            # text's local down direction to keep the measured centre in both formats.
            baseline = centre + (s * height / 2, -c * height / 2, 0.)
            tag.set_placement(baseline, align=TextEntityAlignment.CENTER)
            placed.append(shape)
            break
        else:
            raise ValueError(f"No readable place for opening mark {values['TAG']}")
