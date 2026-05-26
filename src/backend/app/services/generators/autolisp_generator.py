"""
AutoLISP Generator
====================
Generates .lsp files that draw rooms in AutoCAD with:
  - Wall outlines (closed polylines)
  - Room labels (TEXT entities)
  - Dimension lines
  - XDATA tagging for round-trip

Commands generated:
  - SCAFFOLD-DRAW: Draw all rooms
  - SCAFFOLD-LABEL: Insert room labels
  - SCAFFOLD-DIM: Add dimensions

อ้างอิง: AutoLISP Reference, DXF Group Codes
"""

from __future__ import annotations

import logging

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)

logger = logging.getLogger("scaffold.generators.autolisp")


class AutoLISPGenerator(BaseGenerator):
    """Generate AutoLISP (.lsp) scripts for AutoCAD floor plans."""

    def document_code(self) -> str:
        return "AUTOLISP"

    def document_name(self) -> str:
        return "AutoLISP Script (AutoCAD)"

    def file_format(self) -> str:
        return "lsp"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate the AutoLISP .lsp file."""
        rooms = input_data.rooms
        lsp_lines: list[str] = []

        # ── Header ──────────────────────────────────────────────────────
        lsp_lines.append(";; ===============================================")
        lsp_lines.append(";; SCAFFOLD — Auto-generated Floor Plan")
        lsp_lines.append(";; ===============================================")
        lsp_lines.append(f";; Project: {input_data.project_name}")
        lsp_lines.append(f";; Code: {input_data.project_code}")
        lsp_lines.append(f";; Run ID: {input_data.design_run_id}")
        lsp_lines.append("")
        lsp_lines.append("(vl-load-com)")
        lsp_lines.append("")

        # ── Layer creation ──────────────────────────────────────────────
        # Use canonical layers from drawing_conventions.py
        lsp_lines.append(";; ── Create Layers ─────────────────────────────")
        lsp_lines.append('(defun scaffold:create-layers ()')
        lsp_lines.append('  (setq *sc-layers* (list')
        # Canonical layers per drawing_conventions.py CANONICAL_LAYER_SPECS
        lsp_lines.append('    (list "A-WALL" 7 "CONTINUOUS")')
        lsp_lines.append('    (list "A-DOOR" 4 "CONTINUOUS")')
        lsp_lines.append('    (list "A-WINDOW" 4 "CONTINUOUS")')
        lsp_lines.append('    (list "A-OPENING" 6 "CONTINUOUS")')
        lsp_lines.append('    (list "A-ROOM-AREA" 252 "CONTINUOUS")')
        lsp_lines.append('    (list "A-ROOM-NAME" 7 "CONTINUOUS")')
        lsp_lines.append('    (list "A-TEXT" 7 "CONTINUOUS")')
        lsp_lines.append('    (list "A-DIMS" 3 "CONTINUOUS")')
        lsp_lines.append('    (list "A-GRID" 4 "CENTER")')
        lsp_lines.append('    (list "A-GRID-IDEN" 4 "CONTINUOUS")')
        lsp_lines.append('    (list "A-NORTH" 7 "CONTINUOUS")')
        lsp_lines.append('    (list "A-TITLE" 7 "CONTINUOUS")')
        lsp_lines.append('    (list "A-ANNO-NOTE" 7 "CONTINUOUS")')
        lsp_lines.append('    (list "X-SCAL-BAR" 7 "CONTINUOUS")')
        lsp_lines.append('  ))')
        lsp_lines.append('  (foreach layer *sc-layers*')
        lsp_lines.append('    (setq name (car layer))')
        lsp_lines.append('    (setq color (cadr layer))')
        lsp_lines.append('    (setq ltype (caddr layer))')
        lsp_lines.append('    (if (not (tblsearch "LAYER" name))')
        lsp_lines.append('      (entmake (list')
        lsp_lines.append('        (cons 0 "LAYER")')
        lsp_lines.append('        (cons 100 "AcDbSymbolTableRecord")')
        lsp_lines.append('        (cons 100 "AcDbLayerTableRecord")')
        lsp_lines.append('        (cons 2 name)')
        lsp_lines.append('        (cons 70 0)')
        lsp_lines.append('        (cons 62 color)')
        lsp_lines.append('        (cons 6 ltype)')
        lsp_lines.append('      ))')
        lsp_lines.append('    )')
        lsp_lines.append('  )')
        lsp_lines.append(')')
        lsp_lines.append("")

        # ── Utility functions ──────────────────────────────────────────
        lsp_lines.append(";; ── Utility Functions ─────────────────────────")
        lsp_lines.append('(defun scaffold:draw-line (p1 p2 layer)')
        lsp_lines.append('  (vl-cmdf "_.LINE" p1 p2 "")')
        lsp_lines.append('  (command "._CHANGE" (entlast) "" "_P" "_LA" layer "")')
        lsp_lines.append('  (princ)')
        lsp_lines.append(')')
        lsp_lines.append("")
        lsp_lines.append('(defun scaffold:draw-text (pos height text layer)')
        lsp_lines.append('  (vl-cmdf "_.TEXT" pos height "0" text)')
        lsp_lines.append('  (command "._CHANGE" (entlast) "" "_P" "_LA" layer "")')
        lsp_lines.append('  (princ)')
        lsp_lines.append(')')
        lsp_lines.append("")

        # ── Main draw command ──────────────────────────────────────────
        lsp_lines.append(";; ── Draw Command ──────────────────────────────")
        lsp_lines.append('(defun c:SCAFFOLD-DRAW ( / rooms )')
        lsp_lines.append('  (scaffold:create-layers)')
        lsp_lines.append("")

        # Register appid for XDATA
        lsp_lines.append('  ;; Register SCAFFOLD AppID')
        lsp_lines.append("  (if (not (tblsearch \"APPID\" \"SCAFFOLD\"))")
        lsp_lines.append("    (entmake (list (cons 0 \"APPID\")")
        lsp_lines.append('                          (cons 100 "AcDbRegAppTableRecord")')
        lsp_lines.append('                          (cons 2 "SCAFFOLD")))')
        lsp_lines.append("  )")
        lsp_lines.append("")

        # Room data as list
        lsp_lines.append("  ;; Room definitions (x y w h name type)")
        lsp_lines.append("  (setq rooms '(")

        for idx, room in enumerate(rooms):
            w = float(room.get("width_m", 3.0))
            length = float(room.get("length_m", 4.0))
            name = room.get("name", f"Room{idx}")
            rtype = room.get("type", "unknown")
            # Place rooms side by side (simple layout)
            x = idx * (w + 0.2)
            y = 0.0
            lsp_lines.append(f"    ({x:.2f} {y:.2f} {w:.2f} {length:.2f} \"{name}\" \"{rtype}\")")
        lsp_lines.append("  ))")
        lsp_lines.append("")

        # Draw each room
        lsp_lines.append("  ;; Draw rooms")
        lsp_lines.append("  (foreach r rooms")
        lsp_lines.append("    (setq x (car r))")
        lsp_lines.append("    (setq y (cadr r))")
        lsp_lines.append("    (setq w (caddr r))")
        lsp_lines.append("    (setq l (cadddr r))")
        lsp_lines.append("    (setq name (nth 4 r))")
        lsp_lines.append("    (setq rtype (nth 5 r))")
        lsp_lines.append("")
        lsp_lines.append("    ;; Draw wall polyline via command")
        lsp_lines.append("    (setq pt1 (list x y 0.0))")
        lsp_lines.append("    (setq pt2 (list (+ x w) y 0.0))")
        lsp_lines.append("    (setq pt3 (list (+ x w) (+ y l) 0.0))")
        lsp_lines.append("    (setq pt4 (list x (+ y l) 0.0))")
        lsp_lines.append("    (command \"_.PLINE\" pt1 pt2 pt3 pt4 \"_C\")")
        lsp_lines.append('    (command "._CHANGE" (entlast) "" "_P" "_LA" "A-WALL" "")')
        lsp_lines.append("")
        lsp_lines.append("    ;; Draw room label via command")
        lsp_lines.append("    (setq cx (/ (+ x (+ x w)) 2.0))")
        lsp_lines.append("    (setq cy (/ (+ y (+ y l)) 2.0))")
        lsp_lines.append("    (command \"_.TEXT\" \"S\" \"Standard\" (list cx cy 0.0) 0.25 \"0\" name)")
        lsp_lines.append("")
        lsp_lines.append("    ;; XDATA tagging via entmake")
        lsp_lines.append("    (setq last-ent (entlast))")
        lsp_lines.append("    (if last-ent")
        lsp_lines.append("      (progn")
        lsp_lines.append("        (setq xdata (vlax-make-safearray vlax-vbVariant (cons 0 1)))")
        lsp_lines.append("        (setq xdata-val (vlax-make-safearray vlax-vbVariant (cons 0 2)))")
        lsp_lines.append('        (vlax-safearray-put-element xdata-val 0 "SCAFFOLD")')
        lsp_lines.append("        (vlax-safearray-put-element xdata-val 1 (vlax-make-variant name vlax-vbString))")
        lsp_lines.append("        (vlax-safearray-put-element xdata-val 2 (vlax-make-variant rtype vlax-vbString))")
        lsp_lines.append("        (vlax-safearray-put-element xdata 0 (vlax-make-variant xdata-val vlax-vbArray))")
        lsp_lines.append("        (vla-SetXData (vlax-ename->vla-object last-ent) xdata)")
        lsp_lines.append("      )")
        lsp_lines.append("    )")
        lsp_lines.append("  )")
        lsp_lines.append("  (princ \"\\nSCAFFOLD: Rooms drawn.\\n\")")
        lsp_lines.append("  (princ)")
        lsp_lines.append(")")
        lsp_lines.append("")

        # ── Label command ───────────────────────────────────────────────
        lsp_lines.append(";; ── Label Command ─────────────────────────────")
        lsp_lines.append('(defun c:SCAFFOLD-LABEL ( / rooms )')
        lsp_lines.append("  ;; Draw north arrow using command")
        lsp_lines.append('  (command "_.LINE" (list 0 0 0) (list 0 5 0) "")')
        lsp_lines.append("  ;; Reuse the same room data as SCAFFOLD-DRAW")
        lsp_lines.append("  (setq rooms '(")
        for idx, room in enumerate(rooms):
            w = float(room.get("width_m", 3.0))
            length = float(room.get("length_m", 4.0))
            name = room.get("name", f"Room{idx}")
            rtype = room.get("type", "unknown")
            x = idx * (w + 0.2)
            y = 0.0
            lsp_lines.append(f"    ({x:.2f} {y:.2f} {w:.2f} {length:.2f} \"{name}\" \"{rtype}\")")
        lsp_lines.append("  ))")
        lsp_lines.append("")
        lsp_lines.append("  ;; Ensure layer exists")
        lsp_lines.append("  (if (not (tblsearch \"LAYER\" \"A-ROOM-NAME\"))")
        lsp_lines.append("    (entmake (list (cons 0 \"LAYER\")")
        lsp_lines.append("      (cons 100 \"AcDbSymbolTableRecord\")")
        lsp_lines.append("      (cons 100 \"AcDbLayerTableRecord\")")
        lsp_lines.append('      (cons 2 "A-ROOM-NAME")')
        lsp_lines.append("      (cons 70 0)")
        lsp_lines.append("      (cons 62 7)))")  # White (canonical color 7)
        lsp_lines.append("  )")
        lsp_lines.append("")
        lsp_lines.append("  ;; Insert TEXT entity for each room label using command")
        lsp_lines.append("  (foreach r rooms")
        lsp_lines.append("    (setq x (car r))")
        lsp_lines.append("    (setq y (cadr r))")
        lsp_lines.append("    (setq w (caddr r))")
        lsp_lines.append("    (setq l (cadddr r))")
        lsp_lines.append("    (setq name (nth 4 r))")
        lsp_lines.append("    (setq rtype (nth 5 r))")
        lsp_lines.append("    ;; Command-based TEXT insertion")
        lsp_lines.append("    (setq cx (+ x (/ w 2.0)))")
        lsp_lines.append("    (setq cy (+ y (/ l 2.0)))")
        lsp_lines.append("    (command \"_.TEXT\" \"S\" \"Standard\" (list cx cy 0.0) 0.25 \"0\" name)")
        lsp_lines.append('    (command "._CHANGE" (entlast) "" "_P" "_LA" "A-ROOM-NAME" "")')
        lsp_lines.append("  )")
        lsp_lines.append('  (princ "\\nSCAFFOLD: Labels inserted.\\n")')
        lsp_lines.append("  (princ)")
        lsp_lines.append(")")
        lsp_lines.append("")

        # ── Dimension command ──────────────────────────────────────────
        lsp_lines.append(";; ── Dimension Command ─────────────────────────")
        lsp_lines.append('(defun c:SCAFFOLD-DIM ( / rooms )')
        lsp_lines.append("  (setq rooms '(")
        for idx, room in enumerate(rooms):
            w = float(room.get("width_m", 3.0))
            length = float(room.get("length_m", 4.0))
            name = room.get("name", f"Room{idx}")
            x = idx * (w + 0.2)
            y = 0.0
            lsp_lines.append(f"    ({x:.2f} {y:.2f} {w:.2f} {length:.2f} \"{name}\")")
        lsp_lines.append("  ))")
        lsp_lines.append("")
        lsp_lines.append("  ;; Ensure dimension layer exists")
        lsp_lines.append("  (if (not (tblsearch \"LAYER\" \"A-DIMS\"))")
        lsp_lines.append("    (entmake (list (cons 0 \"LAYER\")")
        lsp_lines.append("      (cons 100 \"AcDbSymbolTableRecord\")")
        lsp_lines.append("      (cons 100 \"AcDbLayerTableRecord\")")
        lsp_lines.append('      (cons 2 "A-DIMS")')
        lsp_lines.append("      (cons 70 0)")
        lsp_lines.append("      (cons 62 4)))")  # Cyan
        lsp_lines.append("  )")
        lsp_lines.append("")
        lsp_lines.append("  ;; Draw TEXT-based dimension annotations for each room")
        lsp_lines.append("  (setq dim-offset 300.0)")  # 300mm offset
        lsp_lines.append("  (foreach r rooms")
        lsp_lines.append("    (setq x (car r))")
        lsp_lines.append("    (setq y (cadr r))")
        lsp_lines.append("    (setq w (caddr r))")
        lsp_lines.append("    (setq l (cadddr r))")
        lsp_lines.append("    (setq name (nth 4 r))")
        lsp_lines.append("")
        lsp_lines.append("    ;; Width dimension line (above room)")
        lsp_lines.append("    (entmake (list")
        lsp_lines.append("      (cons 0 \"LINE\")")
        lsp_lines.append('      (cons 8 "A-DIMS")')
        lsp_lines.append("      (cons 10 (list x (+ y l dim-offset) 0.0))")
        lsp_lines.append("      (cons 11 (list (+ x w) (+ y l dim-offset) 0.0))")
        lsp_lines.append("    ))")
        lsp_lines.append("    ;; Width extension lines")
        lsp_lines.append("    (entmake (list (cons 0 \"LINE\") (cons 8 \"A-DIMS\")")
        lsp_lines.append("      (cons 10 (list x (+ y l) 0.0))")
        lsp_lines.append("      (cons 11 (list x (+ y l dim-offset) 0.0))))")
        lsp_lines.append("    (entmake (list (cons 0 \"LINE\") (cons 8 \"A-DIMS\")")
        lsp_lines.append("      (cons 10 (list (+ x w) (+ y l) 0.0))")
        lsp_lines.append("      (cons 11 (list (+ x w) (+ y l dim-offset) 0.0))))")
        lsp_lines.append("    ;; Width text annotation")
        lsp_lines.append("    (entmake (list")
        lsp_lines.append("      (cons 0 \"TEXT\")")
        lsp_lines.append('      (cons 8 "A-DIMS")')
        lsp_lines.append("      (cons 10 (list (+ x (/ w 2.0)) (+ y l dim-offset 100.0) 0.0))")
        lsp_lines.append("      (cons 40 150.0)")
        lsp_lines.append("      (cons 1 (strcat (rtos w 2 2) \"m\"))")
        lsp_lines.append("      (cons 72 1)")
        lsp_lines.append("      (cons 11 (list (+ x (/ w 2.0)) (+ y l dim-offset 100.0) 0.0))")
        lsp_lines.append("    ))")
        lsp_lines.append("")
        lsp_lines.append("    ;; Length dimension line (right of room)")
        lsp_lines.append("    (entmake (list")
        lsp_lines.append("      (cons 0 \"LINE\")")
        lsp_lines.append('      (cons 8 "A-DIMS")')
        lsp_lines.append("      (cons 10 (list (+ x w dim-offset) y 0.0))")
        lsp_lines.append("      (cons 11 (list (+ x w dim-offset) (+ y l) 0.0))")
        lsp_lines.append("    ))")
        lsp_lines.append("    ;; Length extension lines")
        lsp_lines.append("    (entmake (list (cons 0 \"LINE\") (cons 8 \"A-DIMS\")")
        lsp_lines.append("      (cons 10 (list (+ x w) y 0.0))")
        lsp_lines.append("      (cons 11 (list (+ x w dim-offset) y 0.0))))")
        lsp_lines.append("    (entmake (list (cons 0 \"LINE\") (cons 8 \"A-DIMS\")")
        lsp_lines.append("      (cons 10 (list (+ x w) (+ y l) 0.0))")
        lsp_lines.append("      (cons 11 (list (+ x w dim-offset) (+ y l) 0.0))))")
        lsp_lines.append("    ;; Length text annotation")
        lsp_lines.append("    (entmake (list")
        lsp_lines.append("      (cons 0 \"TEXT\")")
        lsp_lines.append('      (cons 8 "A-DIMS")')
        lsp_lines.append("      (cons 10 (list (+ x w dim-offset 100.0) (+ y (/ l 2.0)) 0.0))")
        lsp_lines.append("      (cons 40 150.0)")
        lsp_lines.append("      (cons 1 (strcat (rtos l 2 2) \"m\"))")
        lsp_lines.append("      (cons 72 1)")
        lsp_lines.append("      (cons 11 (list (+ x w dim-offset 100.0) (+ y (/ l 2.0)) 0.0))")
        lsp_lines.append("    ))")
        lsp_lines.append("  )")
        lsp_lines.append('  (princ "\\nSCAFFOLD: Dimensions added.\\n")')
        lsp_lines.append("  (princ)")
        lsp_lines.append(")")
        lsp_lines.append("")

        # ── Footer ─────────────────────────────────────────────────────
        lsp_lines.append(";; ── Load message ──────────────────────────────")
        lsp_lines.append('(princ "\\nSCAFFOLD: Loaded. Commands: SCAFFOLD-DRAW, SCAFFOLD-LABEL, SCAFFOLD-DIM\\n")')
        lsp_lines.append("(princ)")

        content = "\n".join(lsp_lines).encode("utf-8")

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="lsp",
            content=content,
            file_size_bytes=len(content),
            metadata={"room_count": len(rooms), "layer_count": 5},
        )
