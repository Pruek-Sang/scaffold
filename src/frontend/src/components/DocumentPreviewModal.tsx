import { Download, Loader2 } from "lucide-react";
import type { FC } from "react";
import { lazy, Suspense, useEffect } from "react";

import {
  downloadExportFile,
  type ExportDownload,
} from "../services/scaffoldApi";
import { downloadBlob, type DocumentViewModel } from "./documentsCatalog";

export interface PreviewState {
  document: DocumentViewModel;
  download?: ExportDownload;
  objectUrl?: string;
  state: "loading" | "ready" | "error";
  textPreview?: string;
  xlsxPreview?: string[][];
}

interface DocumentPreviewModalProps {
  onClose: () => void;
  onPreviewChange: (next: PreviewState | null) => void;
  preview: PreviewState;
}

const PdfPreviewCanvas = lazy(() => import("./PdfPreviewCanvas"));

export const DocumentPreviewModal: FC<DocumentPreviewModalProps> = ({
  onClose,
  onPreviewChange,
  preview,
}) => {
  const { document } = preview;
  const exportId = document.export?.id ?? null;

  useEffect(() => {
    if (preview.state !== "loading") {
      return;
    }

    let isMounted = true;

    async function loadPreview() {
      if (!exportId) {
        onPreviewChange({ document, state: "error" });
        return;
      }

      let objectUrl: string | null = null;
      try {
        const download = await downloadExportFile(exportId);
        const nextPreview: PreviewState = {
          document,
          download,
          state: "ready",
        };

        if (
          (document.format === "DXF" || document.format === "LSP") &&
          !download.filename.endsWith(".zip") &&
          !download.contentType.includes("application/zip")
        ) {
          // Raw DXF/LSP text preview — skip for ZIP-wrapped multi-floor DXF
          nextPreview.textPreview = (await download.blob.text()).slice(0, 5000);
        }

        if (document.format === "XLSX") {
          nextPreview.xlsxPreview = await readXlsxPreview(download.blob);
        }

        objectUrl = URL.createObjectURL(download.blob);
        nextPreview.objectUrl = objectUrl;
        if (isMounted) {
          onPreviewChange(nextPreview);
          // Preview state owns the URL after this point; its cleanup effect revokes it.
          objectUrl = null;
        } else {
          URL.revokeObjectURL(objectUrl);
          objectUrl = null;
        }
      } catch {
        if (objectUrl) {
          URL.revokeObjectURL(objectUrl);
        }
        if (isMounted) {
          onPreviewChange({ document, state: "error" });
        }
      }
    }

    if (preview.state === "loading") {
      void loadPreview();
    }

    return () => {
      isMounted = false;
    };
  }, [document, exportId, onPreviewChange, preview.state]);

  useEffect(() => {
    const objectUrl = preview.objectUrl;
    return () => {
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [preview.objectUrl]);

  return (
    <div className="document-preview-backdrop" role="presentation">
      <section
        className="document-preview-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="document-preview-title"
        data-preview-byte-size={preview.download?.blob.size}
        data-preview-export-id={exportId ?? undefined}
        data-preview-filename={preview.download?.filename}
        data-preview-object-url={preview.objectUrl}
      >
        <header>
          <div>
            <p className="eyebrow">Preview</p>
            <h2 id="document-preview-title">{preview.document.title}</h2>
            <span>{preview.document.code}</span>
          </div>
          <button type="button" onClick={onClose}>
            Close
          </button>
        </header>

        <div className="document-preview-body">
          {preview.state === "loading" ? (
            <div className="documents-preview-state">
              <Loader2 aria-hidden="true" size={22} />
              Loading file from API...
            </div>
          ) : null}
          {preview.state === "error" ? (
            <div className="documents-inline-error">
              This file could not be opened. The export may be stale or missing
              content.
            </div>
          ) : null}
          {preview.state === "ready" ? (
            <PreviewContent preview={preview} />
          ) : null}
        </div>

        {preview.download ? (
          <footer>
            <button
              type="button"
              onClick={() =>
                downloadBlob(preview.download!.blob, preview.download!.filename)
              }
            >
              <Download aria-hidden="true" size={15} />
              Download {preview.download.filename}
            </button>
          </footer>
        ) : null}
      </section>
    </div>
  );
};

function PreviewContent({ preview }: { preview: PreviewState }) {
  if (preview.document.format === "PDF" && preview.download) {
    return (
      <Suspense
        fallback={
          <div className="documents-preview-state">
            <Loader2 aria-hidden="true" size={22} />
            Loading PDF renderer...
          </div>
        }
      >
        <PdfPreviewCanvas
          blob={preview.download.blob}
          title={preview.document.title}
        />
      </Suspense>
    );
  }

  if (preview.document.format === "XLSX") {
    if (!preview.xlsxPreview?.length) {
      return (
        <div className="documents-preview-state">
          XLSX file downloaded, but the browser could not extract a sheet
          preview.
        </div>
      );
    }
    return (
      <div className="xlsx-preview-table">
        <table>
          <tbody>
            {preview.xlsxPreview.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {row.map((cell, cellIndex) => (
                  <td key={`${rowIndex}-${cellIndex}`}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  if (preview.textPreview) {
    return <pre className="text-export-preview">{preview.textPreview}</pre>;
  }

  return (
    <div className="documents-preview-state">
      Preview is available as a download for this file type.
    </div>
  );
}

async function readXlsxPreview(blob: Blob): Promise<string[][]> {
  try {
    const { default: readXlsxFile } = await import("read-excel-file");
    const rows = await readXlsxFile(blob);
    return rows
      .slice(0, 30)
      .map((row) =>
        row.slice(0, 12).map((cell) => (cell === null ? "" : String(cell))),
      );
  } catch {
    return [];
  }
}
