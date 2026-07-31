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
  dxfZipPreview?: DxfZipPreview;
  dxfZipPreviewError?: string;
}

interface DxfFloorPreview {
  architecturalEntityCount: number;
  bytes: number;
  drawingScale: string;
  entityCount: number;
  floorNumber: number;
  layerNames: string[];
  roomCount: number;
  sourceStatus: string;
  sourceStatusByDiscipline: Record<string, string>;
}

interface DxfZipPreview {
  auditTag: string;
  designRunId: string;
  exportId: string;
  floors: DxfFloorPreview[];
  projectId: string;
  schema: string;
  specId: string;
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

        if (
          document.format === "DXF" &&
          (download.filename.endsWith(".zip") ||
            download.contentType.includes("application/zip"))
        ) {
          try {
            nextPreview.dxfZipPreview = await readDxfZipPreview(download.blob);
          } catch (error) {
            nextPreview.dxfZipPreviewError =
              error instanceof Error ? error.message : String(error);
          }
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

  if (preview.document.format === "DXF" && preview.dxfZipPreview) {
    const details = preview.dxfZipPreview;
    return (
      <div className="dxf-package-preview" data-testid="dxf-package-preview">
        <section className="dxf-package-summary">
          <div>
            <span>Project</span>
            <strong>{details.projectId}</strong>
          </div>
          <div>
            <span>Design run</span>
            <strong>{details.designRunId}</strong>
          </div>
          <div>
            <span>Export</span>
            <strong>{details.exportId}</strong>
          </div>
          <div>
            <span>Floors</span>
            <strong>{details.floors.length}</strong>
          </div>
        </section>
        <p className="dxf-package-audit">{details.auditTag}</p>
        <div className="dxf-floor-list">
          {details.floors.map((floor) => (
            <article key={floor.floorNumber}>
              <header>
                <div>
                  <span>Floor {floor.floorNumber}</span>
                  <strong>{floor.drawingScale}</strong>
                </div>
                <small>{floor.sourceStatus}</small>
              </header>
              <dl>
                <div>
                  <dt>Rooms</dt>
                  <dd>{floor.roomCount}</dd>
                </div>
                <div>
                  <dt>CAD entities</dt>
                  <dd>{floor.entityCount}</dd>
                </div>
                <div>
                  <dt>Architecture detail</dt>
                  <dd>{floor.architecturalEntityCount}</dd>
                </div>
                <div>
                  <dt>Bytes</dt>
                  <dd>{floor.bytes.toLocaleString()}</dd>
                </div>
              </dl>
              <p>
                <strong>Layers:</strong> {floor.layerNames.join(", ")}
              </p>
              <p>
                <strong>Discipline source:</strong>{" "}
                {Object.entries(floor.sourceStatusByDiscipline)
                  .map(([discipline, status]) => `${discipline}=${status}`)
                  .join(" | ")}
              </p>
            </article>
          ))}
        </div>
      </div>
    );
  }

  if (preview.document.format === "DXF" && preview.dxfZipPreviewError) {
    return (
      <div className="documents-inline-error">
        DXF package downloaded, but its embedded manifest could not be read:{" "}
        {preview.dxfZipPreviewError}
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

async function readDxfZipPreview(blob: Blob): Promise<DxfZipPreview> {
  const { unzipSync } = await import("fflate");
  const files = unzipSync(new Uint8Array(await blob.arrayBuffer()));
  const manifestBytes = files["manifest.json"];
  if (!manifestBytes) {
    throw new Error("manifest.json is missing");
  }

  const manifest = JSON.parse(
    new TextDecoder().decode(manifestBytes),
  ) as Record<string, unknown>;
  const floorRows = Array.isArray(manifest.floors) ? manifest.floors : [];
  const floors = floorRows.map((rawFloor) => {
    const floor =
      rawFloor && typeof rawFloor === "object"
        ? (rawFloor as Record<string, unknown>)
        : {};
    const dxfFile = String(floor.dxf_file ?? "");
    const dxfBytes = files[dxfFile];
    if (!dxfBytes) {
      throw new Error(`floor DXF is missing: ${dxfFile}`);
    }
    const dxfText = new TextDecoder().decode(dxfBytes);
    const { entityCount, layerNames } = summarizeDxfText(dxfText);
    const circulation =
      floor.circulation && typeof floor.circulation === "object"
        ? (floor.circulation as Record<string, unknown>)
        : {};
    const sourceStatus =
      floor.source_status_by_discipline &&
      typeof floor.source_status_by_discipline === "object"
        ? (floor.source_status_by_discipline as Record<string, unknown>)
        : {};
    return {
      architecturalEntityCount: Number(
        floor.architectural_detail_entity_count ?? 0,
      ),
      bytes: dxfBytes.byteLength,
      drawingScale: String(floor.drawing_scale ?? "not declared"),
      entityCount,
      floorNumber: Number(floor.floor_number ?? 0),
      layerNames,
      roomCount: Number(circulation.room_count ?? 0),
      sourceStatus: String(floor.source_status ?? "needs_data"),
      sourceStatusByDiscipline: Object.fromEntries(
        Object.entries(sourceStatus).map(([key, value]) => [
          key,
          String(value),
        ]),
      ),
    };
  });

  if (!floors.length) {
    throw new Error("manifest contains no floors");
  }

  return {
    auditTag: String(manifest.audit_tag ?? ""),
    designRunId: String(manifest.design_run_id ?? ""),
    exportId: String(manifest.export_id ?? ""),
    floors,
    projectId: String(manifest.project_id ?? ""),
    schema: String(manifest.schema ?? ""),
    specId: String(manifest.spec_id ?? ""),
  };
}

function summarizeDxfText(text: string): {
  entityCount: number;
  layerNames: string[];
} {
  const lines = text.replace(/\r/g, "").split("\n");
  const layers = new Set<string>();
  let entityCount = 0;
  let inEntitiesSection = false;
  const nonEntityRecords = new Set(["SECTION", "ENDSEC"]);
  for (let index = 0; index + 1 < lines.length; index += 2) {
    const code = lines[index]?.trim();
    const value = lines[index + 1]?.trim() ?? "";
    const nextCode = lines[index + 2]?.trim();
    const nextValue = lines[index + 3]?.trim();
    if (
      code === "0" &&
      value === "SECTION" &&
      nextCode === "2" &&
      nextValue === "ENTITIES"
    ) {
      inEntitiesSection = true;
      continue;
    }
    if (inEntitiesSection && code === "0" && value === "ENDSEC") {
      inEntitiesSection = false;
      continue;
    }
    if (inEntitiesSection && code === "8" && value) {
      layers.add(value);
    }
    if (
      inEntitiesSection &&
      code === "0" &&
      value &&
      !nonEntityRecords.has(value)
    ) {
      entityCount += 1;
    }
  }
  return {
    entityCount,
    layerNames: [...layers].sort(),
  };
}
