import { Download, Loader2 } from "lucide-react";
import type { FC } from "react";
import { lazy, Suspense, useEffect, useRef } from "react";

import {
  downloadExportFile,
  type ExportDownload,
} from "../services/scaffoldApi";
import { downloadBlob, type DocumentViewModel } from "./documentsCatalog";
import PdfCompare from "./PdfCompare";

export interface PreviewState {
  document: DocumentViewModel;
  download?: ExportDownload;
  objectUrl?: string;
  /** The sheet to show first. */
  page?: number;
  state: "loading" | "ready" | "error";
  textPreview?: string;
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

interface DxfCadSheetPreview {
  drawingScale: string;
  requestedScale: string;
  viewportScale: string;
  viewportTwist: number | null;
  gapCodes: string[];
  sheetId: string;
  sourceStatus: string;
  title: string;
}

interface DxfDisciplinePreview {
  bytes: number;
  fileName: string;
  finalStatus: string;
  name: string;
  sha256: string;
  sheets: DxfCadSheetPreview[];
}

/** A site, network or air conditioning plan beside the discipline files. */
interface DxfSystemPreview {
  bytes: number;
  drawingScale: string;
  fileName: string;
  items: string[];
  lineCount: number;
  paperFormat: string;
  sha256: string;
  sheetNumber: string;
  sourceStatus: string;
  title: string;
}

const LINEAGE_FIELDS = [
  "project_id",
  "spec_id",
  "design_run_id",
  "export_id",
] as const;
type DxfLineage = Record<(typeof LINEAGE_FIELDS)[number], string>;

interface DxfZipPreview {
  archiveIntegrityStatus: "complete_payload_hashes" | "legacy_partial_hashes";
  disciplines: DxfDisciplinePreview[];
  systems: DxfSystemPreview[];
  floors: DxfFloorPreview[];
  gaps: {
    code: string;
    discipline: string;
    message: string;
    severity: string;
  }[];
  notGenerated: { discipline: string; status: string; reason: string }[];
  lineage: DxfLineage;
  lineageStatus: string;
  sha256: string;
  schema: string;
}

interface DocumentPreviewModalProps {
  documents?: DocumentViewModel[];
  onClose: () => void;
  onPreviewChange: (next: PreviewState | null) => void;
  preview: PreviewState;
}

const TAB_STOPS =
  "a[href], button, input, select, textarea, summary, [tabindex]";

const PdfPreviewCanvas = lazy(() => import("./PdfPreviewCanvas"));
const XlsxPreview = lazy(() => import("./XlsxPreview"));

export const DocumentPreviewModal: FC<DocumentPreviewModalProps> = ({
  documents = [],
  onClose,
  onPreviewChange,
  preview,
}) => {
  const { document } = preview;
  const exportId = document.export?.id ?? null;
  // A URL handed to the page but not shown yet. The page may drop it instead.
  const unshownUrl = useRef<string | null>(null);
  const dialog = useRef<HTMLElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);

  // The tab stops up to the one focused last. It marks the place when that one goes away.
  const path = useRef<HTMLElement[]>([]);

  useEffect(() => {
    const tabStops = () => [
      ...(dialog.current?.querySelectorAll<HTMLElement>(TAB_STOPS) ?? []),
    ];
    const usable = (stop: HTMLElement) =>
      stop.tabIndex >= 0 && !stop.matches(":disabled");
    const onFocusIn = (event: FocusEvent) => {
      const stops = tabStops();
      const at = stops.findIndex((stop) => stop === event.target);
      if (at >= 0) path.current = stops.slice(0, at + 1);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      // A control inside the preview that used this key has cancelled it.
      if (event.defaultPrevented || event.isComposing) return;
      if (event.key === "Escape") {
        event.preventDefault();
        if (!event.repeat) onClose();
        return;
      }
      if (event.key !== "Tab" || !dialog.current) return;
      const stops = tabStops();
      const open = stops.filter(usable);
      const [first, last] = [open[0], open.at(-1)];
      const active = window.document.activeElement;
      let next = event.shiftKey ? last : first;
      if (dialog.current.contains(active) && !active!.matches(":disabled")) {
        // Between the edges the browser moves the focus itself.
        if (active !== (event.shiftKey ? first : last)) return;
      } else {
        // The focused control was removed or disabled, so go on from its place.
        const kept = path.current.filter((stop) => stops.includes(stop)).at(-1);
        const at = kept ? stops.indexOf(kept) : -1;
        const end = kept === path.current.at(-1) ? at : at + 1;
        next =
          (event.shiftKey
            ? stops.slice(0, Math.max(end, 0)).filter(usable).at(-1)
            : stops.slice(at + 1).find(usable)) ?? next;
      }
      event.preventDefault();
      next?.focus();
    };
    // Focus falls to the page body when a focused control goes away, so listen above it.
    window.addEventListener("focusin", onFocusIn);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("focusin", onFocusIn);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [onClose]);

  useEffect(() => {
    const opener = window.document.activeElement;
    closeButton.current?.focus();
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);

  useEffect(() => {
    if (preview.state !== "loading") {
      return;
    }

    let isMounted = true;
    const controller = new AbortController();

    async function loadPreview() {
      if (!exportId) {
        onPreviewChange({ document, state: "error" });
        return;
      }

      let objectUrl: string | null = null;
      try {
        const download = await downloadExportFile(exportId, controller.signal);
        const nextPreview: PreviewState = {
          document,
          download,
          page: preview.page,
          state: "ready",
        };

        if (document.format === "IFC") {
          nextPreview.textPreview = await download.blob.slice(0, 5000).text();
        }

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
            nextPreview.dxfZipPreview = await readDxfZipPreview(
              download.blob,
              document,
            );
          } catch (error) {
            nextPreview.dxfZipPreviewError =
              error instanceof Error ? error.message : String(error);
          }
        }

        objectUrl = URL.createObjectURL(download.blob);
        nextPreview.objectUrl = objectUrl;
        if (isMounted) {
          unshownUrl.current = objectUrl;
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
      controller.abort();
    };
  }, [document, exportId, onPreviewChange, preview.page, preview.state]);

  useEffect(() => {
    const objectUrl = preview.objectUrl;
    if (objectUrl) unshownUrl.current = null;
    return () => {
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [preview.objectUrl]);

  useEffect(
    () => () => {
      if (unshownUrl.current) URL.revokeObjectURL(unshownUrl.current);
      unshownUrl.current = null;
    },
    [],
  );

  return (
    <div className="document-preview-backdrop" role="presentation">
      <section
        ref={dialog}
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
            {preview.document.sourceContext?.design_run_id ? (
              <span className="document-preview-run">
                รุ่นแบบ{" "}
                {preview.document.sourceContext.design_run_id
                  .slice(0, 8)
                  .toUpperCase()}
                {preview.document.export?.exported_at
                  ? ` · สร้างเมื่อ ${preview.document.export.exported_at.slice(0, 10)}`
                  : ""}
              </span>
            ) : null}
          </div>
          <button ref={closeButton} type="button" onClick={onClose}>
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
            preview.document.format === "PDF" ? (
              <PdfCompare current={preview.document} documents={documents}>
                <PreviewContent preview={preview} />
              </PdfCompare>
            ) : (
              <PreviewContent preview={preview} />
            )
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
              Download {preview.dxfZipPreviewError ? "unverified " : ""}
              {preview.download.filename}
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
          firstPage={preview.page}
          designRunId={
            preview.document.sourceContext?.design_run_id ?? undefined
          }
          title={preview.document.title}
        />
      </Suspense>
    );
  }

  if (preview.document.format === "XLSX" && preview.download) {
    return (
      <Suspense fallback={<div role="status">กำลังเปิดสมุดงาน…</div>}>
        <XlsxPreview
          key={preview.document.export?.id}
          blob={preview.download.blob}
          code={preview.document.code}
        />
      </Suspense>
    );
  }

  if (preview.document.format === "DXF" && preview.dxfZipPreview) {
    const details = preview.dxfZipPreview;
    return (
      <div className="dxf-package-preview" data-testid="dxf-package-preview">
        <section className="dxf-package-summary">
          <div>
            <span>Discipline DXFs</span>
            <strong>{details.disciplines.length}</strong>
          </div>
          <div>
            <span>Sheet set</span>
            <strong>
              {details.disciplines.reduce(
                (total, discipline) => total + discipline.sheets.length,
                0,
              )}
            </strong>
          </div>
          <div>
            <span>Package type</span>
            <strong>
              {details.disciplines.length
                ? "Discipline package"
                : "Legacy floor package"}
            </strong>
          </div>
          <div>
            <span>Preview source</span>
            <strong>Embedded manifest</strong>
          </div>
        </section>
        <details className="dxf-package-lineage">
          <summary>Package lineage</summary>
          <p>{details.lineageStatus}</p>
          <p>
            {details.archiveIntegrityStatus === "complete_payload_hashes"
              ? "Payload checksums: all files verified"
              : "Legacy archive: partial checksum coverage"}
          </p>
          <dl>
            <div>
              <dt>Embedded project</dt>
              <dd>{details.lineage.project_id || "Not declared"}</dd>
            </div>
            <div>
              <dt>Embedded design run</dt>
              <dd>{details.lineage.design_run_id || "Not declared"}</dd>
            </div>
            <div>
              <dt>Embedded spec (API comparison unavailable)</dt>
              <dd>{details.lineage.spec_id || "Not declared"}</dd>
            </div>
            <div>
              <dt>Embedded export</dt>
              <dd>{details.lineage.export_id || "Not declared"}</dd>
            </div>
            <div>
              <dt>API export</dt>
              <dd>{preview.document.export?.id ?? "Unavailable"}</dd>
            </div>
            <div>
              <dt>ZIP SHA-256 (computed)</dt>
              <dd>{details.sha256}</dd>
            </div>
          </dl>
        </details>
        {details.gaps.length ? (
          <section className="dxf-package-gaps" aria-label="Engineering gaps">
            <h3>Engineering gaps</h3>
            <ul>
              {details.gaps.map((gap, index) => (
                <li key={`${gap.discipline}-${gap.code}-${index}`}>
                  <strong>{gap.code}</strong> (
                  {formatDiscipline(gap.discipline)} /{" "}
                  {formatStatus(gap.severity)})<p>{gap.message}</p>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {details.notGenerated.length ? (
          <section
            className="dxf-package-gaps"
            aria-label="Disciplines not generated"
          >
            <h3>Not generated</h3>
            <ul>
              {details.notGenerated.map((omission) => (
                <li key={omission.discipline}>
                  <strong>{formatDiscipline(omission.discipline)}</strong> (
                  {formatStatus(omission.status)})<p>{omission.reason}</p>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {details.disciplines.length ? (
          <div
            className="dxf-discipline-list"
            aria-label="CAD discipline files"
          >
            {details.disciplines.map((discipline) => (
              <article key={discipline.fileName}>
                <header>
                  <div>
                    <span>{discipline.name}</span>
                    <strong>{discipline.fileName}</strong>
                  </div>
                  <small>{formatStatus(discipline.finalStatus)}</small>
                </header>
                <p>
                  {discipline.sheets.length} sheet
                  {discipline.sheets.length === 1 ? "" : "s"} ·{" "}
                  {discipline.bytes.toLocaleString()} bytes
                </p>
                <p className="dxf-integrity">Bytes and SHA-256 verified</p>
                <details className="dxf-file-hash">
                  <summary>SHA-256</summary>
                  <code>{discipline.sha256}</code>
                </details>
                <ul>
                  {discipline.sheets.map((sheet) => (
                    <li key={sheet.sheetId}>
                      <span>
                        <strong>{sheet.sheetId}</strong> {sheet.title}
                      </span>
                      <small>
                        <span>Scale {sheet.drawingScale}</span>
                        <span>Viewport {sheet.viewportScale}</span>
                        <span>Requested {sheet.requestedScale}</span>
                        <span>
                          Twist{" "}
                          {sheet.viewportTwist === null
                            ? "not declared"
                            : `${sheet.viewportTwist} deg`}
                        </span>
                        <span>{formatStatus(sheet.sourceStatus)}</span>
                        {sheet.gapCodes.length ? (
                          <span className="dxf-sheet-gaps">
                            Gaps: {sheet.gapCodes.join(", ")}
                          </span>
                        ) : null}
                      </small>
                    </li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        ) : null}
        {details.systems.length ? (
          <div className="dxf-discipline-list" aria-label="CAD system plans">
            {details.systems.map((system) => (
              <article key={system.fileName}>
                <header>
                  <div>
                    <span>{system.title}</span>
                    <strong>{system.fileName}</strong>
                  </div>
                  <small>{formatStatus(system.sourceStatus)}</small>
                </header>
                <p>
                  {system.sheetNumber} · {system.paperFormat} ·{" "}
                  {system.drawingScale} · {system.bytes.toLocaleString()} bytes
                </p>
                <p className="dxf-integrity">Bytes and SHA-256 verified</p>
                <p>
                  {system.items.length} parts, {system.lineCount} lines:{" "}
                  {system.items.join(", ")}
                </p>
                <details className="dxf-file-hash">
                  <summary>SHA-256</summary>
                  <code>{system.sha256}</code>
                </details>
              </article>
            ))}
          </div>
        ) : null}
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
      <div className="documents-inline-error" role="alert">
        DXF package verification failed: {preview.dxfZipPreviewError}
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

export async function readDxfZipPreview(
  blob: Blob,
  document: DocumentViewModel,
): Promise<DxfZipPreview> {
  const { unzipSync } = await import("fflate");
  const zipBytes = new Uint8Array(await blob.arrayBuffer());
  const memberNames = new Set<string>();
  const files = unzipSync(zipBytes, {
    filter({ name }) {
      const parts = name.split("/");
      if (
        !name ||
        name.includes("\\") ||
        name.includes(":") ||
        parts.some((part) => !part || part === "." || part === "..") ||
        [...name].some(
          (character) =>
            character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127,
        )
      )
        throw new Error(`CAD_ARCHIVE_UNSAFE_PATH: ${name}`);
      const key = name.toLowerCase();
      if (memberNames.has(key))
        throw new Error(`CAD_ARCHIVE_DUPLICATE_MEMBER: ${name}`);
      memberNames.add(key);
      return true;
    },
  });
  const manifestBytes = files["manifest.json"];
  if (!manifestBytes) {
    throw new Error("manifest.json is missing");
  }

  const manifest = asRecord(
    JSON.parse(new TextDecoder().decode(manifestBytes)),
    "manifest",
  );
  const systemRows = asRows(manifest.system_drawings).map((row) =>
    asRecord(row, "system_drawings entry"),
  );
  const systemFiles = new Set(systemRows.map((row) => row.file_name));
  const archiveDisciplineFiles = Object.keys(files).filter(
    (name) => /^[AEMPS]-[^/]+\.dxf$/i.test(name) && !systemFiles.has(name),
  );
  const isModern =
    manifest.schema === "scaffold.dxf.manifest/3" ||
    Object.hasOwn(manifest, "cad_package_contract") ||
    Object.hasOwn(files, "proofs/cad_package_contract.json") ||
    archiveDisciplineFiles.length > 0;
  const cadPackage = isModern
    ? asRecord(manifest.cad_package_contract, "cad_package_contract")
    : {};
  if (
    isModern &&
    manifest.schema !== "scaffold.dxf.manifest/2" &&
    manifest.schema !== "scaffold.dxf.manifest/3"
  ) {
    throw new Error("Unsupported manifest schema");
  }
  if (
    isModern &&
    cadPackage.schema !== "scaffold.cad_package_contract/1" &&
    cadPackage.schema !== "scaffold.cad_package_contract/2"
  ) {
    throw new Error("Unsupported cad_package_contract schema");
  }
  const archiveIntegrityStatus =
    manifest.schema === "scaffold.dxf.manifest/3"
      ? await verifyArchivePayloads(files, manifest)
      : "legacy_partial_hashes";
  const disciplineRows = asRows(
    cadPackage.discipline_files,
    isModern ? "discipline_files" : undefined,
  ).map((row) => asRecord(row, "discipline_files entry"));
  if (isModern && !disciplineRows.length) {
    throw new Error("discipline_files must not be empty");
  }
  const lineage = Object.fromEntries(
    LINEAGE_FIELDS.map((key) => [
      key,
      typeof manifest[key] === "string" ? manifest[key].trim() : "",
    ]),
  ) as DxfLineage;
  const expectedLineage = {
    project_id: document.sourceContext?.project_id,
    design_run_id: document.sourceContext?.design_run_id,
    // ExportService uses this same ID for the generator input and API record.
    export_id: document.export?.id,
  };
  for (const key of LINEAGE_FIELDS) {
    if (disciplineRows.length && !lineage[key]) {
      throw new Error(`Manifest lineage is missing: ${key}`);
    }
    const expected = key === "spec_id" ? undefined : expectedLineage[key];
    if (
      expected &&
      lineage[key] &&
      expected.toLowerCase() !== lineage[key].toLowerCase()
    ) {
      throw new Error(`Lineage mismatch: ${key}`);
    }
  }

  const disciplines: DxfDisciplinePreview[] = [];
  const fileNames = new Set<string>();
  for (const discipline of disciplineRows) {
    if (discipline.schema !== "scaffold.cad_discipline_package/1") {
      throw new Error("Unsupported discipline schema");
    }
    const fileName = String(discipline.file_name ?? "").trim();
    if (!fileName || !Object.hasOwn(files, fileName)) {
      throw new Error(`CAD file is missing: ${fileName || "file_name"}`);
    }
    if (fileNames.has(fileName)) {
      throw new Error(`Duplicate CAD file: ${fileName}`);
    }
    fileNames.add(fileName);
    const fileBytes = files[fileName]!;
    if (
      !Number.isSafeInteger(discipline.bytes) ||
      !fileBytes.byteLength ||
      discipline.bytes !== fileBytes.byteLength
    ) {
      throw new Error(`CAD file size mismatch: ${fileName}`);
    }
    const sha256 = await verifySha256(fileBytes, discipline.sha256, fileName);
    if (!Array.isArray(discipline.sheets) || !discipline.sheets.length) {
      throw new Error(`CAD sheets are missing: ${fileName}`);
    }
    if (discipline.sheet_count !== discipline.sheets.length) {
      throw new Error(`Sheet count mismatch: ${fileName}`);
    }
    const sheetIds = new Set<string>();
    const sheets = discipline.sheets.map((rawSheet: unknown) => {
      const sheet = asRecord(rawSheet, `Sheet in ${fileName}`);
      const sheetId = String(sheet.sheet_id ?? "").trim();
      if (!sheetId || sheetIds.has(sheetId)) {
        throw new Error(`Missing or duplicate sheet ID: ${fileName}`);
      }
      sheetIds.add(sheetId);
      return {
        drawingScale: String(
          sheet.display_scale ?? sheet.viewport_scale ?? "not declared",
        ),
        requestedScale: String(sheet.requested_scale ?? "not declared"),
        viewportScale: String(sheet.viewport_scale ?? "not declared"),
        viewportTwist:
          typeof sheet.viewport_twist_deg === "number" &&
          Number.isFinite(sheet.viewport_twist_deg)
            ? sheet.viewport_twist_deg
            : null,
        gapCodes: asRows(sheet.gap_codes, `${sheetId}.gap_codes`).map(
          (code) => {
            if (typeof code !== "string" || !code.trim()) {
              throw new Error(`Invalid gap code: ${sheetId}`);
            }
            return code;
          },
        ),
        sheetId,
        sourceStatus: String(sheet.source_status ?? "needs_engineer_input"),
        title: String(sheet.drawing_title ?? "Untitled sheet"),
      } satisfies DxfCadSheetPreview;
    });
    disciplines.push({
      bytes: fileBytes.byteLength,
      sha256,
      fileName,
      finalStatus: String(discipline.final_status ?? "needs_engineer_input"),
      name: formatDiscipline(String(discipline.discipline ?? "cad")),
      sheets,
    });
  }

  const systems: DxfSystemPreview[] = [];
  for (const system of systemRows) {
    const fileName = String(system.file_name ?? "").trim();
    const fileBytes = Object.hasOwn(files, fileName)
      ? files[fileName]!
      : undefined;
    if (!fileBytes) {
      throw new Error(`CAD file is missing: ${fileName || "file_name"}`);
    }
    if (
      fileNames.has(fileName) ||
      systems.some((row) => row.fileName === fileName)
    ) {
      throw new Error(`Duplicate CAD file: ${fileName}`);
    }
    if (!fileBytes.byteLength || system.bytes !== fileBytes.byteLength) {
      throw new Error(`CAD file size mismatch: ${fileName}`);
    }
    systems.push({
      bytes: fileBytes.byteLength,
      drawingScale: String(system.drawing_scale ?? "not declared"),
      fileName,
      items: [...asRows(system.items), ...asRows(system.devices)].map(String),
      lineCount: Object.keys(asRecord(system.lines, `${fileName}.lines`))
        .length,
      paperFormat: String(system.paper_format ?? "not declared"),
      sha256: await verifySha256(fileBytes, system.sha256, fileName),
      sheetNumber: String(system.sheet_number ?? "not declared"),
      sourceStatus: String(system.source_status ?? "needs_engineer_input"),
      title: String(system.title ?? "Untitled sheet"),
    });
  }

  async function readProof(
    key: "package_contract" | "engineering_gaps",
  ): Promise<Record<string, unknown>> {
    if (!isModern) return {};
    const path = asRecord(cadPackage.proofs)[key];
    if (typeof path !== "string" || !Object.hasOwn(files, path)) {
      throw new Error(`Package proof is missing: ${key}`);
    }
    const bytes = files[path]!;
    await verifySha256(bytes, asRecord(cadPackage.proof_hashes)[key], path);
    const proof = asRecord(JSON.parse(new TextDecoder().decode(bytes)), key);
    const schema =
      key === "package_contract"
        ? cadPackage.schema
        : "scaffold.engineering_gaps/1";
    if (proof.schema !== schema) throw new Error(`Unsupported ${key} schema`);
    return proof;
  }

  const contractProof = await readProof("package_contract");
  const proofLineage = asRecord(contractProof.lineage);
  for (const key of LINEAGE_FIELDS) {
    if (isModern && proofLineage[key] !== lineage[key]) {
      throw new Error(`Lineage mismatch: ${key} in package contract`);
    }
  }
  const gapProof = await readProof("engineering_gaps");
  const gapRows = asRows(
    gapProof.gaps,
    isModern ? "engineering_gaps.gaps" : undefined,
  );
  if (isModern) {
    const sourceFiles = asRows(
      contractProof.files,
      "package_contract.files",
    ).map((row) => asRecord(row, "package_contract.files entry"));
    for (const [label, names] of [
      ["target_files", asRows(cadPackage.target_files, "target_files")],
      ["package_contract.files", sourceFiles.map((row) => row.file_name)],
      ["ZIP discipline files", archiveDisciplineFiles],
    ] as const) {
      if (
        names.length !== fileNames.size ||
        new Set(names).size !== fileNames.size ||
        names.some((name) => typeof name !== "string" || !fileNames.has(name))
      ) {
        throw new Error(`File inventory mismatch: ${label}`);
      }
    }
    for (const source of sourceFiles) {
      const row = disciplineRows.find(
        (item) => item.file_name === source.file_name,
      )!;
      for (const key of ["discipline", "file_name", "final_status"] as const) {
        if (
          typeof source[key] !== "string" ||
          !source[key].trim() ||
          row[key] !== source[key]
        ) {
          throw new Error(
            `File inventory mismatch: ${String(source.file_name)} / ${key}`,
          );
        }
      }
      const sourceSheets = asRows(
        source.sheets,
        "package_contract.files.sheets",
      ).map((sheet) => asRecord(sheet, "package_contract sheet"));
      const sheets = asRows(row.sheets).map((sheet) => asRecord(sheet));
      const sourceIds = new Set(sourceSheets.map((sheet) => sheet.sheet_id));
      if (
        sourceIds.size !== sheets.length ||
        sourceSheets.length !== sheets.length
      ) {
        throw new Error(`Sheet inventory mismatch: ${String(row.file_name)}`);
      }
      for (const sheet of sheets) {
        const sourceSheet = sourceSheets.find(
          (item) => item.sheet_id === sheet.sheet_id,
        );
        if (!sourceSheet)
          throw new Error(
            `Sheet inventory mismatch: ${String(sheet.sheet_id)}`,
          );
        // Contract scale is the request, not evidence of the DXF viewport geometry.
        for (const [key, sourceKey] of [
          ["drawing_title", "drawing_title"],
          ["source_status", "source_status"],
          ["requested_scale", "scale"],
        ] as const) {
          if (
            typeof sourceSheet[sourceKey] !== "string" ||
            !sourceSheet[sourceKey].trim() ||
            sheet[key] !== sourceSheet[sourceKey]
          ) {
            throw new Error(
              `Sheet inventory mismatch: ${String(sheet.sheet_id)} / ${key}`,
            );
          }
        }
        const sourceCodes = asRows(
          sourceSheet.gap_codes,
          "package_contract.sheet.gap_codes",
        );
        if (
          sourceCodes.some(
            (code) => typeof code !== "string" || !code.trim(),
          ) ||
          JSON.stringify([...sourceCodes].sort()) !==
            JSON.stringify([...asRows(sheet.gap_codes)].sort())
        ) {
          throw new Error(
            `Sheet gap inventory mismatch: ${String(sheet.sheet_id)}`,
          );
        }
      }
    }
    const sourceGaps = sourceFiles.flatMap((source) =>
      asRows(source.gaps, "package_contract.files.gaps").map((gap) => ({
        ...asRecord(gap, "package_contract gap"),
        file_name: source.file_name,
      })),
    );
    const gapInventories = [sourceGaps, gapRows].map((rows) =>
      rows
        .map((rawGap) => {
          const gap = asRecord(rawGap, "Engineering gap");
          return JSON.stringify(
            [
              "file_name",
              "code",
              "discipline",
              "severity",
              "message",
              "blocks_final",
              "source_path",
            ].map((key) => gap[key] ?? null),
          );
        })
        .sort(),
    );
    if (
      JSON.stringify(gapInventories[0]) !== JSON.stringify(gapInventories[1])
    ) {
      throw new Error("Engineering gap inventory mismatch");
    }
  }
  const gaps = gapRows.map((rawGap) => {
    const gap = asRecord(rawGap, "Engineering gap");
    for (const key of ["code", "discipline", "message", "severity"] as const) {
      if (typeof gap[key] !== "string" || !gap[key].trim()) {
        throw new Error(`Invalid engineering gap: ${key}`);
      }
    }
    if (typeof gap.blocks_final !== "boolean")
      throw new Error("Invalid engineering gap: blocks_final");
    return {
      code: String(gap.code ?? "UNSPECIFIED_GAP"),
      discipline: String(gap.discipline ?? "cad"),
      message: String(gap.message ?? "Details not declared"),
      severity:
        gap.blocks_final === true
          ? "blocking"
          : String(gap.severity ?? "needs_review"),
    };
  });
  const omissionLists = [cadPackage, contractProof, gapProof].map((payload) => {
    const seen = new Set<string>();
    return asRows(payload.not_generated, isModern ? "not_generated" : undefined)
      .map((rawOmission) => {
        const omission = asRecord(rawOmission, "not_generated entry");
        for (const key of ["discipline", "status", "reason"] as const) {
          if (typeof omission[key] !== "string" || !omission[key].trim()) {
            throw new Error(`Invalid not_generated entry: ${key}`);
          }
        }
        const discipline = String(omission.discipline);
        if (
          seen.has(discipline) ||
          disciplineRows.some((row) => row.discipline === discipline)
        ) {
          throw new Error(
            `Omission mismatch: duplicate or generated discipline ${discipline}`,
          );
        }
        seen.add(discipline);
        return {
          discipline,
          status: String(omission.status),
          reason: String(omission.reason),
        };
      })
      .sort((a, b) => a.discipline.localeCompare(b.discipline));
  });
  const notGenerated = omissionLists[0]!;
  if (
    omissionLists.some(
      (rows) => JSON.stringify(rows) !== JSON.stringify(notGenerated),
    )
  ) {
    throw new Error(
      "Omission mismatch: manifest, package contract and engineering gaps",
    );
  }

  // Legacy floor entries are compatibility-only, not prerequisites for A/E/P/S.
  const floorRows = isModern ? [] : asRows(manifest.floors);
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

  if (!disciplines.length && !floors.length) {
    throw new Error("manifest contains no discipline files or legacy floors");
  }

  return {
    archiveIntegrityStatus,
    disciplines,
    systems,
    floors,
    gaps,
    notGenerated,
    lineage,
    lineageStatus: Object.entries(expectedLineage).every(
      ([key, value]) => value && lineage[key as keyof DxfLineage],
    )
      ? "Project, design run and export matched"
      : "Lineage comparison incomplete",
    sha256: await computeSha256(zipBytes),
    schema: String(manifest.schema ?? ""),
  };
}

async function verifyArchivePayloads(
  files: Record<string, Uint8Array>,
  manifest: Record<string, unknown>,
): Promise<"complete_payload_hashes"> {
  const inventory = asRecord(manifest.archive_integrity, "archive_integrity");
  if (
    inventory.schema !== "scaffold.archive_integrity/1" ||
    inventory.algorithm !== "sha256" ||
    JSON.stringify(inventory.excluded) !== JSON.stringify(["manifest.json"]) ||
    inventory.manifest_exclusion !==
      "Manifest self-hash is impossible; the outer export SHA-256 binds manifest bytes."
  )
    throw new Error("CAD_ARCHIVE_INVENTORY_FIELD");
  const seen = new Set<string>();
  for (const raw of asRows(inventory.files, "archive_integrity.files")) {
    const row = asRecord(raw, "archive_integrity.files entry");
    if (
      typeof row.path !== "string" ||
      row.path === "manifest.json" ||
      !Object.hasOwn(files, row.path)
    ) {
      throw new Error(`CAD_ARCHIVE_MISSING_PAYLOAD: ${String(row.path)}`);
    }
    if (seen.has(row.path))
      throw new Error(`CAD_ARCHIVE_DUPLICATE_INVENTORY: ${row.path}`);
    seen.add(row.path);
    const bytes = files[row.path]!;
    if (!Number.isSafeInteger(row.bytes) || row.bytes !== bytes.byteLength) {
      throw new Error(`CAD_ARCHIVE_SIZE: ${row.path}`);
    }
    await verifySha256(bytes, row.sha256, row.path);
  }
  for (const name of Object.keys(files)) {
    if (name !== "manifest.json" && !seen.has(name)) {
      throw new Error(`CAD_ARCHIVE_UNLISTED_PAYLOAD: ${name}`);
    }
  }
  return "complete_payload_hashes";
}

function asRecord(value: unknown, label?: string): Record<string, unknown> {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  if (label) throw new Error(`${label} must be an object`);
  return {};
}

async function computeSha256(bytes: Uint8Array): Promise<string> {
  if (!globalThis.crypto?.subtle) {
    throw new Error("SHA-256 verification is unavailable in this browser");
  }
  const digest = await crypto.subtle.digest(
    "SHA-256",
    Uint8Array.from(bytes).buffer,
  );
  return Array.from(new Uint8Array(digest), (value) =>
    value.toString(16).padStart(2, "0"),
  ).join("");
}

async function verifySha256(
  bytes: Uint8Array,
  expected: unknown,
  fileName: string,
): Promise<string> {
  if (typeof expected !== "string" || !/^[a-f\d]{64}$/i.test(expected)) {
    throw new Error(`SHA-256 is missing or invalid: ${fileName}`);
  }
  const actual = await computeSha256(bytes);
  if (actual !== expected.toLowerCase()) {
    throw new Error(`SHA-256 mismatch: ${fileName}`);
  }
  return actual;
}

function asRows(value: unknown, label?: string): unknown[] {
  if (Array.isArray(value)) return value;
  if (label) throw new Error(`${label} must be an array`);
  return [];
}

function formatDiscipline(value: string): string {
  const labels: Record<string, string> = {
    architecture: "Architecture",
    electrical: "Electrical",
    sanitary: "Sanitary",
    structural: "Structural",
  };
  return labels[value.toLowerCase()] ?? value;
}

function formatStatus(value: string): string {
  return value
    .split("_")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(" ");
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
