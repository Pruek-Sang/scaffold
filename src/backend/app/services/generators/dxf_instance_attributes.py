"""Native, per-INSERT properties. The graphic definition never contains instance data."""
from collections.abc import Mapping, Sequence
import hashlib
from typing import Any

from ezdxf.enums import InsertUnits, TextEntityAlignment

from app.services.generators.drawing_conventions import APPID_SCAFFOLD

OPENING_ATTRS = {
    "ITEM_ID": "opening_id", "SOURCE_ID": "opening_id", "HOST": "host_wall_id",
    "ROOM": "room_id", "TAG": "opening_tag", "CAD_REF": "cad_ref", "TYPE_MARK": "type_mark",
    "TYPE": "opening_type", "SUBTYPE": "opening_subtype", "STATUS": "source_status",
    "FLOOR": "floor_number", "REV": "rev", "WIDTH_MM": "width_mm", "HEIGHT_MM": "height_mm",
    "SILL_MM": "sill_height_mm", "SPAN_MM": "span_mm", "HINGE_ALONG_WALL": "hinge_along_wall",
    "DIRECTION": "swing_direction", "SWING_STATUS": "swing_status",
}

DEVICE_ATTRS = {
    "ITEM_ID": "device_id", "SOURCE_ID": "source_id", "TAG": "device_tag",
    "TYPE": "type", "CIRCUIT": "circuit_id", "PHASE": "phase", "FLOOR": "floor_number",
    "STATUS": "source_status", "REV": "rev", "BREAKER_A": "breaker_a",
    "WIRE_MM2": "wire_size_mm2", "CONDUIT_MM": "conduit_size_mm",
}

RCP_DEVICE_ATTRS = {
    "ITEM_ID": "device_id", "SOURCE_ID": "source_id", "ROOM": "room_id", "CIRCUIT": "circuit_id",
    "PHASE": "phase", "STATUS": "source_status", "BREAKER_A": "breaker_a", "WIRE_MM2": "wire_size_mm2",
}

FURNITURE_ATTRS = {
    "ITEM_ID": "item_id", "TYPE": "item_type", "ROOM": "room_id", "STATUS": "source_status",
    "WIDTH_MM": "width_mm", "DEPTH_MM": "depth_mm",
}

FOOTING_ATTRS = {
    "ITEM_ID": "footing_id", "WIDTH_MM": "width_mm", "LENGTH_MM": "length_mm", "STATUS": "source_status",
}


def spec_revision(audit_tag: str) -> str:
    before_run, separator, _ = audit_tag.partition(":run-")
    return before_run.rsplit(":", 1)[-1] if separator and audit_tag.startswith("SCAFFOLD-RUN:") else ""


def define_properties(block: Any, fields: Mapping[str, str], width_mm: float, depth_mm: float) -> None:
    """Register the same metric property layout in the master and each discipline template."""
    definitions = list(block.attdefs())
    if not definitions:
        block.units = InsertUnits.Millimeters
        pitch = min(5., min(width_mm, depth_mm) / (2 * len(fields)))
        for index, (tag, field) in enumerate(fields.items()):
            # Keep the properties available in the attribute editor, with no second plotted label.
            at = (0., pitch * ((len(fields) - 1) / 2 - index))
            field_def = block.add_attdef(tag, insert=at, height=pitch / 2,
                                         dxfattribs={"layer": "0", "flags": 1, "prompt": field})
            field_def.set_placement(at, align=TextEntityAlignment.MIDDLE_CENTER)
    elif block.units != InsertUnits.Millimeters or [a.dxf.tag for a in definitions] != list(fields):
        raise ValueError(f"Incompatible attribute definition {block.name}")


def add_properties(instance: Any, fields: Mapping[str, str], xdata: Sequence[tuple[int, Any]],
                   width_mm: float, depth_mm: float) -> None:
    block = instance.block()
    if block is None:
        raise ValueError(f"Missing symbol definition {instance.dxf.name}")
    define_properties(block, fields, width_mm, depth_mm)
    values: dict[str, str] = {}
    for code, raw in xdata:
        if code == 1000:
            key, separator, value = str(raw).partition("=")
            if separator:
                values.setdefault(key, value)
    instance.add_auto_attribs({tag: values.get(key, "") for tag, key in fields.items()})
    # Some extent readers include unplotted properties. Keep even long IDs inside the symbol.
    for attribute in instance.attribs:
        # ezdxf gives a new attribute the layout as owner. A saved ATTRIB must name its INSERT.
        attribute.dxf.owner = instance.dxf.handle
        available = width_mm / (2 * max(1, len(attribute.dxf.text)))
        attribute.dxf.height = min(attribute.dxf.height, available)


def place_symbol(space: Any, name: str, shapes: Sequence[tuple[Any, ...]], at: tuple[float, float], *,
                 layer: str, xdata: Sequence[tuple[int, Any]], sized: bool = False) -> Any:
    """Insert one reusable symbol. ``shapes`` use drawing coordinates and ``at`` is the insertion point.

    A ``sized`` symbol depends on its host, so its exact geometry is part of the block name.
    Shapes: ("line", start, end), ("circle", centre, radius), ("loop", points)
    or ("text", value, point, height, style). A trailing mapping gives the part its own XDATA fields.
    """
    def local(point: Sequence[float]) -> tuple[float, float]:
        # Adding zero turns a negative zero into zero, so equal symbols keep one name.
        return round(point[0] - at[0], 6) + 0., round(point[1] - at[1], 6) + 0.

    parts: list[tuple[Any, ...]] = []
    for kind, *values in shapes:
        role = values.pop() if isinstance(values[-1], Mapping) else {}
        if kind == "line":
            parts.append((kind, role, local(values[0]), local(values[1])))
        elif kind == "circle":
            parts.append((kind, role, local(values[0]), round(float(values[1]), 6)))
        elif kind == "loop":
            parts.append((kind, role, tuple(local(point) for point in values[0])))
        elif kind == "text":
            parts.append((kind, role, values[0], local(values[1]), round(float(values[2]), 6), values[3]))
        else:
            raise ValueError(f"Unsupported symbol shape {kind}")
    if sized:
        name += "_" + hashlib.sha256(repr(parts).encode()).hexdigest()[:10].upper()
    if name not in space.doc.blocks:
        block = space.doc.blocks.new(name, base_point=(0., 0.))
        block.units = InsertUnits.Millimeters
        for kind, role, *values in parts:
            if kind == "line":
                part = block.add_line(*values)
            elif kind == "circle":
                part = block.add_circle(*values)
            elif kind == "loop":
                part = block.add_lwpolyline(values[0], close=True)
            else:
                part = block.add_text(values[0], dxfattribs={"height": values[2], "style": values[3]})
                part.set_placement(values[1], align=TextEntityAlignment.CENTER)
            if role:
                part.set_xdata(APPID_SCAFFOLD, [(1000, f"{key}={value}") for key, value in role.items()])
    instance = space.add_blockref(name, at, dxfattribs={"layer": layer})
    instance.set_xdata(APPID_SCAFFOLD, list(xdata))
    return instance


def center_grid_axis(attribute: Any, center: Any) -> None:
    """Keep an editable, paper-upright grid label centred through CADCraft DWG.

    CADCraft writes ATTRIB with a baseline vertical alignment even for
    middle-centred DXF. Set the baseline from the final cap height ourselves.
    The horizontal centre uses DXF's alignment point, independent of glyph width.
    """
    attribute.dxf.rotation = 0.0
    baseline = (center[0], center[1] - attribute.dxf.height / 2)
    attribute.set_placement(baseline, align=TextEntityAlignment.CENTER)


def add_grid_label(head: Any, name: str) -> None:
    """Name one grid head through its own editable AXIS property."""
    block = head.block()
    if not list(block.attdefs()):
        definition = block.add_attdef("AXIS", insert=(0., 0.), height=150., dxfattribs={"layer": "0", "prompt": "axis"})
        center_grid_axis(definition, (0., 0.))
    head.add_auto_attribs({"AXIS": name})
    for attribute in head.attribs:
        attribute.dxf.owner = head.dxf.handle
        attribute.dxf.layer = head.dxf.layer
        if attribute.dxf.tag == "AXIS":
            center_grid_axis(attribute, head.dxf.insert)


def show_tag(instance: Any, at: tuple[float, float], height_mm: float, layer: str) -> None:
    """Print the TAG property beside the symbol. It belongs to the INSERT, so it moves and turns with it.

    ``at`` is the upper right corner of the text in block coordinates.
    """
    definition = next(d for d in instance.block().attdefs() if d.dxf.tag == "TAG")
    attribute = instance.get_attrib("TAG")
    for text, place in ((definition, at), (attribute, instance.matrix44().transform((*at, 0.)))):
        text.is_invisible = False
        text.dxf.height = height_mm
        text.set_placement(place, align=TextEntityAlignment.TOP_RIGHT)
    attribute.dxf.rotation = instance.dxf.rotation
    attribute.dxf.layer = layer
