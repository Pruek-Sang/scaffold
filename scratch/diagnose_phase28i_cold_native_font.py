"""Observe real font fallback call stacks without replacing or filtering logic."""
from __future__ import annotations

import logging
import json
import runpy
import sys
import traceback


class FontWarnings(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        if "no default font found" not in record.getMessage():
            return
        self.count += 1
        print(record.getMessage(), file=sys.stderr)
        print("D3_OBSERVED_FALLBACK_STACK", self.count, file=sys.stderr)
        print("".join(traceback.format_stack(limit=32)), file=sys.stderr)
        frame = sys._getframe()
        while frame is not None:
            if frame.f_code.co_name == "_entity_bounds" and "entity" in frame.f_locals:
                entity = frame.f_locals["entity"]
                doc = entity.doc
                style = entity.dxf.get("style", "Standard")
                print("D3_BOUND_ENTITY", json.dumps({
                    "type": entity.dxftype(), "handle": entity.dxf.get("handle"),
                    "layer": entity.dxf.get("layer"), "style": style,
                    "has_doc": doc is not None,
                    "style_font": doc.styles.get(style).dxf.font if doc is not None and style in doc.styles else None,
                    "text": entity.dxf.get("text", ""),
                }), file=sys.stderr)
            if frame.f_code.co_name == "_model_metrics":
                print("D3_BOUND_SHEET", frame.f_locals.get("sheet_id"), file=sys.stderr)
            frame = frame.f_back


observer = FontWarnings()
logging.getLogger("ezdxf").addHandler(observer)
sys.argv[0] = "scratch/inspect_current_cad_native.py"
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as result:
    if result.code not in (None, 0):
        raise
assert observer.count == 0, f"CAD_NATIVE_COLD_FONT_FALLBACK: {observer.count} real warnings"
