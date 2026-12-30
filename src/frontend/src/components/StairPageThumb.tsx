import type { FC } from "react";
import { useEffect, useRef } from "react";
import { getDocument, GlobalWorkerOptions } from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

const WIDTH_PX = 260;

/** One page of an issued PDF at a small size, painted from the file itself. */
const StairPageThumb: FC<{ blob: Blob; page: number }> = ({ blob, page }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    let active = true;
    let loading: ReturnType<typeof getDocument> | null = null;
    void (async () => {
      const canvas = canvasRef.current;
      try {
        const data = new Uint8Array(await blob.arrayBuffer());
        if (!active || !canvas) return;
        loading = getDocument({ data });
        const sheet = await (await loading.promise).getPage(page);
        if (!active) return;
        const ratio = Math.min(window.devicePixelRatio || 1, 2);
        const viewport = sheet.getViewport({
          scale: (WIDTH_PX * ratio) / sheet.getViewport({ scale: 1 }).width,
        });
        canvas.width = Math.floor(viewport.width);
        canvas.height = Math.floor(viewport.height);
        await sheet.render({ background: "#ffffff", canvas, viewport }).promise;
        canvas.dataset.rendered = "true";
      } catch {
        // The row still opens the full page. Only its small picture is missing.
        if (active && canvas) canvas.dataset.rendered = "error";
      }
    })();
    return () => {
      active = false;
      void loading?.destroy();
    };
  }, [blob, page]);

  return <canvas aria-hidden="true" className="stair-thumb" ref={canvasRef} />;
};

export default StairPageThumb;
