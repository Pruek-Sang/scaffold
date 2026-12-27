"""Native, per-INSERT properties. The graphic definition never contains instance data."""
from collections.abc import Mapping, Sequence
from typing import Any

from ezdxf.enums import InsertUnits, TextEntityAlignment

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
