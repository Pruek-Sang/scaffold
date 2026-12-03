import { Archive, Box, PackageCheck, Search } from "lucide-react";
import type { FC } from "react";
import { useState } from "react";

import { FILTERS } from "./documentsCatalog";
import { DocumentCard } from "./DocumentCard";
import {
  DocumentPreviewModal,
  type PreviewState,
} from "./DocumentPreviewModal";
import { DocumentRunSummary } from "./DocumentRunSummary";
import { useDocumentsQuery } from "./useDocumentsQuery";

interface DocumentsPageProps {
  projectId: string;
}

export const DocumentsPage: FC<DocumentsPageProps> = ({ projectId }) => {
  const [preview, setPreview] = useState<PreviewState | null>(null);

  const {
    activeFilter,
    designRunId,
    documents,
    filteredDocuments,
    generateAllMutation,
    generateOneMutation,
    lapin3dMutation,
    packageMutation,
    scheduleQuery,
    search,
    setActiveFilter,
    setSearch,
  } = useDocumentsQuery(projectId);

  if (!projectId) {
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
            className={
              filter === activeFilter ? "rail-filter active" : "rail-filter"
            }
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
          {generateAllMutation.isPending ? (
            <p
              className="documents-generation-status"
              data-testid="documents-generation-status"
              role="status"
            >
              Generating documents from the current design run.
            </p>
          ) : null}
          {generateAllMutation.isError ? (
            <p className="documents-generation-error" role="alert">
              {generateAllMutation.error instanceof Error
                ? generateAllMutation.error.message
                : "Document generation did not complete. Try again or inspect the design run."}
            </p>
          ) : null}
          {(["owner", "engineer", "contractor"] as const).map((audience) => (
            <button
              key={audience}
              type="button"
              disabled={!designRunId || packageMutation.isPending}
              title={
                designRunId
                  ? undefined
                  : "Run the design model before package download"
              }
              onClick={() => {
                packageMutation.mutate(audience);
              }}
            >
              <Archive aria-hidden="true" size={14} />
              {audience} zip
            </button>
          ))}
          <button
            type="button"
            data-testid="export-lapin-3d-button"
            disabled={!designRunId || lapin3dMutation.isPending}
            title={
              designRunId
                ? "Download IFC4 3D model + Lapin parametric intent package"
                : "Run the design model before 3D Lapin export"
            }
            onClick={() => lapin3dMutation.mutate()}
          >
            <Box aria-hidden="true" size={14} />
            Export 3D for Lapin (.zip)
          </button>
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
            Could not load project schedule. Documents need the latest project
            design run.
          </div>
        ) : null}
        {[
          ...new Set(filteredDocuments.map((document) => document.category)),
        ].map((category) => (
          <section
            className="document-category"
            aria-label={category}
            key={category}
          >
            <h2>{category}</h2>
            <div className="artifact-grid">
              {filteredDocuments
                .filter((document) => document.category === category)
                .map((document) => (
                  <DocumentCard
                    key={document.code}
                    document={document}
                    isGenerating={
                      (generateAllMutation.isPending &&
                        document.generateAll !== false) ||
                      (generateOneMutation.isPending &&
                        generateOneMutation.variables === document.code)
                    }
                    disabledReason={
                      designRunId
                        ? undefined
                        : "Run the design model before generating documents"
                    }
                    onGenerate={() => generateOneMutation.mutate(document.code)}
                    onPreview={() => setPreview({ document, state: "loading" })}
                  />
                ))}
            </div>
          </section>
        ))}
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
