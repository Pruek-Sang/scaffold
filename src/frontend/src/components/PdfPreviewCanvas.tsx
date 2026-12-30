import {
  ChevronLeft,
  ChevronRight,
  LayoutGrid,
  Loader2,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { FC } from "react";
import { useEffect, useRef, useState } from "react";
import {
  GlobalWorkerOptions,
  getDocument,
  type PDFDocumentLoadingTask,
  type PDFDocumentProxy,
  type RenderTask,
} from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

import { PdfSheetGrid } from "./PdfSheetGrid";
import {
  matchRun,
  readSheetInfo,
  scaleLabel,
  sheetLabel,
  type SheetInfo,
} from "./pdfSheetInfo";

GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface PdfPreviewCanvasProps {
  blob: Blob;
  designRunId?: string;
  firstPage?: number;
  title: string;
}

interface PdfRenderState {
  error: string | null;
  pageCount: number;
  rendered: boolean;
}

const ZOOM_STEPS = [1, 1.5, 2, 3, 4];
const MAX_CANVAS_PIXELS = 24_000_000;

async function readSheet(
  document: PDFDocumentProxy,
  pageNumber: number,
): Promise<SheetInfo> {
  const page = await document.getPage(pageNumber);
  const viewport = page.getViewport({ scale: 1 });
  const { items } = await page.getTextContent();
  return readSheetInfo(
    items.flatMap((item) => {
      if (!("str" in item)) return [];
      const [, , c, d, e, f] = item.transform as number[];
      const [x, y] = viewport.convertToViewportPoint(e!, f!) as number[];
      return [{ size: Math.hypot(c!, d!), text: item.str, x: x!, y: y! }];
    }),
    viewport.width,
    viewport.height,
  );
}

const INITIAL_RENDER_STATE: PdfRenderState = {
  error: null,
  pageCount: 0,
  rendered: false,
};

const PdfPreviewCanvas: FC<PdfPreviewCanvasProps> = ({
  blob,
  designRunId,
  firstPage = 1,
  title,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const shellRef = useRef<HTMLDivElement>(null);
  const [document, setDocument] = useState<PDFDocumentProxy | null>(null);
  const [pageNumber, setPageNumber] = useState(1);
  const [renderState, setRenderState] =
    useState<PdfRenderState>(INITIAL_RENDER_STATE);
  const [loadRevision, setLoadRevision] = useState(0);
  const [renderRevision, setRenderRevision] = useState(0);
  const [sheets, setSheets] = useState<SheetInfo[]>([]);
  const [showAll, setShowAll] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [layers, setLayers] = useState<{
    config: Awaited<ReturnType<PDFDocumentProxy["getOptionalContentConfig"]>>;
    promise: ReturnType<PDFDocumentProxy["getOptionalContentConfig"]>;
  } | null>(null);
  const paintedPage = useRef<number | null>(null);

  useEffect(() => {
    const shell = shellRef.current;
    if (!shell || typeof ResizeObserver === "undefined") {
      return;
    }

    let observedWidth = Math.round(shell.getBoundingClientRect().width);
    const observer = new ResizeObserver(([entry]) => {
      const nextWidth = Math.round(entry?.contentRect.width ?? 0);
      if (nextWidth > 0 && Math.abs(nextWidth - observedWidth) > 2) {
        observedWidth = nextWidth;
        setRenderRevision((current) => current + 1);
      }
    });
    observer.observe(shell);
    return () => observer.disconnect();
  }, [renderState.error]);

  useEffect(() => {
    let active = true;
    let loadingTask: PDFDocumentLoadingTask | null = null;

    setDocument(null);
    setLayers(null);
    setPageNumber(1);
    setSheets([]);
    setShowAll(false);
    setZoom(1);
    paintedPage.current = null;
    setRenderState(INITIAL_RENDER_STATE);

    async function loadPdf() {
      try {
        const data = new Uint8Array(await blob.arrayBuffer());
        loadingTask = getDocument({ data });
        const nextDocument = await loadingTask.promise;
        if (!active) {
          await nextDocument.destroy();
          return;
        }
        const config = await nextDocument.getOptionalContentConfig();
        if (!active) return;
        if ([...config].length > 0) {
          setLayers({ config, promise: Promise.resolve(config) });
        }
        setPageNumber(Math.min(Math.max(firstPage, 1), nextDocument.numPages));
        setDocument(nextDocument);
        setRenderState({
          error: null,
          pageCount: nextDocument.numPages,
          rendered: false,
        });
      } catch (error) {
        if (active) {
          setRenderState({
            error:
              error instanceof Error
                ? error.message
                : "The PDF could not be rendered.",
            pageCount: 0,
            rendered: false,
          });
        }
      }
    }

    void loadPdf();

    return () => {
      active = false;
      if (loadingTask) {
        void loadingTask.destroy();
      }
    };
  }, [blob, firstPage, loadRevision]);

  useEffect(() => {
    if (!document) return;
    let active = true;
    void (async () => {
      const read: SheetInfo[] = [];
      try {
        for (let page = 1; page <= document.numPages; page += 1) {
          read.push(await readSheet(document, page));
          if (!active) return;
        }
        setSheets(read);
      } catch {
        // The drawing stays readable; its name and scale are simply not listed.
      }
    })();
    return () => {
      active = false;
    };
  }, [document]);

  useEffect(() => {
    if (!document) {
      return;
    }

    let active = true;
    let renderTask: RenderTask | null = null;

    async function renderPage() {
      const canvas = canvasRef.current;
      const shell = shellRef.current;
      if (!canvas || !shell) {
        return;
      }

      const scroller = canvas.parentElement;
      // Zooming keeps the detail in view; a new sheet starts at its top corner.
      const centre =
        scroller && paintedPage.current === pageNumber
          ? [
              (scroller.scrollLeft + scroller.clientWidth / 2) /
                Math.max(scroller.scrollWidth, 1),
              (scroller.scrollTop + scroller.clientHeight / 2) /
                Math.max(scroller.scrollHeight, 1),
            ]
          : null;
      if (scroller && !centre) {
        scroller.scrollTop = 0;
        scroller.scrollLeft = 0;
      }
      canvas.removeAttribute("data-rendered");
      canvas.removeAttribute("data-pixel-coverage");
      setRenderState((current) => ({ ...current, rendered: false }));

      try {
        const page = await document!.getPage(pageNumber);
        const baseViewport = page.getViewport({ scale: 1 });
        const availableWidth = Math.max(shell.clientWidth - 32, 320);
        const fitScale = Math.min(
          1.7,
          Math.max(0.75, availableWidth / baseViewport.width),
        );
        const viewport = page.getViewport({ scale: fitScale * zoom });
        const outputScale = Math.min(
          window.devicePixelRatio || 1,
          2,
          Math.sqrt(MAX_CANVAS_PIXELS / (viewport.width * viewport.height)),
        );

        canvas.width = Math.floor(viewport.width * outputScale);
        canvas.height = Math.floor(viewport.height * outputScale);
        canvas.style.width = `${Math.floor(viewport.width)}px`;
        canvas.style.height = `${Math.floor(viewport.height)}px`;
        paintedPage.current = pageNumber;
        if (scroller && centre) {
          scroller.scrollLeft =
            centre[0]! * scroller.scrollWidth - scroller.clientWidth / 2;
          scroller.scrollTop =
            centre[1]! * scroller.scrollHeight - scroller.clientHeight / 2;
        }

        renderTask = page.render({
          optionalContentConfigPromise: layers?.promise,
          background: "#ffffff",
          canvas,
          transform:
            outputScale === 1
              ? undefined
              : [outputScale, 0, 0, outputScale, 0, 0],
          viewport,
        });
        await renderTask.promise;

        if (!active) {
          return;
        }

        const sampleCanvas = window.document.createElement("canvas");
        const sampleScale = Math.min(
          1,
          320 / Math.max(canvas.width, canvas.height),
        );
        sampleCanvas.width = Math.max(
          1,
          Math.round(canvas.width * sampleScale),
        );
        sampleCanvas.height = Math.max(
          1,
          Math.round(canvas.height * sampleScale),
        );
        const sampleContext = sampleCanvas.getContext("2d", {
          willReadFrequently: true,
        });
        if (!sampleContext) {
          throw new Error("Canvas rendering context is unavailable.");
        }
        sampleContext.drawImage(
          canvas,
          0,
          0,
          sampleCanvas.width,
          sampleCanvas.height,
        );
        const pixels = sampleContext.getImageData(
          0,
          0,
          sampleCanvas.width,
          sampleCanvas.height,
        ).data;
        let sampled = 0;
        let nonWhite = 0;
        for (let index = 0; index < pixels.length; index += 4) {
          sampled += 1;
          if (
            pixels[index]! < 248 ||
            pixels[index + 1]! < 248 ||
            pixels[index + 2]! < 248
          ) {
            nonWhite += 1;
          }
        }
        const pixelCoverage = sampled > 0 ? nonWhite / sampled : 0;
        if (pixelCoverage <= 0.001) {
          throw new Error("Rendered PDF page is blank.");
        }

        canvas.dataset.rendered = "true";
        canvas.dataset.pixelCoverage = pixelCoverage.toFixed(6);
        setRenderState((current) => ({
          ...current,
          error: null,
          rendered: true,
        }));
      } catch (error) {
        if (
          active &&
          !(
            error instanceof Error &&
            error.name === "RenderingCancelledException"
          )
        ) {
          setRenderState((current) => ({
            ...current,
            error:
              error instanceof Error
                ? error.message
                : "The PDF page could not be rendered.",
            rendered: false,
          }));
        }
      }
    }

    void renderPage();

    return () => {
      active = false;
      renderTask?.cancel();
    };
  }, [document, layers, pageNumber, renderRevision, zoom]);

  if (renderState.error) {
    return (
      <div className="documents-inline-error" data-testid="pdf-preview-error">
        <span>{renderState.error}</span>
        <button
          type="button"
          onClick={() => {
            setRenderState((current) => ({ ...current, error: null }));
            if (document) {
              setRenderRevision((current) => current + 1);
            } else {
              setLoadRevision((current) => current + 1);
            }
          }}
        >
          <RotateCcw aria-hidden="true" size={15} />
          Retry
        </button>
      </div>
    );
  }

  const sheet = sheets[pageNumber - 1];
  const runMatch = matchRun(sheets, designRunId);
  const zoomIndex = ZOOM_STEPS.indexOf(zoom);

  return (
    <div className="pdf-preview-shell" ref={shellRef}>
      <div className="pdf-preview-toolbar">
        {layers && (
          <fieldset className="pdf-layer-controls">
            <legend>ชั้นข้อมูล PDF</legend>
            {[...layers.config].map(([id, group]) => (
              <label key={id}>
                <input
                  type="checkbox"
                  checked={group.visible}
                  onChange={(event) => {
                    const { config } = layers;
                    config.setVisibility(id, event.target.checked);
                    setLayers({ config, promise: Promise.resolve(config) });
                  }}
                />
                {group.name}
              </label>
            ))}
          </fieldset>
        )}
        <button
          type="button"
          aria-label="Previous PDF page"
          disabled={pageNumber <= 1}
          onClick={() => setPageNumber((current) => Math.max(1, current - 1))}
        >
          <ChevronLeft aria-hidden="true" size={17} />
        </button>
        <span data-testid="pdf-preview-page-count">
          Page {pageNumber} / {Math.max(renderState.pageCount, 1)}
        </span>
        <button
          type="button"
          aria-label="Next PDF page"
          disabled={
            renderState.pageCount === 0 || pageNumber >= renderState.pageCount
          }
          onClick={() =>
            setPageNumber((current) =>
              Math.min(renderState.pageCount, current + 1),
            )
          }
        >
          <ChevronRight aria-hidden="true" size={17} />
        </button>
        <select
          aria-label="เลือกแผ่น"
          value={pageNumber}
          onChange={(event) => {
            setPageNumber(Number(event.target.value));
            setShowAll(false);
          }}
        >
          {Array.from(
            { length: Math.max(renderState.pageCount, 1) },
            (_, index) => (
              <option key={index} value={index + 1}>
                {sheetLabel(sheets, index + 1)}
              </option>
            ),
          )}
        </select>
        <button
          type="button"
          aria-label="ย่อแบบ"
          disabled={showAll || zoomIndex <= 0}
          onClick={() => setZoom(ZOOM_STEPS[zoomIndex - 1] ?? 1)}
        >
          <ZoomOut aria-hidden="true" size={17} />
        </button>
        <span className="pdf-preview-zoom">
          {zoom === 1 ? "พอดีจอ" : `${zoom * 100}%`}
        </span>
        <button
          type="button"
          aria-label="ขยายแบบ"
          disabled={showAll || zoomIndex >= ZOOM_STEPS.length - 1}
          onClick={() => setZoom(ZOOM_STEPS[zoomIndex + 1] ?? zoom)}
        >
          <ZoomIn aria-hidden="true" size={17} />
        </button>
        {renderState.pageCount > 1 ? (
          <button
            type="button"
            aria-label="ดูทุกแผ่น"
            aria-pressed={showAll}
            onClick={() => setShowAll((current) => !current)}
          >
            <LayoutGrid aria-hidden="true" size={17} />
          </button>
        ) : null}
      </div>
      <p className="pdf-sheet-facts" data-testid="pdf-sheet-facts">
        {sheet ? (
          <>
            <strong>
              {showAll
                ? `${title} · ทั้งหมด ${sheets.length} แผ่น`
                : sheet.name || title}
            </strong>
            {showAll ? null : (
              <>
                <span>{scaleLabel(sheet)}</span>
                <span>กระดาษ {sheet.paper}</span>
              </>
            )}
          </>
        ) : (
          <span>กำลังอ่านชื่อแผ่น…</span>
        )}
        {sheets.length ? (
          <span
            data-run-match={runMatch}
            role={runMatch === "mismatch" ? "alert" : undefined}
          >
            {runMatch === "match"
              ? `เลขรุ่นในไฟล์ตรงกับรุ่นที่เลือก ${designRunId!.slice(0, 8).toUpperCase()}`
              : runMatch === "mismatch"
                ? "เลขรุ่นในไฟล์ไม่ตรงกับรุ่นที่เลือก กรุณาสร้างเอกสารใหม่"
                : "เทียบเลขรุ่นกับไฟล์ไม่ได้"}
          </span>
        ) : null}
      </p>
      {showAll && document ? (
        <PdfSheetGrid
          document={document}
          layers={layers?.promise}
          sheets={sheets}
          onOpen={(page) => {
            setPageNumber(page);
            setShowAll(false);
          }}
        />
      ) : null}
      <div
        className="pdf-preview-canvas-wrap"
        data-zoomed={zoom > 1 || undefined}
        style={showAll ? { display: "none" } : undefined}
      >
        {!renderState.rendered ? (
          <div className="pdf-preview-loading">
            <Loader2 aria-hidden="true" size={22} />
            Rendering PDF page...
          </div>
        ) : null}
        <canvas
          ref={canvasRef}
          data-testid="pdf-preview-canvas"
          role="img"
          aria-label={`${title}, PDF page ${pageNumber} of ${Math.max(
            renderState.pageCount,
            1,
          )}`}
        />
      </div>
    </div>
  );
};

export default PdfPreviewCanvas;
