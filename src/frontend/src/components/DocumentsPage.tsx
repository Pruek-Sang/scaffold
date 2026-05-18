import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  Download,
  FileText,
  FileType,
  Loader2,
  PackageCheck,
  Search,
  Table2,
} from "lucide-react";
import type { FC } from "react";
import { useEffect, useMemo, useState } from "react";

import {
  downloadExportFile,
  downloadProjectPackage,
  fetchDesignRunExports,
  fetchProjectSchedule,
  fetchProjects,
  generateAllDesignRunExports,
  generateDesignRunExport,
  type ExportDownload,
  type ExportRead,
  type ProjectScheduleResponse,
} from "../services/scaffoldApi";

type DocumentStatus = "live" | "missing" | "preliminary" | "generating";

interface DocumentDefinition {
  audience: "owner" | "engineer" | "contractor";
  category: string;
  code: string;
  description: string;
  format: "PDF" | "XLSX" | "DXF" | "LSP";
  title: string;
}

interface DocumentViewModel extends DocumentDefinition {
  export: ExportRead | null;
  status: DocumentStatus;
}

const DOCUMENTS: DocumentDefinition[] = [
  {
    audience: "owner",
    category: "Owner Pack",
    code: "OWNER-SUMMARY",
    description: "Owner-facing concept summary generated from the latest brief/spec.",
    format: "PDF",
    title: "Owner Summary",
  },
  {
    audience: "engineer",
    category: "CAD Set",
    code: "FLR-PLAN-PDF",
    description: "Floor plan PDF from model rooms and current design run.",
    format: "PDF",
    title: "Floor Plan PDF",
  },
  {
    audience: "contractor",
    category: "CAD Set",
    code: "FLR-PLAN-DXF",
    description: "CAD exchange plan with BIM object layers.",
    format: "DXF",
    title: "Floor Plan DXF",
  },
  {
    audience: "engineer",
    category: "Electrical",
    code: "SLD",
    description: "Single line diagram and breaker notes.",
    format: "PDF",
    title: "Electrical SLD",
  },
  {
    audience: "engineer",
    category: "Electrical",
    code: "LOAD-SCHEDULE",
    description: "Panel loads, demand factor, and phase balance.",
    format: "XLSX",
    title: "Load Schedule",
  },
  {
    audience: "contractor",
    category: "Sanitary",
    code: "PIPE-LAYOUT",
    description: "Fixture points, pipe runs, wet-area routing, and shaft assumptions.",
    format: "DXF",
    title: "Sanitary Pipe Layout",
  },
  {
    audience: "engineer",
    category: "Sanitary",
    code: "FIXTURE-SCHEDULE",
    description: "Fixture schedule aligned with bathrooms from the brief.",
    format: "XLSX",
    title: "Fixture Schedule",
  },
  {
    audience: "engineer",
    category: "Civil",
    code: "STR-CALC",
    description: "Structural calculation appendix and assumptions.",
    format: "PDF",
    title: "Structural Calculation",
  },
  {
    audience: "contractor",
    category: "Automation",
    code: "AUTOLISP",
    description: "AutoLISP helper script for CAD labeling and drawing setup.",
    format: "LSP",
    title: "AutoLISP Script",
  },
  {
    audience: "engineer",
    category: "BOQ",
    code: "BOQ-ARCH",
    description: "Architecture quantity takeoff generated from model objects.",
    format: "XLSX",
    title: "Architecture BOQ",
  },
];

const FILTERS = ["All", "Owner Pack", "CAD Set", "Electrical", "Sanitary", "Civil", "BOQ", "Automation"];

interface DocumentsPageProps {
  projectId?: string;
}

export const DocumentsPage: FC<DocumentsPageProps> = ({ projectId }) => {
  const queryClient = useQueryClient();
  const [activeFilter, setActiveFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [preview, setPreview] = useState<PreviewState | null>(null);

  const projectsQuery = useQuery({
    enabled: !projectId,
    queryFn: ({ signal }) => fetchProjects(signal),
    queryKey: ["projects", "documents-picker"],
  });
  const activeProjectId = projectId ?? projectsQuery.data?.items?.[0]?.id ?? null;

  const scheduleQuery = useQuery({
    enabled: Boolean(activeProjectId),
    queryFn: ({ signal }) => fetchProjectSchedule(activeProjectId!, signal),
    queryKey: ["project-schedule", activeProjectId],
  });
  const designRunId = scheduleQuery.data?.design_run_id ?? null;

  const exportsQuery = useQuery({
    enabled: Boolean(designRunId),
    queryFn: ({ signal }) => fetchDesignRunExports(designRunId!, signal),
    queryKey: ["design-run-exports", designRunId],
  });

  const generateOneMutation = useMutation({
    mutationFn: (documentCode: string) =>
      generateDesignRunExport(designRunId!, documentCode),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["design-run-exports", designRunId],
      });
      await queryClient.invalidateQueries({
        queryKey: ["project-schedule", activeProjectId],
      });
    },
  });

  const generateAllMutation = useMutation({
    mutationFn: () => generateAllDesignRunExports(designRunId!),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["design-run-exports", designRunId],
      });
    },
  });

  const packageMutation = useMutation({
    mutationFn: (audience: "owner" | "engineer" | "contractor") =>
      downloadProjectPackage(activeProjectId!, audience),
    onSuccess: (blob, audience) => {
      downloadBlob(blob, `${audience}-package.zip`);
    },
  });

  const documents = useMemo(
    () => buildDocuments(exportsQuery.data ?? [], scheduleQuery.data),
    [exportsQuery.data, scheduleQuery.data],
  );
  const filteredDocuments = documents.filter((document) => {
    const matchesFilter =
      activeFilter === "All" || document.category === activeFilter;
    const needle = search.trim().toLowerCase();
    const matchesSearch =
      !needle ||
      document.title.toLowerCase().includes(needle) ||
      document.code.toLowerCase().includes(needle);
    return matchesFilter && matchesSearch;
  });

  if (projectsQuery.isPending && !activeProjectId) {
    return <section className="panel data-state">Loading project documents...</section>;
  }

  if (!activeProjectId) {
    return (
      <section className="panel data-state">
        No project is available. Open a project before generating documents.
      </section>
    );
  }

  return (
    <div className="documents-browser" data-testid="documents-browser">
      <aside className="documents-rail" aria-label="Document filters">
        <label className="docs-search">
          <Search aria-hidden="true" size={14} />
          <span className="sr-only">Search documents</span>
          <input
            type="search"
            placeholder="Search documents"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        {FILTERS.map((filter) => (
          <button
            className={filter === activeFilter ? "rail-filter active" : "rail-filter"}
            type="button"
            key={filter}
            onClick={() => setActiveFilter(filter)}
          >
            {filter}
          </button>
        ))}
        <div className="documents-package-actions">
          <button
            type="button"
            disabled={!designRunId || generateAllMutation.isPending}
            onClick={() => generateAllMutation.mutate()}
          >
            <PackageCheck aria-hidden="true" size={14} />
            Generate all
          </button>
          {(["owner", "engineer", "contractor"] as const).map((audience) => (
            <button
              key={audience}
              type="button"
              disabled={packageMutation.isPending}
              onClick={() => packageMutation.mutate(audience)}
            >
              <Archive aria-hidden="true" size={14} />
              {audience} zip
            </button>
          ))}
        </div>
      </aside>

      <section className="documents-content" aria-label="Generated documents">
        <DocumentRunSummary
          designRunId={designRunId}
          documents={documents}
          schedule={scheduleQuery.data ?? null}
        />
        {scheduleQuery.isError ? (
          <div className="documents-inline-error">
            Could not load project schedule. Documents need the latest project design run.
          </div>
        ) : null}
        <div className="artifact-grid">
          {filteredDocuments.map((document) => (
            <DocumentCard
              key={document.code}
              document={document}
              isGenerating={
                generateOneMutation.isPending &&
                generateOneMutation.variables === document.code
              }
              onGenerate={() => generateOneMutation.mutate(document.code)}
              onPreview={() => setPreview({ document, state: "loading" })}
            />
          ))}
        </div>
      </section>

      {preview ? (
        <DocumentPreviewModal
          preview={preview}
          onClose={() => setPreview(null)}
          onPreviewChange={setPreview}
        />
      ) : null}
    </div>
  );
};

export default DocumentsPage;

interface PreviewState {
  document: DocumentViewModel;
  download?: ExportDownload;
  objectUrl?: string;
  state: "loading" | "ready" | "error";
  textPreview?: string;
  xlsxPreview?: string[][];
}

function DocumentRunSummary({
  designRunId,
  documents,
  schedule,
}: {
  designRunId: string | null;
  documents: DocumentViewModel[];
  schedule: ProjectScheduleResponse | null;
}) {
  const liveCount = documents.filter((document) => document.status === "live").length;

  return (
    <header className="documents-summary">
      <div>
        <p className="eyebrow">Document Center</p>
        <h2>{schedule?.project_name ?? "Current project"}</h2>
        <p>
          {designRunId
            ? `Design run ${designRunId}. ${liveCount}/${documents.length} files are available.`
            : "No design run is ready yet. Finish the brief and generation flow first."}
        </p>
      </div>
      <span className="status-badge tone-info">
        {designRunId ? "API linked" : "Waiting for design run"}
      </span>
    </header>
  );
}

function DocumentCard({
  document,
  isGenerating,
  onGenerate,
  onPreview,
}: {
  document: DocumentViewModel;
  isGenerating: boolean;
  onGenerate: () => void;
  onPreview: () => void;
}) {
  const Icon = iconForFormat(document.format);
  const canPreview = document.status === "live" && document.export !== null;

  return (
    <article
      className="artifact-card"
      data-format={document.format}
      data-status={document.status}
      data-testid="document-card"
    >
      <div className="artifact-thumb" data-format={document.format}>
        <Icon aria-hidden="true" size={28} />
        <span>{document.format}</span>
      </div>
      <div>
        <h2>{document.title}</h2>
        <p>{document.description}</p>
        <small className="document-code">{document.code}</small>
      </div>
      <div className="artifact-footer">
        <span className={`status-badge ${statusTone(document.status)}`}>
          {isGenerating ? "generating" : document.status}
        </span>
        {canPreview ? (
          <button type="button" onClick={onPreview}>
            Preview
          </button>
        ) : (
          <button type="button" disabled={isGenerating} onClick={onGenerate}>
            {isGenerating ? <Loader2 aria-hidden="true" size={13} /> : null}
            Generate
          </button>
        )}
      </div>
    </article>
  );
}

function DocumentPreviewModal({
  onClose,
  onPreviewChange,
  preview,
}: {
  onClose: () => void;
  onPreviewChange: (next: PreviewState | null) => void;
  preview: PreviewState;
}) {
  useEffect(() => {
    let isMounted = true;
    let objectUrl: string | undefined;

    async function loadPreview() {
      if (!preview.document.export) {
        onPreviewChange({ ...preview, state: "error" });
        return;
      }

      try {
        const download = await downloadExportFile(preview.document.export.id);
        objectUrl = URL.createObjectURL(download.blob);
        const nextPreview: PreviewState = {
          document: preview.document,
          download,
          objectUrl,
          state: "ready",
        };

        if (preview.document.format === "DXF" || preview.document.format === "LSP") {
          nextPreview.textPreview = (await download.blob.text()).slice(0, 5000);
        }

        if (preview.document.format === "XLSX") {
          nextPreview.xlsxPreview = await readXlsxPreview(download.blob);
        }

        if (isMounted) {
          onPreviewChange(nextPreview);
        }
      } catch {
        if (isMounted) {
          onPreviewChange({ ...preview, state: "error" });
        }
      }
    }

    if (preview.state === "loading") {
      void loadPreview();
    }

    return () => {
      isMounted = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [onPreviewChange, preview]);

  return (
    <div className="document-preview-backdrop" role="presentation">
      <section
        className="document-preview-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="document-preview-title"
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
              This file could not be opened. The export may be stale or missing content.
            </div>
          ) : null}
          {preview.state === "ready" ? <PreviewContent preview={preview} /> : null}
        </div>

        {preview.download ? (
          <footer>
            <button
              type="button"
              onClick={() => downloadBlob(preview.download!.blob, preview.download!.filename)}
            >
              <Download aria-hidden="true" size={15} />
              Download {preview.download.filename}
            </button>
          </footer>
        ) : null}
      </section>
    </div>
  );
}

function PreviewContent({ preview }: { preview: PreviewState }) {
  if (preview.document.format === "PDF" && preview.objectUrl) {
    return <iframe title={preview.document.title} src={preview.objectUrl} />;
  }

  if (preview.document.format === "XLSX") {
    if (!preview.xlsxPreview?.length) {
      return (
        <div className="documents-preview-state">
          XLSX file downloaded, but the browser could not extract a sheet preview.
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
      .slice(0, 12)
      .map((row) =>
        row.slice(0, 8).map((cell) => (cell === null ? "" : String(cell))),
      );
  } catch {
    return [];
  }
}

function buildDocuments(
  exports: ExportRead[],
  schedule: ProjectScheduleResponse | undefined,
): DocumentViewModel[] {
  const exportMap = new Map(exports.map((item) => [item.document_code, item]));
  const readyCodes = new Set(
    schedule?.rows.flatMap((row) => row.export_codes) ?? [],
  );

  return DOCUMENTS.map((definition) => {
    const exportRow = exportMap.get(definition.code) ?? null;
    const hasScheduleReady = readyCodes.has(definition.code);
    return {
      ...definition,
      export: exportRow,
      status: exportRow ? "live" : hasScheduleReady ? "preliminary" : "missing",
    };
  });
}

function iconForFormat(format: DocumentDefinition["format"]) {
  if (format === "XLSX") {
    return Table2;
  }
  if (format === "DXF" || format === "LSP") {
    return FileType;
  }
  return FileText;
}

function statusTone(status: DocumentStatus): string {
  if (status === "live") {
    return "tone-pass";
  }
  if (status === "generating") {
    return "tone-info";
  }
  if (status === "preliminary") {
    return "tone-warn";
  }
  return "tone-block";
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
