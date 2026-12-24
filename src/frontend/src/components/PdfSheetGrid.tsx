import type { FC } from "react";
import { useEffect, useRef } from "react";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";

import { scaleLabel, sheetLabel, type SheetInfo } from "./pdfSheetInfo";

interface PdfSheetGridProps {
  document: PDFDocumentProxy;
  layers?: ReturnType<PDFDocumentProxy["getOptionalContentConfig"]>;
  onOpen: (page: number) => void;
  sheets: SheetInfo[];
}

const SHEET_WIDTH_PX = 720;

/** Every sheet of one file side by side, painted from the file itself. */
export const PdfSheetGrid: FC<PdfSheetGridProps> = ({
  document,
  layers,
  onOpen,
  sheets,
}) => {
  const gridRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    let task: RenderTask | null = null;

    async function paint() {
      const canvases = [...(gridRef.current?.querySelectorAll("canvas") ?? [])];
      for (const [index, canvas] of canvases.entries()) {
        try {
          const page = await document.getPage(index + 1);
          if (!active) return;
          const width = page.getViewport({ scale: 1 }).width;
          const viewport = page.getViewport({
            scale:
              (SHEET_WIDTH_PX * Math.min(window.devicePixelRatio || 1, 2)) /
              width,
          });
          canvas.width = Math.floor(viewport.width);
          canvas.height = Math.floor(viewport.height);
          task = page.render({
            background: "#ffffff",
            canvas,
            optionalContentConfigPromise: layers,
            viewport,
          });
          await task.promise;
          canvas.dataset.rendered = "true";
        } catch {
          if (!active) return;
          canvas.dataset.rendered = "error";
        }
      }
    }

    void paint();
    return () => {
      active = false;
      task?.cancel();
    };
  }, [document, layers]);

  return (
    <div className="pdf-sheet-grid" data-testid="pdf-sheet-grid" ref={gridRef}>
      {Array.from({ length: document.numPages }, (_, index) => {
        const info = sheets[index];
        return (
          <button
            type="button"
            key={index}
            data-testid="pdf-sheet-tile"
            onClick={() => onOpen(index + 1)}
          >
            <canvas aria-hidden="true" />
            <strong>{sheetLabel(sheets, index + 1)}</strong>
            <small>{info ? scaleLabel(info) : "กำลังอ่านชื่อแผ่น…"}</small>
          </button>
        );
      })}
    </div>
  );
};
