"""Read the outlines inside delivered plan symbols without changing the document."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from tests.helpers.report_rcp_cad import markers

SYMBOL_MARKERS = {"OPENING", "ARCH_DETAIL", "RCP_LIGHT", "RCP_SWITCH", "GRID", "NORTH", "WCS_NORTH",
                  "STRUCTURAL_FOOTING_SOURCE"}


def symbol_parts(entities: Iterable[Any]) -> Iterator[Any]:
    """Yield ordinary entities as they are, and each symbol as its placed outlines and visible properties.

    The parts are copies that carry the source tags of their INSERT. Change the block or the INSERT to
    test a defect, never a part.
    """
    for entity in entities:
        if entity.dxftype() != "INSERT" or not SYMBOL_MARKERS.intersection(markers(entity)):
            yield entity
            continue
        tags = [(tag.code, tag.value) for tag in entity.get_xdata("SCAFFOLD")]
        visible = [attribute.copy() for attribute in entity.attribs if not attribute.is_invisible]
        for part in [*entity.virtual_entities(), *visible]:
            if part.dxf.layer == "0":
                part.dxf.layer = entity.dxf.layer
            role = [(tag.code, tag.value) for tag in part.get_xdata("SCAFFOLD")] if part.has_xdata("SCAFFOLD") else []
            part.set_xdata("SCAFFOLD", tags + role)
            yield part
